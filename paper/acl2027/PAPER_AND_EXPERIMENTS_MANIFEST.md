# ACL 2027 当前版本论文全套文件与逐项实验代码清单（含本地路径、归档溯源与远程 Git 路径）

- **论文题目（中文）**：`Zen Agent：面向以人为中心计算机环境的符号语言智能体`
- **论文题目（英文）**：`Zen Agent: Adapting Human-Centric Computer Environments for Symbolic Language Agents`
- **同步远程仓库**：`git@github.com:JingyongYe/Deepseek-Harness-Zen.git`（分支 `main`，目录 `paper/acl2027/`、`zen/agent/` 与 `zen/eval/`）
- **整理与复核日期**：`2026-12-16`（100% 全部采用完整官方 Benchmark 与未修改官方评测器，移除一切抽样子集与同一基准多余重算口径，统一称呼 `Zen Agent` 与 `DeepSeek-Harness`）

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
3. **逐条联网核实的 BibTeX 文献库（35 篇）**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/custom.bib`
4. **ACL 官方宏包与参考文献样式**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl.sty`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl_natbib.bst`

### 1.3 论文双语矢量图与高分辨率插图（图 1 至图 4，全部为完整官方全量题集结果）
1. **英文矢量 PDF 与 PNG 插图（嵌入英文 LaTeX 与英文 DOCX）**：
   - 图 1（环境限制与完整官方基准三范式概览）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig1_acl_overview.pdf`（及同名 `.png`）
   - 图 2（Zen Agent Project-Anchor-Verify 闭环架构）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig2_acl_architecture.pdf`（及同名 `.png`）
   - 图 3（OSWorld 2.0 全部 108 题同基座与公开基线对比及 GCBench 全部 440 题 12 类工作流对比）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig3_acl_main_results.pdf`（及同名 `.png`）
   - 图 4（OSWorld-Verified 全部 361 题十大官方领域同基座机制对比与 OSWorld 2.0 全部 108 题得分分层对比）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig4_acl_ablation_generality.pdf`（及同名 `.png`）
2. **中文高分辨率插图（嵌入中文 DOCX 与 PDF）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig1_acl_overview.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig2_acl_architecture.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig3_acl_main_results.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig4_acl_ablation_generality.png`

### 1.4 独立全量 Benchmark 对比 Word 报告、实验章节论文稿与核验证据
1. **14 项公开完整 Benchmark 逐表逐指标实验结果、公开论文/榜单溯源与真题样例 Word 报告（共 14 张极简五列对比表 + 22 幅逐基准逐指标五色区分柱状图：Zen Agent 红 / GUI 蓝 / CLI 绿 × HY4 紫 / 其他模型琥珀黄，每个基准仅报告唯一官方标准结果）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-全量Benchmark实验结果与公开SOTA全景对比报告.md`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/figures/fig_bench_01a_osworld_v2_partial.png` 至 `fig_bench_14b_starshell_cost.png`（共 22 幅完整基准逐指标柱状图）
2. **中文实验章节独立论文稿（第 4–6 节，零正文加粗，100% 完整官方基准）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.md`
3. **英文实验章节独立论文稿与 LaTeX 片段（Sections 4–6，零正文加粗，100% 完整官方基准）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.md`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.tex`
4. **顶会高影响力完整官方 Benchmark 与 SOTA 智能体对比实验详报**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md`
5. **12 基准 `3,599` 道官方任务实例连续视觉依赖规则筛查与端到端门禁报告**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_tasks_summary.json`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_irreducible_27_tasks.json`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/review_verification_audit_report.json`

### 1.5 论文单一真值源、编译、图表生成与逐单元格门禁脚本
1. **全论文单一真值指标加载器**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/paper_verified_metrics.py`
2. **12 基准 `3,599` 题连续视觉依赖规则筛查脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/audit_3599_reducibility.py`
3. **全套论文与报告逐单元格一致性、页数、零子集与零违禁词自动化门禁脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/verify_review_audit_clean.py`
4. **双语图表自动绘制脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/generate_acl2027_figures.py`
5. **英文双栏 LaTeX、英文 Word 与中文 Word 生成脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_latex.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_en_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_docx.py`
6. **14 项全量 Benchmark 五色报告、独立实验章节稿与详报自动同步及 DOCX 编译脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/build_all_benchmarks_user_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/extract_benchmark_samples.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/sync_1210_deliverables.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/build_1210_deliverables_docx.py`

---

## 二、与当前版本论文有关的完整官方 Benchmark 实验代码与归档溯源

### 0. 被测系统核心代码：Zen Agent（镜像 `sha256:8eb8192c1cb1`，对应论文第 3 节 Method）
- **环境构建与 CLI 入口**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/docker/Dockerfile`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/bin/zen`、`zen-ctl`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/profiles/zen-headless.patch.yml`
- **Step 1 `Project`（保状态符号映射）**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/capabilities/office/agent_interface.py`、`documents.py`、`spreadsheets.py`、`presentations.py`、`edits.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/capabilities/pdf/forms.py`、`edits.py`、`objects.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/browserd.py`、`displayd.py`、`inspect_ops.py`、`db_ops.py`、`config_ops.py`
- **Step 2 `Anchor` 与 Step 3 `Verify`**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/runner.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/pager.py`、`tx_ops.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/recon.py`

