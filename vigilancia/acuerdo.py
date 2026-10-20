"""
Acuerdo entre anotadores (sección "Acuerdo inter-anotador" de docs/PLAN.md), antes del consenso.

Por perfil:   κ de Cohen binario (relevante = 4 o 5) y κ con ponderación cuadrática en 1–5, por par;
              α de Krippendorff ordinal (1–5) y nominal (binario) con todos los anotadores.
Áreas:        κ binario por área (presencia/ausencia), por par.
Tipo:         κ nominal por par y α nominal.
Por fuente:   κ binario por perfil (con n pequeño: leer junto con el % de acuerdo).

Además lista los documentos con desacuerdo binario, con dudas y notas, para la sesión de la guía v2.

Uso:   python -m vigilancia.acuerdo                  # bloque piloto
       python -m vigilancia.acuerdo --bloque dev
       python -m vigilancia.acuerdo --validacion-llm     # LLM frente a la persona en los 40 de validación
Salidas: reportes/acuerdo_<bloque>.md y reportes/desacuerdos_<bloque>.csv
"""
import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score

from vigilancia.perfiles import AREAS, PERFILES, RAIZ

UMBRAL = 4          # relevante si la nota es >= 4
UMBRAL_KAPPA = 0.6  # por debajo, se revisa la guía (PLAN)


def cargar(dir_anot, bloque, validacion_llm=False):
    if validacion_llm:
        # Muestra extra: etiquetas del LLM (bloque "extra") y de la persona (bloque "validacion"),
        # comparadas solo en los documentos de validación.
        asig = pd.read_csv(dir_anot / "asignacion_extra.csv")
        docs = set(asig.loc[asig["bloque"] == "validacion", "doc_id"])
        muestra = RAIZ / "data" / "muestra_extra.parquet"
    else:
        asig = pd.read_csv(dir_anot / "asignacion.csv")
        muestra = RAIZ / "data" / "muestra.parquet"
    anotadores = sorted(asig["anotador"].unique())
    filas = []
    for a in anotadores:
        ruta = dir_anot / f"{a}.csv"
        if ruta.exists():
            filas.append(pd.read_csv(ruta, dtype={"areas": str, "notas": str}))
    et = pd.concat(filas, ignore_index=True)
    if validacion_llm:
        et = et[et["doc_id"].isin(docs) & et["bloque"].isin(["extra", "validacion"])].copy()
        et["bloque"] = bloque
    else:
        et = et[et["bloque"] == bloque].copy()
    et["areas"] = et["areas"].fillna("")
    et["notas"] = et["notas"].fillna("")
    for k in PERFILES:
        et[f"bin_{k}"] = (et[f"rel_{k}"] >= UMBRAL).astype(int)
    for t in AREAS:
        et[f"area_{t}"] = et["areas"].str.split("|").apply(lambda x: int(t in x))
    fuente = pd.read_parquet(muestra, columns=["doc_id", "fuente"])
    return et.merge(fuente, on="doc_id", how="left")


def alfa(tabla, nivel):
    """α de Krippendorff. tabla: documentos × anotadores (NaN = sin dato). nivel: 'nominal' u 'ordinal'."""
    valores = np.sort(pd.unique(tabla.values.ravel()[~pd.isna(tabla.values.ravel())]))
    idx = {v: i for i, v in enumerate(valores)}
    o = np.zeros((len(valores), len(valores)))           # matriz de coincidencias
    for _, fila in tabla.iterrows():
        v = fila.dropna().values
        m = len(v)
        if m < 2:
            continue
        for i, j in itertools.permutations(range(m), 2):
            o[idx[v[i]], idx[v[j]]] += 1 / (m - 1)
    n_c = o.sum(axis=1)
    n = n_c.sum()
    if nivel == "nominal":
        d = 1 - np.eye(len(valores))
    else:  # ordinal: distancia por rangos acumulados
        d = np.zeros_like(o)
        for c, k in itertools.product(range(len(valores)), repeat=2):
            lo, hi = min(c, k), max(c, k)
            d[c, k] = (n_c[lo:hi + 1].sum() - (n_c[lo] + n_c[hi]) / 2) ** 2
    esperado = (np.outer(n_c, n_c) - np.diag(n_c)) / (n - 1)
    de = (esperado * d).sum()
    return np.nan if de == 0 else 1 - (o * d).sum() / de


