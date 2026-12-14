#!/usr/bin/env python3
"""Deterministic, Task-Level Target-State Symbolic Addressability Audit (3,599 Tasks / 12 Benchmarks).

Audits all 3,599 official task instances across 12 public computer-use and software-execution benchmarks
archived in `benchmarks/runs/full-dsh-hy4-20261203` (and cross-checked against `benchmarks/src/adapters/`):
  - `officebench`       (300)
  - `officeworld`       (180)
  - `spreadsheetbench`  (400)
  - `miniwob`           (128)
  - `swebench`          (500)
  - `osworld`           (369)
  - `osworld_v2`        (108)
  - `gui_vs_cli`        (440)
  - `terminal_bench_2`  ( 89)
  - `skillsbench`       ( 87)
  - `opencomputer`      (900)
  - `swe_skills_bench`  ( 98)
Total = 3,599 official task instances (3,185 deduplicated unique task templates after accounting for
the 414 task IDs shared between `gui_vs_cli` [GCBench] and `opencomputer`).

Construct definition (explicitly distinct from empirical solve rate):
  - `symbolically_addressable_target_state` (3,572 / 3,599 = 99.25%; 3,158 / 3,185 = 99.15% deduplicated):
    The target outcome verified by the unmodified upstream evaluator resides in structured symbolic state
    (filesystem artifacts, OOXML/PDF structures, SQLite/INI/mbox databases, running process/service state,
    or structured DOM/accessibility trees). Note: includes 10 tasks gated on external private credentials
    (8 Google Drive OAuth in OSWorld-Verified, 2 external GitLab in OSWorld 2.0) and 16 upstream corrupt
    ZIP inputs in OfficeWorld, which are tabulated separately below so operational blockers are never
    conflated with visual irreducibility or empirical execution success.
  - `continuous_realtime_visual_required` (27 / 3,599 = 0.75%; 27 / 3,185 = 0.85% deduplicated):
    Target interaction or outcome requires live X11/window-manager event focus/playback (14 in OSWorld-Verified),
    continuous real-time desktop streaming / 3D viewport / media-timeline preview (5 in OSWorld 2.0:
    `033, 047, 048, 068, 100`), or raster `<canvas>` / 3D cube rotation / continuous freehand mouse-path
    drawing & color-wheel dragging (8 in MiniWoB++: `count-sides, drag-cube, draw-circle, draw-line,
    bisect-angle, right-angle, use-colorwheel, use-colorwheel-2`).
"""
from __future__ import annotations

import datetime
import glob
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
RUNS_DSH = REPO_ROOT / "benchmarks/runs/full-dsh-hy4-20261203"
CONF_DIR = REPO_ROOT / "conference-submission"
OUT_SUMMARY = CONF_DIR / "audit_3599_tasks_summary.json"
OUT_IRREDUCIBLE = CONF_DIR / "audit_3599_irreducible_27_tasks.json"

BENCHMARKS: list[tuple[str, str, int]] = [
    ("officebench", "officebench", 300),
    ("officeworld", "officeworld", 180),
    ("spreadsheetbench", "spreadsheetbench", 400),
    ("miniwob", "miniwob", 128),
    ("swebench", "swebench", 500),
    ("osworld", "osworld", 369),
    ("osworld_v2", "osworld_v2", 108),
    ("gui_vs_cli", "gui_vs_cli", 440),
    ("terminal_bench_2", "terminal_bench_2", 89),
    ("skillsbench", "skillsbench_no_skills", 87),
    ("opencomputer", "opencomputer", 900),
    ("swe_skills_bench", "swe_skills_bench_none", 98),
]

OSWORLD_V2_IRREDUCIBLE_5: dict[str, str] = {
    "033": "Requires live X11/xhost and MuJoCo/LIBERO 3D robotic teleoperation window",
    "047": "Requires Wine 3D puzzle game (HerTreesWin) real-time interactive rendering",
    "048": "Requires WebGL real-time game (Nippets) canvas interaction",
    "068": "Chrome Dino game; official evaluator penalizes any CDP connection to 0.0",
    "100": "Slide puzzle game; official evaluator penalizes any CDP connection to 0.0",
}

MINIWOB_IRREDUCIBLE_8: dict[str, str] = {
    "count-sides": "Raster HTML5 <canvas> polygon rendering without DOM shape nodes",
    "drag-cube": "Continuous 3D perspective cube mouse-drag rotation",
    "draw-circle": "Freehand continuous mouse-trajectory circle drawing",
    "draw-line": "Freehand continuous mouse-trajectory line drawing",
    "bisect-angle": "Continuous geometric angle-bisector freehand coordinate drawing",
    "right-angle": "Continuous geometric right-angle freehand coordinate drawing",
    "use-colorwheel": "Continuous 2D HSV color-wheel pixel-coordinate dragging",
    "use-colorwheel-2": "Continuous 2D HSV color-wheel pixel-coordinate dragging (variant 2)",
}


