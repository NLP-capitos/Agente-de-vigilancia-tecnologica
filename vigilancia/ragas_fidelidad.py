"""RAGAS como apoyo a la fidelidad de las justificaciones (propuesta, nivel 2; Es et al., 2024).

Se usa como apoyo, no como referencia: la referencia es la revisión de dos personas (vigilancia.nivel2).

Es la métrica de fidelidad de RAGAS, escrita con el LLM local y sin la librería `ragas`, que no está en el entorno. Por cada
decisión del agente:
  1. El LLM descompone la justificación en afirmaciones simples y clasifica cada una: "documento" (lo que el documento dice,
     trata o menciona) o "perfil" (lo que dice de la empresa: sus áreas T1–T6, proyectos, activos u operación, o si el
     documento le sirve). Una frase que mezcla las dos cosas se parte en dos.
  2. El LLM juzga cada afirmación del documento contra el texto que leyó el agente (agente.bloque_documento: el mismo
     recorte). Las del perfil no se pueden verificar contra el documento: se guardan y se cuentan aparte, sin juzgarlas.
  fidelidad = afirmaciones del documento apoyadas / afirmaciones del documento. Si no hay ninguna del documento, queda vacía
  (con un aviso) y no entra al promedio.

Método (campo "metodo" de cada línea; METODO): 2 desde el 18 nov. Las líneas sin ese campo son del método 1 (4 nov), que
verificaba también lo que la justificación decía del perfil y por eso daba una fidelidad artificialmente baja. No se mezclan
con las nuevas: al reanudar no cuentan como hechas y vigilancia.nivel2 metricas no las usa.

Hereda los sesgos del LLM que juzga, que aquí es el mismo que escribió la justificación: por eso es solo un apoyo.

Decisiones: las de una corrida de vigilancia.simulacion (--sim). Con --plantilla, solo las de esa plantilla de fidelidad, las
mismas que revisan las personas. Los documentos de test (la partición de test y los 108 sensibles) se saltan salvo con
--confirmo-test.

Uso:    python -m vigilancia.servidor_llm --modelo qwen3-8b     # en otra consola
        python -m vigilancia.ragas_fidelidad --sim data/simulacion_agente --plantilla data/nivel2/fidelidad_santiago.csv
Salida: data/nivel2/ragas.jsonl (afirmaciones del documento con sus veredictos, afirmaciones del perfil, fidelidad y método),
        que vigilancia.nivel2 metricas resume junto a la revisión humana. Se reanuda como las corridas largas
        (predicciones/.parar, código 3, última línea cortada y --pendientes; ver vigilancia.prediccion).
"""
import argparse
import time
from pathlib import Path

import pandas as pd
import requests

from vigilancia import agente
from vigilancia import nivel2
from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia.evaluate import ids_test

VERSION = "v3_qwen3"
METODO = 2                # 1 (4 nov): se verificaban todas las afirmaciones; 2 (18 nov): solo las del documento
MAX_AFIRMACIONES = 10     # entre las dos clases (eran 8, sin clasificar: ahora las frases mixtas se parten en dos)
SOBRE = ["documento", "perfil"]
SISTEMA = "Eres un revisor cuidadoso de textos. No usas nada que no esté en lo que se te entrega. Respondes solo con el JSON pedido."
ESQUEMA_AFIRMACIONES = {"type": "object", "properties": {
    "afirmaciones": {"type": "array", "maxItems": MAX_AFIRMACIONES, "items": {
        "type": "object", "properties": {"texto": {"type": "string", "maxLength": 200},
                                         "sobre": {"type": "string", "enum": SOBRE}},
        "required": ["texto", "sobre"]}}},
    "required": ["afirmaciones"]}


def esquema_veredictos(n):
    """Exactamente un veredicto por afirmación, con la razón antes del sí o no.

    Args:
        n: número de afirmaciones que se juzgan.

    Returns:
        dict: esquema JSON de la respuesta del LLM.
    """
    return {"type": "object", "properties": {
        "veredictos": {"type": "array", "minItems": n, "maxItems": n, "items": {
            "type": "object", "properties": {"razon": {"type": "string", "maxLength": 150}, "apoyada": {"type": "boolean"}},
            "required": ["razon", "apoyada"]}}},
        "required": ["veredictos"]}


