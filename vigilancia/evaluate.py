"""Métricas de nivel 1 (docs/PLAN.md): compara las predicciones con las etiquetas de oro, por perfil.

Las predicciones son de uno o varios enfoques, en JSONL con el formato común.

Relevancia (relevante = nota de oro >= 4):
  sin umbral   AUC-PR, precisión con exhaustividad >= 95 %, WSS@95
  con umbral   precisión, exhaustividad, especificidad, F1
  calibración  ECE con 10 bins (solo si el enfoque da p_relevante)
  intervalos   bootstrap por documento (1.000 remuestreos) para F1 y AUC-PR
  comparación  McNemar pareado entre enfoques, con el mismo umbral de cada uno
  concordancia κ de Cohen binario entre el enfoque (con el umbral en uso) y el oro; — si no está definido
Áreas: F1 micro sobre T1–T6 y F1 macro por área. Tipo: exactitud y F1 macro por tipo de hallazgo (con `ninguno`).
Ponderación: con --ponderar, cada documento pesa según su probabilidad de inclusión en la muestra
(columna `peso` de data/muestra.csv), para las métricas que dependen de la prevalencia.

Umbral: fijado en dev con --umbrales, que acepta uno o varios JSON: los de vigilancia.calibracion
(umbrales/<enfoque>.json, el nombre del archivo es el del enfoque; se usa t_f1 sobre la probabilidad calibrada con su
curva isotónica, o directamente si el enfoque es un <enfoque>.cal.jsonl de `calibracion aplicar`) o uno
{enfoque: {perfil: t}}. Sin umbral de dev se usa el que maximiza F1 en los mismos datos (optimista: solo para
explorar dev, nunca para reportar test); en la tabla queda marcado con *.

Etiquetas de oro: --oro anotaciones/oro.csv (doc_id, rel_A, rel_B, areas, tipo; tras el consenso), o
--oro mayoria para usar la mediana de los anotadores humanos (etiquetas de juguete mientras no hay consenso).
--bloque filtra por bloque de anotación (uno o varios: --bloque test,test_sensibles; solo con --oro mayoria) y --ids
por documentos. Las áreas del oro pueden venir separadas por "|" o por ";".
El oro puede tener documentos que no están en data/muestra.csv (p. ej. predicciones/oro_dev_llm.csv, el dev
auxiliar etiquetado por Claude): pesan 1 con --ponderar (con un aviso) y no tienen bloque.

PI2: entre los documentos sensibles (relevantes para un perfil y no para el otro), proporción en que el enfoque
cambia en la dirección correcta, por decisión (acierta en A y en B con el umbral de cada perfil; IC de Wilson) y por
orden (puntaje mayor en el perfil para el que es relevante; un empate no es un cambio).

Test: si el oro tiene documentos de test (partición test de data/muestra.csv o los 108 de data/muestra_sensibles.csv),
no corre sin --confirmo-test. Test se evalúa una sola vez, al final (PLAN).

Uso:  python -m vigilancia.evaluate --pred predicciones/e1.jsonl predicciones/e4_v2.jsonl --oro mayoria --bloque piloto
"""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import binomtest
from sklearn.metrics import average_precision_score, cohen_kappa_score, f1_score, precision_recall_curve

from vigilancia import prediccion
from vigilancia.perfiles import AREAS, PERFILES, RAIZ

UMBRAL_REL = 4
N_BOOT = 1000


# ---------- Datos ----------

def anotadores_humanos():
    """Anotadores humanos de config/muestreo.yaml. Las etiquetas de Claude (claude*.csv) nunca entran al oro.

    Returns:
        list[str]: nombres de los anotadores, sin los que empiezan por "claude".
    """
    with open(RAIZ / "config" / "muestreo.yaml", encoding="utf-8") as f:
        return [a for a in yaml.safe_load(f)["anotadores"] if not a.startswith("claude")]


