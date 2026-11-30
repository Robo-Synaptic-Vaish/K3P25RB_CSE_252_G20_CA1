import re, copy, json, docx
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

SRC = "/mnt/user-data/uploads/CA1_Report_Template__2_.docx"
OUT = "/mnt/user-data/outputs/CA1_Project_Report.docx"
FIG = "/home/claude/proj/figures/"
d = docx.Document(SRC)
P = list(d.paragraphs)                       # snapshot of the ORIGINAL paragraphs (indices as inspected)
E = json.load(open("/home/claude/proj/outputs/eval.json"))
Rk = json.load(open("/home/claude/proj/outputs/rank.json"))

# ------------------------------------------------------------------ helpers
TOKEN = re.compile(r"(\*\*.+?\*\*|\*.+?\*|\[\[.+?\]\])")

def clear(p, keep_first_rpr=False):
    rpr = None
    if keep_first_rpr and p.runs and p.runs[0]._r.rPr is not None:
        rpr = copy.deepcopy(p.runs[0]._r.rPr)
    for ch in list(p._p):
        if ch.tag != qn("w:pPr"):
            p._p.remove(ch)
    return rpr

def rewrite(p, text, keep=False, size=None):
    """Replace paragraph content. **bold**, *italic*, [[placeholder -> yellow highlight]]."""
    base = clear(p, keep_first_rpr=keep)
    for tok in TOKEN.split(text):
        if not tok: continue
        r = p.add_run()
        if base is not None:
            r._r.insert(0, copy.deepcopy(base))
            r.bold = None if "**" in tok else r.bold
        if tok.startswith("**"): r.text = tok[2:-2]; r.bold = True
        elif tok.startswith("[["): r.text = "[" + tok[2:-2] + "]"; r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        elif tok.startswith("*"): r.text = tok[1:-1]; r.italic = True
        else: r.text = tok
        if size: r.font.size = Pt(size)
    return p

def remove(p): p._p.getparent().remove(p._p)

def strip_num(p):
    if p._p.pPr is not None and p._p.pPr.numPr is not None: p._p.pPr.remove(p._p.pPr.numPr)

def clone_after(ref_elm, like, text="", **kw):
    new = copy.deepcopy(like._p); ref_elm.addnext(new)
    np_ = docx.text.paragraph.Paragraph(new, like._parent)
    strip_num(np_)
    rewrite(np_, text, **kw); return np_

def caption(ref_elm, text, like, above=False):
    p = clone_after(ref_elm, like, "")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    m = re.match(r"^((?:Figure|Table) \d+:)(.*)$", text)
    r = p.add_run(m.group(1)); r.bold = True; r.font.size = Pt(10)
    r = p.add_run(m.group(2)); r.font.size = Pt(10)
    p.paragraph_format.space_after = Pt(6); p.paragraph_format.keep_with_next = above
    return p

def figure(ref_elm, path, width, text, like):
    pic = clone_after(ref_elm, like, ""); pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic.paragraph_format.keep_with_next = True; pic.paragraph_format.space_after = Pt(2)
    pic.add_run().add_picture(path, width=Inches(width))
    cap = caption(pic._p, text, like)
    return cap

def set_cell(cell, text, bold=False, size=10, align=None, hl=False):
    p = cell.paragraphs[0]
    for extra in cell.paragraphs[1:]: remove(extra)
    clear(p)
    for tok in TOKEN.split(text):
        if not tok: continue
        r = p.add_run()
        if tok.startswith("**"): r.text = tok[2:-2]; r.bold = True
        elif tok.startswith("[["): r.text = "[" + tok[2:-2] + "]"; r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        else: r.text = tok; r.bold = bold or None
        r.font.size = Pt(size)
    p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.0
    if align: p.alignment = align

def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr(); s = OxmlElement("w:shd")
    s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), fill); tcPr.append(s)

def new_table(after_elm, header, rows, widths, like_tbl, bold_cells=()):
    t = d.add_table(rows=1 + len(rows), cols=len(header)); t.style = like_tbl.style
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(header):
        set_cell(t.rows[0].cells[j], h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER if j else None); shade(t.rows[0].cells[j], "D9E2F3")
    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row):
            set_cell(t.rows[i].cells[j], v, bold=(i, j) in bold_cells, align=WD_ALIGN_PARAGRAPH.CENTER if j else None)
    for row in t.rows:
        for j, w in enumerate(widths): row.cells[j].width = Inches(w)
    after_elm.addnext(t._tbl); return t

