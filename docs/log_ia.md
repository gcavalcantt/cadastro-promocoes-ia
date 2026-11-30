# Log de IA

## Ferramentas e modelos

| Etapa | Ferramenta / modelo | Uso |
|---|---|---|
| Planejamento, análise dos dados e construção do código | Claude (claude.ai, chat), modelo Claude Opus 5.5 | Analisou os CSVs, propôs as regras e escreveu o código em etapas. Antes de cada entrega, testou num ambiente próprio (Postgres real, n8n real, navegador) e mandou os números do teste junto |
| IA dentro da aplicação | Groq, `openai/gpt-oss-120b` (reserva `openai/gpt-oss-20b`) | Sugerir código de produto e explicar exceções |
| Automação do e-mail | n8n 1.123.102 | Fluxo de entrada por e-mail |
| Meu ambiente | VS Code, Docker, Git/GitHub, Vercel, Supabase | Rodar, testar, versionar e publicar |

**Avaliadas e descartadas:**
- **OpenClaw e Hermes Agent:** agentes autônomos que exigem servidor sempre ligado; os usos de IA da aplicação são chamadas simples.
- **Claude Code:** preferi conduzir pelo chat, revisando e aplicando cada etapa eu mesmo.
- **IA local (Ollama):** não roda na Vercel e não entra na avaliação.

## Como conduzi a IA

- **Etapas pequenas, cada uma com critério de pronto.** Exemplo: o motor só estava pronto quando a planilha de referência desse exatamente 76 cadastradas, 41 em revisão e 33 rejeitadas, número que veio de uma análise feita antes do código.
- **Testes antes de qualquer commit**, rodados na minha máquina, com banco local de teste.
- **Conferência de cada arquivo recebido**, por contagem de linhas contra a referência da IA, depois de dois casos de arquivo desatualizado.
- **Decisões de produto foram minhas.** Quando discordei da proposta da IA, a proposta mudou (ver a próxima seção).

## Principais prompts

| Momento | Pedido (resumido) | Resultado |
|---|---|---|
| Início | Ajuda para executar o teste; escolher entre OpenClaw e Hermes; saber se n8n, Make e Zapier eram necessários; Vercel e PostgreSQL | Agentes descartados; n8n só para o e-mail; Postgres via Supabase, porque a Vercel não alcança um banco local |
| Restrições | "Tem que ser tudo open source e gratuito" e "reproduzível na máquina de quem avaliar" | Stack revista: IA da aplicação via Groq com modelo aberto; Docker Compose para rodar localmente; Nginx descartado |
| Regras | "Datas invertidas: se dá para corrigir, por que rejeitar? Não seria melhor ir para revisão?" | Regra alterada: datas invertidas vão para revisão com a correção sugerida, aplicada só se o aprovador aceitar |
| IA | "Qual a diferença entre Hermes, OpenClaw, Llama, Qwen e Groq?" | Separação entre agente, modelo e provedor; escolha do `gpt-oss-120b` com reserva |
| Construção | Motor e casos de teste; login e envio; aprovação e reversão; IA; painel; e-mail com n8n | Uma etapa por vez, cada uma com testes, prévia das telas e lista de arquivos com contagem de linhas |
| Stack | "O que usamos no lugar de Airflow, Prefect e dbt?" | Documento de decisões técnicas, com as quatro camadas de qualidade |

## Decisões em que mudei a proposta da IA

1. **Datas invertidas:** a IA propôs rejeitar; eu propus revisão com correção sugerida, e ficou assim.
2. **Sem Claude Code:** a IA preparou um `CLAUDE.md`; decidi conduzir só pelo chat e o arquivo foi removido.
3. **Sem IA local:** a IA sugeriu IA local no Docker como alternativa; decidi publicar só a IA na Vercel.
4. **Riscos da aprovação como melhoria documentada:** a IA levantou o risco do aprovador focar num só motivo; decidi registrar como melhoria, sem implementar no teste.

## Momentos em que a IA errou ou foi imprecisa

### 1. Porta do Docker em conflito
- **O que a IA fez:** configurou o Postgres do Docker na porta 5433 sem considerar que eu já tinha um Postgres instalado.
- **Como percebi:** o `docker compose up` falhou com "port is already allocated"; o `netstat` mostrou dois processos na 5433.
- **O que fiz:** troquei para 5434.

