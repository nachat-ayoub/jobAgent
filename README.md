<p align="center">
  <img src="frontend/src/assets/brand/favicon.svg" width="72" height="72" alt="JobAgent mark" />
</p>

<h1 align="center">JobAgent</h1>
<p align="center"><strong>Find the right opportunities. Prepare better applications. Keep your data local.</strong></p>
<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#what-you-can-do">Features</a> ·
  <a href="#job-sources">Job sources</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="CONTRIBUTING.md">Contributing</a> ·
  <a href="CHANGELOG.md">v0.3.10</a>
</p>

JobAgent is a personal career workspace for students, graduates and early-career developers. Discover internships and junior software jobs, compare them against a verified profile, tailor your CV, prepare application materials and track your recruitment journey in one dashboard.

**Local-first by design.** The dashboard, SQLite database, candidate profile and exported documents live on your computer. Discovery and matching are rule-based; you can use the core workflow without an AI subscription, local model or paid API account. Optional integrations connect to external providers only when configured.

> JobAgent assists you with job searches and preparation. It never submits applications or sends recruitment emails on your behalf. You review the original listing, verify the evidence, and apply yourself.

<p align="center"><img src="docs/images/overview.webp" alt="JobAgent overview dashboard showing fictional opportunities and automation status" width="900" /></p>
<p align="center"><em>Example workspace using synthetic data.</em></p>

## What you can do

| Feature | Capability |
| --- | --- |
| **Discover opportunities** | Search configurable keywords, locations and contract types across supported employer feeds and regional or remote sources. Apply focused bilingual quick-start templates, save reusable searches, compare recorded per-source yield and filtering reasons, and manage rate limits. |
| **Filter with confidence** | Filter by publication age, internship duration, geography, technical relevance and verified match score. Review uncertain eligibility separately; generic remote does not mean worldwide remote. |
| **Maintain a private profile** | Import a PDF CV, structured JSON profile or public GitHub details. Review proposed facts, individual project contributions, languages and translations before approving them. |
| **Understand your fit** | Compare job responsibilities, qualifications and eligibility against verified skills, projects, education and experience. Incomplete and unconfirmed listings receive a provisional fit estimate when evidence allows, with confidence shown separately; strict scores remain separate. |
| **Create application materials** | Generate CVs with a deterministic template, or optionally tailor with local Ollama or signed-in Codex CLI. Preview and export local PDFs; prepare motivation letters and application email drafts. |
| **Track applications** | Manage statuses, follow-ups, recruiter messages and interviews. Connect Gmail and Calendar optionally and review proposed calendar events before confirmation. |
| **Stay organized** | Schedule discovery and analysis, inspect query history or rotating logs, and optionally receive authorized private Discord direct messages. Personalize the interface with six light/dark theme palettes. |
| **Run on your computer** | A single background service serves the dashboard and API. Enable startup at login, inspect resource usage, stop the service or create private backups whenever needed. |

## Quick start

The production service targets Linux with a user-level systemd session. The original implementation was developed for Fedora; the [local setup guide](LOCAL_SETUP.md) includes Ubuntu 24.04 LTS instructions. Other operating systems are not validated.

### 1. Install prerequisites

