# Discovery sources

| Switch | Connection | Accepted listings |
| --- | --- | --- |
| LinkedIn | Tavily, linkedin.com | Individual jobs with numeric view IDs |
| Indeed | Tavily, indeed.com | Regional or main viewjob URLs with a job key |
| Wellfound | Tavily, wellfound.com | Individual jobs with a numeric ID |
| Stagiaires.ma | Tavily, stagiaires.ma | Moroccan internship listings with a numeric ID |
| Himalayas | [Public search API](https://himalayas.app/docs/remote-jobs-api) | Remote roles with original Himalayas listing URLs |

The [Tavily Search API](https://docs.tavily.com/documentation/api-reference/endpoint/search) receives the effective keyword, contract terms, location, optional time range and one board domain. Its index can miss openings and retain expired ones. The worker does not open the result links. All four boards draw from the same local credit limits. The dashboard identifies excerpts for owner review.

Himalayas receives the keyword, page, sort order and applicable country or worldwide filter. The worker rejects expired records and keeps location restrictions for local screening.

Disabling a board prevents future dispatches, including scheduled searches. Old presets containing retired boards must be replaced. See the [user guide](../USER_GUIDE.md#internship-discovery).
