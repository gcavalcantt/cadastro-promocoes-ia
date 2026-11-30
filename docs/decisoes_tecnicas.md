# Decisões técnicas

Este documento explica o que foi escolhido em cada parte da solução, por quê, e quais alternativas foram descartadas. A regra que guiou todas as escolhas: **usar a ferramenta mais simples que resolve o problema real**, que é uma planilha semanal de cerca de 150 linhas, chegando por tela ou por e-mail, e que não pode colocar preço errado no ERP.

## O que foi construído, em uma frase

Um **pipeline de ingestão e qualidade de dados**, com validação por regras, rastreabilidade e reversão, que usa **IA só onde a regra não alcança** (identificar o produto certo e explicar exceções) e sempre com **um humano decidindo** os casos de risco.

Em proporção, é principalmente engenharia de dados e de software (ingestão, padronização, qualidade, integridade, linhagem, observabilidade), com IA aplicada em poucos pontos e sob controle. Não é um sistema agêntico: o caminho dos dados é fixo e nenhuma decisão de cadastro é tomada por um modelo de linguagem.

## Stack escolhida

| Parte | Escolha | Por quê | Descartado |
|---|---|---|---|
| Linguagem e API | Python + FastAPI | Domínio do autor, ecossistema de dados, rotas e validação simples | Next.js/TypeScript (fora do domínio de dados do autor) |
| Telas | Templates Jinja2 renderizados no servidor | Sem build de front-end, fácil de alterar ao vivo | React/SPA (complexidade sem ganho para telas de formulário e tabela) |
| Gráficos | ECharts | Já usado pelo autor em BI, gráficos ricos com uma única biblioteca | Chart.js, Plotly (equivalentes, sem vantagem aqui) |
| Banco | PostgreSQL (Supabase em produção, container no Docker local) | Integridade forte (chaves, CHECK, EXCLUDE), transações, SQL para o painel | Firebase, Airtable, SQLite (ver seção do banco) |
| Acesso ao banco | psycopg 3 com SQL explícito | Cada número do painel pode ser mostrado até a consulta | ORM (esconderia o SQL que o avaliador pode pedir para ver) |
| Leitura de CSV | Módulo `csv` do Python | Leve na função serverless, controle total da tolerância a formatos | pandas (pesado para 150 linhas e lento para iniciar na Vercel) |
| Publicação | Vercel (plano Hobby, região São Paulo) | Link público com HTTPS, deploy a cada push, função perto do banco | Render, Railway (equivalentes); Nginx (desnecessário, ver abaixo) |
| Ambiente local | Docker Compose | O avaliador sobe banco, aplicação e n8n com um comando | Instalação manual (não reproduzível) |
| Entrada por e-mail | n8n 1.123.102 (fixo), em Docker | Open source, conectores prontos de IMAP e SMTP, fluxo visual | Make, Zapier (pagos e fechados) |
| IA na aplicação | Groq com `openai/gpt-oss-120b` (reserva `gpt-oss-20b`) | Modelo de pesos abertos (Apache 2.0), plano gratuito, modo JSON | Claude/OpenAI pagos (restrição de custo zero); IA local (não roda na Vercel) |
| Testes | pytest | Padrão do Python; testes de regra sem banco e de fluxo com banco | — |
| Login | bcrypt + JWT em cookie HttpOnly | Simples, sem serviço externo, sessão que o JavaScript não lê | Supabase Auth (acoplaria o login a um fornecedor) |

Tudo é open source ou de uso gratuito. A única exceção de natureza é a hospedagem: a Vercel é gratuita, mas é um serviço proprietário.

## Orquestração: por que não Airflow ou Prefect

O pipeline é **disparado por evento** (alguém envia um arquivo, ou chega um e-mail), e não por horário. Quem orquestra cada parte:

| Função | Como foi resolvida |
|---|---|
| Disparo pela tela | Envio do formulário chama a aplicação |
| Disparo por e-mail | n8n verifica a caixa a cada minuto e chama a aplicação |
| Etapas do pipeline | Sequência fixa na aplicação: ler → padronizar → validar → gravar → sugerir com IA |
| Concorrência | Uma transação por lote e uma trava no Postgres que impede dois lotes ao mesmo tempo |
| Tarefa agendada | Um cron diário da Vercel que consulta o banco (evita que o Supabase pause) |

O Airflow e o Prefect são feitos para rotinas **agendadas** com dependências entre tarefas, reprocessamento de períodos passados e novas tentativas por etapa. Para este problema, eles trariam:

- **infraestrutura pesada**: agendador, servidor web, *workers* e banco de metadados rodando 24 horas, que não cabem na Vercel;
- **o modelo errado**: para reagir a um e-mail, ficariam verificando de tempos em tempos, que é o que o n8n já faz com muito menos peças;
- **nenhum ganho**: o lote inteiro é processado em menos de um segundo.

**Quando passariam a valer a pena:** com extração diária do ERP, várias fontes e carga num data warehouse. Isso está no plano de POC.

**Limite honesto do n8n neste teste:** ele roda na máquina do autor, pelo Docker. Para funcionar 24 horas num cliente, precisa de hospedagem própria.

## Qualidade de dados: quatro camadas em vez de dbt ou Great Expectations

