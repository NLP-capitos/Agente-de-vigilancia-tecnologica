"""Ejemplos (few-shot) del agente v9.

Para cada documento y perfil, los documentos más parecidos de un "banco" de documentos que etiquetó Claude con la
guía v2, separados en relevantes (nota 4–5 PARA ESE PERFIL) y no relevantes (1–3). Hay dos bancos (BANCOS); cada
versión del agente dice cuál usa (`banco` en config/agente.yaml):
  extra                la muestra extra de 200 (anotaciones/claude.csv, bloque `extra`; textos en
                       data/muestra_extra.parquet). Es el banco de v9 (24 oct): se conserva para que v9 se reproduzca.
  extra_entrenamiento  (25 oct, el de por defecto) la extra de 200 + los lotes nivelados con particion ==
                       entrenamiento (307; anotaciones/claude_relevantes*.csv y data/particion_relevantes.csv; textos
                       de data/corpus.parquet). Es el banco de v9_qwen3. Nunca entra el dev auxiliar (dev_llm).

Por qué solo esos: los ejemplos no pueden salir de dev ni de test (serían respuestas del examen), ni de dev_llm, que
sirve para comparar versiones del agente. La extra y los lotes son conjuntos aparte, sin documentos de los 600 ni
del lote dirigido de test (igual se comprueba aquí y se quitan si aparecieran). Los 40 de validación de la extra son
parte de los 200, así que se usan con la etiqueta de Claude. Son etiquetas de otro LLM (validadas contra una persona
en esos 40: κ binario 0,84 en A y 0,54 en B): el agente las ve solo como ejemplos, nunca se evalúa con ellas.

Similitud: coseno entre embeddings de multilingual-e5-base (el modelo de E3) del título y un recorte del texto
(fewshot.recorte: en normativa, la parte resolutiva), con el prefijo "query: " en los dos lados, que es lo que
recomienda E5 para comparar textos del mismo tipo. Por cada (documento, perfil) se guardan los K relevantes y los K
no relevantes más parecidos, con su similitud; el agente usa los primeros (config/agente.yaml, v9: 2 y 2).

Corre en la GPU (menos de un minuto) ANTES de levantar el LLM: los dos no caben juntos en 4 GB. Si la GPU no tiene
memoria libre, usa la CPU.

Uso:   python -m vigilancia.fewshot --ids predicciones/ids_dev180.txt predicciones/ids_dev_llm.txt   # v9_qwen3
       python -m vigilancia.fewshot --banco extra --ids predicciones/ids_dev140.txt                  # v9 (24 oct)
       python -m vigilancia.fewshot --particion dev
Los documentos pueden ser de la muestra o de cualquier parte del corpus (dev_llm no está en la muestra); el texto
sale de data/corpus.parquet, que es el mismo de la muestra.
Salida: un archivo por banco (VECINOS): predicciones/vecinos_fewshot_entrenamiento.json (extra_entrenamiento) o
predicciones/vecinos_fewshot.json (extra). Si ya existe con los mismos ejemplos, etiquetas y modelo, solo agrega los
documentos que falten; si algo de eso cambió, lo recalcula todo.
"""
import argparse
import functools
import hashlib
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

from vigilancia import muestra_relevantes
from vigilancia import perfiles as pf

MODELO = "intfloat/multilingual-e5-base"   # el de E3, ya en la caché local
BANCOS = {  # nombre: de dónde salen los ejemplos (queda en los metadatos de los vecinos)
    "extra": "anotaciones/claude.csv (bloque extra) + data/muestra_extra.parquet",
    "extra_entrenamiento": "anotaciones/claude.csv (bloque extra) + anotaciones/claude_relevantes*.csv (particion "
                           "entrenamiento de data/particion_relevantes.csv) + data/corpus.parquet",
}
BANCO = "extra_entrenamiento"              # el de python -m vigilancia.fewshot sin --banco
VECINOS = {"extra": pf.RAIZ / "predicciones" / "vecinos_fewshot.json",
           "extra_entrenamiento": pf.RAIZ / "predicciones" / "vecinos_fewshot_entrenamiento.json"}
PALABRAS_SIMILITUD = 300                   # recorte que se compara (E5 lee hasta 512 tokens)
RESUELVE = re.compile(r"R\s?E\s?S\s?U\s?E\s?L\s?V\s?E|ACUERDA")   # el mismo patrón de agente.recortar


