# Governança e risco

## Permissões

| Ação | Operador | Aprovador | Como é garantido |
|---|---|---|---|
| Enviar planilha, ver lotes, exceções e painel | Sim | Sim | Login obrigatório em todas as telas |
| Pedir explicação da IA | Sim | Sim | Login |
| Aprovar ou reprovar caso em revisão | **Não** | Sim | Checagem do perfil **no servidor** (o operador recebe erro 403 mesmo forçando a requisição; há teste automatizado disso) |
| Reverter lote | **Não** | Sim | Checagem do perfil no servidor |
| Enviar planilha por e-mail | Quem tem a caixa de teste e a chave de integração (o n8n) | — | Chave compartilhada no cabeçalho, comparada em tempo constante; lista opcional de remetentes permitidos |

Outros controles:
- Senhas guardadas só como hash bcrypt. O login dá a mesma mensagem e leva o mesmo tempo para e-mail inexistente e senha errada, para não revelar quem está cadastrado. Falhas ficam na auditoria (`LOGIN_FALHOU`).
- Sessão em cookie HttpOnly (o JavaScript da página não lê), `Secure` em produção, `SameSite=Lax`, validade de 8 horas.
- Usuários de teste criados por script, com a senha digitada no terminal. Credenciais enviadas aos avaliadores por e-mail, nunca no repositório.
- No Supabase, a API automática de dados está desligada e o RLS está ligado: as tabelas só são acessíveis pela aplicação.

## Dados pessoais (LGPD)

Os dados do teste são fictícios. Ainda assim, o desenho trata como se fossem reais:

| Dado pessoal | Onde aparece | Cuidado |
|---|---|---|
| Nome e e-mail dos usuários | Tabela `usuarios`, auditoria | Só o necessário para login e responsabilização |
| Nome do solicitante da promoção | Linhas do lote | **Nunca enviado à IA** (há teste automatizado que verifica) |
| E-mail de quem envia a planilha | Lote, auditoria, e-mail de resposta | Usado só para responder e rastrear |

- **Minimização:** a IA recebe apenas produto, filial, preço, datas e motivos.
- **Localização:** banco no Supabase em São Paulo (sa-east-1); função da Vercel também em São Paulo (gru1).
- **Retenção:** o enunciado prevê guarda dos entregáveis por até 30 dias após o processo. Num cliente, a política de retenção de lotes e auditoria seria definida com o jurídico (por exemplo, 5 anos para a trilha fiscal de preços).
- **Fornecedores:** Supabase (banco), Vercel (aplicação), Groq (IA) e Google (e-mail) tratariam dados num cliente real. Cada um precisaria de contrato de tratamento de dados com o cliente. O Groq recebe só dados de produto, nunca pessoais.
- **Exclusão a pedido do titular:** a auditoria não aceita apagar registros, por desenho. Num cliente real, o caminho seria anonimizar o titular (trocar nome e e-mail por um identificador) sem quebrar a trilha.

## Controle de custo por execução

Custo de infraestrutura no teste: **zero**. Supabase, Vercel, Groq e GitHub em planos gratuitos; n8n open source no Docker.

IA (Groq, plano gratuito, sem cartão cadastrado: o gasto é zero por definição):

| Limite | Valor | Onde |
|---|---|---|
| Plano gratuito do Groq, por modelo | 30 chamadas/min, 1.000/dia, 8 mil tokens/min, 200 mil tokens/dia | Console do Groq |
| Chamadas automáticas por lote | 5 | `IA_LIMITE_CHAMADAS_POR_LOTE` |
| Chamadas por dia, em toda a aplicação | 300 | `IA_LIMITE_CHAMADAS_POR_DIA` |
| Tempo máximo por chamada | 20 s | `IA_TIMEOUT_SEGUNDOS` |

- **Cada chamada é registrada** na tabela `execucoes_ia`: finalidade, modelo, tokens de entrada e saída, tempo, sucesso e erro. O painel mostra o uso do dia e alerta ao passar de 80% do limite diário.
- **Desenho para gastar pouco:** a sugestão de código usa uma chamada para todas as linhas do lote; a explicação só é gerada quando alguém clica, e fica guardada para não ser paga de novo; a correspondência exata de descrição é resolvida por regra, sem IA.
- **Consumo medido em produção:** a sugestão de código consumiu 2.622 tokens para 4 linhas, porque envia o catálogo inteiro (60 produtos) junto. Uma explicação consumiu cerca de 450 tokens. Com um catálogo real de milhares de produtos, seria preciso enviar só os candidatos mais parecidos (ver o plano de POC).
- **Se migrar para um plano pago:** definir um teto de gasto mensal no console do provedor, além dos limites da aplicação.

## Onde ficam os segredos

