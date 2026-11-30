"""Entrada de planilhas por e-mail: o n8n lê a caixa de entrada e chama esta rota.

Protegida por chave compartilhada (cabeçalho X-Chave-Integracao), comparada em tempo
constante. Responde JSON com o texto pronto do e-mail de resposta.
"""
import hmac
import logging

from fastapi import APIRouter, File, Form, Header, UploadFile
from fastapi.responses import JSONResponse

from app import config
from app.db import conectar
from app.servicos import assistente, resumo_email
from app.servicos.lotes import registrar_lote
from app.validacao.normalizacao import ErroArquivo

router = APIRouter(prefix="/integracao")  # fora de /api para não confundir com as funções da Vercel
log = logging.getLogger(__name__)
TAMANHO_MAXIMO = 2 * 1024 * 1024


def _erro(status: int, mensagem: str) -> JSONResponse:
    return JSONResponse({"ok": False, "mensagem": mensagem}, status_code=status)


def _remetente_permitido(remetente: str) -> bool:
    permitidos = config.INTEGRACAO_EMAIL_REMETENTES
    if not permitidos:
        return True
    dominio = "@" + remetente.split("@")[-1]
    return remetente in permitidos or dominio in permitidos


@router.post("/email")
async def receber_planilha(arquivo: UploadFile = File(...), remetente: str = Form(...), assunto: str = Form(""),
                           x_chave_integracao: str = Header("")):
    if not config.INTEGRACAO_EMAIL_CHAVE or not hmac.compare_digest(x_chave_integracao, config.INTEGRACAO_EMAIL_CHAVE):
        return _erro(401, "Chave de integração inválida.")
    remetente = remetente.strip().lower()
    if "@" not in remetente:
        return _erro(400, "Remetente inválido.")
    if not _remetente_permitido(remetente):
        log.warning("Planilha recusada de remetente não autorizado: %s", remetente)
        return _erro(403, "Remetente não autorizado a enviar planilhas.")

    conteudo = await arquivo.read(TAMANHO_MAXIMO + 1)
    if not conteudo:
        return _erro(422, "O anexo está vazio.")
    if len(conteudo) > TAMANHO_MAXIMO:
        return _erro(422, "O anexo passa de 2 MB. Envie só a planilha de promoções em CSV.")
    try:
        with conectar() as conn:
            lote = registrar_lote(conn, conteudo, arquivo.filename, remetente_email=remetente, origem="email")
    except ErroArquivo as e:
        return _erro(422, f"Não foi possível ler a planilha {arquivo.filename}. {e}")

    try:  # extra: se a IA falhar, o lote continua gravado
        with conectar() as conn:
            assistente.sugerir_codigos(conn, lote["lote_id"])
    except Exception:
        log.exception("Falha ao gerar sugestões de IA para o lote %s", lote["codigo"])

    with conectar() as conn:
        return {"ok": True, **resumo_email.montar(conn, lote["lote_id"])}
