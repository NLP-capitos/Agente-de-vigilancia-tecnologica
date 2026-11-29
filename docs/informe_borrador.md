# Agente de vigilancia tecnológica para empresas del sector eléctrico colombiano: relevancia condicionada a un perfil organizacional y justificación verificable

**Informe final (borrador)** · ISIS-4221 Procesamiento de Lenguaje Natural · Universidad de los Andes · 2026-2

Profesores: Rubén Francisco Manrique y Sandra Rueda.

Integrantes: Shaiel Mateo Jiménez Posada, Santiago Gomez Ordoñez y Wilson Andres Benavides Castro.

<!--
Borrador del 21 nov 2026. Cifras tomadas de docs/bitacora_informe.md y de los reportes de dev en reportes/
(oro del consenso de dev, corregido el 19 nov). Cuando dos fuentes difieren se usa la más reciente y se anota en un
comentario como este. Test y nivel 2 quedan como [PENDIENTE: ...]: no se inventa ninguna cifra.
Repositorio público: [PENDIENTE: enlace].
-->

---

## Resumen

[PENDIENTE: escribir al final, con las cifras de test. Unas 200 palabras: problema, agente, datos, resultado principal de PI1, PI2 y PI3, y la limitación principal.]

---

## 1. Introducción

### 1.1 Problema

Una empresa del sector eléctrico necesita seguir lo que cambia a su alrededor: normas nuevas, tecnologías y vulnerabilidades de sus equipos. Eso es la vigilancia tecnológica. El volumen de información crece más rápido que la capacidad de revisarla. CISA, por ejemplo, publicó 506 avisos de sistemas de control industrial en 2025, frente a 224 en 2019 (propuesta, sección 1.1).

Revisar todo a mano no es viable. Las palabras clave fallan con tecnologías nuevas y con avisos que no usan el vocabulario del sector. Un filtro muy estricto pierde documentos importantes; uno muy permisivo produce fatiga de alertas [1].

Además, la relevancia depende de quién lee. Una misma resolución puede ser clave para una empresa de redes y poco útil para un generador. Este proyecto trata ese problema como **filtrado por perfil** [3]: el perfil de la empresa es una entrada explícita, y el mismo documento se juzga frente a perfiles distintos.

### 1.2 Propuesta

Construimos un **agente** con un LLM local de pesos abiertos (≤8B parámetros). Lee documentos de fuentes en lista blanca y, para cada documento y perfil, produce seis salidas:

1. relevancia de 1 a 5, con un umbral de decisión;
2. áreas de la taxonomía (T1–T6, multietiqueta);
3. proyectos de la empresa a los que afecta;
4. tipo de hallazgo;
5. justificación con fragmentos literales del documento;
6. decisión: aceptar, descartar o escalar a una persona.

Funciona en tres modos: vigilancia continua (con presupuesto de páginas y lista blanca), notificación al responsable y consulta bajo demanda. Lo comparamos con líneas base más simples sobre un conjunto anotado a mano.

### 1.3 Preguntas de investigación

- **PI1.** ¿Cómo se comparan las líneas base (palabras clave, clasificador supervisado ligero y similitud semántica) con el agente condicionado por el perfil, con pocos datos anotados?
- **PI2.** ¿En qué medida las decisiones cambian en la dirección correcta cuando se cambia el perfil, en los documentos cuya relevancia depende del perfil?
- **PI3.** En vigilancia continua, ¿encuentra el agente los documentos relevantes con un costo de páginas razonable, los notifica al responsable correcto, con justificaciones fieles y una carga de alertas manejable?

### 1.4 Objetivos

**General.** Diseñar y evaluar un agente de vigilancia tecnológica que monitoree fuentes externas sobre innovación y ciberseguridad, determine y justifique su relevancia para empresas del sector eléctrico colombiano a partir de un perfil explícito, y notifique a los responsables.

**Específicos.**

1. Definir la taxonomía de áreas y de tipos de hallazgo, dos perfiles contrastantes y una guía de anotación.
2. Construir un corpus multifuente y bilingüe y un conjunto de evaluación anotado a mano.
3. Construir el registro de fuentes en lista blanca y una instantánea congelada para evaluar de forma reproducible.
4. Implementar el agente con herramientas, presupuesto y regla de decisión, en sus modos continuo, de notificación y bajo demanda.
5. Medir el agente frente a las líneas base, su robustez (perfil, periodo, fuente, idioma y prompt) y la fidelidad de sus justificaciones.

### 1.5 Contribuciones

[PENDIENTE: ajustar con los resultados de test.] Provisionalmente:

- Un conjunto de 600 documentos del sector eléctrico (más 108 sensibles al perfil) anotado por personas para dos perfiles, con el acuerdo medido antes del consenso.
- Un agente local de dos pasos (ficha sin perfil + nota por perfil) que corre en una GPU de 4 GB.
- Una comparación con seis líneas base, cuatro ablaciones, robustez y una simulación de vigilancia de 12 semanas.

---

## 2. Datos

### 2.1 Corpus multifuente

El corpus (`data/corpus.parquet`) tiene **17.509 documentos**, 7.046 en español. ATT&CK for ICS se usa como base de conocimiento y no se clasifica.

**Tabla 1.** Composición del corpus.

| Fuente | Documentos | Idioma | Notas |
| --- | --- | --- | --- |
| CREG | 3.074 | Español | Resoluciones y circulares 2015–2026, del Gestor Normativo |
| CNO | 281 | Español | Solo acuerdos; se descartaron 162 cartas, actas y presentaciones |
| Revistas colombianas | 3.312 | Español (16 en inglés) | DYNA, Ingeniería e Investigación, Energética; para el muestreo, solo desde 2019 |
| arXiv | 4.769 | Inglés | Resúmenes 2023–2026, con etiqueta débil por categoría |
| OpenAlex | 2.123 | Inglés y español | De 2.400 trabajos, los que tienen resumen en español o inglés |
| CISA | 3.950 | Inglés | Avisos ICS en CSAF (980 con sector Energy), commit `1db4681` |
| **Total** | **17.509** | 7.046 en español | |
| ATT&CK for ICS v19.2 | 149 pasajes | Inglés | Base de conocimiento (97 técnicas y 52 mitigaciones) |

Decisiones de construcción:

- **CREG: 3.074 actos, frente a 1.120 en la propuesta.** El Gestor Normativo carga por JavaScript el listado de cada año; ahora se piden esos listados directamente. La descarga se cortó en unos 3.150 de 3.306 actos y, por decisión del equipo, no se reintentaron los fallidos.
- **Normativa de gas:** se conserva. No se descarta de forma automática y sirve como negativo difícil, porque usa el mismo vocabulario regulatorio.
- **Idioma:** en revistas se toma del resumen guardado (el campo de OAI no sirve). En OpenAlex se completó el idioma faltante (unos 440) contando palabras vacías.
- **Limpieza:** reparación de mojibake (ftfy), título real de cada acto de la CREG y deduplicación por URL y SHA-256.

<!-- La propuesta decía 15.842 documentos; la diferencia sale casi toda de la CREG (3.074 frente a 1.120). -->

### 2.2 Perfiles y taxonomía

Los perfiles (`perfiles/A.yaml` y `B.yaml`) están congelados en la versión 1.0. La descripción de cada empresa y la prioridad de cada área vienen sin cambios de la Tabla 3 de la propuesta. El equipo agregó la descripción de cada área desde el punto de vista del perfil, el segundo proyecto de A y los responsables con correos de prueba.

- **Perfil A (redes):** transmisión y distribución, sin plantas. Proyectos **A1** (digitalizar subestaciones: IEC 61850, relés digitales, telecontrol) y **A2** (medición inteligente y reducción de pérdidas).
- **Perfil B (plantas):** generador con un parque solar con baterías y un proyecto eólico, sin redes de distribución. Proyectos **B1** (solar con baterías) y **B2** (eólico).

**Tabla 2.** Áreas y prioridad por perfil (P = prioritaria, peso 1; S = secundaria, peso 0,5; – = sin interés, peso 0).

| Área | A | B |
| --- | --- | --- |
| T1 Generación y renovables | – | P |
| T2 Transmisión, distribución y redes | P | S |
| T3 Almacenamiento | S | P |
| T4 Ciberseguridad OT e ICS | P | S |
| T5 Operación, digitalización y mantenimiento | P | S |
| T6 Regulación y mercado | S | P |

El peso multiplica el puntaje de cada área cuando un enfoque combina áreas en un puntaje por perfil.

**Tipos de hallazgo:** `cambio_regulatorio`, `oportunidad`, `vulnerabilidad_amenaza`, `resultado_investigacion` y `nueva_tecnologia`. En la anotación existe además `ninguno`.

### 2.3 Muestra anotada de 600

Muestreo estratificado con semilla 20261016 (`vigilancia/sampling.py`, `config/muestreo.yaml`).

- **Por fuente:** CREG 115, CNO 60, revistas 125, CISA 125, arXiv 100 y OpenAlex 75. El CNO está sobrerrepresentado porque trae los acuerdos de ciberseguridad y de pruebas. OpenAlex entra con estrato propio, en respuesta a un comentario del profesor.
- **Subestratos dentro de cada fuente:**

  | Subestrato | Documentos | Cómo se eligen |
  | --- | --- | --- |
  | Sensible | 250 | Mayor diferencia entre A y B según E1 y E3 |
  | Alto | 175 | Relevancia combinada en el percentil 70 o más |
  | Bajo | 175 | El resto |

- Cada documento guarda su **peso de inclusión**, para ponderar las métricas que dependen de la prevalencia.
- **Partición:** dev 180 y test 420, estratificada por fuente y subestrato. El piloto son 60 documentos de dev. 311 de los 600 están en español.
- **Reproducibilidad:** md5 de `data/muestra.csv` = `53e2ea531e5b88cccd84a3e438c843a6`.

