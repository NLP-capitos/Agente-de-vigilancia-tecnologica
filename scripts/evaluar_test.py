"""Evaluación única de test con un solo comando (docs/plan_entrega_29nov.md, §4.4; docs/PLAN.md, paso 8).

Solo lee JSONL ya hechos, el oro y los umbrales: no llama al LLM ni usa la GPU, y escribe solo en --out
(reportes/test/, que no se versiona).

Pasos:
  0  Verificación: que estén anotaciones/oro.csv y los JSONL del bloque "Qué se evalúa" (abajo), con su cobertura de
     test (420) y de los 108 sensibles dirigidos (data/muestra_sensibles.csv), y lo necesario para fijar cada umbral en
     dev. Lista lo que falta y se detiene, salvo con --forzar (lo que falte se salta o se evalúa con lo que haya, y
     queda anotado en el resumen).
  1  Umbrales de dev. El del agente, congelado (umbrales/e4_v3_qwen3.json). Los demás, como vigilancia.resultados:
     isotónica y F1 máximo con el oro del consenso de dev; SetFit y XLM-R, con su validación cruzada en dev. Quedan en
     <out>/umbrales_dev/.
  2  PI1 (vigilancia.evaluate) en las 420 de test: ponderado por el peso de inclusión y sin ponderar.
  3  Ablaciones: el agente frente a sin perfil, solo título y resumen y con ReAct, en las 420; y ReAct sin ATT&CK en
     los avisos de CISA y los documentos con T4 en la ficha del agente (el subconjunto de react --solo-cisa-t4).
  4  PI2 en los sensibles según el oro (relevantes para un perfil y no para el otro): solo test, y test + los 108.
  5  Robustez (vigilancia.robustez): temporal, entre fuentes e idioma, en las 420.
  6  Calibración y escalamiento del agente en las 420, con la curva, t_bajo, t_alto y costos congelados en dev.
  7  Tablas y figuras (vigilancia.resultados --incluir-test --oro-test ... --ponderar) en las 420, más la figura de
     PI2 con los 108.
  8  Control: etiquetas de Claude (anotaciones/claude_test.csv) frente al oro en los mismos documentos (κ binario).
  Al final, <out>/resumen.md: md5 del oro y de cada JSONL, conteos del oro, umbrales y qué archivo va a cada tabla.

Por qué las 420 y no las 528: los 108 son una selección dirigida, sin peso de inclusión (bitácora, "Lote dirigido").
PI1, ablaciones, robustez y escalamiento van en la muestra aleatoria; PI2 se reporta con y sin los 108.

--dev: la misma cadena en dev (oro del consenso de dev, sus 180 documentos y los JSONL de dev de SetFit y XLM-R), sin
--confirmo-test, para probarla sin tocar test. Los umbrales salen de los mismos datos (optimista): solo prueba que todo
corre. No hay lote dirigido, así que lo que lo usa se salta; el control usa anotaciones/claude_dev.csv.

Uso (entorno NLP, desde cualquier carpeta):
  python scripts/evaluar_test.py --solo-verificar     # qué falta, sin evaluar nada
  python scripts/evaluar_test.py                      # la evaluación única -> reportes/test/
  python scripts/evaluar_test.py --forzar             # sigue aunque falte algo
  python scripts/evaluar_test.py --dev                # prueba en dev -> reportes/test_dev/ (o --out <carpeta>)
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from vigilancia import calibracion  # noqa: E402
from vigilancia import evaluate as ev  # noqa: E402
from vigilancia import prediccion  # noqa: E402
from vigilancia import resultados as res  # noqa: E402
from vigilancia.perfiles import PERFILES  # noqa: E402

# ======================== Qué se evalúa (editar aquí si cambia un nombre) ========================
# Nombre del JSONL en predicciones/ (sin .jsonl) -> etiqueta en las figuras y lo que se le exige:
#   test       "todo": las 420 de test. "cisa_t4": solo los avisos de CISA y los documentos con T4 en la ficha del
#              agente (así se corrió ReAct sin ATT&CK: react --solo-cisa-t4)
#   dirigidos  True si debe cubrir los 108 sensibles dirigidos (PI2 con el lote dirigido)
#   dev        JSONL de dev con que se fija el umbral, si no es el mismo archivo. SetFit y XLM-R: su validación
#              cruzada, porque el archivo de test trae dev predicho por el modelo final, que se entrenó con dev
AGENTE = "e4_v3_qwen3"
NIVEL1 = {
    "e1":                   {"etiqueta": "E1 léxico", "test": "todo", "dirigidos": True},
    "e2_sin_sensibles":     {"etiqueta": "E2 TF-IDF", "test": "todo", "dirigidos": True},
    "e3":                   {"etiqueta": "E3 semántico", "test": "todo", "dirigidos": True},
    "reranker":             {"etiqueta": "Reranker", "test": "todo", "dirigidos": True},
    "setfit_consenso_test": {"etiqueta": "SetFit", "test": "todo", "dirigidos": True, "dev": "setfit_consenso"},
    "xlmr_consenso_test":   {"etiqueta": "XLM-R", "test": "todo", "dirigidos": True, "dev": "xlmr_consenso"},
    AGENTE:                 {"etiqueta": "Agente", "test": "todo", "dirigidos": True},
}
ABLACIONES = {   # cada una se compara con el agente (sin ReAct)
    "e4_v3_qwen3_sin_perfil":      {"etiqueta": "Sin perfil", "test": "todo", "dirigidos": True},
    "e4_v3_qwen3_titulo_resumen":  {"etiqueta": "Solo título y resumen", "test": "todo", "dirigidos": False},
    "e4react_v3_qwen3":            {"etiqueta": "Con ReAct", "test": "todo", "dirigidos": False},
    "e4react_v3_qwen3_sin_attack": {"etiqueta": "Con ReAct, sin ATT&CK", "test": "cisa_t4", "dirigidos": False},
}
CONTROL_PI2 = "e4_v3_qwen3_sin_perfil"                                # la ablación sin perfil es el control de PI2
CISA_T4 = [AGENTE, "e4react_v3_qwen3", "e4react_v3_qwen3_sin_attack"]  # lo que se compara en CISA y T4
ROBUSTEZ = list(NIVEL1)                                               # enfoques de los ejes de robustez
# --dev: en lugar de los JSONL de test, el primero que exista de estos (la validación cruzada con el oro del consenso
# o, si aún no está, la anterior), como vigilancia.resultados
EN_DEV = {"setfit_consenso_test": ("setfit_consenso", "setfit_humano_claude_lotes"),
          "xlmr_consenso_test": ("xlmr_consenso", "xlmr")}
# ===================================================================================================

DIR_PRED = RAIZ / "predicciones"
UMBRALES_AGENTE = RAIZ / "umbrales" / f"{AGENTE}.json"     # congelados en dev (plan de cierre, §0)
ORO_TEST = RAIZ / "anotaciones" / "oro.csv"
ORO_DEV = RAIZ / "predicciones" / "oro_dev_consenso.csv"
IDS_DEV = RAIZ / "predicciones" / "ids_dev_consenso.txt"
SENSIBLES = RAIZ / "data" / "muestra_sensibles.csv"
CLAUDE_TEST = RAIZ / "anotaciones" / "claude_test.csv"
CLAUDE_DEV = RAIZ / "anotaciones" / "claude_dev.csv"
META_SENSIBLES = 140   # decisión del 20 oct: al menos 140 sensibles al perfil en test (con los dirigidos)
MAX_AVISOS = 8         # avisos de cada paso que se copian al resumen; el resto queda en su log


@dataclass
class Config:
    """Lo que cambia entre la evaluación de test y la prueba en dev (--dev).

    Attributes:
        es_test: True en test: --confirmo-test, resultados con --incluir-test y los pasos del lote dirigido.
        out: carpeta de salida.
        oro: oro de los documentos que se evalúan.
        ids_eval: las 420 de test (en --dev, los 180 de dev).
        ids_dirigidos: los 108 sensibles dirigidos (vacío en --dev).
        oro_dev: oro con que se fijan los umbrales.
        ids_dev: sus documentos.
        nivel1: enfoques de PI1, como NIVEL1.
        ablaciones: variantes del agente, como ABLACIONES.
        claude: etiquetas de Claude para el control.
        robustez: enfoques de los ejes de robustez.
        dir_pred: carpeta de las predicciones.
    """
    es_test: bool         # True: --confirmo-test, resultados con --incluir-test y los pasos del lote dirigido
    out: Path
    oro: Path             # oro de los documentos que se evalúan
    ids_eval: list        # las 420 de test (en --dev, los 180 de dev)
    ids_dirigidos: list   # los 108 sensibles dirigidos (vacío en --dev)
    oro_dev: Path         # oro con que se fijan los umbrales
    ids_dev: list         # sus documentos
    nivel1: dict
    ablaciones: dict
    claude: Path          # etiquetas de Claude para el control
    robustez: list = field(default_factory=list)
    dir_pred: Path = DIR_PRED


# ---------- Utilidades ----------

def leer_ids(ruta):
    """doc_id de un archivo de texto, uno por línea.

    Args:
        ruta: el archivo.

    Returns:
        list[str]: los doc_id, sin las líneas vacías.
    """
    with open(ruta, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip()]


def escribir_ids(ruta, ids):
    """Escribe los doc_id ordenados, uno por línea; crea la carpeta si falta.

    Args:
        ruta: archivo de salida (Path).
        ids: los doc_id.

    Returns:
        Path: la misma ruta, para pasarla a los comandos.
    """
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("".join(f"{i}\n" for i in sorted(ids)), encoding="utf-8")
    return ruta


def rel(p):
    """La ruta relativa a la raíz del proyecto si está dentro (así los comandos impresos se leen y se repiten).

    Args:
        p: la ruta.

    Returns:
        str: la ruta relativa, o la absoluta si está fuera del proyecto.
    """
    p = Path(p).resolve()
    try:
        return str(p.relative_to(RAIZ))
    except ValueError:
        return str(p)


def md5(ruta):
    """md5 de un archivo, leído por bloques de 1 MB.

    Args:
        ruta: el archivo.

    Returns:
        str: el md5 en hexadecimal.
    """
    h = hashlib.md5()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def ruta_pred(cfg, nombre):
    """Ruta del JSONL de un enfoque en la carpeta de predicciones.

    Args:
        cfg: la configuración (Config).
        nombre: nombre del enfoque, sin .jsonl.

    Returns:
        Path: <dir_pred>/<nombre>.jsonl.
    """
    return cfg.dir_pred / f"{nombre}.jsonl"


def existe(ruta):
    """Si el archivo existe y no está vacío.

    Args:
        ruta: el archivo (Path).

    Returns:
        bool: True si existe y tiene algo.
    """
    return ruta.exists() and ruta.stat().st_size > 0


def ejemplos(ids, n=3):
    """Los primeros doc_id en orden, para los mensajes de lo que falta.

    Args:
        ids: los doc_id.
        n: cuántos se muestran.

    Returns:
        str: los n primeros separados por coma, con "…" si hay más.
    """
    ids = sorted(ids)
    return ", ".join(ids[:n]) + (", …" if len(ids) > n else "")


def docs_por_perfil(ruta):
    """{perfil: set de doc_id con predicción} y si hay (documento, perfil) repetidos.

    Args:
        ruta: JSONL de un enfoque.

    Returns:
        tuple: ({perfil: set de doc_id}, True si algún (documento, perfil) está repetido).
    """
    por = {k: set() for k in PERFILES}
    n = 0
    for r in prediccion.leer(ruta):
        if r.get("perfil") in por:
            por[r["perfil"]].add(r["doc_id"])
            n += 1
    return por, n != sum(len(v) for v in por.values())


def ids_cisa_t4(ids):
    """Los avisos de CISA y los documentos con T4 en la ficha del agente, entre ids.

    Es el subconjunto de vigilancia.react --solo-cisa-t4 (ablación sin ATT&CK).

    Args:
        ids: documentos entre los que se busca.

    Returns:
        list[str] | None: los doc_id ordenados, o None si no está el archivo de fichas del agente.
    """
    ruta = DIR_PRED / f"{AGENTE}.fichas.jsonl"
    if not ruta.exists():
        return None
    fuente = pd.read_csv(RAIZ / "data" / "muestra.csv", usecols=["doc_id", "fuente"]).set_index("doc_id")["fuente"]
    fichas = {r["doc_id"]: r.get("ficha") or {} for r in prediccion.leer(ruta)}   # si se repite, vale la última
    t4 = {i for i, f in fichas.items() if "T4" in (f.get("areas") or [])}
    return sorted(i for i in ids if fuente.get(i) == "cisa" or i in t4)


def sensibles(oro):
    """doc_id relevantes para un perfil y no para el otro según el oro (la definición de PI2 en evaluate).

    Args:
        oro: oro en formato largo (evaluate.cargar_oro).

    Returns:
        set: los doc_id sensibles.
    """
    a = oro.pivot_table(index="doc_id", columns="perfil", values="y")
    return set(a.index[a["A"] != a["B"]])


def conteos(oro, ids):
    """(documentos, relevantes por perfil, sensibles) del oro en ids.

    Args:
        oro: oro en formato largo.
        ids: documentos que se cuentan.

    Returns:
        tuple: (n de documentos, {perfil: relevantes}, n de sensibles); ceros si no hay ninguno.
    """
    a = oro[oro["doc_id"].isin(set(ids))].pivot_table(index="doc_id", columns="perfil", values="y")
    if a.empty:
        return 0, {k: 0 for k in PERFILES}, 0
    return len(a), {k: int(a[k].sum()) for k in PERFILES}, int((a["A"] != a["B"]).sum())


# ---------- Configuración ----------

def configurar(args):
    """Arma la configuración de test o, con --dev, la de la prueba en dev.

    En --dev, SetFit y XLM-R usan su JSONL de dev (EN_DEV) y el umbral sale del mismo archivo.

    Args:
        args: argumentos de la línea de comandos (dev y out).

    Returns:
        Config: rutas, documentos y enfoques de la evaluación.
    """
    ids_dev = leer_ids(IDS_DEV)
    if args.dev:
        # Los nombres de dev; sin "dev": en dev el umbral sale del mismo archivo
        en_dev = lambda e: next((a for a in EN_DEV[e] if existe(DIR_PRED / f"{a}.jsonl")), EN_DEV[e][-1]) \
            if e in EN_DEV else e
        cambia = lambda d: {en_dev(e): {k: v for k, v in r.items() if k != "dev"} for e, r in d.items()}
        return Config(es_test=False, out=Path(args.out or RAIZ / "reportes" / "test_dev").resolve(), oro=ORO_DEV,
                      ids_eval=ids_dev, ids_dirigidos=[], oro_dev=ORO_DEV, ids_dev=ids_dev, nivel1=cambia(NIVEL1),
                      ablaciones=cambia(ABLACIONES), claude=CLAUDE_DEV, robustez=[en_dev(e) for e in ROBUSTEZ])
    muestra = pd.read_csv(RAIZ / "data" / "muestra.csv", usecols=["doc_id", "particion"])
    dirigidos = pd.read_csv(SENSIBLES)["doc_id"].tolist() if SENSIBLES.exists() else []
    return Config(es_test=True, out=Path(args.out or RAIZ / "reportes" / "test").resolve(), oro=ORO_TEST,
                  ids_eval=muestra.loc[muestra["particion"] == "test", "doc_id"].tolist(), ids_dirigidos=dirigidos,
                  oro_dev=ORO_DEV, ids_dev=ids_dev, nivel1=dict(NIVEL1), ablaciones=dict(ABLACIONES),
                  claude=CLAUDE_TEST, robustez=list(ROBUSTEZ))


# ---------- Paso 0: verificación ----------

def verificar(cfg, sobrescribir=False):
    """Paso 0: lo que falta antes de evaluar.

    Un bloqueo detiene siempre; un problema, salvo con --forzar. En --dev la cobertura incompleta solo avisa (es una
    prueba de la cadena). Una evaluación de test que ya está en --out bloquea, salvo con sobrescribir.

    Args:
        cfg: la configuración (Config).
        sobrescribir: True para rehacer una evaluación que ya está en --out.

    Returns:
        tuple: (bloqueos, problemas, avisos, filas de verificar_enfoque(), doc_id de CISA/T4 o None).
    """
    bloqueos, problemas, avisos, filas = [], [], [], []
    cobertura = problemas if cfg.es_test else avisos
    if not cfg.oro.exists():
        bloqueos.append(f"Falta el oro: {rel(cfg.oro)}" + (" (python -m vigilancia.oro_test)" if cfg.es_test else ""))
    else:
        oro = pd.read_csv(cfg.oro)
        faltan = {"doc_id", "rel_A", "rel_B", "areas", "tipo"} - set(oro.columns)
        if faltan:
            bloqueos.append(f"Al oro {rel(cfg.oro)} le faltan las columnas {sorted(faltan)}")
        else:
            docs = set(oro["doc_id"])
            for nombre, ids in (("evaluados", cfg.ids_eval), ("sensibles dirigidos", cfg.ids_dirigidos)):
                f = set(ids) - docs
                if f:
                    cobertura.append(f"El oro no tiene {len(f)} de los {len(set(ids))} documentos {nombre} ({ejemplos(f)})")
            if oro[["rel_A", "rel_B"]].isna().any().any():
                problemas.append(f"El oro {rel(cfg.oro)} tiene notas vacías")
    if cfg.es_test and not cfg.ids_dirigidos:
        problemas.append(f"Falta {rel(SENSIBLES)}: sin los 108 sensibles dirigidos, PI2 va solo con test")
    if not UMBRALES_AGENTE.exists():
        problemas.append(f"Faltan los umbrales congelados del agente ({rel(UMBRALES_AGENTE)}); con --forzar se "
                         "calcularían en dev y no habría escalamiento")
    cisa_t4 = ids_cisa_t4(cfg.ids_eval)
    if cisa_t4 is None:
        problemas.append(f"Falta {rel(DIR_PRED / (AGENTE + '.fichas.jsonl'))}: sin él no se arma el subconjunto CISA/T4")
    for nombre, req in {**cfg.nivel1, **cfg.ablaciones}.items():
        filas.append(verificar_enfoque(cfg, nombre, req, cisa_t4, problemas, cobertura, avisos))
    if not cfg.claude.exists():
        avisos.append(f"Falta {rel(cfg.claude)}: el control de las etiquetas de Claude se salta")
    if cfg.es_test and (cfg.out / "resumen.md").exists() and not sobrescribir:
        bloqueos.append(f"Ya hay una evaluación en {rel(cfg.out)} (resumen.md). Test se evalúa una sola vez: para "
                        "rehacerla con lo mismo, --sobrescribir")
    return bloqueos, problemas, avisos, filas, cisa_t4


def verificar_enfoque(cfg, nombre, req, cisa_t4, problemas, cobertura, avisos):
    """Una fila de la verificación: archivo, cobertura de test y de los dirigidos, y de dónde sale el umbral.

    Lo que falta se agrega a las listas que recibe.

    Args:
        cfg: la configuración (Config).
        nombre: nombre del enfoque.
        req: lo que se le exige (su entrada de NIVEL1 o ABLACIONES).
        cisa_t4: doc_id del subconjunto CISA/T4, o None.
        problemas: lista de problemas, que se completa aquí.
        cobertura: lista para lo que falta de cobertura (los problemas en test, los avisos en --dev).
        avisos: lista de avisos, que se completa aquí.

    Returns:
        dict: la fila: archivo, si existe, md5, líneas, cobertura (test, dirigidos y dev) y umbral.
    """
    ruta = ruta_pred(cfg, nombre)
    fila = {"enfoque": nombre, "archivo": rel(ruta), "existe": existe(ruta)}
    if not fila["existe"]:
        problemas.append(f"Falta {rel(ruta)} (o está vacío)")
        return fila
    por, repetidos = docs_por_perfil(ruta)
    fila.update(md5=md5(ruta), lineas=sum(len(v) for v in por.values()))
    if repetidos:
        avisos.append(f"{nombre}: hay (documento, perfil) repetidos; evaluate los cuenta dos veces")
    if time.time() - ruta.stat().st_mtime < 600:
        avisos.append(f"{nombre}: se modificó hace menos de 10 minutos (¿la cola sigue escribiendo?)")
    objetivo = cisa_t4 if req["test"] == "cisa_t4" else cfg.ids_eval
    texto = "de test" if cfg.es_test else "evaluados (dev)"
    grupos = [("test", objetivo, f"CISA/T4 {texto}" if req["test"] == "cisa_t4" else texto)]
    if req["dirigidos"] and cfg.ids_dirigidos:
        grupos.append(("dirigidos", cfg.ids_dirigidos, "sensibles dirigidos"))
    for clave, ids, texto in grupos:
        if ids is None:
            continue
        fila[clave] = (len(set(ids)), {k: len(set(ids) & por[k]) for k in PERFILES})
        for k in PERFILES:
            f = set(ids) - por[k]
            if f:
                cobertura.append(f"{nombre} {k}: faltan {len(f)} de los {len(set(ids))} {texto} ({ejemplos(f)})")
    # Umbral: congelado en umbrales/<enfoque>.json (el agente) o calibrado en dev con su archivo de dev
    congelado = RAIZ / "umbrales" / f"{nombre}.json"
    if congelado.exists():
        fila["umbral"] = f"congelado ({rel(congelado)})"
        return fila
    fuente = req.get("dev", nombre)
    ruta_dev = ruta_pred(cfg, fuente)
    fila["umbral"] = f"dev ({fuente})"
    if not existe(ruta_dev):
        problemas.append(f"{nombre}: falta {rel(ruta_dev)}, con el que se fija su umbral en dev")
        return fila
    por_dev = por if fuente == nombre else docs_por_perfil(ruta_dev)[0]
    fila["dev"] = (len(set(cfg.ids_dev)), {k: len(set(cfg.ids_dev) & por_dev[k]) for k in PERFILES})
    for k in PERFILES:
        f = set(cfg.ids_dev) - por_dev[k]
        if f:
            cobertura.append(f"{nombre} {k}: su archivo de dev ({fuente}) no tiene {len(f)} de los "
                             f"{len(set(cfg.ids_dev))} documentos de dev con que se fija el umbral")
    return fila


def texto_cobertura(c):
    """Cobertura como texto para la verificación y el resumen.

    Args:
        c: (n, {perfil: cubiertos}) o None.

    Returns:
        str: "A cubiertos/n B cubiertos/n"; "—" si c es None.
    """
    if c is None:
        return "—"
    n, por = c
    return " ".join(f"{k} {por[k]}/{n}" for k in PERFILES)


def imprimir_verificacion(cfg, bloqueos, problemas, avisos, filas):
    """Muestra la tabla de la verificación y lo que bloquea, falta o es solo un aviso.

    Args:
        cfg: la configuración (Config).
        bloqueos: lo que detiene siempre.
        problemas: lo que detiene salvo con --forzar.
        avisos: lo que solo se informa.
        filas: filas de verificar_enfoque().
    """
    print(f"Verificación ({'test' if cfg.es_test else 'prueba en dev'}). Oro: {rel(cfg.oro)}. Salida: {rel(cfg.out)}")
    print(f"  {'enfoque':<30} {'evaluados':<22} {'dirigidos':<22} umbral (cobertura de dev)")
    for f in filas:
        if not f["existe"]:
            print(f"  {f['enfoque']:<30} FALTA {f['archivo']}")
            continue
        umbral = f.get("umbral", "") + (f"  {texto_cobertura(f['dev'])}" if "dev" in f else "")
        print(f"  {f['enfoque']:<30} {texto_cobertura(f.get('test')):<22} {texto_cobertura(f.get('dirigidos')):<22} "
              f"{umbral}")
    for titulo, lista in (("BLOQUEA", bloqueos), ("FALTA", problemas), ("AVISO", avisos)):
        for x in lista:
            print(f"{titulo}: {x}")
    if not (bloqueos or problemas):
        print("Todo está para evaluar.")


# ---------- Pasos 1 a 8 ----------

def preparar_copias(cfg, presentes, carpeta, evaluados):
    """Copia de cada JSONL con solo los documentos que se usan (dev y los evaluados), todas en una carpeta.

    Es para vigilancia.resultados, que lee una sola carpeta. Con "dev" (SetFit y XLM-R), dev sale de ese archivo
    (validación cruzada) y los evaluados del de test. Si un (documento, perfil) se repite, vale la última línea.

    Args:
        cfg: la configuración (Config).
        presentes: {enfoque: lo que se le exige} de los que tienen archivo.
        carpeta: carpeta de las copias (Path).
        evaluados: doc_id evaluados (test y dirigidos).
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    dev = set(cfg.ids_dev)
    for nombre, req in presentes.items():
        regs = {}
        for r in prediccion.leer(ruta_pred(cfg, nombre)):
            if r["doc_id"] in evaluados or (r["doc_id"] in dev and "dev" not in req):
                regs[(r["doc_id"], r["perfil"])] = r
        if "dev" in req and existe(ruta_pred(cfg, req["dev"])):
            for r in prediccion.leer(ruta_pred(cfg, req["dev"])):
                if r["doc_id"] in dev:
                    regs[(r["doc_id"], r["perfil"])] = r
        prediccion.escribir(regs.values(), carpeta / f"{nombre}.jsonl")


