"""Vigilancia en vivo (plan vigente, paso 6b): una demostración de punta a punta, sin instantánea y sin evaluación cuantitativa.

No cambia ninguna métrica. Se sube un documento a una página local; el agente, que corre cada cierto tiempo, lo detecta, lo
evalúa y avisa al responsable.

Tres comandos:
  servidor  Una página nuestra, solo en 127.0.0.1: formulario para subir documentos (PDF, HTML, TXT) e índice por fecha, con la
            misma estructura de la instantánea (vigilancia.instantanea), así que el agente la explora con las mismas
            herramientas. Los documentos se muestran como texto escapado; el archivo original no se sirve. En los avisos
            (clase cisa), el índice de la semana muestra además el comienzo del texto (PALABRAS_INICIO palabras).
  vigilar   El agente cada --intervalo segundos, sobre las fuentes activas de config/fuentes.yaml. En cada ciclo y por perfil,
            con presupuesto de páginas: mira el índice, abre solo las semanas con documentos que no ha visto, filtra por
            título (en los avisos, con el comienzo que muestra el índice, sin abrir otra página: los documentos subidos no
            traen los metadatos de CISA que usa la simulación), lee lo elegido y lo evalúa (ficha y nota, como en
            vigilancia.agente), decide con los umbrales de dev y, si
            acepta o escala, escribe un correo .eml en el buzón local. Lo visto no se repite. Lo que no alcanzó a leer por el
            presupuesto queda para el ciclo siguiente.
  navegar   Demostración de navegación: desde la portada de una fuente, el LLM decide qué enlace abrir, si evalúa la página o
            si termina. Imprime cada paso. Solo ofrece enlaces de la lista blanca.

Límites en el código, no en el prompt:
  - Servidor: siempre en 127.0.0.1 (no hay opción para cambiarlo). Rechaza un encabezado Host que no sea local y un POST
    desde otro origen, y no admite otros formatos ni archivos de más de 30 MB.
  - Lista blanca: EntornoVivo solo abre URL de los servidores del registro, también al seguir una redirección.
  - Presupuesto: cada página cuenta, también cada parte de 600 palabras de un documento (vigilancia.herramientas).

Requiere el LLM (python -m vigilancia.servidor_llm --modelo qwen3-8b), que no se puede compartir con la cola de corridas.
Uso:    python -m vigilancia.vivo servidor [--puerto 8091]
        python -m vigilancia.vivo vigilar [--intervalo 300] [--veces 0] [--presupuesto 20] [--perfiles A,B]
        python -m vigilancia.vivo navegar --perfil A [--pasos 6] [--presupuesto 8]
Salidas, en data/vivo/ (--dir): sitio/ (documentos subidos), hallazgos.jsonl, vistos.jsonl, ciclos.jsonl y buzon/*.eml.
Las notificaciones se confirman o corrigen con: python -m vigilancia.correcciones registrar --dir data/vivo ...
Para parar: Ctrl+C, o el archivo predicciones/.parar entre un documento y otro (ver vigilancia.prediccion).
"""
import argparse
import datetime as dt
import email
import email.policy
import hashlib
import html
import re
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import requests
import yaml
from bs4 import BeautifulSoup

from vigilancia import agente
from vigilancia import consulta
from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia import simulacion
from vigilancia.herramientas import Entorno, FueraDeListaBlanca, SinPresupuesto
from vigilancia.instantanea import pagina, slug

HOST = "127.0.0.1"                                    # nunca otra dirección: es una página sin autenticación
PUERTO = 8091
SECCION = "subidos"
DIR = pf.RAIZ / "data" / "vivo"
FUENTES = pf.RAIZ / "config" / "fuentes.yaml"
VERSION = "v3_qwen3"
MAX_SUBIDA = consulta.MAX_BYTES
MAX_PARTES = 6                                        # partes de 600 palabras que se leen de un documento, si hay presupuesto
PALABRAS_INICIO = 60                                  # comienzo de un aviso que muestra el índice de la semana
MAX_TEXTO_NAVEGAR = 300                               # palabras de la página que ve el modelo al navegar
TIPOS = {"auto": "Deducir", "creg": "Normativa CREG", "cno": "Acuerdo CNO", "cisa": "Aviso de ciberseguridad (CISA)",
         "externo": "Otro (artículo, informe)"}


def ahora():
    """La hora actual en UTC.

    Returns:
        datetime.datetime: la hora, con zona horaria.
    """
    return dt.datetime.now(dt.timezone.utc)


# ---------- El sitio: documentos subidos ----------

