"""Roda uma fonte: descobre o que é novo, manda a IA analisar e monta os alertas."""
import logging
from dataclasses import dataclass
from html import escape

from .. import config, ia
from .. import estado as db
from .base import Fonte, Item

log = logging.getLogger(__name__)

ICONE = {5: "🔴", 4: "🟠", 3: "🟡", 2: "⚪", 1: "▫️"}


@dataclass
class Alerta:
    item: Item
    texto_html: str     # pronto para o Telegram
    enviar: bool        # False = abaixo da relevância mínima (só marca como visto)


def _alerta_item(fonte: Fonte, item: Item) -> Alerta:
    try:
        a = ia.analisar_item(fonte.rotulo, item.titulo, item.url, item.texto)
        rel, resumo, porque, angulo, manchete = a.relevancia, a.resumo, a.por_que_importa, a.angulo, a.manchete
    except Exception as e:  # sem análise, o alerta sai assim mesmo: melhor saber do que perder
        log.warning("Falha na análise de %s/%s: %s", fonte.nome, item.uid, e)
        rel, resumo, porque, angulo, manchete = 3, "(não foi possível analisar automaticamente)", "", "", ""
    partes = [f"{ICONE[rel]} <b>{escape(fonte.rotulo)}</b>", f"<b>{escape(item.titulo)}</b>"]
    if item.data:
        partes.append(f"<i>{escape(item.data)}</i>")
    partes.append("")
    partes.append(escape(resumo))
    if porque:
        partes.append(f"💡 {escape(porque)}")
    if angulo:
        partes.append(f"🎯 {escape(angulo)}")
    if manchete:
        partes.append(f"📣 <b>Manchete:</b> {escape(manchete)}")
    partes.append(f'\n🔗 <a href="{escape(item.url, quote=True)}">Abrir</a>  ·  relevância {rel}/5')
    return Alerta(item, "\n".join(partes), enviar=rel >= config.RELEVANCIA_MINIMA)


def _alerta_diario(fonte: Fonte, item: Item) -> Alerta:
    cab = (f"📰 <b>{escape(fonte.rotulo)}</b>\n<b>{escape(item.titulo)}</b> — {escape(item.data)}"
           f" · {item.extra.get('paginas', '?')} páginas")
    link = f'🔗 <a href="{escape(item.url, quote=True)}">Abrir edição</a>'
    try:
        a = ia.analisar_diario(item.titulo, item.data, item.texto)
    except Exception as e:
        log.warning("Falha na análise do Diário %s: %s", item.uid, e)
        return Alerta(item, f"{cab}\n\n(Edição nova publicada; não foi possível analisar automaticamente.)\n\n{link}", True)
    destaques = [d for d in a.destaques if d.relevancia >= config.RELEVANCIA_MINIMA]
    linhas = [cab, "", escape(a.visao_geral), ""]
    if not destaques:
        linhas.append("Nenhum destaque relevante nesta edição.")
    for d in destaques:
        manchete = f"📣 {escape(d.manchete)}\n" if d.manchete else ""
        linhas.append(f"{ICONE[d.relevancia]} <b>{escape(d.titulo)}</b> (p. {d.pagina})\n{escape(d.resumo)}\n{manchete}")
    linhas.append(link)
    return Alerta(item, "\n".join(linhas), enviar=True)


def rodar(fonte: Fonte) -> list[Alerta]:
    """Executa a fonte. Na primeira vez, só memoriza o que já existe (sem alertar)."""
    itens = fonte.listar()
    if not db.fonte_inicializada(fonte.nome):
        db.marcar_vistos(fonte.nome, [i.uid for i in itens])
        db.marcar_inicializada(fonte.nome)
        log.info("Fonte %s inicializada com %d itens já existentes.", fonte.nome, len(itens))
        return []
    novos = [i for i in itens if not db.ja_visto(fonte.nome, i.uid)]
    if len(novos) > fonte.max_por_rodada:
        log.warning("%s: %d itens novos; processando %d agora e o resto na próxima rodada.",
                    fonte.nome, len(novos), fonte.max_por_rodada)
    novos = list(reversed(novos))[: fonte.max_por_rodada]  # do mais antigo para o mais novo
    alertas = []
    for item in novos:
        item = fonte.detalhar(item)
        if item.extra.get("ignorar"):
            db.marcar_vistos(fonte.nome, [item.uid])
            continue
        alerta = _alerta_diario(fonte, item) if fonte.tipo_analise == "diario" else _alerta_item(fonte, item)
        alertas.append(alerta)
    return alertas
