"""
Rodada 29 — PROVENIÊNCIA POR REGISTRO: um rótulo curto que diz de onde vem cada número e quanto confiar nele.

Classes (uma por registro; a de maior prioridade vence, na ordem abaixo):

  simulado       gerado por modelo do laboratório (nível SIMULATED) — não aconteceu.
  ausente        a fonte não traz o valor (lacuna; nunca zero).
  desatualizado  fonte de atualização diária sem jogo novo há mais de `freshness.LATE_DAYS` dias.
  inferido       deduzido por regra a partir de outro dado (ex.: acerto do passe da ESPN pela ação seguinte).
  estimado       aproximado por método declarado (ex.: posição do chute pela zona da narração; físico calculado do
                 tracking extrapolado).
  licenciado     veio com licença aberta explícita (CC0, CC BY, MIT, ODbL) — `license_policy` ALLOW/ATTRIB.
  oficial        do produtor/organizador do dado (`registry.SOURCES[...].official`), sem licença aberta conferida.
  público        lido de página/endpoint público sem contrato nem licença (ESPN, FotMob, Understat…) — uso pessoal.

Tudo é mapeado do que já existe: `license_policy` (licença), `registry.SOURCES` (official), nível SIMULATED, o
`source` gravado na linha (espn_narracao, espn_opta, skillcorner…) e `freshness` (dias sem jogo novo). Não grava nada.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.data_hub import license_policy as lic

CLASSES = ("simulado", "ausente", "desatualizado", "inferido", "estimado", "licenciado", "oficial", "público")

ICONS = {"simulado": "⚠️", "ausente": "⬜", "desatualizado": "⏳", "inferido": "🧮", "estimado": "≈",
         "licenciado": "📜", "oficial": "🏛️", "público": "🌐"}

LABELS = {"simulado": "simulado", "ausente": "ausente", "desatualizado": "desatualizado", "inferido": "inferido",
          "estimado": "estimado", "licenciado": "licenciado", "oficial": "oficial", "público": "público"}

DESCRIPTIONS = {
    "simulado": "gerado por modelo do laboratório — não é um jogo real",
    "ausente": "a fonte não traz este dado (lacuna, não é zero)",
    "desatualizado": "a fonte não recebe jogo novo há vários dias",
    "inferido": "deduzido por regra a partir de outro dado",
    "estimado": "aproximado por um método declarado",
    "licenciado": "fonte com licença aberta explícita",
    "oficial": "do produtor do dado, sem licença aberta conferida para redistribuir",
    "público": "página/endpoint público, sem contrato — uso pessoal",
}

# métodos conhecidos (o `source`/`method` gravado na linha) → classe + porquê
METHODS = {
    "espn_narracao": ("estimado", "posição aproximada pela zona narrada; sem xG"),
    "narracao": ("estimado", "posição aproximada pela zona narrada; sem xG"),
    "passe_deduzido": ("inferido", "acerto do passe deduzido pela ação seguinte (a ESPN não publica)"),
    "espn_opta_passe": ("inferido", "acerto do passe deduzido pela ação seguinte (a ESPN não publica)"),
    "tracking_fisico": ("estimado", "distância/velocidade calculadas pelo laboratório do tracking (posições "
                                    "extrapoladas quando o jogador está fora da imagem)"),
    "tracking_posse": ("estimado", "posse = % dos quadros com o time marcado em posse pela SkillCorner"),
    "minutos_sumula": ("estimado", "minutos pela súmula (titular até a troca; acréscimos não contam)"),
    "xa_lances": ("estimado", "xA estimado = xG do chute que veio do passe (não é o xA oficial)"),
}


@dataclass(frozen=True)
class Provenance:
    classe: str
    fonte: str
    motivo: str

    @property
    def icon(self) -> str:
        return ICONS.get(self.classe, "")

    def short(self) -> str:
        """'📜 licenciado · SkillCorner Open Data — fonte com licença aberta explícita'."""
        name = _source_name(self.fonte)
        return f"{self.icon} {LABELS[self.classe]}" + (f" · {name}" if name else "") + f" — {self.motivo}"


def _source_name(source: str) -> str:
    s = str(source or "").strip().lower()
    if not s:
        return ""
    for r in lic.REGISTRY:
        if r["fonte"] == s:
            return r["nome"].split(" (")[0]
    try:
        from src.data_hub.registry import SOURCES

        if s in SOURCES:
            return SOURCES[s].label.split(" (")[0]
    except Exception:
        pass
    return s


def base_source(source: Optional[str]) -> str:
    """'espn_narracao'/'espn_opta' → 'espn'; 'fotmob' → 'fotmob'."""
    s = str(source or "").strip().lower()
    for root in ("espn", "fotmob", "statsbomb", "skillcorner", "transfermarkt", "openplay"):
        if s.startswith(root):
            return root
    return s


def classify(source: Optional[str] = None, *, data_level: Optional[str] = None, method: Optional[str] = None,
             value_present: bool = True, days_since_game: Optional[int] = None) -> Provenance:
    """Classe de UM registro. `method` = o `source` gravado na linha (espn_narracao…) ou um método de METHODS."""
    src = base_source(source)
    if str(data_level or "").upper() == "SIMULATED" or src == "simulated":
        return Provenance("simulado", src, DESCRIPTIONS["simulado"])
    if not value_present:
        return Provenance("ausente", src, DESCRIPTIONS["ausente"])
    try:
        from src.data_hub.freshness import LATE_DAYS, LIVE_SOURCES
    except Exception:          # pragma: no cover
        LATE_DAYS, LIVE_SOURCES = 10, {"espn", "fotmob"}
    if src in LIVE_SOURCES and days_since_game is not None and days_since_game > LATE_DAYS:
        return Provenance("desatualizado", src, f"sem jogo novo há {int(days_since_game)} dias")
    for key in (str(method or "").lower(), str(source or "").lower()):
        if key in METHODS:
            cls, why = METHODS[key]
            return Provenance(cls, src, why)
    level = lic.level(src)
    if level in lic.PUBLIC:
        why = DESCRIPTIONS["licenciado"]
        if lic.ATTRIBUTION.get(src):
            why += f" (crédito: {lic.ATTRIBUTION[src]})"
        return Provenance("licenciado", src, why)
    official = False
    try:
        from src.data_hub.registry import SOURCES

        official = bool(SOURCES[src].official) if src in SOURCES else False
    except Exception:
        official = False
    if official:
        return Provenance("oficial", src, DESCRIPTIONS["oficial"])
    return Provenance("público", src, DESCRIPTIONS["público"])


def caption(source: Optional[str], **kw) -> str:
    """Texto pronto para `st.caption` (uma linha, sem HTML)."""
    p = classify(source, **kw)
    return "Proveniência: " + p.short()


def legend() -> str:
    return " · ".join(f"{ICONS[c]} {LABELS[c]} = {DESCRIPTIONS[c]}" for c in CLASSES)


def has_tracking_physical(ps) -> bool:
    """A tabela de números por jogador tem físico calculado do tracking (`metodo_fisico` no stats_json)?"""
    try:
        if ps is None or len(ps) == 0:
            return False
        if "metodo_fisico" in getattr(ps, "columns", []):
            return bool((ps["metodo_fisico"].astype(str) == "tracking_fisico").any())
        if "stats" in getattr(ps, "columns", []):
            return any(isinstance(s, dict) and s.get("metodo_fisico") == "tracking_fisico" for s in ps["stats"])
        if "stats_json" in getattr(ps, "columns", []):
            return bool(ps["stats_json"].astype(str).str.contains('"metodo_fisico":"tracking_fisico"').any())
    except Exception:
        return False
    return False
