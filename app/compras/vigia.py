"""Vigia de Compras: procura indícios de superfaturamento e de empresas suspeitas nas compras das prefeituras.

Uso: python -m app.compras.vigia   (o GitHub Actions roda a cada 3 horas)

Duas frentes:
- PNCP (tempo real): cada compra nova tem o preço estimado de cada item comparado com o RS; quando sai o
  resultado, o preço homologado e as empresas vencedoras são checados.
- TCE-RS (LicitaCon, com semanas de atraso): compras concluídas, com quem concorreu: concorrente único,
  concorrentes com sócio em comum, fracionamento de dispensas, preço homologado.
Tudo vai só para o chat da redação. São indícios para apurar, nunca acusação pronta.
"""
import hashlib
import logging
import sys
import tempfile
import time
from datetime import date, timedelta
from html import escape
from pathlib import Path

from .. import config, estado
from ..radar_uma_vez import enviar
from . import fornecedor, licitacon, pncp, precos
from .fornecedor import moeda
from .referencia import Indice, caminho_indice, construir

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("vigia")

MAX_ANALISES = 6       # compras novas analisadas por frente em cada rodada (o resto fica para a próxima)
MAX_RESULTADOS = 40    # compras abertas conferidas por rodada à espera do resultado
DIAS_INICIAIS = 60     # na primeira vez, olha as compras do TCE homologadas nos últimos 60 dias
AVISO = "<i>⚠️ Indícios para apuração, não prova de irregularidade. Confira os documentos antes de publicar.</i>"


# ---------------------------------------------------------------- texto dos alertas
def _data_br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if len(d) >= 10 else d


def _bloco_precos(suspeitos: list[precos.PrecoSuspeito], rotulo: str) -> list[str]:
    if not suspeitos:
        return []
    linhas = [f"\n💸 <b>Preços acima do que o RS paga</b> ({rotulo})"]
    for s in suspeitos[:6]:
        it = s.item
        exemplos = sorted(s.comparaveis, key=lambda c: abs(c.valor - s.mediana))[:3]
        ex = "; ".join(f'<a href="{escape(c.link, quote=True)}">{escape(c.orgao.title())} '
                       f"({_data_br(c.data)}): {moeda(c.valor)}</a>" if c.link else
                       f"{escape(c.orgao.title())}: {moeda(c.valor)}" for c in exemplos)
        linhas.append(
            f"• <b>Item {escape(it.numero)}</b>: {escape(it.descricao[:140])} ({escape(it.unidade)}, "
            f"{it.quantidade:g} un.)\n"
            f"  {moeda(it.valor_unitario)} cada · mediana no RS {moeda(s.mediana)} em {len(s.comparaveis)} compras "
            f"(<b>{s.vezes:.1f}x</b>) · ≈ <b>{moeda(s.excesso)} a mais</b>\n"
            f"  Exemplos: {ex}")
    return linhas


def _bloco_empresas(vencedores: dict[str, float], data: str) -> list[str]:
    linhas = []
    for doc, valor in sorted(vencedores.items(), key=lambda x: -x[1])[:5]:
        emp = fornecedor.buscar(doc)
        if not emp:
            continue
        sinais = fornecedor.sinais(emp, valor, data)
        if sinais:
            linhas.append(f"• <b>{escape(emp.nome)}</b> (CNPJ {doc}, {escape(emp.cidade)}), ganhou {moeda(valor)}. "
                          f"Atividade: {escape(emp.atividade)}")
            linhas.extend(f"  – {x}" for x in sinais)
    return (["\n🏢 <b>Empresa vencedora</b>"] + linhas) if linhas else []


def _alerta(cidade: str, titulo: str, objeto: str, info: str, blocos: list[str], links: list[tuple[str, str]]) -> str:
    rodape = "  ·  ".join(f'<a href="{escape(u, quote=True)}">{escape(n)}</a>' for n, u in links if u)
    return "\n".join([f"🚩 <b>Vigia de Compras · {escape(cidade)}</b>", f"<b>{escape(titulo)}</b>",
                      escape(objeto[:300]), f"<i>{escape(info)}</i>", *blocos, "", f"🔗 {rodape}", AVISO])


