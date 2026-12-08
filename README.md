# Deepseek-Harness-Zen

[中文文档](README.zh.md) | [2026 SOTA Benchmark Baselines](docs/sota-baselines-2026.json)

**Deepseek-Harness-Zen (`DSH-Zen v1.0.0`)** implements the **Zen Agent Adaptation Framework** on top of [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness). Existing computer task environments (visual rendering, flat opaque document containers, interactive desktop prompts, and unbounded terminal streams) are designed around human perception rather than foundation-model symbolic execution. **Zen** bridges this structural mismatch through five general-purpose runtime modules—**`ZenFS`**, **`ZenPager`**, **`ZenWorkspace`**, **`ZenExecutor`**, and **`ZenGuard`**—enabling open/accessible reasoning & multimodal models (**HY4**, **HY3**, **Qwen**) to execute complex desktop, web, office, PDF, database, and software engineering workflows reliably via symbolic language and on-demand visual verification.

---

## Zen Architecture (Five General-Purpose Modules)

1. **`ZenFS` — Structured Document, Office, PDF & Database Projection (`zen/tools/capabilities/`, `inspect_ops.py`)**:
   - Bounded structural inspection and high-fidelity mutation for `.docx`, `.xlsx`, `.pptx`, `.ods`/`.odt`/`.odp`, interactive `AcroForm` `.pdf` widgets, `.ics`/`.eml`/`mbox`, SQLite/CSV, and config files—preserving ECMA-376 theme inheritance and automatically populating `.xlsx` formula caches via isolated headless LibreOffice recalculation.
2. **`ZenPager` — Bounded Observation & Compaction-Proof Long-Horizon Memory (`zen/tools/pager.py`, `zen/agent/runner.py`)**:
   - Progressive output paging, sliding stale-tool-output pruning, 65k-token context compaction, and verbatim re-injection of pinned cross-source constraints (`pin_fact`) and checklists (`update_plan`) across 200+ turn workflows, coupled with dual-axis (step & wall-clock) commit warnings.
3. **`ZenWorkspace` — External Content-Addressed Snapshots & Desktop Persistence Hygiene (`zen/tools/tx_ops.py`, `zen/agent/recon.py`)**:
   - Out-of-tree workspace checkpoints and atomic rollback (`zen-ctl tx`, zero `.git` pollution), Phase-0 environment reconnaissance, and clean lifecycle coordination for desktop apps holding in-memory config or SQLite `-wal` state (`GIMP`, `VLC`, `Thunderbird`, `Zotero`).
4. **`ZenExecutor` — Non-Interactive Persistent Browser & Headless Display (`zen/tools/browserd.py`, `displayd.py`)**:
   - Persistent Chromium session (`web://active`, CDP `:9222`/`:1337`) with Shadow-DOM & same-origin `<iframe>` piercing, `window.sessionStorage`/`localStorage` & live SPA DOM preservation across flushes, software `WebGL 2.0`, automatic JS dialog draining, and on-demand high-DPI visual rendering (`view_image --grid`).
5. **`ZenGuard` — Pre-Commit Watcher, Executable Contract Audit & Multi-Candidate Synthesis (`zen/agent/ensemble.py`)**:
   - Pre-commit verification of `.xlsx` formula caches, OOXML archive integrity, SQLite WAL checkpoints, foreground browser state, and authoritative `ask_user` clarifications, with optional `K`-candidate cross-model live-container comparison and surgical micro-repair (`zen run --verify`).

---

## Quick Start

```bash
# 1. Build the standalone headless environment image
docker build -t deepseek-harness-zen:latest -f docker/Dockerfile .

# 2. Launch an isolated headless execution container
docker run -d --name zen-sandbox --shm-size 1g deepseek-harness-zen:latest sleep infinity

# 3. Run Deepseek-Harness-Zen against the container (with optional fresh-context ZenGuard audit)
export ZEN_BASE_URL="https://tokenlink.woa.com/openapi/v1"
export ZEN_API_KEY="<your-api-key>"
./zen/bin/zen run --container zen-sandbox --model hy4 --verify -p "Inspect /workspace and summarize all quarterly spreadsheets into /workspace/summary.xlsx"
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
