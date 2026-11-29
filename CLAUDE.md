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
- [docs/bitacora_informe.md](docs/bitacora_informe.md): cifras, decisiones y desviaciones para el informe final. **Actualízala con cada avance.**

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
| **E2** | TF-IDF + regresión logística entrenada con etiquetas débiles, un modelo por perfil | Hecho: [vigilancia/e2_tfidf.py](vigilancia/e2_tfidf.py). Desde el 4 nov sin los 108 sensibles ni dev_llm: `predicciones/e2_sin_sensibles.jsonl` |
| **E3** | Similitud semántica con `intfloat/multilingual-e5-base` entre el documento y la descripción de cada área | Hecho: [vigilancia/e3_semantico.py](vigilancia/e3_semantico.py) |
| **E4** | El agente: LLM local ≤8B con herramientas y regla de decisión | Elegido en dev: **agente v3 con Qwen3-8B** (`v3_qwen3`, 25 oct) (ficha sin perfil + nota por perfil; [vigilancia/agente.py](vigilancia/agente.py), `config/agente.yaml`). Con herramientas (ReAct): [vigilancia/react.py](vigilancia/react.py). Ablaciones (`v3_qwen3_sin_perfil`, `v3_qwen3_titulo_resumen`, ReAct con `v3_qwen3` y `v3_qwen3_sin_attack`) corridas en dev180 el 5 nov; paráfrasis (`v3_qwen3_p1` a `p4`) en la cola de `scripts/corrida/` (bitácora, sección 4). `v3_qwen3_razona` (Qwen3 piensa antes de la nota) se preparó el 18 nov y se descartó por costo: **se congela `v3_qwen3`** |

El profesor también pidió dos cosas: una línea base supervisada fuerte (SetFit o XLM-R) con un reranker, y ablaciones. SetFit y el reranker están corridos; XLM-R ([vigilancia/xlmr.py](vigilancia/xlmr.py)) corrido el 18 nov con el oro provisional de dev (`predicciones/xlmr.jsonl`, ~25 min en GPU); se reentrena con el oro del consenso.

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
| `config/fuentes.yaml` | Registro de fuentes en lista blanca de la vigilancia en vivo (`vigilancia.vivo`) |
| `vigilancia/` | Paquete principal: `build_corpus`, `perfiles`, `prediccion` (formato JSONL), `sampling`, `muestra_extra`, `muestra_relevantes` (lotes nivelados de Claude y su partición `entrenamiento` / `dev_llm`), `acuerdo` (κ/α), `evaluate` (métricas de nivel 1), `robustez` (temporal, entre fuentes, idioma y formulación), `resultados` (comando único: tablas y las 5 figuras) |
| `vigilancia/` (enfoques) | `e1_lexico`, `e2_tfidf`, `e3_semantico`, `setfit_base` (--max-tokens 128/256), `xlmr` (mismos folds que SetFit), `reranker`, `calibracion` (isotónica, umbrales, escalamiento por costo), `simulacion` (nivel 2; `--recorrido fijo` o `agente`), `agente` (E4 sin herramientas = ablación sin ReAct; versiones del prompt en `config/agente.yaml`), `react` (E4 con herramientas) |
| `vigilancia/` (agente) | `servidor_llm` (llama-server), `herramientas` (listar_indice, buscar, leer_documento, seguir_enlace, recuperar_contexto con ATT&CK, registrar_hallazgo; lista blanca y presupuesto de páginas), `instantanea` (sitio local para el nivel 2), `fewshot` (ejemplos de v9 y v9_qwen3: vecinos e5 en un banco etiquetado por Claude, la extra en v9 y la extra + los lotes de entrenamiento en v9_qwen3; nunca dev, test ni dev_llm), `consulta` (bajo demanda con un archivo o un enlace), `vivo` (vigilancia en vivo: página local, agente periódico y navegación) |
| `vigilancia/` (nivel 2) | `correcciones` (una persona confirma o corrige cada notificación), `nivel2` (plantillas del pool y de fidelidad, consolidación y métricas), `ragas_fidelidad` (RAGAS con el LLM local, como apoyo) |
| `reportes/` | Reportes de acuerdo entre anotadores (`python -m vigilancia.acuerdo`). Los de evaluación, calibración, robustez, resultados y nivel 2 (`evaluacion*.md`, `calibracion_*.md`, `robustez*.md`, `resultados*/`, `nivel2*.md`) no se versionan |
| `anotacion/app.py` | App de anotación en Streamlit |
| `anotaciones/` | `asignacion.csv` (qué documento anota cada quien) y `<anotador>.csv` con las etiquetas, que no se versionan |
| `scripts/descarga/` | Descarga de las fuentes ([README](scripts/descarga/README.md)) |
| `scripts/corrida/` | Corridas largas por tardes y noches, con parada y reanudación: `cola.txt`, `lanzar.ps1`, `parar.ps1`, `estado.ps1` y `comun.ps1`. Logs en `predicciones/logs_corrida/`, que no se versiona |
| `data/` | Datos, que **no se versionan** salvo la muestra (`data/muestra.csv` y `data/muestra.parquet` con los textos), para que los anotadores solo clonen ([ANOTAR.md](ANOTAR.md)). Salidas: `simulacion/`, `simulacion_agente/`, `consultas/`, `nivel2/` (plantillas y etiquetas del nivel 2, que no entran a los 600) y `vivo/` |
| `predicciones/`, `umbrales/` | Resultados de las pruebas: JSONL de cada enfoque y umbrales calibrados. **No se versionan** (están en `.gitignore`, 23 oct): quedan solo en el PC que los corrió; las cifras que importan se copian a `docs/bitacora_informe.md` |

