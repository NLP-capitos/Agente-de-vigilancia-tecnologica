"""Simulación de vigilancia continua (nivel 2, PI3) sobre la instantánea local.

El agente corre una vez por semana y solo ve lo publicado hasta ese domingo.

Cada ejecución semanal, por perfil:
  1. Para cada fuente que toque (ver "Recorrido"): abre su índice y la página de la semana (2 páginas).
  2. Primer filtro por título: el LLM elige qué documentos leer, sin pasarse del presupuesto de páginas. En CISA, bajo
     cada título va lo que el corpus ya trae del aviso sin abrirlo (pista_cisa: fabricante, sectores y comienzo del
     texto), porque esos títulos casi nunca dicen qué es el equipo ni dónde se usa. No gasta páginas.
  3. Lee cada elegido (1 página) y lo evalúa como en el modo bajo demanda (vigilancia.agente: ficha + nota).
  4. Decide con los umbrales calibrados en dev (umbrales/e4_<versión>.json) o, si no existen, con los provisionales.
  5. Si acepta o escala, registra el hallazgo y envía la notificación al responsable del proyecto (o del perfil):
     enlace, área, proyecto, tipo, justificación y fragmentos. "Enviar" = escribir el correo en un buzón local
     (<salida>/buzon/*.eml) y una línea en el log; no sale nada a la red. Una persona confirma o corrige cada
     notificación con vigilancia.correcciones.

Recorrido (--recorrido):
  fijo    Por defecto, y lo que se hacía hasta el 4 nov: las seis fuentes, siempre en el mismo orden, hasta agotarlas o
          agotar el presupuesto. Sirve de comparación. Salida en data/simulacion/.
  agente  Lo que promete la propuesta: según el perfil, el agente decide qué fuentes revisar y cuándo detenerse.
          Al empezar cada ejecución, el LLM elige las fuentes y su orden (ve el perfil, qué trae cada fuente, el
          presupuesto y cuántas alertas dio cada una en las semanas anteriores). Después de cada fuente, ve lo que lleva
          encontrado y decide si sigue con la siguiente o se detiene. La lista blanca y el presupuesto se siguen
          aplicando en el código (vigilancia.herramientas). Salida en data/simulacion_agente/; el plan y las paradas
          quedan en <perfil>_<semana>.plan.jsonl. Las métricas de los dos recorridos se comparan con vigilancia.nivel2.

Requiere el servidor del LLM y el de la instantánea (ver vigilancia/react.py).
Uso:    python -m vigilancia.simulacion --desde 2026-07-06 --semanas 2 [--presupuesto 40] [--perfiles A,B]
        python -m vigilancia.simulacion --recorrido agente --version v3_qwen3 --desde 2026-07-06 --semanas 12
Salidas: <salida>/<perfil>_<semana>.jsonl (evaluaciones), <salida>/hallazgos.jsonl, <salida>/buzon/ (notificaciones) y
         <salida>/resumen.csv (páginas, leídos, alertas por semana)

Parada y reanudación (vigilancia.prediccion): si existe predicciones/.parar, termina limpio antes de la siguiente
llamada al LLM, con el código de salida 3. Al volver a correr:
  - salta las ejecuciones (semana, perfil) ya terminadas, que están en data/simulacion/resumen.jsonl;
  - en la ejecución que iba a medias repite el recorrido, para que el presupuesto de páginas sea el mismo, pero sin
    llamar al LLM: los títulos elegidos salen de <perfil>_<semana>.filtros.jsonl, las evaluaciones de
    <perfil>_<semana>.jsonl y, con --recorrido agente, el plan y las paradas de <perfil>_<semana>.plan.jsonl. Los
    "minutos" del resumen cuentan solo desde la última reanudación.
Con --pendientes solo cuenta las ejecuciones que faltan, sin escribir nada ni llamar al LLM.

Cambio de la salida por defecto (18 nov): desde entonces el filtro de CISA ve la pista de cada aviso, así que puede elegir
otros avisos y, por el presupuesto, cambiar el cupo de las fuentes que siguen. El prompt del filtro de las demás fuentes
es el mismo de antes. Una ejecución empezada antes del cambio no se reanuda con este código: se corre en otra carpeta.
"""
import argparse
import json
import re
import time
from collections import Counter
from email.message import EmailMessage
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from vigilancia import agente
from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia.herramientas import BASE, Entorno, SinPresupuesto, slug

