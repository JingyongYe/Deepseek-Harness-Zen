#!/usr/bin/env python3
"""Master Statistical Aggregator & Integrity Verifier for Clean V2 Experiments.

Computes:
  1. Exact `bool(record["passed"])` binary accuracy (never `>= 0.999` float rounding) and
     partial-credit mean score across `osworld_v50` (N=50) and `osworld_v2_sys36` (N=36).
  2. 10,000-resample percentile bootstrap 95% CIs for both arm scores and paired differences (pp).
  3. Exact two-sided paired McNemar p-values, 50,000-draw paired permutation p-values, and
     step-down Holm-Bonferroni adjusted p-values across pre-specified ablation and baseline families.
  4. Strict dataset & container provenance checks: zero duplicate task_ids, exact task_id set equality
     across complete arms, single `image_id` across evaluated episodes, threshold-vs-passed audit,
     and actor-timeout sensitivity diagnostics.
"""
from __future__ import annotations

import datetime
import glob
import json
import math
import os
from pathlib import Path
import random
from typing import Any

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
BENCH_1210 = REPO_ROOT / "timeline-task/1210-benchmark"
RUNS_V2 = BENCH_1210 / "runs_clean_v2"
OUT_JSON = BENCH_1210 / "clean_v2_master_results.json"


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided paired McNemar test under Binomial(b + c, 0.5)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


def bootstrap_ci(vals: list[float], n_boot: int = 10000, seed: int = 2027) -> tuple[float, float]:
    if not vals:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(vals)
    means = []
    for _ in range(n_boot):
        s = sum(vals[rng.randrange(n)] for _ in range(n)) / n
        means.append(s * 100.0)
    means.sort()
    return round(means[int(0.025 * n_boot)], 2), round(means[int(0.975 * n_boot)], 2)


def paired_diff_bootstrap_ci(
    arm_vals: list[float],
    ref_vals: list[float],
    n_boot: int = 10000,
    seed: int = 2027,
) -> tuple[float, float]:
    """Paired bootstrap 95% CI on `(arm - ref)` in percentage points."""
    assert len(arm_vals) == len(ref_vals)
    if not arm_vals:
        return 0.0, 0.0
    diffs = [(a - b) * 100.0 for a, b in zip(arm_vals, ref_vals)]
    rng = random.Random(seed)
    n = len(diffs)
    means = []
    for _ in range(n_boot):
        s = sum(diffs[rng.randrange(n)] for _ in range(n)) / n
        means.append(s)
    means.sort()
    return round(means[int(0.025 * n_boot)], 2), round(means[int(0.975 * n_boot)], 2)


def paired_permutation_p(x: list[float], y: list[float], n_perm: int = 50000, seed: int = 2027) -> float:
    assert len(x) == len(y)
    diffs = [a - b for a, b in zip(x, y) if abs(a - b) > 1e-12]
    if not diffs:
        return 1.0
    obs = abs(sum(diffs))
    rng = random.Random(seed)
    extreme = 0
    for _ in range(n_perm):
        s = 0.0
        for d in diffs:
            s += d if (rng.getrandbits(1) == 1) else -d
        if abs(s) >= obs - 1e-12:
            extreme += 1
    return round((extreme + 1) / (n_perm + 1), 6)


def holm_bonferroni(p_map: dict[str, float]) -> dict[str, float]:
    """Step-down Holm-Bonferroni multiplicity adjustment."""
    m = len(p_map)
    if m == 0:
        return {}
    ordered = sorted(p_map.items(), key=lambda kv: kv[1])
    adj: dict[str, float] = {}
    running_max = 0.0
    for idx, (k, p) in enumerate(ordered):
        scaled = min(1.0, p * (m - idx))
        running_max = max(running_max, scaled)
        adj[k] = round(running_max, 6)
    return adj


