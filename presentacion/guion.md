# Guion del video final (20 minutos)

Video de la entrega final de ISIS-4221 (PLN, Uniandes, 2026-2). Hablan los tres integrantes. Las diapositivas están en
`presentacion/presentacion.pdf` (22 diapositivas, 16:9).

- **Duración total prevista: 19 min 45 s.** El curso pide 20 minutos. Si en el ensayo se pasa, se recorta primero el
  segmento de demo y después las diapositivas 14 y 20.
- **Qué decir:** los puntos de cada diapositiva son una guía, no un texto para leer. Cada quien lo dice con sus palabras.
  Las cifras sí se dicen tal como están en la diapositiva.

## 1. Reparto

Tres bloques seguidos, uno por persona, para que la grabación tenga solo dos cambios de voz. Para cambiar el reparto, basta
con cambiar los nombres en esta tabla y en los encabezados de la sección 3.

| Bloque | Diapositivas | Quién | Tiempo |
| --- | --- | --- | --- |
| Introducción y datos | 1 a 7 | **Shaiel** | 6:05 |
| Métodos, agente y demo | 8 a 12, más el segmento de demo | **Santiago** | 6:15 |
| Resultados y conclusiones | 13 a 22 | **Wilson** | 7:25 |

Si el bloque de Wilson queda largo en el ensayo, Shaiel puede tomar la diapositiva 20 (limitaciones y ética) y decirla
después de la 19. La demo la hace Santiago porque el LLM y el front corren en su PC.

## 2. Cómo grabar y subir

### Antes de grabar

1. **Ensayo con cronómetro**, una vez completo. Cada bloque debe quedar cerca de su tiempo.
2. **La demo se graba aparte**, el mismo día, siguiendo `docs/demo_guion.md` (sección 1, "Antes de grabar"): cola parada,
   LLM arriba, front en `http://localhost:8501/` y consultas pregrabadas para no esperar al modelo. En el video final se
   inserta después de la diapositiva 12. Si se prefiere hacerla en vivo dentro de la reunión, usar «Consultas anteriores →
   Mostrar sin volver a evaluar» para no esperar al modelo (cerca de un minuto por perfil).
3. **Las diapositivas** se abren en pantalla completa (en Adobe Reader, Ctrl+L; en SumatraPDF, F5).

### Grabación (Zoom o Teams)

1. Una reunión con los tres, cámaras encendidas.
2. **Santiago comparte la pantalla** con el PDF en pantalla completa y pasa las diapositivas; quien habla dice
   "siguiente" o pide el control remoto (Zoom: «Solicitar control remoto»).
3. Grabar:
   - **Zoom:** «Grabar → Grabar en este equipo». Al cerrar la reunión, Zoom convierte el archivo a `.mp4` (queda en
     `Documentos\Zoom`).
   - **Teams:** «Más → Iniciar grabación». El `.mp4` queda en el chat de la reunión (OneDrive); se descarga desde ahí.
4. Shaiel abre presentando a los tres. Cada persona deja la cámara encendida mientras habla, para que se vea que
   participan todos.
5. Para insertar la demo grabada aparte, cualquier editor sirve (Clipchamp, que viene con Windows, o el editor de YouTube).

### Subir a YouTube como no listado

1. YouTube Studio → **Crear → Subir videos** → elegir el `.mp4`.
2. **Título:** "Agente de vigilancia tecnológica para el sector eléctrico colombiano (ISIS-4221, Uniandes)".
   **Descripción:** integrantes, curso, profesores y el enlace al repositorio.
3. Público: «No, no es contenido creado para niños».
4. **Visibilidad: No listado** → Guardar. Copiar el enlace.
5. Pegar el enlace en:
   - el `README.md` del repositorio;
   - la entrega en Bloque Neón;
   - la diapositiva 22: en `presentacion.tex`, reemplazar `\pendiente{enlace de YouTube}` (y los otros dos
     `\pendiente{...}` cuando estén el repositorio y los datos) y volver a compilar con
     `latexmk -pdf presentacion.tex` desde `presentacion/`.
6. Abrir el enlace en una ventana de incógnito para comprobar que se ve sin iniciar sesión.