def table_before(tbl, text, like):
    cap = copy.deepcopy(like._p); tbl._tbl.addprevious(cap)
    p = docx.text.paragraph.Paragraph(cap, like._parent); strip_num(p); clear(p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    m = re.match(r"^(Table \d+:)(.*)$", text)
    r = p.add_run(m.group(1)); r.bold = True; r.font.size = Pt(10)
    r = p.add_run(m.group(2)); r.font.size = Pt(10)
    p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(4)
    return p

BODY = P[12]            # plain Normal body paragraph used as clone template
pct = lambda x, n=2: f"{100*x:.{n}f}%"
res = E["results"]; pc = E["perclass"]
B, DT, RF = "Baseline: Majority class", "Proposed: Decision Tree", "Proposed: Random Forest"

# ------------------------------------------------------------------ remove "how to use" box
t0 = d.tables[0]; t0._tbl.getparent().remove(t0._tbl)
TBL = list(d.tables)   # [title, declaration, dataset, syllabus, results, contributions]

# ------------------------------------------------------------------ title page
rewrite(P[3], "Rural Water Point Failure Prediction for Maintenance Scheduling", keep=True)
rewrite(P[4], "Course: CSE-252 - [[Course Title]]")
rewrite(P[5], "Section: [[Section]]        Group: [[G No]]")
rewrite(P[7], "Problem source: DrivenData, *Pump it Up: Data Mining the Water Table* [[PS ID, if your allocation lists one]]")
rewrite(P[8], "Submitted to: [[Instructor name]]")
rewrite(P[9], "Date of submission: [[DD-MM-YYYY]]")

# ------------------------------------------------------------------ declaration
rewrite(P[13], "Use of AI tools: [[Claude (Anthropic) was used to help write and run the Python code (preprocessing, model training, "
        "evaluation, ranking, map and Streamlit app) and to draft this report. We reviewed the code, results and text and are responsible "
        "for them. CONFIRM OR EDIT this statement so that it matches what you actually did.]]")

# ------------------------------------------------------------------ abstract
rewrite(P[16],
  "Access to reliable water infrastructure is essential for rural communities in Tanzania. However, identifying which water points are "
  "functioning, need repair or have failed is difficult, which makes maintenance planning and resource allocation hard. This project "
  "develops a machine learning system that classifies water point functionality and prioritises locations for maintenance. It uses the "
  "Tanzanian water point data from the DrivenData competition *Pump it Up: Data Mining the Water Table* (59,400 labelled records), split "
  "80/20 into training and validation sets. A majority-class baseline, a Decision Tree and a Random Forest were compared on the validation set. "
  f"The baseline reached {pct(res[B]['accuracy'])} accuracy and {res[B]['macro_f1']:.3f} macro F1; the Decision Tree reached "
  f"{pct(res[DT]['accuracy'])} and {res[DT]['macro_f1']:.3f}; and the Random Forest reached {pct(res[RF]['accuracy'])} and {res[RF]['macro_f1']:.3f}. "
  "The Random Forest was then used to compute a maintenance risk score (1 minus the predicted probability of “functional”) and rank water points. "
  f"On the validation set, its Precision@100, @500 and @1000 were {pct(Rk['rf']['100'],1)}, {pct(Rk['rf']['500'],1)} and {pct(Rk['rf']['1000'],1)}, "
  f"against about {pct(Rk['prevalence_need_maintenance'],0)} for random selection. For the 14,850 unlabelled test water points the system produces a ranked "
  "maintenance list, an interactive risk map and a crew visit route list, presented in a Streamlit app.")

# ------------------------------------------------------------------ 1.3 (also fix heading-style misuse)
P[75].style = d.styles["Normal"]; P[105].style = d.styles["Normal"]; remove(P[170])
rewrite(P[75],
  "The project is inspired by the competition *Pump it Up: Data Mining the Water Table*, organised by DrivenData in partnership with Taarifa and "
  "the Tanzanian Ministry of Water [1] (https://www.drivendata.org/competitions/7/pump-it-up-data-mining-the-water-table/) [[add the problem ID if your allocation lists one]]. "
  "The competition asks participants to predict the operating condition of water points. Our project is inspired by this problem and is not a full "
  "solution to the competition. We use only the labelled training data, split it ourselves for evaluation, and extend the task with maintenance "
  "prioritisation and routing, which the competition does not require.")
remove(P[78])    # guidance line in 1.4

# ------------------------------------------------------------------ 2. Objectives (evidence lines aligned with what is actually reported)
rewrite(P[86], "*Evidence:* Accuracy and macro F1 of the Decision Tree and Random Forest compared against the majority-class baseline on the same held-out validation data (Table 3, Section 7.2).")
rewrite(P[88], "*Evidence:* Accuracy, macro F1 and per-class F1 of the Random Forest compared with the majority-class baseline and the single Decision Tree (Tables 3 and 4, Section 7.2).")
rewrite(P[90], "*Evidence:* Precision@100, @500 and @1000 of the Random Forest ranking on the validation set (Table 6), and a working demo that provides a ranked maintenance list, an interactive geographical map and a crew visit route list (Section 6.3, Table 5).")

# ------------------------------------------------------------------ 3. Related work
rewrite(P[95], "**Water point mapping and monitoring initiatives.** Efforts such as the Water Point Data Exchange (WPdx) collect and publish water point status data to support sector planning [5]. These tools mostly report current status. Our project differs by predicting status from attributes and turning predictions into a prioritised, routed maintenance plan.")

# ------------------------------------------------------------------ 4.1
rewrite(P[100], "The dataset is the *Pump it Up: Data Mining the Water Table* data, published by DrivenData using data from Taarifa and the Tanzanian Ministry of Water [1]. It is available for use under the competition’s data terms [[check the exact licence/terms on the competition page and state them here]]. We used it for academic purposes only. The competition provides three files: training values (59,400 rows), training labels, and test values (14,850 rows, no labels). The test file has no labels, so all evaluation uses a validation split of the labelled data; the test file is used only to produce the final ranked list, map and routes.")

# ------------------------------------------------------------------ 4.2 table
remove(P[102])
t3 = TBL[2]
assert t3.rows[0].cells[0].text.strip().startswith("Property"), t3.rows[0].cells[0].text
vals = {"Labelled training records": "59,400", "Input features": "39 (plus an ID column)", "Target": "status_group (3 classes)",
        "Feature types": "Numeric, categorical, date, GPS coordinates",
        "Time span": "Recorded 14-10-2002 to 03-12-2013; construction years 1960–2013 (where recorded)",
        "Class: functional": "32,259 (54.3%)", "Class: non functional": "22,824 (38.4%)", "Class: functional needs repair": "4,317 (7.3%)"}
norm = lambda x: re.sub(r"\s+", " ", x.replace("\u00a0", " ")).strip().lower()
for row in t3.rows[1:]:
    k = norm(row.cells[0].text)
    for key, v in vals.items():
        if norm(key) == k: set_cell(row.cells[1], v); set_cell(row.cells[0], key)
newrow = copy.deepcopy(t3.rows[-1]._tr); t3._tbl.append(newrow)
set_cell(t3.rows[-1].cells[0], "Unlabelled test records"); set_cell(t3.rows[-1].cells[1], "14,850 (used only for the final ranking)")
for row in t3.rows[1:]: set_cell(row.cells[0], row.cells[0].text, size=10); 
set_cell(t3.rows[0].cells[0], "Property", bold=True); set_cell(t3.rows[0].cells[1], "Value", bold=True)
table_before(t3, "Table 1: Summary of the dataset", BODY)
rewrite(P[105], "The dataset is imbalanced: the “needs repair” class is only about 7% of records. This is why macro F1 is reported alongside accuracy. Features describe location (latitude, longitude, region, district, ward), the pump (extraction type, water source, waterpoint type), management and payment, water quality and quantity, population served and construction year.")

# ------------------------------------------------------------------ 4.3 EDA
remove(P[107])
eda = [
 (P[108], "fig1_class_distribution.png", 3.6, "Figure 1: Class distribution of status_group.",
  "Figure 1 shows the imbalance: 54.3% of water points are functional, 38.4% are non functional and only 7.3% need repair."),
 (P[109], "fig2_quantity.png", 4.3, "Figure 2: Functionality by water quantity.",
  "Figure 2 shows that water quantity is strongly related to status. Of the water points recorded as “dry”, 96.9% are non functional, compared with 27.5% of those with “enough” water; points with unknown quantity are also mostly non functional (71.2%)."),
 (P[110], "fig3_geo.png", 3.9, "Figure 3: Geographic scatter of water points coloured by status (points drawn in random order).",
  "Figure 3 shows that non-functional points are not spread evenly. The share of non-functional points ranges from 19.5% in Iringa to 64.2% in Lindi and 62.4% in Mtwara (south-east), which motivates a location-aware model and a map output."),
 (P[111], "fig4_age.png", 4.2, "Figure 4: Functionality by construction decade.",
  "Figure 4 shows that older water points fail more often: 63.2% of points built in the 1960s are non functional, falling steadily to 22.2% for those built in the 2010s. Age is therefore engineered as a feature (Section 4.4)."),
]
for p, f, w, cap, txt in eda:
    strip_num(p); rewrite(p, txt)
    pic = clone_after(p._p, BODY, ""); pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic.add_run().add_picture(FIG + f, width=Inches(w)); pic.paragraph_format.keep_with_next = True
    c = caption(pic._p, cap, BODY)
    # move picture+caption BEFORE the text paragraph: text refers to the figure, figure first
    p._p.addprevious(pic._p); p._p.addprevious(c._p)

# ------------------------------------------------------------------ 4.4 preprocessing
remove(P[114])
rewrite(P[115], "**Missing and invalid values:** Zero values in longitude (1,812 rows), construction_year (20,709), gps_height (20,438) and population (21,381), and near-zero latitudes, are placeholders for missing data and were set to missing. They were imputed with the median of the water point’s region, computed on the training split only (global median as fallback). Missing categorical values were set to “unknown”; permit and public_meeting became yes / no / unknown. Missing-indicator flags were added for construction_year, gps_height and longitude.")
rewrite(P[116], "**Redundant features:** 17 columns were dropped: id, recorded_by (constant), num_private (almost always 0), wpt_name, subvillage and scheme_name (high-cardinality free text), region_code (duplicate of region), date_recorded (replaced by engineered features), and near-duplicate columns quantity_group, payment_type, extraction_type_group, extraction_type_class, management_group, quality_group, source_type, source_class and waterpoint_type_group.")
rewrite(P[117], "**Feature engineering:** year_recorded and month_recorded from date_recorded; water point age (year_recorded minus construction_year, set to missing if negative); and an amount_tsh_zero flag, since most amount_tsh values are 0.")
rewrite(P[118], "**Encoding:** High-cardinality categoricals (funder, installer, lga, ward) were grouped (top 30 categories kept, others set to “other”, chosen on the training split) and all categorical variables were one-hot encoded, giving 253 input columns.")
rewrite(P[120], "**Outliers:** Decision trees are robust to extreme values of amount_tsh and population, so none were removed or capped.")
rewrite(P[121], "**Split:** 80% training (47,520 records) / 20% validation (11,880 records), stratified by class, random_state = 42. All imputation statistics and category lists were learnt on the training split only and applied to the validation and test data, to avoid leakage. The validation split was not used for tuning (see Section 5.3).")

# ------------------------------------------------------------------ 5.1 pipeline
remove(P[125])
rewrite(P[126], "Figure 5 shows the pipeline from the raw data to the three outputs.")
rewrite(P[127], "Raw data → Cleaning and preprocessing → Train/validation split → Model training and tuning (Baseline, Decision Tree, Random Forest) → Evaluation (accuracy, macro F1, per-class F1); Random Forest → Risk score → Ranking and Precision@K → Outputs (ranked list, interactive map, crew route list).")
cap5 = figure(P[127]._p, FIG + "fig5_pipeline.png", 6.3, "Figure 5: Block diagram of the system.", BODY)
rewrite(P[128], "*Block explanations:* preprocessing prepares clean features; the models learn to predict functionality; the Random Forest’s predicted probabilities are turned into a maintenance risk score; ranking sorts all water points by this score; the final blocks present the results for planning.")

# ------------------------------------------------------------------ 5.2 baseline
remove(P[131])
rewrite(P[132], f"The baseline is a **majority-class classifier** (scikit-learn DummyClassifier, most_frequent) that predicts “functional” for every water point. It is a fair and standard baseline for imbalanced classification: any useful model must beat what is achievable without using any features. It reaches {pct(res[B]['accuracy'])} accuracy but only {res[B]['macro_f1']:.3f} macro F1, because it never identifies non-functional or needs-repair points. The single Decision Tree is a second, stronger baseline for the Random Forest.")

# ------------------------------------------------------------------ 5.3 proposed method
remove(P[134])
ti = json.load(open("/home/claude/proj/outputs/train_info.json"))
rewrite(P[135], f"**Decision Tree classifier:** An interpretable model that splits data on feature thresholds, chosen for its transparency and as a stronger-than-baseline classifier. Hyperparameters were selected by a grid search with 5-fold stratified cross-validation on the training split (criterion {{gini, entropy}} × max_depth {{10, 16, 24, none}} × min_samples_leaf {{1, 5, 10}}), maximising macro F1. The best setting was criterion = entropy, max_depth = none, min_samples_leaf = 5 (CV macro F1 {ti['dt_cv_f1']:.3f}).")
rewrite(P[136], f"**Random Forest classifier:** An ensemble of decision trees trained on bootstrap samples with random feature subsets, which reduces overfitting and improves stability [2]. It is used to produce class probabilities. A randomised search (5 candidates, 3-fold CV, macro F1) over max_depth {{20, 30, none}}, min_samples_leaf {{1, 2, 4}} and class_weight {{none, balanced_subsample}} selected max_depth = 30, min_samples_leaf = 1, max_features = sqrt and no class weighting (CV macro F1 {ti['rf_cv_f1']:.3f}, 100 trees during search). The final model uses n_estimators = 200 and random_state = 42. The search was deliberately small because of limited compute.")
rewrite(P[137], "**Risk score and ranking:** The maintenance risk score of a water point is P(non functional) + P(functional needs repair) = 1 − P(functional), taken from the Random Forest. Water points are sorted in descending order of this score and split into High (≥ 0.70), Medium (0.40–0.70) and Low (< 0.40) tiers for the map. Quality of the ranking is measured with Precision@K: the fraction of the top-K ranked points that are truly in need of maintenance (non functional or needs repair). Crew routes are built from the 250 highest-risk test points: they are split into five geographic groups of 50 (recursive median split on latitude/longitude) and each group is ordered by a nearest-neighbour heuristic using great-circle distance, starting from its highest-risk point.")

# ------------------------------------------------------------------ 5.4 syllabus table
remove(P[140])
t4 = TBL[3]
assert t4.rows[0].cells[0].text.startswith("Technique")
files = ["4.4 / src/preprocess.py", "4.3 / src/eda.py", "5.2 / src/train.py", "5.3 / src/train.py", "5.3 / src/train.py", "7 / src/evaluate.py", "7.2 / src/rank.py"]
for i, f in enumerate(files, 1):
    c = t4.rows[i].cells
    set_cell(c[0], c[0].text, size=10); set_cell(c[1], c[1].text if "[" not in c[1].text else "[[Unit]]", size=10); set_cell(c[2], f, size=10)
set_cell(t4.rows[1].cells[0], "Missing-value handling, encoding, feature engineering"); set_cell(t4.rows[3].cells[0], "Majority-class baseline")
set_cell(t4.rows[4].cells[0], "Decision Tree classifier; grid search with cross-validation")
rewrite(P[141], "Table 2: Mapping of project techniques to the course syllabus"); P[141].runs[0].bold = False
P[141].runs[0].italic = False
t4._tbl.addprevious(P[141]._p); P[141].paragraph_format.keep_with_next = True
for r in P[141].runs: r.font.size = Pt(10)
# bold label
txt = P[141].text; clear(P[141]); r = P[141].add_run("Table 2:"); r.bold = True; r.font.size = Pt(10)
r = P[141].add_run(txt[len("Table 2:"):]); r.font.size = Pt(10)

# ------------------------------------------------------------------ 6.1 tools
remove(P[145])
rewrite(P[146], "Python 3.12.3 with pandas 3.0.6, NumPy 2.5.4, scikit-learn 1.9.1, matplotlib 3.11.2, folium 0.20.0 for the interactive map, and Streamlit 1.67.0 for the interface. Experiments ran on a single-CPU cloud environment with no GPU; the full pipeline (tuning and training) takes about six minutes.")
remove(P[148])

# ------------------------------------------------------------------ 6.3 UI
remove(P[151]); remove(P[152])
for p in (P[153], P[154], P[155]): remove(p)
anchor = P[156]
rewrite(anchor, "The Streamlit app (app.py) has three tabs. A user can view the highest-risk water points in a table, filter them by region and risk tier, explore all 14,850 test water points on an interactive map (colour-coded by risk tier, with tooltips and the five crew routes), and download the ranked list or any crew’s visit list as CSV for field planning. Figures 6–8 show the three outputs; Figures 7 and 8 are static renderings of the interactive map (outputs/risk_map.html) and route list (outputs/crew_route_list.csv).")
t6 = new_table(anchor._p, ["Crew", "Stops", "Route length (km)", "Random-order length (km)"],
   [[f"Crew {s['crew']}", str(s['stops']), f"{s['route_km']:,.0f}", f"{s['random_order_km']:,.0f}"] for s in Rk["route_stats"]] +
   [["**Total**", "**250**", f"**{Rk['route_total_km']:,.0f}**", f"**{Rk['random_total_km']:,.0f}**"]],
   [1.2, 0.9, 1.7, 2.0], TBL[3])
cap6 = table_before(t6, "Table 5: Crew route lengths (straight-line distance) for the 250 highest-risk test water points; random order = mean of 100 random visit orders", BODY)
last = t6._tbl
for f, w, c in [("fig8_routes", 4.0, "Figure 8: Crew visit routes for the 250 highest-risk water points (grey = all other water points)."),
                ("fig7_map", 4.0, "Figure 7: Map of the 14,850 test water points coloured by risk tier (static rendering of the interactive map)."),
                ("fig6_ranked", 6.0, "Figure 6: Ranked maintenance list showing the highest-risk water points (top 10 rows).")]:
    name = {"fig8_routes": "fig7_routes.png", "fig7_map": "fig6_map.png", "fig6_ranked": "fig5_ranked_list.png"}[f]
    figure(anchor._p, FIG + name, w, c, BODY)

# ------------------------------------------------------------------ 6.4
remove(P[158])
rewrite(P[159], "Install the dependencies with `pip install -r requirements.txt`, then follow the README in the code folder: `python src/eda.py`, `python src/train.py`, `python src/evaluate.py`, `python src/rank.py`, then `streamlit run app.py`.")
# strip stray backticks
for r in P[159].runs: r.text = r.text.replace("`", "")

# ------------------------------------------------------------------ 7.1 setup
remove(P[162])
rewrite(P[163], "All classification results are reported on the 20% validation set (11,880 records) that was not used for training or tuning (hyperparameters were chosen by cross-validation inside the training split). Metrics are accuracy and macro F1-score (important because of the class imbalance), with per-class F1 for the single-tree comparison. The ranking quality of the Random Forest risk scores is measured by Precision@100, Precision@500 and Precision@1000 on the same validation set, where “in need of maintenance” means non functional or needs repair (5,428 of 11,880 records, 45.7%). Results come from a single split with fixed seed 42.")

# ------------------------------------------------------------------ 7.2 results table
remove(P[165])
t5 = TBL[4]
assert t5.rows[0].cells[0].text.strip().startswith("Model")
hdr = ["Model", "Accuracy", "Macro F1", "P@100", "P@500", "P@1000"]
for j, h in enumerate(hdr): set_cell(t5.rows[0].cells[j], h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER if j else None)
rows = [[B, pct(res[B]['accuracy']), f"{res[B]['macro_f1']:.3f}", "-", "-", "-"],
        [DT, pct(res[DT]['accuracy']), f"{res[DT]['macro_f1']:.3f}", pct(Rk['dt']['100'], 1), pct(Rk['dt']['500'], 1), pct(Rk['dt']['1000'], 1)],
        [RF, f"**{pct(res[RF]['accuracy'])}**", f"**{res[RF]['macro_f1']:.3f}**", f"**{pct(Rk['rf']['100'],1)}**", "**" + pct(Rk['rf']['500'], 1) + "**", "**" + pct(Rk['rf']['1000'], 1) + "**"]]
for i, row in enumerate(rows, 1):
    for j, v in enumerate(row): set_cell(t5.rows[i].cells[j], v, align=WD_ALIGN_PARAGRAPH.CENTER if j else None)
set_cell(t5.rows[1].cells[0], rows[0][0]); set_cell(t5.rows[2].cells[0], rows[1][0]); set_cell(t5.rows[3].cells[0], rows[2][0])
# table has 4 rows: header + 3 models
rewrite(P[166], "Table 3: Results on the validation set (P@K = Precision@K; best value in each column in bold)")
txt = P[166].text; clear(P[166]); r = P[166].add_run("Table 3:"); r.bold = True; r.font.size = Pt(10); r = P[166].add_run(txt[8:]); r.font.size = Pt(10)
t5._tbl.addprevious(P[166]._p); P[166].paragraph_format.keep_with_next = True
remove(P[168])
d_acc = 100 * (res[DT]['accuracy'] - res[B]['accuracy']); r_acc = 100 * (res[RF]['accuracy'] - res[B]['accuracy'])
rewrite(P[169], f"The Decision Tree improves accuracy by about {d_acc:.0f} percentage points over the baseline and increases macro F1 from {res[B]['macro_f1']:.3f} to {res[DT]['macro_f1']:.3f}. The Random Forest improves further, to {pct(res[RF]['accuracy'])} accuracy ({r_acc:.0f} points above the baseline, {100*(res[RF]['accuracy']-res[DT]['accuracy']):.1f} above the Decision Tree) and {res[RF]['macro_f1']:.3f} macro F1. Table 4 gives the per-class F1 scores.")
# Table 4 per-class
CL = ["functional", "functional needs repair", "non functional"]
rows4 = []
for m, lab in [(B, "Baseline: Majority class"), (DT, "Proposed: Decision Tree"), (RF, "Proposed: Random Forest")]:
    rows4.append([lab] + [f"{pc[m][c]['f1']:.3f}" for c in CL])
rows4[2] = [rows4[2][0]] + [f"**{x}**" for x in rows4[2][1:]]
rows4.append(["RF precision / recall, needs repair", "-", f"{pc[RF][CL[1]]['precision']:.3f} / {pc[RF][CL[1]]['recall']:.3f}", "-"])
t_4 = new_table(P[169]._p, ["Model", "F1: functional", "F1: needs repair", "F1: non functional"], rows4, [2.6, 1.2, 1.4, 1.4], TBL[3])
c4 = table_before(t_4, "Table 4: Per-class F1 on the validation set", BODY)
# ranking paragraph + Table 5
rk = clone_after(t_4._tbl, BODY,
  f"For ranking, the Random Forest’s top 100 predictions were {pct(Rk['rf']['100'],0)} correct, {pct(Rk['rf']['500'],1)} of the top 500 and {pct(Rk['rf']['1000'],1)} of the top 1000 (Table 6). "
  f"Because {pct(Rk['prevalence_need_maintenance'],1)} of validation water points need maintenance, random selection would be right only about 46% of the time, and the Decision Tree’s ranking reaches only 88–91%. "
  "Precision@K is much higher than recall@K, though: the top 1000 contain only 18.3% of all water points in need of maintenance and the top 2000 contain 36.4% (Figure 9).")
rk.paragraph_format.space_before = Pt(8)
t_5 = new_table(rk._p, ["Ranking method", "P@100", "P@500", "P@1000"],
   [["Random selection (expected)"] + [pct(Rk['random'][k], 1) for k in ("100", "500", "1000")],
    ["Decision Tree risk score"] + [pct(Rk['dt'][k], 1) for k in ("100", "500", "1000")],
    ["Random Forest risk score"] + [f"**{pct(Rk['rf'][k],1)}**" for k in ("100", "500", "1000")]], [2.6, 1.2, 1.2, 1.2], TBL[3])
table_before(t_5, "Table 6: Precision@K of the maintenance ranking on the validation set", BODY)
figure(t_5._tbl, FIG + "fig10_precision_recall_k.png", 4.3, "Figure 9: Precision@K and Recall@K of the Random Forest ranking on the validation set.", BODY)
# fix: figure() inserted directly after table; add spacing paragraph handled by space_after

# ------------------------------------------------------------------ 7.3 error analysis
remove(P[172])
rewrite(P[173], f"Figure 10 shows the confusion matrices on the validation set. For the Random Forest, 89% of functional and 78% of non-functional points are classified correctly, but only 32% (272 of 863) of the “needs repair” points; 440 of them are predicted functional and 151 non functional.")
cm = figure(P[173]._p, FIG + "fig8_confusion.png", 6.3, "Figure 10: Confusion matrices (row-normalised percentages in brackets) of the Decision Tree and Random Forest on the validation set.", BODY)
rewrite(P[174], "The *functional needs repair* class is the hardest to predict because it is small (about 7% of the data) and its features overlap with both other classes; its F1 is only 0.405 for the Random Forest (precision 0.565, recall 0.315).")
rewrite(P[175], "The most costly error is predicting *functional* for a water point that is actually *non functional*: 930 of 4,565 non-functional validation points (20%) were missed this way, whereas 533 functional points (8%) were falsely flagged. A missed failure leaves a community without water, while a false alarm only costs crew time.")
rewrite(P[176], "Noisy or imputed values (GPS, construction year, population) and the absence of maintenance history in the data limit what any model can learn. Figure 11 shows which features matter most: water quantity, location (latitude/longitude), extraction type, waterpoint type and GPS height; the imputed features are among the less important ones, but their large share of missing values (about a third of records) still adds noise.")
fi = figure(P[176]._p, FIG + "fig9_importance.png", 4.3, "Figure 11: Random Forest feature importance (Gini), aggregated over one-hot columns of the same feature.", BODY)

# ------------------------------------------------------------------ 7.4 discussion
remove(P[179])
rewrite(P[180],
  "**Objective 1 was met:** both tree models clearly outperformed the majority-class baseline on accuracy and macro F1, and the Random Forest was best (80.95% accuracy, 0.688 macro F1). "
  "**Objective 2 was met:** accuracy, macro F1 and per-class F1 are reported for the baseline, the single Decision Tree and the Random Forest (Tables 3 and 4); the forest improves on the single tree in every class, but the gain for the needs-repair class is modest (F1 0.349 → 0.405). "
  "**Objective 3 was met:** the Random Forest ranking puts truly at-risk water points at the top (Precision@K ≥ 99% for all tested K versus 88–91% for the Decision Tree), and the system produces a ranked list, a colour-coded interactive map and a crew route list for the 14,850 test water points (Section 6.3). ")
extra = clone_after(P[180]._p, BODY,
  "What worked: location, water quantity and pump type features, and the ensemble over a single tree. What did not: the needs-repair class, which neither model identifies well; we did not try class weighting successfully (the randomised search did not select it by macro F1). "
  "Caveats: Precision@K is high partly because the very top of the list contains easy, confident cases. For example, 64% of the 250 highest-risk test points are recorded as “dry”. Recall is much lower (18.3% at K = 1000), so a short visit list finds the clearest failures but not most of the at-risk fleet. "
  "The crew routes cut the total straight-line travel from about 58,900 km (random visit order) to about 7,500 km, but the top-risk points are spread across the country, so individual routes remain long (up to 2,321 km for one crew); real dispatch would need regional crews, road distances and capacity limits.")

# ------------------------------------------------------------------ 8 limitations
remove(P[182])
rewrite(P[183], "**Limitations.** The data covers roughly 2002–2013 and may not reflect today’s conditions. Labels are a snapshot in time, so a “functional” pump may have failed since. Some fields (GPS, construction year, population) contain placeholder or missing values that had to be imputed. Precision@K measures only the very top of the ranking, and all results come from a single 80/20 split (seed 42) with a modest hyperparameter search; no confidence intervals were computed. There is no labelled test set, so the ranked list, map and routes for the test file could not be scored. The route list uses straight-line distances, a nearest-neighbour heuristic and equal-sized groups of 50 stops, not a full optimisation with road networks and crew capacity. The model has not been validated on new field data.")

# ------------------------------------------------------------------ 9 conclusion
remove(P[187])
rewrite(P[188], f"We built a machine learning system that classifies Tanzanian water points as functional, needing repair or non functional, and turns the predictions into a prioritised maintenance plan. On a held-out validation set, a Decision Tree achieved {pct(res[DT]['accuracy'])} accuracy and {res[DT]['macro_f1']:.3f} macro F1 and a Random Forest {pct(res[RF]['accuracy'])} and {res[RF]['macro_f1']:.3f}, against {pct(res[B]['accuracy'])} and {res[B]['macro_f1']:.3f} for the majority-class baseline, while the Random Forest risk score reached Precision@100 of {pct(Rk['rf']['100'],1)}, Precision@500 of {pct(Rk['rf']['500'],1)} and Precision@1000 of {pct(Rk['rf']['1000'],1)}. The system delivers a ranked list, an interactive map and a crew visit route list through a Streamlit app.")
rewrite(P[189], "**Next steps:** (1) test gradient boosting models and tune the Random Forest more thoroughly; (2) handle class imbalance explicitly (class weights, resampling or threshold tuning) to improve the “needs repair” class; (3) add explainability, such as SHAP, so users can see why a point is high risk; (4) use real road distances, regional crews and crew capacity for optimised routing; (5) evaluate on newer data and by region, with cross-validation and confidence intervals; (6) [[the advanced extension from your allocation, if not completed]].")

# ------------------------------------------------------------------ references
remove(P[192]); remove(P[193])
rewrite(P[194], "[1] DrivenData, “Pump it Up: Data Mining the Water Table,” competition page. https://www.drivendata.org/competitions/7/pump-it-up-data-mining-the-water-table/ (accessed [[DD Mon YYYY]]).")
rewrite(P[198], "[5] Water Point Data Exchange (WPdx), [[add the specific WPdx page or paper you read: title, URL, access date]].")

# ------------------------------------------------------------------ appendices
remove(P[202])
t6c = TBL[5]
assert t6c.rows[0].cells[0].text.startswith("Member")
for i, nm in [(1, "Vaishnavi Singh"), (2, "Isha Rani")]:
    set_cell(t6c.rows[i].cells[0], nm, size=10)
    set_cell(t6c.rows[i].cells[1], "[[State specifically what this member did: code, experiments, report sections, slides]]", size=10)
    set_cell(t6c.rows[i].cells[2], "[[50]]", size=10)
remove(P[204])
tree = ("[[GitHub link, or “submitted as ZIP to the instructor”]]",
        "project/",
        "  README.md  requirements.txt  app.py",
        "  data/     training_values_csv.csv, training_labels_csv.csv,",
        "            test_values_csv.csv",
        "  src/      preprocess.py  eda.py  train.py  evaluate.py  rank.py",
        "  figures/  PNG figures used in this report",
        "  outputs/  ranked_maintenance_list.csv, crew_route_list.csv,",
        "            risk_map.html, eval.json, rank.json, train_info.json",
        "  report/   CA1_Project_Report.docx")
ref = P[203]._p
for line in tree:
    q = clone_after(ref, BODY, line); ref = q._p
    if not line.startswith("[["):
        for r in q.runs: r.font.name = "Courier New"; r.font.size = Pt(9.5)
        q.paragraph_format.line_spacing = 1.0; q.paragraph_format.space_after = Pt(0)
# appendix C
remove(P[207])
fmt_cm = lambda m: "; ".join("/".join(f"{v:,}" for v in row) for row in m)
cc = clone_after(P[206]._p, BODY,
   f"Validation-set confusion matrices as counts (one group per actual class: functional; needs repair; non functional; each group lists predicted functional / needs repair / non functional). "
   f"Decision Tree: {fmt_cm(E['cm'][DT])}. Random Forest: {fmt_cm(E['cm'][RF])}. "
   f"Test-set predictions (14,850 water points) by the Random Forest: {Rk['test_pred_counts']['functional']:,} functional, {Rk['test_pred_counts']['non functional']:,} non functional, {Rk['test_pred_counts']['functional needs repair']:,} needs repair; "
   f"risk tiers: High {Rk['test_tiers']['High']:,}, Medium {Rk['test_tiers']['Medium']:,}, Low {Rk['test_tiers']['Low']:,}.")

# ------------------------------------------------------------------ keep tables together, widths
t5.autofit = False
for row in t5.rows:
    for j, w in enumerate([2.1, 0.8, 0.8, 0.95, 0.95, 1.0]): row.cells[j].width = Inches(w)
for tb in d.tables:
    for ri, row in enumerate(tb.rows):
        trPr = row._tr.get_or_add_trPr(); cs = OxmlElement("w:cantSplit"); trPr.append(cs)
        if ri < len(tb.rows) - 1:
            for c in row.cells:
                for p in c.paragraphs: p.paragraph_format.keep_with_next = True

# make column widths effective in LibreOffice/Word: sync tblGrid with cell widths
for tb in d.tables:
    ws = [c.width for c in tb.rows[0].cells]
    if all(w for w in ws) and len(set(c._tc for c in tb.rows[0].cells)) == len(ws):
        grid = tb._tbl.tblGrid
        for gc, w in zip(grid.findall(qn("w:gridCol")), ws): gc.set(qn("w:w"), str(int(w / 635)))

d.save(OUT); print("saved")