class Sitio:
    """Los documentos subidos.

    docs.jsonl es el índice; los textos van aparte. Los archivos originales se guardan y no se sirven.
    """

    def __init__(self, directorio):
        """Prepara las carpetas del sitio (sitio/textos y sitio/originales) dentro de `directorio`.

        Args:
            directorio: la carpeta de los datos en vivo (--dir).
        """
        self.dir = Path(directorio) / "sitio"
        (self.dir / "textos").mkdir(parents=True, exist_ok=True)
        (self.dir / "originales").mkdir(exist_ok=True)
        self.ruta = self.dir / "docs.jsonl"

    def documentos(self):
        """Los documentos publicados, en el orden en que se subieron.

        Returns:
            list[dict]: las líneas de docs.jsonl; vacía si todavía no hay ninguno.
        """
        return prediccion.leer(self.ruta) if self.ruta.exists() else []

    def texto(self, doc_id):
        """El texto extraído de un documento subido.

        Args:
            doc_id: identificador del documento ("subido:<sha>").

        Returns:
            str: el texto.
        """
        return (self.dir / "textos" / f"{slug(doc_id)}.txt").read_text(encoding="utf-8")

    def subir(self, nombre, datos, titulo="", fecha="", tipo="auto"):
        """Guarda un documento nuevo. Si el mismo archivo ya estaba (mismo SHA-256), no lo guarda otra vez.

        Args:
            nombre: nombre del archivo subido; de él sale la extensión.
            datos: bytes del archivo.
            titulo: título; si no se da, el del documento o el nombre del archivo.
            fecha: fecha de publicación "AAAA-MM-DD"; si no se da, la de hoy.
            tipo: clase del documento (una de TIPOS); con "auto" se deduce.

        Returns:
            tuple: (doc, es_nuevo).

        Raises:
            consulta.FuenteIlegible: si no se puede leer, no tiene texto, la fecha no es válida o el tipo no existe.
        """
        extension = Path(nombre or "").suffix.lower()
        leido, texto, encabezado = consulta.extraer(datos, extension)   # una página nuestra subida: sin su línea de metadatos
        if not texto or not texto.strip():
            raise consulta.FuenteIlegible("no se pudo extraer texto (¿un PDF escaneado?)")
        fecha = fecha or ahora().date().isoformat()
        try:
            dt.date.fromisoformat(fecha)
        except ValueError:
            raise consulta.FuenteIlegible(f"la fecha {fecha!r} no es AAAA-MM-DD")
        if tipo not in TIPOS:
            raise consulta.FuenteIlegible(f"tipo desconocido: {tipo!r}")
        sha = hashlib.sha256(datos).hexdigest()[:12]
        doc_id = f"subido:{sha}"
        if any(d["doc_id"] == doc_id for d in self.documentos()):
            return next(d for d in self.documentos() if d["doc_id"] == doc_id), False
        titulo = (titulo or leido or Path(nombre).name)[:300]
        clase = consulta.clase_documento(titulo, texto, encabezado=encabezado) if tipo == "auto" else tipo
        doc = {"doc_id": doc_id, "titulo": titulo, "fecha": fecha, "clase": clase, "archivo": f"{sha}{extension}",
               "subido_utc": ahora().isoformat(timespec="seconds")}
        (self.dir / "originales" / doc["archivo"]).write_bytes(datos)
        (self.dir / "textos" / f"{slug(doc_id)}.txt").write_text(texto, encoding="utf-8")
        with open(self.ruta, "a", encoding="utf-8") as f:
            prediccion.agregar(f, doc)   # al final: es la línea que publica el documento
        return doc, True

    def por_semana(self):
        """Los documentos agrupados por la semana ISO de su fecha.

        Returns:
            dict: semana ("AAAA-Sss") -> lista de documentos.
        """
        semanas = {}
        for d in self.documentos():
            semanas.setdefault(simulacion.semana_iso(dt.date.fromisoformat(d["fecha"])), []).append(d)
        return semanas

    def inicio(self, doc):
        """Lo que el índice de la semana muestra después del título.

        En los avisos (clase cisa), el comienzo del texto, porque su título casi nunca dice qué es el equipo ni dónde
        se usa. En las demás clases, nada.

        Args:
            doc: el documento, como está en docs.jsonl.

        Returns:
            str: el HTML que va después del enlace; "" si no es un aviso.
        """
        if doc["clase"] != "cisa":
            return ""
        palabras = self.texto(doc["doc_id"]).split()
        texto = " ".join(palabras[:PALABRAS_INICIO]) + ("…" if len(palabras) > PALABRAS_INICIO else "")
        return f' · <span class="inicio">{html.escape(texto)}</span>'


FORMULARIO = """<form method="post" action="/subir" enctype="multipart/form-data">
<p><label>Archivo (PDF, HTML o TXT): <input type="file" name="archivo" required></label></p>
<p><label>Título (opcional): <input type="text" name="titulo" size="60"></label></p>
<p><label>Fecha de publicación (opcional): <input type="date" name="fecha"></label></p>
<p><label>Clase: <select name="tipo">{opciones}</select></label></p>
<p><button type="submit">Subir</button></p>
</form>"""


