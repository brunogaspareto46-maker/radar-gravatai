"""Fontes por RSS: sites locais, vídeos/transmissões no YouTube e Google Notícias."""
import re
from html import unescape
from urllib.parse import quote

import feedparser

from .. import config
from .base import Fonte, Item, cliente_http


def _ler_feed(url: str):
    with cliente_http() as http:
        r = http.get(url)
        r.raise_for_status()
    feed = feedparser.parse(r.content)
    if feed.bozo and not feed.entries:
        raise RuntimeError(f"Feed inválido: {feed.bozo_exception}")
    return feed


class YouTube(Fonte):
    nome = "youtube"
    rotulo = "YouTube · vídeo ou transmissão"
    rapida = True

    def listar(self) -> list[Item]:
        itens = []
        for canal in config.YOUTUBE_CANAIS:
            feed = _ler_feed(f"https://www.youtube.com/feeds/videos.xml?channel_id={canal}")
            autor = feed.feed.get("title", canal)
            for e in feed.entries:
                itens.append(Item(fonte=self.nome, uid=e.get("yt_videoid") or e.link, titulo=e.title,
                                  url=e.link, data=f"{autor} · {e.get('published', '')[:10]}",
                                  texto=f"Canal: {autor}\nTítulo: {e.title}\nDescrição: {e.get('summary', '')[:3000]}"))
        return itens


class GoogleNoticias(Fonte):
    """Serve para saber quando outro veículo publicou algo sobre Gravataí."""
    nome = "google_noticias"
    rotulo = "Na imprensa"
    rapida = False
    max_por_rodada = 25

    def listar(self) -> list[Item]:
        itens, vistos = [], set()
        for busca in config.GOOGLE_NEWS_BUSCAS:
            url = (f"https://news.google.com/rss/search?q={quote(busca)}+when:2d"
                   "&hl=pt-BR&gl=BR&ceid=BR:pt-419")
            for e in _ler_feed(url).entries:
                if (e.get("id") or e.link) in vistos:  # a mesma notícia pode aparecer em duas buscas
                    continue
                vistos.add(e.get("id") or e.link)
                veiculo = (e.get("source") or {}).get("title", "")
                itens.append(Item(fonte=self.nome, uid=e.get("id") or e.link, titulo=e.title, url=e.link,
                                  data=f"{veiculo} · {e.get('published', '')[:16]}",
                                  texto=f"Manchete: {e.title}\nVeículo: {veiculo}"))
        return itens


def _sem_html(t: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


class SitesLocais(Fonte):
    """Portais de notícia da região (Giro de Gravataí, O Repórter...). A IA descarta o que não for de Gravataí."""
    nome = "sites_locais"
    rotulo = "Site local"
    rapida = True

    def listar(self) -> list[Item]:
        itens, erros = [], []
        for url in config.SITES_LOCAIS:
            try:
                feed = _ler_feed(url)
            except Exception as e:  # um site fora do ar não derruba os outros
                erros.append(f"{url}: {e}")
                continue
            site = feed.feed.get("title", url)
            for e in feed.entries:
                corpo = (e.get("content") or [{}])[0].get("value") or e.get("summary", "")
                itens.append(Item(fonte=self.nome, uid=e.get("id") or e.link, titulo=e.title, url=e.link,
                                  data=f"{site} · {e.get('published', '')[:16]}",
                                  texto=f"Site: {site}\nTítulo: {e.title}\n\n{_sem_html(corpo)[:6000]}"))
        if erros and not itens:
            raise RuntimeError("; ".join(erros))
        return itens
