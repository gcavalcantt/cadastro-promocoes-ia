"""IA na aplicação, com o modelo SIMULADO (nenhuma chamada real, nenhum custo).

Confere: sugestão de código validada contra o catálogo, modelo de reserva, registro
de cada chamada, limite diário, cache da explicação e que a aplicação segue sem IA.
Usa o mesmo banco de teste de test_fluxo_banco.py (DATABASE_URL_TESTE).
"""
import json
import re

import httpx
import pytest

from app import config, ia
from app.db import conectar
from app.servicos import assistente
from tests.test_fluxo_banco import _enviar, _linha, banco  # noqa: F401  (fixture reaproveitada)

pytestmark = pytest.mark.skipif(not __import__("os").environ.get("DATABASE_URL_TESTE"),
                                reason="defina DATABASE_URL_TESTE para rodar os testes com banco")


class ModeloFalso:
    """Substitui httpx.post. Responde conforme a finalidade e guarda o que recebeu."""

    def __init__(self, status_por_modelo=None, sugestoes=None, explicacao="Preço abaixo do custo; confira com o comercial."):
        self.status_por_modelo = status_por_modelo or {}
        self.sugestoes = sugestoes or {}
        self.explicacao = explicacao
        self.chamadas = []

    def __call__(self, url, headers, json, timeout):  # noqa: A002 (mesma assinatura do httpx.post)
        self.chamadas.append(json)
        requisicao = httpx.Request("POST", url)
        status = self.status_por_modelo.get(json["model"], 200)
        if status != 200:
            return httpx.Response(status, json={"error": "simulado"}, request=requisicao)
        conteudo = json["messages"][1]["content"]
        if "Catálogo" in conteudo:
            refs = re.findall(r"ref (\d+):", conteudo)
            corpo = {"linhas": [{"ref": r, "cod_produto": self.sugestoes.get("todas", "1006"),
                                 "confianca": "alta", "motivo": "Preço compatível."} for r in refs]}
        else:
            corpo = {"explicacao": self.explicacao}
        return httpx.Response(200, request=requisicao, json={
            "choices": [{"message": {"content": __import__("json").dumps(corpo)}}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 120}})


@pytest.fixture
def ia_ligada(monkeypatch):
    monkeypatch.setattr(config, "IA_HABILITADA", True)
    monkeypatch.setattr(config, "IA_API_KEY", "chave-falsa")
    monkeypatch.setattr(config, "IA_MODELO", "principal")
    monkeypatch.setattr(config, "IA_MODELO_RESERVA", "reserva")
    monkeypatch.setattr(config, "IA_LIMITE_CHAMADAS_POR_DIA", 300)
    monkeypatch.setattr(config, "IA_LIMITE_CHAMADAS_POR_LOTE", 5)


def _usar(monkeypatch, modelo: ModeloFalso) -> ModeloFalso:
    monkeypatch.setattr(ia.httpx, "post", modelo)
    return modelo


def _execucoes() -> list[dict]:
    with conectar() as conn:
        return list(conn.execute("SELECT modelo, sucesso, finalidade, tokens_entrada FROM execucoes_ia ORDER BY id"))


def test_sugestao_de_codigo_e_registrada_e_validada(banco, ia_ligada, monkeypatch):
    modelo = _usar(monkeypatch, ModeloFalso())
    lote = _enviar(banco)["codigo"]
    with conectar() as conn:
        lote_id = conn.execute("SELECT id FROM lotes WHERE codigo = %s", (lote,)).fetchone()["id"]
        assert assistente.sugerir_codigos(conn, lote_id) == 4  # as 4 divergências; a P-103 já tinha sugestão
    assert len(modelo.chamadas) == 1                          # uma chamada para todas as linhas
    assert "Renata" not in json.dumps(modelo.chamadas, ensure_ascii=False)  # sem dados pessoais
    p031 = _linha("P-031", lote)
    assert p031["correcao_sugerida"]["ia"]["cod_produto"] == "1006"
    assert p031["correcao_sugerida"]["candidatos"] == ["1012", "1006"]
    assert _execucoes() == [{"modelo": "principal", "sucesso": True, "finalidade": "sugerir_codigo",
                             "tokens_entrada": 900}]


