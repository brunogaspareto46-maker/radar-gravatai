"""IA open source por API gratuita (padrão: Groq, que roda modelos abertos como gpt-oss e Llama).

Funciona com qualquer serviço compatível com a API da OpenAI (Groq, OpenRouter, GitHub Models,
Ollama...). Se um modelo atingir o limite gratuito, tenta o próximo da lista IA_MODELOS.
"""
import json
import logging
import time

import httpx
from pydantic import BaseModel, ValidationError

from . import config

log = logging.getLogger(__name__)


class LimiteAtingido(Exception):
    pass


_esgotados: set[str] = set()  # modelos que bateram o limite nesta rodada


def _campos(formato: type[BaseModel]) -> str:
    """Descreve o JSON esperado de forma compacta, para modelos que só aceitam 'json_object'."""
    return json.dumps(formato.model_json_schema(), ensure_ascii=False)


def _chamar(modelo: str, system: str, conteudo: str, formato: type[BaseModel]) -> BaseModel:
    corpo = {
        "model": modelo,
        "messages": [
            {"role": "system", "content": system + "\n\nResponda somente com um objeto JSON válido que siga "
                                                   "este esquema (sem texto antes ou depois):\n" + _campos(formato)},
            {"role": "user", "content": conteudo},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
        "max_completion_tokens": 4000,
    }
    if "gpt-oss" in modelo:
        corpo["reasoning_effort"] = "low"
    cabecalhos = {"Authorization": f"Bearer {config.IA_API_KEY}"}
    for tentativa in range(3):
        r = httpx.post(f"{config.IA_API_URL}/chat/completions", json=corpo, headers=cabecalhos, timeout=180)
        if r.status_code == 429:
            espera = float(r.headers.get("retry-after", "20") or 20)
            if espera > 65 or tentativa == 2:
                raise LimiteAtingido(f"{modelo}: limite gratuito atingido (aguardar {espera:.0f}s)")
            log.info("%s: limite por minuto, aguardando %.0fs", modelo, espera)
            time.sleep(espera + 1)
            continue
        if r.status_code >= 500:
            time.sleep(5)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"{modelo}: HTTP {r.status_code} {r.text[:300]}")
        texto = r.json()["choices"][0]["message"].get("content") or ""
        texto = texto.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return formato.model_validate_json(texto)
        except ValidationError as e:
            log.warning("%s devolveu JSON fora do formato (%s); tentando de novo", modelo, str(e)[:120])
            continue
    raise RuntimeError(f"{modelo}: sem resposta válida depois de 3 tentativas")


def perguntar(system: str, conteudo: str, formato: type[BaseModel]) -> BaseModel:
    if not config.IA_API_KEY:
        raise RuntimeError("IA_API_KEY não configurada")
    erros = []
    for modelo in config.IA_MODELOS:
        if modelo in _esgotados:
            continue
        try:
            return _chamar(modelo, system, conteudo, formato)
        except LimiteAtingido as e:  # limite do dia: não insiste nesse modelo até o fim da rodada
            _esgotados.add(modelo)
            log.warning("%s", e)
            erros.append(str(e)[:150])
        except Exception as e:  # modelo descontinuado, resposta ruim: tenta o próximo
            log.warning("Modelo %s falhou: %s", modelo, e)
            erros.append(str(e)[:150])
    raise RuntimeError("Todos os modelos falharam: " + " | ".join(erros))
