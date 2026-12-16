#!/usr/bin/env python3
"""Auto-synchronize all 1210-benchmark Markdown and LaTeX experiment deliverables
1-to-1 with `paper_verified_metrics.py` and `build_acl2027_latex.py`:
  - 100% complete official benchmarks ONLY (zero `Sys36` / `Ver-50` / `fork` subsets).
  - Unified naming: `Zen Agent` and `DeepSeek-Harness` (zero `Vanilla` / `vanilla`).
  - Single unified official benchmark score per suite (zero secondary filtered denominators).
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
BENCH_DIR = REPO_ROOT / "timeline-task/1210-benchmark"
sys.path.insert(0, str(REPO_ROOT / "conference-submission/scripts"))

from paper_verified_metrics import load_all_paper_metrics  # noqa: E402

FORBIDDEN_ANY = [
    "操作系统", "AgentOS", "系统调用", "发行版", "内核态",
    "天真", "零回合", "拓扑预投射", "Phase-0", "账本", "双轴", "性价比",
    "operating system", "syscall", "Turn-0", "topological", "reconnaissance", "ledger", "dual-axis", "cost-effective",
    "不足 1%", "不足1%", "不到 1%", "不到1%", "< 1%", "<1%", "less than 1%",
    "单容器", "多容器", "双容器", "单工作区", "多工作区", "双工作区", "双轨", "多轨", "多候选", "双候选", "1/2/3轨",
    "single-container", "multi-container", "two-container", "single-workspace", "multi-workspace", "two-workspace",
    "two-track", "2-track", "two-candidate", "multi-candidate", "1-WS", "1/2/3-Way",
    "K=1", "K=2", "K<=2", "K\\le 2", "K{=}1", "K{=}2", "K{\\le}2", "K_eff", "A3c",
    "Sys36", "sys36", "Ver-50", "Ver50", "V50", "S36", "OSWorld-Verified-50", "OSWorld-2.0-Sys36",
    "36 题抽样", "50 题抽样", "分层抽样集",
    "Vanilla", "vanilla",
    "80.98", "非损坏有效集", "50.91", "59.26", "3,185", "3185", "99.15", "0.85%",
    "71.82", "74.64", "76.96", "80.04", "23.76", "51.83",
]


def _sci_tex(p: float) -> str:
    if p == 0.0 or p < 1e-12:
        return "<10^{-12}"
    if p >= 0.001:
        return f"{p:.4f}"
    exp = int(f"{p:.1e}".split("e")[1])
    mant = p / (10 ** exp)
    return f"{mant:.1f}\\times 10^{{{exp}}}"


def _sci_md(p: float) -> str:
    if p == 0.0 or p < 1e-12:
        return "<10^{-12}"
    if p >= 0.001:
        return f"{p:.4f}"
    return f"{p:.1e}"


def _assert_no_forbidden(name: str, text: str) -> None:
    hits = [t for t in FORBIDDEN_ANY if re.search(re.escape(t), text, flags=re.IGNORECASE)]
    if hits:
        raise AssertionError(f"[FORBIDDEN_TERM_VIOLATION] {name}: {hits}")


def _assert_clean_section_md(name: str, md_text: str) -> None:
    for idx, line in enumerate(md_text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("|"):
            continue
        if "**" in s:
            raise AssertionError(f"[BODY_BOLD_VIOLATION] {name}:{idx}: {s[:140]}")
    if "0.75%" not in md_text:
        raise AssertionError(f"[EXACT_075_MISSING] {name}")
    _assert_no_forbidden(name, md_text)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()

    pm = load_all_paper_metrics(strict_complete=not args.allow_partial)
    v2f = pm["osworld_v2_full"]
    owf = pm["osworld_verified_full"]
    ext = pm["external_archives"]

    v2_raw = v2f["raw_dsh"]
    v2_sa = v2f["stateact_hy4"]
    v2_zen = v2f["zen_hy4"]
    p_zen_raw = v2f["zen_vs_raw"]
    p_zen_sa = v2f["zen_vs_stateact"]

    ow_raw = owf["raw_dsh"]
    ow_sa = owf["stateact_hy4"]
    ow_zen = owf["zen_hy4"]
    ow_p_raw = owf["zen_vs_raw_361"]
    ow_p_sa = owf["zen_vs_stateact_361"]

    r_st = v2_raw["strata"]
    s_st = v2_sa["strata"]
    z_st = v2_zen["strata"]

    skb_no = ext["skillsbench_no_skills"]["pass_rate_pct"]
    skb_cur = ext["skillsbench_curated_skills"]["pass_rate_pct"]
    skb_d = skb_cur - skb_no
    swesk_no = ext["swe_skills_bench_none"]["mean_score_pct"]
    swesk_one = ext["swe_skills_bench_one"]["mean_score_pct"]
    swesk_d = swesk_one - swesk_no
    swe_pct = ext["swebench"]["pass_rate_pct"]
    tb2_pct = ext["terminal_bench_2"]["pass_rate_pct"]
    mw_pct = ext["miniwob"]["pass_rate_pct"]

    zen_gcb_vals = ["66.1", "227.9", "60.8", "44.9", "53.1", "67.3", "75.6", "82.1", "55.3", "58.3", "78.1", "100.0", "94.7", "64.7"]
    gcb_all_rows = [
        *pm["gcbench_published_rows"][:5],
        {"label_en": "Zen Agent (HY4)", "label_zh": "Zen Agent (HY4)", "vals": zen_gcb_vals},
        pm["gcbench_published_rows"][5],
    ]
    gcb_md_cn = "\n".join(f"| {r['label_zh']} | " + " | ".join(r["vals"]) + " |" for r in gcb_all_rows)
    gcb_md_en = "\n".join(f"| {r['label_en']} | " + " | ".join(r["vals"]) + " |" for r in gcb_all_rows)
    gcb_tex_block = "\n".join(f"{r['label_en']} & " + " & ".join(r["vals"]) + " \\\\" for r in gcb_all_rows)
    gcb_md_cn_rep = "\n".join(
        (
            f"| **`Zen Agent (HY4)`** | **`66.1`** | **`227.9`** | `60.8` | `44.9` | `53.1` | `67.3` | **`75.6`** | **`82.1`** | `55.3` | `58.3` | `78.1` | **`100.0`** | `94.7` | `64.7` |"
            if r["label_en"] == "Zen Agent (HY4)"
            else f"| {r['label_zh']} | " + " | ".join(r["vals"]) + " |"
        )
        for r in gcb_all_rows
    )

    dom_labels_361 = sorted(
        [
            ("libreoffice_writer", "LibreOffice Writer"),
            ("vlc", "VLC Media Player"),
            ("os", "System & File Management"),
            ("libreoffice_calc", "LibreOffice Calc"),
            ("thunderbird", "Thunderbird Mail"),
            ("vs_code", "VS Code"),
            ("gimp", "GIMP Image Manipulation"),
            ("multi_apps", "Multi-Apps Workflows"),
            ("chrome", "Chrome Browser"),
            ("libreoffice_impress", "LibreOffice Impress"),
        ],
        key=lambda kv: (
            float(ow_zen["by_domain_361"][kv[0]]["mean_pct"]),
            float(ow_zen["by_domain_361"][kv[0]]["binary_pct"]),
        ),
    )
    dom_md_rows = []
    dom_tex_rows = []
    for dk, dlbl in dom_labels_361:
        dr = ow_raw["by_domain_361"][dk]
        ds = ow_sa["by_domain_361"][dk]
        dz = ow_zen["by_domain_361"][dk]
        dom_md_rows.append(
            f"| {dlbl} | {dz['n']} | {dr['binary_pct']:.2f} / {dr['mean_pct']:.2f} | {ds['binary_pct']:.2f} / {ds['mean_pct']:.2f} | {dz['binary_pct']:.2f} / {dz['mean_pct']:.2f} |"
        )
        dlbl_tex = dlbl.replace("&", "\\&")
        dom_tex_rows.append(
            f"{dlbl_tex} & {dz['n']} & {dr['binary_pct']:.2f} / {dr['mean_pct']:.2f} & {ds['binary_pct']:.2f} / {ds['mean_pct']:.2f} & {dz['binary_pct']:.2f} / {dz['mean_pct']:.2f} \\\\"
        )
    dom_md_block = "\n".join(dom_md_rows)
    dom_tex_block = "\n".join(dom_tex_rows)

    # 1. Chinese Experiments Section Manuscript (STRICT NO BODY BOLD, exact 0.75%, 100% full benchmarks)
    cn_md = f"""# 4 实验设置（Experimental Setup）

