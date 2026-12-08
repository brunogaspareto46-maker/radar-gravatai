"""Índice de preços de referência: o que os órgãos do RS pagaram por cada item.

Fonte: LicitaCon, dados abertos do TCE-RS (dados.tce.rs.gov.br). Um arquivo por ano com as
licitações de todos os órgãos gaúchos, item a item, com o preço unitário homologado.
O índice é um SQLite com busca de texto (FTS5), refeito uma vez por dia.
"""
import csv
import io
import logging
import re
import sqlite3
import statistics
import time
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx

from .. import config

log = logging.getLogger(__name__)

URL_ANO = "https://dados.tce.rs.gov.br/dados/licitacon/licitacao/ano/{ano}.csv.zip"

PARADAS = set("""de da do das dos e em para com sem por a o as os ao aos na no nas nos um uma
tipo marca modelo conforme referencia termo anexo edital minimo maximo aproximadamente cada
ou deve devera sendo ser contendo contem material produto item unidade embalagem""".split())

# Unidades de medida escritas de jeitos diferentes em cada órgão.
UNIDADES = {
    "un": "UN", "und": "UN", "unid": "UN", "unidade": "UN", "unidades": "UN", "pc": "UN", "peca": "UN",
    "cx": "CX", "caixa": "CX", "kg": "KG", "quilograma": "KG", "quilo": "KG", "g": "G", "grama": "G",
    "l": "L", "lt": "L", "litro": "L", "ml": "ML", "mililitro": "ML", "m": "M", "metro": "M",
    "m2": "M2", "metro quadrado": "M2", "m3": "M3", "metro cubico": "M3", "pct": "PCT", "pacote": "PCT",
    "fr": "FR", "frasco": "FR", "amp": "AMP", "ampola": "AMP", "cp": "CP", "comp": "CP",
    "comprimido": "CP", "cap": "CP", "capsula": "CP", "par": "PAR", "rl": "RL", "rolo": "RL",
    "gl": "GL", "galao": "GL", "sc": "SC", "saco": "SC", "h": "H", "hr": "H", "hora": "H",
    "mes": "MES", "mensal": "MES", "sv": "SV", "servico": "SV", "kit": "KIT", "tb": "TB", "tubo": "TB",
    "bisn": "TB", "bisnaga": "TB", "lata": "LATA", "fd": "FD", "fardo": "FD", "resma": "RESMA",
    "dz": "DZ", "duzia": "DZ", "km": "KM", "quilometro": "KM", "diaria": "DIA", "dia": "DIA",
}


