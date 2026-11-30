"""Accuracy, macro / per-class F1, confusion matrices (Table + Figure 8) for all three models."""
import sys, json; sys.path.insert(0, "src")
import numpy as np, pandas as pd, joblib, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support, confusion_matrix
plt.rcParams.update({"font.family": "serif", "font.size": 10})

M = joblib.load("outputs/models.joblib")
V = pd.read_pickle("outputs/_val.pkl")
y = V.pop("status_group"); V = V.drop(columns="id")
CL = ["functional", "functional needs repair", "non functional"]
res, cms, perclass, imp = {}, {}, {}, None
for key, name in [("base", "Baseline: Majority class"), ("dt", "Proposed: Decision Tree"), ("rf", "Proposed: Random Forest")]:
    p = M[key].predict(V)
    res[name] = {"accuracy": accuracy_score(y, p), "macro_f1": f1_score(y, p, average="macro")}
    pr, rc, f, _ = precision_recall_fscore_support(y, p, labels=CL, zero_division=0)
    perclass[name] = {c: {"precision": pr[i], "recall": rc[i], "f1": f[i]} for i, c in enumerate(CL)}
    cms[name] = confusion_matrix(y, p, labels=CL)
    print(name, res[name]); print(pd.DataFrame(perclass[name]).T.round(3)); print(cms[name])

# Fig 8 confusion matrices (RF + DT)
fig, axs = plt.subplots(1, 2, figsize=(9, 3.9))
for ax, name in zip(axs, ["Proposed: Decision Tree", "Proposed: Random Forest"]):
    cm = cms[name]; cmn = cm / cm.sum(1, keepdims=True)
    ax.imshow(cmn, cmap="Blues", vmin=0, vmax=1)
    for i in range(3):
        for j in range(3):
            ax.text(j, i, f"{cm[i,j]:,}\n({cmn[i,j]:.0%})", ha="center", va="center", fontsize=8.5,
                    color="white" if cmn[i, j] > .5 else "black")
    ax.set_xticks(range(3)); ax.set_yticks(range(3))
    ax.set_xticklabels(["func.", "needs\nrepair", "non-\nfunc."]); ax.set_yticklabels(["func.", "needs repair", "non-func."])
    ax.set_xlabel("Predicted"); ax.set_ylabel("Actual"); ax.set_title(name.replace("Proposed: ", ""))
plt.tight_layout(); plt.savefig("figures/fig8_confusion.png", dpi=200); plt.close()

# Fig 9 feature importance (RF)
imp = pd.Series(M["rf"].feature_importances_, index=M["columns"])
# aggregate one-hot columns back to original feature
agg = imp.groupby(lambda c: c.split("_")[0] if c.split("_")[0] in
        ("quantity","payment","waterpoint","extraction","source","management","basin","region","water","scheme","permit","public","funder","installer","lga","ward") else c).sum()
top = agg.sort_values(ascending=False).head(12)[::-1]
fig, ax = plt.subplots(figsize=(5.5, 3.8)); ax.barh(top.index, top.values, color="#2c6e9b")
ax.set_xlabel("Aggregated Gini importance")
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig("figures/fig9_importance.png", dpi=200); plt.close()
print(top[::-1].round(3))

json.dump({"results": res, "perclass": perclass, "cm": {k: v.tolist() for k, v in cms.items()},
           "top_importance": top[::-1].round(4).to_dict()}, open("outputs/eval.json", "w"), indent=1)
