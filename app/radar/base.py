"""Estrutura comum a todas as fontes do Radar."""
from dataclasses import dataclass, field

import httpx

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def cliente_http(**kw) -> httpx.Client:
    kw.setdefault("timeout", 60)
    return httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, **kw)


@dataclass
class Item:
    fonte: str          # nome interno da fonte
    uid: str            # identificador único dentro da fonte
    titulo: str
    url: str
    data: str = ""      # como a fonte mostra (texto livre)
    texto: str = ""     # conteúdo que a IA vai ler
    extra: dict = field(default_factory=dict)


class Fonte:
    nome = "base"            # identificador interno (usado no banco e em FONTES_DESLIGADAS)
    rotulo = "Fonte"         # como aparece no Telegram
    rapida = True            # True = INTERVALO_RAPIDO_MIN, False = INTERVALO_LENTO_MIN
    tipo_analise = "item"    # "item" (um alerta por item) ou "diario" (edição inteira do Diário Oficial)
    max_por_rodada = 15      # proteção contra enxurrada
    publico = True           # False = nunca vai para o canal público (ex.: fontes de Cachoeirinha)

    def __init__(self, **ajustes):
        """Permite reaproveitar a mesma fonte para outra cidade, ex.: CamaraDocumentos(base=..., nome=...)."""
        for chave, valor in ajustes.items():
            setattr(self, chave, valor)

    def listar(self) -> list[Item]:
        """Retorna os itens mais recentes visíveis na fonte (novos e antigos)."""
        raise NotImplementedError

    def detalhar(self, item: Item) -> Item:
        """Busca o conteúdo completo de um item novo (só é chamado para itens nunca vistos)."""
        return item
