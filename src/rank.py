"""Risk scoring, Precision@K, ranked list for the unlabelled test file, crew routes and interactive map."""
import sys, json; sys.path.insert(0, "src")
import numpy as np, pandas as pd, joblib, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import folium
from sklearn.cluster import KMeans
from preprocess import clean, encode

plt.rcParams.update({"font.family": "serif", "font.size": 10})
M = joblib.load("outputs/models.joblib"); rf, dt = M["rf"], M["dt"]


def risk(model, X):
    """Maintenance risk = P(non functional) + P(functional needs repair) = 1 - P(functional)."""
    P = model.predict_proba(X); cl = list(model.classes_)
    return 1 - P[:, cl.index("functional")]


def precision_at_k(score, need, ks=(100, 500, 1000)):
    o = np.argsort(-score, kind="stable")
    return {k: float(need[o[:k]].mean()) for k in ks}


# ---------- 1. Precision@K on the held-out validation set ----------
V = pd.read_pickle("outputs/_val.pkl"); yv = V.pop("status_group"); V = V.drop(columns="id")
need = (yv != "functional").values
r_rf, r_dt = risk(rf, V), risk(dt, V)
rng = np.random.default_rng(42)
out = {"prevalence_need_maintenance": float(need.mean()),
       "rf": precision_at_k(r_rf, need), "dt": precision_at_k(r_dt, need),
       "random": {k: float(np.mean([need[rng.permutation(len(need))[:k]].mean() for _ in range(200)])) for k in (100, 500, 1000)}}
# precision / recall curve for Fig 10
ks = np.arange(100, 5001, 100); o = np.argsort(-r_rf, kind="stable")
prec = [need[o[:k]].mean() for k in ks]; rec = [need[o[:k]].sum() / need.sum() for k in ks]
fig, ax = plt.subplots(figsize=(5.8, 3.5))
ax.plot(ks, prec, label="Precision@K (Random Forest)", color="#2c6e9b")
ax.plot(ks, rec, label="Recall@K (Random Forest)", color="#c0392b")
ax.axhline(need.mean(), ls="--", color="grey", label=f"Random selection ({need.mean():.1%})")
ax.set_xlabel("K (water points visited)"); ax.set_ylim(0, 1.05); ax.legend(fontsize=8, frameon=False)
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig("figures/fig10_precision_recall_k.png", dpi=200); plt.close()
out["recall_at"] = {k: float(need[o[:k]].sum() / need.sum()) for k in (100, 500, 1000, 2000)}
out["n_val"] = len(need); out["n_need_val"] = int(need.sum())

# ---------- 2. Rank the unlabelled test file (14,850 water points) ----------
T_raw = pd.read_csv("data/test_values_csv.csv")
Tc, _ = clean(T_raw, M["info"]); Xt, _ = encode(Tc, M["columns"])
T = T_raw[["id", "latitude", "longitude", "region", "district_code", "lga", "ward", "wpt_name", "waterpoint_type",
           "extraction_type", "quantity", "management"]].copy()
T["latitude"], T["longitude"] = Tc["latitude"].values, Tc["longitude"].values   # imputed coordinates
T["risk_score"] = risk(rf, Xt)
pred = rf.predict(Xt); T["predicted_status"] = pred
T = T.sort_values("risk_score", ascending=False).reset_index(drop=True)
T.insert(0, "rank", np.arange(1, len(T) + 1))
T["risk_tier"] = pd.cut(T.risk_score, [-.01, .4, .7, 1.01], labels=["Low", "Medium", "High"])
T.to_csv("outputs/ranked_maintenance_list.csv", index=False)
out["test_tiers"] = T.risk_tier.value_counts().to_dict()
out["test_pred_counts"] = T.predicted_status.value_counts().to_dict()


# ---------- 3. Crew route list ----------
def hav(a, b):
    la1, lo1, la2, lo2 = map(np.radians, [a[0], a[1], b[0], b[1]])
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))


