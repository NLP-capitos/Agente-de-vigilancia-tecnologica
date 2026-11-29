"""Comando único de resultados (PLAN: "un comando que regenera todas las tablas y figuras").

Solo lee JSONL ya hechos y oros: no llama al LLM ni usa la GPU, y escribe solo en --out.

Regenera, por conjunto de documentos:
  tablas.md   nivel 1 (PI1, con McNemar), PI2, segundo punto de operación (exhaustividad >= 95 %) y ablaciones
  figura1     curvas precisión–exhaustividad de todos los enfoques, por perfil
  figura2     diagrama de confiabilidad del agente antes y después de calibrar
  figura3     PI2: cambios en la dirección correcta por enfoque, con su intervalo
  figura4     ablaciones: F1 y páginas por documento de cada variante
  figura5     nivel 2: exhaustividad acumulada contra páginas visitadas y alertas por semana (si ya hay simulación)

Por defecto solo dev (los 180, con el oro del consenso: oro_dev_consenso). Test exige dos argumentos explícitos:
--incluir-test y --oro-test.
  dev   Umbral de máximo F1 en los mismos datos (optimista: solo para explorar). "Después de calibrar" en la figura 2 sale
        de validación cruzada, para no medir la curva en los datos con que se ajustó.
  test  Umbrales de dev, sin reajustar: los de umbrales/<enfoque>.json (lo congelado) o, si no existen, calculados aquí
        mismo con la isotónica en dev. Solo se usan los documentos de test del oro.

Un enfoque sin archivo se salta con un aviso, y si cubre menos documentos que el oro también avisa (p. ej., una corrida
a medias; SetFit solo tiene los 140 de su validación cruzada).

SetFit y XLM-R (21 nov): en dev, la validación cruzada con el oro del consenso (setfit_consenso, xlmr_consenso) o, si
aún no está, la anterior (setfit_humano_claude_lotes, xlmr). En test, el modelo final entrenado con todo dev
(setfit_consenso_test, xlmr_consenso_test), con el umbral calibrado en su validación cruzada de dev; en las tablas y
figuras lleva el nombre del de dev. La evaluación única de test completa la hace scripts/evaluar_test.py.

Uso:    python -m vigilancia.resultados
        python -m vigilancia.resultados --incluir-test --oro-test anotaciones/oro.csv --ponderar
Salida: reportes/resultados/<dev|test>/ (no se versiona)
"""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")   # sin ventanas: solo archivos
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter, MaxNLocator
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.model_selection import StratifiedKFold

from vigilancia import calibracion
from vigilancia import evaluate as ev
from vigilancia import prediccion
from vigilancia.perfiles import PERFILES, RAIZ
from vigilancia.robustez import calibrar

# Enfoques, con el nombre del archivo en predicciones/ y el de las figuras. El color sigue al enfoque por su posición
# aquí, así que no cambia si falta alguno. Si cambia el agente elegido, se cambia aquí.
AGENTE = "e4_v3_qwen3"
NIVEL1 = {"e1": "E1 léxico", "e2_sin_sensibles": "E2 TF-IDF", "e3": "E3 semántico", "reranker": "Reranker",
          "setfit_consenso": "SetFit", "xlmr_consenso": "XLM-R", AGENTE: "Agente"}
# SetFit y XLM-R: si no está el JSONL de dev del oro del consenso, el anterior (resolver); en test, el del modelo final
ANTERIOR = {"setfit_consenso": "setfit_humano_claude_lotes", "xlmr_consenso": "xlmr"}
TEST_APARTE = {"setfit_consenso": "setfit_consenso_test", "xlmr_consenso": "xlmr_consenso_test"}
ABLACIONES = {AGENTE: "Sin ReAct (agente elegido)", "e4_v3_qwen3_sin_perfil": "Sin perfil",
              "e4_v3_qwen3_titulo_resumen": "Solo título y resumen", "e4react_v3_qwen3": "Con ReAct",
              "e4react_v3_qwen3_sin_attack": "Con ReAct, sin ATT&CK"}
CONTROL_PI2 = "e4_v3_qwen3_sin_perfil"     # la ablación "sin perfil" es el control de PI2 (PLAN)

