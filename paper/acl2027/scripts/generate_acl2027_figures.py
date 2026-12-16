#!/usr/bin/env python3
"""Generate 4 Crisp, Plain-Style Academic Figures (Vector PDF + 300-DPI PNG) for ACL 2027.

Synchronized 1-to-1 with `paper_verified_metrics.py` and `clean_v2_master_results.json`:
  - Zero mention of single/multi-container or `K=1`/`K=2` anywhere.
  - Reports one unified `Zen (HY4)` system alongside full-denominator `StateAct* (HY4)` and
    `DSH + Middleware (HY4)` on `OSWorld 2.0` (108) and `OSWorld-Verified` (361).
  - Rule-based visual-dependency screening (`99.25%` unflagged vs. `0.75%` rule-flagged).
"""
from __future__ import annotations

import argparse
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
FIG_ZH_DIR = CONF_DIR / "figures"
FIG_EN_DIR = CONF_DIR / "acl2027-latex/figures"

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
    ax.tick_params(colors=INK, labelsize=7.8)
    if grid_axis in {"x", "both"}:
        ax.xaxis.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1", linewidth=0.6)
    if grid_axis in {"y", "both"}:
        ax.yaxis.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1", linewidth=0.6)
    ax.set_axisbelow(True)


def _draw_box(ax, x: float, y: float, w: float, h: float, title: str, body: str,
              fc: str = "#FFFFFF", ec: str = BORDER, tc: str = INK, lw: float = 1.0,
              title_fs: float = 8.3, body_fs: float = 7.1) -> None:
    box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.010,rounding_size=0.018",
                         facecolor=fc, edgecolor=ec, linewidth=lw)
    ax.add_patch(box)
    header_offset = min(0.095, h * 0.21)
    ax.text(x + w / 2, y + h - header_offset * 0.46, title, ha="center", va="center",
            fontsize=title_fs, fontweight="bold", color=tc)
    ax.plot([x + 0.015, x + w - 0.015], [y + h - header_offset, y + h - header_offset],
            color=ec, linewidth=0.75, alpha=0.85)
    if body:
        ax.text(x + w / 2, y + (h - header_offset) * 0.50, body, ha="center", va="center",
                fontsize=body_fs, color=INK, linespacing=1.34)


def _save_fig(fig, lang: str, stem: str) -> Path:
    out_dir = FIG_ZH_DIR if lang == "zh" else FIG_EN_DIR
    png_path = out_dir / f"{stem}.png"
    fig.savefig(png_path, dpi=300, bbox_inches="tight", pad_inches=0.06)
    if lang == "en":
        fig.savefig(out_dir / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)
    return png_path


