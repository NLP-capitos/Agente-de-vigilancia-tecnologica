"""Nivel 2 (PI3): la revisión humana y las métricas de la vigilancia simulada (vigilancia.simulacion).

Revisión humana. Son plantillas CSV que se abren en Excel, una por persona, en data/nivel2/ (no se versionan). No tocan
anotacion/app.py ni nada de lo que usan los anotadores. Estas etiquetas no entran a los 600.
  pool        Arma el conjunto de referencia (PLAN, "Instantánea para nivel 2"): lo aceptado o escalado por el agente, el
              top-k de cada línea base por semana y perfil, y una muestra al azar. Cada persona califica relevancia por
              perfil, proyecto y responsable, sin ver quién propuso el documento ni qué dijo el agente. --solape documentos
              los anotan todos, para medir el acuerdo.
  fidelidad   Elige 100 decisiones con su justificación y fragmentos; las revisan dos personas por separado. No incluye
              documentos de los 600 ni los 108 sensibles: ver lo que dijo el agente sería sugerirle la etiqueta a quien los
              anota (CLAUDE.md, sección 5).
  consolidar  Valida las plantillas del pool, mide el acuerdo y escribe pool_consenso.csv (mediana de las notas) y
              pool_desacuerdos.csv, para que las personas los resuelvan.

Métricas (metricas), por corrida y perfil: exhaustividad frente al pool, precisión de lo aceptado y de lo notificado, páginas
por hallazgo relevante, alertas por semana, demora, tasa de escalamiento, exactitud de las decisiones automáticas, exactitud
de proyecto y de responsable, y fidelidad: verificación literal de fragmentos, revisión humana con el acuerdo entre las dos
personas y, como apoyo, RAGAS (vigilancia.ragas_fidelidad). Con varias --sim se comparan los recorridos (fijo y agente). Lo
que depende de etiquetas que todavía no están queda en "—".

Demora: días entre la publicación del documento y la notificación, que en la simulación es el domingo de esa semana.

Uso:
  python -m vigilancia.nivel2 pool --sim data/simulacion_agente data/simulacion --lineas-base predicciones/e1.jsonl predicciones/e3.jsonl
  python -m vigilancia.nivel2 fidelidad --sim data/simulacion_agente --personas santiago,shaiel
  python -m vigilancia.nivel2 consolidar
  python -m vigilancia.nivel2 metricas --sim data/simulacion_agente data/simulacion --out reportes/nivel2.md
"""
import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd

from vigilancia import perfiles as pf
from vigilancia import prediccion
from vigilancia.acuerdo import kappa
from vigilancia.evaluate import UMBRAL_REL, cargar_pred, fmt, ids_test, wilson
from vigilancia.herramientas import BASE, slug

SEMILLA = 20261104
DIR = pf.RAIZ / "data" / "nivel2"
TOP_K = 3
ALEATORIOS = 50
SOLAPE = 30
PERSONAS = "santiago,shaiel,wilson"
N_FIDELIDAD = 100
PARTE_NOTIFICADA = 0.7    # en la revisión de fidelidad, parte de las decisiones que son notificaciones (aceptar o escalar)
COL_POOL = ["rel_A", "proyecto_A", "responsable_A", "rel_B", "proyecto_B", "responsable_B", "notas"]
COL_FIDELIDAD = ["fiel", "fragmentos_sustentan", "notas"]
INSTRUCCIONES = """# Revisión del nivel 2

Abra su archivo en Excel y llene solo las columnas vacías. Guárdelo como CSV, sin cambiar las columnas. Estas etiquetas no
entran a los 600. No abra los archivos de otra persona antes de terminar: el acuerdo se mide antes del consenso.

Para leer el documento: "original" es su enlace en la fuente y "enlace", su copia en la instantánea, que solo abre si está
corriendo su servidor (python -m http.server 8090 --directory data/instantanea --bind 127.0.0.1).

## pool_<persona>.csv: un documento por fila
- rel_A y rel_B: relevancia de 1 a 5 para cada perfil, con la guía de anotación v2 (docs/guia_anotacion.md). A = redes, B = plantas.
- Si la nota de un perfil es 4 o 5, llene también:
  - proyecto_A o proyecto_B: el proyecto al que afecta. A1 o A2; B1 o B2; varios separados con | (A1|A2); o ninguno.
  - responsable_A o responsable_B: quién debe recibir el aviso, con el proyecto de esa persona (A1, A2, B1, B2) o su correo.
{responsables}

## fidelidad_<persona>.csv: una decisión del agente por fila
Lea el documento y la justificación. Marque 1 (sí) o 0 (no):
- fiel: lo que dice la justificación sobre el documento es cierto y sale del documento. No se juzga si la decisión es buena.
- fragmentos_sustentan: los fragmentos citados sustentan la decisión. Si no hay fragmentos, 0.
"""


