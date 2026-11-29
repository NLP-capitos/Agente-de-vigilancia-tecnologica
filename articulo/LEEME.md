# Artículo final (plantilla ACM, en español)

Fuente LaTeX del artículo del proyecto, con la plantilla de ACM para conferencias
(`\documentclass[sigconf]{acmart}`, la misma de "ACM Conference Proceedings – Primary Article Template" en Overleaf).
Todas las cifras salen de reportes ya congelados; aquí no se calcula nada.

## Qué hay

| Ruta | Contenido |
| --- | --- |
| `main.tex` | Preámbulo, título, autores, resumen en español e inglés, y los `\input` de las secciones |
| `secciones/01_introduccion.tex` … `07_conclusiones.tex` | Las siete secciones del cuerpo (estructura de la guía DYNA) |
| `secciones/08_declaracion.tex` | Agradecimientos, uso de IA y contribuciones (sin número, antes de las referencias) |
| `secciones/anexos.tex` | Anexos A–C: respuesta al profesor, desviaciones y compromisos (después de las referencias) |
| `referencias.bib` | 58 referencias, todas citadas |
| `figuras/` | Las cinco figuras de la evaluación de test (PNG). El diagrama de arquitectura está dibujado con TikZ dentro de `secciones/04_metodologia.tex` |
| `scripts/figuras.py` | Copia las figuras desde `reportes/test/resultados/test/` |
| `scripts/verificar.py` | Revisa el fuente sin compilar |

## Subirlo a Overleaf

1. Armar un zip solo con lo que necesita LaTeX (sin `scripts/` ni este archivo). Desde la carpeta `articulo/`:

   ```
   # PowerShell
   Compress-Archive -Path main.tex, referencias.bib, secciones, figuras -DestinationPath ..\articulo_overleaf.zip
   # Git Bash o Linux
   zip -r ../articulo_overleaf.zip main.tex referencias.bib secciones figuras
   ```

2. En Overleaf: *New Project → Upload Project* y subir el zip.
3. En *Menu*: compilador **pdfLaTeX** y documento principal **`main.tex`**. Overleaf corre BibTeX solo.
4. No hay que subir `acmart.cls` ni `ACM-Reference-Format.bst`: vienen en la distribución de TeX de Overleaf.

Para la entrega se pide el PDF y el código fuente: el PDF se descarga de Overleaf y el fuente es el mismo zip
(o *Menu → Download → Source*).

## Compilarlo en el PC

`acmart` **no está instalado** en el MiKTeX del PC del equipo, y no se instaló nada para este artículo. Si el equipo
decide instalarlo (MiKTeX lo ofrece la primera vez que compila), el comando es:

```
latexmk -pdf main.tex
# o, a mano:
pdflatex main && bibtex main && pdflatex main && pdflatex main
```

### Lo que se revisó sin acmart (28 nov 2026)

- `python articulo/scripts/verificar.py`: llaves y entornos que cierran, `\ref` con su `\label`, `\cite` con su entrada
  en el `.bib`, figuras que existen, caracteres que `pdflatex` no escribe, `%`, `_` y `#` sin escapar, y números con
  punto decimal en el texto en español. Resultado: 0 errores, 0 avisos y 3 pendientes a propósito (abajo).
- Una copia en una carpeta temporal, con la clase cambiada por `article` a dos columnas, letra de 9 pt y la caja de
  texto de `sigconf` (7 × 9,25 pulgadas), compilada con `pdflatex --disable-installer` y `plainnat`: 0 errores,
  0 referencias o citas sin definir y ninguna línea más ancha que la columna. Es solo una aproximación al formato de ACM.
- Avisos esperados: BibTeX avisa que `arxiv_tou` no tiene año (la propuesta lo cita "s. f."). `acmart` puede avisar
  que no hay bloque `CCSXML`; los conceptos van con `\ccsdesc`.

### Páginas (estimado con la copia de prueba)

| Parte | Páginas |
| --- | --- |
| Cuerpo (resumen a conclusiones y agradecimientos) | unas 15 (las referencias empiezan en la página 16 de la copia, que pone el resumen en una página aparte) |
| Referencias | unas 2,5 |
| Anexos | unas 3,5 |

