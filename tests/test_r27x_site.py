"""Rodada 27x — pacote do site: montar, enviar (HF por HTTP, simulado), baixar com sha256 e trocar a base."""
import gzip
import json
import sqlite3
from pathlib import Path

import httpx
import pytest


class FakeHF:
    """Servidor falso do Hub: árvore, resolve, LFS batch (simples e em partes) e commit NDJSON."""

    def __init__(self, multipart=False):
        self.files, self.blobs, self.multipart, self.auth_seen = {}, {}, multipart, set()
        self.parts = {}

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.auth_seen.add(req.headers.get("authorization", ""))
        u, path = str(req.url), req.url.path
        if "/info/lfs/objects/batch" in path:
            o = json.loads(req.content)["objects"][0]
            if self.multipart:
                hdr = {"chunk_size": "4", "00001": "https://s3.fake/p1", "00002": "https://s3.fake/p2"}
                hdr.update({str(i).zfill(5): f"https://s3.fake/p{i}" for i in range(1, (o["size"] + 3) // 4 + 1)})
                self.parts[o["oid"]] = []
                return httpx.Response(200, json={"objects": [{"oid": o["oid"], "actions": {"upload": {
                    "href": f"https://s3.fake/done/{o['oid']}", "header": hdr}}}]})
            return httpx.Response(200, json={"objects": [{"oid": o["oid"], "actions": {"upload": {
                "href": f"https://s3.fake/put/{o['oid']}"}}}]})
        if u.startswith("https://s3.fake/put/"):
            self.blobs[u.rsplit("/", 1)[1]] = req.content
            return httpx.Response(200)
        if u.startswith("https://s3.fake/p"):
            self._last = getattr(self, "_last", b"") + req.content
            return httpx.Response(200, headers={"etag": f"e{len(self._last)}"})
        if u.startswith("https://s3.fake/done/"):
            self.blobs[u.rsplit("/", 1)[1]] = self._last
            self._last = b""
            return httpx.Response(200)
        if "/commit/main" in path:
            for line in req.content.decode().splitlines():
                x = json.loads(line)
                if x["key"] == "file":
                    import base64

                    self.files[x["value"]["path"]] = base64.b64decode(x["value"]["content"])
                elif x["key"] == "lfsFile":
                    self.files[x["value"]["path"]] = self.blobs[x["value"]["oid"]]
            return httpx.Response(200, json={"commitOid": "abc"})
        if "/resolve/main/" in path:
            k = path.split("/resolve/main/", 1)[1]
            return httpx.Response(200, content=self.files[k]) if k in self.files else httpx.Response(404)
        return httpx.Response(404, text="?")


def _db(path: Path, n=3):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE matches (match_id INTEGER, match_date TEXT, home_team_name TEXT, away_team_name TEXT, "
              "home_score INTEGER, away_score INTEGER)")
    c.execute("CREATE TABLE match_team_stats (match_id INTEGER, team_name TEXT, x REAL)")
    c.execute("CREATE TABLE tm_clubes (nome TEXT)")
    c.execute("CREATE TABLE events (match_id INTEGER, x REAL)")
    for i in range(n):
        c.execute("INSERT INTO matches VALUES (?,?,?,?,?,?)", (i, f"2026-11-0{i + 1}", "A", "B", 1, 0))
        c.execute("INSERT INTO match_team_stats VALUES (?,?,?)", (i, "A", 1.0))
        c.execute("INSERT INTO events VALUES (?,?)", (i, 1.0))
    c.execute("INSERT INTO matches VALUES (99,'2001-01-01','C','D',0,0)")
    c.execute("INSERT INTO match_team_stats VALUES (99,'C',1.0)")
    c.execute("INSERT INTO tm_clubes VALUES ('Cruzeiro')")
    c.commit()
    c.close()


@pytest.fixture(autouse=True)
def _site_isolated(monkeypatch):
    """Cada teste começa como um processo novo: sem promoção feita, sem base configurada herdada."""
    from src.tools import baixar_nucleo as BN

    monkeypatch.setattr(BN, "_GATE", {})
    monkeypatch.delenv("TIL_SITE_DB_BASE", raising=False)
    monkeypatch.setenv("TACTICAL_DB_PATH", "database/tactical_lab.db")


def _active_count(tmp_path=None):
    from src.tools import baixar_nucleo as BN

    p = BN._pointer_db()
    return sqlite3.connect(p).execute("SELECT COUNT(*) FROM matches").fetchone()[0]


def _new_process(monkeypatch):
    from src.tools import baixar_nucleo as BN

    monkeypatch.setattr(BN, "_GATE", {})


@pytest.fixture
def hf(monkeypatch):
    from src.tools import hf_http as H

    fake = FakeHF()
    real = H.HFRepo.__init__

    def init(self, repo, tok=None, kind="dataset", revision="main", client=None):
        real(self, repo, "segredo-de-teste", kind, revision, client=httpx.Client(transport=httpx.MockTransport(fake)))

    monkeypatch.setattr(H.HFRepo, "__init__", init)
    monkeypatch.setenv("HF_TOKEN", "segredo-de-teste")
    return fake


def test_nucleo_keeps_registry_tables_and_cuts_by_date(tmp_path):
    from src.tools import publicar_nucleo as PN

    src, out = tmp_path / "full.db", tmp_path / "n.db"
    _db(src)
    PN.build(src, out, years=3, progress=lambda *_: None)
    c = sqlite3.connect(out)
    assert c.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4                 # catálogo inteiro
    assert c.execute("SELECT COUNT(*) FROM match_team_stats").fetchone()[0] == 3        # só os recentes
    assert c.execute("SELECT COUNT(*) FROM tm_clubes").fetchone()[0] == 1               # antes ficava vazia
    assert "events" not in [r[0] for r in c.execute("SELECT name FROM sqlite_master")]  # lances fora


@pytest.mark.parametrize("multipart", [False, True])
def test_build_send_fetch_roundtrip(tmp_path, monkeypatch, hf, multipart):
    from src.tools import site_pacote as SP

    hf.multipart = multipart
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/processed").mkdir(parents=True)
    (tmp_path / "data/processed/evaluations.parquet").write_bytes(b"PAR1" * 10)
    (tmp_path / "data/processed/catalogo_x.parquet").write_bytes(b"nao-vai")
    _db(tmp_path / "full.db")
    man = SP.build(tmp_path / "full.db", 3, out_dir=tmp_path / "out", progress=lambda *_: None)
    assert man["partidas"] == 4 and set(man["arquivos"]) == {SP.DB_GZ, SP.ART_TGZ}
    SP.send(tmp_path / "out", repo="u/d", progress=lambda *_: None)
    assert {"site/manifest.json", "site/nucleo.db.gz", "site/artefatos.tar.gz"} <= set(hf.files)
    got = SP.fetch("u/d", dest_dir=tmp_path / "back", progress=lambda *_: None)
    assert got["versao"] == man["versao"]
    assert sqlite3.connect(tmp_path / "back/nucleo.db").execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4
    import tarfile

    names = tarfile.open(tmp_path / "out" / SP.ART_TGZ).getnames()
    assert "data/processed/evaluations.parquet" in names and not any("catalogo_" in n for n in names)


def test_app_side_download_verifies_and_skips_when_current(tmp_path, monkeypatch, hf):
    from src.tools import baixar_nucleo as BN, site_pacote as SP

    monkeypatch.chdir(tmp_path)
    _db(tmp_path / "full.db")
    SP.build(tmp_path / "full.db", 3, with_artifacts=False, out_dir=tmp_path / "out", progress=lambda *_: None)
    SP.send(tmp_path / "out", repo="u/d", progress=lambda *_: None)
    monkeypatch.setenv("TIL_SITE_REPO", "u/d")
    monkeypatch.setenv("TACTICAL_DB_PATH", str(tmp_path / "db/site.db"))
    monkeypatch.setattr(BN, "SITE_STATE", tmp_path / "data/site_versao.json")
    # base pequena demais para o limiar de 1 MB do app: força a checagem e confere a troca
    msg = BN.ensure_site(force_check=True)
    assert msg and "atualizada" in msg
    assert _active_count() == 4 and BN._pointer_db().name.startswith("site_")      # arquivo da versão
    import os

    assert os.environ["TACTICAL_DB_PATH"] == str(BN._pointer_db())                # o app abre o ponteiro
    monkeypatch.setattr(BN, "MIN_DB_BYTES", 0)
    assert BN.ensure_site(force_check=True) is None                             # mesmo sha: nada a baixar
    # arquivo corrompido no servidor → recusa e mantém a base
    hf.files["site/nucleo.db.gz"] = gzip.compress(b"lixo")
    st = json.loads((tmp_path / "data/site_versao.json").read_text())
    st["sha"] = {}
    (tmp_path / "data/site_versao.json").write_text(json.dumps(st))
    with pytest.raises(RuntimeError, match="não confere"):
        BN.ensure_site(force_check=True)
    assert _active_count() == 4


def test_token_never_in_errors(hf):
    from src.tools.hf_http import HFError, HFRepo

    r = HFRepo("u/d")
    with pytest.raises(HFError) as e:
        r.read_text("site/nao-existe.json")
    assert "segredo-de-teste" not in str(e.value)
    assert "Bearer segredo-de-teste" in hf.auth_seen                             # foi no cabeçalho, não no texto


def test_tar_extraction_blocks_path_escape(tmp_path, monkeypatch, hf):
    import io
    import tarfile

    from src.tools import baixar_nucleo as BN, site_pacote as SP
    from src.tools.hf_http import sha256_file

    monkeypatch.chdir(tmp_path)
    _db(tmp_path / "full.db")
    SP.build(tmp_path / "full.db", 3, with_artifacts=False, out_dir=tmp_path / "out", progress=lambda *_: None)
    bad = tmp_path / "bad.tar.gz"
    with tarfile.open(bad, "w:gz") as tf:
        data = b"x"
        ti = tarfile.TarInfo("../fora.txt")
        ti.size = 1
        tf.addfile(ti, io.BytesIO(data))
    (tmp_path / "out" / SP.ART_TGZ).write_bytes(bad.read_bytes())
    man = json.loads((tmp_path / "out" / SP.MANIFEST).read_text())
    man["arquivos"][SP.ART_TGZ] = {"sha256": sha256_file(bad), "bytes": bad.stat().st_size}
    (tmp_path / "out" / SP.MANIFEST).write_text(json.dumps(man))
    SP.send(tmp_path / "out", repo="u/d", progress=lambda *_: None)
    monkeypatch.setenv("TIL_SITE_REPO", "u/d")
    monkeypatch.setenv("TACTICAL_DB_PATH", str(tmp_path / "db/site.db"))
    monkeypatch.setattr(BN, "SITE_STATE", tmp_path / "data/site_versao.json")
    with pytest.raises(RuntimeError, match="membro inválido|lista interna"):
        BN.ensure_site(force_check=True)
    assert not (tmp_path.parent / "fora.txt").exists()
    assert not BN._state().get("pendente") and not list((tmp_path / "data/publicacao/_staging").glob("*"))


def test_cloud_config_drops_local_binding():
    import importlib.util

    spec = importlib.util.spec_from_file_location("cfg", "scripts/site_config_nuvem.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    pc = Path(".streamlit/config.toml").read_text(encoding="utf-8")
    import re

    assert re.search(r"(?m)^address\s*=", pc)                   # no PC continua preso ao próprio computador
    cloud = m.cloud_config(pc)
    assert not re.search(r"(?m)^\s*address\s*=", cloud) and "headless = true" in cloud and "[theme]" in cloud
    req = Path("requirements.txt").read_text(encoding="utf-8")
    assert not re.search(r"(?mi)^authlib", req)                  # no PC continua opcional
    site_req = m.cloud_requirements(req)
    assert re.search(r"(?mi)^authlib>=", site_req) and m.cloud_requirements(site_req) == site_req
    assert not re.search(r"(?mi)^(pyyaml|bs4|beautifulsoup4|huggingface.hub)", site_req)


def test_workflows_never_expose_secrets_to_pull_requests():
    for f in Path(".github/workflows").glob("site-*.yml"):
        t = f.read_text(encoding="utf-8")
        assert "pull_request" not in t, f
        assert "echo $HF_TOKEN" not in t and "echo \"$HF_TOKEN\"" not in t, f


# ---------------------------------------------------------------- contrato único do download (revisão do ChatGPT)
def _sha(b: bytes) -> str:
    import hashlib

    return hashlib.sha256(b).hexdigest()


def _site_ready(tmp_path, monkeypatch, hf):
    """Publica um pacote bom e instala no 'servidor' (estado inicial: base válida, versão V1)."""
    from src.tools import baixar_nucleo as BN, site_pacote as SP

    monkeypatch.chdir(tmp_path)
    _db(tmp_path / "full.db")
    SP.build(tmp_path / "full.db", 3, with_artifacts=False, out_dir=tmp_path / "out", progress=lambda *_: None)
    SP.send(tmp_path / "out", repo="u/d", progress=lambda *_: None)
    monkeypatch.setenv("TIL_SITE_REPO", "u/d")
    monkeypatch.setenv("TACTICAL_DB_PATH", str(tmp_path / "db/site.db"))
    monkeypatch.setattr(BN, "SITE_STATE", tmp_path / "data/site_versao.json")
    monkeypatch.setattr(BN, "MIN_DB_BYTES", 0)
    assert "atualizada" in BN.ensure_site(force_check=True)
    man = json.loads(hf.files["site/manifest.json"])
    assert man["arquivos"]["nucleo.db.gz"]["user_version"] >= 0 and man["arquivos"]["nucleo.db.gz"]["sha256_descompactado"]
    return BN, man


def _republish(hf, data: bytes, versao: str, partidas=4, sha=None):
    hf.files["site/nucleo.db.gz"] = data
    hf.files["site/manifest.json"] = json.dumps({"versao": versao, "partidas": partidas, "arquivos": {
        "nucleo.db.gz": {"sha256": sha or _sha(data), "bytes": len(data)}}}).encode()


def _matches(tmp_path):
    return _active_count()


@pytest.mark.parametrize("payload,msg", [
    (gzip.compress(b"SQLite format 3\x00" + b"\x00" * 4000)[:-30], "incompleto"),     # gzip truncado (sha "certo")
    (gzip.compress(b"<!doctype html><html>login</html>"), "não é um banco SQLite"),    # HTML dentro do gzip
    (gzip.compress(b"SQLite format 3\x00" + b"lixo" * 2000), "corrompido"),             # SQLite corrompido
])
def test_bad_package_never_replaces_the_good_base(tmp_path, monkeypatch, hf, payload, msg):
    BN, man = _site_ready(tmp_path, monkeypatch, hf)
    _republish(hf, payload, "99990101T000000Z")
    with pytest.raises(RuntimeError, match=msg):
        BN.ensure_site(force_check=True)
    assert _matches(tmp_path) == 4                                   # a base boa continua
    assert not list((tmp_path / "db").glob("*.novo"))                # nada pela metade
    assert not BN._state().get("pendente")


def test_http_200_html_is_refused_by_hash(tmp_path, monkeypatch, hf):
    BN, man = _site_ready(tmp_path, monkeypatch, hf)
    good = man["arquivos"]["nucleo.db.gz"]["sha256"]
    _republish(hf, b"<html>Sign in</html>", "99990101T000000Z", sha=_sha(b"outro"))
    st = json.loads((tmp_path / "data/site_versao.json").read_text())
    st["sha"] = {}
    (tmp_path / "data/site_versao.json").write_text(json.dumps(st))
    with pytest.raises(RuntimeError, match="sha256"):
        BN.ensure_site(force_check=True)
    assert _matches(tmp_path) == 4 and good


def test_interrupted_transfer_keeps_base(tmp_path, monkeypatch, hf):
    from src.tools import hf_http as H

    BN, man = _site_ready(tmp_path, monkeypatch, hf)
    _republish(hf, gzip.compress(b"x"), "99990101T000000Z")

    def boom(self, path, dest, progress=None):
        Path(dest).with_name(Path(dest).name + ".baixando").write_bytes(b"meio")
        raise httpx.ReadError("conexão caiu")

    def boom_gz(self, path, dest, progress=None):           # rodada 28f: a base vem descompactada no caminho
        Path(dest).write_bytes(b"meio")
        raise httpx.ReadError("conexão caiu")

    monkeypatch.setattr(H.HFRepo, "download", boom)
    monkeypatch.setattr(H.HFRepo, "download_gunzip", boom_gz)
    with pytest.raises(httpx.ReadError):
        BN.ensure_site(force_check=True)
    assert _matches(tmp_path) == 4


def test_older_version_is_never_installed_automatically(tmp_path, monkeypatch, hf):
    BN, man = _site_ready(tmp_path, monkeypatch, hf)
    full = tmp_path / "full2.db"
    _db(full, n=1)
    import io

    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as g:
        g.write(full.read_bytes())
    _republish(hf, buf.getvalue(), "20000101T000000Z", partidas=2)
    out = BN.ensure_site(force_check=True)
    assert out and "mais antigo" in out and _matches(tmp_path) == 4


class _Stream:
    def __init__(self, data, code=200):
        self.data, self.status_code, self.headers = data, code, {"content-length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_bytes(self, n):
        for i in range(0, len(self.data), n):
            yield self.data[i:i + n]


def test_legacy_url_path_has_the_same_contract(tmp_path, monkeypatch):
    from src.tools import baixar_nucleo as BN

    monkeypatch.chdir(tmp_path)
    _db(tmp_path / "full.db")
    raw = (tmp_path / "full.db").read_bytes()
    monkeypatch.setenv("TIL_NUCLEO_URL", "https://exemplo.invalid/nucleo.db.gz")
    monkeypatch.setenv("TACTICAL_DB_PATH", str(tmp_path / "db/n.db"))
    monkeypatch.delenv("TIL_SITE_REPO", raising=False)
    # HTML com HTTP 200 (página de login): recusado, nada gravado
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: _Stream(b"<!doctype html><p>login</p>"))
    with pytest.raises(RuntimeError, match="HTML"):
        BN.ensure_database()
    assert not (tmp_path / "db/n.db").exists() and not list((tmp_path / "db").glob("n.db.*"))
    # gzip do banco: descompactado por streaming e validado
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: _Stream(gzip.compress(raw)))
    assert "baixada" in BN.ensure_database()
    assert sqlite3.connect(tmp_path / "db/n.db").execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4


def test_measure_tool_reports_size_and_memory(tmp_path, monkeypatch):
    from src.tools import medir_site as M

    monkeypatch.chdir(tmp_path)
    _db(tmp_path / "full.db")
    rep = M.measure(tmp_path / "full.db", years=3, build=True)
    assert rep["nucleo"]["bytes_aberto"] > rep["nucleo"]["bytes_gz"] > 0 and rep["estimativa"]["partidas"] == 4
    assert [e["etapa"] for e in rep["etapas"]] == ["catálogo em memória", "fotografia do Scout"]
    assert M.peak_rss_mb() > 0 and rep["veredito"]


# ------------------------------------------------- SITE-PUBLISH-001b (revisões #7430781534, #7430788944, #7430986411)
def test_fingerprint_catches_update_in_place(tmp_path):
    from src.tools import site_atualizar as SA

    db = tmp_path / "n.db"
    _db(db)
    a = SA.fingerprint(db)
    c = sqlite3.connect(db)
    c.execute("UPDATE matches SET home_score = 5 WHERE match_id = 1")   # correção de placar, sem linha nova
    c.commit()
    c.close()
    b = SA.fingerprint(db)
    assert SA.changed_tables(a, b) == ["matches"]
    assert a["matches"][0] == b["matches"][0]                           # a contagem antiga não via nada
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE source_state (k TEXT)")                     # controle das fontes não é dado publicado
    c.execute("INSERT INTO source_state VALUES ('x')")
    c.commit()
    c.close()
    assert SA.changed_tables(b, SA.fingerprint(db)) == []


def test_artifacts_only_from_the_explicit_list(tmp_path, monkeypatch):
    from src.tools import site_pacote as SP

    monkeypatch.chdir(tmp_path)
    for rel in ("data/processed/evaluations.parquet", "data/processed/qualquer_coisa.parquet",
                "data/processed/catalogo_x.parquet", "data/learning/answers.jsonl", ".env.parquet",
                "data/lake/tm/players.parquet"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    got = {p.as_posix() for p in SP.artifact_files()}
    assert got == {"data/processed/evaluations.parquet", "data/lake/tm/players.parquet"}
    assert SP.artifact_files(profile="A") == []                          # perfil público: nada liberado ainda
    for a in SP.ARTIFACTS:
        assert a["origem"] and a["uso"] and a["perfis"]


def _publish_with_artifacts(tmp_path, hf, files, tamper=None):
    """Monta e publica um pacote com artefatos; `tamper(tar_path, out_dir)` estraga o pacote antes do envio."""
    from src.tools import site_pacote as SP
    from src.tools.hf_http import sha256_file

    for rel, data in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(data)
    out = tmp_path / "out"
    SP.build(tmp_path / "full.db", 3, out_dir=out, progress=lambda *_: None)
    if tamper:
        tamper(out / SP.ART_TGZ, out)
        man = json.loads((out / SP.MANIFEST).read_text())
        man["arquivos"][SP.ART_TGZ]["sha256"] = sha256_file(out / SP.ART_TGZ)
        (out / SP.MANIFEST).write_text(json.dumps(man))
    SP.send(out, repo="u/d", progress=lambda *_: None)


def _site_env(tmp_path, monkeypatch):
    from src.tools import baixar_nucleo as BN

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TIL_SITE_REPO", "u/d")
    monkeypatch.setenv("TACTICAL_DB_PATH", str(tmp_path / "db/site.db"))
    monkeypatch.setattr(BN, "SITE_STATE", tmp_path / "data/site_versao.json")
    monkeypatch.setattr(BN, "MIN_DB_BYTES", 0)
    return BN


def _rewrite_tar(path, add=None, drop=None, replace=None):
    import io
    import tarfile

    items = []
    with tarfile.open(path, "r:gz") as tf:
        for m in tf.getmembers():
            if drop and m.name == drop:
                continue
            data = tf.extractfile(m).read()
            if replace and m.name in replace:
                data = replace[m.name]
            items.append((m.name, data))
    for name, data in (add or {}).items():
        items.append((name, data))
    with tarfile.open(path, "w:gz") as tf:
        for name, data in items:
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))


@pytest.mark.parametrize("tamper,msg", [
    (lambda t, o: _rewrite_tar(t, add={"data/processed/segredo.txt": b"z"}), "lista explícita"),
    (lambda t, o: _rewrite_tar(t, add={"data/processed/player_index.parquet": b"z"}), "lista interna"),
    (lambda t, o: _rewrite_tar(t, replace={"data/processed/evaluations.parquet": b"outro"}), "sha256"),
    (lambda t, o: _rewrite_tar(t, drop="data/processed/evaluations.parquet"), "faltam"),
    (lambda t, o: _rewrite_tar(t, drop="_artefatos.json"), "sem a lista interna"),
])
def test_bad_artifact_package_changes_nothing(tmp_path, monkeypatch, hf, tamper, msg):
    BN = _site_env(tmp_path, monkeypatch)
    _db(tmp_path / "full.db")
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v1"})
    assert "atualizada" in BN.ensure_site(force_check=True)
    v1 = BN._state()["versao"]
    import time as _t

    _t.sleep(1.1)                                                         # versão nova (carimbo por segundo)
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v2"}, tamper=tamper)
    (tmp_path / "data/processed/evaluations.parquet").write_bytes(b"PAR1v1")   # o que o app tem hoje
    _new_process(monkeypatch)
    with pytest.raises(RuntimeError, match=msg):
        BN.ensure_site(force_check=True)
    assert (tmp_path / "data/processed/evaluations.parquet").read_bytes() == b"PAR1v1"
    st = BN._state()
    assert st["versao"] == v1 and not st.get("pendente")
    assert not list((tmp_path / "data/publicacao/_staging").glob("*"))


def test_live_refresh_only_prepares_and_boot_promotes(tmp_path, monkeypatch, hf):
    import os
    import time as _t

    BN = _site_env(tmp_path, monkeypatch)
    _db(tmp_path / "full.db")
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v1"})
    BN.ensure_site(force_check=True)
    old_db = BN._pointer_db()
    con = sqlite3.connect(old_db)                                         # conexão aberta do app na versão 1
    con.execute("PRAGMA journal_mode=WAL")
    assert con.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4
    # versão 2 publicada: a thread de 6 h só PREPARA
    _t.sleep(1.1)
    (tmp_path / "full.db").unlink()
    _db(tmp_path / "full.db", n=6)
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v2"})
    (tmp_path / "data/processed/evaluations.parquet").write_bytes(b"PAR1v1")   # o que o app tem hoje
    msg = BN.ensure_site(force_check=True, live=True)
    assert "preparada" in msg
    assert BN._pointer_db() == old_db and os.environ["TACTICAL_DB_PATH"] == str(old_db)
    assert (tmp_path / "data/processed/evaluations.parquet").read_bytes() == b"PAR1v1"
    assert con.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4  # quem está aberto não é mexido
    # promoção cai no meio (artefatos): estado continua na versão 1; o início seguinte refaz da preparação
    _new_process(monkeypatch)
    real = BN._promote_artifacts
    monkeypatch.setattr(BN, "_promote_artifacts", lambda s: (_ for _ in ()).throw(OSError("disco cheio")))
    with pytest.raises(OSError):
        BN.boot_promote()
    assert BN._pointer_db() == old_db and BN._state().get("pendente")
    monkeypatch.setattr(BN, "_promote_artifacts", real)
    _new_process(monkeypatch)
    assert "atualizada" in BN.boot_promote()
    new_db = BN._pointer_db()
    assert new_db != old_db and _active_count() == 7
    assert os.environ["TACTICAL_DB_PATH"] == str(new_db)
    assert (tmp_path / "data/processed/evaluations.parquet").read_bytes() == b"PAR1v2"
    assert not BN._state().get("pendente") and not list((tmp_path / "data/publicacao/_staging").glob("*"))
    con.close()


def test_duplicate_refresher_does_nothing(tmp_path, monkeypatch, hf):
    from src.tools import hf_http as H

    BN = _site_env(tmp_path, monkeypatch)
    _db(tmp_path / "full.db")
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v1"})
    monkeypatch.setattr(BN, "LOCK", tmp_path / "data/publicacao/site_refresh.lock")
    with BN._Lock() as held:                                             # outro preparo em andamento
        assert held.ok
        monkeypatch.setattr(H.HFRepo, "download", lambda *a, **k: pytest.fail("baixou com a trava ocupada"))
        assert BN.ensure_site(force_check=True) is None
    assert not BN.LOCK.exists()


def test_manifest_keeps_scout_date_on_daily_update(tmp_path, monkeypatch, hf):
    from src.tools import site_pacote as SP

    monkeypatch.chdir(tmp_path)
    _db(tmp_path / "full.db")
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v1"})
    first = json.loads(hf.files["site/manifest.json"])
    assert first["atualizado_em_scout"] == first["atualizado_em_base"]
    import time as _t

    _t.sleep(1.1)
    SP.build(tmp_path / "full.db", 3, with_artifacts=False, out_dir=tmp_path / "out2", progress=lambda *_: None)
    SP.send(tmp_path / "out2", repo="u/d", progress=lambda *_: None)
    second = json.loads(hf.files["site/manifest.json"])
    assert second["atualizado_em_base"] > first["atualizado_em_base"]
    assert second["atualizado_em_scout"] == first["atualizado_em_scout"]   # o Scout não ficou "diário" por engano


def test_site_workflows_publish_only_on_manual_dispatch():
    names = {f.name for f in Path(".github/workflows").glob("site-*.yml")}
    assert "site-recriar.yml" not in names                                # fora da 1ª versão (não provado no runner)
    t = Path(".github/workflows/site-branch.yml").read_text(encoding="utf-8")
    import re

    on = t.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    assert "workflow_dispatch" in on and "push" not in on and "schedule" not in on
    assert "--force" not in t and "push -f" not in t
    assert re.search(r"(?m)^\s+environment:\s*site\s*$", t)
    # rodada 27y: SHA opcional (vazio = ponta da main), sempre conferido (40 caracteres e pertence à main)
    assert "[0-9a-f]{40}" in t and "merge-base --is-ancestor" in t and "rev-parse origin/main" in t


def test_r28s_live_swap_only_when_idle_and_keeps_old_file(tmp_path, monkeypatch, hf):
    """Rodada 28s: site sempre acordado → a versão nova entra AO VIVO quando ninguém usa o site; o arquivo antigo
    fica no disco (consulta antiga ainda lendo) e só sai no próximo início."""
    import os
    import time as _t

    from src.data_hub import activity

    BN = _site_env(tmp_path, monkeypatch)
    _db(tmp_path / "full.db")
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v1"})
    BN.ensure_site(force_check=True)
    old_db = BN._pointer_db()
    _t.sleep(1.1)
    (tmp_path / "full.db").unlink()
    _db(tmp_path / "full.db", n=6)
    _publish_with_artifacts(tmp_path, hf, {"data/processed/evaluations.parquet": b"PAR1v2"})
    BN.ensure_site(force_check=True, live=True)
    monkeypatch.setattr(activity, "ui_active", lambda *a, **k: True)
    assert BN.live_promote() is None and BN._pointer_db() == old_db          # alguém usando: não troca
    monkeypatch.setattr(activity, "ui_active", lambda *a, **k: False)
    assert "atualizada" in BN.live_promote()
    new_db = BN._pointer_db()
    assert new_db != old_db and os.environ["TACTICAL_DB_PATH"] == str(new_db) and old_db.exists()
    assert (tmp_path / "data/processed/evaluations.parquet").read_bytes() == b"PAR1v2"
    assert BN.live_promote() is None                                         # nada mais pendente