## 4. Cómo correr

Todo con el entorno conda **`NLP`** (Python 3.11, torch con CUDA). **No crear venv nuevos.** El Python base de Anaconda trae un pyarrow viejo que no lee los parquet; si aparece el error "Repetition level histogram size mismatch", es que no se activó `NLP`.

```
conda activate NLP
python -m vigilancia.build_corpus      # data/*.csv -> data/corpus.parquet (17.509 docs)
python -m vigilancia.e1_lexico         # -> predicciones/e1.jsonl (+ .areas.parquet)
python -m vigilancia.e3_semantico      # -> predicciones/e3.jsonl (GPU, ~85 pasajes/s)
python -m vigilancia.sampling          # -> data/muestra.csv, data/muestra.parquet, anotaciones/asignacion.csv
streamlit run anotacion/app.py -- --anotador <shaiel|santiago|wilson>
python -m vigilancia.servidor_llm      # LLM local en http://127.0.0.1:8080 (config/llm.yaml; por defecto Qwen2.5-7B)
python -m vigilancia.servidor_llm --modelo qwen3-8b   # Qwen3-8B, razonamiento apagado (para la versión v3_qwen3)
python -m vigilancia.e2_tfidf          # -> predicciones/e2_sin_sensibles.jsonl (~1 min en CPU; test solo con --confirmo-test)
python -m vigilancia.setfit_base       # -> predicciones/setfit.jsonl: solo dev; test y los 108 sensibles con --confirmo-test (GPU libre: apagar antes el LLM)
python -m vigilancia.reranker          # -> predicciones/reranker.jsonl: la muestra de 600 y los 108 sensibles; no recalcula lo que ya está (GPU libre)
python -m vigilancia.agente --piloto 60 [--version v3]       # E4 sin herramientas -> predicciones/e4_<v>.jsonl
python -m vigilancia.instantanea       # -> data/instantanea/ (sitio estático para el nivel 2)
python -m http.server 8090 --directory data/instantanea --bind 127.0.0.1   # servidor de la instantánea
python -m vigilancia.react --ids predicciones/ids_dev140.txt --version v3 --reusar v3   # E4 con ReAct (los dos servidores)
python -m vigilancia.agente --ids predicciones/ids_dev140.txt --version v3_sin_perfil --reusar v3   # una ablación
python -m vigilancia.fewshot --banco extra   # vecinos de v9, banco de 200 (GPU, con el LLM apagado) -> predicciones/vecinos_fewshot.json
python -m vigilancia.agente --ids predicciones/ids_dev140.txt --version v9 --reusar v3   # v9: v3 + ejemplos por perfil
python -m vigilancia.agente --ids predicciones/ids_dev140.txt --version v3_qwen3   # v3 con Qwen3-8B (sin --reusar: todo se recalcula)
python -m vigilancia.evaluate --pred predicciones/e1.jsonl predicciones/e4_v3.jsonl --oro mayoria --bloque piloto
```

