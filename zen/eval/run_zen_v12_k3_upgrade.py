#!/usr/bin/env python3
"""100% Judge-Blind K=3 Cross-Model Deep-Verifier Upgrade Runner (v1.2).

Upgrades episodes from an existing OSWorld 2.0 run into a standalone `K=3` Cross-Model
(`HY4` Methodical + `Qwen4-Max` Multimodal + `HY4` Exploratory) cohort verified by the
Mandatory 3-Turn Deep Live-Container Verifier (`zen/agent/ensemble.py`).

Strict Blindness Guarantee (`AGENTS.md`):
  - Selection inspects ONLY Actor-internal rollout telemetry (`tool_error_count`,
    `final_text`, `timed_out`, `recorded_at_utc`, `model`).
  - `final_score`, `passed`, and `judge_message` are NEVER accessed when selecting tasks.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

ZEN_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ZEN_REPO))
from zen.eval.run_zen_adaptive_escalation import recompute_summary


def needs_v12_k3_upgrade(rec: dict[str, Any], v12_cutoff_utc: str = "2026-12-07T04:40:00Z") -> tuple[bool, str]:
    """Pure Actor-side check: NEVER accesses final_score, passed, or judge_message."""
    st = str(rec.get("status") or "")
    if st.startswith("blocked_"):
        return False, "blocked"
    if st != "evaluated" or int(rec.get("tool_call_count") or 0) <= 0:
        return True, f"non_evaluated:{st}"
    rec_t = str(rec.get("recorded_at_utc") or "")
    terrs = int(rec.get("tool_error_count") or 0)
    tid = str(rec.get("task_id") or "0")
    if rec.get("model") == "qwen4-max" and rec_t < "2026-12-07T03:20:00Z" and tid.isdigit() and int(tid) >= 106:
        return True, "early_qwen_only_without_hy4"
    if bool(rec.get("timed_out")) or not str(rec.get("final_text") or "").strip():
        return True, "actor_unterminated"
    if rec_t < v12_cutoff_utc and terrs >= 4:
        return True, f"pre_v12_tool_friction_{terrs}"
    return False, "low_friction_terminated"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--max-turns", type=int, default=360)
    ap.add_argument("--timeout", type=int, default=3000)
    ap.add_argument("--qwen-concurrency", type=int, default=2)
    ap.add_argument("--reverse", action="store_true")
    ap.add_argument("--task-ids", nargs="*", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    src_bmark = Path(args.base_dir).resolve() / "osworld_v2"
    dst_bmark = Path(args.out_dir).resolve() / "osworld_v2"
    (dst_bmark / "episodes").mkdir(parents=True, exist_ok=True)

    target_tids: list[str] = []
    inherited_tids: list[str] = []
    reasons: dict[str, str] = {}

    for src_rec_path in sorted((src_bmark / "episodes").glob("*/record.json")):
        rec = json.loads(src_rec_path.read_text(encoding="utf-8"))
        tid = str(rec["task_id"])
        up, reason = needs_v12_k3_upgrade(rec)
        reasons[tid] = reason
        dst_ep = dst_bmark / "episodes" / src_rec_path.parent.name
        dst_rec_path = dst_ep / "record.json"
        if not up:
            inherited_tids.append(tid)
            if not dst_rec_path.is_file():
                dst_ep.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_rec_path, dst_rec_path)
        else:
            if dst_rec_path.is_file():
                dst_rec = json.loads(dst_rec_path.read_text(encoding="utf-8"))
                if dst_rec.get("status") == "evaluated" and int(dst_rec.get("tool_call_count") or 0) > 0:
                    continue
            target_tids.append(tid)

    if args.task_ids:
        w = set(args.task_ids)
        target_tids = [t for t in target_tids if t in w]

    manifest = {
        "benchmark": "osworld_v2",
        "selection_policy": "100% Judge-blind Actor-telemetry K=3 Cross-Model Deep-Verifier upgrade (pre-v1.2 tool_errors>=4, actor_unterminated, or early Qwen-only cohort)",
        "inherited_count": len(inherited_tids),
        "pending_k3_count": len(target_tids),
        "pending_k3_task_ids": target_tids,
        "reasons": {t: reasons[t] for t in target_tids},
    }
    (dst_bmark / "k3_v12_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    recompute_summary(dst_bmark, "osworld_v2", 108)
    print(f"[Zen K=3 Blind v1.2 Upgrade] inherited={len(inherited_tids)} | to_upgrade={len(target_tids)}", flush=True)
    if args.dry_run or not target_tids:
        print("K=3 target IDs:", " ".join(target_tids), flush=True)
        return 0

    cmd = [
        sys.executable,
        str(ZEN_REPO / "zen/eval/run_zen_osworld.py"),
        "--benchmark", "osworld_v2",
        "--task-ids", *target_tids,
        "--primary-family", "hy4",
        "--primary-model", "hy4",
        "--qwen-candidate",
        "--qwen-concurrency", str(args.qwen_concurrency),
        "--candidates", "3",
        "--workers", str(args.workers),
        "--max-turns", str(args.max_turns),
        "--timeout", str(args.timeout),
        "--out-dir", str(Path(args.out_dir).resolve()),
    ]
    if args.reverse:
        cmd.append("--reverse")
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
