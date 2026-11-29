"""Copia al artículo las figuras de la evaluación única de test.

Las figuras salen de ``python scripts/evaluar_test.py`` (22 nov 2026) y están en
``reportes/test/resultados/test/``, que no se versiona. Este script las copia a
``articulo/figuras/`` con nombres cortos, para que el proyecto de Overleaf no dependa
del resto del repositorio. No recalcula nada: solo copia los PNG.

Única edición: en la figura de confiabilidad se quita la franja de la leyenda, porque
las dos leyendas (una por perfil) quedaron superpuestas. Los colores y los ECE se
explican en el pie de la figura (Figura de calibración en ``secciones/05_resultados.tex``).

Uso, desde la raíz del repositorio::

    python articulo/scripts/figuras.py
"""

import hashlib
import shutil
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
ORIGEN = RAIZ / "reportes" / "test" / "resultados" / "test"
DESTINO = RAIZ / "articulo" / "figuras"

# Nombre en reportes/test/resultados/test -> nombre en articulo/figuras
COPIAS = {
    "figura1_precision_exhaustividad.png": "pr_test.png",
    "figura3_pi2_con_dirigidos.png": "pi2_test.png",
    "figura4_ablaciones.png": "ablaciones_test.png",
    "figura5_nivel2.png": "nivel2_agente.png",
}

# La leyenda de la figura 2 empieza en la fila 911 (medido sobre el PNG de 1649 x 961).
# Se corta en la 890: queda el rótulo del eje x (termina en la fila 871) y sale la leyenda.
CONFIABILIDAD = ("figura2_confiabilidad.png", "confiabilidad_test.png", 890)


def md5(ruta):
    """Calcula el md5 de un archivo.

    Args:
        ruta (Path): archivo que se lee.

    Returns:
        str: el md5 en hexadecimal.
    """
    return hashlib.md5(ruta.read_bytes()).hexdigest()


def copiar(nombre, nuevo):
    """Copia una figura tal cual.

    Args:
        nombre (str): nombre del PNG en ``ORIGEN``.
        nuevo (str): nombre que tendrá en ``DESTINO``.

    Raises:
        FileNotFoundError: si la figura de origen no existe.
    """
    origen = ORIGEN / nombre
    shutil.copyfile(origen, DESTINO / nuevo)
    print(f"{nombre} -> figuras/{nuevo} (md5 {md5(origen)})")


def recortar_leyenda(nombre, nuevo, fila):
    """Copia una figura sin la franja inferior, donde está la leyenda.

    Args:
        nombre (str): nombre del PNG en ``ORIGEN``.
        nuevo (str): nombre que tendrá en ``DESTINO``.
        fila (int): primera fila (en píxeles) que se quita.

    Raises:
        FileNotFoundError: si la figura de origen no existe.
        ValueError: si la fila no está dentro de la imagen.
    """
    origen = ORIGEN / nombre
    with Image.open(origen) as im:
        ancho, alto = im.size
        if not 0 < fila < alto:
            raise ValueError(f"fila {fila} fuera de la imagen ({alto} filas)")
        im.crop((0, 0, ancho, fila)).save(DESTINO / nuevo)
    print(f"{nombre} -> figuras/{nuevo} (md5 {md5(origen)}; sin las filas {fila}-{alto - 1})")


def main():
    """Copia todas las figuras del artículo."""
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nombre, nuevo in COPIAS.items():
        copiar(nombre, nuevo)
    recortar_leyenda(*CONFIABILIDAD)


if __name__ == "__main__":
    main()
