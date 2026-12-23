# JobAgent

**A local-first internship discovery and career assistant.**

JobAgent helps students and early-career developers find internships, understand how their experience matches a job description, prepare application materials, and stay organized throughout recruitment. Use one dashboard to review opportunities and prepare materials, then submit applications yourself.

## Features

| Feature | Description |
| --- | --- |
| Internship discovery | Search supported public employer job feeds and the Jooble API using configurable keywords and locations. |
| Opportunity analysis | Compare qualifications and responsibilities with your verified skills, education, projects and experience. |
| Candidate profile | Maintain a structured, reviewable profile with French and English wording. |
| CV Studio | Prepare and export tailored CVs, motivation letters and application email drafts. |
| Application tracker | Organize applications, statuses and follow-ups. |
| Gmail integration | Review recruitment-related messages and possible interview information. |
| Google Calendar | View interviews and prepare calendar events for confirmation. |
| Discord | Receive private opportunity notifications, reminders and workflow updates. |
| Scheduled workflows | Run discovery, analysis and synchronization in the background while the local service is running. |

JobAgent keeps the applicant in control. You submit applications and send recruitment emails yourself.

## Technology stack

- **Frontend** — React, TypeScript, Vite
- **Backend** — Python 3.12, FastAPI
- **Database** — SQLite with Alembic migrations
- **Optional CV selection** — signed-in Codex CLI, local Ollama or templates alone, with local PDF rendering
- **Integrations** — Documented public recruitment APIs, Jooble, Gmail API, Google Calendar API and Discord Bot API
- **Deployment** — Fedora/Linux user service with systemd

Matching uses structured candidate evidence and deterministic rules. Only an explicit **Tailor CV with Codex** request sends verified evidence and job text to OpenAI.

## Getting started

For a step-by-step local installation, profile setup and optional account connections, see [LOCAL_SETUP.md](LOCAL_SETUP.md).

### 1. Prerequisites

The production service was developed for Fedora Linux. Other operating systems may require changes to the setup and service scripts.

Install Git, Node.js 24 with npm, uv and a modern web browser.

```bash
git --version
node --version
npm --version
uv --version
uv python install 3.12
```

### 2. Clone the repository

```bash
git clone https://github.com/nachat-ayoub/jobAgent.git
cd jobAgent
```

If your GitHub SSH access is configured, you can clone with `git@github.com:nachat-ayoub/jobAgent.git`.

### 3. Set up and start JobAgent

From the repository root:

```bash
./jobagent setup
./jobagent start
./jobagent status
```

