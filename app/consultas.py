"""Consultas de leitura usadas por mais de uma tela."""
from __future__ import annotations

SQL_LINHAS = """
SELECT l.*, lo.codigo AS lote_codigo, p.descricao AS descricao_cadastro,
       m.motivos, d.decisao, d.justificativa, d.decidido_por, d.decidido_em
FROM linhas_lote l
JOIN lotes lo ON lo.id = l.lote_id
LEFT JOIN produtos p ON p.cod_produto = l.cod_produto
LEFT JOIN LATERAL (
    SELECT coalesce(json_agg(json_build_object(
               'codigo', mo.codigo, 'severidade', mo.severidade,
               'mensagem', mo.mensagem, 'explicacao_ia', mo.explicacao_ia) ORDER BY mo.id), '[]') AS motivos
    FROM motivos_linha mo WHERE mo.linha_id = l.id
) m ON true
LEFT JOIN LATERAL (
    SELECT de.decisao, de.justificativa, u.nome AS decidido_por,
           to_char(de.decidido_em AT TIME ZONE 'America/Recife', 'DD/MM/YYYY HH24:MI') AS decidido_em
    FROM decisoes de JOIN usuarios u ON u.id = de.aprovador_id
    WHERE de.linha_id = l.id ORDER BY de.id DESC LIMIT 1
) d ON true
WHERE {filtro}
ORDER BY lo.id, l.numero_linha
"""


def linhas(conn, filtro: str, parametros: tuple) -> list[dict]:
    """filtro é SQL fixo escrito no código (nunca texto do usuário); valores vão em parametros."""
    return list(conn.execute(SQL_LINHAS.format(filtro=filtro), parametros))


def historico_lote(conn, lote_id: int) -> list[dict]:
    return list(conn.execute(
        """SELECT a.acao, a.detalhes, coalesce(u.nome, 'Sistema') AS usuario,
                  to_char(a.ocorrido_em AT TIME ZONE 'America/Recife', 'DD/MM/YYYY HH24:MI') AS quando
           FROM auditoria a LEFT JOIN usuarios u ON u.id = a.usuario_id
           WHERE (a.entidade = 'lote' AND a.entidade_id = %s)
              OR (a.entidade = 'linha' AND a.entidade_id IN (SELECT id FROM linhas_lote WHERE lote_id = %s))
           ORDER BY a.id""",
        (lote_id, lote_id),
    ))
