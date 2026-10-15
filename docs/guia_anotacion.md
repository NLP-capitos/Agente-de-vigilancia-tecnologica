# Guía de anotación v1

Versión del 15 de octubre de 2026. Se usa en el piloto de 60 documentos; después del piloto se corrige y pasa a v2.

## 1. Qué se anota

Para cada documento se llenan cuatro campos en la app:

| Campo | Qué es | Depende del perfil |
| --- | --- | --- |
| Relevancia para A | 1 a 5 | Sí |
| Relevancia para B | 1 a 5 | Sí |
| Áreas | T1–T6, varias o ninguna: de qué trata el documento | No |
| Tipo de hallazgo | Uno solo, o `ninguno` | No |

Además: **duda** (casilla) y **notas** (texto libre).

Las dos empresas, en una línea:

- **A**: transmite y distribuye electricidad. Tiene subestaciones y redes, no tiene plantas. Proyectos: A1 digitalizar subestaciones (IEC 61850, relés digitales, telecontrol) y A2 medidores inteligentes (AMI) y reducción de pérdidas.
- **B**: genera electricidad. Tiene un parque solar con baterías y un proyecto eólico. No tiene redes de distribución. Proyectos: B1 solar con baterías y B2 eólico.

Las prioridades por área (Tabla 3 de la propuesta) se ven en la barra lateral de la app y en `perfiles/A.yaml` y `B.yaml`:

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

La pregunta de fondo es: **¿si yo trabajara en esa empresa, le reenviaría este documento a alguien?**

| Nivel | Nombre | Cuándo |
| --- | --- | --- |
| **5** | Muy relevante | Toca directamente uno de sus **proyectos** o un área **P**, y pide o permite una acción concreta: cumplir una norma, parchar un equipo que usa, presentarse a una subasta |
| **4** | Relevante | Trata un área P (o una S con efecto claro sobre la empresa) de forma útil. Alguien de la empresa debería leerlo, aunque no haya que actuar ya |
| **3** | Posiblemente relevante | Toca un área de la empresa, pero de forma general, lejana o con dudas sobre su utilidad: investigación de laboratorio, un caso muy particular, un área S sin efecto claro |
| **2** | Marginal | Es del sector eléctrico o de energía, pero no le sirve a esta empresa: trata un área que no le interesa (–) o un acto que solo afecta a otra empresa |
| **1** | No relevante | Nada que ver: otro sector (salud, agua, construcción, gas), o un tema sin relación con la electricidad |

**La línea que más importa es entre 3 y 4.** En la evaluación, 4 y 5 cuentan como "relevante", y 1 a 3 como "no relevante". Si dudas entre 3 y 4, pregúntate si lo notificarías al responsable: si sí, es 4.

### Reglas

1. **Califica A y B por separado**, como si cada una fuera la única empresa. Que un documento sea muy relevante para una no cambia la nota de la otra.
2. **Un documento que solo trata un área "–" del perfil** (por ejemplo, plantas de generación para A) llega como máximo a **2**.
3. **Un 5 exige un área P o un proyecto.** Un documento que solo toca áreas S llega como máximo a 4.
4. **Actos particulares de otra empresa** (aprobar los cargos de un operador, los resultados de pruebas de una planta, ampliar un plazo a una central): **2**. Las empresas A y B son ficticias, así que ningún acto particular es de ellas. Si el acto fija un criterio que aplica a todos, califícalo como norma general.
5. **Normativa solo de gas natural o GLP**: **1** para ambas.
6. **Avisos de ciberseguridad (CISA)**: supón que la empresa puede tener equipos de cualquier fabricante grande del tipo afectado. La nota depende del tipo de equipo:
   - Relés, IED, RTU, SCADA o equipos de subestación: alto para A (4–5) y medio para B (3).
   - Inversores solares, turbinas eólicas o sistemas de baterías de escala industrial: alto para B (4–5) y bajo para A (2).
   - Equipos residenciales o domésticos del mismo tipo: un nivel menos.
   - Equipos médicos, de agua, de edificios u otro sector: 1.
7. **Investigación (arXiv, revistas, OpenAlex)**:
   - Aplicable a los activos o proyectos del perfil: 4.
   - Del área, pero teórica, de laboratorio o en un contexto muy distinto: 3.
   - Energía, pero de otra área: 2.
   - Otro tema: 1.
   - El 5 casi nunca aplica a investigación: solo si el proyecto podría usar el resultado ya.