**Resultados y robustez (4 nov).** Solo leen JSONL ya hechos y oros, sin LLM ni GPU. Por defecto, solo dev; **todo uso con test exige un argumento explícito** (`--confirmo-test` o, en `resultados`, `--incluir-test` y `--oro-test`).

```
python -m vigilancia.resultados        # dev180 -> reportes/resultados/dev/: tablas.md y las 5 figuras (~2 min)
python -m vigilancia.resultados --incluir-test --oro-test anotaciones/oro.csv --ponderar   # solo al final (PLAN, paso 8)
python -m vigilancia.robustez --pred predicciones/e4_v3_qwen3.jsonl predicciones/e3.jsonl --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/robustez_dev180.md
python -m vigilancia.robustez --parafrasis predicciones/e4_v3_qwen3.jsonl predicciones/e4_v3_qwen3_p1.jsonl predicciones/e4_v3_qwen3_p2.jsonl predicciones/e4_v3_qwen3_p3.jsonl predicciones/e4_v3_qwen3_p4.jsonl --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/robustez_parafrasis.md
```

**XLM-R (4 nov), con la configuración de SetFit.** Solo lee el modelo del caché. Para traerlo (~1,1 GB): `hf download FacebookAI/xlm-roberta-base config.json model.safetensors tokenizer.json tokenizer_config.json sentencepiece.bpe.model special_tokens_map.json`. Sin descargar: `--modelo intfloat/multilingual-e5-base`, de la misma arquitectura. Necesita la GPU libre; ~20–40 min, estimado.

```
python -m vigilancia.xlmr --oro predicciones/oro_dev_santiago.csv --folds 5 --n-debiles 0 --peso-humano 1 --claude --dev-llm --max-tokens 256 --lote 8 --checkpointing --out predicciones/xlmr.jsonl
```

**Consulta bajo demanda (4 nov).** Un archivo o un enlace, sin explorar nada más; las seis salidas en pantalla y en `data/consultas/consultas.jsonl`. Necesita el LLM, salvo con `--solo-prompt`.

```
python -m vigilancia.consulta documento.pdf https://ejemplo.org/aviso.html --perfiles A,B   # PDF, HTML, TXT o enlace; --tipo creg|cno|cisa|externo
python -m vigilancia.consulta documento.pdf --solo-prompt
```

**Nivel 2 (4 nov).** La simulación tiene dos recorridos, cada uno en su carpeta. La revisión humana va en plantillas CSV de `data/nivel2/`, que no tocan la app de anotación; en `data/nivel2/instrucciones.md` está cómo llenarlas. Las plantillas nunca se reescriben. Las de fidelidad no traen documentos de los 600 ni de los 108, porque mostrar lo que dijo el agente sería sugerir la etiqueta.

