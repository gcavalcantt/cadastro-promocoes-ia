"""Faz UMA chamada real à IA para conferir chave, modelo e parâmetros.

Uso: python -m scripts.testar_ia
Usa o .env (IA_* e DATABASE_URL). A chamada fica registrada em execucoes_ia.
"""
from app import config, ia
from app.db import conectar
from app.servicos.assistente import INSTRUCOES_EXPLICACAO

EXEMPLO = """Produto: Papel Higienico 12un (código 1034)
Filial: F05
Preço promocional: 1.71
Período: 2026-12-11 a 2026-12-28
Preço atual: 16.01; custo: 11.49; desconto: 89.3%
Motivos apontados pelas regras: O preço promocional fica abaixo do custo | Desconto de 89,3%: provável erro de digitação"""


def main() -> None:
    print(f"IA habilitada: {ia.habilitada()} | modelo: {config.IA_MODELO} | reserva: {config.IA_MODELO_RESERVA}")
    with conectar() as conn:
        try:
            resposta = ia.chamar_json(conn, "explicar_excecao", INSTRUCOES_EXPLICACAO, EXEMPLO)
            print("Resposta:", resposta.get("explicacao"))
        except ia.IAIndisponivel as e:
            print("IA indisponível:", e)
        for r in conn.execute("""SELECT modelo, sucesso, tokens_entrada, tokens_saida, latencia_ms, erro
                                 FROM execucoes_ia ORDER BY id DESC LIMIT 2"""):
            print(dict(r))


if __name__ == "__main__":
    main()
