# CV provider benchmark

## Recommendation

Use **template-only** for routine CV preparation. Do not spend local CPU/RAM or Codex usage on every application by default. The original local Qwen paths selected more unrelated facts than deterministic selection. The optimized paths now rank the vetted shortlist and preserve verified baseline evidence. Both assisted providers remain optional. The template path is the best default.

## Reproduce without Codex

After installing JobAgent and the optional LaTeX and Poppler tools in [LOCAL_SETUP.md](LOCAL_SETUP.md), run from the checkout:

```bash
backend/.venv/bin/python scripts/benchmark-cv.py
```

This creates a new, temporary migrated database for every fictional case, imports verified synthetic evidence via the protected local API, imports the synthetic job without fetching its URL, prepares a draft, renders the selected facts through the real PDF API, and extracts its text. It never uses the user's existing profile or starts Codex. The JSON Lines output records selections, timings, memory observations, and the reasons each fixture fails.

For a live local comparison, install Ollama separately if desired. Disable its cloud functionality, then explicitly download only the model(s) you want from the official [Qwen3 library](https://ollama.com/library/qwen3/tags). The 0.6B and 1.7B default tags are approximately 523 MB and 1.4 GB on disk; runtime memory is additional. See the [Ollama local FAQ](https://docs.ollama.com/faq). The benchmark does not pull weights or start a daemon.

```bash
# After starting a trusted, cloud-disabled local Ollama server:
ollama list
backend/.venv/bin/python scripts/benchmark-cv.py \
  --ollama-model qwen3:0.6b --ollama-model qwen3:1.7b
```

To review fictional PDFs, add `--pdf-dir /tmp/jobagent-cv-review` (must be a new directory). To compare the bundled renderer without TeX, use `--template engineeringresumes-compact`. To limit work, set `--case backend-en`, `devops-fr`, or `frontend-injection`. Model and template inputs are allowlisted. Reports do not contain owner data. A missing model/daemon is reported, not retried or replaced by a cloud provider. An unsuccessful fixture is a benchmark finding, not an installation failure.

## Measured first baseline (2026-12-22)

Test machine: CPU-only AMD EPYC 9V45, restricted to four logical CPUs, 9.7 GiB total memory. Ollama 0.40.25, cloud disabled, one model loaded at a time, application defaults of 2,048 context tokens, 128 prediction tokens and immediate unload. Exact model digests: 0.6B `7df6b6e09427`, 1.7B `8f68893c685c`. No Codex cloud task, CLI call, or paid inference. This is **not** an Acer TravelMate laptop performance measurement.

The same three fixtures were run twice through the LaTeX template; the selected evidence reproduced across both runs. The final run, including the heading check:

| Mode | Fully passing fixtures | Missing required evidence | Flagged irrelevant facts | Median selection time | Largest sampled host available-memory decrease |
| --- | ---: | ---: | ---: | ---: | ---: |
| Template-only | 1/3 | 0 | 1 | 0.13 s | 26 MiB |
| Qwen3 0.6B | 0/3 | 1 | 8 | 2.07 s | 821 MiB |
| Qwen3 1.7B | 0/3 | 0 | 7 | 4.61 s | 1,592 MiB |

All nine runs rendered a one-page PDF with extractable contact details in order; render medians were 0.10–0.13 seconds after selection. No unsupported Kubernetes qualification or posting instruction appeared in a PDF. The compact bundled template also rendered all three template-only fixtures with the expected bilingual terms in a separate run (0.69–0.90-second rendering). Visual review of the two English backend examples confirmed legible, single-column layouts. They are short fictional examples, not a guarantee of correct multi-page or multilingual behavior for real profiles.

Memory sampling uses whole-host Linux available-memory and swap counters every 100 ms during selection/rendering. It includes other processes, caches and the Ollama server, so decreases are approximate observations rather than the model's exact peak RSS. The reported app and child RSS high-water marks are separate per-case process measurements, not a sum or a model measurement. No swap was present on the test host. On a laptop with approximately 1.5 GiB available memory, the 1.7B model's observed demand is a reason to avoid default use; actual laptop latency and swap still need measurement.

### What needs improvement

- **Relevance:** The template selector included a frontend project in the backend CV. Both Qwen models included more distractors (such as payroll/VBA), and the 0.6B model omitted the most relevant frontend project. The 1.7B model did not improve the strict fixture pass rate.
- **Contract wording:** All three providers incorrectly labeled the junior frontend CV as an internship. The shared presentation logic needs to use actual role information instead of an internship-only headline. This is independent of AI model choice.
- **Quality:** Model-assisted paths select verified IDs only; prose and layout use the same deterministic renderer. Preserve that anti-invention boundary. Improve relevance and prioritize verified evidence over raw keyword stuffing. The benchmark checks explicit known evidence, distractors, unexpected claims, contact order, contract heading, PDF pages and application warnings. Three small synthetic cases are not an overall ATS score or a human 7–8/10 quality guarantee.
- **Cost:** Codex quality, latency and usage remain unmeasured. Only benchmark live Codex with an explicitly approved budget, after improving the free baseline.

See [TODO.md](TODO.md) for the implementation order and [CODEX_CV.md](CODEX_CV.md) for provider settings.

## Optimized rerun (2026-12-22)

The same three fixtures and same actual Qwen3 weights were rerun CPU-only after improving selection and presentation. New workspaces now default to template, with existing preferences preserved. Specific backend/frontend/DevOps projects require relevant technology or duty evidence when directly applicable examples exist. The shared CV header uses the recorded contract or explicit role title; manual junior listings no longer become internships. The local model receives only the bounded deterministic shortlist, ranks direct evidence first, and cannot add off-list IDs or drop baseline facts. The owner can still manually edit the selection.

| Mode | Fully passing fixtures | Missing expected facts | Flagged irrelevant facts | Median selection | Largest sampled host available-memory decrease |
| --- | ---: | ---: | ---: | ---: | ---: |
| Template-only | 3/3 | 0 | 0 | 0.09 s | 33 MiB |
| Qwen3 0.6B | 3/3 | 0 | 0 | 1.73 s | 812 MiB |
| Qwen3 1.7B | 3/3 | 0 | 0 | 2.78 s | 1,573 MiB |

All nine LaTeX PDFs rendered, had expected text, one page, readable contact order and correct contract headings. This is a measured improvement in the **workflow** rather than a fine-tuned model: the guardrail prevented irrelevant evidence from being offered to Qwen and protected baseline facts from omissions. No claim that the models learned new skills. The free template mode still gives the same fixture quality with far lower RAM and latency. Larger real profiles and the Acer's actual speed remain to be checked. Live Codex remains postponed; no Codex requests were made during either free benchmark.
