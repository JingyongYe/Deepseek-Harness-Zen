#!/usr/bin/env python3
"""Generate Publication Figures (English PDF/PNG + Chinese PNG) for the 1216 New Zen Agent Paper.

All figures follow the new problem-driven narrative:
  - Problem 1: Tool Overload & Stateless Fragmentation -> Project (Two-Tier Prioritized Tool Projection)
  - Problem 2: Long-Horizon Context Flooding & Forgetting -> Anchor (Noise-Bounded Context & Fact/Plan Anchoring)
  - Problem 3: Silent Execution Defects & Premature Exit -> Verify (Deliverable Health Check & Clean-Context Audit)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch
import matplotlib.pyplot as plt
import numpy as np

REPO = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
SUB_DIR = REPO / "timeline-task/1216newsubmission"
LATEX_FIG_DIR = SUB_DIR / "acl2027-latex/figures"
DOC_FIG_DIR = SUB_DIR / "figures"
HY4_BASELINES = REPO / "timeline-task/1210-benchmark/runs_hy4_baselines"


def _set_font(zh: bool = False) -> None:
    if zh:
        plt.rcParams["font.sans-serif"] = [
            "Noto Sans CJK SC", "Noto Sans CJK JP", "SimHei", "WenQuanYi Zen Hei", "DejaVu Sans"
        ]
    else:
        plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Helvetica"]
    plt.rcParams["axes.unicode_minus"] = False


def _box(
    ax: Any, x: float, y: float, w: float, h: float, title: str, body: str,
    fc: str, ec: str, tc: str, title_fs: float = 8.8, body_fs: float = 7.6, lw: float = 1.25
) -> None:
    p = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.018",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3
    )
    ax.add_patch(p)
    ax.text(x + 0.016, y + h - 0.032, title, fontsize=title_fs, fontweight="bold", color=tc, va="top", ha="left", zorder=4)
    ax.text(x + 0.016, y + h - 0.088, body, fontsize=body_fs, color="#1E293B", va="top", ha="left", linespacing=1.26, zorder=4)


def _arrow(ax: Any, x1: float, y1: float, x2: float, y2: float, col: str = "#475569", lw: float = 1.4) -> None:
    arr = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=12, linewidth=lw, color=col, zorder=4)
    ax.add_patch(arr)


def build_fig1_overview(zh: bool = False) -> tuple[Path, Path | None]:
    _set_font(zh)
    fig = plt.figure(figsize=(12.6, 4.4), dpi=300)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.32, 1.0], wspace=0.18)

    # Panel (a): 3 Core Bottlenecks -> Project / Anchor / Verify
    ax0 = fig.add_subplot(gs[0, 0])
    ax0.set_xlim(0, 1)
    ax0.set_ylim(0, 1)
    ax0.axis("off")

    if not zh:
        ax0.set_title("(a) Three Core Agent Bottlenecks and Zen Agent Design", fontsize=10.2, fontweight="bold", pad=6)
        probs = [
            ("1. Tool Overload & Statelessness",
             "100+ flat tools / SKILL.md dilute focus;\nstateless calls reset live app sessions.",
             "Project: Two-Tier Tool Hierarchy",
             "6 core tools (incl. pin_fact, update_plan)\n+ persistent sessions & protective edits."),
            ("2. Context Flooding & Forgetting",
             "Verbose logs & stack traces flood prompt;\nsummarization drops rules & skips steps.",
             "Anchor: Noise-Bounded Anchoring",
             "Turn-0 scan + 12K paginated decay\n+ verbatim fact & plan re-injection."),
            ("3. Silent Defects & Early Exit",
             "Exit code 0 hides blank formula caches\nor draft web forms; self-chat has bias.",
             "Verify: Pre-Submission Guard",
             "Deliverable health check + clean-context\nrequirement audit with tx rollback."),
        ]
    else:
        ax0.set_title("(a) 智能体三大核心瓶颈与 Zen Agent 对应机制", fontsize=10.2, fontweight="bold", pad=6)
        probs = [
            ("瓶颈 1：工具数量爆炸与无状态碎片化",
             "上百个扁平工具与冗长技能文档稀释注意力；\n无状态调用反复重置浏览器与软件运行会话。",
             "Project：两级优先级工具投射",
             "顶层仅暴露 6 个高频核心工具（含事实/计划工具）\n+ 底层按需会话守护、内容摘要与保护性编辑。"),
            ("瓶颈 2：长程上下文噪声淹没与信息遗忘",
             "海量终端报错与日志冲垮窗口；常规摘要压缩\n极易丢失早期约束条件并导致跳步偏离计划。",
             "Anchor：抗噪裁剪与免压缩锚定",
             "初始环境预感知 + 12K 首尾分页预览与陈旧输出衰减\n+ 压缩时原样重注入 pin_fact 与 update_plan。"),
            ("瓶颈 3：隐性执行缺陷与过早结束",
             "退出码为 0 掩盖未重算公式、未提交网页草稿\n及遗漏子目标；原上下文自省易陷入确认偏见。",
             "Verify：双阶段提交前自检保护",
             "自动化产物健康巡检 + 独立干净上下文逐项核对\n原始指令与锚定清单（异常时快照自动回滚）。"),
        ]

    ys = [0.68, 0.35, 0.02]
    for (pt, pb, st, sb), y0 in zip(probs, ys):
        _box(ax0, 0.01, y0, 0.45, 0.285, pt, pb, "#FEF2F2", "#DC2626", "#991B1B", title_fs=8.0, body_fs=7.1)
        _arrow(ax0, 0.468, y0 + 0.142, 0.522, y0 + 0.142, col="#334155", lw=1.5)
        _box(ax0, 0.53, y0, 0.46, 0.285, st, sb, "#EFF6FF", "#2563EB", "#1E40AF", title_fs=8.1, body_fs=7.1)

    # Panel (b): Closing CLI vs GUI gap across 4 complete benchmarks
    ax1 = fig.add_subplot(gs[0, 1])
    if not zh:
        ax1.set_title("(b) CLI Agent Surpassing Prior CLI & Strong GUI Baselines", fontsize=10.0, fontweight="bold", pad=8)
        cats = ["OSWorld 2.0\n(108 Binary)", "OpenComputer\n(900 Tasks)", "GCBench\n(440 Tasks)", "OfficeWorld\n(180 Tasks)"]
        l1, l2, l3 = "Prior CLI / Skill Agent (HY4)", "Strong Published GUI Baseline", "Zen Agent (CLI, HY4)"
        ylabel = "Official Full-Benchmark Score (%)"
    else:
        ax1.set_title("(b) Zen Agent 在完整基准上全面超越现有 CLI 与强力 GUI 基线", fontsize=10.0, fontweight="bold", pad=8)
        cats = ["OSWorld 2.0\n(108 题二值)", "OpenComputer\n(900 题全集)", "GCBench\n(440 题全集)", "OfficeWorld\n(180 题全集)"]
        l1, l2, l3 = "现有 CLI / 技能代理 (同模型 HY4)", "公开论文强力 GUI 基线", "Zen Agent (本文 CLI, HY4)"
        ylabel = "官方全量题库得分 (%)"

    # Load live HY4 numbers where completed
    gvc_cli_hy4 = 25.45
    ow_cli_hy4 = 52.22
    oc_sf = HY4_BASELINES / "opencomputer/codex_cli_anything_hy4/summary.json"
    oc_cli_val = 29.89
    if oc_sf.is_file():
        d = json.loads(oc_sf.read_text())
        if int(d.get("completed_records", 0)) >= 900:
            oc_cli_val = float(d["pass_rate_pct"])

    cli_vals = [19.44, oc_cli_val, gvc_cli_hy4, ow_cli_hy4]
    gui_vals = [20.60, 58.80, 59.10, 43.30]  # Opus 4.8 GUI, Kimi-K2.6 GUI, GPT-5.4 GUI, ComputerRL RL GUI
    zen_vals = [22.22, 63.78, 66.14, 73.33]

    x = np.arange(len(cats))
    w = 0.25
    b1 = ax1.bar(x - w, cli_vals, width=w, color="#10B981", edgecolor="#064E3B", linewidth=0.9, label=l1, zorder=3)
    b2 = ax1.bar(x, gui_vals, width=w, color="#3B82F6", edgecolor="#1E3A8A", linewidth=0.9, label=l2, zorder=3)
    b3 = ax1.bar(x + w, zen_vals, width=w, color="#DC2626", edgecolor="#7F1D1D", linewidth=1.1, label=l3, zorder=3)

    for bars, col in [(b1, "#065F46"), (b2, "#1E40AF"), (b3, "#991B1B")]:
        for bar in bars:
            v = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, v + 1.2, f"{v:.1f}", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=col)

    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=8.2)
    ax1.set_ylim(0, 86)
    ax1.set_ylabel(ylabel, fontsize=8.8, fontweight="bold")
    ax1.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper left", fontsize=7.4, frameon=True, facecolor="white", framealpha=0.94)

    if not zh:
        pdf_p = LATEX_FIG_DIR / "fig1_overview_1216.pdf"
        png_p = DOC_FIG_DIR / "fig1_overview_1216_en.png"
        fig.savefig(pdf_p, bbox_inches="tight", pad_inches=0.08)
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, pdf_p
    else:
        png_p = DOC_FIG_DIR / "fig1_overview_1216_zh.png"
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, None


def build_fig2_architecture(zh: bool = False) -> tuple[Path, Path | None]:
    _set_font(zh)
    fig, ax = plt.subplots(figsize=(12.2, 3.85), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    if not zh:
        ax.set_title("Zen Agent Closed-Loop Architecture: Project — Anchor — Verify", fontsize=10.8, fontweight="bold", pad=6)
        _box(
            ax, 0.01, 0.12, 0.305, 0.80,
            "1. PROJECT (Prioritized Tool Space)",
            "Tier-1 Core Interface (Always Visible, 6 Tools):\n"
            " • bash: general shell & script execution\n"
            " • zen_ctl: unified environment entry point\n"
            " • view_image: on-demand visual & grid check\n"
            " • pin_fact / update_plan / ask_user:\n"
            "   elevated cognitive & clarification tools\n\n"
            "Tier-2 On-Demand Domain Substrates:\n"
            " • Persistent browser daemon (live sessions)\n"
            " • Structured file & page content summaries\n"
            " • Protective edits (keep styles & formulas)",
            "#EFF6FF", "#2563EB", "#1E3A8A", title_fs=8.6, body_fs=7.35
        )
        _box(
            ax, 0.348, 0.12, 0.315, 0.80,
            "2. ANCHOR (Long-Horizon Context)",
            "Turn-0 Environment Pre-Staging:\n"
            " • Upfront index of workspace files, open\n"
            "   browser tabs, and local mail/services\n\n"
            "Ingress & Sliding-Window Noise Control:\n"
            " • 12K-char output cap (6K head + 6K tail)\n"
            "   with on-demand paginated inspection\n"
            " • Decay outputs >18 turns & images >3 frames\n\n"
            "Compaction-Proof Anchoring (>65K tok):\n"
            " • Digest old actions, re-inject pin_fact,\n"
            "   update_plan & modified files verbatim",
            "#ECFDF5", "#059669", "#065F46", title_fs=8.6, body_fs=7.35
        )
        _box(
            ax, 0.695, 0.12, 0.295, 0.80,
            "3. VERIFY (Pre-Submission Guard)",
            "Stage A — Deliverable Health Check:\n"
            " • Detect 0-byte or corrupted archives\n"
            " • Flag uncomputed spreadsheet formulas\n"
            " • Warn on open apps holding config locks\n"
            "   and flush pending browser state\n\n"
            "Stage B — Clean-Context Audit & Rollback:\n"
            " • Fresh-prompt check against instruction,\n"
            "   pinned facts, and plan checklist\n"
            " • Out-of-workspace snapshot (tx) rolls\n"
            "   back any defect-inducing repair",
            "#FEF2F2", "#DC2626", "#991B1B", title_fs=8.6, body_fs=7.35
        )
        foot = "Closed Execution Loop: Focused Tool Selection (Project)  →  Noise-Free Memory & Plan Continuity (Anchor)  →  Verified Deliverable Commit (Verify)"
    else:
        ax.set_title("Zen Agent 闭环架构：优先级工具投射（Project）— 上下文锚定（Anchor）— 提交前验证（Verify）", fontsize=10.6, fontweight="bold", pad=6)
        _box(
            ax, 0.01, 0.12, 0.305, 0.80,
            "1. Project（两级优先级工具空间组织）",
            "第一层：顶层常驻核心接口（固定 6 个高优工具）\n"
            " • bash：通用命令与脚本计算执行\n"
            " • zen_ctl：结构化环境交互统一入口\n"
            " • view_image：按需静态渲染与标尺网格检查\n"
            " • pin_fact / update_plan / ask_user：\n"
            "   提至最高优先级的关键事实、计划与澄清工具\n\n"
            "第二层：按需发现的领域状态操作（隐藏于入口后）\n"
            " • 常驻浏览器守护进程（跨步保持登录与表单会话）\n"
            " • 文档/表格/网页结构化内容摘要读取\n"
            " • 保护性定向编辑（自动保持母版样式与公式重算）",
            "#EFF6FF", "#2563EB", "#1E3A8A", title_fs=8.5, body_fs=7.3
        )
        _box(
            ax, 0.348, 0.12, 0.315, 0.80,
            "2. Anchor（长程上下文抗噪与关键信息锚定）",
            "初始环境预感知（Turn-0 Pre-Staging）：\n"
            " • 执行前自动扫描工作区文件、已打开网页标签\n"
            "   及本地邮件/服务映射，避免盲目试探污染历史\n\n"
            "输出截断分页预览与滑动窗口衰减：\n"
            " • 单次超长输出按 12K 字符首尾预览截断并支持分页\n"
            " • 自动折叠 18 步之前的陈旧工具输出与旧图像帧\n\n"
            "免压缩关键信息与计划锚定（超 65K 触发）：\n"
            " • 历史动作浓缩为简明摘要，同时将 pin_fact、\n"
            "   update_plan 清单与已改文件集原样重注入上下文",
            "#ECFDF5", "#059669", "#065F46", title_fs=8.5, body_fs=7.3
        )
        _box(
            ax, 0.695, 0.12, 0.295, 0.80,
            "3. Verify（双阶段提交前自检与回滚保护）",
            "阶段 A —— 交付产物自动化健康巡检：\n"
            " • 检测空文件、损坏归档与未重算的表格公式缓存\n"
            " • 检测未关闭软件的配置文件写锁并同步浏览器会话\n\n"
            "阶段 B —— 独立干净上下文需求审计与快照回滚：\n"
            " • 脱离冗长执行历史，在干净上下文中对照原始指令、\n"
            "   已固定关键事实与计划清单逐项核验完成度\n"
            " • 工作区外事务快照（tx）保护：若修复动作引入\n"
            "   新结构异常则自动无损回滚",
            "#FEF2F2", "#DC2626", "#991B1B", title_fs=8.5, body_fs=7.3
        )
        foot = "闭环协同流：降低工具选择负担（Project） →  阻断长程噪声淹没与目标遗忘（Anchor） →  消除隐性交付缺陷（Verify）"

    _arrow(ax, 0.318, 0.52, 0.345, 0.52, col="#1E40AF", lw=1.8)
    _arrow(ax, 0.666, 0.52, 0.692, 0.52, col="#065F46", lw=1.8)
    ax.text(0.5, 0.035, foot, ha="center", va="center", fontsize=8.0, fontweight="bold", color="#334155")

    if not zh:
        pdf_p = LATEX_FIG_DIR / "fig2_architecture_1216.pdf"
        png_p = DOC_FIG_DIR / "fig2_architecture_1216_en.png"
        fig.savefig(pdf_p, bbox_inches="tight", pad_inches=0.08)
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, pdf_p
    else:
        png_p = DOC_FIG_DIR / "fig2_architecture_1216_zh.png"
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, None


def build_fig3_main_results(zh: bool = False) -> tuple[Path, Path | None]:
    _set_font(zh)
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(12.2, 4.15), dpi=300)
    plt.subplots_adjust(wspace=0.44)

    # Left: GCBench (440 tasks, ascending order top-to-bottom)
    gvc_items = [
        ("Qwen3.5-27B (GUI)", 19.30, "gui"),
        ("EvoCUA-32B (GUI)", 23.90, "gui"),
        ("Claude Code + Skills (Opus 4.7)", 24.30, "cli"),
        ("Codex CLI + Skills (GPT-5.4)", 24.30, "cli"),
        ("Claude Code + Skills (Sonnet 4.6)", 25.20, "cli"),
        ("Codex CLI + Skills (HY4, Ours Run)", 25.45, "cli_hy4"),
        ("Kimi-K2.6 (Screen GUI)", 38.60, "gui"),
        ("Codex CLI + Skills (GPT-5.5)", 48.20, "cli"),
        ("Claude Sonnet 4.6 (Screen GUI)", 49.10, "gui"),
        ("Claude Opus 4.7 (Screen GUI)", 55.90, "gui"),
        ("GPT-5.4 (Best Screen GUI)", 59.10, "gui"),
        ("Zen Agent (HY4)", 66.14, "zen"),
    ]
    colors = {"gui": "#3B82F6", "cli": "#10B981", "cli_hy4": "#047857", "zen": "#DC2626"}
    edges = {"gui": "#1E3A8A", "cli": "#064E3B", "cli_hy4": "#5B21B6", "zen": "#7F1D1D"}

    y0 = np.arange(len(gvc_items))
    for i, (lbl, val, k) in enumerate(gvc_items):
        ax0.barh(y0[i], val, height=0.66, color=colors[k], edgecolor=edges[k], linewidth=1.3 if k in ("zen", "cli_hy4") else 0.8, zorder=3)
        ax0.text(val + 0.9, y0[i], f"{val:.2f}%", va="center", ha="left", fontsize=7.3, fontweight="bold" if k in ("zen", "cli_hy4") else "normal", color=edges[k])
    ax0.set_yticks(y0)
    ax0.set_yticklabels([x[0] for x in gvc_items], fontsize=7.6)
    ax0.invert_yaxis()
    ax0.set_xlim(0, 80)
    ax0.grid(axis="x", linestyle="--", alpha=0.45, zorder=0)
    ax0.spines["top"].set_visible(False)
    ax0.spines["right"].set_visible(False)
    if not zh:
        ax0.set_title("(a) GCBench (All 440 Tasks across 18 Apps)", fontsize=9.8, fontweight="bold")
        ax0.set_xlabel("Full Pass Rate (%)", fontsize=8.6, fontweight="bold")
    else:
        ax0.set_title("(a) GCBench（全量 440 题跨 18 款真实桌面软件）", fontsize=9.8, fontweight="bold")
        ax0.set_xlabel("全检查点通过率 Full Pass Rate (%)", fontsize=8.6, fontweight="bold")

    # Right: OSWorld 2.0 (108 Long-Horizon Tasks, Official Primary Metric Binary %)
    osw2_items = [
        ("Qwen 3.7-Plus (Official GUI)", 2.80, "gui"),
        ("Kimi 2.6 (Official GUI)", 4.60, "gui"),
        ("MiniMax M3 (Official GUI)", 4.60, "gui"),
        ("DeepSeek-Harness (HY4)", 6.48, "cli_hy4"),
        ("Claude Sonnet 4.6 (Official GUI)", 8.30, "gui"),
        ("StateAct (Claude Sonnet 4.6)", 11.10, "cli"),
        ("GPT-5.5 (Official GUI)", 13.00, "gui"),
        ("Bash-Only CLI (Claude Opus 4.8)", 15.70, "cli"),
        ("Claude Opus 4.7 (Official GUI)", 18.20, "gui"),
        ("StateAct* (HY4, Same-Model)", 19.44, "cli_hy4"),
        ("Claude Opus 4.8 (Best Paper GUI)", 20.60, "gui"),
        ("Zen Agent (HY4)", 22.22, "zen"),
    ]
    y1 = np.arange(len(osw2_items))
    for i, (lbl, val, k) in enumerate(osw2_items):
        ax1.barh(y1[i], val, height=0.66, color=colors[k], edgecolor=edges[k], linewidth=1.3 if k in ("zen", "cli_hy4") else 0.8, zorder=3)
        ax1.text(val + 0.4, y1[i], f"{val:.2f}%", va="center", ha="left", fontsize=7.3, fontweight="bold" if k in ("zen", "cli_hy4") else "normal", color=edges[k])
    ax1.set_yticks(y1)
    ax1.set_yticklabels([x[0] for x in osw2_items], fontsize=7.6)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 29.0)
    ax1.grid(axis="x", linestyle="--", alpha=0.45, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    if not zh:
        ax1.set_title("(b) OSWorld 2.0 (All 108 Long-Horizon Workflows)", fontsize=9.8, fontweight="bold")
        ax1.set_xlabel("Binary Completion Rate (%)", fontsize=8.6, fontweight="bold")
        leg = [
            Patch(facecolor="#DC2626", edgecolor="#7F1D1D", label="Zen Agent (HY4)"),
            Patch(facecolor="#047857", edgecolor="#5B21B6", label="Same-Model CLI Baseline (HY4)"),
            Patch(facecolor="#10B981", edgecolor="#064E3B", label="Published CLI Baseline"),
            Patch(facecolor="#3B82F6", edgecolor="#1E3A8A", label="Published GUI Baseline"),
        ]
    else:
        ax1.set_title("(b) OSWorld 2.0（全量 108 道长程跨应用工作流）", fontsize=9.8, fontweight="bold")
        ax1.set_xlabel("官方主指标：严格二值全通率 Binary (%)", fontsize=8.6, fontweight="bold")
        leg = [
            Patch(facecolor="#DC2626", edgecolor="#7F1D1D", label="Zen Agent (本文, HY4)"),
            Patch(facecolor="#047857", edgecolor="#5B21B6", label="同基座 CLI 对照 (HY4)"),
            Patch(facecolor="#10B981", edgecolor="#064E3B", label="公开论文 CLI 基线"),
            Patch(facecolor="#3B82F6", edgecolor="#1E3A8A", label="公开论文 GUI 基线"),
        ]
    fig.legend(handles=leg, loc="lower center", bbox_to_anchor=(0.5, -0.06), ncol=4, fontsize=7.8, frameon=True)

    if not zh:
        pdf_p = LATEX_FIG_DIR / "fig3_main_results_1216.pdf"
        png_p = DOC_FIG_DIR / "fig3_main_results_1216_en.png"
        fig.savefig(pdf_p, bbox_inches="tight", pad_inches=0.08)
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, pdf_p
    else:
        png_p = DOC_FIG_DIR / "fig3_main_results_1216_zh.png"
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, None


def build_fig4_mechanism(zh: bool = False) -> tuple[Path, Path | None]:
    _set_font(zh)
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(12.0, 3.65), dpi=300)
    plt.subplots_adjust(wspace=0.28)

    # Panel (a): OSWorld 2.0 (108 Long-Horizon Tasks) Score Strata under Fixed HY4
    systems = ["DeepSeek-Harness\n(HY4)", "StateAct*\n(HY4)", "Zen Agent\n(HY4)"]
    full_100 = np.array([7, 21, 24])
    near_70 = np.array([1, 19, 24])
    mid_prog = np.array([8, 16, 23])
    zero_nonvis = np.array([87, 47, 32])
    vis_blk = np.array([5, 5, 5])

    x = np.arange(len(systems))
    w = 0.46
    if not zh:
        lbls = [
            "100% Completed (C=1.0)",
            "Near-Complete [0.70, 1.0)",
            "Partial Progress (0, 0.70)",
            "Non-Visual Zero (Drift/Forgot)",
            "Live 3D/OpenGL Blocked (5)",
        ]
        ax0.set_title("(a) Long-Horizon Drift Reduction on OSWorld 2.0 (108 Tasks)", fontsize=9.6, fontweight="bold")
        ax0.set_ylabel("Number of Tasks (Total = 108)", fontsize=8.5, fontweight="bold")
    else:
        lbls = [
            "100% 满分完成 (C=1.0)",
            "高完成度区间 [0.70, 1.0)",
            "部分推进区间 (0, 0.70)",
            "非视觉零分（长程遗忘/失步）",
            "实时 3D/渲染硬件受限 (5 题)",
        ]
        ax0.set_title("(a) OSWorld 2.0（108 题）长程失步与零分率显著下降", fontsize=9.6, fontweight="bold")
        ax0.set_ylabel("任务数量（总计 108 题）", fontsize=8.5, fontweight="bold")

    cols = ["#DC2626", "#F97316", "#FBBF24", "#94A3B8", "#CBD5E1"]
    stacks = [full_100, near_70, mid_prog, zero_nonvis, vis_blk]
    bottom = np.zeros(len(systems))
    for arr, lb, c in zip(stacks, lbls, cols):
        ax0.bar(x, arr, width=w, bottom=bottom, color=c, edgecolor="white", linewidth=0.8, label=lb, zorder=3)
        for idx_s, val in enumerate(arr):
            if val >= 7:
                ax0.text(x[idx_s], bottom[idx_s] + val / 2, str(val), ha="center", va="center", fontsize=7.8, fontweight="bold", color="white" if c in ("#DC2626", "#F97316") else "#1E293B")
        bottom += arr
    ax0.set_xticks(x)
    ax0.set_xticklabels(systems, fontsize=8.3, fontweight="bold")
    ax0.set_ylim(0, 155)
    ax0.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
    ax0.spines["top"].set_visible(False)
    ax0.spines["right"].set_visible(False)
    ax0.legend(loc="upper right", ncol=2, fontsize=6.6, frameon=True, facecolor="white", framealpha=0.95)

    # Panel (b): Same-Model (HY4) Controlled Gains of Zen Agent over Flat Skills / Unanchored CLIs
    oc_sf = HY4_BASELINES / "opencomputer/codex_cli_anything_hy4/summary.json"
    oc_v = 29.89
    if oc_sf.is_file():
        d = json.loads(oc_sf.read_text())
        if int(d.get("completed_records", 0)) >= 900:
            oc_v = float(d["pass_rate_pct"])

    ob_sf = HY4_BASELINES / "officebench/officebench_official_hy4/summary.json"
    ob_done = False
    ob_v = 40.0
    if ob_sf.is_file():
        d = json.loads(ob_sf.read_text())
        if int(d.get("completed_records", 0)) >= 300:
            ob_done = True
            ob_v = float(d["pass_rate_pct"])

    if not zh:
        b_names = ["GCBench\n(440)", "OpenComp.\n(900)"]
        if ob_done:
            b_names.append("OfficeBench\n(300)")
        b_names.extend(["OfficeWorld\n(180)", "OSW-Ver.\n(361)", "OSWorld 2.0\n(108 Part.)"])
        l_base = "Baseline CLI / Skill Agent (Same HY4)"
        l_zen = "Zen Agent (Project+Anchor+Verify, HY4)"
        ax1.set_title("(b) Controlled Same-Model (HY4) Gains Across Complete Suites", fontsize=9.6, fontweight="bold")
        ax1.set_ylabel("Official Metric Score (%)", fontsize=8.5, fontweight="bold")
    else:
        b_names = ["GCBench\n(440 题)", "OpenComp.\n(900 题)"]
        if ob_done:
            b_names.append("OfficeBench\n(300 题)")
        b_names.extend(["OfficeWorld\n(180 题)", "OSW-Ver.\n(361 题)", "OSWorld 2.0\n(108 题部分分)"])
        l_base = "同基座外部 CLI / 技能代理 (HY4)"
        l_zen = "Zen Agent (Project+Anchor+Verify, HY4)"
        ax1.set_title("(b) 固定相同 HY4 基座下的全量基准受控增益", fontsize=9.6, fontweight="bold")
        ax1.set_ylabel("官方评测指标得分 (%)", fontsize=8.5, fontweight="bold")

    base_v = [25.45, oc_v] + ([ob_v] if ob_done else []) + [52.22, 38.69, 39.96]
    zen_v = [66.14, 63.78] + ([62.67] if ob_done else []) + [73.33, 76.30, 48.47]
    xb = np.arange(len(b_names))
    wb = 0.32
    r1 = ax1.bar(xb - wb / 2, base_v, width=wb, color="#10B981", edgecolor="#064E3B", label=l_base, zorder=3)
    r2 = ax1.bar(xb + wb / 2, zen_v, width=wb, color="#DC2626", edgecolor="#7F1D1D", label=l_zen, zorder=3)
    for b_bar, z_bar in zip(r1, r2):
        bv, zv = b_bar.get_height(), z_bar.get_height()
        ax1.text(b_bar.get_x() + b_bar.get_width() / 2, bv + 1.0, f"{bv:.1f}", ha="center", va="bottom", fontsize=7.3, color="#065F46", fontweight="bold")
        ax1.text(z_bar.get_x() + z_bar.get_width() / 2, zv + 1.0, f"{zv:.1f}\n(+{zv-bv:.1f})", ha="center", va="bottom", fontsize=7.2, color="#991B1B", fontweight="bold")

    ax1.set_xticks(xb)
    ax1.set_xticklabels(b_names, fontsize=7.2)
    ax1.set_ylim(0, 108)
    ax1.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper left", fontsize=7.3, frameon=True, facecolor="white", framealpha=0.95)

    if not zh:
        pdf_p = LATEX_FIG_DIR / "fig4_mechanism_1216.pdf"
        png_p = DOC_FIG_DIR / "fig4_mechanism_1216_en.png"
        fig.savefig(pdf_p, bbox_inches="tight", pad_inches=0.08)
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, pdf_p
    else:
        png_p = DOC_FIG_DIR / "fig4_mechanism_1216_zh.png"
        fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.08)
        plt.close(fig)
        return png_p, None


def main() -> int:
    LATEX_FIG_DIR.mkdir(parents=True, exist_ok=True)
    DOC_FIG_DIR.mkdir(parents=True, exist_ok=True)
    for zh in (False, True):
        build_fig1_overview(zh=zh)
        build_fig2_architecture(zh=zh)
        build_fig3_main_results(zh=zh)
        build_fig4_mechanism(zh=zh)
    print("[OK] Generated all 4 English (PDF+PNG) and 4 Chinese (PNG) figures for 1216newsubmission.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