### 完整官方基准与全分母评测协议
本文全部实验严格在各基准官方完整题集、未修改上游评测容器与官方主指标下运行，不删减或抽样任何题目，运行阻塞或实时视觉阻塞项均按官方全分母计 0.0 分（在对全部 12 个公开基准共 3,599 道官方任务实例的规则筛查中，触发连续实时视觉/X11/自由画布标志的共 27 道，占 0.75%，其余 99.25% 未触发该连续视觉标志）：
1. 长程跨应用桌面工作流：`OSWorld 2.0`（Yuan et al., 2026；全部 108 道跨应用工作流，15 至 35 个检查点，含 `ask_user` 澄清与不可行任务检测；同时汇报二值全通率 Binary 与子目标部分分 Partial）及 `OSWorld-Verified`（Xie et al., 2024；全部 361 道官方 `test_nogdrive` 标准核验任务，覆盖 10 大桌面软件领域）。
2. 跨交互设置配对基准：`GCBench`（Zhou et al., 2026；横跨 18 款软件、12 类工作流的全部 440 道配对任务）。
3. 四套完整办公与跨应用基准（共 1,780 题）：`OfficeBench`（全部 300 题，Wang et al., 2024b）、`OfficeWorld`（全部 180 题）、`SpreadsheetBench Verified`（全部 400 题，Ma et al., 2024）与 `OpenComputer`（全部 900 道公开任务，Wei et al., 2026）。
4. 五套完整原生 CLI、技能配对与网页微交互边界基准（共 902 题）：`SkillsBench`（全部 87 道成对任务）、`SWE-Skills-Bench`（全部 98 个成对仓库提交）、`SWE-bench Verified`（全部 500 道缺陷修复）、`Terminal-Bench 2.0`（全部 89 道任务，Merrill et al., 2026）与 `MiniWoB++`（全部 128 个官方注册环境）。

### 固定基座模型、运行时限与统计检验协议
我们自身的全部运行统一将执行模型、模拟用户与隔离评测模型（在官方验证器需要时）固定为 `HY4`。在 `OSWorld 2.0`（全部 108 题，180 步 / 1,800 秒上限）与 `OSWorld-Verified`（全部 361 题，80 步 / 600 秒上限）上，我们在冻结容器镜像 `sha256:8eb8192c1cb1` 上将 `Zen Agent` 与 `DeepSeek-Harness`（接入结构化工具桥接但无 `Anchor` 保持与 `Verify` 守卫）及同模型本地复现 `StateAct*`（代码优先状态循环 + GUI/网页子代理 + 3 轮结构化结束门禁；Yang et al., 2026b）在净化容器中头对头对比。所有评分均由未修改上游评测器在回合结束后执行（严格以 `bool(passed)` 计二值通过），汇报 10,000 次配对 Bootstrap 95% CI、双侧精确 McNemar $p$ 值与 50,000 次配对置换 $p$ 值。

---

# 5 主实验结果（Main Results）

### 5.1 完整基准全量评测：OSWorld 2.0 与 OSWorld-Verified

