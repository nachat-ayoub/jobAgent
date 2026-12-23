# Contributing to JobAgent

Thank you for helping improve JobAgent. This project focuses on a reliable, local-first job search and application preparation workflow, especially on modest Linux hardware.

The project is source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE). Preserve the [required attribution notice](NOTICE) when redistributing. Commercial use requires separate authorization from applicable rights holders. Only submit material you have permission to contribute under the project license; contributions remain subject to their applicable rights and terms. A separate commercial license is not implied by contributing.

## Before opening an issue

- Check the [local setup guide](LOCAL_SETUP.md), [user guide](USER_GUIDE.md), [roadmap](ROADMAP.md), and existing issues.
- Include your OS, Python and Node versions, and the exact revision (`git rev-parse --short HEAD`).
- Describe the steps, expected result and observed result. Include only sanitized logs or screenshots with fictional data.
- Never include CVs, profile access keys, API keys, OAuth files, bot tokens, private recruitment messages, email addresses, application identifiers or backups.
- Security problems should follow [SECURITY.md](SECURITY.md), not a public issue.

## Set up a development checkout

Use your own permitted checkout of the project. Keep your code separate from any real JobAgent workspace. Git, Python 3.12 via uv, Node 24/npm and an available Linux terminal are required. See [LOCAL_SETUP.md](LOCAL_SETUP.md#1-check-and-install-prerequisites) for system dependencies.

```bash
uv python install 3.12
./scripts/setup
```

For a disposable development session, stop any existing local JobAgent service that would occupy port 8000, then run from the checkout:

```bash
JOBAGENT_DATA_DIR="$(mktemp -d)"
chmod 700 "$JOBAGENT_DATA_DIR"
export JOBAGENT_DATA_DIR
./scripts/dev
```

Development starts Vite on loopback (normally port 5173) and FastAPI on port 8000. The launcher also loads `.env` if it exists; **ensure this checkout has no `.env` or that its data-directory setting points to the same disposable location**. Never run the test workspace against your real profile.

Open the URL printed by the development server; API docs are available at `http://127.0.0.1:8000/docs`. Stop both processes with Ctrl+C. Use only fictional profile facts, public synthetic examples and mocked account integrations. Do not configure real accounts or model credentials for automated tests.

## Make a change

1. Read [AGENTS.md](AGENTS.md), [ARCHITECTURE.md](ARCHITECTURE.md) and the relevant guide or existing tests. Preserve the loopback deployment, single database and modest resource targets.
2. Create a short descriptive branch, e.g. `fix/discovery-filter`, `feat/profile-import` or `docs/setup`.
3. Keep commits coherent and reasonably small. Add behavior tests along with the implementation, not after merging.
4. Use strict TypeScript, typed components and accessible controls; keep theme tokens separate from page layout. Use small, bounded backend operations. Keep source adapters independent of deterministic matching rules.
5. For a database change, add an Alembic migration and check both a fresh workspace and an upgrade. Never test a migration against a real user's database.
6. Update the relevant instructions or guide if behavior changes. Do not claim live validation when only mocked tests ran.
7. Review `git status --short` and `git diff --check` before pushing. Confirm no personal records, keys, generated documents, logs or local configuration are tracked.

External systems deserve extra care: implement only documented or explicitly authorized listing interfaces, respect provider budgets and terms, never bypass login/access controls, and do not add paid calls by default. Preserve explicit owner confirmation for private facts, recruitment communications and calendar changes. JobAgent does not submit applications or send email automatically.

## Test before opening a pull request

From the repository root:

```bash
./scripts/check
```

This runs backend pytest, frontend behavioral tests, lint, TypeScript and the Vite production build. If you change generated brand artwork, also run:

```bash
python3 scripts/brand-assets.py --check
```

Run targeted tests during development:

```bash
(cd backend && .venv/bin/pytest -q tests/test_discovery_filters.py)
(cd frontend && npm test)
(cd frontend && npm run lint)
(cd frontend && npm run build)
```

For UI changes, verify the affected workflow with synthetic data at desktop and narrow widths, including light/dark modes, keyboard navigation and contrast. Check the actual entry point if possible. State what you couldn't verify.

The tests are intended to run with isolated temporary workspaces and mocked external providers. Do not enable live mail, notifications, paid AI or real job applications during testing.

## Pull request checklist

- [ ] Scope and reason for the change are clear.
- [ ] Tests cover the changed behavior and regressions.
- [ ] Full checks pass, or limitations are clearly documented.
- [ ] Migrations, docs and lockfiles are updated if needed.
- [ ] The change does not weaken profile access, provider authorization, privacy or human confirmation.
- [ ] No private data or secrets are committed or attached.

Open a pull request against the appropriate target branch only after confirming contribution permission. Include reproduction steps or before/after examples, using synthetic information. Maintain a reviewable feature branch until checks pass; merge reviewed changes and delete the branch when no longer needed.

## Conduct

Be respectful, specific and constructive. Discuss the behavior or code, not the person reporting it. Keep conversations and examples appropriate for a public repository.
