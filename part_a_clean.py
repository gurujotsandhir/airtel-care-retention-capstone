import hashlib
import json
import os
import random
import numpy as np
import pandas as pd
from mock_api import MockTicketAPI
from part_a_ingest import fetch_all


def audit_raw_subscribers(raw_path):
    df_raw = pd.read_csv(raw_path, dtype=str, keep_default_na=False)

    plans_df = pd.read_csv("data/plans.csv", dtype=str)
    valid_plan_ids = set(plans_df["plan_id"].str.strip())

    checks = []

    # 1. total rows
    checks.append(("rows", len(df_raw)))

    # 2. exact duplicates
    exact_dups = df_raw.duplicated(keep="first").sum()
    checks.append(("exact_duplicate_rows", int(exact_dups)))

    # 3. key duplicates after dropping exact duplicates
    df_no_exact = df_raw.drop_duplicates(keep="first")
    key_dups = df_no_exact.duplicated(subset=["subscriber_id"], keep="first").sum()
    checks.append(("key_duplicate_rows_after_exact", int(key_dups)))

    def is_missing(val):
        s = str(val).strip()
        return s in ("", "NA", "null", "None")

    # missing checks
    checks.append(
        ("missing_tenure_months", int(df_raw["tenure_months"].apply(is_missing).sum()))
    )
    checks.append(
        (
            "missing_monthly_charges_inr",
            int(df_raw["monthly_charges_inr"].apply(is_missing).sum()),
        )
    )
    checks.append(
        (
            "missing_support_calls_30d",
            int(df_raw["support_calls_30d"].apply(is_missing).sum()),
        )
    )
    checks.append(
        ("missing_plan_id", int(df_raw["plan_id"].apply(is_missing).sum()))
    )

    # distinct raw checks
    checks.append(("contract_distinct_raw", df_raw["contract"].nunique()))
    checks.append(("city_distinct_raw", df_raw["city"].nunique()))

    def tenure_out(val):
        if is_missing(val):
            return False
        try:
            v = int(val)
            return v < 1 or v > 72
        except Exception:
            return True

    checks.append(
        ("tenure_out_of_range", int(df_raw["tenure_months"].apply(tenure_out).sum()))
    )

    def charges_not_pos(val):
        if is_missing(val):
            return False
        try:
            v = float(val)
            return v <= 0
        except Exception:
            return True

    checks.append(
        (
            "monthly_charges_not_positive",
            int(df_raw["monthly_charges_inr"].apply(charges_not_pos).sum()),
        )
    )

    mismatches = 0
    for _, row in df_raw.iterrows():
        t_str, c_str, b_str = (
            row["tenure_months"],
            row["monthly_charges_inr"],
            row["total_billed_inr"],
        )
        if not is_missing(t_str) and not is_missing(c_str) and not is_missing(b_str):
            try:
                t = int(t_str)
                c = float(c_str)
                b = float(b_str)
                if 1 <= t <= 72 and c > 0:
                    if abs(b - (t * c)) > 0.01:
                        mismatches += 1
            except Exception:
                pass
    checks.append(("billing_total_mismatch", mismatches))

    unparseable = 0
    for val in df_raw["signup_date"]:
        if is_missing(val):
            unparseable += 1
        else:
            p = pd.to_datetime(val, errors="coerce")
            if pd.isna(p):
                unparseable += 1
    checks.append(("unparseable_signup_date", unparseable))

    unknown_plan = 0
    for val in df_raw["plan_id"]:
        v = str(val).strip()
        if v not in ("", "NA", "null", "None") and v not in valid_plan_ids:
            unknown_plan += 1
    checks.append(("unknown_plan_id", unknown_plan))

    audit_df = pd.DataFrame(checks, columns=["check", "value"])
    audit_df.to_csv("outputs/audit_report.csv", index=False)
    return audit_df


