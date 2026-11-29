"""Fixtures compartilhadas: cadastros de referência lidos dos CSVs de seed (sem banco)."""
from datetime import date
from pathlib import Path

import pytest

from app.validacao.referencia import carregar_de_csv

RAIZ = Path(__file__).resolve().parent.parent
DATA_REFERENCIA = date(2026, 11, 30)


@pytest.fixture(scope="session")
def cadastros() -> tuple[dict, dict]:
    return carregar_de_csv()


@pytest.fixture(scope="session")
def produtos(cadastros) -> dict:
    return cadastros[0]


@pytest.fixture(scope="session")
def filiais(cadastros) -> dict:
    return cadastros[1]


@pytest.fixture(scope="session")
def arquivo_referencia() -> bytes:
    return (RAIZ / "data" / "exemplos" / "promocoes_semana.csv").read_bytes()
