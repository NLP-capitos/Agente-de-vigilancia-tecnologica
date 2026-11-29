"""fetch_revistas.py — Metadatos y resúmenes de revistas colombianas de ingeniería (fuente (c)).

=============================================================================
FUENTES (protocolo OAI-PMH 2.0 de Open Journal Systems; solo metadatos y resúmenes)
=============================================================================
  clave        revista                                 endpoint OAI-PMH
  dyna         DYNA (UNAL, Medellín)                    https://revistas.unal.edu.co/index.php/dyna/oai
  ingeinv      Ingeniería e Investigación (UNAL)        https://revistas.unal.edu.co/index.php/ingeinv/oai
  energetica   Energética (UNAL, Manizales)             https://revistas.unal.edu.co/index.php/energetica/oai
  reving       Ingeniería (U. Distrital)                https://revistas.udistrital.edu.co/index.php/reving/oai
  ingciencia   Ingeniería y Ciencia (EAFIT)             https://publicaciones.eafit.edu.co/index.php/ingciencia/oai
  Verificado el 6/10/2026: las páginas de DYNA, Ingeniería e Investigación y Energética existen en
  revistas.unal.edu.co/index.php/<clave>. Los endpoints /oai siguen la convención de OJS; el script
  hace primero la petición "Identify" y avisa si un endpoint no responde.
  [PENDIENTE: confirmar las rutas de U. Distrital y EAFIT.]
  Nota: Energética muestra como número actual el 47 (2016); puede no aportar registros recientes.

Licencia: se toma de cada registro (campo dc:rights, que OJS llena con la licencia de la revista)
  y queda en la columna "licencia". Si una revista es CC BY-NC-ND, no se redistribuyen textos
  modificados: se entregan identificadores + este script.

Consulta: ListRecords, metadataPrefix=oai_dc, from=<--desde>-01-01. La fecha de la cosecha y el
  SHA-256 de cada respuesta XML quedan en data/raw/rev_<clave>/manifest.csv.

Descarga:
    python fetch_revistas.py --desde 2019
Salida:
    data/revistas.csv
    data/raw/rev_<clave>/  (respuestas XML exactas + manifest.csv)
Reglas: robots.txt, 1 petición cada 3 s por dominio, sin formularios ni inicio de sesión.
=============================================================================
"""
import argparse
import collections
import csv
import os
import urllib.parse
import xml.etree.ElementTree as ET

from web_utils import Snapshot

REVISTAS = [
    ("dyna", "DYNA", "https://revistas.unal.edu.co/index.php/dyna/oai"),
    ("ingeinv", "Ingeniería e Investigación", "https://revistas.unal.edu.co/index.php/ingeinv/oai"),
    ("energetica", "Energética", "https://revistas.unal.edu.co/index.php/energetica/oai"),
    ("reving", "Ingeniería (U. Distrital)", "https://revistas.udistrital.edu.co/index.php/reving/oai"),
    ("ingciencia", "Ingeniería y Ciencia (EAFIT)", "https://publicaciones.eafit.edu.co/index.php/ingciencia/oai"),
]
NS = {"o": "http://www.openarchives.org/OAI/2.0/",
      "oai_dc": "http://www.openarchives.org/OAI/2.0/oai_dc/",
      "dc": "http://purl.org/dc/elements/1.1/"}
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

ap = argparse.ArgumentParser()
ap.add_argument("--desde", type=int, default=2019)
ap.add_argument("--solo", help="clave de una revista")
args = ap.parse_args()
os.makedirs("data", exist_ok=True)

FIELDS = ["fuente", "revista", "oai_id", "fecha", "anio", "titulo", "titulo_en", "resumen_es", "resumen_en",
          "palabras_clave", "autores", "n_autores", "idioma", "licencia", "url", "n_palabras", "sha256_lote"]
OUT = "data/revistas.csv"
rows = []


def vals(md, tag):
    """Textos no vacíos de un campo Dublin Core (dc:<tag>) del registro.

    Args:
        md: el elemento oai_dc:dc del registro.
        tag: el campo, p. ej. "creator", "subject" o "rights".

    Returns:
        list[str]: los textos sin espacios a los lados, en su orden.
    """
    return [(e.text or "").strip() for e in md.findall(f"dc:{tag}", NS) if (e.text or "").strip()]


def by_lang(md, tag):
    """Valores de un campo Dublin Core por idioma (xml:lang); de cada idioma queda el primero.

    Args:
        md: el elemento oai_dc:dc del registro.
        tag: el campo, p. ej. "title" o "description".

    Returns:
        dict: idioma de dos letras ("xx" si no trae) -> texto con un solo espacio entre palabras.
    """
    out = {}
    for e in md.findall(f"dc:{tag}", NS):
        t = " ".join((e.text or "").split())
        if t:
            lang = (e.get(XML_LANG) or "").lower()[:2] or "xx"
            out.setdefault(lang, t)
    return out


for clave, nombre, ep in REVISTAS:
    if args.solo and args.solo != clave:
        continue
    snap = Snapshot("rev_" + clave)
    data, _ = snap.get(ep + "?verb=Identify")
    if not data:
        print(f"{nombre}: el endpoint no respondió a Identify ({ep}). Revise la URL.")
        continue
    url = ep + "?" + urllib.parse.urlencode({"verb": "ListRecords", "metadataPrefix": "oai_dc",
                                              "from": f"{args.desde}-01-01"})
    n = 0
    while url:
        data, _ = snap.get(url)
        if not data:
            print(f"  {nombre}: fallo en {url}")
            break
        sha = snap.done[url]["sha256"]
        root = ET.fromstring(data)
        err = root.find("o:error", NS)
        if err is not None:
            print(f"  {nombre}: OAI error {err.get('code')} — {err.text}")
            break
        for rec in root.findall(".//o:record", NS):
            hdr = rec.find("o:header", NS)
            if hdr is None or hdr.get("status") == "deleted":
                continue
            md = rec.find(".//oai_dc:dc", NS)
            if md is None:
                continue
            tit = by_lang(md, "title")
            desc = by_lang(md, "description")
            fecha = (vals(md, "date") or [""])[0][:10]
            autores = vals(md, "creator")
            res_es = desc.get("es", "")
            res_en = desc.get("en", "")
            if not res_es and not res_en and desc:
                res_es = next(iter(desc.values()))
            ids = [i for i in vals(md, "identifier") if i.startswith("http")]
            rows.append(dict(
                fuente="revistas", revista=nombre, oai_id=hdr.findtext("o:identifier", "", NS), fecha=fecha,
                anio=fecha[:4], titulo=tit.get("es") or next(iter(tit.values()), ""), titulo_en=tit.get("en", ""),
                resumen_es=res_es, resumen_en=res_en, palabras_clave="|".join(vals(md, "subject")),
                autores="|".join(autores), n_autores=len(autores), idioma="|".join(vals(md, "language")),
                licencia="|".join(vals(md, "rights")), url=ids[0] if ids else "",
                n_palabras=len((res_es or res_en).split()), sha256_lote=sha))
            n += 1
        tok = root.find(".//o:resumptionToken", NS)
        url = (ep + "?" + urllib.parse.urlencode({"verb": "ListRecords", "resumptionToken": tok.text.strip()})
               if tok is not None and (tok.text or "").strip() else None)
    print(f"{nombre}: {n} registros")

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
print("\nResumen por revista:", dict(collections.Counter(r["revista"] for r in rows)))
print("Licencias encontradas:", dict(collections.Counter(r["licencia"][:80] for r in rows).most_common(8)))
print(f"Tabla escrita en {OUT}")
