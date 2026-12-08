"""Memória do Radar em um arquivo JSON: o que já foi visto e a saúde de cada fonte.

Um arquivo simples funciona igual no GitHub Actions (guardado entre execuções) e num servidor.
"""
import json
import threading
import time

from . import config

MAX_VISTOS = 3000  # por fonte; os mais antigos saem da lista
_lock = threading.RLock()
_dados: dict | None = None


def _carregar() -> dict:
    global _dados
    if _dados is None:
        try:
            _dados = json.loads(config.ESTADO_PATH.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            _dados = {"fontes": {}}
    return _dados


def salvar() -> None:
    with _lock:
        config.ESTADO_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = config.ESTADO_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(_carregar(), ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(config.ESTADO_PATH)


def _fonte(nome: str) -> dict:
    f = _carregar()["fontes"].setdefault(nome, {})
    f.setdefault("vistos", [])
    f.setdefault("falhas", 0)
    return f


def ja_visto(fonte: str, uid: str) -> bool:
    with _lock:
        return uid in _fonte(fonte)["vistos"]


def marcar_vistos(fonte: str, uids: list[str]) -> None:
    with _lock:
        vistos = _fonte(fonte)["vistos"]
        conjunto = set(vistos)
        vistos.extend(u for u in uids if u not in conjunto)
        del vistos[:-MAX_VISTOS]
        salvar()


def fonte_inicializada(fonte: str) -> bool:
    with _lock:
        return bool(_fonte(fonte).get("inicializada"))


def marcar_inicializada(fonte: str) -> None:
    with _lock:
        _fonte(fonte)["inicializada"] = True
        salvar()


def ultima_execucao(fonte: str) -> float:
    with _lock:
        return _fonte(fonte).get("ultima_execucao", 0.0)


def registrar_ok(fonte: str) -> bool:
    """Retorna True se a fonte estava com falha avisada e voltou."""
    with _lock:
        f = _fonte(fonte)
        voltou = bool(f.get("avisada"))
        agora = time.time()
        f.update(ultima_execucao=agora, ultimo_ok=agora, falhas=0, ultimo_erro=None, avisada=False)
        salvar()
        return voltou


def registrar_erro(fonte: str, erro: str, limite_aviso: int = 3) -> bool:
    """Retorna True quando chegou a hora de avisar que a fonte está fora."""
    with _lock:
        f = _fonte(fonte)
        f.update(ultima_execucao=time.time(), falhas=f["falhas"] + 1, ultimo_erro=erro[:500])
        avisar = f["falhas"] >= limite_aviso and not f.get("avisada")
        if avisar:
            f["avisada"] = True
        salvar()
        return avisar


def status_fontes() -> list[dict]:
    with _lock:
        return [{"fonte": n, **{k: v for k, v in f.items() if k != "vistos"}}
                for n, f in sorted(_carregar()["fontes"].items())]


def aviso_feito(nome: str) -> bool:
    """Avisos que só devem sair uma vez (ex.: "Radar ligado")."""
    with _lock:
        return bool(_carregar().get("avisos", {}).get(nome))


def marcar_aviso(nome: str) -> None:
    with _lock:
        _carregar().setdefault("avisos", {})[nome] = time.time()
        salvar()


def limpar_aviso(nome: str) -> None:
    with _lock:
        if _carregar().get("avisos", {}).pop(nome, None) is not None:
            salvar()


def dados(nome: str) -> dict:
    """Um dicionário guardado na memória, para quem precisar de mais que "visto/não visto"."""
    with _lock:
        return _carregar().setdefault("dados", {}).setdefault(nome, {})
