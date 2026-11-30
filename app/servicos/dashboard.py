"""Indicadores do painel. Cada número vem de uma consulta SQL explícita (CONSULTAS),
que a própria tela mostra em "Como cada número é calculado".

Base de tudo: as linhas recebidas (linhas_lote), filtradas por filial, produto,
período de recebimento do lote e, por padrão, sem lotes revertidos.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date

from app import config
from app.validacao import parametros

NOMES_MOTIVO = {
    "PRODUTO_INEXISTENTE": "Produto não cadastrado",
    "CODIGO_E_DESCRICAO_VAZIOS": "Sem código e sem descrição",
    "FILIAL_INEXISTENTE": "Filial não cadastrada",
    "FILIAL_INATIVA": "Filial inativa",
    "FILIAL_VAZIA": "Filial não informada",
    "PRECO_VAZIO": "Preço não informado",
    "PRECO_INVALIDO": "Preço inválido",
    "DATA_VAZIA": "Data não informada",
    "DATA_INVALIDA": "Data inválida",
    "PERIODO_ENCERRADO": "Promoção já encerrada",
    "DUPLICADA_NO_LOTE": "Repetida na planilha",
    "DUPLICADA_LOTE_ANTERIOR": "Já cadastrada antes",
    "CODIGO_VAZIO": "Sem código",
    "DESCRICAO_DIVERGENTE": "Código e descrição divergem",
    "DATAS_INVERTIDAS": "Datas invertidas",
    "DESCONTO_ACIMA_LIMITE": "Desconto acima do limite",
    "DESCONTO_SUSPEITO": "Desconto suspeito",
    "ABAIXO_DO_CUSTO": "Abaixo do custo",
    "PRECO_ACIMA_DO_ATUAL": "Preço acima do atual",
    "DURACAO_LONGA": "Duração longa",
    "SOBREPOSICAO_NO_LOTE": "Sobreposição na planilha",
    "SOBREPOE_PROMOCAO_ATIVA": "Sobrepõe promoção ativa",
    "FORMATO_INTERPRETADO_IA": "Formato interpretado pela IA",
}

BASE = """WITH base AS (
  SELECT l.id, l.classificacao, l.status, l.cod_produto, l.cod_filial,
         lo.id AS lote_id, lo.codigo AS lote_codigo, lo.recebido_em
  FROM linhas_lote l JOIN lotes lo ON lo.id = l.lote_id
  WHERE {filtro}
)
"""

CONSULTAS = {
    "totais": BASE + """SELECT count(*) AS recebidas,
  count(*) FILTER (WHERE classificacao = 'cadastrada') AS cadastradas,
  count(*) FILTER (WHERE classificacao = 'revisao') AS revisao,
  count(*) FILTER (WHERE classificacao = 'rejeitada') AS rejeitadas,
  count(*) FILTER (WHERE status = 'pendente') AS pendentes,
  count(*) FILTER (WHERE status = 'aprovada') AS aprovadas,
  count(*) FILTER (WHERE status = 'reprovada') AS reprovadas,
  (SELECT count(*) FROM promocoes pr JOIN base b ON b.id = pr.linha_id WHERE pr.ativa) AS ativas_erp
FROM base""",
    "motivos": BASE + """SELECT m.codigo, m.severidade, count(DISTINCT m.linha_id) AS linhas
FROM motivos_linha m JOIN base b ON b.id = m.linha_id
GROUP BY m.codigo, m.severidade ORDER BY linhas DESC""",
    "por_filial": BASE + """SELECT b.cod_filial, f.nome, f.situacao, count(*) AS linhas,
  count(*) FILTER (WHERE b.classificacao = 'rejeitada') AS rejeitadas,
  count(*) FILTER (WHERE b.classificacao = 'revisao') AS revisao
FROM base b LEFT JOIN filiais f ON f.cod_filial = b.cod_filial
WHERE b.cod_filial IS NOT NULL
GROUP BY b.cod_filial, f.nome, f.situacao ORDER BY b.cod_filial""",
    "desconto_categoria": BASE + """SELECT p.categoria, count(*) AS promocoes,
  round(avg((1 - pr.preco_promocional / p.preco_atual) * 100), 1) AS desconto_medio
