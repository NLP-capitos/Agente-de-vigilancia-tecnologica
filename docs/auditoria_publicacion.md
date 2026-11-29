# Auditoría antes de hacer público el repositorio

Revisión del 21 nov 2026, hecha por Claude, para el paso 4.7 de `docs/plan_entrega_29nov.md`. **Solo lista hallazgos: no
se editó ningún archivo revisado**, porque la cola de corridas y otras tareas los usan. Cada cambio lo decide y lo hace el
equipo.

## Alcance

- **Archivos versionados** (`git ls-files`, 48 archivos) y **por versionar** (`git status`: los modificados y los ~40 sin
  seguimiento que no ignora `.gitignore`). Son los que entrarían con un `git add -A`.
- **Historial de git**: los 6 commits de todas las ramas.
- **Qué se buscó**: rutas personales (`C:\Users\…`, `T:\…`), correos, nombres de usuario y de personas, claves, tokens y
  contraseñas, archivos grandes y datos que no deberían subirse.
- **Qué no se revisó**:
  - lo que ignora `.gitignore` (`data/` salvo la muestra, `predicciones/`, `umbrales/`, `anotaciones/*.csv`, `models/`,
    `tools/`);
  - el contenido de `docs/informe_borrador.md` y `vigilancia/oro_test.py`, que otros agentes están escribiendo. Ninguno de
    los dos dio coincidencias en las búsquedas de rutas, correos ni claves; hay que revisarlos de nuevo cuando estén listos.

## Resumen

| Gravedad | Cantidad | Qué |
| --- | --- | --- |
| Alta | 0 | No hay claves, tokens, contraseñas ni datos personales sensibles |
| Media | 5 | Etiquetas individuales con nombre en `reportes/`; una mención de "SUGERENCIA IA" atribuida a un anotador; documentos internos de trabajo con IA; ruta personal en un script; falta de atribución de los registros CC BY y CC BY-NC-ND en la muestra |
| Baja | 10 | Rutas locales en documentos, correo institucional, nombres de pila, dependencias que faltan, referencias rotas y faltas de reproducibilidad |

## Hallazgos

### Claves, tokens y contraseñas

No se encontró ninguno. Se buscaron `api_key`, `secret`, `token=`, `password`, `contraseña`, `bearer` y los formatos de
claves de Hugging Face (`hf_…`), OpenAI (`sk-…`), GitHub (`ghp_…`) y AWS (`AKIA…`). La única coincidencia es un ejemplo
de la guía: `docs/guia_anotacion.md:140` ("sin contraseña"). El historial tampoco tiene nada.

### Rutas personales

| # | Archivo:línea | Qué hay | Estado en git | Recomendación |
| --- | --- | --- | --- | --- |
| R1 | `scripts/corrida/comun.ps1:7` | `$Python = '%USERPROFILE%\anaconda3\envs\NLP\python.exe'`: nombre de usuario de Windows y ruta fija | Sin seguimiento | **Media.** Cuando termine la cola, tomar el Python del entorno activo (`$env:CONDA_PREFIX\python.exe` o `(Get-Command python).Source`) o leerlo de una variable de entorno. Si se publica tal cual, el README ya dice que hay que cambiarlo |
| R2 | `docs/plan_entrega_29nov.md:19` | `%USERPROFILE%` | Sin seguimiento | Ver D1: es un documento interno |
| R3 | `docs/plan_entrega_29nov.md:78-80` | `T:\Proyectos\Agente-de-vigilancia-tecnologica\scripts\corrida\…` | Sin seguimiento | Usar rutas relativas (`scripts/corrida/estado.ps1`) o no publicarlo (D1) |
| R4 | `docs/esquema_corpus.md:7` | `` Origen revisado: `T:\Proyectos\NLP\Proyecto` `` | Versionado, también en el historial | **Baja.** Cambiar por "instantánea original del equipo (5–6 oct 2026)". No revela al usuario; no amerita reescribir el historial |

No hay otras rutas absolutas. Las direcciones `http://127.0.0.1:8080`, `:8090` y `:8091` son servidores locales y están
bien así: todos escuchan solo en 127.0.0.1.

### Correos