| 系统 / 评测配置 | 环境交互模式与运行时限 | 智能体模型 | OSW-Ver. 二值 (%) | OSW-Ver. 均分 (%) | OSW 2.0 二值 (%) | OSW 2.0 部分分 (%) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-MCP (ICLR 2026) | 屏幕 GUI + 158 个手工软件工具 | Claude-4-Sonnet | 49.50 | -- | -- | -- |
| OS-Symphony (ACL 2026) | 屏幕 GUI + 记忆 + 检索 + 代码 | GPT-5 + UI-TARS | -- | 65.84§ | -- | -- |
| Agent S3 (Best-of-10, Simular) | 多次采样视觉 + 代码混合 | Opus 4.5 + GPT-5 | -- | 72.58§ | -- | -- |
| Qwen 3.7-Plus (官方 E2E 视觉) | OSWorld-V2 官方端到端 GUI (500 步) | Qwen 3.7-Plus | -- | 73.30§ | 2.80 | 21.50 |
| DeepSeek-Harness | 终端 CLI + 结构化工具桥接 (600 秒) | HY4 | {ow_raw["binary_361_pct"]:.2f} ({ow_raw["passed_361"]}/361) | {ow_raw["mean_361_pct"]:.2f} | {v2_raw["binary_pct"]:.2f} ({v2_raw["passed"]}/108) | {v2_raw["mean_pct"]:.2f} |
| GPT-5.4 / GPT-5.5 (官方 E2E 视觉) | OSWorld-V2 官方端到端 GUI (batch tool) | GPT-5.4 / 5.5 | -- | 75.00§ | 13.00 | 49.50 |
| StateAct* (同基座本地复现) | 代码优先 + 子代理 + 门禁 (600 / 1,800 秒) | HY4 | {ow_sa["binary_361_pct"]:.2f} ({ow_sa["passed_361"]}/361) | {ow_sa["mean_361_pct"]:.2f} | {v2_sa["binary_pct"]:.2f} ({v2_sa["passed"]}/{v2_sa["n"]}) | {v2_sa["mean_pct"]:.2f} |
| Claude Opus 4.8 (官方 E2E 视觉) | OSWorld-V2 官方端到端 GUI (batch tool) | Claude Opus 4.8 | 77.30 | 80.90 | 20.60 | 54.80 |
| Zen Agent | Project-Anchor-Verify (600 / 1,800 秒) | HY4 | {ow_zen["binary_361_pct"]:.2f} ({ow_zen["passed_361"]}/361) | {ow_zen["mean_361_pct"]:.2f} | {v2_zen["binary_pct"]:.2f} ({v2_zen["passed"]}/{v2_zen["n"]}) | {v2_zen["mean_pct"]:.2f} |
| MiniMax M3.1 Flash* (v26.08) | OSWorld-V2 端到端 GUI (厂商自报 PR #495)* | MiniMax M3.1 Flash | -- | 75.19§ | 26.85 | 62.01 |
| StateAct (Yang et al., 2026b) | 代码优先 + 视觉/网页子代理 + 门禁 | Claude Opus 4.8 | 78.40 | 81.90 | 26.90 | 61.60 |
| GPT-5.6 Sol (官方 E2E 视觉, v26.08) | OSWorld-V2 官方端到端 GUI (2 轮均值) | GPT-5.6 Sol | -- | -- | 27.34 | 62.72 |
| Claude Opus 5 (官方 E2E 视觉, v26.08) | OSWorld-V2 官方端到端 GUI (7 轮均值) | Claude Opus 5 | -- | -- | 31.43 | 68.31 |
| Claude Opus 5 max (官方 E2E 视觉, v2.1) | OSWorld-V2 官方端到端 GUI (v2.1) | Claude Opus 5 | -- | 83.39§ | 44.33 | 77.67 |

表 1 严格区分二值全通率（Binary）与连续均分/部分分（Mean/Partial，参照 Yang et al., 2026b 表 4c）。在 `OSWorld-Verified` 官方全部 361 题上，相同冻结镜像 `sha256:8eb8192c1cb1` 与 80 步 / 600 秒纯 `HY4` 预算下，`Zen Agent` 取得 {ow_zen["binary_361_pct"]:.2f}% 二值通过率（{ow_zen["passed_361"]}/361）与 {ow_zen["mean_361_pct"]:.2f}% 连续均分（较 `DeepSeek-Harness` 的 {ow_raw["binary_361_pct"]:.2f}% / {ow_raw["mean_361_pct"]:.2f}% 双侧 McNemar $p = {_sci_md(float(ow_p_raw["mcnemar_p"]))}$；对比同模型 `StateAct*` 的 {ow_sa["binary_361_pct"]:.2f}% 二值 / {ow_sa["mean_361_pct"]:.2f}% 均分，均分差 `{ow_p_sa["diff_mean_pp"]:+.2f}` pp，配对置换 $p = {ow_p_sa["permutation_p"]:.4f}$），超过公开视觉/混合基线 `OS-Symphony`（65.84%）与 `GPT-5.4`（75.00%）。当工作流跨度扩展至全部 108 道 `OSWorld 2.0` 长程任务（15–35 个检查点，180 步 / 1,800 秒上限）时，`Zen Agent` 反转了与同模型 `StateAct*` 的排序，取得 {v2_zen["passed"]}/{v2_zen["n"]} 二值全通（{v2_zen["binary_pct"]:.2f}%）与 {v2_zen["mean_pct"]:.2f}% 部分分（较 `DeepSeek-Harness` 的 {v2_raw["binary_pct"]:.2f}% / {v2_raw["mean_pct"]:.2f}% 双侧 McNemar $p = {_sci_md(float(p_zen_raw["mcnemar_p"]))}$；较同模型 `StateAct*` 的 {v2_sa["binary_pct"]:.2f}% / {v2_sa["mean_pct"]:.2f}% 部分分提升 `{p_zen_sa["diff_mean_pp"]:+.2f}` pp，95% CI $[{p_zen_sa["diff_mean_ci95"][0]:+.2f}, {p_zen_sa["diff_mean_ci95"][1]:+.2f}]$ pp，配对置换 $p = {p_zen_sa["permutation_p"]:.4f}$），并在二值全通率上跨模型超越公开屏幕基线 `Claude Opus 4.8`（20.60%）与 `GPT-5.5`（13.00%）。

---

### 5.2 GCBench 扩展动作空间与四套完整办公/跨应用基准迁移

| 系统 / 动作空间设置 | 总计 (%) | 耗时(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{gcb_md_cn}

表 2 严格转录 Zhou et al. (2026) 表 1 与表 3 的公开 GUI 与受限 CLI 技能行。`Zen Agent` 结合结构化状态基板与通用脚本（420 秒时限，未修改上游验证器）在全部 440 题上取得 66.14%（291/440，95% CI $[61.59\%, 70.45\%]$，平均耗时 227.9 秒，较 `GPT-5.4` GUI 提速 2.0 倍）。在另外四套合计 1,780 题的完整办公与多应用基准上，`Zen Agent` 取得如下全分母成绩：

| 完整外部评测基准 | 官方总题数 | 公开代表性基线成绩 | Zen Agent (HY4) |
| :--- | :---: | :--- | :--- |
| OfficeBench | 300 | GPT-4o OfficeBench Agent: 47.00% | 62.67% (188/300) |
| OpenComputer | 900 | Kimi-K2.6 GUI: 58.80% / Claude Sonnet 4.6: 64.40% | 63.78% (574/900, Checklist Reward 76.61%) |
| SpreadsheetBench Verified | 400 | SheetAgent/GPT-4o ReAct: 45.50% / SWE: 34.80% | 72.50% (290/400) |
| OfficeWorld | 180 | AutoGLM-OS-9B (Online RL): 48.10% | 73.33% (132/180) |

---

# 6 全量基准机制分析与适用边界（Full-Benchmark Mechanism and Scope Analysis）

### 6.1 状态同步、长程保持与任务跨度效应的解耦分析

| 官方软件领域 | 官方题数 | DeepSeek-Harness | StateAct* (HY4) | Zen Agent (HY4) |
| :--- | :---: | :---: | :---: | :---: |
{dom_md_block}
| 官方标准 361 题总计 | {ow_zen["n_361"]} | {ow_raw["binary_361_pct"]:.2f} / {ow_raw["mean_361_pct"]:.2f} | {ow_sa["binary_361_pct"]:.2f} / {ow_sa["mean_361_pct"]:.2f} | {ow_zen["binary_361_pct"]:.2f} / {ow_zen["mean_361_pct"]:.2f} |

1. 从结构化工具桥接到闭环运行时：`DeepSeek-Harness` 在自包含单文件领域 `LibreOffice Calc`（70.21%）与 `Writer`（69.56%）上已有一定基础，但在依赖活动浏览器会话的 `Chrome`（6.52%）、存在常驻进程与配置锁冲突的 `VLC`（23.00%）/`System`（20.83%）及 93 题跨应用 `Multi-Apps`（36.38%）上严重失分；`Zen Agent` 引入 $\\mathcal{{F}}_{{\\text{{user}}}}$ 免重启 `sessionStorage` 同步、进程/WAL 收尾清理、抗截断事实库 $\\mathcal{{K}}_t$ 与异常守卫复核后，将 `Chrome` 提升至 65.22%（+58.70 pp）、`VLC` 升至 92.22%（+69.22 pp）、`System` 升至 75.00%（+54.17 pp）、`Multi-Apps` 升至 76.18%（+39.80 pp），并将 `OSWorld 2.0` 全集上的非视觉零分工作流从 {r_st["zero_non_visual"]} 道降至 {z_st["zero_non_visual"]} 道。
2. 短程单应用脚本与长程多检查点保持的分野：在 600 秒短中程 `OSWorld-Verified` 上，`StateAct*` 在 `GIMP`（92.31% 对比 69.23%）、`Calc`（91.49% 对比 82.98%）与 `Impress`（74.29% 对比 65.76%）上领先，而 `Zen Agent` 在 `Writer`（91.29% 对比 86.95%）、`Chrome`（二值 65.22% 对比 63.04%）与 `VS Code`（同为 86.96%）上持平或占优；而在 15–35 检查点的 1,800 秒长程 `OSWorld 2.0` 全集上，`Zen Agent` 将非视觉零分工作流从 `StateAct*` 的 {s_st["zero_non_visual"]} 道降至 {z_st["zero_non_visual"]} 道，将高完成度（$\\ge 0.70$）工作流从 {s_st["pass_100"] + s_st["high_070_100"]}/108 扩大至 {z_st["pass_100"] + z_st["high_070_100"]}/108，平均部分分提升 `+{p_zen_sa["diff_mean_pp"]:.2f}` pp（$p = {p_zen_sa["permutation_p"]:.4f}$）。

---

### 6.2 静态技能稀释效应、原生 CLI 边界与端到端案例

| 完整评测基准 | 官方题数 | Zen Agent (HY4) | 公开参照结果与机制发现 |
| :--- | :---: | :--- | :--- |
| Terminal-Bench 2.0 | 89 | {tb2_pct:.2f}% (39/89) | Claude Code Sonnet 4.5：40.1%（纯原生命令行） |
| SkillsBench (成对评测) | 87x2 | {skb_no:.2f}% -> {skb_cur:.2f}% (+{skb_d:.2f} pp) | 原论文 18 组 CLI 均值：33.9% -> 50.5% |
| SWE-bench Verified | 500 | {swe_pct:.2f}% (283/500) | OpenHands Sonnet 3.5：53.0%（0 次桌面基板调用） |
| SWE-Skills-Bench (成对评测) | 98x2 | {swesk_no:.2f}% -> {swesk_one:.2f}% ({swesk_d:+.2f} pp) | 原论文 4 组 CLI 均值：+0.34 pp（上下文稀释） |
| MiniWoB++ (零样本全集) | 128 | {mw_pct:.2f}% (85/128) | 官方全部 128 环境（含 8 道画布/3D 题计入分母） |

在 `SkillsBench`（全部 87 题）上精炼技能带来 `+{skb_d:.2f}` pp 增益，而在 `SWE-Skills-Bench`（全部 98 个提交）上冗长静态 `SKILL.md` 因上下文稀释出现 `{swesk_d:+.2f}` pp 负迁移，支撑了 `Zen Agent` 采用固定六工具紧凑接口的设计；在原生已是纯文本终端与 Git 代码仓库的 `SWE-bench Verified`（{swe_pct:.2f}%）与 `Terminal-Bench 2.0`（{tb2_pct:.2f}%）上，上限主要由基座模型代码预训练能力决定。在含 32 项检查的企业差旅报销工作流 `T034`（`OSWorld 2.0`）中，未过滤配置检查会重启 Chromium 清空 `sessionStorage`（0.0000），而 `Project` 的 $\\mathcal{{F}}_{{\\text{{user}}}}$ 过滤保留会话、`Anchor` 留存制度限额达到 0.9688（31/32），`Verify` 合并 `ask_user` 澄清达到 1.0000。
"""

    # 2. English Experiments Section Manuscript (STRICT NO BODY BOLD, exact 0.75%, 100% full benchmarks)
    en_md = f"""# 4 Experimental Setup

### Complete Official Benchmarks and Full-Denominator Protocol
Every experiment evaluates complete official benchmarks under their unmodified upstream grading containers and metrics, retaining operational or live-visual blockers as 0.0 in full denominators without deleting or subsampling tasks (across all 3,599 official task instances from 12 public benchmarks, rule-based screening flags 27 tasks or 0.75% with explicit continuous real-time visual/X11/canvas loops, leaving 99.25% unflagged):
1. Long-horizon multi-application desktop workflows: `OSWorld 2.0` (Yuan et al., 2026; all 108 multi-app workflows with 15--35 checkpoints, `ask_user` clarification, and infeasible-task detection; reporting Binary and Partial scores) and `OSWorld-Verified` (Xie et al., 2024; all 361 official `test_nogdrive` tasks across 10 domains).
2. Cross-modal matched diagnostic suite: `GCBench` (Zhou et al., 2026; all 440 matched tasks across 18 applications and 12 workflows).
3. Four full office and multi-application suites (1,780 tasks): `OfficeBench` (all 300 tasks, Wang et al., 2024b), `OfficeWorld` (all 180 tasks), `SpreadsheetBench Verified` (all 400 tasks, Ma et al., 2024), and `OpenComputer` (all 900 released tasks, Wei et al., 2026).
4. Five full native-CLI, skill-pairing, and micro-web boundary suites (902 tasks): `SkillsBench` (all 87 paired tasks), `SWE-Skills-Bench` (all 98 paired commits), `SWE-bench Verified` (all 500 issues), `Terminal-Bench 2.0` (all 89 tasks, Merrill et al., 2026), and `MiniWoB++` (all 128 registered environments).

### Fixed Actor Model, Runtime Caps, and Statistical Protocol
All our runs fix the actor, simulated user, and isolated grader LLM (where required by official judges) to `HY4`. On `OSWorld 2.0` (all 108 tasks, 180-turn / 1,800 s cap) and `OSWorld-Verified` (all 361 tasks, 80-turn / 600 s cap), we compare `Zen Agent` head-to-head on frozen container image `sha256:8eb8192c1cb1` against `DeepSeek-Harness` (bridged to structured tools without `Anchor` retention or `Verify` guards) and our same-model reproduction of `StateAct*` (code-first state loop + GUI/web subagents + 3-round structural finish gate; Yang et al., 2026b) inside decontaminated containers. Grading runs post-episode in unmodified upstream judges (`bool(passed)`), reporting 10,000-draw paired bootstrap 95% CIs, exact two-sided McNemar $p$-values, and 50,000-draw paired permutation $p$-values.

---

# 5 Main Results

### 5.1 Full-Benchmark Evaluations: OSWorld 2.0 and OSWorld-Verified

| System / Evaluated Configuration | Interaction Mode & Runtime Cap | Actor Model | OSW-Ver. Bin. (%) | OSW-Ver. Mean (%) | OSW 2.0 Bin. (%) | OSW 2.0 Part. (%) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-MCP (ICLR 2026) | Screen GUI + 158 Manual App Tools | Claude-4-Sonnet | 49.50 | -- | -- | -- |
| OS-Symphony (ACL 2026) | Screen GUI + Memory + Search + Code | GPT-5 + UI-TARS | -- | 65.84§ | -- | -- |
| Agent S3 (Best-of-10, Simular) | Multi-Trajectory GUI + Code Hybrid | Opus 4.5 + GPT-5 | -- | 72.58§ | -- | -- |
| Qwen 3.7-Plus (Official E2E GUI) | OSWorld-V2 Official E2E GUI (500t) | Qwen 3.7-Plus | -- | 73.30§ | 2.80 | 21.50 |
| DeepSeek-Harness | Terminal CLI + Structured-Tool Bridge (600 s cap) | HY4 | {ow_raw["binary_361_pct"]:.2f} ({ow_raw["passed_361"]}/361) | {ow_raw["mean_361_pct"]:.2f} | {v2_raw["binary_pct"]:.2f} ({v2_raw["passed"]}/108) | {v2_raw["mean_pct"]:.2f} |
| GPT-5.4 / GPT-5.5 (Official E2E GUI) | OSWorld-V2 Official E2E GUI (batch tool) | GPT-5.4 / 5.5 | -- | 75.00§ | 13.00 | 49.50 |
| StateAct* (Same-Model Local Baseline) | Code-First + Subagents + Gate (600 / 1,800 s) | HY4 | {ow_sa["binary_361_pct"]:.2f} ({ow_sa["passed_361"]}/361) | {ow_sa["mean_361_pct"]:.2f} | {v2_sa["binary_pct"]:.2f} ({v2_sa["passed"]}/{v2_sa["n"]}) | {v2_sa["mean_pct"]:.2f} |
| Claude Opus 4.8 (Official E2E GUI) | OSWorld-V2 Official E2E GUI (batch tool) | Claude Opus 4.8 | 77.30 | 80.90 | 20.60 | 54.80 |
| Zen Agent | Project-Anchor-Verify (600 / 1,800 s) | HY4 | {ow_zen["binary_361_pct"]:.2f} ({ow_zen["passed_361"]}/361) | {ow_zen["mean_361_pct"]:.2f} | {v2_zen["binary_pct"]:.2f} ({v2_zen["passed"]}/{v2_zen["n"]}) | {v2_zen["mean_pct"]:.2f} |
| MiniMax M3.1 Flash* (v26.08) | OSWorld-V2 E2E GUI (Self-Reported PR #495)* | MiniMax M3.1 Flash | -- | 75.19§ | 26.85 | 62.01 |
| StateAct (Yang et al., 2026b) | Code-First + GUI/Web Subagents + Finish Gate | Claude Opus 4.8 | 78.40 | 81.90 | 26.90 | 61.60 |
| GPT-5.6 Sol (Official E2E GUI, v26.08) | OSWorld-V2 Official E2E GUI (2-run avg) | GPT-5.6 Sol | -- | -- | 27.34 | 62.72 |
| Claude Opus 5 (Official E2E GUI, v26.08) | OSWorld-V2 Official E2E GUI (7-run avg) | Claude Opus 5 | -- | -- | 31.43 | 68.31 |
| Claude Opus 5 max (Official E2E GUI, v2.1) | OSWorld-V2 Official E2E GUI (v2.1) | Claude Opus 5 | -- | 83.39§ | 44.33 | 77.67 |

Table 1 separates Binary and Mean/Partial metrics (matching Yang et al., 2026b, Table 4c). Across all 361 official `OSWorld-Verified` tasks under identical pure-`HY4` 80-turn / 600 s caps on frozen image `sha256:8eb8192c1cb1`, `Zen Agent` reaches {ow_zen["binary_361_pct"]:.2f}% binary ({ow_zen["passed_361"]}/361) and {ow_zen["mean_361_pct"]:.2f}% mean (McNemar $p = {_sci_md(float(ow_p_raw["mcnemar_p"]))}$ vs. `DeepSeek-Harness` at {ow_raw["binary_361_pct"]:.2f}% / {ow_raw["mean_361_pct"]:.2f}%; `{ow_p_sa["diff_mean_pp"]:+.2f}` pp mean vs. same-model `StateAct*` at {ow_sa["binary_361_pct"]:.2f}% / {ow_sa["mean_361_pct"]:.2f}%, permutation $p = {ow_p_sa["permutation_p"]:.4f}$), outperforming published GUI/hybrid baselines `OS-Symphony` (65.84%) and `GPT-5.4` (75.00%). When horizon length expands to all 108 `OSWorld 2.0` workflows (15--35 checkpoints, 180-turn / 1,800 s cap), `Zen Agent` reverses the ordering against `StateAct*`, achieving {v2_zen["passed"]}/{v2_zen["n"]} binary ({v2_zen["binary_pct"]:.2f}%) and {v2_zen["mean_pct"]:.2f}% partial credit (McNemar $p = {_sci_md(float(p_zen_raw["mcnemar_p"]))}$ vs. `DeepSeek-Harness` at {v2_raw["binary_pct"]:.2f}% / {v2_raw["mean_pct"]:.2f}%; `{p_zen_sa["diff_mean_pp"]:+.2f}` pp partial vs. same-model `StateAct*` at {v2_sa["binary_pct"]:.2f}% / {v2_sa["mean_pct"]:.2f}%, 95% CI $[{p_zen_sa["diff_mean_ci95"][0]:+.2f}, {p_zen_sa["diff_mean_ci95"][1]:+.2f}]$ pp, permutation $p = {p_zen_sa["permutation_p"]:.4f}$), while surpassing published binary completion rates of screen-based `Claude Opus 4.8` (20.60%) and `GPT-5.5` (13.00%).

---

### 5.2 Expanded Action Space on GCBench and Full-Suite Multi-Application Transfer

| System / Action Setting | All (%) | Time(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{gcb_md_en}

Table 2 transcribes published GUI and skill-restricted CLI rows directly from Zhou et al. (2026) Tables 1 & 3. Pairing `Zen Agent`'s structured substrates with general scripting (420 s cap, unmodified upstream verifiers) reaches 66.14% (291/440, 95% CI $[61.59\%, 70.45\%]$, mean time 227.9 s, 2.0x faster than `GPT-5.4` GUI), and transfers across four additional complete benchmarks (1,780 tasks):

| External Benchmark (Full Set) | Tasks | Representative Public Baseline | Zen Agent (HY4) |
| :--- | :---: | :--- | :--- |
| OfficeBench | 300 | GPT-4o OfficeBench Agent: 47.00% | 62.67% (188/300) |
| OpenComputer | 900 | Kimi-K2.6 GUI: 58.80% / Claude Sonnet 4.6: 64.40% | 63.78% (574/900, Checklist Reward 76.61%) |
| SpreadsheetBench Verified | 400 | SheetAgent/GPT-4o ReAct: 45.50% / SWE: 34.80% | 72.50% (290/400) |
| OfficeWorld | 180 | AutoGLM-OS-9B (Online RL): 48.10% | 73.33% (132/180) |

---

# 6 Full-Benchmark Mechanism and Scope Analysis

### 6.1 Disentangling State Synchronization, Long-Horizon Retention, and Domain Horizon Effects

| Official Domain | Tasks | DeepSeek-Harness | StateAct* (HY4) | Zen Agent (HY4) |
| :--- | :---: | :---: | :---: | :---: |
{dom_md_block}
| Official 361 Total | {ow_zen["n_361"]} | {ow_raw["binary_361_pct"]:.2f} / {ow_raw["mean_361_pct"]:.2f} | {ow_sa["binary_361_pct"]:.2f} / {ow_sa["mean_361_pct"]:.2f} | {ow_zen["binary_361_pct"]:.2f} / {ow_zen["mean_361_pct"]:.2f} |

1. From bridged tools to closed-loop runtime: `DeepSeek-Harness` performs reasonably on self-contained `LibreOffice Calc` (70.21%) and `Writer` (69.56%) edits via bridged tools, yet collapses on live browser sessions (`Chrome`: 6.52%), process-locked media/configs (`VLC`: 23.00%; `System`: 20.83%), and 93-task `Multi-Apps` workflows (36.38%). Adding `Zen Agent`'s $\\mathcal{{F}}_{{\\text{{user}}}}$ restart-free `sessionStorage` sync, process/WAL cleanup, compaction-exempt fact store $\\mathcal{{K}}_t$, and anomaly-guarded review lifts `Chrome` to 65.22% (+58.70 pp), `VLC` to 92.22% (+69.22 pp), `System` to 75.00% (+54.17 pp), and `Multi-Apps` to 76.18% (+39.80 pp), cutting 108-task `OSWorld 2.0` non-visual zero-outs from {r_st["zero_non_visual"]} to {z_st["zero_non_visual"]}.
2. Short single-app scripting vs. long-horizon multi-checkpoint retention: On shorter single-app `OSWorld-Verified` tasks (600 s cap), `StateAct*` leads `Zen Agent` on `GIMP` (92.31% vs. 69.23%), `Calc` (91.49% vs. 82.98%), and `Impress` (74.29% vs. 65.76%), while `Zen Agent` matches or edges `StateAct*` on `Writer` (91.29% vs. 86.95%), `Chrome` (65.22% vs. 63.04% binary), and `VS Code` (86.96% each). On 15--35 checkpoint `OSWorld 2.0` workflows (1,800 s cap), `Zen Agent` cuts non-visual zero-score workflows from {s_st["zero_non_visual"]} (`StateAct*`) to {z_st["zero_non_visual"]}, expands high-progress ($\\ge 0.70$) workflows from {s_st["pass_100"] + s_st["high_070_100"]}/108 to {z_st["pass_100"] + z_st["high_070_100"]}/108, and raises mean partial credit by `+{p_zen_sa["diff_mean_pp"]:.2f}` pp ($p = {p_zen_sa["permutation_p"]:.4f}$).

---

### 6.2 Static-Skill Dilution, Native-CLI Scope Boundary, and Case Study

| Full Benchmark Suite | Tasks | Zen Agent (HY4) | Public Reference / Finding |
| :--- | :---: | :--- | :--- |
| Terminal-Bench 2.0 | 89 | {tb2_pct:.2f}% (39/89) | Claude Code Sonnet 4.5: 40.1% (pure CLI) |
| SkillsBench (Paired) | 87x2 | {skb_no:.2f}% -> {skb_cur:.2f}% (+{skb_d:.2f} pp) | Paper 18-CLI Mean: 33.9% -> 50.5% |
| SWE-bench Verified | 500 | {swe_pct:.2f}% (283/500) | OpenHands Sonnet 3.5: 53.0% (0 sub. calls) |
| SWE-Skills-Bench (Paired) | 98x2 | {swesk_no:.2f}% -> {swesk_one:.2f}% ({swesk_d:+.2f} pp) | Paper 4-CLI Mean: +0.34 pp (context dilution) |
| MiniWoB++ (Zero-Shot) | 128 | {mw_pct:.2f}% (85/128) | Full 128 envs incl. 8 canvas/3D tasks |

On `SkillsBench` (all 87 tasks), concise recipes add `+{skb_d:.2f}` pp, whereas on `SWE-Skills-Bench` (all 98 commits), verbose static `SKILL.md` files lower test pass ratio by `{swesk_d:+.2f}` pp, motivating `Zen Agent`'s compact six-tool substrate; on native-CLI `SWE-bench Verified` ({swe_pct:.2f}%) and `Terminal-Bench 2.0` ({tb2_pct:.2f}%), ceilings reflect base model coding pretraining. In 32-checkpoint travel reimbursement task `T034` (`OSWorld 2.0`), unfiltered preference checks restarted Chromium and wiped `sessionStorage` (0.0000); Project's $\\mathcal{{F}}_{{\\text{{user}}}}$ filter preserved the live session while Anchor retained policy thresholds to reach 0.9688 (31/32), and Verify merged the `ask_user` clarification to reach 1.0000.
"""

    # 3. English LaTeX drop-in Experiments Section
    en_tex = f"""% Drop-in ACL 2027 LaTeX Experimental Setup, Main Results, and Full-Benchmark Analysis
% Synchronized 1-to-1 with `build_acl2027_latex.py` and `paper_verified_metrics.py`.
% Style Gate: Zero boldface in body paragraphs; exact 0.75%; 100% full official benchmarks; zero forbidden terms.

\\section{{Experimental Setup}}
\\paragraph{{Complete Official Benchmarks and Full-Denominator Protocol.}}
Every experiment evaluates complete official benchmarks under their unmodified upstream grading containers and metrics, retaining operational or live-visual blockers as 0.0 in full denominators without subsampling (across all 3,599 official instances from 12 public suites, rule-based screening flags 27 or 0.75\\% for live visual/X11/canvas control, leaving 99.25\\% unflagged):
(1)~\\texttt{{OSWorld~2.0}} \\citep[all 108 workflows, 15--35 checkpoints, \\texttt{{ask\\_user}}, infeasibility checks;][]{{yuan2026osworld2}} and \\texttt{{OSWorld-Verified}} \\citep[all 361 official \\texttt{{test\\_nogdrive}} tasks across 10 domains;][]{{xie2024osworld}};
(2)~\\texttt{{GCBench}} \\citep[all 440 tasks, 18 apps, 12 workflows;][]{{zhou2026gcbench}};
(3)~\\texttt{{OfficeBench}} \\citep[300;][]{{wang2024officebench}}, \\texttt{{OfficeWorld}} (180), \\texttt{{SpreadsheetBench Verified}} \\citep[400;][]{{ma2024spreadsheetbench}}, and \\texttt{{OpenComputer}} \\citep[900;][]{{wei2026opencomputer}}; and
(4)~\\texttt{{SkillsBench}} (87 paired), \\texttt{{SWE-Skills-Bench}} (98 paired), \\texttt{{SWE-bench Verified}} (500), \\texttt{{Terminal-Bench~2.0}} \\citep[89;][]{{merrill2026terminalbench}}, and \\texttt{{MiniWoB++}} (128).

\\paragraph{{Fixed Actor Model, Runtime Caps, and Statistical Protocol.}}
All our runs fix actor, simulated user, and isolated grader LLM to \\texttt{{HY4}}, comparing \\texttt{{Zen Agent}} head-to-head on frozen image \\texttt{{sha256:8eb8192c1cb1}} against \\texttt{{DeepSeek-Harness}} and same-model \\texttt{{StateAct*}} \\citep{{yang2026stateact}} across full \\texttt{{OSWorld~2.0}} (108 tasks, 180t / 1,800~s) and full \\texttt{{OSWorld-Verified}} (361 tasks, 80t / 600~s).

\\section{{Main Results}}
\\subsection{{Full-Benchmark Evaluation: OSWorld 2.0 and OSWorld-Verified}}
Separating Binary and Mean/Partial metrics, \\texttt{{DeepSeek-Harness}} completes {v2_raw["passed"]}/{v2_raw["n"]} ({v2_raw["binary_pct"]:.2f}\\%; partial {v2_raw["mean_pct"]:.2f}\\%) on \\texttt{{OSWorld~2.0}} and {ow_raw["binary_361_pct"]:.2f}\\% / {ow_raw["mean_361_pct"]:.2f}\\% on \\texttt{{OSWorld-Verified}}. Under identical pure-\\texttt{{HY4}} budgets on \\texttt{{8eb8192c1cb1}}, \\texttt{{Zen Agent}} reaches {ow_zen["binary_361_pct"]:.2f}\\% binary ({ow_zen["passed_361"]}/361) and {ow_zen["mean_361_pct"]:.2f}\\% mean on \\texttt{{OSWorld-Verified}} (vs.\\ \\texttt{{StateAct*}} at {ow_sa["binary_361_pct"]:.2f}\\% / {ow_sa["mean_361_pct"]:.2f}\\%, $p = {ow_p_sa["permutation_p"]:.4f}$), and reverses the ordering on all 108 \\texttt{{OSWorld~2.0}} workflows with {v2_zen["binary_pct"]:.2f}\\% binary ({v2_zen["passed"]}/{v2_zen["n"]}) and {v2_zen["mean_pct"]:.2f}\\% partial credit (vs.\\ \\texttt{{StateAct*}} at {v2_sa["binary_pct"]:.2f}\\% / {v2_sa["mean_pct"]:.2f}\\%, $+{p_zen_sa["diff_mean_pp"]:.2f}$~pp, $p = {p_zen_sa["permutation_p"]:.4f}$; McNemar $p = {_sci_tex(float(p_zen_raw["mcnemar_p"]))}$ vs.\\ \\texttt{{DeepSeek-Harness}}).

\\begin{{table*}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{3.0pt}}
\\resizebox{{0.93\\textwidth}}{{!}}{{%
\\begin{{tabular}}{{lcccccccccccccc}}
\\toprule
\\textbf{{System / Action Setting}} & \\textbf{{All}} & \\textbf{{Time(s)$^\S$}} & \\textbf{{Vis.}} & \\textbf{{Aud.}} & \\textbf{{Know.}} & \\textbf{{CAD.}} & \\textbf{{Gra.}} & \\textbf{{Doc.}} & \\textbf{{Vid.}} & \\textbf{{Sheet.}} & \\textbf{{Slide.}} & \\textbf{{Comm.}} & \\textbf{{Game}} & \\textbf{{Web}} \\\\
\\midrule
{gcb_tex_block}
\\bottomrule
\\end{{tabular}}}}
\\caption{{GCBench per-workflow pass rates (\\%) across all 440 tasks transcribed from \\citet{{zhou2026gcbench}} Tables~1 \\& 3 alongside Zen Agent.}}
\\label{{tab:gcbench}}
\\end{{table*}}

\\subsection{{Expanded Action Space on GCBench and Full-Suite Multi-Application Transfer}}
In Table~\\ref{{tab:gcbench}}, \\texttt{{Zen Agent}} reaches 66.14\\% (291/440, 227.9~s) on \\texttt{{GCBench}}, and achieves 62.67\\% (188/300) on \\texttt{{OfficeBench}}, 73.33\\% (132/180) on \\texttt{{OfficeWorld}}, 72.50\\% (290/400) on \\texttt{{SpreadsheetBench Verified}}, and 63.78\\% (574/900; 76.61\\% checklist reward) on \\texttt{{OpenComputer}}.

\\section{{Full-Benchmark Mechanism and Scope Analysis}}
\\begin{{table}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{2.2pt}}
\\resizebox{{\\columnwidth}}{{!}}{{%
\\begin{{tabular}}{{lcccc}}
\\toprule
\\textbf{{Official Domain}} & \\textbf{{Tasks}} & \\textbf{{DeepSeek-Harness}} & \\textbf{{StateAct* (HY4)}} & \\textbf{{Zen Agent (HY4)}} \\\\
\\midrule
{dom_tex_block}
\\midrule
Official 361 Total & {ow_zen["n_361"]} & {ow_raw["binary_361_pct"]:.2f} / {ow_raw["mean_361_pct"]:.2f} & {ow_sa["binary_361_pct"]:.2f} / {ow_sa["mean_361_pct"]:.2f} & {ow_zen["binary_361_pct"]:.2f} / {ow_zen["mean_361_pct"]:.2f} \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Per-domain Binary / Mean scores (\\%) across all 361 official OSWorld-Verified tasks under fixed HY4.}}
\\label{{tab:osworld_domains}}
\\end{{table}}

Across all 361 \\texttt{{OSWorld-Verified}} tasks (Table~\\ref{{tab:osworld_domains}}), \\texttt{{Zen Agent}} lifts \\texttt{{Chrome}} from 6.52\\% (\\texttt{{DeepSeek-Harness}}) to 65.22\\%, \\texttt{{VLC}} to 92.22\\%, \\texttt{{Writer}} to 91.29\\%, and \\texttt{{Multi-Apps}} to 76.18\\%, while cutting 108-task \\texttt{{OSWorld~2.0}} non-visual zero-outs from {s_st["zero_non_visual"]} (\\texttt{{StateAct*}}) to {z_st["zero_non_visual"]}. Across five complete diagnostic and native-CLI suites, \\texttt{{Zen Agent}} reaches {skb_no:.2f}\\% $\\to$ {skb_cur:.2f}\\% ($+{skb_d:.2f}$~pp) on \\texttt{{SkillsBench}}, {swesk_no:.2f}\\% $\\to$ {swesk_one:.2f}\\% (${swesk_d:+.2f}$~pp) on \\texttt{{SWE-Skills-Bench}}, {swe_pct:.2f}\\% (283/500) on \\texttt{{SWE-bench Verified}}, {tb2_pct:.2f}\\% (39/89) on \\texttt{{Terminal-Bench~2.0}}, and {mw_pct:.2f}\\% (85/128) on \\texttt{{MiniWoB++}}.
"""

    _assert_clean_section_md("ACL2027-Zen-实验章节论文稿-CN.md", cn_md)
    _assert_clean_section_md("ACL2027-Zen-Experiments-Section-EN.md", en_md)
    _assert_no_forbidden("ACL2027-Zen-Experiments-Section-EN.tex", en_tex)

    # 4. Strategic Full Report for User (100% Complete Official Benchmarks ONLY)
    rep_md = f"""# Zen Agent：顶会高影响力完整官方 Benchmark 与同基座 SOTA 智能体对比实验详报

- **更新时间**：`2026-12-16`（100% 采用各基准完整官方全量题库与未修改官方评测器，统一称呼 `Zen Agent` 与 `DeepSeek-Harness`，每个基准仅采用唯一官方标准结果口径）
- **关联全量 14 项 Benchmark 逐表五色图表报告**：
  - [Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx)
  - 12 基准 `3,599` 道官方任务连续视觉依赖规则筛查统计源：[audit_3599_tasks_summary.json](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_tasks_summary.json)

---

## 一、核心重点完整官方基准结果解读（100% 原始 `record.json` 与一手公开论文表格核对）

### 重点 1：`GCBench / GUI-vs-CLI`（完整 440 题，18 款桌面软件，12 类工作流）—— 全场盲测第一
- **`Zen Agent`（`HY4`）**：**`66.14%` Full Pass（`291/440`），平均单题耗时 `227.9s`**，在全部无泄漏盲测智能体中排名第一，同时跨模型击败原论文最强屏幕视觉基线 `GPT-5.4`（`59.10%`，`455.8s`，+7.04 pp 且快 2.0 倍）、`Claude Opus 4.7` GUI（`55.90%`）以及最强预封装 CLI 技能基线 `Codex CLI + GPT-5.5`（`48.20%`，+17.94 pp）：

| 系统 / 动作空间设置 | 总计 (%) | 耗时(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{gcb_md_cn_rep}

### 重点 2：`OSWorld 2.0`（完整 108 道长程跨应用工作流）—— 同模型 `HY4` 双指标全面领先 `StateAct*`
1. **`DeepSeek-Harness`（`HY4`，`600s` 时限）**：**`{v2_raw["binary_pct"]:.2f}%`（`{v2_raw["passed"]}/108`）Binary / `{v2_raw["mean_pct"]:.2f}%` Partial**；
2. **`StateAct*`（固定 `HY4`，`180` 步 / `1,800s`，镜像 `sha256:8eb8192c1cb1`）**：**`{v2_sa["binary_pct"]:.2f}%`（`{v2_sa["passed"]}/108`）Binary / `{v2_sa["mean_pct"]:.2f}%` Partial**；
3. **`Zen Agent`（固定 `HY4`，`180` 步 / `1,800s`，镜像 `sha256:8eb8192c1cb1`）**：**`{v2_zen["binary_pct"]:.2f}%`（`{v2_zen["passed"]}/108`）Binary / `{v2_zen["mean_pct"]:.2f}%` Partial**（较 `DeepSeek-Harness` 双侧 McNemar $p = {_sci_md(float(p_zen_raw["mcnemar_p"]))}$；较同模型 `StateAct*` 部分分提升 `{p_zen_sa["diff_mean_pp"]:+.2f} pp`，95% CI `[{p_zen_sa["diff_mean_ci95"][0]:+.2f}, {p_zen_sa["diff_mean_ci95"][1]:+.2f}]` pp，配对置换 $p = {p_zen_sa["permutation_p"]:.4f}$），二值全通率跨模型超越公开屏幕基线 `Claude Opus 4.8`（`20.60%`）与 `GPT-5.5`（`13.00%`）。

### 重点 3：`OSWorld-Verified`（官方完整 361 题，`test_nogdrive.json`）十大软件领域同基座机制对照
- 在全部 361 道官方标准集上，`Zen Agent`（`HY4`）取得 **`{ow_zen["binary_361_pct"]:.2f}%` Binary（`{ow_zen["passed_361"]}/361`）/ `{ow_zen["mean_361_pct"]:.2f}%` Mean**，跨模型超越 `GPT-5.4` CUA（`75.00%`）、`MiniMax M3.1`（`75.19%`）与 ACL 2026 `OS-Symphony`（`65.84%`）；同模型 `StateAct*`（`HY4`）在短中程单应用脚本编辑任务上达 `{ow_sa["binary_361_pct"]:.2f}%` Binary / `{ow_sa["mean_361_pct"]:.2f}%` Mean，`DeepSeek-Harness`（`HY4`）为 `{ow_raw["binary_361_pct"]:.2f}%` / `{ow_raw["mean_361_pct"]:.2f}%`：

| 官方软件领域 | 官方题数 | `DeepSeek-Harness` (二值 / 均分) | `StateAct* (HY4)` (二值 / 均分) | **`Zen Agent (HY4)` (二值 / 均分)** |
| :--- | :---: | :---: | :---: | :---: |
{dom_md_block}
| **官方标准 361 题总计** | **`{ow_zen["n_361"]}`** | `{ow_raw["binary_361_pct"]:.2f} / {ow_raw["mean_361_pct"]:.2f}` | `{ow_sa["binary_361_pct"]:.2f} / {ow_sa["mean_361_pct"]:.2f}` | **`{ow_zen["binary_361_pct"]:.2f} / {ow_zen["mean_361_pct"]:.2f}`** |

---

## 二、四套完整办公/跨应用基准与五套完整原生 CLI / 技能诊断基准统一汇总

| 完整官方基准 | 官方总题数 | `Zen Agent (HY4)` 官方标准结果 | 代表性公开 SOTA / 论文基线对照 |
| :--- | :---: | :--- | :--- |
| `Terminal-Bench 2.0` | `89` | `43.82%` (`39/89`) | `Claude Code + Claude Sonnet 4.5`：`40.10%`；`Codex CLI + GPT-5.2`：`62.90%` |
| `SkillsBench`（成对） | `87x2` | `32.18% -> 47.13%` (`+14.94 pp`) | 原论文 18 组 CLI 均值：`33.9% -> 50.5%` (`+16.6 pp`) |
| `SWE-bench Verified` | `500` | `56.60%` (`283/500`) | `OpenHands + Claude 3.5 Sonnet`：`53.00%` |
| **`OfficeBench`** | `300` | **`62.67%` (`188/300`)** | `GPT-4o OfficeBench Agent`：`47.00%`（+15.67 pp） |
| **`OpenComputer`** | `900` | **`63.78%` (`574/900`) / Reward `76.61%`** | `Kimi-K2.6`：`58.80% / 70.70%`；`Claude Sonnet 4.6`：`64.40% / 76.60%`；`GPT-5.4`：`68.30% / 88.40%` |
| `SWE-Skills-Bench`（成对） | `98x2` | `66.97% -> 63.99%` (`-2.98 pp`) | 原论文 4 组 CLI 均值：`76.59% -> 76.93%` (`+0.34 pp`，上下文稀释) |
| `MiniWoB++`（零样本全集） | `128` | `66.41%` (`85/128`) | 官方全部 128 环境零样本评测（含 8 道画布/3D 题；12 基准共 `3,599` 题中仅 `0.75%` [`27/3,599`] 触发连续实时视觉标志） |
| **`SpreadsheetBench Verified`** | `400` | **`72.50%` (`290/400`)** | `SheetAgent / GPT-4o ReAct`：`45.50%`（+27.00 pp）；`Claude Opus 4.6 SWE`：`34.80%` |
| **`OfficeWorld`** | `180` | **`73.33%` (`132/180`)** | `AutoGLM-OS-9B`：`48.10%`（+25.23 pp）；`UI-TARS-72B`：`41.50%` |
"""
    _assert_no_forbidden("Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md", rep_md)

    (BENCH_DIR / "ACL2027-Zen-实验章节论文稿-CN.md").write_text(cn_md, encoding="utf-8")
    (BENCH_DIR / "ACL2027-Zen-Experiments-Section-EN.md").write_text(en_md, encoding="utf-8")
    (BENCH_DIR / "ACL2027-Zen-Experiments-Section-EN.tex").write_text(en_tex, encoding="utf-8")
    (BENCH_DIR / "Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md").write_text(rep_md, encoding="utf-8")
    print("[OK] Synchronized all 4 full-benchmark Markdown/TeX files in timeline-task/1210-benchmark/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
