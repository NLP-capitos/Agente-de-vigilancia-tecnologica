# Bitácora para el informe final

Última actualización: **4 de noviembre de 2026**.

Este documento reúne todo lo hecho hasta ahora, con cifras y decisiones, para escribir el informe final. Empieza con
un **resumen en lenguaje simple**; las secciones 1 a 8 tienen el detalle técnico, ordenado como el informe.

Las cifras del piloto y de dev son **preliminares**. Los resultados que se reportan salen de test, que se corre una
sola vez, al final.

---

## Resumen para leer primero

### Qué estamos construyendo

Un **agente** (un modelo de lenguaje que corre en nuestro PC) que lee documentos del sector eléctrico (normativa de
la CREG y el CNO, artículos científicos y avisos de ciberseguridad de CISA) y decide si cada uno le importa a una
empresa según su perfil:
- **A** es la empresa de redes (transmisión y distribución).
- **B** es el generador (solar con baterías y eólico).

Lo comparamos con métodos más simples, las **líneas base**, sobre 600 documentos que ustedes anotan a mano.

### Dónde vamos (22 oct, inicio de la semana 2 del plan)

| Parte | Estado |
| --- | --- |
| Datos: corpus de 17.509 documentos, perfiles A y B, muestra de 600 | ✅ Listo |
| Guía de anotación v2 (confirmada por los tres el 20 oct) | ✅ Lista |
| Piloto de 60 documentos anotado por los tres y su acuerdo medido | ✅ Listo |
| 200 documentos extra etiquetados por Claude (pedido del profesor para llegar a 800) | ✅ Listo; falta validarlos con 40 de Santiago |
| **Anotación de dev** (180 documentos) | ⏳ En curso: Santiago lleva 41 de 80 de su parte |
| Anotación de test (420 documentos) | ❌ Después de dev |
| Las 6 líneas base: E1, E2, E3, SetFit (128 y 256 tokens) y reranker | ✅ Todas funcionan |
| Agente: modelo local, prompt v3, herramientas, ReAct | ✅ Funciona |
| Calibración, umbrales y política de escalamiento por costo | ✅ Código listo; falta correrlo con dev |
| Simulador de vigilancia semanal (nivel 2) con notificaciones | ✅ Probado en 1 semana |
| Ablaciones, robustez, corrida en test, simulación de 12 semanas | ❌ Necesitan dev y test |

### Resultados preliminares (60 documentos del piloto)

**AUC-PR** mide qué tan bien pone cada método los documentos relevantes arriba de la lista: 1 es perfecto, y cerca
de la proporción de relevantes (~0,15) es azar.

| Método | Qué hace | AUC-PR A | AUC-PR B |
| --- | --- | --- | --- |
| E1 | Palabras clave por área | 0,30 | 0,60 |
| E2 | TF-IDF + regresión logística con etiquetas automáticas | 0,15 | 0,40 |
| E3 | Similitud semántica (multilingual-e5) | 0,12 | 0,66 |
| SetFit 128 | e5 ajustado con etiquetas automáticas, textos de 128 tokens | 0,22 | 0,47 |
| SetFit 256 | Igual, con textos de 256 tokens | 0,34 | 0,42 |
| Reranker | Cross-encoder bge-reranker-v2-m3, sin entrenar | 0,26 | 0,50 |
| **Agente (v3)** | **Qwen2.5-7B local: ficha del documento + nota por perfil** | **0,63** | **0,70** |

Cómo leerlo:
- **El agente es el que mejor ordena.** Pero el piloto solo tiene 6 relevantes para A y 8 para B, así que los intervalos son enormes (por ejemplo, 0,17–0,97). Es una señal, no un resultado.
- **Las líneas base entrenables (E2, SetFit) todavía no vieron etiquetas humanas.** Mejoran cuando se les sumen las de dev.
- **La nota cruda del agente es muy estricta:** marca 3 relevantes donde ustedes marcaron 14. Se corrige calibrando el umbral en dev.

### Qué sigue y quién lo hace

| # | Qué | Quién | Necesita |
| --- | --- | --- | --- |
| 1 | **Terminar dev y pasarme los CSV** | Los tres | — |
| 2 | Calibrar el agente y fijar umbrales; SetFit con las etiquetas de dev; elegir el prompt (v3, v4 y paráfrasis) y SetFit 128 o 256 | Claude | Dev anotado + ~1 noche de PC |
| 3 | **Anotar test** (280 por persona), consenso y contar sensibles (meta: ≥ 140 en test) | Los tres | Meta del plan: 27 oct |
| 4 | Los 40 de validación de las etiquetas del LLM | Santiago | Hecho (23 oct) |
| 5 | Ablaciones en dev (sin perfil, sin ATT&CK, solo título y resumen, sin ReAct) | Claude | Hecho (24 oct): resultados en la sección 4 |
| 6 | Corrida única en test, robustez y simulación de 12 semanas | Claude | Varias noches de PC |
| 7 | Informe | Todos | 4–10 nov |

**Riesgo principal: el tiempo de cómputo.** El agente tarda unos 25–45 s por documento y perfil, así que una corrida
sobre dev es de ~3 h y sobre test de ~7 h. Con ablaciones y simulación suman **más de 30 horas de PC**, que se
corren de noche.

---

## 1. Datos

### Corpus (`data/corpus.parquet`, esquema en `docs/esquema_corpus.md`)

| Fuente | Documentos | Notas |
| --- | --- | --- |
| CREG | 3.074 | Resoluciones y circulares 2015–2026, re-descargadas el 14 oct desde los listados anuales del Gestor Normativo |
| CNO | 281 | Solo acuerdos (se descartaron 162 cartas, actas y presentaciones) |
| Revistas colombianas | 3.312 | DYNA, Ingeniería e Investigación, Energética; para el muestreo solo desde 2019 y en español |
| arXiv | 4.769 | Resúmenes 2023–2026 con etiqueta débil por categoría |
| OpenAlex | 2.123 | De 2.400 trabajos: los que tienen resumen en español o inglés |
| CISA | 3.950 | Avisos ICS en CSAF (980 con sector Energy), fijados en el commit `1db4681` |
| **Total** | **17.509** | 7.046 en español. ATT&CK for ICS (149 pasajes) es base de conocimiento y no se clasifica |

Decisiones que van al informe:

- **CREG: 3.074 actos frente a 1.120 en la propuesta.** El crawler original solo veía 2025–2026 porque el Gestor carga por JavaScript el listado de cada año; ahora se piden esos listados directamente. La descarga se cortó en unos 3.150 de 3.306 actos y, por decisión del equipo, no se reintentaron los fallidos.
- **La normativa de gas se conserva**: no se descarta de forma automática y sirve de negativo difícil, porque usa el mismo vocabulario regulatorio.
- **Detección de idioma**: en revistas, el campo de OAI no sirve y el idioma se toma del resumen que se guarda; en OpenAlex se completó el idioma faltante (unos 440) contando palabras vacías.
- **Limpieza**: reparación de mojibake (ftfy), título real de cada acto de la CREG (el original decía "Gestor Normativo Alejandría 2.0") y deduplicación por URL y SHA-256.

### Perfiles (`perfiles/A.yaml`, `B.yaml`)

- Descripción de las empresas y prioridad de cada área tomadas **sin cambios** de la Tabla 3 de la propuesta.
- **Agregado por el equipo:** la descripción de cada área desde el punto de vista del perfil, el segundo proyecto de A (A2: medición inteligente y reducción de pérdidas) y los responsables y correos de prueba.
- Peso de la prioridad al combinar áreas: P = 1, S = 0,5, – = 0.

## 2. Conjunto anotado

### Muestreo (`vigilancia/sampling.py`, `config/muestreo.yaml`, semilla 20261016)

- **600 documentos estratificados por fuente:** CREG 115, CNO 60, revistas 125, CISA 125, arXiv 100, OpenAlex 75.
  - El CNO está sobrerrepresentado (60) porque trae los acuerdos de ciberseguridad y de pruebas.
  - OpenAlex entra a la evaluación con su propio estrato. Esto responde al comentario del profesor.
- **Subestratos dentro de cada fuente:**

  | Subestrato | Documentos | Cómo se eligen |
  | --- | --- | --- |
  | Sensible | 250 | Mayor diferencia entre A y B según E1 y E3 |
  | Alto | 175 | Relevancia combinada en el percentil 70 o más |
  | Bajo | 175 | El resto |

  Cada documento guarda su **peso de inclusión**, para ponderar las métricas que dependen de la prevalencia.
- **Partición:** dev 180 / test 420, estratificada por fuente y subestrato. El piloto son 60 documentos de dev. 311 de los 600 están en español.
- **Asignación:** el piloto lo anotan los tres; el resto, pares rotativos (cada documento lo anotan dos personas). Son 420 documentos por persona.
- **Reproducibilidad:** el md5 de `data/muestra.csv` es `53e2ea531e5b88cccd84a3e438c843a6`.

### Muestra extra de 200 anotada por un LLM (pedida por el profesor para llegar a 800)

- **Sorteo:** mismo diseño, otra semilla (20261020), sin repetir ninguno de los 600. Se cargó hacia sensibles (99) y altos (81) para tener más relevantes.
- **Etiquetas:** las puso Claude con la guía v2 (`anotaciones/claude.csv`).
  - Hay 18 relevantes para A, 16 para B y 24 sensibles al perfil.
  - Casi todos los relevantes vienen de CREG, CNO y CISA: con la guía v2, la investigación casi nunca llega a 4.
- **Uso:** es un conjunto aparte. No entra al acuerdo entre humanos ni a test. Se valida con 40 documentos que anota una persona sin ver las etiquetas del LLM (`python -m vigilancia.acuerdo --validacion-llm`).
- **Validación (23 oct, 40 docs, Santiago sin ver las del LLM):**
  - A: κ binario 0,84 (98 % de acuerdo).
  - B: κ binario 0,54 (92 %): solo 3 desacuerdos, pero con apenas 3–4 relevantes cada uno el κ cae mucho. Los desacuerdos de B están en CNO y CREG.
  - Notas 1–5: κ ponderado 0,85 en los dos perfiles; áreas con κ de 0,78 a 0,93 (T3 casi no aparece); tipo de hallazgo κ 0,75.
  - Lectura: las etiquetas del LLM sirven para entrenar líneas base, con más cautela en B. Se reportan como etiquetas de LLM, nunca como oro. Desacuerdos en `reportes/desacuerdos_validacion_llm.csv`.
- Va en limitaciones: son etiquetas de un LLM, y el agente evaluado también es un LLM.

### Lote nivelado de 154 etiquetado por un LLM (25 oct; solo entrenamiento)

- **Por qué:** en dev hay pocos relevantes (13 para A y 17 para B), y los 108 sensibles dirigidos (que son de test) salieron casi todos de CISA para A. Para entrenar SetFit y dar ejemplos al agente sin sesgarlo hacia las vulnerabilidades, se armó un lote parejo por tema.
- **Selección (`vigilancia/muestra_relevantes.py`, semilla 20261025):** 11 temas con 14 documentos cada uno, rotando las fuentes dentro de cada tema. Los temas son subestaciones, AMI y pérdidas, redes, operación, ciberseguridad y regulación de redes para A; solar, eólico, baterías, regulación de generación y operación de plantas para B. Se excluyen la muestra de 600, la extra de 200 y los 108 sensibles. CISA aporta 21 de los 154.
- **Etiquetas:** las puso Claude (Sonnet) con la guía v2, para los dos perfiles y sin ver el tema con el que se eligió cada documento. Están en `anotaciones/claude_relevantes.csv`, bloque `relevantes`.
  - Relevantes: 20 para A y 29 para B. Solo para A, 19; solo para B, 28; para ambos, 1.
  - Los relevantes de A se reparten entre AMI (7), subestaciones (5), redes (3), operación (2) y otros; solo 5 son de CISA.
  - Ningún artículo de arXiv salió relevante: la mayoría son métodos genéricos.
- **Uso:** solo para entrenar o como ejemplos. No entra al acuerdo entre humanos, a dev ni a test, y se reporta como etiqueta de LLM, igual que la muestra extra.
- **Lote 2 (25 oct, 308 documentos, `--lote 2 --por-cajon 28`):** excluye el lote 1 y, dentro de cada tema, prioriza por el puntaje del perfil (promedio de rangos de E1 y E3). Lo etiquetaron dos subagentes Sonnet, 154 documentos cada uno, con la misma consigna. Las etiquetas están en `anotaciones/claude_relevantes2.csv`, bloque `relevantes2`.
  - Salieron 70 relevantes para A y 68 para B (45 %, frente a 16 % en el lote 1).
  - En AMI y subestaciones el corpus casi se agota: quedaban 29 y 44 candidatos.
- **Total de los dos lotes (462 documentos):** 90 relevantes para A y 97 para B.
  - Por tema, A: subestaciones 25, regulación 18, AMI 16, redes 14, operación 3, ciberseguridad 2.
  - Por tema, B: regulación 22 + 22 (los dos temas de regulación), eólico 21, baterías 14, solar 13, operación 3.
  - **Debilidades:** hay pocos relevantes de operación (A y B) y de ciberseguridad de A. La ciberseguridad sí está en la muestra extra. Además, 82 de los 97 relevantes de B son normas CREG o CNO: hay riesgo de que un clasificador aprenda "norma = B", y conviene revisarlo en el análisis de errores.
- **Partición (`data/particion_relevantes.csv`, semilla 20261025):** un tercio, estratificado por tema y por relevancia, forma un **"dev auxiliar" (`dev_llm`)**: 155 documentos, 30 relevantes para A y 32 para B. Sirve para ajustar el agente (prompts, ejemplos, umbrales) con más relevantes que el dev humano. El resto (307 documentos: 60 relevantes para A y 65 para B) es para entrenar SetFit y para los ejemplos de v9.
  - Las etiquetas de `dev_llm` son de un LLM: toda elección que se haga con ellas se confirma en el dev humano antes de pasar a test.
- **Uso en el código (25 oct; comandos en CLAUDE.md, sección 4):**
  - **Oros de dev:** `predicciones/oro_dev180.csv` (140 humanos + 40 de dev sin etiqueta humana, que etiquetó Claude: `anotaciones/claude_dev.csv`) y `predicciones/oro_dev_llm.csv` (los 155 de `dev_llm`). `evaluate.py` acepta oros con documentos fuera de la muestra (pesan 1 al ponderar, con aviso) y áreas separadas por ";".
  - **Agente:** con `--ids`, lee de `data/corpus.parquet` los documentos que no están en la muestra (los de `dev_llm`). Los de la muestra se leen como antes: se comprobó que los 3.363 prompts de dev140 (8 versiones, ficha y nota) quedan idénticos y que `--reusar` copia lo mismo.
  - **SetFit `--claude`:** ahora suma la extra (200) y la partición `entrenamiento` de los lotes (307): 507 documentos, 78 relevantes para A y 81 para B. Nunca `dev_llm`, dev ni test. Los folds de dev no cambian. `--dev-llm` predice además los 155 de `dev_llm` con el promedio de los 5 modelos de la validación cruzada.
  - **Pool de etiquetas débiles de SetFit:** ya no incluye los 462 de los lotes ni los 108 sensibles dirigidos. Los sensibles son de test y antes podían salir como débiles; las corridas con débiles del 23 oct tenían ese pool.
  - **Ejemplos del agente:** `v9_qwen3` = v9 con Qwen3-8B y con el banco nuevo (la extra + `entrenamiento`: 507 ejemplos, frente a 200). Se compara con `v3_qwen3`, del que copia las fichas. v9 conserva su banco de 200, así que su resultado del 24 oct no se mezcla con el del banco nuevo.
  - **Líneas base en `dev_llm` (155 docs, 30 relevantes para A y 32 para B):** AUC-PR de E1 0,27 (A) y 0,36 (B); de E3 0,36 (A) y 0,61 (B).

### Guía de anotación y acuerdo del piloto (`docs/guia_anotacion.md`, `reportes/acuerdo_piloto.md`)

Piloto de 60 documentos, anotado por los tres con la guía v1, **antes de cualquier consenso**:

| Perfil | κ binario medio (relevante = 4–5) | % de acuerdo binario | κ ponderado 1–5 | α ordinal | % relevantes |
| --- | --- | --- | --- | --- | --- |
| A | 0,10 | 68–87 % | 0,36–0,53 | 0,55 | 16 % |
| B | 0,24 | 63–92 % | 0,51–0,70 | 0,60 | 19 % |

- **Áreas (κ medio):** T1 0,68 · T2 0,37 · T3 0,16 · T4 0,93 · T5 0,16 · T6 0,56. **Tipo de hallazgo:** κ 0,55–0,64, α 0,58.
- **Por qué el κ binario es bajo con un acuerdo bruto alto:** hay pocos positivos (paradoja del κ). La mayoría de los acuerdos están en "no relevante".
- **Causas encontradas:**
  1. Cada anotador calibra distinto el 4: uno marcó 19 documentos como relevantes para A y otro, 4.
  2. Los actos particulares de otra empresa no se reconocían.
  3. Hubo casos con A y B invertidos en pruebas de generadores.
  4. Avisos de CISA de equipos genéricos.
  5. Tecnologías que la empresa no tiene.
  6. Límites poco claros en T3 y T5.
  7. "ninguno" se aplicaba de forma desigual.
- **Guía v2 (sección 8 de la guía), confirmada por los tres anotadores el 20 oct:**
  - El 4 exige poder nombrar a quién de la empresa se le reenvía el documento.
  - Frases concretas para reconocer los actos particulares.
  - Tabla de tipo de equipo para CISA.
  - Reglas para tecnologías que la empresa no tiene y para pruebas de plantas.
  - La app recuerda "A = redes / B = plantas" y no deja guardar un tipo incoherente con las notas.
- **Sensibles al perfil en el piloto:** 14 de 60 (23 %), por mayoría. Proyectado a test serían unos 100; la meta es 140.
  - **Decisión:** si después de dev sigue baja la proporción, se agregan a test candidatos sensibles anotados por personas, con pesos recalculados, hasta llegar a 140.
  - **Con las etiquetas de Santiago (22 oct):** sensibles en 10 de 60 del piloto, 12 de 80 de dev y **42 de 280 de test (15 %)**. Proyectado: ~63 en test, lejos de 140.
  - **Lote dirigido** (`vigilancia/muestra_sensibles.py`, `config/sensibles_dirigidos.yaml`): Claude eligió 108 candidatos fuera de todas las muestras (45 CISA, 33 CREG, 28 CNO, 2 OpenAlex): equipos de subestación o de generación renovable, acuerdos del CNO de plantas eólicas y solares o de operadores de red, y resoluciones generales de la CREG. Santiago los anota sin ver qué perfil cree Claude que aplica. Solo cuentan los que él confirme. Es una selección no aleatoria (estrato `sensible_dirigido`, sin peso): PI2 se reporta con y sin este estrato. Se descartó usar etiquetas del LLM como verdad de test, porque el agente evaluado también es un LLM.
  - **Resultado (24 oct):** Santiago anotó los 108. 91 son sensibles (relevantes para un perfil y no para el otro), 5 son relevantes para los dos y 12 para ninguno; 57 son relevantes para A y 44 para B. Con los 42 sensibles que encontró en su parte de test, van **133 sensibles en test** contando solo sus anotaciones. Faltan los de la parte de test de Shaiel y Wilson para pasar de 140. Son documentos de test: no se usan para entrenar ni para ajustar nada.

## 3. Líneas base