### 2.4 Lote dirigido de 108 sensibles (test)

Con las etiquetas de un solo anotador, la proporción de documentos sensibles al perfil proyectaba unos 63 en test, lejos de la meta de 140 (decisión del 20 oct). Por eso se armó un **lote dirigido** de 108 candidatos fuera de todas las muestras (`vigilancia/muestra_sensibles.py`): 45 de CISA, 33 de la CREG, 28 del CNO y 2 de OpenAlex.

- Los eligió Claude (equipos de subestación o de generación renovable, acuerdos del CNO de plantas o de operadores de red, resoluciones generales de la CREG). Los anotó una persona (Santiago) sin ver qué perfil creía Claude que aplicaba. Solo cuentan los que la persona confirma.
- Resultado: 91 sensibles, 5 relevantes para los dos perfiles y 12 para ninguno; 57 relevantes para A y 44 para B.
- Es una selección no aleatoria (estrato `sensible_dirigido`, sin peso). **PI2 se reporta con y sin este estrato.** Son documentos de test: no se usan para entrenar ni ajustar nada.

### 2.5 Conjuntos etiquetados por un LLM (aparte)

Ninguno de estos conjuntos entra al acuerdo entre humanos ni a test. Todos se reportan como etiquetas de LLM.

**Tabla 3.** Conjuntos con etiquetas de Claude.

| Conjunto | Documentos | Relevantes A / B | Uso |
| --- | --- | --- | --- |
| Muestra extra (pedida por el profesor para llegar a 800; semilla 20261020) | 200 | 18 / 16 | Entrenar líneas base; banco de ejemplos de v9 |
| Lotes nivelados por tema (semilla 20261025) | 462 | 90 / 97 | Entrenamiento (307) y dev auxiliar `dev_llm` (155) |
| — partición `entrenamiento` | 307 | 60 / 65 | SetFit, XLM-R y ejemplos de `v9_qwen3` |
| — dev auxiliar `dev_llm` | 155 | 30 / 32 | Comparar versiones del agente (no para comparar con SetFit) |
| `claude_dev` (40 de dev sin etiqueta humana, autorizado el 25 oct) | 40 | — | Solo en el oro provisional `oro_dev180`; el oro final de dev es 100 % humano |
| `claude_test` (280 de test, aval del docente el 18 nov) | 280 | — | Solo control LLM frente a personas; no entra al oro |

- **Validación de la muestra extra** (23 oct, 40 documentos anotados por una persona sin ver las etiquetas del LLM; `reportes/acuerdo_validacion_llm.md`): κ binario 0,84 en A (98 % de acuerdo) y 0,54 en B (92 %); κ ponderado 1–5 de 0,85 en los dos; tipo κ 0,75. En B el κ cae con solo 3 desacuerdos porque hay pocos relevantes.
- **Debilidad de los lotes:** 82 de los 97 relevantes de B son normas de la CREG o el CNO, así que un clasificador puede aprender "norma = B".
- En `dev_llm`, E1 da AUC-PR 0,27 (A) y 0,36 (B), y E3 0,36 y 0,61.

### 2.6 Instantánea y lista blanca

Para el nivel 2 se generó una **instantánea local** (`vigilancia/instantanea.py`, 139 MB): un sitio estático con una página índice por fuente y semana ISO, y una página por documento. Las normas citadas ("Resolución CREG N de AAAA", "Acuerdo N") quedan enlazadas si están en el corpus. Se sirve en 127.0.0.1:8090, el único dominio de la lista blanca. La normativa base llega al agente por esos enlaces, no como una base de conocimiento aparte.

---

## 3. Anotación

### 3.1 Guía v1 y piloto

El piloto de 60 documentos lo anotaron los tres con la guía v1. Cada documento recibe nota de relevancia para A y para B (1–5), áreas, tipo de hallazgo, duda y notas. Relevante = nota 4 o 5.

**Tabla 4.** Acuerdo del piloto, antes de cualquier consenso (guía v1; `reportes/acuerdo_piloto.md`).

| Perfil | κ binario medio | % acuerdo binario | κ ponderado 1–5 | α ordinal | % relevantes |
| --- | --- | --- | --- | --- | --- |
| A | 0,10 | 68–87 % | 0,36–0,53 | 0,55 | 16 % |
| B | 0,24 | 63–92 % | 0,51–0,70 | 0,60 | 19 % |

- Áreas (κ medio): T1 0,68 · T2 0,37 · T3 0,16 · T4 0,93 · T5 0,16 · T6 0,56. Tipo de hallazgo: κ 0,55–0,64, α 0,58.
- El κ binario es bajo con un acuerdo bruto alto porque hay pocos positivos (paradoja del κ).
- Quedó bajo la meta de 0,6, así que se revisó la guía, como decía el plan.

Causas encontradas: cada anotador calibraba distinto el 4 (uno marcó 19 relevantes para A y otro 4); no se reconocían los actos particulares de otra empresa; hubo A y B invertidos en pruebas de generadores; avisos de CISA de equipos genéricos con notas de 1 a 4; tecnologías que la empresa no tiene; límites poco claros en T3 y T5; y `ninguno` aplicado de forma desigual.

### 3.2 Guía v2

La guía v2 (`docs/guia_anotacion.md`) la confirmaron los tres el 20 oct. Cambios principales:

- **El 4 exige poder nombrar a quién de la empresa se le reenvía el documento.**
- Frases concretas para reconocer actos particulares de otra empresa (nota 2 para el negocio al que pertenecen, 1 para el otro).
- Tabla por tipo de equipo para los avisos de CISA (de redes, de generación renovable, automatización genérica, software de diseño, otro sector).
- Reglas para tecnologías que la empresa no tiene, escala pequeña y pruebas de plantas del CNO.
- Definiciones más estrictas de T3 (solo almacenamiento estacionario) y T5; CISA siempre lleva T4, la CREG T6 y el CNO T5.
- La app recuerda "A = redes, B = plantas" y no deja guardar un tipo incoherente con las notas.

Wilson reanotó el piloto con la v2 (cambiaron 29 de 60 notas). El reporte del piloto usa las notas originales (v1).

### 3.3 Acuerdo antes del consenso: dev y test

Dev (120 documentos fuera del piloto) y test (420) se anotaron en pares rotativos con la guía v2: cada documento lo anotan dos personas.

**Tabla 5.** Acuerdo antes del consenso (`reportes/acuerdo_dev.md`, `reportes/acuerdo_test.md`).

| Bloque | Perfil | κ binario medio | α ordinal (1–5) | Par más alto | Par más bajo | % relevantes |
| --- | --- | --- | --- | --- | --- | --- |
| Piloto (v1) | A | 0,10 | 0,55 | 0,13 | 0,07 | 16 % |
| Piloto (v1) | B | 0,24 | 0,60 | 0,50 | 0,09 | 19 % |
| Dev | A | 0,48 | 0,77 | 0,72 | 0,32 | 16 % |
| Dev | B | 0,43 | 0,73 | 0,72 | 0,16 | 14 % |
| Test | A | 0,49 | 0,80 | 0,71 | 0,33 | 16 % |
| Test | B | 0,59 | 0,77 | 0,80 | 0,48 | 14 % |

**Tabla 6.** κ por área y tipo de hallazgo (media de los pares).

| Bloque | T1 | T2 | T3 | T4 | T5 | T6 | Tipo (α nominal) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Piloto (v1) | 0,68 | 0,37 | 0,16 | 0,93 | 0,16 | 0,56 | 0,58 |
| Dev | 0,77 | 0,78 | 0,32 | 0,92 | 0,29 | 0,75 | 0,67 |
| Test | 0,84 | 0,82 | 0,42 | 0,98 | 0,36 | 0,78 | 0,69 |

Lectura:

- La guía v2 sube mucho el acuerdo frente al piloto, pero el κ binario sigue bajo 0,6 (salvo B en test, 0,59).
- En la escala 1–5 el acuerdo es bueno (α de 0,73 a 0,80): el desacuerdo está sobre todo en el corte entre 3 y 4.
- Un anotador marca muchos más relevantes que los otros dos: en test, 80 en A y 57 en B de 280, frente a 25 y 25 de otro. El par con ese anotador tiene el κ más bajo.
- T3 y T5 siguen siendo las áreas con menos acuerdo.

<!-- Los nombres de los pares están en los reportes de acuerdo. Decidir con el equipo si el informe los nombra. -->

**Observación sobre test.** Los tiempos de guardado de test de dos anotadores son mucho más cortos que en dev (mediana de ~5 s entre documentos, frente a ~110 s en dev), porque gran parte se guardó en bloque. Dos filas de test venían marcadas por su autor como "SUGERENCIA IA, no anotación humana"; se quitaron y esos dos documentos quedan solo con la etiqueta del otro anotador del par.

### 3.4 Consenso y oro

**Dev.** Las personas resolvieron 92 documentos (54 de dev con desacuerdo binario o duda, y 38 del piloto). El oro (`predicciones/oro_dev_consenso.csv`, `vigilancia/oro_dev.py`) sigue una regla fijada antes de mirar resultados:

- documento en el consenso: la etiqueta del consenso;
- documento sin consenso: la mediana de los anotadores redondeada hacia abajo, las áreas marcadas por al menos la mitad y el tipo más frecuente.

En 11 casos la nota del consenso quedaba fuera del rango que pusieron los anotadores. Se ajustaron a ese rango, con confirmación del equipo, y dos tipos incoherentes con sus notas pasaron a `vulnerabilidad_amenaza`. **El oro final de dev tiene 180 documentos, todos humanos, con 19 relevantes para A y 17 para B.**

<!-- Antes de la corrección del 19 nov el oro tenía 18 y 15 relevantes. Todas las cifras de dev de este informe usan el oro corregido. -->

