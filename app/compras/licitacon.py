"""Compras concluídas de cada prefeitura, pelos dados do TCE-RS (LicitaCon).

Chegam com algumas semanas de atraso, mas trazem o que o PNCP não tem: quem mais concorreu.
"""
import csv
import io
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import httpx

URL_ORGAO = "https://dados.tce.rs.gov.br/dados/licitacon/licitacao/orgao/{cd}.csv.zip"

MODALIDADES = {
    "PRD": "Dispensa", "PDE": "Dispensa eletrônica", "PRI": "Inexigibilidade", "PCE": "Pregão eletrônico",
    "PRE": "Pregão eletrônico", "PRP": "Pregão presencial", "CCE": "Concorrência eletrônica",
    "CNC": "Concorrência", "TMP": "Tomada de preços", "CPC": "Credenciamento", "CHP": "Chamada pública",
    "LEE": "Leilão eletrônico", "CPP": "Concorrência presencial", "CCP": "Concorrência presencial",
}
COMPETITIVAS = {"PCE", "PRE", "PRP", "CCE", "CNC", "TMP", "CPP", "CCP"}
DISPENSAS = {"PRD", "PDE"}


@dataclass
class Licitacao:
    chave: tuple
    modalidade: str
    numero: str
    objeto: str
    valor: float
    homologacao: str
    fundamento: str
    link: str
    vencedor: str = ""
    itens: list = field(default_factory=list)          # (nr, desc, und, qtd, unit_homologado, cnpj_vencedor)
    licitantes: list = field(default_factory=list)     # documentos dos participantes

    @property
    def uid(self) -> str:
        return "tce:" + ":".join(self.chave)

    @property
    def nome_modalidade(self) -> str:
        return MODALIDADES.get(self.modalidade, self.modalidade)


def _f(x: str) -> float:
    try:
        return float(x or 0)
    except ValueError:
        return 0.0


def _linhas(z: zipfile.ZipFile, nome: str):
    with z.open(nome) as bruto:
        leitor = csv.reader(io.TextIOWrapper(bruto, encoding="utf-8-sig", errors="replace", newline=""))
        cab = next(leitor)
        for l in leitor:
            if len(l) >= len(cab):
                yield cab, l


def carregar(cd_orgao: str) -> list[Licitacao]:
    r = httpx.get(URL_ORGAO.format(cd=cd_orgao), timeout=300, follow_redirects=True)
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    lics: dict[tuple, Licitacao] = {}
    for cab, l in _linhas(z, "licitacao.csv"):
        ix = {c: i for i, c in enumerate(cab)}
        g = lambda c: l[ix[c]]  # noqa: E731
        chave = (g("CD_ORGAO"), g("NR_LICITACAO"), g("ANO_LICITACAO"), g("CD_TIPO_MODALIDADE"))
        lics[chave] = Licitacao(
            chave=chave, modalidade=g("CD_TIPO_MODALIDADE"), numero=f"{g('NR_LICITACAO')}/{g('ANO_LICITACAO')}",
            objeto=" ".join(g("DS_OBJETO").split()), valor=_f(g("VL_HOMOLOGADO")) or _f(g("VL_LICITACAO")),
            homologacao=g("DT_HOMOLOGACAO"), fundamento=g("CD_TIPO_FUNDAMENTACAO"),
            link=g("LINK_LICITACON_CIDADAO"), vencedor=g("NR_DOCUMENTO_VENCEDOR"),
        )
    for cab, l in _linhas(z, "item.csv"):
        # O arquivo tem duas colunas TP_DOCUMENTO/NR_DOCUMENTO: a primeira é a do vencedor do item.
        ix = {}
        for i, c in enumerate(cab):
            ix.setdefault(c, i)
        lic = lics.get((l[ix["CD_ORGAO"]], l[ix["NR_LICITACAO"]], l[ix["ANO_LICITACAO"]], l[ix["CD_TIPO_MODALIDADE"]]))
        if lic:
            lic.itens.append((l[ix["NR_ITEM"]], l[ix["DS_ITEM"]], l[ix["SG_UNIDADE_MEDIDA"]], _f(l[ix["QT_ITENS"]]),
                              _f(l[ix["VL_UNITARIO_HOMOLOGADO"]]), l[ix["NR_DOCUMENTO"]]))
    for cab, l in _linhas(z, "licitante.csv"):
        ix = {}
        for i, c in enumerate(cab):
            ix.setdefault(c, i)
        lic = lics.get((l[ix["CD_ORGAO"]], l[ix["NR_LICITACAO"]], l[ix["ANO_LICITACAO"]], l[ix["CD_TIPO_MODALIDADE"]]))
        doc = l[ix["NR_DOCUMENTO"]]
        if lic and doc and doc not in lic.licitantes:
            lic.licitantes.append(doc)
    return list(lics.values())


def vencedores(lic: Licitacao) -> dict[str, float]:
    """Quanto cada empresa ganhou nesta licitação (pelos itens; se não houver, o vencedor geral)."""
    total: dict[str, float] = defaultdict(float)
    for _, _, _, qtd, unit, doc in lic.itens:
        if doc and unit:
            total[doc] += qtd * unit
    if not total and lic.vencedor:
        total[lic.vencedor] = lic.valor
    return dict(total)


def fracionamento(lic: Licitacao, todas: list[Licitacao], limite: float, janela_dias: int = 90) -> list[str]:
    """Várias dispensas para a mesma empresa em pouco tempo, somando mais que o limite da dispensa."""
    if lic.modalidade not in DISPENSAS or not lic.homologacao:
        return []
    fim = date.fromisoformat(lic.homologacao[:10])
    ini = fim - timedelta(days=janela_dias)
    sinais = []
    for doc in vencedores(lic):
        mesmas = []
        for o in todas:
            if o.modalidade in DISPENSAS and o.homologacao and doc in vencedores(o):
                d = date.fromisoformat(o.homologacao[:10])
                if ini <= d <= fim:
                    mesmas.append(o)
        soma = sum(vencedores(o)[doc] for o in mesmas)
        if len(mesmas) >= 3 and soma > limite:
            from .fornecedor import moeda
            sinais.append(f"{len(mesmas)} dispensas para a mesma empresa em {janela_dias} dias, somando "
                          f"{moeda(soma)} (o limite da dispensa é {moeda(limite)}): possível fracionamento")
    return sinais
