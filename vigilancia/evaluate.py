"""
Métricas de nivel 1 (docs/PLAN.md): compara las predicciones de uno o varios enfoques (JSONL en el formato común)
con las etiquetas de oro, por perfil.

Relevancia (relevante = nota de oro >= 4):
  sin umbral   AUC-PR, precisión con exhaustividad >= 95 %, WSS@95
  con umbral   precisión, exhaustividad, especificidad, F1
  calibración  ECE con 10 bins (solo si el enfoque da p_relevante)
  intervalos   bootstrap por documento (1.000 remuestreos) para F1 y AUC-PR
  comparación  McNemar pareado entre enfoques, con el mismo umbral de cada uno
Áreas: F1 micro sobre T1–T6. Tipo: exactitud.
Ponderación: con --ponderar, cada documento pesa según su probabilidad de inclusión en la muestra
(columna `peso` de data/muestra.csv), para las métricas que dependen de la prevalencia.

Umbral: el de un archivo --umbrales (JSON {enfoque: {perfil: t}}) fijado en dev; sin él, el que maximiza F1 en los
mismos datos (optimista: solo para explorar dev, nunca para reportar test).

Etiquetas de oro: --oro anotaciones/oro.csv (doc_id, rel_A, rel_B, areas, tipo; tras el consenso), o
--oro mayoria para usar la mediana de los anotadores disponibles (etiquetas de juguete mientras no hay consenso).

Uso:  python -m vigilancia.evaluate --pred predicciones/e1.jsonl predicciones/e4_v2.jsonl --oro mayoria --bloque piloto
"""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from sklearn.metrics import average_precision_score, precision_recall_curve

from vigilancia.perfiles import AREAS, PERFILES, RAIZ

UMBRAL_REL = 4
N_BOOT = 1000


# ---------- Datos ----------

def oro_mayoria(dir_anot, bloque):
    """Etiquetas de juguete: mediana de las notas de los anotadores disponibles; áreas por mayoría; tipo por moda."""
    filas = [pd.read_csv(r, dtype={"areas": str}) for r in Path(dir_anot).glob("*.csv")
             if r.stem not in ("asignacion", "asignacion_extra", "claude")]
    et = pd.concat(filas)
    if bloque:
        et = et[et["bloque"] == bloque]
    et["areas"] = et["areas"].fillna("")
    out = []
    for doc, g in et.groupby("doc_id"):
        n = len(g)
        areas = [t for t in AREAS if sum(t in a.split("|") for a in g["areas"]) * 2 > n]
        out.append({"doc_id": doc, "rel_A": g["rel_A"].median(), "rel_B": g["rel_B"].median(),
                    "areas": "|".join(areas), "tipo": g["tipo"].mode().iloc[0], "n_anotadores": n})
    return pd.DataFrame(out)


def cargar_oro(arg, dir_anot, bloque):
    oro = oro_mayoria(dir_anot, bloque) if arg == "mayoria" else pd.read_csv(arg, dtype={"areas": str})
    oro["areas"] = oro["areas"].fillna("")
    largo = oro.melt(id_vars=["doc_id", "areas", "tipo"], value_vars=["rel_A", "rel_B"], var_name="perfil",
                     value_name="nota")
    largo["perfil"] = largo["perfil"].str[-1]
    largo["y"] = (largo["nota"] >= UMBRAL_REL).astype(int)
    return largo


def cargar_pred(ruta):
    with open(ruta, encoding="utf-8") as f:
        p = pd.DataFrame([json.loads(l) for l in f if l.strip()])
    # Para ordenar se usa p_relevante si existe; si no, el score del enfoque
    p["s"] = p["p_relevante"].where(p["p_relevante"].notna(), p["score"]).astype(float)
    return p


# ---------- Métricas ----------

