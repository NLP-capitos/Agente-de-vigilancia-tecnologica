"""Consulta bajo demanda real (propuesta, sección 1.2).

El usuario entrega una o varias fuentes, un archivo local (PDF, HTML o TXT) o un enlace, y el agente las lee y devuelve
su evaluación para los perfiles indicados. No explora nada más: abre solo lo que se le entrega, sin seguir enlaces,
buscar ni visitar índices.

Reutiliza vigilancia.agente sin cambiarlo: la misma lectura (`recortar`), la ficha sin perfil y la nota por perfil. Por
defecto corre la versión elegida (v3_qwen3, sin herramientas). Da las seis salidas de la propuesta:
  relevancia 1–5 · áreas · proyectos · tipo de hallazgo · justificación con fragmentos literales · decisión
La decisión usa los umbrales calibrados en dev (umbrales/e4_<versión>.json) o, si no existen, los provisionales. Solo
quedan los fragmentos que aparecen literalmente en el documento.

Clase de documento (--tipo). El agente lee distinto la normativa (encabezado y parte resolutiva) y los avisos, así que con
"auto" se deduce del enlace y del texto (clase_documento): creg, cno (acuerdos del Consejo Nacional de Operación) o cisa;
si no coincide con nada, es un documento "externo", que se lee como investigación.

Uso:    python -m vigilancia.consulta documento.pdf https://ejemplo.org/aviso.html --perfiles A,B
        python -m vigilancia.consulta norma.txt --tipo creg --titulo "Resolución CREG 101 de 2026" --fecha 2026-03-01
        python -m vigilancia.consulta documento.pdf --solo-prompt      # arma los prompts, sin llamar al LLM
Requiere el servidor del LLM (python -m vigilancia.servidor_llm --modelo qwen3-8b), salvo con --solo-prompt.
Salida: la evaluación en pantalla y una línea por fuente y perfil en data/consultas/consultas.jsonl (formato común de
predicción, más relevancia, razón, título, fuente entregada, probabilidad calibrada y fecha de la consulta, la misma para
todos los perfiles).

Desde otro programa (lo usa demo/app.py), los mismos tres pasos de main:
    doc = leer_fuente(nombre, datos=contenido)     # bytes de un archivo subido; o leer_fuente(ruta) o leer_fuente(enlace)
    salidas = evaluar_documento(doc, perfiles, cfg, sesion, umbrales)
    registrar(salidas)                             # agrega la consulta a data/consultas/consultas.jsonl
"""
import argparse
import datetime as dt
import hashlib
import io
import re
from pathlib import Path
from urllib.parse import urlparse

import requests
import trafilatura
from bs4 import BeautifulSoup
from pypdf import PdfReader

from vigilancia import agente
from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia import simulacion

VERSION = "v3_qwen3"                 # el agente elegido en dev (CLAUDE.md)
MAX_BYTES = 30 * 1024 * 1024         # un documento más grande no se lee
MIN_PALABRAS = 30                    # con menos, se avisa: casi seguro la extracción falló (p. ej., un PDF escaneado)
FICHA_DE_EJEMPLO = {"alcance": "(lo dirá la ficha)", "equipo": "(lo dirá la ficha)", "areas": ["(lo dirá la ficha)"],
                    "tipo": "(lo dirá la ficha)"}
TIPOS = ["auto", "creg", "cno", "cisa", "externo"]
REGISTRO = pf.RAIZ / "data" / "consultas" / "consultas.jsonl"   # las consultas evaluadas: una línea por perfil

# Para deducir la clase (clase_documento)
DOMINIOS = {"creg.gov.co": "creg", "cno.org.co": "cno", "cisa.gov": "cisa"}
META = re.compile(r"Fuente:\s*(\w+)\s*·\s*Fecha:")   # la línea de metadatos de nuestras páginas (ver texto_html)
CREG = re.compile(r"COMISI[OÓ]N\s+DE\s+REGULACI[OÓ]N\s+DE\s+ENERG[IÍ]A", re.I)
TITULO_CREG = re.compile(r"\s*(?:RESOLUCI[OÓ]N|CIRCULAR)\s+CREG\b", re.I)   # así empiezan los 3.074 títulos de la CREG
CNO = re.compile(r"CONSEJO\s+NACIONAL\s+DE\s+OPERACI[OÓ]N", re.I)
# Un acuerdo del CNO se titula "Acuerdo 2152 Por el cual…" (así empiezan los 281 del corpus) y su página o su PDF
# empiezan por "Acuerdo Número: 2152" o "ACUERDO No. 2152", a veces en una celda de tabla ("| Acuerdo 2152 |")
ACUERDO = re.compile(r"^[\s|]*ACUERDO\s+(?:CNO\s+)?(?:No\.?\s*|N[°º.]\s*|N[UÚ]MERO:?\s*)?\d{1,4}\b", re.I | re.M)
CISA = re.compile(r"\bICS(MA)?A?-\d{2}-\d{3}\b", re.I)


