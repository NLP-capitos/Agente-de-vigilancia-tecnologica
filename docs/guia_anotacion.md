# Guía de anotación v2

Versión del 20 de octubre de 2026, confirmada por el equipo. Reemplaza a la v1, que se usó en el piloto de 60 documentos. Los cambios y lo que los motivó están en la sección 8. Se usa desde el bloque dev en adelante.

## 1. Qué se anota

Para cada documento se llenan cuatro campos en la app:

| Campo | Qué es | Depende del perfil |
| --- | --- | --- |
| Relevancia para A | 1 a 5 | Sí |
| Relevancia para B | 1 a 5 | Sí |
| Áreas | T1–T6, varias o ninguna: de qué trata el documento | No |
| Tipo de hallazgo | Uno solo, o `ninguno` | No |

Además: **duda** (casilla) y **notas** (texto libre).

Las dos empresas, en una línea. **No las confundas: en el piloto hubo documentos con A y B invertidos.**

- **A = REDES.** Transmite y distribuye electricidad. Tiene subestaciones, líneas y medidores. **No tiene plantas.** Proyectos: A1 digitalizar subestaciones (IEC 61850, relés digitales, telecontrol) y A2 medidores inteligentes (AMI) y reducción de pérdidas.
- **B = PLANTAS.** Genera electricidad con un parque solar con baterías y un parque eólico. **No tiene redes de distribución.** Proyectos: B1 solar con baterías y B2 eólico.

| Área | A | B |
| --- | --- | --- |
| T1 Generación y renovables | – | P |
| T2 Transmisión, distribución y redes | P | S |
| T3 Almacenamiento | S | P |
| T4 Ciberseguridad OT e ICS | P | S |
| T5 Operación, digitalización y mantenimiento | P | S |
| T6 Regulación y mercado | S | P |

P = prioritaria, S = secundaria, – = no le interesa.

## 2. Relevancia (1 a 5)

La pregunta de fondo es: **¿a quién de la empresa le reenviaría este documento, y qué haría esa persona con él?**

| Nivel | Nombre | Cuándo |
| --- | --- | --- |
| **5** | Muy relevante | Toca directamente uno de sus **proyectos** o un área **P**, y la empresa **tiene que hacer algo**: cumplir una norma nueva, parchar un equipo que usa, presentarse a una subasta |
| **4** | Relevante | Puedo **nombrar a la persona** a quien se lo reenvío (responsable de A1, A2, B1 o B2, o el área de regulación o de ciberseguridad) y le sirve para su trabajo, aunque no tenga que actuar ya |
| **3** | Posiblemente relevante | Es del tema de la empresa, pero no sé a quién mandárselo o no le cambiaría nada: investigación de laboratorio, equipo genérico, tecnología a escala pequeña |
| **2** | Marginal | Es del sector eléctrico o de energía, pero no le sirve a esta empresa: es del negocio de la otra, es un acto de otra empresa o es una tecnología que no usa |
| **1** | No relevante | Nada que ver: otro sector (salud, agua, construcción, minería, gas), o un tema sin relación con la electricidad |

**La línea que más importa es entre 3 y 4.** En la evaluación, 4 y 5 cuentan como "relevante". La prueba es el reenvío: **si no puedes nombrar a quién se lo mandas, es 3 o menos.**

### Reglas

1. **Califica A y B por separado**, como si cada una fuera la única empresa.
2. **Un documento que solo trata un área "–" del perfil** (plantas de generación, para A) llega como máximo a **2**.
3. **Un 5 exige un área P o un proyecto.** Si el documento solo toca áreas S, llega como máximo a 4.
4. **Actos particulares de otra empresa: 2** para el perfil a cuyo negocio pertenecen, y **1** para el otro. Las empresas A y B son ficticias, así que ningún acto particular es de ellas. Se reconocen por el título:
   - "Por la cual se **resuelve el recurso de reposición interpuesto por** [empresa]…"
   - "…**para el mercado de comercialización atendido por** [empresa]…" o "…**solicitud presentada por** [empresa]…"
   - "Por la cual se **actualiza el Costo Anual por el uso de los activos** de [empresa / nivel de tensión de un operador]…"
   - "Por el cual se **aprueban los resultados de las pruebas** de la planta [nombre]…", o se amplía un plazo a una central.
   - Circulares que responden a una comunicación o radicado de una empresa.

   Excepción: si el acto fija un **criterio general** que aplica a todos ("criterios generales", "metodología", "procedimiento"), califícalo como norma general.