**Test.** El consenso llegó el 21 nov: 186 documentos (100 con desacuerdo binario y 86 solo con duda), todos completos y coherentes. 17 notas quedan fuera del rango de los anotadores; en 4 de ellas los dos habían puesto 4 en A y el consenso deja el documento como no relevante. **Decisión del equipo: se respeta el consenso tal cual, sin la corrección al rango que se aplicó en dev.** Se reporta como diferencia de procedimiento (sección 8).

El oro de test usa la misma regla de dev. Los 108 sensibles llevan la etiqueta de su único anotador. `claude_test.csv` no entra.

[PENDIENTE: oro de test (`anotaciones/oro.csv`): número de relevantes para A y B en test y en los 108.]

[PENDIENTE: conteo final de sensibles al perfil en test, con y sin el lote dirigido. Meta ≥ 140. Con las etiquetas de un solo anotador había 42 en su parte de test, más 91 del lote dirigido (133).]

### 3.5 Etiquetas de LLM aprobadas y cómo se reportan

El agente evaluado es un LLM, así que un LLM no debe poner ni sugerir etiquetas de los 600. Hubo excepciones aprobadas, siempre en archivos aparte con anotador `claude`:

1. **Muestra extra de 200 y lotes nivelados (662):** fuera de los 600; solo para entrenar o ajustar.
2. **40 de dev sin etiqueta humana** (`claude_dev.csv`, 25 oct): solo en el oro provisional `oro_dev180`. Desde el consenso, dev es 100 % humano.
3. **280 de test** (`claude_test.csv`, 18 nov, con aval del docente), porque una anotadora no había podido anotar su parte. El 19 nov ella entregó su parte, así que **test queda 100 % humano** y estas etiquetas solo sirven como control (LLM frente a personas).

Además, test se reporta también solo con etiquetas humanas de los dos anotadores sin el tercero, como control.

[PENDIENTE: control `claude_test` frente al oro humano en las mismas 280: κ binario por perfil.]

### 3.6 Nivel 2 con ayuda de IA (autorizado el 20 nov)

La revisión del nivel 2 (PI3) se hace completa, como en la propuesta: el pool (~250 documentos calificados por perfil con relevancia, proyecto y responsable) y la fidelidad de 100 decisiones. Por falta de tiempo del equipo, **Claude llena las plantillas en archivos propios** (`data/nivel2/*_claude.csv`) con las mismas columnas y reglas que las personas, con la guía v2 y sin ver qué sistema propuso cada documento. Se recomienda que una persona haga el solape del pool (30 documentos) y la segunda revisión de fidelidad, para reportar el acuerdo humano–Claude. Esto no toca los 600 del nivel 1.

---

## 4. Métodos

### 4.1 Líneas base

**Tabla 7.** Enfoques comparados.

| Enfoque | Qué es | Usa el perfil |
| --- | --- | --- |
| **E1** | Léxico por área y por proyecto (español e inglés, `perfiles/lexico.yaml`). Puntaje del área = log(1 + aciertos en título × 3 + aciertos por cada 1.000 palabras); del perfil = máximo del peso × el puntaje del área | Sí |
| **E2** | TF-IDF (1–2 gramas) + regresión logística, un modelo por perfil, entrenado con etiquetas débiles de metadatos. Sin los 108 sensibles ni `dev_llm`: 14.393 documentos, 3.757 positivos débiles para A y 4.749 para B | Lo aprende |
| **E3** | `intfloat/multilingual-e5-base`: similitud máxima entre pasajes del documento y la descripción de cada área; percentil en el corpus; máximo ponderado por prioridad | Sí |
| **Reranker** | `bge-reranker-v2-m3` (cross-encoder multilingüe): probabilidad del par (descripción del área, título + resumen); máximo sobre áreas ponderado por prioridad. Sin entrenamiento | Sí |
| **SetFit** | e5-base ajustado de forma contrastiva + regresión logística, un modelo por perfil. Etiquetas humanas de dev (validación cruzada de 5 folds) más la extra y la partición `entrenamiento` de Claude (507 documentos) | Lo aprende |
| **XLM-R** | `FacebookAI/xlm-roberta-base` ajustado de punta a punta (relevante o no), un modelo por perfil, con los mismos documentos y folds que SetFit | Lo aprende |
| **E4** | El agente (sección 4.2) | Sí |

**Etiquetas débiles (E2):** CISA sector Energy → T4; arXiv cs.CR ICS → T4, eess.SY → T5, physics.app-ph → T1 y T3, exigiendo además léxico eléctrico (el refinamiento de la propuesta); OpenAlex grupos de energía → T1 e ingeniería eléctrica → T2 y T5; revistas con palabras clave eléctricas → T2 y T5; CREG no gas → T6; CNO → T5. La etiqueta es positiva para un perfil si alguna de esas áreas es P o S para él.

**Ajustes por la GPU de 4 GB (SetFit y XLM-R):** se congela la matriz de embeddings de palabras (~70 % de los parámetros) y se usa gradient checkpointing, media precisión, textos de 256 tokens y lotes de 8. SetFit se implementó con sentence-transformers, sin la librería `setfit`, para no cambiar el entorno. XLM-R reemplaza a mDeBERTa porque el tokenizador de mDeBERTa necesita `sentencepiece`, que no está en el entorno.

<!-- La bitácora (secciones 3, 6 y 7) todavía dice que XLM-R está "sin correr"; corrió el 18 nov (25 min en GPU, 2,4 GB). -->

### 4.2 El agente (E4)

**Modelo y servidor.** Qwen3-8B Q4_K_M (licencia Apache 2.0, repositorio oficial, SHA-256 verificado) en llama.cpp (`llama-server`), con contexto de 8.192 tokens, temperatura 0 y salida JSON guiada por esquema. El razonamiento de Qwen3 va apagado (en el servidor y en cada llamada), para que la salida sea solo el JSON.

**Dos pasos (versión `v3_qwen3`).** En el piloto, cuando el perfil estaba en el prompt desde el principio, sesgaba la clasificación del documento: todo aviso era "equipo de redes" para A y "de generación" para B. Por eso se separa lo que no depende del perfil:

1. **Ficha sin perfil:** alcance (norma general, acto particular de otra empresa, aviso, investigación…), tipo de equipo, áreas y tipo de hallazgo.
2. **Nota por perfil:** con el perfil (negocio, prioridades, proyectos), la escala, las reglas de la guía, la ficha como dato y el documento, el modelo devuelve un JSON con la nota, la razón, el destinatario, las áreas, los proyectos, el tipo y los fragmentos.

**Puntaje por logprobs.** De los logprobs del dígito de la nota (1–5) salen `score` = valor esperado de la nota y `p_relevante` = P(4) + P(5). Es lo que ordenan la evaluación y la calibración.

**Lectura.** En normativa larga se leen el encabezado (300 palabras) y la parte resolutiva desde "RESUELVE" (1.200 palabras). En investigación, el texto es el resumen. En CISA, el sumario y las descripciones de las vulnerabilidades.

**Fragmentos.** Cada fragmento citado se verifica de forma literal contra el texto; los que no aparecen se descartan. En el piloto, entre el 87 y el 91 % de los fragmentos aparecían literalmente.

**Herramientas y ReAct** (`vigilancia/herramientas.py`, `vigilancia/react.py`). Las herramientas son `listar_indice`, `buscar` (TF-IDF sobre título y resumen), `leer_documento` (partes de 600 palabras), `seguir_enlace`, `recuperar_contexto` (149 pasajes de ATT&CK for ICS con e5) y `registrar_hallazgo`. La lista blanca, el presupuesto de páginas y la fecha de corte se aplican en el código, no en el prompt. En nivel 1, ReAct hace hasta 3 pasos {pensamiento, acción, argumento} con las acciones `leer_mas`, `seguir_enlace`, `consultar_attack` y `responder`, y luego califica con lo reunido. Solo se ofrecen las acciones posibles; desde el segundo paso solo van las primeras 150 palabras del recorte. **La versión elegida (`v3_qwen3`) no usa herramientas en nivel 1:** ReAct es una ablación (sección 4.5).

### 4.3 Calibración y escalamiento por costo

`vigilancia/calibracion.py`, ajustado solo en dev:

1. Regresión isotónica de `p_relevante`.
2. Dos puntos de operación: F1 máximo y exhaustividad ≥ 95 %.
3. Con la probabilidad calibrada p, se acepta si p ≥ t_alto, se descarta si p ≤ t_bajo y se escala en el medio. Los umbrales minimizan

   C = c_FN · FN + c_FP · FP + c_H · E,

   donde E es el número de escalados (se suponen bien resueltos por una persona).
4. Se reporta cómo cambian la tasa de escalamiento y la exhaustividad cuando c_FN / c_H va de 2 a 20.

**Costos: c_FN = 10, c_FP = 3, c_H = 1** (decisión del 18 nov, antes de test). Con los del PLAN (c_FN 10, c_FP 1, c_H 3) escalar nunca conviene: escalar cuesta 3 y una alerta falsa nunca cuesta más de 1. Con eso la calibración daba 0 % de escalamiento y aceptaba notas de 2 y 3. Una alerta falsa al responsable cuesta más que una revisión rápida de quien vigila, por la fatiga de alertas. Con los costos nuevos se escala cuando 0,1 ≲ p ≲ 0,67.

Los umbrales congelados para test (`umbrales/e4_v3_qwen3.json`) son los de la sección 6.1.5.

### 4.4 Selección de la versión del agente en dev

Todo se ajustó en dev. Test no se ha mirado.

**Tabla 8.** Versiones del agente probadas.

