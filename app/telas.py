"""Configuração dos templates HTML e filtros de formatação (padrão brasileiro)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi.templating import Jinja2Templates

PASTA = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=PASTA / "templates")

NOMES_LISTA = {"cadastrada": "Cadastradas", "revisao": "Em revisão", "rejeitada": "Rejeitadas"}
NOMES_DECISAO = {"aprovar": "Aprovada como veio", "aprovar_com_correcao": "Aprovada com correção",
                 "reprovar": "Reprovada"}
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


def pagina(request, nome: str, conn, usuario: dict | None = None, status_code: int = 200, **contexto):
    """Renderiza uma tela já com o contador de pendências do menu."""
    from app.servicos.aprovacoes import contar_pendentes

    if usuario:
        contexto["pendentes"] = contar_pendentes(conn)
    return templates.TemplateResponse(request, nome, {"usuario": usuario, **contexto}, status_code=status_code)


templates.env.filters["brl"] = brl
templates.env.filters["data_br"] = data_br
templates.env.filters["pct"] = lambda v: f"{float(v):.1f}%".replace(".", ",")


def horas(minutos) -> str:
    minutos = int(round(float(minutos)))
    h, m = divmod(minutos, 60)
    return f"{h}h{m:02d}" if h else f"{m} min"


templates.env.filters["horas"] = horas
templates.env.globals["NOMES_LISTA"] = NOMES_LISTA
templates.env.globals["NOMES_STATUS"] = NOMES_STATUS
templates.env.globals["NOMES_DECISAO"] = NOMES_DECISAO