def recorte(doc, palabras):
    """Lo que dice el documento en `palabras` palabras, sin el encabezado de trámite.

    El título ya trae el epígrafe ("Por la cual…"). En normativa, el recorte va desde "RESUELVE" o "ACUERDA"; en los
    acuerdos del CNO que no lo traen, es el final (lo que aprueban y a quién aplica, como el recorte_final de v6); en
    lo demás, el comienzo (el resumen en investigación, la descripción del riesgo en CISA). "[…]" marca lo que se
    saltó.

    Args:
        doc: el documento, con `texto` y `fuente` (dict o fila).
        palabras: cuántas palabras se dejan.

    Returns:
        str: el recorte.
    """
    texto = doc["texto"] if isinstance(doc["texto"], str) else ""
    p, antes = texto.split(), ""
    if doc["fuente"] in ("creg", "cno"):
        m = RESUELVE.search(texto)
        if m:
            p, antes = texto[m.start():].split(), "[…] "
        elif doc["fuente"] == "cno" and len(p) > palabras:
            return "[…] " + " ".join(p[-palabras:])
    return antes + " ".join(p[:palabras]) + (" […]" if len(p) > palabras else "")


def texto_similitud(doc):
    """Texto que se compara con E5: el título y el recorte de PALABRAS_SIMILITUD palabras.

    Args:
        doc: el documento, con `titulo`, `texto` y `fuente`.

    Returns:
        str: título y recorte, en un solo texto.
    """
    return f"{doc['titulo']}. {recorte(doc, PALABRAS_SIMILITUD)}"


@functools.lru_cache(maxsize=2)
def ejemplos(banco):
    """Los candidatos a ejemplo del banco (BANCOS) con las notas de Claude.

    Por seguridad se quita cualquier documento de los 600 (piloto, dev, test), del lote dirigido de test o del dev
    auxiliar (dev_llm): solo se leen sus doc_id, nunca sus etiquetas.

    Args:
        banco: "extra" o "extra_entrenamiento".

    Returns:
        pandas.DataFrame: columnas doc_id, fuente, titulo, texto, rel_A y rel_B; índice doc_id, en orden.

    Raises:
        SystemExit: si el banco no existe o tiene documentos repetidos.
    """
    if banco not in BANCOS:
        raise SystemExit(f"Banco de ejemplos desconocido: {banco} (opciones: {', '.join(BANCOS)})")
    et = pd.read_csv(pf.RAIZ / "anotaciones" / "claude.csv")
    et = et[(et["anotador"] == "claude") & (et["bloque"] == "extra")]
    et = et.sort_values("guardado_utc").drop_duplicates("doc_id", keep="last")   # la última versión guardada
    textos = pd.read_parquet(pf.RAIZ / "data" / "muestra_extra.parquet", columns=["doc_id", "fuente", "titulo", "texto"])
    d = textos.merge(et[["doc_id", "rel_A", "rel_B"]], on="doc_id")
    if banco == "extra_entrenamiento":  # + los lotes nivelados, solo la partición de entrenamiento
        lote = muestra_relevantes.etiquetas("entrenamiento")[["doc_id", "rel_A", "rel_B"]]
        corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet", columns=["doc_id", "fuente", "titulo", "texto"])
        d = pd.concat([d, corpus.merge(lote, on="doc_id")], ignore_index=True)
    d["fuente"] = d["fuente"].astype(str)
    prohibidos = muestra_relevantes.ids_dev_llm()
    for nombre in ("muestra.csv", "muestra_sensibles.csv"):
        ruta = pf.RAIZ / "data" / nombre
        if ruta.exists():
            prohibidos |= set(pd.read_csv(ruta, usecols=["doc_id"])["doc_id"])
    if d["doc_id"].isin(prohibidos).any():
        print(f"Aviso: {d['doc_id'].isin(prohibidos).sum()} ejemplos están en los 600, en test o en dev_llm y se "
              f"quitan", flush=True)
        d = d[~d["doc_id"].isin(prohibidos)]
    if d["doc_id"].duplicated().any():
        raise SystemExit(f"Documentos repetidos en el banco {banco}: {d.loc[d['doc_id'].duplicated(), 'doc_id'].tolist()[:3]}")
    return d.sort_values("doc_id").set_index("doc_id", drop=False)


def huella(ej):
    """Identifica el conjunto de ejemplos y sus etiquetas: si cambian, los vecinos guardados ya no sirven.

    Args:
        ej: los ejemplos de `ejemplos`.

    Returns:
        str: los primeros 16 caracteres del SHA-1 de las columnas doc_id, rel_A y rel_B.
    """
    return hashlib.sha1(ej[["doc_id", "rel_A", "rel_B"]].to_csv(index=False).encode("utf-8")).hexdigest()[:16]