| Versión | Qué cambia | Resultado en dev | Decisión |
| --- | --- | --- | --- |
| v1 | Una llamada con perfil, escala y reglas | Sobrestima: 16 relevantes predichos frente a 4 humanos en 19 documentos | Descartada |
| v2 | Clasifica alcance, equipo y destinatario antes de la nota | El perfil sesga la clasificación | Descartada |
| **v3** | **Ficha sin perfil + nota por perfil** | Piloto: AUC-PR 0,63 (A) y 0,70 (B) | **Base** |
| v4 | Alcance y equipo deducidos de la fuente | Piloto: 0,29 y 0,27 | Descartada |
| v5, v6 | Reglas de aplicabilidad de la guía; aplicabilidad traducida por código; razón antes de la nota | v6: AUC-PR 0,25 y 0,49 frente a 0,37 y 0,65 de v3 (dev140, Qwen2.5) | No supera a v3 |
| v7, v8 | Cambios de v6 de a uno (leer el final del CNO; escala positiva) | v8 mejora B y daña A (McNemar A p = 0,02) | No supera a v3 |
| v9 | v3 + 4 ejemplos parecidos por perfil (banco de Claude) | AUC-PR 0,22 y 0,55; más falsas alarmas en A (p < 0,001) | Descartada |
| **v3_qwen3** | v3 con Qwen3-8B en vez de Qwen2.5-7B | dev140: 0,45 y 0,81 frente a 0,37 y 0,65 (McNemar no significativo) | **Elegida (25 oct)** |
| v9_qwen3 | v9 con el banco de 507 | Empata en AUC-PR en `dev_llm`; baja PI2 por decisión (68 % frente a 82 %) | Descartada |
| v10_qwen3 | Ficha con ámbito, carácter y producto; guía por perfil; desempate con `seguimiento` | dev180: AUC-PR A 0,39 frente a 0,46 (McNemar A p = 0,002) | No supera |
| p1–p4 | Cuatro paráfrasis del prompt de v3_qwen3 | Ninguna gana con p < 0,05 (sección 6.1.4) | Se mantiene v3_qwen3 |
| v3_qwen3_razona | Qwen3 piensa (tope de 384 tokens) antes de la nota | ~170 s por evaluación frente a ~45 s; dev180 tomaría 15–17 h | Descartada por costo, sin correr |

<!-- Las cifras de v1–v10 son de oros provisionales (piloto, dev140 con etiquetas de un anotador, oro_dev180); se citan como historia de la selección, no como resultados. -->

**Regla de selección, fijada el 7 nov, antes de ver el oro del consenso:** se cambia de versión solo si una alternativa supera a la original con McNemar p < 0,05 en algún perfil sin empeorar el otro. Elegir la mejor de cinco por diferencias dentro del ruido sobrestimaría su resultado en test.

### 4.5 Ablaciones

Cada una cambia una sola cosa sobre `v3_qwen3` (`config/agente.yaml`). Con `--reusar` se copia de `v3_qwen3` lo que tendría el prompt idéntico (que a temperatura 0 da la misma respuesta).

| Ablación | Qué cambia | Qué mide |
| --- | --- | --- |
| Sin perfil | El paso 2 ve "empresa del sector eléctrico colombiano", sin negocio, prioridades ni proyectos | Cuánto aporta el perfil; control de PI2 |
| Solo título y resumen | Los dos pasos leen título y resumen (sin resumen, las primeras 150 palabras) | Calidad frente a costo de lectura. En investigación el texto ya es el resumen |
| Con ReAct frente a sin ReAct | `react.py` frente a `agente.py` | El valor de la agencia en nivel 1 |
| Sin ATT&CK | ReAct sin `consultar_attack` | Valor del contexto en CISA y T4 |

### 4.6 Robustez

`vigilancia/robustez.py`: isotónica y umbral de F1 máximo en una parte, sin reajustar en la otra.

- **Temporal:** CISA hasta 2022 → desde 2023; lo mismo con la normativa.
- **Entre fuentes:** cada fuente → las demás.
- **Idioma:** español → inglés y al revés.
- **Formulación:** las 5 versiones del prompt (original + 4 paráfrasis), con media y desviación de F1 y AUC-PR. Las paráfrasis solo se corren en dev, así que la curva y el umbral salen de validación cruzada de 5 folds.
- **Perfil:** es PI2.

Una parte con menos de 5 relevantes lleva aviso. Sin positivos o sin negativos en la calibración, la fila queda vacía.

### 4.7 Métricas de nivel 1

`vigilancia/evaluate.py`:

- **Relevancia sin umbral:** AUC-PR, P@R95 y WSS@95.
- **Con umbral:** precisión, exhaustividad, especificidad, F1 y κ con el oro.
- **Áreas y tipo:** F1 micro y F1 macro por área (T1–T6); exactitud y F1 macro del tipo.
- **Calibración:** ECE con 10 bins.
- **Intervalos:** bootstrap por documento (1.000 remuestreos) y McNemar pareado.
- **Ponderación** por peso de inclusión (`--ponderar`).
- **PI2:** sobre los documentos sensibles (relevantes para un perfil y no para el otro según el oro), la proporción en que el enfoque cambia en la dirección correcta, **por decisión** (con el umbral) y **por orden** (el puntaje del perfil relevante es mayor que el del otro).

### 4.8 Simulación de vigilancia y métricas de nivel 2

`vigilancia/simulacion.py`: una ejecución por semana y perfil sobre la instantánea, viendo solo lo publicado hasta el domingo. **12 semanas desde el 6 de julio de 2026 (2026-S28 a S39)**, con 40 páginas por perfil y semana, y los umbrales calibrados con el consenso de dev.

1. Por fuente, abre el índice y la página de la semana.
2. El LLM filtra por título. En CISA, el filtro ve además el fabricante y los sectores (metadatos) y las primeras 30 palabras del aviso, sin la frase de riesgo. Esto no gasta páginas ni llamadas: los títulos de CISA casi nunca dicen qué es el equipo.
3. Lee los elegidos dentro del presupuesto y los evalúa con ficha y nota.
4. Decide con los umbrales de dev.
5. Si acepta o escala, notifica al responsable del proyecto con un correo .eml (enlace, áreas, proyectos, tipo, justificación y fragmentos).

**Dos recorridos.** En el del **agente**, el LLM elige qué fuentes revisar y en qué orden (ve el perfil, el presupuesto y las alertas de semanas anteriores) y, después de cada fuente, si sigue o se detiene. El **fijo** revisa las seis fuentes en orden y sirve de comparación.

**Pool de referencia** (`vigilancia/nivel2.py`): lo aceptado o escalado por el agente, el top-k semanal de E1 y E3 y una muestra al azar. Se califica por perfil con relevancia, proyecto y responsable, sin ver el origen ni lo que dijo el agente.

**Métricas** (propuesta, nivel 2): exhaustividad frente al pool, precisión de lo aceptado y de lo notificado, páginas por hallazgo relevante, alertas por semana, demora, tasa de escalamiento, exactitud de las decisiones automáticas, del proyecto y del responsable. Proporciones con IC de Wilson.

- La demora se mide hasta el domingo de la semana simulada.
- El proyecto acierta si el de la etiqueta está entre los que dijo el agente, o si ninguno de los dos nombra uno. El responsable acierta si es a quien se notificó.

**Fidelidad:** verificación literal automática de fragmentos; revisión de 100 decisiones (70 % notificaciones y 30 % descartes) por dos revisores; y RAGAS como apoyo, escrito con el LLM local (la librería no está en el entorno). En RAGAS cada afirmación de la justificación se clasifica como "documento" o "perfil", y solo las del documento se verifican contra el texto, porque lo que dice de la empresa no se puede verificar contra el documento.

### 4.9 Consulta bajo demanda y vigilancia en vivo

- **Consulta** (`vigilancia/consulta.py`): un PDF, HTML, TXT o enlace, evaluado con la misma ficha y nota, sin explorar nada más. Devuelve las seis salidas.
- **Vivo** (`vigilancia/vivo.py`): una página local en 127.0.0.1 con un formulario para subir documentos, un agente que vigila cada cierto tiempo solo lo nuevo, con presupuesto, y correos al responsable. Es una demostración, sin evaluación cuantitativa.

---

## 5. Configuración experimental

### 5.1 Hardware y software

- **PC del equipo:** RTX 3050 Ti Laptop de 4 GB de VRAM, 16 GB de RAM y Ryzen 7 5800H. Todo corre local: sin APIs externas, Kaggle ni Colab.
- **LLM:** llama.cpp (build b11476, CUDA 13.4, SHA-256 verificado). Qwen3-8B Q4_K_M (5,03 GB) con 20 de 36 capas en la GPU (~3,7 GB de 4). Qwen2.5-7B-Instruct Q4_K_M queda como resultado de dev y respaldo.
- **Velocidad (Qwen3-8B):** ~490 tokens/s al leer y 3,3–4,8 tokens/s al generar con esquema y logprobs. En dev, **~44 s por nota y ~9 s por ficha**.
- **Entorno:** conda `NLP` (Python 3.11, torch con CUDA).
- La GPU no admite dos cargas a la vez: el LLM usa ~3,7 GB y SetFit, XLM-R o el reranker ~2,5 GB.

**Tabla 9.** Costo de cómputo medido.

| Corrida | Tiempo de PC |
| --- | --- |
| Agente v3_qwen3, 140 de dev | 3,8 h |
| Ablaciones en dev180 (sin perfil, título y resumen, ReAct, sin ATT&CK) | 12,3 h |
| Cada paráfrasis en dev180 | ~6 h |
| SetFit con validación cruzada (5 folds) | ~5 h |
| XLM-R con validación cruzada | 25 min |
| v3_qwen3_razona, estimado para dev180 | 15–17 h (no se corrió) |

Las corridas largas se hicieron por tardes y noches con una cola que se para y se reanuda sin perder ni duplicar evaluaciones (`scripts/corrida/`).

### 5.2 Particiones y oros

