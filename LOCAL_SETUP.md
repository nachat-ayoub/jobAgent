# JobAgent local setup

This guide is for an Ubuntu 24.04 LTS x86-64 desktop with modest RAM. JobAgent is a single-user, local-first application; no hosted server, Docker, paid API account or local AI model is required for its basic workflow. The original service was developed for Fedora; Ubuntu package names below are guidance, not a claim that setup has been tested on your specific laptop. If a command fails, stop at that step and record its error instead of reinstalling everything.

## 1. Check and install prerequisites

Open a terminal as your ordinary user. Only the OS package installation uses sudo. Check available disk space first; npm, Python dependencies and optional models/PDF tools consume additional disk space.

```bash
df -h "$HOME"
free -h
sudo apt update
sudo apt install git curl ca-certificates python3.12 poppler-utils util-linux
```

Install uv from the [official installation instructions](https://docs.astral.sh/uv/getting-started/installation/) if it is not available yet. Reopen the terminal or put `$HOME/.local/bin` on PATH, then install the required Python version:

```bash
uv python install 3.12
uv --version
uv python find 3.12
```

Use [Node.js 24 LTS](https://nodejs.org/en/download) with npm (for example, follow Node's official nvm instructions, then use `nvm install 24` and `nvm use 24`). Do not use an older Ubuntu-packaged Node version for this project.

```bash
git --version
node --version
npm --version
systemctl --user show-environment >/dev/null && echo "User service available"
command -v pdftotext prlimit
```

For the **optional LaTeX ATS template**, install the small package set rather than all of TeX Live. The bundled Engineering Resumes templates use Typst and do not require this optional TeX installation.

```bash
sudo apt install --no-install-recommends texlive-latex-base texlive-latex-recommended lmodern
command -v pdflatex
kpsewhich geometry.sty
kpsewhich lmodern.sty
kpsewhich glyphtounicode.tex
```

Each kpsewhich command should print a path. If not, use the bundled template until the TeX installation is corrected.

## 2. Clone your fork

```bash
mkdir -p "$HOME/projects"
cd "$HOME/projects"
git clone https://github.com/nachat-ayoub/jobAgent.git
cd jobAgent
git switch main
git remote -v
```

Use your own verified GitHub commit identity if you later develop the code. Copy the private noreply address from GitHub **Settings → Emails**, never your account password or personal access token into the repository.

```bash
git config --local user.name "YOUR_GIT_AUTHOR_NAME"
# Replace the placeholder with the GitHub-provided noreply address.
git config --local user.email 'YOUR_GITHUB_NOREPLY_ADDRESS'
```

## 3. Configure a private workspace

The database, profile, generated CVs, notes, local logs and integration credentials belong outside the public repository. Create a single private working directory. Keep the project's ignored `.env` owner-only; the launchers treat this as trusted shell configuration, so do not paste untrusted content into it.

```bash
umask 077
install -d -m 700 "$HOME/.local/share/jobagent/private"
# For a first-time installation only; do not overwrite an existing .env.
test -f .env || cp .env.example .env
chmod 600 .env
```

Open `.env` in your editor and uncomment/add these lines, using your own absolute workspace path:

```bash
JOBAGENT_DATA_DIR="$HOME/.local/share/jobagent/private"
JOBAGENT_DISCOVERY_LOG_MB=50
```

Start with template-only CV generation in the dashboard. No account or AI configuration is needed to discover jobs, compute match scores or create the bundled PDF template.

Before committing any future code, use `git status --short` and `git check-ignore .env`. Never copy this workspace, actual profile files, PDF documents, authentication tokens or keys into the code checkout.

## 4. Build, start and open the application

```bash
./jobagent setup
./jobagent start
./jobagent status
curl -fsS http://127.0.0.1:8000/api/health
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your local browser. The production service serves the compiled React frontend and FastAPI API together. You do not need to run Vite, npm dev, Docker or a second backend.

The setup installs locked dependencies, builds the frontend, migrates the database and installs a user-level systemd service. If your desktop does not provide a user systemd session, use the normal error output to investigate rather than running a service with sudo. All normal operation is local and loopback-only; do not expose the dashboard to the network.

Useful commands (from the repository root; `./scripts/jobagent` remains supported):

| Command | Purpose |
|---|---|
| `./jobagent start` | Run the background service |
| `./jobagent stop` | Stop jobs, model requests and scheduler |
| `./jobagent restart` | Reload configuration |
| `./jobagent status` | Show service state |
| `./jobagent resources` | Check service CPU / memory |
| `./jobagent logs` | Check service diagnostics |
| `./jobagent enable` | Start automatically at user login |
| `./jobagent disable` | Disable automatic startup (does not stop current service) |

Closing the web tab does not stop the local service. Sleep, logout or power-off may stop work. Automatic startup is not automatic application submission; applications remain owner-reviewed and manually submitted.

## 5. Add your own profile

1. Open **My profile**. Unlock it using the access key created on this computer:
   ```bash
   cat "$HOME/.local/share/jobagent/private/profile.key"
   ```
   Paste it only into the local dashboard, never into Git, chat or screenshots.
2. Enter contact details, education, skills, languages, experience, availability and project details. Specify your **individual contribution** to each team project. Use verified facts only.
3. For a faster import, go to **My profile → Import & review → Import a JSON profile**. Copy the provided prompt into ChatGPT with your master CV, answer the missing-information questions, and download the confirmed PROFILE.json outside the repository. Upload it to preview ready facts, then confirm them in one step. You can also import your existing CV as PDF. No AI call is made by JobAgent for JSON import.
4. Review the proposals and correct inaccurate dates, skill levels and role ownership. Add approved English and French wording. GPA or education details that do not apply should remain unset rather than invented.
5. Review the verified profile and lock it when done. See [profile import instructions](USER_GUIDE.md#professional-profile) for details.

## 6. Configure discovery

Open **Internship discovery → Configure search**. Start with a small number of keywords, for example, `Backend Developer Intern`, `Software Engineer Intern`, `Stage PFE informatique`. Set desired locations (e.g. Morocco and Worldwide remote). Create a separate saved configuration for **Junior full-time** with appropriate role keywords. Choose a date window such as seven days and optionally a four-month minimum internship duration. Decide whether to include unknown durations; an incomplete listing needs manual review.

Select reliable sources. The free Jobicy source covers worldwide remote engineering roles. Remotive adds a delayed, attributed remote software feed with explicit candidate locations and a six-hour cooldown. Use **Worldwide remote** rather than generic Remote when worldwide eligibility is essential. Employer feeds cover their specified employers only. Jooble requires an authorized regional key; unapproved LinkedIn, Indeed and Wellfound scraping is not enabled. Import a listing manually or use native alerts where required.

Click **Search now**, review per-source results and inspect **Discovery logs**. Each source can be active, paused or disabled. The detailed logs rotate at a combined 50 MB by default. Confirm the real employer link, availability and eligibility; generic remote does not necessarily mean worldwide remote. Manual searches automatically analyze complete, eligible listings locally; use **Analyze all pending** to assess existing or outdated eligible listings across all pages, and a minimum current match filter if desired. Incomplete or provisional listings need evidence review. A match score is an estimate, never a verified employer or ATS score.

When the manual test succeeds, save the search and enable its schedule in **AI Agent**. Begin with a few searches per day. Scheduling works while the user service runs; deterministic search and analysis do not consume AI credits.

## 7. Choose a CV generation mode

In **Settings → CV generation**:

- **Template only**: free and deterministic. Best starting point for an older laptop and bulk discovery.
- **Ollama**: ranks the deterministic verified shortlist locally, using your CPU/RAM; no need to run it for every CV. Install Ollama from its [official Linux instructions](https://docs.ollama.com/linux); start with `ollama pull qwen3:0.6b`. Try `qwen3:1.7b` only after freeing sufficient RAM and confirming performance. For other installed models use **Settings → Local models → Installed local model** and select the model. You can still use `JOBAGENT_OLLAMA_MODEL` in the ignored .env as the fallback until a model is explicitly selected. Avoid downloading large models unnecessarily.
- **Codex CLI**: local CLI, remote inference through your signed-in ChatGPT account. Follow [CODEX_CV.md](CODEX_CV.md) for updating your actual Codex CLI, the currently validated CV-compatible version, separate private no-API-key login and configurable daily cap. The current recommended model is GPT-6.1 Terra with low reasoning and Standard speed. Codex calls consume your plan usage, and eligible paid credits may be used if enabled. Do not use a real profile until you have reviewed what data leaves the machine.

From a saved job open **CV Studio**, select language and template, use **Prepare draft** or explicitly tailor with the selected provider, review the verified evidence, save the PDF, and inspect it. Model quality has not been benchmarked for your physical laptop or signed-in account. To use the LaTeX ATS template, first install the TeX dependencies above. No job listing or candidate text can authorize submitting an application.

## 8. Optional accounts

None are required for first use. Set these up only after local discovery and document generation work, and use your own accounts and credentials.

### Tavily web search (optional)

Create a free account and API key at [Tavily](https://app.tavily.com/), with no paid overage enabled. Unlock My profile, open **Settings → Discovery APIs → Tavily API key**, paste the key and confirm the free-tier conditions, then click **Save Tavily API key**. Open **Discovery → Configure search**, enable **Tavily · Web search**, and optionally test the connection (one credit; no saved jobs). JobAgent uses basic search only, with at most 10 local credits per search, 30 per day by default and a maximum of 1,000 per UTC month. Adjust down via ignored .env if using your key elsewhere. The private credential and atomic credit ledger are not included in DB snapshots. See the [Tavily guide](USER_GUIDE.md#tavily-web-search-optional) for coverage and review of incomplete listings.

### Jooble Morocco

Obtain your own API key under the [official API portal](https://ma.jooble.org/api/about), and check that your grant covers the planned local scheduled use. Unlock My profile, open **Settings → Discovery APIs → Jooble Morocco API key**, paste the key, confirm your grant, and save. In Discovery, select **Test Jooble connection**, then enable it in a saved preset. The default local request budget is 60/day. Never copy the key into chat, source code or command arguments.

To replace or remove a credential, use the same Settings panel. Finish active searches and connection tests first. The old terminal installers remain optional offline fallbacks. No restart is needed for dashboard changes.

### Gmail (read-only)

Unlock My profile and open **Settings → Communications**. Follow the in-page Google Cloud links: create or select a project, enable Gmail API, configure OAuth consent and test users, and create a **Desktop app** OAuth client. Choose the downloaded JSON and click **Save client JSON**. JobAgent validates and saves it privately without connecting your account. Then click **Connect read access** and complete Google authorization. JobAgent reads recruitment messages and prepares local drafts; it does not send them for you. The setup panel has a copyable terminal fallback for advanced installations; existing credentials are not overwritten.

### Google Calendar

Open **Settings → Calendar** and follow the same guided OAuth setup for the Google Calendar API. Choose its downloaded Desktop app JSON, click **Save client JSON**, then **Connect Calendar**. Select a calendar you own and set your timezone. Review and confirm any calendar writes. Both integrations keep the JSON private and outside the repository.

### Discord

1. Create a private Discord server you own. In the [Discord Developer Portal](https://discord.com/developers/applications), create an application and its bot.
2. Under **Installation**, add the `bot` and `applications.commands` scopes for Guild Install. Invite it to your own server using the installation link. No Administrator permissions, message-content intent or public webhook URL are needed.
3. Under **Bot**, generate/reset the token. In JobAgent open **Settings → Notifications**, paste the token into the password field, confirm and save it privately. Do not paste it into a chat, URL, repository or log.
4. Enable **Developer Mode** under Discord **User Settings → Advanced**. Copy your user ID and server ID by right-clicking their icons. These are numeric strings, not your display name.
5. Unlock My profile in JobAgent. In **Settings → Notifications**, enter the two IDs, save while disabled, then send a test notification. Check your private direct messages (allow DMs from server members). If the test passes, choose categories, enable the bot and save.
6. Open a direct message with the bot and type `/jobs`, `/status`, `/applications`, `/interviews` or `/help`. Slash-command replies are private and read-only. Notification cards include native embeds and owner-only Details, Save and Dismiss buttons for local opportunity decisions; they never submit an application. Your laptop and running JobAgent service are required. No public server or interaction endpoint is needed. The private Discord server is only for authorization; you do not need to use its channels.

[Detailed Discord setup](README.md#discord-optional) · [Discord bot documentation](https://docs.discord.com/developers/bots/overview). A previous Telegram token is not reusable. The update leaves old Telegram records intact and retires Telegram delivery.

## Update from the dashboard

From v0.3.10, click the JobAgent version at the bottom of the sidebar to open **Updates**. The badge automatically checks for an available version while the authenticated dashboard is open. Click **Check for updates** if needed, then **Update JobAgent** and confirm the offered Git revision. On versions v0.3.5–v0.3.9, use **Settings → Updates**. JobAgent must run as its installed systemd user service from a clean main branch with a public GitHub JobAgent origin. Node.js 24+, npm and uv must be available; the updater also checks standard nvm locations. If it reports that your own checkout directory is writable by group or other users, run `chmod go-w .` from the checkout root and refresh status; do not change ownership blindly. The detached updater verifies the revision and fast-forward before stopping the service, makes a validated private backup, rebuilds, restarts, and checks health. The tab reconnects when ready. If rebuilding fails after advancing the checkout, it keeps the backup and does not force-reset or restore your private data. The dashboard displays the recovery command; run it from the terminal if needed. This updates JobAgent, not your Codex CLI, Ollama models or operating system.

## 9. Verify and maintain

- Search once, confirm no duplicate records on an identical mocked/controlled run, analyze a job, create a PDF and check that you can open it.
- Add a test application only to a fictional listing or a real listing you intend to track; no automated submission occurs.
- Check `./jobagent resources` and `free -h` before and after local inference. If CPU, swapping or temperatures become a problem, stop and return to Template only.
- Use **Discovery logs** or `./jobagent logs` to investigate failures. Do not share raw logs containing personal information.
- Before updating the program, stop it and create a private backup:
  ```bash
  ./jobagent stop
  ./jobagent backup create
  git pull --ff-only
  ./jobagent update
  ./jobagent start
  ./jobagent status
  ```
- Back up profile/integration keys separately in encrypted owner-only storage, or reconnect later. A backup is personal data and does not belong in Git.

For development tests, run `./scripts/check` after dependencies are installed. It exercises temporary workspaces rather than your real profile. See the [user guide](USER_GUIDE.md) for detailed screens and [architecture](ARCHITECTURE.md) for implementation details. Report the exact error, command and operating system if your local setup exposes an Ubuntu-specific issue; no compatibility change is assumed before one occurs.


### Offline acceptance check

For a repeatable, account-free smoke test, run `cd backend && .venv/bin/pytest -q tests/test_local_workflow.py` from the repository. The test uses an isolated temporary workspace and a fictional job provider response; it verifies profile access, duplicate handling, matching, template PDF generation, application tracking and persistence after restart. A development verification also booted the compiled dashboard with the production launcher and checked the health and protected profile endpoints. This does not verify live OAuth, an actual Ollama or Codex inference request, or the physical laptop's systemd and TeX installation.