El límite del curso es 20 páginas sin referencias ni anexos. En Overleaf, con `acmart`, el número exacto puede moverse
una página para arriba o para abajo.

## Español

El idioma va con `\usepackage[english,spanish,es-nolayout,es-noshorthands,es-tabla]{babel}`:

- `es-noshorthands` quita los atajos de babel (`<`, `>`, `~`, `"` y el punto decimal en matemáticas), que suelen chocar
  con `acmart`, con las tablas y con `hyperref`.
- `es-nolayout` deja el formato de `acmart` tal cual (títulos de sección y listas).
- `es-tabla` pone "Tabla" en vez de "Cuadro".
- `english` está cargado para el resumen en inglés, que va dentro del mismo `abstract` (acmart guarda uno solo).

**Si babel diera problemas en Overleaf**, la alternativa es cambiar esa línea por

```latex
\usepackage[english]{babel}
\addto\captionsenglish{%
  \renewcommand{\tablename}{Tabla}\renewcommand{\figurename}{Figura}%
  \renewcommand{\refname}{Referencias}\renewcommand{\abstractname}{Resumen}}
```

El entorno `otherlanguage` del resumen en inglés puede quedarse. Se pierde la división de palabras en español y el
espacio fino antes de `%`. Los encabezados de ACM ("CCS Concepts", "Keywords") quedan en inglés en los dos casos.

Convenciones del texto: coma decimal (0,73), punto de miles (17.509), intervalos como `[0,52; 0,87]` y porcentajes con
`\%` (babel pone el espacio fino). Los números dentro de `$...$` llevan la coma entre llaves: `$0{,}05$`.

## Figuras

```
python articulo/scripts/figuras.py
```

Copia las cinco figuras de `reportes/test/resultados/test/` (evaluación única de test del 22 nov) con nombres cortos.
La única edición es en la de confiabilidad: se quitó la franja de la leyenda, que quedaba superpuesta; los colores y
los ECE están en el pie de la figura. Las curvas de precisión–exhaustividad son sin ponderar (lo dice el pie), mientras
que la tabla principal de PI1 es ponderada.

## De dónde sale cada cifra

| Parte del artículo | Fuente |
| --- | --- |
| Corpus, muestra, decisiones | `docs/informe_borrador.md` y `docs/bitacora_informe.md` |
| Acuerdo entre anotadores | `reportes/acuerdo_piloto.md`, `acuerdo_dev.md`, `acuerdo_test.md`, `acuerdo_validacion_llm.md` |
| Dev | `reportes/resultados_devcons/dev/tablas.md`, `reportes/calibracion_e4_v3_qwen3.md`, `reportes/robustez_parafrasis_devcons.md` |
| Test: PI1, PI2, ablaciones, calibración, robustez, control | `reportes/test/` (`resumen.md` dice qué archivo va a cada tabla) |
| Errores de test | `reportes/test/errores_test.md` |
| Nivel 2 (PI3) | `reportes/nivel2.md` y `data/nivel2/acuerdo_pool.md` |
| Trabajo relacionado | `docs/propuesta.pdf` y referencias verificadas en `referencias.bib` |

Cada archivo de `secciones/` dice en su encabezado de qué reportes salen sus tablas. Las cifras de McNemar de test son
las de `reportes/test/pi1.md`: en B el agente no supera con significancia a E3 (p = 0,749) ni a SetFit (p = 0,324).

## Pendiente (lo escribe el equipo)

Lo que falta sale en rojo en el PDF (`\pendiente{...}`) y `verificar.py` lo lista:

1. **Contribuciones** de cada integrante (`secciones/08_declaracion.tex`).
2. **Enlace al video** (`secciones/anexos.tex`, tabla de compromisos).
3. **Licencia y publicación del repositorio** (misma tabla).

Además: los correos de los autores no van en el PDF (en `main.tex` hay un comentario para agregarlos si el equipo
quiere), y conviene revisar los dos `\ccsdesc` de `main.tex` antes de entregar.
