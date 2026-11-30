"""Exploratory data analysis figures (Figures 1-4)."""
import sys; sys.path.insert(0, "src")
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from preprocess import load_raw

COL = {"functional": "#2e8b57", "functional needs repair": "#f0a202", "non functional": "#c0392b"}
ORDER = ["functional", "functional needs repair", "non functional"]
plt.rcParams.update({"font.family": "serif", "font.size": 10})
df = load_raw()

# Fig 1 class distribution
vc = df.status_group.value_counts().reindex(ORDER)
fig, ax = plt.subplots(figsize=(5.5, 3.4))
b = ax.bar(range(3), vc.values, color=[COL[k] for k in ORDER])
ax.set_xticks(range(3)); ax.set_xticklabels(["functional", "needs repair", "non functional"])
for r, v in zip(b, vc.values): ax.text(r.get_x()+r.get_width()/2, v+500, f"{v:,}\n({v/len(df):.1%})", ha="center", fontsize=9)
ax.set_ylabel("Water points"); ax.set_ylim(0, vc.max()*1.2)
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig("figures/fig1_class_distribution.png", dpi=200); plt.close()

# Fig 2 by quantity
ct = pd.crosstab(df.quantity, df.status_group, normalize="index")[ORDER]
ct = ct.loc[ct["non functional"].sort_values().index]
fig, ax = plt.subplots(figsize=(6.2, 3.4))
left = np.zeros(len(ct))
for k in ORDER:
    ax.barh(ct.index, ct[k], left=left, color=COL[k], label=k.replace("functional needs repair", "needs repair")); left += ct[k].values
ax.set_xlabel("Share of water points"); ax.legend(ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, 1.16), frameon=False)
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig("figures/fig2_quantity.png", dpi=200); plt.close()
print(ct.round(3))

# Fig 3 geographic scatter
g = df[(df.longitude > 0) & (df.latitude < -0.5)]
fig, ax = plt.subplots(figsize=(5.2, 5))
for k in ORDER:
    s = g[g.status_group == k]; ax.scatter(s.longitude, s.latitude, s=1.5, alpha=.5, color=COL[k], label=k, rasterized=True)
ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude"); ax.set_aspect("equal")
ax.legend(markerscale=6, fontsize=8, frameon=False)
plt.tight_layout(); plt.savefig("figures/fig3_geo.png", dpi=200); plt.close()

# Fig 4 by construction decade
d = df[df.construction_year > 0].copy()
d["decade"] = (d.construction_year // 10 * 10).astype(int)
ct4 = pd.crosstab(d.decade, d.status_group, normalize="index")[ORDER]
n4 = d.decade.value_counts()
fig, ax = plt.subplots(figsize=(6, 3.4))
bottom = np.zeros(len(ct4))
for k in ORDER:
    ax.bar(ct4.index.astype(str)+"s", ct4[k], bottom=bottom, color=COL[k], label=k.replace("functional needs repair", "needs repair")); bottom += ct4[k].values
ax.set_ylabel("Share of water points"); ax.set_xlabel("Construction decade")
ax.legend(ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, 1.16), frameon=False)
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig("figures/fig4_age.png", dpi=200); plt.close()
print(ct4.round(3)); print(n4.sort_index())

# facts for report
facts = {
 "n": len(df), "cols": df.shape[1]-2,
 "zero_lon": int((df.longitude == 0).sum()), "zero_cy": int((df.construction_year == 0).sum()),
 "zero_gps": int((df.gps_height == 0).sum()), "zero_pop": int((df.population == 0).sum()),
 "date_min": df.date_recorded.min(), "date_max": df.date_recorded.max(),
 "cy_min": int(df.construction_year[df.construction_year > 0].min()), "cy_max": int(df.construction_year.max()),
 "counts": vc.to_dict(),
}
print(facts)
import json; json.dump(facts, open("outputs/eda_facts.json", "w"), default=str, indent=1)
