"""Línea base SetFit (PLAN): multilingual-e5-base ajustado de forma contrastiva y una regresión logística encima.

Es una de las "Líneas base fuertes" del PLAN, con un modelo por perfil.

Es el método de SetFit (Tunstall et al., 2022) implementado con sentence-transformers y torch, sin la librería
`setfit` (que exige otras dependencias):
  1. Datos de entrenamiento, que se pueden combinar:
     - --n-debiles: etiquetas débiles balanceadas (las mismas reglas de metadatos de E2); 0 = ninguna. Salen del
       corpus sin la muestra de 600, la extra, los 108 sensibles dirigidos (test) y los dos lotes nivelados
       (entrenamiento y dev_llm; 25 oct), así que nunca son documentos de evaluación ni repiten los de Claude.
     - --oro: etiquetas humanas de dev (relevante = nota 4 o 5); cada una cuenta --peso-humano veces.
     - --claude: etiquetas de Claude (guía v2), solo para entrenar, nunca para evaluar: las 200 de la muestra extra
       (anotaciones/claude.csv, bloque extra; κ binario frente a una persona 0,84 en A y 0,54 en B) y, desde el
       25 oct, los lotes nivelados con particion == entrenamiento (307; vigilancia.muestra_relevantes). Nunca las
       de dev_llm, dev ni test. Se reporta con y sin ellas.
  Nunca entrenan test (420), los 108 sensibles ni dev_llm; con --folds, tampoco los documentos que predice cada fold.
  El código lo comprueba antes de entrenar cada modelo.
  Con --dev-llm también se predicen los 155 del dev auxiliar (dev_llm, etiquetados por Claude), para compararlo
  con el agente en ellos. Van en el mismo JSONL (son otros doc_id). Con --folds, su probabilidad es el promedio de
  los K modelos (ninguno los vio); sin --folds, la del único modelo.
  2. Ajuste contrastivo: pares del mismo rótulo (similitud 1) y de rótulo distinto (0), pérdida coseno-MSE.
     Con --iteraciones 0 no hay ajuste: queda e5 congelado + regresión logística (ablación).
  3. Cabeza: regresión logística sobre los embeddings ajustados.

Dos modos:
  - Sin --folds: se entrena con todo y se predice dev. Si se usan etiquetas de dev, sus métricas en dev son optimistas
    (el modelo ya vio esos documentos). Con --confirmo-test predice además test (420) y los 108 sensibles dirigidos
    (PI2): es el modo de la corrida final. Cambio del 21 nov: antes este modo predecía la muestra de 600 (dev y test)
    sin pedir confirmación y sin los 108. Con las mismas opciones el entrenamiento no cambia, y las probabilidades de
    los documentos que ya se predecían quedan iguales salvo diferencias de redondeo (~1e-7, al codificar en otros lotes).
  - Con --folds K (necesita --oro; no admite --confirmo-test): validación cruzada sobre los documentos de dev con
    etiqueta humana. K folds estratificados por la relevancia del perfil; cada documento se predice con un modelo
    entrenado sin él (predicción out-of-fold), así que la métrica de dev no es optimista. La salida solo tiene esos
    documentos (y dev_llm con --dev-llm). Los folds son los mismos con y sin --claude (comparación pareada).

Parada y reanudación (21 nov, como en vigilancia.xlmr; para la cola de scripts/corrida): <out>.parcial.jsonl guarda cada
(perfil, fold) terminado, con las opciones de la corrida; al volver a correr con las mismas opciones no se repite, y se
borra al escribir la salida completa. Cada fold tiene sus propias semillas, así que el resultado no depende de si la
corrida se reanudó. Si existe predicciones/.parar, termina limpio (código de salida 3) entre fold y fold o cada 20
pasos del ajuste; lo del fold a medias se repite. Si la salida ya existe y no hay parcial, no hace nada: para rehacerla,
bórrela o use otro --out. Con --pendientes solo cuenta los (perfil, fold) que faltan, sin escribir nada. Solo para
pruebas, la variable de entorno VIGILANCIA_PARADA cambia el archivo de parada (así se prueba sin detener la cola).

Necesita la GPU libre: apague antes el servidor del LLM (en la cola, con el modelo "ninguno"). --dispositivo cpu, solo
para pruebas pequeñas.
Uso:    python -m vigilancia.setfit_base [--oro anotaciones/oro.csv] [--iteraciones 5]
        python -m vigilancia.setfit_base --oro predicciones/oro_dev_consenso.csv --folds 5 --n-debiles 0 \
            --peso-humano 1 --iteraciones 20 --max-tokens 256 --lote 8 --checkpointing --claude --dev-llm \
            --out predicciones/setfit_consenso.jsonl
        python -m vigilancia.setfit_base --oro predicciones/oro_dev_consenso.csv --n-debiles 0 --peso-humano 1 \
            --iteraciones 20 --max-tokens 256 --lote 8 --checkpointing --claude --confirmo-test \
            --out predicciones/setfit_consenso_test.jsonl
Salida: predicciones/setfit.jsonl (o --out), en el formato común (score = p_relevante = probabilidad de la cabeza).
"""
import argparse
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sentence_transformers import SentenceTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold

