# Esquema de `data/corpus.parquet`

Versión del 14 de octubre de 2026. Estado: **implementado** en `vigilancia/build_corpus.py` (decisiones en §5, resultado en §6).

## 1. Cómo están guardadas hoy las fuentes

Origen revisado: `T:\Proyectos\NLP\Proyecto` (instantánea del 5–6 oct 2026).

| Fuente | Archivo | Filas | Columnas originales | En la propuesta | Problemas |
| --- | --- | --- | --- | --- | --- |
| CREG | `data/creg.csv` (re-descarga del 14 oct; antes `creg_cno.csv` con 234) | 3.074 actos 2015–2026 (1.737 resoluciones, 1.337 circulares) de 3.306 en los listados por año | fuente, entidad, tipo_acto, numero, anio, fecha, titulo, url, idioma, n_palabras, sha256, archivo, texto | 1.120 actos, 2015–2026 | La descarga original se detuvo en 234 (ver §5.1). `titulo` es siempre "Gestor Normativo Alejandría 2.0". `anio` viene como `2026.0`. 11 circulares sin fecha |
| CNO | mismo CSV (`fuente=cno`) | 443, de ellos 281 acuerdos | igual | 281 acuerdos | 162 no son acuerdos (cartas, actas…). 38 acuerdos sin fecha. `numero` como `2221.0`. El texto viene del HTML, no del PDF |
| Revistas | `data/original/revistas.csv` | 3.322 (DYNA 2.489, Ing. e Inv. 825, Energética 8) | fuente, revista, oai_id, fecha, anio, titulo, titulo_en, resumen_es, resumen_en, palabras_clave, autores, n_autores, idioma, licencia, url, n_palabras, sha256_lote | 3.322 | `idioma` de OAI no sirve (marca `eng` artículos con título y resumen en español). Licencia mezclada con texto de derechos de autor. 1 fila con mojibake (`â€™`) |
| arXiv | `data/original/arxiv_ics.csv` | 4.769 | id, published, title, abstract, primary_category, categories, n_authors, sample_group, weak_label | 4.769 | Sin URL (se arma con el id). Sin licencia por fila (metadatos CC0) |
| OpenAlex | `data/openalex.csv` (`scripts/descarga/fetch_openalex.py`, 14 oct) | 2.400 (2.150 con resumen) | id, grupo, weak_label, fecha, anio, titulo, resumen, idioma, tipo, tema, subcampo, campo, instituciones_co, paises, cited_by_count, doi, url, licencia_oa, n_palabras | 2.400 trabajos | 250 sin resumen (grupos colombianos), como en la propuesta |
| CISA | `data/cisa.csv` (`scripts/descarga/fetch_cisa.py`, commit `1db4681`) | 3.950 (980 con sector Energy) | id, fecha, anio, titulo, resumen, texto, sectors, countries, vendors, cvss_max, cvss_version, cwes, cves, url, archivo, n_palabras | 3.950 avisos | Sectores en texto libre: se normalizan a los 16 de CISA |
| ATT&CK ICS | `data/ics-attack.json` | 97 técnicas, 52 mitigaciones | STIX | base de conocimiento | No se clasifica: no entra al corpus |

Ojo: en la carpeta original, los `data/*.csv` de la raíz (fuera de `original/`) **no** sirven para el corpus: un script de limpieza los recortó y balanceó 50/50 con palabras clave (revistas 3.322 → 793, arXiv 4.769 → 1.940) y quitó la normativa "solo gas". Usarlos sesgaría el muestreo y quitaría justo los negativos que necesita PI2. Al repositorio se copiaron las versiones de `original/`.

## 2. Esquema propuesto

Una fila por documento clasificable. Columnas fijas para todo lo que usan el muestreo, los enfoques y la evaluación; lo propio de cada fuente va en `metadatos`.

| Columna | Tipo (Arrow) | Nulo | Descripción |
| --- | --- | --- | --- |
| `doc_id` | string | no | Identificador estable y legible: `<fuente>:<id nativo>`. Ver §3 |
| `fuente` | category | no | `creg`, `cno`, `revistas`, `arxiv`, `openalex`, `cisa` |
| `estrato` | category | no | Estrato de muestreo: `normativa` (creg + cno), `revistas`, `arxiv`, `openalex`, `cisa` |
| `idioma` | category | no | `es` o `en`: idioma del `texto` que efectivamente se guarda, no el de los metadatos |
| `fecha` | date32 | sí | Fecha de publicación o expedición |
| `anio` | int16 | sí | Año; se llena aunque falte `fecha` (sirve para la robustez temporal) |
| `titulo` | string | no | Título en el idioma de `texto` |
| `resumen` | string | sí | Lo que lee la ablación "solo título y resumen": epígrafe "Por la cual…" en normativa, resumen en revistas/arXiv/OpenAlex, sumario en CISA |
| `texto` | string | no | Texto completo que se clasifica (normativa: acto completo; revistas, arXiv, OpenAlex: resumen; CISA: sumario + descripciones de vulnerabilidades) |
| `n_palabras` | int32 | no | Palabras de `texto` |
| `url` | string | no | Enlace canónico al documento |
| `licencia` | string | sí | Licencia normalizada: `Ley 23/1982 art. 41`, `CC BY-NC-ND 4.0`, `CC BY 4.0`, `CC0`, `US Gov / TLP:WHITE` |
| `sha256` | string | sí | Hash de la copia guardada en la instantánea (solo normativa; el hash del lote de revistas va en `metadatos.sha256_lote`) |
| `etiqueta_debil` | int8 | sí | 1/0 derivada de metadatos para E2 (ver §4); nulo si la fuente no la define |
| `metadatos` | string (JSON) | no | Campos propios de la fuente, Tabla 2 de la propuesta (ver §4) |

