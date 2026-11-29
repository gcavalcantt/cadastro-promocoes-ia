# Log de IA

Registro obrigatório do teste: ferramentas, principais prompts, erros da IA e validações manuais.
Preencha durante o trabalho, não no fim.

## Ferramentas e modelos

| Etapa | Ferramenta / modelo | Para quê |
|---|---|---|
| Planejamento e análise dos dados | Claude (claude.ai) | perfil dos CSVs, regras, arquitetura |
| Construção do código | Claude Code | implementação guiada pelo CLAUDE.md |
| IA dentro da aplicação | Groq + modelo aberto (preencher) | sugestão de código, divergências, explicações |
| Automação de e-mail | n8n | entrada por e-mail |

Ferramentas avaliadas e descartadas: OpenClaw e Hermes Agent (agentes autônomos que exigem
servidor sempre ligado; os usos de IA da aplicação são chamadas simples, sem tarefa de vários passos).

## Principais prompts

| Data | Ferramenta | Prompt (resumo) | Resultado |
|---|---|---|---|
| | | | |

## Momentos em que a IA errou ou foi imprecisa (mínimo 2)

### 1. (título)
- **O que a IA fez:**
- **Como percebi:**
- **O que fiz:**

### 2. (título)
- **O que a IA fez:**
- **Como percebi:**
- **O que fiz:**

## O que validei manualmente

- [ ] Contagem 76 / 41 / 33 no lote de referência conferida contra a análise feita em pandas
- [ ] Cada código de motivo testado com pelo menos uma linha real do arquivo
- [ ] Reversão de lote: promoções desativadas, nada apagado, auditoria registrada
- [ ] Nenhum segredo no repositório (busca por chaves e senhas no histórico do Git)
