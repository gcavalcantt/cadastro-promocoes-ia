"""Login e logout."""
from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.auth import COOKIE_SESSAO, DURACAO_SESSAO, criar_token, verificar_senha
from app.db import conectar
from app.servicos import auditoria
from app.telas import templates

router = APIRouter()


@router.get("/login")
def tela_login(request: Request):
    return templates.TemplateResponse(request, "login.html", {})


@router.post("/login")
def fazer_login(request: Request, email: str = Form(...), senha: str = Form(...)):
    email = email.strip().lower()
    with conectar() as conn:
        usuario = conn.execute(
            "SELECT id, nome, perfil, senha_hash FROM usuarios WHERE email = %s AND ativo", (email,)
        ).fetchone()
        valido = verificar_senha(senha, usuario["senha_hash"] if usuario else None)
        if not valido:
            auditoria.registrar(conn, "LOGIN_FALHOU", "usuario", usuario["id"] if usuario else None,
                                detalhes={"email": email})
            return templates.TemplateResponse(
                request, "login.html", {"erro": "E-mail ou senha incorretos.", "email": email}, status_code=401)
        auditoria.registrar(conn, "LOGIN", "usuario", usuario["id"], usuario["id"])

    resposta = RedirectResponse("/lotes", status_code=303)
    resposta.set_cookie(
        COOKIE_SESSAO, criar_token(usuario), max_age=int(DURACAO_SESSAO.total_seconds()),
        httponly=True, secure=request.url.scheme == "https", samesite="lax",
    )
    return resposta


@router.post("/logout")
def sair():
    resposta = RedirectResponse("/login", status_code=303)
    resposta.delete_cookie(COOKIE_SESSAO)
    return resposta