def kappa(x, y, **kw):
    # κ no está definido si los dos anotadores usan una sola categoría (idéntica): se reporta NaN
    if len(set(x) | set(y)) < 2:
        return np.nan
    return cohen_kappa_score(x, y, **kw)


def pares(et, col, **kw):
    """κ por par de anotadores sobre los documentos que ambos anotaron."""
    anchos = et.pivot(index="doc_id", columns="anotador", values=col)
    res = {}
    for a, b in itertools.combinations(anchos.columns, 2):
        d = anchos[[a, b]].dropna()
        if len(d):
            res[f"{a}–{b}"] = (kappa(d[a], d[b], **kw), (d[a] == d[b]).mean(), len(d))
    return res, anchos


def media(xs):
    xs = [x for x in xs if not pd.isna(x)]
    return np.mean(xs) if xs else np.nan


def fmt(x):
    return "—" if pd.isna(x) else f"{x:.2f}"


def reporte(et, bloque):
    anot = sorted(et["anotador"].unique())
    L = [f"# Acuerdo entre anotadores: bloque {bloque}", "",
         f"Anotadores: {', '.join(anot)}. Documentos: {et['doc_id'].nunique()}. "
         f"Relevante = nota ≥ {UMBRAL}. Antes del consenso.", ""]

    L += ["## Relevancia por perfil", "",
          "| Perfil | Par | κ binario | % acuerdo binario | κ ponderado (1–5) | % notas idénticas | n |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    resumen = {}
    for k in PERFILES:
        kb, _ = pares(et, f"bin_{k}")
        kw, _ = pares(et, f"rel_{k}", weights="quadratic")
        for p in kb:
            L.append(f"| {k} | {p} | {fmt(kb[p][0])} | {kb[p][1]:.0%} | {fmt(kw[p][0])} | {kw[p][1]:.0%} | {kb[p][2]} |")
        resumen[k] = media([v[0] for v in kb.values()])
    L += ["", "| Perfil | α ordinal (1–5) | α nominal (binario) | % relevantes | κ binario medio |",
          "| --- | --- | --- | --- | --- |"]
    for k in PERFILES:
        t5 = et.pivot(index="doc_id", columns="anotador", values=f"rel_{k}")
        tb = et.pivot(index="doc_id", columns="anotador", values=f"bin_{k}")
        L.append(f"| {k} | {fmt(alfa(t5, 'ordinal'))} | {fmt(alfa(tb, 'nominal'))} | "
                 f"{et[f'bin_{k}'].mean():.0%} | {fmt(resumen[k])} |")
    for k in PERFILES:
        if resumen[k] < UMBRAL_KAPPA:
            L.append(f"\n**Perfil {k}: κ binario medio {resumen[k]:.2f} < {UMBRAL_KAPPA}. Según el plan, se revisa la guía.**")

    L += ["", "## Distribución de notas", "", "| Anotador | Perfil | 1 | 2 | 3 | 4 | 5 |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for a in anot:
        for k in PERFILES:
            c = et[et["anotador"] == a][f"rel_{k}"].value_counts()
            L.append(f"| {a} | {k} | " + " | ".join(str(c.get(i, 0)) for i in range(1, 6)) + " |")

    L += ["", "## Áreas (κ binario por área, media de los pares)", "",
          "| Área | κ medio | % acuerdo medio | Marcada (por anotador) |", "| --- | --- | --- | --- |"]
    for t in AREAS:
        r, _ = pares(et, f"area_{t}")
        marc = ", ".join(f"{a} {et[et['anotador'] == a][f'area_{t}'].sum()}" for a in anot)
        L.append(f"| {t} | {fmt(media([v[0] for v in r.values()]))} | "
                 f"{np.mean([v[1] for v in r.values()]):.0%} | {marc} |")

    r, anchos = pares(et, "tipo")
    L += ["", "## Tipo de hallazgo", "", "| Par | κ nominal | % acuerdo |", "| --- | --- | --- |"]
    L += [f"| {p} | {fmt(v[0])} | {v[1]:.0%} |" for p, v in r.items()]
    L.append(f"\nα nominal: {fmt(alfa(anchos, 'nominal'))}")

    L += ["", "## Por fuente (κ binario medio de los pares; % de acuerdo entre paréntesis)", "",
          "| Fuente | n | A | B |", "| --- | --- | --- | --- |"]
    for f, sub in et.groupby("fuente", observed=True):
        celdas = []
        for k in PERFILES:
            rr, _ = pares(sub, f"bin_{k}")
            celdas.append(f"{fmt(media([v[0] for v in rr.values()]))} "
                          f"({np.mean([v[1] for v in rr.values()]):.0%})")
        L.append(f"| {f} | {sub['doc_id'].nunique()} | {celdas[0]} | {celdas[1]} |")
    L += ["", "κ = — cuando todos usaron la misma categoría (κ no está definido).", ""]
    return "\n".join(L)


def desacuerdos(et):
    """Documentos donde los anotadores no coinciden en la decisión binaria de algún perfil."""
    filas = []
    for doc, g in et.groupby("doc_id"):
        dis = [k for k in PERFILES if g[f"bin_{k}"].nunique() > 1]
        if not dis and not g["duda"].any():
            continue
        fila = {"doc_id": doc, "fuente": g["fuente"].iloc[0], "desacuerdo": "+".join(dis),
                "duda": int(g["duda"].sum())}
        for _, r in g.iterrows():
            a = r["anotador"]
            fila[f"{a}_A"], fila[f"{a}_B"] = r["rel_A"], r["rel_B"]
            fila[f"{a}_areas"], fila[f"{a}_tipo"] = r["areas"], r["tipo"]
            fila[f"{a}_notas"] = r["notas"]
        filas.append(fila)
    d = pd.DataFrame(filas)
    return d.sort_values(["desacuerdo", "duda"], ascending=False) if len(d) else d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bloque", default="piloto")
    ap.add_argument("--dir", default=str(RAIZ / "anotaciones"))
    ap.add_argument("--out", default=str(RAIZ / "reportes"))
    ap.add_argument("--validacion-llm", action="store_true",
                    help="compara las etiquetas del LLM con las de la persona en la validación de la muestra extra")
    args = ap.parse_args()
    if args.validacion_llm:
        args.bloque = "validacion_llm"
    et = cargar(Path(args.dir), args.bloque, args.validacion_llm)
    # Con un solo anotador no hay acuerdo que medir, y el reporte mostraría sus etiquetas a los demás
    faltan = et.groupby("anotador")["doc_id"].nunique()
    if len(faltan) < 2 or faltan.min() < et["doc_id"].nunique():
        print(f"Bloque {args.bloque}: no todos los anotadores han terminado ({faltan.to_dict()} de "
              f"{et['doc_id'].nunique()} documentos). No se genera el reporte.")
        return
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    texto = reporte(et, args.bloque)
    (out / f"acuerdo_{args.bloque}.md").write_text(texto, encoding="utf-8")
    d = desacuerdos(et)
    d.to_csv(out / f"desacuerdos_{args.bloque}.csv", index=False)
    print(texto)
    print(f"\n{len(d)} documentos con desacuerdo o duda -> {out / f'desacuerdos_{args.bloque}.csv'}")


if __name__ == "__main__":
    main()
