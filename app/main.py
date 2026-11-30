"""Aplicação FastAPI: rotas, arquivos estáticos, sessão e tratamento de erros."""
import logging
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.auth import NaoAutenticado, SemPermissao
from app.db import conectar
from app.migracoes import pendentes as migracoes_pendentes
from app.routers import aprovacoes, autenticacao, integracao, lotes, painel
from app.telas import templates

app = FastAPI(title="Cadastro de Promoções com IA", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "static"), name="static")
app.include_router(autenticacao.router)
app.include_router(lotes.router)
app.include_router(aprovacoes.router)
app.include_router(painel.router)
app.include_router(integracao.router)
log = logging.getLogger("app")


@app.exception_handler(NaoAutenticado)
def redirecionar_login(request: Request, exc: NaoAutenticado):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(SemPermissao)
def sem_permissao(request: Request, exc: SemPermissao):
    return templates.TemplateResponse(request, "erro.html", {
        "titulo": "Ação restrita ao aprovador",
        "mensagem": "Seu perfil é de operador. Peça a um aprovador para decidir este caso."}, status_code=403)


@app.exception_handler(Exception)
def erro_inesperado(request: Request, exc: Exception):
    """Falha não prevista: registra o detalhe no log com um código e mostra uma mensagem útil."""
    referencia = uuid.uuid4().hex[:8]
    log.error("Erro %s em %s %s", referencia, request.method, request.url.path, exc_info=exc)
    return templates.TemplateResponse(request, "erro.html", {
        "titulo": "Não foi possível concluir esta ação",
        "mensagem": "Nada foi gravado pela metade: a operação foi desfeita por inteiro. Tente de novo. "
                    f"Se continuar, avise o responsável técnico informando o código {referencia}."},
        status_code=500)


@app.get("/")
def inicio():
    return RedirectResponse("/painel", status_code=303)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    """Também é chamado diariamente pelo cron da Vercel para o Supabase não pausar."""
    with conectar() as conn:
        linha = conn.execute(
            "SELECT (SELECT count(*) FROM produtos) AS produtos, (SELECT count(*) FROM filiais) AS filiais"
        ).fetchone()
        pendentes = migracoes_pendentes(conn)
    return {"status": "ok" if not pendentes else "banco_desatualizado", **linha, "migracoes_pendentes": pendentes}
