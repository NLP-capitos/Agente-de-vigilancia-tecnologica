# Plan de cierre: entrega el domingo 29 de noviembre de 2026

Traspaso para cualquier sesión de Claude que retome el proyecto. Léelo después de `CLAUDE.md`. Aquí está qué está hecho, qué sigue, en qué orden y con qué comandos. **Al cerrar cada frente, marca la casilla, anota la fecha y copia las cifras a `docs/bitacora_informe.md`.**

Escrito el viernes 20 nov 2026, el día 1 de 10.

## 0. Reglas que no cambian

- **Nunca** hacer commits, tags ni push. Santiago los hace.
- Usar el entorno conda `NLP`, sin venv nuevos. LLM ≤8B, local, sin APIs externas, Kaggle ni Colab.
- **Test se evalúa una sola vez.** No se ajusta nada mirando test: versión del agente, umbrales y costos ya están congelados. Agente `v3_qwen3`; umbrales `umbrales/e4_v3_qwen3.json`, calibrados con el oro del consenso de dev; costos c_FN 10, c_FP 3, c_H 1.
- Las etiquetas de Claude van siempre en archivos aparte, con anotador `claude`, nunca en el CSV de una persona. Se reportan como etiquetas de LLM.
- **La GPU (4 GB) no admite dos cosas a la vez.** El LLM usa ~3,7 GB; SetFit, XLM-R o el reranker, ~2,5 GB. No correrlos juntos.
- **Procesos:**
  - Matar por CommandLine, nunca `com.docker.llama-server.exe`.
  - No usar TaskStop para la cadena: usar `scripts/corrida/parar.ps1`.
  - Mientras corre la cola, no lanzar a mano `agente`, `react` ni `simulacion`, salvo con `--pendientes`.
- Para cambiar código, un subagente Opus con esfuerzo máximo. El etiquetado puede ir con Sonnet.
- Respuestas a Santiago cortas y en español. Comandos para PowerShell, con la ruta completa: él a veces está en `%USERPROFILE%`.

## 1. Autorización nueva (20 nov): nivel 2 con ayuda de IA

**Autorizado** (Santiago, 20 nov 2026): la revisión del nivel 2 (PI3) se hace **completa, como en la propuesta y el PLAN**, y **con ayuda de IA**. Claude puede llenar las plantillas.

**Qué se cumple, como dice la propuesta:**
- **Pool:** los documentos visitados por cualquier sistema más una muestra al azar. Son ~250, calificados por perfil con relevancia, proyecto y responsable. Con eso se calculan:
  - exhaustividad y precisión;
  - páginas por hallazgo relevante;
  - exactitud del proyecto y del responsable;
  - alertas por semana y demora.
- **Fidelidad:** verificación literal de fragmentos (automática), más **100 decisiones revisadas por dos revisores**. RAGAS solo como apoyo.

**Cómo se hace:**
- Claude etiqueta en archivos propios: `data/nivel2/pool_claude.csv` y `data/nivel2/fidelidad_claude.csv`, con persona `claude`.
- Se usan las mismas columnas y reglas que las plantillas de las personas, con la guía v2 y los perfiles congelados.
- Claude no ve qué sistema propuso cada documento: las plantillas del pool ya lo ocultan.
- Para el segundo revisor de fidelidad y para el solape del pool (30 documentos), lo recomendado es una persona del equipo. Así se reporta el acuerdo humano–Claude.
  - Si el equipo no alcanza, se decide con Santiago y se reporta tal cual.
- Etiquetado largo: un subagente Sonnet, por lotes, con checkpoint en `predicciones/logs_corrida/checkpoint_nivel2.md`.
- En el informe: "revisión de nivel 2 hecha con ayuda de un LLM (Claude), autorizada". Se dan el acuerdo con las personas donde lo haya y la limitación del sesgo del evaluador.
- Agrégalo también a la lista de excepciones aprobadas de `CLAUDE.md`, sección 5.

Nada de esto toca los 600 de nivel 1: esas etiquetas siguen siendo solo humanas, salvo las excepciones ya listadas en `CLAUDE.md`.

## 2. Estado al 20 nov, 15:20

