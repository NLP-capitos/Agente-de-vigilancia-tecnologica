"""Agente (E4), modo bajo demanda: evalúa cada (documento, perfil) con el LLM local (vigilancia.servidor_llm).

Esta versión hace una sola llamada por documento y perfil, con el perfil completo, la escala y las reglas
de config/agente.yaml y el documento recortado (normativa: encabezado + parte resolutiva). Es la base del
agente y, a la vez, la ablación "sin ReAct" del PLAN; las herramientas (ATT&CK, seguir enlaces, leer más)
se agregan encima.

De la respuesta JSON se toman áreas, proyectos, tipo y fragmentos. La relevancia sale de los logprobs del
dígito 1–5: score = puntaje esperado, p_relevante = P(4) + P(5) (PLAN, "Puntaje del agente"); en v10_qwen3 se les
agrega el desempate sí/no (abajo). La decisión usa los umbrales provisionales de config/agente.yaml hasta
calibrarlos en dev.

Uso:   python -m vigilancia.agente --piloto 20              # 20 documentos del piloto, estratificados
       python -m vigilancia.agente --particion dev          # todos los de dev
       python -m vigilancia.agente --ids ids.txt
       python -m vigilancia.agente --piloto 60 --version v3   # una versión anterior
       python -m vigilancia.agente --particion dev --version v7 --reusar v3   # copia lo que no cambia
       python -m vigilancia.agente --ids predicciones/ids_dev140.txt --version v3_sin_perfil --reusar v3   # ablación
Versiones (config/agente.yaml): v1 una llamada; v2 el modelo clasifica alcance, equipo y destinatario antes de
la nota; v3 primero una "ficha" del documento sin ver el perfil (alcance, equipo, áreas, tipo) y después la nota
por perfil con esa ficha como dato; v4 alcance y equipo por la fuente y razón antes de la nota; v5 reglas de
aplicabilidad general; v6 la ficha describe el documento y dice de qué negocio es, el código traduce eso a lo que
significa para cada perfil ("aplicabilidad") y los acuerdos del CNO se leen por el final; v7 en adelante, los
cambios de v6 de a uno sobre v3 (ablación aditiva). Con --reusar, las evaluaciones cuyo prompt sería idéntico al
de otra versión se copian de ella (temperatura 0: misma respuesta) en vez de volver a llamar al modelo.
Ablaciones del PLAN sobre v3 (24 oct): v3_sin_perfil (el paso 2 ve "empresa del sector eléctrico colombiano" en vez
del perfil; una sola evaluación por documento, copiada a A y B) y v3_titulo_resumen (el modelo solo lee el título y
el resumen). "Sin ReAct" es v3 frente a vigilancia.react; "sin ATT&CK" es v3_sin_attack en vigilancia.react.
v9 (24 oct) = v3 + ejemplos (few-shot) por perfil en el paso 2: los 2 relevantes y los 2 no relevantes más parecidos
de la muestra extra que etiquetó Claude, nunca de dev ni de test. Los vecinos se calculan antes, en la GPU y con el
LLM apagado (python -m vigilancia.fewshot --banco extra); la ficha es la de v3 (--reusar v3 la copia):
       python -m vigilancia.agente --ids predicciones/ids_dev140.txt --version v9 --reusar v3
Modelo: cada versión dice con qué modelo del servidor corre (`modelo` en config/agente.yaml; claves de
config/llm.yaml) y, antes de llamar al LLM, el agente verifica que el servidor sirva ese modelo; si no, se detiene.
El modelo queda en cada línea del log y es uno de los PARAMETROS, así que --reusar nunca copia de otro modelo.
v3_qwen3 (24 oct) = v3 con Qwen3-8B y el razonamiento (<think>) apagado: mismo prompt; todo se recalcula, fichas
incluidas:
       python -m vigilancia.servidor_llm --modelo qwen3-8b
       python -m vigilancia.agente --ids predicciones/ids_dev140.txt --version v3_qwen3
v9_qwen3 (25 oct) = v9 con Qwen3-8B y con el banco de ejemplos nuevo (la extra + los lotes nivelados de
entrenamiento; vigilancia.fewshot); se compara con v3_qwen3, del que copia las fichas:
       python -m vigilancia.agente --ids predicciones/ids_dev_llm.txt --version v9_qwen3 --reusar v3_qwen3
Documentos fuera de la muestra (25 oct): con --ids, los doc_id que no están en data/muestra.parquet (p. ej. el dev
auxiliar de predicciones/ids_dev_llm.txt) se leen de data/corpus.parquet, con las mismas columnas de texto. Los de
la muestra se siguen leyendo de ella, así que su prompt no cambia.
v10_qwen3 (3 nov) = v3_qwen3 con tres cambios (detalle en config/agente.yaml):
  1. Ficha (ficha_ambito): campos objetivos nuevos, todavía sin perfil: "ambito" (de qué parte del sector, o de otra
     industria, es el equipo o el tema), "caracter" en normativa (técnico-operativo, regulatorio-económico o
     administrativo), "aplicacion" en investigación (aplicable, lejos de aplicarse o escala pequeña) y, en CISA,
     "producto" (qué es y para qué se usa) con el fabricante y los sectores de infraestructura crítica de la columna
     `metadatos` del corpus como datos (la muestra no trae esa columna; el tipo de producto no está en los metadatos).
  2. Nota: después de la ficha, una guía breve por perfil (`guia_ficha`) de qué significan esos campos para la empresa.
  3. Desempate: en el mismo JSON de la nota, justo después de "relevancia", la pregunta sí/no "seguimiento". Con
     p_sí = P(true) de sus logprobs: score = nota esperada + peso_nota·(p_sí − 0,5) y
     p_relevante = (1 − peso_p)·(P(4) + P(5)) + peso_p·p_sí (`desempate` en config/agente.yaml).
  No copia nada de v3_qwen3 (cambian la ficha y la nota, y `ficha_ambito` y `desempate` están en los PARAMETROS):
       python -m vigilancia.agente --ids predicciones/ids_dev_llm.txt --version v10_qwen3

Ablaciones y paráfrasis con Qwen3 (4 nov; config/agente.yaml): v3_qwen3_sin_perfil, v3_qwen3_titulo_resumen,
v3_qwen3_sin_attack (solo vigilancia.react) y v3_qwen3_p1 a p4 (otra redacción del prompt de la nota; con --reusar
v3_qwen3 copian las fichas). Se corren con la cola de scripts/corrida/ (CLAUDE.md).
v3_qwen3_razona (18 nov; descartada por costo: ~170 s por evaluación frente a ~45 s, no se corrió en dev180) =
v3_qwen3 con tiempo para pensar antes de la nota, sin reglas nuevas (`razonar` en config/agente.yaml; función razonar):
  2a. Una llamada con el pensamiento de Qwen3 encendido (enable_thinking: true solo en esa llamada), con el mismo
      contexto que la nota (perfil, escala, reglas, ficha y documento), que pide un análisis breve en texto libre: qué
      es el documento, a quién de la empresa le serviría y por qué. El pensamiento tiene un tope de tokens
      (thinking_budget_tokens): al agotarse, el servidor cierra </think> y el modelo escribe el análisis.
  2b. La nota exactamente como en v3_qwen3 (pensamiento apagado, mismo esquema, logprobs, score y p_relevante), con el
      análisis de 2a como dato justo antes de "## Respuesta". El pensamiento y el análisis quedan en el log.
  La ficha es la de v3_qwen3: `razonar` está en PARAMETROS_NOTA, no en PARAMETROS, así que --reusar v3_qwen3 copia las
  fichas y ninguna nota. El servidor es el mismo de v3_qwen3 (qwen3-8b, con --reasoning off): el ajuste por llamada
  manda sobre el del servidor (probado el 18 nov con llama.cpp b11476).
       python -m vigilancia.agente --ids predicciones/ids_dev180.txt --version v3_qwen3_razona --reusar v3_qwen3

Salidas: predicciones/e4_<version>.jsonl (formato común), predicciones/e4_<version>.log.jsonl (razón,
relevancia generada, verificación de fragmentos, tiempos) y, en v3, .fichas.jsonl.
Parada y reanudación (vigilancia.prediccion): si existe predicciones/.parar, termina limpio después de la evaluación
en curso, con el código de salida 3. Si se interrumpe, también de golpe, continúa donde iba: se quita una última línea
cortada (con un aviso) y cada línea se baja a disco al escribirla, primero el log y al final la predicción, que es la
que marca la evaluación como hecha. Con --pendientes solo cuenta lo que falta, sin escribir nada ni llamar al LLM.
"""
import argparse
import functools
import hashlib
import itertools
import json
import math
import re
import time
import unicodedata
from pathlib import Path

import pandas as pd
import requests
import yaml

from vigilancia import fewshot
from vigilancia import perfiles as pf
from vigilancia import prediccion

CONFIG = pf.RAIZ / "config" / "agente.yaml"
LLM = pf.RAIZ / "config" / "llm.yaml"


def cargar_config(version=None):
    """config/agente.yaml con las claves de `versiones` de la versión pedida (o de la de `version`) encima.

    Args:
        version: clave de `versiones`; None para la versión por defecto (`version` del YAML).

    Returns:
        dict: la configuración de la versión, con su nombre en `version`.

    Raises:
        SystemExit: si la versión no existe o si pide `desempate` sin `ficha_previa`.
    """
    cfg = yaml.safe_load(open(CONFIG, encoding="utf-8"))
    versiones = cfg.get("versiones", {})
    if version and version not in versiones:
        raise SystemExit(f"La versión {version} no está en `versiones` de {CONFIG.name}")
    version = version or cfg["version"]
    cfg = {**cfg, **versiones.get(version, {}), "version": version}
    if cfg.get("desempate") and not cfg.get("ficha_previa"):  # v10: la pregunta va en el JSON del paso 2
        raise SystemExit(f"{version}: `desempate` solo funciona con ficha_previa (paso 2 con ficha)")
    return cfg


