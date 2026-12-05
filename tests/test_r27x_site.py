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
    assert sqlite3.connect(tmp_path / "db/site.db").execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4
    monkeypatch.setattr(BN, "MIN_DB_BYTES", 0)
    assert BN.ensure_site(force_check=True) is None                             # mesmo sha: nada a baixar
    # arquivo corrompido no servidor → recusa e mantém a base
    hf.files["site/nucleo.db.gz"] = gzip.compress(b"lixo")
    st = json.loads((tmp_path / "data/site_versao.json").read_text())
    st["sha"] = {}
    (tmp_path / "data/site_versao.json").write_text(json.dumps(st))
    with pytest.raises(RuntimeError, match="não confere"):
        BN.ensure_site(force_check=True)
    assert sqlite3.connect(tmp_path / "db/site.db").execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 4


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
    BN.ensure_site(force_check=True)
    assert not (tmp_path.parent / "fora.txt").exists()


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
    return sqlite3.connect(tmp_path / "db/site.db").execute("SELECT COUNT(*) FROM matches").fetchone()[0]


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

    monkeypatch.setattr(H.HFRepo, "download", boom)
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
