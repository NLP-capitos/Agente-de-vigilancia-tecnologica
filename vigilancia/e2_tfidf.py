"""
E2: TF-IDF con regresión logística, entrenada con etiquetas débiles derivadas de los metadatos (propuesta, E2),
un modelo por perfil.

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

Se entrena con el corpus menos la muestra de 600 y la muestra extra de 200, y se predice sobre la muestra de 600.
Uso:    python -m vigilancia.e2_tfidf
Salida: predicciones/e2.jsonl (score = p_relevante = probabilidad del modelo)
"""
import argparse
import json
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from vigilancia import perfiles as pf
from vigilancia import prediccion

LEXICO_ARXIV = re.compile(r"power (system|grid)|\bgrid\b|solar|photovoltaic|wind (turbine|farm|power)|battery|"
                          r"energy storage|substation|scada|inverter|transmission line|distribution (network|system)|"
                          r"smart grid|microgrid|electricity", re.I)
MAX_PALABRAS = 3000


def areas_metadatos(doc, meta):
    """Áreas por metadatos; [] = negativo explícito; None = sin información (no entra al entrenamiento)."""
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
    return d["titulo"].fillna("") + " " + d["texto"].fillna("").map(lambda t: " ".join(t.split()[:MAX_PALABRAS]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.parquet")
    ap.add_argument("--C", type=float, default=1.0)
    ap.add_argument("--out", default="predicciones/e2.jsonl")
    args = ap.parse_args()

    corpus = pd.read_parquet(pf.RAIZ / args.corpus)
    evaluar = set(pd.read_csv(pf.RAIZ / "data" / "muestra.csv")["doc_id"])
    fuera = evaluar | set(pd.read_csv(pf.RAIZ / "data" / "muestra_extra.csv")["doc_id"])
    tren, prueba = corpus[~corpus["doc_id"].isin(fuera)], corpus[corpus["doc_id"].isin(evaluar)]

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