### 2. Contagem errada na análise inicial
- **O que a IA fez:** na primeira análise dos dados, afirmou que eram 10 filiais escritas em minúsculo.
- **Como percebi:** quando o motor rodou e contou os ajustes feitos, o total era 9.
- **O que fiz:** a correção foi registrada e o número do motor passou a valer.

### 3. Números de referência inventados
- **O que a IA fez:** passou uma tabela com a quantidade de linhas esperada de cada arquivo, para eu conferir os meus, sem ter contado.
- **Como percebi:** ao pedir a conferência, os números não batiam com os arquivos que ela mesma tinha entregado.
- **O que fiz:** a IA contou nos arquivos reais e corrigiu; a partir daí, toda tabela de referência veio de contagem.

### 4. Comando de diagnóstico enganoso
- **O que a IA fez:** para investigar uma rota que dava 404, passou um comando que listava as rotas e voltou vazio, mesmo para rotas que funcionavam.
- **Como percebi:** a rota `/lotes` funcionava no navegador, mas não aparecia na lista.
- **O que fiz:** a IA reconheceu que o comando não servia para a versão nova do FastAPI e passou outro, pelo esquema OpenAPI, que mostrou a causa real.

### 5. Configuração corrigida voltando
- **O que a IA fez:** num pacote novo de arquivos, entregou o `docker-compose.yml` de novo com a porta 5433, porque a cópia dela estava desatualizada.
- **Como percebi:** revisando o arquivo antes de rodar.
- **O que fiz:** corrigi na hora e a IA atualizou a cópia de referência.

### 6. Filtro anti-loop incompleto no e-mail
- **O que a IA fez:** o fluxo do n8n ignorava respostas automáticas ("fora do escritório"), mas não avisos de falha de entrega. O teste local dela não cobria esse caso.
- **Como percebi:** no teste real, o fluxo respondeu um e-mail do n8n, a resposta voltou como falha de entrega, e o fluxo tentou responder esse aviso (visto na aba Executions: remetente `mailer-daemon`).
- **O que fiz:** o filtro passou a ignorar avisos de falha e remetentes automáticos; a IA reproduziu o caso no teste dela e confirmou a correção.

## O que validei manualmente

- **Resultado das regras:** 76 / 41 / 33 na planilha de referência, conferido com a análise feita antes do código.
- **Decisões reais na aplicação publicada:** aprovei a P-011 com correção de datas e reprovei a P-103. Depois, no reenvio da planilha, confirmei que a P-011 aprovada foi reconhecida como duplicada (41 → 40 em revisão).
- **Números do painel:** bati cada número com a origem (300 linhas = 2 lotes; 79 pendentes = 81 − 2 decididas; 77 promoções ativas = 76 automáticas + 1 aprovada).
- **IA real:** na P-031 (código de suco, descrição de farinha), a IA indicou o código 1012. Conferi pela tabela de candidatos: R$ 4,00 no suco é 28% de desconto acima do custo, enquanto na farinha seria abaixo do custo. A explicação da P-004 veio clara, em três frases, sem decidir por mim.
- **Arquivos desatualizados pegos pelos testes:** um `lotes.py` com a versão nova e a antiga coladas (dois routers; a rota de reversão dava 404) e um `lote.html` antigo. Nos dois casos, a tela parecia funcionar e foram os testes automatizados que acusaram.
- **Banco desatualizado em produção:** o botão "Explicar com IA" deu erro 500 porque eu não tinha aplicado a migration nova no Supabase. Apliquei, conferi, e o painel passou a avisar quando falta migration.
- **Fluxo de e-mail de ponta a ponta:** e-mail real com o CSV → lote L-20261130-0003 criado → resumo recebido no meu e-mail → aviso ao aprovador na caixa de teste.
- **Permissões:** o operador vê a fila mas não decide nem reverte (testado na tela e no teste automatizado).
- **Versões das dependências:** o `requirements.txt` estava sem versões fixas. Ao fixar as versões do Docker, a conferência no PyPI mostrou que 5 bibliotecas exigem Python 3.11 ou superior, e o meu ambiente local era 3.10 (que já tinha saído de suporte). Fixei as versões, atualizei o ambiente local para 3.12 e rodei os 85 testes de novo.
- **Segredos no repositório:** conferi que nenhum `.env` foi versionado e busquei chaves e senhas no histórico completo de commits. Nada encontrado.
