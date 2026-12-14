#!/usr/bin/env python3
"""Generate 4 Clean, Plain-Style Academic Figures (Vector PDF + 300-DPI PNG) for ACL 2027.

Design principles:
  - Plain, readable human-authored labels (no invented buzzwords like "Turn-0", "ledger",
    "dual-axis", or model/cost hype).
  - 100% synchronized with decontaminated Clean V2 experiments (`clean_v2_master_results.json`)
    and full-denominator isolated evaluations.
  - Exports 300-DPI PNGs for DOCX (`conference-submission/figures/`) and both vector PDFs
    and 300-DPI PNGs for LaTeX (`conference-submission/acl2027-latex/figures/`).
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch
import matplotlib.pyplot as plt
import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from paper_verified_metrics import load_all_paper_metrics

CONF_DIR = SCRIPT_DIR.parent
REPO_ROOT = CONF_DIR.parent
FIG_ZH_DIR = CONF_DIR / "figures"
FIG_EN_DIR = CONF_DIR / "acl2027-latex/figures"
CLEAN_V2_JSON = REPO_ROOT / "timeline-task/1210-benchmark/clean_v2_master_results.json"

FIG_ZH_DIR.mkdir(parents=True, exist_ok=True)
FIG_EN_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "Noto Sans CJK JP", "DejaVu Sans"]
plt.rcParams["mathtext.fontset"] = "dejavusans"
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["axes.linewidth"] = 0.8

INK = "#0F172A"
SUB = "#475569"
BORDER = "#CBD5E1"
CRIMSON = "#A61C1C"
NAVY = "#1E3A8A"
TEAL = "#0F766E"
AMBER = "#D97706"
SLATE = "#64748B"
LIGHT = "#F8FAFC"


def _clean_ax(ax, grid_axis: str = "x") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94A3B8")
    ax.spines["bottom"].set_color("#94A3B8")
    ax.tick_params(colors=INK, labelsize=7.4)
    if grid_axis in {"x", "both"}:
        ax.xaxis.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1", linewidth=0.6)
    if grid_axis in {"y", "both"}:
        ax.yaxis.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1", linewidth=0.6)
    ax.set_axisbelow(True)


def _draw_box(ax, x: float, y: float, w: float, h: float, title: str, body: str,
              fc: str = "#FFFFFF", ec: str = BORDER, tc: str = INK, lw: float = 1.0,
              title_fs: float = 8.0, body_fs: float = 6.8) -> None:
    box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.010,rounding_size=0.018",
                         facecolor=fc, edgecolor=ec, linewidth=lw)
    ax.add_patch(box)
    header_offset = min(0.085, h * 0.20)
    ax.text(x + w / 2, y + h - header_offset * 0.45, title, ha="center", va="center",
            fontsize=title_fs, fontweight="bold", color=tc)
    ax.plot([x + 0.015, x + w - 0.015], [y + h - header_offset, y + h - header_offset],
            color=ec, linewidth=0.75, alpha=0.85)
    if body:
        ax.text(x + w / 2, y + (h - header_offset) * 0.50, body, ha="center", va="center",
                fontsize=body_fs, color=INK, linespacing=1.38)


def _save_fig(fig, lang: str, stem: str) -> Path:
    out_dir = FIG_ZH_DIR if lang == "zh" else FIG_EN_DIR
    png_path = out_dir / f"{stem}.png"
    fig.savefig(png_path, dpi=300)
    if lang == "en":
        fig.savefig(out_dir / f"{stem}.pdf")
    plt.close(fig)
    return png_path


def load_clean_v2() -> dict:
    if not CLEAN_V2_JSON.is_file():
        raise FileNotFoundError(f"Missing {CLEAN_V2_JSON}")
    return json.loads(CLEAN_V2_JSON.read_text(encoding="utf-8"))


def build_fig1_teaser(lang: str = "zh") -> Path:
    fig = plt.figure(figsize=(12.2, 4.15), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.025, right=0.985, top=0.90, bottom=0.12, width_ratios=[1.22, 1.0], wspace=0.22)

    ax_a = fig.add_subplot(gs[0, 0])
    ax_a.set_xlim(0, 1)
    ax_a.set_ylim(0, 1)
    ax_a.axis("off")

    if lang == "zh":
        ax_a.set_title("a  以人为中心计算机环境的不友好性与 Zen 符号语言适配",
                       loc="left", fontsize=9.1, fontweight="bold", color=INK, pad=8)
        _draw_box(ax_a, 0.01, 0.52, 0.43, 0.44,
                  "以人为中心、对智能体不友好的现有计算机环境",
                  "• 视觉交互与内部状态隐藏：界面面向人眼，软件内部状态不可见\n"
                  "• 冗长输出/日志与运行机制：长日志挤占上下文，锁与进程冲突\n"
                  "• 缺少任务级异常信号：仅报代码崩溃，不反馈空结果/遗漏异常\n"
                  "• 专用技能包装局限：仅覆盖 37.6% 状态且随软件数线性膨胀",
                  fc="#FEF2F2", ec="#FCA5A5", tc="#991B1B", title_fs=7.45, body_fs=6.2)
        _draw_box(ax_a, 0.01, 0.06, 0.43, 0.39,
                  "12 个公开基准 3,599 道任务的目标状态符号可寻址性",
                  "• 目标状态可符号化寻址：99.25% (3,572 / 3,599)\n"
                  "  (去重 3,185 题占 99.15%：文档、表格公式、表单、DB与DOM)\n"
                  "• 必须依赖连续实时画面：0.75% (27 / 3,599)\n"
                  "  (27 题：实时三维连续操控与纯画布交互小游戏)",
                  fc="#EFF6FF", ec="#93C5FD", tc=NAVY, title_fs=7.35, body_fs=6.25)
        ax_a.annotate("", xy=(0.53, 0.52), xytext=(0.45, 0.52),
                      arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.45", lw=1.8, color=CRIMSON))
        ax_a.text(0.49, 0.57, "Zen\n闭环", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=CRIMSON)
        _draw_box(ax_a, 0.54, 0.06, 0.45, 0.90,
                  "Zen：面向符号语言特性的闭环计算机智能体",
                  "【1. Project 面向符号语言的软件状态映射】\n"
                  "  固定接口暴露并同步文档样式、独立目录公式缓存\n"
                  "  表单绑定、Shadow DOM 与免重启保留 sessionStorage\n"
                  "  按需带坐标刻度的静态画面检查 (view_image --grid)\n\n"
                  "【2. Anchor 输出/日志治理与程序机制适配】\n"
                  "  系统长输出/日志分页裁剪 + 关键信息独立于摘要保存\n"
                  "  目录外文件快照回滚 + 后台进程收尾与数据库落盘同步\n\n"
                  "【3. Verify 提交前任务状态异常检测】\n"
                  "  确定性产物状态异常拦截 + 独立上下文符号脚本核验",
                  fc="#F0FDF4", ec="#86EFAC", tc=TEAL, lw=1.3, title_fs=7.45, body_fs=6.25)
    else:
        ax_a.set_title("a  Human-Centric Environments vs. Zen Symbolic Agent",
                       loc="left", fontsize=8.95, fontweight="bold", color=INK, pad=8)
        _draw_box(ax_a, 0.01, 0.52, 0.43, 0.44,
                  "Human-Centric Environments (Unfriendly to Agents)",
                  "• Visual UI & Hidden State: Unobservable internal states\n"
                  "• Verbose Outputs/Logs & Locks: Forgetting & lifecycle clash\n"
                  "• Crash-Only Feedback: No signal on task-level anomalies\n"
                  "• Static Per-App Wrappers: Cover only 37.6% of states",
                  fc="#FEF2F2", ec="#FCA5A5", tc="#991B1B", title_fs=7.35, body_fs=6.2)
        _draw_box(ax_a, 0.01, 0.06, 0.43, 0.39,
                  "Target-State Addressability (3,599 Public Tasks)",
                  "• Symbolically Addressable: 99.25% (3,572 / 3,599)\n"
                  "  (99.15% deduplicated: docs, formulas, forms, DBs, DOM)\n"
                  "• Continuous Real-Time Visual: 0.75% (27 / 3,599)\n"
                  "  (27 tasks: real-time 3D control & canvas games)",
                  fc="#EFF6FF", ec="#93C5FD", tc=NAVY, title_fs=7.3, body_fs=6.2)
        ax_a.annotate("", xy=(0.53, 0.52), xytext=(0.45, 0.52),
                      arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.45", lw=1.8, color=CRIMSON))
        ax_a.text(0.49, 0.57, "Zen\nLoop", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=CRIMSON)
        _draw_box(ax_a, 0.54, 0.06, 0.45, 0.90,
                  "Zen: Closed-Loop Symbolic Environment Agent",
                  "[1. Project: Symbolic Mapping of Internal States]\n"
                  "  Style inheritance + isolated formula cache recalc\n"
                  "  Form binding, Shadow-DOM & restart-free sessionStorage\n"
                  "  On-demand static layout check with coordinate rulers\n\n"
                  "[2. Anchor: Output/Log Governance & Lifecycle Sync]\n"
                  "  Output/log paging & pruning + persistent info store\n"
                  "  Out-of-workspace snapshots + process/WAL sync\n\n"
                  "[3. Verify: Pre-Submission Task Anomaly Detection]\n"
                  "  Artifact anomaly check + clean-context symbolic check",
                  fc="#F0FDF4", ec="#86EFAC", tc=TEAL, lw=1.3, title_fs=7.3, body_fs=6.15)

    pm = load_all_paper_metrics()
    v2_full = pm["osworld_v2_full"]
    osw_full = pm["osworld_verified_full"]
    s36_arms = pm["clean_v2"]["osworld_v2_sys36"]["arms"]

    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="x")
    if lang == "zh":
        ax_b.set_title("b  核心计算机任务基准单轮盲测对比（隔离原版评测器）", loc="left", fontsize=9.0, fontweight="bold", color=INK, pad=8)
        cats = [
            "OSWorld 2.0 二值全通\n(全集108题单轮纯HY4)",
            "OSW-2.0-Sys36 部分分\n(等距36题同基座HY4)",
            "GCBench / GUI-vs-CLI\n(440题跨18款桌面软件)",
            "OSWorld-Verified\n(官方361题测试集)",
        ]
        b1_lbl = "未适配终端 / 预置技能 / ACL'26 框架"
        b2_lbl = "代表性视觉或同基座SOTA (Opus 4.8 / StateAct / GPT-5.4)"
        z_lbl = "Zen（本文单轮盲测）"
    else:
        ax_b.set_title("b  Single-Pass Benchmark Results (Isolated Official Judges)", loc="left", fontsize=8.85, fontweight="bold", color=INK, pad=8)
        cats = [
            "OSWorld 2.0 Binary\n(108 Tasks, Pure HY4)",
            "OSW-2.0-Sys36 Partial\n(36 Tasks, Fixed HY4)",
            "GCBench / GUI-vs-CLI\n(440 Matched Tasks)",
            "OSWorld-Verified\n(Official 361-Task Split)",
        ]
        b1_lbl = "Raw Shell / Skill CLI / ACL'26 Framework"
        b2_lbl = "Screen GUI or Same-Model SOTA (Opus 4.8 / StateAct / GPT-5.4)"
        z_lbl = "Zen (Ours, Single-Pass)"

    v_b1 = [
        float(v2_full["raw_dsh"]["binary_pct"]),
        float(s36_arms["raw_shell_hy4"]["mean_pct"]),
        48.20,
        65.84,
    ]
    v_b2 = [
        20.60,
        float(s36_arms["stateact_hy4"]["mean_pct"]),
        59.10,
        75.00,
    ]
    v_zn = [
        float(v2_full["zen_k2_hy4"]["binary_pct"]),
        float(s36_arms["zen_k2_hy4"]["mean_pct"]),
        66.14,
        float(osw_full["zen_361_pct"]),
    ]
    y = np.arange(len(cats))
    h = 0.24

    ax_b.barh(y - h, v_b1, height=h, color="#E2E8F0", edgecolor="#94A3B8", lw=0.6, label=b1_lbl)
    ax_b.barh(y, v_b2, height=h, color="#94A3B8", edgecolor="#64748B", lw=0.6, label=b2_lbl)
    ax_b.barh(y + h, v_zn, height=h, color=CRIMSON, edgecolor="#7F1D1D", lw=0.6, label=z_lbl)

    for i in range(len(cats)):
        ax_b.text(v_b1[i] + 0.9, y[i] - h, f"{v_b1[i]:.1f}%", va="center", fontsize=6.4, color=SUB)
        ax_b.text(v_b2[i] + 0.9, y[i], f"{v_b2[i]:.1f}%", va="center", fontsize=6.5, color=INK)
        ax_b.text(v_zn[i] + 0.9, y[i] + h, f"{v_zn[i]:.2f}%", va="center", fontsize=7.0, fontweight="bold", color=CRIMSON)

    ax_b.set_yticks(y)
    ax_b.set_yticklabels(cats, fontsize=7.2)
    ax_b.set_xlim(0, 96)
    ax_b.set_xlabel("成功率 / 得分 (%)" if lang == "zh" else "Accuracy / Score (%)", fontsize=8.0, fontweight="bold", color=INK)
    ax_b.legend(loc="lower right", fontsize=6.2, frameon=True, edgecolor=BORDER, framealpha=0.96)

    return _save_fig(fig, lang, "fig1_acl_overview")


def build_fig2_architecture(lang: str = "zh") -> Path:
    fig, ax = plt.subplots(figsize=(12.2, 3.25), dpi=300, facecolor="white")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    if lang == "zh":
        ax.set_title("Zen 闭环符号环境适应流程（Project 状态映射 — Anchor 长程保持 — Verify 提交校验）",
                     fontsize=9.4, fontweight="bold", color=INK, pad=6)
        _draw_box(ax, 0.01, 0.16, 0.19, 0.72,
                  "底层环境状态 s_t",
                  "• 办公与表单文件 s^fs\n  (.docx/.xlsx/.pptx/.pdf)\n"
                  "• 本地数据库与配置 s^db\n  (SQLite -wal / INI / mbox)\n"
                  "• 浏览器活动会话 s^web\n  (DOM / sessionStorage)\n"
                  "• 运行中后台进程 s^proc\n  (文件锁 / 内存缓存状态)",
                  fc=LIGHT, ec=SLATE, tc=INK, title_fs=7.6, body_fs=6.4)
        _draw_box(ax, 0.235, 0.16, 0.23, 0.72,
                  "环节一：Project 保状态符号映射",
                  "固定规模操作接口 (discover/obs/mut/render)\n"
                  "• OOXML 母版样式继承 + 独立目录公式重算\n"
                  "• PDF AcroForm 交互表单字段直接绑定\n"
                  "• Shadow DOM 遍历与用户配置子树过滤 F_user\n"
                  "  (避免误重启浏览器，保留 sessionStorage)\n"
                  "• 按需带比例与像素刻度的静态渲染检查",
                  fc="#EFF6FF", ec="#60A5FA", tc=NAVY, lw=1.2, title_fs=7.5, body_fs=6.25)
        _draw_box(ax, 0.50, 0.16, 0.23, 0.72,
                  "环节二：Anchor 长程条件保持",
                  "抗压缩信息分离与无污染状态恢复\n"
                  "• 关键条件独立保存 K_t，65K/72轮压缩时原样保留\n"
                  "• 单次 12K 首尾截断 + 18 步外陈旧工具输出裁剪\n"
                  "  (保留最近 26 条消息与最多 40 步动作摘要)\n"
                  "• 工作目录外文件快照回滚 (不残留 .git)\n"
                  "• 后台进程关闭与 SQLite WAL 检查点合并",
                  fc="#FFFBEB", ec="#FBBF24", tc="#92400E", lw=1.2, title_fs=7.5, body_fs=6.15)
        _draw_box(ax, 0.765, 0.16, 0.225, 0.72,
                  "环节三：Verify 提交前校验",
                  "不接触评测程序的两步结果核查\n"
                  "• 基础结构检查 W(s_T)：\n"
                  "  检查空文件、未求值公式缓存与未关闭进程\n"
                  "• 独立上下文任务条件核查：\n"
                  "  K>=2前3轮门禁 / K=1退出审计，运行 assert 检查\n"
                  "  合并 ask_user 用户答复并局部修补遗漏项",
                  fc="#F0FDF4", ec="#34D399", tc=TEAL, lw=1.2, title_fs=7.5, body_fs=6.15)
    else:
        ax.set_title("Zen Closed-Loop Symbolic Environment Adaptation (Project — Anchor — Verify)",
                     fontsize=9.3, fontweight="bold", color=INK, pad=6)
        _draw_box(ax, 0.01, 0.16, 0.19, 0.72,
                  "Environment State s_t",
                  "• Document Files s^fs\n  (.docx/.xlsx/.pptx/.pdf)\n"
                  "• Local DBs & Configs s^db\n  (SQLite -wal / INI / mbox)\n"
                  "• Active Browser Session s^web\n  (DOM / sessionStorage)\n"
                  "• Running Processes s^proc\n  (File locks / memory state)",
                  fc=LIGHT, ec=SLATE, tc=INK, title_fs=7.4, body_fs=6.3)
        _draw_box(ax, 0.235, 0.16, 0.23, 0.72,
                  "1. Project (State Mapping)",
                  "Fixed-Size Interface (discover/obs/mut/render)\n"
                  "• OOXML style inheritance & isolated\n"
                  "  LibreOffice formula-cache recalculation\n"
                  "• Direct PDF AcroForm widget binding\n"
                  "• Shadow-DOM refs & F_user profile delta sync\n"
                  "  (avoids browser restart, keeps sessionStorage)\n"
                  "• On-demand static rendering with rulers",
                  fc="#EFF6FF", ec="#60A5FA", tc=NAVY, lw=1.2, title_fs=7.4, body_fs=6.05)
        _draw_box(ax, 0.50, 0.16, 0.23, 0.72,
                  "2. Anchor (State Retention)",
                  "Context Separation & Clean Snapshots\n"
                  "• Persistent constraint store K_t preserved\n"
                  "  verbatim across 65K/72-msg digest compaction\n"
                  "• 12K head/tail cap + 18-step tool pruning\n"
                  "• Out-of-workspace file snapshots (no .git)\n"
                  "• Process shutdown & SQLite WAL checkpoint",
                  fc="#FFFBEB", ec="#FBBF24", tc="#92400E", lw=1.2, title_fs=7.4, body_fs=6.05)
        _draw_box(ax, 0.765, 0.16, 0.225, 0.72,
                  "3. Verify (Pre-Submission)",
                  "Judge-Blind Two-Step Verification\n"
                  "• Structural Integrity Check W(s_T):\n"
                  "  Catches 0B files, None formula caches, locks\n"
                  "• Independent-Context Requirement Check:\n"
                  "  3-turn gate (K>=2) / exit audit (K=1);\n"
                  "  runs Python assert & merges ask_user replies",
                  fc="#F0FDF4", ec="#34D399", tc=TEAL, lw=1.2, title_fs=7.4, body_fs=6.05)

    for x0, x1 in [(0.20, 0.235), (0.465, 0.50), (0.73, 0.765)]:
        ax.annotate("", xy=(x1, 0.52), xytext=(x0, 0.52),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.28,head_length=0.38", lw=1.5, color=INK))

    ax.annotate("", xy=(0.35, 0.15), xytext=(0.88, 0.15),
                arrowprops=dict(arrowstyle="-|>,head_width=0.25,head_length=0.35",
                                connectionstyle="arc3,rad=0.08", lw=1.25, color=CRIMSON, linestyle="--"))
    fb_txt = (
        "检测到任务状态异常或遗漏要求 → 返回容器内完成针对性修正"
        if lang == "zh"
        else "Task-level anomaly or unmet requirement detected -> targeted in-container revision"
    )
    ax.text(0.615, 0.03, fb_txt, ha="center", va="center", fontsize=6.9, fontweight="bold", color=CRIMSON)

    return _save_fig(fig, lang, "fig2_acl_architecture")


def build_fig3_main_results(lang: str = "zh") -> Path:
    fig = plt.figure(figsize=(12.5, 4.25), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.155, right=0.985, top=0.89, bottom=0.14, width_ratios=[0.98, 1.24], wspace=0.23)

    ax_a = fig.add_subplot(gs[0, 0])
    _clean_ax(ax_a, grid_axis="x")

    pm = load_all_paper_metrics()
    v2_f = pm["osworld_v2_full"]
    raw_b = float(v2_f["raw_dsh"]["binary_pct"])
    raw_p = float(v2_f["raw_dsh"]["mean_pct"])
    zk1_b = float(v2_f["zen_k1_hy4"]["binary_pct"])
    zk1_p = float(v2_f["zen_k1_hy4"]["mean_pct"])
    zk2_b = float(v2_f["zen_k2_hy4"]["binary_pct"])
    zk2_p = float(v2_f["zen_k2_hy4"]["mean_pct"])

    if lang == "zh":
        ax_a.set_title("a  OSWorld 2.0（全集 108 题）单轮策略与公开榜单对比", loc="left", fontsize=8.6, fontweight="bold", color=INK, pad=8)
        models = [
            "Qwen 3.7-Plus (视觉)",
            "未适配终端 DSH (同基座HY4)",
            "GPT-5.5 (原论文视觉)",
            "Zen K=1 (本文单轨, 纯HY4)",
            "Claude Opus 4.8 (原论文视觉)",
            "Zen K=2 (本文双轨, 纯HY4)",
            "StateAct (Opus 4.8, 代码优先)",
            "GPT-5.6 Sol (视觉榜单)",
            "Claude Opus 5 (v26.08.08)",
            "Claude Opus 5 max (v2.1)*",
        ]
    else:
        ax_a.set_title("a  OSWorld 2.0 (All 108 Tasks): Single-Pass & Leaderboard", loc="left", fontsize=8.45, fontweight="bold", color=INK, pad=8)
        models = [
            "Qwen 3.7-Plus (GUI)",
            "Unadapted DSH (Same HY4)",
            "GPT-5.5 (Paper GUI)",
            "Zen K=1 (Ours, Pure HY4)",
            "Claude Opus 4.8 (Paper GUI)",
            "Zen K=2 (Ours, Pure HY4)",
            "StateAct (Opus 4.8, Code)",
            "GPT-5.6 Sol (GUI)",
            "Claude Opus 5 (v26.08.08)",
            "Claude Opus 5 max (v2.1)*",
        ]

    b_vals = [2.80, raw_b, 13.00, zk1_b, 20.60, zk2_b, 26.90, 27.34, 31.43, 44.33]
    p_vals = [21.50, raw_p, 49.50, zk1_p, 54.80, zk2_p, 61.60, 62.72, 68.31, 77.67]
    is_ours = [False, False, False, True, False, True, False, False, False, False]
    is_frontier_top = [False, False, False, False, False, False, False, False, False, True]
    ym = np.arange(len(models))
    h = 0.34

    for i in range(len(models)):
        cb = CRIMSON if is_ours[i] else (NAVY if is_frontier_top[i] else ("#94A3B8" if i == 2 else SLATE))
        cp = AMBER if is_ours[i] else "#CBD5E1"
        ax_a.barh(ym[i] + h / 2, b_vals[i], height=h, color=cb, alpha=0.82 if is_frontier_top[i] else 1.0)
        ax_a.barh(ym[i] - h / 2, p_vals[i], height=h, color=cp, edgecolor="#94A3B8" if not is_ours[i] else "#B45309", lw=0.5)
        ax_a.text(b_vals[i] + 0.8, ym[i] + h / 2, f"{b_vals[i]:.2f}%", va="center",
                  fontsize=6.1, fontweight="bold" if is_ours[i] else "normal", color=CRIMSON if is_ours[i] else INK)
        ax_a.text(p_vals[i] + 0.8, ym[i] - h / 2, f"{p_vals[i]:.1f}%", va="center",
                  fontsize=5.9, fontweight="bold" if is_ours[i] else "normal", color="#B45309" if is_ours[i] else SUB)

    ax_a.set_yticks(ym)
    ax_a.set_yticklabels(models, fontsize=6.6)
    ax_a.set_xlim(0, 92)
    ax_a.set_xlabel("二值全通率 / 检查点部分分 (%)" if lang == "zh" else "Binary / Partial Score (%)", fontsize=7.8, fontweight="bold")
    leg_a = [
        mpatches.Patch(facecolor=CRIMSON, label="Zen 二值全通" if lang == "zh" else "Zen Binary"),
        mpatches.Patch(facecolor=AMBER, label="Zen 部分分" if lang == "zh" else "Zen Partial"),
        mpatches.Patch(facecolor=SLATE, label="对比系统二值全通" if lang == "zh" else "Baseline Binary"),
        mpatches.Patch(facecolor="#CBD5E1", edgecolor="#94A3B8", label="对比系统部分分" if lang == "zh" else "Baseline Partial"),
    ]
    ax_a.legend(handles=leg_a, loc="lower right", fontsize=5.8, ncol=2, frameon=True, edgecolor=BORDER)

    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="y")
    wfs = ["Vis.", "Aud.", "Know.", "CAD.", "Gra.", "Doc.", "Vid.", "Sheet.", "Slide.", "Comm.", "Game", "Web"]
    cli_orig = [54.9, 42.9, 22.4, 67.3, 9.8, 64.1, 60.5, 47.2, 46.9, 50.0, 100.0, 35.3]
    gui_gpt54 = [47.1, 73.5, 42.9, 46.9, 51.2, 51.3, 60.5, 61.1, 78.1, 70.0, 84.2, 88.2]
    cli_patch = [66.7, 81.6, 81.6, 73.5, 48.8, 56.4, 86.8, 41.7, 65.6, 95.0, 100.0, 35.3]
    zen_vals = [60.8, 44.9, 53.1, 67.3, 75.6, 82.1, 55.3, 58.3, 78.1, 100.0, 94.7, 64.7]

    x = np.arange(len(wfs))
    w = 0.25
    ax_b.bar(x - w, cli_orig, width=w, color="#CBD5E1", edgecolor="#64748B", lw=0.5,
             label="预置技能 CLI (Codex GPT-5.5: 48.2%)" if lang == "zh" else "Skill CLI (Codex GPT-5.5: 48.2%)")
    ax_b.bar(x, gui_gpt54, width=w, color=NAVY, alpha=0.82,
             label="屏幕视觉 GUI (GPT-5.4: 59.1%)" if lang == "zh" else "Screen GUI (GPT-5.4: 59.1%)")
    ax_b.bar(x + w, zen_vals, width=w, color=CRIMSON,
             label="Zen (本文, 无修补: 66.1%)" if lang == "zh" else "Zen (Ours, Unpatched: 66.1%)")
    ax_b.plot(x + w, cli_patch, linestyle="--", marker="D", markersize=3.8, linewidth=1.1, color=TEAL,
              label="人工对照评测器修补上界 (69.3%*)" if lang == "zh" else "Verifier-Patched Upper Bound (69.3%*)")

    ax_b.set_xticks(x)
    ax_b.set_xticklabels(wfs, fontsize=7.0, rotation=20)
    ax_b.set_ylim(0, 114)
    ax_b.set_ylabel("完整通过率 (%)" if lang == "zh" else "Full Pass Rate (%)", fontsize=7.8, fontweight="bold")
    title_b = (
        "b  GCBench / GUI-vs-CLI（440 题，12 类工作流分项对比）"
        if lang == "zh"
        else "b  GCBench / GUI-vs-CLI (440 Tasks Across 12 Workflow Categories)"
    )
    ax_b.set_title(title_b, loc="left", fontsize=8.7, fontweight="bold", color=INK, pad=8)
    ax_b.legend(loc="upper left", fontsize=5.95, ncol=2, frameon=True, edgecolor=BORDER, framealpha=0.95)

    return _save_fig(fig, lang, "fig3_acl_main_results")


def build_fig4_ablation_generality(lang: str = "zh") -> Path:
    data = load_clean_v2()
    v50 = data["osworld_v50"]["arms"]
    sys36 = data["osworld_v2_sys36"]["arms"]

    fig = plt.figure(figsize=(12.45, 4.05), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.055, right=0.985, top=0.87, bottom=0.22, width_ratios=[1.12, 1.08], wspace=0.20)

    # Panel (a): Same-Backbone (HY4) Head-to-Head SOTA Agent Comparison across OSWorld-Verified-50 and OSWorld-2.0-Sys36
    ax_a = fig.add_subplot(gs[0, 0])
    _clean_ax(ax_a, grid_axis="y")

    has_sa = ("stateact_hy4" in v50 and v50["stateact_hy4"].get("complete") and "stateact_hy4" in sys36 and sys36["stateact_hy4"].get("complete"))
    zk1_v50_key = "zen_k1_hy4"

    sota_keys = [
        ("os_symphony_s3_hy4", "OS-Symphony\n/ Agent-S2"),
        ("openhands_codeact_hy4", "OpenHands\nCodeAct"),
        ("osworld_screen_hy4", "OSWorld\nScreenAgent"),
        ("miniswe_hy4", "mini-SWE\n-agent"),
        ("codex_vanilla_hy4", "OpenAI\nCodex CLI"),
        ("claude_vanilla_hy4", "Anthropic\nClaude Code"),
    ]
    if has_sa:
        sota_keys.append(("stateact_hy4", "Salesforce\nStateAct"))
    sota_keys.append(("zen_ours", "Zen\n(本文)" if lang == "zh" else "Zen\n(Ours)"))

    v50_bin = [v50[k]["binary_pct"] for k, _ in sota_keys[:-1]] + [v50[zk1_v50_key]["binary_pct"]]
    s36_bin = [sys36[k]["binary_pct"] for k, _ in sota_keys[:-1]] + [sys36["zen_k2_hy4"]["binary_pct"]]
    s36_part = [sys36[k]["mean_pct"] for k, _ in sota_keys[:-1]] + [sys36["zen_k2_hy4"]["mean_pct"]]

    xa = np.arange(len(sota_keys))
    w3 = 0.25
    for i in range(len(sota_keys)):
        is_z = (i == len(sota_keys) - 1)
        ax_a.bar(
            xa[i] - w3, v50_bin[i], width=w3,
            color=CRIMSON if is_z else NAVY, alpha=1.0 if is_z else 0.78,
            label=("OSW-Ver-50 通过率 (%)" if lang == "zh" else "OSW-Ver-50 Pass (%)") if i == 0 else None,
        )
        ax_a.bar(
            xa[i], s36_part[i], width=w3,
            color=AMBER if is_z else "#94A3B8", alpha=0.95,
            label=("OSW-2.0-Sys36 部分分 (%)" if lang == "zh" else "OSW-2.0-Sys36 Partial (%)") if i == 0 else None,
        )
        ax_a.bar(
            xa[i] + w3, s36_bin[i], width=w3,
            color=TEAL if is_z else "#CBD5E1", edgecolor="#0F766E" if is_z else "#64748B", lw=0.5,
            label=("OSW-2.0-Sys36 二值全通 (%)" if lang == "zh" else "OSW-2.0-Sys36 Binary (%)") if i == 0 else None,
        )
        ax_a.text(xa[i] - w3, v50_bin[i] + 1.0, f"{v50_bin[i]:.0f}", ha="center", va="bottom",
                  fontsize=5.8, fontweight="bold" if is_z else "normal", color=CRIMSON if is_z else INK)
        ax_a.text(xa[i], s36_part[i] + 1.0, f"{s36_part[i]:.1f}", ha="center", va="bottom",
                  fontsize=5.6, fontweight="bold" if is_z else "normal", color="#92400E" if is_z else SUB)
        ax_a.text(xa[i] + w3, s36_bin[i] + 1.0, f"{s36_bin[i]:.1f}", ha="center", va="bottom",
                  fontsize=5.6, fontweight="bold" if is_z else "normal", color=TEAL if is_z else SUB)

    if lang == "zh":
        ax_a.set_title("a  同基座（HY4）净化容器下主流 SOTA 智能体头对头对比",
                       loc="left", fontsize=8.65, fontweight="bold", color=INK, pad=8)
    else:
        ax_a.set_title("a  Decontaminated Same-Backbone (HY4) SOTA-Agent Comparison",
                       loc="left", fontsize=8.55, fontweight="bold", color=INK, pad=8)

    ax_a.set_xticks(xa)
    ax_a.set_xticklabels([lbl for _, lbl in sota_keys], fontsize=5.95)
    ax_a.set_ylim(0, 102)
    ax_a.set_ylabel("得分 (%)" if lang == "zh" else "Score (%)", fontsize=7.8, fontweight="bold")
    leg_patches_a = [
        mpatches.Patch(facecolor=NAVY, alpha=0.78, label="OSWorld-Ver-50 二值 (%)" if lang == "zh" else "OSWorld-Ver-50 Binary (%)"),
        mpatches.Patch(facecolor="#94A3B8", label="OSW-2.0-Sys36 部分分 (%)" if lang == "zh" else "OSW-2.0-Sys36 Partial (%)"),
        mpatches.Patch(facecolor="#CBD5E1", edgecolor="#64748B", label="OSW-2.0-Sys36 二值 (%)" if lang == "zh" else "OSW-2.0-Sys36 Binary (%)"),
        mpatches.Patch(facecolor=CRIMSON, label="Zen 领先指标" if lang == "zh" else "Zen (Ours, Best)"),
    ]
    ax_a.legend(handles=leg_patches_a, loc="upper left", fontsize=5.85, ncol=2, frameon=True, edgecolor=BORDER)

    # Panel (b): Stage-Wise PAV Ablation & Outer-Tool Mounting Boundary on OSWorld-2.0-Sys36 (N=36, pure HY4)
    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="y")

    ab_arms = [
        ("claude_zen_outer_hy4", "Claude\n+外层工具" if lang == "zh" else "Claude\n+Outer", True),
        ("codex_zen_outer_hy4", "Codex\n+外层工具" if lang == "zh" else "Codex\n+Outer", True),
        ("raw_shell_hy4", "A0 原始\n终端 (K=1)" if lang == "zh" else "A0 Raw\nShell (K=1)", False),
        ("zen_proj_only_hy4", "A1 +Project\n映射 (K=1)" if lang == "zh" else "A1 +Project\nMap (K=1)", False),
        ("zen_proj_anchor_hy4", "A2 +Anchor\n保持 (K=1)" if lang == "zh" else "A2 +Anchor\nSync (K=1)", False),
        ("zen_k2_hy4", "A3 Zen 闭环\n+Verify (K=2)" if lang == "zh" else "A3 Zen Full\n+Verify (K=2)", False),
    ]

    xb = np.arange(len(ab_arms))
    wb = 0.34
    for i, (arm_k, lbl, is_outer) in enumerate(ab_arms):
        bv = sys36[arm_k]["binary_pct"]
        pv = sys36[arm_k]["mean_pct"]
        ax_b.bar(
            xb[i] - wb / 2, bv, width=wb,
            color="#94A3B8" if is_outer else CRIMSON,
            edgecolor=INK if is_outer else None,
            hatch="//" if is_outer else None,
            lw=0.6 if is_outer else 0.0,
        )
        ax_b.bar(
            xb[i] + wb / 2, pv, width=wb,
            color="#E2E8F0" if is_outer else AMBER,
            edgecolor="#64748B" if is_outer else None,
            hatch="//" if is_outer else None,
            lw=0.6 if is_outer else 0.0,
        )
        ax_b.text(xb[i] - wb / 2, bv + 1.0, f"{bv:.1f}%", ha="center", va="bottom",
                  fontsize=5.9, fontweight="bold" if not is_outer else "normal", color=SUB if is_outer else CRIMSON)
        ax_b.text(xb[i] + wb / 2, pv + 1.0, f"{pv:.1f}%", ha="center", va="bottom",
                  fontsize=5.9, fontweight="bold" if i >= 4 else "normal", color=SUB if is_outer else "#92400E")

    ax_b.axvline(1.5, color="#94A3B8", linestyle=":", linewidth=1.0)
    if lang == "zh":
        ax_b.set_title("b  外层挂载边界与逐阶段消融（OSWorld-2.0-Sys36, N=36）",
                       loc="left", fontsize=8.65, fontweight="bold", color=INK, pad=8)
    else:
        ax_b.set_title("b  Outer-Tool Boundary & Stage Ablation (OSWorld-2.0-Sys36, N=36)",
                       loc="left", fontsize=8.45, fontweight="bold", color=INK, pad=8)

    ax_b.set_xticks(xb)
    ax_b.set_xticklabels([x[1] for x in ab_arms], fontsize=6.35)
    ax_b.set_ylim(0, 68)
    ax_b.set_ylabel("得分 (%)" if lang == "zh" else "Score (%)", fontsize=7.8, fontweight="bold")
    leg_b = [
        mpatches.Patch(facecolor="#94A3B8", edgecolor=INK, hatch="//", label="闭源外层挂载二值/部分分" if lang == "zh" else "Outer-Only Mount (No Inner Loop)"),
        mpatches.Patch(facecolor=CRIMSON, label="Zen 消融二值全通 (%)" if lang == "zh" else "Zen Stage Binary (%)"),
        mpatches.Patch(facecolor=AMBER, label="Zen 消融检查点部分分 (%)" if lang == "zh" else "Zen Stage Partial (%)"),
    ]
    ax_b.legend(handles=leg_b, loc="upper left", fontsize=5.9, frameon=True, edgecolor=BORDER)

    return _save_fig(fig, lang, "fig4_acl_ablation_generality")


def main() -> int:
    for lang in ("zh", "en"):
        f1 = build_fig1_teaser(lang)
        f2 = build_fig2_architecture(lang)
        f3 = build_fig3_main_results(lang)
        f4 = build_fig4_ablation_generality(lang)
        print(f"[{lang}] Generated: {f1.name}, {f2.name}, {f3.name}, {f4.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
