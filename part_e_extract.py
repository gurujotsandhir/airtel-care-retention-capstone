import json
import os
import pandas as pd
from mock_llm import mock_extract
from contract import clean_for_prompt, build_prompt, parse, check

def run_extraction():
    os.makedirs("outputs", exist_ok=True)
    df_tickets = pd.read_csv("data/clean/tickets.csv").head(300)
    
    # Measure prompt cleaning
    raw_texts = df_tickets["text"].tolist()
    chars_before = sum(len(t) for t in raw_texts)
    cleaned_texts = [clean_for_prompt(t) for t in raw_texts]
    chars_after = sum(len(t) for t in cleaned_texts)
    reduction_pct = round((chars_before - chars_after) / chars_before * 100, 2)
    
    with open("outputs/prompt_cleaning.json", "w", encoding="utf-8") as f:
        json.dump({
            "chars_before": chars_before,
            "chars_after": chars_after,
            "reduction_pct": reduction_pct
        }, f, indent=2)

    # Extraction experiment over max_attempts 1, 2, 3
    tradeoff_rows = []
    results_max2 = []
    
    for max_att in [1, 2, 3]:
        accepted_cnt = 0
        rejected_cnt = 0
        total_calls = 0
        total_prompt_chars = 0
        
        for idx, row in df_tickets.iterrows():
            tid = row["ticket_id"]
            text = cleaned_texts[idx]
            
            att = 1
            feedback = ""
            success = False
            last_fail_reason = ""
            extracted_obj = None
            
            while att <= max_att:
                prompt = build_prompt(text, feedback)
                total_calls += 1
                total_prompt_chars += len(prompt)
                
                raw_resp = mock_extract(prompt, tid, att)
                try:
                    obj = parse(raw_resp)
                    probs = check(obj)
                    if not probs:
                        success = True
                        extracted_obj = obj
                        break
                    else:
                        last_fail_reason = "validation"
                        feedback = ", ".join(probs)
                except Exception:
                    last_fail_reason = "parse"
                    feedback = "JSON parse error"
                    
                att += 1
                
            if success:
                accepted_cnt += 1
                if max_att == 2:
                    results_max2.append({
                        "ticket_id": tid,
                        "status": "accepted",
                        "attempts": att,
                        "failure_reason": "",
                        "issue_type": extracted_obj["issue_type"],
                        "urgency": extracted_obj["urgency"]
                    })
            else:
                rejected_cnt += 1
                if max_att == 2:
                    results_max2.append({
                        "ticket_id": tid,
                        "status": "rejected",
                        "attempts": max_att,
                        "failure_reason": last_fail_reason,
                        "issue_type": "",
                        "urgency": ""
                    })
                    
        mean_attempts = round(total_calls / 300, 4)
        tradeoff_rows.append({
            "max_attempts": max_att,
            "accepted": accepted_cnt,
            "rejected": rejected_cnt,
            "mean_attempts": mean_attempts,
            "prompt_chars": total_prompt_chars
        })
        
    pd.DataFrame(tradeoff_rows).to_csv("outputs/extraction_tradeoff.csv", index=False)
    
    df_results_max2 = pd.DataFrame(results_max2)
    df_results_max2.to_csv("outputs/extraction_results.csv", index=False)
    
    # Quality agreement check
    cat_map = {
        "billing": "billing",
        "router": "technical",
        "roaming": "technical",
        "sim": "technical",
        "cancellation": "cancellation",
        "other": "other"
    }
    
    accepted_df = df_results_max2[df_results_max2["status"] == "accepted"].copy()
    ticket_cats = df_tickets.set_index("ticket_id")["category"].to_dict()
    
    matches = 0
    for _, r in accepted_df.iterrows():
        tid = r["ticket_id"]
        true_cat = ticket_cats.get(tid)
        expected_issue = cat_map.get(true_cat, "other")
        if r["issue_type"] == expected_issue:
            matches += 1
            
    agreement = round(matches / len(accepted_df), 4)
    with open("outputs/extraction_quality.json", "w", encoding="utf-8") as f:
        json.dump({
            "accepted": len(accepted_df),
            "issue_type_agreement": agreement
        }, f, indent=2)

if __name__ == "__main__":
    run_extraction()
