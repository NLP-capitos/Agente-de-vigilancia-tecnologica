"""Unifica las seis fuentes en data/corpus.parquet con el esquema de docs/esquema_corpus.md.

Entradas (en data/, generadas por scripts/descarga/):
  creg.csv (CREG 2015–2026; si no existe, las filas creg de creg_cno.csv), creg_cno.csv (acuerdos CNO),
  revistas.csv, arxiv_ics.csv, openalex.csv, cisa.csv
Uso:  python -m vigilancia.build_corpus [--data data] [--out data/corpus.parquet]
"""
import argparse
import json
import re
from pathlib import Path

import ftfy
import pandas as pd
import pyarrow as pa

from vigilancia.e1_lexico import normalizar

COLUMNAS = ["doc_id", "fuente", "estrato", "idioma", "fecha", "anio", "titulo", "resumen", "texto", "n_palabras",
            "url", "licencia", "sha256", "etiqueta_debil", "metadatos"]
ESQUEMA = pa.schema([
    ("doc_id", pa.string()), ("fuente", pa.dictionary(pa.int8(), pa.string())),
    ("estrato", pa.dictionary(pa.int8(), pa.string())), ("idioma", pa.dictionary(pa.int8(), pa.string())),
    ("fecha", pa.date32()), ("anio", pa.int16()), ("titulo", pa.string()), ("resumen", pa.string()),
    ("texto", pa.string()), ("n_palabras", pa.int32()), ("url", pa.string()), ("licencia", pa.string()),
    ("sha256", pa.string()), ("etiqueta_debil", pa.int8()), ("metadatos", pa.string())])

LIC_NORMATIVA = "Acto oficial (Ley 23 de 1982, art. 41)"
GAS = re.compile(r"\bgas\b|gas natural|\bglp\b|gas licuado|gasoducto|gases combustibles|distribuidora de gas")
ELEC = re.compile(r"energia electrica|electric|\bstn\b|\bstr\b|\bsdl\b|generacion|comercializ\w* de energia|"
                  r"cargo por confiabilidad")
# Léxico eléctrico de la limpieza original del corpus: etiqueta débil de revistas por palabras clave
ELEC_REV = re.compile(r"energia electrica|sistemas? electricos?|redes? electricas?|electric power|power system|"
                      r"power grid|smart grid|scada|subestaci|substation|transmision de energia|distribucion de energia|"
                      r"fotovolt|photovolt|eolic|wind turbine|microred|microgrid|generacion distribuida|"
                      r"calidad de la energia|power quality|ciberseguridad|cybersecurity")
NOMBRE_CREG = re.compile(r"(comision de )?regulacion de energia y gas|creg")
STOP_ES = {"de", "la", "el", "en", "y", "los", "las", "del", "que", "por", "para", "con", "una", "se"}
STOP_EN = {"the", "of", "and", "in", "to", "for", "with", "on", "is", "are", "this", "that", "by"}
EPIGRAFE = re.compile(r"((?:Por (?:la|el|medio de la|medio del) cual)\b[^.]{0,300})")
ASUNTO = re.compile(r"(?:ASUNTO|Asunto)\s*:?\s*([^.]{5,300})")


def limpio(s):
    """Arregla la codificación con ftfy y deja un solo espacio entre palabras.

    Args:
        s: valor de una celda del CSV.

    Returns:
        str: el texto limpio, o "" si no es texto o está vacío.
    """
    return " ".join(ftfy.fix_text(str(s)).split()) if isinstance(s, str) and s.strip() else ""


def entero(s):
    """Convierte a entero un valor del CSV: '2026.0' -> 2026; '' -> None.

    Args:
        s: texto o número que representa un entero.

    Returns:
        int | None: el entero, o None si no se puede convertir.
    """
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return None


