# Live discovery verification

## Scope and result (2026-12-22)

Tested documented, unauthenticated public listing interfaces with bounded reads. No application, login, paid API, recruiter communication, personal profile, or Codex request was involved. The existing adapters were executed using the test computer's configured HTTPS transport, and their parsed rows went through the normal local normalization and filters. Accepted records were inserted in an isolated temporary database and replayed locally once to check deduplication; no repeat network fetch for replay. A separate test exercised the normal production source subprocess for SQLI, which returned a sanitized source-unavailable/unexpected-format error on the Dot computer. The exact cause was not established. The app's normal direct-network configuration was left unchanged; it must be checked on the owner's Ubuntu laptop.

Strict test filters: maximum publication age seven days; minimum internship duration four months (unknown duration excluded); junior full-time when requested; explicit location; software relevance. The relaxed comparison reused the same results with 30-day age and no minimum duration. Neither represents a comprehensive job search or the owner's match percentage. France queries were diagnostic checks of existing sources, not a change to the owner's preferred Morocco/worldwide scope.

| Existing source | Query and location | Adapter rows | Strict matches | Relaxed matches |
| --- | --- | ---: | ---: | ---: |
| ALTEN / SmartRecruiters | Stage, Morocco | 0 | 0 | 0 |
| Devoteam / SmartRecruiters | Stage, Morocco | 0 | 0 | 0 |
| Inetum / SmartRecruiters | Stage, Morocco | 5 | 0 | 0 |
| Nuitée / Greenhouse | Software, Morocco, junior | 42 | 0 | 0 |
| Theodo / Lever | Stage, Morocco | 5 | 0 | 0 |
| Scaleway / Lever | Stage, France | 38 | 0 | 1 |
| Screeningpass | Stage informatique, France | 5 | 1 | 1 |
| Arbeitnow | Software, worldwide remote, junior | 100 | 0 | 0 |
| Jobicy | Software, worldwide remote, junior | 6 | 1 | 1 |
| ALTEN / SmartRecruiters | Stage, France | 5 | 3 | 3 |

All ten bounded adapter queries returned successfully. Zero accepted jobs is not an adapter error: e.g. Theodo's five results had the wrong contract, the French Scaleway software internship had unknown duration for the strict search, and the Inetum results were off-role or older than seven days. The Jobicy query returned one role passing the strict discovery filters; eligibility and actual employer availability still require owner review. SQLI's separate direct worker attempt did not establish its availability. Jooble and licensed HelloWork were not tested because the required access was not provisioned. No restricted LinkedIn, Indeed or Wellfound scraping was attempted.

No matching offer was verified for the owner's personal profile. Three eligible real listings from relaxed Scaleway, Screeningpass and Jobicy samples were stored and replayed in the isolated database; all three replays resolved to the same row. A fictional five-skill profile had no confirmed numeric 75% matches among these samples. In a separate real ALTEN France sample, a hypothetical set of recognized posting skills produced one 69% score and two unscored assessments. Missing or uncertain evidence must not be inflated into a match.

## New permitted source: Remotive

[Public API documentation and terms](https://github.com/remotive-com/remote-jobs-api) explicitly allow attributed use of the public feed, require the original Remotive link and source attribution, and recommend at most four fetches per day. The public listings are delayed by 24 hours. The live request to the documented software-development endpoint succeeded: 13 returned, all 13 parsed by the adapter using the captured response, six explicitly worldwide, one additional geography string explicitly included Morocco, and none passed the junior full-time contract filter in that snapshot. Therefore Remotive improves potential coverage, not the number of immediate qualifying jobs.

The optional source requests one bounded page of up to 50 jobs; fixed feed results are shared across local search keywords. It retains the original eligibility region and attributed URL, does not infer worldwide eligibility from the remote flag, and does not promote an unknown publication date to a fresh date. The dashboard signals the 24-hour delay. The persisted source cooldown reserves at least six hours before dispatch, including failed requests. After a long provider cooldown, a manual search pauses with resume information instead of waiting indefinitely or repeatedly querying the provider. Older listings are unverified until the owner checks their availability. The feed is not forwarded to other job boards.

## Regression verification

- A fictional Remotive response checks URL attribution, regional restrictions, missing geography, unknown dates and rejection of external links.
- An API-level discovery test verifies one feed fetch for multiple keywords, the six-hour reservation before dispatch, manual pause/resume, persisted duplicate identity and unverified availability.
- Worldwide/anywhere aliases now produce a conservative cross-source duplicate review candidate, not an automatic merge.
- A synthetic junior listing with verified matching evidence verifies that the 75% filter includes current analyses, the seven-day filter excludes older jobs, and changing the profile excludes stale scores.

Repeat the automated checks with `./scripts/check`. On the owner's laptop, use [LOCAL_SETUP.md](LOCAL_SETUP.md) to configure saved searches, inspect discovery history and per-source logs, and confirm that the actual network path works. Do not repeatedly run live checks during a provider's cooldown.

Primary provider references: [SmartRecruiters Posting API](https://developers.smartrecruiters.com/docs/posting-api), [Greenhouse job board documentation](https://developers.greenhouse.io/), [Lever Posting API](https://github.com/lever/postings-api), [Screeningpass public API](https://www.screeningpass.ai/documentation/), [Arbeitnow public feed](https://www.arbeitnow.com/blog/job-board-api), [Jobicy public API](https://jobicy.com/jobs-rss-feed), and [Remotive public API](https://remotive.com/remote-jobs/api).
