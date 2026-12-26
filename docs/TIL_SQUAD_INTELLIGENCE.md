# Inteligência de elenco e equipe de agentes (rodada 30)

> Pedido do usuário (24/12/2026): o Scout não pode dizer só "precisa de um lateral direito". Tem de olhar o que o
> clube JÁ tem, quem fica, quem sai, quem é jovem, quem cai nos jogos grandes, a verba da janela e as rivalidades —
> e nunca inventar informação.

## 1. Onde está no app

| Tela | O que tem |
|---|---|
| Menu do topo | Escalação · Scout · **Chat** · Buscar · Comparar (o menu "por produtos" da rodada 29 saiu) |
| Scout › 🩻 Raio-X e reforços (aba padrão) | situação de cada posição (A/B/C/D), elenco com papéis, contratos, jogos grandes, o que o reforço precisa ser e os nomes conferidos pela equipe de agentes; pergunta livre aos agentes |
| Scout › 📰 Mercado e contratos | registro de mercado com status (oficial/confirmado/reportado/rumor/informado), contratos do elenco por vencimento, transferências recentes do cadastro |
| Chat | "Que lateral direito o Cruzeiro deveria contratar?", "Três zagueiros até 24 anos, até 5 milhões…", "Por que você recomendou?", "E a alternativa mais barata?" |
| Página do jogador › Visão geral | 🔎 Relatório do olheiro: liga, nacionalidade + idade, mundo e evolução, com rótulo só quando os números provam |

## 2. Raio-X do elenco (`src/recruitment/squad_intel.py`)

Cada posição recebe UMA situação, com o porquê escrito:

- **A · Necessidade estrutural** — ninguém fica na posição, ou só um atleta pronto e nenhum jovem.
- **B · Necessidade de melhoria** — o melhor que fica está 6+ pontos abaixo do titular típico do elenco (mediana dos 11
  melhores), o titular cai 0,4+ de nota nos jogos contra adversários fortes sem reserva à altura, ou falta uma
  característica-chave da posição (nenhum atleta acima do P40 nela).
- **C · Só oportunidade** — elenco raso, ou falta um jovem de potencial para o futuro.
- **D · Sem necessidade** — profundo: 3 prontos, ou 2 + 1 jovem, ou 1 + 2 jovens.

Papéis no elenco: titular, reserva, 3ª opção, opção de elenco, jovem em desenvolvimento (≤ 21). Marcas: pode sair
(nota de saída ou contrato acabando sem renovação informada), sem nível competitivo (8+ abaixo do titular típico), sem
nota. Os limites são EDITORIAIS e aparecem na tela (`regras`).

Exemplo pedido pelo usuário (lateral direito do Cruzeiro): Fagner sai no fim do contrato (informado), William renovou
até 2027 (informado; vence o cadastro), Kauã Moraes é jovem e ainda não titular → a posição pede um lateral mais
defensivo, melhor que o William, e o motivo aparece.

## 3. Mercado com proveniência (`src/recruitment/market_intel.py`)

Tabela `til_market_notes` no banco do PC: cada informação tem alvo (jogador/clube), tipo (renovou, vai sair, quer sair,
fim de contrato, emprestado, ídolo do rival, finanças restritas, transfer ban, finanças fortes, verba…), **status** com
confiabilidade (oficial 1,0 · confirmado 0,9 · cadastro 0,75 · observado 0,7 · reportado 0,5 · informado 0,45 · rumor 0,2),
fonte e data. Uma nota nova SUBSTITUI a anterior do mesmo assunto e o histórico fica guardado. Rumor nunca vira fato:
aparece com o rótulo.

As notas da conversa de 24/12 entram como "informado por você" (não conferidas em fonte): Corinthians com finanças
restritas e transfer ban; Palmeiras com verba para 1–2 contratações de ~€ 20 mi; Fagner sai; William renovou até 2027;
Kauã Moraes jovem; Jonathan Jesus pode sair; Vitinho (Botafogo) quer sair; Guilherme Arana ídolo do Atlético-MG; Joaquim
(Tigres) e Dodô (Fiorentina) em fim de contrato. Todas podem ser apagadas ou corrigidas na aba 📰.

Verba da janela (`club_finance`): restrita → só livres, baratos (até € 3 mi) e jovens; normal → até 1,2 × a verba estimada
pelas compras dos últimos anos; forte → até o valor informado. Verba desconhecida não corta por preço — diz que é
desconhecida.

## 4. Reforços (`src/recruitment/opportunities.py`)

Faixas: **sem custo** (fim de contrato em até 7 meses), **barato** (até € 3 mi), **jovem de potencial**, **pronto para
jogar** (≥ titular típico, ≤ 31 anos, dentro do teto) e **acima da verba** (6+ acima do melhor atual). Regras:

- ninguém pior que o atual que vai disputar, salvo o jovem com potencial acima do que o clube tem;
- característica "melhor que os atuais" só quando OS DOIS lados têm números por 90 — sem isso, a frase diz que os atuais
  não têm números;
- rival direto (fricção ≥ 0,75 em `src/scout/affinity.py`, ex.: Atlético-MG × Cruzeiro) e ídolo de rival ficam de fora,
  com o motivo listado em "Não sugeridos";
- quem já jogou no clube aparece marcado ("já jogou no Cruzeiro");
- valor de mercado é referência pública, não preço; salário, luvas e vontade do atleta são INDETERMINADOS.

