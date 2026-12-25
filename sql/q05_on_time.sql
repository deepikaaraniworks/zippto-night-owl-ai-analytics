-- On-time % (delivered within promised minutes) for night and day since launch
SELECT daypart,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END), 2) AS on_time_pct,
       COUNT(*) AS orders
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart DESC;