# ---------- Prompt ----------

def perfil_efectivo(p, cfg):
    """El perfil que ve el paso 2.

    En la ablación "sin perfil" (PLAN) es el texto `perfil_generico` de la versión: una empresa del sector sin
    negocio, prioridades ni proyectos, igual para A y para B.

    Args:
        p: el perfil cargado (perfiles.cargar).
        cfg: configuración de la versión.

    Returns:
        dict: `p` tal cual o, sin perfil, el genérico: {"id": "generico", "texto": ..., "proyectos": []}.
    """
    if cfg.get("sin_perfil"):
        return {"id": "generico", "texto": cfg["perfil_generico"].strip(), "proyectos": []}
    return p


def bloque_perfil(p):
    """El perfil en texto para el prompt: descripción, áreas con su prioridad y proyectos.

    Args:
        p: el perfil cargado o el genérico de `perfil_efectivo`, que ya trae su texto.

    Returns:
        str: el bloque del perfil.
    """
    if "texto" in p:  # perfil genérico (ablación sin perfil)
        return p["texto"]
    L = [p["descripcion"].strip(), "", "Áreas de interés (P = prioritaria, S = secundaria, – = no le interesa):"]
    for k, a in p["areas"].items():
        L.append(f"- {k} {a['nombre']} [{a['prioridad']}]: {a['descripcion'].strip()}")
    L += ["", "Proyectos:"]
    for pr in p["proyectos"]:
        L.append(f"- {pr['id']} {pr['nombre']}: {pr['descripcion'].strip()} (áreas {', '.join(pr['areas'])})")
    return "\n".join(L)


def resumen(doc):
    """Resumen del documento ("" si no tiene).

    Es el abstract en la investigación, el epígrafe ("Por la cual…") en la normativa y la frase de riesgo en CISA.

    Args:
        doc: el documento (fila de la muestra o del corpus, o dict).

    Returns:
        str: el resumen, sin espacios a los lados.
    """
    r = doc.get("resumen")
    return r.strip() if isinstance(r, str) else ""


def recortar(doc, cfg):
    """Texto que lee el modelo. Normativa: encabezado y parte resolutiva (PLAN, riesgo de contexto).

    Los límites salen de `lectura` en config/agente.yaml. En lo demás, las primeras `max_palabras` palabras; con
    `solo_resumen` (ablación), el resumen o, si no hay, el comienzo del texto.

    Args:
        doc: el documento, con `texto` y `fuente` (y `resumen`, si lo tiene).
        cfg: configuración de la versión.

    Returns:
        str: el texto recortado; "[…]" marca lo que se saltó.
    """
    palabras = str(doc["texto"]).split()
    lec = cfg["lectura"]
    if cfg.get("solo_resumen"):
        # Ablación "solo título y resumen" (PLAN): el resumen si existe; si no, las primeras palabras del texto.
        # En arXiv, OpenAlex y revistas el texto ya es el resumen, así que su prompt no cambia frente a v3.
        texto = resumen(doc) or " ".join(palabras[: cfg["palabras_resumen"]])
        return " ".join(texto.split()[: lec["max_palabras"]])
    if doc["fuente"] in ("creg", "cno"):
        texto = str(doc["texto"])
        m = re.search(r"R\s?E\s?S\s?U\s?E\s?L\s?V\s?E|ACUERDA", texto)
        inicio = " ".join(palabras[: lec["normativa_inicio"]])
        if m and len(texto[: m.start()].split()) > lec["normativa_inicio"]:
            resuelve = " ".join(texto[m.start():].split()[: lec["normativa_resuelve"]])
            return f"{inicio} […] {resuelve}"
        # v6: ningún acuerdo del CNO del corpus trae "ACUERDA"; la parte resolutiva ("Aprobar…", "El presente
        # Acuerdo rige…") está al final, después de los considerandos. Sin esto, en los largos solo se leían considerandos.
        if (cfg.get("recorte_final") and not m and doc["fuente"] == "cno"
                and len(palabras) > lec["normativa_inicio"] + lec["normativa_resuelve"]):
            return f"{inicio} […] {' '.join(palabras[-lec['normativa_resuelve']:])}"
        return " ".join(palabras[: lec["normativa_inicio"] + lec["normativa_resuelve"]])
    return " ".join(palabras[: lec["max_palabras"]])


def bloque_documento(doc, cfg):
    """El bloque "## Documento" del prompt: fuente, fecha, título y el texto recortado.

    Args:
        doc: el documento.
        cfg: configuración de la versión.

    Returns:
        str: el bloque.
    """
    return f"""## Documento
Fuente: {doc['fuente']} | Fecha: {doc.get('fecha') or doc.get('anio') or 's. f.'}
Título: {doc['titulo']}
Texto: {recortar(doc, cfg)}"""


def grupo_fuente(doc):
    """Grupo de la fuente: "aviso" (CISA), "normativa" (CREG y CNO) o "investigacion" (lo demás).

    Args:
        doc: el documento, con `fuente`.

    Returns:
        str: el grupo.
    """
    return "aviso" if doc["fuente"] == "cisa" else "normativa" if doc["fuente"] in ("creg", "cno") else "investigacion"


def pistas_acto_particular(doc, cfg):
    """v6: frases del título que la regla 4 de la guía da para reconocer un acto particular (solo normativa).

    Args:
        doc: el documento.
        cfg: configuración de la versión (patrones en `pistas_acto_particular` de `ficha`).

    Returns:
        list[str]: las frases encontradas; vacía si no es normativa o no hay ninguna.
    """
    if grupo_fuente(doc) != "normativa":
        return []
    titulo = str(doc["titulo"])
    return [m.group(0) for rx in cfg["ficha"].get("pistas_acto_particular", []) if (m := re.search(rx, titulo, re.I))]


def mensajes_ficha_negocio(doc, cfg):
    """v6, paso 1: los mensajes de la ficha con descripción libre y negocio.

    Primero el modelo describe el documento con sus palabras (en v3 elegía casi siempre la primera opción de cada
    lista) y luego solo clasifica lo que la fuente no dice: alcance en normativa, equipo en avisos y negocio en lo
    demás.

    Args:
        doc: el documento.
        cfg: configuración de la versión.

    Returns:
        list[dict]: los mensajes del chat (sistema y usuario).
    """
    f, grupo = cfg["ficha"], grupo_fuente(doc)
    secciones = [f'## Qué es (campo "de_que_trata")\n{f["de_que_trata"][grupo].strip()}']
    if grupo == "normativa":
        pistas = pistas_acto_particular(doc, cfg)
        pista = (f"\nPista: el título contiene {', '.join(f'«{x}»' for x in pistas)}, frase típica de un acto "
                 f"particular de otra empresa." if pistas else "")
        secciones.append(f"## Alcance\n{f['alcance'].strip()}{pista}")
    if grupo == "aviso":
        secciones.append(f"## Equipo afectado\n{f['equipo'].strip()}")
    else:
        negocios = "\n".join(f"{k}: {v.strip()}" for k, v in f["negocio"].items())
        secciones.append(f"## Negocio (de qué negocio o tecnología trata; uno o varios)\n{negocios}")
    secciones += [f"## Áreas (de qué trata el documento; varias o ninguna)\n{f['areas'].strip()}",
                  f"## Tipos de hallazgo\n{cfg['tipos'].strip()}"]
    campos = ", ".join(f'"{c}"' for c in esquema_ficha(doc, cfg)["properties"])
    usuario = "\n\n".join(["Clasifica este documento externo, sin pensar en ninguna empresa en particular.",
                           *secciones, bloque_documento(doc, cfg),
                           f"## Respuesta\nJSON con {campos}, en ese orden (el tipo es el que tendría si fuera relevante)."])
    return [{"role": "system", "content": f["sistema"].strip()}, {"role": "user", "content": usuario}]


@functools.lru_cache(maxsize=1)
def metadatos_cisa():
    """doc_id -> `metadatos` (texto JSON) de los avisos de CISA de data/corpus.parquet.

    La muestra no trae esa columna. Se lee una sola vez por proceso.

    Returns:
        dict: de doc_id al texto JSON de sus metadatos.
    """
    c = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet", columns=["doc_id", "fuente", "metadatos"])
    c = c[c["fuente"] == "cisa"]
    return dict(zip(c["doc_id"], c["metadatos"]))


def datos_aviso(doc):
    """v10: fabricante y sectores de infraestructura crítica de un aviso de CISA.

    Salen de su columna `metadatos` en el corpus. En CISA esa columna trae vendors (casi todos), sectors (el 81 %),
    countries, cvss_max, cwes y cves; el tipo de producto no está (lo dice el modelo en el campo "producto"). Si el
    documento ya trae `metadatos` (p. ej. en vigilancia.simulacion, que lee del corpus), se usan esos.

    Args:
        doc: el aviso, con `doc_id` (y `metadatos`, si los trae).

    Returns:
        dict: {"fabricante": ..., "sectores": ...}; "no informado(s)" si faltan.
    """
    m = doc.get("metadatos")
    if not isinstance(m, str):
        m = metadatos_cisa().get(doc["doc_id"])
    m = json.loads(m) if isinstance(m, str) else {}
    return {"fabricante": ", ".join(m.get("vendors") or []) or "no informado",
            "sectores": ", ".join(m.get("sectors") or []) or "no informados"}


def opciones(d):
    """Opciones de un campo de la ficha (dict nombre -> definición), una por línea.

    Args:
        d: dict de nombre a definición.

    Returns:
        str: una línea "nombre: definición" por opción.
    """
    return "\n".join(f"{k}: {v.strip()}" for k, v in d.items())


def ambitos(doc, cfg):
    """v10: opciones del campo "ambito" que tienen sentido para la fuente del documento (`ambitos_por_fuente`).

    Args:
        doc: el documento.
        cfg: configuración de la versión.

    Returns:
        dict: nombre -> definición de cada ámbito admitido.
    """
    f = cfg["ficha"]
    return {k: f["ambito"][k] for k in f["ambitos_por_fuente"][grupo_fuente(doc)]}


