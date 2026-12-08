"""Quem é a empresa: dados públicos da Receita (via BrasilAPI) e, se houver chave, punições no Portal da Transparência."""
import logging
import time
from dataclasses import dataclass, field
from datetime import date

import httpx

from .. import config

log = logging.getLogger(__name__)
_cache: dict[str, "Empresa | None"] = {}


@dataclass
class Empresa:
    cnpj: str
    nome: str
    abertura: str
    capital: float
    atividade: str
    situacao: str
    mei: bool
    endereco: str
    cidade: str
    socios: list[tuple[str, str]] = field(default_factory=list)  # (nome, documento mascarado)
    punicoes: list[str] = field(default_factory=list)


def _so_digitos(x: str) -> str:
    return "".join(c for c in x or "" if c.isdigit())


def buscar(cnpj: str) -> "Empresa | None":
    cnpj = _so_digitos(cnpj)
    if len(cnpj) != 14:
        return None  # pessoa física ou documento estrangeiro
    if cnpj in _cache:
        return _cache[cnpj]
    emp = None
    for tentativa in range(3):
        try:
            r = httpx.get(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}", timeout=30)
            if r.status_code == 429:
                time.sleep(10 * (tentativa + 1))
                continue
            if r.status_code == 200:
                d = r.json()
                emp = Empresa(
                    cnpj=cnpj, nome=d.get("razao_social") or "", abertura=d.get("data_inicio_atividade") or "",
                    capital=float(d.get("capital_social") or 0), atividade=d.get("cnae_fiscal_descricao") or "",
                    situacao=d.get("descricao_situacao_cadastral") or "", mei=bool(d.get("opcao_pelo_mei")),
                    endereco=" ".join(str(d.get(k) or "") for k in ("logradouro", "numero", "complemento", "cep")).strip(),
                    cidade=f"{d.get('municipio', '')}/{d.get('uf', '')}",
                    socios=[(s.get("nome_socio") or "", s.get("cnpj_cpf_do_socio") or "") for s in d.get("qsa") or []],
                )
            break
        except Exception as e:
            log.warning("BrasilAPI falhou para %s: %s", cnpj, e)
            time.sleep(3)
    if emp and config.TRANSPARENCIA_CHAVE:
        emp.punicoes = _punicoes(cnpj)
    _cache[cnpj] = emp
    return emp


def _punicoes(cnpj: str) -> list[str]:
    """Cadastros de empresas inidôneas/suspensas (CEIS) e punidas pela Lei Anticorrupção (CNEP)."""
    saida = []
    for lista in ("ceis", "cnep"):
        try:
            r = httpx.get(f"https://api.portaldatransparencia.gov.br/api-de-dados/{lista}",
                          params={"codigoSancionado": cnpj, "pagina": 1},
                          headers={"chave-api-dados": config.TRANSPARENCIA_CHAVE}, timeout=30)
            if r.status_code == 200:
                for s in r.json():
                    tipo = (s.get("tipoSancao") or {}).get("descricaoResumida") or "sanção"
                    orgao = (s.get("orgaoSancionador") or {}).get("nome") or ""
                    fim = s.get("dataFimSancao") or "sem data de fim"
                    saida.append(f"{lista.upper()}: {tipo} ({orgao}, até {fim})")
        except Exception as e:
            log.warning("Portal da Transparência falhou para %s: %s", cnpj, e)
    return saida


def _meses(desde: str, ate: str) -> float:
    try:
        a, b = date.fromisoformat(desde[:10]), date.fromisoformat(ate[:10])
        return (b - a).days / 30.4
    except ValueError:
        return 999


def sinais(emp: Empresa, valor: float, data_compra: str) -> list[str]:
    """Sinais de alerta sobre a empresa vencedora. Cada um é motivo para apurar, não prova de nada."""
    s = []
    if emp.situacao and emp.situacao.upper() != "ATIVA":
        s.append(f"Situação na Receita: <b>{emp.situacao}</b>")
    meses = _meses(emp.abertura, data_compra or date.today().isoformat())
    if meses < 12:
        s.append(f"Empresa aberta há só {max(meses, 0):.0f} meses antes da compra ({emp.abertura})")
    if emp.capital and valor >= 50_000 and emp.capital < 0.1 * valor:
        s.append(f"Capital social de {moeda(emp.capital)} para um contrato de {moeda(valor)}")
    if emp.mei and valor > 81_000:
        s.append(f"É MEI (faturamento máximo de R$ 81 mil por ano) e ganhou {moeda(valor)}")
    s.extend(f"Punição: {p}" for p in emp.punicoes)
    return s


def socios_em_comum(empresas: list[Empresa]) -> list[str]:
    """Concorrentes que deveriam disputar entre si, mas têm o mesmo sócio ou o mesmo endereço."""
    achados = []
    for i, a in enumerate(empresas):
        for b in empresas[i + 1:]:
            comuns = {n for n, d in a.socios if n} & {n for n, d in b.socios if n}
            if comuns:
                achados.append(f"{a.nome} e {b.nome} têm sócio em comum: {', '.join(sorted(comuns))}")
            if a.endereco and a.endereco == b.endereco:
                achados.append(f"{a.nome} e {b.nome} têm o mesmo endereço: {a.endereco}")
    return achados


def moeda(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
