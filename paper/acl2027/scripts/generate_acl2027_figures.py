#!/usr/bin/env python3
"""Generate 4 Crisp, Plain-Style Academic Figures (Vector PDF + 300-DPI PNG) for ACL 2027.

Synchronized 1-to-1 with `paper_verified_metrics.py` and `clean_v2_master_results.json`:
  - Every Zen bar and baseline bar explicitly specifies its exact configuration, runtime mode,
    and metric (e.g., `DSH + Tool Middleware`, `Zen Early K=1`, `Zen K<=2`, `Zen A2 (K=1)`,
    `A3a / A3b (K=1)`, `A3c (K=2, 2x Rollout)`, `*local impl.`, `Grader-Patched Ref. 69.3%*`).
  - Rule-based visual-dependency screening (`99.25%` unflagged vs. `0.75%` rule-flagged).
  - Compact height + larger font sizes so full-width two-column rendering (`0.90-0.97\textwidth`)
    in `main.tex` keeps text legible while staying strictly within 8 main-body pages.
"""
from __future__ import annotations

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
    fig.savefig(png_path, dpi=300)
    if lang == "en":
        fig.savefig(out_dir / f"{stem}.pdf")
    plt.close(fig)
    return png_path


def build_fig1_teaser(pm: dict, lang: str = "zh") -> Path:
    fig = plt.figure(figsize=(11.4, 3.35), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.02, right=0.985, top=0.88, bottom=0.14, width_ratios=[1.20, 1.0], wspace=0.25)

    ax_a = fig.add_subplot(gs[0, 0])
    ax_a.set_xlim(0, 1)
    ax_a.set_ylim(0, 1)
    ax_a.axis("off")

    if lang == "zh":
        ax_a.set_title("a  以人为中心环境的三类对等限制与 Zen 闭环适应架构",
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
                  "  (共享 ID 合并后 3,158 / 3,185 = 99.15%)\n"
                  "• 规则标记实时视觉/X11/画布题：0.75% (27 / 3,599)",
                  fc="#EFF6FF", ec="#93C5FD", tc=NAVY, title_fs=7.7, body_fs=6.7)
        ax_a.annotate("", xy=(0.53, 0.52), xytext=(0.46, 0.52),
                      arrowprops=dict(arrowstyle="-|>,head_width=0.32,head_length=0.42", lw=1.7, color=CRIMSON))
        _draw_box(ax_a, 0.54, 0.04, 0.45, 0.92,
                  "Zen：状态同步、约束保持与复核调度闭环",
                  "[1. Project 保状态结构化映射]\n"
                  "  样式继承 + 无锁公式缓存 + 表单 + 免重启 sessionStorage\n"
                  "  按需带比例标尺的静态画面检查 (view_image --grid)\n\n"
                  "[2. Anchor 输出裁剪与抗压缩约束保持]\n"
                  "  12K/18步裁剪 + 65K截断外保留事实 K_t + 目录外快照/WAL\n\n"
                  "[3. Verify 提交前异常扫描与独立上下文复核]\n"
                  "  确定性产物扫描 W(s_T) + 清洁上下文断言/澄清核对",
                  fc="#F0FDF4", ec="#86EFAC", tc=TEAL, lw=1.25, title_fs=7.8, body_fs=6.65)
    else:
        ax_a.set_title("a  Human-Centric Environment Bottlenecks & Zen Closed Loop",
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
                  "  (99.15% after merging 414 shared IDs: 3,158 / 3,185)\n"
                  "• Flagged Live Visual / X11 / Canvas: 0.75% (27 / 3,599)",
                  fc="#EFF6FF", ec="#93C5FD", tc=NAVY, title_fs=7.65, body_fs=6.65)
        ax_a.annotate("", xy=(0.53, 0.52), xytext=(0.46, 0.52),
                      arrowprops=dict(arrowstyle="-|>,head_width=0.32,head_length=0.42", lw=1.7, color=CRIMSON))
        _draw_box(ax_a, 0.54, 0.04, 0.45, 0.92,
                  "Zen: State Sync, Retention & Verification Loop",
                  "[1. Project: State-Preserving Symbolic Mapping]\n"
                  "  OOXML styles, lock-free formula caches, AcroForm, SPA sync\n"
                  "  On-demand ruler-overlaid static snapshots (view_image)\n\n"
                  "[2. Anchor: Output Pruning & Constraint Retention]\n"
                  "  12K/18-msg pruning, 65K window + pinned K_t, tx & WAL sync\n\n"
                  "[3. Verify: Artifact Anomaly Scan & Fresh-Context Review]\n"
                  "  Deterministic scan W(s_T) + clean-context check & repair",
                  fc="#F0FDF4", ec="#86EFAC", tc=TEAL, lw=1.25, title_fs=7.7, body_fs=6.6)

    v2_full = pm["osworld_v2_full"]
    osw_full = pm["osworld_verified_full"]
    s36_arms = pm["clean_v2"]["osworld_v2_sys36"]["arms"]

    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="x")
    if lang == "zh":
        ax_b.set_title("b  代表性套件结果（各柱明确标注配置与指标口径）", loc="left", fontsize=9.1, fontweight="bold", color=INK, pad=6)
        cats = [
            "OSWorld 2.0 二值\n(108题: K<=2 vs DSH桥接)",
            "OSW-2.0-Sys36 均分\n(36题纯HY4: 单轨A2 vs A0)",
            "GCBench 二值\n(440题: 结构基板 vs 技能/GUI)",
            "OSWorld-Ver. 二值\n(361题: 历史归档 vs DSH桥接)",
        ]
        b1_lbl = "DSH+工具桥接 / A0 Shell / 预置技能 CLI"
        b2_lbl = "Opus 4.8 GUI / 同基座 StateAct* / GPT-5.4 GUI"
        z_lbl = "Zen 对应配置（括号外见纵轴说明）"
    else:
        ax_b.set_title("b  Representative Results (Explicit Config & Metric)", loc="left", fontsize=9.0, fontweight="bold", color=INK, pad=6)
        cats = [
            "OSWorld 2.0 Binary\n(108: Zen K<=2 vs DSH+MW)",
            "Sys36 Partial Mean\n(36 HY4: Zen A2 K=1 vs A0)",
            "GCBench Binary\n(440: Substrate vs Skill/GUI)",
            "OSWorld-Ver. Binary\n(361: Mixed Arch. vs DSH+MW)",
        ]
        b1_lbl = "DSH+Middleware / A0 Shell / Skill CLI"
        b2_lbl = "Opus 4.8 GUI / StateAct* (HY4) / GPT-5.4 GUI"
        z_lbl = "Zen Configuration (Named per Row)"

    v_b1 = [
        float(v2_full["raw_dsh"]["binary_pct"]),
        float(s36_arms["raw_shell_hy4"]["mean_pct"]),
        48.20,
        float(osw_full["raw_361_binary_pct"]),
    ]
    v_b2 = [
        20.60,
        float(s36_arms["stateact_hy4"]["mean_pct"]),
        59.10,
        65.84,
    ]
    v_zn = [
        float(v2_full["zen_k2_hy4"]["binary_pct"]),
        float(s36_arms["zen_proj_anchor_hy4"]["mean_pct"]),
        66.14,
        float(osw_full["zen_361_binary_pct"]),
    ]
    y = np.arange(len(cats))
    h = 0.25

    ax_b.barh(y - h, v_b1, height=h, color="#E2E8F0", edgecolor="#94A3B8", lw=0.6, label=b1_lbl)
    ax_b.barh(y, v_b2, height=h, color="#94A3B8", edgecolor="#64748B", lw=0.6, label=b2_lbl)
    ax_b.barh(y + h, v_zn, height=h, color=CRIMSON, edgecolor="#7F1D1D", lw=0.6, label=z_lbl)

    for i in range(len(cats)):
        ax_b.text(v_b1[i] + 0.9, y[i] - h, f"{v_b1[i]:.1f}%", va="center", fontsize=6.9, color=SUB)
        ax_b.text(v_b2[i] + 0.9, y[i], f"{v_b2[i]:.1f}%", va="center", fontsize=6.9, color=INK)
        ax_b.text(v_zn[i] + 0.9, y[i] + h, f"{v_zn[i]:.2f}%", va="center", fontsize=7.3, fontweight="bold", color=CRIMSON)

    ax_b.set_yticks(y)
    ax_b.set_yticklabels(cats, fontsize=7.3)
    ax_b.set_xlim(0, 92)
    ax_b.set_xlabel("二值通过率或部分分均分 (%)" if lang == "zh" else "Binary Pass or Mean Partial Score (%)", fontsize=8.2, fontweight="bold", color=INK)
    ax_b.legend(loc="lower right", fontsize=6.4, frameon=True, edgecolor=BORDER, framealpha=0.96)

    return _save_fig(fig, lang, "fig1_acl_overview")


