"""Carrega os cadastros de referência no formato que o motor espera.

- carregar_do_banco: usado pela aplicação (tela, e-mail).
- carregar_de_csv: usado pelos testes e pelo script de casos, sem precisar de banco.
"""
from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

PASTA_SEED = Path(__file__).resolve().parents[2] / "db" / "seed"


def _produto(descricao, categoria, preco_atual, custo) -> dict:
    return {"descricao": descricao, "categoria": categoria,
            "preco_atual": Decimal(str(preco_atual)), "custo": Decimal(str(custo))}


def carregar_de_csv(pasta: Path = PASTA_SEED) -> tuple[dict, dict]:
    def ler(nome):
        with open(pasta / nome, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f, delimiter=";"))

    produtos = {p["cod_produto"]: _produto(p["descricao"], p["categoria"], p["preco_atual"], p["custo"])
                for p in ler("cadastro_produtos.csv")}
    filiais = {f["cod_filial"]: {"nome": f["nome"], "situacao": f["situacao"]} for f in ler("filiais.csv")}
    return produtos, filiais


def carregar_do_banco(conn) -> tuple[dict, dict, list[dict]]:
    """Devolve (produtos, filiais, promoções ativas) lidos do banco."""
    produtos = {r["cod_produto"]: _produto(r["descricao"], r["categoria"], r["preco_atual"], r["custo"])
                for r in conn.execute("SELECT * FROM produtos")}
    filiais = {r["cod_filial"]: {"nome": r["nome"], "situacao": r["situacao"]}
               for r in conn.execute("SELECT * FROM filiais")}
    ativas = list(conn.execute(
        """SELECT p.cod_produto, p.cod_filial, p.preco_promocional, p.data_inicio, p.data_fim,
                  l.codigo AS lote_codigo
           FROM promocoes p JOIN lotes l ON l.id = p.lote_id
           WHERE p.ativa"""
    ))
    return produtos, filiais, ativas
