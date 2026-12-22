"""Política de licença por fonte para tudo que SAI pela API (matriz rota → acesso → fonte combinada na Mesa).

ALLOW                   pode ser publicado.
ALLOW_WITH_ATTRIBUTION  pode, com o crédito em `ATTRIBUTION`.
HOLD                    não sai até alguém conferir os termos (fonte boa, mas a licença de redistribuição não foi
                        verificada para uso público).
EXCLUDE                 não sai nunca pela API (sem contrato, uso pessoal, termos que proíbem redistribuição).

Fonte que não está na tabela (nova, desconhecida, vazia, simulada ou upload) é HOLD: falha fechada.
O app no PC do dono continua lendo tudo; isto só vale para a API (e para o site que lê dela).
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional

ALLOW, ATTRIB, HOLD, EXCLUDE = "ALLOW", "ALLOW_WITH_ATTRIBUTION", "HOLD", "EXCLUDE"

POLICY: Dict[str, str] = {
    "openfootball": ALLOW,          # CC0
    "intl": ALLOW,                  # CC0 (martj42/international_results) — fora da matriz original; CC0 como o openfootball
    "wyscout": ATTRIB,              # CC BY 4.0
    "statsbomb": HOLD,              # uso livre com crédito + Media Pack: conferir antes de publicar
    "api_football": HOLD,
    "football_data": HOLD,
    "cbf": HOLD,
    "fotmob": EXCLUDE,
    "espn": EXCLUDE,
    "transfermarkt": EXCLUDE,
    "understat": EXCLUDE,
    "fdcouk": EXCLUDE,
    "open_matchday": EXCLUDE,
    # rodada 29: MIT (Copyright (c) 2020 SkillCorner) — redistribuir exige manter o aviso; o README pede crédito
    "skillcorner": ATTRIB,
    # rodada 29: Metrica Sports sample-data NÃO tem licença declarada (GitHub: license = null; README só pede uso
    # "responsável" e reconhecimento da fonte) — sem licença explícita = HOLD (não integrada)
    "metrica": HOLD,
}

ATTRIBUTION: Dict[str, str] = {
    "wyscout": "Wyscout Public Dataset — Pappalardo et al., Scientific Data 6:236 (2019), CC BY 4.0.",
    "skillcorner": "Tracking: SkillCorner Open Data (github.com/SkillCorner/opendata), MIT — Copyright (c) 2020 SkillCorner.",
}

PUBLIC = (ALLOW, ATTRIB)


def level(source: Optional[str]) -> str:
    return POLICY.get(str(source or "").strip().lower(), HOLD)


def mode() -> str:
    """`TIL_API_FONTES=todas` libera tudo (API privada do dono); qualquer outro valor = só fontes públicas."""
    return "todas" if os.getenv("TIL_API_FONTES", "publicas").strip().lower() == "todas" else "publicas"


def allowed_sources() -> Optional[List[str]]:
    """Lista das fontes que podem sair, ou None quando o modo é `todas` (sem filtro)."""
    if mode() == "todas":
        return None
    return sorted(k for k, v in POLICY.items() if v in PUBLIC)


def sql_filter(column: str = "data_source") -> tuple[str, tuple]:
    """Trecho SQL para entrar no WHERE ANTES de COUNT/ORDER/LIMIT/OFFSET (a fonte barrada nunca ocupa vaga de página)."""
    allowed = allowed_sources()
    if allowed is None:
        return "", ()
    marks = ",".join("?" * len(allowed))
    return f"LOWER({column}) IN ({marks})", tuple(allowed)


def is_public(source: Optional[str]) -> bool:
    return allowed_sources() is None or level(source) in PUBLIC


# ============================================================== perfis do SITE (rodada 27y) e registro de licenças
# Perfil "B" (padrão) = site PRIVADO, só o dono: o mesmo uso pessoal e não comercial do PC. O app no site EXIGE uma trava
# (senha `TIL_SENHA` ou contas `TIL_CONTAS`) — sem ela não abre (`gate.require`).
# Perfil "A" = site PÚBLICO: a base publicada leva SÓ partidas de fontes ALLOW/ATTRIB (filtro por linha em
# `publicar_nucleo.build(profile="A")`), nenhum artefato derivado de fonte barrada e nenhuma atualização FotMob/ESPN.
PROFILE_PRIVATE, PROFILE_PUBLIC = "B", "A"


def site_profile() -> str:
    v = os.getenv("TIL_SITE_PERFIL", "")
    if not v:
        try:
            import streamlit as st

            v = str(st.secrets.get("TIL_SITE_PERFIL", "") or "")
        except Exception:
            v = ""
    return PROFILE_PUBLIC if v.strip().upper() in ("A", "PUBLICO", "PÚBLICO", "PUBLIC") else PROFILE_PRIVATE


def public_sources() -> List[str]:
    """Fontes que podem ir para um site PÚBLICO (independe do modo da API)."""
    return sorted(k for k, v in POLICY.items() if v in PUBLIC)


# O que cada fonte permite, em linguagem simples (tela "Fontes e licenças" e docs/LICENCAS.md).
REGISTRY: List[Dict[str, str]] = [
    {"fonte": "openfootball", "nome": "openfootball (football.json)", "licenca": "CC0 1.0 (domínio público)",
     "url": "https://github.com/openfootball", "uso": "resultados e calendários"},
    {"fonte": "intl", "nome": "International football results (martj42)", "licenca": "CC0 1.0",
     "url": "https://github.com/martj42/international_results", "uso": "jogos de seleções"},
    {"fonte": "wyscout", "nome": "Wyscout Public Dataset", "licenca": "CC BY 4.0 (exige crédito)",
     "url": "https://figshare.com/collections/Soccer_match_event_dataset/4415000", "uso": "lances 2017/18 e Copas"},
    {"fonte": "statsbomb", "nome": "StatsBomb Open Data", "licenca": "uso livre com crédito, termos próprios",
     "url": "https://github.com/statsbomb/open-data", "uso": "lances com coordenadas (lidos da fonte pública)"},
    {"fonte": "api_football", "nome": "API-Football", "licenca": "termos do plano (sem redistribuição)",
     "url": "https://www.api-football.com", "uso": "estatísticas 2022–2024"},
    {"fonte": "football_data", "nome": "football-data.org", "licenca": "termos do serviço",
     "url": "https://www.football-data.org", "uso": "resultados"},
    {"fonte": "cbf", "nome": "BrazilianFootball (dados da CBF)", "licenca": "não declarada",
     "url": "", "uso": "resultados do Brasil"},
    {"fonte": "fotmob", "nome": "FotMob", "licenca": "uso pessoal, não comercial; sem redistribuição",
     "url": "https://www.fotmob.com", "uso": "estatísticas, escalações, notas"},
    {"fonte": "espn", "nome": "ESPN", "licenca": "uso pessoal; sem redistribuição", "url": "https://www.espn.com",
     "uso": "resultados, resumos, elencos"},
    {"fonte": "transfermarkt", "nome": "Transfermarkt (via dcaribou)", "licenca": "termos do Transfermarkt",
     "url": "https://github.com/dcaribou/transfermarkt-datasets", "uso": "cadastro e valores"},
    {"fonte": "understat", "nome": "Understat", "licenca": "uso pessoal", "url": "https://understat.com", "uso": "xG"},
    {"fonte": "fdcouk", "nome": "football-data.co.uk", "licenca": "uso pessoal (pede para não redistribuir)",
     "url": "https://www.football-data.co.uk", "uso": "resultados e odds históricas"},
    {"fonte": "open_matchday", "nome": "open-matchday", "licenca": "não declarada", "url": "",
     "uso": "resultados"},
    {"fonte": "skillcorner", "nome": "SkillCorner Open Data", "licenca": "MIT (manter o aviso; crédito pedido)",
     "url": "https://github.com/SkillCorner/opendata", "uso": "tracking de 10 jogos da A-League 2024/25"},
    {"fonte": "metrica", "nome": "Metrica Sports sample-data", "licenca": "não declarada (pede reconhecimento)",
     "url": "https://github.com/metrica-sports/sample-data", "uso": "3 jogos anônimos com tracking e eventos (não integrada)"},
    {"fonte": "openligadb", "nome": "OpenLigaDB", "licenca": "ODbL 1.0 (atribuição + compartilhar igual)",
     "url": "https://www.openligadb.de", "uso": "resultados da Alemanha (não integrada)"},
]


def registry_rows(profile: Optional[str] = None) -> List[Dict[str, str]]:
    """Registro com o nível e se a fonte aparece no perfil pedido (padrão: o do site)."""
    prof = profile or site_profile()
    out = []
    for r in REGISTRY:
        lv = level(r["fonte"])
        shown = lv in PUBLIC if prof == PROFILE_PUBLIC else True
        out.append({**r, "nivel": lv, "no_site": "sim" if shown else "não",
                    "credito": ATTRIBUTION.get(r["fonte"], "")})
    return out


_SHORT = {r["fonte"]: r for r in REGISTRY}


def provenance_label(source: Optional[str], synced: Optional[str] = None) -> str:
    """SEARCH-PROVENANCE-CARD-001: 'Fonte · licença curta · atualizado em AAAA-MM-DD' para os cartões da busca.
    Fonte fora do registro aparece pelo próprio código, com 'licença não conferida' (nunca uma licença inventada)."""
    src = str(source or "").strip().lower()
    if not src:
        return ""
    r = _SHORT.get(src)
    name = (r["nome"].split(" (")[0] if r else src)
    lic = (r["licenca"].split(";")[0].split(" (")[0] if r else "licença não conferida")
    txt = f"{name} · {lic}"
    if synced:
        txt += f" · atualizado em {str(synced)[:10]}"
    return txt