def portada(sitio, mensaje=""):
    """La portada del sitio: el formulario de subida y los últimos 20 documentos.

    Args:
        sitio: el Sitio.
        mensaje: aviso que se muestra arriba, como el resultado de la última subida.

    Returns:
        str: la página HTML.
    """
    opciones = "".join(f'<option value="{k}">{html.escape(v)}</option>' for k, v in TIPOS.items())
    docs = sorted(sitio.documentos(), key=lambda d: d["subido_utc"], reverse=True)[:20]
    filas = "".join(f'<li>{d["fecha"]} · <a href="/doc/{slug(d["doc_id"])}.html">{html.escape(d["titulo"])}</a></li>' for d in docs)
    aviso = f'<p role="status"><strong>{html.escape(mensaje)}</strong></p>' if mensaje else ""
    return pagina("Documentos para la vigilancia", f"""{aviso}<p>Lo que se suba aquí queda publicado en el
<a href="/{SECCION}/index.html">índice por fecha</a>, que el agente revisa cada cierto tiempo.</p>
{FORMULARIO.format(opciones=opciones)}<h2>Últimos documentos</h2><ul>{filas or "<li>Todavía no hay documentos.</li>"}</ul>""")


def campos_multipart(cuerpo, tipo_contenido):
    """{campo: (nombre de archivo o None, bytes)} de un formulario multipart/form-data, con la biblioteca estándar.

    Args:
        cuerpo: el cuerpo del POST.
        tipo_contenido: el encabezado Content-Type, con su boundary.

    Returns:
        dict: los campos del formulario.
    """
    m = email.message_from_bytes(b"Content-Type: " + tipo_contenido.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + cuerpo,
                                 policy=email.policy.HTTP)
    return {p.get_param("name", header="content-disposition"): (p.get_filename(), p.get_payload(decode=True) or b"")
            for p in m.iter_parts()}


def manejador(sitio, puerto):
    """Arma la clase que atiende las peticiones del sitio, con el sitio y los hosts locales ya fijados.

    Args:
        sitio: el Sitio.
        puerto: el puerto del servidor, para aceptar solo un Host local.

    Returns:
        type: la subclase de BaseHTTPRequestHandler.
    """
    locales = {f"{HOST}:{puerto}", f"localhost:{puerto}"}

    class Manejador(BaseHTTPRequestHandler):
        """Atiende la portada, los índices por semana, los documentos y la subida (POST /subir)."""

        def log_message(self, formato, *a):
            """Imprime cada petición en la consola, con la dirección del cliente.

            Args:
                formato: el formato del mensaje (el de BaseHTTPRequestHandler).
                *a: los valores del formato.
            """
            print(f"{self.address_string()} {formato % a}", flush=True)

        def enviar(self, cuerpo, codigo=HTTPStatus.OK):
            """Responde con una página HTML y cierra la conexión.

            Args:
                cuerpo: la página.
                codigo: el código HTTP.
            """
            b = cuerpo.encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(b)
            self.close_connection = True

        def error(self, codigo, mensaje):
            """Responde con una página de error, con un enlace a la portada.

            Args:
                codigo: el código HTTP.
                mensaje: lo que se le dice a quien hizo la petición.
            """
            self.enviar(pagina(f"Error {int(codigo)}", f"<p>{html.escape(mensaje)}</p><p><a href='/'>Volver</a></p>"), codigo)

        def host_valido(self):
            """Revisa que el encabezado Host sea local; si no lo es, responde 403.

            Returns:
                bool: True si se puede seguir con la petición.
            """
            if self.headers.get("Host") in locales:
                return True
            self.error(HTTPStatus.FORBIDDEN, "Esta página solo atiende en la dirección local.")
            return False

        def do_GET(self):
            """Sirve la portada, el índice de semanas, el índice de una semana o un documento (como texto escapado)."""
            if not self.host_valido():
                return
            u = urlparse(self.path)
            ruta = u.path
            if ruta in ("/", "/index.html"):
                self.enviar(portada(sitio, parse_qs(u.query).get("mensaje", [""])[0]))
            elif ruta == f"/{SECCION}/index.html":
                semanas = sitio.por_semana()
                items = "".join(f'<li><a href="{s}.html">{s}</a> ({len(semanas[s])})</li>' for s in sorted(semanas, reverse=True))
                self.enviar(pagina("Documentos subidos", f"<ul>{items}</ul>"))
            elif m := re.fullmatch(rf"/{SECCION}/(\d{{4}}-S\d{{2}})\.html", ruta):
                docs = sitio.por_semana().get(m.group(1))
                if docs is None:
                    return self.error(HTTPStatus.NOT_FOUND, "Esa semana no tiene documentos.")
                items = "".join(f'<li>{d["fecha"]} · <a href="../doc/{slug(d["doc_id"])}.html">{html.escape(d["titulo"])}</a>'
                                f'{sitio.inicio(d)}</li>' for d in sorted(docs, key=lambda d: d["fecha"]))
                self.enviar(pagina(f"Documentos subidos · semana {m.group(1)}", f"<ul>{items}</ul>"))
            elif m := re.fullmatch(r"/doc/([a-z0-9._-]+)\.html", ruta):
                doc = next((d for d in sitio.documentos() if slug(d["doc_id"]) == m.group(1)), None)
                if doc is None:
                    return self.error(HTTPStatus.NOT_FOUND, "No hay ese documento.")
                parrafos = "".join(f"<p>{html.escape(p)}</p>" for p in re.split(r"\n\s*\n", sitio.texto(doc["doc_id"])) if p.strip())
                meta = f'<p class="meta">Fuente: {doc["clase"]} · Fecha: {doc["fecha"]} · id: {doc["doc_id"]}</p>'
                self.enviar(pagina(doc["titulo"], meta + parrafos))
            else:
                self.error(HTTPStatus.NOT_FOUND, "No hay esa página.")

        def do_POST(self):
            """Recibe la subida de un documento (POST /subir) y redirige a la portada con el resultado.

            Rechaza un Host o un Origin que no sean locales, otra ruta, un cuerpo de más de MAX_SUBIDA (con 1 MB de
            margen) y lo que no sea multipart/form-data.
            """
            if not self.host_valido():
                return
            origen = self.headers.get("Origin")
            if origen and urlparse(origen).netloc not in locales:
                return self.error(HTTPStatus.FORBIDDEN, "Solo se aceptan envíos desde esta misma página.")
            if urlparse(self.path).path != "/subir":
                return self.error(HTTPStatus.NOT_FOUND, "No hay esa página.")
            largo = int(self.headers.get("Content-Length") or 0)
            if largo > MAX_SUBIDA + 1024 * 1024:   # no se lee: se responde y se cierra la conexión
                return self.error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"El archivo pasa de {MAX_SUBIDA // 2**20} MB.")
            tipo = self.headers.get("Content-Type", "")
            if not tipo.startswith("multipart/form-data"):
                return self.error(HTTPStatus.BAD_REQUEST, "Se esperaba el formulario de subida.")
            campos = campos_multipart(self.rfile.read(largo), tipo)
            nombre, datos = campos.get("archivo", (None, b""))
            valor = lambda c: campos.get(c, (None, b""))[1].decode("utf-8", errors="replace").strip()
            if not nombre or not datos:
                return self.error(HTTPStatus.BAD_REQUEST, "Falta el archivo.")
            try:
                doc, nuevo = sitio.subir(nombre, datos, valor("titulo"), valor("fecha"), valor("tipo") or "auto")
            except consulta.FuenteIlegible as e:
                return self.error(HTTPStatus.BAD_REQUEST, f"No se pudo subir: {e}")
            texto = f"{'Publicado' if nuevo else 'Ya estaba publicado'}: {doc['titulo']}"
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", "/?" + urlencode({"mensaje": texto}))
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

    return Manejador


