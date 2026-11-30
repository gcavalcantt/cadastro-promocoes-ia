"""Envio de planilhas, histórico de lotes, detalhe e reversão de um lote."""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse

from app import consultas
from app.auth import exigir_aprovador, usuario_atual
from app.db import conectar
from app.servicos import assistente
from app.servicos.erros import ErroNegocio
from app.servicos.lotes import registrar_lote, reverter_lote
from app.telas import NOMES_LISTA, pagina
from app.validacao.normalizacao import ErroArquivo

router = APIRouter()
log = logging.getLogger(__name__)

TAMANHO_MAXIMO = 2 * 1024 * 1024  # 2 MB: uma planilha semanal tem poucos KB


def _historico(conn) -> list[dict]:
    return list(conn.execute(
        """SELECT l.codigo, l.origem, l.arquivo_nome, l.status, l.total_linhas,
                  l.qtd_cadastradas, l.qtd_revisao, l.qtd_rejeitadas,
                  to_char(l.recebido_em AT TIME ZONE 'America/Recife', 'DD/MM/YYYY HH24:MI') AS recebido,
                  coalesce(u.nome, l.remetente_email) AS enviado_por
           FROM lotes l LEFT JOIN usuarios u ON u.id = l.enviado_por
           ORDER BY l.id DESC LIMIT 50"""
    ))


def _tela_lotes(request: Request, usuario: dict, erro: str | None = None, status_code: int = 200):
    with conectar() as conn:
        return pagina(request, "lotes.html", conn, usuario, status_code, lotes=_historico(conn), erro=erro)


@router.get("/lotes")
def listar_lotes(request: Request, usuario: dict = Depends(usuario_atual)):
    return _tela_lotes(request, usuario)


@router.post("/lotes")
async def enviar_lote(request: Request, arquivo: UploadFile = File(...), usuario: dict = Depends(usuario_atual)):
    conteudo = await arquivo.read(TAMANHO_MAXIMO + 1)
    if not conteudo:
        return _tela_lotes(request, usuario, "O arquivo enviado está vazio.", 400)
    if len(conteudo) > TAMANHO_MAXIMO:
        return _tela_lotes(request, usuario, "O arquivo passa de 2 MB. Envie só a planilha de promoções em CSV.", 400)
    try:
        with conectar() as conn:
            resultado = registrar_lote(conn, conteudo, arquivo.filename, usuario_id=usuario["id"])
    except ErroArquivo as e:
        return _tela_lotes(request, usuario, f"Não foi possível ler o arquivo. {e}", 400)
    # O lote já está gravado. As sugestões da IA são um extra: se falharem, o lote segue igual.
    try:
        with conectar() as conn:
            assistente.sugerir_codigos(conn, resultado["lote_id"])
    except Exception:
        log.exception("Falha ao gerar sugestões de IA para o lote %s", resultado["codigo"])
    return RedirectResponse(f"/lotes/{resultado['codigo']}", status_code=303)


def _tela_lote(request: Request, codigo: str, lista: str, usuario: dict,
               erro_reversao: str | None = None, status_code: int = 200):
    if lista not in NOMES_LISTA:
        lista = "revisao"
    with conectar() as conn:
        lote = conn.execute(
            """SELECT l.*, coalesce(u.nome, l.remetente_email) AS enviado_por_nome, r.nome AS revertido_por_nome,
                      to_char(l.recebido_em AT TIME ZONE 'America/Recife', 'DD/MM/YYYY "às" HH24:MI') AS recebido,
                      to_char(l.revertido_em AT TIME ZONE 'America/Recife', 'DD/MM/YYYY "às" HH24:MI') AS revertido,
                      (SELECT count(*) FROM promocoes p WHERE p.lote_id = l.id AND p.ativa) AS promocoes_ativas,
                      (SELECT count(*) FROM linhas_lote x WHERE x.lote_id = l.id AND x.status = 'pendente') AS pendentes_lote,
                      (SELECT count(*) FROM linhas_lote x WHERE x.lote_id = l.id
                         AND jsonb_array_length(x.normalizacoes) > 0) AS com_ajustes
               FROM lotes l
               LEFT JOIN usuarios u ON u.id = l.enviado_por
               LEFT JOIN usuarios r ON r.id = l.revertido_por
               WHERE l.codigo = %s""",
            (codigo,),
        ).fetchone()
        if not lote:
            raise HTTPException(404, "Lote não encontrado")
        linhas = consultas.linhas(conn, "l.lote_id = %s AND l.classificacao = %s", (lote["id"], lista))
        historico = consultas.historico_lote(conn, lote["id"])
        return pagina(request, "lote.html", conn, usuario, status_code, lote=lote, linhas=linhas,
                      lista=lista, historico=historico, erro_reversao=erro_reversao)


@router.get("/lotes/{codigo}")
def ver_lote(request: Request, codigo: str, lista: str = "revisao", usuario: dict = Depends(usuario_atual)):
    return _tela_lote(request, codigo, lista, usuario)


@router.post("/lotes/{codigo}/reverter")
def reverter(request: Request, codigo: str, motivo: str = Form(""), usuario: dict = Depends(exigir_aprovador)):
    try:
        with conectar() as conn:
            reverter_lote(conn, codigo, usuario["id"], motivo)
    except ErroNegocio as e:
        return _tela_lote(request, codigo, "cadastrada", usuario, str(e), 400)
    return RedirectResponse(f"/lotes/{codigo}?lista=cadastrada", status_code=303)
