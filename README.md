# Zen: Long-Horizon State Management for Computer Use

**Zen** is a standalone Python framework for long-horizon state management around a frozen multimodal language model across desktop, office, web, and software-engineering environments. Across multi-application tasks spanning dozens of interdependent checks, errors compound when agents desynchronize live application processes from disk files, lose early constraints during context compression or subagent handoffs, or stop prematurely on zero exit codes hiding incomplete deliverables. **Zen** coordinates tools, working context, and deliverable verification through three modules: **`Dispatcher`**, **`Anchor`**, and **`Verifier`**.

---

## Architecture (`Dispatcher` · `Anchor` · `Verifier`)

1. **`Dispatcher` — Hierarchical Tool Organizer & Dual-State Synchronizer (`zen/tools/`, `zen/bin/zen-ctl`)**:
   - Fixes the Tier-1 prompt interface to five core tools (`bash`, `domain_ctl`, `pin_fact`, `update_plan`, `view_image`) and dispatches Tier-2 operations on demand without preloading large tool catalogs:
     - **Persistent Browser Session (`browserd.py`, `cdp_fallback.py`)**: Connects to Chromium DevTools Protocol (`:9222`) with Shadow-DOM traversal and native WebSocket fallback so authenticated tabs, cookies, and multi-page forms persist across turns.
     - **Non-Destructive Document, Spreadsheet & PDF Operations (`capabilities/`, `inspect_ops.py`, `gui_sync_ops.py`)**: Structured readers and in-place XML updaters for `.docx`, `.xlsx`, `.pptx`, `.od*`, and interactive `AcroForm` `.pdf` files, paired with isolated headless LibreOffice recalculation (`-env:UserInstallation`) that populates formula `<v>` and chart `<c:numCache>` caches without stripping PivotTables or template styles.
     - **Process–Disk Dual-State Sync & Rule-Anchored Subgoals (`gui_sync_ops.py`, `displayd.py`)**: Scans `/proc/<pid>/fd` open handles and lockfiles to reconcile live desktop windows with disk edits, routes desktop conversions to non-blocking headless batch interfaces, and provides `100px` coordinate-grid screenshots, Script-Fu batch scripting, and bounded 12-step visual/web subgoals conditioned on pinned rules `K_t`.
2. **`Anchor` — Lossless Context Protector (`zen/tools/pager.py`, `zen/agent/runner.py`)**:
   - Separates execution logs from external protected state `I_t = (K_t, P_t, F_t)` (`pin_fact` keyed rules, `update_plan` checklist, and modified file paths).
   - Enforces `12,000`-character head+tail output pagination, `18`-step stale-log folding, a `3`-frame visual sliding window, a `46K`-token pre-compression rule-pinning reminder, and lossless `65K`-token / `72`-message state re-injection without LLM summarization rewriting.
3. **`Verifier` — Independent Narration-Blind Reviewer with Snapshot Rollback (`zen/agent/state_gate.py`, `zen/tools/tx_ops.py`)**:
   - Reserves a pre-submission audit window within the episode budget so long trajectories always verify deliverables before timeout.
   - **Stage A**: Deterministic structural and dual-state probes (`W(s_t)`) checking modified files for zero-byte outputs, corrupt archive/image headers, blank spreadsheet formula caches, uncheckpointed SQLite `-wal` journals, and unsynchronized GUI file locks.
   - **Stage B**: Fresh-context narration-blind review conditioned only on `(instruction, clarification_log, I_t, W(s_t))` without the actor's execution history, running read-only assertions and up to `R_max = 2` targeted repairs guarded by out-of-workspace snapshot rollback (`/tmp/.zen_tx`).

---

## Quick Start

```bash
# 1. Build the standalone headless container image
docker build -t zen:latest -f docker/Dockerfile .

# 2. Start an isolated sandbox container
docker run -d --name zen-sandbox --shm-size 2g zen:latest sleep infinity

# 3. Run Zen on a task inside the container
export ZEN_BASE_URL="<openai-compatible-endpoint>"
export ZEN_API_KEY="<api-key>"
./zen/bin/zen run --container zen-sandbox --model hy4 -p "Reconcile all spreadsheets in /workspace and write /workspace/summary.xlsx"

# 4. Run full benchmark evaluation suites or controlled module ablations
python3 -m zen.eval.run_suite --suite gcbench --model hy4 --workers 8 --out ./runs/gcbench/zen
python3 -m zen.eval.run_suite --suite osworld_v2 --model hy4 --workers 6 --out ./runs/osworld_v2/zen
```

---

## Repository Layout

- `zen/agent/` — Unified `Zen` loop (`runner.py`), workspace scanner (`recon.py`), and Stage-A/B narration-blind verifier (`state_gate.py`).
- `zen/tools/` — `Dispatcher` domain services (`browserd.py`, `cdp_fallback.py`, `gui_sync_ops.py`, `inspect_ops.py`, `pager.py`, `tx_ops.py`, `capabilities/`).
- `zen/bin/` — Standalone CLI entrypoints (`zen`, `zen-ctl`).
- `zen/eval/` — Unified multi-benchmark evaluation runner (`run_suite.py`) and upstream benchmark adapters/judges (`external_benchmarks/`).
- `skills/` — Bundled domain reference skills (`zen-core`, `zen-office-pdf`).
- `docker/` — Reproducible standalone headless container `Dockerfile`.

## License

Released under the Apache-2.0 License.
