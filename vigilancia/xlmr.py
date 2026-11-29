"""Línea base XLM-R (PLAN, "Debería"; plan vigente, paso 4): XLM-Roberta ajustado de punta a punta.

Clasifica relevante o no relevante, con un modelo por perfil. Se escogió XLM-R y no mDeBERTa porque el tokenizador de
mDeBERTa necesita `sentencepiece`, que no está en el entorno NLP.

Mismas particiones, exclusiones y validación cruzada que vigilancia.setfit_base, para que la comparación sea pareada
(usa sus funciones y su semilla):
  - Entrenamiento: --n-debiles (etiquetas débiles balanceadas, del corpus sin la muestra de 600, la extra, los 108
    sensibles ni los lotes nivelados), --oro (humanas de dev; cada una cuenta --peso-humano veces) y --claude (la extra y
    el lote de `entrenamiento`). Nunca dev_llm ni test; el código lo comprueba.
  - Con --folds K (necesita --oro): K folds estratificados sobre las etiquetas humanas de dev, los mismos de SetFit; cada
    documento se predice con un modelo que no lo vio. La salida solo tiene esos documentos.
  - Con --dev-llm también se predicen los 155 del dev auxiliar, promediando los modelos de los folds.
  - Sin --folds: se entrena con todo y se predice dev (optimista si se usaron sus etiquetas). Test (420 + los 108
    sensibles) solo con --confirmo-test.

Modelo: solo se lee del caché local (sin red). Si no está, se detiene sin descargar nada y dice cómo traerlo; el mensaje
tiene el comando (~1,1 GB). Sin descargar, otro modelo de la misma arquitectura: --modelo intfloat/multilingual-e5-base.

4 GB de VRAM (GPU libre: apague antes el LLM): como en SetFit, se congela la matriz de embeddings de palabras (~70 % de
los parámetros), con gradient checkpointing, media precisión y lotes de 8 textos de 256 tokens. Estimado: ~2,5 GB, lo
medido en SetFit con la misma arquitectura y el doble de textos por paso. Sin medir aquí: la GPU la usa la cola.

Uso (la misma configuración de predicciones/setfit_humano_claude_lotes.jsonl):
  python -m vigilancia.xlmr --oro predicciones/oro_dev_santiago.csv --folds 5 --n-debiles 0 --peso-humano 1 --claude \
      --dev-llm --max-tokens 256 --lote 8 --checkpointing --out predicciones/xlmr.jsonl
Salida: un JSONL en el formato común (score = p_relevante = probabilidad del modelo).
Parada y reanudación: <out>.parcial.jsonl guarda cada (perfil, fold) terminado, con las opciones de la corrida. Si existe
predicciones/.parar, termina limpio al acabar la época en curso (código de salida 3), y al volver a correr sigue donde
iba; lo del fold a medias se repite. Con --pendientes solo cuenta los folds que faltan (scripts/corrida).
"""
import argparse
import time

import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import StratifiedKFold
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from vigilancia import muestra_relevantes
from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia.e2_tfidf import etiquetas
from vigilancia.setfit_base import SEMILLA, con_etiqueta, etiquetas_claude, humanas

MODELO = "FacebookAI/xlm-roberta-base"
DESCARGA = ("hf download FacebookAI/xlm-roberta-base config.json model.safetensors tokenizer.json "
            "tokenizer_config.json sentencepiece.bpe.model special_tokens_map.json   (~1,1 GB)")


def texto(d):
    """El mismo texto que SetFit (título y hasta 300 palabras del resumen o del texto), sin el prefijo de e5.

    Args:
        d: documentos del corpus.

    Returns:
        list[str]: un texto por documento, en el mismo orden.
    """
    return (d["titulo"].fillna("") + ". " + d["resumen"].fillna(d["texto"].fillna(""))
            .map(lambda t: " ".join(t.split()[:300]))).tolist()


