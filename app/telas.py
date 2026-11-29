"""Configuração dos templates HTML e filtros de formatação (padrão brasileiro)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi.templating import Jinja2Templates

PASTA = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=PASTA / "templates")

NOMES_LISTA = {"cadastrada": "Cadastradas", "revisao": "Em revisão", "rejeitada": "Rejeitadas"}
NOMES_STATUS = {
    "cadastrada": "Cadastrada", "pendente": "Aguardando aprovação", "aprovada": "Aprovada",
    "reprovada": "Reprovada", "rejeitada": "Rejeitada", "revertida": "Revertida",
}


def brl(valor) -> str:
    if valor is None:
        return "—"
    return "R$ " + f"{Decimal(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(valor) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, str):
        valor = date.fromisoformat(valor)
    return valor.strftime("%d/%m/%Y")


templates.env.filters["brl"] = brl
templates.env.filters["data_br"] = data_br
templates.env.globals["NOMES_LISTA"] = NOMES_LISTA
templates.env.globals["NOMES_STATUS"] = NOMES_STATUS