def fijar_umbrales(cfg, presentes, copias, oro_dev):
    """Paso 1: umbral de dev de cada enfoque, con vigilancia.resultados.umbrales_de_dev.

    Es lo congelado en umbrales/<enfoque>.json o la isotónica y el F1 máximo en dev, con las copias (dev de la
    validación cruzada en SetFit y XLM-R). Se guardan en <out>/umbrales_dev/.

    Args:
        cfg: la configuración (Config).
        presentes: enfoques con archivo.
        copias: carpeta de las copias de preparar_copias().
        oro_dev: oro de dev en formato largo.

    Returns:
        tuple: ({enfoque: JSON que se pasa a evaluate}, avisos).
    """
    carpeta = cfg.out / "umbrales_dev"
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas, avisos = {}, []
    for nombre in presentes:
        u = res.umbrales_de_dev([copias / f"{nombre}.jsonl"], oro_dev, RAIZ / "umbrales").get(nombre, {})
        faltan = [k for k in PERFILES if k not in u]
        if faltan:
            avisos.append(f"{nombre}: sin umbral de dev en {', '.join(faltan)}; evaluate usa ahí el F1 máximo de los "
                          "datos evaluados (marcado con *): no es reportable")
        if u:
            (carpeta / f"{nombre}.json").write_text(json.dumps(u, indent=1), encoding="utf-8")
            congelado = RAIZ / "umbrales" / f"{nombre}.json"
            rutas[nombre] = congelado if congelado.exists() else carpeta / f"{nombre}.json"
    return rutas, avisos


