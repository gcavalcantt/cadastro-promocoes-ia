"""Fluxo completo com banco: envio, aprovação, conflito, reversão e permissões.

Só roda com DATABASE_URL_TESTE apontando para um banco cujo nome termina em _teste
(ele é APAGADO e recriado a cada teste). Com o Docker local:
    docker compose exec db createdb -U promocoes promocoes_teste
    $env:DATABASE_URL_TESTE="postgresql://promocoes:promocoes_local@localhost:5434/promocoes_teste"
    pytest tests/test_fluxo_banco.py
"""
import os
from pathlib import Path

import bcrypt
import psycopg
import pytest

from app import config
from app.db import conectar
from app.servicos.aprovacoes import decidir
from app.servicos.erros import ErroNegocio
from app.servicos.lotes import registrar_lote, reverter_lote

URL = os.environ.get("DATABASE_URL_TESTE", "")
pytestmark = pytest.mark.skipif(not URL, reason="defina DATABASE_URL_TESTE para rodar os testes com banco")
ARQUIVO = (Path(__file__).resolve().parent.parent / "data" / "exemplos" / "promocoes_semana.csv").read_bytes()


@pytest.fixture
def banco(monkeypatch):
    nome_banco = URL.rsplit("/", 1)[-1].split("?")[0]
    if not nome_banco.endswith("_teste"):
        pytest.fail("Por segurança, DATABASE_URL_TESTE precisa apontar para um banco terminado em _teste")
    monkeypatch.setattr(config, "DATABASE_URL", URL)
    monkeypatch.setattr(config, "JWT_SECRET", "segredo-dos-testes-com-mais-de-32-caracteres")
    monkeypatch.setenv("DATA_REFERENCIA", "2026-11-30")
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    from db import migrate, seed
    migrate.main()
    seed.main()
    with conectar() as conn:
        ids = {}
        for perfil in ("operador", "aprovador"):
            senha_hash = bcrypt.hashpw(b"senha-de-teste", bcrypt.gensalt(4)).decode()
            ids[perfil] = conn.execute(
                "INSERT INTO usuarios (email, nome, senha_hash, perfil) VALUES (%s, %s, %s, %s) RETURNING id",
                (f"{perfil}@promocoes.teste", perfil.title(), senha_hash, perfil),
            ).fetchone()["id"]
    return ids


def _enviar(usuarios) -> dict:
    with conectar() as conn:
        return registrar_lote(conn, ARQUIVO, "promocoes_semana.csv", usuario_id=usuarios["operador"])


def _linha(id_linha: str, lote_codigo: str) -> dict:
    with conectar() as conn:
        return conn.execute(
            """SELECT l.* FROM linhas_lote l JOIN lotes lo ON lo.id = l.lote_id
               WHERE l.id_linha = %s AND lo.codigo = %s""", (id_linha, lote_codigo)).fetchone()


def _decidir(usuarios, linha, decisao, justificativa="Conferido com o time comercial", cod=None):
    with conectar() as conn:
        return decidir(conn, linha["id"], usuarios["aprovador"], decisao, justificativa, cod)


def _promocoes_ativas() -> int:
    with conectar() as conn:
        return conn.execute("SELECT count(*) AS n FROM promocoes WHERE ativa").fetchone()["n"]


def test_envio_grava_lote_e_promocoes(banco):
    r = _enviar(banco)
    assert r["resumo"] == {"total": 150, "cadastrada": 76, "revisao": 41, "rejeitada": 33}
    assert _promocoes_ativas() == 76


def test_datas_invertidas_so_aprovam_com_correcao(banco):
    lote = _enviar(banco)["codigo"]
    linha = _linha("P-011", lote)  # 31/12 -> 04/12
    with pytest.raises(ErroNegocio, match="invertidas"):
        _decidir(banco, linha, "aprovar")
    _decidir(banco, linha, "aprovar_com_correcao")
    with conectar() as conn:
        p = conn.execute("SELECT data_inicio, data_fim, origem FROM promocoes WHERE linha_id = %s",
                         (linha["id"],)).fetchone()
    assert (str(p["data_inicio"]), str(p["data_fim"]), p["origem"]) == ("2026-12-04", "2026-12-31", "aprovacao")


def test_codigo_vazio_aprovado_com_codigo_sugerido(banco):
    lote = _enviar(banco)["codigo"]
    linha = _linha("P-103", lote)  # Torrada 160g sem código
    _decidir(banco, linha, "aprovar_com_correcao")
    with conectar() as conn:
        assert conn.execute("SELECT cod_produto FROM promocoes WHERE linha_id = %s",
                            (linha["id"],)).fetchone()["cod_produto"] == "1058"