def clean_subscribers():
    df = pd.read_csv("data/raw_subscribers.csv", dtype=str, keep_default_na=False)

    for col in df.columns:
        df[col] = df[col].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)

    for col in df.columns:
        if col != "cancellation_reason":
            df[col] = df[col].replace(["", "NA", "null", "None"], np.nan)

    df["name"] = df["name"].fillna("").str.title()
    df["phone"] = df["phone"].fillna("").str.replace(r"\D", "", regex=True).str[-10:]

    def norm_contract(c):
        if pd.isna(c) or not str(c).strip():
            return np.nan
        s = str(c).lower().replace(" ", "-")
        if "mnth" in s:
            s = "month-to-month"
        return s

    df["contract"] = df["contract"].apply(norm_contract)
    df["city"] = df["city"].fillna("").str.title()

    exact_dropped = len(df) - len(df.drop_duplicates(keep="first"))
    df = df.drop_duplicates(keep="first")

    df["last_updated_dt"] = pd.to_datetime(df["last_updated"], errors="coerce")
    df = df.sort_values(["subscriber_id", "last_updated_dt"], ascending=[True, True])
    stale_dropped = len(df) - len(
        df.drop_duplicates(subset=["subscriber_id"], keep="last")
    )
    df = df.drop_duplicates(subset=["subscriber_id"], keep="last").drop(
        columns=["last_updated_dt"]
    )

    plans_df = pd.read_csv("data/plans.csv", dtype=str)
    valid_plans = set(plans_df["plan_id"].str.strip())

    rejected_rows = []
    valid_sub_mask = []
    for _, row in df.iterrows():
        pid = row["plan_id"]
        if pd.isna(pid) or not str(pid).strip():
            rejected_rows.append(
                {
                    "entity": "subscriber",
                    "record_id": row["subscriber_id"],
                    "reason": "missing_plan_id",
                }
            )
            valid_sub_mask.append(False)
        elif str(pid).strip() not in valid_plans:
            rejected_rows.append(
                {
                    "entity": "subscriber",
                    "record_id": row["subscriber_id"],
                    "reason": "unknown_plan_id",
                }
            )
            valid_sub_mask.append(False)
        else:
            valid_sub_mask.append(True)

    df = df[valid_sub_mask].copy()
    rejected_subs_count = len(rejected_rows)

    tenure_raw_missing = df["tenure_months"].isna().copy()
    charges_raw_missing = df["monthly_charges_inr"].isna().copy()
    calls_raw_missing = df["support_calls_30d"].isna().copy()

    df["tenure_num"] = pd.to_numeric(df["tenure_months"], errors="coerce")
    df["charges_num"] = pd.to_numeric(df["monthly_charges_inr"], errors="coerce")
    df["calls_num"] = pd.to_numeric(df["support_calls_30d"], errors="coerce")

    df.loc[(df["tenure_num"] < 1) | (df["tenure_num"] > 72), "tenure_num"] = np.nan
    df.loc[df["charges_num"] <= 0, "charges_num"] = np.nan

    df["tenure_months_imputed"] = tenure_raw_missing | df["tenure_num"].isna()
    df["monthly_charges_inr_imputed"] = (
        charges_raw_missing | df["charges_num"].isna()
    )
    df["support_calls_30d_imputed"] = calls_raw_missing | df["calls_num"].isna()

    tenure_med = df["tenure_num"].median()
    calls_med = df["calls_num"].median()

    df["tenure_num"] = df["tenure_num"].fillna(tenure_med)
    df["calls_num"] = df["calls_num"].fillna(calls_med)

    plan_charge_medians = df.groupby("plan_id")["charges_num"].transform("median")
    df["charges_num"] = df["charges_num"].fillna(plan_charge_medians)

    df["signup_dt"] = pd.to_datetime(df["signup_date"], errors="coerce")
    df["signup_date_invalid"] = df["signup_dt"].isna()
    df["signup_date"] = df["signup_dt"].dt.strftime("%Y-%m-%d").fillna("")

    df["total_billed_num"] = pd.to_numeric(
        df["total_billed_inr"], errors="coerce"
    )
    no_impute = (~df["tenure_months_imputed"]) & (~df["monthly_charges_inr_imputed"])
    df["billing_mismatch"] = False
    mismatch_cond = no_impute & (
        abs(df["total_billed_num"] - (df["tenure_num"] * df["charges_num"])) > 0.01
    )
    df.loc[mismatch_cond, "billing_mismatch"] = True

    df["tenure_months"] = df["tenure_num"].astype(int)
    df["monthly_charges_inr"] = df["charges_num"].round(2)
    df["support_calls_30d"] = df["calls_num"].astype(int)
    df["retention_offer_declined"] = (
        pd.to_numeric(df["retention_offer_declined"], errors="coerce")
        .fillna(0)
        .astype(int)
    )
    df["churned"] = (
        pd.to_numeric(df["churned"], errors="coerce").fillna(0).astype(int)
    )

    cols_out = [
        "subscriber_id",
        "name",
        "phone",
        "city",
        "plan_id",
        "contract",
        "tenure_months",
        "monthly_charges_inr",
        "support_calls_30d",
        "autopay",
        "signup_date",
        "cancellation_reason",
        "retention_offer_declined",
        "churned",
        "tenure_months_imputed",
        "monthly_charges_inr_imputed",
        "support_calls_30d_imputed",
        "billing_mismatch",
        "signup_date_invalid",
    ]

    df_out = df.sort_values("subscriber_id").reset_index(drop=True)[cols_out]
    os.makedirs("data/clean", exist_ok=True)
    df_out.to_csv("data/clean/subscribers.csv", index=False)

    return (
        df_out,
        rejected_rows,
        {
            "exact_duplicates_dropped": exact_dropped,
            "stale_key_duplicates_dropped": stale_dropped,
            "rejected_subscribers": rejected_subs_count,
            "imputed_tenure_months": int(df["tenure_months_imputed"].sum()),
            "imputed_monthly_charges_inr": int(
                df["monthly_charges_inr_imputed"].sum()
            ),
            "imputed_support_calls_30d": int(df["support_calls_30d_imputed"].sum()),
            "billing_mismatch_flagged": int(df["billing_mismatch"].sum()),
            "signup_date_invalid_flagged": int(df["signup_date_invalid"].sum()),
            "subscribers_out": len(df_out),
        },
    )


