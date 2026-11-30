# Plano de POC: do fictício para um cliente real

**Objetivo:** provar, com o ERP real de um atacadista rodando em Windows, que as promoções da planilha semanal chegam ao sistema **sem erro de preço** e **com menos trabalho**, mantendo a aprovação humana nos casos de risco.

**Prazo realista: 8 a 10 semanas.** O código não é o gargalo. Na prática, o que atrasa é conseguir acesso ao ERP: usuário de serviço, liberação da TI e, às vezes, aval do fornecedor do ERP.

## Perguntas que decidem o projeto (antes de qualquer código)

1. **Como o ERP estrutura a promoção?** Por filial, por região, por tabela de preço ou por tipo de cliente? Em atacado é comum o preço variar por região ou canal, e não só por loja. Se a "filial" da planilha não mapear de forma limpa na estrutura do ERP, a planilha precisa mudar antes de qualquer automação.
2. **Como uma promoção entra no ERP hoje?** Por tela, por importação de arquivo, por API ou por procedimento no banco. Isso define a forma de integração (tabela abaixo).
3. **Existe ambiente de homologação?** Muitas empresas médias não têm. Sem ele, o teste é feito em produção com promoções de teste (produto de teste, vigência futura), canceladas em seguida e combinadas com a TI.
4. **Quais são as regras reais?** Limite de desconto, margem mínima, quem aprova o quê, como tratar kits e combos (na planilha de teste, os códigos 2xxx eram combos sem cadastro).
5. **Quanto tempo leva hoje?** Cronometrar o cadastro manual de uma planilha real. Essa medida substitui as premissas do painel (3 minutos por linha, 2 minutos por decisão).

## Etapas

| Semanas | Etapa | Entrega |
|---|---|---|
| 1 | Descoberta | Respostas às 5 perguntas; tempo atual medido; forma de integração escolhida |
| 2 a 4 | Acesso | Usuário de serviço no ERP só com permissão de promoções; liberação de rede; contrato de tratamento de dados |
| 3 a 5 | Integração | Serviço no Windows do ERP que busca as promoções aprovadas, grava e lê de volta para conferir |
| 5 a 8 | Modo sombra | O sistema processa as planilhas reais, mas a pessoa continua cadastrando à mão; toda semana, comparam-se os dois resultados |
| 8 a 10 | Modo assistido, em 1 ou 2 filiais | O sistema cadastra, com aprovação humana e conferência diária |

O **serviço no Windows** é a peça nova principal. Ele roda ao lado do ERP, **busca** o que foi aprovado (conexão de saída, sem abrir porta na rede do cliente), grava no ERP e **lê de volta** para comparar produto, filial, preço e datas. A promoção só fica "confirmada no ERP" quando bate. A reversão de lote passa a desativar também no ERP.

## Como gravar no ERP

| Forma | Quando usar | Risco |
|---|---|---|
| API oficial do ERP | Se existir | Baixo |
| Importação de arquivo no layout do ERP | Comum em ERPs do setor | Baixo |
| Tabela intermediária no banco do ERP | Só com aval formal do fornecedor | Médio |
| Automação de tela (RPA) | Último recurso | Alto: quebra quando a tela muda |

## Riscos

| Risco | Mitigação |
|---|---|
| A estrutura de preço do ERP (região, tabela, canal) não bate com a planilha | Pergunta 1 da descoberta; ajustar a planilha antes de automatizar |
| Acesso ao ERP demorar ou ser negado | Começar o pedido de acesso na semana 1; sem forma segura de gravar, parar |
| Preço ou custo do cadastro desatualizado | Sincronizar produtos, preços e filiais do ERP todo dia, em vez de CSV |
| Antivírus, proxy ou política de TI bloqueando o serviço no Windows | Envolver a TI do cliente desde a descoberta |
| Máquina do ERP desligada ou fora da rede | O serviço tenta de novo; o painel mostra o que foi aprovado e ainda não confirmado no ERP |
| Catálogo real de milhares de produtos na IA | Uma busca textual escolhe os 10 candidatos mais parecidos, e só eles vão para a IA |

## Critério de seguir ou parar

**Seguir** se, ao fim do modo assistido:
- **nenhuma** promoção com preço errado chegou à loja;
- 100% das promoções gravadas foram confirmadas na conferência, ou a divergência foi explicada;
- o tempo de cadastro por planilha caiu **pelo menos 60%** em relação à medição da descoberta;
- os casos em revisão foram decididos em **até 1 dia útil**.

**Parar** se:
- uma promoção errada chegar à loja por falha do sistema;
- não houver forma segura de gravar no ERP (só restar automação de tela instável);
- o custo de operar for maior que a economia medida.

## Depois da POC, se seguir

- **Sincronização agendada** do cadastro com o ERP, com orquestrador (Airflow ou Prefect), novas tentativas e alertas de falha.
- **Análise:** carregar lotes e promoções num data warehouse (por exemplo, BigQuery) e usar dbt para as tabelas de análise (efetividade das promoções, erros por filial e por solicitante, tempo até aprovação).
- **Login integrado** ao diretório da empresa (Active Directory ou Microsoft Entra).
- **n8n hospedado 24 horas** e migrado para a versão 2 antes do fim do suporte da versão 1 (31/01/2027).
- **Hospedagem comercial** (o plano gratuito da Vercel é para uso não comercial) ou no ambiente do cliente.