# ---------- Plantillas ----------

def semana_iso(fecha):
    """Semana ISO de una fecha, como "2026-S28".

    Args:
        fecha: la fecha, en cualquier forma que entienda pd.Timestamp.

    Returns:
        str: año y semana.
    """
    c = pd.Timestamp(fecha).isocalendar()
    return f"{c.year}-S{c.week:02d}"


def domingo(semana):
    """Domingo de una semana ISO: el día en que la simulación notifica.

    Args:
        semana: semana como "2026-S28".

    Returns:
        pd.Timestamp: el domingo de esa semana.
    """
    anio, s = semana.split("-S")
    return pd.Timestamp.fromisocalendar(int(anio), int(s), 7)


def escribir_plantilla(d, ruta):
    """CSV para Excel en español: separado por punto y coma, con BOM para que abra bien las tildes.

    Args:
        d: DataFrame de la plantilla.
        ruta: archivo de salida.
    """
    d.to_csv(ruta, index=False, sep=";", encoding="utf-8-sig")


def leer_plantilla(ruta):
    """Lee lo que devuelve Excel: separador ; o , y UTF-8 o Latin-1.

    Args:
        ruta: la plantilla CSV.

    Returns:
        pd.DataFrame: las filas, todo como texto ("" en las celdas vacías).

    Raises:
        SystemExit: si no se puede leer con ninguna de las dos codificaciones.
    """
    for cod in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(ruta, sep=None, engine="python", encoding=cod, dtype=str, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"No se pudo leer {ruta}")


def no_pisar(rutas):
    """Las plantillas pueden tener el trabajo de una persona: nunca se reescriben.

    Args:
        rutas: plantillas que se van a escribir.

    Raises:
        SystemExit: si alguna ya existe.
    """
    hay = [r.name for r in rutas if r.exists()]
    if hay:
        raise SystemExit(f"Ya existen {', '.join(hay)}: pueden tener etiquetas de una persona y no se reescriben. "
                         f"Muévalos si de verdad quiere armar otros.")


def instrucciones(directorio):
    """Escribe <directorio>/instrucciones.md, con los responsables de cada proyecto.

    Args:
        directorio: carpeta de las plantillas (Path).
    """
    resp = "\n".join(f"  - {x['id']} = {x['responsable']['rol']} ({x['responsable']['correo']})"
                     for k in pf.PERFILES for x in pf.cargar(k)["proyectos"])
    (directorio / "instrucciones.md").write_text(INSTRUCCIONES.format(responsables=resp), encoding="utf-8")


def datos_documentos(ids):
    """Fuente, fecha, título y enlaces de los documentos, para las plantillas.

    Args:
        ids: doc_id de los documentos.

    Returns:
        pd.DataFrame: doc_id, fuente, fecha, titulo, original (el enlace en la fuente) y enlace (la copia en la
            instantánea).
    """
    c = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet", columns=["doc_id", "fuente", "fecha", "titulo", "url"])
    c = c[c["doc_id"].isin(set(ids))].copy()
    c["enlace"] = [f"{BASE}doc/{slug(d)}.html" for d in c["doc_id"]]
    return c.rename(columns={"url": "original"})


