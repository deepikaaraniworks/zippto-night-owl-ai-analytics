-- Refund rate (refunded GMV as % of GMV) for night and day since launch
SELECT daypart,
       ROUND(SUM(refund_amount), 2) AS refunded_gmv,
       ROUND(SUM(gmv), 2)           AS gmv,
       ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart DESC;
