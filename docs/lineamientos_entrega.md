# Lineamientos de la entrega final (copiados del enunciado del curso, 25 nov 2026)

Solo un integrante sube la entrega en nombre del grupo.

## 1. Código y datos
**Notebooks.** Código en Jupyter Notebooks (.ipynb) ejecutados de principio a fin, sin errores y con todas las salidas visibles (tablas, métricas, gráficas). Secciones con encabezados Markdown: carga de datos, preprocesamiento, modelado, evaluación y análisis de resultados. Semillas fijas (random, numpy, torch, etc.).
**Documentación.** Cada clase, método y función con docstring: propósito, parámetros, valor de retorno y, si aplica, excepciones, en un formato estándar (Google o NumPy). Celdas Markdown que expliquen las decisiones importantes (modelo, hiperparámetro, preprocesamiento).
**Reproducibilidad.** requirements.txt o environment.yml con versiones. README.md con: estructura de carpetas; pasos para instalar y ejecutar; orden de los notebooks; hardware (GPU) y tiempo aproximado. Rutas relativas. Si entrenar toma mucho, compartir los pesos.
**Datos.** En un .zip (en BN o por enlace público o compartido con el profesor). Fuente original y licencia de cada conjunto. Si se generaron, anotaron o limpiaron datos: los originales, los procesados y el script que los transforma.
**Criterio:** un tercero debe poder clonar o descomprimir, instalar y reproducir los resultados del artículo siguiendo solo el README.

## 2. Artículo académico
Formato de artículo, 20 páginas sin referencias ni anexos. Plantilla LaTeX de ACM (Conference Proceedings, acmart). Entregar PDF y código fuente (.zip del proyecto de Overleaf). Estructura de la guía DYNA; como mínimo: 1. Resumen; 2. Introducción (problema, motivación, contribuciones); 3. Trabajo relacionado; 4. Datos (descripción, estadísticas, preprocesamiento); 5. Metodología (modelos, arquitectura, configuración experimental); 6. Resultados (métricas contra un baseline); 7. Discusión (análisis de errores, limitaciones, consideraciones éticas); 8. Conclusiones y trabajo futuro; 9. Referencias. Los resultados del artículo deben coincidir con los de los notebooks.

## 3. Presentación en video
20 minutos: objetivos, metodología, resultados principales y conclusiones. Participan todos los integrantes. En YouTube, público o no listado. Enlace en la entrega y en el README; diapositivas en PDF.

## Checklist
- Notebooks ejecutados completos, sin errores. - README.md y requirements.txt. - Enlaces a datos y video accesibles. - PDF y fuente LaTeX del artículo. - Diapositivas en PDF. - Nombres de todos los integrantes en el artículo, el notebook y el video.

## Decisión del equipo (25 nov)
El sistema es el repositorio (paquete `vigilancia/`). Los notebooks son una capa delgada que lo usa, ejecutada y con salidas, para cumplir el formato: reproducen tablas y figuras desde las predicciones congeladas (sin el LLM). Toda la documentación, en el repo y en los notebooks, escrita como la escribiría una persona del equipo.
