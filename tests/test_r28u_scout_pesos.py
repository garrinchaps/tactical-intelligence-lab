"""Rodada 28u — TIL-SCOUT-058: pesos da nota da indicação explícitos, imputação marcada, ordem inalterada."""
import numpy as np

from src.scout import engine as E


def _old(q, r, t, c, u, rf):
    sporting = q if q is not None else 48
    need = 50.0 if u is None else float(u)        # r28v (TIL-SCOUT-076): `u or 50` reproduzia o bug do zero
    return .27 * sporting + .32 * r + .15 * t + .11 * c + .10 * need + .05 * (rf * 100)


def test_nota_igual_a_formula_antiga():
    rng = np.random.default_rng(3)
    for _ in range(200):
        q = None if rng.random() < .2 else float(rng.uniform(40, 90))
        u = None if rng.random() < .2 else (0.0 if rng.random() < .1 else float(rng.uniform(0, 100)))
        r, t, c = (float(x) for x in rng.uniform(0, 100, 3))
        rf = float(rng.uniform(0, 1))
        parts, _ = E.score_parts(q, r, t, c, u, rf)
        assert abs(sum(p["contribuicao"] for p in parts.values()) - _old(q, r, t, c, u, rf)) < 1e-9


def test_pesos_somam_um_e_imputacao_marcada():
    assert abs(sum(E.SCOUT_WEIGHTS.values()) - 1) < 1e-12
    parts, imp = E.score_parts(None, 60, 50, 50, None, .8)
    assert set(imp) == {"qualidade", "urgencia"}
    assert parts["qualidade"]["valor"] == 48 and parts["qualidade"]["imputado"]
    assert not parts["viabilidade"]["imputado"]


def test_sensibilidade_dos_pesos():
    rng = np.random.default_rng(7)
    pl = [E.score_parts(*rng.uniform(30, 90, 5), float(rng.uniform(.3, 1)))[0] for _ in range(40)]
    s = E.weight_sensitivity(pl, delta=.05, top=5)
    assert set(s) == set(E.SCOUT_WEIGHTS) and all(0 <= v <= 1 for v in s.values())
