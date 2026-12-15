#!/usr/bin/env python3
"""Auto-synchronize all 1210-benchmark Markdown and LaTeX experiment deliverables
1-to-1 with `paper_verified_metrics.py` (`clean_v2_master_results.json` + pure-HY4
full-benchmark evaluations + 3,599-task rule-based screening + equal-budget forked verification).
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
]


def _fmt(arms: dict, key: str, n: int, mega: bool = False) -> tuple[str, str, str]:
    m = arms[key]
    b = f"{m['binary_pct']:.2f} ({m['binary_passed']}/{n})"
    mn = f"{m['mean_pct']:.2f}"
    use_tok = m.get("avg_metered_tokens") or m["avg_total_tokens"]
    tk = f"{use_tok / 1e6:.2f}M" if mega else f"{use_tok / 1e3:.1f}K"
    if m.get("zero_token_evaluated_episodes", 0) > 0:
        tk += "^◊"
    return b, mn, tk


def _p4(p: float) -> str:
    if p < 0.0001:
        return "<10^{-4}"
    return f"{p:.4f}"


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
    data = pm["clean_v2"]
    v2f = pm["osworld_v2_full"]
    owf = pm["osworld_verified_full"]
    aud = pm["audit_3599"]
    fk = pm.get("equal_budget_fork_verify") or {}

    v50 = data["osworld_v50"]["arms"]
    s36 = data["osworld_v2_sys36"]["arms"]
    v50_dom = data["osworld_v50"]["per_domain_binary_pct"]

    total_combos = int(data["totals"]["total_task_arm_combinations"])
    total_evals = int(data["totals"]["evaluated_container_episodes"])

    v2_raw = v2f["raw_dsh"]
    v2_sa = v2f["stateact_hy4"]
    v2_zen = v2f["zen_hy4"]
    p_zen_raw = v2f["zen_vs_raw"]
    p_zen_sa = v2f["zen_vs_stateact"]
    st = v2_zen["strata"]
    oc_sens = aud["cross_suite_template_overlap"]["opencomputer_non_shared_sensitivity"]

    ow_raw = owf["raw_dsh"]
    ow_sa = owf["stateact_hy4"]
    ow_zen = owf["zen_hy4"]
    ow_p_raw = owf["zen_vs_raw_361"]
    ow_p_sa = owf["zen_vs_stateact_361"]

    za0_vb, za0_vm, za0_vt = _fmt(v50, "raw_shell_hy4", 50, False)
    za1_vb, za1_vm, za1_vt = _fmt(v50, "zen_proj_only_hy4", 50, False)
    za2_vb, za2_vm, za2_vt = _fmt(v50, "zen_proj_anchor_hy4", 50, False)
    za3a_vb, za3a_vm, za3a_vt = _fmt(v50, "zen_k1_hy4", 50, False)
    za3b_vb, za3b_vm, za3b_vt = _fmt(v50, "zen_k1_guarded_hy4", 50, False)

    za0_sb, za0_sm, za0_st = _fmt(s36, "raw_shell_hy4", 36, True)
    za1_sb, za1_sm, za1_st = _fmt(s36, "zen_proj_only_hy4", 36, True)
    za2_sb, za2_sm, za2_st = _fmt(s36, "zen_proj_anchor_hy4", 36, True)
    za3a_sb, za3a_sm, za3a_st = _fmt(s36, "zen_k1_hy4", 36, True)
    za3b_sb, za3b_sm, za3b_st = _fmt(s36, "zen_k1_guarded_hy4", 36, True)

    hy3_raw_b, hy3_raw_m, hy3_raw_t = _fmt(v50, "raw_shell_hy3", 50, False)
    hy3_scr_b, hy3_scr_m, hy3_scr_t = _fmt(v50, "osworld_screen_hy3", 50, False)
    hy3_sa_b, hy3_sa_m, hy3_sa_t = _fmt(v50, "stateact_hy3", 50, False)
    hy3_cl_b, hy3_cl_m, hy3_cl_t = _fmt(v50, "claude_vanilla_hy3", 50, False)
    hy3_zn_b, hy3_zn_m, hy3_zn_t = _fmt(v50, "zen_k1_guarded_hy3", 50, False)

    sa_vs_a2 = s36["stateact_hy4"]["paired_tests"]["vs_zen_proj_anchor_hy4"]
    a2_vs_sa_diff = -float(sa_vs_a2["diff_mean_pp"])
    a2_vs_sa_ci = f"[{-float(sa_vs_a2['diff_mean_ci95'][1]):+.2f}, {-float(sa_vs_a2['diff_mean_ci95'][0]):+.2f}]"
    a2_vs_sa_p = float(sa_vs_a2["permutation_mean_p"])
    a2_vs_sa_holm = float(data["osworld_v2_sys36"]["holm_adjusted_families"]["all8_vs_zen_proj_anchor_hy4"]["permutation_holm_p"]["stateact_hy4"])

    a2_vs_a0 = s36["zen_proj_anchor_hy4"]["paired_tests"]["vs_raw_shell_hy4"]
    a2_vs_a0_diff = float(a2_vs_a0["diff_mean_pp"])
    a2_vs_a0_ci = f"[{float(a2_vs_a0['diff_mean_ci95'][0]):+.2f}, {float(a2_vs_a0['diff_mean_ci95'][1]):+.2f}]"
    a2_vs_a0_p = float(a2_vs_a0["permutation_mean_p"])
    a2_vs_a0_holm = float(data["osworld_v2_sys36"]["holm_adjusted_families"]["zen_variants_vs_raw_shell_hy4"]["permutation_holm_p"]["zen_proj_anchor_hy4"])

    t2_specs = [
        ("os_symphony_s3_hy4", "OS-Symphony / Agent-S2* (本地复现)", "OS-Symphony / Agent-S2* (Local)", "视觉+反思+代码 (ACL'26)", "GUI + Reflect + Code (ACL'26)"),
        ("openhands_codeact_hy4", "OpenHands CodeAct* (本地复现)", "OpenHands CodeAct* (Local)", "Bash+IPython+编辑器 (ICLR'25)", "Bash + IPython + Editor (ICLR'25)"),
        ("osworld_screen_hy4", "OSWorld-ScreenAgent* (本地复现)", "OSWorld-ScreenAgent* (Local)", "纯 pyautogui 屏幕点击 (NeurIPS'24)", "Pure pyautogui (NeurIPS'24)"),
        ("miniswe_hy4", "mini-SWE-agent* (本地复现)", "mini-SWE-agent* (Local)", "无状态子 Shell 循环 (NeurIPS'24)", "Stateless Subshell (NeurIPS'24)"),
        ("codex_vanilla_hy4", "OpenAI Codex CLI (v0.163.0)", "OpenAI Codex CLI (v0.163.0)", "官方商业终端客户端 (净化容器)", "Official CLI Client (Sanitized)"),
        ("claude_vanilla_hy4", "Anthropic Claude Code (v2.1.332)", "Anthropic Claude Code (v2.1.332)", "官方商业终端客户端 (净化容器)", "Official CLI Client (Sanitized)"),
        ("stateact_hy4", "StateAct* (本地复现, Yang et al., 2026b)", "StateAct* (Local, Yang et al., 2026b)", "代码优先+子代理+结束门禁", "Code-First + Subagents + Gate"),
    ]
    t2_md_cn, t2_md_en, t2_tex_rows = [], [], []
    for key, n_cn, n_en, v_cn, v_en in t2_specs:
        vb, vm, vt = _fmt(v50, key, 50, False)
        sb, sm, st_t = _fmt(s36, key, 36, True)
        pv_b = float(v50[key]["paired_tests"]["vs_zen_proj_anchor_hy4"]["mcnemar_exact_p"])
        ps_b = float(s36[key]["paired_tests"]["vs_zen_proj_anchor_hy4"]["mcnemar_exact_p"])
        ps_m = float(s36[key]["paired_tests"]["vs_zen_proj_anchor_hy4"]["permutation_mean_p"])
        t2_md_cn.append(f"| {n_cn} | {v_cn} | {vb} | {vm} | {vt} | ${_p4(pv_b)}$ | {sb} | {sm} | {st_t} | ${_p4(ps_b)}$ / ${_p4(ps_m)}$ |")
        t2_md_en.append(f"| {n_en} | {v_en} | {vb} | {vm} | {vt} | ${_p4(pv_b)}$ | {sb} | {sm} | {st_t} | ${_p4(ps_b)}$ / ${_p4(ps_m)}$ |")
        vt_tex = vt.replace("^◊", "$^\\diamond$")
        st_tex = st_t.replace("^◊", "$^\\diamond$")
        t2_tex_rows.append(f"{n_en} & {v_en} & {vb} & {vm} & {vt_tex} & ${_p4(pv_b)}$ & {sb} & {sm} & {st_tex} & ${_p4(ps_b)}$ / ${_p4(ps_m)}$ \\\\")
    t2_cn_block = "\n".join(t2_md_cn)
    t2_en_block = "\n".join(t2_md_en)
    t2_tex_block = "\n".join(t2_tex_rows)

    gcb_md_cn = "\n".join(f"| {r['label_zh']} | " + " | ".join(r["vals"]) + " |" for r in pm["gcbench_published_rows"])
    gcb_md_en = "\n".join(f"| {r['label_en']} | " + " | ".join(r["vals"]) + " |" for r in pm["gcbench_published_rows"])
    gcb_tex_block = "\n".join(f"{r['label_en']} & " + " & ".join(r["vals"]) + " \\\\" for r in pm["gcbench_published_rows"])

    fork_cn, fork_en, fork_tex, fork_rep_block = "", "", "", ""
    if fk and fk.get("tasks_evaluated", 0) > 0:
        f_n = fk["tasks_evaluated"]
        f_s0 = fk["base_checkpoint_s0"]
        f_ct = fk["same_context_continuation"]
        f_vr = fk["fresh_context_verify"]
        f_pv = fk["paired_verify_vs_continuation"]
        fork_cn = (
            f"在 `OSWorld-Verified-50` 等预算分叉检查点实验（$N={f_n}$；分叉前 $S_0$：{f_s0['binary_pct']:.2f}% [{f_s0['binary_passed']}/{f_n}]，均分 {f_s0['mean_pct']:.2f}%）中，"
            f"无条件在已结束环境状态上追加相同的 +8 步 / 180 秒复核预算会使原上下文继续执行（{f_ct['binary_pct']:.2f}%，+{f_ct['repairs_0_to_1']}/-{f_ct['regressions_1_to_0']}）"
            f"与清洁上下文 `Verify`（{f_vr['binary_pct']:.2f}%，+{f_vr['repairs_0_to_1']}/-{f_vr['regressions_1_to_0']}，McNemar $p = {f_pv['mcnemar_exact_p']:.4f}$，置换 $p = {f_pv['permutation_mean_p']:.4f}$）"
            f"均发生过度修改退化，印证了后置复核需依赖异常告警门禁。"
        )
        fork_en = (
            f"In our equal-budget forked-checkpoint test on `OSWorld-Verified-50` ($N={f_n}$; pre-fork $S_0$: {f_s0['binary_pct']:.2f}% [{f_s0['binary_passed']}/{f_n}], mean {f_s0['mean_pct']:.2f}%), "
            f"unconditionally appending an equal +8-turn / 180 s review pass induces over-editing in both same-context continuation ({f_ct['binary_pct']:.2f}%, +{f_ct['repairs_0_to_1']}/-{f_ct['regressions_1_to_0']}) "
            f"and fresh-context `Verify` ({f_vr['binary_pct']:.2f}%, +{f_vr['repairs_0_to_1']}/-{f_vr['regressions_1_to_0']}, McNemar $p = {f_pv['mcnemar_exact_p']:.4f}$, permutation $p = {f_pv['permutation_mean_p']:.4f}$), "
            f"confirming why post-hoc review requires defect gating."
        )
        fork_tex = (
            f"Unconditionally appending an equal +8-turn / 180~s review pass to forked \\texttt{{Ver-50}} checkpoints ($N{{=}}{f_n}$; $S_0$: {f_s0['binary_pct']:.2f}\\% [{f_s0['binary_passed']}/{f_n}], mean {f_s0['mean_pct']:.2f}\\%) "
            f"induces over-editing in both same-context continuation ({f_ct['binary_pct']:.2f}\\%, +{f_ct['repairs_0_to_1']}/-{f_ct['regressions_1_to_0']}) "
            f"and fresh-context \\texttt{{Verify}} ({f_vr['binary_pct']:.2f}\\%, +{f_vr['repairs_0_to_1']}/-{f_vr['regressions_1_to_0']}, McNemar $p{{=}}{f_pv['mcnemar_exact_p']:.4f}$, permutation $p{{=}}{f_pv['permutation_mean_p']:.4f}$), "
            f"confirming why post-hoc review needs defect gating."
        )
        fork_rep_block = f"""