- Git, curl, CA certificates, Bash, systemd user session
- [uv](https://docs.astral.sh/uv/getting-started/installation/) with Python **3.12**
- [Node.js 24](https://nodejs.org/en/download) with npm
- A modern browser, available disk space, `pdftotext` and `prlimit` (Linux packages such as `poppler-utils` and `util-linux`)

Follow the [OS-specific installation steps](LOCAL_SETUP.md#1-check-and-install-prerequisites), then verify:

```bash
git --version
uv --version
uv python install 3.12
node --version
npm --version
systemctl --user show-environment >/dev/null
```

### 2. Clone and configure a private workspace

```bash
git clone https://github.com/nachat-ayoub/jobAgent.git
cd jobAgent

umask 077
install -d -m 700 "$HOME/.local/share/jobagent/private"
test -f .env || cp .env.example .env
chmod 600 .env
```

Open the ignored local `.env` in a text editor. For a new workspace, set:

```bash
JOBAGENT_DATA_DIR="$HOME/.local/share/jobagent/private"
```

Existing users should keep their existing data-directory setting rather than accidentally creating an empty profile. Do not put private documents, access keys or databases in Git.

### 3. Build and start

```bash
./jobagent setup
./jobagent start
./jobagent status
curl -fsS http://127.0.0.1:8000/api/health
```

Open `http://127.0.0.1:8000/` directly in your local browser. Setup installs pinned dependencies, builds the frontend, migrates the private database and installs a user-level service. No Docker container, hosted server or separate Vite development server is needed for production.

If the first health check arrives while startup is still completing, wait a few seconds and retry. See [the setup guide](LOCAL_SETUP.md#4-build-start-and-open-the-application) for details.

### 4. Make it yours

1. Open **My profile**, unlock the local profile with the workspace's `profile.key`, then import or enter your verified professional details. A JSON import provides a copyable profile-generation prompt and a preview before saving.
2. Open **Internship discovery → Configure search**. Apply a focused bilingual quick-start template or choose your own role keywords, locations, contract type and filters; choose supported sources, then select **Search now**. Review the recorded source performance, filtering reasons and search history before scheduling.
3. For an opportunity you are considering, open its original employer posting. New complete, eligible listings are assessed automatically after a manual search. Open **View analysis**, inspect matching evidence and fill eligibility gaps if needed. **Analyze all pending** also covers saved listings across all pages.
4. Open a saved listing and choose **Create tailored CV**, or use **CV Studio** to choose a target. Start with **Prepare template draft**, review the facts, and generate the saved PDF. Optionally choose an installed Ollama model or a compatible Codex CLI in Settings.
5. Apply manually on the employer's authorized application page and record the result in **Applications**.

Once you have verified a manual search, save your search configuration and enable the desired workflows in **AI Agent**. Background tasks require the running service and an awake computer. Closing the dashboard tab does not stop the service.

## Job sources

JobAgent combines bounded permitted interfaces with owner-reviewed links. No source is exhaustive. Provider terms, geography, pagination, quotas, publication dates and availability all affect results.

| Access | Sources |
| --- | --- |
| **Public feeds and employer boards** | Selected SmartRecruiters employers, Nuitée via Greenhouse, Scaleway and Theodo Maroc via Lever, Screeningpass, Arbeitnow, Jobicy and Remotive. |
| **Optional authorized APIs** | Jooble Morocco and Tavily web search. Bring your own permitted credentials; local request budgets and cooldowns apply. Tavily searches the index for direct individual listings, not the pages themselves. |
| **Permission-gated interfaces** | LinkedIn, Bayt, ZipRecruiter, BDJobs, HelloWork and SEEK adapters require explicit provider authorization appropriate to the interface and intended use. See configuration flags and regional coverage in the guide. |
| **Manual import and native alerts** | LinkedIn and other boards without authorized access, Indeed, Glassdoor, Google Jobs, Naukri, Wellfound, ReKrute and other regional or employer pages. Wellfound and recognized job-alert workflows can supplement manual review; no direct scraping by default. |

Source performance reports compare recorded outcomes (examined, new, existing, filtered, deferred and errors) rather than claiming complete market coverage. The application does not bypass login walls, CAPTCHAs, access restrictions or provider rate limits. A saved listing does not establish that the employer still accepts applications. Explicitly too-short or geographically restricted listings are excluded from stricter searches; opt into incomplete duration or worldwide eligibility leads only if you want a separate **Eligibility review** queue. These provisional listings are not confirmed matches or automatic recommendation notifications.

[Detailed source coverage, access rules and controls](USER_GUIDE.md#internship-discovery) · [Source registry](knowledge/DISCOVERY_SOURCES.md) · [Discovery verification](DISCOVERY_VERIFICATION.md)

## CV providers

| Provider | Where selection runs | What you need |
| --- | --- | --- |
| **Template only** (recommended to start) | Locally, deterministic rules | Nothing extra |
| **Ollama** | On your device | An optional installed model; smaller Qwen3 models are available for testing on modest hardware |
| **Codex CLI** | Remote inference via the local signed-in CLI | Compatible CLI and ChatGPT account; calls consume plan usage and may incur eligible paid usage |

The bundled Engineering Resumes templates render locally with Typst. The optional LaTeX ATS template requires additional TeX packages. Neither an AI-generated CV nor a matching score guarantees ATS success or employer acceptance. Review all claims and documents before submitting.

[Provider setup, privacy and usage limits](CODEX_CV.md) · [CV benchmark on fictional inputs](CV_BENCHMARK.md)

## Optional integrations

Core discovery, matching and template CV preparation do not require these accounts. Configure only what you need, and use your own credentials.

| Integration | Purpose and setup |
| --- | --- |
| **Jooble** | Optional regional search API; [install a permitted key privately](LOCAL_SETUP.md#jooble-morocco). |
| **Tavily** | Optional bounded official web-search API; [install a key and review credit limits](LOCAL_SETUP.md#tavily-web-search-optional). |
| **Gmail** | Review recruitment messages and possible interviews with read access. [OAuth setup](LOCAL_SETUP.md#gmail-read-only). |
| **Google Calendar** | Review interviews and confirm changes to your own calendar. [OAuth setup](LOCAL_SETUP.md#google-calendar). |
| **Discord** | Private embed notifications, local opportunity buttons and read-only bot commands. [Authorization and configuration](#discord-optional). |

### Discord (optional)

Create a bot in a private server you **own**, configure the user and server IDs in JobAgent, and keep its token outside Git. Only the validated owner receives direct messages. The bot does not need Administrator permissions or a public interaction endpoint.

Use the setup instructions in [LOCAL_SETUP.md](LOCAL_SETUP.md#discord) or [USER_GUIDE.md](USER_GUIDE.md#discord-bot-setup). After validating a test DM, enable your preferred notification categories and use `/status`, `/jobs`, `/applications`, `/interviews` and `/help` in the bot's private DM. The older Telegram integration is retired; upgrades preserve historical records but stop Telegram delivery.

## Manage the local service

Run these commands from the repository root:

| Command | Action |
| --- | --- |
| `./jobagent start` / `stop` / `restart` | Manage the running service |
| `./jobagent status` | Check current service state |
| `./jobagent logs` | Inspect local service diagnostics |
| `./jobagent resources` | Inspect CPU and memory consumption |
| `./jobagent enable` / `disable` | Manage startup at user login; also available under Settings → Startup |
| `./jobagent backup create` / `backup list` | Create or list private database snapshots |

**Before updating**, stop the service and create a private backup:

```bash
./jobagent stop
./jobagent backup create
git pull --ff-only
./jobagent update
./jobagent start
./jobagent status
```

The legacy `./scripts/jobagent` launcher remains available. If updating from a version that predates the root launcher, use the old path for the first two commands. Read [backup validation and restore](USER_GUIDE.md#private-backups-and-restore) before restoring; a restore replaces data.

## Architecture

```text
Local browser / dashboard
          │
          ▼
FastAPI service (loopback)
   ├── Discovery adapters and scheduler
   ├── Deterministic eligibility and matching
   ├── Private profile, applications and SQLite
   ├── Local document rendering
   └── Optional provider connections
```

| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn components, Lucide icons |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Data | SQLite, owner-controlled local files |
| Documents | Local Typst / optional LaTeX, deterministic templates, optional AI selection |
| Runtime | Linux user-level systemd service |

See [architecture and implementation boundaries](ARCHITECTURE.md).

## Privacy and security

- The service is bound to loopback for single-user operation. Do not expose it to the internet.
- Profiles, imported CVs, generated materials, logs, databases, backups and keys belong in an owner-only private workspace. Never commit them.
- Opportunity avatars request Google’s favicon service using a fixed public source domain and no referrer. Google can see the request IP and source domain; no private listing URL, keywords, profile or API key is sent. Missing icons show initials.
- Search providers receive configured keywords and locations. Optional account integrations contact their respective services. If you explicitly select Codex, verified evidence and job text may leave the machine for remote inference; Ollama runs locally.
- Match scores are based on verified evidence, not an employer decision. A job listing or model output cannot authorize an action.
- Keep AI and integration accounts optional, and check provider time/usage limits before enabling them.

See [security design](SECURITY_AUDIT.md) and [responsible vulnerability reporting](SECURITY.md).

## Documentation

| Document | Start here for |
| --- | --- |
| [Local setup](LOCAL_SETUP.md) | Installation, profile onboarding, search setup and optional accounts |
| [User guide](USER_GUIDE.md) | Screen-by-screen workflow, scheduling, verification and troubleshooting |
| [CV provider guide](CODEX_CV.md) | Local and remote generation, privacy and usage |
| [Architecture](ARCHITECTURE.md) | Components, storage, API and security boundaries |
| [Discovery verification](DISCOVERY_VERIFICATION.md) | Source checks, constraints and observed coverage |
| [CV benchmark](CV_BENCHMARK.md) | Comparison methodology and results |
| [Recruitment evaluation](RECRUITMENT_EVALUATION.md) | Quality checks and acceptance evidence |
| [Performance review](knowledge/PERFORMANCE.md) | Measured optimization results and boundaries |
| [Roadmap](ROADMAP.md) · [TODO](TODO.md) | Progress and remaining work |
| [Contributing](CONTRIBUTING.md) | Development setup, tests, issue guidelines |
| [Security policy](SECURITY.md) | Private reporting and data-handling guidance |

## Contributing

Feedback, bug reports and improvement proposals are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before preparing a change and use the issue templates for reproducible, sanitized reports. Keep real CVs, contact details, account identifiers, messages and credentials out of issues, screenshots and pull requests.

## Credits and licensing

JobAgent builds on the original [kassimiayoub/jobAgent](https://github.com/kassimiayoub/jobAgent) project, with ongoing development in [nachat-ayoub/jobAgent](https://github.com/nachat-ayoub/jobAgent). Third-party component and theme notices are retained in the repository, including the [shadcn](frontend/SHADCN-LICENSE) and [TweakCN](frontend/TWEAKCN-LICENSE) notices.

JobAgent is **source-available for noncommercial use** under the [PolyForm Noncommercial License 1.0.0](LICENSE) (`PolyForm-Noncommercial-1.0.0`). The license permits noncommercial use, changes and redistribution subject to its terms, including preservation of the [required attribution notice](NOTICE). This is not an OSI-approved open-source license.

Commercial use requires separate authorization from all applicable rights holders. Other parties' contributions and third-party dependencies retain the applicable rights and license terms; this repository does not claim exclusive ownership of the original upstream project or those materials. See the full [license text](LICENSE) for the governing terms.

### Experimental discovery v2 branch

This branch keeps the existing private workspace and adds a source-diversified discovery plan: Moroccan boards, mainstream job boards, worldwide remote boards and original employer career pages. Searches preserve language-specific role terms, use the existing bounded free search quota, and prioritize both selected markets. Index results remain review leads until publication, eligibility and availability evidence supports them.

In **Settings → Source permissions**, record actual provider authorization for each supported direct connector and test its connection. Direct access is disabled by default; revoking access stops future requests. A setting does not grant access to a platform. LinkedIn, Bayt and supported JobSpy adapters use a fixed direct HTTP transport; Emploi.ma, Stagiaires.ma and ReKrute have permission-gated structured-listing adapters. Indeed Morocco and Wellfound also have separate permission-gated public-page adapters that parse direct structured JobPosting details. Wellfound uses its public [Morocco software-engineering role page](https://wellfound.com/role/l/software-engineer/morocco) or remote role page, then applies the normal eligibility filters. Indeed's upstream JobSpy mobile-client transport is not used; the separate adapter uses JobSpy data models and public HTML only. Wellfound is not an upstream JobSpy source. These adapters require written authorization for the exact role/search and detail pages, and have not been confirmed live; the original indexed, native-alert and manual routes remain independent. A 429/403 or unexpected page fails closed and records a cooldown, including the next permitted connection-test time. No stealth, impersonation or anti-bot circumvention is used. A failed test does not mean the source is operational.

Full-time searches can include all seniorities; the existing junior-only option is still available. The experimental branch should be tested in a distinct local workspace or against a private backup before replacing a running installation.

An optional **Native job alerts** source reads only already-synced, explicitly identified job-alert excerpts belonging to the currently connected Gmail account. It never fetches a job-board page, sends email or assumes the alert is a fresh open posting. Activate it manually and keep Gmail sync enabled if desired. The local equal-credit indexed-search benchmark in Discovery compares broad and targeted retrieval without saving jobs.

To test the experimental branch without changing the installed service or database, create a separate Git worktree and run its isolated preview:

```bash
git fetch origin
git worktree add ../jobAgent-discovery-v2 origin/discovery-v2
cd ../jobAgent-discovery-v2
./scripts/discovery-preview
```

Open http://127.0.0.2:8001. The preview uses a new private workspace, separate browser host, and no systemd installation. Import a profile and configure a free API key if you want to test the live indexed-search benchmark. OAuth connection flows belong to the normal installation rather than this preview.
