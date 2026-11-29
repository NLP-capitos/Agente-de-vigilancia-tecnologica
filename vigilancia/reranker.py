"""Línea base reranker (PLAN, "Líneas base fuertes"): un cross-encoder puntúa cada par (área del perfil, documento).

El cross-encoder es bge-reranker-v2-m3, multilingüe, y el par es (descripción del área desde el perfil, documento). El
puntaje del perfil es el máximo sobre sus áreas de la probabilidad del par, ponderada por la prioridad (P = 1, S = 0,5;
las áreas "–" no cuentan). No se entrena: predecir test no lo contamina, así que no pide --confirmo-test.

Documentos: por defecto, la muestra de 600 (dev y test) y, desde el 21 nov, los 108 sensibles dirigidos de test
(data/muestra_sensibles.csv), que hacen falta para PI2. Con --ids, los de esa lista (un doc_id por línea). Los textos
salen de data/corpus.parquet (los de la muestra son idénticos a los de data/muestra.parquet, que se usaba antes).

Reanudación (21 nov): lo que ya está en la salida (las líneas del documento para A y B y su fila en
<out>.areas.parquet) no se recalcula: se copia tal cual. Así, los 600 de la corrida del 22 oct no cambian y solo se
agregan los que faltan. Se guarda cada --trozo documentos. Las opciones que cambian el puntaje van en <out>.firma.json,
y no se mezclan con una salida hecha con otras: la del 22 oct, que no tiene ese archivo, es de 512 tokens (comprobado
el 21 nov). Si existe predicciones/.parar, termina limpio entre área y área (código de salida 3); lo del trozo en curso
se repite al volver a correr. Con --pendientes solo cuenta lo que falta, por (documento, perfil), sin escribir nada
(scripts/corrida). Solo para pruebas, la variable de entorno VIGILANCIA_PARADA cambia el archivo de parada.

Uso:    python -m vigilancia.reranker [--max-tokens 512] [--ids lista.txt]
Salida: predicciones/reranker.jsonl (score = máximo ponderado; p_relevante vacío: no es una probabilidad calibrada),
        predicciones/reranker.areas.parquet (probabilidad por perfil y área) y predicciones/reranker.firma.json
Necesita la GPU libre (apagar antes el servidor del LLM; en la cola, con el modelo "ninguno"): ~1 s por documento, en
fp16. Sin GPU (o con --dispositivo cpu) va en fp32 y es mucho más lento. Modelo: BAAI/bge-reranker-v2-m3, Apache 2.0.
"""
import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sentence_transformers import CrossEncoder

from vigilancia import perfiles as pf
from vigilancia import prediccion

MODELO = "BAAI/bge-reranker-v2-m3"
MAX_PALABRAS = 350
FIRMA_22OCT = {"modelo": MODELO, "max_palabras": MAX_PALABRAS, "max_tokens": 512}   # la de una salida sin firma


def texto_doc(d):
    """Texto del documento para el par: título y las primeras MAX_PALABRAS palabras del resumen (o del texto).

    Args:
        d: fila del corpus con titulo, resumen y texto; si el resumen está vacío, se usa el texto.

    Returns:
        str: el texto del documento.
    """
    cuerpo = d["resumen"] if isinstance(d["resumen"], str) and d["resumen"] else d["texto"]
    return f"{d['titulo']}. " + " ".join(str(cuerpo).split()[:MAX_PALABRAS])


def parar_si_pedido(detalle=""):
    """prediccion.parar_si_pedido: termina limpio (código de salida 3) si existe predicciones/.parar.

    Solo para pruebas, la variable de entorno VIGILANCIA_PARADA pone otro archivo en su lugar, para no detener la cola
    al probar.

    Args:
        detalle: texto que se agrega al aviso, por ejemplo en qué documentos iba.

    Raises:
        SystemExit: con el código 3 (prediccion.SALIDA_PARADA), si existe el archivo de parada.
    """
    otro = os.environ.get("VIGILANCIA_PARADA")
    if not otro:
        prediccion.parar_si_pedido(detalle)
    elif Path(otro).exists():
        print(f"Parada pedida (existe {otro}). {detalle} Al volver a correr, continúa donde iba.", flush=True)
        raise SystemExit(prediccion.SALIDA_PARADA)


