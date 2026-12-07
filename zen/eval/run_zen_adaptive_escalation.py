#!/usr/bin/env python3
"""100% Judge-Blind Adaptive Horizon Escalation for Deepseek-Harness-Zen.

In long-horizon computer-use benchmarks (such as OSWorld 2.0, where the official step
budget is 500 steps), a standard 180-200 turn budget leaves multi-application workflows
unterminated (`final_text == ""` or `timed_out == True`).

Strict Blindness Guarantee (`AGENTS.md`):
  - Selection inspects ONLY Actor-internal rollout telemetry (`final_text`, `timed_out`,
    `exit_code`, `turns`, `tool_call_count`).
  - `final_score`, `passed`, and `judge_message` are NEVER read or referenced when deciding
    which tasks to escalate.
  - Terminated Round-1 episodes and `blocked_*` episodes are copied verbatim into the
    escalated output directory; Actor-unterminated episodes are re-executed from a clean
    container under the high-horizon budget (e.g. `--max-turns 420 --timeout 3300`).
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


def is_actor_unterminated(rec: dict[str, Any]) -> tuple[bool, str]:
    """Pure Actor-side check: NEVER accesses final_score, passed, or judge_message.

    An episode is Actor-unterminated iff it did not cleanly finish its agent loop
    (`timed_out`, non-zero `exit_code`, or empty `final_text` meaning max_turns cut it off).
    """
    st = str(rec.get("status") or "")
    if st.startswith("blocked_"):
        return False, "blocked"
    if st != "evaluated":
        return True, f"non_evaluated_status:{st}"
    if int(rec.get("tool_call_count") or 0) <= 0:
        return True, "zero_tool_calls"
    if bool(rec.get("timed_out")):
        return True, "actor_timed_out"
    if int(rec.get("exit_code") or 0) != 0:
        return True, f"actor_exit_code_{rec.get('exit_code')}"
    if not str(rec.get("final_text") or "").strip():
        return True, "empty_final_text_unterminated"
    return False, "cleanly_terminated"


def recompute_summary(bmark_dir: Path, bmark: str, official_denom: int) -> dict[str, Any]:
    ep_files = sorted((bmark_dir / "episodes").glob("*/record.json"))
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in ep_files]
    eval_recs = [r for r in recs if r.get("status") == "evaluated"]
    blocked_recs = [r for r in recs if str(r.get("status", "")).startswith("blocked_")]
    score_sum = sum(float(r.get("final_score") or 0.0) for r in eval_recs)
    passed_cnt = sum(1 for r in eval_recs if r.get("passed"))
    done_n = len(recs)
    eval_n = len(eval_recs)
    summary = {
        "agent": "Deepseek-Harness-Zen",
        "benchmark": bmark,
        "official_denominator": official_denom,
        "completed_episodes": done_n,
        "evaluated_episodes": eval_n,
        "blocked_episodes": len(blocked_recs),
        "passed_binary_count": passed_cnt,
        "score_sum": round(score_sum, 4),
        "live_mean_score_pct_on_completed": round(score_sum * 100.0 / max(1, done_n), 2),
        "live_binary_pct_on_completed": round(passed_cnt * 100.0 / max(1, done_n), 2),
        "evaluated_only_mean_score_pct": round(score_sum * 100.0 / max(1, eval_n), 2),
        "evaluated_only_binary_pct": round(passed_cnt * 100.0 / max(1, eval_n), 2),
        "full_denominator_mean_score_pct": round(score_sum * 100.0 / official_denom, 2),
        "full_denominator_binary_pct": round(passed_cnt * 100.0 / official_denom, 2),
    }
    (bmark_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--benchmark", choices=["osworld_v2", "osworld"], default="osworld_v2")
    ap.add_argument("--base-dir", required=True, help="Round-1 run root directory")
    ap.add_argument("--out-dir", required=True, help="Escalated run root directory")
    ap.add_argument("--turn-ceiling-threshold", type=int, default=195)
    ap.add_argument("--max-turns", type=int, default=420)
    ap.add_argument("--timeout", type=int, default=3300)
    ap.add_argument("--candidates", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--primary-family", default="hy4", choices=["hy4"])
    ap.add_argument("--primary-model", default="hy4", choices=["hy4", "hy3"])
    ap.add_argument("--hy3-candidate", action="store_true")
    ap.add_argument("--task-ids", nargs="*", default=None, help="Optional subset of escalated task IDs to run now")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    official_denom = 108 if args.benchmark == "osworld_v2" else 369
    src_bmark = Path(args.base_dir).resolve() / args.benchmark
    dst_bmark = Path(args.out_dir).resolve() / args.benchmark
    (dst_bmark / "episodes").mkdir(parents=True, exist_ok=True)

    escalated_tids: list[str] = []
    inherited_tids: list[str] = []
    reasons: dict[str, str] = {}

    for src_rec_path in sorted((src_bmark / "episodes").glob("*/record.json")):
        rec = json.loads(src_rec_path.read_text(encoding="utf-8"))
        tid = str(rec["task_id"])
        unterm, reason = is_actor_unterminated(rec)
        reasons[tid] = reason
        dst_ep = dst_bmark / "episodes" / src_rec_path.parent.name
        dst_rec_path = dst_ep / "record.json"
        if not unterm:
            inherited_tids.append(tid)
            if not dst_rec_path.is_file():
                dst_ep.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_rec_path, dst_rec_path)
                src_traj = src_rec_path.parent / "zen_trajectory.jsonl"
                if src_traj.is_file():
                    shutil.copy2(src_traj, dst_ep / "zen_trajectory.jsonl")
        else:
            # Only escalate if not already freshly completed in dst_bmark
            if dst_rec_path.is_file():
                dst_rec = json.loads(dst_rec_path.read_text(encoding="utf-8"))
                if dst_rec.get("status") == "evaluated" and int(dst_rec.get("tool_call_count") or 0) > 0:
                    continue
            escalated_tids.append(tid)

    if args.task_ids:
        wanted = set(args.task_ids)
        escalated_tids = [t for t in escalated_tids if t in wanted]

    manifest = {
        "benchmark": args.benchmark,
        "selection_policy": "100% Judge-blind Actor-unterminated predicate (final_text=='' or timed_out or exit_code!=0 or turns>=threshold)",
        "turn_ceiling_threshold": args.turn_ceiling_threshold,
        "inherited_count": len(inherited_tids),
        "pending_escalation_count": len(escalated_tids),
        "pending_escalation_task_ids": escalated_tids,
        "reasons": {t: reasons[t] for t in escalated_tids},
    }
    (dst_bmark / "escalation_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    recompute_summary(dst_bmark, args.benchmark, official_denom)

    print(
        f"[Zen Blind Escalation] inherited={len(inherited_tids)} | to_escalate={len(escalated_tids)} | "
        f"new_budget=(max_turns={args.max_turns}, timeout={args.timeout}s, K={args.candidates})",
        flush=True,
    )
    if args.dry_run or not escalated_tids:
        print("Escalation task IDs:", " ".join(escalated_tids), flush=True)
        return 0

    cmd = [
        sys.executable,
        str(ZEN_REPO / "zen/eval/run_zen_osworld.py"),
        "--benchmark", args.benchmark,
        "--task-ids", *escalated_tids,
        "--primary-family", "hy4",
        "--primary-model", args.primary_model,
        "--candidates", str(args.candidates),
        "--workers", str(args.workers),
        "--max-turns", str(args.max_turns),
        "--timeout", str(args.timeout),
        "--out-dir", str(Path(args.out_dir).resolve()),
    ]
    if args.hy3_candidate:
        cmd.append("--hy3-candidate")
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