Uso `metadatos` como JSON en texto y no como `struct` de Arrow porque cada fuente tiene campos distintos; así el archivo se lee igual con pandas, polars o DuckDB.

## 3. Mapeo por fuente

| Fuente | `doc_id` | Filtro | `titulo` / `resumen` / `texto` | `idioma` |
| --- | --- | --- | --- | --- |
| CREG | `creg:resolucion-0101-2026` | tipo_acto ∈ {resolución, circular}; se conservan las de gas (§5.3) | `titulo` = "Resolución CREG 101 de 2026. " + epígrafe "Por la cual…"; las circulares no tienen epígrafe y usan la primera frase tras el encabezado; `resumen` = epígrafe o esa frase; `texto` = texto | `es` |
| CNO | `cno:acuerdo-2221` | solo `tipo_acto = acuerdo` (281) | `titulo` sin el sufijo "\| Consejo…"; `resumen` = "Por el cual…" del título; `texto` = texto | `es` |
| Revistas | `revistas:dyna-9551` (del `oai_id`) | con al menos un resumen | Si hay `resumen_es`: título y resumen en español; si no, en inglés | `es` si hay resumen en español, si no `en` |
| arXiv | `arxiv:2304.00169` | ninguno | title / abstract / abstract | `en` |
| OpenAlex | `openalex:W4391234567` | con resumen, en español o inglés (se descartan 26 en otros idiomas) | title / abstract / abstract | el de OpenAlex; si falta (~440), se detecta por palabras vacías |
| CISA | `cisa:icsa-24-123-01` | con texto más allá del CVSS o el CVE (con el texto de CSAF no quedó ninguno por descartar) | título del aviso; sumario; sumario + descripciones | `en` |

Limpieza común: reparar mojibake (`â€™` → `’`), normalizar espacios, `anio` a entero, quitar duplicados por `url` y por `sha256`.

## 4. Contenido de `metadatos` y `etiqueta_debil`

| Fuente | `metadatos` | `etiqueta_debil` |
| --- | --- | --- |
| CREG / CNO | `entidad`, `tipo_acto`, `numero`, `archivo_raw`, `menciona_gas`, `solo_gas` (CREG; sin contar el nombre "Energía y Gas" del encabezado) | nula (todo es del sector; E2 usa `tipo_acto` y `menciona_gas` como rasgos) |
| Revistas | `revista`, `oai_id`, `palabras_clave` (lista), `autores` (lista), `titulo_en`, `resumen_en`, `idioma_oai` | 1 si las palabras clave contienen el léxico eléctrico |
| arXiv | `primary_category`, `categories` (lista), `sample_group`, `n_authors` | `weak_label` original |
| OpenAlex | `grupo`, `tema`, `campo`, `instituciones_co` (lista), `tipo`, `doi` | 1 en los grupos de energía e ingeniería eléctrica, 0 en medicina y ciencias sociales |
| CISA | `sectors` (lista), `countries` (lista), `vendors`, `cvss_max`, `cvss_version`, `cwes` (lista), `cves` (lista) | 1 si `sectors` incluye Energy |

## 5. Decisiones (confirmadas el 14 oct)

1. **CREG**: se volvió a descargar 2015–2026. El crawler original solo veía los actos recientes porque el Gestor carga por JavaScript el listado de cada año (`resoluciones_por_orden_cronologico_<año>.html`, `circulares_por_orden_cronologico_<año>.html`). `fetch_creg_cno.py` ahora pide esos listados directamente y tiene `--out` para no borrar las filas del CNO. Los listados traen unos 3.300 actos (incluye resoluciones particulares), más que los 1.120 de la propuesta; se conservan todos en el corpus y la cifra se actualiza en el informe.
2. **OpenAlex y CISA**: descargados con `fetch_openalex.py` y `fetch_cisa.py` (ver `scripts/descarga/README.md`).
3. **Gas natural y GLP en CREG**: se conservan en el corpus. No se etiquetan como negativos de forma automática: entran al muestreo como cualquier acto y los anotadores los califican. Se espera que casi todos queden en 1–2 para ambos perfiles, lo que los hace negativos difíciles (vocabulario regulatorio igual al eléctrico). `metadatos.menciona_gas` permite analizarlos aparte.
4. **Revistas antes de 2019**: quedan en el corpus; el filtro "desde 2019" se aplica solo al muestreo.
5. **Datos fuera de git**: `data/` está en `.gitignore`, salvo `data/muestra.csv`. DYNA es CC BY-NC-ND: su texto solo se redistribuye sin modificar y con atribución.

## 6. Resultado (14 oct 2026)

`python -m vigilancia.build_corpus` → 17.509 documentos (7.046 en español).

| Estrato | Documentos | Español | Inglés |
| --- | --- | --- | --- |
| normativa (CREG 3.074 + CNO 281) | 3.355 | 3.355 | 0 |
| revistas | 3.312 | 3.296 | 16 |
| arxiv | 4.769 | 0 | 4.769 |
| openalex | 2.123 | 395 | 1.728 |
| cisa | 3.950 | 0 | 3.950 |

La descarga de la CREG se cortó en ~3.150 de 3.306; por decisión del equipo no se reintentaron los fallidos y `data/creg.csv` se armó con las páginas ya guardadas (`fetch_creg_cno.py --solo-cache`).