def mensajes_ficha_ambito(doc, cfg):
    """v10, paso 1: la ficha de v3 (áreas y tipo) con campos objetivos nuevos, sin ver ningún perfil.

    Avisos: datos de CISA (fabricante y sectores), "producto" (texto libre, primero, para que el modelo diga qué es el
    equipo antes de clasificarlo) y "ambito". Normativa: "alcance" (con las pistas de acto particular de v6),
    "caracter" y "ambito". Investigación: "ambito" y "aplicacion". El alcance de avisos e investigación sale de la
    fuente (no se pregunta).

    Args:
        doc: el documento.
        cfg: configuración de la versión.

    Returns:
        list[dict]: los mensajes del chat (sistema y usuario).
    """
    f, grupo = cfg["ficha"], grupo_fuente(doc)
    secciones = []
    if grupo == "aviso":
        d = datos_aviso(doc)
        secciones += [f"## Datos del aviso (metadatos de CISA)\nFabricante: {d['fabricante']}\n"
                      f"Sectores de infraestructura crítica donde se usa el producto: {d['sectores']}\n"
                      f"{f['nota_sectores'].strip()}",
                      f'## Producto afectado (campo "producto")\n{f["producto"].strip()}']
    if grupo == "normativa":
        pistas = pistas_acto_particular(doc, cfg)
        pista = (f"\nPista: el título contiene {', '.join(f'«{x}»' for x in pistas)}, frase típica de un acto "
                 f"particular de otra empresa." if pistas else "")
        secciones += [f"## Alcance\n{opciones(f['alcance'])}{pista}", f"## Carácter\n{opciones(f['caracter'])}"]
    secciones.append(f"## Ámbito ({f['instruccion_ambito'].strip()})\n{opciones(ambitos(doc, cfg))}")
    if grupo == "investigacion":
        secciones.append(f"## Aplicación (qué tan cerca está de usarse)\n{opciones(f['aplicacion'])}")
    secciones += [f"## Áreas (de qué trata el documento; varias o ninguna)\n{f['areas'].strip()}",
                  f"## Tipos de hallazgo\n{cfg['tipos'].strip()}"]
    campos = ", ".join(f'"{c}"' for c in esquema_ficha(doc, cfg)["properties"])
    usuario = "\n\n".join(["Clasifica este documento externo, sin pensar en ninguna empresa en particular.",
                           *secciones, bloque_documento(doc, cfg),
                           f"## Respuesta\nJSON con {campos}, en ese orden (el tipo es el que tendría si fuera relevante)."])
    return [{"role": "system", "content": f["sistema"].strip()}, {"role": "user", "content": usuario}]


def mensajes_ficha(doc, cfg):
    """v3, paso 1: ficha del documento sin ver ningún perfil (el perfil sesgaba la clasificación del equipo).

    Con `ficha_ambito` (v10) o `ficha_negocio` (v6) arma la ficha de esas versiones.

    Args:
        doc: el documento.
        cfg: configuración de la versión.

    Returns:
        list[dict]: los mensajes del chat (sistema y usuario).
    """
    if cfg.get("ficha_ambito"):
        return mensajes_ficha_ambito(doc, cfg)
    if cfg.get("ficha_negocio"):
        return mensajes_ficha_negocio(doc, cfg)
    f = cfg["ficha"]
    usuario = f"""Clasifica este documento externo del sector eléctrico, sin pensar en ninguna empresa en particular.

## Alcance
{f['alcance'].strip()}

## Equipo afectado (solo avisos de vulnerabilidad)
{f['equipo'].strip()}

## Áreas (de qué trata el documento; varias o ninguna)
{f['areas'].strip()}

## Tipos de hallazgo
{cfg['tipos'].strip()}

{bloque_documento(doc, cfg)}

## Respuesta
JSON con los campos pedidos ("alcance", "equipo", "areas", "tipo"; el tipo es el que tendría si fuera relevante)."""
    return [{"role": "system", "content": f["sistema"].strip()}, {"role": "user", "content": usuario}]


def mensajes(doc, p, cfg, ficha=None, contexto=None, info=None, analisis=None, pedido=None):
    """Paso 2 (o la única llamada antes de v3): los mensajes de la nota para un perfil.

    En v9, `info` (un dict) recibe los ejemplos que entraron al prompt. v3_qwen3_razona: `analisis` (el texto del paso
    2a) entra como dato justo antes de "## Respuesta"; con `pedido`, el prompt es el mismo pero "## Respuesta" pide ese
    texto en vez del JSON (el prompt del paso 2a, ver razonar). Sin ninguno de los dos, el prompt es exactamente el de
    las versiones anteriores.

    Args:
        doc: el documento.
        p: el perfil cargado (en la ablación sin perfil se cambia por el genérico).
        cfg: configuración de la versión.
        ficha: la ficha del paso 1 (desde v3); None en v1 y v2.
        contexto: lo que el agente reunió con sus herramientas (vigilancia.react), si hay.
        info: dict que recibe los ejemplos usados (v9).
        analisis: el texto del paso 2a (v3_qwen3_razona).
        pedido: texto que va en "## Respuesta" en lugar del pedido del JSON (paso 2a de v3_qwen3_razona).

    Returns:
        list[dict]: los mensajes del chat (sistema y usuario).
    """
    p = perfil_efectivo(p, cfg)
    aplic = guia = ""
    if ficha:
        nombres = {"de_que_trata": "Qué es", "alcance": "Alcance", "equipo": "Equipo afectado",
                   "negocio": "Negocio o tecnología", "areas": "Áreas", "tipo": "Tipo",
                   # v10 (ficha_ambito)
                   "producto": "Producto afectado", "caracter": "Carácter", "ambito": "Ámbito",
                   "aplicacion": "Aplicación"}
        clasif = "\n".join(f"- {nombres[k]}: {', '.join(v) if isinstance(v, list) else v}" for k, v in ficha.items()
                           if not (k == "negocio" and not v))
        previa = f"\n## Clasificación previa del documento (hecha sin mirar a la empresa; tómala como cierta)\n{clasif}\n"
        guia = guia_ficha(p, cfg)
        lineas = aplicabilidad(doc, p, ficha, cfg)
        if lineas:  # v6: justo antes de la respuesta, para que el modelo de 7B no la pierda de vista
            aplic = ("## Aplicabilidad para esta empresa (lo que dicen las reglas de este documento; respétala)\n"
                     + "\n".join(f"- {x}" for x in lineas) + "\n\n")
        if cfg.get("aplicabilidad"):
            respuesta = """Devuelve un JSON con: "razon" (primero piensa, en una o dos frases: a quién aplica el documento y
qué dice la aplicabilidad para esta empresa), "destinatario" (a quién de la empresa le enviarías el documento;
"ninguno" si a nadie), "relevancia" (1 a 5, aplicando las reglas), "proyectos" (ids de los proyectos a los que
afecta; vacío si ninguno) y "fragmentos" (de 1 a 3 frases copiadas textualmente del documento que sustenten la
relevancia)."""
        elif cfg.get("razon_primero"):
            respuesta = """Devuelve un JSON con: "razon" (primero piensa: en una o dos frases, qué trata el documento y si
toca a algún proyecto o área P o S de la empresa), "destinatario" (a quién de la empresa le enviarías el documento;
"ninguno" si a nadie), "relevancia" (1 a 5, aplicando las reglas), "proyectos" (ids de los proyectos a los que
afecta; vacío si ninguno) y "fragmentos" (de 1 a 3 frases copiadas textualmente del documento que sustenten la
relevancia)."""
        elif cfg.get("respuesta_nota"):  # paráfrasis (v3_qwen3_p1 a p4): los mismos campos, en el mismo orden, con otra redacción
            respuesta = cfg["respuesta_nota"].strip()
        else:
            respuesta = """Devuelve un JSON con: "destinatario" (a quién de la empresa le enviarías el documento; "ninguno" si a
nadie), "razon" (una o dos frases sobre por qué le importa o no a la empresa), "relevancia" (1 a 5, aplicando las
reglas a la clasificación previa), "proyectos" (ids de los proyectos a los que afecta; vacío si ninguno) y
"fragmentos" (de 1 a 3 frases copiadas textualmente del documento que sustenten la relevancia)."""
        des = cfg.get("desempate")
        if des:  # v10: la pregunta sí/no va justo después de la nota (mismo orden que en el esquema)
            respuesta = respuesta.replace('"proyectos" (', f'"{des["campo"]}" (true o false: '
                                                           f'{des["pregunta"].strip()}), "proyectos" (', 1)
    else:
        previa = ""
        respuesta = f"""Devuelve un JSON.{previos(p, cfg)} Luego: "razon" (una o dos frases sobre por qué el documento le importa o no a la empresa),
"relevancia" (1 a 5), "areas" (áreas T1–T6 de las que trata el documento, aunque no le interesen a la empresa),
"proyectos" (ids de los proyectos de la empresa a los que afecta; vacío si ninguno), "tipo" y
"fragmentos" (de 1 a 3 frases copiadas textualmente del documento que sustenten la relevancia)."""
    if not p["proyectos"]:  # perfil genérico: no hay proyectos que nombrar
        respuesta = re.sub(r',?\s*"proyectos" \([^)]*\)', "", respuesta)
    if pedido:  # v3_qwen3_razona, paso 2a: el mismo contexto de la nota, pero pide el análisis en texto libre
        respuesta = pedido.strip()
    # v3_qwen3_razona, paso 2b: el análisis del paso 2a, como dato, justo antes de la respuesta
    bloque_analisis = f"## {cfg['razonar']['titulo'].strip()}\n{analisis.strip()}\n\n" if analisis else ""

    def armar(ejemplos=""):  # sin ejemplos, el prompt es exactamente el de las versiones anteriores
        """Arma el mensaje del usuario, con el bloque de ejemplos de v9 si se da.

        Args:
            ejemplos: el bloque de ejemplos; con "" queda el prompt de las versiones anteriores.

        Returns:
            str: el mensaje del usuario.
        """
        return f"""## Perfil de la empresa
{bloque_perfil(p)}

## Escala de relevancia para la empresa
{cfg['escala'].strip()}

Reglas:
{cfg['reglas'].strip()}

## Tipos de hallazgo
{cfg['tipos'].strip()}
{ejemplos}{previa}{guia}
{bloque_documento(doc, cfg)}
{f"{chr(10)}## Información que reuniste con tus herramientas{chr(10)}{contexto}{chr(10)}" if contexto else ""}
{aplic}{bloque_analisis}## Respuesta
{respuesta}"""

    usuario = armar()
    if cfg.get("ejemplos"):  # v9: los ejemplos van antes de la ficha y del documento, en el espacio que queda libre
        usuario = armar(bloque_ejemplos(doc, p, cfg, len(cfg["sistema"].strip()) + len(usuario), info))
    return [{"role": "system", "content": cfg["sistema"].strip()}, {"role": "user", "content": usuario}]


