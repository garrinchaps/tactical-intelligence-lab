# Protocolo de revisão multi-IA — Tactical Intelligence Lab

**Regra do projeto:** mudanças importantes devem receber crítica independente de pelo menos duas IAs/modelos distintos antes de serem consideradas prontas. O objetivo é diversidade de raciocínio, não consenso artificial.

## 1. Princípios

1. Cada IA recebe o mesmo contexto técnico, requisitos, arquivos e critérios de aceite.
2. A primeira análise é independente: não mostrar a opinião do outro revisor antes de cada um registrar a própria.
3. Exigir críticas, não elogios: pedir falhas, premissas frágeis, riscos, contraexemplos, regressões e alternativas.
4. Permitir que uma IA discorde das demais e que a decisão final preserve a objeção minoritária.
5. Nenhuma IA pode alegar ter executado testes, acessado dados ou alterado código sem evidência verificável.
6. Não usar API paga, créditos, overage ou trial que possa gerar cobrança. OAuth de assinatura somente quando o titular tiver direito de uso.
7. Não enviar .env, chaves, dados pessoais, bancos privados ou datasets não licenciados para serviços externos.
8. Nenhum agente publica, faz merge na main, migra dados ou ativa cobrança sem autorização específica.

## 2. Painel de revisores

| Agente | Papel preferencial | Como colaborar | Estado observado em 03/12/2026 |
|---|---|---|---|
| ChatGPT (GPT-6) | Orquestração, arquitetura, integração, implementação via conectores, revisão independente e teste | Ferramentas GitHub/Supabase/Web disponíveis nesta sessão | **Ativo** |
| Claude Code | Auditoria de código, refatoração, testes e revisão adversarial | GitHub Action acionada por comentário do proprietário com @claude | **Instalado; execução bloqueada até existir CLAUDE_CODE_OAUTH_TOKEN** |
| Adapta ONE | Segunda/terceira opinião com modelos diferentes disponíveis no produto | Revisão manual na interface Adapta ONE | **Conta aberta no navegador; sem API e sem ferramenta de envio de mensagens nesta sessão** |
| Gemini / Antigravity | Revisão de arquitetura, implementação independente, exploração de repo | Antigravity Remote Agents ou conta Gemini autorizada | **Dashboard aberto, mas sem instância conectada. Remote Agents exigem conta/plano elegível** |
| Perplexity | Pesquisa externa, evidência documental e contraprova de fatos recentes | Pesquisa direta na plataforma, quando conectada; pesquisa Web pode ser usada como apoio, mas não conta como conversa Perplexity | **Sem integração direta confirmada** |
| Cursor | Revisão de código e implementação em branch próprio | Agente/IDE autenticado e conectado ao repositório | **Sem integração direta confirmada** |
| OpenCode | Agente alternativo para implementação/testes, preferencialmente com modelos de custo zero autorizados | CLI/servidor local ou remoto autenticado | **Sem integração direta confirmada** |
| Outros (Replit, Copilot, etc.) | Parecer adicional quando acessível sem custo e com dados autorizados | Conector real, GitHub App ou sessão autenticada | **A verificar caso a caso** |

Uma aba aberta no navegador não significa que a IA foi consultada. Uma Action instalada não significa que o agente executou. Só marcar "analisou" quando houver resposta, log, comentário, revisão ou commit atribuível e verificável.

## 3. Fluxo obrigatório por etapa

### A. Planejamento
- ChatGPT cria uma especificação com contexto, restrições, arquivos e critérios de aceite.
- Dois revisores distintos criticam a proposta de forma independente.
- Um deles deve tentar invalidar a arquitetura; o outro deve procurar alternativas mais simples/baratas.
- Registrar as decisões e as discordâncias antes de implementar.

### B. Implementação
- Preferir agentes em branches separados ou PRs draft separados.
- Um agente implementa; outro revisa sem ser informado das justificativas do primeiro.
- Agentes não compartilham tokens entre si e não recebem segredos que não sejam essenciais.

### C. Validação
- Executar testes determinísticos e verificações de segurança.
- Revisor externo tenta encontrar regressões, risco de licenças, exposição de dados, falhas de desempenho e incompatibilidades.
- O revisor não substitui CI nem testes.
- Se os revisores divergirem, transformar a divergência em teste, experimento ou decisão documentada.

### D. Publicação
- Só aprovar após critérios de aceite, testes verdes, auditoria de segredo/licença/RLS e plano de rollback.
- Registrar explicitamente qual IA fez o quê, com link da evidência.
- Ausência de resposta externa = revisão pendente, nunca aprovação implícita.

## 4. Formato do registro

Para cada entrega, registrar:

- Objetivo/PR/commit:
- ChatGPT: alterações e testes executados:
- Revisor A / modelo / data / link da resposta:
- Revisor B / modelo / data / link da resposta:
- Pontos em que concordam:
- Discordâncias e evidência:
- Decisão final e justificativa:
- Testes objetivos:
- Bloqueios e riscos ainda abertos:

## 5. Perguntas padrão aos revisores

1. Qual é a falha mais grave que ainda não percebemos?
2. Qual requisito do usuário foi violado ou pode ser perdido?
3. O que você rejeitaria nesta implementação? Por quê?
4. Que teste poderia provar que a proposta está errada?
5. Qual alternativa mais simples, barata, segura e reversível?
6. Há licença, segurança, privacidade, capacidade ou limite de infraestrutura que invalide o plano?
7. Que parte da resposta anterior dos outros agentes você considera incorreta?

## 6. Regras para resolver desacordos

- Segurança, autorização e licença prevalecem sobre conveniência.
- Evidência reproduzível prevalece sobre opinião e maioria.
- Teste de regressão prevalece sobre alegação de que "deveria funcionar".
- Fonte primária prevalece sobre resumo de terceiros, salvo quando a fonte primária não existir ou for inacessível.
- Quando não for possível resolver, não esconder: registrar a dúvida, limitar a publicação e preservar opção de rollback.
- Não misturar "fato", "hipótese", "opinião do revisor" e "decisão do projeto".

## 7. Estado inicial em 03/12/2026

- Claude Code: o GitHub workflow foi ativado e chamado por uma Issue de teste. O job concluiu com sucesso, mas a etapa Run Claude Code foi **skipped** porque o secret OAuth estava ausente. Nenhuma revisão de Claude ocorreu.
- Adapta ONE: há sessão aberta no navegador. A ferramenta de navegador disponível nesta sessão permite listar abas, inspecionar conteúdo/screenshot e navegar; não permite clicar ou digitar no chat. Nenhuma pergunta foi enviada ao Adapta nesta sessão.
- Antigravity: o dashboard mostrou "Connect your first instance". Nenhum agente foi executado nesta sessão.
- Gemini, Perplexity, Cursor e OpenCode: não há integração de execução autenticada confirmada nesta sessão.
- Portanto, a arquitetura foi preparada para colaboração externa, mas esta rodada ainda não recebeu parecer independente de outro modelo. A revisão externa fica pendente, não aprovada.
