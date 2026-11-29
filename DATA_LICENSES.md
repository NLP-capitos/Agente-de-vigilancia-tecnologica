# Licencias de los datos

El código del repositorio va con la licencia de [LICENSE](LICENSE). **Esa licencia no cubre los documentos**: cada uno
conserva la licencia de su fuente original. Este archivo resume esas licencias según la propuesta del proyecto
([docs/propuesta.pdf](docs/propuesta.pdf), Tabla 1 y secciones 2.2 a 2.7), dice qué se comparte en el repositorio y en
el zip de datos (`datos_vigilancia.zip`) y marca con **[VERIFICAR]** o **[PENDIENTE]** lo que falta revisar o decidir.
El zip trae una copia de este archivo al final de su `LEEME_DATOS.md`.

Esto no es asesoría legal. Si va a reutilizar los datos, revise los términos de cada fuente.

## 1. Fuentes

Conteos del corpus (`data/corpus.parquet`, 17.509 documentos). La licencia de cada registro de revista sale de su propio
campo `dc:rights` (OAI-PMH).

| Fuente | Qué se usa | Licencia o condición | Qué hay que hacer al reutilizar |
| --- | --- | --- | --- |
| **CREG**, Gestor Normativo | 3.074 resoluciones y circulares, 2015–2026 | Actos oficiales. El artículo 41 de la Ley 23 de 1982 permite reproducirlos, con la obligación de ajustarse a la edición oficial | Citar la fuente y el enlace oficial. El texto del corpus es una extracción del HTML: no reemplaza la edición oficial |
| **CNO**, portal de acuerdos | 281 acuerdos técnicos, 1995–2026 | Tratados como actos oficiales (Ley 23 de 1982, art. 41), igual que en la propuesta. **[VERIFICAR]** que esa norma cubra los acuerdos del CNO, que no es una entidad del Estado como la CREG | Igual que la CREG. El texto viene de las páginas HTML: los PDF están bloqueados por `robots.txt` y no se bajaron |
| **DYNA** (Universidad Nacional) | Título y resumen de 2.479 artículos | **CC BY-NC-ND 4.0**: se puede compartir sin fines comerciales, sin modificar y con atribución | Atribuir (autores, título, revista, enlace y licencia). No usar con fines comerciales. No distribuir versiones modificadas |
| **Ingeniería e Investigación** (Universidad Nacional) | Título y resumen de 825 artículos | **CC BY 4.0** | Atribuir (autores, título, revista, enlace y licencia) |
| **Energética** (Universidad Nacional) | Título y resumen de 8 artículos | Los 8 registros dicen "derechos de autor" (2016 o 2017), no una licencia abierta. **[VERIFICAR]** si se pueden redistribuir; no entran a ninguna muestra | Si no se puede, quitarlos del corpus y de `data/raw/rev_energetica/` antes de compartir el zip |
| **arXiv** | Metadatos y resumen de 4.769 artículos, 2023–2026 | **CC0 1.0** para los metadatos: arXiv aplica la dedicación CC0 a todos los metadatos | Ninguna obligación; se agradece citar arXiv. Los artículos completos tienen su propia licencia y **no** se usan |
| **OpenAlex** | 2.400 trabajos bajados (metadatos y resumen), 2024–2026; 2.123 en el corpus | **CC0** (datos de OpenAlex, según la propuesta [14]) | Ninguna obligación; se agradece citar OpenAlex. Ojo: OpenAlex reconstruye los resúmenes desde los de las editoriales, y algunas editoriales pueden reclamar derechos sobre ellos |
| **CISA**, avisos ICS en CSAF | 3.950 avisos, repositorio `cisagov/CSAF`, commit `1db4681` (1 oct 2026) | Obra del gobierno de EE. UU., de uso libre. Marcados TLP:WHITE (hoy TLP:CLEAR): sin restricción de difusión | Citar CISA y el aviso. El repositorio no tiene un archivo de licencia propio (revisado el 21 nov 2026) |
| **MITRE ATT&CK for ICS** v19.2 | 149 pasajes (técnicas y mitigaciones) que el agente consulta. No se clasifican | Licencia gratuita de MITRE con aviso de copyright (sección 3) | Conservar el aviso de copyright y el texto de la licencia en toda copia |

