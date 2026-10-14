"""Formato común de predicción (docs/PLAN.md): un JSONL por enfoque, una línea por (documento, perfil).
Las líneas base dejan vacío lo que no producen."""
import json
from pathlib import Path

CAMPOS = ("doc_id", "perfil", "score", "p_relevante", "areas", "proyectos", "tipo", "decision",
          "fragmentos", "paginas_visitadas")
VACIO = {"score": None, "p_relevante": None, "areas": [], "proyectos": [], "tipo": None, "decision": None,
         "fragmentos": [], "paginas_visitadas": None}


def registro(doc_id, perfil, **campos):
    extra = set(campos) - set(CAMPOS)
    if extra:
        raise ValueError(f"campos fuera del formato común: {extra}")
    return {"doc_id": doc_id, "perfil": perfil, **VACIO, **campos}


def escribir(registros, ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]
