-- How many duplicate order rows did you remove?
SELECT COUNT(*) AS raw_rows,
       COUNT(DISTINCT order_id) AS unique_order_ids,
       COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;
