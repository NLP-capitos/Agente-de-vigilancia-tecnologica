"""Registro de correcciones: una persona confirma o corrige cada notificación del agente.

Viene de la propuesta ("Notificación"): la persona revisa la decisión, el proyecto y el responsable. Esas correcciones
quedan registradas y sirven para ajustar el perfil y los umbrales. No cambian ninguna métrica: nivel 1 y nivel 2 se
miden contra las etiquetas, no contra este registro.

El archivo es <dir>/correcciones.csv, al lado de los hallazgos de esa corrida (data/simulacion, data/simulacion_agente o
data/vivo). Se escribe agregando líneas; si una notificación se revisa dos veces, vale la última.

Uso:
  python -m vigilancia.correcciones pendientes [--dir data/simulacion]
  python -m vigilancia.correcciones registrar --semana 2026-S28 --perfil A --doc creg:resolucion-0178-2017 --persona santiago --confirma
  python -m vigilancia.correcciones registrar --semana 2026-S28 --perfil A --doc creg:resolucion-0178-2017 --persona santiago \
      --decision descartar --proyecto ninguno --responsable A2 --nota "Es de gas"
  python -m vigilancia.correcciones resumen [--dir data/simulacion]
--responsable acepta el correo o el proyecto de quien debía recibirla. Lo que no se indique se da por confirmado.
"""
import argparse
import csv
import datetime as dt
from pathlib import Path

import pandas as pd

from vigilancia import perfiles as pf
from vigilancia import prediccion

COLUMNAS = ["semana", "perfil", "doc_id", "persona", "confirma", "decision_agente", "decision_persona", "proyecto_agente",
            "proyecto_persona", "responsable_agente", "responsable_persona", "nota", "guardado_utc"]
DECISIONES = ("aceptar", "descartar", "escalar")
CLAVE = ["semana", "perfil", "doc_id"]


def notificaciones(directorio):
    """{(semana, perfil, doc_id): hallazgo} de <dir>/hallazgos.jsonl.

    Args:
        directorio: carpeta de la corrida.

    Returns:
        dict: cada notificación (un hallazgo) por su clave (semana, perfil, doc_id).

    Raises:
        SystemExit: si la carpeta no tiene hallazgos.jsonl.
    """
    ruta = Path(directorio) / "hallazgos.jsonl"
    if not ruta.exists():
        raise SystemExit(f"No hay notificaciones en {directorio}: falta hallazgos.jsonl")
    return {(h["semana"], h["perfil"], h["doc_id"]): h for h in prediccion.leer(ruta)}


def proyecto_de(h):
    """El proyecto al que se notificó; en las corridas viejas, el primero de los que el agente dijo que afecta.

    Args:
        h: hallazgo de hallazgos.jsonl.

    Returns:
        str: id del proyecto (A1, A2, B1, B2) o "ninguno".
    """
    return h.get("proyecto_notificado") or (h["proyectos"][0] if h.get("proyectos") else "ninguno")


def leer(directorio):
    """Correcciones vigentes: la última por notificación. DataFrame vacío si todavía no hay.

    Args:
        directorio: carpeta de la corrida, con correcciones.csv.

    Returns:
        pd.DataFrame: una fila por notificación revisada, con las columnas de COLUMNAS (todo como texto).
    """
    ruta = Path(directorio) / "correcciones.csv"
    if not ruta.exists():
        return pd.DataFrame(columns=COLUMNAS)
    d = pd.read_csv(ruta, dtype=str, keep_default_na=False)
    return d.drop_duplicates(CLAVE, keep="last").reset_index(drop=True)


def responsable_valido(perfil, valor):
    """Correo del responsable a partir de su correo o de su proyecto (A1, A2, B1, B2); None si no es de este perfil.

    Args:
        perfil: "A" o "B".
        valor: correo del responsable o id de su proyecto.

    Returns:
        str | None: el correo, o None si no corresponde a ningún proyecto del perfil.
    """
    for x in pf.cargar(perfil)["proyectos"]:
        if valor in (x["id"], x["responsable"]["correo"]):
            return x["responsable"]["correo"]
    return None