def crear_servidor(directorio, puerto):
    """El servidor del sitio, atado a 127.0.0.1.

    Args:
        directorio: la carpeta de los datos en vivo.
        puerto: el puerto.

    Returns:
        ThreadingHTTPServer: el servidor, todavía sin arrancar.
    """
    return ThreadingHTTPServer((HOST, puerto), manejador(Sitio(directorio), puerto))


# ---------- Lista blanca: el registro de fuentes ----------

def cargar_registro(ruta=FUENTES):
    """Las fuentes activas de config/fuentes.yaml.

    Args:
        ruta: el registro de fuentes.

    Returns:
        list[dict]: las fuentes activas, con la URL terminada en "/".

    Raises:
        SystemExit: si una URL no es http(s) válida o si no hay fuentes activas.
    """
    with open(ruta, encoding="utf-8") as f:
        fuentes = yaml.safe_load(f)["fuentes"]
    activas = [x for x in fuentes if x.get("activa")]
    for x in activas:
        u = urlparse(x["url"])
        if u.scheme not in ("http", "https") or not u.netloc:
            raise SystemExit(f"Fuente {x.get('id')}: la URL {x.get('url')!r} no es válida")
        x["url"] = x["url"].rstrip("/") + "/"
    if not activas:
        raise SystemExit(f"No hay fuentes activas en {ruta}")
    return activas


