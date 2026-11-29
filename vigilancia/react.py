"""Agente con ciclo razonar–actuar (ReAct), modo bajo demanda.

Antes de calificar un documento para un perfil, el modelo puede usar herramientas sobre la instantánea local
(vigilancia.herramientas):
  leer_mas          la siguiente parte del documento que todavía no leyó (hasta 450 palabras)
  seguir_enlace     una norma citada por el documento (por su número en la lista de enlaces)
  consultar_attack  pasajes de MITRE ATT&CK for ICS sobre una consulta (base de conocimiento)
  responder         dejar de explorar y calificar
Cada paso es una llamada con salida JSON guiada {pensamiento, accion, argumento}. Solo se ofrecen las acciones
posibles: leer_mas si queda texto sin leer y seguir_enlace si el documento cita normas que están en la instantánea.
Si la única posible es responder, no se llama al modelo. Al terminar (o al agotar --pasos o el presupuesto de
páginas), la ficha y la nota se ponen como en vigilancia.agente (v3: ficha sin perfil + nota por perfil), con lo
reunido como contexto.

Lectura: el modelo ve primero el mismo recorte que vigilancia.agente (normativa: encabezado + parte resolutiva; lo
demás: las primeras 1.500 palabras). leer_mas da, en orden, las palabras de la página que el recorte no mostró
(antes daba la parte siguiente de la página, que casi siempre ya estaba en el recorte). El texto sale del corpus,
que es el mismo de la página; cada parte de 600 palabras de la página que se abre cuenta una página del presupuesto,
y abrir el documento cuenta la primera.

Contexto de cada paso (4 nov): el primer paso ve el recorte completo; desde el segundo, solo sus primeras RECORDATORIO
palabras, porque el modelo ya decidió con el texto completo y lo que importa es lo que reunió. El prompt de la nota no
cambia: siempre lleva el recorte completo.

Ablaciones (PLAN): vigilancia.agente es "sin ReAct" (una llamada, sin herramientas) y --version v3_sin_attack quita
la acción consultar_attack ("sin ATT&CK"; config/agente.yaml). Con Qwen3: --version v3_qwen3 y v3_qwen3_sin_attack,
con --reusar v3_qwen3. --solo-cisa-t4 corre solo los avisos de CISA y los documentos con T4 en la ficha de --reusar,
donde el PLAN mide esa ablación (ver scripts/corrida/cola.txt).

Reutilización exacta (--reusar v3): la ficha se copia de predicciones/e4_v3.fichas.jsonl si el paso 1 es idéntico,
y si el modelo responde sin reunir nada, la nota es la de e4_v3 (el prompt de la nota es idéntico y la temperatura
es 0). En el log quedan con "reusado_de"; los segundos son los que de verdad tomó esta corrida.

Requiere el servidor del LLM (vigilancia.servidor_llm) y el de la instantánea:
    python -m http.server 8090 --directory data/instantanea --bind 127.0.0.1
Uso:    python -m vigilancia.react --ids predicciones/ids_dev140.txt --version v3 --reusar v3
        python -m vigilancia.react --ids predicciones/ids_dev140.txt --version v3_sin_attack --reusar v3
        python -m vigilancia.react --piloto 20 [--pasos 3] [--presupuesto 6]
Salida: predicciones/e4react_<version>.jsonl, .log.jsonl (acciones, páginas, razón y segundos) y .fichas.jsonl.
Parada y reanudación: como en vigilancia.agente (predicciones/.parar, código de salida 3, última línea cortada y
--pendientes; ver vigilancia.prediccion).
"""
import argparse
import re
import time

import requests

from vigilancia import agente
from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia.herramientas import (BASE, PALABRAS_PARTE, Entorno, FueraDeListaBlanca, SinPresupuesto,
                                     slug)

