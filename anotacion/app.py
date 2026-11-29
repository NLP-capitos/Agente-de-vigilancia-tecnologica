"""App de anotación (Streamlit): de aquí salen las etiquetas humanas con que se evalúan los enfoques.

Un documento a la vez: relevancia 1–5 para el perfil A y para el B, áreas T1–T6 y tipo de hallazgo.
Cada anotador ve solo sus documentos asignados y sus propias etiquetas, y guarda en su propio CSV:
anotaciones/<anotador>.csv. Con --muestra y --asignacion sirve también para otros lotes (p. ej., los
108 sensibles de vigilancia.muestra_sensibles).

Uso:   streamlit run anotacion/app.py -- --anotador santiago
       (sin --anotador, se elige en la barra lateral)
Entradas: data/muestra.parquet y anotaciones/asignacion.csv (las genera vigilancia.sampling),
          perfiles/*.yaml y config/anotacion.yaml.
"""
import argparse
import datetime as dt
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import pyarrow  # noqa: E402

# data/muestra.parquet se escribe con pyarrow 25; versiones viejas fallan con
# "Repetition level histogram size mismatch".
if int(pyarrow.__version__.split(".")[0]) < 25:
    st.error(f"Este Python tiene pyarrow {pyarrow.__version__} y no puede leer data/muestra.parquet. "
             "Abra la app desde el entorno del proyecto: `conda activate NLP` y luego "
             "`streamlit run anotacion/app.py -- --anotador <nombre>`.")
    st.stop()
from vigilancia import perfiles as pf  # noqa: E402

# Recordatorio junto a cada nota: en el piloto hubo documentos con A y B invertidos (guía v2, sección 8)
RECORDATORIO = {"A": "A = REDES (transmisión y distribución, sin plantas)",
                "B": "B = PLANTAS (solar con baterías y eólico, sin redes)"}

COLUMNAS = ["doc_id", "anotador", "bloque", "rel_A", "rel_B", "areas", "tipo", "duda", "notas", "guia",
            "guardado_utc"]


