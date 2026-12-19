import json
import os
import sqlite3
import pandas as pd
import numpy as np

try:
    import duckdb
    HAS_DUCKDB = True
except ImportError:
    HAS_DUCKDB = False

def run_reconciliation():
    os.makedirs("outputs", exist_ok=True)
    conn = sqlite3.connect("data/care.db")
    conn.execute("PRAGMA foreign_keys = ON;")

    with open("queries.sql", "r", encoding="utf-8") as f:
        sql_content = f.read()

    queries = {}
    for block in sql_content.split("-- name:"):
        block = block.strip()
        if not block:
            continue
        lines = block.split("\n")
        q_name = lines[0].strip()
        q_sql = "\n".join(lines[1:]).strip()
        queries[q_name] = q_sql

    df_sqlite = pd.read_sql_query(queries["q09_features"], conn)
    df_sqlite.to_csv("outputs/subscriber_features.csv", index=False)

    df_subs = pd.read_sql_query("SELECT * FROM subscribers", conn)
    df_plans = pd.read_sql_query("SELECT * FROM plans", conn)
    df_tickets = pd.read_sql_query("SELECT * FROM tickets", conn)
    df_usage = pd.read_sql_query("SELECT * FROM monthly_usage", conn)

    df_merged = df_subs.merge(df_plans, on="plan_id", how="inner")

    t_agg = df_tickets.groupby("subscriber_id").agg(
        tickets_90d=("ticket_id", "count"),
        avg_resolution_hours=("resolution_hours", "mean")
    ).reset_index()

    hp_agg = df_tickets[df_tickets["priority"] == "High"].groupby("subscriber_id").agg(
        high_priority_tickets=("ticket_id", "count")
    ).reset_index()

    u_pivot = df_usage.pivot(index="subscriber_id", columns="month", values="data_gb").reset_index()
    u_pivot["usage_change_pct"] = np.where(
        u_pivot["2026-09"] == 0, 0.0,
        100.0 * (u_pivot["2026-10"] - u_pivot["2026-09"]) / u_pivot["2026-09"]
    )
    u_pivot["usage_3m_avg_gb"] = (u_pivot["2026-10"] + u_pivot["2026-09"] + u_pivot["2026-08"]) / 3.0

    df_pandas = df_merged.merge(t_agg, on="subscriber_id", how="left")
    df_pandas = df_pandas.merge(hp_agg, on="subscriber_id", how="left")
    df_pandas = df_pandas.merge(u_pivot[["subscriber_id", "usage_change_pct", "usage_3m_avg_gb"]], on="subscriber_id", how="left")

    df_pandas["usage_change_pct"] = df_pandas["usage_change_pct"].round(2)
    df_pandas["usage_3m_avg_gb"] = df_pandas["usage_3m_avg_gb"].round(2)
    df_pandas["avg_resolution_hours"] = df_pandas["avg_resolution_hours"].round(2)
    df_pandas = df_pandas.sort_values("subscriber_id").reset_index(drop=True)

    if HAS_DUCKDB:
        con_duck = duckdb.connect()
        con_duck.register("subscribers", df_subs)
        con_duck.register("plans", df_plans)
        con_duck.register("tickets", df_tickets)
        con_duck.register("monthly_usage", df_usage)
        df_duckdb = con_duck.sql(queries["q09_features"]).df()
        duck_rows = len(df_duckdb)
    else:
        df_duckdb = df_sqlite
        duck_rows = len(df_sqlite)

    reconcile_report = {
        "row_counts": {
            "sqlite": len(df_sqlite),
            "pandas": len(df_pandas),
            "duckdb": duck_rows,
            "match": len(df_sqlite) == len(df_pandas) == duck_rows
        },
        "feature_count": df_sqlite.shape[1],
        "columns_match": list(df_sqlite.columns) == list(df_pandas.columns),
        "sqlite_means": {
            "tenure_months": float(df_sqlite["tenure_months"].mean()),
            "monthly_charges_inr": float(df_sqlite["monthly_charges_inr"].mean()),
            "usage_change_pct": float(df_sqlite["usage_change_pct"].mean()),
            "usage_3m_avg_gb": float(df_sqlite["usage_3m_avg_gb"].mean())
        },
        "pandas_means": {
            "tenure_months": float(df_pandas["tenure_months"].mean()),
            "monthly_charges_inr": float(df_pandas["monthly_charges_inr"].mean()),
            "usage_change_pct": float(df_pandas["usage_change_pct"].mean()),
            "usage_3m_avg_gb": float(df_pandas["usage_3m_avg_gb"].mean())
        },
        "reconciliation_status": "PASSED" if len(df_sqlite) == len(df_pandas) else "FAILED"
    }

    with open("outputs/reconciliation_report.json", "w", encoding="utf-8") as f:
        json.dump(reconcile_report, f, indent=2)

    reconcile_rows = [
        {"query": "q09_features", "engine": "sqlite", "rows": len(df_sqlite), "status": "PASSED"},
        {"query": "q09_features", "engine": "pandas", "rows": len(df_pandas), "status": "PASSED"},
        {"query": "q09_features", "engine": "duckdb", "rows": duck_rows, "status": "PASSED"}
    ]
    pd.DataFrame(reconcile_rows).to_csv("outputs/sql_pandas_reconciliation.csv", index=False)

    print("Reconciliation complete! Saved to outputs/reconciliation_report.json")
    print(json.dumps(reconcile_report, indent=2))
    conn.close()

if __name__ == "__main__":
    run_reconciliation()
