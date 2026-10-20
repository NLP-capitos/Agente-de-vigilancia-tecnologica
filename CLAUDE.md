# CLAUDE.md

Contexto para quien trabaje en este repositorio, persona o Claude. Léelo antes de tocar código o datos.

## 1. El proyecto en un párrafo

Proyecto del curso ISIS-4221 (Uniandes, 2026-2): un **agente de vigilancia tecnológica** para el sector eléctrico colombiano. Lee documentos externos y decide si son relevantes para una empresa según su **perfil**:

- normativa (CREG, CNO);
- artículos científicos (revistas colombianas, arXiv, OpenAlex);
- avisos de ciberseguridad (CISA).

Por cada documento el agente produce una nota de relevancia de 1 a 5, las áreas, el proyecto, el tipo de hallazgo y una decisión, y avisa al responsable. Se compara contra tres métodos más simples sobre 600 documentos anotados a mano.

Documentos clave:

- [docs/propuesta.pdf](docs/propuesta.pdf): la propuesta aprobada (nota 4,8), con las preguntas de investigación y la Tabla 3 de perfiles.
- [docs/PLAN.md](docs/PLAN.md): el cronograma del 14 de octubre al 10 de noviembre, por semanas y frentes.
- [docs/esquema_corpus.md](docs/esquema_corpus.md): cómo se armó el corpus y por qué.
- [docs/guia_anotacion.md](docs/guia_anotacion.md): cómo se califica cada documento.

## 2. Glosario

### Perfiles, áreas y prioridades

- **Perfil A**: empresa de **transmisión y distribución**. Tiene subestaciones y redes, no tiene plantas. Proyectos:
  - **A1**: digitalizar subestaciones.
  - **A2**: medidores inteligentes (AMI) y reducción de pérdidas.
- **Perfil B**: **generador**. Tiene un parque solar con baterías y un proyecto eólico. Proyectos:
  - **B1**: solar con baterías.
  - **B2**: eólico.
- **Áreas T1–T6**: los seis temas de la taxonomía.
  - T1: generación y renovables.
  - T2: transmisión, distribución y redes.
  - T3: almacenamiento.
  - T4: ciberseguridad OT/ICS.
  - T5: operación, digitalización y mantenimiento.
  - T6: regulación y mercado.
- **Prioridad P / S / –**: cuánto le importa cada área a cada perfil (Tabla 3 de la propuesta).
  - **P = prioritaria** (peso 1,0).
  - **S = secundaria** (peso 0,5).
  - **– = no le interesa** (peso 0).

  El peso multiplica el puntaje del área al combinar áreas en un puntaje por perfil.

  | Área | A | B |
  | --- | --- | --- |
  | T1 Generación y renovables | – | P |
  | T2 Transmisión, distribución y redes | P | S |
  | T3 Almacenamiento | S | P |
  | T4 Ciberseguridad OT e ICS | P | S |
  | T5 Operación, digitalización y mantenimiento | P | S |
  | T6 Regulación y mercado | S | P |

- **Tipo de hallazgo**: `cambio_regulatorio`, `oportunidad`, `vulnerabilidad_amenaza`, `resultado_investigacion`, `nueva_tecnologia`. En la anotación existe además `ninguno`.
- **Decisión del agente**: `aceptar`, `descartar` o `escalar`. Escalar es pasar el documento a una persona cuando el agente duda.

### Los cuatro enfoques que se comparan

| Enfoque | Qué es | Estado |
| --- | --- | --- |
| **E1** | Palabras clave por área ([perfiles/lexico.yaml](perfiles/lexico.yaml)) | Hecho: [vigilancia/e1_lexico.py](vigilancia/e1_lexico.py) |
| **E2** | TF-IDF + regresión logística entrenada con etiquetas débiles, un modelo por perfil | Pendiente |
| **E3** | Similitud semántica con `intfloat/multilingual-e5-base` entre el documento y la descripción de cada área | Hecho: [vigilancia/e3_semantico.py](vigilancia/e3_semantico.py) |
| **E4** | El agente: LLM local ≤8B con herramientas y regla de decisión | Pendiente |

El profesor también pidió dos cosas: una línea base supervisada fuerte (SetFit o XLM-R) con un reranker, y ablaciones.

### Preguntas de investigación

- **PI1**: ¿cómo se comparan las líneas base con el agente?
- **PI2**: al cambiar el perfil de A a B, ¿la decisión cambia en la dirección correcta? Se mide sobre los documentos **sensibles**, los que son relevantes para un perfil y no para el otro.
- **PI3**: en vigilancia continua, ¿cuántas páginas cuesta encontrar los hallazgos, se avisa al responsable correcto y las justificaciones son fieles al documento?

### Anotación y evaluación