def load_suite_records(suite: str) -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, Any]]:
    sp = RUNS_V2 / suite
    out: dict[str, dict[str, dict[str, Any]]] = {}
    duplicate_ids: list[str] = []
    threshold_discrepancies: list[dict[str, Any]] = []
    evaluated_image_ids: set[str] = set()

    if not sp.is_dir():
        return out, {}

    for arm in sorted(os.listdir(sp)):
        ep_glob = sorted(glob.glob(str(sp / arm / "episodes/*/record.json")))
        if not ep_glob:
            continue
        recs: dict[str, dict[str, Any]] = {}
        for fn in ep_glob:
            r = json.loads(Path(fn).read_text(encoding="utf-8"))
            tid = str(r["task_id"])
            if tid in recs:
                duplicate_ids.append(f"{arm}:{tid}")
            recs[tid] = r
            if r.get("status") == "evaluated" and r.get("image_id"):
                evaluated_image_ids.add(str(r["image_id"]))
            b_pass = bool(r.get("passed"))
            f_999 = float(r.get("final_score", 0.0) or 0.0) >= 0.999
            if b_pass != f_999:
                threshold_discrepancies.append(
                    {
                        "arm": arm,
                        "task_id": tid,
                        "passed": b_pass,
                        "final_score": float(r.get("final_score", 0.0) or 0.0),
                    }
                )
        out[arm] = recs

    if duplicate_ids:
        raise AssertionError(f"Duplicate task_ids in {suite}: {duplicate_ids}")

    integrity = {
        "duplicate_task_ids": len(duplicate_ids),
        "evaluated_image_ids": sorted(evaluated_image_ids),
        "single_image_verified": len(evaluated_image_ids) <= 1,
        "threshold_0999_vs_passed_discrepancies": threshold_discrepancies,
    }
    return out, integrity


