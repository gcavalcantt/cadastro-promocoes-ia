"""Texto do e-mail de resposta ao remetente da planilha (montado por regra, sem IA).

Os números vêm do banco, e o texto é fixo: um resumo de cadastro não pode errar número,
então aqui regra é melhor e mais barata que IA.
"""
from __future__ import annotations

from app import config
from app.telas import brl, data_br

MAXIMO_LINHAS_LISTADAS = 15


def _linhas(conn, lote_id: int, classificacao: str) -> list[dict]:
    return list(conn.execute(
        """SELECT l.numero_linha, l.id_linha, l.cod_produto, l.cod_filial, l.preco_promocional,
                  l.data_inicio, l.data_fim,
                  (SELECT string_agg(m.mensagem, ' ' ORDER BY m.id) FROM motivos_linha m
                    WHERE m.linha_id = l.id) AS motivos
           FROM linhas_lote l WHERE l.lote_id = %s AND l.classificacao = %s ORDER BY l.numero_linha""",
        (lote_id, classificacao),
    ))


def _formatar(linhas: list[dict]) -> str:
    texto = []
    for l in linhas[:MAXIMO_LINHAS_LISTADAS]:
        ident = f"Linha {l['numero_linha']}" + (f" ({l['id_linha']})" if l["id_linha"] else "")
        dados = f"produto {l['cod_produto'] or 'sem código'}, filial {l['cod_filial'] or 'sem filial'}, " \
                f"{brl(l['preco_promocional'])}, {data_br(l['data_inicio'])} a {data_br(l['data_fim'])}"
        texto.append(f"- {ident}: {dados}. {l['motivos']}")
    if len(linhas) > MAXIMO_LINHAS_LISTADAS:
        texto.append(f"- ... e mais {len(linhas) - MAXIMO_LINHAS_LISTADAS} linhas (veja todas no link abaixo).")
    return "\n".join(texto)


def montar(conn, lote_id: int) -> dict:
    lote = conn.execute("SELECT * FROM lotes WHERE id = %s", (lote_id,)).fetchone()
    rejeitadas = _linhas(conn, lote_id, "rejeitada")
    revisao = _linhas(conn, lote_id, "revisao")
    link = f"{config.URL_PUBLICA}/lotes/{lote['codigo']}"
    partes = [
        "Olá,",
        "",
        f"Recebemos a planilha {lote['arquivo_nome'] or ''} e ela virou o lote {lote['codigo']}.".replace("  ", " "),
        "",
        f"- {lote['total_linhas']} linhas recebidas",
        f"- {lote['qtd_cadastradas']} promoções cadastradas automaticamente",
        f"- {lote['qtd_revisao']} enviadas para aprovação (alguém do time vai decidir)",
        f"- {lote['qtd_rejeitadas']} rejeitadas (precisam ser corrigidas e reenviadas)",
    ]
    for aviso in lote["avisos"] or []:
        partes += ["", f"Atenção: {aviso}"]
    if rejeitadas:
        partes += ["", "Linhas rejeitadas, com o motivo:", _formatar(rejeitadas)]
    if revisao:
        partes += ["", "Linhas que foram para aprovação:", _formatar(revisao)]
    partes += ["", f"Detalhes do lote: {link}", "",
               "Mensagem automática do Cadastro de Promoções. Para corrigir, responda com a planilha ajustada."]
    return {
        "codigo": lote["codigo"], "link": link,
        "assunto": f"Planilha processada: lote {lote['codigo']} "
                   f"({lote['qtd_cadastradas']} cadastradas, {lote['qtd_revisao']} em aprovação, "
                   f"{lote['qtd_rejeitadas']} rejeitadas)",
        "texto": "\n".join(partes),
        "resumo": {"total": lote["total_linhas"], "cadastradas": lote["qtd_cadastradas"],
                   "revisao": lote["qtd_revisao"], "rejeitadas": lote["qtd_rejeitadas"]},
        "aprovacao": {
            "pendentes": lote["qtd_revisao"],
            "link": f"{config.URL_PUBLICA}/aprovacoes?lote={lote['codigo']}",
            "assunto": f"{lote['qtd_revisao']} promoções aguardando aprovação no lote {lote['codigo']}",
            "texto": (f"O lote {lote['codigo']}, recebido por e-mail de {lote['remetente_email']}, "
                      f"tem {lote['qtd_revisao']} casos aguardando aprovação.\n\n"
                      f"Decidir os casos: {config.URL_PUBLICA}/aprovacoes?lote={lote['codigo']}\n\n"
                      + _formatar(revisao)),
        },
    }
