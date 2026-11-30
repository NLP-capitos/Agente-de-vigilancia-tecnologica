"""Front de la demo (Streamlit). No lo pide la entrega: lo quiere el equipo para el video.

Cuatro pestañas:

  Consulta              Un archivo (PDF, HTML, TXT) o un enlace, y las seis salidas del agente por perfil, A y B lado a
                        lado (PI2), con la vista previa del correo al responsable. Usa vigilancia.consulta tal cual.
  Vigilancia en vivo    La página local de vigilancia.vivo, cómo iniciar la demo, lo que ve y decide el agente (data/vivo*)
                        y la confirmación o corrección humana (vigilancia.correcciones).
  Simulación            Las dos simulaciones de 12 semanas (data/simulacion_agente y data/simulacion): alertas, páginas,
                        hallazgos con su justificación, el plan del agente y la comparación de los recorridos.
  Resultados            Las tablas y figuras de vigilancia.resultados (dev y, cuando exista, test).

Uso (entorno conda NLP, desde la raíz del repositorio):
    streamlit run demo/app.py
    streamlit run demo/app.py -- --servidor http://127.0.0.1:8080/v1/chat/completions   # otro servidor del LLM
    streamlit run demo/app.py -- --consultas data/consultas/demo.jsonl   # otro registro de consultas (p. ej., las del video)
Evaluar necesita el LLM (python -m vigilancia.servidor_llm --modelo qwen3-8b), que no se comparte con la cola de
scripts/corrida. Sin LLM funciona todo lo demás, incluido el modo "solo prompt" de la consulta.

Reutiliza los módulos de vigilancia/ y escribe solo a través de sus funciones:
  - data/consultas/consultas.jsonl: cada consulta evaluada, con consulta.registrar, igual que python -m vigilancia.consulta
    (un archivo subido se lee de memoria con consulta.leer_fuente: no se guarda);
  - <carpeta>/correcciones.csv: las confirmaciones y correcciones (vigilancia.correcciones.registrar);
  - la subida opcional de documentos va por la página local de vigilancia.vivo, que los guarda en data/vivo/sitio/.
Lo demás solo se lee: si falta una carpeta, la pestaña lo dice y sigue.
"""
import argparse
import contextlib
import datetime as dt
import email
import email.policy
import html
import io
import re
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import pandas as pd
import requests
import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

st.set_page_config(page_title="Demo del agente de vigilancia", page_icon=":material/radar:", layout="wide")

try:
    import altair as alt
    from bs4 import BeautifulSoup
    from vigilancia import agente, consulta, correcciones, prediccion, simulacion, vivo
    from vigilancia import perfiles as pf
except ImportError as e:   # p. ej., Python base de Anaconda en vez del entorno del proyecto
    st.error(f"Falta un paquete ({e}). Abra la app desde el entorno del proyecto: `conda activate NLP` y luego "
             "`streamlit run demo/app.py`.")
    st.stop()

DATOS = RAIZ / "data"
VERSION = consulta.VERSION                      # el agente congelado (v3_qwen3)
AGENTE = f"e4_{VERSION}"                        # su nombre en las tablas de resultados (vigilancia/resultados.py)
URLS = RAIZ / "demo" / "urls_demo.csv"
KIT = DATOS / "vivo_demo"
SIMULACIONES = {                                # carpeta, nombre y qué hace cada recorrido (vigilancia/simulacion.py)
    "agente": (DATOS / "simulacion_agente", "Recorrido del agente",
               "el LLM elige qué fuentes revisar, en qué orden y cuándo parar"),
    "fijo": (DATOS / "simulacion", "Recorrido fijo", "las seis fuentes, siempre en el mismo orden (comparación)"),
}
NOMBRE_PERFIL = {"A": "A · redes (transmisión y distribución)", "B": "B · plantas (solar con baterías y eólico)"}
# Colores de los perfiles: los dos primeros de la paleta validada de vigilancia/resultados.py, con su versión oscura
COLOR = {"light": {"A": "#2a78d6", "B": "#eb6834"}, "dark": {"A": "#3987e5", "B": "#d95926"}}
FONDO_MARCA = {"A": "rgba(42,120,214,.22)", "B": "rgba(235,104,52,.25)", "A y B": "rgba(98,80,214,.25)"}
DECISION = {"aceptar": ("green", ":material/check_circle:", "Aceptar"),
            "escalar": ("orange", ":material/help:", "Escalar a una persona"),
            "descartar": ("gray", ":material/block:", "Descartar")}
COMILLAS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})   # las mismas que agente.normalizar, 1 a 1
FIGURAS = {"figura1": "Curvas precisión–exhaustividad de todos los enfoques, por perfil",
           "figura2": "Confiabilidad del agente antes y después de calibrar",
           "figura3": "PI2: cambios en la dirección correcta por enfoque, con su intervalo",
           "figura4": "Ablaciones: F1 y páginas por documento de cada variante",
           "figura5": "Nivel 2: exhaustividad acumulada contra páginas visitadas y alertas por semana"}


