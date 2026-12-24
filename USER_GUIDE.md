# JobAgent user guide

See the [README](README.md) for the overview and first-time setup.

A private, local-first internship discovery, matching and application tracker for Fedora. JobAgent searches permitted sources, explains fit using verified profile evidence, and tracks applications you submit yourself. CV Studio remains available for optional manual drafting.

For daily local use, follow the [Fedora production setup](#fedora-production-service).

## Development startup

From the project root with Node 24, npm, uv and Python 3.12 installed:

```sh
./scripts/setup
./scripts/dev
```

Setup installs the locked dependencies. Development startup applies pending migrations and runs Vite and FastAPI on loopback. Stop both with Ctrl+C. The dashboard is at http://127.0.0.1:5173 and API documentation is at http://127.0.0.1:8000/docs. Check readiness at http://127.0.0.1:8000/api/health. Ports 5173 and 8000 must be available.

SQLite lives in data/ by default. Copy .env.example to .env to set a private data location. Treat .env as a trusted local shell file. Keep backups of the data directory with the services stopped. The development launcher is intended for a single local user.

## Appearance

Open **Settings → Appearance**. Choose Catppuccin (the default),
Elegant Luxury, Twitter, Supabase, Amber Minimal, or Solar Dusk from the illustrated theme cards, then
choose **Light** or **Dark**. The header sun/moon button changes the same color
mode without changing your selected palette. Changes apply immediately, require
no profile unlock or network request, and are remembered in the current
browser. They do not affect your private data, generated CVs or backend settings.

Developers can add or replace a local TweakCN palette by following the
[preset instructions](frontend/src/themes/README.md).

## Professional profile

Open **My profile** in the sidebar. To unlock it, read the owner-only access key locally with `cat data/profile.key` from the project root. When using JOBAGENT_DATA_DIR, read profile.key there instead. Paste it into the password field. The browser keeps a strict, HTTP-only session cookie for seven days from the last successful unlock. The same browser stays unlocked across service and browser restarts until that deadline, unless you explicitly lock the profile or restore a backup. Use **Lock profile** when finished on a shared computer. This revokes the dashboard session across tabs and clears cached data in the locking tab. Close other tabs that still display private information.

- **Enter verified information.** Choose a group, select **Add**, enter the fact and save. Use **Edit** or **Delete** beside an existing entry. Screening questions require an answer. Core completeness counts nine categories, including one technical skill, framework or programming language. Separate evidence counts show verified education, experience, project responsibilities and technical skills.
- **Import a CV.** Open **Import & review → Choose PDF**. Select a text-based PDF up to 5 MiB. The local Poppler `pdftotext` executable extracts selectable text. English and French headings, contact labels and technical lists guide local extraction. Unclassified facts need a field selection. Image-only or encrypted documents require a text-based export. The original PDF is saved locally and can be downloaded or removed under **Source PDFs**.
- **Import public GitHub data.** Enter a username or `owner/repository`, or paste its public GitHub URL. A username imports public profile fields and up to three recently updated owned repositories. Import additional repositories individually. Each repository proposal includes its description, reported languages, topics and recognized README technology mentions, and up to 6000 characters of README text when available. Only the public identifier is sent to GitHub. The integration uses anonymous requests.
- **Review proposals.** Choose **Accept** to save a ready new proposal as verified immediately. Choose **Edit** to check or change its field, text or repository metadata and select **Save as verified**. Conflicting, partial or incomplete proposals do not have an Accept button. A singleton field with an existing value shows that value and requires **Confirm replacement**. Filter the queue by category or review status and search proposed and verified values. Select proposals to preview and confirm a bulk rejection. Suggested cleanup previews equivalent verified facts and clearly invalid fragments. Unreviewed items survive restarts and contribute nothing to completeness. Repository evidence stays in Projects. Record skills and personal contributions separately.
- **Remove data.** Removing a source PDF preserves its existing entries and proposals. **Delete entire profile** clears verified entries, pending proposals and stored PDFs together. Existing backups are independent copies.

### Recommended: prepare your profile with JSON

1. Open **My profile → Import & review → Import a JSON profile**. Click **Copy ChatGPT prompt** and paste it into ChatGPT with your master CV. Answer its questions about missing dates, experience, personal contributions, preferences and other information; omit anything you cannot confirm. The prompt contains the profile field catalog, not your personal data. The **Download JSON schema** button provides the same format for validation or manual editing.
2. Download the resulting `PROFILE.json` file. Keep it outside the public source repository and do not include credentials. The UTF-8 JSON file uses version `1`, at most 500 facts and at most 2 MiB. Every fact contains the section key, string value, and an object of optional nonempty string fields. Unknown section/field keys, malformed types, duplicate object keys, and unsupported versions are rejected before any records change.
3. Choose **Choose JSON profile file**. JobAgent validates the complete file locally and previews its new facts and exact matches to pending facts from earlier imports. Verified duplicates and repeated facts in the same file are skipped. No verified facts are changed yet.
4. Review the preview with **All**, **Needs review**, or the **Profile category** selector (one entry per catalog section, with a count). Click **Confirm and save all ... ready facts** to verify every ready fact in this file (including exact pending matches, even outside the current view) in one step. The button does not affect unrelated pending proposals or overwrite verified facts. Conflicts, partial evidence and incomplete entries remain in the review queue for individual review. If the profile changes between preview and confirmation, upload the file again to refresh the preview.
5. Continue reviewing conflicts and any missing fields. You can update and import the JSON again as your profile evolves. Omitting a fact from the file does not delete it from the workspace.

Example structure (fictional example, not a candidate fact):

```json
{
  "version": 1,
  "facts": [
    {
      "section": "project",
      "value": "Example project",
      "fields": {
        "kind": "Academic",
        "responsibilities": "Implemented input validation",
        "technologies": "Python, SQLite"
      }
    }
  ]
}
```

The previous Markdown import is still supported by the protected `/api/profile/imports/markdown` API for compatibility, and **Verified profile → Export profile as Markdown** remains available. Markdown exports use literal blocks for values. The API's `/markdown/template` path provides its original template. The dashboard now recommends JSON for new structured imports. PDF and public GitHub imports remain unchanged. For unclassified excerpts from any import, **Suggest field from label** checks local heading aliases.

### Profile API and local storage

The protected API is under `/api/profile`. Swagger's **Authorize** accepts the local key through the `X-JobAgent-Key` header. The dashboard uses the Vite proxy and a same-origin session. The API requires the current profile revision on edits, confirmations, rejections and deletions. A conflict prompts a fresh review. Imported binary data lives inside SQLite in the ignored data directory. The PDF parser uses private temporary storage, a 256 MiB address-space limit, a 256 KiB text-output limit, a CPU limit and a 10-second wall timeout. One import runs at a time. Both `pdftotext` and `prlimit` were present on the verified Fedora installation.

### Reference CVs

Place owner-only PDFs in the workspace’s `reference-cvs/` directory. The French slot reads `cv_french.pdf`. The English slot accepts `cv-english.pdf` or `cv_english.pdf`. In **My profile → Import & review → Reference CVs**, open each comparison to see equivalent verified facts, partial evidence, potential conflicts, new facts and unclassified information. The comparison uses local text extraction. Use the profile’s existing import and review controls to add or correct a fact. Matching reads only verified entries. The local JobAgent suggestion records the project’s scope and technologies and opens for individual review before it can become candidate evidence.

## Internship discovery

Unlock **My profile**, then open **Internship discovery**. Enter one keyword and one location per line in the respective fields. The profile supplies initial French and English terms, preferred locations and a duration when recognizable. Morocco comes first, followed by France and remote when selected in the profile or saved search. Use **Save configuration** to name a reusable search, or **Use last search** to restore the latest run.


#### Start with focused search templates

Open **Configure search → Quick-start search templates** and apply a role-specific bilingual Morocco internship, a worldwide-remote internship, or a separate junior full-time template. Each uses 2–4 search terms and one canonical destination instead of multiplying every role by every location. Applying replaces the current keyword, location and contract fields only; internship templates enforce a minimum of at least four months while preserving stricter minimums, an explicitly entered exact duration, and the existing unknown-duration opt-in. Enabled sources, required skill, publication age and per-query match limit are unchanged. Nothing is searched or saved until you choose the corresponding action.

Use the **7 days** shortcut for fresh postings or **30 days** to broaden coverage; older roles can require availability checks. Start with 10–20 matches per query and source, then increase if needed. Duplicate keyword/location lines with equivalent French/English case, accents and spacing are sent once. The visible combinations estimate is an upper bound: source-specific geographic restrictions, shared fixed feeds and provider quotas can reduce actual requests. The worldwide-remote template requires affirmative global eligibility, not merely a remote label.


**Search now** processes every keyword and location combination for the selected sources. For each query and source, choose up to 100 matches. New configurations default to 20. SmartRecruiters uses offsets with up to 20 listings per page, and Lever uses skips with 50 per page. Equivalent SmartRecruiters keywords and Lever’s fixed board snapshots share requests across filters. An unfinished query retains its cursor and stored rows across pause or restart. Most provider queries are capped at eight pages. Jooble has a smaller budget. Search history shows a partial result when a provider or page budget limits coverage. The status beside each source shows its last outcome and remaining cooldown. Enable a cooling source to queue it, or leave it enabled if already included. The runner continues with eligible sources first. Jooble defers rate-limited requests until its UTC quota reset or the provider’s longer cooldown. Search history shows completed query counts, unique listings per source, zero results and errors. Use **Copy report** inside a search entry to copy all of its filters, source summaries, rejection reasons and individual query results, including collapsed sources. **Copy history page** copies all runs on the current history page. The text stays on your clipboard until you share it; no CV or profile records are included. Cancelling preserves completed results. Restarting the backend interrupts the run and preserves stored cooldowns.

| Automated source | Scope |
|---|---|
| ALTEN, Inetum, Devoteam, SQLI, Coface, Scalian, TRIGO, Talan, Digital Virgo, Wavestone and Forvis Mazars via SmartRecruiters | Employer boards with country or city filters, including Morocco and France. [Posting API](https://developers.smartrecruiters.com/docs/posting-api) |
| Nuitée via Greenhouse | Employer board that includes Moroccan roles when listed. [Job Board API](https://docs.greenhouse.io/job-board.html) |
| Scaleway and Theodo Maroc via Lever | Scaleway covers France and roles explicitly tagged as remote. Theodo Maroc is scoped to Casablanca. [Postings API](https://github.com/lever/postings-api) |
| Screeningpass | French internship and apprenticeship search, subject to anonymous quotas. [Service documentation](https://www.screeningpass.ai/en-us/guides/job-search-api-mcp/) |
| Jobicy | Free public worldwide remote engineering feed, first page (100), with source attribution and status checks. [API documentation](https://jobicy.com/jobs-rss-feed) |
| Remotive | Public remote software feed (up to 50), delayed 24 hours; original link and attribution, six-hour cooldown. [API and terms](https://github.com/remotive-com/remote-jobs-api) |
| Arbeitnow | First page of its European feed. [Public feed documentation](https://www.arbeitnow.com/blog/job-board-api) |
| Jooble Morocco | Optional official API with a country-specific key. [Setup and connection test](#jooble-morocco) |
| HelloWork | Optional JobSpy parser. Enable `JOBAGENT_HELLOWORK_LICENSED` only with permission covering automated access. Cards may omit descriptions. |

Choose **Junior full-time** to include junior/entry-level jobs with explicit full-time or permanent contract evidence rather than internships. The **Minimum internship duration** filter accepts roles with a sufficiently long documented maximum; unknown durations are excluded unless the explicit checkbox is enabled. Enter **Worldwide remote** for listings with explicit worldwide eligibility, rather than treating generic remote labels as worldwide. The results panel also supports configurable minimum current match score, maximum publication age and an optional confirmed-duplicate filter. Unknown or stale scores do not pass a positive minimum. Saved and applied duplicate records remain visible; no records are deleted.

Jobicy is an opt-in public remote engineering source. It uses no key, paid direct application link or AI. The first page is shared across local queries and the source waits at least one hour before another request. The source URL and attribution are retained. Up to 100 previously saved, not-closed Jobicy IDs are checked on each selected source run, oldest verified first. Explicitly expired or closed jobs are excluded from active recommendations; unknown status is kept as a review case, not treated as a confirmed closure. The remote feed may return fewer than requested and is not exhaustive. Remotive is a separate opt-in source with explicit candidate location restrictions and at most one request per six hours. Long cooldowns pause the search so it can resume later. See [live discovery verification](DISCOVERY_VERIFICATION.md).

### Source controls and discovery logs

Each automatic source in **Configure search** has a single **Enabled / Disabled** switch. Selected cards appear first, and your last source selection is remembered in this browser without starting a search. On first use, the latest recorded search supplies the selection when available. Turning a switch on includes the authorized source in the current manual-search draft; turning it off also prevents that source from running in scheduled searches. Existing saved presets and jobs are not deleted, and loading a preset does not change global source modes. Previously paused sources appear off until explicitly switched back on. A request already dispatched may finish. A cooling source can be selected and queued; authorization or unavailable setup still prevents automatic requests.

Open **Discovery logs → View logs** to inspect recent search start/finish, request duration, retry, failure category, row counts, filtering and source-control events. The expanded full-width log list uses severity badges, readable source/run identifiers, exact local timestamps and compact metrics. Filter by source, severity or event/status/run text, then expand a row for its original diagnostic JSON. **Copy event** copies one record; **Copy filtered logs** copies all loaded matches as JSONL, including matches on other display pages. Filters cover the latest 100 loaded records for the selected source (or all sources), not the entire archive. Logs intentionally contain event metadata rather than job descriptions, query text, credentials or raw provider diagnostics. The local workspace stores a maximum of five rotating JSONL files, 10 MB each by default. Set `JOBAGENT_DISCOVERY_LOG_MB` in the ignored `.env` to a total cap from 5 to 100 MB; the default is 50 MB. Old segments are deleted on rotation. Log cleanup doesn't delete jobs, application records or CVs. Logs are excluded from the backup snapshot and Git.

### Jooble Morocco

Jooble is optional and stays out of default searches. Check the grant accompanying your Morocco API key before installation. The public guide describes search, display and field extraction. It does not specify a retention period or grant for local analysis, scheduled storage and private Discord delivery. Enable the provider only if your grant covers the uses you plan to enable and the workspace’s local retention. JobAgent currently keeps saved excerpts alongside the opportunity record. [Morocco API portal](https://ma.jooble.org/api/about) · [Connection guide and API terms notice](https://help.jooble.org/en/support/solutions/articles/60000922689-how-to-connect-to-the-jooble-rest-api)

Open **Settings → Discovery APIs → Jooble Morocco API key**, confirm your grant, paste and save the key in the masked input. JobAgent saves it locally in `jooble.key` with mode 0600. Replace or remove it from the same panel. Keep keys out of Git, chat and command arguments.

Start JobAgent, unlock your profile and open **Internship discovery → Configure search → Jooble Morocco → Test Jooble connection**. The test uses one request and stores no listings. Wait for the displayed cooldown, then select Jooble and run a Morocco search with one or two targeted terms such as `Stage PFE informatique` and `Software Engineer Intern`. Check the report and open any matching listing through its Jooble link. Save the configuration and select it in **AI Agent** to include Jooble in scheduled discovery.

`JOBAGENT_JOOBLE_DAILY_BUDGET` in `.env` sets the local daily budget from 1 to 100 and defaults to 60. Attempts, timeouts and connection tests count against the same allowance. SQLite accounting resets at midnight UTC and covers requests JobAgent makes in this workspace. A run makes at most eight requests and uses at most three 20-row pages per query. Selecting Morocco with Moroccan cities uses the country query. The worker also rotates through unfinished keyword queries before repeating pages. It does not fetch redirected employer pages. Jooble supplies listing excerpts and last-update timestamps. JobAgent leaves publication dates unknown, ranks those opportunities behind recent dated listings, and marks analysis as provisional. [REST API documentation](https://help.jooble.org/en/support/solutions/articles/60001448238-rest-api-documentation)

### Tavily web search (optional)

Tavily uses its [official Search API](https://docs.tavily.com/documentation/api-reference/endpoint/search), not an unauthorized scraper. Its [free tier](https://docs.tavily.com/sdk/python/quick-start) currently offers 1,000 monthly credits. Create a free account and API key at [Tavily](https://app.tavily.com/). Keep payment/overage disabled and check the account's actual remaining allowance. Prefer a dedicated key; requests from other apps do not appear in JobAgent's local counters. JobAgent never uses advanced search, generated answers, extract, crawl, or paid-only options.

Open **Settings → Discovery APIs → Tavily API key**. Confirm the free-tier conditions and save the key privately. No restart is needed. In **Discovery → Configure search**, find **Tavily · Web search**, enable it and optionally click **Test Tavily connection (1 credit)**. The test saves no jobs. Select Tavily alongside any existing sources and save your search or schedule normally; it is not added to default searches.

A basic request retrieves at most ten indexed results. Related bilingual role terms share one provider query when possible, with each original keyword checked locally. A search can consume at most ten local credits; by default the daily cap is 30, and the hard monthly maximum is 1,000. Use `JOBAGENT_TAVILY_DAILY_BUDGET` (1–100) and `JOBAGENT_TAVILY_MONTHLY_BUDGET` (1–1000) in ignored .env to lower these limits. A test, timeout, interrupted or failed attempted request also counts. The private atomic quota ledger is separate from database backups, preventing an old database restore from rolling back counted attempts. It fails closed if unreadable. Daily and monthly counters reset at midnight UTC and the start of a UTC month respectively. The source card shows remaining local usage. When a cap or access failure stops Tavily, other eligible providers continue; inspect the search report for the reason. No automatic retry is made for a paid-credit-consuming request.

Only direct individual job URLs are admitted, including recognized Wellfound, LinkedIn, Indeed, Bayt, Moroccan boards and employer/ATS job pages. Category pages, articles, tracking redirects, and unrecognizable links are filtered. JobAgent never fetches those result pages. Search-index excerpts are incomplete and do not prove a posting is still open. Explicit contract/geography conflicts or known stale publication dates are rejected; ambiguous publication dates and other plausible incomplete facts remain unverified review leads. The index time filter is not proof of a job's publication date. For unknown dates, select **Uncertain** or **Incomplete** in the jobs filters and inspect the original posting; enrich it with permitted information before generating a CV. The canonical listing URL/ID deduplicates repeated source links. Search queries contain only your configured job keywords and locations, not your profile or CV.

### Other boards and manual import

The [source registry](knowledge/DISCOVERY_SOURCES.md) records employer access decisions and live probe results.

All ten sites provided by pinned JobSpy 1.5.0 have individual dashboard cards and active/paused/disabled settings. The library's MIT license does not grant access to a provider. An active mode alone does not authorize requests: optional adapters start unconfigured until you obtain explicit permission covering the interface, local storage and processing. Add the matching flag from `.env.example` to your ignored local `.env`, then restart. If you do not have permission, use native alerts or **Import a job URL**, which saves your supplied fields locally without fetching the page. A duplicate opens the existing record. [JobSpy repository](https://github.com/speedyapply/JobSpy)

Licensed adapters use a fixed identifiable HTTP client, no impersonation, proxy rotation, authentication bypass or CAPTCHA handling. Each licensed query reads one search page, up to ten listing cards, and LinkedIn/Bayt at most three sequential listing details. Results may be incomplete; listing snippets do not establish an overall match score. A configured flag does not mean the provider is reachable or the live access is verified. Access errors stop requests and appear in history. Regional sites are skipped for incompatible locations rather than counted as successful empty searches. Worldwide remote requires worldwide location evidence, never simply a remote flag.

| Source | Geography and access |
|---|---|
| LinkedIn | Global search, including Morocco. `JOBAGENT_LINKEDIN_LICENSED` enables licensed guest-search and listing pages. Otherwise native alerts/manual import. [Native alerts](https://www.linkedin.com/help/linkedin/answer/a511279) |
| Indeed | Regional listings including Morocco; manual-only because the pinned client uses a mobile application key and impersonation. [Publisher documentation](https://docs.indeed.com/indeed-plus/publisher-js-plugin) |
| ZipRecruiter | US/Canada; `JOBAGENT_ZIP_RECRUITER_LICENSED` enables a licensed search-page parser. |
| Glassdoor | Regional listings; manual-only because pinned code uses an internal browser/GraphQL interface. |
| Google Jobs | Global search; manual-only because pinned code uses internal search callbacks and browser-style requests. |
| Bayt | Middle East and North Africa incl. Morocco; `JOBAGENT_BAYT_LICENSED` enables licensed search and detail pages. [Bayt terms](https://www.bayt.com/en/pages/terms/) |
| Naukri | India; manual-only because pinned code generates a protected request token. |
| BDJobs | Bangladesh; `JOBAGENT_BDJOBS_LICENSED` enables a licensed search API page. |
| HelloWork | France; existing `JOBAGENT_HELLOWORK_LICENSED` flag still applies. |
| SEEK | Selected Asia-Pacific markets; `JOBAGENT_SEEK_LICENSED` enables a licensed market-specific search interface. |
| Wellfound | Independent manual and native-alert source. See [saved searches](https://help.wellfound.com/article/782-saved-searches), [Morocco software roles](https://wellfound.com/role/l/software-engineer/morocco) and [remote software roles](https://wellfound.com/role/r/software-engineer). |
| ReKrute | Manual links. Candidate alerts and partner distribution do not establish access to a public listings API. [ReKrute terms](https://www.rekrute.com/fr/conditions-utilisation.html) |
| Stagiaires.ma, Emploi.ma, ANAPEC and MarocAnnonces | Manual links. No permitted public automated listings interface was verified. [Stagiaires.ma](https://www.stagiaires.ma/) · [Emploi.ma terms](https://www.emploi.ma/conditions-generales-utilisation) · [MarocAnnonces FAQ](https://www.marocannonces.com/faq.html) |
| Welcome to the Jungle | Manual links. Its terms restrict scraping and the documented Welcome Kit interface requires recruiter credentials. [Terms](https://www.welcometothejungle.com/en/pages/terms) · [Welcome Kit API](https://developers.welcomekit.co/) |
| Other Moroccan company career pages | Manual links unless the employer offers a documented public feed or explicitly permits automation. The combined employer feeds above cover only their listed companies. |

Wellfound is separate from JobSpy. Save native searches and alerts on Wellfound itself. In JobAgent, paste a direct Wellfound job link and the listing details you are permitted to retain, or review a matching Wellfound alert in the connected Gmail inbox. If the stored excerpt contains exactly one direct job ID and explicit title, employer and location, Inbox offers a Save button. Otherwise use the manual import form. No link is fetched; tracking parameters are stripped, the numeric listing ID deduplicates changed slugs, and available descriptions/dates are not invented. The listing remains unverified until you check it. Owner mode changes do not turn on scraping or prevent an explicit manual import. No authorized direct search transport was verified.

Discovery defaults to relevant and potential roles. Filter separately for uncertain, irrelevant, non-internship, incomplete, undated, fresh or stale listings, provider and analysis state. Open a position for the posting summary, technical and eligibility evidence, CV recommendations and letter talking points. Use the original application link and mark a listing unavailable if it has closed. Publication age and last observation in a provider feed are shown separately. A positive observation establishes that the listing appeared in the feed on that date. Limited searches cannot establish that an omitted listing has closed.

Use zero to disable a publication-age or duration filter. Jooble can retain relevant leads whose publication date or duration is unknown, with incomplete evidence shown separately. Remote requires source metadata, and result counts depend on the selected boards and their bounded result pages. Query sources receive search keywords and locations. Full profile records and screening answers stay local. Discovery uses no AI calls.


### Enrich an existing opportunity

Open the job and select **Enrich opportunity**. Enter the original public HTTPS employer URL and any verified requisition, publication date and duration. Paste the full employer description you are permitted to retain. Saving updates the same opportunity, keeps the provider’s original excerpt and exposes **Reanalyze opportunity**. Link possible duplicates in **Duplicate review** after checking both records. Linking keeps the history and decisions on both records and deduplicates subsequent notifications. Workday and other sources without an authorized adapter use this owner-driven workflow.

The application shows discovery time, publication date, provider update and last-seen time independently. Older imports with no recorded discovery timestamp display an unknown date. A stale assessment can be reviewed while the next enabled analysis run refreshes it. Metadata-only changes preserve the current assessment.

## Verify

Run ./scripts/check for backend tests, frontend tests, ESLint, strict TypeScript checking and a production build. The tests use temporary SQLite databases. See ARCHITECTURE.md for dependency decisions, ROADMAP.md for acceptance criteria and AGENTS.md for engineering constraints.

## Phase 1 verification on Fedora 44

Verified on Python 3.12.16, uv 0.13.13, Node 24.19.0 and npm 11.17.0. The lock files include FastAPI 0.166.0, SQLAlchemy 2.0.59, Alembic 1.20.1, React 19.3.1, Vite 7.3.8 and Tailwind 4.3.5.

Three backend tests cover migrations, readiness, restart persistence, cursor pagination, host/origin checks and WebSocket activity. Two frontend tests cover the live status display, service failure and module navigation. ESLint, TypeScript and the Vite production build passed. A separate headless Chrome run rendered a persisted startup event and the connected status. A socket client received an activity notification through the Vite proxy.

A single warmed development snapshot showed approximately 65 MiB RSS for Uvicorn and 135 MiB for the Vite process. These are process readings, excluding the browser, helper processes and any future inference. Model and document-generation peaks require separate measurement in their respective phases. Starlette currently emits a test-client deprecation warning for HTTPX. The npm install also reports an end-of-support warning for ESLint 9. Review the lint and test toolchain during the next dependency update.

## Phase 2 verification

On Fedora, 20 backend and four frontend tests passed, along with ESLint, strict TypeScript checking and a production build. Headless Chrome exercised profile unlock, manual creation and editing, synthetic PDF upload, proposal editing, replacement and rejection, mocked GitHub repository review, persistence across a process restart, full profile deletion and locking. This browser run used a disposable database. The migrated development workspace reported revision 0002_profile. Direct Swagger navigation succeeded, and cross-site HTTP requests and direct Vite filesystem access to the private key and SQLite file returned 403.

The Markdown extension passed 35 backend tests, five frontend tests, lint, TypeScript and the production build. A disposable Chrome workspace verified template download, import, bulk approval, verified export and conflict resolution after editing and reimporting the exported file. The live database remains at revision 0002_profile.

## Phase 3 verification

The expanded discovery workflow passed 52 backend tests and seven frontend tests, ESLint, TypeScript, the Vite production build and the Alembic schema check. The workspace migrated to `0004_discovery_presets`. A private pre-migration backup confirmed the existing application rows were preserved. SQLite integrity and foreign-key checks passed.

A disposable Chrome workspace verified a two-keyword, two-location Scaleway run, per-source counts, preset saving, manual import and shortlisting. Separate live probes found a Moroccan Stage PFE at Inetum and three French internship matches in the Scaleway response. ALTEN returned no listings for the sampled query, and none of Nuitée’s 47 returned listings matched the sampled filters. The tests simulate rate limits and confirm that search continues on another source before resuming the queued one. The Starlette HTTPX test-client deprecation warning remains.

## Phase 4 matching

Manual searches automatically estimate fit for new or outdated active opportunities, including excerpts and eligibility-review leads against your verified profile. **View analysis** opens an already-current result; **Analyze all pending** processes eligible saved opportunities across every page, not only your saved jobs. Closed and dismissed listings remain outside this bulk workflow. Provisional scores show evidence coverage and cannot qualify as strict high matches. You can still analyze or refresh an individual opportunity from its details. Scheduled discovery continues to respect your separate analysis schedule and limits. No AI provider is used for these assessments.

The job detail separates technical evidence, role relevance, eligibility and evidence coverage. Technical comparisons weigh explicit required groups at four and preferred groups at two. An alternative group can earn credit once. Role evidence scores personally scoped work, verified standalone skills, and team context or documented transfers separately. When both components have positive evidence, overall suitability weighs named technical evidence at 60% and role evidence at 40%. If a posting provides only broader competencies, it can receive role evidence and a recommendation while overall fit stays unscored. The coverage denominator counts extracted named, competency and eligibility criteria. Search geography is reported separately from eligibility. Missing evidence remains distinct from a verified schedule conflict, and eligibility is separate from ranking. Review the original requirements, evidence excerpts and preparation suggestions before applying.

Opportunity analysis uses deterministic parsing and verified profile comparisons. The Codex indicator checks the CLI and login locally. Model access and allowance are checked only during an explicit CV request.

Results persist in SQLite. Analyze reuses the saved result when its inputs match. Relevant verified edits, listing changes or a rule version update mark earlier evidence stale. The previous assessment remains available in opportunity details. Academic and language results show whether the requirement is supported, needs confirmation or conflicts with verified information.


### Discovery and matching quality

New searches default to a 30-day publication window. Change **Maximum age in days** per search or set `JOBAGENT_DISCOVERY_DAYS` as the workspace default. Use 0 to include any age. Older saved listings remain accessible and are marked potentially stale. Overview counts recent, non-dismissed software opportunities separately from total discoveries, off-topic listings and jobs without a current match score. Missing publication dates are excluded from the recent count while the age window is enabled.

Fit estimates compare direct and transferable evidence; evidence coverage is shown separately, with a provisional label for excerpts and unresolved eligibility. Sort by highest match, choose a minimum fit score, or switch to strict evidence only. A strict match does not imply an employer decision. Review supporting excerpts, unknowns and eligibility concerns alongside the score. Employer background and optional tools do not affect the score. Project ranking emphasizes verified individual work relevant to the role. Select **Refresh analysis** or **Analyze all pending** to refresh a listing after a matching update. Saving remains a local opportunity decision. It has no effect on the analysis method.

## Phase 5 CV Studio

Choose **Settings → CV generation** for [Codex CLI, local Ollama or template only](CODEX_CV.md). For a saved internship, **Tailor CV with Codex** sends compact job and evidence data to OpenAI. **Tailor CV with Ollama** uses the local server. Manual preparation stays local.

Unlock **My profile**, then open **CV Studio** or select **Create tailored CV** in an opportunity’s details to preselect it. Choose **Tailored to a job** and select a saved listing, or choose **Master document** for a general CV. Choose English or French and the standard or compact Engineering Resumes template or LaTeX ATS. Select **Prepare template draft**, or explicitly choose the configured Ollama or Codex assistance button. Review and reorder verified facts in the Review step, then select **Generate tailored CV** or **Generate master CV** to save and preview the document. To change fact wording, edit the verified entry in My profile and prepare a fresh draft. Use **Reviewed English wording** and **Reviewed French wording** in My profile to store descriptions separately from the original verified facts. CV Studio flags missing reviewed descriptions and links to the corresponding entry in the selected language. Common language names and proficiency labels use fixed mappings. Institution, employer and technology names retain their verified spelling.

Tailored documents prioritize saved matching evidence or run the deterministic rules when a job has no saved analysis. Project and experience technologies stay in their original sections. Technical categories are deduplicated across skills, frameworks and programming entries. Review ambiguous spoken-language entries in My profile. CV Studio shows selection reasons and lets you reorder entries within sections. Selected CV text can flow onto another page. The Engineering Resumes A4 templates use blue headings and allow longer content to flow across pages. The compact variant reduces vertical margins. [RenderCV 2.8](https://pypi.org/project/rendercv/2.8/)

Choose **Motivation letter** or **Application email** for an editable bilingual draft. Letters use supported role duties and ranked candidate evidence. Email drafts have a separate subject and shorter body. Existing application drafts and attachments stay version-bound. Use **Preview letter PDF** or **Download letter PDF** to render the saved text version as a professional A4 PDF. The text version remains available for editing in a new draft or download.

After generation, preview, compare, download or delete versions in **Document history**. For a saved **tailored CV**, open its preview and select **Copy CV review prompt** to review that exact version with ChatGPT. JobAgent locally extracts the PDF body, omits its contact header, redacts common contact/credential strings and includes the associated saved posting and current relevant verified professional evidence. It never automatically sends anything. Review the copied text before sharing, since professional history and other private details may remain. The requested score out of 10 is an estimated review of requirements, truthful evidence, relevance and text readability, not an ATS score or hiring prediction. If the profile or job has changed since generation the prompt says so; it never substitutes a current draft for an older PDF. Attach the actual PDF separately only if you choose to share it for visual layout review. Every saved version is independent. A verified profile or job change requires preparing a fresh draft. Generated files are stored in the private `documents/` folder under the workspace data directory. Include that folder with the SQLite database when making a workspace backup.

## Phase 6 application tracking

From an internship’s details, select **Prepare application**, then **Prepare package**. JobAgent creates one application per internship and reopens it on repeat requests. Preparation copies verified contact information, uses matching evidence to select relevant profile facts, and picks the latest available tailored documents in the package’s language. If a CV is missing, generate one from the application or choose a version from CV Studio. Initial cover letter and email text use verified facts. The editor lets you change those drafts and select exact document versions.

Review the listed requirements and add any screening questions from the application form. Clearly separated questions detected in the job description are prefilled from exact matches in the verified answer catalog. Questions without a verified answer remain empty. Select a verified answer from the catalog or provide your own answer. Save changes, then select **Request approval**. An applicant name, tailored CV and answers to all included questions are required for approval.

**Approve package** records the reviewed contents, original link and document versions. Use **Request changes** to reopen the package and clear its current approval. Use **Download recruiter PDFs** for a ZIP of the selected CV and motivation letter PDF with candidate and employer filenames. Use **Download private package** for the PDFs plus package metadata, notes, recent status history, any application email draft, and completed screening answers. Submit using the original application link. Select **Confirm manual submission** only once you have submitted. Use the table or Kanban view to track responses, technical tests, interviews and outcomes. Notes and status history are local. Downloaded ZIPs contain personal information and should be kept private.

Application Details shows readiness, unresolved job requirements, document previews, and suggested versions for the package language. In preparation, explicitly select and save suggested versions or generate a new letter PDF from the saved draft. Version and analysis warnings indicate input changes without replacing earlier attachments. A legacy text letter remains available in the private package. To include a letter in the recruiter ZIP, generate and select a PDF version, then review the package again.

Applications use manual handoff. Overview totals count confirmed submissions and recorded responses, including archived applications in the historical totals. The scheduled interview count reflects the current interview stage. The Inbox prepares local drafts for manual sending. The Interviews page shows the synchronized calendar agenda.

## Gmail setup and recruiter communication

1. In a Google Cloud project, enable the Gmail API. Configure Google Auth Platform branding, audience and data access. For a personal external app in testing, add your Gmail address as a test user. Create an OAuth client with application type **Desktop app** and download its JSON. [Google desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app)
2. Start JobAgent, unlock **My profile**, then open **Settings → Gmail connection**. Follow the built-in setup guide and select the downloaded Desktop OAuth JSON. **Save client JSON** validates and saves only the client locally, in the actual private workspace at owner-only mode 0600, without connecting the account. Existing client and authorization files are never overwritten. The optional terminal instructions show your exact destination and a copyable install command.
3. Select **Connect read access**, follow **Continue to Google authorization** and return to JobAgent. The callback uses a temporary loopback port on the same computer. Reading requests `gmail.readonly`.
4. Open **Inbox → Synchronize now**. Continue while more pages remain. The initial scan covers inbox mail from the last 30 days. Later synchronizations use Gmail history. If Google expires a checkpoint, sync again for a fresh scan. Review the proposed classification and application link. Choosing **unrelated** discards the stored message text. Use the linked application to confirm a status change.
5. Select **Prepare reply** or choose an existing application and **Prepare email**. Review the recipients, subject, body and selected document versions, save the preview, copy the subject and message, and download the selected attachments. Send from your own mail client. Use the application tracker to record submission. If delivery is uncertain, inspect Gmail Sent before taking further action.

**Disconnect** removes the locally stored authorization and retains your local recruitment records. To remove a previously granted send scope, disconnect Gmail in JobAgent, remove the Gmail OAuth client’s access in your Google Account under third-party connections, then reconnect with **Connect read access**. Revoking a shared Google OAuth client may also require reconnecting Calendar. JobAgent reads message headers and Gmail's plain-text snippet. Truncated snippets can omit requirements or dates. Message suggestions use local rules. Synchronization is available on demand or through the optional agent schedule. Gmail access is read-only. Review the [pre-account audit and configuration checklist](SECURITY_AUDIT.md#remaining-risks-and-owner-checklist) before connecting. [Gmail synchronization](https://developers.google.com/workspace/gmail/api/guides/sync)

## Google Calendar setup

Enable the Google Calendar API in Google Cloud and create a Desktop OAuth client. For an app in testing, add your account as a test user. Unlock JobAgent and open **Settings → Google Calendar**, then follow the setup guide and select **Save client JSON** to save the downloaded file in the private workspace. This does not start authorization or overwrite an existing client. The terminal fallback displays your actual local path.

Click **Connect Calendar**, finish the consent flow in the browser and select an owned calendar. Calendar authorization is stored separately from Gmail. It requests read access to the calendar list and event access on owned calendars. The default timezone is Africa/Casablanca and can be changed in Settings. [Google Calendar scopes](https://developers.google.com/workspace/calendar/api/auth)

In **Interviews**, create a local plan manually or use recruiter message evidence. **Extract more from Gmail** uses your existing Gmail read access and reads bounded message content on demand. Review the proposed dates and timezone before saving. **Confirm Calendar event** publishes the exact plan revision and checks conflicts on the selected calendar. Editing a local plan stages the change for a new confirmation. Only events created by JobAgent can be changed or cancelled from the dashboard. Other interview events are read-only agenda entries. JobAgent sends no attendee invitations and keeps preparation notes local.

**Synchronize Calendar** reads the next 90 days, with a bounded scan. Google Calendar supplies the selected calendar’s reminders. A technical test deadline without an end time uses a one-minute marker. Live consent and real event operations await owner configuration. [Google Calendar event management](https://developers.google.com/workspace/calendar/api/guides/create-events)

## Discord bot setup

Follow the [private Discord setup instructions](LOCAL_SETUP.md#discord) to create a bot in a private server you own and paste the token into **Settings → Notifications → Discord bot token**. In the same section, save your user ID and server ID (as copied in Discord Developer Mode), keeping the bot disabled until **Send test notification** succeeds.

Select categories and the high-match threshold, then enable the bot and save. The bot sends notifications only by direct message to the configured server owner after validating ownership. The `/jobs`, `/status`, `/applications`, `/interviews`, and `/help` commands are restricted to a one-to-one bot DM with that owner, and return private, read-only responses. Notifications use compact native Discord embeds with status colors, compatibility, publication date and a clickable approved posting title where available. Details shows the current evidence; Save and Dismiss update the original notification and only its local opportunity state after an owner/DM check. Review locally opens JobAgent. No action submits an application. If a browser blocks a local link, copy its address into a new tab. No public callback server or privileged Discord intent is required.

Discord sends short job, application, recruiter, reminder and error summaries. Review links point to the loopback dashboard and require your local unlock. The bot needs a running backend. Upcoming interview reminders cover the next 24 hours, and repeated source events are deduplicated. Rate limits and connection failures before dispatch are retried up to three attempts. If delivery is uncertain, JobAgent preserves the outcome and avoids replay. Live bot authorization and delivery await owner configuration.

## Autonomous discovery and manual tracking

Unlock **My profile**, then open **AI Agent**. Automation starts disabled on new workspaces. Select saved searches, set the analysis and publication-age limits, and enable the task schedules you want. **Preview dry run** shows the plan using current local records. **Run now** executes the enabled discovery, analysis and opted-in integration steps. Progress, retries and rejection reasons remain visible in the search and execution histories.

The scheduler searches, filters, deduplicates and scores results. Analysis leaves the owner’s shortlist decisions intact. **Start agent** enables the saved mode. **Pause**, **Disable** and **Cancel current run** stop work at a checkpoint. Each saved search retains its five-minute automation budget and resumes unfinished work later.

Open **Applications** to track an internship. After submitting with your own documents, choose **Record external submission** and confirm. Existing generated packages use their version-bound approval workflow. Generate documents manually in **CV Studio** when useful.

Discord uses the existing owner-only bot allowlist. Enable new internship alerts, strong match alerts or the optional previous-day digest with up to three opportunities and public application links when available. The bot can include a public employer application link and summarized overlap with the posting. Gmail remains read-only. Automatic alert extraction stays gated pending provider and Google API authorization.

## Fedora production service

From this checkout, with the development server stopped and Node, npm, uv and Python 3.12 installed:

```sh
./jobagent setup
./jobagent start
```

Open [the production dashboard](http://127.0.0.1:8000/) or select **JobAgent** from the Fedora application menu after starting the service. The launcher opens the default browser. Setup builds the frontend, migrates the workspace and installs the current user's unit, launcher and icon. Production uses one loopback FastAPI worker and serves the dashboard and WebSocket from the same origin. The development server remains available through `./scripts/dev` when production is stopped.

| Action | Command |
| --- | --- |
| Stop or restart | `./jobagent stop` or `./jobagent restart` |
| Status and recent logs | `./jobagent status` and `./jobagent logs` |
| Follow logs | `./jobagent logs -f` |
| CPU, memory and process counts | `./jobagent resources` |
| Enable or disable startup at login | `./jobagent enable` or `./jobagent disable` |
| Apply an updated local checkout | `./jobagent update` |
| Remove the user service and launcher | `./jobagent uninstall` |

In **Settings → Startup**, unlock your profile and use **Start JobAgent at login** to read or change the installed systemd user unit’s persistent enablement. Confirming the switch changes only future startup, not the currently running service or automation policy. It is equivalent to the enable/disable commands above. The setting requires the production installation; it does not silently enable lingering. If you explicitly configure systemd user lingering separately, an enabled user unit may also start before login; otherwise startup occurs when your user session starts.

Closing the browser leaves the service running. During suspend or power-off, scheduled work and notifications wait. Overdue schedules coalesce when the backend runs again. Without lingering, Fedora can stop the user manager when the last session ends. The service uses systemd's restart rate limit and hands shutdown to the workflow checkpoint logic before its stop timeout. Logs use Fedora's journal retention and unit rate limits. The latest 500 finished scheduler executions retain individual detail. Older counts are rolled up. Profile data, applications, approval history, documents and integration deduplication records are retained.

Click the JobAgent version at the bottom of the sidebar to open the dedicated Updates page. An available update is marked there automatically; installation still requires explicit confirmation. For a manual terminal update, stop JobAgent and create a backup before changing the checkout. After selecting the new revision, run `./jobagent update` and start the service if it was stopped before updating. A failed update leaves a previously running service stopped. Updates fetch locked dependencies as needed and never pull or switch Git revisions. Uninstall preserves the checkout and workspace. To move the checkout, uninstall the old unit first, move the project and rerun setup.

To deploy this discovery checkpoint on an existing Fedora installation, run these commands from the project root after selecting the verified commit. The update builds the frontend and applies the migration under the workspace lock.

```sh
./jobagent stop
./jobagent backup create
./jobagent update
./jobagent start
./jobagent status
```

Open **Internship discovery** to add Scalian, TRIGO, Digital Virgo or Wavestone to existing saved searches. Fresh search defaults include them. Talan and Theodo Maroc are available to opt in. Keep the 30-day filter for routine searches and confirm saved schedules in **AI Agent**.


If port 8000 is occupied, stop the development server or identify the listener with `ss -ltnp 'sport = :8000'`. JobAgent leaves existing listeners alone. After fixing repeated startup failures, run `systemctl --user reset-failed jobagent.service` and start again. If the user bus is unavailable, run management commands from a logged-in Fedora session. The scheduler never invokes Codex.

Owner setup remains required for [Gmail OAuth](#gmail-setup-and-recruiter-communication), [Google Calendar OAuth](#google-calendar-setup), and [Discord](#discord-bot-setup). Then choose [execution modes and schedules](#autonomous-discovery-and-manual-tracking) in AI Agent. Fresh workspaces start with automation disabled.

### Private backups and restore

Stop JobAgent and the development server before workspace maintenance. The workspace lock keeps the database and generated documents consistent during snapshot creation and restore. Use the configured workspace directory from `.env` and leave its permissions at 0700.

```sh
./jobagent stop
./jobagent backup create
./jobagent backup list
./jobagent backup validate BACKUP-NAME
./jobagent backup restore BACKUP-NAME
./jobagent start
```

Snapshots under `data/backups/` contain an SQLite online-backup copy, generated files and a checksum manifest. The database includes verified profile facts, source uploads, saved opportunities, packages, approvals, settings and retained scheduler history. Validation checks checksums, SQLite integrity, foreign keys and document references. Restore requires typing the snapshot name, verifies schema compatibility and saves a safety snapshot before replacement. If a restore is interrupted, validate and restore the original snapshot again or choose the safety snapshot. The backend stays blocked while recovery is pending. If the existing workspace fails validation, restore preserves its original files in a private `damaged-*` directory for recovery. Backups from older schemas require the matching checkout for restore, then a normal update. Keep selected snapshots on an encrypted local drive if you need protection from disk failure. Remove obsolete backup directories manually once newer copies have been validated.

The workspace backup excludes `profile.key`, the local dashboard session, Google client files and tokens under `gmail/` and `calendar/`, and `discord/token` (plus any legacy `telegram/token`). To back them up, copy them separately to encrypted, owner-only local storage while the service is stopped, retaining 0700 directories and 0600 files. You can also reconnect accounts from Settings. Restore turns agent automation and Discord off, and cancels pending scheduler and notification work. Reconcile Gmail Sent, Calendar and Discord with any activity that took place after the snapshot before resuming automation or approving actions.

### LinkedIn, Indeed and Moroccan listings

Use **Import a job URL** for LinkedIn or Indeed results from your browser or email alerts. A classified alert in the read-only Inbox opens the form through **Import a job from this alert**. Paste the description and enter the publication date when the source shows one. JobAgent recognizes direct LinkedIn listing IDs and Indeed job keys. Reimport the link with a description to complete an empty lead. Incomplete leads stay outside scheduled matching. Importing a URL makes no request to the website.

LinkedIn's posting API is for approved partners and posting jobs. Indeed’s search plugin requires partner access. Its beta MCP search is documented for Claude connectors with Indeed sign-in. JobAgent has no authorized MCP client path. JobAgent uses the free manual handoff from native email alerts for these providers. Automatic Gmail alert ingestion remains pending confirmation of the applicable platform and Google Workspace access terms. [LinkedIn posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview) · [LinkedIn alerts](https://www.linkedin.com/help/linkedin/answer/a508396) · [Indeed search plugin](https://docs.indeed.com/indeed-plus/publisher-js-plugin) · [Indeed MCP](https://docs.indeed.com/mcp) · [Indeed alerts](https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts)

ReKrute, Emploi.ma and Stagiaires.ma can use the same manual import. This review did not establish a documented authorized search API for these sites. Use the existing named SmartRecruiters, Greenhouse and Lever employer feeds for configured employers. Search history records the completed queries and provider errors. A budget-limited search can resume from the dashboard or on the next scheduled search.

Gmail distinguishes listing alerts, alert setup confirmations, recruitment newsletters and candidate-specific interview requests. Inbox can suggest a correction for legacy broadcast messages. Use **Apply classification correction** to save it without deleting the message. LinkedIn and Indeed alerts can be reviewed locally and imported through Discovery when provider permission for automatic ingestion is unresolved. Scheduled Gmail synchronization processes up to two batches per run. Beginning 1 February 2027, the scheduler pauses direct Gmail and Calendar access pending a supported agent access path. The current owner-initiated Gmail and Calendar routes are unchanged. Google documents a single-account Personal mode OAuth path with an agent client, read-only scopes, and no billing on Standard Tier. The supported transports are Google’s official `gwscli` and Workspace MCP. Neither has been provisioned or verified with this app’s account. [Google Workspace agent access and quota guidance](https://developers.google.com/workspace/guides/quota-usage-tiers) · [Official CLI and Personal mode](https://developers.google.com/workspace/guides/workspace-cli)

## Production recruitment quality upgrade

- Open **Internship discovery** to see direct and related opportunities. Use the career-transition and all-listings filters for broader review and history. The listing detail shows publication, discovery, most recent provider sighting, Jooble update and availability check separately. When you have checked an original posting, use **More actions** to confirm it open or closed. Closed listings stay in history. Stale provider excerpts stay available for review and are omitted from active recommendations.
- In **My profile → Localization**, choose French or English, expand the relevant sections and compare the wording to the verified facts. Edit suggestions and confirm the entries you want to save. For the TRIGO case, start with JobAgent’s AI-assisted testing and workflow responsibilities and the verified personal contribution to DOCFLOW. Keep DOCFLOW’s team-level AI features attributed to the team. CV Studio groups selected facts by section and displays missing wording before you save a letter or email.
- In **Inbox**, **Reclassify unreviewed messages** applies the current local rules in batches. The sync summary reports scanned, classified, relevant, ignored and uncertain counts. Use a recognized direct native-alert link when the saved excerpt identifies the internship, employer and location. Other alerts continue through manual import. Review a saved email and download its checked attachment versions before sending it yourself.
- Severe document warnings require acknowledgement during exact package approval. The recruiter ZIP contains the chosen recruiter PDFs. The private ZIP also contains the application record and preparation material. Manual submission confirmation remains a separate action.

This update applies migrations `0021_listing_evidence` and `0022_mail_draft_versions`. On the existing Fedora installation, run the following from the selected checkout. Reuse the existing pre-update backup if it reflects the current stopped workspace.

```sh
cd ~/Desktop/jobAgent
./jobagent stop
./jobagent update
./jobagent start
./jobagent status
```

The update builds the dashboard and migrates under the workspace lock. See the [evaluation and acceptance checklist](RECRUITMENT_EVALUATION.md#production-quality-and-recruitment-intelligence) before enabling schedules.

## Review proposed French and English wording

Open **My profile → Localization → Localized wording review**. Choose French or English, expand a section and open an entry. Each entry shows its source, verified responsibilities or context, and any wording already approved. Proposed wording appears in an editable text area.

- **Save as draft** keeps your edits for a later session. **Approve this wording** applies the current text to the verified entry.
- To approve several entries, review the text in each, check **Include in approval**, then choose **Confirm and save reviewed wording**. Repeat in the other language.
- If the source evidence changed, compare it with the draft and save the draft again before approving. A replacement for wording already approved requires explicit confirmation.
- Prepare a fresh CV, motivation letter or application email after approval. CV Studio links missing wording to the relevant profile entry and language. Existing document and application versions remain available.

The profile groups technical skills while keeping the source entries available for inspection. Education cards and CVs recover recognizable institution and period fields from older verified entries. Spoken language proficiency appears when the underlying level has been confirmed.

An update to this workflow applies migration `0023_localized_drafts`. Deploy through the production workflow documented under [Fedora production service](#fedora-production-service).