```
python -m vigilancia.simulacion --recorrido agente --version v3_qwen3 --desde 2026-07-06 --semanas 12   # -> data/simulacion_agente/; el LLM elige fuentes y cuándo parar
python -m vigilancia.simulacion --version v3_qwen3 --desde 2026-07-06 --semanas 12                      # -> data/simulacion/; todas las fuentes, en orden (comparación)
python -m vigilancia.correcciones pendientes --dir data/simulacion_agente
python -m vigilancia.correcciones registrar --dir data/simulacion_agente --semana 2026-S28 --perfil A --doc <doc_id> --persona santiago --confirma   # o --decision, --proyecto, --responsable
python -m vigilancia.correcciones resumen --dir data/simulacion_agente
python -m vigilancia.nivel2 pool --sim data/simulacion_agente data/simulacion --lineas-base predicciones/e1.jsonl predicciones/e3.jsonl   # plantillas pool_<persona>.csv
python -m vigilancia.nivel2 fidelidad --sim data/simulacion_agente --personas santiago,shaiel                                             # 100 decisiones, para dos personas
python -m vigilancia.nivel2 consolidar                                                                                                    # acuerdo y pool_consenso.csv
python -m vigilancia.ragas_fidelidad --sim data/simulacion_agente --plantilla data/nivel2/fidelidad_santiago.csv                          # apoyo; necesita el LLM
python -m vigilancia.nivel2 metricas --sim data/simulacion_agente data/simulacion --out reportes/nivel2.md
```

**Vigilancia en vivo (4 nov; plan vigente, paso 6b).** Una demostración, sin evaluación cuantitativa: subir un documento, detectarlo, evaluarlo y notificar. El servidor solo escucha en 127.0.0.1, y la lista blanca (`config/fuentes.yaml`) se aplica en el código. Necesita el LLM, así que no se corre junto con la cola.

```
python -m vigilancia.vivo servidor     # http://127.0.0.1:8091/, con el formulario para subir documentos
python -m vigilancia.vivo vigilar --intervalo 300 --presupuesto 20   # cada 5 min, solo lo nuevo; correos en data/vivo/buzon/
python -m vigilancia.vivo navegar --perfil A --pasos 6               # el LLM recorre el sitio paso a paso
python -m vigilancia.correcciones pendientes --dir data/vivo
```

**Dev auxiliar (`dev_llm`) y v9_qwen3 (25 oct), en este orden.** `ids_dev180` = los 140 de dev con etiqueta humana + 40 de dev etiquetados por Claude (`oro_dev180.csv`); `ids_dev_llm` = los 155 del dev auxiliar, fuera de la muestra (`oro_dev_llm.csv`, etiquetas de Claude). Los dos primeros usan la GPU: el LLM apagado.

```
python -m vigilancia.fewshot --ids predicciones/ids_dev180.txt predicciones/ids_dev_llm.txt   # vecinos de v9_qwen3 -> predicciones/vecinos_fewshot_entrenamiento.json (~1 min)
python -m vigilancia.setfit_base --oro predicciones/oro_dev_santiago.csv --folds 5 --n-debiles 0 --peso-humano 1 --iteraciones 20 --max-tokens 256 --lote 8 --checkpointing --claude --dev-llm --out predicciones/setfit_humano_claude_lotes.jsonl   # ~4-5 h; mismos folds que setfit_humano_claude
python -m vigilancia.servidor_llm --modelo qwen3-8b   # en otra consola; queda arriba hasta el final
python -m vigilancia.agente --ids predicciones/ids_dev_llm.txt --version v3_qwen3   # ~4 h
python -m vigilancia.agente --ids predicciones/ids_dev180.txt --version v3_qwen3    # solo los 40 que faltan, ~1 h
python -m vigilancia.agente --ids predicciones/ids_dev_llm.txt --version v9_qwen3 --reusar v3_qwen3   # copia las fichas, ~4 h
python -m vigilancia.agente --ids predicciones/ids_dev180.txt --version v9_qwen3 --reusar v3_qwen3    # ~5 h
python -m vigilancia.evaluate --pred predicciones/e1.jsonl predicciones/e3.jsonl predicciones/setfit_humano_claude_lotes.jsonl predicciones/e4_v3_qwen3.jsonl predicciones/e4_v9_qwen3.jsonl --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/evaluacion_dev180.md
python -m vigilancia.evaluate --pred predicciones/e1.jsonl predicciones/e3.jsonl predicciones/setfit_humano_claude_lotes.jsonl predicciones/e4_v3_qwen3.jsonl predicciones/e4_v9_qwen3.jsonl --oro predicciones/oro_dev_llm.csv --out reportes/evaluacion_dev_llm.md
```

