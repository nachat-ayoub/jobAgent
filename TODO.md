# Fork checklist

## Completed

- [x] Connect GitHub, confirm checkout and review README, architecture and launch scripts.
- [x] Integrate opt-in Codex CLI and retain local Ollama and template-only CV choices.
- [x] Verify provider boundaries and fictional CLI responses; compile single-column LaTeX PDFs.
- [x] Audit discovery, matching and deduplication.
- [x] Add per-source controls and detailed 50 MB rotating logs.
- [x] Add configurable discovery filters and a permitted worldwide remote source.
- [x] Write LOCAL_SETUP.md for installation, private profile and optional accounts.
- [x] Verify offline discovery-to-application workflow, bundled PDF render and restart persistence.
- [x] Benchmark free CV providers on fictional English and French roles, including a junior role and an adversarial posting; see CV_BENCHMARK.md.
- [x] Optimize CV generation: template-first default, role-aware headings, evidence shortlist, and live free-provider rerun (all nine fixtures passed).
- [x] Validate representative live discovery, matching, filters and duplicate replay; add permitted Remotive coverage and document remaining direct-network limitation in DISCOVERY_VERIFICATION.md.

- [x] Add guided JSON profile import, copyable ChatGPT prompt and file-scoped batch confirmation.

## Remaining, in priority order

1. [ ] **Local installation and configuration.** Follow LOCAL_SETUP.md on the owner's Ubuntu laptop. Verify the actual user service and optional LaTeX dependencies. Owner adds private profile and optional account credentials; never commit these.
2. [ ] **Laptop acceptance test.** Verify search, scheduling, CV layouts and ATS reading order with the owner's reviewed facts, application tracking, resource consumption and restart. Run the free benchmark on the actual laptop if Ollama is installed. Fix concrete Ubuntu errors only if encountered.
3. [ ] **Final review and targeted fixes.** Repeat tests, verify no private data or credentials, and review any remaining failure cases.

## Optional, only with an approved Codex usage budget

- [ ] Benchmark live Codex CV quality, latency and usage on the same fictional examples, after the free baseline and local workflow are stable. Do not use the saved Codex cloud environment for development.