ACCIONES = {
    "leer_mas": "leer_mas (la siguiente parte del documento que no has leído)",
    "seguir_enlace": "seguir_enlace (argumento: número de la norma citada)",
    "consultar_attack": "consultar_attack (argumento: consulta en inglés sobre la amenaza o el equipo; útil en "
                        "avisos de ciberseguridad)",
    "responder": "responder (ya tienes suficiente)",
}
MAX_OBS = 450     # palabras por observación que vuelven al modelo (contexto de 8.192 tokens)
MAX_ENLACES = 15  # normas citadas que se muestran
N_GRAMA = 5       # una palabra de la página ya se leyó si está en un 5-grama del recorte o del título
MIN_TRAMO = 5     # tramos sin leer más cortos se ignoran (diferencias de formato en los bordes)
RECORDATORIO = 150  # palabras del recorte que se repiten desde el segundo paso


def resumen_perfil(p, cfg=None):
    """El perfil en pocas líneas para el prompt de las acciones: descripción, áreas con prioridad y proyectos.

    En la ablación sin perfil es el mismo texto genérico del paso 2.

    Args:
        p: el perfil cargado.
        cfg: configuración de la versión (simulacion.py no la pasa).

    Returns:
        str: el resumen del perfil.
    """
    if cfg and cfg.get("sin_perfil"):  # ablación sin perfil: el mismo texto genérico del paso 2 (simulacion.py no pasa cfg)
        return cfg["perfil_generico"].strip()
    areas = "; ".join(f"{k} {a['nombre']} [{a['prioridad']}]" for k, a in p["areas"].items())
    proys = "; ".join(f"{x['id']} {x['nombre']}" for x in p["proyectos"])
    return f"{p['descripcion'].strip()}\nÁreas: {areas}\nProyectos: {proys}"


# ---------- Lectura ----------

def sin_leer(doc, cfg):
    """Palabras de la página del documento que el recorte (y el título) no mostraron, en orden.

    La página de la instantánea es el resumen (si hay) seguido del texto. Una palabra ya se leyó si está en un 5-grama
    que también aparece en el recorte o en el título; los tramos sin leer de menos de MIN_TRAMO palabras se ignoran.

    Args:
        doc: el documento.
        cfg: configuración de la versión (para el recorte).

    Returns:
        list[tuple]: [(posición en la página, palabra)].
    """
    pagina = agente.resumen(doc).split() + str(doc["texto"]).split()
    ref = f"{doc['titulo']} {agente.recortar(doc, cfg)}".lower().split()
    vistos = {tuple(ref[i:i + N_GRAMA]) for i in range(len(ref) - N_GRAMA + 1)}
    bajo = [w.lower() for w in pagina]
    leida = [False] * len(pagina)
    for i in range(len(bajo) - N_GRAMA + 1):
        if tuple(bajo[i:i + N_GRAMA]) in vistos:
            leida[i:i + N_GRAMA] = [True] * N_GRAMA
    salida, tramo = [], []
    for j, (w, ya) in enumerate(zip(pagina, leida)):
        if not ya:
            tramo.append((j, w))
            continue
        if len(tramo) >= MIN_TRAMO:
            salida += tramo
        tramo = []
    return salida + (tramo if len(tramo) >= MIN_TRAMO else [])


def unir(trozo):
    """Texto de [(posición, palabra)], con […] donde se salta algo que ya estaba en el recorte.

    Args:
        trozo: pares (posición en la página, palabra), en orden.

    Returns:
        str: las palabras unidas.
    """
    L, previa = [], None
    for j, w in trozo:
        if previa is not None and j != previa + 1:
            L.append("[…]")
        L.append(w)
        previa = j
    return " ".join(L)


def recortar_obs(texto):
    """Recorta una observación a MAX_OBS palabras, para que quepa en el contexto.

    Args:
        texto: la observación.

    Returns:
        str: el texto recortado, con " […]" al final si se cortó.
    """
    w = texto.split()
    return " ".join(w[:MAX_OBS]) + (" […]" if len(w) > MAX_OBS else "")


# ---------- Ciclo ReAct ----------

