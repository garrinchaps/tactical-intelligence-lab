"""Rodada 30 — EQUIPE DE AGENTES do laboratório (central de inteligência do Chat e do Scout).

Cada agente tem responsabilidade, entrada, saída e critério de validação próprios e conversa com os outros por
mensagens estruturadas num quadro comum (`bus.Board`). Nenhum agente inventa dado: o que não está na base sai como
lacuna, e o Fiscalizador e o Auditor podem BARRAR uma recomendação. Tudo fica registrado (rastreável e reproduzível).

Agentes (src/intelligence/agents/team.py): Coordenador · Elenco · Mercado · Scout · Tático · Desempenho ·
Fiscalizador · Auditor. Entendimento da pergunta: `query.py`. Dados: `provider.py` (injetável nos testes).
"""