- **Muestra**: los 600 documentos que se anotan a mano, estratificados por fuente.
- **Sensibles**: 250 documentos sobremuestreados porque E1 y E3 les dan puntajes muy distintos para A y para B. Son los candidatos de PI2.
- **Piloto, dev y test**:
  - **Piloto**: 60 documentos que anotan los tres anotadores. Sirve para medir el acuerdo y corregir la guía.
  - **Dev**: 180 documentos (incluye los 60 del piloto). Se usan para ajustar prompts, umbrales y calibración.
  - **Test**: 420 documentos. **Se evalúa una sola vez, al final; nunca se ajusta nada mirando test.**
- **Relevante** = nota 4 o 5. Una nota de 1 a 3 cuenta como no relevante.
- **κ (kappa) y α (alfa)**: medidas de acuerdo entre anotadores. Se reportan **antes** del consenso. Si el κ binario del piloto queda por debajo de 0,6, se corrige la guía.
- **Etiqueta débil**: etiqueta automática sacada de los metadatos (categoría de arXiv, sector de CISA). Es aproximada y sirve para entrenar E2 sin anotar.

### Siglas del sector

- **CREG**: el regulador de energía y gas.
- **CNO**: el Consejo Nacional de Operación, que emite acuerdos técnicos.
- **UPME**: planeación minero-energética.
- **CISA**: la agencia de ciberseguridad de EE. UU., que publica avisos de vulnerabilidades en sistemas de control (ICS).
- **SIN**: el Sistema Interconectado Nacional.
- **STN / STR / SDL**: los niveles de la red, de mayor a menor tensión: transmisión nacional, transmisión regional y distribución local.
- **FNCER**: fuentes no convencionales de energía renovable (Ley 1715 de 2014).
- **BESS**: sistema de baterías.
- **AMI**: medición inteligente.
- **IEC 61850**: estándar de comunicación de subestaciones digitales.
- **SCADA, RTU, IED**: sistemas y equipos de control.
- **OT**: tecnología operacional; **ICS**: sistemas de control industrial.

## 3. Estructura

| Ruta | Contenido |
| --- | --- |
| `perfiles/A.yaml`, `B.yaml` | Perfiles **congelados v1.0**. No editarlos sin acuerdo del equipo: las anotaciones y todos los enfoques dependen de ellos |
| `perfiles/taxonomia.yaml` | Tipos de hallazgo, pesos P/S/– y decisiones |
| `perfiles/lexico.yaml` | Términos de E1 por área y por proyecto, en español e inglés |
| `config/muestreo.yaml` | Semilla 20261016, cuotas por fuente, tamaños de dev/test/piloto y anotadores |
| `config/anotacion.yaml` | Versión de la guía y anclas cortas de la escala que muestra la app |
| `vigilancia/` | Paquete principal: `build_corpus`, `perfiles`, `prediccion` (formato JSONL), `e1_lexico`, `e3_semantico`, `sampling`, `muestra_extra`, `acuerdo` |
| `reportes/` | Reportes de acuerdo entre anotadores (`python -m vigilancia.acuerdo`) |
| `anotacion/app.py` | App de anotación en Streamlit |
| `anotaciones/` | `asignacion.csv` (qué documento anota cada quien) y `<anotador>.csv` con las etiquetas, que no se versionan |
| `scripts/descarga/` | Descarga de las fuentes ([README](scripts/descarga/README.md)) |
| `data/` | Datos, que **no se versionan** salvo la muestra (`data/muestra.csv` y `data/muestra.parquet` con los textos), para que los anotadores solo clonen ([ANOTAR.md](ANOTAR.md)) |
| `predicciones/` | JSONL de cada enfoque (no se versiona) |

## 4. Cómo correr

Todo con el entorno conda **`NLP`** (Python 3.11, torch con CUDA). **No crear venv nuevos.** El Python base de Anaconda trae un pyarrow viejo que no lee los parquet; si aparece el error "Repetition level histogram size mismatch", es que no se activó `NLP`.

```
conda activate NLP
python -m vigilancia.build_corpus      # data/*.csv -> data/corpus.parquet (17.509 docs)
python -m vigilancia.e1_lexico         # -> predicciones/e1.jsonl (+ .areas.parquet)
python -m vigilancia.e3_semantico      # -> predicciones/e3.jsonl (GPU, ~85 pasajes/s)
python -m vigilancia.sampling          # -> data/muestra.csv, data/muestra.parquet, anotaciones/asignacion.csv
streamlit run anotacion/app.py -- --anotador <shaiel|santiago|wilson>
python -m vigilancia.servidor_llm      # LLM local en http://127.0.0.1:8080 (config/llm.yaml)
```

El servidor del LLM necesita `models/` (Qwen2.5-7B-Instruct Q4_K_M, del repositorio oficial de Qwen) y `tools/llama.cpp/` (build b11476, CUDA 13.4, con SHA-256 verificado contra GitHub). Ninguna de las dos carpetas se versiona.