| Conjunto | Documentos | Relevantes A / B | Etiquetas | Uso |
| --- | --- | --- | --- | --- |
| Dev (oro del consenso) | 180 | 19 / 17 | Humanas | Elegir versión, calibrar, umbrales, entrenar SetFit y XLM-R (validación cruzada) |
| `dev_llm` | 155 | 30 / 32 | Claude | Comparar versiones del agente |
| Test | 420 | [PENDIENTE] | Humanas | Evaluación única |
| Sensibles dirigidos | 108 | 57 / 44 (un anotador) | Humanas | PI2 (con y sin este estrato) |

En dev, SetFit y XLM-R solo predicen los 140 documentos que tenían etiqueta humana cuando se entrenaron (validación cruzada), así que su n es 140.

### 5.3 Evaluación única en test

- **Test se evalúa una sola vez**, al final, con todo congelado: agente `v3_qwen3`, umbrales `umbrales/e4_v3_qwen3.json` calibrados con el consenso de dev y costos c_FN 10, c_FP 3, c_H 1.
- Todo uso con test exige un argumento explícito en el código (`--confirmo-test`, `--incluir-test`).
- Las predicciones de test se generaron sin evaluarlas, con el visto bueno del equipo.

**Alcance de las predicciones de test (recorte del 19 nov)**, para bajar de ~50 a ~38 h de PC:

| Enfoque | Test (420 × 2 perfiles) | 108 sensibles |
| --- | --- | --- |
| Agente v3_qwen3 | Sí (840) | Sí (216) |
| Sin perfil | Sí (840) | Sí (216) |
| Solo título y resumen | Sí (840) | No |
| Con ReAct | Sí (840) [PENDIENTE: en curso en la cola] | No |
| ReAct sin ATT&CK | Solo CISA y T4 (264) [PENDIENTE] | No |
| E1, E3 | Todo el corpus | Sí |
| E2, reranker | [PENDIENTE: verificar cobertura de test] | [PENDIENTE] |
| SetFit, XLM-R | [PENDIENTE: reentrenar con el oro del consenso y predecir test] | [PENDIENTE: SetFit final no predice los 108] |

---

## 6. Resultados

### 6.1 Dev (oro del consenso, 180 documentos)

Todas las cifras de esta sección son de dev, con el umbral de F1 máximo en los mismos datos (optimista). Sirven para elegir y explicar, no como resultado final. Con 19 y 17 relevantes, los intervalos son anchos.

#### 6.1.1 PI1: comparación de enfoques

**Tabla 10.** Nivel 1 en dev (`reportes/resultados_devcons/dev/tablas.md`). Mejor valor por columna en negrita.

| Enfoque | n | AUC-PR A [IC 95 %] | AUC-PR B [IC 95 %] | F1 A | F1 B | κ A | κ B | ECE A / B |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 léxico | 180 | 0,27 [0,15; 0,47] | 0,44 [0,22; 0,64] | 0,37 | 0,44 | 0,27 | 0,36 | — |
| E2 TF-IDF | 180 | 0,19 [0,12; 0,34] | 0,25 [0,14; 0,46] | 0,36 | 0,42 | 0,24 | 0,34 | 0,37 / 0,40 |
| E3 e5 | 180 | 0,20 [0,10; 0,39] | 0,56 [0,35; 0,79] | 0,26 | 0,62 | 0,16 | 0,57 | — |
| Reranker | 180 | 0,17 [0,09; 0,35] | 0,26 [0,14; 0,47] | 0,24 | 0,40 | 0,07 | 0,32 | — |
| SetFit* | 140 | 0,31 [0,11; 0,57] | **0,82** [0,63; 0,99] | 0,40 | **0,83** | 0,33 | **0,81** | 0,10 / **0,03** |
| XLM-R* | 140 | 0,34 [0,14; 0,56] | 0,53 [0,29; 0,76] | 0,36 | 0,55 | 0,29 | 0,47 | 0,22 / 0,13 |
| **Agente v3_qwen3** | 180 | **0,49** [0,29; 0,71] | 0,73 [0,53; 0,90] | **0,54** | 0,70 | **0,49** | 0,66 | **0,08** / 0,07 |

\* Entrenados con las etiquetas de dev de un solo anotador, antes del consenso, y evaluados por validación cruzada en 140 documentos (14 relevantes en A y 15 en B). Se reentrenan con el oro del consenso antes de test.

Otras métricas del agente: P@R95 0,14 (A) y 0,20 (B); WSS@95 0,18 y 0,48; F1 macro de áreas 0,46; F1 macro de tipo 0,32 y 0,44; acierto en tipo 59 % y 65 %.

<!-- reportes/evaluacion_devcons_todo.md (19 nov, 00:46) da acierto en tipo de 61 % y 66 %; tablas.md (19 nov, 18:38, después de corregir dos tipos del oro) da 59 % y 65 %. Se usa el más reciente. Los IC de bootstrap difieren en la segunda cifra entre los dos reportes. -->

**Tabla 11.** McNemar pareado del agente frente a cada línea base (b = solo la línea base acierta; c = solo el agente).

| Frente a | A: b / c | A: p | B: b / c | B: p |
| --- | --- | --- | --- | --- |
| E1 | 11 / 28 | 0,009 | 6 / 22 | 0,004 |
| E2 | 7 / 36 | < 0,001 | 6 / 24 | 0,001 |
| E3 | 5 / 22 | 0,002 | 5 / 8 | 0,581 |
| Reranker | 8 / 99 | < 0,001 | 7 / 22 | 0,008 |
| SetFit | 5 / 13 | 0,096 | 7 / 3 | 0,344 |
| XLM-R | 5 / 13 | 0,096 | 4 / 15 | 0,019 |

<!-- En la tabla de McNemar del reporte el orden es "agente vs línea base" o "línea base vs agente" según el par; aquí se reordenó para que c sea siempre el agente. -->

**Segundo punto de operación (exhaustividad ≥ 95 %, en los mismos datos):** el agente queda con precisión 0,14 en A y 0,20 en B (F1 0,24 y 0,34). Las líneas base quedan entre 0,10 y 0,18 de precisión.

Lectura:

- **En A, el agente es el mejor** y supera con significancia a E1, E2, E3 y el reranker. Frente a SetFit y XLM-R la diferencia no es significativa (p = 0,096), con n = 140.
- **En B, SetFit sale por encima** (0,82 frente a 0,73), sin diferencia significativa (p = 0,344). SetFit usa etiquetas de Claude que, en B, son casi todas normas, igual que muchos relevantes de dev.
- E3 es competitivo en B (0,56) y débil en A (0,20). E2 y el reranker, sin etiquetas humanas, quedan poco por encima del azar en A (0,19 y 0,17, con una proporción de relevantes de ~0,11).
- El agente es el mejor calibrado antes de la isotónica entre los que dan probabilidad (ECE 0,08 y 0,07), salvo SetFit en B.

**Figura 1.** `reportes/resultados_devcons/dev/figura1_precision_exhaustividad.png`
*Pie:* Curvas de precisión–exhaustividad de los enfoques en dev (oro del consenso, 180 documentos; SetFit y XLM-R en 140), por perfil. [En la versión final, la figura de test.]

**Combinación con el agente (18 nov, oro provisional de 140 documentos).** Combinar el agente con SetFit o XLM-R (peso por validación cruzada o promedio de rangos) no mejora A (0,36–0,46 frente a 0,45 del agente solo); en B queda entre 0,77 y 0,83, frente a 0,81 del agente solo. Se descartó como solución para A.

#### 6.1.2 PI2: cambio de perfil

**Tabla 12.** PI2 en dev: 26 documentos sensibles (21 para SetFit y XLM-R).

| Enfoque | Sensibles | Por decisión [IC 95 %] | Por orden |
| --- | --- | --- | --- |
| E1 | 26 | 54 % [35; 71] | 77 % |
| E2 | 26 | 31 % [17; 50] | 54 % |
| E3 | 26 | 27 % [14; 46] | 81 % |
| Reranker | 26 | 50 % [32; 68] | 81 % |
| SetFit | 21 | 57 % [37; 76] | 71 % |
| XLM-R | 21 | 38 % [21; 59] | 71 % |
| **Agente v3_qwen3** | 26 | **69 %** [50; 83] | **88 %** |
| Agente sin perfil | 26 | 27 % [14; 46] | 0 % |

<!-- La bitácora (19 nov, oro sin corregir) da al agente 60 % por decisión; con el oro corregido el reporte da 69 %. -->

- El agente es el que más cambia en la dirección correcta, por decisión y por orden.
- Sin el perfil, el orden da 0 % por construcción: el prompt es igual para A y B, así que los puntajes coinciden.
- Con 26 sensibles el intervalo es de unos ±17 pp: es indicativo. La medida real es en test.

**Figura 3.** `reportes/resultados_devcons/dev/figura3_pi2.png`
*Pie:* PI2 en dev: proporción de documentos sensibles en los que cada enfoque cambia en la dirección correcta al pasar de A a B, con IC 95 %.

#### 6.1.3 Ablaciones

**Tabla 13.** Ablaciones del agente en dev (oro del consenso).

| Variante | AUC-PR A | AUC-PR B | F1 A | F1 B | PI2 decisión | PI2 orden | Pág./doc (A / B) | McNemar frente a v3 (A; B) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **v3_qwen3 (sin ReAct)** | **0,49** | **0,73** | 0,54 | 0,70 | 69 % | 88 % | 1,00 | — |
| Sin perfil | 0,22 | 0,43 | 0,40 | 0,55 | 27 % | 0 % | 1,00 | p < 0,001; p = 0,109 |
| Solo título y resumen | 0,42 | 0,71 | 0,52 | 0,65 | 73 % | 81 % | 1,00 | p = 0,302; p = 0,774 |
| Con ReAct | 0,41 | **0,73** | 0,52 | 0,69 | 65 % | 88 % | 1,49 / 1,46 | p = 0,549; p = 0,549 |
| Con ReAct, sin ATT&CK | **0,49** | 0,71 | **0,59** | **0,73** | 65 % | 88 % | 1,52 / 1,41 | p = 0,375; p = 0,344 |

