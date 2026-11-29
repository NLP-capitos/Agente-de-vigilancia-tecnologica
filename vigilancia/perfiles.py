"""Carga de perfiles (perfiles/A.yaml, B.yaml) y de la taxonomía común."""
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
DIR_PERFILES = RAIZ / "perfiles"
PERFILES = ("A", "B")
AREAS = ("T1", "T2", "T3", "T4", "T5", "T6")


def _yaml(nombre):
    """Lee un YAML de la carpeta perfiles/.

    Args:
        nombre: nombre del archivo, por ejemplo "A.yaml".

    Returns:
        dict: el contenido del archivo.
    """
    with open(DIR_PERFILES / nombre, encoding="utf-8") as f:
        return yaml.safe_load(f)


def taxonomia():
    """Devuelve la taxonomía común: tipos de hallazgo, pesos de prioridad (P/S/–) y decisiones.

    Returns:
        dict: el contenido de perfiles/taxonomia.yaml.
    """
    return _yaml("taxonomia.yaml")


def cargar(perfil):
    """Devuelve el perfil como dict, con `peso` (según su prioridad) agregado a cada área.

    Args:
        perfil: letra del perfil, "A" o "B".

    Returns:
        dict: el YAML del perfil; cada área de `areas` trae además `peso` (P = 1,0, S = 0,5, – = 0).
    """
    p = _yaml(f"{perfil}.yaml")
    pesos = taxonomia()["peso_prioridad"]
    for area in p["areas"].values():
        area["peso"] = pesos[area["prioridad"]]
    return p


def todos():
    """Carga los dos perfiles.

    Returns:
        dict: {"A": perfil A, "B": perfil B}, cada uno como lo devuelve `cargar`.
    """
    return {k: cargar(k) for k in PERFILES}


def texto_area(perfil, area):
    """Descripción de un área desde el punto de vista del perfil (la usa E3).

    Args:
        perfil: el perfil ya cargado (dict de `cargar`).
        area: clave del área, de "T1" a "T6".

    Returns:
        str: nombre, descripción y ejemplos del área, en un solo texto.
    """
    a = perfil["areas"][area]
    return f"{a['nombre']}. {a['descripcion']} Ejemplos: {a['ejemplos']}."
