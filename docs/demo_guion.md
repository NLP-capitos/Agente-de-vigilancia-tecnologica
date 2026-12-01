# Guion del video de la demo (4 a 6 minutos)

El video muestra el agente funcionando en el front de la demo (`demo/app.py`, Streamlit). Siete escenas:

1. una consulta con un enlace real;
2. el mismo documento con A y con B;
3. un documento subido a la página local: detección, evaluación y correo;
4. la corrección humana;
5. la simulación de 12 semanas;
6. los resultados;
7. el cierre.

Todo corre en el PC del proyecto, con el LLM local. Se graba **con la cola de `scripts/corrida` parada**: según el plan de
cierre, el jueves 26 nov (día 7), cuando la cola ya terminó.

## 1. Antes de grabar

Comandos en PowerShell, desde la raíz del repositorio, con el entorno `NLP` activo (`conda activate NLP`).

### Lista de verificación

- [ ] **La cola está parada.** `powershell -ExecutionPolicy Bypass -File scripts/corrida/estado.ps1` no muestra procesos
      vivos. Si hay alguno: `scripts/corrida/parar.ps1`. Tampoco puede estar corriendo SetFit ni XLM-R: la GPU de 4 GB no
      admite dos cosas a la vez.
- [ ] **LLM, página local y agente, desde una carpeta limpia**, en una consola:
      `powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 reiniciar`. Archiva la corrida anterior en
      `data\vivo_<fecha>` (sigue a mano en el front, selector «Carpeta», y sirve de plan B), levanta Qwen3-8B (1 a 3 min),
      la página `http://127.0.0.1:8091/` y el agente, que revisa lo nuevo cada 60 s, y publica 6 documentos del kit.
      Con `iniciar` se continúa la corrida que ya esté en `data\vivo` sin archivarla.
- [ ] **Instantánea** (opcional: abre los enlaces de la simulación y las copias locales en el navegador), en otra consola:
      `python -m http.server 8090 --directory data/instantanea --bind 127.0.0.1`.
- [ ] **Front**, en otra consola: `streamlit run demo/app.py`. Se abre en `http://localhost:8501/`. En la barra lateral
      debe decir «LLM listo» y no debe salir el aviso rojo de la cola.
- [ ] **Calentar el modelo:** una consulta de prueba, por ejemplo el 12 de la lista (cámaras VIVOTEK). Así se ve cuánto
      tarda (unos 15 s la ficha y unos 45 s por perfil).
- [ ] **Resultados pregrabados (plan B):** evaluar antes los seis documentos de los tres pares de `demo/urls_demo.md`
      (1, 5, 3, 6, 4 y 8). Quedan en `data/consultas/consultas.jsonl`. En el video, si hace falta, se muestran con
      «Consultas anteriores → Mostrar sin volver a evaluar», sin esperar.
- [ ] **Internet:** abrir en el navegador un enlace de la lista (por ejemplo, el de CISA). Si un sitio no responde, se marca
      «Usar la copia local de la instantánea».
- [ ] **Pantalla:**
  - tema claro;
  - ventana de al menos 1400 px de ancho, con zoom del 90 %;
  - notificaciones del sistema apagadas;
  - las cuatro pestañas abren bien. Cada una tiene su enlace directo, por ejemplo `http://localhost:8501/?pestana=Resultados`.
- [ ] **Si ya está la evaluación de test** (después del 25 nov), la pestaña Resultados la muestra primero. Si no, muestra
      dev.

## 2. Guion por escenas

Los tiempos son de referencia. Las esperas del LLM se cortan en la edición y se avisa con un rótulo, por ejemplo
«(evaluación: 1 min 40 s)».

### Escena 1. Qué es (0:00–0:25)

**Pantalla:** el título del front y, en la barra lateral, los perfiles A y B desplegados.

**Decir:** «Este agente vigila normativa de la CREG y del CNO, artículos científicos y avisos de ciberseguridad de CISA, y
decide si cada documento le sirve a una empresa. Hay dos perfiles: A, una transmisora y distribuidora con subestaciones y
medidores inteligentes, y B, un generador con un parque solar con baterías y un proyecto eólico. Corre en este PC, con un
modelo de 8 mil millones de parámetros y sin APIs externas.»