def sem_acento(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def unidade(u: str) -> str:
    u = sem_acento(u).strip().strip(".")
    return UNIDADES.get(u, u.upper()[:8])


def tokens(desc: str) -> list[str]:
    """Palavras que importam, na ordem: a descrição costuma começar pelo nome do produto."""
    t = sem_acento(desc)
    t = re.sub(r"(\d)\s+(mg|ml|g|kg|l|cm|mm|m|w|v|gb|un)\b", r"\1\2", t)  # "500 mg" -> "500mg"
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    saida = []
    for p in re.findall(r"[a-z0-9.]+", t):
        p = p.strip(".")
        if len(p) < 2 or p in PARADAS or (p.isalpha() and len(p) < 3):
            continue
        if p not in saida:
            saida.append(p)
    return saida


def numericos(toks: list[str]) -> set[str]:
    return {t for t in toks if any(c.isdigit() for c in t)}


@dataclass
class Comparavel:
    descricao: str
    unidade: str
    valor: float
    orgao: str
    data: str
    link: str
    semelhanca: float


# ---------------------------------------------------------------- construção do índice
def _baixar(ano: int, destino: Path) -> Path:
    arq = destino / f"{ano}.zip"
    with httpx.stream("GET", URL_ANO.format(ano=ano), timeout=600, follow_redirects=True) as r:
        r.raise_for_status()
        with open(arq, "wb") as f:
            for parte in r.iter_bytes(1 << 20):
                f.write(parte)
    return arq


def _ler(z: zipfile.ZipFile, nome: str):
    with z.open(nome) as bruto:
        leitor = csv.reader(io.TextIOWrapper(bruto, encoding="utf-8-sig", errors="replace", newline=""))
        cab = next(leitor)
        yield cab
        yield from leitor


def construir(caminho: Path, anos: list[int], pasta_tmp: Path) -> None:
    inicio = time.time()
    tmp = caminho.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
        CREATE TABLE precos (id INTEGER PRIMARY KEY, descricao TEXT, unidade TEXT, valor REAL,
                             cd_orgao TEXT, orgao TEXT, data TEXT, link TEXT);
        CREATE VIRTUAL TABLE busca USING fts5(texto, content='', tokenize='unicode61 remove_diacritics 2');
    """)
    total = 0
    for ano in anos:
        arq = _baixar(ano, pasta_tmp)
        with zipfile.ZipFile(arq) as z:
            # licitação -> órgão, data e link (para mostrar de onde veio o preço)
            linhas = _ler(z, "licitacao.csv")
            cab = next(linhas)
            ix = {c: i for i, c in enumerate(cab)}
            lic = {}
            for l in linhas:
                if len(l) < len(cab):
                    continue
                chave = (l[ix["CD_ORGAO"]], l[ix["NR_LICITACAO"]], l[ix["ANO_LICITACAO"]], l[ix["CD_TIPO_MODALIDADE"]])
                data = l[ix["DT_HOMOLOGACAO"]] or l[ix["DT_ABERTURA"]]
                lic[chave] = (l[ix["NM_ORGAO"]], data, l[ix["LINK_LICITACON_CIDADAO"]])
            linhas = _ler(z, "item.csv")
            cab = next(linhas)
            ix = {c: i for i, c in enumerate(cab)}  # colunas repetidas: fica a última, não usamos essas
            lote = []
            for l in linhas:
                if len(l) < len(cab):
                    continue
                try:
                    valor = float(l[ix["VL_UNITARIO_HOMOLOGADO"]] or 0)
                except ValueError:
                    continue
                if valor <= 0:
                    continue
                chave = (l[ix["CD_ORGAO"]], l[ix["NR_LICITACAO"]], l[ix["ANO_LICITACAO"]], l[ix["CD_TIPO_MODALIDADE"]])
                orgao, data, link = lic.get(chave, ("", "", ""))
                desc = re.sub(r"\s+", " ", l[ix["DS_ITEM"]]).strip()[:300]
                lote.append((desc, unidade(l[ix["SG_UNIDADE_MEDIDA"]]), valor, chave[0], orgao, data, link))
                if len(lote) >= 50_000:
                    total += _gravar(db, lote)
                    lote = []
            total += _gravar(db, lote)
        arq.unlink(missing_ok=True)
    db.commit()
    db.close()
    tmp.replace(caminho)
    log.info("Índice de preços: %d itens em %.0fs", total, time.time() - inicio)


def _gravar(db, lote) -> int:
    if not lote:
        return 0
    cur = db.execute("SELECT COALESCE(MAX(id), 0) FROM precos")
    base = cur.fetchone()[0]
    db.executemany("INSERT INTO precos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   [(base + i + 1, *x) for i, x in enumerate(lote)])
    db.executemany("INSERT INTO busca (rowid, texto) VALUES (?, ?)",
                   [(base + i + 1, " ".join(tokens(x[0]))) for i, x in enumerate(lote)])
    return len(lote)


# ---------------------------------------------------------------- consulta
class Indice:
    def __init__(self, caminho: Path):
        self.db = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)

    def comparaveis(self, desc: str, und: str, excluir_orgaos: set[str], limite: int = 400) -> list[Comparavel]:
        meus = tokens(desc)
        if len(meus) < 2:
            return []
        nums = numericos(meus[:15])
        und = unidade(und)
        achados: dict[int, Comparavel] = {}
        # Começa exigindo as 4 primeiras palavras e vai afrouxando até achar o bastante.
        for n in (4, 3, 2):
            chave = [t for t in meus[:n]]
            consulta = " AND ".join(f'"{t}"' for t in chave)
            linhas = self.db.execute(
                "SELECT p.id, p.descricao, p.unidade, p.valor, p.cd_orgao, p.orgao, p.data, p.link "
                "FROM busca b JOIN precos p ON p.id = b.rowid WHERE busca MATCH ? LIMIT ?", (consulta, limite)
            ).fetchall()
            for pid, d, u, v, cd, org, data, link in linhas:
                if pid in achados or cd in excluir_orgaos or u != und:
                    continue
                deles = tokens(d)
                if nums and not nums <= set(deles):  # 500mg tem que bater com 500mg
                    continue
                a, b = set(meus[:12]), set(deles[:12])
                sem = len(a & b) / len(a | b) if a | b else 0
                if sem >= 0.4:
                    achados[pid] = Comparavel(d, u, v, org, data, link, round(sem, 2))
            if len(achados) >= 8:
                break
        return sorted(achados.values(), key=lambda c: -c.semelhanca)[:40]


def mediana(cs: list[Comparavel]) -> float:
    return statistics.median(c.valor for c in cs)


def caminho_indice() -> Path:
    return config.DATA_DIR / "precos_rs.sqlite"