def armar_pool(args):
    """Conjunto de referencia y una plantilla por persona. El origen de cada documento solo queda en pool.csv.

    Entran lo notificado por el agente, el top-k de cada línea base por semana y perfil y una muestra al azar de esas
    semanas. --solape documentos van a todas las personas; el resto se reparte.

    Args:
        args: argumentos de la línea de comandos (dir, personas, sim, lineas_base, top_k, aleatorios y solape).

    Raises:
        SystemExit: si alguna plantilla ya existe o si una corrida no tiene resumen.jsonl.
    """
    directorio = Path(args.dir)
    personas = args.personas.split(",")
    rutas = [directorio / f"pool_{p}.csv" for p in personas]
    no_pisar(rutas)
    semanas, notificados = set(), set()
    for sim in args.sim:
        res = leer_jsonl(Path(sim) / "resumen.jsonl")
        if res.empty:
            raise SystemExit(f"{sim} no tiene resumen.jsonl: primero la simulación")
        semanas |= set(res["semana"])
        hall = leer_jsonl(Path(sim) / "hallazgos.jsonl")
        notificados |= set(hall["doc_id"]) if len(hall) else set()
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet", columns=["doc_id", "fecha"]).dropna(subset=["fecha"])
    corpus["semana"] = corpus["fecha"].map(semana_iso)
    en_semanas = corpus[corpus["semana"].isin(semanas)]
    origen = {d: {"agente"} for d in notificados}
    for ruta in args.lineas_base:
        nombre = Path(ruta).stem
        pred = cargar_pred(ruta).merge(en_semanas[["doc_id", "semana"]], on="doc_id")
        top = pred.sort_values(["s", "doc_id"], ascending=[False, True]).groupby(["semana", "perfil"]).head(args.top_k)
        for d in top["doc_id"]:
            origen.setdefault(d, set()).add(nombre)
    rng = np.random.default_rng(SEMILLA)
    resto = sorted(set(en_semanas["doc_id"]) - set(origen))
    for d in rng.choice(resto, min(args.aleatorios, len(resto)), replace=False):
        origen.setdefault(str(d), set()).add("aleatorio")
    ids = sorted(origen)
    rng.shuffle(ids)
    directorio.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"doc_id": ids, "origen": ["|".join(sorted(origen[d])) for d in ids]}).to_csv(directorio / "pool.csv", index=False)
    datos = datos_documentos(ids).set_index("doc_id")
    n_sol = min(args.solape, len(ids))
    comunes, otros = ids[:n_sol], ids[n_sol:]
    for i, (p, ruta) in enumerate(zip(personas, rutas)):
        suyos = comunes + otros[i::len(personas)]
        d = datos.loc[suyos, ["fuente", "fecha", "titulo", "enlace", "original"]].reset_index()
        for c in COL_POOL:
            d[c] = ""
        escribir_plantilla(d.sort_values("doc_id").reset_index(drop=True), ruta)   # el orden no delata el origen
        print(f"{ruta}: {len(d)} documentos")
    instrucciones(directorio)
    print(f"Pool: {len(ids)} documentos ({len(notificados)} del agente, {n_sol} en común entre las personas). "
          f"Enlaces a la instantánea: {BASE}. Instrucciones en {directorio / 'instrucciones.md'}")


def armar_fidelidad(args):
    """Una muestra de decisiones con su justificación, igual para las dos personas.

    Deja fuera los documentos de los 600 y de los 108 sensibles. Cerca del 70 % (PARTE_NOTIFICADA) son
    notificaciones y el resto, descartes.

    Args:
        args: argumentos de la línea de comandos (dir, personas, sim y n).

    Raises:
        SystemExit: si no son dos personas, si alguna plantilla ya existe o si la corrida no tiene evaluaciones.
    """
    directorio = Path(args.dir)
    personas = args.personas.split(",")
    if len(personas) != 2:
        raise SystemExit("La revisión de fidelidad la hacen dos personas: --personas una,otra")
    rutas = [directorio / f"fidelidad_{p}.csv" for p in personas]
    no_pisar(rutas)
    ev = evaluaciones(args.sim[0])
    if ev.empty:
        raise SystemExit(f"{args.sim[0]} no tiene evaluaciones: primero la simulación")
    muestra = set(pd.read_csv(pf.RAIZ / "data" / "muestra.csv", usecols=["doc_id"])["doc_id"]) | ids_test()
    fuera = ev["doc_id"].isin(muestra)
    print(f"{int(fuera.sum())} de {len(ev)} decisiones son de documentos de los 600 o de los 108 sensibles: no se muestran")
    ev = ev[~fuera].sort_values(["semana", "perfil", "doc_id"]).reset_index(drop=True)
    rng = np.random.default_rng(SEMILLA)
    notif, resto = ev.index[ev["decision"].isin(["aceptar", "escalar"])], ev.index[ev["decision"] == "descartar"]
    quiere = int(round(args.n * PARTE_NOTIFICADA))
    a = rng.choice(notif, min(quiere, len(notif)), replace=False)
    b = rng.choice(resto, min(args.n - len(a), len(resto)), replace=False)
    faltan = args.n - len(a) - len(b)
    if faltan > 0:   # si no alcanzan las descartadas, se completa con notificaciones
        a = np.concatenate([a, rng.choice(np.setdiff1d(notif, a), min(faltan, len(notif) - len(a)), replace=False)])
    sel = ev.loc[np.sort(np.concatenate([a, b]).astype(int))]
    if len(sel) < args.n:
        print(f"AVISO: solo hay {len(sel)} decisiones para revisar, de las {args.n} pedidas")
    datos = datos_documentos(sel["doc_id"]).set_index("doc_id")
    d = pd.DataFrame({"doc_id": sel["doc_id"].to_numpy(), "perfil": sel["perfil"].to_numpy(), "semana": sel["semana"].to_numpy(),
                      "titulo": datos.loc[sel["doc_id"], "titulo"].to_numpy(), "enlace": datos.loc[sel["doc_id"], "enlace"].to_numpy(),
                      "original": datos.loc[sel["doc_id"], "original"].to_numpy(), "decision": sel["decision"].to_numpy(), "justificacion": sel["razon"].to_numpy(),
                      "fragmentos": [" || ".join(f or []) for f in sel["fragmentos"]]})
    for c in COL_FIDELIDAD:
        d[c] = ""
    directorio.mkdir(parents=True, exist_ok=True)
    for ruta in rutas:
        escribir_plantilla(d, ruta)
        print(f"{ruta}: {len(d)} decisiones")
    instrucciones(directorio)


