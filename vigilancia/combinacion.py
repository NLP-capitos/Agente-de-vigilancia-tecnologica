"""Combinación de enfoques por perfil en un solo puntaje (p. ej., el agente E4 con E3).

El agente ordena bien en A y E3 en B, y sus errores son de distinto tipo (el agente descarta normativa general que
no nombra los proyectos; E3 no distingue el negocio de la empresa).

Cada enfoque se lleva a una escala común sin mirar etiquetas: el percentil de su puntaje (p_relevante si existe;
si no, score) frente a una referencia fija, los documentos de dev del mismo perfil. En dev equivale a ordenar los
documentos; en test se usa la misma referencia de dev, así que el puntaje de un documento no depende de los demás.

Dos métodos:
  rangos (por defecto)  promedio simple de los percentiles, sin ningún peso ajustado en dev.
  --cv K                un solo peso w (puntaje = w·percentil del primero + (1 − w)·percentil del segundo), elegido
                        por validación cruzada: en cada fold, el w de la grilla 0, 0,1, …, 1 con mayor AUC-PR en los
                        otros K − 1 folds; la salida es la predicción out-of-fold de los documentos con etiqueta
                        (necesita --oro y exactamente dos enfoques).
La salida no es una probabilidad (p_relevante vacío; se calibra con vigilancia.calibracion). Áreas, proyectos, tipo
y fragmentos se copian del primer enfoque (el agente).

Uso:  python -m vigilancia.combinacion --pred predicciones/e4_v3.jsonl predicciones/e3.jsonl \
          --out predicciones/combo_v3_e3.jsonl
      python -m vigilancia.combinacion --pred predicciones/e4_v3.jsonl predicciones/e3.jsonl --cv 5 \
          --oro predicciones/oro_dev_santiago.csv --out predicciones/combo_v3_e3_cv.jsonl
"""
import argparse

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold

from vigilancia import prediccion
from vigilancia.perfiles import PERFILES, RAIZ

SEMILLA = 20261020
GRILLA = np.round(np.linspace(0, 1, 11), 1)


def percentil(x, referencia):
    """Percentil medio de x en la referencia (los empates cuentan la mitad).

    Args:
        x: puntajes que se llevan a percentil.
        referencia: puntajes de la referencia (los documentos de dev del mismo perfil).

    Returns:
        np.ndarray: percentil de cada valor de x, entre 0 y 1.
    """
    ref = np.sort(referencia)
    return (np.searchsorted(ref, x, "left") + np.searchsorted(ref, x, "right")) / (2 * len(ref))


def tabla(rutas, perfil, dev):
    """Una fila por documento presente en todos los enfoques, con el percentil de cada enfoque (columnas 0, 1, …).

    La referencia de cada enfoque son los documentos de dev presentes en todos.

    Args:
        rutas: JSONL de los enfoques, en el orden de --pred.
        perfil: "A" o "B".
        dev: conjunto de doc_id de dev.

    Returns:
        pd.DataFrame: percentiles indexados por doc_id, una columna por enfoque.
    """
    puntajes = []
    for ruta in rutas:
        p = pd.DataFrame([r for r in prediccion.leer(ruta) if r["perfil"] == perfil]).set_index("doc_id")
        # Como en evaluate.py: p_relevante si el enfoque la da; si no, score
        puntajes.append(p["p_relevante"].where(p["p_relevante"].notna(), p["score"]).astype(float))
    t = pd.concat(puntajes, axis=1, join="inner", keys=range(len(rutas))).sort_index()
    ref = t[t.index.isin(dev)]
    return pd.DataFrame({i: percentil(t[i].to_numpy(), ref[i].to_numpy()) for i in t.columns}, index=t.index)


def peso_cv(t, y, folds):
    """w elegido en cada fold con los demás; devuelve el puntaje out-of-fold y los w elegidos.

    Args:
        t: matriz de percentiles con dos columnas (primer y segundo enfoque).
        y: etiqueta binaria de cada documento (1 = relevante).
        folds: número de folds K.

    Returns:
        tuple: (puntaje out-of-fold de cada documento, lista con el w de cada fold).
    """
    oof, ws = np.zeros(len(t)), []
    skf = StratifiedKFold(folds, shuffle=True, random_state=SEMILLA)
    for tren, prueba in skf.split(t, y):
        ap = [average_precision_score(y[tren], w * t[tren, 0] + (1 - w) * t[tren, 1]) for w in GRILLA]
        w = GRILLA[int(np.argmax(ap))]   # en empate, el menor w (el orden de la grilla)
        oof[prueba] = w * t[prueba, 0] + (1 - w) * t[prueba, 1]
        ws.append(float(w))
    return oof, ws


def main():
    """Combina los enfoques de --pred en cada perfil y escribe el JSONL de salida.

    Raises:
        SystemExit: si se pide --cv sin --oro o sin exactamente dos enfoques.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", nargs="+", required=True, help="JSONL de los enfoques; el primero aporta áreas, tipo…")
    ap.add_argument("--cv", type=int, default=0, help="elige un peso por validación cruzada con K folds")
    ap.add_argument("--oro", help="etiquetas (doc_id, rel_A, rel_B), solo con --cv")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.cv and (not args.oro or len(args.pred) != 2):
        raise SystemExit("--cv necesita --oro y exactamente dos enfoques")

    muestra = pd.read_csv(RAIZ / "data" / "muestra.csv")
    dev = set(muestra.loc[muestra["particion"] == "dev", "doc_id"])
    base = {(r["doc_id"], r["perfil"]): r for r in prediccion.leer(args.pred[0])}
    oro = pd.read_csv(args.oro).set_index("doc_id") if args.oro else None
    regs = []
    for k in PERFILES:
        t = tabla(args.pred, k, dev)
        if args.cv:
            t = t[t.index.isin(oro.index)]
            y = (oro.loc[t.index, f"rel_{k}"] >= 4).astype(int).to_numpy()
            s, ws = peso_cv(t.to_numpy(), y, args.cv)
            print(f"Perfil {k}: w del primer enfoque por fold = {ws}")
        else:
            s = t.mean(axis=1).to_numpy()
        for doc, v in zip(t.index, s):
            b = base[(doc, k)]
            regs.append(prediccion.registro(doc, k, score=round(float(v), 6), areas=b["areas"],
                                            proyectos=b["proyectos"], tipo=b["tipo"], fragmentos=b["fragmentos"],
                                            paginas_visitadas=b["paginas_visitadas"]))
        print(f"Perfil {k}: {len(t)} documentos")
    prediccion.escribir(regs, RAIZ / args.out)
    print(f"{len(regs)} predicciones -> {args.out}")


if __name__ == "__main__":
    main()
