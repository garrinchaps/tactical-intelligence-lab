"""
Rodada 27x — ATUALIZAÇÃO DIÁRIA DO SITE (roda no GitHub Actions, sem o PC):

  1. baixa o pacote publicado (só a base núcleo) do dataset privado;
  2. roda a mesma recuperação do PC (`sync_silencioso.catch_up`): resultados de cada dia desde a última partida
     (FotMob, 1 pedido por dia, até 30 dias) + ESPN do ano + detalhes desses jogos (estatísticas, escalações, notas);
  3. ESPN (a FotMob fechou em 12/2026): resultados do ano, estatísticas/escalações/números por jogador; às segundas
     elencos/lesões e o Transfermarkt;
  4. rodada 28f: refaz Rankings e a fotografia do Scout (notas, potencial) sobre a base cheia de 3 anos;
  5. reenvia: base cheia (só para o robô), base do site (cortada até o teto) e artefatos novos.

    python -m src.tools.site_atualizar               # tudo
    python -m src.tools.site_atualizar --sem-enviar  # testa sem publicar

Se nenhuma tabela publicada mudou (impressão digital do conteúdo, não só a contagem), não envia.
Se o Scout não puder ser refeito, os artefatos anteriores continuam valendo (`atualizado_em_scout` separado).
"""

from __future__ import annotations

import argparse
import os
import sqlite3

from src.tools.sqlite_util import closing_connect
import sys
import time
from pathlib import Path


import hashlib
import re

# tabelas de controle das fontes (o que já foi tentado, estado do sync…) não são dado publicado
_BOOKKEEPING = re.compile(r"(^sqlite_|state|tried|_log$|^sync|cache|_queue$)", re.I)


def fingerprint(db: Path) -> dict:
    """Impressão digital do CONTEÚDO de cada tabela publicada (revisão do ChatGPT #7430788944): nº de linhas, maior rowid
    e sha256 das linhas em ordem de rowid. Pega inserção, remoção E correção no lugar (placar, escalação, estatística)
    — a contagem antiga perdia a correção sem linha nova."""
    out = {}
    with closing_connect(f"file:{db}?mode=ro", uri=True) as c:
        names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        for t in names:
            if _BOOKKEEPING.search(t):
                continue
            q = t.replace('"', '""')
            h = hashlib.sha256()
            try:
                cur = c.execute(f'SELECT rowid, * FROM "{q}" ORDER BY rowid')
            except sqlite3.Error:                     # tabela WITHOUT ROWID: ordena pela 1ª coluna
                cur = c.execute(f'SELECT * FROM "{q}" ORDER BY 1')
            n, last = 0, None
            for row in cur:
                h.update(repr(row).encode("utf-8", "surrogatepass"))
                n, last = n + 1, row[0]
            out[t] = (n, last, h.hexdigest())
    return out


def changed_tables(before: dict, after: dict) -> list:
    return sorted(t for t in set(before) | set(after) if before.get(t) != after.get(t))


def _summary(fp: dict) -> tuple:
    return (fp.get("matches", (0,))[0], fp.get("match_team_stats", (0,))[0])


def _run(args: list, label: str, timeout_min: int) -> bool:
    """Uma etapa num processo próprio (uma fonte fora do ar ou um erro não derruba o resto)."""
    import subprocess

    t = time.time()
    quiet = False
    print(f"→ {label}", flush=True)
    try:
        r = subprocess.run([sys.executable, *args], timeout=timeout_min * 60)
        # a sincronização sai com 3 quando nada novo chegou (`sync.exit_code`): não é falha
        quiet = r.returncode == 3 and "src.data_hub.sync" in args
        ok = r.returncode == 0 or quiet
    except subprocess.TimeoutExpired:
        ok = False
        print(f"  {label}: passou de {timeout_min} min — interrompido", flush=True)
    print(f"  {label}: {'sem novidades' if quiet else 'ok' if ok else 'falhou'} ({time.time() - t:.0f} s)", flush=True)
    return ok


def _scout_age_h(man: dict) -> float:
    from datetime import datetime, timezone

    try:
        d = datetime.fromisoformat(str(man.get("atualizado_em_scout")))
        return (datetime.now(timezone.utc) - d).total_seconds() / 3600
    except Exception:
        return 1e9


