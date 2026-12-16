# ACL 2027 当前版本论文全套文件与逐项实验代码清单（含本地路径、归档溯源与远程 Git 路径）

- **论文题目（中文）**：`Zen：面向以人为中心计算机环境的符号语言智能体`
- **论文题目（英文）**：`Zen: Adapting Human-Centric Computer Environments for Symbolic Language Agents`
- **同步远程仓库**：`git@github.com:JingyongYe/Deepseek-Harness-Zen.git`（分支 `main`，目录 `paper/acl2027/`、`zen/agent/` 与 `zen/eval/`）
- **整理与复核日期**：`2026-12-16`（完成纯 `HY4` 统一冻结镜像 `sha256:8eb8192c1cb1` 下的 `Zen` 与 `StateAct*` 全分母 `OSWorld-Verified` 361 / `OSWorld 1.0` 369 / `OSWorld 2.0` 108 对比评测、14 项公开 Benchmark 全景对比 Word 报告与 1,354 组合受控评测收口）

---

## 一、与当前版本论文有关的所有论文文件（按类别整理）

### 1.1 ACL 2027 完整投稿正文与审稿稿件（PDF / Word）
1. **英文双栏正式版 PDF（正文严格 $\le 8.0$ 页 + 局限性/伦理/参考文献/附录，0 Overfull，0 正文加粗）**
   - 本地主路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.pdf`
   - 同步 Git 路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/paper/acl2027/manuscripts/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.pdf`
2. **英文双栏双盲审稿版 PDF（带行号与匿名作者栏，正文严格 $\le 8.0$ 页）**
   - 本地主路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-Adapting-Human-Centric-Environments-EN-Review.pdf`
   - 同步 Git 路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/paper/acl2027/manuscripts/ACL2027-Zen-Adapting-Human-Centric-Environments-EN-Review.pdf`
3. **英文完整投稿论文 Word 稿（`.docx`）**
   - 本地主路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.docx`
   - 同步 Git 路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/paper/acl2027/manuscripts/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.docx`
4. **中文完整投稿论文 Word 稿（`.docx`）**
   - 本地主路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.docx`
   - 同步 Git 路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/paper/acl2027/manuscripts/ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.docx`
5. **中文完整投稿论文 PDF 稿（`.pdf`）**
   - 本地主路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.pdf`
   - 同步 Git 路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/paper/acl2027/manuscripts/ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.pdf`

### 1.2 ACL 2027 官方双栏 LaTeX 源码与参考文献库
1. **英文正式版 LaTeX 主文件**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/main.tex`
2. **英文双盲审稿版 LaTeX 主文件**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/main_review.tex`
3. **逐条联网核实的 BibTeX 文献库（35 篇，含完整 36 位作者的 `yuan2026osworld2` 及 `wei2026opencomputer` 等规范条目）**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/custom.bib`
4. **ACL 官方宏包与参考文献样式**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl.sty`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl_natbib.bst`

### 1.3 论文双语矢量图与高分辨率插图（图 1 至图 4，每条柱显式标注配置与指标口径）
1. **英文矢量 PDF 与 PNG 插图（嵌入英文 LaTeX 与英文 DOCX）**：
   - 图 1（环境限制与全局概览）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig1_acl_overview.pdf`（及同名 `.png`）
   - 图 2（Project-Anchor-Verify 闭环架构，参数与 `runner.py` / `pager.py` 1:1 严格对齐）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig2_acl_architecture.pdf`（及同名 `.png`）
   - 图 3（OSWorld 2.0 / OSWorld-Verified 同基座与公开基线对比及 GCBench 扩展结构化动作空间对比）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig3_acl_main_results.pdf`（及同名 `.png`）
   - 图 4（同基座 `A2`/`A3b` 七大外部实现对比与 `A0`–`A3b` 完整配置消融）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig4_acl_ablation_generality.pdf`（及同名 `.png`）
2. **中文高分辨率插图（嵌入中文 DOCX 与 PDF）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig1_acl_overview.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig2_acl_architecture.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig3_acl_main_results.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig4_acl_ablation_generality.png`

