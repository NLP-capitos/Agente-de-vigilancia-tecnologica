"""Muestra extra de 200 documentos (para llegar a 800), anotada por un LLM con la guía v2.

Mismo diseño que vigilancia.sampling, con otra semilla y sin repetir ninguno de los 600:
estratos por fuente con 1/3 de las cuotas; dentro de cada estrato, subestratos sensible / alto / bajo,
con más peso a sensibles y altos para aumentar la cantidad de relevantes. Cada documento guarda su peso
(tamaño del subestrato / documentos muestreados en él) dentro de esta muestra.

De los 200, `validacion` documentos (estratificados) los anota también una persona sin ver las etiquetas
del LLM: así se mide cuánto coincide el LLM con un humano antes de usar sus etiquetas.

Uso:    python -m vigilancia.muestra_extra
Salidas: data/muestra_extra.csv, data/muestra_extra.parquet y anotaciones/asignacion_extra.csv
         (bloque "extra" para el LLM y "validacion" para la persona).
Anotar la validación:
        streamlit run anotacion/app.py -- --anotador santiago --muestra data/muestra_extra.parquet
                                          --asignacion anotaciones/asignacion_extra.csv
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from vigilancia.sampling import CONFIG, elegibles, muestrear_estrato, puntajes, reparto


def main():
    """Muestrea los 200 sin repetir los 600, marca los de validación y guarda la muestra y su asignación."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.parquet")
    ap.add_argument("--e1", default="predicciones/e1.jsonl.areas.parquet")
    ap.add_argument("--e3", default="predicciones/e3.jsonl.areas.parquet")
    ap.add_argument("--muestra", default="data/muestra.csv", help="los 600, que se excluyen")
    ap.add_argument("--salida", default="data")
    ap.add_argument("--asignacion", default="anotaciones/asignacion_extra.csv")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(CONFIG, encoding="utf-8"))
    ex = cfg["extra"]
    rng = np.random.default_rng(ex["semilla"])
    corpus = pd.read_parquet(args.corpus)
    ya = set(pd.read_csv(args.muestra)["doc_id"])
    e1, e3 = pd.read_parquet(args.e1), pd.read_parquet(args.e3)
    # Los puntajes (percentiles por estrato) se calculan sobre todos los elegibles, igual que en los 600;
    # después se quitan los ya muestreados.
    d = puntajes(elegibles(corpus, cfg), e1, e3)
    d = d[~d["doc_id"].isin(ya)]

    sub_cfg = {**cfg, "fraccion_alto": ex["fraccion_alto"]}
    m = pd.concat([muestrear_estrato(d[d["fuente"] == f], c, round(c * ex["fraccion_sensibles"]), sub_cfg, rng)
                   for f, c in ex["cuotas"].items()])
    m["particion"] = "extra"

    # Validación: estratificada por (fuente, subestrato)
    grupos = {k: g.index for k, g in m.groupby(["fuente", "subestrato"], observed=True)}
    n_val = reparto(ex["validacion"], {k: len(v) for k, v in grupos.items()})
    m["validacion"] = False
    for k, idx in grupos.items():
        m.loc[rng.permutation(idx)[: n_val[k]], "validacion"] = True

    filas = [(doc, ex["anotador_llm"], "extra") for doc in m["doc_id"]]
    filas += [(doc, ex["anotador_validacion"], "validacion") for doc in m.loc[m["validacion"], "doc_id"]]
    asig = pd.DataFrame(filas, columns=["doc_id", "anotador", "bloque"])
    asig["_r"] = rng.random(len(asig))
    asig = asig.sort_values(["anotador", "_r"])
    asig["orden"] = asig.groupby("anotador").cumcount() + 1
    asig = asig.drop(columns="_r").reset_index(drop=True)

    salida = Path(args.salida)
    cols = ["doc_id", "fuente", "estrato", "idioma", "anio", "subestrato", "n_subestrato", "peso", "particion",
            "validacion", "e1_A", "e1_B", "e3_A", "e3_B", "sensibilidad", "relevancia"]
    m[cols].to_csv(salida / "muestra_extra.csv", index=False)
    m[cols + ["fecha", "titulo", "resumen", "texto", "url"]].to_parquet(salida / "muestra_extra.parquet")
    asig.to_csv(args.asignacion, index=False)

    print(pd.crosstab(m["fuente"], m["subestrato"], margins=True).to_string())
    print("Validación:", int(m["validacion"].sum()), "| en español:", int((m["idioma"] == "es").sum()))
    print(f"{len(m)} documentos -> {salida / 'muestra_extra.csv'}; asignación -> {args.asignacion}")


if __name__ == "__main__":
    main()
