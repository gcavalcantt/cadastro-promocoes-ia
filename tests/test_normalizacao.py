"""Leitura do arquivo e limpeza de formatos."""
from datetime import date
from decimal import Decimal

import pytest

from app.validacao.normalizacao import (
    ErroArquivo,
    ler_arquivo,
    normalizar_codigo,
    normalizar_data,
    normalizar_filial,
    normalizar_preco,
)


@pytest.mark.parametrize("entrada, esperado", [
    ("12.90", Decimal("12.90")),
    ("12,90", Decimal("12.90")),
    ("R$ 11,42", Decimal("11.42")),
    ("r$12,5", Decimal("12.50")),
    ("1.234,56", Decimal("1234.56")),
    ("1,234.56", Decimal("1234.56")),
    (" 7 ", Decimal("7.00")),
])
def test_preco_formatos_aceitos(entrada, esperado):
    assert normalizar_preco(entrada).valor == esperado


@pytest.mark.parametrize("entrada, status", [("", "vazio"), ("   ", "vazio"), ("doze", "invalido"), ("1,2,3", "invalido")])
def test_preco_vazio_ou_invalido(entrada, status):
    assert normalizar_preco(entrada).status == status


def test_preco_formato_padrao_nao_gera_nota():
    assert normalizar_preco("6.64").nota is None
    assert normalizar_preco("R$ 6,64").nota is not None


@pytest.mark.parametrize("entrada, esperado", [
    ("2026-12-07", date(2026, 12, 7)),
    ("07/12/2026", date(2026, 12, 7)),   # padrão brasileiro: dia/mês
    ("02/12/2026", date(2026, 12, 2)),   # ambígua: assumimos dia/mês
    ("07-12-2026", date(2026, 12, 7)),
    ("2026-12-07 00:00:00", date(2026, 12, 7)),
])
def test_data_formatos_aceitos(entrada, esperado):
    assert normalizar_data(entrada).valor == esperado


@pytest.mark.parametrize("entrada", ["31/02/2026", "amanhã", "2026-13-01"])
def test_data_invalida(entrada):
    assert normalizar_data(entrada).status == "invalido"


def test_codigo_e_filial():
    assert normalizar_codigo(" 1010 ").valor == "1010"
    assert normalizar_codigo("1001.0").valor == "1001"
    assert normalizar_filial("f04").valor == "F04"
    assert normalizar_filial("").status == "vazio"


def test_le_arquivo_de_referencia(arquivo_referencia):
    linhas, avisos = ler_arquivo(arquivo_referencia)
    assert len(linhas) == 150
    assert avisos == []
    assert linhas[0].numero_linha == 2  # o cabeçalho é a linha 1
    assert linhas[0].campos["cod_produto"] == "1006"


def test_le_arquivo_com_virgula_latin1_e_colunas_diferentes():
    texto = "Código Produto,Loja,Preço,Início,Fim\n1006,F03,\"6,64\",07/12/2026,14/12/2026\n"
    linhas, avisos = ler_arquivo(texto.encode("cp1252"))
    assert linhas[0].campos["cod_produto"] == "1006"
    assert linhas[0].campos["preco_promocional"] == "6,64"
    assert len(avisos) == 2  # codificação e separador


def test_arquivo_sem_coluna_obrigatoria():
    with pytest.raises(ErroArquivo, match="preco_promocional"):
        ler_arquivo(b"cod_produto;filial;data_inicio;data_fim\n1006;F03;2026-12-07;2026-12-14\n")


def test_ignora_linhas_vazias():
    texto = b"cod_produto;filial;preco_promocional;data_inicio;data_fim\n\n1006;F03;6.64;2026-12-07;2026-12-14\n;;;;\n"
    linhas, _ = ler_arquivo(texto)
    assert len(linhas) == 1