def finalize_db(db: Path, tries: int = 5, wait_s: float = 3.0) -> str:
    """Rodada 28k: deixa a base sem diário pendente e compactada antes de montar o pacote.

    Em 06/12 o robô trabalhou 2 h 30 e caiu AQUI com "database is locked": uma conexão do próprio processo (pool do
    `DataHubDB`, aberto pela recuperação dos dias perdidos) segurava o arquivo em modo WAL, e sair do WAL exige ser a
    única conexão. Agora: fecha o pool, tenta algumas vezes e, se ainda houver alguém, copia a base com `VACUUM INTO`
    (cópia nova, sem WAL, que funciona com outras conexões só lendo) e troca o arquivo. Nunca joga fora o trabalho do dia.
    Devolve "normal" ou "copia"."""
    import gc

    from src.data_hub.db import close_pool

    close_pool()
    gc.collect()
    last = None
    for i in range(tries):
        try:
            with closing_connect(db, timeout=30) as c:
                c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                mode = c.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
                if str(mode).lower() != "delete":
                    raise sqlite3.OperationalError(f"modo do diário continuou {mode}")
                c.execute("VACUUM")
            return "normal"
        except sqlite3.OperationalError as exc:
            last = exc
            print(f"  base ocupada ({exc}); tentativa {i + 1}/{tries}", flush=True)
            close_pool()
            gc.collect()
            time.sleep(wait_s)
    tmp = db.with_name(db.name + ".compacta.tmp")
    tmp.unlink(missing_ok=True)
    with closing_connect(db, timeout=60) as c:
        try:
            c.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except sqlite3.Error:
            pass
        c.execute("VACUUM INTO ?", (str(tmp),))
    with closing_connect(tmp) as c:
        if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            tmp.unlink(missing_ok=True)
            raise sqlite3.DatabaseError(f"cópia compactada não passou na conferência (erro anterior: {last})")
        c.execute("PRAGMA journal_mode=DELETE")
    close_pool()
    os.replace(tmp, db)
    for suf in ("-wal", "-shm"):                   # diário da base ANTIGA não pode ser aplicado à cópia nova
        p = Path(str(db) + suf)
        if p.exists():
            os.replace(p, p.with_name(p.name + ".antes-compactar"))
    print("  base compactada por cópia (VACUUM INTO) — havia conexão aberta", flush=True)
    return "copia"


# rodada 28n (Issue #33, achado MÉDIO): o resultado da execução tem QUATRO estados distintos — um job verde não pode
# esconder "token ausente" nem "todas as fontes falharam". Escritos no resumo do GitHub e em site_estado.json.
PUBLISHED = "PUBLISHED"                     # base nova enviada ao dataset
NO_NEW_DATA = "NO_NEW_DATA"                 # fontes responderam, nada mudou, nada reenviado
SKIPPED_MISSING_TOKEN = "SKIPPED_MISSING_TOKEN"
FAILED = "FAILED"
EXIT_CODES = {PUBLISHED: 0, NO_NEW_DATA: 0, SKIPPED_MISSING_TOKEN: 3, FAILED: 1}


def decide_state(token_ok: bool, steps_ok: list, diff: list, scout_ok: bool, needs_cut: bool,
                 sent: bool | None = None) -> str:
    """Estado final pela evidência (passos, tabelas que mudaram, envio) — nunca pelo simples término do script."""
    if not token_ok:
        return SKIPPED_MISSING_TOKEN
    if steps_ok and not any(steps_ok) and not diff:
        return FAILED                       # todas as etapas de coleta falharam e nada mudou: não é "sem novidade"
    if not diff and not scout_ok and not needs_cut:
        return NO_NEW_DATA
    if sent is False:
        return FAILED
    return PUBLISHED


