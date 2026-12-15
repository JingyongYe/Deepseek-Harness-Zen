#!/usr/bin/env python3
"""Controlled Equal-Budget Forked Verification Experiment (`OSWorld-Verified-50`, Pure `HY4`).

Directly tests whether handing an identical intermediate workspace over to a fresh-context
independent verifier outperforms continuing in the actor's own accumulated context under
strictly identical remaining wall-clock (`180 s`) and turn (`8 turns`) budgets:

  1. Base Checkpoint (`S0`): Run `Zen (Project + Anchor, auditor_creds=None)` for up to 68 turns /
     420 s until the actor proposes completion (`no tool_calls`) or hits the rollout cap.
  2. Byte-Identical Forking (BEFORE any Judge execution): Flush browser state and `docker commit`
     the live container into a temporary local image + clone `/tmp`, launching two isolated
     containers (`Fork A` and `Fork B`) from the exact same pre-judge state `S0`.
  3. Isolated Grading of `S0` (post-hoc telemetry on the original container, invisible to both forks).
  4. Fork A (`Same-Context Continuation`): Resume the actor's full dialogue history `messages_0`
     with a pre-locked self-review prompt for up to 8 turns / 180 s (`temperature=0.05`).
  5. Fork B (`Fresh-Context Independent Verify`): Run Zen's clean-context verifier (`Verify`, seeing
     only task instruction, pinned facts, watcher report `W(S0)`, and live container workspace, with
     pre-locked watcher-defect guard rollback) for the exact same up to 8 turns / 180 s.
  6. Isolated Grading of `Fork A` and `Fork B` with the unmodified `OSWorld` Judge, immediate removal
     of temporary fork images/containers, and paired repair/regression/McNemar/permutation summary.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import datetime
import glob
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from typing import Any
import uuid

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]
BENCH_REPO = REPO_ROOT / "benchmarks"
ZEN_REPO = REPO_ROOT / "DeepseekHarnessZen"
CONF_DIR = REPO_ROOT / "conference-submission"

for p in (SCRIPT_DIR, BENCH_REPO, BENCH_REPO / "src", ZEN_REPO):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_clean_ceteris_paribus_hy4 as ccp  # noqa: E402
import zen.agent.runner as zen_runner  # noqa: E402
from zen.agent.ensemble import select_and_repair_best_candidate  # noqa: E402
from zen.agent.recon import run_pre_exit_watcher  # noqa: E402
from adapters.osworld.adapter import load_osworld_369_catalog  # noqa: E402
from judges.osworld.judge import judge_osworld_task  # noqa: E402
from scripts.benchmarks.run_benchmark import resolve_gateway_credentials  # noqa: E402

OUT_DIR = SCRIPT_DIR.parent / "runs_equal_budget_fork_v50"
SUMMARY_JSON = SCRIPT_DIR.parent / "equal_budget_fork_verify_results.json"

SAME_CONTEXT_CONTINUATION_PROMPT = (
    "[Pre-Submission Review Window]\n"
    "Before final submission, carefully re-check every requirement in the Task Instruction against "
    "your workspace artifacts and active browser/application state using read-only inspection or "
    "concise Python `assert` checks. Fix any missing or defective detail you find, or reply concisely "
    "with no tool calls if everything is already verified complete."
)


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


def paired_permutation_p(x: list[float], y: list[float], n_perm: int = 50000, seed: int = 2027) -> float:
    diffs = [a - b for a, b in zip(x, y) if abs(a - b) > 1e-12]
    if not diffs:
        return 1.0
    obs = abs(sum(diffs))
    rng = random.Random(seed)
    extreme = 0
    for _ in range(n_perm):
        s = sum(d if (rng.getrandbits(1) == 1) else -d for d in diffs)
        if abs(s) >= obs - 1e-12:
            extreme += 1
    return round((extreme + 1) / (n_perm + 1), 6)


def paired_diff_bootstrap_ci(arm_vals: list[float], ref_vals: list[float], n_boot: int = 10000, seed: int = 2027) -> tuple[float, float]:
    if not arm_vals:
        return 0.0, 0.0
    diffs = [(a - b) * 100.0 for a, b in zip(arm_vals, ref_vals)]
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return round(means[int(0.025 * n_boot)], 2), round(means[int(0.975 * n_boot)], 2)


def _ignore_special_files(dirpath: str, names: list[str]) -> set[str]:
    import stat as _stat
    ignored: set[str] = set()
    for n in names:
        if n in {".X11-unix", ".XIM-unix"} or "Singleton" in n or n.endswith(".sock"):
            ignored.add(n)
            continue
        p = os.path.join(dirpath, n)
        try:
            st_mode = os.lstat(p).st_mode
            if _stat.S_ISSOCK(st_mode) or _stat.S_ISFIFO(st_mode):
                ignored.add(n)
        except OSError:
            ignored.add(n)
    return ignored


def _start_forked_container(snap_image: str, src_ctmp: Path, scratch_root: Path, prefix: str) -> tuple[str, Path, Path]:
    tmp_fork = Path(tempfile.mkdtemp(prefix=prefix, dir=scratch_root))
    ctmp_fork = tmp_fork / "ctmp"
    if src_ctmp.is_dir():
        shutil.copytree(src_ctmp, ctmp_fork, symlinks=True, ignore=_ignore_special_files, dirs_exist_ok=True)
    else:
        ctmp_fork.mkdir(parents=True, exist_ok=True)
    os.chmod(ctmp_fork, 0o1777)

    cname = re.sub(r"[^a-z0-9.-]+", "-", f"{prefix}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
    mounts = [
        "-v", f"{ctmp_fork}:/tmp",
        "-v", f"{ccp.NODE_REAL}:/opt/node:ro",
        "-v", f"{ZEN_REPO / 'zen'}:/opt/zen-root/zen:ro",
        "-v", f"{ZEN_REPO / 'zen/tools/browserd.py'}:/usr/lib/agentos/daemons/browserd/server.py:ro",
        "-v", f"{ZEN_REPO / 'zen/bin/zen-ctl'}:/usr/local/bin/zen-ctl:ro",
        "-v", f"{ZEN_REPO / 'zen/bin/zen-ctl'}:/usr/local/bin/zen_ctl:ro",
    ]
    subprocess.run(
        [
            "docker", "run", "-d", "--name", cname,
            "--cpus", "2.0", "--network", "bridge",
            "--add-host", "host.docker.internal:host-gateway",
            "--shm-size", "1g", *mounts,
            "--entrypoint", "/bin/sleep", snap_image, "infinity",
        ],
        check=True, capture_output=True, timeout=90,
    )
    # Clear stale Chromium SingletonLock symlinks from committed container image so forked browserd starts cleanly
    subprocess.run(
        [
            "docker", "exec", "-u", "0", cname, "/bin/sh", "-c",
            "rm -f /home/user/.config/chromium/Singleton* /home/user/.config/google-chrome/Singleton* /tmp/.X99-lock 2>/dev/null || true",
        ],
        capture_output=True, check=False, timeout=15,
    )
    return cname, tmp_fork, ctmp_fork


def _cleanup_fork(cname: str, tmp_dir: Path | None) -> None:
    if cname:
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False, timeout=25)
    if tmp_dir is not None and tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _detect_infeasible(cname: str, ar: dict[str, Any]) -> bool:
    _, out_inf, _ = ccp._docker_exec(
        cname,
        "test -s /home/user/.cache/zen/infeasible.json -o -s /tmp/zen_infeasible.json && echo ZEN_INF_YES || true",
        timeout_s=10,
    )
    return bool(
        "ZEN_INF_YES" in (out_inf or "")
        or ar.get("infeasible_declared")
        or ar.get("declared_infeasible")
        or re.match(r"^FAIL\b", str(ar.get("final_text") or "").strip())
    )


def run_fork_episode(
    *,
    tid: str,
    catalog: dict[str, Any],
    creds: dict[str, str],
    judge_creds: dict[str, str],
    image_id: str,
    scratch_root: Path,
    base_max_turns: int = 68,
    base_timeout_s: int = 420,
    fork_max_turns: int = 8,
    fork_timeout_s: int = 180,
    force_rerun: bool = False,
) -> dict[str, Any]:
    ep_dir = OUT_DIR / "episodes" / tid
    rec_f = ep_dir / "record.json"
    if not force_rerun and rec_f.is_file():
        try:
            cached = json.loads(rec_f.read_text(encoding="utf-8"))
            if cached.get("status") == "evaluated":
                return cached
        except Exception:
            pass
    ep_dir.mkdir(parents=True, exist_ok=True)

    ctx0: dict[str, Any] | None = None
    snap_image = f"zen-fork-{tid[:8].lower()}-{uuid.uuid4().hex[:6]}"
    cname_cont = ""
    cname_ver = ""
    tmp_cont: Path | None = None
    tmp_ver: Path | None = None

    try:
        # 1. Run base `Project + Anchor` rollout (no pre-exit gate)
        ctx0 = ccp.setup_clean_container(
            arm="zen_proj_anchor_hy4",
            bmark="osworld",
            tid=tid,
            catalog=catalog,
            creds=creds,
            judge_creds=judge_creds,
            image_id=image_id,
            scratch_root=scratch_root,
            ep_dir=ep_dir,
        )
        res0 = zen_runner.run_zen_agent_in_container(
            cname=ctx0["cname"],
            prompt_text=ctx0["prompt_text"],
            creds=creds,
            task_out=ctx0["tmp_ep"],
            timeout_s=base_timeout_s,
            default_workdir=ctx0["default_workdir"],
            max_turns=base_max_turns,
            enable_ask_user=False,
            enable_phase0_recon=True,
            auditor_creds=None,
            temperature=0.08,
            return_messages=True,
        )
        messages_0 = copy.deepcopy(res0.pop("_final_messages", []))
        pinned_0 = dict(res0.get("pinned_facts") or {})
        plan_0 = str(res0.get("plan_text") or "")
        inf_0 = _detect_infeasible(ctx0["cname"], res0)
        res0["infeasible_declared"] = inf_0
        res0["declared_infeasible"] = inf_0

        # Flush browser daemon state to disk before snapshot commit (avoid host-wide sync(2) stalls on CephFS)
        try:
            subprocess.run(
                ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", ctx0["cname"], "/usr/local/bin/zen-ctl", "mut", "web://active", '{"op":"flush"}'],
                capture_output=True, check=False, timeout=30,
            )
        except subprocess.TimeoutExpired:
            pass
        try:
            subprocess.run(["docker", "exec", "-u", "0", ctx0["cname"], "sync", "/home/user"], capture_output=True, check=False, timeout=45)
        except subprocess.TimeoutExpired:
            pass

        # 2. Commit snapshot image and spawn BOTH fork containers BEFORE Judge touches ctx0
        subprocess.run(["docker", "commit", ctx0["cname"], snap_image], check=True, capture_output=True, timeout=90)
        src_ctmp = ctx0["tmp_ep"] / "ctmp"
        cname_cont, tmp_cont, _ = _start_forked_container(snap_image, src_ctmp, scratch_root, f"fk-cont-{tid[:8]}-")
        cname_ver, tmp_ver, _ = _start_forked_container(snap_image, src_ctmp, scratch_root, f"fk-ver-{tid[:8]}-")

        # 3. Grade base checkpoint S0 on ctx0, then clean up ctx0 immediately
        j0 = judge_osworld_task(catalog["tasks"][tid], ctx0["cname"], res0, ctx0["tmp_ep"], image_id, judge_creds)
        s0_score = round(float(j0["score"]), 4)
        s0_passed = bool(j0["passed"])
        ccp.cleanup_env(ctx0)
        ctx0_workdir = ctx0["default_workdir"]
        ctx0_prompt = ctx0["prompt_text"]
        ctx0_pub = ctx0["public_task"]
        ctx0 = None

        # 4. Fork A: Same-Context Continuation (identical 8 turns / 180 s budget)
        cont_msgs = copy.deepcopy(messages_0)
        cont_msgs.append({"role": "user", "content": SAME_CONTEXT_CONTINUATION_PROMPT})
        res_cont = zen_runner.run_zen_agent_in_container(
            cname=cname_cont,
            prompt_text=ctx0_prompt,
            creds=creds,
            task_out=tmp_cont,
            timeout_s=fork_timeout_s,
            default_workdir=ctx0_workdir,
            max_turns=fork_max_turns,
            enable_ask_user=False,
            enable_phase0_recon=False,
            auditor_creds=None,
            temperature=0.05,
            initial_messages=cont_msgs,
            initial_pinned_facts=pinned_0,
            initial_plan_text=plan_0,
        )
        inf_cont = _detect_infeasible(cname_cont, res_cont)
        res_cont["infeasible_declared"] = inf_cont
        res_cont["declared_infeasible"] = inf_cont
        j_cont = judge_osworld_task(catalog["tasks"][tid], cname_cont, res_cont, tmp_cont, image_id, judge_creds)
        cont_score = round(float(j_cont["score"]), 4)
        cont_passed = bool(j_cont["passed"])

        # 5. Fork B: Fresh-Context Independent Verify (identical 8 turns / 180 s budget + watcher rollback guard)
        t_v0 = time.monotonic()
        w_before = run_pre_exit_watcher(cname_ver, default_workdir=ctx0_workdir)
        defects_before = ccp._watcher_defect_score(w_before)
        bak_tar = tmp_ver / "pre_verify_guard.tar"
        subprocess.run(
            ["docker", "exec", "-u", "0", cname_ver, "tar", "-cf", "/tmp/_zen_guard.tar", "--ignore-failed-read", "/home/user", "/workspace"],
            capture_output=True, check=False, timeout=30,
        )
        subprocess.run(["docker", "cp", f"{cname_ver}:/tmp/_zen_guard.tar", str(bak_tar)], capture_output=True, check=False, timeout=30)
        subprocess.run(["docker", "exec", "-u", "0", cname_ver, "rm", "-f", "/tmp/_zen_guard.tar"], capture_output=True, check=False, timeout=10)

        ctx_ver = {
            "label": "A",
            "cname": cname_ver,
            "tmp_ep": tmp_ver,
            "public_task": ctx0_pub,
            "prompt_text": ctx0_prompt,
            "default_workdir": ctx0_workdir,
            "agent_res": copy.deepcopy(res0),
            "watch_report": w_before,
        }
        v_acc = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "turns": 0}
        ccp._EXTRA_USAGE_TLS.acc = v_acc
        try:
            select_and_repair_best_candidate(
                cands={"A": ctx_ver},
                verifier_creds=creds,
                fallback_creds=creds,
                max_verifier_turns=fork_max_turns,
                verifier_timeout_s=fork_timeout_s,
                verify_single=True,
            )
        finally:
            ccp._EXTRA_USAGE_TLS.acc = None

        w_after = run_pre_exit_watcher(cname_ver, default_workdir=ctx0_workdir)
        rolled_back = False
        if bak_tar.is_file() and ccp._watcher_defect_score(w_after) > defects_before:
            rolled_back = True
            subprocess.run(["docker", "cp", str(bak_tar), f"{cname_ver}:/tmp/_zen_guard.tar"], capture_output=True, check=False, timeout=30)
            subprocess.run(["docker", "exec", "-u", "0", cname_ver, "tar", "-xf", "/tmp/_zen_guard.tar", "-C", "/"], capture_output=True, check=False, timeout=30)
            subprocess.run(["docker", "exec", "-u", "0", cname_ver, "rm", "-f", "/tmp/_zen_guard.tar"], capture_output=True, check=False, timeout=10)
        bak_tar.unlink(missing_ok=True)
        ver_wall_s = round(time.monotonic() - t_v0, 2)

        ar_ver = copy.deepcopy(res0)
        inf_ver = _detect_infeasible(cname_ver, ar_ver)
        ar_ver["infeasible_declared"] = inf_ver
        ar_ver["declared_infeasible"] = inf_ver
        j_ver = judge_osworld_task(catalog["tasks"][tid], cname_ver, ar_ver, tmp_ver, image_id, judge_creds)
        ver_score = round(float(j_ver["score"]), 4)
        ver_passed = bool(j_ver["passed"])

        rec = {
            "suite": "osworld_v50_equal_budget_fork",
            "task_id": tid,
            "domain": catalog["tasks"][tid].get("domain", "unknown"),
            "status": "evaluated",
            "model": creds.get("model", "hy4"),
            "image_id": image_id,
            "budget_spec": {
                "base_max_turns": base_max_turns,
                "base_timeout_s": base_timeout_s,
                "fork_max_turns": fork_max_turns,
                "fork_timeout_s": fork_timeout_s,
            },
            "base_s0": {
                "passed": s0_passed,
                "score": s0_score,
                "turns": int(res0.get("turns") or 0),
                "total_tokens": int(res0.get("total_tokens") or 0),
                "wall_time_s": float(res0.get("wall_time_s") or 0.0),
                "timed_out": bool(res0.get("timed_out")),
            },
            "same_context_continuation": {
                "passed": cont_passed,
                "score": cont_score,
                "extra_turns": int(res_cont.get("turns") or 0),
                "extra_tokens": int(res_cont.get("total_tokens") or 0),
                "extra_wall_time_s": float(res_cont.get("wall_time_s") or 0.0),
                "delta_binary": int(cont_passed) - int(s0_passed),
                "delta_score": round(cont_score - s0_score, 4),
            },
            "fresh_context_verify": {
                "passed": ver_passed,
                "score": ver_score,
                "extra_turns": int(v_acc["turns"]),
                "extra_tokens": int(v_acc["total_tokens"]),
                "extra_wall_time_s": ver_wall_s,
                "watcher_defects_before": defects_before,
                "watcher_rolled_back": rolled_back,
                "delta_binary": int(ver_passed) - int(s0_passed),
                "delta_score": round(ver_score - s0_score, 4),
            },
            "recorded_at_utc": utc_now(),
        }
        rec_f.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return rec

    except Exception as exc:
        err_rec = {
            "suite": "osworld_v50_equal_budget_fork",
            "task_id": tid,
            "status": "execution_error",
            "error": str(exc),
            "traceback": traceback.format_exc()[-1500:],
            "recorded_at_utc": utc_now(),
        }
        rec_f.write_text(json.dumps(err_rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return err_rec
    finally:
        if ctx0 is not None:
            ccp.cleanup_env(ctx0)
        if cname_cont or tmp_cont is not None:
            _cleanup_fork(cname_cont, tmp_cont)
        if cname_ver or tmp_ver is not None:
            _cleanup_fork(cname_ver, tmp_ver)
        subprocess.run(["docker", "rmi", "-f", snap_image], capture_output=True, check=False, timeout=30)


def summarize_fork_results() -> dict[str, Any]:
    files = sorted(glob.glob(str(OUT_DIR / "episodes/*/record.json")))
    recs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in files]
    ev = [r for r in recs if r.get("status") == "evaluated"]
    n = len(ev)
    if n == 0:
        return {"tasks_evaluated": 0}

    s0_b = [1.0 if r["base_s0"]["passed"] else 0.0 for r in ev]
    s0_s = [float(r["base_s0"]["score"]) for r in ev]
    ct_b = [1.0 if r["same_context_continuation"]["passed"] else 0.0 for r in ev]
    ct_s = [float(r["same_context_continuation"]["score"]) for r in ev]
    vr_b = [1.0 if r["fresh_context_verify"]["passed"] else 0.0 for r in ev]
    vr_s = [float(r["fresh_context_verify"]["score"]) for r in ev]

    cont_repairs = sum(1 for a, b in zip(s0_b, ct_b) if a < 0.5 and b > 0.5)
    cont_regress = sum(1 for a, b in zip(s0_b, ct_b) if a > 0.5 and b < 0.5)
    ver_repairs = sum(1 for a, b in zip(s0_b, vr_b) if a < 0.5 and b > 0.5)
    ver_regress = sum(1 for a, b in zip(s0_b, vr_b) if a > 0.5 and b < 0.5)

    ver_only_wins = sum(1 for c_i, v_i in zip(ct_b, vr_b) if v_i > 0.5 and c_i < 0.5)
    cont_only_wins = sum(1 for c_i, v_i in zip(ct_b, vr_b) if c_i > 0.5 and v_i < 0.5)

    summary = {
        "generated_at_utc": utc_now(),
        "suite": "osworld_v50_equal_budget_fork",
        "tasks_evaluated": n,
        "execution_errors": len(recs) - n,
        "budget_spec": ev[0].get("budget_spec", {}),
        "base_checkpoint_s0": {
            "binary_passed": int(sum(s0_b)),
            "binary_pct": round(sum(s0_b) / n * 100.0, 2),
            "mean_pct": round(sum(s0_s) / n * 100.0, 2),
            "avg_tokens": int(round(sum(r["base_s0"]["total_tokens"] for r in ev) / n)),
            "avg_wall_s": round(sum(r["base_s0"]["wall_time_s"] for r in ev) / n, 1),
        },
        "same_context_continuation": {
            "binary_passed": int(sum(ct_b)),
            "binary_pct": round(sum(ct_b) / n * 100.0, 2),
            "mean_pct": round(sum(ct_s) / n * 100.0, 2),
            "repairs_0_to_1": cont_repairs,
            "regressions_1_to_0": cont_regress,
            "net_binary_change": cont_repairs - cont_regress,
            "delta_mean_pp_vs_s0": round((sum(ct_s) - sum(s0_s)) / n * 100.0, 2),
            "avg_extra_tokens": int(round(sum(r["same_context_continuation"]["extra_tokens"] for r in ev) / n)),
            "avg_extra_turns": round(sum(r["same_context_continuation"]["extra_turns"] for r in ev) / n, 2),
            "avg_extra_wall_s": round(sum(r["same_context_continuation"]["extra_wall_time_s"] for r in ev) / n, 1),
        },
        "fresh_context_verify": {
            "binary_passed": int(sum(vr_b)),
            "binary_pct": round(sum(vr_b) / n * 100.0, 2),
            "mean_pct": round(sum(vr_s) / n * 100.0, 2),
            "repairs_0_to_1": ver_repairs,
            "regressions_1_to_0": ver_regress,
            "net_binary_change": ver_repairs - ver_regress,
            "delta_mean_pp_vs_s0": round((sum(vr_s) - sum(s0_s)) / n * 100.0, 2),
            "avg_extra_tokens": int(round(sum(r["fresh_context_verify"]["extra_tokens"] for r in ev) / n)),
            "avg_extra_turns": round(sum(r["fresh_context_verify"]["extra_turns"] for r in ev) / n, 2),
            "avg_extra_wall_s": round(sum(r["fresh_context_verify"]["extra_wall_time_s"] for r in ev) / n, 1),
            "watcher_rollbacks": sum(1 for r in ev if r["fresh_context_verify"].get("watcher_rolled_back")),
        },
        "paired_verify_vs_continuation": {
            "verify_only_wins": ver_only_wins,
            "continuation_only_wins": cont_only_wins,
            "diff_binary_pp": round((sum(vr_b) - sum(ct_b)) / n * 100.0, 2),
            "diff_binary_ci95": list(paired_diff_bootstrap_ci(vr_b, ct_b)),
            "diff_mean_pp": round((sum(vr_s) - sum(ct_s)) / n * 100.0, 2),
            "diff_mean_ci95": list(paired_diff_bootstrap_ci(vr_s, ct_s)),
            "mcnemar_exact_p": round(mcnemar_exact(cont_only_wins, ver_only_wins), 6),
            "permutation_mean_p": paired_permutation_p(ct_s, vr_s),
        },
    }
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--model", default="hy4")
    ap.add_argument("--image", default="deepseek-harness-zen:latest")
    ap.add_argument("--task-ids", nargs="*", default=None)
    ap.add_argument("--force-rerun", action="store_true")
    args = ap.parse_args()

    creds = resolve_gateway_credentials(family="hy4", model=args.model)
    judge_creds = resolve_gateway_credentials(family="hy4", model="hy4")
    image_id = ccp.resolve_image_id(args.image)
    catalog = load_osworld_369_catalog()

    # Load exact 50 deterministic task IDs of OSWorld-Verified-50 from clean_v2 archive
    v50_files = sorted(glob.glob(str(SCRIPT_DIR.parent / "runs_clean_v2/osworld_v50/zen_proj_anchor_hy4/episodes/*/record.json")))
    task_ids = [json.loads(Path(f).read_text(encoding="utf-8"))["task_id"] for f in v50_files]
    if args.task_ids:
        wanted = set(args.task_ids)
        task_ids = [t for t in task_ids if t in wanted]

    scratch_root = Path("/var/tmp/zen-fork-scratch")
    scratch_root.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[FORK-EXP] Running {len(task_ids)} tasks on {image_id[:19]} | workers={args.workers} | model={args.model}", flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {
            pool.submit(
                run_fork_episode,
                tid=tid,
                catalog=catalog,
                creds=creds,
                judge_creds=judge_creds,
                image_id=image_id,
                scratch_root=scratch_root,
                force_rerun=args.force_rerun,
            ): tid
            for tid in task_ids
        }
        for fut in as_completed(futs):
            tid = futs[fut]
            rec = fut.result()
            done += 1
            if rec.get("status") == "evaluated":
                s0 = rec["base_s0"]["score"]
                sc = rec["same_context_continuation"]["score"]
                sv = rec["fresh_context_verify"]["score"]
                print(f"  [{done}/{len(task_ids)}] tid={tid[:8]} S0={s0:.2f} -> Cont={sc:.2f} (tok={rec['same_context_continuation']['extra_tokens']}) | Verify={sv:.2f} (tok={rec['fresh_context_verify']['extra_tokens']})", flush=True)
            else:
                print(f"  [{done}/{len(task_ids)}] tid={tid[:8]} ERROR: {rec.get('error')}", flush=True)
            summarize_fork_results()

    final_s = summarize_fork_results()
    print("=== EQUAL-BUDGET FORK VERIFICATION SUMMARY ===", flush=True)
    print(json.dumps(final_s, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