**Hecho:**
- **Dev:** oro del consenso en `predicciones/oro_dev_consenso.csv`: 180 documentos humanos, 19 relevantes en A y 17 en B. Agente congelado. Recalibración hecha (`reportes/calibracion_e4_v3_qwen3.md`).
- **Resultados de dev:**
  - Agente: AUC-PR 0,49 en A y 0,73 en B.
  - SetFit: 0,31 y 0,82, pero entrenado con el oro viejo.
  - XLM-R: 0,34 y 0,53.
  - Reportes: `reportes/evaluacion_devcons_todo.md`, `reportes/resultados_devcons/dev/`, `robustez_devcons.md` y `errores_dev.md`.
- **Anotación de test, completa:**
  - Santiago: 280 de test y los 108 sensibles; los sensibles los anotó solo él.
  - Shaiel: 280.
  - Wilson: 278; se quitaron 2 filas que él marcó como "SUGERENCIA IA".
  - Acuerdo antes del consenso: `reportes/acuerdo_test.md`, κ 0,49 en A y 0,59 en B.
- **Predicciones de test ya hechas**, todas con `v3_qwen3`:
  - agente: test 840 y sensibles 216;
  - sin perfil: test 840 y sensibles 216;
  - título y resumen: test 840.
- **Plantilla de consenso de test:** `anotaciones/consenso_test_plantilla.csv`, con 186 filas: 100 de prioridad 1 (desacuerdo) y 86 de prioridad 2 (solo duda). **La están llenando Wilson y Shaiel.**

**En curso:** la cola de `scripts/corrida/cola.txt`, relanzada el 20 nov a las 15:14. Orden de lo que falta:

| # | Tarea | Estimado |
|---|---|---|
| 1 | Simulación de 12 semanas, recorrido `agente` → `data/simulacion_agente/` | unas horas |
| 2 | Simulación de 12 semanas, recorrido fijo → `data/simulacion/` | unas horas |
| 3 | ReAct en test (`e4react_v3_qwen3.jsonl`): 177 de 840 hechas, ~2 min por evaluación | ~23 h |
| 4 | ReAct sin ATT&CK, solo CISA y T4, en test (264) | ~9 h |
| 5 | XLM-R con el oro del consenso: validación cruzada en dev (`xlmr_consenso.jsonl`) y test (`xlmr_consenso_test.jsonl`) | ~1 h |

Comandos para ver, parar y retomar la cola:

```
powershell -ExecutionPolicy Bypass -File T:\Proyectos\Agente-de-vigilancia-tecnologica\scripts\corrida\estado.ps1
powershell -ExecutionPolicy Bypass -File T:\Proyectos\Agente-de-vigilancia-tecnologica\scripts\corrida\parar.ps1
powershell -ExecutionPolicy Bypass -File T:\Proyectos\Agente-de-vigilancia-tecnologica\scripts\corrida\lanzar.ps1
```

La cadena lee `cola.txt` **solo al arrancar**. Para que tome un cambio en la cola, hay que parar y relanzar. Retoma donde iba.

## 3. Plan día por día

Día 1 = viernes 20 nov. Día 10 = domingo 29 nov, **entrega sí o sí**.

| Día | PC (cola) | Claude | Equipo |
|---|---|---|---|
| 1 · Vie 20 | Simulación | Este archivo; instrucciones del nivel 2 | Consenso de test |
| 2 · Sáb 21 | Termina la simulación; ReAct en test | Plantillas del nivel 2 (§4.2). Claude empieza a etiquetar el pool. Borrador del informe: método, datos, anotación | Consenso de test listo |
| 3 · Dom 22 | ReAct en test | Oro de test y verificación de los ≥140 sensibles (§4.1). Sigue el pool y la fidelidad | Solape del pool y segundo revisor de fidelidad |
| 4 · Lun 23 | ReAct sin ATT&CK; XLM-R | Termina el pool y la fidelidad. Informe: dev, calibración, ablaciones | Termina su parte del nivel 2 |
| 5 · Mar 24 | SetFit y reranker (en la cola, §4.3); luego RAGAS | Consolida el pool y los desacuerdos | Resuelven desacuerdos, si los hay |
| 6 · Mié 25 | — | **Evaluación única de test** (§4.4) y métricas del nivel 2 (§4.5) | Revisan las cifras |
| 7 · Jue 26 | — | Análisis de errores en test y figuras finales | Redactan los resultados, una PI cada uno. Video de la demo (§4.6) |
| 8 · Vie 27 | — | Integra el informe y prepara el repositorio público (§4.7) | Leen el borrador |
| 9 · Sáb 28 | — | Correcciones y coherencia de las cifras | Revisión final; Santiago hace commits y push |
| 10 · Dom 29 | — | Margen | **Entrega** |