## 5. Equipe de agentes (`src/intelligence/agents/`)

Oito agentes trocam mensagens num quadro (`bus.Board`), cada mensagem com remetente, tipo, evidência e confiança:

| Agente | Trabalho |
|---|---|
| Coordenador | entende o pedido (`query.parse`: clube, posição, quantidade, idade, preço, nº de características, realista, grátis) e monta a resposta |
| Elenco | raio-X da posição |
| Mercado | verba, notas, contratos |
| Scout | busca por faixa |
| Tático | características-chave ausentes na posição |
| Desempenho | confere se o candidato é melhor nas características pedidas (com números dos dois lados) |
| Fiscalizador | barra duplicado, amostra pequena (< 450 min) quando o pedido é realista, idade desconhecida com limite de idade |
| Auditor | barra quem é pior que o atual na faixa "pronto", acima do preço/idade pedidos, fora da verba; registra divergências |

Vetos aparecem como "⛔ Barrados" com o agente e o motivo; divergências como "Divergências". Cada execução tem impressão
digital (sha256 dos dados de entrada) e fica registrada em `data/learning/agent_traces.jsonl` — mesma entrada, mesma
resposta. "Por que você recomendou?", "E a mais barata?", "Ele seria titular?" e "E sem esse?" usam a última recomendação.

## 6. Relatório do olheiro (`src/scout/player_report.py`)

Quatro universos: liga (mesma posição e liga, 450+ min, 20+ comparáveis), nacionalidade + idade (±2 anos, 15+), mundo
(900+ min, 100+) e a própria evolução (temporada a temporada, 450+ min). Rótulos: "entre os melhores da liga" ≥ P90;
"referência entre os <país> da idade" ≥ P90; "acima da média mundial" ≥ P75; "elite mundial" ≥ P95 E liga de nível ≥ 0,70.
Sem amostra: "sem dados suficientes para classificar".

## 7. Validação na base real

`site-diagnostico.yml` com `raio_x=sim` roda `scripts/raio_x_clubes.py` na base cheia (Cruzeiro, Corinthians, Palmeiras,
Flamengo, Barcelona, Botafogo, Fortaleza, Vila Nova). Resumo público só com contagens; o texto com nomes vai num
artefato de 1 dia, sem valores de mercado nem datas de contrato do cadastro.

## 8. Limites honestos

- Nenhuma fonte aberta acessível traz transferências em TEMPO REAL, salários, cláusulas ou vontade do atleta. O registro
  de mercado é alimentado à mão (com status) e pelo cadastro do Transfermarkt (`tm_transferencias`, atualizado 1×/semana).
- "Calma Moraes" do áudio foi lido como **Kauã Moraes**; se for outro atleta, corrija a nota na aba 📰.
- A qualidade (0–100) é a nota do Scout, com as limitações já documentadas (docs/TIL_MODEL_VALIDATION.md).


## 9. Rodada 31 — "por que não?", scout reverso e duas vagas de zagueiro

- **`opportunities.explain(universe, nome, grupo, …)`** aplica a varredura (`scan`) a UM nome e devolve a primeira regra
  que barra — próprio clube, ídolo/rival (antes de tudo), posição, sem nota, idade, preço, amostra, rivalidade/mercado/
  verba (`fora`), nível pedido pela posição (com o número que faltou), características — ou a faixa em que ele entra.
  O veto do Fiscalizador/Auditor da conversa vale pelo nome completo. Nada é recalculado à parte da lista.
- **`opportunities.find_named`**: clube citado > nome exato na posição > nome contido na posição > nome com nota de
  mercado > exato > contido; o mesmo atleta em duas fontes ("Tigres" × "Tigres UANL", mesmo nome e posição) vira uma
  linha; ambíguo devolve as opções (nunca escolhe no chute).
- **Faixas:** jovem com qualidade de titular → `pronto`; `band_label` mostra "Jovem que já está no nível do titular"
  quando o ganho ≥ 0; **perfil diferente** = +2 sobre o titular e melhor que a mediana dos atuais em 2+ características
  da posição → `pronto` (regra editorial, `PROFILE_GAIN`).
- **`squad_intel.STARTERS = {"CB": 2}`**: dois titulares; a régua é o mais fraco que fica; situação A quando sobram
  menos de 2 com nota; "profunda" exige reservas além das 2 vagas.
- **Scout reverso (`src/recruitment/reverse.py`)**: clubes com 8+ jogadores no mercado onde o atleta seria reforço —
  ganho ≥ 2 sobre o melhor da posição (ou jovem ≤ 23 com potencial ≥ melhor + 3), titular típico do clube ≥ qualidade
  − 12, fricção < 0,75, fluxo de mercado plausível, valor ≤ 1,2 × o maior valor do elenco (ESTIMATIVA de patamar) ou
  contrato no fim. Ordem: ganho, depois força do clube. É encaixe, não intenção de compra.
- **Base real** (`site-diagnostico.yml`, `raio_x=sim`, 49.587 jogadores): Vitinho 78 × William 74, mas melhor que os
  atuais em 0 das características da posição → não passa na situação C (pede 80+); Dodô (Fiorentina) passa como "sem
  custo"; Mauro Coronel 70 e Tomás Palacios 73 ficam abaixo do 2º titular (João Marcelo 76); scout reverso de Kaiki
  (lateral esquerdo, 78): 153 clubes em ~2 s.
