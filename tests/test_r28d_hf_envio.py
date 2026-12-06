"""Rodada 28d — envio ao Hugging Face: conferência antes, motivo do erro legível, novas tentativas do LFS batch."""
import json

import httpx
import pytest

from src.tools import hf_http
from src.tools.hf_http import HFError, HFRepo

TOK = "hf_" + "t" * 34


def _repo(handler, repo="dono/base"):
    return HFRepo(repo, tok=TOK, client=httpx.Client(transport=httpx.MockTransport(handler)))


def _who(name="dono", role="write", orgs=()):
    return httpx.Response(200, json={"name": name, "orgs": [{"name": o} for o in orgs],
                                     "auth": {"accessToken": {"role": role}}})


def test_preflight_ok():
    def h(req):
        if req.url.path.endswith("whoami-v2"):
            return _who()
        return httpx.Response(200, json={"private": True})
    assert _repo(h).preflight(log=lambda m: None)["privado"] is True


@pytest.mark.parametrize("case,msg", [("read", "LEITURA"), ("outro", "conta 'outro'"), ("sem", "não existe"),
                                      ("tok", "recusado")])
def test_preflight_mensagens(case, msg):
    def h(req):
        if req.url.path.endswith("whoami-v2"):
            if case == "tok":
                return httpx.Response(401)
            return _who(name="outro" if case == "outro" else "dono", role="read" if case == "read" else "write")
        return httpx.Response(404)
    with pytest.raises(HFError) as e:
        _repo(h).preflight(log=lambda m: None)
    assert msg in str(e.value) and TOK not in str(e.value)


def test_erro_mostra_cabecalho_x_error_sem_token():
    def h(req):
        return httpx.Response(400, headers={"X-Error-Message": "Invalid ref"})
    with pytest.raises(HFError) as e:
        _repo(h)._batch("a" * 64, 10)
    assert "Invalid ref" in str(e.value) and TOK not in str(e.value)


def test_batch_tenta_de_novo_e_envia(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"0123456789" * 1000)
    seen = {"batch": [], "put": 0}

    def h(req):
        p = req.url.path
        if p.endswith("/objects/batch"):
            seen["batch"].append((json.loads(req.content), req.headers.get("authorization", "")))
            if len(seen["batch"]) < 3:
                return httpx.Response(400)
            return httpx.Response(200, json={"objects": [{"actions": {"upload": {"href": "https://s3.test/up"}}}]})
        if req.url.host == "s3.test":
            seen["put"] = len(req.read())
            return httpx.Response(200)
        return httpx.Response(200, json={})
    r = _repo(h)
    r.upload({"site/x.bin": f}, "teste", log=lambda m: None)
    assert len(seen["batch"]) == 3
    assert "ref" not in seen["batch"][1][0]
    assert seen["batch"][2][1].startswith("Basic ")
    assert seen["put"] == f.stat().st_size


def test_so_enviar_sem_pacote(tmp_path, monkeypatch):
    from src.tools import site_pacote
    monkeypatch.setattr(site_pacote, "OUT_DIR", tmp_path)
    monkeypatch.setenv("HF_TOKEN", TOK)
    monkeypatch.setattr(hf_http.HFRepo, "preflight", lambda self, log=print: {})
    assert site_pacote.main(["--so-enviar", "--repo", "dono/base"]) == 1


def test_ps1_tem_bom_e_opcoes():
    b = open("scripts/publicar_site.ps1", "rb").read()
    assert b.startswith(b"\xef\xbb\xbf") and b"SoEnviar" in b and b"Conferir" in b


def test_token_curto_ou_ctrl_v_explica_sem_rede():
    def h(req):
        return httpx.Response(400)
    for bad in ["\x16", "abc", "hf_curto"]:
        r = HFRepo("dono/base", tok=bad, client=httpx.Client(transport=httpx.MockTransport(h)))
        with pytest.raises(HFError) as e:
            r.preflight(log=lambda m: None)
        assert "botão direito" in str(e.value)


def test_token_limpa_controle(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "\x16 hf_abc\r\n")
    assert hf_http.token() == "hf_abc"


def test_ps1_le_area_de_transferencia():
    s = open("scripts/publicar_site.ps1", encoding="utf-8-sig").read()
    assert "Get-Clipboard" in s and 'StartsWith("hf_")' in s
