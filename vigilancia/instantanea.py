"""Instantánea local de las fuentes para el nivel 2 (PLAN, "Instantánea para nivel 2").

Un sitio estático que el agente recorre como si fueran los portales reales, con fechas fijas para que cada sesión se
pueda repetir.

Estructura (en data/instantanea/, no se versiona):
  index.html                       lista de fuentes
  <fuente>/index.html              semanas con publicaciones (ISO, más reciente primero)
  <fuente>/<AAAA-Sss>.html         documentos publicados esa semana
  doc/<id>.html                    cada documento: título, fecha, fuente, enlace original y texto, con enlaces a
                                   las normas que cita (Resolución CREG N de AAAA, Acuerdo N del CNO) si están
Los documentos sin fecha quedan accesibles por enlace o búsqueda, pero no aparecen en las páginas semanales.

Servir:  python -m http.server 8090 --directory data/instantanea --bind 127.0.0.1
         (la lista blanca del agente solo contiene ese servidor; ver vigilancia/herramientas.py)
Uso:     python -m vigilancia.instantanea
"""
import argparse
import html
import re
import shutil
from pathlib import Path

import pandas as pd

from vigilancia.perfiles import RAIZ

NOMBRES = {"creg": "CREG: resoluciones y circulares", "cno": "CNO: acuerdos", "revistas": "Revistas colombianas",
           "arxiv": "arXiv", "openalex": "OpenAlex", "cisa": "CISA: avisos ICS"}
RE_CREG = re.compile(r"(Resoluci[oó]n|Circular)(?:\s+CREG)?\s+(?:No\.?\s*)?(\d{1,3}(?:[ .-]\d{2,3})?)\s+de\s+(\d{4})", re.I)
RE_CNO = re.compile(r"Acuerdo\s+(?:C\.?N\.?O\.?\s+)?(?:No\.?\s*)?(\d{2,4})\b", re.I)


def slug(doc_id):
    """Convierte un doc_id en nombre de archivo: minúsculas y "_" en lugar de los caracteres raros.

    Args:
        doc_id: identificador del documento.

    Returns:
        str: el nombre, sin extensión; es el mismo que usan los enlaces de la instantánea.
    """
    return re.sub(r"[^a-z0-9._-]", "_", doc_id.lower())


def numero(n):
    """Normaliza el número de un acto: '101 029' -> '101-29'; '015' -> '15'.

    Así se comparan los números de los actos con los doc_id.

    Args:
        n: el número como aparece en el texto o en el doc_id.

    Returns:
        str: el número sin ceros a la izquierda, con sus partes unidas por "-".
    """
    return "-".join(p.lstrip("0") or "0" for p in re.split(r"[ .-]", n) if p)


def indice_normas(corpus):
    """Índice de las normas de la CREG y del CNO que hay en el corpus, para enlazar las que se citan.

    Args:
        corpus: el corpus, con las columnas `fuente` y `doc_id`.

    Returns:
        dict: de ("creg", tipo, número, año) o ("cno", número) al doc_id de la norma.
    """
    idx = {}
    for d in corpus.loc[corpus["fuente"].isin(["creg", "cno"]), "doc_id"]:
        m = re.match(r"creg:(resolucion|circular)-(.+)-(\d{4})$", d)
        if m:
            idx[("creg", m.group(1), numero(m.group(2)), m.group(3))] = d
        m = re.match(r"cno:acuerdo-(\d+)$", d)
        if m:
            idx[("cno", str(int(m.group(1))))] = d
    return idx


def enlazar(texto, idx, propio):
    """Escapa el texto y convierte en enlace cada norma citada que esté en la instantánea.

    Args:
        texto: un párrafo del documento.
        idx: el índice de `indice_normas`.
        propio: doc_id del documento, que no se enlaza a sí mismo.

    Returns:
        str: el párrafo en HTML. Si dos citas se cruzan, se enlaza la que empieza primero.
    """
    partes, ultimo = [], 0
    marcas = []
    for m in RE_CREG.finditer(texto):
        tipo = "resolucion" if m.group(1).lower().startswith("resol") else "circular"
        d = idx.get(("creg", tipo, numero(m.group(2)), m.group(3)))
        if d and d != propio:
            marcas.append((m.start(), m.end(), d))
    for m in RE_CNO.finditer(texto):
        d = idx.get(("cno", str(int(m.group(1)))))
        if d and d != propio:
            marcas.append((m.start(), m.end(), d))
    for ini, fin, d in sorted(marcas):
        if ini < ultimo:
            continue
        partes.append(html.escape(texto[ultimo:ini]))
        partes.append(f'<a href="../doc/{slug(d)}.html">{html.escape(texto[ini:fin])}</a>')
        ultimo = fin
    partes.append(html.escape(texto[ultimo:]))
    return "".join(partes)


