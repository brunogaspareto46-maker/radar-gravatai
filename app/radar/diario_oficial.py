"""Diário Oficial do Município de Gravataí (gravatai.atende.net/diariooficial, sistema IPM).

A listagem de edições vem de uma chamada interna do portal. Quando sai uma edição nova
(ordinária ou suplementar), baixamos o PDF e a IA lê ato por ato.
"""
import io
import json
import re
from urllib.parse import quote

from bs4 import BeautifulSoup
from pypdf import PdfReader

from .base import Fonte, Item, cliente_http

BASE = "https://gravatai.atende.net"
LISTAGEM = f"{BASE}/diariooficial/atende.php?rot=54015&aca=101&ajax=t&processo=loadPluginDiarioOficial"


def _texto(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)) if el else ""


class DiarioOficial(Fonte):
    nome = "diario_oficial"
    rotulo = "Diário Oficial do Município"
    tipo_analise = "diario"
    max_por_rodada = 4

    def listar(self) -> list[Item]:
        parametro = json.dumps({"codigoPlugin": 1, "filtroPlugin": {"pagina": "1"}}, separators=(",", ":"))
        corpo = f"chave=%7B%7D&caller=null&parametro={quote(parametro)}&autoId=1&monitor=0&flush=0&versaoSistema=v2"
        with cliente_http() as http:
            http.get(f"{BASE}/diariooficial")  # abre a sessão (cookie)
            r = http.post(LISTAGEM, content=corpo, headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "X-Requested-With": "XMLHttpRequest",
            })
            r.raise_for_status()
        html = r.content.decode("latin-1", errors="replace")
        sopa = BeautifulSoup(html, "lxml")
        itens, vistos = [], set()
        for linha in sopa.select("div.linha"):
            botao = linha.select_one("button.fa-download[data-link]")
            detalhe = linha.select_one(".bt_detalhes[data-id]")
            if not botao or not detalhe:
                continue
            codigo = detalhe["data-id"]
            if codigo in vistos:
                continue
            vistos.add(codigo)
            titulo = _texto(linha.select_one(".titulo"))
            tipo = _texto(linha.select_one(".tipo"))
            data = _texto(linha.select_one(".data"))
            itens.append(Item(
                fonte=self.nome, uid=codigo, titulo=f"{titulo} ({tipo})", data=data,
                url=botao["data-link"].replace("processo=download", "processo=visualizar"),
                extra={"download": botao["data-link"]},
            ))
        if not itens:
            raise RuntimeError("Nenhuma edição encontrada: o portal do Diário pode ter mudado.")
        return itens

    def detalhar(self, item: Item) -> Item:
        with cliente_http() as http:
            r = http.get(item.extra["download"])
            r.raise_for_status()
        if r.content[:4] != b"%PDF":
            raise RuntimeError("O download da edição não retornou um PDF.")
        leitor = PdfReader(io.BytesIO(r.content))
        paginas = [p.extract_text() or "" for p in leitor.pages]
        item.texto = "\n\n".join(f"[Página {i + 1}]\n{t}" for i, t in enumerate(paginas))
        item.extra["paginas"] = len(paginas)
        return item
