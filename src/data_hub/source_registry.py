"""
Rodada 29 — REGISTRO DE FONTES estruturado (a versão legível está em docs/TIL_DATA_SOURCE_REGISTRY.md).

Não duplica `license_policy.REGISTRY`: cada registro aqui é o de lá (fonte, nome, licença, url, uso) ACRESCIDO dos
campos operacionais — responsável, termos, método de acesso, frequência, cobertura, histórico, tipos de dado,
limitações, custo e status operacional. O nível de publicação continua vindo de `license_policy.level` (uma regra só).

Status operacional (o que acontece HOJE no laboratório):
  ativa            conector ligado e respondendo
  manual           conector existe, roda só quando o dono pede (ou depende de arquivo local)
  fechada          a fonte recusa o acesso (401/403) — não contornar
  fora do ar       a fonte está indisponível
  não integrada    registrada para decisão; nenhum conector
  biblioteca       não é fonte de dado (ferramenta de leitura)

Licenças conferidas em 22/12/2026 (páginas oficiais/arquivos LICENSE); quem não declarou licença fica "não declarada".
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.data_hub import license_policy as lic

FIELDS = ("fonte", "nome", "responsavel", "licenca", "termos", "acesso", "frequencia", "cobertura", "historico",
          "tipos", "limitacoes", "custo", "status", "url", "uso", "nivel")

# Campos operacionais por fonte (o que não cabe em license_policy.REGISTRY).
DETAILS: Dict[str, Dict[str, str]] = {
    "openfootball": dict(responsavel="comunidade openfootball (Gerald Bauer)", termos="CC0 1.0",
                         acesso="cópia git local / JSON no GitHub", frequencia="semanal (bases históricas)",
                         cobertura="dezenas de ligas", historico="várias décadas", tipos="resultados, gols, escalações (parcial)",
                         limitacoes="sem estatísticas", custo="grátis", status="ativa"),
    "intl": dict(responsavel="Mart Jürisoo (martj42)", termos="CC0 1.0", acesso="CSV no GitHub", frequencia="semanal",
                 cobertura="seleções", historico="desde 1872", tipos="resultados, autores dos gols",
                 limitacoes="só placar", custo="grátis", status="ativa"),
    "wyscout": dict(responsavel="Pappalardo et al. / Wyscout", termos="CC BY 4.0 (citar o artigo)",
                    acesso="arquivos do figshare", frequencia="estática", cobertura="5 ligas 2017/18 + Copas 2018 e Euro 2016",
                    historico="2016–2018", tipos="eventos com coordenadas", limitacoes="só esse recorte",
                    custo="grátis", status="manual"),
    "statsbomb": dict(responsavel="StatsBomb (Hudl)", termos="StatsBomb Public Data User Agreement (LICENSE.pdf) — "
                      "crédito 'StatsBomb' + logo do Media Pack", acesso="JSON no GitHub / cópia local",
                      frequencia="quando a StatsBomb publica", cobertura="competições escolhidas (Copas, ligas, femininas)",
                      historico="desde a década de 1970 (jogos escolhidos)",
                      tipos="eventos com coordenadas, escalações, 360 (selecionados: three-sixty/)",
                      limitacoes="recorte escolhido pela StatsBomb; 360 só em parte dos jogos; termos de redistribuição "
                                 "pública não conferidos (HOLD)", custo="grátis", status="ativa"),
    "api_football": dict(responsavel="API-Sports", termos="termos do plano", acesso="API com chave",
                         frequencia="manual (100 req/dia)", cobertura="muitas ligas", historico="plano grátis: 2022–2024",
                         tipos="estatísticas, escalações, números por jogador", limitacoes="cota; sem ?ids= no grátis",
                         custo="grátis limitado; Pro ≈ US$ 19/mês", status="manual"),
    "football_data": dict(responsavel="Daniel Freitag (football-data.org)", termos="termos do serviço (redistribuição: "
                          "consultar o autor)", acesso="API com chave (token grátis)", frequencia="manual",
                          cobertura="grátis: 12 competições", historico="temporada atual (10 temporadas no ML Pack)",
                          tipos="resultados, calendário, classificação; escalações/estatísticas só pagos",
                          limitacoes="placar atrasado no grátis; 10 chamadas/min",
                          custo="grátis; €12–€199/mês; estatísticas +€15/mês", status="manual"),
    "cbf": dict(responsavel="BrazilianFootball/Data (súmulas da CBF)", termos="MIT no repositório", acesso="arquivos locais",
                frequencia="estática", cobertura="Série A–D e Copa do Brasil", historico="2013–2025",
                tipos="resultados, gols, cartões, árbitro", limitacoes="sem estatísticas", custo="grátis", status="manual"),
    "fotmob": dict(responsavel="FotMob", termos="sem contrato; uso pessoal", acesso="JSON do site (fechado)",
                   frequencia="—", cobertura="~100 competições (o que já está na base)", historico="até 5 temporadas",
                   tipos="estatísticas, escalações, xG, notas, chutes", limitacoes="HTTP 401 desde 12/2026 — não contornar",
                   custo="—", status="fechada"),
    "espn": dict(responsavel="ESPN", termos="sem contrato; uso pessoal", acesso="JSON público (site + API core)",
                 frequencia="diária (robô do site e PC)", cobertura="~52 ligas", historico="temporadas recentes",
                 tipos="resultados, estatísticas, escalações, ficha Opta por jogador, chutes com xG, lances (ligas com "
                       "cobertura completa)", limitacoes="acerto do passe deduzido; sem físico", custo="grátis",
                 status="ativa"),
    "transfermarkt": dict(responsavel="dcaribou/transfermarkt-datasets (dados do Transfermarkt)",
                          termos="termos do Transfermarkt", acesso="CSV do dataset", frequencia="semanal",
                          cobertura="ligas principais", historico="vários anos",
                          tipos="cadastro, valores de mercado, contratos, transferências, aparições",
                          limitacoes="cobertura menor fora das ligas grandes", custo="grátis", status="ativa"),
    "understat": dict(responsavel="Understat", termos="uso pessoal", acesso="site", frequencia="—",
                      cobertura="6 ligas", historico="desde 2014/15", tipos="xG por jogo e por chute",
                      limitacoes="site fora do ar desde 16/11/2026", custo="grátis", status="fora do ar"),
    "fdcouk": dict(responsavel="football-data.co.uk", termos="uso pessoal (pede para não redistribuir)", acesso="CSV",
                   frequencia="diária/semanal", cobertura="22 divisões + extras", historico="1993–hoje",
                   tipos="resultados, estatísticas de equipe (ligas principais), odds", limitacoes="ligas extras só placar",
                   custo="grátis", status="ativa"),
    "open_matchday": dict(responsavel="oladeeayo/open-matchday", termos="não declarada", acesso="JSON no GitHub",
                          frequencia="semanal", cobertura="dezenas de competições", historico="temporada atual",
                          tipos="resultados", limitacoes="compilação de outras fontes", custo="grátis", status="ativa"),
    "skillcorner": dict(responsavel="SkillCorner", termos="MIT (Copyright (c) 2020 SkillCorner): manter o aviso; "
                        "o README pede crédito", acesso="JSON/JSONL no GitHub (tracking em Git LFS, ~90 MB por jogo)",
                        frequencia="estática (a SkillCorner troca o pacote de vez em quando)",
                        cobertura="10 jogos da A-League (Austrália) 2024/25", historico="2024/25",
                        tipos="tracking 10 quadros/s (jogadores + bola), escalações, minutos, eventos dinâmicos, fases",
                        limitacoes="tracking por transmissão (posição extrapolada fora da imagem); ~97% das identidades "
                                   "corretas; só 10 jogos", custo="grátis", status="manual"),
    "metrica": dict(responsavel="Metrica Sports", termos="sem licença declarada (GitHub license = null); README: uso "
                    "responsável e reconhecimento da fonte em uso público", acesso="CSV/JSON/EPTS no GitHub",
                    frequencia="estática", cobertura="3 jogos ANÔNIMOS (sem times/jogadores/competição)", historico="—",
                    tipos="tracking + eventos sincronizados", limitacoes="sem licença explícita; anônimos (não ligam a "
                    "nenhum jogo real)", custo="grátis", status="não integrada"),
    "openligadb": dict(responsavel="OpenLigaDB (projeto comunitário)", termos="ODbL 1.0 (openligadb.de/lizenz)",
                       acesso="API JSON sem chave", frequencia="—", cobertura="Alemanha (Bundesliga e outras)",
                       historico="várias temporadas", tipos="resultados, gols", limitacoes="ODbL exige atribuição e que "
                       "a base derivada publicada siga a mesma licença", custo="grátis", status="não integrada"),
}

# Fontes que não são de partida (registradas para decisão)
EXTRA: List[Dict[str, str]] = [
    {"fonte": "statsbomb_360", "nome": "StatsBomb 360 (parte do StatsBomb Open Data)",
     "licenca": "a mesma do StatsBomb Open Data", "url": "https://github.com/statsbomb/open-data/tree/master/data/three-sixty",
     "uso": "posição dos jogadores visíveis no quadro de cada evento", "responsavel": "StatsBomb (Hudl)",
     "termos": "StatsBomb Public Data User Agreement", "acesso": "JSON no GitHub (three-sixty/)", "frequencia": "estática",
     "cobertura": "jogos escolhidos (ex.: Copa 2022, Euro 2020/2024)", "historico": "2020–", "tipos": "quadros 360 por evento",
     "limitacoes": "não é tracking contínuo (só o quadro do evento); já lido pelo conector StatsBomb (has_360_data)",
     "custo": "grátis", "status": "ativa", "politica": "statsbomb"},
    {"fonte": "kloppy", "nome": "kloppy (PySport)", "licenca": "BSD-3-Clause", "url": "https://github.com/PySport/kloppy",
     "uso": "biblioteca que lê tracking/eventos de vários provedores", "responsavel": "PySport",
     "termos": "BSD-3-Clause", "acesso": "pacote Python", "frequencia": "—", "cobertura": "—", "historico": "—",
     "tipos": "—", "limitacoes": "não traz dados; adicionaria dependência — NÃO adotada (leitura própria em "
     "sources/skillcorner.py basta)", "custo": "grátis", "status": "biblioteca", "politica": ""},
]


def records() -> List[Dict[str, str]]:
    """Registro completo: license_policy.REGISTRY + DETAILS + EXTRA, com o nível de publicação de license_policy."""
    out = []
    for r in lic.REGISTRY:
        d = {**{k: "" for k in FIELDS}, **r, **DETAILS.get(r["fonte"], {})}
        d["nivel"] = lic.level(r["fonte"])
        if not d["status"]:
            d["status"] = "manual"
        out.append(d)
    for r in EXTRA:
        d = {**{k: "" for k in FIELDS}, **r}
        d["nivel"] = lic.level(r.get("politica") or r["fonte"]) if r.get("politica") else "—"
        d.pop("politica", None)
        out.append(d)
    return out


def get(fonte: str) -> Optional[Dict[str, str]]:
    return next((r for r in records() if r["fonte"] == str(fonte).lower()), None)


def missing_fields() -> Dict[str, List[str]]:
    """Fonte → campos vazios (para o teste garantir que nenhum registro ficou pela metade)."""
    req = ("responsavel", "licenca", "termos", "acesso", "cobertura", "tipos", "limitacoes", "custo", "status")
    return {r["fonte"]: [k for k in req if not str(r.get(k) or "").strip()] for r in records()
            if any(not str(r.get(k) or "").strip() for k in req)}
