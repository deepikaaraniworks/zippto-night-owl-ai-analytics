-- City with the most negative contribution margin per night order
WITH o AS (
    SELECT city, COUNT(*) AS night_orders, SUM(variable_cm) AS variable_cm
    FROM orders
    WHERE since_launch AND is_night
    GROUP BY city
),
s AS (SELECT city, SUM(store_cost) AS store_cost FROM store_nights GROUP BY city)
SELECT city, night_orders,
       ROUND((variable_cm - store_cost) / night_orders, 2) AS cm_per_night_order,
       ROUND(variable_cm - store_cost, 2)                  AS total_night_cm
FROM o JOIN s USING (city)
ORDER BY cm_per_night_order;
