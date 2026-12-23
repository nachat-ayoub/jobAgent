# Choose a CV provider and render a local PDF

**Prepare draft** uses local rules. **Tailor CV with Codex** is an optional action for one saved opportunity. Discovery, scheduled matching, mailbox suggestions, profile review, saving and rendering never start a Codex generation. There is no batch action. Shortlist promising roles first, even if discovery finds 20–30 jobs per day.

## Choose a provider

Unlock the profile and open **Settings → CV generation → CV provider**. Selection saves immediately for the workspace in cv-provider.json. New workspaces default to Template only for routine preparation; existing saved preferences are preserved. Selecting Codex alone does not send any evidence. Reopen CV Studio after changing settings in another tab. Requests that name the wrong provider are refused.

| Choice | What happens on request |
| --- | --- |
| Codex CLI | **Tailor CV with Codex** sends bounded evidence to OpenAI using the dedicated ChatGPT login below. |
| Ollama | **Tailor CV with Ollama** uses the installed local model. No Codex allowance is used. |
| Template only | **Prepare draft** uses deterministic selection and the reviewed wording. No login, model or inference service is needed. |

There is no automatic fallback. **Prepare draft** works with every choice. Both assisted paths accept the same strict list of verified fact IDs, require manual review and support the same PDF templates.

### Optional local Ollama

