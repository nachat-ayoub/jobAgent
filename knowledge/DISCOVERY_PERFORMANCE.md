# Discovery performance verification

Offline benchmark on a disposable workspace containing 10,000 synthetic jobs. No actual user profile, jobs, credentials, provider requests or AI calls. The existing normal HTTP API was exercised via an in-process test client. Run `backend/.venv/bin/python scripts/benchmark-discovery.py` on a development checkout to repeat; do not use timing numbers as a guarantee for a different computer.

| Operation | Before | After |
|---|---:|---:|
| 3 dashboard statistics calls | 205.8 ms | 130.2 ms |
| SELECT statements for those calls | 39 | 21 |
| One mocked fixed feed, 10 local matching queries × 20 records | 1331.7 ms | 155.2 ms |
| Job lookup SELECTs in that run | 200 | 20 |
| Report JSON UPDATE statements | 10 | 1 |
| Total UPDATE statements | 193 | 4 |
| New / existing records reported | 20 / 180 | 20 / 180 |

The counts and dashboard values were identical. Timings are illustrative single-workspace measurements; automated tests assert query counts, query-plan shape, migration round trips, dedup behavior and existing filtering rather than fragile time thresholds.

Migration 0028 adds a non-unique listing URL index. Without it, the OR lookup used for exact URL, employer URL and provider ID deduplication had to scan the job table. With it, SQLite can combine the existing canonical URL, employer and source/ID indexes with the new listing URL index. The requisition index already exists from migration 0019 and was not duplicated. The index adds bounded storage proportional to saved listings, not duplicate data, and a tested downgrade removes it without altering records.

Shared-response runs now retain up to 128 exact normalized observations in the current transaction only. The cache never crosses a source request, is invalidated when identity-affecting fields change or a closure is observed, and does not modify report counts or owner decisions. Report JSON is committed once per provider-response transaction. Tavily authorization/ledger reads are coalesced per source within a dispatch-loop iteration; each actual attempt still reserves credits and checks the provider credential under the existing serialized transport lock.