Setup installs locked dependencies, builds the frontend, prepares the local workspace and installs the user service. The production dashboard and API share the same local address. [Open the dashboard at 127.0.0.1:8000](http://127.0.0.1:8000/)

### 4. Choose a CV provider

Open **Settings → CV generation** to choose template only (recommended for routine drafts), local Ollama or opt-in Codex CLI. See [provider setup, privacy, usage limits and local LaTeX](CODEX_CV.md). **Prepare draft** works without any model. **Tailor CV with Codex** uses your ChatGPT allowance to choose verified facts for a saved opportunity. Review the selection and PDF before use.

## First-time configuration

### 1. Create your candidate profile

Open **My profile**. To unlock it, read the access key locally from `data/profile.key` or from the configured workspace directory. Add your own:

- Contact information and professional summary
- Education and professional experiences
- Programming languages, frameworks and technical skills
- Projects, technologies and your individual contributions
- Languages, preferences and internship availability

Review imported facts before approving them. For team projects, identify your personal work and the functionality built by the team. Mark coursework and AI-assisted development accurately. Use **Localization** to review and approve the French and English wording used in application documents. [Guided JSON profile import and source CVs](USER_GUIDE.md#professional-profile) · [Localization review](USER_GUIDE.md#review-proposed-french-and-english-wording)

### 2. Set up internship discovery

Open **Internship discovery → Configure search**. Adapt this example for a software development internship in Morocco.

| Setting | Example |
| --- | --- |
| Keywords, one per line | `Stage PFE informatique`, `Stage développeur backend`, `Software Engineer Intern` |
| Locations | Morocco |
| Contract | Internship |
| Maximum publication age | 30 days |
| Duration | 0 for any duration |
| Required skill | Leave empty for broader discovery |
| Match limit per query and source | 20 |

Choose supported sources, then select **Search now** or save the configuration for scheduled searches. A second saved search with `Stage` and `Internship` can help cover employer feeds. Supported feeds include selected SmartRecruiters, Greenhouse and Lever employer boards, Jobicy worldwide remote jobs and the optional attributed Remotive remote software feed. See the [live discovery verification](DISCOVERY_VERIFICATION.md). [Current source coverage](USER_GUIDE.md#internship-discovery)

#### Jooble (optional)

Request your own authorized API key. With JobAgent stopped, use `./jobagent jooble-install` to enter the key at the hidden prompt. Then start JobAgent and use **Jooble Morocco — official REST API → Test Jooble connection**.

Keep Jooble in a separate saved search to manage request consumption. The dashboard shows usage, limits and cooldowns. Searches can resume from their saved positions. [Jooble](https://ma.jooble.org/api/about) · [Jooble setup and request limits](USER_GUIDE.md#jooble-morocco)

#### LinkedIn, Indeed and other sources

Configure native job alerts on LinkedIn or Indeed, review the original listing, then use **Import a job URL** or the available manual import form. Respect provider access restrictions and request limits. [Supported access methods](USER_GUIDE.md#other-boards-and-manual-import)

### 3. Analyze an internship

Open an opportunity in **Internship discovery** and select **Analyze job**. The analysis shows responsibilities, required and preferred qualifications, matching skills, transferable experience, relevant projects, evidence gaps and eligibility. It can also suggest CV content, letter talking points and interview preparation.

Treat the score as a comparison with verified evidence. **Insufficient evidence** means more information is needed. **Needs refresh** means the previous analysis should be updated. [How opportunity matching works](USER_GUIDE.md#phase-4-matching)

### 4. Review and apply

1. Check the original listing and confirm it is still open.
2. Review the recommended evidence and adjust your CV or prepare a draft in **CV Studio**.
3. Review the claims, document language and contact details.
4. Export the documents or prepare your own.
5. Apply manually on the employer’s authorized application page.
6. Track your progress in **Applications**.

See the [CV Studio](USER_GUIDE.md#phase-5-cv-studio) and [application tracking](USER_GUIDE.md#phase-6-application-tracking) sections of the user guide.

## Optional integrations

These integrations use your own accounts and credentials. Internship discovery and matching work independently of Gmail, Calendar and Discord.

### Gmail

1. In Google Cloud, enable the Gmail API, configure OAuth consent and add your account as a test user if needed.
2. Create a **Desktop app** OAuth client and download its JSON.
3. From the repository root, install the credentials into the private workspace. Replace the example filename and use your configured workspace directory if it differs from `data`.

   ```bash
   install -d -m 700 data/gmail
   install -m 600 "$HOME/Downloads/YOUR-GMAIL-CLIENT.json" data/gmail/client.json
   ```

4. Unlock **My profile**, open **Settings → Gmail**, select **Connect read access** and complete authorization.
5. Open **Inbox** and synchronize.

Review message classifications and consult original messages when confirming interview times or requirements. [Gmail setup and recruiter communication](USER_GUIDE.md#gmail-setup-and-recruiter-communication)

### Google Calendar

In Google Cloud, enable the Google Calendar API and create a **Desktop app** OAuth client. Add your account as a test user if needed. Install the downloaded JSON into the private workspace.

```bash
install -d -m 700 data/calendar
install -m 600 "$HOME/Downloads/YOUR-CALENDAR-CLIENT.json" data/calendar/client.json
```

Open **Settings → Google Calendar**, connect your account and select an owned calendar. Set your timezone and review interview plans under **Interviews**. Confirm events explicitly before publishing. Events created outside JobAgent appear as read-only agenda entries. [Calendar setup and confirmation workflow](USER_GUIDE.md#google-calendar-setup)

### Discord (optional)

1. Create a private Discord server **you own**, then create an application at the [Discord Developer Portal](https://discord.com/developers/applications). Under **Bot**, generate/reset its bot token.
2. Under **Installation**, choose Guild Install with the `bot` and `applications.commands` scopes. Invite the bot to your private server; no Administrator permission or privileged intents are required. Leave the Interactions Endpoint URL blank.
3. Enable Developer Mode in Discord (**User Settings → Advanced**), right-click your own user and server icons and copy the two IDs. Keep the bot token private. Install it on your local machine:

   ```bash
   install -d -m 700 "$HOME/.local/share/jobagent/private/discord"
   (umask 077; read -rsp "Discord bot token: " token; printf '\n'; printf '%s\n' "$token" > "$HOME/.local/share/jobagent/private/discord/token")
   chmod 600 "$HOME/.local/share/jobagent/private/discord/token"
   ```

   Use your configured private workspace path if different (see [local setup](LOCAL_SETUP.md#discord)).
4. Unlock **My profile**, open **Settings → Discord bot**, enter your user and server IDs, save with the bot disabled, and select **Send test notification**. Allow direct messages from members of your private server if needed.
5. Choose notification categories and enable the bot. JobAgent registers DM-only slash commands using an outbound connection; no public port is needed.

| Command | Purpose |
| --- | --- |
| `/status` | View service status and workload |
| `/jobs` | Review recent opportunities |
| `/applications` | Review application progress |
| `/interviews` | Access the interview agenda |
| `/help` | List bot commands |

Only the configured server owner receives direct messages and may invoke commands in their bot DM. Dashboard links remain local. [Discord setup and delivery behavior](USER_GUIDE.md#discord-bot-setup). The older Telegram integration is retired; upgrading preserves its historical records but disables sending.

## Schedule automatic discovery

Open **AI Agent** and review **Automation settings**. These settings are a starting point.

| Setting | Value |
| --- | --- |
| Execution mode | Assisted |
| Minimum match score | 50–60 |
| Maximum publication age | 30 days |
| Opportunities per analysis run | 10 |
| Discovery interval | 360 minutes |
| Opportunity analysis | 60 minutes |
| Gmail synchronization | 30 minutes, if connected |
| Calendar synchronization | 60 minutes, if connected |
| Interview reminders | 30 minutes |
| Discord notifications | 15 minutes, if connected |

Choose saved searches, set your timezone, save, then select **Start agent**. **Idle** is normal between scheduled tasks. For **Partial** or **Paused** discovery, expand **Search history** to check quota, cooldown or pagination. The computer must be awake and the backend running for scheduled work. [Scheduling and manual tracking](USER_GUIDE.md#autonomous-discovery-and-manual-tracking)

## Service management

Run commands from the repository root with `./jobagent`. The previous `./scripts/jobagent` entry point remains supported.

| Command | Action |
| --- | --- |
| `./jobagent setup` | Install dependencies and configure the service |
| `./jobagent start` | Start JobAgent |
| `./jobagent stop` | Stop JobAgent |
| `./jobagent restart` | Restart JobAgent |
| `./jobagent status` | Inspect service status |
| `./jobagent logs` | Inspect service logs |
| `./jobagent resources` | Inspect resource consumption |
| `./jobagent enable` | Enable startup for the user’s systemd session |
| `./jobagent disable` | Disable automatic startup |

### Updating and backups

Stop the service and create a private backup before updating. If your current checkout predates the root launcher, use `./scripts/jobagent` for the commands before pulling the update.

```bash
./jobagent stop
./jobagent backup create
git pull --ff-only
./jobagent update
./jobagent start
./jobagent status
```

Use `./jobagent backup list` to list snapshots and `./jobagent backup validate BACKUP_NAME` to verify a snapshot. A restore replaces workspace data. [Backup and restore instructions](USER_GUIDE.md#private-backups-and-restore)

### Development

```bash
./jobagent stop
./scripts/dev
```

Open the address printed by the development server, normally [localhost:5173](http://localhost:5173/). Run `./scripts/check` from the repository root. [Development setup](USER_GUIDE.md#development-startup) · [Architecture](ARCHITECTURE.md)

## Privacy and security

- Keep the dashboard on loopback and keep the workspace under your control.
- Keep API keys, OAuth client files, authorization tokens and bot tokens private.
- Keep candidate profiles, private CVs, databases, recruiter messages, application packages and backups out of Git.
- Discovery, Google and Discord integrations communicate with their external providers. Check terms and respect request limits.
- Review AI-assisted suggestions before using them.

See the [security audit](SECURITY_AUDIT.md) for setup and review details.

## Limitations

- Job feeds cover selected employers and platforms. Listings may omit publication dates, complete descriptions or current availability.
- Cross-source duplicates can require manual review.
- Matching depends on verified profile details and the original job description.
- Review all model selections. The profile records qualifications you verify.
- Google, Discord and Jooble require separate accounts or credentials and may enforce limits.
- Fedora is the primary tested deployment environment. Background workflows require a running local service.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Dashboard cannot connect | Run `./jobagent status` and inspect service logs. |
| Port 5173 is already in use | Stop the other development server or use the production dashboard on port 8000. |
| Discovery is partial or paused | Expand **Search history** and check cooldown, pagination and quota information. |
| No new opportunities | Check provider coverage, dates, keywords, filters and previously stored listings. |
| Matching evidence is missing | Review your profile and the original description, then rerun analysis. |
| Gmail or Calendar cannot connect | Check API enablement, Desktop OAuth credentials, consent and test-user settings. |
| Discord notifications are missing | Check the user/server IDs, private token, server ownership, DM permissions and notification categories. |
| Codex unavailable | Check [CLI version, dedicated ChatGPT login and usage](CODEX_CV.md). |

## Contributing

Issues and improvements are welcome. Include the operating system, reproduction steps and sanitized error messages. Keep real credentials, profile data and recruitment communications private. The [user guide](USER_GUIDE.md), [roadmap](ROADMAP.md) and [recruitment evaluation](RECRUITMENT_EVALUATION.md) cover the implementation and verification in more detail.

## License

See the repository’s license file if one is provided. Public visibility alone does not grant permission to redistribute or modify the software.