@functools.lru_cache(maxsize=1)
def contexto_llm():
    """Tokens de contexto del servidor del LLM (config/llm.yaml).

    Returns:
        int: el tamaño del contexto (`contexto` de `servidor`).
    """
    return yaml.safe_load(open(LLM, encoding="utf-8"))["servidor"]["contexto"]


def bloque_ejemplos(doc, p, cfg, usados, info=None):
    """v9: el bloque de ejemplos ya calificados, parecidos al documento, para el prompt de la nota.

    Son documentos del banco de ejemplos (`banco`: la muestra extra en v9; la extra + los lotes de entrenamiento
    en v9_qwen3) parecidos a este, con la nota que Claude les puso PARA ESTE PERFIL (vecinos de vigilancia.fewshot):
    los `relevantes` más parecidos con nota 4–5 y los `no_relevantes` con 1–3.
    Orden: alternando relevante y no relevante, del par menos parecido al más parecido (el más parecido de cada
    clase queda junto al documento). Qué clase va al final se sortea por documento y perfil con una semilla fija:
    los no relevantes son 10 veces más y casi siempre se parecen más al documento, así que ordenar solo por
    similitud los dejaba al final en el 90 % de los casos, y el último ejemplo empuja la nota de un modelo pequeño.
    Contexto: el documento se lee igual que en v3 y los ejemplos usan lo que queda libre. `usados` son los caracteres
    del prompt sin ejemplos; el límite se estima por caracteres (`caracteres_por_token`, conservador). Si no cabe, se
    prueba un recorte más corto (`palabras`) y, si tampoco, se quitan ejemplos de a pares (el relevante y el no
    relevante menos parecidos), para no desbalancearlos.

    Args:
        doc: el documento.
        p: el perfil (se usa su id).
        cfg: configuración de la versión (`ejemplos`).
        usados: caracteres del prompt sin ejemplos.
        info: dict que recibe los ejemplos elegidos y el recorte usado, para el log.

    Returns:
        str: el bloque de ejemplos; "" si no cabe ninguno.

    Raises:
        RuntimeError: si el documento no tiene vecinos en el archivo de la versión.
        SystemExit: si el archivo de vecinos no sirve (ver fewshot.cargar_vecinos).
    """
    e, perfil = cfg["ejemplos"], p["id"]
    banco = e.get("banco", "extra")  # sin `banco`, el de v9 (la muestra extra)
    ej = fewshot.ejemplos(banco)
    v = fewshot.cargar_vecinos(pf.RAIZ / e["vecinos"], banco)["perfiles"][perfil].get(doc["doc_id"])
    if v is None:
        raise RuntimeError(f"{doc['doc_id']} no tiene vecinos en {e['vecinos']}: "
                           f"python -m vigilancia.fewshot --banco {banco} --ids …")
    rel, norel = v["relevantes"][: e["relevantes"]], v["no_relevantes"][: e["no_relevantes"]]
    ultimo_rel = hashlib.md5(f"{doc['doc_id']}|{perfil}".encode("utf-8")).digest()[0] % 2 == 1
    limite = (contexto_llm() - cfg["max_tokens"] - e["reserva"]) * e["caracteres_por_token"] - usados
    while rel or norel:
        pares = list(itertools.zip_longest(rel, norel))[::-1]  # [doc_id, similitud] por rango, del menos parecido
        elegidos = [x for a, b in pares for x in ((b, a) if ultimo_rel else (a, b)) if x]
        for palabras in e["palabras"]:
            L = ["", "## Ejemplos ya calificados para esta empresa",
                 "Documentos parecidos a este, calificados para esta misma empresa con la misma escala y las mismas "
                 "reglas. Úsalos como referencia del criterio; califica el documento por lo que dice él."]
            for n, (i, _) in enumerate(elegidos, 1):
                x = ej.loc[i]
                L += ["", f"Ejemplo {n} (fuente: {x['fuente']})", f"Título: {x['titulo']}",
                      f"Texto: {fewshot.recorte(x, palabras)}", f"Relevancia para la empresa: {int(x['rel_' + perfil])}"]
            texto = "\n".join(L) + "\n"
            if len(texto) <= limite:
                if info is not None:
                    info.update(ejemplos=[[i, int(ej.loc[i, "rel_" + perfil]), s] for i, s in elegidos],
                                palabras_ejemplo=palabras)
                return texto
        rel, norel = rel[:-1], norel[:-1]
    if info is not None:
        info.update(ejemplos=[], palabras_ejemplo=0)
    return ""


def aplicabilidad(doc, p, ficha, cfg):
    """v6: lo que la ficha (hecha sin perfil) significa para esta empresa.

    Sale de la tabla `aplicabilidad` de config/agente.yaml (A = redes, sin plantas; B = plantas solares y eólicas con
    baterías, sin redes) y de las reglas de la guía. El modelo de 7B no aplicaba bien esas reglas por su cuenta.

    Args:
        doc: el documento.
        p: el perfil (se usa su id).
        ficha: la ficha del paso 1.
        cfg: configuración de la versión.

    Returns:
        list[str]: líneas de texto para el prompt; vacía si la versión no usa aplicabilidad o no hay ficha.
    """
    t = cfg.get("aplicabilidad")
    if not (t and ficha):
        return []
    tabla = t["negocios"][p["id"]]
    negocios = [n for n in ficha.get("negocio") or [] if n in tabla]
    propios = [n for n in negocios if tabla[n]["propio"]]
    if ficha.get("alcance") == "acto_particular_de_otra_empresa":
        return [t["acto_particular"]["propio" if propios else "ajeno"]]
    if grupo_fuente(doc) == "aviso":
        return [t["avisos"][p["id"]].get(ficha.get("equipo"), t["avisos"]["sin_clasificar"]), t["avisos"]["comun"]]
    lineas = [f"{n}: {tabla[n]['texto'].strip()}" for n in negocios]
    if propios and len(propios) < len(negocios):
        lineas.append(t["mixto"].strip())
    if grupo_fuente(doc) == "investigacion":
        lineas.append(t["investigacion"].strip())
    elif propios:
        lineas.append(t["norma_general"].strip())
    return lineas


def guia_ficha(p, cfg):
    """v10: guía breve de qué significan los campos de la ficha para este perfil.

    Es `guia_ficha` en config/agente.yaml, escrita con la misma estructura para A y para B. A diferencia de la
    aplicabilidad de v6, es el mismo texto para todos los documentos del perfil (no elige ni impone una nota por
    documento). Va justo después de la ficha.

    Args:
        p: el perfil (se usa su id).
        cfg: configuración de la versión.

    Returns:
        str: el bloque de la guía; "" si la versión no la tiene.
    """
    g = (cfg.get("guia_ficha") or {}).get(p.get("id"))
    return f"\n## Qué significa la clasificación previa para esta empresa\n{g.strip()}\n" if g else ""


ALCANCES = ["norma_general", "acto_particular_de_otra_empresa", "aviso_de_vulnerabilidad", "investigacion", "otro"]
EQUIPOS = ["redes_electricas", "generacion_renovable", "automatizacion_generica", "software_oficina_o_diseno",
           "otro_sector", "no_aplica"]


def destinatarios(p):
    """Opciones del campo "destinatario": los proyectos del perfil, tres áreas de la empresa y "ninguno".

    Args:
        p: el perfil.

    Returns:
        list[str]: las opciones.
    """
    return [x["id"] for x in p["proyectos"]] + ["regulacion", "ciberseguridad", "operacion", "ninguno"]


def previos(p, cfg):
    """v2: campos que el modelo llena antes de la nota, para que aplique las reglas.

    Args:
        p: el perfil.
        cfg: configuración de la versión.

    Returns:
        str: el texto que se agrega al pedido; "" si la versión no tiene `campos_previos`.
    """
    if not cfg.get("campos_previos"):
        return ""
    return f"""
Primero clasifica: "alcance" ({", ".join(ALCANCES)}); "equipo" (solo para avisos de vulnerabilidad:
{", ".join(EQUIPOS[:-1])}; si no es un aviso, no_aplica); "destinatario" (a quién de la empresa le enviarías el
documento: {", ".join(destinatarios(p))}). Después aplica las reglas con esa clasificación."""


def ficha_fija(doc):
    """v4: lo que se sabe por la fuente no se le pregunta al modelo (en v3 respondía "norma_general" a todo).

    Args:
        doc: el documento.

    Returns:
        dict: los campos que ya da la fuente ("alcance" y "equipo", según el caso).
    """
    f = doc["fuente"]
    fija = {}
    if f == "cisa":
        fija["alcance"] = "aviso_de_vulnerabilidad"
    elif f in ("arxiv", "revistas", "openalex"):
        fija["alcance"] = "investigacion"
    if f != "cisa":
        fija["equipo"] = "no_aplica"
    return fija


