"""Decisão humana sobre as linhas em revisão.

Regras:
- Só linhas pendentes de lotes não revertidos podem ser decididas, uma única vez.
- Toda decisão exige justificativa (mín. 10 caracteres) e fica registrada com quem e quando.
- "Aprovar com correção" aplica a correção sugerida (datas invertidas, código do produto).
- O banco recusa promoção que se sobreponha a outra ativa; nesse caso a aprovação é
  barrada com a promoção conflitante identificada.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import psycopg

from app.servicos import auditoria
from app.servicos.erros import ErroNegocio
from app.validacao.regras import brl, data_br, desconto_percentual, regra_preco_x_cadastro

DECISOES = {"aprovar", "aprovar_com_correcao", "reprovar"}
MINIMO_JUSTIFICATIVA = 10


def codigos_sugeridos(correcao: dict | None) -> list[str]:
    correcao = correcao or {}
    if correcao.get("candidatos"):
        return list(correcao["candidatos"])
    return [correcao["cod_produto"]] if correcao.get("cod_produto") else []


def tem_correcao(linha: dict) -> bool:
    c = linha.get("correcao_sugerida") or {}
    return bool(c.get("data_inicio") or codigos_sugeridos(c))


def pode_aprovar_como_veio(linha: dict) -> bool:
    return bool(linha["cod_produto"]) and linha["data_fim"] >= linha["data_inicio"]


def analisar_candidatos(linha: dict, produtos: dict) -> list[dict]:
    """Para cada código sugerido, mostra como o preço da linha fica naquele produto."""
    resultado = []
    recomendado_ia = ((linha.get("correcao_sugerida") or {}).get("ia") or {}).get("cod_produto")
    for cod in codigos_sugeridos(linha.get("correcao_sugerida")):
        p = produtos.get(cod)
        if not p:
            continue
        preco = Decimal(linha["preco_promocional"])
        resultado.append({
            "cod_produto": cod,
            "descricao": p["descricao"],
            "preco_atual": p["preco_atual"],
            "custo": p["custo"],
            "desconto": desconto_percentual(preco, p["preco_atual"]),
            "alertas": [m.mensagem for m in regra_preco_x_cadastro(preco, p)],
            "informado": cod == linha["cod_produto"],
            "recomendado_ia": cod == recomendado_ia,
        })
    return resultado


def _valores_finais(linha: dict, decisao: str, cod_escolhido: str | None) -> dict:
    final = {
        "cod_produto": linha["cod_produto"], "cod_filial": linha["cod_filial"],
        "preco_promocional": linha["preco_promocional"],
        "data_inicio": linha["data_inicio"], "data_fim": linha["data_fim"],
    }
    if decisao != "aprovar_com_correcao":
        return final
    if not tem_correcao(linha):
        raise ErroNegocio("Esta linha não tem correção sugerida. Use \"Aprovar como veio\" ou reprove.")
    correcao = linha["correcao_sugerida"] or {}
    if correcao.get("data_inicio"):
        final["data_inicio"] = date.fromisoformat(correcao["data_inicio"])
        final["data_fim"] = date.fromisoformat(correcao["data_fim"])
    sugeridos = codigos_sugeridos(correcao)
    if sugeridos:
        cod = cod_escolhido or (sugeridos[0] if len(sugeridos) == 1 else None)
        if not cod:
            raise ErroNegocio("Escolha qual código de produto vale para esta promoção.")
        if cod not in sugeridos:
            raise ErroNegocio(f"O código {cod} não está entre os sugeridos ({', '.join(sugeridos)}).")
        final["cod_produto"] = cod
    return final


def _validar_final(conn, final: dict) -> None:
    if not final["cod_produto"]:
        raise ErroNegocio("A linha não tem código de produto. Use \"Aprovar com a correção sugerida\".")
    if not conn.execute("SELECT 1 FROM produtos WHERE cod_produto = %s", (final["cod_produto"],)).fetchone():
        raise ErroNegocio(f"O código {final['cod_produto']} não existe no cadastro de produtos.")
    filial = conn.execute("SELECT situacao FROM filiais WHERE cod_filial = %s", (final["cod_filial"],)).fetchone()
    if not filial or filial["situacao"] != "ativa":
        raise ErroNegocio(f"A filial {final['cod_filial']} não existe ou está inativa.")
    if final["data_fim"] < final["data_inicio"]:
        raise ErroNegocio("As datas estão invertidas. Use \"Aprovar com a correção sugerida\".")


def _conflito(conn, final: dict) -> str:
    c = conn.execute(
        """SELECT p.preco_promocional, p.data_inicio, p.data_fim, l.codigo
           FROM promocoes p JOIN lotes l ON l.id = p.lote_id
           WHERE p.ativa AND p.cod_produto = %s AND p.cod_filial = %s
             AND daterange(p.data_inicio, p.data_fim, '[]') && daterange(%s, %s, '[]')
           LIMIT 1""",
        (final["cod_produto"], final["cod_filial"], final["data_inicio"], final["data_fim"]),
    ).fetchone()
    if not c:
        return "Já existe promoção ativa para este produto e filial no mesmo período."
    return (f"Já existe promoção ativa do produto {final['cod_produto']} na filial {final['cod_filial']} "
            f"de {data_br(c['data_inicio'])} a {data_br(c['data_fim'])} por {brl(c['preco_promocional'])} "
            f"(lote {c['codigo']}). Reverta ou reprove uma das duas.")


def decidir(conn, linha_id: int, aprovador_id: int, decisao: str, justificativa: str,
            cod_escolhido: str | None = None) -> dict:
    justificativa = (justificativa or "").strip()
    if decisao not in DECISOES:
        raise ErroNegocio("Escolha uma decisão.")
    if len(justificativa) < MINIMO_JUSTIFICATIVA:
        raise ErroNegocio(f"Escreva uma justificativa com pelo menos {MINIMO_JUSTIFICATIVA} caracteres.")

    # Trava a linha e o lote: impede decisão dupla e decisão durante uma reversão
    linha = conn.execute(
        """SELECT l.*, lo.codigo AS lote_codigo, lo.status AS lote_status
           FROM linhas_lote l JOIN lotes lo ON lo.id = l.lote_id
           WHERE l.id = %s FOR UPDATE OF l, lo""",
        (linha_id,),
    ).fetchone()
    if not linha:
        raise ErroNegocio("Linha não encontrada.")
    if linha["lote_status"] != "processado":
        raise ErroNegocio("O lote desta linha foi revertido; não há mais o que decidir.")
    if linha["status"] != "pendente":
        raise ErroNegocio("Esta linha já foi decidida.")

    final = None
    if decisao == "reprovar":
        novo_status, acao = "reprovada", "LINHA_REPROVADA"
    else:
        final = _valores_finais(linha, decisao, cod_escolhido)
        _validar_final(conn, final)
        try:
            with conn.transaction():  # savepoint: se o banco recusar, só esta inserção é desfeita
                conn.execute(
                    """INSERT INTO promocoes (linha_id, lote_id, cod_produto, cod_filial, preco_promocional,
                                              data_inicio, data_fim, origem)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, 'aprovacao')""",
                    (linha_id, linha["lote_id"], final["cod_produto"], final["cod_filial"],
                     final["preco_promocional"], final["data_inicio"], final["data_fim"]),
                )
        except psycopg.errors.ExclusionViolation:
            raise ErroNegocio(_conflito(conn, final))
        novo_status, acao = "aprovada", "LINHA_APROVADA"

    conn.execute("UPDATE linhas_lote SET status = %s WHERE id = %s", (novo_status, linha_id))
    conn.execute(
        "INSERT INTO decisoes (linha_id, aprovador_id, decisao, justificativa) VALUES (%s, %s, %s, %s)",
        (linha_id, aprovador_id, decisao, justificativa),
    )
    detalhes = {"lote_codigo": linha["lote_codigo"], "numero_linha": linha["numero_linha"],
                "id_linha": linha["id_linha"], "decisao": decisao, "justificativa": justificativa}
    if final:
        detalhes["cadastrado"] = {k: str(v) for k, v in final.items()}
    auditoria.registrar(conn, acao, "linha", linha_id, aprovador_id, detalhes)
    return {"linha_id": linha_id, "status": novo_status, "lote_codigo": linha["lote_codigo"],
            "numero_linha": linha["numero_linha"]}


def contar_pendentes(conn) -> int:
    return conn.execute(
        """SELECT count(*) AS n FROM linhas_lote l JOIN lotes lo ON lo.id = l.lote_id
           WHERE l.status = 'pendente' AND lo.status = 'processado'"""
    ).fetchone()["n"]
