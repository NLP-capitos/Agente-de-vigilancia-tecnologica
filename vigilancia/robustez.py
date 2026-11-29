"""Robustez del nivel 1: qué tanto se sostiene un enfoque cuando se calibra en una parte y se evalúa en otra.

Viene de la propuesta ("Robustez") y del PLAN (semana 3). Solo calcula a partir de JSONL ya hechos y un oro: no llama
al LLM ni usa la GPU.

En cada corte, por enfoque y perfil:
  - parte de calibración: regresión isotónica del puntaje (p_relevante si existe; si no, score) y umbral de máximo F1
    sobre la probabilidad calibrada, como en vigilancia.calibracion;
  - parte de evaluación: esa curva y ese umbral, sin reajustar. P, R, F1 y AUC-PR con IC 95 % por bootstrap, ECE y κ.

Ejes (--ejes):
  temporal     avisos de CISA hasta 2022 -> de 2023 en adelante, y lo mismo con la normativa (CREG y CNO). Año: `anio`
               del corpus.
  fuentes      una fuente -> las demás, para cada una de las seis.
  idioma       español -> inglés e inglés -> español. Idioma: `idioma` del corpus.
Formulación (--parafrasis, una o varias versiones del mismo agente): F1 de cada versión, con su media y desviación. Las
paráfrasis solo se corren en dev (scripts/corrida/cola.txt), así que no hay otra partición donde calibrar: la curva y el
umbral salen de validación cruzada (--folds, con los mismos folds para todas las versiones) y el F1 se mide con las
decisiones fuera de cada fold. Se comparan solo los documentos que están en todas las versiones.

Pocos positivos: si una parte tiene menos de --min-pos relevantes, el resultado sale con un aviso y se lee como indicio.
Si la calibración no tiene positivos, o no tiene negativos, no se puede calibrar y la fila queda vacía. Si la evaluación
no tiene positivos, solo se reporta lo que está definido. Con dev180 pasa en casi todos los cortes: esto es para test.

Test: si el oro tiene documentos de test, no corre sin --confirmo-test.
Uso:    python -m vigilancia.robustez --pred predicciones/e4_v3_qwen3.jsonl predicciones/e3.jsonl \
            --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/robustez_dev180.md
        python -m vigilancia.robustez --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt \
            --parafrasis predicciones/e4_v3_qwen3.jsonl predicciones/e4_v3_qwen3_p1.jsonl predicciones/e4_v3_qwen3_p2.jsonl
Salida: un reporte en markdown (--out).
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import StratifiedKFold

from vigilancia.calibracion import umbral_f1
from vigilancia.evaluate import (bootstrap, cargar_oro, cargar_pred, con_umbral, ece, exigir_confirmacion_test, fmt,
                                 kappa_binaria, sin_umbral)
from vigilancia.perfiles import PERFILES, RAIZ

ANIO_CORTE = 2022
FUENTES = ("creg", "cno", "cisa", "revistas", "arxiv", "openalex")
MIN_POS = 5
FOLDS = 5
SEMILLA = 20261104


# ---------- Partes de cada eje ----------

def cortes(meta, ejes):
    """Los cortes pedidos, cada uno con su parte de calibración y su parte de evaluación.

    Args:
        meta: DataFrame con doc_id, fuente, idioma y anio.
        ejes: ejes pedidos (temporal, fuentes, idioma).

    Returns:
        list[tuple]: [(eje, nombre de la calibración, nombre de la evaluación, doc_id de una parte, de la otra)].
    """
    salida = []
    if "temporal" in ejes:
        for nombre, fuentes in (("CISA", ["cisa"]), ("normativa", ["creg", "cno"])):
            g = meta[meta["fuente"].isin(fuentes) & meta["anio"].notna()]
            salida.append(("temporal", f"{nombre} hasta {ANIO_CORTE}", f"{nombre} desde {ANIO_CORTE + 1}",
                           set(g.loc[g["anio"] <= ANIO_CORTE, "doc_id"]), set(g.loc[g["anio"] > ANIO_CORTE, "doc_id"])))
    if "fuentes" in ejes:
        for f in FUENTES:
            salida.append(("fuentes", f, "las demás", set(meta.loc[meta["fuente"] == f, "doc_id"]),
                           set(meta.loc[meta["fuente"] != f, "doc_id"])))
    if "idioma" in ejes:
        nombres = {"es": "español", "en": "inglés"}
        for a, b in (("es", "en"), ("en", "es")):
            salida.append(("idioma", nombres[a], nombres[b], set(meta.loc[meta["idioma"] == a, "doc_id"]),
                           set(meta.loc[meta["idioma"] == b, "doc_id"])))
    return salida


# ---------- Cálculo ----------

def calibrar(y, s):
    """Curva isotónica y umbral de máximo F1 en la parte de calibración.

    Args:
        y: etiqueta binaria de oro.
        s: puntaje del enfoque.

    Returns:
        tuple: (IsotonicRegression ajustada, umbral sobre la probabilidad calibrada).
    """
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(s, y)
    return iso, umbral_f1(y, iso.predict(s))


def medir(y, s, p, t, rng):
    """Métricas de la parte de evaluación.

    s ordena (AUC-PR); p, la probabilidad calibrada, decide con el umbral t.

    Args:
        y: etiqueta binaria de oro.
        s: puntaje del enfoque.
        p: probabilidad calibrada.
        t: umbral.
        rng: generador aleatorio del bootstrap.

    Returns:
        dict: P, R, F1 y AUC-PR (con sus IC 95 % en F1_ic y AUC_ic), ECE y kappa.
    """
    w = np.ones(len(y))
    yhat = (p >= t).astype(int)
    (f1_lo, f1_hi), (ap_lo, ap_hi) = bootstrap(y, s, yhat, w, rng)
    m = con_umbral(y, yhat, w)
    return {"P": m["precision"], "R": m["exhaustividad"], "F1": m["F1"], "F1_ic": (f1_lo, f1_hi),
            "AUC-PR": sin_umbral(y, s, w)["AUC-PR"], "AUC_ic": (ap_lo, ap_hi), "ECE": ece(y, p, w),
            "kappa": kappa_binaria(y, yhat, w)}


def fila_corte(corte, d, enfoque, perfil, min_pos, rng):
    """Una fila de la tabla: calibra en una parte y evalúa en la otra.

    Si la calibración no tiene positivos o no tiene negativos, la fila sale sin umbral ni métricas.

    Args:
        corte: un corte de cortes().
        d: DataFrame (doc_id, y, s) del enfoque y perfil.
        enfoque: nombre del enfoque.
        perfil: "A" o "B".
        min_pos: por debajo de estos relevantes, la fila lleva un aviso.
        rng: generador aleatorio del bootstrap.

    Returns:
        dict: tamaños, relevantes, umbral y avisos y, si se pudo evaluar, las métricas de medir().
    """
    eje, nom_cal, nom_ev, ids_cal, ids_ev = corte
    c, e = d[d["doc_id"].isin(ids_cal)], d[d["doc_id"].isin(ids_ev)]
    y_c, s_c, y_e, s_e = c["y"].to_numpy(), c["s"].to_numpy(), e["y"].to_numpy(), e["s"].to_numpy()
    fila = {"eje": eje, "cal": nom_cal, "ev": nom_ev, "enfoque": enfoque, "perfil": perfil, "n_cal": len(c),
            "pos_cal": int(y_c.sum()), "n_ev": len(e), "pos_ev": int(y_e.sum()), "umbral": None, "avisos": []}
    if not len(e):
        fila["avisos"].append("nada que evaluar")
    if fila["pos_cal"] in (0, len(c)):
        fila["avisos"].append("no se puede calibrar: la calibración no tiene positivos o no tiene negativos")
        return fila
    if fila["pos_cal"] < min_pos:
        fila["avisos"].append(f"pocos positivos en la calibración ({fila['pos_cal']})")
    if len(e) and fila["pos_ev"] < min_pos:
        fila["avisos"].append("sin positivos en la evaluación" if not fila["pos_ev"]
                              else f"pocos positivos en la evaluación ({fila['pos_ev']})")
    iso, fila["umbral"] = calibrar(y_c, s_c)
    if len(e):
        fila.update(medir(y_e, s_e, iso.predict(s_e), fila["umbral"], rng))
    return fila


def f1_cruzado(y, s, folds, rng):
    """Formulación: curva y umbral en K−1 folds, decisiones en el que queda fuera.

    K baja si hay menos positivos o negativos que folds.

    Args:
        y: etiqueta binaria de oro.
        s: puntaje de la versión.
        folds: número de folds pedido.
        rng: generador aleatorio del bootstrap.

    Returns:
        dict | None: las métricas de medir() con todas las decisiones juntas, o None si no hay positivos (o
            negativos) suficientes para calibrar.
    """
    k = min(folds, int(y.sum()), int((1 - y).sum()))
    if k < 2:
        return None
    p, t_doc = np.zeros(len(y)), np.zeros(len(y))
    for a, b in StratifiedKFold(k, shuffle=True, random_state=SEMILLA).split(s, y):
        iso, t = calibrar(y[a], s[a])
        p[b], t_doc[b] = iso.predict(s[b]), t
    # Cada documento se decide con el umbral de su fold: se pasa a p − t, así el umbral común es 0 (el ECE usa p)
    m = medir(y, s, p - t_doc, 0.0, rng)
    m["ECE"] = ece(y, p, np.ones(len(y)))
    return m


def tabla_formulacion(rutas, oro, min_pos, folds, rng):
    """Filas por versión y perfil, y media y desviación del F1 y del AUC-PR entre versiones.

    Solo entran los documentos que están en todas las versiones.

    Args:
        rutas: JSONL de las versiones del prompt.
        oro: oro como lo da evaluate.cargar_oro (doc_id, perfil, y).
        min_pos: por debajo de estos relevantes, la fila lleva un aviso.
        folds: folds de la validación cruzada.
        rng: generador aleatorio del bootstrap.

    Returns:
        list[str]: líneas del reporte en markdown.
    """
    preds = {Path(r).name.replace(".jsonl", ""): cargar_pred(r) for r in rutas}
    L = [f"## Formulación: {len(preds)} versiones del prompt", "",
         f"Curva y umbral por validación cruzada con {folds} folds; las mismas particiones para todas las versiones.", "",
         "| Perfil | Versión | n | Relev. | F1 [IC 95 %] | AUC-PR [IC 95 %] | ECE | κ | Aviso |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    resumen = ["", "| Perfil | Versiones | F1 media ± desv. | AUC-PR media ± desv. |", "| --- | --- | --- | --- |"]
    for k in PERFILES:
        base = oro[oro["perfil"] == k]
        comunes = set(base["doc_id"])
        for nombre, p in preds.items():
            comunes &= set(p.loc[p["perfil"] == k, "doc_id"])
        if not comunes:
            print(f"AVISO: formulación, perfil {k}: no hay documentos comunes a todas las versiones")
            continue
        base = base[base["doc_id"].isin(comunes)].sort_values("doc_id")
        y = base["y"].to_numpy()
        f1s, aucs = [], []
        for nombre, p in preds.items():
            faltan = len(set(base["doc_id"])) < len(oro[oro["perfil"] == k])
            s = base[["doc_id"]].merge(p[p["perfil"] == k], on="doc_id")["s"].to_numpy(float)
            m = f1_cruzado(y, s, folds, rng)
            aviso = []
            if faltan:
                aviso.append("solo documentos comunes a las versiones")
            if y.sum() < min_pos:
                aviso.append(f"pocos positivos ({int(y.sum())})")
            if m is None:
                aviso.append("no se puede calibrar")
                print(f"AVISO: formulación, {nombre} {k}: {'; '.join(aviso)}")
                L.append(f"| {k} | {nombre} | {len(y)} | {int(y.sum())} | — | — | — | — | {'; '.join(aviso)} |")
                continue
            if aviso:
                print(f"AVISO: formulación, {nombre} {k}: {'; '.join(aviso)}")
            f1s.append(m["F1"])
            aucs.append(m["AUC-PR"])
            L.append(f"| {k} | {nombre} | {len(y)} | {int(y.sum())} | {fmt(m['F1'])} [{fmt(m['F1_ic'][0])}, {fmt(m['F1_ic'][1])}] | "
                     f"{fmt(m['AUC-PR'])} [{fmt(m['AUC_ic'][0])}, {fmt(m['AUC_ic'][1])}] | {fmt(m['ECE'])} | {fmt(m['kappa'])} | "
                     f"{'; '.join(aviso)} |")
        resumen.append(f"| {k} | {len(f1s)} | {media_desv(f1s)} | {media_desv(aucs)} |")
    return L + resumen


def media_desv(v):
    """Media ± desviación estándar, como texto para la tabla.

    Args:
        v: valores (el F1 o el AUC-PR de cada versión).

    Returns:
        str: "media ± desv."; con un solo valor, ese valor, y "—" si no hay ninguno.
    """
    if not v:
        return "—"
    return f"{np.mean(v):.2f} ± {np.std(v, ddof=1):.2f}" if len(v) > 1 else f"{v[0]:.2f} (una sola versión)"


# ---------- Reporte ----------

def linea(f):
    """Fila en markdown de la tabla de cortes.

    Args:
        f: fila de fila_corte().

    Returns:
        str: la fila.
    """
    ic = lambda c: f"[{fmt(f[c][0])}, {fmt(f[c][1])}]" if c in f else ""
    return (f"| {f['eje']} | {f['cal']} | {f['ev']} | {f['enfoque']} | {f['perfil']} | {f['n_cal']} | {f['pos_cal']} | "
            f"{fmt(f['umbral'])} | {f['n_ev']} | {f['pos_ev']} | {fmt(f.get('P'))} | {fmt(f.get('R'))} | "
            f"{fmt(f.get('F1'))} {ic('F1_ic')} | {fmt(f.get('AUC-PR'))} {ic('AUC_ic')} | {fmt(f.get('ECE'))} | "
            f"{fmt(f.get('kappa'))} | {'; '.join(f['avisos'])} |")


def main():
    """Arma el reporte de robustez (cortes y formulación) y lo escribe en --out.

    Raises:
        SystemExit: si no hay ni --pred ni --parafrasis, o si el oro tiene documentos de test y falta --confirmo-test.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", nargs="*", default=[], help="JSONL de los enfoques para los ejes temporal, fuentes e idioma")
    ap.add_argument("--parafrasis", nargs="*", default=[], help="JSONL de las versiones del prompt (eje de formulación)")
    ap.add_argument("--oro", required=True, help="CSV de oro (doc_id, rel_A, rel_B, areas, tipo) o mayoria con --bloque")
    ap.add_argument("--bloque", help="solo con --oro mayoria")
    ap.add_argument("--dir", default=str(RAIZ / "anotaciones"))
    ap.add_argument("--ids", help="archivo con los doc_id a usar (uno por línea); por defecto, todos los del oro")
    ap.add_argument("--ejes", default="temporal,fuentes,idioma")
    ap.add_argument("--min-pos", type=int, default=MIN_POS, help="por debajo de estos relevantes, la fila lleva un aviso")
    ap.add_argument("--folds", type=int, default=FOLDS, help="folds de la validación cruzada en formulación")
    ap.add_argument("--confirmo-test", action="store_true", help="necesario si el oro tiene documentos de test")
    ap.add_argument("--out", default=str(RAIZ / "reportes" / "robustez.md"))
    args = ap.parse_args()
    if not args.pred and not args.parafrasis:
        raise SystemExit("Nada que hacer: falta --pred, --parafrasis o los dos")

    oro = cargar_oro(args.oro, args.dir, args.bloque)
    if args.ids:
        with open(args.ids, encoding="utf-8") as f:
            oro = oro[oro["doc_id"].isin({l.strip() for l in f if l.strip()})]
    exigir_confirmacion_test(oro["doc_id"], args.confirmo_test)
    rng = np.random.default_rng(SEMILLA)
    L = ["# Robustez", "", f"Oro: {args.oro}" + (f", documentos de {Path(args.ids).name}" if args.ids else "") +
         f" ({oro['doc_id'].nunique()} documentos). Aviso con menos de {args.min_pos} relevantes en una parte.", ""]
    if args.pred:
        meta = pd.read_parquet(RAIZ / "data" / "corpus.parquet", columns=["doc_id", "fuente", "idioma", "anio"])
        meta = meta[meta["doc_id"].isin(set(oro["doc_id"]))].astype({"fuente": str, "idioma": str})
        meta["anio"] = pd.to_numeric(meta["anio"], errors="coerce")
        sin_meta = oro["doc_id"].nunique() - len(meta)
        if sin_meta:
            print(f"AVISO: {sin_meta} documentos del oro no están en el corpus y no entran a ningún corte")
        L += ["## Calibrar en una parte y evaluar en otra", "",
              "| Eje | Calibra en | Evalúa en | Enfoque | Perfil | n cal. | Relev. cal. | Umbral | n eval. | Relev. eval. | P | R | F1 [IC 95 %] | AUC-PR [IC 95 %] | ECE | κ | Aviso |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        ejes = cortes(meta, args.ejes.split(","))
        for ruta in args.pred:
            nombre = Path(ruta).name.replace(".jsonl", "")
            pred = cargar_pred(ruta)
            for k in PERFILES:
                d = oro[oro["perfil"] == k][["doc_id", "y"]].merge(pred.loc[pred["perfil"] == k, ["doc_id", "s"]], on="doc_id")
                if d.empty:
                    print(f"AVISO: {nombre} no tiene predicciones del perfil {k} para estos documentos")
                    continue
                for corte in ejes:
                    f = fila_corte(corte, d, nombre, k, args.min_pos, rng)
                    if f["avisos"]:
                        print(f"AVISO: {f['eje']}, {f['cal']} -> {f['ev']}, {nombre} {k}: {'; '.join(f['avisos'])}")
                    L.append(linea(f))
        L.append("")
    if args.parafrasis:
        L += tabla_formulacion(args.parafrasis, oro, args.min_pos, args.folds, rng) + [""]
    texto = "\n".join(L)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
