# Cadastro de Promoções com IA

Sistema que recebe a planilha semanal de promoções de um atacadista (pela tela ou por e-mail), confere cada linha contra o cadastro de produtos e filiais e separa o que pode ser cadastrado sozinho, o que precisa de aprovação humana e o que deve voltar para o comercial, sempre com o motivo. A tabela `promocoes` do banco representa o ERP.

Em uma frase: **um pipeline de ingestão e qualidade de dados, com validação por regras, rastreabilidade e reversão, que usa IA só onde a regra não alcança e sempre com um humano decidindo os casos de risco.**

- **Aplicação:** https://cadastro-promocoes-ia.vercel.app
- **Credenciais de teste** (operador e aprovador): enviadas por e-mail, separadas deste repositório.

## Sumário

- [Como funciona](#como-funciona)
- [O que foi entregue](#o-que-foi-entregue)
- [O que é automático e o que exige aprovação](#o-que-é-automático-e-o-que-exige-aprovação)
- [Suposições sobre os dados](#suposições-sobre-os-dados)
- [Onde usei IA e onde usei regra fixa](#onde-usei-ia-e-onde-usei-regra-fixa)
- [Stack e por quê](#stack-e-por-quê)
  - [Ferramentas por etapa](#ferramentas-por-etapa)
- [Como rodar localmente](#como-rodar-localmente)
  - [Testes](#testes)
  - [Publicação](#publicação)
- [Estrutura](#estrutura)
- [Limitações conhecidas](#limitações-conhecidas)
- [Documentação](#documentação)

## Como funciona

```mermaid
flowchart LR
    A[Planilha CSV] -->|tela| B[Leitura e padronização]
    E[E-mail com anexo] -->|n8n| B
    B --> C{Regras}
    C -->|sem problema| D[(Promoção cadastrada<br/>no ERP)]
    C -->|risco ou ambiguidade| F[Fila de aprovação]
    C -->|impossível| G[Rejeitada com motivo]
    F -->|IA sugere e explica| H{Aprovador}
    H -->|aprova, com ou sem correção| D
    H -->|reprova| G
```

1. A planilha chega pela tela ou por e-mail (o n8n lê a caixa, envia para a aplicação e responde ao remetente com o resumo).
2. Cada envio vira um **lote** com identificador, autor, data e resultado.
3. A leitura tolera formatos bagunçados (vírgula no preço, `R$`, datas brasileiras, espaços, outro separador ou codificação) e registra cada ajuste feito.
4. As regras classificam cada linha. Uma linha pode ter vários motivos; vale o mais grave.
5. Linhas sem problema viram promoção. As demais ficam com o motivo à vista, na tela e no e-mail.
6. O aprovador decide os casos em revisão, com justificativa. A IA sugere o código do produto quando ele falta ou diverge, e explica o caso em linguagem simples.
7. O painel mostra os resultados, os alertas de anomalia e o uso da IA. Um lote inteiro pode ser revertido sem apagar nada.

## O que foi entregue

| Item do enunciado | Onde está |
|---|---|
| 1. Aplicação com envio do CSV e três listas com motivo | Tela **Lotes** e página de cada lote |
| 2. Banco com produtos, filiais, promoções e exceções | PostgreSQL (Supabase em produção); `db/migrations/` |
| 3. Dashboard com totais, motivos, filtros e insights | Tela **Painel** |
| 4. Repositório com README e histórico de commits | Este repositório |
| 5. Plano da solução e respostas (a) e (b) | [`docs/plano_solucao.md`](docs/plano_solucao.md) |
| 6. Login com operador e aprovador | Tela de login; permissões checadas no servidor |
| 7. Aprovação humana com justificativa, autor e data | Tela **Aprovações** |
| 8. Lotes, auditoria e reversão | Página do lote: histórico e botão de reverter (aprovador) |
| 9. Duplicidade e sobreposição entre lotes | Regras `DUPLICADA_LOTE_ANTERIOR` e `SOBREPOE_PROMOCAO_ATIVA`, mais restrição no banco |
| 10. Entrada por e-mail | [`docs/fluxo_email.md`](docs/fluxo_email.md), `n8n/fluxo_email.json` e rota `/integracao/email` |
| 11. Casos de teste com taxa de acerto | [`docs/casos_teste.md`](docs/casos_teste.md): 21 casos, 100% |
| 12. Dashboard evoluído | Painel: histórico por lote, tempo economizado, alertas de anomalia |
| 13. Governança e risco | [`docs/governanca.md`](docs/governanca.md) |
| 14. Plano de POC | [`docs/plano_poc.md`](docs/plano_poc.md) |
| 15. Log de IA | [`docs/log_ia.md`](docs/log_ia.md) |

## O que é automático e o que exige aprovação

| Resultado | Quando | Por quê |
|---|---|---|
| **Cadastrada sozinha** | Nenhum motivo de revisão ou rejeição | Dado válido e dentro dos limites do negócio |
| **Revisão humana** | Desconto acima de **30%**; desconto acima de **50%** (alerta de provável erro de digitação); preço **abaixo do custo**; preço **acima do preço atual**; duração acima de **60 dias**; datas invertidas (com correção sugerida); código vazio ou código e descrição divergentes (com sugestão); sobreposição com outra linha do lote ou com promoção ativa de outro lote | Dado válido mas arriscado ou ambíguo, ou com correção que precisa de aval |
| **Rejeitada** | Produto ou filial inexistente; filial inativa; campo obrigatório vazio; preço ou data inválidos; promoção já encerrada; linha repetida no lote; promoção idêntica já cadastrada | Dado impossível de cadastrar e sem correção plausível |

Os limites ficam em [`app/validacao/parametros.py`](app/validacao/parametros.py). O de 30% veio dos próprios dados: na planilha de referência, os descontos normais vão de 0% a 30%, não há nenhum entre 30% e 60% e os seguintes são de 77% a 90%.

As datas são conferidas com a data de recebimento definida no enunciado (30/11/2026), pela variável `DATA_REFERENCIA`. Sem ela, a mesma planilha daria outro resultado em dezembro.

Resultado na planilha de referência (150 linhas): **76 cadastradas, 41 em revisão, 33 rejeitadas.**

## Suposições sobre os dados

O enunciado não diz o que está certo ou errado na planilha. Onde houve dúvida, estas foram as suposições:

| Situação | Suposição |
|---|---|
| Data de referência | "Hoje" é 30/11/2026, a data de recebimento definida no enunciado (variável `DATA_REFERENCIA`) |
| Datas com barra (`02/12/2026`) | Padrão brasileiro: dia/mês/ano |
| Códigos 2xxx ("Combo Verão", "Cesta Básica Premium", "Produto Teste") | Kits ou itens sem cadastro: rejeitados como produto inexistente. Na POC, perguntar se o ERP tem cadastro de kits |
| Preço promocional maior que o preço atual | Revisão, e não rejeição: o preço atual do cadastro pode estar desatualizado |
| Data de fim antes da de início | Revisão com a inversão sugerida; o sistema só aplica se o aprovador aceitar |
| Linha idêntica repetida no mesmo lote | A primeira segue; as repetições são rejeitadas |
| Mesmo produto e filial com períodos que se cruzam no lote | As duas linhas vão para revisão: não há como saber qual preço vale |
| Código e descrição apontando para produtos diferentes | O código informado vale para calcular desconto e custo até o aprovador decidir; a tela mostra como o preço fica em cada candidato |
| Limite de desconto de 30% | Tirado dos dados: os descontos normais vão de 0% a 30%, nenhum entre 30% e 60%, e os seguintes são de 77% a 90% |
| Desconto acima de 50% | Provável erro de digitação, com alerta específico na revisão |
| Duração acima de 60 dias | Revisão: a média da planilha é 18 dias, e os casos longos têm cerca de 5 meses (provável erro de ano ou mês) |
| Promoção que já começou e ainda não terminou na data de recebimento | Aceita: vale do cadastro até o fim |
| Descrição com acento ou caixa diferente do cadastro | Não é divergência (a comparação ignora acento e maiúsculas) |
| Período do filtro do painel | Data de recebimento da planilha, e não a vigência da promoção |

## Onde usei IA e onde usei regra fixa

| Ponto | Regra ou IA |
|---|---|
| Formatos bagunçados, validações de negócio, resumo do e-mail | **Regra**: exatas, auditáveis e de graça |
| Código vazio com descrição idêntica ao cadastro | **Regra** (comparação exata) |
| Código vazio ou divergente sem correspondência exata | **IA**: indica o produto provável, usando o preço como pista |
| Explicar a exceção em linguagem simples | **IA**, só quando alguém clica, e a explicação fica guardada |
| Decidir se cadastra | **Nunca IA** |

A IA é o modelo aberto `openai/gpt-oss-120b`, pelo plano gratuito do Groq, com o `gpt-oss-20b` como reserva. A resposta é validada contra o catálogo, há limites por lote e por dia, cada chamada é registrada com tokens e tempo, nenhum dado pessoal é enviado e a aplicação funciona normalmente se a IA estiver desligada ou falhar.

## Stack e por quê

| Parte | Escolha | Descartado e por quê |
|---|---|---|
| Aplicação | Python, FastAPI, templates Jinja2, ECharts | SPA em React: complexidade sem ganho para formulários e tabelas |
| Banco | PostgreSQL (Supabase em São Paulo; Docker local) | Firebase, Airtable, SQLite: sem a integridade que o problema pede |
| Orquestração | Eventos (tela e e-mail) + n8n + sequência fixa na aplicação | **Airflow, Prefect**: feitos para rotinas agendadas; infraestrutura pesada para uma planilha por semana |
| Qualidade de dados | Quatro camadas: regras antes de gravar, restrições no banco, testes do pipeline, monitoramento no painel | **dbt, Great Expectations**: testam depois de carregar e derrubam a execução; aqui o dado ruim não pode chegar ao ERP e cada linha precisa de quarentena com motivo de negócio |
| IA | Groq com modelo de pesos abertos | **OpenClaw, Hermes Agent**: agentes autônomos para um problema de chamadas simples; APIs pagas (restrição de custo zero) |
| Publicação | Vercel (região São Paulo) + Docker Compose local | Nginx: a Vercel já entrega HTTPS e roteamento |
| Acesso ao banco e CSV | psycopg com SQL explícito; módulo `csv` | ORM (esconderia o SQL de cada número); pandas (pesado para a função serverless) |

Detalhes e o momento em que cada ferramenta descartada passaria a fazer sentido: [`docs/decisoes_tecnicas.md`](docs/decisoes_tecnicas.md).

**Por que PostgreSQL:** os dados são relacionais (produto, filial, lote, linha, promoção, decisão); o próprio banco impede duas promoções ativas sobrepostas (restrição `EXCLUDE`), recusa decisão sem justificativa e bloqueia alteração da auditoria; transações fazem o lote e a reversão serem "tudo ou nada". O Supabase é Postgres gerenciado, open source, gratuito e com dados no Brasil.

### Ferramentas por etapa

| Etapa | Ferramenta |
|---|---|
| Análise dos dados, regras e construção do código | Claude (claude.ai, chat), com revisão e testes meus a cada etapa ([log de IA](docs/log_ia.md)) |
| IA dentro da aplicação | Groq, modelo aberto `openai/gpt-oss-120b` (reserva `gpt-oss-20b`) |
| Banco | Supabase (PostgreSQL), região São Paulo; PostgreSQL 16 no Docker local |
| Publicação | Vercel (região São Paulo) e GitHub |
| Entrada por e-mail | n8n 1.123.102 em Docker, com Gmail criado só para o teste |
| Ambiente local e testes | Docker Compose, Python 3.12, pytest |

## Como rodar localmente

Pré-requisito: Docker. Os comandos abaixo são do PowerShell; no Linux ou macOS, troque `copy` por `cp`.

```powershell
copy .env.example .env
docker compose up --build
```

A aplicação sobe em http://localhost:8000, com banco, tabelas, produtos e filiais já carregados. Crie os usuários (a senha é digitada no terminal):

```powershell
docker compose exec app python -m scripts.criar_usuario --email operador@promocoes.teste --nome "Operador" --perfil operador
docker compose exec app python -m scripts.criar_usuario --email aprovador@promocoes.teste --nome "Aprovador" --perfil aprovador
```

Para testar, envie `data/exemplos/promocoes_semana.csv` na tela **Lotes**.

**IA (opcional):** no `.env`, defina `IA_HABILITADA=true` e `IA_API_KEY` com uma chave gratuita do Groq, e suba de novo. Sem isso, tudo funciona só com as regras.

**Entrada por e-mail (opcional):**
1. Defina `INTEGRACAO_EMAIL_CHAVE` no `.env` e rode `docker compose --profile email up -d --build`.
2. Abra o n8n em http://localhost:5678 e importe `n8n/fluxo_email.json`.
3. Crie as credenciais IMAP e SMTP (caixa de e-mail **só para teste**, com senha de app) e a Header Auth `X-Chave-Integracao` com a mesma chave do `.env`.
4. No nó **Separar planilha**, ajuste as três constantes do topo. Para usar a aplicação do Docker, `URL_APLICACAO` é `http://app:8000`.
5. Ative o fluxo.

### Testes

Precisa de Python 3.11 ou superior (testado com 3.12, a mesma versão do Docker e da Vercel).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest
python -m scripts.avaliar_casos
```

Sem banco, rodam 59 testes. Para rodar os 85, crie um banco de teste no Docker (o nome precisa terminar em `_teste`, porque ele é apagado a cada teste):

```powershell
docker compose exec db createdb -U promocoes promocoes_teste
$env:DATABASE_URL_TESTE="postgresql://promocoes:promocoes_local@127.0.0.1:5434/promocoes_teste?connect_timeout=5"
pytest
```

### Publicação

A Vercel publica a cada push na `main`. O schema do banco **não** é atualizado pelo deploy: depois de criar uma migration, rode `python -m db.migrate` com a `DATABASE_URL` de produção. O painel e o `/health/db` avisam se faltar alguma.

Variáveis necessárias: veja [`.env.example`](.env.example). Nenhum segredo fica no repositório.

## Estrutura

```
app/
  validacao/      leitura, padronização, regras e parâmetros de negócio
  servicos/       lotes, aprovações, IA, painel, resumo do e-mail, auditoria
  routers/        rotas das telas e da integração por e-mail
  templates/      telas
  ia.py           cliente da IA (reserva, limites, registro)
db/migrations/    schema versionado
db/seed/          produtos e filiais
n8n/              fluxo de entrada por e-mail
scripts/          criar usuário, avaliar casos, testar a IA
tests/            85 testes e os 21 casos de negócio
docs/             plano, decisões técnicas, casos, governança, POC, log de IA
```

## Limitações conhecidas

- **Editar uma promoção já cadastrada** não existe na primeira versão: desfaz-se o lote e reenvia-se a planilha corrigida.
- **Só CSV:** planilhas `.xlsx` não são aceitas.
- **O n8n roda na máquina local**, pelo Docker: e-mails só são processados com ele ligado (os que chegarem antes ficam na caixa e são lidos depois). Usa a versão 1, cujo suporte termina em 31/01/2027. Desenho e exemplos em [`docs/fluxo_email.md`](docs/fluxo_email.md).
- **Tempo economizado** usa premissas (3 minutos por linha à mão, 2 minutos por decisão), que precisam ser medidas num cliente real.
- **O filtro de período do painel** usa a data de recebimento da planilha, e não a vigência da promoção.
- **Lotes revertidos** ficam fora dos números do painel por padrão (há opção para incluir).
- **Login sem limite de tentativas** e sessão válida por até 8 horas mesmo se o usuário for desativado.
- **IA no plano gratuito:** limites de 30 chamadas por minuto e 1.000 por dia, e a sugestão de código envia o catálogo inteiro, o que não escala para milhares de produtos.
- **Plano gratuito da Vercel** é para uso não comercial.

## Documentação

| Documento | Conteúdo |
|---|---|
| [Plano da solução](docs/plano_solucao.md) | Proposta em 1 página para quem decide, e as respostas (a) e (b) da tarefa 5 |
| [Decisões técnicas](docs/decisoes_tecnicas.md) | Cada escolha da stack, as alternativas rejeitadas e as quatro camadas de qualidade de dados |
| [Entrada por e-mail](docs/fluxo_email.md) | Desenho do fluxo no n8n, cenários testados e exemplo real da resposta ao remetente |
| [Casos de teste](docs/casos_teste.md) | Os 21 casos com critério de acerto (100%) e os 85 testes automatizados |
| [Governança e risco](docs/governanca.md) | Permissões, LGPD, custo por execução, segredos, como desfazer um erro e melhorias |
| [Plano de POC](docs/plano_poc.md) | Do fictício para um cliente real com ERP em Windows, com critério de seguir ou parar |
| [Log de IA](docs/log_ia.md) | Ferramentas, principais prompts, erros da IA e o que foi validado manualmente |
