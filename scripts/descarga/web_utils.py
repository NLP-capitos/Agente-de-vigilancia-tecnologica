"""
web_utils.py — utilidades compartidas por los scripts de descarga (fetch_*.py).

Qué garantiza:
  * Respeta robots.txt de cada dominio (si robots.txt prohíbe una URL, NO se descarga y se registra).
  * Máximo 1 petición cada DELAY segundos por dominio (por defecto 3 s; regla 0.5 del proyecto).
  * No usa formularios ni páginas con inicio de sesión: solo peticiones GET a URLs públicas.
  * Guarda una copia exacta (bytes) de cada respuesta en data/raw/<fuente>/ = instantánea reproducible.
  * Registra cada descarga en data/raw/<fuente>/manifest.csv con URL, estado, fecha, SHA-256 y archivo.
  * Si el archivo ya existe en la instantánea, no lo vuelve a descargar (se puede reanudar).
"""
import csv
import datetime as dt
import hashlib
import io
import os
import re
import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET

import requests

USER_AGENT = ("UniandesISIS4221-VigilanciaTecnologica/1.0 "
              "(proyecto académico; contacto: s.gomezo2@uniandes.edu.co)")
DELAY = 3.0          # segundos entre peticiones al mismo dominio
TIMEOUT = 60
_last_hit = {}
_robots = {}


def _domain(url):
    return urllib.parse.urlsplit(url).netloc.lower()


def robots_ok(url):
    """True si robots.txt permite la URL para nuestro agente (o si no hay robots.txt)."""
    parts = urllib.parse.urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = requests.get(base + "/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except requests.RequestException:
            rp.parse([])
        _robots[base] = rp
        time.sleep(DELAY)
    return _robots[base].can_fetch(USER_AGENT, url)


def sitemaps_from_robots(base):
    """Devuelve las URLs de sitemap declaradas en robots.txt (o /sitemap.xml por defecto)."""
    robots_ok(base + "/")
    rp = _robots.get(base)
    maps = list(rp.site_maps() or []) if rp else []
    return maps or [base + "/sitemap.xml"]


def _wait(url):
    d = _domain(url)
    elapsed = time.time() - _last_hit.get(d, 0)
    if elapsed < DELAY:
        time.sleep(DELAY - elapsed)
    _last_hit[d] = time.time()


class Snapshot:
    """Instantánea de una fuente: carpeta data/raw/<fuente>/ + manifest.csv."""

    FIELDS = ["url", "status", "fetched_at_utc", "sha256", "file", "content_type", "note"]

    def __init__(self, source, root="data/raw"):
        self.dir = os.path.join(root, source)
        os.makedirs(self.dir, exist_ok=True)
        self.manifest = os.path.join(self.dir, "manifest.csv")
        self.done = {}
        if os.path.exists(self.manifest):
            with open(self.manifest, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    self.done[row["url"]] = row
        else:
            with open(self.manifest, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=self.FIELDS).writeheader()

    def _log(self, row):
        self.done[row["url"]] = row
        with open(self.manifest, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=self.FIELDS).writerow(row)

    def get(self, url):
        """Descarga (o lee de la instantánea) y devuelve (bytes, content_type) o (None, None)."""
        prev = self.done.get(url)
        if prev and prev["status"] == "200" and prev["file"] and os.path.exists(os.path.join(self.dir, prev["file"])):
            with open(os.path.join(self.dir, prev["file"]), "rb") as f:
                data = f.read()
            if hashlib.sha256(data).hexdigest() != prev["sha256"]:
                print("ADVERTENCIA: SHA-256 no coincide en la instantánea:", prev["file"])
            return data, prev["content_type"]
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        if not robots_ok(url):
            self._log(dict(url=url, status="robots_disallow", fetched_at_utc=now, sha256="", file="",
                           content_type="", note="bloqueado por robots.txt"))
            return None, None
        _wait(url)
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        except requests.RequestException as e:
            self._log(dict(url=url, status="error", fetched_at_utc=now, sha256="", file="",
                           content_type="", note=type(e).__name__))
            return None, None
        ctype = r.headers.get("Content-Type", "").split(";")[0].strip()
        if r.status_code != 200:
            self._log(dict(url=url, status=str(r.status_code), fetched_at_utc=now, sha256="", file="",
                           content_type=ctype, note=""))
            return None, None
        sha = hashlib.sha256(r.content).hexdigest()
        ext = ".pdf" if ("pdf" in ctype or url.lower().endswith(".pdf")) else (".xml" if "xml" in ctype else ".html")
        fn = sha[:24] + ext
        with open(os.path.join(self.dir, fn), "wb") as f:
            f.write(r.content)
        self._log(dict(url=url, status="200", fetched_at_utc=now, sha256=sha, file=fn, content_type=ctype, note=""))
        return r.content, ctype


# ------------------------------------------------------------------ extracción de texto
def html_to_text(data):
    """Texto principal de una página HTML. Usa trafilatura si está instalado; si no, BeautifulSoup."""
    html = data.decode("utf-8", errors="replace")
    try:
        import trafilatura
        txt = trafilatura.extract(html, include_comments=False, include_tables=False)
        if txt:
            return " ".join(txt.split())
    except ImportError:
        pass
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
        t.decompose()
    main = soup.find("article") or soup.find("main") or soup.body or soup
    return " ".join(main.get_text(" ").split())


def pdf_to_text(data, max_pages=60):
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(data))
        parts = [(p.extract_text() or "") for p in reader.pages[:max_pages]]
        return " ".join(" ".join(parts).split())
    except Exception as e:  # PDF dañado o escaneado
        return ""


def html_title(data):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(data.decode("utf-8", errors="replace"), "lxml")
    for sel in [("meta", {"property": "og:title"}), ("meta", {"name": "title"})]:
        m = soup.find(*sel)
        if m and m.get("content"):
            return m["content"].strip()
    h = soup.find("h1")
    if h:
        return " ".join(h.get_text(" ").split())
    return soup.title.get_text().strip() if soup.title else ""


_DATE_PATTERNS = [
    r"(20\d\d|19\d\d)-(\d\d)-(\d\d)",
]
_MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                       "septiembre", "octubre", "noviembre", "diciembre"], 1)}


