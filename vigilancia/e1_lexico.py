"""E1 — palabras clave por área, derivadas del perfil (perfiles/lexico.yaml).

Puntaje de un área: log(1 + coincidencias en el título × 3 + coincidencias por cada 1.000 palabras del
texto). Se usa la densidad y no el conteo para que la normativa larga no gane solo por longitud.
El puntaje de un área no depende del perfil; el del perfil sí:
    score(doc, perfil) = max_area peso(prioridad del área en el perfil) × puntaje(doc, área)
con peso P = 1, S = 0,5 y "–" = 0 (perfiles/taxonomia.yaml).

Uso:  python -m vigilancia.e1_lexico [--corpus data/corpus.parquet] [--out predicciones/e1.jsonl]
Escribe también <out>.areas.parquet con los puntajes por área y por perfil (los usa sampling.py).
"""
import argparse
import math
import re
import unicodedata

import pandas as pd
import yaml

from vigilancia import perfiles as pf
from vigilancia import prediccion

MAX_PALABRAS = 3000      # se lee el comienzo del texto: en normativa ahí están epígrafe y considerandos
UMBRAL_AREA = math.log1p(2.0)   # ~2 coincidencias por 1.000 palabras, o una en el título
UMBRAL_PROYECTO = 2


def normalizar(s):
    """Pasa a minúsculas y quita tildes y diéresis ('Energía Eléctrica' -> 'energia electrica').

    Args:
        s: texto (o cualquier valor, que se convierte a texto).

    Returns:
        str: el texto normalizado.
    """
    s = unicodedata.normalize("NFKD", str(s).lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def patron(terminos):
    """Un regex por lista de términos: inicio de palabra; completos si tienen 4 letras o menos.

    Los términos van normalizados y de más largo a más corto; un espacio en el término acepta cualquier espacio.

    Args:
        terminos: lista de palabras o frases.

    Returns:
        re.Pattern: el patrón compilado con todos los términos.
    """
    partes = []
    for t in sorted({normalizar(t) for t in terminos}, key=len, reverse=True):
        p = r"\b" + re.escape(t).replace(r"\ ", r"\s+")
        partes.append(p + r"\b" if len(t) <= 4 else p)
    return re.compile("|".join(partes))


class Lexico:
    """Léxico de E1 ya compilado: un regex por área y uno por proyecto.

    Attributes:
        areas: dict área (T1–T6) -> regex con sus términos en español e inglés.
        proyectos: dict proyecto (A1, A2, B1, B2) -> regex con sus términos.
    """

    def __init__(self, ruta=pf.DIR_PERFILES / "lexico.yaml"):
        """Lee el léxico y compila los patrones.

        Args:
            ruta: el YAML del léxico (por defecto perfiles/lexico.yaml).
        """
        with open(ruta, encoding="utf-8") as f:
            lex = yaml.safe_load(f)
        self.areas = {a: patron(v.get("es", []) + v.get("en", [])) for a, v in lex["areas"].items()}
        self.proyectos = {p: patron(v) for p, v in lex["proyectos"].items()}

    @staticmethod
    def _cuenta(rx, titulo, texto, n):
        """Coincidencias de un área: las del título valen 3; las del texto, por cada 1.000 palabras.

        La densidad se calcula sobre al menos 200 palabras, para que un texto corto no la infle.

        Args:
            rx: el regex del área.
            titulo: título normalizado.
            texto: texto normalizado (ya recortado a MAX_PALABRAS).
            n: número de palabras del texto.

        Returns:
            float: coincidencias del título × 3 + coincidencias por cada 1.000 palabras del texto.
        """
        return len(rx.findall(titulo)) * 3 + len(rx.findall(texto)) * 1000 / max(n, 200)

    def puntajes(self, titulo, texto):
        """Puntajes de un documento por área (sin perfil) y por proyecto.

        Args:
            titulo: título del documento.
            texto: texto del documento; se leen sus primeras MAX_PALABRAS palabras.

        Returns:
            tuple[dict, dict]: área -> log(1 + coincidencias ponderadas) y proyecto -> coincidencias del título ×
            UMBRAL_PROYECTO + coincidencias del texto.
        """
        titulo = normalizar(titulo)
        palabras = normalizar(texto).split()[:MAX_PALABRAS]
        texto, n = " ".join(palabras), len(palabras)
        areas = {a: math.log1p(self._cuenta(rx, titulo, texto, n)) for a, rx in self.areas.items()}
        proys = {p: len(rx.findall(titulo)) * UMBRAL_PROYECTO + len(rx.findall(texto))
                 for p, rx in self.proyectos.items()}
        return areas, proys


def puntuar(corpus, perfiles=None, lexico=None):
    """DataFrame con doc_id, e1_<área> (sin perfil), e1_<perfil> y los proyectos con coincidencias.

    Un proyecto entra en proyectos_<perfil> si llega a UMBRAL_PROYECTO y alguna de sus áreas pasa UMBRAL_AREA.

    Args:
        corpus: documentos con doc_id, titulo y texto.
        perfiles: perfiles cargados (dict de perfiles.todos); por defecto, A y B.
        lexico: un Lexico; por defecto, el de perfiles/lexico.yaml.

    Returns:
        pd.DataFrame: una fila por documento.
    """
    perfiles = perfiles or pf.todos()
    lexico = lexico or Lexico()
    filas = []
    for doc in corpus.itertuples(index=False):
        areas, proys = lexico.puntajes(doc.titulo, doc.texto)
        fila = {"doc_id": doc.doc_id, **{f"e1_{a}": v for a, v in areas.items()}}
        for k, p in perfiles.items():
            fila[f"e1_{k}"] = max(p["areas"][a]["peso"] * v for a, v in areas.items())
            predichas = {a for a, v in areas.items() if v >= UMBRAL_AREA}
            fila[f"proyectos_{k}"] = [pr["id"] for pr in p["proyectos"]
                                      if proys[pr["id"]] >= UMBRAL_PROYECTO and predichas & set(pr["areas"])]
        filas.append(fila)
    return pd.DataFrame(filas)


def registros(puntajes, perfiles=None):
    """Pasa los puntajes de E1 al formato común de predicción.

    Args:
        puntajes: el DataFrame de `puntuar`.
        perfiles: perfiles cargados; por defecto, A y B.

    Yields:
        dict: una línea por (documento, perfil) con score = e1_<perfil>, las áreas que pasan UMBRAL_AREA y los
        proyectos del perfil.
    """
    perfiles = perfiles or pf.todos()
    for fila in puntajes.to_dict("records"):
        areas = [a for a in pf.AREAS if fila[f"e1_{a}"] >= UMBRAL_AREA]
        for k in perfiles:
            yield prediccion.registro(fila["doc_id"], k, score=round(fila[f"e1_{k}"], 4), areas=areas,
                                      proyectos=fila[f"proyectos_{k}"])


def main():
    """Puntúa el corpus con E1 y escribe el JSONL y <out>.areas.parquet (este sin las columnas de proyectos)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.parquet")
    ap.add_argument("--out", default="predicciones/e1.jsonl")
    args = ap.parse_args()
    corpus = pd.read_parquet(args.corpus, columns=["doc_id", "titulo", "texto"])
    p = puntuar(corpus)
    prediccion.escribir(registros(p), args.out)
    p.drop(columns=[c for c in p if c.startswith("proyectos_")]).to_parquet(args.out + ".areas.parquet")
    print(f"E1: {len(p)} documentos -> {args.out}")


if __name__ == "__main__":
    main()
