"""Painel de indicadores (dashboard)."""
from datetime import date

from fastapi import APIRouter, Depends, Request

from app.auth import usuario_atual
from app.db import conectar
from app.migracoes import pendentes as migracoes_pendentes
from app.servicos import dashboard
from app.telas import pagina

router = APIRouter()


def _data(valor: str | None) -> date | None:
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


@router.get("/painel")
def painel(request: Request, filial: str = "", produto: str = "", de: str = "", ate: str = "",
           revertidos: str = "", usuario: dict = Depends(usuario_atual)):
    filtros = dashboard.Filtros(filial=filial or None, produto=produto or None, de=_data(de), ate=_data(ate),
                                incluir_revertidos=revertidos == "1")
    with conectar() as conn:
        dados = dashboard.montar(conn, filtros)
        filiais = list(conn.execute("SELECT cod_filial, nome, situacao FROM filiais ORDER BY cod_filial"))
        produtos = list(conn.execute("SELECT cod_produto, descricao FROM produtos ORDER BY descricao"))
        pendentes_migracao = migracoes_pendentes(conn)
        return pagina(request, "painel.html", conn, usuario, filtros=filtros, dados=dados, filiais=filiais,
                      produtos=produtos, consultas=dashboard.consultas_para_mostrar(filtros),
                      migracoes_pendentes=pendentes_migracao)