# Paleta validada para 7 series en línea (dataviz, references/palette.md); perfil A y B usan los dos primeros colores.
COLORES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SUPERFICIE, TEXTO, TEXTO2, TENUE, REJILLA = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
COLOR_PERFIL = {"A": COLORES[0], "B": COLORES[1]}
NOMBRE_PERFIL = {"A": "Perfil A (redes)", "B": "Perfil B (plantas)"}
SEMILLA = 20261020


def coma(x, dec=2):
    """Número con coma decimal, para las figuras.

    Args:
        x: el número.
        dec: decimales.

    Returns:
        str: el número, p. ej., "0,73".
    """
    return f"{x:.{dec}f}".replace(".", ",")


def estilo():
    """Fija el estilo de matplotlib de todas las figuras: colores, rejilla, fuentes y resolución."""
    plt.rcParams.update({"figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
                         "text.color": TEXTO, "axes.labelcolor": TEXTO2, "xtick.color": TEXTO2, "ytick.color": TEXTO2,
                         "axes.edgecolor": REJILLA, "axes.linewidth": 0.8, "axes.grid": True, "grid.color": REJILLA,
                         "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.titlesize": 11, "axes.titlelocation": "left",
                         "font.size": 9, "legend.frameon": False, "legend.fontsize": 8, "savefig.dpi": 200,
                         "savefig.bbox": "tight", "xtick.major.size": 0, "ytick.major.size": 0})


def guardar(fig, ruta):
    """Guarda la figura, la cierra y avisa en pantalla.

    Args:
        fig: la figura de matplotlib.
        ruta: archivo PNG de salida.
    """
    fig.savefig(ruta)
    plt.close(fig)
    print(f"-> {ruta}")


# ---------- Datos ----------

def resolver(enfoques, dir_pred):
    """Los enfoques con SetFit y XLM-R en el JSONL de dev que hay: el del oro del consenso o, si no está, el anterior.

    Args:
        enfoques: {archivo: nombre en las figuras}, como NIVEL1.
        dir_pred: carpeta de las predicciones.

    Returns:
        dict: el mismo diccionario, con el archivo de ANTERIOR donde falta el del consenso.
    """
    return {(ANTERIOR[e] if e in ANTERIOR and not (dir_pred / f"{e}.jsonl").exists() else e): nombre
            for e, nombre in enfoques.items()}


def con_test_aparte(rutas, carpeta):
    """Para test: en lugar del JSONL de dev de SetFit y XLM-R (validación cruzada), el del modelo final (TEST_APARTE).

    Se copia con el nombre del de dev para que lleve su umbral de dev, su color y su nombre. Sin él, el enfoque no
    entra en test (su archivo de dev no tiene test).

    Args:
        rutas: JSONL de los enfoques de nivel 1.
        carpeta: carpeta temporal donde quedan las copias.

    Returns:
        list[Path]: las rutas que se evalúan en test.
    """
    salida = []
    for r in rutas:
        nombre = r.name.replace(".jsonl", "")
        if nombre not in TEST_APARTE:
            salida.append(r)
            continue
        final = r.parent / f"{TEST_APARTE[nombre]}.jsonl"
        if final.exists() and final.stat().st_size:
            shutil.copyfile(final, Path(carpeta) / r.name)
            salida.append(Path(carpeta) / r.name)
        else:
            print(f"AVISO: no está {final.name} (o está vacío): {nombre} no entra en test")
    return salida


def presentes(enfoques, dir_pred):
    """Las rutas de los enfoques que tienen archivo; los demás se saltan con un aviso.

    Args:
        enfoques: nombres de archivo de los enfoques, sin .jsonl.
        dir_pred: carpeta de las predicciones.

    Returns:
        list[Path]: los JSONL que existen y no están vacíos.
    """
    rutas = []
    for e in enfoques:
        r = dir_pred / f"{e}.jsonl"
        if r.exists() and r.stat().st_size:
            rutas.append(r)
        else:
            print(f"AVISO: no está {r.name} (o está vacío): este enfoque no entra")
    return rutas


def avisar_cobertura(filas, oro):
    """Avisa de los enfoques que cubren menos documentos que el oro (p. ej., una corrida a medias).

    Args:
        filas: filas de evaluate.evaluar().
        oro: oro en formato largo.
    """
    n_oro = oro["doc_id"].nunique()
    for f in filas:
        if f["n"] < n_oro:
            print(f"AVISO: {f['enfoque']} {f['perfil']} cubre {f['n']} de {n_oro} documentos")