| Camada | O que faz | Onde está | Equivalente de mercado |
|---|---|---|---|
| 1. Validação antes de gravar | Cada linha recebe códigos de motivo e vai para cadastrada, revisão ou rejeitada | `app/validacao/regras.py` e `motor.py` | Great Expectations, Pandera |
| 2. Restrições no banco | `NOT NULL`, `UNIQUE`, chaves estrangeiras, `CHECK`, `EXCLUDE` (sem sobreposição de promoções ativas), auditoria só de inserção | `db/migrations/001_schema.sql` | Testes `not_null`, `unique`, `relationships` do dbt |
| 3. Testes do pipeline | 21 casos de negócio (100% de acerto) e 85 testes automatizados | `tests/` | Testes unitários do dbt |
| 4. Monitoramento | Alerta de lote com rejeição anômala, checagem de migrations, uso e falhas da IA | Painel e `/health/db` | Elementary, Monte Carlo |

Por que essa abordagem fez mais sentido do que dbt ou Great Expectations neste projeto:

1. **O momento do teste.** O dbt testa dados já carregados num data warehouse. O problema aqui é impedir que o preço errado **chegue** ao ERP: testar depois de gravar seria tarde.
2. **O que acontece com a falha.** No dbt, um teste que falha costuma interromper a execução. Aqui, uma linha ruim não pode travar as outras: ela vai para revisão ou rejeição com o motivo, e o resto segue. É quarentena linha a linha.
3. **Quem lê o resultado.** Frameworks de qualidade geram relatórios técnicos. As regras daqui geram **mensagens de negócio** ("o preço fica abaixo do custo: a venda daria prejuízo"), que alimentam a tela, o e-mail ao comercial, a IA e o painel.
4. **Garantia na escrita.** As restrições do banco **recusam** o dado inválido na gravação. Na aprovação humana, o `EXCLUDE` barrou a aprovação de duas promoções sobrepostas mesmo com o aprovador tentando aprovar as duas.
5. **Facilidade de mudar.** Todos os limites ficam em `app/validacao/parametros.py`, cobertos por testes.
6. **Escala.** São cerca de 15 regras e 150 linhas por semana. Um framework a mais seria dependência sem ganho.

**O custo dessa escolha:** não há a documentação automática nem o catálogo padronizado de testes que o dbt e o Great Expectations oferecem. Se o volume e as fontes crescerem, eles entram (ver o plano de POC).

## IA: onde entra e onde não entra

| Ponto | Regra fixa ou IA | Por quê |
|---|---|---|
| Formatos bagunçados (vírgula, R$, datas, espaços, separador, codificação) | Regra | Uma regra resolve 100% dos casos do arquivo, de graça e sem erro |
| Validações de negócio (produto, filial, preço, datas, desconto, custo) | Regra | Precisam ser exatas, auditáveis e explicáveis |
| Código vazio com descrição idêntica ao cadastro | Regra | Comparação exata resolve (P-103 → 1058) sem gastar uma chamada |
| Código vazio ou divergente sem correspondência exata | **IA** | Resolução de entidade com texto aproximado e pista de preço; a regra não alcança |
| Explicar a exceção em linguagem simples | **IA**, sob demanda | Texto para quem decide; gerado só quando alguém pede |
| Resumo do e-mail de resposta | Regra | Um e-mail com números de cadastro não pode errar número |
| Decidir se cadastra | Nunca IA | A decisão é da regra ou do aprovador |

Garantias em volta da IA: a resposta precisa ser JSON e o código sugerido precisa existir no catálogo; há um modelo de reserva; limites de 5 chamadas por lote e 300 por dia; cada chamada é registrada com modelo, tokens, tempo e erro; nenhum dado pessoal é enviado; a aplicação funciona normalmente se a IA estiver desligada ou falhar.

**Por que não agentes (OpenClaw, Hermes Agent):** são agentes autônomos que exigem um servidor ligado o tempo todo e decidem os próprios passos. Os usos de IA aqui são chamadas únicas e curtas, e o caminho dos dados precisa ser fixo e auditável. Um agente traria complexidade e risco sem ganho.

## Banco de dados

PostgreSQL, por três razões: os dados são relacionais (produto, filial, lote, linha, promoção, decisão); a integridade precisa ser garantida pelo próprio banco (o `EXCLUDE` com `btree_gist` impede promoções sobrepostas, algo que Firebase e Airtable não oferecem); e transações tornam o lote e a reversão "tudo ou nada". O Supabase foi escolhido para produção por ser Postgres gerenciado, open source, gratuito e com região em São Paulo (dados no Brasil). A Data API automática do Supabase foi desligada, porque a aplicação conecta direto no banco.

## Publicação e Nginx

A Vercel já entrega HTTPS, roteamento e domínio público. O Nginx só faria sentido publicando num servidor próprio. A região da função foi fixada em São Paulo, a mesma do banco. Localmente, o FastAPI atende direto pelo Docker.

## Quando revisitar estas decisões

| Gatilho | Mudança |
|---|---|
| Extração diária do ERP ou várias fontes | Airflow ou Prefect para agendar e reprocessar |
| Carga num data warehouse (ex.: BigQuery) | dbt para modelos analíticos, com testes |
| Dezenas de fontes ou centenas de regras | Great Expectations para um catálogo padronizado |
| Catálogo de milhares de produtos | Enviar à IA só os candidatos mais parecidos (busca textual antes da IA) |
| Uso comercial | Plano pago da Vercel ou hospedagem do cliente |