def oro_mayoria(dir_anot, bloque):
    """Etiquetas de juguete: mediana de las notas de los anotadores humanos disponibles.

    Áreas por mayoría; tipo por moda. Solo lee <anotador>.csv de los anotadores de config/muestreo.yaml (ni
    asignacion*.csv ni claude*.csv).

    Args:
        dir_anot: carpeta de las anotaciones.
        bloque: bloque o bloques separados por coma (p. ej., "test,test_sensibles"); None para todos.

    Returns:
        pd.DataFrame: una fila por documento con doc_id, rel_A, rel_B, areas, tipo y n_anotadores.

    Raises:
        SystemExit: si no hay etiquetas de anotadores humanos en la carpeta.
    """
    rutas = [Path(dir_anot) / f"{a}.csv" for a in anotadores_humanos()]
    filas = [pd.read_csv(r, dtype={"areas": str, "notas": str}) for r in rutas if r.exists()]
    if not filas:
        raise SystemExit(f"No hay etiquetas de anotadores humanos en {dir_anot}")
    et = pd.concat(filas, ignore_index=True)
    if bloque:
        et = et[et["bloque"].isin(bloque.split(","))]
    et = et.drop_duplicates(["doc_id", "anotador"], keep="last")
    et["areas"] = et["areas"].fillna("")
    out = []
    for doc, g in et.groupby("doc_id"):
        n = len(g)
        areas = [t for t in AREAS if sum(t in a.split("|") for a in g["areas"]) * 2 > n]
        out.append({"doc_id": doc, "rel_A": g["rel_A"].median(), "rel_B": g["rel_B"].median(),
                    "areas": "|".join(areas), "tipo": g["tipo"].mode().iloc[0], "n_anotadores": n})
    return pd.DataFrame(out)


def cargar_oro(arg, dir_anot, bloque):
    """Oro en formato largo: una fila por documento y perfil, con la nota y la etiqueta binaria y.

    Las áreas quedan separadas por "|" (las de Claude vienen con ";").

    Args:
        arg: ruta del CSV de oro (doc_id, rel_A, rel_B, areas, tipo) o "mayoria".
        dir_anot: carpeta de las anotaciones (solo con "mayoria").
        bloque: bloques que se usan (solo filtra con "mayoria").

    Returns:
        pd.DataFrame: columnas doc_id, areas, tipo, perfil, nota e y (1 si la nota es >= 4).

    Raises:
        SystemExit: con "mayoria", si no hay etiquetas de anotadores humanos.
    """
    if bloque and arg != "mayoria":
        print(f"AVISO: --bloque solo filtra con --oro mayoria; con {Path(arg).name} se usan todos sus documentos")
    oro = oro_mayoria(dir_anot, bloque) if arg == "mayoria" else pd.read_csv(arg, dtype={"areas": str})
    # Las áreas de las etiquetas de Claude vienen separadas por ";" (T4;T2); las humanas, por "|"
    oro["areas"] = oro["areas"].fillna("").str.replace(r"\s*[;,]\s*", "|", regex=True)
    largo = oro.melt(id_vars=["doc_id", "areas", "tipo"], value_vars=["rel_A", "rel_B"], var_name="perfil",
                     value_name="nota")
    largo["perfil"] = largo["perfil"].str[-1]
    largo["y"] = (largo["nota"] >= UMBRAL_REL).astype(int)
    return largo


def cargar_pred(ruta):
    """Predicciones de un enfoque, con la columna s para ordenar.

    Args:
        ruta: JSONL en el formato común.

    Returns:
        pd.DataFrame: una fila por documento y perfil; s es p_relevante si existe y, si no, score.
    """
    p = pd.DataFrame(prediccion.leer(ruta))   # una última línea cortada (corrida a medias) se ignora con un aviso
    # Para ordenar se usa p_relevante si existe; si no, el score del enfoque
    p["s"] = p["p_relevante"].where(p["p_relevante"].notna(), p["score"]).astype(float)
    return p


def ids_test():
    """doc_id de test: la partición test de data/muestra.csv y los 108 sensibles dirigidos.

    Los 108 están en data/muestra_sensibles.csv, que no se versiona. Solo lee las listas de documentos, nunca
    etiquetas.

    Returns:
        set: los doc_id de test.
    """
    m = pd.read_csv(RAIZ / "data" / "muestra.csv", usecols=["doc_id", "particion"])
    ids = set(m.loc[m["particion"] == "test", "doc_id"])
    sens = RAIZ / "data" / "muestra_sensibles.csv"
    return ids | (set(pd.read_csv(sens, usecols=["doc_id"])["doc_id"]) if sens.exists() else set())