def esquema_ficha_ambito(doc, cfg):
    """v10: campos de la ficha según la fuente, en el orden en que se generan (ver mensajes_ficha_ambito).

    Args:
        doc: el documento.
        cfg: configuración de la versión.

    Returns:
        dict: el esquema JSON de la ficha.
    """
    f, grupo = cfg["ficha"], grupo_fuente(doc)
    props = {}
    if grupo == "aviso":
        props["producto"] = {"type": "string", "maxLength": 150}
    if grupo == "normativa":
        props["alcance"] = {"type": "string", "enum": list(f["alcance"])}
        props["caracter"] = {"type": "string", "enum": list(f["caracter"])}
    props["ambito"] = {"type": "array", "items": {"type": "string", "enum": list(ambitos(doc, cfg))},
                       "minItems": 1, "maxItems": 2}
    if grupo == "investigacion":
        props["aplicacion"] = {"type": "string", "enum": list(f["aplicacion"])}
    props["areas"] = {"type": "array", "items": {"type": "string", "enum": list(pf.AREAS)}, "maxItems": 6}
    props["tipo"] = {"type": "string", "enum": list(pf.taxonomia()["tipos_hallazgo"])}
    return {"type": "object", "properties": props, "required": list(props)}


def esquema_ficha(doc=None, cfg=None):
    """Esquema JSON de la ficha (paso 1) según la versión.

    Sin documento ni configuración, el de v3. Con `ficha_por_fuente` (v4) se quitan los campos que da la fuente; con
    `ficha_negocio` (v6) van primero la descripción libre y el negocio; con `ficha_ambito` (v10), el de
    esquema_ficha_ambito.

    Args:
        doc: el documento, si el esquema depende de la fuente.
        cfg: configuración de la versión.

    Returns:
        dict: el esquema JSON de la ficha.
    """
    if cfg and cfg.get("ficha_ambito"):
        return esquema_ficha_ambito(doc, cfg)
    fija = ficha_fija(doc) if doc is not None and cfg and cfg.get("ficha_por_fuente") else {}
    props = {"alcance": {"type": "string", "enum": ALCANCES[:2] if doc is not None and fija else ALCANCES},
             "equipo": {"type": "string", "enum": EQUIPOS[:-1] if fija else EQUIPOS},
             "areas": {"type": "array", "items": {"type": "string", "enum": list(pf.AREAS)}, "maxItems": 6},
             "tipo": {"type": "string", "enum": list(pf.taxonomia()["tipos_hallazgo"])}}
    props = {k: v for k, v in props.items() if k not in fija}
    if cfg and cfg.get("ficha_negocio"):  # v6: descripción libre primero; negocio (salvo en avisos) antes de las áreas
        primeros = {"de_que_trata": {"type": "string", "maxLength": 300},
                    **{k: v for k, v in props.items() if k in ("alcance", "equipo")}}
        if grupo_fuente(doc) != "aviso":
            primeros["negocio"] = {"type": "array", "items": {"type": "string", "enum": list(cfg["ficha"]["negocio"])},
                                   "minItems": 1, "maxItems": 3}
        props = {**primeros, "areas": props["areas"], "tipo": props["tipo"]}
    return {"type": "object", "properties": props, "required": list(props)}


def esquema(p, cfg):
    """Esquema JSON de la respuesta de la nota (paso 2, o la única llamada antes de v3).

    Desde v3 (`ficha_previa`), las áreas y el tipo vienen de la ficha y no se piden. En v10 va la pregunta sí/no del
    desempate después de la relevancia. Con el perfil genérico no se piden proyectos.

    Args:
        p: el perfil (en la ablación sin perfil se cambia por el genérico).
        cfg: configuración de la versión.

    Returns:
        dict: el esquema JSON de la respuesta.
    """
    p = perfil_efectivo(p, cfg)
    tipos = list(pf.taxonomia()["tipos_hallazgo"]) + ["ninguno"]
    proyectos = {"type": "array", "items": {"type": "string", "enum": [x["id"] for x in p["proyectos"]]}, "maxItems": 2}
    if cfg.get("ficha_previa"):  # v3, paso 2: áreas y tipo vienen de la ficha
        primero = ("razon", "destinatario") if cfg.get("razon_primero") else ("destinatario", "razon")
        campos = {"destinatario": {"type": "string", "enum": destinatarios(p)},
                  "razon": {"type": "string", "maxLength": 400}}
        props = {**{c: campos[c] for c in primero},
                 "relevancia": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
                 # v10: la pregunta sí/no del desempate, después de la nota (así no la cambia)
                 **({cfg["desempate"]["campo"]: {"type": "boolean"}} if cfg.get("desempate") else {}),
                 "proyectos": proyectos,
                 "fragmentos": {"type": "array", "items": {"type": "string", "maxLength": 400}, "minItems": 1,
                                "maxItems": 3}}
    else:
        props = {}
        if cfg.get("campos_previos"):
            props = {"alcance": {"type": "string", "enum": ALCANCES}, "equipo": {"type": "string", "enum": EQUIPOS},
                     "destinatario": {"type": "string", "enum": destinatarios(p)}}
        props = {**props,
                 "razon": {"type": "string", "maxLength": 400},
                 "relevancia": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
                 "areas": {"type": "array", "items": {"type": "string", "enum": list(pf.AREAS)}, "maxItems": 6},
                 "proyectos": proyectos,
                 "tipo": {"type": "string", "enum": tipos},
                 "fragmentos": {"type": "array", "items": {"type": "string", "maxLength": 400}, "minItems": 1,
                                "maxItems": 3}}
    if not p["proyectos"]:  # perfil genérico: sin proyectos (un enum vacío no es un esquema válido)
        del props["proyectos"]
    return {"type": "object", "properties": props, "required": list(props)}


# ---------- Respuesta ----------

def probs_relevancia(logprobs):
    """Distribución sobre 1–5 en el token del dígito que sigue a "relevancia":.

    Args:
        logprobs: los tokens de la respuesta, con sus top_logprobs (formato de llama-server).

    Returns:
        dict | None: {1: p1, ..., 5: p5}, normalizada; None si el dígito no aparece.
    """
    texto = ""
    for tok in logprobs:
        if re.search(r'"relevancia"\s*:\s*$', texto) and tok["token"].strip() in list("12345"):
            p = {k: 0.0 for k in range(1, 6)}
            for alt in tok["top_logprobs"]:
                if alt["token"].strip() in list("12345"):
                    p[int(alt["token"].strip())] += math.exp(alt["logprob"])
            s = sum(p.values())
            return {k: v / s for k, v in p.items()} if s else None
        texto += tok["token"]
    return None


def clase_booleana(token):
    """"true" o "false" si el token es el comienzo de esa palabra (" true", "true", "tr"…); si no, None.

    Args:
        token: un token de la respuesta.

    Returns:
        str | None: "true", "false" o None.
    """
    t = token.strip()
    return "true" if t and "true".startswith(t) else "false" if t and "false".startswith(t) else None


def prob_si(logprobs, campo):
    """v10: P(true) en el primer token del valor booleano de `campo`, normalizada entre true y false.

    Se calcula como el dígito de la relevancia (con el tokenizador de Qwen, " true" y " false" son un token cada uno).
    Se suman las alternativas de top_logprobs de cada clase y el token generado, si no está entre ellas.

    Args:
        logprobs: los tokens de la respuesta, con sus top_logprobs.
        campo: nombre del campo booleano en el JSON.

    Returns:
        float | None: P(true); None si el valor no aparece.
    """
    patron = re.compile(rf'"{re.escape(campo)}"\s*:\s*$')
    texto = ""
    for tok in logprobs:
        if patron.search(texto) and clase_booleana(tok["token"]):
            alts = list(tok.get("top_logprobs") or [])
            if tok["token"] not in {a["token"] for a in alts}:
                alts.append({"token": tok["token"], "logprob": tok["logprob"]})
            p = {"true": 0.0, "false": 0.0}
            for a in alts:
                if clase_booleana(a["token"]):
                    p[clase_booleana(a["token"])] += math.exp(a["logprob"])
            s = p["true"] + p["false"]
            return p["true"] / s if s else None
        texto += tok["token"]
    return None


def desempatar(logprobs, salida, nota_esperada, p_nota, d):
    """v10: separa los empates de la nota esperada (en dev se concentraba en 3,0) con una pregunta sí/no.

    La pregunta es la del campo d["campo"] ("¿una empresa con este perfil tendría que actuar o hacer seguimiento a
    esto?"):
        p_sí        = P(true) de los logprobs (si no aparecen, 1 o 0 según lo generado)
        score       = nota esperada + peso_nota · (p_sí − 0,5)
        p_relevante = (1 − peso_p) · (P(4) + P(5)) + peso_p · p_sí
    Los dos crecen con p_sí y con la nota, y con los pesos en 0 son los de v3. p_relevante sigue siendo una
    probabilidad (mezcla de dos estimaciones de "relevante") y es lo que usan evaluate y calibracion para ordenar.

    Args:
        logprobs: los tokens de la respuesta, con sus top_logprobs.
        salida: el JSON de la respuesta.
        nota_esperada: el score de v3 (nota esperada con los logprobs del dígito).
        p_nota: P(4) + P(5).
        d: la configuración `desempate` (campo, pregunta, peso_nota y peso_p).

    Returns:
        tuple: (score, p_relevante, campos para el log).
    """
    lp = prob_si(logprobs, d["campo"])
    p_si = lp if lp is not None else float(bool(salida[d["campo"]]))
    score = nota_esperada + d["peso_nota"] * (p_si - 0.5)
    p_rel = (1 - d["peso_p"]) * p_nota + d["peso_p"] * p_si
    return score, p_rel, {d["campo"]: salida[d["campo"]], "p_si": p_si, "p_si_de_logprobs": lp is not None,
                          "nota_esperada": nota_esperada, "p_relevante_nota": p_nota}


