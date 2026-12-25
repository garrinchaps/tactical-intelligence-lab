"""
Rodada 27x — PACOTE DO SITE: tudo o que o app publicado precisa, num dataset PRIVADO do Hugging Face.

Arquivos (pasta `site/` do dataset):

  * `nucleo.db.gz`      — base núcleo (todas as partidas + estatísticas/escalações dos últimos N anos, sem lances);
  * `artefatos.tar.gz`  — prontos que a nuvem não consegue refazer sozinha (lista EXPLÍCITA em `ARTIFACTS`, com
                          origem, uso e perfil) + `_artefatos.json` com o sha256 de cada arquivo;
  * `manifest.json`     — versão, data, sha256 e tamanho de cada arquivo, nº de partidas e a última data com jogo.

Comandos (no PC, com o app FECHADO; ou no GitHub Actions):

    python -m src.tools.site_pacote                       # monta em data/publicacao/site/
    python -m src.tools.site_pacote --enviar              # monta e envia (precisa de HF_TOKEN de escrita)
    python -m src.tools.site_pacote --so-base --enviar    # só a base (atualização diária; artefatos ficam)
    python -m src.tools.site_pacote --baixar              # baixa o pacote publicado para este computador/runner

Nada aqui imprime o token. Licenças: FotMob/ESPN são de uso pessoal — o dataset deve continuar PRIVADO.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sqlite3

from src.tools.sqlite_util import closing_connect
import sys
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

OUT_DIR = Path("data/publicacao/site")
REPO_DEFAULT = "garrinchaps/tactical-intelligence-db"
PREFIX = "site"
MANIFEST = "manifest.json"
DB_GZ = "nucleo.db.gz"
ART_TGZ = "artefatos.tar.gz"
# rodada 28f: a base CHEIA (3 anos de detalhes) vai à parte, só para o robô diário refazer o Scout e as notas; o site
# baixa só a base do teto (`nucleo.db.gz`) e os artefatos.
WORK_GZ = "trabalho.db.gz"
SITE_FILES = (DB_GZ, ART_TGZ)

INNER_MANIFEST = "_artefatos.json"   # dentro do tar: caminho → sha256 de cada arquivo (conferido ANTES de extrair)

# LISTA EXPLÍCITA do que pode ir nos artefatos (revisão do ChatGPT #7430781534/#7430986411): cada entrada diz de onde
# vêm os dados, para que servem e em qual perfil pode ser publicada. Perfil "B" = site PRIVADO, só o dono (o mesmo uso
# pessoal do PC). Perfil "A" (público) ainda não tem nenhum artefato liberado — depende da matriz de licenças.
# Arquivo fora desta lista NUNCA entra no pacote.
ARTIFACTS = [
    {"padrao": "data/processed/scout_universe_v*.pkl", "origem": "FotMob/ESPN/Transfermarkt (derivado)",
     "uso": "fotografia do Scout (notas, potencial)", "perfis": ("B",)},
    {"padrao": "data/processed/scout_universe_v*.json", "origem": "derivado", "uso": "metadados da fotografia",
     "perfis": ("B",)},
    {"padrao": "data/processed/evaluations.*", "origem": "FotMob/ESPN (derivado)", "uso": "Rankings",
     "perfis": ("B",)},
    {"padrao": "data/processed/player_index.*", "origem": "todas as fontes (derivado)", "uso": "busca de jogadores",
     "perfis": ("B",)},
    {"padrao": "data/processed/matchup_ref*.parquet", "origem": "derivado", "uso": "régua dos confrontos (pré-jogo)",
     "perfis": ("B",)},
    {"padrao": "data/processed/rating_ref*.parquet", "origem": "derivado", "uso": "réguas das notas", "perfis": ("B",)},
    {"padrao": "data/processed/empirical_pool.csv.gz", "origem": "StatsBomb/OpenPlay (derivado)",
     "uso": "jogo típico (Assistente)", "perfis": ("B",)},
    {"padrao": "data/processed/reference_baselines.json", "origem": "derivado", "uso": "régua do jogo típico",
     "perfis": ("B",)},
    {"padrao": "data/processed/lab_ai_reference.json", "origem": "derivado", "uso": "régua da IA do laboratório",
     "perfis": ("B",)},
    {"padrao": "data/processed/benchmark_perigo.json", "origem": "derivado", "uso": "painel da rede de perigo",
     "perfis": ("B",)},
    {"padrao": "data/processed/overall_calibration.json", "origem": "derivado", "uso": "explicação da nota",
     "perfis": ("B",)},
    {"padrao": "data/processed/team_alias*.json", "origem": "derivado", "uso": "apelidos de times entre fontes",
     "perfis": ("B",)},
    {"padrao": "data/processed/league_level*.json", "origem": "derivado", "uso": "nível das ligas", "perfis": ("B",)},
    {"padrao": "data/learning/*.json", "origem": "feedback do dono + modelos próprios", "uso": "IA do Assistente",
     "perfis": ("B",)},
    {"padrao": "data/learning/intent_nn/**/*", "origem": "modelo próprio", "uso": "entender a pergunta",
     "perfis": ("B",)},
    {"padrao": "data/learning/**/*.npz", "origem": "modelo próprio", "uso": "pesos das redes", "perfis": ("B",)},
    {"padrao": "models/registry/**/*", "origem": "StatsBomb Open Data (treino)", "uso": "rede de perigo",
     "perfis": ("B",)},
    {"padrao": "data/lake/**/*.parquet", "origem": "Transfermarkt (dcaribou)", "uso": "cadastro, valores, elencos",
     "perfis": ("B",)},
    {"padrao": "data/crests/**/*", "origem": "escudos (CDN FotMob/ESPN)", "uso": "escudos", "perfis": ("B",)},
]
ART_SKIP_SUFFIX = (".tmp", ".baixando", ".partial", ".log", ".jsonl", ".novo")
MAX_FILE = 1_500_000_000


def allowed_patterns(profile: str = "B") -> List[str]:
    return [a["padrao"] for a in ARTIFACTS if profile in a["perfis"]]


def is_allowed(rel: str, profile: str = "B") -> bool:
    """O caminho (relativo, com /) bate com algum padrão liberado para o perfil?"""
    import fnmatch

    rel = rel.replace("\\", "/")
    for pat in allowed_patterns(profile):
        if fnmatch.fnmatchcase(rel, pat) or ("**/" in pat and fnmatch.fnmatchcase(rel, pat.replace("**/", ""))):
            return True
    return False


def repo_name() -> str:
    return os.getenv("TIL_SITE_REPO") or REPO_DEFAULT


def _scout_current() -> Optional[str]:
    try:
        from src.scout.snapshot import SNAP_PATH

        return SNAP_PATH.as_posix()
    except Exception:
        return None


def artifact_files(root: Path = Path("."), profile: str = "B") -> List[Path]:
    from src.tools.hf_http import iter_files

    snap = _scout_current()
    out = []
    for p in iter_files(root, allowed_patterns(profile)):
        rel = p.relative_to(root).as_posix()
        if not is_allowed(rel, profile) or rel.endswith(ART_SKIP_SUFFIX) or p.stat().st_size > MAX_FILE:
            continue
        if "/scout_universe_v" in rel and snap and not rel.startswith(snap.rsplit(".", 1)[0]):
            continue                                       # só a fotografia do Scout em uso (e seu .json)
        out.append(p)
    return sorted(set(out))


def _gzip(src: Path, dst: Path) -> None:
    with open(src, "rb") as a, gzip.open(dst, "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b, 1 << 22)


def _db_facts(db: Path) -> dict:
    with closing_connect(f"file:{db}?mode=ro", uri=True) as c:
        n = c.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        last = c.execute("SELECT MAX(match_date) FROM matches WHERE COALESCE(home_score, -1) >= 0").fetchone()[0]
    return {"partidas": int(n), "ultimo_jogo_com_placar": last}


def build(src_db: Optional[Path], years: int = 3, with_artifacts: bool = True, out_dir: Path = OUT_DIR,
          origin: str = "pc", progress=print, nucleo_ready: Optional[Path] = None, profile: str = "B",
          max_mb: Optional[int] = None, keep_work: bool = True) -> dict:
    """Monta o pacote. `nucleo_ready`: usa um núcleo já pronto (atualização diária) em vez de cortar o banco cheio."""
    from src.tools.hf_http import sha256_file

    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in (WORK_GZ, "nucleo_site.db"):            # sobra de um pacote anterior nunca vai junto
        (out_dir / stale).unlink(missing_ok=True)
    files: Dict[str, dict] = {}
    if nucleo_ready is not None:
        db = Path(nucleo_ready)
    else:
        from src.tools import publicar_nucleo as PN

        db = out_dir / "nucleo.db"
        PN.build(Path(src_db), db, years, progress=progress, profile=profile)
    from src.tools import publicar_nucleo as PN

    limit_mb = int(max_mb or PN.MAX_MB_DEFAULT)
    if keep_work and db.stat().st_size > limit_mb * 1_000_000:
        # rodada 28f: a base cheia vai junto (só o robô diário baixa), a do site é uma cópia cortada até caber
        progress("Compactando a base cheia (para o robô diário refazer Scout e notas)…")
        with closing_connect(f"file:{db.resolve()}?mode=ro", uri=True) as c:
            uv_w = int(c.execute("PRAGMA user_version").fetchone()[0])
        wgz = out_dir / WORK_GZ
        _gzip(db, wgz)
        files[WORK_GZ] = {"sha256": sha256_file(wgz), "bytes": wgz.stat().st_size,
                          "bytes_descompactado": db.stat().st_size, "user_version": uv_w}
        site_db = out_dir / "nucleo_site.db"
        shutil.copyfile(db, site_db)
        db = site_db
    cut_info = PN.shrink_to(db, limit_mb, progress=progress)   # rodada 28f: cabe no plano grátis do Streamlit
    facts = _db_facts(db)
    progress("Conferindo a base inteira (PRAGMA quick_check)…")   # validação INTEGRAL só na publicação
    with closing_connect(f"file:{db.resolve()}?mode=ro", uri=True) as c:
        ok = c.execute("PRAGMA quick_check").fetchone()[0]
        uv = int(c.execute("PRAGMA user_version").fetchone()[0])
    if ok != "ok":
        raise SystemExit(f"A base não passou na conferência ({ok}) — nada foi montado.")
    progress("Compactando a base…")
    gz = out_dir / DB_GZ
    _gzip(db, gz)
    files[DB_GZ] = {"sha256": sha256_file(gz), "bytes": gz.stat().st_size, "bytes_descompactado": db.stat().st_size,
                    "sha256_descompactado": sha256_file(db), "user_version": uv}
    if db.name == "nucleo_site.db":                       # a cópia cortada já está compactada
        db.unlink(missing_ok=True)
    if with_artifacts:
        arts = artifact_files(profile=profile)          # perfil A: lista vazia (nenhum derivado de fonte barrada)
        tgz = out_dir / ART_TGZ
        progress(f"Empacotando {len(arts)} artefatos…")
        inner = {p.as_posix(): sha256_file(p) for p in arts}
        inner_path = out_dir / INNER_MANIFEST
        inner_path.write_text(json.dumps(inner, ensure_ascii=False, indent=0), encoding="utf-8")
        with tarfile.open(tgz, "w:gz", compresslevel=6) as tf:
            tf.add(inner_path, arcname=INNER_MANIFEST)       # 1º membro: a lista com o sha de cada arquivo
            for p in arts:
                tf.add(p, arcname=p.as_posix())
        files[ART_TGZ] = {"sha256": sha256_file(tgz), "bytes": tgz.stat().st_size, "arquivos": len(arts)}
    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    # duas datas separadas (#7430986411 item 4): a base é atualizada todo dia; o Scout só quando o PC republica
    man = {"versao": now.strftime("%Y%m%dT%H%M%SZ"), "criado_em": stamp, "atualizado_em_base": stamp,
           "atualizado_em_scout": stamp if with_artifacts else None,
           "origem": origin, "anos_com_detalhes": years, "perfil": str(profile).upper(), **facts,
           "teto_mb": cut_info.get("teto_mb"), "detalhes_desde": cut_info.get("detalhes_desde"),
           "tabelas_tiradas": cut_info.get("tabelas_tiradas") or [], "arquivos": files}
    (out_dir / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    progress(f"Pacote pronto em {out_dir}: " + ", ".join(f"{k} {v['bytes'] / 1e6:.0f} MB" for k, v in files.items()))
    return man


def send(out_dir: Path = OUT_DIR, repo: Optional[str] = None, progress=print) -> None:
    from src.tools.hf_http import HFRepo, token

    if not token():
        raise SystemExit("HF_TOKEN (com permissão de escrita) não está definido — nada foi enviado.")
    man = json.loads((out_dir / MANIFEST).read_text(encoding="utf-8"))
    r = HFRepo(repo or repo_name())
    progress("Conferindo token e dataset antes de enviar…")
    r.preflight(log=progress)
    up = {f"{PREFIX}/{name}": out_dir / name for name in man["arquivos"]}
    if ART_TGZ not in man["arquivos"]:                    # só a base: mantém os artefatos já publicados
        try:
            old = json.loads(r.read_text(f"{PREFIX}/{MANIFEST}"))
            if ART_TGZ in (old.get("arquivos") or {}):
                man["arquivos"][ART_TGZ] = old["arquivos"][ART_TGZ]
                man["atualizado_em_scout"] = old.get("atualizado_em_scout") or old.get("criado_em")
                (out_dir / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
    up = {k: v for k, v in up.items() if v.exists()}      # arquivo mantido do pacote anterior não é reenviado
    up[f"{PREFIX}/{MANIFEST}"] = out_dir / MANIFEST          # manifest por último no mesmo commit
    r.upload(up, f"site: pacote {man['versao']} ({man.get('partidas', 0)} partidas)", log=progress)
    progress(f"Enviado para {r.repo}/{PREFIX} — versão {man['versao']}.")


def at_version(r, version: str) -> dict:
    """Manifesto do pacote dessa versão, com `r` preso no envio em que ele foi publicado. Versão que não está no histórico é erro: medir
    noutra base sem avisar seria comparar amostras diferentes."""
    for rev in ["main", *r.revisions()]:
        r.rev = rev
        try:
            man = json.loads(r.read_text(f"{PREFIX}/{MANIFEST}"))
        except Exception:                                # noqa: BLE001 — envio anterior ao manifesto
            continue
        if man.get("versao") == version:
            return man
    r.rev = "main"
    raise SystemExit(f"A versão {version} da base não está no histórico do repositório.")


def fetch(repo: Optional[str] = None, dest_dir: Path = OUT_DIR, with_artifacts: bool = False,
          progress=print, version: Optional[str] = None) -> dict:
    """Baixa o pacote publicado (usado pelo GitHub Actions na atualização diária). `version`: um pacote antigo, só para medir de novo na
    mesma amostra."""
    from src.tools.hf_http import HFRepo, sha256_file

    r = HFRepo(repo or repo_name())
    man = at_version(r, version) if version else json.loads(r.read_text(f"{PREFIX}/{MANIFEST}"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    # rodada 28f: o robô diário trabalha sobre a base CHEIA quando ela existe (o site tem só a do teto)
    base = WORK_GZ if WORK_GZ in man["arquivos"] else DB_GZ
    got = r.download_gunzip(f"{PREFIX}/{base}", dest_dir / "nucleo.db")
    if got["sha256"] != man["arquivos"][base]["sha256"]:
        (dest_dir / "nucleo.db").unlink(missing_ok=True)
        raise SystemExit(f"{base}: sha256 não confere — download corrompido.")
    progress(f"  {base} baixado, conferido e aberto ({got['bytes_descompactado'] / 1e6:.0f} MB)")
    if with_artifacts and ART_TGZ in man["arquivos"]:
        p = r.download(f"{PREFIX}/{ART_TGZ}", dest_dir / ART_TGZ)
        if sha256_file(p) != man["arquivos"][ART_TGZ]["sha256"]:
            raise SystemExit(f"{ART_TGZ}: sha256 não confere — download corrompido.")
        progress(f"  {ART_TGZ} baixado e conferido")
    (dest_dir / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Monta/envia/baixa o pacote do site (dataset privado no Hugging Face).")
    ap.add_argument("--origem", default=None, help="banco cheio de origem (padrão: o do app)")
    ap.add_argument("--anos", type=int, default=int(os.getenv("TIL_SITE_ANOS", "3")))
    ap.add_argument("--so-base", action="store_true", help="não empacota os artefatos")
    ap.add_argument("--max-mb", type=int, default=None,
                    help="teto da base aberta no site, em MB (padrão 1000; o plano grátis do Streamlit não aguenta 3 GB)")
    ap.add_argument("--nucleo-pronto", default=None, help="usa este núcleo (já atualizado) em vez de cortar o banco")
    ap.add_argument("--enviar", action="store_true")
    ap.add_argument("--so-enviar", action="store_true",
                    help="não monta de novo: envia o pacote já pronto em data/publicacao/site")
    ap.add_argument("--conferir", action="store_true", help="só confere token e dataset (não monta nem envia)")
    ap.add_argument("--baixar", action="store_true")
    ap.add_argument("--com-artefatos", action="store_true", help="com --baixar: baixa também os artefatos")
    ap.add_argument("--repo", default=None)
    ap.add_argument("--origem-rotulo", default="pc")
    ap.add_argument("--perfil", default=os.getenv("TIL_SITE_PERFIL", "B").upper()[:1] or "B", choices=["A", "B"],
                    help="A = site público (só fontes de licença aberta); B = site privado, só o dono (padrão)")
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.baixar:
        man = fetch(a.repo, with_artifacts=a.com_artefatos)
        print(f"Pacote {man['versao']} baixado ({man.get('partidas')} partidas) em {time.time() - t0:.0f} s.")
        return 0
    if a.conferir or a.so_enviar:
        from src.tools.hf_http import HFError, HFRepo, token

        if not token():
            print("HF_TOKEN não está definido — nada foi conferido nem enviado.")
            return 1
        try:
            if a.conferir:
                HFRepo(a.repo or repo_name()).preflight()
                print("Tudo certo: o token pode gravar neste dataset.")
                return 0
            if not (OUT_DIR / MANIFEST).exists():
                print(f"Não há pacote pronto em {OUT_DIR}. Rode sem -SoEnviar para montar.")
                return 1
            send(repo=a.repo)
        except HFError as e:
            print(f"Não deu: {e}")
            return 1
        print(f"Concluído em {time.time() - t0:.0f} s.")
        return 0
    if a.enviar:                       # confere ANTES dos ~13 min de montagem
        from src.tools.hf_http import HFError, HFRepo, token

        if not token():
            print("HF_TOKEN (com permissão de escrita) não está definido — nada foi montado.")
            return 1
        try:
            HFRepo(a.repo or repo_name()).preflight()
        except HFError as e:
            print(f"Não deu: {e}")
            return 1
    src = None
    if not a.nucleo_pronto:
        from src.data_hub.db import DEFAULT_DB

        src = Path(a.origem or os.getenv("TACTICAL_DB_PATH") or os.getenv("DATABASE_PATH") or DEFAULT_DB)
        if not src.exists():
            print(f"Não achei o banco {src}.")
            return 1
    build(src, a.anos, with_artifacts=not a.so_base, origin=a.origem_rotulo,
          nucleo_ready=Path(a.nucleo_pronto) if a.nucleo_pronto else None, profile=a.perfil, max_mb=a.max_mb)
    if a.enviar:
        from src.tools.hf_http import HFError

        try:
            send(repo=a.repo)
        except HFError as e:
            print(f"Não deu: {e}\nO pacote ficou pronto; para tentar de novo sem montar: .\\scripts\\publicar_site.ps1 -SoEnviar")
            return 1
    print(f"Concluído em {time.time() - t0:.0f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