# ---------- Consolidar el pool ----------

def normalizar_pool(d, persona):
    """Valida las filas calificadas de una persona y deja el responsable como correo. Devuelve (filas, errores).

    Las filas sin ninguna nota (todavía sin calificar) se saltan.

    Args:
        d: plantilla de la persona, como la da leer_plantilla().
        persona: nombre de la persona.

    Returns:
        tuple: (lista de filas normalizadas, lista de errores como texto).
    """
    errores, filas = [], []
    for fila in d.to_dict("records"):
        nueva = {"doc_id": fila["doc_id"], "persona": persona}
        vacia = True
        for k in pf.PERFILES:
            proyectos = {x["id"]: x["responsable"]["correo"] for x in pf.cargar(k)["proyectos"]}
            nota = str(fila.get(f"rel_{k}", "")).strip()
            proy = str(fila.get(f"proyecto_{k}", "")).strip()
            resp = str(fila.get(f"responsable_{k}", "")).strip()
            if nota and nota not in ("1", "2", "3", "4", "5"):
                errores.append(f"{persona}, {fila['doc_id']}: rel_{k} = {nota!r} no es de 1 a 5")
                continue
            vacia = vacia and not nota
            nueva[f"rel_{k}"] = float(nota) if nota else np.nan
            if nota and int(nota) >= UMBRAL_REL:
                if not proy:
                    errores.append(f"{persona}, {fila['doc_id']}: nota {nota} para {k} sin proyecto_{k}")
                elif not all(p in proyectos for p in proy.split("|")) and proy != "ninguno":
                    errores.append(f"{persona}, {fila['doc_id']}: proyecto_{k} = {proy!r} no es de este perfil")
                correo = proyectos.get(resp, resp if resp in proyectos.values() else None)
                if not correo:
                    errores.append(f"{persona}, {fila['doc_id']}: responsable_{k} = {resp!r} no es de este perfil")
                nueva[f"proyecto_{k}"], nueva[f"responsable_{k}"] = proy, correo or ""
            else:
                nueva[f"proyecto_{k}"], nueva[f"responsable_{k}"] = "", ""
        if vacia:
            continue                 # todavía no la califica
        filas.append(nueva)
    return filas, errores


