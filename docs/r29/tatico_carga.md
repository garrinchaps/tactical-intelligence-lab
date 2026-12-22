# Rodada 29 — Tático, análise de partida e carga (Agente 03+04+08)

## 1. Carga e disponibilidade em 5 camadas (`src/squad/load.py`)

O que já existia (r28t–r28v) foi mantido: o `nivel` (alta/média/normal/inconclusivo) é a **exposição pela régua única**
(240 min em 7 dias etc.) e continua igual — os testes antigos não mudaram. Por cima dele, `readiness()` devolve cinco
leituras **separadas**, mostradas no painel 🔋 do pré-jogo (tabela "Prontidão em 5 camadas") e no porquê de cada
jogador da Escalação:

| Camada | O que é | Como é feita |
|---|---|---|
| Exposição | minutos e jogos em 7/14/28 dias, descanso antes do jogo, jogos com prorrogação (96+ min jogados), competições diferentes em 28 dias | minutos da súmula, jogos DESTE clube na base, cada partida uma vez |
| Fadiga potencial | só regra declarada **por setor** | goleiro: 360 min em 7 dias, 4 jogos em 7 dias ou < 48 h de descanso depois de 60+ min; zaga, laterais, meio e ataque: 270 min, 3 jogos ou < 72 h depois de 60+ min |
| Recuperação estimada | completa (≥ 4 dias) / parcial (3 dias) / curta (≤ 2 dias) | só calendário — sempre rotulada ESTIMATIVA |
| Disponibilidade observada | lesão, suspensão, dúvida | só o que as fontes publicaram; "nada publicado" ≠ "100%" |
| Incerteza | baixa / alta / inconclusivo | jogo sem minutos na fonte ou descanso desconhecido = piso; sem minutos = inconclusivo (nunca descanso) |

Alerta: `acumulou carga elevada em período curto; projeção com maior incerteza; avaliar rotação`. A função
`safe_text` barra qualquer texto de carga com "vai se lesionar", "lesão certa", "lesão iminente" etc. (há teste).

