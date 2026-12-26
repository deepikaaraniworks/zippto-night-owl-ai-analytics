# Zippto Night Owl business definitions

## Night and day
Night means orders placed from 00:00 up to 04:00 IST. Every other time is day.

## Launch
Night delivery and the free-delivery experiment started on 28 September 2026 (week 9). Weeks are numbered from 3 August 2026.

## Delivered orders
Cleaned orders with status DELIVERED. Duplicates and test orders are removed and timestamps are in IST. Cancelled orders are excluded.

## GMV and net GMV
GMV is the order value of delivered orders. Net GMV is GMV minus refunds. Refunds are separate negative rows linked to their order.

## Average order value
AOV is average GMV per delivered order.

## Net revenue
Net revenue is 22% of (GMV minus discount) plus the delivery fee.

## Rider cost
Rider cost per order depends on the IST hour: Rs 58 from 00:00 to 04:00, Rs 42 from 04:00 to 06:00 and 22:00 to 24:00, Rs 34 from 06:00 to 22:00. Packaging costs Rs 7 per order.

## Night store cost
Each night-enabled store costs Rs 2,300 per night since launch, including nights with no orders. It is spread over that store-night's orders.

## Contribution margin
Contribution margin is net revenue minus rider cost, packaging cost and night store cost. Refunds are not deducted in the headline figure; a refund-adjusted figure is shown as a sensitivity.

## Free delivery experiment
Each customer was randomly assigned to free_delivery or control. The free group pays no delivery fee on night orders; control pays Rs 25. Lift is the percentage difference in night orders per assigned user.

## Novelty effect
A novelty effect means the lift is large at first and fades over later weeks.

## Repeat rate
Night repeat rate is the percentage of customers with at least one night order since launch who placed two or more.

## Store review rule
A night-enabled store is loss-making when its night margin before refunds, minus its night store cost, is below zero.