def mensajes_afirmaciones(justificacion):
    """Mensajes del paso 1: partir la justificación en afirmaciones simples y clasificarlas (documento o perfil).

    Args:
        justificacion: la razón que dio el agente.

    Returns:
        list[dict]: mensajes de sistema y de usuario para el LLM.
    """
    usuario = f"""Esta es la justificación que dio un analista sobre si un documento le sirve a una empresa. Descompónla en
afirmaciones simples: una idea por afirmación, que se entienda por sí sola. Clasifica cada una en "sobre":
- "documento": lo que el documento dice, trata o menciona. Se verifica leyendo el documento.
- "perfil": lo que dice de la empresa (sus áreas T1 a T6 y su prioridad, sus proyectos, activos u operación) o de si el
  documento le es relevante, le sirve o la afecta. El documento no lo puede verificar.
Si una frase mezcla las dos cosas, sepárala: lo que dice el documento en una afirmación y lo de la empresa en otra. Por
ejemplo, «El aviso trata de un PLC, del área T4, y le sirve a la empresa» da tres: "El aviso trata de un PLC" (documento),
"El tema es del área T4" (perfil) y "El aviso le sirve a la empresa" (perfil). Si no hay ninguna, devuelve una lista vacía.

## Justificación
{justificacion}

## Respuesta
JSON con "afirmaciones" (como máximo {MAX_AFIRMACIONES}), cada una con "texto" y "sobre"."""
    return [{"role": "system", "content": SISTEMA}, {"role": "user", "content": usuario}]


def mensajes_veredictos(doc, afirmaciones, cfg):
    """Mensajes del paso 2: juzgar cada afirmación del documento contra el texto que leyó el agente.

    Args:
        doc: el documento, con las columnas del corpus.
        afirmaciones: afirmaciones del documento, en orden.
        cfg: configuración de la versión (de ella sale el recorte del texto).

    Returns:
        list[dict]: mensajes de sistema y de usuario para el LLM.
    """
    lista = "\n".join(f"{i}. {a}" for i, a in enumerate(afirmaciones, 1))
    usuario = f"""Di si cada afirmación se apoya en el documento. Una afirmación está apoyada solo si el documento la dice o se
desprende directamente de lo que dice; si habla de algo que el documento no menciona, no está apoyada.

{agente.bloque_documento(doc, cfg)}

## Afirmaciones
{lista}

## Respuesta
JSON con "veredictos": uno por afirmación, en el mismo orden, con "razon" (una frase) y "apoyada" (true o false)."""
    return [{"role": "system", "content": SISTEMA}, {"role": "user", "content": usuario}]


def evaluar_justificacion(doc, justificacion, cfg, sesion):
    """Afirmaciones (del documento y del perfil), veredictos de las del documento y fidelidad de una justificación.

    Solo las del documento se verifican contra el texto; las del perfil se guardan sin juzgarlas. Las afirmaciones
    vacías o repetidas se quitan.

    Args:
        doc: el documento, con las columnas del corpus.
        justificacion: la razón que dio el agente.
        cfg: configuración de la versión.
        sesion: sesión de requests con el servidor del LLM.

    Returns:
        dict: afirmaciones_documento, veredictos, afirmaciones_perfil, fidelidad (None si no hay afirmaciones del
            documento) y metodo.

    Raises:
        RuntimeError: si el servidor del LLM no responde con el JSON pedido (main la cuenta y sigue).
    """
    salida = agente.llamar(sesion, cfg, mensajes_afirmaciones(justificacion), ESQUEMA_AFIRMACIONES)[1]["afirmaciones"]
    clases, vistas = {c: [] for c in SOBRE}, set()
    for a in salida:   # sin vacías ni repetidas
        texto = a["texto"].strip()
        if texto and texto not in vistas:
            vistas.add(texto)
            clases[a["sobre"]].append(texto)
    del_documento = clases["documento"]
    r = {"afirmaciones_documento": del_documento, "veredictos": [], "afirmaciones_perfil": clases["perfil"],
         "fidelidad": None, "metodo": METODO}
    if del_documento:   # sin afirmaciones del documento no hay nada que verificar: la fidelidad queda vacía
        r["veredictos"] = agente.llamar(sesion, cfg, mensajes_veredictos(doc, del_documento, cfg),
                                        esquema_veredictos(len(del_documento)))[1]["veredictos"]
        r["fidelidad"] = sum(bool(v["apoyada"]) for v in r["veredictos"]) / len(del_documento)
    return r


def decisiones(sim, plantilla, confirmo_test):
    """Las decisiones que se revisan: de una corrida y, si se pide, solo las de una plantilla de fidelidad.

    Las de documentos de test se saltan, salvo con confirmo_test.

    Args:
        sim: carpeta de la corrida de vigilancia.simulacion.
        plantilla: plantilla de fidelidad (CSV), o None para tomarlas todas.
        confirmo_test: True para incluir los documentos de test.

    Returns:
        pd.DataFrame: las decisiones, ordenadas por doc_id, perfil y semana.

    Raises:
        SystemExit: si la corrida no tiene evaluaciones.
    """
    ev = nivel2.evaluaciones(sim)
    if ev.empty:
        raise SystemExit(f"{sim} no tiene evaluaciones: primero la simulación")
    clave = ["doc_id", "perfil", "semana"]
    if plantilla:
        p = nivel2.leer_plantilla(plantilla)[clave]
        ev = ev.merge(p, on=clave)
        if len(ev) < len(p):
            print(f"AVISO: {len(p) - len(ev)} filas de {Path(plantilla).name} no están en {sim}")
    if not confirmo_test:
        en_test = ev["doc_id"].isin(ids_test())
        if en_test.any():
            print(f"{int(en_test.sum())} decisiones de documentos de test se saltan (para incluirlas: --confirmo-test)", flush=True)
        ev = ev[~en_test]
    return ev.sort_values(clave).reset_index(drop=True)


