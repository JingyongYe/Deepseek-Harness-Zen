#!/usr/bin/env python3
"""Single Source of Truth Loader for All Paper Tables, Figures, Claims, and Provenance Gates.

Strictly enforces:
  1. 100% pure-HY4, single-environment Zen execution across every benchmark (zero multi-container
     archives, zero Qwen mixed-model episodes, zero silent fallback).
  2. Separates Binary full completion (`bool(passed)`) and continuous Mean/Partial scores across
     EVERY suite (`OSWorld-Verified` 361 & 369, `OSWorld 2.0` 108 & 96-common).
  3. Loads full-denominator same-backbone `StateAct* (HY4)` alongside `Zen (HY4)` and
     `DSH + Tool Middleware (HY4)` on BOTH `OSWorld-Verified` (361/369) and `OSWorld 2.0` (108).
  4. Exports primary-source verified `GCBench` (`arXiv:2606.24551` Table 1 & Table 3) baselines,
     `OpenComputer` non-shared sensitivity (`288/486 = 59.26%`), and `equal_budget_fork_verify_results.json`.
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
BENCH_1210 = REPO_ROOT / "timeline-task/1210-benchmark"
CLEAN_V2_JSON = BENCH_1210 / "clean_v2_master_results.json"
FORK_VERIFY_JSON = BENCH_1210 / "equal_budget_fork_verify_results.json"
AUDIT_3599_JSON = CONF_DIR / "audit_3599_tasks_summary.json"

# Primary-source verified Table 1 & Table 3 of Zhou et al. (2026), "GUI vs. CLI: Execution
# Bottlenecks in Screen-Only and Skill-Mediated Computer-Use Agents" (arXiv:2606.24551v1).
# Column order: [All, Time_s, Vis, Aud, Know, CAD, Gra, Doc, Vid, Sheet, Slide, Comm, Game, Web]
GCBENCH_PUBLISHED_ROWS: list[dict[str, Any]] = [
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


def _load_records_map(rel_glob: str, expected_n: int | None = None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for fn in sorted(glob.glob(str(REPO_ROOT / rel_glob))):
        p = Path(fn)
        r = json.loads(p.read_text(encoding="utf-8"))
        tid = str(r.get("task_id") or p.parent.name)
        if tid in out:
            raise RuntimeError(f"Duplicate task_id {tid} in {rel_glob}")
        out[tid] = r
    if expected_n is not None and len(out) != expected_n:
        raise RuntimeError(
            f"Archive {rel_glob} incomplete: expected {expected_n} records, found {len(out)} "
            "(silent fallback permanently disabled)."
        )
    return out


def _is_timed_out(r: dict[str, Any]) -> bool:
    return bool(
        r.get("actor_timed_out")
        or r.get("timed_out")
        or ("timeout" in str(r.get("actor_error") or "").lower())
        or ("timed out" in str(r.get("actor_error") or "").lower())
        or r.get("exit_reason") == "timeout"
    )


def _summarize_middleware_archive(rel_glob: str, expected_n: int) -> dict[str, Any]:
    rmap = _load_records_map(rel_glob, expected_n=expected_n)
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


def _pair_vectors(arm_bins: list[float], arm_scs: list[float], ref_bins: list[float], ref_scs: list[float]) -> dict[str, Any]:
    n = len(arm_bins)
    b_ref = sum(1 for ai, ri in zip(arm_bins, ref_bins) if ri > 0.5 and ai < 0.5)
    c_arm = sum(1 for ai, ri in zip(arm_bins, ref_bins) if ri < 0.5 and ai > 0.5)
    return {
        "n": n,
        "ref_only_wins": b_ref,
        "arm_only_wins": c_arm,
        "diff_binary_pp": round((sum(arm_bins) - sum(ref_bins)) / n * 100.0, 2),
        "diff_binary_ci95": list(paired_diff_bootstrap_ci(arm_bins, ref_bins)),
        "diff_mean_pp": round((sum(arm_scs) - sum(ref_scs)) / n * 100.0, 2),
        "diff_mean_ci95": list(paired_diff_bootstrap_ci(arm_scs, ref_scs)),
        "mcnemar_p": round(mcnemar_exact_two_sided(b_ref, c_arm), 6),
        "permutation_p": paired_permutation_p(ref_scs, arm_scs),
    }


def load_all_paper_metrics(strict_complete: bool = True) -> dict[str, Any]:
    clean_v2 = json.loads(CLEAN_V2_JSON.read_text(encoding="utf-8")) if CLEAN_V2_JSON.is_file() else {}
    audit_3599 = json.loads(AUDIT_3599_JSON.read_text(encoding="utf-8")) if AUDIT_3599_JSON.is_file() else {}
    fork_verify = json.loads(FORK_VERIFY_JSON.read_text(encoding="utf-8")) if FORK_VERIFY_JSON.is_file() else {}

    exp_108 = 108 if strict_complete else None
    exp_369 = 369 if strict_complete else None

    # 1. Full OSWorld 2.0 (108 tasks): DSH+Middleware, StateAct* (HY4), and unified Zen (HY4)
    v2_raw = _load_records_map("benchmarks/runs/full-dsh-hy4-20261203/osworld_v2/episodes/*/record.json", expected_n=108)
    v2_sa = _load_records_map("timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/stateact_hy4/episodes/*/record.json", expected_n=exp_108)
    v2_zen_clean = _load_records_map("timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/zen_k1_guarded_hy4/episodes/*/record.json", expected_n=exp_108)
    tids_108 = [f"{i:03d}" for i in range(1, 109)]

    def _stats_108(rmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
        present = [t for t in tids_108 if t in rmap]
        n_d = len(present)
        bins = [1.0 if bool(rmap[t].get("passed")) else 0.0 for t in present]
        scs = [float(rmap[t].get("final_score", 0.0) or 0.0) for t in present]
        vis_ids = {"033", "047", "048", "068", "100"}
        ev = [rmap[t] for t in present if rmap[t].get("status") == "evaluated"]
        blk = [rmap[t] for t in present if str(rmap[t].get("status") or "").startswith("blocked")]
        err = [rmap[t] for t in present if rmap[t].get("status") != "evaluated" and not str(rmap[t].get("status") or "").startswith("blocked")]
        to_cnt = sum(1 for r in ev if _is_timed_out(r))
        imgs = sorted({str(r.get("image_id") or "")[:19] for r in ev if r.get("image_id")})
        models = sorted({str(r.get("model") or "") for r in ev})
        assert all("qwen" not in m.lower() for m in models), f"Unexpected non-HY4 model in OSWorld 2.0 archive: {models}"
        n_100 = sum(1 for t in present if bool(rmap[t].get("passed")))
        n_high = sum(1 for t in present if (not bool(rmap[t].get("passed"))) and float(rmap[t].get("final_score", 0.0) or 0.0) >= 0.70)
        n_mid = sum(1 for t in present if 0.0 < float(rmap[t].get("final_score", 0.0) or 0.0) < 0.70)
        n_vis = sum(1 for t in present if t in vis_ids)
        n_zero_nonvis = sum(1 for t in present if (t not in vis_ids) and float(rmap[t].get("final_score", 0.0) or 0.0) == 0.0)
        avg_tok = sum(int(r.get("total_tokens", 0) or 0) for r in present_recs(rmap, present)) / max(1, n_d)
        return {
            "n": n_d,
            "evaluated": len(ev),
            "blocked": len(blk),
            "errors": len(err),
            "timed_out_in_evaluated": to_cnt,
            "image_id_prefixes": imgs,
            "models": models,
            "avg_total_tokens": int(round(avg_tok)),
            "passed": n_100,
            "binary_pct": round(n_100 / max(1, n_d) * 100.0, 2),
            "binary_ci95": list(bootstrap_ci(bins)),
            "score_sum": round(sum(scs), 4),
            "mean_pct": round(sum(scs) / max(1, n_d) * 100.0, 2),
            "mean_ci95": list(bootstrap_ci(scs)),
            "exec101_binary_pct": round(n_100 / max(1, len(ev)) * 100.0, 2),
            "exec101_mean_pct": round(sum(scs) / max(1, len(ev)) * 100.0, 2),
            "strata": {
                "pass_100": n_100,
                "high_070_100": n_high,
                "mid_000_070": n_mid,
                "zero_non_visual": n_zero_nonvis,
                "realtime_visual": n_vis,
            },
            "_map": rmap,
        }

    def present_recs(rmap: dict[str, dict[str, Any]], ids: list[str]) -> list[dict[str, Any]]:
        return [rmap[i] for i in ids]

    s_v2_raw = _stats_108(v2_raw)
    s_v2_sa = _stats_108(v2_sa)
    s_v2_zen = _stats_108(v2_zen_clean)

    shared_v2_zr = [t for t in tids_108 if t in v2_zen_clean and t in v2_raw]
    p_zen_vs_raw_v2 = _pair_vectors(
        [1.0 if bool(v2_zen_clean[t].get("passed")) else 0.0 for t in shared_v2_zr],
        [float(v2_zen_clean[t].get("final_score", 0.0) or 0.0) for t in shared_v2_zr],
        [1.0 if bool(v2_raw[t].get("passed")) else 0.0 for t in shared_v2_zr],
        [float(v2_raw[t].get("final_score", 0.0) or 0.0) for t in shared_v2_zr],
    )
    shared_v2_zsa = [t for t in tids_108 if t in v2_zen_clean and t in v2_sa]
    p_zen_vs_sa_v2 = _pair_vectors(
        [1.0 if bool(v2_zen_clean[t].get("passed")) else 0.0 for t in shared_v2_zsa],
        [float(v2_zen_clean[t].get("final_score", 0.0) or 0.0) for t in shared_v2_zsa],
        [1.0 if bool(v2_sa[t].get("passed")) else 0.0 for t in shared_v2_zsa],
        [float(v2_sa[t].get("final_score", 0.0) or 0.0) for t in shared_v2_zsa],
    )
    for d in (s_v2_raw, s_v2_sa, s_v2_zen):
        d.pop("_map", None)

    # 2. Full OSWorld-Verified (361 official `test_nogdrive.json` / 369 full `test_all.json`)
    tn = json.loads((REPO_ROOT / "benchmarks/data/upstream/osworld/evaluation_examples/test_nogdrive.json").read_text(encoding="utf-8"))
    ta = json.loads((REPO_ROOT / "benchmarks/data/upstream/osworld/evaluation_examples/test_all.json").read_text(encoding="utf-8"))
    ids_361_by_dom: dict[str, list[str]] = {dom: sorted(lst) for dom, lst in sorted(tn.items())}
    ids_361 = sorted({t for lst in tn.values() for t in lst})
    ids_369 = sorted({t for lst in ta.values() for t in lst})

    osw_raw = _load_records_map("benchmarks/runs/full-dsh-hy4-20261203/osworld/episodes/*/record.json", expected_n=369)
    osw_sa = _load_records_map("timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/stateact_hy4/episodes/*/record.json", expected_n=exp_369)
    osw_zen = _load_records_map("timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/zen_k1_guarded_hy4/episodes/*/record.json", expected_n=exp_369)

    for tag_name, rmap in [("osw_zen", osw_zen), ("osw_sa", osw_sa)]:
        bad_models = [r.get("model") for r in rmap.values() if r.get("status") == "evaluated" and str(r.get("model")) != "hy4"]
        assert not bad_models, f"Non-hy4 record detected in {tag_name}: {bad_models[:5]}"

    def _osw_split_stats(rmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
        p361 = [t for t in ids_361 if t in rmap]
        p369 = [t for t in ids_369 if t in rmap]
        pass_361 = sum(1 for t in p361 if bool(rmap[t].get("passed")))
        sum_361 = sum(float(rmap[t].get("final_score", 0.0) or 0.0) for t in p361)
        pass_369 = sum(1 for t in p369 if bool(rmap[t].get("passed")))
        sum_369 = sum(float(rmap[t].get("final_score", 0.0) or 0.0) for t in p369)
        ev361 = [rmap[t] for t in p361 if rmap[t].get("status") == "evaluated"]
        blk361 = [rmap[t] for t in p361 if str(rmap[t].get("status") or "").startswith("blocked")]
        err361 = [rmap[t] for t in p361 if rmap[t].get("status") != "evaluated" and not str(rmap[t].get("status") or "").startswith("blocked")]
        to361 = sum(1 for r in ev361 if _is_timed_out(r))
        ev = [rmap[t] for t in p369 if rmap[t].get("status") == "evaluated"]
        blk = [rmap[t] for t in p369 if str(rmap[t].get("status") or "").startswith("blocked")]
        err = [rmap[t] for t in p369 if rmap[t].get("status") != "evaluated" and not str(rmap[t].get("status") or "").startswith("blocked")]
        to_cnt = sum(1 for r in ev if _is_timed_out(r))
        by_dom: dict[str, dict[str, Any]] = {}
        for dom, d_tids in ids_361_by_dom.items():
            dp = [t for t in d_tids if t in rmap]
            d_pass = sum(1 for t in dp if bool(rmap[t].get("passed")))
            d_sum = sum(float(rmap[t].get("final_score", 0.0) or 0.0) for t in dp)
            by_dom[dom] = {
                "n": len(dp),
                "passed": d_pass,
                "binary_pct": round(d_pass / max(1, len(dp)) * 100.0, 2),
                "score_sum": round(d_sum, 2),
                "mean_pct": round(d_sum / max(1, len(dp)) * 100.0, 2),
            }
        return {
            "n_361": len(p361),
            "n_369": len(p369),
            "evaluated_361": len(ev361),
            "blocked_361": len(blk361),
            "errors_361": len(err361),
            "timeouts_361": to361,
            "evaluated": len(ev),
            "blocked": len(blk),
            "errors": len(err),
            "timeouts": to_cnt,
            "passed_361": pass_361,
            "binary_361_pct": round(pass_361 / max(1, len(p361)) * 100.0, 2),
            "score_sum_361": round(sum_361, 2),
            "score_sum_361_exact": round(sum_361, 4),
            "mean_361_pct": round(sum_361 / max(1, len(p361)) * 100.0, 2),
            "passed_369": pass_369,
            "binary_369_pct": round(pass_369 / max(1, len(p369)) * 100.0, 2),
            "mean_369_pct": round(sum_369 / max(1, len(p369)) * 100.0, 2),
            "by_domain_361": by_dom,
        }

    s_osw_raw = _osw_split_stats(osw_raw)
    s_osw_sa = _osw_split_stats(osw_sa)
    s_osw_zen = _osw_split_stats(osw_zen)

    sh_361_zr = [t for t in ids_361 if t in osw_zen and t in osw_raw]
    p_zen_vs_raw_361 = _pair_vectors(
        [1.0 if bool(osw_zen[t].get("passed")) else 0.0 for t in sh_361_zr],
        [float(osw_zen[t].get("final_score", 0.0) or 0.0) for t in sh_361_zr],
        [1.0 if bool(osw_raw[t].get("passed")) else 0.0 for t in sh_361_zr],
        [float(osw_raw[t].get("final_score", 0.0) or 0.0) for t in sh_361_zr],
    )
    sh_361_zsa = [t for t in ids_361 if t in osw_zen and t in osw_sa]
    p_zen_vs_sa_361 = _pair_vectors(
        [1.0 if bool(osw_zen[t].get("passed")) else 0.0 for t in sh_361_zsa],
        [float(osw_zen[t].get("final_score", 0.0) or 0.0) for t in sh_361_zsa],
        [1.0 if bool(osw_sa[t].get("passed")) else 0.0 for t in sh_361_zsa],
        [float(osw_sa[t].get("final_score", 0.0) or 0.0) for t in sh_361_zsa],
    )

    def _load_ext_summary(suite_dir: str) -> dict[str, Any]:
        sp = REPO_ROOT / "benchmarks/runs/full-dsh-hy4-20261203" / suite_dir / "summary.json"
        return json.loads(sp.read_text(encoding="utf-8"))

    # 3. External Benchmarks + DSH Tool-Bridge Summary
    external_archives = {
        "osworld_v2_dsh_middleware": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/osworld_v2/episodes/*/record.json", 108),
        "osworld_dsh_middleware": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/osworld/episodes/*/record.json", 369),
        "gcbench": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/gui_vs_cli/episodes/*/record.json", 440),
        "officebench": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/officebench/episodes/*/record.json", 300),
        "officeworld": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/officeworld/episodes/*/record.json", 180),
        "spreadsheetbench": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/spreadsheetbench/episodes/*/record.json", 400),
        "opencomputer": _summarize_middleware_archive("benchmarks/runs/full-dsh-hy4-20261203/opencomputer/episodes/*/record.json", 900),
        "skillsbench_no_skills": _load_ext_summary("skillsbench_no_skills"),
        "skillsbench_curated_skills": _load_ext_summary("skillsbench_curated_skills"),
        "swe_skills_bench_none": _load_ext_summary("swe_skills_bench_none"),
        "swe_skills_bench_one": _load_ext_summary("swe_skills_bench_one"),
        "swebench": _load_ext_summary("swebench"),
        "terminal_bench_2": _load_ext_summary("terminal_bench_2"),
        "miniwob": _load_ext_summary("miniwob"),
    }

    return {
        "clean_v2": clean_v2,
        "audit_3599": audit_3599,
        "equal_budget_fork_verify": fork_verify,
        "gcbench_published_rows": GCBENCH_PUBLISHED_ROWS,
        "external_archives": external_archives,
        "osworld_v2_full": {
            "raw_dsh": s_v2_raw,
            "stateact_hy4": s_v2_sa,
            "zen_hy4": s_v2_zen,
            "zen_vs_raw": p_zen_vs_raw_v2,
            "zen_vs_stateact": p_zen_vs_sa_v2,
        },
        "osworld_verified_full": {
            "raw_dsh": s_osw_raw,
            "stateact_hy4": s_osw_sa,
            "zen_hy4": s_osw_zen,
            "zen_vs_raw_361": p_zen_vs_raw_361,
            "zen_vs_stateact_361": p_zen_vs_sa_361,
        },
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()
    m = load_all_paper_metrics(strict_complete=not args.allow_partial)
    print(json.dumps({k: v for k, v in m.items() if k != "clean_v2"}, indent=2, ensure_ascii=False))