## 3. Guion por diapositiva

Los tiempos son de referencia. Entre corchetes, el tiempo acumulado al terminar la diapositiva.

### Bloque 1. Shaiel: introducción y datos (6:05)

**1. Portada** (0:30) [0:30]
- Saludo. "Somos Shaiel Jiménez, Santiago Gomez y Wilson Benavides, del curso de Procesamiento de Lenguaje Natural con
  los profesores Rubén Manrique y Sandra Rueda."
- Una frase de qué es: un agente que lee normas, artículos y avisos de seguridad y decide si le sirven a una empresa
  eléctrica, según su perfil.
- Cómo va el video: yo cuento el problema y los datos, Santiago el método y la demo, Wilson los resultados.

**2. Problema y motivación** (1:00) [1:30]
- Vigilancia tecnológica: seguir normas, tecnologías y vulnerabilidades de los equipos que la empresa opera.
- Hay demasiado que leer: CISA pasó de 224 avisos de control industrial en 2019 a 506 en 2025.
- Las palabras clave no alcanzan; un filtro estricto pierde cosas y uno permisivo inunda de alertas.
- La idea clave: la relevancia depende de quién lee. Por eso el perfil de la empresa es una entrada del sistema.

**3. Objetivo** (0:55) [2:25]
- Un agente con un LLM local: pesos abiertos, máximo 8.000 millones de parámetros, en un PC con GPU de 4 GB, sin APIs
  externas.
- Seis salidas por documento y perfil. La que más importa: la decisión de aceptar, descartar o escalar a una persona.
- Tres modos: vigilancia continua, aviso al responsable y consulta bajo demanda.
- Lo comparamos con seis líneas base sobre 600 documentos anotados a mano, y en una simulación de 12 semanas.

**4. Perfiles A y B** (1:00) [3:25]
- Dos empresas ficticias, a propósito muy distintas. A: transmisión y distribución, con subestaciones y medidores.
  B: generador con un parque solar con baterías y un proyecto eólico.
- Cada uno tiene dos proyectos y un responsable a quien se le avisa.
- La tabla: cada área es prioritaria, secundaria o sin interés para cada perfil. Ejemplo: generación no le interesa a A
  y es prioritaria para B.
- La regla corta que usamos todo el proyecto: A = redes, B = plantas.

**5. Preguntas de investigación** (0:50) [4:15]
- PI1: ¿el agente le gana a las líneas base?
- PI2: si cambio el perfil de A a B, ¿la decisión cambia hacia el lado correcto? Se mide en los documentos sensibles:
  relevantes para uno y no para el otro.
- PI3: en vigilancia continua, ¿cuántas páginas cuesta encontrar lo importante, se avisa a la persona correcta y las
  justificaciones dicen la verdad sobre el documento?

**6. Corpus** (0:45) [5:00]
- 17.509 documentos públicos de seis fuentes; 7.046 en español.
- Normativa de la CREG y el CNO, artículos de revistas colombianas, arXiv y OpenAlex, y avisos de CISA.
- Por qué CISA: Colombia no publica avisos equivalentes en texto, y casi todos los equipos se usan en todo el mundo.
- La normativa de gas se dejó a propósito como negativo difícil: habla igual que la eléctrica.

**7. Muestra, acuerdo y oro** (1:05) [6:05]
- 600 documentos estratificados: dev de 180 y test de 420. Las métricas se ponderan por el diseño de la muestra.
- Más un lote de 108 documentos sensibles: así llegamos a 157 sensibles, por encima de la meta de 140.
- La pregunta de la escala: ¿a quién de la empresa se le reenvía el documento? Relevante es 4 o 5.
- El piloto salió con acuerdo muy bajo (kappa de 0,10 y 0,24) y eso nos llevó a la guía v2. En test el kappa quedó en
  0,49 y 0,59, medido antes del consenso. La escala completa sí tiene buen acuerdo: el desacuerdo está entre el 3 y el 4.
- El oro de test es 100 % humano. Las etiquetas de Claude van siempre aparte y se declaran.
- *Pasa la palabra a Santiago.*

### Bloque 2. Santiago: métodos, agente y demo (6:15)