def summarize_suite(
    suite: str,
    expected_n: int,
    ref_arms: list[str],
) -> dict[str, Any]:
    arms_data, integrity = load_suite_records(suite)

    complete_task_sets = [
        set(recs.keys())
        for recs in arms_data.values()
        if len(recs) == expected_n
    ]
    if complete_task_sets:
        canonical = complete_task_sets[0]
        for s in complete_task_sets[1:]:
            if s != canonical:
                raise AssertionError(f"Task-ID set mismatch across complete arms in {suite}")
        integrity["task_id_set_equal_across_complete_arms"] = True
        integrity["complete_arms_count"] = len(complete_task_sets)
    else:
        integrity["task_id_set_equal_across_complete_arms"] = False
        integrity["complete_arms_count"] = 0

    summary: dict[str, Any] = {
        "suite": suite,
        "expected_tasks": expected_n,
        "integrity_audit": integrity,
        "arms": {},
        "per_domain_binary_pct": {},
        "holm_adjusted_families": {},
    }

    for arm, recs in arms_data.items():
        tids = sorted(recs.keys())
        n = len(tids)
        errs = sum(1 for r in recs.values() if r.get("status") == "execution_error")
        # Strictly use `bool(r["passed"])` to match Eq. (1) conjunctive completion (`score == 1.0`)
        bins = [1.0 if bool(recs[t].get("passed")) else 0.0 for t in tids]
        scores = [float(recs[t].get("final_score", 0.0) or 0.0) for t in tids]
        bin_ci = bootstrap_ci(bins) if n == expected_n else (0.0, 0.0)
        mean_ci = bootstrap_ci(scores) if n == expected_n else (0.0, 0.0)
        avg_wall = sum(float(recs[t].get("wall_time_s", 0.0) or 0.0) for t in tids) / max(1, n)
        avg_ep_wall = sum(float(recs[t].get("episode_wall_time_s", recs[t].get("wall_time_s", 0.0)) or 0.0) for t in tids) / max(1, n)
        avg_tok = sum(int(recs[t].get("total_tokens", 0) or 0) for t in tids) / max(1, n)
        avg_vtok = sum(int(recs[t].get("verifier_total_tokens", 0) or 0) for t in tids) / max(1, n)

        actor_timeouts = sum(
            1 for t in tids
            if bool(recs[t].get("timed_out") or (recs[t].get("actor_result") or {}).get("timed_out"))
        )
        no_to_bins = [
            0.0 if bool(recs[t].get("timed_out") or (recs[t].get("actor_result") or {}).get("timed_out")) else bins[i]
            for i, t in enumerate(tids)
        ]
        no_to_scores = [
            0.0 if bool(recs[t].get("timed_out") or (recs[t].get("actor_result") or {}).get("timed_out")) else scores[i]
            for i, t in enumerate(tids)
        ]

        comparisons: dict[str, Any] = {}
        for ref in ref_arms:
            if ref in arms_data and ref != arm:
                ref_recs = arms_data[ref]
                shared = sorted(set(tids) & set(ref_recs.keys()))
                if shared:
                    arm_b_vec = [1.0 if bool(recs[t].get("passed")) else 0.0 for t in shared]
                    ref_b_vec = [1.0 if bool(ref_recs[t].get("passed")) else 0.0 for t in shared]
                    arm_s_vec = [float(recs[t].get("final_score", 0.0) or 0.0) for t in shared]
                    ref_s_vec = [float(ref_recs[t].get("final_score", 0.0) or 0.0) for t in shared]
                    b_ref = sum(1 for a_i, r_i in zip(arm_b_vec, ref_b_vec) if r_i > 0.5 and a_i < 0.5)
                    c_arm = sum(1 for a_i, r_i in zip(arm_b_vec, ref_b_vec) if r_i < 0.5 and a_i > 0.5)
                    p_mcn = mcnemar_exact(b_ref, c_arm)
                    p_perm = paired_permutation_p(ref_s_vec, arm_s_vec)
                    diff_bin_pp = round((sum(arm_b_vec) - sum(ref_b_vec)) / len(shared) * 100.0, 2)
                    diff_mean_pp = round((sum(arm_s_vec) - sum(ref_s_vec)) / len(shared) * 100.0, 2)
                    comparisons[f"vs_{ref}"] = {
                        "shared_n": len(shared),
                        "ref_only_wins": b_ref,
                        "arm_only_wins": c_arm,
                        "diff_binary_pp": diff_bin_pp,
                        "diff_binary_ci95": list(paired_diff_bootstrap_ci(arm_b_vec, ref_b_vec)),
                        "diff_mean_pp": diff_mean_pp,
                        "diff_mean_ci95": list(paired_diff_bootstrap_ci(arm_s_vec, ref_s_vec)),
                        "mcnemar_exact_p": round(p_mcn, 6),
                        "permutation_mean_p": p_perm,
                    }

        token_scope = "full_actor_plus_verifier"
        if arm == "zen_k1_hy4" and avg_vtok == 0:
            token_scope = "actor_plus_auditor_rollout_only_missing_separate_verifier_counter"
        elif arm == "zen_k2_hy4" and not any("all_candidates_total_tokens" in recs[t] for t in tids):
            token_scope = "selected_winning_track_only_k2"

        summary["arms"][arm] = {
            "tasks_completed": n,
            "complete": (n == expected_n and errs == 0),
            "execution_errors": errs,
            "binary_passed": int(sum(bins)),
            "binary_pct": round(sum(bins) / max(1, n) * 100.0, 2),
            "binary_ci95": list(bin_ci),
            "score_sum": round(sum(scores), 4),
            "mean_pct": round(sum(scores) / max(1, n) * 100.0, 2),
            "mean_ci95": list(mean_ci),
            "avg_wall_time_s": round(avg_wall, 1),
            "avg_episode_wall_time_s": round(avg_ep_wall, 1),
            "avg_total_tokens": int(round(avg_tok)),
            "avg_verifier_tokens": int(round(avg_vtok)),
            "token_accounting_scope": token_scope,
            "actor_timed_out_count": actor_timeouts,
            "strict_no_timeout_passed": int(sum(no_to_bins)),
            "strict_no_timeout_mean_pct": round(sum(no_to_scores) / max(1, n) * 100.0, 2),
            "paired_tests": comparisons,
        }

        if suite == "osworld_v50" and n == expected_n:
            dom_map: dict[str, list[tuple[bool, float]]] = {}
            for t in tids:
                dom = str(recs[t].get("domain") or "unknown")
                dom_map.setdefault(dom, []).append(
                    (bool(recs[t].get("passed")), float(recs[t].get("final_score", 0.0) or 0.0))
                )
            for dom, dvals in sorted(dom_map.items()):
                summary["per_domain_binary_pct"].setdefault(dom, {})[arm] = {
                    "n": len(dvals),
                    "binary_passed": sum(1 for p_flag, _ in dvals if p_flag),
                    "binary_pct": round(sum(1 for p_flag, _ in dvals if p_flag) / len(dvals) * 100.0, 2),
                    "mean_pct": round(sum(sc for _, sc in dvals) / len(dvals) * 100.0, 2),
                }

    # Step-down Holm-Bonferroni adjustment for baseline comparison family & ablation family
    primary_ref = "zen_k1_hy4" if suite == "osworld_v50" else "zen_proj_anchor_hy4"
    if primary_ref in summary["arms"]:
        base_arms = [
            "osworld_screen_hy4",
            "os_symphony_s3_hy4",
            "stateact_hy4",
            "openhands_codeact_hy4",
            "miniswe_hy4",
            "claude_vanilla_hy4",
            "codex_vanilla_hy4",
            "raw_shell_hy4",
        ]
        fam_mcn: dict[str, float] = {}
        fam_perm: dict[str, float] = {}
        for b_arm in base_arms:
            pt = summary["arms"].get(b_arm, {}).get("paired_tests", {}).get(f"vs_{primary_ref}")
            if pt:
                fam_mcn[b_arm] = float(pt["mcnemar_exact_p"])
                fam_perm[b_arm] = float(pt["permutation_mean_p"])
        summary["holm_adjusted_families"][f"baselines_vs_{primary_ref}"] = {
            "mcnemar_holm_p": holm_bonferroni(fam_mcn),
            "permutation_holm_p": holm_bonferroni(fam_perm),
        }

        abl_arms = [
            a for a in ["raw_shell_hy4", "zen_proj_only_hy4", "zen_proj_anchor_hy4", "zen_k1_hy4", "zen_k1_guarded_hy4", "zen_k2_hy4"]
            if a != primary_ref and a in summary["arms"]
        ]
        abl_mcn = {}
        abl_perm = {}
        for a_arm in abl_arms:
            pt = summary["arms"].get(a_arm, {}).get("paired_tests", {}).get(f"vs_{primary_ref}")
            if pt:
                abl_mcn[a_arm] = float(pt["mcnemar_exact_p"])
                abl_perm[a_arm] = float(pt["permutation_mean_p"])
        summary["holm_adjusted_families"][f"ablations_vs_{primary_ref}"] = {
            "mcnemar_holm_p": holm_bonferroni(abl_mcn),
            "permutation_holm_p": holm_bonferroni(abl_perm),
        }

    return summary


