"""Calibración, umbrales y política de escalamiento de cada enfoque.

Sigue el PLAN ("Partición, umbral y calibración" y "Política de escalamiento por costo"). Todo se ajusta en dev y se
aplica tal cual a test.

Por enfoque y perfil:
  1. Calibración isotónica del puntaje (p_relevante si existe; si no, score) contra la etiqueta de oro en dev.
  2. Dos puntos de operación sobre la probabilidad calibrada: F1 máximo y exhaustividad >= 95 %.
  3. Escalamiento: aceptar si p >= t_alto, descartar si p <= t_bajo, escalar en el medio; (t_bajo, t_alto) minimizan
     C = c_FN·FN + c_FP·FP + c_H·E en dev (E = escalados, que una persona resuelve bien). Se reporta además cómo
     cambian la tasa de escalamiento y la exhaustividad al variar c_FN / c_H entre 2 y 20.

Uso:
  python -m vigilancia.calibracion ajustar --pred predicciones/e4_v3.jsonl --oro mayoria --particion dev
      -> umbrales/<enfoque>.json (curva isotónica y umbrales por perfil) y reportes/calibracion_<enfoque>.md
  python -m vigilancia.calibracion aplicar --pred predicciones/e4_v3.jsonl
      -> predicciones/<enfoque>.cal.jsonl (p_relevante calibrada y decisión con t_alto / t_bajo)
El JSON de umbrales sirve también para `evaluate.py --umbrales` (usa t_f1).
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from vigilancia import prediccion
from vigilancia.evaluate import cargar_oro, cargar_pred, ece
from vigilancia.perfiles import PERFILES, RAIZ

# Costos de la política (decisión del 18 nov, antes de ver test). Los del PLAN (c_FN 10, c_FP 1, c_H 3) hacían que
# escalar nunca conviniera: c_H = 3 supera siempre el costo de una alerta falsa, (1 - p)·c_FP <= 1. Ahora una alerta
# falsa al responsable cuesta más que una revisión rápida de quien vigila (fatiga de alertas, propuesta, sección 1.1).
COSTOS = {"c_FN": 10.0, "c_FP": 3.0, "c_H": 1.0}
DIR_UMBRALES = RAIZ / "umbrales"


def umbral_f1(y, p):
    """Umbral con el F1 máximo al marcar como relevante p >= t.

    Args:
        y: etiqueta binaria de oro (1 = relevante).
        p: probabilidad calibrada de cada documento.

    Returns:
        float: el umbral, uno de los valores de p (en empate, el menor).
    """
    mejor, t_mejor = -1, 0.5
    for t in np.unique(p):
        yhat = p >= t
        tp = (yhat & (y == 1)).sum(); fp = (yhat & (y == 0)).sum(); fn = (~yhat & (y == 1)).sum()
        f1 = 2 * tp / (2 * tp + fp + fn) if tp else 0
        if f1 > mejor:
            mejor, t_mejor = f1, float(t)
    return t_mejor


def umbral_recall(y, p, meta=0.95):
    """Mayor umbral con exhaustividad >= meta.

    Args:
        y: etiqueta binaria de oro.
        p: probabilidad calibrada.
        meta: exhaustividad mínima.

    Returns:
        float: el umbral; si ninguno llega a la meta, el mínimo de p.
    """
    for t in sorted(np.unique(p), reverse=True):
        if ((p >= t) & (y == 1)).sum() >= meta * y.sum():
            return float(t)
    return float(p.min())


def costo(y, p, t_bajo, t_alto, c):
    """Costo de una política (t_bajo, t_alto): C = c_FN·FN + c_FP·FP + c_H·E.

    Args:
        y: etiqueta binaria de oro.
        p: probabilidad calibrada.
        t_bajo: se descarta si p <= t_bajo.
        t_alto: se acepta si p >= t_alto; lo del medio se escala.
        c: costos, con las claves c_FN, c_FP y c_H.

    Returns:
        tuple: (costo C, fracción escalada, exhaustividad), suponiendo que la persona resuelve bien lo escalado.
    """
    acepta, descarta = p >= t_alto, p <= t_bajo
    escala = ~acepta & ~descarta
    fn = (descarta & (y == 1)).sum()
    fp = (acepta & (y == 0)).sum()
    return c["c_FN"] * fn + c["c_FP"] * fp + c["c_H"] * escala.sum(), escala.mean(), \
        1 - fn / max(1, y.sum())          # exhaustividad: lo escalado se supone bien resuelto por la persona


def politica(y, p, c=COSTOS):
    """Busca el par (t_bajo, t_alto) de menor costo; los candidatos son 0, 1 y los valores de p.

    Args:
        y: etiqueta binaria de oro.
        p: probabilidad calibrada.
        c: costos (por defecto, COSTOS).

    Returns:
        dict: t_bajo, t_alto, costo, tasa_escalamiento y exhaustividad de la mejor política.
    """
    cand = np.unique(np.concatenate([[0.0, 1.0], p]))
    mejor = None
    for i, tb in enumerate(cand):
        for ta in cand[i:]:
            C, esc, rec = costo(y, p, tb, ta, c)
            if mejor is None or C < mejor[0]:
                mejor = (C, float(tb), float(ta), esc, rec)
    return {"t_bajo": mejor[1], "t_alto": mejor[2], "costo": float(mejor[0]), "tasa_escalamiento": float(mejor[3]),
            "exhaustividad": float(mejor[4])}


def ajustar(args):
    """Ajusta en dev la calibración isotónica, los umbrales y la política de cada perfil.

    Escribe umbrales/<enfoque>.json y reportes/calibracion_<enfoque>.md y muestra la tabla. Un perfil sin
    documentos o con una sola clase se salta.

    Args:
        args: argumentos de la línea de comandos (pred, oro, dir, bloque y particion).
    """
    nombre = Path(args.pred).name.replace(".jsonl", "")
    oro = cargar_oro(args.oro, args.dir, args.bloque)
    if args.particion:
        part = pd.read_csv(RAIZ / "data" / "muestra.csv")[["doc_id", "particion"]]
        oro = oro.merge(part, on="doc_id")
        oro = oro[oro["particion"] == args.particion]
    pred = cargar_pred(args.pred)
    salida, L = {}, [f"# Calibración y umbrales: {nombre}", "", f"Ajustado con {args.oro} ({args.particion or args.bloque}).", "",
                     "| Perfil | n | Relev. | ECE antes | ECE después* | t F1 | t R≥95 % | t_bajo | t_alto | % escalado | Exhaust. |",
                     "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    sens = ["", f"Sensibilidad de la política al cociente c_FN / c_H (c_FP = {COSTOS['c_FP']:g}, c_H = {COSTOS['c_H']:g}):", "",
            "| Perfil | c_FN / c_H | t_bajo | t_alto | % escalado | Exhaustividad |", "| --- | --- | --- | --- | --- | --- |"]
    for k in PERFILES:
        d = oro[oro["perfil"] == k].merge(pred[pred["perfil"] == k], on=["doc_id", "perfil"])
        if d.empty or d["y"].nunique() < 2:
            continue
        y, s = d["y"].to_numpy(), d["s"].to_numpy(float)
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(s, y)
        p = iso.predict(s)
        w = np.ones(len(y))
        pol = politica(y, p)
        salida[k] = {"iso_x": iso.X_thresholds_.tolist(), "iso_y": iso.y_thresholds_.tolist(),
                     "t_f1": umbral_f1(y, p), "t_r95": umbral_recall(y, p), **pol, "costos": COSTOS}
        ece_antes = ece(y, np.clip(s, 0, 1), w) if d["p_relevante"].notna().all() else np.nan
        L.append(f"| {k} | {len(d)} | {int(y.sum())} | {ece_antes:.3f} | {ece(y, p, w):.3f} | {salida[k]['t_f1']:.2f} | "
                 f"{salida[k]['t_r95']:.2f} | {pol['t_bajo']:.2f} | {pol['t_alto']:.2f} | {pol['tasa_escalamiento']:.0%} | "
                 f"{pol['exhaustividad']:.0%} |")
        for r in (2, 5, 10, 20):
            pr = politica(y, p, {"c_FN": float(r) * COSTOS["c_H"], "c_FP": COSTOS["c_FP"], "c_H": COSTOS["c_H"]})
            sens.append(f"| {k} | {r} | {pr['t_bajo']:.2f} | {pr['t_alto']:.2f} | {pr['tasa_escalamiento']:.0%} | "
                        f"{pr['exhaustividad']:.0%} |")
    L += ["", "*ECE después medido en los mismos datos del ajuste: optimista; el valor reportable es el de test."] + sens
    DIR_UMBRALES.mkdir(exist_ok=True)
    (DIR_UMBRALES / f"{nombre}.json").write_text(json.dumps(salida, indent=1), encoding="utf-8")
    (RAIZ / "reportes" / f"calibracion_{nombre}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


def aplicar(args):
    """Aplica la calibración y la política guardadas en umbrales/<enfoque>.json.

    Escribe <pred>.cal.jsonl con la p_relevante calibrada y la decisión (aceptar, descartar o escalar). Un perfil
    sin umbrales se omite.

    Args:
        args: argumentos de la línea de comandos (pred).
    """
    nombre = Path(args.pred).name.replace(".jsonl", "")
    u = json.loads((DIR_UMBRALES / f"{nombre}.json").read_text(encoding="utf-8"))
    pred = cargar_pred(args.pred)
    regs = []
    for r in pred.to_dict("records"):
        c = u.get(r["perfil"])
        if not c:
            continue
        p = float(np.interp(r["s"], c["iso_x"], c["iso_y"]))
        dec = "aceptar" if p >= c["t_alto"] else "descartar" if p <= c["t_bajo"] else "escalar"
        campos = {k: r[k] for k in prediccion.CAMPOS if k in r and k not in ("doc_id", "perfil")}
        regs.append(prediccion.registro(r["doc_id"], r["perfil"], **{**campos, "p_relevante": p, "decision": dec}))
    out = Path(args.pred).with_suffix(".cal.jsonl")
    prediccion.escribir(regs, out)
    print(f"{len(regs)} predicciones calibradas -> {out}")


def main():
    """Lee la acción (ajustar o aplicar) y sus argumentos y la ejecuta."""
    ap = argparse.ArgumentParser()
    ap.add_argument("accion", choices=["ajustar", "aplicar"])
    ap.add_argument("--pred", required=True)
    ap.add_argument("--oro", default="mayoria")
    ap.add_argument("--bloque")
    ap.add_argument("--particion", choices=["dev"], help="filtra el oro a dev (nunca se ajusta en test)")
    ap.add_argument("--dir", default=str(RAIZ / "anotaciones"))
    args = ap.parse_args()
    ajustar(args) if args.accion == "ajustar" else aplicar(args)


if __name__ == "__main__":
    main()