def umbrales_de_dev(rutas, oro_dev, dir_umbrales):
    """Umbrales de dev de cada enfoque: lo congelado en umbrales/<enfoque>.json o, si no existe, calculado aquí.

    El cálculo es con la isotónica en dev y no escribe nada. Un perfil que no se puede calibrar se omite, con un
    aviso.

    Args:
        rutas: JSONL de los enfoques.
        oro_dev: oro de dev en formato largo.
        dir_umbrales: carpeta de los umbrales congelados.

    Returns:
        dict: {enfoque: {perfil: {iso_x, iso_y, t_f1, t_r95}}}.
    """
    salida = {}
    for r in rutas:
        nombre = r.name.replace(".jsonl", "")
        guardado = dir_umbrales / f"{nombre}.json"
        if guardado.exists():
            salida[nombre] = json.loads(guardado.read_text(encoding="utf-8"))
            continue
        pred = ev.cargar_pred(r)
        for k in PERFILES:
            d = oro_dev[oro_dev["perfil"] == k].merge(pred[pred["perfil"] == k], on=["doc_id", "perfil"])
            if d.empty or d["y"].nunique() < 2:
                print(f"AVISO: {nombre} {k} no se puede calibrar en dev: se usa el máximo F1 de estos datos")
                continue
            y, s = d["y"].to_numpy(), d["s"].to_numpy(float)
            iso, t_f1 = calibrar(y, s)
            salida.setdefault(nombre, {})[k] = {"iso_x": iso.X_thresholds_.tolist(), "iso_y": iso.y_thresholds_.tolist(),
                                                "t_f1": t_f1, "t_r95": calibracion.umbral_recall(y, iso.predict(s))}
    return salida


def segundo_punto(umbrales):
    """Los mismos umbrales con el punto de operación de exhaustividad >= 95 % donde evaluate lee t_f1.

    Args:
        umbrales: lo que da umbrales_de_dev().

    Returns:
        dict: los umbrales con t_f1 = t_r95; los que no traen t_r95 quedan fuera.
    """
    salida = {}
    for e, por_k in umbrales.items():
        for k, c in por_k.items():
            if isinstance(c, dict) and "t_r95" in c:
                salida.setdefault(e, {})[k] = {**c, "t_f1": c["t_r95"]}
    return salida


def calibrada_fuera(y, s, folds=5):
    """Probabilidad calibrada de cada documento con una curva ajustada sin él (validación cruzada).

    Args:
        y: etiqueta binaria de oro.
        s: puntaje del agente.
        folds: número de folds; baja si hay menos positivos o negativos.

    Returns:
        np.ndarray | None: la probabilidad de cada documento, o None si no hay positivos suficientes.
    """
    k = min(folds, int(y.sum()), int((1 - y).sum()))
    if k < 2:
        return None
    p = np.zeros(len(y))
    for a, b in StratifiedKFold(k, shuffle=True, random_state=SEMILLA).split(s, y):
        p[b] = calibrar(y[a], s[a])[0].predict(s[b])
    return p


# ---------- Figuras ----------

def figura_pr(por_perfil, ruta, datos):
    """Figura 1: curvas precisión–exhaustividad de los enfoques de nivel 1, un panel por perfil.

    Args:
        por_perfil: DataFrames (doc_id, y, s, yhat) por (enfoque, perfil), de evaluate.evaluar().
        ruta: archivo PNG de salida.
        datos: nombre del conjunto para el título (p. ej., "dev (180 documentos)").
    """
    fig, ejes = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True)
    for ax, k in zip(ejes, PERFILES):
        prev = None
        for i, (e, nombre) in enumerate(NIVEL1.items()):
            d = por_perfil.get((e, k))
            if d is None or not d["y"].sum():
                continue
            prev = d["y"].mean()
            pr, rc, _ = precision_recall_curve(d["y"], d["s"])
            ax.step(rc, pr, where="post", color=COLORES[i], lw=1.6,
                    label=f"{nombre} ({coma(average_precision_score(d['y'], d['s']))})")
        if prev is not None:
            ax.axhline(prev, color=TENUE, lw=0.8, label=f"Azar ({coma(prev)})")
        ax.set(title=NOMBRE_PERFIL[k], xlabel="Exhaustividad", xlim=(0, 1.01), ylim=(0, 1.02))
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, title="Enfoque (AUC-PR)", title_fontsize=8)
    ejes[0].set_ylabel("Precisión")
    fmt = FuncFormatter(lambda v, _: coma(v, 1))
    for ax in ejes:
        ax.xaxis.set_major_formatter(fmt)
        ax.yaxis.set_major_formatter(fmt)
    fig.suptitle(f"Curvas precisión–exhaustividad en {datos}", x=0.07, y=1.0, ha="left", fontsize=12)
    guardar(fig, ruta)