| # | Archivo:línea | Qué hay | Recomendación |
| --- | --- | --- | --- |
| C1 | `scripts/descarga/web_utils.py:26` | Correo institucional de Santiago en el User-Agent de los descargadores (versionado, también en el historial) | **Baja.** Poner un contacto en el User-Agent es una buena práctica con los sitios que se descargan. Hay dos opciones: dejarlo, si Santiago está de acuerdo, o cambiarlo por la URL del repositorio y dejar el correo como algo que cada quien configura |
| C2 | `docs/propuesta.pdf`, página 1 | Los tres correos institucionales de los integrantes | **Baja.** Es el documento entregado al curso. Dejarlo si el equipo está de acuerdo |
| C3 | Historial de git | Autor de 5 commits con el correo institucional de Santiago; 1 con el `noreply` de GitHub | **Informativo.** Se hace visible al publicar. Si no se quiere, configurar el `noreply` de GitHub para los commits que siguen; reescribir el historial no vale la pena |
| C4 | `perfiles/A.yaml:68,77` y `perfiles/B.yaml:66,74` | `subestaciones@perfil-a.test` y similares | **Intencional.** Son ficticios: el dominio `.test` está reservado. No hay que hacer nada |

### Personas y contenido interno

| # | Archivo:línea | Qué hay | Recomendación |
| --- | --- | --- | --- |
| D1 | `CLAUDE.md` (todo), `docs/plan_entrega_29nov.md` (todo) | Instrucciones de trabajo para Claude y plan de cierre: reglas internas, nombres de pila, el hardware del PC personal, "El PC se lo lleva Santiago" (`CLAUDE.md:243`), excepciones de anotación con nombres (`CLAUDE.md:279`) | **Media.** Decidir si se publican. Hay dos opciones razonables. (a) Publicarlos, como transparencia sobre el uso de IA, después de quitar las rutas (R2, R3) y las frases personales. (b) Dejarlos fuera: agregarlos a `.gitignore` o moverlos a una rama privada. `CLAUDE.md` ya está versionado: sacarlo exige `git rm --cached` |
| D2 | `docs/bitacora_informe.md:863` y `docs/plan_entrega_29nov.md:57` | Que dos filas de un anotador, con su nombre, traían la nota "SUGERENCIA IA" y se quitaron | **Media.** El dato es metodológicamente válido, pero atribuido a una persona puede leerse mal. Escribirlo sin nombre ("un anotador marcó dos filas…"), como en el informe |
| D3 | `docs/bitacora_informe.md:790` | "Wilson no debe abrir `claude_test.csv`…" | **Baja.** Instrucción interna ya vencida. Quitarla o escribirla sin nombre |
| D4 | `reportes/desacuerdos_piloto.csv` (versionado), `desacuerdos_dev.csv`, `desacuerdos_dev_parcial.csv`, `desacuerdos_test.csv`, `desacuerdos_validacion_llm.csv` (sin seguimiento) | Etiquetas individuales de cada anotador, con su nombre en las columnas (`santiago_A`, `shaiel_notas`, …), y notas en texto libre | **Media.** No es dato sensible, pero sí trabajo individual identificable. Opciones: anonimizar (`anotador_1` a `anotador_3`) antes de publicar, o publicarlas con el visto bueno de los tres. Va junto con la decisión de publicar las etiquetas (A1) |
| D5 | `ANOTAR.md:1` y `ANOTAR.md:49` | "Cómo anotar (para Shaiel y Wilson)" y "envíen su archivo … a Santiago (por Drive, correo o WhatsApp)" | **Baja.** Instrucciones del equipo. Para el público, escribirlas de forma general ("para anotadores") o marcarlas como históricas |
| D6 | `config/muestreo.yaml:35,47`, `config/sensibles_dirigidos.yaml:8`, `anotacion/app.py:6`, `anotaciones/asignacion.csv`, varios módulos de `vigilancia/` | Nombres de pila de los anotadores como identificadores (`shaiel`, `santiago`, `wilson`) | **Baja.** Los nombres completos ya están en la propuesta y en el README como autores. Se pueden dejar. Cambiarlos rompería la app, la asignación y el acuerdo |

### Datos y licencias