from vigilancia import muestra_relevantes
from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia.e2_tfidf import etiquetas
from vigilancia.e3_semantico import MODELO

SEMILLA = 20261020
MAX_TOKENS = 128   # con 256 no cabe en 4 GB de VRAM sin --checkpointing: Windows pagina la memoria y no avanza


def parar_si_pedido(detalle=""):
    """prediccion.parar_si_pedido: termina limpio (código de salida 3) si existe predicciones/.parar.

    Solo para pruebas, la variable de entorno VIGILANCIA_PARADA pone otro archivo en su lugar, para no detener la cola
    al probar.

    Args:
        detalle: texto que se agrega al aviso, por ejemplo en qué perfil y fold iba.

    Raises:
        SystemExit: con el código 3 (prediccion.SALIDA_PARADA), si existe el archivo de parada.
    """
    otro = os.environ.get("VIGILANCIA_PARADA")
    if not otro:
        prediccion.parar_si_pedido(detalle)
    elif Path(otro).exists():
        print(f"Parada pedida (existe {otro}). {detalle} Al volver a correr, continúa donde iba.", flush=True)
        raise SystemExit(prediccion.SALIDA_PARADA)


def texto(d):
    """Textos de entrada de e5: "passage: " + título + las primeras 300 palabras del resumen (o del texto, sin resumen).

    Args:
        d: documentos del corpus.

    Returns:
        list[str]: un texto por documento, en el mismo orden.
    """
    return ("passage: " + d["titulo"].fillna("") + ". " + d["resumen"].fillna(d["texto"].fillna(""))
            .map(lambda t: " ".join(t.split()[:300]))).tolist()


def pares(y, iteraciones, rng):
    """Por cada ejemplo e iteración, un par positivo (mismo rótulo) y uno negativo (rótulo distinto).

    Args:
        y: rótulos binarios (0 o 1) de los ejemplos.
        iteraciones: cuántos pares de cada clase se arman por ejemplo.
        rng: generador de números al azar.

    Returns:
        list[tuple[int, int, float]]: (i, j, similitud objetivo: 1.0 o 0.0), en orden aleatorio.
    """
    pos = {c: np.flatnonzero(y == c) for c in (0, 1)}
    out = []
    for _ in range(iteraciones):
        for i, c in enumerate(y):
            out.append((i, int(rng.choice(pos[c])), 1.0))
            out.append((i, int(rng.choice(pos[1 - c])), 0.0))
    rng.shuffle(out)
    return out


