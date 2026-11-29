"""Descarga reproducible de metadatos de arXiv (CC0) para el corpus del proyecto.

Uso: python fetch_arxiv.py  ->  data/arxiv_ics.csv
Solo libreria estandar. Respeta el limite de arXiv: una peticion cada 3 s (https://info.arxiv.org/help/api/tou.html).
Diseno de muestreo: 15 trimestres (2023-T1 a 2026-T3) x 7 grupos, con una cuota fija por trimestre y grupo,
ordenados por fecha de envio descendente dentro de cada trimestre. Un articulo que cae en varios grupos se conserva solo en el primero.
"""
import csv, os, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

NS = {'a': 'http://www.w3.org/2005/Atom', 'x': 'http://arxiv.org/schemas/atom'}
API = 'http://export.arxiv.org/api/query'
GROUPS = [  # (grupo, consulta, cuota por trimestre, etiqueta debil)
    ('P_eess.SY', 'cat:eess.SY', 100, 1),
    ('P_physics.app-ph', 'cat:physics.app-ph', 60, 1),
    ('P_cs.CR_ICS', 'cat:cs.CR AND (abs:"industrial control" OR abs:SCADA OR abs:"smart grid" OR abs:"power grid")', 40, 1),
    ('N_cs.CV', 'cat:cs.CV', 35, 0),
    ('N_q-bio.NC', 'cat:q-bio.NC', 35, 0),
    ('N_astro-ph.GA', 'cat:astro-ph.GA', 35, 0),
    ('N_econ.GN', 'cat:econ.GN', 35, 0),
]
LAST_DAY = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def quarters():
    """Trimestres del muestreo, de 2023-T1 a 2026-T3 (15 en total).

    Yields:
        tuple: (año, trimestre de 1 a 4, inicio, fin), con inicio y fin en el formato de fecha de arXiv
        (AAAAMMDDhhmm), listos para submittedDate.
    """
    for y in range(2023, 2027):
        for q in range(4):
            if y == 2026 and q == 3:
                return
            m1, m2 = 3 * q + 1, 3 * q + 3
            yield y, q + 1, f'{y}{m1:02d}010000', f'{y}{m2:02d}{LAST_DAY[m2 - 1]}2359'


def parse(xml_bytes, group, label):
    """Lee una respuesta Atom de la API de arXiv.

    Args:
        xml_bytes: la respuesta de la API.
        group: nombre del grupo de muestreo (p. ej. "P_eess.SY").
        label: etiqueta débil del grupo (1 = posiblemente relevante, 0 = lejano).

    Yields:
        dict: una fila por artículo con id (sin la versión), published, title, abstract, primary_category,
        categories (separadas por "|"), n_authors, sample_group y weak_label.
    """
    root = ET.fromstring(xml_bytes)
    for e in root.findall('a:entry', NS):
        aid = e.find('a:id', NS).text.replace('http://arxiv.org/abs/', '')
        aid = aid.rsplit('v', 1)[0] if 'v' in aid.split('/')[-1] else aid
        cats = [c.get('term') for c in e.findall('a:category', NS)]
        prim = e.find('x:primary_category', NS)
        yield dict(id=aid, published=e.find('a:published', NS).text[:10],
                   title=' '.join(e.find('a:title', NS).text.split()),
                   abstract=' '.join(e.find('a:summary', NS).text.split()),
                   primary_category=prim.get('term') if prim is not None else cats[0],
                   categories='|'.join(cats), n_authors=len(e.findall('a:author', NS)),
                   sample_group=group, weak_label=label)


def main(out='data/arxiv_ics.csv'):
    """Descarga cada grupo en cada trimestre y escribe el CSV.

    Cada consulta se intenta hasta 4 veces, con esperas que crecen; si las 4 fallan, se avisa y se sigue.

    Args:
        out: CSV de salida.
    """
    os.makedirs(os.path.dirname(out), exist_ok=True)
    seen, rows = set(), []
    for group, cat, n, label in GROUPS:
        for y, q, d1, d2 in quarters():
            query = f'{cat} AND submittedDate:[{d1} TO {d2}]'
            url = API + '?' + urllib.parse.urlencode({'search_query': query, 'start': 0, 'max_results': n,
                                                      'sortBy': 'submittedDate', 'sortOrder': 'descending'})
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(url, timeout=60) as r:
                        data = r.read()
                    break
                except Exception:
                    time.sleep(5 * (attempt + 1))
            else:
                print('FALLO', group, y, q); continue
            for row in parse(data, group, label):
                if row['id'] not in seen:
                    seen.add(row['id']); rows.append(row)
            time.sleep(3.2)
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print(len(rows), 'registros ->', out)


if __name__ == '__main__':
    main()
