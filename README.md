# Agente de vigilancia tecnológica para el sector eléctrico colombiano

Proyecto final del curso **ISIS-4221 Procesamiento de Lenguaje Natural**, Universidad de los Andes, 2026-2. Profesores:
Rubén Francisco Manrique y Sandra Rueda.

**Integrantes:** Shaiel Mateo Jiménez Posada, Santiago Gomez Ordoñez y Wilson Andres Benavides Castro.

| Entregable | Dónde |
| --- | --- |
| Video de la presentación | https://www.youtube.com/watch?v=KKh2mqmMqkI |
| Video de la demo (cómo ejecutarla) | https://youtu.be/Vhj_YRwtFFE |
| Datos, etiquetas y predicciones (`datos_vigilancia.zip`) | En la entrega del curso (no va en el repositorio por su tamaño, 197 MB) |
| Artículo | [articulo/articulo.pdf](articulo/articulo.pdf). Fuente LaTeX en [articulo/](articulo/) |
| Diapositivas | [presentacion/diapositivas.pdf](presentacion/diapositivas.pdf) |
| Notebooks ejecutados, con salidas | [notebooks/](notebooks/) |

## El proyecto

Una empresa del sector eléctrico tiene que estar al día con la normativa, la investigación y los avisos de seguridad que
la afectan, pero nadie alcanza a leerlo todo. Construimos un agente con un LLM local de pesos abiertos (Qwen3-8B, que
corre en un portátil con una GPU de 4 GB) que lee documentos de seis fuentes: normativa de la CREG y el CNO, artículos de
revistas colombianas, arXiv y OpenAlex, y avisos de ciberseguridad industrial de CISA. Para cada documento decide si es
relevante para la empresa según su perfil: da una nota de 1 a 5, las áreas temáticas, el proyecto al que le sirve, el
tipo de hallazgo, una decisión (aceptar, descartar o escalar a una persona) y los fragmentos que la justifican, y avisa al
responsable. Lo comparamos con seis líneas base sobre 600 documentos anotados a mano por el equipo (420 de test,
evaluados una sola vez) y en una simulación de vigilancia de 12 semanas.

**Dos perfiles de empresa** (congelados, en [perfiles/](perfiles/)):

- **A**: transmisión y distribución. Proyectos: digitalizar subestaciones (A1) y medición inteligente (A2).
- **B**: generación. Proyectos: parque solar con baterías (B1) y proyecto eólico (B2).

**Preguntas de investigación:**

- **PI1.** ¿Cómo se comparan las líneas base (palabras clave, TF-IDF, similitud semántica, SetFit, XLM-R y un reranker) con
  el agente?
- **PI2.** Si se cambia el perfil de A a B, ¿la decisión cambia en la dirección correcta? Se mide en los documentos
  **sensibles al perfil**: los que son relevantes para un perfil y no para el otro.
- **PI3.** En vigilancia continua, ¿cuántas páginas cuesta encontrar los hallazgos, se avisa al responsable correcto y las
  justificaciones son fieles al documento?

**Resultado principal** (test, 420 documentos, ponderado; `reportes/test/pi1.md`): el agente logra F1 0,73 en A y 0,55 en
B (AUC-PR 0,79 y 0,63). La mejor línea base queda en F1 0,32 en A (SetFit) y 0,45 en B (E3). En PI2, el agente cambia en
la dirección correcta en el 68 % de los 66 sensibles de test; SetFit, en el 47 %. Las cifras completas, con sus
intervalos, están en el artículo y en `reportes/test/` (dentro del zip de datos).

### Los enfoques que se comparan

| Enfoque | Qué es | Código |
| --- | --- | --- |
| E1 | Palabras clave por área y proyecto, en español e inglés | `vigilancia/e1_lexico.py`, `perfiles/lexico.yaml` |
| E2 | TF-IDF + regresión logística con etiquetas débiles de metadatos, un modelo por perfil | `vigilancia/e2_tfidf.py` |
| E3 | Similitud semántica (`intfloat/multilingual-e5-base`) entre el documento y cada área | `vigilancia/e3_semantico.py` |
| SetFit, XLM-R, reranker | Líneas base supervisadas y un cross-encoder (`BAAI/bge-reranker-v2-m3`) | `vigilancia/setfit_base.py`, `xlmr.py`, `reranker.py` |
| E4 | El agente: Qwen3-8B en llama.cpp, con una ficha del documento sin perfil y una nota por perfil (versión `v3_qwen3`) | `vigilancia/agente.py`, `config/agente.yaml` |
| E4 con ReAct | El mismo agente con herramientas: buscar, leer, seguir enlaces, consultar MITRE ATT&CK for ICS | `vigilancia/react.py`, `vigilancia/herramientas.py` |