FUENTES = ["creg", "cno", "cisa", "revistas", "arxiv", "openalex"]
DESCRIPCION = {"creg": "resoluciones y circulares de la Comisión de Regulación de Energía y Gas (regulación y mercado)",
               "cno": "acuerdos técnicos del Consejo Nacional de Operación (operación del SIN, pruebas, ciberseguridad)",
               "cisa": "avisos de CISA sobre vulnerabilidades en equipos de control industrial",
               "revistas": "artículos de revistas colombianas de ingeniería",
               "arxiv": "artículos internacionales de arXiv (sistemas y control, física aplicada, seguridad de ICS)",
               "openalex": "investigación reciente en energía e ingeniería eléctrica, nacional e internacional"}
SALIDA = pf.RAIZ / "data" / "simulacion"
SALIDA_AGENTE = pf.RAIZ / "data" / "simulacion_agente"
MAX_TITULOS = 60
PALABRAS_PISTA = 30   # palabras del comienzo de un aviso que ve el filtro
# Frases de riesgo de CISA ("Successful exploitation of this vulnerability could…", "ATTENTION: Remotely exploitable…"):
# abren dos de cada tres avisos de 2026 y no dicen qué es el equipo ni dónde se usa
RIESGO_CISA = re.compile(r"(Successful exploitation|ATTENTION:)", re.I)


ESQUEMA_FILTRO = {"type": "object", "properties": {
    "pensamiento": {"type": "string", "maxLength": 300},
    "leer": {"type": "array", "items": {"type": "integer"}}},
    "required": ["pensamiento", "leer"]}
ESQUEMA_PLAN = {"type": "object", "properties": {
    "pensamiento": {"type": "string", "maxLength": 300},
    "fuentes": {"type": "array", "items": {"type": "string", "enum": FUENTES}, "minItems": 1, "maxItems": len(FUENTES)}},
    "required": ["pensamiento", "fuentes"]}
ESQUEMA_SEGUIR = {"type": "object", "properties": {
    "pensamiento": {"type": "string", "maxLength": 300},
    "seguir": {"type": "boolean"}},
    "required": ["pensamiento", "seguir"]}


def comienzo_aviso(texto):
    """Las primeras PALABRAS_PISTA palabras de un aviso, sin sus frases de riesgo (RIESGO_CISA). "" si no queda nada.

    Args:
        texto: texto del aviso.

    Returns:
        str: el comienzo, con "…" al final si se cortó.
    """
    frases = re.split(r"(?<=[.!?])\s+", " ".join(str(texto or "").split()))
    palabras = " ".join(f for f in frases if not RIESGO_CISA.match(f)).split()
    return " ".join(palabras[:PALABRAS_PISTA]) + ("…" if len(palabras) > PALABRAS_PISTA else "")


def pista_cisa(doc):
    """Lo que el corpus ya trae de un aviso de CISA sin abrirlo (no gasta páginas).

    Son el fabricante y los sectores de la columna `metadatos` y el comienzo del texto (en CISA, el resumen). Los
    sectores solos no bastan: el 25 % de los avisos dice Energy, también muchos PLC y HMI genéricos, y algún equipo
    eléctrico solo dice Critical Manufacturing.

    Args:
        doc: fila del corpus, con metadatos y texto.

    Returns:
        str: la pista en una línea; "" si no hay nada.
    """
    m = json.loads(doc["metadatos"]) if isinstance(doc.get("metadatos"), str) else {}
    partes = []
    if m.get("vendors"):
        partes.append(f"Fabricante: {', '.join(m['vendors'])}.")
    if m.get("sectors"):
        partes.append(f"Sectores donde se usa el producto: {', '.join(m['sectors'])}.")
    if comienzo := comienzo_aviso(doc.get("texto")):
        partes.append(f"Comienzo: {comienzo}")
    return " ".join(partes)


