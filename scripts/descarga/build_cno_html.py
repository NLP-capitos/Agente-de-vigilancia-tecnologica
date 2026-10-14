"""
build_cno_html.py — Corpus CNO a partir de las páginas HTML ya descargadas (sin nuevas peticiones).

Los PDF de los acuerdos están en cnostatic.s3.amazonaws.com, cuyo robots.txt prohíbe todo
(Disallow: /*), así que no se descargan. En su lugar se usa el texto de las páginas
www.cno.org.co/content/... (acuerdos, cartas a CREG/MinEnergía/UPME, etc.) que ya están en
data/raw/cno/ con su SHA-256 en manifest.csv.

Uso (desde la carpeta del proyecto):  python scripts_descarga/build_cno_html.py
Salida: data/cno.csv  (mismas columnas que data/creg_cno.csv)
"""
import csv
import os
import re
import urllib.parse

from web_utils import html_date, html_title, html_to_text

RAW = "data/raw/cno"
OUT = "data/cno.csv"
FIELDS = ["fuente", "entidad", "tipo_acto", "numero", "anio", "fecha", "titulo", "url",
          "idioma", "n_palabras", "sha256", "archivo", "texto"]
CONTENT = re.compile(r"^https?://(www\.)?cno\.org\.co/(index\.php/)?content/([^/?#]+)$", re.I)
NUM = re.compile(r"^(acuerdo|carta|circular|resolucion|concepto)[\-_]*(?:de[\-_])?(\d{1,4})", re.I)
ANIO = re.compile(r"\b(20[0-2]\d|19[89]\d)\b")

rows, seen_slug, seen_hash = [], set(), set()
with open(os.path.join(RAW, "manifest.csv"), encoding="utf-8") as f:
    manifest = list(csv.DictReader(f))

for rec in manifest:
    m = CONTENT.match(rec["url"])
    if rec["status"] != "200" or not m or not rec["file"]:
        continue
    slug = urllib.parse.unquote(m.group(3)).lower()
    if slug in seen_slug or rec["sha256"] in seen_hash:  # misma página con y sin index.php/
        continue
    seen_slug.add(slug)
    seen_hash.add(rec["sha256"])
    with open(os.path.join(RAW, rec["file"]), "rb") as f:
        data = f.read()
    txt = html_to_text(data)
    titulo = html_title(data)
    g = NUM.match(slug)
    tipo = g.group(1) if g else slug.split("-")[0]
    fecha = html_date(data) or ""
    a = ANIO.search(fecha) or ANIO.search(titulo) or ANIO.search(txt[:600])
    rows.append(dict(fuente="cno", entidad="CNO", tipo_acto=tipo, numero=g.group(2) if g else "",
                     anio=a.group(1) if a else "", fecha=fecha, titulo=titulo, url=rec["url"],
                     idioma="es", n_palabras=len(txt.split()), sha256=rec["sha256"],
                     archivo=os.path.join("raw/cno", rec["file"]), texto=txt))

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)

import collections
print("Resumen por tipo:", dict(collections.Counter(r["tipo_acto"] for r in rows).most_common(15)))
print(f"Páginas: {len(rows)}; sin texto: {sum(1 for r in rows if r['n_palabras'] == 0)}")
print(f"Tabla escrita en {OUT}")