def main():
    """Mide la fidelidad de las decisiones que faltan y agrega cada resultado a --out (se puede reanudar).

    Raises:
        SystemExit: si se pide parar (predicciones/.parar, código 3), si el servidor no sirve el modelo de la versión
            o tras --max-errores errores seguidos.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default=str(pf.RAIZ / "data" / "simulacion_agente"), help="carpeta de la corrida")
    ap.add_argument("--plantilla", help="plantilla de fidelidad (data/nivel2/fidelidad_<persona>.csv): solo esas decisiones")
    ap.add_argument("--version", default=VERSION, help="versión de config/agente.yaml: modelo y parámetros del LLM")
    ap.add_argument("--servidor", help="otro servidor del LLM; por defecto, el de config/agente.yaml")
    ap.add_argument("--confirmo-test", action="store_true", help="incluye los documentos de test")
    ap.add_argument("--max-errores", type=int, default=5, help="se detiene tras estos errores seguidos")
    ap.add_argument("--pendientes", action="store_true", help="solo cuenta lo que falta, sin escribir ni llamar al LLM")
    ap.add_argument("--out", default=str(nivel2.DIR / "ragas.jsonl"))
    args = ap.parse_args()

    cfg = agente.cargar_config(args.version)
    if args.servidor:
        cfg = {**cfg, "servidor": args.servidor}
    out = Path(args.out)
    ev = decisiones(args.sim, args.plantilla, args.confirmo_test)
    filas = prediccion.leer(out) if out.exists() else []
    viejas = sum(r.get("metodo") != METODO for r in filas)
    if viejas:   # de un método anterior: no cuentan como hechas, se rehacen con este
        print(f"AVISO: {viejas} líneas de {out.name} son de otro método (sin separar documento y perfil): no cuentan como "
              f"hechas ni se mezclan con las del método {METODO}", flush=True)
    filas = [r for r in filas if r.get("metodo") == METODO]
    hechas = {(r["doc_id"], r["perfil"], r["semana"]) for r in filas}
    tareas = [d for d in ev.to_dict("records") if (d["doc_id"], d["perfil"], d["semana"]) not in hechas]
    if args.pendientes:
        print(f"PENDIENTES {len(tareas)} HECHAS {len(ev) - len(tareas)} DUPLICADAS {len(filas) - len(hechas)}", flush=True)
        return
    prediccion.parar_si_pedido()
    print(f"{len(tareas)} decisiones pendientes ({len(ev) - len(tareas)} ya hechas) -> {out}", flush=True)
    if not tareas:
        return
    modelo = agente.verificar_modelo(cfg)
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet").set_index("doc_id")
    out.parent.mkdir(parents=True, exist_ok=True)
    prediccion.reparar(out)
    seguidos = 0
    with requests.Session() as sesion, open(out, "a", encoding="utf-8") as f:
        for i, d in enumerate(tareas, 1):
            prediccion.parar_si_pedido(f"Van {i - 1} de {len(tareas)} decisiones.")
            t = time.time()
            doc = corpus.loc[d["doc_id"]].to_dict() | {"doc_id": d["doc_id"]}
            try:
                r = evaluar_justificacion(doc, d.get("razon") or "", cfg, sesion)
            except Exception as e:   # una falla no detiene la corrida; se reintenta al volver a correr
                print(f"[{i}/{len(tareas)}] {d['doc_id']} {d['perfil']}: ERROR {e}", flush=True)
                seguidos += 1
                if seguidos >= args.max_errores:
                    raise SystemExit(f"{seguidos} errores seguidos (¿se cayó el servidor del LLM?); al volver a correr, continúa donde iba")
                continue
            seguidos = 0
            prediccion.agregar(f, {"doc_id": d["doc_id"], "perfil": d["perfil"], "semana": d["semana"], "decision": d["decision"],
                                   "justificacion": d.get("razon"), **r, "modelo": modelo, "segundos": round(time.time() - t, 1)})
            n_doc = len(r["afirmaciones_documento"])
            print(f"[{i}/{len(tareas)}] {d['doc_id']} {d['perfil']}: {n_doc} afirmaciones del documento "
                  f"({sum(bool(v['apoyada']) for v in r['veredictos'])} apoyadas) y {len(r['afirmaciones_perfil'])} del perfil, "
                  f"fidelidad {'—' if r['fidelidad'] is None else format(r['fidelidad'], '.2f')}", flush=True)
            if not n_doc:
                print("  AVISO: la justificación no dice nada del documento que se pueda verificar: fidelidad vacía", flush=True)


if __name__ == "__main__":
    main()