@functools.lru_cache(maxsize=4)
def cargar_vecinos(ruta, banco):
    """Los vecinos que guardó main().

    Exige que se hayan calculado con este banco y con sus ejemplos y etiquetas actuales. Los vecinos de v9 (24 oct) no
    guardaban el banco: eran de la extra.

    Args:
        ruta: el JSON de vecinos (VECINOS).
        banco: el banco que usa la versión del agente.

    Returns:
        dict: `meta` y `perfiles`; por perfil y doc_id, los relevantes y los no relevantes más parecidos, cada uno
        como [doc_id, similitud].

    Raises:
        SystemExit: si el archivo no existe o se calculó con otro banco, otros ejemplos u otras etiquetas.
    """
    ruta = Path(ruta)
    if not ruta.exists():
        raise SystemExit(f"No existe {ruta}: python -m vigilancia.fewshot --banco {banco} --ids <los documentos a evaluar>")
    v = json.load(open(ruta, encoding="utf-8"))
    if v["meta"].get("banco", "extra") != banco or v["meta"]["huella_ejemplos"] != huella(ejemplos(banco)):
        raise SystemExit(f"{ruta} se calculó con otro banco, otros ejemplos u otras etiquetas: vuelva a correr "
                         f"python -m vigilancia.fewshot --banco {banco} --out {ruta}")
    return v


def faltantes(doc_ids, perfiles, ruta, banco):
    """doc_id sin vecinos para alguno de los perfiles.

    Args:
        doc_ids: los documentos que se van a evaluar.
        perfiles: los perfiles que se evalúan.
        ruta: el JSON de vecinos.
        banco: el banco que usa la versión del agente.

    Returns:
        list[str]: los doc_id que faltan, en orden.

    Raises:
        SystemExit: si el archivo de vecinos no sirve (ver `cargar_vecinos`).
    """
    v = cargar_vecinos(ruta, banco)["perfiles"]
    return sorted({d for d in doc_ids for k in perfiles if d not in v.get(k, {})})


def embeber(textos, modelo=MODELO):
    """Embeddings normalizados de E5 para una lista de textos, con el prefijo "query: ".

    Usa la GPU si tiene memoria libre y, si no (por ejemplo, con el LLM arriba), la CPU. No descarga nada: el modelo
    tiene que estar en la caché.

    Args:
        textos: los textos que se van a comparar.
        modelo: modelo de sentence-transformers; por defecto, el de E3.

    Returns:
        numpy.ndarray: una fila por texto, de norma 1.
    """
    os.environ.setdefault("HF_HUB_OFFLINE", "1")         # el modelo ya está en la caché: nada de descargas
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    import torch
    from sentence_transformers import SentenceTransformer

    def codificar(dispositivo):
        """Carga el modelo en `dispositivo` y codifica los textos.

        Args:
            dispositivo: "cuda" o "cpu".

        Returns:
            numpy.ndarray: los embeddings normalizados.
        """
        m = SentenceTransformer(modelo, device=dispositivo)
        return m.encode(["query: " + t for t in textos], batch_size=16, normalize_embeddings=True,
                        show_progress_bar=False)

    if torch.cuda.is_available():
        try:
            return codificar("cuda")
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            print("La GPU no tiene memoria libre (¿el LLM está arriba?): se usa la CPU", flush=True)
    return codificar("cpu")


