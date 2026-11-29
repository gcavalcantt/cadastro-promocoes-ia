"""Cria (ou redefine a senha de) um usuário de teste.

Uso: python -m scripts.criar_usuario --email aprovador@teste.local --nome "Aprovador" --perfil aprovador
A senha é digitada no terminal (não aparece na tela) e só o hash vai para o banco.
"""
import argparse
import getpass

import bcrypt

from app.db import conectar


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--email", required=True)
    p.add_argument("--nome", required=True)
    p.add_argument("--perfil", required=True, choices=["operador", "aprovador"])
    args = p.parse_args()

    senha = getpass.getpass("Senha: ")
    if len(senha) < 10:
        raise SystemExit("Use pelo menos 10 caracteres.")
    if senha != getpass.getpass("Confirme a senha: "):
        raise SystemExit("As senhas não conferem.")

    senha_hash = bcrypt.hashpw(senha.encode(), bcrypt.gensalt()).decode()
    with conectar() as conn:
        conn.execute(
            """INSERT INTO usuarios (email, nome, senha_hash, perfil) VALUES (%s, %s, %s, %s)
               ON CONFLICT (email) DO UPDATE SET nome = EXCLUDED.nome,
                 senha_hash = EXCLUDED.senha_hash, perfil = EXCLUDED.perfil""",
            (args.email.lower(), args.nome, senha_hash, args.perfil),
        )
    print(f"Usuário {args.email} ({args.perfil}) pronto.")


if __name__ == "__main__":
    main()