def mensajes_accion(doc, p, cfg, quedan, enlaces, leidas, obs, posibles, paso=0):
    """Los mensajes de un paso del ciclo, en el que el modelo elige la siguiente acción.

    El primer paso ve el recorte completo; desde el segundo, solo sus primeras RECORDATORIO palabras.

    Args:
        doc: el documento.
        p: el perfil cargado.
        cfg: configuración de la versión.
        quedan: palabras de la página que todavía no leyó.
        enlaces: normas citadas en el documento (de Entorno.leer_documento).
        leidas: posiciones de las normas citadas que ya leyó.
        obs: lo reunido en los pasos anteriores.
        posibles: las acciones que se ofrecen.
        paso: número del paso, desde 0.

    Returns:
        list[dict]: los mensajes del chat (sistema y usuario).
    """
    estado = f"quedan unas {quedan} palabras sin leer" if quedan else "ya lo leíste completo"
    texto = agente.recortar(doc, cfg)
    if paso > 0:  # desde el segundo paso no se repite todo el recorte (hasta unos 3.000 tokens por paso)
        w = texto.split()
        texto = " ".join(w[:RECORDATORIO]) + (" […] (el resto del recorte ya lo leíste)" if len(w) > RECORDATORIO else "")
    normas = ""
    if "seguir_enlace" in posibles:
        lista = "\n".join(f"  [{i}] {e['texto']}{' (ya la leíste)' if i in leidas else ''}"
                          for i, e in enumerate(enlaces[:MAX_ENLACES]))
        normas = f"\nNormas citadas en el documento (para seguir_enlace):\n{lista}\n"
    hist = "\n\n".join(obs) or "(todavía nada)"
    menu = " · ".join(ACCIONES[a] for a in posibles)
    usuario = f"""Vas a calificar si este documento es relevante para la empresa. Antes puedes usar herramientas para
reunir lo que te falte. Cada lectura gasta presupuesto: úsalas solo si cambian tu decisión.

## Empresa
{resumen_perfil(p, cfg)}

## Documento (lo que ya leíste; {estado})
Fuente: {doc['fuente']} | Título: {doc['titulo']}
{texto}
{normas}
## Lo que ya reuniste
{hist}

## Acciones
{menu}.
Devuelve un JSON con "pensamiento" (una frase), "accion" y "argumento" (vacío si no aplica)."""
    return [{"role": "system", "content": cfg["sistema"].strip()}, {"role": "user", "content": usuario}]


def esquema_accion(posibles):
    """Esquema JSON de un paso: pensamiento, acción (entre las posibles) y argumento.

    Args:
        posibles: las acciones que se ofrecen en este paso.

    Returns:
        dict: el esquema JSON.
    """
    return {"type": "object", "properties": {
        "pensamiento": {"type": "string", "maxLength": 300},
        "accion": {"type": "string", "enum": posibles},
        "argumento": {"type": "string", "maxLength": 200}},
        "required": ["pensamiento", "accion", "argumento"]}