def idioma_texto(s):
    """'es' o 'en' según las palabras vacías más frecuentes (para trabajos sin idioma en los metadatos).

    Args:
        s: título y resumen del trabajo.

    Returns:
        str: 'es' si hay más palabras vacías del español que del inglés; si no (o si empatan), 'en'.
    """
    p = normalizar(s).split()
    return "es" if sum(w in STOP_ES for w in p) > sum(w in STOP_EN for w in p) else "en"


ENCABEZADO_CREG = re.compile(r"COMISI[ÓO]N DE REGULACI[ÓO]N DE ENERG[ÍI]A Y GAS(?:\s*-\s*CREG)?\s*(?:Bogot[áa],? D\.? ?C\.?,?)?\s*")


def primera_frase(texto, max_chars=300):
    """Asunto de una circular (no tiene epígrafe): la primera frase después del encabezado de la CREG.

    Args:
        texto: texto completo del acto.
        max_chars: largo máximo de la frase; si se pasa, se corta en la última palabra completa y se agrega "…".

    Returns:
        str: la frase, o "" si el encabezado de la CREG no aparece en los primeros 1.500 caracteres.
    """
    m = ENCABEZADO_CREG.search(texto[:1500])
    if not m:
        return ""
    cuerpo = texto[m.end():m.end() + max_chars + 200]
    frase = re.split(r"(?<=[a-záéíóúñ)])\.\s", cuerpo, maxsplit=1)[0]
    return frase[:max_chars].rsplit(" ", 1)[0] + "…" if len(frase) > max_chars else frase


def num(s):
    """Número de acto legible y estable: '0229' -> '0229', '101 100' -> '101-100', '2221.0' -> '2221'.

    Args:
        s: número del acto tal como viene en el CSV (puede ser None o vacío).

    Returns:
        str: el número sin ".0" final y con guiones en vez de espacios.
    """
    s = str(s or "").strip()
    s = re.sub(r"\.0$", "", s)
    return re.sub(r"\s+", "-", s)


def meta(**campos):
    """Texto JSON de la columna `metadatos`, sin los campos vacíos.

    Args:
        **campos: campos del documento; se omiten los que valen "", None o [].

    Returns:
        str: el JSON, con tildes y eñes tal cual (ensure_ascii=False).
    """
    return json.dumps({k: v for k, v in campos.items() if v not in ("", None, [])}, ensure_ascii=False)


def lista(s):
    """Parte un campo de varios valores separados por "|" ('a | b' -> ['a', 'b']).

    Args:
        s: el campo del CSV (puede ser None o vacío).

    Returns:
        list[str]: los valores sin espacios a los lados y sin los vacíos.
    """
    return [x.strip() for x in str(s or "").split("|") if x.strip()]


def leer(ruta):
    """Lee un CSV de la descarga con todas las columnas como texto.

    Args:
        ruta: ruta del CSV.

    Returns:
        pd.DataFrame: las filas del CSV; las celdas vacías quedan como "" y no como NaN.
    """
    return pd.read_csv(ruta, dtype=str, keep_default_na=False)


# ---------------------------------------------------------------------------------------------- normativa
def creg(data):
    """Filas del corpus para las resoluciones y circulares de la CREG.

    El título lleva el número del acto y su epígrafe (o el asunto o, en las circulares, la primera frase). En los
    metadatos queda si el encabezado habla de gas (`menciona_gas`) y si habla de gas y no de electricidad (`solo_gas`).

    Args:
        data: carpeta con los CSV; usa creg.csv o, si no existe, las filas creg de creg_cno.csv.

    Returns:
        list[dict]: una fila por acto con texto, con las columnas del corpus menos `n_palabras`.
    """
    ruta = data / "creg.csv"
    d = leer(ruta) if ruta.exists() else leer(data / "creg_cno.csv").query("fuente == 'creg'")
    d = d[d["tipo_acto"].isin(["resolucion", "circular"])]
    filas = []
    for r in d.itertuples(index=False):
        texto = limpio(r.texto)
        if not texto:
            continue
        anio, numero = entero(r.anio), num(r.numero)
        m = EPIGRAFE.search(texto) or ASUNTO.search(texto)
        epigrafe = m.group(1).strip() if m else primera_frase(texto)
        nombre = {"resolucion": "Resolución", "circular": "Circular"}[r.tipo_acto]
        cabeza = NOMBRE_CREG.sub(" ", normalizar(texto[:1500]))   # "Energía y Gas" está en todo encabezado
        filas.append(dict(
            doc_id=f"creg:{r.tipo_acto}-{numero}-{anio}", fuente="creg", estrato="normativa", idioma="es",
            fecha=r.fecha, anio=anio, titulo=f"{nombre} CREG {numero.replace('-', ' ')} de {anio}" +
            (f". {epigrafe}" if epigrafe else ""), resumen=epigrafe, texto=texto, url=r.url,
            licencia=LIC_NORMATIVA, sha256=r.sha256, etiqueta_debil=None,
            metadatos=meta(entidad="CREG", tipo_acto=r.tipo_acto, numero=numero, archivo_raw=r.archivo,
                           menciona_gas=bool(GAS.search(cabeza)),
                           solo_gas=bool(GAS.search(cabeza)) and not ELEC.search(cabeza))))
    return filas