def cargar_modelo(nombre, tokenizador, dispositivo, checkpointing):
    """Modelo con una cabeza nueva de dos clases y sus embeddings de palabras congelados. Solo del caché local.

    Args:
        nombre: repositorio del caché local o carpeta con el modelo (--modelo).
        tokenizador: otro repositorio para el tokenizador (--tokenizador); con None, el del modelo.
        dispositivo: "cuda" o "cpu".
        checkpointing: si se activa gradient checkpointing.

    Returns:
        tuple: (tokenizador, modelo), con el modelo en float32 y ya en el dispositivo.

    Raises:
        SystemExit: si el modelo o el tokenizador no están en el caché local; el mensaje dice cómo traerlos.
    """
    try:
        tok = AutoTokenizer.from_pretrained(tokenizador or nombre, local_files_only=True)
        modelo = AutoModelForSequenceClassification.from_pretrained(nombre, num_labels=2, local_files_only=True,
                                                                    ignore_mismatched_sizes=True)
    except OSError as e:
        raise SystemExit(f"{nombre} no está en el caché local y este comando no descarga nada ({str(e)[:120]}). Para "
                         f"traerlo:\n  {DESCARGA}\nSin descargar, otro de la misma arquitectura: "
                         f"--modelo intfloat/multilingual-e5-base")
    modelo = modelo.float().to(dispositivo)
    for prm in modelo.base_model.embeddings.word_embeddings.parameters():
        prm.requires_grad = False
    if checkpointing:   # recalcula activaciones en vez de guardarlas; sin reentrada, porque los embeddings están congelados
        modelo.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    return tok, modelo


def entrenar(textos, y, args, rng, semilla, dispositivo, aviso_parada=""):
    """Ajuste de punta a punta (salvo los embeddings de palabras), con la pérdida balanceada por clase.

    Usa AdamW con la tasa de aprendizaje bajando en línea recta hasta 0 y, en la GPU, precisión mixta. Antes de cada
    época mira si se pidió parar.

    Args:
        textos: textos de entrenamiento (de `texto`).
        y: rótulos binarios (0 o 1) de esos textos.
        args: las opciones de la línea de comandos (modelo, tokenizador, epocas, lote, lr, max_tokens, checkpointing).
        rng: generador de números al azar para el orden de cada época.
        semilla: semilla de torch (la cabeza nueva se inicia con ella).
        dispositivo: "cuda" o "cpu".
        aviso_parada: texto del aviso si se pide parar.

    Returns:
        tuple: (tokenizador, modelo ajustado en modo de evaluación).

    Raises:
        SystemExit: con el código 3, si existe el archivo de parada; o si el modelo no está en el caché local.
    """
    torch.manual_seed(semilla)
    tok, modelo = cargar_modelo(args.modelo, args.tokenizador, dispositivo, args.checkpointing)
    conteo = np.bincount(y, minlength=2)
    pesos = torch.tensor(len(y) / (2 * np.maximum(conteo, 1)), dtype=torch.float32, device=dispositivo)
    opt = torch.optim.AdamW([p for p in modelo.parameters() if p.requires_grad], lr=args.lr)
    total = args.epocas * int(np.ceil(len(y) / args.lote))
    ritmo = torch.optim.lr_scheduler.LambdaLR(opt, lambda paso: max(0.0, 1 - paso / total))   # baja lineal hasta 0
    en_gpu = dispositivo == "cuda"
    escala = torch.amp.GradScaler(enabled=en_gpu)
    modelo.train()
    t0, paso = time.time(), 0
    for e in range(args.epocas):
        prediccion.parar_si_pedido(aviso_parada)
        orden = rng.permutation(len(y))
        for b in range(0, len(y), args.lote):
            idx = orden[b: b + args.lote]
            x = tok([textos[i] for i in idx], padding=True, truncation=True, max_length=args.max_tokens,
                    return_tensors="pt").to(dispositivo)
            obj = torch.tensor(y[idx], dtype=torch.long, device=dispositivo)
            with torch.autocast(dispositivo, enabled=en_gpu):
                perdida = torch.nn.functional.cross_entropy(modelo(**x).logits, obj, weight=pesos)
            opt.zero_grad()
            escala.scale(perdida).backward()
            escala.step(opt)
            escala.update()
            ritmo.step()
            if paso % 20 == 0:   # con el tiempo y la memoria: así se ve enseguida si la GPU está paginando
                mem = f", {torch.cuda.max_memory_allocated() / 2**30:.1f} GB" if en_gpu else ""
                print(f"  época {e + 1}, paso {paso}/{total}: pérdida {perdida.item():.3f} ({time.time() - t0:.0f} s{mem})", flush=True)
            paso += 1
    modelo.eval()
    return tok, modelo


def predecir(tok, modelo, textos, args, dispositivo):
    """Probabilidad de la clase relevante para cada texto, en lotes del doble de --lote y sin gradientes.

    Args:
        tok: el tokenizador.
        modelo: el modelo ajustado.
        textos: textos a predecir (de `texto`).
        args: las opciones de la línea de comandos (lote y max_tokens).
        dispositivo: "cuda" o "cpu".

    Returns:
        np.ndarray: una probabilidad por texto (vacío si no hay textos).
    """
    salida = []
    with torch.no_grad():
        for b in range(0, len(textos), args.lote * 2):
            x = tok(textos[b: b + args.lote * 2], padding=True, truncation=True, max_length=args.max_tokens,
                    return_tensors="pt").to(dispositivo)
            with torch.autocast(dispositivo, enabled=dispositivo == "cuda"):
                salida.append(torch.softmax(modelo(**x).logits.float(), dim=-1)[:, 1].cpu().numpy())
    return np.concatenate(salida) if salida else np.array([])


