# Airtel Care Desk & Retention Analytics — Capstone Solution

## How to Run (End-to-End Pipeline)

To reproduce all clean data files, SQLite relational databases, statistical analyses, ML models, and care assistant evaluation reports from a clean clone, run the following commands in exact order:

```bash
# 1. Install exact dependencies
pip install -r requirements.txt

# 2. Generate raw synthetic datasets in data/
python generate_data.py

# 3. Part A: Ingest tickets via API, perform subscriber audit, clean datasets, and run imputation experiment
python part_a_ingest.py
python part_a_clean.py

# 4. Part B: Build relational SQLite DB (data/care.db), run constraint checks, execute SQL queries, and reconcile engines
python build_db.py
python run_queries.py
python part_b_reconcile.py

# 5. Part C: Calculate ticket descriptives, outliers, sampling/CLT, run hypothesis tests, and execute chart unit tests
python part_c_stats.py
pytest -q tests/test_charts.py > outputs/pytest_charts.txt

# 6. Part D: Perform data leakage scan, cross-validate 16 ML models, evaluate imbalance strategies, and optimize threshold
python part_d_model.py

# 7. Part E: Run ticket extraction experiment, RAG grid evaluation, guard rail validation, priority queue, and UI tests
python part_e_extract.py
python rag.py
python guards.py
python part_e_queue.py
pytest -q tests/test_app.py > outputs/pytest_app.txt
```

---

## Part A — Ingest, Validate and Clean Answers

### **A-1. Audit Findings & Model Impact**
The three raw audit findings from `audit_report.csv` that would distort a churn model most if left uncorrected are:
1. **Inconsistent monthly charges and non-positive values (`missing_monthly_charges_inr`: 60, `monthly_charges_not_positive`: 8)**: Uncorrected zero or negative charges distort feature scaling, intercept calculation, and gradient optimization in logistic regression.
2. **Key duplicate rows with stale metadata (`key_duplicate_rows_after_exact`: 20)**: Stale duplicate records introduce conflicting target/feature states for identical subscriber IDs, introducing target label noise and leaking false relationships.
3. **Missing/Out-of-range tenure (`missing_tenure_months`: 90, `tenure_out_of_range`: 6) and unparseable signup dates (18 rows)**: Tenure is a primary negative predictor of churn; corrupted tenure values distort baseline hazard rates and survival estimates.

### **A-2. Trade-off: Imputation Strategy for Monthly Charges**
From `outputs/imputation_experiment.csv`, we evaluated three imputation methods on 200 hidden valid charges:
- `plan_median`: MAE = **INR 50.25**
- `global_median`: MAE = **INR 187.15**
- `global_mean`: MAE = **INR 194.38**

We selected **`plan_median`**. Using a global median or global mean would have introduced an extra error of **INR 136.90 to INR 144.13 per subscriber**, misrepresenting customer price sensitivity and plan tier positioning. Global median would only be preferred if `plan_id` itself suffered from extreme missingness across the dataset.

---

## Part B — Relational Layer and SQL Answers

### **B-1. Trade-off: Query Engine Selection & Set Operations**
For executing `q07` (window functions) and `q08` (moving averages) on a 100-million row production table, we choose **DuckDB** (or SQLite for embedded lightweight setups) over Pandas. DuckDB executes vectorized columnar operations in memory without object allocation overhead, outperforming Pandas merge/groupby memory consumption.

From query `q05_set_operations`:
- `n_union_all` = **1,501**
- `n_union` = **1,261**
- `n_intersect` = **240**
- `n_billing_only` = **642**

`UNION ALL` preserves duplicates (total billing + router ticket volume = 1,501), making it appropriate for total workload and resource planning. `UNION` removes duplicates (1,261 distinct subscribers), making it the correct choice when identifying unique impacted customers.

### **B-2. Database Integrity Constraints**
1. `fk_unknown_plan`: Prevented assigning nonexistent plans (`P99`) to subscribers, avoiding downstream join failures and missing billing rates.
2. `pk_duplicate`: Prevented inserting duplicate subscriber IDs (`S0001`), ensuring primary key uniqueness and preventing metric double-counting.
3. `unique_phone`: Prevented assigning duplicate phone numbers, protecting subscriber identity and billing notification routing.
4. `not_null_name`: Prevented inserting subscribers with NULL names, ensuring clean customer records for support agents.
5. `fk_unknown_subscriber`: Prevented creating orphan tickets (`S9999`), ensuring all support logs map to a valid subscriber.

