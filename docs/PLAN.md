# Plan de construcción del agente de vigilancia (14 oct – 10 nov)

Versión del 14 de octubre de 2026

## Plan vigente (4 nov 2026)

**La entrega pasó a diciembre (día por confirmar).** Las fechas de abajo quedan solo como referencia; las especificaciones técnicas siguen vigentes. Las corridas van por tardes y noches, con parada y reanudación, porque el PC se lo lleva Santiago. El agente elegido es `v3_qwen3`; no se ajusta más el prompt para A.

| # | Qué | Quién | Depende de |
| --- | --- | --- | --- |
| 1 | Ablaciones en dev con Qwen3 (sin perfil, solo título y resumen, con ReAct, sin ATT&CK) | Claude | Scripts de corrida |
| 2 | 4 paráfrasis del prompt en dev180 | Claude | – |
| 3 | Revisar el escalamiento (hoy 0 % en dev180) y congelar prompt, umbrales y calibración | Claude y equipo | **Anotaciones de dev de Shaiel y Wilson** y su consenso |
| 4 | XLM-R y líneas base finales (SetFit, E2 sin los 108 sensibles, reranker) | Claude | Paso 3 |
| 5 | Predicciones en test sin evaluar y ablaciones en test | Claude | Paso 3 y visto bueno del usuario |
| 6 | Simulación de 12 semanas, con selección de fuentes y criterio de parada, y registro de correcciones | Claude | Paso 3 |
| 6b | Vigilancia en vivo (demostración, no cambia las métricas): página local nuestra en la lista blanca con formulario para subir documentos, registro de fuentes, agente corriendo cada cierto tiempo con presupuesto de páginas y prueba de punta a punta: subir un documento, detectarlo, evaluarlo y notificar al responsable | Claude y equipo | Paso 3 |
| 7 | Anotar test (primero los 140 sin Santiago), consenso y al menos 140 sensibles en test | Los tres | En paralelo |
| 8 | Evaluación única en test: PI1, PI2, ablaciones y robustez | Claude | Pasos 5 y 7, etiquetas congeladas |
| 9 | Nivel 2: pool anotado **con proyecto y responsable**, 100 justificaciones, RAGAS como apoyo y métricas | Los tres y Claude | Paso 6 |
| 10 | Análisis de 50 errores, figuras, demo grabada y demostración de navegación en vivo | Claude y equipo | Pasos 8 y 9 |
| 11 | Informe, párrafo para cada comentario del profesor, repositorio público con licencias y comando único | Los tres | Todo |

Código (4 nov): escrito y probado sin el LLM real ni la GPU, salvo E2, que sí corrió en CPU. Falta correr con Qwen3 la simulación, RAGAS, la consulta bajo demanda y la vigilancia en vivo, y entrenar XLM-R. Detalle en la bitácora.

Se declara en el informe: la normativa base llega al agente siguiendo enlaces a las normas citadas, no como una base de conocimiento aparte.

## Alcance y respuesta al profesor

Hay tres semanas de construcción (14 oct – 3 nov) y una de redacción (4–10 nov). Cabe casi todo lo prometido, pero el plan asegura primero lo que responde PI1–PI3 y los comentarios del profesor. Lo demás entra solo si sobra tiempo. Los resultados se congelan el martes 3 de noviembre; las etiquetas, el martes 27 de octubre.

| Prioridad | Qué entra |
| --- | --- |
| Debe | Conjunto anotado de 600 documentos con acuerdo inter-anotador antes del consenso; E1–E4; SetFit y reranker; evaluación de nivel 1 completa; PI2 con al menos 200 documentos sensibles al perfil; umbral calibrado en dev, ECE y escalamiento por costo; cuatro ablaciones; robustez temporal y de paráfrasis; simulación de vigilancia de 12 semanas sobre todas las fuentes; verificación literal de fragmentos |
| Debería | XLM-R o mDeBERTa ajustado; robustez entre fuentes y entre idiomas; notificaciones por correo de prueba y demo grabada |
| Podría | RAGAS como apoyo; navegación en vivo como demostración cualitativa |
| No entra | Integración con sistemas de una empresa real |

