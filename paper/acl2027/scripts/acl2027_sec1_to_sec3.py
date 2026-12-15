#!/usr/bin/env python3
"""Synchronized Core Chinese Sections Reference (`acl2027_sec1_to_sec3.py`).

Note: `build_acl2027_docx.py` is self-contained and builds the full Chinese `.docx`
dynamically from `paper_verified_metrics.py`; this module mirrors the finalized Title
and dynamic Abstract generator for reference (zero single/multi-container mentions).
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


def build_abstract_zh(strict_complete: bool = True) -> str:
    pm = load_all_paper_metrics(strict_complete=strict_complete)
    v2_f = pm["osworld_v2_full"]
    osw_f = pm["osworld_verified_full"]
    v2_zen = v2_f["zen_hy4"]
    v2_sa = v2_f["stateact_hy4"]
    v2_raw = v2_f["raw_dsh"]
    ow_zen = osw_f["zen_hy4"]
    ow_sa = osw_f["stateact_hy4"]
    ow_raw = osw_f["raw_dsh"]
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
        f"在固定 `HY4` 基座与物理隔离官方评测器下，Zen 在官方 361 题 `OSWorld-Verified` 上取得 {ow_zen['binary_361_pct']:.2f}% 二值通过率（{ow_zen['passed_361']}/{ow_zen['n_361']}）与 {ow_zen['mean_361_pct']:.2f}% 连续均分"
        f"（工具桥接 `DeepSeek-Harness` 基线为 {ow_raw['binary_361_pct']:.2f}% / {ow_raw['mean_361_pct']:.2f}%，同基座复现 `StateAct*` 为 {ow_sa['binary_361_pct']:.2f}% / {ow_sa['mean_361_pct']:.2f}%），"
        f"并在 108 题 `OSWorld 2.0` 上取得 {v2_zen['binary_pct']:.2f}% 二值通过率（{v2_zen['passed']}/{v2_zen['n']}）与 {v2_zen['mean_pct']:.2f}% 子目标部分分"
        f"（工具桥接基线为 {v2_raw['binary_pct']:.2f}% / {v2_raw['mean_pct']:.2f}%，同基座 `StateAct*` 为 {v2_sa['binary_pct']:.2f}% / {v2_sa['mean_pct']:.2f}%）；"
        "在受控集 `OSWorld-2.0-Sys36` 上，`Project+Anchor`（`A2`）与本地复现 `StateAct*` 二值完成持平（8/36，22.22%）且部分分从 43.33% 提升至 52.28%；"
        "结合 `GCBench`（440 题上达 66.14%）、四套外部办公基准迁移、外层工具挂载与等预算分叉核验实验，本文系统厘清了状态同步、抗压缩保持与异常守卫核验的各自作用及预算权衡。"
    )
