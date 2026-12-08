"""Compras novas no PNCP, em tempo real: itens com preço estimado e, depois, o resultado."""
import logging
from datetime import date, timedelta

from ..radar.base import cliente_http
from ..radar.pncp import MODALIDADES as MODALIDADES_PNCP
from .precos import ItemCompra

log = logging.getLogger(__name__)
CONSULTA = "https://pncp.gov.br/api/consulta/v1"
API = "https://pncp.gov.br/api/pncp/v1"
MODALIDADES = {**MODALIDADES_PNCP, 1: "Leilão eletrônico", 13: "Leilão presencial"}


def conserta(t: str) -> str:
    """Alguns campos do PNCP vêm com acentos quebrados ("NÃ£o"); desfaz quando dá."""
    if t and "Ã" in t:
        try:
            return t.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return t or ""


def compras_recentes(cnpj: str, dias: int = 7) -> list[dict]:
    fim = date.today()
    ini = fim - timedelta(days=dias)
    saida = []
    with cliente_http(timeout=90) as http:
        for cod in MODALIDADES_PNCP:
            for pagina in range(1, 4):
                r = http.get(f"{CONSULTA}/contratacoes/publicacao", params={
                    "dataInicial": ini.strftime("%Y%m%d"), "dataFinal": fim.strftime("%Y%m%d"),
                    "codigoModalidadeContratacao": cod, "cnpj": cnpj, "pagina": pagina, "tamanhoPagina": 50})
                if r.status_code == 204 or not r.content:
                    break
                r.raise_for_status()
                d = r.json()
                saida.extend(d.get("data") or [])
                if pagina >= (d.get("totalPaginas") or 1):
                    break
    return saida


def compra(cnpj: str, ano: int, seq: int) -> dict:
    with cliente_http(timeout=90) as http:
        r = http.get(f"{API}/orgaos/{cnpj}/compras/{ano}/{seq}")
        r.raise_for_status()
        return r.json()


def itens(cnpj: str, ano: int, seq: int) -> list[dict]:
    saida = []
    with cliente_http(timeout=90) as http:
        for pagina in range(1, 11):
            r = http.get(f"{API}/orgaos/{cnpj}/compras/{ano}/{seq}/itens",
                         params={"pagina": pagina, "tamanhoPagina": 500})
            if r.status_code == 204 or not r.content:
                break
            r.raise_for_status()
            lote = r.json()
            saida.extend(lote)
            if len(lote) < 500:
                break
    return saida


def resultados(cnpj: str, ano: int, seq: int, nr_item: int) -> list[dict]:
    with cliente_http(timeout=90) as http:
        r = http.get(f"{API}/orgaos/{cnpj}/compras/{ano}/{seq}/itens/{nr_item}/resultados")
        if r.status_code == 204 or not r.content:
            return []
        r.raise_for_status()
        return r.json()


def itens_estimados(lista: list[dict]) -> list[ItemCompra]:
    return [ItemCompra(str(i.get("numeroItem")), conserta(i.get("descricao")), conserta(i.get("unidadeMedida")),
                       float(i.get("quantidade") or 0), float(i.get("valorUnitarioEstimado") or 0))
            for i in lista if not i.get("orcamentoSigiloso")]


def link(c: dict) -> str:
    org = c.get("orgaoEntidade") or {}
    return f"https://pncp.gov.br/app/editais/{org.get('cnpj')}/{c.get('anoCompra')}/{c.get('sequencialCompra')}"
