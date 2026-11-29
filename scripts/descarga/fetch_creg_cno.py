"""fetch_creg_cno.py — Normativa colombiana del sector eléctrico (fuente (a) del corpus).

=============================================================================
FUENTES
=============================================================================
1) CREG — Comisión de Regulación de Energía y Gas, Gestor Normativo
   URL      : https://gestornormativo.creg.gov.co/gestor/
              Documentos compilados en HTML con el patrón (verificado el 6/10/2026):
              https://gestornormativo.creg.gov.co/gestor/entorno/docs/resolucion_creg_501-133_2025.htm
   Tipo     : resoluciones y circulares (actos administrativos).
   Licencia : actos oficiales; la Ley 23 de 1982, art. 41, permite su reproducción
              conforme a la edición oficial. [VERIFICAR texto exacto del art. 41 antes de citarlo]
2) CNO — Consejo Nacional de Operación del sector eléctrico, acuerdos
   URL      : https://www.cno.org.co  (sección de acuerdos)
   Incluye  : acuerdos de ciberseguridad (Acuerdo 788 de 2015 — guía de ciberseguridad;
              Acuerdo 1043 de 2018, modificación; verificados en el Documento CREG-065 de 2019).
              [PENDIENTE: número y fecha del acuerdo de 2025 que actualiza la guía]
   Licencia : documento público de acceso libre, uso académico (si no se confirma que el
              art. 41 de la Ley 23 de 1982 cubre los acuerdos del CNO).

Instantánea: la fecha de ejecución queda en data/raw/<fuente>/manifest.csv (columna fetched_at_utc)
junto con el SHA-256 de cada archivo descargado. Registre aquí la fecha usada en el documento:
    FECHA_INSTANTANEA = "AAAA-MM-DD"

Descarga:
    pip install -r requirements.txt
    python fetch_creg_cno.py --desde 2020 --hasta 2026
Salida:
    data/creg_cno.csv            (una fila por documento)
    data/raw/creg/, data/raw/cno/ (copia exacta de cada página/PDF + manifest.csv con SHA-256)

Reglas: respeta robots.txt, 1 petición cada 3 s por dominio, solo páginas públicas (sin formularios
ni inicio de sesión). Se puede interrumpir y volver a ejecutar: lo ya descargado no se repite.
=============================================================================
"""
import argparse
import collections
import csv
import os
import re
import urllib.parse

from web_utils import (Snapshot, html_date, html_title, html_to_text, links, pdf_to_text,
                       sitemap_urls, sitemaps_from_robots)

ap = argparse.ArgumentParser()
ap.add_argument("--desde", type=int, default=2020, help="primer año a incluir")
ap.add_argument("--hasta", type=int, default=2026, help="último año a incluir")
ap.add_argument("--max-indices", type=int, default=600, help="máximo de páginas índice a recorrer por sitio")
ap.add_argument("--max-docs", type=int, default=3000, help="máximo de documentos por sitio")
ap.add_argument("--solo", choices=["creg", "cno"], help="descargar solo una de las dos fuentes")
ap.add_argument("--solo-cache", action="store_true",
                help="armar el CSV solo con documentos CREG ya descargados (sin peticiones nuevas)")
ap.add_argument("--out", default="data/creg_cno.csv",
                help="CSV de salida (con --solo creg conviene uno aparte para no borrar las filas del CNO)")
args = ap.parse_args()
os.makedirs("data", exist_ok=True)

FIELDS = ["fuente", "entidad", "tipo_acto", "numero", "anio", "fecha", "titulo", "url",
          "idioma", "n_palabras", "sha256", "archivo", "texto"]
OUT = args.out
rows = []

# ----------------------------------------------------------------------------- CREG
CREG_BASE = "https://gestornormativo.creg.gov.co"
CREG_DOC = re.compile(r"/gestor/entorno/docs/(resolucion|circular)_creg_([\w\-]+?)_(\d{4})\.htm$", re.I)
CREG_FOLLOW = re.compile(r"^https://gestornormativo\.creg\.gov\.co/gestor/(?!entorno/docs/originales/)", re.I)
# El selector de año de Alejandría carga por JavaScript un listado por año; el crawler no lo ve,
# así que se piden esos listados directamente (resoluciones y circulares).
CREG_YEAR_INDEX = CREG_BASE + "/gestor/entorno/{}_por_orden_cronologico_{}.html"


def creg_year_docs(snap):
    """Documentos de la CREG sacados de los listados por año (resoluciones y circulares), de --desde a --hasta.

    Args:
        snap: la Snapshot de la CREG.

    Returns:
        list[str]: las URLs de los documentos, sin repetir y en el orden en que aparecen.
    """
    found = []
    for anio in range(args.desde, args.hasta + 1):
        for lista in ("resoluciones", "circulares"):
            url = CREG_YEAR_INDEX.format(lista, anio)
            data, _ = snap.get(url)
            if data:
                found += [u for u in links(data, url) if CREG_DOC.search(u)]
    print(f"  listados por año: {len(set(found))} documentos")
    return list(dict.fromkeys(found))