**Lo que no puede fallar:**
- Consenso de test a más tardar el día 3.
- Nivel 2 a más tardar el día 4.
- El PC corre sin parar hasta el día 5.

**Si algo se atrasa, se recorta primero ReAct sin ATT&CK en test.** El nivel 2 no se recorta: está en la propuesta.

## 4. Detalle de cada frente

### 4.1 Oro de test (cuando llegue el consenso) — [x] hecho el 21 nov: 528 docs, 157 sensibles

1. **Validar la plantilla llena.** Las 100 filas de prioridad 1 deben tener `consenso_*` completos. Las de prioridad 2 pueden venir vacías: entonces se usa la regla de abajo.
2. **Generalizar `vigilancia/oro_dev.py`** con un subagente Opus, agregando `--bloque test`, o crear `vigilancia/oro_test.py`. Va con **la misma regla de dev, fijada antes de mirar resultados:**
   - **Documento en el consenso:** sus `consenso_*`.
   - **Documento sin consenso:** la mediana de los anotadores redondeada hacia abajo; las áreas marcadas por al menos la mitad; el tipo más frecuente, con el mismo desempate.
   - **Los 2 documentos que Wilson no tiene:** queda la etiqueta del otro anotador del par.
   - **Los 108 sensibles (`test_sensibles`):** la etiqueta de Santiago, el único anotador.
   - **Solo humanos:** `claude_test.csv` **no** entra al oro. Es solo para el control de Claude frente a las personas.
3. **Salida:** `anotaciones/oro.csv`, con las columnas `doc_id, rel_A, rel_B, areas, tipo`. Es lo que esperan `vigilancia.resultados --oro-test` y `vigilancia.evaluate --oro`.
4. **Contar los sensibles al perfil:** relevantes (≥4) para un perfil y no para el otro, entre test y los 108. **Meta: ≥140** (decisión del 20 oct). Si no se llega, se reporta como desviación: ya no hay tiempo para anotar más.

**Script listo (21 nov):** `python -m vigilancia.oro_test` (por defecto `--consenso anotaciones/consenso_test.csv --out anotaciones/oro.csv`). Hace los pasos 1 a 4: se detiene si falta un consenso de prioridad 1, si una fila viene a medias o si hay valores inválidos (`--permitir-faltantes` sigue con la regla de los anotadores y lo avisa), arma el oro e imprime el origen de cada documento, los relevantes y los sensibles frente a la meta. Las notas del consenso fuera del rango de los anotadores salen como aviso y se usan tal cual (decisión del 21 nov). No reemplaza un `oro.csv` distinto sin `--sobrescribir`. Probado solo con un consenso sintético; falta correrlo con el real.

### 4.2 Nivel 2: plantillas y etiquetado — [x] 21 nov

Después de las dos simulaciones:

```
python -m vigilancia.nivel2 pool --sim data/simulacion_agente data/simulacion --lineas-base predicciones/e1.jsonl predicciones/e3.jsonl --personas santiago,shaiel,wilson,claude
python -m vigilancia.nivel2 fidelidad --sim data/simulacion_agente --personas claude,santiago
```

- **Antes de correrlos, revisar el código:**
  - que `--personas` acepte `claude`;
  - cómo se reparte el pool: lo ideal es que Claude califique **todo** el pool y las personas solo el solape. Si el reparto no lo permite, ajustarlo con un subagente Opus.
