"""
Agente (E4), modo bajo demanda: evalúa cada (documento, perfil) con el LLM local (vigilancia.servidor_llm).

Esta versión hace una sola llamada por documento y perfil, con el perfil completo, la escala y las reglas
de config/agente.yaml y el documento recortado (normativa: encabezado + parte resolutiva). Es la base del
agente y, a la vez, la ablación "sin ReAct" del PLAN; las herramientas (ATT&CK, seguir enlaces, leer más)
se agregan encima.

De la respuesta JSON se toman áreas, proyectos, tipo y fragmentos. La relevancia sale de los logprobs del
dígito 1–5: score = puntaje esperado, p_relevante = P(4) + P(5) (PLAN, "Puntaje del agente"). La decisión
usa los umbrales provisionales de config/agente.yaml hasta calibrarlos en dev.

Uso:   python -m vigilancia.agente --piloto 20              # 20 documentos del piloto, estratificados
       python -m vigilancia.agente --particion dev          # todos los de dev
       python -m vigilancia.agente --ids ids.txt
Versiones (config/agente.yaml): v1 una llamada; v2 el modelo clasifica alcance, equipo y destinatario antes de
la nota; v3 primero una "ficha" del documento sin ver el perfil (alcance, equipo, áreas, tipo) y después la nota
por perfil con esa ficha como dato.

Salidas: predicciones/e4_<version>.jsonl (formato común), predicciones/e4_<version>.log.jsonl (razón,
relevancia generada, verificación de fragmentos, tiempos) y, en v3, .fichas.jsonl. Si se interrumpe, continúa
donde iba.
"""
import argparse
import json
import math
import re
import time
import unicodedata
from pathlib import Path

import pandas as pd
import requests
import yaml

from vigilancia import perfiles as pf
from vigilancia import prediccion

CONFIG = pf.RAIZ / "config" / "agente.yaml"


# ---------- Prompt ----------

def bloque_perfil(p):
    L = [p["descripcion"].strip(), "", "Áreas de interés (P = prioritaria, S = secundaria, – = no le interesa):"]
    for k, a in p["areas"].items():
        L.append(f"- {k} {a['nombre']} [{a['prioridad']}]: {a['descripcion'].strip()}")
    L += ["", "Proyectos:"]
    for pr in p["proyectos"]:
        L.append(f"- {pr['id']} {pr['nombre']}: {pr['descripcion'].strip()} (áreas {', '.join(pr['areas'])})")
    return "\n".join(L)


def recortar(doc, cfg):
    """Texto que lee el modelo. Normativa: encabezado y parte resolutiva (PLAN, riesgo de contexto)."""
    palabras = str(doc["texto"]).split()
    lec = cfg["lectura"]
    if doc["fuente"] in ("creg", "cno"):
        texto = str(doc["texto"])
        m = re.search(r"R\s?E\s?S\s?U\s?E\s?L\s?V\s?E|ACUERDA", texto)
        inicio = " ".join(palabras[: lec["normativa_inicio"]])
        if m and len(texto[: m.start()].split()) > lec["normativa_inicio"]:
            resuelve = " ".join(texto[m.start():].split()[: lec["normativa_resuelve"]])
            return f"{inicio} […] {resuelve}"
        return " ".join(palabras[: lec["normativa_inicio"] + lec["normativa_resuelve"]])
    return " ".join(palabras[: lec["max_palabras"]])


def bloque_documento(doc, cfg):
    return f"""## Documento
Fuente: {doc['fuente']} | Fecha: {doc.get('fecha') or doc.get('anio') or 's. f.'}
Título: {doc['titulo']}
Texto: {recortar(doc, cfg)}"""


def mensajes_ficha(doc, cfg):
    """v3, paso 1: ficha del documento sin ver ningún perfil (el perfil sesgaba la clasificación del equipo)."""
    f = cfg["ficha"]
    usuario = f"""Clasifica este documento externo del sector eléctrico, sin pensar en ninguna empresa en particular.

## Alcance
{f['alcance'].strip()}

## Equipo afectado (solo avisos de vulnerabilidad)
{f['equipo'].strip()}

## Áreas (de qué trata el documento; varias o ninguna)
{f['areas'].strip()}

## Tipos de hallazgo
{cfg['tipos'].strip()}

{bloque_documento(doc, cfg)}

## Respuesta
JSON con "alcance", "equipo", "areas" y "tipo" (el tipo que tendría si fuera relevante; no uses "ninguno")."""
    return [{"role": "system", "content": f["sistema"].strip()}, {"role": "user", "content": usuario}]


