"""
Análisis de errores del agente congelado (v3_qwen3) en test: informe, sección 7.2; docs/PLAN.md, paso 10.

Solo lee archivos ya hechos (no llama al LLM ni usa la GPU, y no ajusta nada):
  - predicciones/e4_v3_qwen3.jsonl: p_relevante del agente.
  - umbrales/e4_v3_qwen3.json: curva isotónica y t_f1 congelados en dev. Un documento es positivo si la probabilidad
    calibrada es >= t_f1, igual que en reportes/test/pi1.md.
  - anotaciones/oro.csv: el oro de test (relevante = nota >= 4). No se cambia ninguna etiqueta.
  - reportes/test/ids/evaluados.txt: los 420 de test.
  - predicciones/e4_v3_qwen3.log.jsonl: la nota que generó el agente.
  - data/muestra.parquet: la fuente de cada documento.

Cómo se eligen los 50 errores (semilla 20261016):
  1. Errores = falsos negativos (FN: relevante en el oro y bajo el umbral) y falsos positivos (FP: no relevante y sobre
     el umbral), por perfil. Son cuatro grupos: A-FN, A-FP, B-FN y B-FP.
  2. Los 50 se reparten entre los cuatro grupos en proporción a su tamaño (mayor resto).
  3. Dentro de cada grupo se reparten entre fuentes, otra vez en proporción (mayor resto), y en cada fuente se sortean
     los documentos con la semilla.

Salida: reportes/test/errores_test.csv con doc_id, perfil, tipo_error, fuente, nota_oro, nota_agente, causa y
comentario. Las columnas causa y comentario se llenan a mano después de leer cada documento con la ficha y la razón
del agente; si el CSV ya existe, el script las conserva (salvo con --sobrescribir).

Uso (entorno NLP):
  python scripts/errores_test.py                # arma la muestra y el CSV base (conserva las causas ya puestas)
  python scripts/errores_test.py --resumen      # además, imprime la tabla de causas por perfil y tipo de error
  python scripts/errores_test.py --sobrescribir # rehace el CSV con causa y comentario vacíos
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
SEMILLA = 20261016
N_ERRORES = 50
UMBRAL_REL = 4
PRED = RAIZ / "predicciones" / "e4_v3_qwen3.jsonl"
LOG = RAIZ / "predicciones" / "e4_v3_qwen3.log.jsonl"
UMBRALES = RAIZ / "umbrales" / "e4_v3_qwen3.json"
ORO = RAIZ / "anotaciones" / "oro.csv"
IDS = RAIZ / "reportes" / "test" / "ids" / "evaluados.txt"
MUESTRA = RAIZ / "data" / "muestra.parquet"
SALIDA = RAIZ / "reportes" / "test" / "errores_test.csv"
COLUMNAS = ["doc_id", "perfil", "tipo_error", "fuente", "nota_oro", "nota_agente", "causa", "comentario"]


def leer_jsonl(ruta):
    """Lee un JSONL completo.

    Args:
        ruta: archivo JSONL.

    Returns:
        DataFrame con una fila por línea.
    """
    with open(ruta, encoding="utf-8") as f:
        return pd.DataFrame([json.loads(l) for l in f if l.strip()])


def errores_test():
    """Todos los errores del agente en los 420 de test, con el umbral congelado.

    Returns:
        DataFrame con doc_id, perfil, tipo_error (FN o FP), fuente, nota_oro, nota_agente y p_cal (probabilidad
        calibrada), ordenado por perfil, tipo de error, fuente y doc_id.
    """
    ids = set(IDS.read_text(encoding="utf-8").split())
    umbrales = json.loads(UMBRALES.read_text(encoding="utf-8"))
    pred = leer_jsonl(PRED)[["doc_id", "perfil", "p_relevante"]]
    log = leer_jsonl(LOG)[["doc_id", "perfil", "relevancia_generada"]]
    oro = pd.read_csv(ORO).melt(id_vars="doc_id", value_vars=["rel_A", "rel_B"], var_name="perfil",
                                value_name="nota_oro")
    oro["perfil"] = oro["perfil"].str[-1]
    fuente = pd.read_parquet(MUESTRA, columns=["doc_id", "fuente"])

    d = oro[oro["doc_id"].isin(ids)].merge(pred, on=["doc_id", "perfil"]).merge(log, on=["doc_id", "perfil"])
    d = d.merge(fuente, on="doc_id", how="left")
    # Probabilidad calibrada con la curva de dev y decisión con t_f1 (lo mismo que evaluate.py --umbrales)
    d["p_cal"] = [float(np.interp(p, umbrales[k]["iso_x"], umbrales[k]["iso_y"]))
                  for p, k in zip(d["p_relevante"], d["perfil"])]
    d["t_f1"] = d["perfil"].map(lambda k: umbrales[k]["t_f1"])
    y = d["nota_oro"] >= UMBRAL_REL
    yhat = d["p_cal"] >= d["t_f1"]
    d["tipo_error"] = np.where(y & ~yhat, "FN", np.where(~y & yhat, "FP", ""))
    d = d[d["tipo_error"] != ""].rename(columns={"relevancia_generada": "nota_agente"})
    d["nota_oro"] = d["nota_oro"].astype(int)
    return d.sort_values(["perfil", "tipo_error", "fuente", "doc_id"]).reset_index(drop=True)


def repartir(conteos, n):
    """Reparte n en proporción a unos conteos, por mayor resto.

    Args:
        conteos: Series con el tamaño de cada grupo.
        n: total a repartir (si es mayor que la suma, se toma todo).

    Returns:
        Series con cuántos se toman de cada grupo; nunca más que su tamaño.
    """
    n = min(n, int(conteos.sum()))
    cuota = conteos / conteos.sum() * n
    base = np.floor(cuota).astype(int)
    resto = (cuota - base).sort_values(ascending=False, kind="stable")
    for g in resto.index[: n - base.sum()]:
        base[g] += 1
    return base


def elegir(err, rng):
    """Elige N_ERRORES errores: proporcional por grupo (perfil y tipo) y, dentro de cada grupo, por fuente.

    Args:
        err: salida de errores_test().
        rng: generador de numpy con la semilla fija.

    Returns:
        DataFrame con los errores elegidos, en el mismo orden que err.
    """
    grupos = err.groupby(["perfil", "tipo_error"]).size()
    elegidos = []
    for (k, t), n_g in repartir(grupos, N_ERRORES).items():
        g = err[(err["perfil"] == k) & (err["tipo_error"] == t)]
        for f, n_f in repartir(g.groupby("fuente").size(), n_g).items():
            cand = g[g["fuente"] == f].index.to_numpy()
            elegidos += list(rng.choice(cand, size=n_f, replace=False))
    return err.loc[sorted(elegidos)]


def resumen(csv):
    """Tabla de causas: conteo y porcentaje por perfil y tipo de error, en markdown.

    Args:
        csv: DataFrame del CSV de errores con la columna causa llena.

    Returns:
        Texto de la tabla en markdown.
    """
    grupos = [("A", "FN"), ("A", "FP"), ("B", "FN"), ("B", "FP")]
    tot = {g: ((csv["perfil"] == g[0]) & (csv["tipo_error"] == g[1])).sum() for g in grupos}
    L = ["| Causa | " + " | ".join(f"{k} {t} (n={tot[(k, t)]})" for k, t in grupos) + f" | Total (n={len(csv)}) |",
         "| --- |" + " --- |" * (len(grupos) + 1)]
    for c, n in csv["causa"].fillna("(sin causa)").value_counts().items():
        celdas = []
        for k, t in grupos:
            m = ((csv["causa"].fillna("(sin causa)") == c) & (csv["perfil"] == k) & (csv["tipo_error"] == t)).sum()
            celdas.append(f"{m} ({m / tot[(k, t)]:.0%})" if tot[(k, t)] else "—")
        L.append(f"| {c} | " + " | ".join(celdas) + f" | {n} ({n / len(csv):.0%}) |")
    return "\n".join(L)


def main():
    """Arma la muestra, escribe el CSV (conservando causas ya puestas) e imprime conteos."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sobrescribir", action="store_true", help="rehace el CSV con causa y comentario vacíos")
    ap.add_argument("--resumen", action="store_true", help="imprime la tabla de causas del CSV")
    args = ap.parse_args()

    err = errores_test()
    print("Errores en test (umbral congelado):")
    print(err.groupby(["perfil", "tipo_error", "fuente"]).size().unstack(fill_value=0).to_string())
    m = elegir(err, np.random.default_rng(SEMILLA))
    print(f"\nElegidos: {len(m)}")
    print(m.groupby(["perfil", "tipo_error", "fuente"]).size().unstack(fill_value=0).to_string())

    out = m[COLUMNAS[:6]].copy()
    out["causa"], out["comentario"] = "", ""
    if SALIDA.exists() and not args.sobrescribir:
        previo = pd.read_csv(SALIDA, dtype=str, keep_default_na=False)
        out = out.drop(columns=["causa", "comentario"]).merge(
            previo[["doc_id", "perfil", "causa", "comentario"]], on=["doc_id", "perfil"], how="left").fillna("")
        perdidos = previo["causa"].ne("").sum() - out["causa"].ne("").sum()
        if perdidos > 0:
            print(f"AVISO: {perdidos} causas del CSV anterior ya no están en la muestra", file=sys.stderr)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out[COLUMNAS].to_csv(SALIDA, index=False, encoding="utf-8")
    print(f"-> {SALIDA.relative_to(RAIZ)}")
    if args.resumen:
        print("\n" + resumen(out))


if __name__ == "__main__":
    main()
