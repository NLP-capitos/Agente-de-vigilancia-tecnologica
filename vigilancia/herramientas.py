"""Herramientas del agente (PLAN, semana 1, "Herramientas v1").

Son listar_indice, buscar, leer_documento, seguir_enlace, recuperar_contexto y registrar_hallazgo.

Límites de la propuesta, aplicados aquí y no en el prompt:
  - lista blanca: solo se visitan URL del servidor de la instantánea (vigilancia.instantanea);
  - presupuesto: cada página visitada cuenta (índices, partes de un documento, búsquedas); al agotarse, las
    herramientas devuelven un error y el agente debe decidir con lo que tiene;
  - fecha de corte: en la simulación semanal no se ve nada publicado después de esa fecha.
recuperar_contexto consulta la base de conocimiento local (MITRE ATT&CK for ICS) y no cuenta como página.

Uso típico:
    ent = Entorno(fecha_corte="2026-08-02", presupuesto=40)
    ent.listar_indice("cisa")                 -> semanas disponibles
    ent.listar_indice("cisa", "2026-S31")     -> documentos de esa semana
    ent.leer_documento(url)                   -> primera parte del texto, n.º de partes y enlaces
"""
import json
import re
from functools import lru_cache
from urllib.parse import urljoin, urlparse

import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup
from sklearn.feature_extraction.text import TfidfVectorizer

from vigilancia.perfiles import RAIZ

BASE = "http://127.0.0.1:8090/"
PALABRAS_PARTE = 600


class SinPresupuesto(Exception):
    """Se gastaron todas las páginas de la ejecución: el agente debe decidir con lo que tiene."""
    pass


class FueraDeListaBlanca(Exception):
    """La URL es de un host fuera de la lista blanca, o el documento se publicó después de la fecha de corte."""
    pass


