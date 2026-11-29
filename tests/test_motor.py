"""Motor de validação: lote de referência, regras entre linhas e parâmetros."""
from collections import Counter
from datetime import date
from decimal import Decimal

from app.validacao import parametros
from app.validacao.motor import processar_lote, resumo
from app.validacao.normalizacao import ler_arquivo
from tests.conftest import DATA_REFERENCIA

CABECALHO = "id_linha;cod_produto;descricao_produto;filial;preco_promocional;data_inicio;data_fim\n"


def processar_texto(linhas_csv: str, produtos, filiais, ativas=None):
    linhas, _ = ler_arquivo((CABECALHO + linhas_csv).encode("utf-8"))
    return processar_lote(linhas, produtos, filiais, DATA_REFERENCIA, ativas)


def test_lote_de_referencia_76_41_33(arquivo_referencia, produtos, filiais):
    linhas, _ = ler_arquivo(arquivo_referencia)
    r = resumo(processar_lote(linhas, produtos, filiais, DATA_REFERENCIA))
    assert r == {"total": 150, "cadastrada": 76, "revisao": 41, "rejeitada": 33}


def test_lote_de_referencia_motivos(arquivo_referencia, produtos, filiais):
    linhas, _ = ler_arquivo(arquivo_referencia)
    resultados = processar_lote(linhas, produtos, filiais, DATA_REFERENCIA)
    motivos = Counter(m.codigo for r in resultados for m in r.motivos)
    assert motivos["PRODUTO_INEXISTENTE"] == 8
    assert motivos["DUPLICADA_NO_LOTE"] == 5
    assert motivos["SOBREPOSICAO_NO_LOTE"] == 12
    assert motivos["DATAS_INVERTIDAS"] == 6
    por_id = {r.id_linha: r for r in resultados}
    assert por_id["P-103"].correcao_sugerida["cod_produto"] == "1058"   # Torrada 160g
    assert por_id["P-031"].correcao_sugerida["candidatos"] == ["1012", "1006"]


def test_duplicada_no_lote_rejeita_so_a_segunda(produtos, filiais):
    r = processar_texto(
        "A;1023;Sabao em Po 1kg;F03;17.61;2026-12-03;2026-12-18\n"
        "B;1023;Sabao em Po 1kg;F03;17.61;2026-12-03;2026-12-18\n", produtos, filiais)
    assert [x.classificacao for x in r] == ["cadastrada", "rejeitada"]
    assert r[1].motivos[0].codigo == "DUPLICADA_NO_LOTE"


def test_sobreposicao_no_lote_manda_as_duas_para_revisao(produtos, filiais):
    r = processar_texto(
        "A;1002;Feijao Carioca 1kg;F03;5.81;2026-12-06;2026-12-15\n"
        "B;1002;Feijao Carioca 1kg;F03;5.73;2026-12-07;2026-12-22\n", produtos, filiais)
    assert [x.classificacao for x in r] == ["revisao", "revisao"]


def test_periodos_que_so_encostam_nao_se_sobrepoem(produtos, filiais):
    r = processar_texto(
        "A;1002;Feijao Carioca 1kg;F03;5.81;2026-12-01;2026-12-10\n"
        "B;1002;Feijao Carioca 1kg;F03;5.73;2026-12-11;2026-12-20\n", produtos, filiais)
    assert [x.classificacao for x in r] == ["cadastrada", "cadastrada"]


def test_linha_rejeitada_nao_gera_sobreposicao(produtos, filiais):
    r = processar_texto(
        "A;1002;Feijao Carioca 1kg;F03;5.81;2026-12-06;2026-12-15\n"
        "B;1002;Feijao Carioca 1kg;F03;;2026-12-07;2026-12-22\n", produtos, filiais)
    assert [x.classificacao for x in r] == ["cadastrada", "rejeitada"]


def test_datas_invertidas_que_continuam_no_passado_sao_rejeitadas(produtos, filiais):
    r = processar_texto("A;1006;Farinha de Trigo 1kg;F03;6.64;2026-11-20;2026-11-10\n", produtos, filiais)
    assert r[0].classificacao == "rejeitada"
    assert r[0].motivos[0].codigo == "PERIODO_ENCERRADO"


def test_promocao_ativa_desativada_nao_conta(produtos, filiais):
    # o motor só recebe promoções ativas: depois de reverter um lote, a mesma linha volta a ser aceita
    r = processar_texto("A;1001;Arroz Tipo 1 5kg;F01;16.32;2026-12-11;2026-12-17\n", produtos, filiais, ativas=[])
    assert r[0].classificacao == "cadastrada"


def test_mudar_limite_de_desconto_muda_o_resultado(produtos, filiais, monkeypatch):
    # Arroz 1001: de R$ 20,02 para R$ 15,50 = 22,6% de desconto
    linha = "A;1001;Arroz Tipo 1 5kg;F02;15.50;2026-12-05;2026-12-20\n"
    assert processar_texto(linha, produtos, filiais)[0].classificacao == "cadastrada"
    monkeypatch.setattr(parametros, "DESCONTO_MAX_AUTOMATICO", 20.0)
    r = processar_texto(linha, produtos, filiais)[0]
    assert r.classificacao == "revisao"
    assert r.motivos[0].codigo == "DESCONTO_ACIMA_LIMITE"


def test_varios_motivos_status_e_o_mais_grave(produtos, filiais):
    # filial inativa (rejeição) + abaixo do custo (revisão) => rejeitada, com os dois motivos
    r = processar_texto("A;1045;Manteiga 200g;F07;29.30;2026-12-04;2026-12-31\n", produtos, filiais)[0]
    assert r.classificacao == "rejeitada"
    assert {m.codigo for m in r.motivos} == {"FILIAL_INATIVA", "ABAIXO_DO_CUSTO"}


def test_valores_normalizados_ficam_no_resultado(produtos, filiais):
    r = processar_texto("A; 1010 ;Sal Refinado 1kg;f02;R$ 27,73;09/12/2026;01/01/2027\n", produtos, filiais)[0]
    assert (r.cod_produto, r.cod_filial, r.preco_promocional) == ("1010", "F02", Decimal("27.73"))
    assert (r.data_inicio, r.data_fim) == (date(2026, 12, 9), date(2027, 1, 1))
    assert len(r.normalizacoes) == 5