**8. Enfoques comparados** (0:55) [7:00]
- Tres líneas base simples: palabras clave, TF-IDF con regresión logística y similitud semántica con e5.
- Tres fuertes, que pidió el profesor: un reranker, SetFit y XLM-R. SetFit y XLM-R se entrenan con el oro de dev y
  etiquetas de Claude.
- La columna "Perfil": unos reciben el perfil como texto y otros lo aprenden de las etiquetas.
- El agente no se entrena: el prompt se eligió en dev.

**9. El agente** (1:00) [8:00]
- Por qué dos pasos: en el piloto, si el perfil estaba desde el principio, el modelo veía cada equipo como propio.
- Paso 1, una ficha del documento sin mirar la empresa. Paso 2, una nota de 1 a 5 por perfil, con la ficha como dato.
- La probabilidad de relevante sale de los logprobs del dígito de la nota: P(4) + P(5).
- Los fragmentos que cita se buscan tal cual en el texto; si no están, se descartan.
- Todo en local: Qwen3-8B cuantizado, en llama.cpp, en una GPU de 4 GB.

**10. Arquitectura** (0:45) [8:45]
- Recorrer el diagrama de izquierda a derecha: documento, lectura, ficha, nota, probabilidad calibrada y decisión.
- Arriba entran el perfil y los umbrales; abajo salen la justificación y el correo al responsable.
- Dos umbrales: acepta arriba, descarta abajo y escala en el medio. Se eligieron con costos fijados antes de test: un
  falso negativo cuesta 10, una falsa alarma 3 y escalar 1.

**11. Configuración experimental** (0:50) [9:35]
- Todo se decide en dev: versión del prompt, calibración y umbrales.
- Regla fijada de antemano: una versión nueva solo reemplaza a la vigente si gana con McNemar. Ninguna lo logró, así que
  quedó v3 con Qwen3.
- Test se evaluó una sola vez, el 22 de noviembre, con todo congelado.
- Métricas con intervalos de confianza. El agente y las ablaciones en test tomaron unas 38 horas de PC.

**12. Demostración** (0:15 la diapositiva, 2:30 el segmento) [12:20]
- En la diapositiva: "Dos pares de documentos que muestran el cambio de perfil: el RTU de Schneider, que A acepta y B
  descarta, y el acuerdo 2152 del CNO, que es al revés."
- **Segmento de demo (2:30), grabado aparte o en vivo.** Guion completo en `docs/demo_guion.md`; versión corta:
  1. (0:50) Pestaña Consulta, enlace de CISA `icsa-26-169-04` (RTU de Schneider), perfiles A y B. Mostrar las dos
     tarjetas: A acepta, B descarta. Abrir "Lo que leyó el agente" con los fragmentos resaltados y la vista previa del
     correo al responsable de A1.
  2. (0:30) El acuerdo CNO 2152 (ejemplo 7 de `demo/urls_demo.md`): ahora A descarta y B acepta. Decir que eso es lo que
     mide PI2. Se usa este par y no el de Nordex de `docs/demo_guion.md`, que en la prueba del front no dio lo esperado.
  3. (0:45) Vigilancia en vivo: subir un documento a la página local, el agente lo detecta, lo evalúa y escribe el correo
     al buzón local. Cortar las esperas.
  4. (0:25) Simulación de 12 semanas: "una semana por dentro", con el plan del agente y una notificación.
- Si el agente se equivoca en la demo, se dice tal cual: para eso está escalar.
- *Pasa la palabra a Wilson.*

### Bloque 3. Wilson: resultados y conclusiones (7:25)

**13. PI1, tabla principal** (1:00) [13:20]
- Test, 420 documentos, con todo fijado en dev.
- El agente tiene el mejor F1 y AUC-PR en los dos perfiles: F1 de 0,73 en A y 0,55 en B. La mejor línea base llega a
  0,32 en A y 0,45 en B.
- **Decirlo con cuidado:** en A acierta más que todas con significancia, salvo SetFit. En B no supera con significancia
  a E3 ni a SetFit: la ventaja en F1 y AUC-PR no se traduce en más aciertos por decisión.