En `oro_dev180`, SetFit solo tiene los 140 de su validación cruzada (n = 140); los 40 de Claude no los predice. Con `--ids`, el agente lee de `data/corpus.parquet` los documentos que no están en la muestra; los de la muestra siguen saliendo de ella (sus prompts no cambian).

**v10_qwen3 (3 nov; corrida el 4 nov, no supera a v3_qwen3: AUC-PR A 0,39 frente a 0,46 en dev180, cifras en la bitácora).** Parte de v3_qwen3 y ataca los errores de dev, sobre todo en A: avisos de CISA de equipos de redes (teleprotección, multiplexores, switches de subestación) tratados como automatización genérica; acuerdos del CNO de operación del SIN subestimados; artículos de métodos generales y actos administrativos de la CREG sobrestimados; notas esperadas empatadas en 3,0. Tres cambios, todos reglas generales (guía v2 y perfiles, sin documentos de dev):

1. **Ficha** (sigue sin perfil): `ambito` (de qué parte del sector, o de otra industria, es el equipo o el tema), `caracter` en normativa (técnico-operativo, regulatorio-económico o administrativo), `aplicacion` en investigación (aplicable, lejos de aplicarse o escala pequeña) y, en CISA, `producto`, con el fabricante y los sectores de la columna `metadatos` del corpus como datos.
2. **Nota**: después de la ficha, una guía breve por perfil (`guia_ficha`), con la misma estructura para A y B. La regla de avisos va por ámbito de uso del equipo, no por fabricante.
3. **Desempate**: en el mismo JSON, después de `relevancia`, `seguimiento` (true/false). Con p_sí de sus logprobs, `score = nota esperada + 0,5·(p_sí − 0,5)` y `p_relevante = 0,875·(P(4) + P(5)) + 0,125·p_sí`.

No copia nada de v3_qwen3: todo se recalcula. Son unas 10 h con el LLM arriba (~47 s por nota y ~14 s por ficha):

```
python -m vigilancia.servidor_llm --modelo qwen3-8b   # en otra consola; queda arriba hasta el final
python -m vigilancia.agente --ids predicciones/ids_dev_llm.txt --version v10_qwen3   # ~4,5 h
python -m vigilancia.agente --ids predicciones/ids_dev180.txt --version v10_qwen3    # ~5,5 h
python -m vigilancia.evaluate --pred predicciones/e4_v3_qwen3.jsonl predicciones/e4_v10_qwen3.jsonl --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/evaluacion_dev180_v10.md
python -m vigilancia.evaluate --pred predicciones/e4_v3_qwen3.jsonl predicciones/e4_v10_qwen3.jsonl --oro predicciones/oro_dev_llm.csv --out reportes/evaluacion_dev_llm_v10.md
```

**v3_qwen3_razona (18 nov; preparada y descartada por costo: no se corre en dev180 y se congela v3_qwen3).** Igual a v3_qwen3, pero Qwen3 piensa antes de la nota: no se le dan reglas nuevas, solo tiempo para pensar (`razonar` en `config/agente.yaml`; detalle en la bitácora, sección 4).

1. **Ficha:** la de v3_qwen3, copiada con `--reusar v3_qwen3`.
2. **Paso 2a:** una llamada con el pensamiento encendido solo en ella (`enable_thinking: true`, que manda sobre el `--reasoning off` del servidor), con el contexto de la nota, que pide un análisis breve en texto libre. El pensamiento tiene un tope de 384 tokens (`thinking_budget_tokens`).
3. **Paso 2b:** la nota de v3_qwen3 sin cambios, con el análisis como dato antes de la respuesta. `score` y `p_relevante` se calculan igual.

