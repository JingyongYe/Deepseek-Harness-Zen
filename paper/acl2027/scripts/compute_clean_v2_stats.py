#!/usr/bin/env python3
"""Master Statistical Aggregator & Provenance Verifier for Clean V2 Controlled Suites.

Computes and binds every number in Table 2, Table 5, Figure 4, and Appendix Tables 9–11:
  1. Strict `bool(record["passed"])` binary completion (never `>= 0.999` float rounding) and
     partial-credit mean score across `osworld_v50` (N=50) and `osworld_v2_sys36` (N=36).
  2. Exact task-arm accounting: 1,390 total task-arm combinations = 1,360 evaluated container
     runs (850 on `Ver-50` + 510 on `Sys36`) + 30 symmetric CPU/OpenGL-blocked slots (`033, 048`
     across 15 `Sys36` arms).
  3. Token metering coverage (`metered_token_episodes / evaluated_episodes`, separating missing
     CLI telemetry events `total_tokens == 0` on `Codex CLI` / `Claude Code` from metered means),
     `zen_ctl` invocation coverage on outer-tool arms, `config_sha256` receipt coverage, and
     observed wall-clock bounds.
  4. Paired tests against fixed reference arms (`zen_proj_anchor_hy4` [A2], `raw_shell_hy4` [A0],
     `zen_proj_only_hy4` [A1], `zen_k1_hy4` [A3a], `zen_k1_guarded_hy4` [A3b], `zen_k2_hy4` [A3c]),
     with step-down Holm-Bonferroni adjustments strictly bound to identical reference arms and
     endpoint metrics across both suites (`external7_vs_A2`, `all8_vs_A2`, `zen_variants_vs_A0`).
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


def _has_zen_ctl_call(r: dict[str, Any]) -> bool:
    zc = r.get("zen_ctl_calls")
    if isinstance(zc, int):
        return zc > 0
    if isinstance(zc, list):
        return len(zc) > 0
    return bool(zc)


def load_suite_records(suite: str) -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, Any]]:
    sp = RUNS_V2 / suite
    out: dict[str, dict[str, dict[str, Any]]] = {}
    duplicate_ids: list[str] = []
    threshold_discrepancies: list[dict[str, Any]] = []
    evaluated_image_ids: set[str] = set()
    total_combinations = 0
    total_evaluated = 0
    total_blocked = 0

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
            total_combinations += 1
            st = str(r.get("status") or "")
            if st == "evaluated":
                total_evaluated += 1
                if r.get("image_id"):
                    evaluated_image_ids.add(str(r["image_id"]))
            elif st.startswith("blocked"):
                total_blocked += 1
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
        "total_task_arm_combinations": total_combinations,
        "evaluated_container_episodes": total_evaluated,
        "symmetric_blocked_slots": total_blocked,
        "evaluated_image_ids": sorted(evaluated_image_ids),
        "single_image_verified": len(evaluated_image_ids) <= 1,
        "threshold_0999_vs_passed_discrepancies": threshold_discrepancies,
    }
    return out, integrity


def _build_holm_family(
    arms_summary: dict[str, Any],
    candidate_arms: list[str],
    ref_arm: str,
) -> dict[str, Any]:
    fam_mcn: dict[str, float] = {}
    fam_perm: dict[str, float] = {}
    for arm_name in candidate_arms:
        if arm_name == ref_arm or arm_name not in arms_summary:
            continue
        pt = arms_summary[arm_name].get("paired_tests", {}).get(f"vs_{ref_arm}")
        if pt:
            fam_mcn[arm_name] = float(pt["mcnemar_exact_p"])
            fam_perm[arm_name] = float(pt["permutation_mean_p"])
    return {
        "reference_arm": ref_arm,
        "family_size": len(fam_mcn),
        "members": list(fam_mcn.keys()),
        "mcnemar_holm_p": holm_bonferroni(fam_mcn),
        "permutation_holm_p": holm_bonferroni(fam_perm),
    }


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
        "executable_tasks": 34 if suite == "osworld_v2_sys36" else expected_n,
        "integrity_audit": integrity,
        "arms": {},
        "per_domain_binary_pct": {},
        "holm_adjusted_families": {},
    }

    for arm, recs in arms_data.items():
        tids = sorted(recs.keys())
        n = len(tids)
        errs = sum(1 for r in recs.values() if r.get("status") == "execution_error")
        ev_tids = [t for t in tids if recs[t].get("status") == "evaluated"]
        n_ev = len(ev_tids)
        bins = [1.0 if bool(recs[t].get("passed")) else 0.0 for t in tids]
        scores = [float(recs[t].get("final_score", 0.0) or 0.0) for t in tids]
        bin_ci = bootstrap_ci(bins) if n == expected_n else (0.0, 0.0)
        mean_ci = bootstrap_ci(scores) if n == expected_n else (0.0, 0.0)
        avg_wall = sum(float(recs[t].get("wall_time_s", 0.0) or 0.0) for t in tids) / max(1, n)
        avg_ep_wall = sum(float(recs[t].get("episode_wall_time_s", recs[t].get("wall_time_s", 0.0)) or 0.0) for t in tids) / max(1, n)
        max_wall = max([float(recs[t].get("wall_time_s", 0.0) or 0.0) for t in ev_tids] or [0.0])

        avg_tok_all = sum(int(recs[t].get("total_tokens", 0) or 0) for t in tids) / max(1, n)
        metered_tids = [t for t in ev_tids if int(recs[t].get("total_tokens", 0) or 0) > 0]
        zero_tok_ev = n_ev - len(metered_tids)
        avg_metered_tok = (
            sum(int(recs[t].get("total_tokens", 0) or 0) for t in metered_tids) / len(metered_tids)
            if metered_tids else 0.0
        )
        avg_vtok = sum(int(recs[t].get("verifier_total_tokens", 0) or 0) for t in tids) / max(1, n)
        zen_ctl_ep_cnt = sum(1 for t in ev_tids if _has_zen_ctl_call(recs[t]))
        cfg_sha_cnt = sum(1 for t in tids if recs[t].get("config_sha256"))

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
        elif zero_tok_ev > 0:
            token_scope = f"cli_telemetry_partial_{len(metered_tids)}_of_{n_ev}_evaluated"

        exec_n = 34 if suite == "osworld_v2_sys36" else max(1, n_ev)
        summary["arms"][arm] = {
            "tasks_completed": n,
            "evaluated_episodes": n_ev,
            "complete": (n == expected_n and errs == 0),
            "execution_errors": errs,
            "binary_passed": int(sum(bins)),
            "binary_pct": round(sum(bins) / max(1, n) * 100.0, 2),
            "exec_binary_pct": round(sum(bins) / exec_n * 100.0, 2),
            "binary_ci95": list(bin_ci),
            "score_sum": round(sum(scores), 4),
            "mean_pct": round(sum(scores) / max(1, n) * 100.0, 2),
            "exec_mean_pct": round(sum(scores) / exec_n * 100.0, 2),
            "mean_ci95": list(mean_ci),
            "avg_wall_time_s": round(avg_wall, 1),
            "avg_episode_wall_time_s": round(avg_ep_wall, 1),
            "observed_max_wall_s": round(max_wall, 1),
            "avg_total_tokens": int(round(avg_tok_all)),
            "avg_metered_tokens": int(round(avg_metered_tok)),
            "metered_token_episodes": len(metered_tids),
            "zero_token_evaluated_episodes": zero_tok_ev,
            "avg_verifier_tokens": int(round(avg_vtok)),
            "token_accounting_scope": token_scope,
            "zen_ctl_active_episodes": zen_ctl_ep_cnt,
            "config_sha256_episodes": cfg_sha_cnt,
            "actor_timed_out_count": actor_timeouts,
            "strict_no_timeout_passed": int(sum(no_to_bins)),
            "strict_no_timeout_binary_pct": round(sum(no_to_bins) / max(1, n) * 100.0, 2),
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

    external7 = [
        "os_symphony_s3_hy4",
        "openhands_codeact_hy4",
        "osworld_screen_hy4",
        "miniswe_hy4",
        "codex_vanilla_hy4",
        "claude_vanilla_hy4",
        "stateact_hy4",
    ]
    all8 = external7 + ["raw_shell_hy4"]
    zen_variants = [
        "zen_proj_only_hy4",
        "zen_proj_anchor_hy4",
        "zen_k1_hy4",
        "zen_k1_guarded_hy4",
        "zen_k2_hy4",
    ]

    # Bind Holm families identically across BOTH suites to `zen_proj_anchor_hy4` (A2) and `raw_shell_hy4` (A0)
    if "zen_proj_anchor_hy4" in summary["arms"]:
        summary["holm_adjusted_families"]["external7_vs_zen_proj_anchor_hy4"] = _build_holm_family(
            summary["arms"], external7, "zen_proj_anchor_hy4"
        )
        summary["holm_adjusted_families"]["all8_vs_zen_proj_anchor_hy4"] = _build_holm_family(
            summary["arms"], all8, "zen_proj_anchor_hy4"
        )
        summary["holm_adjusted_families"]["ablations_vs_zen_proj_anchor_hy4"] = _build_holm_family(
            summary["arms"], ["raw_shell_hy4"] + zen_variants, "zen_proj_anchor_hy4"
        )
    if "raw_shell_hy4" in summary["arms"]:
        summary["holm_adjusted_families"]["zen_variants_vs_raw_shell_hy4"] = _build_holm_family(
            summary["arms"], zen_variants, "raw_shell_hy4"
        )

    return summary


def main() -> int:
    ref_list_v50 = [
        "zen_proj_anchor_hy4",
        "zen_proj_only_hy4",
        "zen_k1_hy4",
        "zen_k1_guarded_hy4",
        "zen_k1_guarded_hy3",
        "raw_shell_hy4",
    ]
    ref_list_s36 = [
        "zen_proj_anchor_hy4",
        "zen_proj_only_hy4",
        "zen_k2_hy4",
        "zen_k1_guarded_hy4",
        "zen_k1_hy4",
        "raw_shell_hy4",
    ]
    v50 = summarize_suite("osworld_v50", 50, ref_list_v50)
    s36 = summarize_suite("osworld_v2_sys36", 36, ref_list_s36)
    master = {
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totals": {
            "total_arms": len(v50["arms"]) + len(s36["arms"]),
            "total_task_arm_combinations": (
                v50["integrity_audit"]["total_task_arm_combinations"]
                + s36["integrity_audit"]["total_task_arm_combinations"]
            ),
            "evaluated_container_episodes": (
                v50["integrity_audit"]["evaluated_container_episodes"]
                + s36["integrity_audit"]["evaluated_container_episodes"]
            ),
            "symmetric_blocked_slots": (
                v50["integrity_audit"]["symmetric_blocked_slots"]
                + s36["integrity_audit"]["symmetric_blocked_slots"]
            ),
        },
        "osworld_v50": v50,
        "osworld_v2_sys36": s36,
    }
    OUT_JSON.write_text(json.dumps(master, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {OUT_JSON}")
    print("Totals:", json.dumps(master["totals"]))
    for sname in ("osworld_v50", "osworld_v2_sys36"):
        s = master[sname]
        print(f"\n=== {sname} ===")
        print("  Holm external7_vs_A2:", json.dumps(s["holm_adjusted_families"]["external7_vs_zen_proj_anchor_hy4"]))
        print("  Holm all8_vs_A2     :", json.dumps(s["holm_adjusted_families"]["all8_vs_zen_proj_anchor_hy4"]))
        print("  Holm zen_vs_A0      :", json.dumps(s["holm_adjusted_families"]["zen_variants_vs_raw_shell_hy4"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