<!-- Con oro_dev180 (5 nov, con 40 etiquetas de Claude), sin perfil frente a v3 en B daba p = 0,021; con el consenso da p = 0,109. -->

- **El perfil es lo que más aporta.** Sin él, el AUC-PR cae a menos de la mitad en A (0,49 → 0,22) y de 0,73 a 0,43 en B, y PI2 por decisión baja de 69 % a 27 %. Es la evidencia de que el agente usa el perfil y no solo el tema.
- **Leer el documento completo** ayuda poco en esta medida (0,49 frente a 0,42 en A; 0,73 frente a 0,71 en B), sin significancia. Con el oro anterior, la ganancia estaba sobre todo en B.
- **ReAct no mejora al agente** y cuesta ~1,5 páginas por documento. En dev180 (5 nov) no se usó ninguna herramienta, o la nota se copió de v3, en 199 de 360 evaluaciones; las acciones fueron 125 "leer más", 96 ATT&CK y 49 "seguir enlace".
- **ATT&CK:** sin ATT&CK, ReAct queda mejor en A que con ATT&CK (0,49 frente a 0,41; p = 0,070). Con el oro anterior, en los 55 documentos de CISA o T4, ATT&CK daba en A 0,51 frente a 0,41 (p = 0,007), un indicio con pocos datos. [PENDIENTE: recalcular el subconjunto CISA/T4 con el oro del consenso.]

**Figura 4.** `reportes/resultados_devcons/dev/figura4_ablaciones.png`
*Pie:* Ablaciones del agente en dev: F1 y páginas por documento de cada variante, por perfil.

#### 6.1.4 Formulación del prompt y elección de versión

**Tabla 14.** Paráfrasis en dev (umbral de F1 máximo en los mismos datos; `reportes/evaluacion_devcons_todo.md`).

| Versión | AUC-PR A | AUC-PR B | F1 A | F1 B | PI2 decisión | PI2 orden | McNemar frente a v3 (A; B) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v3_qwen3 (original) | 0,49 | 0,73 | 0,54 | 0,70 | 69 % | 88 % | — |
| p1 (formal) | 0,37 | 0,77 | 0,52 | 0,71 | 77 % | 96 % | 0,143; 0,508 |
| p2 (condicional) | 0,42 | 0,78 | 0,51 | 0,78 | 65 % | 88 % | 0,289; 0,289 |
| p3 (telegráfico) | 0,39 | 0,82 | 0,54 | 0,76 | 69 % | 85 % | 0,754; 0,289 |
| p4 (conversacional) | 0,40 | 0,82 | 0,49 | 0,77 | 69 % | 88 % | 0,109; 0,180 |

**Robustez de formulación** (curva y umbral por validación cruzada de 5 folds; `reportes/robustez_parafrasis_devcons.md`): AUC-PR de **0,41 ± 0,05 en A y 0,78 ± 0,04 en B**; F1 de 0,47 ± 0,02 y 0,64 ± 0,08. B es estable; A es más sensible a la redacción.

**Aplicación de la regla de selección:** ninguna paráfrasis supera a la original con p < 0,05 (A: p ≥ 0,11; B: p ≥ 0,18). **Se mantiene `v3_qwen3`.**

#### 6.1.5 Calibración y escalamiento

**Tabla 15.** Calibración del agente con el oro del consenso (`reportes/calibracion_e4_v3_qwen3.md`).

| Perfil | ECE antes | t (F1 máx.) | t (R ≥ 95 %) | t_bajo | t_alto | % escalado | Exhaustividad |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 0,079 | 0,40 | 0,03 | 0,10 | 0,80 | 9 % | 58 % |
| B | 0,070 | 0,40 | 0,03 | 0,04 | 0,83 | 10 % | 88 % |

<!-- La bitácora (19 nov) da 61 % en A y 93 % en B; son del oro sin corregir (18 y 15 relevantes). El reporte, con 19 y 17 relevantes, da 58 % y 88 %. -->

El ECE después de calibrar en los mismos datos es 0 por construcción; el valor reportable es el de test.

**Tabla 16.** Sensibilidad de la política al cociente c_FN / c_H (c_FP = 3, c_H = 1).

| c_FN / c_H | A: % escalado | A: exhaustividad | B: % escalado | B: exhaustividad |
| --- | --- | --- | --- | --- |
| 2 | 0 % | 26 % | 2 % | 59 % |
| 5 | 9 % | 58 % | 10 % | 88 % |
| 10 | 9 % | 58 % | 10 % | 88 % |
| 20 | 51 % | 95 % | 10 % | 88 % |

- Con los costos elegidos, el agente escala 1 de cada 10 documentos en cada perfil.
- En A, llegar al 95 % de exhaustividad exige escalar la mitad: la parte baja del orden del agente para A no distingue bien.
- Con los costos del PLAN (c_FP 1, c_H 3) no se escalaba nada y se aceptaban notas de 2 y 3.

**Figura 2.** `reportes/resultados_devcons/dev/figura2_confiabilidad.png`
*Pie:* Diagrama de confiabilidad del agente antes y después de la calibración isotónica en dev. La curva "después" sale de validación cruzada, para no medirla en los datos del ajuste.

#### 6.1.6 Robustez en dev

`reportes/robustez_devcons.md`. Muchas particiones tienen 3 o menos relevantes en la parte de calibración, así que sirven como descripción, no como conclusión.

**Tabla 17.** Robustez del agente en dev: filas sin aviso de pocos positivos, o con aviso solo en un lado.

| Eje | Calibra → evalúa | Perfil | Relev. cal. / eval. | F1 | AUC-PR | Aviso |
| --- | --- | --- | --- | --- | --- | --- |
| Idioma | español → inglés | A | 7 / 12 | 0,47 | 0,57 | — |
| Idioma | inglés → español | A | 12 / 7 | 0,44 | 0,53 | — |
| Idioma | inglés → español | B | 3 / 14 | 0,79 | 0,83 | Pocos en calibración |
| Idioma | español → inglés | B | 14 / 3 | 0,22 | 0,14 | Pocos en evaluación |
| Fuente | CISA → las demás | A | 7 / 12 | 0,28 | 0,57 | — |
| Fuente | CNO → las demás | B | 10 / 7 | 0,45 | 0,43 | — |
| Temporal | normativa ≤ 2022 → ≥ 2023 | B | 8 / 6 | 0,67 | 0,90 | — |
| Temporal | CISA ≤ 2022 → ≥ 2023 | A | 3 / 4 | 0,33 | 0,58 | Pocos en las dos |

- En A, el agente es más débil cuando el umbral se fija con CISA (F1 0,28): el umbral de CISA no sirve para el resto.
- En revistas, arXiv y OpenAlex no hay relevantes de B en dev, así que esas particiones no se pueden calibrar.
- En AUC-PR, E1 y E3 quedan por debajo del agente en todas las particiones de A.

#### 6.1.7 Resultado en el dev auxiliar (`dev_llm`, etiquetas de Claude)

Sirve para comparar versiones del agente, no para compararlo con SetFit: SetFit se entrenó con etiquetas del mismo anotador y de los mismos lotes.

| Enfoque | AUC-PR A | AUC-PR B | PI2 decisión / orden (50 sensibles) |
| --- | --- | --- | --- |
| E1 | 0,27 | 0,36 | 74 % / 84 % |
| E3 | 0,36 | 0,61 | 46 % / 80 % |
| SetFit (humano + Claude) | 0,70 | 0,96 | 78 % / 92 % |
| Agente v3_qwen3 | 0,49 | 0,78 | 82 % / 96 % |
| Agente v10_qwen3 | 0,50 | 0,75 | 78 % / 94 % |

### 6.2 Test

[PENDIENTE: evaluación única de test (plan de cierre, §4.4), con `anotaciones/oro.csv` congelado y los umbrales de dev. Las tablas tendrán esta forma.]

**Tabla 18 (forma).** PI1 en test, sin ponderar y ponderado por peso de inclusión.

| Enfoque | Perfil | n | Relev. | P | R | Esp. | F1 [IC 95 %] | AUC-PR [IC 95 %] | P@R95 | WSS@95 | ECE | κ | F1 macro áreas | F1 macro tipo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1, E2, E3, reranker, SetFit, XLM-R, agente | A / B | [PENDIENTE] | | | | | | | | | | | | |

**Tabla 19 (forma).** McNemar pareado del agente frente a cada línea base en test (b, c, p por perfil). [PENDIENTE]

**Tabla 20 (forma).** Segundo punto de operación (exhaustividad ≥ 95 %, umbral de dev). [PENDIENTE]

**Tabla 21 (forma).** PI2 en test.

| Enfoque | Sensibles (test aleatorio) | Por decisión [IC] | Por orden | Sensibles (con dirigidos) | Por decisión [IC] | Por orden |
| --- | --- | --- | --- | --- | --- | --- |
| [PENDIENTE] | | | | | | |

**Tabla 22 (forma).** Ablaciones en test.

| Variante | AUC-PR A / B | F1 A / B | PI2 decisión / orden | Pág./doc | McNemar frente a v3 |
| --- | --- | --- | --- | --- | --- |
| v3_qwen3, sin perfil, solo título y resumen, con ReAct | [PENDIENTE] | | | | |
| ReAct sin ATT&CK (solo CISA y T4) | [PENDIENTE] | | | | |

**Tabla 23 (forma).** Calibración y escalamiento en test con los umbrales de dev.

| Perfil | ECE antes | ECE después | t_bajo | t_alto | % escalado | Exhaustividad | Precisión de lo aceptado | Costo C |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A / B | [PENDIENTE] | | 0,10 / 0,04 | 0,80 / 0,83 | | | | |

**Tabla 24 (forma).** Robustez en test (temporal, entre fuentes, idioma), como la Tabla 17. [PENDIENTE]