### 1.4 独立全量 Benchmark 对比 Word 报告、实验章节论文稿与核验证据
1. **14 项公开 Benchmark 逐表逐指标实验结果、公开论文/榜单溯源与真题样例 Word 报告（共 14 张独立对比表 + 22 幅逐基准逐指标三色区分柱状图：Zen 正红 / GUI 为主宝蓝 / CLI 为主翠绿）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.md`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/figures/fig_bench_01a_osworld_v2_partial.png`、`fig_bench_01b_osworld_v2_binary.png` 至 `fig_bench_14b_starshell_cost.png`（共 22 幅逐指标柱状图）
2. **中文实验章节独立论文稿（第 4–6 节，零正文加粗）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.md`
3. **英文实验章节独立论文稿与 LaTeX 片段（Sections 4–6，零正文加粗）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.md`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.tex`
4. **顶会高影响力 Benchmark 与 SOTA 智能体对比实验详报**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md`
5. **1,354 个受控任务-配置组合（1,326 次真实容器评测 + 28 个对称阻塞槽位）统计源（统一绑定 `A2` 参照组、含非零 CLI 遥测计量均值、`zen_ctl` 活跃度与多家族 Holm 校正）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/clean_v2_master_results.json`
6. **等预算分叉检查点核验实验（`OSWorld-Verified-50`，50 题字节一致 `docker commit` 检查点 $S_0$：原上下文继续执行 vs. 清洁上下文 `Verify`）机器统计源**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/equal_budget_fork_verify_results.json`
7. **12 基准 `3,599` 题（合并共享 ID 后 `3,185` 题：15 道规范哈希完全相同 + 399 道变体，以及 120 题分层抽检与 `OpenComputer` 非共享敏感性）核查与端到端门禁报告**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_tasks_summary.json`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_irreducible_27_tasks.json`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/review_verification_audit_report.json`

### 1.5 论文单一真值源、编译、图表生成与逐单元格门禁脚本
1. **全论文单一真值指标加载器（零静默回退，实时从 `record.json` 计算主表、二值/均分拆分、一手 `GCBench` 表格与分叉实验）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/paper_verified_metrics.py`
2. **12 基准 `3,599` 题连续视觉依赖规则筛查与跨基准哈希比对脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/audit_3599_reducibility.py`
3. **全套论文与归档逐单元格一致性、页数、违禁词清零自动化门禁脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/verify_review_audit_clean.py`
4. **双语图表自动绘制脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/generate_acl2027_figures.py`
5. **英文双栏 LaTeX、英文 Word 与中文 Word 生成脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_latex.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_en_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/acl2027_sec1_to_sec3.py`
6. **14 项全量 Benchmark 报告、独立实验章节稿与详报自动同步及 DOCX 编译脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/build_all_benchmarks_user_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/extract_benchmark_samples.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/sync_1210_deliverables.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/build_1210_deliverables_docx.py`

---

## 二、与当前版本论文有关的实验代码文件（逐个实验列出并附本地路径与归档溯源）

### 0. 被测系统核心代码：Zen 闭环符号智能体（镜像 `sha256:8eb8192c1cb1`，对应论文第 3 节 Method）
- **环境构建与 CLI 入口**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/docker/Dockerfile`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/bin/zen`、`zen-ctl`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/profiles/zen-headless.patch.yml`
- **Step 1 `Project`（保状态符号映射）**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/capabilities/office/agent_interface.py`、`documents.py`、`spreadsheets.py`、`presentations.py`、`edits.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/capabilities/pdf/forms.py`、`edits.py`、`objects.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/browserd.py`、`displayd.py`、`inspect_ops.py`、`db_ops.py`、`config_ops.py`
- **Step 2 `Anchor` 与 Step 3 `Verify`（含原生 `auditor_total_tokens` 完整词元记账与检查点续跑接口）**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/runner.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/pager.py`、`tx_ops.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/recon.py`

---