def run_imputation_experiment():
    df_clean = pd.read_csv("data/clean/subscribers.csv")
    df_raw = pd.read_csv(
        "data/raw_subscribers.csv", dtype=str, keep_default_na=False
    )

    def valid_raw_charge(val):
        if str(val).strip() in ("", "NA", "null", "None"):
            return False
        try:
            return float(val) > 0
        except Exception:
            return False

    valid_sub_ids = set(
        df_raw[df_raw["monthly_charges_inr"].apply(valid_raw_charge)][
            "subscriber_id"
        ]
    )

    exp_df = (
        df_clean[df_clean["subscriber_id"].isin(valid_sub_ids)]
        .sort_values("subscriber_id")
        .reset_index(drop=True)
    )
    n = len(exp_df)

    rng = random.Random(7)
    sample_indices = rng.sample(range(n), 200)

    actual_charges = exp_df.loc[sample_indices, "monthly_charges_inr"].values

    remaining_mask = pd.Series(True, index=exp_df.index)
    remaining_mask.iloc[sample_indices] = False
    train_exp = exp_df[remaining_mask]

    g_mean = train_exp["monthly_charges_inr"].mean()
    mae_g_mean = np.mean(np.abs(actual_charges - g_mean))

    g_med = train_exp["monthly_charges_inr"].median()
    mae_g_med = np.mean(np.abs(actual_charges - g_med))

    plan_meds = (
        train_exp.groupby("plan_id")["monthly_charges_inr"].median().to_dict()
    )
    sample_plans = exp_df.loc[sample_indices, "plan_id"].values
    pred_plan_med = np.array([plan_meds[p] for p in sample_plans])
    mae_p_med = np.mean(np.abs(actual_charges - pred_plan_med))

    exp_results = pd.DataFrame(
        [
            {"strategy": "global_mean", "mae_inr": round(float(mae_g_mean), 2)},
            {"strategy": "global_median", "mae_inr": round(float(mae_g_med), 2)},
            {"strategy": "plan_median", "mae_inr": round(float(mae_p_med), 2)},
        ]
    )
    exp_results.to_csv("outputs/imputation_experiment.csv", index=False)


def main():
    os.makedirs("outputs", exist_ok=True)

    print("Auditing raw subscribers...")
    audit_raw_subscribers("data/raw_subscribers.csv")

    print("Cleaning subscribers...")
    df_clean_subs, rej_subs, clean_stats = clean_subscribers()
    clean_sub_ids = set(df_clean_subs["subscriber_id"])

    print("Fetching and cleaning tickets...")
    api = MockTicketAPI()
    raw_tickets, ingest_stats = fetch_all(api, per_page=50, sleep_fn=lambda s: None)

    clean_tickets = []
    rej_tickets = []
    for t in raw_tickets:
        if t["subscriber_id"] in clean_sub_ids:
            clean_tickets.append(t)
        else:
            rej_tickets.append(
                {
                    "entity": "ticket",
                    "record_id": t["ticket_id"],
                    "reason": "orphan_subscriber",
                }
            )

    df_tickets = (
        pd.DataFrame(clean_tickets).sort_values("ticket_id").reset_index(drop=True)
    )
    df_tickets.to_csv("data/clean/tickets.csv", index=False)

    print("Cleaning monthly usage...")
    df_usage = pd.read_csv("data/monthly_usage.csv")
    rej_usage = []

    clean_usage_mask = df_usage["subscriber_id"].isin(clean_sub_ids)
    for _, row in df_usage[~clean_usage_mask].iterrows():
        rej_usage.append(
            {
                "entity": "monthly_usage",
                "record_id": f"{row['subscriber_id']}|{row['month']}",
                "reason": "orphan_subscriber",
            }
        )

    df_clean_usage = df_usage[clean_usage_mask].copy()
    df_clean_usage.to_csv("data/clean/monthly_usage.csv", index=False)

    all_rej = rej_subs + rej_tickets + rej_usage
    pd.DataFrame(all_rej).to_csv("outputs/rejected_rows.csv", index=False)

    with open("data/clean/subscribers.csv", "rb") as f:
        sha1 = hashlib.sha256(f.read()).hexdigest()

    clean_subscribers()
    with open("data/clean/subscribers.csv", "rb") as f:
        sha2 = hashlib.sha256(f.read()).hexdigest()

    clean_stats["tickets_out"] = len(df_tickets)
    clean_stats["usage_rows_out"] = len(df_clean_usage)
    clean_stats["rejected_tickets"] = len(rej_tickets)
    clean_stats["rejected_usage_rows"] = len(rej_usage)
    clean_stats["sha256_run1"] = sha1
    clean_stats["sha256_run2"] = sha2

    with open("outputs/clean_log.json", "w", encoding="utf-8") as f:
        json.dump(clean_stats, f, indent=2)

    print("Running imputation experiment...")
    run_imputation_experiment()
    print("Part A Processing Complete!")


if __name__ == "__main__":
    main()
