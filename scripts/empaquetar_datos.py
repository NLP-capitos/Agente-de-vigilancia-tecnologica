"""Arma datos_vigilancia.zip con los datos, las etiquetas y las predicciones del proyecto, fuera del repositorio.

El repositorio versiona el código y la muestra. Lo demás no se versiona por tamaño, por licencias o porque las etiquetas
estuvieron privadas hasta el consenso. Este zip lo junta para que un tercero reproduzca los resultados sin volver a
descargar las fuentes ni correr el LLM (README, reproducción rápida). Trae:

- los originales descargados (data/raw/, data/ics-attack.json) y lo procesado (un CSV por fuente y data/corpus.parquet);
- las muestras, las etiquetas de cada persona, los consensos y los oros. Las de Claude van en archivos aparte
  (claude*.csv, data/nivel2/*_claude.csv) y el LEEME las marca como etiquetas de un LLM;
- las predicciones de cada enfoque, los umbrales, la instantánea local, la simulación del nivel 2 y todos los reportes;
- dos archivos que se generan aquí: LEEME_DATOS.md (qué es cada parte, de dónde sale y con qué licencia, con una copia
  de DATA_LICENSES.md al final) y data/atribucion_revistas.csv (autores y licencia de cada registro de revista, porque
  CC BY y CC BY-NC-ND exigen atribución).

Quedan fuera los cachés (data/cache: embeddings de e5 que se recalculan), los modelos y binarios (models/, tools/), los
logs de la cola (predicciones/logs_corrida/, con rutas de este PC) y todo archivo de texto que traiga la carpeta personal
de quien arma el zip: se busca en el contenido y se lista.

Las rutas dentro del zip son las del repositorio: se descomprime en la raíz y todo queda donde lo espera el código.

Uso (entorno NLP, desde cualquier carpeta):
    python scripts/empaquetar_datos.py --solo-listar             # qué entra y cuánto pesa, sin crear nada
    python scripts/empaquetar_datos.py --solo-listar --estimar   # además, cuánto pesaría comprimido (lee todo)
    python scripts/empaquetar_datos.py                           # crea ../datos_vigilancia.zip, junto al repositorio
    python scripts/empaquetar_datos.py --salida D:/entrega/datos_vigilancia.zip --sin originales instantanea
"""
import argparse
import json
import re
import sys
import time
import zipfile
import zlib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
NOMBRE_ZIP = "datos_vigilancia.zip"
REPOSITORIO = "https://github.com/NLP-capitos/Agente-de-vigilancia-tecnologica"

