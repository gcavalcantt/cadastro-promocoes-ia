"""Configuração lida de variáveis de ambiente.

Localmente vem do arquivo .env; na Vercel, das Environment Variables do projeto.
Nenhum segredo fica no código ou no repositório.
"""
import os
from datetime import date

from dotenv import load_dotenv

load_dotenv()  # sem efeito na Vercel (lá não existe .env)

DATABASE_URL = os.environ.get("DATABASE_URL", "")
JWT_SECRET = os.environ.get("JWT_SECRET", "")

# IA (modelo aberto via API compatível com OpenAI, ex.: Groq)
IA_HABILITADA = os.environ.get("IA_HABILITADA", "false").lower() == "true"
IA_BASE_URL = os.environ.get("IA_BASE_URL", "https://api.groq.com/openai/v1")
IA_API_KEY = os.environ.get("IA_API_KEY", "")
IA_MODELO = os.environ.get("IA_MODELO", "")
IA_MODELO_RESERVA = os.environ.get("IA_MODELO_RESERVA", "")  # usado se o principal falhar ou estiver no limite
IA_LIMITE_CHAMADAS_POR_LOTE = int(os.environ.get("IA_LIMITE_CHAMADAS_POR_LOTE", "5"))
IA_LIMITE_CHAMADAS_POR_DIA = int(os.environ.get("IA_LIMITE_CHAMADAS_POR_DIA", "300"))
IA_TIMEOUT_SEGUNDOS = float(os.environ.get("IA_TIMEOUT_SEGUNDOS", "20"))


def data_referencia() -> date:
    """Data usada como "hoje" nas regras de validação.

    O enunciado fixa o recebimento da planilha em 30/11/2026. Sem essa data fixa,
    uma apresentação em dezembro classificaria as promoções de forma diferente.
    """
    valor = os.environ.get("DATA_REFERENCIA")
    return date.fromisoformat(valor) if valor else date.today()
