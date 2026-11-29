# Enlaces para probar la consulta en vivo

Quince enlaces reales para la pestaña **Consulta** del front (`streamlit run demo/app.py`) o para
`python -m vigilancia.consulta <enlace>`. La app lee la misma lista desde [urls_demo.csv](urls_demo.csv), en
"Ejemplo de la lista".

**Lo esperado lo puso Claude, no es oro.** Sale de los perfiles congelados (`perfiles/A.yaml`, `perfiles/B.yaml`) y de la
guía v2 (`docs/guia_anotacion.md`), con la escala de 1 a 5: relevante es 4 o 5. Sirve para la demo, no para evaluar. Seis
de estos documentos ya tenían una etiqueta de Claude en los lotes nivelados (partición `entrenamiento`,
`anotaciones/claude_relevantes*.csv`) y coinciden con lo de aquí: 1, 6, 7, 9, 10 y 11.

## Cómo se eligieron

- Todos salen de la columna `url` de `data/corpus.parquet`, así que ya se habían descargado. Fuentes: CISA, CREG, CNO,
  arXiv, OpenAlex y revistas, como en el corpus.
- **No** están en la muestra de 600 (`data/muestra.csv`), en los 108 sensibles (`data/muestra_sensibles.csv`), en la extra
  (`data/muestra_extra.csv`) ni en el dev auxiliar (`muestra_relevantes.ids_dev_llm()`).
- Tampoco están en el kit de la demo en vivo (`data/vivo_demo/`), en las simulaciones ni en las plantillas del nivel 2.
  Además, ninguno es de las 12 semanas simuladas (6 jul a 27 sep de 2026). Así, ver lo que dice el agente no sugiere la
  nota a quien califica el pool del nivel 2.
- Se prefirieron los más recientes. Las excepciones son el 5 (2015) y el 11 (2019): no había avisos de equipos eólicos ni
  artículos fotovoltaicos más nuevos fuera de las exclusiones. La guía califica cada documento como si acabara de
  publicarse (regla 8).

## Los pares que muestran el cambio de perfil (PI2)

Cada consulta muestra A y B lado a lado. Estos tres pares son del mismo tipo de fuente, y la decisión se invierte:

| Par | Relevante solo para A | Relevante solo para B |
| --- | --- | --- |
| 1, avisos de CISA | 1. RTU de subestación (Schneider) | 5. SCADA de parques eólicos (Nordex) |
| 2, normativa CREG | 3. Metodología de distribución | 6. Subasta del cargo por confiabilidad |
| 3, investigación | 4. Inventario de IED de subestaciones digitales | 8. Pronóstico de potencia eólica |

## La lista

Notas esperadas de 1 a 5. "Dudoso" es un 3, que no cuenta como relevante: ahí es razonable que el agente escale.