def puntos_confiabilidad(y, p, bins=10):
    """Puntos del diagrama de confiabilidad, uno por grupo de probabilidad.

    Args:
        y: etiqueta binaria de oro.
        p: probabilidad del agente.
        bins: número de grupos, de igual ancho.

    Returns:
        list[tuple]: (probabilidad media, proporción real de relevantes) de cada grupo con documentos.
    """
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return [(p[idx == b].mean(), y[idx == b].mean()) for b in range(bins) if (idx == b).any()]


def figura_confiabilidad(curvas, ruta, datos):
    """Figura 2: diagrama de confiabilidad del agente antes y después de calibrar, un panel por perfil.

    Args:
        curvas: {perfil: (y, p antes, p después)}.
        ruta: archivo PNG de salida.
        datos: nombre del conjunto para el título.
    """
    fig, ejes = plt.subplots(1, 2, figsize=(9, 4.4), sharey=True)
    for ax, k in zip(ejes, PERFILES):
        ax.plot([0, 1], [0, 1], color=TENUE, lw=0.8)
        if k in curvas:
            y, antes, despues = curvas[k]
            w = np.ones(len(y))
            for serie, p, color in (("Antes de calibrar", antes, COLORES[1]), ("Después de calibrar", despues, COLORES[0])):
                xs, ys = zip(*puntos_confiabilidad(y, p))
                ax.plot(xs, ys, "-o", color=color, lw=1.6, ms=6, mec=SUPERFICIE, mew=1,
                        label=f"{serie} (ECE {coma(ev.ece(y, p, w))})", clip_on=False)
            ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2)
        ax.set(title=NOMBRE_PERFIL[k], xlabel="Probabilidad del agente (promedio del grupo)", xlim=(0, 1), ylim=(0, 1))
    ejes[0].set_ylabel("Proporción real de relevantes")
    fmt = FuncFormatter(lambda v, _: coma(v, 1))
    for ax in ejes:
        ax.xaxis.set_major_formatter(fmt)
        ax.yaxis.set_major_formatter(fmt)
    fig.suptitle(f"Confiabilidad del agente en {datos}, 10 grupos por probabilidad", x=0.07, y=1.0, ha="left", fontsize=12)
    guardar(fig, ruta)


