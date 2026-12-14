#!/usr/bin/env python3
"""Synchronized Core Chinese Sections Reference (`acl2027_sec1_to_sec3.py`).

Note: `build_acl2027_docx.py` is self-contained and builds the full Chinese `.docx`
dynamically from `paper_verified_metrics.py`; this module mirrors the finalized Title
and dynamic Abstract generator for reference.
"""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from paper_verified_metrics import load_all_paper_metrics

TITLE_ZH = "Zen：面向以人为中心计算机环境的符号语言智能体"
TITLE_EN = "Zen: Adapting Human-Centric Computer Environments for Symbolic Language Agents"


def build_abstract_zh() -> str:
    pm = load_all_paper_metrics()
    v2_f = pm["osworld_v2_full"]
    osw_f = pm["osworld_verified_full"]
    return (
        "大语言模型天然擅长离散符号语言推理与代码逻辑，但在真实计算机日常任务中，自主智能体的整体表现仍不理想。"
        "本文认为，核心瓶颈在于现有的计算机任务环境整体是以人为中心设计的，对智能体并不友好："
        "无论是面向人眼浏览的图形界面、面向人工滚动查阅的冗长命令输出与系统日志，"
        "还是面向人工单窗口串行操作的桌面程序生命周期与仅报程序崩溃的错误提示方式，都是围绕人类操作习惯构建的，未能契合大语言模型的符号语言特性。"
        "我们对 12 个公开计算机任务基准共 3,599 道任务的逐题核查表明，99.25% 的任务其目标验证状态均可转化为对结构化数据的符号语言寻址与操作，仅 0.75% 必须依赖连续实时画面反馈；"
        "然而在这 99.25% 的主体任务上，以人为中心的环境仍给符号智能体带来三项平级障碍："
        "（1）软件内部状态（如文档模板样式继承、电子表格公式求值结果、可填写表单控件及浏览器内存会话）隐藏在交互式保存流程背后，直接从外部读写表层文件会导致内部状态失步；"
        "（2）冗长的系统输出与运行日志易引发长程信息遗忘，且文件锁、常驻后台窗口与数据库缓冲写盘机制易与无状态命令产生冲突；"
        "（3）环境仅在程序运行崩溃时返回报错，当命令无报错退出却留下空白计算结果、未提交网页草稿或遗漏要求时，缺乏任何任务级异常信号。\n"
        "围绕大语言模型的符号语言特性，本文提出闭环计算机智能体 Zen，通过“状态映射（Project）—长程保持（Anchor）—提交校验（Verify）”三步闭环对任务环境进行系统适应。"
        f"在物理隔离官方评测器下，单轮盲测 Zen 在长程多应用基准 `OSWorld 2.0`（108 题，固定 `HY4`）上将未适配终端完整通过率从 {v2_f['raw_dsh']['binary_pct']:.2f}% 提升至单轨 $K=1$ 的 {v2_f['zen_k1_hy4']['binary_pct']:.2f}% 与双轨 $K=2$ 的 {v2_f['zen_k2_hy4']['binary_pct']:.2f}%（p < 0.0001；等距受控集达 27.78% / 53.16%），"
        f"在 `OSWorld-Verified`（官方 361 题）上从 {osw_f['raw_361_pct']:.2f}% 提升至 {osw_f['zen_361_pct']:.2f}%（超 ACL 2026 `OS-Symphony` {osw_f['gain_vs_symphony_pp']:.2f} 个百分点），"
        "在 `GCBench`（440 题）上达到 66.14%，并在同模型与跨模型受控对比中一致超越七款代表性视觉、混合及代码智能体。"
    )


ABSTRACT_ZH = build_abstract_zh()
