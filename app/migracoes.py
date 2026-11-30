"""Confere se o banco está na mesma versão do código (migrations aplicadas)."""
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent / "db" / "migrations"


def pendentes(conn) -> list[str]:
    esperadas = sorted(p.name for p in PASTA.glob("*.sql"))
    aplicadas = {r["arquivo"] for r in conn.execute("SELECT arquivo FROM schema_migrations")}
    return [m for m in esperadas if m not in aplicadas]
