# Telemetria de produto (TIL-POSTHOG-112 / 113)

Rodada 28v. Código: `src/ui/telemetry.py`. Testes: `tests/test_r28v_operacao.py` (parte "telemetria").

## Estado atual

- **Desligada por padrão.** Só liga se a variável de ambiente `TIL_POSTHOG_KEY` existir no processo (lida com
  `os.environ`; o `.env` nunca é aberto pelo módulo). No site, isso seria um *Secret* do Streamlit exportado como variável.
- Mesmo com a chave, **não envia** em testes (`TIL_TESTES`) nem em robôs do GitHub Actions (`CI`, `GITHUB_ACTIONS`).
- Servidor: `TIL_POSTHOG_HOST` (padrão `https://us.i.posthog.com`). **Região (EUA × UE) é decisão do dono.**
- Nenhum dado real de uso foi visto: o PostHog não estava ligado no código antes desta rodada (conferido: nenhuma
  ocorrência de `posthog` no repositório). Nenhuma métrica abaixo tem número — são definições.

## Garantias de privacidade (conferidas nos testes)

| Regra | Como é garantida |
|---|---|
| Catálogo fechado | `EVENTS` lista os eventos e, para cada um, as propriedades permitidas. Qualquer outro nome → `ValueError` em `build_event`; `capture` descarta e devolve `False`. |
| Sem texto livre | Cada valor passa por um validador: lista fechada (`guard_status`, `data_level`…) ou id curto `^[a-z][a-z0-9_-]{0,31}$`. Pergunta, nome de jogador ou e-mail não passam. |
| Campos proibidos | `FORBIDDEN` (e-mail, nome, telefone, IP, senha, token, cookie, convite, pergunta, texto, query, prompt, resposta, jogador, clube, `match_id`, `user_id`…) é testado um a um. |
| Números em faixa | Latência (`<1s`, `1-3s`, `3-8s`, `8-15s`, `>15s`), contagens (`0`, `1`, `2-10`, `11-50`, `50+`), tamanho da busca (`vazia`, `curta`, `media`, `longa`). |
| Id pseudônimo | `distinct_id` = uuid4 aleatório por sessão do navegador (`st.session_state`), sem ligação com conta, e-mail ou IP. O evento pede `$process_person_profile: false` e `$ip: null`. |
| Nunca trava a tela | Fila de 200 eventos (excesso descartado), envio numa thread `til-telemetria`, `httpx` com 3 s de limite; nenhuma exceção sai de `capture` ou dos ganchos. |
| Erro sem mensagem | `client_error` leva só o NOME da classe (`KeyError`), nunca a mensagem (que pode ter caminho, time ou SQL). |

**A configurar no projeto PostHog (decisão do dono, fora do código):** "Discard client IP data" ligado, retenção,
quem da equipe acessa, ambiente separado para `environment = dev`, e **sem gravação de sessão** (replay) — o app mostra
dados de usuário e não há consentimento definido.

## Dicionário de eventos (versão do esquema `1`)

Propriedades comuns a todos: `schema_version`, `app_version` (7 primeiros caracteres do `SITE_VERSION`, ou `local`),
`environment` (`pc` / `site` / `dev`).

| Evento | Quando | Propriedades permitidas | Ligado? |
|---|---|---|---|
| `app_session_started` | 1ª troca de tela da sessão | — | sim (via `route_viewed`) |
| `route_viewed` | troca de tela (rerun da mesma tela não conta) | `route_id` (chave lógica da página: `buscar`, `assistente`, `jogo`, `scout`…) | sim — `src/ui/nav.py::sync_url` |
| `client_error` | `components.error_state` mostrou um erro | `error_code` (classe), `route_id` | sim — `src/ui/components.py::error_state` |
| `assistant_answer_completed` | resposta do Assistente pronta | `engine_family`, `guard_status`, `intent`, `latency_band`, `result`, `data_level` | **gancho pronto, falta 1 linha** (abaixo) |
| `search_submitted` | busca enviada | `entity_type`, `query_length_band`, `result_band` | catálogo pronto, sem gancho |
| `match_opened` | abriu uma partida | `data_level` | catálogo pronto, sem gancho |

### Gancho do Assistente (não aplicado nesta rodada)

Outro agente estava mexendo em `src/ui/pages/assistant.py`. A linha a acrescentar, logo depois de
`res["guard_status"] = "motor"` (o ponto em que o resultado final já tem motor e verificador):

```python
from src.ui import telemetry; telemetry.assistant_answer(res, latency_s=None)  # trocar None pelo tempo medido
```

`assistant_answer` lê só rótulos (`engine_used` reduzido a id, `guard_status`, `brain.intent`) e se havia texto; a
pergunta e a resposta não entram (há teste com "Messi", e-mail e o texto da pergunta no resultado).

Ainda fora do catálogo (pedidos pela Mesa, ficam para depois, cada um com o mesmo cuidado): `auth_succeeded/failed`,
`search_results_shown`, `assistant_question_submitted`, `assistant_answer_degraded`, eventos do Scout e da Escalação,
`data_missing_state_shown`, `api_unavailable`. O React ainda não emite nada: quando emitir, deve usar os MESMOS nomes e
`schema_version`.

## Painéis propostos (TIL-POSTHOG-113) — definições, sem números

Denominador sempre explícito: sessões pseudônimas (não pessoas), telas vistas ≠ tarefas concluídas.

1. **Ativação**: `app_session_started` → `route_viewed(buscar)` → `match_opened` → `assistant_answer_completed(result=ok)`.
   Funil por sessão, janela de 30 min. Hoje só os dois primeiros passos são emitidos.
2. **Descoberta**: sessões com pelo menos um `route_viewed` por `route_id` ÷ sessões; telas que quase ninguém abre.
3. **Saúde por tela**: `client_error` por `route_id` e `error_code` ÷ `route_viewed` da mesma tela; quebrar por `app_version`
   para ver se uma publicação piorou.
4. **Assistente**: distribuição de `latency_band` (meta da casa: < 8 s), proporção de `guard_status` (`falhou`,
   `sem_evidencia`) por `engine_family` e por `intent` — quando o gancho for ligado.
5. **Busca** (quando houver gancho): `result_band = 0` ÷ `search_submitted`, por `entity_type`.

O PostHog mostra onde a experiência falha; ele não julga se uma análise de futebol está certa.
