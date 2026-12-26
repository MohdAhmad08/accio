-- Zippto Night Owl: 12 business questions
-- Run after src/prepare_data.py and src/load_to_duckdb.py.
-- net_rev = 22% * (GMV - discount) + delivery_fee; variable_cm = net_rev - rider_cost - packaging.
-- night_store_calendar has all 16 night-enabled stores x 56 launch nights, including zero-order store-nights.

-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(*) AS delivered_orders
FROM cleaned_delivered_orders;

-- Q2: Net GMV by city since launch (ranked)
SELECT city_norm AS city,
       SUM(gmv) - SUM(refund_gmv) AS net_gmv_inr
FROM cleaned_delivered_orders
WHERE dt >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY city_norm
ORDER BY net_gmv_inr DESC;

-- Q3: Night order share since launch
SELECT 100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*) AS night_order_share_pct
FROM cleaned_delivered_orders
WHERE dt >= TIMESTAMP '2026-09-28 00:00:00';

-- Q4: Average GMV/AOV by night and day since launch
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       AVG(gmv) AS average_order_value_inr
FROM cleaned_delivered_orders
WHERE dt >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY is_night;

-- Q5: On-time percentage by night and day since launch
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM cleaned_delivered_orders
WHERE dt >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY is_night;

-- Q6: Contribution margin per order by night and day
WITH fixed_cost AS (
  SELECT SUM(night_store_cost_inr) AS total_night_store_cost
  FROM night_store_calendar
)
SELECT CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS period,
       (SUM(o.variable_cm) - CASE WHEN o.is_night THEN f.total_night_store_cost ELSE 0 END)
       / COUNT(*) AS contribution_margin_per_order_inr
FROM cleaned_delivered_orders o CROSS JOIN fixed_cost f
WHERE o.dt >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY o.is_night, f.total_night_store_cost;

-- Q7: City with most negative night contribution margin per order
WITH city_fixed AS (
  SELECT city, SUM(night_store_cost_inr) AS fixed_cost
  FROM night_store_calendar GROUP BY city
)
SELECT o.city_norm AS city,
       (SUM(o.variable_cm) - c.fixed_cost) / COUNT(*) AS night_cm_per_order_inr
FROM cleaned_delivered_orders o
JOIN city_fixed c ON c.city = o.city_norm
WHERE o.dt >= TIMESTAMP '2026-09-28 00:00:00' AND o.is_night
GROUP BY o.city_norm, c.fixed_cost
ORDER BY night_cm_per_order_inr ASC
LIMIT 1;

-- Q8: Night repeat rate
WITH customer_night_orders AS (
  SELECT customer_id, COUNT(*) AS night_orders
  FROM cleaned_delivered_orders
  WHERE dt >= TIMESTAMP '2026-09-28 00:00:00' AND is_night
  GROUP BY customer_id
)
SELECT 100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*) AS night_repeat_rate_pct
FROM customer_night_orders;

-- Q9: Refund rate by night and day
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
FROM cleaned_delivered_orders
WHERE dt >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY is_night;

-- Q10: Duplicate order rows removed
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;

-- Q11: Raw rows stamped in UTC
SELECT COUNT(*) AS utc_timestamp_rows
FROM raw_orders
WHERE RIGHT(created_at, 1) = 'Z';

-- Q12: Night orders per assigned user and relative lift
WITH customer_night_orders AS (
  SELECT customer_id, COUNT(*) AS night_orders
  FROM cleaned_delivered_orders
  WHERE dt >= TIMESTAMP '2026-09-28 00:00:00' AND is_night
  GROUP BY customer_id
), user_level AS (
  SELECT a.customer_id, a.experiment_group, COALESCE(n.night_orders, 0) AS night_orders
  FROM experiment_assignment a
  LEFT JOIN customer_night_orders n USING (customer_id)
), rates AS (
  SELECT experiment_group, AVG(night_orders * 1.0) AS night_orders_per_assigned_user
  FROM user_level GROUP BY experiment_group
)
SELECT
  MAX(CASE WHEN experiment_group='free_delivery' THEN night_orders_per_assigned_user END) AS free_delivery_orders_per_user,
  MAX(CASE WHEN experiment_group='control' THEN night_orders_per_assigned_user END) AS control_orders_per_user,
  100.0 * (
    MAX(CASE WHEN experiment_group='free_delivery' THEN night_orders_per_assigned_user END) /
    MAX(CASE WHEN experiment_group='control' THEN night_orders_per_assigned_user END) - 1
  ) AS lift_pct
FROM rates;

