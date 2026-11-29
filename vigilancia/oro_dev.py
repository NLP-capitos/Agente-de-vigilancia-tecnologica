"""Oro de dev (piloto + dev, 180 documentos) a partir de las anotaciones humanas y el consenso.

Regla, fijada antes de mirar resultados:
  - Documento en el consenso (anotaciones/consenso.csv, bloques dev y piloto): se usan sus columnas consenso_*.
  - Documento sin desacuerdo binario ni duda: la nota de cada perfil es la mediana de los anotadores (dos en dev,
    tres en el piloto), redondeada hacia abajo si cae en .5; como no hay desacuerdo binario, el redondeo no cambia si
    es relevante. Las áreas son las marcadas por al menos la mitad de los anotadores. El tipo es el más frecuente; en
    un empate se prefiere uno distinto de "ninguno" si alguna nota del documento es 3 o más, y si no, "ninguno".
  - En el piloto se usan las notas actuales de cada anotador (Wilson lo reanotó con la guía v2); las originales de la
    guía v1 solo valen para el acuerdo antes del consenso (reportes/acuerdo_piloto.md).

Solo humanos: no usa claude_dev.csv. Salida: predicciones/oro_dev_consenso.csv (doc_id, rel_A, rel_B, tipo, areas) y
predicciones/ids_dev_consenso.txt.

Uso:  python -m vigilancia.oro_dev [--consenso anotaciones/consenso.csv]
"""
import argparse
import math
from collections import Counter

import pandas as pd

from vigilancia.perfiles import RAIZ

ANOTADORES = ["santiago", "shaiel", "wilson"]


def mediana_abajo(xs):
    """Mediana de las notas, redondeada hacia abajo si cae en .5 ([3, 4] -> 3.0).

    Args:
        xs: notas de los anotadores (de 1 a 5).

    Returns:
        float: la mediana redondeada hacia abajo.
    """
    xs = sorted(xs)
    m = (xs[(len(xs) - 1) // 2] + xs[len(xs) // 2]) / 2
    return float(math.floor(m))


def main():
    """Arma el oro de dev con la regla del comienzo del módulo y lo guarda con la lista de sus doc_id."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--consenso", default=str(RAIZ / "anotaciones" / "consenso.csv"))
    args = ap.parse_args()

    et = pd.concat([pd.read_csv(RAIZ / "anotaciones" / f"{a}.csv", dtype={"areas": str}) for a in ANOTADORES],
                   ignore_index=True)
    et = et[et["bloque"].isin(["piloto", "dev"])].copy()
    et["areas"] = et["areas"].fillna("")
    con = pd.read_csv(args.consenso, dtype=str, keep_default_na=False, encoding="utf-8-sig").set_index("doc_id")

    filas = []
    for doc, g in et.groupby("doc_id"):
        if doc in con.index:
            c = con.loc[doc]
            filas.append({"doc_id": doc, "rel_A": float(c["consenso_A"]), "rel_B": float(c["consenso_B"]),
                          "tipo": c["consenso_tipo"].strip(),
                          "areas": c["consenso_areas"].strip().replace(";", "|").replace(",", "|"), "origen": "consenso"})
            continue
        n = len(g)
        marcadas = Counter(t for a in g["areas"] for t in a.split("|") if t)
        areas = "|".join(sorted(t for t, k in marcadas.items() if k >= n / 2))
        tipos = Counter(g["tipo"]).most_common()
        empate = [t for t, k in tipos if k == tipos[0][1]]
        if len(empate) > 1:
            alta = (g[["rel_A", "rel_B"]] >= 3).any().any()
            otros = [t for t in empate if t != "ninguno"]
            tipo = otros[0] if (alta and otros) else "ninguno"
        else:
            tipo = empate[0]
        filas.append({"doc_id": doc, "rel_A": mediana_abajo(g["rel_A"]), "rel_B": mediana_abajo(g["rel_B"]),
                      "tipo": tipo, "areas": areas, "origen": "anotadores"})

    oro = pd.DataFrame(filas)
    faltan = set(con.index) - set(oro["doc_id"])
    if faltan:
        print(f"AVISO: {len(faltan)} documentos del consenso no están en las anotaciones de dev o piloto")
    out = RAIZ / "predicciones" / "oro_dev_consenso.csv"
    oro.drop(columns="origen").to_csv(out, index=False)
    (RAIZ / "predicciones" / "ids_dev_consenso.txt").write_text("\n".join(oro["doc_id"]) + "\n", encoding="utf-8")
    print(f"{len(oro)} documentos ({(oro['origen'] == 'consenso').sum()} del consenso) -> {out.relative_to(RAIZ)}")
    print(f"Relevantes (nota >= 4): A {(oro['rel_A'] >= 4).sum()}, B {(oro['rel_B'] >= 4).sum()}")


if __name__ == "__main__":
    main()
