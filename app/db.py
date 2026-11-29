"""Conexão com o PostgreSQL.

Uma conexão por requisição: adequado para funções serverless (Vercel).
prepare_threshold=None é necessário com o pooler do Supabase em modo transação.
"""
import psycopg
from psycopg.rows import dict_row

from app import config


def conectar() -> psycopg.Connection:
    if not config.DATABASE_URL:
        raise RuntimeError("DATABASE_URL não configurada")
    return psycopg.connect(config.DATABASE_URL, prepare_threshold=None, row_factory=dict_row)
