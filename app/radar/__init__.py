from .. import config
from .camara import CamaraDocumentos, CamaraNoticias
from .diario_oficial import DiarioOficial
from .feeds import GoogleNoticias, SitesLocais, YouTube
from .pncp import PncpContratacoes, PncpContratos
from .prefeitura import PrefeituraNoticias

TODAS = [
    CamaraDocumentos(), CamaraNoticias(), DiarioOficial(), PrefeituraNoticias(),
    PncpContratacoes(), PncpContratos(), YouTube(), SitesLocais(), GoogleNoticias(),
]


def ativas():
    return [f for f in TODAS if f.nome not in config.FONTES_DESLIGADAS]
