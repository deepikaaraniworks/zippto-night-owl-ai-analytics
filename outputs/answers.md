# Answer table: the 12 business questions

## Q01. How many delivered orders are there after cleaning (all 16 weeks)?

| delivered_orders |
|---|
| 316981 |

```sql
-- How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders
FROM orders;
```

## Q02. Net GMV (GMV minus refunds) by city since launch, ranked

| rank | city | gmv | refunds | net_gmv |
|---|---|---|---|---|
| 1 | Bengaluru | 32768928.7 | 645156.96 | 32123771.74 |
| 2 | Mumbai | 29750190.0 | 586162.51 | 29164027.49 |
| 3 | Gurugram | 17351666.92 | 334294.26 | 17017372.66 |
| 4 | Hyderabad | 17133019.82 | 317167.3 | 16815852.52 |

```sql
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
```

## Q03. Share of orders since launch that are night orders (%)

| night_orders | all_orders | night_share_pct |
|---|---|---|
| 29343 | 173726 | 16.89 |

```sql
-- Share of orders since launch that are night orders (%)
SELECT COUNT(*) FILTER (WHERE is_night) AS night_orders,
       COUNT(*)                         AS all_orders,
       ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 2) AS night_share_pct
FROM orders
WHERE since_launch;
```

## Q04. Average order value (GMV) of night and day orders since launch

| daypart | aov_gmv | orders |
|---|---|---|
| Night | 475.08 | 29343 |
| Day | 575.3 | 144383 |

```sql
-- Average order value (GMV) of night and day orders since launch
SELECT daypart, ROUND(AVG(gmv), 2) AS aov_gmv, COUNT(*) AS orders
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart DESC;
```

## Q05. On-time % (delivered within promised minutes) for night and day since launch

| daypart | on_time_pct | orders |
|---|---|---|
| Night | 80.31 | 29343 |
| Day | 66.58 | 144383 |

```sql
-- On-time % (delivered within promised minutes) for night and day since launch
SELECT daypart,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END), 2) AS on_time_pct,
       COUNT(*) AS orders
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart DESC;
```

## Q06. Contribution margin per order for night and day since launch

| daypart | orders | net_revenue_per_order | rider_per_order | packaging_per_order | night_store_per_order | cm_per_order |
|---|---|---|---|---|---|---|
| Night | 29343 | 113.71 | 58.0 | 7.0 | 70.23 | -21.52 |
| Day | 144383 | 138.99 | 34.81 | 7.0 | 0.0 | 97.17 |

```sql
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
```

## Q07. City with the most negative contribution margin per night order

| city | night_orders | cm_per_night_order | total_night_cm |
|---|---|---|---|
| Hyderabad | 5061 | -52.14 | -263896.17 |
| Gurugram | 5239 | -50.65 | -265379.95 |
| Mumbai | 8973 | -9.41 | -84421.58 |
| Bengaluru | 10070 | -1.77 | -17815.72 |

```sql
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
```

## Q08. Night repeat rate: % of night customers since launch with 2 or more night orders

| night_customers | repeat_customers | night_repeat_pct |
|---|---|---|
| 8968 | 7687 | 85.72 |

```sql
-- Night repeat rate: % of night customers since launch with 2 or more night orders
WITH c AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 2) AS night_repeat_pct
FROM c;
```

## Q09. Refund rate (refunded GMV as % of GMV) for night and day since launch

| daypart | refunded_gmv | gmv | refund_rate_pct |
|---|---|---|---|
| Night | 378998.28 | 13940154.26 | 2.72 |
| Day | 1503782.75 | 83063651.18 | 1.81 |

```sql
-- Refund rate (refunded GMV as % of GMV) for night and day since launch
SELECT daypart,
       ROUND(SUM(refund_amount), 2) AS refunded_gmv,
       ROUND(SUM(gmv), 2)           AS gmv,
       ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart DESC;
```

## Q10. How many duplicate order rows did you remove?

| raw_rows | unique_order_ids | duplicate_rows_removed |
|---|---|---|
| 340249 | 336547 | 3702 |

```sql
-- How many duplicate order rows did you remove?
SELECT COUNT(*) AS raw_rows,
       COUNT(DISTINCT order_id) AS unique_order_ids,
       COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;
```

## Q11. How many raw rows have timestamps stamped in UTC?

| utc_rows |
|---|
| 102224 |

```sql
-- How many raw rows have timestamps stamped in UTC?
SELECT COUNT(*) AS utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
```

## Q12. Night orders per assigned user since launch, free delivery vs control, and % lift

| experiment_group | assigned_users | night_orders | night_orders_per_user | lift_pct |
|---|---|---|---|---|
| free_delivery | 21098 | 15754 | 0.7467 | 14.85 |
| control | 20902 | 13589 | 0.6501 | 0.0 |

```sql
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
```