class FuenteIlegible(Exception):
    """La fuente no se pudo leer: formato no admitido, muy grande, enlace que no responde o sin texto extraíble."""
    pass


# ---------- Leer la fuente ----------

def texto_pdf(datos):
    """(título, texto, "") de un PDF con capa de texto. El título: el de sus metadatos o la primera línea.

    Args:
        datos: bytes del PDF.

    Returns:
        tuple: título, texto y "" (un PDF no trae línea de metadatos).

    Raises:
        FuenteIlegible: si pypdf no puede leer el archivo.
    """
    try:
        pdf = PdfReader(io.BytesIO(datos))
        texto = "\n".join(p.extract_text() or "" for p in pdf.pages)
        titulo = (pdf.metadata.title if pdf.metadata else None) or ""
    except Exception as e:   # pypdf lanza varias clases según el daño del archivo
        raise FuenteIlegible(f"no se pudo leer el PDF: {e}")
    return str(titulo).strip() or primera_linea(texto), texto, ""


def texto_html(datos):
    """(título, texto, encabezado) de una página: el contenido principal con trafilatura.

    Si trafilatura no encuentra nada, todo el texto. Las páginas de la instantánea y del sitio en vivo
    (vigilancia.instantanea y vigilancia.vivo) traen una línea de metadatos, <p class="meta">
    ("Fuente: cisa · Fecha: … · id: …"), que no es parte del documento: el modelo la citaba como fragmento y pasaba la
    verificación literal. Se saca antes de extraer el texto y se devuelve aparte (encabezado; "" si no hay), solo para
    deducir la clase. Las demás páginas se leen igual que antes.

    Args:
        datos: bytes de la página.

    Returns:
        tuple: título (el de <title> o la primera línea), texto y encabezado.
    """
    sopa = BeautifulSoup(datos, "html.parser")
    titulo = sopa.title.get_text(" ", strip=True) if sopa.title else ""
    html = datos.decode("utf-8", errors="replace")
    meta = sopa.select("p.meta")
    encabezado = "\n".join(m.get_text(" ", strip=True) for m in meta)
    if meta:
        for m in meta:
            m.decompose()
        html = str(sopa)
    texto = trafilatura.extract(html, include_comments=False)
    if not texto:
        for x in sopa(["script", "style", "noscript"]):
            x.decompose()
        texto = sopa.get_text("\n", strip=True)
    return titulo or primera_linea(texto), texto, encabezado


def texto_plano(datos):
    """(título, texto, "") de un TXT en UTF-8 o, si no lo es, en latin-1. El título es la primera línea.

    Args:
        datos: bytes del archivo.

    Returns:
        tuple: título, texto y "".
    """
    try:
        texto = datos.decode("utf-8")
    except UnicodeDecodeError:
        texto = datos.decode("latin-1")
    return primera_linea(texto), texto, ""


def primera_linea(texto):
    """La primera línea no vacía del texto, de 200 caracteres como mucho.

    Args:
        texto: el texto del documento.

    Returns:
        str: la línea, sin espacios a los lados; "" si el texto está vacío.
    """
    return next((l.strip()[:200] for l in texto.splitlines() if l.strip()), "")


LECTORES = {".pdf": texto_pdf, ".html": texto_html, ".htm": texto_html, ".txt": texto_plano}
TIPOS_MIME = {"application/pdf": ".pdf", "text/html": ".html", "application/xhtml+xml": ".html", "text/plain": ".txt"}


def extraer(datos, extension):
    """(título, texto, encabezado) según el formato.

    El encabezado solo lo traen nuestras páginas HTML (ver texto_html). También lo usa vigilancia.vivo con los
    documentos subidos.

    Args:
        datos: bytes del documento.
        extension: ".pdf", ".html", ".htm" o ".txt".

    Returns:
        tuple: título, texto y encabezado.

    Raises:
        FuenteIlegible: si el formato no se admite, si pasa de MAX_BYTES o si el PDF no se puede leer.
    """
    if extension not in LECTORES:
        raise FuenteIlegible(f"formato no admitido ({extension or 'sin extensión'}): solo PDF, HTML y TXT")
    if len(datos) > MAX_BYTES:
        raise FuenteIlegible(f"el documento pasa de {MAX_BYTES // 2**20} MB")
    return LECTORES[extension](datos)


