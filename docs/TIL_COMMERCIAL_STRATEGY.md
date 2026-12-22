# TIL — Estratégia comercial (rodada 29, 22/12/2026)

> Documento de estudo. Nenhum preço foi testado com cliente e nenhuma disposição de pagar foi inventada.
> Os números de concorrentes vêm de páginas públicas consultadas em 22/12/2026 e, quando são estimativas de
> terceiros, estão marcados assim.

## 1. O problema caro e recorrente

Clubes de porte médio e pequeno (Série B/C/D, estaduais, América do Sul fora dos gigantes) contratam todo ano e,
em geral, sem um departamento de análise. O erro custa caro: salário de 1–3 anos, além do lugar no elenco.
O TIL ataca exatamente isso. O produto não é "mais estatística", é a **decisão de contratação com o porquê**:
- carência por função, não só por posição;
- 4 dimensões separadas (qualidade, encaixe, potencial, viabilidade);
- faixa de preço rotulada como estimativa;
- alternativas mais baratas;
- o que não sabemos (aceitação indeterminada, salário indeterminado).

## 2. Concorrência (o que se sabe publicamente)

| Produto | Preço público | Observação |
|---|---|---|
| Hudl Wyscout | Planos Gold/Diamond "sob consulta" ([Hudl](https://www.hudl.com/products/wyscout/pricing)); estimativas de terceiros €15–30 mil/ano por clube ([footballanalytics.ai](https://footballanalytics.ai/european-football-technology/european-football-scouting-platform-pricing) — concorrente, tratar com cautela) | Referência em vídeo + cobertura (1.000+ competições) |
| Hudl StatsBomb IQ | Sem preço público; contrato anual por nível de liga ([Hudl StatsBomb](https://www.hudl.com/products/statsbomb/platform)) | Filtros por função com 100+ métricas |
| SciSports | Página de preços com tier "Recruitment Essential" €899 (período não confirmado) ([SciSports](https://scisports.com/pricing)) | Recrutamento por dados |
| Football Analytics AI | €500/mês + €100 por usuário (página do próprio vendedor) | Único com preço aberto encontrado |
| [PFSA](https://thepfsa.co.uk/football-scouting-software/) | — | Lista de softwares (comparativo) |

**Lacuna real que o TIL pode ocupar.** As ferramentas grandes vendem DADOS e vídeo e deixam a decisão para o
analista do clube. Quem não tem analista não aproveita. O TIL entrega a decisão explicada e diz o que não sabe.

## 3. O que pode ser vendido legalmente HOJE (restrição dura)

As licenças das fontes mandam no plano comercial (`docs/LICENCAS.md`, `src/data_hub/license_policy.py`):
- **ESPN, FotMob e Transfermarkt são EXCLUDE.** Não podem ser revendidos nem expostos ao público. Uso pessoal e
  não comercial.
- **StatsBomb Open Data é HOLD.** Pede crédito e tem termos próprios; uso comercial precisa de confirmação.
- **openfootball/intl (CC0) e Wyscout público (CC BY 4.0, com crédito)** podem ser usados.

Consequência honesta: **um produto pago com os dados atuais não é legal**. O caminho é vender o MOTOR
(metodologia + software) com dados que o cliente traz ou licencia:
1. **TIL Free (vitrine):** metodologia, Academia, cobertura, demonstrações com dados abertos.
2. **TIL Scout/Recruitment "traga seus dados":** o clube conecta a própria licença (Wyscout/StatsBomb/Opta) ou
   envia CSV. O TIL faz o diagnóstico, o ranking contextual e o dossiê.
3. **Consultoria/relatório por janela:** relatório de recrutamento entregue (o clube licencia os dados, o TIL
   analisa). É o modelo de menor risco jurídico e o primeiro a testar.
4. **TIL Club/Enterprise (depois):** vários usuários, projetos, API. Exige hospedagem paga e contratos de dados.

## 4. Plano progressivo (sem promessa de receita)

| Etapa | Entrega | Pré-requisito | Métrica de sucesso |
|---|---|---|---|
| 0 | Vitrine pública + área do dono | Rodada 29 (vitrine) + dono tornar o app público | Site abre sem login nas páginas públicas |
| 1 | 3 relatórios de recrutamento gratuitos para clubes reais (com os dados do próprio clube) | Importador CSV/StatsBomb do cliente | Clube diz se usaria a recomendação; erro medido pelo backtest |
| 2 | Relatório pago por janela | Contrato simples + licença de dados do cliente | 1º pagamento |
| 3 | Assinatura "traga seus dados" | Contas por clube (isolamento), hospedagem própria (< R$100/mês só até ~poucos clubes) | Retenção na 2ª janela |
| 4 | Idiomas (EN/ES completos) e mercado sul-americano | i18n completo (hoje parcial) | Clientes fora do Brasil |

Preço: **não definido**. A referência pública mais próxima (Football Analytics AI, €500/mês; SciSports com tier
de €899) é para clubes europeus. Para Série B/C a disposição de pagar é desconhecida e precisa ser perguntada na
etapa 1, não chutada.

## 5. Riscos

- Licença de dados (principal). Sem dados licenciados não existe produto pago.
- Validação: o backtest das notas (docs/TIL_MODEL_VALIDATION.md) ainda precisa rodar na base real. Vender
  "recomendação científica" sem esse número seria propaganda enganosa.
- Infraestrutura grátis não aguenta clientes: o Streamlit Cloud grátis tem ~2,7 GB de memória e um app público.
- Dependência de uma pessoa (o dono) para operar o PC e as fontes.
