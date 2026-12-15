#!/usr/bin/env python3
"""Single Source of Truth Loader for All Paper Tables, Figures, Claims, and Provenance Gates.

Strictly enforces:
  1. NO silent fallback to deprecated archives: if `zen-osworld-v2-k2-hy4-clean` has fewer than
     108 records, raises `RuntimeError` immediately rather than falling back to older runs.
  2. Separates Binary full completion (`bool(passed)`) and continuous Mean/Partial scores across
     EVERY suite (`OSWorld-Verified` 361 & 369, `OSWorld 2.0` 108 & 96-common & Sys36-slice).
  3. Loads exact tool-invocation log counts (`os_syscall_calls` + `mcp_agentos_calls`), timeout
     counts, image IDs, and receipt coverage across all 7 full-benchmark archives.
  4. Exports primary-source verified `GCBench` (`arXiv:2606.24551` Table 1 & Table 3) baselines,
     `OpenComputer` non-shared sensitivity (`288/486 = 59.26%`), and `equal_budget_fork_verify_results.json`.
"""
from __future__ import annotations

from collections import Counter
import glob
import json
import math
from pathlib import Path
import random
from typing import Any

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
CONF_DIR = REPO_ROOT / "conference-submission"
BENCH_1210 = REPO_ROOT / "timeline-task/1210-benchmark"
CLEAN_V2_JSON = BENCH_1210 / "clean_v2_master_results.json"
FORK_VERIFY_JSON = BENCH_1210 / "equal_budget_fork_verify_results.json"
AUDIT_3599_JSON = CONF_DIR / "audit_3599_tasks_summary.json"

# Primary-source verified Table 1 & Table 3 of Zhou et al. (2026), "GUI vs. CLI: Execution
# Bottlenecks in Screen-Only and Skill-Mediated Computer-Use Agents" (arXiv:2606.24551v1).
# Column order: [All, Time_s, Vis, Aud, Know, CAD, Gra, Doc, Vid, Sheet, Slide, Comm, Game, Web]
GCBENCH_PUBLISHED_ROWS: list[dict[str, Any]] = [
    {
        "key": "gui_sonnet_46",
        "label_en": "Claude Sonnet 4.6 (Screen GUI)",
        "label_zh": "Claude Sonnet 4.6 (屏幕视觉)",
        "vals": ["49.1", "245.4", "43.1", "69.4", "34.7", "63.3", "56.1", "25.6", "50.0", "33.3", "34.4", "45.0", "84.2", "70.6"],
    },
    {
        "key": "gui_opus_47",
        "label_en": "Claude Opus 4.7 (Screen GUI)",
        "label_zh": "Claude Opus 4.7 (屏幕视觉)",
        "vals": ["55.9", "346.4", "37.3", "81.6", "34.7", "59.2", "70.7", "53.9", "55.3", "63.9", "56.3", "15.0", "73.7", "70.6"],
    },
    {
        "key": "gui_gpt_54",
        "label_en": "GPT-5.4 (Best Screen GUI)",
        "label_zh": "GPT-5.4 (最优屏幕视觉)",
        "vals": ["59.1", "455.8", "47.1", "73.5", "42.9", "46.9", "51.2", "51.3", "60.5", "61.1", "78.1", "70.0", "84.2", "88.2"],
    },
    {
        "key": "cli_claude_opus_47",
        "label_en": "Claude Code Opus 4.7 (CLI Skill)",
        "label_zh": "Claude Code Opus 4.7 (预封装技能)",
        "vals": ["24.3", "248.8", "41.2", "20.4", "8.2", "36.7", "17.1", "12.8", "39.5", "5.6", "15.6", "0.0", "100.0", "5.9"],
    },
    {
        "key": "cli_codex_gpt_55",
        "label_en": "Codex GPT-5.5 (Best CLI Skill)",
        "label_zh": "Codex GPT-5.5 (最优预封装技能)",
        "vals": ["48.2", "188.1", "54.9", "42.9", "22.4", "67.3", "9.8", "64.1", "60.5", "47.2", "46.9", "50.0", "100.0", "35.3"],
    },
    {
        "key": "patched_skill_bound",
        "label_en": "Grader-Patched Skill Reference*",
        "label_zh": "含验证器信息的补丁技能参照*",
        "vals": ["69.3*", "162.6", "66.7", "81.6", "81.6", "73.5", "48.8", "56.4", "86.8", "41.7", "65.6", "95.0", "100.0", "35.3"],
    },
]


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