FROM promocoes pr JOIN base b ON b.id = pr.linha_id JOIN produtos p ON p.cod_produto = pr.cod_produto
GROUP BY p.categoria ORDER BY desconto_medio DESC""",
    "por_lote": BASE + """SELECT lote_id, lote_codigo,
  to_char(min(recebido_em) AT TIME ZONE 'America/Recife', 'DD/MM HH24:MI') AS recebido,
  count(*) AS linhas,
  count(*) FILTER (WHERE classificacao = 'cadastrada') AS cadastradas,
  count(*) FILTER (WHERE classificacao = 'revisao') AS revisao,
  count(*) FILTER (WHERE classificacao = 'rejeitada') AS rejeitadas
FROM base GROUP BY lote_id, lote_codigo ORDER BY lote_id""",
    "uso_ia": """SELECT finalidade, count(*) AS chamadas, count(*) FILTER (WHERE sucesso) AS sucesso,
  coalesce(sum(tokens_entrada), 0) + coalesce(sum(tokens_saida), 0) AS tokens,
  count(*) FILTER (WHERE criado_em >= date_trunc('day', now() AT TIME ZONE 'America/Recife')
                   AT TIME ZONE 'America/Recife') AS hoje
FROM execucoes_ia GROUP BY finalidade ORDER BY finalidade""",
}


@dataclass
class Filtros:
    filial: str | None = None
    produto: str | None = None
    de: date | None = None
    ate: date | None = None
    incluir_revertidos: bool = False

    def sql(self) -> tuple[str, dict]:
        """Monta o WHERE com valores sempre passados como parâmetros (nunca colados no SQL)."""
        partes, valores = [], {}
        if not self.incluir_revertidos:
            partes.append("lo.status = 'processado'")
        if self.filial:
            partes.append("l.cod_filial = %(filial)s")
            valores["filial"] = self.filial
        if self.produto:
            partes.append("l.cod_produto = %(produto)s")
            valores["produto"] = self.produto
        if self.de:
            partes.append("(lo.recebido_em AT TIME ZONE 'America/Recife')::date >= %(de)s")
            valores["de"] = self.de
        if self.ate:
            partes.append("(lo.recebido_em AT TIME ZONE 'America/Recife')::date <= %(ate)s")
            valores["ate"] = self.ate
        return (" AND ".join(partes) or "true"), valores


def _consultar(conn, nome: str, filtros: Filtros) -> list[dict]:
    filtro, valores = filtros.sql()
    return list(conn.execute(CONSULTAS[nome].format(filtro=filtro), valores))


def pct(valor) -> str:
    return f"{float(valor):.1f}%".replace(".", ",")


def _taxa(parte: int, total: int) -> float:
    return round(parte * 100 / total, 1) if total else 0.0


def tempo_economizado(totais: dict) -> dict:
    manual = totais["recebidas"] * parametros.MINUTOS_POR_LINHA_MANUAL
    com_solucao = totais["revisao"] * parametros.MINUTOS_POR_REVISAO
    return {"manual_min": manual, "com_solucao_min": com_solucao,
            "economia_min": max(manual - com_solucao, 0),
            "minutos_por_linha": parametros.MINUTOS_POR_LINHA_MANUAL,
            "minutos_por_revisao": parametros.MINUTOS_POR_REVISAO}


def alertas_de_anomalia(lotes: list[dict]) -> list[dict]:
    """Lote com taxa de rejeição acima do limite fixo ou muito acima dos demais."""
    alertas = []
    for lote in lotes:
        taxa = lote["taxa_rejeicao"]
        outros = [x["taxa_rejeicao"] for x in lotes if x["lote_id"] != lote["lote_id"]]
        referencia = None
        if len(outros) >= 2:
            media, desvio = statistics.mean(outros), statistics.pstdev(outros)
            if taxa > media + 2 * desvio and taxa - media >= 10:
                referencia = media
        if taxa > parametros.ALERTA_TAXA_REJEICAO or referencia is not None:
            normal = referencia if referencia is not None else (statistics.mean(outros) if outros else None)
            texto = f"Lote {lote['lote_codigo']} com {pct(taxa)} de linhas rejeitadas"
            texto += (f", acima do limite de {pct(parametros.ALERTA_TAXA_REJEICAO)}"
                      if taxa > parametros.ALERTA_TAXA_REJEICAO else "")
            if normal is not None:
                texto += f" (nos outros lotes, a média é {pct(normal)})"
            alertas.append({"lote_codigo": lote["lote_codigo"], "texto": texto + "."})
    return alertas


def montar(conn, filtros: Filtros) -> dict:
    totais = _consultar(conn, "totais", filtros)[0]
    motivos = _consultar(conn, "motivos", filtros)
    por_filial = _consultar(conn, "por_filial", filtros)
    por_categoria = _consultar(conn, "desconto_categoria", filtros)
    por_lote = _consultar(conn, "por_lote", filtros)
    uso_ia = list(conn.execute(CONSULTAS["uso_ia"]))

    for c in por_categoria:
        c["desconto_medio"] = float(c["desconto_medio"])  # Decimal -> número para o gráfico
    for m in motivos:
        m["nome"] = NOMES_MOTIVO.get(m["codigo"], m["codigo"])
    for f in por_filial:
        f["problemas"] = f["rejeitadas"] + f["revisao"]
        f["taxa_problemas"] = _taxa(f["problemas"], f["linhas"])
    for lote in por_lote:
        lote["taxa_rejeicao"] = _taxa(lote["rejeitadas"], lote["linhas"])

    insights = []
    filiais_ativas = [f for f in por_filial if f["situacao"] == "ativa" and f["linhas"] >= 5]
    if filiais_ativas:
        pior = max(filiais_ativas, key=lambda f: (f["taxa_problemas"], f["problemas"]))
        insights.append(
            f"A filial {pior['cod_filial']} ({pior['nome']}) tem a maior taxa de linhas com problema: "
            f"{pct(pior['taxa_problemas'])} ({pior['problemas']} de {pior['linhas']}).")
    fantasmas = [f for f in por_filial if f["situacao"] is None]
    if fantasmas:
        insights.append(
            f"{sum(f['linhas'] for f in fantasmas)} linhas citam filiais que não existem no cadastro "
            f"({', '.join(f['cod_filial'] for f in fantasmas)}): vale alinhar a lista de filiais com o comercial.")
    if por_categoria:
        topo = por_categoria[0]
        insights.append(f"A categoria {topo['categoria']} tem o maior desconto médio nas promoções cadastradas: "
                        f"{pct(topo['desconto_medio'])}.")

    ia_hoje = sum(x["hoje"] for x in uso_ia)
    alertas = alertas_de_anomalia(por_lote) if not (filtros.filial or filtros.produto) else []
    if ia_hoje >= 0.8 * config.IA_LIMITE_CHAMADAS_POR_DIA:
        alertas.append({"lote_codigo": None, "texto": f"Uso de IA hoje: {ia_hoje} de "
                        f"{config.IA_LIMITE_CHAMADAS_POR_DIA} chamadas permitidas."})
    falhas = sum(x["chamadas"] - x["sucesso"] for x in uso_ia)
    return {
        "totais": totais, "motivos": motivos, "por_filial": por_filial, "por_categoria": por_categoria,
        "por_lote": por_lote, "uso_ia": uso_ia, "ia_hoje": ia_hoje, "ia_falhas": falhas,
        "insights": insights, "alertas": alertas, "tempo": tempo_economizado(totais),
        "taxa_rejeicao": _taxa(totais["rejeitadas"], totais["recebidas"]),
        "limite_alerta": parametros.ALERTA_TAXA_REJEICAO,
    }


def consultas_para_mostrar(filtros: Filtros) -> dict:
    filtro, _ = filtros.sql()
    return {nome: sql.format(filtro=filtro) for nome, sql in CONSULTAS.items()}