def filtrar(titulos, p, cfg, sesion, cupo, pistas=None):
    """Primer filtro: índices de los títulos que vale la pena leer para el perfil (como máximo `cupo`).

    Los títulos van al LLM de a MAX_TITULOS. Sin pistas, el prompt es el de antes del 18 nov.

    Args:
        titulos: títulos publicados en la semana, en el orden del índice.
        p: perfil (dict de perfiles.cargar).
        cfg: configuración de la versión.
        sesion: sesión de requests con el servidor del LLM.
        cupo: cuántos documentos se pueden elegir como máximo.
        pistas: una por título ("" si no hay): lo que se sabe del documento sin abrirlo, que va bajo su título (en la
            simulación, pista_cisa; en vivo, el comienzo que muestra el índice).

    Returns:
        list[int]: los índices elegidos, sin repetir, en el orden en que los eligió.
    """
    pistas = pistas or [""] * len(titulos)
    elegidos = []
    for ini in range(0, len(titulos), MAX_TITULOS):
        trozo = titulos[ini: ini + MAX_TITULOS]
        lista = "\n".join(f"[{i}] {t}" + (f"\n    {pistas[ini + i]}" if pistas[ini + i] else "")
                          for i, t in enumerate(trozo))
        nota = ("\nBajo el título de cada aviso de ciberseguridad va lo que se sabe de él sin abrirlo, porque esos títulos "
                "casi nunca dicen qué es el equipo ni dónde se usa." if any(pistas[ini: ini + MAX_TITULOS]) else "")
        usuario = f"""Eres el vigía tecnológico de esta empresa. Estos son los documentos publicados esta semana en una
fuente. Elige solo los que vale la pena leer completos porque podrían ser relevantes para la empresa (como máximo
{cupo - len(elegidos)}). Si ninguno lo parece, devuelve una lista vacía.{nota}

## Empresa
{agente_resumen(p)}

## Títulos
{lista}

Devuelve un JSON con "pensamiento" (una frase) y "leer" (los números elegidos)."""
        _, r = agente.llamar(sesion, cfg, [{"role": "system", "content": cfg["sistema"].strip()},
                                           {"role": "user", "content": usuario}], ESQUEMA_FILTRO)
        elegidos += [ini + i for i in r["leer"] if 0 <= i < len(trozo)]
        if len(elegidos) >= cupo:
            break
    return list(dict.fromkeys(elegidos))[:cupo]


def agente_resumen(p):
    """Resumen del perfil para los prompts: el de vigilancia.react, que se importa solo al usarlo.

    Args:
        p: perfil (dict de perfiles.cargar).

    Returns:
        str: el resumen del perfil.
    """
    from vigilancia.react import resumen_perfil
    return resumen_perfil(p)


def planificar(p, cfg, sesion, presupuesto, alertas_previas):
    """Recorrido del agente: qué fuentes revisar en esta ejecución y en qué orden, según el perfil.

    Args:
        p: perfil (dict de perfiles.cargar).
        cfg: configuración de la versión.
        sesion: sesión de requests con el servidor del LLM.
        presupuesto: páginas de la ejecución.
        alertas_previas: Counter de alertas por fuente en las semanas anteriores.

    Returns:
        dict: la línea del plan para <perfil>_<semana>.plan.jsonl: tipo "plan", fuentes (sin repetir) y pensamiento.
    """
    lista = "\n".join(f"- {f}: {DESCRIPCION[f]}" for f in FUENTES)
    previas = ", ".join(f"{f} {n}" for f, n in alertas_previas.most_common()) or "ninguna todavía"
    usuario = f"""Eres el vigía tecnológico de esta empresa y hoy toca la revisión semanal. Tienes {presupuesto} páginas para
esta ejecución: abrir cada fuente gasta 2 y cada documento leído, 1. Elige qué fuentes revisar y en qué orden, de la que más
le puede servir a la empresa a la que menos. No tienes que revisarlas todas: deja por fuera las que no le sirvan.

## Empresa
{agente_resumen(p)}

## Fuentes
{lista}

Alertas que ha dado cada fuente en las semanas anteriores: {previas}.

Devuelve un JSON con "pensamiento" (una frase) y "fuentes" (las elegidas, en orden)."""
    _, r = agente.llamar(sesion, cfg, [{"role": "system", "content": cfg["sistema"].strip()},
                                       {"role": "user", "content": usuario}], ESQUEMA_PLAN)
    return {"tipo": "plan", "fuentes": list(dict.fromkeys(r["fuentes"])), "pensamiento": r["pensamiento"]}


