"""Aplicação FastAPI: rotas, arquivos estáticos e tratamento de sessão."""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.auth import NaoAutenticado, SemPermissao
from app.db import conectar
from app.routers import aprovacoes, autenticacao, lotes
from app.telas import templates

app = FastAPI(title="Cadastro de Promoções com IA", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "static"), name="static")
app.include_router(autenticacao.router)
app.include_router(lotes.router)
app.include_router(aprovacoes.router)


@app.exception_handler(NaoAutenticado)
def redirecionar_login(request: Request, exc: NaoAutenticado):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(SemPermissao)
def sem_permissao(request: Request, exc: SemPermissao):
    return templates.TemplateResponse(request, "erro.html", {
        "titulo": "Ação restrita ao aprovador",
        "mensagem": "Seu perfil é de operador. Peça a um aprovador para decidir este caso."}, status_code=403)


@app.get("/")
def inicio():
    return RedirectResponse("/lotes", status_code=303)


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
    return {"status": "ok", **linha}
