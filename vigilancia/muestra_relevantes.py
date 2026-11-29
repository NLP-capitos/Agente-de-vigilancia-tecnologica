"""Candidatos a relevantes, nivelados por tema entre A y B, para que los etiquete Claude (solo entrenamiento).

Los 108 sensibles dirigidos salieron casi todos de CISA para A. Aquí se arma un lote parejo: 11 "cajones" de
tema (6 de A, 5 de B) definidos por palabras en título y resumen, con el mismo número de documentos por cajón y
rotando las fuentes dentro de cada uno. CISA queda limitado a un solo cajón.

Nunca toma documentos de la muestra de 600 (dev y test), de la muestra extra ni de los 108 sensibles, así que
no contamina la evaluación. Las etiquetas van a anotaciones/claude_relevantes.csv (bloque `relevantes`).

Uso: python -m vigilancia.muestra_relevantes [--por-cajon 14]
Salidas: data/muestra_relevantes.csv (doc_id, cajon) y data/muestra_relevantes.jsonl (texto recortado para
quien etiqueta).

Lote 2 (25 oct): python -m vigilancia.muestra_relevantes --lote 2 --por-cajon 28. Excluye el lote 1 y, dentro de
cada cajón, prioriza por el puntaje del perfil del cajón (promedio de rangos de E1 y E3) en vez de al azar, para
que salgan más relevantes. Salidas: data/muestra_relevantes2.csv y .jsonl.

Partición de los dos lotes (data/particion_relevantes.csv): `entrenamiento` (307, para SetFit --claude y los
ejemplos de v9_qwen3) y `dev_llm` (155, dev auxiliar para comparar el agente; nunca se entrena con él).
etiquetas() las lee para setfit_base y fewshot.
"""
import argparse
import json
import re
import unicodedata
import warnings

import numpy as np
import pandas as pd

from vigilancia import perfiles as pf

SEMILLA = 20261025
warnings.filterwarnings("ignore", "This pattern is interpreted")  # los grupos de las regex son solo para leerlas
LARGO_TEXTO = 1500  # caracteres que ve quien etiqueta

# cajón: (fuentes permitidas o None = todas, expresión regular sobre título + resumen sin tildes)
CAJONES = {
    "A_subestaciones": (None, r"iec 61850|subestacion|substation|protection relay|rele de proteccion|telecontrol"),
    "A_ami_perdidas": (None, r"\bami\b|medicion (inteligente|avanzada)|smart meter|perdidas no tecnicas"
                             r"|non.technical loss|electricity theft|hurto de energia"),
    "A_redes": (None, r"distribution (network|grid|system)|red(es)? de distribucion|feeder|alimentador"
                      r"|transmission line|linea(s)? de transmision|power quality|calidad de (la )?potencia"),
    "A_operacion": (None, r"fault (location|detection)|localizacion de fallas|predictive maintenance"
                          r"|mantenimiento predictivo|\bscada\b|outage|state estimation|digital twin"),
    "A_ciber": (["cisa", "arxiv"], r"\bics\b|scada|substation|smart grid|\bplc\b|\brtu\b|\bhmi\b"),
    "A_regulacion": (["creg", "cno"], r"distribucion|transmision|comercializa|perdidas|calidad del servicio"
                                      r"|\bstr\b|\bsdl\b|\bstn\b"),
    "B_solar": (None, r"photovoltaic|fotovoltaic|solar (plant|farm|park|power)|parque solar|planta solar"),
    "B_eolico": (None, r"wind (farm|turbine|power|energy)|eolic|aerogenerador"),
    "B_baterias": (None, r"battery|baterias?|energy storage|almacenamiento de energia|\bbess\b"),
    "B_regulacion": (["creg", "cno"], r"generacion|cargo por confiabilidad|despacho|subasta|fncer|autogenera"
                                      r"|plantas? (menores|solares|eolicas)"),
    "B_operacion": (None, r"(solar|wind|pv).{0,40}forecast|pronostico.{0,40}(solar|eolic)|inverter|inversor"
                          r"|curtailment|recorte de generacion"),
}


