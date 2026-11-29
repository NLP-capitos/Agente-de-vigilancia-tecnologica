"""Oro de test (las 420 de la partición test y los 108 sensibles dirigidos) con las anotaciones humanas y su consenso.

Regla: la de vigilancia/oro_dev.py, fijada antes de mirar resultados (docs/plan_entrega_29nov.md, sección 4.1).
  - Documento con consenso (su fila de --consenso trae consenso_A, consenso_B y consenso_tipo): se usan sus columnas
    consenso_*. Las áreas se normalizan a "T1|T2", como en oro_dev; si vienen vacías, el documento queda sin áreas.
  - Documento sin consenso: la nota de cada perfil es la mediana de los anotadores, redondeada hacia abajo si cae en .5.
    Las áreas son las marcadas por al menos la mitad de los anotadores. El tipo es el más frecuente; en un empate se
    prefiere uno distinto de "ninguno" si alguna nota del documento es 3 o más, y si no, "ninguno".
  - Con un solo anotador queda su etiqueta, que es lo que da la misma regla. Pasa con los 2 documentos de test que
    Wilson no tiene (se quitaron sus filas de "SUGERENCIA IA", 19 nov) y con los 108 sensibles (bloque test_sensibles),
    que anotó solo Santiago.

Consenso (--consenso; por defecto anotaciones/consenso_test.csv, con el formato de consenso_test_plantilla.csv):
  - Prioridad 1 (desacuerdo binario): la fila debe traer consenso_A, consenso_B y consenso_tipo. Un documento con
    desacuerdo binario entre los anotadores que no esté en el archivo también cuenta como faltante.
  - Prioridad 2 (solo duda): puede venir vacía; entonces se usa la regla de los anotadores.
  - Si falta un consenso de prioridad 1, o una fila viene a medias (p. ej., con las notas y sin el tipo), el script se
    detiene y los lista. Con --permitir-faltantes, esos documentos quedan con la regla de los anotadores, con un aviso.
  - Un valor inválido (una nota que no es un entero de 1 a 5, un tipo o un área que no existen) lo detiene siempre.
  - Solo avisa, sin cambiar nada, si una nota acordada queda fuera del rango de los anotadores o si el tipo no es
    coherente con las notas (la app exige "ninguno" si las dos son 1 o 2, y otro tipo si alguna es 3 o más). Las dos
    cosas pasaron en el consenso de dev y se corrigieron (bitácora, 19 nov); en test, el equipo decidió respetar el
    consenso tal cual (21 nov).

Solo humanos: lee anotaciones/santiago.csv, shaiel.csv y wilson.csv (bloques test y test_sensibles), nunca claude*.csv.
Avisa si falta en el oro alguno de los 420 de data/muestra.csv (particion test) o de los 108 de
data/muestra_sensibles.csv.

Salida: --out (por defecto anotaciones/oro.csv) con doc_id, rel_A, rel_B, tipo, areas, que es lo que leen
vigilancia.evaluate --oro, vigilancia.resultados --oro-test y vigilancia.robustez --oro. Si ya existe y cambiaría, no se
reemplaza sin --sobrescribir: el oro de test se congela antes de la evaluación única. Imprime los documentos por origen,
los relevantes por perfil y los sensibles al perfil (relevante, nota >= 4, en un perfil y no en el otro) en test, en los
108 y en total, frente a la meta de 140 (decisión del 20 oct).

Uso:  python -m vigilancia.oro_test [--consenso anotaciones/consenso_test.csv] [--out anotaciones/oro.csv]
                                    [--permitir-faltantes] [--sobrescribir]
"""
import argparse
import io
import re
from collections import Counter
from pathlib import Path

import pandas as pd

from vigilancia.oro_dev import ANOTADORES, mediana_abajo
from vigilancia.perfiles import AREAS, PERFILES, RAIZ, taxonomia

BLOQUES = ["test", "test_sensibles"]
UMBRAL_REL = 4          # relevante = nota 4 o 5
META_SENSIBLES = 140    # sensibles al perfil en test (decisión del 20 oct)
NINGUNO = "ninguno"
COLUMNAS = ["doc_id", "rel_A", "rel_B", "tipo", "areas"]
OBLIGATORIAS = ["consenso_A", "consenso_B", "consenso_tipo"]   # las que hacen que una fila cuente como consenso


