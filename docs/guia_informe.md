# Guía para escribir el informe final

Para Shaiel, Santiago y Wilson. Entrega: **domingo 29 de noviembre de 2026**. Escrito el 22 nov, con todos los números ya congelados: **no se corre nada más**, solo se interpreta y se escribe.

## 1. Dónde está cada cosa

| Qué | Dónde |
| --- | --- |
| Borrador del informe (estructura completa, dev ya escrito) | `docs/informe_borrador.md` |
| Todas las cifras, decisiones y desviaciones, con fecha | `docs/bitacora_informe.md` |
| Resultados de test (evaluación única del 22 nov) | `reportes/test/` (empezar por `resumen.md`, que dice qué archivo va a cada tabla) |
| Figuras 1 a 5 de test | `reportes/test/resultados/test/` |
| Resultados de dev | `reportes/resultados_devcons/dev/`, `reportes/evaluacion_devcons_todo.md`, `reportes/errores_dev.md` |
| Nivel 2 (PI3) | `reportes/nivel2.md` y `data/nivel2/acuerdo_pool.md` |
| Acuerdo entre anotadores | `reportes/acuerdo_piloto.md`, `acuerdo_dev.md`, `acuerdo_test.md` |
| Propuesta y plan originales | `docs/propuesta.pdf`, `docs/PLAN.md` |
| Guion del video de la demo | `docs/demo_guion.md` |

Las carpetas `reportes/test*`, `predicciones/` y `data/` no se versionan: están en el PC de Santiago. Si alguien necesita un archivo, se lo pide.

## 2. Cómo escribirlo

1. **Seguir la estructura de `docs/informe_borrador.md`.** Ya tiene las secciones 1 a 10 con su contenido de datos, anotación, métodos y resultados de dev. Lo que falta está marcado `[PENDIENTE]` o `[PROVISIONAL]`.
2. **Ninguna cifra se inventa ni se redondea a mano.** Cada número sale de `bitacora_informe.md` o de un reporte de `reportes/`. Si dos fuentes difieren, gana la más reciente; se deja una nota.
3. **Siempre con intervalo.** F1 y AUC-PR con su IC 95 % (bootstrap); proporciones con IC de Wilson. Con 35 relevantes en A y 45 en B los intervalos son anchos: decirlo.
4. **Test se reporta tal cual.** Se evaluó una sola vez con umbrales, prompt y costos fijados en dev. No se "explica" un mal resultado cambiando nada: se analiza en la sección de errores.
5. **Ponderado y sin ponderar.** La tabla principal de PI1 es la ponderada (`pi1.md`); la sin ponderar (`pi1_sin_ponderar.md`) va como complemento. PI1, ablaciones y robustez usan los 420 de test; PI2 se da con y sin los 108 sensibles.
6. **Etiquetas de LLM, siempre declaradas.** Usamos Claude en: 40 de dev (solo en un oro provisional), 200 de la muestra extra (pedido del profesor), 280 de test (solo como control, no entran al oro) y la revisión del nivel 2 (autorizada el 20 nov). En cada tabla donde aparezcan, decir que son de un LLM.
7. **Estilo:** español sencillo, frases cortas, una idea por párrafo; tablas antes que listas largas. Términos como en el glosario de `CLAUDE.md` (perfil A = redes, B = plantas; relevante = nota 4 o 5).
8. **Cada integrante escribe una pregunta de investigación** (PI1, PI2, PI3) y lee lo que no escribió.

## 3. Resultados que hay que contar

### PI1: ¿cómo se compara el agente con las líneas base? (test, 420 docs, ponderado)

| Enfoque | F1 A | AUC-PR A | F1 B | AUC-PR B |
| --- | --- | --- | --- | --- |
| E1 palabras clave | 0,10 | 0,12 | 0,34 | 0,26 |
| E2 TF-IDF | 0,30 | 0,21 | 0,33 | 0,27 |
| E3 semántico | 0,04 | 0,11 | 0,45 | 0,38 |
| Reranker | 0,19 | 0,12 | 0,35 | 0,25 |
| SetFit | 0,32 | 0,38 | 0,28 | 0,29 |
| XLM-R | 0,17 | 0,24 | 0,33 | 0,37 |
| **Agente (E4, v3_qwen3)** | **0,73** | **0,79** | **0,55** | **0,63** |

- El agente tiene el mejor F1 y AUC-PR en los dos perfiles. McNemar (aciertos por decisión, `pi1.md`): en A gana con p < 0,001 a todos salvo SetFit (p = 0,12); en B gana a E1 (p = 0,001), E2 (p < 0,001), reranker y XLM-R (p = 0,006), pero **no** con significancia a E3 (p = 0,75) ni a SetFit (p = 0,32). Decirlo así: en B la ventaja en F1/AUC-PR no se traduce en más aciertos significativos por decisión.
- Bien calibrado: ECE 0,03–0,04.
- En dev el agente era mejor en A que todos, pero en B quedaba detrás de SetFit (0,73 frente a 0,82). En test gana en ambos. Explicarlo con prudencia: pocos relevantes e intervalos anchos.
- Segundo punto de operación (exhaustividad ≥ 95 %): `reportes/test/resultados/test/tablas.md`.

