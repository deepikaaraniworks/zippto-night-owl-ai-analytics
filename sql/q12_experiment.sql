-- Night orders per assigned user since launch, free delivery vs control, and % lift
WITH assigned AS (
    SELECT experiment_group, COUNT(*) AS users FROM customers GROUP BY experiment_group
),
night AS (
    SELECT experiment_group, COUNT(*) AS night_orders
    FROM orders
    WHERE since_launch AND is_night
    GROUP BY experiment_group
),
g AS (
    SELECT experiment_group, users, night_orders, 1.0 * night_orders / users AS per_user
    FROM assigned JOIN night USING (experiment_group)
)
SELECT experiment_group, users AS assigned_users, night_orders,
       ROUND(per_user, 4) AS night_orders_per_user,
       ROUND(100.0 * (per_user / (SELECT per_user FROM g WHERE experiment_group = 'control') - 1), 2) AS lift_pct
FROM g
ORDER BY experiment_group DESC;