def documentos(ruta_ids):
    """doc_id a predecir, sin repetidos y en orden: los de --ids o, por defecto, la muestra de 600 y los 108 sensibles.

    Args:
        ruta_ids: archivo con un doc_id por línea (--ids), o None.

    Returns:
        list[str]: los doc_id, en el orden en que aparecen por primera vez.
    """
    if ruta_ids:
        with open(ruta_ids, encoding="utf-8") as f:
            ids = [l.strip() for l in f if l.strip()]
    else:
        ids = [d for c in ("muestra.csv", "muestra_sensibles.csv") for d in pd.read_csv(pf.RAIZ / "data" / c)["doc_id"]]
    return list(dict.fromkeys(ids))


def ya_hecho(out, ruta_areas):
    """Lo que ya está en la salida, para no recalcularlo.

    Un documento a medias, por un apagón entre los dos archivos, no cuenta como hecho y se rehace.

    Args:
        out: Path del JSONL de salida.
        ruta_areas: Path de <out>.areas.parquet.

    Returns:
        tuple: (filas, lineas, areas, completos). filas: todas las líneas del JSONL; lineas: (doc_id, perfil) -> su
        primera línea, en su orden; areas: la tabla de áreas; completos: los documentos con líneas de todos los
        perfiles y fila de áreas.
    """
    filas = prediccion.leer(out) if out.exists() else []
    lineas = {}
    for r in filas:
        lineas.setdefault((r["doc_id"], r["perfil"]), r)
    areas = pd.read_parquet(ruta_areas) if ruta_areas.exists() else pd.DataFrame({"doc_id": pd.Series([], dtype=object)})
    completos = {d for d in areas["doc_id"] if all((d, k) in lineas for k in pf.PERFILES)}
    return filas, lineas, areas, completos


