"""Carrega filiais e produtos a partir de db/seed/*.csv (pode rodar várias vezes).

Uso: python -m db.seed
Os CSVs vêm com BOM UTF-8 e quebra de linha CRLF: por isso utf-8-sig e newline="".
"""
import csv
from pathlib import Path

from app.db import conectar

PASTA = Path(__file__).parent / "seed"


def ler(nome: str) -> list[dict]:
    with open(PASTA / nome, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def main() -> None:
    filiais = ler("filiais.csv")
    produtos = ler("cadastro_produtos.csv")
    with conectar() as conn, conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO filiais (cod_filial, nome, cidade, uf, situacao)
               VALUES (%(cod_filial)s, %(nome)s, %(cidade)s, %(uf)s, %(situacao)s)
               ON CONFLICT (cod_filial) DO UPDATE SET
                 nome = EXCLUDED.nome, cidade = EXCLUDED.cidade,
                 uf = EXCLUDED.uf, situacao = EXCLUDED.situacao""",
            filiais,
        )
        cur.executemany(
            """INSERT INTO produtos (cod_produto, descricao, categoria, preco_atual, custo)
               VALUES (%(cod_produto)s, %(descricao)s, %(categoria)s, %(preco_atual)s, %(custo)s)
               ON CONFLICT (cod_produto) DO UPDATE SET
                 descricao = EXCLUDED.descricao, categoria = EXCLUDED.categoria,
                 preco_atual = EXCLUDED.preco_atual, custo = EXCLUDED.custo""",
            produtos,
        )
    print(f"Seed ok: {len(filiais)} filiais, {len(produtos)} produtos.")


if __name__ == "__main__":
    main()