### 实验 1：12 大公开完整基准 3,599 道官方任务实例连续视觉依赖规则筛查（对应论文第 1、3.1 节与附录 A 表 7 `tab:reducibility`）
- **代码路径**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/audit_3599_reducibility.py`

### 实验 2：完整长程计算机工作流同基座评测——`OSWorld 2.0`（全部 108 题）与 `OSWorld-Verified`（全部 361 道官方标准集）（对应论文第 5.1 节表 1 `tab:osworld`、第 6.1 节表 4 `tab:osworld_domains`、图 1b、图 3a、图 4a/4b 与附录 B 表 8–9）
- **归档溯源明细**：
  - `OSWorld 2.0` `DeepSeek-Harness`（`600s` 时限）：`benchmarks/runs/full-dsh-hy4-20261203/osworld_v2`
  - `OSWorld 2.0` `StateAct*`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`180` 步 / `1,800s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/stateact_hy4`
  - `OSWorld 2.0` `Zen Agent`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`180` 步 / `1,800s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_v2_all/zen_k1_guarded_hy4`
  - `OSWorld-Verified` `DeepSeek-Harness`：`benchmarks/runs/full-dsh-hy4-20261203/osworld`
  - `OSWorld-Verified` `StateAct*`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`80` 步 / `600s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/stateact_hy4`
  - `OSWorld-Verified` `Zen Agent`（纯 `HY4`，镜像 `sha256:8eb8192c1cb1`，`80` 步 / `600s`）：`timeline-task/1210-benchmark/runs_clean_v2/osworld_all369/zen_k1_guarded_hy4`
- **对应代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/eval/run_zen_osworld.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`

### 实验 3：`GCBench`（全部 440 题）与四套完整办公/跨应用基准（`OfficeBench` 300、`OfficeWorld` 180、`SpreadsheetBench Verified` 400、`OpenComputer` 900）（对应论文第 5.2 节表 2 `tab:gcbench`、表 3 `tab:office` 与图 3b）
- **归档目录**：
  - `benchmarks/runs/full-dsh-hy4-20261203/gui_vs_cli`（`291/440 = 66.14%`，平均耗时 `227.9s`）
  - `benchmarks/runs/full-dsh-hy4-20261203/{officebench,officeworld,spreadsheetbench,opencomputer}`
- **对应代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_guivscli_and_opencomputer.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`

### 实验 4：五套完整静态技能诊断与原生 CLI / 微网页边界基准（`SkillsBench` 87×2、`SWE-Skills-Bench` 98×2、`SWE-bench Verified` 500、`Terminal-Bench 2.0` 89、`MiniWoB++` 128）（对应论文第 6.2 节表 5 `tab:scope_boundary`）
- **归档目录**：
  - `benchmarks/runs/full-dsh-hy4-20261203/{skillsbench_no_skills,skillsbench_curated_skills,swe_skills_bench_none,swe_skills_bench_one,swebench,terminal_bench_2,miniwob}`
- **对应代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`
