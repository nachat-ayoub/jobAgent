# Discovery sources

| Switch | Connection | Accepted listings |
| --- | --- | --- |
| LinkedIn | Local SearXNG, linkedin.com | Individual jobs with numeric view IDs |
| Indeed | Local SearXNG, indeed.com | Regional or main viewjob URLs with a job key |
| Wellfound | Local SearXNG, wellfound.com | Individual jobs with a numeric ID |
| Stagiaires.ma | Local SearXNG, stagiaires.ma | Moroccan internship listings with a numeric ID |
| Himalayas | [Public search API](https://himalayas.app/docs/remote-jobs-api) | Remote roles with original Himalayas listing URLs |

The [local search service](../LOCAL_SETUP.md#local-board-search) sends site-specific queries to search engines. JobAgent accepts only direct links on the selected domain. Search excerpts remain provisional. Availability, coverage and throttling depend on the engines. No discovery key or credit ledger is used.

Himalayas receives the keyword, page, sort order and applicable country or worldwide filter. The worker rejects expired records and keeps location restrictions for local screening.

Disabling a board prevents future dispatches, including scheduled searches. Old presets containing retired boards must be replaced. See the [user guide](../USER_GUIDE.md#internship-discovery).
