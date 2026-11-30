import json, sys
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import roc_curve, confusion_matrix
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
E = str(ROOT / "data/processed/seminario") + "/"; F = str(ROOT / "docs/seminario/figuras") + "/"
plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150,
                     "font.family": "DejaVu Sans"})
C = {"lr": "#64748B", "lr_all": "#94A3B8", "xgb": "#F59E0B", "nn": "#2563EB", "nb": "#94A3B8", "kn": "#94A3B8"}
NAME = {"lr": "Logística (3 variáveis)", "lr_all": "Logística (15 variáveis)", "xgb": "XGBoost 3.4.1", "nn": "Rede própria (NumPy)"}
cv = json.load(open(E + "cv_result.json")); oof = pd.read_csv(E + "oof.csv.gz")

# 1 ROC
fig, ax = plt.subplots(figsize=(6, 5.2))
for m in ("lr", "xgb", "nn"):
    fpr, tpr, _ = roc_curve(oof["y"], oof[m]); ax.plot(fpr, tpr, color=C[m], lw=2.2, label=f"{NAME[m]} — AUC {cv['auc_oof'][m]:.3f}")
ax.plot([0, 1], [0, 1], "--", color="#CBD5E1", lw=1.5, label="Acaso — AUC 0,500")
ax.set_xlabel("Taxa de falsos positivos"); ax.set_ylabel("Taxa de verdadeiros positivos")
ax.set_title("Curva ROC fora da amostra (116.771 ações, 64 jogos)", fontsize=12); ax.legend(loc="lower right", fontsize=9.5, frameon=False)
fig.tight_layout(); fig.savefig(F + "1_roc.png"); plt.close(fig)

# 2 AUC por dobra + IC
fig, ax = plt.subplots(figsize=(7, 4.6))
ms = ["lr", "xgb", "nn"]
for j, m in enumerate(ms):
    vals = [f[f"auc_{m}"] for f in cv["folds"]]
    ax.scatter(np.full(5, j) + np.linspace(-.12, .12, 5), vals, color=C[m], s=36, zorder=3, alpha=.8)
    mu, sd = cv["auc_folds_media_desvio"][m]; lo, hi = cv["ic95_auc"][m]
    ax.errorbar(j + .32, mu, yerr=[[mu - lo], [hi - mu]], fmt="o", color="black", capsize=6, ms=7)
    ax.text(j + .40, mu, f"{mu:.3f}\n±{sd:.3f}", va="center", fontsize=10)
ax.axhline(.5, color="#CBD5E1", ls="--"); ax.text(2.55, .503, "acaso", color="#94A3B8", fontsize=9)
ax.set_xticks(range(3)); ax.set_xticklabels([NAME[m] for m in ms], fontsize=10); ax.set_ylim(.49, .70)
ax.set_ylabel("AUC na validação"); ax.set_title("AUC por dobra (pontos) e IC 95% por bootstrap de partidas (barra)", fontsize=11)
fig.tight_layout(); fig.savefig(F + "2_auc_dobras.png"); plt.close(fig)

# 3 diferença vs logística
fig, ax = plt.subplots(figsize=(6.5, 3.3))
for j, m in enumerate(["xgb", "nn", "lr_all"]):
    lo, mu, hi = cv["ic95_dif_vs_lr"][m]
    ax.errorbar(mu, j, xerr=[[mu - lo], [hi - mu]], fmt="o", color=C[m], capsize=6, ms=8, lw=2)
    ax.text(hi + .001, j, f"{mu:+.4f}  [{lo:+.4f}; {hi:+.4f}]", va="center", fontsize=9.5)
ax.axvline(0, color="black", lw=1); ax.set_yticks(range(3)); ax.set_yticklabels([NAME[m] for m in ["xgb", "nn", "lr_all"]])
ax.set_xlim(-.025, .03); ax.set_xlabel("Diferença de AUC contra a logística de 3 variáveis (IC 95%)")
ax.set_title("O intervalo cruza o zero → empate estatístico", fontsize=11)
fig.tight_layout(); fig.savefig(F + "3_diferenca_ic.png"); plt.close(fig)

# 4 curva de aprendizado da rede (dobra 5)
h = cv["nn_hist"][-1]
fig, ax = plt.subplots(figsize=(6.2, 4.2))
ax.plot(range(1, len(h["train"]) + 1), h["train"], color=C["nn"], lw=2, label="treino")
ax.plot(range(1, len(h["val"]) + 1), h["val"], color="#EF4444", lw=2, label="validação (13 jogos fora do treino)")
ax.set_xlabel("Época"); ax.set_ylabel("Entropia cruzada"); ax.legend(frameon=False)
ax.set_title("Rede 15→32→16→1 (ReLU, sigmoide), SGD η=0,05, L2=1e-3", fontsize=11)
fig.tight_layout(); fig.savefig(F + "4_curva_rede.png"); plt.close(fig)