def decidir_si_sigue(p, cfg, sesion, paginas, presupuesto, revisadas, faltan, hallazgos):
    """Recorrido del agente: al terminar una fuente, seguir con la siguiente o detenerse.

    Args:
        p: perfil (dict de perfiles.cargar).
        cfg: configuración de la versión.
        sesion: sesión de requests con el servidor del LLM.
        paginas: páginas gastadas hasta ahora.
        presupuesto: páginas de la ejecución.
        revisadas: fuentes ya revisadas.
        faltan: fuentes que faltan, en orden; la primera es la que seguiría.
        hallazgos: hallazgos de esta ejecución (el LLM ve los 10 últimos).

    Returns:
        dict: seguir (bool) y pensamiento.
    """
    vistos = "\n".join(f"- [{h['decision']}] {h['titulo'][:120]}" for h in hallazgos[-10:]) or "ninguno"
    usuario = f"""Eres el vigía tecnológico de esta empresa, en plena revisión semanal. Llevas {paginas} de {presupuesto} páginas.
Ya revisaste: {", ".join(revisadas)}. Te faltan, en orden: {", ".join(faltan)}. Detente solo si lo que falta no justifica
gastar más páginas; lo que no leas hoy no se le avisará a la empresa esta semana.

## Empresa
{agente_resumen(p)}

## Hallazgos de esta ejecución
{vistos}

Devuelve un JSON con "pensamiento" (una frase) y "seguir" (true para abrir {faltan[0]}, false para terminar la ejecución)."""
    _, r = agente.llamar(sesion, cfg, [{"role": "system", "content": cfg["sistema"].strip()},
                                       {"role": "user", "content": usuario}], ESQUEMA_SEGUIR)
    return {"seguir": bool(r["seguir"]), "pensamiento": r["pensamiento"]}


def umbrales(version):
    """Umbrales calibrados en dev para la versión (umbrales/e4_<versión>.json).

    Args:
        version: versión del agente.

    Returns:
        dict | None: lo que escribe vigilancia.calibracion, o None si el archivo no existe.
    """
    ruta = pf.RAIZ / "umbrales" / f"e4_{version}.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def decidir(reg, perfil, u, cfg):
    """Decisión de una evaluación con los umbrales calibrados del perfil o, si no hay, con los provisionales.

    Args:
        reg: registro de la evaluación, en el formato común.
        perfil: "A" o "B".
        u: umbrales calibrados (de umbrales()), o None.
        cfg: configuración de la versión, con los umbrales provisionales.

    Returns:
        tuple: (probabilidad con que se decide, decisión: aceptar, descartar o escalar).
    """
    if u and perfil in u:
        c = u[perfil]
        p = float(np.interp(reg["score"] if reg["p_relevante"] is None else reg["p_relevante"], c["iso_x"], c["iso_y"]))
        return p, "aceptar" if p >= c["t_alto"] else "descartar" if p <= c["t_bajo"] else "escalar"
    p = reg["p_relevante"]
    return p, agente.decidir(p, cfg)


def responsable(p, reg):
    """El del primer proyecto afectado; si no hay, el del proyecto que comparte más áreas con el hallazgo.

    Args:
        p: perfil (dict de perfiles.cargar).
        reg: la evaluación, con proyectos y areas.

    Returns:
        dict: el proyecto del perfil; de él sale el responsable.
    """
    proys = {x["id"]: x for x in p["proyectos"]}
    if reg["proyectos"]:
        return proys[reg["proyectos"][0]]
    return max(p["proyectos"], key=lambda x: len(set(x["areas"]) & set(reg["areas"])))