| Método | Qué es | Archivo |
| --- | --- | --- |
| E1 | Léxico por área y por proyecto (ES/EN). Puntaje del área = log(1 + aciertos en título × 3 + aciertos por cada 1.000 palabras); del perfil = máximo del peso × el puntaje del área | `e1_lexico.py`, `perfiles/lexico.yaml` |
| E2 | TF-IDF (1–2 gramas) con regresión logística, un modelo por perfil, entrenado con etiquetas débiles de metadatos (abajo). Unos 14.650 documentos de entrenamiento: 3.975 positivos para A y 4.977 para B (versión del 20 oct; la del 4 nov, abajo) | `e2_tfidf.py` |
| E3 | multilingual-e5-base: similitud máxima entre pasajes del documento y la descripción de cada área; percentil en el corpus; máximo ponderado por prioridad | `e3_semantico.py` |
| SetFit | e5-base ajustado de forma contrastiva más una regresión logística, un modelo por perfil, con 2.000 etiquetas débiles balanceadas (más las humanas de dev cuando estén). Implementado sin la librería `setfit` para no cambiar el entorno. Dos variantes: **128 tokens** (16 pares por paso, ~14 min por perfil) y **256 tokens** (8 pares por paso, ~20 min por perfil) | `setfit_base.py` → `setfit_128.jsonl`, `setfit_256.jsonl` |
| Reranker | bge-reranker-v2-m3 (cross-encoder multilingüe, Apache 2.0): probabilidad de cada par (descripción del área, título + resumen); máximo sobre áreas ponderado por la prioridad. Sin entrenamiento; fp16 en la GPU, ~10 min para 600 documentos × 11 áreas | `reranker.py` → `reranker.jsonl` |
| XLM-R | XLM-Roberta ajustado de punta a punta para clasificar relevante o no, un modelo por perfil. Mismas particiones, exclusiones y folds que SetFit. **Código listo y probado solo en CPU, con un modelo diminuto; sin correr** (ver abajo) | `xlmr.py` → `xlmr.jsonl` |

**E2 sin los 108 sensibles (4 nov, `predicciones/e2_sin_sensibles.jsonl`; `predicciones/e2.jsonl` no se tocó).**
- **Qué cambió:** el entrenamiento ya no incluye los 108 sensibles dirigidos (son test) ni el dev auxiliar (dev_llm), y el código comprueba que no entre ningún documento de evaluación. Fuera quedan 1.063 documentos: dev 180, test 420, sensibles 108, dev_llm 155 y extra 200, sin solapes. Entrena con 14.393 documentos: 3.757 positivos débiles para A y 4.749 para B (antes 14.650, 3.975 y 4.977). El lote nivelado de `entrenamiento` (307) sigue, con su etiqueta débil, no con la de Claude.
- **Predicción:** por defecto solo dev (180) y dev_llm (155); test y los 108 solo con `--confirmo-test`.
- **Tiempo:** 1 min 16 s en CPU, con 2 hilos.
- **Las cifras de dev casi no cambian** (dev180, umbral de máximo F1 en los mismos datos):

  | Versión | AUC-PR A | AUC-PR B | F1 A | F1 B | κ A | κ B | PI2 por decisión | PI2 por orden |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | E2 del 20 oct | 0,17 | 0,35 | 0,34 | 0,52 | 0,23 | 0,43 | 19 % | 55 % |
  | E2 sin sensibles | 0,17 | 0,33 | 0,35 | 0,52 | 0,25 | 0,44 | 23 % | 55 % |

  McNemar frente a la anterior: A p = 0,25; B p = 1,0. Puntajes: diferencia media 0,006, máxima 0,061, en los 180 documentos × 2 perfiles.
- **En el dev auxiliar**, que la versión anterior no predecía: AUC-PR 0,32 (A) y 0,51 (B). Etiquetas de Claude.

**Etiquetas débiles de E2 y SetFit** (solo metadatos, como dice la propuesta):

| Fuente | Positivo | Negativo |
| --- | --- | --- |
| CISA | Sector Energy → T4 | Otros sectores |
| arXiv | cs.CR ICS → T4; eess.SY → T5; physics.app-ph → T1 y T3. Además se exige léxico eléctrico, el refinamiento que propone la propuesta | Las cuatro categorías lejanas |
| OpenAlex | Grupos de energía → T1; ingeniería eléctrica → T2 y T5 | Grupo negativo |
| Revistas | Palabras clave eléctricas → T2 y T5 | El resto |
| CREG | No gas → T6 | Solo gas |
| CNO | Acuerdos → T5 | — |

Para cada perfil, la etiqueta es positiva si alguna de esas áreas es P o S para él. El peso de la muestra es el de la prioridad.

**XLM-R (4 nov, `vigilancia/xlmr.py`).**
- **Por qué XLM-R y no mDeBERTa:** el tokenizador de mDeBERTa necesita `sentencepiece`, que no está en el entorno NLP.
- **Sin correr:** `FacebookAI/xlm-roberta-base` no está en el caché y no se descargó. El comando no descarga nada: se detiene y dice qué traer (~1,1 GB, medido en la copia local de la misma arquitectura). Sin descargar se puede usar `--modelo intfloat/multilingual-e5-base`, que es la misma arquitectura pero ya ajustada para recuperación: comprobado en CPU que sus pesos cargan de verdad en la clasificación.
- **4 GB de VRAM:** como en SetFit, embeddings de palabras congelados, gradient checkpointing, media precisión y lotes de 8 textos de 256 tokens. **Estimado, sin medir:** ~2,5 GB, lo medido en SetFit con la misma arquitectura y el doble de textos por paso. La GPU la está usando la cola.
- **Probado en CPU con un XLM-R diminuto de pesos al azar (solo lógica; no dice nada de calidad ni de memoria):**
  - Los documentos y los 5 folds son los de `setfit_humano_claude_lotes`: los 590 registros salen en el mismo orden, fold por fold.
  - Formato común de predicción. Sin `--folds` predice solo dev; test exige `--confirmo-test`.
  - El gradiente llega al codificador y los embeddings congelados no cambian, también con checkpointing.
  - Se detiene entre épocas con el archivo de parada (código 3). Una corrida terminada no se repite y `--pendientes` cuenta los folds que faltan.

**SetFit en test, con los 108 sensibles y en la cola (21 nov, `vigilancia/setfit_base.py`).**
- **Qué cambió:** sin `--folds`, SetFit ahora predice solo dev. Con `--confirmo-test` predice además test (420) y los 108 sensibles dirigidos, que antes no predecía y hacen falta para PI2. Antes predecía la muestra de 600 sin pedir confirmación. La validación cruzada no cambia.
- **Control nuevo:** antes de entrenar cada modelo, el código comprueba que no entren test, los 108 ni dev_llm, ni (con `--folds`) los documentos del fold que se predice. Antes solo miraba dev_llm.
- **Cola:** como XLM-R, tiene `--pendientes`, parada con `.parar` (cada 20 pasos del ajuste o entre folds; lo del fold a medias se repite) y reanudación por (perfil, fold). Una salida ya escrita no se rehace.
- **Probado en CPU, sin GPU**, con una configuración mínima (16 documentos de dev, 2 folds, 32 tokens, 1 iteración):
  - Con las mismas opciones, la validación cruzada da un archivo idéntico byte a byte al del código anterior.
  - Una corrida parada a mitad y reanudada da lo mismo, byte a byte, que una sin cortes.
  - Sin `--folds`, las probabilidades de los documentos que ya se predecían son iguales: diferencia máxima 0 en dev y 4,8e-8 con test, por los lotes de codificación.
  - Un oro con filas repetidas, que metería documentos del fold en su entrenamiento, se detiene antes de entrenar.

**Reranker con los 108 sensibles y en la cola (21 nov, `vigilancia/reranker.py`).**
- Por defecto predice la muestra de 600 y los 108 sensibles; antes solo los 600, así que a PI2 le faltaban los 108. Con `--ids`, otra lista.
- Lo que ya está en la salida se copia tal cual: los 600 del 22 oct no cambian y solo se calculan los 108. Las opciones van en `reranker.firma.json`, y no se mezclan salidas hechas con opciones distintas.
- La corrida del 22 oct fue con 512 tokens. Recalculado en CPU un documento de 302 tokens: con 512 la diferencia es ruido de fp16 (≤ 0,008 en logit); con 256 llega a 1,46.
- Tiene `--pendientes`, parada con `.parar` entre área y área y reanudación por trozos de documentos. Probado en CPU sobre una copia de la salida real: las 1.200 líneas del 22 oct quedan idénticas byte a byte, y una corrida parada y reanudada da lo mismo que una sin cortes.
- Cobertura de test (solo se contaron documentos): E1, E3 y `e2_sin_sensibles` ya tenían dev, test y los 108.

**SetFit en 4 GB de VRAM** (va en limitaciones):
- Con todo el modelo entrenable y textos de 256 tokens, no cabe: Windows pagina la memoria y el entrenamiento no pasa del paso 0.
- Solución: se congela la matriz de embeddings de palabras (250k × 768, ~70 % de los parámetros) y se usa gradient checkpointing. Queda en 2,5 GB y ~0,5 s por paso.
- Otras aplicaciones que usan la GPU (por ejemplo, Wallpaper Engine) le restan memoria al entrenamiento.

## 4. Agente (E4)

### Servidor del LLM: desviación del PLAN

- **El PLAN decía vLLM, que no cabe en la GPU de 4 GB** (RTX 3050 Ti Laptop, 16 GB de RAM, Ryzen 7 5800H). Se usa **llama.cpp** (`llama-server`, build b11476, CUDA 13.4, SHA-256 verificado) con **Qwen2.5-7B-Instruct Q4_K_M** (licencia Apache 2.0).
  - Carga 20 de 28 capas en la GPU, que usa 3,8 de los 4 GB; el resto va a la CPU.
  - El plan B del PLAN (Kaggle o Colab) se descartó por la restricción de que todo corra local; el respaldo es el modelo de 3B.
- **Velocidad:** 457 tokens/s al leer y 11 tokens/s al generar. Son unos 25–45 s por documento y perfil (más en normativa larga).
- **Salida:** JSON guiado por esquema, así que no hay salidas inválidas.
- **Puntaje:** viene de los logprobs del dígito 1–5. score = valor esperado; p_relevante = P(4) + P(5).
- **Normativa larga:** se lee el encabezado (300 palabras) y la parte resolutiva desde "RESUELVE" (1.200 palabras). Es el riesgo de contexto que preveía el PLAN.

### Segundo modelo: Qwen3-8B (24–25 oct)

- **Modelo:** Qwen3-8B Q4_K_M (`Qwen3-8B-Q4_K_M.gguf`, 5,03 GB), del repositorio oficial `Qwen/Qwen3-8B-GGUF` en Hugging Face. Licencia Apache 2.0. Cumple la restricción de ≤8B parámetros.
  - SHA-256 verificado contra el publicado: `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785`.
  - Mismo llama.cpp (b11476) y mismo contexto (8.192 tokens). Se elige con `python -m vigilancia.servidor_llm --modelo qwen3-8b`; sin `--modelo` sigue Qwen2.5-7B, así que todo lo anterior se reproduce igual.
- **Razonamiento apagado:** Qwen3 "piensa" (`<think>…</think>`) antes de responder. Eso rompería la salida JSON y los logprobs (el `"relevancia":` del razonamiento se tomaría por el de la respuesta). Se apaga de dos formas:
  - en el servidor, con `--reasoning off`;
  - en cada llamada, con `chat_template_kwargs: {enable_thinking: false}`.
  - Comprobado con `/apply-template`: con el razonamiento apagado, la plantilla cierra un bloque `<think>` vacío antes de la respuesta, y el modelo escribe directamente el JSON. El ajuste por llamada sí se aplica: con `enable_thinking: true` el bloque desaparece.
  - El agente rechaza toda respuesta que no sea solo el JSON (por ejemplo, con razonamiento).
- **GPU:** 20 de 36 capas en la GPU, como Qwen2.5 (20 de 28). Medido: 3,71 GB de 4 al cargar y 3,77 GB después de leer normativa larga (incluye ~0,3 GB de otras aplicaciones).
- **Prueba de humo (24 oct, 2 documentos de dev × 2 perfiles):** funciona de punta a punta.
  - Las 6 llamadas devolvieron solo el JSON, sin `<think>`.
  - p_relevante sale de los logprobs del dígito en las 4 notas, como con Qwen2.5: los dígitos son un token cada uno, con el mismo tokenizador.
  - Velocidad: lee a ~490 tokens/s (igual que Qwen2.5) y genera a 3,3–4,8 tokens/s con esquema y logprobs (Qwen2.5: ~4,5–5).
  - Escribe más que Qwen2.5 (190–325 tokens por nota frente a 100–150), así que cada nota tarda unas 2 veces más: 68 s en promedio (43–98 s), frente a 45 s de Qwen2.5 en los mismos documentos. Cada ficha tarda 10–19 s.
  - Estimado para los 140 de dev: unas 5 h (4,5–6 h).
  - Las 4 evaluaciones de la prueba quedaron en `e4_v3_qwen3.*` y cuentan como hechas.
- **Versión del agente `v3_qwen3`:** el mismo prompt, esquema, lectura, temperatura y umbrales de v3; solo cambia el modelo. Se comprobó que el prompt es idéntico al de v3 en los 140 documentos de dev.
  - Todo se recalcula, incluidas las fichas: el modelo es uno de los parámetros que impiden copiar (`--reusar`) de otra versión.
  - Antes de la primera llamada, el agente verifica que el servidor sirva el modelo de la versión (`modelo` en `config/agente.yaml`) y, si no, no corre. El modelo queda en cada línea del log.
  - Salidas: `predicciones/e4_v3_qwen3.*`. No se mezclan con las de Qwen2.5 (`e4_v3.*`).
- **Resultado en dev (25 oct, 140 documentos, oro de Santiago):** Qwen3 mejora a Qwen2.5 con el mismo prompt.

  | Modelo (v3) | AUC-PR A | AUC-PR B | F1 A | F1 B | ECE A / B | PI2 por decisión | PI2 por orden |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | Qwen2.5-7B | 0,37 | 0,65 | 0,46 | 0,67 | 0,09 / 0,11 | 54 % | 85 % |
  | Qwen3-8B | **0,45** | **0,81** | **0,50** | **0,74** | 0,09 / 0,07 | **58 %** | **88 %** |

  - McNemar no es significativo (A: p = 0,23; B: p = 1,0). Con 13 y 17 relevantes, los intervalos se traslapan; la mejora es consistente en todas las métricas, pero no concluyente.
  - Costo: 44 s por nota (frente a 28 s) y 9 s por ficha; 3,8 h para los 140 de dev (frente a 2,2 h).
  - **Decisión:** el agente pasa a Qwen3-8B (`v3_qwen3`). Qwen2.5 queda como resultado de dev y como respaldo.

### Resultados con dev ampliado (26 oct): dev180 y dev auxiliar

- **Conjuntos:**
  - **dev180:** los 140 de dev con etiqueta humana (Santiago) más los 40 que faltaban, etiquetados por Claude con autorización del usuario (`anotaciones/claude_dev.csv`). Tiene 18 relevantes para A y 21 para B.
  - **Dev auxiliar (`dev_llm`):** 155 documentos de los lotes nivelados, con 30 relevantes para A y 32 para B. Todas sus etiquetas son de Claude.
- **AUC-PR (A / B), con PI2 por decisión y por orden:**

  | Enfoque | dev180 | PI2 dev180 (31 sens.) | dev auxiliar | PI2 dev aux. (50 sens.) |
  | --- | --- | --- | --- | --- |
  | E1 | 0,31 / 0,50 | 61 % / 71 % | 0,27 / 0,36 | 74 % / 84 % |
  | E3 | 0,22 / 0,66 | 35 % / 84 % | 0,36 / 0,61 | 46 % / 80 % |
  | SetFit humano + Claude (extra + lotes) | 0,26 / 0,74 (solo 140, validación cruzada) | 46 % / 73 % | **0,70 / 0,96** | 78 % / 92 % |
  | **Agente v3 + Qwen3** | **0,46 / 0,81** | **61 % / 90 %** | 0,49 / 0,78 | **82 % / 96 %** |
  | Agente v9 + Qwen3 (ejemplos del banco nuevo de 507) | – | – | 0,51 / 0,78 | 68 % / 96 % |

- **Lectura:**
  - En dev180, el agente es el mejor en los dos perfiles.
  - En el dev auxiliar, SetFit sale mucho más alto. **Esa cifra está inflada:** SetFit se entrenó con etiquetas del mismo anotador (Claude), de los mismos lotes y con los mismos temas elegidos por palabras clave, así que el dev auxiliar es casi "su propia distribución". En las etiquetas humanas (validación cruzada en 140) SetFit queda por debajo del agente en A (0,26 frente a 0,46). El dev auxiliar sirve para comparar versiones del agente, no para comparar el agente con SetFit.
  - v9 empata con v3 en AUC-PR, pero baja en PI2 por decisión (68 % frente a 82 %) y es más lento (~58 s por nota frente a ~44 s). **Se mantiene v3 + Qwen3**; v9 queda como ablación ("ejemplos en el prompt no ayudan").
  - ECE del agente: 0,08 / 0,06 en dev180 y 0,24 / 0,12 en el dev auxiliar. Hay que recalibrar antes de test (isotónica en dev180).
- **Incidente:** al detener y relanzar la cadena corrieron dos a la vez (en Windows no se cerraron los procesos hijos). Hubo 25 evaluaciones y 12 fichas duplicadas en `e4_v3_qwen3`; se dejó la primera de cada una y no afecta los resultados.
- **Tiempos con Qwen3:** ~44 s por nota en v3 y ~58 s en v9. SetFit con validación cruzada tardó 5 h.

### v10_qwen3: resultado (4 nov)

No llega a la meta de AUC-PR ≥ 0,60 en A ni supera a v3_qwen3. Sigue elegido v3_qwen3, salvo que el equipo decida otra cosa. Corrió completo: 670 evaluaciones (310 de dev_llm y 360 de dev180), sin duplicados. Tablas en `reportes/evaluacion_dev180_v10.md` y `reportes/evaluacion_dev_llm_v10.md`.

| Conjunto | Métrica | v3_qwen3 | v10_qwen3 |
| --- | --- | --- | --- |
| dev180 (n = 180) | AUC-PR A [IC 95 %] | 0,46 [0,26; 0,68] | 0,39 [0,22; 0,63] |
| dev180 | F1 A | 0,56 | 0,49 |
| dev180 | AUC-PR B | 0,81 | 0,77 |
| dev180 | F1 B | 0,77 | 0,72 |
| dev180 | ECE A / B | 0,08 / 0,06 | 0,16 / 0,07 |
| dev180 | PI2 por decisión / por orden (31 sensibles) | 61 % / 90 % | 71 % / 97 % |
| dev180 | Acierto en tipo A / B | 61 % / 62 % | 75 % / 77 % |
| dev_llm (n = 155, etiquetas de Claude) | AUC-PR A | 0,49 | 0,50 |
| dev_llm | F1 A | 0,51 | 0,51 |
| dev_llm | AUC-PR B | 0,78 | 0,75 |
| dev_llm | PI2 por decisión / por orden (50 sensibles) | 82 % / 96 % | 78 % / 94 % |

- **McNemar en A:** en dev180, v3 acierta solo en 23 documentos y v10 solo en 6 (p = 0,002). En dev_llm, v10 19 y v3 11 (p = 0,20). En B no hay diferencia. Cada versión usa el umbral de máximo F1 en esos mismos datos, que es optimista.
- **Lectura:** v10 mejora el tipo de hallazgo y, en dev180, PI2, pero empeora el orden en A y la calibración. Los intervalos de AUC-PR se solapan mucho: con 18 relevantes de A en dev180 no se separan bien las versiones.
- **Incidente:** la corrida se detuvo el 3 nov a las 19:42, sin reinicio del PC y sin causa confirmada, y estuvo parada ~4,5 h. Se reanudó sin perder ni duplicar evaluaciones.

### v10_qwen3: diseño (3 nov)

- **Por qué** (errores de v3_qwen3 en dev180 y en el dev auxiliar, sobre todo en A):
  - avisos de CISA de equipos de redes (teleprotección, multiplexores, switches de subestación) tratados como "automatización genérica", con nota 2;
  - acuerdos del CNO de operación del SIN que obligan a la vez a plantas y a activos del STN/STR, subestimados (también en B);
  - métodos generales de investigación y actos administrativos o particulares de la CREG, sobrestimados;
  - empates: P(4) + P(5) < 0,01 en 254 de 335 documentos para A, así que en la zona media ordena el ruido.
