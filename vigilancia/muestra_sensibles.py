"""Lote dirigido de candidatos sensibles al perfil para completar test hasta ≥ 140 sensibles (decisión del 20 oct).

Los candidatos los eligió Claude (config/sensibles_dirigidos.yaml: lista de doc_id, en orden aleatorio). Una persona
los anota con la guía v2, sin ver qué perfil cree Claude que aplica (anotaciones/claude_sensibles.csv, que no se
versiona y no debe abrirse antes de terminar). Solo cuentan como sensibles los que la persona confirme.

Es una selección dirigida, sin probabilidad de inclusión conocida: los documentos van en el estrato
"sensible_dirigido" con peso vacío, y PI2 se reporta con y sin ellos.

Uso:    python -m vigilancia.muestra_sensibles
Salidas: data/muestra_sensibles.csv, data/muestra_sensibles.parquet, anotaciones/asignacion_sensibles.csv
Anotar: streamlit run anotacion/app.py -- --anotador santiago --muestra data/muestra_sensibles.parquet
                                          --asignacion anotaciones/asignacion_sensibles.csv
"""
import numpy as np
import pandas as pd
import yaml

from vigilancia.perfiles import RAIZ

CONFIG = RAIZ / "config" / "sensibles_dirigidos.yaml"


def main():
    """Guarda el lote dirigido como muestra de test (estrato "sensible_dirigido", sin peso) y su asignación.

    Raises:
        SystemExit: si la lista repite documentos, choca con la muestra de 600 o la extra, o trae documentos que no
            están en el corpus.
    """
    cfg = yaml.safe_load(open(CONFIG, encoding="utf-8"))
    ids = cfg["documentos"]
    corpus = pd.read_parquet(RAIZ / "data" / "corpus.parquet")
    ya = set(pd.read_csv(RAIZ / "data" / "muestra.csv")["doc_id"]) | set(pd.read_csv(RAIZ / "data" / "muestra_extra.csv")["doc_id"])
    choque = set(ids) & ya
    falta = set(ids) - set(corpus["doc_id"])
    if choque or falta or len(set(ids)) != len(ids):
        raise SystemExit(f"Lista inválida: repetidos con otras muestras {choque}, fuera del corpus {falta}")
    m = corpus.set_index("doc_id").loc[ids].reset_index()
    m["subestrato"], m["peso"], m["particion"] = "sensible_dirigido", np.nan, "test"
    cols = ["doc_id", "fuente", "estrato", "idioma", "anio", "subestrato", "peso", "particion"]
    m[cols].to_csv(RAIZ / "data" / "muestra_sensibles.csv", index=False)
    m[cols + ["fecha", "titulo", "resumen", "texto", "url"]].to_parquet(RAIZ / "data" / "muestra_sensibles.parquet")
    rng = np.random.default_rng(cfg["semilla"])
    asig = pd.DataFrame({"doc_id": rng.permutation(ids), "anotador": cfg["anotador"], "bloque": "test_sensibles"})
    asig["orden"] = range(1, len(asig) + 1)
    asig.to_csv(RAIZ / "anotaciones" / "asignacion_sensibles.csv", index=False)
    print(m["fuente"].value_counts().to_dict(), f"-> {len(m)} documentos para {cfg['anotador']}")


if __name__ == "__main__":
    main()