def exigir_confirmacion_test(doc_ids, confirmo):
    """Detiene la corrida si hay documentos de test y no se pidió de forma explícita (--confirmo-test).

    Args:
        doc_ids: documentos que se van a evaluar.
        confirmo: True si se pasó --confirmo-test.

    Raises:
        SystemExit: si hay documentos de test y confirmo es False.
    """
    n = len(set(doc_ids) & ids_test())
    if n and not confirmo:
        raise SystemExit(f"{n} documentos son de test, que se evalúa una sola vez, al final (PLAN). "
                         f"Agregue --confirmo-test para hacerlo.")


# ---------- Métricas ----------

def umbral_f1(y, s):
    """Umbral del puntaje con el F1 máximo en estos mismos datos (optimista: solo para explorar dev).

    Args:
        y: etiqueta binaria de oro.
        s: puntaje del enfoque.

    Returns:
        float: el umbral; 0,5 si la curva no tiene umbrales.
    """
    pr, rc, th = precision_recall_curve(y, s)
    f1 = 2 * pr * rc / np.clip(pr + rc, 1e-12, None)
    return float(th[np.nanargmax(f1[:-1])]) if len(th) else 0.5


def con_umbral(y, yhat, w):
    """Métricas con umbral, ponderadas: precisión, exhaustividad, especificidad y F1.

    Args:
        y: etiqueta binaria de oro.
        yhat: decisión binaria del enfoque.
        w: peso de cada documento.

    Returns:
        dict: precision, exhaustividad y especificidad (NaN si no están definidas) y F1 (0 si no lo está).
    """
    tp = (w * (y == 1) * (yhat == 1)).sum(); fp = (w * (y == 0) * (yhat == 1)).sum()
    fn = (w * (y == 1) * (yhat == 0)).sum(); tn = (w * (y == 0) * (yhat == 0)).sum()
    p = tp / (tp + fp) if tp + fp else np.nan
    r = tp / (tp + fn) if tp + fn else np.nan
    return {"precision": p, "exhaustividad": r, "especificidad": tn / (tn + fp) if tn + fp else np.nan,
            "F1": 2 * p * r / (p + r) if p and r and p + r else 0.0}


def sin_umbral(y, s, w):
    """Métricas sin umbral, ponderadas: AUC-PR, precisión con exhaustividad >= 95 % y WSS@95.

    Args:
        y: etiqueta binaria de oro.
        s: puntaje del enfoque.
        w: peso de cada documento.

    Returns:
        dict: AUC-PR, P@R95 y WSS@95; NaN si el oro tiene una sola clase.
    """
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
    """Error de calibración esperado (ECE), ponderado, con bins de igual ancho.

    Args:
        y: etiqueta binaria de oro.
        p: probabilidad de relevante.
        w: peso de cada documento.
        bins: número de bins.

    Returns:
        float: el ECE.
    """
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return sum(w[idx == b].sum() / w.sum() * abs(np.average(y[idx == b], weights=w[idx == b]) -
                                                  np.average(p[idx == b], weights=w[idx == b]))
               for b in range(bins) if (idx == b).any())


def bootstrap(y, s, yhat, w, rng):
    """IC 95 % del F1 y del AUC-PR por bootstrap (N_BOOT remuestreos por documento).

    Se saltan los remuestreos con una sola clase.

    Args:
        y: etiqueta binaria de oro.
        s: puntaje del enfoque.
        yhat: decisión binaria del enfoque.
        w: peso de cada documento.
        rng: generador aleatorio (np.random.Generator).

    Returns:
        tuple: ((F1 bajo, F1 alto), (AUC-PR bajo, AUC-PR alto)); NaN si no quedó ningún remuestreo.
    """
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
    """F1 micro de las áreas T1–T6: suma aciertos y errores de todos los documentos.

    Args:
        oro_areas: áreas del oro, como texto separado por "|".
        pred_areas: áreas predichas, como listas (o vacías).

    Returns:
        float: el F1; NaN si no hay áreas ni en el oro ni en la predicción.
    """
    tp = fp = fn = 0
    for o, p in zip(oro_areas, pred_areas):
        o, p = set(filter(None, o.split("|"))), set(p or [])
        tp += len(o & p); fp += len(p - o); fn += len(o - p)
    return 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else np.nan