El servidor es el mismo de v3_qwen3. `razonar` está en `agente.PARAMETROS_NOTA`: `--reusar` copia las fichas y ninguna nota. En la prueba de humo (4 evaluaciones) tardó ~170 s por evaluación, frente a ~45 s de v3_qwen3: unas 15–17 h para dev180. Por eso no se corre (decisión del usuario, 18 nov) y su línea de la cola quedó comentada. El código queda, sin efecto en las demás versiones. Solo como registro, así se correría:

```
python -m vigilancia.servidor_llm --modelo qwen3-8b   # en otra consola
python -m vigilancia.agente --ids predicciones/ids_dev180.txt --version v3_qwen3_razona --reusar v3_qwen3
python -m vigilancia.evaluate --pred predicciones/e4_v3_qwen3.jsonl predicciones/e4_v3_qwen3_razona.jsonl --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/evaluacion_dev180_razona.md
```

**Corridas largas (4 nov): por tardes y noches, con parada y reanudación.** El PC se lo lleva Santiago, así que se corre con la cola de `scripts/corrida/`, en PowerShell o en Git Bash:

```
powershell -ExecutionPolicy Bypass -File scripts/corrida/lanzar.ps1   # arranca la cola, oculta y separada de la app; si ya hay una viva, no lanza nada
powershell -ExecutionPolicy Bypass -File scripts/corrida/estado.ps1   # una línea por tarea (hecho o pendiente), procesos vivos y duplicados
powershell -ExecutionPolicy Bypass -File scripts/corrida/parar.ps1    # termina tras la evaluación en curso, apaga todo y da el avance; -Tope 30 si hay prisa
```

- **Cola:** `scripts/corrida/cola.txt`, una línea por comando: `modelo | instantanea (si/no) | comando`. Están activas las ablaciones en dev180 (sin perfil, título y resumen, ReAct y ReAct sin ATT&CK; terminadas el 5 nov), las paráfrasis (`v3_qwen3_p1` a `p4`). La de `v3_qwen3_razona` quedó comentada: descartada por costo (18 nov). **Las líneas de test están comentadas y solo se activan con el visto bueno del usuario.**
- **Lanzar:** salta lo terminado, levanta el modelo y la instantánea que pida cada línea y reintenta hasta 3 veces lo que quede pendiente. Log en `predicciones/logs_corrida/`: `cadena.log` y uno por tarea.
- **Parar:** crea `predicciones/.parar`, y `agente`, `react` y `simulacion` terminan limpio entre evaluación y evaluación (código de salida 3). `lanzar.ps1` borra ese archivo; para correr a mano antes de lanzar, hay que borrarlo.
- **Reanudar:** es volver a lanzar. Cada línea se baja a disco al escribirla, y una línea cortada por un apagón se quita con un aviso y se repite esa evaluación.
- **En Windows matar al padre no mata a los hijos.** No detener la cadena con TaskStop ni cerrando ventanas: usar `parar.ps1`, que mata por CommandLine (nunca `com.docker.llama-server.exe`) y confirma que no queda nada vivo.
- **Mientras corre la cola, no lanzar a mano `python -m vigilancia.agente`, `react` ni `simulacion`** (con `--pendientes` sí): la cadena lo toma por otro trabajo y se detiene al pasar a su siguiente línea. Tampoco cambiar lo que importan esos módulos: cada tarea vuelve a importar el código al arrancar.
- `--pendientes`, en `agente`, `react` y `simulacion`, solo cuenta lo que falta, sin escribir nada ni llamar al LLM.
- **Sin LLM, con la GPU libre (21 nov):** `xlmr`, `setfit_base` y `reranker` también tienen `--pendientes`, paran con `predicciones/.parar` (código 3) y reanudan donde iban (los dos primeros por perfil y fold; el reranker por documento). Van en la cola con el modelo `ninguno`, que apaga el LLM. Las líneas de SetFit y del reranker están en `docs/plan_entrega_29nov.md`, §4.3.

