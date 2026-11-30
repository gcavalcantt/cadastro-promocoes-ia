"""Registro de um lote: lê o arquivo, valida com o motor e grava tudo no banco.

O mesmo serviço atende o envio pela tela e pelo e-mail. Tudo acontece numa única
transação (a da conexão recebida): se algo falhar, nada fica gravado pela metade.
"""
from __future__ import annotations

import hashlib

from psycopg.types.json import Jsonb

from app import config
from app.servicos import auditoria
from app.servicos.erros import ErroNegocio
from app.validacao.motor import CADASTRADA, EM_REVISAO, processar_lote, resumo
from app.validacao.normalizacao import ler_arquivo
from app.validacao.referencia import carregar_do_banco

# Trava para dois lotes não serem processados ao mesmo tempo: sem ela, dois envios
# simultâneos poderiam não enxergar as promoções um do outro.
TRAVA_PROCESSAMENTO = 20261130

STATUS_INICIAL = {CADASTRADA: "cadastrada", EM_REVISAO: "pendente"}


def registrar_lote(conn, conteudo: bytes, arquivo_nome: str | None, *, usuario_id: int | None = None,
                   remetente_email: str | None = None, origem: str = "web") -> dict:
    """Processa o arquivo e grava o lote. Lança ErroArquivo se o arquivo for ilegível."""
    linhas, avisos = ler_arquivo(conteudo)
    arquivo_hash = hashlib.sha256(conteudo).hexdigest()
    data_referencia = config.data_referencia()

    conn.execute("SELECT pg_advisory_xact_lock(%s)", (TRAVA_PROCESSAMENTO,))

    repetido = conn.execute(
        "SELECT codigo FROM lotes WHERE arquivo_hash = %s AND status = 'processado' ORDER BY id DESC LIMIT 1",
        (arquivo_hash,),
    ).fetchone()
    if repetido:
        avisos.append(f"Este mesmo arquivo já foi enviado no lote {repetido['codigo']}.")

    produtos, filiais, ativas = carregar_do_banco(conn)
    resultados = processar_lote(linhas, produtos, filiais, data_referencia, ativas)
    totais = resumo(resultados)

    lote_id = conn.execute(
        """INSERT INTO lotes (codigo, origem, arquivo_nome, arquivo_hash, enviado_por, remetente_email,
                              data_referencia, total_linhas, qtd_cadastradas, qtd_revisao, qtd_rejeitadas, avisos)
           VALUES ('provisorio-' || md5(random()::text), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           RETURNING id""",
        (origem, arquivo_nome, arquivo_hash, usuario_id, remetente_email, data_referencia,
         totais["total"], totais["cadastrada"], totais["revisao"], totais["rejeitada"], Jsonb(avisos)),
    ).fetchone()["id"]
    codigo = conn.execute(
        """UPDATE lotes
           SET codigo = 'L-' || to_char(recebido_em AT TIME ZONE 'America/Recife', 'YYYYMMDD')
                        || '-' || lpad(id::text, 4, '0')
           WHERE id = %s RETURNING codigo""",
        (lote_id,),
    ).fetchone()["codigo"]

    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO linhas_lote (lote_id, id_linha, numero_linha, dados_originais, cod_produto,
                   cod_filial, preco_promocional, data_inicio, data_fim, solicitante, normalizacoes,
                   correcao_sugerida, classificacao, status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id""",
            [(lote_id, r.id_linha, r.numero_linha, Jsonb(r.dados_originais), r.cod_produto, r.cod_filial,
              r.preco_promocional, r.data_inicio, r.data_fim, r.solicitante, Jsonb(r.normalizacoes),
              Jsonb(r.correcao_sugerida) if r.correcao_sugerida else None,
              r.classificacao, STATUS_INICIAL.get(r.classificacao, "rejeitada"))
             for r in resultados],
            returning=True,
        )
        ids = []
        while True:
            ids.append(cur.fetchone()["id"])
            if not cur.nextset():
                break

        motivos = [(linha_id, m.codigo, m.severidade, m.mensagem)
                   for linha_id, r in zip(ids, resultados) for m in r.motivos]
        if motivos:
            cur.executemany(
                "INSERT INTO motivos_linha (linha_id, codigo, severidade, mensagem) VALUES (%s, %s, %s, %s)",
                motivos,
            )

        promocoes = [(linha_id, lote_id, r.cod_produto, r.cod_filial, r.preco_promocional,
                      r.data_inicio, r.data_fim)
                     for linha_id, r in zip(ids, resultados) if r.classificacao == CADASTRADA]
        if promocoes:
            cur.executemany(
                """INSERT INTO promocoes (linha_id, lote_id, cod_produto, cod_filial, preco_promocional,
                                          data_inicio, data_fim, origem)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 'automatica')""",
                promocoes,
            )

    auditoria.registrar(conn, "LOTE_ENVIADO", "lote", lote_id, usuario_id,
                        {"codigo": codigo, "origem": origem, "arquivo": arquivo_nome,
                         "remetente_email": remetente_email, **totais})
    return {"lote_id": lote_id, "codigo": codigo, "resumo": totais, "avisos": avisos}


def reverter_lote(conn, codigo: str, usuario_id: int, motivo: str) -> dict:
    """Desfaz um lote inteiro sem apagar nada.

    - Promoções ativas do lote são desativadas (somem do "ERP", mas ficam registradas).
    - Linhas cadastradas, aprovadas e pendentes passam a "revertida".
    - Linhas rejeitadas e reprovadas ficam como estão (nunca viraram promoção).
    """
    motivo = (motivo or "").strip()
    if len(motivo) < 10:
        raise ErroNegocio("Explique o motivo da reversão com pelo menos 10 caracteres.")

    lote = conn.execute("SELECT id, status FROM lotes WHERE codigo = %s FOR UPDATE", (codigo,)).fetchone()
    if not lote:
        raise ErroNegocio("Lote não encontrado.")
    if lote["status"] == "revertido":
        raise ErroNegocio("Este lote já foi revertido.")

    desativadas = conn.execute(
        """UPDATE promocoes SET ativa = false, desativada_em = now(), desativada_por = %s
           WHERE lote_id = %s AND ativa RETURNING id""",
        (usuario_id, lote["id"]),
    ).rowcount
    linhas = conn.execute(
        """UPDATE linhas_lote SET status = 'revertida'
           WHERE lote_id = %s AND status IN ('cadastrada', 'aprovada', 'pendente')""",
        (lote["id"],),
    ).rowcount
    conn.execute(
        """UPDATE lotes SET status = 'revertido', revertido_por = %s, revertido_em = now(),
                            motivo_reversao = %s
           WHERE id = %s""",
        (usuario_id, motivo, lote["id"]),
    )
    auditoria.registrar(conn, "LOTE_REVERTIDO", "lote", lote["id"], usuario_id,
                        {"codigo": codigo, "motivo": motivo, "promocoes_desativadas": desativadas,
                         "linhas_revertidas": linhas})
    return {"codigo": codigo, "promocoes_desativadas": desativadas, "linhas_revertidas": linhas}
