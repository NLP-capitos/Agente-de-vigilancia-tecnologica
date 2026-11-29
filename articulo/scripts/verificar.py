"""Revisa el fuente LaTeX del artículo sin compilarlo.

Sirve para encontrar errores comunes antes de subir el proyecto a Overleaf, donde sí está
la clase ``acmart``. Revisa:

- que existan los archivos de ``\\input`` y de ``\\includegraphics``;
- que las llaves ``{}`` y los ``\\begin``/``\\end`` cierren en cada archivo;
- que cada ``\\ref`` tenga su ``\\label`` y cada ``\\cite`` su entrada en ``referencias.bib``;
- caracteres que ``pdflatex`` no sabe escribir (letras griegas, flechas o símbolos sueltos);
- números seguidos de ``%`` sin barra, y ``_`` o ``#`` sin escapar en el texto;
- números con punto decimal en el texto en español (deben ir con coma);
- marcas que quedan por llenar (``\\pendiente{...}``, ``[PENDIENTE``, ``PROVISIONAL``).

Uso, desde la raíz del repositorio::

    python articulo/scripts/verificar.py

Devuelve 0 si no hay errores (los avisos no cuentan) y 1 si los hay.
"""

import re
import sys
from pathlib import Path

ARTICULO = Path(__file__).resolve().parents[1]
PRINCIPAL = ARTICULO / "main.tex"
BIB = ARTICULO / "referencias.bib"

# pdflatex con inputenc utf8 y fontenc T1 escribe Latin-1 y estas comillas y guiones.
PERMITIDOS = set("\u2013\u2014\u2018\u2019\u201c\u201d\u2026")

# Entornos cuyo contenido no es texto en español o no es texto.
ENTORNOS_INGLES = ("otherlanguage",)
ENTORNOS_MATE = ("equation", "equation*", "align", "align*")

# Números con punto que son nombres de versiones o licencias, no decimales.
PUNTO_PERMITIDO = ("Apache 2.0", "BY 4.0", "ND 4.0")


def sin_comentarios(linea):
    """Quita el comentario de una línea de LaTeX (lo que sigue a un % sin escapar).

    Args:
        linea (str): una línea del archivo.

    Returns:
        str: la línea sin el comentario.
    """
    return re.split(r"(?<!\\)%", linea, maxsplit=1)[0]


def archivos_del_articulo(principal):
    """Sigue los ``\\input`` desde el archivo principal.

    Args:
        principal (Path): ``main.tex``.

    Returns:
        tuple[list[Path], list[str]]: los archivos encontrados, en orden, y los errores
        (``\\input`` a archivos que no existen).
    """
    vistos, errores, pendientes = [], [], [principal]
    while pendientes:
        ruta = pendientes.pop(0)
        if ruta in vistos:
            continue
        vistos.append(ruta)
        for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
            for nombre in re.findall(r"\\input\{([^}]+)\}", sin_comentarios(linea)):
                destino = ARTICULO / (nombre if nombre.endswith(".tex") else nombre + ".tex")
                if destino.exists():
                    pendientes.append(destino)
                else:
                    errores.append(f"{ruta.name}:{n}: \\input a un archivo que no existe: {nombre}")
    return vistos, errores


def revisar_llaves_y_entornos(ruta, texto):
    """Revisa que las llaves y los entornos cierren dentro del archivo.

    Args:
        ruta (Path): archivo revisado (solo para los mensajes).
        texto (list[str]): líneas sin comentarios.

    Returns:
        list[str]: errores encontrados.
    """
    errores, nivel, pila = [], 0, []
    for n, linea in enumerate(texto, 1):
        limpia = re.sub(r"\\[{}]", "", linea)
        for c in limpia:
            nivel += c == "{"
            nivel -= c == "}"
            if nivel < 0:
                errores.append(f"{ruta.name}:{n}: se cierra una llave que no estaba abierta")
                nivel = 0
        for tipo, nombre in re.findall(r"\\(begin|end)\{([^}]+)\}", linea):
            if tipo == "begin":
                pila.append((nombre, n))
            elif not pila or pila[-1][0] != nombre:
                errores.append(f"{ruta.name}:{n}: \\end{{{nombre}}} sin su \\begin")
            else:
                pila.pop()
    if nivel:
        errores.append(f"{ruta.name}: quedan {nivel} llaves sin cerrar")
    for nombre, n in pila:
        errores.append(f"{ruta.name}:{n}: \\begin{{{nombre}}} sin su \\end")
    return errores