class EntornoVivo(Entorno):
    """Las herramientas de la instantánea sobre las fuentes del registro.

    La lista blanca son sus servidores, y se revisa en cada salto de una redirección.
    """

    def __init__(self, registro, presupuesto):
        """Prepara el entorno con la lista blanca del registro.

        Args:
            registro: las fuentes activas (cargar_registro); la primera es la base inicial.
            presupuesto: páginas que se pueden visitar.
        """
        super().__init__(base=registro[0]["url"], presupuesto=presupuesto)
        self.lista_blanca = {urlparse(x["url"]).netloc for x in registro}

    def permitida(self, url):
        """Dice si una URL está en la lista blanca: http o https y un servidor del registro.

        Args:
            url: URL absoluta.

        Returns:
            bool: True si se puede abrir.
        """
        u = urlparse(url)
        return u.scheme in ("http", "https") and u.netloc in self.lista_blanca

    def _get(self, url, contar=True):
        """Como Entorno._get, pero sigue a mano hasta 4 redirecciones y revisa la lista blanca en cada salto.

        Args:
            url: URL absoluta o relativa a `base`.
            contar: si la visita gasta presupuesto.

        Returns:
            tuple: la URL y la página (BeautifulSoup).

        Raises:
            FueraDeListaBlanca: si la URL, o una redirección, sale de la lista blanca.
            SinPresupuesto: si la visita cuenta y ya no quedan páginas.
            requests.HTTPError: si el servidor responde con un error.
        """
        url = urljoin(self.base, url)
        if not self.permitida(url):
            raise FueraDeListaBlanca(url)
        if contar:
            if self.paginas >= self.presupuesto:
                raise SinPresupuesto(f"se usaron las {self.presupuesto} páginas de esta ejecución")
            self.visitadas.append(url)
        if url not in self._cache:
            actual = url
            for _ in range(4):
                r = requests.get(actual, timeout=30, allow_redirects=False)
                if not r.is_redirect:
                    break
                actual = urljoin(actual, r.headers["Location"])
                if not self.permitida(actual):
                    raise FueraDeListaBlanca(f"{url} redirige a {actual}")
            r.raise_for_status()
            self._cache[url] = BeautifulSoup(r.content, "html.parser")
        return url, self._cache[url]

    def semanas_con_conteo(self, seccion):
        """[(semana, documentos)] del índice de una sección, de la más reciente a la más vieja.

        Args:
            seccion: la sección del sitio, por ejemplo "subidos".

        Returns:
            list[tuple]: (semana, cuántos documentos tiene).

        Raises:
            SinPresupuesto: si ya no quedan páginas (abrir el índice cuenta).
        """
        _, s = self._get(f"{seccion}/index.html")
        return [(li.a.text, int(m.group(1))) for li in s.select("li") if li.a and (m := re.search(r"\((\d+)\)", li.text))]

    def clase_de(self, url):
        """La clase del documento, de su línea de metadatos (no cuenta: la página ya está abierta).

        Args:
            url: URL del documento.

        Returns:
            str: la fuente que dice la línea de metadatos; "externo" si no dice ninguna.
        """
        _, s = self._get(urljoin(self.base, url) + "#parte1", contar=False)
        m = re.search(r"Fuente: ([^·]+)", s.select_one("p.meta").text)
        return m.group(1).strip() if m else "externo"

    def leer_completo(self, url, max_partes=MAX_PARTES):
        """El documento hasta max_partes, gastando una página por parte.

        Si se acaba el presupuesto, lo leído hasta ahí.

        Args:
            url: URL del documento.
            max_partes: máximo de partes de 600 palabras que se leen.

        Returns:
            tuple: (primera parte, como la da leer_documento; texto leído; True si quedó texto sin leer).

        Raises:
            SinPresupuesto: si no queda presupuesto ni para la primera parte.
        """
        x = self.leer_documento(url)
        partes = [x["texto"]]
        for i in range(2, min(x["partes"], max_partes) + 1):
            try:
                partes.append(self.leer_documento(url, i)["texto"])
            except SinPresupuesto:
                break
        return x, " ".join(partes), len(partes) < x["partes"]


# ---------- Vigilar ----------

class Memoria:
    """Lo que ya se revisó (por URL y perfil) y lo que ya se avisó.

    Se baja a disco línea por línea, para poder reanudar.
    """

    def __init__(self, directorio):
        """Repara los tres JSONL de `directorio` y lee lo ya visto y lo ya avisado.

        Args:
            directorio: la carpeta de los datos en vivo; se crea si no existe.
        """
        self.dir = Path(directorio)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.r_vistos, self.r_hall, self.r_ciclos = self.dir / "vistos.jsonl", self.dir / "hallazgos.jsonl", self.dir / "ciclos.jsonl"
        for r in (self.r_vistos, self.r_hall, self.r_ciclos):
            prediccion.reparar(r)
        leer = lambda r: prediccion.leer(r) if r.exists() else []
        # (url, perfil) -> (fuente, semana) de lo ya revisado
        self.vistos = {(v["url"], v["perfil"]): (v["fuente"], v["semana"]) for v in leer(self.r_vistos)}
        self.avisados = {(h["doc_id"], h["perfil"]) for h in leer(self.r_hall)}

    def marcar(self, url, perfil, estado, ciclo, fuente, semana, **extra):
        """Anota un documento como revisado para un perfil, en disco y en memoria.

        Args:
            url: URL del documento.
            perfil: letra del perfil.
            estado: "filtrado" o "evaluado".
            ciclo: número del ciclo.
            fuente: id de la fuente en el registro.
            semana: semana del índice donde estaba.
            **extra: más campos para la línea, como doc_id y decision.
        """
        with open(self.r_vistos, "a", encoding="utf-8") as f:
            prediccion.agregar(f, {"url": url, "perfil": perfil, "estado": estado, "ciclo": ciclo, "fuente": fuente,
                                   "semana": semana, **extra})
        self.vistos[(url, perfil)] = (fuente, semana)

    def vistos_en(self, perfil, fuente, semana):
        """Cuántos documentos de esa fuente y semana ya se revisaron para el perfil.

        Args:
            perfil: letra del perfil.
            fuente: id de la fuente.
            semana: semana del índice.

        Returns:
            int: los documentos ya revisados.
        """
        return sum(1 for (_, k), lugar in self.vistos.items() if k == perfil and lugar == (fuente, semana))