def ajustar(textos, y, iteraciones, lote, lr, rng, max_tokens=MAX_TOKENS, checkpointing=False, dispositivo=None,
            aviso_parada=""):
    """Ajuste contrastivo de e5 (paso 2): pérdida coseno-MSE sobre los pares de `pares`.

    La matriz de embeddings de palabras queda congelada para que quepa en 4 GB de VRAM. En la GPU usa precisión mixta.
    Cada 20 pasos mira si se pidió parar e imprime la pérdida, el tiempo y la memoria.

    Args:
        textos: textos de entrenamiento (de `texto`).
        y: rótulos binarios de esos textos.
        iteraciones: pares por ejemplo (con 0 no hay pasos: e5 queda como estaba).
        lote: pares por paso.
        lr: tasa de aprendizaje de AdamW.
        rng: generador de números al azar para armar los pares.
        max_tokens: largo máximo del texto en tokens.
        checkpointing: si se activa gradient checkpointing (menos memoria, algo más de cómputo).
        dispositivo: "cuda" o "cpu"; con None, la GPU si hay.
        aviso_parada: texto del aviso si se pide parar.

    Returns:
        SentenceTransformer: el modelo ajustado, en modo de evaluación.

    Raises:
        SystemExit: con el código 3, si existe el archivo de parada (lo del fold a medias se repite al reanudar).
    """
    modelo = SentenceTransformer(MODELO, device=dispositivo or ("cuda" if torch.cuda.is_available() else "cpu"))
    modelo.max_seq_length = max_tokens
    if checkpointing:  # recalcula activaciones en vez de guardarlas: menos memoria, algo más de cómputo
        modelo[0].auto_model.gradient_checkpointing_enable()
    # La matriz de embeddings de palabras (250k × 768, ~70 % de los parámetros) se congela: con ella, pesos,
    # gradientes y estados de AdamW no caben en 4 GB de VRAM y Windows pagina la memoria (el paso 0 no termina).
    for prm in modelo[0].auto_model.embeddings.word_embeddings.parameters():
        prm.requires_grad = False
    opt = torch.optim.AdamW([prm for prm in modelo.parameters() if prm.requires_grad], lr=lr)
    en_gpu = modelo.device.type == "cuda"
    escala = torch.amp.GradScaler(enabled=en_gpu)
    ps = pares(y, iteraciones, rng)
    modelo.train()
    t0 = time.time()
    for b in range(0, len(ps), lote):
        if (b // lote) % 20 == 0:   # cada 20 pasos, si se pidió parar (no toca las semillas: no cambia el resultado)
            parar_si_pedido(aviso_parada)
        trozo = ps[b: b + lote]
        a = modelo.tokenize([textos[i] for i, _, _ in trozo])
        c = modelo.tokenize([textos[j] for _, j, _ in trozo])
        # tokenize() también devuelve campos que no son tensores: solo se mueven los tensores a la GPU
        a, c = ({k: v.to(modelo.device) if torch.is_tensor(v) else v for k, v in x.items()} for x in (a, c))
        obj = torch.tensor([s for _, _, s in trozo], device=modelo.device)
        with torch.autocast(modelo.device.type, enabled=en_gpu):
            ea = modelo(a)["sentence_embedding"]
            ec = modelo(c)["sentence_embedding"]
            perdida = torch.nn.functional.mse_loss(torch.cosine_similarity(ea, ec).float(), obj)
        opt.zero_grad()
        escala.scale(perdida).backward()
        escala.step(opt)
        escala.update()
        if (b // lote) % 20 == 0:  # cada 20 pasos, con el tiempo: así se ve enseguida si la GPU está paginando
            mem = f", {torch.cuda.max_memory_allocated() / 2**30:.1f} GB" if en_gpu else ""
            print(f"  paso {b // lote}/{len(ps) // lote}: pérdida {perdida.item():.3f} "
                  f"({time.time() - t0:.0f} s{mem})", flush=True)
    modelo.eval()
    return modelo


def humanas(ruta, muestra):
    """Etiquetas humanas (doc_id, rel_A, rel_B) de dev; las de test nunca se usan para entrenar.

    Args:
        ruta: CSV de etiquetas humanas (--oro).
        muestra: data/muestra.csv ya leída, con la partición.

    Returns:
        pd.DataFrame: las filas del CSV que son de dev.
    """
    oro = pd.read_csv(ruta).merge(muestra[["doc_id", "particion"]], on="doc_id")
    return oro[oro["particion"] == "dev"]


def etiquetas_claude():
    """Etiquetas de Claude para entrenar (guía v2; ver el encabezado).

    Son las 200 de la muestra extra (la última versión guardada de cada una) y los lotes nivelados con
    particion == entrenamiento. Nunca dev_llm, dev ni test.

    Returns:
        pd.DataFrame: doc_id, rel_A y rel_B.
    """
    c = pd.read_csv(pf.RAIZ / "anotaciones" / "claude.csv")
    c = c[c["bloque"] == "extra"].sort_values("guardado_utc", kind="stable").drop_duplicates("doc_id", keep="last")
    lote = muestra_relevantes.etiquetas("entrenamiento")
    return pd.concat([c[["doc_id", "rel_A", "rel_B"]], lote[["doc_id", "rel_A", "rel_B"]]], ignore_index=True)


def con_etiqueta(corpus, notas, k):
    """Documentos del corpus con su etiqueta binaria para el perfil k (relevante = nota 4 o 5), en orden fijo.

    Args:
        corpus: el corpus.
        notas: etiquetas con doc_id y rel_<k>.
        k: el perfil, "A" o "B".

    Returns:
        tuple[pd.DataFrame, np.ndarray]: los documentos etiquetados, ordenados por doc_id, y su etiqueta (0 o 1).
    """
    d = corpus.merge(notas[["doc_id", f"rel_{k}"]], on="doc_id").sort_values("doc_id").reset_index(drop=True)
    return d, (d[f"rel_{k}"] >= 4).astype(int).to_numpy()


def main():
    """Entrena y predice por perfil (y por fold, con --folds), con parada y reanudación, y escribe el JSONL.

    Raises:
        SystemExit: si las opciones no son compatibles (--folds sin --oro o con --confirmo-test), si hay etiquetas
            de Claude o documentos de evaluación donde no deben estar (no debería pasar) o, con el código 3, si se
            pidió parar.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-debiles", type=int, default=2000, help="etiquetas débiles balanceadas (0 = ninguna)")
    ap.add_argument("--oro", help="CSV de etiquetas humanas (doc_id, rel_A, rel_B); se usan las de dev")
    ap.add_argument("--peso-humano", type=int, default=3, help="veces que cuenta cada etiqueta humana")
    ap.add_argument("--claude", action="store_true",
                    help="suma las etiquetas de Claude: muestra extra (200) + lotes nivelados de entrenamiento (307)")
    ap.add_argument("--dev-llm", action="store_true",
                    help="predice también los 155 del dev auxiliar (dev_llm), en el mismo JSONL")
    ap.add_argument("--folds", type=int, default=0, help="validación cruzada con K folds sobre dev (necesita --oro)")
    ap.add_argument("--iteraciones", type=int, default=5, help="pares por ejemplo (0 = sin ajuste contrastivo)")
    ap.add_argument("--lote", type=int, default=16)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--max-tokens", type=int, default=MAX_TOKENS, help="largo máximo del texto (memoria de la GPU)")
    ap.add_argument("--checkpointing", action="store_true", help="gradient checkpointing (para textos de 256 tokens)")
    ap.add_argument("--confirmo-test", action="store_true",
                    help="sin --folds, predice también test (420) y los 108 sensibles dirigidos")
    ap.add_argument("--dispositivo", default="auto", help="auto (la GPU si hay), cuda o cpu")
    ap.add_argument("--pendientes", action="store_true", help="solo cuenta los (perfil, fold) que faltan (scripts/corrida)")
    ap.add_argument("--out", default="predicciones/setfit.jsonl")
    args = ap.parse_args()
    if args.folds and not args.oro:
        raise SystemExit("--folds necesita --oro (la validación cruzada es sobre las etiquetas humanas de dev)")
    if args.folds and args.confirmo_test:
        raise SystemExit("--confirmo-test va sin --folds: la validación cruzada solo predice dev")

    # Punto de control: una línea por (perfil, fold) terminado, con sus predicciones y las opciones de la corrida
    # (`firma`): las líneas de una corrida con otras opciones no se reutilizan.
    out = pf.RAIZ / args.out
    punto = out.with_suffix(".parcial.jsonl")
    firma = {k: v for k, v in vars(args).items() if k not in ("out", "checkpointing", "dispositivo", "pendientes")}
    n_part = args.folds or 1
    total = len(pf.PERFILES) * n_part
    if not args.pendientes:
        prediccion.reparar(punto)   # una línea cortada por un apagón se quita (ese fold se repite)
    lineas = prediccion.leer(punto) if punto.exists() else []
    iguales = [r for r in lineas if r.get("firma") == firma]
    hechos = {(r["perfil"], r["fold"]): r for r in iguales}
    terminada = out.exists() and not punto.exists()
    if args.pendientes or terminada:   # la línea que leen scripts/corrida/lanzar.ps1 y estado.ps1
        hechas = total if terminada else len(hechos)
        print(f"PENDIENTES {total - hechas} HECHAS {hechas} DUPLICADAS {0 if terminada else len(iguales) - len(hechos)}",
              flush=True)
        if terminada and not args.pendientes:
            print(f"{args.out} ya existe: no se rehace (para rehacerla, bórrela o use otro --out)", flush=True)
        return
    if len(iguales) < len(lineas):
        print(f"{len(lineas) - len(iguales)} folds de {punto.name} se hicieron con otras opciones: se rehacen", flush=True)
    parar_si_pedido()

    dispositivo = args.dispositivo if args.dispositivo != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet")
    muestra = pd.read_csv(pf.RAIZ / "data" / "muestra.csv")
    dev_ids = set(muestra.loc[muestra["particion"] == "dev", "doc_id"])
    test_ids = set(muestra.loc[muestra["particion"] == "test", "doc_id"])
    extra = set(pd.read_csv(pf.RAIZ / "data" / "muestra_extra.csv")["doc_id"])
    sensibles = set(pd.read_csv(pf.RAIZ / "data" / "muestra_sensibles.csv")["doc_id"])   # lote dirigido de test
    lotes = set(pd.read_csv(muestra_relevantes.PARTICION)["doc_id"])                     # entrenamiento y dev_llm
    dev_llm_ids = muestra_relevantes.ids_dev_llm()
    pool = corpus[~corpus["doc_id"].isin(set(muestra["doc_id"]) | extra | sensibles | lotes)].reset_index(drop=True)
    # Sin --folds se predice dev y, con --confirmo-test, también test y los 108 sensibles (en el orden del corpus)
    ids_prueba = dev_ids | (test_ids | sensibles if args.confirmo_test else set())
    prueba = corpus[corpus["doc_id"].isin(ids_prueba)].reset_index(drop=True)
    oro = humanas(args.oro, muestra) if args.oro else None
    claude = etiquetas_claude() if args.claude else None
    if claude is not None and claude["doc_id"].isin(set(muestra["doc_id"]) | sensibles | dev_llm_ids).any():
        raise SystemExit("Hay etiquetas de Claude de documentos de dev, test o dev_llm: no se entrena con ellas")
    dev_llm = (corpus[corpus["doc_id"].isin(dev_llm_ids)].sort_values("doc_id").reset_index(drop=True)
               if args.dev_llm else None)
    print(f"Modelo {MODELO} en {dispositivo}", flush=True)

    for ip, k in enumerate(pf.PERFILES):
        if all((k, i) in hechos for i in range(n_part)):
            print(f"Perfil {k}: ya estaba hecho", flush=True)
            continue
        # Datos fijos (iguales en todos los folds): débiles y de Claude. Semilla propia por perfil, para que el
        # resultado no dependa de si la corrida se reanudó.
        rng = np.random.default_rng([SEMILLA, ip])
        fijos = []
        if args.n_debiles:
            y, _ = etiquetas(pool, pf.cargar(k))
            idx = {c: np.flatnonzero(y == c) for c in (0, 1)}
            n = args.n_debiles // 2
            sel = np.concatenate([rng.choice(idx[c], min(n, len(idx[c])), replace=False) for c in (0, 1)])
            fijos.append((pool.iloc[sel], y[sel].astype(int)))
        if claude is not None:
            fijos.append(con_etiqueta(corpus, claude, k))
        # Humanas: K folds estratificados (validación cruzada) o todas para entrenar y dev (y test) para predecir
        if args.folds:
            h, y_h = con_etiqueta(corpus, oro, k)
            skf = StratifiedKFold(args.folds, shuffle=True, random_state=SEMILLA)
            particiones = [(h.iloc[a], y_h[a], h.iloc[b]) for a, b in skf.split(h, y_h)]
        elif oro is not None:
            h, y_h = con_etiqueta(corpus, oro, k)
            particiones = [(h, y_h, prueba)]
        else:
            particiones = [(None, None, prueba)]

        for i, (h_tren, y_htren, a_predecir) in enumerate(particiones):
            if (k, i) in hechos:
                continue
            aviso = f"Iba en el perfil {k}, fold {i + 1}."
            parar_si_pedido(aviso)
            partes = fijos + ([(h_tren, y_htren)] * args.peso_humano if h_tren is not None else [])
            tren = pd.concat([d for d, _ in partes])
            y_tren = np.concatenate([yy for _, yy in partes])
            # Nunca test, los 108 sensibles ni dev_llm; con --folds, tampoco lo que predice este fold (sin --folds, dev
            # sí entrena: por eso sus métricas en dev son optimistas)
            prohibidos = test_ids | sensibles | dev_llm_ids | (set(a_predecir["doc_id"]) if args.folds else set())
            if tren["doc_id"].isin(prohibidos).any():
                raise SystemExit("Hay documentos de evaluación en el entrenamiento")   # no debería pasar
            print(f"Perfil {k}, fold {i + 1}/{n_part}: {len(tren)} ejemplos ({int(y_tren.sum())} positivos), "
                  f"{len(a_predecir)} a predecir" + (f" + {len(dev_llm)} de dev_llm" if dev_llm is not None else ""),
                  flush=True)
            rng_f = np.random.default_rng([SEMILLA, ip, i])
            torch.manual_seed(SEMILLA + 100 * ip + i)
            t_tren = texto(tren)
            modelo = ajustar(t_tren, y_tren, args.iteraciones, args.lote, args.lr, rng_f, args.max_tokens,
                             args.checkpointing, dispositivo, aviso)
            cabeza = LogisticRegression(max_iter=2000, class_weight="balanced")
            cabeza.fit(modelo.encode(t_tren, batch_size=32, normalize_embeddings=True), y_tren)
            p = cabeza.predict_proba(modelo.encode(texto(a_predecir), batch_size=32, normalize_embeddings=True))[:, 1]
            hechos[(k, i)] = {"perfil": k, "fold": i, "firma": firma,
                              "registros": [prediccion.registro(d, k, score=float(s), p_relevante=float(s))
                                            for d, s in zip(a_predecir["doc_id"], p)]}
            if dev_llm is not None:  # probabilidad de este modelo; al final se promedia entre folds
                p_llm = cabeza.predict_proba(modelo.encode(texto(dev_llm), batch_size=32, normalize_embeddings=True))[:, 1]
                hechos[(k, i)]["dev_llm"] = {d: float(s) for d, s in zip(dev_llm["doc_id"], p_llm)}
            with open(punto, "a", encoding="utf-8") as f:   # la línea completa, bajada a disco
                prediccion.agregar(f, hechos[(k, i)])
            print(f"Perfil {k}, fold {i + 1}/{n_part} guardado", flush=True)
            del modelo
            if dispositivo == "cuda":
                torch.cuda.empty_cache()
    regs = [r for k in pf.PERFILES for i in range(n_part) for r in hechos[(k, i)]["registros"]]
    if dev_llm is not None:  # dev_llm: promedio de los modelos de los folds (sin --folds, el único modelo)
        for k in pf.PERFILES:
            p = np.mean([[hechos[(k, i)]["dev_llm"][d] for d in dev_llm["doc_id"]] for i in range(n_part)], axis=0)
            regs += [prediccion.registro(d, k, score=float(s), p_relevante=float(s))
                     for d, s in zip(dev_llm["doc_id"], p)]
    prediccion.escribir(regs, out)
    punto.unlink(missing_ok=True)
    print(f"{len(regs)} predicciones -> {args.out}")


if __name__ == "__main__":
    main()