- Hay 35 relevantes en A y 45 en B, así que los intervalos son anchos.

**14. Curvas de precisión y exhaustividad** (0:40) [14:00]
- Sin ponderar el agente sigue primero, pero en B las líneas base quedan más cerca.
- Con el segundo umbral, el de exhaustividad alta, el agente encuentra todos los relevantes de test.
- La probabilidad del agente ya sale bien calibrada (ECE de 0,03 y 0,04).

**15. PI2** (0:50) [14:50]
- En los documentos sensibles, el agente cambia hacia el lado correcto en el 68 % (69 % con el lote dirigido). La
  mejor línea base, SetFit, llega a 47 % y 60 %.
- Por orden, comparando solo los puntajes, llega al 92 %.
- Sin el perfil cae a 14 %: es la prueba de que el agente usa el perfil y no solo el tema.

**16. Ablaciones** (0:50) [15:40]
- Quitar el perfil es lo que más daña: el F1 baja en los dos perfiles y PI2 cae de 68 % a 14 %.
- ReAct, el agente con herramientas, no mejora: en A empeora y cuesta 50 % más de páginas.
- El contexto de ATT&CK tampoco aporta.
- Leer solo título y resumen empeora A y deja B igual.

**17. Calibración y escalamiento** (0:40) [16:20]
- La calibración mejora en B y en A queda igual.
- Escalando entre el 6 y el 10 % de los documentos a una persona se recupera el 86 al 87 % de los relevantes.
- El umbral de A es frágil: salió de solo 19 relevantes de dev.

**18. PI3, vigilancia continua** (1:00) [17:20]
- 12 semanas simuladas, 40 páginas por perfil y semana. Dos recorridos: el agente elige las fuentes o las revisa todas.
- Con el recorrido fijo encuentra el 64 % de los relevantes de A y el 74 % de B.
- El hallazgo a contar: cuando el agente elige dónde buscar, en B cae al 23 %, porque deja de revisar las fuentes
  donde estaban los relevantes.
- Cuando avisa, casi siempre es a la persona correcta. Las justificaciones son fieles en el 91 %.
- Ojo: el pool y la fidelidad los revisaron dos instancias de Claude, con autorización; decirlo.

**19. Análisis de errores** (0:45) [18:05]
- 59 errores en test; analizamos 50.
- Casi todos están en el corte entre 3 y 4, el mismo en el que las personas discrepan.
- El área prioritaria arrastra la nota: "regulación es prioritaria para B" basta para un 4, aunque sea un taller.
- En CISA, el problema es la ficha: el aviso no dice dónde se usa el equipo y el modelo adivina.

**20. Limitaciones y ética** (0:40) [18:45]
- Pocos relevantes y acuerdo humano moderado: eso pone un techo.
- El nivel 2 depende de revisores LLM.
- Ética: ningún LLM etiquetó la evaluación; todo corre local; datos públicos con licencias documentadas; en seguridad,
  el agente es un apoyo y escala lo dudoso.

**21. Conclusiones y trabajo futuro** (0:45) [19:30]
- El agente es el mejor enfoque, con la salvedad de B frente a E3 y SetFit.
- El perfil explícito es lo que lo hace funcionar; más agencia, más reglas y más ejemplos no ayudaron.
- Corre en una GPU de 4 GB, en cerca de un minuto por documento y perfil.
- Siguiente paso: un catálogo de equipos para la ficha de CISA y una mejor elección de fuentes.

**22. Cierre** (0:15) [19:45]
- "El código, los datos y el video están en estos enlaces. Gracias." Los tres en cámara para despedirse.

## 4. Lista de verificación final

- [ ] Ensayo con cronómetro: menos de 20 minutos.
- [ ] Se ven y se oyen los tres integrantes.
- [ ] La demo muestra el RTU de Schneider (A acepta, B descarta) y el acuerdo CNO 2152 (A descarta, B acepta).
- [ ] En PI1 se dice que en B el agente no supera con significancia a E3 ni a SetFit.
- [ ] Video en YouTube como **no listado**, enlace probado en incógnito.
- [ ] Enlaces del repositorio, el video y los datos en la diapositiva 22, en el README y en la entrega; PDF recompilado.
