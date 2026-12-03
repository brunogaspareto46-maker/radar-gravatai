"""IA open source rodando no próprio servidor via Ollama (sem custo por uso).

O Ollama baixa e executa modelos abertos (Qwen, Gemma, Llama...). As respostas saem em JSON
validado contra um esquema, então o resto do código recebe objetos prontos.
"""
import json
import logging
import threading
import time

import httpx
from pydantic import BaseModel, ValidationError

from . import config

log = logging.getLogger(__name__)

# Em processador comum, duas análises ao mesmo tempo só deixam as duas mais lentas.
_fila = threading.Semaphore(1)


def perguntar(system: str, conteudo: str, formato: type[BaseModel], tentativas: int = 2) -> BaseModel:
    corpo = {
        "model": config.OLLAMA_MODELO,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": conteudo}],
        "stream": False,
        "format": formato.model_json_schema(),
        "keep_alive": "60m",
        "options": {"temperature": 0, "num_ctx": config.OLLAMA_CONTEXTO},
    }
    erro = None
    for _ in range(tentativas):
        with _fila:
            r = httpx.post(f"{config.OLLAMA_URL}/api/chat", json=corpo, timeout=config.OLLAMA_TIMEOUT_S)
        r.raise_for_status()
        texto = (r.json().get("message") or {}).get("content", "")
        try:
            return formato.model_validate_json(texto)
        except ValidationError as e:
            erro = e
            log.warning("Resposta fora do formato, tentando de novo: %s", texto[:200])
    raise RuntimeError(f"O modelo não devolveu JSON válido: {erro}")


def preparar(espera_max_s: int = 600) -> None:
    """Espera o Ollama subir e baixa o modelo se ainda não estiver no servidor (só na primeira vez)."""
    inicio = time.time()
    while True:
        try:
            tags = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=10).json()
            break
        except Exception:
            if time.time() - inicio > espera_max_s:
                raise RuntimeError(f"Ollama não respondeu em {config.OLLAMA_URL}")
            time.sleep(5)
    nomes = {m.get("name") for m in tags.get("models", [])} | {m.get("model") for m in tags.get("models", [])}
    if config.OLLAMA_MODELO in nomes or f"{config.OLLAMA_MODELO}:latest" in nomes:
        log.info("Modelo %s já está no servidor.", config.OLLAMA_MODELO)
        return
    log.info("Baixando o modelo %s (só na primeira vez; pode levar vários minutos)...", config.OLLAMA_MODELO)
    with httpx.stream("POST", f"{config.OLLAMA_URL}/api/pull",
                      json={"model": config.OLLAMA_MODELO, "name": config.OLLAMA_MODELO}, timeout=None) as r:
        r.raise_for_status()
        ultimo = 0.0
        for linha in r.iter_lines():
            if not linha:
                continue
            evento = json.loads(linha)
            if "error" in evento:
                raise RuntimeError(f"Falha ao baixar o modelo: {evento['error']}")
            if time.time() - ultimo > 30 and evento.get("total"):
                log.info("  %s: %d%%", evento.get("status", ""), 100 * evento.get("completed", 0) // evento["total"])
                ultimo = time.time()
    log.info("Modelo %s pronto.", config.OLLAMA_MODELO)