def cno(data):
    """Filas del corpus para los acuerdos del CNO.

    El resumen es la parte "Por el cual…" del título. Si el acuerdo no trae número, el doc_id usa los primeros 8
    caracteres de su sha256.

    Args:
        data: carpeta con creg_cno.csv.

    Returns:
        list[dict]: una fila por acuerdo con texto, con las columnas del corpus menos `n_palabras`.
    """
    d = leer(data / "creg_cno.csv").query("fuente == 'cno' and tipo_acto == 'acuerdo'")
    filas = []
    for r in d.itertuples(index=False):
        texto = limpio(r.texto)
        if not texto:
            continue
        titulo = limpio(r.titulo.split(" | ")[0])
        numero = num(r.numero) or r.sha256[:8]
        m = re.search(r"(Por (?:el|la) cual.*)$", titulo)
        filas.append(dict(
            doc_id=f"cno:acuerdo-{numero}", fuente="cno", estrato="normativa", idioma="es", fecha=r.fecha,
            anio=entero(r.anio), titulo=titulo, resumen=m.group(1) if m else "", texto=texto, url=r.url,
            licencia=LIC_NORMATIVA, sha256=r.sha256, etiqueta_debil=None,
            metadatos=meta(entidad="CNO", tipo_acto="acuerdo", numero=numero, archivo_raw=r.archivo)))
    return filas


# ---------------------------------------------------------------------------------------------- literatura
REVISTA_SLUG = {"dyna": "dyna", "ingenieria e investigacion": "ingeinv", "energetica": "energetica"}


def licencia_revista(s):
    """Nombre corto de la licencia de un artículo de revista.

    Args:
        s: columna `licencia` de revistas.csv (los dc:rights del registro OAI-PMH, unidos con "|").

    Returns:
        str: "CC BY-NC-ND 4.0" o "CC BY 4.0" si se reconoce; si no, el último valor del campo, limpio.
    """
    s = s.lower()
    if "by-nc-nd" in s:
        return "CC BY-NC-ND 4.0"
    if "licenses/by/" in s or "by/4.0" in s:
        return "CC BY 4.0"
    return limpio(s.split("|")[-1])


