"""Aplicação FastAPI. Por enquanto só os endpoints de saúde, para validar o deploy."""
from fastapi import FastAPI

from app.db import conectar

app = FastAPI(title="Cadastro de Promoções com IA")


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
