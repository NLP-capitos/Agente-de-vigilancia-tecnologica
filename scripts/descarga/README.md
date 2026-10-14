# Descarga de fuentes

Estos scripts bajan las seis fuentes del corpus a `data/` (que no se versiona). Corren desde la raíz del
repositorio con el entorno `NLP`. Los que consultan sitios web respetan `robots.txt`, esperan 3 s entre
peticiones al mismo sitio y guardan una copia exacta de cada respuesta en `data/raw/<fuente>/`, con su URL,
fecha y SHA-256 en `manifest.csv`. Si se interrumpen, se vuelven a correr y continúan donde quedaron.

| Script | Salida | Qué trae |
| --- | --- | --- |
| `fetch_creg_cno.py` | `data/creg.csv` | Resoluciones y circulares de la CREG, desde los listados por año del Gestor Normativo |
| `build_cno_html.py` | `data/cno.csv` | Acuerdos del CNO a partir de las páginas HTML ya guardadas (los PDF están bloqueados por `robots.txt`) |
| `fetch_revistas.py` | `data/revistas.csv` | Metadatos y resúmenes de DYNA, Ingeniería e Investigación y Energética (OAI-PMH) |
| `fetch_arxiv.py` | `data/arxiv_ics.csv` | 4.769 resúmenes de arXiv 2023–2026 con etiqueta débil por categoría |
| `fetch_openalex.py` | `data/openalex.csv` | 2.400 trabajos de OpenAlex en cuatro grupos de 600 (sección 2.5 de la propuesta) |
| `fetch_cisa.py` | `data/cisa.csv` | 3.950 avisos ICS de CISA en CSAF, fijados en el commit `1db4681` (requiere git) |
| `fetch_attack.py` | `data/ics-attack.json` | MITRE ATT&CK for ICS v19.2: base de conocimiento del agente, no se clasifica |
| `web_utils.py` | — | Funciones compartidas: robots.txt, pausa, instantánea y extracción de texto |

## Instantánea usada en el proyecto

| Fuente | Fecha | Comando |
| --- | --- | --- |
| CNO, revistas, arXiv, ATT&CK | 5–6 oct 2026 | Copiados de la instantánea original (`data/creg_cno.csv` trae los acuerdos del CNO) |
| CREG | 14 oct 2026 | `python scripts/descarga/fetch_creg_cno.py --solo creg --desde 2015 --hasta 2026 --max-docs 10000 --out data/creg.csv` |
| OpenAlex | 14 oct 2026 | `python scripts/descarga/fetch_openalex.py` |
| CISA | commit del 1 oct 2026 | `python scripts/descarga/fetch_cisa.py` |

La descarga de la CREG se cortó en unos 3.150 de 3.306 actos. No se reintentaron los fallidos: `data/creg.csv`
se armó con las páginas ya guardadas, agregando `--solo-cache` al mismo comando (3.074 actos).

Con `--solo creg`, use siempre `--out data/creg.csv`: la salida por defecto, `data/creg_cno.csv`, se
sobrescribiría y se perderían las filas del CNO.

Después de descargar, el corpus unificado se arma con `python -m vigilancia.build_corpus`.
