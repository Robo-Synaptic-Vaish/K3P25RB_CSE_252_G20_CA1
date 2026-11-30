"""Split, tune (CV on training split only), fit and save baseline / Decision Tree / Random Forest."""
import sys, json, time; sys.path.insert(0, "src")
import numpy as np, pandas as pd, joblib
from sklearn.model_selection import train_test_split, GridSearchCV, RandomizedSearchCV, StratifiedKFold
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.dummy import DummyClassifier
from preprocess import load_raw, clean, encode

SEED = 42
raw = load_raw()
tr, va = train_test_split(raw, test_size=0.2, stratify=raw.status_group, random_state=SEED)
trc, info = clean(tr); vac, _ = clean(va, info)
Xtr, ytr = encode(trc); Xva, yva = encode(vac, Xtr.columns)
print("train", Xtr.shape, "validation", Xva.shape)
cv = StratifiedKFold(5, shuffle=True, random_state=SEED)

base = DummyClassifier(strategy="most_frequent").fit(Xtr, ytr)

t = time.time()
gs = GridSearchCV(DecisionTreeClassifier(random_state=SEED),
    {"max_depth": [10, 16, 24, None], "min_samples_leaf": [1, 5, 10], "criterion": ["gini", "entropy"]},
    scoring="f1_macro", cv=cv, n_jobs=-1).fit(Xtr, ytr)
dt = gs.best_estimator_
print("DT best", gs.best_params_, round(gs.best_score_, 4), f"{time.time()-t:.0f}s")

t = time.time()
rs = RandomizedSearchCV(RandomForestClassifier(random_state=SEED, n_jobs=-1),
    {"n_estimators": [100], "max_depth": [20, 30, None], "min_samples_leaf": [1, 2, 4],
     "max_features": ["sqrt"], "class_weight": [None, "balanced_subsample"]},
    n_iter=5, scoring="f1_macro", cv=3, random_state=SEED, n_jobs=1).fit(Xtr, ytr)
rf_params = rs.best_params_
print("RF best", rf_params, round(rs.best_score_, 4), f"{time.time()-t:.0f}s")
rf = RandomForestClassifier(**{**rf_params, "n_estimators": 200}, random_state=SEED, n_jobs=-1).fit(Xtr, ytr)

joblib.dump({"base": base, "dt": dt, "rf": rf, "info": info, "columns": list(Xtr.columns)}, "outputs/models.joblib")
Xtr.assign(status_group=ytr.values, id=tr.id.values).to_pickle("outputs/_train.pkl")
Xva.assign(status_group=yva.values, id=va.id.values).to_pickle("outputs/_val.pkl")
json.dump({"dt_params": gs.best_params_, "dt_cv_f1": gs.best_score_, "rf_params": {**rf_params, "n_estimators": 200},
           "rf_cv_f1": rs.best_score_, "n_train": len(Xtr), "n_val": len(Xva), "n_features_encoded": Xtr.shape[1],
           "n_features_raw": int(trc.drop(columns="status_group").shape[1])},
          open("outputs/train_info.json", "w"), indent=1)
# keep un-encoded validation rows (lat/lon, region etc.) for map & route
va.to_pickle("outputs/_val_raw.pkl")
