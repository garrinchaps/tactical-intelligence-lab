"""Rodada 34 — a montagem do Scout não esconde mais uma etapa que falhou, e uma regra de identidade quebrada não chega à tela.

A regressão dos 568 (91a42d9) passou por 2.100 testes e só apareceu na comparação das notas na base real. Duas travas: (1) cada junção de atletas roda
isolada e a falha fica registrada: antes o `except: pass` em volta das cinco calava todas; (2) a fotografia que separa da própria ficha mais de 1% dos
atletas ligados é recusada e a anterior continua (na base real: 5 de 20 mil com a regra certa, 678 com a errada)."""
import pandas as pd
import pytest

from src.scout import engine as E, snapshot as S


def universe(n):
    return pd.DataFrame({"nome": [f"N{i}" for i in range(n)], "qualidade": 60.0, "transfermarkt_id": [str(i) for i in range(n)], "minutos_12m": 900})


def test_uma_juncao_que_falha_nao_derruba_as_outras_e_fica_registrada(monkeypatch):
    done = []
    for name in ("merge_club_aliases", "merge_cross_source_duplicates", "merge_verified_player_duplicates", "merge_identity_gaps"):
        monkeypatch.setattr(E, name, lambda u, name=name: done.append(name) or u.iloc[1:])
    monkeypatch.setattr(E, "merge_cross_source_duplicates", lambda u: 1 / 0)
    monkeypatch.setattr(E, "identity_sanity", lambda u, clubs: pd.concat([u, u.iloc[:2]]))
    monkeypatch.setattr(E, "drop_stale_cadastro", lambda u: u)
    out, report = S.join_identities(universe(10), None)
    assert done == ["merge_club_aliases", "merge_verified_player_duplicates", "merge_identity_gaps"] and len(out) == 9
    assert report["falhas"] == ["merge_cross_source_duplicates: ZeroDivisionError"]
    assert report["etapas"]["merge_club_aliases"] == [10, 9] and report["separados"] == 2 and report["ligados"] == 7


@pytest.mark.parametrize("split, linked, refused", [(5, 20008, False), (678, 20008, True), (691, 20008, True), (30, 400, False), (0, 0, False)])
def test_separacao_em_massa_e_recusada(split, linked, refused):
    data = {"universe": universe(1200), "montagem": {"falhas": [], "etapas": {}, "separados": split, "ligados": linked}}
    reason = S.validate_candidate(data, {"jogadores": 1200})
    assert (reason is not None) is refused and (not refused or "outra pessoa" in reason)
    assert S.validate_candidate(data, None) is None                                      # sem fotografia anterior não há o que manter


def test_a_falha_aparece_no_estado_da_fotografia(tmp_path, monkeypatch):
    from src.scout import completeness as C

    monkeypatch.setattr(S, "SNAP_PATH", tmp_path / "s.pkl")
    monkeypatch.setattr(S, "META_PATH", tmp_path / "m.json")
    meta = S.save({"universe": universe(50), "clubs": pd.DataFrame(), "montagem": {"falhas": ["merge_identity_gaps: KeyError"], "etapas": {}, "separados": 0, "ligados": 50}})
    assert meta["montagem"]["falhas"] and any("merge_identity_gaps" in m for m in C.assess(meta)["motivos"])
    assert not C.assess(meta)["completo"]