def figura_pi2(por_perfil, ruta, datos):
    """Figura 3: PI2, documentos sensibles que cambian en la dirección correcta por enfoque, con IC de Wilson.

    Incluye el agente sin perfil como control. Si ningún enfoque tiene sensibles, no se genera.

    Args:
        por_perfil: DataFrames (doc_id, y, s, yhat) por (enfoque, perfil).
        ruta: archivo PNG de salida.
        datos: nombre del conjunto para el título.
    """
    filas = []
    nombres = {**NIVEL1, CONTROL_PI2: "Agente sin perfil (control)"}
    for e, nombre in nombres.items():
        if (e, "A") in por_perfil and (e, "B") in por_perfil:
            n, dec, orden = ev.pi2(por_perfil[(e, "A")], por_perfil[(e, "B")])
            if n:
                filas.append((nombre, n, dec / n, ev.wilson(dec, n), orden / n, ev.wilson(orden, n)))
    if not filas:
        print("AVISO: figura 3: ningún enfoque tiene documentos sensibles; no se genera")
        return
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(filas) + 1.4))
    for i, (nombre, n, dec, ic_d, orden, ic_o) in enumerate(filas):
        y = len(filas) - 1 - i
        for dy, valor, ic, color in ((0.15, dec, ic_d, COLORES[0]), (-0.15, orden, ic_o, COLORES[1])):
            ax.plot([100 * ic[0], 100 * ic[1]], [y + dy, y + dy], color=color, lw=1.6, solid_capstyle="round")
            ax.plot(100 * valor, y + dy, "o", color=color, ms=6.5, mec=SUPERFICIE, mew=1, clip_on=False)
            if nombre == "Agente":   # solo el enfoque de la pregunta lleva el valor; lo demás, en tablas.md
                ax.text(100 * ic[1] + 1.2, y + dy, f"{100 * valor:.0f} %", va="center", fontsize=8, color=TEXTO)
    ax.set_yticks(range(len(filas)), [f[0] for f in reversed(filas)])
    ax.set(xlim=(0, 104), xlabel="Documentos sensibles que cambian en la dirección correcta (%)", ylim=(-0.6, len(filas) - 0.4))
    ax.grid(axis="y", visible=False)
    ax.plot([], [], "o-", color=COLORES[0], label="Por decisión (acierta en A y en B)")
    ax.plot([], [], "o-", color=COLORES[1], label="Por orden (puntaje mayor en el perfil correcto)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.1), ncol=2)
    n_max = max(f[1] for f in filas)
    ax.set_title(f"PI2 en {datos}: {n_max} documentos sensibles, con IC 95 % de Wilson", fontsize=12, x=-0.25, ha="left")
    guardar(fig, ruta)


def figura_ablaciones(filas, ruta, datos):
    """Figura 4: F1 (con su IC 95 %) y páginas por documento de cada variante de las ablaciones.

    Args:
        filas: filas de evaluate.evaluar() de las ablaciones.
        ruta: archivo PNG de salida.
        datos: nombre del conjunto para el título.
    """
    por = {(f["enfoque"], f["perfil"]): f for f in filas}
    variantes = [e for e in ABLACIONES if any((e, k) in por for k in PERFILES)]
    if not variantes:
        print("AVISO: figura 4: no hay ninguna variante; no se genera")
        return
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 0.6 * len(variantes) + 1.4), sharey=True, width_ratios=[2, 1])
    ys = {e: len(variantes) - 1 - i for i, e in enumerate(variantes)}
    for e in variantes:
        for k, dy in zip(PERFILES, (0.14, -0.14)):
            f = por.get((e, k))
            if f is None:
                continue
            lo, hi = f["F1_ic"]
            a1.plot([lo, hi], [ys[e] + dy] * 2, color=COLOR_PERFIL[k], lw=1.6, solid_capstyle="round")
            a1.plot(f["F1"], ys[e] + dy, "o", color=COLOR_PERFIL[k], ms=6.5, mec=SUPERFICIE, mew=1)
        pags = [por[(e, k)]["paginas"] for k in PERFILES if (e, k) in por and not np.isnan(por[(e, k)]["paginas"])]
        if pags:
            a2.barh(ys[e], np.mean(pags), height=0.42, color=COLORES[0])
            a2.text(np.mean(pags) + 0.02, ys[e], coma(np.mean(pags)), va="center", fontsize=8, color=TEXTO)
    a1.set_yticks(list(ys.values()), [ABLACIONES[e] for e in ys])
    a1.set(title="F1 con su IC 95 %", xlim=(0, 1), ylim=(-0.6, len(variantes) - 0.4))
    a1.xaxis.set_major_formatter(FuncFormatter(lambda v, _: coma(v, 1)))
    a1.grid(axis="y", visible=False)
    a2.grid(axis="y", visible=False)
    a2.set(title="Páginas por documento", xlim=(0, None))
    a2.xaxis.set_major_locator(MaxNLocator(nbins=4, steps=[1, 2, 5, 10]))
    a2.xaxis.set_major_formatter(FuncFormatter(lambda v, _: coma(v, 1)))
    for k in PERFILES:
        a1.plot([], [], "o-", color=COLOR_PERFIL[k], label=NOMBRE_PERFIL[k])
    a1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.1), ncol=2)
    fig.suptitle(f"Ablaciones en {datos}", x=0.02, y=1.08, ha="left", fontsize=12)
    guardar(fig, ruta)