def normalizar(s):
    """Normaliza un texto para la verificación literal de fragmentos.

    NFKC, comillas tipográficas a rectas, un solo espacio entre palabras y minúsculas.

    Args:
        s: el texto.

    Returns:
        str: el texto normalizado.
    """
    s = unicodedata.normalize("NFKC", s).replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def decidir(p, cfg):
    """Decisión con los umbrales provisionales de la versión (`decision` en config/agente.yaml).

    Args:
        p: probabilidad de que el documento sea relevante (p_relevante).
        cfg: configuración de la versión.

    Returns:
        str: "aceptar" si p >= t_alto, "descartar" si p <= t_bajo y, entre los dos, "escalar".
    """
    d = cfg["decision"]
    return "aceptar" if p >= d["t_alto"] else "descartar" if p <= d["t_bajo"] else "escalar"


def llamar(sesion, cfg, mensajes_, esquema_, logprobs=False):
    """Llama al LLM con salida JSON por esquema.

    Args:
        sesion: requests.Session.
        cfg: configuración de la versión (servidor, temperatura, max_tokens y chat_template_kwargs).
        mensajes_: los mensajes del chat.
        esquema_: el esquema JSON que debe cumplir la respuesta.
        logprobs: si se piden los logprobs (10 alternativas por token).

    Returns:
        tuple: (respuesta completa del servidor, dict con el JSON de la respuesta).

    Raises:
        RuntimeError: si el servidor responde sin "choices" (p. ej., contexto lleno) o si la respuesta no es solo el
            JSON (razonamiento encendido).
    """
    r = sesion.post(cfg["servidor"], timeout=600, json={
        "messages": mensajes_, "temperature": cfg["temperatura"], "max_tokens": cfg["max_tokens"],
        "response_format": {"type": "json_schema", "json_schema": {"name": "respuesta", "schema": esquema_}},
        # Qwen3: enable_thinking=false (sin razonamiento); en las versiones de Qwen2.5 no se manda nada
        **({"chat_template_kwargs": cfg["chat_template_kwargs"]} if cfg.get("chat_template_kwargs") else {}),
        **({"logprobs": True, "top_logprobs": 10} if logprobs else {})}).json()
    if "choices" not in r:  # p. ej., contexto lleno: que el error diga lo que respondió el servidor
        raise RuntimeError(f"el servidor respondió sin 'choices': {str(r.get('error', r))[:300]}")
    # La respuesta debe ser solo el JSON del esquema. Un modelo que razona (<think>…</think>) antes de responder
    # rompe el parseo y, peor, los logprobs: el "relevancia": del razonamiento se tomaría por el de la respuesta.
    # Un bloque vacío se acepta; uno con texto detiene la evaluación (el razonamiento debe ir apagado).
    msg = r["choices"][0]["message"]
    contenido = re.sub(r"^\s*<think>\s*</think>", "", msg.get("content") or "").strip()
    if (msg.get("reasoning_content") or "").strip() or not contenido.startswith("{"):
        raise RuntimeError(f"la respuesta no es solo el JSON (¿razonamiento encendido?): {contenido[:120]!r}")
    return r, json.loads(contenido)


def mensajes_razonar(doc, p, cfg, ficha=None, contexto=None):
    """v3_qwen3_razona, paso 2a: el prompt de la nota con el `pedido` del análisis en "## Respuesta".

    El prompt es el de la nota (perfil, escala, reglas, ficha y documento). El sistema es el de la nota sin "Respondes
    solo con el JSON pedido", porque aquí la respuesta es texto libre (`sistema` de `razonar`).

    Args:
        doc: el documento.
        p: el perfil.
        cfg: configuración de la versión (`razonar`).
        ficha: la ficha del paso 1.
        contexto: lo reunido con las herramientas, si hay.

    Returns:
        list[dict]: los mensajes del chat (sistema y usuario).
    """
    usuario = mensajes(doc, p, cfg, ficha, contexto, pedido=cfg["razonar"]["pedido"])[1]
    return [{"role": "system", "content": cfg["razonar"]["sistema"].strip()}, usuario]


def razonar(doc, p, cfg, sesion, ficha=None, contexto=None):
    """v3_qwen3_razona, paso 2a: Qwen3 piensa (<think>) y escribe un análisis breve, que el paso 2b recibe como dato.

    El pensamiento se enciende solo en esta llamada (enable_thinking: true), aunque el servidor tenga --reasoning off,
    y tiene un tope de `presupuesto` tokens (thinking_budget_tokens): al agotarse, el servidor cierra </think> y el
    modelo escribe el análisis, que tiene a lo sumo `tokens_analisis` tokens. Sin esquema ni logprobs: la nota sale del
    paso 2b, como en v3_qwen3. El servidor devuelve el pensamiento aparte (reasoning_content).

    Args:
        doc: el documento.
        p: el perfil.
        cfg: configuración de la versión (`razonar`).
        sesion: requests.Session.
        ficha: la ficha del paso 1.
        contexto: lo reunido con las herramientas, si hay.

    Returns:
        dict: para el log: pensamiento, analisis, fin (finish_reason), segundos y tokens.

    Raises:
        RuntimeError: si el servidor responde sin "choices" o si no devuelve análisis.
    """
    z, t = cfg["razonar"], time.time()
    r = sesion.post(cfg["servidor"], timeout=600, json={
        "messages": mensajes_razonar(doc, p, cfg, ficha, contexto), "temperature": cfg["temperatura"],
        "max_tokens": z["presupuesto"] + z["tokens_analisis"], "thinking_budget_tokens": z["presupuesto"],
        "chat_template_kwargs": {**(cfg.get("chat_template_kwargs") or {}), "enable_thinking": True}}).json()
    if "choices" not in r:
        raise RuntimeError(f"el servidor respondió sin 'choices': {str(r.get('error', r))[:300]}")
    msg = r["choices"][0]["message"]
    pensamiento, analisis = (msg.get("reasoning_content") or "").strip(), (msg.get("content") or "").strip()
    m = re.match(r"\s*<think>(.*?)</think>", analisis, re.S)  # por si el servidor no separara el pensamiento
    if m:
        pensamiento, analisis = (pensamiento + "\n" + m.group(1)).strip(), analisis[m.end():].strip()
    if not analisis:
        raise RuntimeError("el paso 2a no devolvió análisis (¿max_tokens se agotó pensando?)")
    return {"pensamiento": pensamiento, "analisis": analisis, "fin": r["choices"][0].get("finish_reason"),
            "segundos": round(time.time() - t, 1),
            "tokens": {**{k: r.get("timings", {}).get(k) for k in ("prompt_n", "predicted_n")},
                       "prompt_total": r.get("usage", {}).get("prompt_tokens")}}


def modelos_servidos(cfg):
    """Nombres con los que se anuncia el servidor del LLM (GET /v1/models).

    Son el alias que le pone vigilancia.servidor_llm (la clave del modelo) o la ruta del .gguf.

    Args:
        cfg: configuración de la versión (`servidor`).

    Returns:
        list[str]: los nombres; [] si no responde.
    """
    try:
        r = requests.get(cfg["servidor"].split("/v1/")[0] + "/v1/models", timeout=10).json()
    except (requests.RequestException, ValueError):
        return []
    return [x.get("id", "") for x in r.get("data", [])] + [x.get(c, "") for x in r.get("models", [])
                                                          for c in ("name", "model")]


def verificar_modelo(cfg):
    """Detiene la corrida si el servidor no sirve el modelo de la versión.

    El modelo es `modelo` en config/agente.yaml, una clave de `modelos` en config/llm.yaml: así las salidas de un
    modelo no se mezclan con las de otro.

    Args:
        cfg: configuración de la versión.

    Returns:
        str: el nombre con que se anuncia el servidor.

    Raises:
        SystemExit: si el servidor no responde o sirve otro modelo.
    """
    llm = yaml.safe_load(open(LLM, encoding="utf-8"))
    pedido = cfg.get("modelo") or llm["por_defecto"]
    archivo = Path(llm["modelos"][pedido]["archivo"]).name
    servidos = [x for x in modelos_servidos(cfg) if x]
    if not servidos:
        raise SystemExit(f"El servidor del LLM no responde en {cfg['servidor']}: "
                         f"python -m vigilancia.servidor_llm --modelo {pedido}")
    if not any(x == pedido or Path(x).name == archivo for x in servidos):
        raise SystemExit(f"La versión {cfg['version']} corre con {pedido}, pero el servidor sirve {servidos[0]}: "
                         f"apáguelo y levante python -m vigilancia.servidor_llm --modelo {pedido}")
    return servidos[0]


def hacer_ficha(doc, cfg, sesion):
    """Paso 1: la ficha del documento, sin perfil, con los campos de la versión.

    Lo que se sabe por la fuente no sale del modelo: el alcance y el equipo en v4 (`ficha_por_fuente`) y el alcance
    de avisos e investigación en v10 (`ficha_ambito`).

    Args:
        doc: el documento.
        cfg: configuración de la versión.
        sesion: requests.Session.

    Returns:
        dict: la ficha (alcance, equipo, áreas y tipo, y los demás campos de la versión).

    Raises:
        RuntimeError: si el servidor falla o no responde solo con el JSON (ver llamar).
    """
    if cfg.get("ficha_ambito"):  # v10: el alcance de avisos e investigación sale de la fuente
        salida = llamar(sesion, cfg, mensajes_ficha(doc, cfg), esquema_ficha(doc, cfg))[1]
        fijo = {"aviso": "aviso_de_vulnerabilidad", "investigacion": "investigacion"}.get(grupo_fuente(doc))
        ficha = {"alcance": fijo or salida["alcance"], **{k: v for k, v in salida.items() if k != "alcance"}}
        ficha["ambito"] = list(dict.fromkeys(ficha["ambito"]))  # sin repetidos (el esquema no los impide)
        return ficha
    fija = ficha_fija(doc) if cfg.get("ficha_por_fuente") else {}
    salida = llamar(sesion, cfg, mensajes_ficha(doc, cfg), esquema_ficha(doc, cfg))[1]
    ficha = {"alcance": fija.get("alcance", salida.get("alcance")), "equipo": fija.get("equipo", salida.get("equipo")),
             "areas": salida["areas"], "tipo": salida["tipo"]}
    if cfg.get("ficha_negocio"):  # v6
        ficha = {"de_que_trata": salida["de_que_trata"], "alcance": ficha["alcance"], "equipo": ficha["equipo"],
                 "negocio": salida.get("negocio", []), "areas": ficha["areas"], "tipo": ficha["tipo"]}
    return ficha


