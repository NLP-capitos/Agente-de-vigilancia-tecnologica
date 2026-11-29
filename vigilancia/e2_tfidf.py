"""E2: TF-IDF con regresión logística y etiquetas débiles de los metadatos (propuesta, E2), un modelo por perfil.

Etiquetas débiles. Cada documento recibe áreas "por metadatos", sin mirar el texto (salvo el refinamiento de arXiv
que pide la propuesta):
  CISA      sector Energy -> T4; otros sectores -> negativo
  arXiv     cs.CR (ICS) -> T4; eess.SY -> T5; physics.app-ph -> T1 y T3; las cuatro categorías lejanas -> negativo.
            Los grupos "posiblemente relevantes" solo cuentan si el título o resumen trae léxico eléctrico
            (power system, grid, solar...); si no, quedan fuera del entrenamiento.
  OpenAlex  grupos de energía -> T1; ingeniería eléctrica colombiana -> T2 y T5; grupo negativo -> negativo
  Revistas  palabras clave con léxico eléctrico (etiqueta_debil = 1) -> T2 y T5; el resto -> negativo
  CREG      solo gas -> negativo; el resto -> T6
  CNO       acuerdos -> T5
Para el perfil k, la etiqueta es 1 si alguna de esas áreas tiene prioridad P o S en k, con peso de muestra igual a
la prioridad (P = 1, S = 0,5); si todas sus áreas son "–" para k, es 0. Los negativos pesan 1.

Entrenamiento (4 nov): el corpus menos la muestra de 600 (dev y test), la muestra extra de 200, los 108 sensibles
dirigidos (data/muestra_sensibles.csv, que también son test) y el dev auxiliar (dev_llm). El código comprueba que
ninguno de esos documentos entre. El lote nivelado de `entrenamiento` (307) sí entra: es solo de entrenamiento y aquí
se usa con su etiqueta débil, no con la de Claude. La salida del 20 oct (predicciones/e2.jsonl, entrenada con los 108 y
con dev_llm, y sin predicciones de ellos) no se pisa.

Predicción: dev (180) y dev auxiliar (155). Test (420 + los 108 sensibles) solo con --confirmo-test.
Uso:    python -m vigilancia.e2_tfidf [--confirmo-test]
Salida: predicciones/e2_sin_sensibles.jsonl (score = p_relevante = probabilidad del modelo)
"""
import argparse
import json
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from vigilancia import muestra_relevantes
from vigilancia import perfiles as pf
from vigilancia import prediccion

LEXICO_ARXIV = re.compile(r"power (system|grid)|\bgrid\b|solar|photovoltaic|wind (turbine|farm|power)|battery|"
                          r"energy storage|substation|scada|inverter|transmission line|distribution (network|system)|"
                          r"smart grid|microgrid|electricity", re.I)
MAX_PALABRAS = 3000


def areas_metadatos(doc, meta):
    """Áreas por metadatos; [] = negativo explícito; None = sin información (no entra al entrenamiento).

    Args:
        doc: fila del corpus como dict (usa fuente, titulo, resumen y etiqueta_debil).
        meta: la columna `metadatos` del documento, ya leída como dict.

    Returns:
        list[str] | None: las áreas que da la regla de su fuente (tabla del comienzo del módulo).
    """
    f = doc["fuente"]
    if f == "cisa":
        return ["T4"] if "Energy" in meta.get("sectors", []) else []
    if f == "arxiv":
        g = meta.get("sample_group", "")
        if g.startswith("N_"):
            return []
        if not LEXICO_ARXIV.search(f"{doc['titulo']} {doc['resumen'] or ''}"):
            return None
        return {"P_cs.CR_ICS": ["T4"], "P_eess.SY": ["T5"], "P_physics.app-ph": ["T1", "T3"]}.get(g)
    if f == "openalex":
        return {"mundo_energia": ["T1"], "co_energia": ["T1"], "co_ing_electrica": ["T2", "T5"],
                "co_negativos": []}.get(meta.get("grupo"))
    if f == "revistas":
        return ["T2", "T5"] if doc["etiqueta_debil"] == 1 else []
    if f == "creg":
        return [] if meta.get("solo_gas") else ["T6"]
    if f == "cno":
        return ["T5"]
    return None