def kappa_binaria(y, yhat, w):
    """κ de Cohen entre la decisión del enfoque y el oro.

    NaN si no está definido: los dos usan una sola categoría, la misma (como en vigilancia.acuerdo).

    Args:
        y: etiqueta binaria de oro.
        yhat: decisión binaria del enfoque.
        w: peso de cada documento.

    Returns:
        float: el κ, o NaN.
    """
    if len(set(y) | set(yhat)) < 2:
        return np.nan
    return float(cohen_kappa_score(y, yhat, sample_weight=w))


def f1_macro_areas(oro_areas, pred_areas, w=None):
    """F1 de cada área T1–T6 por separado, promediado.

    Un área sin etiquetas ni predicciones en estos documentos no cuenta (su F1 no está definido); una con etiquetas y
    sin predicciones cuenta 0.

    Args:
        oro_areas: áreas del oro, como texto separado por "|".
        pred_areas: áreas predichas, como listas.
        w: peso de cada documento (None: todos pesan 1).

    Returns:
        float: el F1 macro; NaN si ningún área cuenta.
    """
    f1s = []
    for t in AREAS:
        y = np.array([t in o.split("|") for o in oro_areas])
        yhat = np.array([t in (p or []) for p in pred_areas])
        if y.any() or yhat.any():
            f1s.append(f1_score(y, yhat, sample_weight=w, zero_division=0))
    return float(np.mean(f1s)) if f1s else np.nan


def f1_macro_tipo(oro_tipo, pred_tipo, w=None):
    """F1 de cada tipo de hallazgo que aparece en el oro o en la predicción, promediado.

    Incluye `ninguno`, que es una clase de la anotación y el agente la usa con notas 1 y 2. Una predicción sin tipo
    cuenta como error, no como clase.

    Args:
        oro_tipo: tipo del oro de cada documento.
        pred_tipo: tipo predicho (vacío si el enfoque no lo da).
        w: peso de cada documento (None: todos pesan 1).

    Returns:
        float: el F1 macro; NaN si no hay ninguna clase.
    """
    oro, pred = pd.Series(list(oro_tipo)).fillna(""), pd.Series(list(pred_tipo)).fillna("")
    clases = sorted((set(oro) | set(pred)) - {""})
    if not clases:
        return np.nan
    return float(f1_score(oro, pred, labels=clases, average="macro", sample_weight=w, zero_division=0))


def mcnemar(a_ok, b_ok):
    """Prueba de McNemar exacta (binomial sobre los pares discordantes).

    Args:
        a_ok: aciertos del primer enfoque (arreglo booleano).
        b_ok: aciertos del segundo, en los mismos documentos.

    Returns:
        tuple: (b = solo el primero acierta, c = solo el segundo, valor p); p = 1 si no hay discordantes.
    """
    b, c = int((a_ok & ~b_ok).sum()), int((~a_ok & b_ok).sum())
    return b, c, (binomtest(b, b + c).pvalue if b + c else 1.0)


def wilson(k, n, z=1.96):
    """IC 95 % de Wilson para una proporción k / n.

    Args:
        k: casos favorables.
        n: total.
        z: cuantil de la normal (1,96 para el 95 %).

    Returns:
        tuple: (límite inferior, límite superior); (NaN, NaN) si n = 0.
    """
    if not n:
        return np.nan, np.nan
    p, den = k / n, 1 + z ** 2 / n
    c, h = (p + z ** 2 / (2 * n)) / den, z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / den
    return c - h, c + h


def pi2(a, b):
    """PI2: cuántos documentos sensibles cambian en la dirección correcta entre A y B.

    Sensibles = relevantes para un perfil y no para el otro. Por decisión: acierta en los dos perfiles. Por orden: el
    puntaje es mayor en el perfil para el que es relevante (un empate no cuenta).

    Args:
        a: DataFrame (doc_id, y, s, yhat) del perfil A.
        b: lo mismo para el perfil B.

    Returns:
        tuple: (sensibles, cambios correctos por decisión, cambios correctos por orden).
    """
    m = a.merge(b, on="doc_id", suffixes=("_A", "_B"))
    m = m[m["y_A"] != m["y_B"]]
    decision = ((m["yhat_A"] == m["y_A"]) & (m["yhat_B"] == m["y_B"])).sum()
    orden = (np.sign(m["s_A"] - m["s_B"]) == np.sign(m["y_A"] - m["y_B"])).sum()
    return len(m), int(decision), int(orden)


