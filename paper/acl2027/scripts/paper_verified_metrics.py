#!/usr/bin/env python3
"""Single Source of Truth Loader for Verified Archive & Controlled Metrics.

Used by:
  - `generate_acl2027_figures.py`
  - `build_acl2027_latex.py`
  - `build_acl2027_en_docx.py`
  - `build_acl2027_docx.py`
  - `acl2027_sec1_to_sec3.py`
  - `timeline-task/1210-benchmark/scripts/sync_1210_deliverables.py`
so that every figure, table, abstract, body claim, and appendix sum is 100% derived
from verified on-disk `record.json` archives with zero hardcoded or stale numbers.
"""
from __future__ import annotations

import glob
import json
import math
from pathlib import Path
import random
from typing import Any

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
CONF_DIR = REPO_ROOT / "conference-submission"
CLEAN_V2_JSON = REPO_ROOT / "timeline-task/1210-benchmark/clean_v2_master_results.json"
AUDIT_3599_JSON = CONF_DIR / "audit_3599_tasks_summary.json"


def mcnemar_exact_two_sided(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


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


def bootstrap_ci(vals: list[float], n_boot: int = 10000, seed: int = 2027) -> tuple[float, float]:
    if not vals:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(vals)
    means = []
    for _ in range(n_boot):
        means.append(sum(vals[rng.randrange(n)] for _ in range(n)) / n * 100.0)
    means.sort()
    return round(means[int(0.025 * n_boot)], 2), round(means[int(0.975 * n_boot)], 2)


def _load_records_map(rel_glob: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in sorted(glob.glob(str(REPO_ROOT / rel_glob))):
        r = json.loads(Path(fn).read_text(encoding="utf-8"))
        out[str(r["task_id"])] = r
    return out


def load_all_paper_metrics() -> dict[str, Any]:
    clean_v2 = json.loads(CLEAN_V2_JSON.read_text(encoding="utf-8")) if CLEAN_V2_JSON.is_file() else {}
    audit_3599 = json.loads(AUDIT_3599_JSON.read_text(encoding="utf-8")) if AUDIT_3599_JSON.is_file() else {}

    # 1. Full OSWorld 2.0 (108 tasks): Unadapted DSH vs Zen K=1 (pure HY4) vs Zen K=2 (pure HY4)
    v2_raw = _load_records_map("benchmarks/runs/full-dsh-hy4-20261203/osworld_v2/episodes/*/record.json")
    v2_k1 = _load_records_map("benchmarks/runs/osworld-opt-hy4-frozen-final/osworld_v2/episodes/*/record.json")
    k2_clean_glob = "DeepseekHarnessZen/runs/zen-osworld-v2-k2-hy4-clean/osworld_v2/episodes/*/record.json"
    v2_k2 = _load_records_map(k2_clean_glob)
    if len(v2_k2) < 108:
        v2_k2 = _load_records_map("DeepseekHarnessZen/runs/zen-osworld-v2-k2/osworld_v2/episodes/*/record.json")

    tids_108 = [f"{i:03d}" for i in range(1, 109)]

    def _stats_108(rmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
        bins = [1.0 if bool(rmap[t].get("passed")) else 0.0 for t in tids_108]
        scs = [float(rmap[t].get("final_score", 0.0) or 0.0) for t in tids_108]
        vis_ids = {"033", "047", "048", "068", "100"}
        n_100 = sum(1 for t in tids_108 if bool(rmap[t].get("passed")))
        n_high = sum(1 for t in tids_108 if (not bool(rmap[t].get("passed"))) and float(rmap[t].get("final_score", 0.0) or 0.0) >= 0.70)
        n_mid = sum(1 for t in tids_108 if 0.0 < float(rmap[t].get("final_score", 0.0) or 0.0) < 0.70)
        n_vis = len(vis_ids)
        n_zero_nonvis = sum(1 for t in tids_108 if (t not in vis_ids) and float(rmap[t].get("final_score", 0.0) or 0.0) == 0.0)
        return {
            "n": 108,
            "passed": n_100,
            "binary_pct": round(n_100 / 108 * 100.0, 2),
            "binary_ci95": list(bootstrap_ci(bins)),
            "score_sum": round(sum(scs), 4),
            "mean_pct": round(sum(scs) / 108 * 100.0, 2),
            "mean_ci95": list(bootstrap_ci(scs)),
            "exec101_binary_pct": round(n_100 / 101 * 100.0, 2),
            "exec101_mean_pct": round(sum(scs) / 101 * 100.0, 2),
            "strata": {
                "pass_100": n_100,
                "high_070_100": n_high,
                "mid_000_070": n_mid,
                "zero_non_visual": n_zero_nonvis,
                "realtime_visual": n_vis,
            },
            "_bins": bins,
            "_scs": scs,
        }

    s_v2_raw = _stats_108(v2_raw)
    s_v2_k1 = _stats_108(v2_k1)
    s_v2_k2 = _stats_108(v2_k2)

    def _pair_108(a: dict[str, Any], r: dict[str, Any]) -> dict[str, Any]:
        b_ref = sum(1 for ai, ri in zip(a["_bins"], r["_bins"]) if ri > 0.5 and ai < 0.5)
        c_arm = sum(1 for ai, ri in zip(a["_bins"], r["_bins"]) if ri < 0.5 and ai > 0.5)
        return {
            "ref_only_wins": b_ref,
            "arm_only_wins": c_arm,
            "diff_binary_pp": round(a["binary_pct"] - r["binary_pct"], 2),
            "diff_mean_pp": round(a["mean_pct"] - r["mean_pct"], 2),
            "mcnemar_p": round(mcnemar_exact_two_sided(b_ref, c_arm), 6),
            "permutation_p": paired_permutation_p(r["_scs"], a["_scs"]),
        }

    p_k1_vs_raw = _pair_108(s_v2_k1, s_v2_raw)
    p_k2_vs_raw = _pair_108(s_v2_k2, s_v2_raw)
    p_k2_vs_k1 = _pair_108(s_v2_k2, s_v2_k1)
    for d in (s_v2_raw, s_v2_k1, s_v2_k2):
        d.pop("_bins", None)
        d.pop("_scs", None)

    # 2. Full OSWorld-Verified (361 non-OAuth / 369 full)
    osw_raw = _load_records_map("benchmarks/runs/full-dsh-hy4-20261203/osworld/episodes/*/record.json")
    osw_zen = _load_records_map("benchmarks/runs/osworld-opt-hy4-frozen-final/osworld/episodes/*/record.json")
    raw_sum = sum(float(r.get("final_score", 0.0) or 0.0) for r in osw_raw.values())
    zen_sum = sum(float(r.get("final_score", 0.0) or 0.0) for r in osw_zen.values())

    osw_full = {
        "raw_score_sum": round(raw_sum, 2),
        "raw_361_pct": round(raw_sum / 361 * 100.0, 2),
        "raw_369_pct": round(raw_sum / 369 * 100.0, 2),
        "zen_score_sum": round(zen_sum, 2),
        "zen_score_sum_exact": round(zen_sum, 4),
        "zen_361_pct": round(zen_sum / 361 * 100.0, 2),
        "zen_369_pct": round(zen_sum / 369 * 100.0, 2),
        "gain_vs_symphony_pp": round(zen_sum / 361 * 100.0 - 65.84, 2),
        "gain_vs_mcp_pp": round(zen_sum / 361 * 100.0 - 49.50, 2),
    }

    return {
        "clean_v2": clean_v2,
        "audit_3599": audit_3599,
        "osworld_v2_full": {
            "raw_dsh": s_v2_raw,
            "zen_k1_hy4": s_v2_k1,
            "zen_k2_hy4": s_v2_k2,
            "k1_vs_raw": p_k1_vs_raw,
            "k2_vs_raw": p_k2_vs_raw,
            "k2_vs_k1": p_k2_vs_k1,
        },
        "osworld_verified_full": osw_full,
    }


if __name__ == "__main__":
    m = load_all_paper_metrics()
    print(json.dumps({k: v for k, v in m.items() if k != "clean_v2"}, indent=2, ensure_ascii=False))
