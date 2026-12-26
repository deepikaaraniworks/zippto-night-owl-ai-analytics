-- How many raw rows have timestamps stamped in UTC?
SELECT COUNT(*) AS utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