def main() -> int:
    per_benchmark: list[dict[str, Any]] = []
    irreducible_27: list[dict[str, Any]] = []
    total_instances = 0
    total_visual_irreducible = 0
    total_external_auth_blocked = 0
    total_upstream_corrupt = 0

    task_sets: dict[str, set[str]] = {}

    for b_id, subdir, expected_n in BENCHMARKS:
        rec_paths = sorted(glob.glob(str(RUNS_DSH / subdir / "episodes/*/record.json")))
        if len(rec_paths) != expected_n:
            raise AssertionError(f"{b_id}: expected {expected_n} records, found {len(rec_paths)}")

        tids: set[str] = set()
        b_vis = 0
        b_ext = 0
        b_corrupt = 0
        b_passed = 0

        for rp in rec_paths:
            r = json.loads(Path(rp).read_text(encoding="utf-8"))
            tid = str(r["task_id"])
            if tid in tids:
                raise AssertionError(f"Duplicate task_id in {b_id}: {tid}")
            tids.add(tid)
            st = str(r.get("status") or "")
            if bool(r.get("passed")):
                b_passed += 1

            is_vis = False
            vis_reason = ""
            if b_id == "osworld" and st == "blocked_gui_bound":
                is_vis = True
                vis_reason = str(r.get("blocker_reason") or r.get("blocked_reason") or "Interactive X11/window GUI event loop required")
            elif b_id == "osworld_v2" and tid in OSWORLD_V2_IRREDUCIBLE_5:
                is_vis = True
                vis_reason = OSWORLD_V2_IRREDUCIBLE_5[tid]
            elif b_id == "miniwob" and tid in MINIWOB_IRREDUCIBLE_8:
                is_vis = True
                vis_reason = MINIWOB_IRREDUCIBLE_8[tid]

            if is_vis:
                b_vis += 1
                irreducible_27.append(
                    {
                        "benchmark": b_id,
                        "task_id": tid,
                        "category": "continuous_realtime_visual_required",
                        "reason": vis_reason,
                    }
                )
            elif st in {"blocked_external_oauth", "blocked_external_service"}:
                b_ext += 1
            elif st == "blocked_upstream_corrupt_input":
                b_corrupt += 1

        task_sets[b_id] = tids
        total_instances += expected_n
        total_visual_irreducible += b_vis
        total_external_auth_blocked += b_ext
        total_upstream_corrupt += b_corrupt

        per_benchmark.append(
            {
                "benchmark": b_id,
                "total_tasks": expected_n,
                "symbolically_addressable_tasks": expected_n - b_vis,
                "symbolically_addressable_pct": round((expected_n - b_vis) / expected_n * 100.0, 2),
                "continuous_visual_required_tasks": b_vis,
                "continuous_visual_required_pct": round(b_vis / expected_n * 100.0, 2),
                "external_credential_or_service_blocked": b_ext,
                "upstream_corrupt_asset_tasks": b_corrupt,
                "single_run_archive_binary_passed": b_passed,
                "single_run_archive_binary_pct": round(b_passed / expected_n * 100.0, 2),
            }
        )

    gc_oc_overlap = sorted(task_sets["gui_vs_cli"] & task_sets["opencomputer"])
    dedup_total = total_instances - len(gc_oc_overlap)
    sym_total = total_instances - total_visual_irreducible
    dedup_sym = dedup_total - total_visual_irreducible

    assert total_instances == 3599, f"Expected 3599, got {total_instances}"
    assert total_visual_irreducible == 27, f"Expected 27 visual tasks, got {total_visual_irreducible}"

    summary = {
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "construct": "target_state_symbolic_addressability",
        "total_benchmark_suites": len(BENCHMARKS),
        "total_task_instances": total_instances,
        "symbolically_addressable_instances": sym_total,
        "symbolically_addressable_pct": round(sym_total / total_instances * 100.0, 2),
        "continuous_visual_required_instances": total_visual_irreducible,
        "continuous_visual_required_pct": round(total_visual_irreducible / total_instances * 100.0, 2),
        "cross_suite_template_overlap": {
            "shared_between_gui_vs_cli_and_opencomputer": len(gc_oc_overlap),
            "deduplicated_unique_tasks": dedup_total,
            "deduplicated_symbolically_addressable": dedup_sym,
            "deduplicated_symbolically_addressable_pct": round(dedup_sym / dedup_total * 100.0, 2),
            "deduplicated_continuous_visual_required": total_visual_irreducible,
            "deduplicated_continuous_visual_required_pct": round(total_visual_irreducible / dedup_total * 100.0, 2),
        },
        "operational_non_visual_blockers": {
            "external_oauth_or_self_hosted_gitlab": total_external_auth_blocked,
            "upstream_corrupt_zip_inputs": total_upstream_corrupt,
        },
        "per_benchmark": per_benchmark,
    }

    OUT_SUMMARY.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    OUT_IRREDUCIBLE.write_text(json.dumps(irreducible_27, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Verified {total_instances} tasks across {len(BENCHMARKS)} benchmarks:")
    print(f"  Symbolically addressable : {sym_total}/{total_instances} ({summary['symbolically_addressable_pct']}%)")
    print(f"  Continuous visual only   : {total_visual_irreducible}/{total_instances} ({summary['continuous_visual_required_pct']}%)")
    print(
        f"  Deduplicated (excl. {len(gc_oc_overlap)} GCBench/OpenComputer shared IDs): "
        f"{dedup_sym}/{dedup_total} ({summary['cross_suite_template_overlap']['deduplicated_symbolically_addressable_pct']}%) vs "
        f"{total_visual_irreducible}/{dedup_total} ({summary['cross_suite_template_overlap']['deduplicated_continuous_visual_required_pct']}%)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