def consolidar(args):
    """Valida las plantillas del pool, mide el acuerdo y escribe el consenso y los desacuerdos.

    Escribe pool_consenso.csv (mediana de las notas; proyecto y responsable por moda), pool_desacuerdos.csv y
    acuerdo_pool.md.

    Args:
        args: argumentos de la línea de comandos (dir).

    Raises:
        SystemExit: si no hay plantillas, si alguna fila tiene errores o si todavía no hay documentos calificados.
    """
    directorio = Path(args.dir)
    rutas = sorted(directorio.glob("pool_*.csv"))
    rutas = [r for r in rutas if r.stem not in ("pool_consenso", "pool_desacuerdos")]
    if not rutas:
        raise SystemExit(f"No hay plantillas del pool en {directorio}")
    filas, errores = [], []
    for r in rutas:
        persona = r.stem.removeprefix("pool_")
        d = leer_plantilla(r)
        f, e = normalizar_pool(d, persona)
        filas += f
        errores += e
        print(f"{persona}: {len(f)} de {len(d)} documentos calificados")
    if errores:
        raise SystemExit("Corrija estas filas y vuelva a correr:\n  " + "\n  ".join(errores))
    if not filas:
        raise SystemExit("Todavía no hay documentos calificados")
    et = pd.DataFrame(filas)
    L = ["# Pool del nivel 2: acuerdo antes del consenso", "",
         "| Perfil | Par | n | κ binario | % acuerdo binario |", "| --- | --- | --- | --- | --- |"]
    desacuerdos = set()
    for k in pf.PERFILES:
        ancho = et.pivot_table(index="doc_id", columns="persona", values=f"rel_{k}", aggfunc="first")
        for a, b in itertools.combinations(ancho.columns, 2):
            d = ancho[[a, b]].dropna()
            if d.empty:
                continue
            xa, xb = (d[a] >= UMBRAL_REL).astype(int), (d[b] >= UMBRAL_REL).astype(int)
            L.append(f"| {k} | {a}–{b} | {len(d)} | {fmt(kappa(xa, xb))} | {(xa == xb).mean():.0%} |")
            desacuerdos |= set(d.index[xa != xb])
    consenso = []
    for doc, g in et.groupby("doc_id"):
        fila = {"doc_id": doc, "n_anotadores": len(g)}
        for k in pf.PERFILES:
            fila[f"rel_{k}"] = g[f"rel_{k}"].median()
            for c in ("proyecto", "responsable"):
                vals = g.loc[g[f"{c}_{k}"] != "", f"{c}_{k}"]
                fila[f"{c}_{k}"] = vals.mode().iloc[0] if len(vals) else ""
        consenso.append(fila)
    directorio.joinpath("pool_consenso.csv").write_text(pd.DataFrame(consenso).to_csv(index=False), encoding="utf-8")
    et[et["doc_id"].isin(desacuerdos)].sort_values("doc_id").to_csv(directorio / "pool_desacuerdos.csv", index=False)
    (directorio / "acuerdo_pool.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"\n{len(consenso)} documentos -> {directorio / 'pool_consenso.csv'}; {len(desacuerdos)} con desacuerdo -> pool_desacuerdos.csv")


# ---------- Métricas ----------

def leer_jsonl(ruta):
    """Un JSONL como DataFrame; vacío si el archivo no existe.

    Args:
        ruta: el archivo JSONL.

    Returns:
        pd.DataFrame: una fila por línea.
    """
    return pd.DataFrame(prediccion.leer(ruta)) if Path(ruta).exists() else pd.DataFrame()


def evaluaciones(sim):
    """Todas las decisiones de una corrida: <perfil>_<semana>.jsonl.

    No lee los .filtros.jsonl ni los .plan.jsonl.

    Args:
        sim: carpeta de la corrida.

    Returns:
        pd.DataFrame: una fila por evaluación; vacío si no hay.
    """
    filas = []
    for k in pf.PERFILES:
        for r in sorted(Path(sim).glob(f"{k}_*.jsonl")):
            if not r.name.endswith((".filtros.jsonl", ".plan.jsonl")):
                filas += prediccion.leer(r)
    return pd.DataFrame(filas)


def proporcion(k, n):
    """Proporción k / n con su IC 95 % de Wilson.

    Args:
        k: casos favorables.
        n: total.

    Returns:
        dict: valor (NaN si n = 0), k, n e ic.
    """
    return {"valor": k / n if n else np.nan, "k": int(k), "n": int(n), "ic": wilson(k, n)}


def metricas_perfil(k, hall, ev, res, pool):
    """Métricas de una corrida para un perfil.

    Todos los datos llegan ya filtrados al perfil, salvo el pool. Sin pool, lo que depende de él queda vacío.

    Args:
        k: perfil.
        hall: notificaciones.
        ev: todas las decisiones.
        res: resumen por semana.
        pool: consenso (doc_id, rel_*, proyecto_*, responsable_*) o None.

    Returns:
        dict: conteos, alertas, demora y las proporciones (exhaustividad, precisiones, escalamiento, decisiones,
            proyecto, responsable y fragmentos literales), cada una como la da proporcion().
    """
    m = {"evaluados": len(ev), "notificados": len(hall), "semanas": len(res), "paginas": int(res["paginas"].sum())}
    m["alertas_semana"] = res["alertas"].mean() if len(res) else np.nan
    m["alertas_max"] = res["alertas"].max() if len(res) else np.nan
    escalados = int((ev["decision"] == "escalar").sum()) if len(ev) else 0
    m["escalamiento"] = proporcion(escalados, len(ev))
    if len(hall):
        fechas = pd.to_datetime(hall["fecha"], errors="coerce")
        dias = [(domingo(s) - f).days for s, f in zip(hall["semana"], fechas) if pd.notna(f)]
        m["demora_media"], m["demora_mediana"] = (np.mean(dias), np.median(dias)) if dias else (np.nan, np.nan)
    else:
        m["demora_media"], m["demora_mediana"] = np.nan, np.nan
    # Verificación literal: los fragmentos que quedan son los que aparecen tal cual en el documento
    if len(ev) and "n_generados" in ev:
        generados = ev["n_generados"].fillna(0)
        literales = ev["fragmentos"].map(lambda f: len(f or []))
        m["literal"] = proporcion(int(literales.sum()), int(generados.sum()))
        m["con_fragmento"] = proporcion(int((literales > 0).sum()), len(ev))
    else:
        m["literal"] = m["con_fragmento"] = proporcion(0, 0)
    claves = ("exhaustividad", "precision_aceptados", "precision_notificados", "decisiones", "proyecto", "responsable")
    for c in claves:
        m[c] = proporcion(0, 0)
    m["paginas_por_hallazgo"] = np.nan
    if pool is None:
        return m
    et = pool[pool[f"rel_{k}"].notna()]
    relevantes = set(et.loc[et[f"rel_{k}"] >= UMBRAL_REL, "doc_id"])
    etiquetados = set(et["doc_id"])
    notificados = set(hall["doc_id"]) if len(hall) else set()
    aceptados = set(hall.loc[hall["decision"] == "aceptar", "doc_id"]) if len(hall) else set()
    encontrados = relevantes & notificados
    m["exhaustividad"] = proporcion(len(encontrados), len(relevantes))
    m["precision_aceptados"] = proporcion(len(aceptados & relevantes), len(aceptados & etiquetados))
    m["precision_notificados"] = proporcion(len(encontrados), len(notificados & etiquetados))
    m["paginas_por_hallazgo"] = m["paginas"] / len(encontrados) if encontrados else np.nan
    if len(ev):
        auto = ev[ev["decision"].isin(["aceptar", "descartar"]) & ev["doc_id"].isin(etiquetados)]
        bien = sum((d == "aceptar") == (doc in relevantes) for d, doc in zip(auto["decision"], auto["doc_id"]))
        m["decisiones"] = proporcion(bien, len(auto))
    # Proyecto y responsable: en las notificaciones de documentos relevantes con esa etiqueta
    etiqueta = et.set_index("doc_id")
    ok_p = n_p = ok_r = n_r = 0
    for h in hall.to_dict("records") if len(hall) else []:
        if h["doc_id"] not in relevantes:
            continue
        proy = str(etiqueta.loc[h["doc_id"], f"proyecto_{k}"] or "")
        resp = str(etiqueta.loc[h["doc_id"], f"responsable_{k}"] or "")
        if proy:
            esperados = set(proy.split("|")) - {"ninguno"}
            dichos = set(h.get("proyectos") or [])
            ok_p += bool(esperados & dichos) if esperados else not dichos
            n_p += 1
        if resp:
            ok_r += resp == h.get("responsable")
            n_r += 1
    m["proyecto"], m["responsable"] = proporcion(ok_p, n_p), proporcion(ok_r, n_r)
    return m


def fp(p):
    """Proporción con su conteo y su IC 95 % de Wilson.

    Args:
        p: proporción, como la da proporcion().

    Returns:
        str: "valor (k/n) [inferior, superior]", en porcentajes; "—" si n = 0.
    """
    if not p["n"]:
        return "—"
    return f"{p['valor']:.0%} ({p['k']}/{p['n']}) [{p['ic'][0]:.0%}, {p['ic'][1]:.0%}]"


def tabla_corridas(sims, pool):
    """Tabla de métricas en markdown, una fila por corrida y perfil.

    Una corrida sin resumen.jsonl se salta con un aviso.

    Args:
        sims: carpetas de las corridas.
        pool: consenso del pool, o None.

    Returns:
        tuple: (líneas de la tabla, {(corrida, perfil): métricas de metricas_perfil()}).
    """
    L = ["| Corrida | Perfil | Semanas | Evaluados | Notificados | Páginas | Exhaustividad | Precisión aceptados | Precisión notificados | Pág./hallazgo relevante | Alertas por semana (máx.) | Demora en días (mediana) | Escalamiento | Decisiones automáticas | Proyecto | Responsable | Fragmentos literales |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    salida = {}
    for sim in sims:
        nombre = Path(sim).name
        hall, ev, res = leer_jsonl(Path(sim) / "hallazgos.jsonl"), evaluaciones(sim), leer_jsonl(Path(sim) / "resumen.jsonl")
        if res.empty:
            print(f"AVISO: {sim} no tiene resumen.jsonl; no entra")
            continue
        for k in pf.PERFILES:
            r = res[res["perfil"] == k]
            if r.empty:
                continue
            m = metricas_perfil(k, hall[hall["perfil"] == k] if len(hall) else hall, ev[ev["perfil"] == k] if len(ev) else ev, r, pool)
            salida[(nombre, k)] = m
            L.append(f"| {nombre} | {k} | {m['semanas']} | {m['evaluados']} | {m['notificados']} | {m['paginas']} | {fp(m['exhaustividad'])} | "
                     f"{fp(m['precision_aceptados'])} | {fp(m['precision_notificados'])} | {fmt(m['paginas_por_hallazgo'])} | "
                     f"{fmt(m['alertas_semana'])} ({fmt(m['alertas_max'])}) | {fmt(m['demora_media'])} ({fmt(m['demora_mediana'])}) | "
                     f"{fp(m['escalamiento'])} | {fp(m['decisiones'])} | {fp(m['proyecto'])} | {fp(m['responsable'])} | {fp(m['literal'])} |")
    return L, salida


def tabla_fidelidad(directorio):
    """Revisión humana de las decisiones: tasa por persona y acuerdo entre las dos, antes del consenso.

    Si hay desacuerdos en `fiel`, los escribe en fidelidad_desacuerdos.csv.

    Args:
        directorio: carpeta de las plantillas.

    Returns:
        tuple: (líneas de la tabla en markdown, DataFrame con las respuestas de las dos personas, o None si faltan
            las plantillas).

    Raises:
        SystemExit: si alguna respuesta no es 0, 1 o vacía.
    """
    rutas = sorted(Path(directorio).glob("fidelidad_*.csv"))
    rutas = [r for r in rutas if r.stem != "fidelidad_desacuerdos"]
    if len(rutas) != 2:
        return ["Revisión humana de fidelidad: faltan las dos plantillas (`nivel2 fidelidad`)."], None
    a, b = [leer_plantilla(r) for r in rutas]
    na, nb = [r.stem.removeprefix("fidelidad_") for r in rutas]
    clave = ["doc_id", "perfil", "semana"]
    d = a[clave + COL_FIDELIDAD[:2]].merge(b[clave + COL_FIDELIDAD[:2]], on=clave, suffixes=("_a", "_b"))
    L = [f"| Pregunta | Revisadas por las dos | {na} | {nb} | Las dos dicen sí | κ entre las dos | % de acuerdo |",
         "| --- | --- | --- | --- | --- | --- | --- |"]
    errores = []
    for c in COL_FIDELIDAD[:2]:
        for lado in ("a", "b"):
            malos = d.loc[~d[f"{c}_{lado}"].isin(["0", "1", ""]), "doc_id"]
            errores += [f"{d_} tiene {c} distinto de 0 o 1" for d_ in malos]
        ok = d[d[f"{c}_a"].isin(["0", "1"]) & d[f"{c}_b"].isin(["0", "1"])]
        if ok.empty:
            L.append(f"| {c} | 0 | — | — | — | — | — |")
            continue
        xa, xb = ok[f"{c}_a"].astype(int), ok[f"{c}_b"].astype(int)
        ambos = int((xa & xb).sum())
        L.append(f"| {c} | {len(ok)} | {xa.mean():.0%} | {xb.mean():.0%} | {fp(proporcion(ambos, len(ok)))} | {fmt(kappa(xa, xb))} | {(xa == xb).mean():.0%} |")
    if errores:
        raise SystemExit("Corrija estas filas de fidelidad:\n  " + "\n  ".join(errores))
    dif = d[(d["fiel_a"] != d["fiel_b"]) & d["fiel_a"].isin(["0", "1"]) & d["fiel_b"].isin(["0", "1"])]
    if len(dif):
        dif.to_csv(Path(directorio) / "fidelidad_desacuerdos.csv", index=False)
        L += ["", f"{len(dif)} decisiones con desacuerdo en `fiel` -> fidelidad_desacuerdos.csv"]
    return L, d


def tabla_ragas(ruta, revision):
    """RAGAS como apoyo: promedio de afirmaciones del documento apoyadas por él y su relación con la revisión humana.

    La relación con la revisión sale solo si ya la hay. Solo usa las líneas del método vigente de
    vigilancia.ragas_fidelidad: las del método anterior verificaban también lo que la justificación dice del perfil.

    Args:
        ruta: JSONL de vigilancia.ragas_fidelidad.
        revision: respuestas de las dos personas (de tabla_fidelidad()), o None.

    Returns:
        list[str]: líneas del reporte; vacía si no hay archivo.
    """
    from vigilancia.ragas_fidelidad import METODO   # aquí y no arriba: ragas_fidelidad importa este módulo
    d = leer_jsonl(ruta)
    if d.empty:
        return []
    actual = d["metodo"] == METODO if "metodo" in d else pd.Series(False, index=d.index)
    L = [""]
    if (~actual).any():
        L.append(f"RAGAS: {int((~actual).sum())} líneas de un método anterior (sin separar documento y perfil) no se usan.")
    d = d[actual]
    if d.empty:
        return L
    ok = d[d["fidelidad"].notna()]
    n_perfil = d["afirmaciones_perfil"].str.len()
    prom, todas = (f"{ok['fidelidad'].mean():.0%}", f"{(ok['fidelidad'] == 1).mean():.0%}") if len(ok) else ("—", "—")
    L.append(f"RAGAS (apoyo, no referencia): {len(ok)} decisiones con afirmaciones sobre el documento de {len(d)}; promedio "
             f"de afirmaciones del documento apoyadas por él {prom}; con todas apoyadas {todas}. Afirmaciones sobre el perfil o "
             f"la empresa, que no se verifican: {int(n_perfil.sum())} ({n_perfil.mean():.1f} por decisión).")
    if revision is not None and len(ok):
        j = ok.merge(revision, on=["doc_id", "perfil", "semana"])
        j = j[j["fiel_a"].isin(["0", "1"]) & (j["fiel_a"] == j["fiel_b"])]
        por = j.groupby("fiel_a")["fidelidad"].mean()
        if len(por):
            L.append("Promedio de RAGAS según la revisión humana (donde coinciden las dos personas): " +
                     ", ".join(f"{'fiel' if c == '1' else 'no fiel'} {v:.0%}" for c, v in por.items()) + ".")
    return L


def metricas(args):
    """Calcula las métricas del nivel 2 de las corridas de --sim y muestra el reporte (con --out, también lo escribe).

    Args:
        args: argumentos de la línea de comandos (dir, sim, ragas y out).

    Raises:
        SystemExit: si las plantillas de fidelidad tienen respuestas que no son 0 o 1.
    """
    directorio = Path(args.dir)
    ruta_pool = directorio / "pool_consenso.csv"
    pool = pd.read_csv(ruta_pool, dtype={f"{c}_{k}": str for c in ("proyecto", "responsable") for k in pf.PERFILES},
                       keep_default_na=False, na_values={f"rel_{k}": [""] for k in pf.PERFILES}) if ruta_pool.exists() else None
    if pool is None:
        print(f"AVISO: no está {ruta_pool}: quedan sin calcular las métricas que dependen del pool")
    tabla, _ = tabla_corridas(args.sim, pool)
    L = ["# Nivel 2", "", f"Corridas: {', '.join(Path(s).name for s in args.sim)}. Pool: "
         f"{len(pool) if pool is not None else 'sin anotar'}" + (" documentos." if pool is not None else "."),
         "Proporciones con su conteo y su IC 95 % de Wilson. Exhaustividad: frente a los relevantes del pool. Demora: "
         "media (mediana) de días entre la publicación y la notificación.", "", *tabla, "", "## Fidelidad de las justificaciones", ""]
    t, revision = tabla_fidelidad(directorio)
    L += t + tabla_ragas(args.ragas or directorio / "ragas.jsonl", revision)
    texto = "\n".join(L) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(texto, encoding="utf-8")
    print(texto)


def main():
    """Lee la acción (pool, fidelidad, consolidar o metricas) y sus argumentos y la ejecuta."""
    ap = argparse.ArgumentParser()
    ap.add_argument("accion", choices=["pool", "fidelidad", "consolidar", "metricas"])
    ap.add_argument("--sim", nargs="+", default=[str(pf.RAIZ / "data" / "simulacion_agente")], help="carpetas de las corridas")
    ap.add_argument("--dir", default=str(DIR), help="carpeta de las plantillas y las etiquetas del nivel 2")
    ap.add_argument("--lineas-base", nargs="*", default=[], help="JSONL de las líneas base para el top-k del pool")
    ap.add_argument("--top-k", type=int, default=TOP_K, help="documentos por línea base, semana y perfil")
    ap.add_argument("--aleatorios", type=int, default=ALEATORIOS, help="documentos al azar de esas semanas")
    ap.add_argument("--personas", default=PERSONAS, help="separadas por coma; en fidelidad, exactamente dos")
    ap.add_argument("--solape", type=int, default=SOLAPE, help="documentos del pool que anotan todas las personas")
    ap.add_argument("--n", type=int, default=N_FIDELIDAD, help="decisiones de la revisión de fidelidad")
    ap.add_argument("--ragas", help="JSONL de vigilancia.ragas_fidelidad; por defecto, <dir>/ragas.jsonl")
    ap.add_argument("--out", help="reporte en markdown (metricas)")
    args = ap.parse_args()
    {"pool": armar_pool, "fidelidad": armar_fidelidad, "consolidar": consolidar, "metricas": metricas}[args.accion](args)


if __name__ == "__main__":
    main()
