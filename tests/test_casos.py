"""Casos de teste do enunciado (tests/casos_teste.csv): exige 100% de acerto."""
import pytest

from scripts.avaliar_casos import avaliar_todos

RESULTADOS = avaliar_todos()


@pytest.mark.parametrize("resultado", RESULTADOS, ids=[r["caso"] for r in RESULTADOS])
def test_caso(resultado):
    assert resultado["acertou"], f"esperado: {resultado['esperado']} | obtido: {resultado['obtido']}"