def revistas(data):
    """Filas del corpus para los artículos de las revistas colombianas.

    Se descartan los artículos sin resumen. Si hay resumen en español, el documento queda en español; si no, en
    inglés. El texto es el resumen. La etiqueta débil es 1 si las palabras clave tienen léxico eléctrico (ELEC_REV).

    Args:
        data: carpeta con revistas.csv.

    Returns:
        list[dict]: una fila por artículo con resumen, con las columnas del corpus menos `n_palabras`.
    """
    d = leer(data / "revistas.csv")
    filas = []
    for r in d.itertuples(index=False):
        res_es, res_en = limpio(r.resumen_es), limpio(r.resumen_en)
        if not (res_es or res_en):
            continue
        es = bool(res_es)
        tit_es, tit_en = limpio(r.titulo), limpio(r.titulo_en)
        titulo = tit_es if es or not tit_en else tit_en
        resumen = res_es if es else res_en
        revista = limpio(r.revista)
        kw = lista(limpio(r.palabras_clave))
        filas.append(dict(
            doc_id=f"revistas:{REVISTA_SLUG.get(normalizar(revista), normalizar(revista))}-{r.oai_id.split('/')[-1]}",
            fuente="revistas", estrato="revistas", idioma="es" if es else "en", fecha=r.fecha, anio=entero(r.anio),
            titulo=titulo, resumen=resumen, texto=resumen, url=r.url, licencia=licencia_revista(r.licencia),
            sha256="", etiqueta_debil=int(bool(ELEC_REV.search(normalizar(" ".join(kw))))),
            metadatos=meta(revista=revista, oai_id=r.oai_id, palabras_clave=kw, autores=lista(limpio(r.autores)),
                           titulo_en=tit_en if es else "", resumen_en=res_en if es else "", idioma_oai=r.idioma,
                           sha256_lote=r.sha256_lote)))
    return filas


def arxiv(data):
    """Filas del corpus para los artículos de arXiv (texto = resumen; etiqueta débil de la descarga).

    Args:
        data: carpeta con arxiv_ics.csv.

    Returns:
        list[dict]: una fila por artículo con resumen, con las columnas del corpus menos `n_palabras`.
    """
    d = leer(data / "arxiv_ics.csv")
    return [dict(
        doc_id=f"arxiv:{r.id}", fuente="arxiv", estrato="arxiv", idioma="en", fecha=r.published,
        anio=entero(r.published[:4]), titulo=limpio(r.title), resumen=limpio(r.abstract), texto=limpio(r.abstract),
        url=f"https://arxiv.org/abs/{r.id}", licencia="CC0 (metadatos de arXiv)", sha256="",
        etiqueta_debil=entero(r.weak_label),
        metadatos=meta(primary_category=r.primary_category, categories=lista(r.categories),
                       sample_group=r.sample_group, n_authors=entero(r.n_authors)))
        for r in d.itertuples(index=False) if limpio(r.abstract)]


def openalex(data):
    """Filas del corpus para los trabajos de OpenAlex (texto = resumen; etiqueta débil de la descarga).

    Si un trabajo no trae idioma, se adivina con idioma_texto. Solo quedan los que tienen resumen y están en
    español o inglés.

    Args:
        data: carpeta con openalex.csv.

    Returns:
        list[dict]: una fila por trabajo, con las columnas del corpus menos `n_palabras`.
    """
    d = leer(data / "openalex.csv")
    d["idioma"] = [i or idioma_texto(f"{t} {r}") for i, t, r in zip(d["idioma"], d["titulo"], d["resumen"])]
    return [dict(
        doc_id=f"openalex:{r.id}", fuente="openalex", estrato="openalex", idioma=r.idioma, fecha=r.fecha, anio=entero(r.anio),
        titulo=limpio(r.titulo), resumen=limpio(r.resumen), texto=limpio(r.resumen), url=r.url,
        licencia="CC0 (OpenAlex)", sha256="", etiqueta_debil=entero(r.weak_label),
        metadatos=meta(grupo=r.grupo, tema=r.tema, subcampo=r.subcampo, campo=r.campo,
                       instituciones_co=lista(r.instituciones_co), paises=lista(r.paises), tipo=r.tipo, doi=r.doi,
                       cited_by_count=entero(r.cited_by_count), licencia_oa=r.licencia_oa))
        for r in d.itertuples(index=False) if limpio(r.resumen) and r.idioma in ("es", "en")]


SOLO_IDENTIFICADORES = re.compile(r"\bCVE-\d{4}-\d+\b|\bCVSS\b|v\d(?:\.\d)?|base score|[\d.]+|AV:\S+")


