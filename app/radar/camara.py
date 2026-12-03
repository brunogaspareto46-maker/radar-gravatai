"""Câmaras Municipais de Gravataí e Cachoeirinha (mesmo sistema de site).

O site lista os documentos em ordem de protocolo (mais novos primeiro) em /documentos:
projetos de lei, pedidos de informação, requerimentos, pautas, pareceres, vetos, atas...
Cada documento tem uma página com ementa, situação, autor e o PDF.
"""
import io
import re

from bs4 import BeautifulSoup
from pypdf import PdfReader

from .base import Fonte, Item, cliente_http

BASE = "https://www.cmgravatai.rs.gov.br"
BASE_CACHOEIRINHA = "https://www.cmcachoeirinha.rs.gov.br"
RE_DOC = re.compile(r"^/documento/([a-z0-9-]+)-(\d+)$")
RE_NOT = re.compile(r"^/noticia/([a-z0-9-]+)-(\d+)$")

# Documentos de rotina que não valem alerta sozinhos (continuam marcados como vistos).
IGNORAR_PREFIXOS = ("correspondencias-",)


def _texto(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)) if el else ""


def _texto_pdf(conteudo: bytes, limite: int = 60_000) -> str:
    try:
        leitor = PdfReader(io.BytesIO(conteudo))
        partes = [p.extract_text() or "" for p in leitor.pages[:40]]
        return "\n".join(partes)[:limite]
    except Exception:
        return ""


class CamaraDocumentos(Fonte):
    nome = "camara_documentos"
    rotulo = "Câmara de Gravataí · Documento"
    base = BASE

    def listar(self) -> list[Item]:
        with cliente_http() as http:
            r = http.get(f"{self.base}/documentos")
            r.raise_for_status()
        sopa = BeautifulSoup(r.text, "lxml")
        itens, vistos = [], set()
        for a in sopa.find_all("a", href=True):
            href = a["href"].strip()
            m = RE_DOC.match(href)
            if not m or m.group(2) in vistos:
                continue
            slug, doc_id = m.groups()
            vistos.add(doc_id)
            itens.append(Item(fonte=self.nome, uid=doc_id, titulo=_texto(a) or slug, url=self.base + href,
                              extra={"slug": slug}))
        if not itens:
            raise RuntimeError("Nenhum documento encontrado na listagem: o layout do site pode ter mudado.")
        return itens

    def detalhar(self, item: Item) -> Item:
        if item.extra.get("slug", "").startswith(IGNORAR_PREFIXOS):
            item.extra["ignorar"] = True
            return item
        with cliente_http() as http:
            r = http.get(item.url)
            r.raise_for_status()
            sopa = BeautifulSoup(r.text, "lxml")
            h1 = sopa.select_one(".wrap-title-page h1")
            if h1:
                item.titulo = _texto(h1)
            campos = {}
            for bloco in sopa.select(".content-document-infos .block-text"):
                rotulo = _texto(bloco.find(class_="title"))
                valor = _texto(bloco.find("p")) or _texto(bloco).replace(rotulo, "", 1).strip()
                if rotulo and valor:
                    campos[rotulo] = valor
            item.extra["campos"] = campos
            autor = campos.get("Autor") or campos.get("Autores") or campos.get("Autoria") or ""
            item.data = " · ".join(x for x in (autor, campos.get("Data do Documento", ""), campos.get("Situação", "")) if x)

            # PDF do documento (o link vem com um token temporário).
            pdf = None
            for a in sopa.find_all("a", href=True):
                if "sistemalegislativo.com.br" in a["href"] and ".pdf" in a["href"]:
                    pdf = a["href"]
                    break
            texto_pdf = ""
            if pdf:
                try:
                    rp = http.get(pdf)
                    if rp.status_code == 200 and rp.content[:4] == b"%PDF":
                        texto_pdf = _texto_pdf(rp.content)
                except Exception:
                    pass
        linhas = [f"Título: {item.titulo}"] + [f"{k}: {v}" for k, v in campos.items()
                                               if k not in ("download", "Documento original")]
        if texto_pdf:
            linhas.append("\nTexto do documento (extraído do PDF):\n" + texto_pdf)
        item.texto = "\n".join(linhas)
        return item


class CamaraNoticias(Fonte):
    nome = "camara_noticias"
    rotulo = "Câmara de Gravataí · Notícia oficial"
    base = BASE

    def listar(self) -> list[Item]:
        with cliente_http() as http:
            r = http.get(f"{self.base}/noticias")
            r.raise_for_status()
        sopa = BeautifulSoup(r.text, "lxml")
        itens, vistos = [], set()
        for a in sopa.find_all("a", href=True):
            m = RE_NOT.match(a["href"].strip())
            if not m or m.group(2) in vistos:
                continue
            vistos.add(m.group(2))
            titulo = _texto(a) or m.group(1).replace("-", " ")
            itens.append(Item(fonte=self.nome, uid=m.group(2), titulo=titulo, url=self.base + a["href"].strip()))
        if not itens:
            raise RuntimeError("Nenhuma notícia encontrada: o layout do site pode ter mudado.")
        return itens

    def detalhar(self, item: Item) -> Item:
        with cliente_http() as http:
            r = http.get(item.url)
            r.raise_for_status()
        sopa = BeautifulSoup(r.text, "lxml")
        h1 = sopa.select_one(".wrap-title-page h1") or sopa.select_one(".noticia-view-wrapper h1")
        if h1:
            item.titulo = _texto(h1)
        for s in sopa(["script", "style", "nav", "header", "footer"]):
            s.decompose()
        corpo = sopa.select_one(".noticia-view-wrapper") or sopa.find(id="content") or sopa.body
        item.texto = f"Título: {item.titulo}\n\n{_texto(corpo)[:15000]}"
        return item
