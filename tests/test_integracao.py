"""Entrada por e-mail: a rota que o n8n chama com a planilha anexada."""
import pytest

from app import config
from app.db import conectar
from tests.test_fluxo_banco import URL, banco  # noqa: F401

pytestmark = pytest.mark.skipif(not URL, reason="defina DATABASE_URL_TESTE para rodar os testes com banco")
CHAVE = "chave-de-integracao-dos-testes"
ARQUIVO = open("data/exemplos/promocoes_semana.csv", "rb").read()


@pytest.fixture
def cliente(banco, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    monkeypatch.setattr(config, "INTEGRACAO_EMAIL_CHAVE", CHAVE)
    monkeypatch.setattr(config, "INTEGRACAO_EMAIL_REMETENTES", [])
    monkeypatch.setattr(config, "IA_HABILITADA", False)
    return TestClient(app)


def _enviar(cliente, chave=CHAVE, remetente="comercial@atacado.teste", conteudo=ARQUIVO):
    return cliente.post("/integracao/email", headers={"X-Chave-Integracao": chave},
                        data={"remetente": remetente, "assunto": "Promoções da semana"},
                        files={"arquivo": ("promocoes_semana.csv", conteudo, "text/csv")})


def test_chave_errada_ou_ausente_e_recusada(cliente):
    assert _enviar(cliente, chave="errada").status_code == 401
    assert _enviar(cliente, chave="").status_code == 401
    with conectar() as conn:
        assert conn.execute("SELECT count(*) AS n FROM lotes").fetchone()["n"] == 0


def test_planilha_por_email_vira_lote_e_resposta_pronta(cliente):
    r = _enviar(cliente)
    assert r.status_code == 200
    d = r.json()
    assert d["resumo"] == {"total": 150, "cadastradas": 76, "revisao": 41, "rejeitadas": 33}
    assert "76 promoções cadastradas automaticamente" in d["texto"]
    assert "Linhas rejeitadas, com o motivo:" in d["texto"] and "e mais 18 linhas" in d["texto"]
    assert d["aprovacao"]["pendentes"] == 41 and "/aprovacoes?lote=" in d["aprovacao"]["link"]
    with conectar() as conn:
        lote = conn.execute("SELECT origem, remetente_email, enviado_por FROM lotes").fetchone()
        audit = conn.execute("SELECT detalhes FROM auditoria WHERE acao = 'LOTE_ENVIADO'").fetchone()
    assert lote == {"origem": "email", "remetente_email": "comercial@atacado.teste", "enviado_por": None}
    assert audit["detalhes"]["remetente_email"] == "comercial@atacado.teste"


def test_lista_de_remetentes_permitidos(cliente, monkeypatch):
    monkeypatch.setattr(config, "INTEGRACAO_EMAIL_REMETENTES", ["@atacado.teste"])
    assert _enviar(cliente, remetente="alguem@outro.com").status_code == 403
    assert _enviar(cliente, remetente="Comercial@Atacado.teste").status_code == 200


def test_anexo_ilegivel_volta_com_explicacao(cliente):
    r = _enviar(cliente, conteudo=b"isto;nao;e;a;planilha\n1;2;3;4;5\n")
    assert r.status_code == 422
    assert "Colunas obrigatórias não encontradas" in r.json()["mensagem"]


def test_lote_por_email_aparece_na_tela(cliente):
    _enviar(cliente)
    cliente.post("/login", data={"email": "operador@promocoes.teste", "senha": "senha-de-teste"})
    pagina = cliente.get("/lotes").text
    assert "comercial@atacado.teste" in pagina and "(e-mail)" in pagina
