"""fetch_cisa.py — Avisos ICS de CISA en formato CSAF (obra del gobierno de EE. UU., TLP:WHITE).

Uso (desde la raíz del repositorio):  python scripts/descarga/fetch_cisa.py  ->  data/cisa.csv

Clona github.com/cisagov/CSAF de forma parcial (solo los JSON de csaf_files/OT/white) en
data/raw/cisa_csaf y fija el commit de la instantánea (1db4681, 1 oct 2026, el que cita la propuesta).
Así cualquiera reconstruye exactamente los mismos 3.950 avisos. Requiere git.
"""
import argparse
import csv
import glob
import json
import os
import re
import subprocess

REPO = "https://github.com/cisagov/CSAF"
COMMIT = "1db46812c0ed0576c4f258184ef584760a753a4e"
FIELDS = ["id", "fecha", "anio", "titulo", "resumen", "texto", "sectors", "countries", "vendors", "cvss_max",
          "cvss_version", "cwes", "cves", "url", "archivo", "n_palabras"]

ap = argparse.ArgumentParser()
ap.add_argument("--dir", default="data/raw/cisa_csaf")
ap.add_argument("--out", default="data/cisa.csv")
args = ap.parse_args()


def git(*a):
    """Corre un comando de git dentro de la carpeta del clon (--dir).

    Args:
        *a: los argumentos de git, p. ej. "checkout", COMMIT.

    Raises:
        subprocess.CalledProcessError: si git termina con error (check=True: la descarga se detiene).
    """
    subprocess.run(["git", "-C", args.dir, *a], check=True)


def checkout():
    """Deja en --dir los JSON de csaf_files/OT/white tal como estaban en COMMIT.

    Si no hay clon, lo crea sin bajar contenidos (--filter=blob:none); el sparse-checkout baja solo esos JSON.

    Raises:
        subprocess.CalledProcessError: si falla algún comando de git.
    """
    if not os.path.isdir(os.path.join(args.dir, ".git")):
        subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout", REPO, args.dir], check=True)
    git("sparse-checkout", "set", "--no-cone", "csaf_files/OT/white/**/*.json")
    git("-c", "advice.detachedHead=false", "checkout", COMMIT)


def notes(doc, title):
    """Textos de las notas del documento CSAF que tienen ese título.

    Args:
        doc: la sección "document" del CSAF.
        title: título de la nota, p. ej. "Critical infrastructure sectors".

    Returns:
        list[str]: los textos, en su orden.
    """
    return [n["text"] for n in doc.get("notes", []) if n.get("title") == title]


def split_list(texts):
    """Parte textos con valores separados por comas o punto y coma.

    'Energy, Critical Manufacturing' -> ['Energy', 'Critical Manufacturing']

    Args:
        texts: lista de textos.

    Returns:
        list[str]: los valores sin repetir y en orden alfabético.
    """
    return sorted({p.strip() for t in texts for p in t.replace(";", ",").split(",") if p.strip()})


# Los 16 sectores de infraestructura crítica de CISA (más "Multiple"); el texto libre del aviso
# trae variantes como "and Energy", "Energy Sector" o "Chemical and Energy".
SECTORS = {
    "Chemical": r"chemical", "Commercial Facilities": r"commercial", "Communications": r"communication",
    "Critical Manufacturing": r"manufacturing", "Dams": r"\bdams?\b", "Defense Industrial Base": r"defen[cs]e",
    "Emergency Services": r"emergency", "Energy": r"energy", "Financial Services": r"financ",
    "Food and Agriculture": r"food|agricultur", "Government Facilities": r"government",
    "Healthcare and Public Health": r"health", "Information Technology": r"information technology|\bit\b",
    "Nuclear Reactors, Materials, and Waste": r"nuclear", "Transportation Systems": r"transportation",
    "Water and Wastewater Systems": r"water", "Multiple": r"multiple",
}


def sectors(texts):
    """Sectores de infraestructura crítica que menciona el aviso, con su nombre oficial (SECTORS).

    Args:
        texts: los textos de la nota "Critical infrastructure sectors".

    Returns:
        list[str]: los sectores encontrados, en orden alfabético.
    """
    t = " ".join(texts).lower()
    return sorted(s for s, pat in SECTORS.items() if re.search(pat, t))


def vendors(tree):
    """Fabricantes del aviso: las ramas de categoría "vendor" del primer nivel del árbol de productos.

    Args:
        tree: la sección "product_tree" del CSAF.

    Returns:
        list[str]: los fabricantes sin repetir, en orden alfabético.
    """
    return sorted({b.get("name", "") for b in tree.get("branches", []) if b.get("category") == "vendor"})


def parse(path):
    """Lee un aviso CSAF y arma su fila del CSV.

    El texto es el resumen más los resúmenes y descripciones de cada vulnerabilidad. cvss_max es el puntaje base
    más alto (v3 o v2) y cvss_version, "3" si hay alguno v3. Si el aviso no trae su URL de cisa.gov, se arma con
    el id.

    Args:
        path: ruta del JSON.

    Returns:
        dict: la fila, con las columnas de FIELDS (listas separadas por "|").
    """
    d = json.load(open(path, encoding="utf-8"))
    doc, vulns = d["document"], d.get("vulnerabilities", [])
    tr = doc["tracking"]
    resumen = " ".join(n["text"] for n in doc.get("notes", []) if n.get("category") == "summary")
    vtext = [n["text"] for v in vulns for n in v.get("notes", []) if n.get("category") in ("summary", "description")]
    scores, version = [], ""
    for v in vulns:
        for s in v.get("scores", []):
            if "cvss_v3" in s:
                scores.append(s["cvss_v3"].get("baseScore"))
                version = "3"
            elif "cvss_v2" in s:
                scores.append(s["cvss_v2"].get("baseScore"))
                version = version or "2"
    scores = [x for x in scores if x is not None]
    url = next((r["url"] for r in doc.get("references", []) if r.get("category") == "self"
                and "cisa.gov" in r.get("url", "") and not r["url"].endswith(".json")), "")
    texto = " ".join(" ".join([resumen] + vtext).split())
    fecha = tr.get("initial_release_date", "")[:10]
    return dict(id=tr["id"], fecha=fecha, anio=fecha[:4], titulo=" ".join(doc["title"].split()),
                resumen=" ".join(resumen.split()), texto=texto,
                sectors="|".join(sectors(notes(doc, "Critical infrastructure sectors"))),
                countries="|".join(split_list(notes(doc, "Countries/areas deployed"))),
                vendors="|".join(vendors(d.get("product_tree", {}))),
                cvss_max=max(scores) if scores else "", cvss_version=version,
                cwes="|".join(sorted({v["cwe"]["id"] for v in vulns if v.get("cwe")})),
                cves="|".join(sorted({v["cve"] for v in vulns if v.get("cve")})),
                url=url or f"https://www.cisa.gov/news-events/ics-advisories/{tr['id'].lower()}",
                archivo=os.path.relpath(path, "data").replace("\\", "/"), n_palabras=len(texto.split()))


def main():
    """Fija la instantánea del repositorio, lee todos los avisos y escribe el CSV (--out)."""
    checkout()
    files = sorted(glob.glob(os.path.join(args.dir, "csaf_files/OT/white/*/*.json")))
    rows = [parse(f) for f in files]
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    energia = sum(1 for r in rows if "Energy" in r["sectors"].split("|"))
    print(f"{len(rows)} avisos -> {args.out}; con sector Energy: {energia}")


if __name__ == "__main__":
    main()