def mensajes(doc, p, cfg, ficha=None):
    if ficha:
        nombres = {"alcance": "Alcance", "equipo": "Equipo afectado", "areas": "Áreas", "tipo": "Tipo"}
        clasif = "\n".join(f"- {nombres[k]}: {', '.join(v) if isinstance(v, list) else v}" for k, v in ficha.items())
        previa = f"\n## Clasificación previa del documento (hecha sin mirar a la empresa; tómala como cierta)\n{clasif}\n"
        respuesta = """Devuelve un JSON con: "destinatario" (a quién de la empresa le enviarías el documento; "ninguno" si a
nadie), "razon" (una o dos frases sobre por qué le importa o no a la empresa), "relevancia" (1 a 5, aplicando las
reglas a la clasificación previa), "proyectos" (ids de los proyectos a los que afecta; vacío si ninguno) y
"fragmentos" (de 1 a 3 frases copiadas textualmente del documento que sustenten la relevancia)."""
    else:
        previa = ""
        respuesta = f"""Devuelve un JSON.{previos(p, cfg)} Luego: "razon" (una o dos frases sobre por qué el documento le importa o no a la empresa),
"relevancia" (1 a 5), "areas" (áreas T1–T6 de las que trata el documento, aunque no le interesen a la empresa),
"proyectos" (ids de los proyectos de la empresa a los que afecta; vacío si ninguno), "tipo" y
"fragmentos" (de 1 a 3 frases copiadas textualmente del documento que sustenten la relevancia)."""
    usuario = f"""## Perfil de la empresa
{bloque_perfil(p)}

## Escala de relevancia para la empresa
{cfg['escala'].strip()}

Reglas:
{cfg['reglas'].strip()}

## Tipos de hallazgo
{cfg['tipos'].strip()}
{previa}
{bloque_documento(doc, cfg)}

## Respuesta
{respuesta}"""
    return [{"role": "system", "content": cfg["sistema"].strip()}, {"role": "user", "content": usuario}]


ALCANCES = ["norma_general", "acto_particular_de_otra_empresa", "aviso_de_vulnerabilidad", "investigacion", "otro"]
EQUIPOS = ["redes_electricas", "generacion_renovable", "automatizacion_generica", "software_oficina_o_diseno",
           "otro_sector", "no_aplica"]


def destinatarios(p):
    return [x["id"] for x in p["proyectos"]] + ["regulacion", "ciberseguridad", "operacion", "ninguno"]


def previos(p, cfg):
    """v2: campos que el modelo llena antes de la nota, para que aplique las reglas."""
    if not cfg.get("campos_previos"):
        return ""
    return f"""
Primero clasifica: "alcance" ({", ".join(ALCANCES)}); "equipo" (solo para avisos de vulnerabilidad:
{", ".join(EQUIPOS[:-1])}; si no es un aviso, no_aplica); "destinatario" (a quién de la empresa le enviarías el
documento: {", ".join(destinatarios(p))}). Después aplica las reglas con esa clasificación."""


def esquema_ficha():
    return {"type": "object", "properties": {
        "alcance": {"type": "string", "enum": ALCANCES}, "equipo": {"type": "string", "enum": EQUIPOS},
        "areas": {"type": "array", "items": {"type": "string", "enum": list(pf.AREAS)}, "maxItems": 6},
        "tipo": {"type": "string", "enum": list(pf.taxonomia()["tipos_hallazgo"])}},
        "required": ["alcance", "equipo", "areas", "tipo"]}