Use a trusted local Ollama server at 127.0.0.1 port 11434. Disable cloud features in the server for local-only use. Open **Settings → Local models**. If the server is unavailable, the panel links to the [official Linux installation guide](https://docs.ollama.com/linux) and offers copyable install/start commands for you to review and run yourself. JobAgent never executes a software installer, requests administrator permission, or downloads a model automatically.

When Ollama connects, the panel lists installed models. Choose **Download model** and confirm an optional download for `qwen3:0.6b` (about 523 MB, recommended on memory-constrained laptops) or `qwen3:1.7b` (about 1.4 GB, optional and slower with more CPU/RAM use), based on the [official Qwen3 tags](https://ollama.com/library/qwen3/tags). JobAgent sends only the selected tag to Ollama's fixed loopback pull API and shows measured progress across reported layer digests (or the current layer if digests are unavailable), remaining known bytes and an estimated time left after enough transfer samples. New layers may be reported, so this is not a guaranteed whole-download percentage. Cancelling closes JobAgent's request; Ollama may retain partial files. Use the **Installed local model** selector to choose any installed local chat/text-generation model, including custom names. To add a different model, explicitly run `ollama pull <model>` yourself and choose **Refresh installed models**. Cloud models and known non-text models cannot be selected. Confirm **Use selected model** only after installation. This activates the Ollama provider and saves the exact selected model without a restart. Downloads alone do not change the active provider or run inference.

Existing environment settings (`JOBAGENT_OLLAMA_MODEL` or the older `JOBAGENT_MATCH_MODEL`) remain the fallback until you explicitly choose an installed local text-generation model in the UI. Switching to another CV provider preserves the saved Ollama model choice. Watch swapping and latency on the actual laptop; no model quality or hardware performance is assumed.

The local path ranks up to 12 relevant verified facts from the deterministic shortlist (not the full profile). It keeps other baseline facts even if the model omits them, so the owner can review and remove them manually. Its prompt requests direct evidence first. It uses shorter evidence excerpts, a 600-character description excerpt, one request at a time, 2,048 tokens of context, 128 prediction tokens, thinking disabled, immediate unload and a 35-second deadline. It contacts only the fixed loopback tags and chat endpoints. It rejects cloud-tagged names, remote model metadata, tool calls and invalid IDs. Trust the Ollama daemon and use genuinely local weights. A local request runs each time you click. If the model is unavailable or produces poor selections, explicitly choose manual preparation.

## Set up a separate CLI login

JobAgent supports the [OpenAI Codex CLI 0.179.0 release](https://github.com/openai/codex/releases/tag/rust-v0.179.0). The adapter checks this exact version because configuration and security switches can change. Keep your normal Codex installation and other projects independent.

### Easiest setup in the dashboard

1. Unlock **My profile**, then open **Settings → Codex CLI**. The card detects the installed CLI version, Node/npm and the dedicated local ChatGPT login. Status checks do not request model output, consume Codex allowance, inspect token contents or establish model entitlement.
2. If the supported CLI is missing, choose **Install Codex CLI** (or **Update JobAgent CLI to 0.179.0** when a different version is detected), and confirm the exact release. JobAgent needs Node 24 or later, npm on the service PATH, and at least 750 MiB free. It downloads the fixed official npm package with scripts disabled into an owner-only staging directory under `~/.local/jobagent-cli`, verifies `codex --version`, and publishes a complete versioned installation. Existing global and other local CLI installations are not overwritten. The progress indicator reports the stage and elapsed time; npm does not expose a reliable percentage or time remaining. The download has a three-minute deadline and failed staging directories are removed.
3. Open the **First-time terminal sign-in** disclosure, copy the generated command, and run it yourself in your terminal. Choose **Sign in with ChatGPT**, complete browser authorization, and return to the dashboard. Choose **Refresh status**. A successful login check is not a guarantee that a model or remaining usage is available. Never copy tokens into the app.
4. **Check for updates** only checks release metadata; it does not install anything. It explicitly queries the official npm registry's stable release metadata. A newer release is shown but is not installed until the JobAgent adapter has validated its security flags. When a supported version is installed or selected, the app does not silently replace it.
5. Once ready, select Codex CLI in **CV generation** if you want to use the optional assisted draft action. Installing and signing in do not start inference, generate CVs or change your provider choice.

### When the update button is disabled

The dashboard remains explicit about why: the service sees Node below 24, npm is missing, a custom CLI path is configured, the dedicated release directory already exists, or a setup operation is busy. The usable update is the exact validated release (0.179.0), not the newest registry release.

On Ubuntu or other Linux, first run `node --version`, `npm --version`, `command -v node` and `command -v npm` in your normal terminal. If you already use nvm, `nvm install 24` and `nvm use 24` choose the compatible runtime without replacing system Node. Otherwise use the [official Node.js download instructions](https://nodejs.org/en/download) or your existing version manager. No global npm installation or sudo is needed for JobAgent's dedicated update.

If the terminal sees Node 24+ but the Settings card sees Node 20 or no npm, follow the dashboard's **Fix Node/npm for JobAgent** steps. Copy the service PATH command to print an escaped line pointing to the actual terminal's Node and npm directories. Add that printed line to the project’s private `.env` (replace an older PATH override if present), which `scripts/production-run` sources before launching the backend. This changes only the runtime used by JobAgent. Finish any running searches or CV generation, run `./jobagent restart`, and refresh status. Then confirm the supported update. Do not replace or delete your normal Codex CLI installation.

The dedicated managed installer uses `~/.local/jobagent-cli/managed-0.179.0/node_modules/.bin/codex`. JobAgent detects that private path on refresh and restart when no custom binary override is set (the earlier documented dedicated path is also supported). A different explicit `JOBAGENT_CODEX_BIN` override remains under owner control; the installer leaves it untouched. If a custom path prevents detection, remove or update that override yourself and restart the service. If the managed directory already exists but is broken, investigate or repair it manually rather than replacing it blindly.

### Manual terminal setup (alternative)

Run these commands yourself outside any checkout, as your regular user with Node 24 and npm on PATH.

```bash
cd "$HOME"
umask 077
install -d -m 700 "$HOME/.jobagent-codex"
npm install --prefix "$HOME/.local/jobagent-cli" --no-audit --no-fund @openai/codex@0.179.0
cli="$HOME/.local/jobagent-cli/node_modules/.bin/codex"
"$cli" --version
(
  unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN
  export CODEX_HOME="$HOME/.jobagent-codex"
  "$cli" -c 'forced_login_method="chatgpt"' -c 'cli_auth_credentials_store="file"' login
  "$cli" login status
)
```

Choose **Sign in with ChatGPT** and verify the account in the browser. Expect `Logged in using ChatGPT`. The dedicated auth.json contains sensitive tokens and must be an owner-only regular file. Keep this directory private and free of project files, skills, hooks and custom configuration. Never copy tokens into the checkout, settings, chat or support reports. To disconnect, run `CODEX_HOME="$HOME/.jobagent-codex" "$cli" logout` in the same terminal. See [OpenAI authentication](https://developers.openai.com/codex/auth/).

In the project's ignored, owner-only .env, set the executable path. The launcher sources this as shell code, so only use trusted settings.

```bash
JOBAGENT_CODEX_BIN="$HOME/.local/jobagent-cli/node_modules/.bin/codex"
JOBAGENT_CODEX_MODEL=gpt-6.1-terra
JOBAGENT_CODEX_EFFORT=low
JOBAGENT_CODEX_DAILY_CAP=3
```

For this manual configuration, restart the existing JobAgent service. The service user needs Node 24 on PATH as well. If the user service cannot find Node, set JOBAGENT_CODEX_BIN to the absolute path of the matching installed native Codex executable. **Settings** shows the requested model, effort and cap. Connected checks the version and stored login locally, cached for up to a minute. It cannot establish entitlement, remaining credits or remote availability.

The initial choice is [GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) at low reasoning and Standard speed. Effort accepts low, medium or high if supported by the chosen model. Use an exact model ID available to your signed-in CLI. An unavailable model stops selection. There is no fallback model, API key mode or automatic purchase by JobAgent. The CLI performs remote inference using your ChatGPT account. Check [plan and usage terms](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) and account credit settings before use. The workspace cap is independent of billing and other projects. It cannot prevent use of already enabled paid credits.

## Review and render

1. Verify your profile entries, especially responsibilities, technologies, project ownership and localized wording. Select a saved internship in **CV Studio**, a language and a template.
2. Review what may leave the laptop. One request includes up to 120 characters of the job title, 1,400 of its description, the language and up to 32 verified skill, framework, programming, certification, experience or project records. For each record it sends the ID, category, up to 80 characters of title and up to 140 of responsibilities or technologies. Contact fields, unverified proposals, emails and CV files are excluded. **Free text can still identify you or others.** Use manual preparation for confidential material.
3. Click **Tailor CV with Codex** once. Review the suggested IDs as checked facts in **Edit CV content**. Remove irrelevant entries, add missing ones and adjust order within sections. Contact, summary, education and language choices remain local. The model selects evidence only. New prose, metrics, qualifications, markup and commands are never accepted from it.
4. Save the reviewed version and inspect the PDF. Nothing is submitted or sent. Existing application approval and manual submission steps still apply.

For **LaTeX · ATS single column**, install a local TeX distribution providing pdflatex, geometry, T1 fonts, Latin Modern and glyphtounicode, plus prlimit and pdftotext. Check with the following commands.

```bash
command -v pdflatex prlimit pdftotext
kpsewhich geometry.sty
kpsewhich lmodern.sty
kpsewhich glyphtounicode.tex
```

The fixed A4 template escapes text, disables shell escape, limits resources and extracts PDF text for validation. Intermediate TeX files are temporary. Unsupported characters, overflow or missing packages can block rendering. Review content and fonts or choose an existing Engineering Resumes template. No template guarantees an ATS result.

## Codex usage limits and failure handling

The cap accepts 1–99 attempted generations per UTC day per workspace. Zero disables Codex. Failed and interrupted attempts after reservation count. Only one selection runs at a time. The backend hashes the job ID, job and verified profile revision, language, template, prompt, evidence, model, effort, CLI version and schema. Identical requests reuse validated IDs after a local login check. The ignored workspace's codex/ directory stores the date ledger and hashed cache files with IDs only. Protect this directory along with the database. Changing workspace or removing the ledger resets this local counter.

The Codex adapter invokes [non-interactive exec](https://developers.openai.com/codex/noninteractive/) with ephemeral sessions, stdin, a strict JSON schema and a temporary working directory. The permission profile grants read access to that directory and disables tool networking. Shell, apps, plugins, hooks, web search and subagents are disabled. User config is ignored. The CLI itself is trusted software with access to its authentication and the OpenAI service. JobAgent makes one CLI invocation per generation and does not retry failures. The CLI may handle transport retries internally. Invalid, duplicate, extra or unknown IDs, malformed output, more than 16 IDs, over 4 KiB of response, or a 30-second timeout fail the request. JobAgent discards raw diagnostics. Check the login, model entitlement and usage before manually retrying. You can always use **Prepare draft**.

## Compare quality and usage with fictional data

The [free CV benchmark](CV_BENCHMARK.md) measures the actual template and local Ollama paths. The optimized template baseline passed all three fictional fixtures and is much lighter than local models. Ollama now ranks only that shortlist; it cannot add unrelated entries or silently omit baseline facts. Use template-only for everyday drafting. Live Codex remains opt-in.

Use an isolated workspace with one fictional candidate, reviewed English and French wording, an API testing project, a container deployment project and an unrelated skill. Save two synthetic jobs, one requesting Python API tests and one requesting Docker deployments. Add a misleading instruction to one posting. Keep the same template, language and evidence across comparisons.

- Establish the manual baseline. With an approved budget, compare [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) (`gpt-6-luna`), Terra (`gpt-6.1-terra`) and [Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) (`gpt-6.2-sol`) at low effort and Standard speed. Change the model and restart between runs. Use one job per model first. Stay within the cap and spread additional samples across days.
- Pause other Codex activity. Record **Settings → Usage** before and after each uncached request, waiting for updates. Note model, timestamp, displayed units, elapsed time, errors, selected facts and manual corrections. Mark delayed or indistinguishable usage unknown. Repeating an identical request checks caching and is excluded from the cost sample.
- Award 0 (fails), 1 (needs correction) or 2 (ready) for each of truthfulness and ownership, job relevance, truthful ATS terminology, clarity, and PDF compilation plus extracted reading order. Reject any unsupported claim regardless of total. Aim for 7–8/10 or better and compare measured usage per acceptable CV. No live quality score or usage savings have been established.

For a no-account integration check, run `cd backend && .venv/bin/pytest -q tests/test_codex.py` with the PDF tools installed. The tests use a fictional CLI executable, mocked loopback Ollama responses and real PDF extraction. The matching and recruitment benchmark scripts run offline baselines. The separate CV benchmark also supports explicitly selected, already-installed local Ollama models.
