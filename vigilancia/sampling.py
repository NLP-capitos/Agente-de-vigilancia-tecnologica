"""Muestreo estratificado de los 600 documentos a anotar, partición dev/test, piloto y asignación de anotadores.

Configuración: config/muestreo.yaml. Requiere haber corrido E1 y E3 sobre el corpus.

1. Elegibilidad por estrato (fuente): mínimo de palabras; revistas desde 2019 y en español.
2. Puntaje combinado por perfil, dentro de cada estrato:  c_k = media(percentil E1_k, percentil E3_k).
   Sensibilidad al perfil: s = |c_A − c_B|.  Relevancia: r = max(c_A, c_B).
3. Tres subestratos por estrato, cada uno muestreado al azar con la semilla fija:
     sensible  los factor_pool × n documentos con mayor s (de ahí salen ~250 candidatos en total)
     alto      el resto con r en el percentil 70 o más del estrato
     bajo      todo lo demás
   Cada documento guarda su peso = tamaño del subestrato / documentos muestreados en él, para
   ponderar las métricas que dependen de la prevalencia (propuesta, sección 2.8).
4. Partición dev/test estratificada por (fuente, subestrato); el piloto sale de dev con la misma estratificación.
5. Asignación: el piloto lo anotan los tres; el resto, pares rotativos balanceados por estrato.

Uso:  python -m vigilancia.sampling [--corpus data/corpus.parquet]
      [--e1 predicciones/e1.jsonl.areas.parquet] [--e3 predicciones/e3.jsonl.areas.parquet]
Salidas: data/muestra.csv (ids, estrato, pesos, partición; se versiona), data/muestra.parquet (con textos,
lo usa la app de anotación) y anotaciones/asignacion.csv.
"""
import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from vigilancia import perfiles as pf
from vigilancia.e1_lexico import UMBRAL_AREA
from vigilancia.e3_semantico import PERCENTIL_AREA

CONFIG = pf.RAIZ / "config" / "muestreo.yaml"


def reparto(total, tamanos):
    """Reparte `total` en proporción a `tamanos` (dict) por el método del mayor resto.

    Args:
        total: cantidad entera que se reparte.
        tamanos: dict clave -> tamaño de cada grupo.

    Returns:
        dict: clave -> parte entera; las partes suman `total` (todas son 0 si los tamaños suman 0).
    """
    suma = sum(tamanos.values())
    if suma == 0:
        return {k: 0 for k in tamanos}
    exacto = {k: total * v / suma for k, v in tamanos.items()}
    base = {k: int(v) for k, v in exacto.items()}
    for k in sorted(exacto, key=lambda k: exacto[k] - base[k], reverse=True)[: total - sum(base.values())]:
        base[k] += 1
    return base


def elegibles(corpus, cfg):
    """Documentos que pueden entrar a la muestra (paso 1).

    Quedan los de las fuentes con cuota que tienen al menos `min_palabras` palabras; de revistas, solo los del año
    mínimo en adelante y en el idioma pedido (2019 y español).

    Args:
        corpus: el corpus (data/corpus.parquet).
        cfg: config/muestreo.yaml ya leído.

    Returns:
        pd.DataFrame: las filas elegibles del corpus.
    """
    f = cfg["filtros"]
    ok = corpus["fuente"].isin(cfg["cuotas"]) & (corpus["n_palabras"] >= f["min_palabras"])
    rev = corpus["fuente"] == "revistas"
    ok &= ~rev | ((corpus["anio"] >= f["revistas"]["anio_min"]) & (corpus["idioma"] == f["revistas"]["idioma"]))
    return corpus[ok]


def puntajes(corpus, e1, e3):
    """Agrega el puntaje combinado por perfil, la sensibilidad y la relevancia (paso 2).

    c_A y c_B son la media de los percentiles de E1 y E3 dentro de cada fuente; sensibilidad = |c_A − c_B| y
    relevancia = max(c_A, c_B).

    Args:
        corpus: los documentos elegibles.
        e1: puntajes de E1 (predicciones/e1.jsonl.areas.parquet).
        e3: puntajes de E3 (predicciones/e3.jsonl.areas.parquet).

    Returns:
        pd.DataFrame: el corpus unido con E1 y E3, con las columnas c_A, c_B, sensibilidad y relevancia.

    Raises:
        ValueError: si algún documento no tiene puntaje de E1 o de E3.
    """
    d = corpus.merge(e1, on="doc_id", how="left").merge(e3, on="doc_id", how="left")
    faltan = d[["e1_A", "e1_B", "e3_A", "e3_B"]].isna().any(axis=1).sum()
    if faltan:
        raise ValueError(f"{faltan} documentos sin puntaje de E1 o E3: vuelva a correrlos sobre el corpus actual")
    g = d.groupby("fuente", observed=True)
    for k in pf.PERFILES:
        d[f"c_{k}"] = (g[f"e1_{k}"].rank(pct=True) + g[f"e3_{k}"].rank(pct=True)) / 2
    d["sensibilidad"] = (d["c_A"] - d["c_B"]).abs()
    d["relevancia"] = d[["c_A", "c_B"]].max(axis=1)
    return d