def html_date(data):
    """Fecha de publicación (AAAA-MM-DD) desde metadatos o texto; '' si no se encuentra."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(data.decode("utf-8", errors="replace"), "lxml")
    for attrs in [{"property": "article:published_time"}, {"name": "date"}, {"name": "DC.date"},
                  {"itemprop": "datePublished"}, {"name": "citation_publication_date"}]:
        m = soup.find("meta", attrs=attrs)
        if m and m.get("content"):
            g = re.search(_DATE_PATTERNS[0], m["content"])
            if g:
                return "-".join(g.groups())
    t = soup.find("time")
    if t and t.get("datetime"):
        g = re.search(_DATE_PATTERNS[0], t["datetime"])
        if g:
            return "-".join(g.groups())
    txt = soup.get_text(" ")[:5000].lower()
    g = re.search(r"(\d{1,2}) de (" + "|".join(_MESES) + r") de (\d{4})", txt)
    if g:
        return f"{g.group(3)}-{_MESES[g.group(2)]:02d}-{int(g.group(1)):02d}"
    return ""


def sitemap_urls(snap, sitemap_url, max_depth=3):
    """Recorre un sitemap (o índice de sitemaps) y devuelve [(url, lastmod)]."""
    out = []
    data, _ = snap.get(sitemap_url)
    if not data:
        return out
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return out
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    if root.tag.endswith("sitemapindex") and max_depth > 0:
        for loc in root.findall("s:sitemap/s:loc", ns):
            out += sitemap_urls(snap, loc.text.strip(), max_depth - 1)
    else:
        for u in root.findall("s:url", ns):
            loc = u.find("s:loc", ns)
            lm = u.find("s:lastmod", ns)
            if loc is not None:
                out.append((loc.text.strip(), lm.text.strip()[:10] if lm is not None and lm.text else ""))
    return out


def links(data, base_url):
    """Enlaces absolutos de una página HTML."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(data.decode("utf-8", errors="replace"), "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        u = urllib.parse.urljoin(base_url, a["href"]).split("#")[0]
        if u.startswith("http"):
            out.append(u)
    return out
