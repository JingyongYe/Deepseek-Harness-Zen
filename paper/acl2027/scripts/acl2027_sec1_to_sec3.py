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
        "我们对 12 个公开计算机任务基准共 3,599 道任务实例的规则筛查表明，仅 0.75%（27/3,599）显式包含连续实时视觉、窗口焦点或自由画布操控依赖，其余 99.25% 均未触发实时视觉标志；"
        "然而在这 99.25% 的任务上，以人为中心的环境仍给符号智能体带来三项平级障碍："
        "（1）软件内部状态（如文档模板样式继承、电子表格公式求值缓存、可填写表单控件及浏览器内存会话）隐藏在交互式保存流程背后，直接从外部读写表层文件会导致内部状态失步；"
        "（2）冗长的系统输出与运行日志易引发长程信息遗忘，且文件锁、常驻后台窗口与数据库缓冲写盘机制易与无状态命令产生冲突；"
        "（3）环境仅在程序运行崩溃时返回报错，当命令无报错退出却留下空白计算结果、未提交网页草稿或遗漏要求时，缺乏任何任务级异常信号。\n"
        "围绕大语言模型的符号语言特性，本文提出闭环计算机智能体运行时 Zen，将状态映射（Project）、长程保持（Anchor）与提交校验（Verify）协同耦合。"
        f"在物理隔离官方评测器下，Zen 在 108 题 `OSWorld 2.0` 上以至多双候选完成 {v2_f['zen_k2_hy4']['passed']} 题（{v2_f['zen_k2_hy4']['binary_pct']:.2f}%，部分分 {v2_f['zen_k2_hy4']['mean_pct']:.2f}%），"
        f"高于早期单工作区审计版本的 {v2_f['zen_k1_hy4']['passed']} 题（{v2_f['zen_k1_hy4']['binary_pct']:.2f}%，部分分 {v2_f['zen_k1_hy4']['mean_pct']:.2f}%）及 600 秒工具桥接 `DeepSeek-Harness` 基线的 {v2_f['raw_dsh']['passed']} 题（{v2_f['raw_dsh']['binary_pct']:.2f}%，p = 1.5e-5；各历史归档运行时与预算见正文说明）；"
        "在独立重跑的同模型受控集 `OSWorld-2.0-Sys36`（固定 `HY4`）上，单工作区 `Project+Anchor`（`A2`）与本地复现 `StateAct` 二值完成持平（8/36，22.22%）且部分分更高（52.28% 对比 43.33%），双候选 `A3c` 达 10/36（27.78% / 53.16%）；"
        f"结合 `OSWorld-Verified`（官方 361 题二值 {osw_f['zen_361_binary_pct']:.2f}% / 均分 {osw_f['zen_361_pct']:.2f}%）、扩展结构化动作空间下的 `GCBench`（66.14%）、外层工具挂载与等预算分叉核验实验，本文系统厘清了状态同步、抗压缩保持与核验调度的各自作用及预算权衡。"
    )


ABSTRACT_ZH = build_abstract_zh()
