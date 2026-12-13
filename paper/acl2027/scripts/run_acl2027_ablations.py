#!/usr/bin/env python3
"""Controlled Ceteris-Paribus PAV Ablation & Backbone-Generality Runner for ACL 2027.

Evaluates the frozen `Deepseek-Harness-Zen v1.0.0` runtime (zero modifications to the
`DeepseekHarnessZen` repository) on a deterministic 16-task stratified diagnostic suite
(`OSWorld-2.0-Diag16`, 4 tasks x 4 workflow strata) across 6 controlled single-container
(`K=1`) conditions:
  - `raw_hy4`         : Unadapted bash-only shell agent (HY4, K=1)
  - `proj_only_hy4`   : + Stage 1 Symbolic State Projection (`zen_ctl` + `view_image --grid`, no Anchor, no Verify)
  - `proj_anchor_hy4` : + Stage 2 Horizon Anchoring (Phase-0 Recon + `pin_fact`/`update_plan` + Dual-Axis Commit, no Verify)
  - `full_k1_hy4`     : + Stage 3 Judge-Blind Verification (Tier-1 Invariant Watcher + Tier-2 Fresh-Context Auditor, HY4-only, K=1)
  - `raw_hy3`         : Unadapted bash-only shell agent on second backbone (HY3, K=1)
  - `full_k1_hy3`     : Full PAV Single-Container Zen on second backbone (HY3-only, K=1)
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback
from typing import Any

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
ZEN_REPO = REPO_ROOT / "DeepseekHarnessZen"
BENCH_REPO = REPO_ROOT / "benchmarks"
CONF_DIR = REPO_ROOT / "conference-submission"

for p in (ZEN_REPO, BENCH_REPO, BENCH_REPO / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ["ZEN_BLOCKED_CMD_REGEX"] = (
    r"(?i)(osworld-v2|desktop_env/evaluators|evaluation_examples/|task_class/task_)"
)

import zen.agent.runner as zen_runner
from zen.agent.ensemble import select_and_repair_best_candidate
from zen.agent.recon import run_pre_exit_watcher
from zen.eval.run_zen_osworld import (
    _cleanup_candidate,
    _setup_candidate_container,
    resolve_image_id,
    run_task_episode,
    utc_now,
)
from judges.osworld_v2.judge import export_actor_paths, run_isolated_v2_judge
from scripts.benchmarks.run_benchmark import resolve_gateway_credentials

# Deterministic 16-task stratified diagnostic set (4 workflow strata x 4 tasks):
#   S1 Office/Calc/Slides/PDF : 001, 010, 029, 049
#   S2 Stateful Web/SPA       : 009, 012, 027, 032
#   S3 Multi-App/Code/DB/Media: 003, 004, 014, 046
#   S4 Human Clarification    : 007, 024, 034, 095
DIAG16_TASKS = [
    "001", "010", "029", "049",
    "009", "012", "027", "032",
    "003", "004", "014", "046",
    "007", "024", "034", "095",
]

RAW_SHELL_SYSTEM_PROMPT = """You are an autonomous computer-use agent operating inside a Linux container (`HOME=/home/user`, `DISPLAY=:99`, passwordless `sudo` available).
Solve the user's task accurately using `bash` commands (and `ask_user` when attached and user-specific preferences are missing).
Save requested outputs at the exact target paths and reply concisely when finished.
"""


def configure_variant_hooks(variant: str) -> dict[str, Any]:
    """Configure in-process hooks for a single isolated process running `variant`."""
    orig_build_tools = zen_runner.build_zen_tools
    orig_gate = zen_runner._build_pre_exit_gate_message

    if variant in {"raw_hy4", "raw_hy3"}:
        zen_runner.ZEN_SYSTEM_PROMPT = RAW_SHELL_SYSTEM_PROMPT

        def _raw_tools(enable_ask_user: bool) -> list[dict[str, Any]]:
            all_t = orig_build_tools(enable_ask_user)
            return [
                t for t in all_t
                if (t.get("function") or {}).get("name") in {"bash", "ask_user"}
            ]

        zen_runner.build_zen_tools = _raw_tools
        zen_runner._build_pre_exit_gate_message = lambda **kw: (True, "VERIFIED_BYPASS")
        return {
            "model": "hy4" if variant.endswith("hy4") else "hy3",
            "enable_phase0": False,
            " bypass_visual_gate": True,
            "enable_tier2": False,
        }

    if variant == "proj_only_hy4":
        def _proj_tools(enable_ask_user: bool) -> list[dict[str, Any]]:
            all_t = orig_build_tools(enable_ask_user)
            return [
                t for t in all_t
                if (t.get("function") or {}).get("name") in {"bash", "zen_ctl", "view_image", "ask_user"}
            ]

        zen_runner.build_zen_tools = _proj_tools
        zen_runner._build_pre_exit_gate_message = lambda **kw: (True, "VERIFIED_BYPASS")
        return {
            "model": "hy4",
            "enable_phase0": False,
            "bypass_visual_gate": True,
            "enable_tier2": False,
        }

    if variant == "proj_anchor_hy4":
        zen_runner._build_pre_exit_gate_message = lambda **kw: (True, "VERIFIED_BYPASS")
        return {
            "model": "hy4",
            "enable_phase0": True,
            "bypass_visual_gate": True,
            "enable_tier2": False,
        }

    if variant == "paw_hy3":
        _ = orig_gate
        return {
            "model": "hy3",
            "enable_phase0": True,
            "bypass_visual_gate": False,
            "enable_tier2": False,
        }

    if variant == "full_k2_ctrl":
        _ = orig_gate
        return {
            "model": "hy4+hy3",
            "enable_phase0": True,
            "bypass_visual_gate": False,
            "enable_tier2": True,
            "is_k2": True,
        }

    if variant in {"full_k1_hy4", "full_k1_hy3"}:
        _ = orig_gate
        return {
            "model": "hy4" if variant.endswith("hy4") else "hy3",
            "enable_phase0": True,
            "bypass_visual_gate": False,
            "enable_tier2": True,
        }

    raise ValueError(f"Unknown variant: {variant}")


def run_one_diag_task(
    *,
    variant: str,
    vcfg: dict[str, Any],
    tid: str,
    creds: dict[str, str],
    image: str,
    image_id: str,
    out_dir: Path,
    max_turns: int,
    timeout_s: int,
) -> dict[str, Any]:
    ep_dir = out_dir / variant / "episodes" / tid
    rec_file = ep_dir / "record.json"
    if rec_file.is_file():
        try:
            cached = json.loads(rec_file.read_text(encoding="utf-8"))
            if cached.get("status") == "evaluated" and (cached.get("turns", 0) > 0 or cached.get("tool_call_count", 0) > 0):
                return cached
        except Exception:
            pass

    if vcfg.get("is_k2"):
        creds_hy4 = {**creds, "model": "hy4"}
        creds_hy3 = {**creds, "model": "hy3"}
        cand_specs = [
            {"label": "A", "creds": creds_hy4, "temp": 0.10, "role_hint": ""},
            {"label": "B", "creds": creds_hy3, "temp": 0.35, "role_hint": ""},
        ]
        catalog = {"tasks": {tid: {"task_id": tid}}, "order": [tid]}
        return run_task_episode(
            bmark="osworld_v2",
            tid=tid,
            catalog=catalog,
            cand_specs=cand_specs,
            verifier_creds=creds_hy4,
            auditor_creds=creds_hy4,
            bmark_dir=out_dir / variant,
            image=image,
            image_id=image_id,
            timeout_s=timeout_s,
            max_turns=max_turns,
            force_rerun=False,
        )

    ep_dir.mkdir(parents=True, exist_ok=True)
    scratch_root = Path("/var/tmp/zen-acl-ablation")
    scratch_root.mkdir(parents=True, exist_ok=True)
    catalog = {"tasks": {tid: {"task_id": tid}}, "order": [tid]}
    t0 = time.monotonic()
    c0: dict[str, Any] | None = None

    try:
        c0 = _setup_candidate_container(
            bmark="osworld_v2",
            tid=tid,
            catalog=catalog,
            label="A",
            cand_creds=creds,
            temp=0.10,
            role_hint="",
            image_id=image_id,
            scratch_root=scratch_root,
            ep_dir=ep_dir,
            cand_sem=None,
        )
        # In raw bash baseline, do not auto- rely on zen_ctl inside prompt; for bypass_visual_gate,
        # pre-seed visual_renders=1 only inside gate check via standard runner behavior:
        res = zen_runner.run_zen_agent_in_container(
            cname=c0["cname"],
            prompt_text=c0["prompt_text"],
            creds=creds,
            task_out=c0["tmp_ep"],
            timeout_s=timeout_s,
            default_workdir=c0["default_workdir"],
            max_turns=max_turns,
            enable_ask_user=c0["has_user_sim"],
            enable_phase0_recon=bool(vcfg["enable_phase0"]),
            auditor_creds=creds if vcfg.get("enable_tier2") else None,
            temperature=0.10,
        )
        c0["agent_res"] = res

        tier2_rationale = ""
        if vcfg.get("enable_tier2"):
            c0["watch_report"] = run_pre_exit_watcher(c0["cname"], default_workdir=c0["default_workdir"])
            _, tier2_rationale = select_and_repair_best_candidate(
                cands={"A": c0},
                verifier_creds=creds,
                fallback_creds=creds,
                max_verifier_turns=18,
                verifier_timeout_s=720,
                verify_single=True,
            )

        if variant not in {"raw_hy4", "raw_hy3"}:
            try:
                subprocess.run(
                    [
                        "docker", "exec", "-u", "1000", "-e", "HOME=/home/user",
                        c0["cname"], "/usr/local/bin/zen-ctl", "mut", "web://active", '{"op":"flush"}',
                    ],
                    capture_output=True, check=False, timeout=25,
                )
            except Exception:
                pass

        snap_final = c0["tmp_ep"] / "snap_final"
        export_actor_paths(c0["cname"], snap_final)
        ft_clean = str(res.get("final_text") or "").strip()
        is_inf = bool(
            (snap_final / "home/user/.cache/zen/infeasible.json").is_file()
            or res.get("infeasible_declared")
            or re.match(r"^FAIL\b", ft_clean)
        )
        jres = run_isolated_v2_judge(
            tid,
            snap_final,
            action_history=["FAIL"] if is_inf else [],
            image=image_id,
            setup_cache_dir=c0["setup_ctx"]["setup_cache_dir"],
            llm_config=creds,
            container_name=c0["cname"],
        )
        score = float(jres["score"])
        passed = abs(score - 1.0) < 1e-9
        rec = {
            "variant": variant,
            "benchmark": "osworld_v2_diag16",
            "task_id": tid,
            "status": "evaluated",
            "model": creds["model"],
            "final_score": round(score, 4),
            "passed": passed,
            "tier2_rationale": tier2_rationale[:500],
            "episode_wall_time_s": round(time.monotonic() - t0, 2),
            "recorded_at_utc": utc_now(),
            **res,
        }
        if (c0["tmp_ep"] / "zen_trajectory.jsonl").is_file():
            shutil.copy2(c0["tmp_ep"] / "zen_trajectory.jsonl", ep_dir / "zen_trajectory.jsonl")
        rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rec
    except Exception as exc:
        err = {
            "variant": variant,
            "benchmark": "osworld_v2_diag16",
            "task_id": tid,
            "status": "execution_error",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc()[-800:],
            "final_score": 0.0,
            "passed": False,
        }
        rec_file.write_text(json.dumps(err, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return err
    finally:
        if c0 is not None:
            _cleanup_candidate(c0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--variant",
        required=True,
        choices=[
            "raw_hy4", "proj_only_hy4", "proj_anchor_hy4", "full_k1_hy4",
            "raw_hy3", "full_k1_hy3", "paw_hy3", "full_k2_ctrl",
        ],
    )
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--reverse", action="store_true")
    ap.add_argument("--max-turns", type=int, default=180)
    ap.add_argument("--timeout", type=int, default=1500)
    ap.add_argument("--image", default="deepseek-harness-zen:latest")
    ap.add_argument("--out-dir", type=Path, default=CONF_DIR / "runs/acl2027-diag16")
    ns = ap.parse_args()

    vcfg = configure_variant_hooks(ns.variant)
    base_creds = resolve_gateway_credentials("hy4", "hy4")
    creds = {**base_creds, "family": "hy4", "model": vcfg["model"]}
    image_id = resolve_image_id(ns.image)

    print(
        f"=== ACL 2027 Controlled Ablation: variant={ns.variant} | model={creds['model']} "
        f"| tasks={len(DIAG16_TASKS)} | workers={ns.workers} ===",
        flush=True,
    )
    task_list = list(reversed(DIAG16_TASKS)) if ns.reverse else list(DIAG16_TASKS)
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=ns.workers) as pool:
        futs = {
            pool.submit(
                run_one_diag_task,
                variant=ns.variant,
                vcfg=vcfg,
                tid=tid,
                creds=creds,
                image=ns.image,
                image_id=image_id,
                out_dir=ns.out_dir,
                max_turns=ns.max_turns,
                timeout_s=ns.timeout,
            ): tid
            for tid in task_list
        }
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            results.append(rec)
            b_cnt = sum(1 for r in results if r.get("passed"))
            p_sum = sum(float(r.get("final_score") or 0.0) for r in results)
            print(
                f"[{ns.variant} {idx}/{len(DIAG16_TASKS)}] tid={rec['task_id']} "
                f"status={rec['status']} score={rec.get('final_score',0)} passed={rec.get('passed',False)} "
                f"| running_bin={b_cnt}/{len(results)} ({b_cnt/len(results)*100:.1f}%) "
                f"running_part={p_sum/len(results)*100:.1f}%",
                flush=True,
            )

    b_tot = sum(1 for r in results if r.get("passed"))
    p_tot = sum(float(r.get("final_score") or 0.0) for r in results)
    summary = {
        "variant": ns.variant,
        "model": creds["model"],
        "tasks_total": len(DIAG16_TASKS),
        "binary_passed": b_tot,
        "binary_pct": round(b_tot / len(DIAG16_TASKS) * 100, 2),
        "partial_sum": round(p_tot, 4),
        "partial_pct": round(p_tot / len(DIAG16_TASKS) * 100, 2),
        "updated_at_utc": utc_now(),
    }
    sum_file = ns.out_dir / ns.variant / "summary.json"
    sum_file.parent.mkdir(parents=True, exist_ok=True)
    sum_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"=== FINISHED {ns.variant}: {json.dumps(summary)} ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