| Segredo | Onde fica | Nunca fica em |
|---|---|---|
| URL do banco (com senha) | `.env` local (fora do Git) e variável sensível na Vercel | Código, README, commits |
| `JWT_SECRET` (assina o login) | `.env` local e Vercel, com valores **diferentes** | Idem |
| Chave da IA (`IA_API_KEY`) | `.env` local e Vercel (sensível) | Idem |
| Chave de integração do e-mail | `.env`, Vercel (sensível) e credencial criptografada no n8n | Idem |
| Senha de app do Gmail de teste | Só nas credenciais do n8n (criptografadas no volume do Docker) | Aplicação, `.env` |
| Senhas dos usuários de teste | Só o hash no banco; credenciais enviadas por e-mail aos avaliadores | Repositório |

Princípio: **cada sistema guarda só os segredos que usa**. O `.env.example` documenta as variáveis sem valores. Variáveis sensíveis na Vercel ficam ocultas depois de salvas.

O `docker-compose.yml` traz um `JWT_SECRET` padrão, com o nome `segredo-apenas-para-uso-local-no-docker-troque-em-producao`, para que o avaliador consiga rodar localmente sem configurar nada. Ele só vale no Docker; em produção, o `JWT_SECRET` é outro, gerado aleatoriamente e guardado na Vercel.

**Verificação feita antes da entrega:** nenhum `.env` aparece entre os arquivos versionados (`git ls-files`), e a busca no histórico completo de commits (`git log --all -p`) não encontrou chaves do Groq (`gsk_`) nem endereços do banco com senha.

Incidente real durante o desenvolvimento: a senha do banco foi colada num chat com a IA. A senha foi trocada no Supabase antes de ser usada. Regra adotada: ao compartilhar erros ou telas, trocar qualquer segredo por `***`.

## Como desfazer um erro

| Situação | Como desfazer | O que fica registrado |
|---|---|---|
| Planilha errada ou enviada por engano | **Reverter o lote** (aprovador, com motivo): as promoções do lote são desativadas e os casos pendentes são encerrados | Lote marcado como revertido, com autor, data e motivo; nada é apagado |
| Reenvio da mesma planilha | Automático: linhas já cadastradas são rejeitadas como duplicadas, e aparece um aviso de reenvio | Aviso no lote |
| Caso aprovado indevidamente | Reverter o lote e reenviar a planilha corrigida (a edição individual ficou fora da primeira versão) | Decisão original continua na auditoria |
| Duas aprovações conflitantes | O banco recusa a segunda e mostra qual promoção conflita | A linha recusada continua pendente |
| Código com defeito publicado | Voltar ao deploy anterior na Vercel (um clique) ou `git revert` e novo push | Histórico do Git e dos deploys |
| Banco desatualizado em relação ao código | `python -m db.migrate`; o painel e o `/health/db` avisam quando falta migration | Tabela `schema_migrations` |

A tabela de auditoria aceita apenas inserções: o próprio banco recusa alteração e exclusão. Num cliente real, somam-se backups diários do banco com teste periódico de restauração.

## Riscos conhecidos e próximas melhorias

| Risco | Situação atual | Melhoria proposta |
|---|---|---|
| Aprovador focar num motivo e ignorar outro (ex.: P-011, datas invertidas **e** abaixo do custo) | Todos os motivos aparecem juntos na tela | Exigir que a justificativa trate cada motivo, ou confirmação extra quando houver venda abaixo do custo |
| Migration não aplicada em produção | Ocorreu uma vez (erro 500 na explicação da IA); hoje o painel e o `/health/db` detectam | Aplicar as migrations automaticamente a cada deploy |
| Texto da planilha tentando manipular a IA | Instruções mandam tratar o texto como dado; a resposta é validada contra o catálogo | Filtrar o texto com um classificador de manipulação (ex.: `llama-prompt-guard`, disponível no mesmo provedor) |
| Automação de e-mail em loop | Ignora a própria caixa, respostas automáticas e avisos de falha de entrega (incluído após teste real) | Antes de ativar numa caixa existente, marcar os e-mails antigos como lidos |
| n8n v1 sem suporte a partir de 31/01/2027 | Versão fixada (1.123.102) para reprodutibilidade | Testar o fluxo no n8n v2 e migrar antes dessa data |
| n8n rodando na máquina do autor | E-mails só são processados com o Docker ligado | Hospedar o n8n (servidor do cliente ou serviço gerenciado) |
| Tentativas de senha sem limite | Login com hash lento e auditoria de falhas | Limitar tentativas por IP e por usuário |
| Usuário desativado mantém a sessão até expirar | Sessão de até 8 horas | Conferir o usuário no banco a cada requisição, ou lista de sessões revogadas |
| Vercel Hobby é para uso não comercial | Adequado ao teste | Plano pago ou hospedagem do cliente |