def umbral_f1(y, s):
    pr, rc, th = precision_recall_curve(y, s)
    f1 = 2 * pr * rc / np.clip(pr + rc, 1e-12, None)
    return float(th[np.nanargmax(f1[:-1])]) if len(th) else 0.5


def con_umbral(y, yhat, w):
    tp = (w * (y == 1) * (yhat == 1)).sum(); fp = (w * (y == 0) * (yhat == 1)).sum()
    fn = (w * (y == 1) * (yhat == 0)).sum(); tn = (w * (y == 0) * (yhat == 0)).sum()
    p = tp / (tp + fp) if tp + fp else np.nan
    r = tp / (tp + fn) if tp + fn else np.nan
    return {"precision": p, "exhaustividad": r, "especificidad": tn / (tn + fp) if tn + fp else np.nan,
            "F1": 2 * p * r / (p + r) if p and r and p + r else 0.0}


def sin_umbral(y, s, w):
    if y.sum() == 0 or y.sum() == len(y):
        return {"AUC-PR": np.nan, "P@R95": np.nan, "WSS@95": np.nan}
    orden = np.argsort(-s, kind="stable")
    ys, ws = y[orden], w[orden]
    tp = np.cumsum(ws * ys); total_pos = (ws * ys).sum(); total = ws.sum()
    k = int(np.argmax(tp >= 0.95 * total_pos))          # primer corte con exhaustividad >= 95 %
    revisados = ws[: k + 1].sum()
    return {"AUC-PR": average_precision_score(y, s, sample_weight=w),
            "P@R95": tp[k] / revisados,
            "WSS@95": (total - revisados) / total - 0.05}   # trabajo ahorrado frente a revisar todo (Cohen, 2006)


def ece(y, p, w, bins=10):
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return sum(w[idx == b].sum() / w.sum() * abs(np.average(y[idx == b], weights=w[idx == b]) -
                                                  np.average(p[idx == b], weights=w[idx == b]))
               for b in range(bins) if (idx == b).any())


def bootstrap(y, s, yhat, w, rng):
    f1s, aps = [], []
    n = len(y)
    for _ in range(N_BOOT):
        i = rng.integers(0, n, n)
        if y[i].sum() in (0, n):
            continue
        f1s.append(con_umbral(y[i], yhat[i], w[i])["F1"])
        aps.append(average_precision_score(y[i], s[i], sample_weight=w[i]))
    q = lambda v: (np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5)) if v else (np.nan, np.nan)
    return q(f1s), q(aps)


def f1_areas(oro_areas, pred_areas):
    tp = fp = fn = 0
    for o, p in zip(oro_areas, pred_areas):
        o, p = set(filter(None, o.split("|"))), set(p or [])
        tp += len(o & p); fp += len(p - o); fn += len(o - p)
    return 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else np.nan


def mcnemar(a_ok, b_ok):
    b, c = int((a_ok & ~b_ok).sum()), int((~a_ok & b_ok).sum())
    return b, c, (binomtest(b, b + c).pvalue if b + c else 1.0)


# ---------- Reporte ----------