def revisar_perfil(k, p, ent, registro, memoria, cfg, sesion, u, ciclo, buzon):
    """Una pasada del agente por las fuentes activas para un perfil.

    Abre solo las semanas con documentos sin ver, filtra por título, lee y evalúa lo elegido y, si acepta o escala,
    escribe el correo en el buzón. Si se acaba el presupuesto o falla un servidor, lo que falta queda para el ciclo
    siguiente.

    Args:
        k: letra del perfil.
        p: el perfil cargado.
        ent: el EntornoVivo de esta pasada, con su presupuesto.
        registro: las fuentes activas.
        memoria: la Memoria de lo ya revisado y avisado.
        cfg: configuración de la versión del agente.
        sesion: requests.Session para el LLM.
        u: umbrales calibrados en dev; None para los provisionales.
        ciclo: número del ciclo.
        buzon: carpeta de los correos .eml.

    Returns:
        dict: el resumen del ciclo: nuevos, leidos, filtrados, alertas, paginas y cómo terminó.

    Raises:
        SystemExit: si se pidió parar (prediccion.parar_si_pedido).
    """
    res = {"ciclo": ciclo, "perfil": k, "inicio_utc": ahora().isoformat(timespec="seconds"), "nuevos": 0, "leidos": 0,
           "filtrados": 0, "alertas": 0, "termino": "sin novedades"}
    try:
        for fuente in registro:
            ent.base = fuente["url"]
            for seccion in fuente.get("secciones", []):
                for semana, n in ent.semanas_con_conteo(seccion):
                    if memoria.vistos_en(k, fuente["id"], semana) >= n:   # solo se abren las semanas con algo sin ver
                        continue
                    docs = ent.listar_indice(seccion, semana)
                    nuevos = [d for d in docs if (d["url"], k) not in memoria.vistos]
                    res["nuevos"] += len(nuevos)
                    if not nuevos:
                        continue
                    prediccion.parar_si_pedido(f"Iba en el ciclo {ciclo}, perfil {k}.")
                    # El filtro decide por el título, sin tope por el presupuesto: lo que sea descartado aquí no se vuelve a
                    # mirar, y lo elegido que no alcance a leerse queda sin marcar para el siguiente ciclo. En los avisos, bajo
                    # el título va el comienzo que muestra el índice (Sitio.inicio), sin las frases de riesgo de CISA.
                    pistas = [f"Comienzo: {c}" if (c := simulacion.comienzo_aviso(d.get("inicio"))) else "" for d in nuevos]
                    elegidos = set(simulacion.filtrar([d["titulo"] for d in nuevos], p, cfg, sesion, len(nuevos), pistas))
                    for i, d in enumerate(nuevos):
                        if i not in elegidos:      # el filtro por título lo dejó por fuera: no se vuelve a considerar
                            memoria.marcar(d["url"], k, "filtrado", ciclo, fuente["id"], semana)
                            res["filtrados"] += 1
                    for i, d in enumerate(nuevos):
                        if i not in elegidos:
                            continue
                        prediccion.parar_si_pedido(f"Iba en el ciclo {ciclo}, perfil {k}.")
                        x, texto, cortado = ent.leer_completo(d["url"])
                        res["leidos"] += 1
                        doc = {"doc_id": x["id"], "fuente": ent.clase_de(d["url"]), "fecha": x["fecha"], "anio": None,
                               "titulo": x["titulo"], "resumen": "", "texto": texto}
                        ficha = agente.hacer_ficha(doc, cfg, sesion) if cfg.get("ficha_previa") else None
                        reg, log = agente.evaluar(doc, k, p, cfg, sesion, ficha, paginas=ent.paginas)
                        prob, decision = simulacion.decidir(reg, k, u, cfg)
                        print(f"  [{k}] {x['titulo'][:80]}: nota {log['relevancia_generada']}, p={prob:.2f}, {decision} "
                              f"({ent.paginas}/{ent.presupuesto} páginas)", flush=True)
                        if decision in ("aceptar", "escalar"):
                            semana_hoy = simulacion.semana_iso(ahora().date())
                            h = {"doc_id": x["id"], "perfil": k, "semana": semana_hoy, "titulo": x["titulo"], "fecha": x["fecha"],
                                 "url": d["url"], "decision": decision, "p": prob, "areas": reg["areas"],
                                 "proyectos": reg["proyectos"], "tipo": reg["tipo"], "razon": log["razon"],
                                 "fragmentos": reg["fragmentos"]}
                            proy = simulacion.responsable(p, reg)
                            simulacion.notificar(h, proy, k, semana_hoy, buzon, pie=f"Vigilancia en vivo, ciclo {ciclo}.")
                            if (x["id"], k) not in memoria.avisados:
                                with open(memoria.r_hall, "a", encoding="utf-8") as f:
                                    prediccion.agregar(f, {**h, "responsable": proy["responsable"]["correo"],
                                                           "proyecto_notificado": proy["id"], "paginas_hasta_aqui": ent.paginas,
                                                           "ciclo": ciclo, "texto_incompleto": cortado})
                                memoria.avisados.add((x["id"], k))
                            res["alertas"] += 1
                        memoria.marcar(d["url"], k, "evaluado", ciclo, fuente["id"], semana, doc_id=x["id"], decision=decision)
        res["termino"] = "revisó todo lo nuevo" if res["nuevos"] else "sin novedades"
    except SinPresupuesto:
        res["termino"] = "presupuesto: lo que falta queda para el siguiente ciclo"
    except (requests.RequestException, RuntimeError, FueraDeListaBlanca) as e:   # lo no revisado se intenta en el siguiente ciclo
        res["termino"] = f"error: {str(e)[:200]}"
    res["paginas"] = ent.paginas
    return res


