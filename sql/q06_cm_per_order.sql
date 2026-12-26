-- Contribution margin per order for night and day since launch
-- net revenue - rider - packaging - night store cost (all store-nights, even empty ones)
WITH o AS (
    SELECT daypart, COUNT(*) AS orders,
           SUM(net_revenue) AS net_revenue, SUM(rider_cost) AS rider_cost,
           SUM(packaging_cost) AS packaging_cost
    FROM orders
    WHERE since_launch
    GROUP BY daypart
),
s AS (SELECT 'Night' AS daypart, SUM(store_cost) AS store_cost FROM store_nights)
SELECT o.daypart, o.orders,
       ROUND(net_revenue / orders, 2)                 AS net_revenue_per_order,
       ROUND(rider_cost / orders, 2)                  AS rider_per_order,
       ROUND(packaging_cost / orders, 2)              AS packaging_per_order,
       ROUND(COALESCE(store_cost, 0) / orders, 2)     AS night_store_per_order,
       ROUND((net_revenue - rider_cost - packaging_cost - COALESCE(store_cost, 0)) / orders, 2) AS cm_per_order
FROM o LEFT JOIN s USING (daypart)
ORDER BY o.daypart DESC;
