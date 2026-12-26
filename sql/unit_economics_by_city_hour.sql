-- Contribution margin per order by city and hour band.
-- The city fixed-cost subquery includes every night-enabled store-night, including zero-order store-nights.
WITH city_fixed AS (
  SELECT city, SUM(night_store_cost_inr) AS fixed_night_store_cost
  FROM night_store_calendar
  GROUP BY city
)
SELECT o.city_norm AS city,
       o.hour_band,
       COUNT(*) AS delivered_orders,
       (SUM(o.variable_cm) -
          CASE WHEN o.is_night THEN COALESCE(MAX(c.fixed_night_store_cost), 0) ELSE 0 END
       ) / COUNT(*) AS contribution_margin_per_order_inr
FROM cleaned_delivered_orders o
LEFT JOIN city_fixed c ON c.city = o.city_norm
WHERE o.dt >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY o.city_norm, o.hour_band, o.is_night
ORDER BY o.city_norm, o.hour_band;