### 实验 1：12 大公开基准 3,599 道官方任务实例（合并共享 ID 后 3,185 题）规则视觉依赖筛查与跨基准哈希审计（对应论文第 1、3.1 节与附录 A 表 7 `tab:reducibility`）
- **代码路径**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/audit_3599_reducibility.py`

---

### 实验 2：全量长程计算机工作流同基座评测——`OSWorld 2.0`（全集 108 题）、`OSWorld-Verified`（官方 361 题）与 `OSWorld 1.0`（全集 369 题）（对应论文第 5.1 节表 1 `tab:osworld`、图 1b、图 3a 与附录 B 表 8–10）
- **归档溯源明细**：
  - `OSWorld 2.0` `DSH + 工具桥接中间件`（`600s` 时限）：`benchmarks/runs/full-dsh-hy4-20261203/osworld_v2`
  - `OSWorld 2.0` `StateAct*`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`180` 步 / `1,800s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/stateact_hy4`
  - `OSWorld 2.0` `Zen`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`180` 步 / `1,800s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/zen_k1_guarded_hy4`
  - `OSWorld-Verified` / `OSWorld 1.0` `DSH + 工具桥接中间件`：`benchmarks/runs/full-dsh-hy4-20261203/osworld`
  - `OSWorld-Verified` / `OSWorld 1.0` `StateAct*`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`80` 步 / `600s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/stateact_hy4`
  - `OSWorld-Verified` / `OSWorld 1.0` `Zen`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`80` 步 / `600s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/zen_k1_guarded_hy4`
- **对应代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/eval/run_zen_osworld.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`

---

### 实验 3：净化容器同基座（固定 `HY4`）与七款外部智能体设计的受控对比（对应论文第 5.2 节表 2 `tab:sota_hy4`、图 4a 与附录 B 表 11 `tab:v50_domains`）
- **归档说明**：横跨 `OSWorld-Verified-50`（17 组 $\times$ 50 题 = 850）与独立运行的 `OSWorld-2.0-Sys36`（14 组 $\times$ 36 题 = 504，含每组 2 道 CPU 容器对称阻塞的 OpenGL/WebGL 题 `033, 048`）共 **1,354 个任务-配置组合（1,326 次真实容器评测 + 28 个对称阻塞槽位）**，单一镜像 `sha256:8eb8192c1cb1`。
- **对应代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_sota_agents_hy4.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/compute_clean_v2_stats.py`

---

### 实验 4 & 5：`GCBench`（440 题）扩展结构化动作空间与四大外部基准（`OfficeBench` 300、`OfficeWorld` 180、`SpreadsheetBench` 400、`OpenComputer` 900）结构化基板迁移（对应论文第 5.3 节表 3 `tab:gcbench`、表 4 `tab:office` 与图 3b）
- **归档目录**：
  - `benchmarks/runs/full-dsh-hy4-20261203/gui_vs_cli`（`291/440 = 66.14%`，`282/440` 题调用结构化基板工具）
  - `benchmarks/runs/full-dsh-hy4-20261203/{officebench,officeworld,spreadsheetbench}`
  - `benchmarks/runs/opencomputer-hy4-20261205/opencomputer`（`574/900 = 63.78%`；剔除 414 个共享 ID 后 `288/486 = 59.26%`）
- **对应代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_guivscli_and_opencomputer.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`

---

### 实验 6、7 & 8：双套件配置消融（`A0 -> A1 -> A2 -> A3a/b`）、闭源外层挂载边界、跨底座模型（`HY3` vs. `HY4`）扩展与等预算分叉检查点核验实验（对应论文第 6.1 节表 5 `tab:ablation`、图 4b、附录 B 表 12 `tab:fork_verify` 与附录 C 表 13 `tab:hy3_scaling`）
- **对应代码文件**：
  1. 等预算分叉检查点核验实验主脚本（先运行 `Project+Anchor` 生成字节一致 `docker commit` 检查点 $S_0$，在运行任何评分器前分叉出完全对等的 `+8 步 / 180 秒` `Same-Context Continuation` 与 `Fresh-Context Verify` 两条分支）：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_equal_budget_fork_verify.py`
  2. 双套件配置消融、外层挂载与 `HY3` 跨底座扩展脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/compute_clean_v2_stats.py`