def fmt(x, pct=False):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else (f"{x:.0%}" if pct else f"{x:.2f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", nargs="+", required=True)
    ap.add_argument("--oro", default="mayoria")
    ap.add_argument("--bloque", help="filtra el oro por bloque (solo con --oro mayoria)")
    ap.add_argument("--dir", default=str(RAIZ / "anotaciones"))
    ap.add_argument("--umbrales")
    ap.add_argument("--ponderar", action="store_true")
    ap.add_argument("--out", default=str(RAIZ / "reportes" / "evaluacion.md"))
    args = ap.parse_args()

    oro = cargar_oro(args.oro, args.dir, args.bloque)
    pesos = pd.read_csv(RAIZ / "data" / "muestra.csv")[["doc_id", "peso", "fuente"]]
    umbrales = json.load(open(args.umbrales, encoding="utf-8")) if args.umbrales else {}
    rng = np.random.default_rng(20261020)
    L = [f"# Evaluación de nivel 1", "", f"Oro: {args.oro}" + (f" (bloque {args.bloque})" if args.bloque else "") +
         f". Ponderado: {'sí' if args.ponderar else 'no'}. Umbral: {'fijado en dev' if umbrales else 'máximo F1 en estos datos (optimista)'}.", ""]
    filas, aciertos = [], {}
    for ruta in args.pred:
        nombre = Path(ruta).name.replace(".jsonl", "")
        pred = cargar_pred(ruta)
        for k in PERFILES:
            d = oro[oro["perfil"] == k].merge(pred[pred["perfil"] == k], on=["doc_id", "perfil"],
                                              suffixes=("", "_pred")).merge(pesos, on="doc_id", how="left")
            if d.empty:
                continue
            y, s = d["y"].to_numpy(), d["s"].to_numpy()
            w = d["peso"].fillna(1).to_numpy() if args.ponderar else np.ones(len(d))
            t = umbrales.get(nombre, {}).get(k) or umbral_f1(y, s)
            yhat = (s >= t).astype(int)
            m = {**con_umbral(y, yhat, w), **sin_umbral(y, s, w)}
            (f1_lo, f1_hi), (ap_lo, ap_hi) = bootstrap(y, s, yhat, w, rng)
            tiene_p = d["p_relevante"].notna().all()
            filas.append({"enfoque": nombre, "perfil": k, "n": len(d), "pos": int(y.sum()), "umbral": t, **m,
                          "F1_ic": (f1_lo, f1_hi), "AUC_ic": (ap_lo, ap_hi),
                          "ECE": ece(y, d["p_relevante"].to_numpy(float), w) if tiene_p else np.nan,
                          "F1 áreas": f1_areas(d["areas"], d["areas_pred"]) if d["areas_pred"].map(bool).any() else np.nan,
                          "tipo": (d["tipo"] == d["tipo_pred"]).mean() if d["tipo_pred"].notna().any() else np.nan})
            aciertos[(nombre, k)] = pd.Series(yhat == y, index=d["doc_id"])
    L += ["| Enfoque | Perfil | n | Relev. | Umbral | P | R | Esp. | F1 [IC 95 %] | AUC-PR [IC 95 %] | P@R95 | WSS@95 | ECE | F1 áreas | Tipo |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for f in filas:
        L.append(f"| {f['enfoque']} | {f['perfil']} | {f['n']} | {f['pos']} | {fmt(f['umbral'])} | {fmt(f['precision'])} | "
                 f"{fmt(f['exhaustividad'])} | {fmt(f['especificidad'])} | {fmt(f['F1'])} [{fmt(f['F1_ic'][0])}, {fmt(f['F1_ic'][1])}] | "
                 f"{fmt(f['AUC-PR'])} [{fmt(f['AUC_ic'][0])}, {fmt(f['AUC_ic'][1])}] | {fmt(f['P@R95'])} | {fmt(f['WSS@95'])} | "
                 f"{fmt(f['ECE'])} | {fmt(f['F1 áreas'])} | {fmt(f['tipo'], True)} |")
    nombres = sorted({e for e, _ in aciertos})
    if len(nombres) > 1:
        L += ["", "McNemar pareado (b = solo el primero acierta, c = solo el segundo):", "",
              "| Perfil | Enfoques | b | c | p |", "| --- | --- | --- | --- | --- |"]
        for k in PERFILES:
            for a, b in itertools.combinations(nombres, 2):
                if (a, k) in aciertos and (b, k) in aciertos:
                    x, z = aciertos[(a, k)].align(aciertos[(b, k)], join="inner")
                    bb, cc, pv = mcnemar(x.to_numpy(), z.to_numpy())
                    L.append(f"| {k} | {a} vs {b} | {bb} | {cc} | {pv:.3f} |")
    texto = "\n".join(L) + "\n"
    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
