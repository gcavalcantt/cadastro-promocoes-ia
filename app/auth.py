"""Login com dois perfis: operador e aprovador.

A sessão é um token JWT assinado com JWT_SECRET, guardado em cookie HttpOnly
(o JavaScript da página não consegue ler) com validade de 8 horas.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Request

from app import config

COOKIE_SESSAO = "sessao"
DURACAO_SESSAO = timedelta(hours=8)
ALGORITMO = "HS256"

# Hash de uma senha qualquer: usado quando o e-mail não existe, para o tempo de
# resposta ser o mesmo e não revelar quais e-mails estão cadastrados.
_HASH_FALSO = bcrypt.hashpw(b"senha-que-ninguem-usa", bcrypt.gensalt()).decode()


class NaoAutenticado(Exception):
    """Sem sessão válida: a aplicação redireciona para o login."""


class SemPermissao(Exception):
    """Sessão válida, mas o perfil não pode fazer esta ação."""


def _segredo() -> str:
    if not config.JWT_SECRET:
        raise RuntimeError("JWT_SECRET não configurado")
    return config.JWT_SECRET


def verificar_senha(senha: str, senha_hash: str | None) -> bool:
    return bcrypt.checkpw(senha.encode(), (senha_hash or _HASH_FALSO).encode()) and senha_hash is not None


def criar_token(usuario: dict) -> str:
    agora = datetime.now(timezone.utc)
    dados = {
        "sub": str(usuario["id"]),
        "nome": usuario["nome"],
        "perfil": usuario["perfil"],
        "iat": agora,
        "exp": agora + DURACAO_SESSAO,
    }
    return jwt.encode(dados, _segredo(), algorithm=ALGORITMO)


def usuario_atual(request: Request) -> dict:
    token = request.cookies.get(COOKIE_SESSAO)
    if not token:
        raise NaoAutenticado()
    try:
        dados = jwt.decode(token, _segredo(), algorithms=[ALGORITMO])
    except jwt.PyJWTError:
        raise NaoAutenticado()
    return {"id": int(dados["sub"]), "nome": dados["nome"], "perfil": dados["perfil"]}


def exigir_aprovador(usuario: dict = Depends(usuario_atual)) -> dict:
    if usuario["perfil"] != "aprovador":
        raise SemPermissao()
    return usuario
