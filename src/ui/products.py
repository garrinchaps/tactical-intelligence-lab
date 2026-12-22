"""Rodada 29 — menu agrupado em PRODUTOS. Só rótulo, agrupamento e ordem: as páginas, os `url_path` e os links
(`nav.sync_url`, `?v=…`) continuam os mesmos.

O que existe hoje em cada produto (conferido nas páginas):
* TIL Intelligence — Assistente e Buscar;
* Scout — Scout (o RECRUTAMENTO — janela de transferências, sugestões por perfil, dossiê — é parte do Scout; não há
  tela própria) e Rankings (só com TIL_MOSTRAR_RANKINGS=1);
* MatchLab — Comparar; a tela de cada jogo (pós-jogo) abre pela Busca ou por um clique;
* SquadLab — Escalação (pré-jogo contra o próximo rival, plano de jogo, carga recente);
* DataLab — Dados & Fontes (continua também no ⚙️ Bastidores);
* Academia — Início institucional, Academia, Cobertura e Demonstração (as páginas públicas da vitrine).
"""
from __future__ import annotations

from typing import Dict, List, Tuple

PRODUCTS: List[Dict] = [
    {"nome": "TIL Intelligence", "icone": "💬", "paginas": ["assistente", "buscar"]},
    {"nome": "Scout", "icone": "🎯", "paginas": ["scout", "rankings"],
     "nota": "Recrutamento (janela de transferências, sugestões, dossiê) fica dentro do Scout."},
    {"nome": "MatchLab", "icone": "🏟️", "paginas": ["comparar"],
     "nota": "Cada jogo (pós-jogo) abre pela Busca; o pré-jogo fica no SquadLab."},
    {"nome": "SquadLab", "icone": "📋", "paginas": ["escalacao"]},
    {"nome": "DataLab", "icone": "🗄️", "paginas": ["dados"]},
    {"nome": "Academia", "icone": "🎓", "paginas": ["academia", "cobertura", "demonstracao", "inicio"]},
]


def groups(pages: Dict[str, object], visible: List[str]) -> List[Tuple[Dict, List[object]]]:
    """[(produto, [páginas visíveis na ordem])]. Produto sem página visível some; chave sem página é ignorada."""
    out = []
    for prod in PRODUCTS:
        items = [pages[k] for k in prod["paginas"] if k in visible and pages.get(k) is not None]
        if items:
            out.append((prod, items))
    return out