### PI2: ¿la decisión cambia en la dirección correcta al pasar de A a B?

| Enfoque | 66 sensibles de test | 157 (con los 108 dirigidos) |
| --- | --- | --- |
| **Agente** | **68 %** (92 % por orden) | **69 %** (92 % por orden) |
| SetFit | 47 % | 60 % |
| E1 | 42 % | 44 % |
| Agente sin perfil | 14 % | 15 % |

Meta de sensibles: ≥ 140. Se llegó a **157** (66 de test + 91 de los 108).

### Ablaciones (test, F1 / AUC-PR)

| Variante | A | B | PI2 |
| --- | --- | --- | --- |
| Agente completo | 0,73 / 0,79 | 0,55 / 0,63 | 68 % |
| Sin perfil | 0,45 / 0,62 | 0,35 / 0,31 | 14 % |
| Solo título y resumen | 0,57 / 0,70 | 0,57 / 0,62 | 64 % |
| Con ReAct (herramientas) | 0,49 / 0,59 | 0,56 / 0,67 | 67 % |
| Sin ATT&CK (solo CISA y T4, 132 docs) | AUC-PR A 0,93 frente a 0,91 con ATT&CK | casi sin relevantes | — |

Lectura: **el perfil es lo que más aporta**; ReAct no mejora a la versión sin herramientas (en A empeora el F1) y cuesta 1,5 páginas por documento; ATT&CK no aporta. El texto completo ayuda poco frente a título y resumen.

### Calibración y escalamiento (test, costos de dev c_FN 10, c_FP 3, c_H 1)

| Perfil | ECE antes → después | % escalado | Exhaustividad | Precisión de lo aceptado |
| --- | --- | --- | --- | --- |
| A | 0,05 → 0,05 | 6 % | 86 % | 0,68 |
| B | 0,07 → 0,02 | 10 % | 87 % | 0,86 |

### Robustez (`reportes/test/robustez.md`)

Muchas particiones tienen menos de 5 relevantes: reportarlas con ese aviso. Lo sólido: la normativa es estable en el tiempo (calibrar hasta 2022 y evaluar desde 2023: F1 0,88 en A y 0,93 en B). Lo débil: en B, calibrar en español y evaluar en inglés falla (solo 6 relevantes en inglés). Paráfrasis del prompt: en dev (`reportes/robustez_parafrasis.md` y bitácora).

### PI3: vigilancia continua (nivel 2, simulación de 12 semanas, 6 jul – 27 sep 2026)

| | Agente elige las fuentes | Recorrido fijo |
| --- | --- | --- |
| Exhaustividad A | 56 % (14/25) | 64 % (16/25) |
| Exhaustividad B | **23 % (8/35)** | 74 % (26/35) |
| Páginas por hallazgo relevante A / B | 20 / 38 | 21 / 13 |
| Responsable correcto A / B | 85 % / 100 % | 71 % / 93 % |
| Precisión de lo notificado A / B | 22 % / 20 % | 22 % / 37 % |

- Pool de 230 documentos (lo notificado por los dos recorridos, top-3 de E1 y E3 por semana y perfil, 50 al azar), calificado por dos revisores Claude independientes (acuerdo binario 100 % en A y 96 % en B, κ 0,78) más 29 con nota humana. 25 relevantes para A y 35 para B.
- **Hallazgo a discutir:** cuando el agente elige dónde buscar, en B deja de visitar fuentes clave y pierde la mayoría de los relevantes. Para A cuesta lo mismo que el recorrido fijo.
- **Fidelidad** (100 decisiones, dos revisores): 91 % de justificaciones fieles (κ 0,86); fragmentos que sustentan la decisión 81 % (κ 0,22). Verificación literal automática: 86–88 % de los fragmentos aparecen tal cual en el documento.
- **RAGAS** (apoyo): 82 % de las afirmaciones sobre el documento están respaldadas; 85 % en las justificaciones fieles frente a 52 % en las no fieles.

### Controles

- Acuerdo humano antes del consenso en test: κ 0,49 (A) y 0,59 (B).
- Claude frente al oro humano en 280 de test: κ 0,87 (A) y 0,85 (B).

## 4. Respuesta a cada comentario del profesor (sección 8.4 del borrador)

Un párrafo por comentario. Esto es lo que hay que decir:

