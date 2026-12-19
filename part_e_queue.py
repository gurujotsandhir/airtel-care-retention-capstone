import json
import os
import pandas as pd

def build_queues():
    os.makedirs("outputs", exist_ok=True)
    df_ext = pd.read_csv("outputs/extraction_results.csv")
    df_ext_accepted = df_ext[df_ext["status"] == "accepted"].copy()
    
    df_tickets = pd.read_csv("data/clean/tickets.csv")[["ticket_id", "created_at"]]
    df_scores = pd.read_csv("outputs/churn_scores.csv")[["subscriber_id", "churn_probability", "risk_band"]]
    df_feat = pd.read_csv("outputs/subscriber_features.csv")[["subscriber_id", "churned"]]
    
    # Merge extractions with ticket created_at
    merged = df_ext_accepted.merge(df_tickets, on="ticket_id", how="inner")
    
    # Get subscriber_id from clean tickets
    df_sub_tickets = pd.read_csv("data/clean/tickets.csv")[["ticket_id", "subscriber_id"]]
    merged = merged.merge(df_sub_tickets, on="ticket_id", how="inner")
    
    # Merge with churn scores
    merged = merged.merge(df_scores, on="subscriber_id", how="inner")
    
    # Urgency mapping
    urg_order = {"urgent": 0, "normal": 1, "low": 2}
    merged["urg_rank"] = merged["urgency"].map(urg_order)
    
    # Risk order
    risk_order = {"High": 0, "Medium": 1, "Low": 2}
    merged["risk_rank"] = merged["risk_band"].map(risk_order)
    
    # Queue 1: Urgency only
    q_urg = merged.sort_values(by=["urg_rank", "created_at", "ticket_id"]).head(25).copy()
    
    # Queue 2: Risk aware
    q_risk = merged.sort_values(by=["urg_rank", "risk_rank", "created_at", "ticket_id"]).head(25).copy()
    
    q_risk_out = q_risk[["ticket_id", "subscriber_id", "urgency", "issue_type", "risk_band", "churn_probability"]].copy()
    q_risk_out.to_csv("outputs/priority_queue.csv", index=False)
    
    # Merge churned status to evaluate churn rate
    q_urg_eval = q_urg.merge(df_feat, on="subscriber_id", how="left")
    q_risk_eval = q_risk.merge(df_feat, on="subscriber_id", how="left")
    
    base_churn_rate = round(df_feat["churned"].mean(), 4)
    
    urg_distinct_subs = q_urg_eval["subscriber_id"].nunique()
    urg_churn_rate = round(q_urg_eval.groupby("subscriber_id")["churned"].first().mean(), 4)
    
    risk_distinct_subs = q_risk_eval["subscriber_id"].nunique()
    risk_churn_rate = round(q_risk_eval.groupby("subscriber_id")["churned"].first().mean(), 4)
    
    risk_lift = round(risk_churn_rate / base_churn_rate, 2)
    urg_low_band_count = int((q_urg_eval["risk_band"] == "Low").sum())
    
    with open("outputs/queue_evaluation.json", "w", encoding="utf-8") as f:
        json.dump({
            "base_churn_rate": base_churn_rate,
            "urgency_only_distinct_subscribers": urg_distinct_subs,
            "urgency_only_churn_rate": urg_churn_rate,
            "risk_aware_distinct_subscribers": risk_distinct_subs,
            "risk_aware_churn_rate": risk_churn_rate,
            "risk_aware_lift": risk_lift,
            "urgency_only_low_band_tickets": urg_low_band_count
        }, f, indent=2)

if __name__ == "__main__":
    build_queues()