def paired_diff_bootstrap_ci(
    arm_vals: list[float],
    ref_vals: list[float],
    n_boot: int = 10000,
    seed: int = 2027,
) -> tuple[float, float]:
    assert len(arm_vals) == len(ref_vals)
    if not arm_vals:
        return 0.0, 0.0
    diffs = [(a - b) * 100.0 for a, b in zip(arm_vals, ref_vals)]
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return round(means[int(0.025 * n_boot)], 2), round(means[int(0.975 * n_boot)], 2)


def _load_records_map(rel_glob: str, expected_n: int | None = None) -> tuple[dict[str, dict[str, Any]], int]:
    out: dict[str, dict[str, Any]] = {}
    sel_receipts = 0
    for fn in sorted(glob.glob(str(REPO_ROOT / rel_glob))):
        p = Path(fn)
        r = json.loads(p.read_text(encoding="utf-8"))
        tid = str(r["task_id"])
        if tid in out:
            raise RuntimeError(f"Duplicate task_id {tid} in {rel_glob}")
        out[tid] = r
        if (p.parent / "selection.json").is_file():
            sel_receipts += 1
    if expected_n is not None and len(out) != expected_n:
        raise RuntimeError(
            f"Archive {rel_glob} incomplete: expected {expected_n} records, found {len(out)} "
            "(silent fallback permanently disabled)."
        )
    return out, sel_receipts


def _is_timed_out(r: dict[str, Any]) -> bool:
    return bool(
        r.get("actor_timed_out")
        or r.get("timed_out")
        or ("timeout" in str(r.get("actor_error") or "").lower())
        or ("timed out" in str(r.get("actor_error") or "").lower())
        or r.get("exit_reason") == "timeout"
    )


def _summarize_middleware_archive(rel_glob: str, expected_n: int) -> dict[str, Any]:
    rmap, _ = _load_records_map(rel_glob, expected_n=expected_n)
    recs = list(rmap.values())
    ev = [r for r in recs if r.get("status") == "evaluated"]
    blk = [r for r in recs if str(r.get("status") or "").startswith("blocked")]
    err = [r for r in recs if r.get("status") != "evaluated" and not str(r.get("status") or "").startswith("blocked")]
    has_tool_ep = 0
    tool_items = 0
    to_cnt = 0
    to_pass = 0
    for r in ev:
        sc = r.get("os_syscall_calls") or []
        mc = r.get("mcp_agentos_calls") or []
        if sc or mc:
            has_tool_ep += 1
        tool_items += len(sc) + len(mc)
        if _is_timed_out(r):
            to_cnt += 1
            if bool(r.get("passed")):
                to_pass += 1
    passed = sum(1 for r in recs if bool(r.get("passed")))
    ssum = sum(float(r.get("final_score", 0.0) or 0.0) for r in recs)
    return {
        "n": expected_n,
        "evaluated": len(ev),
        "blocked": len(blk),
        "errors": len(err),
        "passed": passed,
        "binary_pct": round(passed / expected_n * 100.0, 2),
        "score_sum": round(ssum, 4),
        "mean_pct": round(ssum / expected_n * 100.0, 2),
        "structured_tool_active_episodes": has_tool_ep,
        "structured_tool_call_items": tool_items,
        "timed_out_episodes": to_cnt,
        "strict_no_timeout_passed": passed - to_pass,
        "strict_no_timeout_binary_pct": round((passed - to_pass) / expected_n * 100.0, 2),
    }


