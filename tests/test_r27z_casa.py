"""Rodada 27z — script único de preparação do PC e guia de casa."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PS = ROOT / "scripts" / "deixar_perfeito.ps1"
DOC = ROOT / "docs" / "CHEGAR_EM_CASA.md"


def test_script_has_bom_and_all_steps():
    raw = PS.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "PowerShell 5.1 precisa do BOM para ler os acentos"
    text = raw.decode("utf-8-sig")
    for piece in ("LocalPort 8501", "agendar_atualizacao.ps1 -Remover", "git merge --ff-only origin/main", "backup/antes-main-", "git ls-files -o --exclude-standard",
                  "CONTINUAR", "-Simular",
                  "requirements.txt", "src.tools.limpeza --respostas-velhas --apagar-copias",
                  "atualizar_tudo.ps1", "--vacuum", "src.tools.diagnostico_lentidao", "publicar_site.ps1"):
        assert piece in text, piece
    # nunca guarda nem mostra segredo, nunca mexe no .env
    code = [l for l in text.splitlines() if not l.lstrip().startswith("#") and "Write-Host" not in l]
    assert not any(".env" in l for l in code)
    assert "AI" "za" not in text


def test_schedule_comes_back_after_removal():
    text = PS.read_text(encoding="utf-8-sig")
    assert text.index("-Remover") < text.rindex("agendar_atualizacao.ps1\n") if "agendar_atualizacao.ps1\n" in text \
        else text.index("-Remover") < text.rindex("agendar_atualizacao.ps1")


def test_home_guide_points_to_script():
    text = DOC.read_text(encoding="utf-8")
    assert "deixar_perfeito.ps1" in text and "PUBLICAR_SITE.md" in text


def test_preserves_local_files_before_git():
    text = PS.read_text(encoding="utf-8-sig")
    body = text[text.index("Titulo \"1."):]
    # cópia física + ramo de segurança vêm antes de stash/checkout
    assert body.index("Copy-Item -LiteralPath") < body.index("git stash push") < body.index("git checkout main")
    assert body.index("git branch \"backup/antes-main-") < body.index("git checkout main")
    # stash sem -u/--all: não esvazia arquivos não rastreados nem ignorados
    stash_lines = [l for l in text.splitlines() if "git stash push" in l]
    assert stash_lines and not any(" -u" in l or "--include-untracked" in l or "--all" in l for l in stash_lines)
    # nada forçado
    for bad in ("checkout -f", "reset --hard", "push --force", "clean -", "stash drop"):
        assert bad not in text


def test_guide_has_simulation_and_undo():
    text = DOC.read_text(encoding="utf-8")
    assert "-Simular" in text and "## D. Como desfazer" in text and "git archive" in text
    assert "git stash push -m \"antes-de-casa\"" not in text