| Comentario del profesor | Respuesta en el plan |
| --- | --- |
| Reportar acuerdo inter-anotador antes del consenso | Doble anotación independiente; κ de Cohen por par y α de Krippendorff se calculan y guardan antes de la sesión de consenso |
| Tamaño mínimo por estrato; 100 documentos dejan intervalos amplios en PI2 | Sobremuestreo de candidatos sensibles al perfil hasta al menos 200 (140 en test, IC 95 % de ±8 pp) |
| OpenAlex está en el corpus pero no en la evaluación | Entra al conjunto anotado con 75 documentos; arXiv baja a 100 y CISA a 125, y se mantiene la mitad en español |
| Cómo se calibra el umbral | Partición dev/test; umbral y calibración solo en dev, con dos puntos de operación reportados en test |
| Ablaciones del agente | Sin perfil, sin ATT&CK, solo título y resumen, y sin ciclo ReAct |
| Baseline supervisado fuerte y reranker | SetFit con etiquetas débiles más las humanas de dev; bge-reranker-v2-m3 condicionado al perfil |
| Calibración de la escala 1–5 y escalamiento por costo | ECE con diagrama de confiabilidad; dos umbrales que minimizan un costo esperado con revisión humana |

Nueva composición del conjunto anotado: normativa 175, revistas 125, CISA 125, arXiv 100 y OpenAlex 75 (600 en total, 300 en español).

## Organización del equipo

Cada integrante es dueño de un frente, y los tres anotan. Todo se integra en un solo repositorio con un formato de predicción común, para que un único script evalúe todos los enfoques.

| Frente | Responsabilidad | Entregables |
| --- | --- | --- |
| A. Datos y anotación | Corpus unificado, perfiles, guía, muestreo, consenso, acuerdo inter-anotador | `corpus.parquet`, `perfiles/A.yaml` y `B.yaml`, guía v2, `anotaciones_v1.0.csv`, reporte de acuerdo |
| B. Líneas base y evaluación | E1–E3, SetFit, reranker, script de métricas, bootstrap y McNemar, robustez | `evaluate.py`, predicciones de cada enfoque, tablas y figuras de nivel 1 |
| C. Agente y simulación | Servidor del LLM, herramientas, regla de decisión, calibración, ablaciones, instantánea, nivel 2 | `agent/`, instantánea local, logs de vigilancia, métricas de nivel 2 |

Acuerdos comunes que se fijan el primer día:

- **Formato de predicción:** un JSONL por enfoque con `doc_id`, `perfil`, `score`, `p_relevante`, `areas`, `proyectos`, `tipo`, `decision`, `fragmentos`, `paginas_visitadas`. Las líneas base dejan vacío lo que no producen.
- **Reproducibilidad:** semilla fija, configuración en YAML y etiquetas git en cada congelamiento (`datos-v1.0`, `resultados-v1.0`).
- **Seguimiento:** reunión diaria de 15 minutos y revisión de puerta cada martes (20 y 27 de octubre, 3 de noviembre).

Pendiente: asignar un integrante a cada frente.

La anotación del frente A alimenta los experimentos de la semana 3. Por eso datos-v1.0 (27 de octubre) y el congelamiento de resultados (3 de noviembre) son las fechas que no se mueven.

## Semana 1 (14–20 oct): datos, anotación y agente base

La semana termina con el conjunto de dev anotado por partida doble y todos los enfoques produciendo predicciones en el formato común. La anotación es el cuello de botella, así que empieza el viernes.

| Días | A. Datos y anotación | B. Líneas base | C. Agente |
| --- | --- | --- | --- |
| Mié 14 – Jue 15 | Unificar las cinco fuentes en `corpus.parquet` con esquema común. Congelar perfiles A y B: descripción por área T1–T6, dos proyectos por perfil, responsable y correo de prueba. Guía v1 con anclas para cada nivel de 1 a 5 | E1 (léxico por área derivado del perfil) y E3 (multilingual-e5 contra la descripción de cada área). Se necesitan ya para el muestreo | Servir el LLM con vLLM. Salida JSON con decodificación guiada para las seis salidas. Prompt v0 probado en 20 documentos |
| Vie 16 | Muestreo estratificado de 600 con semilla. Sobremuestrear candidatos sensibles con la diferencia de puntaje entre A y B de E1 y E3. Partición dev 180 / test 420. Elegir 60 de dev para el piloto | `evaluate.py` con todas las métricas de nivel 1 sobre etiquetas de juguete | Herramientas v1: `listar_indice`, `buscar`, `leer_documento`, `seguir_enlace`, `recuperar_contexto`, `registrar_hallazgo` |
| Sáb 17 – Dom 18 | **Todos:** piloto de 60 documentos anotado por los tres. Calcular κ. Sesión de una hora para corregir la guía (v2) | E2: TF-IDF con regresión logística sobre etiquetas débiles, un modelo por perfil | Instantánea local: páginas índice semanales por fuente generadas desde las fechas, y cada documento como HTML o PDF |
| Lun 19 – Mar 20 | **Todos:** anotar los 180 de dev con la guía v2, cada documento por dos personas en pares rotativos | Pipeline de SetFit listo para entrenar en cuanto haya etiquetas de dev | Modo bajo demanda sobre los 600 × 2 perfiles. Guardar los logprobs de los tokens 1–5 |

