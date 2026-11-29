"""Aplica as migrations de db/migrations em ordem, uma única vez cada.

Uso: python -m db.migrate   (usa a DATABASE_URL do ambiente)
"""
from pathlib import Path

from app.db import conectar

PASTA = Path(__file__).parent / "migrations"


def main() -> None:
    with conectar() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " arquivo text PRIMARY KEY, aplicado_em timestamptz NOT NULL DEFAULT now())"
        )
        aplicadas = {r["arquivo"] for r in conn.execute("SELECT arquivo FROM schema_migrations")}
        for arquivo in sorted(PASTA.glob("*.sql")):
            if arquivo.name in aplicadas:
                continue
            print(f"Aplicando {arquivo.name}...")
            with conn.transaction():
                conn.execute(arquivo.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (arquivo) VALUES (%s)", (arquivo.name,))
    print("Migrations em dia.")


if __name__ == "__main__":
    main()