def notificar(hallazgo, proyecto, perfil_id, semana, buzon=None, pie=None):
    """Escribe la notificación como un .eml en el buzón local. También la usa vigilancia.vivo, con su buzón y su pie.

    Si el correo ya existe, se reescribe.

    Args:
        hallazgo: doc_id, titulo, fecha, url, decision, p, areas, proyectos, tipo, razon y fragmentos.
        proyecto: proyecto al que se avisa, con su responsable.
        perfil_id: "A" o "B".
        semana: semana ISO (p. ej., 2026-S28).
        buzon: carpeta del buzón; por defecto, data/simulacion/buzon.
        pie: texto antes de las instrucciones para corregir; por defecto, la semana simulada.
    """
    buzon = Path(buzon) if buzon else SALIDA / "buzon"
    pie = pie or f"Semana simulada {semana}."
    m = EmailMessage()
    m["From"] = f"vigilancia@perfil-{perfil_id.lower()}.test"
    m["To"] = proyecto["responsable"]["correo"]
    m["Subject"] = f"[{hallazgo['decision'].upper()}] {hallazgo['titulo'][:120]}"
    frag = "\n".join(f"  «{f}»" for f in hallazgo["fragmentos"]) or "  (sin fragmentos verificados)"
    m.set_content(f"""Para: {proyecto['responsable']['rol']} ({proyecto['id']} {proyecto['nombre']})
Decisión: {hallazgo['decision']} (probabilidad de relevancia {hallazgo['p']:.2f})
Documento: {hallazgo['titulo']} ({hallazgo['fecha']})
Enlace: {hallazgo['url']}
Áreas: {', '.join(hallazgo['areas']) or '—'} · Proyectos: {', '.join(hallazgo['proyectos']) or '—'} · Tipo: {hallazgo['tipo']}
Justificación: {hallazgo['razon']}
Fragmentos del documento:
{frag}

{pie} Para confirmar o corregir esta notificación:
  python -m vigilancia.correcciones registrar --dir "{buzon.parent}" --semana {semana} --perfil {perfil_id} --doc {hallazgo['doc_id']} --persona SU_NOMBRE --confirma
En vez de --confirma, indique lo que cambia: --decision, --proyecto o --responsable.""")
    buzon.mkdir(parents=True, exist_ok=True)
    (buzon / f"{semana}_{perfil_id}_{hallazgo['doc_id'].replace(':', '_')}.eml").write_bytes(bytes(m))


def semana_iso(fecha):
    """Semana ISO de una fecha, como "2026-S28".

    Args:
        fecha: la fecha (Timestamp o date).

    Returns:
        str: año y semana.
    """
    c = fecha.isocalendar()
    return f"{c.year}-S{c.week:02d}"