Revistas de la descarga que **no** entran al corpus: Ingeniería (U. Distrital), cuyo servidor respondió con error, e
Ingeniería y Ciencia (EAFIT), que no devolvió registros desde 2022. En `data/raw/` solo quedan sus respuestas, sin
artículos. La propuesta usa solo DYNA, Ingeniería e Investigación y Energética.

## 2. Qué se comparte y dónde

### En el repositorio

Se versiona solo la muestra, para que se pueda anotar y evaluar sin el zip:

| Archivo | Contenido | Documentos por licencia |
| --- | --- | --- |
| `data/muestra.csv` | Los 600 documentos de la muestra: identificador, fuente, estrato, peso y partición. Sin textos | — |
| `data/muestra.parquet` | Lo mismo con título, resumen, texto, fecha y enlace | CREG 115 y CNO 60 (actos oficiales); DYNA 102 (CC BY-NC-ND 4.0); Ingeniería e Investigación 23 (CC BY 4.0); arXiv 100 (CC0); OpenAlex 75 (CC0); CISA 125 (gobierno de EE. UU.) |
| `data/muestra_extra.csv`, `data/muestra_extra.parquet` | Muestra extra de 200, igual estructura | CREG 38 y CNO 20; DYNA 30; Ingeniería e Investigación 12; arXiv 33; OpenAlex 25; CISA 42 |

Los textos van **tal como se publicaron**: solo se corrigió la codificación (ftfy) y se unieron los espacios en blanco.
No se traducen, resumen ni recortan. Esto es lo que permite incluir los registros de DYNA (sin obras derivadas).

La distribución de la muestra es **sin fines comerciales**, por los registros de DYNA. Quien la reutilice con fines
comerciales debe quitar esos 132 registros.

Las muestras traen el enlace original (`url`) pero no los autores ni la licencia de cada registro. El zip trae esa
atribución (`data/atribucion_revistas.csv`, abajo). **[PENDIENTE]** Para que el repositorio la cumpla también sin el
zip, versionar un recorte de ese archivo con los 167 registros de revista de las dos muestras (132 de DYNA y 35 de
Ingeniería e Investigación).

### En el zip de datos (`datos_vigilancia.zip`)

Lo arma `python scripts/empaquetar_datos.py` (con `--solo-listar` dice qué entra y cuánto pesa, sin crear nada). Se
comparte con el profesor o por enlace, **sin fines comerciales** por los registros de DYNA.

| Parte | Qué trae | Licencia |
| --- | --- | --- |
| originales | Respuestas descargadas tal cual (`data/raw/`), con URL, fecha y SHA-256 en cada `manifest.csv`; `data/ics-attack.json` (MITRE ATT&CK for ICS v19.2) | La de cada fuente (sección 1); ATT&CK con su aviso (sección 3) |
| procesados | Un CSV por fuente, `data/corpus.parquet` y `data/atribucion_revistas.csv` (autores, título, enlace y licencia de cada registro de revista, generado al armar el zip) | La de cada fuente |
| muestras, instantánea | Derivadas del corpus, con los textos sin modificar | La de cada fuente |
| anotaciones, predicciones, umbrales, reportes, nivel 2, demo | Etiquetas, salidas de los enfoques, umbrales, reportes y salidas de la simulación y de la demo | Obra del equipo (sección 4). Las etiquetas de Claude van en archivos aparte y el LEEME las marca |

Condiciones al reutilizar el zip:

- Sin fines comerciales y sin modificar los registros de DYNA; atribuir los de DYNA e Ingeniería e Investigación con
  `data/atribucion_revistas.csv`.
- Los textos de la CREG y el CNO no son la edición oficial.
- Conservar el aviso y la licencia de MITRE (sección 3) junto a `data/ics-attack.json`.
- Revisar los 8 registros de Energética **[VERIFICAR]** antes de compartir el zip en público.