def pagina(titulo, cuerpo):
    """Arma una página HTML mínima, con el título también como encabezado.

    Args:
        titulo: título de la página (se escapa).
        cuerpo: HTML ya armado que va debajo del título.

    Returns:
        str: la página completa.
    """
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{html.escape(titulo)}</title></head>'
            f"<body><h1>{html.escape(titulo)}</h1>{cuerpo}</body></html>")


def main():
    """Genera la instantánea desde el corpus: una página por documento, por semana de cada fuente y los índices.

    Si la carpeta de salida ya existe, la borra y la vuelve a crear.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.parquet")
    ap.add_argument("--out", default="data/instantanea")
    args = ap.parse_args()

    corpus = pd.read_parquet(RAIZ / args.corpus)
    corpus["fecha"] = pd.to_datetime(corpus["fecha"])
    iso = corpus["fecha"].dt.isocalendar()
    corpus["semana"] = (iso["year"].astype("string") + "-S" + iso["week"].astype("string").str.zfill(2))
    out = RAIZ / args.out
    if out.exists():
        shutil.rmtree(out)
    (out / "doc").mkdir(parents=True)
    idx = indice_normas(corpus)

    for d in corpus.itertuples():
        fecha = d.fecha.date().isoformat() if pd.notna(d.fecha) else "sin fecha"
        parrafos = "".join(f"<p>{enlazar(p, idx, d.doc_id)}</p>" for p in re.split(r"\n\s*\n|(?<=\.)\s{2,}", d.texto) if p.strip())
        cuerpo = (f'<p class="meta">Fuente: {d.fuente} · Fecha: {fecha} · <a href="{html.escape(d.url)}">original</a> · '
                  f'id: {d.doc_id}</p>' + (f"<p><em>{html.escape(d.resumen)}</em></p>" if isinstance(d.resumen, str) and d.resumen else "") + parrafos)
        (out / "doc" / f"{slug(d.doc_id)}.html").write_text(pagina(d.titulo, cuerpo), encoding="utf-8")

    fuentes = []
    for f, g in corpus[corpus["fecha"].notna()].groupby("fuente", observed=True):
        (out / f).mkdir()
        semanas = sorted(g["semana"].unique(), reverse=True)
        for s in semanas:
            docs = g[g["semana"] == s].sort_values("fecha")
            items = "".join(f'<li>{r.fecha.date()} · <a href="../doc/{slug(r.doc_id)}.html">{html.escape(r.titulo)}</a></li>'
                            for r in docs.itertuples())
            (out / f / f"{s}.html").write_text(pagina(f"{NOMBRES[f]} · semana {s}", f"<ul>{items}</ul>"), encoding="utf-8")
        items = "".join(f'<li><a href="{s}.html">{s}</a> ({int((g["semana"] == s).sum())})</li>' for s in semanas)
        (out / f / "index.html").write_text(pagina(NOMBRES[f], f"<ul>{items}</ul>"), encoding="utf-8")
        fuentes.append(f'<li><a href="{f}/index.html">{NOMBRES[f]}</a></li>')
    (out / "index.html").write_text(pagina("Fuentes en lista blanca", f"<ul>{''.join(fuentes)}</ul>"), encoding="utf-8")
    n_enl = sum(1 for p in (out / "doc").glob("*.html") if 'href="../doc/' in p.read_text(encoding="utf-8"))
    print(f"{len(corpus)} documentos, {sum(1 for _ in out.rglob('*.html'))} páginas en {out}; "
          f"{n_enl} documentos con enlaces a normas citadas")


if __name__ == "__main__":
    main()