# 5 matriz de confusão (rede, limiar = prevalência)
thr = oof["y"].mean(); cm = confusion_matrix(oof["y"], (oof["nn"] >= thr).astype(int))
fig, ax = plt.subplots(figsize=(5, 4.3)); ax.imshow(cm, cmap="Blues")
lab = [["Verdadeiro negativo", "Falso positivo"], ["Falso negativo", "Verdadeiro positivo"]]
for i in range(2):
    for j in range(2):
        ax.text(j, i, f"{lab[i][j]}\n{cm[i, j]:,}".replace(",", "."), ha="center", va="center", fontsize=10.5,
                color="white" if cm[i, j] > cm.max() / 2 else "black")
ax.set_xticks([0, 1]); ax.set_xticklabels(["prevê: não chuta", "prevê: chuta"]); ax.set_yticks([0, 1]); ax.set_yticklabels(["real: não", "real: sim"])
tp, fn, fp = cm[1, 1], cm[1, 0], cm[0, 1]
ax.set_title(f"Rede própria, limiar {thr:.3f} (prevalência)\nsensibilidade {tp/(tp+fn):.0%} · precisão {tp/(tp+fp):.0%}", fontsize=11)
fig.tight_layout(); fig.savefig(F + "5_matriz_confusao.png"); plt.close(fig)
json.dump({"limiar": float(thr), "matriz": cm.tolist(), "sensibilidade": float(tp/(tp+fn)), "precisao": float(tp/(tp+fp)),
           "acuracia": float((cm[0,0]+tp)/cm.sum()), "acuracia_tudo_zero": float(1-thr)}, open(E + "cm.json", "w"))

# 6 intenção
it = json.load(open(E + "intent_result.json")); cur = it["nn_curva"]
fig, axs = plt.subplots(1, 2, figsize=(10, 4), gridspec_kw={"width_ratios": [1.6, 1]})
axs[0].plot([c["epoca"] for c in cur], [c["perda_treino"] for c in cur], color=C["nn"], lw=2, label="treino")
axs[0].plot([c["epoca"] for c in cur], [c["perda_validacao"] for c in cur], color="#EF4444", lw=2, label="validação")
axs[0].set_xlabel("Época"); axs[0].set_ylabel("Entropia cruzada"); axs[0].legend(frameon=False)
axs[0].set_title("Rede de intenção (hashing 2048 → 64 ReLU → 23 classes, Adam)", fontsize=10.5)
vals = [("Naive Bayes", it["nb"]["acerto_real"], C["nb"]), ("Rede própria", it["nn"]["acerto_real"], C["nn"])]
axs[1].bar([v[0] for v in vals], [100 * v[1] for v in vals], color=[v[2] for v in vals])
for i, v in enumerate(vals): axs[1].text(i, 100 * v[1] + .4, f"{100*v[1]:.1f}%", ha="center")
axs[1].set_ylim(80, 102); axs[1].set_ylabel("% de acerto"); axs[1].set_title(f"Prova real: {it['prova_real_n']} perguntas\nnunca vistas no treino", fontsize=10.5)
fig.tight_layout(); fig.savefig(F + "6_intencao.png"); plt.close(fig)

# 7 modelo de linguagem
lm = json.load(open(E + "lm_result.json")); cur = lm["curva"]
fig, ax = plt.subplots(figsize=(6.4, 4.2))
ax.plot([c["epoca"] for c in cur], [c["ppl_treino"] for c in cur], color=C["nn"], lw=2, label="rede neural — treino")
ax.plot([c["epoca"] for c in cur], [c["ppl_validacao"] for c in cur], color="#EF4444", lw=2, label="rede neural — validação")
ax.axhline(lm["ppl_kn_validacao"], color="#475569", ls="--", lw=1.8, label=f"Kneser-Ney — validação ({lm['ppl_kn_validacao']:.1f})")
ax.set_yscale("log"); ax.set_xlabel("Época"); ax.set_ylabel("Perplexidade (log)"); ax.legend(frameon=False, fontsize=9.5)
ax.set_title(f"Modelo de linguagem neural: {lm['ppl_validacao']:.1f} × Kneser-Ney {lm['ppl_kn_validacao']:.1f}", fontsize=11)
fig.tight_layout(); fig.savefig(F + "7_linguagem.png"); plt.close(fig)
print(open(E + "cm.json").read())