# ---------- Umbrales fijados en dev ----------

def cargar_umbrales(rutas):
    """{enfoque: {perfil: t}} o {enfoque: {perfil: {t_f1, iso_x, iso_y, …}}} a partir de los JSON de --umbrales.

    Un JSON de vigilancia.calibracion (con claves A y B) toma el nombre del enfoque de su archivo.

    Args:
        rutas: JSON de umbrales, o None.

    Returns:
        dict: los umbrales por enfoque; vacío si no hay rutas.
    """
    u = {}
    for r in rutas or []:
        with open(r, encoding="utf-8") as f:
            j = json.load(f)
        if j and set(j) <= set(PERFILES):   # umbrales/<enfoque>.json de vigilancia.calibracion
            u[Path(r).stem] = j
        else:
            u.update(j)
    return u


def umbral_dev(umbrales, nombre, k, s):
    """Umbral fijado en dev para un enfoque y perfil, con el puntaje al que se aplica.

    El t_f1 de calibracion.py está en la escala calibrada: se aplica a la curva isotónica del puntaje, salvo que el
    enfoque ya sea la salida calibrada (<enfoque>.cal).

    Args:
        umbrales: lo que da cargar_umbrales().
        nombre: nombre del enfoque (el del JSONL, sin .jsonl).
        k: perfil.
        s: puntajes del enfoque en ese perfil.

    Returns:
        tuple | None: (t, puntaje al que se aplica t), o None si no hay umbral de dev.
    """
    c = umbrales.get(nombre.removesuffix(".cal"), {}).get(k)
    if c is None:
        return None
    if isinstance(c, dict):
        return c["t_f1"], (s if nombre.endswith(".cal") else np.interp(s, c["iso_x"], c["iso_y"]))
    return float(c), s


# ---------- Cálculo ----------

def evaluar(rutas, oro, pesos, umbrales, ponderar, rng):
    """Métricas por enfoque y perfil.

    Sin umbral de dev se usa el de máximo F1 en estos datos (con un aviso si se pasaron umbrales).

    Args:
        rutas: JSONL de los enfoques.
        oro: oro en formato largo, como lo da cargar_oro().
        pesos: DataFrame con doc_id y peso (de data/muestra.csv).
        umbrales: lo que da cargar_umbrales().
        ponderar: True para pesar cada documento según su probabilidad de inclusión.
        rng: generador aleatorio del bootstrap.

    Returns:
        tuple: (filas de la tabla, aciertos por (enfoque, perfil) para McNemar, DataFrame (doc_id, y, s, yhat) por
            (enfoque, perfil) para PI2 y las figuras de vigilancia.resultados).
    """
    filas, aciertos, por_perfil = [], {}, {}
    for ruta in rutas:
        nombre = Path(ruta).name.replace(".jsonl", "")
        pred = cargar_pred(ruta)
        for k in PERFILES:
            d = oro[oro["perfil"] == k].merge(pred[pred["perfil"] == k], on=["doc_id", "perfil"],
                                              suffixes=("", "_pred")).merge(pesos, on="doc_id", how="left")
            if d.empty:
                continue
            y, s = d["y"].to_numpy(), d["s"].to_numpy()
            w = d["peso"].fillna(1).to_numpy() if ponderar else np.ones(len(d))
            dev = umbral_dev(umbrales, nombre, k, s)
            if dev is None and umbrales:
                print(f"AVISO: {nombre} {k} no tiene umbral de dev; se usa el de máximo F1 en estos datos (optimista)")
            t, s_t = dev if dev is not None else (umbral_f1(y, s), s)
            yhat = (s_t >= t).astype(int)
            m = {**con_umbral(y, yhat, w), **sin_umbral(y, s, w)}
            (f1_lo, f1_hi), (ap_lo, ap_hi) = bootstrap(y, s, yhat, w, rng)
            tiene_p = d["p_relevante"].notna().all()
            pag = pd.to_numeric(d["paginas_visitadas"], errors="coerce") if "paginas_visitadas" in d else pd.Series(dtype=float)
            hay_areas, hay_tipo = d["areas_pred"].map(bool).any(), d["tipo_pred"].notna().any()
            filas.append({"enfoque": nombre, "perfil": k, "n": len(d), "pos": int(y.sum()), "umbral": t,
                          "umbral_dev": dev is not None, **m, "F1_ic": (f1_lo, f1_hi), "AUC_ic": (ap_lo, ap_hi),
                          "ECE": ece(y, d["p_relevante"].to_numpy(float), w) if tiene_p else np.nan,
                          "F1 áreas": f1_areas(d["areas"], d["areas_pred"]) if hay_areas else np.nan,
                          "tipo": (d["tipo"] == d["tipo_pred"]).mean() if hay_tipo else np.nan,
                          "paginas": pag.mean() if pag.notna().any() else np.nan,
                          "kappa": kappa_binaria(y, yhat, w),
                          "F1 macro áreas": f1_macro_areas(d["areas"], d["areas_pred"], w) if hay_areas else np.nan,
                          "F1 macro tipo": f1_macro_tipo(d["tipo"], d["tipo_pred"], w) if hay_tipo else np.nan})
            aciertos[(nombre, k)] = pd.Series(yhat == y, index=d["doc_id"])
            por_perfil[(nombre, k)] = pd.DataFrame({"doc_id": d["doc_id"], "y": y, "s": s, "yhat": yhat})
    return filas, aciertos, por_perfil


