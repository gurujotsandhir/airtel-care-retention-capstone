import json
import os
import time
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_validate, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
)

from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from imblearn.over_sampling import SMOTE

def run_part_d():
    os.makedirs("outputs", exist_ok=True)

    df = pd.read_csv("outputs/subscriber_features.csv")

    df["tickets_90d"] = df["tickets_90d"].fillna(0).astype(float)
    df["high_priority_tickets"] = df["high_priority_tickets"].fillna(0).astype(float)

    if df["autopay"].dtype == object:
        df["autopay"] = (df["autopay"].str.strip() == "Yes").astype(float)
    else:
        df["autopay"] = df["autopay"].astype(float)

    num_candidates = [
        "tenure_months", "monthly_charges_inr", "support_calls_30d", "autopay",
        "tickets_90d", "avg_resolution_hours", "high_priority_tickets",
        "usage_change_pct", "usage_3m_avg_gb"
    ]
    cat_candidates = ["line", "contract"]
    candidates = num_candidates + cat_candidates
    target = "churned"

    X_raw = df[candidates]
    y = df[target].values

    X_enc = pd.get_dummies(X_raw, columns=cat_candidates, drop_first=True).astype(float)
    feature_names = list(X_enc.columns)

    X_train, X_test, y_train, y_test = train_test_split(
        X_enc, y, test_size=0.2, random_state=42, stratify=y
    )

    train_rows = len(y_train)
    test_rows = len(y_test)
    train_churners = int(y_train.sum())
    test_churners = int(y_test.sum())

    lazy_preds = np.zeros(test_rows)
    lazy_accuracy = float(accuracy_score(y_test, lazy_preds))
    lazy_recall = float(recall_score(y_test, lazy_preds, zero_division=0))

    imp_temp = SimpleImputer(strategy="median")
    scl_temp = StandardScaler()
    X_tr_imp = imp_temp.fit_transform(X_train)
    X_tr_scl = scl_temp.fit_transform(X_tr_imp)

    smote_temp = SMOTE(random_state=42)
    X_sm_tr, y_sm_tr = smote_temp.fit_resample(X_tr_scl, y_train)

    split_baseline = {
        "train_rows": train_rows,
        "test_rows": test_rows,
        "train_churners": train_churners,
        "test_churners": test_churners,
        "lazy_accuracy": round(lazy_accuracy, 4),
        "lazy_recall": round(lazy_recall, 4),
        "smote_train_rows": int(len(y_sm_tr)),
        "smote_train_churners": int(y_sm_tr.sum())
    }
    with open("outputs/split_and_baseline.json", "w", encoding="utf-8") as f:
        json.dump(split_baseline, f, indent=2)

    leak_cols = ["retention_offer_declined", "cancellation_reason"]
    scan_features = num_candidates + leak_cols

    leakage_rows = []
    for f_col in scan_features:
        vals = df[f_col].copy()
        if f_col == "cancellation_reason":
            vals_num = (vals.fillna("").str.strip() != "").astype(float).values
        elif f_col == "retention_offer_declined":
            vals_num = pd.to_numeric(vals, errors="coerce").fillna(0).astype(float).values
        else:
            vals_num = pd.to_numeric(vals, errors="coerce").values
            med_val = np.nanmedian(vals_num)
            vals_num = np.nan_to_num(vals_num, nan=med_val)

        auc = roc_auc_score(y, vals_num)
        single_auc = max(auc, 1.0 - auc)
        flagged = bool(single_auc >= 0.90)
        leakage_rows.append({
            "feature": f_col,
            "single_feature_auc": round(float(single_auc), 3),
            "flagged": flagged
        })

    df_leak_scan = pd.DataFrame(leakage_rows)
    df_leak_scan.to_csv("outputs/leakage_scan.csv", index=False)

    df_leaks = df.copy()
    df_leaks["cancellation_reason_flag"] = (df_leaks["cancellation_reason"].fillna("").str.strip() != "").astype(float)
    df_leaks["retention_offer_declined_flag"] = pd.to_numeric(df_leaks["retention_offer_declined"], errors="coerce").fillna(0).astype(float)

    X_leak_full = pd.concat([X_enc, df_leaks[["cancellation_reason_flag", "retention_offer_declined_flag"]]], axis=1)
    X_tr_l, X_te_l, y_tr_l, y_te_l = train_test_split(
        X_leak_full, y, test_size=0.2, random_state=42, stratify=y
    )

    pipe_clean = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=1000, random_state=42))
    pipe_clean.fit(X_train, y_train)
    y_prob_clean = pipe_clean.predict_proba(X_test)[:, 1]
    clean_test_auc = float(roc_auc_score(y_test, y_prob_clean))

    pipe_leak = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=1000, random_state=42))
    pipe_leak.fit(X_tr_l, y_tr_l)
    y_prob_leak = pipe_leak.predict_proba(X_te_l)[:, 1]
    leak_test_auc = float(roc_auc_score(y_te_l, y_prob_leak))

    lr_leak_model = pipe_leak.named_steps["logisticregression"]
    coefs_leak = np.abs(lr_leak_model.coef_[0])
    max_coef = float(np.max(coefs_leak))
    med_other_coef = float(np.median(coefs_leak[coefs_leak != max_coef]))

    df_leak_comp = pd.DataFrame([
        {
            "variant": "clean",
            "test_auc": round(clean_test_auc, 3),
            "largest_abs_coefficient": round(float(np.max(np.abs(pipe_clean.named_steps["logisticregression"].coef_[0]))), 3),
            "median_abs_other_coefficients": round(float(np.median(np.abs(pipe_clean.named_steps["logisticregression"].coef_[0]))), 3)
        },
        {
            "variant": "with_leaks",
            "test_auc": round(leak_test_auc, 3),
            "largest_abs_coefficient": round(max_coef, 3),
            "median_abs_other_coefficients": round(med_other_coef, 3)
        }
    ])
    df_leak_comp.to_csv("outputs/leakage_model_comparison.csv", index=False)

    models_dict = {
        "lr": LogisticRegression(max_iter=1000, random_state=42),
        "knn_k3": KNeighborsClassifier(n_neighbors=3, metric="euclidean"),
        "knn_k5": KNeighborsClassifier(n_neighbors=5, metric="euclidean"),
        "knn_k7": KNeighborsClassifier(n_neighbors=7, metric="euclidean"),
        "knn_k9": KNeighborsClassifier(n_neighbors=9, metric="euclidean"),
        "knn_k11": KNeighborsClassifier(n_neighbors=11, metric="euclidean"),
        "knn_k7_manhattan": KNeighborsClassifier(n_neighbors=7, p=1),
        "dt_entropy": DecisionTreeClassifier(criterion="entropy", random_state=42),
        "dt_gini": DecisionTreeClassifier(criterion="gini", random_state=42),
        "dt_entropy_d4": DecisionTreeClassifier(criterion="entropy", max_depth=4, random_state=42),
        "rf_10": RandomForestClassifier(n_estimators=10, random_state=42),
        "rf_20": RandomForestClassifier(n_estimators=20, random_state=42),
        "rf_50": RandomForestClassifier(n_estimators=50, random_state=42),
        "rf_100": RandomForestClassifier(n_estimators=100, random_state=42),
        "gb_lr0.1": GradientBoostingClassifier(learning_rate=0.1, max_depth=3, n_estimators=100, random_state=42),
        "gb_lr0.5": GradientBoostingClassifier(learning_rate=0.5, max_depth=3, n_estimators=100, random_state=42)
    }

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    model_comp_rows = []

    for name, m in models_dict.items():
        pipe = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), m)
        t0 = time.time()
        cv_res = cross_validate(
            pipe, X_train, y_train, cv=cv,
            scoring=["f1", "roc_auc", "accuracy"],
            return_train_score=True
        )
        t1 = time.time()

        f1_m = float(np.mean(cv_res["test_f1"]))
        f1_s = float(np.std(cv_res["test_f1"], ddof=1))
        auc_m = float(np.mean(cv_res["test_roc_auc"]))
        auc_s = float(np.std(cv_res["test_roc_auc"], ddof=1))
        acc_m = float(np.mean(cv_res["test_accuracy"]))
        tr_acc_m = float(np.mean(cv_res["train_accuracy"]))
        fit_sec = float((t1 - t0) / 5.0)

        model_comp_rows.append({
            "model": name,
            "cv_f1_mean": round(f1_m, 3),
            "cv_f1_std": round(f1_s, 3),
            "cv_auc_mean": round(auc_m, 3),
            "cv_auc_std": round(auc_s, 3),
            "cv_auc_low": round(auc_m - 2 * auc_s, 3),
            "cv_auc_high": round(auc_m + 2 * auc_s, 3),
            "cv_accuracy_mean": round(acc_m, 3),
            "train_accuracy_mean": round(tr_acc_m, 3),
            "fit_seconds_mean": round(fit_sec, 4)
        })

    df_model_comp = pd.DataFrame(model_comp_rows)
    df_model_comp.to_csv("outputs/model_comparison.csv", index=False)

    imbal_rows = []

    p_none = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=1000, random_state=42))
    p_none.fit(X_train, y_train)
    y_pred_none = p_none.predict(X_test)
    y_prob_none = p_none.predict_proba(X_test)[:, 1]
    imbal_rows.append({
        "strategy": "none",
        "accuracy": round(float(accuracy_score(y_test, y_pred_none)), 3),
        "precision": round(float(precision_score(y_test, y_pred_none, zero_division=0)), 3),
        "recall": round(float(recall_score(y_test, y_pred_none, zero_division=0)), 3),
        "f1": round(float(f1_score(y_test, y_pred_none, zero_division=0)), 3),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob_none)), 3)
    })

    p_bal = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42))
    p_bal.fit(X_train, y_train)
    y_pred_bal = p_bal.predict(X_test)
    y_prob_bal = p_bal.predict_proba(X_test)[:, 1]
    imbal_rows.append({
        "strategy": "class_weight_balanced",
        "accuracy": round(float(accuracy_score(y_test, y_pred_bal)), 3),
        "precision": round(float(precision_score(y_test, y_pred_bal, zero_division=0)), 3),
        "recall": round(float(recall_score(y_test, y_pred_bal, zero_division=0)), 3),
        "f1": round(float(f1_score(y_test, y_pred_bal, zero_division=0)), 3),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob_bal)), 3)
    })

    imp_sm = SimpleImputer(strategy="median")
    scl_sm = StandardScaler()
    X_tr_proc = scl_sm.fit_transform(imp_sm.fit_transform(X_train))
    X_te_proc = scl_sm.transform(imp_sm.transform(X_test))

    smote = SMOTE(random_state=42)
    X_tr_res, y_tr_res = smote.fit_resample(X_tr_proc, y_train)

    lr_sm = LogisticRegression(max_iter=1000, random_state=42)
    lr_sm.fit(X_tr_res, y_tr_res)
    y_pred_sm = lr_sm.predict(X_te_proc)
    y_prob_sm = lr_sm.predict_proba(X_te_proc)[:, 1]
    imbal_rows.append({
        "strategy": "smote",
        "accuracy": round(float(accuracy_score(y_test, y_pred_sm)), 3),
        "precision": round(float(precision_score(y_test, y_pred_sm, zero_division=0)), 3),
        "recall": round(float(recall_score(y_test, y_pred_sm, zero_division=0)), 3),
        "f1": round(float(f1_score(y_test, y_pred_sm, zero_division=0)), 3),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob_sm)), 3)
    })

    df_imbal = pd.DataFrame(imbal_rows)
    df_imbal.to_csv("outputs/imbalance_comparison.csv", index=False)

    thresholds = [round(t, 2) for t in np.arange(0.10, 0.71, 0.05)]
    thresh_rows = []

    for t in thresholds:
        preds = (y_prob_none >= t).astype(int)
        tp = int(np.sum((preds == 1) & (y_test == 1)))
        fp = int(np.sum((preds == 1) & (y_test == 0)))
        fn = int(np.sum((preds == 0) & (y_test == 1)))

        prec = float(precision_score(y_test, preds, zero_division=0))
        rec = float(recall_score(y_test, preds, zero_division=0))
        f1_v = float(f1_score(y_test, preds, zero_division=0))

        net_val = int(tp * 0.35 * 4800 - (tp + fp) * 500)

        thresh_rows.append({
            "threshold": t,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 3),
            "recall": round(rec, 3),
            "f1": round(f1_v, 3),
            "net_value_inr": net_val
        })

    df_thresh = pd.DataFrame(thresh_rows)
    df_thresh.to_csv("outputs/threshold_table.csv", index=False)

    max_net_row = df_thresh.loc[df_thresh["net_value_inr"].idxmax()]
    max_f1_val = df_thresh["f1"].max()
    f1_opt_rows = df_thresh[df_thresh["f1"] == max_f1_val]
    f1_opt_row = f1_opt_rows.loc[f1_opt_rows["threshold"].idxmin()]

    chosen_thresh = {
        "threshold": float(max_net_row["threshold"]),
        "net_value_inr": int(max_net_row["net_value_inr"]),
        "f1_optimal_threshold": float(f1_opt_row["threshold"]),
        "net_value_at_f1_optimal_inr": int(f1_opt_row["net_value_inr"])
    }
    with open("outputs/chosen_threshold.json", "w", encoding="utf-8") as f:
        json.dump(chosen_thresh, f, indent=2)

    lr_model = pipe_clean.named_steps["logisticregression"]
    coefs = lr_model.coef_[0]

    coef_rows = []
    for feat_name, c_val in zip(feature_names, coefs):
        coef_rows.append({
            "feature": feat_name,
            "coefficient": round(float(c_val), 3)
        })
    df_coefs = pd.DataFrame(coef_rows)
    df_coefs.to_csv("outputs/lr_coefficients.csv", index=False)

    oof_probs = cross_val_predict(
        pipe_clean, X_enc, y,
        cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42),
        method="predict_proba"
    )[:, 1]

    oof_auc = float(roc_auc_score(y, oof_probs))
    T_choice = float(max_net_row["threshold"])

    risk_bands = []
    for p_val in oof_probs:
        if p_val >= T_choice:
            risk_bands.append("High")
        elif p_val >= (T_choice / 2.0):
            risk_bands.append("Medium")
        else:
            risk_bands.append("Low")

    df_churn_scores = pd.DataFrame({
        "subscriber_id": df["subscriber_id"],
        "churn_probability": np.round(oof_probs, 4),
        "risk_band": risk_bands
    })
    df_churn_scores.to_csv("outputs/churn_scores.csv", index=False)

    band_counts = df_churn_scores["risk_band"].value_counts().to_dict()
    rows_per_band = {
        "High": int(band_counts.get("High", 0)),
        "Medium": int(band_counts.get("Medium", 0)),
        "Low": int(band_counts.get("Low", 0))
    }

    df_churn_scores["actual_churn"] = y
    churn_rates = {}
    for band_name in ["High", "Medium", "Low"]:
        sub_b = df_churn_scores[df_churn_scores["risk_band"] == band_name]
        if len(sub_b) > 0:
            churn_rates[band_name] = round(float(sub_b["actual_churn"].mean()), 3)
        else:
            churn_rates[band_name] = 0.0

    churn_summary = {
        "oof_roc_auc": round(oof_auc, 3),
        "threshold": T_choice,
        "rows_per_band": rows_per_band,
        "churn_rate_per_band": churn_rates
    }
    with open("outputs/churn_scores_summary.json", "w", encoding="utf-8") as f:
        json.dump(churn_summary, f, indent=2)

    print("Part D Processing Complete!")

if __name__ == "__main__":
    run_part_d()
