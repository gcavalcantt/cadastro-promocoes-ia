"""Envio de planilhas, histórico de lotes e detalhe de um lote."""
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.auth import usuario_atual
from app.db import conectar
from app.servicos.lotes import registrar_lote
from app.telas import NOMES_LISTA, templates
from app.validacao.normalizacao import ErroArquivo

router = APIRouter()

TAMANHO_MAXIMO = 2 * 1024 * 1024  # 2 MB: uma planilha semanal tem poucos KB


def _historico(conn) -> list[dict]:
    return list(conn.execute(
        """SELECT l.codigo, l.origem, l.arquivo_nome, l.status, l.total_linhas,
                  l.qtd_cadastradas, l.qtd_revisao, l.qtd_rejeitadas,
                  to_char(l.recebido_em AT TIME ZONE 'America/Recife', 'DD/MM/YYYY HH24:MI') AS recebido,
                  coalesce(u.nome, l.remetente_email) AS enviado_por
           FROM lotes l LEFT JOIN usuarios u ON u.id = l.enviado_por
           ORDER BY l.id DESC LIMIT 50"""
    ))


def _tela_lotes(request: Request, usuario: dict, erro: str | None = None, status_code: int = 200):
    with conectar() as conn:
        lotes = _historico(conn)
    return templates.TemplateResponse(
        request, "lotes.html", {"usuario": usuario, "lotes": lotes, "erro": erro}, status_code=status_code)


@router.get("/lotes")
def listar_lotes(request: Request, usuario: dict = Depends(usuario_atual)):
    return _tela_lotes(request, usuario)


@router.post("/lotes")
async def enviar_lote(request: Request, arquivo: UploadFile = File(...), usuario: dict = Depends(usuario_atual)):
    conteudo = await arquivo.read(TAMANHO_MAXIMO + 1)
    if not conteudo:
        return _tela_lotes(request, usuario, "O arquivo enviado está vazio.", 400)
    if len(conteudo) > TAMANHO_MAXIMO:
        return _tela_lotes(request, usuario, "O arquivo passa de 2 MB. Envie só a planilha de promoções em CSV.", 400)
    try:
        with conectar() as conn:
            resultado = registrar_lote(conn, conteudo, arquivo.filename, usuario_id=usuario["id"])
    except ErroArquivo as e:
        return _tela_lotes(request, usuario, f"Não foi possível ler o arquivo. {e}", 400)
    return RedirectResponse(f"/lotes/{resultado['codigo']}", status_code=303)


@router.get("/lotes/{codigo}")
def ver_lote(request: Request, codigo: str, lista: str = "revisao", usuario: dict = Depends(usuario_atual)):
    if lista not in NOMES_LISTA:
        lista = "revisao"
    with conectar() as conn:
        lote = conn.execute(
            """SELECT l.*, coalesce(u.nome, l.remetente_email) AS enviado_por_nome,
                      to_char(l.recebido_em AT TIME ZONE 'America/Recife', 'DD/MM/YYYY "às" HH24:MI') AS recebido
               FROM lotes l LEFT JOIN usuarios u ON u.id = l.enviado_por WHERE l.codigo = %s""",
            (codigo,),
        ).fetchone()
        if not lote:
            raise HTTPException(404, "Lote não encontrado")
        linhas = list(conn.execute(
            """SELECT l.*, p.descricao AS descricao_cadastro,
                      coalesce(json_agg(json_build_object('codigo', m.codigo, 'severidade', m.severidade,
                                                          'mensagem', m.mensagem, 'explicacao_ia', m.explicacao_ia)
                               ORDER BY m.id) FILTER (WHERE m.id IS NOT NULL), '[]') AS motivos
               FROM linhas_lote l
               LEFT JOIN motivos_linha m ON m.linha_id = l.id
               LEFT JOIN produtos p ON p.cod_produto = l.cod_produto
               WHERE l.lote_id = %s AND l.classificacao = %s
               GROUP BY l.id, p.descricao
               ORDER BY l.numero_linha""",
            (lote["id"], lista),
        ))
        com_ajustes = conn.execute(
            "SELECT count(*) AS n FROM linhas_lote WHERE lote_id = %s AND jsonb_array_length(normalizacoes) > 0",
            (lote["id"],),
        ).fetchone()["n"]
    return templates.TemplateResponse(request, "lote.html", {
        "usuario": usuario, "lote": lote, "linhas": linhas, "lista": lista, "com_ajustes": com_ajustes})