def bajar(url):
    """Trae solo esa página (sigue redirecciones, ningún otro enlace).

    Args:
        url: enlace http o https.

    Returns:
        tuple: (bytes, extensión). La extensión sale del Content-Type o, si no se reconoce, del enlace.

    Raises:
        FuenteIlegible: si el enlace no es http(s), si no se puede traer o si pasa de MAX_BYTES.
    """
    if urlparse(url).scheme not in ("http", "https"):
        raise FuenteIlegible("el enlace debe ser http o https")
    try:
        r = requests.get(url, timeout=30, stream=True, headers={"User-Agent": "agente-vigilancia/1.0 (consulta bajo demanda)"})
        r.raise_for_status()
        datos = b""
        for trozo in r.iter_content(1024 * 256):
            datos += trozo
            if len(datos) > MAX_BYTES:
                raise FuenteIlegible(f"el documento pasa de {MAX_BYTES // 2**20} MB")
    except requests.RequestException as e:
        raise FuenteIlegible(f"no se pudo traer el enlace: {e}")
    mime = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
    return datos, TIPOS_MIME.get(mime) or Path(urlparse(url).path).suffix.lower()


def clase_documento(titulo, texto, url="", encabezado=""):
    """La clase que decide cómo se lee: creg, cno, cisa o externo.

    Se mira, en este orden:
      1. El dominio del enlace (creg.gov.co, cno.org.co, cisa.gov). Va antes que el texto porque un acuerdo del CNO suele
         citar a la Comisión de Regulación de Energía y Gas en los considerandos, y una resolución de la CREG al Consejo.
      2. La línea de metadatos de nuestras páginas (encabezado; ver texto_html), que no entra al texto pero dice la fuente:
         "Fuente: cno · Fecha: …". Las de investigación de la instantánea (arxiv, openalex, revistas) quedan en externo.
      3. Quién lo expide, por el título y las primeras líneas (cabeza): la CREG si el título empieza por "Resolución
         CREG" o "Circular CREG"; el CNO si es un acuerdo ("Acuerdo 2152 Por el cual…", "ACUERDO No. 2152") o si nombra
         al Consejo y no a la Comisión.
      4. Como antes: el nombre de la Comisión o del Consejo en los primeros 4.000 caracteres (inicio) y el id de un aviso
         de CISA ("ICSA-…").

    Args:
        titulo: título del documento.
        texto: texto extraído.
        url: el enlace, si la fuente fue un enlace; "" si fue un archivo.
        encabezado: la línea de metadatos de nuestras páginas (ver texto_html); "" si no hay.

    Returns:
        str: "creg", "cno", "cisa" o "externo".
    """
    dominio = (urlparse(url).hostname or "").lower()
    for d, clase in DOMINIOS.items():
        if dominio == d or dominio.endswith("." + d):
            return clase
    if m := META.search(encabezado):
        fuente = m.group(1).lower()
        return fuente if fuente in DOMINIOS.values() else "externo"
    cabeza = f"{titulo}\n{texto[:300]}"
    if TITULO_CREG.match(titulo):
        return "creg"
    if ACUERDO.search(cabeza) or (CNO.search(cabeza) and not CREG.search(cabeza)):
        return "cno"
    inicio = f"{encabezado}\n{titulo}\n{texto[:4000]}"
    if CREG.search(inicio):
        return "creg"
    if CNO.search(inicio):
        return "cno"
    if CISA.search(inicio):
        return "cisa"
    return "externo"