def esquema(p, cfg):
    tipos = list(pf.taxonomia()["tipos_hallazgo"]) + ["ninguno"]
    if cfg.get("ficha_previa"):  # v3, paso 2: áreas y tipo vienen de la ficha
        return {"type": "object", "properties": {
            "destinatario": {"type": "string", "enum": destinatarios(p)},
            "razon": {"type": "string", "maxLength": 400},
            "relevancia": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
            "proyectos": {"type": "array", "items": {"type": "string", "enum": [x["id"] for x in p["proyectos"]]},
                          "maxItems": 2},
            "fragmentos": {"type": "array", "items": {"type": "string", "maxLength": 400}, "minItems": 1,
                           "maxItems": 3}},
            "required": ["destinatario", "razon", "relevancia", "proyectos", "fragmentos"]}
    props = {}
    if cfg.get("campos_previos"):
        props = {"alcance": {"type": "string", "enum": ALCANCES}, "equipo": {"type": "string", "enum": EQUIPOS},
                 "destinatario": {"type": "string", "enum": destinatarios(p)}}
    return {"type": "object", "properties": {**props,
        "razon": {"type": "string", "maxLength": 400},
        "relevancia": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "areas": {"type": "array", "items": {"type": "string", "enum": list(pf.AREAS)}, "maxItems": 6},
        "proyectos": {"type": "array", "items": {"type": "string", "enum": [x["id"] for x in p["proyectos"]]},
                      "maxItems": 2},
        "tipo": {"type": "string", "enum": tipos},
        "fragmentos": {"type": "array", "items": {"type": "string", "maxLength": 400}, "minItems": 1,
                       "maxItems": 3}},
        "required": list(props) + ["razon", "relevancia", "areas", "proyectos", "tipo", "fragmentos"]}


# ---------- Respuesta ----------

def probs_relevancia(logprobs):
    """Distribución sobre 1–5 en el token del dígito que sigue a "relevancia":."""
    texto = ""
    for tok in logprobs:
        if re.search(r'"relevancia"\s*:\s*$', texto) and tok["token"].strip() in list("12345"):
            p = {k: 0.0 for k in range(1, 6)}
            for alt in tok["top_logprobs"]:
                if alt["token"].strip() in list("12345"):
                    p[int(alt["token"].strip())] += math.exp(alt["logprob"])
            s = sum(p.values())
            return {k: v / s for k, v in p.items()} if s else None
        texto += tok["token"]
    return None


def normalizar(s):
    s = unicodedata.normalize("NFKC", s).replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def decidir(p, cfg):
    d = cfg["decision"]
    return "aceptar" if p >= d["t_alto"] else "descartar" if p <= d["t_bajo"] else "escalar"


def llamar(sesion, cfg, mensajes_, esquema_, logprobs=False):
    r = sesion.post(cfg["servidor"], timeout=600, json={
        "messages": mensajes_, "temperature": cfg["temperatura"], "max_tokens": cfg["max_tokens"],
        "response_format": {"type": "json_schema", "json_schema": {"name": "respuesta", "schema": esquema_}},
        **({"logprobs": True, "top_logprobs": 10} if logprobs else {})}).json()
    return r, json.loads(r["choices"][0]["message"]["content"])


def hacer_ficha(doc, cfg, sesion):
    return llamar(sesion, cfg, mensajes_ficha(doc, cfg), esquema_ficha())[1]


def evaluar(doc, perfil, p, cfg, sesion, ficha=None):
    t = time.time()
    r, salida = llamar(sesion, cfg, mensajes(doc, p, cfg, ficha), esquema(p, cfg), logprobs=True)
    if ficha:  # v3: áreas de la ficha; tipo de la ficha salvo que la nota sea 1 o 2 (guía v2, sección 4)
        salida["areas"] = ficha["areas"]
        salida["tipo"] = ficha["tipo"] if salida["relevancia"] >= 3 else "ninguno"
    probs = probs_relevancia(r["choices"][0]["logprobs"]["content"]) or {k: float(k == salida["relevancia"])
                                                                          for k in range(1, 6)}
    p_rel = probs[4] + probs[5]
    texto = normalizar(str(doc["texto"]) + " " + str(doc["titulo"]))
    ok = [normalizar(f) in texto for f in salida["fragmentos"]]
    reg = prediccion.registro(
        doc["doc_id"], perfil, score=sum(k * v for k, v in probs.items()), p_relevante=p_rel,
        areas=salida["areas"], proyectos=salida["proyectos"], tipo=salida["tipo"], decision=decidir(p_rel, cfg),
        fragmentos=[f for f, o in zip(salida["fragmentos"], ok) if o], paginas_visitadas=1)
    log = {"doc_id": doc["doc_id"], "perfil": perfil, "version": cfg["version"], "razon": salida["razon"],
           **{k: salida[k] for k in ("alcance", "equipo", "destinatario") if k in salida},
           **({"ficha": ficha} if ficha else {}),
           "relevancia_generada": salida["relevancia"], "probs": probs, "fragmentos_generados": salida["fragmentos"],
           "fragmentos_literales": ok, "segundos": round(time.time() - t, 1),
           "tokens": {k: r.get("timings", {}).get(k) for k in ("prompt_n", "predicted_n")}}
    return reg, log