def coverage_manifest(db: Path, days: int = 30, top: int = 25, today: str | None = None) -> dict:
    """Rodada 28p (Mesa #33: "tentativa ≠ dado novo ≠ publicação ≠ cobertura"): FRESCOR e COBERTURA reais da base
    depois da execução, por fonte e por competição — última partida, jogos nos últimos `days` dias e quantos desses têm
    estatísticas/lances/números por jogador. Só leitura; nunca falha a execução (erro vira `erro`)."""
    from datetime import date, timedelta

    ref = date.fromisoformat(today) if today else date.today()
    since = (ref - timedelta(days=days)).isoformat()
    upto = ref.isoformat()
    out: dict = {"janela_dias": days, "ate": upto, "por_fonte": [], "por_competicao": []}
    try:
        with closing_connect(f"file:{db}?mode=ro", uri=True) as c:
            cols = {r[1] for r in c.execute("PRAGMA table_info(matches)")}
            tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            src = "COALESCE(data_source,'?')" if "data_source" in cols else "'?'"
            lvl = "COALESCE(data_level,'')" if "data_level" in cols else "''"

            def has(t):
                return (f"EXISTS(SELECT 1 FROM {t} x WHERE x.match_id=m.match_id)" if t in tables else "0")

            base = (f"SELECT m.match_id, {src} AS fonte, m.competition_name AS comp, substr(m.match_date,1,10) AS d, "
                    f"{lvl} AS lvl FROM matches m WHERE m.home_score IS NOT NULL")
            for r in c.execute(f"SELECT fonte, COUNT(*), MAX(d) FROM ({base}) GROUP BY fonte ORDER BY 2 DESC"):
                out["por_fonte"].append({"fonte": r[0], "partidas": r[1], "ultima": r[2]})
            q = (f"SELECT comp, MAX(d), SUM(d >= :s AND d <= :u), "
                 f"SUM(d >= :s AND d <= :u AND est), SUM(d >= :s AND d <= :u AND jog), SUM(d >= :s AND d <= :u AND lvl='EVENTS') "
                 f"FROM (SELECT b.*, {has('match_team_stats').replace('m.', 'b.')} AS est, "
                 f"{has('match_player_stats').replace('m.', 'b.')} AS jog FROM ({base}) b) "
                 f"GROUP BY comp HAVING SUM(d >= :s AND d <= :u) > 0 ORDER BY 3 DESC LIMIT :top")
            for r in c.execute(q, {"s": since, "u": upto, "top": top}):
                n = int(r[2] or 0)
                out["por_competicao"].append({
                    "competicao": r[0], "ultima": r[1], "jogos_janela": n, "com_estatisticas": int(r[3] or 0),
                    "com_numeros_por_jogador": int(r[4] or 0), "com_lances": int(r[5] or 0),
                    "cobertura_estatisticas": round(100 * (r[3] or 0) / n) if n else None})
    except Exception as exc:                       # noqa: BLE001 — o manifesto nunca derruba a execução
        out["erro"] = f"{type(exc).__name__}: {exc}"
    return out


def manifest_markdown(m: dict) -> str:
    if not m:
        return ""
    lines = [f"### Frescor e cobertura (últimos {m.get('janela_dias')} dias até {m.get('ate')})", ""]
    if m.get("erro"):
        return "\n".join(lines + [f"Manifesto indisponível: {m['erro']}", ""])
    lines += ["| Fonte | Partidas com placar | Última partida |", "|---|---:|---|"]
    lines += [f"| {r['fonte']} | {r['partidas']} | {r['ultima'] or '—'} |" for r in m.get("por_fonte", [])]
    lines += ["", "| Competição | Última | Jogos na janela | Com estatísticas | Com números por jogador | Com lances |",
              "|---|---|---:|---:|---:|---:|"]
    for r in m.get("por_competicao", []):
        pct = "—" if r["cobertura_estatisticas"] is None else f"{r['cobertura_estatisticas']}%"
        lines.append(f"| {r['competicao']} | {r['ultima']} | {r['jogos_janela']} | {r['com_estatisticas']} ({pct}) | "
                     f"{r['com_numeros_por_jogador']} | {r['com_lances']} |")
    if m.get("etapas"):
        lines += ["", "| Etapa | Resultado |", "|---|---|"]
        lines += [f"| {k} | {'ok' if v else 'falhou'} |" for k, v in m["etapas"].items()]
    if m.get("scout_idade_h") is not None:
        lines += ["", f"Fotografia do Scout: {m['scout_idade_h']:.0f} h de idade antes desta execução"
                      + (" (refeita agora)" if m.get("scout_refeito") else "")]
    return "\n".join(lines) + "\n"