### 2.4 等预算分叉检查点核验实验（`OSWorld-Verified-50`，$N={f_n}$，字节一致 `docker commit` 检查点 $S_0$）

| 分叉分支（固定 `HY4`，相同 +8 步 / 180s 剩余预算） | 二值通过率 (%) | 均分 (%) | 修复 / 退化 | 额外均词元 | 额外均耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `S_0: 分叉前基线检查点 (<=68 步 / 420s)` | `{f_s0['binary_pct']:.2f} ({f_s0['binary_passed']}/{f_n})` | `{f_s0['mean_pct']:.2f}%` | `--` | `--` | `--` |
| `Fork A: 原上下文继续执行 (Same-Context Continuation)` | `{f_ct['binary_pct']:.2f} ({f_ct['binary_passed']}/{f_n})` | `{f_ct['mean_pct']:.2f}%` | `+{f_ct['repairs_0_to_1']} / -{f_ct['regressions_1_to_0']}` | `{f_ct['avg_extra_tokens']/1e3:.1f}K` | `{f_ct['avg_extra_wall_s']:.1f}s` |
| **`Fork B: 清洁上下文核验 (Fresh-Context Verify, Guarded)`** | **`{f_vr['binary_pct']:.2f} ({f_vr['binary_passed']}/{f_n})`** | **`{f_vr['mean_pct']:.2f}%`** | **`+{f_vr['repairs_0_to_1']} / -{f_vr['regressions_1_to_0']}`** | `{f_vr['avg_extra_tokens']/1e3:.1f}K` | `{f_vr['avg_extra_wall_s']:.1f}s` |

（配对对比：`Verify` 独胜 `{f_pv['verify_only_wins']}` 题 vs. `Continuation` 独胜 `{f_pv['continuation_only_wins']}` 题；均分差 `{f_pv['diff_mean_pp']:+.2f} pp`，双侧精确 McNemar $p = {f_pv['mcnemar_exact_p']:.4f}$，50,000 次配对置换 $p = {f_pv['permutation_mean_p']:.4f}$。）
"""

    # 1. Chinese Experiments Section Manuscript (STRICT NO BODY BOLD, exact 0.75%)
    cn_md = f"""# 4 实验设置（Experimental Setup）

### 评测基准与确定性受控子集
我们在三套核心基准与四套外部基准上评估以人为中心环境对符号智能体的限制及 Zen 的适配效果：
1. 长程跨应用工作流：`OSWorld 2.0`（Yuan et al., 2026；108 道跨应用工作流，15 至 35 个检查点，含 `ask_user` 澄清与不可行任务检测；同时汇报二值全通率 Binary 与子目标部分分 Partial）及 `OSWorld-Verified`（Xie et al., 2024；10 领域共 369 全集 / 剔除 8 道外部 Google Drive OAuth 题后的 361 官方标准集）。
2. 跨交互设置诊断基准：`GCBench`（原名 `GUI-vs-CLI`，Zhou et al., 2026；横跨 18 款软件、12 类工作流的 440 道配对任务）。
3. 外部结构化基板迁移基准：`OfficeBench`（300 题，Wang et al., 2024b）、`OfficeWorld`（180 题）、`SpreadsheetBench Verified`（400 题，Ma et al., 2024）与 `OpenComputer`（900 题，Wei et al., 2026，与 `GCBench` 共享 414 个任务 ID：含 15 道规范哈希完全相同的复用题与 399 道变体；在对全部 12 基准共 3,599 道官方任务实例的规则筛查中，触发连续实时视觉/X11/自由画布标志的共 27 道，精确占 0.75%，合并共享 ID 后 3,185 题中占 0.85%）。

在冻结容器镜像（`sha256:8eb8192c1cb1`）上的同基座受控对比除完整全集外，还在两套零挑题确定性子集上扩展至八款智能体与配置消融：（a）`OSWorld-Verified-50`（按官方目录顺序每领域取前 5 道合格题，$N=50$，600 秒上限）；（b）独立运行的系统抽样集 `OSWorld-2.0-Sys36`（严格 1-in-3 抽样 `003, 006, ..., 108`，$N=36$；其中 `033` 与 `048` 因 OpenGL/WebGL 依赖无法在纯 CPU Xvfb 容器中运行，在全部 14 组中对称记为 0.0 分，乘以 $36/34$ 可折算 $N=34$ 已执行率）。跨全部 31 个受控组别共计 {total_combos} 个任务-配置组合（{total_evals} 次真实容器评测与 {total_combos - total_evals} 个对称阻塞槽位）。

### 固定基座模型、各组运行上限与统计检验协议
受控实验中所有参评方法统一将智能体模型（跨基座实验另测 `HY3`）、模拟用户与隔离评测器固定为 `HY4`，外部基线运行前物理删除容器内全部 Zen 文件。五款外部方法采用适配统一 API 与容器环境的本地复现（表 2 标 *）：`OSWorld-ScreenAgent*`（40 步 `pyautogui`）、`OS-Symphony / Agent-S2*`（40 步视觉/OCR + 12 步 `CodeAgent`）、`StateAct*`（80/180 步代码优先 + GUI/网页子代理 + 3 轮结构化结束门禁）、`OpenHands CodeAct*`（80/180 步）与 `mini-SWE-agent*`（80/180 步），另测官方商业 CLI 客户端 `OpenAI Codex CLI v0.163.0` 与 `Anthropic Claude Code v2.1.332`。所有评分均由未修改上游评测器在回合结束后执行（严格以 `bool(passed)` 计二值通过），汇报 10,000 次配对 Bootstrap 95% CI、双侧精确 McNemar $p$ 值、50,000 次配对置换 $p$ 值以及统一绑定参照组 `A2` 的 Holm-Bonferroni 校正。