8. **Fecha**: califica el documento como si acabara de publicarse. No averigües si una norma fue derogada.
9. **Idioma**: no cambia la nota.
10. **Proyectos de resolución y consultas**: se califican igual que la norma que proponen.

## 3. Áreas (T1–T6)

Marca las áreas de las que **trata** el documento, no las que solo menciona de pasada. No dependen del perfil: se marcan una sola vez. Un documento puede tener varias áreas, o ninguna si es de otro sector.

| Área | Se marca cuando el documento trata de… | No se marca por… |
| --- | --- | --- |
| T1 | Plantas de generación (solar, eólica, hidráulica, térmica), FNCER, subastas de generación, cargo por confiabilidad | Mencionar "energía" en general |
| T2 | Subestaciones, líneas, redes de transmisión o distribución, conexión a la red, calidad del servicio, pérdidas, medición (AMI) | Mencionar el "SIN" de pasada |
| T3 | Baterías y otros sistemas de almacenamiento de energía, en red o en planta | Baterías de celulares o vehículos, salvo que el resultado sirva para baterías de red |
| T4 | Ciberseguridad de sistemas de control (SCADA, RTU, relés, inversores, PLC), vulnerabilidades, incidentes | Seguridad física o de oficina |
| T5 | Operación y mantenimiento: pruebas, procedimientos, monitoreo, pronóstico, analítica o IA aplicada a la operación | Un modelo de IA sin aplicación a la operación eléctrica |
| T6 | Regulación (CREG, MinEnergía, UPME), tarifas, remuneración, mercado mayorista | Un acuerdo técnico del CNO, salvo que trate del mercado |

Reglas prácticas:

- **Avisos de CISA**: siempre T4, más el área del equipo afectado (T2 para equipos de subestación, T1 para inversores o turbinas, T3 para sistemas de baterías).
- **Resoluciones de la CREG**: siempre T6, más el área del tema que regulan.
- **Acuerdos del CNO**: casi siempre T5 (son procedimientos de operación), más el área del tema.

## 4. Tipo de hallazgo

Uno solo. Si las dos notas de relevancia son 1 o 2, elige **`ninguno`**.

| Tipo | Cuándo | Típico en |
| --- | --- | --- |
| `cambio_regulatorio` | Una norma nueva o modificada, un procedimiento obligatorio, un proyecto de norma | CREG, CNO |
| `oportunidad` | Abre una subasta, convocatoria, consulta pública o fecha para participar | CREG, UPME |
| `vulnerabilidad_amenaza` | Una vulnerabilidad, ataque o amenaza a sistemas de la empresa | CISA |
| `resultado_investigacion` | Un estudio que reporta un método o resultado | arXiv, revistas, OpenAlex |
| `nueva_tecnologia` | El punto central es una tecnología o producto nuevo o emergente (no un método de análisis) | Revisiones de tecnología, anuncios |

Si una norma abre una subasta, elige `oportunidad`. Un estudio contratado por la CREG para preparar una norma es `cambio_regulatorio`.

## 5. Cómo trabajar

- **Lee primero el título y el resumen.** En normativa, si no queda claro, busca la parte resolutiva ("RESUELVE", "Artículo 1"). Usa el enlace al original solo si el texto de la app no alcanza.
- **Tiempo**: entre 1 y 2 minutos por documento. Si a los 3 minutos sigues sin decidir, pon tu mejor nota y marca **duda**.
- **Marca duda** cuando dudes entre 3 y 4, cuando el documento no encaje en esta guía, o cuando el texto esté cortado o ilegible. Escribe en **notas** el porqué: esas notas son las que corrigen la guía en la v2.
- **No hables de los documentos con los otros anotadores** hasta que todos terminen el bloque. El acuerdo entre anotadores se mide antes de discutir.
- **No uses un LLM** (ChatGPT, Claude, etc.) para decidir la nota. Las etiquetas tienen que ser humanas, porque con ellas se evalúa el agente, que también es un LLM.

## 6. Ejemplos

Estos documentos son del corpus, pero **no** están entre los 600 que se anotan.

