"""Fila de casos em revisão e decisão do aprovador."""
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from app import consultas, ia
from app.auth import exigir_aprovador, usuario_atual
from app.db import conectar
from app.servicos.assistente import explicar_linha
from app.servicos.aprovacoes import analisar_candidatos, decidir, pode_aprovar_como_veio, tem_correcao
from app.servicos.erros import ErroNegocio
from app.telas import pagina
from app.validacao.referencia import carregar_do_banco

router = APIRouter()


def _tela(request: Request, usuario: dict, lote: str | None = None, decidida: int | None = None,
          erro: dict | None = None, status_code: int = 200, erro_ia: dict | None = None):
    with conectar() as conn:
        if lote:
            pendentes = consultas.linhas(conn, "l.status = 'pendente' AND lo.status = 'processado' AND lo.codigo = %s", (lote,))
        else:
            pendentes = consultas.linhas(conn, "l.status = 'pendente' AND lo.status = 'processado'", ())
        produtos, _, _ = carregar_do_banco(conn)
        for linha in pendentes:
            linha["candidatos"] = analisar_candidatos(linha, produtos)
            linha["pode_como_veio"] = pode_aprovar_como_veio(linha) if linha["cod_produto"] and linha["data_inicio"] else False
            linha["tem_correcao"] = tem_correcao(linha)
        lotes = list(conn.execute(
            """SELECT lo.codigo, count(*) AS n FROM linhas_lote l JOIN lotes lo ON lo.id = l.lote_id
               WHERE l.status = 'pendente' AND lo.status = 'processado'
               GROUP BY lo.id, lo.codigo ORDER BY lo.id DESC"""
        ))
        ultima = None
        if decidida:
            ultima = conn.execute(
                """SELECT l.numero_linha, l.id_linha, l.status, lo.codigo FROM linhas_lote l
                   JOIN lotes lo ON lo.id = l.lote_id WHERE l.id = %s""", (decidida,)).fetchone()
        return pagina(request, "aprovacoes.html", conn, usuario, status_code, linhas=pendentes,
                      lotes=lotes, lote_filtro=lote, ultima=ultima, erro=erro, erro_ia=erro_ia,
                      ia_habilitada=ia.habilitada())


@router.get("/aprovacoes")
def fila(request: Request, lote: str | None = None, decidida: int | None = None,
         usuario: dict = Depends(usuario_atual)):
    return _tela(request, usuario, lote or None, decidida)


@router.post("/aprovacoes/{linha_id}")
def registrar_decisao(request: Request, linha_id: int, decisao: str = Form(""), justificativa: str = Form(""),
                      cod_produto: str = Form(""), lote_filtro: str = Form(""),
                      usuario: dict = Depends(exigir_aprovador)):
    try:
        with conectar() as conn:
            decidir(conn, linha_id, usuario["id"], decisao, justificativa, cod_produto or None)
    except ErroNegocio as e:
        erro = {"linha_id": linha_id, "mensagem": str(e), "justificativa": justificativa, "decisao": decisao}
        return _tela(request, usuario, lote_filtro or None, erro=erro, status_code=400)
    destino = f"/aprovacoes?decidida={linha_id}" + (f"&lote={quote(lote_filtro)}" if lote_filtro else "")
    return RedirectResponse(destino, status_code=303)


@router.post("/aprovacoes/{linha_id}/explicar")
def explicar(request: Request, linha_id: int, lote_filtro: str = Form(""), usuario: dict = Depends(usuario_atual)):
    """Gera a explicação em linguagem simples (operador e aprovador podem pedir)."""
    erro_ia = None
    with conectar() as conn:  # sem exceção escapando: as tentativas de IA ficam registradas mesmo se falharem
        try:
            explicar_linha(conn, linha_id)
        except ia.IAIndisponivel as e:
            erro_ia = {"linha_id": linha_id, "mensagem": str(e)}
    if erro_ia:
        return _tela(request, usuario, lote_filtro or None, erro_ia=erro_ia)
    destino = "/aprovacoes" + (f"?lote={quote(lote_filtro)}" if lote_filtro else "") + f"#linha-{linha_id}"
    return RedirectResponse(destino, status_code=303)