- **Metadatos de CISA:** la columna `metadatos` del corpus trae vendors (3.948 de 3.950), sectors (3.218; sobre todo Critical Manufacturing, Energy y Multiple), countries, cvss_max, cwes y cves. No trae el tipo de producto, y la muestra no tiene esa columna: el agente la lee del corpus.
- **Qué cambia** (`config/agente.yaml`; reglas generales de la guía v2 y de los perfiles, sin documentos de dev):
  1. **Ficha**, todavía sin perfil: `ambito`, `caracter` (normativa), `aplicacion` (investigación) y `producto` (CISA, con el fabricante y los sectores como datos).
  2. **Nota:** una guía breve por perfil (`guia_ficha`), con la misma estructura para A y B. La regla de avisos va por ámbito de uso del equipo, no por fabricante.
  3. **Desempate:** `seguimiento` (true/false) en el mismo JSON, justo después de `relevancia`: ~6 tokens, sin otra llamada. Con p_sí = P(true) de sus logprobs:
     - score = nota esperada + 0,5 · (p_sí − 0,5), que se mueve a lo sumo ±0,25;
     - p_relevante = 0,875 · (P(4) + P(5)) + 0,125 · p_sí, que sigue en [0, 1] y es lo que ordenan `evaluate` y `calibracion`.

     Los pesos se fijaron a priori; con los dos en 0 se recupera v3.
- **Verificado sin el LLM:**
  - los prompts de las 12 versiones anteriores no cambian en los 335 documentos de dev;
  - el prompt más largo pasa de 5.246 a 5.927 tokens, y cabe en 8.192;
  - " true" y " false" son un token cada uno;
  - `--reusar v3_qwen3` no copia nada.
- **Cómo se corre** (~10 h: ~47 s por nota y ~14 s por ficha):

  ```
  python -m vigilancia.servidor_llm --modelo qwen3-8b
  python -m vigilancia.agente --ids predicciones/ids_dev_llm.txt --version v10_qwen3
  python -m vigilancia.agente --ids predicciones/ids_dev180.txt --version v10_qwen3
  python -m vigilancia.evaluate --pred predicciones/e4_v3_qwen3.jsonl predicciones/e4_v10_qwen3.jsonl --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/evaluacion_dev180_v10.md
  python -m vigilancia.evaluate --pred predicciones/e4_v3_qwen3.jsonl predicciones/e4_v10_qwen3.jsonl --oro predicciones/oro_dev_llm.csv --out reportes/evaluacion_dev_llm_v10.md
  ```

### Iteraciones del prompt, ajustadas solo en dev (`config/agente.yaml`)

| Versión | Qué cambia | 19 documentos del piloto (4 relevantes humanos) |
| --- | --- | --- |
| v1 | Una llamada con el perfil, la escala y las reglas | 16 predichos; acuerdo 63 %; κ 0,16 |
| v2 | Antes de la nota, el modelo clasifica alcance, equipo y destinatario | 18 predichos; κ 0,12. **El perfil sesga la clasificación:** todo aviso era "equipo de redes" para A y "de generación" para B |
| v3 | **Paso 1: ficha del documento sin perfil** (alcance, equipo, áreas, tipo). Paso 2: nota por perfil con la ficha como dato | 1 predicho; acuerdo 92 %; κ 0,37 |
| v4 | Alcance y equipo deducidos de la fuente; razón antes del destinatario | 14 predichos; κ 0,20 |

En los 60 del piloto: **v3** AUC-PR 0,63 (A) y 0,70 (B); **v4** 0,29 y 0,27. **Por ahora se deja v3.** La elección definitiva, entre v3, v4 y paráfrasis, se hace en dev.

**Dev con las etiquetas de Santiago (23 oct; 140 documentos = piloto por mediana de los tres + 80 de dev de Santiago; 13 relevantes para A y 17 para B):**

| Método | AUC-PR A | AUC-PR B | F1 A | F1 B |
| --- | --- | --- | --- | --- |
| E1 | 0,35 | 0,57 | 0,42 | 0,57 |
| E2 | 0,14 | 0,44 | 0,26 | 0,60 |
| E3 | 0,20 | **0,72** | 0,30 | **0,71** |
| SetFit 128 | 0,20 | 0,27 | 0,30 | 0,40 |
| SetFit 256 | 0,32 | 0,31 | 0,33 | 0,42 |
| Reranker | 0,24 | 0,40 | 0,34 | 0,47 |
| Agente v3 | **0,37** | 0,65 | **0,46** | 0,67 |

Con más documentos la ventaja del agente se reduce: en A queda apenas por encima de E1 y en B por debajo de E3. Los intervalos siguen siendo amplios (p. ej., agente A 0,18–0,67). Calibración provisional del agente en dev: ECE 0,09 (A) y 0,11 (B) antes de calibrar; umbral de F1 máximo 0,23 (A) y 0,60 (B). Es provisional: falta el consenso con Shaiel y Wilson.

**Análisis de errores del agente v3 en dev** (umbral de F1 de la calibración provisional):
- B: encontró 1 de 17 relevantes. Descartaba con "no afecta directamente a los proyectos" los acuerdos del CNO para plantas eólicas y solares (control de tensión, parámetros, protecciones, capacidad efectiva) y las resoluciones de subastas y cargo por confiabilidad: el modelo de 7B exige que el documento nombre su proyecto.
- A: 5 de 13 relevantes y 4 falsas alarmas, sobre todo avisos de equipos genéricos (Siemens LOGO!, Advantech, ABB Edgenius) clasificados como "equipo de redes eléctricas". Algunas razones son inventadas (p. ej., "la empresa no opera en el SIN").
- **v5** (`config/agente.yaml`): reglas de aplicabilidad general tomadas de la guía v2 ("basta con que la empresa esté entre los agentes a los que aplica"; CNO de plantas eólicas y solares, subastas y cargo por confiabilidad, normas de transmisión y distribución) y ejemplos de equipos genéricos en la ficha. Se corre sobre dev completo.
- **Diagnóstico para v6** (nota generada 4–5 = relevante; v3 perdió 9 de 13 relevantes de A y 16 de 17 de B, y dio 4 falsas alarmas en A). Las causas son generales, no de documentos sueltos:
  1. **Orden de los campos.** El destinatario se elegía antes de razonar y fue "ninguno" en 271 de 280 evaluaciones, incluidos 25 de los 30 relevantes; con "ninguno → máximo 3" la nota quedaba en 2. En 15 de los 25 perdidos la razón dice "no afecta directamente a los proyectos": el modelo usa el criterio del 5 para negar el 4. v5 no lo corrige (destinatario "ninguno" en sus primeras 38 evaluaciones). Con la razón primero (v4, piloto) pasa lo contrario: relaciona por códigos de área (T6 para B, T4 para cualquier aviso) y da 4 a pruebas de plantas para A.
  2. **La ficha elige la primera opción de cada lista:** "norma_general" en 72 de 101 avisos y artículos, "redes_electricas" en 19 de 30 avisos (hasta en un glucómetro). De ahí salen las 4 falsas alarmas de A, porque el paso 2 toma la ficha como cierta.
  3. **Lectura del CNO:** ningún acuerdo del corpus trae "ACUERDA", así que en 170 de 281 solo se leían considerandos; lo que aprueban y a quién aplica está al final.
  4. 6 de los 30 relevantes contradicen la guía v2 (circular de GLP, software de diseño, resultados de pruebas de una planta, hidrógeno, microrred de un edificio, sistema de menos de 200 kW). No se persiguen.
- **v6** (`--version v6`; detalle en los comentarios de `config/agente.yaml`):
  - La ficha escribe primero qué es el documento y solo después clasifica: alcance en normativa, con pistas tomadas de las frases de la regla 4; equipo en avisos; y un campo nuevo, "negocio".
  - El código traduce la ficha a lo que significa para cada perfil ("aplicabilidad": A = redes sin plantas, B = plantas solares y eólicas con baterías sin redes, tabla de avisos de la regla 6, actos particulares, investigación) y se lo da al paso 2 justo antes de la respuesta.
  - El paso 2 razona primero y después elige destinatario y nota. La escala define el 4 en positivo ("aplica a empresas como esta") y ya no dice "directamente".
  - Los acuerdos del CNO se leen por el encabezado y el final.
  - Se quitaron los productos de dev que v5 ponía como ejemplos de equipos genéricos.
  - Limitación para el informe: la tabla de aplicabilidad está escrita a mano para A y B.
  - **Resultado en dev (140 docs, 23 oct): v6 no supera a v3.**

    | Perfil | Métrica | v3 | v6 |
    | --- | --- | --- | --- |
    | A | F1 | 0,46 | 0,44 |
    | A | AUC-PR | 0,37 | 0,25 |
    | A | ECE | 0,09 | 0,22 |
    | B | F1 | 0,67 | 0,65 |
    | B | AUC-PR | 0,65 | 0,49 |
    | B | ECE | 0,11 | 0,15 |

    - McNemar: p = 1,0 en A y p = 0,48 en B.
    - En B, v6 encuentra más relevantes (recall 0,76 frente a 0,59), pero con más falsas alarmas.
    - En tipo de hallazgo, v6 acierta más: 62 % frente a 56 % en A, y 64 % frente a 52 % en B.
    - El problema de v6 es que sus probabilidades quedan casi todas en 0 o 1, así que ordena peor (baja el AUC-PR) y está peor calibrada.
    - Cada evaluación tarda 20–45 s.
    - **Se queda v3 como versión del agente.** v6 se reporta como intento.
- **SetFit con etiquetas humanas y combinación con E3 (dev, 23 oct).** SetFit se entrenó con validación cruzada de 5 folds: cada documento se predice con un modelo que no lo vio. La combinación es el promedio de los rangos de v3 y E3, sin pesos ajustados; la variante `_cv` elige el peso por validación cruzada.

  | Enfoque | AUC-PR A | AUC-PR B | F1 A | F1 B |
  | --- | --- | --- | --- | --- |
  | E3 | 0,20 | 0,72 | 0,30 | 0,71 |
  | Agente v3 | **0,37** | 0,65 | **0,46** | 0,67 |
  | SetFit débiles 256 | 0,32 | 0,31 | 0,33 | 0,42 |
  | SetFit humano (140 dev) | 0,12 | 0,72 | 0,20 | 0,67 |
  | SetFit humano + 200 Claude | 0,24 | 0,72 | 0,30 | 0,73 |
  | Combinación v3 + E3 | 0,34 | **0,80** | 0,32 | **0,76** |
  | Combinación v3 + E3 (peso por CV) | 0,30 | 0,79 | 0,36 | 0,73 |

  - En B, entrenar SetFit con etiquetas reales lo sube de 0,31 a 0,72 de AUC-PR, al nivel de E3. En A no aprende: con solo ~10 positivos por fold no alcanza. Las etiquetas de Claude ayudan algo en A.
  - La combinación v3 + E3 es lo mejor en B (0,80). En A no supera a v3 solo.
  - SetFit humano queda bien calibrado (ECE 0,03–0,08).
  - Los intervalos siguen siendo muy anchos: estas diferencias son indicios, no conclusiones.
- **v7 y v8: cambios de v6 de a uno sobre v3 (dev, 23 oct).**
  - **v7** = v3 + leer el final de los acuerdos del CNO. Solo se re-evaluaron los acuerdos del CNO; el resto se copió de v3. Resultado: casi igual a v3 (AUC-PR 0,37 / 0,62; solo 1–2 documentos cambian). Leer el final no recuperó los acuerdos de plantas que v3 perdía: el problema es de criterio del modelo, no de lectura.
  - **v8** = v7 + escala de v6 (el 4 definido en positivo: "aplica a empresas como esta").
    - B mejora un poco: AUC-PR 0,69, F1 0,71 y precisión 0,91.
    - A empeora: AUC-PR 0,29 y más falsas alarmas. McNemar frente a v3 en A: p = 0,02.
  - Conclusión: la escala positiva ayuda a B y daña a A; v6 sumaba ese efecto al de otros cambios. **Se mantiene v3.** Una alternativa para reportar es escala por perfil (v8 para B, v3 para A), aunque eso es ajustar en dev y se declara como tal.
- **v9 = v3 + ejemplos por perfil (few-shot; 24 oct).**
  - En el paso 2, antes de la ficha y del documento, el modelo ve 4 documentos parecidos con su nota para ese perfil: los 2 relevantes (4–5) y los 2 no relevantes más parecidos según multilingual-e5-base (el modelo de E3). Cada ejemplo trae fuente, título, un recorte de 100 palabras y la nota.
  - Van alternados y la clase que queda de última se sortea por documento con semilla fija. Ordenados solo por similitud, un no relevante quedaba de último en el 90 % de los casos, porque son 10 veces más, y eso empujaría la nota hacia abajo.
  - **Los ejemplos salen solo de la muestra extra de 200, con las etiquetas de Claude** (validadas contra Santiago en 40 documentos: κ binario 0,84 en A y 0,54 en B). Nunca son documentos de dev ni de test, y `vigilancia/fewshot.py` lo comprueba. Es decir, el agente usa etiquetas de otro LLM solo como ejemplos; se sigue evaluando contra etiquetas humanas. Va en limitaciones.
  - Hay pocos relevantes de dónde elegir: 18 para A y 16 para B, casi todos de CNO, CREG y CISA. Para un artículo, los ejemplos relevantes suelen ser de otra fuente.
  - La ficha, la lectura del documento, la escala, las reglas y el formato de salida son los de v3, y las fichas se copian de v3. El prompt más largo de dev pasa de unos 4.600 a 5.850 tokens: cabe en el contexto de 8.192 sin recortar nada.
  - Cómo se corre: `python -m vigilancia.fewshot --banco extra` (desde el 25 oct el banco por defecto es otro) calcula los vecinos en la GPU con el LLM apagado (~1 min); después, `python -m vigilancia.agente --ids predicciones/ids_dev140.txt --version v9 --reusar v3`. El script `v9.sh`, en el scratchpad de la sesión de Claude del 24 oct, hace los dos pasos, apaga el LLM y evalúa v3 frente a v9.
  - Prueba de humo (24 oct, 1 documento, A y B): funciona. Sus 2 evaluaciones quedaron en `e4_v9.jsonl` y cuentan como hechas.
  - **Resultado en dev (24 oct): v9 empeora a v3.**

    | Perfil | Métrica | v3 | v9 |
    | --- | --- | --- | --- |
    | A | AUC-PR | 0,37 | 0,22 |
    | A | F1 | 0,46 | 0,32 |
    | B | AUC-PR | 0,65 | 0,55 |
    | B | F1 | 0,67 | 0,62 |
    | PI2 | por orden | 85 % | 77 % |

    - En A los ejemplos producen muchas más falsas alarmas: la precisión baja de 0,36 a 0,20 (McNemar p < 0,001). En B la diferencia no es significativa (p = 0,77).
    - Lectura: con un modelo de 7B, los ejemplos parecidos anclan la nota al ejemplo en vez de ayudar a aplicar el perfil. Las etiquetas de B de Claude son además las más débiles (κ 0,54).
    - **Se mantiene v3.** No se hace v10 con más ejemplos etiquetados por Claude: si 4 ejemplos ya dañan, más ejemplos no prometen.

**Vigilancia con líneas base:** cualquier línea base puede vigilar la lista blanca con un barrido semanal (calificar todo lo nuevo y avisar lo que pase el umbral). Es la referencia de costo para PI3: el agente lee solo lo que elige por título; el barrido lee todo. El PLAN ya usa el top-k semanal de cada línea base en el pool de referencia del nivel 2.

Lectura (piloto):
- El agente **ordena** mejor que las líneas base.
- Su nota cruda es muy estricta (3 relevantes frente a 14 humanos), así que el umbral sobre p_relevante tiene que **calibrarse en dev**.
- Del 87 al 91 % de los fragmentos citados aparecen literalmente en el documento; los demás se descartan.
- Con 6 y 8 positivos los intervalos son amplios: **no es un resultado reportable**.

Observaciones para la discusión:
- Un modelo de 7B no aplica de forma fiable listas largas de reglas, y el orden de los campos del JSON cambia la decisión: si elige el destinatario antes de razonar, responde "ninguno".
- Separar lo que no depende del perfil (la ficha) reduce el sesgo de confirmación del perfil. Esto conecta con PI2.

### Herramientas, ReAct e instantánea

- **Instantánea local** (`vigilancia/instantanea.py`, 139 MB): un sitio estático con una página índice por fuente y por semana ISO y una página por documento.
  - Las normas citadas ("Resolución CREG N de AAAA", "Acuerdo N") quedan enlazadas si están en el corpus.
  - Se sirve en 127.0.0.1:8090, que es el único dominio de la lista blanca.
- **Herramientas** (`vigilancia/herramientas.py`): listar_indice, buscar (TF-IDF sobre título y resumen), leer_documento (partes de 600 palabras), seguir_enlace, recuperar_contexto (149 pasajes de ATT&CK for ICS con e5) y registrar_hallazgo.
  - Aplican en el código, no en el prompt, la lista blanca, el presupuesto de páginas y la fecha de corte.
- **ReAct** (`vigilancia/react.py`): hasta 3 pasos {pensamiento, acción, argumento}, con las acciones leer_mas, seguir_enlace, consultar_attack y responder; después, la nota con lo reunido. La versión sin herramientas (`agente.py`) es la ablación "sin ReAct" que pidió el profesor.
  - **Probado en 3 documentos:** el ciclo funciona y respeta el presupuesto.
  - Casi siempre elige "leer más" o "responder"; no usó ATT&CK ni los enlaces.
  - Es lento: 1–5 min por evaluación en normativa, porque cada paso repite el documento en el prompt. Hay que acortar ese contexto antes de correrlo sobre 600. (4 nov: acortado desde el segundo paso; ver "Ablaciones y paráfrasis con Qwen3".)

### Ablaciones en dev (corridas el 24 oct)

Son las cuatro del PLAN, sobre el agente v3 y los 140 documentos de dev con etiqueta (`predicciones/ids_dev140.txt`).
Cada una cambia una sola cosa; las versiones están en `config/agente.yaml`.

| Ablación | Qué cambia | Salida en `predicciones/` |
| --- | --- | --- |
| Sin perfil | El paso 2 ve "empresa del sector eléctrico colombiano", sin negocio, prioridades ni proyectos. Como el prompt es igual para A y B, se evalúa una vez por documento y se copia: es el control de PI2 | `e4_v3_sin_perfil.jsonl` |
| Solo título y resumen | Los dos pasos leen el título y el resumen (sin resumen, las primeras 150 palabras). En investigación el texto del corpus ya es el resumen, así que solo cambian normativa y CISA | `e4_v3_titulo_resumen.jsonl` |
| Con ReAct frente a sin ReAct | v3 con herramientas (`react.py`) frente a v3 sin herramientas (`e4_v3.jsonl`, ya corrido) | `e4react_v3.jsonl` |
| Sin ATT&CK | ReAct sin la acción consultar_attack. El PLAN la mide en CISA y T4: se corre primero ese subconjunto | `e4react_v3_sin_attack.jsonl` |

- **Reutilización exacta (`--reusar v3`):** se copia de v3 lo que tendría el mismo prompt, que a temperatura 0 da la misma respuesta. Eso incluye:
  - las fichas;
  - las 76 evaluaciones de título y resumen cuyo texto no cambia;
  - en ReAct, la nota cuando el modelo responde sin usar herramientas.

  En el log queda `reusado_de`.
- **Cambios en ReAct antes de correrlo** (solo se había probado en 3 documentos):
  - `leer_mas` daba la parte siguiente de la página, que casi siempre ya estaba en el recorte, así que el modelo releía texto. Ahora da solo lo que el recorte no mostró. En dev, solo 25 de los 140 documentos tienen texto sin leer, todos de normativa larga.
  - Solo se ofrecen las acciones posibles. Si la única es responder, no se llama al modelo; pasa en investigación y CISA sin ATT&CK.
  - La ficha se guarda para reanudar, los archivos se abren con `errors="replace"` y la corrida se detiene tras 5 errores seguidos.
  - Las 6 filas de la prueba del 22 oct, hechas con el código anterior, se apartaron a `e4react_v3_prueba22oct.jsonl`.