def registrar(args):
    """Agrega a <dir>/correcciones.csv la revisión de una notificación, confirmada o corregida.

    Lo que no se indica se toma de la notificación del agente; la fila queda confirmada si nada cambió.

    Args:
        args: argumentos de la línea de comandos (dir, semana, perfil, doc, persona, confirma, decision, proyecto,
            responsable y nota).

    Raises:
        SystemExit: si falta hallazgos.jsonl o la notificación, si --confirma va con cambios (o no hay ni lo uno ni
            lo otro), o si el proyecto o el responsable no son de ese perfil.
    """
    h = notificaciones(args.dir).get((args.semana, args.perfil, args.doc))
    if h is None:
        raise SystemExit(f"No hay una notificación de {args.doc} para el perfil {args.perfil} en {args.semana}. "
                         f"python -m vigilancia.correcciones pendientes --dir {args.dir}")
    cambios = [args.decision, args.proyecto, args.responsable]
    if args.confirma and any(cambios):
        raise SystemExit("--confirma significa que no cambia nada: no se combina con --decision, --proyecto ni --responsable")
    if not args.confirma and not any(cambios):
        raise SystemExit("Indique --confirma o lo que cambia (--decision, --proyecto o --responsable)")
    proyectos = [x["id"] for x in pf.cargar(args.perfil)["proyectos"]]
    if args.proyecto and args.proyecto not in proyectos + ["ninguno"]:
        raise SystemExit(f"El proyecto debe ser uno de {proyectos} o ninguno")
    correo = responsable_valido(args.perfil, args.responsable) if args.responsable else None
    if args.responsable and not correo:
        raise SystemExit(f"{args.responsable} no es responsable de ningún proyecto del perfil {args.perfil}")
    fila = {"semana": args.semana, "perfil": args.perfil, "doc_id": args.doc, "persona": args.persona,
            "decision_agente": h["decision"], "decision_persona": args.decision or h["decision"],
            "proyecto_agente": proyecto_de(h), "proyecto_persona": args.proyecto or proyecto_de(h),
            "responsable_agente": h.get("responsable", ""), "responsable_persona": correo or h.get("responsable", ""),
            "nota": args.nota or "", "guardado_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    fila["confirma"] = all(fila[f"{c}_agente"] == fila[f"{c}_persona"] for c in ("decision", "proyecto", "responsable"))
    ruta = Path(args.dir) / "correcciones.csv"
    nuevo = not ruta.exists()
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNAS)
        if nuevo:
            w.writeheader()
        w.writerow(fila)
    print(("Confirmada" if fila["confirma"] else "Corregida") + f": {args.doc} ({args.perfil}, {args.semana}) -> {ruta}")


def pendientes(args):
    """Muestra las notificaciones que nadie ha revisado, con los argumentos para registrarlas.

    Args:
        args: argumentos de la línea de comandos (dir).

    Raises:
        SystemExit: si la carpeta no tiene hallazgos.jsonl.
    """
    nots = notificaciones(args.dir)
    hechas = {tuple(x) for x in leer(args.dir)[CLAVE].to_numpy()}
    faltan = [c for c in nots if c not in hechas]
    print(f"{len(faltan)} de {len(nots)} notificaciones sin revisar en {args.dir}")
    for c in faltan:
        h = nots[c]
        print(f"  --semana {c[0]} --perfil {c[1]} --doc {c[2]}\n      {h['decision']}, proyecto {proyecto_de(h)}, "
              f"{h.get('responsable', 'sin responsable')}: {h['titulo'][:90]}")