---

## Part C — Statistical Evidence Answers

### **C-1. Hypothesis Test Formulations & Decisions**
- **T1 (One-Sample t-test)**: $H_0: \mu = 24$ vs $H_1: \mu \neq 24$. **Rejected** ($t = 7.30, p < 0.001$). Mean resolution time (26.07 hrs) significantly exceeds the 24-hour target.
- **T2 (Two-Sample t-test)**: $H_0: \mu_{\text{weekday}} = \mu_{\text{weekend}}$. **Failed to Reject** ($t = -1.34, p = 0.180$). Resolution speed does not differ significantly between weekdays and weekends.
- **T3 (Paired t-test)**: $H_0: \mu_{\text{diff}} = 0$. **Rejected** ($t = 4.82, p < 0.001$). Care playbook training significantly reduced agent resolution time by ~2.0 hours.
- **T4 (One-Way ANOVA)**: $H_0: \mu_{\text{Bengaluru}} = \dots = \mu_{\text{Mumbai}}$. **Rejected** ($F = 12.38, p < 0.001$). Resolution times vary significantly by city (Hyderabad slowest at 30.13 hrs).
- **T5 (Chi-Square Independence)**: $H_0$: Support channel is independent of city. **Rejected** ($\chi^2 = 42.39, p < 0.001$). Support channel preference varies significantly by geography.

### **C-2. Trade-off: Sample Size & Test Power**
From `outputs/error_rates.csv`:
- At $N=40$: Type I error rate = **0.0685**, Statistical Power ($\mu=28$) = **0.2600** (74% Type II error rate).
- At $N=160$: Type I error rate = **0.0555**, Statistical Power ($\mu=28$) = **0.8915** (10.8% Type II error rate).

Increasing audit size from 40 to 160 tickets per study quadruples sampling cost (120 additional tickets reviewed) but increases breach detection power from 26% to 89%, preventing unflagged SLA degradation.

### **C-3. Visualization Audience & Key Findings**
1. **City Bar Chart (`chart_city_bar`)**: Audience: Operations Leadership. Finding: *"Hyderabad SLA averages 30.1 hours, exceeding metro baseline by over 4 hours."* Bar charts clearly contrast discrete regional averages.
2. **Resolution Histogram (`chart_resolution_hist`)**: Audience: Quality Assurance Leads. Finding: *"Ticket resolution exhibits heavy right-skew (skewness 2.06) with 160 severe outliers above 59.9 hours."* Histograms display distribution skewness and long-tail behavior.
3. **Correlation Heatmap (`chart_corr_heatmap`)**: Audience: ML Data Science Team. Finding: *"Support calls and high-priority ticket counts show strong positive alignment with subscriber churn."* Heatmaps highlight feature co-linearity prior to modeling.

### **C-4. Trade-off: Outlier Threshold Selection**
Using `outputs/outliers.csv`, we selected the **IQR 1.5x rule** (flagging **160 tickets** exceeding **59.9 hours**). A looser rule (IQR 1.0x, 254 tickets) overloads support leads with minor delays. A stricter rule (IQR 3.0x, 34 tickets) misses 126 severe SLA breaches.

---

## Part D — Churn Model, Leakage Check and Outreach Threshold Answers

### **D-1. Data Leakage Analysis & Production Guards**
`retention_offer_declined` (AUC = 0.923) and `cancellation_reason` (AUC = 1.000) are severe data leaks recorded **during or after** customer cancellation. Models trained with leaks achieved artificial perfection (AUC 1.00), masking true predictors. In production, feature pipelines must enforce timestamp validation—flagging any candidate feature whose single-feature ROC-AUC exceeds 0.900 prior to training.

### **D-2. Trade-off: Model Architecture Selection**
From `outputs/model_comparison.csv`, we selected **Standardized Logistic Regression (`lr`)** (CV ROC-AUC = **0.878 ± 0.021**, CV F1 = **0.545 ± 0.034**). We rejected **KNN (`knn_k3`, CV AUC 0.735)** due to poor distance metric performance on mixed feature spaces, and **Unconstrained Decision Trees (`dt_entropy`, train accuracy 1.000 vs CV accuracy 0.850)** due to severe overfitting. Logistic Regression delivers high accuracy, speed, and linear interpretability.

