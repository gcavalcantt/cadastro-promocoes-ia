"""Regras de negócio por linha.

Princípio:
- REJEIÇÃO: dado impossível de cadastrar e sem correção plausível.
- REVISÃO: dado válido mas arriscado, ambíguo, ou com correção sugerida que
  precisa de aval humano.

Cada função recebe valores já normalizados e devolve uma lista de Motivo.
Os limites (desconto, duração...) vêm de parametros.py, lidos na hora da chamada.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.validacao import parametros
from app.validacao.normalizacao import Campo, chave_texto

REJEICAO = "rejeicao"
REVISAO = "revisao"


@dataclass(frozen=True)
class Motivo:
    codigo: str
    severidade: str  # rejeicao | revisao
    mensagem: str  # texto determinístico, em linguagem simples


def brl(valor: Decimal) -> str:
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(valor: float) -> str:
    return f"{valor:.1f}%".replace(".", ",")


def data_br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def desconto_percentual(preco: Decimal, preco_atual: Decimal) -> float:
    return float((1 - preco / preco_atual) * 100)


# ---------------------------------------------------------------------
# Produto
# ---------------------------------------------------------------------
def regra_produto(
    codigo: Campo, descricao: str | None, produtos: dict
) -> tuple[list[Motivo], dict | None]:
    """Valida o código e confere a descrição. Devolve (motivos, sugestão de correção)."""
    motivos: list[Motivo] = []
    sugestao = None
    por_descricao = _produto_pela_descricao(descricao, produtos)

    if codigo.status == "vazio":
        if not descricao:
            motivos.append(Motivo("CODIGO_E_DESCRICAO_VAZIOS", REJEICAO,
                                  "A linha não tem código nem descrição do produto."))
        else:
            motivos.append(Motivo("CODIGO_VAZIO", REVISAO,
                                  f"A linha não tem código de produto; veio só a descrição '{descricao}'."))
            if por_descricao:
                sugestao = {"cod_produto": por_descricao, "fonte": "descricao_identica"}
        return motivos, sugestao

    cod = codigo.valor
    if cod not in produtos:
        motivos.append(Motivo("PRODUTO_INEXISTENTE", REJEICAO,
                              f"O código {cod} não existe no cadastro de produtos."))
        return motivos, None

    cadastrada = produtos[cod]["descricao"]
    if descricao and chave_texto(descricao) != chave_texto(cadastrada):
        texto = (f"O código {cod} é '{cadastrada}' no cadastro, mas a planilha diz '{descricao}'.")
        candidatos = [cod]
        if por_descricao and por_descricao != cod:
            texto += f" A descrição corresponde ao código {por_descricao}."
            candidatos.append(por_descricao)
        motivos.append(Motivo("DESCRICAO_DIVERGENTE", REVISAO, texto))
        sugestao = {"candidatos": candidatos}
    return motivos, sugestao


def _produto_pela_descricao(descricao: str | None, produtos: dict) -> str | None:
    """Código do produto cuja descrição é idêntica (ignorando acento e caixa)."""
    if not descricao:
        return None
    alvo = chave_texto(descricao)
    achados = [c for c, p in produtos.items() if chave_texto(p["descricao"]) == alvo]
    return achados[0] if len(achados) == 1 else None


# ---------------------------------------------------------------------
# Filial
# ---------------------------------------------------------------------
def regra_filial(filial: Campo, filiais: dict) -> list[Motivo]:
    if filial.status == "vazio":
        return [Motivo("FILIAL_VAZIA", REJEICAO, "A linha não informa a filial.")]
    cod = filial.valor
    if cod not in filiais:
        return [Motivo("FILIAL_INEXISTENTE", REJEICAO, f"A filial {cod} não existe no cadastro.")]
    if filiais[cod]["situacao"] != "ativa":
        return [Motivo("FILIAL_INATIVA", REJEICAO,
                       f"A filial {cod} ({filiais[cod]['nome']}) está inativa.")]
    return []


# ---------------------------------------------------------------------
# Preço
# ---------------------------------------------------------------------
def regra_preco(preco: Campo) -> list[Motivo]:
    if preco.status == "vazio":
        return [Motivo("PRECO_VAZIO", REJEICAO, "A linha não informa o preço promocional.")]
    if preco.status == "invalido":
        return [Motivo("PRECO_INVALIDO", REJEICAO, "O preço promocional não é um número válido.")]
    if preco.valor <= 0:
        return [Motivo("PRECO_INVALIDO", REJEICAO,
                       f"O preço promocional ({preco.valor}) precisa ser maior que zero.")]
    return []


def regra_preco_x_cadastro(preco: Decimal, produto: dict) -> list[Motivo]:
    """Compara o preço promocional com o preço atual e o custo do produto."""
    motivos: list[Motivo] = []
    atual, custo = produto["preco_atual"], produto["custo"]

    if preco > atual:
        motivos.append(Motivo("PRECO_ACIMA_DO_ATUAL", REVISAO,
                              f"O preço promocional ({brl(preco)}) é maior que o preço atual "
                              f"({brl(atual)}): não seria uma promoção."))
        return motivos

    if preco < custo and not parametros.PERMITIR_ABAIXO_DO_CUSTO_AUTOMATICO:
        motivos.append(Motivo("ABAIXO_DO_CUSTO", REVISAO,
                              f"O preço promocional ({brl(preco)}) fica abaixo do custo "
                              f"({brl(custo)}): a venda daria prejuízo."))

    desconto = desconto_percentual(preco, atual)
    if desconto > parametros.DESCONTO_SUSPEITO:
        motivos.append(Motivo("DESCONTO_SUSPEITO", REVISAO,
                              f"Desconto de {pct(desconto)} (de {brl(atual)} para {brl(preco)}), "
                              f"acima de {pct(parametros.DESCONTO_SUSPEITO)}: provável erro de digitação."))
    elif desconto > parametros.DESCONTO_MAX_AUTOMATICO:
        motivos.append(Motivo("DESCONTO_ACIMA_LIMITE", REVISAO,
                              f"Desconto de {pct(desconto)} passa do limite de "
                              f"{pct(parametros.DESCONTO_MAX_AUTOMATICO)} para cadastro automático."))
    return motivos


# ---------------------------------------------------------------------
# Datas
# ---------------------------------------------------------------------
def regra_datas(
    inicio: Campo, fim: Campo, data_referencia: date
) -> tuple[list[Motivo], dict | None, tuple[date, date] | None]:
    """Devolve (motivos, sugestão de correção, período efetivo).

    O período efetivo é o que seria cadastrado: igual ao informado ou, se as
    datas vieram invertidas, o período corrigido (sujeito à aprovação).
    """
    motivos: list[Motivo] = []
    for nome, campo in (("início", inicio), ("fim", fim)):
        if campo.status == "vazio":
            motivos.append(Motivo("DATA_VAZIA", REJEICAO, f"A data de {nome} não foi informada."))
        elif campo.status == "invalido":
            motivos.append(Motivo("DATA_INVALIDA", REJEICAO, f"A data de {nome} não é uma data válida."))
    if motivos:
        return motivos, None, None

    ini, fi = inicio.valor, fim.valor
    sugestao = None
    if fi < ini:
        ini, fi = fi, ini  # período que faria sentido
        if fi >= data_referencia:
            motivos.append(Motivo("DATAS_INVERTIDAS", REVISAO,
                                  f"A data de fim ({data_br(fim.valor)}) é anterior à de início "
                                  f"({data_br(inicio.valor)}). Invertendo, a promoção iria de "
                                  f"{data_br(ini)} a {data_br(fi)} ({(fi - ini).days} dias)."))
            sugestao = {"data_inicio": ini.isoformat(), "data_fim": fi.isoformat()}

    if fi < data_referencia:
        motivos.append(Motivo("PERIODO_ENCERRADO", REJEICAO,
                              f"A promoção terminaria em {data_br(fi)}, antes do recebimento "
                              f"da planilha ({data_br(data_referencia)})."))
        return motivos, None, None

    duracao = (fi - ini).days
    if duracao > parametros.DURACAO_MAX_DIAS:
        motivos.append(Motivo("DURACAO_LONGA", REVISAO,
                              f"A promoção duraria {duracao} dias, acima do limite de "
                              f"{parametros.DURACAO_MAX_DIAS} dias. Confira se o ano ou o mês estão certos."))
    return motivos, sugestao, (ini, fi)


def periodos_se_cruzam(a: tuple[date, date], b: tuple[date, date]) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]