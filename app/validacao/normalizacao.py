"""Leitura do arquivo e limpeza de formatos (regra fixa, sem IA).

Aqui só se interpreta o que veio escrito. Nenhuma decisão de negócio é tomada:
isso fica em regras.py. Cada ajuste feito gera uma nota, que é gravada na linha
para mostrar ao usuário o que foi corrigido automaticamente.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

COLUNAS_OBRIGATORIAS = ("cod_produto", "filial", "preco_promocional", "data_inicio", "data_fim")

# Nomes alternativos de coluna que um lote novo pode trazer
ALIASES_COLUNAS = {
    "codigo_produto": "cod_produto",
    "codigo": "cod_produto",
    "cod_prod": "cod_produto",
    "sku": "cod_produto",
    "cod_filial": "filial",
    "loja": "filial",
    "preco": "preco_promocional",
    "preco_promo": "preco_promocional",
    "valor_promocional": "preco_promocional",
    "inicio": "data_inicio",
    "dt_inicio": "data_inicio",
    "data_de_inicio": "data_inicio",
    "fim": "data_fim",
    "dt_fim": "data_fim",
    "data_de_fim": "data_fim",
    "data_termino": "data_fim",
    "descricao": "descricao_produto",
    "id": "id_linha",
}

# Formatos de data aceitos, na ordem em que são tentados
FORMATOS_DATA = (
    ("%Y-%m-%d", "AAAA-MM-DD"),
    ("%d/%m/%Y", "DD/MM/AAAA"),
    ("%d-%m-%Y", "DD-MM-AAAA"),
    ("%d.%m.%Y", "DD.MM.AAAA"),
    ("%Y/%m/%d", "AAAA/MM/DD"),
    ("%d/%m/%y", "DD/MM/AA"),
)

PRECO_PADRAO = re.compile(r"^\d+(\.\d{1,2})?$")


class ErroArquivo(Exception):
    """Problema no arquivo como um todo (não em uma linha específica)."""


@dataclass
class Campo:
    """Resultado da interpretação de um campo."""

    valor: object = None
    status: str = "ok"  # ok | vazio | invalido
    nota: str | None = None  # descrição do ajuste feito, se houve


@dataclass
class LinhaBruta:
    numero_linha: int  # linha no arquivo (o cabeçalho é a linha 1)
    original: dict  # como veio, com os nomes de coluna originais
    campos: dict  # mesmos valores, com nomes de coluna padronizados


# ---------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------
def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def chave_texto(texto: str | None) -> str:
    """Forma canônica para comparar descrições: sem acento, minúscula, espaços únicos."""
    return " ".join(sem_acento(texto or "").casefold().split())


def _limpo(valor: str | None) -> str:
    return (valor or "").replace("\xa0", " ").strip()


# ---------------------------------------------------------------------
# Arquivo
# ---------------------------------------------------------------------
def padronizar_coluna(nome: str) -> str:
    n = re.sub(r"[^a-z0-9]+", "_", sem_acento(nome).strip().lower()).strip("_")
    return ALIASES_COLUNAS.get(n, n)


def _decodificar(conteudo: bytes) -> tuple[str, str]:
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            return conteudo.decode(codificacao), codificacao
        except UnicodeDecodeError:
            continue
    return conteudo.decode("latin-1"), "latin-1"


def ler_arquivo(conteudo: bytes) -> tuple[list[LinhaBruta], list[str]]:
    """Lê o CSV e devolve as linhas e avisos sobre o arquivo.

    Tolera: BOM, CRLF, separador ; , ou tabulação, nomes de coluna com acento,
    maiúsculas ou sinônimos, e linhas totalmente vazias.
    """
    texto, codificacao = _decodificar(conteudo)
    avisos: list[str] = []
    if codificacao != "utf-8-sig":
        avisos.append(f"Arquivo não estava em UTF-8; lido como {codificacao}.")

    primeira = texto.lstrip("\r\n").split("\n", 1)[0]
    if not primeira.strip():
        raise ErroArquivo("O arquivo está vazio.")
    separador = max((";", ",", "\t"), key=primeira.count)
    if primeira.count(separador) == 0:
        raise ErroArquivo("Não foi possível identificar o separador das colunas (; , ou tabulação).")
    if separador != ";":
        avisos.append(f"Separador de colunas identificado: {separador!r} (o padrão é ';').")

    leitor = csv.reader(io.StringIO(texto.lstrip("\r\n"), newline=""), delimiter=separador)
    cabecalho = next(leitor)
    colunas = [padronizar_coluna(c) for c in cabecalho]

    faltando = [c for c in COLUNAS_OBRIGATORIAS if c not in colunas]
    if faltando:
        raise ErroArquivo(
            "Colunas obrigatórias não encontradas: " + ", ".join(faltando)
            + ". Colunas recebidas: " + ", ".join(cabecalho)
        )

    linhas: list[LinhaBruta] = []
    for valores in leitor:
        if not any(v.strip() for v in valores):
            continue
        valores = valores + [""] * (len(cabecalho) - len(valores))
        original = {cabecalho[i]: valores[i] for i in range(len(cabecalho))}
        campos: dict[str, str] = {}
        for i, coluna in enumerate(colunas):
            campos.setdefault(coluna, valores[i])  # se a coluna repetir, vale a primeira
        linhas.append(LinhaBruta(numero_linha=leitor.line_num, original=original, campos=campos))

    if not linhas:
        raise ErroArquivo("O arquivo não tem nenhuma linha de promoção.")
    return linhas, avisos


# ---------------------------------------------------------------------
# Campos
# ---------------------------------------------------------------------
def normalizar_codigo(bruto: str | None) -> Campo:
    valor = _limpo(bruto)
    if not valor:
        return Campo(None, "vazio")
    novo = valor
    if re.fullmatch(r"\d+\.0+", novo):  # "1001.0" vindo de planilha
        novo = novo.split(".")[0]
    nota = f"código ajustado de '{bruto}' para '{novo}'" if novo != bruto else None
    return Campo(novo, "ok", nota)


def normalizar_filial(bruto: str | None) -> Campo:
    valor = _limpo(bruto)
    if not valor:
        return Campo(None, "vazio")
    novo = valor.upper()
    nota = f"filial ajustada de '{bruto}' para '{novo}'" if novo != bruto else None
    return Campo(novo, "ok", nota)


def normalizar_preco(bruto: str | None) -> Campo:
    """Aceita 12.90, 12,90, R$ 12,90, 1.234,56 e 1,234.56."""
    valor = _limpo(bruto)
    if not valor:
        return Campo(None, "vazio")
    s = re.sub(r"(?i)r\$", "", valor).replace(" ", "")
    if "," in s and "." in s:
        # o último separador que aparece é o decimal
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if s.count(",") > 1:
            return Campo(None, "invalido")
        s = s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        numero = Decimal(s)
    except InvalidOperation:
        return Campo(None, "invalido")
    if not numero.is_finite():
        return Campo(None, "invalido")
    numero = numero.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    nota = None if PRECO_PADRAO.match(valor) else f"preço '{valor}' interpretado como {numero}"
    return Campo(numero, "ok", nota)


def normalizar_data(bruto: str | None) -> Campo:
    valor = _limpo(bruto)
    if not valor:
        return Campo(None, "vazio")
    texto = valor.split("T")[0].split(" ")[0]  # descarta hora, se vier
    for formato, nome in FORMATOS_DATA:
        try:
            convertida = datetime.strptime(texto, formato).date()
        except ValueError:
            continue
        nota = None
        if formato != "%Y-%m-%d" or texto != valor:
            nota = f"data '{valor}' lida como {convertida.isoformat()} (formato {nome})"
        return Campo(convertida, "ok", nota)
    return Campo(None, "invalido")


def normalizar_texto(bruto: str | None) -> str | None:
    valor = " ".join(_limpo(bruto).split())
    return valor or None