def test_codigo_fora_do_catalogo_e_descartado(banco, ia_ligada, monkeypatch):
    _usar(monkeypatch, ModeloFalso(sugestoes={"todas": "9999"}))
    lote = _enviar(banco)["codigo"]
    with conectar() as conn:
        lote_id = conn.execute("SELECT id FROM lotes WHERE codigo = %s", (lote,)).fetchone()["id"]
        assert assistente.sugerir_codigos(conn, lote_id) == 0
    assert "ia" not in _linha("P-031", lote)["correcao_sugerida"]


def test_modelo_de_reserva_quando_principal_esta_no_limite(banco, ia_ligada, monkeypatch):
    _usar(monkeypatch, ModeloFalso(status_por_modelo={"principal": 429}))
    lote = _enviar(banco)["codigo"]
    with conectar() as conn:
        texto = assistente.explicar_linha(conn, _linha("P-004", lote)["id"])
    assert "abaixo do custo" in texto
    assert [(e["modelo"], e["sucesso"]) for e in _execucoes()] == [("principal", False), ("reserva", True)]


def test_explicacao_fica_guardada_e_nao_paga_de_novo(banco, ia_ligada, monkeypatch):
    modelo = _usar(monkeypatch, ModeloFalso())
    lote = _enviar(banco)["codigo"]
    linha_id = _linha("P-004", lote)["id"]
    with conectar() as conn:
        assistente.explicar_linha(conn, linha_id)
    with conectar() as conn:
        assistente.explicar_linha(conn, linha_id)
    assert len(modelo.chamadas) == 1


def test_falha_total_avisa_e_registra_as_tentativas(banco, ia_ligada, monkeypatch):
    _usar(monkeypatch, ModeloFalso(status_por_modelo={"principal": 500, "reserva": 503}))
    lote = _enviar(banco)["codigo"]
    with conectar() as conn:
        with pytest.raises(ia.IAIndisponivel, match="não respondeu"):
            assistente.explicar_linha(conn, _linha("P-004", lote)["id"])
    assert [e["sucesso"] for e in _execucoes()] == [False, False]


def test_limite_diario_bloqueia_novas_chamadas(banco, ia_ligada, monkeypatch):
    _usar(monkeypatch, ModeloFalso())
    monkeypatch.setattr(config, "IA_LIMITE_CHAMADAS_POR_DIA", 1)
    lote = _enviar(banco)["codigo"]
    with conectar() as conn:
        assistente.explicar_linha(conn, _linha("P-004", lote)["id"])
    with conectar() as conn:
        with pytest.raises(ia.IAIndisponivel, match="limite diário"):
            assistente.explicar_linha(conn, _linha("P-005", lote)["id"])


def test_ia_desligada_nao_chama_nada_e_o_envio_segue(banco, monkeypatch):
    modelo = _usar(monkeypatch, ModeloFalso())
    monkeypatch.setattr(config, "IA_HABILITADA", False)
    from fastapi.testclient import TestClient

    from app.main import app
    cliente = TestClient(app, follow_redirects=False)
    cliente.post("/login", data={"email": "operador@promocoes.teste", "senha": "senha-de-teste"})
    arquivo = open("data/exemplos/promocoes_semana.csv", "rb").read()
    r = cliente.post("/lotes", files={"arquivo": ("promocoes_semana.csv", arquivo, "text/csv")})
    assert r.status_code == 303
    assert modelo.chamadas == []
    assert "Explicar com IA" not in cliente.get("/aprovacoes").text


def test_envio_pela_tela_gera_sugestoes_e_aprovador_ve(banco, ia_ligada, monkeypatch):
    _usar(monkeypatch, ModeloFalso())
    from fastapi.testclient import TestClient

    from app.main import app
    cliente = TestClient(app, follow_redirects=False)
    cliente.post("/login", data={"email": "operador@promocoes.teste", "senha": "senha-de-teste"})
    arquivo = open("data/exemplos/promocoes_semana.csv", "rb").read()
    destino = cliente.post("/lotes", files={"arquivo": ("promocoes_semana.csv", arquivo, "text/csv")}).headers["location"]
    pagina = cliente.get(destino).text
    assert "A IA indica o código 1006" in pagina
    assert "A IA sugeriu código para 4 linhas" in pagina
    fila = cliente.get("/aprovacoes").text
    assert "indicado pela IA" in fila and "Explicar com IA" in fila