def mostrar(ruta):
    """La ruta relativa a la raíz del repositorio si está dentro; si no, completa.

    Args:
        ruta: la ruta que se quiere mostrar en un mensaje.

    Returns:
        Path: la ruta para mostrar.
    """
    try:
        return Path(ruta).resolve().relative_to(RAIZ)
    except ValueError:
        return Path(ruta)


# ---------- Reglas ----------

def regla_anotadores(g):
    """(rel_A, rel_B, tipo, areas) de un documento sin consenso, con la regla de oro_dev.

    Con un anotador queda su etiqueta.

    Args:
        g: sus filas, una por anotador, en el orden de ANOTADORES (de ese orden depende el empate de tipos, como en
            oro_dev).

    Returns:
        tuple: (rel_A, rel_B, tipo, areas), con las notas como float y las áreas como "T1|T2".
    """
    n = len(g)
    marcadas = Counter(t for a in g["areas"] for t in a.split("|") if t)
    areas = "|".join(sorted(t for t, k in marcadas.items() if k >= n / 2))
    tipos = Counter(g["tipo"]).most_common()
    empate = [t for t, k in tipos if k == tipos[0][1]]
    if len(empate) > 1:
        alta = (g[["rel_A", "rel_B"]] >= 3).any().any()
        otros = [t for t in empate if t != NINGUNO]
        tipo = otros[0] if (alta and otros) else NINGUNO
    else:
        tipo = empate[0]
    return mediana_abajo(g["rel_A"]), mediana_abajo(g["rel_B"]), tipo, areas


def nota(texto):
    """Lee una nota del consenso: '4', '4.0' o '4,0' -> 4.0; None si no es un entero de 1 a 5.

    Args:
        texto: la celda, ya sin espacios a los lados.

    Returns:
        float | None: la nota, o None si no es válida.
    """
    try:
        x = float(texto.replace(",", "."))
    except ValueError:
        return None
    return x if x in (1, 2, 3, 4, 5) else None


def leer_consenso(c, tipos_validos):
    """Una fila del consenso -> (estado, valores, errores).

    Args:
        c: la fila del consenso, con consenso_A, consenso_B, consenso_tipo y consenso_areas.
        tipos_validos: los tipos de hallazgo aceptados, con "ninguno".

    Returns:
        tuple: (estado, valores, errores). estado: "completa" (trae las dos notas y el tipo), "vacia" (no trae notas,
        tipo ni áreas) o "a medias". valores: (rel_A, rel_B, tipo, areas) si está completa; si no, None. errores:
        los valores inválidos de una fila completa (lista vacía si no hay).
    """
    v = {k: c[k].strip() for k in OBLIGATORIAS + ["consenso_areas"]}
    if not any(v.values()):
        return "vacia", None, []
    if not all(v[k] for k in OBLIGATORIAS):
        return "a medias", None, []
    errores = []
    rel = {k: nota(v[f"consenso_{k}"]) for k in PERFILES}
    errores += [f"consenso_{k} = {v[f'consenso_{k}']!r} no es un entero de 1 a 5" for k in PERFILES if rel[k] is None]
    tipo = v["consenso_tipo"].lower().replace(" ", "_")
    if tipo not in tipos_validos:
        errores.append(f"consenso_tipo = {v['consenso_tipo']!r} no es un tipo de hallazgo "
                       f"({', '.join(sorted(tipos_validos))})")
    # Separadores "|", ";" o "," (como en oro_dev) y espacios; se guardan sin repetir y en el orden T1–T6
    partes = [p.upper() for p in re.split(r"[|;,\s]+", v["consenso_areas"]) if p]
    malas = [p for p in partes if p not in AREAS]
    if malas:
        errores.append(f"consenso_areas = {v['consenso_areas']!r}: {', '.join(malas)} no es un área T1–T6")
    return "completa", (rel["A"], rel["B"], tipo, "|".join(t for t in AREAS if t in partes)), errores


# ---------- Datos ----------

def documentos_de_test():
    """Los doc_id de test: (los 420 de la partición test, los 108 sensibles dirigidos).

    Solo lee las listas de documentos.

    Returns:
        tuple[set, set]: los de data/muestra.csv con partición test y los de data/muestra_sensibles.csv.

    Raises:
        SystemExit: si no está data/muestra_sensibles.csv (no se versiona).
    """
    m = pd.read_csv(RAIZ / "data" / "muestra.csv", usecols=["doc_id", "particion"])
    ruta = RAIZ / "data" / "muestra_sensibles.csv"
    if not ruta.exists():
        raise SystemExit(f"No está {mostrar(ruta)}, la lista de los 108 sensibles dirigidos (no se versiona)")
    return set(m.loc[m["particion"] == "test", "doc_id"]), set(pd.read_csv(ruta, usecols=["doc_id"])["doc_id"])