- **`evaluate.py`:**
  - `--oro mayoria` solo lee a los anotadores humanos de `config/muestreo.yaml`. Antes se rompía con `claude_sensibles.csv` y `asignacion_*.csv`.
  - `--bloque` acepta varios bloques (p. ej. `test,test_sensibles`) y hay un filtro nuevo, `--ids`.
  - `--umbrales` acepta los JSON de `calibracion.py`. Antes los ignoraba sin avisar y usaba el máximo F1 de los mismos datos.
  - Tabla nueva de PI2 (cambio correcto entre A y B, por decisión y por orden) y páginas por documento.
- **Calibración en dev** de `combo_v3_e3` (sin `p_relevante`: se calibra el puntaje) y de `setfit_humano_claude`, con salidas en `umbrales/` y `reportes/calibracion_*.md`.
- **Cómo se corre:** con el script `ablaciones.sh`, que está fuera del repositorio, en el scratchpad de la sesión de Claude del 24 oct.
  - Se lanza desde Git Bash con `bash ablaciones.sh` y es reanudable.
  - Calibra, levanta el LLM y la instantánea, corre las cuatro ablaciones y apaga los servidores, también si algo falla.
  - Al final evalúa v3 y las ablaciones contra `predicciones/oro_dev_santiago.csv`.

**Resultados de las ablaciones en dev (24 oct, 140 docs, 13 relevantes A y 17 B):**

| Variante | AUC-PR A | AUC-PR B | F1 A | F1 B | PI2 por decisión (26 sensibles) | PI2 por orden | Pág./doc |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v3 (sin ReAct) | 0,37 | 0,65 | 0,46 | 0,67 | 54 % | 85 % | 1,00 |
| Sin perfil | 0,29 | 0,32 | 0,34 | 0,54 | 15 % | 0 % | 1,00 |
| Solo título y resumen | 0,34 | 0,51 | 0,42 | 0,62 | 54 % | 85 % | 1,00 |
| Con ReAct | 0,35 | 0,68 | 0,42 | 0,71 | 54 % | 85 % | 1,20 |
| Con ReAct, sin ATT&CK | 0,35 | 0,67 | 0,43 | 0,71 | 54 % | 88 % | 1,14 |

- **El perfil es lo que más aporta.** Sin él, B cae de 0,65 a 0,32 (McNemar p = 0,035) y PI2 baja de 54 % a 15 %. Es la evidencia de que el agente usa el perfil y no solo el tema.
- **Leer el documento completo ayuda en B** (0,65 frente a 0,51 con solo título y resumen); en A casi no cambia.
- **ReAct casi no aporta con un modelo de 7B.** El modelo respondió sin usar herramientas en la mayoría de las evaluaciones: leyó más en 26 de 280, consultó ATT&CK en 10 y siguió una norma citada en 7. Las métricas quedan dentro del ruido de v3 (McNemar p ≥ 0,08), y cuesta un 20 % más de páginas y más tiempo. Las evaluaciones donde ReAct respondía de inmediato se copiaron de v3, porque el prompt de calificación es idéntico.
- **ATT&CK no cambia nada medible** en dev (pocas consultas). Hay una tabla aparte solo con avisos CISA de T4 (`eval_attack_cisa_t4.md` en los logs de la sesión).
- PI2 en dev usa solo 26 sensibles: es indicativo. La medida real es en test (133+ sensibles).
  - Sin el script, los comandos de cada ablación están en los comentarios de `config/agente.yaml`.
  - Tiempo estimado: 4–6 h, una noche.
- **Prueba de humo (24 oct, 2 documentos, perfil A):** el ciclo completo funciona. Las 6 evaluaciones quedaron en los archivos de salida y cuentan como hechas.

### Ablaciones y paráfrasis con Qwen3: preparación y cola de corridas (4 nov)

Son los pasos 1 y 2 del plan vigente. **Todavía no se corren**: esto deja listo el código y la cola, probados sin el LLM. El PC se lo lleva Santiago, así que las corridas van por tardes y noches y se pueden parar y reanudar sin perder nada.

- **Versiones nuevas** (`config/agente.yaml`), con el modelo y el razonamiento apagado de `v3_qwen3`. Cada una cambia una sola cosa:
  - Ablaciones: `v3_qwen3_sin_perfil`, `v3_qwen3_titulo_resumen` y `v3_qwen3_sin_attack` (solo con `react.py`). "Con ReAct" es `react.py --version v3_qwen3` frente a `e4_v3_qwen3.jsonl`, ya corrido.
  - Paráfrasis: `v3_qwen3_p1` a `p4`. Cambian `sistema`, `escala`, `reglas` y el texto de la respuesta (`respuesta_nota`, clave nueva). Dicen lo mismo, con las mismas notas, topes, reglas y ejemplos; el estilo es formal, condicional, telegráfico y conversacional. No se toca `tipos`, que también lo usa la ficha, para poder copiar las fichas.
- **Con `--reusar v3_qwen3` se copia** lo que tendría el prompt idéntico. En dev180: las 180 fichas en sin perfil y en las paráfrasis, y ninguna nota; 97 fichas y 194 notas de 360 en título y resumen.
- **Subconjunto de sin ATT&CK:** `react.py --solo-cisa-t4` corre los avisos de CISA y los documentos con T4 en la ficha de `v3_qwen3`: 55 de dev180 (110 evaluaciones). Después se corre el resto.
- **Parada y reanudación** (`vigilancia/prediccion.py`; lo usan `agente`, `react` y `simulacion`):
  - Si existe `predicciones/.parar`, la corrida termina limpio entre evaluación y evaluación, con el código de salida 3.
  - Cada línea se baja a disco al escribirla (flush y fsync), primero el log y al final la predicción, que es la que marca la evaluación como hecha.
  - Al reanudar, una última línea cortada se quita con un aviso, también si un apagón dejó ceros, y esa evaluación se repite.
  - `--pendientes` solo cuenta lo que falta, sin escribir nada ni llamar al LLM.
  - `simulacion.py` antes reescribía la semana al volver a correr. Ahora salta las ejecuciones terminadas (`resumen.jsonl`) y, en la que iba a medias, repite el recorrido sin llamar al LLM (`<perfil>_<semana>.filtros.jsonl` y `<perfil>_<semana>.jsonl`), así que el presupuesto de páginas no cambia.
- **Contexto de ReAct:** cada paso repetía todo el recorte del documento. No lo hacía inviable: releerlo cuesta unos 6 s por paso (hasta ~3.000 tokens a ~490 tokens/s), y el tiempo se va sobre todo en generar (3–5 tokens/s). Aun así, acortarlo era simple. Desde el segundo paso solo van las primeras 150 palabras del recorte: el prompt más largo sin observaciones baja de 11.388 a 2.714 caracteres. No cambian el primer paso ni el prompt de la nota. Es un cambio frente a la corrida de v3 del 24 oct, que solo toca las evaluaciones que usan más de un paso (41 de 280 en esa corrida).
- **Cola** (`scripts/corrida/`; comandos en CLAUDE.md):
  - `cola.txt`: una línea por comando (`modelo | instantanea | comando`). Activas, en orden: sin perfil, título y resumen, ReAct, y ReAct sin ATT&CK (subconjunto y resto). Las paráfrasis están comentadas. Las de test también, con el aviso de que solo se activan con el visto bueno del usuario.
  - `lanzar.ps1`: si no hay otra cadena viva, arranca con `Win32_Process Create`, oculta y fuera del árbol de procesos de quien la lanza. Levanta el modelo y la instantánea que pida cada línea, salta lo terminado y reintenta hasta 3 veces lo pendiente. Un mutex impide dos cadenas a la vez. Logs en `predicciones/logs_corrida/`.
  - `parar.ps1`: crea el archivo de parada, espera la evaluación en curso (tope de 600 s, con `-Tope`), mata por CommandLine lo que quede, nunca `com.docker.llama-server.exe`, y confirma que no queda nada vivo.
  - `estado.ps1`: una línea por tarea (hecho o pendiente), procesos vivos y duplicados.
- **Tiempo estimado** con lo medido (~44 s por nota, ~9 s por ficha y los pasos de ReAct del 24 oct, multiplicados por 1,6 para Qwen3): unas 15 h el paso 1, dos noches. Sin perfil, ~2 h; título y resumen, ~2 h; ReAct, 6–8 h; sin ATT&CK, 3–4 h. Las 4 paráfrasis (paso 2): ~4,5 h cada una.
- **Comprobado, sin LLM ni GPU:**
  - Los prompts y esquemas de las 13 versiones anteriores y de la versión por defecto no cambian: huella SHA-256 idéntica antes y después en los 335 documentos de dev (dev180 + dev auxiliar), con la ficha, la nota, la nota con contexto de ReAct y el primer paso de ReAct.
  - La cola de verdad, de punta a punta, en una copia aislada del proyecto con un `llama-server.exe` falso (responde JSON determinista) y 15 documentos de dev: parar a mitad, dos lanzamientos a la vez, apagón con líneas cortadas y reanudar. El resultado es igual, línea por línea, al de una corrida sin interrupciones, sin duplicados.
  - Falla y reintento, LLM caído a mitad, línea imposible, modelo equivocado (el agente no corre ni escribe nada) y cambio de modelo.
- **Sin probar:** nada de esto ha corrido con Qwen3 de verdad: ni `react.py` con `v3_qwen3`, ni el tiempo real de carga del modelo por la cadena. La primera noche conviene mirar `estado.ps1` a los pocos minutos.

### Consulta bajo demanda (`vigilancia/consulta.py`, 4 nov)

El modo "Consultas bajo demanda" de la propuesta, con un archivo o un enlace de verdad. `vigilancia.agente` evalúa documentos que ya están en el corpus; aquí entra lo que entregue el usuario.

- **Qué hace:** lee un PDF (pypdf), un HTML (trafilatura y, si no saca nada, BeautifulSoup), un TXT o un enlace, y lo evalúa para los perfiles pedidos con las funciones de `agente.py`, sin cambiarlo: la misma lectura, la ficha sin perfil y la nota por perfil. Por defecto corre `v3_qwen3`, sin herramientas.
- **No explora:** abre solo lo que recibe, sin seguir enlaces, buscar ni visitar índices.
- **Las seis salidas:** relevancia, áreas, proyectos, tipo, justificación con fragmentos literales y decisión. La decisión usa `umbrales/e4_<versión>.json` o, si no existe, los provisionales. Queda registrado en `data/consultas/consultas.jsonl`.
- **Clase del documento:** define cómo se lee (normativa: encabezado y parte resolutiva). Con `--tipo auto` se deduce del dominio y del comienzo del texto; si no coincide con nada, es "externo" y se lee como investigación.
- **Sin ATT&CK:** el agente elegido no usa herramientas, así que tampoco esta consulta recupera pasajes de ATT&CK. Es una diferencia con el texto de la propuesta ("recupera el contexto necesario"), y se decide con el resultado de la ablación.
- **Probado con un servidor falso del LLM, en otro puerto, y un servidor local de archivos:**
  - `--solo-prompt` arma la ficha y las notas, incluida la parte resolutiva de una norma, sin llamar al LLM ni escribir nada.
  - PDF, HTML, TXT y enlace: 8 salidas y 12 llamadas (una ficha y dos notas por documento). El fragmento inventado por el servidor falso se quita y el literal queda.
  - El servidor de archivos solo recibió el pedido de la página entregada, aunque esta tenía un enlace.
  - Formato no admitido, archivo inexistente, archivo vacío y enlace roto: avisa y sigue con los demás. Si fallan todas, código 1.
  - Sin servidor del LLM o con otro modelo, se detiene sin escribir nada.
- **Sin probar:** con el LLM real, con un PDF real o escaneado y con un enlace externo.

### Ablaciones con Qwen3: resultados en dev180 (5 nov)

Paso 1 del plan vigente, sobre `v3_qwen3`. Son 180 documentos, con 18 relevantes para A y 21 para B, y 40 etiquetas de Claude. Tabla completa en `reportes/evaluacion_dev180_ablaciones.md`.

| Variante | AUC-PR A | AUC-PR B | F1 A | F1 B | PI2 por decisión (31 sensibles) | PI2 por orden | Pág./doc (A / B) | Horas de PC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **v3_qwen3 (sin ReAct)** | **0,46** | **0,81** | **0,56** | **0,77** | 61 % | 90 % | 1,00 | Ya corrida |
| Sin perfil | 0,25 | 0,48 | 0,38 | 0,59 | 13 % | 0 % | 1,00 | 2,1 |
| Solo título y resumen | 0,44 | 0,71 | 0,47 | 0,67 | 55 % | 84 % | 1,00 | 1,5 |
| Con ReAct | 0,45 | 0,78 | 0,52 | 0,71 | 58 % | 84 % | 1,49 / 1,46 | 5,5 |
| Con ReAct, sin ATT&CK | 0,41 | 0,79 | 0,48 | 0,74 | 58 % | 90 % | 1,52 / 1,41 | 3,2 |

- **El perfil es lo que más aporta.** Sin él, el AUC-PR casi se reduce a la mitad en los dos perfiles (McNemar frente a v3: p < 0,001 en A y p = 0,021 en B). El PI2 por orden da 0 % por construcción: el prompt es igual para A y B, así que los dos puntajes coinciden.
- **Leer el documento completo ayuda sobre todo en B** (0,81 frente a 0,71); en A casi no cambia. McNemar no es significativo (p = 0,15 en A y p = 0,09 en B).
- **ReAct no mejora al agente en dev180.** Empata en AUC-PR, cuesta cerca de 1,5 páginas por documento y en A acierta menos que v3 con el umbral de F1 máximo (v3 acierta solo en 14 documentos y ReAct solo en 4; p = 0,031). En B no hay diferencia significativa (p = 0,125). En 199 de 360 evaluaciones no se usó ninguna herramienta o la nota se copió de v3. Acciones: 125 leer más, 96 ATT&CK y 49 seguir enlace.
- **ATT&CK sí aporta en su terreno, con pocos datos.** En los 55 documentos de CISA o T4 (7 relevantes para A y 3 para B):
  - A: AUC-PR 0,51 con ReAct, frente a 0,41 sin ATT&CK y 0,41 en v3 (McNemar frente a sin ATT&CK: p = 0,007; frente a v3: p = 0,004).
  - B: 0,49 con ReAct, frente a 0,58 en las otras dos; solo cambian 2 documentos (p = 0,50).
  - Los umbrales de F1 salen muy distintos (1,00 frente a 0,00) y se fijan en los mismos datos, así que es un indicio, no una conclusión.
- **Coincide con lo medido con Qwen2.5 (24 oct):** el perfil es lo más importante, leer completo ayuda en B y ReAct no cambia el resultado general. Lo nuevo es la señal de ATT&CK en CISA y T4 para A.
- **Cautelas:** son cifras de dev, con el umbral de F1 máximo en los mismos datos, intervalos anchos y solo 31 sensibles.
- **Tiempo:** el paso 1 tomó 12,3 h de PC (el peor caso estimado era 22 h). En cambio, la primera paráfrasis tomó 6,5 h, frente a las 4,5 h estimadas.

### Paráfrasis del prompt con Qwen3: resultados en dev180 (7 nov)

Paso 2 del plan vigente, con el mismo oro que las ablaciones: `oro_dev180`, todavía sin las nuevas anotaciones de Shaiel y Wilson. Cada paráfrasis tomó unas 6 h de PC. Tablas en `reportes/evaluacion_dev180_parafrasis.md` y `reportes/robustez_parafrasis.md`.

| Versión | AUC-PR A | AUC-PR B | F1 A | F1 B | PI2 por decisión | PI2 por orden |
| --- | --- | --- | --- | --- | --- | --- |
| v3_qwen3 (original) | 0,46 | 0,81 | 0,56 | 0,77 | 61 % | 90 % |
| p1 | 0,52 | 0,80 | 0,62 | 0,72 | 71 % | 90 % |
| p2 | 0,51 | 0,84 | 0,59 | 0,80 | 61 % | 84 % |
| p3 | 0,41 | 0,83 | 0,49 | 0,75 | 55 % | 77 % |
| p4 | 0,41 | 0,80 | 0,49 | 0,76 | 61 % | 90 % |

- **Robustez de formulación (las 5 versiones):** AUC-PR de 0,46 ± 0,05 en A y 0,82 ± 0,02 en B. B es estable; A varía más, como se esperaba con 18 relevantes.
- **Ninguna paráfrasis es significativamente distinta de la original** (McNemar: p ≥ 0,45 en B y p ≥ 0,065 en A; las dos más cercanas a 0,05 son p3 y p4, que son peores en A). No hay una que gane en todo: p1 es la mejor en A y en PI2, y p2 en B.
- **Se mantiene `v3_qwen3`.** Elegir la mejor de 5 por diferencias dentro del ruido sobrestimaría su resultado en test. La regla, fijada antes de ver el nuevo oro de dev, es que se cambia de versión solo si una paráfrasis supera a la original con McNemar p < 0,05 en algún perfil sin empeorar el otro.

### Acuerdo en dev antes del consenso (18 nov)

Ya están las anotaciones de dev de los tres (80 cada uno, en pares rotativos; 120 documentos). Reporte en `reportes/acuerdo_dev.md` y desacuerdos en `reportes/desacuerdos_dev.csv`. `vigilancia/acuerdo.py` exigía que cada anotador tuviera todos los documentos del bloque, lo que solo se cumple en el piloto; ahora exige los que tiene asignados.

| Perfil | κ binario medio | α ordinal (1–5) | Par más alto | Par más bajo |
| --- | --- | --- | --- | --- |
| A | 0,48 | 0,77 | santiago–wilson 0,72 | santiago–shaiel 0,32 |
| B | 0,43 | 0,73 | santiago–wilson 0,72 | shaiel–wilson 0,16 |

- Mejora frente al piloto con la guía v1 (κ binario de 0,10 en A y 0,24 en B), pero sigue bajo 0,6.
- El acuerdo en la escala 1–5 es bueno (α ordinal de 0,73 a 0,77): el desacuerdo está sobre todo en el corte entre 3 y 4. Shaiel marca muchos más relevantes (23 en A y 21 en B, de 80) que Santiago (7 y 9) y Wilson (9 y 4).
- 33 documentos tienen desacuerdo binario (15 en A, 14 en B y 4 en los dos), y otros 21 tienen solo una duda marcada.
- **Piloto:** Wilson lo reanotó con la guía v2 (29 de 60 notas cambiaron). Las notas originales (v1) quedan en `anotaciones/respaldo_2026-11-07/` y son las del reporte del piloto antes del consenso. Con la reanotación hay 38 documentos con desacuerdo o duda.
- **Siguiente paso:** el consenso de los tres sobre esos 54 + 38 documentos (`anotaciones/consenso_plantilla.csv`, que no se versiona). Después se arma el oro de dev y se cierra el paso 3.
- Wilson ya empezó test (3 documentos). Shaiel no.

### Decisiones del nivel 2 y de la consulta bajo demanda (18 nov, aprobadas por Santiago)

- **Revisión de fidelidad (100 decisiones):** no incluye documentos de los 600 ni de los 108 sensibles, porque mostrar lo que dijo el agente sugeriría la etiqueta. Va en limitaciones.
- **Pool del nivel 2:** puede incluir documentos de los 600; se anotan aparte, sin ver al agente, y no reemplazan sus etiquetas.
- **Consulta bajo demanda sin ATT&CK:** la versión elegida (`v3_qwen3`) no usa herramientas. Se menciona como mejora posible por la señal en CISA y T4 para A de la ablación del 5 nov.
- **XLM-R:** se descarga `FacebookAI/xlm-roberta-base` (~1,1 GB, repositorio oficial de Hugging Face) para entrenarlo con el oro de dev cuando esté el consenso.

### Pruebas de humo con Qwen3 real (18 nov)

Primer uso con el LLM real de lo que el 4 nov se probó con un LLM falso. Documentos fuera de los 600 y de los 108 sensibles; las salidas quedan en el scratchpad, no en `data/`. Corrección: el aviso `cisa:icsa-26-197-05` (Siemens SICAM 8) está en la muestra extra etiquetada por Claude, que no es de test. Todo funciona de punta a punta.

