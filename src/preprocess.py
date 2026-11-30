"""Data loading, cleaning, feature engineering and encoding."""
import numpy as np
import pandas as pd

DATA = "data"
DROP_COLS = [
    "id", "recorded_by", "num_private",          # identifier / constant / near-constant
    "wpt_name", "subvillage", "scheme_name",     # very high-cardinality free text
    "date_recorded",                              # replaced by engineered features
    "quantity_group", "payment_type", "extraction_type_group",
    "extraction_type_class", "management_group", "quality_group",
    "source_type", "source_class", "waterpoint_type_group",  # duplicates
    "region_code",                                # duplicate of region
]
TOP_N = 30  # categories kept for high-cardinality columns
HIGH_CARD = ["funder", "installer", "lga", "ward"]
ZERO_AS_MISSING = ["longitude", "latitude", "gps_height", "construction_year", "population"]


def load_raw():
    X = pd.read_csv(f"{DATA}/training_values_csv.csv")
    y = pd.read_csv(f"{DATA}/training_labels_csv.csv")
    return X.merge(y, on="id")


def clean(df, fit_info=None):
    """Clean one dataframe. fit_info holds statistics learnt on training data only."""
    df = df.copy()
    fit = fit_info is None
    if fit:
        fit_info = {}
    df["date_recorded"] = pd.to_datetime(df["date_recorded"])
    df["year_recorded"] = df["date_recorded"].dt.year
    df["month_recorded"] = df["date_recorded"].dt.month
    # latitude placeholder is ~ -2e-8, longitude placeholder is 0
    df.loc[df["longitude"] == 0, "longitude"] = np.nan
    df.loc[df["latitude"].abs() < 1e-4, "latitude"] = np.nan
    for c in ["gps_height", "construction_year", "population"]:
        df.loc[df[c] == 0, c] = np.nan
    df["age"] = df["year_recorded"] - df["construction_year"]
    df.loc[df["age"] < 0, "age"] = np.nan
    df["amount_tsh_zero"] = (df["amount_tsh"] == 0).astype(int)
    df["permit"] = df["permit"].map({True: "yes", False: "no"}).fillna("unknown")
    df["public_meeting"] = df["public_meeting"].map({True: "yes", False: "no"}).fillna("unknown")
    df = df.drop(columns=[c for c in DROP_COLS if c in df.columns])

    cat_cols = df.select_dtypes(include="object").columns.drop("status_group", errors="ignore")
    for c in cat_cols:
        df[c] = df[c].fillna("unknown").str.lower().str.strip()

    if fit:
        fit_info["top"] = {c: df[c].value_counts().head(TOP_N).index.tolist() for c in HIGH_CARD}
        num = ["longitude", "latitude", "gps_height", "construction_year", "population", "age"]
        # regional median imputation (fallback: global median)
        fit_info["region_med"] = df.groupby("region")[num].median()
        fit_info["global_med"] = df[num].median()
        fit_info["cat_cols"] = list(cat_cols)
    for c in HIGH_CARD:
        df[c] = df[c].where(df[c].isin(fit_info["top"][c]), "other")
    for c in fit_info["region_med"].columns:
        miss = df[c].isna()
        df[f"{c}_missing"] = miss.astype(int) if c in ("construction_year", "gps_height", "longitude") else 0
        fill = df.loc[miss, "region"].map(fit_info["region_med"][c])
        df.loc[miss, c] = fill.fillna(fit_info["global_med"][c])
    df = df[[c for c in df.columns if not c.endswith("_missing") or c in
             ("construction_year_missing", "gps_height_missing", "longitude_missing")]]
    return df, fit_info


def encode(df, columns=None):
    """One-hot encode categoricals; align to `columns` when given (for validation/test)."""
    target = df["status_group"] if "status_group" in df else None
    X = df.drop(columns=["status_group"], errors="ignore")
    X = pd.get_dummies(X, dtype=int)
    if columns is not None:
        X = X.reindex(columns=columns, fill_value=0)
    return X, target