Ablaciones: sin perfil, solo título y resumen, sin ReAct, sin ATT&CK y paráfrasis del prompt.

## Estructura del repositorio

| Ruta | Contenido |
| --- | --- |
| `vigilancia/` | El paquete con todo el sistema: corpus, muestreo, enfoques, agente y herramientas, evaluación, calibración, robustez, simulación (nivel 2), consulta bajo demanda y vigilancia en vivo |
| `notebooks/` | Cinco notebooks ejecutados que usan el paquete para rehacer las tablas y figuras (orden más abajo) |
| `perfiles/` | Perfiles A y B (congelados v1.0), taxonomía (tipos de hallazgo, pesos P/S/–, decisiones) y léxico de E1 |
| `config/` | Muestreo (semilla 20261016), app de anotación, versiones del prompt del agente, modelos del LLM, lista blanca de la vigilancia en vivo y lote de sensibles dirigidos |
| `anotacion/` | App de anotación en Streamlit ([ANOTAR.md](ANOTAR.md)) |
| `anotaciones/` | Qué documento anota cada persona (`asignacion*.csv`). Las etiquetas van en el zip de datos |
| `data/` | Solo se versiona la muestra (`muestra.*` y `muestra_extra.*`). Lo demás va en el zip de datos |
| `scripts/descarga/` | Descarga de las fuentes ([README](scripts/descarga/README.md)) |
| `scripts/evaluar_test.py` | La evaluación única de test, con un comando |
| `scripts/empaquetar_datos.py` | Arma el zip de datos |
| `scripts/corrida/` | Cola de corridas largas con parada y reanudación (PowerShell) |
| `scripts/demo/`, `demo/` | Demo de vigilancia en vivo y su front en Streamlit |
| `reportes/` | Acuerdo entre anotadores. Los reportes de evaluación van en el zip de datos |
| `docs/` | Propuesta, plan, guía de anotación, esquema del corpus y bitácora con todas las cifras, decisiones y desviaciones |
| `articulo/` | Artículo: el PDF entregado y su fuente LaTeX (plantilla ACM) |
| `presentacion/` | Diapositivas de la presentación en PDF |
| `requirements.txt`, `environment.yml` | Dependencias, con versiones exactas |
| `predicciones/`, `umbrales/` | Salidas de cada enfoque y umbrales calibrados. No se versionan: van en el zip de datos |
| `models/`, `tools/` | Modelos GGUF y binarios de llama.cpp. No se versionan: se bajan aparte (ver Instalación) |

## Instalación

Probado en Windows 11 con Python 3.11. Todos los comandos van desde la raíz del repositorio, con el entorno activo.

### 1. Entorno de Python

```
conda env create -f environment.yml
conda activate NLP
```

O a mano, en un entorno de Python 3.11:

```
conda create -n NLP python=3.11 -y
conda activate NLP
pip install torch==2.14.0 --index-url https://download.pytorch.org/whl/cu130
pip install -r requirements.txt
```

- torch va con CUDA 13.0. Sin GPU NVIDIA, use `pip install torch==2.14.0` (CPU): todo corre, pero E3, SetFit, XLM-R y el
  reranker se vuelven muy lentos. La reproducción rápida no necesita GPU.
- Instale todo dentro del entorno, sin `pip install --user`: Python carga los paquetes del usuario antes que los del
  entorno y se pueden mezclar versiones.
- `requirements.txt` tiene las versiones con las que se produjeron los resultados. Lea el comentario sobre numpy, pandas
  y matplotlib que trae el archivo.
- El Python base de Anaconda trae un pyarrow viejo que no lee los parquet. Si aparece "Repetition level histogram size
  mismatch", es que no se activó el entorno.

### 2. llama.cpp y el LLM (solo para correr el agente)

El agente llama a un servidor local de llama.cpp (`llama-server`) en `http://127.0.0.1:8080`. No se usa ninguna API
externa.

