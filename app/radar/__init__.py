from .. import config
from .camara import BASE_CACHOEIRINHA, CamaraDocumentos, CamaraNoticias
from .diario_oficial import DiarioOficial
from .feeds import GoogleNoticias, SitesLocais, YouTube
from .pncp import PncpContratacoes, PncpContratos
from .prefeitura import LISTA_CACHOEIRINHA, PrefeituraNoticias

GRAVATAI = [
    CamaraDocumentos(), CamaraNoticias(), DiarioOficial(), PrefeituraNoticias(),
    PncpContratacoes(), PncpContratos(), YouTube(),
]

# Cachoeirinha: só para o chat da redação (publico=False), nunca para o canal público.
CACHOEIRINHA = [
    CamaraDocumentos(nome="cach_camara_documentos", rotulo="Câmara de Cachoeirinha · Documento",
                     base=BASE_CACHOEIRINHA, publico=False),
    CamaraNoticias(nome="cach_camara_noticias", rotulo="Câmara de Cachoeirinha · Notícia oficial",
                   base=BASE_CACHOEIRINHA, publico=False),
    PrefeituraNoticias(nome="cach_prefeitura_noticias", rotulo="Prefeitura de Cachoeirinha · Notícia oficial",
                       lista=LISTA_CACHOEIRINHA, publico=False),
    PncpContratacoes(nome="cach_pncp_licitacoes", rotulo="Cachoeirinha · Licitação / Dispensa (PNCP)",
                     ibge=config.IBGE_CACHOEIRINHA, publico=False),
    PncpContratos(nome="cach_pncp_contratos", rotulo="Cachoeirinha · Contrato assinado (PNCP)",
                  cnpj=config.PNCP_CNPJ_CACHOEIRINHA, publico=False),
]

# Fontes que misturam cidades: a IA diz de qual cidade é cada notícia.
REGIONAIS = [SitesLocais(), GoogleNoticias()]

TODAS = GRAVATAI + CACHOEIRINHA + REGIONAIS


def ativas():
    return [f for f in TODAS if f.nome not in config.FONTES_DESLIGADAS]
