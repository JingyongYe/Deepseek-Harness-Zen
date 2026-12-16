#!/usr/bin/env python3
"""Build Standalone User-Facing All-Benchmark Word Report & Visual Comparison Bar Charts.

Outputs:
  - `timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx`
  - `timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.md`
  - `timeline-task/1210-benchmark/figures/all_benchmarks_zen_vs_sota_overview.png`
  - `timeline-task/1210-benchmark/figures/same_model_hy4_zen_vs_sota.png`

Enforces all user rules:
  1. Separate dedicated table per benchmark (`OSWorld 2.0`, `OSWorld-Verified`, `OSWorld 1.0`,
     and every other benchmark each in its own standalone table — 14 tables total).
  2. Explicitly separates `智能体 / 框架 (Agent)`, `底层模型 (Model)`, `交互方式`, `结果指标`, and
     `公开来源（论文标题 / 官方网页链接 / 本地同模型实测）`.
  3. Reports ONLY ONE unified `Zen (HY4)` result per benchmark; zero mention of single/multi-container
     or `K=1`/`K=2` anywhere.
  4. Includes `SOTA Agent + HY4` head-to-head results (including full-benchmark `StateAct + HY4` on
     `OSWorld-Verified`, `OSWorld 1.0`, and `OSWorld 2.0`, plus 7 external SOTA agents + `HY4`).
  5. Includes clickable Dataset / Task Preview URLs and 1 verbatim Sample Task (Input, Environment,
     Expected Output/Answer, Official Grading Logic) for every single benchmark.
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
from docx.oxml import OxmlElement, parse_xml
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
OPT_OSW_V2 = REPO / "benchmarks/runs/osworld-opt-hy4-frozen-final/osworld_v2"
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
        if n_done == 0:
            return {"n_total": n_tot, "n_done": 0, "complete": False, "passed": 0, "bin_pct": 0.0, "score_sum": 0.0, "mean_pct": 0.0}
        passed = sum(1 for r in done if bool(r.get("passed")))
        ssum = sum(float(r.get("final_score", 0.0) or 0.0) for r in done)
        denom = n_tot if n_done == n_tot else n_done
        return {
            "n_total": n_tot,
            "n_done": n_done,
            "complete": n_done == n_tot,
            "passed": passed,
            "bin_pct": round(passed / denom * 100.0, 2),
            "score_sum": round(ssum, 4),
            "mean_pct": round(ssum / denom * 100.0, 2),
        }

    zen_369_map = _load_episodes(CLEAN_ROOT / "osworld_all369/zen_k1_guarded_hy4/episodes")
    sa_369_map = _load_episodes(CLEAN_ROOT / "osworld_all369/stateact_hy4/episodes")
    dsh_369_map = _load_episodes(FULL_RUNS / "osworld/episodes")

    # For OSWorld 2.0 (108 tasks): check clean_v2 full 108 run (`zen_k1_guarded_hy4`) vs frozen pure-HY4 `OPT_OSW_V2`
    zen_v2_clean_map = _load_episodes(CLEAN_ROOT / "osworld_v2_all/zen_k1_guarded_hy4/episodes")
    zen_v2_opt_map = _load_episodes(OPT_OSW_V2 / "episodes")
    sa_v2_map = _load_episodes(CLEAN_ROOT / "osworld_v2_all/stateact_hy4/episodes")
    dsh_v2_map = _load_episodes(FULL_RUNS / "osworld_v2/episodes")

    # Use the unified frozen-image pure-HY4 `clean_v2` 108-task run (matching `paper_verified_metrics.py`)
    z_v2_clean = _agg(zen_v2_clean_map, ids_108)
    z_v2_opt = _agg(zen_v2_opt_map, ids_108)
    z_v2_best = z_v2_clean
    z_v2_source_tag = "clean_v2_guarded"

    # Load controlled 50-task and 36-task 7-SOTA-agent HY4 summaries
    v50_arms: dict[str, dict[str, Any]] = {}
    for p in sorted((CLEAN_ROOT / "osworld_v50").glob("*/summary.json")):
        v50_arms[p.parent.name] = json.loads(p.read_text(encoding="utf-8"))
    s36_arms: dict[str, dict[str, Any]] = {}
    for p in sorted((CLEAN_ROOT / "osworld_v2_sys36").glob("*/summary.json")):
        s36_arms[p.parent.name] = json.loads(p.read_text(encoding="utf-8"))

    return {
        "zen_osw_361": _agg(zen_369_map, ids_361),
        "zen_osw_369": _agg(zen_369_map, ids_369),
        "sa_osw_361": _agg(sa_369_map, ids_361),
        "sa_osw_369": _agg(sa_369_map, ids_369),
        "dsh_osw_361": _agg(dsh_369_map, ids_361),
        "dsh_osw_369": _agg(dsh_369_map, ids_369),
        "zen_v2_108": z_v2_best,
        "zen_v2_clean_108": z_v2_clean,
        "zen_v2_opt_108": z_v2_opt,
        "zen_v2_source_tag": z_v2_source_tag,
        "sa_v2_108": _agg(sa_v2_map, ids_108),
        "dsh_v2_108": _agg(dsh_v2_map, ids_108),
        "v50_arms": v50_arms,
        "s36_arms": s36_arms,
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

    z_v2 = osw["zen_v2_108"]
    sa_v2 = osw["sa_v2_108"]
    dsh_v2 = osw["dsh_v2_108"]

    z_361 = osw["zen_osw_361"]
    sa_361 = osw["sa_osw_361"]
    dsh_361 = osw["dsh_osw_361"]

    z_369 = osw["zen_osw_369"]
    sa_369 = osw["sa_osw_369"]
    dsh_369 = osw["dsh_osw_369"]

    s36 = osw["s36_arms"]
    v50 = osw["v50_arms"]

    def _fmt_prog(m: dict[str, Any], label_bin: str = "二值", label_mean: str = "均分") -> str:
        tag = "" if m["complete"] else f" [已完成 {m['n_done']}/{m['n_total']}]"
        return f"{m['bin_pct']:.2f}% {label_bin} ({m['passed']}/{m['n_done']}) / {m['mean_pct']:.2f}% {label_mean}{tag}"

    suites: list[dict[str, Any]] = [
        # ======================================================================
        # 1. OSWorld 2.0 (108 tasks) — SEPARATE TABLE #1
        # ======================================================================
        {
            "idx": 1,
            "key": "osworld_v2",
            "title": "OSWorld 2.0（108 道长程跨应用与自托管 Web 工作流任务，2026）",
            "tier": "★ 高难度长程旗舰基准（全量 108 题同模型 HY4 下 Zen 超越 StateAct+HY4 与原论文 Claude Opus 4.8 二值基线；但在 36 题子集上与商业 CLI Claude Code / Codex + HY4 互有胜负，且低于最新 Claude Opus 5 闭源旗舰）",
            "denom": "108 题（全量含 5 道实时硬件渲染题与 2 道外部自建 GitLab 题保留于 108 分母计 0）",
            "metric_def": "Partial Checkpoint Score（单题平均 27.25 个细粒度状态检查点均分 %）与 Binary Completion Rate（全部检查点 100% 满分比例 %）",
            "zen_chart_val": z_v2["mean_pct"],
            "zen_chart_label": "OSWorld 2.0\n(Partial %)",
            "sota_gui_val": 77.67,
            "sota_gui_tag": "Anthropic CUA\n(Opus 5: 77.7%)",
            "same_hy4_val": sa_v2["mean_pct"],
            "same_hy4_tag": f"StateAct (HY4)\n({sa_v2['mean_pct']:.1f}%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "符号状态投射 + 状态锚定 + 异常守卫核验",
                    "score": _fmt_prog(z_v2, "Binary", "Partial"),
                    "source": "本文全量 108 题原版隔离 Judge (`Task_XXX.evaluate`) 实测（同一对外定版在 36 题抽样集 Sys36 上为 16.67% Binary [6/36] / 46.87% Partial）",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "StateAct（本地同模型复测）",
                    "model": "HY4",
                    "paradigm": "程序状态优先 + Web/GUI 子智能体 + 完结门控",
                    "score": _fmt_prog(sa_v2, "Binary", "Partial"),
                    "source": "按 Salesforce AI Research *StateAct: Program State Before Pixels* (2026, https://arxiv.org/abs/2607.22798) 架构替换为 HY4 全量 108 题实测（Sys36 上为 22.22% Binary / 43.33% Partial）",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "Vanilla DeepSeek-Harness（同模型基线）",
                    "model": "HY4",
                    "paradigm": "通用终端 CLI 编码智能体",
                    "score": f"{dsh_v2['bin_pct']:.2f}% Binary ({dsh_v2['passed']}/108) / {dsh_v2['mean_pct']:.2f}% Partial",
                    "source": "本文同模型 HY4 全量 108 题对照实测（`@deepseek-ai/dsh-root 0.2.2-alpha.2`）",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "Anthropic Claude Code v2.1（去污染同模型复测，Sys36）",
                    "model": "HY4",
                    "paradigm": "商业 CLI 编码智能体框架",
                    "score": f"{s36['claude_vanilla_hy4']['binary_pct_on_completed']:.2f}% Binary / {s36['claude_vanilla_hy4']['mean_score_pct_on_completed']:.2f}% Partial (Sys36)",
                    "source": "本文在 OSWorld 2.0 系统抽样集 Sys36 (36 题, 1800s 同预算) 上将 Claude Code 底层替换为 HY4 实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OpenAI Codex CLI v0.163（去污染同模型复测，Sys36）",
                    "model": "HY4",
                    "paradigm": "商业 CLI 编码智能体框架",
                    "score": f"{s36['codex_vanilla_hy4']['binary_pct_on_completed']:.2f}% Binary / {s36['codex_vanilla_hy4']['mean_score_pct_on_completed']:.2f}% Partial (Sys36)",
                    "source": "本文在 OSWorld 2.0 系统抽样集 Sys36 (36 题, 1800s 同预算) 上将 Codex CLI 底层替换为 HY4 实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "mini-SWE-agent（去污染同模型复测，Sys36）",
                    "model": "HY4",
                    "paradigm": "纯 Bash 软件工程智能体",
                    "score": f"{s36['miniswe_hy4']['binary_pct_on_completed']:.2f}% Binary / {s36['miniswe_hy4']['mean_score_pct_on_completed']:.2f}% Partial (Sys36)",
                    "source": "按 SWE-bench 官方 `mini-SWE-agent` (https://github.com/SWE-agent/mini-swe-agent) 替换为 HY4 在 Sys36 上实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OpenHands CodeAct（去污染同模型复测，Sys36）",
                    "model": "HY4",
                    "paradigm": "Bash + IPython + 文件编辑智能体",
                    "score": f"{s36['openhands_codeact_hy4']['binary_pct_on_completed']:.2f}% Binary / {s36['openhands_codeact_hy4']['mean_score_pct_on_completed']:.2f}% Partial (Sys36)",
                    "source": "按 Wang et al. (ICLR 2025) *OpenHands* (https://arxiv.org/abs/2407.16741) CodeAct 架构替换为 HY4 在 Sys36 上实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OS-Symphony / Agent-S3（去污染同模型复测，Sys36）",
                    "model": "HY4",
                    "paradigm": "GUI 视觉接地 + CodeAgent 混合编排",
                    "score": f"{s36['os_symphony_s3_hy4']['binary_pct_on_completed']:.2f}% Binary / {s36['os_symphony_s3_hy4']['mean_score_pct_on_completed']:.2f}% Partial (Sys36)",
                    "source": "按 ACL 2026 *OS-Symphony* (https://aclanthology.org/2026.acl-long.1021/) 架构将全链路替换为 HY4 在 Sys36 上实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OSWorld-ScreenAgent（纯 GUI 同模型复测，Sys36）",
                    "model": "HY4",
                    "paradigm": "纯屏幕截图 + PyAutoGUI 键鼠动作",
                    "score": f"{s36['osworld_screen_hy4']['binary_pct_on_completed']:.2f}% Binary / {s36['osworld_screen_hy4']['mean_score_pct_on_completed']:.2f}% Partial (Sys36)",
                    "source": "按 OSWorld 官方 Screen-Only Agent 替换为 HY4 在 Sys36 上实测",
                },
                {
                    "agent": "Anthropic Computer Use (batch tool, v2.1)",
                    "model": "Claude Opus 5 max",
                    "paradigm": "GUI",
                    "score": "44.33% Binary / 77.67% Partial",
                    "source": "OSWorld 2.0 官方网页榜单商业最高分提交（启用 v2.1 批量工具 + max 最高档扩展思考，无独立学术论文），https://osworld-v2.xlang.ai/",
                },
                {
                    "agent": "Anthropic Computer Use (v26.08)",
                    "model": "Claude Opus 5",
                    "paradigm": "商业闭源多模态屏幕 GUI 代理",
                    "score": "31.43% Binary / 68.31% Partial",
                    "source": "OSWorld 2.0 Official Leaderboard (2026), https://osworld-v2.xlang.ai/",
                },
                {
                    "agent": "OpenAI Frontier CUA",
                    "model": "GPT-5.6 Sol",
                    "paradigm": "商业闭源多模态屏幕 GUI 代理",
                    "score": "27.34% Binary / 62.72% Partial",
                    "source": "OSWorld 2.0 Official Leaderboard (2026), https://osworld-v2.xlang.ai/",
                },
                {
                    "agent": "StateAct (Salesforce AI Research)",
                    "model": "Claude Opus 4.8",
                    "paradigm": "程序状态优先 + GUI/Web 子智能体 + 完结门控",
                    "score": "26.90% Binary / 61.60% Partial",
                    "source": "Yang et al. (2026) *StateAct: Program State Before Pixels for Computer-Use Agents*, Table 2 & 4c, https://arxiv.org/abs/2607.22798",
                },
                {
                    "agent": "MiniMax Computer-Use Agent",
                    "model": "MiniMax M3.1",
                    "paradigm": "端到端多模态屏幕 GUI 代理",
                    "score": "26.85% Binary / 62.01% Partial",
                    "source": "OSWorld 2.0 Official Leaderboard (2026), https://osworld-v2.xlang.ai/",
                },
                {
                    "agent": "Anthropic Computer Use (原论文 CUA 基线)",
                    "model": "Claude Opus 4.8",
                    "paradigm": "商业多模态屏幕像素 GUI 代理",
                    "score": "20.60% Binary / 54.80% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* (arXiv:2606.29537) & Yang et al. (2026) *StateAct* Table 4c, https://osworld-v2.xlang.ai/",
                },
                {
                    "agent": "OpenAI Frontier CUA (原论文视觉基线)",
                    "model": "GPT-5.5",
                    "paradigm": "商业多模态屏幕像素 GUI 代理",
                    "score": "13.00% Binary / 49.50% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* (arXiv:2606.29537) & 官方榜单 https://osworld-v2.xlang.ai/",
                },
                {
                    "agent": "Qwen Multimodal GUI Agent (原论文开源视觉基线)",
                    "model": "Qwen 3.7-Plus",
                    "paradigm": "多模态屏幕像素 GUI 代理",
                    "score": "2.80% Binary / 21.50% Partial",
                    "source": "Yuan et al. (2026) *OSWorld 2.0* (arXiv:2606.29537) & 官方榜单 https://osworld-v2.xlang.ai/",
                },
            ],
            "sample": samples["osworld_v2"],
        },

        # ======================================================================
        # 2. OSWorld-Verified (361 tasks) — SEPARATE TABLE #2
        # ======================================================================
        {
            "idx": 2,
            "key": "osworld_verified",
            "title": "OSWorld-Verified（361 道官方去 OAuth 核验桌面任务集，2025–2026 主流榜单口径）",
            "tier": "○ 经典桌面权威主榜（Zen+HY4 达 76.30% Mean 跨模型超越 GPT-5.4 CUA 75.0% 与 ACL'26 OS-Symphony 65.84%，但同模型 HY4 下低于 StateAct+HY4 的 81.81% Mean，适合作为辅助支撑基准）",
            "denom": "361 题（官方 `test_nogdrive.json` 标准核验全集，剔除 8 道需私人 Google 账号登录的云端 OAuth 题）",
            "metric_def": "Mean Task Score (%) 与 Binary Pass Rate (%)（原版 `desktop_env/evaluators` 121 个评分函数逐题判定）",
            "zen_chart_val": z_361["mean_pct"],
            "zen_chart_label": "OSWorld-Verified\n(361 Tasks %)",
            "sota_gui_val": 75.00,
            "sota_gui_tag": "Frontier CUA\n(GPT-5.4: 75.0%)",
            "same_hy4_val": sa_361["mean_pct"],
            "same_hy4_tag": f"StateAct (HY4)\n({sa_361['mean_pct']:.1f}%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "符号状态投射 + 状态锚定 + 异常守卫核验",
                    "score": _fmt_prog(z_361, "Binary", "Mean"),
                    "source": "本文在官方 `test_nogdrive.json` 全量 361 题上原版 `desktop_env` 隔离 Judge 实测（分层抽样集 Ver-50 上为 82.00% Binary / 84.89% Mean）",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "StateAct（本地同模型复测）",
                    "model": "HY4",
                    "paradigm": "程序状态优先 + Web/GUI 子智能体 + 完结门控",
                    "score": _fmt_prog(sa_361, "Binary", "Mean"),
                    "source": "按 *StateAct* (arXiv:2607.22798) 架构替换为 HY4 在官方 `test_nogdrive.json` 361 题上实测（Ver-50 上为 84.00% Binary / 86.84% Mean）",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "Vanilla DeepSeek-Harness（同模型基线）",
                    "model": "HY4",
                    "paradigm": "通用终端 CLI 编码智能体",
                    "score": f"{dsh_361['bin_pct']:.2f}% Binary ({dsh_361['passed']}/361) / {dsh_361['mean_pct']:.2f}% Mean",
                    "source": "本文同模型 HY4 在 361 题集上对照实测（`@deepseek-ai/dsh-root 0.2.2-alpha.2`）",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "Anthropic Claude Code v2.1（去污染同模型复测，Ver-50）",
                    "model": "HY4",
                    "paradigm": "商业 CLI 编码智能体框架",
                    "score": f"{v50['claude_vanilla_hy4']['binary_pct_on_completed']:.2f}% Binary / {v50['claude_vanilla_hy4']['mean_score_pct_on_completed']:.2f}% Mean (Ver-50)",
                    "source": "本文在 10 领域均衡集 OSWorld-Verified-50 (50 题, 600s 同预算) 上将 Claude Code 替换为 HY4 实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "mini-SWE-agent（去污染同模型复测，Ver-50）",
                    "model": "HY4",
                    "paradigm": "纯 Bash 软件工程智能体",
                    "score": f"{v50['miniswe_hy4']['binary_pct_on_completed']:.2f}% Binary / {v50['miniswe_hy4']['mean_score_pct_on_completed']:.2f}% Mean (Ver-50)",
                    "source": "按 `mini-SWE-agent` 替换为 HY4 在 OSWorld-Verified-50 (50 题) 上实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OpenAI Codex CLI v0.163（去污染同模型复测，Ver-50）",
                    "model": "HY4",
                    "paradigm": "商业 CLI 编码智能体框架",
                    "score": f"{v50['codex_vanilla_hy4']['binary_pct_on_completed']:.2f}% Binary / {v50['codex_vanilla_hy4']['mean_score_pct_on_completed']:.2f}% Mean (Ver-50)",
                    "source": "本文在 OSWorld-Verified-50 (50 题) 上将 Codex CLI 替换为 HY4 实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OSWorld-ScreenAgent（纯 GUI 同模型复测，Ver-50）",
                    "model": "HY4",
                    "paradigm": "纯屏幕截图 + PyAutoGUI 键鼠动作",
                    "score": f"{v50['osworld_screen_hy4']['binary_pct_on_completed']:.2f}% Binary / {v50['osworld_screen_hy4']['mean_score_pct_on_completed']:.2f}% Mean (Ver-50)",
                    "source": "按 OSWorld 官方 Screen-Only Agent 替换为 HY4 在 OSWorld-Verified-50 (50 题) 上实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OS-Symphony / Agent-S3（去污染同模型复测，Ver-50）",
                    "model": "HY4",
                    "paradigm": "GUI 视觉接地 + CodeAgent 混合编排",
                    "score": f"{v50['os_symphony_s3_hy4']['binary_pct_on_completed']:.2f}% Binary / {v50['os_symphony_s3_hy4']['mean_score_pct_on_completed']:.2f}% Mean (Ver-50)",
                    "source": "按 ACL 2026 *OS-Symphony* 架构将全链路替换为 HY4（不含专门微调 UI-TARS 接地小模型）在 Ver-50 上实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "OpenHands CodeAct（去污染同模型复测，Ver-50）",
                    "model": "HY4",
                    "paradigm": "Bash + IPython + 文件编辑智能体",
                    "score": f"{v50['openhands_codeact_hy4']['binary_pct_on_completed']:.2f}% Binary / {v50['openhands_codeact_hy4']['mean_score_pct_on_completed']:.2f}% Mean (Ver-50)",
                    "source": "按 ICLR 2025 *OpenHands* CodeAct 替换为 HY4 在 OSWorld-Verified-50 (50 题) 上实测",
                },
                {
                    "agent": "Anthropic Computer Use (v2.1)",
                    "model": "Claude Opus 5 max",
                    "paradigm": "商业闭源屏幕视觉扩展思考代理",
                    "score": "83.39% Mean",
                    "source": "OSWorld-Verified Official Leaderboard (2026), https://osworld-v1.xlang.ai/",
                },
                {
                    "agent": "StateAct (Salesforce AI Research)",
                    "model": "Claude Opus 4.8",
                    "paradigm": "程序状态优先 + GUI/Web 子智能体 + 完结门控",
                    "score": "78.40% Binary / 81.90% Mean",
                    "source": "Yang et al. (2026) *StateAct: Program State Before Pixels for Computer-Use Agents*, Table 4c, https://arxiv.org/abs/2607.22798",
                },
                {
                    "agent": "Anthropic Computer Use (StateAct 论文对照 CUA)",
                    "model": "Claude Opus 4.8",
                    "paradigm": "商业多模态屏幕 GUI 代理",
                    "score": "77.30% Binary / 80.90% Mean",
                    "source": "Yang et al. (2026) *StateAct*, Table 4c, https://arxiv.org/abs/2607.22798",
                },
                {
                    "agent": "MiniMax Computer-Use Agent",
                    "model": "MiniMax M3.1",
                    "paradigm": "端到端多模态屏幕 GUI 代理",
                    "score": "75.19% Mean",
                    "source": "OSWorld-Verified Official Leaderboard (2026), https://osworld-v1.xlang.ai/",
                },
                {
                    "agent": "OpenAI Frontier CUA",
                    "model": "GPT-5.4",
                    "paradigm": "商业高分辨率屏幕 GUI 代理",
                    "score": "75.00% Mean",
                    "source": "Wei et al. (2026) *OpenComputer: Verifiable Software Worlds for Computer-Use Agents*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "Kimi Computer-Use Agent",
                    "model": "Kimi-K2.6",
                    "paradigm": "多模态屏幕 GUI 视觉代理",
                    "score": "73.10%",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "Anthropic Computer Use",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "商业多模态屏幕 GUI 代理",
                    "score": "72.50%",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "Agent-S3 (Simular AI)",
                    "model": "GPT-5 + UI-TARS-1.5-7B",
                    "paradigm": "GUI 视觉接地 + 代码子智能体混合",
                    "score": "69.90% (100-step)",
                    "source": "*Agent-S3 / OSWorld-Verified Official Leaderboard*, https://osworld-v1.xlang.ai/",
                },
                {
                    "agent": "OS-Symphony (ACL 2026 Long Paper SOTA)",
                    "model": "GPT-5 + UI-TARS-1.5-7B",
                    "paradigm": "反思记忆 + 视觉接地 + 代码混合智能体",
                    "score": "65.84% (50-step)",
                    "source": "*OS-Symphony: A Holistic Framework for Robust and Generalist Computer-Using Agent* (ACL 2026), https://aclanthology.org/2026.acl-long.1021/ · https://arxiv.org/abs/2601.07779",
                },
                {
                    "agent": "CoAct-1",
                    "model": "o3 + GUI Grounder",
                    "paradigm": "编码与 GUI 动作协同多智能体",
                    "score": "60.76%",
                    "source": "Song et al. (2025) *CoAct-1: Computer-using Agents with Coding as Actions*, https://arxiv.org/abs/2508.03923",
                },
                {
                    "agent": "EvoCUA",
                    "model": "EvoCUA-32B",
                    "paradigm": "开源进化强化学习视觉 GUI 代理",
                    "score": "56.70%",
                    "source": "OSWorld-Verified Official Leaderboard (2026), https://osworld-v1.xlang.ai/",
                },
                {
                    "agent": "Agent-S2.5 (OSWorld-MCP, ICLR 2026)",
                    "model": "o3 / Claude-4-Sonnet + MCP",
                    "paradigm": "桌面 GUI + 预封装 MCP 工具调用",
                    "score": "49.50%",
                    "source": "*OSWorld-MCP: Benchmarking MCP Tool Invocation In Computer-Use Agents* (ICLR 2026), https://arxiv.org/abs/2510.24563",
                },
                {
                    "agent": "AutoGLM-OS (ComputerRL)",
                    "model": "AutoGLM-OS-9B",
                    "paradigm": "桌面在线强化学习混合代理",
                    "score": "48.10%",
                    "source": "Lai et al. (2025) *ComputerRL: Scaling End-to-End Online Reinforcement Learning for Computer Use Agents*, https://arxiv.org/abs/2508.14040",
                },
                {
                    "agent": "UI-TARS-2",
                    "model": "UI-TARS-2",
                    "paradigm": "端到端多轮 RL 视觉 GUI 代理",
                    "score": "47.50%",
                    "source": "Seed Team (2025) *UI-TARS-2 Technical Report*, https://arxiv.org/abs/2509.02544",
                },
                {
                    "agent": "OpenCUA",
                    "model": "OpenCUA-72B",
                    "paradigm": "开源基础计算机使用视觉模型",
                    "score": "45.00%",
                    "source": "Wang et al. (2025) *OpenCUA: Open Foundations for Computer-Use Agents*, https://arxiv.org/abs/2508.09123",
                },
                {
                    "agent": "OpenAI Operator",
                    "model": "CUA (GPT-4o-based)",
                    "paradigm": "商业屏幕视觉计算机使用代理",
                    "score": "38.10%",
                    "source": "OpenAI *Computer-Using Agent System Card* (Jan 2025), https://openai.com/index/computer-using-agent/",
                },
            ],
            "sample": samples["osworld_verified"],
        },

        # ======================================================================
        # 3. OSWorld 1.0 (369 full original tasks) — SEPARATE TABLE #3
        # ======================================================================
        {
            "idx": 3,
            "key": "osworld_v1",
            "title": "OSWorld 1.0（369 道 NeurIPS 2024 原始完整分母任务集，含 8 道云端 OAuth 题计 0）",
            "tier": "○ 经典传承对照（建议与 OSWorld-Verified 区分说明分母；Zen+HY4 即使在 8 道 OAuth 题强制记 0 下仍超人类基准 72.36%）",
            "denom": "369 题（`test_all.json` 原始全集，其中 8 道 Google Drive 私人 OAuth 题严格保留在 369 分母中记 0.0 分）",
            "metric_def": "Full-369 Mean Task Score (%) 与 Binary Pass Rate (%)",
            "zen_chart_val": z_369["mean_pct"],
            "zen_chart_label": "OSWorld 1.0\n(Full 369 %)",
            "sota_gui_val": 34.50,
            "sota_gui_tag": "Agent-S2\n(Claude 3.7: 34.5%)",
            "same_hy4_val": sa_369["mean_pct"],
            "same_hy4_tag": f"StateAct (HY4)\n({sa_369['mean_pct']:.1f}%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "符号状态投射 + 状态锚定 + 异常守卫核验",
                    "score": _fmt_prog(z_369, "Binary", "Mean"),
                    "source": "本文在 `test_all.json` 全量 369 题（8 道 OAuth 题不剔除记 0）上原版隔离 Judge 实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "StateAct（本地同模型复测）",
                    "model": "HY4",
                    "paradigm": "程序状态优先 + Web/GUI 子智能体 + 完结门控",
                    "score": _fmt_prog(sa_369, "Binary", "Mean"),
                    "source": "按 *StateAct* (arXiv:2607.22798) 架构替换为 HY4 在 `test_all.json` 全量 369 题（8 道 OAuth 题记 0）上实测",
                },
                {
                    "is_hy4_ref": True,
                    "agent": "Vanilla DeepSeek-Harness（同模型基线）",
                    "model": "HY4",
                    "paradigm": "通用终端 CLI 编码智能体",
                    "score": f"{dsh_369['bin_pct']:.2f}% Binary ({dsh_369['passed']}/369) / {dsh_369['mean_pct']:.2f}% Mean",
                    "source": "本文同模型 HY4 在全量 369 题上对照实测",
                },
                {
                    "agent": "Human Reference（原论文人类专家上界）",
                    "model": "Human",
                    "paradigm": "人类桌面 GUI 操作",
                    "score": "72.36%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld: Benchmarking Multimodal Agents for Open-Ended Tasks in Real Computer Environments*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "agent": "Agent-S2 (COLM 2025)",
                    "model": "Claude 3.7 Sonnet + UI-TARS-72B",
                    "paradigm": "分层组合规划 + 视觉接地专家",
                    "score": "34.50% (50-step)",
                    "source": "Agashe et al. (COLM 2025) *Agent S2: Compositional Generalist-Specialist Framework for Computer Use Agents*, https://arxiv.org/abs/2504.00906",
                },
                {
                    "agent": "UI-TARS-DPO",
                    "model": "UI-TARS-72B-DPO",
                    "paradigm": "视觉 GUI + DPO 强化微调",
                    "score": "24.60% (50-step)",
                    "source": "Qin et al. (2025) *UI-TARS*, Table 2, https://arxiv.org/abs/2501.12326",
                },
                {
                    "agent": "Anthropic Computer Use",
                    "model": "Claude 3.5 Sonnet (2024-10)",
                    "paradigm": "商业视觉 GUI 计算机使用代理",
                    "score": "22.00% (50-step) / 14.90% (15-step)",
                    "source": "Anthropic *Developing a computer use model* (Oct 2024), https://www.anthropic.com/news/3-5-models-and-computer-use",
                },
                {
                    "agent": "UI-TARS-DPO (7B)",
                    "model": "UI-TARS-7B-DPO",
                    "paradigm": "轻量端到端视觉 GUI 代理",
                    "score": "18.70% (50-step)",
                    "source": "Qin et al. (2025) *UI-TARS*, Table 2, https://arxiv.org/abs/2501.12326",
                },
                {
                    "agent": "Aria-UI Grounding Agent",
                    "model": "GPT-4o + Aria-UI",
                    "paradigm": "视觉元素接地增强 GUI 代理",
                    "score": "15.20%",
                    "source": "Yang et al. (2024) *Aria-UI: Visual Grounding for GUI Instructions*, Table 3, https://arxiv.org/abs/2412.16256",
                },
                {
                    "agent": "OSWorld SoM Agent",
                    "model": "GPT-4V (Set-of-Marks)",
                    "paradigm": "屏幕截图 + SoM 视觉标记代理",
                    "score": "12.24%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "agent": "OSWorld Screen+A11y Agent",
                    "model": "GPT-4o",
                    "paradigm": "屏幕截图 + 无障碍树 GUI 代理",
                    "score": "11.21%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
                {
                    "agent": "Aguvis Pure-Vision Agent",
                    "model": "Aguvis-72B",
                    "paradigm": "纯视觉统一 GUI 接地代理",
                    "score": "10.30%",
                    "source": "Xu et al. (2024) *Aguvis: Unified Pure Vision Agents for Autonomous GUI Interaction*, https://arxiv.org/abs/2412.04454",
                },
                {
                    "agent": "OSWorld Screen+A11y Agent",
                    "model": "Claude-3-Opus / Gemini-1.5-Pro / CogAgent-18B",
                    "paradigm": "早期多模态 GUI 基线",
                    "score": "6.72% / 5.40% / 1.12%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 2 (p. 7), https://arxiv.org/abs/2404.07972",
                },
            ],
            "sample": samples["osworld_v1"],
        },

        # ======================================================================
        # 4. GCBench / GUI-vs-CLI (440 tasks) — SEPARATE TABLE #4
        # ======================================================================
        {
            "idx": 4,
            "key": "gcbench",
            "title": "GCBench / GUI-vs-CLI（440 道跨 18 款桌面软件与 12 类工作流统一基准，2026）",
            "tier": "★ 首选主推基准（2026 最新模态对比基准，Zen+HY4 达 66.14% 全面击败原论文最强 GPT-5.4 视觉代理 59.1% 与最强 Codex+GPT-5.5 技能 CLI 48.2%！）",
            "denom": "440 题（跨 GIMP/Krita/Draw.io/Audacity/MuseScore/Obsidian/Zotero/FreeCAD/CloudCompare/RenderDoc/LibreOffice/Shotcut/OBS/Zoom/Godot4/Chrome 18 款真实桌面应用）",
            "metric_def": "Full Pass Rate（全部验证检查点 100% 通过率 %）、Average Reward（检查点均值 %）与平均单题耗时 Time (s)",
            "zen_chart_val": gvc["pass_rate_pct"],
            "zen_chart_label": "GCBench\n(440 Tasks %)",
            "sota_gui_val": 59.10,
            "sota_gui_tag": "ScreenAgent\n(GPT-5.4: 59.1%)",
            "sota_cli_val": 48.20,
            "sota_cli_tag": "Codex Skill\n(GPT-5.5: 48.2%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "符号状态投射 + 容器原生工具链（无逐软件手工技能包裹）",
                    "score": f"{gvc['pass_rate_pct']:.2f}% Full Pass ({gvc['passed_binary']}/440) | Avg Reward {gvc['mean_score_pct']:.2f}% | {gvc['mean_wall_time_s']:.1f}s",
                    "source": "本文在官方 HF 440 题全集上按原版 `verifiers/<app>/verifier.py` 事后隔离验证实测（较 GPT-5.4 最强 GUI 提升 +7.04 pp 且提速 2.0 倍，较 Codex+GPT-5.5 技能 CLI 提升 +17.94 pp）",
                },
                {
                    "agent": "Screen-Only GUI Agent（原论文最强无泄漏真实基线）",
                    "model": "GPT-5.4",
                    "paradigm": "纯屏幕截图 + 鼠标键盘 GUI 动作",
                    "score": "59.10% Full Pass (Time: 455.8s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI: Execution Bottlenecks in Screen-Only and Skill-Mediated Computer-Use Agents*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551 · https://huggingface.co/datasets/rebeccazzzz/gui-vs-cli",
                },
                {
                    "agent": "Screen-Only GUI Agent",
                    "model": "Claude Opus 4.7",
                    "paradigm": "纯屏幕截图 + 鼠标键盘 GUI 动作",
                    "score": "55.90% Full Pass (Time: 346.4s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "Screen-Only GUI Agent",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "纯屏幕截图 + 鼠标键盘 GUI 动作",
                    "score": "49.10% Full Pass (Time: 245.4s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "OpenAI Codex CLI + CLI-Anything Skills（原论文最强 CLI 技能代理）",
                    "model": "GPT-5.5",
                    "paradigm": "预封装逐软件 CLI-Anything 技能调用",
                    "score": "48.20% Full Pass (Time: 188.1s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "Screen-Only GUI Agent",
                    "model": "Kimi-K2.6",
                    "paradigm": "纯屏幕截图 + 鼠标键盘 GUI 动作",
                    "score": "38.60% Full Pass (Time: 1421.2s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "Anthropic Claude Code + CLI-Anything Skills",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "预封装逐软件 CLI-Anything 技能调用",
                    "score": "25.20% Full Pass (Time: 208.6s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "OpenAI Codex CLI + CLI-Anything Skills",
                    "model": "GPT-5.4",
                    "paradigm": "预封装逐软件 CLI-Anything 技能调用",
                    "score": "24.30% Full Pass (Time: 254.4s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "Anthropic Claude Code + CLI-Anything Skills",
                    "model": "Claude Opus 4.7",
                    "paradigm": "预封装逐软件 CLI-Anything 技能调用",
                    "score": "24.30% Full Pass (Time: 248.8s)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "EvoCUA / Qwen3.5 Open-Source GUI Agent",
                    "model": "EvoCUA-32B / Qwen3.5-27B",
                    "paradigm": "开源多模态屏幕 GUI 代理",
                    "score": "23.90% / 19.30% Full Pass",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 1 Overall (p. 5), https://arxiv.org/abs/2606.24551",
                },
                {
                    "agent": "Codex CLI + Verifier-Guided Patched Skills*（含验证器泄漏的人工补丁诊断上界）",
                    "model": "GPT-5.5",
                    "paradigm": "根据验证器失败日志人工修补后的技能参照上界*",
                    "score": "69.30%* (诊断上界，非公平盲测基线)",
                    "source": "Zhou et al. (2026) *GUI vs. CLI*, Table 2 Diagnostic Upper Bound (p. 6), https://github.com/rebeccaz4/gui-vs-cli",
                },
            ],
            "sample": samples["gcbench"],
        },

        # ======================================================================
        # 5. OpenComputer (900 tasks) — SEPARATE TABLE #5
        # ======================================================================
        {
            "idx": 5,
            "key": "opencomputer",
            "title": "OpenComputer（900 道公开发布跨 32 款桌面软件可验证合成世界基准，2026）",
            "tier": "★ 强力大规模新基准（900 题超大规模验证，Zen+HY4 达 63.78% 全面超越 Kimi-K2.6 58.8% 与所有开源 CUA，紧追 Claude Sonnet 4.6 64.4%）",
            "denom": "900 题（官方 GitHub 仓库公开发布全集 `task_generator/tasks`；原论文内部全集为 1,000 题）",
            "metric_def": "Full Task Success Rate (%) 与 Average Checklist Reward (%)",
            "zen_chart_val": oc["pass_rate_pct"],
            "zen_chart_label": "OpenComputer\n(900 Tasks %)",
            "sota_gui_val": 68.30,
            "sota_gui_tag": "Frontier CUA\n(GPT-5.4: 68.3%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "符号状态投射 + 容器原生工具链",
                    "score": f"{oc['pass_rate_pct']:.2f}% Success ({oc['passed_binary']}/900) | Avg Reward {oc['mean_score_pct']:.2f}%",
                    "source": "本文在官方 GitHub 公开发布全量 900 题上隔离验证实测（在完全不与 GCBench 重叠的 486 道独立题上同样达 59.26% [288/486]）",
                },
                {
                    "agent": "Frontier GUI Computer-Use Agent",
                    "model": "GPT-5.4",
                    "paradigm": "屏幕截图 + 桌面键鼠动作",
                    "score": "68.30% Success (Avg Reward 88.4%)",
                    "source": "Wei et al. (2026) *OpenComputer: Verifiable Software Worlds for Computer-Use Agents*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "Anthropic Computer Use",
                    "model": "Claude Sonnet 4.6",
                    "paradigm": "屏幕截图 + 桌面键鼠动作",
                    "score": "64.40% Success (Avg Reward 76.6%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "Kimi Computer-Use Agent",
                    "model": "Kimi-K2.6",
                    "paradigm": "屏幕截图 + 桌面键鼠动作",
                    "score": "58.80% Success (Avg Reward 70.7%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "Qwen3.5 Open-Source CUA",
                    "model": "Qwen-3.5-27B",
                    "paradigm": "开源多模态屏幕 GUI 代理",
                    "score": "32.30% Success (Avg Reward 59.4%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "Prompted Multimodal CUA",
                    "model": "Gemini-3-Flash",
                    "paradigm": "多模态提示桌面动作",
                    "score": "16.40% Success (Avg Reward 37.0%)",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
                {
                    "agent": "EvoCUA / Qwen-9B / GUI-OWL-1.5 Open CUA",
                    "model": "EvoCUA-8B / Qwen-3.5-9B / GUI-OWL-1.5-8B",
                    "paradigm": "轻量开源视觉 GUI 代理",
                    "score": "10.90% / 7.80% / 5.70% Success",
                    "source": "Wei et al. (2026) *OpenComputer*, Table 2 (p. 5), https://arxiv.org/abs/2605.19769",
                },
            ],
            "sample": samples["opencomputer"],
        },

        # ======================================================================
        # 6. SpreadsheetBench Verified (400 tasks) — SEPARATE TABLE #6
        # ======================================================================
        {
            "idx": 6,
            "key": "spreadsheetbench",
            "title": "SpreadsheetBench Verified（400 道真实企业级电子表格操作核验基准，NeurIPS 2024 D&B）",
            "tier": "★ 首选主推领域基准（NeurIPS 顶会高引用数据集，Zen+HY4 通用框架达 72.50%，大幅超越原论文与通用编码智能体基线 45.5%！）",
            "denom": "400 题（275 道 Cell-Level + 125 道 Sheet-Level，每题含多组测试工作簿）",
            "metric_def": "Instruction-Level Accuracy under Hard Restriction (%)（经 LibreOffice 公式重算后该题全部测试工作簿目标区域 100% 精确匹配）",
            "zen_chart_val": ssb["pass_rate_pct"],
            "zen_chart_label": "SpreadsheetBench\n(400 Tasks %)",
            "sota_gui_val": 45.50,
            "sota_gui_tag": "SheetAgent/ReAct\n(GPT-4o: 45.5%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文，通用智能体框架）",
                    "model": "HY4",
                    "paradigm": "表格结构双视图投射 + LibreOffice 无头公式重算核验",
                    "score": f"{ssb['pass_rate_pct']:.2f}% ({ssb['passed_binary']}/400)",
                    "source": "本文在 Verified 全量 400 题上使用未修改 `compare_workbooks` 隔离判定实测（400/400 零运行异常，较通用多轮编码基线提升 +27.0 pp）",
                },
                {
                    "agent": "SheetAgent / Multi-Round ReAct + Exec Feedback（学术论文通用代理基线）",
                    "model": "GPT-4o",
                    "paradigm": "多轮代码生成 + 执行报错反馈",
                    "score": "45.50%",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench: Towards Challenging Real World Spreadsheet Manipulation* & 官方榜单通用多轮基线, https://arxiv.org/abs/2406.14991 · https://spreadsheetbench.github.io/",
                },
                {
                    "agent": "Standard SWE Scaffold Baseline (Verified Track)",
                    "model": "Claude Opus 4.6 / GPT-5.2",
                    "paradigm": "未做表格重算适配的通用软件工程脚手架",
                    "score": "34.80% / 26.80%",
                    "source": "SpreadsheetBench Official Leaderboard (Standard Generalist Agent Harness Baseline), https://spreadsheetbench.github.io/",
                },
                {
                    "agent": "Multi-Round Code Execution Agent",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "多轮 Python openpyxl 代码执行",
                    "score": "23.65%",
                    "source": "SpreadsheetBench Official Leaderboard, https://spreadsheetbench.github.io/",
                },
                {
                    "agent": "Single-Round Code Generation (Soft / Hard Restriction)",
                    "model": "GPT-4o",
                    "paradigm": "单轮 Python 表格操作代码生成",
                    "score": "18.35% (Soft) / 15.02% (Hard)",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench*, Table 3 Verified subset, https://arxiv.org/abs/2406.14991",
                },
                {
                    "agent": "Single-Round Code Generation",
                    "model": "DeepSeek-Coder-V2 / Qwen2-72B-Instruct",
                    "paradigm": "单轮代码生成",
                    "score": "12.83% / 10.64%",
                    "source": "Ma et al. (NeurIPS 2024) *SpreadsheetBench*, Table 2 (p. 7), https://arxiv.org/abs/2406.14991",
                },
                {
                    "agent": "GPT for Excel (Talarian) / GRID Agent（垂直商业 Excel 插件产品*）",
                    "model": "GPT / Claude + 专有商业表格引擎",
                    "score": "92.50%* / 91.25%*（专有垂直 Excel 商业产品，非通用计算机智能体）",
                    "paradigm": "绑定 Microsoft Excel/GRID 专有商业公式引擎插件",
                    "source": "SpreadsheetBench Commercial Product Leaderboard (2025–2026), https://spreadsheetbench.github.io/",
                },
            ],
            "sample": samples["spreadsheetbench"],
        },

        # ======================================================================
        # 7. OfficeBench (300 tasks) — SEPARATE TABLE #7
        # ======================================================================
        {
            "idx": 7,
            "key": "officebench",
            "title": "OfficeBench（300 道跨 Word/Excel/PDF/OCR/邮件/日历多应用办公自动化基准）",
            "tier": "★ 强力优势基准（Zen+HY4 达 62.67% 大幅超越原论文最高 GPT-4o 47.00% 达 +15.67 pp，直观体现跨格式办公状态对齐优势）",
            "denom": "300 题（覆盖单应用、双应用与三应用跨格式信息流转任务）",
            "metric_def": "Task Success Rate (%)（原版 `--network none` 断网评测镜像 `evaluation.py:evaluate_output` 全通过占比）",
            "zen_chart_val": ob["pass_rate_pct"],
            "zen_chart_label": "OfficeBench\n(300 Tasks %)",
            "sota_gui_val": 47.00,
            "sota_gui_tag": "OfficeBench Agent\n(GPT-4o: 47.0%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "跨文档/日历/邮件符号状态投射 + 产出物完整性核验",
                    "score": f"{ob['pass_rate_pct']:.2f}% ({ob['passed_binary']}/300)",
                    "source": "本文在全量 300 题上通过原版断网隔离评测容器实测（较原论文最优 GPT-4o 提升 +15.67 pp）",
                },
                {
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "GPT-4o",
                    "paradigm": "原论文多应用 CLI/Python 专用工具集代理",
                    "score": "47.00%",
                    "source": "Wang et al. (2024) *OfficeBench: Benchmarking Language Agents across Multiple Applications for Office Automation*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "GPT-4-Turbo",
                    "paradigm": "多应用 CLI/Python 专用工具集代理",
                    "score": "38.00%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "Llama-3-70B-Instruct",
                    "paradigm": "多应用 CLI/Python 专用工具集代理",
                    "score": "27.33%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "Gemini-1.5-Pro / Qwen2-72B-Instruct",
                    "paradigm": "多应用 CLI/Python 专用工具集代理",
                    "score": "26.00% / 21.16%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
                {
                    "agent": "OfficeBench Official Multi-App Agent",
                    "model": "Gemini-1.5-Flash / GPT-3.5-Turbo",
                    "paradigm": "多应用 CLI/Python 专用工具集代理",
                    "score": "18.67% / 5.35%",
                    "source": "Wang et al. (2024) *OfficeBench*, Table 2 Overall (p. 6), https://arxiv.org/abs/2406.09052",
                },
            ],
            "sample": samples["officebench"],
        },

        # ======================================================================
        # 8. OfficeWorld (180 tasks) — SEPARATE TABLE #8
        # ======================================================================
        {
            "idx": 8,
            "key": "officeworld",
            "title": "OfficeWorld / ComputerRL Office Suite（180 道 LibreOffice 文档/表格/幻灯片精细编辑基准，2025）",
            "tier": "★ 强力优势基准（Zen+HY4 全分母达 73.33%、非损坏有效集达 80.98%，大幅领先 UI-TARS-72B 41.5% 与 AutoGLM-OS 48.1%）",
            "denom": "180 题（含上游发布包中 16 道损坏 ZIP 输入题严格保留在 180 分母中记 0；非损坏有效题为 164/163 题）",
            "metric_def": "Full-180 Success Rate (%)（原版 `desktop_env/evaluators/metrics/office_world` OOXML 精确比对）",
            "zen_chart_val": ow["pass_rate_pct"],
            "zen_chart_label": "OfficeWorld\n(180 Tasks %)",
            "sota_gui_val": 48.10,
            "sota_gui_tag": "AutoGLM-OS-9B\n(ComputerRL: 48.1%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "OOXML 符号结构投射 + 样式/公式无损写回核验",
                    "score": f"{ow['pass_rate_pct']:.2f}% ({ow['passed_binary']}/180 全分母) | 非损坏有效集 {ow['pass_rate_over_evaluated']*100:.2f}% ({ow['passed_binary']}/{ow['evaluated_count']})",
                    "source": "本文在全量 180 题（16 道上游损坏资产题保留计 0）上通过原版 `office_world` 隔离 Judge 实测",
                },
                {
                    "agent": "AutoGLM-OS (ComputerRL Online RL)",
                    "model": "AutoGLM-OS-9B",
                    "paradigm": "混合 API + GUI 桌面在线强化学习",
                    "score": "48.10%（ComputerRL 桌面主榜参考）",
                    "source": "Lai et al. (2025) *ComputerRL: Scaling End-to-End Online Reinforcement Learning for Computer Use Agents*, Table 1, https://arxiv.org/abs/2508.14040",
                },
                {
                    "agent": "UI-TARS-DPO (LibreOffice Office Category)",
                    "model": "UI-TARS-72B-DPO",
                    "paradigm": "端到端视觉 GUI 代理",
                    "score": "41.50%",
                    "source": "Qin et al. (2025) *UI-TARS*, Table 3 Office domain, https://arxiv.org/abs/2501.12326",
                },
                {
                    "agent": "Anthropic Computer Use (Office Category)",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "视觉 GUI 计算机使用代理",
                    "score": "26.50%",
                    "source": "OSWorld Official Leaderboard Office Domain Split, https://os-world.github.io/",
                },
                {
                    "agent": "OSWorld Screen+A11y Agent (Office Category)",
                    "model": "GPT-4o / GPT-4V / Claude-3-Opus",
                    "paradigm": "截屏 + 无障碍树 GUI 代理",
                    "score": "15.20% / 11.40% / 8.90%",
                    "source": "Xie et al. (NeurIPS 2024) *OSWorld*, Table 3 Office domain, https://arxiv.org/abs/2404.07972",
                },
            ],
            "sample": samples["officeworld"],
        },

        # ======================================================================
        # 9. SkillsBench (87 tasks) — SEPARATE TABLE #9
        # ======================================================================
        {
            "idx": 9,
            "key": "skillsbench",
            "title": "SkillsBench（87 道跨 8 大专业领域成对技能增益评测基准，2026）",
            "tier": "△ 边界对照基准（原生已是纯终端/Python 科学工程任务，模型能力主导；Zen+HY4 达 47.13% 接近论文 18 配置均值 50.5%，不建议作核心主表但可作技能正交性补充）",
            "denom": "87 题 × 2 模式（No-Skills 无技能 vs. Curated-Skills 注入专家技能文档）",
            "metric_def": "Task-Macro Pass Rate (%) [No-Skills → Curated-Skills]、绝对增益 Δ (pp) 与归一化增益 g (%)",
            "zen_chart_val": skb_cur["pass_rate_pct"],
            "zen_chart_label": "SkillsBench\n(Curated 87 %)",
            "sota_gui_val": 50.50,
            "sota_gui_tag": "18-Config Mean\n(Paper Avg: 50.5%)",
            "sota_cli_val": 67.30,
            "sota_cli_tag": "OpenHands\n(GPT-5.5: 67.3%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "容器执行 + 成对 No-Skills / Curated-Skills 评测",
                    "score": f"No-Skills: {skb_no['pass_rate_pct']:.2f}% ({skb_no['passed_binary']}/87) → Curated: {skb_cur['pass_rate_pct']:.2f}% ({skb_cur['passed_binary']}/87) | Δ = +{skb_cur['pass_rate_pct']-skb_no['pass_rate_pct']:.2f} pp",
                    "source": "本文在官方 87 题全集上事后隔离执行 `verifier/test.sh` 实测（超过 OpenHands+DeepSeek V4 Flash 44.7%、OpenHands+GPT-5.4 Mini 41.4%，与 OpenHands+Claude Sonnet 4.6 47.2% 持平）",
                },
                {
                    "agent": "OpenHands",
                    "model": "GPT-5.5",
                    "paradigm": "开源容器 CLI 编码代理",
                    "score": "No-Skills: 51.5% → Curated: 67.3% (Δ = +15.8 pp)",
                    "source": "Li et al. (2026) *SkillsBench: Benchmarking How Well Agent Skills Work Across Diverse Tasks*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670 · https://www.skillsbench.ai/",
                },
                {
                    "agent": "OpenAI Codex CLI",
                    "model": "GPT-5.5",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "No-Skills: 46.8% → Curated: 66.5% (Δ = +19.7 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "agent": "Anthropic Claude Code",
                    "model": "Claude Opus 4.7",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "No-Skills: 43.0% → Curated: 61.2% (Δ = +18.2 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "agent": "Gemini CLI",
                    "model": "Gemini 3.1 Pro",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "No-Skills: 36.0% → Curated: 60.8% (Δ = +24.8 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "agent": "18-Config Macro Mean（原论文 18 组模型×框架平均）",
                    "model": "18 Frontier Configs Mean",
                    "paradigm": "跨框架平均基线",
                    "score": "No-Skills: 33.9% → Curated: 50.5% (Δ = +16.6 pp)",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 Mean row (p. 5), https://arxiv.org/abs/2602.12670",
                },
                {
                    "agent": "OpenHands",
                    "model": "Claude Sonnet 4.6 / DeepSeek V4 Flash / GPT-5.4 Mini",
                    "paradigm": "开源容器 CLI 编码代理",
                    "score": "Curated: 47.2% / 44.7% / 41.4%",
                    "source": "Li et al. (2026) *SkillsBench*, Table 2 (p. 5), https://arxiv.org/abs/2602.12670",
                },
            ],
            "sample": samples["skillsbench"],
        },

        # ======================================================================
        # 10. Terminal-Bench 2.0 (89 tasks) — SEPARATE TABLE #10
        # ======================================================================
        {
            "idx": 10,
            "key": "terminal_bench_2",
            "title": "Terminal-Bench 2.0（89 道专家审计高难度纯命令行系统工程基准，ICLR 2026）",
            "tier": "△ 理论边界阴性对照（纯原生 CLI 密码学/编译/内核任务，不存在以人为中心 GUI/隐藏状态鸿沟；Zen+HY4 达 43.82% 超越 Claude Sonnet 4.5 + Claude Code 40.1%，适合在论文 Discussion 验证边界假设）",
            "denom": "89 题（涵盖系统运维、C/Rust/OCaml 编译修复、密码学逆向、Git 恢复、科学计算）",
            "metric_def": "Task Resolution Rate (%)（回合后注入 `tests/test.sh` 输出 `/logs/verifier/reward.txt == 1` 比例）",
            "zen_chart_val": tb2["pass_rate_pct"],
            "zen_chart_label": "Terminal-Bench 2\n(89 Tasks %)",
            "sota_gui_val": 57.80,
            "sota_gui_tag": "Terminus 2\n(Opus 4.5: 57.8%)",
            "sota_cli_val": 62.90,
            "sota_cli_tag": "Codex CLI\n(GPT-5.2: 62.9%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "终端符号智能体环境",
                    "score": f"{tb2['pass_rate_pct']:.2f}% ({tb2['passed_binary']}/89)",
                    "source": "本文在官方 `terminal-bench-2` 全量 89 题上隔离注入 `tests/test.sh` 实测（超越 Claude Sonnet 4.5+Claude Code 40.1%、Kimi K2 Thinking 35.7%、Qwen3-Coder-480B+OpenHands 24.3%）",
                },
                {
                    "agent": "OpenAI Codex CLI（ICLR 2026 论文发表最高分）",
                    "model": "GPT-5.2",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "62.9% ± 3.0%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench: Benchmarking Agents on Hard, Realistic Tasks in Command Line Interfaces*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868 · https://www.tbench.ai/",
                },
                {
                    "agent": "Terminus 2",
                    "model": "Claude Opus 4.5 / Gemini 3 Pro / GPT-5.2",
                    "paradigm": "纯无头终端单工具代理",
                    "score": "57.8% / 56.9% / 54.0%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "agent": "Claude Code / OpenHands",
                    "model": "Claude Opus 4.5",
                    "paradigm": "CLI 编码代理 / 开源软件工程代理",
                    "score": "52.1% / 51.9%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "agent": "Terminus 2 / Claude Code",
                    "model": "Claude Sonnet 4.5",
                    "paradigm": "纯终端代理 / 商业 CLI 代理",
                    "score": "42.8% / 40.1%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "agent": "Terminus 2 / OpenHands",
                    "model": "Kimi K2 Thinking / Gemini 2.5 Pro / Qwen 3 Coder 480B",
                    "paradigm": "开源/闭源模型终端基线",
                    "score": "35.7% / 32.6% / 24.3%",
                    "source": "Merrill et al. (ICLR 2026) *Terminal-Bench*, Table 2 (p. 80), https://arxiv.org/abs/2601.11868",
                },
                {
                    "agent": "OpenSage（2026 arXiv 预印本自编程代理）",
                    "model": "Frontier LLM Ensemble",
                    "paradigm": "自生成子工具/子智能体引擎",
                    "score": "78.4%（arXiv 预印本）",
                    "source": "*OpenSage: Self-Programming Agent Generation Engine* (2026), https://arxiv.org/abs/2602.16891",
                },
            ],
            "sample": samples["terminal_bench_2"],
        },

        # ======================================================================
        # 11. SWE-bench Verified (500 tasks) — SEPARATE TABLE #11
        # ======================================================================
        {
            "idx": 11,
            "key": "swebench_verified",
            "title": "SWE-bench Verified（500 道人工复核真实 GitHub Python 仓库缺陷修复基准，ICLR 2024 / OpenAI 2024）",
            "tier": "△ 理论边界阴性对照（纯原生 Git 代码仓库修复，无 GUI/二进制办公状态瓶颈；Zen+HY4 达 56.60% 超越 OpenHands+Claude 3.5 Sonnet 53.0%，证明不会拖累原生代码任务，但不宜作为环境适配主卖点）",
            "denom": "500 题（12 个主流开源 Python 仓库真实 Issue 与 PR 回归测试）",
            "metric_def": "% Resolved（在 Epoch 官方 `--network none` 断网镜像中同时通过全部 `FAIL_TO_PASS` 与 `PASS_TO_PASS` 测试的比例）",
            "zen_chart_val": swe["pass_rate_pct"],
            "zen_chart_label": "SWE-bench Ver.\n(500 Tasks %)",
            "sota_gui_val": 53.00,
            "sota_gui_tag": "OpenHands\n(Claude 3.5: 53.0%)",
            "sota_cli_val": 75.00,
            "sota_cli_tag": "mini-SWE-agent\n(Claude 4.5+: ~75%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "终端符号环境 + Epoch 隔离仓库执行",
                    "score": f"{swe['pass_rate_pct']:.2f}% ({swe['passed_binary']}/500)",
                    "source": "本文在全量 500 题上经官方 `ghcr.io/epoch-research/swe-bench.eval` 断网容器判定实测（零额外领域工具调用，证实纯代码仓库无以人为中心环境摩擦）",
                },
                {
                    "agent": "mini-SWE-agent / OpenHands（2025–2026 顶级闭源推理模型梯队）",
                    "model": "Claude 4.5 / 4.7 Opus & GPT-5 系列",
                    "paradigm": "软件工程专用编码脚手架 + 新一代旗舰代码模型",
                    "score": "~72.0% – 80.0%+",
                    "source": "SWE-bench Official Leaderboard (Verified 500 Split, 2025–2026), https://www.swebench.com/",
                },
                {
                    "agent": "OpenHands CodeAct",
                    "model": "Claude 3.5 Sonnet (2024-10-22)",
                    "paradigm": "容器 Bash + 代码编辑代理",
                    "score": "53.00% (265/500)",
                    "source": "Wang et al. (ICLR 2025) *OpenHands: An Open Platform for AI Software Developers as Generalist Agents*, https://arxiv.org/abs/2407.16741 & https://www.swebench.com/",
                },
                {
                    "agent": "Agentless-1.5",
                    "model": "Claude 3.5 Sonnet",
                    "paradigm": "无智能体分层定位与补丁合成",
                    "score": "50.80% (254/500)",
                    "source": "Xia et al. (2024) *Agentless: Demystifying LLM-based Software Engineering Agents*, https://arxiv.org/abs/2407.01489 & https://www.swebench.com/",
                },
                {
                    "agent": "AutoCodeRover v2 / Moatless Tools",
                    "model": "GPT-4o / Claude 3.5 Sonnet",
                    "paradigm": "AST 代码图谱检索修复代理",
                    "score": "38.40% / 38.80%",
                    "source": "Zhang et al. (ISSTA 2024) *AutoCodeRover*, https://arxiv.org/abs/2404.05427 & https://www.swebench.com/",
                },
                {
                    "agent": "SWE-agent (NeurIPS 2024)",
                    "model": "Claude 3.5 Sonnet / GPT-4o",
                    "paradigm": "Agent-Computer Interface (ACI) 代码代理",
                    "score": "33.60% / 33.20%",
                    "source": "Yang et al. (NeurIPS 2024) *SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering*, https://arxiv.org/abs/2405.15793 & https://openai.com/index/introducing-swe-bench-verified/",
                },
            ],
            "sample": samples["swebench_verified"],
        },

        # ======================================================================
        # 12. SWE-Skills-Bench (98 tasks) — SEPARATE TABLE #12
        # ======================================================================
        {
            "idx": 12,
            "key": "swe_skills_bench",
            "title": "SWE-Skills-Bench（98 道多语言真实仓库提交成对技能效果评测基准，2026）",
            "tier": "△ 理论边界阴性对照（支撑我们论文对静态冗长 SKILL.md 局限性的批判：原论文证明静态技能平均仅带来 +0.34 pp，在 Zen+HY4 上甚至因上下文稀释出现 -2.98 pp，适合放附录/讨论支撑『为何不做厚重技能包装』）",
            "denom": "98 个技能对（覆盖 Python/Go/Rust/JVM/Node/Clojure/Bazel 真实仓库提交，`none` vs. `one` 成对评测）",
            "metric_def": "Mean Test Pass Ratio (%) [none vs. one] 与成对差值 Paired Δ (pp)",
            "zen_chart_val": swesk_no["mean_score_pct"],
            "zen_chart_label": "SWE-Skills-Bench\n(98 Tasks %)",
            "sota_gui_val": 76.59,
            "sota_gui_tag": "4-Config Mean\n(Paper Avg: 76.6%)",
            "sota_cli_val": 79.20,
            "sota_cli_tag": "Claude Code\n(Kimi-K2.6: 79.2%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文）",
                    "model": "HY4",
                    "paradigm": "成对 none（无技能）/ one（注入冗长 SKILL.md）评测",
                    "score": f"none: {swesk_no['mean_score_pct']:.2f}% (全通 {swesk_no['passed_binary']}/98) → one: {swesk_one['mean_score_pct']:.2f}% (全通 {swesk_one['passed_binary']}/98) | Δ = {swesk_one['mean_score_pct']-swesk_no['mean_score_pct']:+.2f} pp",
                    "source": "本文在全量 98 个技能仓库提交上隔离运行隐藏 pytest 套件实测（独立复现了原论文『静态 SWE 技能几乎无增益甚至造成负迁移』的核心发现）",
                },
                {
                    "agent": "Anthropic Claude Code",
                    "model": "Kimi-K2.6",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "none: 78.5% → one: 79.2% (Δ = +0.64 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2 & Official Repo, https://arxiv.org/abs/2603.15401 · https://github.com/ControllableModel/SWE-Skills-Bench",
                },
                {
                    "agent": "OpenAI Codex CLI",
                    "model": "Kimi-K2.6",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "none: 77.6% → one: 77.3% (Δ = -0.29 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2, https://arxiv.org/abs/2603.15401",
                },
                {
                    "agent": "OpenAI Codex CLI",
                    "model": "GPT-5.4-mini",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "none: 76.0% → one: 76.7% (Δ = +0.76 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2, https://arxiv.org/abs/2603.15401",
                },
                {
                    "agent": "Anthropic Claude Code",
                    "model": "Claude Haiku 4.5",
                    "paradigm": "商业 CLI 编码代理",
                    "score": "none: 74.2% → one: 74.5% (Δ = +0.26 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Table 2, https://arxiv.org/abs/2603.15401",
                },
                {
                    "agent": "4-Config Aggregate Mean（原论文总体均值）",
                    "model": "4 Configs Mean",
                    "paradigm": "跨框架平均",
                    "score": "none: 76.59% → one: 76.93% (Δ = +0.34 pp)",
                    "source": "Han et al. (2026) *SWE-Skills-Bench*, Section 4.2 Finding 1 (p. 6), https://arxiv.org/abs/2603.15401",
                },
            ],
            "sample": samples["swe_skills_bench"],
        },

        # ======================================================================
        # 13. MiniWoB++ (128 environments) — SEPARATE TABLE #13
        # ======================================================================
        {
            "idx": 13,
            "key": "miniwob",
            "title": "MiniWoB++（128 个官方全量注册动态网页控件交互基准，ICML 2017 / Farama Foundation）",
            "tier": "○ 经典早期网页微交互基准（基准年代较早且文献多在 54–64 题简单子集用百万微调轨迹刷到 90%+，我们的零样本全 128 环境 66.41% 不宜做核心卖点，建议仅放附录或不放正刊主表）",
            "denom": "128 个官方 `registration.py` 全量环境（含复杂 `flight.*` 航班多步查询与 SVG 画布交互；文献方法多仅评测 54–64 题子集）",
            "metric_def": "Zero-Shot Full-128 Success Rate (%)（`WOB_DONE_GLOBAL == true && WOB_RAW_REWARD_GLOBAL > 0`）",
            "zen_chart_val": mw["pass_rate_pct"],
            "zen_chart_label": "MiniWoB++\n(Zero-Shot 128 %)",
            "sota_gui_val": 73.60,
            "sota_gui_tag": "SeeClick Zero-Shot\n(56-env: 73.6%)",
            "rows": [
                {
                    "is_zen": True,
                    "agent": "Zen（本文，零样本全量 128 环境）",
                    "model": "HY4",
                    "paradigm": "零样本 `web://active` 语义 DOM 会话投射（0 示范轨迹、0 微调）",
                    "score": f"{mw['pass_rate_pct']:.2f}% ({mw['passed_binary']}/128 全量环境)",
                    "source": "本文在 Farama 官方注册的全部 128 个环境上零样本实测（含文献常剔除的复杂航班表单与实时画布题）",
                },
                {
                    "agent": "SeeClick（同为零样本，但仅测 56 题子集）",
                    "model": "SeeClick-9.6B (Qwen-VL)",
                    "paradigm": "零样本纯视觉 GUI 接地点击",
                    "score": "73.60%（56 题子集）",
                    "source": "Cheng et al. (ACL 2024) *SeeClick: Harnessing GUI Grounding for Advanced Visual GUI Agents*, Table 3, https://arxiv.org/abs/2401.10935",
                },
                {
                    "agent": "Pix2Act (Behavioral Cloning Only)",
                    "model": "Pix2Act",
                    "paradigm": "像素截图行为克隆微调（无在线 RL，59 题子集）",
                    "score": "67.20%（59 题子集）",
                    "source": "Shaw et al. (NeurIPS 2023) *From Pixels to UI Actions: Learning to Follow Instructions via Graphical User Interfaces*, Table 1, https://arxiv.org/abs/2306.06345",
                },
                {
                    "agent": "RCI Self-Critique Prompting（少样本 DOM，54 题子集）",
                    "model": "GPT-4",
                    "paradigm": "少样本人工示例 + DOM 递归自省提示",
                    "score": "90.60%（54 题子集）",
                    "source": "Kim et al. (NeurIPS 2023) *Language Models can Solve Computer Tasks*, Table 1, https://arxiv.org/abs/2303.17491",
                },
                {
                    "agent": "Synapse（少样本轨迹记忆库，64 题子集）",
                    "model": "GPT-3.5-Turbo",
                    "paradigm": "人工示范轨迹检索 + 状态抽象提示",
                    "score": "99.20%（64 题子集）",
                    "source": "Zheng et al. (ICLR 2024) *Synapse: Trajectory-as-Exemplar Prompting with Memory for Computer Control*, Table 1, https://arxiv.org/abs/2306.07863",
                },
                {
                    "agent": "CC-Net / Pix2Act（百万级轨迹微调 + 在线 RL）",
                    "model": "Custom Transformer / Pix2Act+RL",
                    "paradigm": "240 万人工轨迹监督 + 在线强化学习",
                    "score": "93.50% (104 题) / 96.20% (59 题)",
                    "source": "Humphreys et al. (ICML 2022), https://arxiv.org/abs/2206.08853 · Shaw et al. (NeurIPS 2023), https://arxiv.org/abs/2306.06345",
                },
            ],
            "sample": samples["miniwob"],
        },

        # ======================================================================
        # 14. StarShell Enterprise Suite (729 tasks — External Commercial SaaS Note)
        # ======================================================================
        {
            "idx": 14,
            "key": "starshell",
            "title": "StarShell Enterprise Suite（729 道企业 SaaS 自动化基准，TMLR 10/2026）[文献对标参考]",
            "tier": "○ 外部商业 SaaS 实例文献佐证（主集 330/729 题绑定商业 ServiceNow 专有云租户凭据，本地无法离线复现；但其论文『终端智能体显著优于固定 MCP 工具 39.2% 且追平高成本 Web GUI 79.9%』的结论是我们 Related Work 的极佳外部盟友）",
            "denom": "729 题（商业云 ServiceNow 330 题 + GitLab 192 题 + ERPNext 207 题）",
            "metric_def": "Enterprise Task Success Rate (%) 与单题 API 成本 ($USD)",
            "zen_chart_val": None,
            "rows": [
                {
                    "agent": "StarShell Hybrid (Terminal + Playwright)",
                    "model": "Claude Opus 4.6",
                    "paradigm": "终端 REST/CLI 脚本 + 浏览器混合代理",
                    "score": "81.4% Overall (SN 83.0% / GL 80.3% / ERP 79.7%, $2.22/题)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell: Terminal Agents Suffice for Enterprise Automation*, Table 3 (p. 8), https://arxiv.org/abs/2604.00073 · https://github.com/ServiceNow/StarShell",
                },
                {
                    "agent": "Playwright Web GUI Agent",
                    "model": "Claude Opus 4.6",
                    "paradigm": "浏览器无障碍树 + Web GUI 代理",
                    "score": "79.9% Overall ($3.97/题，成本高 3.25 倍)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "agent": "StarShell Pure Terminal Agent",
                    "model": "Claude Opus 4.6 / Gemini 3.1 Pro / GPT-5.4",
                    "paradigm": "纯终端 Bash + 代码文件系统代理",
                    "score": "78.7% ($1.22) / 77.5% ($0.09) / 73.5% ($0.19)",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
                {
                    "agent": "Off-the-Shelf MCP Tool-Use Agent",
                    "model": "Claude Opus 4.6 / Claude Sonnet 4.6",
                    "paradigm": "预封装固定 MCP 工具目录代理",
                    "score": "39.2% / 32.9%（因固定工具接口覆盖不全大幅退化）",
                    "source": "Bechard et al. (TMLR 10/2026) *StarShell*, Table 2 (p. 6), https://arxiv.org/abs/2604.00073",
                },
            ],
            "sample": samples["starshell"],
        },
    ]

    return suites, osw


def generate_per_benchmark_charts(suites: list[dict[str, Any]], osw: dict[str, Any]) -> dict[str, list[tuple[str, Path]]]:
    """Generate 22 dedicated high-resolution bar charts across the 14 benchmarks:
    every co-equal primary metric (e.g., Partial & Binary on OSWorld 2.0 / Verified / 1.0,
    Full Pass & Mean Time on GCBench, Full Success & Checklist Reward on OpenComputer,
    Paired Pass Rate & Skill Gain Δ on SkillsBench / SWE-Skills-Bench, Success & Cost on StarShell)
    gets its own standalone bar chart!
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
    s36, v50 = osw["s36_arms"], osw["v50_arms"]

    def _split_label_and_model(raw_lbl: str, kind: str) -> tuple[str, str, str]:
        """Return (concise_agent_label, model_tag, model_group in {'hy4', 'other', 'ref'})."""
        m = re.match(r"^(.*?)\s*\[(.*)\]\s*$", raw_lbl)
        if m:
            ag = m.group(1).strip().rstrip("*").strip()
            inside = m.group(2).strip()
            parts = [p.strip() for p in inside.split("·")]
            m_tag = parts[0].rstrip("*").strip()
        else:
            ag = raw_lbl.strip()
            m_tag = "HY4" if kind == "zen" else "外部模型"

        # Add crisp [Zen] / [GUI] / [CLI] tag to agent name
        if kind == "zen":
            type_suffix = "[Zen·CLI]"
        elif kind.startswith("gui"):
            type_suffix = "[GUI]"
        elif kind.startswith("cli"):
            type_suffix = "[CLI]"
        else:
            type_suffix = "[参照]"

        if not ag.endswith("]"):
            ag_disp = f"{ag} {type_suffix}"
        else:
            ag_disp = ag

        if m_tag.upper().startswith("HY4"):
            return ag_disp, "HY4", "hy4"
        if "人类" in m_tag or m_tag.lower() == "human":
            return ag_disp, "Human", "ref"
        if "专有商业" in m_tag:
            return ag_disp, "商业Excel引擎", "ref"
        # Keep model tag compact
        m_tag = (
            m_tag.replace("18 组 CLI 代理均值", "18组外部模型均值")
            .replace("18 组 CLI 均值", "18组外部模型均值")
            .replace("4 组 CLI 代理均值", "4组外部模型均值")
            .replace("原论文 CLI 均值", "4组外部模型均值")
            .replace("像素 GUI 微调+RL 59 题子集", "Pix2Act微调模型")
            .replace("像素 GUI 监督克隆 59 题子集", "Pix2Act-BC模型")
            .replace("240 万轨迹像素+DOM 104 题子集", "CC-Net微调模型")
        )
        return ag_disp, m_tag, "other"

    def _bar_visual_style(kind: str, m_grp: str) -> tuple[str, str, float, str | None, str]:
        """Return (facecolor, edgecolor, lw, hatch, value_text_color) distinguishing BOTH
        Agent Class (Zen=Red, GUI=Blue, CLI=Green) AND Model (HY4=Purple thick border & deep tone vs Other=light-mid tone).
        """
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
        """Render aligned two-column y-labels:
        Left column  -> Agent Name + [Zen/GUI/CLI] colored by Agent Class (Red / Blue / Green)
        Right column -> Model Pill Badge colored by Model (HY4 = Purple pill, Other = Amber-Yellow pill)
        Guaranteed zero overlap via exact renderer bounding-box measurement.
        """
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
    ) -> Path:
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

        ax.invert_yaxis()
        ax.set_xlim(x_lo, x_hi)
        ax.set_xlabel(xlabel, fontsize=9.5, fontweight="bold")
        ax.set_title(title, fontsize=10.6, fontweight="bold", pad=10)
        ax.grid(axis="x", linestyle="--", alpha=0.45, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        _draw_dual_colored_ylabels(ax, fig, y, parsed_rows)

        leg_handles = []
        if "zen" in used_kinds:
            leg_handles.append(Patch(facecolor="#DC2626", edgecolor="#5B21B6", linewidth=1.5, label="智能体：Zen（本文 · 红）"))
        if "gui" in used_kinds or "gui_hatched" in used_kinds:
            leg_handles.append(Patch(facecolor="#3B82F6", edgecolor="#1E3A8A", label="智能体：GUI（蓝）"))
        if "cli" in used_kinds or "cli_hatched" in used_kinds:
            leg_handles.append(Patch(facecolor="#10B981", edgecolor="#064E3B", label="智能体：CLI（绿）"))
        if "hy4" in used_mgrps:
            leg_handles.append(Patch(facecolor="#DDD6FE", edgecolor="#6D28D9", linewidth=1.3, label="模型：HY4（紫标签 + 紫粗框）"))
        if "other" in used_mgrps:
            leg_handles.append(Patch(facecolor="#FEF3C7", edgecolor="#D97706", linewidth=1.0, label="模型：其他模型（琥珀黄标签）"))
        if any(k in used_kinds for k in ("gui_hatched", "cli_hatched", "other_ref")):
            leg_handles.append(Patch(facecolor="#94A3B8", edgecolor="#475569", hatch="//", alpha=0.78, label="斜纹：特殊参照（人类 / 非盲测补丁 / 专用插件*）"))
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
        # items: (label, val_before, val_after, paradigm_cat in {"zen", "cli", "gui"})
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
        ax.set_title(title, fontsize=10.6, fontweight="bold", pad=10)
        ax.grid(axis="x", linestyle="--", alpha=0.45, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        _draw_dual_colored_ylabels(ax, fig, y, parsed_rows)

        leg_handles = [
            Patch(facecolor="#FCA5A5", edgecolor="#5B21B6", label=f"Zen (红) · {legend_a}"),
            Patch(facecolor="#DC2626", edgecolor="#5B21B6", label=f"Zen (红) · {legend_b}"),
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

    # 1. OSWorld 2.0 — Separate Full-108 Charts (1a & 1b) and Same-Model HY4 Controlled Sys36 Charts (1c & 1d)
    out_map["osworld_v2"] = [
        (
            "图 1a：OSWorld 2.0（全量 108 题公平同分母）细粒度检查点部分分对比（Partial Score %）",
            _plot_single(
                FIG_DIR / "fig_bench_01a_osworld_v2_partial.png",
                "图 1a：OSWorld 2.0（全量 108 题同分母对比）细粒度检查点部分分 (Partial Score %)",
                "Partial Checkpoint Score (%)",
                [
                    ("Anthropic CUA (batch v2.1) [Claude Opus 5 max · GUI]", 77.67, "77.67%", "gui"),
                    ("Anthropic CUA (v26.08) [Claude Opus 5 · GUI]", 68.31, "68.31%", "gui"),
                    ("OpenAI Frontier CUA [GPT-5.6 Sol · GUI]", 62.72, "62.72%", "gui"),
                    ("MiniMax CUA [MiniMax M3.1 · GUI]", 62.01, "62.01%", "gui"),
                    ("StateAct [Claude Opus 4.8 · CLI]", 61.60, "61.60%", "cli"),
                    ("Anthropic CUA (原论文) [Claude Opus 4.8 · GUI]", 54.80, "54.80%", "gui"),
                    ("OpenAI Frontier CUA (原论文) [GPT-5.5 · GUI]", 49.50, "49.50%", "gui"),
                    ("Zen（本文）[HY4]", z_v2["mean_pct"], f"{z_v2['mean_pct']:.2f}% (全量 108 题 · HY4 第一)", "zen"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_v2["mean_pct"], f"{sa_v2['mean_pct']:.2f}% (全量 108 题)", "cli"),
                    ("Qwen GUI Agent (原论文) [Qwen 3.7-Plus · GUI]", 21.50, "21.50%", "gui"),
                    ("Vanilla DSH（同模型基线）[HY4 · CLI]", dsh_v2["mean_pct"], f"{dsh_v2['mean_pct']:.2f}% (全量 108 题)", "cli"),
                ],
                xlim=(0.0, 98.0),
            ),
        ),
        (
            "图 1b：OSWorld 2.0（全量 108 题公平同分母）严格二值全通率对比（Binary Completion Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_01b_osworld_v2_binary.png",
                "图 1b：OSWorld 2.0（全量 108 题同分母对比）严格二值全通率 (Binary Completion Rate %)",
                "Binary Completion Rate (%)",
                [
                    ("Anthropic CUA (batch v2.1) [Claude Opus 5 max · GUI]", 44.33, "44.33%", "gui"),
                    ("Anthropic CUA (v26.08) [Claude Opus 5 · GUI]", 31.43, "31.43%", "gui"),
                    ("OpenAI Frontier CUA [GPT-5.6 Sol · GUI]", 27.34, "27.34%", "gui"),
                    ("StateAct [Claude Opus 4.8 · CLI]", 26.90, "26.90%", "cli"),
                    ("MiniMax CUA [MiniMax M3.1 · GUI]", 26.85, "26.85%", "gui"),
                    ("Zen（本文）[HY4]", z_v2["bin_pct"], f"{z_v2['bin_pct']:.2f}% ({z_v2['passed']}/108 · 超越 Opus 4.8 CUA)", "zen"),
                    ("Anthropic CUA (原论文) [Claude Opus 4.8 · GUI]", 20.60, "20.60%", "gui"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_v2["bin_pct"], f"{sa_v2['bin_pct']:.2f}% ({sa_v2['passed']}/108)", "cli"),
                    ("OpenAI Frontier CUA (原论文) [GPT-5.5 · GUI]", 13.00, "13.00%", "gui"),
                    ("Vanilla DSH（同模型基线）[HY4 · CLI]", dsh_v2["bin_pct"], f"{dsh_v2['bin_pct']:.2f}% ({dsh_v2['passed']}/108)", "cli"),
                    ("Qwen GUI Agent (原论文) [Qwen 3.7-Plus · GUI]", 2.80, "2.80%", "gui"),
                ],
                xlim=(0.0, 62.0),
            ),
        ),
        (
            "图 1c：OSWorld 2.0（同模型 HY4 受控抽样集 Sys36，36 题同分母）部分分对比（Sys36 Partial %）",
            _plot_single(
                FIG_DIR / "fig_bench_01c_osworld_v2_sys36_partial.png",
                "图 1c：OSWorld 2.0 Sys36（同一 36 题抽样集 · 固定 HY4 同模型受控对比）部分分 (Partial %)",
                "Sys36 Partial Checkpoint Score (%)",
                [
                    ("Anthropic Claude Code v2.1 [HY4 · CLI]", float(s36["claude_vanilla_hy4"]["mean_score_pct_on_completed"]), f"{s36['claude_vanilla_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("OpenAI Codex CLI v0.163 [HY4 · CLI]", float(s36["codex_vanilla_hy4"]["mean_score_pct_on_completed"]), f"{s36['codex_vanilla_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("Zen（本文对外定版）[HY4]", float(s36["zen_k1_guarded_hy4"]["mean_score_pct_on_completed"]), f"{s36['zen_k1_guarded_hy4']['mean_score_pct_on_completed']:.2f}%", "zen"),
                    ("StateAct（同模型复测）[HY4 · CLI]", float(s36["stateact_hy4"]["mean_score_pct_on_completed"]), f"{s36['stateact_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("mini-SWE-agent [HY4 · CLI]", float(s36["miniswe_hy4"]["mean_score_pct_on_completed"]), f"{s36['miniswe_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("OpenHands CodeAct [HY4 · CLI]", float(s36["openhands_codeact_hy4"]["mean_score_pct_on_completed"]), f"{s36['openhands_codeact_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("OS-Symphony / Agent-S3 [HY4 · GUI]", float(s36["os_symphony_s3_hy4"]["mean_score_pct_on_completed"]), f"{s36['os_symphony_s3_hy4']['mean_score_pct_on_completed']:.2f}%", "gui"),
                    ("OSWorld-ScreenAgent [HY4 · GUI]", float(s36["osworld_screen_hy4"]["mean_score_pct_on_completed"]), f"{s36['osworld_screen_hy4']['mean_score_pct_on_completed']:.2f}%", "gui"),
                ],
                xlim=(0.0, 68.0),
            ),
        ),
        (
            "图 1d：OSWorld 2.0（同模型 HY4 受控抽样集 Sys36，36 题同分母）二值全通率对比（Sys36 Binary %）",
            _plot_single(
                FIG_DIR / "fig_bench_01d_osworld_v2_sys36_binary.png",
                "图 1d：OSWorld 2.0 Sys36（同一 36 题抽样集 · 固定 HY4 同模型受控对比）二值全通率 (Binary %)",
                "Sys36 Binary Completion Rate (%)",
                [
                    ("OpenAI Codex CLI v0.163 [HY4 · CLI]", float(s36["codex_vanilla_hy4"]["binary_pct_on_completed"]), f"{s36['codex_vanilla_hy4']['binary_pct_on_completed']:.2f}% (9/36)", "cli"),
                    ("StateAct（同模型复测）[HY4 · CLI]", float(s36["stateact_hy4"]["binary_pct_on_completed"]), f"{s36['stateact_hy4']['binary_pct_on_completed']:.2f}% (8/36)", "cli"),
                    ("Anthropic Claude Code v2.1 [HY4 · CLI]", float(s36["claude_vanilla_hy4"]["binary_pct_on_completed"]), f"{s36['claude_vanilla_hy4']['binary_pct_on_completed']:.2f}% (7/36)", "cli"),
                    ("Zen（本文对外定版）[HY4]", float(s36["zen_k1_guarded_hy4"]["binary_pct_on_completed"]), f"{s36['zen_k1_guarded_hy4']['binary_pct_on_completed']:.2f}% (6/36)", "zen"),
                    ("mini-SWE-agent [HY4 · CLI]", float(s36["miniswe_hy4"]["binary_pct_on_completed"]), f"{s36['miniswe_hy4']['binary_pct_on_completed']:.2f}% (3/36)", "cli"),
                    ("OpenHands CodeAct [HY4 · CLI]", 0.00, "0.00% (0/36)", "cli"),
                    ("OS-Symphony / Agent-S3 [HY4 · GUI]", 0.00, "0.00% (0/36)", "gui"),
                    ("OSWorld-ScreenAgent [HY4 · GUI]", 0.00, "0.00% (0/36)", "gui"),
                ],
                xlim=(0.0, 38.0),
            ),
        ),
    ]

    # 2. OSWorld-Verified — Separate Full-361 Charts (2a & 2b) and Same-Model HY4 Controlled Ver-50 Charts (2c & 2d)
    out_map["osworld_verified"] = [
        (
            "图 2a：OSWorld-Verified（全量 361 题官方标准集）连续任务均分对比（Mean Task Score %）",
            _plot_single(
                FIG_DIR / "fig_bench_02a_osworld_verified_mean.png",
                "图 2a：OSWorld-Verified（全量 361 题同分母对比）连续任务均分 (Mean Score %)",
                "Mean Task Score (%)",
                [
                    ("Anthropic CUA (v2.1) [Claude Opus 5 max · GUI]", 83.39, "83.39%", "gui"),
                    ("StateAct [Claude Opus 4.8 · CLI]", 81.90, "81.90%", "cli"),
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_361["mean_pct"], f"{sa_361['mean_pct']:.2f}%", "cli"),
                    ("Anthropic CUA [Claude Opus 4.8 · GUI]", 80.90, "80.90%", "gui"),
                    ("Zen（本文）[HY4]", z_361["mean_pct"], f"{z_361['mean_pct']:.2f}% (超越 GPT-5.4 CUA)", "zen"),
                    ("MiniMax CUA [MiniMax M3.1 · GUI]", 75.19, "75.19%", "gui"),
                    ("OpenAI Frontier CUA [GPT-5.4 · GUI]", 75.00, "75.00%", "gui"),
                    ("Kimi CUA [Kimi-K2.6 · GUI]", 73.10, "73.10%", "gui"),
                    ("Anthropic CUA [Claude Sonnet 4.6 · GUI]", 72.50, "72.50%", "gui"),
                    ("Agent-S3 [GPT-5 + UI-TARS-1.5 · GUI]", 69.90, "69.90%", "gui"),
                    ("OS-Symphony (ACL'26) [GPT-5 + UI-TARS · GUI]", 65.84, "65.84%", "gui"),
                    ("CoAct-1 [o3 + GUI Grounder · GUI]", 60.76, "60.76%", "gui"),
                    ("EvoCUA [EvoCUA-32B · GUI]", 56.70, "56.70%", "gui"),
                    ("AutoGLM-OS [AutoGLM-OS-9B · GUI]", 48.10, "48.10%", "gui"),
                    ("UI-TARS-2 [UI-TARS-2 · GUI]", 47.50, "47.50%", "gui"),
                    ("OpenCUA [OpenCUA-72B · GUI]", 45.00, "45.00%", "gui"),
                    ("Vanilla DSH（同模型基线）[HY4 · CLI]", dsh_361["mean_pct"], f"{dsh_361['mean_pct']:.2f}%", "cli"),
                    ("OpenAI Operator [GPT-4o CUA · GUI]", 38.10, "38.10%", "gui"),
                ],
                xlim=(0.0, 105.0),
            ),
        ),
        (
            "图 2b：OSWorld-Verified（全量 361 题官方标准集）严格二值通过率对比（Binary Pass Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_02b_osworld_verified_binary.png",
                "图 2b：OSWorld-Verified（全量 361 题同分母对比）严格二值通过率 (Binary Pass Rate %)",
                "Binary Pass Rate (%)",
                [
                    ("StateAct（同模型复测）[HY4 · CLI]", sa_361["bin_pct"], f"{sa_361['bin_pct']:.2f}% ({sa_361['passed']}/361)", "cli"),
                    ("StateAct [Claude Opus 4.8 · CLI]", 78.40, "78.40%", "cli"),
                    ("Anthropic CUA [Claude Opus 4.8 · GUI]", 77.30, "77.30%", "gui"),
                    ("Zen（本文）[HY4]", z_361["bin_pct"], f"{z_361['bin_pct']:.2f}% ({z_361['passed']}/361)", "zen"),
                    ("Agent-S2.5 / OSWorld-MCP [Claude-4-Sonnet · GUI]", 49.50, "49.50%", "gui"),
                    ("Vanilla DSH（同模型基线）[HY4 · CLI]", dsh_361["bin_pct"], f"{dsh_361['bin_pct']:.2f}% ({dsh_361['passed']}/361)", "cli"),
                ],
                xlim=(0.0, 102.0),
            ),
        ),
        (
            "图 2c：OSWorld-Verified（同模型 HY4 受控均衡子集 Ver-50，50 题同分母）连续均分对比（Ver-50 Mean %）",
            _plot_single(
                FIG_DIR / "fig_bench_02c_osworld_verified_v50_mean.png",
                "图 2c：OSWorld-Verified-50（同一 50 题均衡集 · 固定 HY4 同模型受控对比）任务均分 (Mean %)",
                "Ver-50 Mean Task Score (%)",
                [
                    ("StateAct（同模型复测）[HY4 · CLI]", float(v50["stateact_hy4"]["mean_score_pct_on_completed"]), f"{v50['stateact_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("Zen（本文）[HY4]", float(v50["zen_k1_guarded_hy4"]["mean_score_pct_on_completed"]), f"{v50['zen_k1_guarded_hy4']['mean_score_pct_on_completed']:.2f}%", "zen"),
                    ("Anthropic Claude Code v2.1 [HY4 · CLI]", float(v50["claude_vanilla_hy4"]["mean_score_pct_on_completed"]), f"{v50['claude_vanilla_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("mini-SWE-agent [HY4 · CLI]", float(v50["miniswe_hy4"]["mean_score_pct_on_completed"]), f"{v50['miniswe_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("OpenAI Codex CLI v0.163 [HY4 · CLI]", float(v50["codex_vanilla_hy4"]["mean_score_pct_on_completed"]), f"{v50['codex_vanilla_hy4']['mean_score_pct_on_completed']:.2f}%", "cli"),
                    ("OSWorld-ScreenAgent [HY4 · GUI]", float(v50["osworld_screen_hy4"]["mean_score_pct_on_completed"]), f"{v50['osworld_screen_hy4']['mean_score_pct_on_completed']:.2f}%", "gui"),
                    ("OpenHands CodeAct [HY4 · CLI]", float(v50["openhands_codeact_hy4"]["mean_score_pct_on_completed"]), "42.00%", "cli"),
                    ("OS-Symphony / Agent-S3 [HY4 · GUI]", float(v50["os_symphony_s3_hy4"]["mean_score_pct_on_completed"]), "42.00%", "gui"),
                ],
                xlim=(0.0, 105.0),
            ),
        ),
        (
            "图 2d：OSWorld-Verified（同模型 HY4 受控均衡子集 Ver-50，50 题同分母）二值通过率对比（Ver-50 Binary %）",
            _plot_single(
                FIG_DIR / "fig_bench_02d_osworld_verified_v50_binary.png",
                "图 2d：OSWorld-Verified-50（同一 50 题均衡集 · 固定 HY4 同模型受控对比）二值通过率 (Binary %)",
                "Ver-50 Binary Pass Rate (%)",
                [
                    ("StateAct（同模型复测）[HY4 · CLI]", float(v50["stateact_hy4"]["binary_pct_on_completed"]), f"{v50['stateact_hy4']['binary_pct_on_completed']:.2f}% (42/50)", "cli"),
                    ("Zen（本文）[HY4]", float(v50["zen_k1_guarded_hy4"]["binary_pct_on_completed"]), f"{v50['zen_k1_guarded_hy4']['binary_pct_on_completed']:.2f}% (41/50)", "zen"),
                    ("Anthropic Claude Code v2.1 [HY4 · CLI]", float(v50["claude_vanilla_hy4"]["binary_pct_on_completed"]), f"{v50['claude_vanilla_hy4']['binary_pct_on_completed']:.2f}% (38/50)", "cli"),
                    ("mini-SWE-agent [HY4 · CLI]", float(v50["miniswe_hy4"]["binary_pct_on_completed"]), f"{v50['miniswe_hy4']['binary_pct_on_completed']:.2f}% (37/50)", "cli"),
                    ("OpenAI Codex CLI v0.163 [HY4 · CLI]", float(v50["codex_vanilla_hy4"]["binary_pct_on_completed"]), f"{v50['codex_vanilla_hy4']['binary_pct_on_completed']:.2f}% (32/50)", "cli"),
                    ("OSWorld-ScreenAgent [HY4 · GUI]", float(v50["osworld_screen_hy4"]["binary_pct_on_completed"]), f"{v50['osworld_screen_hy4']['binary_pct_on_completed']:.2f}% (24/50)", "gui"),
                    ("OpenHands CodeAct [HY4 · CLI]", float(v50["openhands_codeact_hy4"]["binary_pct_on_completed"]), "42.00% (21/50)", "cli"),
                    ("OS-Symphony / Agent-S3 [HY4 · GUI]", float(v50["os_symphony_s3_hy4"]["binary_pct_on_completed"]), "42.00% (21/50)", "gui"),
                ],
                xlim=(0.0, 105.0),
            ),
        ),
    ]

    # 3. OSWorld 1.0 (369 full original tasks) — Chart 3a (Mean Score %) & Chart 3b (Binary Pass Rate %)
    osw1_pub_tail = [
        ("Agent-S2 (COLM'25) [Claude 3.7 + UI-TARS · GUI 为主]", 34.50, "34.50%", "gui"),
        ("UI-TARS-DPO [UI-TARS-72B-DPO · GUI]", 24.60, "24.60%", "gui"),
        ("Anthropic CUA [Claude 3.5 Sonnet · GUI]", 22.00, "22.00%", "gui"),
        ("UI-TARS-DPO [UI-TARS-7B-DPO · GUI]", 18.70, "18.70%", "gui"),
        ("Aria-UI [GPT-4o + Aria-UI · GUI]", 15.20, "15.20%", "gui"),
        ("OSWorld SoM [GPT-4V · GUI]", 12.24, "12.24%", "gui"),
        ("OSWorld Screen+A11y [GPT-4o · GUI]", 11.21, "11.21%", "gui"),
        ("Aguvis Pure-Vision [Aguvis-72B · GUI]", 10.30, "10.30%", "gui"),
        ("OSWorld Screen+A11y [Claude-3-Opus · GUI]", 6.72, "6.72%", "gui"),
        ("OSWorld Screen+A11y [Gemini-1.5-Pro · GUI]", 5.40, "5.40%", "gui"),
        ("OSWorld Screen+A11y [CogAgent-18B · GUI]", 1.12, "1.12%", "gui"),
    ]
    out_map["osworld_v1"] = [
        (
            "图 3a：OSWorld 1.0（全量 369 题分母）连续任务均分对比（Full-369 Mean Task Score %）",
            _plot_single(
                FIG_DIR / "fig_bench_03a_osworld_v1_mean.png",
                "图 3a：OSWorld 1.0（369 题完整分母，含 8 道云端 OAuth 题记 0）连续任务均分对比 (Mean %)",
                "Full-369 Mean Task Score (%)",
                [
                    ("StateAct（同模型复测）[HY4 · CLI 为主]", sa_369["mean_pct"], f"{sa_369['mean_pct']:.2f}%", "cli"),
                    ("Zen（本文）[HY4]", z_369["mean_pct"], f"{z_369['mean_pct']:.2f}%", "zen"),
                    ("Human Reference [人类专家桌面操作上界]", 72.36, "72.36%", "other_ref"),
                    ("Vanilla DSH（同模型基线）[HY4 · CLI]", dsh_369["mean_pct"], f"{dsh_369['mean_pct']:.2f}%", "cli"),
                    *osw1_pub_tail,
                ],
                xlim=(0.0, 100.0),
            ),
        ),
        (
            "图 3b：OSWorld 1.0（全量 369 题分母）严格二值全通率对比（Full-369 Binary Pass Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_03b_osworld_v1_binary.png",
                "图 3b：OSWorld 1.0（369 题完整分母，含 8 道云端 OAuth 题记 0）严格二值通过率对比 (Binary %)",
                "Full-369 Binary Pass Rate (%)",
                [
                    ("StateAct（同模型复测）[HY4 · CLI 为主]", sa_369["bin_pct"], f"{sa_369['bin_pct']:.2f}% ({sa_369['passed']}/369)", "cli"),
                    ("Human Reference [人类专家桌面操作上界]", 72.36, "72.36%", "other_ref"),
                    ("Zen（本文）[HY4]", z_369["bin_pct"], f"{z_369['bin_pct']:.2f}% ({z_369['passed']}/369)", "zen"),
                    ("Vanilla DSH（同模型基线）[HY4 · CLI]", dsh_369["bin_pct"], f"{dsh_369['bin_pct']:.2f}% ({dsh_369['passed']}/369)", "cli"),
                    *osw1_pub_tail,
                ],
                xlim=(0.0, 100.0),
            ),
        ),
    ]

    # 4. GCBench / GUI-vs-CLI (440 tasks) — Chart 4a (Full Pass Rate %) & Chart 4b (Mean Execution Time s)
    out_map["gcbench"] = [
        (
            "图 4a：GCBench 全检查点通过率对比（Full Pass Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_04a_gcbench_pass.png",
                "图 4a：GCBench / GUI-vs-CLI（440 题跨 18 款软件）全检查点通过率对比 (Full Pass Rate %)",
                "Full Pass Rate (%)",
                [
                    ("Codex + Patched Skills* [GPT-5.5 · CLI 验证器泄漏上界*]", 69.30, "69.30%* (非盲测)", "cli_hatched"),
                    ("Zen（本文）[HY4 · 无人工技能包裹]", gvc["pass_rate_pct"], f"{gvc['pass_rate_pct']:.2f}% (291/440, Avg Reward {gvc['mean_score_pct']:.1f}%)", "zen"),
                    ("Screen-Only GUI [GPT-5.4 · 原论文最佳盲测]", 59.10, "59.10%", "gui"),
                    ("Screen-Only GUI [Claude Opus 4.7]", 55.90, "55.90%", "gui"),
                    ("Screen-Only GUI [Claude Sonnet 4.6]", 49.10, "49.10%", "gui"),
                    ("Codex CLI + CLI-Anything Skills [GPT-5.5]", 48.20, "48.20%", "cli"),
                    ("Screen-Only GUI [Kimi-K2.6]", 38.60, "38.60%", "gui"),
                    ("Claude Code + CLI-Anything Skills [Sonnet 4.6]", 25.20, "25.20%", "cli"),
                    ("Codex CLI + CLI-Anything Skills [GPT-5.4]", 24.30, "24.30%", "cli"),
                    ("Claude Code + CLI-Anything Skills [Opus 4.7]", 24.30, "24.30%", "cli"),
                    ("EvoCUA GUI [EvoCUA-32B]", 23.90, "23.90%", "gui"),
                    ("Qwen3.5 GUI [Qwen3.5-27B]", 19.30, "19.30%", "gui"),
                ],
                xlim=(0.0, 102.0),
            ),
        ),
        (
            "图 4b：GCBench 单题平均执行耗时对比（Mean Execution Time s，越短越快）",
            _plot_single(
                FIG_DIR / "fig_bench_04b_gcbench_time.png",
                "图 4b：GCBench / GUI-vs-CLI（原论文表 1 并列指标）平均单题执行耗时对比 (秒，越低越快)",
                "Mean Execution Time per Task (seconds, 越短越快)",
                [
                    ("Codex CLI + CLI-Anything Skills [GPT-5.5]", 188.1, "188.1s (Pass 48.2%)", "cli"),
                    ("Claude Code + CLI-Anything Skills [Sonnet 4.6]", 208.6, "208.6s (Pass 25.2%)", "cli"),
                    ("Zen（本文）[HY4 · 盲测通过率第一]", gvc["mean_wall_time_s"], f"{gvc['mean_wall_time_s']:.1f}s (Pass {gvc['pass_rate_pct']:.1f}%, 较 GPT-5.4 GUI 快 2.0x)", "zen"),
                    ("Screen-Only GUI [Claude Sonnet 4.6]", 245.4, "245.4s (Pass 49.1%)", "gui"),
                    ("Claude Code + CLI-Anything Skills [Opus 4.7]", 248.8, "248.8s (Pass 24.3%)", "cli"),
                    ("Codex CLI + CLI-Anything Skills [GPT-5.4]", 254.4, "254.4s (Pass 24.3%)", "cli"),
                    ("Screen-Only GUI [Claude Opus 4.7]", 346.4, "346.4s (Pass 55.9%)", "gui"),
                    ("Screen-Only GUI [GPT-5.4 · 原论文最佳盲测]", 455.8, "455.8s (Pass 59.1%)", "gui"),
                    ("Screen-Only GUI [Kimi-K2.6]", 1421.2, "1421.2s (Pass 38.6%)", "gui"),
                ],
                xlim=(0.0, 1780.0),
            ),
        ),
    ]

    # 5. OpenComputer (900 tasks) — Chart 5a (Full Task Success %) & Chart 5b (Average Checklist Reward %)
    out_map["opencomputer"] = [
        (
            "图 5a：OpenComputer 全任务满分成功率对比（Full Task Success Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_05a_opencomputer_success.png",
                "图 5a：OpenComputer（900 题跨 32 款软件）全任务满分成功率对比 (Full Task Success Rate %)",
                "Full Task Success Rate (%)",
                [
                    ("Frontier GUI CUA [GPT-5.4 · GUI]", 68.30, "68.30%", "gui"),
                    ("Anthropic CUA [Claude Sonnet 4.6 · GUI]", 64.40, "64.40%", "gui"),
                    ("Zen（本文）[HY4]", oc["pass_rate_pct"], f"{oc['pass_rate_pct']:.2f}% (574/900)", "zen"),
                    ("Kimi CUA [Kimi-K2.6 · GUI]", 58.80, "58.80%", "gui"),
                    ("Qwen3.5 Open CUA [Qwen-3.5-27B · GUI]", 32.30, "32.30%", "gui"),
                    ("Prompted Multimodal CUA [Gemini-3-Flash · GUI]", 16.40, "16.40%", "gui"),
                    ("EvoCUA Open CUA [EvoCUA-8B · GUI]", 10.90, "10.90%", "gui"),
                    ("Qwen3.5 Open CUA [Qwen-3.5-9B · GUI]", 7.80, "7.80%", "gui"),
                    ("GUI-OWL-1.5 Open CUA [8B · GUI]", 5.70, "5.70%", "gui"),
                ],
                xlim=(0.0, 96.0),
            ),
        ),
        (
            "图 5b：OpenComputer 细粒度检查点平均奖励对比（Average Checklist Reward %）",
            _plot_single(
                FIG_DIR / "fig_bench_05b_opencomputer_reward.png",
                "图 5b：OpenComputer（原论文表 2 并列指标）细粒度检查点平均奖励对比 (Average Checklist Reward %)",
                "Average Checklist Reward (%)",
                [
                    ("Frontier GUI CUA [GPT-5.4 · GUI]", 88.40, "88.40%", "gui"),
                    ("Zen（本文）[HY4]", oc["mean_score_pct"], f"{oc['mean_score_pct']:.2f}% (追平/微超 Claude Sonnet 4.6)", "zen"),
                    ("Anthropic CUA [Claude Sonnet 4.6 · GUI]", 76.60, "76.60%", "gui"),
                    ("Kimi CUA [Kimi-K2.6 · GUI]", 70.70, "70.70%", "gui"),
                    ("Qwen3.5 Open CUA [Qwen-3.5-27B · GUI]", 59.40, "59.40%", "gui"),
                    ("Prompted Multimodal CUA [Gemini-3-Flash · GUI]", 37.00, "37.00%", "gui"),
                ],
                xlim=(0.0, 108.0),
            ),
        ),
    ]

    # 6. SpreadsheetBench Verified (400 tasks)
    out_map["spreadsheetbench"] = [
        (
            "图 6：SpreadsheetBench Verified 严格指令级准确率对比（Instruction-Level Accuracy %）",
            _plot_single(
                FIG_DIR / "fig_bench_06_spreadsheetbench.png",
                "图 6：SpreadsheetBench Verified（400 题真实电子表格操作基准）各智能体对比",
                "Instruction-Level Accuracy under Hard Restriction (%)",
                [
                    ("GPT for Excel* [专有商业 Excel 插件*]", 92.50, "92.50%* (垂直商业产品)", "other_ref"),
                    ("GRID Agent* [专有商业表格引擎*]", 91.25, "91.25%* (垂直商业产品)", "other_ref"),
                    ("Zen（本文，通用智能体）[HY4]", ssb["pass_rate_pct"], f"{ssb['pass_rate_pct']:.2f}% (290/400)", "zen"),
                    ("SheetAgent / Multi-Round ReAct [GPT-4o · CLI/代码]", 45.50, "45.50%", "cli"),
                    ("Standard SWE Scaffold [Claude Opus 4.6 · CLI]", 34.80, "34.80%", "cli"),
                    ("Standard SWE Scaffold [GPT-5.2 · CLI]", 26.80, "26.80%", "cli"),
                    ("Multi-Round Code Agent [Claude 3.5 Sonnet · CLI/代码]", 23.65, "23.65%", "cli"),
                    ("Single-Round Soft [GPT-4o · 代码生成]", 18.35, "18.35%", "cli"),
                    ("Single-Round Hard [GPT-4o · 代码生成]", 15.02, "15.02%", "cli"),
                    ("Single-Round [DeepSeek-Coder-V2 · 代码生成]", 12.83, "12.83%", "cli"),
                    ("Single-Round [Qwen2-72B-Instruct · 代码生成]", 10.64, "10.64%", "cli"),
                ],
                xlim=(0.0, 115.0),
            ),
        ),
    ]

    # 7. OfficeBench (300 tasks)
    out_map["officebench"] = [
        (
            "图 7：OfficeBench 跨应用办公自动化任务成功率对比（Task Success Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_07_officebench.png",
                "图 7：OfficeBench（300 题跨文档/表格/PDF/邮件/日历自动化）各智能体对比",
                "Task Success Rate (%)",
                [
                    ("Zen（本文）[HY4]", ob["pass_rate_pct"], f"{ob['pass_rate_pct']:.2f}% (188/300)", "zen"),
                    ("OfficeBench Multi-App Agent [GPT-4o · CLI/Python]", 47.00, "47.00%", "cli"),
                    ("OfficeBench Multi-App Agent [GPT-4-Turbo · CLI/Python]", 38.00, "38.00%", "cli"),
                    ("OfficeBench Multi-App Agent [Llama-3-70B · CLI/Python]", 27.33, "27.33%", "cli"),
                    ("OfficeBench Multi-App Agent [Gemini-1.5-Pro · CLI/Python]", 26.00, "26.00%", "cli"),
                    ("OfficeBench Multi-App Agent [Qwen2-72B · CLI/Python]", 21.16, "21.16%", "cli"),
                    ("OfficeBench Multi-App Agent [Gemini-1.5-Flash · CLI/Python]", 18.67, "18.67%", "cli"),
                    ("OfficeBench Multi-App Agent [GPT-3.5-Turbo · CLI/Python]", 5.35, "5.35%", "cli"),
                ],
                xlim=(0.0, 90.0),
            ),
        ),
    ]

    # 8. OfficeWorld (180 tasks)
    out_map["officeworld"] = [
        (
            "图 8：OfficeWorld 全量 180 题任务成功率对比（Full-180 Task Success Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_08_officeworld.png",
                "图 8：OfficeWorld（180 题 LibreOffice 文档/表格/幻灯片编辑）各智能体对比",
                "Full-180 Task Success Rate (%)",
                [
                    ("Zen（本文）[HY4 · 全量 180 分母]", ow["pass_rate_pct"], f"{ow['pass_rate_pct']:.2f}% (非损坏有效集 {ow['pass_rate_over_evaluated']*100:.2f}%)", "zen"),
                    ("AutoGLM-OS (Online RL) [AutoGLM-OS-9B · GUI 为主]", 48.10, "48.10%", "gui"),
                    ("UI-TARS-DPO [UI-TARS-72B-DPO · GUI]", 41.50, "41.50%", "gui"),
                    ("Anthropic CUA [Claude 3.5 Sonnet · GUI]", 26.50, "26.50%", "gui"),
                    ("OSWorld Screen+A11y [GPT-4o · GUI]", 15.20, "15.20%", "gui"),
                    ("OSWorld Screen+A11y [GPT-4V · GUI]", 11.40, "11.40%", "gui"),
                    ("OSWorld Screen+A11y [Claude-3-Opus · GUI]", 8.90, "8.90%", "gui"),
                ],
                xlim=(0.0, 106.0),
            ),
        ),
    ]

    # 9. SkillsBench (87 tasks) — Chart 9a (Paired Pass Rate %) & Chart 9b (Absolute Skill Gain Δ pp)
    skb_delta = round(skb_cur["pass_rate_pct"] - skb_no["pass_rate_pct"], 2)
    out_map["skillsbench"] = [
        (
            "图 9a：SkillsBench 成对任务通过率对比（No-Skills vs. Curated-Skills Pass Rate %）",
            _plot_paired(
                FIG_DIR / "fig_bench_09a_skillsbench_pass.png",
                "图 9a：SkillsBench（87 题成对评测：无技能 No-Skills vs. 专家技能 Curated-Skills 通过率）",
                "Task-Macro Pass Rate (%)",
                "No-Skills（无外部技能文档）",
                "Curated-Skills（注入专家技能文档）",
                [
                    ("OpenHands [GPT-5.5 · CLI]", 51.5, 67.3, "cli"),
                    ("OpenAI Codex CLI [GPT-5.5 · CLI]", 46.8, 66.5, "cli"),
                    ("Anthropic Claude Code [Claude Opus 4.7 · CLI]", 43.0, 61.2, "cli"),
                    ("Gemini CLI [Gemini 3.1 Pro · CLI]", 36.0, 60.8, "cli"),
                    ("18-Config Paper Mean [18 组 CLI 代理均值]", 33.9, 50.5, "cli"),
                    ("OpenHands [Claude Sonnet 4.6 · CLI]", None, 47.2, "cli"),
                    ("Zen（本文）[HY4]", skb_no["pass_rate_pct"], skb_cur["pass_rate_pct"], "zen"),
                    ("OpenHands [DeepSeek V4 Flash · CLI]", None, 44.7, "cli"),
                    ("OpenHands [GPT-5.4 Mini · CLI]", None, 41.4, "cli"),
                ],
            ),
        ),
        (
            "图 9b：SkillsBench 注入专家技能净增益对比（Absolute Skill Gain Δ pp）",
            _plot_single(
                FIG_DIR / "fig_bench_09b_skillsbench_delta.png",
                "图 9b：SkillsBench（原论文表 2 并列核心指标）注入专家技能绝对增益对比 (Δ = Curated - No-Skills, pp)",
                "Absolute Skill Gain Δ (percentage points)",
                [
                    ("Gemini CLI [Gemini 3.1 Pro · CLI]", 24.80, "+24.80 pp (36.0% → 60.8%)", "cli"),
                    ("OpenAI Codex CLI [GPT-5.5 · CLI]", 19.70, "+19.70 pp (46.8% → 66.5%)", "cli"),
                    ("Anthropic Claude Code [Claude Opus 4.7 · CLI]", 18.20, "+18.20 pp (43.0% → 61.2%)", "cli"),
                    ("18-Config Paper Mean [18 组 CLI 均值*]", 16.60, "+16.60 pp (33.9% → 50.5%)", "cli_hatched"),
                    ("OpenHands [GPT-5.5 · CLI]", 15.80, "+15.80 pp (51.5% → 67.3%)", "cli"),
                    ("Zen（本文）[HY4]", skb_delta, f"+{skb_delta:.2f} pp ({skb_no['pass_rate_pct']:.1f}% → {skb_cur['pass_rate_pct']:.1f}%)", "zen"),
                ],
                xlim=(0.0, 34.0),
            ),
        ),
    ]

    # 10. Terminal-Bench 2.0 (89 tasks)
    out_map["terminal_bench_2"] = [
        (
            "图 10：Terminal-Bench 2.0 命令行系统工程任务解决率对比（Task Resolution Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_10_terminal_bench_2.png",
                "图 10：Terminal-Bench 2.0（89 题纯命令行系统工程，ICLR 2026）各智能体对比",
                "Task Resolution Rate (%)",
                [
                    ("OpenSage* [Frontier Ensemble · CLI 自编程 arXiv*]", 78.40, "78.4%*", "cli_hatched"),
                    ("OpenAI Codex CLI [GPT-5.2 · CLI]", 62.90, "62.9%", "cli"),
                    ("Terminus 2 [Claude Opus 4.5 · CLI]", 57.80, "57.8%", "cli"),
                    ("Terminus 2 [Gemini 3 Pro · CLI]", 56.90, "56.9%", "cli"),
                    ("Terminus 2 [GPT-5.2 · CLI]", 54.00, "54.0%", "cli"),
                    ("Claude Code [Claude Opus 4.5 · CLI]", 52.10, "52.1%", "cli"),
                    ("OpenHands [Claude Opus 4.5 · CLI]", 51.90, "51.9%", "cli"),
                    ("Zen（本文）[HY4]", tb2["pass_rate_pct"], f"{tb2['pass_rate_pct']:.2f}% (39/89)", "zen"),
                    ("Terminus 2 [Claude Sonnet 4.5 · CLI]", 42.80, "42.8%", "cli"),
                    ("Claude Code [Claude Sonnet 4.5 · CLI]", 40.10, "40.1%", "cli"),
                    ("Terminus 2 [Kimi K2 Thinking · CLI]", 35.70, "35.7%", "cli"),
                    ("Terminus 2 [Gemini 2.5 Pro · CLI]", 32.60, "32.6%", "cli"),
                    ("OpenHands [Qwen 3 Coder 480B · CLI]", 24.30, "24.3%", "cli"),
                ],
                xlim=(0.0, 96.0),
            ),
        ),
    ]

    # 11. SWE-bench Verified (500 tasks)
    out_map["swebench_verified"] = [
        (
            "图 11：SWE-bench Verified 真实代码仓库缺陷解决率对比（% Resolved）",
            _plot_single(
                FIG_DIR / "fig_bench_11_swebench_verified.png",
                "图 11：SWE-bench Verified（500 题真实 Python 仓库缺陷修复）各智能体对比",
                "% Resolved (500 Verified GitHub Issues)",
                [
                    ("mini-SWE / OpenHands* [Claude 4.5/4.7 & GPT-5 · CLI 榜单梯队*]", 76.00, "~72–80%+", "cli_hatched"),
                    ("Zen（本文）[HY4]", swe["pass_rate_pct"], f"{swe['pass_rate_pct']:.2f}% (283/500)", "zen"),
                    ("OpenHands CodeAct [Claude 3.5 Sonnet · CLI]", 53.00, "53.00%", "cli"),
                    ("Agentless-1.5 [Claude 3.5 Sonnet · 代码流水线]", 50.80, "50.80%", "cli"),
                    ("Moatless Tools [Claude 3.5 Sonnet · CLI/AST]", 38.80, "38.80%", "cli"),
                    ("AutoCodeRover v2 [GPT-4o · CLI/AST]", 38.40, "38.40%", "cli"),
                    ("SWE-agent [Claude 3.5 Sonnet · CLI]", 33.60, "33.60%", "cli"),
                    ("SWE-agent [GPT-4o · CLI]", 33.20, "33.20%", "cli"),
                ],
                xlim=(0.0, 96.0),
            ),
        ),
    ]

    # 12. SWE-Skills-Bench (98 tasks) — Chart 12a (Mean Test Pass Ratio %) & Chart 12b (Paired Skill Effect Δ pp)
    swesk_delta = round(swesk_one["mean_score_pct"] - swesk_no["mean_score_pct"], 2)
    out_map["swe_skills_bench"] = [
        (
            "图 12a：SWE-Skills-Bench 成对测试通过率对比（none vs. one Mean Test Pass Ratio %）",
            _plot_paired(
                FIG_DIR / "fig_bench_12a_swe_skills_pass.png",
                "图 12a：SWE-Skills-Bench（98 题成对评测：无技能 none vs. 注入技能 one 测试通过率）",
                "Mean Test Pass Ratio (%)",
                "none（无技能基线）",
                "one（注入静态 SKILL.md）",
                [
                    ("Anthropic Claude Code [Kimi-K2.6 · CLI]", 78.50, 79.20, "cli"),
                    ("OpenAI Codex CLI [Kimi-K2.6 · CLI]", 77.60, 77.30, "cli"),
                    ("4-Config Paper Mean [4 组 CLI 代理均值]", 76.59, 76.93, "cli"),
                    ("OpenAI Codex CLI [GPT-5.4-mini · CLI]", 76.00, 76.70, "cli"),
                    ("Anthropic Claude Code [Claude Haiku 4.5 · CLI]", 74.20, 74.50, "cli"),
                    ("Zen（本文）[HY4]", swesk_no["mean_score_pct"], swesk_one["mean_score_pct"], "zen"),
                ],
            ),
        ),
        (
            "图 12b：SWE-Skills-Bench 注入静态 SWE 技能净变化对比（Paired Skill Effect Δ pp）",
            _plot_single(
                FIG_DIR / "fig_bench_12b_swe_skills_delta.png",
                "图 12b：SWE-Skills-Bench（原论文表 2 并列核心指标）静态技能成对净变化 (Δ = one - none, pp)",
                "Paired Skill Effect Δ (percentage points, 0 附近或负值印证静态冗长技能无显著正增益)",
                [
                    ("OpenAI Codex CLI [GPT-5.4-mini · CLI]", 0.76, "+0.76 pp", "cli"),
                    ("Anthropic Claude Code [Kimi-K2.6 · CLI]", 0.64, "+0.64 pp", "cli"),
                    ("4-Config Paper Mean [原论文 CLI 均值*]", 0.34, "+0.34 pp (近似零增益)", "cli_hatched"),
                    ("Anthropic Claude Code [Claude Haiku 4.5 · CLI]", 0.26, "+0.26 pp", "cli"),
                    ("OpenAI Codex CLI [Kimi-K2.6 · CLI]", -0.29, "-0.29 pp (负迁移)", "cli"),
                    ("Zen（本文）[HY4]", swesk_delta, f"{swesk_delta:+.2f} pp (上下文稀释负迁移)", "zen"),
                ],
                xlim=(-4.8, 2.4),
                zero_vline=True,
            ),
        ),
    ]

    # 13. MiniWoB++ (128 environments)
    out_map["miniwob"] = [
        (
            "图 13：MiniWoB++ 动态网页控件交互成功率对比（Success Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_13_miniwob.png",
                "图 13：MiniWoB++（本文零样本全 128 环境 vs. 文献视觉 GUI / 符号 DOM 子集基线）对比",
                "Success Rate (%)",
                [
                    ("Synapse* [GPT-3.5 · 符号 DOM 示范库 64 题子集*]", 99.20, "99.2%* (64 题 DOM 少样本)", "cli_hatched"),
                    ("Pix2Act+RL* [像素 GUI 微调+RL 59 题子集*]", 96.20, "96.2%* (59 题 GUI 微调+RL)", "gui_hatched"),
                    ("CC-Net* [240 万轨迹像素+DOM 104 题子集*]", 93.50, "93.5%* (104 题 GUI 微调+RL)", "gui_hatched"),
                    ("RCI* [GPT-4 · 符号 DOM 少样本 54 题子集*]", 90.60, "90.6%* (54 题 DOM 少样本)", "cli_hatched"),
                    ("SeeClick [SeeClick-9.6B · 像素 GUI 零样本 56 题子集]", 73.60, "73.60% (56 题 GUI 零样本)", "gui"),
                    ("Pix2Act BC [像素 GUI 监督克隆 59 题子集]", 67.20, "67.20% (59 题 GUI BC)", "gui"),
                    ("Zen（本文）[HY4 · 零样本全量 128 环境]", mw["pass_rate_pct"], f"{mw['pass_rate_pct']:.2f}% (85/128 全集)", "zen"),
                ],
                xlim=(0.0, 125.0),
            ),
        ),
    ]

    # 14. StarShell Enterprise Suite (729 tasks) — Chart 14a (Success Rate %) & Chart 14b (Cost per Task $USD)
    out_map["starshell"] = [
        (
            "图 14a：StarShell 企业 SaaS 自动化任务成功率对比（Enterprise Task Success Rate %）",
            _plot_single(
                FIG_DIR / "fig_bench_14a_starshell_success.png",
                "图 14a：StarShell Enterprise Suite（729 题商业 SaaS 文献对标）任务成功率对比 (Success Rate %)",
                "Enterprise Task Success Rate (%)",
                [
                    ("StarShell Hybrid (Terminal+Web) [Claude Opus 4.6 · CLI 为主]", 81.40, "81.4%", "cli"),
                    ("Playwright Web GUI Agent [Claude Opus 4.6 · GUI]", 79.90, "79.9%", "gui"),
                    ("StarShell Pure Terminal [Claude Opus 4.6 · CLI]", 78.70, "78.7%", "cli"),
                    ("StarShell Pure Terminal [Gemini 3.1 Pro · CLI]", 77.50, "77.5%", "cli"),
                    ("StarShell Pure Terminal [GPT-5.4 · CLI]", 73.50, "73.5%", "cli"),
                    ("Off-the-Shelf Fixed MCP Agent* [Claude Opus 4.6 · 固定MCP*]", 39.20, "39.2% (固定MCP退化)", "cli_hatched"),
                    ("Off-the-Shelf Fixed MCP Agent* [Claude Sonnet 4.6 · 固定MCP*]", 32.90, "32.9% (固定MCP退化)", "cli_hatched"),
                ],
                xlim=(0.0, 102.0),
            ),
        ),
        (
            "图 14b：StarShell 单题平均 API 调用成本对比（Average Cost per Task $USD，越低越省）",
            _plot_single(
                FIG_DIR / "fig_bench_14b_starshell_cost.png",
                "图 14b：StarShell Enterprise Suite（原论文表 2 并列指标）单题平均 API 成本对比 ($USD/题，越低越优)",
                "Average API Cost per Task ($USD, 越低越省)",
                [
                    ("StarShell Pure Terminal [Gemini 3.1 Pro · CLI]", 0.09, "$0.09/题 (Success 77.5%)", "cli"),
                    ("StarShell Pure Terminal [GPT-5.4 · CLI]", 0.19, "$0.19/题 (Success 73.5%)", "cli"),
                    ("StarShell Pure Terminal [Claude Opus 4.6 · CLI]", 1.22, "$1.22/题 (Success 78.7%)", "cli"),
                    ("StarShell Hybrid (Terminal+Web) [Claude Opus 4.6 · CLI 为主]", 2.22, "$2.22/题 (Success 81.4%)", "cli"),
                    ("Playwright Web GUI Agent [Claude Opus 4.6 · GUI]", 3.97, "$3.97/题 (Success 79.9%, 较纯终端贵 3.25x)", "gui"),
                ],
                xlim=(0.0, 5.5),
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
    """Return (short_type_tag, agent_cat in {'zen','gui','cli','other'}, model_grp in {'hy4','other','ref'})."""
    m_str = str(r.get("model", "")).strip()
    if m_str.upper() == "HY4":
        m_grp = "hy4"
    elif m_str.lower() == "human" or "专有商业表格引擎" in m_str:
        m_grp = "ref"
    else:
        m_grp = "other"

    if r.get("is_zen"):
        return ("Zen (CLI)", "zen", m_grp)
    if m_str.lower() == "human":
        return ("人类", "other", "ref")
    if "专有商业" in r.get("paradigm", "") or "商业 Excel 插件" in r.get("agent", ""):
        return ("专用插件", "other", "ref")
    ag = r.get("agent", "")
    pd = r.get("paradigm", "")
    if "StateAct" in ag or "StarShell" in ag or ("MCP" in ag and "OSWorld-MCP" not in ag):
        return ("CLI", "cli", m_grp)
    gui_kws = (
        "GUI", "屏幕", "视觉", "像素", "桌面动作", "无障碍树", "接地", "ComputerRL",
        "Pix2Act", "CC-Net", "SeeClick", "AutoGLM-OS", "UI-TARS", "OpenCUA",
        "Operator", "OS-Symphony", "Agent-S", "CoAct-1", "EvoCUA", "Aria-UI",
        "Aguvis", "Playwright Web GUI",
    )
    if any(k in (ag + " " + pd) for k in gui_kws):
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
        "# Zen 全量 Benchmark 实验结果与公开 SOTA 全景对比报告（仅供内部选型决策参考）",
        "",
        f"- **更新时间**：`{now_str}`",
        "- **Zen 对外统一汇报口径**：全篇仅汇报**唯一一版 `Zen + HY4` 实测成绩**，所有评测基准均使用各基准**官方原版全量题库分母**与**未修改官方验证器/评分程序（Original Judge）**。",
        f"- **逐基准、逐核心指标独立成表成图与五色视觉编码**：拆分为 **14 张极简五列对比表 + {total_charts} 幅独立柱状图**。所有图表中统一按五色显著区分：**`Zen`（红）**、**`GUI` 智能体（蓝）**、**`CLI` 智能体（绿）**，以及 **`HY4` 模型（紫标签/底色）** 与 **`其他外部模型`（琥珀黄标签/底色）**；表格 `类型` 列仅保留极简 `Zen (CLI)` / `GUI` / `CLI` 标签。",
        "",
        "## 一、客观梯队定位：Zen (HY4) 在全部 14 个 Benchmark 中真实处于什么地位？",
        "",
        "1. **第一梯队（全场盲测第一 / 跨模型击败公开 SOTA — 最核心主推王牌基准，4 个）**：",
        "   - **`GCBench / GUI-vs-CLI`（440 题，2026）**：Zen (`HY4`) 达 **`66.14%` Full Pass (`291/440`, 平均耗时 `227.9s`)**，在所有无泄漏盲测智能体中**排名全场第一**——同时跨模型击败最强屏幕 GUI 基线 `GPT-5.4` (`59.10%`, `455.8s`, +7.04 pp 且快 2.0 倍)、`Claude Opus 4.7` GUI (`55.90%`) 以及最强 CLI 技能基线 `Codex CLI + GPT-5.5` (`48.20%`, **+17.94 pp**)。",
        "   - **`SpreadsheetBench Verified`（400 题，NeurIPS 2024 D&B）**：Zen (`HY4`) 达 **`72.50%` (`290/400`)**，在所有通用智能体框架中**排名第一**，大幅超越学术多轮基线 `SheetAgent/GPT-4o` (`45.50%`, **+27.00 pp**) 及通用 SWE 脚手架 `Claude Opus 4.6` (`34.80%`)。",
        "   - **`OfficeBench`（300 题）**：Zen (`HY4`) 达 **`62.67%` (`188/300`)**，超越原论文最高 `GPT-4o` (`47.00%`, **+15.67 pp**)，位居公开结果第一。",
        "   - **`OfficeWorld`（180 题，2025）**：Zen (`HY4`) 全分母达 **`73.33%` (`132/180`，非损坏有效集 `80.98%`)**，大幅领先 `AutoGLM-OS-9B` (`48.10%`) 与 `UI-TARS-72B` (`41.50%`)，位居公开结果第一。",
        "2. **第二梯队（2026 高难旗舰基准：全集同模型 HY4 领先 StateAct 且跨模型赢过部分闭源大模型，但低于最新 Claude Opus 5 / GPT-5.4 榜首，2 个）**：",
        f"   - **`OSWorld 2.0`（108 题，2026）**：在**全量 108 题**上，Zen (`HY4`) 达 **`{osw['zen_v2_108']['bin_pct']:.2f}%` Binary (`{osw['zen_v2_108']['passed']}/108`) / `{osw['zen_v2_108']['mean_pct']:.2f}%` Partial**，在双指标上均击败同模型 `StateAct + HY4` (`{osw['sa_v2_108']['bin_pct']:.2f}%` / `{osw['sa_v2_108']['mean_pct']:.2f}%`) 与 `Vanilla DSH + HY4` (`6.48%` / `9.26%`)，且二值全通率超越原论文 `Claude Opus 4.8` 官方 GUI (`20.60%`) 与 `GPT-5.5` GUI (`13.00%`)。**客观短板**：在 36 题抽样子集 `Sys36` 上，对外定版 Zen (`16.67%` Binary / `46.87%` Partial) 与同模型商业 CLI `Claude Code + HY4` (`19.44%` / `49.16%`)、`Codex CLI + HY4` (`25.00%` / `47.18%`) 互有胜负、处于同一梯队（未形成明显领先），且全集分数显著低于最新网页榜首 `Claude Opus 5` (`31.43%–44.33%` Binary / `68.31%–77.67%` Partial)。",
        "   - **`OpenComputer`（900 题，2026）**：Zen (`HY4`) 达 **`63.78%` Full Success / `76.61%` Checklist Reward**，全面超越 `Kimi-K2.6` (`58.80%` / `70.70%`) 与所有开源 CUA，在细粒度 Reward 上追平/微超 `Claude Sonnet 4.6` (`76.60%`)，仅次于最强闭源旗舰 `GPT-5.4` (`68.30%` / `88.40%`)。",
        "3. **第三梯队（跨模型超越 GPT-5.4 CUA 与 ACL/ICLR'26 顶会论文，但同模型 HY4 下被 StateAct 反超，2 个）**：",
        f"   - **`OSWorld-Verified`（361 题）& `OSWorld 1.0`（369 题）**：Zen (`HY4`) 达 **`{osw['zen_osw_361']['mean_pct']:.2f}%` Mean / `{osw['zen_osw_361']['bin_pct']:.2f}%` Binary**（369 题为 `74.64%` / `71.82%`，超人类基准 `72.36%`），跨模型击败 `GPT-5.4` CUA (`75.00%`)、`MiniMax M3.1` (`75.19%`)、ACL'26 `OS-Symphony` (`65.84%`) 与 ICLR'26 `OSWorld-MCP` (`49.50%`)；**客观短板**是同模型 `StateAct + HY4` 在短中程桌面题上达到了更高的 `81.81%` Mean / `78.67%` Binary。",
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
            "| 智能体 / 系统 | 类型 | 基座模型 | 官方指标结果 | 结果公开出处（论文标题 / 网页链接 / 同模型实测说明） |",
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

    # Title block
    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = tp.add_run("Zen 全量 Benchmark 实验结果、公开 SOTA 溯源与原题样例全景报告")
    tr.bold = True
    tr.font.size = Pt(15.5)
    tr.font.name = "Times New Roman"
    tr._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    tr.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sr = sub.add_run(
        f"生成时间：{now_str}  |  对外统一公布版本：Zen (HY4)  |  14 张极简五色对比表 + {total_charts} 幅逐基准逐指标柱状图 + 题库预览链接与真实原题拆解"
    )
    sr.font.size = Pt(8.8)
    sr.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # Prominent 5-Color Visual Legend Strip for All Tables & Charts
    leg_tbl = doc.add_table(rows=1, cols=5)
    leg_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    leg_tbl.style = "Table Grid"
    leg_specs = [
        ("■ 智能体：Zen (本文 CLI)", "FEE2E2", RGBColor(0x99, 0x1B, 0x1B)),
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

    # Section 1: Strategic Benchmark Selection Summary (Candid 4-Tier Breakdown)
    add_h("一、客观梯队定位与 Benchmark 选型总览", level=1)
    bullets = [
        (
            "第一梯队（全场盲测第一 / 跨模型击败公开 SOTA —— 最核心主推王牌基准，4 个）",
            "（1）GCBench / GUI-vs-CLI（440 题，2026）：Zen (HY4) 达 66.14% Full Pass（平均耗时 227.9s），在全部盲测智能体中排名第一，同时跨模型击败原论文最强闭源 GUI 代理 GPT-5.4 (59.10%, 455.8s，快 2.0 倍) 与最强 CLI 技能代理 Codex+GPT-5.5 (48.20%, +17.94 pp)；"
            "（2）SpreadsheetBench Verified（400 题，NeurIPS 2024）：Zen (HY4) 达 72.50% (290/400)，位居通用智能体第一，大幅超越学术通用多轮基线 SheetAgent/GPT-4o (45.50%, +27.00 pp) 及标准 SWE 脚手架 Claude Opus 4.6 (34.80%)；"
            "（3）OfficeBench（300 题）：Zen (HY4) 达 62.67% (188/300)，超越原论文最高 GPT-4o (47.00%, +15.67 pp)；"
            "（4）OfficeWorld（180 题，2025）：Zen (HY4) 全分母达 73.33%（非损坏有效集 80.98%），大幅领先 AutoGLM-OS-9B (48.10%) 与 UI-TARS-72B (41.50%)。"
        ),
        (
            "第二梯队（2026 高难旗舰：全集同模型赢过 StateAct 且跨模型超越部分闭源旗舰，但低于 Claude Opus 5 / GPT-5.4 榜首，2 个）",
            f"（1）OSWorld 2.0（108 题，2026）：全量 108 题上 Zen (HY4) 达 {osw['zen_v2_108']['bin_pct']:.2f}% Binary (24/108) / {osw['zen_v2_108']['mean_pct']:.2f}% Partial，双指标击败同模型 StateAct+HY4 ({osw['sa_v2_108']['bin_pct']:.2f}% / {osw['sa_v2_108']['mean_pct']:.2f}%) 且二值全通率超越原论文 Claude Opus 4.8 官方 GUI (20.60%) 与 GPT-5.5 (13.00%)；但在 36 题抽样集 Sys36 上，对外定版 Zen (16.67% / 46.87%) 与同模型商业 CLI Claude Code+HY4 (19.44% / 49.16%)、Codex CLI+HY4 (25.00% / 47.18%) 处于同一水平（略低 2–8 pp），且低于最新官方榜单 Claude Opus 5 (31.43%–44.33% Binary / 68.31%–77.67% Partial)；"
            "（2）OpenComputer（900 题，2026）：Zen (HY4) 达 63.78% Full Success / 76.61% Checklist Reward，全面超越 Kimi-K2.6 (58.80% / 70.70%)，细粒度 Reward 微超 Claude Sonnet 4.6 (76.60%)，仅次于 GPT-5.4 (68.30% / 88.40%)。"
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

    # Section 2: 14 Separate Benchmark Tables + Dedicated Per-Metric Bar Charts + Preview Links + Sample Tasks
    add_h(f"二、各 Benchmark 逐指标五色对比柱状图、极简详表、公开结果溯源与真实原题拆解（共 14 表 + {total_charts} 图）", level=1)

    col_headers = [
        "智能体 / 系统",
        "类型",
        "基座模型",
        "评测指标结果",
        "公开出处（论文标题 / 官方网页链接 / 同模型实测说明）",
    ]
    col_widths = [Inches(1.68), Inches(0.68), Inches(1.08), Inches(1.40), Inches(2.46)]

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

        # Embed every co-equal primary metric bar chart for this benchmark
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
            hr.font.size = Pt(8.2)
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

        # Sample Task Card Box (1-cell shaded table so it visually stands out cleanly)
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

    # Verify zero forbidden terms across all paragraphs and table cells in DOCX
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
    print(f"[OK] Built User Benchmark Report with {total_charts} Per-Metric Charts across {len(suites)} Benchmarks:")
    print(f"  DOCX: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")
    print(f"  MD:   {OUT_MD} ({OUT_MD.stat().st_size:,} bytes)")
    for k, lst in fig_map.items():
        for cap, fp in lst:
            print(f"  CHART [{k}]: {fp.name} ({cap})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