| Prueba | Qué se hizo | Tiempo | Resultado |
| --- | --- | --- | --- |
| Consulta bajo demanda | La propuesta en PDF y un aviso de CISA por enlace a la instantánea, para A y B | 3,5 min | Las seis salidas para cada perfil. El aviso de un PLC genérico quedó en 2 para los dos perfiles |
| Simulación, recorrido del agente | 1 semana (2026-S28), A y B, 10 páginas por perfil | 7,4 min | El plan cambia con el perfil (A empieza por CNO y CISA; B por CREG). 5 documentos leídos, 4 alertas y 4 correos .eml bien formados |
| RAGAS | Las 5 decisiones de esa semana | 6 min | 4 a 7 afirmaciones por justificación; fidelidad entre 0,29 y 0,75 |
| Vigilancia en vivo | Subir por el formulario, un ciclo de vigilancia y el correo | < 1 min por ciclo | Una resolución de la CREG se descartó por título; un aviso de Siemens SICAM 8 dio nota 5 y aceptar para A, con su correo al responsable de A1 |

**Problemas encontrados:**
1. **Umbrales demasiado bajos:** con la calibración actual de dev180 (t_alto 0,11 en A y 0,25 en B, sin escalamiento), se aceptan documentos con nota 3. En la simulación, 4 de 5 leídos generaron alerta, y en la demo B aceptó el aviso de SICAM con nota 3. Se revisa en el paso 3, con el oro nuevo y la política de costo.
2. **RAGAS castiga el razonamiento sobre el perfil:** la justificación mezcla afirmaciones sobre el documento con afirmaciones sobre la empresa (por ejemplo, "es relevante para la empresa en T4"), que el documento no puede respaldar. Hay que verificar solo las afirmaciones sobre el contenido del documento. **Resuelto el 18 nov (abajo).**
3. **Menor:** en las páginas de la instantánea, la línea de encabezado ("Fuente: cisa · Fecha: …") cuenta como fragmento literal. **Resuelto el 18 nov (abajo).**
- **Estimado para la simulación completa:** 12 semanas con 40 páginas por perfil y los dos recorridos, del orden de 8–10 h.
- **XLM-R** descargado (1,1 GB, `FacebookAI/xlm-roberta-base`).

**Arreglo de los problemas 2 y 3 (18 nov).** Probado primero con un LLM falso y después con Qwen3. Las salidas de la prueba de humo se copiaron al scratchpad sin modificarlas, y todo se escribió ahí.

- **RAGAS (`vigilancia/ragas_fidelidad.py`):**
  - Al descomponer la justificación, cada afirmación se clasifica como "documento" (lo que el documento dice, trata o menciona) o "perfil" (lo que dice de la empresa: áreas T1–T6, proyectos, activos u operación, o si el documento le sirve). Una frase que mezcla las dos se parte en dos. El tope pasa de 8 a 10 afirmaciones.
  - Solo las del documento se verifican contra el texto: fidelidad = apoyadas / afirmaciones del documento. Las del perfil se guardan (`afirmaciones_perfil`) y se cuentan aparte, sin verificarlas. Si no hay ninguna del documento, la fidelidad queda vacía, con un aviso.
  - **Método 2** (campo `metodo` en cada línea). Las líneas sin ese campo son del método 1 y no se mezclan con las nuevas: al reanudar no cuentan como hechas y `nivel2 metricas` no las usa (dice cuántas ignoró). `nivel2 metricas` también reporta las afirmaciones del perfil.
  - **Con el LLM falso:**
    - Las fidelidades coinciden con las cuentas a mano (1, 2/3 y vacía); la vacía hace una sola llamada al LLM.
    - Se quitan las afirmaciones vacías y las repetidas, y al juez solo llegan las del documento.
    - Una falla con reanudación y una línea cortada dan lo mismo que una corrida de un tirón.
    - Las 5 líneas viejas se ignoran.
  - **Con Qwen3, las mismas 5 decisiones (5 min):**

| Decisión | Fidelidad antes | Fidelidad ahora | Afirmaciones del documento (apoyadas) | Del perfil |
| --- | --- | --- | --- | --- |
| arxiv:2607.05989, A | 0,67 | 0,50 | 2 (1) | 4 |
| arxiv:2607.05989, B | 0,75 | 1,00 | 1 (1) | 4 |
| cisa:icsa-26-197-05, A | 0,29 | 0,33 | 3 (1) | 3 |
| creg:circular-0312-2026, A | 0,33 | 1,00 | 2 (2) | 4 |
| creg:circular-0312-2026, B | 0,33 | 1,00 | 2 (2) | 5 |

  - La media sube de 0,47 a 0,77, y 3 de 5 decisiones quedan con todo apoyado.
  - Las 20 afirmaciones del perfil sí hablan de la empresa, las áreas o los proyectos. Las frases mixtas se partieron: "aborda ciberseguridad en ICS (T4)" dio una del documento y "El tema es del área T4".
  - Lo que sigue sin apoyo es sobre el documento:
    - En SICAM, "afecta sistemas de control de la red como SCADA, IED y relés" no está en el texto (186 palabras, ninguno de esos términos). El agente lo sacó de lo que sabe del producto, que es justo lo que la fidelidad debe detectar.
    - En el artículo de arXiv para A, "se enfoca en sistemas de control de procesos" salió apoyada antes y no apoyada ahora. El juez cambia de opinión en las afirmaciones al límite.
- **Encabezado de las páginas (`vigilancia/consulta.py` y `vigilancia/vivo.py`):**
  - Las páginas ya marcan esa línea con `<p class="meta">`, así que no hubo que regenerar la instantánea y las ya generadas funcionan igual.
  - `consulta.texto_html` saca la línea antes de extraer el texto y la devuelve aparte. Solo la usa `clase_documento`, porque en los avisos de CISA de la instantánea el id ("ICSA-…") casi nunca está en el título ni en el texto: falta en 3.839 de 3.950.
  - Por `texto_html` pasan la consulta, con enlace o con un HTML local, y la subida de un HTML en vivo. `vivo navegar` también deja la línea fuera del texto.
  - Otros caminos ya estaban bien:
    - `herramientas.leer_documento`, que usan ReAct, la simulación y `vivo vigilar`, omitía el primer `<p>`, que es esa línea.
    - La simulación toma el texto del corpus.
    - En las salidas de la prueba de humo, ningún fragmento de la simulación ni de vivo tenía la línea.
  - **Sin LLM, en 901 páginas ya generadas** (150 por fuente y el aviso de la prueba):
    - El texto nuevo es el anterior sin esa línea, y la línea ya no queda en el texto de la verificación literal.
    - Antes entraba al texto de la consulta en todas las páginas de investigación (450 de 450), pero solo en 14 de 150 avisos de CISA, 1 de 150 acuerdos del CNO y ninguna página de la CREG: dependía de si trafilatura la dejaba.
    - Por eso la clase cambia en 130 de 151 avisos de CISA, de externo a cisa: antes salía cisa solo cuando trafilatura dejaba la línea. En las demás fuentes y en `navegar`, la clase no cambia.
  - **Con el LLM falso, que cita a propósito la línea como fragmento:** la línea no llega al prompt y el fragmento no pasa la verificación. Se probó en la consulta, con enlace y con archivo local, y en vivo, con la subida por el formulario de una página de la instantánea, un ciclo de `vigilar` y `navegar`.
  - **Con Qwen3, la consulta del aviso de la prueba de humo (1,3 min):**
    - La clase sigue siendo cisa y la nota, 2 en A y en B, como antes.
    - Quedan 2 fragmentos de 2 generados, sin la línea. Antes eran 3 de 3, uno de ellos la línea.
    - En A la decisión pasó de descartar a aceptar con la misma nota. Es el problema 1, no el arreglo: la isotónica de A salta de 0 a 0,107 (= t_alto) cuando p_relevante llega a unos 9·10⁻¹⁰, y al cambiar el prompt p_relevante pasó de 5,5·10⁻¹⁰ a 1,6·10⁻⁸. **En A se acepta casi todo documento con P(4) + P(5) mayor que ~10⁻⁹.**
- **Los prompts de dev no cambian.** Se calculó, sin llamar al LLM, una huella sha256 de los prompts de las 20 versiones de `config/agente.yaml` sobre los 335 documentos de dev (180 de la muestra y 155 de dev_llm):
  - por versión, la ficha, la nota por perfil y la acción de ReAct (2.345 prompts);
  - además, lo que devuelve `leer_documento` para esos documentos y para las normas que citan (1.012 lecturas).
  - La huella es igual antes y después: `cd58302b…d07d03b6`.

### Filtro previo de los avisos de CISA (18 nov)

- **Problema (demo en vivo del 18 nov):** el filtro por título descartó para A el aviso «Schneider Electric Sage Series» (`cisa:icsa-25-107-02`), una RTU de subestaciones. Los títulos de CISA casi nunca dicen qué es el equipo ni dónde se usa. Los demás negativos sí se filtraron bien: artículos de otros temas, una norma de gas y uno de medicina.
- **Opción descartada: no filtrar CISA y dejar que decida la lectura.**
  - En la ventana de la simulación (2026-S28 a S39) hay 130 avisos, de 2 a 21 por semana. Leer cada uno cuesta una página, más una ficha y una nota por perfil (~1 min con Qwen3).
  - Los avisos llenarían el cupo de CISA (unas 7 de las 40 páginas en el recorrido fijo) por orden de fecha y no por relevancia.
  - Pasarían todos los PLC, HMI y dispositivos médicos.
- **Opción elegida: bajo el título de cada aviso, el filtro ve lo que ya se sabe sin abrirlo.** No gasta páginas ni llamadas; solo alarga el prompt del filtro de CISA.
- **Qué ve el filtro en la simulación (`simulacion.pista_cisa`):**
  - el fabricante y los sectores, de la columna `metadatos` del corpus;
  - las primeras 30 palabras del texto (en CISA, el resumen), sin la frase de riesgo («Successful exploitation of this vulnerability could…» o «ATTENTION: …»). Esa frase abre dos de cada tres avisos de 2026 y no dice nada del equipo.
  - **Los sectores solos no bastan:** Energy está en el 25 % de los avisos (36 % en la ventana), también en muchos PLC y HMI genéricos. Y un relé de protección como el PowerLogic P5 solo dice Critical Manufacturing. Por eso va también el comienzo.
  - Una frase del prompt explica la pista. Sin pistas, el prompt es igual al de antes.
- **Qué ve el filtro en vivo (`vivo.py`):** los documentos subidos no traen metadatos.
  - El índice de la semana muestra, en los documentos de clase cisa, las primeras 60 palabras del texto (`Sitio.inicio`). El filtro toma de ahí las primeras 30, sin la frase de riesgo, sin abrir otra página.
  - `herramientas.listar_indice` devuelve ese comienzo cuando la página lo trae. La instantánea no lo trae, así que allí nada cambia.
  - En las demás clases el filtro sigue solo con el título.
  - `navegar` también ve ese comienzo en la página de la semana.
- **Costo:**
  - Cero páginas y cero llamadas más.
  - El prompt del filtro de CISA pasa de ~1.550 a ~5.300 caracteres por semana en la ventana: unos 1.000 tokens más, ~2 s a 490 tok/s. En toda la simulación (12 semanas, 2 perfiles y 2 recorridos) son ~1,5 min.
  - La semana con más avisos del corpus (2025-S33, 44 avisos) da 20.000 caracteres, ~5.700 tokens. Cabe en el contexto de 8.192 en una sola llamada.
  - Lo que sí puede cambiar es cuántos avisos se leen, que es lo buscado.
- **Salida por defecto de la simulación (documentado también en `simulacion.py`):**
  - Cambia el prompt del filtro de CISA, así que pueden cambiar los avisos leídos y, por el presupuesto, el cupo de las fuentes que siguen.
  - Una ejecución empezada antes del cambio no se reanuda con el código nuevo. Hoy no hay ninguna: la simulación completa no se ha corrido.
- **Qué ve el filtro, antes (solo el título) y después.** Los seis avisos son de la semana 2024-S24. Ninguno está en los 600 ni en los 108 sensibles; Sage está en el dev auxiliar (dev_llm), etiquetado por Claude.

  | Aviso | Qué es | Sectores (metadatos) | Lo que agrega el comienzo |
  | --- | --- | --- | --- |
  | Sage Series (`icsa-25-107-02`) | RTU de subestaciones | Energy | «SAGE RTU products… collect utility substation information» |
  | PowerLogic P5 (`icsa-24-331-02`) | Relé de protección | Critical Manufacturing | «a medium voltage protection relay» |
  | ControlLogix, GuardLogix y CompactLogix (`icsa-24-163-01`) | PLC | Critical Manufacturing | «all affected controllers… major nonrecoverable fault» |
  | FactoryTalk View SE (`icsa-24-165-18`) | HMI de manufactura | Critical Manufacturing | «vulnerability exists in FactoryTalk View SE» |
  | MicroDicom DICOM Viewer (`icsma-24-163-01`) | Dispositivo médico | Healthcare and Public Health | «medical images» |
  | Modicon M340 (`icsa-25-254-09`) | PLC | Commercial Facilities, Critical Manufacturing, Energy | «a programmable automation controller» |

- **Pruebas sin el LLM real.** Se usó un LLM falso, con la instantánea servida en otro puerto y todo en el scratchpad:
  - **El resto queda igual.** Con un LLM falso que nunca elige, en 2024-S24 y en 2026-S28–S29, con los dos recorridos:
    - Las salidas son idénticas a las del código anterior, salvo los minutos.
    - De 50 pedidos al LLM, solo cambian los 10 filtros de CISA. Sin la pista y su frase, dan exactamente el prompt anterior.
    - El plan y las paradas del recorrido del agente no cambian.
  - **Qué pasa el filtro.** Se usó un sustituto del modelo que elige los avisos cuya línea dice RTU, substation, subestación o relay. Solo muestra que la información llega al filtro; no es lo que haría Qwen3.
    - Antes no pasa ninguno de los 32 avisos de 2024-S24.
    - Después pasan Sage y P5, y no pasan ControlLogix, FactoryTalk, MicroDicom ni Modicon.
    - Se gastan 2 páginas más por perfil, las de leer esos dos avisos. En las fuentes siguientes solo cambia el cupo.
  - **En vivo.** Se subieron los mismos seis avisos y un artículo, todos con la misma fecha. Sage va como .txt de clase cisa, como en la demo, y FactoryTalk como su página HTML de la instantánea, con la clase deducida.
    - Antes: los 7 quedan filtrados, con 2 páginas por perfil.
    - Después: el índice muestra el comienzo solo de los seis avisos, pasan Sage y P5 (4 páginas por perfil) y el prompt, sin la pista, es igual al de antes.
  - **Reanudación.** Se probó con una falla del LLM en el filtro de CISA, otra en la ficha del segundo aviso y una línea cortada a mano.
    - El resultado es igual al de una corrida de un tirón.
    - Lo ya hecho no se vuelve a pedir, salvo la evaluación cuya línea se cortó, como debe ser.
    - `--pendientes` cuenta sin escribir nada.
  - **Huella de los prompts de dev** (la misma de arriba: 20 versiones, 2.345 prompts por versión y 1.012 lecturas): igual antes y después, `cd58302b…d07d03b6`.
  - **Convivencia con la cola.** Las pruebas corrieron sin la GPU mientras la cola entrenaba XLM-R. Se lanzaron sin `-m vigilancia.simulacion` en la línea de comandos, para que la cola no las tomara por otro trabajo. XLM-R terminó bien (código 0).
- **Falta, con Qwen3:**
  - Ver si de verdad elige Sage y P5 y si sigue dejando por fuera los genéricos que tienen Energy entre sus sectores, como el Modicon M340.
  - Repetir la demo en vivo en una carpeta nueva. En `data/vivo`, Sage quedó como filtrado para A y no se vuelve a mirar.
  - Medir en la simulación cuántos avisos más se leen.

### Parte de test de Shaiel etiquetada por un LLM (18 nov, con aval del docente)

- **Por qué:** Shaiel no pudo anotar su parte de test (280 documentos, la mitad en par con Santiago y la mitad con Wilson). Con aval del docente, esa parte la etiqueta Claude (dos subagentes Sonnet, 140 documentos cada uno) con la guía v2, sin ver las etiquetas de nadie ni las predicciones.
- **Cómo queda:** en `anotaciones/claude_test.csv`, con anotador `claude`, nunca en `shaiel.csv`. En los documentos de Shaiel, Claude ocupa el lugar del segundo anotador, y los desacuerdos se resuelven en el consenso, que deciden las personas.
- **Para el informe:**
  - Se declara como etiquetas de un LLM. El agente evaluado es otro LLM (Qwen3-8B), así que hay riesgo de sesgo a favor de los LLM.
  - Como control, se reportan también los resultados de test **solo con etiquetas humanas**: los 280 de Santiago y los de Wilson.
  - Wilson no debe abrir `claude_test.csv` antes de terminar su parte de test.
- **Antecedente:** la validación de Claude contra Santiago en 40 documentos dio κ binario de 0,84 (A) y 0,54 (B).

### Costos de la política de escalamiento: decisión antes de test (18 nov)

- **Problema:** con los costos del PLAN (c_FN = 10, c_FP = 1, c_H = 3), escalar nunca conviene: cuesta 3 y una alerta falsa nunca cuesta más de (1 − p)·1 ≤ 1. Además, se acepta desde p ≈ 1/11. Por eso la calibración de dev daba 0 % de escalamiento y aceptaba documentos con nota 2–3.
- **Decisión (Santiago, opción A):** c_FN = 10, c_FP = 3 y c_H = 1. Una alerta falsa al responsable del proyecto cuesta más que una revisión rápida de quien vigila, por la fatiga de alertas (propuesta, sección 1.1). Con estos costos se escala cuando 0,1 ≲ p ≲ 0,67 y solo se acepta directo por encima. La sensibilidad a c_FN / c_H se sigue reportando. Está en `vigilancia/calibracion.py` (`COSTOS`).
- **Resultado provisional** (oro de dev180 sin el consenso; se recalcula con el oro nuevo):

  | Perfil | t_bajo | t_alto | % escalado | Exhaustividad |
  | --- | --- | --- | --- | --- |
  | A | 0,00 | 0,75 | 52 % | 100 % |
  | B | 0,05 | 1,00 | 12 % | 90 % |

  En A se escala la mitad, porque entre los documentos con p casi 0 hay un 10,7 % de relevantes: la parte baja del orden del agente para A no distingue bien. Es una limitación del agente en A, no de la política.
- Los umbrales con los costos del PLAN quedan en el scratchpad de la sesión (`cal/e4_v3_qwen3_costos_plan.json`). La demo en vivo del 18 nov arrancó antes del cambio y usa esos umbrales viejos.

### XLM-R y combinación con el agente para A (18 nov, oro provisional)

- **XLM-R** (`FacebookAI/xlm-roberta-base`, `vigilancia/xlmr.py`): misma configuración y mismos folds que SetFit (140 de dev con etiqueta humana, validación cruzada de 5 folds, más la extra y los lotes de Claude). Tomó 25 min en la GPU, con 2,4 GB de 4. Salida: `predicciones/xlmr.jsonl`.
- **Combinación** (`vigilancia/combinacion.py`): el agente con SetFit o con XLM-R, con el peso elegido por validación cruzada (`--cv 5`), o con el promedio simple de rangos.
- **Resultados en los 140 de dev con etiqueta humana** (13 relevantes para A y 17 para B; oro de Santiago, sin el consenso):

  | Enfoque | AUC-PR A | AUC-PR B | F1 A | F1 B | PI2 por orden |
  | --- | --- | --- | --- | --- | --- |
  | Agente v3_qwen3 | **0,45** | 0,81 | **0,50** | 0,74 | 88 % |
  | SetFit (humano + Claude) | 0,26 | 0,74 | 0,34 | 0,77 | 73 % |
  | XLM-R | 0,37 | 0,52 | 0,38 | 0,57 | 77 % |
  | Agente + SetFit, peso por validación cruzada | 0,46 | 0,82 | 0,44 | 0,76 | 88 % |
  | Agente + XLM-R, peso por validación cruzada | 0,36 | **0,83** | 0,38 | **0,81** | 92 % |
  | Agente + XLM-R, promedio de rangos | 0,42 | 0,77 | 0,49 | 0,79 | 92 % |