def texto_plano(linea):
    """Quita de una línea lo que no es texto: matemáticas, URL, etiquetas y argumentos técnicos.

    Args:
        linea (str): línea sin comentarios.

    Returns:
        str: lo que queda para revisar caracteres sin escapar.
    """
    linea = re.sub(r"\$[^$]*\$", " ", linea)
    linea = re.sub(r"\\(url|label|ref|cite|input|includegraphics|texttt|bibliography\w*|usepackage|"
                   r"usetikzlibrary|ccsdesc|documentclass|setcounter|setlength|cmidrule|newcommand|"
                   r"renewcommand|draw|node|begin|end)(\[[^\]]*\])?(\[[^\]]*\])?\{[^}]*\}", " ", linea)
    linea = re.sub(r"\\href\{[^}]*\}", " ", linea)
    return linea


def revisar_texto(ruta, lineas):
    """Busca caracteres problemáticos, símbolos sin escapar y números con punto decimal.

    Args:
        ruta (Path): archivo revisado (solo para los mensajes).
        lineas (list[str]): líneas originales del archivo.

    Returns:
        tuple[list[str], list[str]]: errores y avisos.
    """
    errores, avisos = [], []
    en_ingles = en_tikz = en_mate = False
    # En main.tex el preámbulo es código: el texto empieza en \begin{document}.
    en_preambulo = ruta.name == PRINCIPAL.name
    for n, original in enumerate(lineas, 1):
        linea = sin_comentarios(original)
        if "\\begin{document}" in linea:
            en_preambulo = False
        if any(f"\\begin{{{e}}}" in linea for e in ENTORNOS_INGLES):
            en_ingles = True
        if "\\begin{tikzpicture}" in linea:
            en_tikz = True
        if any(f"\\begin{{{e}}}" in linea for e in ENTORNOS_MATE):
            en_mate = True
        for c in linea:
            if ord(c) > 255 and c not in PERMITIDOS:
                errores.append(f"{ruta.name}:{n}: carácter que pdflatex no escribe: {c!r} (U+{ord(c):04X})")
        plano = texto_plano(linea)
        codigo = en_preambulo or en_tikz or en_mate
        for patron, nombre in ((r"(?<!\\)_", "_"), (r"(?<!\\)#", "#")):
            if not codigo and re.search(patron, plano):
                errores.append(f"{ruta.name}:{n}: {nombre} sin escapar en el texto")
        if not (codigo or en_ingles):
            for m in re.finditer(r"(?<![\w.\-/])\d+\.\d{1,2}(?![\d.]|\s*(?:cm|pt|mm|in|em|ex)\b)", plano):
                contexto = plano[max(0, m.start() - 7):m.end()]
                if not any(p in contexto for p in PUNTO_PERMITIDO):
                    avisos.append(f"{ruta.name}:{n}: número con punto decimal: {m.group(0)}")
        if any(f"\\end{{{e}}}" in linea for e in ENTORNOS_INGLES):
            en_ingles = False
        if "\\end{tikzpicture}" in linea:
            en_tikz = False
        if any(f"\\end{{{e}}}" in linea for e in ENTORNOS_MATE):
            en_mate = False
    return errores, avisos