### Escena 2. Consulta con un enlace real (0:25–1:40)

**Pantalla:** pestaña **Consulta**.

1. Fuente «Enlace». Se pega el del 1 de la lista, el RTU de Schneider:
   `https://www.cisa.gov/news-events/ics-advisories/icsa-26-169-04`. También sirve «Ejemplo de la lista → 1».
2. Perfiles A y B, y luego **Evaluar con el agente**. La espera se corta.
3. Se muestran las dos tarjetas, A y B lado a lado. En la de A:
   - la decisión;
   - la relevancia y la probabilidad calibrada;
   - las áreas, con su prioridad para ese perfil;
   - el proyecto A1;
   - los fragmentos.
4. Se abre «Lo que leyó el agente, con los fragmentos resaltados».
5. En la tarjeta de A se muestra la **vista previa del correo** al responsable de A1.

**Decir, mientras evalúa:** «El agente lee solo este enlace. Primero hace una ficha del documento sin mirar a la empresa;
después, una nota de 1 a 5 por perfil, con la ficha como dato. La probabilidad sale de los logprobs del dígito y se calibró
con los 180 documentos de desarrollo. Con los umbrales calibrados decide: aceptar, escalar a una persona o descartar.»

**Decir, con el resultado:** «Es una RTU de subestación: para la empresa de redes es prioritaria, toca su proyecto de
subestaciones digitales y se le avisa a su responsable. Para el generador es un equipo de red que no tiene. Los fragmentos
son citas literales: el agente cita y el código verifica que estén en el documento.»

Si la nota del agente no coincide con lo esperado de la lista, se dice tal cual: «aquí el agente se equivoca o duda; para
eso está escalar». Lo esperado lo puso Claude, no es oro.

### Escena 3. El mismo tipo de documento, otro perfil (1:40–2:20)

**Pantalla:** «Ejemplo de la lista → 5. Nordex NC2», el SCADA de parques eólicos. Se evalúa, o se muestra desde
«Consultas anteriores» si se pregrabó.

**Decir:** «Otro aviso de CISA, ahora del SCADA de un parque eólico. La decisión se invierte: para el generador es su
proyecto eólico; para la empresa de redes no aplica. Eso mide la segunda pregunta de investigación: si al cambiar el perfil
la decisión cambia en la dirección correcta. En desarrollo pasa en el 69 % de los documentos sensibles; sin el perfil,
en el 27 %.» Son las cifras de dev; si ya está test, se leen las de la pestaña Resultados.

Opcional, 10 s: el 13, la resolución de gas de Yaguará. Se descarta para los dos perfiles: es normativa de gas.

### Escena 4. Vigilancia en vivo: subir, detectar, evaluar y avisar (2:20–3:30)

**Pantalla:**

1. Pestaña **Vigilancia en vivo** → «Abrir la página para subir documentos». Se abre `http://127.0.0.1:8091/`.
2. En la página se sube `data/vivo_demo/documentos/05_cno-acuerdo-1827.txt`, clase «Acuerdo CNO». Aparece «Publicado».
   Es un acuerdo de pruebas de plantas eólicas y solares: lo esperado es «solo B».
3. De vuelta en el front, se activa «Refrescar cada 10 s». El documento aparece en la tabla como «pendiente». En el
   siguiente ciclo cambia a la decisión de cada perfil, aparece la notificación y llega el correo al buzón local. Se abre
   el correo. Las esperas se cortan: un ciclo con un documento nuevo tarda unos 3 minutos por perfil.

**Decir:** «Aquí el agente vigila en continuo. Alguien publica un documento en la página. Cada minuto, el agente revisa solo
lo nuevo, con un presupuesto de páginas y solo en las fuentes de su lista blanca. Primero filtra por el título, luego lee y
evalúa. Si acepta o escala, le escribe al responsable del proyecto. El correo queda en un buzón local; no sale nada a
internet.»

### Escena 5. Corrección humana (3:30–3:55)

**Pantalla:** en la misma pestaña, «Confirmación o corrección humana»:

