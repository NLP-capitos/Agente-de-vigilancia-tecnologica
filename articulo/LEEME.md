# Artículo final (plantilla ACM, en español)

Fuente LaTeX del artículo del proyecto. Usa la plantilla de ACM para conferencias (`\documentclass[sigconf]{acmart}`)
y es una copia del proyecto de Overleaf con el que se compiló el PDF entregado. Todas las cifras salen de reportes ya
congelados: aquí no se calcula nada.

## Qué hay

| Ruta | Contenido |
| --- | --- |
| `main.tex` | Preámbulo, título, autores, resumen, los `\input` de las secciones y los enlaces de los videos |
| `secciones/01_introduccion.tex` … `07_conclusiones.tex` | Las siete secciones del cuerpo (estructura de la guía DYNA) |
| `secciones/08_anexos.tex` | Anexos A–C: respuesta al profesor, desviaciones y compromisos (después de las referencias) |
| `secciones/09_compromisos_opcional.tex` | Tabla de compromisos que no entró al PDF (no se incluye en `main.tex`) |
| `referencias.bib` | Referencias. BibTeX solo imprime las citadas |
| `figuras/` | Las cinco figuras de la evaluación de test (PNG). El diagrama de arquitectura está dibujado con TikZ dentro de `secciones/04_metodologia.tex` |
| `scripts/figuras.py` | Copia las figuras desde `reportes/test/resultados/test/` |
| `scripts/verificar.py` | Revisa la fuente sin compilar: archivos, llaves, referencias, citas y marcas pendientes |

## Compilarlo

En Overleaf: **New Project → Upload Project**, subir un zip con `main.tex`, `referencias.bib`, `secciones/` y
`figuras/`, y compilar con **pdfLaTeX**. En el PC hace falta una distribución de LaTeX con `acmart` (en MiKTeX se
instala sola la primera vez):

```
cd articulo
pdflatex main
bibtex main
pdflatex main
pdflatex main
```

Antes de subirlo se puede revisar con `python articulo/scripts/verificar.py`, desde la raíz del repositorio.