def leer_simulacion(sim):
    """(resumen, hallazgos) de una simulación: resumen.jsonl o, en las más viejas, resumen.csv. None si no hay.

    Args:
        sim: carpeta de la simulación.

    Returns:
        tuple | None: (DataFrame del resumen, DataFrame de los hallazgos, vacío si no hay), o None.
    """
    sim = Path(sim)
    if (sim / "resumen.jsonl").exists():
        res = pd.DataFrame(prediccion.leer(sim / "resumen.jsonl"))
    elif (sim / "resumen.csv").exists():
        res = pd.read_csv(sim / "resumen.csv")
    else:
        return None
    hall = pd.DataFrame(prediccion.leer(sim / "hallazgos.jsonl")) if (sim / "hallazgos.jsonl").exists() else pd.DataFrame()
    return res, hall


def curva_nivel2(res, hall, relevantes):
    """Por perfil, la curva de hallazgos relevantes acumulados frente a páginas acumuladas.

    Sigue el orden de las semanas y de la visita; un documento cuenta una sola vez.

    Args:
        res: resumen de la simulación, una fila por semana y perfil.
        hall: hallazgos notificados.
        relevantes: {perfil: set de doc_id relevantes del pool} o None (sin pool, cuenta todo lo notificado).

    Returns:
        dict: {perfil: (páginas acumuladas, hallazgos relevantes acumulados)}, dos listas del mismo largo.
    """
    curvas = {}
    for k, g in res.sort_values("semana").groupby("perfil"):
        previas, xs, ys, vistos = 0, [0], [0], set()
        h = hall[hall["perfil"] == k] if len(hall) else hall
        for r in g.itertuples():
            filas = h[h["semana"] == r.semana] if len(h) else h
            for f in filas.to_dict("records"):
                if f["doc_id"] in vistos or (relevantes is not None and f["doc_id"] not in relevantes.get(k, set())):
                    continue
                vistos.add(f["doc_id"])
                xs.append(previas + f.get("paginas_hasta_aqui", r.paginas))
                ys.append(len(vistos))
            previas += r.paginas
        curvas[k] = (xs + [previas], ys + [len(vistos)])
    return curvas


def figura_nivel2(sim, pool, ruta, datos):
    """Figura 5: nivel 2, exhaustividad acumulada frente a páginas visitadas, y alertas por semana.

    Sin pool anotado, el primer panel muestra hallazgos notificados en vez de exhaustividad. Sin simulación, no se
    genera.

    Args:
        sim: carpeta de la simulación.
        pool: CSV del pool anotado (doc_id, rel_A, rel_B), o None.
        ruta: archivo PNG de salida.
        datos: texto para el título.
    """
    leido = leer_simulacion(sim)
    if leido is None:
        print(f"AVISO: figura 5: no hay simulación en {sim}; no se genera")
        return
    res, hall = leido
    relevantes = None
    if pool and Path(pool).exists():
        et = pd.read_csv(pool)
        relevantes = {k: set(et.loc[et[f"rel_{k}"] >= ev.UMBRAL_REL, "doc_id"]) for k in PERFILES}
    else:
        print(f"AVISO: figura 5: no hay pool anotado ({pool}); el eje muestra hallazgos notificados, no exhaustividad")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2))
    for k, (xs, ys) in curva_nivel2(res, hall, relevantes).items():
        total = len(relevantes.get(k, ())) if relevantes else None
        ys_ = [y / total for y in ys] if total else ys
        a1.step(xs, ys_, where="post", color=COLOR_PERFIL[k], lw=1.6, label=NOMBRE_PERFIL[k])
    a1.set(title="Exhaustividad acumulada frente al pool" if relevantes else "Hallazgos notificados acumulados",
           xlabel="Páginas visitadas (acumuladas)", xlim=(0, None), ylim=(0, 1.02) if relevantes else (0, None))
    if relevantes:
        a1.yaxis.set_major_formatter(FuncFormatter(lambda v, _: coma(v, 1)))
    a1.xaxis.set_major_locator(MaxNLocator(integer=True))
    if not relevantes:
        a1.yaxis.set_major_locator(MaxNLocator(integer=True))
    a1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2)
    semanas = sorted(res["semana"].unique())
    pos = {s: i for i, s in enumerate(semanas)}
    for k, g in res.groupby("perfil"):
        g = g.sort_values("semana")
        a2.plot([pos[s] for s in g["semana"]], g["alertas"], "-o", color=COLOR_PERFIL[k], lw=1.6, ms=6, mec=SUPERFICIE, mew=1,
                label=NOMBRE_PERFIL[k])
    a2.set_xticks(range(len(semanas)), [s.split("-")[-1] for s in semanas])
    a2.yaxis.set_major_locator(MaxNLocator(integer=True))
    a2.set(title="Alertas por semana", xlabel="Semana simulada", ylim=(0, None))
    a2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2)
    fig.suptitle(f"Nivel 2: {datos}", x=0.07, y=1.0, ha="left", fontsize=12)
    guardar(fig, ruta)


