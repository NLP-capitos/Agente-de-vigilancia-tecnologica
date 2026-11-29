"""Verifica que un cambio de documentación no tocó el código.

Compara cada archivo .py con su copia de respaldo después de quitar docstrings y comentarios: si el árbol sintáctico
(AST) es el mismo, el comportamiento no cambió. Se usó al agregar docstrings en formato Google (25 nov 2026).

Uso:
    python scripts/verificar_solo_docstrings.py <carpeta_respaldo> [archivos o carpetas ...]
"""
import ast
import sys
from pathlib import Path


def sin_docstrings(codigo):
    """Devuelve el AST del código sin docstrings, listo para comparar.

    Args:
        codigo: texto de un archivo de Python.

    Returns:
        str: volcado del AST sin las cadenas de documentación (los comentarios no llegan al AST).
    """
    arbol = ast.parse(codigo)
    for nodo in ast.walk(arbol):
        if isinstance(nodo, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            cuerpo = nodo.body
            if cuerpo and isinstance(cuerpo[0], ast.Expr) and isinstance(getattr(cuerpo[0], "value", None), ast.Constant) \
                    and isinstance(cuerpo[0].value.value, str):
                nodo.body = cuerpo[1:] or ([] if isinstance(nodo, ast.Module) else [ast.Pass()])
    return ast.dump(arbol, include_attributes=False)


def main():
    """Compara los archivos pedidos con el respaldo e imprime los que cambiaron de código."""
    respaldo = Path(sys.argv[1])
    objetivos = [Path(p) for p in sys.argv[2:]] or [Path("vigilancia"), Path("scripts"), Path("demo"), Path("anotacion")]
    archivos = [f for o in objetivos for f in ([o] if o.is_file() else sorted(o.rglob("*.py")))]
    malos = 0
    for f in archivos:
        viejo = respaldo / f
        if not viejo.exists():
            print(f"NUEVO (sin respaldo): {f}")
            continue
        if sin_docstrings(viejo.read_text(encoding="utf-8")) != sin_docstrings(f.read_text(encoding="utf-8")):
            print(f"CAMBIÓ EL CÓDIGO: {f}")
            malos += 1
    print(f"{len(archivos)} archivos revisados; {malos} con cambios de código.")
    sys.exit(1 if malos else 0)


if __name__ == "__main__":
    main()
