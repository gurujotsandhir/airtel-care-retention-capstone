import os
import json
import math
import numpy as np
import pandas as pd
from scipy import stats

def main():
    os.makedirs('outputs', exist_ok=True)

    df_tickets = pd.read_csv('data/clean/tickets.csv')
    df_closed = df_tickets[df_tickets['resolution_hours'].notna()].copy()
    hours = df_closed['resolution_hours'].values

    n = len(hours)
    mean_val = float(np.mean(hours))
    median_val = float(np.median(hours))
    std_sample = float(np.std(hours, ddof=1))
    std_pop = float(np.std(hours, ddof=0))
    skew_val = float(pd.Series(hours).skew())
    q1 = float(np.percentile(hours, 25))
    q3 = float(np.percentile(hours, 75))

    desc_df = pd.DataFrame([
        {'metric': 'n', 'value': round(float(n), 2)},
        {'metric': 'mean', 'value': round(mean_val, 2)},
        {'metric': 'median', 'value': round(median_val, 2)},
        {'metric': 'std_sample', 'value': round(std_sample, 2)},
        {'metric': 'std_population', 'value': round(std_pop, 2)},
        {'metric': 'skew', 'value': round(skew_val, 2)},
        {'metric': 'q1', 'value': round(q1, 2)},
        {'metric': 'q3', 'value': round(q3, 2)}
    ])
    desc_df.to_csv('outputs/descriptives.csv', index=False)

    iqr = q3 - q1
    out_iqr_10 = int(np.sum(hours > (q3 + 1.0 * iqr)))
    out_iqr_15 = int(np.sum(hours > (q3 + 1.5 * iqr)))
    out_iqr_30 = int(np.sum(hours > (q3 + 3.0 * iqr)))
    z_scores = np.abs((hours - mean_val) / std_pop)
    out_z3 = int(np.sum(z_scores > 3.0))

    out_df = pd.DataFrame([
        {'method': 'IQR', 'parameter': 1.0, 'count': out_iqr_10},
        {'method': 'IQR', 'parameter': 1.5, 'count': out_iqr_15},
        {'method': 'IQR', 'parameter': 3.0, 'count': out_iqr_30},
        {'method': 'z_score', 'parameter': 3.0, 'count': out_z3}
    ])
    out_df.to_csv('outputs/outliers.csv', index=False)

    srs_sample = df_closed.sample(400, random_state=7)
    mean_err_srs = abs(srs_sample['resolution_hours'].mean() - mean_val)
    pop_city_dist = df_closed['city'].value_counts(normalize=True)
    srs_city_dist = srs_sample['city'].value_counts(normalize=True).reindex(pop_city_dist.index, fill_value=0)
    tvd_srs = 0.5 * np.sum(np.abs(srs_city_dist - pop_city_dist))

    strat_sample = df_closed.groupby('city', group_keys=False).apply(lambda x: x.sample(frac=400/len(df_closed), random_state=7))
    mean_err_strat = abs(strat_sample['resolution_hours'].mean() - mean_val)
    strat_city_dist = strat_sample['city'].value_counts(normalize=True).reindex(pop_city_dist.index, fill_value=0)
    tvd_strat = 0.5 * np.sum(np.abs(strat_city_dist - pop_city_dist))

    conv_sample = df_closed.sort_values(['city', 'ticket_id']).head(400)
    mean_err_conv = abs(conv_sample['resolution_hours'].mean() - mean_val)
    conv_city_dist = conv_sample['city'].value_counts(normalize=True).reindex(pop_city_dist.index, fill_value=0)
    tvd_conv = 0.5 * np.sum(np.abs(conv_city_dist - pop_city_dist))

    samp_df = pd.DataFrame([
        {'method': 'srs', 'n': len(srs_sample), 'mean_error': round(float(mean_err_srs), 3), 'city_tvd': round(float(tvd_srs), 3)},
        {'method': 'stratified', 'n': len(strat_sample), 'mean_error': round(float(mean_err_strat), 3), 'city_tvd': round(float(tvd_strat), 3)},
        {'method': 'convenience', 'n': len(conv_sample), 'mean_error': round(float(mean_err_conv), 3), 'city_tvd': round(float(tvd_conv), 3)}
    ])
    samp_df.to_csv('outputs/sampling.csv', index=False)

    rng_clt = np.random.default_rng(42)
    sample_means = [np.mean(rng_clt.choice(hours, size=50, replace=True)) for _ in range(500)]
    empirical_sd = float(np.std(sample_means, ddof=1))
    theoretical_se = float(std_pop / np.sqrt(50))
    clt_data = {
        'empirical_sd_of_means': round(empirical_sd, 4),
        'theoretical_se': round(theoretical_se, 4),
        'ratio': round(empirical_sd / theoretical_se, 4),
        'skew_of_means': round(float(pd.Series(sample_means).skew()), 4),
        'skew_of_population': round(skew_val, 4)
    }
    with open('outputs/clt.json', 'w') as f:
        json.dump(clt_data, f, indent=2)

    tests = []

    t1_stat = (mean_val - 24.0) / (std_sample / np.sqrt(n))
    t1_df = n - 1
    t1_p = 2 * (1 - stats.t.cdf(abs(t1_stat), df=t1_df))
    tests.append({
        'test_id': 'T1',
        'description': 'One-sample t-test (mean resolution = 24 hrs)',
        'statistic': round(float(t1_stat), 2),
        'df': int(t1_df),
        'p_value': round(float(t1_p), 4),
        'decision': 'reject_H0' if t1_p < 0.05 else 'fail_to_reject_H0'
    })

    df_closed['created_dt'] = pd.to_datetime(df_closed['created_at'])
    df_closed['is_weekend'] = df_closed['created_dt'].dt.dayofweek >= 5
    wday_hrs = df_closed[~df_closed['is_weekend']]['resolution_hours'].values
    wend_hrs = df_closed[df_closed['is_weekend']]['resolution_hours'].values
    n1, n2 = len(wday_hrs), len(wend_hrs)
    m1, m2 = np.mean(wday_hrs), np.mean(wend_hrs)
    v1, v2 = np.var(wday_hrs, ddof=1), np.var(wend_hrs, ddof=1)
    se_diff = np.sqrt(v1/n1 + v2/n2)
    t2_stat = (m1 - m2) / se_diff
    t2_df = n1 + n2 - 2
    t2_p = 2 * (1 - stats.t.cdf(abs(t2_stat), df=t2_df))
    tests.append({
        'test_id': 'T2',
        'description': 'Two-sample t-test (weekday vs weekend resolution)',
        'statistic': round(float(t2_stat), 2),
        'df': int(t2_df),
        'p_value': round(float(t2_p), 4),
        'decision': 'reject_H0' if t2_p < 0.05 else 'fail_to_reject_H0'
    })

    agents_df = pd.read_csv('data/agents.csv')
    diffs = agents_df['hours_before'].values - agents_df['hours_after'].values
    n_a = len(diffs)
    m_d = np.mean(diffs)
    s_d = np.std(diffs, ddof=1)
    t3_stat = m_d / (s_d / np.sqrt(n_a))
    t3_df = n_a - 1
    t3_p = 2 * (1 - stats.t.cdf(abs(t3_stat), df=t3_df))
    tests.append({
        'test_id': 'T3',
        'description': 'Paired t-test (agent resolution hours before vs after)',
        'statistic': round(float(t3_stat), 2),
        'df': int(t3_df),
        'p_value': round(float(t3_p), 4),
        'decision': 'reject_H0' if t3_p < 0.05 else 'fail_to_reject_H0'
    })

    metros = ['Bengaluru', 'Delhi', 'Hyderabad', 'Mumbai']
    metro_groups = [df_closed[df_closed['city'] == c]['resolution_hours'].values for c in metros]
    f_stat, p_anova = stats.f_oneway(*metro_groups)
    tests.append({
        'test_id': 'T4',
        'description': 'One-way ANOVA (resolution hours across 4 metro cities)',
        'statistic': round(float(f_stat), 2),
        'df': 3,
        'p_value': round(float(p_anova), 4),
        'decision': 'reject_H0' if p_anova < 0.05 else 'fail_to_reject_H0'
    })

    metro_tickets = df_closed[df_closed['city'].isin(metros)]
    contingency = pd.crosstab(metro_tickets['city'], metro_tickets['channel'])
    chi2_stat, p_chi2, dof_chi2, _ = stats.chi2_contingency(contingency)
    tests.append({
        'test_id': 'T5',
        'description': 'Chi-square test of independence (metro city vs channel)',
        'statistic': round(float(chi2_stat), 2),
        'df': int(dof_chi2),
        'p_value': round(float(p_chi2), 4),
        'decision': 'reject_H0' if p_chi2 < 0.05 else 'fail_to_reject_H0'
    })

    pd.DataFrame(tests).to_csv('outputs/hypothesis_tests.csv', index=False)

    ci_rows = []
    for c in metros:
        c_hrs = df_closed[df_closed['city'] == c]['resolution_hours'].values
        nc = len(c_hrs)
        mc = np.mean(c_hrs)
        sc = np.std(c_hrs, ddof=1)
        t_crit = stats.t.ppf(0.975, df=nc-1)
        margin = t_crit * (sc / np.sqrt(nc))
        ci_rows.append({
            'city': c,
            'n': nc,
            'mean': round(float(mc), 2),
            'ci_low': round(float(mc - margin), 2),
            'ci_high': round(float(mc + margin), 2)
        })
    pd.DataFrame(ci_rows).to_csv('outputs/confidence_intervals.csv', index=False)

    scenarios = [(24, 40), (28, 40), (24, 160), (28, 160)]
    err_rows = []
    for true_m, sz in scenarios:
        shifted_pop = hours - mean_val + true_m
        rng_sim = np.random.default_rng(11)
        rejections = 0
        t_crit = stats.t.ppf(0.975, df=sz-1)
        for _ in range(2000):
            samp = rng_sim.choice(shifted_pop, size=sz, replace=True)
            sm = np.mean(samp)
            ss = np.std(samp, ddof=1)
            t_val = (sm - 24.0) / (ss / np.sqrt(sz))
            if abs(t_val) > t_crit:
                rejections += 1
        err_rows.append({
            'true_mean': true_m,
            'sample_size': sz,
            'rejection_rate': round(rejections / 2000.0, 4)
        })
    pd.DataFrame(err_rows).to_csv('outputs/error_rates.csv', index=False)
    print("Part C Statistics Calculation Complete!")

if __name__ == '__main__':
    main()