def test_divergencia_exige_escolher_o_codigo(banco):
    lote = _enviar(banco)["codigo"]
    linha = _linha("P-031", lote)  # candidatos 1012 e 1006
    with pytest.raises(ErroNegocio, match="Escolha"):
        _decidir(banco, linha, "aprovar_com_correcao")
    with pytest.raises(ErroNegocio, match="não está entre"):
        _decidir(banco, linha, "aprovar_com_correcao", cod="1001")
    _decidir(banco, linha, "aprovar_com_correcao", cod="1006")


def test_justificativa_curta_e_decisao_dupla_sao_recusadas(banco):
    lote = _enviar(banco)["codigo"]
    linha = _linha("P-004", lote)
    with pytest.raises(ErroNegocio, match="justificativa"):
        _decidir(banco, linha, "reprovar", justificativa="ok")
    _decidir(banco, linha, "reprovar", justificativa="Preço com erro de digitação")
    with pytest.raises(ErroNegocio, match="já foi decidida"):
        _decidir(banco, linha, "aprovar")
    with conectar() as conn:
        d = conn.execute("SELECT decisao, aprovador_id FROM decisoes WHERE linha_id = %s", (linha["id"],)).fetchone()
        a = conn.execute("SELECT count(*) AS n FROM auditoria WHERE acao = 'LINHA_REPROVADA'").fetchone()
    assert d == {"decisao": "reprovar", "aprovador_id": banco["aprovador"]}
    assert a["n"] == 1


def test_banco_barra_aprovacao_de_promocoes_sobrepostas(banco):
    lote = _enviar(banco)["codigo"]
    _decidir(banco, _linha("P-015", lote), "aprovar")
    with pytest.raises(ErroNegocio, match="Já existe promoção ativa"):
        _decidir(banco, _linha("P-018", lote), "aprovar")
    assert _linha("P-018", lote)["status"] == "pendente"  # nada mudou na linha recusada


def test_reversao_desativa_tudo_e_mantem_registro(banco):
    lote = _enviar(banco)["codigo"]
    _decidir(banco, _linha("P-103", lote), "aprovar_com_correcao")
    assert _promocoes_ativas() == 77
    with conectar() as conn:
        r = reverter_lote(conn, lote, banco["aprovador"], "Planilha enviada por engano")
    assert r["promocoes_desativadas"] == 77
    assert _promocoes_ativas() == 0
    with conectar() as conn:
        assert conn.execute("SELECT count(*) AS n FROM promocoes").fetchone()["n"] == 77  # nada apagado
        status = {x["status"]: x["n"] for x in conn.execute(
            "SELECT status, count(*) AS n FROM linhas_lote GROUP BY status")}
    assert status == {"revertida": 117, "rejeitada": 33}
    with pytest.raises(ErroNegocio, match="já foi revertido"):
        with conectar() as conn:
            reverter_lote(conn, lote, banco["aprovador"], "Tentando de novo")
    with pytest.raises(ErroNegocio, match="revertido"):
        _decidir(banco, _linha("P-004", lote), "reprovar")


def test_reenvio_depois_da_reversao_volta_a_cadastrar(banco):
    lote = _enviar(banco)["codigo"]
    assert _enviar(banco)["resumo"]["cadastrada"] == 0  # tudo duplicado do primeiro
    with conectar() as conn:
        reverter_lote(conn, lote, banco["aprovador"], "Vamos reenviar a planilha corrigida")
    assert _enviar(banco)["resumo"]["cadastrada"] == 76


def test_operador_nao_decide_nem_reverte(banco):
    from fastapi.testclient import TestClient

    from app.main import app
    lote = _enviar(banco)["codigo"]
    linha = _linha("P-004", lote)
    cliente = TestClient(app, follow_redirects=False)
    cliente.post("/login", data={"email": "operador@promocoes.teste", "senha": "senha-de-teste"})
    assert cliente.get("/aprovacoes").status_code == 200  # vê a fila
    r = cliente.post(f"/aprovacoes/{linha['id']}", data={"decisao": "reprovar", "justificativa": "Tentativa do operador"})
    assert r.status_code == 403
    assert cliente.post(f"/lotes/{lote}/reverter", data={"motivo": "Tentativa do operador"}).status_code == 403
    assert _linha("P-004", lote)["status"] == "pendente"
