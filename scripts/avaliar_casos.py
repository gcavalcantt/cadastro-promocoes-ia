"""Roda os casos de teste de tests/casos_teste.csv e mostra a taxa de acerto.

Uso: python -m scripts.avaliar_casos

Cada caso é uma linha de entrada processada pelo motor real (leitura do CSV +
normalização + regras), num contexto em que já existe UMA promoção ativa:
Arroz Tipo 1 5kg (1001) na filial F01, de 11/12 a 17/12/2026, por R$ 16,32.

Critério de acerto: a classificação bate com a esperada E, quando informado,
o motivo esperado aparece entre os motivos da linha.
"""
from __future__ import annotations

import csv
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.validacao.motor import processar_lote
from app.validacao.normalizacao import ler_arquivo
from app.validacao.referencia import carregar_de_csv

ARQUIVO_CASOS = Path(__file__).resolve().parents[1] / "tests" / "casos_teste.csv"
DATA_REFERENCIA = date(2026, 11, 30)
PROMOCAO_ATIVA = {
    "cod_produto": "1001", "cod_filial": "F01", "preco_promocional": Decimal("16.32"),
    "data_inicio": date(2026, 12, 11), "data_fim": date(2026, 12, 17), "lote_codigo": "L-TESTE",
}
COLUNAS_ENTRADA = ["id_linha", "cod_produto", "descricao_produto", "filial",
                   "preco_promocional", "data_inicio", "data_fim", "solicitante"]


def carregar_casos() -> list[dict]:
    with open(ARQUIVO_CASOS, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def avaliar_caso(caso: dict, produtos: dict, filiais: dict) -> dict:
    """Monta um CSV de uma linha com o caso e passa pelo motor completo."""
    linha = {**caso, "id_linha": caso["caso"], "solicitante": "Teste"}
    texto = ";".join(COLUNAS_ENTRADA) + "\n" + ";".join(linha[c] for c in COLUNAS_ENTRADA) + "\n"
    linhas, _ = ler_arquivo(texto.encode("utf-8"))
    r = processar_lote(linhas, produtos, filiais, DATA_REFERENCIA, [PROMOCAO_ATIVA])[0]
    codigos = [m.codigo for m in r.motivos]
    acertou = r.classificacao == caso["resultado_esperado"] and (
        not caso["motivo_esperado"] or caso["motivo_esperado"] in codigos)
    return {"caso": caso["caso"], "cenario": caso["cenario"],
            "esperado": f"{caso['resultado_esperado']} {caso['motivo_esperado']}".strip(),
            "obtido": f"{r.classificacao} {', '.join(codigos)}".strip(), "acertou": acertou}


def avaliar_todos() -> list[dict]:
    produtos, filiais = carregar_de_csv()
    return [avaliar_caso(c, produtos, filiais) for c in carregar_casos()]


def main() -> None:
    resultados = avaliar_todos()
    print("| Caso | Cenário | Esperado | Obtido | Acertou |")
    print("|---|---|---|---|---|")
    for r in resultados:
        print(f"| {r['caso']} | {r['cenario']} | {r['esperado']} | {r['obtido']} | "
              f"{'sim' if r['acertou'] else 'NÃO'} |")
    acertos = sum(r["acertou"] for r in resultados)
    print(f"\nTaxa de acerto: {acertos}/{len(resultados)} = {acertos / len(resultados):.0%}")
    sys.exit(0 if acertos == len(resultados) else 1)


if __name__ == "__main__":
    main()