# ---------- Un conjunto de documentos ----------

def conjunto(nombre, oro, oro_dev, datos, args, es_test):
    """Tablas y figuras de un conjunto: dev o test.

    Escribe tablas.md y las figuras 1 a 5 en <out>/<nombre>/. En test usa los umbrales de dev; en dev, el máximo F1
    en los mismos datos.

    Args:
        nombre: "dev" o "test", la subcarpeta de salida.
        oro: oro del conjunto, en formato largo.
        oro_dev: oro de dev, para los umbrales.
        datos: nombre del conjunto para los títulos (p. ej., "test (420 documentos)").
        args: argumentos de la línea de comandos.
        es_test: True en test.
    """
    dir_pred, dir_umb = Path(args.dir_pred), Path(args.dir_umbrales)
    out = Path(args.out) / nombre
    out.mkdir(parents=True, exist_ok=True)
    pesos = pd.read_csv(RAIZ / "data" / "muestra.csv")[["doc_id", "peso", "fuente"]]
    r_n1, r_abl = presentes(NIVEL1, dir_pred), presentes(ABLACIONES, dir_pred)
    todas = list(dict.fromkeys(r_n1 + r_abl))
    u_dev = umbrales_de_dev(todas, oro_dev, dir_umb)
    umbrales = u_dev if es_test else {}
    nota = ("Umbral fijado en dev (* = sin umbral de dev)." if es_test
            else "Umbral de máximo F1 en estos mismos datos: optimista, solo para explorar dev.")
    L = [f"# Resultados: {datos}", "", f"Oro: {oro['doc_id'].nunique()} documentos. {nota} "
         f"Ponderado: {'sí' if args.ponderar else 'no'}.", ""]

    rng = np.random.default_rng(SEMILLA)
    with tempfile.TemporaryDirectory() as tmp:   # en test, SetFit y XLM-R con su modelo final (umbral de dev, arriba)
        r_eval = con_test_aparte(r_n1, tmp) if es_test else r_n1
        f_n1, a_n1, p_n1 = ev.evaluar(r_eval, oro, pesos, umbrales, args.ponderar, rng)
        f_2, _, _ = ev.evaluar(r_eval, oro, pesos, segundo_punto(u_dev), args.ponderar, rng)
    avisar_cobertura(f_n1, oro)
    L += ["## Nivel 1 (PI1)", ""] + ev.tabla_nivel1(f_n1, umbrales)
    t = ev.tabla_mcnemar(a_n1)
    L += ["", *t] if t else []
    L += ["", "### Segundo punto de operación: exhaustividad >= 95 % " + ("en dev" if es_test else "(en estos mismos datos)"),
          "", *ev.tabla_nivel1(f_2, segundo_punto(u_dev))]

    f_abl, a_abl, p_abl = ev.evaluar(r_abl, oro, pesos, umbrales, args.ponderar, rng)
    avisar_cobertura(f_abl, oro)
    pi2_todos = {**p_n1, **{c: v for c, v in p_abl.items() if c[0] == CONTROL_PI2}}
    t = ev.tabla_pi2(pi2_todos)
    L += ["", "## PI2", "", *t] if t else []
    L += ["", "## Ablaciones", "", *ev.tabla_nivel1(f_abl, umbrales)]
    t = ev.tabla_pi2(p_abl)
    L += ["", *t] if t else []
    t = ev.tabla_mcnemar(a_abl)
    L += ["", *t] if t else []
    (out / "tablas.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"-> {out / 'tablas.md'}")

    estilo()
    figura_pr(p_n1, out / "figura1_precision_exhaustividad.png", datos)
    curvas = {}
    for k in PERFILES:
        d = p_n1.get((AGENTE, k))
        if d is None or not d["y"].sum():
            continue
        y, s = d["y"].to_numpy(), d["s"].to_numpy(float)
        c = u_dev.get(AGENTE, {}).get(k)
        despues = np.interp(s, c["iso_x"], c["iso_y"]) if es_test and c else calibrada_fuera(y, s)
        if despues is not None:
            curvas[k] = (y, s, despues)
    if curvas:
        figura_confiabilidad(curvas, out / "figura2_confiabilidad.png", datos)
    else:
        print("AVISO: figura 2: no está el agente o no tiene positivos; no se genera")
    figura_pi2(pi2_todos, out / "figura3_pi2.png", datos)
    figura_ablaciones(f_abl, out / "figura4_ablaciones.png", datos)
    figura_nivel2(args.sim, args.pool, out / "figura5_nivel2.png", f"simulación en {Path(args.sim).name}")


def main():
    """Regenera las tablas y figuras de dev y, si se pide de forma explícita, las de test.

    Raises:
        SystemExit: si --incluir-test y --oro-test no van juntos, si dev trae documentos de test o si el oro de test
            no tiene documentos de test.
    """
    ap = argparse.ArgumentParser()
    # Oro de dev del consenso (19 nov), con el que se congelaron los umbrales del agente (antes, oro_dev180)
    ap.add_argument("--oro-dev", default=str(RAIZ / "predicciones" / "oro_dev_consenso.csv"))
    ap.add_argument("--ids-dev", default=str(RAIZ / "predicciones" / "ids_dev_consenso.txt"))
    ap.add_argument("--incluir-test", action="store_true", help="agrega test; también necesita --oro-test")
    ap.add_argument("--oro-test", help="CSV de oro con los documentos de test (doc_id, rel_A, rel_B, areas, tipo)")
    ap.add_argument("--ponderar", action="store_true", help="pondera por el peso de inclusión en la muestra")
    ap.add_argument("--dir-pred", default=str(RAIZ / "predicciones"))
    ap.add_argument("--dir-umbrales", default=str(RAIZ / "umbrales"))
    ap.add_argument("--sim", help="carpeta de la simulación (figura 5); por defecto, data/simulacion_agente o, si no está, data/simulacion")
    ap.add_argument("--pool", default=str(RAIZ / "data" / "nivel2" / "pool_consenso.csv"),
                    help="etiquetas del pool (doc_id, rel_A, rel_B), para la exhaustividad de la figura 5")
    ap.add_argument("--out", default=str(RAIZ / "reportes" / "resultados"))
    args = ap.parse_args()
    if args.incluir_test and not args.oro_test:
        raise SystemExit("--incluir-test necesita --oro-test (el CSV de oro con los documentos de test)")
    if args.oro_test and not args.incluir_test:
        raise SystemExit("Hay --oro-test sin --incluir-test: test se incluye solo de forma explícita")
    if not args.sim:
        con_agente = RAIZ / "data" / "simulacion_agente"
        args.sim = str(con_agente if con_agente.exists() else RAIZ / "data" / "simulacion")
    global NIVEL1
    NIVEL1 = resolver(NIVEL1, Path(args.dir_pred))   # SetFit y XLM-R: el del consenso o, si no está, el anterior

    oro_dev = ev.cargar_oro(args.oro_dev, None, None)
    with open(args.ids_dev, encoding="utf-8") as f:
        oro_dev = oro_dev[oro_dev["doc_id"].isin({l.strip() for l in f if l.strip()})]
    ev.exigir_confirmacion_test(oro_dev["doc_id"], False)   # dev nunca lleva documentos de test
    conjunto("dev", oro_dev, oro_dev, f"dev ({oro_dev['doc_id'].nunique()} documentos)", args, es_test=False)
    if args.incluir_test:
        oro_t = ev.cargar_oro(args.oro_test, None, None)
        oro_t = oro_t[oro_t["doc_id"].isin(ev.ids_test())]
        if oro_t.empty:
            raise SystemExit(f"{args.oro_test} no tiene documentos de test")
        conjunto("test", oro_t, oro_dev, f"test ({oro_t['doc_id'].nunique()} documentos)", args, es_test=True)


if __name__ == "__main__":
    main()
