import pandas as pd, json
print('=== 1. SPLIT & BASELINE ===\n', json.load(open('outputs/split_and_baseline.json')))
print('\n=== 2. LEAKAGE SCAN ===\n', pd.read_csv('outputs/leakage_scan.csv'))
print('\n=== 3. IMBALANCE COMPARISON ===\n', pd.read_csv('outputs/imbalance_comparison.csv'))
print('\n=== 4. CHOSEN THRESHOLD ===\n', json.load(open('outputs/chosen_threshold.json')))
print('\n=== 5. CHURN SCORES SUMMARY ===\n', json.load(open('outputs/churn_scores_summary.json')))