def guardar(regs, areas, out, ruta_areas, ruta_firma, firma):
    """Escribe la salida completa en archivos temporales y luego los pone en su lugar.

    Así un apagón no deja un archivo a medias. El parquet va antes que el JSONL: si se corta entre los dos, esos
    documentos quedan incompletos y se rehacen.

    Args:
        regs: todas las líneas del JSONL (lo ya hecho y lo nuevo).
        areas: la tabla de probabilidades por perfil y área.
        out: Path del JSONL de salida.
        ruta_areas: Path de <out>.areas.parquet.
        ruta_firma: Path de <out>.firma.json.
        firma: las opciones que cambian el puntaje (modelo, max_palabras y max_tokens).
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = {r: r.with_name(r.name + ".tmp") for r in (ruta_firma, ruta_areas, out)}
    tmp[ruta_firma].write_text(json.dumps(firma, ensure_ascii=False), encoding="utf-8")
    areas.to_parquet(tmp[ruta_areas])
    prediccion.escribir(regs, tmp[out])
    for r in (ruta_firma, ruta_areas, out):
        os.replace(tmp[r], r)


def main():
    """Puntúa los documentos que faltan, por trozos, y guarda la salida completa después de cada trozo.

    Raises:
        SystemExit: si la salida que ya existe se hizo con otras opciones, si algún doc_id no está en el corpus o,
            con el código 3, si se pidió parar.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--lote", type=int, default=8)
    ap.add_argument("--ids", help="lista de doc_id, uno por línea (por defecto, la muestra de 600 y los 108 sensibles)")
    ap.add_argument("--trozo", type=int, default=100, help="documentos por guardado (reanudación)")
    ap.add_argument("--dispositivo", default="auto", help="auto (la GPU si hay), cuda o cpu")
    ap.add_argument("--pendientes", action="store_true", help="solo cuenta lo que falta (lo usa scripts/corrida)")
    ap.add_argument("--out", default="predicciones/reranker.jsonl")
    args = ap.parse_args()

    out = pf.RAIZ / args.out
    ruta_areas, ruta_firma = out.with_suffix(".areas.parquet"), out.with_suffix(".firma.json")
    firma = {"modelo": MODELO, "max_palabras": MAX_PALABRAS, "max_tokens": args.max_tokens}
    if out.exists():   # no se mezclan predicciones hechas con opciones distintas
        previa = json.loads(ruta_firma.read_text(encoding="utf-8")) if ruta_firma.exists() else FIRMA_22OCT
        if previa != firma:
            raise SystemExit(f"{args.out} se hizo con otras opciones ({previa}; ahora {firma}): use otro --out")
    ids = documentos(args.ids)
    filas, lineas, areas, completos = ya_hecho(out, ruta_areas)
    faltan = [d for d in ids if d not in completos]
    n = len(pf.PERFILES)   # la línea que leen scripts/corrida/lanzar.ps1 y estado.ps1, por (documento, perfil)
    print(f"PENDIENTES {len(faltan) * n} HECHAS {(len(ids) - len(faltan)) * n} DUPLICADAS {len(filas) - len(lineas)}",
          flush=True)
    if args.pendientes or not faltan:
        return
    parar_si_pedido()

    dispositivo = args.dispositivo if args.dispositivo != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet", columns=["doc_id", "titulo", "resumen", "texto"])
    corpus = corpus.drop_duplicates("doc_id").set_index("doc_id")
    sin_texto = [d for d in faltan if d not in corpus.index]
    if sin_texto:
        raise SystemExit(f"{len(sin_texto)} doc_id no están en data/corpus.parquet; p. ej., {sin_texto[0]}")
    modelo = CrossEncoder(MODELO, max_length=args.max_tokens, device=dispositivo,
                          model_kwargs={"torch_dtype": torch.float16 if dispositivo == "cuda" else torch.float32})
    print(f"{len(faltan)} documentos por predecir, en {dispositivo}", flush=True)
    perfiles = {k: pf.cargar(k) for k in pf.PERFILES}
    # Lo ya hecho se conserva tal cual y en su orden; lo nuevo se agrega al final
    regs = [r for (d, _), r in lineas.items() if d in completos]
    areas = areas[areas["doc_id"].isin(completos)].drop_duplicates("doc_id")
    for b in range(0, len(faltan), args.trozo):
        trozo = faltan[b: b + args.trozo]
        docs = [texto_doc(corpus.loc[d]) for d in trozo]
        fila, nuevos = {"doc_id": trozo}, []
        for k, p in perfiles.items():
            puntaje = np.zeros(len(trozo))
            for a, area in p["areas"].items():
                if area["peso"] == 0:
                    continue
                parar_si_pedido(f"Iba en los documentos {b + 1}-{b + len(trozo)} de {len(faltan)}.")
                prob = modelo.predict([(pf.texto_area(p, a), t) for t in docs], batch_size=args.lote,
                                      activation_fn=torch.nn.Sigmoid(), show_progress_bar=False)
                fila[f"rr_{k}_{a}"] = prob
                puntaje = np.maximum(puntaje, prob * area["peso"])
            nuevos += [prediccion.registro(d, k, score=float(s)) for d, s in zip(trozo, puntaje)]
        regs += nuevos
        areas = pd.DataFrame(fila) if areas.empty else pd.concat([areas, pd.DataFrame(fila)], ignore_index=True)
        guardar(regs, areas, out, ruta_areas, ruta_firma, firma)
        print(f"  {b + len(trozo)}/{len(faltan)} documentos guardados", flush=True)
    print(f"{len(regs)} predicciones -> {args.out}")


if __name__ == "__main__":
    main()