def argumentos():
    """Lee los argumentos que van después de `--` en `streamlit run`.

    Returns:
        argparse.Namespace: anotador (None si no se dio), rutas de la muestra y de la asignación, y carpeta de
        los CSV de cada anotador.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--anotador")
    ap.add_argument("--muestra", default=str(RAIZ / "data" / "muestra.parquet"))
    ap.add_argument("--asignacion", default=str(RAIZ / "anotaciones" / "asignacion.csv"))
    ap.add_argument("--dir", default=str(RAIZ / "anotaciones"), help="carpeta de los CSV de cada anotador")
    return ap.parse_args(sys.argv[1:])


@st.cache_data
def cargar_muestra(ruta):
    """Lee la muestra con los textos, indexada por doc_id (en caché).

    Args:
        ruta: el parquet de la muestra (por defecto, data/muestra.parquet).

    Returns:
        pd.DataFrame: un documento por fila, con título, resumen, texto y metadatos.
    """
    return pd.read_parquet(ruta).set_index("doc_id")


@st.cache_data
def cargar_asignacion(ruta):
    """Lee qué documentos anota cada quien (en caché).

    Args:
        ruta: el CSV de la asignación (por defecto, anotaciones/asignacion.csv).

    Returns:
        pd.DataFrame: una fila por documento y anotador, con su bloque y su orden.
    """
    return pd.read_csv(ruta)


@st.cache_data
def cargar_config():
    """Lee la configuración de la app, los perfiles y la taxonomía (en caché).

    Returns:
        tuple: (config/anotacion.yaml como dict, los dos perfiles de pf.todos(), la taxonomía).
    """
    with open(RAIZ / "config" / "anotacion.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return cfg, pf.todos(), pf.taxonomia()


def leer_etiquetas(ruta):
    """Lee las etiquetas que ya guardó el anotador.

    Args:
        ruta: Path del CSV del anotador (anotaciones/<anotador>.csv).

    Returns:
        pd.DataFrame: una fila por documento anotado, indexada por doc_id; vacía (con las COLUMNAS) si el CSV
        todavía no existe. Lo vacío queda como "", no como NaN.
    """
    if not ruta.exists():
        return pd.DataFrame(columns=COLUMNAS).set_index("doc_id")
    return pd.read_csv(ruta, dtype={"notas": str, "areas": str}, keep_default_na=False).set_index("doc_id")


def guardar_etiqueta(ruta, fila):
    """Inserta o reemplaza la etiqueta del documento y reescribe el CSV de forma atómica.

    Escribe primero un .tmp y luego lo pone en lugar del CSV (os.replace): un corte no deja el archivo a medias.

    Args:
        ruta: Path del CSV del anotador.
        fila: dict con doc_id y el resto de COLUMNAS.
    """
    df = leer_etiquetas(ruta)
    df.loc[fila["doc_id"]] = {k: v for k, v in fila.items() if k != "doc_id"}
    tmp = ruta.with_suffix(".tmp")
    df.reset_index().reindex(columns=COLUMNAS).to_csv(tmp, index=False, encoding="utf-8")
    os.replace(tmp, ruta)


def panel_perfiles(perfiles):
    """Muestra en la barra lateral un desplegable por perfil, con su descripción, sus áreas y sus proyectos.

    Args:
        perfiles: los dos perfiles, como los devuelve pf.todos().
    """
    for k, p in perfiles.items():
        with st.sidebar.expander(f"Perfil {k}"):
            st.write(p["descripcion"])
            st.markdown("\n".join(f"- **{a}** {v['nombre']}: prioridad **{v['prioridad']}**"
                                  for a, v in p["areas"].items()))
            st.markdown("**Proyectos**\n" + "\n".join(f"- **{pr['id']}** {pr['nombre']}" for pr in p["proyectos"]))


def main():
    """Arma la página: progreso y navegación en la barra lateral, el documento y el formulario de etiquetas.

    Abre en el primer documento pendiente. Al guardar, exige las dos notas y el tipo, y revisa que el tipo cuadre con
    las notas: si las dos son 1 o 2, el tipo es «ninguno»; si alguna es 3 o más, no puede serlo.
    """
    args = argumentos()
    st.set_page_config(page_title="Anotación de relevancia", layout="wide")
    cfg, perfiles, tax = cargar_config()
    asig = cargar_asignacion(args.asignacion)
    muestra = cargar_muestra(args.muestra)

    anotadores = sorted(asig["anotador"].unique())
    if args.anotador:
        anotador = args.anotador
        st.sidebar.markdown(f"Anotador: **{anotador}**")
    else:
        anotador = st.sidebar.selectbox("Anotador", anotadores, index=None, placeholder="Elija su nombre")
    if not anotador:
        st.info("Elija su nombre en la barra lateral para empezar.")
        return
    if anotador not in anotadores:
        st.error(f"'{anotador}' no tiene documentos asignados. Anotadores: {', '.join(anotadores)}")
        return

    ruta = Path(args.dir) / f"{anotador}.csv"
    mias = asig[asig["anotador"] == anotador].sort_values("orden").reset_index(drop=True)
    etiquetas = leer_etiquetas(ruta)
    hechas = mias["doc_id"].isin(etiquetas.index)

    # Progreso y navegación
    st.sidebar.progress(hechas.mean(), text=f"{int(hechas.sum())} de {len(mias)} anotados")
    st.sidebar.caption(" · ".join(f"{b}: {int(hechas[mias['bloque'] == b].sum())}/{int((mias['bloque'] == b).sum())}"
                                  for b in mias["bloque"].unique()))
    clave_pos = f"pos_{anotador}"
    if clave_pos not in st.session_state:
        pendientes = mias.index[~hechas]
        st.session_state[clave_pos] = int(pendientes[0]) if len(pendientes) else 0
    c1, c2, c3 = st.sidebar.columns(3)
    if c1.button("◀ Anterior"):
        st.session_state[clave_pos] = max(0, st.session_state[clave_pos] - 1)
    if c2.button("Siguiente ▶"):
        st.session_state[clave_pos] = min(len(mias) - 1, st.session_state[clave_pos] + 1)
    if c3.button("Pendiente"):
        pendientes = mias.index[~hechas]
        if len(pendientes):
            st.session_state[clave_pos] = int(pendientes[0])
    ir = st.sidebar.number_input("Ir al documento n.º", 1, len(mias), st.session_state[clave_pos] + 1)
    if st.sidebar.button("Ir"):
        st.session_state[clave_pos] = int(ir) - 1
    panel_perfiles(perfiles)
    with st.sidebar.expander("Escala 1–5"):
        st.markdown("\n".join(f"- **{k}** {v}" for k, v in cfg["escala"].items()))
        st.caption(f"Reglas y ejemplos: docs/guia_anotacion.md (guía {cfg['guia_version']})")

    pos = st.session_state[clave_pos]
    tarea = mias.loc[pos]
    doc = muestra.loc[tarea["doc_id"]]
    previa = etiquetas.loc[tarea["doc_id"]] if tarea["doc_id"] in etiquetas.index else None

    # Documento
    estado = "✅ anotado" if previa is not None else "pendiente"
    st.caption(f"Documento {pos + 1} de {len(mias)} · bloque {tarea['bloque']} · {doc['fuente']} · "
               f"{doc['idioma']} · {doc.get('fecha') or doc.get('anio') or 's. f.'} · {estado}")
    st.subheader(doc["titulo"] or "(sin título)")
    if doc.get("url"):
        st.markdown(f"[Abrir el original]({doc['url']})")
    izq, der = st.columns([3, 2])
    with izq:
        if doc.get("resumen") and doc["resumen"] != doc["texto"]:
            st.markdown("**Resumen**")
            st.write(doc["resumen"])
        st.markdown(f"**Texto** ({len(str(doc['texto']).split()):,} palabras)")
        with st.container(height=520):
            st.write(doc["texto"])

    # Formulario
    with der, st.form(f"form_{anotador}_{tarea['doc_id']}"):
        niveles = [1, 2, 3, 4, 5]

        def valor(col):
            """Posición de la nota ya guardada, para dejarla marcada en el formulario.

            Args:
                col: columna de la nota (rel_A o rel_B).

            Returns:
                int | None: índice en niveles, o None si el documento no tiene esa nota guardada.
            """
            return None if previa is None or previa[col] in ("", None) else niveles.index(int(previa[col]))

        rel = {}
        for k in pf.PERFILES:
            rel[k] = st.radio(f"Relevancia para {RECORDATORIO[k]}", niveles, index=valor(f"rel_{k}"), horizontal=True,
                              captions=None, key=f"rel_{k}_{tarea['doc_id']}",
                              help=perfiles[k]["descripcion"])
        nombres = {a: f"{a} · {perfiles['A']['areas'][a]['nombre']}" for a in pf.AREAS}
        areas = st.multiselect("Áreas", pf.AREAS, format_func=nombres.get,
                               default=[] if previa is None or not previa["areas"] else previa["areas"].split("|"))
        tipos = {**tax["tipos_hallazgo"], cfg["tipo_ninguno"]: "Ninguno (no es un hallazgo para ningún perfil)"}
        claves = list(tipos)
        tipo = st.radio("Tipo de hallazgo", claves, format_func=tipos.get,
                        index=None if previa is None else claves.index(previa["tipo"]))
        duda = st.checkbox("Tengo dudas con este documento", value=previa is not None and str(previa["duda"]) == "True")
        notas = st.text_area("Notas (opcional)", value="" if previa is None else previa["notas"])
        if st.form_submit_button("Guardar y seguir", type="primary"):
            faltan = [f"relevancia {k}" for k in pf.PERFILES if rel[k] is None] + (["tipo"] if tipo is None else [])
            ninguno = cfg["tipo_ninguno"]
            bajas = not faltan and max(rel.values()) <= 2
            if faltan:
                st.error("Falta: " + ", ".join(faltan))
            elif bajas and tipo != ninguno:
                st.error(f"Las dos notas son 1 o 2: el tipo debe ser «{tipos[ninguno]}».")
            elif not bajas and tipo == ninguno:
                st.error("Alguna nota es 3 o más: elija un tipo de hallazgo distinto de «ninguno».")
            else:
                guardar_etiqueta(ruta, {
                    "doc_id": tarea["doc_id"], "anotador": anotador, "bloque": tarea["bloque"],
                    "rel_A": rel["A"], "rel_B": rel["B"], "areas": "|".join(a for a in pf.AREAS if a in areas),
                    "tipo": tipo, "duda": duda, "notas": notas.strip(), "guia": cfg["guia_version"],
                    "guardado_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
                st.session_state[clave_pos] = min(len(mias) - 1, pos + 1)
                st.rerun()


main()
