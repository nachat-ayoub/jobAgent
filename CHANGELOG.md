# Changelog

## 0.3.10 — 2026-12-24

- Replace the sidebar’s local workspace badge with the installed JobAgent version, update availability and a dedicated updater page. A bounded authenticated check detects updates without installing anything automatically.

## 0.3.9 — 2026-12-24

- Rank viable internships and jobs using a local fit estimate that credits direct and transferable evidence, with separate confidence and eligibility. Provisional results are never used for strict high-match alerts. Include incomplete and eligibility-review listings in automatic and bulk analysis without model requests; stale scores stay hidden.
- Default to highest fit score, show minimum fit and strict/estimate filters prominently, and reanalyze after owner-reviewed posting enrichment. Website and Discord show the same fit estimate and coverage.

## 0.3.8 — 2026-12-24

- Simplify Discord opportunity embeds with clickable approved posting titles, compact location and compatibility fields, native publication timestamps, status colors, and detailed evidence on demand. Rate-limit notices use amber and show retry status. Save and Dismiss refresh the original notification after a verified local decision.
- Rename Shortlist to Save throughout the website and Discord labels; existing state, filters and persisted jobs remain unchanged.

## 0.3.7 — 2026-12-24

- Allow external top-level document links to the public dashboard shell, including Discord job review links. Cross-site API calls, writes, assets and iframes remain blocked; profile authorization is unchanged.

## 0.3.6 — 2026-12-24

- Native Discord notification embeds distinguish incomplete leads, verified matches, source errors and reminders. Owner-only Details, Shortlist and Dismiss buttons recheck current private DM ownership and delivery state; posting and local review links are separated. Slash commands remain read-only. No notification history is replayed.
- Search result toasts now focus and expand the latest search history report even when already on Discovery. Soft shadows no longer clip into a rectangular block.
- Discovery logs expand across the full workspace with filters, severity, local timestamps, metrics, pagination, exact diagnostics and copy controls; underlying storage limits and discovery behavior are unchanged.

## 0.3.5 — 2026-12-24

- Settings → Updates checks the public GitHub origin and installs an explicitly confirmed fast-forward revision through a detached systemd user job, with validated backup, dependency rebuild, restart and health check. The footer version opens Updates. Local changes, active work and unsupported installations are blocked. No automatic update or database migration is required.

## 0.3.4 — 2026-12-24

- Opportunity avatars show recognizable source favicons from Google’s favicon endpoint using only fixed public domain names and no referrer; missing icons use redesigned, opaque company initials. No favicon files are bundled or saved.
- Match column and recent opportunities use a readable numeric score and compact comparison meter, with a neutral explanation for unscored, pending and stale listings.

## 0.3.3 — 2026-12-24

- Restore a vivid, fixed-color favicon using the original transparent J/checkmark: white J, fine dark outline, blue-to-violet checkmark. Dashboard themes and wordmark remain unchanged.

## 0.3.2 — 2026-12-24

- Configure Tavily and Jooble API keys and the Discord bot token directly in the unlocked dashboard. Masked input, private local storage, explicit replace/remove, no automatic test or quota reset. Existing Google OAuth client uploads remain available.
- Discovery source cards link directly to key setup. No database migration.

## 0.3.1 — 2026-12-23

- Codex CLI settings now distinguish the installed executable, latest stable release and CV-compatible version. With explicit confirmation, update the existing verified user-owned npm global package in place; otherwise use copyable official terminal update instructions. No second installation is created for an update. Node 16+ is sufficient for the current Codex npm package; JobAgent's Node 24 build prerequisite is separate.
- Retain the existing private ChatGPT login context and exact version check for CV inference. Updating to a newer unvalidated CLI will temporarily disable Codex-assisted CV generation.
- No database migration.

## 0.3.0 — 2026-12-23

### Improved
- Choose any verified installed local Ollama text-generation model. Curated Qwen downloads remain optional; cloud models and known non-text models are excluded.
- Codex setup always explains supported CLI update eligibility, provides a confirmed isolated install action, and shows copyable Node/npm and service PATH recovery steps.
- CV Studio guides target choice, generation method, fact review, saved PDF preview and export. Discovery details link directly to a preselected tailored CV.
- Gmail and Calendar guided setup accepts a local Desktop OAuth JSON, validates and stores it privately without overwriting existing credentials, and keeps Google authorization explicit.
- Settings and opportunity in-page navigation highlight the current section during scrolling, including mobile and direct fragment links.
- AI Agent explains blocked actions and recovers invalid task choices; Applications clarifies page-scoped counts and filter recovery.

No new database migration is required. No model, external account or CLI was used during verification.

## 0.2.2 — 2026-12-23

- Manual discovery now analyzes complete, eligible opportunities automatically using deterministic local matching. A bulk Analyze all pending action covers every saved-results page. Current listings link to their analysis. Scheduled discovery retains its existing separate analysis policy.
- Restored the original transparent JobAgent favicon shape in fixed, theme-independent neutral gray.
- No new database migration or external API usage is required.

## 0.2.1 — 2026-12-23

- Preserve current job analysis when repeated discovery returns unchanged eligibility evidence. Explicitly stale analyses now refresh when Analyze is selected. Meaningful eligibility changes still require reanalysis.
- No new database migration or account configuration is required.

## 0.2.0 — 2026-12-23

A substantial local career-workspace release focused on broader discovery, practical setup, trustworthy evidence and resource-conscious operation.

### Added
- Optional Tavily web discovery with direct-listing filtering, explicit free-tier budgets, private key setup and source diagnostics.
- Seven bilingual quick-start templates for internship and junior full-time searches in Morocco and worldwide remote.
- Separate opt-in eligibility review for uncertain internship duration and worldwide remote listings.
- Detailed source quality reports, including new yield, repeated results, rejection reasons and deferred queries.
- Owner-only Discord direct-message alerts and slash commands, replacing live Telegram integration.
- A Settings switch controlling automatic systemd user-service startup at login.
- Selective live workflow toasts and targeted dashboard updates through the existing WebSocket.
- Guided Ollama/Qwen setup with explicit model downloads, measured progress and persistent selection.
- Guided Codex CLI setup with confirmed isolated compatible installation, version checks and local sign-in instructions.
- Public-facing contributor and security guidance, issue templates, and PolyForm Noncommercial 1.0.0 with attribution notices.

### Improved
- Lazy-loaded workspace routes reduce the overview's initial JavaScript and unnecessary background polling.
- Indexed URL deduplication, batched fixed-feed records, and consolidated dashboard statistics reduce repetitive SQLite work.
- Repeated model setup status views reuse bounded display-only caches while actual installation, model selection and authentication checks remain fresh.
- Bare numeric and slugged Stagiaires.ma links are recognized as the same individual opportunity.

### Upgrade and safeguards
- Database migrations preserve jobs, search history and verified profile data. Telegram history remains intact, but Telegram sending is retired; connect Discord explicitly if desired.
- [Back up before updating](LOCAL_SETUP.md). Backups and local credentials remain private outside Git.
- No models or paid integrations are downloaded or used automatically. Submission and recruitment email remain under your control.
