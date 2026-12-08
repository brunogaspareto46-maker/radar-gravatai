"""Compara o preço unitário de cada item com o que outros órgãos do RS pagaram."""
import logging
from dataclasses import dataclass

from pydantic import BaseModel

from .. import config, llm
from .referencia import Comparavel, Indice, mediana, unidade

log = logging.getLogger(__name__)


@dataclass
class ItemCompra:
    numero: str
    descricao: str
    unidade: str
    quantidade: float
    valor_unitario: float

    @property
    def total(self) -> float:
        return self.quantidade * self.valor_unitario


@dataclass
class PrecoSuspeito:
    item: ItemCompra
    mediana: float
    comparaveis: list[Comparavel]

    @property
    def vezes(self) -> float:
        return self.item.valor_unitario / self.mediana

    @property
    def excesso(self) -> float:
        return (self.item.valor_unitario - self.mediana) * self.item.quantidade


class MesmoProduto(BaseModel):
    iguais: list[int]


SISTEMA = """Você ajuda a comparar preços de compras públicas. Recebe um item comprado por uma prefeitura \
e uma lista numerada de itens comprados por outros órgãos. Diga quais itens da lista são o MESMO produto \
ou serviço, com a mesma especificação (tamanho, dosagem, volume, potência, material, apresentação), de \
modo que comparar o preço unitário seja justo. Na dúvida, deixe de fora. Devolva os números em "iguais"."""


def _confirmar(item: ItemCompra, cs: list[Comparavel]) -> list[Comparavel]:
    """A busca por palavras acha parecidos; a IA confere se é mesmo o mesmo produto."""
    lista = "\n".join(f"[{i}] {c.descricao} ({c.unidade})" for i, c in enumerate(cs, 1))
    try:
        r = llm.perguntar(SISTEMA, f"Item da prefeitura: {item.descricao} ({item.unidade})\n\nOutros órgãos:\n{lista}",
                          MesmoProduto)
    except Exception as e:
        log.warning("IA não conferiu o item %s: %s", item.numero, e)
        return []  # sem confirmação, não acusamos preço alto
    return [cs[i - 1] for i in r.iguais if 1 <= i <= len(cs)]


def analisar(itens: list[ItemCompra], indice: Indice, excluir_orgaos: set[str]) -> list[PrecoSuspeito]:
    suspeitos = []
    # Os itens de maior valor primeiro: é onde o dinheiro está e economiza consultas à IA.
    for item in sorted(itens, key=lambda i: -i.total)[: config.COMPRAS_ITENS_POR_COMPRA]:
        if item.valor_unitario <= 0 or item.total < config.COMPRAS_VALOR_MINIMO_ITEM:
            continue
        # Obra ou serviço contratado "por pacote" (quantidade 1 ou 2): cada um é de um tamanho, não dá para comparar.
        if item.quantidade <= 2 and unidade(item.unidade) in ("UN", "SV", "MES"):
            continue
        cs = indice.comparaveis(item.descricao, item.unidade, excluir_orgaos)
        if len(cs) < config.COMPRAS_MIN_COMPARAVEIS:
            continue
        valores = sorted(c.valor for c in cs)
        q1, q3 = valores[len(valores) // 4], valores[(3 * len(valores)) // 4]
        if q1 <= 0 or q3 / q1 > 6:  # parecidos com preços muito diferentes entre si: são coisas diferentes
            continue
        med = mediana(cs)
        if med <= 0 or item.valor_unitario < config.COMPRAS_FATOR_ALERTA * med:
            continue
        # Passou no filtro grosso: agora a IA confere a lista e recalculamos.
        cs = _confirmar(item, cs[:15])
        if len(cs) < config.COMPRAS_MIN_COMPARAVEIS:
            continue
        med = mediana(cs)
        s = PrecoSuspeito(item, med, cs)
        if s.vezes >= config.COMPRAS_FATOR_ALERTA and s.excesso >= config.COMPRAS_EXCESSO_MINIMO:
            suspeitos.append(s)
    return sorted(suspeitos, key=lambda s: -s.excesso)
