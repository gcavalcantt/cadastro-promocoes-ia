"""Parâmetros das regras de negócio.

Tudo que é decisão de negócio e pode mudar fica AQUI, num lugar só.
Mudar uma regra de aprovação = mudar um valor neste arquivo + rodar os testes + commit.
O histórico do Git vira a auditoria de quem mudou a regra, quando e por quê.
"""

# --- Aprovação humana --------------------------------------------------
# Até este desconto (%), a promoção pode ser cadastrada sozinha.
# Base: no lote de referência os descontos normais vão de 0% a 30%;
# não há nenhum caso entre 30% e 60%, e depois aparecem casos de 77% a 90%.
DESCONTO_MAX_AUTOMATICO = 30.0

# Acima deste desconto (%), a revisão ganha alerta de "provável erro de digitação".
DESCONTO_SUSPEITO = 50.0

# Vender abaixo do custo nunca é cadastrado sozinho.
PERMITIR_ABAIXO_DO_CUSTO_AUTOMATICO = False

# Promoções mais longas que isto vão para revisão (média do lote: 18 dias).
DURACAO_MAX_DIAS = 60

# --- Dashboard ---------------------------------------------------------
# Premissa do tempo economizado: minutos que uma pessoa leva para
# cadastrar e conferir UMA linha à mão no ERP. Ajustar com o cliente real.
MINUTOS_POR_LINHA_MANUAL = 3.0

# Alerta de anomalia: lote com taxa de rejeição acima deste percentual.
ALERTA_TAXA_REJEICAO = 35.0