**Tabla 25 (forma).** Controles de etiquetas en test.

| Control | κ binario A | κ binario B | Resultado del agente (AUC-PR A / B) |
| --- | --- | --- | --- |
| Oro con solo etiquetas humanas de dos anotadores | — | — | [PENDIENTE] |
| Claude (`claude_test`) frente al oro humano, 280 documentos | [PENDIENTE] | [PENDIENTE] | — |

**Figuras de test.** [PENDIENTE: `python -m vigilancia.resultados --incluir-test --oro-test anotaciones/oro.csv --ponderar` regenera las figuras 1 a 4 en `reportes/resultados/test/`.]

### 6.3 Nivel 2: vigilancia continua (PI3)

[PENDIENTE: métricas de nivel 2 (`python -m vigilancia.nivel2 metricas --sim data/simulacion_agente data/simulacion --out reportes/nivel2.md`), cuando estén el pool y la fidelidad consolidados.]

**Tabla 26 (forma).** Nivel 2 por recorrido y perfil (12 semanas, 40 páginas por semana y perfil).

| Recorrido | Perfil | Exhaustividad frente al pool [IC] | Precisión aceptados | Precisión notificaciones | Páginas por hallazgo | Alertas por semana | Demora (días) | % escalado | Exactitud decisiones automáticas | Exactitud proyecto | Exactitud responsable |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Agente | A / B | [PENDIENTE] | | | | | | | | | |
| Fijo | A / B | [PENDIENTE] | | | | | | | | | |
| Barrido E1 / E3 (top-k) | A / B | [PENDIENTE] | | | — | | | — | — | — | — |

**Tabla 27 (forma).** Fidelidad de las justificaciones.

| Medida | Valor |
| --- | --- |
| Fragmentos generados que aparecen literalmente | [PENDIENTE] |
| Revisión de 100 decisiones: fiel (revisor 1: Claude) | 92 % (provisional) |
| Revisión de 100 decisiones: fragmentos que sustentan (revisor 1: Claude) | 96 % (provisional) |
| Revisión de 100 decisiones: segundo revisor y κ entre revisores | [PENDIENTE] |
| RAGAS (método 2), media de fidelidad | [PENDIENTE] |
| Afirmaciones sobre el perfil por justificación (no verificables) | [PENDIENTE] |

<!-- Fidelidad de Claude: bitácora, 21 nov (data/nivel2/fidelidad_claude.csv). Es un solo revisor y además un LLM. -->

**Figura 5.** [PENDIENTE: `reportes/resultados/<dev|test>/figura5_*.png`]
*Pie:* Nivel 2: exhaustividad acumulada frente a páginas visitadas, y alertas por semana, para los dos recorridos y los dos perfiles.

**Evidencia cualitativa previa (no es medición).**

- **Prueba de humo (18 nov, 1 semana):** el plan del recorrido del agente cambia con el perfil (A empieza por CNO y CISA; B por la CREG). Leyó 5 documentos y generó 4 alertas con correos bien formados.
- **Demo en vivo (19 nov, 12 documentos, umbrales provisionales):** el filtro nuevo de CISA recupera el aviso de una RTU de subestaciones que el filtro por título descartaba. Ningún negativo pasó. Con los costos nuevos no hubo alertas falsas directas; dos relevantes se escalaron en vez de aceptarse.

---

## 7. Análisis de errores

### 7.1 Dev

`reportes/errores_dev.md`, con el umbral de F1 máximo sobre `p_relevante` en dev: **en A, 9 FN y 8 FP; en B, 3 FN y 9 FP.** Tres patrones explican casi todos los errores.

1. **CISA: la ficha clasifica mal el equipo (7 de los 12 FN).** Equipos de red o subestación (Hitachi XMC20; Hitachi AFS, AFR y AFF; Siemens SWT3000, que es teleprotección; SIMARIS; RUGGEDCOM) y un controlador eólico (Nordex NC2) quedan como "automatización genérica", "otro sector" o, en el caso del SWT3000, "generación renovable". La nota hereda el error. El texto del aviso casi nunca dice dónde se usa el equipo. v10 intentó atacar esto sin éxito.
2. **Normativa general o de otra empresa sobrestimada (9 de los 17 FP, sobre todo de la CREG).** Resoluciones de remuneración de una empresa concreta, convocatorias de la UPME y circulares de mercado reciben 4–5, aunque a veces la ficha sí detecta el acto particular. Pasa con más fuerza en B, donde T6 es prioritaria.
3. **Procedimientos del CNO sobre parámetros del STN y de plantas, subestimados en A (2 FN).** El agente lee "plantas de generación" y descarta, aunque también obligan a los activos del STN.

Los demás son casos aislados de investigación (carga de vehículos eléctricos, pérdidas en puesta a tierra, simuladores y mercados en arXiv).

**Otros errores observados en el desarrollo:**

- Algunas razones son inventadas (por ejemplo, "la empresa no opera en el SIN").
- Con Qwen2.5, el orden de los campos del JSON cambiaba la decisión: si elegía el destinatario antes de razonar, respondía "ninguno" (271 de 280 evaluaciones) y la nota quedaba en 2.
- La ficha tendía a elegir la primera opción de cada lista ("norma_general" en 72 de 101 avisos y artículos).
- **Empates en A:** P(4) + P(5) < 0,01 en 254 de 335 documentos para A, así que en la zona media el orden lo decide el ruido.

### 7.2 Test

[PENDIENTE: análisis de unos 50 errores del agente en test, etiquetados por causa (perfil ambiguo, documento truncado, vocabulario de CISA, fragmento mal citado, acto particular), como pide el PLAN. Comparar con los tres patrones de dev.]

---

## 8. Discusión, limitaciones y desviaciones

### 8.1 Discusión (provisional, con dev)

[PENDIENTE: reescribir con test.]

- **El perfil explícito es lo que hace funcionar al agente.** Sin perfil, el AUC-PR cae de 0,49 a 0,22 en A y de 0,73 a 0,43 en B, y PI2 por decisión baja de 69 % a 27 %. Esto responde al vacío de la propuesta: un sistema en el que el perfil es una entrada y el mismo documento se juzga frente a perfiles distintos.
- **Separar la ficha sin perfil reduce el sesgo de confirmación del perfil.** Cuando el perfil estaba presente desde el primer paso, el modelo clasificaba los equipos según el perfil que tenía delante.
- **Un modelo de 8B no aplica de forma fiable listas largas de reglas.** Las versiones con más reglas (v5, v6, v10) o con ejemplos (v9) no mejoraron a v3. Los ejemplos parecidos anclan la nota al ejemplo.
- **La agencia (ReAct) no aporta en nivel 1** con este modelo: casi siempre responde sin herramientas y cuesta un 50 % más de páginas. Su valor se mide en nivel 2, donde el agente decide qué fuentes revisar y cuándo parar.
- **A es más difícil que B.** El agente es más débil en A por los avisos de CISA (el texto no dice dónde se usa el equipo) y por la parte baja de su orden. En B, una línea base supervisada entrenada con etiquetas de LLM llega a un AUC-PR parecido o mayor.

### 8.2 Limitaciones

- **Pocos relevantes en dev** (19 y 17) e intervalos anchos. La elección de versión se hizo con una regla fija para no sobreajustar a dev.
- **Acuerdo humano moderado.** El κ binario quedó bajo 0,6 en dev y en A de test. El techo de cualquier sistema está limitado por ese acuerdo, sobre todo en el corte 3–4.
- **Etiquetas de LLM y evaluador LLM.** La muestra extra, los lotes y el nivel 2 usan etiquetas de Claude, y el agente evaluado también es un LLM: hay riesgo de sesgo a favor de los LLM. SetFit y XLM-R se entrenan en parte con esas etiquetas. Los lotes de B son casi todos normas.
- **Lote dirigido de sensibles:** selección no aleatoria, anotada por una sola persona.
- **Tiempos de anotación de test** mucho más cortos que en dev en dos anotadores.
- **Fidelidad sin documentos de los 600 ni de los 108**, porque mostrar lo que dijo el agente sería sugerir la etiqueta.
- **RAGAS:** quien juzga es el mismo modelo que escribió la justificación, y el juez cambia de opinión en afirmaciones al límite.
- **Cómputo:** con 4 GB de VRAM, el razonamiento de Qwen3 cuesta casi 4 veces más por evaluación; SetFit y XLM-R necesitan embeddings congelados y textos de 256 tokens.
- **Lectura parcial de normativa larga** (encabezado y parte resolutiva) y de avisos sin metadatos de tipo de producto.
- **La tabla de aplicabilidad y las reglas del prompt** están escritas a mano para A y B; un perfil nuevo exigiría revisarlas.
- **Corpus:** CISA no es colombiana; los negativos de arXiv son de temas muy lejanos; las muestras de arXiv y OpenAlex son pequeñas frente a su volumen real.

### 8.3 Desviaciones frente a la propuesta y el PLAN

**Tabla 28.** Desviaciones.