def cargar_anotaciones():
    """Etiquetas humanas de test: una fila por documento y anotador, en el orden de ANOTADORES (como en oro_dev).

    Returns:
        pd.DataFrame: las filas de los bloques test y test_sensibles, con `areas` y `notas` vacías en vez de NaN.

    Raises:
        SystemExit: si el CSV de una persona trae filas de test de otro anotador, o si hay filas repetidas, notas
            fuera de 1–5 o una nota que dice que la etiqueta es una sugerencia de IA.
    """
    partes = []
    for a in ANOTADORES:
        d = pd.read_csv(RAIZ / "anotaciones" / f"{a}.csv", dtype={"areas": str, "notas": str})
        d = d[d["bloque"].isin(BLOQUES)]
        if not d["anotador"].eq(a).all():   # solo personas: ninguna fila de otro anotador (p. ej., de Claude)
            raise SystemExit(f"anotaciones/{a}.csv tiene filas de test de otro anotador: "
                             f"{sorted(set(d['anotador']) - {a})}")
        partes.append(d)
    et = pd.concat(partes, ignore_index=True)
    et["areas"] = et["areas"].fillna("")
    et["notas"] = et["notas"].fillna("")
    problemas = [f"{r.doc_id} ({r.anotador}): repetido" for r in et[et.duplicated(["doc_id", "anotador"])].itertuples()]
    fuera = ~(et["rel_A"].isin(range(1, 6)) & et["rel_B"].isin(range(1, 6)))
    problemas += [f"{r.doc_id} ({r.anotador}): notas {r.rel_A}/{r.rel_B} fuera de 1–5" for r in et[fuera].itertuples()]
    # Como las 2 filas de Wilson del 19 nov: una sugerencia de IA no es una etiqueta humana
    ia = et["notas"].str.contains(r"sugerencia\s+(?:de\s+)?ia\b", case=False, regex=True)
    problemas += [f"{r.doc_id} ({r.anotador}): la nota dice que es una sugerencia de IA" for r in et[ia].itertuples()]
    if problemas:
        raise SystemExit("Problemas en las anotaciones de test; corríjalos:\n  " + "\n  ".join(problemas))
    return et


def cargar_consenso(ruta):
    """El consenso de test, indexado por doc_id.

    Lee el CSV de la plantilla (utf-8 con BOM, separado por comas) y también el que guarda Excel en español (cp1252,
    separado por punto y coma).

    Args:
        ruta: Path del consenso lleno.

    Returns:
        pd.DataFrame: una fila por documento, todo como texto, sin las filas sin doc_id.

    Raises:
        SystemExit: si el archivo no existe, le faltan columnas o repite documentos.
    """
    if not ruta.exists():
        raise SystemExit(f"No está {ruta}. Pase --consenso con el consenso de test lleno "
                         f"(p. ej., --consenso anotaciones/consenso_test_entregado.csv).")
    crudo = ruta.read_bytes()
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252", errors="replace")
    encabezado = texto.split("\n", 1)[0]
    sep = ";" if encabezado.count(";") > encabezado.count(",") else ","
    con = pd.read_csv(io.StringIO(texto), dtype=str, keep_default_na=False, sep=sep)
    con.columns = con.columns.str.strip()
    faltan = [c for c in ["doc_id", "prioridad", *OBLIGATORIAS, "consenso_areas"] if c not in con.columns]
    if faltan:
        raise SystemExit(f"{ruta.name} no tiene las columnas {', '.join(faltan)}")
    con["doc_id"] = con["doc_id"].str.strip()
    con = con[con["doc_id"] != ""]
    repetidos = sorted(set(con.loc[con["doc_id"].duplicated(), "doc_id"]))
    if repetidos:
        raise SystemExit(f"{ruta.name} repite {len(repetidos)} documentos: {', '.join(repetidos)}")
    return con.set_index("doc_id")


# ---------- Resumen ----------