1. **llama.cpp, build b11476 con CUDA 13.4**, de las [versiones publicadas en
   GitHub](https://github.com/ggml-org/llama.cpp/releases/tag/b11476). En Windows son dos zip; descomprima los dos en
   `tools/llama.cpp/bin/`. El de `cudart` trae las DLL de CUDA, así que basta con el controlador de NVIDIA.

   | Archivo | SHA-256 |
   | --- | --- |
   | [llama-b11476-bin-win-cuda-13.4-x64.zip](https://github.com/ggml-org/llama.cpp/releases/download/b11476/llama-b11476-bin-win-cuda-13.4-x64.zip) | `0f947f51ece3b807a7f556dbdf45dc1a7f31aa6ea265657639007a33ef1ce5e0` |
   | [cudart-llama-bin-win-cuda-13.4-x64.zip](https://github.com/ggml-org/llama.cpp/releases/download/b11476/cudart-llama-bin-win-cuda-13.4-x64.zip) | `738f8c251ac22b70c3ae6f83a10cf222725df0395246a2cf58f32bdb85fbe668` |

   Verifique cada uno con `Get-FileHash <archivo> -Algorithm SHA256`. En Linux o macOS, use el binario de su sistema y
   cambie `servidor.binario` en `config/llm.yaml`.

2. **El modelo**, del repositorio oficial de Qwen en Hugging Face ([Qwen/Qwen3-8B-GGUF](https://huggingface.co/Qwen/Qwen3-8B-GGUF),
   Apache 2.0, ~4,7 GB). El SHA-256 esperado está en `config/llm.yaml`.

   ```
   hf download Qwen/Qwen3-8B-GGUF Qwen3-8B-Q4_K_M.gguf --local-dir models/qwen3-8b
   ```

   Solo para reproducir las versiones viejas del agente (v1 a v9), que corrieron con
   [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF):

   ```
   hf download Qwen/Qwen2.5-7B-Instruct-GGUF --include "qwen2.5-7b-instruct-q4_k_m-*.gguf" --local-dir models/qwen2.5-7b-instruct
   ```

3. **El servidor**, en otra consola: `python -m vigilancia.servidor_llm --modelo qwen3-8b`. Usa ~3,7 GB de VRAM (20 de las
   36 capas en la GPU y el resto en la CPU), con contexto de 8.192 tokens y el razonamiento de Qwen3 apagado. Cada versión
   del prompt dice con qué modelo corre, y el agente no corre si el servidor sirve otro.

### 3. Modelos de Hugging Face (E3, SetFit, XLM-R, reranker y pasajes de ATT&CK)

| Modelo | Para qué | Licencia | Tamaño | Revisión usada |
| --- | --- | --- | --- | --- |
| [intfloat/multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base) | E3, SetFit, ejemplos de v9 y pasajes de ATT&CK | MIT | ~1,1 GB | `d128750597153bb5987e10b1c3493a34e5a4502a` |
| [FacebookAI/xlm-roberta-base](https://huggingface.co/FacebookAI/xlm-roberta-base) | XLM-R | MIT | ~1,1 GB | `e73636d4f797dec63c3081bb6ed5c7b0bb3f2089` |
| [BAAI/bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) | reranker | Apache 2.0 | ~2,2 GB | `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` |

```
hf download intfloat/multilingual-e5-base config.json model.safetensors modules.json sentence_bert_config.json 1_Pooling/config.json tokenizer.json tokenizer_config.json special_tokens_map.json sentencepiece.bpe.model README.md
hf download FacebookAI/xlm-roberta-base config.json model.safetensors tokenizer.json tokenizer_config.json sentencepiece.bpe.model
hf download BAAI/bge-reranker-v2-m3 config.json model.safetensors tokenizer.json tokenizer_config.json special_tokens_map.json sentencepiece.bpe.model
```

Son los archivos que quedaron en el caché del proyecto. XLM-R solo lee del caché; los demás se bajan solos la primera
vez, pero la cola de corridas trabaja sin red (`HF_HUB_OFFLINE=1`), así que conviene bajarlos antes. El código carga la
rama `main` de cada repositorio; la columna de revisión dice cuál era la de `main` cuando corrimos.

## Cómo reproducir los resultados

Hay dos caminos. El **rápido** rehace todas las tablas y figuras del artículo desde las predicciones congeladas, sin GPU
ni LLM. El **completo** rehace todo desde la descarga de las fuentes y toma días de cómputo.

**Test se evaluó una sola vez** (22 nov 2026), con los umbrales, el prompt y los costos fijados en dev. Los comandos de
abajo recalculan esas cifras desde los mismos archivos; no ajustan nada. Todo uso de test exige un argumento explícito
(`--confirmo-test`, o `--incluir-test` en `vigilancia.resultados`).

### A. Rápido: desde las predicciones congeladas (sin GPU ni LLM)

1. Instale el entorno de Python (paso 1 de la instalación). llama.cpp y los modelos no hacen falta.
2. Tome `datos_vigilancia.zip` (va en la entrega del curso) y descomprímalo en la raíz del repositorio. Llena `data/`,
   `anotaciones/`, `predicciones/`, `umbrales/` y `reportes/`, y deja `LEEME_DATOS.md` con qué es cada archivo, de qué
   fuente sale y con qué licencia.
3. Ejecute los notebooks en este orden:

   | # | Notebook | Qué hace |
   | --- | --- | --- |
   | 1 | `notebooks/01_datos_y_anotacion.ipynb` | Corpus, muestra estratificada y acuerdo entre anotadores antes del consenso |
   | 2 | `notebooks/02_lineas_base.ipynb` | E1, E2, E3, SetFit, XLM-R y el reranker, desde sus predicciones |
   | 3 | `notebooks/03_agente.ipynb` | El agente: la ficha, la nota por perfil y sus resultados en dev, sin llamar al LLM |
   | 4 | `notebooks/04_evaluacion_test.ipynb` | La evaluación de test: PI1, PI2, ablaciones, calibración y robustez; compara con `reportes/test/` |
   | 5 | `notebooks/05_nivel2.ipynb` | Vigilancia continua de 12 semanas (PI3): exhaustividad, páginas por hallazgo, responsable y fidelidad |

   ```
   jupyter nbconvert --to notebook --execute --inplace notebooks/01_datos_y_anotacion.ipynb
   jupyter nbconvert --to notebook --execute --inplace notebooks/02_lineas_base.ipynb
   jupyter nbconvert --to notebook --execute --inplace notebooks/03_agente.ipynb
   jupyter nbconvert --to notebook --execute --inplace notebooks/04_evaluacion_test.ipynb
   jupyter nbconvert --to notebook --execute --inplace notebooks/05_nivel2.ipynb
   ```

   También se pueden abrir en Jupyter o en VS Code con el kernel del entorno. Tiempo de ejecución, sin GPU (28 nov): 01 ~41 s,
   02 ~3,5 min, 03 ~1,3 min, 04 ~5,5 min y 05 ~40 s; unos 12 min en total. Detalle en [notebooks/README.md](notebooks/README.md).

4. Lo mismo sin notebooks, con el paquete:

   ```
   python -m vigilancia.resultados                            # dev: tablas y las 5 figuras en reportes/resultados/dev/ (~2 min)
   python scripts/evaluar_test.py --out reportes/test_repro   # test: todas las tablas y figuras (~12 min)
   ```

   Compare `reportes/test_repro/` con `reportes/test/`, que viene en el zip (empiece por `resumen.md`), y
   `reportes/resultados/dev/` con `reportes/resultados_devcons/dev/`. En `pi1.md`, por ejemplo, el agente debe dar F1 0,73
   en A y 0,55 en B.

### B. Completo: de la descarga a la evaluación

Tiempos medidos en nuestro equipo (ver Hardware). "LLM" quiere decir con el servidor de llama.cpp arriba, que ocupa la
GPU.

| Paso | Tiempo aproximado | Necesita |
| --- | --- | --- |
| 1. Descargar las fuentes | ~5 h (la CREG ~4 h y el CNO ~1 h; el resto, minutos) | red |
| 1. Armar el corpus | ~2,5 min | CPU |
| 2. E1, E3 y la muestra | ~1 min, ~8 min y unos segundos | E3: GPU |
| 3. Anotación y oros | a mano | personas |
| 4. E2 y reranker | ~1 min y ~10 min | reranker: GPU |
| 4. SetFit | ~5 h 45 min (validación cruzada en dev) + ~1 h 10 min (modelo final, que predice test) | GPU |
| 4. XLM-R | ~22 min + ~5 min | GPU |
| 5. Agente en dev (180 documentos, dos perfiles) | ~5 h | LLM |
| 5. Agente en test (420 documentos, dos perfiles) y en los 108 sensibles | ~12,5 h y ~3,5 h | LLM |
| 5. Ablaciones en test: sin perfil, solo título y resumen, ReAct y sin ATT&CK | ~6,5 h, ~4,5 h, ~19 h y ~10 min | LLM (ReAct, también la instantánea) |
| 5. Instantánea local (sitio estático para ReAct y el nivel 2) | ~6 min | CPU |
| 6. Calibración y evaluación de test | ~12 min | CPU |
| 7. Simulación de 12 semanas, cada uno de los dos recorridos | ~10 h | LLM e instantánea |
| 7. RAGAS sobre las 100 decisiones de fidelidad | ~1 h 40 min | LLM |
| Opcional: ablaciones y paráfrasis en dev | ~36 h en total | LLM |

Cada nota del agente tarda ~45 s y cada ficha ~14 s. Las corridas largas se pueden parar y reanudar (ver "Cola de corridas
largas").

#### 1. Corpus

```
python scripts/descarga/fetch_creg_cno.py --solo creg --desde 2015 --hasta 2026 --max-docs 10000 --out data/creg.csv
python scripts/descarga/fetch_creg_cno.py --solo cno --desde 1995 --hasta 2026   # acuerdos del CNO -> data/creg_cno.csv
python scripts/descarga/fetch_revistas.py
python scripts/descarga/fetch_arxiv.py
python scripts/descarga/fetch_openalex.py
python scripts/descarga/fetch_cisa.py      # fijado en el commit 1db4681 del repositorio CSAF de CISA (requiere git)
python scripts/descarga/fetch_attack.py    # MITRE ATT&CK for ICS v19.2, con verificación de SHA-256
python -m vigilancia.build_corpus          # data/*.csv -> data/corpus.parquet (17.509 documentos)
```

Los descargadores respetan `robots.txt`, esperan 3 s entre peticiones y guardan una copia exacta de cada respuesta en
`data/raw/<fuente>/`. Las fuentes cambian con el tiempo: una descarga nueva no da el mismo corpus. Para reproducir el
nuestro, use los originales y los CSV del zip: `build_corpus` da con ellos un `data/corpus.parquet` idéntico (comprobado
el 26 nov). La instantánea usada y sus fechas están en [scripts/descarga/README.md](scripts/descarga/README.md).

#### 2. Muestra

```
python -m vigilancia.e1_lexico             # -> predicciones/e1.jsonl
python -m vigilancia.e3_semantico          # -> predicciones/e3.jsonl (GPU)
python -m vigilancia.sampling              # -> data/muestra.csv, data/muestra.parquet, anotaciones/asignacion.csv
python -m vigilancia.muestra_extra         # muestra extra de 200, que etiquetó un LLM aparte
python -m vigilancia.muestra_sensibles     # lote dirigido de 108 sensibles (config/sensibles_dirigidos.yaml)
```

El muestreo usa la semilla 20261016 de `config/muestreo.yaml`. Con el mismo corpus, `data/muestra.csv` tiene md5
`53e2ea531e5b88cccd84a3e438c843a6`. La muestra tiene 600 documentos: piloto (60, anotado por los tres), dev (180, incluye
el piloto) y test (420), más los 108 sensibles dirigidos. La muestra ya viene en el repositorio.

#### 3. Anotación y oros

```
streamlit run anotacion/app.py -- --anotador <shaiel|santiago|wilson>
python -m vigilancia.acuerdo --bloque dev  # acuerdo antes del consenso -> reportes/acuerdo_dev.md (también piloto y test)
python -m vigilancia.oro_dev               # -> predicciones/oro_dev_consenso.csv
python -m vigilancia.oro_test              # -> anotaciones/oro.csv
```

Cómo se califica cada documento: [docs/guia_anotacion.md](docs/guia_anotacion.md) (guía v2) y [ANOTAR.md](ANOTAR.md).

#### 4. Líneas base

```
python -m vigilancia.e2_tfidf --confirmo-test   # -> predicciones/e2_sin_sensibles.jsonl (CPU)
python -m vigilancia.reranker                   # -> predicciones/reranker.jsonl (GPU)
python -m vigilancia.setfit_base --oro predicciones/oro_dev_consenso.csv --folds 5 --n-debiles 0 --peso-humano 1 --iteraciones 20 --max-tokens 256 --lote 8 --checkpointing --claude --dev-llm --out predicciones/setfit_consenso.jsonl
python -m vigilancia.setfit_base --oro predicciones/oro_dev_consenso.csv --n-debiles 0 --peso-humano 1 --iteraciones 20 --max-tokens 256 --lote 8 --checkpointing --claude --confirmo-test --out predicciones/setfit_consenso_test.jsonl
python -m vigilancia.xlmr --oro predicciones/oro_dev_consenso.csv --folds 5 --n-debiles 0 --peso-humano 1 --claude --dev-llm --max-tokens 256 --lote 8 --checkpointing --out predicciones/xlmr_consenso.jsonl
python -m vigilancia.xlmr --oro predicciones/oro_dev_consenso.csv --n-debiles 0 --peso-humano 1 --claude --max-tokens 256 --lote 8 --checkpointing --confirmo-test --out predicciones/xlmr_consenso_test.jsonl
```

La GPU no admite dos cosas a la vez: apague el LLM antes de correr E3, SetFit, XLM-R o el reranker.

#### 5. El agente

```
python -m vigilancia.servidor_llm --modelo qwen3-8b        # en otra consola; queda arriba
python -m vigilancia.agente --ids predicciones/ids_dev180.txt --version v3_qwen3
python -m vigilancia.agente --particion test --confirmo-test --version v3_qwen3
python -m vigilancia.agente --ids predicciones/ids_test_sensibles.txt --version v3_qwen3
python -m vigilancia.instantanea                            # -> data/instantanea/ (sitio estático local)
python -m http.server 8090 --directory data/instantanea --bind 127.0.0.1   # en otra consola, para ReAct y el nivel 2
python -m vigilancia.react --particion test --confirmo-test --version v3_qwen3 --reusar v3_qwen3   # con herramientas
```

Las ablaciones se corren igual, cambiando `--version` (`v3_qwen3_sin_perfil`, `v3_qwen3_titulo_resumen`,
`v3_qwen3_sin_attack`, y `v3_qwen3_p1` a `p4` para las paráfrasis). Con `--reusar v3_qwen3` se copian las fichas, que no
dependen del perfil. Los comandos exactos de cada corrida están en `scripts/corrida/cola.txt`.

#### 6. Calibración y evaluación (nivel 1)

```
python -m vigilancia.calibracion ajustar --pred predicciones/e4_v3_qwen3.jsonl --oro predicciones/oro_dev_consenso.csv --particion dev   # -> umbrales/e4_v3_qwen3.json
python -m vigilancia.resultados                 # dev: tablas y figuras en reportes/resultados/dev/
python scripts/evaluar_test.py --solo-verificar # qué falta, sin evaluar nada
python scripts/evaluar_test.py                  # la evaluación única -> reportes/test/
```

Vea `python -m vigilancia.<módulo> --help` para las opciones de cada uno.

#### 7. Vigilancia continua (nivel 2, PI3)

```
python -m vigilancia.simulacion --recorrido agente --version v3_qwen3 --desde 2026-07-06 --semanas 12   # el LLM elige fuentes y cuándo parar
python -m vigilancia.simulacion --version v3_qwen3 --desde 2026-07-06 --semanas 12                      # recorrido fijo, para comparar
python -m vigilancia.nivel2 pool --sim data/simulacion_agente data/simulacion --lineas-base predicciones/e1.jsonl predicciones/e3.jsonl
python -m vigilancia.nivel2 fidelidad --sim data/simulacion_agente --personas santiago,claude
python -m vigilancia.nivel2 consolidar
python -m vigilancia.ragas_fidelidad --sim data/simulacion_agente --plantilla data/nivel2/fidelidad_claude.csv   # apoyo; necesita el LLM
python -m vigilancia.nivel2 metricas --sim data/simulacion_agente data/simulacion --out reportes/nivel2.md
```

Las dos simulaciones necesitan el LLM y la instantánea arriba. La revisión humana se hace en plantillas CSV de
`data/nivel2/` (instrucciones en `data/nivel2/instrucciones.md`).

## Hardware

- Portátil con **NVIDIA RTX 3050 Ti Laptop (4 GB de VRAM)**, 16 GB de RAM, AMD Ryzen 7 5800H y Windows 11.
- El LLM ocupa ~3,7 GB de VRAM; SetFit, XLM-R y el reranker, ~2,5 GB. **No caben juntos**: apague el LLM antes de usar la
  GPU para otra cosa.
- vLLM no cabe en 4 GB; por eso usamos llama.cpp con parte de las capas en la CPU (desviación del plan, reportada en el
  artículo).
- La reproducción rápida corre en cualquier PC, sin GPU.

## Pesos de los modelos

- **El LLM no se entrena.** El agente usa los pesos oficiales de Qwen3-8B (Q4_K_M, SHA-256 en `config/llm.yaml`); todo lo
  propio está en los prompts y esquemas de `config/agente.yaml`.
- **E3 y el reranker tampoco se entrenan**: usan los modelos de Hugging Face tal cual.
- **SetFit y XLM-R sí se entrenan, pero no guardamos sus pesos**: los scripts entrenan, predicen y escriben el JSONL; los
  modelos no quedan en disco. Por eso compartimos las predicciones (`predicciones/setfit_consenso*.jsonl` y
  `predicciones/xlmr_consenso*.jsonl`, en el zip), que son lo que usan la evaluación y los notebooks. Reentrenar toma
  ~7 h para SetFit y ~30 min para XLM-R en nuestra GPU (ver la tabla de tiempos). Las semillas están fijas en el código;
  en GPU pueden aparecer diferencias mínimas de redondeo.
- E2 (regresión logística) se reentrena en ~1 min en CPU.

## Datos

- **En el repositorio** va la muestra de 600 (`data/muestra.csv` y `data/muestra.parquet`, con los textos) y la extra de
  200 (`data/muestra_extra.*`), para anotar o evaluar sin el zip.
- **En `datos_vigilancia.zip`** va todo lo demás: los originales descargados (`data/raw/`), los CSV por fuente y el corpus
  (`data/corpus.parquet`), las etiquetas de las personas, los consensos y los oros (`anotaciones/`), las predicciones y
  los umbrales, la instantánea, las salidas del nivel 2 y todos los reportes. El zip lo arma
  `python scripts/empaquetar_datos.py` (con `--solo-listar` muestra qué entra y cuánto pesa, sin crear nada). Quedan
  fuera los cachés de embeddings, los modelos, los binarios y los logs de las corridas. Tamaños medidos el 28 nov:

  | Parte | Sin comprimir | En el zip (estimado) |
  | --- | --- | --- |
  | Originales (`data/raw/`, ATT&CK) | 595,5 MB | 95 MB |
  | Procesados (CSV por fuente, corpus y atribución) | 128,5 MB | 57 MB |
  | Instantánea | 98,8 MB | 32 MB |
  | Predicciones | 44,4 MB | 8 MB |
  | Muestras, anotaciones, umbrales, reportes, nivel 2 y demo | 8,6 MB | 5 MB |
  | **Total (28.531 archivos)** | **875,7 MB** | **~197 MB** |

  Sin los originales (`--sin originales`) baja a ~102 MB; la reproducción rápida no los necesita.
- **Etiquetas hechas por un LLM.** Algunas etiquetas las puso Claude, con autorización y siempre en archivos aparte: la
  muestra extra de 200, 40 documentos de dev, un control en test que no entra al oro y la revisión del nivel 2. Se
  reportan como etiquetas de LLM, nunca como humanas (detalle en `docs/bitacora_informe.md`).
- **Fuente y licencia de cada conjunto:** [DATA_LICENSES.md](DATA_LICENSES.md).

## Cola de corridas largas

Las corridas del agente toman horas. En nuestro equipo se hicieron por tardes y noches con una cola que se puede parar y
reanudar (`scripts/corrida/`, PowerShell):

```
powershell -ExecutionPolicy Bypass -File scripts/corrida/lanzar.ps1   # arranca la cola en segundo plano
powershell -ExecutionPolicy Bypass -File scripts/corrida/estado.ps1   # qué está hecho y qué falta
powershell -ExecutionPolicy Bypass -File scripts/corrida/parar.ps1    # termina tras la evaluación en curso
```

- `scripts/corrida/cola.txt` tiene una línea por comando: `modelo | instantanea (si/no) | comando`.
- `lanzar.ps1` salta lo terminado, levanta el modelo y la instantánea que pide cada línea y reintenta lo pendiente.
- Reanudar es volver a lanzar: cada línea de salida se escribe a disco al terminarla.
- **El Python** sale de la variable `VIGILANCIA_PYTHON`, del entorno activo o, si no, de
  `%USERPROFILE%\anaconda3\envs\NLP\python.exe`. La cadena corre en un proceso aparte que no ve el entorno activo de la
  consola: si su Python está en otra parte, defina la variable para su usuario
  (`setx VIGILANCIA_PYTHON "C:\ruta\al\entorno\python.exe"`) y abra una consola nueva.
- En Windows, matar al proceso padre no mata a los hijos: use siempre `parar.ps1`.

## Demo en vivo y consulta bajo demanda

**Vigilancia en vivo** (demostración, sin evaluación cuantitativa): una página local para subir documentos y un agente
que la revisa cada cierto tiempo, evalúa lo nuevo y deja un correo `.eml` en un buzón local para el responsable. Solo
escucha en `127.0.0.1` y solo abre fuentes de la lista blanca (`config/fuentes.yaml`).

```
python -m vigilancia.vivo servidor                                  # http://127.0.0.1:8091/
python -m vigilancia.vivo vigilar --intervalo 300 --presupuesto 20  # correos en data/vivo/buzon/
python -m vigilancia.vivo navegar --perfil A --pasos 6              # el LLM recorre el sitio paso a paso
```

**Forma recomendada (todo junto):** `demo_vivo.ps1` levanta el LLM, la página y el agente en segundo plano.

```
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 reiniciar  # empieza de cero: archiva la corrida anterior y publica 6 documentos
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 estado     # qué decidió el agente frente a lo esperado (~2 min por documento)
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 subir      # publica los otros 6 documentos del kit
powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 parar      # apaga todo
```

Use `reiniciar` y no `iniciar`: el zip de datos trae una corrida anterior en `data/vivo/`, y con `iniciar` el agente
la continúa sin nada nuevo que analizar. `reiniciar` la mueve a `data/vivo_<fecha>/` y arranca con la página precargada.
El kit de documentos de la demo (`data/vivo_demo/`) va en el zip de datos.

**Consulta bajo demanda:** un archivo (PDF, HTML o TXT) o un enlace, evaluado para uno o los dos perfiles.

```
python -m vigilancia.consulta documento.pdf https://ejemplo.org/aviso.html --perfiles A,B
python -m vigilancia.consulta documento.pdf --solo-prompt      # muestra el prompt sin llamar al LLM
```

Las dos necesitan el LLM, así que no se corren junto con la cola.

**Front de la demo** (`demo/app.py`): reúne lo anterior en una página local con cuatro pestañas (consulta, vigilancia en
vivo, simulación de 12 semanas y resultados). Reutiliza los módulos de `vigilancia/` y solo escribe a través de ellos.

```
streamlit run demo/app.py                                                       # http://localhost:8501/
streamlit run demo/app.py -- --servidor http://127.0.0.1:8080/v1/chat/completions   # otro servidor del LLM
```

Sin el LLM, todo funciona salvo evaluar: el modo «solo prompt» muestra lo que leería el modelo. El guion del video está en
[docs/demo_guion.md](docs/demo_guion.md).

## Licencias

- **Código:** MIT ([LICENSE](LICENSE)).
- **Datos:** cada fuente conserva su licencia ([DATA_LICENSES.md](DATA_LICENSES.md)). En particular, los registros de DYNA
  son CC BY-NC-ND 4.0 (sin fines comerciales y sin modificar) y MITRE ATT&CK for ICS exige conservar su aviso de
  copyright.
- **Modelos:** Qwen3-8B y Qwen2.5-7B-Instruct (Apache 2.0), multilingual-e5-base y xlm-roberta-base (MIT) y
  bge-reranker-v2-m3 (Apache 2.0). No se redistribuyen.

## Cómo citar

```
@misc{vigilancia_electrica_2026,
  title  = {Agente de vigilancia tecnológica para empresas del sector eléctrico colombiano},
  author = {Jiménez Posada, Shaiel Mateo and Gomez Ordoñez, Santiago and Benavides Castro, Wilson Andres},
  year   = {2026},
  note   = {Proyecto del curso ISIS-4221 Procesamiento de Lenguaje Natural, Universidad de los Andes},
  url    = {https://github.com/NLP-capitos/Agente-de-vigilancia-tecnologica}
}
```

Departamento de Ingeniería de Sistemas y Computación, Universidad de los Andes.