def vigilar(args):
    """Corre el agente cada --intervalo segundos sobre las fuentes activas y anota cada pasada en ciclos.jsonl.

    Sigue la numeración de ciclos de una corrida anterior. Termina después de --veces ciclos (0 = hasta que lo paren).

    Args:
        args: los argumentos de main.

    Raises:
        SystemExit: si el registro no sirve, si el servidor no sirve el modelo o si se pidió parar.
    """
    registro = cargar_registro(args.fuentes)
    cfg = agente.cargar_config(args.version)
    if args.servidor:
        cfg = {**cfg, "servidor": args.servidor}
    agente.verificar_modelo(cfg)
    u = simulacion.umbrales(cfg["version"])
    perfiles = {k: pf.cargar(k) for k in args.perfiles.split(",")}
    memoria = Memoria(args.dir)
    previos = prediccion.leer(memoria.r_ciclos) if memoria.r_ciclos.exists() else []
    ciclo = max((c["ciclo"] for c in previos), default=0)
    fuentes = ", ".join(x["id"] for x in registro)
    print(f"Agente {cfg['version']}, fuentes en lista blanca: {fuentes}. Cada {args.intervalo} s, {args.presupuesto} páginas por perfil.", flush=True)
    hechos = 0
    with requests.Session() as sesion:
        while True:
            ciclo += 1
            for k, p in perfiles.items():
                ent = EntornoVivo(registro, args.presupuesto)
                t0 = time.time()
                res = revisar_perfil(k, p, ent, registro, memoria, cfg, sesion, u, ciclo, memoria.dir / "buzon")
                res["minutos"] = round((time.time() - t0) / 60, 2)
                with open(memoria.r_ciclos, "a", encoding="utf-8") as f:
                    prediccion.agregar(f, res)
                print(f"Ciclo {ciclo}, perfil {k}: {res['nuevos']} nuevos, {res['leidos']} leídos, {res['filtrados']} filtrados, "
                      f"{res['alertas']} alertas, {res['paginas']} páginas. {res['termino']}.", flush=True)
            hechos += 1
            if args.veces and hechos >= args.veces:
                return
            fin = time.time() + args.intervalo
            while time.time() < fin:
                prediccion.parar_si_pedido()
                time.sleep(min(2, max(0, fin - time.time())))


# ---------- Navegar: demostración ----------

ESQUEMA_NAVEGAR = {"type": "object", "properties": {
    "pensamiento": {"type": "string", "maxLength": 200},
    "accion": {"type": "string", "enum": ["abrir", "evaluar", "terminar"]},
    "enlace": {"type": "integer"}},
    "required": ["pensamiento", "accion", "enlace"]}