- **XLM-R** es mejor que SetFit en A (0,37 frente a 0,26), pero peor en B (0,52 frente a 0,74). Queda por debajo del agente en A (McNemar p = 0,001).
- **La combinación no mejora a A:** de 0,36 a 0,46, frente a 0,45 del agente solo, dentro del ruido. En B sube un poco (0,82–0,83), como ya pasaba con E3.
- **Se descarta la combinación como solución para A.** Siguen pendientes recalcular todo con el oro del consenso y, si A sigue bajo, la versión con razonamiento de Qwen3. XLM-R se reentrena con el oro del consenso (unos 25 min).

### v3_qwen3_razona: preparada y descartada por costo (18 nov)

**Decisión (usuario, 18 nov): no se corre en dev180 y se congela `v3_qwen3`.** Con lo medido en la prueba de humo, dev180 tomaría unas 15–17 h de PC. El código y la versión quedan como registro; no cambian nada de las demás versiones.

- **Idea:** en A el agente sigue bajo (AUC-PR 0,46 en dev180), y las versiones con reglas nuevas (v5, v6, v10) o con ejemplos (v9) no lo mejoraron. Esta versión no le da más reglas, sino tiempo para pensar: Qwen3 tiene un modo de pensamiento (`<think>`) que hasta ahora iba apagado.
- **Diseño** (`config/agente.yaml`; `vigilancia/agente.py`, funciones `razonar` y `mensajes_razonar`):
  1. **Ficha** (paso 1, sin perfil): la de v3_qwen3, copiada con `--reusar v3_qwen3`.
  2. **Paso 2a, nuevo:** una llamada con el pensamiento encendido y el mismo contexto que la nota de v3_qwen3 (perfil, escala, reglas, ficha y documento). En vez del JSON, pide un análisis breve en texto libre: qué es el documento, a quién de la empresa le serviría y por qué. El sistema es el de la nota con otra última frase ("Respondes en español, con el análisis breve que se te pide"), porque la respuesta no es un JSON.
  3. **Paso 2b:** la nota de v3_qwen3 sin cambios (pensamiento apagado, mismo esquema y logprobs), con el análisis como dato justo antes de "## Respuesta". `score` y `p_relevante` se calculan igual que en v3_qwen3.
  - El pensamiento y el análisis quedan en el log (`razonamiento`).
- **Cómo se enciende el pensamiento** (llama.cpp b11476, probado con Qwen3 real):
  - `chat_template_kwargs: {enable_thinking: true}` en la llamada manda sobre el `--reasoning off` del servidor. La plantilla deja de cerrar el bloque `<think>` vacío, y el servidor devuelve el pensamiento aparte (`reasoning_content`) y la respuesta sola en `content`.
  - El tope va en la llamada: `thinking_budget_tokens` (`reasoning_budget_tokens` hace lo mismo). Al agotarse, el servidor cierra `</think>` y el modelo escribe el análisis. Con solo `max_tokens`, la llamada se corta pensando y no queda análisis.
  - No hizo falta otro modo de servidor: `config/llm.yaml` no cambió, la versión corre con `modelo: qwen3-8b` y la verificación del modelo es la de siempre.
- **Parámetros, fijados por tiempo y antes de ver resultados:** 384 tokens de pensamiento, hasta 300 de análisis y temperatura 0.
- **Reutilización:** sin el análisis, el prompt de la nota es idéntico al de v3_qwen3, así que `--reusar` habría copiado sus notas. Por eso la regla es explícita: `razonar` está en `agente.PARAMETROS_NOTA` y no en `PARAMETROS`. Si difiere, `--reusar` (y `react.Base`) copian las fichas y ninguna nota. Las demás versiones no tienen `razonar`, así que para ellas nada cambia.
- **Verificado sin LLM:** huella sha256 de los prompts sobre los 335 documentos de dev, igual a la del 18 nov (ficha, nota por perfil, acción de ReAct y lecturas de las herramientas). Las 20 versiones existentes dan la misma huella antes y después, una por una: `cd58302b…d07d03b6`. En la versión nueva, la ficha y la nota sin análisis son idénticas a las de v3_qwen3, y el prompt de 2a solo cambia en el sistema y en la respuesta.
- **Prueba de humo (18 nov, LLM real, 2 documentos de dev × A y B):** funciona de punta a punta. Las 4 evaluaciones quedaron en `predicciones/e4_v3_qwen3_razona.*`.

  | Documento | Perfil | Total | Paso 2a | Nota | Nota (v3_qwen3) | Tiempo de v3_qwen3 |
  | --- | --- | --- | --- | --- | --- | --- |
  | `cno:acuerdo-1214` (procedimiento de entrada en operación comercial) | A | 183 s | 111 s | 4 | 4 | 95 s |
  | `cno:acuerdo-1214` | B | 173 s | 112 s | 5 | 5 | 46 s |
  | `cisa:icsa-14-352-01` (Honeywell Experion PKS) | A | 148 s | 92 s | 3 | 2 | 54 s |
  | `cisa:icsa-14-352-01` | B | 178 s | 117 s | 3 | 2 | 56 s |

  - **Tiempo:** ~170 s por evaluación, frente a ~45 s de v3_qwen3 en dev180. El paso 2a tarda 92–117 s y la nota, 56–72 s (parecido a v3_qwen3 en los mismos documentos). Estimado para dev180: ~151 s por evaluación con la mezcla de fuentes de dev, es decir, unas 15 h, y hasta 17 h al ritmo de la prueba.
  - **Pensamiento:** se cortó en el tope en las 4 (383 tokens). Sin tope, en el aviso para A pensó 827 tokens, y el paso 2a tardó 237 s en vez de 92.
  - **Análisis:** 140–187 tokens, en español y con sentido. Por ejemplo, en el aviso de Honeywell para A: "un sistema de automatización industrial genérico", que podría servirle a ciberseguridad, "pero no es un aviso directo para sus proyectos prioritarios".
  - **Notas:** iguales a v3_qwen3 en el acuerdo del CNO, y un punto más (3 en vez de 2) en el aviso. P(4) + P(5) sigue en 0 en el aviso. En el acuerdo para A, p_relevante pasa de 0,57 a 1,00.
  - Con 4 evaluaciones no se puede decir nada de la calidad.
- **Regla de decisión, fijada antes de correrla:** se adoptaba solo si superaba a v3_qwen3 con McNemar p < 0,05 en algún perfil sin empeorar el otro en AUC-PR; si no, se mantenía v3_qwen3 y se congelaba el prompt. No llegó a aplicarse: por costo, se congela v3_qwen3 sin correr esta versión.
- **Para el informe:** con 4 GB de VRAM, el razonamiento de Qwen3-8B cuesta casi 4 veces más por evaluación aun con el tope. Sin tope (~800 tokens en el caso medido), dev180 tomaría del orden de 30 h, extrapolando ese caso. Es una limitación de cómputo, y va en limitaciones y trabajo futuro.

### Test de Wilson (19 nov)

- Wilson entregó sus 280 de test (`anotaciones/wilson.csv`; la versión anterior, con 3 de test, queda en `anotaciones/respaldo_2026-11-07/`).
- Dos filas traían la nota "SUGERENCIA IA, no anotación humana" (`cisa:icsa-25-219-01` y `cisa:icsa-19-248-01`). Se quitaron, y esos dos documentos quedan solo con la etiqueta de Santiago. No se reemplazaron por otra etiqueta.
- El resto lo hizo Wilson, según él mismo. Los tiempos de guardado de test son mucho más cortos que los de dev (mediana de ~5 s entre documentos, frente a ~110 s en dev), porque la mayoría se guardó en bloque el 15 nov. Va como observación en la sección de anotación.

### Demo en vivo con el filtro de CISA y los costos nuevos (19 nov)

Mismo kit de 12 documentos (`data/vivo_demo/`; lo esperado sale de las etiquetas de Claude de los lotes o son negativos obvios). La corrida del 18 nov, con el filtro y los umbrales viejos, quedó en `data/vivo_18nov_umbrales_viejos/`.

| Documento | Esperado | A, 18 nov | **A, 19 nov** | B, 18 nov | **B, 19 nov** |
| --- | --- | --- | --- | --- | --- |
| Aviso de CISA de la RTU Sage | solo A | descartado por el título | **aceptar** | descartado | escalar |
| AMI y pérdidas; circular de AMI | solo A | aceptar | aceptar | descartar o descartado | descartar o descartado |
| Resolución de ENFICC de plantas; acuerdo eólico del CNO | solo B | aceptar (nota 2–3) | **escalar** | aceptar | aceptar |
| Protocolo eólico | solo B | aceptar (nota 2) | **descartar** | aceptar | escalar |
| Acuerdo del CNO para los dos | A y B | aceptar (nota 2) | escalar | aceptar | escalar |
| 5 negativos (incluidos ICS de trenes y gas natural) | ninguno | descartados | descartados | descartados | descartados |

- **El filtro nuevo recupera el aviso de la RTU.** Ningún negativo pasó, tampoco los difíciles.
- **Con los costos nuevos no hay alertas falsas directas:** lo dudoso se escala, y en A hubo 3 escalados. El costo es que dos relevantes (el protocolo eólico en B y el acuerdo para los dos) se escalan en vez de aceptarse.
- Es una demostración con 12 documentos y umbrales provisionales (oro de dev sin el consenso), no una medición.

### Predicciones en test: alcance (19 nov)

Con el visto bueno de Santiago se generan las predicciones de test con `v3_qwen3` congelado, sin evaluarlas, por tardes y noches con la cola. Para bajar de ~50 a ~38 h de PC: "ReAct sin ATT&CK" solo en CISA y T4, que es donde lo mide el PLAN; y en los 108 sensibles solo el agente y "sin perfil", que es el control de PI2. Agente, sin perfil, título y resumen y ReAct van en las 420 de test. SetFit y XLM-R en test, después del consenso de dev.

Para aprovechar un día entero con el PC quieto (19 nov en la noche), al final de la cola van también, después de test: XLM-R reentrenado con `oro_dev_consenso` (validación cruzada en dev, `predicciones/xlmr_consenso.jsonl`, y entrenado con todo dev para predecir test, `xlmr_consenso_test.jsonl`) y la simulación de 12 semanas desde el 6 de julio con los dos recorridos y los umbrales recalibrados con el consenso. SetFit no entra a la cola porque no sabe contar lo pendiente: se reentrena a mano con la GPU libre.

### Oro de dev con el consenso y cierre del paso 3 (19 nov)

- **Consenso:** las 92 filas (54 de dev y 38 del piloto) llegaron completas y con valores válidos, en `anotaciones/consenso.csv`, que no se versiona. En 11 casos la nota acordada queda fuera del rango que pusieron los anotadores; por ejemplo, dos 3 que pasan a 1. Es posible en una discusión con la guía, pero se dejó anotado para confirmarlo con el equipo.
- **Oro de dev** (`vigilancia/oro_dev.py`, regla fijada antes de mirar resultados): `predicciones/oro_dev_consenso.csv`, con 180 documentos, todos humanos (ya no usa las 40 etiquetas de Claude). 92 salen del consenso; los demás, de la mediana de los anotadores. Hay 18 relevantes para A y 15 para B.
- **Versión del agente:** con la regla fijada el 7 nov, ninguna paráfrasis supera a v3_qwen3 con McNemar p < 0,05 (A: p ≥ 0,11; B: p ≥ 0,63). **Se mantiene `v3_qwen3`.**
- **Resultados en dev con el oro nuevo, ANTES de la corrección del consenso** (tabla histórica; las cifras vigentes son las de "Con el oro corregido", más abajo, y las de `reportes/evaluacion_devcons_todo.md` y `reportes/resultados_devcons/dev/tablas.md`. Para el informe se usan esas: agente 0,49/0,73 y PI2 por decisión 69 % con 26 sensibles; calibración 58 % y 88 % de exhaustividad):

  | Enfoque | AUC-PR A | AUC-PR B | PI2 por decisión | PI2 por orden |
  | --- | --- | --- | --- | --- |
  | **Agente v3_qwen3** | **0,50** | 0,77 | 60 % | 88 % |
  | Sin perfil | 0,23 | 0,45 | 28 % | 0 % |
  | Solo título y resumen | 0,43 | 0,73 | 68 % | 80 % |
  | Con ReAct | 0,42 | 0,77 | 68 % | 92 % |
  | Con ReAct, sin ATT&CK | 0,50 | 0,74 | 68 % | 88 % |
  | E1 | 0,26 | 0,46 | 56 % | 80 % |
  | E2 (sin los 108 sensibles) | 0,18 | 0,26 | 32 % | 56 % |
  | E3 | 0,20 | 0,59 | 28 % | 84 % |
  | Reranker | 0,17 | 0,27 | 28 % | 84 % |
  | SetFit (n = 140; entrenado con el oro anterior) | 0,32 | **0,91** | 60 % | 70 % |
  | XLM-R (n = 140; entrenado con el oro anterior) | 0,33 | 0,59 | 40 % | 75 % |

  - El agente es el mejor en A. En B, SetFit sale por encima, pero se entrenó con las etiquetas de Santiago antes del consenso y solo predice 140 documentos: hay que reentrenarlo con el oro nuevo antes de compararlo.
- **Calibración con el oro nuevo y los costos de la opción A** (`umbrales/e4_v3_qwen3.json`): A escala el 9 % y encuentra el 61 % de los relevantes; B escala el 10 % y encuentra el 93 % (con el oro corregido, `reportes/calibracion_e4_v3_qwen3.md`: 58 % y 88 %; esas son las vigentes). En A, con el oro anterior, se escalaba el 52 %.
- **Falta del paso 3:** reentrenar SetFit y XLM-R con el oro nuevo, que necesita la GPU libre.
- **Corrección del consenso (19 nov, confirmada por Wilson):** los 11 casos fuera del rango de los anotadores se ajustaron a ese rango. Dos notas iguales quedan así (por ejemplo, 4 y 4 queda en 4). Con 3 y 4 queda 4, y con 3 y 2 queda 2. La versión anterior está en `anotaciones/respaldo_2026-11-07/consenso_2026-11-19_v1.csv`. El tipo no se tocó, aunque `cisa:icsa-19-178-04` (3/3) y `cisa:icsa-21-040-08` (4/4) quedan con tipo "ninguno", que no era coherente con esas notas; con la confirmación de Wilson pasan a `vulnerabilidad_amenaza`.
- **Con el oro corregido** (19 relevantes para A y 17 para B): agente v3_qwen3 0,49 (A) y 0,73 (B); SetFit 0,31 y 0,82; XLM-R 0,34 y 0,53; E1 0,27 y 0,44; E3 0,20 y 0,56. Ninguna paráfrasis gana con p < 0,05 (A: p ≥ 0,11; B: p ≥ 0,18), así que se mantiene v3_qwen3. Tablas en `reportes/evaluacion_devcons_todo.md`.

### Test de Shaiel y acuerdo de test antes del consenso (19 nov)

- **Shaiel entregó sus 280 de test** (`anotaciones/shaiel.csv`; la versión anterior queda en `anotaciones/respaldo_2026-11-07/`). Su piloto y su dev no cambian. Como en el caso de Wilson, los tiempos de guardado de test son cortos (mediana de ~5 s entre documentos), así que se reporta como observación.
- **Con esto, test queda 100 % humano:** cada documento tiene dos anotadores, salvo los 2 de Wilson que se quitaron. Las etiquetas de Claude (`anotaciones/claude_test.csv`) quedan solo como comparación (LLM frente a humanos) y ya no entran al oro.
- **Acuerdo de test antes del consenso** (`reportes/acuerdo_test.md`; `vigilancia/acuerdo.py --permitir-faltantes` lista los 2 faltantes de Wilson):

  | Perfil | κ binario medio | α ordinal | Santiago–Wilson | Santiago–Shaiel | Shaiel–Wilson |
  | --- | --- | --- | --- | --- | --- |
  | A | 0,49 | 0,80 | 0,71 | 0,44 | 0,33 |
  | B | 0,59 | 0,77 | 0,80 | 0,48 | 0,48 |

  Es parecido a dev (0,48 y 0,43). Otra vez Shaiel marca muchos más relevantes (80 en A y 57 en B, de 280, frente a 25 y 25 de Santiago).
- **Consenso de test:** 186 documentos en `anotaciones/consenso_test_plantilla.csv`, que no se versiona. 100 tienen desacuerdo binario (prioridad 1) y 86 solo una duda (prioridad 2).

### Oro de test: script (21 nov)

- **`vigilancia/oro_test.py`**, con la regla del oro de dev fijada antes de mirar resultados: el consenso donde lo hay y, si no, la mediana de los anotadores redondeada hacia abajo, las áreas marcadas por al menos la mitad y el tipo más frecuente, con el mismo desempate. Los 2 documentos que Wilson no tiene y los 108 sensibles quedan con la etiqueta de Santiago, la única que tienen. Solo humanos: no lee `claude_test.csv`.
- **Validación:** se detiene si falta el consenso de prioridad 1 (o de cualquier documento con desacuerdo binario), si una fila viene a medias o si hay valores inválidos. Avisa, sin cambiar nada, si una nota acordada queda fuera del rango de los anotadores o si el tipo no es coherente con las notas, los dos problemas del consenso de dev. Comprueba que estén los 420 + 108. Salida: `anotaciones/oro.csv` (`doc_id, rel_A, rel_B, tipo, areas`), que `evaluate`, `resultados` y `robustez` leen sin cambios.
- **Pruebas:** en dev, la misma regla reproduce `oro_dev_consenso.csv` en los 180 documentos. En test se probó solo con un consenso sintético y predicciones al azar, para cubrir los caminos de error y comprobar que los tres consumidores leen los 528 documentos. No se evaluó ningún enfoque en test. Falta correrlo con el consenso real (`anotaciones/consenso_test.csv`).

### Evaluación única de test: script (21 nov)

- **`scripts/evaluar_test.py`** hace la evaluación única de test con un comando (plan de cierre, §4.4):
  - Qué produce: PI1 ponderado y sin ponderar, ablaciones, PI2 sin y con los 108, robustez, escalamiento del agente, las tablas y figuras de `resultados` y el control de `claude_test`.
  - Umbrales: fijados en dev. El del agente está congelado; SetFit y XLM-R se calibran con su validación cruzada.
  - PI1, ablaciones, robustez y escalamiento van solo en las 420, porque los 108 no tienen peso de inclusión.
  - Se probó solo en dev, sin leer el oro de test: `--dev` reproduce el AUC-PR de dev (agente 0,49 y 0,73), y una prueba con dev partido en tres recorrió las ramas de test.

### Material de dev para el informe (19 nov, oro con consenso)

- **Tablas y figuras:** `reportes/resultados_devcons/dev/`, con `tablas.md` y las figuras 1 a 4 (precisión–exhaustividad, confiabilidad, PI2 y ablaciones). La figura 5 espera la simulación.
- **Robustez** (`reportes/robustez_devcons.md` y `reportes/robustez_parafrasis_devcons.md`):
  - Formulación, con las 5 versiones del prompt: AUC-PR de 0,41 ± 0,05 en A y 0,78 ± 0,04 en B. B es estable, y A es más sensible a la redacción.
  - Por fuente, el agente es más débil en CISA para A (F1 0,28 al calibrar en CISA y evaluar en el resto).
  - Muchos cortes temporales y de idioma tienen 3 o menos positivos en la parte de calibración: sirven como descripción, no como conclusión.
- **Análisis de errores** (`reportes/errores_dev.md`): con el umbral de F1 máximo, en A hay 9 FN y 8 FP, y en B 3 FN y 9 FP. Tres patrones:
  1. en CISA, la ficha clasifica mal el equipo (7 de 12 FN);
  2. normativa general o de otra empresa sobrestimada (9 de 17 FP, sobre todo de la CREG);
  3. procedimientos del CNO que obligan a plantas y al STN, subestimados en A.