| Comentario | Qué se hizo y con qué cifra |
| --- | --- |
| Reportar el acuerdo antes del consenso | κ y α por par, perfil, área, tipo y fuente, guardados antes del consenso en piloto, dev y test (`reportes/acuerdo_*.md`). Test: κ 0,49 (A) y 0,59 (B). Piloto bajo (0,10 y 0,24) → guía v2 |
| Pocos sensibles: intervalos amplios en PI2 | 250 candidatos sobremuestreados + lote dirigido de 108 → 157 sensibles (meta 140). IC del agente: 62–76 % |
| OpenAlex no estaba en la evaluación | Estrato propio de 75 documentos en la muestra |
| Cómo se calibra el umbral | Isotónica y umbrales solo en dev; test una vez; dos puntos de operación (F1 máximo y exhaustividad ≥ 95 %) |
| Ablaciones del agente | Las cuatro (sin perfil, sin ATT&CK, solo título y resumen, sin ReAct), en dev y en test |
| Línea base supervisada fuerte y reranker | SetFit y XLM-R reentrenados con el oro del consenso, y bge-reranker-v2-m3. El agente los supera |
| Calibración de la escala 1–5 y escalamiento por costo | ECE antes y después; dos umbrales que minimizan el costo; escala el 6–10 % y recupera el 86–87 % |
| Llegar a 800 documentos (20 oct) | 200 extra etiquetados por Claude con la guía v2, validados contra una persona en 40 documentos; usados para entrenar líneas base, no para evaluar |
| ReAct: compararlo, no quitarlo | Ablación sin ReAct: la versión sin herramientas es igual o mejor; se reporta como hallazgo |
| Etiquetas de Shaiel en test (18 nov) | El docente aprobó usar Claude; Shaiel entregó el 19 nov y esas etiquetas quedaron solo como control |

## 5. Qué prometimos y qué se cumplió

| Prometido (propuesta y PLAN) | Estado |
| --- | --- |
| 600 documentos anotados, acuerdo antes del consenso | ✅ |
| E1, E2, E3 y el agente (E4) | ✅ |
| SetFit, reranker y XLM-R | ✅ |
| Evaluación de nivel 1 completa con bootstrap y McNemar | ✅ |
| PI2 con suficientes sensibles | ✅ 157 (la meta del PLAN era 200; se bajó a 140 el 20 oct) |
| Umbral calibrado en dev, ECE y escalamiento por costo | ✅ |
| Cuatro ablaciones | ✅ |
| Robustez temporal, de paráfrasis, entre fuentes e idioma | ✅ (paráfrasis solo en dev) |
| Simulación de vigilancia de 12 semanas | ✅ Dos recorridos |
| Verificación literal de fragmentos | ✅ |
| Nivel 2: pool con proyecto y responsable, 100 decisiones con 2 revisores | ✅ Con ayuda de IA, autorizada |
| RAGAS como apoyo | ✅ |
| Consulta bajo demanda, vigilancia en vivo y notificaciones a correo de prueba | ✅ |
| Demo grabada | ⏳ Falta grabar (el front ya está probado con el LLM) |
| Informe con PI1–PI3, ablaciones, calibración y errores | ⏳ Este documento |
| Repositorio público con README, licencias y un comando que regenera las tablas | ⏳ Falta elegir licencia, commit y push |

Desviaciones: están todas en la Tabla 28 del borrador (sección 8.3). Completar la fila de sensibles con "157 (66 de test + 91 dirigidos)".

## 6. Lo que falta, con responsable

| # | Tarea | Quién |
| --- | --- | --- |
| 1 | Completar las secciones 6.2 (test) y 6.3 (nivel 2) del borrador con las tablas de arriba | Claude prepara; cada uno revisa su PI |
| 2 | Análisis de errores en test (sección 7.2): unos 50 errores del agente etiquetados por causa | Claude |
| 3 | Reescribir discusión (8.1) y conclusiones (9) con test, sin la marca de provisional | El equipo, sobre el borrador |
| 4 | Sección 8.4 (respuesta al profesor) con la tabla de la sección 4 de esta guía | Quien escriba PI1 |
| 5 | Sección 10: aportes de cada integrante y uso de Claude | Cada uno escribe el suyo |
| 6 | Grabar el video siguiendo `docs/demo_guion.md` | Santiago |
| 7 | Formato final (PDF/Word) y enlace al repositorio | Por decidir |
| 8 | Licencia del código (propuesta: MIT, en `LICENSE`) y de los datos (`DATA_LICENSES.md`) | El equipo |
| 9 | Revisión cruzada: cada uno lee lo que no escribió | Los tres, sábado 28 |
| 10 | Commits, push y entrega | Santiago, domingo 29 |

Figuras mínimas (todas ya generadas en `reportes/test/resultados/test/`): 1. curvas precisión–exhaustividad por perfil; 2. confiabilidad antes y después de calibrar; 3. PI2 por enfoque con intervalo; 4. ablaciones (F1 y páginas por documento); 5. nivel 2 (exhaustividad acumulada contra páginas, alertas por semana).