def navegar(args):
    """El LLM recorre un sitio de la lista blanca: en cada página elige un enlace, evaluar lo que ve o terminar.

    Imprime cada paso. Solo se ofrecen enlaces de la lista blanca; después de evaluar, sigue por el primer enlace que
    no ha abierto.

    Args:
        args: los argumentos de main.

    Raises:
        SystemExit: si el registro no sirve o si el servidor no sirve el modelo.
    """
    registro = cargar_registro(args.fuentes)
    cfg = agente.cargar_config(args.version)
    if args.servidor:
        cfg = {**cfg, "servidor": args.servidor}
    agente.verificar_modelo(cfg)
    u = simulacion.umbrales(cfg["version"])
    p = pf.cargar(args.perfil)
    ent = EntornoVivo(registro, args.presupuesto)
    fuente = next((x for x in registro if x["id"] == args.fuente), registro[0])
    ent.base = fuente["url"]
    resumen_perfil = simulacion.agente_resumen(p)
    actual, abiertas, evaluadas = fuente["url"], [], 0
    print(f"Navegación en vivo por {fuente['id']} ({fuente['url']}), perfil {args.perfil}: {args.pasos} pasos, {args.presupuesto} páginas.\n", flush=True)
    with requests.Session() as sesion:
        for paso in range(1, args.pasos + 1):
            try:
                _, s = ent._get(actual)
            except SinPresupuesto:
                print(f"[{paso}] Se acabó el presupuesto de {args.presupuesto} páginas.", flush=True)
                break
            except (requests.RequestException, FueraDeListaBlanca) as e:
                print(f"[{paso}] No se pudo abrir {actual}: {str(e)[:200]}", flush=True)
                break
            abiertas.append(actual)
            titulo = (s.h1.get_text(" ", strip=True) if s.h1 else (s.title.get_text(strip=True) if s.title else actual))
            # La línea de metadatos de nuestras páginas (<p class="meta">) no es parte del documento: no entra al texto que
            # ve el modelo ni al de la verificación literal; solo ayuda a deducir la clase (ver consulta.texto_html)
            encabezado = " ".join(x.get_text(" ", strip=True) for x in s.select("p.meta"))
            texto = " ".join(x.get_text(" ", strip=True) for x in s.select("p:not(.meta), li"))
            todos = [urljoin(actual, a["href"]).split("#")[0] for a in s.select("a[href]")]
            enlaces = list(dict.fromkeys(e for e in todos if ent.permitida(e) and e not in abiertas))
            fuera = len({e for e in todos if not ent.permitida(e)})
            lista = "\n".join(f"[{i}] {e}" for i, e in enumerate(enlaces[:30])) or "(ninguno)"
            usuario = f"""Eres el vigía tecnológico de esta empresa y exploras un sitio de tu lista blanca. Solo puedes abrir los enlaces de la lista.

## Empresa
{resumen_perfil}

## Página actual: {titulo}
{" ".join(texto.split()[:MAX_TEXTO_NAVEGAR])}

## Enlaces que puedes abrir
{lista}

Devuelve un JSON con "pensamiento" (una frase), "accion" ("abrir" para abrir un enlace; "evaluar" si esta página es un documento que vale la pena calificar; "terminar" si no hay nada más que ver) y "enlace" (el número, o 0 si no aplica)."""
            _, r = agente.llamar(sesion, cfg, [{"role": "system", "content": cfg["sistema"].strip()},
                                               {"role": "user", "content": usuario}], ESQUEMA_NAVEGAR)
            print(f"[{paso}] {titulo[:70]} ({ent.paginas}/{args.presupuesto} páginas; {len(enlaces)} enlaces permitidos"
                  f"{f', {fuera} fuera de la lista blanca, no se ofrecen' if fuera else ''})\n    Piensa: {r['pensamiento']}\n    Acción: {r['accion']}", flush=True)
            if r["accion"] == "terminar":
                break
            if r["accion"] == "evaluar" or not enlaces:
                doc = {"doc_id": f"vivo:{slug(actual)[-60:]}", "fuente": consulta.clase_documento(titulo, texto, actual, encabezado),
                       "fecha": None, "anio": None, "titulo": titulo, "resumen": "", "texto": texto}
                ficha = agente.hacer_ficha(doc, cfg, sesion) if cfg.get("ficha_previa") else None
                reg, log = agente.evaluar(doc, args.perfil, p, cfg, sesion, ficha, paginas=ent.paginas)
                prob, decision = simulacion.decidir(reg, args.perfil, u, cfg)
                print(f"    Evaluación: nota {log['relevancia_generada']}, p={prob:.2f}, {decision}, áreas {reg['areas']}, proyectos "
                      f"{reg['proyectos']}, tipo {reg['tipo']}\n    Justificación: {log['razon']}", flush=True)
                evaluadas += 1
                if not enlaces:
                    break
                # Después de evaluar, sigue por el primer enlace que no ha abierto
                actual = enlaces[0]
                continue
            i = r["enlace"] if 0 <= r["enlace"] < len(enlaces) else 0
            actual = enlaces[i]
    print(f"\nFin: {len(abiertas)} páginas abiertas, {evaluadas} evaluadas. Nada salió de la lista blanca: "
          f"{', '.join(sorted(ent.lista_blanca))}.", flush=True)


def main():
    """Arranca el servidor, la vigilancia periódica o la navegación, según la acción pedida.

    Sin --presupuesto, son 20 páginas por ciclo y perfil al vigilar y 8 por recorrido al navegar.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("accion", choices=["servidor", "vigilar", "navegar"])
    ap.add_argument("--dir", default=str(DIR), help="carpeta de los datos en vivo")
    ap.add_argument("--puerto", type=int, default=PUERTO, help="puerto del servidor (siempre en 127.0.0.1)")
    ap.add_argument("--fuentes", default=str(FUENTES), help="registro de fuentes en lista blanca")
    ap.add_argument("--version", default=VERSION, help="versión de config/agente.yaml")
    ap.add_argument("--servidor", help="otro servidor del LLM; por defecto, el de config/agente.yaml")
    ap.add_argument("--intervalo", type=float, default=300, help="segundos entre ciclos")
    ap.add_argument("--veces", type=int, default=0, help="ciclos que corre; 0 = hasta que lo paren")
    ap.add_argument("--presupuesto", type=int, default=None, help="páginas por ciclo y perfil (vigilar, 20) o por recorrido (navegar, 8)")
    ap.add_argument("--perfiles", default="A,B")
    ap.add_argument("--perfil", default="A", choices=list(pf.PERFILES), help="perfil al navegar")
    ap.add_argument("--fuente", help="id de la fuente por donde navegar; por defecto, la primera")
    ap.add_argument("--pasos", type=int, default=6, help="pasos de la navegación")
    args = ap.parse_args()
    if args.accion == "servidor":
        srv = crear_servidor(args.dir, args.puerto)
        print(f"Página en http://{HOST}:{args.puerto}/ (solo en esta máquina). Datos en {args.dir}. Ctrl+C para apagar.", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
    elif args.accion == "vigilar":
        args.presupuesto = args.presupuesto or 20
        vigilar(args)
    else:
        args.presupuesto = args.presupuesto or 8
        navegar(args)


if __name__ == "__main__":
    main()