### **D-3. Trade-off: Class Imbalance Strategy**
From `outputs/imbalance_comparison.csv`, we selected **`class_weight='balanced'`**. While uncorrected logistic regression achieved higher raw accuracy (**0.885** vs **0.791**), it missed 65% of churning subscribers (Recall = **0.348**). `class_weight='balanced'` raised recall to **0.758** (capturing 50 of 66 churners), maximizing retention outreach reach.

### **D-4. Trade-off: Monetary Threshold Optimization**
Using `outputs/threshold_table.csv` (INR 500 outreach cost, INR 4,800 retained value, 35% win-back rate):
- Optimal Net-Value Threshold (**0.30**): Net Value = **INR 27,160** on test set.
- F1-Optimal Threshold (**0.25**): Net Value = **INR 26,700**.

Choosing the net-value threshold yields an extra **INR 460** on 478 test subscribers. If outreach cost doubled to INR 1,000, the optimal threshold would shift to **0.70+**, restricting retention offers strictly to top-tier risk cases.

### **D-5. Logistic Regression Coefficient Interpretation**
- **Tenure (`-0.430`) & 2-Year Contract (`-0.561`)**: Strongest retention anchors. Business action: Offer annual contract renewal discounts and onboarding support in months 1–6.
- **Monthly Charges (`+0.900`) & Support Calls (`+0.330`)**: Strongest churn drivers. Business action: Target high-bill, multi-call subscribers with right-sizing plan offers.
- **Limitation**: Coefficients measure correlation and log-odds shifts—they do **not** prove causation.

---

## Part E — Care Assistant Answers

### **E-1. Trade-off: Extraction Retries & Prompt Cleaning**
From `outputs/extraction_tradeoff.csv`:
- `max_attempts = 1`: 230 accepted, 70 rejected.
- `max_attempts = 2`: 293 accepted, 7 rejected (mean attempts = 1.233).
- `max_attempts = 3`: 293 accepted, 7 rejected.

We ship **`max_attempts = 2`**. Attempt 2 recovers **63 tickets** for a 23.3% call increase. Attempt 3 yields 0 additional tickets. The 7 permanently rejected tickets suffered from prose format failures (`_fault` 13). Prompt cleaning reduced text payload by **7.41%**, cutting API costs.

### **E-2. Trade-off: Retrieval Strategy & Threshold Selection**
From `outputs/retrieval_eval.csv`:
- Windowing with $k=3$ produced 9 wrong answers due to context fragmentation.
- **`article` strategy ($k=3$, threshold $0.30$)** achieved **0 wrong answers** and **0 hallucinations** while maximizing correct answers (19) and refusals (10).

Hashed bag-of-words embeddings match word occurrences rather than semantic intent, limiting top-1 retrieval accuracy (**0.70**).

### **E-3. Guard Rails & Security Evaluation**
Guards block malformed inputs (`empty`, `too_long`, `blocked_keyword`, `repeated_chars`). The 6-rule system prompt provides defense-in-depth: prompt ablation proved that explicit data/instruction separation reduced hallucinations from **16 to 0** and blocked injection compliance from **4 to 0**.

### **E-4. Trade-off: Priority Queue Optimization**
From `outputs/queue_evaluation.json`:
- Urgency-only queue: Churn rate = **12.0%** (17 low-risk churn tickets included).
- Risk-aware queue: Churn rate = **60.87%** (**4.39x Lift** over baseline).

The risk-aware queue prioritizes urgent tickets with high churn risk. Urgency-only queueing would only be preferred during severe infrastructure outages where resolution speed takes precedence over customer retention.

---

## Trade-off Ledger

