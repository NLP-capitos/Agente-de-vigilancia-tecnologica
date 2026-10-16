# Cómo anotar (para Shaiel y Wilson)

No hay que descargar fuentes ni armar el corpus. Todo lo necesario para anotar ya viene en el repositorio:

- `data/muestra.parquet`: los textos de los 600 documentos.
- `anotaciones/asignacion.csv`: qué documentos le tocan a cada quien.
- `perfiles/`: las dos empresas.
- `docs/guia_anotacion.md`: cómo calificar.

## 1. Preparar (una sola vez, unos 10 minutos)

1. Clonar el repositorio:

   ```
   git clone https://github.com/NLP-capitos/Agente-de-vigilancia-tecnologica.git
   cd Agente-de-vigilancia-tecnologica
   ```

2. Crear un entorno con Python 3.11 e instalar solo lo que usa la app. No hace falta torch.

   ```
   conda create -n vigilancia python=3.11 -y
   conda activate vigilancia
   pip install "pandas==2.2.3" "pyarrow==25.0.1" "pyyaml==6.0.3" "streamlit==1.65.0"
   ```

   pyarrow tiene que ser la versión 25 o más nueva. Con una versión vieja, la app avisa que no puede leer `data/muestra.parquet`.

3. Leer completa la [guía de anotación](docs/guia_anotacion.md), con sus ejemplos. Toma unos 15 minutos.

## 2. Anotar

Desde la carpeta del repositorio, con el entorno activo:

```
conda activate vigilancia
streamlit run anotacion/app.py -- --anotador shaiel
```

(o `--anotador wilson`). Se abre en el navegador.

- **Cada uno tiene 420 documentos.** Los primeros 60 son el **piloto**, que anotan los tres. **Paren al llegar al 60** y esperen la guía v2 antes de seguir.
- Cada documento se califica para la empresa A y para la B (de 1 a 5). Además se marcan las áreas y el tipo de hallazgo. Si hay dudas, se marca la casilla de duda y se explica en las notas.
- Cada vez que guardan, la etiqueta queda en `anotaciones/<su nombre>.csv`. Pueden cerrar la app y seguir otro día: la app recuerda lo que ya hicieron.
- No comenten los documentos entre ustedes hasta terminar el bloque, y no usen ChatGPT ni otro LLM para decidir. La guía explica por qué.

## 3. Entregar

Las etiquetas **no se suben a git**, a propósito: así nadie ve las de los demás antes de medir el acuerdo. Al terminar el piloto, envíen su archivo `anotaciones/<su nombre>.csv` a Santiago (por Drive, correo o WhatsApp).

## Problemas comunes

| Síntoma | Solución |
| --- | --- |
| `'xxx' no tiene documentos asignados` | El nombre va en minúscula y sin tilde: `shaiel`, `santiago` o `wilson` |
| Aviso de pyarrow viejo, o "Repetition level histogram size mismatch" | No está activo el entorno correcto. Ejecuten `conda activate vigilancia` y revisen que pyarrow sea 25 |
| `streamlit` no se reconoce como comando | El entorno no está activo, o falta el `pip install` |
| No encuentra `data/muestra.parquet` | Hagan `git pull`: el archivo viene en el repositorio |