# ---------------------------------------------------------------- frente PNCP (tempo real)
def frente_pncp(cd: str, cidade: str, cnpj: str, indice: Indice) -> list[str]:
    fonte = f"compras_pncp_{cd}"
    abertas = estado.dados(f"abertas_{cd}")
    alertas = []
    feitas = 0
    for c in sorted(pncp.compras_recentes(cnpj), key=lambda c: c.get("dataPublicacaoPncp") or ""):
        uid = c["numeroControlePNCP"]
        if estado.ja_visto(fonte, uid):
            continue
        if feitas >= MAX_ANALISES:
            break
        feitas += 1
        ano, seq = c["anoCompra"], c["sequencialCompra"]
        modalidade = c.get("modalidadeNome") or pncp.MODALIDADES.get(c.get("modalidadeId"), "Compra")
        objeto = pncp.conserta(c.get("objetoCompra"))
        suspeitos = precos.analisar(pncp.itens_estimados(pncp.itens(cnpj, ano, seq)), indice, {cd})
        if suspeitos:
            alertas.append(_alerta(
                cidade, f"{pncp.conserta(modalidade)} {seq}/{ano}", objeto,
                f"Compra nova · valor estimado {moeda(c.get('valorTotalEstimado') or 0)}",
                _bloco_precos(suspeitos, "preço estimado pela Prefeitura; o resultado ainda não saiu"),
                [("Ver no PNCP", pncp.link(c))]))
        abertas[uid] = [ano, seq, (c.get("dataPublicacaoPncp") or "")[:10], modalidade, objeto]
        estado.marcar_vistos(fonte, [uid])

    # Compras à espera do resultado: quando sai, confere preço homologado e empresas vencedoras.
    limite = (date.today() - timedelta(days=150)).isoformat()
    for uid, (ano, seq, publicada, modalidade, objeto) in sorted(abertas.items(), key=lambda x: x[1][2])[:MAX_RESULTADOS]:
        if publicada < limite:
            abertas.pop(uid, None)
            continue
        try:
            c = pncp.compra(cnpj, ano, seq)
        except Exception as e:
            log.warning("Não consegui conferir a compra %s: %s", uid, e)
            continue
        if not c.get("valorTotalHomologado"):
            continue
        abertas.pop(uid, None)
        itens_res, vencedores = [], {}
        lista = sorted(pncp.itens(cnpj, ano, seq), key=lambda i: -(i.get("valorTotal") or 0))
        for i in [i for i in lista if i.get("temResultado")][: config.COMPRAS_ITENS_POR_COMPRA]:
            for res in pncp.resultados(cnpj, ano, seq, i["numeroItem"]):
                unit = float(res.get("valorUnitarioHomologado") or 0)
                qtd = float(res.get("quantidadeHomologada") or i.get("quantidade") or 0)
                doc = res.get("niFornecedor") or ""
                itens_res.append(precos.ItemCompra(str(i["numeroItem"]), pncp.conserta(i.get("descricao")),
                                                   pncp.conserta(i.get("unidadeMedida")), qtd, unit))
                if doc:
                    vencedores[doc] = vencedores.get(doc, 0) + unit * qtd
        data = (c.get("dataAtualizacao") or date.today().isoformat())[:10]
        blocos = _bloco_precos(precos.analisar(itens_res, indice, {cd}), "preço homologado") + \
            _bloco_empresas(vencedores, data)
        if blocos:
            alertas.append(_alerta(cidade, f"{pncp.conserta(modalidade)} {seq}/{ano} · resultado", objeto,
                                   f"Homologado: {moeda(c['valorTotalHomologado'])}", blocos,
                                   [("Ver no PNCP", pncp.link(c))]))
    return alertas


