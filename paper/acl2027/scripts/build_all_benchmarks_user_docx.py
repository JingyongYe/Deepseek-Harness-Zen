#!/usr/bin/env python3
"""Build Standalone User-Facing All-Benchmark Word Report & Visual Comparison Bar Charts.

Outputs:
  - `timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx`
  - `timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.md`
  - `timeline-task/1210-benchmark/figures/fig_bench_01a_*.png` .. `fig_bench_14b_*.png` (22 charts)

Enforces all user rules:
  1. Separate dedicated table per benchmark (`OSWorld 2.0`, `OSWorld-Verified`, `OSWorld 1.0`,
     and every other benchmark each in its own standalone table — 14 tables total) + 22 standalone
     per-metric bar charts.
  2. Unified ascending performance order from TOP to BOTTOM across ALL 14 tables and ALL 22 charts:
     lowest/worst performance at the TOP, highest/best performance at the BOTTOM ("按表现越高排的越后来放"),
     with 1-to-1 row correspondence between every table and its primary bar chart.
  3. 100% complete official benchmarks ONLY (zero sampled subsets `Sys36` / `Ver-50`), single unified
     official score per benchmark (zero secondary filtered denominators), unified naming (`Zen Agent`
     and `DeepSeek-Harness`, zero `Vanilla`), and 5-color visual coding (`Zen Agent` Red / `GUI` Blue /
     `CLI` Green × `HY4` Purple / `Other Models` Amber-Yellow).
  4. Exact official provenance for `OSWorld 2.0` (`https://osworld-v2.xlang.ai/` `official-results.json`
     distinguishing XLANG-official `official: true` runs vs. `official: false` vendor `Self-reported`
     PR #495 vs. `arXiv:2606.29537` paper baselines).
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import re
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
TASK_DIR = REPO / "timeline-task/1210-benchmark"
CLEAN_ROOT = TASK_DIR / "runs_clean_v2"
FULL_RUNS = REPO / "benchmarks/runs/full-dsh-hy4-20261203"
SAMPLES_JSON = TASK_DIR / "benchmark_samples_verified.json"
FIG_DIR = TASK_DIR / "figures"
OUT_MD = TASK_DIR / "Zen-全量Benchmark实验结果与公开SOTA全景对比报告.md"
OUT_DOCX = TASK_DIR / "Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx"

FORBIDDEN_SUBSTRINGS = [
    "单容器", "多容器", "双容器", "双轨", "多轨", "多候选", "双候选", "单工作区", "多工作区", "双工作区", "1/2/3轨",
    "single-container", "multi-container", "two-container", "single-workspace", "multi-workspace", "two-workspace",
    "two-track", "2-track", "two-candidate", "multi-candidate", "1-WS", "1/2/3-Way", "A3c",
    "K=1", "K=2", "K<=2", "K_eff",
    "AgentOS", "agentos", "syscall", "operating system", "操作系统", "系统调用", "发行版", "内核态",
    "Sys36", "sys36", "Ver-50", "Ver50", "OSWorld-Verified-50", "OSWorld-2.0-Sys36", "36 题抽样", "50 题抽样", "分层抽样集",
    "Vanilla", "vanilla",
    "80.98", "非损坏有效集", "59.26", "50.91", "23.76", "51.83",
]


def _configure_cjk_matplotlib() -> None:
    plt.rcParams["font.sans-serif"] = [
        "Noto Sans CJK SC", "Noto Sans CJK JP", "SimHei", "WenQuanYi Zen Hei", "DejaVu Sans"
    ]
    plt.rcParams["axes.unicode_minus"] = False


def _load_episodes(ep_glob_dir: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not ep_glob_dir.is_dir():
        return out
    for p in sorted(ep_glob_dir.glob("*/record.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
            out[str(r.get("task_id") or p.parent.name)] = r
        except Exception:
            pass
    return out


def _compute_osworld_metrics() -> dict[str, Any]:
    tn = json.loads(
        (REPO / "benchmarks/data/upstream/osworld/evaluation_examples/test_nogdrive.json").read_text(encoding="utf-8")
    )
    ids_361 = sorted({tid for lst in tn.values() for tid in lst})
    ta = json.loads(
        (REPO / "benchmarks/data/upstream/osworld/evaluation_examples/test_all.json").read_text(encoding="utf-8")
    )
    ids_369 = sorted({tid for lst in ta.values() for tid in lst})
    ids_108 = [f"{i:03d}" for i in range(1, 109)]

    def _agg(rmap: dict[str, dict[str, Any]], id_list: list[str]) -> dict[str, Any]:
        done = [rmap[t] for t in id_list if t in rmap]
        n_tot = len(id_list)
        n_done = len(done)
        assert n_done == n_tot, f"Expected {n_tot} tasks, found {n_done}"
        passed = sum(1 for r in done if bool(r.get("passed")))
        ssum = sum(float(r.get("final_score", 0.0) or 0.0) for r in done)
        return {
            "n_total": n_tot,
            "n_done": n_done,
            "complete": True,
            "passed": passed,
            "bin_pct": round(passed / n_tot * 100.0, 2),
            "score_sum": round(ssum, 4),
            "mean_pct": round(ssum / n_tot * 100.0, 2),
        }

    zen_369_map = _load_episodes(CLEAN_ROOT / "osworld_all369/zen_k1_guarded_hy4/episodes")
    sa_369_map = _load_episodes(CLEAN_ROOT / "osworld_all369/stateact_hy4/episodes")
    dsh_369_map = _load_episodes(FULL_RUNS / "osworld/episodes")

    zen_v2_map = _load_episodes(CLEAN_ROOT / "osworld_v2_all/zen_k1_guarded_hy4/episodes")
    sa_v2_map = _load_episodes(CLEAN_ROOT / "osworld_v2_all/stateact_hy4/episodes")
    dsh_v2_map = _load_episodes(FULL_RUNS / "osworld_v2/episodes")

    return {
        "zen_osw_361": _agg(zen_369_map, ids_361),
        "zen_osw_369": _agg(zen_369_map, ids_369),
        "sa_osw_361": _agg(sa_369_map, ids_361),
        "sa_osw_369": _agg(sa_369_map, ids_369),
        "dsh_osw_361": _agg(dsh_369_map, ids_361),
        "dsh_osw_369": _agg(dsh_369_map, ids_369),
        "zen_v2_108": _agg(zen_v2_map, ids_108),
        "sa_v2_108": _agg(sa_v2_map, ids_108),
        "dsh_v2_108": _agg(dsh_v2_map, ids_108),
    }


def _load_full_summary(name: str) -> dict[str, Any]:
    return json.loads((FULL_RUNS / name / "summary.json").read_text(encoding="utf-8"))


def build_all_14_benchmarks() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    samples = json.loads(SAMPLES_JSON.read_text(encoding="utf-8"))
    osw = _compute_osworld_metrics()

    gvc = _load_full_summary("gui_vs_cli")
    oc = _load_full_summary("opencomputer")
    ssb = _load_full_summary("spreadsheetbench")
    ob = _load_full_summary("officebench")
    ow = _load_full_summary("officeworld")
    skb_no = _load_full_summary("skillsbench_no_skills")
    skb_cur = _load_full_summary("skillsbench_curated_skills")
    tb2 = _load_full_summary("terminal_bench_2")
    swe = _load_full_summary("swebench")
    swesk_no = _load_full_summary("swe_skills_bench_none")
    swesk_one = _load_full_summary("swe_skills_bench_one")
    mw = _load_full_summary("miniwob")

    z_v2, sa_v2, dsh_v2 = osw["zen_v2_108"], osw["sa_v2_108"], osw["dsh_v2_108"]
    z_361, sa_361, dsh_361 = osw["zen_osw_361"], osw["sa_osw_361"], osw["dsh_osw_361"]
    z_369, sa_369, dsh_369 = osw["zen_osw_369"], osw["sa_osw_369"], osw["dsh_osw_369"]

    def _fmt_prog(m: dict[str, Any], label_bin: str = "Binary", label_mean: str = "Mean") -> str:
        return f"{m['bin_pct']:.2f}% {label_bin} ({m['passed']}/{m['n_total']}) / {m['mean_pct']:.2f}% {label_mean}"

    suites: list[dict[str, Any]] = [
        # ======================================================================
        # 1. OSWorld 2.0 (108 tasks) — Sorted Ascending by Official Primary Metric (Binary %, then Partial %)
        # ======================================================================
        {
            "idx": 1,
            "key": "osworld_v2",
            "title": "OSWorld 2.0（108 道长程跨应用与自托管 Web 工作流任务，2026）",
            "tier": "★ 2026 高难度长程旗舰基准（全量 108 题官方设置下，Zen Agent+HY4 双指标全面击败同模型 StateAct+HY4 与 DeepSeek-Harness+HY4，且二值全通率超越原论文港大官方实测的 Claude Opus 4.8 与 GPT-5.5；高于 Zen Agent 的榜单高分中，Claude Opus 5 与 GPT-5.6 Sol 为港大 XLANG 团队官方实测 [official: true]，MiniMax M3.1 Flash 为官网显式标注的厂商自报 [official: false, Self-reported PR #495]，StateAct [Opus 4.8] 为 Salesforce 论文报告值）",
            "denom": "108 题（全量含 5 道实时硬件渲染题与 2 道外部自建 GitLab 题保留于 108 分母计 0）",
            "metric_def": "Binary Completion Rate（官网默认主排序指标 `defaultMetric: binaryAccuracy`，全部检查点 100% 满分比例 %）与 Partial Checkpoint Score（单题平均 27.25 个检查点均分 %）",
            "rows": [
                {
                    "perf_sort": (2.80, 21.50),
                    "agent": "OSWorld-V2 Official E2E GUI (standard, 原论文)",
                    "model": "Qwen 3.7-Plus",
                    "paradigm": "GUI",
                    "score": "2.80% Binary / 21.50% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* 原论文 & 官网首批 v2026.06.24（`official: true`，港大 XLANG 官方调用 `mm_agents/qwen` 500 步实测，附在线轨迹回放），https://arxiv.org/abs/2606.29537 · https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (4.60, 1),
                    "agent": "OSWorld-V2 Official E2E GUI (standard, 原论文)",
                    "model": "Kimi 2.6",
                    "paradigm": "GUI",
                    "score": "4.60% Binary / 22.10% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* 原论文 & 官网首批 v2026.06.24 (`official: true`), https://arxiv.org/abs/2606.29537 · https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (4.60, 2),
                    "agent": "OSWorld-V2 Official E2E GUI (standard, 原论文)",
                    "model": "MiniMax M3",
                    "paradigm": "GUI",
                    "score": "4.60% Binary / 22.30% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* 原论文 & 官网首批 v2026.06.24 (`official: true`), https://arxiv.org/abs/2606.29537 · https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (dsh_v2["bin_pct"], dsh_v2["mean_pct"]),
                    "is_hy4_ref": True,
                    "agent": "DeepSeek-Harness",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{dsh_v2['bin_pct']:.2f}% Binary ({dsh_v2['passed']}/108) / {dsh_v2['mean_pct']:.2f}% Partial",
                    "source": "本文同模型 HY4 在官方完整 108 题全集上对照实测（`@deepseek-ai/dsh-root 0.2.2-alpha.2`）",
                },
                {
                    "perf_sort": (8.30, 41.50),
                    "agent": "OSWorld-V2 Official E2E GUI (batch tool, 原论文)",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "GUI",
                    "score": "8.30% Binary / 41.50% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* 原论文 & 官网首批 v2026.06.24 (`official: true`), https://arxiv.org/abs/2606.29537 · https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (11.10, 42.00),
                    "agent": "StateAct (Salesforce 论文报告, Sonnet 基座)",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "CLI",
                    "score": "11.10% Binary / 42.00% Partial",
                    "source": "Yang et al. (2026) *StateAct: Program State, before Pixels*, Table 4(b) (p. 7), https://arxiv.org/abs/2607.22798",
                },
                {
                    "perf_sort": (13.00, 49.50),
                    "agent": "OSWorld-V2 Official E2E GUI (batch tool, 原论文)",
                    "model": "GPT-5.5 (xhigh)",
                    "paradigm": "GUI",
                    "score": "13.00% Binary / 49.50% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* 原论文 & 官网首批 v2026.06.24（`official: true`，港大 XLANG 官方调用 `mm_agents/gpt_response_api` 500 步实测，附在线轨迹回放），https://arxiv.org/abs/2606.29537 · https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (15.70, 45.90),
                    "agent": "Bash-Only Pure Shell CLI Agent（纯终端命令行基线）",
                    "model": "Claude Opus 4.8",
                    "paradigm": "CLI",
                    "score": "15.70% Binary / 45.90% Partial",
                    "source": "Yang et al. (2026) *StateAct: Program State, before Pixels*, Table 4(a) Opus 4.8 Bash-only diagnostics (p. 7), https://arxiv.org/abs/2607.22798",
                },
                {
                    "perf_sort": (18.20, 48.91),
                    "agent": "OSWorld-V2 Official E2E GUI (batch tool, 原论文)",
                    "model": "Claude Opus 4.7 (max)",
                    "paradigm": "GUI",
                    "score": "18.20% Binary / 48.91% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* 原论文 & 官网首批 v2026.06.24 (`official: true`), https://arxiv.org/abs/2606.29537 · https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (sa_v2["bin_pct"], sa_v2["mean_pct"]),
                    "is_hy4_ref": True,
                    "agent": "StateAct（本地同模型复测）",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": _fmt_prog(sa_v2, "Binary", "Partial"),
                    "source": "按 Salesforce AI Research *StateAct: Program State, before Pixels* (2026, https://arxiv.org/abs/2607.22798) 架构将底层模型替换为 HY4 在官方完整 108 题全集上同设置实测",
                },
                {
                    "perf_sort": (20.60, 54.80),
                    "agent": "OSWorld-V2 Official E2E GUI (batched tool, 原论文)",
                    "model": "Claude Opus 4.8 (max)",
                    "paradigm": "GUI",
                    "score": "20.60% Binary / 54.80% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* 原论文 & 官网首批 v2026.06.24（`official: true`，港大 XLANG 官方调用 `mm_agents/anthropic` 500 步实测），https://arxiv.org/abs/2606.29537 · https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (z_v2["bin_pct"], z_v2["mean_pct"]),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": _fmt_prog(z_v2, "Binary", "Partial"),
                    "source": "本文在官方完整 108 题全集上按原版隔离 Judge (`Task_XXX.evaluate`) 实测（1,800s 标准时限）",
                },
                {
                    "perf_sort": (26.85, 62.01),
                    "agent": "OSWorld-V2 E2E GUI (Self-reported PR #495, v26.08)",
                    "model": "MiniMax M3.1 Flash",
                    "paradigm": "GUI",
                    "score": "26.85% Binary / 62.01% Partial",
                    "source": "OSWorld 2.0 官网 Foundation E2E GUI 榜动态更新（`official: false`，不在原论文中；官网脚注 3 明确标注为厂商自报 `Self-reported` 两轮均值，附 HF 轨迹 `JethroPeng/osworld-v2-m31flash-e6ba948-20261029` 与代码 PR #495），https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (26.90, 61.60),
                    "agent": "StateAct (Salesforce AI Research)",
                    "model": "Claude Opus 4.8",
                    "paradigm": "CLI",
                    "score": "26.90% Binary / 61.60% Partial",
                    "source": "Yang et al. (2026) *StateAct: Program State, before Pixels, for Long-Horizon Computer-Use Agents*, Table 2 & 4c（arXiv 论文报告成绩，未登官网 E2E 榜），https://arxiv.org/abs/2607.22798",
                },
                {
                    "perf_sort": (27.34, 62.72),
                    "agent": "OSWorld-V2 Official E2E GUI (batch tool, v26.08)",
                    "model": "GPT-5.6 Sol (max)",
                    "paradigm": "GUI",
                    "score": "27.34% Binary / 62.72% Partial",
                    "source": "OSWorld 2.0 官网 Foundation E2E GUI 榜动态更新（`official: true`，不在 2026.06 原论文中；官网脚注 2 注明由港大 XLANG 官方团队调用 `mm_agents/gpt_response_api` 500 步实测 2 轮 108 题取平均），https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (31.43, 68.31),
                    "agent": "OSWorld-V2 Official E2E GUI (batch tool, v26.08)",
                    "model": "Claude Opus 5 (max)",
                    "paradigm": "GUI",
                    "score": "31.43% Binary / 68.31% Partial",
                    "source": "OSWorld 2.0 官网 Foundation E2E GUI 榜动态更新（`official: true`，不在 2026.06 原论文中；官网脚注 2 注明由港大 XLANG 官方团队调用 `mm_agents/anthropic` 500 步实测 7 轮 108 题取平均），https://osworld-v2.xlang.ai/",
                },
                {
                    "perf_sort": (44.33, 77.67),
                    "agent": "OSWorld-V2 Official E2E GUI (batch tool, v2.1)",
                    "model": "Claude Opus 5 (max)",
                    "paradigm": "GUI",
                    "score": "44.33% Binary / 77.67% Partial",
                    "source": "OSWorld 2.0 官网 Foundation E2E GUI 榜 v2.1 最高分（`official: true`，不在 2026.06 原论文中；由港大 XLANG 官方团队在 `osworld-v2.1` 环境调用 `mm_agents/anthropic` + `max` 推理档位 500 步实测，单题均输出 107.9K tokens），https://osworld-v2.xlang.ai/",
                },
            ],
            "sample": samples["osworld_v2"],
        },

        # ======================================================================
        # 2. OSWorld-Verified (361 tasks) — Sorted Ascending by Mean Task Score (%)
        # ======================================================================
        {
            "idx": 2,
            "key": "osworld_verified",
            "title": "OSWorld-Verified（361 道官方去 OAuth 核验桌面任务集，2025–2026 主流榜单口径）",
            "tier": "○ 经典桌面权威主榜（Zen Agent+HY4 达 76.30% Mean 跨模型超越 GPT-5.4 CUA 75.0% 与 ACL'26 OS-Symphony 65.84%，但同模型 HY4 下低于 StateAct+HY4 的 81.81% Mean，适合作为辅助支撑基准）",
            "denom": "361 题（官方 `test_nogdrive.json` 标准核验全集，剔除 8 道需私人 Google 账号登录的云端 OAuth 题）",
            "metric_def": "Mean Task Score (%) 与 Binary Pass Rate (%)（原版 `desktop_env/evaluators` 121 个评分函数逐题判定）",
            "rows": [
                {
                    "perf_sort": (25.20,),
                    "agent": "OSWorld-MCP Tool Agent (ICLR 2026, 158 App Tools)",
                    "model": "OpenAI o3",
                    "paradigm": "CLI",
                    "score": "25.20% Mean",
                    "source": "Jia et al. (ICLR 2026) *OSWorld-MCP: Benchmarking MCP Tool Invocation*, Table 1 (50-step MCP), https://arxiv.org/abs/2510.24563",
                },
                {
                    "perf_sort": (27.20,),
                    "agent": "OSWorld-MCP Tool Agent (ICLR 2026, 158 App Tools)",
                    "model": "Gemini-2.5-Pro",
                    "paradigm": "CLI",
                    "score": "27.20% Mean",
                    "source": "Jia et al. (ICLR 2026) *OSWorld-MCP: Benchmarking MCP Tool Invocation*, Table 1 (50-step MCP), https://arxiv.org/abs/2510.24563",
                },
                {
                    "perf_sort": (35.73,),
                    "agent": "CoAct-1 Programmer-Only（纯代码编程 CLI 代理）",
                    "model": "OpenAI o4-mini",
                    "paradigm": "CLI",
                    "score": "35.73% Mean",
                    "source": "Song et al. (2025) *CoAct-1: Computer-using Agents with Coding as Actions*, Table 4 Pure-Coding Programmer ablation (p. 8), https://arxiv.org/abs/2508.03923",
                },
                {
                    "perf_sort": (38.10,),
                    "agent": "OpenAI Operator",
                    "model": "CUA (GPT-4o-based)",
                    "paradigm": "GUI",
                    "score": "38.10% Mean",
                    "source": "OpenAI *Computer-Using Agent System Card* (Jan 2025), https://openai.com/index/computer-using-agent/",
                },
                {
                    "perf_sort": (dsh_361["mean_pct"],),
                    "is_hy4_ref": True,
                    "agent": "DeepSeek-Harness",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{dsh_361['bin_pct']:.2f}% Binary ({dsh_361['passed']}/361) / {dsh_361['mean_pct']:.2f}% Mean",
                    "source": "本文同模型 HY4 在官方完整 361 题全集上对照实测（`@deepseek-ai/dsh-root 0.2.2-alpha.2`）",
                },
                {
                    "perf_sort": (43.30,),
                    "agent": "OSWorld-MCP Tool Agent (ICLR 2026, 158 App Tools)",
                    "model": "Claude-4-Sonnet",
                    "paradigm": "CLI",
                    "score": "43.30% Mean",
                    "source": "Jia et al. (ICLR 2026) *OSWorld-MCP: Benchmarking MCP Tool Invocation*, Table 1 (50-step MCP), https://arxiv.org/abs/2510.24563",
                },
                {
                    "perf_sort": (45.00,),
                    "agent": "OpenCUA",
                    "model": "OpenCUA-72B",
                    "paradigm": "GUI",
                    "score": "45.00% Mean",
                    "source": "Wang et al. (2025) *OpenCUA: Open Foundations for Computer-Use Agents*, https://arxiv.org/abs/2508.09123",
                },
                {
                    "perf_sort": (47.50,),
                    "agent": "UI-TARS-2",
                    "model": "UI-TARS-2",
                    "paradigm": "GUI",
                    "score": "47.50% Mean",
                    "source": "Seed Team (2025) *UI-TARS-2 Technical Report*, https://arxiv.org/abs/2509.02544",
                },
                {
                    "perf_sort": (48.10,),
                    "agent": "AutoGLM-OS (ComputerRL)",
                    "model": "AutoGLM-OS-9B",
                    "paradigm": "GUI",
                    "score": "48.10% Mean",
                    "source": "Lai et al. (2025) *ComputerRL: Scaling End-to-End Online Reinforcement Learning for Computer Use Agents*, https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (49.50,),
                    "agent": "Agent-S2.5 (OSWorld-MCP, ICLR 2026)",
                    "model": "Claude-4-Sonnet + MCP",
                    "paradigm": "GUI",
                    "score": "49.50% Binary/Mean",
                    "source": "*OSWorld-MCP: Benchmarking MCP Tool Invocation In Computer-Use Agents* (ICLR 2026), https://arxiv.org/abs/2510.24563",
                },
                {
                    "perf_sort": (56.70,),
                    "agent": "EvoCUA",
                    "model": "EvoCUA-32B",
                    "paradigm": "GUI",
                    "score": "56.70% Mean",
                    "source": "Xue et al. (2026) *EvoCUA* & OSWorld-Verified Official Leaderboard, https://osworld-v1.xlang.ai/",
                },
                {
                    "perf_sort": (60.76,),
                    "agent": "CoAct-1（Code-First 编程主导多智能体）",
                    "model": "o3 + o4-mini Programmer",
                    "paradigm": "CLI",
                    "score": "60.76% Mean",
                    "source": "Song et al. (2025) *CoAct-1: Computer-using Agents with Coding as Actions*, Table 1 & 3, https://arxiv.org/abs/2508.03923",
                },
                {
                    "perf_sort": (65.84,),
                    "agent": "OS-Symphony (ACL 2026 Long Paper SOTA)",
                    "model": "GPT-5 + UI-TARS-1.5-7B",
                    "paradigm": "GUI",
                    "score": "65.84% Mean (50-step)",
                    "source": "*OS-Symphony: A Holistic Framework for Robust and Generalist Computer-Using Agent* (ACL 2026), https://aclanthology.org/2026.acl-long.1021/",
                },
                {
                    "perf_sort": (69.90,),
                    "agent": "Agent-S3 (Simular AI)",
                    "model": "GPT-5 + UI-TARS-1.5-7B",
                    "paradigm": "GUI",
                    "score": "69.90% Mean (100-step)",
                    "source": "OSWorld-Verified Official Verified Leaderboard, https://osworld-v1.xlang.ai/",
                },
                {
                    "perf_sort": (72.50,),
                    "agent": "OSWorld Official E2E GUI (Anthropic CUA)",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "GUI",
                    "score": "72.50% Mean",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (73.10,),
                    "agent": "OSWorld Official E2E GUI (Kimi CUA)",
                    "model": "Kimi-K2.6",
                    "paradigm": "GUI",
                    "score": "73.10% Mean",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (75.00,),
                    "agent": "OSWorld Official E2E GUI (OpenAI Responses API)",
                    "model": "GPT-5.4",
                    "paradigm": "GUI",
                    "score": "75.00% Mean",
                    "source": "Wei et al. (2026) *OpenComputer: Verifiable Software Worlds for Computer-Use Agents*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (75.19,),
                    "agent": "OSWorld E2E GUI (MiniMax M3.1)",
                    "model": "MiniMax M3.1",
                    "paradigm": "GUI",
                    "score": "75.19% Mean",
                    "source": "OSWorld-Verified Official Leaderboard (2026), https://osworld-v1.xlang.ai/",
                },
                {
                    "perf_sort": (z_361["mean_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": _fmt_prog(z_361, "Binary", "Mean"),
                    "source": "本文在官方 `test_nogdrive.json` 完整 361 题全集上按原版 `desktop_env` 隔离 Judge 实测",
                },
                {
                    "perf_sort": (80.90,),
                    "agent": "OSWorld Official E2E GUI (StateAct 论文对照基线)",
                    "model": "Claude Opus 4.8",
                    "paradigm": "GUI",
                    "score": "77.30% Binary / 80.90% Mean",
                    "source": "Yang et al. (2026) *StateAct*, Table 4c, https://arxiv.org/abs/2607.22798",
                },
                {
                    "perf_sort": (sa_361["mean_pct"],),
                    "is_hy4_ref": True,
                    "agent": "StateAct（本地同模型复测）",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": _fmt_prog(sa_361, "Binary", "Mean"),
                    "source": "按 *StateAct* (arXiv:2607.22798) 架构替换为 HY4 在官方 `test_nogdrive.json` 完整 361 题全集上同设置实测",
                },
                {
                    "perf_sort": (81.90,),
                    "agent": "StateAct (Salesforce AI Research)",
                    "model": "Claude Opus 4.8",
                    "paradigm": "CLI",
                    "score": "78.40% Binary / 81.90% Mean",
                    "source": "Yang et al. (2026) *StateAct: Program State, before Pixels*, Table 4c, https://arxiv.org/abs/2607.22798",
                },
                {
                    "perf_sort": (83.39,),
                    "agent": "OSWorld Official E2E GUI (batch tool)",
                    "model": "Claude Opus 5 max",
                    "paradigm": "GUI",
                    "score": "83.39% Mean",
                    "source": "OSWorld-Verified Official Leaderboard (2026), https://osworld-v1.xlang.ai/",
                },
            ],
            "sample": samples["osworld_verified"],
        },

        # ======================================================================
        # 3. OSWorld 1.0 (369 full original tasks) — Sorted Ascending by Full-369 Mean (%)
        # ======================================================================
        {
            "idx": 3,
            "key": "osworld_v1",
            "title": "OSWorld 1.0（369 道 NeurIPS 2024 原始完整分母任务集，含 8 道云端 OAuth 题计 0）",
            "tier": "○ 经典传承对照（建议与 OSWorld-Verified 区分说明分母；Zen Agent+HY4 在官方完整 369 题分母下达 74.64% Mean，超越原论文人类基准 72.36%）",
            "denom": "369 题（`test_all.json` 原始全集，其中 8 道 Google Drive 私人 OAuth 题严格保留在 369 分母中记 0.0 分）",
            "metric_def": "Full-369 Mean Task Score (%) 与 Binary Pass Rate (%)",
            "rows": [
                {
                    "perf_sort": (1.12,),
                    "agent": "OSWorld Screen+A11y Agent",
                    "model": "CogAgent-18B",
                    "paradigm": "GUI",
                    "score": "1.12%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (1.61,),
                    "agent": "OSWorld Symbolic Text->Python Code Agent",
                    "model": "Llama-3-70B",
                    "paradigm": "CLI",
                    "score": "1.61%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 5 Pure-Text A11y->Python Code (no screenshots), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (5.40,),
                    "agent": "OSWorld Screen+A11y Agent",
                    "model": "Gemini-1.5-Pro",
                    "paradigm": "GUI",
                    "score": "5.40%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (6.72,),
                    "agent": "OSWorld Screen+A11y Agent",
                    "model": "Claude-3-Opus",
                    "paradigm": "GUI",
                    "score": "6.72%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (6.87,),
                    "agent": "OSWorld Symbolic Text->Python Code Agent",
                    "model": "Qwen-Max",
                    "paradigm": "CLI",
                    "score": "6.87%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 5 Pure-Text A11y->Python Code (no screenshots), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (10.30,),
                    "agent": "Aguvis Pure-Vision Agent",
                    "model": "Aguvis-72B",
                    "paradigm": "GUI",
                    "score": "10.30%",
                    "source": "Xu et al. (ICML 2025) *Aguvis: Unified Pure Vision Agents for Autonomous GUI Interaction*, https://arxiv.org/abs/2412.04454",
                },
                {
                    "perf_sort": (11.21,),
                    "agent": "OSWorld Screen+A11y Agent",
                    "model": "GPT-4o",
                    "paradigm": "GUI",
                    "score": "11.21%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (11.36,),
                    "agent": "OSWorld Symbolic Text->Python Code Agent",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "11.36%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 5 Pure-Text A11y->Python Code (no screenshots), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (12.24, 1),
                    "agent": "OSWorld Symbolic Text->Python Code Agent",
                    "model": "GPT-4",
                    "paradigm": "CLI",
                    "score": "12.24%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 5 Pure-Text A11y->Python Code (no screenshots), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (12.24, 2),
                    "agent": "OSWorld SoM Agent",
                    "model": "GPT-4V (Set-of-Marks)",
                    "paradigm": "GUI",
                    "score": "12.24%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (15.20,),
                    "agent": "Aria-UI Grounding Agent",
                    "model": "GPT-4o + Aria-UI",
                    "paradigm": "GUI",
                    "score": "15.20%",
                    "source": "Yang et al. (2024) *Aria-UI: Visual Grounding for GUI Instructions*, Table 3, https://arxiv.org/abs/2412.16256",
                },
                {
                    "perf_sort": (18.70,),
                    "agent": "UI-TARS-DPO (7B)",
                    "model": "UI-TARS-7B-DPO",
                    "paradigm": "GUI",
                    "score": "18.70% (50-step)",
                    "source": "Qin et al. (2025) *UI-TARS*, Table 2, https://arxiv.org/abs/2501.12326",
                },
                {
                    "perf_sort": (22.00,),
                    "agent": "Anthropic Computer Use",
                    "model": "Claude 3.5 Sonnet (2024-10)",
                    "paradigm": "GUI",
                    "score": "22.00% (50-step)",
                    "source": "Anthropic *Developing a computer use model* (Oct 2024), https://www.anthropic.com/news/3-5-models-and-computer-use",
                },
                {
                    "perf_sort": (24.60,),
                    "agent": "UI-TARS-DPO",
                    "model": "UI-TARS-72B-DPO",
                    "paradigm": "GUI",
                    "score": "24.60% (50-step)",
                    "source": "Qin et al. (2025) *UI-TARS*, Table 2, https://arxiv.org/abs/2501.12326",
                },
                {
                    "perf_sort": (26.20,),
                    "agent": "Programmatic API-Tool Agent (ComputerRL Ablation)",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "26.20%",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 3 API-integrated framework ablation (p. 7), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (34.50,),
                    "agent": "Agent-S2 (COLM 2025)",
                    "model": "Claude 3.7 Sonnet + UI-TARS-72B",
                    "paradigm": "GUI",
                    "score": "34.50% (50-step)",
                    "source": "Agashe et al. (COLM 2025) *Agent S2: Compositional Generalist-Specialist Framework for Computer Use Agents*, https://arxiv.org/abs/2504.00906",
                },
                {
                    "perf_sort": (35.30,),
                    "agent": "InfantAgent（Bash/Code 工具集成逻辑代理）",
                    "model": "Claude 3.5 Sonnet / GPT-4o",
                    "paradigm": "CLI",
                    "score": "35.30%",
                    "source": "Lei et al. (2024) *InfantAgent: A Tool-Integrated, Logic-Driven Agent* (arXiv:2411.01114) & ComputerRL Table 1, https://arxiv.org/abs/2411.01114",
                },
                {
                    "perf_sort": (dsh_369["mean_pct"],),
                    "is_hy4_ref": True,
                    "agent": "DeepSeek-Harness",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{dsh_369['bin_pct']:.2f}% Binary ({dsh_369['passed']}/369) / {dsh_369['mean_pct']:.2f}% Mean",
                    "source": "本文同模型 HY4 在全量 369 题上对照实测",
                },
                {
                    "perf_sort": (72.36,),
                    "agent": "Human Reference（原论文人类专家上界）",
                    "model": "Human",
                    "paradigm": "人类桌面 GUI 操作",
                    "score": "72.36%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld: Benchmarking Multimodal Agents for Open-Ended Tasks in Real Computer Environments*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (z_369["mean_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": _fmt_prog(z_369, "Binary", "Mean"),
                    "source": "本文在 `test_all.json` 全量 369 题（8 道 OAuth 题不剔除记 0）上原版隔离 Judge 实测",
                },
                {
                    "perf_sort": (sa_369["mean_pct"],),
                    "is_hy4_ref": True,
                    "agent": "StateAct（本地同模型复测）",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": _fmt_prog(sa_369, "Binary", "Mean"),
                    "source": "按 *StateAct* (arXiv:2607.22798) 架构替换为 HY4 在 `test_all.json` 全量 369 题（8 道 OAuth 题记 0）上实测",
                },
            ],
            "sample": samples["osworld_v1"],
        },

        # ======================================================================
        # 4. GCBench / GUI-vs-CLI (440 tasks) — Sorted Ascending by Full Pass Rate (%)
        # ======================================================================
        {
            "idx": 4,
            "key": "gcbench",
            "title": "GCBench / GUI-vs-CLI（440 道跨 18 款桌面软件与 12 类工作流统一基准，2026）",
            "tier": "★ 首选主推基准（2026 最新模态对比基准，Zen Agent+HY4 达 66.14% 全面击败原论文最强 GPT-5.4 视觉代理 59.1% 与最强 Codex+GPT-5.5 技能 CLI 48.2%！）",
            "denom": "440 题（跨 GIMP/Krita/Draw.io/Audacity/MuseScore/Obsidian/Zotero/FreeCAD/CloudCompare/RenderDoc/LibreOffice/Shotcut/OBS/Zoom/Godot4/Chrome 18 款真实桌面应用）",
            "metric_def": "Full Pass Rate（全部验证检查点 100% 通过率 %）与平均单题耗时 Time (s)",
            "rows": [
                {
                    "perf_sort": (19.30,),
                    "agent": "Qwen3.5 Open-Source GUI Agent",
                    "model": "Qwen3.5-27B",
                    "paradigm": "GUI",
                    "score": "19.30% Full Pass",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (23.90,),
                    "agent": "EvoCUA Open-Source GUI Agent",
                    "model": "EvoCUA-32B",
                    "paradigm": "GUI",
                    "score": "23.90% Full Pass",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (24.30, 1),
                    "agent": "Anthropic Claude Code + CLI-Anything Skills",
                    "model": "Claude Opus 4.7",
                    "paradigm": "CLI",
                    "score": "24.30% Full Pass (Time: 248.8s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (24.30, 2),
                    "agent": "OpenAI Codex CLI + CLI-Anything Skills",
                    "model": "GPT-5.4",
                    "paradigm": "CLI",
                    "score": "24.30% Full Pass (Time: 254.4s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (25.20,),
                    "agent": "Anthropic Claude Code + CLI-Anything Skills",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "CLI",
                    "score": "25.20% Full Pass (Time: 208.6s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (38.60,),
                    "agent": "Screen-Only GUI Agent",
                    "model": "Kimi-K2.6",
                    "paradigm": "GUI",
                    "score": "38.60% Full Pass (Time: 1421.2s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (48.20,),
                    "agent": "OpenAI Codex CLI + CLI-Anything Skills（原论文最强 CLI 技能代理）",
                    "model": "GPT-5.5",
                    "paradigm": "CLI",
                    "score": "48.20% Full Pass (Time: 188.1s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (49.10,),
                    "agent": "Screen-Only GUI Agent",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "GUI",
                    "score": "49.10% Full Pass (Time: 245.4s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (55.90,),
                    "agent": "Screen-Only GUI Agent",
                    "model": "Claude Opus 4.7",
                    "paradigm": "GUI",
                    "score": "55.90% Full Pass (Time: 346.4s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "perf_sort": (59.10,),
                    "agent": "Screen-Only GUI Agent（原论文最强无泄漏真实基线）",
                    "model": "GPT-5.4",
                    "paradigm": "GUI",
                    "score": "59.10% Full Pass (Time: 455.8s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI: Execution Bottlenecks in Screen-Only and Skill-Mediated Computer-Use Agents*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551 · https://huggingface.co/datasets/rebeccazzzz/gui-vs-cli",
                },
                {
                    "perf_sort": (gvc["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{gvc['pass_rate_pct']:.2f}% Full Pass ({gvc['passed_binary']}/440) (Time: {gvc['mean_wall_time_s']:.1f}s)",
                    "source": "本文在官方 HF 440 题全集上按原版 `verifiers/<app>/verifier.py` 事后隔离验证实测（较 GPT-5.4 最强 GUI 提升 +7.04 pp 且提速 2.0 倍，较 Codex+GPT-5.5 技能 CLI 提升 +17.94 pp）",
                },
                {
                    "perf_sort": (69.30,),
                    "agent": "Codex CLI + Verifier-Guided Patched Skills*（含验证器泄漏的人工补丁诊断参照）",
                    "model": "GPT-5.5",
                    "paradigm": "CLI",
                    "score": "69.30%* (Time: 162.6s，非盲测参照)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 2 Diagnostic Patched Reference (p. 6), https://github.com/rebeccaz4/gui-vs-cli",
                },
            ],
            "sample": samples["gcbench"],
        },

        # ======================================================================
        # 5. OpenComputer (900 tasks) — Sorted Ascending by Full Task Success Rate (%)
        # ======================================================================
        {
            "idx": 5,
            "key": "opencomputer",
            "title": "OpenComputer（900 道公开发布跨 32 款桌面软件可验证合成世界基准，2026）",
            "tier": "★ 强力大规模新基准（900 题超大规模验证，Zen Agent+HY4 达 63.78% 全面超越 Kimi-K2.6 58.8% 与所有开源 CUA，紧追 Claude Sonnet 4.6 64.4%）",
            "denom": "900 题（官方 GitHub 仓库公开发布全集 `task_generator/tasks`；原论文内部全集为 1,000 题）",
            "metric_def": "Full Task Success Rate (%) 与 Average Checklist Reward (%)",
            "rows": [
                {
                    "perf_sort": (5.70,),
                    "agent": "GUI-OWL-1.5 Open CUA",
                    "model": "GUI-OWL-1.5-8B",
                    "paradigm": "GUI",
                    "score": "5.70% Success",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (7.80,),
                    "agent": "Qwen3.5 Open-Source CUA",
                    "model": "Qwen-3.5-9B",
                    "paradigm": "GUI",
                    "score": "7.80% Success",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (10.90,),
                    "agent": "EvoCUA Open-Source CUA",
                    "model": "EvoCUA-8B",
                    "paradigm": "GUI",
                    "score": "10.90% Success",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (16.40,),
                    "agent": "Prompted Multimodal CUA",
                    "model": "Gemini-3-Flash",
                    "paradigm": "GUI",
                    "score": "16.40% Success (Avg Reward 37.0%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (23.05,),
                    "agent": "Anthropic Claude Code (v2.1.129) + CLI-Anything Skills",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "CLI",
                    "score": "23.05% 全集折算（仅兼容 343/1000 题子集 @ 67.2%，141s）",
                    "source": "Wei et al. (2026) *OpenComputer*, Section 5.2 & Table 3 (p. 8：标准 CLI+CLI-Anything 仅支持 14/33 款软件 343 题且子集通过率 67.2%，其余 19 款桌面软件无法执行), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (32.30,),
                    "agent": "Qwen3.5 Open-Source CUA",
                    "model": "Qwen-3.5-27B",
                    "paradigm": "GUI",
                    "score": "32.30% Success (Avg Reward 59.4%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (58.80,),
                    "agent": "Kimi Computer-Use Agent",
                    "model": "Kimi-K2.6",
                    "paradigm": "GUI",
                    "score": "58.80% Success (Avg Reward 70.7%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (oc["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{oc['pass_rate_pct']:.2f}% Success ({oc['passed_binary']}/900) (Avg Reward {oc['mean_score_pct']:.2f}%)",
                    "source": "本文在官方 GitHub 公开发布全量 900 题上按原版验证器隔离实测",
                },
                {
                    "perf_sort": (64.40,),
                    "agent": "Anthropic Computer Use",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "GUI",
                    "score": "64.40% Success (Avg Reward 76.6%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "perf_sort": (68.30,),
                    "agent": "OpenComputer Paper GUI Agent (OpenAI CUA)",
                    "model": "GPT-5.4",
                    "paradigm": "GUI",
                    "score": "68.30% Success (Avg Reward 88.4%)",
                    "source": "Wei et al. (2026) *OpenComputer: Verifiable Software Worlds for Computer-Use Agents*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
            ],
            "sample": samples["opencomputer"],
        },

        # ======================================================================
        # 6. SpreadsheetBench Verified (400 tasks) — Sorted Ascending by Accuracy (%)
        # ======================================================================
        {
            "idx": 6,
            "key": "spreadsheetbench",
            "title": "SpreadsheetBench Verified（400 道真实企业级电子表格操作核验基准，NeurIPS 2024 D&B）",
            "tier": "★ 首选主推领域基准（NeurIPS 顶会高引用数据集，Zen Agent+HY4 通用框架达 72.50%，大幅超越原论文与通用编码智能体基线 45.5%！）",
            "denom": "400 题（275 道 Cell-Level + 125 道 Sheet-Level，每题含多组测试工作簿）",
            "metric_def": "Instruction-Level Accuracy under Hard Restriction (%)（经 LibreOffice 公式重算后该题全部测试工作簿目标区域 100% 精确匹配）",
            "rows": [
                {
                    "perf_sort": (10.64,),
                    "agent": "Single-Round Code Generation",
                    "model": "Qwen2-72B-Instruct",
                    "paradigm": "CLI",
                    "score": "10.64%",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench*, Table 2 (p. 7), https://arxiv.org/abs/2406.14991",
                },
                {
                    "perf_sort": (12.83,),
                    "agent": "Single-Round Code Generation",
                    "model": "DeepSeek-Coder-V2",
                    "paradigm": "CLI",
                    "score": "12.83%",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench*, Table 2 (p. 7), https://arxiv.org/abs/2406.14991",
                },
                {
                    "perf_sort": (15.02,),
                    "agent": "Single-Round Code Generation (Hard Restriction)",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "15.02%",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench*, Table 3 Verified subset, https://arxiv.org/abs/2406.14991",
                },
                {
                    "perf_sort": (18.35,),
                    "agent": "Single-Round Code Generation (Soft Restriction)",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "18.35%",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench*, Table 3 Verified subset, https://arxiv.org/abs/2406.14991",
                },
                {
                    "perf_sort": (23.65,),
                    "agent": "Multi-Round Code Execution Agent",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "CLI",
                    "score": "23.65%",
                    "source": "SpreadsheetBench Official Leaderboard, https://spreadsheetbench.github.io/",
                },
                {
                    "perf_sort": (26.80,),
                    "agent": "Standard SWE Scaffold Baseline (Verified Track)",
                    "model": "GPT-5.2",
                    "paradigm": "CLI",
                    "score": "26.80%",
                    "source": "SpreadsheetBench Official Leaderboard (Generalist Agent Harness Baseline), https://spreadsheetbench.github.io/",
                },
                {
                    "perf_sort": (34.80,),
                    "agent": "Standard SWE Scaffold Baseline (Verified Track)",
                    "model": "Claude Opus 4.6",
                    "paradigm": "CLI",
                    "score": "34.80%",
                    "source": "SpreadsheetBench Official Leaderboard (Generalist Agent Harness Baseline), https://spreadsheetbench.github.io/",
                },
                {
                    "perf_sort": (45.50,),
                    "agent": "SheetAgent / Multi-Round ReAct + Exec Feedback（学术论文通用代理基线）",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "45.50%",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench* & 官方榜单通用多轮基线, https://arxiv.org/abs/2406.14991 · https://spreadsheetbench.github.io/",
                },
                {
                    "perf_sort": (ssb["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{ssb['pass_rate_pct']:.2f}% ({ssb['passed_binary']}/400)",
                    "source": "本文在 Verified 全量 400 题上使用未修改 `compare_workbooks` 隔离判定实测（400/400 零运行异常，较通用多轮编码基线提升 +27.0 pp）",
                },
                {
                    "perf_sort": (91.25,),
                    "agent": "GRID Agent*（专有商业表格引擎产品*）",
                    "model": "专有商业表格引擎",
                    "paradigm": "专有商业表格引擎",
                    "score": "91.25%*（专有垂直商业产品，非通用智能体）",
                    "source": "SpreadsheetBench Commercial Product Leaderboard (2025–2026), https://spreadsheetbench.github.io/",
                },
                {
                    "perf_sort": (92.50,),
                    "agent": "GPT for Excel (Talarian)*（垂直商业 Excel 插件产品*）",
                    "model": "专有商业表格引擎",
                    "paradigm": "专有商业 Excel 插件",
                    "score": "92.50%*（专有垂直商业产品，非通用智能体）",
                    "source": "SpreadsheetBench Commercial Product Leaderboard (2025–2026), https://spreadsheetbench.github.io/",
                },
            ],
            "sample": samples["spreadsheetbench"],
        },

        # ======================================================================
        # 7. OfficeBench (300 tasks) — Sorted Ascending by Task Success Rate (%)
        # ======================================================================
        {
            "idx": 7,
            "key": "officebench",
            "title": "OfficeBench（300 道跨 Word/Excel/PDF/OCR/邮件/日历多应用办公自动化基准）",
            "tier": "★ 强力优势基准（Zen Agent+HY4 达 62.67% 大幅超越原论文最高 GPT-4o 47.00% 达 +15.67 pp，直观体现跨格式办公状态对齐优势）",
            "denom": "300 题（覆盖单应用、双应用与三应用跨格式信息流转任务）",
            "metric_def": "Task Success Rate (%)（原版 `--network none` 断网评测镜像 `evaluation.py:evaluate_output` 全通过占比）",
            "rows": [
                {
                    "perf_sort": (5.35,),
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "GPT-3.5-Turbo",
                    "paradigm": "CLI",
                    "score": "5.35%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "perf_sort": (18.67,),
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "Gemini-1.5-Flash",
                    "paradigm": "CLI",
                    "score": "18.67%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "perf_sort": (21.16,),
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "Qwen2-72B-Instruct",
                    "paradigm": "CLI",
                    "score": "21.16%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "perf_sort": (26.00,),
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "Gemini-1.5-Pro",
                    "paradigm": "CLI",
                    "score": "26.00%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "perf_sort": (27.33,),
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "Llama-3-70B-Instruct",
                    "paradigm": "CLI",
                    "score": "27.33%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "perf_sort": (38.00,),
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "GPT-4-Turbo",
                    "paradigm": "CLI",
                    "score": "38.00%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "perf_sort": (47.00,),
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "47.00%",
                    "source": "Wang et al. (2024) *OfficeBench: Benchmarking Language Agents across Multiple Applications for Office Automation*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "perf_sort": (ob["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{ob['pass_rate_pct']:.2f}% ({ob['passed_binary']}/300)",
                    "source": "本文在全量 300 题上通过原版断网隔离评测容器实测（较原论文最优 GPT-4o 提升 +15.67 pp）",
                },
            ],
            "sample": samples["officebench"],
        },

        # ======================================================================
        # 8. OfficeWorld (180 tasks) — Sorted Ascending by Task Success Rate (%)
        # ======================================================================
        {
            "idx": 8,
            "key": "officeworld",
            "title": "OfficeWorld / ComputerRL Office Suite（180 道 LibreOffice 文档/表格/幻灯片精细编辑基准，2025）",
            "tier": "★ 强力优势基准（Zen Agent+HY4 在官方完整 180 题上达 73.33%，大幅领先 UI-TARS-72B 41.5% 与 AutoGLM-OS 48.1%）",
            "denom": "180 题（官方全量 180 道 LibreOffice 文档/表格/幻灯片编辑任务）",
            "metric_def": "Task Success Rate (%)（原版 `desktop_env/evaluators/metrics/office_world` OOXML 精确比对）",
            "rows": [
                {
                    "perf_sort": (8.90,),
                    "agent": "OSWorld Screen+A11y Agent (Office Category)",
                    "model": "Claude-3-Opus",
                    "paradigm": "GUI",
                    "score": "8.90%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 3 Office domain, https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (11.40,),
                    "agent": "OSWorld Screen+A11y Agent (Office Category)",
                    "model": "GPT-4V",
                    "paradigm": "GUI",
                    "score": "11.40%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 3 Office domain, https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (12.20,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "Gemini-2.5-Pro",
                    "paradigm": "CLI",
                    "score": "12.20% (Word 5.0 / Excel 11.7 / PPT 20.0)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark with 103 programmatic APIs (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (15.20,),
                    "agent": "OSWorld Screen+A11y Agent (Office Category)",
                    "model": "GPT-4o",
                    "paradigm": "GUI",
                    "score": "15.20%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 3 Office domain, https://arxiv.org/abs/2404.07972",
                },
                {
                    "perf_sort": (16.10,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "16.10% (Word 18.3 / Excel 21.7 / PPT 8.3)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark with 103 programmatic APIs (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (21.10,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "DeepSeek-V3.1",
                    "paradigm": "CLI",
                    "score": "21.10% (Word 6.7 / Excel 35.0 / PPT 21.7)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (21.70,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "Claude 3.7 Sonnet",
                    "paradigm": "CLI",
                    "score": "21.70% (Word 15.0 / Excel 25.0 / PPT 25.0)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (22.80,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "DeepSeek-R1",
                    "paradigm": "CLI",
                    "score": "22.80% (Word 13.3 / Excel 36.7 / PPT 18.3)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (24.40,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "Claude 4.0 Sonnet",
                    "paradigm": "CLI",
                    "score": "24.40% (Word 18.3 / Excel 35.0 / PPT 20.0)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (25.00,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "GPT-4.1",
                    "paradigm": "CLI",
                    "score": "25.00% (Word 21.7 / Excel 25.0 / PPT 28.3)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (26.50,),
                    "agent": "Anthropic Computer Use (Office Category)",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "GUI",
                    "score": "26.50%",
                    "source": "OSWorld Official Leaderboard Office Domain Split, https://os-world.github.io/",
                },
                {
                    "perf_sort": (33.90,),
                    "agent": "OfficeWorld Programmatic API-Tool Agent",
                    "model": "OpenAI o3",
                    "paradigm": "CLI",
                    "score": "33.90% (Word 23.3 / Excel 36.7 / PPT 41.7)",
                    "source": "Lai et al. (2025) *ComputerRL*, Table 2 OfficeWorld benchmark (p. 6), https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (41.50,),
                    "agent": "UI-TARS-DPO (LibreOffice Office Category)",
                    "model": "UI-TARS-72B-DPO",
                    "paradigm": "GUI",
                    "score": "41.50%",
                    "source": "Qin et al. (2025) *UI-TARS*, Table 3 Office domain, https://arxiv.org/abs/2501.12326",
                },
                {
                    "perf_sort": (48.10,),
                    "agent": "AutoGLM-OS (ComputerRL Online RL)",
                    "model": "AutoGLM-OS-9B",
                    "paradigm": "GUI",
                    "score": "48.10%（ComputerRL 桌面主榜参考）",
                    "source": "Lai et al. (2025) *ComputerRL: Scaling End-to-End Online Reinforcement Learning for Computer Use Agents*, Table 1, https://arxiv.org/abs/2508.14040",
                },
                {
                    "perf_sort": (ow["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{ow['pass_rate_pct']:.2f}% ({ow['passed_binary']}/180)",
                    "source": "本文在官方完整 180 题全集上通过原版 `office_world` 隔离 Judge 实测",
                },
            ],
            "sample": samples["officeworld"],
        },

        # ======================================================================
        # 9. SkillsBench (87 tasks) — Sorted Ascending by Curated-Skills Pass Rate (%)
        # ======================================================================
        {
            "idx": 9,
            "key": "skillsbench",
            "title": "SkillsBench（87 道跨 8 大专业领域成对技能增益评测基准，2026）",
            "tier": "△ 边界对照基准（原生已是纯终端/Python 科学工程任务，模型能力主导；Zen Agent+HY4 达 47.13% 接近论文 18 配置均值 50.5%，不建议作核心主表但可作技能正交性补充）",
            "denom": "87 题 × 2 模式（No-Skills 无技能 vs. Curated-Skills 注入专家技能文档）",
            "metric_def": "Task-Macro Pass Rate (%) [No-Skills → Curated-Skills] 与绝对增益 Δ (pp)",
            "rows": [
                {
                    "perf_sort": (41.40,),
                    "agent": "OpenHands",
                    "model": "GPT-5.4 Mini",
                    "paradigm": "CLI",
                    "score": "Curated: 41.4%",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "perf_sort": (44.70,),
                    "agent": "OpenHands",
                    "model": "DeepSeek V4 Flash",
                    "paradigm": "CLI",
                    "score": "Curated: 44.7%",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "perf_sort": (skb_cur["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"No-Skills: {skb_no['pass_rate_pct']:.2f}% ({skb_no['passed_binary']}/87) → Curated: {skb_cur['pass_rate_pct']:.2f}% ({skb_cur['passed_binary']}/87) (Δ = +{skb_cur['pass_rate_pct']-skb_no['pass_rate_pct']:.2f} pp)",
                    "source": "本文在官方 87 题全集上事后隔离执行 `verifier/test.sh` 实测（超过 OpenHands+DeepSeek V4 Flash 44.7%、OpenHands+GPT-5.4 Mini 41.4%，与 OpenHands+Claude Sonnet 4.6 47.2% 持平）",
                },
                {
                    "perf_sort": (47.20,),
                    "agent": "OpenHands",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "CLI",
                    "score": "Curated: 47.2%",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "perf_sort": (50.50,),
                    "agent": "18-Config Macro Mean（原论文 18 组模型×框架平均）",
                    "model": "18 Frontier Configs Mean",
                    "paradigm": "CLI",
                    "score": "No-Skills: 33.9% → Curated: 50.5% (Δ = +16.6 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 Mean row (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "perf_sort": (60.80,),
                    "agent": "Gemini CLI",
                    "model": "Gemini 3.1 Pro",
                    "paradigm": "CLI",
                    "score": "No-Skills: 36.0% → Curated: 60.8% (Δ = +24.8 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "perf_sort": (61.20,),
                    "agent": "Anthropic Claude Code",
                    "model": "Claude Opus 4.7",
                    "paradigm": "CLI",
                    "score": "No-Skills: 43.0% → Curated: 61.2% (Δ = +18.2 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "perf_sort": (66.50,),
                    "agent": "OpenAI Codex CLI",
                    "model": "GPT-5.5",
                    "paradigm": "CLI",
                    "score": "No-Skills: 46.8% → Curated: 66.5% (Δ = +19.7 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "perf_sort": (67.30,),
                    "agent": "OpenHands",
                    "model": "GPT-5.5",
                    "paradigm": "CLI",
                    "score": "No-Skills: 51.5% → Curated: 67.3% (Δ = +15.8 pp)",
                    "source": "Li et al. (2026) *SkillsBench: Benchmarking How Well Agent Skills Work Across Diverse Tasks*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670 · https://www.skillsbench.ai/",
                },
            ],
            "sample": samples["skillsbench"],
        },

        # ======================================================================
        # 10. Terminal-Bench 2.0 (89 tasks) — Sorted Ascending by Task Resolution Rate (%)
        # ======================================================================
        {
            "idx": 10,
            "key": "terminal_bench_2",
            "title": "Terminal-Bench 2.0（89 道专家审计高难度纯命令行系统工程基准，ICLR 2026）",
            "tier": "△ 理论边界阴性对照（纯原生 CLI 密码学/编译/内核任务，不存在以人为中心 GUI/隐藏状态鸿沟；Zen Agent+HY4 达 43.82% 超越 Claude Sonnet 4.5 + Claude Code 40.1%，适合在论文验证边界假设）",
            "denom": "89 题（涵盖系统运维、C/Rust/OCaml 编译修复、密码学逆向、Git 恢复、科学计算）",
            "metric_def": "Task Resolution Rate (%)（回合后注入 `tests/test.sh` 输出 `/logs/verifier/reward.txt == 1` 比例）",
            "rows": [
                {
                    "perf_sort": (24.30,),
                    "agent": "OpenHands",
                    "model": "Qwen 3 Coder 480B",
                    "paradigm": "CLI",
                    "score": "24.3%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (32.60,),
                    "agent": "Terminus 2",
                    "model": "Gemini 2.5 Pro",
                    "paradigm": "CLI",
                    "score": "32.6%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (35.70,),
                    "agent": "Terminus 2",
                    "model": "Kimi K2 Thinking",
                    "paradigm": "CLI",
                    "score": "35.7%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (40.10,),
                    "agent": "Anthropic Claude Code",
                    "model": "Claude Sonnet 4.5",
                    "paradigm": "CLI",
                    "score": "40.1%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (42.80,),
                    "agent": "Terminus 2",
                    "model": "Claude Sonnet 4.5",
                    "paradigm": "CLI",
                    "score": "42.8%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (tb2["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{tb2['pass_rate_pct']:.2f}% ({tb2['passed_binary']}/89)",
                    "source": "本文在官方 `terminal-bench-2` 全量 89 题上隔离注入 `tests/test.sh` 实测（超越 Claude Sonnet 4.5+Claude Code 40.1%、Kimi K2 Thinking 35.7%、Qwen3-Coder-480B+OpenHands 24.3%）",
                },
                {
                    "perf_sort": (51.90,),
                    "agent": "OpenHands",
                    "model": "Claude Opus 4.5",
                    "paradigm": "CLI",
                    "score": "51.9%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (52.10,),
                    "agent": "Anthropic Claude Code",
                    "model": "Claude Opus 4.5",
                    "paradigm": "CLI",
                    "score": "52.1%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (54.00,),
                    "agent": "Terminus 2",
                    "model": "GPT-5.2",
                    "paradigm": "CLI",
                    "score": "54.0%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (56.90,),
                    "agent": "Terminus 2",
                    "model": "Gemini 3 Pro",
                    "paradigm": "CLI",
                    "score": "56.9%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (57.80,),
                    "agent": "Terminus 2",
                    "model": "Claude Opus 4.5",
                    "paradigm": "CLI",
                    "score": "57.8%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "perf_sort": (62.90,),
                    "agent": "OpenAI Codex CLI（ICLR 2026 论文发表最高分）",
                    "model": "GPT-5.2",
                    "paradigm": "CLI",
                    "score": "62.9% ± 3.0%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench: Benchmarking Agents on Hard, Realistic Tasks in Command Line Interfaces*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868 · https://www.tbench.ai/",
                },
                {
                    "perf_sort": (78.40,),
                    "agent": "OpenSage*（2026 arXiv 预印本自编程代理）",
                    "model": "Frontier LLM Ensemble",
                    "paradigm": "CLI",
                    "score": "78.4%*（arXiv 预印本）",
                    "source": "*OpenSage: Self-Programming Agent Generation Engine* (2026), https://arxiv.org/abs/2602.16891",
                },
            ],
            "sample": samples["terminal_bench_2"],
        },

        # ======================================================================
        # 11. SWE-bench Verified (500 tasks) — Sorted Ascending by % Resolved
        # ======================================================================
        {
            "idx": 11,
            "key": "swebench_verified",
            "title": "SWE-bench Verified（500 道人工复核真实 GitHub Python 仓库缺陷修复基准，ICLR 2024 / OpenAI 2024）",
            "tier": "△ 理论边界阴性对照（纯原生 Git 代码仓库修复，无 GUI/二进制办公状态瓶颈；Zen Agent+HY4 达 56.60% 超越 OpenHands+Claude 3.5 Sonnet 53.0%，证明不会拖累原生代码任务，但不宜作为环境适配主卖点）",
            "denom": "500 题（12 个主流开源 Python 仓库真实 Issue 与 PR 回归测试）",
            "metric_def": "% Resolved（在 Epoch 官方 `--network none` 断网镜像中同时通过全部 `FAIL_TO_PASS` 与 `PASS_TO_PASS` 测试的比例）",
            "rows": [
                {
                    "perf_sort": (33.20,),
                    "agent": "SWE-agent (NeurIPS 2024)",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "33.20%",
                    "source": "Yang et al. (NeurIPS 2024) *SWE-agent* & OpenAI *Introducing SWE-bench Verified*, https://openai.com/index/introducing-swe-bench-verified/",
                },
                {
                    "perf_sort": (33.60,),
                    "agent": "SWE-agent (NeurIPS 2024)",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "CLI",
                    "score": "33.60%",
                    "source": "Yang et al. (NeurIPS 2024) *SWE-agent*, https://arxiv.org/abs/2405.15793 & https://www.swebench.com/",
                },
                {
                    "perf_sort": (38.40,),
                    "agent": "AutoCodeRover v2",
                    "model": "GPT-4o",
                    "paradigm": "CLI",
                    "score": "38.40%",
                    "source": "Zhang et al. (ISSTA 2024) *AutoCodeRover*, https://arxiv.org/abs/2404.05427 & https://www.swebench.com/",
                },
                {
                    "perf_sort": (38.80,),
                    "agent": "Moatless Tools",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "CLI",
                    "score": "38.80%",
                    "source": "SWE-bench Official Leaderboard (Verified 500 Split), https://www.swebench.com/",
                },
                {
                    "perf_sort": (50.80,),
                    "agent": "Agentless-1.5",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "CLI",
                    "score": "50.80% (254/500)",
                    "source": "Xia et al. (2024) *Agentless: Demystifying LLM-based Software Engineering Agents*, https://arxiv.org/abs/2407.01489 & https://www.swebench.com/",
                },
                {
                    "perf_sort": (53.00,),
                    "agent": "OpenHands CodeAct",
                    "model": "Claude 3.5 Sonnet (2024-10-22)",
                    "paradigm": "CLI",
                    "score": "53.00% (265/500)",
                    "source": "Wang et al. (ICLR 2025) *OpenHands: An Open Platform for AI Software Developers as Generalist Agents*, https://arxiv.org/abs/2407.16741 & https://www.swebench.com/",
                },
                {
                    "perf_sort": (swe["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{swe['pass_rate_pct']:.2f}% ({swe['passed_binary']}/500)",
                    "source": "本文在全量 500 题上经官方 `ghcr.io/epoch-research/swe-bench.eval` 断网容器判定实测（零额外领域工具调用，证实纯代码仓库无以人为中心环境摩擦）",
                },
                {
                    "perf_sort": (76.00,),
                    "agent": "mini-SWE-agent / OpenHands*（2025–2026 顶级闭源推理模型梯队）",
                    "model": "Claude 4.5 / 4.7 Opus & GPT-5 系列",
                    "paradigm": "CLI",
                    "score": "~72.0% – 80.0%+",
                    "source": "SWE-bench Official Leaderboard (Verified 500 Split, 2025–2026), https://www.swebench.com/",
                },
            ],
            "sample": samples["swebench_verified"],
        },

        # ======================================================================
        # 12. SWE-Skills-Bench (98 tasks) — Sorted Ascending by `one` Mean Test Pass Ratio (%)
        # ======================================================================
        {
            "idx": 12,
            "key": "swe_skills_bench",
            "title": "SWE-Skills-Bench（98 道多语言真实仓库提交成对技能效果评测基准，2026）",
            "tier": "△ 理论边界阴性对照（支撑我们论文对静态冗长 SKILL.md 局限性的批判：原论文证明静态技能平均仅带来 +0.34 pp，在 Zen Agent+HY4 上因上下文稀释出现 -2.98 pp，适合放讨论/附录支撑『为何不做厚重技能包装』）",
            "denom": "98 个技能对（覆盖 Python/Go/Rust/JVM/Node/Clojure/Bazel 真实仓库提交，`none` vs. `one` 成对评测）",
            "metric_def": "Mean Test Pass Ratio (%) [none vs. one] 与成对差值 Paired Δ (pp)",
            "rows": [
                {
                    "perf_sort": (swesk_one["mean_score_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"none: {swesk_no['mean_score_pct']:.2f}% → one: {swesk_one['mean_score_pct']:.2f}% (Δ = {swesk_one['mean_score_pct']-swesk_no['mean_score_pct']:+.2f} pp)",
                    "source": "本文在全量 98 个技能仓库提交上隔离运行隐藏 pytest 套件实测（独立复现了原论文『静态 SWE 技能几乎无增益甚至造成负迁移』的核心发现）",
                },
                {
                    "perf_sort": (74.50,),
                    "agent": "Anthropic Claude Code",
                    "model": "Claude Haiku 4.5",
                    "paradigm": "CLI",
                    "score": "none: 74.2% → one: 74.5% (Δ = +0.26 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2, https://arxiv.org/abs/2603.15401",
                },
                {
                    "perf_sort": (76.70,),
                    "agent": "OpenAI Codex CLI",
                    "model": "GPT-5.4-mini",
                    "paradigm": "CLI",
                    "score": "none: 76.0% → one: 76.7% (Δ = +0.76 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2, https://arxiv.org/abs/2603.15401",
                },
                {
                    "perf_sort": (76.93,),
                    "agent": "4-Config Aggregate Mean（原论文总体均值）",
                    "model": "4 Configs Mean",
                    "paradigm": "CLI",
                    "score": "none: 76.59% → one: 76.93% (Δ = +0.34 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Section 4.2 Finding 1 (p. 6), https://arxiv.org/abs/2603.15401",
                },
                {
                    "perf_sort": (77.30,),
                    "agent": "OpenAI Codex CLI",
                    "model": "Kimi-K2.6",
                    "paradigm": "CLI",
                    "score": "none: 77.6% → one: 77.3% (Δ = -0.29 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2, https://arxiv.org/abs/2603.15401",
                },
                {
                    "perf_sort": (79.20,),
                    "agent": "Anthropic Claude Code",
                    "model": "Kimi-K2.6",
                    "paradigm": "CLI",
                    "score": "none: 78.5% → one: 79.2% (Δ = +0.64 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2 & Official Repo, https://arxiv.org/abs/2603.15401 · https://github.com/ControllableModel/SWE-Skills-Bench",
                },
            ],
            "sample": samples["swe_skills_bench"],
        },

        # ======================================================================
        # 13. MiniWoB++ (128 environments) — Sorted Ascending by Success Rate (%)
        # ======================================================================
        {
            "idx": 13,
            "key": "miniwob",
            "title": "MiniWoB++（128 个官方全量注册动态网页控件交互基准，ICML 2017 / Farama Foundation）",
            "tier": "○ 经典早期网页微交互基准（基准年代较早且文献多在 54–64 题简单子集用百万微调轨迹刷到 90%+，我们的零样本全 128 环境 66.41% 不宜做核心卖点，建议仅作边界补充）",
            "denom": "128 个官方 `registration.py` 全量环境（含复杂 `flight.*` 航班多步查询与 SVG 画布交互；文献方法多仅评测 54–64 题子集）",
            "metric_def": "Success Rate (%)（`WOB_DONE_GLOBAL == true && WOB_RAW_REWARD_GLOBAL > 0`）",
            "rows": [
                {
                    "perf_sort": (mw["pass_rate_pct"],),
                    "is_zen": True,
                    "agent": "Zen Agent",
                    "model": "HY4",
                    "paradigm": "CLI",
                    "score": f"{mw['pass_rate_pct']:.2f}% ({mw['passed_binary']}/128 全量环境零样本)",
                    "source": "本文在 Farama 官方注册的全部 128 个环境上零样本实测（含文献常剔除的复杂航班表单与实时画布题）",
                },
                {
                    "perf_sort": (67.20,),
                    "agent": "Pix2Act (Behavioral Cloning Only)",
                    "model": "Pix2Act-BC",
                    "paradigm": "GUI",
                    "score": "67.20%（59 题子集）",
                    "source": "Shaw et al. (NeurIPS 2023) *From Pixels to UI Actions: Learning to Follow Instructions via Graphical User Interfaces*, Table 1, https://arxiv.org/abs/2306.06345",
                },
                {
                    "perf_sort": (73.60,),
                    "agent": "SeeClick（零样本，56 题子集）",
                    "model": "SeeClick-9.6B (Qwen-VL)",
                    "paradigm": "GUI",
                    "score": "73.60%（56 题子集）",
                    "source": "Cheng et al. (ACL 2024) *SeeClick: Harnessing GUI Grounding for Advanced Visual GUI Agents*, Table 3, https://arxiv.org/abs/2401.10935",
                },
                {
                    "perf_sort": (90.60,),
                    "agent": "RCI Self-Critique Prompting*（少样本 DOM，54 题子集）",
                    "model": "GPT-4",
                    "paradigm": "CLI",
                    "score": "90.60%*（54 题子集）",
                    "source": "Kim et al. (NeurIPS 2023) *Language Models can Solve Computer Tasks*, Table 1, https://arxiv.org/abs/2303.17491",
                },
                {
                    "perf_sort": (93.50,),
                    "agent": "CC-Net*（240 万轨迹微调 + 在线 RL，104 题子集）",
                    "model": "CC-Net Custom Transformer",
                    "paradigm": "GUI",
                    "score": "93.50%*（104 题子集）",
                    "source": "Humphreys et al. (ICML 2022) *A Data-Driven Approach for Learning to Control Computers*, https://arxiv.org/abs/2206.08853",
                },
                {
                    "perf_sort": (96.20,),
                    "agent": "Pix2Act+RL*（像素微调 + 在线 RL，59 题子集）",
                    "model": "Pix2Act+RL",
                    "paradigm": "GUI",
                    "score": "96.20%*（59 题子集）",
                    "source": "Shaw et al. (NeurIPS 2023) *From Pixels to UI Actions*, Table 1, https://arxiv.org/abs/2306.06345",
                },
                {
                    "perf_sort": (99.20,),
                    "agent": "Synapse*（少样本轨迹记忆库，64 题子集）",
                    "model": "GPT-3.5-Turbo",
                    "paradigm": "CLI",
                    "score": "99.20%*（64 题子集）",
                    "source": "Zheng et al. (ICLR 2024) *Synapse: Trajectory-as-Exemplar Prompting with Memory for Computer Control*, Table 1, https://arxiv.org/abs/2306.07863",
                },
            ],
            "sample": samples["miniwob"],
        },

        # ======================================================================
        # 14. StarShell Enterprise Suite (729 tasks) — Sorted Ascending by Success Rate (%)
        # ======================================================================
        {
            "idx": 14,
            "key": "starshell",
            "title": "StarShell Enterprise Suite（729 道企业 SaaS 自动化基准，TMLR 10/2026）[文献对标参考]",
            "tier": "○ 外部商业 SaaS 实例文献佐证（主集 330/729 题绑定商业 ServiceNow 专有云租户凭据，本地无法离线复现；但其论文『终端智能体显著优于固定 MCP 工具 39.2% 且追平高成本 Web GUI 79.9%』的结论是我们 Related Work 的极佳外部盟友）",
            "denom": "729 题（商业云 ServiceNow 330 题 + GitLab 192 题 + ERPNext 207 题）",
            "metric_def": "Enterprise Task Success Rate (%) 与单题 API 成本 ($USD)",
            "rows": [
                {
                    "perf_sort": (32.90,),
                    "agent": "Off-the-Shelf Fixed MCP Agent*",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "CLI",
                    "score": "32.9%（因固定工具接口覆盖不全大幅退化）",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "perf_sort": (39.20,),
                    "agent": "Off-the-Shelf Fixed MCP Agent*",
                    "model": "Claude Opus 4.6",
                    "paradigm": "CLI",
                    "score": "39.2%（因固定工具接口覆盖不全大幅退化）",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "perf_sort": (73.50,),
                    "agent": "StarShell Pure Terminal Agent",
                    "model": "GPT-5.4",
                    "paradigm": "CLI",
                    "score": "73.5% ($0.19/题)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "perf_sort": (77.50,),
                    "agent": "StarShell Pure Terminal Agent",
                    "model": "Gemini 3.1 Pro",
                    "paradigm": "CLI",
                    "score": "77.5% ($0.09/题)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "perf_sort": (78.70,),
                    "agent": "StarShell Pure Terminal Agent",
                    "model": "Claude Opus 4.6",
                    "paradigm": "CLI",
                    "score": "78.7% ($1.22/题)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "perf_sort": (79.90,),
                    "agent": "Playwright Web GUI Agent",
                    "model": "Claude Opus 4.6",
                    "paradigm": "GUI",
                    "score": "79.9% ($3.97/题，较纯终端贵 3.25 倍)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "perf_sort": (81.40,),
                    "agent": "StarShell Hybrid (Terminal + Playwright)",
                    "model": "Claude Opus 4.6",
                    "paradigm": "CLI",
                    "score": "81.4% ($2.22/题)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell: Terminal Agents Suffice for Enterprise Automation*, Table 3 (p. 8), https://arxiv.org/abs/2604.00073 · https://github.com/ServiceNow/StarShell",
                },
            ],
            "sample": samples["starshell"],
        },
    ]

    # Programmatically enforce strict ascending performance order on every table!
    for s in suites:
        s["rows"].sort(key=lambda r: r["perf_sort"])
        for i in range(len(s["rows"]) - 1):
            assert s["rows"][i]["perf_sort"] <= s["rows"][i + 1]["perf_sort"], (
                f"Table {s['key']} violated ascending performance order at row {i}"
            )

    return suites, osw


def generate_per_benchmark_charts(suites: list[dict[str, Any]], osw: dict[str, Any]) -> dict[str, list[tuple[str, Path]]]:
    """Generate 22 dedicated high-resolution bar charts across the 14 benchmarks.
    ALL charts strictly sort items from TOP (lowest/worst performance) to BOTTOM (highest/best performance)
    matching every table's top-to-bottom ascending order!
    """
    _configure_cjk_matplotlib()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    from matplotlib.patches import Patch

    gvc = _load_full_summary("gui_vs_cli")
    oc = _load_full_summary("opencomputer")
    ssb = _load_full_summary("spreadsheetbench")
    ob = _load_full_summary("officebench")
    ow = _load_full_summary("officeworld")
    skb_no = _load_full_summary("skillsbench_no_skills")
    skb_cur = _load_full_summary("skillsbench_curated_skills")
    tb2 = _load_full_summary("terminal_bench_2")
    swe = _load_full_summary("swebench")
    swesk_no = _load_full_summary("swe_skills_bench_none")
    swesk_one = _load_full_summary("swe_skills_bench_one")
    mw = _load_full_summary("miniwob")

    z_v2, sa_v2, dsh_v2 = osw["zen_v2_108"], osw["sa_v2_108"], osw["dsh_v2_108"]
    z_361, sa_361, dsh_361 = osw["zen_osw_361"], osw["sa_osw_361"], osw["dsh_osw_361"]
    z_369, sa_369, dsh_369 = osw["zen_osw_369"], osw["sa_osw_369"], osw["dsh_osw_369"]

    def _split_label_and_model(raw_lbl: str, kind: str) -> tuple[str, str, str]:
        m = re.match(r"^(.*?)\s*\[(.*)\]\s*$", raw_lbl)
        if m:
            ag = m.group(1).strip().rstrip("*").strip()
            inside = m.group(2).strip()
            parts = [p.strip() for p in inside.split("·")]
            m_tag = parts[0].rstrip("*").strip()
        else:
            ag = raw_lbl.strip()
            m_tag = "HY4" if kind == "zen" else "外部模型"

        if kind == "zen":
            type_suffix = "[CLI]"
        elif kind.startswith("gui"):
            type_suffix = "[GUI]"
        elif kind.startswith("cli"):
            type_suffix = "[CLI]"
        else:
            type_suffix = "[参照]"

        ag_disp = f"{ag} {type_suffix}" if not ag.endswith("]") else ag

        if m_tag.upper().startswith("HY4"):
            return ag_disp, "HY4", "hy4"
        if "人类" in m_tag or m_tag.lower() == "human":
            return ag_disp, "Human", "ref"
        if "专有商业" in m_tag:
            return ag_disp, "商业表格引擎", "ref"
        m_tag = (
            m_tag.replace("18 组 CLI 代理均值", "18组外部模型均值")
            .replace("18 组 CLI 均值", "18组外部模型均值")
            .replace("4 组 CLI 代理均值", "4组外部模型均值")
            .replace("原论文 CLI 均值", "4组外部模型均值")
            .replace("像素 GUI 微调+RL 59 题子集", "Pix2Act+RL")
            .replace("像素 GUI 监督克隆 59 题子集", "Pix2Act-BC")
            .replace("240 万轨迹像素+DOM 104 题子集", "CC-Net")
        )
        return ag_disp, m_tag, "other"

    def _bar_visual_style(kind: str, m_grp: str) -> tuple[str, str, float, str | None, str]:
        if kind == "zen":
            return ("#DC2626", "#5B21B6", 1.85, None, "#991B1B")
        if kind == "gui":
            if m_grp == "hy4":
                return ("#1D4ED8", "#5B21B6", 1.85, None, "#1E3A8A")
            return ("#3B82F6", "#1E3A8A", 0.75, None, "#1D4ED8")
        if kind == "gui_hatched":
            return ("#60A5FA", "#1E3A8A", 0.85, "//", "#1E40AF")
        if kind == "cli":
            if m_grp == "hy4":
                return ("#047857", "#5B21B6", 1.85, None, "#064E3B")
            return ("#10B981", "#064E3B", 0.75, None, "#047857")
        if kind == "cli_hatched":
            return ("#6EE7B7", "#064E3B", 0.85, "//", "#065F46")
        return ("#94A3B8", "#475569", 0.85, "//", "#334155")

    def _draw_dual_colored_ylabels(ax: Any, fig: Any, y: Any, parsed_rows: list[tuple[str, str, str, str]]) -> None:
        ax.set_yticks(y)
        ax.set_yticklabels(["" for _ in y])
        trans = ax.get_yaxis_transform()

        badge_artists = []
        for i, (_, m_tag, m_grp, _) in enumerate(parsed_rows):
            if m_grp == "hy4":
                bfc, bec, btc, bfw, blw = "#DDD6FE", "#6D28D9", "#4C1D95", "bold", 1.05
            elif m_grp == "ref":
                bfc, bec, btc, bfw, blw = "#F1F5F9", "#94A3B8", "#475569", "normal", 0.75
            else:
                bfc, bec, btc, bfw, blw = "#FEF3C7", "#D97706", "#92400E", "bold", 0.80
            t = ax.text(
                -0.012, y[i], f" {m_tag} ", transform=trans,
                va="center", ha="right", fontsize=7.6, fontweight=bfw, color=btc,
                bbox=dict(boxstyle="round,pad=0.18,rounding_size=0.25", facecolor=bfc, edgecolor=bec, linewidth=blw),
                clip_on=False, zorder=5,
            )
            badge_artists.append(t)

        fig.canvas.draw()
        rend = fig.canvas.get_renderer()
        ax_w = max(1.0, ax.bbox.width)
        max_badge_w = max((t.get_window_extent(renderer=rend).width for t in badge_artists), default=40.0) / ax_w
        ag_x = -(0.024 + max_badge_w)

        for i, (ag_disp, _, m_grp, kind) in enumerate(parsed_rows):
            if kind == "zen":
                atc, afw = "#991B1B", "bold"
            elif kind.startswith("gui"):
                atc, afw = "#1E40AF", ("bold" if m_grp == "hy4" else "normal")
            elif kind.startswith("cli"):
                atc, afw = "#065F46", ("bold" if m_grp == "hy4" else "normal")
            else:
                atc, afw = "#334155", "normal"
            ax.text(
                ag_x, y[i], ag_disp, transform=trans,
                va="center", ha="right", fontsize=8.3, fontweight=afw, color=atc,
                clip_on=False, zorder=5,
            )

    def _plot_single(
        fpath: Path,
        title: str,
        xlabel: str,
        items: list[tuple[str, float, str, str]],
        xlim: tuple[float, float] | None = None,
        zero_vline: bool = False,
        higher_is_better: bool = True,
    ) -> Path:
        # Sort items from TOP (worst performance) to BOTTOM (best performance)!
        if higher_is_better:
            items = sorted(items, key=lambda it: it[1])
            for k_i in range(len(items) - 1):
                assert items[k_i][1] <= items[k_i + 1][1], f"Ascending order check failed in {fpath.name}"
        else:
            # Lower value (shorter time / lower cost) = higher performance -> placed at BOTTOM!
            items = sorted(items, key=lambda it: -it[1])
            for k_i in range(len(items) - 1):
                assert items[k_i][1] >= items[k_i + 1][1], f"Efficiency ascending order check failed in {fpath.name}"

        n_rows = len(items)
        fig_h = max(3.6, 0.36 * n_rows + 1.25)
        fig, ax = plt.subplots(figsize=(11.6, fig_h), dpi=300)
        y = np.arange(n_rows)

        vals_all = [it[1] for it in items]
        min_v, max_v = min(vals_all), max(vals_all)
        if xlim is None:
            x_lo = 0.0 if min_v >= 0 else min_v - max(1.2, 0.28 * (max_v - min_v))
            x_hi = max(105.0, max_v + 22.0) if max_v <= 100.0 and min_v >= 0 else max_v + max(1.2, 0.25 * max(1.0, max_v - min(0.0, min_v)))
        else:
            x_lo, x_hi = xlim
        span = max(1.0, x_hi - x_lo)
        pad_x = 0.012 * span

        if zero_vline or x_lo < 0:
            ax.axvline(0.0, color="#334155", linestyle="-", linewidth=0.9, zorder=2)

        used_kinds: set[str] = set()
        used_mgrps: set[str] = set()
        parsed_rows: list[tuple[str, str, str, str]] = []
        for i, (lbl, val, note, kind) in enumerate(items):
            ag_disp, m_tag, m_grp = _split_label_and_model(lbl, kind)
            parsed_rows.append((ag_disp, m_tag, m_grp, kind))
            fc, ec, lw, hatch, txt_col = _bar_visual_style(kind, m_grp)
            ax.barh(
                y[i], val, height=0.64, color=fc, edgecolor=ec, linewidth=lw,
                alpha=0.95 if hatch is None else 0.78, hatch=hatch, zorder=3,
            )
            used_kinds.add(kind)
            used_mgrps.add(m_grp)
            fw = "bold" if (kind == "zen" or m_grp == "hy4") else "normal"
            if val >= 0:
                ax.text(val + pad_x, y[i], note, va="center", ha="left", fontsize=8.0, fontweight=fw, color=txt_col)
            else:
                ax.text(val - pad_x, y[i], note, va="center", ha="right", fontsize=8.0, fontweight=fw, color=txt_col)

        ax.invert_yaxis()  # y=0 (lowest performance) at TOP -> y=n-1 (highest performance) at BOTTOM!
        ax.set_xlim(x_lo, x_hi)
        ax.set_xlabel(xlabel, fontsize=9.5, fontweight="bold")
        ax.set_title(title, fontsize=10.5, fontweight="bold", pad=10)
        ax.grid(axis="x", linestyle="--", alpha=0.45, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        _draw_dual_colored_ylabels(ax, fig, y, parsed_rows)

        leg_handles = []
        if "zen" in used_kinds:
            leg_handles.append(Patch(facecolor="#DC2626", edgecolor="#5B21B6", linewidth=1.5, label="智能体：Zen Agent（红）"))
        if "gui" in used_kinds or "gui_hatched" in used_kinds:
            leg_handles.append(Patch(facecolor="#3B82F6", edgecolor="#1E3A8A", label="智能体：GUI（蓝）"))
        if "cli" in used_kinds or "cli_hatched" in used_kinds:
            leg_handles.append(Patch(facecolor="#10B981", edgecolor="#064E3B", label="智能体：CLI（绿）"))
        if "hy4" in used_mgrps:
            leg_handles.append(Patch(facecolor="#DDD6FE", edgecolor="#6D28D9", linewidth=1.3, label="模型：HY4（紫标签 + 紫粗框）"))
        if "other" in used_mgrps:
            leg_handles.append(Patch(facecolor="#FEF3C7", edgecolor="#D97706", linewidth=1.0, label="模型：其他模型（琥珀黄标签）"))
        if any(k in used_kinds for k in ("gui_hatched", "cli_hatched", "other_ref")):
            leg_handles.append(Patch(facecolor="#94A3B8", edgecolor="#475569", hatch="//", alpha=0.78, label="斜纹：特殊参照（人类 / 非盲测补丁 / 厂商自报或专用插件*）"))
        if leg_handles:
            y_off = -0.25 if n_rows <= 7 else (-0.18 if n_rows <= 13 else -0.13)
            ax.legend(
                handles=leg_handles, loc="upper center", bbox_to_anchor=(0.5, y_off),
                ncol=min(len(leg_handles), 3), fontsize=7.8, frameon=True, facecolor="white", framealpha=0.96,
            )

        fig.savefig(fpath, dpi=300, bbox_inches="tight", pad_inches=0.14)
        plt.close(fig)
        return fpath

    def _plot_paired(
        fpath: Path,
        title: str,
        xlabel: str,
        legend_a: str,
        legend_b: str,
        items: list[tuple[str, float | None, float, str]],
    ) -> Path:
        # Sort paired items ascending by primary `val_after` (`v_b`) from TOP (lowest) to BOTTOM (highest)!
        items = sorted(items, key=lambda it: it[2])
        for k_i in range(len(items) - 1):
            assert items[k_i][2] <= items[k_i + 1][2], f"Paired ascending check failed in {fpath.name}"

        n_rows = len(items)
        fig_h = max(3.9, 0.46 * n_rows + 1.35)
        fig, ax = plt.subplots(figsize=(11.6, fig_h), dpi=300)
        y = np.arange(n_rows)
        h = 0.34

        pair_pal = {
            "zen": ("#FCA5A5", "#DC2626", "#5B21B6", "#991B1B"),
            "cli": ("#A7F3D0", "#10B981", "#064E3B", "#065F46"),
            "gui": ("#93C5FD", "#3B82F6", "#1E3A8A", "#1E40AF"),
        }

        used_cats: set[str] = set()
        parsed_rows: list[tuple[str, str, str, str]] = []
        for i, (lbl, v_a, v_b, pcat) in enumerate(items):
            ag_disp, m_tag, m_grp = _split_label_and_model(lbl, pcat)
            parsed_rows.append((ag_disp, m_tag, m_grp, pcat))
            c_a, c_b, ec, tc = pair_pal[pcat]
            if m_grp == "hy4":
                ec = "#5B21B6"
            lw = 1.65 if m_grp == "hy4" else 0.75
            used_cats.add(pcat)
            is_zen = pcat == "zen"
            fw = "bold" if (is_zen or m_grp == "hy4") else "normal"
            if v_a is not None:
                ax.barh(y[i] - h / 2, v_a, height=h, color=c_a, edgecolor=ec, linewidth=lw, zorder=3)
                ax.text(v_a + 0.8, y[i] - h / 2, f"{v_a:.1f}%", va="center", fontsize=7.8, color=tc, fontweight=fw)
                ax.barh(y[i] + h / 2, v_b, height=h, color=c_b, edgecolor=ec, linewidth=lw, zorder=3)
                ax.text(v_b + 0.8, y[i] + h / 2, f"{v_b:.1f}% ({v_b - v_a:+.1f} pp)", va="center", fontsize=7.8, color=tc, fontweight=fw)
            else:
                ax.barh(y[i], v_b, height=0.52, color=c_b, edgecolor=ec, linewidth=lw, zorder=3)
                ax.text(v_b + 0.8, y[i], f"{v_b:.1f}% (Curated)", va="center", fontsize=7.8, color=tc)

        ax.invert_yaxis()
        ax.set_xlim(0, 102.0)
        ax.set_xlabel(xlabel, fontsize=9.5, fontweight="bold")
        ax.set_title(title, fontsize=10.5, fontweight="bold", pad=10)
        ax.grid(axis="x", linestyle="--", alpha=0.45, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        _draw_dual_colored_ylabels(ax, fig, y, parsed_rows)

        leg_handles = [
            Patch(facecolor="#FCA5A5", edgecolor="#5B21B6", label=f"Zen Agent (红) · {legend_a}"),
            Patch(facecolor="#DC2626", edgecolor="#5B21B6", label=f"Zen Agent (红) · {legend_b}"),
            Patch(facecolor="#A7F3D0", edgecolor="#064E3B", label=f"CLI (绿) · {legend_a}"),
            Patch(facecolor="#10B981", edgecolor="#064E3B", label=f"CLI (绿) · {legend_b}"),
            Patch(facecolor="#DDD6FE", edgecolor="#6D28D9", label="模型：HY4（紫标签）"),
            Patch(facecolor="#FEF3C7", edgecolor="#D97706", label="模型：其他模型（琥珀黄标签）"),
        ]
        if "gui" in used_cats:
            leg_handles.extend([
                Patch(facecolor="#93C5FD", edgecolor="#1E3A8A", label=f"GUI (蓝) · {legend_a}"),
                Patch(facecolor="#3B82F6", edgecolor="#1E3A8A", label=f"GUI (蓝) · {legend_b}"),
            ])
        y_off = -0.24 if n_rows <= 7 else -0.18
        ax.legend(
            handles=leg_handles, loc="upper center", bbox_to_anchor=(0.5, y_off),
            ncol=3, fontsize=7.7, frameon=True, facecolor="white", framealpha=0.96,
        )
        fig.savefig(fpath, dpi=300, bbox_inches="tight", pad_inches=0.14)
        plt.close(fig)
        return fpath

    out_map: dict[str, list[tuple[str, Path]]] = {}

    for stale_png in (
        "fig_bench_01c_osworld_v2_sys36_partial.png",
        "fig_bench_01d_osworld_v2_sys36_binary.png",
        "fig_bench_02c_osworld_verified_v50_mean.png",
        "fig_bench_02d_osworld_verified_v50_binary.png",
    ):
        sp_path = FIG_DIR / stale_png
        if sp_path.exists():
            sp_path.unlink()

    # 1. OSWorld 2.0 (Full 108 Official Tasks) — Chart 1a (Binary %, matching Table 1 & official defaultMetric) & Chart 1b (Partial %)
    out_map["osworld_v2"] = [
        (
            "图 1a：OSWorld 2.0（官方完整 108 题全集）严格二值全通率对比（Binary Completion Rate %，从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_01b_osworld_v2_binary.png",
                "图 1a：OSWorld 2.0（官方完整 108 题全集）严格二值全通率对比 (Binary %，从上至下递增)",
                "Binary Completion Rate (%)",
                [
                    ("OSWorld-V2 Official E2E GUI (原论文) [Qwen 3.7-Plus · GUI]", 2.80, "2.80% (港大官方实测)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Kimi 2.6 · GUI]", 4.60, "4.60% (港大官方实测)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [MiniMax M3 · GUI]", 4.60, "4.60% (港大官方实测)", "gui"),
                    ("DeepSeek-Harness [HY4 · CLI]", dsh_v2["bin_pct"], f"{dsh_v2['bin_pct']:.2f}% ({dsh_v2['passed']}/108)", "cli"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Claude Sonnet 4.6 · GUI]", 8.30, "8.30% (港大官方实测)", "gui"),
                    ("StateAct (Salesforce 论文) [Claude Sonnet 4.6 · CLI]", 11.10, "11.10% (StateAct Table 4b)", "cli"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [GPT-5.5 · GUI]", 13.00, "13.00% (港大官方实测)", "gui"),
                    ("Bash-Only Pure Shell CLI (论文对照) [Claude Opus 4.8 · CLI]", 15.70, "15.70% (纯终端 Bash, Table 4a)", "cli"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Claude Opus 4.7 · GUI]", 18.20, "18.20% (港大官方实测)", "gui"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_v2["bin_pct"], f"{sa_v2['bin_pct']:.2f}% ({sa_v2['passed']}/108)", "cli"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Claude Opus 4.8 · GUI]", 20.60, "20.60% (港大官方实测)", "gui"),
                    ("Zen Agent [HY4]", z_v2["bin_pct"], f"{z_v2['bin_pct']:.2f}% ({z_v2['passed']}/108 · 同模型第一 & 超越 Opus 4.8)", "zen"),
                    ("OSWorld-V2 E2E GUI (自报 PR#495)* [MiniMax M3.1 Flash · GUI]", 26.85, "26.85%* (官网标注厂商自报)", "gui_hatched"),
                    ("StateAct (Salesforce 论文) [Claude Opus 4.8 · CLI]", 26.90, "26.90%", "cli"),
                    ("OSWorld-V2 Official E2E GUI (v26.08) [GPT-5.6 Sol · GUI]", 27.34, "27.34% (港大官方实测 2 轮均值)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (v26.08) [Claude Opus 5 · GUI]", 31.43, "31.43% (港大官方实测 7 轮均值)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (v2.1) [Claude Opus 5 max · GUI]", 44.33, "44.33% (港大官方实测 v2.1)", "gui"),
                ],
                xlim=(0.0, 65.0),
            ),
        ),
        (
            "图 1b：OSWorld 2.0（官方完整 108 题全集）细粒度检查点部分分对比（Partial Score %，从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_01a_osworld_v2_partial.png",
                "图 1b：OSWorld 2.0（官方完整 108 题全集）细粒度检查点部分分对比 (Partial %，从上至下递增)",
                "Partial Checkpoint Score (%)",
                [
                    ("DeepSeek-Harness [HY4 · CLI]", dsh_v2["mean_pct"], f"{dsh_v2['mean_pct']:.2f}%", "cli"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Qwen 3.7-Plus · GUI]", 21.50, "21.50% (港大官方实测)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Kimi 2.6 · GUI]", 22.10, "22.10% (港大官方实测)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [MiniMax M3 · GUI]", 22.30, "22.30% (港大官方实测)", "gui"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_v2["mean_pct"], f"{sa_v2['mean_pct']:.2f}%", "cli"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Claude Sonnet 4.6 · GUI]", 41.50, "41.50% (港大官方实测)", "gui"),
                    ("StateAct (Salesforce 论文) [Claude Sonnet 4.6 · CLI]", 42.00, "42.00% (StateAct Table 4b)", "cli"),
                    ("Bash-Only Pure Shell CLI (论文对照) [Claude Opus 4.8 · CLI]", 45.90, "45.90% (纯终端 Bash, Table 4a)", "cli"),
                    ("Zen Agent [HY4]", z_v2["mean_pct"], f"{z_v2['mean_pct']:.2f}% (超越纯 Bash Opus 4.8 & 同模型第一)", "zen"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Claude Opus 4.7 · GUI]", 48.91, "48.91% (港大官方实测)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [GPT-5.5 · GUI]", 49.50, "49.50% (港大官方实测)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (原论文) [Claude Opus 4.8 · GUI]", 54.80, "54.80% (港大官方实测)", "gui"),
                    ("StateAct (Salesforce 论文) [Claude Opus 4.8 · CLI]", 61.60, "61.60%", "cli"),
                    ("OSWorld-V2 E2E GUI (自报 PR#495)* [MiniMax M3.1 Flash · GUI]", 62.01, "62.01%* (官网标注厂商自报)", "gui_hatched"),
                    ("OSWorld-V2 Official E2E GUI (v26.08) [GPT-5.6 Sol · GUI]", 62.72, "62.72% (港大官方实测 2 轮均值)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (v26.08) [Claude Opus 5 · GUI]", 68.31, "68.31% (港大官方实测 7 轮均值)", "gui"),
                    ("OSWorld-V2 Official E2E GUI (v2.1) [Claude Opus 5 max · GUI]", 77.67, "77.67% (港大官方实测 v2.1)", "gui"),
                ],
                xlim=(0.0, 102.0),
            ),
        ),
    ]

    # 2. OSWorld-Verified (Full 361 Official Tasks) — Chart 2a (Mean %) & Chart 2b (Binary %)
    out_map["osworld_verified"] = [
        (
            "图 2a：OSWorld-Verified（官方完整 361 题标准全集）连续任务均分对比（Mean Score %，从上至下递增）",
            _plot_single(
                FIG_DIR / "fig_bench_02a_osworld_verified_mean.png",
                "图 2a：OSWorld-Verified（官方完整 361 题全集）连续任务均分对比 (Mean %，从上至下递增)",
                "Mean Task Score (%)",
                [
                    ("OSWorld-MCP Tool Agent (ICLR'26) [OpenAI o3 · CLI]", 25.20, "25.20% (158 MCP 工具)", "cli"),
                    ("OSWorld-MCP Tool Agent (ICLR'26) [Gemini-2.5-Pro · CLI]", 27.20, "27.20% (158 MCP 工具)", "cli"),
                    ("CoAct-1 Programmer-Only (纯代码 CLI) [OpenAI o4-mini · CLI]", 35.73, "35.73% (CoAct-1 Table 4 纯代码)", "cli"),
                    ("OpenAI Operator [GPT-4o CUA · GUI]", 38.10, "38.10%", "gui"),
                    ("DeepSeek-Harness [HY4 · CLI]", dsh_361["mean_pct"], f"{dsh_361['mean_pct']:.2f}%", "cli"),
                    ("OSWorld-MCP Tool Agent (ICLR'26) [Claude-4-Sonnet · CLI]", 43.30, "43.30% (158 MCP 工具)", "cli"),
                    ("OpenCUA [OpenCUA-72B · GUI]", 45.00, "45.00%", "gui"),
                    ("UI-TARS-2 [UI-TARS-2 · GUI]", 47.50, "47.50%", "gui"),
                    ("AutoGLM-OS [AutoGLM-OS-9B · GUI]", 48.10, "48.10%", "gui"),
                    ("Agent-S2.5 / OSWorld-MCP [Claude-4-Sonnet · GUI]", 49.50, "49.50%", "gui"),
                    ("EvoCUA [EvoCUA-32B · GUI]", 56.70, "56.70%", "gui"),
                    ("CoAct-1 (Code-First 编程主导) [o3 + o4-mini · CLI]", 60.76, "60.76%", "cli"),
                    ("OS-Symphony (ACL'26) [GPT-5 + UI-TARS · GUI]", 65.84, "65.84%", "gui"),
                    ("Agent-S3 [GPT-5 + UI-TARS-1.5 · GUI]", 69.90, "69.90%", "gui"),
                    ("OSWorld Official E2E GUI [Claude Sonnet 4.6 · GUI]", 72.50, "72.50%", "gui"),
                    ("OSWorld Official E2E GUI [Kimi-K2.6 · GUI]", 73.10, "73.10%", "gui"),
                    ("OSWorld Official E2E GUI [GPT-5.4 · GUI]", 75.00, "75.00%", "gui"),
                    ("OSWorld E2E GUI [MiniMax M3.1 · GUI]", 75.19, "75.19%", "gui"),
                    ("Zen Agent [HY4]", z_361["mean_pct"], f"{z_361['mean_pct']:.2f}% (超越 GPT-5.4 CUA)", "zen"),
                    ("OSWorld Official E2E GUI [Claude Opus 4.8 · GUI]", 80.90, "80.90%", "gui"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_361["mean_pct"], f"{sa_361['mean_pct']:.2f}%", "cli"),
                    ("StateAct [Claude Opus 4.8 · CLI]", 81.90, "81.90%", "cli"),
                    ("OSWorld Official E2E GUI [Claude Opus 5 max · GUI]", 83.39, "83.39%", "gui"),
                ],
                xlim=(0.0, 105.0),
            ),
        ),
        (
            "图 2b：OSWorld-Verified（官方完整 361 题标准全集）严格二值通过率对比（Binary %，从上至下递增）",
            _plot_single(
                FIG_DIR / "fig_bench_02b_osworld_verified_binary.png",
                "图 2b：OSWorld-Verified（官方完整 361 题全集）严格二值通过率对比 (Binary %，从上至下递增)",
                "Binary Pass Rate (%)",
                [
                    ("DeepSeek-Harness [HY4 · CLI]", dsh_361["bin_pct"], f"{dsh_361['bin_pct']:.2f}% ({dsh_361['passed']}/361)", "cli"),
                    ("Agent-S2.5 / OSWorld-MCP [Claude-4-Sonnet · GUI]", 49.50, "49.50%", "gui"),
                    ("Zen Agent [HY4]", z_361["bin_pct"], f"{z_361['bin_pct']:.2f}% ({z_361['passed']}/361)", "zen"),
                    ("OSWorld Official E2E GUI [Claude Opus 4.8 · GUI]", 77.30, "77.30%", "gui"),
                    ("StateAct [Claude Opus 4.8 · CLI]", 78.40, "78.40%", "cli"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_361["bin_pct"], f"{sa_361['bin_pct']:.2f}% ({sa_361['passed']}/361)", "cli"),
                ],
                xlim=(0.0, 102.0),
            ),
        ),
    ]

    # 3. OSWorld 1.0 (369 full original tasks)
    osw1_pub_asc = [
        ("OSWorld Screen+A11y [CogAgent-18B · GUI]", 1.12, "1.12%", "gui"),
        ("OSWorld Text->Python Code [Llama-3-70B · CLI]", 1.61, "1.61% (纯文本代码)", "cli"),
        ("OSWorld Screen+A11y [Gemini-1.5-Pro · GUI]", 5.40, "5.40%", "gui"),
        ("OSWorld Screen+A11y [Claude-3-Opus · GUI]", 6.72, "6.72%", "gui"),
        ("OSWorld Text->Python Code [Qwen-Max · CLI]", 6.87, "6.87% (纯文本代码)", "cli"),
        ("Aguvis Pure-Vision [Aguvis-72B · GUI]", 10.30, "10.30%", "gui"),
        ("OSWorld Screen+A11y [GPT-4o · GUI]", 11.21, "11.21%", "gui"),
        ("OSWorld Text->Python Code [GPT-4o · CLI]", 11.36, "11.36% (纯文本代码)", "cli"),
        ("OSWorld Text->Python Code [GPT-4 · CLI]", 12.24, "12.24% (纯文本代码)", "cli"),
        ("OSWorld SoM [GPT-4V · GUI]", 12.24, "12.24%", "gui"),
        ("Aria-UI [GPT-4o + Aria-UI · GUI]", 15.20, "15.20%", "gui"),
        ("UI-TARS-DPO [UI-TARS-7B-DPO · GUI]", 18.70, "18.70%", "gui"),
        ("Anthropic CUA [Claude 3.5 Sonnet · GUI]", 22.00, "22.00%", "gui"),
        ("UI-TARS-DPO [UI-TARS-72B-DPO · GUI]", 24.60, "24.60%", "gui"),
        ("Programmatic API-Tool Agent [GPT-4o · CLI]", 26.20, "26.20% (ComputerRL API)", "cli"),
        ("Agent-S2 (COLM'25) [Claude 3.7 + UI-TARS · GUI]", 34.50, "34.50%", "gui"),
        ("InfantAgent (Bash/Code Tool) [Claude 3.5 / GPT-4o · CLI]", 35.30, "35.30%", "cli"),
    ]
    out_map["osworld_v1"] = [
        (
            "图 3a：OSWorld 1.0（全量 369 题分母）连续任务均分对比（Mean %，从上至下递增）",
            _plot_single(
                FIG_DIR / "fig_bench_03a_osworld_v1_mean.png",
                "图 3a：OSWorld 1.0（369 题完整分母）连续任务均分对比 (Mean %，从上至下递增)",
                "Full-369 Mean Task Score (%)",
                [
                    *osw1_pub_asc,
                    ("DeepSeek-Harness [HY4 · CLI]", dsh_369["mean_pct"], f"{dsh_369['mean_pct']:.2f}%", "cli"),
                    ("Human Reference [人类专家桌面操作上界]", 72.36, "72.36%", "other_ref"),
                    ("Zen Agent [HY4]", z_369["mean_pct"], f"{z_369['mean_pct']:.2f}%", "zen"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_369["mean_pct"], f"{sa_369['mean_pct']:.2f}%", "cli"),
                ],
                xlim=(0.0, 100.0),
            ),
        ),
        (
            "图 3b：OSWorld 1.0（全量 369 题分母）严格二值通过率对比（Binary %，从上至下递增）",
            _plot_single(
                FIG_DIR / "fig_bench_03b_osworld_v1_binary.png",
                "图 3b：OSWorld 1.0（369 题完整分母）严格二值通过率对比 (Binary %，从上至下递增)",
                "Full-369 Binary Pass Rate (%)",
                [
                    *osw1_pub_asc,
                    ("DeepSeek-Harness [HY4 · CLI]", dsh_369["bin_pct"], f"{dsh_369['bin_pct']:.2f}% ({dsh_369['passed']}/369)", "cli"),
                    ("Zen Agent [HY4]", z_369["bin_pct"], f"{z_369['bin_pct']:.2f}% ({z_369['passed']}/369)", "zen"),
                    ("Human Reference [人类专家桌面操作上界]", 72.36, "72.36%", "other_ref"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_369["bin_pct"], f"{sa_369['bin_pct']:.2f}% ({sa_369['passed']}/369)", "cli"),
                ],
                xlim=(0.0, 100.0),
            ),
        ),
    ]

    # 4. GCBench (440 tasks) — Chart 4a (Full Pass Rate % ascending) & Chart 4b (Speed Performance: slowest at top -> fastest at bottom)
    out_map["gcbench"] = [
        (
            "图 4a：GCBench 全检查点通过率对比（Full Pass Rate %，从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_04a_gcbench_pass.png",
                "图 4a：GCBench / GUI-vs-CLI（440 题跨 18 款软件）全检查点通过率对比 (从上至下递增)",
                "Full Pass Rate (%)",
                [
                    ("Qwen3.5 GUI [Qwen3.5-27B · GUI]", 19.30, "19.30%", "gui"),
                    ("EvoCUA GUI [EvoCUA-32B · GUI]", 23.90, "23.90%", "gui"),
                    ("Claude Code + CLI-Anything Skills [Opus 4.7 · CLI]", 24.30, "24.30%", "cli"),
                    ("Codex CLI + CLI-Anything Skills [GPT-5.4 · CLI]", 24.30, "24.30%", "cli"),
                    ("Claude Code + CLI-Anything Skills [Sonnet 4.6 · CLI]", 25.20, "25.20%", "cli"),
                    ("Screen-Only GUI [Kimi-K2.6 · GUI]", 38.60, "38.60%", "gui"),
                    ("Codex CLI + CLI-Anything Skills [GPT-5.5 · CLI]", 48.20, "48.20%", "cli"),
                    ("Screen-Only GUI [Claude Sonnet 4.6 · GUI]", 49.10, "49.10%", "gui"),
                    ("Screen-Only GUI [Claude Opus 4.7 · GUI]", 55.90, "55.90%", "gui"),
                    ("Screen-Only GUI [GPT-5.4 · 原论文最佳盲测]", 59.10, "59.10%", "gui"),
                    ("Zen Agent [HY4]", gvc["pass_rate_pct"], f"{gvc['pass_rate_pct']:.2f}% ({gvc['passed_binary']}/440 · 盲测全场第一)", "zen"),
                    ("Codex + Patched Skills* [GPT-5.5 · 非盲测补丁参照*]", 69.30, "69.30%* (非盲测)", "cli_hatched"),
                ],
                xlim=(0.0, 102.0),
            ),
        ),
        (
            "图 4b：GCBench 单题平均耗时对比（耗时越短速度表现越优，从上至下按速度表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_04b_gcbench_time.png",
                "图 4b：GCBench 单题平均执行耗时对比 (秒，耗时越短表现越优：从上至下按速度表现递增)",
                "Mean Execution Time per Task (seconds, 越短越快 · 越靠下速度表现越优)",
                [
                    ("Screen-Only GUI [Kimi-K2.6 · GUI]", 1421.2, "1421.2s (Pass 38.6%)", "gui"),
                    ("Screen-Only GUI [GPT-5.4 · 原论文最佳盲测]", 455.8, "455.8s (Pass 59.1%)", "gui"),
                    ("Screen-Only GUI [Claude Opus 4.7 · GUI]", 346.4, "346.4s (Pass 55.9%)", "gui"),
                    ("Codex CLI + CLI-Anything Skills [GPT-5.4 · CLI]", 254.4, "254.4s (Pass 24.3%)", "cli"),
                    ("Claude Code + CLI-Anything Skills [Opus 4.7 · CLI]", 248.8, "248.8s (Pass 24.3%)", "cli"),
                    ("Screen-Only GUI [Claude Sonnet 4.6 · GUI]", 245.4, "245.4s (Pass 49.1%)", "gui"),
                    ("Zen Agent [HY4]", gvc["mean_wall_time_s"], f"{gvc['mean_wall_time_s']:.1f}s (Pass {gvc['pass_rate_pct']:.1f}%, 较 GPT-5.4 GUI 快 2.0x)", "zen"),
                    ("Claude Code + CLI-Anything Skills [Sonnet 4.6 · CLI]", 208.6, "208.6s (Pass 25.2%)", "cli"),
                    ("Codex CLI + CLI-Anything Skills [GPT-5.5 · CLI]", 188.1, "188.1s (Pass 48.2%)", "cli"),
                    ("Codex + Patched Skills* [GPT-5.5 · 非盲测补丁参照*]", 162.6, "162.6s* (Pass 69.3%*)", "cli_hatched"),
                ],
                xlim=(0.0, 1780.0),
                higher_is_better=False,
            ),
        ),
    ]

    # 5. OpenComputer (900 tasks)
    out_map["opencomputer"] = [
        (
            "图 5a：OpenComputer 全任务满分成功率对比（Full Task Success %，从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_05a_opencomputer_success.png",
                "图 5a：OpenComputer（900 题跨 32 款软件）全任务满分成功率对比 (从上至下递增)",
                "Full Task Success Rate (%)",
                [
                    ("GUI-OWL-1.5 Open CUA [GUI-OWL-1.5-8B · GUI]", 5.70, "5.70%", "gui"),
                    ("Qwen3.5 Open CUA [Qwen-3.5-9B · GUI]", 7.80, "7.80%", "gui"),
                    ("EvoCUA Open CUA [EvoCUA-8B · GUI]", 10.90, "10.90%", "gui"),
                    ("Prompted Multimodal CUA [Gemini-3-Flash · GUI]", 16.40, "16.40%", "gui"),
                    ("Anthropic Claude Code + CLI-Anything* [Claude Sonnet 4.6 · CLI]", 23.05, "23.05%* (全集折算：仅支持 343/1000 题 @ 67.2%)", "cli_hatched"),
                    ("Qwen3.5 Open CUA [Qwen-3.5-27B · GUI]", 32.30, "32.30%", "gui"),
                    ("Kimi CUA [Kimi-K2.6 · GUI]", 58.80, "58.80%", "gui"),
                    ("Zen Agent [HY4]", oc["pass_rate_pct"], f"{oc['pass_rate_pct']:.2f}% (574/900)", "zen"),
                    ("Anthropic CUA [Claude Sonnet 4.6 · GUI]", 64.40, "64.40%", "gui"),
                    ("OpenComputer Paper GUI Agent [GPT-5.4 · GUI]", 68.30, "68.30%", "gui"),
                ],
                xlim=(0.0, 96.0),
            ),
        ),
        (
            "图 5b：OpenComputer 细粒度检查点平均奖励对比（Average Checklist Reward %，从上至下递增）",
            _plot_single(
                FIG_DIR / "fig_bench_05b_opencomputer_reward.png",
                "图 5b：OpenComputer 细粒度检查点平均奖励对比 (Average Checklist Reward %，从上至下递增)",
                "Average Checklist Reward (%)",
                [
                    ("Prompted Multimodal CUA [Gemini-3-Flash · GUI]", 37.00, "37.00%", "gui"),
                    ("Qwen3.5 Open CUA [Qwen-3.5-27B · GUI]", 59.40, "59.40%", "gui"),
                    ("Kimi CUA [Kimi-K2.6 · GUI]", 70.70, "70.70%", "gui"),
                    ("Anthropic CUA [Claude Sonnet 4.6 · GUI]", 76.60, "76.60%", "gui"),
                    ("Zen Agent [HY4]", oc["mean_score_pct"], f"{oc['mean_score_pct']:.2f}% (微超 Claude Sonnet 4.6)", "zen"),
                    ("OpenComputer Paper GUI Agent [GPT-5.4 · GUI]", 88.40, "88.40%", "gui"),
                ],
                xlim=(0.0, 108.0),
            ),
        ),
    ]

    # 6. SpreadsheetBench Verified (400 tasks)
    out_map["spreadsheetbench"] = [
        (
            "图 6：SpreadsheetBench Verified 严格指令级准确率对比（从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_06_spreadsheetbench.png",
                "图 6：SpreadsheetBench Verified（400 题真实电子表格基准）各智能体对比 (从上至下递增)",
                "Instruction-Level Accuracy under Hard Restriction (%)",
                [
                    ("Single-Round [Qwen2-72B-Instruct · CLI]", 10.64, "10.64%", "cli"),
                    ("Single-Round [DeepSeek-Coder-V2 · CLI]", 12.83, "12.83%", "cli"),
                    ("Single-Round Hard [GPT-4o · CLI]", 15.02, "15.02%", "cli"),
                    ("Single-Round Soft [GPT-4o · CLI]", 18.35, "18.35%", "cli"),
                    ("Multi-Round Code Agent [Claude 3.5 Sonnet · CLI]", 23.65, "23.65%", "cli"),
                    ("Standard SWE Scaffold [GPT-5.2 · CLI]", 26.80, "26.80%", "cli"),
                    ("Standard SWE Scaffold [Claude Opus 4.6 · CLI]", 34.80, "34.80%", "cli"),
                    ("SheetAgent / Multi-Round ReAct [GPT-4o · CLI]", 45.50, "45.50%", "cli"),
                    ("Zen Agent [HY4]", ssb["pass_rate_pct"], f"{ssb['pass_rate_pct']:.2f}% (290/400 · 通用智能体第一)", "zen"),
                    ("GRID Agent* [专有商业表格引擎*]", 91.25, "91.25%* (垂直商业产品)", "other_ref"),
                    ("GPT for Excel* [专有商业 Excel 插件*]", 92.50, "92.50%* (垂直商业产品)", "other_ref"),
                ],
                xlim=(0.0, 118.0),
            ),
        ),
    ]

    # 7. OfficeBench (300 tasks)
    out_map["officebench"] = [
        (
            "图 7：OfficeBench 跨应用办公自动化任务成功率对比（从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_07_officebench.png",
                "图 7：OfficeBench（300 题跨文档/表格/PDF/邮件/日历自动化）各智能体对比 (从上至下递增)",
                "Task Success Rate (%)",
                [
                    ("OfficeBench Multi-App Agent [GPT-3.5-Turbo · CLI]", 5.35, "5.35%", "cli"),
                    ("OfficeBench Multi-App Agent [Gemini-1.5-Flash · CLI]", 18.67, "18.67%", "cli"),
                    ("OfficeBench Multi-App Agent [Qwen2-72B-Instruct · CLI]", 21.16, "21.16%", "cli"),
                    ("OfficeBench Multi-App Agent [Gemini-1.5-Pro · CLI]", 26.00, "26.00%", "cli"),
                    ("OfficeBench Multi-App Agent [Llama-3-70B · CLI]", 27.33, "27.33%", "cli"),
                    ("OfficeBench Multi-App Agent [GPT-4-Turbo · CLI]", 38.00, "38.00%", "cli"),
                    ("OfficeBench Multi-App Agent [GPT-4o · CLI]", 47.00, "47.00%", "cli"),
                    ("Zen Agent [HY4]", ob["pass_rate_pct"], f"{ob['pass_rate_pct']:.2f}% (188/300 · 全场第一)", "zen"),
                ],
                xlim=(0.0, 90.0),
            ),
        ),
    ]

    # 8. OfficeWorld (180 tasks)
    out_map["officeworld"] = [
        (
            "图 8：OfficeWorld 全量 180 题任务成功率对比（从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_08_officeworld.png",
                "图 8：OfficeWorld（180 题 LibreOffice 文档/表格/幻灯片编辑）各智能体对比 (从上至下递增)",
                "Task Success Rate (%)",
                [
                    ("OSWorld Screen+A11y [Claude-3-Opus · GUI]", 8.90, "8.90%", "gui"),
                    ("OSWorld Screen+A11y [GPT-4V · GUI]", 11.40, "11.40%", "gui"),
                    ("OfficeWorld API-Tool Agent [Gemini-2.5-Pro · CLI]", 12.20, "12.20% (ComputerRL Table 2)", "cli"),
                    ("OSWorld Screen+A11y [GPT-4o · GUI]", 15.20, "15.20%", "gui"),
                    ("OfficeWorld API-Tool Agent [GPT-4o · CLI]", 16.10, "16.10% (ComputerRL Table 2)", "cli"),
                    ("OfficeWorld API-Tool Agent [DeepSeek-V3.1 · CLI]", 21.10, "21.10% (ComputerRL Table 2)", "cli"),
                    ("OfficeWorld API-Tool Agent [Claude 3.7 Sonnet · CLI]", 21.70, "21.70% (ComputerRL Table 2)", "cli"),
                    ("OfficeWorld API-Tool Agent [DeepSeek-R1 · CLI]", 22.80, "22.80% (ComputerRL Table 2)", "cli"),
                    ("OfficeWorld API-Tool Agent [Claude 4.0 Sonnet · CLI]", 24.40, "24.40% (ComputerRL Table 2)", "cli"),
                    ("OfficeWorld API-Tool Agent [GPT-4.1 · CLI]", 25.00, "25.00% (ComputerRL Table 2)", "cli"),
                    ("Anthropic CUA [Claude 3.5 Sonnet · GUI]", 26.50, "26.50%", "gui"),
                    ("OfficeWorld API-Tool Agent [OpenAI o3 · CLI]", 33.90, "33.90% (ComputerRL Table 2)", "cli"),
                    ("UI-TARS-DPO [UI-TARS-72B-DPO · GUI]", 41.50, "41.50%", "gui"),
                    ("AutoGLM-OS (Online RL) [AutoGLM-OS-9B · GUI]", 48.10, "48.10%", "gui"),
                    ("Zen Agent [HY4]", ow["pass_rate_pct"], f"{ow['pass_rate_pct']:.2f}% ({ow['passed_binary']}/180 · 全场第一)", "zen"),
                ],
                xlim=(0.0, 106.0),
            ),
        ),
    ]

    # 9. SkillsBench (87 tasks)
    skb_delta = round(skb_cur["pass_rate_pct"] - skb_no["pass_rate_pct"], 2)
    out_map["skillsbench"] = [
        (
            "图 9a：SkillsBench 成对任务通过率对比（按 Curated-Skills 通过率从上至下递增）",
            _plot_paired(
                FIG_DIR / "fig_bench_09a_skillsbench_pass.png",
                "图 9a：SkillsBench（87 题成对评测：No-Skills vs. Curated-Skills，从上至下按表现递增）",
                "Task-Macro Pass Rate (%)",
                "No-Skills（无外部技能文档）",
                "Curated-Skills（注入专家技能文档）",
                [
                    ("OpenHands [GPT-5.4 Mini · CLI]", None, 41.4, "cli"),
                    ("OpenHands [DeepSeek V4 Flash · CLI]", None, 44.7, "cli"),
                    ("Zen Agent [HY4]", skb_no["pass_rate_pct"], skb_cur["pass_rate_pct"], "zen"),
                    ("OpenHands [Claude Sonnet 4.6 · CLI]", None, 47.2, "cli"),
                    ("18-Config Paper Mean [18 组 CLI 代理均值]", 33.9, 50.5, "cli"),
                    ("Gemini CLI [Gemini 3.1 Pro · CLI]", 36.0, 60.8, "cli"),
                    ("Anthropic Claude Code [Claude Opus 4.7 · CLI]", 43.0, 61.2, "cli"),
                    ("OpenAI Codex CLI [GPT-5.5 · CLI]", 46.8, 66.5, "cli"),
                    ("OpenHands [GPT-5.5 · CLI]", 51.5, 67.3, "cli"),
                ],
            ),
        ),
        (
            "图 9b：SkillsBench 注入专家技能净增益对比（Absolute Skill Gain Δ pp，从上至下递增）",
            _plot_single(
                FIG_DIR / "fig_bench_09b_skillsbench_delta.png",
                "图 9b：SkillsBench 注入专家技能绝对增益对比 (Δ = Curated - No-Skills, pp，从上至下递增)",
                "Absolute Skill Gain Δ (percentage points)",
                [
                    ("Zen Agent [HY4]", skb_delta, f"+{skb_delta:.2f} pp ({skb_no['pass_rate_pct']:.1f}% → {skb_cur['pass_rate_pct']:.1f}%)", "zen"),
                    ("OpenHands [GPT-5.5 · CLI]", 15.80, "+15.80 pp (51.5% → 67.3%)", "cli"),
                    ("18-Config Paper Mean [18 组 CLI 均值*]", 16.60, "+16.60 pp (33.9% → 50.5%)", "cli_hatched"),
                    ("Anthropic Claude Code [Claude Opus 4.7 · CLI]", 18.20, "+18.20 pp (43.0% → 61.2%)", "cli"),
                    ("OpenAI Codex CLI [GPT-5.5 · CLI]", 19.70, "+19.70 pp (46.8% → 66.5%)", "cli"),
                    ("Gemini CLI [Gemini 3.1 Pro · CLI]", 24.80, "+24.80 pp (36.0% → 60.8%)", "cli"),
                ],
                xlim=(0.0, 34.0),
            ),
        ),
    ]

    # 10. Terminal-Bench 2.0 (89 tasks)
    out_map["terminal_bench_2"] = [
        (
            "图 10：Terminal-Bench 2.0 命令行系统工程任务解决率对比（从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_10_terminal_bench_2.png",
                "图 10：Terminal-Bench 2.0（89 题纯命令行系统工程，ICLR 2026）各智能体对比 (从上至下递增)",
                "Task Resolution Rate (%)",
                [
                    ("OpenHands [Qwen 3 Coder 480B · CLI]", 24.30, "24.3%", "cli"),
                    ("Terminus 2 [Gemini 2.5 Pro · CLI]", 32.60, "32.6%", "cli"),
                    ("Terminus 2 [Kimi K2 Thinking · CLI]", 35.70, "35.7%", "cli"),
                    ("Claude Code [Claude Sonnet 4.5 · CLI]", 40.10, "40.1%", "cli"),
                    ("Terminus 2 [Claude Sonnet 4.5 · CLI]", 42.80, "42.8%", "cli"),
                    ("Zen Agent [HY4]", tb2["pass_rate_pct"], f"{tb2['pass_rate_pct']:.2f}% (39/89)", "zen"),
                    ("OpenHands [Claude Opus 4.5 · CLI]", 51.90, "51.9%", "cli"),
                    ("Claude Code [Claude Opus 4.5 · CLI]", 52.10, "52.1%", "cli"),
                    ("Terminus 2 [GPT-5.2 · CLI]", 54.00, "54.0%", "cli"),
                    ("Terminus 2 [Gemini 3 Pro · CLI]", 56.90, "56.9%", "cli"),
                    ("Terminus 2 [Claude Opus 4.5 · CLI]", 57.80, "57.8%", "cli"),
                    ("OpenAI Codex CLI [GPT-5.2 · CLI]", 62.90, "62.9%", "cli"),
                    ("OpenSage* [Frontier Ensemble · CLI 自编程 arXiv*]", 78.40, "78.4%*", "cli_hatched"),
                ],
                xlim=(0.0, 96.0),
            ),
        ),
    ]

    # 11. SWE-bench Verified (500 tasks)
    out_map["swebench_verified"] = [
        (
            "图 11：SWE-bench Verified 真实代码仓库缺陷解决率对比（从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_11_swebench_verified.png",
                "图 11：SWE-bench Verified（500 题真实 Python 仓库缺陷修复）各智能体对比 (从上至下递增)",
                "% Resolved (500 Verified GitHub Issues)",
                [
                    ("SWE-agent [GPT-4o · CLI]", 33.20, "33.20%", "cli"),
                    ("SWE-agent [Claude 3.5 Sonnet · CLI]", 33.60, "33.60%", "cli"),
                    ("AutoCodeRover v2 [GPT-4o · CLI]", 38.40, "38.40%", "cli"),
                    ("Moatless Tools [Claude 3.5 Sonnet · CLI]", 38.80, "38.80%", "cli"),
                    ("Agentless-1.5 [Claude 3.5 Sonnet · CLI]", 50.80, "50.80%", "cli"),
                    ("OpenHands CodeAct [Claude 3.5 Sonnet · CLI]", 53.00, "53.00%", "cli"),
                    ("Zen Agent [HY4]", swe["pass_rate_pct"], f"{swe['pass_rate_pct']:.2f}% (283/500)", "zen"),
                    ("mini-SWE / OpenHands* [Claude 4.5/4.7 & GPT-5 · CLI 榜单梯队*]", 76.00, "~72–80%+", "cli_hatched"),
                ],
                xlim=(0.0, 96.0),
            ),
        ),
    ]

    # 12. SWE-Skills-Bench (98 tasks)
    swesk_delta = round(swesk_one["mean_score_pct"] - swesk_no["mean_score_pct"], 2)
    out_map["swe_skills_bench"] = [
        (
            "图 12a：SWE-Skills-Bench 成对测试通过率对比（按 one 通过率从上至下递增）",
            _plot_paired(
                FIG_DIR / "fig_bench_12a_swe_skills_pass.png",
                "图 12a：SWE-Skills-Bench（98 题成对评测：none vs. one，从上至下按表现递增）",
                "Mean Test Pass Ratio (%)",
                "none（无技能基线）",
                "one（注入静态 SKILL.md）",
                [
                    ("Zen Agent [HY4]", swesk_no["mean_score_pct"], swesk_one["mean_score_pct"], "zen"),
                    ("Anthropic Claude Code [Claude Haiku 4.5 · CLI]", 74.20, 74.50, "cli"),
                    ("OpenAI Codex CLI [GPT-5.4-mini · CLI]", 76.00, 76.70, "cli"),
                    ("4-Config Paper Mean [4 组 CLI 代理均值]", 76.59, 76.93, "cli"),
                    ("OpenAI Codex CLI [Kimi-K2.6 · CLI]", 77.60, 77.30, "cli"),
                    ("Anthropic Claude Code [Kimi-K2.6 · CLI]", 78.50, 79.20, "cli"),
                ],
            ),
        ),
        (
            "图 12b：SWE-Skills-Bench 注入静态 SWE 技能净变化对比（Paired Δ pp，从上至下递增）",
            _plot_single(
                FIG_DIR / "fig_bench_12b_swe_skills_delta.png",
                "图 12b：SWE-Skills-Bench 静态技能成对净变化 (Δ = one - none, pp，从上至下递增)",
                "Paired Skill Effect Δ (percentage points, 0 附近或负值印证静态冗长技能无显著正增益)",
                [
                    ("Zen Agent [HY4]", swesk_delta, f"{swesk_delta:+.2f} pp (上下文稀释负迁移)", "zen"),
                    ("OpenAI Codex CLI [Kimi-K2.6 · CLI]", -0.29, "-0.29 pp (负迁移)", "cli"),
                    ("Anthropic Claude Code [Claude Haiku 4.5 · CLI]", 0.26, "+0.26 pp", "cli"),
                    ("4-Config Paper Mean [原论文 CLI 均值*]", 0.34, "+0.34 pp (近似零增益)", "cli_hatched"),
                    ("Anthropic Claude Code [Kimi-K2.6 · CLI]", 0.64, "+0.64 pp", "cli"),
                    ("OpenAI Codex CLI [GPT-5.4-mini · CLI]", 0.76, "+0.76 pp", "cli"),
                ],
                xlim=(-4.8, 2.4),
                zero_vline=True,
            ),
        ),
    ]

    # 13. MiniWoB++ (128 environments)
    out_map["miniwob"] = [
        (
            "图 13：MiniWoB++ 动态网页控件交互成功率对比（从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_13_miniwob.png",
                "图 13：MiniWoB++（本文零样本全 128 环境 vs. 文献子集基线，从上至下按数值递增）",
                "Success Rate (%)",
                [
                    ("Zen Agent [HY4]", mw["pass_rate_pct"], f"{mw['pass_rate_pct']:.2f}% (85/128 全集零样本)", "zen"),
                    ("Pix2Act BC [像素 GUI 监督克隆 59 题子集]", 67.20, "67.20% (59 题 GUI BC)", "gui"),
                    ("SeeClick [SeeClick-9.6B · 像素 GUI 零样本 56 题子集]", 73.60, "73.60% (56 题 GUI 零样本)", "gui"),
                    ("RCI* [GPT-4 · 符号 DOM 少样本 54 题子集*]", 90.60, "90.6%* (54 题 DOM 少样本)", "cli_hatched"),
                    ("CC-Net* [240 万轨迹像素+DOM 104 题子集*]", 93.50, "93.5%* (104 题微调+RL)", "gui_hatched"),
                    ("Pix2Act+RL* [像素 GUI 微调+RL 59 题子集*]", 96.20, "96.2%* (59 题微调+RL)", "gui_hatched"),
                    ("Synapse* [GPT-3.5 · 符号 DOM 示范库 64 题子集*]", 99.20, "99.2%* (64 题 DOM 少样本)", "cli_hatched"),
                ],
                xlim=(0.0, 125.0),
            ),
        ),
    ]

    # 14. StarShell Enterprise Suite (729 tasks)
    out_map["starshell"] = [
        (
            "图 14a：StarShell 企业 SaaS 自动化任务成功率对比（从上至下按表现递增）",
            _plot_single(
                FIG_DIR / "fig_bench_14a_starshell_success.png",
                "图 14a：StarShell Enterprise Suite（729 题商业 SaaS）任务成功率对比 (从上至下递增)",
                "Enterprise Task Success Rate (%)",
                [
                    ("Off-the-Shelf Fixed MCP Agent* [Claude Sonnet 4.6 · 固定MCP*]", 32.90, "32.9% (固定MCP退化)", "cli_hatched"),
                    ("Off-the-Shelf Fixed MCP Agent* [Claude Opus 4.6 · 固定MCP*]", 39.20, "39.2% (固定MCP退化)", "cli_hatched"),
                    ("StarShell Pure Terminal [GPT-5.4 · CLI]", 73.50, "73.5%", "cli"),
                    ("StarShell Pure Terminal [Gemini 3.1 Pro · CLI]", 77.50, "77.5%", "cli"),
                    ("StarShell Pure Terminal [Claude Opus 4.6 · CLI]", 78.70, "78.7%", "cli"),
                    ("Playwright Web GUI Agent [Claude Opus 4.6 · GUI]", 79.90, "79.9%", "gui"),
                    ("StarShell Hybrid (Terminal+Web) [Claude Opus 4.6 · CLI]", 81.40, "81.4%", "cli"),
                ],
                xlim=(0.0, 102.0),
            ),
        ),
        (
            "图 14b：StarShell 单题平均 API 调用成本对比（成本越低效率越优，从上至下按成本效率递增）",
            _plot_single(
                FIG_DIR / "fig_bench_14b_starshell_cost.png",
                "图 14b：StarShell 单题平均 API 成本对比 ($USD/题，成本越低越优：从上至下按成本效率递增)",
                "Average API Cost per Task ($USD, 越低越省 · 越靠下成本表现越优)",
                [
                    ("Playwright Web GUI Agent [Claude Opus 4.6 · GUI]", 3.97, "$3.97/题 (Success 79.9%, 较纯终端贵 3.25x)", "gui"),
                    ("StarShell Hybrid (Terminal+Web) [Claude Opus 4.6 · CLI]", 2.22, "$2.22/题 (Success 81.4%)", "cli"),
                    ("StarShell Pure Terminal [Claude Opus 4.6 · CLI]", 1.22, "$1.22/题 (Success 78.7%)", "cli"),
                    ("StarShell Pure Terminal [GPT-5.4 · CLI]", 0.19, "$0.19/题 (Success 73.5%)", "cli"),
                    ("StarShell Pure Terminal [Gemini 3.1 Pro · CLI]", 0.09, "$0.09/题 (Success 77.5%)", "cli"),
                ],
                xlim=(0.0, 5.5),
                higher_is_better=False,
            ),
        ),
    ]

    return out_map


def _assert_no_forbidden(text: str, where: str) -> None:
    low = text.lower()
    for term in FORBIDDEN_SUBSTRINGS:
        if term.lower() in low:
            idx = low.find(term.lower())
            ctx = text[max(0, idx - 40): idx + 60]
            raise RuntimeError(f"FORBIDDEN TERM {term!r} found in {where}: ...{ctx}...")


def _classify_table_row(r: dict[str, Any]) -> tuple[str, str, str]:
    m_str = str(r.get("model", "")).strip()
    if m_str.upper() == "HY4":
        m_grp = "hy4"
    elif m_str.lower() == "human" or "专有商业表格引擎" in m_str:
        m_grp = "ref"
    else:
        m_grp = "other"

    if r.get("is_zen"):
        return ("CLI", "zen", m_grp)
    if m_str.lower() == "human":
        return ("人类", "other", "ref")
    if "专有商业" in r.get("paradigm", "") or "商业 Excel 插件" in r.get("agent", "") or "商业表格引擎" in r.get("agent", ""):
        return ("专用插件", "other", "ref")
    pd = r.get("paradigm", "").strip().upper()
    if pd == "GUI":
        return ("GUI", "gui", m_grp)
    if pd == "CLI":
        return ("CLI", "cli", m_grp)
    ag = r.get("agent", "")
    if "StateAct" in ag or "StarShell" in ag or ("MCP" in ag and "OSWorld-MCP" not in ag):
        return ("CLI", "cli", m_grp)
    gui_kws = (
        "GUI", "屏幕", "视觉", "像素", "桌面动作", "无障碍树", "接地", "ComputerRL",
        "Pix2Act", "CC-Net", "SeeClick", "AutoGLM-OS", "UI-TARS", "OpenCUA",
        "Operator", "OS-Symphony", "Agent-S", "CoAct-1", "EvoCUA", "Aria-UI",
        "Aguvis", "Playwright Web GUI",
    )
    if any(k in (ag + " " + r.get("paradigm", "")) for k in gui_kws):
        return ("GUI", "gui", m_grp)
    return ("CLI", "cli", m_grp)


def _format_fig_tag(idx: int, count: int) -> str:
    if count <= 1:
        return f"图 {idx}"
    letters = "abcdefgh"[:count]
    return " / ".join(f"图 {idx}{ch}" for ch in letters)


def render_markdown(suites: list[dict[str, Any]], osw: dict[str, Any], fig_map: dict[str, list[tuple[str, Path]]], now_str: str) -> str:
    total_charts = sum(len(v) for v in fig_map.values())
    lines = [
        "# Zen Agent 全量 Benchmark 实验结果与公开 SOTA 全景对比报告（仅供内部选型决策参考）",
        "",
        f"- **更新时间**：`{now_str}`",
        "- **Zen Agent 对外统一汇报口径**：全篇仅汇报**唯一一版 `Zen Agent + HY4` 实测成绩**，所有评测基准均使用各基准**官方原版全量题库分母**与**未修改官方验证器/评分程序（Original Judge）**，每个基准仅给出一套官方标准结果。",
        f"- **统一上下排序规则（表现越高排得越靠后/越靠下）与五色视觉编码**：全篇 **14 张极简五列对比表 + {total_charts} 幅独立柱状图** 均严格统一按**表现从低到高自上而下排列（表现越低在上方，表现越高排在越后方/下方）**，表格与主柱状图逐行一一对应；五色统一区分 **`Zen Agent`（红）**、**`GUI` 智能体（蓝）**、**`CLI` 智能体（绿）** 及 **`HY4` 模型（紫）**、**`其他外部模型`（琥珀黄）**。",
        "",
        "## 一、客观梯队定位：Zen Agent (HY4) 在全部 14 个 Benchmark 中真实处于什么地位？",
        "",
        "1. **第一梯队（全场盲测第一 / 跨模型击败公开 SOTA — 最核心主推王牌基准，4 个）**：",
        "   - **`GCBench / GUI-vs-CLI`（440 题，2026）**：Zen Agent (`HY4`) 达 **`66.14%` Full Pass (`291/440`, 平均耗时 `227.9s`)**，在所有无泄漏盲测智能体中**排名全场第一**——同时跨模型击败最强屏幕 GUI 基线 `GPT-5.4` (`59.10%`, `455.8s`, +7.04 pp 且快 2.0 倍)、`Claude Opus 4.7` GUI (`55.90%`) 以及最强 CLI 技能基线 `Codex CLI + GPT-5.5` (`48.20%`, **+17.94 pp**)。",
        "   - **`SpreadsheetBench Verified`（400 题，NeurIPS 2024 D&B）**：Zen Agent (`HY4`) 达 **`72.50%` (`290/400`)**，在所有通用智能体框架中**排名第一**，大幅超越学术多轮基线 `SheetAgent/GPT-4o` (`45.50%`, **+27.00 pp**) 及通用 SWE 脚手架 `Claude Opus 4.6` (`34.80%`)。",
        "   - **`OfficeBench`（300 题）**：Zen Agent (`HY4`) 达 **`62.67%` (`188/300`)**，超越原论文最高 `GPT-4o` (`47.00%`, **+15.67 pp**)，位居公开结果第一。",
        "   - **`OfficeWorld`（180 题，2025）**：Zen Agent (`HY4`) 达 **`73.33%` (`132/180`)**，大幅领先 `AutoGLM-OS-9B` (`48.10%`) 与 `UI-TARS-72B` (`41.50%`)，位居公开结果第一。",
        "2. **第二梯队（2026 高难旗舰基准：完整官方题集上同模型 HY4 全面领先 StateAct 且跨模型赢过部分闭源大模型，但低于官网动态更新的 Claude Opus 5 / GPT-5.6 Sol 榜首，2 个）**：",
        f"   - **`OSWorld 2.0`（108 题，2026）**：在官方完整 108 题全集上，Zen Agent (`HY4`) 达 **`{osw['zen_v2_108']['bin_pct']:.2f}%` Binary (`{osw['zen_v2_108']['passed']}/108`) / `{osw['zen_v2_108']['mean_pct']:.2f}%` Partial**，在双指标上均击败同模型 `StateAct + HY4` (`{osw['sa_v2_108']['bin_pct']:.2f}%` / `{osw['sa_v2_108']['mean_pct']:.2f}%`) 与 `DeepSeek-Harness + HY4` (`6.48%` / `9.26%`)，且二值全通率跨模型超越原论文港大官方实测的 `Claude Opus 4.8` (`20.60%`) 与 `GPT-5.5` (`13.00%`)；高于我们的条目包括港大官方团队后续实测（`official: true`）的 `Claude Opus 5` (`31.43%–44.33%` Binary) 与 `GPT-5.6 Sol` (`27.34%` Binary)、Salesforce 论文报告的 `StateAct + Claude Opus 4.8` (`26.90%`) 以及官网显式标注厂商自报（`Self-reported` PR #495）的 `MiniMax M3.1 Flash` (`26.85%`)。",
        "   - **`OpenComputer`（900 题，2026）**：Zen Agent (`HY4`) 达 **`63.78%` Full Success / `76.61%` Checklist Reward**，全面超越 `Kimi-K2.6` (`58.80%` / `70.70%`) 与所有开源 CUA，在细粒度 Reward 上微超 `Claude Sonnet 4.6` (`76.60%`)，仅次于最强闭源旗舰 `GPT-5.4` (`68.30%` / `88.40%`)。",
        "3. **第三梯队（跨模型超越 GPT-5.4 CUA 与 ACL/ICLR'26 顶会论文，但同模型 HY4 下被 StateAct 反超，2 个）**：",
        f"   - **`OSWorld-Verified`（361 题，`{osw['zen_osw_361']['mean_pct']:.2f}%` Mean / `{osw['zen_osw_361']['bin_pct']:.2f}%` Binary）与 `OSWorld 1.0`（369 题，`74.64%` Mean / `71.82%` Binary）**：跨模型击败 `GPT-5.4` CUA (`75.00%`)、`MiniMax M3.1` (`75.19%`)、ACL'26 `OS-Symphony` (`65.84%`)、ICLR'26 `OSWorld-MCP` (`49.50%`) 与人类基准 (`72.36%`)；**客观短板**是同模型 `StateAct + HY4` 在短中程桌面题上达到了更高的 `81.81%` Mean / `78.67%` Binary（`OSWorld-Verified`）。",
        "4. **第四梯队（原生纯终端 / 纯代码工程 / 静态技能或早期小网页基准 —— 仅作边界与机制诊断，不作主卖点，6 个）**：",
        "   - **`SkillsBench`（87 题，`32.18% → 47.13%`, `Δ=+14.94 pp`）**、**`Terminal-Bench 2.0`（89 题，`43.82%`）**、**`SWE-bench Verified`（500 题，`56.60%`）**、**`SWE-Skills-Bench`（98 题，`66.97% → 63.99%`, `Δ=-2.98 pp`）**、**`MiniWoB++`（128 环境零样本 `66.41%`）**、**`StarShell`（729 题外部文献对照）**：前四项原生就是纯 CLI/代码环境（无隐藏桌面软件状态转换红利），分数受限于 `HY4` 相比 `GPT-5.5 / Claude Opus 4.7` 的纯代码预训练差距，适合界定适用边界或放入附录。",
        "",
        "---",
        "",
    ]

    for s in suites:
        chart_entries = fig_map[s["key"]]
        fig_tag = _format_fig_tag(s["idx"], len(chart_entries))
        lines.extend([
            f"## 表 {s['idx']} & {fig_tag}：{s['title']}",
            "",
            f"- **客观定位**：{s['tier']}",
            f"- **官方题量与分母口径**：{s['denom']}",
            f"- **官方评价指标**：{s['metric_def']}",
            f"- **题库与任务在线预览链接**：{s['sample']['preview_url']}",
            "",
        ])
        for cap, fp in chart_entries:
            lines.append(f"![{cap}](figures/{fp.name})")
            lines.append("")
        lines.extend([
            "| 智能体 / 系统（按表现从低到高自上而下排列） | 类型 | 基座模型 | 官方指标结果 | 结果公开出处（论文标题 / 网页链接 / 官方实测或自报标注） |",
            "| :--- | :---: | :--- | :--- | :--- |",
        ])
        for r in s["rows"]:
            short_t, _, _ = _classify_table_row(r)
            ag = f"**{r['agent']}**" if r.get("is_zen") else r["agent"]
            tp_md = f"**{short_t}**"
            md = f"**{r['model']}**" if (r.get("is_zen") or r["model"].strip().upper() == "HY4") else r["model"]
            sc = f"**{r['score']}**" if r.get("is_zen") else r["score"]
            lines.append(f"| {ag} | {tp_md} | {md} | {sc} | {r['source']} |")
        sp = s["sample"]
        lines.extend([
            "",
            f"**【真实样例任务拆解 — `{sp['sample_id']}`】**",
            f"- **任务输入指令（Instruction）**：`{sp['instruction']}`",
            f"- **初始运行环境与输入资产（Environment & Inputs）**：{sp['environment']}",
            f"- **目标状态 / 标准参考答案（Expected Output / Answer）**：{sp['expected_answer']}",
            f"- **官方评分判定方式（Official Verifier / Grading）**：{sp['grading']}",
            "",
            "---",
            "",
        ])

    full_md = "\n".join(lines)
    _assert_no_forbidden(full_md, "Markdown report")
    return full_md


def build_docx(suites: list[dict[str, Any]], osw: dict[str, Any], fig_map: dict[str, list[tuple[str, Path]]], now_str: str) -> None:
    total_charts = sum(len(v) for v in fig_map.values())
    doc = docx.Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.65)
        sec.bottom_margin = Inches(0.65)
        sec.left_margin = Inches(0.58)
        sec.right_margin = Inches(0.58)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(9.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    def set_cell_bg(cell: Any, hex_color: str) -> None:
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
        cell._tc.get_or_add_tcPr().append(shading)

    def add_h(text: str, level: int = 1) -> Any:
        h = doc.add_heading(level=level)
        h.paragraph_format.space_before = Pt(10 if level == 1 else 8)
        h.paragraph_format.space_after = Pt(4)
        r = h.add_run(text)
        r.font.name = "Times New Roman"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        r.font.size = Pt(13.5 if level == 1 else (11.3 if level == 2 else 10.2))
        r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
        return h

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = tp.add_run("Zen Agent 全量 Benchmark 实验结果、公开 SOTA 溯源与原题样例全景报告")
    tr.bold = True
    tr.font.size = Pt(15.5)
    tr.font.name = "Times New Roman"
    tr._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    tr.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sr = sub.add_run(
        f"生成时间：{now_str}  |  对外统一公布版本：Zen Agent (HY4)  |  全图表统一按表现从低到高自上而下排列（共 14 表 + {total_charts} 图）"
    )
    sr.font.size = Pt(8.8)
    sr.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    leg_tbl = doc.add_table(rows=1, cols=5)
    leg_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    leg_tbl.style = "Table Grid"
    leg_specs = [
        ("■ 智能体：Zen Agent (CLI)", "FEE2E2", RGBColor(0x99, 0x1B, 0x1B)),
        ("■ 智能体：GUI 为主", "DBEAFE", RGBColor(0x1E, 0x40, 0xAF)),
        ("■ 智能体：CLI 为主", "D1FAE5", RGBColor(0x06, 0x5F, 0x46)),
        ("■ 基座模型：HY4", "DDD6FE", RGBColor(0x5B, 0x21, 0xB6)),
        ("■ 基座模型：其他外部模型", "FEF3C7", RGBColor(0x92, 0x40, 0x0E)),
    ]
    for idx_l, (ltxt, lbg, lrgb) in enumerate(leg_specs):
        lc = leg_tbl.rows[0].cells[idx_l]
        lc.width = Inches(1.45)
        set_cell_bg(lc, lbg)
        lp = lc.paragraphs[0]
        lp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        lr = lp.add_run(ltxt)
        lr.bold = True
        lr.font.size = Pt(8.1)
        lr.font.color.rgb = lrgb

    add_h("一、客观梯队定位与 Benchmark 选型总览", level=1)
    bullets = [
        (
            "第一梯队（全场盲测第一 / 跨模型击败公开 SOTA —— 最核心主推王牌基准，4 个）",
            "（1）GCBench / GUI-vs-CLI（440 题，2026）：Zen Agent (HY4) 达 66.14% Full Pass（平均耗时 227.9s），在全部盲测智能体中排名第一，同时跨模型击败原论文最强闭源 GUI 代理 GPT-5.4 (59.10%, 455.8s，快 2.0 倍) 与最强 CLI 技能代理 Codex+GPT-5.5 (48.20%, +17.94 pp)；"
            "（2）SpreadsheetBench Verified（400 题，NeurIPS 2024）：Zen Agent (HY4) 达 72.50% (290/400)，位居通用智能体第一，大幅超越学术通用多轮基线 SheetAgent/GPT-4o (45.50%, +27.00 pp) 及标准 SWE 脚手架 Claude Opus 4.6 (34.80%)；"
            "（3）OfficeBench（300 题）：Zen Agent (HY4) 达 62.67% (188/300)，超越原论文最高 GPT-4o (47.00%, +15.67 pp)；"
            "（4）OfficeWorld（180 题，2025）：Zen Agent (HY4) 达 73.33% (132/180)，大幅领先 AutoGLM-OS-9B (48.10%) 与 UI-TARS-72B (41.50%)。"
        ),
        (
            "第二梯队（2026 高难旗舰：官方完整全集上同模型赢过 StateAct 且跨模型超越原论文闭源旗舰，但低于官网动态更新的 Claude Opus 5 / GPT-5.6 Sol，2 个）",
            f"（1）OSWorld 2.0（108 题，2026）：在官方完整 108 题全集上，Zen Agent (HY4) 达 {osw['zen_v2_108']['bin_pct']:.2f}% Binary (24/108) / {osw['zen_v2_108']['mean_pct']:.2f}% Partial，双指标全面击败同模型 StateAct+HY4 ({osw['sa_v2_108']['bin_pct']:.2f}% / {osw['sa_v2_108']['mean_pct']:.2f}%) 与 DeepSeek-Harness+HY4 (6.48% / 9.26%)，且二值全通率跨模型超越原论文港大官方实测的 Claude Opus 4.8 (20.60%) 与 GPT-5.5 (13.00%)；高于我们的条目中，Claude Opus 5 (31.43%–44.33% Binary) 与 GPT-5.6 Sol (27.34%) 为港大 XLANG 官方团队后续实测（official: true），StateAct+Opus 4.8 (26.90%) 为 Salesforce 论文报告值，MiniMax M3.1 Flash (26.85%) 为官网显式标注的厂商自报（Self-reported PR #495）；"
            "（2）OpenComputer（900 题，2026）：Zen Agent (HY4) 达 63.78% Full Success / 76.61% Checklist Reward，全面超越 Kimi-K2.6 (58.80% / 70.70%)，细粒度 Reward 微超 Claude Sonnet 4.6 (76.60%)，仅次于 GPT-5.4 (68.30% / 88.40%)。"
        ),
        (
            "第三梯队（跨模型超越 GPT-5.4 CUA 与 ACL/ICLR'26 论文，但同模型 HY4 下被 StateAct 反超，2 个）",
            f"OSWorld-Verified（361 题，{osw['zen_osw_361']['mean_pct']:.2f}% Mean / {osw['zen_osw_361']['bin_pct']:.2f}% Binary）与 OSWorld 1.0（369 题，74.64% Mean / 71.82% Binary，超人类 72.36%）：跨模型超越 GPT-5.4 CUA (75.00%)、MiniMax M3.1 (75.19%)、ACL'26 OS-Symphony (65.84%) 与 ICLR'26 OSWorld-MCP (49.50%)，但同模型 StateAct+HY4 在此类短中程桌面任务上更高（361 题 81.81% Mean / 78.67% Binary），适合作为辅助佐证而非单独头号卖点。"
        ),
        (
            "第四梯队（原生纯终端 / 代码仓库 / 静态技能 / 早期微交互基准 —— 仅作边界与机制诊断，6 个）",
            "Terminal-Bench 2.0（89 题，43.82%）、SWE-bench Verified（500 题，56.60%）、SkillsBench（87 题，32.18%→47.13%, Δ=+14.94 pp）、SWE-Skills-Bench（98 题，66.97%→63.99%, Δ=-2.98 pp）、MiniWoB++（128 题零样本 66.41%）、StarShell（729 题外部文献对照）：原生即纯符号 CLI/代码环境，无跨软件隐藏状态摩擦，得分主要受底层模型自身编码能力上限决定，建议仅用于讨论边界或放入附录。"
        ),
    ]
    for b_head, b_body in bullets:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3.5)
        r1 = p.add_run(f"• {b_head}：")
        r1.bold = True
        r1.font.size = Pt(9.1)
        r2 = p.add_run(b_body)
        r2.font.size = Pt(9.0)

    add_h(f"二、各 Benchmark 逐指标五色对比柱状图、极简详表、公开结果溯源与真实原题拆解（共 14 表 + {total_charts} 图，均按表现从低到高自上而下排列）", level=1)

    col_headers = [
        "智能体 / 系统（表现越低越靠上，越高越靠后）",
        "类型",
        "基座模型",
        "评测指标结果",
        "公开出处（论文标题 / 官方网页链接 / 官方实测或自报说明）",
    ]
    col_widths = [Inches(1.74), Inches(0.64), Inches(1.06), Inches(1.40), Inches(2.46)]

    cat_cell_style = {
        "zen": ("FEE2E2", RGBColor(0x99, 0x1B, 0x1B), True),
        "gui": ("DBEAFE", RGBColor(0x1E, 0x40, 0xAF), False),
        "cli": ("D1FAE5", RGBColor(0x06, 0x5F, 0x46), False),
        "other": ("F1F5F9", RGBColor(0x47, 0x55, 0x69), False),
    }
    mod_cell_style = {
        "hy4": ("DDD6FE", RGBColor(0x5B, 0x21, 0xB6), True),
        "other": ("FEF3C7", RGBColor(0x92, 0x40, 0x0E), False),
        "ref": ("F1F5F9", RGBColor(0x47, 0x55, 0x69), False),
    }

    for s in suites:
        chart_entries = fig_map[s["key"]]
        fig_tag = _format_fig_tag(s["idx"], len(chart_entries))
        add_h(f"表 {s['idx']} & {fig_tag}：{s['title']}", level=2)

        for meta_k, meta_v in [
            ("客观定位", s["tier"]),
            ("官方题量与分母", s["denom"]),
            ("官方主评价指标", s["metric_def"]),
            ("题库在线预览链接", s["sample"]["preview_url"]),
        ]:
            mp = doc.add_paragraph()
            mp.paragraph_format.space_after = Pt(1.5)
            mk = mp.add_run(f"▪ {meta_k}：")
            mk.bold = True
            mk.font.size = Pt(8.8)
            mv = mp.add_run(meta_v)
            mv.font.size = Pt(8.8)
            if meta_k == "题库在线预览链接":
                mv.font.color.rgb = RGBColor(0x1D, 0x4E, 0xD8)

        for cap, fig_p in chart_entries:
            pic_p = doc.add_paragraph()
            pic_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pic_p.paragraph_format.space_before = Pt(3)
            pic_p.paragraph_format.space_after = Pt(2)
            pic_p.add_run().add_picture(str(fig_p), width=Inches(7.15))

        tbl = doc.add_table(rows=1, cols=5)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        for idx_c, htxt in enumerate(col_headers):
            cell = tbl.rows[0].cells[idx_c]
            cell.width = col_widths[idx_c]
            set_cell_bg(cell, "1E293B")
            if idx_c == 1:
                cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            hr = cell.paragraphs[0].add_run(htxt)
            hr.bold = True
            hr.font.size = Pt(8.1)
            hr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

        for r in s["rows"]:
            rcells = tbl.add_row().cells
            short_type, ag_cat, m_grp = _classify_table_row(r)
            vals = [r["agent"], short_type, r["model"], r["score"], r["source"]]
            ag_bg, ag_rgb, ag_bold = cat_cell_style[ag_cat]
            md_bg, md_rgb, md_bold = mod_cell_style[m_grp]

            for idx_c, v in enumerate(vals):
                rcells[idx_c].width = col_widths[idx_c]
                p_cell = rcells[idx_c].paragraphs[0]
                if idx_c == 1:
                    p_cell.alignment = WD_ALIGN_PARAGRAPH.CENTER
                pr = p_cell.add_run(v)
                pr.font.size = Pt(8.0)

                if idx_c in (0, 1):
                    set_cell_bg(rcells[idx_c], ag_bg)
                    pr.font.color.rgb = ag_rgb
                    pr.bold = True if (idx_c == 1 or ag_bold or m_grp == "hy4") else False
                elif idx_c == 2:
                    set_cell_bg(rcells[idx_c], md_bg)
                    pr.font.color.rgb = md_rgb
                    pr.bold = True if (md_bold or ag_cat == "zen") else False
                elif idx_c == 3:
                    if ag_cat == "zen":
                        set_cell_bg(rcells[idx_c], "FEE2E2")
                        pr.font.color.rgb = RGBColor(0x99, 0x1B, 0x1B)
                        pr.bold = True
                    elif m_grp == "hy4":
                        set_cell_bg(rcells[idx_c], "F5F3FF")
                        pr.font.color.rgb = RGBColor(0x4C, 0x1D, 0x95)
                        pr.bold = True
                    else:
                        set_cell_bg(rcells[idx_c], "FFFFFF")
                        pr.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
                else:
                    set_cell_bg(rcells[idx_c], "FFF5F5" if ag_cat == "zen" else "FFFFFF")
                    pr.font.color.rgb = RGBColor(0x7F, 0x1D, 0x1D) if ag_cat == "zen" else RGBColor(0x33, 0x41, 0x55)

        sp = s["sample"]
        box = doc.add_table(rows=1, cols=1)
        box.alignment = WD_TABLE_ALIGNMENT.CENTER
        box.style = "Table Grid"
        bcell = box.rows[0].cells[0]
        set_cell_bg(bcell, "F8FAFC")
        bp0 = bcell.paragraphs[0]
        bp0.paragraph_format.space_after = Pt(2)
        bh = bp0.add_run(f"【真实样例原题拆解】{sp['sample_id']}")
        bh.bold = True
        bh.font.size = Pt(8.6)
        bh.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

        for k_lbl, v_txt in [
            ("1. 任务输入指令 (Input Instruction)", sp["instruction"]),
            ("2. 初始环境与输入资产 (Environment & Initial State)", sp["environment"]),
            ("3. 目标状态 / 标准答案 (Expected Output / Reference Answer)", sp["expected_answer"]),
            ("4. 官方评分判定方式 (Official Verifier / Grading Method)", sp["grading"]),
        ]:
            lp = bcell.add_paragraph()
            lp.paragraph_format.space_after = Pt(1.5)
            rk = lp.add_run(f"• {k_lbl}：")
            rk.bold = True
            rk.font.size = Pt(8.2)
            rv = lp.add_run(v_txt)
            rv.font.size = Pt(8.2)

        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)

    all_docx_chunks: list[str] = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                all_docx_chunks.append(c.text)
    _assert_no_forbidden("\n".join(all_docx_chunks), "DOCX report")

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))


def main() -> int:
    now_bjt = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M CST")
    suites, osw = build_all_14_benchmarks()
    fig_map = generate_per_benchmark_charts(suites, osw)
    md_text = render_markdown(suites, osw, fig_map, now_str=now_bjt)
    OUT_MD.write_text(md_text, encoding="utf-8")
    build_docx(suites, osw, fig_map, now_str=now_bjt)
    total_charts = sum(len(v) for v in fig_map.values())
    print(f"[OK] Built User Benchmark Report with {total_charts} Ascending-Sorted Per-Metric Charts across {len(suites)} Benchmarks:")
    print(f"  DOCX: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")
    print(f"  MD:   {OUT_MD} ({OUT_MD.stat().st_size:,} bytes)")
    for k, lst in fig_map.items():
        for cap, fp in lst:
            print(f"  CHART [{k}]: {fp.name} ({cap})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
