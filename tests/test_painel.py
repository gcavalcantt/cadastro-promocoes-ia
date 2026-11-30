"""Painel: totais, filtros, alertas de anomalia, tempo economizado e a própria tela."""
from datetime import date

import pytest

from app.db import conectar
from app.servicos import dashboard
from app.servicos.lotes import reverter_lote
from app.telas import horas
from tests.test_fluxo_banco import URL, _enviar, banco  # noqa: F401


def test_alerta_por_limite_fixo_e_por_desvio():
    lotes = [{"lote_id": i, "lote_codigo": f"L{i}", "taxa_rejeicao": t} for i, t in enumerate([20.0, 22.0, 21.0, 34.0])]
    assert dashboard.alertas_de_anomalia(lotes)[0]["lote_codigo"] == "L3"  # 34%: abaixo do limite fixo, mas destoa dos ~21% dos outros
    assert dashboard.alertas_de_anomalia([{"lote_id": 1, "lote_codigo": "L1", "taxa_rejeicao": 40.0}])  # acima de 35%
    assert dashboard.alertas_de_anomalia([{"lote_id": 1, "lote_codigo": "L1", "taxa_rejeicao": 22.0}]) == []


def test_formato_de_horas():
    assert (horas(368), horas(45), horas(60)) == ("6h08", "45 min", "1h00")


com_banco = pytest.mark.skipif(not URL, reason="defina DATABASE_URL_TESTE para rodar os testes com banco")


@com_banco
def test_totais_do_lote_de_referencia(banco):
    _enviar(banco)
    with conectar() as conn:
        d = dashboard.montar(conn, dashboard.Filtros())
    t = d["totais"]
    assert (t["recebidas"], t["cadastradas"], t["revisao"], t["rejeitadas"]) == (150, 76, 41, 33)
    assert (t["pendentes"], t["ativas_erp"]) == (41, 76)
    rejeicoes = {m["codigo"]: m["linhas"] for m in d["motivos"] if m["severidade"] == "rejeicao"}
    assert rejeicoes["PRODUTO_INEXISTENTE"] == 8 and rejeicoes["DUPLICADA_NO_LOTE"] == 5
    assert d["tempo"]["economia_min"] == 150 * 3 - 41 * 2
    assert d["alertas"] == []  # 22% de rejeição: abaixo do limite
    assert any("F99" in i for i in d["insights"])  # filiais que não existem no cadastro


@com_banco
def test_filtros_por_filial_produto_e_periodo(banco):
    _enviar(banco)
    with conectar() as conn:
        f03 = dashboard.montar(conn, dashboard.Filtros(filial="F03"))["totais"]["recebidas"]
        arroz = dashboard.montar(conn, dashboard.Filtros(produto="1001"))["totais"]["recebidas"]
        futuro = dashboard.montar(conn, dashboard.Filtros(de=date(2030, 1, 1)))["totais"]["recebidas"]
        esperado_f03 = conn.execute("SELECT count(*) AS n FROM linhas_lote WHERE cod_filial = 'F03'").fetchone()["n"]
    assert f03 == esperado_f03 and 0 < f03 < 150
    assert 0 < arroz < 150
    assert futuro == 0


@com_banco
def test_reenvio_gera_alerta_e_reversao_sai_do_padrao(banco):
    primeiro = _enviar(banco)["codigo"]
    segundo = _enviar(banco)["codigo"]  # tudo duplicado: rejeição alta
    with conectar() as conn:
        alertas = dashboard.montar(conn, dashboard.Filtros())["alertas"]
    assert [a["lote_codigo"] for a in alertas] == [segundo]
    with conectar() as conn:
        reverter_lote(conn, primeiro, banco["aprovador"], "Teste de reversão no painel")
    with conectar() as conn:
        sem = dashboard.montar(conn, dashboard.Filtros())["totais"]["recebidas"]
        com = dashboard.montar(conn, dashboard.Filtros(incluir_revertidos=True))["totais"]["recebidas"]
    assert (sem, com) == (150, 300)


@com_banco
def test_tela_do_painel_e_saude_do_banco(banco):
    from fastapi.testclient import TestClient

    from app.main import app
    _enviar(banco)
    cliente = TestClient(app, follow_redirects=False)
    cliente.post("/login", data={"email": "operador@promocoes.teste", "senha": "senha-de-teste"})
    r = cliente.get("/painel?filial=F03&de=2026-01-01")
    assert r.status_code == 200
    assert "Tempo economizado" in r.text and "Como cada número é calculado" in r.text
    assert "%(filial)s" in r.text  # a consulta mostrada usa parâmetro, não o valor colado
    assert cliente.get("/health/db").json()["migracoes_pendentes"] == []
