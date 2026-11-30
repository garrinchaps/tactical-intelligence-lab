"""Seminário — figura da avaliação do Assistente (lê data/processed/seminario/assistente_result.json)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
r = json.loads((ROOT / "data/processed/seminario/assistente_result.json").read_text(encoding="utf-8"))
rows = r["linhas"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12})
fig, ax = plt.subplots(figsize=(9, 4.6), dpi=150)
cols = 8
for i, x in enumerate(rows):
    cx, cy = i % cols, -(i // cols)
    ok = x["respondeu"] and x["prevista"] == x["esperada"] and x["fatos_ok"] == x["fatos_pedidos"]
    wrong = x["respondeu"] and not ok
    color = "#2563EB" if ok else ("#EF4444" if wrong else "#CBD5E1")
    ax.add_patch(FancyBboxPatch((cx + .06, cy + .06), .88, .88, boxstyle="round,pad=0,rounding_size=.12", fc=color, ec="none"))
    if "qem" in x["pergunta"] or "mesi" in x["pergunta"]:
        ax.text(cx + .5, cy + .5, "erro de\ndigitação", ha="center", va="center", fontsize=7.5, color="white")
ax.set_xlim(0, cols); ax.set_ylim(-(len(rows) - 1) // cols, 1); ax.set_aspect("equal"); ax.axis("off")
n_ok = sum(1 for x in rows if x["respondeu"] and x["prevista"] == x["esperada"] and x["fatos_ok"] == x["fatos_pedidos"])
n_pass = sum(1 for x in rows if not x["respondeu"])
ax.text(cols + .3, .6, f"{n_ok} respondidas com a\nintenção certa e todos\nos fatos certos", color="#2563EB", fontsize=12, va="top", fontweight="bold")
ax.text(cols + .3, -1.5, f"{n_pass} sem confiança (< 55%):\nnão chutou, passou a\npergunta adiante", color="#64748B", fontsize=12, va="top", fontweight="bold")
ax.text(cols + .3, -3.0, f"{len(rows) - n_ok - n_pass} respostas erradas", color="#EF4444", fontsize=12, va="top", fontweight="bold")
ax.set_xlim(0, cols + 3.6)
ax.set_title(f"{len(rows)} perguntas novas sobre a final da Copa 2022 (cada quadrado = 1 pergunta)", fontsize=12)
fig.tight_layout()
out = ROOT / "docs/seminario/figuras/8_assistente.png"
fig.savefig(out, bbox_inches="tight", pad_inches=.15)
print(out)
