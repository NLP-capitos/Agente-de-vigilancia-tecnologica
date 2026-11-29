"""Compara lo que decidió el agente en la demo en vivo con lo esperado del kit (data/vivo_demo/esperado.csv).

Lo esperado sale de las etiquetas de Claude de los lotes nivelados (o es un negativo obvio: gas, medicina); sirve para
la demo, no es un oro de evaluación. Lo usa scripts/demo/demo_vivo.ps1 estado.
"""
import json
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
VIVO = RAIZ / "data" / "vivo"


def leer(ruta):
    """Líneas de un JSONL de la vigilancia en vivo.

    Args:
        ruta: Path del archivo.

    Returns:
        list[dict]: una entrada por línea no vacía; [] si el archivo no existe.
    """
    if not ruta.exists():
        return []
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]


esperado = pd.read_csv(RAIZ / "data" / "vivo_demo" / "esperado.csv", encoding="utf-8-sig")
def clave(titulo):
    """Clave para emparejar documentos por título: los primeros 80 caracteres, con un solo espacio entre palabras.

    Args:
        titulo: el título (puede ser None).

    Returns:
        str: la clave.
    """
    # La página recorta el título a 300 caracteres: se compara por el comienzo
    return " ".join(str(titulo or "").split())[:80]


docs = {d.get("doc_id"): clave(d.get("titulo")) for d in leer(VIVO / "sitio" / "docs.jsonl")}
vistos = leer(VIVO / "vistos.jsonl")
hallazgos = {(h.get("doc_id"), h.get("perfil")): h for h in leer(VIVO / "hallazgos.jsonl")}

# Última decisión de cada (título, perfil): filtrado por título o evaluado (aceptar, escalar o descartar)
decision = {}
for v in vistos:
    # Los filtrados por título no traen doc_id: se saca de la URL (/doc/subido_<id>.html -> subido:<id>)
    doc_id = v.get("doc_id") or str(v.get("url", "")).rsplit("/", 1)[-1].removesuffix(".html").replace("_", ":", 1)
    titulo = docs.get(doc_id)
    v = {**v, "doc_id": doc_id}
    h = hallazgos.get((v.get("doc_id"), v.get("perfil")), {})
    p = h.get("p")
    estado = v.get("decision") or v.get("estado")
    decision[(titulo, v.get("perfil"))] = f"{estado}{f' (p={p:.2f})' if p is not None else ''}"

filas = []
for _, e in esperado.iterrows():
    filas.append({"documento": e["archivo"], "esperado": e["esperado"],
                  "A": decision.get((clave(e["titulo"]), "A"), "pendiente"),
                  "B": decision.get((clave(e["titulo"]), "B"), "pendiente")})
print(pd.DataFrame(filas).to_string(index=False))
print(f"\nCorreos en {VIVO / 'buzon'}: {len(list((VIVO / 'buzon').glob('*.eml')))}")
