# Casos de teste

## Como os casos funcionam

Cada caso é **uma linha de planilha** com um problema específico, o **resultado esperado** e o **motivo esperado**. O script `scripts/avaliar_casos.py` monta um CSV com a linha, passa pelo motor real (leitura, padronização e regras) e compara o resultado.

**Critério de acerto:** a classificação obtida (cadastrada, revisão ou rejeitada) é igual à esperada **e**, quando há motivo esperado, esse código aparece entre os motivos da linha. Uma linha pode ter mais de um motivo (por exemplo, C13 também fica abaixo do custo); o caso acerta se o motivo esperado estiver entre eles.

**Contexto fixo dos casos:** data de referência 30/11/2026 (data de recebimento definida no enunciado) e uma promoção já ativa de outro lote: Arroz Tipo 1 5kg (1001), filial F01, de 11/12 a 17/12/2026, por R$ 16,32. Esse contexto permite testar a verificação entre lotes (C20 e C21).

Os casos foram escolhidos para cobrir **todos os tipos de problema** encontrados na planilha de referência, mais situações que um lote novo pode trazer (preço por extenso, 31 de fevereiro).

Para rodar: `python -m scripts.avaliar_casos`. Os mesmos casos rodam automaticamente no `pytest` (`tests/test_casos.py`).

## Resultado

**Taxa de acerto: 21 de 21 (100%).**

Entrada no formato: código · descrição · filial · preço · período.

| Caso | Cenário | Entrada | Esperado | Obtido | Acertou |
|---|---|---|---|---|---|
| C01 | Linha correta em formato padrão | 1006 · Farinha de Trigo 1kg · F03 · 6.64 · 2026-12-07 a 2026-12-14 | cadastrada | cadastrada | sim |
| C02 | Formatos bagunçados (espaços, filial minúscula, R$ com vírgula, data BR) | ` 1010 ` · Sal Refinado 1kg · f02 · R$ 27,73 · 09/12/2026 a 01/01/2027 | cadastrada | cadastrada | sim |
| C03 | Produto que não existe no cadastro (kit) | 2029 · Combo Verao · F04 · 16.35 · 2026-12-14 a 2027-01-11 | rejeitada (PRODUTO_INEXISTENTE) | rejeitada PRODUTO_INEXISTENTE | sim |
| C04 | Filial que não existe | 1005 · Macarrao Espaguete 500g · F99 · 30.00 · 2026-12-08 a 2026-12-27 | rejeitada (FILIAL_INEXISTENTE) | rejeitada FILIAL_INEXISTENTE | sim |
| C05 | Filial inativa (encerrada) | 1037 · Escova Dental · F07 · 3.48 · 2026-12-01 a 2026-12-22 | rejeitada (FILIAL_INATIVA) | rejeitada FILIAL_INATIVA | sim |
| C06 | Filial não informada | 1031 · Sabonete 90g · (vazio) · 7.26 · 2026-12-05 a 2026-12-20 | rejeitada (FILIAL_VAZIA) | rejeitada FILIAL_VAZIA | sim |
| C07 | Preço não informado | 1028 · Sabao em Barra 5un · F01 · (vazio) · 2026-12-04 a 2026-12-15 | rejeitada (PRECO_VAZIO) | rejeitada PRECO_VAZIO | sim |
| C08 | Preço escrito por extenso | 1006 · Farinha de Trigo 1kg · F03 · doze reais · 2026-12-07 a 2026-12-14 | rejeitada (PRECO_INVALIDO) | rejeitada PRECO_INVALIDO | sim |
| C09 | Data de fim não informada | 1003 · Acucar Cristal 5kg · F04 · 23.56 · 2026-12-12 a (vazio) | rejeitada (DATA_VAZIA) | rejeitada DATA_VAZIA, ABAIXO_DO_CUSTO | sim |
| C10 | Data que não existe (31 de fevereiro) | 1006 · Farinha de Trigo 1kg · F03 · 6.64 · 31/02/2026 a 2026-12-14 | rejeitada (DATA_INVALIDA) | rejeitada DATA_INVALIDA | sim |
| C11 | Promoção que já terminou antes do recebimento | 1029 · Saco de Lixo 50L · F05 · 6.00 · 2026-11-06 a 2026-11-19 | rejeitada (PERIODO_ENCERRADO) | rejeitada PERIODO_ENCERRADO | sim |
| C12 | Datas invertidas (fim antes do início) | 1030 · Lustra Moveis 200ml · F01 · 6.40 · 2026-12-23 a 2026-12-06 | revisao (DATAS_INVERTIDAS) | revisao DATAS_INVERTIDAS | sim |
| C13 | Desconto de 89% (provável erro de digitação) | 1034 · Papel Higienico 12un · F05 · 1.71 · 2026-12-11 a 2026-12-28 | revisao (DESCONTO_SUSPEITO) | revisao ABAIXO_DO_CUSTO, DESCONTO_SUSPEITO | sim |
| C14 | Desconto de 33% (acima do limite automático) | 1001 · Arroz Tipo 1 5kg · F02 · 13.50 · 2026-12-05 a 2026-12-20 | revisao (DESCONTO_ACIMA_LIMITE) | revisao DESCONTO_ACIMA_LIMITE | sim |
| C15 | Preço abaixo do custo com desconto normal | 1056 · Nuggets 300g · F02 · 26.68 · 2026-12-07 a 2027-01-02 | revisao (ABAIXO_DO_CUSTO) | revisao ABAIXO_DO_CUSTO | sim |
| C16 | Preço promocional maior que o preço atual | 1058 · Torrada 160g · F06 · 33.15 · 2026-12-13 a 2027-01-06 | revisao (PRECO_ACIMA_DO_ATUAL) | revisao PRECO_ACIMA_DO_ATUAL | sim |
| C17 | Código e descrição apontam para produtos diferentes | 1012 · Farinha de Trigo 1kg · F01 · 4.00 · 2026-12-03 a 2026-12-14 | revisao (DESCRICAO_DIVERGENTE) | revisao DESCRICAO_DIVERGENTE | sim |
| C18 | Sem código, só com a descrição | (vazio) · Torrada 160g · F04 · 23.90 · 2026-12-14 a 2027-01-04 | revisao (CODIGO_VAZIO) | revisao CODIGO_VAZIO | sim |
| C19 | Promoção de quase 5 meses | 1045 · Manteiga 200g · F01 · 31.50 · 2026-12-14 a 2027-05-09 | revisao (DURACAO_LONGA) | revisao DURACAO_LONGA | sim |
| C20 | Cruza com promoção ativa de outro lote (outro preço) | 1001 · Arroz Tipo 1 5kg · F01 · 17.00 · 2026-12-15 a 2026-12-25 | revisao (SOBREPOE_PROMOCAO_ATIVA) | revisao SOBREPOE_PROMOCAO_ATIVA | sim |
| C21 | Idêntica a promoção já cadastrada em outro lote | 1001 · Arroz Tipo 1 5kg · F01 · 16.32 · 2026-12-11 a 2026-12-17 | rejeitada (DUPLICADA_LOTE_ANTERIOR) | rejeitada DUPLICADA_LOTE_ANTERIOR | sim |