def leer_fuente(fuente, tipo="auto", titulo=None, fecha=None, datos=None):
    """El documento con las columnas que usa vigilancia.agente.

    Se arma a partir de una ruta local, un enlace o, con `datos`, los bytes de un archivo que ya está en memoria (lo que
    entrega st.file_uploader en demo/app.py). Con `datos`, `fuente` es solo el nombre del archivo: de él salen la
    extensión y el título si el documento no trae uno, y no se lee ni se escribe nada en disco. El doc_id sale del
    contenido, así que el mismo archivo da el mismo id por cualquier camino.

    Args:
        fuente: ruta local, enlace http(s) o, con `datos`, el nombre del archivo.
        tipo: clase del documento ("creg", "cno", "cisa" o "externo"); con "auto" se deduce (clase_documento).
        titulo: título que se le pone; si no se da, el del documento o el nombre del archivo.
        fecha: fecha de publicación, si se conoce.
        datos: bytes del archivo, si ya está en memoria.

    Returns:
        dict: doc_id ("consulta:" y 12 caracteres del SHA-256 del contenido), fuente (la clase), fecha, anio, titulo,
        resumen, texto y url.

    Raises:
        FuenteIlegible: si el archivo no existe, no se puede leer o no tiene texto (ver extraer y bajar).
    """
    es_enlace = datos is None and bool(re.match(r"^[a-z][a-z0-9+.-]+://", fuente, re.I))
    if datos is not None:
        datos, extension = bytes(datos), Path(fuente).suffix.lower()
    elif es_enlace:
        datos, extension = bajar(fuente)
    else:
        ruta = Path(fuente)
        if not ruta.is_file():
            raise FuenteIlegible(f"no existe el archivo {ruta}")
        datos, extension = ruta.read_bytes(), ruta.suffix.lower()
    leido_titulo, texto, encabezado = extraer(datos, extension)
    if not texto or not texto.strip():
        raise FuenteIlegible("no se pudo extraer texto (¿un PDF escaneado?)")
    if len(texto.split()) < MIN_PALABRAS:
        print(f"AVISO: {fuente} solo tiene {len(texto.split())} palabras: revise que el texto se haya extraído bien", flush=True)
    titulo = titulo or leido_titulo or Path(urlparse(fuente).path if es_enlace else fuente).name
    clase = clase_documento(titulo, texto, fuente if es_enlace else "", encabezado) if tipo == "auto" else tipo
    return {"doc_id": f"consulta:{hashlib.sha256(datos).hexdigest()[:12]}", "fuente": clase, "fecha": fecha, "anio": None,
            "titulo": titulo, "resumen": "", "texto": texto, "url": fuente}


# ---------- Evaluar ----------

def evaluar_documento(doc, perfiles, cfg, sesion, u):
    """Las seis salidas del documento para cada perfil.

    Una ficha sin perfil y una nota por perfil, como en vigilancia.agente. Todas llevan la misma fecha_consulta (cuándo
    empezó la consulta, en UTC): con el doc_id, identifica la consulta en el registro, aunque cada perfil tarde lo suyo.

    Args:
        doc: el documento de `leer_fuente`.
        perfiles: {letra: perfil cargado}.
        cfg: configuración de la versión del agente (agente.cargar_config).
        sesion: requests.Session para hablar con el LLM.
        u: umbrales calibrados en dev (simulacion.umbrales); None para usar los provisionales.

    Returns:
        list[dict]: una salida por perfil: el formato común de predicción más relevancia, razón, probabilidad
        calibrada (p_cal), título, fuente entregada, clase, versión, modelo y fecha de la consulta.

    Raises:
        RuntimeError: si el servidor del LLM falla o no responde solo con el JSON (ver agente.llamar).
    """
    fecha_consulta = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    ficha = agente.hacer_ficha(doc, cfg, sesion) if cfg.get("ficha_previa") else None
    salidas = []
    for k, p in perfiles.items():
        reg, log = agente.evaluar(doc, k, p, cfg, sesion, ficha)
        prob, decision = simulacion.decidir(reg, k, u, cfg)
        salidas.append({**reg, "decision": decision, "p_cal": prob, "relevancia": log["relevancia_generada"],
                        "razon": log["razon"], "fragmentos_generados": len(log["fragmentos_generados"]),
                        "titulo": doc["titulo"], "fuente_entregada": doc["url"], "clase": doc["fuente"],
                        "version": cfg["version"], "modelo": log.get("modelo"), "fecha_consulta": fecha_consulta})
    return salidas