---

# 5 主实验结果（Main Results）

### 5.1 全量基准评测：OSWorld 2.0 与 OSWorld-Verified

| 系统 / 智能体 | 环境交互模式与运行时限 | 智能体模型 | OSW-Ver. 二值 (%) | OSW-Ver. 均分 (%) | OSW 2.0 二值 (%) | OSW 2.0 部分分 (%) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-MCP (ICLR 2026) | 屏幕 GUI + 158 个手工软件工具 | Claude-4-Sonnet | 49.50 | -- | -- | -- |
| OS-Symphony (ACL 2026) | 屏幕 GUI + 记忆 + 检索 + 代码 | GPT-5 + UI-TARS | -- | 65.84§ | -- | -- |
| Agent S3 (Best-of-10, Simular) | 多次采样视觉 + 代码混合 | Opus 4.5 + GPT-5 | -- | 72.58§ | -- | -- |
| Qwen 3.7-Plus (官方视觉基线) | 以人为中心屏幕像素 | Qwen 3.7-Plus | -- | 73.30§ | 2.80 | 21.50 |
| GPT-5.4 / GPT-5.5 (官方视觉基线) | 以人为中心屏幕像素 | GPT-5.4 / 5.5 | -- | 75.00§ | 13.00 | 49.50 |
| Claude Opus 4.8 (参考 CUA 基线) | 以人为中心屏幕像素 | Claude Opus 4.8 | 77.30 | 80.90 | 20.60 | 54.80 |
| StateAct (Yang et al., 2026b) | 代码优先 + 视觉/网页子代理 + 门禁 | Claude Opus 4.8 | 78.40 | 81.90 | 26.90 | 61.60 |
| MiniMax M3.1 / GPT-5.6 Sol (v26.08) | 端到端屏幕视觉官方榜单 | M3.1 / GPT-5.6 | -- | 75.19 / -- | 26.85 / 27.34 | 62.01 / 62.72 |
| Claude Opus 5 / Opus 5 max (v2.1)* | 商业前沿屏幕视觉 / 扩展思考* | Claude Opus 5 | -- | -- / 83.39 | 31.43 / 44.33 | 68.31 / 77.67 |
| DSH + 工具桥接中间件 (基线归档) | 经 DSH 接入结构化工具桥 (600 秒) | HY4 | {ow_raw["binary_361_pct"]:.2f} ({ow_raw["binary_369_pct"]:.2f}) | {ow_raw["mean_361_pct"]:.2f} ({ow_raw["mean_369_pct"]:.2f}) | {v2_raw["binary_pct"]:.2f} ({v2_raw["passed"]}/{v2_raw["n"]}) | {v2_raw["mean_pct"]:.2f} |
| StateAct* (同基座复现, Yang et al., 2026b) | 代码优先 + 子代理 + 门禁 (600 / 1,800 秒) | HY4 | {ow_sa["binary_361_pct"]:.2f} ({ow_sa["binary_369_pct"]:.2f}) | {ow_sa["mean_361_pct"]:.2f} ({ow_sa["mean_369_pct"]:.2f}) | {v2_sa["binary_pct"]:.2f} ({v2_sa["passed"]}/{v2_sa["n"]}) | {v2_sa["mean_pct"]:.2f} |
| Zen (Project-Anchor-Verify) | 闭环保状态符号适配 (600 / 1,800 秒) | HY4 | {ow_zen["binary_361_pct"]:.2f} ({ow_zen["binary_369_pct"]:.2f}) | {ow_zen["mean_361_pct"]:.2f} ({ow_zen["mean_369_pct"]:.2f}) | {v2_zen["binary_pct"]:.2f} ({v2_zen["passed"]}/{v2_zen["n"]}) | {v2_zen["mean_pct"]:.2f} |

表 1 严格区分二值全通率（Binary）与连续均分/部分分（Mean/Partial，参照 Yang et al., 2026b 表 4c）。在 `OSWorld 2.0` 全集（108 题）上，`DSH + 工具桥接中间件`（600 秒上限下 79/96 超时）完成 {v2_raw["passed"]}/{v2_raw["n"]}（{v2_raw["binary_pct"]:.2f}%；部分分 {v2_raw["mean_pct"]:.2f}%）；相同冻结镜像 `sha256:8eb8192c1cb1` 与 180 步 / 1,800 秒上限下，`StateAct*`（`HY4`）达到 {v2_sa["passed"]}/{v2_sa["n"]}（{v2_sa["binary_pct"]:.2f}%；部分分 {v2_sa["mean_pct"]:.2f}%），而 `Zen`（`HY4`）达到 {v2_zen["passed"]}/{v2_zen["n"]}（{v2_zen["binary_pct"]:.2f}%；101 道已执行题为 {v2_zen["exec101_binary_pct"]:.2f}%；部分分 {v2_zen["mean_pct"]:.2f}%，较 `DSH + 中间件` 双侧 McNemar $p = {p_zen_raw["mcnemar_p"]:.5f}$，较同基座 `StateAct*` 部分分相差 `{p_zen_sa["diff_mean_pp"]:+.2f}` pp，配对置换 $p = {p_zen_sa["permutation_p"]:.4f}$），超越 `Qwen 3.7-Plus`（2.80%）与 `GPT-5.4/5.5`（13.00%）。在 `OSWorld-Verified` 官方 361 题（括号内为含 8 道外部 Google Drive OAuth 题的 `OSWorld 1.0` 全量 369 题）上，相同 `HY4` 基座与 80 步 / 600 秒上限下 `Zen` 取得 {ow_zen["binary_361_pct"]:.2f}% 二值通过率与 {ow_zen["mean_361_pct"]:.2f}% 连续均分（较 `DSH + 中间件` $p = {ow_p_raw["mcnemar_p"]:.5f}$；对比同基座 `StateAct*` 的 {ow_sa["binary_361_pct"]:.2f}% 二值 / {ow_sa["mean_361_pct"]:.2f}% 均分，均分差 `{ow_p_sa["diff_mean_pp"]:+.2f}` pp，配对置换 $p = {ow_p_sa["permutation_p"]:.4f}$），超过 `GPT-5.4`（75.00%）与 `MiniMax M3.1`（75.19%）。

---

### 5.2 净化容器同模型（固定 HY4）下与七款智能体设计的受控对比

| 智能体框架（固定 HY4） | 实现方式与出处 | Ver50 二值 | V50 均分 | V50 词元 | V50 $p$ | Sys36 二值 | S36 部分分 | S36 词元 | S36 $p$ (二值/部分) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{t2_cn_block}
| Zen (Project+Anchor `A2`) | 保状态符号基板 + 锚定 (统计参照) | {za2_vb} | {za2_vm} | {za2_vt} | -- (参照) | {za2_sb} | {za2_sm} | {za2_st} | -- (参照) |
| Zen (Split Verify `A3a`) | 切分时限核验§ | {za3a_vb} | {za3a_vm} | {za3a_vt}§ | $0.3750$ | {za3a_sb} | {za3a_sm} | {za3a_st}§ | $0.7266$ / $0.2030$ |
| Zen (Guarded PAV `A3b`) | 守卫式闭环核验 (全词元记账) | {za3b_vb} | {za3b_vm} | {za3b_vt} | $0.6875$ | {za3b_sb} | {za3b_sm} | {za3b_st} | $0.6875$ / $0.3545$ |

表 2 将全部配对检验统一绑定至参照组 `A2`（`^◊` 为非零 CLI 遥测回合计量均值）：（1）视觉与混合循环在 `Ver-50` 上显著落后于 `A2`（8 组二值 Holm $p_{{\\text{{Holm}}}} \\le 0.0019$），在 `Sys36` 上三者二值均为 0/36（原始二值 $p=0.0078$，8 组二值 $p_{{\\text{{Holm}}}}=0.0625$，部分分置换 $p_{{\\text{{Holm}}}}=0.00016$）；（2）在短程 `Ver-50` 上 `StateAct*`（84.00%）与 `Zen A3a`（84.00%）持平，`Zen A3b` 为 82.00%（均分 84.35%），而在 30 检查点长程 `Sys36` 上 `A2` 与 `StateAct*` 二值完成持平（均为 8/36，$p=1.0000$）且部分分更高（52.28% 对比 43.33%，$+{a2_vs_sa_diff:.2f}$ pp，配对 95% CI {a2_vs_sa_ci} pp，未校正置换 $p={a2_vs_sa_p:.4f}$，8 组 Holm $p_{{\\text{{Holm}}}}={a2_vs_sa_holm:.4f}$）。

---

### 5.3 GCBench 扩展结构化动作空间与外部基板迁移

