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

## Remaining, in priority order

1. [ ] **Optimize CV generation.** Use template-first as the low-resource default; correct junior/full-time CV headings; tighten off-role evidence selection without dropping verified relevant work; rerun the free-provider benchmark. Keep Ollama and Codex opt-in.
2. [ ] **Validate discovery quality.** Test representative live permitted sources, relevance, eligibility and duplicates. Expand coverage only when a working authorized interface is available.
3. [ ] **Local installation and configuration.** Follow LOCAL_SETUP.md on the owner's Ubuntu laptop. Verify the actual user service and optional LaTeX dependencies. Owner adds private profile and optional account credentials; never commit these.
4. [ ] **Laptop acceptance test.** Verify search, scheduling, CV layouts and ATS reading order with the owner's reviewed facts, application tracking, resource consumption and restart. Run the free benchmark on the actual laptop if Ollama is installed. Fix concrete Ubuntu errors only if encountered.
5. [ ] **Final review and targeted fixes.** Repeat tests, verify no private data or credentials, and review any remaining failure cases.

## Optional, only with an approved Codex usage budget

- [ ] Benchmark live Codex CV quality, latency and usage on the same fictional examples, after the free baseline and local workflow are stable. Do not use the saved Codex cloud environment for development.
