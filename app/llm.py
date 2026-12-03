"""Escolhe onde a IA do Radar roda: API gratuita (padrão) ou Ollama no próprio servidor."""
from pydantic import BaseModel

from . import config


def perguntar(system: str, conteudo: str, formato: type[BaseModel]) -> BaseModel:
    if config.IA_PROVEDOR == "ollama":
        from . import llm_local
        return llm_local.perguntar(system, conteudo, formato)
    from . import llm_api
    return llm_api.perguntar(system, conteudo, formato)
