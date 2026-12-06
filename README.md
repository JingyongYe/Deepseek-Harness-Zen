# Deepseek-Harness-Zen

[中文文档](README.zh.md) | [2026 SOTA Benchmark Baselines](docs/sota-baselines-2026.json)

**Deepseek-Harness-Zen** is a high-horizon multimodal autonomous agent and bundled headless tool-execution environment built on top of [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness). Instead of relying on fragile pixel-by-pixel GUI mouse-click loops, **Deepseek-Harness-Zen** pairs open/accessible reasoning & multimodal models (**HY4**, **Qwen**) with rich headless domain toolkits, cross-source reconnaissance, persistent fact pinning, dynamic environment monitoring, and multi-candidate live verification to match or surpass frontier proprietary LLM + GUI Computer-Use Agents across desktop, web, office, spreadsheet, and software engineering benchmarks.

---

## Core Capabilities

1. **Cordis Plugin Architecture + High-Horizon Multimodal Agent (`zen` & `@deepseek-ai/dsh-zen-tools`)**:
   - Full Cordis plugin monorepo (`packages/*`, `apps/dsh`, `packages/zen/zen-tools`) plus the high-horizon Python multimodal agent engine (`zen/agent/`).
   - Native OpenAI-compatible gateway support for **HY4** and **Qwen** (`qwen4-max` / local vLLM or SGLang Qwen endpoints) with batched parallel tool execution and rolling 145k-token context compaction.
2. **Phase-0 Environment Reconnaissance (`zen/agent/recon.py`)**:
   - Automatically indexes workspace files, user directories, local mailboxes, `/etc/hosts` self-hosted web apps, and active browser sessions before Turn 1 so implicit constraints and cross-source facts are surfaced immediately.
3. **Compaction-Proof Fact & Plan Pinning (`pin_fact` + `update_plan`)**:
   - Preserves reconciled cross-source constraints, account IDs, and multi-item checklists verbatim across 180+ turn rollouts.
4. **Bundled Headless Execution Toolkits (`zen-ctl` & `zen/tools/`)**:
   - **Persistent Browser (`zen/tools/browserd.py`)**: Persistent Chromium session with CDP `:9222`/`:1337`, Shadow-DOM (`chrome://settings`, `bookmarks`, `extensions`, `history`, `password-manager`) & same-origin `<iframe>` piercing, `eager` load recovery, profile JSON diff-merge (`Preferences`/`Bookmarks`), and `reopen_closed_tab`.
   - **Structured Office, LibreOffice UNO & Interactive PDF (`zen/tools/capabilities/`)**: Atomic `.docx`/`.xlsx`/`.pptx` inspection & editing, ECMA-376 `<a:endParaRPr>` inheritance, LibreOffice `python3-uno` & headless Calc formula cache recalculation, and interactive PDF `AcroForm` widget population.
   - **Multimodal Visual Inspection (`view_image --grid`)**: High-DPI PNG rendering of `web://active`, `display://active`, slides, documents, spreadsheets, PDFs, SVGs, and images with an optional non-destructive 10% + pixel coordinate ruler grid.
   - **External Workspace Snapshots & Headless Desktop Bridges**: Content-addressed workspace checkpoints/rollback (`zen-ctl tx`, zero `.git` pollution), headless VS Code CLI (`code`), PIM (`.ics`/`.eml`/`mbox`), SQLite/CSV SQL, and virtual X11 `:99` (`Xvfb` + `openbox` + `dconf`).
5. **Pre-Commit Dynamic Watcher & Multi-Candidate Live Verification (`zen/agent/ensemble.py`)**:
   - Audits `.xlsx` formula caches, OOXML integrity, dirty desktop app configs, submitted web forms, and mid-task email/chat arrivals before completion.
   - Runs `K` independent candidate containers in parallel and uses a **Senior Multimodal Verifier** to inspect live containers side-by-side and perform surgical micro-repairs before finalizing.

---

## Quick Start

```bash
# 1. Build the standalone headless environment image
docker build -t deepseek-harness-zen:latest -f docker/Dockerfile .

# 2. Launch an isolated headless execution container
docker run -d --name zen-sandbox --shm-size 1g deepseek-harness-zen:latest sleep infinity

# 3. Run Deepseek-Harness-Zen against the container (with HY4 or Qwen endpoint)
export ZEN_BASE_URL="https://tokenlink.woa.com/openapi/v1"
export ZEN_API_KEY="<your-api-key>"
./zen/bin/zen run --container zen-sandbox --model hy4 -p "Inspect /workspace and summarize all quarterly spreadsheets into /workspace/summary.xlsx"
```

### Using with `dsh` Headless Profile

```bash
dsh --profile headless --patch profiles/zen-headless.patch.yml -p "Your task instruction"
```

---

## Repository Layout

- `apps/` & `packages/` — DeepSeek Harness Cordis runtime, CLI (`dsh`), Web/Desktop hosts, and `@deepseek-ai/dsh-zen-tools` (`packages/zen/zen-tools`).
- `zen/` — Bundled Python headless toolkits (`zen/tools/`), CLI (`zen/bin/zen`, `zen/bin/zen-ctl`), and high-horizon multimodal agent & multi-candidate verifier (`zen/agent/`).
- `.agents/skills/` — Domain skills (`zen-core`, `zen-office-pdf`) with synthetic examples.
- `profiles/` — Gateway & plugin profile overlays (`profiles/zen-headless.patch.yml`).
- `docker/` — Reproducible standalone headless container `Dockerfile`.
- `docs/sota-baselines-2026.json` — Verified 2025–2026 SOTA benchmark baseline ledger with paper & leaderboard citations.

## License

MIT License. Built upon [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness) (MIT).