def explorar(doc, p, cfg, sesion, pasos, presupuesto):
    """Ciclo ReAct sobre un documento.

    Abrir el documento cuesta una página. Si se acaba el presupuesto, el ciclo termina; si una acción falla (un enlace
    que no existe, una norma posterior a la fecha de corte), el error queda como observación y se sigue.

    Args:
        doc: el documento.
        p: el perfil cargado.
        cfg: configuración de la versión.
        sesion: requests.Session para el LLM.
        pasos: máximo de pasos (llamadas para elegir una acción).
        presupuesto: máximo de páginas.

    Returns:
        tuple: (observaciones, acciones elegidas, páginas visitadas).

    Raises:
        RuntimeError: si el servidor del LLM falla o no responde solo con el JSON (ver agente.llamar).
        requests.RequestException: si el servidor de la instantánea no responde.
    """
    ent = Entorno(presupuesto=presupuesto)
    url = f"{BASE}doc/{slug(doc['doc_id'])}.html"
    enlaces = ent.leer_documento(url)["enlaces"]   # abrir el documento cuesta una página (la parte 1)
    pend, pos, abiertas, leidas = sin_leer(doc, cfg), 0, {1}, set()
    n_enlaces = min(len(enlaces), MAX_ENLACES)
    obs, acciones = [], []
    for paso in range(pasos):
        posibles = [a for a in ACCIONES
                    if not (a == "leer_mas" and pos >= len(pend))
                    and not (a == "seguir_enlace" and len(leidas) >= n_enlaces)
                    and not (a == "consultar_attack" and cfg.get("sin_attack"))]
        if posibles == ["responder"]:
            break                                   # no hay nada que hacer: no se gasta una llamada
        _, a = agente.llamar(sesion, cfg, mensajes_accion(doc, p, cfg, len(pend) - pos, enlaces, leidas, obs,
                                                          posibles, paso), esquema_accion(posibles))
        acciones.append(a)
        try:
            if a["accion"] == "responder":
                break
            if a["accion"] == "leer_mas":
                trozo = pend[pos:pos + MAX_OBS]
                for parte in sorted({j // PALABRAS_PARTE + 1 for j, _ in trozo} - abiertas):
                    ent.leer_documento(url, parte)  # cada parte nueva de la página gasta presupuesto
                    abiertas.add(parte)
                pos += len(trozo)
                obs.append(f"Siguiente parte del documento: {unir(trozo)}")
            elif a["accion"] == "seguir_enlace":
                m = re.search(r"\d+", a["argumento"])
                i = int(m.group()) if m else -1
                if i in leidas:
                    obs.append(f"seguir_enlace: ya leíste la norma [{i}].")
                    continue
                x = ent.seguir_enlace(url, i)
                leidas.add(i)
                obs.append(f"Norma citada [{i}] «{x['titulo']}» ({x['fecha']}): {recortar_obs(x['texto'])}")
            elif a["accion"] == "consultar_attack":
                pas = ent.recuperar_contexto(a["argumento"] or doc["titulo"])
                obs.append("ATT&CK for ICS:\n" + "\n".join(f"- {recortar_obs(x)}" for x in pas))
        except SinPresupuesto as e:
            obs.append(f"Sin presupuesto: {e}")
            break
        except (IndexError, ValueError, FueraDeListaBlanca) as e:
            obs.append(f"{a['accion']} falló: {e}")
    return obs, acciones, ent.paginas


# ---------- Reutilización ----------

class Base:
    """Salidas de una versión sin herramientas (predicciones/e4_<version>.*) que se pueden copiar.

    Se pueden copiar porque el prompt sería idéntico: la ficha (paso 1) y la nota cuando el modelo no reunió nada
    (paso 2 sin contexto).
    """

    def __init__(self, version, cfg):
        """Lee las predicciones, el log y las fichas de `version` y compara sus parámetros con los de esta versión.

        Args:
            version: la versión sin herramientas de la que se copia (--reusar).
            cfg: configuración de la versión que se corre.

        Raises:
            SystemExit: si `version` no está en config/agente.yaml (ver agente.cargar_config).
        """
        self.version, self.cfg, self.cfg_b = version, cfg, agente.cargar_config(version)
        ruta = pf.RAIZ / "predicciones" / f"e4_{version}.jsonl"
        self.pred = {(r["doc_id"], r["perfil"]): r for r in prediccion.leer(ruta)}
        self.log = {(r["doc_id"], r["perfil"]): r for r in prediccion.leer(ruta.with_suffix(".log.jsonl"))}
        rf = ruta.with_suffix(".fichas.jsonl")
        self.fichas = {r["doc_id"]: r["ficha"] for r in prediccion.leer(rf)} if rf.exists() else {}
        self.mismos = all(cfg.get(c) == self.cfg_b.get(c) for c in agente.PARAMETROS)
        # v3_qwen3_razona: `razonar` solo cambia la nota, así que se copian las fichas pero ninguna nota
        self.mismas_notas = all(cfg.get(c) == self.cfg_b.get(c) for c in agente.PARAMETROS_NOTA)

    def ficha(self, d):
        """La ficha de la versión base, si el paso 1 sería idéntico en esta versión.

        Args:
            d: el documento.

        Returns:
            dict | None: la ficha; None si no se puede copiar.
        """
        f = self.fichas.get(d["doc_id"])
        if (f is None or not self.mismos or agente.mensajes_ficha(d, self.cfg) != agente.mensajes_ficha(d, self.cfg_b)
                or agente.esquema_ficha(d, self.cfg) != agente.esquema_ficha(d, self.cfg_b)):
            return None
        return f

    def nota(self, d, k, p, ficha):
        """La nota de la versión base, si el paso 2 sin contexto sería idéntico en esta versión.

        Args:
            d: el documento.
            k: letra del perfil.
            p: el perfil cargado.
            ficha: la ficha que usa esta versión; tiene que ser la misma de la base.

        Returns:
            tuple | None: (registro, log marcado con "reusado_de"); None si no se puede copiar.
        """
        clave = (d["doc_id"], k)
        if (not self.mismos or not self.mismas_notas or clave not in self.pred or clave not in self.log
                or self.fichas.get(d["doc_id"]) != ficha
                or agente.mensajes(d, p, self.cfg, ficha) != agente.mensajes(d, p, self.cfg_b, ficha)
                or agente.esquema(p, self.cfg) != agente.esquema(p, self.cfg_b)):
            return None
        return dict(self.pred[clave]), {**self.log[clave], "reusado_de": self.version}


def main():
    """Corre el agente con herramientas sobre los documentos pedidos y escribe la predicción, el log y las fichas.

    Continúa donde iba. Con --reusar copia de la versión sin herramientas la ficha y, si el modelo no reunió nada, la
    nota.

    Raises:
        SystemExit: si se pide --solo-cisa-t4 sin --reusar o test sin --confirmo-test, si el servidor no sirve el
            modelo, tras --max-errores errores seguidos o si se pidió parar (código 3).
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--piloto", type=int, default=20)
    ap.add_argument("--particion", choices=["dev", "test"])
    ap.add_argument("--confirmo-test", action="store_true")
    ap.add_argument("--ids")
    ap.add_argument("--perfiles", default="A,B")
    ap.add_argument("--version", help="versión de config/agente.yaml (p. ej. v3 o v3_sin_attack)")
    ap.add_argument("--pasos", type=int, default=3)
    ap.add_argument("--presupuesto", type=int, default=6, help="páginas por (documento, perfil)")
    ap.add_argument("--reusar", help="versión sin herramientas de la que se copian la ficha y la nota cuando el "
                                     "prompt sería idéntico (p. ej. v3)")
    ap.add_argument("--max-errores", type=int, default=5,
                    help="se detiene tras estos errores seguidos (p. ej., se cayó un servidor)")
    ap.add_argument("--solo-cisa-t4", action="store_true",
                    help="solo avisos de CISA y documentos con T4 en la ficha de --reusar (ablación sin ATT&CK)")
    ap.add_argument("--pendientes", action="store_true",
                    help="solo cuenta lo que falta, sin escribir nada ni llamar al LLM (lo usa scripts/corrida)")
    args = ap.parse_args()

    cfg = agente.cargar_config(args.version)
    out = pf.RAIZ / "predicciones" / f"e4react_{cfg['version']}.jsonl"
    out_log, out_fichas = out.with_suffix(".log.jsonl"), out.with_suffix(".fichas.jsonl")
    base = Base(args.reusar, cfg) if args.reusar else None
    docs = agente.seleccionar(args)
    if args.solo_cisa_t4:
        if not base:
            raise SystemExit("--solo-cisa-t4 toma las áreas de la ficha de --reusar: falta --reusar")
        t4 = {i for i, f in base.fichas.items() if "T4" in f.get("areas", [])}
        docs = docs[(docs["fuente"] == "cisa") | docs["doc_id"].isin(t4)]
    perfiles = {k: pf.cargar(k) for k in args.perfiles.split(",")}
    if args.pendientes:
        prediccion.contar_pendientes(out, docs["doc_id"], perfiles)
        return
    prediccion.parar_si_pedido()
    out.parent.mkdir(exist_ok=True)
    for ruta in (out, out_log, out_fichas):  # por si el PC se apagó a mitad de una línea
        prediccion.reparar(ruta)
    hechos = {(r["doc_id"], r["perfil"]) for r in prediccion.leer(out)} if out.exists() else set()
    fichas = {r["doc_id"]: r["ficha"] for r in prediccion.leer(out_fichas)} if out_fichas.exists() else {}
    tareas = [(d, k) for _, d in docs.iterrows() for k in perfiles if (d["doc_id"], k) not in hechos]
    print(f"{len(tareas)} evaluaciones pendientes ({len(hechos)} ya hechas) -> {out}", flush=True)
    if tareas:  # que el servidor sirva el modelo de esta versión (`modelo` en config/agente.yaml)
        print(f"Modelo: {cfg.get('modelo')} (el servidor se anuncia como {agente.verificar_modelo(cfg)})", flush=True)

    seguidos = 0
    with requests.Session() as s, open(out, "a", encoding="utf-8", errors="replace") as f, \
            open(out_log, "a", encoding="utf-8", errors="replace") as fl, \
            open(out_fichas, "a", encoding="utf-8", errors="replace") as ff:
        for i, (d, k) in enumerate(tareas, 1):
            prediccion.parar_si_pedido(f"Van {i - 1} de {len(tareas)} evaluaciones de esta corrida.")
            t = time.time()
            try:
                ficha = None
                if cfg.get("ficha_previa"):  # una ficha por documento, compartida por los perfiles y guardada
                    if d["doc_id"] not in fichas:
                        ficha_b = base.ficha(d) if base else None
                        fichas[d["doc_id"]] = ficha_b or agente.hacer_ficha(d, cfg, s)
                        prediccion.agregar(ff, {"doc_id": d["doc_id"], "ficha": fichas[d["doc_id"]],
                                                **({"reusado_de": base.version} if ficha_b else {})})
                    ficha = fichas[d["doc_id"]]
                obs, acciones, paginas = explorar(d, perfiles[k], cfg, s, args.pasos, args.presupuesto)
                copia = base.nota(d, k, perfiles[k], ficha) if base and not obs else None
                if copia:
                    reg, log = copia
                    reg["paginas_visitadas"] = paginas
                else:
                    reg, log = agente.evaluar(d, k, perfiles[k], cfg, s, ficha, "\n\n".join(obs) or None, paginas)
            except Exception as e:  # una falla no detiene la corrida; se reintenta al volver a correr
                print(f"[{i}/{len(tareas)}] {d['doc_id']} {k}: ERROR {e}", flush=True)
                seguidos += 1
                if seguidos >= args.max_errores:
                    raise SystemExit(f"{seguidos} errores seguidos (¿se cayó el servidor del LLM o el de la "
                                     f"instantánea?); al volver a correr, continúa donde iba")
                continue
            seguidos = 0
            log.update({"version": cfg["version"], "acciones": acciones, "paginas": paginas,
                        "segundos": round(time.time() - t, 1)})
            prediccion.agregar(fl, log)
            prediccion.agregar(f, reg)   # al final: es la línea que marca la evaluación como hecha
            print(f"[{i}/{len(tareas)}] {d['doc_id']} {k}: {[a['accion'] for a in acciones]} -> "
                  f"{log['relevancia_generada']} p={reg['p_relevante']:.2f} ({paginas} pág., {log['segundos']} s"
                  f"{', nota de ' + base.version if copia else ''})", flush=True)


if __name__ == "__main__":
    main()