**Puerta del martes 20:**

- [ ] Perfiles A y B y guía v2 congelados en el repositorio
- [ ] 600 documentos muestreados y partición dev/test fija
- [ ] Dev anotado por dos personas, sin consenso todavía
- [ ] E1, E2, E3 y el agente generan JSONL válido para los 600 documentos

Carga estimada de anotación por persona: unos 400 documentos con los dos perfiles a la vez, cerca de 13 horas entre el 17 y el 25 de octubre.

## Semana 2 (21–27 oct): test anotado y todo fijado en dev

El martes 27 se congelan las etiquetas (`datos-v1.0`) y quedan fijados en dev el prompt, los umbrales y los hiperparámetros de todos los enfoques. Nadie toca el test esta semana.

| Días | A. Datos y anotación | B. Líneas base | C. Agente |
| --- | --- | --- | --- |
| Mié 21 – Vie 23 | **Todos:** anotar los 420 de test. Al terminar, calcular y guardar el acuerdo antes de cualquier consenso | Entrenar SetFit (un modelo por perfil) con etiquetas débiles y humanas de dev. Correr el reranker. Ajustar XLM-R o mDeBERTa | En dev: elegir el prompt entre cinco paráfrasis, calibrar la escala 1–5, fijar el umbral y los dos umbrales de escalamiento |
| Sáb 24 – Dom 25 | Consenso de desacuerdos. Contar los documentos sensibles al perfil; si quedan menos de 200, anotar candidatos extra | Preparar las particiones de robustez: temporal, entre fuentes e idioma | Ablaciones corridas en dev. Simulador semanal de nivel 2 probado en 2 semanas con presupuesto fijo de páginas |
| Lun 26 – Mar 27 | Etiqueta `datos-v1.0`. Reporte de acuerdo antes y después del consenso | Revisar que todos los enfoques produzcan JSONL válido sobre test sin evaluarlo | Plantilla de notificación: enlace, área, proyecto, tipo, justificación y fragmentos, enviada a log y a un correo de prueba |

**Puerta del martes 27:**

- [ ] Etiquetas `datos-v1.0` con al menos 200 documentos sensibles al perfil
- [ ] Acuerdo inter-anotador reportado antes y después del consenso
- [ ] Prompt, umbrales, calibración e hiperparámetros de todos los enfoques fijados en dev
- [ ] Simulador de nivel 2 y notificaciones funcionando de punta a punta en 2 semanas simuladas

Si el viernes 23 el test no está anotado, el consenso pasa al lunes 26 y XLM-R sale del plan.

## Semana 3 (28 oct – 3 nov): experimentos y vigilancia

El test se evalúa una sola vez, el miércoles 28, con todo lo fijado en la semana 2. El martes 3 de noviembre se congelan los resultados; después solo se corrigen errores.

| Días | A. Datos y anotación | B. Líneas base | C. Agente |
| --- | --- | --- | --- |
| Mié 28 – Jue 29 | Formato de revisión del pool de nivel 2 y de las 100 decisiones de fidelidad | Corrida única en test de todos los enfoques: métricas, bootstrap, McNemar y PI2 | Ablaciones en test: sin perfil, sin ATT&CK, solo título y resumen, sin ReAct |
| Vie 30 – Dom 1 | Etiquetar por causa los errores del agente en test | Robustez en los cinco ejes: perfil, temporal, entre fuentes, idioma y paráfrasis | Simulación de vigilancia: 12 semanas sobre todas las fuentes de la lista blanca, con notificaciones al log y al correo de prueba |
| Lun 2 | **Todos:** anotar el pool de nivel 2 (unos 250 documentos) y revisar la fidelidad de 100 decisiones entre dos personas | Métricas de nivel 2: exhaustividad, precisión, páginas por hallazgo, alertas por semana, demora | Verificación literal de fragmentos. Exactitud de proyecto y responsable. Grabar la demo |
| Mar 3 | Etiqueta `resultados-v1.0`. Una sola corrida de `make results` regenera todas las tablas y figuras |  |  |

