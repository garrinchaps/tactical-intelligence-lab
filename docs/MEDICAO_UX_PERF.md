# Medição de velocidade — UX-PERF-004a (rodada 27y)

Proposta da Mesa (ChatGPT/Gemini/Claude): antes de mexer em mais telas, separar duas causas de lentidão:

1. **código pesado para carregar** (bibliotecas grandes importadas logo de cara) — medido por
   `python -m src.tools.medir_imports`;
2. **consulta lenta ao banco** — já medida em `data/perf.jsonl` (Bastidores › Sistema › Velocidade) e em
   `python -m src.tools.diagnostico_lentidao`.

## Como medir

```bash
python -m src.tools.medir_imports                      # todas as telas, um processo novo por tela
python -m src.tools.medir_imports --telas scout,squad
python -m src.tools.medir_imports --json medicao.json
```

Não abre o banco nem a rede. Tela acima de 1,5 s aparece marcada como "lenta".

## Primeira medição (container de desenvolvimento, Linux, 05/12/2026)

| Tela | Antes | Depois |
|---|---|---|
| Assistente (`assistant`) | 12,7 s (1ª abertura, disco frio) | 0,74 s |
| Centro da partida (`match_center`) | 4,5 s | 2,0 s |
| Demais 29 telas | — | 0,6–1,7 s |

Causa: `report_builder` e `diagnostic_engine` importavam o scikit-learn e o XGBoost no topo do arquivo (agrupamento
espacial e classificador de posse), mesmo quando a pergunta não usava nada disso. Agora essas bibliotecas só carregam
quando o recurso é chamado (`__getattr__` preguiçoso; o comportamento é o mesmo e os testes antigos passam).

## O que esta medição NÃO mede
- o tempo das consultas e dos cálculos depois que a tela abre (ver `data/perf.jsonl`);
- o PC do usuário (Windows, HD × SSD) — rodar o comando lá e comparar;
- várias pessoas ao mesmo tempo no site.

Próximo passo (UX-PERF-004b, depende desta): medir no PC e atacar as telas que ainda passarem de 1,5 s.