def muestrear_estrato(d, cuota, n_sens, cfg, rng):
    """Devuelve la muestra del estrato con columnas subestrato, n_subestrato y peso.

    Args:
        d: documentos elegibles del estrato, con sensibilidad y relevancia.
        cuota: cuántos documentos se toman del estrato.
        n_sens: cuántos de ellos salen del subestrato sensible.
        cfg: config/muestreo.yaml ya leído.
        rng: generador de números al azar con la semilla fija.

    Returns:
        pd.DataFrame: los documentos tomados; peso = tamaño del subestrato / documentos tomados de él.
    """
    partes = []

    def tomar(pool, n, nombre):
        """Toma al azar `n` documentos de `pool` (o todos, si hay menos) y los agrega a `partes`.

        Args:
            pool: documentos del subestrato.
            n: cuántos se quieren.
            nombre: nombre del subestrato ("sensible", "alto" o "bajo").
        """
        n = min(n, len(pool))
        if n == 0:
            return
        idx = rng.choice(len(pool), size=n, replace=False)
        partes.append(pool.iloc[np.sort(idx)].assign(subestrato=nombre, n_subestrato=len(pool), peso=len(pool) / n))

    d = d.sort_values(["sensibilidad", "doc_id"], ascending=[False, True])
    pool_s = d.head(min(len(d), cfg["factor_pool_sensibles"] * n_sens))
    resto = d.drop(pool_s.index)
    corte = d["relevancia"].quantile(cfg["percentil_alto"])
    alto, bajo = resto[resto["relevancia"] >= corte], resto[resto["relevancia"] < corte]
    tomar(pool_s, n_sens, "sensible")
    n_resto = cuota - min(n_sens, len(pool_s))
    n_alto = min(round(n_resto * cfg["fraccion_alto"]), len(alto))
    tomar(alto, n_alto, "alto")
    tomar(bajo, n_resto - n_alto, "bajo")
    m = pd.concat(partes)
    if len(m) < cuota:
        print(f"  AVISO {d['fuente'].iloc[0]}: solo {len(m)} de {cuota} documentos elegibles")
    return m


def particionar(m, cfg, rng):
    """Marca dev/test y el piloto, estratificando por (fuente, subestrato).

    Args:
        m: la muestra de 600.
        cfg: config/muestreo.yaml ya leído (tamaños de dev y del piloto).
        rng: generador de números al azar con la semilla fija.

    Returns:
        pd.DataFrame: una copia de la muestra con las columnas `particion` ("dev" o "test") y `piloto` (bool).
    """
    m = m.copy()
    m["particion"], m["piloto"] = "test", False
    grupos = {k: g.index for k, g in m.groupby(["fuente", "subestrato"], observed=True)}
    n_dev = reparto(cfg["dev"], {k: len(v) for k, v in grupos.items()})
    dev = {k: rng.permutation(v)[: n_dev[k]] for k, v in grupos.items()}
    n_pil = reparto(cfg["piloto"], {k: len(v) for k, v in dev.items()})
    for k, idx in dev.items():
        m.loc[idx, "particion"] = "dev"
        m.loc[idx[: n_pil[k]], "piloto"] = True
    return m