def tabla_resumen(nots, cor):
    """Líneas en markdown del resumen, por perfil y en total.

    Exactitud = lo que la persona no cambió, entre lo revisado.

    Args:
        nots: notificaciones, como las da notificaciones().
        cor: correcciones vigentes, como las da leer().

    Returns:
        list[str]: filas de la tabla en markdown, con el encabezado.
    """
    L = ["| Perfil | Notificaciones | Revisadas | Confirmadas | Corregidas | Decisión correcta | Proyecto correcto | Responsable correcto |",
         "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for k in [*pf.PERFILES, "Total"]:
        n = sum(1 for c in nots if k in (c[1], "Total"))
        g = cor if k == "Total" else cor[cor["perfil"] == k]
        if not n and g.empty:
            continue
        rev, conf = len(g), int((g["confirma"].astype(str) == "True").sum())
        pct = lambda c: f"{(g[f'{c}_agente'] == g[f'{c}_persona']).mean():.0%}" if rev else "—"
        L.append(f"| {k} | {n} | {rev} | {conf} | {rev - conf} | {pct('decision')} | {pct('proyecto')} | {pct('responsable')} |")
    return L


def resumen(args):
    """Muestra en markdown el resumen de las correcciones de una corrida.

    Trae la tabla por perfil, las decisiones que cambió la persona y la lista de las corregidas, para revisar el
    perfil y los umbrales.

    Args:
        args: argumentos de la línea de comandos (dir).

    Raises:
        SystemExit: si la carpeta no tiene hallazgos.jsonl.
    """
    nots, cor = notificaciones(args.dir), leer(args.dir)
    L = [f"# Correcciones de {args.dir}", ""] + tabla_resumen(nots, cor)
    cambios = cor[cor["decision_agente"] != cor["decision_persona"]]
    if len(cambios):
        L += ["", "Decisiones cambiadas (agente -> persona):", ""]
        for (a, b), g in cambios.groupby(["decision_agente", "decision_persona"]):
            L.append(f"- {a} -> {b}: {len(g)}")
    corregidas = cor[cor["confirma"].astype(str) != "True"]
    if len(corregidas):
        L += ["", "Corregidas, para revisar el perfil y los umbrales:", ""]
        for r in corregidas.to_dict("records"):
            L.append(f"- {r['doc_id']} ({r['perfil']}, {r['semana']}): decisión {r['decision_agente']} -> {r['decision_persona']}, "
                     f"proyecto {r['proyecto_agente']} -> {r['proyecto_persona']}, responsable {r['responsable_agente']} -> "
                     f"{r['responsable_persona']}" + (f". {r['nota']}" if r["nota"] else ""))
    print("\n".join(L))


def main():
    """Lee la acción (registrar, pendientes o resumen) y sus argumentos y la ejecuta.

    Raises:
        SystemExit: si a registrar le falta --semana, --perfil, --doc o --persona.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("accion", choices=["registrar", "pendientes", "resumen"])
    ap.add_argument("--dir", default=str(pf.RAIZ / "data" / "simulacion"), help="carpeta de la corrida, con hallazgos.jsonl")
    ap.add_argument("--semana")
    ap.add_argument("--perfil", choices=list(pf.PERFILES))
    ap.add_argument("--doc")
    ap.add_argument("--persona")
    ap.add_argument("--confirma", action="store_true", help="la notificación está bien: no cambia nada")
    ap.add_argument("--decision", choices=DECISIONES, help="la decisión correcta")
    ap.add_argument("--proyecto", help="el proyecto correcto (A1, A2, B1, B2) o ninguno")
    ap.add_argument("--responsable", help="quien debía recibirla: su correo o su proyecto")
    ap.add_argument("--nota")
    args = ap.parse_args()
    if args.accion == "registrar":
        faltan = [f"--{c}" for c in ("semana", "perfil", "doc", "persona") if not getattr(args, c)]
        if faltan:
            raise SystemExit(f"Falta {', '.join(faltan)}")
        registrar(args)
    elif args.accion == "pendientes":
        pendientes(args)
    else:
        resumen(args)


if __name__ == "__main__":
    main()
