# Rural Water Point Failure Prediction for Maintenance Scheduling
CA-1 project (CSE-252). Data: DrivenData "Pump it Up: Data Mining the Water Table".

## Setup
    pip install -r requirements.txt
Place `training_values_csv.csv`, `training_labels_csv.csv`, `test_values_csv.csv` in `data/`.

## Run (in order)
    python src/eda.py        # Figures 1-4
    python src/train.py      # split 80/20, tune by CV, fit baseline / Decision Tree / Random Forest  (~6 min on 1 CPU)
    python src/evaluate.py   # accuracy, macro/per-class F1, confusion matrices
    python src/rank.py       # risk scores, Precision@K, ranked list, crew routes, interactive map
    streamlit run app.py     # demo UI

All random seeds are fixed (42). Outputs are written to `outputs/` and `figures/`.