def main() -> int:
    master = {
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "osworld_v50": summarize_suite(
            "osworld_v50", 50, ["zen_k1_hy4", "zen_proj_anchor_hy4", "zen_k1_guarded_hy4", "zen_k1_guarded_hy3", "raw_shell_hy4"]
        ),
        "osworld_v2_sys36": summarize_suite(
            "osworld_v2_sys36", 36, ["zen_k2_hy4", "zen_proj_anchor_hy4", "zen_k1_guarded_hy4", "zen_k1_hy4", "raw_shell_hy4"]
        ),
    }
    OUT_JSON.write_text(json.dumps(master, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {OUT_JSON}")
    for s_key in ("osworld_v50", "osworld_v2_sys36"):
        s = master[s_key]
        print(f"\n=== {s_key} (expected={s['expected_tasks']}, integrity={s['integrity_audit']}) ===")
        for arm, m in sorted(s["arms"].items(), key=lambda kv: (-kv[1]["binary_pct"], -kv[1]["mean_pct"])):
            print(
                f"  {arm:24s} n={m['tasks_completed']:2d} ok={str(m['complete']):5s} "
                f"bin={m['binary_pct']:6.2f}% ({m['binary_passed']:2d}) CI={m['binary_ci95']} "
                f"mean={m['mean_pct']:6.2f}% CI={m['mean_ci95']} wall={m['avg_wall_time_s']:5.1f}s "
                f"tok={m['avg_total_tokens']/1000:7.1f}K to={m['actor_timed_out_count']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
