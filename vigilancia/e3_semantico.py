"""E3 — similitud semántica entre el documento y la descripción de cada área del perfil (multilingual-E5).

- Cada documento se parte en pasajes: título + resumen, y ventanas de PALABRAS_PASAJE palabras del texto
  (hasta MAX_PASAJES). La similitud con un área es el máximo coseno sobre los pasajes, porque la parte
  relevante de un acto largo puede estar en cualquier artículo.
- Las descripciones de área cambian con el perfil (perfiles/<X>.yaml), así que hay una similitud por
  (documento, perfil, área). E5 usa los prefijos "query: " y "passage: ".
- El coseno de E5 vive en un rango estrecho (≈0,7–0,9), así que se convierte en percentil dentro del
  corpus por (perfil, área) antes de ponderar:
      score(doc, perfil) = max_area peso(prioridad) × percentil(sim(doc, perfil, área))
- Los embeddings de los pasajes se guardan en data/cache/ para no recalcularlos.

Uso:  python -m vigilancia.e3_semantico [--corpus data/corpus.parquet] [--out predicciones/e3.jsonl]
Escribe también <out>.areas.parquet con similitudes, percentiles y puntajes (los usa sampling.py).
"""
import argparse
import functools
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from vigilancia import perfiles as pf
from vigilancia import prediccion

MODELO = "intfloat/multilingual-e5-base"
PALABRAS_PASAJE = 200
MAX_PASAJES = 8
PERCENTIL_AREA = 0.90   # un área se predice si el documento está en su decil superior (se ajusta en dev)
CACHE = pf.RAIZ / "data" / "cache"


def pasajes(titulo, resumen, texto):
    """Parte un documento en pasajes: título + resumen y ventanas de PALABRAS_PASAJE palabras del texto.

    Se toman hasta MAX_PASAJES ventanas. Si la primera repite el resumen (en revistas, arXiv y OpenAlex el texto es
    el resumen), se quita.

    Args:
        titulo: título del documento.
        resumen: resumen (puede estar vacío).
        texto: texto del documento.

    Returns:
        list[str]: los pasajes; el primero siempre es título + resumen.
    """
    cabeza = " ".join(x for x in (titulo, resumen) if x)
    palabras = str(texto or "").split()
    ventanas = [" ".join(palabras[i:i + PALABRAS_PASAJE])
                for i in range(0, len(palabras), PALABRAS_PASAJE)][:MAX_PASAJES]
    if ventanas and resumen and ventanas[0].startswith(str(resumen)[:50]):
        ventanas = ventanas[1:]   # en revistas, arXiv y OpenAlex el texto es el resumen
    return [cabeza] + ventanas


@functools.lru_cache(maxsize=2)
def _modelo(nombre):
    """Carga el modelo de sentence-transformers una sola vez (queda en caché).

    Args:
        nombre: nombre del modelo en Hugging Face.

    Returns:
        SentenceTransformer: el modelo.
    """
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(nombre)


def embeber_corpus(corpus, nombre=MODELO, batch=32, cache=True):
    """Matriz de embeddings de pasajes y el índice del documento al que pertenece cada pasaje.

    Con `cache`, la matriz se guarda en data/cache/ con un nombre que sale del hash de los pasajes y del modelo, y
    se lee de ahí si ya existe.

    Args:
        corpus: documentos con doc_id, titulo, resumen y texto.
        nombre: modelo de embeddings.
        batch: tamaño del lote al codificar.
        cache: si se lee y se guarda la matriz en data/cache/.

    Returns:
        tuple[np.ndarray, np.ndarray]: embeddings normalizados (un pasaje por fila) y, por cada pasaje, la posición
        de su documento en `corpus`.
    """
    filas = list(corpus[["doc_id", "titulo", "resumen", "texto"]].itertuples(index=False))
    textos, dueno = [], []
    for i, d in enumerate(filas):
        ps = pasajes(d.titulo, d.resumen, d.texto)
        textos += ["passage: " + p for p in ps]
        dueno += [i] * len(ps)
    clave = hashlib.sha1(("\n".join(textos) + nombre).encode("utf-8")).hexdigest()[:16]
    ruta = CACHE / f"e3_{nombre.split('/')[-1]}_{clave}.npy"
    if cache and ruta.exists():
        return np.load(ruta), np.array(dueno)
    emb = _modelo(nombre).encode(textos, batch_size=batch, normalize_embeddings=True, show_progress_bar=True)
    if cache:
        CACHE.mkdir(parents=True, exist_ok=True)
        np.save(ruta, emb)
    return emb, np.array(dueno)


