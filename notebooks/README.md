# Notebooks

Capa delgada sobre el paquete `vigilancia/`: el sistema es el repositorio y estos notebooks lo usan, ya ejecutados y con
sus salidas, para mostrar cada parte y reproducir las cifras del informe desde los datos y las predicciones congeladas.
Ninguno usa el LLM ni la GPU, y ninguno escribe en el repositorio (lo intermedio va a una carpeta temporal que se borra).

| Orden | Notebook | Qué hace | Tiempo medido (CPU) |
| --- | --- | --- | --- |
| 1 | `01_datos_y_anotacion.ipynb` | Corpus, perfiles y taxonomía; vuelve a sacar la muestra de 600 y la extra de 200 (mismo md5); lote dirigido de 108; acuerdo antes del consenso en piloto, dev y test; reconstruye los oros de dev y de test | ~40 s |
| 2 | `02_lineas_base.ipynb` | E1, E2, E3, reranker, SetFit y XLM-R: recalcula E1, E2 y E3 en CPU y los compara con lo congelado; carga lo que necesita GPU; evaluación en dev | ~3,5 min |
| 3 | `03_agente.ipynb` | Arquitectura del agente `v3_qwen3`, prompts reales generados sin el LLM, salidas congeladas, elección de versión en dev, calibración isotónica y escalamiento por costo | ~1,5 min |
| 4 | `04_evaluacion_test.ipynb` | Reproduce la evaluación única de test: PI1 con McNemar, PI2 con y sin los 108, ablaciones, calibración, robustez y figuras 1 a 4; comprueba que todas las tablas coinciden con `reportes/test/` | ~5,5 min |
| 5 | `05_nivel2.ipynb` | Nivel 2 (PI3): simulación de 12 semanas con dos recorridos, pool y su acuerdo, métricas, fidelidad y RAGAS, figura 5 y un ejemplo de notificación | ~45 s |

Tiempos en el PC del equipo (Ryzen 7 5800H, 16 GB de RAM), sin GPU.

Cómo ejecutarlos (desde esta carpeta, con el entorno conda `NLP`):

```
conda activate NLP
jupyter nbconvert --to notebook --execute --inplace 01_datos_y_anotacion.ipynb
```

Necesitan los datos del .zip (`data/`, `anotaciones/`, `predicciones/`, `umbrales/` y `reportes/`) en la raíz del
repositorio. Las rutas son relativas a ella (`Path("..")`). El notebook 02 recalcula E3 solo si encuentra la caché de
embeddings (`data/cache/`) y el modelo `intfloat/multilingual-e5-base` en el caché de Hugging Face; si no, lo usa
congelado.

Se ejecutaron el 28 de noviembre con numpy 2.4.6, pandas 3.1.1 y matplotlib 3.11.2. Los resultados congelados se
generaron con las versiones de `requirements.txt` (numpy 1.26.2, pandas 2.2.3 y matplotlib 3.8.1). Con eso, todas las
tablas salen iguales; solo cambian unos píxeles de las figuras y el tercer decimal de E2 (lo explica el notebook 02).
