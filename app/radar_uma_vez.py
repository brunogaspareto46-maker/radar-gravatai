"""Roda o Radar uma vez e sai. É o que o GitHub Actions executa a cada 5 minutos.

Uso: python -m app.radar_uma_vez
"""
import logging
import sys
import time
from html import escape

import httpx

from . import config, estado, radar
from .radar.executor import rodar

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("radar")

TELEGRAM = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}"


def _partes(texto: str, limite: int = 4000) -> list[str]:
    partes = []
    while len(texto) > limite:
        corte = texto.rfind("\n", 0, limite)
        corte = corte if corte > 0 else limite
        partes.append(texto[:corte])
        texto = texto[corte:].lstrip("\n")
    partes.append(texto)
    return partes


def enviar(texto_html: str, chat: str | None = None, previa: bool = False) -> None:
    for parte in _partes(texto_html):
        for _ in range(3):
            r = httpx.post(f"{TELEGRAM}/sendMessage", timeout=30, json={
                "chat_id": chat or config.TELEGRAM_CHAT_RADAR, "text": parte, "parse_mode": "HTML",
                "link_preview_options": {"is_disabled": not previa},
            })
            if r.status_code == 429:  # limite do Telegram: espera e tenta de novo
                time.sleep(r.json().get("parameters", {}).get("retry_after", 5) + 1)
                continue
            if r.status_code != 200:
                raise RuntimeError(f"Telegram recusou a mensagem: {r.text[:300]}")
            break


def aviso_ligado() -> None:
    """Mensagem única quando o Radar começa a funcionar: confirma que o Telegram está certo."""
    linhas = []
    for fonte in radar.ativas():
        f = next((x for x in estado.status_fontes() if x["fonte"] == fonte.nome), {})
        if f.get("falhas"):
            linhas.append(f"⚠️ {escape(fonte.rotulo)}: com falha, vou continuar tentando")
        elif f.get("inicializada"):
            linhas.append(f"✅ {escape(fonte.rotulo)}")
        else:
            linhas.append(f"⏳ {escape(fonte.rotulo)}: entra na próxima rodada")
    enviar("📡 <b>Radar Gravataí ligado!</b>\n\n"
           "Já guardei o que estava publicado. A partir de agora, te aviso aqui só do que for novo.\n\n"
           "<b>Fontes monitoradas:</b>\n" + "\n".join(linhas))
    estado.marcar_aviso("radar_ligado")


def publicar_no_canal(texto_html: str) -> bool:
    """Posta no canal público. Se falhar, avisa no chat da redação (uma vez até voltar a funcionar)."""
    try:
        enviar(texto_html, chat=config.TELEGRAM_CHAT_PUBLICO, previa=True)
    except Exception as e:
        log.exception("Não consegui publicar no canal público")
        if not estado.aviso_feito("canal_erro"):
            enviar("⚠️ <b>Não consegui postar no canal público.</b>\n"
                   f"<code>{escape(str(e)[:300])}</code>\n\n"
                   "Confira se o bot é administrador do canal com permissão de publicar e se o segredo "
                   "TELEGRAM_CHAT_PUBLICO tem o @ certo do canal. Os seus alertas continuam chegando aqui.")
            estado.marcar_aviso("canal_erro")
        return False
    if estado.aviso_feito("canal_erro"):
        estado.limpar_aviso("canal_erro")
        if estado.aviso_feito("canal_publico"):  # na primeira conexão, quem avisa é conectar_canal()
            enviar("✅ O canal público voltou a receber posts.")
    return True


def conectar_canal() -> None:
    """Primeira vez com o canal configurado: post de apresentação e confirmação para a redação."""
    if publicar_no_canal("📡 <b>Gravataí Agora · Sob Vigia</b>\n\n"
                         "As notícias de Gravataí assim que saem: Câmara, Prefeitura, Diário Oficial, "
                         "licitações e imprensa local. Cada post traz um resumo e o link da fonte original."):
        estado.marcar_aviso("canal_publico")
        enviar(f"✅ <b>Canal público conectado</b> ({escape(config.TELEGRAM_CHAT_PUBLICO)}). "
               "A partir de agora, as notícias com nota 3 ou mais também vão pra lá.")


def main() -> int:
    if not config.TELEGRAM_TOKEN or not config.TELEGRAM_CHAT_RADAR:
        log.error("Configure TELEGRAM_TOKEN e TELEGRAM_CHAT_RADAR (veja o LEIA-ME).")
        return 1
    if config.TELEGRAM_CHAT_PUBLICO and not estado.aviso_feito("canal_publico"):
        conectar_canal()
    agora = time.time()
    total = 0
    for fonte in radar.ativas():
        intervalo = (config.INTERVALO_RAPIDO_MIN if fonte.rapida else config.INTERVALO_LENTO_MIN) * 60
        # Folga de 1 minuto: o agendador do GitHub às vezes atrasa um pouco.
        if agora - estado.ultima_execucao(fonte.nome) < intervalo - 60:
            continue
        try:
            alertas = rodar(fonte)
        except Exception as e:
            log.exception("Fonte %s falhou", fonte.nome)
            if estado.registrar_erro(fonte.nome, f"{type(e).__name__}: {e}"):
                enviar(f"⚠️ <b>{escape(fonte.rotulo)}</b> falhou 3 vezes seguidas.\n"
                       f"<code>{escape(str(e)[:300])}</code>\nVou continuar tentando.")
            continue
        if estado.registrar_ok(fonte.nome):
            enviar(f"✅ <b>{escape(fonte.rotulo)}</b> voltou a funcionar.")
        for a in alertas:
            if a.enviar:
                enviar(a.texto_html)
                total += 1
            if a.texto_publico and config.TELEGRAM_CHAT_PUBLICO:
                publicar_no_canal(a.texto_publico)  # se falhar, não trava os alertas da redação
            estado.marcar_vistos(fonte.nome, [a.item.uid])  # só depois de enviar: nada se perde
        log.info("%s: %d novo(s)", fonte.nome, len(alertas))
    if not estado.aviso_feito("radar_ligado"):
        aviso_ligado()
    estado.salvar()
    log.info("Rodada concluída: %d alerta(s) enviado(s).", total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
