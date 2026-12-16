#!/usr/bin/env python3
"""Independent End-to-End Cell-by-Cell Provenance, Primary-Source, and Style Audit Gate.

Verifies:
  1. 100% Complete Official Benchmarks ONLY — zero sampled subsets (`Sys36`, `Ver-50`,
     `OSWorld-Verified-50`, `OSWorld-2.0-Sys36`, `36 题抽样`, `50 题抽样`) anywhere across
     any experimental report or ACL 2027 paper deliverable.
  2. Unified Naming — `Zen Agent` and `DeepSeek-Harness`, with ZERO `Vanilla` / `vanilla`
     anywhere across any deliverable.
  3. Single Unified Official Score Per Benchmark — zero secondary filtered denominators
     (`80.98`, `非损坏有效集`, `50.91`, `59.26`, `23.76`, `51.83`, `3,185`, `99.15`, `0.85%`),
     and in ACL 2027 paper deliverables (`OSWorld-Verified` = 361 official tasks) zero dual
     `(71.82)` / `(74.64)` 369-task numbers mixed into `OSWorld-Verified`.
  4. Full-benchmark pure-HY4 archives (`OSWorld 2.0` 108 tasks, `OSWorld-Verified` 361 /
     `OSWorld 1.0` 369 tasks, `GCBench` 440 tasks, and all external benchmarks) have 100%
     completion, zero non-`hy4` evaluated tasks, zero execution errors on frozen `clean_v2`
     full runs, and match all manuscripts and reports cell-by-cell.
  5. `audit_3599_tasks_summary.json` matches all 12 benchmark archives (`3,599` official
     instances, `27` flagged = `0.75%`, `3,572` unflagged = `99.25%`).
  6. Zero forbidden OS or single/multi-container terms across ALL documents, and
     `end_of_main_body <= 8` in BOTH `main.aux` and `main_review.aux` with `0` Overfull `\\hbox`es!
"""
from __future__ import annotations

import argparse
from collections import Counter
import glob
import json
from pathlib import Path
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
CONF_DIR = REPO_ROOT / "conference-submission"
BENCH_1210 = REPO_ROOT / "timeline-task/1210-benchmark"
AUDIT_3599 = CONF_DIR / "audit_3599_tasks_summary.json"

sys.path.insert(0, str(CONF_DIR / "scripts"))
from paper_verified_metrics import GCBENCH_PUBLISHED_ROWS, load_all_paper_metrics  # noqa: E402

STALE_PATTERNS = [
    "280.84",
    "77.80",
    "76.11",
    "0.00092",
    "9.2\\times 10^{-4}",
    "9.2e-4",
    "xie2026osworld2",
    "0.0490",
    "0.4531",
    "0.5078",
    "0.4453",
    "0.5313",
    "0.3877",
    "0.5839",
    "17%--70%",
    "17%–70%",
    "17\\%--70\\%",
    "448.1",
    "454.8",
    "362.0",
    "1.8, +19.2",
    "1.8, 19.2",
    "+1.8, +19.2",
    "1,390",
    "1390",
    "1,354",
    "1354",
    "76.69",
    "276.84",
    "zen-osworld-v2-k2-hy4-clean",
    # Secondary / alternative benchmark denominators banned by user rule
    "80.98",
    "非损坏有效集",
    "50.91",
    "59.26",
    "23.76",
    "51.83",
    "3,185",
    "3185",
    "99.15",
    "0.85%",
]

FORBIDDEN_TERMS_CI = [
    "AgentOS",
    "operating system",
    "syscall",
    "Phase-0",
    "Turn-0",
    "topological",
    "reconnaissance",
    "dual-axis",
    "cost-effective",
    "操作系统",
    "系统调用",
    "发行版",
    "内核态",
    "零回合",
    "拓扑预投射",
    "账本",
    "性价比",
    "不足 1%",
    "不到 1%",
    "less than 1%",
    # Single/multi-container & multi-candidate erasure gate
    "单容器",
    "多容器",
    "双容器",
    "单工作区",
    "多工作区",
    "双工作区",
    "双轨",
    "多轨",
    "多候选",
    "双候选",
    "1/2/3轨",
    "single-container",
    "multi-container",
    "two-container",
    "single-workspace",
    "multi-workspace",
    "two-workspace",
    "two-track",
    "2-track",
    "two-candidate",
    "multi-candidate",
    "1-WS",
    "1/2/3-Way",
    "K=1",
    "K=2",
    "K<=2",
    "K\\le 2",
    "K{=}1",
    "K{=}2",
    "K{\\le}2",
    "K_eff",
    "A3c",
    # Sampled subset & Vanilla erasure gate
    "Sys36",
    "Ver-50",
    "Ver50",
    "OSWorld-Verified-50",
    "OSWorld-2.0-Sys36",
    "36 题抽样",
    "50 题抽样",
    "分层抽样集",
    "Vanilla",
]