def main():
    """Entrena y predice por perfil (y por fold, con --folds), con parada y reanudación, y escribe el JSONL.

    Raises:
        SystemExit: si se usa --folds sin --oro, si hay etiquetas de Claude o documentos de evaluación donde no
            deben estar (no debería pasar) o, con el código 3, si se pidió parar.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=MODELO, help="repositorio del caché local o carpeta con el modelo")
    ap.add_argument("--tokenizador", help="otro repositorio para el tokenizador, si el del modelo no se puede cargar")
    ap.add_argument("--n-debiles", type=int, default=2000, help="etiquetas débiles balanceadas (0 = ninguna)")
    ap.add_argument("--oro", help="CSV de etiquetas humanas (doc_id, rel_A, rel_B); se usan las de dev")
    ap.add_argument("--peso-humano", type=int, default=3, help="veces que cuenta cada etiqueta humana")
    ap.add_argument("--claude", action="store_true", help="suma las etiquetas de Claude: la extra y el lote de entrenamiento")
    ap.add_argument("--dev-llm", action="store_true", help="predice también los 155 del dev auxiliar, en el mismo JSONL")
    ap.add_argument("--folds", type=int, default=0, help="validación cruzada con K folds sobre dev (necesita --oro)")
    ap.add_argument("--epocas", type=int, default=4)
    ap.add_argument("--lote", type=int, default=8)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--checkpointing", action="store_true", help="gradient checkpointing (para textos de 256 tokens)")
    ap.add_argument("--dispositivo", default="auto", help="auto (la GPU si hay), cuda o cpu")
    ap.add_argument("--confirmo-test", action="store_true", help="sin --folds, predice también test y los 108 sensibles")
    ap.add_argument("--pendientes", action="store_true", help="solo cuenta los folds que faltan (lo usa scripts/corrida)")
    ap.add_argument("--out", default="predicciones/xlmr.jsonl")
    args = ap.parse_args()
    if args.folds and not args.oro:
        raise SystemExit("--folds necesita --oro (la validación cruzada es sobre las etiquetas humanas de dev)")

    out = pf.RAIZ / args.out
    punto = out.with_suffix(".parcial.jsonl")
    firma = {k: v for k, v in vars(args).items() if k not in ("out", "checkpointing", "pendientes", "dispositivo")}
    n_part = args.folds or 1
    prediccion.reparar(punto)
    lineas = prediccion.leer(punto) if punto.exists() else []
    hechos = {(r["perfil"], r["fold"]): r for r in lineas if r.get("firma") == firma}
    if args.pendientes or out.exists():
        total = len(pf.PERFILES) * n_part
        hechas = total if out.exists() and not punto.exists() else len(hechos)
        print(f"PENDIENTES {total - hechas} HECHAS {hechas} DUPLICADAS {len(lineas) - len(hechos) if not out.exists() else 0}", flush=True)
        if args.pendientes or hechas == total:
            return
    if len(hechos) < len(lineas):
        print(f"{len(lineas) - len(hechos)} folds de {punto.name} se hicieron con otras opciones: se rehacen", flush=True)
    prediccion.parar_si_pedido()

    dispositivo = args.dispositivo if args.dispositivo != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet")
    muestra = pd.read_csv(pf.RAIZ / "data" / "muestra.csv")
    dev_ids = set(muestra.loc[muestra["particion"] == "dev", "doc_id"])
    test_ids = set(muestra.loc[muestra["particion"] == "test", "doc_id"])
    extra = set(pd.read_csv(pf.RAIZ / "data" / "muestra_extra.csv")["doc_id"])
    sensibles = set(pd.read_csv(pf.RAIZ / "data" / "muestra_sensibles.csv")["doc_id"])   # lote dirigido de test
    lotes = set(pd.read_csv(muestra_relevantes.PARTICION)["doc_id"])                     # entrenamiento y dev_llm
    dev_llm_ids = muestra_relevantes.ids_dev_llm()
    pool = corpus[~corpus["doc_id"].isin(dev_ids | test_ids | extra | sensibles | lotes)].reset_index(drop=True)
    a_predecir = dev_ids | (test_ids | sensibles if args.confirmo_test else set())
    prueba = corpus[corpus["doc_id"].isin(a_predecir)].reset_index(drop=True)
    oro = humanas(args.oro, muestra) if args.oro else None
    claude = etiquetas_claude() if args.claude else None
    if claude is not None and claude["doc_id"].isin(dev_ids | test_ids | sensibles | dev_llm_ids).any():
        raise SystemExit("Hay etiquetas de Claude de documentos de dev, test o dev_llm: no se entrena con ellas")
    dev_llm = (corpus[corpus["doc_id"].isin(dev_llm_ids)].sort_values("doc_id").reset_index(drop=True)
               if args.dev_llm else None)

    print(f"Modelo {args.modelo} en {dispositivo}", flush=True)
    prediccion.reparar(punto)
    for ip, k in enumerate(pf.PERFILES):
        if all((k, i) in hechos for i in range(n_part)):
            print(f"Perfil {k}: ya estaba hecho", flush=True)
            continue
        # Datos fijos, iguales en todos los folds; con la semilla por perfil de SetFit salen las mismas débiles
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
        if args.folds:   # los mismos folds de SetFit: mismos documentos, mismo orden, misma semilla
            h, y_h = con_etiqueta(corpus, oro, k)
            skf = StratifiedKFold(args.folds, shuffle=True, random_state=SEMILLA)
            particiones = [(h.iloc[a], y_h[a], h.iloc[b]) for a, b in skf.split(h, y_h)]
        elif oro is not None:
            h, y_h = con_etiqueta(corpus, oro, k)
            particiones = [(h, y_h, prueba)]
        else:
            particiones = [(None, None, prueba)]

        for i, (h_tren, y_htren, predecir_) in enumerate(particiones):
            if (k, i) in hechos:
                continue
            partes = fijos + ([(h_tren, y_htren)] * args.peso_humano if h_tren is not None else [])
            tren = pd.concat([d for d, _ in partes])
            y_tren = np.concatenate([yy for _, yy in partes]).astype(int)
            # Nunca test ni dev_llm; con --folds, tampoco lo que este fold predice (sin --folds, dev sí se usa: es optimista)
            prohibidos = test_ids | sensibles | dev_llm_ids | (set(predecir_["doc_id"]) if args.folds else set())
            if tren["doc_id"].isin(prohibidos).any():
                raise SystemExit("Hay documentos de evaluación en el entrenamiento")   # no debería pasar
            print(f"Perfil {k}, fold {i + 1}/{n_part}: {len(tren)} ejemplos ({int(y_tren.sum())} positivos), "
                  f"{len(predecir_)} a predecir" + (f" + {len(dev_llm)} de dev_llm" if dev_llm is not None else ""), flush=True)
            rng_f = np.random.default_rng([SEMILLA, ip, i])
            tok, modelo = entrenar(texto(tren), y_tren, args, rng_f, SEMILLA + 100 * ip + i, dispositivo,
                                   f"Iba en el perfil {k}, fold {i + 1}.")
            p = predecir(tok, modelo, texto(predecir_), args, dispositivo)
            hechos[(k, i)] = {"perfil": k, "fold": i, "firma": firma,
                              "registros": [prediccion.registro(d, k, score=float(s), p_relevante=float(s))
                                            for d, s in zip(predecir_["doc_id"], p)]}
            if dev_llm is not None:   # probabilidad de este modelo; al final se promedia entre folds
                p_llm = predecir(tok, modelo, texto(dev_llm), args, dispositivo)
                hechos[(k, i)]["dev_llm"] = {d: float(s) for d, s in zip(dev_llm["doc_id"], p_llm)}
            with open(punto, "a", encoding="utf-8") as f:
                prediccion.agregar(f, hechos[(k, i)])
            print(f"Perfil {k}, fold {i + 1}/{n_part} guardado", flush=True)
            del modelo
            if dispositivo == "cuda":
                torch.cuda.empty_cache()
    regs = [r for k in pf.PERFILES for i in range(n_part) for r in hechos[(k, i)]["registros"]]
    if dev_llm is not None:   # dev_llm: promedio de los modelos de los folds (sin --folds, el único modelo)
        for k in pf.PERFILES:
            p = np.mean([[hechos[(k, i)]["dev_llm"][d] for d in dev_llm["doc_id"]] for i in range(n_part)], axis=0)
            regs += [prediccion.registro(d, k, score=float(s), p_relevante=float(s)) for d, s in zip(dev_llm["doc_id"], p)]
    prediccion.escribir(regs, out)
    punto.unlink()
    print(f"{len(regs)} predicciones -> {args.out}")


if __name__ == "__main__":
    main()
