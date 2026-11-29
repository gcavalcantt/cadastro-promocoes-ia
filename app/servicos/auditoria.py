"""Registro de auditoria (a tabela só aceita inserções)."""
from __future__ import annotations

from psycopg.types.json import Jsonb


def registrar(conn, acao: str, entidade: str, entidade_id: int | None = None,
              usuario_id: int | None = None, detalhes: dict | None = None) -> None:
    conn.execute(
        """INSERT INTO auditoria (usuario_id, acao, entidade, entidade_id, detalhes)
           VALUES (%s, %s, %s, %s, %s)""",
        (usuario_id, acao, entidade, entidade_id, Jsonb(detalhes or {})),
    )
