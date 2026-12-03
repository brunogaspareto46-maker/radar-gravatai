"""Notícias oficiais das Prefeituras de Gravataí e Cachoeirinha (portal atende.net, da IPM).

O portal da IPM monta a lista de notícias com JavaScript, então usamos um navegador
sem tela (Playwright/Chromium) só para esta fonte.
"""
import re

from .base import Fonte, Item

LISTA = "https://gravatai.atende.net/cidadao/noticia"
LISTA_CACHOEIRINHA = "https://cachoeirinha.atende.net/cidadao/noticia"


def _limpar(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


class PrefeituraNoticias(Fonte):
    nome = "prefeitura_noticias"
    rotulo = "Prefeitura de Gravataí · Notícia oficial"
    lista = LISTA

    def listar(self) -> list[Item]:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            nav = p.chromium.launch(args=["--no-sandbox"])
            try:
                pagina = nav.new_page()
                pagina.goto(self.lista, wait_until="domcontentloaded", timeout=60_000)
                pagina.wait_for_selector("a.registroConsultaNoticia", timeout=60_000)
                dados = pagina.eval_on_selector_all(
                    "a.registroConsultaNoticia",
                    "els => els.map(a => ({href: a.href, texto: a.innerText}))",
                )
            finally:
                nav.close()
        itens, vistos = [], set()
        for d in dados:
            href = d["href"].split("#")[0]
            if "/cidadao/noticia/" not in href or href in vistos:
                continue
            vistos.add(href)
            linhas = [l.strip() for l in (d["texto"] or "").split("\n") if l.strip()]
            titulo = linhas[0] if linhas else href.rsplit("/", 1)[-1].replace("-", " ")
            itens.append(Item(fonte=self.nome, uid=href.rsplit("/", 1)[-1], titulo=_limpar(titulo), url=href,
                              texto=_limpar(" ".join(linhas))))
        if not itens:
            raise RuntimeError("Nenhuma notícia encontrada no portal da Prefeitura.")
        return itens

    def detalhar(self, item: Item) -> Item:
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as p:
                nav = p.chromium.launch(args=["--no-sandbox"])
                try:
                    pagina = nav.new_page()
                    pagina.goto(item.url, wait_until="networkidle", timeout=60_000)
                    corpo = pagina.inner_text("main") if pagina.query_selector("main") else pagina.inner_text("body")
                finally:
                    nav.close()
            item.texto = f"Título: {item.titulo}\n\n{_limpar(corpo)[:15000]}"
        except Exception:
            pass  # sem o corpo, a IA analisa só título e chamada
        return item