def registrar(salidas, ruta=REGISTRO):
    """Agrega al registro las salidas de una consulta, una línea por perfil, y devuelve la ruta.

    Cada línea se baja a disco (prediccion.agregar) y, si una escritura anterior quedó cortada por un apagón,
    prediccion.reparar la quita antes de seguir. Lo usan main y demo/app.py, para que las dos escriban igual.

    Args:
        salidas: las de `evaluar_documento`.
        ruta: el registro; por defecto, data/consultas/consultas.jsonl.

    Returns:
        pathlib.Path: la ruta del registro.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    prediccion.reparar(ruta)
    with open(ruta, "a", encoding="utf-8") as f:
        for s in salidas:
            prediccion.agregar(f, s)
    return ruta


def mostrar(s):
    """Imprime las seis salidas de un perfil, para leerlas en la consola.

    Args:
        s: una salida de `evaluar_documento`.
    """
    frag = "\n".join(f"      «{f}»" for f in s["fragmentos"]) or "      (ninguno aparece literalmente en el documento)"
    print(f"  Perfil {s['perfil']}\n"
          f"    Relevancia: {s['relevancia']} de 5 (probabilidad de relevante {s['p_cal']:.2f})\n"
          f"    Decisión: {s['decision']}\n"
          f"    Áreas: {', '.join(s['areas']) or '—'}\n"
          f"    Proyectos: {', '.join(s['proyectos']) or '—'}\n"
          f"    Tipo de hallazgo: {s['tipo']}\n"
          f"    Justificación: {s['razon']}\n"
          f"    Fragmentos:\n{frag}", flush=True)


def mostrar_prompts(doc, perfiles, cfg):
    """Imprime los prompts de la ficha y de la nota de cada perfil, sin llamar al LLM (--solo-prompt).

    La nota se arma con una ficha de ejemplo (FICHA_DE_EJEMPLO), porque la de verdad la escribe el LLM.

    Args:
        doc: el documento de `leer_fuente`.
        perfiles: {letra: perfil cargado}.
        cfg: configuración de la versión del agente.
    """
    def uno(mensajes):
        """Une los mensajes del chat en un texto, con el rol de cada uno entre corchetes.

        Args:
            mensajes: los mensajes, cada uno con "role" y "content".

        Returns:
            str: los mensajes, uno tras otro.
        """
        return "\n".join(f"[{m['role']}]\n{m['content']}" for m in mensajes)
    print(f"--- Ficha (paso 1, sin perfil) ---\n{uno(agente.mensajes_ficha(doc, cfg))}\n")
    for k, p in perfiles.items():
        print(f"--- Nota para el perfil {k} (paso 2) ---\n{uno(agente.mensajes(doc, p, cfg, FICHA_DE_EJEMPLO))}\n")


def main():
    """Evalúa cada fuente de la línea de comandos, muestra las salidas y las agrega al registro.

    Una fuente ilegible se informa y se salta; las demás siguen.

    Raises:
        SystemExit: si --titulo o --fecha van con varias fuentes, si la versión no existe o el servidor no sirve su
            modelo (ver agente.verificar_modelo), o con código 1 si ninguna fuente se pudo leer.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("fuentes", nargs="+", help="rutas a archivos PDF, HTML o TXT, o enlaces http(s)")
    ap.add_argument("--perfiles", default="A,B")
    ap.add_argument("--version", default=VERSION, help="versión de config/agente.yaml")
    ap.add_argument("--tipo", choices=TIPOS, default="auto", help="clase de documento, si no se quiere deducir")
    ap.add_argument("--titulo", help="título del documento (si hay una sola fuente)")
    ap.add_argument("--fecha", help="fecha de publicación del documento (si hay una sola fuente)")
    ap.add_argument("--servidor", help="otro servidor del LLM (por defecto, el de config/agente.yaml)")
    ap.add_argument("--solo-prompt", action="store_true", help="imprime los prompts, sin llamar al LLM ni escribir nada")
    ap.add_argument("--out", default=str(REGISTRO), help="registro de las consultas evaluadas")
    args = ap.parse_args()
    if len(args.fuentes) > 1 and (args.titulo or args.fecha):
        raise SystemExit("--titulo y --fecha son para una sola fuente")

    cfg = agente.cargar_config(args.version)
    if args.servidor:
        cfg = {**cfg, "servidor": args.servidor}
    perfiles = {k: pf.cargar(k) for k in args.perfiles.split(",")}
    u = simulacion.umbrales(cfg["version"])
    print(f"Agente {cfg['version']}. Decisión con " + ("los umbrales calibrados en dev." if u else "los umbrales provisionales."), flush=True)
    if not args.solo_prompt:
        agente.verificar_modelo(cfg)
    out = Path(args.out)
    fallas = 0
    with requests.Session() as sesion:
        for fuente in args.fuentes:
            try:
                doc = leer_fuente(fuente, args.tipo, args.titulo, args.fecha)
            except FuenteIlegible as e:
                print(f"\n{fuente}: {e}", flush=True)
                fallas += 1
                continue
            print(f"\n{fuente}\n  {doc['titulo']} (clase {doc['fuente']}, {len(doc['texto'].split())} palabras)", flush=True)
            if args.solo_prompt:
                mostrar_prompts(doc, perfiles, cfg)
                continue
            salidas = evaluar_documento(doc, perfiles, cfg, sesion, u)
            for s in salidas:
                mostrar(s)
            registrar(salidas, out)
    if not args.solo_prompt and len(args.fuentes) > fallas:
        print(f"\nRegistrado en {out}", flush=True)
    if fallas == len(args.fuentes):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