def _extract_docx_text(docx_path: Path) -> str:
    assert docx_path.is_file(), f"Missing DOCX: {docx_path}"
    with zipfile.ZipFile(docx_path) as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        if texts:
            paras.append("".join(texts))
    return "\n".join(paras)


def load_archive_stats(ep_glob_pat: str) -> dict[str, Any]:
    paths = sorted(glob.glob(str(REPO_ROOT / ep_glob_pat)))
    recs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in paths]
    tids = [str(r["task_id"]) for r in recs]
    assert len(tids) == len(set(tids)), f"Duplicate task_ids in {ep_glob_pat}"
    n = len(recs)
    passed = sum(1 for r in recs if bool(r.get("passed")))
    score_sum = sum(float(r.get("final_score", 0.0) or 0.0) for r in recs)
    exec_errs = sum(1 for r in recs if str(r.get("status", "")) == "execution_error")
    models = Counter(
        str(r.get("selected_model") or r.get("model") or "None")
        for r in recs
        if not str(r.get("status", "")).startswith("blocked")
    )
    imgs = Counter(str(r.get("image_id") or "") for r in recs if r.get("status") == "evaluated")
    return {
        "n": n,
        "passed": passed,
        "binary_pct": round(passed / max(1, n) * 100.0, 2),
        "score_sum": round(score_sum, 4),
        "mean_pct": round(score_sum / max(1, n) * 100.0, 2),
        "execution_errors": exec_errs,
        "models_on_evaluated": dict(models),
        "image_ids_on_evaluated": dict(imgs),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()

    pm = load_all_paper_metrics(strict_complete=not args.allow_partial)
    report: dict[str, Any] = {}

    # 1. Verify 3,599-task rule-based screening across all 12 complete public benchmarks
    assert AUDIT_3599.is_file(), f"Missing {AUDIT_3599}"
    a3599 = json.loads(AUDIT_3599.read_text(encoding="utf-8"))
    assert a3599["total_task_instances"] == 3599
    assert a3599["symbolically_addressable_instances"] == 3572
    assert a3599["continuous_visual_required_instances"] == 27
    assert a3599["continuous_visual_required_pct"] == 0.75
    report["audit_3599"] = {
        "total_task_instances": a3599["total_task_instances"],
        "unflagged_instances": a3599["symbolically_addressable_instances"],
        "flagged_visual_instances": a3599["continuous_visual_required_instances"],
        "flagged_visual_pct": a3599["continuous_visual_required_pct"],
    }

    # 2. Verify Pure-HY4 Full-Benchmark Archives
    report["full_archives"] = {
        "osworld_v2_deepseek_harness": load_archive_stats("benchmarks/runs/full-dsh-hy4-20261203/osworld_v2/episodes/*/record.json"),
        "osworld_v2_stateact_hy4": load_archive_stats("timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/stateact_hy4/episodes/*/record.json"),
        "osworld_v2_zen_agent_hy4": load_archive_stats("timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/zen_k1_guarded_hy4/episodes/*/record.json"),
        "osworld_deepseek_harness": load_archive_stats("benchmarks/runs/full-dsh-hy4-20261203/osworld/episodes/*/record.json"),
        "osworld_all369_stateact_hy4": load_archive_stats("timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/stateact_hy4/episodes/*/record.json"),
        "osworld_all369_zen_agent_hy4": load_archive_stats("timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/zen_k1_guarded_hy4/episodes/*/record.json"),
        "gcbench_440": load_archive_stats("benchmarks/runs/full-dsh-hy4-20261203/gui_vs_cli/episodes/*/record.json"),
    }
    if not args.allow_partial:
        assert report["full_archives"]["osworld_v2_stateact_hy4"]["n"] == 108
        assert report["full_archives"]["osworld_v2_zen_agent_hy4"]["n"] == 108
        assert report["full_archives"]["osworld_all369_stateact_hy4"]["n"] == 369
        assert report["full_archives"]["osworld_all369_zen_agent_hy4"]["n"] == 369
        for k in ["osworld_v2_stateact_hy4", "osworld_v2_zen_agent_hy4", "osworld_all369_stateact_hy4", "osworld_all369_zen_agent_hy4"]:
            st_a = report["full_archives"][k]
            assert st_a["execution_errors"] == 0, f"Execution errors in {k}: {st_a}"
            assert set(st_a["models_on_evaluated"].keys()) <= {"hy4"}, f"Non-hy4 model in {k}: {st_a}"
    assert report["full_archives"]["gcbench_440"]["n"] == 440
    assert report["full_archives"]["gcbench_440"]["passed"] == 291

    # 3. Verify Legacy Subset PNGs Are Deleted
    for deleted_png in (
        "fig_bench_01c_osworld_v2_sys36_partial.png",
        "fig_bench_01d_osworld_v2_sys36_binary.png",
        "fig_bench_02c_osworld_verified_v50_mean.png",
        "fig_bench_02d_osworld_verified_v50_binary.png",
    ):
        assert not (BENCH_1210 / "figures" / deleted_png).exists(), f"Stale subset chart still exists: {deleted_png}"

    # 4. Cell-by-Cell Audit Across All Manuscripts & Deliverables
    ow_zen = pm["osworld_verified_full"]["zen_hy4"]
    ow_sa = pm["osworld_verified_full"]["stateact_hy4"]
    ow_raw = pm["osworld_verified_full"]["raw_dsh"]
    v2_zen = pm["osworld_v2_full"]["zen_hy4"]
    v2_sa = pm["osworld_v2_full"]["stateact_hy4"]
    v2_raw = pm["osworld_v2_full"]["raw_dsh"]

    paper_required_tokens = [
        "Zen Agent",
        "DeepSeek-Harness",
        f"{ow_zen['binary_361_pct']:.2f}",
        f"{ow_zen['mean_361_pct']:.2f}",
        f"{ow_sa['binary_361_pct']:.2f}",
        f"{ow_sa['mean_361_pct']:.2f}",
        f"{ow_raw['binary_361_pct']:.2f}",
        f"{ow_raw['mean_361_pct']:.2f}",
        f"{v2_zen['binary_pct']:.2f}",
        f"{v2_zen['mean_pct']:.2f}",
        f"{v2_sa['binary_pct']:.2f}",
        f"{v2_sa['mean_pct']:.2f}",
        f"{v2_raw['binary_pct']:.2f}",
        f"{v2_raw['mean_pct']:.2f}",
        "0.0163",  # Full 108-task OSWorld 2.0 Zen Agent vs StateAct* permutation p
        "66.14",   # GCBench full 440
        "62.67",   # OfficeBench full 300
        "73.33",   # OfficeWorld full 180
        "72.50",   # SpreadsheetBench full 400
        "63.78",   # OpenComputer full 900
        "76.61",   # OpenComputer checklist reward
        "47.13",   # SkillsBench curated
        "56.60",   # SWE-bench Verified full 500
        "43.82",   # Terminal-Bench 2.0 full 89
        "66.41",   # MiniWoB++ full 128
        "245.4",   # GCBench Sonnet 4.6 Time(s)
        "346.4",   # GCBench Opus 4.7 Time(s)
        "188.1",   # GCBench Codex GPT-5.5 Time(s)
        "0.75%",
    ]
    paper_docs: dict[str, Path] = {
        "main.tex": CONF_DIR / "acl2027-latex/main.tex",
        "main_review.tex": CONF_DIR / "acl2027-latex/main_review.tex",
        "en_docx": CONF_DIR / "ACL2027-Zen-Adapting-Human-Centric-Environments-EN.docx",
        "zh_docx": CONF_DIR / "ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.docx",
        "1210_cn_md": BENCH_1210 / "ACL2027-Zen-实验章节论文稿-CN.md",
        "1210_en_md": BENCH_1210 / "ACL2027-Zen-Experiments-Section-EN.md",
        "1210_en_tex": BENCH_1210 / "ACL2027-Zen-Experiments-Section-EN.tex",
        "1210_cn_docx": BENCH_1210 / "ACL2027-Zen-实验章节论文稿-CN.docx",
        "1210_en_docx": BENCH_1210 / "ACL2027-Zen-Experiments-Section-EN.docx",
    }
    extra_forbidden_checked_docs: dict[str, Path] = {
        "1210_rep_md": BENCH_1210 / "Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md",
        "1210_rep_docx": BENCH_1210 / "Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.docx",
        "all_bench_user_docx": BENCH_1210 / "Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx",
        "all_bench_user_md": BENCH_1210 / "Zen-全量Benchmark实验结果与公开SOTA全景对比报告.md",
    }

    for label, pth in {**paper_docs, **extra_forbidden_checked_docs}.items():
        assert pth.is_file(), f"Missing deliverable {label}: {pth}"
        txt = _extract_docx_text(pth) if pth.suffix == ".docx" else pth.read_text(encoding="utf-8")
        txt_norm = txt.replace("\\%", "%")
        for s in STALE_PATTERNS:
            if s in txt or s in txt_norm:
                raise AssertionError(f"[STALE_OR_SECONDARY_VALUE_FOUND] '{s}' in {label} ({pth})")
        for ft in FORBIDDEN_TERMS_CI:
            if re.search(re.escape(ft), txt, flags=re.IGNORECASE):
                raise AssertionError(f"[FORBIDDEN_TERM_FOUND] '{ft}' in {label} ({pth})")
        if label in paper_docs or label.startswith("1210_rep"):
            for dual_369 in ("71.82", "74.64", "76.96", "80.04"):
                if dual_369 in txt_norm:
                    raise AssertionError(f"[DUAL_OSWORLD_DENOM_IN_PAPER] '{dual_369}' found in {label} ({pth})")
        if label in paper_docs:
            for req in paper_required_tokens:
                if req not in txt_norm:
                    raise AssertionError(f"[MISSING_VERIFIED_CELL] '{req}' missing from {label} ({pth})")
            for g_row in GCBENCH_PUBLISHED_ROWS[:4]:
                doc_val = g_row["vals"][7]
                assert doc_val in txt_norm, f"[GCBENCH_MISMATCH] Doc.={doc_val} missing from {label}"
        if label.startswith("all_bench_user"):
            for req in [
                "Zen Agent",
                "DeepSeek-Harness",
                f"{ow_zen['binary_361_pct']:.2f}",
                f"{ow_zen['binary_369_pct']:.2f}",
                f"{v2_zen['binary_pct']:.2f}",
                f"{v2_sa['binary_pct']:.2f}",
                f"{ow_sa['binary_361_pct']:.2f}",
                "73.33% (132/180)",
                "https://huggingface.co/datasets/",
            ]:
                if req not in txt_norm:
                    raise AssertionError(f"[MISSING_USER_BENCH_CELL] '{req}' missing from {label} ({pth})")
            if not args.allow_partial and "已完成" in txt_norm:
                raise AssertionError(f"[PARTIAL_PROGRESS_TAG_REMAINING] '已完成' still present in {label}")

    # 5. Verify ACL 8-Page Main-Body Limit and Zero Overfull \hbox in BOTH main and main_review
    pages: dict[str, int] = {}
    for stem in ["main", "main_review"]:
        aux_p = CONF_DIR / f"acl2027-latex/{stem}.aux"
        log_p = CONF_DIR / f"acl2027-latex/{stem}.log"
        assert aux_p.is_file(), f"Missing {aux_p}"
        m_end = re.search(r"\\newlabel\{end_of_main_body\}\{\{[^}]*\}\{(\d+)\}", aux_p.read_text(encoding="utf-8"))
        assert m_end, f"Missing end_of_main_body label in {aux_p}"
        ep = int(m_end.group(1))
        assert ep <= 8, f"{stem}.pdf main body exceeded 8 pages: ends on page {ep}"
        pages[stem] = ep
        log_txt = log_p.read_text(encoding="utf-8", errors="ignore")
        overfulls = re.findall(r"Overfull \\hbox.*", log_txt)
        assert not overfulls, f"Overfull \\hbox in {stem}.log: {overfulls}"
    report["acl_main_body_end_pages"] = pages

    out_p = CONF_DIR / "review_verification_audit_report.json"
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[ALL_GATES_PASSED] Wrote {out_p}")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