def argumentos():
    """Lee los argumentos que van después de `--` en `streamlit run`.

    Una ruta relativa en --consultas se toma desde la raíz del repositorio.

    Returns:
        argparse.Namespace: servidor, version, vivo y consultas (esta, como ruta absoluta).
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--servidor", help="URL del LLM (…/v1/chat/completions); por defecto, la de config/agente.yaml")
    ap.add_argument("--version", default=VERSION, help="versión de config/agente.yaml")
    ap.add_argument("--vivo", default=f"http://{vivo.HOST}:{vivo.PUERTO}/", help="página local de vigilancia.vivo")
    ap.add_argument("--consultas", default=str(DATOS / "consultas" / "consultas.jsonl"),
                    help="registro de las consultas evaluadas (el mismo de python -m vigilancia.consulta)")
    args = ap.parse_args(sys.argv[1:])
    if not Path(args.consultas).is_absolute():   # relativo a la raíz del repositorio
        args.consultas = str(RAIZ / args.consultas)
    return args


# ---------- Datos y estado (en caché) ----------

@st.cache_data(show_spinner=False)
def cargar_cfg(version, servidor):
    """Devuelve la configuración del agente para una versión de config/agente.yaml (en caché).

    Args:
        version: versión del agente (p. ej., v3_qwen3).
        servidor: URL del LLM que reemplaza la de la configuración; None para dejarla.

    Returns:
        dict: la configuración de agente.cargar_config, con el servidor elegido.
    """
    cfg = agente.cargar_config(version)
    return {**cfg, "servidor": servidor} if servidor else cfg


@st.cache_data(show_spinner=False)
def perfiles():
    """Devuelve los dos perfiles (perfiles/A.yaml y B.yaml), en caché.

    Returns:
        dict: {"A": perfil A, "B": perfil B}, como los da pf.todos().
    """
    return pf.todos()


@st.cache_data(show_spinner=False)
def tipos_hallazgo():
    """Devuelve los nombres de los tipos de hallazgo de la taxonomía, más «ninguno» (en caché).

    Returns:
        dict: clave del tipo -> nombre que se muestra.
    """
    return {**pf.taxonomia()["tipos_hallazgo"], "ninguno": "Ninguno"}


@st.cache_data(show_spinner=False)
def umbrales(version):
    """Devuelve los umbrales de la decisión calibrados en dev, los mismos de la simulación (en caché).

    Args:
        version: versión del agente.

    Returns:
        dict | None: por perfil, la curva isotónica y los umbrales t_bajo y t_alto (umbrales/e4_<version>.json);
        None si no hay umbrales calibrados.
    """
    return simulacion.umbrales(version)


@st.cache_data(ttl=15, show_spinner=False)
def estado_llm(version, servidor):
    """Revisa si el LLM está listo para la versión (en caché 15 s).

    Solo pide la lista de modelos (GET /v1/models): no evalúa nada.

    Args:
        version: versión del agente, que dice qué modelo debe servir el LLM.
        servidor: URL del LLM; None para la de config/agente.yaml.

    Returns:
        tuple: ("ok", modelo) si el servidor sirve el modelo de la versión; si no, ("error", mensaje de
        agente.verificar_modelo).
    """
    try:
        return "ok", agente.verificar_modelo(cargar_cfg(version, servidor))
    except SystemExit as e:
        return "error", str(e)


@st.cache_data(ttl=5, show_spinner=False)
def responde(url):
    """Dice si una página responde (en caché 5 s).

    Args:
        url: dirección que se pide con GET (p. ej., la página local de vigilancia.vivo).

    Returns:
        bool: True si contesta con un código menor que 500; False si da error o no contesta en 2 s.
    """
    try:
        return requests.get(url, timeout=2).status_code < 500
    except requests.RequestException:
        return False


@st.cache_data(ttl=10, show_spinner=False)
def cola_activa():
    """Dice qué corre de la cola de scripts/corrida (en caché 10 s).

    Busca por su CommandLine, como en comun.ps1 (solo se mira, no se toca): la cadena de lanzar.ps1 o un python de
    agente, react o simulacion. No cuentan los que llevan --pendientes, que solo miran lo que falta.

    Returns:
        str | None: lo que corre; "" si nada; None si no se puede saber (falta psutil).
    """
    try:
        import psutil
    except ImportError:
        return None
    cadena = re.compile(r'lanzar\.ps1"?\s+-Cadena', re.I)
    trabajo = re.compile(r"-m\s+vigilancia\.(agente|react|simulacion)\b")
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            nombre, linea = (p.info["name"] or "").lower(), " ".join(p.info["cmdline"] or [])
        except psutil.Error:
            continue
        if "--pendientes" in linea:
            continue
        if nombre in ("powershell.exe", "pwsh.exe") and cadena.search(linea):
            return "la cadena de scripts/corrida"
        if nombre == "python.exe" and (m := trabajo.search(linea)):
            return f"python -m vigilancia.{m.group(1)}"
    return ""


def leer_jsonl(ruta):
    """Las líneas de un JSONL ([] si no existe).

    prediccion.leer ignora una última línea a medio escribir (la cola puede estar escribiendo); su aviso no se muestra.

    Args:
        ruta: ruta del JSONL.

    Returns:
        list[dict]: una entrada por línea; [] si el archivo no existe.
    """
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    with contextlib.redirect_stdout(io.StringIO()):
        return prediccion.leer(ruta)


def firma(directorio, patron="*.jsonl"):
    """Nombre, fecha y tamaño de los archivos: la caché se renueva cuando cambian.

    Args:
        directorio: carpeta que se revisa.
        patron: patrón de los archivos (por defecto, los JSONL).

    Returns:
        tuple: una tupla (nombre, fecha de modificación en ns, tamaño) por archivo, en orden; () si la carpeta no
        existe.
    """
    directorio = Path(directorio)
    if not directorio.exists():
        return ()
    return tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in directorio.glob(patron)))


@st.cache_data(show_spinner=False)
def ids_muestra():
    """Documentos de la muestra de 600 y de los 108 sensibles: su detalle se puede ocultar (CLAUDE.md, sección 5).

    Returns:
        set: los doc_id de data/muestra.csv y data/muestra_sensibles.csv (de los que existan).
    """
    ids = set()
    for nombre in ("muestra.csv", "muestra_sensibles.csv"):
        ruta = DATOS / nombre
        if ruta.exists():
            ids |= set(pd.read_csv(ruta, usecols=["doc_id"])["doc_id"])
    return ids


@st.cache_data(show_spinner=False)
def titulos_corpus():
    """Títulos del corpus, para lo que el agente leyó y no notificó (en caché).

    Returns:
        dict: doc_id -> título; {} si no se puede leer el corpus.
    """
    try:
        c = pd.read_parquet(DATOS / "corpus.parquet", columns=["doc_id", "titulo"])
    except Exception:   # sin el corpus o con un pyarrow viejo: la tabla sale sin títulos
        return {}
    return dict(zip(c["doc_id"], c["titulo"].astype(str)))


def colores():
    """Colores de los perfiles para el tema de Streamlit (claro u oscuro).

    Returns:
        dict: perfil -> color; los del tema claro si no se sabe el tema.
    """
    try:
        tema = st.context.theme.type or "light"
    except AttributeError:
        tema = "light"
    return COLOR.get(tema, COLOR["light"])


def miles(n):
    """Escribe un número con punto de miles (12.345).

    Args:
        n: número entero.

    Returns:
        str: el número con sus puntos.
    """
    return f"{n:,}".replace(",", ".")


def seguro(funcion, *args):
    """Corre una pestaña; si algo falla, lo dice sin tumbar las demás.

    Muestra el error y, en un desplegable, el traceback.

    Args:
        funcion: la función de la pestaña.
        *args: sus argumentos.
    """
    try:
        funcion(*args)
    except Exception as e:
        st.error(f"Algo falló en esta pestaña: {e}")
        with st.expander("Detalle"):
            st.code(traceback.format_exc(), language=None)


# ---------- Piezas comunes ----------

def insignia(decision):
    """Muestra la decisión del agente como una insignia con color e ícono.

    Args:
        decision: aceptar, escalar o descartar; otra cosa (o nada) sale en gris.
    """
    color, icono, texto = DECISION.get(decision, ("gray", ":material/circle:", decision or "—"))
    st.badge(texto, icon=icono, color=color)


def mostrar_correo(datos, alto=None):
    """Muestra un .eml del buzón local como un correo: remitente, destinatario, asunto y cuerpo.

    Args:
        datos: bytes del .eml.
        alto: alto del cuerpo en píxeles; None para que se ajuste al contenido.
    """
    m = email.message_from_bytes(datos, policy=email.policy.default)
    parte = m.get_body(preferencelist=("plain",)) if m.is_multipart() else m
    cuerpo = parte.get_content() if parte is not None else ""
    with st.container(border=True):
        st.markdown(f"**De:** {m['From']}  \n**Para:** {m['To']}  \n**Asunto:** {m['Subject']}")
        st.code(cuerpo.strip(), language=None, wrap_lines=True, height=alto or "content")


def vista_previa_correo(s, p, doc):
    """Muestra el correo que recibiría el responsable, sin enviarlo ni registrarlo.

    Usa la misma función de la simulación y de la vigilancia en vivo (simulacion.notificar) y lo escribe en una
    carpeta temporal. En la consulta no hay hallazgo registrado, así que se quita el párrafo de cómo corregirlo.

    Args:
        s: salida del agente para un perfil (de consulta.evaluar_documento o del registro).
        p: datos del perfil, con sus proyectos y responsables.
        doc: el documento consultado (de él sale la fecha).
    """
    h = {"doc_id": s["doc_id"], "titulo": s["titulo"], "fecha": doc.get("fecha") or "s. f.", "url": s["fuente_entregada"],
         "decision": s["decision"], "p": s["p_cal"], "areas": s["areas"], "proyectos": s["proyectos"], "tipo": s["tipo"],
         "razon": s["razon"], "fragmentos": s["fragmentos"]}
    proyecto = simulacion.responsable(p, s)
    with tempfile.TemporaryDirectory() as tmp:
        buzon = Path(tmp) / "buzon"
        simulacion.notificar(h, proyecto, s["perfil"], simulacion.semana_iso(dt.date.today()), buzon,
                             pie="Consulta bajo demanda: vista previa, no se envía ni se registra.")
        datos = next(buzon.glob("*.eml")).read_bytes()
    m = email.message_from_bytes(datos, policy=email.policy.default)
    cuerpo = m.get_content().split(" Para confirmar o corregir")[0]
    with st.container(border=True):
        st.markdown(f"**De:** {m['From']}  \n**Para:** {m['To']} ({proyecto['responsable']['rol']})  \n"
                    f"**Asunto:** {m['Subject']}")
        st.code(cuerpo.strip(), language=None, wrap_lines=True)


def resaltar(texto, marcas):
    """HTML del texto con los fragmentos resaltados, un color por perfil.

    Se buscan como en la verificación literal del agente (sin distinguir mayúsculas, con los espacios y las comillas
    normalizados). Los tramos que se cruzan quedan como uno solo; si los citaron los dos perfiles, dice «A y B».

    Args:
        texto: texto donde se buscan los fragmentos.
        marcas: [(fragmento, etiqueta)], con la etiqueta del perfil que lo citó.

    Returns:
        tuple: (HTML del texto, número de tramos resaltados).
    """
    base = str(texto).translate(COMILLAS)
    tramos = []
    for frag, etiqueta in marcas:
        palabras = str(frag).translate(COMILLAS).split()
        if palabras and (m := re.search(r"\s+".join(map(re.escape, palabras)), base, re.I)):
            tramos.append([m.start(), m.end(), {etiqueta}])
    tramos.sort(key=lambda t: t[0])
    unidos = []
    for t in tramos:   # un mismo fragmento citado para A y para B queda como uno solo
        if unidos and t[0] < unidos[-1][1]:
            unidos[-1][1] = max(unidos[-1][1], t[1])
            unidos[-1][2] |= t[2]
        else:
            unidos.append(t)
    partes, pos = [], 0
    for ini, fin, etiquetas in unidos:
        quien = "A y B" if len(etiquetas) > 1 else next(iter(etiquetas))
        partes += [html.escape(texto[pos:ini]),
                   f'<mark style="background:{FONDO_MARCA[quien]};color:inherit;border-radius:3px;padding:0 2px" '
                   f'title="Citado para {quien}">{html.escape(texto[ini:fin])}<sup> {quien}</sup></mark>']
        pos = fin
    partes.append(html.escape(texto[pos:]))
    return (f'<div style="white-space:pre-wrap;font-size:0.92rem;line-height:1.55">{"".join(partes)}</div>',
            len(unidos))


def panel_perfiles():
    """Muestra en la barra lateral un desplegable por perfil: descripción, áreas, proyectos y responsables."""
    for k, p in perfiles().items():
        with st.sidebar.expander(f"Perfil {NOMBRE_PERFIL[k]}"):
            st.write(p["descripcion"])
            st.markdown("\n".join(f"- **{a}** {v['nombre']}: **{v['prioridad']}**" for a, v in p["areas"].items()))
            st.markdown("**Proyectos y responsables**\n" + "\n".join(
                f"- **{x['id']}** {x['nombre']} → {x['responsable']['correo']}" for x in p["proyectos"]))


def barra_lateral(args, cfg):
    """Arma la barra lateral: estado del LLM y de la cola, perfiles y umbrales de la decisión.

    Args:
        args: argumentos de la línea de comandos.
        cfg: configuración del agente (cargar_cfg).
    """
    st.sidebar.subheader("Estado de la demo")
    st.sidebar.caption(f"Agente {cfg['version']}, con un LLM local de ≤ 8B ({cfg.get('modelo', '')}). ISIS-4221, Uniandes.")
    estado, detalle = estado_llm(args.version, cfg["servidor"])
    if estado == "ok":
        st.sidebar.success(f"LLM listo: {detalle}", icon=":material/memory:")
    elif "no responde" in detalle:
        st.sidebar.warning("LLM apagado: la consulta funciona en modo «solo prompt».", icon=":material/memory:")
    else:
        st.sidebar.warning(detalle, icon=":material/memory:")
    cola = cola_activa()
    if cola:
        st.sidebar.error(f"La cola de corridas está activa ({cola}): no evalúe ni inicie la demo en vivo hasta que "
                         "termine o se pare con scripts/corrida/parar.ps1.", icon=":material/warning:")
    st.sidebar.caption(f"Servidor del LLM: {cfg['servidor']}")
    panel_perfiles()
    u = umbrales(cfg["version"])
    with st.sidebar.expander("Umbrales de la decisión"):
        if u:
            st.markdown("Calibrados en dev (umbrales/e4_" + cfg["version"] + ".json), sobre la probabilidad calibrada p:\n"
                        + "\n".join(f"- **{k}**: descartar si p ≤ {u[k]['t_bajo']:.2f}; aceptar si p ≥ {u[k]['t_alto']:.2f}; "
                                    "si no, escalar" for k in pf.PERFILES if k in u))
        else:
            st.markdown("No hay umbrales calibrados: se usan los provisionales de config/agente.yaml.")


# ---------- Pestaña: consulta ----------

@st.cache_data(show_spinner=False)
def lista_urls():
    """Lee los ejemplos de demo/urls_demo.csv (en caché).

    Returns:
        pd.DataFrame: un ejemplo por fila, con su enlace, su copia local y lo esperado; vacío si no está el archivo.
    """
    return pd.read_csv(URLS, dtype=str, keep_default_na=False) if URLS.exists() else pd.DataFrame()


def leer_entrada(origen, entrada, tipo, titulo, fecha):
    """El documento como lo arma vigilancia.consulta.leer_fuente.

    Un archivo subido se lee de memoria, con su nombre y sus bytes (no se escribe nada en disco).

    Args:
        origen: "Archivo" para un archivo subido; con otro valor, entrada es un enlace o una ruta local.
        entrada: el archivo subido (de st.file_uploader), el enlace o la ruta.
        tipo: clase del documento (consulta.TIPOS; "auto" para deducirla).
        titulo: título dado a mano; vacío para tomar el del documento.
        fecha: fecha de publicación (AAAA-MM-DD); vacía si no se da.

    Returns:
        tuple: (doc, avisos de la lectura como texto; "" si no hubo).

    Raises:
        consulta.FuenteIlegible: si no se puede leer la fuente.
    """
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        if origen == "Archivo":
            doc = consulta.leer_fuente(entrada.name, tipo, titulo or None, fecha or None, datos=entrada.getvalue())
        else:
            doc = consulta.leer_fuente(entrada, tipo, titulo or None, fecha or None)
    return doc, salida.getvalue().strip()


def consultas_anteriores(registro):
    """Las consultas ya evaluadas, de la más reciente a la más vieja.

    Cada una son las líneas seguidas del mismo documento con la misma fecha_consulta, una por perfil
    (consulta.evaluar_documento les pone la misma y consulta.registrar las escribe juntas).

    Args:
        registro: el JSONL de las consultas evaluadas.

    Returns:
        list[list[dict]]: por consulta, sus salidas (una por perfil).
    """
    grupos = []
    for f in leer_jsonl(registro):
        clave = (f.get("doc_id"), f.get("fecha_consulta"))
        if grupos and (grupos[-1][-1].get("doc_id"), grupos[-1][-1].get("fecha_consulta")) == clave and \
                f.get("perfil") not in {x.get("perfil") for x in grupos[-1]}:
            grupos[-1].append(f)
        else:
            grupos.append([f])
    return grupos[::-1]


def tarjeta_perfil(s, p, doc, u):
    """Muestra las seis salidas del agente para un perfil y, si acepta o escala, la vista previa del correo.

    Args:
        s: salida del agente para ese perfil (de consulta.evaluar_documento o del registro).
        p: datos del perfil.
        doc: el documento consultado.
        u: umbrales calibrados (umbrales()); None si no hay.
    """
    k = s["perfil"]
    st.markdown(f"#### Perfil {NOMBRE_PERFIL[k]}")
    insignia(s["decision"])
    c1, c2 = st.columns(2)
    c1.metric("Relevancia", f"{s['relevancia']} de 5", help="La nota que escribió el modelo (1 a 5; relevante = 4 o 5).")
    ayuda = (f"Probabilidad de relevante, calibrada en dev. Descartar si p ≤ {u[k]['t_bajo']:.2f}, aceptar si "
             f"p ≥ {u[k]['t_alto']:.2f}; si no, escalar." if u and k in u else "Probabilidad de relevante (sin calibrar).")
    c2.metric("Probabilidad calibrada", f"{s['p_cal']:.2f}", help=ayuda)
    st.caption(f"Nota esperada {s['score']:.2f} · P(4)+P(5) = {s['p_relevante']:.2f} (de los logprobs del dígito)")
    areas = [f"**{a}** {p['areas'][a]['nombre']} ({p['areas'][a]['prioridad']})" for a in s["areas"] if a in p["areas"]]
    proyectos = {x["id"]: x for x in p["proyectos"]}
    st.markdown("**Áreas** (prioridad para este perfil): " + ("; ".join(areas) or "—"))
    st.markdown("**Proyectos:** " + ("; ".join(f"**{x}** {proyectos[x]['nombre']}" for x in s["proyectos"]
                                               if x in proyectos) or "—"))
    st.markdown(f"**Tipo de hallazgo:** {tipos_hallazgo().get(s['tipo'], s['tipo'] or '—')}")
    st.markdown("**Justificación**")
    st.markdown(f"> {s['razon']}")
    st.markdown("**Fragmentos** (solo los que aparecen literalmente en el documento)")
    if s["fragmentos"]:
        st.markdown("\n".join(f"- «{f}»" for f in s["fragmentos"]))
    else:
        st.caption(f"Ninguno de los {s['fragmentos_generados']} que citó aparece literalmente en el documento.")
    if s["decision"] in ("aceptar", "escalar"):
        with st.expander("Notificación al responsable (vista previa)", expanded=True):
            vista_previa_correo(s, p, doc)
    else:
        st.caption("Descartado: no se notifica a nadie.")


def mostrar_resultado(r, u):
    """Muestra una consulta: el documento, si la decisión cambia entre A y B y una tarjeta por perfil.

    Al final va lo que leyó el agente, con los fragmentos citados resaltados; una consulta anterior no lo trae, porque
    el registro no guarda el texto.

    Args:
        r: la consulta de st.session_state["consulta"]: doc, salidas, segundos, registro y, si es de antes, anterior.
        u: umbrales calibrados; None si no hay.
    """
    doc, salidas = r["doc"], r["salidas"]
    st.markdown(f"### {doc['titulo']}")
    detalle = [f"Clase {doc['clase']}", f"{miles(doc['palabras'])} palabras" if doc.get("palabras") else None,
               f"fuente: {doc['url']}", f"{r['segundos']:.0f} s" if r.get("segundos") else None,
               f"agente {salidas[0].get('version', '—')} ({salidas[0].get('modelo') or '—'})",
               f"consulta registrada el {r['anterior']}" if r.get("anterior") else None]
    st.caption(" · ".join(x for x in detalle if x))
    dec = {s["perfil"]: s["decision"] for s in salidas}
    if len(dec) == 2:
        if dec["A"] != dec["B"]:
            st.success(f"La decisión cambia con el perfil: A → {dec['A']}, B → {dec['B']}. Es lo que mide PI2.",
                       icon=":material/swap_horiz:")
        else:
            st.info(f"Misma decisión para los dos perfiles: {dec['A']}.", icon=":material/drag_handle:")
    columnas = st.columns(len(salidas), gap="medium")
    for col, s in zip(columnas, salidas):
        with col, st.container(border=True):
            tarjeta_perfil(s, perfiles()[s["perfil"]], doc, u)
    if doc.get("recorte"):   # una consulta anterior no guarda el texto
        marcas = [(f, s["perfil"]) for s in salidas for f in s["fragmentos"]]
        cuerpo, n = resaltar(doc["recorte"], marcas)
        with st.expander(f"Lo que leyó el agente, con los fragmentos resaltados ({n})"):
            st.caption("En normativa, el encabezado y la parte resolutiva; en lo demás, el comienzo (agente.recortar). "
                       "Un fragmento que no se ve aquí puede venir del título o del resto del documento.")
            with st.container(height=420):
                st.html(cuerpo)
    if r.get("registro"):
        ruta = Path(r["registro"])
        st.caption(f"Registrado en {ruta.relative_to(RAIZ).as_posix() if ruta.is_relative_to(RAIZ) else ruta}")


def mostrar_prompts(texto):
    """Muestra la salida de consulta.mostrar_prompts, separada por paso.

    Cada paso va en un desplegable; si no encuentra los separadores «--- … ---», la muestra entera.

    Args:
        texto: lo que imprimió consulta.mostrar_prompts.
    """
    partes = re.split(r"^--- (.+?) ---$", texto, flags=re.M)
    if len(partes) < 3:
        st.code(texto, language=None, wrap_lines=True)
        return
    for titulo, cuerpo in zip(partes[1::2], partes[2::2]):
        with st.expander(titulo):
            st.code(cuerpo.strip(), language=None, wrap_lines=True)


def pestaña_consulta(args, cfg):
    """Pestaña «Consulta»: un ejemplo, un enlace o un archivo, evaluado por el agente para los perfiles elegidos.

    También puede mostrar solo el prompt, sin llamar al LLM, y las consultas anteriores del registro sin volver a
    evaluarlas.

    Args:
        args: argumentos de la línea de comandos.
        cfg: configuración del agente.
    """
    st.subheader("Consulta bajo demanda")
    st.caption("El agente lee solo lo que se le entrega, un archivo o un enlace, sin explorar nada más. Para cada perfil da "
               "seis salidas: relevancia, áreas, proyectos, tipo de hallazgo, justificación con fragmentos literales y "
               "decisión (aceptar, escalar o descartar).")
    estado, detalle = estado_llm(args.version, cfg["servidor"])
    if estado != "ok":
        st.warning(f"**El LLM no está listo.** {detalle}\n\nPara evaluar, levántelo en otra consola (nunca al tiempo con "
                   "la cola de scripts/corrida, porque la GPU no alcanza para los dos):\n\n"
                   "`python -m vigilancia.servidor_llm --modelo qwen3-8b`\n\nMientras tanto, «Solo prompt» muestra lo que "
                   "leería el modelo, sin llamarlo.", icon=":material/power_off:")
    urls = lista_urls()
    origen = st.segmented_control("Fuente", ["Ejemplo de la lista", "Enlace", "Archivo"], default="Ejemplo de la lista",
                                  required=True, key="origen")
    entrada, tipo_sugerido, original = None, "auto", None
    if origen == "Ejemplo de la lista":
        if urls.empty:
            st.info("No está demo/urls_demo.csv.")
        else:
            i = st.selectbox("Documento", urls.index, key="ejemplo", format_func=lambda i: (
                f"{urls.at[i, 'n']}. [{urls.at[i, 'fuente']}] {urls.at[i, 'titulo']} · esperado: {urls.at[i, 'esperado']}"))
            fila = urls.loc[i]
            with st.expander("Lo esperado y por qué (lo puso Claude, no es oro)"):
                st.markdown(f"**Esperado:** {fila['esperado']} · nota A {fila['nota_A']}, nota B {fila['nota_B']}"
                            + (f" · {fila['par']} de la lista" if fila["par"] else "") + f"\n\n{fila['por_que']}")
                st.caption(f"{fila['doc_id']} · {fila['fecha']} · demo/urls_demo.md")
            local = st.checkbox("Usar la copia local de la instantánea (sin internet)", key="local",
                                help="data/instantanea/doc/: la misma página, ya descargada. Sirve si el sitio no responde.")
            entrada = str(RAIZ / fila["copia_local"]) if local else fila["url"]
            original, tipo_sugerido = fila["url"], fila["tipo"]
            st.caption(f"Se leerá: {fila['copia_local'] if local else fila['url']}")
    elif origen == "Enlace":
        entrada = st.text_input("Enlace (http o https)", placeholder="https://www.cisa.gov/news-events/ics-advisories/…",
                                key="enlace").strip() or None
    else:
        entrada = st.file_uploader("Archivo PDF, HTML o TXT", type=["pdf", "html", "htm", "txt"], key="archivo")
    c1, c2 = st.columns([1, 2])
    elegidos = c1.pills("Perfiles", list(pf.PERFILES), selection_mode="multi", default=list(pf.PERFILES),
                        format_func=lambda k: f"Perfil {k}", key="perfiles")
    tipos = list(consulta.TIPOS)
    tipo = c2.selectbox("Clase de documento", tipos, index=tipos.index(tipo_sugerido) if tipo_sugerido in tipos else 0,
                        format_func=lambda t: vivo.TIPOS.get(t, t), key=f"tipo_{origen}_{tipo_sugerido}",
                        help="Cómo la lee el agente: la normativa por su encabezado y su parte resolutiva. «Deducir» "
                             "la saca del enlace y del texto.")
    with st.expander("Título y fecha (opcionales)"):
        titulo = st.text_input("Título", key="titulo")
        fecha = st.text_input("Fecha de publicación (AAAA-MM-DD)", key="fecha")
    b1, b2, b3 = st.columns([1.3, 1, 2.7])
    evaluar = b1.button("Evaluar con el agente", type="primary", icon=":material/play_arrow:", key="evaluar")
    solo_prompt = b2.button("Solo prompt", icon=":material/description:", key="solo_prompt",
                            help="Muestra lo que leería el modelo, sin llamar al LLM ni registrar nada.")
    b3.caption("Evaluar tarda ~15 s la ficha del documento y ~45 s por perfil (Qwen3-8B en este PC). "
               "No toque la página mientras evalúa.")
    anteriores = consultas_anteriores(args.consultas)
    if anteriores:
        with st.expander(f"Consultas anteriores ({len(anteriores)}, de {Path(args.consultas).name}): se muestran sin "
                         "volver a evaluar"):
            j = st.selectbox("Consulta", range(len(anteriores)), key="anterior", format_func=lambda j: (
                f"{(anteriores[j][0].get('fecha_consulta') or '')[:16].replace('T', ' ')} · "
                f"{str(anteriores[j][0].get('titulo', ''))[:80]} · "
                + ", ".join(f"{x['perfil']} {x['decision']}" for x in anteriores[j])))
            if st.button("Mostrar sin volver a evaluar", key="mostrar_anterior", icon=":material/history:"):
                g = anteriores[j]
                st.session_state.pop("prompt", None)
                st.session_state["consulta"] = {
                    "doc": {"titulo": g[0].get("titulo", ""), "clase": g[0].get("clase", "—"), "palabras": None,
                            "url": g[0].get("fuente_entregada", ""), "fecha": None, "recorte": None},
                    "salidas": [{"fragmentos_generados": len(s.get("fragmentos") or []), **s} for s in g],
                    "segundos": None, "registro": None,
                    "anterior": (g[0].get("fecha_consulta") or "")[:16].replace("T", " ") + " (UTC)"}

    if evaluar or solo_prompt:
        st.session_state.pop("consulta", None)
        st.session_state.pop("prompt", None)
        if not entrada:
            st.error("Falta la fuente: elija un ejemplo, pegue un enlace o suba un archivo.")
        elif not elegidos:
            st.error("Elija al menos un perfil.")
        else:
            p_elegidos = {k: perfiles()[k] for k in pf.PERFILES if k in elegidos}
            if solo_prompt:
                hacer_solo_prompt(origen, entrada, tipo, titulo, fecha, p_elegidos, cfg)
            else:
                hacer_consulta(args, origen, entrada, tipo, titulo, fecha, p_elegidos, cfg, original)
    if "consulta" in st.session_state:
        st.divider()
        mostrar_resultado(st.session_state["consulta"], umbrales(cfg["version"]))
    if "prompt" in st.session_state:
        st.divider()
        r = st.session_state["prompt"]
        st.markdown(f"### Prompts para «{r['titulo']}»")
        st.caption(f"Clase {r['clase']} · {miles(r['palabras'])} palabras. La ficha (paso 1) no ve el perfil; la nota (paso 2) "
                   "recibe la ficha como dato (aquí, una de ejemplo).")
        mostrar_prompts(r["texto"])


def hacer_solo_prompt(origen, entrada, tipo, titulo, fecha, p_elegidos, cfg):
    """Arma los prompts que leería el modelo, sin llamar al LLM ni registrar nada.

    Los deja en st.session_state["prompt"]; si la fuente no se puede leer, lo dice.

    Args:
        origen: de dónde viene la fuente ("Archivo", "Enlace" o "Ejemplo de la lista").
        entrada: el archivo subido, el enlace o la ruta de la copia local.
        tipo: clase del documento ("auto" para deducirla).
        titulo: título dado a mano; vacío si no se dio.
        fecha: fecha de publicación dada a mano; vacía si no se dio.
        p_elegidos: perfiles elegidos (perfil -> datos).
        cfg: configuración del agente.
    """
    try:
        doc, avisos = leer_entrada(origen, entrada, tipo, titulo, fecha)
    except consulta.FuenteIlegible as e:
        st.error(f"No se pudo leer la fuente: {e}. Si es un enlace, pruebe la copia local o suba el archivo.")
        return
    if avisos:
        st.warning(avisos)
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        consulta.mostrar_prompts(doc, p_elegidos, cfg)
    st.session_state["prompt"] = {"titulo": doc["titulo"], "clase": doc["fuente"], "palabras": len(doc["texto"].split()),
                                  "texto": salida.getvalue()}


def hacer_consulta(args, origen, entrada, tipo, titulo, fecha, p_elegidos, cfg, original):
    """Evalúa la fuente con el agente para los perfiles elegidos y registra la consulta.

    Antes mira, sin caché, que el LLM esté listo y que la cola no lo esté usando; si no, lo dice y no evalúa. El
    resultado queda en st.session_state["consulta"] y en el registro de consultas (consulta.registrar).

    Args:
        args: argumentos de la línea de comandos (versión y registro de consultas).
        origen: de dónde viene la fuente ("Archivo", "Enlace" o "Ejemplo de la lista").
        entrada: el archivo subido, el enlace o la ruta de la copia local.
        tipo: clase del documento ("auto" para deducirla).
        titulo: título dado a mano; vacío si no se dio.
        fecha: fecha de publicación dada a mano; vacía si no se dio.
        p_elegidos: perfiles elegidos (perfil -> datos).
        cfg: configuración del agente.
        original: enlace del ejemplo de la lista, si la fuente salió de ahí (si falla, se sugiere la copia local);
            None si no.
    """
    estado, detalle = estado_llm.__wrapped__(args.version, cfg["servidor"])   # sin caché: el estado de ahora
    if estado != "ok":
        st.error(f"{detalle}\n\nLevante el LLM en otra consola y vuelva a intentar, o use «Solo prompt».",
                 icon=":material/power_off:")
        return
    cola = cola_activa.__wrapped__()
    if cola:
        st.error(f"La cola de corridas está usando el LLM ({cola}). Evaluar ahora competiría con ella: espere a que termine "
                 "o párela con scripts/corrida/parar.ps1.", icon=":material/warning:")
        return
    try:
        doc, avisos = leer_entrada(origen, entrada, tipo, titulo, fecha)
    except consulta.FuenteIlegible as e:
        st.error(f"No se pudo leer la fuente: {e}." + (" Pruebe con «Usar la copia local de la instantánea»." if original
                                                       else ""))
        return
    if avisos:
        st.warning(avisos)
    u = umbrales(cfg["version"])
    t0 = time.time()
    with st.status(f"Evaluando «{doc['titulo'][:90]}» para {', '.join(p_elegidos)}…", expanded=True) as caja:
        st.write(f"Clase {doc['fuente']}, {miles(len(doc['texto'].split()))} palabras. Paso 1: la ficha del documento, sin "
                 "perfil. Paso 2: la nota de cada perfil, con la ficha como dato.")
        try:
            with requests.Session() as sesion:
                salidas = consulta.evaluar_documento(doc, p_elegidos, cfg, sesion, u)
        except (requests.RequestException, RuntimeError, ValueError, KeyError) as e:
            caja.update(label="La evaluación falló", state="error")
            st.error(f"El LLM no pudo terminar: {e}")
            return
        caja.update(label=f"Listo en {time.time() - t0:.0f} s", state="complete", expanded=False)
    registro = consulta.registrar(salidas, args.consultas)
    st.session_state["consulta"] = {
        "doc": {"titulo": doc["titulo"], "clase": doc["fuente"], "palabras": len(doc["texto"].split()), "url": doc["url"],
                "fecha": doc.get("fecha"), "recorte": agente.recortar(doc, cfg)},
        "salidas": salidas, "segundos": time.time() - t0, "registro": str(registro)}


# ---------- Pestaña: vigilancia en vivo ----------

COMANDOS_VIVO = """# Desde la raíz del repositorio, en PowerShell, con la cola de scripts/corrida parada
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 iniciar   # LLM, página y agente (cada 60 s); si la página está vacía, publica 6 del kit
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 reiniciar # archiva la corrida anterior y empieza de cero con los 6 precargados
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 subir     # sube los otros 6 del kit (-Todos: los 12)
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 estado    # qué decidió frente a lo esperado
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 parar     # apaga todo