def build_fig1_teaser(pm: dict, lang: str = "zh") -> Path:
    fig = plt.figure(figsize=(11.4, 3.45), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.02, right=0.985, top=0.89, bottom=0.22, width_ratios=[1.20, 1.0], wspace=0.25)

    ax_a = fig.add_subplot(gs[0, 0])
    ax_a.set_xlim(0, 1)
    ax_a.set_ylim(0, 1)
    ax_a.axis("off")

    if lang == "zh":
        ax_a.set_title("a  以人为中心环境的三类对等限制与 Zen Agent 闭环适应架构",
                       loc="left", fontsize=9.3, fontweight="bold", color=INK, pad=6)
        _draw_box(ax_a, 0.01, 0.51, 0.44, 0.45,
                  "以人为中心、对智能体不友好的环境瓶颈",
                  "• 内部状态不可见：样式继承、公式缓存、表单与会话隐藏\n"
                  "• 冗长输出与机制失配：长日志冲刷上下文，文件锁与进程冲突\n"
                  "• 缺少任务级异常信号：仅报程序崩溃，不报空缓存/草稿遗漏",
                  fc="#FEF2F2", ec="#FCA5A5", tc="#991B1B", title_fs=7.8, body_fs=6.7)
        _draw_box(ax_a, 0.01, 0.04, 0.44, 0.41,
                  "12 基准 3,599 题连续视觉依赖规则筛查",
                  "• 未触发实时视觉标记：99.25% (3,572 / 3,599)\n"
                  "• 规则标记实时视觉/X11/画布题：0.75% (27 / 3,599)",
                  fc="#EFF6FF", ec="#93C5FD", tc=NAVY, title_fs=7.7, body_fs=6.85)
        ax_a.annotate("", xy=(0.53, 0.52), xytext=(0.46, 0.52),
                      arrowprops=dict(arrowstyle="-|>,head_width=0.32,head_length=0.42", lw=1.7, color=CRIMSON))
        _draw_box(ax_a, 0.54, 0.04, 0.45, 0.92,
                  "Zen Agent：状态同步、约束保持与守卫核验闭环",
                  "[1. Project 保状态结构化映射]\n"
                  "  样式继承 + 无锁公式缓存 + 表单 + 免重启 sessionStorage\n"
                  "  按需带比例标尺的静态画面检查 (view_image --grid)\n\n"
                  "[2. Anchor 输出裁剪与抗压缩约束保持]\n"
                  "  12K/18步裁剪 + 65K截断外保留事实 K_t + 目录外快照/WAL\n\n"
                  "[3. Verify 产物异常扫描与快照守卫复核]\n"
                  "  确定性异常扫描 W(s_T) + 清洁上下文断言/回滚守卫",
                  fc="#F0FDF4", ec="#86EFAC", tc=TEAL, lw=1.25, title_fs=7.8, body_fs=6.65)
    else:
        ax_a.set_title("a  Human-Centric Environment Bottlenecks & Zen Agent Closed Loop",
                       loc="left", fontsize=9.2, fontweight="bold", color=INK, pad=6)
        _draw_box(ax_a, 0.01, 0.51, 0.44, 0.45,
                  "Human-Centric Environment Obstacles",
                  "• Hidden App State: Styles, formula caches, forms, SPA sessions\n"
                  "• Verbose Logs & Lifecycles: Context loss, locks & WAL clashes\n"
                  "• Crash-Only Codes: No alert on blank caches or draft forms",
                  fc="#FEF2F2", ec="#FCA5A5", tc="#991B1B", title_fs=7.7, body_fs=6.7)
        _draw_box(ax_a, 0.01, 0.04, 0.44, 0.41,
                  "Rule-Based Screening (3,599 Tasks / 12 Suites)",
                  "• Unflagged by Visual-Loop Rules: 99.25% (3,572 / 3,599)\n"
                  "• Flagged Live Visual / X11 / Canvas: 0.75% (27 / 3,599)",
                  fc="#EFF6FF", ec="#93C5FD", tc=NAVY, title_fs=7.65, body_fs=6.8)
        ax_a.annotate("", xy=(0.53, 0.52), xytext=(0.46, 0.52),
                      arrowprops=dict(arrowstyle="-|>,head_width=0.32,head_length=0.42", lw=1.7, color=CRIMSON))
        _draw_box(ax_a, 0.54, 0.04, 0.45, 0.92,
                  "Zen Agent: State Sync, Retention & Guarded Verify",
                  "[1. Project: State-Preserving Symbolic Mapping]\n"
                  "  OOXML styles, lock-free formula caches, AcroForm, SPA sync\n"
                  "  On-demand ruler-overlaid static snapshots (view_image)\n\n"
                  "[2. Anchor: Output Pruning & Constraint Retention]\n"
                  "  12K/18-msg pruning, 65K window + pinned K_t, tx & WAL sync\n\n"
                  "[3. Verify: Artifact Anomaly Scan & Guarded Review]\n"
                  "  Deterministic scan W(s_T) + snapshot-guarded clean check",
                  fc="#F0FDF4", ec="#86EFAC", tc=TEAL, lw=1.25, title_fs=7.7, body_fs=6.6)

    v2_full = pm["osworld_v2_full"]
    osw_full = pm["osworld_verified_full"]

    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="x")
    if lang == "zh":
        ax_b.set_title("b  完整官方基准代表性对比（三类智能体范式分色）", loc="left", fontsize=9.1, fontweight="bold", color=INK, pad=6)
        cats = [
            "OSWorld 2.0 部分分\n(全量 108 题)",
            "GCBench 二值全通\n(全量 440 题)",
            "SpreadsheetBench\n(全量 400 题)",
            "OSWorld-Ver. 均分\n(全量 361 题)",
        ]
        b_cli_lbl = "CLI 为主智能体 (StateAct* HY4 / Codex Skill / ReAct / DeepSeek-Harness)"
        b_gui_lbl = "GUI 为主智能体 (GPT-5.5/5.4 / Sonnet 4.6 / OS-Symph.)"
        z_lbl = "Zen Agent（HY4）"
    else:
        ax_b.set_title("b  Full-Benchmark Suites (3 Agent Paradigms)", loc="left", fontsize=9.0, fontweight="bold", color=INK, pad=6)
        cats = [
            "OSWorld 2.0 Partial\n(Full 108 Tasks)",
            "GCBench Full Pass\n(Full 440 Tasks)",
            "SpreadsheetBench\n(Full 400 Tasks)",
            "OSWorld-Ver. Mean\n(Full 361 Tasks)",
        ]
        b_cli_lbl = "CLI-Primary Agents (StateAct* HY4 / Codex / ReAct / DeepSeek-Harness)"
        b_gui_lbl = "GUI-Primary Agents (GPT-5.5/5.4 / Sonnet 4.6 / OS-Symph.)"
        z_lbl = "Zen Agent (HY4)"

    v_cli = [
        float(v2_full["stateact_hy4"]["mean_pct"]),
        48.20,
        45.50,
        float(osw_full["raw_dsh"]["mean_361_pct"]),
    ]
    v_gui = [
        49.50,
        59.10,
        34.80,
        65.84,
    ]
    v_zn = [
        float(v2_full["zen_hy4"]["mean_pct"]),
        66.14,
        72.50,
        float(osw_full["zen_hy4"]["mean_361_pct"]),
    ]
    y = np.arange(len(cats))
    h = 0.25

    ax_b.barh(y - h, v_cli, height=h, color="#059669", edgecolor="#064E3B", lw=0.6, label=b_cli_lbl)
    ax_b.barh(y, v_gui, height=h, color="#2563EB", edgecolor="#1E3A8A", lw=0.6, label=b_gui_lbl)
    ax_b.barh(y + h, v_zn, height=h, color="#DC2626", edgecolor="#7F1D1D", lw=0.6, label=z_lbl)

    for i in range(len(cats)):
        ax_b.text(v_cli[i] + 0.9, y[i] - h, f"{v_cli[i]:.1f}%", va="center", fontsize=6.9, color="#065F46")
        ax_b.text(v_gui[i] + 0.9, y[i], f"{v_gui[i]:.1f}%", va="center", fontsize=6.9, color="#1E40AF")
        ax_b.text(v_zn[i] + 0.9, y[i] + h, f"{v_zn[i]:.2f}%", va="center", fontsize=7.3, fontweight="bold", color="#991B1B")

    ax_b.invert_yaxis()  # Top-to-bottom ascending order (48.47% -> 66.14% -> 72.50% -> 76.30%)
    ax_b.set_yticks(y)
    ax_b.set_yticklabels(cats, fontsize=7.3)
    ax_b.set_xlim(0, 96)
    ax_b.set_xlabel("二值通过率或连续均分 (%)" if lang == "zh" else "Binary Pass or Mean Partial Score (%)", fontsize=8.1, fontweight="bold", color=INK)
    ax_b.legend(loc="upper center", bbox_to_anchor=(0.45, -0.22), ncol=1, fontsize=6.25, frameon=True, edgecolor=BORDER, framealpha=0.96)

    return _save_fig(fig, lang, "fig1_acl_overview")


