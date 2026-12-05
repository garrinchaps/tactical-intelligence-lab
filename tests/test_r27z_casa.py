"""Rodada 27z — script único de preparação do PC e guia de casa."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PS = ROOT / "scripts" / "deixar_perfeito.ps1"
DOC = ROOT / "docs" / "CHEGAR_EM_CASA.md"


def test_script_has_bom_and_all_steps():
    raw = PS.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "PowerShell 5.1 precisa do BOM para ler os acentos"
    text = raw.decode("utf-8-sig")
    for piece in ("LocalPort 8501", "agendar_atualizacao.ps1 -Remover", "git pull --ff-only origin main",
                  "requirements.txt", "src.tools.limpeza --respostas-velhas --apagar-copias",
                  "atualizar_tudo.ps1", "--vacuum", "src.tools.diagnostico_lentidao", "publicar_site.ps1"):
        assert piece in text, piece
    # nunca guarda nem mostra segredo, nunca mexe no .env
    assert ".env" not in text
    assert "AI" "za" not in text


def test_schedule_comes_back_after_removal():
    text = PS.read_text(encoding="utf-8-sig")
    assert text.index("-Remover") < text.rindex("agendar_atualizacao.ps1\n") if "agendar_atualizacao.ps1\n" in text \
        else text.index("-Remover") < text.rindex("agendar_atualizacao.ps1")


def test_home_guide_points_to_script():
    text = DOC.read_text(encoding="utf-8")
    assert "deixar_perfeito.ps1" in text and "PUBLICAR_SITE.md" in text