# Lo que nunca entra, esté donde esté
CARPETAS_FUERA = {"__pycache__", ".ipynb_checkpoints", "logs_corrida"}
ARCHIVOS_FUERA = ("*.pyc", "*.parcial.jsonl", ".parar", ".env")
# Formatos binarios o ya comprimidos: no se buscan rutas en ellos, y los últimos van sin volver a comprimir
BINARIOS = {".parquet", ".npy", ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz", ".xlsx", ".pkl"}
SIN_COMPRIMIR = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz"}
# Carpetas que se revisan para decir qué quedó fuera del zip, y por qué
REVISAR_FUERA = ("data", "anotaciones", "predicciones", "umbrales", "reportes")
MOTIVOS_FUERA = {
    "data/cache": "embeddings de e5 (E3 y pasajes de ATT&CK); se recalculan solos",
    "data/vivo_18nov_umbrales_viejos": "una corrida vieja de la demo en vivo, con umbrales anteriores",
    "predicciones/logs_corrida": "logs de la cola de corridas, con rutas de este PC",
}


@dataclass
class Parte:
    """Un grupo de archivos del zip, con lo que dice de él el LEEME.

    Attributes:
        nombre: nombre corto; es el que acepta --sin.
        que_es: qué contiene, en una frase.
        origen: de qué fuente o de qué script sale.
        licencia: licencia o condición de uso.
        patrones: patrones glob relativos a la raíz del repositorio. "**/*" baja por todas las subcarpetas.
    """

    nombre: str
    que_es: str
    origen: str
    licencia: str
    patrones: tuple


PARTES = [
    Parte("originales",
          "Respuestas descargadas tal cual (HTML, XML y JSON) con su manifest.csv (URL, fecha y SHA-256); MITRE ATT&CK "
          "for ICS v19.2; nota de la instantánea original",
          "Portales de la CREG y el CNO, revistas (OAI-PMH), OpenAlex, repositorio CSAF de CISA (commit 1db4681) y MITRE, "
          "con scripts/descarga/", "La de cada fuente (DATA_LICENSES.md, sección 1)",
          ("data/raw/**/*", "data/ics-attack.json", "data/FECHA_INSTANTANEA.txt")),
    Parte("procesados",
          "Un CSV por fuente y el corpus unificado de 17.509 documentos; atribución de los registros de revistas",
          "scripts/descarga/ (CSV por fuente) y python -m vigilancia.build_corpus (corpus)",
          "La de cada fuente (DATA_LICENSES.md, sección 1)",
          ("data/creg.csv", "data/creg_cno.csv", "data/revistas.csv", "data/arxiv_ics.csv", "data/openalex.csv",
           "data/cisa.csv", "data/corpus.parquet")),
    Parte("muestras",
          "Muestra de 600 para anotar, extra de 200, lote dirigido de 108 sensibles y lotes nivelados que etiquetó Claude "
          "(entrenamiento y dev auxiliar)",
          "vigilancia.sampling, muestra_extra, muestra_sensibles y muestra_relevantes",
          "La de cada fuente (DATA_LICENSES.md, sección 2)",
          ("data/muestra*.csv", "data/muestra*.parquet", "data/muestra*.jsonl", "data/particion_relevantes.csv")),
    Parte("anotaciones",
          "Etiquetas de cada persona, consensos, oros y respaldos; las de Claude, en archivos claude*.csv (ver abajo)",
          "App de anotación (anotacion/app.py), vigilancia.oro_dev y vigilancia.oro_test",
          "Obra del equipo (DATA_LICENSES.md, sección 4)",
          ("anotaciones/**/*",)),
    Parte("predicciones",
          "Salida de cada enfoque en el formato común (JSONL), registros del LLM (*.log.jsonl), listas de documentos "
          "(ids_*.txt), oros de dev y vecinos de los ejemplos de v9",
          "vigilancia.e1_lexico, e2_tfidf, e3_semantico, setfit_base, xlmr, reranker, agente, react y fewshot",
          "Obra del equipo (DATA_LICENSES.md, sección 4)",
          ("predicciones/*",)),
    Parte("umbrales",
          "Umbrales calibrados en dev (isotónica y punto de operación)",
          "python -m vigilancia.calibracion ajustar", "Obra del equipo (DATA_LICENSES.md, sección 4)",
          ("umbrales/**/*",)),
    Parte("reportes",
          "Acuerdo entre anotadores, evaluaciones de dev, la evaluación única de test (reportes/test/) y el nivel 2",
          "vigilancia.acuerdo, evaluate, resultados, robustez, nivel2 y scripts/evaluar_test.py",
          "Obra del equipo (DATA_LICENSES.md, sección 4)",
          ("reportes/**/*",)),
    Parte("nivel2",
          "Simulación de 12 semanas (los dos recorridos y una prueba) y plantillas y etiquetas de la revisión del nivel 2",
          "vigilancia.simulacion, nivel2 y correcciones", "Obra del equipo (DATA_LICENSES.md, sección 4)",
          ("data/nivel2/**/*", "data/simulacion/**/*", "data/simulacion_agente/**/*", "data/simulacion_prueba/**/*")),
    Parte("instantanea",
          "Sitio estático local con los 17.509 documentos, que recorren ReAct y la simulación",
          "python -m vigilancia.instantanea, desde el corpus", "La de cada fuente (DATA_LICENSES.md, sección 1)",
          ("data/instantanea/**/*",)),
    Parte("demo",
          "Kit de documentos de la demo en vivo, su último estado (correos .eml incluidos) y las consultas bajo demanda",
          "vigilancia.vivo, vigilancia.consulta y scripts/demo/", "La de cada documento; obra del equipo lo demás",
          ("data/vivo_demo/**/*", "data/vivo/**/*", "data/consultas/**/*")),
]

LEEME_ETIQUETAS = """\
| Archivo | Quién lo etiquetó |
| --- | --- |
| `anotaciones/santiago.csv`, `shaiel.csv`, `wilson.csv` | Cada anotador del equipo (personas), con la guía v2 |
| `anotaciones/consenso*.csv` | Consenso de las personas en los desacuerdos. `consenso_final.csv` junta piloto, dev y test; `consenso_test_entregado.csv` es el de test tal como llegó; los `*_plantilla.csv` son las plantillas que se llenaron |
| `anotaciones/oro.csv` | Oro de test: consenso humano (`python -m vigilancia.oro_test`) |
| `predicciones/oro_dev_consenso.csv` | Oro de dev: consenso humano (`python -m vigilancia.oro_dev`) |
| `predicciones/oro_dev_santiago.csv` | Oro provisional de dev, con las etiquetas de un anotador, de antes del consenso |
| `predicciones/oro_dev180.csv` | Oro provisional de dev: 140 documentos con etiqueta humana y 40 de Claude |
| `predicciones/oro_dev_llm.csv` | **Claude (LLM)**: dev auxiliar, 155 documentos fuera de la muestra |
| `anotaciones/claude.csv` | **Claude (LLM)**: muestra extra de 200, pedida por el profesor |
| `anotaciones/claude_dev.csv` | **Claude (LLM)**: 40 de dev sin etiqueta humana; solo entran al oro provisional `oro_dev180.csv` |
| `anotaciones/claude_test.csv` | **Claude (LLM)**: control en 280 de test; no entra al oro |
| `anotaciones/claude_relevantes.csv`, `claude_relevantes2.csv` | **Claude (LLM)**: lotes nivelados, para entrenar líneas base y para el dev auxiliar |
| `anotaciones/claude_sensibles.csv` | **Claude (LLM)**: el perfil que Claude esperaba en los 108 sensibles dirigidos, que él eligió; una persona los anotó sin verlo |
| `data/nivel2/*_claude.csv` | **Claude (LLM)**: revisión del nivel 2, autorizada el 20 nov 2026 |
| `data/vivo_demo/esperado.csv` | **Claude (LLM)**: lo que se espera en la demo; no es oro |
| `anotaciones/respaldo_2026-11-07/` | Respaldos: las notas del piloto con la guía v1 (`shaiel.csv` y `wilson.csv`, con las que se calculó `reportes/acuerdo_piloto.md`) y copias del consenso y del oro de test del 19 al 21 nov |
| `anotaciones/asignacion*.csv` | Qué documento anota cada persona (no son etiquetas) |

Las etiquetas de un LLM se reportan siempre como tales, nunca como humanas.
"""

LEEME_NOTAS = """\
- arXiv no tiene copia cruda: se bajó por su API directo a `data/arxiv_ics.csv`.
- Los textos de la CREG y el CNO son extracciones del HTML de sus portales; no reemplazan la edición oficial.
- Los registros de DYNA (CC BY-NC-ND 4.0) van sin modificar y solo se pueden compartir sin fines comerciales. La autoría
  y la licencia de cada registro de revista están en `data/atribucion_revistas.csv`.
- [VERIFICAR] 8 registros de Energética declaran "derechos de autor" en vez de una licencia abierta. Están en
  `data/revistas.csv`, `data/corpus.parquet` y `data/raw/rev_energetica/`, no en las muestras.
- `data/ics-attack.json` es MITRE ATT&CK for ICS v19.2. Su aviso de copyright y su licencia están al final de este
  archivo (copia de DATA_LICENSES.md, sección 3) y deben acompañar cualquier copia.
- `data/FECHA_INSTANTANEA.txt` es la nota de la instantánea original (5 y 6 oct 2026). La CREG se volvió a bajar el
  14 oct (ver `scripts/descarga/README.md` en el repositorio).
"""


def mb(n):
    """Da un tamaño en MB (1024²) con coma decimal, como en el resto del proyecto.

    Args:
        n: tamaño en bytes.

    Returns:
        El tamaño como texto, por ejemplo "1.234,5".
    """
    return f"{n / 1024 ** 2:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def miles(n):
    """Da un número entero con punto de miles.

    Args:
        n: el número.

    Returns:
        El número como texto, por ejemplo "19.543".
    """
    return f"{n:,}".replace(",", ".")


def patron_ruta(ruta):
    """Expresión que encuentra una ruta del PC dentro de un archivo, en las formas en que suele quedar escrita.

    En Windows cubre C:\\Users\\x, C:/Users/x, C:\\\\Users\\\\x (escapada en JSON) y /c/Users/x (Git Bash), sin
    distinguir mayúsculas. La ruta debe terminar ahí: C:\\Users\\ana no encuentra C:\\Users\\anabel.

    Args:
        ruta: carpeta que se busca (la personal o la del repositorio).

    Returns:
        Expresión regular compilada sobre bytes.
    """
    sep = rb"(?:\\\\|\\|/)"
    fin = rb"(?![\w.-])"
    cuerpo = sep.join(re.escape(p.encode("utf-8")) for p in ruta.parts[1:])
    if ruta.drive:
        u = re.escape(ruta.drive.rstrip(":").encode())
        return re.compile(rb"(?i)(?:" + u + rb":" + sep + rb"|/" + u + rb"/)" + cuerpo + fin)
    return re.compile(re.escape(str(ruta).encode("utf-8")) + fin)


def regla_fuera(rel):
    """Dice si un archivo queda fuera por regla (cachés, logs de la cola, parciales), sin mirar su contenido.

    Args:
        rel: ruta relativa a la raíz del repositorio.

    Returns:
        El motivo, o None si el archivo puede entrar.
    """
    if CARPETAS_FUERA & set(rel.parts[:-1]):
        return "carpeta excluida (" + ", ".join(sorted(CARPETAS_FUERA & set(rel.parts[:-1]))) + ")"
    if any(rel.match(p) for p in ARCHIVOS_FUERA):
        return "archivo temporal o personal"
    return None


def revisar_contenido(ruta, datos, personal, repo):
    """Busca en el contenido de un archivo de texto la carpeta personal y la ruta del repositorio.

    En los .eml se quitan antes los saltos de línea blandos de quoted-printable, que parten las rutas largas.

    Args:
        ruta: archivo que se revisa (solo se mira su extensión).
        datos: su contenido, o None si es binario y no se revisa.
        personal: expresión de la carpeta personal (patron_ruta).
        repo: expresión de la ruta del repositorio.

    Returns:
        Una tupla (trae_carpeta_personal, trae_ruta_del_repositorio). Los binarios dan (False, False).
    """
    if datos is None:
        return False, False
    if ruta.suffix.lower() == ".eml":
        datos = re.sub(rb"=\r?\n", b"", datos)
    return bool(personal.search(datos)), bool(repo.search(datos))


def recolectar(partes, estimar=False):
    """Junta los archivos de cada parte y separa los que no deben entrar. Lee cada archivo una sola vez.

    Args:
        partes: lista de Parte, en orden. Si un archivo cae en dos partes, se queda en la primera.
        estimar: si es True, también mide cuánto ocuparía comprimido cada archivo que entra.

    Returns:
        Una tupla (archivos, fuera, con_repo, comprimido): archivos es un dict nombre de parte -> lista de rutas
        relativas; fuera, una lista de (ruta relativa, motivo); con_repo, las rutas que entran pero traen la ruta del
        repositorio; comprimido, un dict ruta relativa -> bytes comprimidos (vacío sin estimar).
    """
    personal, repo = patron_ruta(Path.home()), patron_ruta(RAIZ)
    vistos, archivos, fuera, con_repo, comprimido = set(), {}, [], [], {}
    for parte in partes:
        lista = []
        for patron in parte.patrones:
            for ruta in sorted(RAIZ.glob(patron)):
                rel = ruta.relative_to(RAIZ)
                if not ruta.is_file() or rel in vistos:
                    continue
                vistos.add(rel)
                motivo, datos = regla_fuera(rel), None
                if motivo is None:
                    datos = None if ruta.suffix.lower() in BINARIOS else ruta.read_bytes()
                    tiene_personal, tiene_repo = revisar_contenido(ruta, datos, personal, repo)
                    if tiene_personal:
                        motivo = "trae la carpeta personal de quien arma el zip"
                    elif tiene_repo:
                        con_repo.append(rel)
                if motivo:
                    fuera.append((rel, motivo))
                    continue
                lista.append(rel)
                if estimar:
                    comprimido[rel] = tamano_comprimido(ruta, datos)
        archivos[parte.nombre] = lista
    return archivos, fuera, con_repo, comprimido


def no_incluidos(incluidos):
    """Lista lo que hay en las carpetas de datos y no entra en ninguna parte, con su tamaño.

    Args:
        incluidos: conjunto de rutas relativas que sí entran.

    Returns:
        Lista de (ruta relativa como texto, bytes, motivo conocido o "").
    """
    salida = []
    for carpeta in REVISAR_FUERA:
        base = RAIZ / carpeta
        if not base.is_dir():
            continue
        for hijo in sorted(base.iterdir()):
            rel = hijo.relative_to(RAIZ)
            if hijo.is_file():
                if rel not in incluidos and regla_fuera(rel) is None:
                    salida.append((rel.as_posix(), hijo.stat().st_size, MOTIVOS_FUERA.get(rel.as_posix(), "")))
                continue
            todos = [p for p in hijo.rglob("*") if p.is_file()]
            if todos and not any(p.relative_to(RAIZ) in incluidos for p in todos):
                salida.append((rel.as_posix() + "/", sum(p.stat().st_size for p in todos),
                               MOTIVOS_FUERA.get(rel.as_posix(), "")))
    return salida


def atribucion_revistas():
    """Arma la tabla de atribución de los registros de revistas del corpus.

    Returns:
        CSV en UTF-8 con doc_id, revista, autores, titulo, anio, url y licencia de cada registro de revista. Vacío si
        no está data/corpus.parquet.
    """
    import pandas as pd    # solo hace falta para esto

    corpus = RAIZ / "data" / "corpus.parquet"
    if not corpus.exists():
        return b""
    c = pd.read_parquet(corpus, columns=["doc_id", "fuente", "titulo", "anio", "url", "licencia", "metadatos"])
    r = c[c["fuente"] == "revistas"].copy()
    meta = r["metadatos"].map(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    r["revista"] = meta.map(lambda m: m.get("revista", ""))
    r["autores"] = meta.map(lambda m: "; ".join(m.get("autores") or []))
    return r[["doc_id", "revista", "autores", "titulo", "anio", "url", "licencia"]].to_csv(index=False).encode("utf-8")


def leeme(resumen, fuera, faltan, n_repo, fecha):
    """Escribe LEEME_DATOS.md: qué trae el zip, quién puso cada etiqueta, qué quedó fuera y las licencias.

    Args:
        resumen: lista de (Parte, número de archivos, bytes) de lo que entra.
        fuera: lista de (ruta relativa, motivo) de los archivos que se dejaron fuera al revisarlos.
        faltan: lo que no entra en ninguna parte (salida de no_incluidos, sin lo que ya está en fuera).
        n_repo: cuántos archivos de los que entran traen la ruta local del repositorio.
        fecha: fecha del zip, como texto.

    Returns:
        El LEEME en Markdown.
    """
    filas = "\n".join(f"| {p.nombre} | {p.que_es} | {p.origen} | {p.licencia} | {miles(n)} | {mb(b)} MB |"
                      for p, n, b in resumen)
    personales = [r for r, m in fuera if m.startswith("trae la carpeta personal")]
    quedan = [f"- `{r}` ({mb(b)} MB): {m or 'no se usa para reproducir los resultados'}." for r, b, m in faltan]
    quedan += ["- `models/` y `tools/`: pesos de Qwen y binarios de llama.cpp; se bajan de sus fuentes oficiales "
               "(README)."]
    quedan += [f"- `{r.as_posix()}`: trae la carpeta personal de quien armó el zip." for r in personales]
    licencias = (RAIZ / "DATA_LICENSES.md").read_text(encoding="utf-8")
    licencias = re.sub(r"\A# [^\n]*\n+", "", licencias)            # sin su título: ya va el de esta sección
    licencias = re.sub(r"^#", "##", licencias, flags=re.M)         # baja un nivel los demás títulos
    return f"""# Datos del agente de vigilancia tecnológica (ISIS-4221, Uniandes, 2026-2)

Shaiel Mateo Jiménez Posada, Santiago Gomez Ordoñez y Wilson Andres Benavides Castro. Profesores: Rubén Francisco
Manrique y Sandra Rueda. Zip armado el {fecha} con `scripts/empaquetar_datos.py`.

Código: {REPOSITORIO}

## Cómo usarlo

Descomprima el zip en la raíz del repositorio: `data/`, `anotaciones/`, `predicciones/`, `umbrales/` y `reportes/` quedan
donde las espera el código. Con eso se rehacen las tablas y figuras sin GPU ni LLM: los notebooks en orden,
`python -m vigilancia.resultados` y `python scripts/evaluar_test.py --out reportes/test_repro` (README del repositorio,
reproducción rápida). Test se evaluó una sola vez, el 22 nov 2026; esos comandos recalculan las mismas cifras sin
ajustar nada.

## Qué trae

| Parte | Qué es | De dónde sale | Licencia | Archivos | Tamaño |
| --- | --- | --- | --- | --- | --- |
{filas}

La parte "procesados" incluye `data/atribucion_revistas.csv`, que se genera al armar el zip desde `data/corpus.parquet`.

## Quién puso cada etiqueta

{LEEME_ETIQUETAS}
## Notas sobre las fuentes

{LEEME_NOTAS}- {miles(n_repo)} archivos, sobre todo los correos `.eml` de la simulación y de la demo (en el comando de corrección),
  traen la ruta local del repositorio en el PC donde se corrió. No es una ruta personal.

## Qué no trae

{chr(10).join(quedan)}

---

# Licencias de los datos (copia de DATA_LICENSES.md del repositorio)

{licencias}"""


def tamano_comprimido(ruta, datos=None):
    """Estima cuánto ocupa un archivo dentro del zip, comprimiéndolo en memoria como lo haría zipfile.

    Args:
        ruta: archivo que se mide.
        datos: su contenido, si ya se leyó; si no, se lee aquí.

    Returns:
        Bytes comprimidos (deflate, nivel 6), o el tamaño original si el formato ya viene comprimido.
    """
    if ruta.suffix.lower() in SIN_COMPRIMIR:
        return ruta.stat().st_size
    if datos is None:
        datos = ruta.read_bytes()
    c = zlib.compressobj(6, zlib.DEFLATED, -15)
    return len(c.compress(datos)) + len(c.flush())


def crear_zip(salida, archivos, virtuales):
    """Escribe el zip.

    Args:
        salida: ruta del zip.
        archivos: lista de rutas relativas a la raíz del repositorio.
        virtuales: dict ruta dentro del zip -> bytes, para lo que se genera aquí.
    """
    with zipfile.ZipFile(salida, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for nombre, datos in virtuales.items():
            z.writestr(nombre, datos)
        for i, rel in enumerate(archivos, 1):
            modo = zipfile.ZIP_STORED if rel.suffix.lower() in SIN_COMPRIMIR else zipfile.ZIP_DEFLATED
            z.write(RAIZ / rel, rel.as_posix(), compress_type=modo)
            if i % 5000 == 0:
                print(f"  {miles(i)} de {miles(len(archivos))} archivos", flush=True)


def main():
    """Lista o arma el zip según los argumentos (ver la docstring del módulo).

    Raises:
        SystemExit: si la salida queda dentro del repositorio, si el zip ya existe sin --sobrescribir o si --sin nombra
            una parte que no existe.
    """
    ap = argparse.ArgumentParser(description="Arma datos_vigilancia.zip fuera del repositorio.")
    ap.add_argument("--salida", default=str(RAIZ.parent / NOMBRE_ZIP),
                    help=f"ruta del zip (por defecto, {NOMBRE_ZIP} en la carpeta que contiene el repositorio)")
    ap.add_argument("--solo-listar", action="store_true", help="muestra qué entra y cuánto pesa, sin crear nada")
    ap.add_argument("--estimar", action="store_true", help="estima el tamaño comprimido (lee y comprime todo en memoria)")
    ap.add_argument("--sin", nargs="+", default=[], metavar="PARTE", help="partes que no entran, por nombre")
    ap.add_argument("--leeme", help="guarda además el LEEME en esta ruta, para revisarlo")
    ap.add_argument("--sobrescribir", action="store_true", help="reemplaza un zip que ya existe")
    args = ap.parse_args()

    nombres = [p.nombre for p in PARTES]
    if set(args.sin) - set(nombres):
        sys.exit(f"Partes que no existen: {sorted(set(args.sin) - set(nombres))}. Las partes son: {', '.join(nombres)}")
    salida = Path(args.salida).resolve()
    if salida == RAIZ or RAIZ in salida.parents:
        sys.exit(f"El zip debe quedar fuera del repositorio (no se versiona y pesa mucho): {salida}")
    if not args.solo_listar and salida.exists() and not args.sobrescribir:
        sys.exit(f"Ya existe {salida}. Use --sobrescribir para reemplazarlo.")

    t0 = time.time()
    partes = [p for p in PARTES if p.nombre not in args.sin]
    print(f"Revisando archivos (y su contenido, para no llevar rutas personales) en {RAIZ} ...", flush=True)
    archivos, fuera, con_repo, comprimido = recolectar(partes, args.estimar)
    incluidos = {r for lista in archivos.values() for r in lista}
    virtuales = {"data/atribucion_revistas.csv": atribucion_revistas()} if "procesados" not in args.sin else {}

    print(f"\nZip: {salida}" + ("  (no se crea: --solo-listar)" if args.solo_listar else ""))
    encabezado = f"{'parte':<13}{'archivos':>10}{'tamaño (MB)':>14}"
    print(encabezado + (f"{'comprimido (MB, estimado)':>28}" if args.estimar else ""))
    resumen, total_n, total_b, total_c = [], 0, 0, 0
    for parte in partes:
        lista = archivos[parte.nombre]
        n, b = len(lista), sum((RAIZ / r).stat().st_size for r in lista)
        if parte.nombre == "procesados":
            n, b = n + len(virtuales), b + sum(len(v) for v in virtuales.values())
        linea = f"{parte.nombre:<13}{miles(n):>10}{mb(b):>14}"
        if args.estimar:   # cada entrada del zip suma además sus encabezados: ~76 bytes más dos veces el nombre
            c = sum(comprimido[r] + 76 + 2 * len(r.as_posix().encode()) for r in lista)
            if parte.nombre == "procesados":
                c += sum(len(zlib.compress(v, 6)) for v in virtuales.values())
            total_c += c
            linea += f"{mb(c):>28}"
        print(linea, flush=True)
        resumen.append((parte, n, b))
        total_n, total_b = total_n + n, total_b + b
    print(f"{'TOTAL':<13}{miles(total_n):>10}{mb(total_b):>14}" + (f"{mb(total_c):>28}" if args.estimar else ""))

    # Desglose de las carpetas grandes de los originales, para decidir qué llevar
    raw = [r for r in archivos.get("originales", []) if r.parts[:2] == ("data", "raw")]
    if raw:
        por_fuente = {}
        for r in raw:
            por_fuente[r.parts[2]] = por_fuente.get(r.parts[2], 0) + (RAIZ / r).stat().st_size
        print("\ndata/raw por fuente (MB): " + ", ".join(f"{k} {mb(v)}" for k, v in
                                                        sorted(por_fuente.items(), key=lambda x: -x[1])))

    personales = [(r, m) for r, m in fuera if m.startswith("trae la carpeta personal")]
    print(f"\nFuera por traer la carpeta personal ({Path.home()}): {len(personales)}")
    for r, _ in personales:
        print(f"  {r.as_posix()}")
    reglas = [(r, m) for r, m in fuera if not m.startswith("trae la carpeta personal")]
    print(f"Fuera por regla (cachés, logs de la cola, parciales): {len(reglas)} archivos")
    if con_repo:
        carpetas = {}
        for r in con_repo:
            carpetas[r.parent.as_posix()] = carpetas.get(r.parent.as_posix(), 0) + 1
        print(f"Entran, pero traen la ruta local del repositorio ({RAIZ}; no es personal): {len(con_repo)} archivos, en "
              + ", ".join(f"{k} ({v})" for k, v in sorted(carpetas.items())))
    revisados = {r.as_posix() for r, _ in fuera}     # esos ya salieron arriba, con su motivo
    faltan = [x for x in no_incluidos(incluidos) if x[0] not in revisados]
    print("No entran (no están en ninguna parte):")
    for r, b, m in faltan:
        print(f"  {r:<45} {mb(b):>10} MB  {m}")

    texto = leeme(resumen, fuera, faltan, len(con_repo), date.today().isoformat()).encode("utf-8")
    if args.leeme:
        Path(args.leeme).write_bytes(texto)
        print(f"\nLEEME guardado en {args.leeme}")
    print(f"\nListo en {time.time() - t0:.0f} s.")
    if args.solo_listar:
        return

    print(f"\nCreando {salida} ...", flush=True)
    salida.parent.mkdir(parents=True, exist_ok=True)
    crear_zip(salida, sorted(incluidos), {"LEEME_DATOS.md": texto, **virtuales})
    with zipfile.ZipFile(salida) as z:
        n = len(z.namelist())
    print(f"Zip creado: {salida} ({mb(salida.stat().st_size)} MB, {miles(n)} archivos), en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