| Qué | Propuesta o PLAN | Lo que se hizo | Por qué |
| --- | --- | --- | --- |
| Actos de la CREG | 1.120 | 3.074 (descarga cortada en ~3.150 de 3.306; no se reintentaron los fallidos) | Listados anuales completos del Gestor Normativo; decisión del equipo |
| Composición de la muestra | 175 normativa, 125 revistas, 150 CISA, 150 arXiv | 175 normativa, 125 revistas, 125 CISA, 100 arXiv, 75 OpenAlex | Comentario del profesor sobre OpenAlex |
| Servidor del LLM | vLLM | llama.cpp | vLLM no cabe en 4 GB de VRAM |
| Plan B por GPU | Kaggle o Colab | Modelo de 3B local (no hizo falta) | Todo debe correr en el PC del equipo |
| Modelo del agente | Un LLM ≤8B (Qwen2.5-7B) | Qwen3-8B con el razonamiento apagado, comparado en dev con el mismo prompt | Mejora en dev; el razonamiento rompe el JSON y los logprobs |
| Razonamiento antes de la nota | — | `v3_qwen3_razona` preparada y descartada sin correr | ~4 veces más costosa (15–17 h solo dev180) |
| Prompt del agente | Una llamada | Dos pasos (ficha sin perfil + nota) | Sesgo del perfil observado en el piloto |
| Anotaciones | 600 humanas | 600 humanas + 108 sensibles (una persona) + 662 de LLM aparte | Pedido del profesor (800) y meta de sensibles |
| Etiquetas de LLM en dev y test | Ninguna | 40 de dev solo en un oro provisional; 280 de test aprobadas por el docente, que al final solo quedaron como control | Una anotadora no podía terminar; luego entregó |
| Consenso | Igual en dev y test | Dev: notas fuera del rango ajustadas al rango; test: consenso tal cual (17 notas fuera del rango) | Decisión del equipo (21 nov) |
| Sensibles en test | ≥ 140 (≥ 200 en total) | [PENDIENTE: conteo final] | — |
| Predicciones de test | Todas las ablaciones en test y en los sensibles | Recorte del 19 nov: ReAct sin ATT&CK solo en CISA y T4; en los 108 sensibles solo agente y sin perfil | Bajar de ~50 a ~38 h de PC |
| SetFit | Librería `setfit`, textos completos | Mismo método con sentence-transformers; embeddings congelados; 256 tokens | No alterar el entorno; 4 GB |
| Línea base ajustada | XLM-R o mDeBERTa | XLM-R | El tokenizador de mDeBERTa necesita `sentencepiece` |
| Paráfrasis | 5 | Original + 4 | Tiempo de cómputo |
| Costos de escalamiento | c_FN 10, c_FP 1, c_H 3 | c_FN 10, c_FP 3, c_H 1 (18 nov, antes de test) | Con los del PLAN nunca se escala |
| Normativa base | Base de conocimiento | Enlaces a normas citadas en la instantánea | Más simple y verificable |
| RAGAS | La librería | Su métrica de fidelidad con el LLM local; solo afirmaciones sobre el documento | La librería no está en el entorno |
| Revisión de fidelidad | 100 decisiones, dos personas | 100 decisiones fuera de los 600 y los 108; revisión con ayuda de IA (Claude), autorizada el 20 nov | No sugerir etiquetas; tiempo del equipo |
| Pool del nivel 2 | Anotado por personas | Calificado por Claude, con solape humano recomendado | Autorización del 20 nov |
| Consulta bajo demanda | "Recupera el contexto necesario" | Perfil, sin pasajes de ATT&CK | El agente elegido no usa herramientas |
| Fechas | Entrega el 10 nov | Entrega el 29 nov | Cambio del curso |

### 8.4 Respuesta a los comentarios del profesor

| Comentario | Respuesta |
| --- | --- |
| Acuerdo antes del consenso | Reportado en piloto, dev y test, por par, perfil, área, tipo y fuente (sección 3.3). [PENDIENTE: acuerdo después del consenso] |
| Tamaño de los sensibles | 250 candidatos sobremuestreados más el lote dirigido de 108. [PENDIENTE: conteo y semiancho del IC en test] |
| OpenAlex no estaba en la evaluación | Estrato propio de 75 documentos |
| Calibración del umbral | Isotónica y umbrales solo en dev; dos puntos de operación; test una sola vez |
| Ablaciones | Las cuatro, en dev (sección 6.1.3) y en test [PENDIENTE] |
| Línea base supervisada fuerte y reranker | SetFit, XLM-R y bge-reranker-v2-m3 |
| ECE y escalamiento por costo | ECE antes y después, política de dos umbrales con análisis de sensibilidad |
| ReAct (sugerencia del docente) | Se compara con la variante sin ReAct como ablación, en vez de quitarlo |

---

## 9. Conclusiones (provisionales)

**[PROVISIONAL: con cifras de dev. Se reescriben después de la evaluación única de test.]**

1. **PI1.** En dev, el agente local (Qwen3-8B, ficha + nota) es el mejor enfoque en A (AUC-PR 0,49 frente a 0,17–0,34 de las líneas base) y supera con significancia a E1, E2, E3 y el reranker. En B queda segundo, detrás de SetFit entrenado con etiquetas humanas y de LLM (0,73 frente a 0,82, sin diferencia significativa).
2. **PI2.** En dev, el agente cambia en la dirección correcta en el 69 % de los sensibles por decisión y en el 88 % por orden, más que cualquier línea base. Sin el perfil baja a 27 %.
3. **PI3.** [PENDIENTE: nivel 2.]
4. **El perfil es el componente que más aporta;** ReAct, ATT&CK, los ejemplos y las reglas adicionales no mejoraron al agente en nivel 1 con un modelo de 8B.
5. **Es viable en una GPU de 4 GB,** a ~1 minuto por documento y perfil, con salida estructurada y fragmentos verificables.

**Trabajo futuro:** mejorar la clasificación del tipo de equipo en CISA (por ejemplo, con un catálogo de productos o con ATT&CK solo en CISA y T4), el razonamiento de Qwen3 con más cómputo, perfiles nuevos sin reglas escritas a mano y vigilancia sobre sitios reales.

---

## 10. Trabajo de cada integrante

[PENDIENTE: lo escribe el equipo. Frentes del PLAN: A (datos y anotación), B (líneas base y evaluación) y C (agente y simulación). Los tres anotaron piloto, dev y test. Declarar también el uso de Claude: desarrollo de código, etiquetas aparte y revisión de nivel 2 autorizada.]

| Integrante | Aportes |
| --- | --- |
| Shaiel Mateo Jiménez Posada | [PENDIENTE] |
| Santiago Gomez Ordoñez | [PENDIENTE] |
| Wilson Andres Benavides Castro | [PENDIENTE] |

---

## Referencias

Las de la propuesta:

[1] Arikkat, D. R., Vinod, P., Rafidha Rehiman, K. A., Nicolazzo, S., Nocera, A., Timpau, G., & Conti, M. (2024). OSTIS: A novel Organization-Specific Threat Intelligence System. *Computers & Security, 145*, 103990. https://doi.org/10.1016/j.cose.2024.103990

[2] arXiv. (s. f.). *Terms of Use for arXiv APIs*. https://info.arxiv.org/help/api/tou.html

[3] Belkin, N. J., & Croft, W. B. (1992). Information filtering and information retrieval: Two sides of the same coin? *Communications of the ACM, 35*(12), 29–38. https://doi.org/10.1145/138859.138861

[4] Bornmann, L., Haunschild, R., & Mutz, R. (2021). Growth rates of modern science: A latent piecewise growth curve approach to model publication numbers from established and new literature databases. *Humanities and Social Sciences Communications, 8*, 224. https://doi.org/10.1057/s41599-021-00903-w

[5] Comisión de Regulación de Energía y Gas (CREG). (2026). *Gestor Normativo*. https://gestornormativo.creg.gov.co/gestor/

[6] Congreso de Colombia. (1982). *Ley 23 de 1982, sobre derechos de autor*, art. 41.

[7] Consejo Nacional de Operación (CNO). (2026). *Acuerdos*. https://www.cno.org.co

[8] Cybersecurity and Infrastructure Security Agency (CISA). (2026). *CISA CSAF Repository* [commit 1db4681, 1/10/2026]. https://github.com/cisagov/CSAF

[9] Dennstädt, F., Zink, J., Putora, P. M., Hastings, J., & Cihoric, N. (2024). Title and abstract screening for literature reviews using large language models. *Systematic Reviews, 13*, 158. https://doi.org/10.1186/s13643-024-02575-4

[10] Dionísio, N., Alves, F., Ferreira, P. M., & Bessani, A. (2019). Cyberthreat detection from Twitter using deep neural networks. En *IJCNN 2019* (pp. 1–8). IEEE. https://doi.org/10.1109/IJCNN.2019.8852475

[11] Es, S., James, J., Espinosa Anke, L., & Schockaert, S. (2024). RAGAs: Automated evaluation of retrieval augmented generation. En *Proc. EACL 2024: System Demonstrations* (pp. 150–158).

[12] Ministerio TIC. (2026, 2 de junio). *Ministerio TIC y ColCERT fortalecen la prevención digital del país con información en datos abiertos*. https://www.mintic.gov.co/portal/715/w3-article-438549.html

[13] MITRE. (2026). *ATT&CK for ICS, v19.2* [STIX] y *Terms of Use*. https://attack.mitre.org/resources/legal-and-branding/terms-of-use/

[14] OpenAlex. (2026). *OpenAlex: catálogo abierto de trabajos académicos* [API; datos CC0]. https://openalex.org

[15] Thomas, P., Spielman, S., Craswell, N., & Mitra, B. (2024). Large language models can accurately predict searcher preferences. En *Proc. SIGIR '24* (pp. 1930–1940). https://doi.org/10.1145/3626772.3657707

[16] Universidad Nacional de Colombia. (2026). *Portal de Revistas UN: DYNA, Ingeniería e Investigación y Energética* [OAI-PMH]. https://revistas.unal.edu.co

[17] Yan, S.-Q., Gu, J.-C., Zhu, Y., & Ling, Z.-H. (2024). *Corrective retrieval augmented generation*. arXiv:2401.15884.

[18] Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K., & Cao, Y. (2023). ReAct: Synergizing reasoning and acting in language models. En *ICLR 2023*. arXiv:2210.03629.

[PENDIENTE: agregar, con sus datos verificados, las referencias de lo que se usó y no estaba en la propuesta: Qwen3 y Qwen2.5 (modelos), llama.cpp, multilingual-E5, SetFit, XLM-RoBERTa, bge-reranker-v2-m3, regresión isotónica para calibración, κ de Cohen y α de Krippendorff, y la prueba de McNemar.]