Al terminar el paso 1, las ablaciones se evalúan así:

```
python -m vigilancia.evaluate --pred predicciones/e4_v3_qwen3.jsonl predicciones/e4_v3_qwen3_sin_perfil.jsonl predicciones/e4_v3_qwen3_titulo_resumen.jsonl predicciones/e4react_v3_qwen3.jsonl predicciones/e4react_v3_qwen3_sin_attack.jsonl --oro predicciones/oro_dev180.csv --ids predicciones/ids_dev180.txt --out reportes/evaluacion_dev180_ablaciones.md
```

El servidor del LLM necesita `models/` (Qwen2.5-7B-Instruct Q4_K_M y, como opción, Qwen3-8B Q4_K_M, ambos de los repositorios oficiales de Qwen) y `tools/llama.cpp/` (build b11476, CUDA 13.4, con SHA-256 verificado contra GitHub). Ninguna de las dos carpetas se versiona.

**Modelo por versión**: cada versión de `config/agente.yaml` dice con qué modelo corre (`modelo`, clave de `config/llm.yaml`; todas hasta v9 son `qwen2.5-7b`; `v3_qwen3`, `v9_qwen3`, `v10_qwen3` y las que parten de `v3_qwen3`, como `v3_qwen3_razona`, son `qwen3-8b`). El agente verifica que el servidor sirva ese modelo antes de llamarlo y no copia (`--reusar`) entre modelos, así que las salidas de dos modelos no se mezclan.

El muestreo es reproducible: con el mismo corpus, `data/muestra.csv` tiene md5 `53e2ea531e5b88cccd84a3e438c843a6`. Si cambia, algo cambió en el corpus, E1, E3 o la configuración. **No regenerar la muestra** después de que empiece la anotación.

**Formato de predicción común**: un JSONL por enfoque con `doc_id`, `perfil`, `score`, `p_relevante`, `areas`, `proyectos`, `tipo`, `decision`, `fragmentos`, `paginas_visitadas`. Se escribe con `vigilancia/prediccion.py`, y lo que un enfoque no produce queda vacío.

## 5. Restricciones y acuerdos

- **LLM**: de pesos abiertos, **≤8B parámetros**, corriendo **en el PC del usuario como servidor de API local**. Nada de APIs externas, Kaggle ni Colab. El hardware es una RTX 3050 Ti de 4 GB de VRAM, 16 GB de RAM y un Ryzen 7 5800H. vLLM no cabe, así que el plan es **llama.cpp (`llama-server`) con Qwen2.5-7B-Instruct Q4_K_M**, con salida JSON por esquema y logprobs de los tokens 1–5. El modelo de 3B queda de respaldo. Esto es una desviación del PLAN, que decía vLLM, y se reporta en el informe.
  - **Opción (24 oct): Qwen3-8B Q4_K_M** (`Qwen/Qwen3-8B-GGUF`, Apache 2.0, SHA-256 verificado; `models/qwen3-8b/`). Se elige con `--modelo qwen3-8b` y va con el **razonamiento apagado** (`--reasoning off` en el servidor y `enable_thinking: false` en cada llamada), para que la salida sea solo el JSON y la nota salga de los logprobs como con Qwen2.5. 20 de 36 capas en la GPU (~3,7 de 4 GB). Única excepción: el paso 2a de `v3_qwen3_razona` (18 nov; descartada por costo) lo enciende solo en esa llamada (`enable_thinking: true`, con un tope de tokens de pensamiento), en el mismo servidor.