- Las instrucciones para las personas están en `data/nivel2/instrucciones.md`.
- Las plantillas nunca se reescriben. Las de fidelidad no traen documentos de los 600 ni de los 108.
- **Etiquetado de Claude:** subagente Sonnet, por lotes de ~25, con la guía v2 (`docs/guia_anotacion.md`) y los perfiles `perfiles/A.yaml` y `perfiles/B.yaml`. Debe leer el documento completo en la instantánea o en `data/corpus.parquet`, nunca solo el título.
- Luego:

```
python -m vigilancia.nivel2 consolidar
python -m vigilancia.ragas_fidelidad --sim data/simulacion_agente --plantilla data/nivel2/fidelidad_claude.csv   # necesita el LLM: sin SetFit en la GPU
```

### 4.3 SetFit con el oro del consenso — [x] corrido el 22 nov

**Desde el 21 nov, SetFit y el reranker van en la cola.** `setfit_base` ya tiene `--pendientes`, parada con `predicciones/.parar` (código 3: cada 20 pasos del ajuste o entre folds; lo del fold a medias se repite) y reanudación por (perfil, fold), como XLM-R. Con el modelo `ninguno`, la cola apaga el LLM y deja la GPU libre. Líneas para `scripts/corrida/cola.txt`, después de las de XLM-R (las agrega quien coordina la cola):

```
ninguno | no | python -m vigilancia.setfit_base --oro predicciones/oro_dev_consenso.csv --folds 5 --n-debiles 0 --peso-humano 1 --iteraciones 20 --max-tokens 256 --lote 8 --checkpointing --claude --dev-llm --out predicciones/setfit_consenso.jsonl
ninguno | no | python -m vigilancia.setfit_base --oro predicciones/oro_dev_consenso.csv --n-debiles 0 --peso-humano 1 --iteraciones 20 --max-tokens 256 --lote 8 --checkpointing --claude --confirmo-test --out predicciones/setfit_consenso_test.jsonl
ninguno | no | python -m vigilancia.reranker
```

- **Validación cruzada en dev** (~5 h): la misma configuración y los mismos folds de `setfit_humano_claude_lotes`, con el oro del consenso.
- **Modelo final** (~1 h: un ajuste por perfil): se entrena con todo dev. Con `--confirmo-test` predice dev, test (420) **y los 108 sensibles** (PI2), como `xlmr_consenso_test`. Sin `--confirmo-test` ya no predice test: antes predecía la muestra de 600 sin pedirlo y sin los 108.
- **Reranker** (~2 min de GPU): por defecto, la muestra de 600 y los 108 sensibles. Copia tal cual los 600 de `reranker.jsonl` (22 oct) y solo calcula los 108 (216 pendientes).
- **Cobertura de test, revisada el 21 nov** (solo se contaron documentos): E1, E3 y `e2_sin_sensibles.jsonl` ya tienen dev, test y los 108. Al reranker le faltaban los 108, que agrega su línea. SetFit y XLM-R en test salen de sus corridas finales.
- A mano: los mismos comandos sin `ninguno | no |`, con la cola parada y la GPU libre.

### 4.4 Evaluación única de test — [x] hecha el 22 nov (reportes/test/resumen.md)

Solo con **todas** las predicciones listas y `anotaciones/oro.csv` congelado. Una sola vez, con un comando: `scripts/evaluar_test.py` (21 nov). Solo lee los JSONL, el oro y los umbrales, sin LLM ni GPU.

```
%USERPROFILE%\anaconda3\envs\NLP\python.exe T:\Proyectos\Agente-de-vigilancia-tecnologica\scripts\evaluar_test.py --solo-verificar
%USERPROFILE%\anaconda3\envs\NLP\python.exe T:\Proyectos\Agente-de-vigilancia-tecnologica\scripts\evaluar_test.py
```

- **Primero `--solo-verificar`.** Lista lo que falta, sin evaluar nada:
  - el oro;
  - cada JSONL, con su cobertura de las 420 y de los 108;
  - el archivo de dev de cada umbral.

  Sin esa opción, el script se detiene si falta algo. Con `--forzar` sigue y lo anota en el resumen. No rehace una evaluación ya hecha sin `--sobrescribir`.