def resumen(oro):
    """Imprime los documentos por origen, los relevantes por perfil y los sensibles al perfil.

    Los cuenta en test, en los 108 y en total, y compara los sensibles con la meta de 140.

    Args:
        oro: el oro armado, con las columnas origen y bloque.
    """
    print("\nDocumentos por origen:")
    print(pd.crosstab(oro["origen"], oro["bloque"], margins=True, margins_name="total").to_string())
    rel = {k: oro[f"rel_{k}"] >= UMBRAL_REL for k in PERFILES}
    sens = rel["A"] != rel["B"]
    partes = {"test": oro["bloque"] == "test", "sensibles dirigidos": oro["bloque"] == "test_sensibles",
              "total": pd.Series(True, index=oro.index)}
    tabla = pd.DataFrame({nombre: {"documentos": m.sum(), "relevantes A": (rel["A"] & m).sum(),
                                   "relevantes B": (rel["B"] & m).sum(), "sensibles al perfil": (sens & m).sum(),
                                   "solo A": (rel["A"] & ~rel["B"] & m).sum(),
                                   "solo B": (rel["B"] & ~rel["A"] & m).sum()}
                          for nombre, m in partes.items()}).T
    print(f"\nRelevantes (nota >= {UMBRAL_REL}) y sensibles al perfil (relevantes en un perfil y no en el otro):")
    print(tabla.to_string())
    n = int(sens.sum())
    print(f"\nSensibles al perfil en todo test (partición test y sensibles dirigidos): {n}, frente a la meta de "
          f"{META_SENSIBLES}: " +
          ("se cumple." if n >= META_SENSIBLES else f"faltan {META_SENSIBLES - n}; se reporta como desviación."))


