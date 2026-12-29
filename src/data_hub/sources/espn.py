"""
ESPN — feed JSON público (NÃO oficial, sem documentação, DESATIVADO por padrão).

Cobre jogos atuais de muitas ligas (Brasileirão A/B, Copa do Brasil, Libertadores,
Sul-Americana, ligas europeias...) com placar, estatísticas dos times, escalações e
lances principais. Por ser um endpoint não documentado, pode mudar sem aviso, e o uso
deve respeitar os termos da ESPN: só pessoal/acadêmico, com baixa frequência (1 req/2 s)
e cache. Ativar em .env: ENABLE_ESPN_PUBLIC_FEED=true
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.data_hub.boxscore import ESPN_MAP, stat_row
from src.data_hub.db import DataHubDB
from src.data_hub.http import ClientRefused, PoliteHttpClient, SourceUnavailable, count_error
from src.data_hub.registry import DataLevel, to_internal_id

BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"

# v36 (B1) — cobertura em duas prioridades; códigos VALIDADOS contra a ESPN em 16/11/2026 (pedido por ano). Antes:
# não foram conferidos (a sessão na nuvem não alcança a ESPN). Código que a ESPN recusar (400/404) é pulado e a recusa
# fica lembrada por 7 dias — nada é dado como "integrado" sem ter devolvido jogos de verdade.
PRIORITY_A: Dict[str, str] = {   # Brasil, profundidade máxima
    "bra.1": "Brasileirão Série A", "bra.2": "Brasileirão Série B", "bra.3": "Brasileirão Série C",
    "bra.copa_do_brazil": "Copa do Brasil", "bra.supercopa": "Supercopa do Brasil",
    "bra.copa_do_nordeste": "Copa do Nordeste",
    "bra.camp.paulista": "Paulistão", "bra.camp.carioca": "Carioca",
    "bra.camp.mineiro": "Mineiro", "bra.camp.gaucho": "Gaúcho",
}
PRIORITY_B: Dict[str, str] = {   # exterior seletivo
    "conmebol.libertadores": "CONMEBOL Libertadores", "conmebol.sudamericana": "CONMEBOL Sul-Americana",
    "conmebol.recopa": "Recopa Sul-Americana", "arg.1": "Liga Profesional (ARG)", "uru.1": "Uruguai",
    "chi.1": "Chile", "col.1": "Colômbia", "par.1": "Paraguai",
    "ecu.1": "Equador", "per.1": "Peru", "bol.1": "Bolívia",
    "conmebol.america": "Copa América", "fifa.worldq.conmebol": "Eliminatórias CONMEBOL",
    "uefa.champions": "UEFA Champions League", "uefa.europa": "UEFA Europa League",
    "uefa.europa.conf": "UEFA Conference League", "eng.1": "Premier League", "eng.2": "Championship",
    "esp.1": "La Liga", "esp.2": "La Liga 2", "ger.1": "Bundesliga", "ger.2": "2. Bundesliga",
    "ita.1": "Serie A", "ita.2": "Serie B (ITA)", "fra.1": "Ligue 1", "fra.2": "Ligue 2",
    "ned.1": "Eredivisie", "por.1": "Primeira Liga", "bel.1": "Bélgica", "tur.1": "Turquia",
    "sco.1": "Escócia", "uefa.euro": "Eurocopa", "uefa.nations": "Nations League",
    "usa.1": "MLS", "mex.1": "Liga MX", "concacaf.leagues.cup": "Leagues Cup",
    "afc.champions": "Champions Asiática", "jpn.1": "J1 League", "kor.1": "K League",
    "ksa.1": "Saudi Pro League", "caf.champions": "CAF Champions League",
    "aus.1": "A-League", "fifa.world": "Copa do Mundo", "fifa.cwc": "Mundial de Clubes",
    # rodada 28o: a final do Mundial de dezembro é a Copa Intercontinental da FIFA (slug próprio na ESPN) — o próximo
    # jogo do PSG não aparecia; e as copas nacionais da Europa (o calendário do clube ficava só com a liga)
    "fifa.intercontinental_cup": "Copa Intercontinental da FIFA", "uefa.super_cup": "Supercopa da UEFA",
    "eng.fa": "FA Cup", "eng.league_cup": "Copa da Liga Inglesa", "esp.copa_del_rey": "Copa do Rei",
    "ita.coppa_italia": "Copa da Itália", "ger.dfb_pokal": "Copa da Alemanha", "fra.coupe_de_france": "Copa da França",
}
LEAGUES: Dict[str, str] = {**PRIORITY_A, **PRIORITY_B}
# validado em 16/11/2026 (pedido por ano): fora da ESPN → bra.supercopa, kor.1; Série C 2026 vem vazia
for _bad in ("bra.supercopa", "kor.1"):
    LEAGUES.pop(_bad, None)
    PRIORITY_A.pop(_bad, None)
    PRIORITY_B.pop(_bad, None)
# ordem dos resumos (estatísticas + escalações): Brasil e Europa principal primeiro
SUMMARY_PRIORITY = [  # rodada 28o, ordem pedida: Brasil inteiro → 5 grandes ligas → Champions/Libertadores/Sul-Americana →
    "bra.1", "bra.2", "bra.copa_do_brazil", "bra.3", "bra.copa_do_nordeste", "bra.camp.paulista", "bra.camp.carioca",
    "bra.camp.mineiro", "bra.camp.gaucho",                                                    # … Brasil
    "eng.1", "esp.1", "ita.1", "ger.1", "fra.1",                                              # … 5 grandes
    "uefa.champions", "conmebol.libertadores", "conmebol.sudamericana", "fifa.intercontinental_cup", "fifa.cwc",
    "uefa.europa", "uefa.europa.conf", "por.1", "ned.1", "arg.1", "usa.1", "mex.1", "ksa.1", "eng.2",  # … as 20 mais
    "esp.2", "ita.2", "ger.2", "fra.2", "bel.1", "tur.1", "sco.1", "uefa.nations", "fifa.world",    # relevantes
    "uefa.super_cup", "conmebol.recopa", "eng.fa", "esp.copa_del_rey", "ita.coppa_italia", "ger.dfb_pokal",
    "fra.coupe_de_france", "eng.league_cup", "col.1", "chi.1", "uru.1", "par.1", "ecu.1", "per.1"]
# rodada 28n: elencos de TODAS as ligas nacionais de clubes que a ESPN cobre (a FotMob fechou — o elenco da ESPN
# passa a ser a fonte de nascimento/cidadania de quem estava com "None"). Copas e seleções ficam de fora.
ROSTER_LEAGUES = ["bra.1", "bra.2", "bra.3", "arg.1", "uru.1", "chi.1", "col.1", "par.1", "ecu.1", "per.1", "bol.1",
                  "eng.1", "eng.2", "esp.1", "esp.2", "ger.1", "ger.2", "ita.1", "ita.2", "fra.1", "fra.2", "ned.1",
                  "por.1", "bel.1", "tur.1", "sco.1", "usa.1", "mex.1", "jpn.1", "ksa.1", "aus.1"]
LEAGUE_NAMES = {k: v.replace("", "") for k, v in LEAGUES.items()}


class EspnProvider:
    source = "espn"

    def __init__(self, db: DataHubDB, enabled: Optional[bool] = None):
        self.db = db
        # v36: a ESPN virou a fonte principal da temporada atual (2025/2026); ligada por padrão, desligável no .env
        flag = os.getenv("ENABLE_ESPN_PUBLIC_FEED", "true") if enabled is None else str(enabled)
        self._enabled = flag.strip().lower() in ("1", "true", "sim", "yes")
        self.client = PoliteHttpClient("espn", db=db, min_interval_s=1.0)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _get(self, url: str, params: Dict[str, Any], max_age_s: Optional[float]) -> Dict[str, Any]:
        if not self.enabled:
            raise SourceUnavailable("Feed público da ESPN desativado (ENABLE_ESPN_PUBLIC_FEED=false).")
        return self.client.get_json(url, params=params, max_age_s=max_age_s)

    # ----------------------------------------------------------------- parse
    @staticmethod
    def parse_scoreboard_event(ev: Dict[str, Any], league: str, include_live: bool = False) -> Optional[Dict[str, Any]]:
        if not str(ev.get("id") or "").strip().isdigit():   # rodada 19: item sem id (ESPN mudou algo) é pulado, não derruba
            return None
        comp = (ev.get("competitions") or [{}])[0]
        status = ((comp.get("status") or ev.get("status") or {}).get("type") or {})
        live = status.get("state") == "in" or str(status.get("name", "")).upper() in (
            "STATUS_IN_PROGRESS", "STATUS_HALFTIME", "STATUS_FIRST_HALF", "STATUS_SECOND_HALF", "STATUS_EXTRA_TIME")
        if not status.get("completed") and not (include_live and live):
            return None
        sides = {c.get("homeAway"): c for c in comp.get("competitors", [])}
        home, away = sides.get("home", {}), sides.get("away", {})
        return {
            "match_id": to_internal_id("espn", int(ev["id"])),
            "source_match_id": str(ev["id"]),
            "competition_name": LEAGUE_NAMES.get(league, league),
            "season_name": str((ev.get("season") or {}).get("year") or (ev.get("date") or "")[:4]),
            "season_id": int((ev.get("season") or {}).get("year") or 0),
            "match_date": (ev.get("date") or "")[:10],
            "home_team_name": (home.get("team") or {}).get("displayName", ""),
            "away_team_name": (away.get("team") or {}).get("displayName", ""),
            "home_team_id": int((home.get("team") or {}).get("id") or 0),
            "away_team_id": int((away.get("team") or {}).get("id") or 0),
            "home_score": int(home["score"]) if str(home.get("score", "")).isdigit() else None,
            "away_score": int(away["score"]) if str(away.get("score", "")).isdigit() else None,
            "stadium_name": ((comp.get("venue") or {}).get("fullName") or ""),
            "status": "FT" if status.get("completed") else "LIVE",
            "data_source": "espn",
            "data_level": DataLevel.RESULT,
            "extra": {"espn_league": league},
        }

    @staticmethod
    def parse_summary(summary: Dict[str, Any], league: str, event_id: int) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        header = summary.get("header") or {}
        comp = (header.get("competitions") or [{}])[0]
        sides = {c.get("homeAway"): c for c in comp.get("competitors", [])}
        home, away = sides.get("home", {}), sides.get("away", {})
        record = {
            "match_id": to_internal_id("espn", int(event_id)),
            "source_match_id": str(event_id),
            "competition_name": LEAGUE_NAMES.get(league, league),
            "season_name": str((header.get("season") or {}).get("year") or (comp.get("date") or "")[:4]),
            "match_date": (comp.get("date") or "")[:10],
            "home_team_name": (home.get("team") or {}).get("displayName", ""),
            "away_team_name": (away.get("team") or {}).get("displayName", ""),
            "home_score": int(home["score"]) if str(home.get("score", "")).isdigit() else None,
            "away_score": int(away["score"]) if str(away.get("score", "")).isdigit() else None,
            "stadium_name": (((summary.get("gameInfo") or {}).get("venue") or {}).get("fullName") or ""),
            "status": "FT",
            "data_source": "espn",
            "extra": {"espn_league": league},
        }
        box: Dict[str, Any] = {"team_stats": [], "lineups": [], "timeline": [], "player_stats": []}
        for t in (summary.get("boxscore") or {}).get("teams", []) or []:
            team = (t.get("team") or {}).get("displayName", "")
            for s in t.get("statistics", []) or []:
                key = ESPN_MAP.get(s.get("name"))
                row = stat_row(team, key, s.get("displayValue", s.get("value"))) if key else None
                if row:
                    box["team_stats"].append(row)
        from src.data_hub import minutes as MIN

        st_type = (comp.get("status") or header.get("status") or {}).get("type") or {}
        end = MIN.match_end(" ".join(str(st_type.get(k) or "") for k in ("detail", "shortDetail", "name")))
        for r in summary.get("rosters", []) or []:
            team = (r.get("team") or {}).get("displayName", "")
            formation = r.get("formation") or ""
            # rodada 28r: o resumo não traz minutos — calculados pela súmula (titular/entrada/saída/vermelho)
            mins = MIN.from_espn_roster(r.get("roster", []) or [], end)
            for p in r.get("roster", []) or []:
                ath = p.get("athlete") or {}
                if not ath.get("displayName"):
                    continue
                pos = p.get("position") or {}
                box["lineups"].append({
                    "team_name": team, "player_name": ath["displayName"], "shirt_number": str(p.get("jersey") or ""),
                    "position": pos.get("abbreviation") or pos.get("displayName") or "",
                    "is_starter": 1 if p.get("starter") else 0, "formation": formation, "coach": "",
                })
                stats = {s.get("name"): s.get("value") for s in p.get("stats", []) or [] if s.get("name")}
                if stats:
                    box["player_stats"].append({"team_name": team, "player_name": ath["displayName"],
                                                "position": pos.get("abbreviation") or "",
                                                "minutes": mins.get(ath["displayName"]),
                                                "rating": None, "stats": stats})
        for ke in summary.get("keyEvents", []) or []:
            clock = (ke.get("clock") or {}).get("displayValue", "") or ""
            digits = clock.replace("'", "").split("+")
            minute = int(digits[0]) if digits and digits[0].strip().isdigit() else None
            extra = int(digits[1]) if len(digits) > 1 and digits[1].strip().isdigit() else None
            parts = [((x.get("athlete") or {}).get("displayName") or "") for x in ke.get("participants", []) or []]
            box["timeline"].append({
                "minute": minute, "extra_minute": extra, "team_name": (ke.get("team") or {}).get("displayName", ""),
                "player_name": parts[0] if parts else "", "related_player": parts[1] if len(parts) > 1 else "",
                "event_type": ((ke.get("type") or {}).get("text") or ""), "detail": ke.get("text") or "",
            })
        # rodada 28g: narração lance a lance → chances criadas, chutes por zona, faltas sofridas… e mapa de chutes
        if summary.get("commentary"):
            from src.data_hub.sources import espn_commentary as NARR

            narr = NARR.parse(summary.get("commentary") or [], (record["home_team_name"], record["away_team_name"]))
            box["player_stats"] = NARR.merge_player_stats(box["player_stats"], narr["players"])
            res = {}
            for lu in box["lineups"]:
                res.setdefault(lu["team_name"], []).append(lu["player_name"])
            res = {t: NARR.player_resolver(ns) for t, ns in res.items()}
            box["shots"] = [{**sh, "player_name": res[sh.get("team_name")](sh.get("player_name"))}
                            if sh.get("team_name") in res else sh for sh in narr["shots"]]
        record["data_level"] = DataLevel.BOXSCORE if (box["team_stats"] or box["lineups"]) else DataLevel.RESULT
        return record, box

    # ------------------------------------------------------------- consultas
    # ------------------------------------------------------------- consultas
    # v36: a ESPN passou a RECUSAR intervalos de datas ("20251001-20251007" → HTTP 400 em todas as ligas).
    # Aceita um dia ("20251004"), um mês ("202510") ou um ano ("2025"). Por isso tudo é pedido por ano ou mês.
    def _events(self, league: str, dates: str, recent: bool) -> List[Dict[str, Any]]:
        data = self._get(f"{BASE}/{league}/scoreboard", {"dates": dates, "limit": 1000},
                         max_age_s=1800 if recent else None)
        return data.get("events", []) or []

    def season_events(self, league: str, year: int) -> List[Dict[str, Any]]:
        """Todos os jogos da liga no ano civil (1 pedido; se vier cheio, mês a mês)."""
        recent = year >= date.today().year
        evs = self._events(league, str(year), recent)
        if len(evs) >= 1000:
            evs = []
            for m in range(1, 13):
                evs += self._events(league, f"{year}{m:02d}", recent and m >= date.today().month - 1)
        return evs

    def scoreboard(self, league: str, d_from: date, d_to: date) -> List[Dict[str, Any]]:
        """Jogos ENCERRADOS entre d_from e d_to (pedidos por mês, filtrados pela data)."""
        out, seen = [], set()
        y, m = d_from.year, d_from.month
        while (y, m) <= (d_to.year, d_to.month):
            recent = (date.today() - date(y, m, 1)).days < 40
            for ev in self._events(league, f"{y}{m:02d}", recent):
                rec = self.parse_scoreboard_event(ev, league)
                if rec and d_from.isoformat() <= rec["match_date"] <= d_to.isoformat() and rec["match_id"] not in seen:
                    seen.add(rec["match_id"])
                    out.append(rec)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return out

    @staticmethod
    def parse_fixture(ev: Dict[str, Any], league: str) -> Optional[Dict[str, Any]]:
        """Jogo futuro (ainda não começou): vai para a tabela `fixtures`, nunca para o catálogo de jogos jogados."""
        if not str(ev.get("id") or "").strip().isdigit():
            return None
        comp = (ev.get("competitions") or [{}])[0]
        st = ((comp.get("status") or ev.get("status") or {}).get("type") or {})
        if st.get("completed") or st.get("state") == "in":
            return None
        sides = {c.get("homeAway"): c for c in comp.get("competitors", [])}
        h, a = (sides.get("home") or {}).get("team") or {}, (sides.get("away") or {}).get("team") or {}
        return {"match_id": to_internal_id("espn", int(ev["id"])), "league": league,
                "competition": LEAGUE_NAMES.get(league, league), "kickoff": ev.get("date") or "",
                "home": h.get("displayName", ""), "away": a.get("displayName", ""),
                "home_id": int(h.get("id") or 0), "away_id": int(a.get("id") or 0),
                "status": st.get("name") or "STATUS_SCHEDULED", "venue": (comp.get("venue") or {}).get("fullName") or ""}

    def save_fixtures(self, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        cols = ["match_id", "league", "competition", "kickoff", "home", "away", "home_id", "away_id", "status", "venue"]
        with self.db.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS fixtures (match_id INTEGER PRIMARY KEY, league TEXT, competition TEXT, "
                         "kickoff TEXT, home TEXT, away TEXT, home_id INTEGER, away_id INTEGER, status TEXT, venue TEXT, "
                         "updated_at TEXT DEFAULT (datetime('now')))")
            conn.executemany(f"INSERT OR REPLACE INTO fixtures ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                             [tuple(r[c] for c in cols) for r in rows])
            # jogo que já aconteceu sai da lista de próximos
            conn.execute("DELETE FROM fixtures WHERE match_id IN (SELECT match_id FROM matches WHERE home_score IS NOT NULL)")
        return len(rows)

    def sync_season(self, leagues: Optional[List[str]] = None, years: Optional[List[int]] = None,
                    progress=None) -> Dict[str, int]:
        """
        Resultados e calendário da temporada (padrão: ano passado e o atual) de TODAS as ligas acompanhadas:
        ~1 pedido por liga e ano. Jogos encerrados entram no catálogo; futuros vão para `fixtures`.
        """
        say = progress or (lambda m: None)
        years = years or [date.today().year - 1, date.today().year]
        tot = {"added": 0, "updated": 0, "errors": 0, "fixtures": 0, "ligas": 0, "respondidos": 0}
        for lg in leagues or list(LEAGUES):
            done, fut = [], []
            for y in years:
                try:
                    evs = self.season_events(lg, y)
                except Exception as exc:
                    count_error(tot, exc)
                    say(f"  espn {lg} {y}: {exc}")
                    continue
                tot["respondidos"] += 1
                for ev in evs:
                    r = self.parse_scoreboard_event(ev, lg)
                    if r:
                        done.append(r)
                    else:
                        f = self.parse_fixture(ev, lg)
                        if f:
                            fut.append(f)
            if done:
                r = self.db.upsert_matches(done)
                tot["added"] += r["added"]
                tot["updated"] += r["updated"]
            tot["fixtures"] += self.save_fixtures(fut)
            tot["ligas"] += 1
            say(f"  {LEAGUE_NAMES.get(lg, lg)}: {len(done)} jogos encerrados, {len(fut)} próximos")
        return tot

    def fetch_summaries(self, leagues: Optional[List[str]] = None, since: Optional[str] = None, limit: int = 500,
                        progress=None) -> Dict[str, int]:
        """
        Resumo (estatísticas dos times, escalações com posição, números por jogador, lances principais) dos jogos
        encerrados que ainda não têm, em ORDEM DE PRIORIDADE (Brasil e Europa principal primeiro) e do mais recente
        para o mais antigo. `limit` = pedidos nesta rodada; a próxima continua de onde parou.
        """
        say = progress or (lambda m: None)
        leagues = leagues or SUMMARY_PRIORITY
        since = since or f"{date.today().year - 1}-01-01"
        ph = ",".join("?" * len(leagues))
        q = (f"SELECT m.match_id, json_extract(m.extra_json, '$.espn_league') AS lg, m.match_date FROM matches m "
             f"WHERE m.data_source = 'espn' AND m.home_score IS NOT NULL AND m.match_date >= ? "
             f"AND json_extract(m.extra_json, '$.espn_league') IN ({ph}) "
             f"AND m.match_id NOT IN (SELECT DISTINCT match_id FROM match_team_stats) "
             f"AND m.match_id NOT IN (SELECT match_id FROM espn_summary_empty WHERE tried_at >= ?) "
             f"ORDER BY m.match_date DESC")
        with self.db.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS espn_summary_empty (match_id INTEGER PRIMARY KEY, tried_at TEXT)")
            todo = conn.execute(q, [since, *leagues, (date.today() - timedelta(days=7)).isoformat()]).fetchall()
        rank = {lg: i for i, lg in enumerate(leagues)}
        recent = (date.today() - timedelta(days=30)).isoformat()
        # rodada 28o: primeiro os jogos dos últimos 30 dias (na ordem de prioridade: Brasil → 5 grandes ligas →
        # Champions/Libertadores/Sul-Americana → demais), depois o histórico na mesma ordem
        todo.sort(key=lambda r: (0 if str(r[2] or "") >= recent else 1, rank.get(r[1], 99),
                                 r[2] and -int(r[2].replace("-", "")[:8] or 0)))
        tot = {"resumos": 0, "errors": 0, "pendentes": max(len(todo) - limit, 0)}
        for i, (mid, lg, d) in enumerate(todo[:limit], 1):
            try:
                self.ingest_event(int(mid))
                tot["resumos"] += 1
            except Exception as exc:
                count_error(tot, exc)
                say(f"  espn resumo {mid}: {exc}")
            if i % 50 == 0:
                say(f"  resumos: {i}/{min(limit, len(todo))}")
        say(f"  resumos baixados: {tot['resumos']} · ainda faltam {tot['pendentes']} (rode de novo para continuar)")
        return tot

    def preview(self, match_id: int, league: str, names: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Pré-jogo de uma partida FUTURA: escalação OFICIAL (a ESPN publica ~1 h antes; antes disso vem vazia) e notícias
        que citam os clubes ou seus jogadores (marcadas como notícia, não como dado confirmado). Cache de 15 min.
        """
        ev_id = int(match_id) - 500_000_000
        try:
            s = self._get(f"{BASE}/{league}/summary", {"event": ev_id}, max_age_s=900)
        except Exception as exc:
            return {"oficial": {}, "noticias": [], "erro": str(exc)}
        oficial: Dict[str, Any] = {}
        for r in s.get("rosters", []) or []:
            team = (r.get("team") or {}).get("displayName", "")
            xi = [{"jogador": (p.get("athlete") or {}).get("displayName", ""), "pos": (p.get("position") or {}).get("abbreviation", ""),
                   "titular": bool(p.get("starter"))} for p in r.get("roster", []) or []]
            if any(x["titular"] for x in xi):
                oficial[team] = {"formacao": r.get("formation") or "", "jogadores": xi}
        keys = [k.lower() for k in (names or []) if k and len(k) >= 4]
        news = []
        arts = (s.get("news") or {}).get("articles", []) if isinstance(s.get("news"), dict) else []
        for a in arts:
            txt = f"{a.get('headline', '')} {a.get('description', '')}".lower()
            if not keys or any(k in txt for k in keys):
                news.append({"titulo": a.get("headline", ""), "resumo": (a.get("description") or "")[:240],
                             "data": (a.get("published") or "")[:10]})
        return {"oficial": oficial, "noticias": news[:6]}

    def team_ids(self, league: str) -> Dict[str, int]:
        data = self._get(f"{BASE}/{league}/teams", {"limit": 100}, max_age_s=7 * 24 * 3600)
        teams = ((data.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams") or []
        return {(t.get("team") or {}).get("displayName", ""): int((t.get("team") or {}).get("id") or 0) for t in teams}

    def sync_rosters(self, leagues: Optional[List[str]] = None, progress=None) -> Dict[str, int]:
        """
        Elenco ATUAL de cada clube (ESPN): nome, nascimento, nacionalidade, posição, camisa, situação e LESÕES.
        É a referência para transferências e desfalques; guardado em `espn_rosters` (substitui o do clube a cada busca).
        """
        import json as _json

        say = progress or (lambda m: None)
        tot = {"clubes": 0, "jogadores": 0, "errors": 0, "lesionados": 0}
        with self.db.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS espn_rosters (team_id INTEGER, team TEXT, league TEXT, athlete_id INTEGER, "
                         "name TEXT, birth TEXT, citizenship TEXT, position TEXT, jersey TEXT, status TEXT, injuries TEXT, "
                         "fetched_at TEXT, PRIMARY KEY (team_id, athlete_id))")
        for lg in leagues or ROSTER_LEAGUES:
            try:
                ids = self.team_ids(lg)
            except Exception as exc:
                count_error(tot, exc)
                say(f"  espn elencos {lg}: {exc}")
                continue
            for team, tid in ids.items():
                try:
                    data = self._get(f"{BASE}/{lg}/teams/{tid}/roster", {}, max_age_s=20 * 3600)
                except Exception as exc:
                    count_error(tot, exc)
                    continue
                rows = []
                for a in data.get("athletes", []) or []:
                    inj = a.get("injuries") or []
                    tot["lesionados"] += 1 if inj else 0
                    rows.append((tid, team, lg, int(a.get("id") or 0), a.get("displayName") or "",
                                 (a.get("dateOfBirth") or "")[:10], a.get("citizenship") or "",
                                 (a.get("position") or {}).get("abbreviation") or "", str(a.get("jersey") or ""),
                                 ((a.get("status") or {}).get("name") or ""), _json.dumps(inj, ensure_ascii=False)[:2000],
                                 date.today().isoformat()))
                with self.db.connect() as conn:
                    conn.execute("DELETE FROM espn_rosters WHERE team_id = ?", (tid,))
                    conn.executemany("INSERT OR REPLACE INTO espn_rosters VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
                tot["clubes"] += 1
                tot["jogadores"] += len(rows)
            say(f"  {LEAGUE_NAMES.get(lg, lg)}: elencos atualizados")
        return tot

    def _save_narration(self, match_id: int, box: Dict[str, Any]) -> int:
        if not box.get("shots"):
            return 0
        from src.data_hub.sources import espn_commentary as NARR

        with self.db.connect() as conn:
            n = NARR.save_shots(conn, int(match_id), box["shots"])
            conn.commit()
        return n

    def fetch_narrations(self, limit: int = 500, since: Optional[str] = None, progress=None) -> Dict[str, int]:
        """Rodada 28g: jogos da ESPN já baixados ANTES da leitura da narração (têm estatísticas, não têm o mapa de
        chutes da narração): pede o resumo de novo e completa SÓ os números da narração e o mapa de chutes. Ordem:
        Brasil e Europa principal primeiro, do mais recente para o mais antigo; continua de onde parou."""
        import json as _json

        from src.data_hub.sources import espn_commentary as NARR

        say = progress or (lambda m: None)
        since = since or f"{date.today().year - 1}-01-01"
        leagues = SUMMARY_PRIORITY
        ph = ",".join("?" * len(leagues))
        with self.db.connect() as conn:
            conn.execute(NARR._SHOTS_DDL)
            todo = conn.execute(
                f"SELECT m.match_id, json_extract(m.extra_json, '$.espn_league') AS lg, m.match_date, "
                f"m.home_team_name, m.away_team_name FROM matches m "
                f"WHERE m.data_source = 'espn' AND m.home_score IS NOT NULL AND m.match_date >= ? "
                f"AND json_extract(m.extra_json, '$.espn_league') IN ({ph}) "
                f"AND m.match_id IN (SELECT DISTINCT match_id FROM match_team_stats) "
                f"AND m.match_id NOT IN (SELECT DISTINCT match_id FROM match_shots) "
                f"AND m.match_id NOT IN (SELECT match_id FROM source_state_narr) ORDER BY m.match_date DESC"
                if self._narr_table(conn) else "SELECT 1 WHERE 0", [since, *leagues]).fetchall()
        rank = {lg: i for i, lg in enumerate(leagues)}
        todo.sort(key=lambda r: (rank.get(r[1], 99), -int(str(r[2] or "0").replace("-", "")[:8] or 0)))
        tot = {"narracoes": 0, "sem_narracao": 0, "errors": 0, "pendentes": max(len(todo) - limit, 0)}
        for i, (mid, lg, d, home, away) in enumerate(todo[:limit], 1):
            try:
                s = self._get(f"{BASE}/{lg}/summary", {"event": int(mid) - 500_000_000}, max_age_s=None)
                narr = NARR.parse(s.get("commentary") or [], (home, away))
                with self.db.connect() as conn:
                    if narr["shots"] or narr["players"]:
                        for (team, name), vals in narr["players"].items():
                            row = conn.execute("SELECT stats_json FROM match_player_stats WHERE match_id = ? AND "
                                               "team_name = ? AND player_name = ?", (mid, team, name)).fetchone()
                            st = _json.loads(row[0] or "{}") if row else {}
                            st.update({k: v for k, v in vals.items() if k not in st})
                            if row:
                                conn.execute("UPDATE match_player_stats SET stats_json = ? WHERE match_id = ? AND "
                                             "team_name = ? AND player_name = ?", (_json.dumps(st), mid, team, name))
                            else:
                                conn.execute("INSERT OR IGNORE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                                             (mid, team, name, "", None, None, _json.dumps(st)))
                        NARR.save_shots(conn, int(mid), narr["shots"])
                        tot["narracoes"] += 1
                    else:
                        tot["sem_narracao"] += 1
                    conn.execute("INSERT OR REPLACE INTO source_state_narr VALUES (?, ?)", (mid, date.today().isoformat()))
                    conn.commit()
            except Exception as exc:
                count_error(tot, exc)
                say(f"  espn narração {mid}: {exc}")
            if i % 50 == 0:
                say(f"  narrações: {i}/{min(limit, len(todo))}")
        try:                                               # rodada 28r: nome da narração = nome da escalação
            with self.db.connect() as conn:
                NARR.repair_names(conn, since=since)
                conn.commit()
        except Exception:                                  # noqa: BLE001
            pass
        say(f"  narrações lidas: {tot['narracoes']} · sem narração: {tot['sem_narracao']} · ainda faltam {tot['pendentes']}")
        return tot

    @staticmethod
    def _narr_table(conn) -> bool:
        conn.execute("CREATE TABLE IF NOT EXISTS source_state_narr (match_id INTEGER PRIMARY KEY, tentado_em TEXT)")
        return True

    # ------------------------------------------------- rodada 28h: API core (dados Opta completos)
    def _get_core(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """API core da ESPN (sports.core.api.espn.com): sem cópia em disco (os lances de um jogo ocupam ~1 MB e já
        ficam no banco convertidos) e num ritmo próprio, mais curto, porque um jogo pede ~35 endereços pequenos."""
        if not self.enabled:
            raise SourceUnavailable("Feed público da ESPN desativado (ENABLE_ESPN_PUBLIC_FEED=false).")
        if getattr(self, "core_client", None) is None:
            self.core_client = PoliteHttpClient("espn_core", db=self.db,
                                                min_interval_s=float(os.getenv("ESPN_CORE_INTERVALO", "0.35")))
        return self.core_client.get_json(url, params=params, max_age_s=None, use_cache=False)

    @staticmethod
    def _core_table(conn) -> None:
        conn.execute("CREATE TABLE IF NOT EXISTS source_state_core (match_id INTEGER PRIMARY KEY, tentado_em TEXT, "
                     "lances INTEGER, jogadores INTEGER)")

    def ingest_core(self, match_id: int, summary: Optional[Dict[str, Any]] = None,
                    with_players: bool = True) -> Dict[str, Any]:
        """Tudo o que a ESPN publica do jogo além do resumo: estatísticas completas dos times (xG, xGOT, xA, PPDA,
        entradas no terço final e na área, recuperações por terço, duelos…), os números Opta de cada jogador, os
        chutes com xG e posição EXATA, o momentum e — quando a ESPN publica todos os lances (~1.300+) — os lances com
        coordenadas, que viram nível EVENTS (rede de passes, xT, perigo). Nada já gravado por outra fonte é
        sobrescrito: só entra o que falta."""
        import json as _json

        from src.data_hub.sources import espn_core as CORE
        from src.data_hub.sources import espn_commentary as NARR

        mid = int(match_id)
        match = self.db.get_match(mid) or {}
        league = (_json.loads(match.get("extra_json") or "{}") or {}).get("espn_league")
        if not league:
            raise SourceUnavailable("Liga ESPN desconhecida para esta partida.")
        event_id = mid - 500_000_000
        if summary is None:
            summary = self._get(f"{BASE}/{league}/summary", {"event": event_id}, max_age_s=None)
        got = CORE.fetch(lambda u, p: self._get_core(u, p), league, event_id, summary, with_players=with_players)
        home, away = match.get("home_team_name") or "", match.get("away_team_name") or ""
        # nomes da ESPN (displayName) → nomes gravados na partida (a ordem do resumo é mandante, visitante)
        espn_names = [t for t in got["teams"].values() if t]
        alias = {}
        for c in ((summary.get("header") or {}).get("competitions") or [{}])[0].get("competitors") or []:
            nm = (c.get("team") or {}).get("displayName") or ""
            alias[nm] = home if c.get("homeAway") == "home" else away if c.get("homeAway") == "away" else nm
        for nm in espn_names:
            alias.setdefault(nm, nm)
        teams = {tid: alias.get(nm, nm) for tid, nm in got["teams"].items()}
        out = {"estatisticas": 0, "jogadores": 0, "chutes": 0, "lances": len(got["plays"]), "eventos": False,
               "erros": got["errors"]}
        with self.db.connect() as conn:
            conn.execute(NARR._SHOTS_DDL)
            conn.execute("CREATE TABLE IF NOT EXISTS match_extra (match_id INTEGER PRIMARY KEY, source TEXT, extra_json TEXT)")
            self._core_table(conn)
            have = {(r[0], r[1]) for r in conn.execute("SELECT team_name, stat_key FROM match_team_stats WHERE match_id = ?",
                                                       (mid,))}
            for espn_team, js in got["team_stats"].items():
                team = alias.get(espn_team, espn_team)
                for s in CORE.team_stat_rows(js, team):
                    if (team, s["stat_key"]) in have:
                        continue
                    conn.execute("INSERT OR REPLACE INTO match_team_stats VALUES (?,?,?,?,?,?)",
                                 (mid, team, s["stat_key"], s.get("stat_label"), s.get("value"), s.get("display_value")))
                    out["estatisticas"] += 1
            for (espn_team, name), vals in got["players"].items():
                team = alias.get(espn_team, espn_team)
                row = conn.execute("SELECT stats_json, minutes FROM match_player_stats WHERE match_id = ? AND team_name = ? "
                                   "AND player_name = ?", (mid, team, name)).fetchone()
                if row:
                    st = CORE.merge_player_rows(_json.loads(row[0] or "{}"), vals)
                    conn.execute("UPDATE match_player_stats SET stats_json = ?, minutes = COALESCE(?, minutes) "
                                 "WHERE match_id = ? AND team_name = ? AND player_name = ?",
                                 (CORE.dumps(st), vals.get("minutes"), mid, team, name))
                else:
                    conn.execute("INSERT OR IGNORE INTO match_player_stats VALUES (?,?,?,?,?,?,?)",
                                 (mid, team, name, "", vals.get("minutes"), None, CORE.dumps(vals)))
                out["jogadores"] += 1
            if got["plays"]:
                shots = CORE.shots_rows(got["plays"], teams, got["athletes"])
                out["chutes"] = CORE.save_shots(conn, mid, shots)
            if got["momentum"]:
                serie = CORE.momentum_series([dict(r, time=alias.get(r["time"], r["time"])) for r in got["momentum"]], home)
                old = conn.execute("SELECT source, extra_json FROM match_extra WHERE match_id = ?", (mid,)).fetchone()
                if serie and not (old and old[0] == "fotmob"):
                    ex = _json.loads(old[1] or "{}") if old else {}
                    ex.update({"times": [home, away], "momentum": serie, "momentum_fonte": "espn"})
                    conn.execute("INSERT OR REPLACE INTO match_extra VALUES (?, 'espn', ?)",
                                 (mid, _json.dumps(ex, ensure_ascii=False, separators=(",", ":"))))
            conn.execute("INSERT OR REPLACE INTO source_state_core VALUES (?, ?, ?, ?)",
                         (mid, date.today().isoformat(), len(got["plays"]), out["jogadores"]))
            conn.commit()
        if len(got["plays"]) >= CORE.FULL_PLAYS and not self.db.has_events(mid):
            meta = {"home_team_name": home, "away_team_name": away, "home_score": match.get("home_score"),
                    "away_score": match.get("away_score")}
            ev = CORE.to_events(got["plays"], mid, teams, got["athletes"], got["gk_ids"], meta)
            if ev is not None and not ev.empty:
                self.db.save_events(mid, ev)
                self.db.set_level(mid, DataLevel.EVENTS)
                out["eventos"] = True
        if out["estatisticas"] or out["jogadores"]:
            self.db._bump_cache_revision("player_history_revision")
        return out

    def fix_narration_teams(self) -> int:
        """Rodada 28h: a narração (28g) às vezes gravou o jogador com o nome longo do clube ("Atlético Mineiro")
        em vez do nome da partida ("Atlético-MG") — o mesmo atleta aparecia em duas linhas. Junta na linha certa
        (o que já existe nela não muda) e acerta o time dos chutes da narração."""
        import json as _json

        from src.data_hub.sources import espn_commentary as NARR

        n = 0
        with self.db.connect() as conn:
            bad = conn.execute(
                "SELECT p.match_id, p.team_name, p.player_name, p.stats_json, m.home_team_name, m.away_team_name "
                "FROM match_player_stats p JOIN matches m ON m.match_id = p.match_id WHERE m.data_source = 'espn' "
                "AND p.team_name NOT IN (m.home_team_name, m.away_team_name)").fetchall()
            for mid, team, name, js, home, away in bad:
                right = NARR.team_resolver((home, away))(team)
                if right == team:
                    continue
                row = conn.execute("SELECT stats_json FROM match_player_stats WHERE match_id = ? AND team_name = ? AND "
                                   "player_name = ?", (mid, right, name)).fetchone()
                if row:
                    st = _json.loads(row[0] or "{}")
                    for k, v in _json.loads(js or "{}").items():
                        st.setdefault(k, v)
                    conn.execute("UPDATE match_player_stats SET stats_json = ? WHERE match_id = ? AND team_name = ? AND "
                                 "player_name = ?", (_json.dumps(st, ensure_ascii=False), mid, right, name))
                    conn.execute("DELETE FROM match_player_stats WHERE match_id = ? AND team_name = ? AND player_name = ?",
                                 (mid, team, name))
                else:
                    conn.execute("UPDATE match_player_stats SET team_name = ? WHERE match_id = ? AND team_name = ? AND "
                                 "player_name = ?", (right, mid, team, name))
                n += 1
            try:
                for mid, team, home, away in conn.execute(
                        "SELECT DISTINCT s.match_id, s.team_name, m.home_team_name, m.away_team_name FROM match_shots s "
                        "JOIN matches m ON m.match_id = s.match_id WHERE s.source = 'espn_narracao' "
                        "AND s.team_name NOT IN (m.home_team_name, m.away_team_name)").fetchall():
                    right = NARR.team_resolver((home, away))(team)
                    if right != team:
                        conn.execute("UPDATE match_shots SET team_name = ? WHERE match_id = ? AND team_name = ? AND "
                                     "source = 'espn_narracao'", (right, mid, team))
            except Exception:                              # noqa: BLE001 — base sem a tabela de chutes
                pass
            conn.commit()
        return n

    def fetch_details(self, limit: int = 300, since: Optional[str] = None, progress=None,
                      with_players: bool = True) -> Dict[str, int]:
        """Rodada 28h: completa os jogos da ESPN já baixados com a API core (números Opta, chutes com xG, lances).
        Ordem: ligas prioritárias (Brasil e Europa principal), do mais recente para o mais antigo; continua de onde
        parou (`source_state_core`); para depois de 5 recusas seguidas (a ESPN pode fechar como a FotMob fechou)."""
        from src.data_hub.http import AccessDenied

        say = progress or (lambda m: None)
        since = since or f"{date.today().year - 1}-01-01"
        leagues = SUMMARY_PRIORITY
        ph = ",".join("?" * len(leagues))
        try:
            fixed = self.fix_narration_teams()
            if fixed:
                say(f"  narração: {fixed} linhas de jogador movidas para o nome do time da partida")
        except Exception:                                  # noqa: BLE001
            pass
        try:                                               # ESPN-CONTRACT-001: unidades da rodada 28h
            from src.data_hub.sources import espn_core as _C

            with self.db.connect() as conn:
                _C.repair_units(conn)
                fixed_gk = _C.repair_goal_kicks(conn)      # rodada 28o: tiro de meta contado como gol
                from src.data_hub import minutes as _MIN

                from src.data_hub.sources import espn_commentary as _NARR

                _NARR.repair_names(conn, since=since)      # rodada 28r: nome da narração = nome da escalação
                fixed_min = _MIN.fill_from_timeline(conn, since=since)  # r28r: minutos pela súmula (o resto: worker)
                conn.commit()
            if fixed_min.get("linhas"):
                say(f"  minutos pela súmula: {fixed_min['linhas']} linhas de jogador em {fixed_min['jogos']} jogo(s)")
            if fixed_gk.get("jogos"):
                say(f"  {fixed_gk['jogos']} jogo(s) com tiro de meta contado como gol: lances serão baixados de novo")
        except Exception:                                  # noqa: BLE001
            pass
        with self.db.connect() as conn:
            self._core_table(conn)
            todo = conn.execute(
                f"SELECT m.match_id, json_extract(m.extra_json, '$.espn_league') AS lg, m.match_date FROM matches m "
                f"WHERE m.data_source = 'espn' AND m.home_score IS NOT NULL AND m.match_date >= ? "
                f"AND json_extract(m.extra_json, '$.espn_league') IN ({ph}) "
                f"AND m.match_id IN (SELECT DISTINCT match_id FROM match_team_stats) "
                f"AND m.match_id NOT IN (SELECT match_id FROM source_state_core)", [since, *leagues]).fetchall()
        rank = {lg: i for i, lg in enumerate(leagues)}
        recent = (date.today() - timedelta(days=30)).isoformat()
        todo.sort(key=lambda r: (0 if str(r[2] or "") >= recent else 1, rank.get(r[1], 99),
                                 -int(str(r[2] or "0").replace("-", "")[:8] or 0)))
        tot = {"jogos": 0, "com_lances": 0, "jogadores": 0, "errors": 0, "pendentes": max(len(todo) - limit, 0)}
        refused = 0
        for i, (mid, lg, d) in enumerate(todo[:limit], 1):
            try:
                r = self.ingest_core(int(mid), with_players=with_players)
                refused = 0
                tot["jogos"] += 1
                tot["com_lances"] += int(r["eventos"])
                tot["jogadores"] += r["jogadores"]
            except (AccessDenied, ClientRefused) as exc:
                refused += 1
                count_error(tot, exc)
                say(f"  espn core {mid}: recusado ({exc})")
                if refused >= 5:
                    tot["recusado"] = True                 # rodada 28t: etapa BLOQUEADA, não "concluída"
                    say("  a ESPN recusou 5 pedidos seguidos — parando (nada foi marcado como 'sem dado').")
                    break
            except Exception as exc:
                count_error(tot, exc)
                say(f"  espn core {mid}: {exc}")
            if i % 20 == 0:
                say(f"  detalhes ESPN: {i}/{min(limit, len(todo))} · com lances {tot['com_lances']}")
        say(f"  detalhes ESPN: {tot['jogos']} jogos · {tot['com_lances']} viraram 'com lances' · "
            f"{tot['jogadores']} fichas de jogador · ainda faltam {tot['pendentes']}")
        return tot

    def ingest_event(self, internal_match_id: int) -> Dict[str, Any]:
        from src.data_hub import sync_policy as P

        if P.is_frozen(self.db, internal_match_id) and self.db.has_boxscore(int(internal_match_id)):
            return self.db.get_match(internal_match_id) or {}       # B2: encerrada e consolidada — não baixa de novo
        match = self.db.get_match(internal_match_id) or {}
        import json as _json

        league = (_json.loads(match.get("extra_json") or "{}") or {}).get("espn_league")
        event_id = int(internal_match_id) - 500_000_000
        if not league:
            raise SourceUnavailable("Liga ESPN desconhecida para esta partida.")
        summary = self._get(f"{BASE}/{league}/summary", {"event": event_id}, max_age_s=None)
        record, box = self.parse_summary(summary, league, event_id)
        if record.get("status") != "FT" or not (box["team_stats"] or box["lineups"]):
            # rodada 28o: a cópia guardada do resumo é PERMANENTE; se foi guardada antes/durante o jogo (pré-jogo, ao
            # vivo), vinha vazia para sempre — o jogo ficava "só placar" na fila todo dia (Cruzeiro 3 x 2 Inter, 02/12).
            # Resumo sem números ou de jogo não encerrado → pede de novo, sem a cópia.
            fresh = self.client.get_json(f"{BASE}/{league}/summary", params={"event": event_id}, max_age_s=0,
                                         use_cache=False)
            record, box = self.parse_summary(fresh, league, event_id)      # (a cópia nova substitui a velha)
            summary = fresh
            if not (box["team_stats"] or box["lineups"]):
                with self.db.connect() as conn:             # a ESPN não tem números deste jogo: não repete por 7 dias
                    conn.execute("CREATE TABLE IF NOT EXISTS espn_summary_empty (match_id INTEGER PRIMARY KEY, "
                                 "tried_at TEXT)")
                    conn.execute("INSERT OR REPLACE INTO espn_summary_empty VALUES (?, ?)",
                                 (int(internal_match_id), date.today().isoformat()))
        self.db.upsert_matches([record])
        self.db.save_boxscore(record["match_id"], box)
        self._save_narration(record["match_id"], box)
        if record.get("status") == "FT" and (box["team_stats"] or box["lineups"]):
            P.freeze(self.db, [record["match_id"]])                 # consolidação final feita: congela
        return record

    def backfill(self, leagues: Optional[List[str]] = None, since_year: int = 2018, until: Optional[date] = None,
                 max_summaries: Optional[int] = None, progress=None) -> Dict[str, int]:
        """
        Histórico: um pedido por liga e ANO (a ESPN não aceita mais intervalos de datas). Depois baixa os resumos
        (estatísticas, escalações) dos jogos sem números, na ordem de prioridade, até `max_summaries`.
        """
        say = progress or (lambda m: None)
        until = until or date.today()
        leagues = leagues or list(PRIORITY_A) + ["conmebol.libertadores", "conmebol.sudamericana"]
        tot = {"added": 0, "updated": 0, "errors": 0, "resumos": 0, "anos": 0, "janelas_falhas": 0}
        for lg in leagues:
            empty_years = 0
            for y in range(until.year, since_year - 1, -1):          # do mais recente para trás
                try:
                    evs = self.season_events(lg, y)
                except Exception as exc:
                    count_error(tot, exc)
                    tot["janelas_falhas"] += 1
                    say(f"  espn {lg} {y}: {exc}")
                    continue
                tot["anos"] += 1
                recs = [r for r in (self.parse_scoreboard_event(ev, lg) for ev in evs) if r and r["match_date"] <= until.isoformat()]
                say(f"  {LEAGUE_NAMES.get(lg, lg)} {y}: {len(recs)} jogos")
                if not recs:
                    empty_years += 1
                    if empty_years >= 2:                        # dois anos seguidos sem jogos: a ESPN não tem mais
                        say(f"  {LEAGUE_NAMES.get(lg, lg)}: sem jogos antes de {y + 2} na ESPN")
                        break
                    continue
                empty_years = 0
                r = self.db.upsert_matches(recs)
                tot["added"] += r["added"]
                tot["updated"] += r["updated"]
                todo = [x for x in recs if not self.db.has_boxscore(int(x["match_id"]))]
                for x in todo:
                    if max_summaries is not None and tot["resumos"] >= max_summaries:
                        return tot
                    try:
                        self.ingest_event(int(x["match_id"]))
                        tot["resumos"] += 1
                    except Exception as exc:
                        count_error(tot, exc)
                        say(f"  espn resumo {x['home_team_name']} x {x['away_team_name']}: {exc}")
        return tot

    def sync_recent(self, days_back: int = 3, leagues: Optional[List[str]] = None, summaries: int = 200) -> Dict[str, int]:
        """
        Atualização automática (a cada poucas horas): temporada do ano corrente de todas as ligas (1 pedido por liga,
        com cache de 30 min) — resultados novos entram, fixtures são atualizadas — e os resumos dos jogos encerrados
        na última semana (estatísticas + escalações), dentro de `summaries` pedidos.
        """
        from src.data_hub import sync_policy as P

        lgs = leagues or list(LEAGUES)
        tot = self.sync_season(lgs, [date.today().year])
        for lg in lgs:
            P.mark_synced(self.db, "espn", lg)
        if summaries:
            s = self.fetch_summaries([l for l in SUMMARY_PRIORITY if l in lgs] or lgs,
                                     since=(date.today() - timedelta(days=max(days_back, 7))).isoformat(), limit=summaries)
            tot["resumos"] = s["resumos"]
            # rodada 28h: os jogos da semana ganham os números completos (Opta, xG, lances) — poucos por vez
            n_core = int(os.getenv("ESPN_CORE_AUTO", "40") or 0)
            if n_core > 0:
                try:
                    tot["detalhes"] = self.fetch_details(limit=n_core, since=(date.today() - timedelta(days=10)).isoformat())["jogos"]
                except Exception:                    # noqa: BLE001 — a API core fora do ar não derruba a atualização
                    tot["detalhes"] = 0
        return tot

    def live_tick(self, leagues: Optional[List[str]] = None) -> Dict[str, int]:
        """
        B2: placar ao vivo (chamado a cada minuto enquanto houver jogo em andamento). Jogo que acabou recebe a
        consolidação final (resumo com estatísticas) e é congelado. Fixture futura não é buscada aqui.
        """
        from src.data_hub import sync_policy as P

        out = {"ao_vivo": 0, "encerrados": 0, "errors": 0, "respondidos": 0, "ligas_ao_vivo": []}
        today = date.today()
        # rodada 22: na varredura completa (a cada 15 min) olha também ONTEM — jogo da noite no Brasil termina depois da
        # meia-noite em UTC/ET e a ESPN o lista no dia anterior; antes ele só entrava na leitura da temporada (3 h)
        days = [today] if leagues else [today - timedelta(days=1), today]
        for lg in leagues or list(LEAGUES):
            evs: List[Dict[str, Any]] = []
            for d in days:
                try:
                    data = self._get(f"{BASE}/{lg}/scoreboard", {"dates": f"{d:%Y%m%d}"},
                                     max_age_s=50 if d == today else 900)
                    evs += data.get("events", []) or []
                    out["respondidos"] += 1
                except Exception as exc:
                    count_error(out, exc)
            recs = [r for r in (self.parse_scoreboard_event(ev, lg, include_live=True) for ev in evs) if r]
            if not recs:
                continue
            self.db.upsert_matches(recs)
            for r in recs:
                if r["status"] == "LIVE":
                    out["ao_vivo"] += 1
                    if lg not in out["ligas_ao_vivo"]:
                        out["ligas_ao_vivo"].append(lg)
                elif not P.is_frozen(self.db, r["match_id"]):
                    try:
                        self.ingest_event(int(r["match_id"]))
                        out["encerrados"] += 1
                    except Exception as exc:
                        count_error(out, exc)
        return out


def core_coverage(db, since_year: Optional[int] = None):
    """ESPN-CONTRACT-001 — cobertura por competição × temporada × tipo de dado (só leitura, uma consulta agregada).

    Colunas: jogos encerrados · com estatísticas do time · tentados na API core · com fichas de jogador · com chutes
    com xG · com lances (nível EVENTS). Tudo contado pelo banco; nada estimado."""
    import pandas as pd

    since_year = since_year or date.today().year - 1
    sql = (
        "SELECT json_extract(m.extra_json, '$.espn_league') AS liga, substr(m.match_date, 1, 4) AS temporada, "
        "COUNT(*) AS jogos, "
        "SUM(EXISTS(SELECT 1 FROM match_team_stats t WHERE t.match_id = m.match_id)) AS com_estatisticas, "
        "SUM(EXISTS(SELECT 1 FROM source_state_core c WHERE c.match_id = m.match_id)) AS tentados_core, "
        "SUM(EXISTS(SELECT 1 FROM source_state_core c WHERE c.match_id = m.match_id AND c.jogadores > 0)) AS com_fichas, "
        "SUM(EXISTS(SELECT 1 FROM match_shots s WHERE s.match_id = m.match_id AND s.xg IS NOT NULL)) AS com_chutes_xg, "
        "SUM(m.data_level = 'EVENTS') AS com_lances "
        "FROM matches m WHERE m.data_source = 'espn' AND m.home_score IS NOT NULL AND m.match_date >= ? "
        "GROUP BY liga, temporada ORDER BY temporada DESC, jogos DESC")
    with db.connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS source_state_core (match_id INTEGER PRIMARY KEY, tentado_em TEXT, "
                     "lances INTEGER, jogadores INTEGER)")
        try:
            df = pd.read_sql_query(sql, conn, params=(f"{since_year}-01-01",))
        except Exception:                                  # noqa: BLE001 — base sem a tabela de chutes
            df = pd.read_sql_query(sql.replace(
                "SUM(EXISTS(SELECT 1 FROM match_shots s WHERE s.match_id = m.match_id AND s.xg IS NOT NULL))", "NULL"),
                conn, params=(f"{since_year}-01-01",))
    if not df.empty:
        df.insert(0, "competicao", df["liga"].map(lambda x: LEAGUE_NAMES.get(x, x)))
    return df