### Simulación de vigilancia (nivel 2, `vigilancia/simulacion.py`)

- **Cómo funciona:** una ejecución por semana y perfil sobre la instantánea, viendo solo lo publicado hasta el domingo.
  1. Por fuente, abre el índice y la página de la semana.
  2. El LLM filtra por título. En CISA, también con el fabricante, los sectores y el comienzo del aviso (18 nov; ver «Filtro previo de los avisos de CISA»).
  3. Lee los elegidos dentro del presupuesto de páginas y los evalúa con el agente (ficha + nota).
  4. Decide con los umbrales calibrados en dev.
  5. Si acepta o escala, notifica al responsable del proyecto: un correo .eml en un buzón local con enlace, áreas, proyectos, tipo, justificación y fragmentos.
- **Prueba del 22 oct** (semana 2026-S28, 20 páginas por perfil, umbrales de juguete del piloto):
  - A leyó 10 documentos en 6 min y generó 8 alertas; B leyó 7 en 5 min y generó 5.
  - Funciona de punta a punta, pero los umbrales del piloto son demasiado bajos (acepta con p = 0,1). Hay que recalibrar con dev antes de la simulación real.
  - La prueba quedó en `data/simulacion_prueba/`.
- **Costo estimado de la simulación completa:** ~25 min por semana y perfil con 40 páginas, unas 10 h para 12 semanas.
- **Selección de fuentes y parada (4 nov; `--recorrido agente`):** lo que promete la propuesta. Al empezar cada ejecución, el LLM elige qué fuentes revisar y en qué orden: ve el perfil, qué trae cada fuente, el presupuesto y cuántas alertas dio cada fuente en las semanas anteriores. Después de cada fuente, ve lo que lleva encontrado y decide si sigue o se detiene. La lista blanca y el presupuesto se siguen aplicando en el código.
  - **Por defecto sigue el recorrido de antes** (`--recorrido fijo`: las seis fuentes, en orden), para comparar. Cada uno escribe en su carpeta: `data/simulacion/` y `data/simulacion_agente/`. `vigilancia.nivel2 metricas` pone las dos corridas en la misma tabla.
  - **Reanudación:** el plan y las paradas quedan en `<perfil>_<semana>.plan.jsonl`, así que al reanudar no se vuelve a llamar al LLM por lo ya decidido.
  - **Costo:** hasta ~6 llamadas cortas más por ejecución: una para el plan y una por cada fuente terminada.
  - **Agregados:** `--version`, `--salida`, `--servidor` y `--base`; el agente verifica el modelo del servidor antes de la primera llamada. En cada evaluación queda `n_generados` (los fragmentos antes de la verificación literal) y en cada hallazgo, `proyecto_notificado`.
- **Registro de correcciones (4 nov; `vigilancia/correcciones.py`):** una persona confirma o corrige cada notificación (decisión, proyecto y responsable) en `<corrida>/correcciones.csv`, con `pendientes`, `registrar` y `resumen`. El correo trae el comando listo. Si se revisa dos veces, vale la última. No cambia ninguna métrica: sirve para ajustar el perfil y los umbrales.
- **Probado con un LLM falso y la instantánea servida en otro puerto (2 semanas, 2 perfiles, 16 páginas), sin el LLM real:**
  - **El recorrido por defecto da lo mismo que el código anterior:** los 10 archivos de salida, línea por línea, salvo los dos campos nuevos y los minutos, los mismos correos salvo el pie y las mismas 64 llamadas al LLM.
  - **Recorrido del agente:** planes de menos de seis fuentes, paradas por decisión del agente, sin pasar del presupuesto y todas las URL dentro de la lista blanca. Con el LLM falso las decisiones son al azar: esto prueba el mecanismo, no la calidad de lo que decide.
  - **Parar y reanudar, también con una línea cortada:** el resultado es igual al de una corrida de un tirón, en los dos recorridos, y lo hecho no se vuelve a pedir al LLM.
  - **Correcciones:** confirmar, corregir cada campo, volver a corregir (vale la última) y los errores: `--confirma` junto con un cambio, proyecto o responsable de otro perfil y notificación inexistente.
  - **Sin probar:** con Qwen3 de verdad, así que no se sabe qué tan bien elige fuentes ni cuánto ahorra frente al recorrido fijo. Eso se ve en el paso 6 del plan.

### Vigilancia en vivo (`vigilancia/vivo.py`, `config/fuentes.yaml`; 4 nov; plan vigente, paso 6b)

Demostración de punta a punta, sin instantánea y sin evaluación cuantitativa: no cambia ninguna métrica. Usa la biblioteca estándar y lo que ya está en el entorno.

- **`servidor`:** una página nuestra con un formulario para subir PDF, HTML o TXT y un índice por fecha, con la misma estructura de la instantánea, así que el agente la explora con las mismas herramientas.
  - Siempre en 127.0.0.1, sin opción para cambiarlo.
  - Rechaza un encabezado Host ajeno, un POST desde otro origen, otros formatos y archivos de más de 30 MB.
  - Muestra los documentos como texto escapado y no sirve el archivo original.
- **`vigilar`:** el agente cada cierto intervalo sobre las fuentes activas del registro, con presupuesto de páginas por ciclo y perfil.
  - Mira el índice y abre solo las semanas con documentos sin ver. Filtra por título, lee, evalúa con ficha y nota, decide con los umbrales de dev y, si acepta o escala, deja un .eml en `data/vivo/buzon/` para el responsable.
  - En los avisos, el filtro ve además el comienzo del texto, que muestra el índice de la semana (18 nov; ver «Filtro previo de los avisos de CISA»).
  - Lo descartado por el filtro no se vuelve a mirar. Lo que no alcanzó a leer por el presupuesto queda para el ciclo siguiente.
  - Cada parte de 600 palabras cuenta una página, hasta 6 partes. Si un documento queda incompleto, se evalúa con lo leído y queda marcado (`texto_incompleto`). A diferencia de la simulación, aquí el texto sale de la página, no del corpus.
- **`navegar`:** la demostración de navegación. Desde la portada, el LLM decide qué enlace abrir, si evalúa la página o si termina, e imprime cada paso. Solo se le ofrecen enlaces de la lista blanca.
- **Lista blanca en el código:** `EntornoVivo` solo abre URL de los servidores del registro, y lo revisa también en cada salto de una redirección.
- **Probado de punta a punta con el LLM falso, en otros puertos y en una carpeta del scratchpad:**
  - **Servidor:** por la dirección de red de la máquina no conecta (solo por 127.0.0.1); Host y origen ajenos dan 403; formato no admitido y archivo vacío, 400; más de 30 MB, 413; un PDF llega íntegro, byte por byte; el HTML sale escapado.
  - **Punta a punta:** subir tres documentos → detectarlos → evaluarlos → 6 correos a los responsables, para los dos perfiles.
  - **Solo lo nuevo:** sin novedades, gasta 1 página por perfil y no llama al LLM. Un documento nuevo fechado en una semana vieja se detecta y se revisa solo ese.
  - **Presupuesto:** con 3 páginas se detiene y lo que falta entra en el ciclo siguiente.
  - **Lista blanca:** otro puerto, otro dominio, `file://`, `ftp://` y una redirección hacia fuera se rechazan sin hacer el pedido ni gastar presupuesto.
  - **Navegación:** con acciones fijas (abrir, evaluar, terminar), el enlace ajeno no se le muestra al modelo; también sin presupuesto, en una página sin enlaces y con un número de enlace fuera de rango.
  - **Correcciones:** `vigilancia.correcciones` funciona sobre `data/vivo`.
  - **En un navegador:** la página se ve bien y la subida funciona con el formato multipart del navegador, enviada desde la página con `fetch`, con el título y la fecha vacíos. El botón de elegir archivo no se pudo usar desde las herramientas.
- **Sin probar:** con el LLM real y con un sitio real. Para esto último basta agregarlo a `config/fuentes.yaml`, pero la página debe tener índices como los nuestros para `vigilar`; `navegar` sirve con cualquier HTML. No se puede correr junto con la cola: comparten el LLM.

## 5. Evaluación, calibración y umbrales

**Dónde quedan los resultados (23 oct):**
- Las salidas de las pruebas **no se suben al repositorio**: están en `.gitignore`. Son las predicciones (`predicciones/`), los umbrales (`umbrales/`) y los reportes de evaluación y calibración (`reportes/evaluacion*.md`, `reportes/calibracion_*.md`).
- Quedan solo en el PC donde se corrieron y se pueden regenerar con los comandos de CLAUDE.md.
- Las cifras que se usan en el informe se copian a esta bitácora.

- **`vigilancia/evaluate.py`:**
  - **Relevancia sin umbral:** AUC-PR, P@R95 y WSS@95.
  - **Relevancia con umbral:** precisión, exhaustividad, especificidad y F1.
  - **Intervalos:** bootstrap por documento (1.000 remuestreos) y McNemar pareado entre enfoques.
  - **Calibración:** ECE con 10 bins.
  - **Áreas y tipo:** F1 micro sobre las áreas y exactitud del tipo.
  - **Ponderación** opcional por peso de inclusión (`--ponderar`).
  - **Umbral:** fijado en dev (`--umbrales`). Sin él se usa el de máximo F1 en los mismos datos, que solo sirve para explorar.
  - **Concordancia y clasificación (4 nov):** κ de Cohen binario con el oro (con el umbral en uso) y F1 macro por área (T1–T6) y por tipo de hallazgo (con `ninguno`), como pide la propuesta en nivel 1. Son tres columnas nuevas al final de la tabla; las anteriores no cambian (comparado con `reportes/evaluacion_dev180_v10.md`, línea por línea). Si el oro tiene documentos de test, no corre sin `--confirmo-test`.
    - Con v3_qwen3 en dev180 (umbral de máximo F1 en los mismos datos): κ 0,52 (A) y 0,74 (B); F1 macro de áreas 0,47; F1 macro de tipo 0,34 (A) y 0,40 (B).
- **`vigilancia/calibracion.py`** (escrito y probado con el piloto):
  1. Ajusta una regresión isotónica del puntaje en dev.
  2. Fija dos puntos de operación: F1 máximo y exhaustividad ≥ 95 %.
  3. Elige t_alto y t_bajo que minimizan el costo C = 10·FN + 1·FP + 3·escalados.
  4. Reporta cómo cambian la tasa de escalamiento y la exhaustividad cuando c_FN / c_H va de 2 a 20.
  5. `aplicar` usa esos umbrales en test sin reajustar.
- **`vigilancia/robustez.py`** (4 nov; propuesta, "Robustez"). Solo calcula a partir de JSONL ya hechos y un oro: isotónica y umbral de máximo F1 en la parte de calibración, sin reajustar en la otra, con P, R, F1 y AUC-PR con IC 95 %, ECE y κ.
  - **Temporal:** CISA hasta 2022 → desde 2023, y lo mismo con la normativa. **Entre fuentes:** cada una de las seis → las demás. **Idioma:** español → inglés y al revés.
  - **Formulación:** F1 por versión de paráfrasis, con media y desviación. Las paráfrasis solo se corren en dev, así que la curva y el umbral salen de validación cruzada de 5 folds, con los mismos folds para todas y solo los documentos comunes.
  - **Pocos positivos:** con menos de 5 relevantes en una parte, la fila lleva un aviso. Sin positivos o sin negativos en la calibración, queda vacía, porque no se puede calibrar. Sin positivos en la evaluación, solo se reporta lo definido.
  - **Probado:** con juguete de resultado conocido (el umbral viene de la calibración, no de la evaluación; cada caso de pocos positivos) y con dev180 (v3_qwen3 y E3). **En dev180, 26 de las 40 filas llevan aviso:** sirve para probar el código, no para leer resultados. Por ejemplo, de CISA hasta 2022 a desde 2023 en A hay 4 y 3 relevantes. Las paráfrasis todavía no están corridas, así que el eje de formulación se probó con otras versiones (v3, v3_qwen3 y v10_qwen3).
- **`vigilancia/resultados.py`** (4 nov): el comando único. Regenera `tablas.md` (nivel 1 con McNemar, segundo punto de operación con exhaustividad ≥ 95 %, PI2 y ablaciones) y las 5 figuras del PLAN en `reportes/resultados/<dev|test>/`, solo a partir de JSONL y oros.
  - **Por defecto solo dev.** Test exige `--incluir-test` y `--oro-test`; usa los umbrales de dev (los de `umbrales/` o, si no existen, calculados en dev en memoria), sin reajustar.
  - Un enfoque sin archivo se salta con un aviso, y también avisa si cubre menos documentos que el oro.
  - En dev, la curva "después de calibrar" de la figura 2 sale de validación cruzada, para no medirla en los datos con que se ajustó.
  - **Probado:** con dev180, ~2 min en CPU, viendo las figuras una por una. Como las ablaciones de Qwen3 aún corren, la figura 4 se probó con copias de las de Qwen2.5 en una carpeta aparte; la figura 5, con `data/simulacion_prueba`. El modo test se probó partiendo dev180 en dos (una mitad hace de "test"), sin tocar test. Las figuras usan la paleta validada de 7 series.
  - **Cambio del 21 nov (SetFit y XLM-R del consenso):**
    - En dev usa `setfit_consenso` y `xlmr_consenso`, la validación cruzada con el oro del consenso. Si aún no están, usa los anteriores (`setfit_humano_claude_lotes`, `xlmr`).
    - En test usa el modelo final (`setfit_consenso_test`, `xlmr_consenso_test`), con el umbral calibrado en su validación cruzada de dev. En las tablas lleva el nombre del de dev.
    - El oro de dev por defecto pasa a ser `oro_dev_consenso`, con el que se congelaron los umbrales del agente; antes era `oro_dev180`.
    - Comprobado: sin los archivos del consenso, `tablas.md` de dev sale idéntico a `reportes/resultados_devcons/dev/tablas.md`.
    - `scripts/evaluar_test.py` le pasa su propia lista de enfoques, así que su bloque de nombres es lo único que hay que editar.
- **`vigilancia/nivel2.py`** (4 nov): la revisión humana y las métricas del nivel 2. Es un formato simple, en plantillas CSV que se abren en Excel (`data/nivel2/`, con instrucciones). No se tocó `anotacion/app.py`, y estas etiquetas no entran a los 600.
  - **`pool`:** lo aceptado o escalado por el agente, el top-k de cada línea base por semana y perfil (E1 y E3, las que cubren todo el corpus) y una muestra al azar. Cada persona califica relevancia por perfil, **proyecto y responsable**, sin ver el origen ni lo que dijo el agente. Unos documentos los anotan todas, para medir el acuerdo. Los documentos que caen en los 600 pueden estar en el pool: se anotan aparte y sin ver al agente.
  - **`fidelidad`:** 100 decisiones (70 % notificaciones y 30 % descartadas), las mismas para dos personas. **No trae documentos de los 600 ni de los 108:** ver lo que dijo el agente sería sugerirle la etiqueta a quien los anota. Hay que reportarlo como una limitación: en la simulación de prueba eran 2 de 24 decisiones.
  - **`consolidar`:** valida las plantillas, mide el acuerdo antes del consenso (κ binario por par) y escribe `pool_consenso.csv`, con la mediana de las notas, y `pool_desacuerdos.csv`, para que las personas los resuelvan.
  - **`metricas`:** exhaustividad frente al pool, precisión de lo aceptado y de lo notificado, páginas por hallazgo relevante, alertas por semana, demora, tasa de escalamiento, exactitud de las decisiones automáticas, de proyecto y de responsable, y fidelidad (fragmentos literales, revisión humana con κ y RAGAS). Proporciones con IC de Wilson. Con varias `--sim` compara los recorridos. Lo que depende de etiquetas que aún no están queda en "—".
  - **Definiciones que van al informe:** la demora es hasta el domingo de la semana simulada. El proyecto acierta si el de la etiqueta está entre los que dijo el agente, o si ninguno de los dos nombra uno; el responsable acierta si es a quien se notificó.
  - **Probado:** las métricas con datos de juguete y cuentas a mano; las plantillas y `consolidar` con filas válidas y con errores, y una devuelta por Excel en Latin-1; todo el flujo por línea de comandos sobre la simulación de prueba, con etiquetas de juguete solo fuera de los 600, en el scratchpad. **Sin probar:** con personas abriendo las plantillas en Excel de verdad.
- **`vigilancia/ragas_fidelidad.py`** (4 nov): la métrica de fidelidad de RAGAS como apoyo a la revisión humana, escrita con el LLM local, porque la librería `ragas` no está en el entorno. El LLM descompone la justificación en afirmaciones sobre el documento y juzga cada una contra el mismo recorte que leyó el agente; fidelidad = apoyadas / afirmaciones.
  - **Desde el 18 nov (método 2):** cada afirmación se clasifica como "documento" o "perfil", y solo las del documento se verifican. Las del perfil se cuentan aparte. Detalle y cifras en "Pruebas de humo con Qwen3 real (18 nov)".
  - **Límite que va al informe:** quien juzga es el mismo modelo que escribió la justificación.
  - **Probado con el LLM falso y con cuentas a mano (4 nov):**
    - Sin afirmaciones, hace una sola llamada y la fidelidad queda vacía.
    - Da un veredicto por afirmación y solo revisa las decisiones de la plantilla.
    - Los documentos de test se saltan sin `--confirmo-test`.
    - Parar y reanudar, también con una línea cortada, da lo mismo.
    - `nivel2 metricas` lo resume junto a la revisión humana.
  - **Con el LLM real:** 5 decisiones el 18 nov.
- **`vigilancia/acuerdo.py`:**
  - Acuerdo entre anotadores: κ binario y ponderado por par, α ordinal y nominal, κ por área y por tipo, y desglose por fuente.
  - Con `--validacion-llm`, compara las etiquetas del LLM con las de una persona.

## 6. Desviaciones frente a la propuesta y el PLAN

| Qué | Propuesta o PLAN | Lo que se hizo | Por qué |
| --- | --- | --- | --- |
| Actos de la CREG | 1.120 | 3.074 | Listados anuales completos del Gestor Normativo |
| Servidor del LLM | vLLM | llama.cpp | 4 GB de VRAM |
| Modelo del agente | Un LLM ≤8B (Qwen2.5-7B) | Además, Qwen3-8B con el razonamiento apagado, comparado en dev con el mismo prompt (v3) | Ver si un modelo más reciente del mismo tamaño mejora; el razonamiento rompe la salida JSON y los logprobs. Razonar en una llamada aparte antes de la nota (`v3_qwen3_razona`, 18 nov) funciona, pero cuesta casi 4 veces más por evaluación y se descartó por costo |
| Plan B por GPU | Kaggle o Colab | Modelo de 3B local | Todo debe correr en el PC del equipo |
| Anotaciones | 600 | 600 humanas + 200 de LLM aparte | Pedido del profesor |
| Prompt del agente | Una llamada | Dos pasos (ficha sin perfil + nota) | Sesgo del perfil observado en el piloto |
| SetFit | Librería setfit, textos completos | Mismo método con sentence-transformers; embeddings congelados; 128 o 256 tokens | No alterar el entorno; 4 GB de VRAM |
| Paráfrasis para elegir el prompt | 5 | 4 más el prompt original, con las notas en dev180 (4 nov; antes se había previsto 3, el plan B del PLAN) | Tiempo de cómputo |
| Línea base ajustada | XLM-R o mDeBERTa | XLM-R (código listo, sin correr) | El tokenizador de mDeBERTa necesita `sentencepiece`, que no está en el entorno |
| RAGAS | La librería | Su métrica de fidelidad, escrita con el LLM local; desde el 18 nov solo verifica lo que la justificación dice del documento | La librería no está en el entorno; se usa solo como apoyo. Lo que la justificación dice del perfil no se puede verificar contra el documento |
| Revisión de fidelidad | 100 decisiones | 100 decisiones fuera de los 600 y de los 108 | Mostrar lo que dijo el agente sería sugerir la etiqueta de esos documentos |
| Consulta bajo demanda | "Recupera el contexto necesario" | Perfil, sin pasajes de ATT&CK | El agente elegido (v3_qwen3) no usa herramientas; se revisa con el resultado de la ablación |

## 7. Respuesta a los comentarios del profesor

