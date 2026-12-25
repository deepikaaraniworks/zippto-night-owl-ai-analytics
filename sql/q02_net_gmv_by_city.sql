-- Net GMV (GMV minus refunds) by city since launch, ranked
SELECT RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS rank,
       city,
       ROUND(SUM(gmv), 2)                 AS gmv,
       ROUND(SUM(refund_amount), 2)       AS refunds,
       ROUND(SUM(gmv - refund_amount), 2) AS net_gmv
FROM orders
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;