def evaluar(doc, perfil, p, cfg, sesion, ficha=None, contexto=None, paginas=1):
    """Evalúa un documento para un perfil: la nota del paso 2 y lo que sale de ella.

    La relevancia sale de los logprobs del dígito (score = nota esperada, p_relevante = P(4) + P(5); en v10, con el
    desempate). Desde v3, las áreas y el tipo vienen de la ficha (el tipo queda "ninguno" si la nota es 1 o 2). Solo
    quedan los fragmentos que aparecen literalmente en el documento.

    Args:
        doc: el documento.
        perfil: letra del perfil, "A" o "B".
        p: el perfil cargado.
        cfg: configuración de la versión.
        sesion: requests.Session.
        ficha: la ficha del paso 1 (desde v3).
        contexto: lo reunido con las herramientas (vigilancia.react), si hay.
        paginas: páginas visitadas para llegar a la decisión (1 sin herramientas).

    Returns:
        tuple: (registro en el formato común, dict del log con razón, probabilidades, fragmentos, tiempos y tokens).

    Raises:
        RuntimeError: si el servidor falla o no responde solo con el JSON (ver llamar y razonar).
    """
    t = time.time()
    info = {}  # v9: ejemplos que entraron al prompt
    # v3_qwen3_razona: paso 2a (pensar y escribir un análisis) y, con el análisis como dato, la nota de siempre (2b)
    previo = razonar(doc, p, cfg, sesion, ficha, contexto) if cfg.get("razonar") else None
    r, salida = llamar(sesion, cfg, mensajes(doc, p, cfg, ficha, contexto, info, previo and previo["analisis"]),
                       esquema(p, cfg), logprobs=True)
    if ficha:  # v3: áreas de la ficha; tipo de la ficha salvo que la nota sea 1 o 2 (guía v2, sección 4)
        salida["areas"] = ficha["areas"]
        salida["tipo"] = ficha["tipo"] if salida["relevancia"] >= 3 else "ninguno"
    # Si el dígito no apareciera en los logprobs (no debería pasar), la nota generada con probabilidad 1
    de_logprobs = probs_relevancia(r["choices"][0]["logprobs"]["content"])
    probs = de_logprobs or {k: float(k == salida["relevancia"]) for k in range(1, 6)}
    score, p_rel = sum(k * v for k, v in probs.items()), probs[4] + probs[5]
    desempate = {}
    if cfg.get("desempate"):  # v10: la pregunta sí/no separa los empates (fórmulas en desempatar)
        score, p_rel, desempate = desempatar(r["choices"][0]["logprobs"]["content"], salida, score, p_rel,
                                             cfg["desempate"])
    # Verificación literal de los fragmentos. Con solo_resumen el modelo lee el resumen, que en el CNO no siempre
    # está en el texto: se busca también ahí (en las demás versiones no se toca, para no cambiar lo ya corrido).
    texto = normalizar(str(doc["texto"]) + " " + str(doc["titulo"]) +
                       (" " + resumen(doc) if cfg.get("solo_resumen") else ""))
    ok = [normalizar(f) in texto for f in salida["fragmentos"]]
    reg = prediccion.registro(
        doc["doc_id"], perfil, score=score, p_relevante=p_rel,
        areas=salida["areas"], proyectos=salida.get("proyectos", []), tipo=salida["tipo"], decision=decidir(p_rel, cfg),
        fragmentos=[f for f, o in zip(salida["fragmentos"], ok) if o], paginas_visitadas=paginas)
    log = {"doc_id": doc["doc_id"], "perfil": perfil, "version": cfg["version"], "modelo": r.get("model"),
           "razon": salida["razon"],
           **{k: salida[k] for k in ("alcance", "equipo", "destinatario") if k in salida},
           **({"ficha": ficha} if ficha else {}),
           **({"aplicabilidad": aplicabilidad(doc, p, ficha, cfg)} if cfg.get("aplicabilidad") and ficha else {}),
           **info,
           **({"razonamiento": previo} if previo else {}),  # v3_qwen3_razona: pensamiento y análisis del paso 2a
           "relevancia_generada": salida["relevancia"], "probs": probs, "probs_de_logprobs": de_logprobs is not None,
           **desempate,
           "fragmentos_generados": salida["fragmentos"],
           "fragmentos_literales": ok, "segundos": round(time.time() - t, 1),
           # prompt_n son los tokens leídos (sin los que el servidor ya tenía en caché); prompt_total, el prompt entero
           "tokens": {**{k: r.get("timings", {}).get(k) for k in ("prompt_n", "predicted_n")},
                      "prompt_total": r.get("usage", {}).get("prompt_tokens")}}
    return reg, log


# ---------- Selección y ejecución ----------

# Parámetros que, además del prompt, cambian la respuesta del modelo o cómo se procesa. Con `modelo` aquí, --reusar
# (y react.Base) nunca copian evaluaciones ni fichas hechas con otro modelo. v10: `ficha_ambito` (otra ficha) y
# `desempate` (otro score y otra p_relevante con la misma respuesta), así que v10 no copia nada de v3_qwen3.
PARAMETROS = ("servidor", "temperatura", "max_tokens", "ficha_previa", "ficha_por_fuente", "ficha_negocio", "decision",
              "modelo", "chat_template_kwargs", "ficha_ambito", "desempate")
# Parámetros que solo cambian la nota (paso 2), no la ficha: si difieren, --reusar (y react.Base) copian las fichas pero
# ninguna nota. v3_qwen3_razona: `razonar` agrega el paso 2a, así que copia las fichas de v3_qwen3 y recalcula las notas
# (sin el análisis, su prompt sería idéntico al de v3_qwen3, pero la nota no). En las demás versiones `razonar` no está.
PARAMETROS_NOTA = ("razonar",)


def reusar(base, cfg, docs, perfiles, out, hechos, fichas):
    """Copia de la versión `base` las evaluaciones cuyo prompt sería idéntico en esta versión.

    Misma ficha (mismo mensaje y esquema del paso 1), mismo mensaje y esquema del paso 2 y mismos PARAMETROS. Con
    temperatura 0 el modelo daría la misma respuesta, así que no hace falta volver a llamarlo (se comprobó con v3 en
    dev; ver la bitácora). Sirve para las ablaciones aditivas: v7 = v3 + un cambio que solo toca los acuerdos del CNO.
    Si difiere algún PARAMETROS_NOTA, solo copia las fichas. En el log quedan marcadas con "reusado_de".

    Args:
        base: la versión de la que se copia.
        cfg: configuración de esta versión.
        docs: los documentos de la corrida.
        perfiles: {letra: perfil cargado}.
        out: el JSONL de predicciones de esta versión; el log y las fichas van al lado.
        hechos: claves (doc_id, perfil) ya evaluadas; se le agregan las copiadas.
        fichas: doc_id -> ficha de esta versión; se le agregan las copiadas.

    Returns:
        int: cuántas evaluaciones copió.
    """
    cfg_b = cargar_config(base)
    if any(cfg.get(c) != cfg_b.get(c) for c in PARAMETROS):
        return 0
    copiar_notas = all(cfg.get(c) == cfg_b.get(c) for c in PARAMETROS_NOTA)  # v3_qwen3_razona: solo las fichas
    ruta = pf.RAIZ / "predicciones" / f"e4_{base}.jsonl"
    pred_b = {(r["doc_id"], r["perfil"]): r for r in prediccion.leer(ruta)}
    log_b = {(r["doc_id"], r["perfil"]): r for r in prediccion.leer(ruta.with_suffix(".log.jsonl"))}
    fichas_b = {}
    if cfg.get("ficha_previa") and ruta.with_suffix(".fichas.jsonl").exists():
        fichas_b = {r["doc_id"]: r["ficha"] for r in prediccion.leer(ruta.with_suffix(".fichas.jsonl"))}
    n = 0
    with open(out, "a", encoding="utf-8", errors="replace") as f, open(out.with_suffix(".log.jsonl"), "a", encoding="utf-8", errors="replace") as fl, \
            open(out.with_suffix(".fichas.jsonl"), "a", encoding="utf-8", errors="replace") as ff:
        for _, d in docs.iterrows():
            ficha = None
            if cfg.get("ficha_previa"):
                ficha = fichas_b.get(d["doc_id"])
                if (ficha is None or mensajes_ficha(d, cfg) != mensajes_ficha(d, cfg_b)
                        or esquema_ficha(d, cfg) != esquema_ficha(d, cfg_b)):
                    continue  # la ficha cambiaría: hay que hacerla de nuevo, y con ella las notas
                if d["doc_id"] not in fichas:
                    fichas[d["doc_id"]] = ficha
                    prediccion.agregar(ff, {"doc_id": d["doc_id"], "ficha": ficha, "reusado_de": base})
                elif fichas[d["doc_id"]] != ficha:
                    continue  # esta versión ya tiene otra ficha para el documento
            for k, p in perfiles.items():
                clave = (d["doc_id"], k)
                if not copiar_notas or clave in hechos or clave not in pred_b or clave not in log_b:
                    continue
                if mensajes(d, p, cfg, ficha) != mensajes(d, p, cfg_b, ficha) or esquema(p, cfg) != esquema(p, cfg_b):
                    continue
                prediccion.agregar(fl, {**log_b[clave], "version": cfg["version"], "reusado_de": base})
                prediccion.agregar(f, pred_b[clave])   # al final: es la línea que marca la evaluación como hecha
                hechos.add(clave)
                n += 1
    return n