- **Qué evalúa:** lo dice el bloque del comienzo del script; si cambia un nombre (p. ej. el del reranker), se edita ahí.
  - Líneas base y agente: E1, E2 sin sensibles, E3, reranker, `setfit_consenso_test`, `xlmr_consenso_test` y el agente.
  - Ablaciones sin perfil, solo título y resumen y con ReAct, en las 420; sin ATT&CK, en CISA y T4.
- **Umbrales:**
  - El del agente, congelado (`umbrales/e4_v3_qwen3.json`).
  - Los demás, con la isotónica y el F1 máximo en `oro_dev_consenso`, como `resultados`.
  - SetFit y XLM-R se calibran con su validación cruzada (`setfit_consenso`, `xlmr_consenso`), no con el dev de su archivo de test, que el modelo final ya vio.
  - Quedan en `reportes/test/umbrales_dev/`.
- **Las 420 y los 108:** PI1, ablaciones, robustez y escalamiento van solo en las 420, porque los 108 son una selección dirigida sin peso de inclusión.
  - PI2 se da sin y con los 108.
  - PI1 sale ponderado por el peso de inclusión y sin ponderar (Tabla 18).
  - `resultados` corre con las 420; la figura de PI2 con los 108 va aparte.
- **Robustez de formulación:** solo en dev, porque las paráfrasis no se corrieron en test (`reportes/robustez_parafrasis_devcons.md`). El script hace la temporal, entre fuentes e idioma.
- **`vigilancia/resultados.py` por su cuenta (cambio del 21 nov):**
  - En dev usa `setfit_consenso` y `xlmr_consenso`; si aún no están, usa los anteriores.
  - En test usa el modelo final, con el umbral de su validación cruzada.
  - Su oro de dev por defecto es `oro_dev_consenso`.
  - Dentro del script manda la lista del bloque.
- **Salida en `reportes/test/`** (no se versiona):
  - `pi1.md` y `pi1_sin_ponderar.md`;
  - `ablaciones.md` y `ablacion_sin_attack.md`;
  - `pi2.md` y `pi2_con_dirigidos.md`;
  - `robustez.md`, `escalamiento.md` y `control_claude.md`;
  - `resultados/`, con las tablas, las figuras 1 a 5 y `figura3_pi2_con_dirigidos.png`;
  - `resumen.md`, con el md5 del oro y de cada JSONL, los sensibles frente a la meta de 140 y qué archivo va a cada tabla del informe.
- **Probado el 21 nov solo en dev, sin leer el oro de test:**
  - `--dev` (los 180) corrió completo en ~16 min, así que test tardaría unos 40; lo más largo es la robustez.
  - Reproduce el AUC-PR de dev (agente 0,49 y 0,73), PI2 (69 % con 26 sensibles) y el escalamiento de `calibracion_e4_v3_qwen3.md`.
  - Una prueba con dev partido en tres (umbrales, "test" y "dirigidos") recorrió las ramas de test: `resultados --incluir-test`, PI2 con los dirigidos y el umbral de SetFit desde su validación cruzada.
  - Prueba en dev: `scripts/evaluar_test.py --dev`, que escribe en `reportes/test_dev/`.

**Qué se reporta:**
- **PI1:** E1, E2, E3, SetFit, XLM-R, reranker y el agente. AUC-PR, F1, P@R95, WSS@95 y ECE, con IC 95 % por bootstrap y McNemar.
- **PI2:** por decisión y por orden, en los sensibles.
- **Ablaciones:**
  - sin perfil;
  - solo título y resumen;
  - sin ReAct (agente sin herramientas frente a ReAct);
  - sin ATT&CK, en CISA y T4.
- **Robustez:** temporal, entre fuentes, idioma y formulación.
- **Calibración y escalamiento** con los umbrales de dev.
- **Control:** las etiquetas de Claude (`claude_test.csv`) frente a las humanas en las mismas 280.

### 4.5 Métricas del nivel 2 — [x] 22 nov (reportes/nivel2.md, con RAGAS)

```
python -m vigilancia.nivel2 metricas --sim data/simulacion_agente data/simulacion --out reportes/nivel2.md
```

### 4.6 Demo y video — [ ]