def crawl(snap, seeds, follow_re, doc_re, max_index):
    """Recorrido en anchura: sigue páginas que cumplen follow_re y acumula las que cumplen doc_re.

    Args:
        snap: la Snapshot del sitio.
        seeds: URLs de partida.
        follow_re: regex de las páginas índice que se siguen.
        doc_re: regex de los documentos que se guardan.
        max_index: máximo de páginas índice que se piden.

    Returns:
        list[str]: las URLs de los documentos encontrados, en el orden en que aparecieron.
    """
    docs, seen, queue, n = {}, set(), list(seeds), 0
    while queue and n < max_index:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        data, ctype = snap.get(url)
        n += 1
        if not data or "html" not in (ctype or "html"):
            continue
        for u in links(data, url):
            if doc_re.search(u):
                docs.setdefault(u, None)
            elif follow_re.search(u) and u not in seen:
                queue.append(u)
    print(f"  páginas índice recorridas: {n}; documentos encontrados: {len(docs)}")
    return list(docs)


if args.solo in (None, "creg"):
    print("CREG: buscando documentos…")
    snap = Snapshot("creg")
    if args.solo_cache:  # solo lo que ya está en data/raw/creg/, sin peticiones nuevas
        found = [u for u, r in snap.done.items() if CREG_DOC.search(u) and r["status"] == "200"]
    else:
        found = creg_year_docs(snap)
    if not found and not args.solo_cache:
        found = [u for u, _ in sum((sitemap_urls(snap, s) for s in sitemaps_from_robots(CREG_BASE)), [])
                 if CREG_DOC.search(u)]
    if not found and not args.solo_cache:
        found = crawl(snap, [CREG_BASE + "/gestor/"], CREG_FOLLOW, CREG_DOC, args.max_indices)
    found = [u for u in found if args.desde <= int(CREG_DOC.search(u).group(3)) <= args.hasta][: args.max_docs]
    for i, u in enumerate(sorted(found)):
        m = CREG_DOC.search(u)
        data, ctype = snap.get(u)
        if not data:
            continue
        txt = html_to_text(data)
        fecha = html_date(data)
        g = re.search(r"Publicado en la página web de la CREG:\s*(\d{1,2}) de (\w+) de (\d{4})", txt, re.I)
        if g:
            from web_utils import _MESES
            mes = _MESES.get(g.group(2).lower())
            if mes:
                fecha = f"{g.group(3)}-{mes:02d}-{int(g.group(1)):02d}"
        rec = snap.done[u]
        rows.append(dict(fuente="creg", entidad="CREG", tipo_acto=m.group(1).lower(),
                         numero=m.group(2).replace("-", " "), anio=m.group(3), fecha=fecha,
                         titulo=html_title(data), url=u, idioma="es", n_palabras=len(txt.split()),
                         sha256=rec["sha256"], archivo=os.path.join("raw/creg", rec["file"]), texto=txt))
        if i % 50 == 0:
            print(f"  CREG {i + 1}/{len(found)}")

# ----------------------------------------------------------------------------- CNO
CNO_BASE = "https://www.cno.org.co"
CNO_FOLLOW = re.compile(r"^https?://(www\.)?cno\.org\.co/.*(acuerdo|normativ|document|content)", re.I)
# Los PDF están en el bucket S3 del CNO; se excluyen los anexos
CNO_DOC = re.compile(r"^https?://((www\.)?cno\.org\.co|cnostatic\.s3\.amazonaws\.com)/(?!.*anexo).*acuerdo[^/]*\.pdf$", re.I)
CNO_NUM = re.compile(r"acuerdo[\s_\-]*(?:n[oº°]?\.?\s*)?(\d{2,4})\D{1,20}?(20\d\d|19\d\d)", re.I)

if args.solo in (None, "cno"):
    print("CNO: buscando acuerdos…")
    snap = Snapshot("cno")
    found = [u for u, _ in sum((sitemap_urls(snap, s) for s in sitemaps_from_robots(CNO_BASE)), [])
             if CNO_DOC.search(u)]
    if not found:
        found = crawl(snap, [CNO_BASE + "/"], CNO_FOLLOW, CNO_DOC, args.max_indices)
    for i, u in enumerate(sorted(found)[: args.max_docs]):
        data, ctype = snap.get(u)
        if not data:
            continue
        txt = pdf_to_text(data)
        name = urllib.parse.unquote(u.rsplit("/", 1)[-1])
        g = CNO_NUM.search(name) or CNO_NUM.search(txt[:1500])
        anio = int(g.group(2)) if g else None
        if anio and not (args.desde <= anio <= args.hasta):
            continue
        rec = snap.done[u]
        rows.append(dict(fuente="cno", entidad="CNO", tipo_acto="acuerdo", numero=g.group(1) if g else "",
                         anio=anio or "", fecha="", titulo=name, url=u, idioma="es",
                         n_palabras=len(txt.split()), sha256=rec["sha256"],
                         archivo=os.path.join("raw/cno", rec["file"]), texto=txt))
        if i % 50 == 0:
            print(f"  CNO {i + 1}/{len(found)}")

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)

c = collections.Counter((r["fuente"], r["tipo_acto"]) for r in rows)
print("\nResumen:", dict(c))
print(f"Sin texto (PDF escaneado o vacío): {sum(1 for r in rows if r['n_palabras'] == 0)}")
print(f"Tabla escrita en {OUT}. Revise data/raw/*/manifest.csv para ver URLs bloqueadas o con error.")
