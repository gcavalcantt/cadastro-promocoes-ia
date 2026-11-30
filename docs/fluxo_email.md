# Entrada por e-mail

O comercial envia a planilha como anexo para uma caixa de e-mail criada só para o teste. O n8n lê a caixa, envia o arquivo para a aplicação e responde ao remetente com o resultado. Os casos de revisão entram na fila de aprovação e o aprovador é avisado.

O fluxo fica em [`n8n/fluxo_email.json`](../n8n/fluxo_email.json) e foi testado de ponta a ponta com um e-mail real (lote `L-20261130-0003` na aplicação publicada).

![Fluxo no n8n](img/fluxo_n8n.png)

## Desenho

```mermaid
flowchart LR
    A[Caixa de teste<br/>a cada minuto] --> B[Separar remetente,<br/>assunto e anexo CSV]
    B --> C{Resposta automática,<br/>aviso de falha ou<br/>da própria caixa?}
    C -->|sim| X[Ignora]
    C -->|não| D{Tem CSV?}
    D -->|não| E[Responde: falta o anexo]
    D -->|sim| F[Envia para a aplicação<br/>com a chave de integração]
    F --> G{Processou?}
    G -->|sim| H[Responde ao remetente<br/>com o resumo]
    G -->|sim, com casos<br/>em revisão| I[Avisa o aprovador<br/>com o link da fila]
    G -->|não: planilha ilegível| J[Responde com o motivo]
    G -->|não: chave ou remetente<br/>não autorizado| X
```

A aplicação faz o trabalho pesado na rota `POST /integracao/email`: cria o lote com origem "e-mail" e o remetente registrado, aplica as mesmas regras do envio pela tela, roda a sugestão da IA e devolve o texto pronto das respostas. O n8n só lê, encaminha e responde.

## Cenários testados

| E-mail recebido | O que acontece |
|---|---|
| Com a planilha CSV | Lote criado; remetente recebe o resumo; aprovador recebe o aviso com o link dos casos em revisão |
| Sem anexo | Remetente recebe o pedido para anexar a planilha |
| Planilha ilegível (colunas erradas) | Remetente recebe o motivo (por exemplo, quais colunas faltam) |
| Resposta automática ("fora do escritório") ou aviso de falha de entrega | Ignorado, sem resposta |
| Enviado pela própria caixa de teste | Ignorado (evita loop com os avisos ao aprovador) |
| Chave de integração errada ou remetente fora da lista permitida | A aplicação recusa e o fluxo não responde (não dá informação a estranhos) |

Os quatro primeiros foram executados num n8n real, na mesma versão fixada no Docker, contra a aplicação e um servidor de e-mail de teste. O quinto protege a própria caixa, que recebe os avisos ao aprovador. O último é coberto pelos testes automatizados (`tests/test_integracao.py`).

## Exemplo de resposta ao remetente

Gerado pela aplicação para a planilha de referência (o resumo é montado por regra, sem IA, porque um e-mail com números de cadastro não pode errar número):

```text
Assunto: Planilha processada: lote L-20261130-0001 (76 cadastradas, 41 em aprovação, 33 rejeitadas)

Olá,

Recebemos a planilha promocoes_semana.csv e ela virou o lote L-20261130-0001.

- 150 linhas recebidas
- 76 promoções cadastradas automaticamente
- 41 enviadas para aprovação (alguém do time vai decidir)
- 33 rejeitadas (precisam ser corrigidas e reenviadas)

Linhas rejeitadas, com o motivo:
- Linha 7 (P-006): produto 2029, filial F04, R$ 16,35, 14/12/2026 a 11/01/2027. O código 2029 não existe no cadastro de produtos.
- Linha 14 (P-013): produto 1005, filial F99, R$ 26,74, 08/12/2026 a 27/12/2026. A filial F99 não existe no cadastro. O preço promocional (R$ 26,74) fica abaixo do custo (R$ 27,30): a venda daria prejuízo.
- Linha 20 (P-019): produto 1060, filial FXX, R$ 4,88, 13/12/2026 a 29/12/2026. A filial FXX não existe no cadastro.
- Linha 21 (P-020): produto 1037, filial F07, R$ 3,48, 01/12/2026 a 22/12/2026. A filial F07 (Loja Patos (encerrada)) está inativa.
- ...

Linhas que foram para aprovação:
- ...

Detalhes do lote: https://cadastro-promocoes-ia.vercel.app/lotes/L-20261130-0001

Mensagem automática do Cadastro de Promoções. Para corrigir, responda com a planilha ajustada.
```

No e-mail, cada grupo (rejeitadas e em aprovação) lista até 15 linhas com o motivo; o restante fica no link do lote.

## Segurança

- A caixa é exclusiva do teste. A senha de app do Gmail fica só nas credenciais criptografadas do n8n.
- A aplicação só aceita a chamada com o cabeçalho `X-Chave-Integracao` correto. Opcionalmente, `INTEGRACAO_EMAIL_REMETENTES` restringe quem pode enviar planilhas (por exemplo, `@atacado.com.br`).
- O fluxo ignora remetentes automáticos (`mailer-daemon`, `postmaster`, `no-reply`) e assuntos de resposta automática, para nunca entrar em loop. Esse filtro foi ampliado depois de um teste real, registrado no [log de IA](log_ia.md).

## Limitação

O n8n roda na máquina do autor, pelo Docker. E-mails enviados com ele desligado ficam na caixa e são processados quando ele volta a rodar, porque o fluxo lê os e-mails não lidos. A demonstração ao vivo pode ser combinada. Num cliente real, o n8n precisa de hospedagem 24 horas (ver o [plano de POC](plano_poc.md)).