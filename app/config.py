"""Configuração lida do arquivo .env (veja .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _txt(nome: str, padrao: str = "") -> str:
    # Variável vazia conta como não preenchida (o GitHub Actions passa "" quando não existe).
    return (os.getenv(nome) or "").strip() or padrao


def _int(nome: str, padrao: int) -> int:
    valor = _txt(nome)
    return int(valor) if valor else padrao


def _lista(nome: str, padrao: str = "") -> list[str]:
    return [x.strip() for x in _txt(nome, padrao).split(",") if x.strip()]


# --- IA open source do Radar ---
# "api" = serviço gratuito compatível com OpenAI (padrão: Groq). "ollama" = roda no próprio servidor.
IA_PROVEDOR = _txt("IA_PROVEDOR", "api").lower()
IA_API_URL = _txt("IA_API_URL", "https://api.groq.com/openai/v1").rstrip("/")
IA_API_KEY = _txt("IA_API_KEY")
# Linha editorial usada nas sugestões de manchete. Para não ficar no código público, guarde a sua
# no segredo IA_LINHA_EDITORIAL do GitHub.
IA_LINHA_EDITORIAL = _txt("IA_LINHA_EDITORIAL", "crítica e fiscalizadora: cobra o poder público e dá voz a quem é afetado")
IA_MODELOS = _lista("IA_MODELOS", "openai/gpt-oss-120b,llama-3.3-70b-versatile,openai/gpt-oss-20b,llama-3.1-8b-instant")

# Ollama (só se IA_PROVEDOR=ollama)
OLLAMA_URL = _txt("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODELO = _txt("OLLAMA_MODELO", "qwen2.5:7b")
OLLAMA_CONTEXTO = _int("OLLAMA_CONTEXTO", 8192)
OLLAMA_TIMEOUT_S = _int("OLLAMA_TIMEOUT_S", 900)

# --- Telegram ---
TELEGRAM_TOKEN = _txt("TELEGRAM_TOKEN")
# Onde caem os alertas do Radar (pode ser um grupo da equipe).
TELEGRAM_CHAT_RADAR = _txt("TELEGRAM_CHAT_RADAR")
# Canal público (opcional): recebe só a versão factual (título, resumo e link), sem ângulo nem manchete.
TELEGRAM_CHAT_PUBLICO = _txt("TELEGRAM_CHAT_PUBLICO")
PUBLICO_RELEVANCIA_MINIMA = _int("PUBLICO_RELEVANCIA_MINIMA", 3)
PUBLICO_ASSINATURA = _txt("PUBLICO_ASSINATURA", "📡 Sob Vigia · Gravataí")

# --- Radar ---
INTERVALO_RAPIDO_MIN = _int("INTERVALO_RAPIDO_MIN", 5)    # Câmara, Diário Oficial, notícias oficiais
INTERVALO_LENTO_MIN = _int("INTERVALO_LENTO_MIN", 30)     # PNCP, Google Notícias, YouTube
RELEVANCIA_MINIMA = _int("RELEVANCIA_MINIMA", 2)          # 1 a 5: abaixo disso o alerta não é enviado
FONTES_DESLIGADAS = set(_lista("FONTES_DESLIGADAS"))
YOUTUBE_CANAIS = _lista("YOUTUBE_CANAIS", "UC-fyfw7PSa-WFhfNbMwkWcw")  # canal da Câmara de Gravataí
GOOGLE_NEWS_BUSCAS = _lista("GOOGLE_NEWS_BUSCAS", "Gravataí,Cachoeirinha,site:seguinte.inf.br")  # o Seguinte bloqueia leitura direta
# Feeds RSS de sites de notícia locais (sites WordPress: endereço + /feed/)
SITES_LOCAIS = _lista("SITES_LOCAIS", "https://girodegravatai.com.br/feed/,https://www.oreporter.net/feed/")
PNCP_CNPJ_PREFEITURA = _txt("PNCP_CNPJ_PREFEITURA", "87890992000158")
IBGE_GRAVATAI = "4309209"
IBGE_CACHOEIRINHA = "4303103"
PNCP_CNPJ_CACHOEIRINHA = _txt("PNCP_CNPJ_CACHOEIRINHA", "87990800000185")

# --- Vigia de Compras ---
COMPRAS_FATOR_ALERTA = float(_txt("COMPRAS_FATOR_ALERTA", "1.5"))       # alerta se pagar 1,5x a mediana do RS
COMPRAS_MIN_COMPARAVEIS = _int("COMPRAS_MIN_COMPARAVEIS", 5)            # compras parecidas exigidas para comparar
COMPRAS_EXCESSO_MINIMO = float(_txt("COMPRAS_EXCESSO_MINIMO", "2000"))  # R$ pagos a mais no item, no mínimo
COMPRAS_VALOR_MINIMO_ITEM = float(_txt("COMPRAS_VALOR_MINIMO_ITEM", "3000"))  # ignora itens pequenos
COMPRAS_ITENS_POR_COMPRA = _int("COMPRAS_ITENS_POR_COMPRA", 12)         # itens de maior valor analisados
# Limite da dispensa por valor para compras (Lei 14.133, art. 75, II), atualizado todo ano por decreto.
COMPRAS_LIMITE_DISPENSA = float(_txt("COMPRAS_LIMITE_DISPENSA", "62725.59"))
TRANSPARENCIA_CHAVE = _txt("TRANSPARENCIA_CHAVE")  # opcional: Portal da Transparência (empresas punidas)
# Órgãos no LicitaCon (TCE-RS): código do órgão -> (cidade, CNPJ no PNCP)
COMPRAS_ORGAOS = {
    "49100": ("Gravataí", PNCP_CNPJ_PREFEITURA),
    "43100": ("Cachoeirinha", PNCP_CNPJ_CACHOEIRINHA),
}

# --- Arquivos ---
DATA_DIR = Path(_txt("DATA_DIR", "./dados"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
ESTADO_PATH = Path(_txt("ESTADO_PATH", str(DATA_DIR / "estado.json")))