**Puerta del martes 3 de noviembre:**

- [ ] Tabla de nivel 1 con E1–E4, SetFit, reranker y XLM-R, con intervalos de confianza
- [ ] PI2, ablaciones, ECE y política de escalamiento con números en test
- [ ] Robustez en los cinco ejes
- [ ] Nivel 2 con exhaustividad, precisión, costo, alertas por semana y fidelidad

Si el domingo 1 la simulación no ha terminado, se recorta a 8 semanas sobre CREG, CNO y CISA.

## Semana 4 (4–10 nov): análisis y redacción

La última semana no produce números nuevos: interpreta los congelados, escribe el informe y publica el repositorio. Cada comentario del profesor tiene un párrafo que lo responde.

| Días | Trabajo | Responsable |
| --- | --- | --- |
| Mié 4 – Jue 5 | Análisis de errores: 50 errores del agente en test, por causa (perfil ambiguo, documento truncado, vocabulario de CISA, fragmento mal citado). Figuras finales | B y C |
| Mié 4 – Jue 5 | Actualizar datos y metodología: OpenAlex en evaluación, partición dev/test, tamaños por estrato, acuerdo inter-anotador | A |
| Vie 6 – Dom 8 | Redactar resultados (PI1, PI2, PI3), ablaciones, calibración, discusión y limitaciones | Los tres, una pregunta de investigación cada uno |
| Lun 9 | Repositorio público: README, conjunto anotado, guía, perfiles, instantánea con sus licencias y el comando que reproduce las tablas | A |
| Mar 10 | Revisión cruzada completa (cada quien lee lo que no escribió) y entrega | Los tres |

Figuras mínimas del informe:

1. Curvas precisión–exhaustividad de todos los enfoques en test, por perfil.
2. Diagrama de confiabilidad del agente antes y después de calibrar.
3. PI2: proporción de cambios en la dirección correcta por enfoque, con su intervalo.
4. Ablaciones: F1 y páginas por documento de cada variante.
5. Nivel 2: exhaustividad acumulada contra páginas visitadas, y alertas por semana.

## Especificaciones técnicas

Estas decisiones se fijan antes de ver el test y se reportan tal cual en el informe.

### Tamaño muestral para PI2

PI2 estima una proporción: de los documentos cuya etiqueta difiere entre A y B, cuántos cambian de decisión en la dirección correcta. El peor caso es p = 0,5.

```latex
\text{semiancho IC 95\%} = 1{,}96\sqrt{\frac{p(1-p)}{n}}
```

| Documentos sensibles en test | Semiancho del IC 95 % (peor caso) |
| --- | --- |
| 70 (lo que dejarían 100 en total) | ±11,7 pp |
| 140 (meta: 200 en total) | ±8,3 pp |
| 200 | ±6,9 pp |

La sensibilidad real solo se conoce después de anotar, así que se sobremuestrean unos 250 candidatos con la mayor diferencia de puntaje entre perfiles en E1 y E3. Para la comparación entre enfoques se usa McNemar pareado, que necesita menos muestra que dos intervalos separados.

### Acuerdo inter-anotador

- Relevancia por perfil: κ de Cohen binario (relevante si el puntaje es 4 o 5) y κ con ponderación cuadrática en la escala 1–5, por par de anotadores.
- α de Krippendorff ordinal para los tres anotadores juntos.
- Áreas: κ por área. Tipo de hallazgo: κ nominal.
- Todo se desglosa por fuente y por perfil, y se reporta antes y después del consenso.
- Si el κ binario del piloto queda por debajo de 0,6, se revisa la guía antes de seguir.

### Partición, umbral y calibración

- **Partición:** dev 180 y test 420, estratificadas por fuente y por sensibilidad al perfil. Dev se usa para elegir el prompt, fijar umbrales, calibrar y como pocas etiquetas humanas de SetFit.
- **Puntaje del agente:** con los logprobs de los tokens 1 a 5 se calculan el puntaje esperado y la probabilidad de relevante, P(4) + P(5).
- **Calibración:** regresión isotónica ajustada en dev. ECE con 10 bins y diagrama de confiabilidad en test, antes y después de calibrar.
- **Umbral:** dos puntos de operación elegidos en dev, F1 máximo y exhaustividad de al menos 95 %. Los dos se reportan en test.

