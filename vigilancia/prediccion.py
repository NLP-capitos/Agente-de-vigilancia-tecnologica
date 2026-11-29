"""Formato común de predicción (docs/PLAN.md): un JSONL por enfoque, una línea por (documento, perfil).

Las líneas base dejan vacío lo que no producen.

Parada y reanudación de las corridas largas (vigilancia.agente, react y simulacion):
  - Parada: entre evaluación y evaluación se mira si existe el archivo PARADA (lo crea scripts/corrida/parar.ps1). Si
    existe, la corrida termina limpio con el código SALIDA_PARADA (parar_si_pedido). Lo ya escrito no se pierde.
  - Escritura: cada línea se escribe completa y se baja a disco (agregar), por si el PC se apaga de golpe.
  - Reanudación: si el PC se apagó a mitad de una línea, reparar quita lo cortado (con un aviso) antes de seguir
    escribiendo en el archivo, y leer ignora una última línea cortada (con un aviso).
  - Avance: con --pendientes, las corridas solo cuentan lo que falta, sin escribir nada (contar_pendientes).
"""
import json
import os
from pathlib import Path

from vigilancia.perfiles import RAIZ

CAMPOS = ("doc_id", "perfil", "score", "p_relevante", "areas", "proyectos", "tipo", "decision",
          "fragmentos", "paginas_visitadas")
VACIO = {"score": None, "p_relevante": None, "areas": [], "proyectos": [], "tipo": None, "decision": None,
         "fragmentos": [], "paginas_visitadas": None}
PARADA = RAIZ / "predicciones" / ".parar"
SALIDA_PARADA = 3   # código de salida de una corrida que paró por el archivo de parada (scripts/corrida/lanzar.ps1)


def registro(doc_id, perfil, **campos):
    """Arma una línea del formato común; lo que el enfoque no produce queda vacío (VACIO).

    Args:
        doc_id: identificador del documento.
        perfil: "A" o "B".
        **campos: los campos que sí produce el enfoque (score, p_relevante, areas...).

    Returns:
        dict: la línea, con todos los campos de CAMPOS.

    Raises:
        ValueError: si llega un campo que no está en el formato común.
    """
    extra = set(campos) - set(CAMPOS)
    if extra:
        raise ValueError(f"campos fuera del formato común: {extra}")
    return {"doc_id": doc_id, "perfil": perfil, **VACIO, **campos}


def escribir(registros, ruta):
    """Escribe un JSONL completo, una línea por registro. Si el archivo ya existe, lo reemplaza.

    Args:
        registros: los dicts que se escriben, normalmente hechos con `registro`.
        ruta: archivo de salida; su carpeta se crea si no existe.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def leer(ruta):
    """Las líneas del JSONL.

    Una última línea cortada (el PC se apagó mientras se escribía) se ignora con un aviso; una línea dañada en otro
    sitio sí es un error.

    Args:
        ruta: el archivo JSONL.

    Returns:
        list[dict]: una entrada por línea no vacía.

    Raises:
        json.JSONDecodeError: si hay una línea dañada que no es la última.
    """
    with open(ruta, encoding="utf-8", errors="replace") as f:
        lineas = [l for l in f if l.strip()]
    filas = []
    for i, l in enumerate(lineas):
        try:
            filas.append(json.loads(l))
        except json.JSONDecodeError:
            if i < len(lineas) - 1:
                raise
            print(f"AVISO: la última línea de {Path(ruta).name} está cortada y se ignora: {ascii(l[:80])}", flush=True)
    return filas


def agregar(f, fila):
    """Agrega una línea completa a un JSONL abierto y la baja a disco.

    Se usa en las corridas que se pueden reanudar.

    Args:
        f: el archivo, abierto para agregar.
        fila: el dict de la línea.
    """
    f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    f.flush()
    os.fsync(f.fileno())


def reparar(ruta):
    """Deja un JSONL listo para seguir escribiendo en él.

    Si la última línea quedó cortada, se quita con un aviso (esa evaluación se repite al reanudar); si está completa y
    solo le falta el salto de línea, se le agrega. Si el archivo no existe o está vacío, no hace nada.

    Args:
        ruta: el archivo JSONL.
    """
    ruta = Path(ruta)
    if not ruta.exists() or ruta.stat().st_size == 0:
        return
    datos = ruta.read_bytes()
    inicio = datos.rstrip(b"\r\n").rfind(b"\n") + 1   # dónde empieza la última línea
    try:
        json.loads(datos[inicio:].decode("utf-8"))
    except ValueError:                                # JSON incompleto o UTF-8 cortado (también si solo hay ceros)
        print(f"AVISO: la última línea de {ruta.name} está cortada y se quita: {datos[inicio:inicio + 80]!r}", flush=True)
        with open(ruta, "r+b") as f:
            f.truncate(inicio)
        return
    if not datos.endswith(b"\n"):
        with open(ruta, "ab") as f:
            f.write(b"\n")


def parar_si_pedido(detalle=""):
    """Termina la corrida, limpio, si existe el archivo de parada.

    Se llama entre evaluación y evaluación. El archivo lo borra scripts/corrida/lanzar.ps1 al lanzar de nuevo; para
    correr a mano después de una parada, hay que borrarlo.

    Args:
        detalle: texto que se agrega al aviso, por ejemplo el avance de la corrida.

    Raises:
        SystemExit: con el código SALIDA_PARADA (3), si existe el archivo de parada.
    """
    if PARADA.exists():
        print(f"Parada pedida (existe {PARADA.relative_to(RAIZ).as_posix()}). {detalle} Al volver a correr, continúa "
              f"donde iba.", flush=True)
        raise SystemExit(SALIDA_PARADA)


def contar_pendientes(ruta, doc_ids, perfiles):
    """Imprime lo que falta de una corrida, sin escribir nada ni llamar al LLM.

    Lo imprime en la línea que leen scripts/corrida/lanzar.ps1 y estado.ps1. DUPLICADAS son las líneas de más: la
    misma evaluación dos veces en el archivo, lo que pasa si corrieron dos cadenas a la vez.

    Args:
        ruta: el JSONL de la corrida (puede no existir todavía).
        doc_ids: los documentos que debe tener la corrida.
        perfiles: los perfiles que se evalúan en cada documento, por ejemplo ("A", "B").
    """
    filas = leer(ruta) if Path(ruta).exists() else []
    hechos = {(r["doc_id"], r["perfil"]) for r in filas}
    tareas = [(d, k) for d in doc_ids for k in perfiles]
    n = sum(t not in hechos for t in tareas)
    print(f"PENDIENTES {n} HECHAS {len(tareas) - n} DUPLICADAS {len(filas) - len(hechos)}", flush=True)
