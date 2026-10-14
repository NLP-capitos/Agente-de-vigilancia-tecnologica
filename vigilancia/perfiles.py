"""Carga de perfiles (perfiles/A.yaml, B.yaml) y de la taxonomía común."""
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
DIR_PERFILES = RAIZ / "perfiles"
PERFILES = ("A", "B")
AREAS = ("T1", "T2", "T3", "T4", "T5", "T6")


def _yaml(nombre):
    with open(DIR_PERFILES / nombre, encoding="utf-8") as f:
        return yaml.safe_load(f)


def taxonomia():
    return _yaml("taxonomia.yaml")


def cargar(perfil):
    """Devuelve el perfil como dict, con `peso` (según su prioridad) agregado a cada área."""
    p = _yaml(f"{perfil}.yaml")
    pesos = taxonomia()["peso_prioridad"]
    for area in p["areas"].values():
        area["peso"] = pesos[area["prioridad"]]
    return p


def todos():
    return {k: cargar(k) for k in PERFILES}


def texto_area(perfil, area):
    """Descripción de un área desde el punto de vista del perfil (la usa E3)."""
    a = perfil["areas"][area]
    return f"{a['nombre']}. {a['descripcion']} Ejemplos: {a['ejemplos']}."