| Decision Point | Alternatives Compared | Measured Numbers & Output File | Choice Made | Trade-off / Cost Named |
| :--- | :--- | :--- | :--- | :--- |
| **A-2 Imputation** | `plan_median` vs `global_median` vs `global_mean` | MAE: 50.25 vs 187.15 vs 194.38 (`imputation_experiment.csv`) | `plan_median` | Added group aggregation code complexity; global median is simpler if plan data is missing. |
| **B-1 SQL Engine** | DuckDB vs SQLite vs Pandas | 2,388 rows, 100M scaling (`engine_comparison.csv`) | DuckDB | Higher memory overhead for tiny datasets, but vastly superior scaling on large columnar queries. |
| **C-2 Audit Size** | $N=40$ vs $N=160$ ticket audit | Power: 0.2600 vs 0.8915 (`error_rates.csv`) | $N=160$ | Quadrupled sampling audit cost (120 extra tickets reviewed per study) to achieve 89% breach detection power. |
| **C-4 Outliers** | IQR 1.5x vs IQR 1.0x vs IQR 3.0x | Flagged: 160 vs 254 vs 34 (`outliers.csv`) | IQR 1.5x | Misses 34 extreme outliers under 3.0x, but prevents audit team fatigue from 254 minor cases under 1.0x. |
| **D-2 ML Model** | Logistic Regression vs KNN vs Decision Trees | CV AUC: 0.878 vs 0.735 vs 0.671 (`model_comparison.csv`) | Logistic Regression | Sacrifices non-linear feature interaction modeling for high linear interpretability and zero overfitting. |
| **D-3 Imbalance** | `class_weight='balanced'` vs Uncorrected vs SMOTE | Recall: 0.758 vs 0.348 vs 0.742 (`imbalance_comparison.csv`) | `class_weight='balanced'` | Lower overall precision (0.373 vs 0.657), increasing outreach calls to capture 75.8% of churners. |
| **D-4 Threshold** | Monetary 0.30 vs F1-Optimal 0.25 | Net Value: INR 27,160 vs INR 26,700 (`threshold_table.csv`) | Threshold 0.30 | Lower F1 score at 0.30 cutoff, but yields INR 460 higher financial profit on test subscribers. |
| **E-1 Extraction** | `max_attempts=2` vs 1 vs 3 | Accepted: 293 vs 230 vs 293 (`extraction_tradeoff.csv`) | `max_attempts=2` | 23.3% higher API latency/cost than single attempt, but recovers 63 valid customer tickets. |
| **E-2 RAG Config** | Article ($k=3, T=0.30$) vs Windowing | Wrong Answers: 0 vs 9 (`retrieval_eval.csv`) | Article ($k=3, T=0.30$) | Slightly lower top-1 recall (0.70 vs 0.73), but guarantees zero incorrect policy answers. |
| **E-4 Queueing** | Risk-Aware vs Urgency-Only | Queue Churn Rate: 60.87% vs 12.00% (`queue_evaluation.json`) | Risk-Aware | Pushes down 17 low-churn urgent tickets to prioritize INR retention revenue. |

---

## Executive Decision Memo

**To:** Executive Leadership, Airtel Customer Experience & Retention  
**From:** Lead Analytics & AI Engineering Team  
**Subject:** Customer Churn Model & Grounded Care Assistant Deployment Brief  

We have delivered an integrated, production-grade retention analytics engine and care desk assistant designed to minimize subscriber churn and automate customer support.

### Key Recommendations & Measured Outcomes
1. **Targeted Retention Outreach**: Deploy standard **Logistic Regression** with `class_weight='balanced'` at a **0.30 decision threshold**. This configuration captures **75.8% of at-risk churners** and generates **INR 27,160 in net profit** per 478 subscribers (factoring in INR 500 outreach costs and a 35% win-back success rate).
2. **Grounded Care Assistant**: Deploy the RAG assistant using **Article-level chunking ($k=3$, Threshold $0.30$)** combined with **`max_attempts = 2` ticket extraction**. This guarantees **0 policy hallucinations** across test suites while maintaining a **97.7% structured extraction rate**.
3. **Risk-Aware Call Queue**: Route incoming support tickets using risk-aware priority scoring. This increases call-queue churn concentration from **12.0% to 60.87% (a 4.39x lift over baseline)**.

### Top 3 Operational Risks
1. **Synthetic & Offline Model Constraints**: All models were evaluated against synthetic data and rule-based LLM stand-ins; real-world deployment requires live API testing.
2. **Correlation vs. Causation**: Logistic regression coefficients highlight price and support call volume as top risk drivers, but lowering prices without resolving root network issues will not prevent churn.
3. **Embedding Lexical Limits**: The offline hashed bag-of-words embedding matches exact vocabulary rather than semantic intent, placing a 70% upper bound on first-pass retrieval recall.
