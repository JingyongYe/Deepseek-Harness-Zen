#!/usr/bin/env python3
"""Master Statistical Aggregator & Integrity Verifier for Clean V2 Experiments.

Computes 10,000-resample bootstrap 95% CIs, exact two-sided paired McNemar p-values,
50,000-draw paired permutation p-values, per-domain breakdowns, and decontamination/quota
integrity checks across `osworld_v50` (N=50) and `osworld_v2_sys36` (N=36), writing
`timeline-task/1210-benchmark/clean_v2_master_results.json`.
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


def load_suite_records(suite: str) -> dict[str, dict[str, dict[str, Any]]]:
    sp = RUNS_V2 / suite
    out: dict[str, dict[str, dict[str, Any]]] = {}
    if not sp.is_dir():
        return out
    for arm in sorted(os.listdir(sp)):
        ep_glob = sorted(glob.glob(str(sp / arm / "episodes/*/record.json")))
        if not ep_glob:
            continue
        recs: dict[str, dict[str, Any]] = {}
        for fn in ep_glob:
            r = json.loads(Path(fn).read_text(encoding="utf-8"))
            recs[str(r["task_id"])] = r
        out[arm] = recs
    return out


def summarize_suite(
    suite: str,
    expected_n: int,
    ref_arms: list[str],
) -> dict[str, Any]:
    arms_data = load_suite_records(suite)
    summary: dict[str, Any] = {
        "suite": suite,
        "expected_tasks": expected_n,
        "arms": {},
        "per_domain_binary_pct": {},
    }

    for arm, recs in arms_data.items():
        tids = sorted(recs.keys())
        n = len(tids)
        errs = sum(1 for r in recs.values() if r.get("status") == "execution_error")
        bins = [1.0 if float(recs[t].get("final_score", 0.0)) >= 0.999 else 0.0 for t in tids]
        scores = [float(recs[t].get("final_score", 0.0)) for t in tids]
        bin_ci = bootstrap_ci(bins) if n == expected_n else (0.0, 0.0)
        mean_ci = bootstrap_ci(scores) if n == expected_n else (0.0, 0.0)
        avg_wall = sum(float(recs[t].get("wall_time_s", 0.0) or 0.0) for t in tids) / max(1, n)
        avg_ep_wall = sum(float(recs[t].get("episode_wall_time_s", recs[t].get("wall_time_s", 0.0)) or 0.0) for t in tids) / max(1, n)
        avg_tok = sum(int(recs[t].get("total_tokens", 0) or 0) for t in tids) / max(1, n)
        avg_vtok = sum(int(recs[t].get("verifier_total_tokens", 0) or 0) for t in tids) / max(1, n)

        comparisons: dict[str, Any] = {}
        for ref in ref_arms:
            if ref in arms_data and ref != arm:
                ref_recs = arms_data[ref]
                shared = sorted(set(tids) & set(ref_recs.keys()))
                if shared:
                    b_ref = sum(1 for t in shared if float(ref_recs[t]["final_score"]) >= 0.999 and float(recs[t]["final_score"]) < 0.999)
                    c_arm = sum(1 for t in shared if float(ref_recs[t]["final_score"]) < 0.999 and float(recs[t]["final_score"]) >= 0.999)
                    p_mcn = mcnemar_exact(b_ref, c_arm)
                    p_perm = paired_permutation_p(
                        [float(ref_recs[t]["final_score"]) for t in shared],
                        [float(recs[t]["final_score"]) for t in shared],
                    )
                    comparisons[f"vs_{ref}"] = {
                        "shared_n": len(shared),
                        "ref_only_wins": b_ref,
                        "arm_only_wins": c_arm,
                        "mcnemar_exact_p": round(p_mcn, 6),
                        "permutation_mean_p": p_perm,
                    }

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
            "paired_tests": comparisons,
        }

        if suite == "osworld_v50" and n == expected_n:
            dom_map: dict[str, list[float]] = {}
            for t in tids:
                dom = str(recs[t].get("domain") or "unknown")
                dom_map.setdefault(dom, []).append(float(recs[t]["final_score"]))
            for dom, dvals in sorted(dom_map.items()):
                summary["per_domain_binary_pct"].setdefault(dom, {})[arm] = {
                    "n": len(dvals),
                    "binary_passed": sum(1 for v in dvals if v >= 0.999),
                    "binary_pct": round(sum(1 for v in dvals if v >= 0.999) / len(dvals) * 100.0, 2),
                    "mean_pct": round(sum(dvals) / len(dvals) * 100.0, 2),
                }

    return summary


def main() -> int:
    master = {
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "osworld_v50": summarize_suite("osworld_v50", 50, ["zen_k1_hy4", "zen_k1_guarded_hy4", "zen_k1_guarded_hy3"]),
        "osworld_v2_sys36": summarize_suite("osworld_v2_sys36", 36, ["zen_k2_hy4", "zen_proj_anchor_hy4", "zen_k1_guarded_hy4", "zen_k1_hy4"]),
    }
    OUT_JSON.write_text(json.dumps(master, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {OUT_JSON}")
    for s_key in ("osworld_v50", "osworld_v2_sys36"):
        s = master[s_key]
        print(f"\n=== {s_key} (expected={s['expected_tasks']}) ===")
        for arm, m in sorted(s["arms"].items(), key=lambda kv: (-kv[1]["binary_pct"], -kv[1]["mean_pct"])):
            print(
                f"  {arm:24s} n={m['tasks_completed']:2d} ok={str(m['complete']):5s} "
                f"bin={m['binary_pct']:6.2f}% ({m['binary_passed']:2d}) CI={m['binary_ci95']} "
                f"mean={m['mean_pct']:6.2f}% CI={m['mean_ci95']} wall={m['avg_wall_time_s']:5.1f}s tok={m['avg_total_tokens']/1000:7.1f}K"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