5. **Normativa solo de gas natural, GLP o combustibles líquidos**: **1** para ambas.
6. **Avisos de ciberseguridad (CISA)**: la nota depende del **tipo de equipo** afectado. Supón que la empresa puede tener equipos de cualquier fabricante grande.

   | Tipo de equipo | Ejemplos | A | B |
   | --- | --- | --- | --- |
   | **De redes eléctricas** | Relés de protección, IED, RTU, gateways IEC 61850, SCADA/EMS/DMS de empresas eléctricas, medidores inteligentes | **4–5** (5 si es de subestación o medición: A1, A2) | 3 |
   | **De generación renovable** | Inversores solares, controladores de parque, turbinas eólicas, sistemas de baterías (BMS), plataformas de monitoreo solar | 2 | **4–5** (5 si es de escala de parque) |
   | **Automatización industrial genérica** | PLC, HMI, software de programación de PLC, switches o firewalls industriales, DCS de procesos, servidores OPC | 3 | 3 |
   | **Software de diseño o de oficina técnica** | Herramientas de diseño, ingeniería o gestión documental | 2 | 2 |
   | **De otro sector** | Equipos médicos, de agua, de edificios, cámaras, vehículos | 1 | 1 |

   - Un equipo **residencial o doméstico** del mismo tipo baja un nivel.
   - Un equipo genérico sube a 4 solo si el aviso dice expresamente que se usa en subestaciones o plantas eléctricas.
7. **Investigación (arXiv, revistas, OpenAlex)**:
   - Aplicable a los activos o proyectos del perfil: **4**.
   - Del área del perfil, pero teórica, de laboratorio, a escala pequeña (residencial, microrredes aisladas, menos de 1 MW) o en un contexto muy distinto: **3**.
   - **Tecnología que la empresa no tiene ni planea** (para B: hidrógeno, biomasa, biocombustibles, geotermia, nuclear, térmicas e hidroeléctricas; para ambas: vehículos eléctricos): **2**.
   - Otro tema: **1**.
   - El 5 casi nunca aplica a investigación: solo si el proyecto podría usar el resultado ya.
8. **Fecha**: califica el documento como si acabara de publicarse. No averigües si una norma fue derogada.
9. **Idioma**: no cambia la nota.
10. **Proyectos de resolución**: se califican igual que la norma que proponen.
11. **Pruebas y parámetros de plantas (CNO)**: son del negocio de **B** (2 para A). Para B dependen de la tecnología: si son de plantas solares, eólicas o de baterías, aplica la regla general; si son de térmicas o hidroeléctricas (consumo térmico, series hidrológicas), son 2 para B.

## 3. Áreas (T1–T6)

Marca las áreas de las que **trata** el documento, no las que solo menciona de pasada. **Las áreas no dependen del perfil**: se marcan una sola vez. Un documento puede tener varias áreas, o ninguna si es de otro sector.

| Área | Se marca cuando el documento trata de… | No se marca por… |
| --- | --- | --- |
| T1 | Producir electricidad: plantas (solar, eólica, hidráulica, térmica), FNCER, subastas de generación, cargo por confiabilidad | Mencionar "energía" en general; producir combustibles (hidrógeno, biocombustibles) si no se usan para generar electricidad |
| T2 | Subestaciones, líneas, redes de transmisión o distribución, conexión a la red, calidad del servicio, pérdidas, medición (AMI), cargos por uso de la red | Mencionar el "SIN" de pasada |
| T3 | Almacenamiento **estacionario**: baterías y otros sistemas conectados a la red o a una planta | Baterías de vehículos, celulares o portátiles, ni la minería o los materiales de baterías, salvo que el documento hable expresamente de almacenamiento en la red |
| T4 | Ciberseguridad de sistemas de control (SCADA, RTU, relés, inversores, PLC): vulnerabilidades, ataques, incidentes | Seguridad física o informática de oficina |
| T5 | Operación y mantenimiento: procedimientos y pruebas técnicas, monitoreo, pronóstico, analítica o IA aplicada a la operación eléctrica | Software o IA genéricos sin aplicación a la operación eléctrica |
| T6 | Regulación (CREG, MinEnergía, UPME), tarifas, remuneración, cargos, mercado mayorista | Un acuerdo técnico del CNO, salvo que trate del mercado |

Reglas prácticas por fuente:

- **CISA**: siempre T4, más el área del equipo: T2 para equipos de redes eléctricas, T1 para inversores o turbinas, T3 para sistemas de baterías. Los equipos industriales genéricos llevan solo T4.
- **CREG**: siempre T6, más el área del tema que regulan. Lo de gas lleva solo T6.
- **CNO**: siempre T5 (son procedimientos técnicos de operación), más el área del tema. **No lleva T6.**