- `scripts/demo/demo_vivo.ps1`, con las acciones `iniciar`, `subir`, `estado` y `parar`.
- Kit en `data/vivo_demo/`; se comprueba con `scripts/demo/comparar.py`.
- Usar una carpeta limpia de `data/vivo`: archivar la anterior, como se hizo con `data/vivo_18nov_umbrales_viejos/`.
- Necesita el LLM, así que no se corre junto con la cola.

**Front de la demo (21 nov, listo):** `streamlit run demo/app.py`, en `http://localhost:8501/`. Se puede abrir una
pestaña directo, por ejemplo con `?pestana=Resultados`.

| Pestaña | Qué hace |
| --- | --- |
| Consulta | Enlace, archivo o ejemplo de la lista; A y B lado a lado (PI2), con los fragmentos resaltados y la vista previa del correo. Incluye «Solo prompt» (sin LLM) y «Consultas anteriores» (lo ya evaluado, sin volver a evaluar) |
| Vigilancia en vivo | La página local, los comandos, lo que vio, decidió y notificó el agente, el buzón y las correcciones |
| Simulación de 12 semanas | Los dos recorridos y su comparación, el plan semanal del agente y las notificaciones |
| Resultados | Tablas y figuras de `reportes/**/tablas.md`. Test aparece solo cuando exista |

- **Reutiliza sin cambios** `consulta`, `agente`, `simulacion`, `correcciones` y `nivel2`. Solo escribe a través de
  ellos: `data/consultas/consultas.jsonl` y `<carpeta>/correcciones.csv`. Los documentos se suben por la página de `vivo`.
- **Guardas:** si la cola de `scripts/corrida` está activa, no evalúa (lo detecta por el CommandLine). En la simulación,
  oculta por defecto el detalle de los documentos de los 600 y de los 108.
- **Enlaces para probar:** `demo/urls_demo.md` (y `demo/urls_demo.csv`, que lee la app). Son 15, fuera de los 600, de los
  108, de la extra, del dev auxiliar y de las 12 semanas simuladas. Lo esperado lo puso Claude: no es oro. Hay tres pares
  que invierten la decisión entre A y B.
- **Guion del video, lista previa y plan B:** `docs/demo_guion.md`.
- **Probado sin LLM** (21 nov, con la cola corriendo y el LLM apuntado a un puerto vacío): las cuatro pestañas cargan;
  «Solo prompt» funciona con la copia local; «Evaluar» sin LLM dice cómo levantarlo. **Falta** una evaluación real con el
  LLM, el día de grabar, con la cola parada.

### 4.7 Repositorio público e informe — [ ]

- README con instalación, datos y cómo reproducir. Licencias del código y de los datos, según la fuente. Revisar que no queden rutas personales ni datos privados.
- `data/`, `predicciones/` y `anotaciones/*.csv` no se versionan. Decidir con Santiago qué se publica.
- **Informe:** la bitácora (`docs/bitacora_informe.md`) tiene las cifras, decisiones y desviaciones. Desviaciones que hay que reportar:
  - llama.cpp en vez de vLLM;
  - la descarga de la CREG;
  - las etiquetas de Claude (`claude_dev` 40; `claude_test` solo como control);
  - el nivel 2 con ayuda de IA;
  - el recorte de test del 19 nov;
  - `v3_qwen3_razona` descartada por costo.

## 5. Archivos clave

| Qué | Dónde |
|---|---|
| Contexto del proyecto | `CLAUDE.md` |
| Cifras y decisiones | `docs/bitacora_informe.md` |
| Cola de corridas y logs | `scripts/corrida/cola.txt`, `predicciones/logs_corrida/` |
| Oro de dev | `predicciones/oro_dev_consenso.csv`, `vigilancia/oro_dev.py` |
| Anotaciones (no versionadas; respaldo en `anotaciones/respaldo_2026-11-07/`) | `anotaciones/santiago.csv`, `shaiel.csv`, `wilson.csv`, `consenso.csv`, `consenso_test_plantilla.csv` |
| Etiquetas de Claude (aparte) | `anotaciones/claude*.csv`, `data/nivel2/*_claude.csv` |
| Checkpoints de sesiones | `predicciones/logs_corrida/checkpoint_*.md` |
