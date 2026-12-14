# Zen 智能体：外部审稿审计（`1213-gpt-review`）逐项取证核验、单轮归档口径对齐与 1390 回合受控评测详报

- **更新时间**：`2026-12-14`（100% 单轮可溯源归档口径 + 108 题纯 `HY4` `K=2` 归档 + 双套件完整消融 + Holm-Bonferroni 校正同步版）
- **关联上下文与机器统计源**：
  - 会议讨论记录：[1209AgentMeeting.txt](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/1209AgentMeeting.txt)
  - 外部审稿审计输入：[REVIEW.md](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1213-gpt-review/REVIEW.md)
  - 全部 **1390 个真实容器受控回合** 统计总表：[clean_v2_master_results.json](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/clean_v2_master_results.json)
  - 12 基准 `3,599` 题（去重 `3,185` 模板）可复现核查摘要：[audit_3599_tasks_summary.json](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_tasks_summary.json)
  - ACL 2027 正式投稿包（`conference-submission/`）：
    - 英文双栏正式版 / 双盲审稿版 PDF（**正文严格 8.0 页收束于 Page 8，0 处 Overfull**）：[ACL2027-Zen-Adapting-Human-Centric-Environments-EN.pdf](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.pdf) / [ACL2027-Zen-Adapting-Human-Centric-Environments-EN-Review.pdf](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-Adapting-Human-Centric-Environments-EN-Review.pdf)
    - 英文 Word 稿：[ACL2027-Zen-Adapting-Human-Centric-Environments-EN.docx](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.docx)
    - 中文 Word 稿与 PDF：[ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.docx](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.docx) / [ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.pdf](file:///apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.pdf)

---

## 一、决定论文成败的四大核心结果与重点 Baseline 解读（100% 单轮落盘归档可复核）

### 重点 1：`OSWorld 2.0` 全集（108 题）严格单轮纯 `HY4` 归档：未适配基线 `6.48%` $	o$ 单容器 `Zen K=1` `20.37%` $	o$ 双轨 `Zen K=2` `22.22%`，超越 `GPT-5.4 / 5.5` 与 `Claude Opus 4.8` 原生视觉基线
- **严格单轮归档对齐**：我们彻底剔除了历史开发阶段跨多波次取最大值的汇总表（旧 `34/108`），100% 基于单轮完整 `record.json` 归档汇报：
  1. 同模型未适配 `DeepSeek-Harness`（`benchmarks/runs/full-dsh-hy4-20261203/osworld_v2`，纯 `HY4`）：**`6.48%`（`7/108`）二值 / `9.26%` 部分分**；
  2. 单容器 `Zen (K=1, Project+Anchor)`（`benchmarks/runs/osworld-opt-hy4-frozen-final/osworld_v2`，100% 纯 `HY4`）：**`20.37%`（`22/108`）二值 / `44.88%` 部分分**（较未适配基线提升 **3 倍以上**，`+13.89 pp`，双侧精确配对 McNemar $p = 0.00006$）；
  3. 完整双轨闭环 `Zen (K=2)`（`DeepseekHarnessZen/runs/zen-osworld-v2-k2-hy4-clean/osworld_v2`，108 题 100% 纯 `HY4` 单轮归档，含 Judge 前落盘 `selection.json` 与全轨迹+核验器完整词元统计）：**`22.22%`（`24/108`）二值 / `47.23%` 部分分**（较未适配基线 **`+15.74 pp`**，双侧精确 McNemar $p = 0.000015$），超越 `GPT-5.4 / 5.5`（`13.00%`）与 `OSWorld 2.0` 原论文最高屏幕视觉基线 **`Claude Opus 4.8`（`20.60%`，`+1.62 pp`）**。
- 在零挑题 1-in-3 等距抽样集 `OSWorld-2.0-Sys36`（36 题，固定 `HY4`）上：视觉混合框架（`ScreenAgent`、`OS-Symphony`）二值全通跌至 `0.00%`（Holm 校正后 $p_{	ext{Holm}} \le 0.039$）；`OpenHands` 单题膨胀至 `12.39M` Token（`0.00%`）；`StateAct + HY4` 子目标部分分仅 `43.33%`（二值 `22.22 (8/36)`）；而 `Zen` 在单容器 `A2`（`22.22 (8/36)` 二值 / **`52.28%` 部分分**）与双轨 $K=2$（**`27.78 (10/36)` / `53.16%`**）上均位列第一。

### 重点 2：`OSWorld-Verified` 全集（精确总分 `276.84`）达 `76.69%`（官方 361 题），超越 ACL 2026 `OS-Symphony`（`+10.85 pp`）与 ICLR 2026 `OSWorld-MCP`（`+27.19 pp`）
- 单轮 369 题完整归档（`benchmarks/runs/osworld-opt-hy4-frozen-final/osworld`）10 大官方软件领域得分之和精确为 **`276.84`**（官方 361 题 **`76.69%`** / 全量 369 题 **`75.03%`**，较未适配 `DeepSeek-Harness` 的 `38.69%` 翻倍；透明披露多日运行中 69 题网关备用路由）。在同基座 `OSWorld-Verified-50`（$K=1$）上，`Zen` 达 **`78.00 (39/50)`**（守卫核验组 `82.00 (41/50)`），词元消耗比 `StateAct`、`Claude Code`、`Codex`、`OpenHands` 低 17%–71%。

### 重点 3：`GCBench`（440 题）与四大外部基准单容器 `Zen (K=1, Project+Anchor)` 零修改泛化
- 轨迹级 `os_syscall_calls` / `mcp_agentos_calls` 审计证实：五套外部基准全部运行同一单容器保状态 `Project+Anchor` 运行时（零多候选核验开销）。盲测无补丁 `Zen` 在 `GCBench` 达 **`66.14%`（`291/440`）**，耗时减半（`227.9s` vs. `455.8s`），同时反超最强静态技能 `Codex GPT-5.5`（`48.2%`）与最强屏幕视觉 `GPT-5.4`（`59.1%`），并在六类有状态任务上超过人工评分器补丁上界（`69.3%*`）；在 `OfficeBench`（`62.67%`）、`OfficeWorld`（`73.33%`）、`SpreadsheetBench Verified`（`72.50%`）与 `OpenComputer`（`63.78%` / Reward `76.61%`）上同样大幅领先公开基线。

### 重点 4：双套件完整消融（`Ver-50` + `Sys36`）、跨底座模型扩展（`HY3` vs. `HY4`）与闭源外层挂载边界
- 本轮补齐了 `OSWorld-Verified-50` 上的 `A1 (Project Only)`（`82.00 (41/50)`）与 `A2 (Project+Anchor)`（`78.00 (39/50)`），与 `Sys36` 形成完整双套件对照：短程单软件任务主要由 `Project` 驱动（`72.00 (36/50)` $	o$ `82.00 (41/50)`），百步多软件任务主要由 `Anchor`（部分分 `45.03%` $	o$ `52.28%`）与双轨 `Verify`（二值 `22.22 (8/36)` $	o$ `27.78 (10/36)`）驱动；同时修正了 `Sys36 A3a` 的严格布尔通过率统计（`16.67 (6/36)`，`tid=054` 得分 `0.9992` `passed=False`）。

---

## 二、受控实验完整数据明细总表（共 1390 个真实容器回合，单一镜像 `sha256:8eb8192c1cb1`）

### 2.1 `OSWorld-Verified-50`（$N=50$，10 领域 $	imes$ 官方目录前 5 题，$K=1$，600s / 80 步，固定 `HY4`）

| 智能体（固定 `HY4`，净化容器，$K=1$） | 二值通过率 (%) | 均分 (%) | 均词元 / 题 | 说明 |
| :--- | :---: | :---: | :---: | :--- |
| **`Zen A2 (K=1, Project + Anchor)`** | **`78.00 (39/50)`** | **`80.85%`** | **`525.2K`** | 单容器零核验开销组 |
| **`Zen A3a (K=1, Split Verify)`** | **`84.00 (42/50)`** | **`86.85%`** | **`434.0K`** | 单容器主基线 |
| `StateAct (Salesforce AI Research)` | `84.00 (42/50)` | `86.84%` | `738.2K` | 代码优先 + `GUI`/`Web` 子代理 + 只读 `Finish Gate` |
| **`Zen A3b (K=1, Guarded Verify)`** | **`82.00 (41/50)`** | **`84.89%`** | **`612.2K`** | 线程精确追踪完整计入审计 + 核验 Token |
| **`Zen A1 (K=1, Project Only)`** | **`82.00 (41/50)`** | **`84.85%`** | **`453.6K`** | 消融组（仅保状态映射，无 `Anchor`/`Verify`） |
| `Anthropic Claude Code (v2.1.332)` | `76.00 (38/50)` | `78.84%` | `780.2K` | 净化容器商业终端基线 |
| `mini-SWE-agent (Princeton NLP)` | `74.00 (37/50)` | `76.85%` | `644.4K` | 经典无状态子 Shell 循环 |
| `A0: Unadapted Raw Shell` | `72.00 (36/50)` | `74.85%` | `633.7K` | 净化容器基础多轮 Bash |
| `OpenAI Codex CLI (v0.163.0)` | `64.00 (32/50)` | `66.85%` | `757.8K` | 双侧精确 McNemar $p = 0.0490$（ vs. `A3b`） |
| `OSWorld-ScreenAgent (Pure GUI)` | `48.00 (24/50)` | `48.00%` | `309.3K` | Holm 校正后 $p_{	ext{Holm}} = 0.0012$ |
| `OpenHands CodeAct` | `42.00 (21/50)` | `42.00%` | `1,481.9K` | Holm 校正后 $p_{	ext{Holm}} = 9.2	imes 10^{-5}$ |
| `OS-Symphony / Agent-S2 Hybrid` | `42.00 (21/50)` | `42.00%` | `366.9K` | Holm 校正后 $p_{	ext{Holm}} = 9.2	imes 10^{-5}$ |

**`OSWorld-Verified-50` 全部 10 个官方软件领域逐域二值通过率（%，每域 5 题）**：

| 官方领域 | `OS-Symphony` | `OpenHands` | `ScreenAgent` | `Codex CLI` | `mini-SWE` | `Claude Code` | `StateAct` | **`Zen (K=1, Ours)`** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `chrome` | 60.0 | 60.0 | 60.0 | 60.0 | 80.0 | 80.0 | 60.0 | **`100.0`** |
| `gimp` | 20.0 | 0.0 | 60.0 | 80.0 | 100.0 | 80.0 | 100.0 | **`60.0`** |
| `libreoffice_calc` | 20.0 | 60.0 | 80.0 | 40.0 | 40.0 | 60.0 | 80.0 | **`100.0`** |
| `libreoffice_impress` | 0.0 | 20.0 | 60.0 | 80.0 | 60.0 | 40.0 | 80.0 | **`60.0`** |
| `libreoffice_writer` | 40.0 | 60.0 | 100.0 | 80.0 | 80.0 | 100.0 | 100.0 | **`100.0`** |
| `multi_apps` | 40.0 | 40.0 | 20.0 | 20.0 | 60.0 | 60.0 | 60.0 | **`40.0`** |
| `os` | 80.0 | 60.0 | 20.0 | 80.0 | 100.0 | 100.0 | 100.0 | **`80.0`** |
| `thunderbird` | 40.0 | 20.0 | 60.0 | 80.0 | 60.0 | 60.0 | 80.0 | **`60.0`** |
| `vlc` | 80.0 | 60.0 | 20.0 | 80.0 | 80.0 | 100.0 | 100.0 | **`100.0`** |
| `vs_code` | 40.0 | 40.0 | 0.0 | 40.0 | 80.0 | 80.0 | 80.0 | **`80.0`** |

### 2.2 `OSWorld-Verified-50` 跨底座模型扩展实验（`HY3` vs. `HY4`，$K=1$，评测器固定 `HY4`）

| 智能体范式（净化容器，$K=1$） | `HY3` 二值 (%) | `HY3` 均分 (%) | `HY3` 词元 | `HY4` 二值 (%) | `HY4` 均分 (%) | `HY4` 词元 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Zen (K=1 Guarded, Ours)`** | **`76.00 (38/50)`** | **`78.84%`** | **`378.5K`** | **`82.00 (41/50)`** | **`84.89%`** | **`612.2K`** |
| `StateAct (Salesforce)` | `70.00 (35/50)` | `72.85%` | `304.4K` | `84.00 (42/50)` | `86.84%` | `738.2K` |
| `Anthropic Claude Code` | `66.00 (33/50)` | `68.84%` | `558.8K` | `76.00 (38/50)` | `78.84%` | `780.2K` |
| `Bash-Only Loop (A0, 净化多轮 Bash)` | `70.00 (35/50)` | `72.87%` | `233.5K` | `72.00 (36/50)` | `74.85%` | `633.7K` |
| `OSWorld-ScreenAgent` | `38.00 (19/50)` | `38.00%` | `228.2K` | `48.00 (24/50)` | `48.00%` | `309.3K` |

### 2.3 `OSWorld-2.0-Sys36`（$N=36$，1-in-3 严格等距抽样 `003..108`，含 2 道 GPU OpenGL/WebGL 实时视觉题对称计 0 分，固定 `HY4`）

| 实验组别与系统（统一固定 `HY4`） | 容器数 | 二值全通率 (%) | 子目标部分分 (%) | 均词元 / 题 | 备注 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`Zen A3c (K=2, PAV 清洁上下文合成)`** | **$K=2$** | **`27.78 (10/36)`** | **`53.16%`** | **`3.11M/轨`** | 双轨加合成总计约 `6.7M`；较 A0 置换 $p=0.0210$ |
| **`Zen A2 (K=1, Project + Anchor)`** | **$K=1$** | **`22.22 (8/36)`** | **`52.28%`** | `3.17M` | 单容器最高部分分（较 StateAct $+8.95$ pp, 未校正置换 $p=0.0283$） |
| `OpenAI Codex CLI (v0.163.0, 净化原生)` | $K=1$ | `25.00 (9/36)` | `47.18%` | `3.33M` | 商业终端基线 |
| `StateAct (Salesforce, 净化复现)` | $K=1$ | `22.22 (8/36)` | `43.33%` | `3.36M` | 100% 计入主循环 + 子代理 + `Finish Gate` 词元 |
| `Anthropic Claude Code (v2.1.332, 净化原生)` | $K=1$ | `19.44 (7/36)` | `49.16%` | `4.60M` | 商业终端基线 |
| `Zen A3b (K=1, 循环内自审计 + 守卫核验)` | $K=1$ | `16.67 (6/36)` | `46.87%` | `3.48M` | 100% 计入审计/核验词元 |
| `Zen A1 (K=1, Project Only)` | $K=1$ | `19.44 (7/36)` | `45.03%` | `3.23M` | 消融组 |
| `Zen A3a (K=1, 1200+600s 无保护拆分)` | $K=1$ | `16.67 (6/36)` | `44.56%` | `3.20M` | 严格按 `bool(passed)` 统计（`tid=054` 得分为 `0.9992` `passed=False`） |
| `Claude Code + Zen 外层工具挂载` | $K=1$ | `19.44 (7/36)` | `44.24%` | `4.65M` | 外层挂载边界组 |
| `A0: Unadapted Raw Shell (未适配原生终端)` | $K=1$ | `19.44 (7/36)` | `42.01%` | `3.02M` | 原始终端基线 |
| `OpenAI Codex CLI + Zen 外层工具挂载` | $K=1$ | `16.67 (6/36)` | `46.47%` | `3.50M` | 外层挂载边界组 |
| `mini-SWE-agent (Princeton NLP)` | $K=1$ | `8.33 (3/36)` | `42.51%` | `4.90M` | 无状态子 Shell 基线 |
| `OpenHands CodeAct` | $K=1$ | `0.00 (0/36)` | `3.23%` | `12.39M` | Holm 校正后 $p_{	ext{Holm}} \le 0.039$（无日志裁剪导致上下文淹没） |
| `OS-Symphony / Agent-S2 Hybrid` | $K=1$ | `0.00 (0/36)` | `0.63%` | `1.06M` | Holm 校正后 $p_{	ext{Holm}} \le 0.039$ |
| `OSWorld-ScreenAgent (Pure GUI)` | $K=1$ | `0.00 (0/36)` | `0.47%` | `0.46M` | Holm 校正后 $p_{	ext{Holm}} \le 0.039$ |