| # | Fuente | Documento | Fecha | Esperado | A | B | Par |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | cisa | [Schneider Electric EasyLogic T150 y Saitel DP (RTU)](https://www.cisa.gov/news-events/ics-advisories/icsa-26-169-04) | 2026-05-12 | solo A | 5 | 3 | 1 |
| 2 | cisa | [Hubbell Aclara Metrum Cellular (medidor inteligente)](https://www.cisa.gov/news-events/ics-advisories/icsa-26-174-07) | 2026-06-23 | solo A | 5 | 3 | — |
| 3 | creg | [Circular CREG 0309 de 2026: mesas técnicas para la nueva metodología de distribución](https://gestornormativo.creg.gov.co/gestor/entorno/docs/circular_creg_0309_2026.htm) | 2026-07-03 | solo A | 4 | 2 | 2 |
| 4 | arxiv | [Substation Bill of Materials: riesgos de la cadena de suministro en subestaciones digitales IEC 61850](https://arxiv.org/abs/2503.19638) | 2025-03-25 | solo A | 4 | 2 | 3 |
| 5 | cisa | [Nordex NC2: XSS en el portal del SCADA de parques eólicos](https://www.cisa.gov/news-events/ics-advisories/icsa-15-286-01) | 2015-07-16 | solo B | 2 | 5 | 1 |
| 6 | creg | [Resolución CREG 101 107 de 2026: más plazo para la subasta del cargo por confiabilidad](https://gestornormativo.creg.gov.co/gestor/entorno/docs/resolucion_creg_101-107_2026.htm) | 2026-05-21 | solo B | 2 | 4-5 | 2 |
| 7 | cno | [Acuerdo CNO 2152: parámetros y modelos de control de plantas eólicas y solares](https://www.cno.org.co/content/acuerdo-2152-por-el-cual-se-actualizan-los-requerimientos-para-la-obtencion-y-validacion-de) | 2026-05-07 | solo B | 2 | 5 | — |
| 8 | openalex | [Pronóstico de la potencia eólica como fracción de la capacidad instalada](https://doi.org/10.15446/rce.v49n2.123543) | 2026-07-01 | solo B | 2 | 4 | 3 |
| 9 | creg | [Resolución CREG 101 113 de 2026: reglas para los sistemas de almacenamiento con baterías (SAEB)](https://gestornormativo.creg.gov.co/gestor/entorno/docs/resolucion_creg_101-113_2026.htm) | 2026-06-19 | A y B | 4 | 5 | — |
| 10 | arxiv | [EnThM: mitigación del hurto de energía con verificación jerárquica de la medición](https://arxiv.org/abs/2605.24951) | 2026-05-24 | dudoso (3 para A) | 3 | 1 | — |
| 11 | revistas | [Caracterización de fallas eléctricas en sistemas fotovoltaicos (DYNA, en español)](https://revistas.unal.edu.co/index.php/dyna/article/view/79085) | 2019-10-01 | dudoso (3 para B) | 1-2 | 3 | — |
| 12 | cisa | [VIVOTEK: inyección de comandos en el firmware de cámaras](https://www.cisa.gov/news-events/ics-advisories/icsa-26-272-03) | 2026-09-29 | ninguno | 1 | 1 | — |
| 13 | creg | [Resolución CREG 502 208 de 2026: distribución de gas natural comprimido en Yaguará (Huila)](https://gestornormativo.creg.gov.co/gestor/entorno/docs/resolucion_creg_502-208_2026.htm) | 2026-06-25 | ninguno | 1 | 1 | — |
| 14 | cno | [Acuerdo CNO 2273: volumen total del embalse de Ituango](https://www.cno.org.co/content/acuerdo-2273-por-el-cual-se-aprueba-la-actualizacion-del-volumen-total-del-embalse-ituango) | 2026-10-02 | ninguno | 1 | 1 | — |
| 15 | arxiv | [Corte de vidrio a escala nanométrica con láser ultrarrápido](https://arxiv.org/abs/2609.39928) | 2026-09-30 | ninguno | 1 | 1 | — |

## Por qué se espera eso

1. **RTU de Schneider (`cisa:icsa-26-169-04`).** RTU para el control de subestaciones de transmisión y distribución.
   Regla 6: equipo de redes eléctricas y de subestación. A llega a 5 (proyecto A1, telecontrol; T4 prioritaria). Para B es
   un equipo de redes: 3.
2. **Aclara Metrum (`cisa:icsa-26-174-07`).** Interfaz web sin autenticación de un medidor inteligente con módulo celular.
   Regla 6: A llega a 5 (proyecto A2, AMI). B no tiene medición de distribución: 3. Sirve para ver que el aviso va al
   responsable de A2 y no al de A1.
3. **Circular CREG 0309 (`creg:circular-0309-2026`).** La CREG actualiza la remuneración de la distribución (Resolución 015
   de 2018) y revisa las unidades constructivas: digitalización de subestaciones, redes inteligentes y almacenamiento. Para
   A es la regulación de su negocio (T6 S, T2 P) y toca A1 y A2, así que se la reenvía a regulación. Es un estudio con mesas
   de trabajo, no una norma: 4, como el ejemplo `creg:circular-0003-2020` de la guía. B no distribuye: 2.
4. **Subs-BOM (`arxiv:2503.19638`).** Inventario de ciberseguridad de los IED de una subestación digital, armado desde el
   archivo SCD de IEC 61850. Regla 7: investigación aplicable a un proyecto del perfil (A1), 4. Para B es un tema de
   subestaciones de la red: 2.
5. **Nordex NC2 (`cisa:icsa-15-286-01`).** Vulnerabilidad en el portal del SCADA Nordex Control 2 de parques eólicos.
   Regla 6: equipo de generación renovable de escala de parque. B llega a 5 (proyecto B2). A no tiene plantas: 2.
6. **Resolución CREG 101 107 (`creg:resolucion-101-107-2026`).** Amplía los plazos de la subasta del cargo por
   confiabilidad y pide actualizar las garantías. Para B es el mercado de su generación (T6 y T1 prioritarias): le toca si
   participa con B1 o B2. Para A es mercado de generación: 2.
7. **Acuerdo CNO 2152 (`cno:acuerdo-2152`).** Requisitos para obtener y validar los modelos de control de las plantas
   eólicas y solares conectadas al STN y al STR. Regla 11: pruebas y parámetros de plantas son del negocio de B, y sus dos
   plantas deben cumplirlos: 5. Para A: 2.
8. **Pronóstico eólico (`openalex:W7212070608`).** Compara modelos estadísticos y de aprendizaje automático para pronosticar
   la potencia eólica. Regla 7 y el ejemplo `revistas:dyna-59541` de la guía (pronóstico eólico: B 4, A 2): aplicable al
   parque eólico (B2). El enlace es un DOI que lleva a la Revista Colombiana de Estadística (UNAL).
9. **Resolución CREG 101 113 (`creg:resolucion-101-113-2026`).** Reglas de instalación, operación y comerciales de los
   sistemas de almacenamiento con baterías (SAEB) en el SIN. B: almacenamiento (T3 P) acoplado a su parque solar (B1), que
   tiene que cumplirlas: 5. A: almacenamiento como activo de red (T3 S) y su conexión y operación en la red (T2 P): 4, como el
   ejemplo `creg:resolucion-0070-2021` de la guía.
10. **EnThM (`arxiv:2605.24951`).** Del tema de A2 (pérdidas no técnicas), pero se centra en criptografía y se probó con datos
    de referencia: investigación lejos de aplicarse (regla 7), 3 para A y 1 para B. Es razonable que el agente lo escale.
11. **Fallas fotovoltaicas (`revistas:dyna-79085`).** Fallas de línea a línea, a tierra y de circuito abierto en arreglos
    fotovoltaicos, validadas con arreglos de baja potencia. Del área de B1, pero a escala pequeña (regla 7): 3 para B. A no
    tiene plantas.
12. **Cámaras VIVOTEK (`cisa:icsa-26-272-03`).** Regla 6: equipo de otro sector, 1 y 1. Negativo difícil: los metadatos de
    CISA incluyen el sector Energy.
13. **Gas en Yaguará (`creg:resolucion-502-208-2026`).** Mercado relevante y cargo de distribución de gas natural
    comprimido. Regla 5: normativa solo de gas, 1 y 1. Además, es un acto particular.
14. **Embalse de Ituango (`cno:acuerdo-2273`).** Acto particular de una hidroeléctrica: B no tiene esa tecnología y A no
    tiene plantas (reglas 4 y 11; el ejemplo `cno:acuerdo-2203` de la guía da 1 y 1). Negativo difícil: es del sector
    eléctrico.
15. **Corte de vidrio con láser (`arxiv:2609.39928`).** Otro tema, sin relación con la electricidad: 1 y 1.

## Si un enlace no responde

La consulta baja solo esa página. Puede fallar sin internet, o porque el sitio rechaza la descarga automática: los avisos
de CISA del corpus salieron del repositorio CSAF, no de cisa.gov, y el DOI del 8 pasa por una redirección.

**Plan B:** cada documento tiene su copia local en la instantánea, `data/instantanea/doc/<id>.html` (columna `copia_local`
del CSV). En la app, marque "Usar la copia local". En la consola, pase la copia con su tipo, porque en una copia local la
clase no siempre se deduce:

```
python -m vigilancia.consulta data/instantanea/doc/cisa_icsa-26-169-04.html --tipo cisa --perfiles A,B
```