def main():
    """Calcula los vecinos de los documentos pedidos y los guarda en el JSON del banco.

    Si el archivo ya existe con los mismos ejemplos, etiquetas y modelo, solo agrega los documentos que faltan.

    Raises:
        SystemExit: si se pide test sin --confirmo-test o si el banco no sirve (ver `ejemplos`).
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", nargs="+", default=[str(pf.RAIZ / "predicciones" / "ids_dev140.txt")],
                    help="uno o varios archivos con doc_id, de la muestra o de cualquier parte del corpus "
                         "(p. ej. predicciones/ids_dev180.txt predicciones/ids_dev_llm.txt)")
    ap.add_argument("--particion", choices=["dev", "test"], help="en vez de --ids")
    ap.add_argument("--confirmo-test", action="store_true")
    ap.add_argument("--banco", choices=list(BANCOS), default=BANCO,
                    help="de dónde salen los ejemplos: extra_entrenamiento (v9_qwen3) o extra (v9, 24 oct)")
    ap.add_argument("--k", type=int, default=8, help="vecinos que se guardan de cada clase (el agente usa los primeros)")
    ap.add_argument("--out", help="por defecto, el archivo del banco: " + ", ".join(
        f"{b} -> {r.relative_to(pf.RAIZ).as_posix()}" for b, r in VECINOS.items()))
    args = ap.parse_args()

    if args.particion:
        if args.particion == "test" and not args.confirmo_test:
            raise SystemExit("Test se corre una sola vez, al final (PLAN). Agregue --confirmo-test para hacerlo.")
        m = pd.read_parquet(pf.RAIZ / "data" / "muestra.parquet", columns=["doc_id", "particion"])
        ids = set(m.loc[m["particion"] == args.particion, "doc_id"])
    else:
        ids = {l.strip() for ruta in args.ids for l in open(ruta, encoding="utf-8") if l.strip()}
    # El texto sale del corpus: es el mismo de data/muestra.parquet, y así sirven también los documentos que no
    # están en la muestra (dev_llm)
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet", columns=["doc_id", "fuente", "titulo", "texto"])
    docs = corpus[corpus["doc_id"].isin(ids)]
    if len(docs) < len(ids):
        print(f"Aviso: {len(ids) - len(docs)} doc_id no están en el corpus y se omiten", flush=True)
    docs = docs.assign(fuente=docs["fuente"].astype(str))

    ej = ejemplos(args.banco)
    rel = {k: (ej[f"rel_{k}"] >= 4).to_numpy() for k in pf.PERFILES}
    meta = {"modelo": MODELO, "k": args.k, "huella_ejemplos": huella(ej),
            "texto": f"título + recorte de {PALABRAS_SIMILITUD} palabras (fewshot.recorte), prefijo 'query: '",
            "ejemplos": BANCOS[args.banco], "n_ejemplos": len(ej),
            "relevantes": {k: int(r.sum()) for k, r in rel.items()}}
    if args.banco != "extra":  # los vecinos de v9 (24 oct) no guardaban el banco; así siguen valiendo
        meta["banco"] = args.banco
    out = Path(args.out) if args.out else VECINOS[args.banco]
    vec = json.load(open(out, encoding="utf-8")) if out.exists() else None
    if vec and vec["meta"] != meta:
        print(f"{out.name} se calculó con otros ejemplos, etiquetas o modelo: se recalcula todo", flush=True)
        vec = None
    vec = vec or {"meta": meta, "perfiles": {k: {} for k in pf.PERFILES}}
    hechos = set.intersection(*(set(vec["perfiles"][k]) for k in pf.PERFILES))
    faltan = docs[~docs["doc_id"].isin(hechos)]
    print(f"{len(docs)} documentos, {len(faltan)} sin vecinos | {len(ej)} ejemplos; relevantes: "
          + ", ".join(f"{k} {n}" for k, n in meta["relevantes"].items()), flush=True)
    if faltan.empty:
        return

    t = time.time()
    X = embeber([texto_similitud(d) for d in ej.to_dict("records")] +
                [texto_similitud(d) for d in faltan.to_dict("records")])
    S = X[len(ej):] @ X[:len(ej)].T                        # (documentos, ejemplos)
    ids_ej = ej["doc_id"].to_numpy()
    for i, doc_id in enumerate(faltan["doc_id"]):
        orden = [j for j in np.argsort(-S[i]) if ids_ej[j] != doc_id]
        for k in pf.PERFILES:
            vec["perfiles"][k][doc_id] = {
                c: [[ids_ej[j], round(float(S[i, j]), 4)] for j in orden if rel[k][j] == es_rel][: args.k]
                for c, es_rel in (("relevantes", True), ("no_relevantes", False))}
    out.parent.mkdir(exist_ok=True)
    json.dump(vec, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # Resumen: similitud media del ejemplo más parecido de cada clase
    for k in pf.PERFILES:
        v = [vec["perfiles"][k][d] for d in faltan["doc_id"]]
        print(f"Perfil {k}: similitud media del relevante más parecido {np.mean([x['relevantes'][0][1] for x in v]):.3f}, "
              f"del no relevante más parecido {np.mean([x['no_relevantes'][0][1] for x in v]):.3f}", flush=True)
    print(f"{len(faltan)} documentos en {time.time() - t:.0f} s -> {out}", flush=True)


if __name__ == "__main__":
    main()