def cisa(data):
    """Filas del corpus para los avisos ICS de CISA.

    Se descartan los avisos cuyo texto es solo el puntaje CVSS o los CVE (menos de 8 palabras sin ellos). La
    etiqueta débil es 1 si el aviso lista el sector "Energy".

    Args:
        data: carpeta con cisa.csv.

    Returns:
        list[dict]: una fila por aviso, con las columnas del corpus menos `n_palabras`.
    """
    d = leer(data / "cisa.csv")
    filas = []
    for r in d.itertuples(index=False):
        texto = limpio(r.texto)
        # Se descartan avisos cuyo texto es solo el puntaje CVSS o el identificador CVE
        if len(SOLO_IDENTIFICADORES.sub(" ", texto).split()) < 8:
            continue
        sectores = lista(r.sectors)
        filas.append(dict(
            doc_id=f"cisa:{r.id.lower()}", fuente="cisa", estrato="cisa", idioma="en", fecha=r.fecha,
            anio=entero(r.anio), titulo=limpio(r.titulo), resumen=limpio(r.resumen), texto=texto, url=r.url,
            licencia="Obra del gobierno de EE. UU. (TLP:WHITE)", sha256="",
            etiqueta_debil=int("Energy" in sectores),
            metadatos=meta(sectors=sectores, countries=lista(r.countries), vendors=lista(r.vendors),
                           cvss_max=float(r.cvss_max) if r.cvss_max else None, cvss_version=r.cvss_version,
                           cwes=lista(r.cwes), cves=lista(r.cves), archivo_raw=r.archivo,
                           commit_csaf="1db46812c0ed0576c4f258184ef584760a753a4e")))
    return filas


FUENTES = {"creg": creg, "cno": cno, "revistas": revistas, "arxiv": arxiv, "openalex": openalex, "cisa": cisa}


def construir(data):
    """Junta las seis fuentes en una tabla y quita duplicados.

    Quita los duplicados por doc_id y por URL y, en la normativa (la única que trae el hash de su propio archivo),
    también por sha256. Después convierte las fechas, completa el año desde la fecha y cuenta las palabras.

    Args:
        data: carpeta con los CSV de la descarga.

    Returns:
        pd.DataFrame: el corpus con las columnas de COLUMNAS, ordenado por fuente y doc_id.
    """
    partes = []
    for nombre, f in FUENTES.items():
        filas = f(data)
        print(f"  {nombre}: {len(filas)}")
        partes.append(pd.DataFrame(filas))
    d = pd.concat(partes, ignore_index=True).reindex(columns=COLUMNAS)
    antes = len(d)
    d = d.drop_duplicates("doc_id").drop_duplicates("url")
    normativa = d["estrato"] == "normativa"   # solo la normativa trae el hash de su propio archivo
    d = d[~(normativa & d.duplicated("sha256"))]
    print(f"  duplicados quitados: {antes - len(d)}")
    d["fecha"] = pd.to_datetime(d["fecha"].replace("", None), errors="coerce").dt.date
    d["anio"] = d["anio"].fillna(pd.to_datetime(d["fecha"]).dt.year)
    d["n_palabras"] = d["texto"].str.split().str.len()
    d["sha256"] = d["sha256"].replace("", None)
    d["resumen"] = d["resumen"].replace("", None)
    return d.sort_values(["fuente", "doc_id"]).reset_index(drop=True)


def main():
    """Construye el corpus, lo guarda en parquet con ESQUEMA e imprime cuántos documentos hay por estrato e idioma."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="data/corpus.parquet")
    args = ap.parse_args()
    d = construir(Path(args.data))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pa.parquet.write_table(pa.Table.from_pandas(d, schema=ESQUEMA, preserve_index=False), args.out)
    print(f"\n{len(d)} documentos -> {args.out}")
    print(d.groupby(["estrato", "idioma"], observed=True).size().unstack(fill_value=0).to_string())


if __name__ == "__main__":
    import pyarrow.parquet  # noqa: F401  (registra pa.parquet)
    main()