## Teste com a planilha de referência

| Entrada | Esperado | Obtido |
|---|---|---|
| `promocoes_semana.csv` (150 linhas) | 76 cadastradas, 41 em revisão, 33 rejeitadas | 76, 41, 33 |

O resultado esperado veio de uma análise feita à parte, linha a linha, antes de o motor existir. O teste `test_lote_de_referencia_76_41_33` garante que nenhuma mudança de regra altere esse resultado sem que alguém perceba.

## Testes automatizados

São **85 testes** (`pytest`):

| Arquivo | O que cobre | Precisa de banco |
|---|---|---|
| `test_casos.py` | Os 21 casos acima | Não |
| `test_normalizacao.py` | Formatos de preço, data, código, filial; arquivos com outro separador, codificação e nomes de coluna | Não |
| `test_motor.py` | Lote de referência, duplicidade e sobreposição no lote, mudança de limite de desconto | Não |
| `test_painel.py` | Alertas de anomalia e formato de horas (sem banco); totais, filtros e tela (com banco) | Parte |
| `test_fluxo_banco.py` | Envio, aprovação com correção, conflito barrado pelo banco, reversão, reenvio, permissões | Sim |
| `test_ia.py` | IA simulada: validação da sugestão, modelo de reserva, limite diário, cache, IA desligada | Sim |
| `test_integracao.py` | Entrada por e-mail: chave, remetentes permitidos, anexo inválido | Sim |

Sem banco, rodam 59 testes. Com um banco de teste (`DATABASE_URL_TESTE` apontando para um banco cujo nome termina em `_teste`), rodam os 85. Os testes de IA usam um modelo simulado: não chamam a API real nem gastam cota.