# ---------------------------------------------------------------- frente TCE-RS (compras concluídas)
def frente_tce(cd: str, cidade: str, indice: Indice) -> list[str]:
    fonte = f"compras_tce_{cd}"
    todas = licitacon.carregar(cd)
    homologadas = sorted([l for l in todas if l.homologacao], key=lambda l: l.homologacao)
    if not estado.fonte_inicializada(fonte):
        corte = (date.today() - timedelta(days=DIAS_INICIAIS)).isoformat()
        estado.marcar_vistos(fonte, [l.uid for l in homologadas if l.homologacao < corte])
        estado.marcar_inicializada(fonte)
    alertas, feitas = [], 0
    for lic in reversed(homologadas):  # das mais novas para as mais antigas
        if estado.ja_visto(fonte, lic.uid):
            continue
        if feitas >= MAX_ANALISES:
            break
        feitas += 1
        blocos = []
        itens = [precos.ItemCompra(nr, d, u, q, v) for nr, d, u, q, v, _ in lic.itens if v > 0]
        blocos += _bloco_precos(precos.analisar(itens, indice, {cd}), "preço homologado")

        outros = []
        if lic.modalidade in licitacon.COMPETITIVAS and len(lic.licitantes) == 1:
            outros.append("Só <b>uma empresa</b> participou da disputa")
        if 2 <= len(lic.licitantes) <= 10:
            empresas = [e for e in (fornecedor.buscar(d) for d in lic.licitantes) if e]
            outros += [escape(x) for x in fornecedor.socios_em_comum(empresas)]
        outros += licitacon.fracionamento(lic, todas, config.COMPRAS_LIMITE_DISPENSA)
        if "VIII" in lic.fundamento.upper() and lic.valor >= 100_000:
            outros.append(f"Dispensa por <b>emergência</b> de {moeda(lic.valor)}")
        if outros:
            blocos += ["\n🔎 <b>Na forma da compra</b>"] + [f"• {x}" for x in outros]
        blocos += _bloco_empresas(licitacon.vencedores(lic), lic.homologacao)

        if blocos:
            alertas.append(_alerta(
                cidade, f"{lic.nome_modalidade} {lic.numero}", lic.objeto,
                f"Homologada em {_data_br(lic.homologacao)} · {moeda(lic.valor)} · "
                f"{len(lic.licitantes)} participante(s)", blocos, [("Ver no TCE-RS", lic.link)]))
        estado.marcar_vistos(fonte, [lic.uid])
    return alertas


# ---------------------------------------------------------------- rodada
def preparar_indice() -> Indice:
    caminho = caminho_indice()
    if not caminho.exists() or time.time() - caminho.stat().st_mtime > 20 * 3600:
        ano = date.today().year
        log.info("Montando o índice de preços do RS (%d e %d)...", ano - 1, ano)
        with tempfile.TemporaryDirectory() as tmp:
            construir(caminho, [ano - 1, ano], Path(tmp))
    return Indice(caminho)


def _rodar(nome: str, rotulo: str, funcao, *args) -> list[str]:
    try:
        alertas = funcao(*args)
    except Exception as e:
        log.exception("%s falhou", nome)
        if estado.registrar_erro(nome, f"{type(e).__name__}: {e}"):
            enviar(f"⚠️ <b>Vigia de Compras · {escape(rotulo)}</b> falhou 3 vezes seguidas.\n"
                   f"<code>{escape(str(e)[:300])}</code>\nVou continuar tentando.")
        return []
    if estado.registrar_ok(nome):
        enviar(f"✅ <b>Vigia de Compras · {escape(rotulo)}</b> voltou a funcionar.")
    return alertas


def main() -> int:
    if not config.TELEGRAM_TOKEN or not config.TELEGRAM_CHAT_RADAR:
        log.error("Configure TELEGRAM_TOKEN e TELEGRAM_CHAT_RADAR.")
        return 1
    indice = preparar_indice()
    total = 0
    for cd, (cidade, cnpj) in config.COMPRAS_ORGAOS.items():
        for nome, rotulo, funcao, args in (
            (f"compras_pncp_{cd}", f"{cidade} (PNCP)", frente_pncp, (cd, cidade, cnpj, indice)),
            (f"compras_tce_{cd}", f"{cidade} (TCE-RS)", frente_tce, (cd, cidade, indice)),
        ):
            for texto in _rodar(nome, rotulo, funcao, *args):
                enviar(texto)
                total += 1
            estado.salvar()
    # Mensagem de boas-vindas uma vez por bot (se trocar para um bot só do Vigia, ele se apresenta de novo).
    ligado = "vigia_ligado_" + hashlib.sha256(config.TELEGRAM_TOKEN.encode()).hexdigest()[:8]
    if not estado.aviso_feito(ligado):
        enviar("🚩 <b>Vigia de Compras ligado!</b>\n\nA cada 3 horas eu comparo os preços das compras de "
               "Gravataí e Cachoeirinha com o que outros órgãos do RS pagaram e checo as empresas vencedoras. "
               "Só te aviso quando encontrar algum indício.")
        estado.marcar_aviso(ligado)
    estado.salvar()
    log.info("Vigia concluído: %d alerta(s).", total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
