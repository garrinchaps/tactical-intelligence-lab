# Rodada 29 — Recrutamento (Agentes 01+02+14: direção de scout, scouting por posição, mercado)

## Diagnóstico (antes)

- O Scout ordenava pela nota da indicação (`engine.recommend` → `score_scout`). Essa nota já misturava qualidade,
  viabilidade, compatibilidade, sinergia e urgência numa conta só (`SCOUT_WEIGHTS`). As partes eram mostradas no
  dossiê, mas a lista era um ranking único por nota.
- A carência era sempre de **posição** (`diagnosis["necessidades"]`). O catálogo de 42 funções (`roles.py`) existia
  só no Comparar e na página do jogador e não entrava no diagnóstico do elenco.
- Os votos 👍/👎 mexiam na ordem: `apply_votes` somava +3 por voto líquido, com teto de ±9, e reordenava a lista.
- Potencial, valor de mercado e preço apareciam perto um do outro, sem uma separação explícita. O salário nunca é
  conhecido.

## O que foi feito

- `src/recruitment/` com cinco módulos:
  - `needs.py`: diagnóstico por posição e por função, necessidades editáveis;
  - `profile.py`: `SearchProfile`;
  - `dimensions.py`: dimensões A/B/C/D, preço em faixa, aceitação, disponibilidade, risco;
  - `decide.py`: índice, faixas de confiança, sensibilidade ±25%, explicação, sem duplicata de pessoa;
  - `alternatives.py`: alternativas e oportunidade de mercado.
- A aba **🎯 Recrutamento** ficou em 2º lugar no Scout, montada só quando aberta. O fluxo é: diagnóstico →
  necessidades editáveis (`st.data_editor`) → perfil num `st.form` → ranking com as 4 dimensões em colunas, índice,
  confiança e ⚠️ de lacuna → dossiê com a decomposição, a faixa de preço, salário e aceitação indeterminados, o risco
  e as alternativas.
- Votos fora da nota: `engine.apply_votes` só registra os votos (`votos_scout`, `nota_humana`). A ordem fica a da nota
  e é estável. O texto do voto na tela foi trocado.
- Documento de referência: `docs/TIL_RECRUITMENT_ENGINE.md`.

## O que foi preservado

- Overall, potencial, nota da indicação, `recommend`, Top 5, Busca manual, Joias e Planejamento continuam como
  estavam (a única mudança é o voto).
- O motor reaproveita:
  - `roles.fit`, `roles.reference` e `roles.best_roles`;
  - `engine.depth_status` e `engine.transfer_realism`, que já incluem `market_flow`, `star_gap` e a rivalidade de
    `affinity`;
  - `potential.py`, pelas colunas `potencial` e `potencial_confianca_pct`;
  - `formations.fit`.
- O motor não grava nada no banco.

## Defeitos achados

1. O voto alterava a ordem e a nota (corrigido; foi pedido do dono).
2. Não existia carência de função. Um elenco com 4 laterais defensivos aparecia como "profundo" sem nenhuma ressalva.
3. Um jogador com poucos minutos e percentil alto podia subir no Top 5 antigo: a nota usa a qualidade com
   encolhimento, mas não há faixa de confiança. No Recrutamento, ele vai para a faixa "baixa confiança", abaixo de
   todos os recomendáveis.

## Testes

`tests/test_r29_recrutamento.py`, 21 testes com dados sintéticos:
- poucos minutos;
- jogador sem estatísticas;
- orçamento;
- potencial ≠ capacidade;
- valor de mercado ≠ preço;
- aceitação nunca numérica;
- voto não muda a ordem (Recrutamento e Scout);
- carência de função com 4 laterais;
- mesma pessoa uma vez;
- liga mais forte não favorece sozinha;
- sensibilidade, dimensão ausente, alternativas, próprio clube e idade, característica sem número, perfil inválido,
  edição das necessidades;
- a aba abre pelo AppTest do Streamlit.

Os testes falham sem esta rodada: o pacote não existia, e os testes de voto falham no `apply_votes` antigo.

Testes antigos ajustados porque esperavam o efeito do voto:
- `test_r28v_scout.py::test_reconciliacao_inclui_votos`: agora espera que não haja ajuste "votos";
- `test_r28v_scout.py::test_revisao_voto_nao_inventa_nota_para_quem_nao_tem`: a nota continua 60;
- `test_day47_r20.py::test_votes_reorder_without_removing`, renomeado para `test_votes_do_not_reorder_nor_remove`;
- `test_scout_votes.py::test_apply_votes_keeps_valid_pairs_and_ignores_malformed_feedback`: a nota não muda.

## Pendências

- Calibrar pesos e limiares com um histórico real de contratações (não existe na base).
- Testar no PC com a base real: tempo da aba e se as funções detectadas batem com o olho do treinador.
- Percentis ajustados pelo nível da liga.
- Dependência pela participação em gols.
- Salário e aceitação: só com uma fonte nova (paga ou manual).
- Ligar o perfil do Recrutamento ao "Adicionar ao plano" do Planejamento (hoje o dossiê não tem esse botão).