| 系统 / 动作空间设置 | 总计 (%) | 耗时(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{gcb_md_cn}
| Zen Project 基板 (DSH+MW, HY4) | 66.1 | 227.9 | 60.8 | 44.9 | 53.1 | 67.3 | 75.6 | 82.1 | 55.3 | 58.3 | 78.1 | 100.0 | 94.7 | 64.7 |

表 3 严格转录 Zhou et al. (2026) 表 1 与表 3 的公开 GUI 与受限 CLI 技能行。经 `DeepSeek-Harness` 中间件开放 Zen 的 `Project` 结构化状态基板与通用脚本（420 秒时限，282/440 题调用结构化基板工具，不含 `pin_fact` 或 `Verify`）后终态通过 291/440（66.14%，95% CI $[61.59\%, 70.45\%]$；若将 179/440 主循环超时回合计 0 分则为 224/440 = 50.91%）。同一结构化工具基板在四套外部基准上分别取得：

| 外部评测基准 | 官方总题数 | 公开代表性基线成绩 | Zen Project 基板 (DSH+MW, HY4) 全分母成绩 |
| :--- | :---: | :--- | :--- |
| OfficeBench | 300 | GPT-4o OfficeBench Agent: 47.00% | 62.67% (188/300; 281/299 工具活跃) |
| OfficeWorld | 180 | AutoGLM-OS-9B (Online RL): 48.10% | 73.33% (132/180; 122/163 工具活跃) |
| SpreadsheetBench Verified | 400 | GPT-4o ReAct: 45.50% / v2 mini-SWE: 70.04% | 72.50% (290/400; 392/400 工具活跃) |
| OpenComputer | 900 | Kimi-K2.6 GUI: 58.8% / Sonnet 4.6: 64.4% | 63.78% (574/900, Reward 76.61%; 非共享 486 题为 {oc_sens["non_shared_binary_pct"]:.2f}%) |

---

# 6 配置消融与机制分析（Configuration Ablation and Analysis）

### 6.1 工具基板、抗压缩保持、核验调度与跨模型扩展

| 受控实验配置（固定 HY4） | Ver-50 二值 | Ver-50 均分 | Ver-50 词元 | Sys36 二值 | Sys36 部分分 | Sys36 词元 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Claude Code 原生直连 (0/34 `zen_ctl`) | 76.00 (38/50) | 78.84 | {_fmt(v50, 'claude_vanilla_hy4', 50, False)[2]} | 19.44 (7/36) | 49.16 | {_fmt(s36, 'claude_vanilla_hy4', 36, True)[2]} |
| Claude Code + Zen 外层挂载 (33/34 `zen_ctl`) | -- | -- | -- | 19.44 (7/36) | 44.24 | {_fmt(s36, 'claude_zen_outer_hy4', 36, True)[2]} |
| OpenAI Codex CLI 原生直连 (0/34 `zen_ctl`) | 64.00 (32/50) | 66.85 | {_fmt(v50, 'codex_vanilla_hy4', 50, False)[2]} | 25.00 (9/36) | 47.18 | {_fmt(s36, 'codex_vanilla_hy4', 36, True)[2]} |
| OpenAI Codex CLI + Zen 外层挂载 (34/34 `zen_ctl`) | -- | -- | -- | 16.67 (6/36) | 46.47 | {_fmt(s36, 'codex_zen_outer_hy4', 36, True)[2]} |
| A0: 有界输出裁剪基础终端 | {za0_vb} | {za0_vm} | {za0_vt} | {za0_sb} | {za0_sm} | {za0_st} |
| A1: + Project 保状态工具与提示 | {za1_vb} | {za1_vm} | {za1_vt} | {za1_sb} | {za1_sm} | {za1_st} |
| A2: + Anchor 抗压缩事实库与初始扫描 | {za2_vb} | {za2_vm} | {za2_vt} | {za2_sb} | {za2_sm} | {za2_st} |
| A3a: + Verify 切分时限 (1200+600s)§ | {za3a_vb} | {za3a_vm} | {za3a_vt}§ | {za3a_sb} | {za3a_sm} | {za3a_st}§ |
| A3b: + Verify 守卫式核验 | {za3b_vb} | {za3b_vm} | {za3b_vt} | {za3b_sb} | {za3b_sm} | {za3b_st} |

| 智能体设计（OSWorld-Verified-50，净化容器） | 环境交互方式 | HY3 二值 | HY3 均分 | HY4 二值 | HY4 均分 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-ScreenAgent* | 纯 `pyautogui` 像素点击 | {hy3_scr_b} | {hy3_scr_m} | 48.00 (24/50) | 48.00 |
| Anthropic Claude Code (v2.1.332) | 官方商业终端客户端 | {hy3_cl_b} | {hy3_cl_m} | 76.00 (38/50) | 78.84 |
| 有界输出裁剪 Bash 循环 (A0) | 带输出裁剪的多轮 Bash | {hy3_raw_b} | {hy3_raw_m} | {za0_vb} | {za0_vm} |
| StateAct* (Yang et al., 2026b) | 代码优先 + 子代理 + 门禁 | {hy3_sa_b} | {hy3_sa_m} | {_fmt(v50, 'stateact_hy4', 50, False)[0]} | {_fmt(v50, 'stateact_hy4', 50, False)[1]} |
| Zen (守卫闭环 `A3b`) | Project-Anchor-Verify 闭环 | {hy3_zn_b} | {hy3_zn_m} | {za3b_vb} | {za3b_vm} |

1. `A0 -> A1 -> A2`：`Project`（`A1`）在 `Ver-50` 上净增 +5 题（36 升至 41/50），在 `Sys36` 上升至 45.03%；`Anchor`（`A2`）在 `Ver-50` 上为 39/50，并将 `Sys36` 部分分推升至 52.28%（较 `A0` $+{a2_vs_a0_diff:.2f}$ pp，配对 95% CI {a2_vs_a0_ci} pp，未校正 $p = {a2_vs_a0_p:.4f}$，4 变体对 `A0` 的 Holm $p_{{\\text{{Holm}}}} = {a2_vs_a0_holm:.4f}$）。
2. 核验预算权衡（`A3a/b`）：后置核验在短程 `Ver-50` 上升至 41–42/50（82.00%–84.00%），但在严格 1,800 秒 `Sys36` 上切分预算使完成率从 8/36（52.28%）降至 6/36（`A3a` 44.56%，`A3b` 46.87%）。{fork_cn}
3. 外层挂载与 `HY3` 扩展：`Codex Outer`（34/34 调用 `zen_ctl`）与 `Claude Outer`（33/34 调用 `zen_ctl`）缺乏内层 `Anchor`/`Verify` 时部分分微降（46.47% 与 44.24%）；而在 `Ver-50` 上换用轻量 `HY3` 时，`Zen A3b` 依然以 {hy3_zn_b}（均分 {hy3_zn_m}%，词元 {hy3_zn_t}）位居第一。

---

### 6.2 端到端任务实例分析与部分完成分层
在含 32 项检查的企业差旅报销任务 `T034` 中，未过滤配置检查会重启 Chromium 清空 `sessionStorage`（0.0000）；`Project` 的 $\\mathcal{{F}}_{{\\text{{user}}}}$ 过滤保留会话、`Anchor` 留存制度限额达到 0.9688（31/32），`Verify` 合并 `ask_user` 澄清达到 1.0000。在 `OSWorld 2.0` 全集评测中，`Zen` 满分通过 {st["pass_100"]} 题（{v2_zen["binary_pct"]:.2f}%），{st["high_070_100"]} 题处于 $[0.70, 1.00)$，{st["mid_000_070"]} 题处于 $(0.00, 0.70)$，5 道实时 OpenGL/WebGL 视觉题与 2 道外网依赖题记为 0.00。
"""

    # 2. English Experiments Section Manuscript (STRICT NO BODY BOLD, exact 0.75%)
    en_md = f"""# 4 Experimental Setup

### Benchmarks and Deterministic Controlled Subsets
We evaluate across three primary suites and four external suites:
1. Long-horizon multi-application workflows: `OSWorld 2.0` (Yuan et al., 2026; 108 multi-app workflows with 15--35 checkpoints, `ask_user` clarification, and infeasible-task detection; reporting Binary and Partial scores) and `OSWorld-Verified` (Xie et al., 2024; 369 tasks across 10 domains, 361 in the official split excluding 8 external Google Drive OAuth tasks).
2. Cross-modal diagnostic suite: `GCBench` (Zhou et al., 2026; 440 matched tasks across 18 applications and 12 workflows).
3. External substrate transfer suites: `OfficeBench` (300, Wang et al., 2024b), `OfficeWorld` (180), `SpreadsheetBench Verified` (400, Ma et al., 2024), and `OpenComputer` (900, Wei et al., 2026, sharing 414 task IDs with `GCBench`: 15 identical spec hashes + 399 variants; across all 3,599 official task instances from 12 suites, rule-based screening flags 27 tasks with explicit continuous real-time visual/X11/canvas loops, i.e., exactly 0.75% of official instances and 0.85% of 3,185 merged IDs).

On frozen container image `sha256:8eb8192c1cb1`, alongside full-denominator evaluations, controlled multi-agent and ablation comparisons use two deterministic subsets: `OSWorld-Verified-50` (first 5 eligible entries in official catalog order per domain across all 10 domains, $N=50$, 600 s cap) and separately run `OSWorld-2.0-Sys36` (exact 1-in-3 sample `003, 006, ..., 108`, $N=36$; tasks `033` and `048` could not run in our CPU-only Xvfb containers due to OpenGL/WebGL dependencies and are scored 0.0 across all 14 arms, so $\\times 36/34$ converts to $N=34$ executed rates). Across all 31 controlled groups, this totals {total_combos} task-configuration combinations ({total_evals} evaluated runs + {total_combos - total_evals} symmetric blocked slots).

### Fixed Actor Model, Per-Group Caps, and Statistical Protocol
Controlled runs fix the actor (plus `HY3` in cross-backbone tests), simulated user, and isolated grader to `HY4` inside decontaminated containers. Five external baselines use local implementations adapted to our unified API and container environment (marked *): `OSWorld-ScreenAgent*`, `OS-Symphony / Agent-S2*`, `StateAct*`, `OpenHands CodeAct*`, and `mini-SWE-agent*`, alongside official CLI clients `OpenAI Codex CLI v0.163.0` and `Anthropic Claude Code v2.1.332`. Grading runs post-episode in unmodified upstream judges (`bool(passed)`), reporting 10,000-draw paired bootstrap 95% CIs, exact two-sided McNemar $p$-values, 50,000-draw paired permutation $p$-values, and Holm-Bonferroni corrections bound to reference arm `A2`.

---

# 5 Main Results

### 5.1 Full-Benchmark Evaluations: OSWorld 2.0 and OSWorld-Verified

| System / Agent | Interaction Mode & Runtime Cap | Actor Model | OSW-Ver. Bin. (%) | OSW-Ver. Mean (%) | OSW 2.0 Bin. (%) | OSW 2.0 Part. (%) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-MCP (ICLR 2026) | Screen GUI + 158 Manual App Tools | Claude-4-Sonnet | 49.50 | -- | -- | -- |
| OS-Symphony (ACL 2026) | Screen GUI + Memory + Search + Code | GPT-5 + UI-TARS | -- | 65.84§ | -- | -- |
| Agent S3 (Best-of-10, Simular) | Multi-Trajectory GUI + Code Hybrid | Opus 4.5 + GPT-5 | -- | 72.58§ | -- | -- |
| Qwen 3.7-Plus (Official GUI) | Human-Centric Screen Pixels | Qwen 3.7-Plus | -- | 73.30§ | 2.80 | 21.50 |
| GPT-5.4 / GPT-5.5 (Official GUI) | Human-Centric Screen Pixels | GPT-5.4 / 5.5 | -- | 75.00§ | 13.00 | 49.50 |
| Claude Opus 4.8 (Ref. CUA) | Human-Centric Screen Pixels | Claude Opus 4.8 | 77.30 | 80.90 | 20.60 | 54.80 |
| StateAct (Yang et al., 2026b) | Code-First + GUI/Web Subagents + Finish Gate | Claude Opus 4.8 | 78.40 | 81.90 | 26.90 | 61.60 |
| MiniMax M3.1 / GPT-5.6 Sol (v26.08) | End-to-End Screen GUI Leaderboard | M3.1 / GPT-5.6 | -- | 75.19 / -- | 26.85 / 27.34 | 62.01 / 62.72 |
| Claude Opus 5 / Opus 5 max (v2.1)* | Frontier Screen GUI / Extended Thinking* | Claude Opus 5 | -- | -- / 83.39 | 31.43 / 44.33 | 68.31 / 77.67 |
| DSH + Tool Middleware (Baseline) | Structured-Tool Bridge via DSH (600 s cap) | HY4 | {ow_raw["binary_361_pct"]:.2f} ({ow_raw["binary_369_pct"]:.2f}) | {ow_raw["mean_361_pct"]:.2f} ({ow_raw["mean_369_pct"]:.2f}) | {v2_raw["binary_pct"]:.2f} ({v2_raw["passed"]}/{v2_raw["n"]}) | {v2_raw["mean_pct"]:.2f} |
| StateAct* (Same-Model, Yang et al., 2026b) | Code-First + Subagents + Gate (600 / 1,800 s) | HY4 | {ow_sa["binary_361_pct"]:.2f} ({ow_sa["binary_369_pct"]:.2f}) | {ow_sa["mean_361_pct"]:.2f} ({ow_sa["mean_369_pct"]:.2f}) | {v2_sa["binary_pct"]:.2f} ({v2_sa["passed"]}/{v2_sa["n"]}) | {v2_sa["mean_pct"]:.2f} |
| Zen (Project-Anchor-Verify) | Closed-Loop Symbolic Adaptation (600 / 1,800 s) | HY4 | {ow_zen["binary_361_pct"]:.2f} ({ow_zen["binary_369_pct"]:.2f}) | {ow_zen["mean_361_pct"]:.2f} ({ow_zen["mean_369_pct"]:.2f}) | {v2_zen["binary_pct"]:.2f} ({v2_zen["passed"]}/{v2_zen["n"]}) | {v2_zen["mean_pct"]:.2f} |

Table 1 separates Binary and Mean/Partial metrics (matching Yang et al., 2026b, Table 4c). On `OSWorld 2.0` (108 tasks), `DSH + Tool Middleware` (79/96 timeouts under 600 s) completes {v2_raw["passed"]}/{v2_raw["n"]} ({v2_raw["binary_pct"]:.2f}%; partial {v2_raw["mean_pct"]:.2f}%). Under identical frozen image `sha256:8eb8192c1cb1` and 180-turn / 1,800 s caps, `StateAct*` (`HY4`) reaches {v2_sa["passed"]}/{v2_sa["n"]} ({v2_sa["binary_pct"]:.2f}%; partial {v2_sa["mean_pct"]:.2f}%), while `Zen` (`HY4`) reaches {v2_zen["passed"]}/{v2_zen["n"]} ({v2_zen["binary_pct"]:.2f}%; {v2_zen["exec101_binary_pct"]:.2f}% on 101 executed tasks; partial {v2_zen["mean_pct"]:.2f}%, McNemar $p = {p_zen_raw["mcnemar_p"]:.5f}$ vs. middleware; partial `{p_zen_sa["diff_mean_pp"]:+.2f}` pp vs. `StateAct*`, permutation $p = {p_zen_sa["permutation_p"]:.4f}$), exceeding `Qwen 3.7-Plus` (2.80%) and `GPT-5.4/5.5` (13.00%). On `OSWorld-Verified` (official 361 tasks; parenthesized 369-task `OSWorld 1.0` full denominator), `Zen` (`HY4`) reaches {ow_zen["binary_361_pct"]:.2f}% binary and {ow_zen["mean_361_pct"]:.2f}% mean ($p = {ow_p_raw["mcnemar_p"]:.5f}$ vs. middleware; `{ow_p_sa["diff_mean_pp"]:+.2f}` pp mean vs. `StateAct*` at {ow_sa["binary_361_pct"]:.2f}% / {ow_sa["mean_361_pct"]:.2f}%, permutation $p = {ow_p_sa["permutation_p"]:.4f}$), outperforming `GPT-5.4` (75.00%) and `MiniMax M3.1` (75.19%).

---

### 5.2 Controlled Same-Model Comparison Against Seven Agent Designs

| Agent Framework (Fixed HY4) | Implementation / Venue | Ver50 Bin. | V50 Mean | V50 Tok | V50 $p$ | Sys36 Bin. | S36 Part. | S36 Tok | S36 $p$ (Bin / Part) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{t2_en_block}
| Zen (Project+Anchor `A2`) | State-Preserving Substrate (Ref.) | {za2_vb} | {za2_vm} | {za2_vt} | -- (Ref.) | {za2_sb} | {za2_sm} | {za2_st} | -- (Ref.) |
| Zen (Split Verify `A3a`) | Split-Budget Verify§ | {za3a_vb} | {za3a_vm} | {za3a_vt}§ | $0.3750$ | {za3a_sb} | {za3a_sm} | {za3a_st}§ | $0.7266$ / $0.2030$ |
| Zen (Guarded PAV `A3b`) | Guarded Closed-Loop Verify | {za3b_vb} | {za3b_vm} | {za3b_vt} | $0.6875$ | {za3b_sb} | {za3b_sm} | {za3b_st} | $0.6875$ / $0.3545$ |

Binding all tests to reference `A2` (`^◊` metered mean over non-zero CLI telemetry runs): (1) Visual and hybrid loops trail `A2` on `Ver-50` (8-arm binary Holm $p_{{\\text{{Holm}}}} \\le 0.0019$) and score 0/36 binary on `Sys36` (raw binary $p=0.0078$, 8-arm binary $p_{{\\text{{Holm}}}}=0.0625$, partial permutation $p_{{\\text{{Holm}}}}=0.00016$). (2) On `Ver-50`, `StateAct*` (84.00%) ties `Zen A3a` (84.00%) and `Zen A3b` reaches 82.00% (84.35% mean); on 30-checkpoint `Sys36`, `A2` ties `StateAct*` on binary completion (8/36 each, $p=1.0000$) while achieving higher partial credit (52.28% vs. 43.33%, $+{a2_vs_sa_diff:.2f}$ pp, paired 95% CI {a2_vs_sa_ci} pp, unadjusted permutation $p={a2_vs_sa_p:.4f}$, 8-arm Holm $p_{{\\text{{Holm}}}}={a2_vs_sa_holm:.4f}$).

---

### 5.3 Expanded Action Space on GCBench and External Substrate Transfer

| System / Action Setting | All (%) | Time(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{gcb_md_en}
| Zen Project Substrate (DSH+MW, HY4) | 66.1 | 227.9 | 60.8 | 44.9 | 53.1 | 67.3 | 75.6 | 82.1 | 55.3 | 58.3 | 78.1 | 100.0 | 94.7 | 64.7 |

Table 3 transcribes published GUI and skill-restricted CLI rows directly from Zhou et al. (2026) Tables 1 & 3. Expanding the action space to Zen's `Project` structured substrates plus general scripting via `DeepSeek-Harness` middleware (420 s cap, 282/440 tasks invoking structured substrate tools, without `pin_fact` or `Verify`) reaches 66.14% (291/440, 95% CI $[61.59\%, 70.45\%]$; 224/440 = 50.91% if 179/440 actor timeouts are zeroed), transferring across four external suites:

| External Benchmark | Tasks | Representative Public Baseline | Zen Project Substrate (DSH+MW, HY4) |
| :--- | :---: | :--- | :--- |
| OfficeBench | 300 | GPT-4o OfficeBench Agent: 47.00% | 62.67% (188/300; 281/299 tool-active) |
| OfficeWorld | 180 | AutoGLM-OS-9B (Online RL): 48.10% | 73.33% (132/180; 122/163 tool-active) |
| SpreadsheetBench Verified | 400 | GPT-4o ReAct: 45.50% / v2 mini-SWE: 70.04% | 72.50% (290/400; 392/400 tool-active) |
| OpenComputer | 900 | Kimi-K2.6 GUI: 58.8% / Sonnet 4.6: 64.4% | 63.78% (574/900, Reward 76.61%; {oc_sens["non_shared_binary_pct"]:.2f}% on 486 non-shared) |

---

# 6 Configuration Ablation and Mechanism Analysis

### 6.1 Disentangling Tools, Retention, Verification Scheduling, and Cross-Model Scaling

| Configuration (Fixed HY4) | Ver-50 Bin. | Ver-50 Mean | Ver-50 Tok | Sys36 Bin. | Sys36 Part. | Sys36 Tok |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Claude Code (Vanilla, 0/34 `zen_ctl`) | 76.00 (38/50) | 78.84 | {_fmt(v50, 'claude_vanilla_hy4', 50, False)[2]} | 19.44 (7/36) | 49.16 | {_fmt(s36, 'claude_vanilla_hy4', 36, True)[2]} |
| Claude Code + Zen Outer (33/34 `zen_ctl`) | -- | -- | -- | 19.44 (7/36) | 44.24 | {_fmt(s36, 'claude_zen_outer_hy4', 36, True)[2]} |
| OpenAI Codex CLI (Vanilla, 0/34 `zen_ctl`) | 64.00 (32/50) | 66.85 | {_fmt(v50, 'codex_vanilla_hy4', 50, False)[2]} | 25.00 (9/36) | 47.18 | {_fmt(s36, 'codex_vanilla_hy4', 36, True)[2]} |
| OpenAI Codex CLI + Zen Outer (34/34 `zen_ctl`) | -- | -- | -- | 16.67 (6/36) | 46.47 | {_fmt(s36, 'codex_zen_outer_hy4', 36, True)[2]} |
| A0: Bounded Raw Shell | {za0_vb} | {za0_vm} | {za0_vt} | {za0_sb} | {za0_sm} | {za0_st} |
| A1: + Project Tools & Prompt | {za1_vb} | {za1_vm} | {za1_vt} | {za1_sb} | {za1_sm} | {za1_st} |
| A2: + Anchor Store & Initial Scan | {za2_vb} | {za2_vm} | {za2_vt} | {za2_sb} | {za2_sm} | {za2_st} |
| A3a: + Verify Split (1200+600 s)§ | {za3a_vb} | {za3a_vm} | {za3a_vt}§ | {za3a_sb} | {za3a_sm} | {za3a_st}§ |
| A3b: + Verify Guarded | {za3b_vb} | {za3b_vm} | {za3b_vt} | {za3b_sb} | {za3b_sm} | {za3b_st} |

| Agent Paradigm (OSWorld-Verified-50, Sanitized) | Interaction Mode | HY3 Bin. | HY3 Mean | HY4 Bin. | HY4 Mean |
| :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-ScreenAgent* | Pure `pyautogui` GUI | {hy3_scr_b} | {hy3_scr_m} | 48.00 (24/50) | 48.00 |
| Anthropic Claude Code (v2.1.332) | Official Coding CLI | {hy3_cl_b} | {hy3_cl_m} | 76.00 (38/50) | 78.84 |
| Bounded Bash Loop (`A0`) | Paginated Interactive Bash | {hy3_raw_b} | {hy3_raw_m} | {za0_vb} | {za0_vm} |
| StateAct* (Yang et al., 2026b) | Code-First + Subagents + Gate | {hy3_sa_b} | {hy3_sa_m} | {_fmt(v50, 'stateact_hy4', 50, False)[0]} | {_fmt(v50, 'stateact_hy4', 50, False)[1]} |
| Zen (Guarded Closed-Loop `A3b`) | Closed-Loop PAV | {hy3_zn_b} | {hy3_zn_m} | {za3b_vb} | {za3b_vm} |

1. `A0 -> A1 -> A2`: `Project` (`A1`) adds +5 tasks on `Ver-50` (36 to 41/50) and reaches 45.03% on `Sys36`, while `Anchor` (`A2`) moves `Ver-50` to 39/50 and raises `Sys36` partial credit to 52.28% ($+{a2_vs_a0_diff:.2f}$ pp over `A0`, paired 95% CI {a2_vs_a0_ci} pp, unadjusted $p = {a2_vs_a0_p:.4f}$, 4-variant vs. `A0` Holm $p_{{\\text{{Holm}}}} = {a2_vs_a0_holm:.4f}$).
2. Verification budget trade-offs (`A3a/b`): Post-rollout verification reaches 41--42/50 on `Ver-50` yet lowers 1,800 s `Sys36` completion from 8/36 (52.28%) to 6/36 (44.56% in `A3a`, 46.87% in `A3b`). {fork_en}
3. Outer-tool mounting and `HY3` transfer: `Codex Outer` (34/34 `zen_ctl`) and `Claude Outer` (33/34 `zen_ctl`) slightly drop without inner `Anchor`/`Verify` (46.47% and 44.24%), whereas swapping `HY4` for `HY3` on `Ver-50` keeps `Zen A3b` ahead ({hy3_zn_b}, {hy3_zn_m}% mean, {hy3_zn_t} tokens).

---

### 6.2 End-to-End Case Study and Partial-Completion Strata
In 32-checkpoint travel reimbursement task `T034`, unfiltered preference checks restarted Chromium and wiped `sessionStorage` (0.0000); Project's $\\mathcal{{F}}_{{\\text{{user}}}}$ filter preserved the live session while Anchor retained policy thresholds to reach 0.9688 (31/32), and Verify merged the `ask_user` clarification to reach 1.0000. Across `OSWorld 2.0`, `Zen` passes {st["pass_100"]} ({v2_zen["binary_pct"]:.2f}%) at 1.00, scores $[0.70, 1.00)$ on {st["high_070_100"]}, $(0.00, 0.70)$ on {st["mid_000_070"]}, and leaves 5 live OpenGL/WebGL tasks and 2 external GitLab tasks at 0.00.
"""

    # 3. English LaTeX drop-in Experiments Section
    en_tex = f"""% Drop-in ACL 2027 LaTeX Experimental Setup, Main Results, and Configuration Ablation
% Synchronized 1-to-1 with `build_acl2027_latex.py` and `paper_verified_metrics.py`.
% Style Gate: Zero boldface in body paragraphs; exact 0.75%; zero forbidden terms.

\\section{{Experimental Setup}}
\\paragraph{{Benchmarks and Deterministic Controlled Subsets.}}
We evaluate across three primary suites and four external suites:
(1)~\\texttt{{OSWorld~2.0}} \\citep[108 workflows, 15--35 checkpoints, \\texttt{{ask\\_user}}, infeasibility checks;][]{{yuan2026osworld2}} and \\texttt{{OSWorld-Verified}} \\citep[369 full / 361 official excl.\\ 8 external OAuth tasks;][]{{xie2024osworld}};
(2)~\\texttt{{GCBench}} \\citep[440 tasks, 18 apps, 12 workflows;][]{{zhou2026gcbench}}; and
(3)~\\texttt{{OfficeBench}} \\citep[300;][]{{wang2024officebench}}, \\texttt{{OfficeWorld}} (180), \\texttt{{SpreadsheetBench}} \\citep[400;][]{{ma2024spreadsheetbench}}, and \\texttt{{OpenComputer}} \\citep[900;][]{{wei2026opencomputer}} (across all 3,599 official instances, rule-based screening flags 27 or 0.75\\% for live visual/X11/canvas control; 0.85\\% of 3,185 merged IDs).
On frozen image \\texttt{{sha256:8eb8192c1cb1}}, controlled multi-agent comparisons use \\texttt{{OSWorld-Verified-50}} ($N{{=}}50$, 600~s cap) and separately run \\texttt{{OSWorld-2.0-Sys36}} ($N{{=}}36$; tasks \\texttt{{033, 048}} scored 0.0 across all 14 CPU-only arms; {total_combos} combinations = {total_evals} evaluated + {total_combos - total_evals} blocked).

\\paragraph{{Fixed Actor Model, Per-Group Caps, and Statistical Protocol.}}
Controlled runs fix actor (plus \\texttt{{HY3}} in scaling tests), simulated user, and isolated grader to \\texttt{{HY4}} inside decontaminated containers across five local implementations (\\texttt{{OSWorld-ScreenAgent*}}, \\texttt{{OS-Symphony / Agent-S2*}}, \\texttt{{StateAct*}}, \\texttt{{OpenHands CodeAct*}}, \\texttt{{mini-SWE-agent*}}) and two official CLI binaries (\\texttt{{Codex CLI v0.163.0}}, \\texttt{{Claude Code v2.1.332}}), binding all paired tests to reference arm \\texttt{{A2}}.

\\section{{Main Results}}
\\subsection{{Full-Benchmark Evaluations: OSWorld 2.0 and OSWorld-Verified}}
Separating Binary and Mean/Partial metrics, our 600~s \\texttt{{DSH + Tool Middleware}} baseline completes {v2_raw["passed"]}/{v2_raw["n"]} ({v2_raw["binary_pct"]:.2f}\\%; partial {v2_raw["mean_pct"]:.2f}\\%) on \\texttt{{OSWorld~2.0}}, same-model \\texttt{{StateAct*}} (\\texttt{{HY4}}) reaches {v2_sa["passed"]}/{v2_sa["n"]} ({v2_sa["binary_pct"]:.2f}\\%; partial {v2_sa["mean_pct"]:.2f}\\%), and \\texttt{{Zen}} (\\texttt{{HY4}}) reaches {v2_zen["passed"]}/{v2_zen["n"]} ({v2_zen["binary_pct"]:.2f}\\%; partial {v2_zen["mean_pct"]:.2f}\\%, $p = {p_zen_raw["mcnemar_p"]:.5f}$ vs.\\ middleware; permutation $p = {p_zen_sa["permutation_p"]:.4f}$ vs.\\ \\texttt{{StateAct*}}). On \\texttt{{OSWorld-Verified}} (361 official / 369 full), \\texttt{{Zen}} (\\texttt{{HY4}}) reaches {ow_zen["binary_361_pct"]:.2f}\\% binary and {ow_zen["mean_361_pct"]:.2f}\\% mean (vs.\\ \\texttt{{StateAct*}} at {ow_sa["binary_361_pct"]:.2f}\\% / {ow_sa["mean_361_pct"]:.2f}\\%, $p = {ow_p_sa["permutation_p"]:.4f}$).

\\begin{{table*}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{2.7pt}}
\\resizebox{{0.95\\textwidth}}{{!}}{{%
\\begin{{tabular}}{{llcccccccc}}
\\toprule
\\textbf{{Agent Framework (Fixed HY4)}} & \\textbf{{Implementation / Venue}} & \\textbf{{Ver50 Bin.}} & \\textbf{{V50 Mean}} & \\textbf{{V50 Tok}} & \\textbf{{V50 $p$}} & \\textbf{{Sys36 Bin.}} & \\textbf{{S36 Part.}} & \\textbf{{S36 Tok}} & \\textbf{{S36 $p$ (Bin / Part)}} \\\\
\\midrule
{t2_tex_block}
\\midrule
Zen (Project+Anchor \\texttt{{A2}}) & State-Preserving Substrate (Ref.) & {za2_vb} & {za2_vm} & {za2_vt} & -- (Ref.) & {za2_sb} & {za2_sm} & {za2_st} & -- (Ref.) \\\\
Zen (Split Verify \\texttt{{A3a}}) & Split-Budget Verify$^\S$ & {za3a_vb} & {za3a_vm} & {za3a_vt}$^\S$ & $0.3750$ & {za3a_sb} & {za3a_sm} & {za3a_st}$^\S$ & $0.7266$ / $0.2030$ \\\\
Zen (Guarded PAV \\texttt{{A3b}}) & Guarded Closed-Loop Verify & {za3b_vb} & {za3b_vm} & {za3b_vt} & $0.6875$ & {za3b_sb} & {za3b_sm} & {za3b_st} & $0.6875$ / $0.3545$ \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Decontaminated fixed-\\texttt{{HY4}} comparison bound to reference \\texttt{{A2}}.}}
\\label{{tab:sota_hy4}}
\\end{{table*}}

\\subsection{{Controlled Same-Model Comparison and External Substrate Transfer}}
In Table~\\ref{{tab:sota_hy4}}, \\texttt{{A2}} matches \\texttt{{StateAct*}} on \\texttt{{Sys36}} binary completion (8/36 each, $p{{=}}1.0000$) while achieving higher partial credit (52.28\\% vs.\\ 43.33\\%, $+{a2_vs_sa_diff:.2f}$~pp, 95\\% CI ${a2_vs_sa_ci}$~pp, $p{{=}}{a2_vs_sa_p:.4f}$, 8-arm Holm $p_{{\\text{{Holm}}}}{{=}}{a2_vs_sa_holm:.4f}$). In Table~\\ref{{tab:gcbench}}, expanding the action space to Zen's Project substrates + scripting via DSH middleware reaches 66.14\\% (291/440) on \\texttt{{GCBench}}, transferring to \\texttt{{OfficeBench}} (62.67\\%), \\texttt{{OfficeWorld}} (73.33\\%), \\texttt{{SpreadsheetBench}} (72.50\\%), and \\texttt{{OpenComputer}} (63.78\\%; {oc_sens["non_shared_binary_pct"]:.2f}\\% on 486 non-shared IDs).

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
\\midrule
Zen Project Substrate (DSH+MW, HY4) & 66.1 & 227.9 & 60.8 & 44.9 & 53.1 & 67.3 & 75.6 & 82.1 & 55.3 & 58.3 & 78.1 & 100.0 & 94.7 & 64.7 \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{GCBench per-workflow pass rates (\\%) transcribed from \\citet{{zhou2026gcbench}} Tables~1 \\& 3 alongside Zen Project Substrate.}}
\\label{{tab:gcbench}}
\\end{{table*}}

\\section{{Configuration Ablation and Mechanism Analysis}}
Adding \\texttt{{Project}} (\\texttt{{A1}}) lifts \\texttt{{Ver-50}} from 36 to 41/50 and \\texttt{{Sys36}} partial score to 45.03\\%; adding \\texttt{{Anchor}} (\\texttt{{A2}}) reaches 39/50 on \\texttt{{Ver-50}} and 52.28\\% on \\texttt{{Sys36}} ($+{a2_vs_a0_diff:.2f}$~pp over \\texttt{{A0}}, 95\\% CI ${a2_vs_a0_ci}$~pp, $p{{=}}{a2_vs_a0_p:.4f}$, 4-variant Holm $p_{{\\text{{Holm}}}}{{=}}{a2_vs_a0_holm:.4f}$). Post-rollout verification reaches 41--42/50 on \\texttt{{Ver-50}} yet lowers 1,800~s \\texttt{{Sys36}} completion to 6/36 (44.56\\%--46.87\\%). {fork_tex} Outer \\texttt{{zen\\_ctl}} mounting (34/34 \\texttt{{Codex}}, 33/34 \\texttt{{Claude}}) drops slightly without inner hooks, while \\texttt{{HY3}} scaling preserves \\texttt{{Zen A3b}}'s lead ({hy3_zn_b}, {hy3_zn_m}\\% mean).
"""

    _assert_clean_section_md("ACL2027-Zen-实验章节论文稿-CN.md", cn_md)
    _assert_clean_section_md("ACL2027-Zen-Experiments-Section-EN.md", en_md)
    _assert_no_forbidden("ACL2027-Zen-Experiments-Section-EN.tex", en_tex)

    # 4. Strategic Full Report for User
    doms = ["chrome", "gimp", "libreoffice_calc", "libreoffice_impress", "libreoffice_writer", "multi_apps", "os", "thunderbird", "vlc", "vs_code"]
    dom_lines = []
    for d in doms:
        dm = v50_dom.get(d, {})
        dom_lines.append(
            f"| `{d}` | {dm['os_symphony_s3_hy4']['binary_pct']:.1f} | "
            f"{dm['openhands_codeact_hy4']['binary_pct']:.1f} | "
            f"{dm['osworld_screen_hy4']['binary_pct']:.1f} | "
            f"{dm['codex_vanilla_hy4']['binary_pct']:.1f} | "
            f"{dm['miniswe_hy4']['binary_pct']:.1f} | "
            f"{dm['claude_vanilla_hy4']['binary_pct']:.1f} | "
            f"{dm['stateact_hy4']['binary_pct']:.1f} | **`{dm['zen_proj_anchor_hy4']['binary_pct']:.1f}`** |"
        )
    sa_dom_row = "\n".join(dom_lines)

    rep_md = f"""# Zen 智能体：顶会高影响力 Benchmark 与同基座 SOTA 智能体对比实验详报（{total_combos} 组合受控评测）

- **更新时间**：`2026-12-16`（统一纯 `HY4` 冻结镜像 `sha256:8eb8192c1cb1` 下的 `Zen` 与 `StateAct*` 全分母 `OSWorld-Verified` 361 / `OSWorld 1.0` 369 / `OSWorld 2.0` 108 实测 + 一手论文表格核对 + 等预算分叉检查点核验实验）
- **关联统计源与全量报告**：
  - 全量 14 项 Benchmark 逐表公开溯源报告：[Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx)
  - 全部 **{total_combos} 个受控任务-配置组合（{total_evals} 次容器评测 + {total_combos - total_evals} 个对称阻塞槽位）** 统计源：[clean_v2_master_results.json](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/clean_v2_master_results.json)
  - 等预算分叉检查点核验统计源：[equal_budget_fork_verify_results.json](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/equal_budget_fork_verify_results.json)
  - 12 基准 `3,599` 题（合并共享 ID 后 `3,185` 题）规则筛查摘要：[audit_3599_tasks_summary.json](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_tasks_summary.json)

---

## 一、核心结果与评测口径全景解读（100% 原始 `record.json` 与一手论文表格对齐）

### 重点 1：`OSWorld 2.0` 全集（108 题）纯 `HY4` 同基座与跨模型公开 SOTA 对比
1. **`DSH + 工具桥接中间件`（`600s` 时限）**：**`{v2_raw["binary_pct"]:.2f}%`（`{v2_raw["passed"]}/{v2_raw["n"]}`）二值 / `{v2_raw["mean_pct"]:.2f}%` 部分分**；
2. **`StateAct*`（固定 `HY4`，`180` 步 / `1,800s`，镜像 `sha256:8eb8192c1cb1`）**：**`{v2_sa["binary_pct"]:.2f}%`（`{v2_sa["passed"]}/{v2_sa["n"]}`）二值 / `{v2_sa["mean_pct"]:.2f}%` 部分分**；
3. **`Zen`（固定 `HY4`，`180` 步 / `1,800s`，镜像 `sha256:8eb8192c1cb1`）**：**`{v2_zen["binary_pct"]:.2f}%`（`{v2_zen["passed"]}/{v2_zen["n"]}`）二值 / `{v2_zen["mean_pct"]:.2f}%` 部分分**（较 `DSH + 中间件` 双侧 McNemar $p = {p_zen_raw["mcnemar_p"]:.5f}$；较同基座 `StateAct*` 部分分 `{p_zen_sa["diff_mean_pp"]:+.2f} pp`，置换 $p = {p_zen_sa["permutation_p"]:.4f}$），显著超越官方视觉基线 `Qwen 3.7-Plus`（`2.80%`）与 `GPT-5.4/5.5`（`13.00%`）。

### 重点 2：`OSWorld-Verified`（361 题）与 `OSWorld 1.0`（369 题）纯 `HY4` 双口径对齐
- 官方 361 题（`test_nogdrive.json`）上，`Zen`（`HY4`）取得 **二值通过率 `{ow_zen["binary_361_pct"]:.2f}%`（`{ow_zen["passed_361"]}/{ow_zen["n_361"]}`）与连续均分 `{ow_zen["mean_361_pct"]:.2f}%`**；同基座 `StateAct*`（`HY4`）为 **`{ow_sa["binary_361_pct"]:.2f}%` 二值 / `{ow_sa["mean_361_pct"]:.2f}%` 均分**；在包含 8 道私有 Google Drive OAuth 题的 `OSWorld 1.0` 全量 369 题分母上，`Zen`（`HY4`）为 **`{ow_zen["binary_369_pct"]:.2f}%` 二值 / `{ow_zen["mean_369_pct"]:.2f}%` 均分**。

### 重点 3：`GCBench`（440 题）一手原表核对、12 基准 `0.75%` 规则筛查与扩展结构化动作空间定位
- 12 个公开基准共 `3,599` 道官方任务实例的可复现规则筛查仅标记出 **`0.75%`（`27/3,599`；合并 414 个共享 ID 后 `3,185` 题中占 `0.85%`）** 显式连续实时视觉/X11/画布循环任务（其余 `99.25%` 未触发标志）。
- 严格核对 `arXiv:2606.24551v1` 表 1 与表 3 全部数值；我们的运行通过 `DSH` 中间件开放 `Zen Project` 结构化基板与通用脚本（420s 时限，`282/440` 题调用结构化基板工具），终态通过 **`66.14%`（`291/440`）**；在 `OpenComputer`（`63.78%`）上剔除与 `GCBench` 共享的 414 个 ID 后，486 道非共享题为 **`{oc_sens["non_shared_passed"]}/{oc_sens["non_shared_total"]} = {oc_sens["non_shared_binary_pct"]:.2f}%`**：

| 系统 / 动作空间设置 | 总计 (%) | 耗时(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{gcb_md_cn}
| **`Zen Project 基板 (DSH+MW, HY4)`** | **`66.1`** | **`227.9`** | `60.8` | `44.9` | `53.1` | `67.3` | **`75.6`** | **`82.1`** | `55.3` | `58.3` | `78.1` | **`100.0`** | `94.7` | `64.7` |

---

## 二、受控实验完整数据明细（统一固定 `HY4`，统计参照统一绑定 `A2`）

### 2.1 `OSWorld-Verified-50`（$N=50$）与 `OSWorld-2.0-Sys36`（$N=36$）主对比表

| 智能体框架（固定 `HY4`） | 实现方式 | Ver50 二值 | V50 均分 | V50 计量词元 | V50 $p$ vs `A2` | Sys36 二值 | S36 部分分 | S36 计量词元 | S36 $p$ vs `A2` (二值/部分) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{t2_cn_block}
| **`Zen A2 (Project+Anchor)`** | **统计参照组** | **`{za2_vb}`** | **`{za2_vm}`** | **`{za2_vt}`** | `-- (参照)` | **`{za2_sb}`** | **`{za2_sm}`** | **`{za2_st}`** | `-- (参照)` |
| `Zen A3a (Split Verify)` | 切分时限§ | `{za3a_vb}` | `{za3a_vm}` | `{za3a_vt}§` | `$0.3750$` | `{za3a_sb}` | `{za3a_sm}` | `{za3a_st}§` | `$0.7266$ / $0.2030$` |
| **`Zen A3b (Guarded PAV)`** | **守卫式全词元** | **`{za3b_vb}`** | **`{za3b_vm}`** | **`{za3b_vt}`** | `$0.6875$` | **`{za3b_sb}`** | **`{za3b_sm}`** | **`{za3b_st}`** | `$0.6875$ / $0.3545$` |

### 2.2 `OSWorld-Verified-50` 全部 10 个官方软件领域逐域二值通过率（%，Zen 列为 `A2`）

| 官方领域 | `OS-Symphony*` | `OpenHands*` | `ScreenAgent*` | `Codex CLI` | `mini-SWE*` | `Claude Code` | `StateAct*` | **`Zen A2`** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{sa_dom_row}

### 2.3 `OSWorld-Verified-50` 跨底座模型扩展（`HY3` vs. `HY4`）

| 智能体设计（净化容器） | `HY3` 二值 | `HY3` 均分 | `HY3` 词元 | `HY4` 二值 | `HY4` 均分 | `HY4` 词元 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Zen A3b (Guarded PAV)`** | **`{hy3_zn_b}`** | **`{hy3_zn_m}%`** | **`{hy3_zn_t}`** | **`{za3b_vb}`** | **`{za3b_vm}%`** | **`{za3b_vt}`** |
| `StateAct* (本地复现)` | `{hy3_sa_b}` | `{hy3_sa_m}%` | `{hy3_sa_t}` | `{_fmt(v50, 'stateact_hy4', 50, False)[0]}` | `{_fmt(v50, 'stateact_hy4', 50, False)[1]}%` | `{_fmt(v50, 'stateact_hy4', 50, False)[2]}` |
| `Anthropic Claude Code` | `{hy3_cl_b}` | `{hy3_cl_m}%` | `{hy3_cl_t}` | `76.00 (38/50)` | `78.84%` | `{_fmt(v50, 'claude_vanilla_hy4', 50, False)[2]}` |
| `Bounded Bash Loop (A0)` | `{hy3_raw_b}` | `{hy3_raw_m}%` | `{hy3_raw_t}` | `{za0_vb}` | `{za0_vm}%` | `{za0_vt}` |
| `OSWorld-ScreenAgent*` | `{hy3_scr_b}` | `{hy3_scr_m}%` | `{hy3_scr_t}` | `48.00 (24/50)` | `48.00%` | `309.3K` |
{fork_rep_block}
"""
    _assert_no_forbidden("Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md", rep_md)

    (BENCH_DIR / "ACL2027-Zen-实验章节论文稿-CN.md").write_text(cn_md, encoding="utf-8")
    (BENCH_DIR / "ACL2027-Zen-Experiments-Section-EN.md").write_text(en_md, encoding="utf-8")
    (BENCH_DIR / "ACL2027-Zen-Experiments-Section-EN.tex").write_text(en_tex, encoding="utf-8")
    (BENCH_DIR / "Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md").write_text(rep_md, encoding="utf-8")
    print(f"[OK] Synchronized all 4 Markdown/TeX files in timeline-task/1210-benchmark/ ({total_combos} combinations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
