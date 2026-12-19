import pandas as pd, json
print('=== 1. EXTRACTION TRADEOFF ===\n', pd.read_csv('outputs/extraction_tradeoff.csv'))
print('\n=== 2. PROMPT CLEANING ===\n', json.load(open('outputs/prompt_cleaning.json')))
print('\n=== 3. RAG CHOICE ===\n', json.load(open('outputs/rag_choice.json')))
print('\n=== 4. PROMPT ABLATION ===\n', pd.read_csv('outputs/prompt_ablation.csv'))
print('\n=== 5. QUEUE EVALUATION ===\n', json.load(open('outputs/queue_evaluation.json')))