def etiquetas(corpus, perfil):
    """Etiqueta débil y peso de muestra de cada documento para un perfil.

    Args:
        corpus: documentos de entrenamiento, con la columna `metadatos`.
        perfil: el perfil ya cargado (dict de perfiles.cargar).

    Returns:
        tuple[np.ndarray, np.ndarray]: y (1, 0 o NaN si el documento no tiene información) y el peso de cada uno: la
        prioridad mayor de sus áreas en los positivos (P = 1, S = 0,5), 1 en los negativos y 0 en los NaN.
    """
    y, w = [], []
    for doc, meta in zip(corpus.to_dict("records"), corpus["metadatos"].map(json.loads)):
        areas = areas_metadatos(doc, meta)
        if areas is None:
            y.append(np.nan); w.append(0.0)
        elif not areas:
            y.append(0); w.append(1.0)
        else:
            peso = max(perfil["areas"][a]["peso"] for a in areas)
            y.append(int(peso > 0)); w.append(peso if peso > 0 else 1.0)
    return np.array(y, dtype=float), np.array(w)


def texto(d):
    """Texto que ve TF-IDF: título y las primeras MAX_PALABRAS palabras del texto.

    Args:
        d: documentos del corpus.

    Returns:
        pd.Series: un texto por documento.
    """
    return d["titulo"].fillna("") + " " + d["texto"].fillna("").map(lambda t: " ".join(t.split()[:MAX_PALABRAS]))


def main():
    """Entrena un modelo por perfil sin los documentos de evaluación y escribe las predicciones de dev y dev_llm.

    Con --confirmo-test predice también test y los 108 sensibles.

    Raises:
        SystemExit: si algún documento de evaluación quedó en el entrenamiento (no debería pasar).
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.parquet")
    ap.add_argument("--C", type=float, default=1.0)
    ap.add_argument("--out", default="predicciones/e2_sin_sensibles.jsonl")
    ap.add_argument("--confirmo-test", action="store_true", help="predice también test (420) y los 108 sensibles")
    args = ap.parse_args()

    corpus = pd.read_parquet(pf.RAIZ / args.corpus)
    muestra = pd.read_csv(pf.RAIZ / "data" / "muestra.csv")
    dev, test = (set(muestra.loc[muestra["particion"] == c, "doc_id"]) for c in ("dev", "test"))
    sensibles = set(pd.read_csv(pf.RAIZ / "data" / "muestra_sensibles.csv")["doc_id"])   # lote dirigido de test
    dev_llm = muestra_relevantes.ids_dev_llm()
    extra = set(pd.read_csv(pf.RAIZ / "data" / "muestra_extra.csv")["doc_id"])
    evaluar = dev | dev_llm | (test | sensibles if args.confirmo_test else set())
    tren = corpus[~corpus["doc_id"].isin(dev | test | sensibles | dev_llm | extra)]
    prueba = corpus[corpus["doc_id"].isin(evaluar)]
    if set(tren["doc_id"]) & (dev | test | sensibles | dev_llm):
        raise SystemExit("Hay documentos de evaluación en el entrenamiento")   # no debería pasar
    print(f"Entrenamiento: {len(tren)} documentos, fuera {len(corpus) - len(tren)} (dev {len(dev)}, test {len(test)}, "
          f"sensibles {len(sensibles)}, dev_llm {len(dev_llm)}, extra {len(extra)}). A predecir: {len(prueba)}", flush=True)

    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_df=0.5, max_features=200_000, sublinear_tf=True,
                          strip_accents="unicode", lowercase=True)
    X_tren = vec.fit_transform(texto(tren))
    X_prueba = vec.transform(texto(prueba))
    regs = []
    for k in pf.PERFILES:
        y, w = etiquetas(tren, pf.cargar(k))
        ok = ~np.isnan(y)
        clf = LogisticRegression(C=args.C, class_weight="balanced", max_iter=2000)
        clf.fit(X_tren[ok], y[ok], sample_weight=w[ok])
        p = clf.predict_proba(X_prueba)[:, 1]
        print(f"Perfil {k}: {int(ok.sum())} documentos de entrenamiento, {int(y[ok].sum())} positivos débiles")
        regs += [prediccion.registro(d, k, score=float(s), p_relevante=float(s)) for d, s in zip(prueba["doc_id"], p)]
    prediccion.escribir(regs, pf.RAIZ / args.out)
    print(f"{len(regs)} predicciones -> {args.out}")


if __name__ == "__main__":
    main()