def revisar_porcentajes(ruta, lineas):
    """Avisa si un número va seguido de % sin barra: LaTeX lo tomaría como comentario.

    Args:
        ruta (Path): archivo revisado (solo para los mensajes).
        lineas (list[str]): líneas originales del archivo.

    Returns:
        list[str]: errores encontrados.
    """
    errores = []
    for n, linea in enumerate(lineas, 1):
        if re.search(r"(?<!\\)\d%", linea):
            errores.append(f"{ruta.name}:{n}: número seguido de % sin escapar (se corta la línea)")
    return errores


def claves_bib(ruta):
    """Lee las claves de las entradas de un archivo BibTeX.

    Args:
        ruta (Path): ``referencias.bib``.

    Returns:
        list[str]: claves en el orden del archivo.
    """
    return re.findall(r"@\w+\{\s*([^,\s]+)\s*,", ruta.read_text(encoding="utf-8"))


def main():
    """Corre todas las revisiones e imprime errores, avisos y pendientes.

    Returns:
        int: 0 si no hay errores, 1 si los hay.
    """
    archivos, errores = archivos_del_articulo(PRINCIPAL)
    avisos, etiquetas, referencias, citas, pendientes = [], {}, [], [], []
    for ruta in archivos:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        sin_com = [sin_comentarios(l) for l in lineas]
        errores += revisar_llaves_y_entornos(ruta, sin_com)
        e, a = revisar_texto(ruta, lineas)
        errores += e
        avisos += a
        errores += revisar_porcentajes(ruta, lineas)
        for n, linea in enumerate(sin_com, 1):
            for etiqueta in re.findall(r"\\label\{([^}]+)\}", linea):
                if etiqueta in etiquetas:
                    errores.append(f"{ruta.name}:{n}: etiqueta repetida: {etiqueta}")
                etiquetas[etiqueta] = f"{ruta.name}:{n}"
            referencias += [(r, f"{ruta.name}:{n}") for r in re.findall(r"\\ref\{([^}]+)\}", linea)]
            for grupo in re.findall(r"\\cite[tp]?\*?(?:\[[^\]]*\])?\{([^}]+)\}", linea):
                citas += [(c.strip(), f"{ruta.name}:{n}") for c in grupo.split(",")]
            for imagen in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", linea):
                if not (ARTICULO / imagen).exists():
                    errores.append(f"{ruta.name}:{n}: no existe la figura {imagen}")
            pendientes += [f"{ruta.name}:{n}: {p}" for p in re.findall(r"\\pendiente\{([^}]*)\}", linea)]
            if ("[PENDIENTE" in linea or "PROVISIONAL" in linea) and r"\newcommand{\pendiente}" not in linea:
                pendientes.append(f"{ruta.name}:{n}: marca literal: {linea.strip()[:80]}")

    for r, donde in referencias:
        if r not in etiquetas:
            errores.append(f"{donde}: \\ref a una etiqueta que no existe: {r}")
    claves = claves_bib(BIB)
    repetidas = {c for c in claves if claves.count(c) > 1}
    for c in sorted(repetidas):
        errores.append(f"referencias.bib: clave repetida: {c}")
    for c, donde in citas:
        if c not in claves:
            errores.append(f"{donde}: \\cite a una clave que no está en referencias.bib: {c}")
    citadas = {c for c, _ in citas}
    sin_citar = [c for c in claves if c not in citadas]

    print(f"Archivos revisados: {', '.join(r.relative_to(ARTICULO).as_posix() for r in archivos)}")
    print(f"Etiquetas: {len(etiquetas)}; referencias cruzadas: {len(referencias)}; "
          f"citas: {len(citas)} ({len(citadas)} claves de {len(claves)} en el .bib)")
    if sin_citar:
        print(f"Entradas del .bib sin citar (BibTeX no las imprime): {', '.join(sin_citar)}")
    for titulo, lista in (("AVISOS", avisos), ("PENDIENTES", pendientes), ("ERRORES", errores)):
        print(f"\n{titulo} ({len(lista)})")
        for x in lista:
            print(f"  {x}")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