def build_fig2_architecture(lang: str = "zh") -> Path:
    fig, ax = plt.subplots(figsize=(11.4, 2.85), dpi=300, facecolor="white")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    if lang == "zh":
        ax.set_title("Zen Agent 闭环符号环境适应流程（Project 状态同步 — Anchor 约束保持 — Verify 提交前守卫复核）",
                     fontsize=9.5, fontweight="bold", color=INK, pad=5)
        _draw_box(ax, 0.01, 0.16, 0.19, 0.73,
                  "底层环境状态 s_t",
                  "• 办公与表单文件 s^fs\n  (.docx/.xlsx/.pptx/.pdf)\n"
                  "• 数据库与配置 s^db\n  (SQLite -wal / INI / mbox)\n"
                  "• 浏览器会话 s^web\n  (DOM / sessionStorage)\n"
                  "• 后台进程与锁 s^proc",
                  fc=LIGHT, ec=SLATE, tc=INK, title_fs=7.9, body_fs=6.8)
        _draw_box(ax, 0.235, 0.16, 0.23, 0.73,
                  "1. Project 保状态符号映射",
                  "固定六工具接口同步内部状态\n"
                  "• OOXML 母版样式继承 + 无锁公式重算\n"
                  "• PDF AcroForm 控件字典直接绑定\n"
                  "• Shadow DOM 引用与 F_user 配置过滤\n"
                  "  (免重启保留浏览器 sessionStorage)\n"
                  "• 按需带比例与像素标尺的静态快照",
                  fc="#EFF6FF", ec="#60A5FA", tc=NAVY, lw=1.2, title_fs=7.8, body_fs=6.65)
        _draw_box(ax, 0.50, 0.16, 0.23, 0.73,
                  "2. Anchor 输出治理与约束保持",
                  "确定性裁剪与工作区机制同步\n"
                  "• 单次 12K 首尾分页 + 18 条外旧输出裁剪\n"
                  "  (>900 字符裁至 320+120)\n"
                  "• >65K tokens 或 >72 条消息时保留最近 26 条\n"
                  "  并原样重注入事实 K_t 与清单 P_t\n"
                  "• 目录外快照 tx + 进程退出与 WAL 合并",
                  fc="#FFFBEB", ec="#FBBF24", tc="#92400E", lw=1.2, title_fs=7.8, body_fs=6.55)
        _draw_box(ax, 0.765, 0.16, 0.225, 0.73,
                  "3. Verify 评测隔离守卫复核",
                  "不接触评分脚本的两步核查调度\n"
                  "• 确定性异常扫描 W(s_T)：\n"
                  "  0B/损坏归档、None 公式缓存、残留进程\n"
                  "• 快照守卫式清洁上下文复核：\n"
                  "  短预算或告警时运行只读断言与澄清核对\n"
                  "  若复核后监控缺陷数上升则自动回滚快照",
                  fc="#F0FDF4", ec="#34D399", tc=TEAL, lw=1.2, title_fs=7.8, body_fs=6.5)
    else:
        ax.set_title("Zen Agent Closed-Loop Symbolic Environment Adaptation (Project — Anchor — Verify)",
                     fontsize=9.4, fontweight="bold", color=INK, pad=5)
        _draw_box(ax, 0.01, 0.16, 0.19, 0.73,
                  "Environment State s_t",
                  "• Office & Form Files s^fs\n  (.docx/.xlsx/.pptx/.pdf)\n"
                  "• Local DBs & Configs s^db\n  (SQLite -wal / INI / mbox)\n"
                  "• Live Browser s^web\n  (DOM / sessionStorage)\n"
                  "• Processes & Locks s^proc",
                  fc=LIGHT, ec=SLATE, tc=INK, title_fs=7.8, body_fs=6.75)
        _draw_box(ax, 0.235, 0.16, 0.23, 0.73,
                  "1. Project (State Mapping)",
                  "Fixed 6-Tool Substrate Sync\n"
                  "• OOXML style inheritance & isolated\n"
                  "  LibreOffice formula-cache recalc\n"
                  "• PDF AcroForm widget binding\n"
                  "• Shadow-DOM refs & F_user delta filter\n"
                  "  (keeps live sessionStorage)\n"
                  "• On-demand ruler-overlaid PNGs",
                  fc="#EFF6FF", ec="#60A5FA", tc=NAVY, lw=1.2, title_fs=7.8, body_fs=6.5)
        _draw_box(ax, 0.50, 0.16, 0.23, 0.73,
                  "2. Anchor (Retention & Sync)",
                  "Deterministic Pruning & Lifecycles\n"
                  "• 12K head/tail cap + prune tool outputs\n"
                  "  older than 18 tool msgs (>900 -> 320+120)\n"
                  "• At >65K est. tokens or >72 msgs, keep\n"
                  "  last 26 msgs & re-inject K_t and P_t\n"
                  "• Out-of-tree tx + app exit & WAL sync",
                  fc="#FFFBEB", ec="#FBBF24", tc="#92400E", lw=1.2, title_fs=7.8, body_fs=6.45)
        _draw_box(ax, 0.765, 0.16, 0.225, 0.73,
                  "3. Verify (Guarded Review)",
                  "Evaluator-Isolated Review Scheduling\n"
                  "• Deterministic Scan W(s_T):\n"
                  "  0B/corrupt files, None caches, open apps\n"
                  "• Snapshot-Guarded Clean Verifier:\n"
                  "  Python assert & ask_user reconciliation\n"
                  "  (<1800s or alert; tar rollback if defects rise)",
                  fc="#F0FDF4", ec="#34D399", tc=TEAL, lw=1.2, title_fs=7.8, body_fs=6.45)

    for x0, x1 in [(0.20, 0.235), (0.465, 0.50), (0.73, 0.765)]:
        ax.annotate("", xy=(x1, 0.52), xytext=(x0, 0.52),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.28,head_length=0.38", lw=1.5, color=INK))

    ax.annotate("", xy=(0.35, 0.15), xytext=(0.88, 0.15),
                arrowprops=dict(arrowstyle="-|>,head_width=0.25,head_length=0.35",
                                connectionstyle="arc3,rad=0.07", lw=1.25, color=CRIMSON, linestyle="--"))
    fb_txt = (
        "检测到产物异常或遗漏项 → 完成针对性修补（若监控缺陷数增加则自动回滚 tar 快照）"
        if lang == "zh"
        else "Detected artifact defect or missed check -> targeted repair (with watcher-defect tar rollback guard)"
    )
    ax.text(0.615, 0.03, fb_txt, ha="center", va="center", fontsize=7.2, fontweight="bold", color=CRIMSON)

    return _save_fig(fig, lang, "fig2_acl_architecture")


def build_fig3_main_results(pm: dict, lang: str = "zh") -> Path:
    fig = plt.figure(figsize=(11.6, 3.45), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.17, right=0.985, top=0.88, bottom=0.16, width_ratios=[0.96, 1.24], wspace=0.24)

    ax_a = fig.add_subplot(gs[0, 0])
    _clean_ax(ax_a, grid_axis="x")

    v2_f = pm["osworld_v2_full"]
    raw_b = float(v2_f["raw_dsh"]["binary_pct"])
    raw_p = float(v2_f["raw_dsh"]["mean_pct"])
    sa_b = float(v2_f["stateact_hy4"]["binary_pct"])
    sa_p = float(v2_f["stateact_hy4"]["mean_pct"])
    zn_b = float(v2_f["zen_hy4"]["binary_pct"])
    zn_p = float(v2_f["zen_hy4"]["mean_pct"])

    if lang == "zh":
        ax_a.set_title("a  OSWorld 2.0（108 题）全量同基座与公开基线对比", loc="left", fontsize=9.0, fontweight="bold", color=INK, pad=6)
        models = [
            "Qwen 3.7-Plus (原论文 GUI)",
            "DeepSeek-Harness (HY4)",
            "GPT-5.5 (原论文 GUI)",
            "StateAct* (本地复现, HY4)",
            "Claude Opus 4.8 (原论文 GUI)",
            "Zen Agent (HY4)",
            "MiniMax M3.1 Flash* (自报 GUI)",
            "StateAct (Opus 4.8)",
            "GPT-5.6 Sol (官方实测 GUI)",
            "Claude Opus 5 (官方 v26.08)",
            "Claude Opus 5 max (官方 v2.1)",
        ]
    else:
        ax_a.set_title("a  OSWorld 2.0 (108 Tasks): Same-Model & Public Baselines", loc="left", fontsize=8.9, fontweight="bold", color=INK, pad=6)
        models = [
            "Qwen 3.7-Plus (Official GUI)",
            "DeepSeek-Harness (HY4)",
            "GPT-5.5 (Official GUI)",
            "StateAct* (Local, HY4)",
            "Claude Opus 4.8 (Official GUI)",
            "Zen Agent (HY4)",
            "MiniMax M3.1 Flash* (Self-Rep.)",
            "StateAct (Opus 4.8)",
            "GPT-5.6 Sol (Official GUI)",
            "Claude Opus 5 (Official v26.08)",
            "Claude Opus 5 max (Official v2.1)",
        ]

    b_vals = [2.80, raw_b, 13.00, sa_b, 20.60, zn_b, 26.85, 26.90, 27.34, 31.43, 44.33]
    p_vals = [21.50, raw_p, 49.50, sa_p, 54.80, zn_p, 62.01, 61.60, 62.72, 68.31, 77.67]
    p_cats = ["gui", "cli", "gui", "cli", "gui", "zen", "gui_hat", "cli", "gui", "gui", "gui"]
    for idx_chk in range(len(b_vals) - 1):
        assert b_vals[idx_chk] <= b_vals[idx_chk + 1], f"Fig 3a Binary not ascending at {idx_chk}"
    ym = np.arange(len(models))
    h = 0.36

    pal3 = {
        "zen": ("#DC2626", "#FCA5A5", "#7F1D1D", "#991B1B", None),
        "gui": ("#2563EB", "#BFDBFE", "#1E3A8A", "#1E40AF", None),
        "gui_hat": ("#2563EB", "#BFDBFE", "#1E3A8A", "#1E40AF", "//"),
        "cli": ("#059669", "#A7F3D0", "#064E3B", "#065F46", None),
    }

    for i in range(len(models)):
        cb, cp, ec, tc, hat = pal3[p_cats[i]]
        is_z = p_cats[i] == "zen"
        ax_a.barh(ym[i] - h / 2, b_vals[i], height=h, color=cb, edgecolor=ec, lw=0.55, hatch=hat, alpha=0.86 if hat else 1.0)
        ax_a.barh(ym[i] + h / 2, p_vals[i], height=h, color=cp, edgecolor=ec, lw=0.55, hatch=hat, alpha=0.86 if hat else 1.0)
        ax_a.text(b_vals[i] + 0.8, ym[i] - h / 2, f"{b_vals[i]:.2f}%", va="center",
                  fontsize=6.3, fontweight="bold" if is_z else "normal", color=tc)
        ax_a.text(p_vals[i] + 0.8, ym[i] + h / 2, f"{p_vals[i]:.1f}%", va="center",
                  fontsize=6.15, fontweight="bold" if is_z else "normal", color=tc)

    ax_a.invert_yaxis()  # Top-to-bottom ascending order (2.80% at top -> 44.33% at bottom)
    ax_a.set_yticks(ym)
    ax_a.set_yticklabels(models, fontsize=6.75)
    ax_a.set_xlim(0, 96)
    ax_a.set_xlabel("二值完成率(深) / 子目标部分分(浅) (%)" if lang == "zh" else "Binary (Dark) / Partial (Light) (%)", fontsize=8.0, fontweight="bold")
    leg_a = [
        mpatches.Patch(facecolor="#DC2626", edgecolor="#7F1D1D", label="Zen Agent"),
        mpatches.Patch(facecolor="#2563EB", edgecolor="#1E3A8A", label="GUI 为主智能体" if lang == "zh" else "GUI-Primary Agents"),
        mpatches.Patch(facecolor="#059669", edgecolor="#064E3B", label="CLI 为主智能体" if lang == "zh" else "CLI-Primary Agents"),
    ]
    ax_a.legend(handles=leg_a, loc="upper right", fontsize=6.25, ncol=1, frameon=True, edgecolor=BORDER, framealpha=0.96)

    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="y")
    wf_tuples = sorted(
        zip(
            ["Vis.", "Aud.", "Know.", "CAD.", "Gra.", "Doc.", "Vid.", "Sheet.", "Slide.", "Comm.", "Game", "Web"],
            [54.9, 42.9, 22.4, 67.3, 9.8, 64.1, 60.5, 47.2, 46.9, 50.0, 100.0, 35.3],
            [47.1, 73.5, 42.9, 46.9, 51.2, 51.3, 60.5, 61.1, 78.1, 70.0, 84.2, 88.2],
            [66.7, 81.6, 81.6, 73.5, 48.8, 56.4, 86.8, 41.7, 65.6, 95.0, 100.0, 35.3],
            [60.8, 44.9, 53.1, 67.3, 75.6, 82.1, 55.3, 58.3, 78.1, 100.0, 94.7, 64.7],
        ),
        key=lambda t: t[4],
    )
    wfs = [t[0] for t in wf_tuples]
    cli_orig = [t[1] for t in wf_tuples]
    gui_gpt54 = [t[2] for t in wf_tuples]
    cli_patch = [t[3] for t in wf_tuples]
    zen_vals = [t[4] for t in wf_tuples]

    x = np.arange(len(wfs))
    w = 0.25
    ax_b.bar(x - w, cli_orig, width=w, color="#059669", edgecolor="#064E3B", lw=0.5, alpha=0.88,
             label="CLI 为主技能代理 (Codex 5.5: 48.2%)" if lang == "zh" else "CLI-Primary Skill Agent (Codex 5.5: 48.2%)")
    ax_b.bar(x, gui_gpt54, width=w, color="#2563EB", edgecolor="#1E3A8A", lw=0.5, alpha=0.88,
             label="GUI 为主屏幕代理 (GPT-5.4: 59.1%)" if lang == "zh" else "GUI-Primary Screen Agent (GPT-5.4: 59.1%)")
    ax_b.bar(x + w, zen_vals, width=w, color="#DC2626", edgecolor="#7F1D1D", lw=0.5,
             label="Zen Agent (66.1%)")
    ax_b.plot(x + w, cli_patch, linestyle="--", marker="D", markersize=3.8, linewidth=1.15, color="#065F46",
              label="含验证器补丁 CLI 参照 (69.3%*)" if lang == "zh" else "Grader-Patched CLI Ref. (69.3%*)")

    ax_b.set_xticks(x)
    ax_b.set_xticklabels(wfs, fontsize=7.5, rotation=18)
    ax_b.set_ylim(0, 128)
    ax_b.set_ylabel("完整通过率 (%)" if lang == "zh" else "Full Pass Rate (%)", fontsize=8.1, fontweight="bold")
    title_b = (
        "b  GCBench（440 题，12 类工作流：三种动作空间设置对比）"
        if lang == "zh"
        else "b  GCBench (440 Tasks Across 12 Workflows: Three Action Settings)"
    )
    ax_b.set_title(title_b, loc="left", fontsize=8.95, fontweight="bold", color=INK, pad=6)
    ax_b.legend(loc="upper left", fontsize=6.45, ncol=2, frameon=True, edgecolor=BORDER, framealpha=0.95)

    return _save_fig(fig, lang, "fig3_acl_main_results")