**Palabras técnicas que confunden** (API, software, nube, IA): ignora la palabra y pregúntate qué sistema está en juego.
- Si no hay nada eléctrico en juego, no lleva área.
- Si hay algo eléctrico: si lo atacan es T4; si lo operan o monitorean, T5; si lo regulan, T6.

## 4. Tipo de hallazgo

Uno solo. **Si las dos notas de relevancia son 1 o 2, es `ninguno`**: la app no deja guardar otra cosa. **Si alguna nota es 3 o más, hay que elegir un tipo.**

| Tipo | Cuándo |
| --- | --- |
| `cambio_regulatorio` | Una norma, procedimiento o criterio nuevo o modificado, o un proyecto de norma publicado para comentarios |
| `oportunidad` | Abre una ventana para participar: subasta, convocatoria, asignación de capacidad o incentivo con plazo para postularse |
| `vulnerabilidad_amenaza` | Una vulnerabilidad, ataque o amenaza a sistemas de control |
| `resultado_investigacion` | Artículo cuyo aporte principal es un método, modelo, análisis, simulación o medición |
| `nueva_tecnologia` | El aporte principal es un dispositivo, sistema o prototipo construido, o una revisión del estado de una tecnología emergente |

Un estudio contratado por la CREG para preparar una norma es `cambio_regulatorio`.

## 5. Cómo trabajar

- **Lee primero el título y el resumen.** En normativa, si no queda claro, busca la parte resolutiva ("RESUELVE", "Artículo 1"). Usa el enlace al original solo si el texto de la app no alcanza.
- **Antes de poner la nota, di en voz baja: "A = redes, B = plantas".**
- **Tiempo**: entre 1 y 2 minutos por documento. Si a los 3 minutos sigues sin decidir, pon tu mejor nota y marca **duda**.
- **Marca duda** cuando dudes entre 3 y 4, cuando el documento no encaje en esta guía, o cuando el texto esté cortado o ilegible. Escribe en **notas** el porqué.
- **No hables de los documentos con los otros anotadores** hasta que todos terminen el bloque.
- **No uses un LLM** para decidir tu nota. Tus etiquetas tienen que ser humanas, porque con ellas se evalúa el agente, que también es un LLM.

## 6. Ejemplos

Estos documentos son del corpus, pero **no** están entre los 600 que se anotan ni en la muestra extra de 200.

