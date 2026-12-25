-- Average order value (GMV) of night and day orders since launch
SELECT daypart, ROUND(AVG(gmv), 2) AS aov_gmv, COUNT(*) AS orders
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart DESC;