def puntuar(corpus, perfiles=None, nombre=MODELO, cache=True):
    """Similitud, percentil y puntaje de E3 por documento, perfil y área.

    La similitud con un área es el máximo coseno sobre los pasajes. El percentil se calcula dentro de los documentos
    de `corpus`, por (perfil, área).

    Args:
        corpus: documentos con doc_id, titulo, resumen y texto.
        perfiles: perfiles cargados (dict de perfiles.todos); por defecto, A y B.
        nombre: modelo de embeddings.
        cache: si se usa la caché de embeddings de data/cache/.

    Returns:
        pd.DataFrame: una fila por documento con doc_id, e3_sim_<perfil>_<área>, e3_pct_<perfil>_<área> y
        e3_<perfil> = max_área peso × percentil.
    """
    perfiles = perfiles or pf.todos()
    corpus = corpus.assign(resumen=corpus.get("resumen", pd.Series("", index=corpus.index)).fillna(""))
    emb, dueno = embeber_corpus(corpus, nombre, cache=cache)
    out = pd.DataFrame({"doc_id": corpus["doc_id"].to_numpy()})
    for k, p in perfiles.items():
        consultas = ["query: " + pf.texto_area(p, a) for a in pf.AREAS]
        q = _modelo(nombre).encode(consultas, normalize_embeddings=True)
        sim_pasajes = emb @ q.T                                       # (pasajes, áreas)
        sim = np.full((len(corpus), len(pf.AREAS)), -1.0)
        np.maximum.at(sim, dueno, sim_pasajes)                        # máximo por documento
        pct = pd.DataFrame(sim).rank(pct=True).to_numpy()
        pesos = np.array([p["areas"][a]["peso"] for a in pf.AREAS])
        for j, a in enumerate(pf.AREAS):
            out[f"e3_sim_{k}_{a}"] = sim[:, j]
            out[f"e3_pct_{k}_{a}"] = pct[:, j]
        out[f"e3_{k}"] = (pct * pesos).max(axis=1)
    return out


def registros(puntajes, perfiles=None):
    """Pasa los puntajes de E3 al formato común de predicción.

    Args:
        puntajes: el DataFrame de `puntuar`.
        perfiles: perfiles cargados; por defecto, A y B.

    Yields:
        dict: una línea por (documento, perfil) con score = e3_<perfil> y las áreas cuyo percentil llega a
        PERCENTIL_AREA.
    """
    perfiles = perfiles or pf.todos()
    for fila in puntajes.to_dict("records"):
        for k in perfiles:
            areas = [a for a in pf.AREAS if fila[f"e3_pct_{k}_{a}"] >= PERCENTIL_AREA]
            yield prediccion.registro(fila["doc_id"], k, score=round(fila[f"e3_{k}"], 4), areas=areas)


def main():
    """Puntúa el corpus con E3 (usa la GPU si está disponible) y escribe el JSONL y <out>.areas.parquet."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.parquet")
    ap.add_argument("--out", default="predicciones/e3.jsonl")
    ap.add_argument("--modelo", default=MODELO)
    args = ap.parse_args()
    corpus = pd.read_parquet(args.corpus, columns=["doc_id", "titulo", "resumen", "texto"])
    p = puntuar(corpus, nombre=args.modelo)
    prediccion.escribir(registros(p), args.out)
    p.to_parquet(args.out + ".areas.parquet")
    print(f"E3: {len(p)} documentos -> {args.out}")


if __name__ == "__main__":
    main()