| Documento | A | B | Áreas | Tipo | Por qué |
| --- | --- | --- | --- | --- | --- |
| `cisa:icsa-25-135-05` Siemens SIPROTEC y SICAM: falla de autenticación en relés de protección | **5** | 3 | T4, T2 | vulnerabilidad_amenaza | Equipo de redes eléctricas, de subestación (A1) |
| `cno:acuerdo-2088` Procedimiento de reporte de incidentes cibernéticos y MISP | **5** | **4** | T4, T5 | cambio_regulatorio | Obligatorio para ambas. Para B, T4 es S, así que llega a 4 (regla 3) |
| `cisa:icsa-26-160-02` Inversores KACO blueplanet: credenciales derivables del número de serie | 2 | **5** | T4, T1 | vulnerabilidad_amenaza | Equipo de generación renovable de escala de parque (B1) |
| `cisa:icsa-25-105-04` Growatt Cloud: por su API se pueden consultar usuarios, plantas y equipos sin contraseña | 2 | **4** | T4, T1 | vulnerabilidad_amenaza | Plataforma de monitoreo solar. Growatt es sobre todo residencial y comercial: no llega a 5 |
| `creg:resolucion-0140-2017` Precio marginal de escasez del cargo por confiabilidad | 2 | **5** | T6, T1 | cambio_regulatorio | B: cambia los ingresos de su generación (T6 P). A: mercado de generación |
| `cno:acuerdo-2221` Procedimiento de pruebas de control potencia/frecuencia de plantas eólicas y solares | 2 | **5** | T5, T1 | cambio_regulatorio | B: sus dos plantas deben pasar estas pruebas (regla 11) |
| `creg:resolucion-0070-2021` Ajustes a la norma de sistemas de almacenamiento (CREG 098 de 2019) | **4** | **4** | T3, T2, T6 | cambio_regulatorio | Baterías como activo de red: le sirve a regulación en ambas. No toca un proyecto de forma directa |
| `creg:circular-0003-2020` Estudio para la implementación de la medición avanzada (AMI) | **4** | 2 | T2, T6 | cambio_regulatorio | A: se lo reenvía al responsable de A2, pero es un estudio, no una norma. B: no distribuye |
| `revistas:ingeinv-25222` Algoritmo evolutivo para planear inversiones en distribución | **4** | 1 | T2 | resultado_investigacion | A: aplicable a su red de distribución |
| `revistas:dyna-59541` Pronóstico probabilístico de generación eólica de corto plazo | 2 | **4** | T1, T5 | resultado_investigacion | B: aplicable a su parque eólico (B2) |
| `arxiv:2303.18136` Ataques adversarios contra sistemas de predicción de fallas en redes inteligentes | 3 | 2 | T4, T5, T2 | resultado_investigacion | A: tema suyo, pero investigación lejos de aplicarse |
| `openalex:W7168928608` Evaluación de pronóstico de demanda a un día sin fuga de datos | 3 | 2 | T5 | resultado_investigacion | A: aporte metodológico; no sabría a quién mandárselo |
| `arxiv:2512.24686` BatteryAgent: diagnóstico de fallas en baterías de litio con un LLM | 2 | 3 | T3, T5 | resultado_investigacion | B: baterías, pero de laboratorio y general |
| `cisa:icsa-25-219-07` Inversores EG4: firmware malicioso y toma de control | 2 | 3 | T4, T1 | vulnerabilidad_amenaza | Inversores residenciales: bajan un nivel (regla 6) |
| `creg:resolucion-0137-2019` Variables de ingreso de distribución de la Empresa de Energía del Pacífico | 2 | 1 | T6, T2 | ninguno | Acto particular de distribución de otra empresa (regla 4) |
| `cno:acuerdo-2224` Resultados de pruebas de la planta solar Escobal 3 | 1 | 2 | T1, T5 | ninguno | Acto particular de otra planta (regla 4) |
| `cno:acuerdo-2203` Ampliación de plazo de la serie hidrológica de la central Bajo Anchicayá | 1 | 1 | T1, T5 | ninguno | Acto particular de una hidroeléctrica: tecnología que B no tiene (reglas 4 y 11) |
| `creg:resolucion-0173-2020` Cargo de distribución de GLP en Milán, Caquetá | 1 | 1 | T6 | ninguno | Solo gas (regla 5) |
| `revistas:dyna-115635` Alineación de metas organizacionales y requisitos del software | 1 | 1 | — | ninguno | Software genérico: nada eléctrico en juego |
| `cisa:icsma-23-047-01` BD Alaris Infusion Central | 1 | 1 | T4 | ninguno | Equipos médicos: CISA lleva T4, pero es de otro sector |
| `revistas:dyna-80757` Estudio de suelos de cementerio | 1 | 1 | — | ninguno | Otro tema |

## 7. Después de cada bloque

Al terminar un bloque se calcula el acuerdo con `python -m vigilancia.acuerdo --bloque <bloque>`: κ binario con 4–5 = relevante. Los desacuerdos se resuelven por consenso **después** de medir el acuerdo.

## 8. Cambios de la v1 a la v2

Piloto de 60 documentos, anotado por los tres con la v1. El κ binario medio fue 0,10 para A y 0,24 para B (meta: 0,6), con un acuerdo bruto del 63 al 92 %. Reporte: `reportes/acuerdo_piloto.md`.

| Patrón en el piloto | Cambio en la v2 |
| --- | --- |
| Cada anotador calibraba distinto el 4: uno marcó 19 documentos como relevantes para A y otro 4 | El 4 exige poder nombrar a quién se le reenvía (sección 2) |
| Recursos de reposición y actualizaciones de costos de una empresa recibieron notas de 2 a 5 | La regla 4 da frases concretas para reconocer actos particulares |
| Acuerdos del CNO sobre pruebas de generadores con A y B invertidos | Recordatorio "A = redes, B = plantas" en la guía y en la app; nueva regla 11 |
| Avisos de CISA de PLC, HMI, switches y software genérico entre 1 y 4 | Tabla de tipo de equipo en la regla 6 |
| Revisiones de hidrógeno, biocombustibles y microrredes entre 2 y 4 para B | La regla 7 fija 2 para tecnologías que la empresa no tiene y 3 para escala pequeña |
| Áreas T3 y T5 con κ de 0,16 | T3 es solo almacenamiento estacionario; CNO siempre lleva T5 y nunca T6. Para no dudar, CISA siempre lleva T4 y CREG siempre T6, aunque sean de otro sector o de gas |
| `ninguno` aplicado de forma desigual; mezcla de `nueva_tecnologia` y `resultado_investigacion` en revisiones | La app obliga a `ninguno` cuando ambas notas son 1–2, y define el tipo por el aporte principal |

Confirmada por los tres anotadores el 20 de octubre de 2026, sin cambios. Desde aquí se anota dev y test con la v2.