class Entorno:
    """Lo que ve el agente en una ejecución: el sitio, con su lista blanca, presupuesto de páginas y fecha de corte.

    Attributes:
        base: URL del sitio (la instantánea o el sitio en vivo).
        lista_blanca: hosts que se pueden visitar; solo el de `base`.
        corte: fecha de corte (pandas.Timestamp), o None si se ve todo.
        presupuesto: máximo de páginas de la ejecución.
        visitadas: URL visitadas, en orden; las búsquedas quedan como "buscar:<consulta>".
        hallazgos: lo guardado con `registrar_hallazgo`.
    """

    def __init__(self, base=BASE, fecha_corte=None, presupuesto=50):
        """Prepara el entorno de una ejecución.

        Args:
            base: URL del sitio; su host es la única entrada de la lista blanca.
            fecha_corte: fecha "AAAA-MM-DD" de la simulación semanal; None para ver todo.
            presupuesto: páginas que se pueden visitar en la ejecución.
        """
        self.base = base
        self.lista_blanca = {urlparse(base).netloc}
        self.corte = pd.Timestamp(fecha_corte) if fecha_corte else None
        self.presupuesto = presupuesto
        self.visitadas = []          # URL en orden, para contar páginas por hallazgo
        self.hallazgos = []
        self._cache = {}

    # ---------- infraestructura ----------
    @property
    def paginas(self):
        """Páginas visitadas hasta ahora; las búsquedas también cuentan."""
        return len(self.visitadas)

    def _get(self, url, contar=True):
        """Trae una página, con caché, después de revisar la lista blanca y, si cuenta, el presupuesto.

        Cada visita que cuenta gasta una página, aunque la página ya esté en la caché.

        Args:
            url: URL absoluta o relativa a `base`.
            contar: si la visita gasta presupuesto y queda en `visitadas`.

        Returns:
            tuple: la URL absoluta y la página (BeautifulSoup).

        Raises:
            FueraDeListaBlanca: si la URL es de otro host.
            SinPresupuesto: si la visita cuenta y ya no quedan páginas.
            requests.HTTPError: si el servidor responde con un error.
        """
        url = urljoin(self.base, url)
        if urlparse(url).netloc not in self.lista_blanca:
            raise FueraDeListaBlanca(url)
        if contar:
            if self.paginas >= self.presupuesto:
                raise SinPresupuesto(f"se usaron las {self.presupuesto} páginas de esta ejecución")
            self.visitadas.append(url)
        if url not in self._cache:
            r = requests.get(url, timeout=30)
            r.raise_for_status()
            self._cache[url] = BeautifulSoup(r.content, "html.parser")
        return url, self._cache[url]

    def _visible(self, fecha):
        """Dice si un documento con esa fecha se puede ver con la fecha de corte.

        Args:
            fecha: "AAAA-MM-DD" o "sin fecha".

        Returns:
            bool: True si no hay corte, si el documento no tiene fecha o si se publicó hasta la fecha de corte.
        """
        return self.corte is None or fecha == "sin fecha" or pd.Timestamp(fecha) <= self.corte

    # ---------- herramientas ----------
    def listar_indice(self, fuente, semana=None):
        """Lista las semanas de una fuente o los documentos de una semana. Cada llamada cuenta como una página.

        Sin semana: semanas con publicaciones hasta la fecha de corte. Con semana: sus documentos (fecha, título, URL
        y, si la página lo muestra, el comienzo del texto en "inicio": el sitio en vivo lo hace con los avisos; la
        instantánea, no).

        Args:
            fuente: carpeta de la fuente en el sitio, por ejemplo "cisa" o "creg".
            semana: semana ISO "AAAA-Sss"; None para listar las semanas.

        Returns:
            list: sin semana, las semanas (str); con semana, un dict por documento visible.

        Raises:
            FueraDeListaBlanca: si la URL que resulta es de otro host.
            SinPresupuesto: si ya no quedan páginas.
        """
        if semana is None:
            _, s = self._get(f"{fuente}/index.html")
            semanas = [a.text for a in s.select("li a")]
            if self.corte is not None:
                corte = f"{self.corte.isocalendar().year}-S{self.corte.isocalendar().week:02d}"
                semanas = [x for x in semanas if x <= corte]
            return semanas
        url, s = self._get(f"{fuente}/{semana}.html")
        docs = []
        for li in s.select("li"):
            fecha, a = li.text.split(" · ")[0], li.find("a")
            if self._visible(fecha):
                inicio = li.select_one(".inicio")
                docs.append({"fecha": fecha, "titulo": a.text, "url": urljoin(url, a["href"]),
                             **({"inicio": inicio.text} if inicio else {})})
        return docs

    def leer_documento(self, url, parte=1):
        """Una parte de ~600 palabras del documento (cada parte cuenta como una página).

        Args:
            url: URL del documento, absoluta o relativa a `base`.
            parte: número de la parte, desde 1.

        Returns:
            dict: titulo, fecha, id, parte, partes (cuántas hay), texto y enlaces a las normas que cita.

        Raises:
            FueraDeListaBlanca: si la URL es de otro host o el documento se publicó después de la fecha de corte.
            SinPresupuesto: si ya no quedan páginas.
        """
        url = urljoin(self.base, url)
        _, s = self._get(url + f"#parte{parte}")
        meta = s.select_one("p.meta").text
        fecha = re.search(r"Fecha: ([^·]+)", meta).group(1).strip()
        if not self._visible(fecha):
            raise FueraDeListaBlanca(f"{url} se publicó después de la fecha de corte")
        palabras = " ".join(p.text for p in s.select("p")[1:]).split()   # el primer <p> es la línea de metadatos (p.meta)
        n = max(1, -(-len(palabras) // PALABRAS_PARTE))
        texto = " ".join(palabras[(parte - 1) * PALABRAS_PARTE: parte * PALABRAS_PARTE])
        enlaces = [{"texto": a.text, "url": urljoin(url, a["href"])} for a in s.select("p a") if "/doc/" in a["href"]]
        return {"titulo": s.h1.text, "fecha": fecha, "id": re.search(r"id: (\S+)", meta).group(1), "parte": parte,
                "partes": n, "texto": texto, "enlaces": enlaces}

    def seguir_enlace(self, url_doc, i):
        """Abre el i-ésimo enlace (desde 0) a otra norma citada en el documento.

        Leer los enlaces del documento no cuenta; abrir la norma citada, sí.

        Args:
            url_doc: URL del documento que cita.
            i: posición del enlace en los `enlaces` de `leer_documento`.

        Returns:
            dict: la primera parte de la norma citada, como en `leer_documento`.

        Raises:
            IndexError: si el documento no tiene enlace en esa posición.
            FueraDeListaBlanca: si la URL es de otro host o la norma se publicó después de la fecha de corte.
            SinPresupuesto: si ya no quedan páginas.
        """
        enlaces = self.leer_documento_sin_contar(url_doc)["enlaces"]
        if not 0 <= i < len(enlaces):
            raise IndexError(f"el documento tiene {len(enlaces)} enlaces")
        return self.leer_documento(enlaces[i]["url"])

    def leer_documento_sin_contar(self, url):
        """Los enlaces a normas citadas de un documento, sin gastar presupuesto (lo usa `seguir_enlace`).

        Args:
            url: URL del documento.

        Returns:
            dict: {"enlaces": [...]}, cada enlace con su texto y su URL.

        Raises:
            FueraDeListaBlanca: si la URL es de otro host.
        """
        url = urljoin(self.base, url)
        _, s = self._get(url + "#parte1", contar=False)
        return {"enlaces": [{"texto": a.text, "url": urljoin(url, a["href"])} for a in s.select("p a")
                            if "/doc/" in a["href"]]}

    def buscar(self, consulta, fuente=None, k=10):
        """Búsqueda por palabras dentro de la instantánea (título y resumen); cuenta como una página.

        Busca con TF-IDF en el corpus local (`indice_busqueda`), no en el servidor, y respeta la fecha de corte.

        Args:
            consulta: las palabras que se buscan.
            fuente: si se da, solo documentos de esa fuente.
            k: máximo de resultados.

        Returns:
            list[dict]: titulo, fecha y url de cada resultado, del más parecido al menos; sin los de similitud 0.

        Raises:
            SinPresupuesto: si ya no quedan páginas.
        """
        if self.paginas >= self.presupuesto:
            raise SinPresupuesto(f"se usaron las {self.presupuesto} páginas de esta ejecución")
        self.visitadas.append(f"buscar:{consulta}")
        corpus, vec, X = indice_busqueda()
        sim = (X @ vec.transform([consulta]).T).toarray().ravel()
        ok = np.ones(len(corpus), bool)
        if fuente:
            ok &= (corpus["fuente"] == fuente).to_numpy()
        if self.corte is not None:
            ok &= (corpus["fecha"].isna() | (corpus["fecha"] <= self.corte)).to_numpy()
        orden = [i for i in np.argsort(-sim) if ok[i] and sim[i] > 0][:k]
        return [{"titulo": corpus["titulo"].iat[i], "fecha": str(corpus["fecha"].iat[i])[:10],
                 "url": urljoin(self.base, f"doc/{slug(corpus['doc_id'].iat[i])}.html")} for i in orden]

    def recuperar_contexto(self, consulta, k=3):
        """Pasajes de MITRE ATT&CK for ICS más parecidos a la consulta (base de conocimiento; no cuenta).

        Args:
            consulta: texto que se compara con los pasajes (con E5).
            k: cuántos pasajes se devuelven.

        Returns:
            list[str]: los pasajes, del más parecido al menos.
        """
        pasajes, emb, modelo = indice_attack()
        q = modelo.encode([f"query: {consulta}"], normalize_embeddings=True)[0]
        return [pasajes[i] for i in np.argsort(-(emb @ q))[:k]]

    def registrar_hallazgo(self, **campos):
        """Guarda un hallazgo con las páginas gastadas hasta ese momento.

        Args:
            **campos: lo que el agente registra del hallazgo.

        Returns:
            str: "registrado", que es lo que ve el agente.
        """
        self.hallazgos.append({**campos, "paginas_visitadas": self.paginas})
        return "registrado"


# ---------- índices (se construyen una vez por proceso) ----------

def slug(doc_id):
    """Nombre de archivo de un documento en la instantánea (el mismo de vigilancia.instantanea.slug).

    Args:
        doc_id: identificador del documento.

    Returns:
        str: el doc_id en minúsculas, con "_" en lugar de los caracteres raros.
    """
    return re.sub(r"[^a-z0-9._-]", "_", doc_id.lower())


@lru_cache(maxsize=1)
def indice_busqueda():
    """Índice TF-IDF del título y el resumen de todo el corpus, para `Entorno.buscar`.

    Returns:
        tuple: el corpus (doc_id, fuente, fecha, titulo, resumen), el vectorizador y la matriz TF-IDF.
    """
    c = pd.read_parquet(RAIZ / "data" / "corpus.parquet", columns=["doc_id", "fuente", "fecha", "titulo", "resumen"])
    c["fecha"] = pd.to_datetime(c["fecha"])
    vec = TfidfVectorizer(strip_accents="unicode", sublinear_tf=True, min_df=2)
    X = vec.fit_transform(c["titulo"].fillna("") + " " + c["resumen"].fillna(""))
    return c, vec, X


@lru_cache(maxsize=1)
def indice_attack():
    """Un pasaje por técnica y por mitigación vigentes de ATT&CK for ICS (149 en la propuesta).

    Los embeddings (E5, en la CPU) se guardan en data/cache/ la primera vez y luego se reutilizan.

    Returns:
        tuple: los pasajes (list[str]), sus embeddings normalizados y el modelo, para codificar la consulta.
    """
    from sentence_transformers import SentenceTransformer
    from vigilancia.e3_semantico import MODELO

    objs = json.load(open(RAIZ / "data" / "ics-attack.json", encoding="utf-8"))["objects"]
    pasajes = []
    for o in objs:
        if o.get("type") in ("attack-pattern", "course-of-action") and not o.get("revoked") \
                and not o.get("x_mitre_deprecated"):
            ext = next((r["external_id"] for r in o.get("external_references", []) if r.get("source_name") == "mitre-attack"), "")
            desc = re.sub(r"\(Citation:[^)]*\)", "", o.get("description", "")).strip()
            pasajes.append(f"{ext} {o['name']}: {desc[:900]}")
    ruta = RAIZ / "data" / "cache" / f"attack_e5_{len(pasajes)}.npy"
    modelo = SentenceTransformer(MODELO, device="cpu")
    if ruta.exists():
        emb = np.load(ruta)
    else:
        emb = modelo.encode([f"passage: {p}" for p in pasajes], normalize_embeddings=True, batch_size=16)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        np.save(ruta, emb)
    return pasajes, emb, modelo