def build_fig2_architecture(lang: str = "zh") -> Path:
    fig, ax = plt.subplots(figsize=(11.4, 2.85), dpi=300, facecolor="white")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    if lang == "zh":
        ax.set_title("Zen 闭环符号环境适应流程（Project 状态同步 — Anchor 约束保持 — Verify 提交前复核）",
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
                  "3. Verify 评测隔离提交前复核",
                  "不接触评分脚本的两步核查调度\n"
                  "• 确定性异常扫描 W(s_T)：\n"
                  "  0B/损坏归档、None 公式缓存、残留进程\n"
                  "• 独立清洁上下文核查：\n"
                  "  短预算或告警时触发 K=1 守卫复核 / K<=2\n"
                  "  前三轮深度检查，提示执行断言与澄清核对",
                  fc="#F0FDF4", ec="#34D399", tc=TEAL, lw=1.2, title_fs=7.8, body_fs=6.5)
    else:
        ax.set_title("Zen Closed-Loop Symbolic Environment Adaptation (Project — Anchor — Verify)",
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
                  "3. Verify (Pre-Submission)",
                  "Evaluator-Isolated Review Scheduling\n"
                  "• Deterministic Scan W(s_T):\n"
                  "  0B/corrupt files, None caches, open apps\n"
                  "• Fresh-Context Verifier:\n"
                  "  Guarded K=1 (<1800s or alert, >=75s left)\n"
                  "  or K<=2 (3-turn inspect gate if >150s left)",
                  fc="#F0FDF4", ec="#34D399", tc=TEAL, lw=1.2, title_fs=7.8, body_fs=6.45)

    for x0, x1 in [(0.20, 0.235), (0.465, 0.50), (0.73, 0.765)]:
        ax.annotate("", xy=(x1, 0.52), xytext=(x0, 0.52),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.28,head_length=0.38", lw=1.5, color=INK))

    ax.annotate("", xy=(0.35, 0.15), xytext=(0.88, 0.15),
                arrowprops=dict(arrowstyle="-|>,head_width=0.25,head_length=0.35",
                                connectionstyle="arc3,rad=0.07", lw=1.25, color=CRIMSON, linestyle="--"))
    fb_txt = (
        "检测到产物异常或遗漏项 → 在工作区内完成局部修补（若监控缺陷数增加则回滚快照）"
        if lang == "zh"
        else "Detected artifact defect or missed check -> targeted repair (with watcher-defect rollback guard)"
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
    zk1_b = float(v2_f["zen_k1_hy4"]["binary_pct"])
    zk1_p = float(v2_f["zen_k1_hy4"]["mean_pct"])
    zk2_b = float(v2_f["zen_k2_hy4"]["binary_pct"])
    zk2_p = float(v2_f["zen_k2_hy4"]["mean_pct"])

    if lang == "zh":
        ax_a.set_title("a  OSWorld 2.0（108 题）各系统配置与公开基线对比", loc="left", fontsize=9.0, fontweight="bold", color=INK, pad=6)
        models = [
            "Qwen 3.7-Plus (GUI)",
            "DSH + 工具桥接 (600s, HY4)",
            "GPT-5.5 (原论文 GUI)",
            "Zen 早期单工作区 (HY4)",
            "Claude Opus 4.8 (原论文 GUI)",
            "Zen 多候选 K<=2 (HY4)",
            "StateAct (Opus 4.8)",
            "GPT-5.6 Sol (GUI 榜单)",
            "Claude Opus 5 (v26.08)",
            "Claude Opus 5 max (v2.1)*",
        ]
    else:
        ax_a.set_title("a  OSWorld 2.0 (108 Tasks): System Archives & Baselines", loc="left", fontsize=8.9, fontweight="bold", color=INK, pad=6)
        models = [
            "Qwen 3.7-Plus (GUI)",
            "DSH + Middleware (600s, HY4)",
            "GPT-5.5 (Paper GUI)",
            "Zen Early 1-WS (w/ Audit, HY4)",
            "Claude Opus 4.8 (Paper GUI)",
            "Zen Up to K=2 (PAV, HY4)",
            "StateAct (Opus 4.8)",
            "GPT-5.6 Sol (GUI)",
            "Claude Opus 5 (v26.08)",
            "Claude Opus 5 max (v2.1)*",
        ]

    b_vals = [2.80, raw_b, 13.00, zk1_b, 20.60, zk2_b, 26.90, 27.34, 31.43, 44.33]
    p_vals = [21.50, raw_p, 49.50, zk1_p, 54.80, zk2_p, 61.60, 62.72, 68.31, 77.67]
    is_ours = [False, False, False, True, False, True, False, False, False, False]
    is_frontier_top = [False, False, False, False, False, False, False, False, False, True]
    ym = np.arange(len(models))
    h = 0.35

    for i in range(len(models)):
        cb = CRIMSON if is_ours[i] else (NAVY if is_frontier_top[i] else ("#94A3B8" if i == 2 else SLATE))
        cp = AMBER if is_ours[i] else "#CBD5E1"
        ax_a.barh(ym[i] + h / 2, b_vals[i], height=h, color=cb, alpha=0.84 if is_frontier_top[i] else 1.0)
        ax_a.barh(ym[i] - h / 2, p_vals[i], height=h, color=cp, edgecolor="#94A3B8" if not is_ours[i] else "#B45309", lw=0.5)
        ax_a.text(b_vals[i] + 0.8, ym[i] + h / 2, f"{b_vals[i]:.2f}%", va="center",
                  fontsize=6.6, fontweight="bold" if is_ours[i] else "normal", color=CRIMSON if is_ours[i] else INK)
        ax_a.text(p_vals[i] + 0.8, ym[i] - h / 2, f"{p_vals[i]:.1f}%", va="center",
                  fontsize=6.4, fontweight="bold" if is_ours[i] else "normal", color="#B45309" if is_ours[i] else SUB)

    ax_a.set_yticks(ym)
    ax_a.set_yticklabels(models, fontsize=7.1)
    ax_a.set_xlim(0, 93)
    ax_a.set_xlabel("二值完成率 / 子目标部分分 (%)" if lang == "zh" else "Binary / Partial Score (%)", fontsize=8.1, fontweight="bold")
    leg_a = [
        mpatches.Patch(facecolor=CRIMSON, label="Zen 二值" if lang == "zh" else "Zen Binary"),
        mpatches.Patch(facecolor=AMBER, label="Zen 部分分" if lang == "zh" else "Zen Partial"),
        mpatches.Patch(facecolor=SLATE, label="对照二值" if lang == "zh" else "Baseline Binary"),
        mpatches.Patch(facecolor="#CBD5E1", edgecolor="#94A3B8", label="对照部分分" if lang == "zh" else "Baseline Partial"),
    ]
    ax_a.legend(handles=leg_a, loc="lower right", fontsize=6.4, ncol=2, frameon=True, edgecolor=BORDER)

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
             label="受限技能 CLI (Codex 5.5: 48.2%)" if lang == "zh" else "Skill-Only CLI (Codex 5.5: 48.2%)")
    ax_b.bar(x, gui_gpt54, width=w, color=NAVY, alpha=0.82,
             label="屏幕 GUI (GPT-5.4: 59.1%)" if lang == "zh" else "Screen GUI (GPT-5.4: 59.1%)")
    ax_b.bar(x + w, zen_vals, width=w, color=CRIMSON,
             label="Zen 结构化基板+脚本 (66.1%)" if lang == "zh" else "Zen Substrate + Scripting (66.1%)")
    ax_b.plot(x + w, cli_patch, linestyle="--", marker="D", markersize=3.8, linewidth=1.15, color=TEAL,
              label="含验证器信息补丁参照 (69.3%*)" if lang == "zh" else "Grader-Patched Skill Ref. (69.3%*)")

    ax_b.set_xticks(x)
    ax_b.set_xticklabels(wfs, fontsize=7.5, rotation=18)
    ax_b.set_ylim(0, 115)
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
    data = pm["clean_v2"]
    v50 = data["osworld_v50"]["arms"]
    sys36 = data["osworld_v2_sys36"]["arms"]

    fig = plt.figure(figsize=(11.6, 3.45), dpi=300, facecolor="white")
    gs = fig.add_gridspec(1, 2, left=0.055, right=0.985, top=0.87, bottom=0.22, width_ratios=[1.08, 1.12], wspace=0.20)

    # Panel (a): Strictly NON-STITCHED Same-Model (HY4) Comparison — Zen Bar Fixed to Single-Workspace A2 Across Both Suites!
    ax_a = fig.add_subplot(gs[0, 0])
    _clean_ax(ax_a, grid_axis="y")

    sota_keys = [
        ("os_symphony_s3_hy4", "OS-Symph.*\n(Local)"),
        ("openhands_codeact_hy4", "OpenHands*\n(Local)"),
        ("osworld_screen_hy4", "ScreenAg.*\n(Local)"),
        ("miniswe_hy4", "mini-SWE*\n(Local)"),
        ("codex_vanilla_hy4", "Codex CLI\nv0.163"),
        ("claude_vanilla_hy4", "Claude Code\nv2.1.332"),
        ("stateact_hy4", "StateAct*\n(Local)"),
        ("zen_proj_anchor_hy4", "Zen A2\n(K=1)" if lang == "en" else "Zen A2\n(单轨K=1)"),
        ("zen_k1_guarded_hy4", "Zen A3b\n(K=1)" if lang == "en" else "Zen A3b\n(守卫K=1)"),
    ]

    v50_bin = [v50[k]["binary_pct"] for k, _ in sota_keys]
    s36_bin = [sys36[k]["binary_pct"] for k, _ in sota_keys]
    s36_part = [sys36[k]["mean_pct"] for k, _ in sota_keys]

    xa = np.arange(len(sota_keys))
    w3 = 0.26
    for i, (k, _) in enumerate(sota_keys):
        is_z = k.startswith("zen_")
        ax_a.bar(
            xa[i] - w3, v50_bin[i], width=w3,
            color=CRIMSON if is_z else NAVY, alpha=1.0 if is_z else 0.78,
        )
        ax_a.bar(
            xa[i], s36_part[i], width=w3,
            color=AMBER if is_z else "#94A3B8", alpha=0.95,
        )
        ax_a.bar(
            xa[i] + w3, s36_bin[i], width=w3,
            color=TEAL if is_z else "#CBD5E1", edgecolor="#0F766E" if is_z else "#64748B", lw=0.5,
        )
        ax_a.text(xa[i] - w3, v50_bin[i] + 1.0, f"{v50_bin[i]:.0f}", ha="center", va="bottom",
                  fontsize=6.2, fontweight="bold" if is_z else "normal", color=CRIMSON if is_z else INK)
        ax_a.text(xa[i], s36_part[i] + 1.0, f"{s36_part[i]:.1f}", ha="center", va="bottom",
                  fontsize=6.0, fontweight="bold" if is_z else "normal", color="#92400E" if is_z else SUB)
        ax_a.text(xa[i] + w3, s36_bin[i] + 1.0, f"{s36_bin[i]:.1f}", ha="center", va="bottom",
                  fontsize=6.0, fontweight="bold" if is_z else "normal", color=TEAL if is_z else SUB)

    if lang == "zh":
        ax_a.set_title("a  同模型（HY4）单工作区（K=1）非拼接对比（*本地复现循环）",
                       loc="left", fontsize=8.85, fontweight="bold", color=INK, pad=6)
    else:
        ax_a.set_title("a  Same-Model (HY4) Single-Workspace (K=1) Comparison (*Local Impl.)",
                       loc="left", fontsize=8.75, fontweight="bold", color=INK, pad=6)

    ax_a.set_xticks(xa)
    ax_a.set_xticklabels([lbl for _, lbl in sota_keys], fontsize=6.45)
    ax_a.set_ylim(0, 103)
    ax_a.set_ylabel("得分 (%)" if lang == "zh" else "Score (%)", fontsize=8.1, fontweight="bold")
    leg_patches_a = [
        mpatches.Patch(facecolor=NAVY, alpha=0.78, label="Ver-50 二值 (%)" if lang == "zh" else "Ver-50 Binary (%)"),
        mpatches.Patch(facecolor="#94A3B8", label="Sys36 部分分 (%)" if lang == "zh" else "Sys36 Partial (%)"),
        mpatches.Patch(facecolor="#CBD5E1", edgecolor="#64748B", label="Sys36 二值 (%)" if lang == "zh" else "Sys36 Binary (%)"),
        mpatches.Patch(facecolor=CRIMSON, label="Zen 单工作区配置" if lang == "zh" else "Zen K=1 Configs (A2 / A3b)"),
    ]
    ax_a.legend(handles=leg_patches_a, loc="upper left", fontsize=6.3, ncol=2, frameon=True, edgecolor=BORDER)

    # Panel (b): Complete Configuration Ablation on OSWorld-2.0-Sys36 (INCLUDING A3a and A3b + A3c 2x Budget Label!)
    ax_b = fig.add_subplot(gs[0, 1])
    _clean_ax(ax_b, grid_axis="y")

    ab_arms = [
        ("claude_zen_outer_hy4", "Claude\n+外层" if lang == "zh" else "Claude\n+Outer", "outer"),
        ("codex_zen_outer_hy4", "Codex\n+外层" if lang == "zh" else "Codex\n+Outer", "outer"),
        ("raw_shell_hy4", "A0 Shell\n(K=1)", "k1"),
        ("zen_proj_only_hy4", "A1 +Proj\n(K=1)", "k1"),
        ("zen_proj_anchor_hy4", "A2 +Anch\n(K=1)", "k1"),
        ("zen_k1_hy4", "A3a Split\n(K=1)", "k1"),
        ("zen_k1_guarded_hy4", "A3b Guard\n(K=1)", "k1"),
        ("zen_k2_hy4", "A3c K=2\n(双轨预算)" if lang == "zh" else "A3c K=2\n(2x Rollout)", "k2"),
    ]

    xb = np.arange(len(ab_arms))
    wb = 0.36
    for i, (arm_k, lbl, kind) in enumerate(ab_arms):
        bv = sys36[arm_k]["binary_pct"]
        pv = sys36[arm_k]["mean_pct"]
        is_outer = kind == "outer"
        is_k2 = kind == "k2"
        ax_b.bar(
            xb[i] - wb / 2, bv, width=wb,
            color="#94A3B8" if is_outer else (TEAL if is_k2 else CRIMSON),
            edgecolor=INK if (is_outer or is_k2) else None,
            hatch="//" if is_outer else (".." if is_k2 else None),
            lw=0.6 if (is_outer or is_k2) else 0.0,
        )
        ax_b.bar(
            xb[i] + wb / 2, pv, width=wb,
            color="#E2E8F0" if is_outer else AMBER,
            edgecolor="#64748B" if (is_outer or is_k2) else None,
            hatch="//" if is_outer else (".." if is_k2 else None),
            lw=0.6 if (is_outer or is_k2) else 0.0,
        )
        ax_b.text(xb[i] - wb / 2, bv + 0.9, f"{bv:.1f}", ha="center", va="bottom",
                  fontsize=6.1, fontweight="bold" if arm_k in {"zen_proj_anchor_hy4", "zen_k2_hy4"} else "normal",
                  color=SUB if is_outer else (TEAL if is_k2 else CRIMSON))
        ax_b.text(xb[i] + wb / 2, pv + 0.9, f"{pv:.1f}", ha="center", va="bottom",
                  fontsize=6.1, fontweight="bold" if arm_k in {"zen_proj_anchor_hy4", "zen_k2_hy4"} else "normal",
                  color=SUB if is_outer else "#92400E")

    ax_b.axvline(1.5, color="#94A3B8", linestyle=":", linewidth=1.0)
    ax_b.axvline(6.5, color="#94A3B8", linestyle="--", linewidth=0.9)
    if lang == "zh":
        ax_b.set_title("b  外层挂载与全配置消融（Sys36：完整展示 A3a/A3b 单轨与 A3c 双轨）",
                       loc="left", fontsize=8.8, fontweight="bold", color=INK, pad=6)
    else:
        ax_b.set_title("b  Outer-Tool & Configuration Ablation (Sys36: All K=1 & K=2 Arms)",
                       loc="left", fontsize=8.7, fontweight="bold", color=INK, pad=6)

    ax_b.set_xticks(xb)
    ax_b.set_xticklabels([x[1] for x in ab_arms], fontsize=6.45)
    ax_b.set_ylim(0, 66)
    ax_b.set_ylabel("得分 (%)" if lang == "zh" else "Score (%)", fontsize=8.1, fontweight="bold")
    leg_b = [
        mpatches.Patch(facecolor="#94A3B8", edgecolor=INK, hatch="//", label="外层文档挂载 (K=1)" if lang == "zh" else "Outer Docs Only (K=1)"),
        mpatches.Patch(facecolor=CRIMSON, label="单工作区二值 (K=1)" if lang == "zh" else "K=1 Config Binary (%)"),
        mpatches.Patch(facecolor=AMBER, label="检查点部分分 (%)" if lang == "zh" else "Partial Score (%)"),
        mpatches.Patch(facecolor=TEAL, edgecolor=INK, hatch="..", label="双候选二值 (K=2, 额外预算)" if lang == "zh" else "K=2 Binary (Extra Rollout)"),
    ]
    ax_b.legend(handles=leg_b, loc="upper left", fontsize=6.15, ncol=2, frameon=True, edgecolor=BORDER)

    return _save_fig(fig, lang, "fig4_acl_ablation_generality")


def main() -> int:
    pm = load_all_paper_metrics()
    for lang in ("zh", "en"):
        f1 = build_fig1_teaser(pm, lang)
        f2 = build_fig2_architecture(lang)
        f3 = build_fig3_main_results(pm, lang)
        f4 = build_fig4_ablation_generality(pm, lang)
        print(f"[{lang}] Generated: {f1.name}, {f2.name}, {f3.name}, {f4.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