# ---------- Selección y ejecución ----------

def seleccionar(args):
    m = pd.read_parquet(pf.RAIZ / "data" / "muestra.parquet")
    if args.ids:
        ids = [l.strip() for l in open(args.ids, encoding="utf-8") if l.strip()]
        return m[m["doc_id"].isin(ids)]
    if args.particion:
        if args.particion == "test" and not args.confirmo_test:
            raise SystemExit("Test se corre una sola vez, al final (PLAN). Agregue --confirmo-test para hacerlo.")
        return m[m["particion"] == args.particion]
    pil = m[m["piloto"]]
    if args.piloto >= len(pil):
        return pil
    # Estratificado por fuente, con semilla fija
    n = (pil["fuente"].value_counts(normalize=True) * args.piloto).round().astype(int)
    return pd.concat([g.sample(min(len(g), max(1, n.get(f, 0))), random_state=20261020)
                      for f, g in pil.groupby("fuente", observed=True)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--piloto", type=int, default=20)
    ap.add_argument("--particion", choices=["dev", "test"])
    ap.add_argument("--confirmo-test", action="store_true")
    ap.add_argument("--ids")
    ap.add_argument("--perfiles", default="A,B")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(CONFIG, encoding="utf-8"))
    out = pf.RAIZ / "predicciones" / f"e4_{cfg['version']}.jsonl"
    out_log = out.with_suffix(".log.jsonl")
    hechos = {(r["doc_id"], r["perfil"]) for r in prediccion.leer(out)} if out.exists() else set()
    docs = seleccionar(args)
    perfiles = {k: pf.cargar(k) for k in args.perfiles.split(",")}
    tareas = [(d, k) for _, d in docs.iterrows() for k in perfiles if (d["doc_id"], k) not in hechos]
    print(f"{len(tareas)} evaluaciones pendientes ({len(hechos)} ya hechas) -> {out}", flush=True)

    # v3: una ficha por documento, compartida por los dos perfiles y guardada para reanudar
    out_fichas = out.with_suffix(".fichas.jsonl")
    fichas = {}
    if out_fichas.exists():
        fichas = {r["doc_id"]: r["ficha"] for r in prediccion.leer(out_fichas)}

    out.parent.mkdir(exist_ok=True)
    with requests.Session() as s, open(out, "a", encoding="utf-8") as f, open(out_log, "a", encoding="utf-8") as fl, \
            open(out_fichas, "a", encoding="utf-8") as ff:
        for i, (d, k) in enumerate(tareas, 1):
            try:
                ficha = None
                if cfg.get("ficha_previa"):
                    if d["doc_id"] not in fichas:
                        fichas[d["doc_id"]] = hacer_ficha(d, cfg, s)
                        ff.write(json.dumps({"doc_id": d["doc_id"], "ficha": fichas[d["doc_id"]]},
                                            ensure_ascii=False) + "\n"); ff.flush()
                    ficha = fichas[d["doc_id"]]
                reg, log = evaluar(d, k, perfiles[k], cfg, s, ficha)
            except Exception as e:  # una falla no detiene la corrida; se reintenta al volver a correr
                print(f"[{i}/{len(tareas)}] {d['doc_id']} {k}: ERROR {e}", flush=True)
                continue
            f.write(json.dumps(reg, ensure_ascii=False) + "\n"); f.flush()
            fl.write(json.dumps(log, ensure_ascii=False) + "\n"); fl.flush()
            print(f"[{i}/{len(tareas)}] {d['doc_id']} {k}: {log['relevancia_generada']} "
                  f"p={reg['p_relevante']:.2f} {reg['decision']} ({log['segundos']} s)", flush=True)


if __name__ == "__main__":
    main()