1. se elige la notificación;
2. se escribe el nombre de quien revisa;
3. «Corregir», y se cambia, por ejemplo, el proyecto o la decisión;
4. **Registrar**. La tabla de resumen pasa a «Revisadas 1, Corregidas 1».

**Decir:** «El responsable confirma o corrige cada aviso: la decisión, el proyecto y a quién debía llegar. Queda registrado
para ajustar el perfil y los umbrales. Las métricas no cambian: se miden contra las etiquetas humanas.»

### Escena 6. Simulación de 12 semanas (3:55–4:50)

**Pantalla:** pestaña **Simulación de 12 semanas**.

1. Las gráficas de alertas y de páginas por semana, del recorrido del agente y del fijo.
2. La tabla «Comparación de los recorridos»: páginas, alertas y páginas por alerta.
3. «Una semana por dentro», por ejemplo la 2026-S28 con el perfil A: el plan del agente («cno → cisa → …») y sus decisiones
   de seguir o detenerse.
4. Una notificación, con su justificación, sus fragmentos y su correo.

**Decir:** «Para medir la vigilancia continua, el agente corrió 12 semanas sobre una copia local de las fuentes. Cada
semana veía solo lo publicado hasta ese domingo. En el recorrido del agente, el modelo decide qué fuentes revisar y cuándo
parar. Se compara con un recorrido fijo que las revisa todas: cuántas páginas gasta por alerta y qué encuentra cada uno.»

### Escena 7. Resultados y cierre (4:50–5:40)

**Pantalla:** pestaña **Resultados**.

1. Las cifras del agente: AUC-PR y F1 por perfil, y PI2.
2. La figura 1 (precisión–exhaustividad) y la figura 3 (PI2).
3. La tabla de ablaciones.

**Decir:** «Frente a las líneas base, que son palabras clave, TF-IDF, similitud semántica, SetFit, XLM-R y un reranker, el
agente…» Aquí se leen las cifras de la pantalla. Si es dev, se dice que test se evalúa una sola vez, al final. «Sin el
perfil, la decisión casi no cambia entre A y B: el perfil es lo que hace que funcione.»

**Cierre:** «Todo es local y reproducible: el código, los perfiles, la guía de anotación y los comandos están en el
repositorio.»

## 3. Plan B, si algo falla

| Qué falla | Qué hacer |
| --- | --- |
| El LLM no arranca o se demora mucho | Mostrar las consultas pregrabadas («Consultas anteriores»). Para explicar qué lee el modelo, «Solo prompt», que no lo necesita. En vivo, elegir la carpeta archivada (`vivo_<fecha>`), que ya tiene documentos, decisiones y correos |
| Un enlace no responde | Marcar «Usar la copia local de la instantánea»: es la misma página, ya descargada |
| El agente en vivo tarda en detectar | Seguir grabando y cortar la espera. Si se acaba el tiempo, mostrar la carpeta archivada. En consola: `demo_vivo.ps1 estado` |
| La página local no sube el archivo | `demo_vivo.ps1 subir` sube los 12 del kit. También sirve «Subir un documento desde aquí», en el front |
| El front no abre | En consola: `python -m vigilancia.consulta <enlace> --perfiles A,B`, `demo_vivo.ps1 estado`, y las figuras de `reportes/resultados_devcons/dev/` |
| Se acaba la memoria de la GPU | `demo_vivo.ps1 parar`. Revisar con `estado.ps1` que no quede nada de la cola, y volver a `iniciar` |
| Test todavía no está | Mostrar dev y decirlo |

## 4. Después de grabar

- `powershell -ExecutionPolicy Bypass -File scripts/demo/demo_vivo.ps1 parar`: apaga el LLM, la página y el agente.
- Ctrl+C en las consolas del front y de la instantánea.
- Si la cola tenía algo pendiente, se retoma con `scripts/corrida/lanzar.ps1`.
- Lo que la demo deja en `data/` no se versiona y no toca ninguna métrica:
  - `data/consultas/consultas.jsonl`;
  - `data/vivo/`, con sus correos y `correcciones.csv`.
