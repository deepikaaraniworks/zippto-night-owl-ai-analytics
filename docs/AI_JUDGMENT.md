# AI judgment

## Where AI helped
An AI assistant (Claude) profiled the raw files, wrote the cleaning code, SQL, statistical tests, dashboard, assistant and report, and ran them.

## How the output was checked
- Automated tests recompute the 12 answers from the raw files with separate pandas code and compare them with the SQL results.
- Cleaning stops with an error if duplicate copies disagree, a city is unmapped, or an order's city differs from its store's city.
- Row counts are reconciled at every step, from raw rows to delivered orders.
- The dashboard, the PDF and the answer table are all generated from the same pipeline, so their numbers cannot drift apart.

## Where the AI was wrong
During early profiling the AI counted orders in the 00:00-04:00 window and found 1,473 of them before the 28 September launch, when night delivery did not exist. The count was wrong: it had included refund rows, which are stamped 6 hours after their order (so evening orders' refunds land after midnight), and test orders. After removing test orders and judging each refund by its parent order's time, there are no night orders before launch. Without this correction, night refund rates and night volumes would have been distorted.

## Judgment calls a person should be ready to defend
- The headline margin excludes refunds, following the cost sheet definition of net revenue. Deducting them makes nights look worse, so the decision does not change.
- "Duplicate rows removed" counts all repeated order_id rows, including duplicated test orders, because de-duplication runs first.
- The store-closure scenario assumes store cost stops when night service stops and ignores exit costs.