def main():
    """Arma el oro de test con la regla del comienzo del módulo, imprime el resumen y lo guarda en --out.

    Raises:
        SystemExit: si hay valores inválidos en el consenso, si faltan consensos obligatorios sin
            --permitir-faltantes, o si --out ya existe y cambiaría sin --sobrescribir (también salen así los errores
            de documentos_de_test, cargar_anotaciones y cargar_consenso).
    """
    ap = argparse.ArgumentParser(description="Oro de test: anotaciones humanas y consenso de test, con la regla de dev")
    ap.add_argument("--consenso", default=str(RAIZ / "anotaciones" / "consenso_test.csv"),
                    help="consenso de test lleno, con el formato de anotaciones/consenso_test_plantilla.csv")
    ap.add_argument("--out", default=str(RAIZ / "anotaciones" / "oro.csv"))
    ap.add_argument("--permitir-faltantes", action="store_true",
                    help="los consensos que faltan (prioridad 1) o vienen a medias: regla de los anotadores, con aviso")
    ap.add_argument("--sobrescribir", action="store_true", help="reemplaza --out aunque ya exista y cambie")
    args = ap.parse_args()

    ids_test, ids_sens = documentos_de_test()
    todos = ids_test | ids_sens
    et = cargar_anotaciones()
    ajenos = sorted(set(et["doc_id"]) - todos)
    if ajenos:
        print(f"AVISO: {len(ajenos)} documentos anotados en test no están en las listas de test y no entran: "
              f"{', '.join(ajenos)}")
        et = et[et["doc_id"].isin(todos)]
    grupos = dict(tuple(et.groupby("doc_id")))

    con = cargar_consenso(Path(args.consenso))
    print(f"Consenso: {mostrar(args.consenso)} ({len(con)} filas)")
    ajenos = sorted(set(con.index) - todos)
    if ajenos:
        print(f"AVISO: {len(ajenos)} documentos del consenso no son de test y no se usan: {', '.join(ajenos)}")
        con = con.drop(ajenos)

    # Consensos obligatorios: las filas de prioridad 1 y todo documento con desacuerdo binario entre sus anotadores
    prioridad1 = set(con.index[con["prioridad"].str.strip().str.startswith("1").to_numpy()])
    desacuerdo = {d for d, g in grupos.items() if any((g[f"rel_{k}"] >= UMBRAL_REL).nunique() > 1 for k in PERFILES)}
    obligatorios = prioridad1 | desacuerdo
    tipos_validos = set(taxonomia()["tipos_hallazgo"]) | {NINGUNO}
    consenso, errores, faltantes = {}, [], {}
    for d in sorted(obligatorios | set(con.index)):
        if d not in con.index:
            faltantes[d] = "desacuerdo binario; no está en el archivo"
            continue
        estado, valores, malos = leer_consenso(con.loc[d], tipos_validos)
        errores += [f"{d}: {m}" for m in malos]
        if estado == "completa":
            consenso[d] = valores
        elif estado == "a medias":
            faltantes[d] = "a medias; falta " + ", ".join(k for k in OBLIGATORIAS if not con.loc[d, k].strip())
        elif d in obligatorios:
            faltantes[d] = ("prioridad 1" if d in prioridad1 else "desacuerdo binario") + "; sin consenso"
    if errores:
        raise SystemExit("Valores inválidos en el consenso; corríjalos:\n  " + "\n  ".join(errores))
    if faltantes:
        lista = "\n  ".join(f"{d} ({motivo})" for d, motivo in faltantes.items())
        if not args.permitir_faltantes:
            raise SystemExit(f"Faltan {len(faltantes)} consensos (prioridad 1 o filas a medias; cada uno necesita "
                             f"consenso_A, consenso_B y consenso_tipo). Llénelos o use --permitir-faltantes:"
                             f"\n  {lista}")
        print(f"AVISO: {len(faltantes)} documentos sin el consenso que necesitaban quedan con la regla de los "
              f"anotadores (--permitir-faltantes):\n  {lista}")

    # Avisos para revisar con el equipo, sin cambiar nada: nota fuera del rango de los anotadores y tipo incoherente
    rango, incoherentes = [], []
    for d, (rel_a, rel_b, tipo, _) in consenso.items():
        if d in grupos:
            for k, x in zip(PERFILES, (rel_a, rel_b)):
                lo, hi = grupos[d][f"rel_{k}"].min(), grupos[d][f"rel_{k}"].max()
                if not lo <= x <= hi:
                    rango.append(f"{d} ({k}: consenso {x:.0f}, anotadores de {lo} a {hi})")
        if (max(rel_a, rel_b) <= 2) != (tipo == NINGUNO):
            incoherentes.append(f"{d} (notas {rel_a:.0f} y {rel_b:.0f}, tipo {tipo})")
    if rango:
        print(f"AVISO: {len(rango)} notas del consenso quedan fuera del rango de los anotadores (se usan tal cual):"
              f"\n  " + "\n  ".join(rango))
    if incoherentes:
        print(f"AVISO: {len(incoherentes)} consensos con el tipo incoherente con las notas (\"ninguno\" va solo si las "
              f"dos son 1 o 2):\n  " + "\n  ".join(incoherentes))

    filas = []
    for d in sorted(set(grupos) | set(consenso)):
        if d in consenso:
            (rel_a, rel_b, tipo, areas), origen = consenso[d], "consenso"
        else:
            g = grupos[d]
            rel_a, rel_b, tipo, areas = regla_anotadores(g)
            origen = ("anotadores, faltaba el consenso" if d in faltantes else
                      "un anotador" if len(g) == 1 else "anotadores")
        filas.append({"doc_id": d, "rel_A": rel_a, "rel_B": rel_b, "tipo": tipo, "areas": areas, "origen": origen,
                      "bloque": "test_sensibles" if d in ids_sens else "test"})
    oro = pd.DataFrame(filas)
    sin_oro = sorted(todos - set(oro["doc_id"]))
    if sin_oro:
        print(f"AVISO: faltan {len(sin_oro)} documentos de test en el oro (sin anotaciones ni consenso): "
              f"{', '.join(sin_oro)}")
    print(f"\n{len(oro)} documentos de test: {(oro['bloque'] == 'test').sum()} de {len(ids_test)} de la partición test "
          f"y {(oro['bloque'] == 'test_sensibles').sum()} de {len(ids_sens)} sensibles dirigidos")
    resumen(oro)

    # El oro de test se congela antes de la evaluación única: no se reemplaza uno distinto sin pedirlo
    out = Path(args.out)
    texto = oro[COLUMNAS].to_csv(index=False, lineterminator="\n")
    if out.exists() and out.read_text(encoding="utf-8") != texto and not args.sobrescribir:
        raise SystemExit(f"\n{mostrar(out)} ya existe y cambiaría. El oro de test se congela antes de evaluar: agregue "
                         f"--sobrescribir solo si de verdad hay que reemplazarlo.")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(texto, encoding="utf-8")
    print(f"\n-> {mostrar(out)}")


if __name__ == "__main__":
    main()
