# Metodologia da nota do Scout (overall 0–100)

**Versão em vigor: 2026.12-1.** Configuração única em `src/scout/note_method.py`. Cada jogador avaliado leva a versão na coluna `ovr_metodologia`,
e ela aparece no painel "A nota por dentro".

## 1. Os pesos

| Parte | Peso | O que é |
|---|---|---|
| Mercado | **60%** | valor de mercado ajustado pela idade (ou o pico recente), contra a mesma posição |
| Desempenho | **10%** | números por 90 minutos da função, puxados para o meio quando há poucos minutos |
| Notas dos jogos | **20%** | média das notas dos últimos 12 meses, com 450 minutos ou mais, ajustada pela liga |
| Nível da liga | **10%** | força da competição e do clube |

Os pesos são **decisão do dono** (25/12/2026) e não saem mais de conta automática. São os que a versão publicada usava.

**Por que fixar.** O programa testava 20 combinações a cada montagem e ficava com a melhor. Várias quase empatavam, e uma correção pequena
nos dados trocou o mercado de 60% para 40%. A nota de quem não tinha nada com a correção mudou junto.

**Como mudar no futuro.** Alterar `WEIGHTS`, criar uma versão nova, escrever o motivo em `HISTORY`, atualizar os testes que prendem os valores
e comparar as notas antes × depois na base real. Um relatório antigo no disco não traz pesos de volta.

## 2. O que continua sendo aprendido, e o que vem depois dos pesos

Fixar os pesos não congela a nota. A cada montagem ela ainda depende de:

1. **Correção de vieses** por idade, liga, minutos e posição, aprendida nos jogadores com nota de referência.
2. **Escala pela colocação** no mundo e teto por posição.
3. **Teto por minutos**: quem jogou pouco não chega ao topo.
4. **Ajuste do Brasil** e **faixa da liga** (só para quem não tem valor de mercado).
5. **Referências indicadas pelo dono**: puxam a nota de cerca de 400 nomes para o valor indicado e aplicam tetos.
6. **Fase recente**: de −3 a +2. Desde a versão 2026.12-1, a boa fase não ultrapassa a referência nem o teto do dono. A má fase continua descontando.

A grade de 20 combinações ainda é medida, só para auditoria. O relatório guarda qual ela preferiria.

## 3. Dado que falta

- **Parte ausente sai da conta.** Ela nunca vira zero: as outras dividem os 100%. O painel mostra o peso real para aquele jogador.
- **Consequência:** sem notas dos jogos, o mercado passa de 60% para 75%. O painel avisa.
- **Sem valor de mercado:** a nota sai marcada como **provisória**.
- **Sem nota:** o motivo é gravado para todos (`motivo_sem_nota`): função desconhecida, minutos desconhecidos, não jogou, menos de 90 minutos ou
  menos de dois números publicados.

## 4. Campo e mercado separados

| Medida | Onde | O que responde |
|---|---|---|
| Nota geral | `qualidade` | posição do jogador na régua do laboratório, com 60% de mercado |
| Qualidade esportiva medida | `qualidade_desempenho` | o que ele fez em campo, sem valor de mercado nem nível da liga |
| Índice de mercado | `ovr_reputacao` | colocação do valor dele na posição |

As três aparecem lado a lado na página do jogador e no dossiê do Scout.

## 5. Limites conhecidos

- **O mercado domina, por escolha.** A nota geral não deve ser vendida como "qualidade técnica pura". Para isso existe a qualidade esportiva medida.
- **A qualidade esportiva não desconta liga fraca.** Quem domina uma liga pequena aparece alto nela.
- **Ausência de valor ainda pode ajudar.** Titular sem valor de mercado recebe um piso pela colocação na própria liga; titular com valor muito
  baixo conhecido, não. Essa regra nasceu de um pedido do dono para a Série B e não foi mudada aqui (pendência TIL-34-P1-01).
- **Goleiros:** a nota descreve a temporada que passou. No teste com o passado ela não antecipou a seguinte (ρ 0,057, com zero no intervalo).
- **Validação:** no teste com o passado, a nota do laboratório anteviu a temporada seguinte (ρ 0,295) melhor que o valor de mercado sozinho (0,211)
  e que os minutos (0,175), e pior que a nota média publicada pela fonte externa (0,444). Essa medição usou a nota de desempenho do laboratório,
  **não a nota geral com 60% de mercado**. Os pesos 60/10/20/10 não têm prova fora da amostra (`docs/TIL_MODEL_VALIDATION.md`).

## 6. Provas

`tests/test_r34_metodologia.py` (pesos presos, soma 100%, grade que tenta trocar e não consegue, 1% dos dados alterado, mesma entrada → mesma nota) e
`tests/test_r34_cenarios_da_nota.py` (dado completo, parcial, sem valor, histórico curto, amostra minúscula, jovem, veterano, liga sem cobertura,
sem minutos, estatística impossível).
