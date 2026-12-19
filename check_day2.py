import pandas as pd 
print('=== 1. DB COUNTS ===') 
print(pd.read_csv('outputs/db_counts.csv')) 
print('\n=== 2. CONSTRAINT TESTS ===') 
print(pd.read_csv('outputs/constraint_tests.csv')) 
print('\n=== 3. FEATURE MATRIX SHAPE ===') 
df_feat = pd.read_csv('outputs/subscriber_features.csv') 
print(f'Rows: {len(df_feat)} (Expected: 2388), Columns: {len(df_feat.columns)} (Expected: 15)')