El muestreo es reproducible: con el mismo corpus, `data/muestra.csv` tiene md5 `53e2ea531e5b88cccd84a3e438c843a6`. Si cambia, algo cambió en el corpus, E1, E3 o la configuración. **No regenerar la muestra** después de que empiece la anotación.

**Formato de predicción común**: un JSONL por enfoque con `doc_id`, `perfil`, `score`, `p_relevante`, `areas`, `proyectos`, `tipo`, `decision`, `fragmentos`, `paginas_visitadas`. Se escribe con `vigilancia/prediccion.py`, y lo que un enfoque no produce queda vacío.

## 5. Restricciones y acuerdos

- **LLM**: de pesos abiertos, **≤8B parámetros**, corriendo **en el PC del usuario como servidor de API local**. Nada de APIs externas, Kaggle ni Colab. El hardware es una RTX 3050 Ti de 4 GB de VRAM, 16 GB de RAM y un Ryzen 7 5800H. vLLM no cabe, así que el plan es **llama.cpp (`llama-server`) con Qwen2.5-7B-Instruct Q4_K_M**, con salida JSON por esquema y logprobs de los tokens 1–5. El modelo de 3B queda de respaldo. Esto es una desviación del PLAN, que decía vLLM, y se reporta en el informe.
- **Git**: no hacer commits, tags ni push salvo que el usuario lo pida explícitamente. Se dejan los cambios listos y se sugieren los comandos.
- **Anotación humana**: un LLM no debe poner ni sugerir etiquetas de los 600. El agente evaluado es un LLM, así que eso contaminaría la evaluación. Sí puede preparar la guía, la app y los análisis de acuerdo.
- **Muestra extra de 200 (para llegar a 800, pedida por el profesor el 20 oct)**: la etiquetó Claude con la guía v2 (`anotaciones/claude.csv`, bloque `extra`). Es un conjunto aparte: **no entra al acuerdo entre humanos ni al test**. Sirve para entrenar o ajustar líneas base y como dato adicional reportado como etiqueta de LLM. Antes de usarla se mide su coincidencia con una persona en 40 documentos de validación (`python -m vigilancia.acuerdo --validacion-llm`). La persona no debe abrir `claude.csv` antes de anotar esos 40.
- **Descargas**: la de la CREG se cortó y **no se reintentan** los actos fallidos. Hay 3.074 actos, frente a 1.120 en la propuesta; se reporta.
- **Decisiones aprobadas**: cuotas de normativa de 115 CREG y 60 CNO; peso S = 0,5; la normativa de gas se conserva como negativo difícil; las revistas entran al muestreo desde 2019.
- Estilo: código y documentos en español, sencillos y comentados como el código existente.

## 6. Estado (20 oct 2026) y lo que sigue

Hecho (semana 1, frente A y parte del B):

- Corpus de 17.509 documentos.
- Perfiles congelados.
- E1 y E3.
- Muestra de 600 con su asignación.
- App de anotación (con recordatorio "A = redes, B = plantas" y control de coherencia del tipo).
- Piloto de 60 anotado por los tres. Acuerdo bajo: κ binario 0,10 (A) y 0,24 (B); reporte en `reportes/acuerdo_piloto.md`.
- Guía de anotación v2 (sección 8 de la guía: qué cambió y por qué), pendiente de confirmar en una sesión del equipo.
- Muestra extra de 200 etiquetada por Claude: 18 relevantes para A y 16 para B.

Siguiente, en orden:

1. Sesión de una hora del equipo para confirmar la guía v2 con los desacuerdos del piloto (`reportes/desacuerdos_piloto.csv`). El consenso lo deciden las personas.
2. Santiago anota los 40 de validación de la muestra extra (ver `vigilancia/muestra_extra.py`) y se mide LLM frente a persona.
3. Los tres anotan dev (posiciones 61–140) con la guía v2; luego test.
4. Agente (frente C): montar `llama-server`, probar el prompt v0 en 20 documentos y medir la velocidad. Después, las herramientas y el modo bajo demanda.
5. Líneas base (frente B): `evaluate.py` con etiquetas de juguete, E2 y SetFit.

Decidido (20 oct): **test debe tener al menos 140 documentos sensibles al perfil** (relevantes para un perfil y no para el otro, según las personas). En el piloto salió el 23 % (14 de 60), lo que proyecta unos 100 en test. Si al anotar dev la proporción sigue baja, se agregan a test más candidatos sensibles (anotados por personas, con sus pesos recalculados) hasta llegar a 140.

Sugerencia del docente sobre ReAct: no es quitarlo del agente, sino **compararlo** con una variante sin ReAct (ablación) para medir cuánto aporta la "agencia". Ya está entre las 4 ablaciones del PLAN.

Pendientes por decidir:

- Si la app pregunta también el **proyecto** (A1/A2/B1/B2). El agente lo produce y la propuesta mide si avisa al responsable correcto.
- Para qué se usan las 200 etiquetas del LLM (entrenamiento de líneas base, más dev, o solo como análisis aparte), según salga la validación.