| # | Archivo | Qué hay | Recomendación |
| --- | --- | --- | --- |
| L1 | `data/muestra.parquet`, `data/muestra_extra.parquet` | 132 registros de DYNA (CC BY-NC-ND 4.0) y 35 de Ingeniería e Investigación (CC BY 4.0), con título, resumen y enlace, pero **sin autores ni licencia** | **Media.** Las dos licencias exigen atribución. Generar y versionar un archivo de atribución (`doc_id`, revista, autores, título, url, licencia) desde `data/corpus.parquet`. Ya está anotado como [PENDIENTE] en `DATA_LICENSES.md`. Los textos van sin modificar (solo ftfy y espacios), así que se cumple la condición de no hacer obras derivadas |
| L2 | Todo el repositorio | Licencia MIT del código (propuesta) | La licencia MIT no cubre los datos: lo aclaran `LICENSE` y `DATA_LICENSES.md`. Falta que el equipo decida la licencia de la guía, los perfiles y las etiquetas propias |
| L3 | `data/ics-attack.json` (no versionado) | MITRE ATT&CK for ICS | Bien que no se versione. Si algún reporte publicado cita pasajes de ATT&CK, debe llevar el aviso de copyright y la licencia (`DATA_LICENSES.md`, sección 3) |

### Archivos grandes

- Los archivos versionados más grandes son `data/muestra.parquet` (1,5 MB), `docs/propuesta.pdf` (0,65 MB) y
  `data/muestra_extra.parquet` (0,55 MB). Todos están bien.
- El historial está limpio: no hay archivos borrados ni ningún blob de más de 0,7 MB.
- `.gitignore` deja fuera `data/` (salvo la muestra), `predicciones/`, `umbrales/`, `models/` y `tools/`, que es lo pesado.
  La instantánea sola son 139 MB.
- Lo más grande de lo que está por versionar es `docs/bitacora_informe.md` (120 KB) y `config/agente.yaml` (83 KB): texto,
  sin problema.

### `.gitignore`

| # | Qué falta | Recomendación |
| --- | --- | --- |
| G1 | `.env`, `.claude/` (o al menos `.claude/settings.local.json`), `*.log`, `.venv/` | Agregarlos como precaución. Hoy no existe ninguno en la raíz |
| G2 | Al revés: `predicciones/ids_dev140.txt`, `ids_dev180.txt`, `ids_dev_llm.txt`, `ids_dev_consenso.txt` e `ids_test_sensibles.txt` están ignorados, y los comandos del README los usan | Versionarlos con una excepción (`!predicciones/ids_*.txt`), o generarlos con un comando documentado. No tienen etiquetas, solo identificadores |

### Reproducibilidad

| # | Archivo:línea | Qué hay | Recomendación |
| --- | --- | --- | --- |
| P1 | `requirements.txt` | Faltan `scikit-learn`, `scipy`, `matplotlib`, `transformers` y `huggingface_hub`, que el código importa. Versiones del entorno `NLP`: 1.7.0, 1.16.0, 3.8.1, 5.19.0 y 1.33.0 | Agregarlos cuando termine la cola. El README ya da la línea de `pip install` |
| P2 | `scripts/descarga/fetch_attack.py:2` y `:15` | Mencionan `analysis_kb.py`, que no existe en el repositorio | Cambiar por `vigilancia/herramientas.py`, que es quien lee `data/ics-attack.json` |
| P3 | `scripts/descarga/fetch_attack.py:11` | "[VERIFICAR la URL de términos de uso en el navegador]" | Se verificó el 21 nov 2026: la URL responde y contiene la licencia. Quitar la nota |
| P4 | `scripts/demo/demo_vivo.ps1:14`, `scripts/demo/comparar.py` | La demo depende de `data/vivo_demo/` (kit y `esperado.csv`), que no se versiona | Decidir si se versiona el kit, que es pequeño. Ojo: `esperado.csv` sale de etiquetas de Claude y habría que marcarlo así |
| P5 | `vigilancia/servidor_llm.py`, `config/llm.yaml` | Binario `llama-server.exe`: solo Windows | El README explica cómo cambiarlo para Linux o macOS. Opcional: detectar el sistema en el código |

## Qué decidir con Santiago antes del push

1. **A1. Etiquetas.** La propuesta dice que "el conjunto, la guía de anotación y los perfiles se publicarán". ¿Se publica
   `anotaciones/oro.csv` (consenso)? ¿Y las etiquetas individuales, anonimizadas? ¿Y las de Claude, en archivos aparte? De
   esto depende D4.
2. **D1.** ¿Se publican `CLAUDE.md` y `docs/plan_entrega_29nov.md`?
3. **L2.** Licencia del código (MIT, propuesta) y de los materiales propios (¿CC BY 4.0?).
4. **C1, C3.** ¿Se deja el correo institucional en el User-Agent y en los commits?
5. **L1.** Archivo de atribución de las revistas.
6. Cambios pequeños para cuando termine la cola: R1, R4, D2, D3, D5, G1, G2, P1, P2 y P3.