def ejecutar(cmd, log):
    """Corre un módulo del proyecto como subproceso (el mismo Python), con la salida en log.

    Args:
        cmd: el comando, empezando por sys.executable.
        log: archivo donde queda la salida.

    Returns:
        list[str]: las líneas AVISO del log, sin repetir.

    Raises:
        RuntimeError: si el comando termina con error; trae las últimas líneas del log.
    """
    legible = "python " + " ".join(cmd[1:])
    print(f"   $ {legible}", flush=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w", encoding="utf-8") as f:
        f.write(f"$ {legible}\n\n")
        f.flush()
        r = subprocess.run(cmd, cwd=RAIZ, stdout=f, stderr=subprocess.STDOUT,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    lineas = log.read_text(encoding="utf-8", errors="replace").splitlines()
    if r.returncode:
        raise RuntimeError(f"código {r.returncode}; últimas líneas de {rel(log)}:\n      " + "\n      ".join(lineas[-12:]))
    return list(dict.fromkeys(l for l in lineas if l.startswith("AVISO")))


def evaluate(cfg, salida, enfoques, ids, umbrales, ponderar):
    """Corre vigilancia.evaluate con los enfoques, los documentos y los umbrales de dev dados.

    Args:
        cfg: la configuración (Config).
        salida: nombre del reporte en --out (p. ej., "pi1.md").
        enfoques: nombres de los enfoques.
        ids: archivo con los doc_id que se evalúan.
        umbrales: {enfoque: JSON de umbrales}.
        ponderar: True para ponderar por el peso de inclusión.

    Returns:
        list[str]: las líneas AVISO de la corrida.

    Raises:
        RuntimeError: si vigilancia.evaluate termina con error.
    """
    cmd = [sys.executable, "-m", "vigilancia.evaluate", "--pred", *[rel(ruta_pred(cfg, e)) for e in enfoques],
           "--oro", rel(cfg.oro), "--ids", rel(ids), "--out", rel(cfg.out / salida)]
    us = [rel(umbrales[e]) for e in enfoques if e in umbrales]
    if us:
        cmd += ["--umbrales", *us]
    if ponderar:
        cmd.append("--ponderar")
    if cfg.es_test:
        cmd.append("--confirmo-test")
    return ejecutar(cmd, cfg.out / "logs" / salida.replace(".md", ".log"))


def robustez(cfg, enfoques, ids):
    """Paso 5: corre vigilancia.robustez (temporal, entre fuentes e idioma) en los documentos dados.

    Args:
        cfg: la configuración (Config).
        enfoques: nombres de los enfoques.
        ids: archivo con los doc_id que se evalúan.

    Returns:
        list[str]: las líneas AVISO de la corrida.

    Raises:
        RuntimeError: si vigilancia.robustez termina con error.
    """
    cmd = [sys.executable, "-m", "vigilancia.robustez", "--pred", *[rel(ruta_pred(cfg, e)) for e in enfoques],
           "--oro", rel(cfg.oro), "--ids", rel(ids), "--out", rel(cfg.out / "robustez.md")]
    if cfg.es_test:
        cmd.append("--confirmo-test")
    return ejecutar(cmd, cfg.out / "logs" / "robustez.log")


def escalamiento(cfg, oro, evaluados, umbrales):
    """Paso 6 (Tabla 23 del informe): calibración y escalamiento del agente con lo congelado en dev.

    Usa la curva isotónica, t_bajo, t_alto y los costos de dev, sin reajustar y sin ponderar, como la calibración de
    dev (reportes/calibracion_<agente>.md). Escribe <out>/escalamiento.md.

    Args:
        cfg: la configuración (Config).
        oro: oro en formato largo.
        evaluados: doc_id evaluados.
        umbrales: {enfoque: JSON de umbrales}.

    Raises:
        RuntimeError: si el agente no tiene umbrales de dev.
    """
    ruta_u = umbrales.get(AGENTE)
    if ruta_u is None:
        raise RuntimeError("el agente no tiene umbrales de dev")
    u = json.loads(Path(ruta_u).read_text(encoding="utf-8"))
    pred = ev.cargar_pred(ruta_pred(cfg, AGENTE))
    L = [f"# Calibración y escalamiento del agente ({AGENTE})", "",
         f"Oro: {rel(cfg.oro)}, {len(evaluados)} documentos ({'test' if cfg.es_test else 'dev'}). Curva isotónica, t_bajo, "
         f"t_alto y costos fijados en dev ({rel(ruta_u)}), sin reajustar. Sin ponderar, como en dev. Se acepta si la "
         "probabilidad calibrada p >= t_alto, se descarta si p <= t_bajo y se escala en el medio; lo escalado se supone "
         "bien resuelto por la persona. ECE antes: p_relevante del agente; después: la curva de dev.", "",
         "| Perfil | n | Relev. | ECE antes | ECE después | t_bajo | t_alto | Aceptados | Escalados | Descartados | "
         "% escalado | Exhaustividad | Precisión de lo aceptado | FN | FP | Costo C | C por doc. | En dev: % escalado, exhaust. |",
         "| " + " | ".join(["---"] * 18) + " |"]
    costos = calibracion.COSTOS
    for k in PERFILES:
        c = u.get(k) or {}
        d = oro[(oro["perfil"] == k) & oro["doc_id"].isin(set(evaluados))].merge(pred[pred["perfil"] == k],
                                                                                 on=["doc_id", "perfil"])
        if d.empty or not {"iso_x", "iso_y", "t_bajo", "t_alto"} <= set(c):
            L.append(f"| {k} | {len(d)} | " + " | ".join(["—"] * 16) + " |")
            continue
        y, s = d["y"].to_numpy(), d["s"].to_numpy(float)
        p = np.interp(s, c["iso_x"], c["iso_y"])
        costos = c.get("costos", calibracion.COSTOS)
        C, tasa, exh = calibracion.costo(y, p, c["t_bajo"], c["t_alto"], costos)
        acepta, descarta = p >= c["t_alto"], p <= c["t_bajo"]
        escala = ~acepta & ~descarta
        w = np.ones(len(y))
        antes = ev.ece(y, np.clip(s, 0, 1), w) if d["p_relevante"].notna().all() else np.nan
        prec = (acepta & (y == 1)).sum() / acepta.sum() if acepta.sum() else np.nan
        en_dev = (f"{c['tasa_escalamiento']:.0%}, {c['exhaustividad']:.0%}"
                  if {"tasa_escalamiento", "exhaustividad"} <= set(c) else "—")
        L.append(f"| {k} | {len(d)} | {int(y.sum())} | {ev.fmt(antes)} | {ev.fmt(ev.ece(y, p, w))} | "
                 f"{ev.fmt(c['t_bajo'])} | {ev.fmt(c['t_alto'])} | {int(acepta.sum())} | {int(escala.sum())} | "
                 f"{int(descarta.sum())} | {tasa:.0%} | {exh:.0%} | {ev.fmt(prec)} | {int((descarta & (y == 1)).sum())} | "
                 f"{int((acepta & (y == 0)).sum())} | {C:g} | {C / len(y):.2f} | {en_dev} |")
    L += ["", f"Costos: c_FN {costos['c_FN']:g}, c_FP {costos['c_FP']:g}, c_H {costos['c_H']:g}."]
    (cfg.out / "escalamiento.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def control_claude(cfg, oro_ancho, evaluados):
    """Paso 8 (Tabla 25 del informe): las etiquetas de Claude frente al oro (solo humano) en los mismos documentos.

    κ binario (relevante = nota >= 4). Es solo un control: esas etiquetas no entran al oro. Escribe
    <out>/control_claude.md.

    Args:
        cfg: la configuración (Config).
        oro_ancho: oro con una fila por documento (rel_A, rel_B).
        evaluados: doc_id evaluados.

    Returns:
        list[str]: un aviso si en test no son los 280 documentos esperados; si no, vacía.
    """
    c = pd.read_csv(cfg.claude).drop_duplicates("doc_id", keep="last")
    m = c[["doc_id", "rel_A", "rel_B"]].merge(oro_ancho[["doc_id", "rel_A", "rel_B"]], on="doc_id",
                                              suffixes=("_claude", "_oro"))
    m = m[m["doc_id"].isin(set(evaluados))]
    L = ["# Control: etiquetas de Claude frente al oro", "",
         f"{rel(cfg.claude)} frente a {rel(cfg.oro)} en los {len(m)} documentos que tienen los dos. Relevante = nota "
         f">= {ev.UMBRAL_REL}. Las etiquetas de Claude no entran al oro: es una comparación LLM frente a personas.", "",
         "| Perfil | n | κ binario | % de acuerdo | Relevantes según Claude | Relevantes según el oro |",
         "| --- | --- | --- | --- | --- | --- |"]
    for k in PERFILES:
        x = m[[f"rel_{k}_claude", f"rel_{k}_oro"]].dropna()
        yc = (x[f"rel_{k}_claude"] >= ev.UMBRAL_REL).astype(int).to_numpy()
        yo = (x[f"rel_{k}_oro"] >= ev.UMBRAL_REL).astype(int).to_numpy()
        kappa = ev.kappa_binaria(yo, yc, np.ones(len(x))) if len(x) else np.nan
        L.append(f"| {k} | {len(x)} | {ev.fmt(kappa)} | {ev.fmt((yc == yo).mean() if len(x) else np.nan, True)} | "
                 f"{int(yc.sum())} | {int(yo.sum())} |")
    (cfg.out / "control_claude.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    if cfg.es_test and len(m) != 280:
        return [f"El control tiene {len(m)} documentos; se esperaban los 280 de claude_test.csv"]
    return []


def correr_resultados(cfg, copias, oro_ancho, oro, oro_dev, evaluados, dirigidos, ids_dev, umbrales_dir):
    """Paso 7: vigilancia.resultados con las mismas predicciones y umbrales que los demás pasos.

    Lee las copias (SetFit y XLM-R con dev de la validación cruzada) y los umbrales de <out>/umbrales_dev. Sus
    listas de enfoques se cambian por las de este script sin tocar el módulo, y al final se dejan como estaban. Test
    va solo con los evaluados (las 420); la figura de PI2 con los dirigidos, aparte.

    Args:
        cfg: la configuración (Config).
        copias: carpeta de las copias de preparar_copias().
        oro_ancho: oro con una fila por documento.
        oro: oro en formato largo.
        oro_dev: oro de dev en formato largo.
        evaluados: doc_id evaluados.
        dirigidos: doc_id de los 108 sensibles dirigidos (vacío en --dev).
        ids_dev: archivo con los doc_id de dev.
        umbrales_dir: carpeta de los umbrales de dev (<out>/umbrales_dev).

    Returns:
        list[str]: las líneas AVISO del log, sin repetir.

    Raises:
        RuntimeError: si vigilancia.resultados termina con un código distinto de 0. Otro error se deja pasar, con
            su traza en el log.
    """
    oro_tmp = copias.parent / "oro_evaluados.csv"
    oro_ancho[oro_ancho["doc_id"].isin(set(evaluados))].to_csv(oro_tmp, index=False)
    out = cfg.out / "resultados"
    argv = ["--oro-dev", rel(cfg.oro_dev), "--ids-dev", rel(ids_dev), "--dir-pred", str(copias),
            "--dir-umbrales", str(umbrales_dir), "--out", str(out), "--ponderar"]
    if cfg.es_test:
        argv += ["--incluir-test", "--oro-test", str(oro_tmp)]
    print(f"   $ python -m vigilancia.resultados {' '.join(argv)}   (con los enfoques de este script)", flush=True)
    previo = (res.NIVEL1, res.ABLACIONES, res.AGENTE, res.CONTROL_PI2, sys.argv)
    res.NIVEL1 = {e: r["etiqueta"] for e, r in cfg.nivel1.items()}
    res.ABLACIONES = {AGENTE: "Sin ReAct (agente elegido)", **{e: r["etiqueta"] for e, r in cfg.ablaciones.items()}}
    res.AGENTE, res.CONTROL_PI2, sys.argv = AGENTE, CONTROL_PI2, ["vigilancia.resultados", *argv]
    log = cfg.out / "logs" / "resultados.log"
    try:
        with open(log, "w", encoding="utf-8") as f, redirect_stdout(f), redirect_stderr(f):
            try:
                res.main()
                if cfg.es_test and dirigidos:
                    # Figura 3 con el lote dirigido: PI2 en test + los 108, con los mismos umbrales de dev
                    rutas = [copias / f"{e}.jsonl" for e in [*res.NIVEL1, CONTROL_PI2] if existe(copias / f"{e}.jsonl")]
                    u = res.umbrales_de_dev(rutas, oro_dev, umbrales_dir)
                    o = oro[oro["doc_id"].isin(set(evaluados) | set(dirigidos))]
                    pesos = pd.read_csv(RAIZ / "data" / "muestra.csv")[["doc_id", "peso", "fuente"]]
                    _, _, por_perfil = ev.evaluar(rutas, o, pesos, u, False, np.random.default_rng(res.SEMILLA))
                    res.estilo()
                    res.figura_pi2(por_perfil, out / "test" / "figura3_pi2_con_dirigidos.png",
                                   f"test con el lote dirigido ({o['doc_id'].nunique()} documentos)")
            except SystemExit as e:
                if e.code not in (None, 0):
                    raise RuntimeError(f"vigilancia.resultados terminó con {e.code!r}") from None
            except Exception:
                traceback.print_exc()
                raise
    finally:
        res.NIVEL1, res.ABLACIONES, res.AGENTE, res.CONTROL_PI2, sys.argv = previo
    lineas = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return list(dict.fromkeys(l for l in lineas if l.startswith("AVISO")))


def correr(cfg, filas, cisa_t4, avisos_previos):
    """Pasos 1 a 8 y el resumen. Devuelve el código de salida: 1 si falló algún paso.

    Un paso que falla no detiene los demás: queda marcado en el resumen.

    Args:
        cfg: la configuración (Config).
        filas: filas de la verificación.
        cisa_t4: doc_id del subconjunto CISA/T4, o None.
        avisos_previos: avisos de la verificación, para el resumen.

    Returns:
        int: 0 si todos los pasos terminaron; 1 si alguno falló.
    """
    out = cfg.out
    (out / "logs").mkdir(parents=True, exist_ok=True)
    presentes = {e: r for e, r in {**cfg.nivel1, **cfg.ablaciones}.items() if existe(ruta_pred(cfg, e))}
    oro_ancho = pd.read_csv(cfg.oro, dtype={"areas": str})
    oro = ev.cargar_oro(str(cfg.oro), None, None)
    docs = set(oro["doc_id"])
    evaluados = sorted(set(cfg.ids_eval) & docs)
    dirigidos = sorted(set(cfg.ids_dirigidos) & docs)
    sens = sensibles(oro)
    oro_dev = ev.cargar_oro(str(cfg.oro_dev), None, None)
    oro_dev = oro_dev[oro_dev["doc_id"].isin(set(cfg.ids_dev))]
    grupos = {"evaluados": set(evaluados), "dev": set(cfg.ids_dev), "cisa_t4": set(cisa_t4 or []) & set(evaluados),
              "sensibles": sens & set(evaluados)}
    if dirigidos:
        grupos["sensibles_con_dirigidos"] = sens & (set(evaluados) | set(dirigidos))
    ids = {g: escribir_ids(out / "ids" / f"{g}.txt", v) for g, v in grupos.items()}
    estado = []

    def paso(nombre, salida, funcion, *a, omitir=None):
        """Corre un paso, mide su tiempo y anota en `estado` si terminó, falló o se saltó.

        Args:
            nombre: nombre del paso, para la pantalla y el resumen.
            salida: archivo o carpeta que produce.
            funcion: lo que se corre; devuelve sus avisos (o None).
            *a: argumentos de funcion.
            omitir: motivo para saltar el paso, o None para correrlo.
        """
        print(f"\n== {nombre}", flush=True)
        if omitir:
            print(f"   se salta: {omitir}")
            estado.append({"paso": nombre, "ok": None, "salida": salida, "seg": 0, "avisos": [omitir]})
            return
        t = time.time()
        try:
            avisos = funcion(*a) or []
            estado.append({"paso": nombre, "ok": True, "salida": salida, "seg": time.time() - t, "avisos": avisos})
            print(f"   listo en {time.time() - t:.0f} s -> {salida}" + (f" ({len(avisos)} avisos)" if avisos else ""))
        except Exception as e:
            estado.append({"paso": nombre, "ok": False, "salida": salida, "seg": time.time() - t,
                           "avisos": [f"{type(e).__name__}: {e}"]})
            print(f"   FALLÓ: {e}")

    with tempfile.TemporaryDirectory(dir=out, prefix="_tmp_") as tmp:
        copias = Path(tmp) / "predicciones"
        print("\n== Copias de las predicciones (dev y evaluados) y umbrales de dev", flush=True)
        preparar_copias(cfg, presentes, copias, set(evaluados) | set(dirigidos))
        umbrales, avisos_umbral = fijar_umbrales(cfg, presentes, copias, oro_dev)
        for a in avisos_umbral:
            print(f"   AVISO: {a}")
        estado.append({"paso": "Umbrales de dev", "ok": True, "salida": "umbrales_dev/", "seg": 0, "avisos": avisos_umbral})

        pi1 = [e for e in cfg.nivel1 if e in presentes]
        paso("PI1 ponderado (Tablas 18 y 19)", "pi1.md", evaluate, cfg, "pi1.md", pi1, ids["evaluados"], umbrales, True)
        paso("PI1 sin ponderar (Tabla 18)", "pi1_sin_ponderar.md", evaluate, cfg, "pi1_sin_ponderar.md", pi1,
             ids["evaluados"], umbrales, False)
        abl = [e for e in [AGENTE, *cfg.ablaciones] if e in presentes and presentes[e]["test"] == "todo"]
        paso("Ablaciones (Tabla 22)", "ablaciones.md", evaluate, cfg, "ablaciones.md", abl, ids["evaluados"], umbrales,
             True, omitir=None if AGENTE in presentes else "falta el agente")
        cisa = [e for e in CISA_T4 if e in presentes]
        paso("Ablación sin ATT&CK en CISA y T4 (Tabla 22)", "ablacion_sin_attack.md", evaluate, cfg,
             "ablacion_sin_attack.md", cisa, ids["cisa_t4"], umbrales, True,
             omitir=None if len(cisa) > 1 and grupos["cisa_t4"] else "faltan las variantes o el subconjunto CISA/T4")
        pi2 = pi1 + ([CONTROL_PI2] if CONTROL_PI2 in presentes else [])
        paso("PI2 en los sensibles, sin el lote dirigido (Tabla 21)", "pi2.md", evaluate, cfg, "pi2.md", pi2,
             ids["sensibles"], umbrales, False, omitir=None if grupos["sensibles"] else "no hay sensibles")
        paso("PI2 en los sensibles, con el lote dirigido (Tabla 21)", "pi2_con_dirigidos.md", evaluate, cfg,
             "pi2_con_dirigidos.md", pi2, ids.get("sensibles_con_dirigidos"), umbrales, False,
             omitir=None if dirigidos else "sin lote dirigido en este modo")
        rob = [e for e in cfg.robustez if e in presentes]
        paso("Robustez: temporal, entre fuentes e idioma (Tabla 24)", "robustez.md", robustez, cfg, rob, ids["evaluados"])
        paso("Calibración y escalamiento del agente (Tabla 23)", "escalamiento.md", escalamiento, cfg, oro, evaluados,
             umbrales, omitir=None if AGENTE in presentes else "falta el agente")
        paso("Tablas y figuras (vigilancia.resultados)", "resultados/", correr_resultados, cfg, copias, oro_ancho, oro,
             oro_dev, evaluados, dirigidos, ids["dev"], out / "umbrales_dev")
        paso("Control: etiquetas de Claude frente al oro (Tabla 25)", "control_claude.md", control_claude, cfg,
             oro_ancho, evaluados, omitir=None if cfg.claude.exists() else f"falta {rel(cfg.claude)}")

    escribir_resumen(cfg, filas, estado, oro, evaluados, dirigidos, umbrales, avisos_previos)
    fallidos = [e["paso"] for e in estado if e["ok"] is False]
    print(f"\n{'FALLARON: ' + '; '.join(fallidos) if fallidos else 'Todos los pasos terminaron.'} "
          f"Resumen: {rel(out / 'resumen.md')}")
    return 1 if fallidos else 0


# ---------- Resumen ----------

def escribir_resumen(cfg, filas, estado, oro, evaluados, dirigidos, umbrales, avisos_previos):
    """Escribe <out>/resumen.md: oro (md5 y conteos), pasos, predicciones, umbrales, tablas del informe y avisos.

    Args:
        cfg: la configuración (Config).
        filas: filas de la verificación.
        estado: estado de cada paso, de correr().
        oro: oro en formato largo.
        evaluados: doc_id evaluados.
        dirigidos: doc_id de los sensibles dirigidos.
        umbrales: {enfoque: JSON de umbrales}.
        avisos_previos: avisos de la verificación.
    """
    L = ["# Evaluación única de test" if cfg.es_test else "# Prueba en dev de la evaluación de test", "",
         f"{datetime.now():%Y-%m-%d %H:%M}. Comando: `python scripts/evaluar_test.py {' '.join(sys.argv[1:])}`. "
         "Umbrales fijados en dev, sin reajustar." + ("" if cfg.es_test else " En --dev salen de los mismos datos: "
                                                       "las cifras son optimistas y solo prueban que la cadena corre."), "",
         "## Oro", "", f"`{rel(cfg.oro)}`, md5 `{md5(cfg.oro)}`.", "",
         "| Documentos | n | Relevantes A | Relevantes B | Sensibles al perfil |", "| --- | --- | --- | --- | --- |"]
    total = 0
    for nombre, ids in (("Evaluados (test)" if cfg.es_test else "Evaluados (dev)", evaluados),
                        ("Sensibles dirigidos", dirigidos)):
        if ids:
            n, rel_k, s = conteos(oro, ids)
            total += s
            L.append(f"| {nombre} | {n} | {rel_k['A']} | {rel_k['B']} | {s} |")
    if cfg.es_test:
        L += ["", f"Sensibles al perfil con los dirigidos: {total} (meta: al menos {META_SENSIBLES}; "
                  f"{'se cumple' if total >= META_SENSIBLES else 'NO se cumple: se reporta como desviación'})."]
    L += ["", "## Pasos", "", "| Paso | Estado | Salida | Segundos |", "| --- | --- | --- | --- |"]
    for e in estado:
        ok = {True: "listo", False: "FALLÓ", None: "se saltó"}[e["ok"]]
        L.append(f"| {e['paso']} | {ok} | `{e['salida']}` | {e['seg']:.0f} |")
    L += ["", "## Predicciones", "", "| Enfoque | Archivo | md5 | Líneas | Evaluados | Dirigidos | Umbral |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for f in filas:
        if not f["existe"]:
            L.append(f"| {f['enfoque']} | `{f['archivo']}` | falta | | | | |")
            continue
        L.append(f"| {f['enfoque']} | `{f['archivo']}` | `{f['md5']}` | {f['lineas']} | {texto_cobertura(f.get('test'))} | "
                 f"{texto_cobertura(f.get('dirigidos'))} | {f.get('umbral', '')} |")
    L += ["", "## Umbrales de dev usados (t_f1: punto de F1 máximo; t_r95: exhaustividad >= 95 %; escala calibrada)", "",
          "| Enfoque | JSON | t_f1 A | t_f1 B | t_r95 A | t_r95 B |", "| --- | --- | --- | --- | --- | --- |"]
    for e, ruta in umbrales.items():
        u = json.loads(Path(ruta).read_text(encoding="utf-8"))
        v = lambda k, c: ev.fmt(u[k][c]) if k in u and c in u[k] else "—"
        L.append(f"| {e} | `{rel(ruta)}` | {v('A', 't_f1')} | {v('B', 't_f1')} | {v('A', 't_r95')} | {v('B', 't_r95')} |")
    L += ["", "## Qué va a cada tabla del informe (docs/informe_borrador.md, sección 6.2)", "",
          "| Tabla | Archivo |", "| --- | --- |",
          "| 18. PI1, ponderado y sin ponderar | `pi1.md`, `pi1_sin_ponderar.md` |",
          "| 19. McNemar del agente frente a cada línea base | `pi1.md` (tabla de McNemar) |",
          "| 20. Segundo punto de operación (exhaustividad >= 95 %) | `resultados/test/tablas.md` |",
          "| 21. PI2 sin y con el lote dirigido | `pi2.md`, `pi2_con_dirigidos.md` |",
          "| 22. Ablaciones | `ablaciones.md`, `ablacion_sin_attack.md` (CISA y T4) |",
          "| 23. Calibración y escalamiento | `escalamiento.md` (y la figura 2) |",
          "| 24. Robustez | `robustez.md` |",
          "| 25. Controles de etiquetas | `control_claude.md`; el oro ya es solo humano: AUC-PR del agente en `pi1.md` |",
          "| Figuras 1 a 5 | `resultados/test/` (y `figura3_pi2_con_dirigidos.png`) |",
          "", "Los documentos de cada parte están en `ids/`; los registros de cada paso, en `logs/`."]
    avisos = list(avisos_previos)
    for e in estado:
        extra = e["avisos"][MAX_AVISOS:]
        avisos += [f"{e['paso']}: {a}" for a in e["avisos"][:MAX_AVISOS]]
        if extra:
            avisos.append(f"{e['paso']}: y {len(extra)} avisos más (ver logs/)")
    if avisos:
        L += ["", "## Avisos", "", *[f"- {a}" for a in avisos]]
    (cfg.out / "resumen.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    """Verifica lo necesario y, si no falta nada (o con --forzar), corre la evaluación.

    Raises:
        SystemExit: con --solo-verificar (código 1 si falta algo), si algo bloquea o falta sin --forzar, y al
            terminar, con el código de correr().
    """
    for flujo in (sys.stdout, sys.stderr):   # tildes, κ y ≥ también si la salida va a un archivo
        flujo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Evaluación única de test (plan de cierre, §4.4).")
    ap.add_argument("--dev", action="store_true", help="prueba la cadena en dev, sin tocar test")
    ap.add_argument("--forzar", action="store_true", help="sigue aunque falten predicciones o cobertura")
    ap.add_argument("--solo-verificar", action="store_true", help="solo lista lo que falta, sin evaluar nada")
    ap.add_argument("--sobrescribir", action="store_true", help="rehace una evaluación que ya está en --out")
    ap.add_argument("--out", help="carpeta de salida (por defecto reportes/test, o reportes/test_dev con --dev)")
    args = ap.parse_args()
    if Path(sys.prefix).name.lower() != "nlp":
        print(f"AVISO: este Python no parece el del entorno NLP ({sys.prefix}); robustez lee parquet y puede fallar")
    cfg = configurar(args)
    bloqueos, problemas, avisos, filas, cisa_t4 = verificar(cfg, args.sobrescribir)
    imprimir_verificacion(cfg, bloqueos, problemas, avisos, filas)
    if args.solo_verificar:
        sys.exit(1 if bloqueos or problemas else 0)
    if bloqueos:
        sys.exit("No se evalúa: falta lo marcado BLOQUEA.")
    if problemas and not args.forzar:
        sys.exit("No se evalúa: falta lo marcado FALTA. Para seguir de todos modos: --forzar (queda en el resumen).")
    cfg.out.mkdir(parents=True, exist_ok=True)
    sys.exit(correr(cfg, filas, cisa_t4, [f"(verificación) {x}" for x in problemas + avisos]))


if __name__ == "__main__":
    main()