# ---------- Reporte ----------

def fmt(x, pct=False):
    """Número para las tablas, con dos decimales o como porcentaje.

    Args:
        x: el número; None o NaN dan "—".
        pct: True para mostrarlo como porcentaje.

    Returns:
        str: el texto.
    """
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else (f"{x:.0%}" if pct else f"{x:.2f}")


def tabla_nivel1(filas, umbrales):
    """Tabla de nivel 1 en markdown, una fila por enfoque y perfil.

    Con umbrales de dev, un * marca los enfoques que usan el máximo F1 en estos datos.

    Args:
        filas: filas de evaluar().
        umbrales: lo que da cargar_umbrales().

    Returns:
        list[str]: líneas de la tabla, con el encabezado.
    """
    L = ["| Enfoque | Perfil | n | Relev. | Umbral | P | R | Esp. | F1 [IC 95 %] | AUC-PR [IC 95 %] | P@R95 | WSS@95 | ECE | F1 áreas | Tipo | Pág./doc | κ | F1 macro áreas | F1 macro tipo |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for f in filas:
        marca = "*" if umbrales and not f["umbral_dev"] else ""
        L.append(f"| {f['enfoque']} | {f['perfil']} | {f['n']} | {f['pos']} | {fmt(f['umbral'])}{marca} | {fmt(f['precision'])} | "
                 f"{fmt(f['exhaustividad'])} | {fmt(f['especificidad'])} | {fmt(f['F1'])} [{fmt(f['F1_ic'][0])}, {fmt(f['F1_ic'][1])}] | "
                 f"{fmt(f['AUC-PR'])} [{fmt(f['AUC_ic'][0])}, {fmt(f['AUC_ic'][1])}] | {fmt(f['P@R95'])} | {fmt(f['WSS@95'])} | "
                 f"{fmt(f['ECE'])} | {fmt(f['F1 áreas'])} | {fmt(f['tipo'], True)} | {fmt(f['paginas'])} | "
                 f"{fmt(f['kappa'])} | {fmt(f['F1 macro áreas'])} | {fmt(f['F1 macro tipo'])} |")
    return L


def tabla_pi2(por_perfil):
    """Tabla de PI2 de los enfoques que tienen los dos perfiles; [] si ninguno los tiene.

    Args:
        por_perfil: DataFrames (doc_id, y, s, yhat) por (enfoque, perfil), de evaluar().

    Returns:
        list[str]: líneas de la tabla en markdown.
    """
    enfoques = [e for e in dict.fromkeys(e for e, _ in por_perfil) if all((e, k) in por_perfil for k in PERFILES)]
    if not enfoques:
        return []
    L = ["PI2: documentos sensibles (relevantes para un perfil y no para el otro) en los que el enfoque cambia "
         "en la dirección correcta entre A y B.", "",
         "| Enfoque | Sensibles | Por decisión [IC 95 %] | Por orden (puntaje A frente a B) |", "| --- | --- | --- | --- |"]
    for e in enfoques:
        n, dec, orden = pi2(por_perfil[(e, "A")], por_perfil[(e, "B")])
        lo, hi = wilson(dec, n)
        L.append(f"| {e} | {n} | {fmt(dec / n if n else np.nan, True)} [{fmt(lo, True)}, {fmt(hi, True)}] | "
                 f"{fmt(orden / n if n else np.nan, True)} |")
    return L


def tabla_mcnemar(aciertos):
    """Tabla de McNemar por pares de enfoques; [] si hay un solo enfoque.

    Args:
        aciertos: aciertos por (enfoque, perfil), de evaluar().

    Returns:
        list[str]: líneas de la tabla en markdown.
    """
    nombres = sorted({e for e, _ in aciertos})
    if len(nombres) < 2:
        return []
    L = ["McNemar pareado (b = solo el primero acierta, c = solo el segundo):", "",
         "| Perfil | Enfoques | b | c | p |", "| --- | --- | --- | --- | --- |"]
    for k in PERFILES:
        for a, b in itertools.combinations(nombres, 2):
            if (a, k) in aciertos and (b, k) in aciertos:
                x, z = aciertos[(a, k)].align(aciertos[(b, k)], join="inner")
                bb, cc, pv = mcnemar(x.to_numpy(), z.to_numpy())
                L.append(f"| {k} | {a} vs {b} | {bb} | {cc} | {pv:.3f} |")
    return L


def main():
    """Evalúa los enfoques de --pred contra el oro y escribe el reporte en --out.

    Raises:
        SystemExit: si el oro tiene documentos de test y falta --confirmo-test, o si con --oro mayoria no hay
            etiquetas humanas.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", nargs="+", required=True)
    ap.add_argument("--oro", default="mayoria")
    ap.add_argument("--bloque", help="filtra el oro por bloque, uno o varios separados por coma (solo con --oro mayoria)")
    ap.add_argument("--ids", help="archivo con los doc_id a evaluar (uno por línea); por defecto, todos los del oro")
    ap.add_argument("--dir", default=str(RAIZ / "anotaciones"))
    ap.add_argument("--umbrales", nargs="+", help="JSON de umbrales fijados en dev (p. ej. umbrales/e4_v3.json)")
    ap.add_argument("--ponderar", action="store_true")
    ap.add_argument("--confirmo-test", action="store_true", help="necesario si el oro tiene documentos de test")
    ap.add_argument("--out", default=str(RAIZ / "reportes" / "evaluacion.md"))
    args = ap.parse_args()

    oro = cargar_oro(args.oro, args.dir, args.bloque)
    if args.ids:
        with open(args.ids, encoding="utf-8") as f:
            oro = oro[oro["doc_id"].isin({l.strip() for l in f if l.strip()})]
    exigir_confirmacion_test(oro["doc_id"], args.confirmo_test)
    pesos = pd.read_csv(RAIZ / "data" / "muestra.csv")[["doc_id", "peso", "fuente"]]
    fuera = set(oro["doc_id"]) - set(pesos["doc_id"])
    if fuera and args.ponderar:  # p. ej. el dev auxiliar (dev_llm): no tienen peso de inclusión
        print(f"AVISO: {len(fuera)} documentos del oro no están en data/muestra.csv: pesan 1 al ponderar")
    umbrales = cargar_umbrales(args.umbrales)
    rng = np.random.default_rng(20261020)
    L = [f"# Evaluación de nivel 1", "", f"Oro: {args.oro}" + (f" (bloque {args.bloque})" if args.bloque else "") +
         (f", documentos de {Path(args.ids).name}" if args.ids else "") +
         f". Ponderado: {'sí' if args.ponderar else 'no'}. Umbral: {'fijado en dev (* = sin umbral de dev: máximo F1 en estos datos)' if umbrales else 'máximo F1 en estos datos (optimista)'}.", ""]
    filas, aciertos, por_perfil = evaluar(args.pred, oro, pesos, umbrales, args.ponderar, rng)
    L += tabla_nivel1(filas, umbrales)
    for tabla in (tabla_pi2(por_perfil), tabla_mcnemar(aciertos)):
        if tabla:
            L += ["", *tabla]
    texto = "\n".join(L) + "\n"
    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
