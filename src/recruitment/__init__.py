"""
Rodada 29 — MOTOR DE CONTRATAÇÕES (Recrutamento).

Parte da NECESSIDADE do clube, não de um ranking por nota:

1. `needs`        — diagnóstico do elenco antes de qualquer nome (posição, profundidade, idade, dependência, FUNÇÕES);
2. `profile`      — perfil de busca editável (posição, função, idade, verba, tipo de negociação, objetivo…);
3. `dimensions`   — quatro dimensões INDEPENDENTES (qualidade, adequação tática, potencial, viabilidade), cada uma
                    com valor 0–100 ou None, indicadores, evidência e confiança separada;
4. `decide`       — índice contextual que não esconde as dimensões (pontos por dimensão, confiança, sensibilidade);
5. `alternatives` — alternativas ao alvo e oportunidades de mercado.

Reaproveita o Scout (engine/overall/potential/roles/affinity) — não substitui a nota oficial do jogador.
Votos 👍/👎 são NOTA HUMANA separada: nunca mudam qualidade, potencial nem posição no ranking.
Documentação: docs/TIL_RECRUITMENT_ENGINE.md.
"""