def main():
    """Corre la simulación semana por semana y perfil por perfil; salta lo hecho y reanuda lo que iba a medias.

    Raises:
        SystemExit: si se pide parar (predicciones/.parar, código 3) o si el servidor no sirve el modelo de la
            versión.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", default="2026-07-06", help="lunes de la primera semana simulada")
    ap.add_argument("--semanas", type=int, default=2)
    ap.add_argument("--presupuesto", type=int, default=40, help="páginas por ejecución semanal y perfil")
    ap.add_argument("--perfiles", default="A,B")
    ap.add_argument("--recorrido", choices=["fijo", "agente"], default="fijo",
                    help="fijo: todas las fuentes, en orden (comparación); agente: el LLM decide cuáles y cuándo parar")
    ap.add_argument("--version", help="versión de config/agente.yaml; por defecto, la de `version`")
    ap.add_argument("--salida", help="carpeta de salida; por defecto, data/simulacion o data/simulacion_agente")
    ap.add_argument("--servidor", help="otro servidor del LLM; por defecto, el de config/agente.yaml")
    ap.add_argument("--base", default=BASE, help="URL de la instantánea, la única de la lista blanca")
    ap.add_argument("--pendientes", action="store_true",
                    help="solo cuenta las ejecuciones que faltan, sin escribir nada ni llamar al LLM (scripts/corrida)")
    args = ap.parse_args()

    # La versión de `version` en config/agente.yaml, con sus claves de `versiones`, o la de --version
    cfg = agente.cargar_config(args.version)
    if args.servidor:
        cfg = {**cfg, "servidor": args.servidor}
    salida = Path(args.salida) if args.salida else SALIDA_AGENTE if args.recorrido == "agente" else SALIDA
    r_resumen, r_hallazgos = salida / "resumen.jsonl", salida / "hallazgos.jsonl"
    lunes_ = [pd.Timestamp(args.desde) + pd.Timedelta(weeks=w) for w in range(args.semanas)]
    if args.pendientes:
        filas = prediccion.leer(r_resumen) if r_resumen.exists() else []
        hechas = {(r["semana"], r["perfil"]) for r in filas}
        tareas = [(semana_iso(l), k) for l in lunes_ for k in args.perfiles.split(",")]
        n = sum(t not in hechas for t in tareas)
        print(f"PENDIENTES {n} HECHAS {len(tareas) - n} DUPLICADAS {len(filas) - len(hechas)}", flush=True)
        return
    prediccion.parar_si_pedido()
    u = umbrales(cfg["version"])
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet").set_index("doc_id")
    por_slug = {slug(d): d for d in corpus.index[corpus["fuente"] == "cisa"]}   # avisos: doc/<slug>.html -> doc_id
    salida.mkdir(parents=True, exist_ok=True)
    for ruta in (r_resumen, r_hallazgos):  # por si el PC se apagó a mitad de una línea
        prediccion.reparar(ruta)
    resumen = prediccion.leer(r_resumen) if r_resumen.exists() else []
    hechas = {(r["semana"], r["perfil"]) for r in resumen}
    if any((semana_iso(l), k) not in hechas for l in lunes_ for k in args.perfiles.split(",")):
        agente.verificar_modelo(cfg)   # que el servidor sirva el modelo de esta versión (config/agente.yaml)
    ya_avisados = {(r["doc_id"], r["perfil"], r["semana"]) for r in prediccion.leer(r_hallazgos)} if r_hallazgos.exists() else set()
    with requests.Session() as s, open(r_hallazgos, "a", encoding="utf-8") as fh, open(r_resumen, "a", encoding="utf-8") as fr:
        for lunes in lunes_:
            domingo = lunes + pd.Timedelta(days=6)
            semana = semana_iso(lunes)
            for k in args.perfiles.split(","):
                if (semana, k) in hechas:
                    print(f"{semana} {k}: ya estaba hecha", flush=True)
                    continue
                p = pf.cargar(k)
                ent = Entorno(base=args.base, fecha_corte=domingo, presupuesto=args.presupuesto)
                t0, leidos, alertas = time.time(), 0, 0
                r_eval, r_filtros = salida / f"{k}_{semana}.jsonl", salida / f"{k}_{semana}.filtros.jsonl"
                r_plan = salida / f"{k}_{semana}.plan.jsonl"
                prediccion.reparar(r_eval)
                prediccion.reparar(r_filtros)
                previas = {r["doc_id"]: r for r in prediccion.leer(r_eval)} if r_eval.exists() else {}
                filtros = {r["fuente"]: r["leer"] for r in prediccion.leer(r_filtros)} if r_filtros.exists() else {}
                hallazgos_ejecucion = []

                def revisar(fuente, restantes):
                    """Una fuente: índice, página de la semana, filtro por título, lectura, evaluación y notificación.

                    Args:
                        fuente: la fuente que se revisa.
                        restantes: fuentes que faltan contando esta; el cupo de lectura sale de repartir el
                            presupuesto.

                    Raises:
                        SinPresupuesto: si se acaban las páginas (main la atrapa y cierra la ejecución).
                        SystemExit: si se pide parar (código 3).
                    """
                    nonlocal leidos, alertas
                    if semana not in ent.listar_indice(fuente):
                        return
                    docs = ent.listar_indice(fuente, semana)
                    cupo = (args.presupuesto - ent.paginas) // max(1, restantes)
                    if fuente not in filtros:
                        prediccion.parar_si_pedido(f"Iba en {semana}, perfil {k}.")
                        pistas = None
                        if fuente == "cisa":   # bajo cada título, lo que el corpus trae del aviso (pista_cisa)
                            ids = [por_slug.get(d["url"].rsplit("/", 1)[-1].removesuffix(".html")) for d in docs]
                            pistas = [pista_cisa(corpus.loc[i]) if i else "" for i in ids]
                        filtros[fuente] = filtrar([d["titulo"] for d in docs], p, cfg, s, max(1, cupo), pistas)
                        prediccion.agregar(ffil, {"fuente": fuente, "leer": filtros[fuente]})
                    for i in filtros[fuente]:
                        x = ent.leer_documento(docs[i]["url"])
                        leidos += 1
                        fila = previas.get(x["id"])
                        nueva = fila is None
                        if nueva:
                            prediccion.parar_si_pedido(f"Iba en {semana}, perfil {k}.")
                            doc = corpus.loc[x["id"]].to_dict() | {"doc_id": x["id"]}
                            ficha = agente.hacer_ficha(doc, cfg, s) if cfg.get("ficha_previa") else None
                            reg, log = agente.evaluar(doc, k, p, cfg, s, ficha, paginas=ent.paginas)
                            prob, dec = decidir(reg, k, u, cfg)
                            fila = {**reg, "decision": dec, "p_cal": prob, "semana": semana, "razon": log["razon"],
                                    "n_generados": len(log["fragmentos_generados"])}
                        if fila["decision"] in ("aceptar", "escalar"):
                            h = {"doc_id": x["id"], "perfil": k, "semana": semana, "titulo": x["titulo"],
                                 "fecha": x["fecha"], "url": docs[i]["url"], "decision": fila["decision"],
                                 "p": fila["p_cal"], "areas": fila["areas"], "proyectos": fila["proyectos"],
                                 "tipo": fila["tipo"], "razon": fila["razon"], "fragmentos": fila["fragmentos"]}
                            ent.registrar_hallazgo(**h)
                            hallazgos_ejecucion.append(h)
                            proy = responsable(p, fila)
                            notificar(h, proy, k, semana, salida / "buzon")  # si se repite, reescribe el mismo correo
                            if (x["id"], k, semana) not in ya_avisados:
                                prediccion.agregar(fh, {**h, "responsable": proy["responsable"]["correo"],
                                                        "proyecto_notificado": proy["id"],
                                                        "paginas_hasta_aqui": ent.paginas})
                                ya_avisados.add((x["id"], k, semana))
                            alertas += 1
                        if nueva:  # al final: es la línea que marca la evaluación como hecha
                            prediccion.agregar(out, fila)

                extra = {}
                with open(r_eval, "a", encoding="utf-8") as out, open(r_filtros, "a", encoding="utf-8") as ffil:
                    try:
                        if args.recorrido == "fijo":
                            for n, fuente in enumerate(FUENTES):
                                revisar(fuente, len(FUENTES) - n)
                        else:
                            prediccion.reparar(r_plan)
                            hechas_plan = prediccion.leer(r_plan) if r_plan.exists() else []
                            plan = next((r for r in hechas_plan if r["tipo"] == "plan"), None)
                            paradas = {r["tras"]: r for r in hechas_plan if r["tipo"] == "parada"}
                            with open(r_plan, "a", encoding="utf-8") as fplan:
                                if plan is None:
                                    prediccion.parar_si_pedido(f"Iba en {semana}, perfil {k}.")
                                    alertas_previas = Counter(d.split(":")[0] for d, pk, sem in ya_avisados
                                                              if pk == k and sem < semana)
                                    plan = planificar(p, cfg, s, args.presupuesto, alertas_previas)
                                    prediccion.agregar(fplan, plan)
                                extra = {"recorrido": "agente", "plan": plan["fuentes"], "revisadas": [],
                                         "termino": "fin de su lista"}
                                for n, fuente in enumerate(plan["fuentes"]):
                                    extra["revisadas"].append(fuente)
                                    revisar(fuente, len(plan["fuentes"]) - n)
                                    faltan = plan["fuentes"][n + 1:]
                                    if not faltan:
                                        break
                                    if fuente not in paradas:
                                        prediccion.parar_si_pedido(f"Iba en {semana}, perfil {k}.")
                                        paradas[fuente] = {"tipo": "parada", "tras": fuente, **decidir_si_sigue(
                                            p, cfg, s, ent.paginas, args.presupuesto, extra["revisadas"], faltan,
                                            hallazgos_ejecucion)}
                                        prediccion.agregar(fplan, paradas[fuente])
                                    if not paradas[fuente]["seguir"]:
                                        extra["termino"] = "decisión del agente"
                                        break
                    except SinPresupuesto:
                        if extra:
                            extra["termino"] = "presupuesto"
                resumen.append({"semana": semana, "perfil": k, "paginas": ent.paginas, "leidos": leidos,
                                "alertas": alertas, "minutos": round((time.time() - t0) / 60, 1), **extra})
                prediccion.agregar(fr, resumen[-1])
                pd.DataFrame(resumen).to_csv(salida / "resumen.csv", index=False)
                print(resumen[-1], flush=True)


if __name__ == "__main__":
    main()