- **Git**: no hacer commits, tags ni push salvo que el usuario lo pida explícitamente. Se dejan los cambios listos y se sugieren los comandos.
- **Anotación humana**: un LLM no debe poner ni sugerir etiquetas de los 600. El agente evaluado es un LLM, así que eso contaminaría la evaluación. Sí puede preparar la guía, la app y los análisis de acuerdo.
  - **Excepciones aprobadas:** los 40 de dev sin etiqueta humana (`anotaciones/claude_dev.csv`, 25 oct, autorizado por Santiago) y, con aval del docente (18 nov), los 280 de test asignados a Shaiel, que no pudo anotarlos (`anotaciones/claude_test.csv`, anotador `claude`). El 19 nov Shaiel entregó su test, así que esas etiquetas quedan solo como comparación y no entran al oro. Van siempre en archivos aparte, nunca en el CSV de una persona, y se reportan como etiquetas de LLM. Test se reporta también solo con etiquetas humanas, como control. Wilson no debe abrir `claude_test.csv` antes de terminar su parte de test.
  - **Nivel 2 con ayuda de IA (autorizado el 20 nov):** la revisión del pool y de fidelidad se hace completa, como en la propuesta, y Claude puede llenar las plantillas en archivos propios (`data/nivel2/*_claude.csv`, persona `claude`). Se reporta así en el informe. No toca los 600 de nivel 1.

**Plan de cierre (entrega el 29 nov 2026): [docs/plan_entrega_29nov.md](docs/plan_entrega_29nov.md).** Léelo al retomar.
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
- Guía de anotación v2 (sección 8 de la guía: qué cambió y por qué), confirmada por los tres el 20 oct.
- Muestra extra de 200 etiquetada por Claude: 18 relevantes para A y 16 para B.
- E2 (TF-IDF con etiquetas débiles de metadatos), `evaluate.py` y SetFit (escrito, sin probar: necesita la GPU libre).
- LLM local (Qwen2.5-7B Q4_K_M en llama.cpp, ~25 s por evaluación). Agente sin herramientas v1–v4 probado en el piloto: v1 y v2 sobrestiman (16–18 relevantes frente a 4 humanos en 19 documentos); v3 separa una "ficha" del documento sin perfil y mejora el acuerdo. Con 19 documentos no alcanza para elegir: la elección del prompt se hace en dev.
- Instantánea local (data/instantanea, 139 MB) con enlaces entre normas citadas, herramientas y ciclo ReAct (escrito, sin probar).

Siguiente, en orden:

1. Consenso del piloto (`reportes/desacuerdos_piloto.csv`), lo deciden las personas; guía v2 ya confirmada.
2. Santiago anota los 40 de validación de la muestra extra (ver `vigilancia/muestra_extra.py`) y se mide LLM frente a persona.
3. Los tres anotan dev (posiciones 61–140) con la guía v2; luego test.
4. Agente (frente C): montar `llama-server`, probar el prompt v0 en 20 documentos y medir la velocidad. Después, las herramientas y el modo bajo demanda.
5. Líneas base (frente B): `evaluate.py` con etiquetas de juguete, E2 y SetFit.

Decidido (20 oct): **test debe tener al menos 140 documentos sensibles al perfil** (relevantes para un perfil y no para el otro, según las personas). En el piloto salió el 23 % (14 de 60), lo que proyecta unos 100 en test. Si al anotar dev la proporción sigue baja, se agregan a test más candidatos sensibles (anotados por personas, con sus pesos recalculados) hasta llegar a 140.

Sugerencia del docente sobre ReAct: no es quitarlo del agente, sino **compararlo** con una variante sin ReAct (ablación) para medir cuánto aporta la "agencia". Ya está entre las 4 ablaciones del PLAN.

Pendientes por decidir:

- Si la app pregunta también el **proyecto** (A1/A2/B1/B2). El agente lo produce y la propuesta mide si avisa al responsable correcto.
- Para qué se usan las 200 etiquetas del LLM (entrenamiento de líneas base, más dev, o solo como análisis aparte), según salga la validación.
