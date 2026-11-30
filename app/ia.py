"""Cliente de IA: um único ponto de saída para o modelo de linguagem.

Garantias:
- Nada acontece se a IA estiver desligada ou sem chave (IA_HABILITADA, IA_API_KEY).
- Teto diário de chamadas (IA_LIMITE_CHAMADAS_POR_DIA), contado na tabela execucoes_ia.
- Modelo de reserva (IA_MODELO_RESERVA) quando o principal está no limite ou fora do ar.
- Toda chamada, com sucesso ou falha, fica registrada: modelo, tokens, tempo e erro.
- A resposta tem de ser JSON; quem chama valida o conteúdo antes de usar.
Quem chama deve tratar IAIndisponivel e seguir sem IA: a aplicação nunca depende dela.
"""
from __future__ import annotations

import json
import time

import httpx

from app import config

PARAMETROS_FIXOS = {
    "temperature": 0.2,          # respostas consistentes
    "reasoning_effort": "low",   # tarefa curta: raciocínio longo só gasta tempo e tokens
    "response_format": {"type": "json_object"},
    "stream": False,
}


class IAIndisponivel(Exception):
    """A IA não pôde ser usada (desligada, limite atingido ou falha). A mensagem é segura para mostrar."""


def habilitada() -> bool:
    return bool(config.IA_HABILITADA and config.IA_API_KEY and config.IA_MODELO)


def chamadas_hoje(conn) -> int:
    return conn.execute(
        """SELECT count(*) AS n FROM execucoes_ia
           WHERE criado_em >= date_trunc('day', now() AT TIME ZONE 'America/Recife') AT TIME ZONE 'America/Recife'"""
    ).fetchone()["n"]


def _registrar(conn, finalidade, modelo, lote_id, linha_id, uso, inicio, sucesso, erro=None) -> None:
    conn.execute(
        """INSERT INTO execucoes_ia (lote_id, linha_id, finalidade, modelo, tokens_entrada, tokens_saida,
                                     latencia_ms, sucesso, erro)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (lote_id, linha_id, finalidade, modelo, uso.get("prompt_tokens"), uso.get("completion_tokens"),
         int((time.monotonic() - inicio) * 1000), sucesso, (erro or "")[:300] or None),
    )


def chamar_json(conn, finalidade: str, instrucoes: str, conteudo: str, *, max_tokens: int = 800,
                lote_id: int | None = None, linha_id: int | None = None) -> dict:
    """Envia instruções + conteúdo ao modelo e devolve a resposta já convertida de JSON."""
    if not habilitada():
        raise IAIndisponivel("A IA está desligada neste ambiente.")
    if chamadas_hoje(conn) >= config.IA_LIMITE_CHAMADAS_POR_DIA:
        raise IAIndisponivel("O limite diário de uso da IA foi atingido. Tente amanhã.")

    modelos = [m for m in (config.IA_MODELO, config.IA_MODELO_RESERVA) if m]
    for modelo in dict.fromkeys(modelos):  # sem repetir, mantendo a ordem
        inicio = time.monotonic()
        uso: dict = {}
        try:
            resposta = httpx.post(
                f"{config.IA_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {config.IA_API_KEY}"},
                json={
                    "model": modelo,
                    "messages": [{"role": "system", "content": instrucoes},
                                 {"role": "user", "content": conteudo}],
                    "max_completion_tokens": max_tokens,
                    **PARAMETROS_FIXOS,
                },
                timeout=config.IA_TIMEOUT_SEGUNDOS,
            )
            if resposta.status_code == 429 or resposta.status_code >= 500:
                _registrar(conn, finalidade, modelo, lote_id, linha_id, uso, inicio, False,
                           f"HTTP {resposta.status_code}")
                continue  # limite ou instabilidade: tenta o modelo de reserva
            resposta.raise_for_status()
            dados = resposta.json()
            uso = dados.get("usage") or {}
            resultado = json.loads(dados["choices"][0]["message"]["content"])
            if not isinstance(resultado, dict):
                raise ValueError("a resposta não é um objeto JSON")
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
            _registrar(conn, finalidade, modelo, lote_id, linha_id, uso, inicio, False, f"{type(e).__name__}: {e}")
            continue
        _registrar(conn, finalidade, modelo, lote_id, linha_id, uso, inicio, True)
        return resultado
    raise IAIndisponivel("A IA não respondeu agora. Os motivos das regras continuam valendo.")