| Comentario | Estado |
| --- | --- |
| Acuerdo antes del consenso | ✅ Piloto reportado. Se repite en dev y test |
| Tamaño de los sensibles (~100 da intervalos amplios) | 250 candidatos sobremuestreados. En el piloto, 23 % reales; se completa test hasta 140 si hace falta |
| Papel de OpenAlex | ✅ Estrato propio en la evaluación (75) |
| Calibración del umbral | ✅ Código listo (isotónica en dev, dos puntos de operación); falta correrlo con dev |
| Ablaciones (sin perfil, sin ATT&CK, solo título y resumen, sin ReAct) | Hechas en dev (sección 4); faltan en test |
| Línea base supervisada fuerte y reranker | ✅ SetFit y reranker funcionan; XLM-R con el código listo, sin correr (necesita descarga y GPU) |
| ECE y escalamiento por costo | ✅ ECE en `evaluate.py`; política de costo en `calibracion.py` |

## 8. Pendientes

**Actualizado el 4 nov:** la entrega pasó a diciembre y el orden vigente está en `docs/PLAN.md`, sección "Plan vigente". Se agregaron al plan cosas prometidas en la propuesta que no tenían paso: etiqueta humana de proyecto y responsable (en el pool del nivel 2), registro de correcciones, selección de fuentes y parada en la simulación, RAGAS y demostración de navegación en vivo. También se agregó la vigilancia en vivo (paso 6b): una página local para subir documentos, en la lista blanca, y el agente corriendo periódicamente, para mostrar el funcionamiento de punta a punta. La normativa base se declara como resuelta con enlaces. La lista de abajo es la anterior.

**Código del 4 nov, con la cola del paso 1 corriendo.** Quedó escrito y probado sin el LLM real ni la GPU todo lo de "Código por hacer" del plan vigente: κ y F1 macro en `evaluate`; E2 sin los 108 sensibles; `robustez`; `resultados`; `xlmr`; `consulta`; selección de fuentes y parada en `simulacion`; `correcciones`; `nivel2`; `ragas_fidelidad` y `vivo`. Cada uno tiene su detalle en la sección que le corresponde. Falta correrlos de verdad:
- XLM-R necesita descargar ~1,1 GB y la GPU libre.
- La simulación, RAGAS y la vigilancia en vivo necesitan el LLM, con la cola parada o terminada.
- `nivel2` y las correcciones necesitan a las personas.

- Terminar la anotación de dev (los tres) y luego la de test; consenso del piloto; validación de las 200 etiquetas del LLM (40 documentos).
- Con dev: calibrar y fijar umbrales; SetFit con las etiquetas humanas; elegir prompt (v3, v4, paráfrasis) y SetFit 128 o 256.
- ~~Acortar el contexto de ReAct para que sea viable sobre 600 documentos.~~ Hecho el 4 nov.
- Ablaciones en dev y en test.
- Corrida única en test de todos los enfoques; PI2 sobre los sensibles.
- Robustez (perfil, temporal, entre fuentes, idioma, paráfrasis).
- Simulación de 12 semanas con umbrales de dev; revisión de 100 justificaciones por dos personas.
- XLM-R o mDeBERTa (solo si hay tiempo).
- Análisis de errores e informe.

### Consenso de test (21 nov)

- Llegó completo: 186 filas (100 con desacuerdo binario y 86 solo con duda), todas con nota A, nota B, tipo y áreas válidos y tipo coherente con las notas. Sin rastros de ayuda de IA en las notas.
- 17 notas del consenso quedan fuera del rango de los anotadores (8 en filas de desacuerdo y 9 en filas de duda); en 4 de ellas los dos anotadores habían puesto 4 en A y el consenso deja el documento como no relevante. **Decisión del equipo (Santiago, 21 nov): se respeta el consenso tal cual**, sin la corrección al rango que se aplicó en dev. Se reporta como diferencia de procedimiento entre dev y test.
- Wilson borró 16 notas suyas en la plantilla; no afecta el oro, porque en esos documentos manda el consenso.
- Archivos (no versionados): `anotaciones/consenso_test_entregado.csv` (tal como llegó), `anotaciones/consenso_test.csv` (el que usa el oro) y `anotaciones/consenso_final.csv` (dev, piloto y test juntos: 278 filas).
- Revisión de fidelidad del nivel 2 hecha por Claude (autorizado el 20 nov): fiel 92 % y fragmentos que sustentan 96 % en 100 decisiones (`data/nivel2/fidelidad_claude.csv`). Falta el segundo revisor para el acuerdo.
- **Control de las etiquetas de Claude en test (antes del oro; 21 nov):** `claude_test.csv` (280, los asignados a Shaiel) frente a cada persona en los mismos documentos, κ binario (relevante ≥ 4):
  - frente a Shaiel (280): A 0,29 y B 0,47. Shaiel marca muchos más relevantes (A 80 frente a 18 de Claude; B 57 frente a 22).
  - frente a Santiago (140 en común): A 0,83 y B 0,86.
  - frente a Wilson (140 en común): A 0,53 y B 0,76.
  - Lectura: Claude se parece a los anotadores estrictos y se aleja de Shaiel, la más laxa. Falta compararlo con el oro de test.
- **Segundo revisor de fidelidad (21 nov, decisión de Santiago):** con la autorización del 20 nov, el segundo revisor es otra instancia de Claude (otro modelo, Opus; el primero fue Sonnet), que no ve la revisión del primero (`data/nivel2/fidelidad_claude2.csv`). Se reporta como "dos revisores LLM independientes", con esa limitación. Las decisiones sobre anonimizar y qué documentos internos publicar no eran compromisos: se descartan.

### Oro de test congelado (21 nov)

- `python -m vigilancia.oro_test` con `anotaciones/consenso_test.csv` (consenso tal cual, decisión del 21 nov) → `anotaciones/oro.csv`, 528 documentos: 186 del consenso, 233 por la regla de los anotadores y 109 con un solo anotador (los 108 sensibles dirigidos, de Santiago, y 1 de los que Wilson no tiene). Solo etiquetas humanas.
- Relevantes: en la partición test (420), 35 para A y 45 para B; en los 108 sensibles, 57 y 44; en total, 92 y 89.
- **Sensibles al perfil: 157 (66 en test y 91 en los 108), frente a la meta de 140: se cumple** (80 solo A y 77 solo B).
- Respaldo del oro congelado: `anotaciones/respaldo_2026-11-07/oro_test_congelado_21nov.csv`. No se modifica más.
- **Fidelidad con los dos revisores LLM (21 nov):** revisor 1 (Sonnet) fiel 92 %, fragmentos que sustentan 96 %; revisor 2 (Opus) fiel 92 %, fragmentos 82 %. Acuerdo en `fiel`: κ 0,86 (98 %; los dos dicen fiel en el 91 %). En `fragmentos_sustentan`: κ 0,22 (84 %): el revisor 2 fue más estricto con los fragmentos de trámite (correo, plazo, vigencia) o genéricos. Los 8 no fieles coinciden casi todos: el agente atribuye al documento cosas del perfil (SCADA, IED, relés en avisos de CISA que no los nombran) o contenido de subastas a actos de la CREG que no lo tienen.

### Front de la demo (21 nov)

- `demo/app.py` (Streamlit) reúne la consulta bajo demanda, la vigilancia en vivo, la simulación de 12 semanas y los resultados para el video. Reutiliza los módulos sin cambiarlos y no toca ninguna métrica. Hay 15 enlaces de prueba en `demo/urls_demo.md`; lo esperado lo puso Claude y no es oro. El guion está en `docs/demo_guion.md`.

### Consulta bajo demanda: mejoras para el front (21 nov)

- `consulta.leer_fuente` acepta los bytes y el nombre de un archivo (lo que entrega `st.file_uploader`), además de ruta y enlace: no escribe temporales ni baja nada, y el `doc_id` es el mismo por cualquier camino. Una sola `fecha_consulta` por consulta (antes, una por perfil). `consulta.registrar` escribe el registro (`data/consultas/consultas.jsonl`) para la consola y la app. `demo/app.py` usa las tres, y «Consultas anteriores» agrupa por documento y fecha de consulta.
- **Clase del documento**, en este orden: el dominio del enlace (ahora antes que el texto), la línea «Fuente: … · Fecha:» de la instantánea y de vivo, quién lo expide según el título y las primeras líneas («Acuerdo 2152…», «ACUERDO No. …» o el nombre del Consejo sin el de la Comisión → cno; título «Resolución CREG» o «Circular CREG» → creg) y, como antes, los nombres en los primeros 4.000 caracteres y el id de CISA. `vivo.py` usa la misma función.
- **Sin LLM, sobre el corpus** (clase esperada por la columna `fuente`):
  - Acuerdos del CNO bien clasificados: con solo título y texto, de 89 a 281 de 281; como copia de la instantánea, de 89 a 281; con el enlace original, de 273 a 281 (antes, 8 salían creg porque el texto citaba a la Comisión).
  - CREG con solo título y texto: de 3.048 a 3.074 de 3.074. En la instantánea quedan bien todas las fuentes (antes, 219 errores).
  - Error nuevo: 1 artículo de revista que empieza «Acuerdo N° 47 de marzo de 1966» sale cno.
  - Páginas originales del CNO (`data/raw/cno`) leídas como bytes, como al subirlas en la app: 598 de 598 (antes, 586).
- Probado sin LLM ni GPU: `--solo-prompt` con HTML, PDF y TXT, pruebas unitarias y AppTest de la pestaña Consulta con un agente falso y el registro en una carpeta aparte. La cola no usa `consulta.py`. Detalle en `predicciones/logs_corrida/checkpoint_consulta.md`.
- Pendiente: una opción de `simulacion.notificar` para omitir el párrafo de corrección. No se tocó porque la cola usa ese módulo; la vista previa del correo lo sigue cortando a mano.

### Pool del nivel 2 (21 nov)
- Simulación fija terminada (24/24) a las 11:37. Pool armado con `nivel2 pool --sim data/simulacion_agente data/simulacion --lineas-base e1 e3 --personas claude,claude2`: 230 documentos (122 notificados por algún recorrido, top-3 de E1 y E3 por semana y perfil, 50 al azar), 130 por revisor y 30 en común para el acuerdo.
- 29 documentos del pool tienen etiqueta humana (dev, test o los 108): Claude no los etiqueta (notas = "oro_humano"); su relevancia sale del oro humano. Lista en `data/nivel2/pool_excluir_humanos.txt`.
- Revisores: `pool_claude.csv` (Sonnet) y `pool_claude2.csv` (Opus), independientes, sin ver el origen ni lo que dijo el agente.
- Cola relanzada (PID 26676) para tomar las líneas de SetFit y del reranker; sigue la ReAct de test (185/840).
- Consolidado (21 nov): claude 113 y claude2 115 documentos; en los 27 comunes calificados por los dos, acuerdo binario A 100 % (κ indefinido: ningún relevante en común) y B 96 % (κ 0,78); 1 desacuerdo. claude2 había puesto 13 responsables dobles (B1|B2); se le pidió uno solo. `pool_consenso.csv` = 201 de Claude (mediana) + 29 con la nota del oro humano (sin proyecto ni responsable, que no entran a esas métricas); copia sin los humanos en `pool_consenso_solo_claude.csv`. Relevantes del pool: 25 para A y 35 para B.
- Métricas (`reportes/nivel2.md`, sin RAGAS todavía):
  - Recorrido del agente: exhaustividad A 56 % (14/25), B 23 % (8/35); precisión de lo notificado A 22 %, B 20 %; páginas por hallazgo relevante A 20,1, B 37,8; responsable correcto A 85 % (11/13), B 100 % (8/8).
  - Recorrido fijo (todas las fuentes): exhaustividad A 64 % (16/25), B 74 % (26/35); precisión notificados A 22 %, B 37 %; páginas por hallazgo A 20,6, B 12,7; responsable A 71 %, B 93 %.
  - Lectura: para A los dos recorridos cuestan lo mismo; para B el agente elige mal las fuentes o para antes de tiempo y pierde la mayoría de los relevantes (8 frente a 26). Es un hallazgo a reportar en PI3, no se ajusta nada.
  - Fidelidad (dos revisores Claude, 100 decisiones): fiel 91 % según las dos (κ 0,86); fragmentos que sustentan 81 % (κ 0,22).

## Evaluación única de test (22 nov, 12:52)
Cola terminada el 22 nov a las 08:01 (ReAct test 840, sin ATT&CK 264, XLM-R y SetFit con el consenso, reranker). ReAct fue más rápido de lo estimado: en artículos (arXiv, OpenAlex, revistas) el agente no sigue enlaces y la nota se reutiliza de v3_qwen3 (~20 s); normativa y CISA ~2–3 min. `python scripts/evaluar_test.py` (verificación completa antes), una sola vez, umbrales de dev sin reajustar. Todo en `reportes/test/` (resumen.md lista qué va a cada tabla). Oro md5 7392f9cc…
- **PI1 ponderado (420; 35 relevantes A, 45 B), F1 / AUC-PR:** E1 0,10/0,12 y 0,34/0,26; E2 0,30/0,21 y 0,33/0,27; E3 0,04/0,11 y 0,45/0,38; reranker 0,19/0,12 y 0,35/0,25; SetFit 0,32/0,38 y 0,28/0,29; XLM-R 0,17/0,24 y 0,33/0,37; **agente 0,73/0,79 (A) y 0,55/0,63 (B)**, ECE 0,03–0,04. McNemar (por decisión): en A el agente gana a todos con p < 0,001 salvo SetFit (p 0,12); en B gana a E1, E2, reranker y XLM-R (p ≤ 0,006) pero no a E3 (p 0,75) ni a SetFit (p 0,32). [Corregido el 28 nov.] En A el agente sale mejor que en dev (AUC-PR 0,49): pocos positivos, IC anchos.
- **PI2:** 66 sensibles de test: agente 68 % por decisión (92 % por orden), SetFit 47 %, E1 42 %. Con los 108 dirigidos (157): agente 69 % (92 %), SetFit 60 %, E1 44 %, sin perfil 15 %.
- **Ablaciones (F1 / AUC-PR):** sin perfil 0,45/0,62 (A) y 0,35/0,31 (B); título y resumen 0,57/0,70 y 0,57/0,62; con ReAct 0,49/0,59 y 0,56/0,67 (1,5 páginas por documento). PI2: sin perfil 14 %, título y resumen 64 %, ReAct 67 %. Sin ATT&CK (CISA y T4, 132): AUC-PR A 0,93 frente a 0,91 con ATT&CK; en B casi no hay relevantes. Lectura: el perfil es lo que más aporta; ReAct no mejora a la versión sin herramientas (en A empeora el F1) y ATT&CK no aporta.
- **Calibración y escalamiento (costos de dev):** ECE A 0,05→0,05, B 0,07→0,02; escalado 6 % (A) y 10 % (B); exhaustividad 86 % y 87 %; precisión de lo aceptado 0,68 y 0,86.
- **Robustez:** muchas partes con < 5 relevantes (avisos en el reporte). Notable: normativa ≤2022 → ≥2023 estable (F1 0,88 A, 0,93 B); en B, calibrar en español y evaluar en inglés falla (6 relevantes en inglés).
- **Control:** etiquetas de Claude frente al oro de test (280): κ 0,87 (A) y 0,85 (B).
- **RAGAS (22 nov, apoyo):** 100 decisiones de la revisión de fidelidad (el PC se apagó a las 89; se reanudó). Afirmaciones del documento apoyadas por él: 82 % en promedio; 70 % con todas apoyadas; 3,2 afirmaciones por decisión sobre el perfil, sin verificar. Donde los dos revisores coinciden: RAGAS 85 % en las fieles y 52 % en las no fieles (separa en la dirección correcta). `reportes/nivel2.md` actualizado. Cola terminada a las 14:31; nada vivo.

### Prueba de la demo con el LLM real (22 nov)
- `consulta` por consola con las copias locales de `demo/urls_demo.csv` (A / B, decisión): RTU Schneider icsa-26-169-04 5 aceptar / 3 descartar; Subs-BOM arxiv:2503.19638 5 aceptar / 3 descartar; CNO 2152 2 descartar / 5 aceptar; CREG 101-107 2 escalar / 5 aceptar; CREG 101-113 2 escalar / 5 aceptar; Circular 0309 4 aceptar (A2) / 5 aceptar; Nordex NC2 2 / 3 (se esperaba B alto: falla, T4 es secundaria para B); pronóstico eólico openalex 3 / 3 (se esperaba B 4: falla). ~1 min por perfil.
- Front (`streamlit run demo/app.py`): consulta del RTU de Schneider desde la página con la copia local (118 s): A aceptar 5, B descartar 3 y el aviso de cambio de decisión (PI2). Pestañas Resultados (ya con test), Simulación y Vigilancia en vivo cargan sin errores. Pares recomendados para el video: RTU Schneider (A) frente a CNO 2152 (B); Subs-BOM (A) frente a CREG 101-107 (B).

### Análisis de errores en test (25 nov)
`scripts/errores_test.py` (semilla 20261016) → `reportes/test/errores_test.md` y `.csv`. Con t_f1 = 0,40 sobre la curva isotónica de dev hay 59 errores en los 420 (A: 8 FN, 18 FP; B: 10 FN, 23 FP); se tomaron 50, proporcionales por perfil, tipo de error y fuente, con una causa cada uno (el oro no se tocó). Causas: investigación sobrestimada 11 (9 de arXiv), normativa sobrestimada 9 (todos FP de B), CISA con equipo mal clasificado 7 (5 FP de A), norma aplicable subestimada 7, umbral que acepta notas 3 6 (todos FP de A; t_f1 de A equivale a p_relevante ≥ 0,02), etiqueta dudosa 4 (8 %, todos en B), perfil confundido 3, documento aplicable subestimado 3. Frente a dev: se repiten la normativa sobrestimada en B y los acuerdos del CNO subestimados en A; en CISA el error cambia de dirección (en test mete equipos genéricos o de otro sector como de redes eléctricas).

### Entrega final: lineamientos del curso (25 nov)
Lineamientos en `docs/lineamientos_entrega.md`. Decisión: el sistema es el repo; notebooks delgados (`notebooks/01`–`05`) ejecutados desde las predicciones congeladas. Docstrings Google en todo el código, verificadas con `scripts/verificar_solo_docstrings.py` contra el respaldo `.respaldo_docstrings_25nov/` (solo cambia documentación). Artículo en LaTeX ACM (`articulo/`), requirements/environment, README y paquete de datos (`scripts/empaquetar_datos.py`).

### Notebooks, entorno y reproducibilidad (28 nov)
- `notebooks/01`–`05` ejecutados sin errores con el entorno actual (~12 min en total, sin GPU ni LLM). 04 reproduce idénticos los 11 reportes de `reportes/test/`; 05 reproduce `reportes/nivel2.md`; 01 reproduce la muestra (md5 53e2ea53…) y el oro de test (md5 7392f9cc…).
- El entorno NLP se actualizó el 25 nov (numpy 2.4.6, pandas 3.1.1, matplotlib 3.11.2), después de todas las corridas (hechas con numpy 1.26.2, pandas 2.2.3, matplotlib 3.8.1; `requirements.txt` fija estas). Efectos: E2 reentrenado difiere hasta 0,039 por empates en el corte de 200.000 términos del TF-IDF (AUC-PR de dev 0,187→0,184 en A y 0,252→0,255 en B); las figuras cambian unos píxeles; `vigilancia/instantanea.py` necesitó un arreglo de una línea (resumen vacío como NaN), con el que la instantánea sale idéntica.
- PI3 en B: 26 de los 35 relevantes de B en el pool son acuerdos del CNO; el recorrido del agente sacó el CNO del plan de B desde la segunda semana y no encontró ninguno, el fijo encontró 17. Es la explicación de la exhaustividad de 23 % frente a 74 %.
- McNemar en B corregido (ver evaluación de test). README, requirements.txt, environment.yml, DATA_LICENSES.md y `scripts/empaquetar_datos.py` (zip estimado ~197 MB) listos. Artículo en `articulo/` (acmart, ~15 páginas de cuerpo).