| Documento | A | B | Áreas | Tipo | Por qué |
| --- | --- | --- | --- | --- | --- |
| `cisa:icsa-25-135-05` Siemens SIPROTEC y SICAM: falla de autenticación en relés de protección | **5** | 3 | T4, T2 | vulnerabilidad_amenaza | A: relés de subestación, área P y proyecto A1. B: puede tener relés en su subestación de conexión, pero su T4 es S |
| `cno:acuerdo-2088` Procedimiento de reporte de incidentes cibernéticos y MISP | **5** | **4** | T4, T5 | cambio_regulatorio | Obligatorio para ambas. Para A es T4 P; para B es T4 S, así que llega a 4 (regla 3) |
| `cisa:icsa-26-160-02` Inversores KACO blueplanet: credenciales derivables del número de serie | 2 | **5** | T4, T1 | vulnerabilidad_amenaza | B: inversores de su parque solar (B1). A: no tiene plantas (regla 2) |
| `creg:resolucion-0140-2017` Precio marginal de escasez del cargo por confiabilidad | 2 | **5** | T6, T1 | cambio_regulatorio | B: cambia los ingresos de su generación (T6 P). A: mercado de generación, que no le toca |
| `cno:acuerdo-2221` Procedimiento de pruebas de control potencia/frecuencia de plantas eólicas y solares | 2 | **5** | T5, T1 | cambio_regulatorio | B: sus dos plantas deben pasar estas pruebas. A: es un tema de generación |
| `creg:resolucion-0070-2021` Ajustes a la norma de sistemas de almacenamiento (CREG 098 de 2019) | **4** | **4** | T3, T2, T6 | cambio_regulatorio | Baterías como activo de red: A (T3 S con efecto sobre su red) y B (T3 P). No toca un proyecto de forma directa |
| `creg:circular-0003-2020` Estudio para la implementación de la medición avanzada (AMI) | **4** | 2 | T2, T6 | cambio_regulatorio | A: proyecto A2, pero es un estudio, no una norma que obligue. B: no distribuye |
| `revistas:ingeinv-25222` Algoritmo evolutivo para planear inversiones en distribución | **4** | 1 | T2 | resultado_investigacion | A: aplicable a su red de distribución. B: nada que ver con generar |
| `revistas:dyna-59541` Pronóstico probabilístico de generación eólica de corto plazo | 2 | **4** | T1, T5 | resultado_investigacion | B: pronóstico para su parque eólico (B2), aplicable. A: no tiene plantas |
| `arxiv:2303.18136` Ataques adversarios contra sistemas de predicción de fallas en redes inteligentes | 3 | 2 | T4, T5, T2 | resultado_investigacion | A: tema suyo, pero investigación lejos de aplicarse. B: es sobre redes, no plantas |
| `openalex:W7168928608` Evaluación de pronóstico de demanda a un día sin fuga de datos | 3 | 2 | T5 | resultado_investigacion | A: un distribuidor pronostica demanda, pero el aporte es metodológico. B: le sirve poco |
| `arxiv:2512.24686` BatteryAgent: diagnóstico de fallas en baterías de litio con un LLM | 2 | 3 | T3, T5 | resultado_investigacion | B: baterías (T3 P), pero el trabajo es de laboratorio y general. A: no opera baterías |
| `cisa:icsa-25-219-07` Inversores EG4: firmware malicioso y toma de control | 2 | 3 | T4, T1 | vulnerabilidad_amenaza | B: son inversores residenciales, no de parque, así que bajan un nivel (regla 6) |
| `creg:resolucion-0137-2019` Variables de ingreso de distribución de la Empresa de Energía del Pacífico | 2 | 1 | T6, T2 | ninguno | Acto particular de otra empresa (regla 4) |
| `cno:acuerdo-2224` Resultados de pruebas de la planta solar Escobal 3 | 1 | 2 | T1, T5 | ninguno | Acto particular de otra planta (regla 4) |
| `creg:resolucion-0173-2020` Cargo de distribución de GLP en Milán, Caquetá | 1 | 1 | — | ninguno | Solo gas (regla 5) |
| `cisa:icsma-23-047-01` BD Alaris Infusion Central | 1 | 1 | — | ninguno | Equipos médicos |
| `revistas:dyna-80757` Estudio de suelos de cementerio | 1 | 1 | — | ninguno | Otro tema |

## 7. Después del piloto

Con las 60 etiquetas de cada anotador se calcula el acuerdo (κ binario con 4–5 = relevante). Si queda por debajo de 0,6, se revisan las reglas con más desacuerdo y los casos marcados con duda, y la guía pasa a v2 antes de anotar dev. Cada cambio de la v2 se anota aquí, con el ejemplo que lo motivó.