Por que o goleiro tem régua própria: goleiros fazem uma fração muito pequena da corrida de alta intensidade dos
jogadores de linha, então minutos seguidos pesam menos. A régua por setor é **premissa editorial declarada, não um
modelo validado** — ajustável em `FATIGUE_RULES`. A mudança em relação à r28v ("limiar idêntico para todas as
posições") é deliberada e só vale para a camada de fadiga potencial; a exposição continua com a régua única.

### Referências pesquisadas e o que foi aplicado

- **Impellizzeri FM, Tenan MS, Kempton T, Novak A, Coutts AJ.** Acute:Chronic Workload Ratio: Conceptual Issues and
  Fundamental Pitfalls. *Int J Sports Physiol Perform* 2020;15:907–913. doi:10.1123/ijspp.2019-0864 — a razão
  aguda:crônica (ACWR) é uma métrica imprecisa, cria artefatos estatísticos e supõe causalidade sem prova.
  **Aplicado:** não calculamos ACWR nem usamos razão de carga como preditor; mostramos números absolutos e regras simples.
- **Impellizzeri FM, Woodcock S, Coutts AJ, Fanchini M, McCall A, Vigotsky AD.** What Role Do Chronic Workloads Play
  in the Acute to Chronic Workload Ratio? Time to Dismiss ACWR and Its Underlying Theory. *Sports Med* 2021;51:581–592.
- **Impellizzeri FM, McCall A, Ward P, Bornn L, Coutts AJ.** Training load and its role in injury prevention, part 2:
  conceptual and methodologic pitfalls. *J Athl Train* 2020;55(9):893–901.
- **Lolli L, Batterham AM, Hawkins R et al.** Mathematical coupling causes spurious correlation within the conventional
  acute-to-chronic workload ratio calculations. *Br J Sports Med* 2019;53(15):921–922 — a carga de 7 dias faz parte
  da de 28, o que gera correlação espúria. **Aplicado:** 7/14/28 dias aparecem lado a lado, nunca como razão.
- **Bengtsson H, Ekstrand J, Hägglund M.** Muscle injury rates in professional football increase with fixture
  congestion: an 11-year follow-up of the UEFA Champions League injury study. *Br J Sports Med* 2013;47:743–747 — em
  jogos de liga, ≤ 4 dias de recuperação × ≥ 6 dias: mais lesões musculares (RR 1,32); resultado do time quase não muda.
  **Aplicado:** o limiar de "descanso curto" da linha (< 72 h) é conservador dentro dessa faixa; o texto fala de
  rotação, não de lesão.
- **Dupont G, Nedelec M, McCall A et al.** Effect of 2 soccer matches in a week on physical performance and injury
  rate. *Am J Sports Med* 2010;38(9):1752–1758. doi:10.1177/0363546510361236 — 72–96 h bastam para manter o
  rendimento físico, mas não para manter baixa a taxa de lesão; recomenda rotação. **Aplicado:** "parcial (estim.)"
  para 3 dias e o alerta "avaliar rotação".

Limite honesto: nenhuma fonte aberta tem GPS, distância, sprints, sono ou esforço percebido. Tudo aqui é calendário
e minutos — não é diagnóstico médico nem previsão de lesão, e não muda nota, chance de começar nem probabilidades.

## 2. Pós-jogo (`src/analytics/postmatch.py` + seção "📋 Pós-jogo" na página do jogo)

- **O que funcionou / o que falhou**: este jogo × rival (xG, chutes no alvo, grandes chances, posse sem produção,
  eficiência gols × xG) e × habitual (diferença ≥ 30% da média dos jogos anteriores).
- **Plano × execução**: quando o pré-jogo da Escalação monta o plano de um jogo FUTURO, ele é gravado em
  `data/learning/planos_registrados.jsonl` (não versionado). O pós-jogo procura um plano gravado antes do jogo para o
  mesmo time × rival (±1 dia) e transforma as intenções com número (cruzamentos, bola longa, chute de fora, área,
  pressão, bola parada, proteger, posse) em "executado / não executado / igual ao habitual" contra a média anterior —
  marcado como associação. Sem plano: "Não há plano de jogo registrado antes desta partida".
- **Comparação com os últimos 5 jogos**: só jogos com data ANTERIOR, outro `match_id` e nunca a cópia do mesmo jogo
  vinda de outra fonte (±1 dia contra o mesmo adversário). Tabela métrica × neste jogo × média.
- **Desempenho individual**: melhores/piores pela nota disponível (lances: nota do laboratório; estatísticas: nota
  por estatísticas), só 30+ min. Sem nota: diz que a fonte não traz — nada inventado.
- **Ajustes sugeridos**: um por falha, cada um com "porque: <evidência>".
- **Reação ao placar** (só lances): produção por 15 min vencendo/empatando/perdendo.
- Cada afirmação tem rótulo FATO / PADRÃO / INTERPRETAÇÃO e o número. No nível BOXSCORE nenhuma afirmação é espacial
  (corredor, zona, altura do bloco); os limites dizem o que não dá sem lances.

## 3. Perfil do adversário (`src/analytics/opponent_profile.py`, aba "🔍 Leitura do rival")

Conferência das 5 perguntas antes desta rodada:

| Pergunta | Antes | Agora |
|---|---|---|
| Como constrói | parcial (aba "Modelo de jogo do rival") | posse × normal, % bolas longas, passes por posse e saída com 3 (lances), desenho com a bola (hipótese) |
| Onde pressiona | só PPDA na aba de identidade | PPDA real (lances) ou APROXIMADO (campo inteiro) + % de pressões no ataque; "onde" exige lances |
| Que espaços concede | padrões/sinais | padrões/sinais + xG e grandes chances cedidas; corredor só com lances (não afirmado) |
| Jogadores mais importantes | "Quem decide" | mesmo dado, com "sem registro" ≠ 0 |
| Como reage quando está atrás | **não respondida** | pela linha do tempo dos gols: jogos em que ficou atrás, viradas/empates/derrotas, gols marcados atrás, minutos até empatar; só jogos cuja linha do tempo fecha com o placar; partida de 2 fontes conta 1; tiro de meta não é gol; < 4 jogos = indício |

Cada resposta mostra "✅ respondido" ou "⬜ lacuna", a base (N jogos) e o método.

## 4. Testes

`tests/test_r29_tatico_carga.py` (19): goleiro × ponta com 270 min, todos os setores com regra, minutos faltando =
inconclusivo, 28 dias/prorrogação/competições, descanso curto linha × goleiro, disponibilidade publicada, nenhum
texto promete lesão, pós-jogo só com jogos anteriores (e sem a cópia de outra fonte), plano ausente dito, BOXSCORE sem
afirmação espacial, rótulos e evidência, individual sem nota não inventa, plano registrado × executado, vetor dos
lances, reação ao placar, perfil do rival com lacunas ditas e pelo banco.

## 5. Não feito

- Telas não abertas num navegador nesta sessão (sem base real aqui); só sintaxe e testes de unidade.
- Produção do adversário POR ESTADO DE PLACAR sem lances (chutes/posse estando atrás) — as fontes de estatísticas só
  têm o total do jogo.
- Nota individual por estatísticas no pós-jogo depende da régua (`rating_box.reference`) existir no PC.
