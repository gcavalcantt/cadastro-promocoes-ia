"""Motor de validação: normaliza -> aplica regras -> confere o lote -> classifica.

Não acessa o banco. Recebe os cadastros de referência e as promoções já ativas
como parâmetros, o que permite testar tudo sem banco e reaproveitar o mesmo
motor na tela, no e-mail e nos testes.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.validacao import normalizacao as norm
from app.validacao.regras import (
    REJEICAO,
    REVISAO,
    Motivo,
    brl,
    data_br,
    periodos_se_cruzam,
    regra_datas,
    regra_filial,
    regra_preco,
    regra_preco_x_cadastro,
    regra_produto,
)

CADASTRADA = "cadastrada"
EM_REVISAO = "revisao"
REJEITADA = "rejeitada"


@dataclass
class ResultadoLinha:
    numero_linha: int
    id_linha: str | None
    dados_originais: dict
    cod_produto: str | None = None
    descricao_produto: str | None = None
    cod_filial: str | None = None
    preco_promocional: Decimal | None = None
    data_inicio: date | None = None
    data_fim: date | None = None
    solicitante: str | None = None
    normalizacoes: list[str] = field(default_factory=list)
    motivos: list[Motivo] = field(default_factory=list)
    correcao_sugerida: dict | None = None
    periodo_efetivo: tuple[date, date] | None = None

    @property
    def classificacao(self) -> str:
        severidades = {m.severidade for m in self.motivos}
        if REJEICAO in severidades:
            return REJEITADA
        if REVISAO in severidades:
            return EM_REVISAO
        return CADASTRADA

    def sugerir(self, correcao: dict | None) -> None:
        if correcao:
            self.correcao_sugerida = {**(self.correcao_sugerida or {}), **correcao}


def avaliar_linha(linha: norm.LinhaBruta, produtos: dict, filiais: dict, data_referencia: date) -> ResultadoLinha:
    """Aplica as regras que dependem só da própria linha."""
    c = linha.campos
    codigo = norm.normalizar_codigo(c.get("cod_produto"))
    filial = norm.normalizar_filial(c.get("filial"))
    preco = norm.normalizar_preco(c.get("preco_promocional"))
    inicio = norm.normalizar_data(c.get("data_inicio"))
    fim = norm.normalizar_data(c.get("data_fim"))

    r = ResultadoLinha(
        numero_linha=linha.numero_linha,
        id_linha=norm.normalizar_texto(c.get("id_linha")),
        dados_originais=linha.original,
        cod_produto=codigo.valor,
        descricao_produto=norm.normalizar_texto(c.get("descricao_produto")),
        cod_filial=filial.valor,
        preco_promocional=preco.valor,
        data_inicio=inicio.valor,
        data_fim=fim.valor,
        solicitante=norm.normalizar_texto(c.get("solicitante")),
        normalizacoes=[x.nota for x in (codigo, filial, preco, inicio, fim) if x.nota],
    )

    motivos, sugestao = regra_produto(codigo, r.descricao_produto, produtos)
    r.motivos += motivos
    r.sugerir(sugestao)

    r.motivos += regra_filial(filial, filiais)
    r.motivos += regra_preco(preco)

    motivos, sugestao, periodo = regra_datas(inicio, fim, data_referencia)
    r.motivos += motivos
    r.sugerir(sugestao)
    r.periodo_efetivo = periodo

    if r.cod_produto in produtos and preco.status == "ok" and preco.valor > 0:
        r.motivos += regra_preco_x_cadastro(preco.valor, produtos[r.cod_produto])
    return r


def _conferir_lote(resultados: list[ResultadoLinha]) -> None:
    """Duplicidade e sobreposição entre linhas do próprio lote.

    Só entram linhas que ainda podem virar promoção (não rejeitadas).
    """
    candidatas = [r for r in resultados if r.classificacao != REJEITADA and r.periodo_efetivo and r.cod_produto]

    vistas: dict[tuple, ResultadoLinha] = {}
    for r in candidatas:
        chave = (r.cod_produto, r.cod_filial, r.preco_promocional, r.data_inicio, r.data_fim)
        if chave in vistas:
            r.motivos.append(Motivo("DUPLICADA_NO_LOTE", REJEICAO,
                                    f"Linha idêntica à linha {vistas[chave].numero_linha} da planilha."))
        else:
            vistas[chave] = r

    grupos: dict[tuple, list[ResultadoLinha]] = defaultdict(list)
    for r in candidatas:
        if r.classificacao != REJEITADA:
            grupos[(r.cod_produto, r.cod_filial)].append(r)
    for linhas in grupos.values():
        for i, a in enumerate(linhas):
            for b in linhas[i + 1:]:
                if periodos_se_cruzam(a.periodo_efetivo, b.periodo_efetivo):
                    for x, y in ((a, b), (b, a)):
                        x.motivos.append(Motivo(
                            "SOBREPOSICAO_NO_LOTE", REVISAO,
                            f"Mesmo produto e filial da linha {y.numero_linha}, com períodos que se cruzam "
                            f"(lá: {data_br(y.periodo_efetivo[0])} a {data_br(y.periodo_efetivo[1])} "
                            f"por {brl(y.preco_promocional)}). Só uma das duas pode valer."))


def _conferir_promocoes_ativas(resultados: list[ResultadoLinha], promocoes_ativas: list[dict]) -> None:
    """Duplicidade e sobreposição com promoções cadastradas em lotes anteriores."""
    por_chave: dict[tuple, list[dict]] = defaultdict(list)
    for p in promocoes_ativas:
        por_chave[(p["cod_produto"], p["cod_filial"])].append(p)

    for r in resultados:
        if r.classificacao == REJEITADA or not r.periodo_efetivo:
            continue
        for p in por_chave.get((r.cod_produto, r.cod_filial), []):
            periodo_p = (p["data_inicio"], p["data_fim"])
            if not periodos_se_cruzam(r.periodo_efetivo, periodo_p):
                continue
            origem = f"lote {p['lote_codigo']}" if p.get("lote_codigo") else "um lote anterior"
            identica = (r.preco_promocional == p["preco_promocional"] and r.periodo_efetivo == periodo_p)
            if identica:
                r.motivos.append(Motivo("DUPLICADA_LOTE_ANTERIOR", REJEICAO,
                                        f"Esta promoção já está cadastrada ({origem})."))
            else:
                r.motivos.append(Motivo(
                    "SOBREPOE_PROMOCAO_ATIVA", REVISAO,
                    f"Já existe promoção ativa deste produto nesta filial ({origem}) de "
                    f"{data_br(periodo_p[0])} a {data_br(periodo_p[1])} por {brl(p['preco_promocional'])}."))
            break


def processar_lote(
    linhas: list[norm.LinhaBruta],
    produtos: dict,
    filiais: dict,
    data_referencia: date,
    promocoes_ativas: list[dict] | None = None,
) -> list[ResultadoLinha]:
    """Processa todas as linhas de um lote e devolve o resultado de cada uma.

    produtos: {cod: {"descricao", "categoria", "preco_atual": Decimal, "custo": Decimal}}
    filiais: {cod: {"nome", "situacao"}}
    promocoes_ativas: [{"cod_produto", "cod_filial", "preco_promocional", "data_inicio",
                        "data_fim", "lote_codigo"}]
    """
    resultados = [avaliar_linha(l, produtos, filiais, data_referencia) for l in linhas]
    _conferir_lote(resultados)
    _conferir_promocoes_ativas(resultados, promocoes_ativas or [])
    return resultados


def resumo(resultados: list[ResultadoLinha]) -> dict:
    contagem = {CADASTRADA: 0, EM_REVISAO: 0, REJEITADA: 0}
    for r in resultados:
        contagem[r.classificacao] += 1
    return {"total": len(resultados), **contagem}