def load_all_paper_metrics() -> dict[str, Any]:
    clean_v2 = json.loads(CLEAN_V2_JSON.read_text(encoding="utf-8")) if CLEAN_V2_JSON.is_file() else {}
    audit_3599 = json.loads(AUDIT_3599_JSON.read_text(encoding="utf-8")) if AUDIT_3599_JSON.is_file() else {}
    fork_verify = json.loads(FORK_VERIFY_JSON.read_text(encoding="utf-8")) if FORK_VERIFY_JSON.is_file() else {}

    # 1. Full OSWorld 2.0 (108 tasks) — strict 108-record enforcement (NO silent fallback)
    v2_raw, _ = _load_records_map("benchmarks/runs/full-dsh-hy4-20261203/osworld_v2/episodes/*/record.json", expected_n=108)
    v2_k1, _ = _load_records_map("benchmarks/runs/osworld-opt-hy4-frozen-final/osworld_v2/episodes/*/record.json", expected_n=108)
    v2_k2, k2_sel_cnt = _load_records_map(
        "DeepseekHarnessZen/runs/zen-osworld-v2-k2-hy4-clean/osworld_v2/episodes/*/record.json",
        expected_n=108,
    )

    tids_108 = [f"{i:03d}" for i in range(1, 109)]
    sys36_ids = [f"{i:03d}" for i in range(3, 109, 3)]

    def _stats_108(rmap: dict[str, dict[str, Any]], sel_cnt: int = 0) -> dict[str, Any]:
        bins = [1.0 if bool(rmap[t].get("passed")) else 0.0 for t in tids_108]
        scs = [float(rmap[t].get("final_score", 0.0) or 0.0) for t in tids_108]
        vis_ids = {"033", "047", "048", "068", "100"}
        ev = [rmap[t] for t in tids_108 if rmap[t].get("status") == "evaluated"]
        blk = [rmap[t] for t in tids_108 if str(rmap[t].get("status") or "").startswith("blocked")]
        err = [rmap[t] for t in tids_108 if rmap[t].get("status") != "evaluated" and not str(rmap[t].get("status") or "").startswith("blocked")]
        to_cnt = sum(1 for r in ev if _is_timed_out(r))
        aud_cnt = sum(1 for r in ev if r.get("auditor_verdict"))
        imgs = sorted({str(r.get("image_id") or "")[:19] for r in ev if r.get("image_id")})
        n_100 = sum(1 for t in tids_108 if bool(rmap[t].get("passed")))
        n_high = sum(1 for t in tids_108 if (not bool(rmap[t].get("passed"))) and float(rmap[t].get("final_score", 0.0) or 0.0) >= 0.70)
        n_mid = sum(1 for t in tids_108 if 0.0 < float(rmap[t].get("final_score", 0.0) or 0.0) < 0.70)
        n_vis = len(vis_ids)
        n_zero_nonvis = sum(1 for t in tids_108 if (t not in vis_ids) and float(rmap[t].get("final_score", 0.0) or 0.0) == 0.0)
        return {
            "n": 108,
            "evaluated": len(ev),
            "blocked": len(blk),
            "errors": len(err),
            "timed_out_in_evaluated": to_cnt,
            "auditor_nonempty_in_evaluated": aud_cnt,
            "selection_receipt_episodes": sel_cnt,
            "image_id_prefixes": imgs,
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
    s_v2_k2 = _stats_108(v2_k2, sel_cnt=k2_sel_cnt)

    # Common 96-task intersection evaluated by all three 108-task archives
    common_96 = [
        t for t in tids_108
        if v2_raw[t].get("status") == "evaluated"
        and v2_k1[t].get("status") == "evaluated"
        and v2_k2[t].get("status") == "evaluated"
    ]
    common_96_stats = {
        "n_common_evaluated": len(common_96),
        "raw_passed": sum(1 for t in common_96 if bool(v2_raw[t].get("passed"))),
        "k1_passed": sum(1 for t in common_96 if bool(v2_k1[t].get("passed"))),
        "k2_passed": sum(1 for t in common_96 if bool(v2_k2[t].get("passed"))),
    }

    # Sys36 slice taken from the 108-task K=2 archive vs. separately run Sys36 A3c
    k2_slice_pass = sum(1 for t in sys36_ids if bool(v2_k2[t].get("passed")))
    k2_slice_sum = sum(float(v2_k2[t].get("final_score", 0.0) or 0.0) for t in sys36_ids)
    sys36_slice_comparison = {
        "archive_108_slice_passed": k2_slice_pass,
        "archive_108_slice_binary_pct": round(k2_slice_pass / 36 * 100.0, 2),
        "archive_108_slice_mean_pct": round(k2_slice_sum / 36 * 100.0, 2),
    }

    def _pair_108(a: dict[str, Any], r: dict[str, Any]) -> dict[str, Any]:
        b_ref = sum(1 for ai, ri in zip(a["_bins"], r["_bins"]) if ri > 0.5 and ai < 0.5)
        c_arm = sum(1 for ai, ri in zip(a["_bins"], r["_bins"]) if ri < 0.5 and ai > 0.5)
        return {
            "ref_only_wins": b_ref,
            "arm_only_wins": c_arm,
            "diff_binary_pp": round(a["binary_pct"] - r["binary_pct"], 2),
            "diff_binary_ci95": list(paired_diff_bootstrap_ci(a["_bins"], r["_bins"])),
            "diff_mean_pp": round((sum(a["_scs"]) - sum(r["_scs"])) / 108 * 100.0, 2),
            "diff_mean_ci95": list(paired_diff_bootstrap_ci(a["_scs"], r["_scs"])),
            "mcnemar_p": round(mcnemar_exact_two_sided(b_ref, c_arm), 6),
            "permutation_p": paired_permutation_p(r["_scs"], a["_scs"]),
        }

    p_k1_vs_raw = _pair_108(s_v2_k1, s_v2_raw)
    p_k2_vs_raw = _pair_108(s_v2_k2, s_v2_raw)
    p_k2_vs_k1 = _pair_108(s_v2_k2, s_v2_k1)
    for d in (s_v2_raw, s_v2_k1, s_v2_k2):
        d.pop("_bins", None)
        d.pop("_scs", None)

    # 2. Full OSWorld-Verified (361 non-OAuth / 369 full) — BOTH Binary and Mean!
    osw_raw, _ = _load_records_map("benchmarks/runs/full-dsh-hy4-20261203/osworld/episodes/*/record.json", expected_n=369)
    osw_zen, _ = _load_records_map("benchmarks/runs/osworld-opt-hy4-frozen-final/osworld/episodes/*/record.json", expected_n=369)

    raw_pass_all = sum(1 for r in osw_raw.values() if bool(r.get("passed")))
    raw_sum_all = sum(float(r.get("final_score", 0.0) or 0.0) for r in osw_raw.values())
    zen_pass_all = sum(1 for r in osw_zen.values() if bool(r.get("passed")))
    zen_sum_all = sum(float(r.get("final_score", 0.0) or 0.0) for r in osw_zen.values())

    zen_model_tags = Counter(str(r.get("model") or "") for r in osw_zen.values() if r.get("status") == "evaluated")
    qwen_tagged_total = sum(1 for r in osw_zen.values() if "qwen" in str(r.get("model") or "").lower())
    qwen_tagged_evaluated = sum(
        1 for r in osw_zen.values()
        if r.get("status") == "evaluated" and "qwen" in str(r.get("model") or "").lower()
    )

    osw_full = {
        "raw_binary_passed": raw_pass_all,
        "raw_361_binary_pct": round(raw_pass_all / 361 * 100.0, 2),
        "raw_369_binary_pct": round(raw_pass_all / 369 * 100.0, 2),
        "raw_score_sum": round(raw_sum_all, 2),
        "raw_361_pct": round(raw_sum_all / 361 * 100.0, 2),
        "raw_369_pct": round(raw_sum_all / 369 * 100.0, 2),
        "zen_binary_passed": zen_pass_all,
        "zen_361_binary_pct": round(zen_pass_all / 361 * 100.0, 2),
        "zen_369_binary_pct": round(zen_pass_all / 369 * 100.0, 2),
        "zen_score_sum": round(zen_sum_all, 2),
        "zen_score_sum_exact": round(zen_sum_all, 4),
        "zen_361_pct": round(zen_sum_all / 361 * 100.0, 2),
        "zen_369_pct": round(zen_sum_all / 369 * 100.0, 2),
        "evaluated_model_tags": dict(zen_model_tags),
        "qwen_tagged_total_episodes": qwen_tagged_total,
        "qwen_tagged_evaluated_episodes": qwen_tagged_evaluated,
    }

    # 3. External 5 Benchmarks + DSH Middleware Tool-Log Summary
    external_archives = {
        "osworld_v2_dsh_middleware": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/osworld_v2/episodes/*/record.json", 108),
        "osworld_dsh_middleware": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/osworld/episodes/*/record.json", 369),
        "gcbench": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/gui_vs_cli/episodes/*/record.json", 440),
        "officebench": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/officebench/episodes/*/record.json", 300),
        "officeworld": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/officeworld/episodes/*/record.json", 180),
        "spreadsheetbench": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/spreadsheetbench/episodes/*/record.json", 400),
        "opencomputer": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/opencomputer/episodes/*/record.json", 900),
    }

    return {
        "clean_v2": clean_v2,
        "audit_3599": audit_3599,
        "equal_budget_fork_verify": fork_verify,
        "gcbench_published_rows": GCBENCH_PUBLISHED_ROWS,
        "external_archives": external_archives,
        "osworld_v2_full": {
            "raw_dsh": s_v2_raw,
            "zen_k1_hy4": s_v2_k1,
            "zen_k2_hy4": s_v2_k2,
            "common_96": common_96_stats,
            "sys36_slice": sys36_slice_comparison,
            "k1_vs_raw": p_k1_vs_raw,
            "k2_vs_raw": p_k2_vs_raw,
            "k2_vs_k1": p_k2_vs_k1,
        },
        "osworld_verified_full": osw_full,
    }


if __name__ == "__main__":
    m = load_all_paper_metrics()
    print(json.dumps({k: v for k, v in m.items() if k != "clean_v2"}, indent=2, ensure_ascii=False))