def asignar(m, anotadores, rng):
    """Piloto: los tres. Resto: pares rotativos, recorridos por estrato para que cada par vea de todo.

    Args:
        m: la muestra con partición y piloto.
        anotadores: nombres de los anotadores.
        rng: generador de números al azar con la semilla fija.

    Returns:
        pd.DataFrame: una fila por (documento, anotador) con doc_id, anotador, bloque y orden; cada anotador trabaja
        piloto, dev y test, en ese orden y al azar dentro de cada bloque.
    """
    pares = list(itertools.combinations(anotadores, 2))
    filas = [(d, a, "piloto") for d in m.loc[m["piloto"], "doc_id"] for a in anotadores]
    for part in ("dev", "test"):
        sub = m[(m["particion"] == part) & ~m["piloto"]].assign(_r=lambda x: rng.random(len(x)))
        sub = sub.sort_values(["fuente", "subestrato", "_r"])
        filas += [(d, a, part) for i, d in enumerate(sub["doc_id"]) for a in pares[i % len(pares)]]
    asig = pd.DataFrame(filas, columns=["doc_id", "anotador", "bloque"])
    # Orden de trabajo de cada anotador: piloto, dev y test; al azar dentro de cada bloque
    asig["_r"] = rng.random(len(asig))
    asig["_b"] = asig["bloque"].map({"piloto": 0, "dev": 1, "test": 2})
    asig = asig.sort_values(["anotador", "_b", "_r"])
    asig["orden"] = asig.groupby("anotador").cumcount() + 1
    return asig.drop(columns=["_r", "_b"]).reset_index(drop=True)


def reporte(m, asig, e1, e3):
    """Imprime el resumen de la muestra: subestratos, partición, áreas candidatas y documentos por anotador.

    Avisa si un área tiene menos de 20 candidatos a positivo según E1 o E3.

    Args:
        m: la muestra con partición y piloto.
        asig: la asignación de anotadores.
        e1: puntajes por área de E1.
        e3: puntajes por área de E3.
    """
    print("\nMuestra por estrato y subestrato:")
    print(pd.crosstab(m["fuente"], m["subestrato"], margins=True).to_string())
    print("\nPartición:", m["particion"].value_counts().to_dict(), "| piloto:", int(m["piloto"].sum()),
          "| en español:", int((m["idioma"] == "es").sum()))
    a = m[["doc_id"]].merge(e1, on="doc_id").merge(e3, on="doc_id")
    cobertura = {}
    for t in pf.AREAS:
        pred = a[f"e1_{t}"] >= UMBRAL_AREA
        for k in pf.PERFILES:
            pred |= a[f"e3_pct_{k}_{t}"] >= PERCENTIL_AREA
        cobertura[t] = int(pred.sum())
    print("Documentos con cada área según E1 o E3 (candidatos a positivos):", cobertura)
    for t, n in cobertura.items():
        if n < 20:
            print(f"  AVISO: el área {t} tiene pocos candidatos ({n})")
    print("Documentos por anotador:", asig["anotador"].value_counts().to_dict())


def main():
    """Arma la muestra, la partición y la asignación; guarda data/muestra.csv, data/muestra.parquet y la asignación."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.parquet")
    ap.add_argument("--e1", default="predicciones/e1.jsonl.areas.parquet")
    ap.add_argument("--e3", default="predicciones/e3.jsonl.areas.parquet")
    ap.add_argument("--salida", default="data", help="carpeta para muestra.csv y muestra.parquet")
    ap.add_argument("--asignacion", default="anotaciones/asignacion.csv")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(CONFIG, encoding="utf-8"))
    rng = np.random.default_rng(cfg["semilla"])
    corpus = pd.read_parquet(args.corpus)
    e1, e3 = pd.read_parquet(args.e1), pd.read_parquet(args.e3)
    d = puntajes(elegibles(corpus, cfg), e1, e3)

    n_sens = reparto(cfg["total_sensibles"], cfg["cuotas"])
    m = pd.concat([muestrear_estrato(d[d["fuente"] == f], c, n_sens[f], cfg, rng)
                   for f, c in cfg["cuotas"].items()])
    m = particionar(m, cfg, rng)
    asig = asignar(m, cfg["anotadores"], rng)

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    cols = ["doc_id", "fuente", "estrato", "idioma", "anio", "subestrato", "n_subestrato", "peso", "particion",
            "piloto", "e1_A", "e1_B", "e3_A", "e3_B", "sensibilidad", "relevancia"]
    m[cols].to_csv(salida / "muestra.csv", index=False)
    m[cols + ["fecha", "titulo", "resumen", "texto", "url"]].to_parquet(salida / "muestra.parquet")
    Path(args.asignacion).parent.mkdir(parents=True, exist_ok=True)
    asig.to_csv(args.asignacion, index=False)
    reporte(m, asig, e1, e3)
    print(f"\n{len(m)} documentos -> {salida / 'muestra.csv'}; asignación -> {args.asignacion}")


if __name__ == "__main__":
    main()
