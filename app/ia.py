"""IA do Radar (pautas e Diário Oficial): open source gratuita (API da Groq ou Ollama local)."""
import re

from pydantic import BaseModel

from . import config, llm

# Limites pensados para um modelo pequeno rodando em processador comum.
LIMITE_ITEM = 6000        # caracteres de cada documento enviados ao modelo
LIMITE_BLOCO_DIARIO = 7000
TRECHO_ATO = 450


class RecusaIA(Exception):
    pass


# =====================================================================
# Radar: triagem de cada item novo (modelo local)
# =====================================================================
SISTEMA_RADAR = """Você faz a triagem de pautas do Sob Vigia, veículo independente de Gravataí (RS) \
que fiscaliza o poder público de Gravataí e da vizinha Cachoeirinha: Prefeituras e Câmaras de Vereadores. \
Responda sempre em português do Brasil e só com base no texto recebido. Não invente nomes, números ou fatos.

Prioridades da redação:
- Só interessa o que for sobre Gravataí ou Cachoeirinha (RS). Notícia de outra cidade (Canoas, Porto \
Alegre, Cachoeirinha de outro estado...) sem ligação direta com essas duas recebe relevancia 1.
- Política vem primeiro: Prefeitura, Câmara, vereadores, partidos, eleições, orçamento, contratos e cargos.
- Em seguida, pautas sociais: servidores e trabalhadores, saúde e educação públicas, moradia, transporte \
público, saneamento, meio ambiente, enchentes, direitos, desigualdade, movimentos sociais e comunitários, \
terceirizações e privatizações de serviços públicos.
- Esporte, entretenimento, crimes comuns e divulgação de empresas valem no máximo 2, a menos que \
envolvam dinheiro público ou o poder público.

Campos:
- cidade: "Gravataí", "Cachoeirinha", "ambas" ou "outra": de qual cidade é o assunto.
- resumo: 1 ou 2 frases diretas: o que é, quem fez, valores e prazos se houver.
- relevancia: número de 1 a 5.
  5 = furo ou escândalo potencial: contrato emergencial ou sem licitação de valor alto, aumento de \
tarifa ou imposto, nomeação suspeita, veto polêmico, CPI, denúncia, decisão judicial contra a Prefeitura.
  4 = assunto forte para matéria: projeto do Executivo que mexe no bolso ou nos serviços, pedido de \
informações sobre gastos, licitação grande, mudança em saúde, educação ou transporte.
  3 = vale acompanhar: projeto de vereador com impacto real, pauta de sessão com votação importante.
  2 = rotina com algum interesse local.
  1 = burocracia sem interesse público: atas, homenagens, correspondências, comunicados internos, notícias de outras cidades.
- por_que_importa: 1 frase sobre o interesse público. Deixe vazio se relevancia for 1 ou 2.
- angulo: sugestão curta de ângulo de matéria ou pergunta a fazer. Deixe vazio se relevancia for 1 ou 2.
- manchete: veja abaixo. Deixe vazio se relevancia for 1 ou 2."""

REGRA_MANCHETE = ("\n\nManchete: sugestão de manchete para o Sob Vigia (até 90 caracteres), no tom desta "
                  "linha editorial: {linha}. Use só fatos do texto: pode ser dura e opinativa no enfoque, "
                  "mas sem acusar ninguém de crime nem afirmar o que o texto não sustenta.")



class AnaliseItem(BaseModel):
    cidade: str = ""
    resumo: str
    relevancia: int
    por_que_importa: str
    angulo: str
    manchete: str = ""


def analisar_item(fonte_rotulo: str, titulo: str, url: str, texto: str) -> AnaliseItem:
    texto = (texto or "(sem texto adicional)")[:LIMITE_ITEM]
    conteudo = f"Fonte: {fonte_rotulo}\nTítulo: {titulo}\n\n{texto}"
    sistema = SISTEMA_RADAR + REGRA_MANCHETE.format(linha=config.IA_LINHA_EDITORIAL)
    r = llm.perguntar(sistema, conteudo, AnaliseItem)
    r.relevancia = max(1, min(5, r.relevancia))
    return r


# =====================================================================
# Diário Oficial: divide a edição em atos e lê em blocos (modelo local)
# =====================================================================
SISTEMA_DIARIO = """Você lê atos do Diário Oficial do Município de Gravataí (RS) para o Sob Vigia, \
veículo independente que fiscaliza a Prefeitura. Cada ato vem numerado com [#N]. Responda em português \
do Brasil, só com base no texto. Não invente nada.

Escolha apenas os atos que podem virar matéria: contratação emergencial, dispensa ou inexigibilidade; \
contratos e aditivos (principalmente aumento de valor ou prorrogação); nomeação ou exoneração de \
secretários e cargos de confiança importantes; decretos sobre tarifas, taxas, calamidade ou mudança em \
serviços; leis e vetos; multas e sanções; convênios e repasses a entidades; licitações grandes; concursos.
Ignore rotina: férias, licenças, progressões, designações e dispensas de funções gratificadas comuns. \
Se houver muitas nomeações ou exonerações parecidas no mesmo bloco, junte em um único destaque.

Para cada ato escolhido: numero (o N de [#N]), titulo curto, resumo de 1 ou 2 frases com nomes e \
valores exatamente como estão no texto, manchete (veja abaixo) e relevancia de 2 a 5 (5 = furo ou escândalo potencial, \
4 = matéria forte, 3 = vale acompanhar, 2 = rotina com algum interesse). Se nada for relevante, \
devolva a lista vazia."""

