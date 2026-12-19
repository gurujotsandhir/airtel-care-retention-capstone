-- name: q01_filter
SELECT subscriber_id, name, city, monthly_charges_inr
FROM subscribers
WHERE city IN ('Delhi', 'Pune')
  AND monthly_charges_inr BETWEEN 600 AND 900
  AND name LIKE 'A%'
ORDER BY monthly_charges_inr DESC, subscriber_id ASC
LIMIT 10 OFFSET 5;

-- name: q02_plan_summary
SELECT p.plan_id,
       COUNT(s.subscriber_id) AS subscribers,
       ROUND(AVG(s.monthly_charges_inr), 2) AS avg_charges_inr,
       ROUND(100.0 * SUM(s.churned) / COUNT(s.subscriber_id), 2) AS churn_rate_pct
FROM plans p
INNER JOIN subscribers s ON p.plan_id = s.plan_id
GROUP BY p.plan_id
ORDER BY p.plan_id;

-- name: q03_plan_leftjoin
SELECT p.plan_id, p.plan_name, COUNT(s.subscriber_id) AS subscribers
FROM plans p
LEFT JOIN subscribers s ON p.plan_id = s.plan_id
GROUP BY p.plan_id, p.plan_name
ORDER BY p.plan_id;

-- name: q04_idle_agents
SELECT a.agent_id, a.agent_name
FROM agents a
LEFT JOIN tickets t ON a.agent_id = t.agent_id
WHERE t.ticket_id IS NULL
ORDER BY a.agent_id;

-- name: q05_set_operations
WITH billing_subs AS (
    SELECT DISTINCT subscriber_id FROM tickets WHERE category = 'billing'
),
router_subs AS (
    SELECT DISTINCT subscriber_id FROM tickets WHERE category = 'router'
)
SELECT 
    (SELECT COUNT(*) FROM (SELECT subscriber_id FROM billing_subs UNION ALL SELECT subscriber_id FROM router_subs)) AS n_union_all,
    (SELECT COUNT(*) FROM (SELECT subscriber_id FROM billing_subs UNION SELECT subscriber_id FROM router_subs)) AS n_union,
    (SELECT COUNT(*) FROM (SELECT subscriber_id FROM billing_subs INTERSECT SELECT subscriber_id FROM router_subs)) AS n_intersect,
    (SELECT COUNT(*) FROM (SELECT subscriber_id FROM billing_subs EXCEPT SELECT subscriber_id FROM router_subs)) AS n_billing_only;

-- name: q06_slow_billing_subscribers
WITH closed_billing AS (
    SELECT subscriber_id, resolution_hours
    FROM tickets
    WHERE category = 'billing' AND resolution_hours IS NOT NULL
),
avg_overall AS (
    SELECT AVG(resolution_hours) AS overall_avg FROM closed_billing
)
SELECT cb.subscriber_id,
       COUNT(*) AS n_tickets,
       ROUND(AVG(cb.resolution_hours), 1) AS avg_hours
FROM closed_billing cb, avg_overall ao
GROUP BY cb.subscriber_id
HAVING AVG(cb.resolution_hours) > ao.overall_avg
ORDER BY avg_hours DESC, cb.subscriber_id ASC
LIMIT 5;

-- name: q07_top_per_city
WITH city_ranked AS (
    SELECT s.city,
           s.subscriber_id,
           s.monthly_charges_inr,
           ROW_NUMBER() OVER (PARTITION BY s.city ORDER BY s.monthly_charges_inr DESC, s.subscriber_id ASC) AS row_num,
           RANK() OVER (PARTITION BY s.city ORDER BY s.monthly_charges_inr DESC) AS rnk,
           DENSE_RANK() OVER (PARTITION BY s.city ORDER BY s.monthly_charges_inr DESC) AS dense_rnk,
           ROUND(AVG(s.monthly_charges_inr) OVER (PARTITION BY s.city), 2) AS city_avg_charges_inr
    FROM subscribers s
)
SELECT city, subscriber_id, monthly_charges_inr, row_num, rnk, dense_rnk, city_avg_charges_inr
FROM city_ranked
WHERE row_num <= 3
ORDER BY city ASC, row_num ASC;

-- name: q08_usage_trend
WITH usage_pivot AS (
    SELECT subscriber_id,
           MAX(CASE WHEN month = '2026-10' THEN data_gb END) AS usage_oct_gb,
           MAX(CASE WHEN month = '2026-09' THEN data_gb END) AS usage_sep_gb,
           MAX(CASE WHEN month = '2026-08' THEN data_gb END) AS usage_aug_gb
    FROM monthly_usage
    GROUP BY subscriber_id
)
SELECT subscriber_id,
       usage_oct_gb,
       usage_sep_gb,
       ROUND(CASE WHEN usage_sep_gb = 0 OR usage_sep_gb IS NULL THEN 0.0 ELSE 100.0 * (usage_oct_gb - usage_sep_gb) / usage_sep_gb END, 2) AS usage_change_pct,
       ROUND((usage_oct_gb + usage_sep_gb + usage_aug_gb) / 3.0, 2) AS usage_3m_avg_gb
FROM usage_pivot
ORDER BY subscriber_id ASC;

-- name: q09_features
WITH ticket_stats AS (
    SELECT subscriber_id,
           COUNT(ticket_id) AS tickets_90d,
           ROUND(AVG(resolution_hours), 2) AS avg_resolution_hours
    FROM tickets
    GROUP BY subscriber_id
),
hp_tickets AS (
    SELECT subscriber_id,
           COUNT(ticket_id) AS high_priority_tickets
    FROM tickets
    WHERE priority = 'High'
    GROUP BY subscriber_id
),
usage_stats AS (
    SELECT subscriber_id,
           MAX(CASE WHEN month = '2026-10' THEN data_gb END) AS oct_gb,
           MAX(CASE WHEN month = '2026-09' THEN data_gb END) AS sep_gb,
           MAX(CASE WHEN month = '2026-08' THEN data_gb END) AS aug_gb
    FROM monthly_usage
    GROUP BY subscriber_id
)
SELECT s.subscriber_id,
       p.line,
       s.contract,
       s.tenure_months,
       s.monthly_charges_inr,
       s.support_calls_30d,
       s.autopay,
       t.tickets_90d,
       t.avg_resolution_hours,
       hp.high_priority_tickets,
       ROUND(CASE WHEN u.sep_gb = 0 OR u.sep_gb IS NULL THEN 0.0 ELSE 100.0 * (u.oct_gb - u.sep_gb) / u.sep_gb END, 2) AS usage_change_pct,
       ROUND((u.oct_gb + u.sep_gb + u.aug_gb) / 3.0, 2) AS usage_3m_avg_gb,
       s.cancellation_reason,
       s.retention_offer_declined,
       s.churned
FROM subscribers s
INNER JOIN plans p ON s.plan_id = p.plan_id
LEFT JOIN ticket_stats t ON s.subscriber_id = t.subscriber_id
LEFT JOIN hp_tickets hp ON s.subscriber_id = hp.subscriber_id
LEFT JOIN usage_stats u ON s.subscriber_id = u.subscriber_id
ORDER BY s.subscriber_id ASC;