No van en el zip: `data/cache/` (embeddings que se recalculan), `models/` y `tools/` (sección 5) y los logs de la cola
de corridas, que traen rutas del PC donde se corrió.

## 3. MITRE ATT&CK for ICS

El agente consulta pasajes de ATT&CK for ICS v19.2. El archivo no va en el repositorio (se baja con
`scripts/descarga/fetch_attack.py`, que verifica su SHA-256), pero sí en el zip de datos, con este aviso en su
`LEEME_DATOS.md`. Los reportes o fragmentos que citen sus técnicas también deben llevarlo. Textos tomados de los términos
de uso de MITRE (https://attack.mitre.org/resources/legal-and-branding/terms-of-use/), revisados el 21 nov 2026:

> © 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.

> **License.** The MITRE Corporation (MITRE) hereby grants you a non-exclusive, royalty-free license to use ATT&CK® for
> research, development, and commercial purposes. Any copy you make for such purposes is authorized provided that you
> reproduce MITRE's copyright designation and this license in any such copy.

> MITRE ATT&CK and ATT&CK are registered trademarks of The MITRE Corporation.

Los términos de uso agregan una exención de garantías: ATT&CK se entrega "tal cual" y MITRE no responde por su uso.
Conserve también ese texto, completo, en cualquier copia del contenido. **[PENDIENTE]** Pegar aquí ese párrafo, tal
cual, desde la página de términos de uso, antes de compartir el zip.

El archivo STIX que se usa (`ics-attack-19.2.json`, guardado como `data/ics-attack.json`, SHA-256
`08b83d2cea6b6d6752468ef0e62e2ab2a53c9443ef72c439ecccb07ab9e89da9`) trae su propio aviso de copyright en el objeto
`marking-definition`.

## 4. Materiales propios del proyecto

- **Perfiles, taxonomía, léxico, guía de anotación y documentos de `docs/`**: obra del equipo. **[PENDIENTE]** El equipo
  decide su licencia; una opción común es CC BY 4.0.
- **Etiquetas humanas** (en el zip, `anotaciones/`): un archivo por anotador, con su nombre, más los consensos y los
  oros. Obra del equipo, con la misma licencia que se decida para los documentos propios. **[PENDIENTE]** Confirmar con
  los tres que se publican con nombre o anonimizarlas (ver `docs/auditoria_publicacion.md`, D4).
- **Etiquetas hechas por un LLM (Claude)**, siempre en archivos aparte y marcadas como tales: `anotaciones/claude*.csv`
  (muestra extra de 200, 40 de dev, control en test, lotes nivelados y perfil esperado en los sensibles dirigidos),
  `predicciones/oro_dev_llm.csv`, `data/nivel2/*_claude.csv` y `data/vivo_demo/esperado.csv`.
- **Predicciones, umbrales, reportes y salidas de la simulación**: obra del equipo, producidas con los modelos de la
  sección 5.

## 5. Modelos y programas de terceros

No se redistribuyen: se bajan de sus fuentes oficiales (README, Instalación).

| Modelo o programa | Para qué | Licencia | Fuente |
| --- | --- | --- | --- |
| Qwen3-8B, GGUF Q4_K_M | El agente (E4) | Apache 2.0 | [Qwen/Qwen3-8B-GGUF](https://huggingface.co/Qwen/Qwen3-8B-GGUF); SHA-256 en `config/llm.yaml` |
| Qwen2.5-7B-Instruct, GGUF Q4_K_M | Versiones v1 a v9 del agente | Apache 2.0 | [Qwen/Qwen2.5-7B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF) |
| multilingual-e5-base | E3, SetFit, ejemplos de v9 y pasajes de ATT&CK | MIT | [intfloat/multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base) |
| xlm-roberta-base | XLM-R | MIT | [FacebookAI/xlm-roberta-base](https://huggingface.co/FacebookAI/xlm-roberta-base) |
| bge-reranker-v2-m3 | Reranker | Apache 2.0 | [BAAI/bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) |
| llama.cpp, build b11476 | Servidor local del LLM | MIT | [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b11476) |
