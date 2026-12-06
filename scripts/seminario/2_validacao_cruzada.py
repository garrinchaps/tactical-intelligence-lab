"""Protocolo da Copa 2022 (mesmo do repositório) com XGBoost real + previsões fora da amostra para figuras e IC."""
import json, sys, time
import numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score, brier_score_loss
from src.evaluation.protocol import NN_PARAMS, XGB_PARAMS, _make_xgb, xgboost_impl
from src.machine_learning.danger_dataset import BASELINE_FEATURES, MODEL_FEATURES as FEATURES
from src.machine_learning.neural_net import NeuralNetwork

OUT = str(ROOT / "data/processed/seminario") + "/"
d = pd.read_csv(OUT + "danger_full.csv.gz")
if "density_is_360" not in d:
    d["density_is_360"] = d["density_source"].eq("statsbomb_360").astype(float)
d = d.dropna(subset=FEATURES + ["target"]).reset_index(drop=True)
X, Xb, y, g = d[FEATURES].to_numpy(float), d[BASELINE_FEATURES].to_numpy(float), d["target"].to_numpy(int), d["match_id"].to_numpy()
oof = {m: np.zeros(len(y)) for m in ("lr", "lr_all", "xgb", "nn")}
folds, hist = [], []
t0 = time.time()
for f, (tr, va) in enumerate(GroupKFold(n_splits=5).split(X, y, g)):
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(Xb[tr], y[tr])
    lra = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(X[tr], y[tr])
    xgb = _make_xgb().fit(X[tr], y[tr])
    nn = NeuralNetwork(NN_PARAMS["layers"][:0] + [len(FEATURES)] + NN_PARAMS["layers"][1:], NN_PARAMS["learning_rate"],
                       NN_PARAMS["l2"], seed=42 + f, feature_names=FEATURES)
    nn.fit(X[tr], y[tr], epochs=NN_PARAMS["epochs"], batch_size=NN_PARAMS["batch_size"], X_val=X[va], y_val=y[va])
    oof["lr"][va] = lr.predict_proba(Xb[va])[:, 1]; oof["lr_all"][va] = lra.predict_proba(X[va])[:, 1]
    oof["xgb"][va] = xgb.predict_proba(X[va])[:, 1]; oof["nn"][va] = nn.predict_proba(X[va])
    folds.append({"fold": f + 1, "n_val": int(len(va)), "partidas_val": int(len(set(g[va]))),
                  **{f"auc_{m}": round(float(roc_auc_score(y[va], oof[m][va])), 4) for m in oof}})
    hist.append({"train": [float(v) for v in nn.history["train_loss"]], "val": [float(v) for v in nn.history["val_loss"]]})
    print(folds[-1], round(time.time() - t0), "s", flush=True)
pd.DataFrame({"match_id": g, "y": y, **oof}).to_csv(OUT + "oof.csv.gz", index=False, compression="gzip")
# IC 95% pareado por partida (bootstrap de partidas)
rng = np.random.default_rng(0)
mids = np.unique(g); idx_by = {m: np.where(g == m)[0] for m in mids}
boot = {m: [] for m in ("xgb", "nn", "lr_all")}
aucs_b = {m: [] for m in oof}
for _ in range(1000):
    s = np.concatenate([idx_by[m] for m in rng.choice(mids, len(mids), replace=True)])
    a = {m: roc_auc_score(y[s], oof[m][s]) for m in oof}
    for m in oof: aucs_b[m].append(a[m])
    for m in boot: boot[m].append(a[m] - a["lr"])
res = {"xgboost_impl": xgboost_impl(), "amostras": int(len(y)), "partidas": int(len(mids)), "prevalencia": float(y.mean()),
       "variaveis": FEATURES, "variaveis_baseline": BASELINE_FEATURES, "nn_params": NN_PARAMS, "xgb_params": XGB_PARAMS,
       "folds": folds, "nn_hist": hist,
       "auc_oof": {m: round(float(roc_auc_score(y, oof[m])), 4) for m in oof},
       "auc_folds_media_desvio": {m: [round(float(np.mean([f[f"auc_{m}"] for f in folds])), 4),
                                       round(float(np.std([f[f"auc_{m}"] for f in folds])), 4)] for m in oof},
       "ic95_auc": {m: [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)] for m, v in aucs_b.items()},
       "ic95_dif_vs_lr": {m: [round(float(np.percentile(v, 2.5)), 4), round(float(np.mean(v)), 4), round(float(np.percentile(v, 97.5)), 4)]
                          for m, v in boot.items()},
       "brier": {m: round(float(brier_score_loss(y, oof[m])), 4) for m in oof}, "brier_constante": round(float(brier_score_loss(y, np.full(len(y), y.mean()))), 4),
       "segundos": round(time.time() - t0)}
json.dump(res, open(OUT + "cv_result.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: res[k] for k in ("xgboost_impl", "auc_oof", "auc_folds_media_desvio", "ic95_auc", "ic95_dif_vs_lr", "brier", "brier_constante")}, indent=1))
