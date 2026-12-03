"""Portal Nacional de Contratações Públicas (pncp.gov.br): licitações, dispensas e contratos.

API pública, sem cadastro. Pega tudo que órgãos de Gravataí (código IBGE 4309209) publicam,
o que inclui Prefeitura, Câmara e autarquias. O mesmo vale para Cachoeirinha (4303103).
"""
from datetime import date, timedelta

from .. import config
from .base import Fonte, Item, cliente_http

API = "https://pncp.gov.br/api/consulta/v1"

# Códigos de modalidade do PNCP (a API exige consultar uma por vez, e ela é lenta;
# ficam só as que costumam render pauta).
MODALIDADES = {
    4: "Concorrência eletrônica", 5: "Concorrência presencial", 6: "Pregão eletrônico",
    7: "Pregão presencial", 8: "Dispensa de licitação", 9: "Inexigibilidade", 12: "Credenciamento",
}


def _moeda(v) -> str:
    try:
        return "R$ " + f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "valor não informado"


def _paginas(http, url: str, params: dict, max_paginas: int = 5):
    for pagina in range(1, max_paginas + 1):
        r = http.get(url, params={**params, "pagina": pagina, "tamanhoPagina": 50})
        if r.status_code == 204 or not r.content:
            return
        r.raise_for_status()
        dados = r.json()
        yield from dados.get("data") or []
        if pagina >= (dados.get("totalPaginas") or 1):
            return


class PncpContratacoes(Fonte):
    nome = "pncp_licitacoes"
    rotulo = "Gravataí · Licitação / Dispensa (PNCP)"
    ibge = config.IBGE_GRAVATAI
    rapida = False

    def listar(self) -> list[Item]:
        fim = date.today()
        ini = fim - timedelta(days=5)
        itens = []
        with cliente_http(timeout=90) as http:
            for cod, nome_mod in MODALIDADES.items():
                params = {"dataInicial": ini.strftime("%Y%m%d"), "dataFinal": fim.strftime("%Y%m%d"),
                          "codigoModalidadeContratacao": cod, "codigoMunicipioIbge": self.ibge}
                for x in _paginas(http, f"{API}/contratacoes/publicacao", params):
                    org = x.get("orgaoEntidade") or {}
                    cnpj, ano, seq = org.get("cnpj"), x.get("anoCompra"), x.get("sequencialCompra")
                    link = (f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}" if cnpj and ano and seq
                            else "https://pncp.gov.br")
                    objeto = (x.get("objetoCompra") or "").strip()
                    valor = _moeda(x.get("valorTotalEstimado"))
                    texto = (
                        f"Órgão: {org.get('razaoSocial')}\nUnidade: {(x.get('unidadeOrgao') or {}).get('nomeUnidade')}\n"
                        f"Modalidade: {x.get('modalidadeNome') or nome_mod}\n"
                        f"Amparo legal: {(x.get('amparoLegal') or {}).get('nome')}\n"
                        f"Objeto: {objeto}\nValor estimado: {valor}\nProcesso: {x.get('processo')}\n"
                        f"Situação: {x.get('situacaoCompraNome')}\nPublicado em: {x.get('dataPublicacaoPncp')}\n"
                        f"Informação complementar: {x.get('informacaoComplementar') or '-'}"
                    )
                    itens.append(Item(fonte=self.nome, uid=x["numeroControlePNCP"],
                                      titulo=f"{x.get('modalidadeNome') or nome_mod}: {objeto[:150]}",
                                      url=link, data=f"{org.get('razaoSocial', '')} · {valor}", texto=texto))
        return itens


class PncpContratos(Fonte):
    nome = "pncp_contratos"
    rotulo = "Gravataí · Contrato assinado (PNCP)"
    cnpj = config.PNCP_CNPJ_PREFEITURA
    rapida = False

    def listar(self) -> list[Item]:
        fim = date.today()
        ini = fim - timedelta(days=5)
        itens = []
        params = {"dataInicial": ini.strftime("%Y%m%d"), "dataFinal": fim.strftime("%Y%m%d"),
                  "cnpjOrgao": self.cnpj}
        with cliente_http(timeout=90) as http:
            for x in _paginas(http, f"{API}/contratos", params):
                org = x.get("orgaoEntidade") or {}
                cnpj, ano, seq = org.get("cnpj"), x.get("anoContrato"), x.get("sequencialContrato")
                link = (f"https://pncp.gov.br/app/contratos/{cnpj}/{ano}/{seq}" if cnpj and ano and seq
                        else "https://pncp.gov.br")
                objeto = (x.get("objetoContrato") or "").strip()
                valor = _moeda(x.get("valorGlobal"))
                texto = (
                    f"Órgão: {org.get('razaoSocial')}\nUnidade: {(x.get('unidadeOrgao') or {}).get('nomeUnidade')}\n"
                    f"Fornecedor: {x.get('nomeRazaoSocialFornecedor')} (CNPJ/CPF {x.get('niFornecedor')})\n"
                    f"Objeto: {objeto}\nValor global: {valor}\nTipo: {(x.get('tipoContrato') or {}).get('nome')}\n"
                    f"Vigência: {x.get('dataVigenciaInicio')} a {x.get('dataVigenciaFim')}\n"
                    f"Processo: {x.get('processo')}\nAssinado em: {x.get('dataAssinatura')}\n"
                    f"Informação complementar: {x.get('informacaoComplementar') or '-'}"
                )
                itens.append(Item(fonte=self.nome, uid=x["numeroControlePNCP"],
                                  titulo=f"{x.get('nomeRazaoSocialFornecedor')}: {objeto[:150]}",
                                  url=link, data=valor, texto=texto))
        return itens