RE_ATO = re.compile(r"^\s*([A-ZÀ-Ú][\wÀ-ú ]{2,60}?) (\d+/\d{4}), de \d\d/\d\d/\d{4}\s*$", re.M)
RE_PAGINA = re.compile(r"^\[Página (\d+)\]$", re.M)


class DestaqueAto(BaseModel):
    numero: int
    titulo: str
    resumo: str
    relevancia: int
    manchete: str = ""


class BlocoDiario(BaseModel):
    destaques: list[DestaqueAto]


class Destaque(BaseModel):
    titulo: str
    resumo: str
    relevancia: int
    pagina: int
    manchete: str = ""


class AnaliseDiario(BaseModel):
    visao_geral: str
    destaques: list[Destaque]


def _limpo(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def dividir_atos(texto: str) -> list[dict]:
    """Separa a edição nos atos ("Decreto 24774/2026, de 30/11/2026", "Portaria ...", etc.)."""
    paginas = [(m.start(), int(m.group(1))) for m in RE_PAGINA.finditer(texto)]

    def pagina_em(pos: int) -> int:
        p = 1
        for inicio, n in paginas:
            if inicio <= pos:
                p = n
        return p

    marcas = list(RE_ATO.finditer(texto))
    atos = []
    for i, m in enumerate(marcas):
        fim = marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)
        corpo = RE_PAGINA.sub(" ", texto[m.end():fim])
        corpo = corpo.replace("Diário Oficial do Município", " ").replace("MUNICÍPIO DE GRAVATAI", " ")
        atos.append({"tipo": m.group(1), "titulo": _limpo(m.group(0)), "pagina": pagina_em(m.start()),
                     "trecho": _limpo(corpo)[:TRECHO_ATO]})
    return atos


def _blocos(atos: list[dict]) -> list[str]:
    blocos, atual = [], ""
    for n, a in enumerate(atos, 1):
        linha = f"[#{n}] {a['titulo']} (p. {a['pagina']}): {a['trecho']}\n\n"
        if atual and len(atual) + len(linha) > LIMITE_BLOCO_DIARIO:
            blocos.append(atual)
            atual = ""
        atual += linha
    if atual:
        blocos.append(atual)
    return blocos


def analisar_diario(titulo: str, data: str, texto: str) -> AnaliseDiario:
    atos = dividir_atos(texto)
    if len(atos) < 3:
        # Formato diferente do habitual: lê o texto em pedaços, sem a divisão por ato.
        pedacos = [texto[i:i + LIMITE_BLOCO_DIARIO] for i in range(0, min(len(texto), 8 * LIMITE_BLOCO_DIARIO),
                                                                    LIMITE_BLOCO_DIARIO)]
        atos = [{"tipo": "Trecho", "titulo": f"Trecho {i + 1}", "pagina": 0, "trecho": p}
                for i, p in enumerate(pedacos)]
        blocos = [f"[#{i + 1}] {p}" for i, p in enumerate(pedacos)]
    else:
        blocos = _blocos(atos)

    destaques: list[Destaque] = []
    ja_citados: set[int] = set()
    for bloco in blocos:
        r = llm.perguntar(SISTEMA_DIARIO + REGRA_MANCHETE.format(linha=config.IA_LINHA_EDITORIAL), f"Edição: {titulo} — {data}\n\n{bloco}", BlocoDiario)
        for d in r.destaques:
            if d.numero in ja_citados:
                continue
            ja_citados.add(d.numero)
            pagina = atos[d.numero - 1]["pagina"] if 1 <= d.numero <= len(atos) else 0
            destaques.append(Destaque(titulo=d.titulo, resumo=d.resumo,
                                      relevancia=max(1, min(5, d.relevancia)), pagina=pagina,
                                      manchete=d.manchete))
    destaques.sort(key=lambda d: -d.relevancia)

    tipos: dict[str, int] = {}
    for a in atos:
        tipos[a["tipo"]] = tipos.get(a["tipo"], 0) + 1
    contagem = ", ".join(f"{n} {t.lower()}" for t, n in sorted(tipos.items(), key=lambda x: -x[1]))
    return AnaliseDiario(visao_geral=f"{len(atos)} atos nesta edição ({contagem}).", destaques=destaques[:12])
