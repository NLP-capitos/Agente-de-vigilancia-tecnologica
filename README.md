# Agente de vigilancia tecnológica para el sector eléctrico colombiano

Proyecto de ISIS-4221 (Universidad de los Andes, 2026-2). Un agente basado en un LLM decide qué documentos
externos (normativa, literatura científica y avisos de ciberseguridad) son relevantes para una empresa del
sector eléctrico según su perfil, justifica la decisión con fragmentos del documento y avisa al responsable.
Se compara con tres líneas base sobre un conjunto anotado de 600 documentos.

- Propuesta: [docs/propuesta.pdf](docs/propuesta.pdf)
- Plan de construcción (14 oct – 10 nov): [docs/PLAN.md](docs/PLAN.md)
- Esquema del corpus: [docs/esquema_corpus.md](docs/esquema_corpus.md)
- Guía de anotación: [docs/guia_anotacion.md](docs/guia_anotacion.md)

## Estructura

| Carpeta | Contenido |
| --- | --- |
| `perfiles/` | Perfiles A (transmisión y distribución) y B (generación), congelados; taxonomía y léxico de E1 |
| `config/` | Parámetros del muestreo y de la app de anotación |
| `scripts/descarga/` | Descarga de las seis fuentes a `data/` ([README](scripts/descarga/README.md)) |
| `vigilancia/` | Corpus, enfoques (E1 palabras clave, E3 similitud semántica), formato de predicción y muestreo |
| `anotacion/` | App de anotación en Streamlit |
| `anotaciones/` | Asignación de documentos por anotador (los CSV de etiquetas no se versionan) |
| `data/` | Datos y corpus. No se versiona, salvo `data/muestra.csv` |

## Reproducir

Entorno conda `NLP` (Python 3.11) con `pip install -r requirements.txt`. Desde la raíz del repositorio:

```
python -m vigilancia.build_corpus      # data/*.csv -> data/corpus.parquet (17.509 documentos)
python -m vigilancia.e1_lexico         # -> predicciones/e1.jsonl
python -m vigilancia.e3_semantico      # -> predicciones/e3.jsonl (GPU recomendada)
python -m vigilancia.sampling          # -> data/muestra.csv, data/muestra.parquet, anotaciones/asignacion.csv
```

El muestreo usa la semilla de `config/muestreo.yaml`: con el mismo corpus produce siempre la misma muestra.

## Anotar

Paso a paso para anotadores, sin reconstruir nada: [ANOTAR.md](ANOTAR.md). Los textos de los 600 documentos
(`data/muestra.parquet`, ~1,5 MB) vienen en el repositorio. Con el entorno del proyecto activo (el Python base
de Anaconda trae un pyarrow viejo que no lee el archivo):

```
conda activate NLP
streamlit run anotacion/app.py -- --anotador <shaiel|santiago|wilson>
```

Las etiquetas se guardan en `anotaciones/<anotador>.csv`, que cada quien entrega al frente A. Nadie ve las
etiquetas de los demás: el acuerdo entre anotadores se calcula antes del consenso.
