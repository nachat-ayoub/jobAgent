# JobAgent 0.2.0 performance and maintainability review

The review measured a synthetic workload, not a real applicant's profile or machine. No real job-provider calls, model downloads or inference were used during the measurements.

## Changes with measured evidence

| Area | Baseline | Optimized | Measurement |
| --- | ---: | ---: | --- |
| Initial overview JavaScript, minified | 595.6 KB | 379.5 KB | Built entry plus required React and query chunks (36.3% reduction) |
| Main entry JavaScript, gzip | 151.07 KB | 92.84 KB | Vite production build (38.5% reduction) |
| Mock fixed-feed search | 1331.7 ms | 155.2 ms | 10 matching queries × 20 observations, 10,000 synthetic saved jobs |
| Fixed-feed job lookup SELECTs | 200 | 20 | Same synthetic search, with identical new/existing counts |
| Three dashboard stats calls | 39 SELECTs | 21 SELECTs | Same synthetic database and counters |
| Repeated Codex setup status | 20 subprocesses | 2 subprocesses | 10 checks, Node/npm version probes |
| Repeated Ollama inventory status | 20 GET requests | 1 GET request | 20 rapid display-only checks |

[Reproduce discovery measurements and inspect the query-plan change](DISCOVERY_PERFORMANCE.md).

## Architecture and reliability improvements

- Split the previous monolithic dashboard route into page-level lazy modules. The everyday overview stays available immediately; other pages and setup panels load when opened. The same profile authorization boundary and single live connection remain.
- Reduce idle discovery and agent polling without slowing active search progress. Defer the recent journal and source configuration work until their views are actually open.
- Use the missing SQLite listing-URL index rather than scanning the saved job table for exact deduplication. Coalesce duplicate provider observations in one transaction and preserve the original matching, restriction and report semantics.
- Cache only short-lived display information for optional provider setup. Explicit refresh, installation, selection, authentication and generation still verify the relevant state freshly; no model is run by status checks.
- Accept bare numeric and slugged Stagiaires.ma individual links under the same identity; category/search pages still do not count as job listings.

## Preserved boundaries

Disabled/manual scheduler work and disabled Discord already wait efficiently; no change was necessary. No new dependency to support the optimizations, background external communication, unbounded cache or automatic application submission was introduced. Profile, searches, job history and documents remain in the local private workspace. The database migration adds a non-unique index, without replacing records. The tests verify query counts, migration safety, source rules, cache boundaries and user-visible behavior.

Performance on a specific laptop depends on hardware, saved job count, active integrations, provider latency and document generation. Use the documented resource command (`./jobagent resources`) and search history to diagnose that machine instead of treating these synthetic timings as guaranteed wall-clock speeds.