def sin_tildes(s):
    """Pasa a minúsculas y quita las tildes, para buscar los patrones de los cajones.

    Args:
        s: texto (None cuenta como vacío).

    Returns:
        str: el texto normalizado.
    """
    s = unicodedata.normalize("NFKD", str(s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


PARTICION = pf.RAIZ / "data" / "particion_relevantes.csv"
ETIQUETAS = [pf.RAIZ / "anotaciones" / "claude_relevantes.csv", pf.RAIZ / "anotaciones" / "claude_relevantes2.csv"]


def etiquetas(particion=None):
    """Etiquetas de Claude de los dos lotes con su partición: `entrenamiento` o `dev_llm`.

    Lee los bloques `relevantes` y `relevantes2` y deja la última versión guardada de cada documento.

    Args:
        particion: "entrenamiento" o "dev_llm" para quedarse solo con esa; con None (por defecto), las dos.

    Returns:
        pd.DataFrame: columnas doc_id, rel_A, rel_B, areas, tipo… de la etiqueta y lote, cajon, particion.

    Raises:
        SystemExit: si algún documento de los lotes no tiene partición en data/particion_relevantes.csv.
    """
    et = pd.concat([pd.read_csv(r) for r in ETIQUETAS], ignore_index=True)
    et = et[et["anotador"] == "claude"].sort_values("guardado_utc", kind="stable").drop_duplicates("doc_id", keep="last")
    d = et.merge(pd.read_csv(PARTICION), on="doc_id", how="left")
    if d["particion"].isna().any():
        raise SystemExit(f"{d['particion'].isna().sum()} documentos de los lotes no tienen partición en {PARTICION.name}")
    return d if particion is None else d[d["particion"] == particion].reset_index(drop=True)


def ids_dev_llm():
    """doc_id del dev auxiliar (dev_llm): no se usan para entrenar ni como ejemplos.

    Returns:
        set[str]: los 155 doc_id con partición `dev_llm` en data/particion_relevantes.csv.
    """
    p = pd.read_csv(PARTICION)
    return set(p.loc[p["particion"] == "dev_llm", "doc_id"])


def main():
    """Arma un lote de candidatos por cajón y escribe el CSV (doc_id, cajon) y el JSONL para quien etiqueta."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--por-cajon", type=int, default=14)
    ap.add_argument("--lote", type=int, default=1, help="1 = al azar; 2 = excluye el lote 1 y prioriza por E1+E3")
    args = ap.parse_args()
    sufijo = "" if args.lote == 1 else str(args.lote)

    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet")
    excluir = set()
    for f in ["muestra.csv", "muestra_extra.csv", "muestra_sensibles.csv"]:
        excluir |= set(pd.read_csv(pf.RAIZ / "data" / f)["doc_id"])
    if args.lote > 1:
        for i in range(1, args.lote):
            excluir |= set(pd.read_csv(pf.RAIZ / "data" / f"muestra_relevantes{'' if i == 1 else i}.csv")["doc_id"])
    pool = corpus[~corpus["doc_id"].isin(excluir)].copy()
    pool["_t"] = (pool["titulo"].fillna("") + " " + pool["resumen"].fillna("")).map(sin_tildes)
    if args.lote > 1:
        # Puntaje por perfil: promedio de los rangos (percentiles) de E1 y E3 en todo el corpus
        e1 = pd.read_parquet(pf.RAIZ / "predicciones" / "e1.jsonl.areas.parquet")[["doc_id", "e1_A", "e1_B"]]
        e3 = pd.read_json(pf.RAIZ / "predicciones" / "e3.jsonl", lines=True).pivot(
            index="doc_id", columns="perfil", values="score").add_prefix("e3_").reset_index()
        pool = pool.merge(e1, on="doc_id", how="left").merge(e3, on="doc_id", how="left")
        for k in pf.PERFILES:
            pool[f"_p{k}"] = (pool[f"e1_{k}"].rank(pct=True) + pool[f"e3_{k}"].rank(pct=True)).fillna(0)

    rng = np.random.default_rng(SEMILLA)
    elegidos, usados = [], set()
    for cajon, (fuentes, patron) in CAJONES.items():
        c = pool[pool["_t"].str.contains(patron, regex=True) & ~pool["doc_id"].isin(usados)]
        if fuentes:
            c = c[c["fuente"].isin(fuentes)]
        # Rotar fuentes: ordenar cada fuente (al azar en el lote 1, por puntaje del perfil en los siguientes) y
        # tomar una de cada una por turno; pop() saca del final, así que el mejor va al final
        if args.lote == 1:
            grupos = [g.sample(frac=1, random_state=int(rng.integers(1e9)))["doc_id"].tolist()
                      for _, g in c.groupby("fuente", observed=True)]
        else:
            col = f"_p{cajon[0]}"
            grupos = [g.sort_values([col, "doc_id"])["doc_id"].tolist() for _, g in c.groupby("fuente", observed=True)]
        tomados = []
        while len(tomados) < args.por_cajon and any(grupos):
            for g in grupos:
                if g and len(tomados) < args.por_cajon:
                    tomados.append(g.pop())
        usados |= set(tomados)
        elegidos += [(d, cajon) for d in tomados]
        print(f"{cajon}: {len(tomados)} de {len(c)} candidatos")

    sel = pd.DataFrame(elegidos, columns=["doc_id", "cajon"])
    sel.to_csv(pf.RAIZ / "data" / f"muestra_relevantes{sufijo}.csv", index=False)
    # Para quien etiqueta: orden barajado y sin el cajón, para no sugerir el perfil
    textos = corpus.set_index("doc_id").loc[sel["doc_id"]]
    with open(pf.RAIZ / "data" / f"muestra_relevantes{sufijo}.jsonl", "w", encoding="utf-8") as fh:
        for d in rng.permutation(sel["doc_id"].to_numpy()):
            r = textos.loc[d]
            cuerpo = str(r["resumen"] or "") or str(r["texto"] or "")
            fh.write(json.dumps({"doc_id": d, "fuente": r["fuente"], "fecha": str(r["fecha"]),
                                 "titulo": r["titulo"], "texto": cuerpo[:LARGO_TEXTO]}, ensure_ascii=False) + "\n")
    print(f"Total: {len(sel)} -> data/muestra_relevantes{sufijo}.csv y .jsonl")
    print(sel.merge(corpus[["doc_id", "fuente"]], on="doc_id")["fuente"].value_counts().to_string())


if __name__ == "__main__":
    main()
