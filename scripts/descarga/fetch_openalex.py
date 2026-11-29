"""fetch_openalex.py — Trabajos de OpenAlex (datos CC0) para el frente de innovación en energía.

Uso (desde la raíz del repositorio):  python scripts/descarga/fetch_openalex.py  ->  data/openalex.csv

Cuatro grupos de 600 trabajos, como en la sección 2.5 de la propuesta:
  co_energia        autores en instituciones colombianas, tema principal en el campo Energía, 2024–2026, más recientes
  co_ing_electrica  autores colombianos, subcampo Ingeniería Eléctrica y Electrónica, 2025–2026, más recientes
  mundo_energia     campo Energía en el mundo, 2024–2026, más citados
  co_negativos      autores colombianos, Medicina o Ciencias Sociales, 2026, más recientes (ejemplos no relevantes)
Un trabajo que cae en varios grupos se conserva solo en el primero. Cada página de la API se guarda
en data/raw/openalex/ con su SHA-256 en manifest.csv (vía web_utils.Snapshot).
"""
import argparse
import csv
import json
import os
import urllib.parse

from web_utils import Snapshot

API = "https://api.openalex.org/works"
CO = "authorships.institutions.country_code:CO"
GROUPS = [  # (grupo, filtro, orden, etiqueta débil)
    ("co_energia", f"{CO},primary_topic.field.id:21,publication_year:2024-2026", "publication_date:desc", 1),
    ("co_ing_electrica", f"{CO},primary_topic.subfield.id:2208,publication_year:2025-2026", "publication_date:desc", 1),
    ("mundo_energia", "primary_topic.field.id:21,publication_year:2024-2026,has_abstract:true", "cited_by_count:desc", 1),
    ("co_negativos", f"{CO},primary_topic.field.id:27|33,publication_year:2026,has_abstract:true",
     "publication_date:desc", 0),
]
SELECT = ("id,doi,display_name,publication_date,publication_year,language,type,primary_topic,authorships,"
          "abstract_inverted_index,primary_location,best_oa_location,cited_by_count")
FIELDS = ["id", "grupo", "weak_label", "fecha", "anio", "titulo", "resumen", "idioma", "tipo", "tema", "subcampo",
          "campo", "instituciones_co", "paises", "cited_by_count", "doi", "url", "licencia_oa", "n_palabras"]

ap = argparse.ArgumentParser()
ap.add_argument("--por-grupo", type=int, default=600)
ap.add_argument("--out", default="data/openalex.csv")
args = ap.parse_args()


def abstract(inv):
    """Rearma el resumen: OpenAlex lo entrega como índice invertido {palabra: [posiciones]}.

    Args:
        inv: el índice invertido (o None si el trabajo no tiene resumen).

    Returns:
        str: las palabras en el orden de sus posiciones, o "" si no hay índice.
    """
    if not inv:
        return ""
    pos = {i: w for w, idx in inv.items() for i in idx}
    return " ".join(pos[i] for i in sorted(pos))


def row(w, grupo, label):
    """Fila del CSV para un trabajo de OpenAlex.

    La URL es el DOI, la página de su ubicación principal o, si no hay ninguna, el id de OpenAlex. instituciones_co
    son las instituciones colombianas de los autores.

    Args:
        w: el trabajo, tal como lo devuelve la API.
        grupo: nombre del grupo de muestreo.
        label: etiqueta débil del grupo (1 = energía o ingeniería eléctrica, 0 = negativo).

    Returns:
        dict: la fila, con las columnas de FIELDS (listas separadas por "|").
    """
    topic = w.get("primary_topic") or {}
    inst_co = sorted({i["display_name"] for a in w.get("authorships", []) for i in a.get("institutions", [])
                      if i.get("country_code") == "CO"})
    paises = sorted({c for a in w.get("authorships", []) for c in a.get("countries", [])})
    loc = w.get("primary_location") or {}
    oa = w.get("best_oa_location") or {}
    res = abstract(w.get("abstract_inverted_index"))
    return dict(id=w["id"].rsplit("/", 1)[-1], grupo=grupo, weak_label=label,
                fecha=w.get("publication_date") or "", anio=w.get("publication_year") or "",
                titulo=" ".join((w.get("display_name") or "").split()), resumen=" ".join(res.split()),
                idioma=w.get("language") or "", tipo=w.get("type") or "",
                tema=topic.get("display_name", ""), subcampo=(topic.get("subfield") or {}).get("display_name", ""),
                campo=(topic.get("field") or {}).get("display_name", ""),
                instituciones_co="|".join(inst_co), paises="|".join(paises),
                cited_by_count=w.get("cited_by_count", 0), doi=w.get("doi") or "",
                url=w.get("doi") or loc.get("landing_page_url") or w["id"],
                licencia_oa=oa.get("license") or "", n_palabras=len(res.split()))


def main():
    """Baja --por-grupo trabajos de cada grupo, página por página con el cursor de la API, y escribe el CSV."""
    snap = Snapshot("openalex")
    seen, rows = set(), []
    for grupo, filt, sort, label in GROUPS:
        n, cursor = 0, "*"
        while n < args.por_grupo and cursor:
            per_page = min(200, args.por_grupo - n)
            url = API + "?" + urllib.parse.urlencode({"filter": filt, "sort": sort, "per-page": per_page,
                                                      "cursor": cursor, "select": SELECT})
            data, _ = snap.get(url)
            if not data:
                print("FALLO", grupo, url)
                break
            page = json.loads(data)
            for w in page["results"]:
                if n >= args.por_grupo:
                    break
                n += 1
                wid = w["id"]
                if wid not in seen:
                    seen.add(wid)
                    rows.append(row(w, grupo, label))
            cursor = page["meta"].get("next_cursor") if page["results"] else None
        print(f"{grupo}: {n} trabajos (total único acumulado {len(rows)})")
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} trabajos -> {args.out}; con resumen: {sum(1 for r in rows if r['resumen'])}")


if __name__ == "__main__":
    main()
