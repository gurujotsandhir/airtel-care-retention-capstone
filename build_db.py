import os
import sqlite3
import pandas as pd

def build_database(db_path="data/care.db", schema_path="schema.sql"):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")

    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    conn.executescript(schema_sql)

    plans_df = pd.read_csv("data/plans.csv")
    subs_df = pd.read_csv("data/clean/subscribers.csv")
    agents_df = pd.read_csv("data/agents.csv")
    tickets_df = pd.read_csv("data/clean/tickets.csv")
    usage_df = pd.read_csv("data/clean/monthly_usage.csv")

    if "autopay" in subs_df.columns:
        subs_df["autopay"] = subs_df["autopay"].apply(lambda x: 1 if str(x).strip().lower() in ["yes", "1", "true"] else 0)

    sub_cols = [
        "subscriber_id", "name", "phone", "city", "plan_id", "contract",
        "tenure_months", "monthly_charges_inr", "support_calls_30d", "autopay",
        "signup_date", "cancellation_reason", "retention_offer_declined", "churned"
    ]
    sub_cols = [c for c in sub_cols if c in subs_df.columns]
    subs_df_filtered = subs_df[sub_cols]

    plans_df.to_sql("plans", conn, if_exists="append", index=False)
    subs_df_filtered.to_sql("subscribers", conn, if_exists="append", index=False)
    agents_df.to_sql("agents", conn, if_exists="append", index=False)
    tickets_df.to_sql("tickets", conn, if_exists="append", index=False)
    usage_df.to_sql("monthly_usage", conn, if_exists="append", index=False)

    conn.commit()

    db_counts = [
        {"table": "plans", "rows": conn.execute("SELECT COUNT(*) FROM plans").fetchone()[0]},
        {"table": "subscribers", "rows": conn.execute("SELECT COUNT(*) FROM subscribers").fetchone()[0]},
        {"table": "agents", "rows": conn.execute("SELECT COUNT(*) FROM agents").fetchone()[0]},
        {"table": "tickets", "rows": conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]},
        {"table": "monthly_usage", "rows": conn.execute("SELECT COUNT(*) FROM monthly_usage").fetchone()[0]},
    ]
    os.makedirs("outputs", exist_ok=True)
    pd.DataFrame(db_counts).to_csv("outputs/db_counts.csv", index=False)
    return conn

def test_constraints(conn):
    os.makedirs("outputs", exist_ok=True)
    results = []

    sql_fk_plan = "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, support_calls_30d, autopay) VALUES ('S9999', 'Test User', '9999999999', 'Delhi', 'P99', 'month-to-month', 12, 500.0, 1, 1);"
    try:
        conn.execute(sql_fk_plan)
        results.append({"test": "fk_unknown_plan", "raised": False, "message": "Constraint did not trigger"})
    except sqlite3.IntegrityError as e:
        results.append({"test": "fk_unknown_plan", "raised": True, "message": str(e)})

    first_sub = conn.execute("SELECT subscriber_id, phone FROM subscribers LIMIT 1").fetchone()
    first_sub_id, first_phone = first_sub[0], first_sub[1]

    sql_pk = f"INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, support_calls_30d, autopay) VALUES ('{first_sub_id}', 'Duplicate User', '9898989898', 'Delhi', 'P01', 'month-to-month', 12, 500.0, 1, 1);"
    try:
        conn.execute(sql_pk)
        results.append({"test": "pk_duplicate", "raised": False, "message": "Constraint did not trigger"})
    except sqlite3.IntegrityError as e:
        results.append({"test": "pk_duplicate", "raised": True, "message": str(e)})

    sql_uniq_phone = f"INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, support_calls_30d, autopay) VALUES ('S9998', 'Unique Test', '{first_phone}', 'Delhi', 'P01', 'month-to-month', 12, 500.0, 1, 1);"
    try:
        conn.execute(sql_uniq_phone)
        results.append({"test": "unique_phone", "raised": False, "message": "Constraint did not trigger"})
    except sqlite3.IntegrityError as e:
        results.append({"test": "unique_phone", "raised": True, "message": str(e)})

    sql_null_name = "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, support_calls_30d, autopay) VALUES ('S9997', NULL, '9797979797', 'Delhi', 'P01', 'month-to-month', 12, 500.0, 1, 1);"
    try:
        conn.execute(sql_null_name)
        results.append({"test": "not_null_name", "raised": False, "message": "Constraint did not trigger"})
    except sqlite3.IntegrityError as e:
        results.append({"test": "not_null_name", "raised": True, "message": str(e)})

    sql_fk_sub = "INSERT INTO tickets (ticket_id, subscriber_id, created_at, category, channel, priority, city, agent_id) VALUES ('T9999', 'S9999', '2026-10-01T10:00:00', 'billing', 'app', 'Low', 'Delhi', 'A01');"
    try:
        conn.execute(sql_fk_sub)
        results.append({"test": "fk_unknown_subscriber", "raised": False, "message": "Constraint did not trigger"})
    except sqlite3.IntegrityError as e:
        results.append({"test": "fk_unknown_subscriber", "raised": True, "message": str(e)})

    sql_defaults = "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, autopay) VALUES ('S9996', 'Default Test', '9696969696', 'Delhi', 'P01', 'month-to-month', 12, 500.0, 1);"
    try:
        conn.execute(sql_defaults)
        row = conn.execute("SELECT country, support_calls_30d FROM subscribers WHERE subscriber_id = 'S9996'").fetchone()
        results.append({"test": "defaults", "raised": False, "message": f"country={row[0]};support_calls_30d={row[1]}"})
        conn.execute("DELETE FROM subscribers WHERE subscriber_id = 'S9996'")
    except Exception as e:
        results.append({"test": "defaults", "raised": False, "message": str(e)})

    df_results = pd.DataFrame(results)
    df_results.to_csv("outputs/constraint_tests.csv", index=False)
    print("Constraint testing complete. Saved to outputs/constraint_tests.csv")
    return df_results

def main():
    conn = build_database()
    print("Database data/care.db built successfully!")
    test_constraints(conn)
    conn.close()

if __name__ == "__main__":
    main()