def route_len(pts):
    return sum(hav(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def nearest_neighbour(pts, start):
    left = list(range(len(pts))); order = [start]; left.remove(start)
    while left:
        last = pts[order[-1]]; j = min(left, key=lambda i: hav(last, pts[i])); order.append(j); left.remove(j)
    return order


N_CREWS, TOPN = 5, 250   # five crews, 250 highest-risk points = 50 visits each
top = T.head(TOPN).copy()
def balanced_split(idx, k, df):
    """Recursively split points into k geographic groups of (almost) equal size."""
    if k == 1: return [idx]
    sub = df.loc[idx, ["latitude", "longitude"]]
    axis = "latitude" if sub.latitude.std() >= sub.longitude.std() else "longitude"
    order = sub[axis].sort_values().index.tolist()
    k1 = k // 2; cut = round(len(order) * k1 / k)
    return balanced_split(order[:cut], k1, df) + balanced_split(order[cut:], k - k1, df)


top["crew"] = -1
for c, grp in enumerate(balanced_split(top.index.tolist(), N_CREWS, top)): top.loc[grp, "crew"] = c
rows, stats = [], []
for c in range(N_CREWS):
    g = top[top.crew == c].reset_index(drop=True)
    pts = g[["latitude", "longitude"]].values
    start = int(g.risk_score.idxmax())
    order = nearest_neighbour(pts, start)
    rl = route_len(pts[order]); rnd = np.mean([route_len(pts[rng.permutation(len(pts))]) for _ in range(100)])
    stats.append({"crew": c + 1, "stops": len(g), "route_km": rl, "random_order_km": rnd})
    for s, i in enumerate(order, 1):
        r = g.loc[i]; rows.append({"crew": f"Crew {c+1}", "visit_order": s, "id": r["id"], "rank": r["rank"],
                                   "region": r.region, "lga": r.lga, "ward": r.ward, "waterpoint_type": r.waterpoint_type,
                                   "latitude": r.latitude, "longitude": r.longitude, "risk_score": round(r.risk_score, 3)})
R = pd.DataFrame(rows); R.to_csv("outputs/crew_route_list.csv", index=False)
out["route_stats"] = stats
out["route_total_km"] = float(sum(s["route_km"] for s in stats)); out["random_total_km"] = float(sum(s["random_order_km"] for s in stats))

# ---------- 4. Interactive map ----------
cmap = {"High": "#c0392b", "Medium": "#f0a202", "Low": "#2e8b57"}
m = folium.Map(location=[-6.3, 35], zoom_start=6, tiles="cartodbpositron", prefer_canvas=True)
fg = {t: folium.FeatureGroup(name=f"{t} risk ({(T.risk_tier == t).sum():,})", show=True) for t in ("High", "Medium", "Low")}
for r in T.itertuples():
    folium.CircleMarker([r.latitude, r.longitude], radius=3 if r.risk_tier == "High" else 2, weight=0, fill=True,
        fill_color=cmap[r.risk_tier], fill_opacity=.7,
        tooltip=f"#{r.rank} | {r.wpt_name} | {r.region}/{r.lga} | {r.waterpoint_type} | risk {r.risk_score:.2f}").add_to(fg[r.risk_tier])
for f in fg.values(): f.add_to(m)
rc = ["#1f77b4", "#9467bd", "#8c564b", "#17becf", "#e377c2"]
rg = folium.FeatureGroup(name="Crew routes (top 250)", show=True)
for c in range(N_CREWS):
    g = R[R.crew == f"Crew {c+1}"].sort_values("visit_order")
    folium.PolyLine(g[["latitude", "longitude"]].values.tolist(), color=rc[c], weight=2.5, opacity=.9,
                    tooltip=f"Crew {c+1}: {len(g)} stops").add_to(rg)
    for r in g.itertuples():
        folium.CircleMarker([r.latitude, r.longitude], radius=4, color=rc[c], weight=1.5, fill=True, fill_color="#fff",
            fill_opacity=1, tooltip=f"Crew {c+1} stop {r.visit_order} | rank #{r.rank} | {r.ward} | risk {r.risk_score}").add_to(rg)
rg.add_to(m); folium.LayerControl(collapsed=False).add_to(m)
m.get_root().html.add_child(folium.Element(
 '<div style="position:fixed;bottom:25px;left:25px;z-index:9999;background:#fff;padding:8px 12px;border:1px solid #999;'
 'font:12px sans-serif"><b>Risk score</b><br><span style="color:#c0392b">&#9679;</span> High (&ge;0.70)<br>'
 '<span style="color:#f0a202">&#9679;</span> Medium (0.40&ndash;0.70)<br><span style="color:#2e8b57">&#9679;</span> Low (&lt;0.40)</div>'))
m.save("outputs/risk_map.html")
json.dump(out, open("outputs/rank.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