# A mano, cada uno en su consola (lo mismo que iniciar)
python -m vigilancia.servidor_llm --modelo qwen3-8b
python -m vigilancia.vivo servidor
python -m vigilancia.vivo vigilar --intervalo 60 --presupuesto 20"""


def carpetas_vivo():
    """Carpetas de la vigilancia en vivo: data/vivo y las corridas archivadas (data/vivo_*), salvo el kit.

    Solo cuentan las que tienen hallazgos.jsonl, vistos.jsonl o el sitio.

    Returns:
        list[Path]: las carpetas, en orden alfabético.
    """
    return [d for d in sorted(DATOS.glob("vivo*")) if d.is_dir() and d != KIT and
            any((d / x).exists() for x in ("hallazgos.jsonl", "vistos.jsonl", "sitio"))]


def subir_a_vivo(url_vivo, nombre, datos, titulo="", fecha="", tipo="auto"):
    """Sube un documento con el formulario de la página local (lo guarda vigilancia.vivo).

    Args:
        url_vivo: dirección de la página local.
        nombre: nombre del archivo.
        datos: bytes del archivo.
        titulo: título (opcional).
        fecha: fecha de publicación, AAAA-MM-DD (opcional).
        tipo: clase del documento (vivo.TIPOS); "auto" para que la deduzca la página.

    Returns:
        tuple: (bien, mensaje). bien es True si la página respondió con la redirección de éxito (303), y el mensaje
        es el que ella devuelve; si no, el mensaje dice qué falló.
    """
    try:
        r = requests.post(urljoin(url_vivo, "subir"), files={"archivo": (nombre, datos)},
                          data={"titulo": titulo, "fecha": fecha, "tipo": tipo}, timeout=60, allow_redirects=False)
    except requests.RequestException as e:
        return False, f"La página no respondió: {e}"
    if r.status_code == 303:
        return True, parse_qs(urlparse(r.headers.get("Location", "")).query).get("mensaje", ["Publicado"])[0]
    texto = BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True)
    return False, f"{r.status_code}: {texto[:300]}"


def subida_desde_aqui(args):
    """Sube documentos a la página local desde la demo: uno o los 12 del kit (data/vivo_demo), u otro archivo.

    Va al mismo formulario de la página (subir_a_vivo). Si la página no está arriba, solo lo avisa.

    Args:
        args: argumentos de la línea de comandos (args.vivo es la dirección de la página).
    """
    with st.expander("Subir un documento desde aquí (va al mismo formulario de la página local)"):
        if not responde(args.vivo):
            st.info(f"La página {args.vivo} no está arriba: primero `demo_vivo.ps1 iniciar`.")
            return
        modo = st.segmented_control("Documento", ["Del kit (data/vivo_demo)", "Otro archivo"], default="Del kit (data/vivo_demo)",
                                    required=True, key="vivo_modo")
        if modo.startswith("Del kit"):
            ruta = KIT / "esperado.csv"
            if not ruta.exists():
                st.info("No está el kit en data/vivo_demo/.")
                return
            kit = pd.read_csv(ruta, dtype=str, keep_default_na=False, encoding="utf-8-sig")
            i = st.selectbox("Documento del kit", kit.index, key="vivo_kit",
                             format_func=lambda i: f"{kit.at[i, 'archivo']} · esperado: {kit.at[i, 'esperado']}")
            f = kit.loc[i]
            tipo = f["fuente"] if f["fuente"] in ("creg", "cno", "cisa") else "externo"   # como demo_vivo.ps1 subir
            c1, c2 = st.columns(2)
            if c1.button("Subir este documento", key="vivo_subir_uno", icon=":material/upload:"):
                ok, msg = subir_a_vivo(args.vivo, f["archivo"], (KIT / "documentos" / f["archivo"]).read_bytes(),
                                       f["titulo"], f["fecha"], tipo)
                (st.success if ok else st.error)(msg)
            if c2.button("Subir los 12 del kit", key="vivo_subir_todos", icon=":material/upload_file:"):
                for _, f in kit.iterrows():
                    tipo = f["fuente"] if f["fuente"] in ("creg", "cno", "cisa") else "externo"
                    ok, msg = subir_a_vivo(args.vivo, f["archivo"], (KIT / "documentos" / f["archivo"]).read_bytes(),
                                           f["titulo"], f["fecha"], tipo)
                    (st.success if ok else st.error)(f"{f['archivo']}: {msg}")
        else:
            archivo = st.file_uploader("Archivo PDF, HTML o TXT", type=["pdf", "html", "htm", "txt"], key="vivo_archivo")
            titulo = st.text_input("Título (opcional)", key="vivo_titulo")
            fecha = st.text_input("Fecha de publicación (AAAA-MM-DD, opcional)", key="vivo_fecha")
            tipo = st.selectbox("Clase", list(vivo.TIPOS), format_func=vivo.TIPOS.get, key="vivo_tipo")
            if st.button("Subir", key="vivo_subir", icon=":material/upload:", disabled=archivo is None):
                ok, msg = subir_a_vivo(args.vivo, archivo.name, archivo.getvalue(), titulo, fecha, tipo)
                (st.success if ok else st.error)(msg)


def clave_titulo(titulo):
    """Clave para emparejar un título de la página con el del kit: su comienzo, con los espacios normalizados.

    Args:
        titulo: título del documento (puede venir vacío).

    Returns:
        str: los primeros 80 caracteres.
    """
    # La página recorta el título a 300 caracteres: se compara por el comienzo (como scripts/demo/comparar.py)
    return " ".join(str(titulo or "").split())[:80]


def estado_vivo(directorio, args):
    """Muestra lo que hay en una carpeta de la vigilancia en vivo, solo leyendo.

    Las cifras y el último ciclo, la decisión por documento y perfil frente a lo esperado, las notificaciones, el buzón
    local y los ciclos del agente.

    Args:
        directorio: carpeta de la vigilancia en vivo (data/vivo o una archivada).
        args: argumentos de la línea de comandos (aquí no se usan).
    """
    docs = leer_jsonl(directorio / "sitio" / "docs.jsonl")
    ciclos = leer_jsonl(directorio / "ciclos.jsonl")
    vistos = leer_jsonl(directorio / "vistos.jsonl")
    hallazgos = leer_jsonl(directorio / "hallazgos.jsonl")
    correos = sorted((directorio / "buzon").glob("*.eml"), key=lambda p: p.stat().st_mtime, reverse=True) \
        if (directorio / "buzon").exists() else []
    ultimo = ciclos[-1] if ciclos else None
    c = st.columns(4)
    c[0].metric("Documentos publicados", len(docs))
    c[1].metric("Ciclos del agente", max((x["ciclo"] for x in ciclos), default=0))
    c[2].metric("Notificaciones", len(hallazgos))
    c[3].metric("Correos en el buzón", len(correos))
    if ultimo:
        minutos = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(ultimo["inicio_utc"])).total_seconds() / 60
        hace = (f"{minutos:.0f} min" if minutos < 120 else f"{minutos / 60:.0f} h" if minutos < 2880
                else f"{minutos / 1440:.0f} días")
        st.caption(f"Último ciclo: {ultimo['ciclo']}, perfil {ultimo['perfil']}, empezó hace {hace}: "
                   f"{ultimo['nuevos']} nuevos, {ultimo['leidos']} leídos, {ultimo['filtrados']} filtrados por título, "
                   f"{ultimo['alertas']} alertas, {ultimo['paginas']} páginas. {ultimo['termino']}.")
    if not docs and not vistos:
        st.info("Todavía no hay documentos: súbalos en la página local o con `demo_vivo.ps1 subir`.")
        return

    # Decisión por documento y perfil: la última de vistos.jsonl (filtrado por título o evaluado), como comparar.py
    titulos = {d["doc_id"]: d["titulo"] for d in docs}
    p_de = {(h["doc_id"], h["perfil"]): h.get("p") for h in hallazgos}
    decision = {}
    for v in vistos:
        doc_id = v.get("doc_id") or str(v.get("url", "")).rsplit("/", 1)[-1].removesuffix(".html").replace("_", ":", 1)
        estado = v.get("decision") or ("filtrado por título" if v.get("estado") == "filtrado" else v.get("estado"))
        p = p_de.get((doc_id, v.get("perfil")))
        decision[(doc_id, v.get("perfil"))] = f"{estado}" + (f" (p = {p:.2f})" if p is not None else "")
    esperado = {}
    if (KIT / "esperado.csv").exists():
        kit = pd.read_csv(KIT / "esperado.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
        esperado = {clave_titulo(t): e for t, e in zip(kit["titulo"], kit["esperado"])}
    filas = [{"Publicado": d.get("subido_utc", "")[:16].replace("T", " "), "Documento": d["titulo"][:110],
              "Clase": d.get("clase", ""), "Esperado (Claude)": esperado.get(clave_titulo(d["titulo"]), ""),
              "Perfil A": decision.get((d["doc_id"], "A"), "pendiente"),
              "Perfil B": decision.get((d["doc_id"], "B"), "pendiente")} for d in docs]
    st.markdown("**Lo que decidió el agente con cada documento**")
    st.dataframe(pd.DataFrame(filas).iloc[::-1], hide_index=True)
    st.caption("«Filtrado por título»: el agente lo descartó sin abrirlo. «Esperado» sale de data/vivo_demo/esperado.csv "
               "(etiquetas de Claude, solo para la demo; no es oro).")

    izq, der = st.columns(2, gap="medium")
    with izq:
        st.markdown("**Notificaciones**")
        if not hallazgos:
            st.caption("Ninguna todavía.")
        for h in reversed(hallazgos):
            with st.expander(f"{h['perfil']} · {h['decision']} · {h['titulo'][:80]}"):
                insignia(h["decision"])
                st.markdown(f"**Para:** {h.get('responsable', '—')} (proyecto {h.get('proyecto_notificado', '—')}) · "
                            f"p = {h.get('p', 0):.2f} · ciclo {h.get('ciclo', '—')}  \n**Áreas:** "
                            f"{', '.join(h.get('areas', [])) or '—'} · **Tipo:** {h.get('tipo', '—')}")
                st.markdown(f"> {h.get('razon', '')}")
                if h.get("fragmentos"):
                    st.markdown("\n".join(f"- «{f}»" for f in h["fragmentos"]))
                if h.get("texto_incompleto"):
                    st.caption("El presupuesto de páginas no alcanzó para leerlo completo.")
    with der:
        st.markdown("**Buzón local** (los correos que «envió» el agente)")
        if not correos:
            st.caption("Vacío.")
        else:
            elegido = st.selectbox("Correo", correos, format_func=lambda p: p.name, key=f"correo_{directorio.name}")
            mostrar_correo(elegido.read_bytes(), alto=360)
    if ciclos:
        with st.expander("Ciclos del agente"):
            st.dataframe(pd.DataFrame(ciclos)[["ciclo", "perfil", "inicio_utc", "nuevos", "leidos", "filtrados", "alertas",
                                               "paginas", "minutos", "termino"]], hide_index=True)


def panel_correcciones(directorio, clave):
    """Una persona confirma o corrige una notificación.

    Registra con vigilancia.correcciones.registrar, que escribe <carpeta>/correcciones.csv; si se revisa dos veces,
    vale la última. Para corregir hay que cambiar algo: la decisión, el proyecto o el responsable.

    Args:
        directorio: carpeta con hallazgos.jsonl (la vigilancia en vivo o una simulación).
        clave: prefijo de los widgets y del aviso, para usar el panel en más de una pestaña.
    """
    if aviso := st.session_state.pop(f"aviso_{clave}", None):
        st.success(aviso)
    if not (directorio / "hallazgos.jsonl").exists():
        st.info("Todavía no hay notificaciones en esta carpeta.")
        return
    try:
        nots = correcciones.notificaciones(directorio)
    except SystemExit as e:
        st.info(str(e))
        return
    if not nots:
        st.info("Todavía no hay notificaciones en esta carpeta.")
        return
    cor = correcciones.leer(directorio)
    hechas = {tuple(x) for x in cor[correcciones.CLAVE].to_numpy()}
    st.markdown("\n".join(correcciones.tabla_resumen(nots, cor)))
    claves = list(nots)
    pendientes = [i for i, c in enumerate(claves) if c not in hechas]
    st.caption(f"{len(pendientes)} de {len(claves)} sin revisar.")
    i = st.selectbox("Notificación", range(len(claves)), index=pendientes[0] if pendientes else 0, key=f"cor_sel_{clave}",
                     format_func=lambda i: f"{'✓ ' if claves[i] in hechas else ''}{claves[i][0]} · perfil {claves[i][1]} · "
                                           f"{nots[claves[i]]['decision']} · {nots[claves[i]]['titulo'][:80]}")
    semana, k, doc_id = claves[i]
    h, p = nots[claves[i]], perfiles()[k]
    proy_agente, resp_agente = correcciones.proyecto_de(h), h.get("responsable", "")
    st.markdown(f"El agente decidió **{h['decision']}** y avisó a **{resp_agente or '—'}** (proyecto {proy_agente}).")
    proyectos = [x["id"] for x in p["proyectos"]] + ["ninguno"]
    correos = [x["responsable"]["correo"] for x in p["proyectos"]]
    with st.form(f"cor_form_{clave}_{i}"):
        persona = st.text_input("Quién revisa", value=st.session_state.get("persona", ""))
        accion = st.radio("¿Está bien la notificación?", ["Confirmar", "Corregir"], horizontal=True)
        c1, c2, c3 = st.columns(3)
        decision = c1.selectbox("Decisión correcta", correcciones.DECISIONES,
                                index=correcciones.DECISIONES.index(h["decision"]) if h["decision"] in correcciones.DECISIONES else 0)
        proyecto = c2.selectbox("Proyecto correcto", proyectos,
                                index=proyectos.index(proy_agente) if proy_agente in proyectos else len(proyectos) - 1)
        responsable = c3.selectbox("Responsable correcto", correos,
                                   index=correos.index(resp_agente) if resp_agente in correos else 0)
        nota = st.text_input("Nota (opcional)")
        enviado = st.form_submit_button("Registrar", type="primary")
    if enviado:
        st.session_state["persona"] = persona.strip()
        if not persona.strip():
            st.error("Escriba quién revisa.")
            return
        cambios = {"decision": decision if decision != h["decision"] else None,
                   "proyecto": proyecto if proyecto != proy_agente else None,
                   "responsable": responsable if responsable != resp_agente else None}
        confirma = accion == "Confirmar"
        if not confirma and not any(cambios.values()):
            st.error("No cambió nada: para dejarla como está, elija «Confirmar».")
            return
        if confirma:
            cambios = dict.fromkeys(cambios)
        ns = types.SimpleNamespace(dir=str(directorio), semana=semana, perfil=k, doc=doc_id, persona=persona.strip(),
                                   confirma=confirma, nota=nota.strip() or None, **cambios)
        salida = io.StringIO()
        try:
            with contextlib.redirect_stdout(salida):
                correcciones.registrar(ns)
        except SystemExit as e:
            st.error(str(e))
            return
        st.session_state[f"aviso_{clave}"] = salida.getvalue().strip()   # se muestra después de recargar el resumen
        st.rerun()


def pestaña_vivo(args, cfg):
    """Pestaña «Vigilancia en vivo»: cómo iniciar la demo, lo que ve y decide el agente y la revisión humana.

    Arriba, el estado de la página local, del LLM y de la cola. Lo de la carpeta elegida se puede refrescar solo
    cada 10 s.

    Args:
        args: argumentos de la línea de comandos.
        cfg: configuración del agente.
    """
    st.subheader("Vigilancia en vivo")
    st.caption("Se sube un documento a una página local; el agente, que corre cada cierto tiempo, lo detecta, lo lee, lo "
               "evalúa para cada perfil y, si acepta o escala, avisa al responsable con un correo en un buzón local. Es una "
               "demostración: no cambia ninguna métrica.")
    pagina = responde(args.vivo)
    estado, detalle = estado_llm(args.version, cfg["servidor"])
    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        st.markdown("**Página local**")
        st.badge("Arriba" if pagina else "Apagada", color="green" if pagina else "gray",
                 icon=":material/language:")
        st.link_button("Abrir la página para subir documentos", args.vivo, icon=":material/open_in_new:")
    with c2:
        st.markdown("**LLM**")
        st.badge(f"Listo: {detalle}" if estado == "ok" else "Apagado", color="green" if estado == "ok" else "gray",
                 icon=":material/memory:")
    with c3:
        st.markdown("**Cola de corridas**")
        cola = cola_activa()
        st.badge("Activa: no inicie la demo" if cola else ("Parada" if cola == "" else "No se sabe"),
                 color="red" if cola else "gray", icon=":material/queue:")
    with st.expander("Cómo iniciar y parar la demo", expanded=not pagina):
        st.code(COMANDOS_VIVO, language="powershell")
        st.caption("Necesita el LLM, así que no se corre junto con la cola de scripts/corrida. Para una demo limpia, con todo "
                   "apagado, archive antes la carpeta anterior: `Move-Item data\\vivo data\\vivo_<fecha>` (plan, §4.6). "
                   "La página solo escucha en 127.0.0.1 y el agente solo abre las fuentes de config/fuentes.yaml.")
    subida_desde_aqui(args)

    st.divider()
    carpetas = carpetas_vivo()
    if not carpetas:
        st.info("Todavía no hay datos de la vigilancia en vivo (data/vivo/).")
        return
    a, b = st.columns([2, 1])
    nombres = [d.name for d in carpetas]
    elegida = a.selectbox("Carpeta", nombres, index=nombres.index("vivo") if "vivo" in nombres else 0, key="vivo_dir",
                          help="data/vivo es la corrida actual; las demás son corridas archivadas (sirven de plan B).")
    refrescar = b.toggle("Refrescar cada 10 s", key="vivo_refrescar")
    directorio = DATOS / elegida

    @st.fragment(run_every=10 if refrescar else None)
    def ver_estado():
        """Muestra lo de la carpeta elegida; con «Refrescar cada 10 s», solo esta parte se vuelve a dibujar."""
        estado_vivo(directorio, args)
    ver_estado()

    st.divider()
    st.markdown("#### Confirmación o corrección humana")
    st.caption("Una persona confirma o corrige cada notificación (decisión, proyecto y responsable). Queda en "
               f"data/{elegida}/correcciones.csv y sirve para ajustar el perfil y los umbrales; no cambia ninguna métrica.")
    panel_correcciones(directorio, f"vivo_{elegida}")


# ---------- Pestaña: simulación ----------

@st.cache_data(show_spinner=False)
def cargar_sim(ruta, firma_):
    """Resumen, notificaciones y decisiones de una simulación (en caché).

    Args:
        ruta: carpeta de la simulación.
        firma_: firma de sus JSONL (firma()); renueva la caché cuando la cola escribe.

    Returns:
        dict: tres DataFrames: «resumen» (resumen.jsonl), «hallazgos» (hallazgos.jsonl) y «evaluaciones» (los
        <perfil>_<semana>.jsonl, sin los .filtros ni los .plan).
    """
    ruta = Path(ruta)
    res = pd.DataFrame(leer_jsonl(ruta / "resumen.jsonl"))
    hall = pd.DataFrame(leer_jsonl(ruta / "hallazgos.jsonl"))
    filas = []
    for k in pf.PERFILES:   # como vigilancia.nivel2.evaluaciones: <perfil>_<semana>.jsonl
        for r in sorted(ruta.glob(f"{k}_*.jsonl")):
            if not r.name.endswith((".filtros.jsonl", ".plan.jsonl")):
                filas += [{**x, "perfil": k} for x in leer_jsonl(r)]
    return {"resumen": res, "hallazgos": hall, "evaluaciones": pd.DataFrame(filas)}


def grafica_semanal(res, campo, titulo):
    """Barras agrupadas por semana, un color por perfil (A azul, B naranja), con tooltip.

    El tooltip trae también páginas, leídos, alertas y por qué terminó la semana, si están. La tabla de datos va
    aparte, en «Datos por semana».

    Args:
        res: resumen de la simulación, una fila por semana y perfil.
        campo: columna que se grafica (p. ej., alertas o paginas).
        titulo: título del eje y del tooltip.
    """
    extras = [c for c in ("paginas", "leidos", "alertas", "termino") if c in res and c != campo]
    d = res[["semana", "perfil", campo] + extras].copy()
    d["S"] = d["semana"].str.replace(r"^\d{4}-", "", regex=True)
    col = colores()
    grafica = alt.Chart(d).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X("S:N", title="Semana", sort=sorted(d["S"].unique()), axis=alt.Axis(labelAngle=0),
                scale=alt.Scale(paddingInner=0.25)),
        xOffset=alt.XOffset("perfil:N", scale=alt.Scale(paddingInner=0.12)),
        y=alt.Y(f"{campo}:Q", title=titulo, axis=alt.Axis(tickMinStep=1)),
        color=alt.Color("perfil:N", title="Perfil", scale=alt.Scale(domain=["A", "B"], range=[col["A"], col["B"]]),
                        legend=alt.Legend(orient="top", labelExpr="datum.label == 'A' ? 'A · redes' : 'B · plantas'")),
        tooltip=[alt.Tooltip("semana:N", title="Semana"), alt.Tooltip("perfil:N", title="Perfil"),
                 alt.Tooltip(f"{campo}:Q", title=titulo)] + [alt.Tooltip(c, title=c) for c in extras],
    ).properties(height=230)
    st.altair_chart(grafica, width="stretch")


def resumen_recorrido(res):
    """Totales por perfil de una simulación.

    Args:
        res: resumen de la simulación, una fila por semana y perfil.

    Returns:
        pd.DataFrame: una fila por perfil: semanas, páginas, leídos, alertas, alertas por semana y páginas por alerta
        (None si no hubo alertas).
    """
    filas = []
    for k in pf.PERFILES:
        r = res[res["perfil"] == k]
        if r.empty:
            continue
        filas.append({"Perfil": k, "Semanas": len(r), "Páginas": int(r["paginas"].sum()), "Leídos": int(r["leidos"].sum()),
                      "Alertas": int(r["alertas"].sum()), "Alertas por semana": round(r["alertas"].mean(), 1),
                      "Páginas por alerta": round(r["paginas"].sum() / r["alertas"].sum(), 1) if r["alertas"].sum() else None})
    return pd.DataFrame(filas)


def comparar_recorridos(datos):
    """Los dos recorridos en las semanas que ya tienen los dos, por perfil, y qué documentos notificó cada uno.

    Args:
        datos: lo que devuelve cargar_sim para cada recorrido, con las claves «agente» y «fijo».

    Returns:
        tuple: dos DataFrames: los totales por perfil y recorrido, y cuántos documentos notificaron los dos, solo el
        agente o solo el fijo.
    """
    ra, rf = datos["agente"]["resumen"], datos["fijo"]["resumen"]
    filas, solapes = [], []
    for k in pf.PERFILES:
        a, f = ra[ra["perfil"] == k], rf[rf["perfil"] == k]
        comunes = sorted(set(a["semana"]) & set(f["semana"]))
        if not comunes:
            continue
        for nombre, r in (("agente", a), ("fijo", f)):
            r = r[r["semana"].isin(comunes)]
            filas.append({"Perfil": k, "Recorrido": SIMULACIONES[nombre][1], "Semanas comunes": len(comunes),
                          "Páginas": int(r["paginas"].sum()), "Leídos": int(r["leidos"].sum()),
                          "Alertas": int(r["alertas"].sum()),
                          "Páginas por alerta": round(r["paginas"].sum() / r["alertas"].sum(), 1) if r["alertas"].sum() else None})
        notif = {}
        for nombre in ("agente", "fijo"):
            h = datos[nombre]["hallazgos"]
            notif[nombre] = set(h.loc[(h["perfil"] == k) & h["semana"].isin(comunes), "doc_id"]) if len(h) else set()
        solapes.append({"Perfil": k, "Notificados por los dos": len(notif["agente"] & notif["fijo"]),
                        "Solo el agente": len(notif["agente"] - notif["fijo"]),
                        "Solo el fijo": len(notif["fijo"] - notif["agente"])})
    return pd.DataFrame(filas), pd.DataFrame(solapes)


def metricas_nivel2(disponibles):
    """Muestra la tabla de vigilancia.nivel2 (solo lee).

    Con el pool del nivel 2 (data/nivel2/pool_consenso.csv), si ya está, trae exhaustividad y precisión.

    Args:
        disponibles: recorridos que ya tienen resumen («agente», «fijo» o los dos).
    """
    try:
        from vigilancia import nivel2
    except ImportError as e:
        st.caption(f"No se pudo cargar vigilancia.nivel2: {e}")
        return
    ruta_pool = DATOS / "nivel2" / "pool_consenso.csv"
    pool = None
    if ruta_pool.exists():   # como nivel2.metricas
        pool = pd.read_csv(ruta_pool, dtype={f"{c}_{k}": str for c in ("proyecto", "responsable") for k in pf.PERFILES},
                           keep_default_na=False, na_values={f"rel_{k}": [""] for k in pf.PERFILES})
    with contextlib.redirect_stdout(io.StringIO()):
        tabla, _ = nivel2.tabla_corridas([str(SIMULACIONES[n][0]) for n in disponibles], pool)
    st.markdown("\n".join(tabla))
    st.caption("De vigilancia.nivel2: " + ("con el pool del nivel 2 (data/nivel2/pool_consenso.csv)." if pool is not None
                                            else "todavía sin el pool del nivel 2, así que exhaustividad y precisión quedan en —."))


def detalle_semana(ruta, res, ocultar):
    """Muestra el plan del agente en una semana y lo que leyó, con su decisión.

    Args:
        ruta: carpeta de la simulación.
        res: resumen de la simulación.
        ocultar: si es True, la tabla deja por fuera los documentos de la muestra de 600 y de los 108.
    """
    c1, c2 = st.columns(2)
    semanas = sorted(res["semana"].unique())
    semana = c1.selectbox("Semana", semanas, key="sim_semana")
    k = c2.selectbox("Perfil", list(pf.PERFILES), format_func=lambda k: NOMBRE_PERFIL[k], key="sim_perfil")
    fila = res[(res["semana"] == semana) & (res["perfil"] == k)]
    if fila.empty:
        st.caption("Esa semana no está hecha para ese perfil.")
        return
    f = fila.iloc[-1]
    st.markdown(f"{int(f['paginas'])} páginas, {int(f['leidos'])} documentos leídos, {int(f['alertas'])} alertas."
                + (f" Terminó por: {f['termino']}." if isinstance(f.get("termino"), str) else ""))
    plan = leer_jsonl(ruta / f"{k}_{semana}.plan.jsonl")
    for x in plan:
        if x.get("tipo") == "plan":
            st.markdown(f"**Plan:** {' → '.join(x['fuentes'])}  \n*{x.get('pensamiento', '')}*")
        elif x.get("tipo") == "parada":
            st.markdown(f"- Tras **{x['tras']}**: {'sigue' if x.get('seguir') else '**se detiene**'}. "
                        f"*{x.get('pensamiento', '')}*")
    evals = leer_jsonl(ruta / f"{k}_{semana}.jsonl")
    if evals:
        titulos = titulos_corpus()
        muestra = ids_muestra() if ocultar else set()
        d = pd.DataFrame([{"Documento": titulos.get(e["doc_id"], e["doc_id"])[:110], "doc_id": e["doc_id"],
                           "Decisión": e.get("decision"), "p": round(e.get("p_cal") or 0, 2), "Tipo": e.get("tipo"),
                           "Proyectos": ", ".join(e.get("proyectos") or [])} for e in evals
                          if e["doc_id"] not in muestra])
        st.markdown("**Lo que leyó y decidió**")
        st.dataframe(d, hide_index=True)
        if ocultar and len(d) < len(evals):
            st.caption(f"{len(evals) - len(d)} ocultos: son de la muestra de 600 o de los 108.")


def pestaña_simulacion():
    """Pestaña «Simulación de 12 semanas» (nivel 2, PI3): los dos recorridos, lado a lado y comparados.

    Del recorrido elegido muestra una semana por dentro y las notificaciones, con su correo y su revisión humana. El
    detalle de los documentos de la muestra de 600 y de los 108 se puede ocultar.
    """
    st.subheader("Simulación de 12 semanas (nivel 2, PI3)")
    st.caption("El agente corre una vez por semana sobre la instantánea local (6 jul a 27 sep de 2026) y solo ve lo "
               "publicado hasta ese domingo, con un presupuesto de 40 páginas por semana y perfil. Si acepta o escala, "
               "notifica al responsable del proyecto. Dos recorridos: el del agente y uno fijo, de comparación.")
    st.warning("Aquí se ve lo que decidió el agente y por qué. Quien todavía vaya a calificar el pool o la fidelidad del "
               "nivel 2, o a hacer el consenso de test, no debe verla antes de terminar.", icon=":material/visibility_off:")
    ocultar = st.toggle("Ocultar el detalle de los documentos de la muestra de 600 y de los 108 sensibles", value=True,
                        key="sim_ocultar", help="Los conteos y las gráficas los incluyen; las tablas de detalle no.")
    datos, disponibles = {}, []
    for nombre, (ruta, titulo, _) in SIMULACIONES.items():
        datos[nombre] = cargar_sim(str(ruta), firma(ruta))
        if not datos[nombre]["resumen"].empty:
            disponibles.append(nombre)
    if not disponibles:
        st.info("Todavía no hay simulaciones. Se corren con la cola de scripts/corrida (CLAUDE.md, «Nivel 2»):\n\n"
                "`python -m vigilancia.simulacion --recorrido agente --version v3_qwen3 --desde 2026-07-06 --semanas 12`")
        return

    columnas = st.columns(2, gap="large")
    for col, (nombre, (ruta, titulo, que)) in zip(columnas, SIMULACIONES.items()):
        with col:
            st.markdown(f"#### {titulo}")
            st.caption(f"{que[0].upper()}{que[1:]}. Carpeta {ruta.relative_to(RAIZ).as_posix()}/.")
            res = datos[nombre]["resumen"]
            if res.empty:
                st.info("Todavía no está. Se corre con la cola de scripts/corrida:\n\n`python -m vigilancia.simulacion "
                        + ("--recorrido agente " if nombre == "agente" else "") + "--version v3_qwen3 --desde 2026-07-06 "
                        "--semanas 12`")
                continue
            hechas = res.groupby("perfil")["semana"].nunique()
            st.markdown(" · ".join(f"Perfil {k}: **{hechas.get(k, 0)} de 12** semanas" for k in pf.PERFILES)
                        + ("" if all(hechas.get(k, 0) >= 12 for k in pf.PERFILES) else " (en curso)"))
            grafica_semanal(res, "alertas", "Alertas")
            grafica_semanal(res, "paginas", "Páginas visitadas")
            with st.expander("Datos por semana"):
                columnas_res = [c for c in ("semana", "perfil", "paginas", "leidos", "alertas", "minutos", "plan", "revisadas",
                                            "termino") if c in res]
                st.dataframe(res[columnas_res], hide_index=True)
            st.dataframe(resumen_recorrido(res), hide_index=True)

    if len(disponibles) == 2:
        st.markdown("#### Comparación de los recorridos")
        tabla, solape = comparar_recorridos(datos)
        if tabla.empty:
            st.caption("Todavía no hay semanas hechas por los dos recorridos.")
        else:
            st.caption("Solo en las semanas que ya tienen los dos recorridos, para que la comparación sea justa.")
            st.dataframe(tabla, hide_index=True)
            st.dataframe(solape, hide_index=True)
    with st.expander("Métricas del nivel 2 (vigilancia.nivel2)"):
        metricas_nivel2(disponibles)

    st.divider()
    elegido = st.segmented_control("Recorrido", disponibles, format_func=lambda n: SIMULACIONES[n][1],
                                   default=disponibles[0], required=True, key="sim_recorrido")
    ruta = SIMULACIONES[elegido][0]
    res, hall = datos[elegido]["resumen"], datos[elegido]["hallazgos"]
    st.markdown("#### Una semana por dentro")
    detalle_semana(ruta, res, ocultar)

    st.markdown("#### Notificaciones")
    if hall.empty:
        st.caption("Ninguna todavía.")
    else:
        c1, c2, c3 = st.columns(3)
        perf = c1.multiselect("Perfil", list(pf.PERFILES), default=list(pf.PERFILES), key="sim_f_perfil")
        decs = c2.multiselect("Decisión", ["aceptar", "escalar"], default=["aceptar", "escalar"], key="sim_f_dec")
        semanas = c3.multiselect("Semana", sorted(hall["semana"].unique()), key="sim_f_semana",
                                 placeholder="Todas")
        h = hall[hall["perfil"].isin(perf) & hall["decision"].isin(decs)]
        if semanas:
            h = h[h["semana"].isin(semanas)]
        n_total = len(h)
        if ocultar:
            h = h[~h["doc_id"].isin(ids_muestra())]
        tabla = h.assign(p=h["p"].round(2), areas=h["areas"].map(lambda a: ", ".join(a or [])))
        columnas_h = [c for c in ("semana", "perfil", "decision", "p", "titulo", "fecha", "proyecto_notificado",
                                  "responsable", "tipo", "areas", "paginas_hasta_aqui") if c in tabla]
        st.dataframe(tabla[columnas_h], hide_index=True)
        if ocultar and len(h) < n_total:
            st.caption(f"{n_total - len(h)} ocultas: son de la muestra de 600 o de los 108.")
        if len(h):
            i = st.selectbox("Ver una notificación", h.index, key="sim_hallazgo",
                             format_func=lambda i: f"{h.at[i, 'semana']} · {h.at[i, 'perfil']} · {h.at[i, 'decision']} · "
                                                   f"{h.at[i, 'titulo'][:90]}")
            x = h.loc[i]
            izq, der = st.columns(2, gap="medium")
            with izq:
                insignia(x["decision"])
                st.markdown(f"**{x['titulo']}** ({x['fecha']})  \np = {x['p']:.2f} · para {x.get('responsable', '—')} "
                            f"(proyecto {x.get('proyecto_notificado', '—')}) · {x.get('paginas_hasta_aqui', '—')} páginas "
                            f"visitadas hasta aquí en esa semana")
                st.markdown(f"> {x['razon']}")
                if x.get("fragmentos"):
                    st.markdown("\n".join(f"- «{f}»" for f in x["fragmentos"]))
                st.caption(f"Copia en la instantánea: {x['url']} (abre si está arriba su servidor, puerto 8090).")
            with der:
                correo = ruta / "buzon" / f"{x['semana']}_{x['perfil']}_{x['doc_id'].replace(':', '_')}.eml"
                if correo.exists():
                    mostrar_correo(correo.read_bytes(), alto=380)
                else:
                    st.caption("No está su correo en el buzón.")
    with st.expander("Confirmación o corrección humana de estas notificaciones"):
        panel_correcciones(ruta, f"sim_{elegido}")


# ---------- Pestaña: resultados ----------

def bloques_md(texto):
    """Parte un markdown en títulos, tablas y párrafos, para mostrarlo con Streamlit.

    En las tablas, las columnas repetidas se renombran (Arrow no las admite) y se dejan por fuera las filas con otro
    número de columnas.

    Args:
        texto: el markdown (p. ej., el tablas.md de vigilancia.resultados).

    Returns:
        list[tuple]: [(tipo, valor)] con ("titulo", (nivel, texto)), ("tabla", DataFrame) o ("texto", str).
    """
    lineas, i, bloques, parrafo = texto.splitlines(), 0, [], []

    def cerrar():
        """Guarda el párrafo que se venía juntando como un bloque de texto (si no está vacío) y empieza otro."""
        if any(l.strip() for l in parrafo):
            bloques.append(("texto", "\n".join(parrafo).strip()))
        parrafo.clear()
    while i < len(lineas):
        l = lineas[i]
        if l.startswith("#"):
            cerrar()
            bloques.append(("titulo", (len(l) - len(l.lstrip("#")), l.lstrip("#").strip())))
            i += 1
        elif l.strip().startswith("|") and i + 1 < len(lineas) and re.match(r"^\s*\|?\s*:?-{3,}", lineas[i + 1]):
            cerrar()
            filas = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                filas.append([c.strip() for c in lineas[i].strip().strip("|").split("|")])
                i += 1
            cab, cuerpo = filas[0], [f for f in filas[2:] if len(f) == len(filas[0])]
            vistos = {}
            for j, c in enumerate(cab):   # columnas repetidas: una tabla de Arrow no las admite
                vistos[c] = vistos.get(c, 0) + 1
                cab[j] = c if vistos[c] == 1 else f"{c} ({vistos[c]})"
            bloques.append(("tabla", pd.DataFrame(cuerpo, columns=cab)))
        else:
            parrafo.append(l)
            i += 1
    cerrar()
    return bloques


def cifras_clave(bloques):
    """AUC-PR y F1 del agente por perfil (primera tabla de nivel 1) y su PI2 por decisión, si están.

    Args:
        bloques: lo que devuelve bloques_md.

    Returns:
        list[tuple]: (nombre, valor, detalle) de cada cifra, para st.metric; [] si no encuentra las tablas.
    """
    cifras = []
    for tipo, t in bloques:
        if tipo != "tabla" or "Enfoque" not in t:
            continue
        if "AUC-PR [IC 95 %]" in t and not cifras:
            for _, r in t[t["Enfoque"] == AGENTE].iterrows():
                cifras.append((f"AUC-PR, perfil {r['Perfil']}", r["AUC-PR [IC 95 %]"].split(" [")[0], r["AUC-PR [IC 95 %]"]))
                cifras.append((f"F1, perfil {r['Perfil']}", r["F1 [IC 95 %]"].split(" [")[0], r["F1 [IC 95 %]"]))
        if "Por decisión [IC 95 %]" in t:
            for _, r in t[t["Enfoque"] == AGENTE].iterrows():
                cifras.append(("PI2, por decisión", r["Por decisión [IC 95 %]"].split(" [")[0],
                               f"Sensibles en los que la decisión cambia en la dirección correcta entre A y B: "
                               f"{r['Por decisión [IC 95 %]']}, de {r['Sensibles']}."))
            break
    return cifras


def pestaña_resultados():
    """Pestaña «Resultados»: cifras clave del agente, figuras y tablas de vigilancia.resultados.

    Busca los tablas.md de reportes/ y abre primero el de test, si existe; si no, el de dev con el oro del consenso
    (o el primero que haya). Al final deja ver los otros reportes de reportes/.
    """
    st.subheader("Resultados")
    st.caption("Tablas y figuras de `python -m vigilancia.resultados` (solo lee los JSONL ya hechos y los oros; no usa el "
               "LLM ni la GPU).")
    conjuntos = sorted({p.parent for p in (RAIZ / "reportes").glob("**/tablas.md")}, key=lambda p: p.as_posix())
    hay_test = [c for c in conjuntos if c.name == "test"]
    if not hay_test:
        st.info("**Test todavía no está.** Se evalúa una sola vez, al final (plan de cierre, §4.4):\n\n"
                "`python -m vigilancia.resultados --incluir-test --oro-test anotaciones/oro.csv --ponderar`\n\n"
                "Cuando exista reportes/resultados/test/tablas.md (o cualquier reportes/…/test/), aparece aquí.",
                icon=":material/hourglass_empty:")
    if not conjuntos:
        st.info("Todavía no hay resultados en reportes/: se generan con `python -m vigilancia.resultados`.")
        return
    nombres = [c.relative_to(RAIZ).as_posix() for c in conjuntos]
    preferido = next((n for n in nombres if n.endswith("/test")), None) or \
        next((n for n in nombres if "devcons" in n), nombres[0])
    elegido = st.selectbox("Conjunto", nombres, index=nombres.index(preferido), key="res_conjunto",
                           help="dev = 180 documentos de dev con el oro del consenso; test = los de test, una sola vez.")
    carpeta = RAIZ / elegido
    bloques = bloques_md((carpeta / "tablas.md").read_text(encoding="utf-8"))
    cifras = cifras_clave(bloques)
    if cifras:
        st.markdown(f"**El agente ({AGENTE})**")
        cols = st.columns(len(cifras))
        for col, (nombre, valor, detalle) in zip(cols, cifras):
            col.metric(nombre, valor, help=detalle)
    figuras = sorted(carpeta.glob("*.png"))
    if figuras:
        st.markdown("#### Figuras")
        for par in [figuras[i:i + 2] for i in range(0, len(figuras), 2)]:
            for col, fig in zip(st.columns(2, gap="medium"), par):
                col.image(str(fig), caption=FIGURAS.get(fig.stem.split("_")[0], fig.stem), width="stretch")
    st.markdown("#### Tablas")
    for tipo, valor in bloques:
        if tipo == "titulo":
            nivel, texto = valor
            st.markdown(f"{'#' * min(6, nivel + 3)} {texto}")
        elif tipo == "tabla":
            st.dataframe(valor, hide_index=True)
        else:
            st.markdown(valor)
    otros = sorted((RAIZ / "reportes").glob("*.md"))
    if otros:
        with st.expander("Otros reportes (acuerdo entre anotadores, evaluación, calibración, robustez, nivel 2)"):
            r = st.selectbox("Reporte", otros, format_func=lambda p: p.name, key="res_otro")
            st.markdown(r.read_text(encoding="utf-8"))


# ---------- Página ----------

def main():
    """Arma la página: barra lateral, título y las cuatro pestañas, cada una dentro de seguro()."""
    args = argumentos()
    cfg = cargar_cfg(args.version, args.servidor)
    barra_lateral(args, cfg)
    st.title("Agente de vigilancia tecnológica")
    st.caption("Lee normativa (CREG, CNO), investigación (arXiv, OpenAlex, revistas) y avisos de ciberseguridad (CISA) y "
               "decide si son relevantes para una empresa de redes (perfil A) o un generador (perfil B).")
    # Cada pestaña corre solo cuando está abierta, y queda en el enlace (?pestana=Resultados), para abrirla directo
    pestañas = st.tabs(["Consulta", "Vigilancia en vivo", "Simulación de 12 semanas", "Resultados"], key="pestana",
                       on_change="rerun", bind="query-params")
    with pestañas[0]:
        if pestañas[0].open is not False:
            seguro(pestaña_consulta, args, cfg)
    with pestañas[1]:
        if pestañas[1].open is not False:
            seguro(pestaña_vivo, args, cfg)
    with pestañas[2]:
        if pestañas[2].open is not False:
            seguro(pestaña_simulacion)
    with pestañas[3]:
        if pestañas[3].open is not False:
            seguro(pestaña_resultados)


main()