### Política de escalamiento por costo

Con la probabilidad calibrada p, se acepta si p ≥ t\_alto, se descarta si p ≤ t\_bajo y se escala en el medio. Los dos umbrales minimizan en dev el costo esperado:

```latex
C = c_{FN}\,FN + c_{FP}\,FP + c_{H}\,E
```

E es el número de documentos escalados, que se suponen bien resueltos por la persona. Valores de partida: c\_FN = 10, c\_FP = 1, c\_H = 3. El informe muestra cómo cambian la tasa de escalamiento y la exhaustividad al variar c\_FN / c\_H entre 2 y 20.

### Ablaciones del agente

| Variante | Qué quita | Qué mide |
| --- | --- | --- |
| Sin perfil | El perfil se reemplaza por “empresa del sector eléctrico colombiano” | Cuánto aporta el perfil; es el control de PI2 |
| Sin ATT&CK | No recupera pasajes de ATT&CK | Valor del contexto en CISA y en el área T4 |
| Solo título y resumen | No lee el documento completo | Calidad frente a costo de lectura |
| Sin ReAct | Una sola llamada con el mismo contexto, sin herramientas | Valor de la agencia en nivel 1; en nivel 2 se compara con un barrido del LLM sobre todos los documentos nuevos |

### Líneas base fuertes

- **SetFit:** sobre multilingual-e5-base, con unas 2.000 etiquetas débiles balanceadas más las humanas de dev, un modelo por perfil.
- **Reranker:** bge-reranker-v2-m3 puntúa cada par (descripción de área, documento). El puntaje final es el máximo sobre áreas, ponderado por la prioridad P o S del perfil. No requiere entrenamiento.

### Instantánea para nivel 2

- Un servidor estático local sirve, por fuente, una página índice por semana con los documentos publicados en ella, más cada documento como HTML o PDF.
- La lista blanca del agente solo contiene ese servidor, y cada ejecución semanal ve únicamente lo publicado hasta esa fecha.
- La referencia de exhaustividad es el pool: lo aceptado o escalado por el agente, el top-k de cada línea base por semana y una muestra aleatoria.

## Riesgos y planes B

El riesgo principal es que la anotación se atrase, porque todo lo de la semana 2 depende de ella. Cada riesgo tiene una señal que se revisa en la reunión diaria.

| Riesgo | Señal temprana | Plan B |
| --- | --- | --- |
| La anotación se atrasa | El domingo 18 el piloto no está cerrado, o el martes 20 falta más de 20 % de dev | Test baja de 420 a 300 sin tocar el sobremuestreo de sensibles; nivel 2 baja a 8 semanas |
| Acuerdo bajo | κ binario del piloto menor que 0,6 | Ajustar las anclas de la guía y reducir la escala a tres niveles para el acuerdo |
| No hay GPU suficiente | vLLM no sirve el modelo el jueves 15 | Modelo cuantizado (AWQ de 4 bits) en Kaggle o Colab; paráfrasis de 5 a 3 |
| JSON inválido o fragmentos inventados | Más de 2 % de salidas inválidas en los 20 documentos de prueba | Decodificación guiada por esquema; un reintento si un fragmento no aparece literal |
| La normativa no cabe en el contexto | Documentos CREG truncados antes de la parte resolutiva | Leer título, epígrafe y artículos del resuelve; el resto solo por recuperación |
| Sobreajuste del prompt al test | Alguien quiere “probar una cosita” en test | El test se corre una vez después de `datos-v1.0`; todo ajuste va a dev |
| La simulación de nivel 2 no termina | El domingo 25 el simulador no completa las 2 semanas de prueba | 8 semanas sobre CREG, CNO y CISA, mismo presupuesto de páginas |

## Entregables finales

La entrega está lista cuando todo lo siguiente se puede marcar.

- [ ] Informe con resultados de PI1, PI2 y PI3, ablaciones, calibración y análisis de errores
- [ ] Un párrafo que responde cada comentario del profesor sobre la entrega 1
- [ ] Acuerdo inter-anotador antes y después del consenso, por fuente y perfil
- [ ] Repositorio público con README y un comando que regenera todas las tablas y figuras
- [ ] Conjunto anotado, guía v2, perfiles A y B e instantánea, cada uno con su licencia
- [ ] Enlace al repositorio dentro del informe
- [ ] Demo del modo bajo demanda y de una semana de vigilancia (opcional, si queda tiempo)