def build_fig4_ablation_generality(pm: dict, lang: str = "zh") -> Path:
    osw_f = pm["osworld_verified_full"]
    v2_f = pm["osworld_v2_full"]
    ext = pm["external_archives"]

    fig = plt.figure(figsize=(11.6, 3.50), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.055, right=0.985, top=0.87, bottom=0.22, width_ratios=[1.22, 0.98], wspace=0.21)

    # Panel (a): Full OSWorld-Verified (361 tasks across all 10 official domains, fixed HY4)
    ax_a = fig.add_subplot(gs[0, 0])
    _clean_ax(ax_a, grid_axis="y")

    dom_specs = sorted(
        [
            ("chrome", "Chrome\n(46)"),
            ("vlc", "VLC\n(17)"),
            ("os", "OS\n(24)"),
            ("multi_apps", "Multi\n(93)"),
            ("thunderbird", "Mail\n(15)"),
            ("libreoffice_writer", "Writer\n(23)"),
            ("vs_code", "VSCode\n(23)"),
            ("libreoffice_calc", "Calc\n(47)"),
            ("libreoffice_impress", "Impress\n(47)"),
            ("gimp", "GIMP\n(26)"),
        ],
        key=lambda kv: (
            float(osw_f["zen_hy4"]["by_domain_361"][kv[0]]["mean_pct"]),
            float(osw_f["zen_hy4"]["by_domain_361"][kv[0]]["binary_pct"]),
        ),
    )
    raw_d = [float(osw_f["raw_dsh"]["by_domain_361"][k]["mean_pct"]) for k, _ in dom_specs]
    sa_d = [float(osw_f["stateact_hy4"]["by_domain_361"][k]["mean_pct"]) for k, _ in dom_specs]
    zn_d = [float(osw_f["zen_hy4"]["by_domain_361"][k]["mean_pct"]) for k, _ in dom_specs]

    xa = np.arange(len(dom_specs))
    w3 = 0.26
    ax_a.bar(xa - w3, raw_d, width=w3, color="#A7F3D0", edgecolor="#064E3B", lw=0.5,
             label="DeepSeek-Harness (HY4)" if lang == "zh" else "DeepSeek-Harness (HY4)")
    ax_a.bar(xa, sa_d, width=w3, color="#059669", edgecolor="#064E3B", lw=0.5,
             label="StateAct* (HY4 全量 361 题)" if lang == "zh" else "StateAct* (HY4, Full 361)")
    ax_a.bar(xa + w3, zn_d, width=w3, color="#DC2626", edgecolor="#7F1D1D", lw=0.55,
             label="Zen Agent (HY4 全量 361 题)" if lang == "zh" else "Zen Agent (HY4, Full 361)")

    for i in range(len(dom_specs)):
        ax_a.text(xa[i] + w3, zn_d[i] + 1.1, f"{zn_d[i]:.0f}", ha="center", va="bottom",
                  fontsize=5.9, fontweight="bold", color="#991B1B")

    if lang == "zh":
        ax_a.set_title("a  OSWorld-Verified 全量 361 题十大官方领域同模型（HY4）机制对比",
                       loc="left", fontsize=8.5, fontweight="bold", color=INK, pad=6)
    else:
        ax_a.set_title("a  OSWorld-Verified (Full 361 Tasks, 10 Domains): Fixed-HY4 Mechanism Contrast",
                       loc="left", fontsize=8.45, fontweight="bold", color=INK, pad=6)

    ax_a.set_xticks(xa)
    ax_a.set_xticklabels([lbl for _, lbl in dom_specs], fontsize=6.45)
    ax_a.set_ylim(0, 118)
    ax_a.set_ylabel("连续均分 (%)" if lang == "zh" else "Mean Task Score (%)", fontsize=8.1, fontweight="bold")
    ax_a.legend(loc="upper left", fontsize=6.15, ncol=2, frameon=True, edgecolor=BORDER, framealpha=0.95)

    # Panel (b): Full OSWorld 2.0 (108 Workflows) Score-Strata & Full-Benchmark Scope Boundary
    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="y")

    r_st = v2_f["raw_dsh"]["strata"]
    s_st = v2_f["stateact_hy4"]["strata"]
    z_st = v2_f["zen_hy4"]["strata"]

    strata_cats = [
        "= 1.00\n(Full Pass)" if lang == "en" else "= 1.00\n(满分全通)",
        "[0.70, 1.00)\n(Near-Complete)" if lang == "en" else "[0.70, 1.00)\n(高完成度)",
        "(0.00, 0.70)\n(Partial)" if lang == "en" else "(0.00, 0.70)\n(部分进展)",
        "= 0.00\n(Non-Vis. Zero)" if lang == "en" else "= 0.00\n(非视觉零分)",
    ]
    r_cnts = [r_st["pass_100"], r_st["high_070_100"], r_st["mid_000_070"], r_st["zero_non_visual"]]
    s_cnts = [s_st["pass_100"], s_st["high_070_100"], s_st["mid_000_070"], s_st["zero_non_visual"]]
    z_cnts = [z_st["pass_100"], z_st["high_070_100"], z_st["mid_000_070"], z_st["zero_non_visual"]]

    xb = np.arange(len(strata_cats))
    wb = 0.25
    ax_b.bar(xb - wb, r_cnts, width=wb, color="#A7F3D0", edgecolor="#064E3B", lw=0.55,
             label="DeepSeek-Harness (108题)" if lang == "zh" else "DeepSeek-Harness (108)")
    ax_b.bar(xb, s_cnts, width=wb, color="#059669", edgecolor="#064E3B", lw=0.55,
             label="StateAct* (HY4, 108题)" if lang == "zh" else "StateAct* (HY4, 108)")
    ax_b.bar(xb + wb, z_cnts, width=wb, color="#DC2626", edgecolor="#7F1D1D", lw=0.55,
             label="Zen Agent (HY4, 108题)" if lang == "zh" else "Zen Agent (HY4, 108)")

    for i in range(len(strata_cats)):
        ax_b.text(xb[i] - wb, r_cnts[i] + 1.2, str(r_cnts[i]), ha="center", va="bottom", fontsize=6.2, color="#065F46")
        ax_b.text(xb[i], s_cnts[i] + 1.2, str(s_cnts[i]), ha="center", va="bottom", fontsize=6.2, color="#065F46")
        ax_b.text(xb[i] + wb, z_cnts[i] + 1.2, str(z_cnts[i]), ha="center", va="bottom", fontsize=6.5, fontweight="bold", color="#991B1B")

    if lang == "zh":
        ax_b.set_title("b  OSWorld 2.0 全量 108 题得分分层任务数分布（另含 5 道实时视觉题）",
                       loc="left", fontsize=8.45, fontweight="bold", color=INK, pad=6)
    else:
        ax_b.set_title("b  OSWorld 2.0 (Full 108 Workflows) Checkpoint Score-Strata Counts",
                       loc="left", fontsize=8.45, fontweight="bold", color=INK, pad=6)

    ax_b.set_xticks(xb)
    ax_b.set_xticklabels(strata_cats, fontsize=6.6)
    ax_b.set_ylim(0, 105)
    ax_b.set_ylabel("任务数量 (道)" if lang == "zh" else "Number of Workflows", fontsize=8.1, fontweight="bold")
    ax_b.legend(loc="upper left", fontsize=6.25, ncol=1, frameon=True, edgecolor=BORDER, framealpha=0.95)

    return _save_fig(fig, lang, "fig4_acl_ablation_generality")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()
    pm = load_all_paper_metrics(strict_complete=not args.allow_partial)
    for lang in ("zh", "en"):
        f1 = build_fig1_teaser(pm, lang)
        f2 = build_fig2_architecture(lang)
        f3 = build_fig3_main_results(pm, lang)
        f4 = build_fig4_ablation_generality(pm, lang)
        print(f"[{lang}] Generated: {f1.name}, {f2.name}, {f3.name}, {f4.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