def documentos(ids, m):
    """Los documentos de `ids` con las columnas de la muestra `m`.

    Los que están en la muestra salen de ella, como siempre, así que su prompt no cambia. Los demás (p. ej. el dev
    auxiliar de predicciones/ids_dev_llm.txt, que no está en la muestra) salen de data/corpus.parquet, con las mismas
    columnas de texto (fuente, fecha, anio, titulo, resumen, texto); las del muestreo (particion, peso…) quedan vacías.

    Args:
        ids: los doc_id pedidos.
        m: la muestra (data/muestra.parquet).

    Returns:
        pandas.DataFrame: los documentos encontrados; los que no están en ninguna parte se omiten con un aviso.
    """
    ids = set(ids)
    sel = m[m["doc_id"].isin(ids)]
    faltan = ids - set(sel["doc_id"])
    if not faltan:
        return sel
    corpus = pd.read_parquet(pf.RAIZ / "data" / "corpus.parquet")
    otros = corpus.loc[corpus["doc_id"].isin(faltan), [c for c in m.columns if c in corpus.columns]]
    print(f"{len(otros)} documentos fuera de la muestra: el texto sale de data/corpus.parquet", flush=True)
    if len(otros) < len(faltan):
        print(f"Aviso: {len(faltan) - len(otros)} doc_id no están ni en la muestra ni en el corpus y se omiten", flush=True)
    return pd.concat([sel, otros], ignore_index=True)


def seleccionar(args):
    """Los documentos de la corrida según la línea de comandos: --ids, --particion o una parte del piloto.

    La parte del piloto se saca estratificada por fuente, con semilla fija.

    Args:
        args: los argumentos de main.

    Returns:
        pandas.DataFrame: los documentos que se evalúan.

    Raises:
        SystemExit: si se pide test sin --confirmo-test.
    """
    m = pd.read_parquet(pf.RAIZ / "data" / "muestra.parquet")
    if args.ids:
        ids = [l.strip() for l in open(args.ids, encoding="utf-8") if l.strip()]
        return documentos(ids, m)
    if args.particion:
        if args.particion == "test" and not args.confirmo_test:
            raise SystemExit("Test se corre una sola vez, al final (PLAN). Agregue --confirmo-test para hacerlo.")
        return m[m["particion"] == args.particion]
    pil = m[m["piloto"]]
    if args.piloto >= len(pil):
        return pil
    # Estratificado por fuente, con semilla fija
    n = (pil["fuente"].value_counts(normalize=True) * args.piloto).round().astype(int)
    return pd.concat([g.sample(min(len(g), max(1, n.get(f, 0))), random_state=20261020)
                      for f, g in pil.groupby("fuente", observed=True)])


def main():
    """Corre el agente sin herramientas sobre los documentos pedidos y escribe la predicción, el log y las fichas.

    Continúa donde iba: salta lo ya evaluado y, con --reusar, copia lo que tendría el mismo prompt en otra versión.

    Raises:
        SystemExit: si la versión es de vigilancia.react, si faltan vecinos de v9, si el servidor no sirve el modelo,
            tras --max-errores errores seguidos o si se pidió parar (código 3).
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--piloto", type=int, default=20)
    ap.add_argument("--particion", choices=["dev", "test"])
    ap.add_argument("--confirmo-test", action="store_true")
    ap.add_argument("--ids")
    ap.add_argument("--perfiles", default="A,B")
    ap.add_argument("--version", help="versión del prompt distinta de la de `version` (claves en `versiones` de "
                                      "config/agente.yaml), p. ej. v3 o v6")
    ap.add_argument("--reusar", help="versión de la que se copian las evaluaciones cuyo prompt sería idéntico "
                                     "(p. ej. --version v7 --reusar v3)")
    ap.add_argument("--max-errores", type=int, default=5,
                    help="se detiene tras estos errores seguidos (p. ej., el servidor del LLM se cayó)")
    ap.add_argument("--pendientes", action="store_true",
                    help="solo cuenta lo que falta, sin escribir nada ni llamar al LLM (lo usa scripts/corrida)")
    args = ap.parse_args()

    cfg = cargar_config(args.version)
    if cfg.get("sin_attack"):
        raise SystemExit(f"{cfg['version']} es una ablación del agente con herramientas: python -m vigilancia.react")
    out = pf.RAIZ / "predicciones" / f"e4_{cfg['version']}.jsonl"
    out_log, out_fichas = out.with_suffix(".log.jsonl"), out.with_suffix(".fichas.jsonl")
    docs = seleccionar(args)
    perfiles = {k: pf.cargar(k) for k in args.perfiles.split(",")}
    if args.pendientes:
        prediccion.contar_pendientes(out, docs["doc_id"], perfiles)
        return
    prediccion.parar_si_pedido()
    out.parent.mkdir(exist_ok=True)
    for ruta in (out, out_log, out_fichas):  # por si el PC se apagó a mitad de una línea
        prediccion.reparar(ruta)
    hechos = {(r["doc_id"], r["perfil"]) for r in prediccion.leer(out)} if out.exists() else set()
    if cfg.get("ejemplos"):  # v9: los vecinos se calculan antes, en la GPU (python -m vigilancia.fewshot)
        if cfg.get("sin_perfil"):
            raise SystemExit("Los ejemplos son por perfil: no se combinan con sin_perfil")
        banco = cfg["ejemplos"].get("banco", "extra")
        faltan = fewshot.faltantes(docs["doc_id"], perfiles, pf.RAIZ / cfg["ejemplos"]["vecinos"], banco)
        if faltan:
            raise SystemExit(f"{len(faltan)} documentos sin vecinos en {cfg['ejemplos']['vecinos']} (p. ej. {faltan[0]}): "
                             f"python -m vigilancia.fewshot --banco {banco} con los mismos documentos (--ids o --particion)")

    # v3: una ficha por documento, compartida por los dos perfiles y guardada para reanudar
    fichas = {}
    if out_fichas.exists():
        fichas = {r["doc_id"]: r["ficha"] for r in prediccion.leer(out_fichas)}
    if args.reusar:
        n = reusar(args.reusar, cfg, docs, perfiles, out, hechos, fichas)
        print(f"{n} evaluaciones copiadas de {args.reusar} (prompt idéntico)", flush=True)
    tareas = [(d, k) for _, d in docs.iterrows() for k in perfiles if (d["doc_id"], k) not in hechos]
    print(f"{len(tareas)} evaluaciones pendientes ({len(hechos)} ya hechas) -> {out}", flush=True)
    modelo = None
    if tareas:  # antes de la primera llamada: que el servidor sirva el modelo de esta versión
        modelo = verificar_modelo(cfg)
        print(f"Modelo: {cfg.get('modelo')} (el servidor se anuncia como {modelo})", flush=True)

    # Sin perfil: el prompt es el mismo para A y para B, así que se evalúa una vez por documento y se copia al otro
    # perfil (queda "copiado_de_perfil" en el log). Al reanudar, se copia de lo que ya está en el archivo.
    memo = {}
    if cfg.get("sin_perfil") and out.exists() and out_log.exists():
        logs = {(r["doc_id"], r["perfil"]): r for r in prediccion.leer(out_log)}
        for r in prediccion.leer(out):
            if (r["doc_id"], r["perfil"]) in logs:
                memo.setdefault(r["doc_id"], (r, logs[(r["doc_id"], r["perfil"])]))

    seguidos = 0
    with requests.Session() as s, open(out, "a", encoding="utf-8", errors="replace") as f, open(out_log, "a", encoding="utf-8", errors="replace") as fl, \
            open(out_fichas, "a", encoding="utf-8", errors="replace") as ff:
        for i, (d, k) in enumerate(tareas, 1):
            prediccion.parar_si_pedido(f"Van {i - 1} de {len(tareas)} evaluaciones de esta corrida.")
            try:
                ficha = None
                if cfg.get("ficha_previa"):
                    if d["doc_id"] not in fichas:
                        t0 = time.time()
                        fichas[d["doc_id"]] = hacer_ficha(d, cfg, s)
                        prediccion.agregar(ff, {"doc_id": d["doc_id"], "ficha": fichas[d["doc_id"]], "modelo": modelo,
                                                "segundos": round(time.time() - t0, 1)})
                    ficha = fichas[d["doc_id"]]
                if d["doc_id"] in memo:
                    reg0, log0 = memo[d["doc_id"]]
                    reg = {**reg0, "perfil": k}
                    log = {**log0, "perfil": k, "copiado_de_perfil": reg0["perfil"]}
                else:
                    reg, log = evaluar(d, k, perfiles[k], cfg, s, ficha)
                    if cfg.get("sin_perfil"):
                        memo[d["doc_id"]] = (reg, log)
            except Exception as e:  # una falla no detiene la corrida; se reintenta al volver a correr
                print(f"[{i}/{len(tareas)}] {d['doc_id']} {k}: ERROR {e}", flush=True)
                seguidos += 1
                if seguidos >= args.max_errores:
                    raise SystemExit(f"{seguidos} errores seguidos (¿se cayó el servidor del LLM?); al volver a "
                                     f"correr, continúa donde iba")
                continue
            seguidos = 0
            prediccion.agregar(fl, log)
            prediccion.agregar(f, reg)   # al final: es la línea que marca la evaluación como hecha
            copia = f"copiado de {log['copiado_de_perfil']}" if log.get("copiado_de_perfil") else f"{log['segundos']} s"
            print(f"[{i}/{len(tareas)}] {d['doc_id']} {k}: {log['relevancia_generada']} "
                  f"p={reg['p_relevante']:.2f} {reg['decision']} ({copia})", flush=True)


if __name__ == "__main__":
    main()