def report_state(state: str, detail: str = "", out_dir=None, manifest: dict | None = None) -> int:
    import json

    line = f"Estado da atualização: {state}" + (f" — {detail}" if detail else "")
    print(line, flush=True)
    summ = os.getenv("GITHUB_STEP_SUMMARY")
    if summ:
        try:
            with open(summ, "a", encoding="utf-8") as fh:
                fh.write(f"## {line}\n")
                if manifest:
                    fh.write("\n" + manifest_markdown(manifest))
        except OSError:
            pass
    if out_dir is not None:
        try:
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            payload = {"estado": state, "detalhe": detail, "em": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            if manifest:
                payload["manifesto"] = manifest
            (Path(out_dir) / "site_estado.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return EXIT_CODES.get(state, 1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Atualiza a base do site (GitHub Actions).")
    ap.add_argument("--sem-enviar", action="store_true")
    ap.add_argument("--detalhes", type=int, default=int(os.getenv("TIL_SITE_DETALHES", "600")))
    ap.add_argument("--resumos", type=int, default=int(os.getenv("TIL_SITE_RESUMOS", "1500")),
                    help="jogos da ESPN com estatísticas/escalações/números por jogador por execução")
    ap.add_argument("--core", type=int, default=int(os.getenv("TIL_SITE_CORE", "300")),
                    help="jogos completados pela API core da ESPN por execução (~12 s cada)")
    ap.add_argument("--scout", choices=["auto", "sempre", "nunca"], default=os.getenv("TIL_SITE_SCOUT", "auto"),
                    help="refazer Scout, notas e Rankings (auto: quando a base mudou ou a fotografia tem 20 h+)")
    ap.add_argument("--semanal", action="store_true",
                    help="força as etapas semanais (elencos ESPN, Transfermarkt); sozinhas rodam às segundas")
    a = ap.parse_args(argv)
    from src.tools import site_pacote as SP

    t0 = time.time()
    work = SP.OUT_DIR
    if not a.sem_enviar and not (os.getenv("HF_TOKEN") or "").strip():
        return report_state(SKIPPED_MISSING_TOKEN, "segredo HF_TOKEN ausente — nada foi baixado nem enviado")
    man = SP.fetch(dest_dir=work, with_artifacts=True)
    db = work / "nucleo.db"
    if str(man.get("perfil") or "B").upper() == "A":
        # rodada 27y (licenças): o site PÚBLICO só leva fontes abertas; a recuperação diária usa FotMob/ESPN, que não
        # podem entrar nele. Atualização do perfil público = republicar do PC (`publicar_site.ps1 -Perfil A`).
        print("Perfil PÚBLICO: a atualização automática (FotMob/ESPN) não se aplica — nada foi alterado.")
        return report_state(NO_NEW_DATA, "perfil público: atualização automática não se aplica", work)
    # rodada 28f: os artefatos publicados (cadastro do Transfermarkt no lake, réguas, fotografia anterior) entram no
    # projeto do robô — o Scout novo é montado em cima deles, como no PC
    tgz = work / SP.ART_TGZ
    if tgz.exists():
        from src.tools import baixar_nucleo as BN

        staging = work / "_artefatos"
        BN._extract_to_staging(tgz, staging)
        print(f"Artefatos publicados no lugar: {BN._promote_artifacts(staging)} arquivos")
        tgz.unlink(missing_ok=True)
    before = fingerprint(db)
    b0 = _summary(before)
    print(f"Base publicada: versão {man['versao']} · {b0[0]} partidas · {b0[1]} linhas de estatística")
    os.environ["TACTICAL_DB_PATH"] = str(db.resolve())
    os.environ.setdefault("ENABLE_FOTMOB", "false")      # rodada 28f: FotMob fechada (HTTP 401) — não insistir
    os.environ.setdefault("ENABLE_ESPN_PUBLIC_FEED", "true")
    os.environ["AUTO_SYNC"] = "0"
    from src.tools.sync_silencioso import catch_up

    try:
        r = catch_up(detail_limit=a.detalhes)
        print(f"Atualização (dias perdidos): {r}")
    except Exception as exc:                       # noqa: BLE001 — uma fonte fora do ar não derruba o resto
        print(f"Atualização parcial: {type(exc).__name__}: {exc}")
    # rodada 28f: a FotMob fechou a API (HTTP 401) — a ESPN traz resultados, calendário, estatísticas por jogo,
    # escalações e números por jogador (sem xG). Cada etapa em processo próprio.
    sync = ["-m", "src.data_hub.sync", "--only"]
    plan = [(sync + ["espn_temporada"], "ESPN: resultados e próximos jogos do ano", 30),
            (sync + ["espn_resumos", "--limite", str(a.resumos)], "ESPN: estatísticas, escalações e números por jogador", 90),
            # rodada 28g: narração dos jogos baixados antes (chances criadas, chutes por zona, faltas sofridas, mapa de chutes)
            (sync + ["espn_narracao", "--limite", str(a.resumos)], "ESPN: narração lance a lance dos jogos anteriores", 90),
            # rodada 28h: API core — números Opta por jogador, chutes com xG e posição exata, momentum e lances
            (sync + ["espn_detalhes", "--limite", str(a.core)], "ESPN: números completos (Opta), xG e lances", 100),
            # rodada 28r: o resumo da ESPN não traz minutos — sem eles o jogador some do Scout e dos Rankings
            (["-m", "src.data_hub.minutes"], "Minutos pela súmula (titular, entrada, saída, vermelho)", 30)]
    etapas: dict = {}
    for args, label, tmin in plan:
        etapas[label] = _run(args, label, tmin)
    steps: list = list(etapas.values())
    if a.semanal or time.gmtime().tm_wday == 0:
        _run(sync + ["espn_elencos"], "ESPN: elencos atuais e lesões (semanal)", 40)
        _run(sync + ["transfermarkt"], "Transfermarkt: valores, clubes e transferências (semanal)", 40)
    after = fingerprint(db)
    a0 = _summary(after)
    diff = changed_tables(before, after)
    print(f"Agora: {a0[0]} partidas (+{a0[0] - b0[0]}) · {a0[1]} linhas de estatística (+{a0[1] - b0[1]})")
    scout_ok = False
    if a.scout == "sempre" or (a.scout == "auto" and (diff or _scout_age_h(man) >= 20)):
        _run(["-m", "src.data_hub.team_alias"], "Apelidos de times entre fontes", 20)
        _run(["-m", "src.scout.evaluation"], "Rankings (avaliação de jogadores)", 60)
        scout_ok = _run(["-m", "src.scout.snapshot"], "Scout: fotografia completa do mercado (notas e potencial)", 120)
    needs_cut = not man.get("teto_mb")            # rodada 28f: pacote antigo (base de 3,4 GB) → refaz com teto já
    state = decide_state(True, steps, diff, scout_ok, needs_cut)
    # rodada 28p: manifesto de frescor/cobertura em TODO estado final (antes só a linha do estado)
    mf = coverage_manifest(db)
    mf.update({"etapas": etapas, "tabelas_mudaram": diff, "partidas_novas": a0[0] - b0[0],
               "linhas_estatistica_novas": a0[1] - b0[1], "scout_idade_h": min(_scout_age_h(man), 1e6),
               "scout_refeito": scout_ok})
    if state == FAILED:
        return report_state(FAILED, "todas as etapas de coleta falharam e nenhuma tabela mudou", work, mf)
    if state == NO_NEW_DATA:
        print("Nada novo (nenhuma tabela publicada mudou e o Scout não foi refeito) — não reenviei.")
        return report_state(NO_NEW_DATA, f"{sum(bool(x) for x in steps)} de {len(steps)} etapas ok", work, mf)
    if diff:
        print("Tabelas que mudaram: " + ", ".join(diff))
    finalize_db(db)
    SP.build(None, man.get("anos_com_detalhes", 3), with_artifacts=scout_ok, out_dir=work, origin="github-actions",
             nucleo_ready=db, profile=str(man.get("perfil") or "B"), max_mb=man.get("teto_mb"))
    if not a.sem_enviar:
        try:
            SP.send(work)
        except Exception as exc:                   # noqa: BLE001 — o envio falhou: estado FAILED, job vermelho
            return report_state(FAILED, f"envio ao dataset falhou: {type(exc).__name__}", work, mf)
    print(f"Concluído em {time.time() - t0:.0f} s.")
    return report_state(PUBLISHED, f"+{a0[0] - b0[0]} partidas, tabelas: {', '.join(diff) or 'Scout refeito'}", work, mf)


if __name__ == "__main__":
    sys.exit(main())
