# ACL 2027 当前版本论文全套文件与逐项实验代码清单（含本地路径、归档溯源与远程 Git 路径）

- **论文题目（中文）**：`Zen：面向以人为中心计算机环境的符号语言智能体`
- **论文题目（英文）**：`Zen: Adapting Human-Centric Computer Environments for Symbolic Language Agents`
- **同步远程仓库**：`git@github.com:JingyongYe/Deepseek-Harness-Zen.git`（分支 `main`，目录 `paper/acl2027/` 与 `zen/eval/`）
- **整理与复核日期**：`2026-12-14`（完成 `timeline-task/1213-gpt-review/REVIEW.md` 全量独立取证核验、单轮归档口径 100% 对齐与 1,390 回合受控评测收口）

---

## 一、与当前版本论文有关的所有论文文件（按类别整理）

### 1.1 ACL 2027 完整投稿正文与审稿稿件（PDF / Word）
1. **英文双栏正式版 PDF（正文严格 8.0 页 + 局限性/伦理/参考文献/附录，0 Overfull，0 正文加粗）**
   - 本地主路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.pdf`
   - 同步 Git 路径：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/paper/acl2027/manuscripts/ACL2027-Zen-Adapting-Human-Centric-Environments-EN.pdf`
2. **英文双栏双盲审稿版 PDF（带行号与匿名作者栏，正文严格 8.0 页）**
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
3. **逐条联网核实的 BibTeX 文献库（34 篇，含 `yuan2026osworld2` 等规范引用键）**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/custom.bib`
4. **ACL 官方宏包与参考文献样式**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl.sty`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl_natbib.bst`

### 1.3 论文双语矢量图与高分辨率插图（图 1 至图 4）
1. **英文矢量 PDF 与 PNG 插图（嵌入英文 LaTeX 与英文 DOCX）**：
   - 图 1（环境限制与全局概览）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig1_acl_overview.pdf`（及同名 `.png`）
   - 图 2（Project-Anchor-Verify 闭环架构，参数与 `runner.py` / `pager.py` 1:1 严格对齐）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig2_acl_architecture.pdf`（及同名 `.png`）
   - 图 3（OSWorld 2.0 单轮归档与 GCBench 核心基准对比）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig3_acl_main_results.pdf`（及同名 `.png`）
   - 图 4（同基座七大 SOTA 智能体对比与逐阶段消融）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig4_acl_ablation_generality.pdf`（及同名 `.png`）
2. **中文高分辨率插图（嵌入中文 DOCX 与 PDF）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig1_acl_overview.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig2_acl_architecture.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig3_acl_main_results.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig4_acl_ablation_generality.png`

### 1.4 独立拆分的实验章节论文稿、1,390 回合实验详报与审计核验证据
1. **中文实验章节独立论文稿（第 4–6 节，零正文加粗）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.md`
2. **英文实验章节独立论文稿与 LaTeX 片段（Sections 4–6，零正文加粗）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.md`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.tex`
3. **顶会高影响力 Benchmark 与 SOTA 智能体对比实验战略详报**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md`
4. **1,390 回合受控评测机器统计源（含严格 `bool(passed)`、Bootstrap 95% CI、双侧精确 McNemar、50,000 次配对置换、Holm-Bonferroni 校正与超时敏感性统计）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/clean_v2_master_results.json`
5. **12 基准 `3,599` 题（去重 `3,185` 模板）可复现核查与端到端溯源审计报告**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_tasks_summary.json`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/audit_3599_irreducible_27_tasks.json`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/review_verification_audit_report.json`

### 1.5 论文单一真值源、编译、图表生成与端到端门禁脚本
1. **全论文单一真值指标加载器（从落盘 `record.json` 归档实时计算全部主表与统计检验）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/paper_verified_metrics.py`
2. **12 基准 `3,599` 题（去重 `3,185` 模板）逐题可复现核查脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/audit_3599_reducibility.py`
3. **全套论文与归档溯源、页数、旧数字清零自动化门禁脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/verify_review_audit_clean.py`
4. **双语图表自动绘制脚本（动态读取 `paper_verified_metrics.py` 生成中英图 1–4）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/generate_acl2027_figures.py`
5. **英文双栏 LaTeX 生成与无正文加粗门禁脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_latex.py`
6. **英文与中文 Word 投稿论文生成与格式门禁脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_en_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/acl2027_sec1_to_sec3.py`
7. **独立实验章节稿与详报自动同步及 DOCX 编译脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/sync_1210_deliverables.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/build_1210_deliverables_docx.py`

---

## 二、与当前版本论文有关的实验代码文件（逐个实验列出并附本地路径与归档目录）

### 0. 所有实验共用的被测系统核心代码：Zen 闭环符号智能体（冻结版 `DSH-Zen v1.0.0`，镜像 `sha256:8eb8192c1cb1`，对应论文第 3 节 Method）
- **环境构建与 CLI 入口**：
  - 容器镜像构建文件：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/docker/Dockerfile`
  - Zen 主命令行与六工具统一控制端：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/bin/zen`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/bin/zen-ctl`
  - Headless 运行时配置补丁：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/profiles/zen-headless.patch.yml`
- **Step 1 `Project`（保状态符号映射：文档样式继承、无锁公式求值、PDF `AcroForm`、免重启浏览器 `sessionStorage` 与标尺渲染）**：
  - Office OOXML/ODF 保样式读写与隔离配置目录公式重算：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/capabilities/office/agent_interface.py`、`documents.py`、`spreadsheets.py`、`presentations.py`、`edits.py`
  - PDF 交互式 `AcroForm` 控件绑定：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/capabilities/pdf/forms.py`、`edits.py`、`objects.py`
  - 持久化 Chromium 守护进程（Shadow DOM 穿透与 $\mathcal{F}_{\text{user}}$ 免重启 `sessionStorage` 同步）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/browserd.py`
  - 按需带比例与像素标尺的静态渲染（`view_image --grid`）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/displayd.py`
  - 结构化观测、数据库/配置/邮件日历操作：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/inspect_ops.py`、`db_ops.py`、`config_ops.py`、`capabilities/pim/filters.py`
- **Step 2 `Anchor`（12K 单次分页、>18 步陈旧输出裁剪 [>900 字符裁剪至 320+120]、65K 确定性滑动截断、抗压缩事实存储 $\mathcal{K}_t$、工作区外快照与桌面进程/WAL 同步）**：
  - 主循环与上下文管理：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/runner.py`
  - 12K 单次输出定额分页器：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/pager.py`
  - 工作区外 SHA-256 快照与原子回滚（`zen_ctl tx`）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/tx_ops.py`
  - 桌面进程优雅收尾与 SQLite `PRAGMA wal_checkpoint(TRUNCATE)` 同步：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/recon.py`
- **Step 3 `Verify`（评测器物理隔离的产物异常扫描 $\mathcal{W}(s_T)$ 与清洁上下文 `Python assert` 核验合成）**：
  - 确定性异常扫描器 $\mathcal{W}(s_T)$：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/recon.py`
  - 独立上下文 `Python assert` 核验、`ask_user` 问答并集 $\mathcal{Q}_\cup$ 与多候选合成：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/ensemble.py`

---

### 实验 1：12 大公开基准 3,599 道任务实例（去重 3,185 道独立模板）符号语言可转换性与实时视觉边界核查（对应论文第 1、3.1 节与附录 A 表 7 `tab:reducibility`）
- **实验内容**：可复现脚本逐题核查 12 个公开计算机基准共 `3,599` 道官方任务实例（核算 `GCBench` [440] 与 `OpenComputer` [900] 之间共享的 `414` 个模板 ID 后共 `3,185` 道独立模板），确立 `99.25%`（`3,572/3,599`；去重后 `99.15%` = `3,158/3,185`）符号可转换率与 `0.75%`（`27/3,599`；去重后 `0.85%` = `27/3,185`）`<100 ms` 实时连续视觉边界（14 道 `OSWorld-Verified`、5 道 `OSWorld 2.0`、8 道 `MiniWoB++`）。
- **对应代码与静态清单文件**：
  1. 12 基准 `3,599 / 3,185` 可复现逐题核查脚本：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/audit_3599_reducibility.py`
  2. 基准清单与适配器声明：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/inventory.py`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld_v2/adapter.py`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld/adapter.py`

---

### 实验 2：全量长程计算机工作流单轮归档主实验——`OSWorld 2.0`（全集 108 题）与 `OSWorld-Verified`（官方 361 题 / 全集 369 题）（对应论文第 5.1 节表 1 `tab:osworld`、图 1b、图 3a、第 6.2 节 `T034` 实例分析与附录 B 表 8 `tab:osworld_domains`）
- **单轮可溯源归档目录**：
  - `OSWorld 2.0` 未适配 `DeepSeek-Harness`（纯 `HY4`）：`benchmarks/runs/full-dsh-hy4-20261203/osworld_v2`（`7/108 = 6.48%` 二值 / `9.26%` 部分分）
  - `OSWorld 2.0` 单容器 `Zen K=1 (Project+Anchor)`（纯 `HY4`）：`benchmarks/runs/osworld-opt-hy4-frozen-final/osworld_v2`（`22/108 = 20.37%` 二值 / `44.88%` 部分分）
  - `OSWorld 2.0` 完整双轨 `Zen K=2`（108/108 纯 `HY4`，Judge 前 `selection.json` + 全候选/核验完整词元记账）：`DeepseekHarnessZen/runs/zen-osworld-v2-k2-hy4-clean/osworld_v2`
  - `OSWorld-Verified` 未适配 `DeepSeek-Harness`（纯 `HY4`）：`benchmarks/runs/full-dsh-hy4-20261203/osworld`（精确总分 `139.66`，`38.69%` on 361 / `37.85%` on 369）
  - `OSWorld-Verified` 单容器 `Zen K=1`：`benchmarks/runs/osworld-opt-hy4-frozen-final/osworld`（精确总分 `276.84`，`76.69%` on 361 / `75.03%` on 369）
- **对应实验代码文件**：
  1. `Zen` 全分母 Judge-Blind 评测主驱动脚本（含 Judge 前 `selection.json`、线程安全核验词元累加与严格单模型锁定）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/eval/run_zen_osworld.py`
  2. 同模型未适配终端全分母对照运行器：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`
  3. 公开初始化适配器、模拟用户澄清服务与独立容器原版评测器：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld_v2/adapter.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld/adapter.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/harnesses/user_simulator_server.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/judges/osworld_v2/judge.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/judges/osworld/judge.py`

---

### 实验 3：净化容器同基座（固定 `HY4`）与七款代表性 SOTA 智能体头对头受控对比（对应论文第 5.2 节表 2 `tab:sota_hy4`、图 4a 与附录 B 表 9 `tab:v50_domains`）
- **实验内容**：在 `OSWorld-Verified-50`（17 组 $\times$ 50 题 = 850 回合）与 `OSWorld-2.0-Sys36`（15 组 $\times$ 36 题 = 540 回合）共 **1,390 个单一镜像（`sha256:8eb8192c1cb1`）真实容器回合** 上，头对头评测七款外部 SOTA 智能体与非拼接 `Zen` 各配置。
- **对应实验代码文件**：
  1. 净化容器全范式统一评测主脚本（支持全部 17/15 组含 `zen_k2_hy4` 直接命令行复现与 `config_sha256` 指纹）：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  2. 外部 CLI/混合智能体底层执行驱动库：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_sota_agents_hy4.py`
  3. 严格 `bool(passed)`、配对差值 Bootstrap CI、精确双侧 McNemar、50,000 次配对置换与 Holm-Bonferroni 校正聚合脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/compute_clean_v2_stats.py`

---

### 实验 4 & 5：`GCBench / GUI-vs-CLI`（440 题）与四大外部办公/桌面基准（`OfficeBench` 300、`OfficeWorld` 180、`SpreadsheetBench` 400、`OpenComputer` 900）单容器 `Zen (K=1, Project+Anchor)` 盲测（对应论文第 5.3 节表 3 `tab:gcbench`、表 4 `tab:office` 与图 3b）
- **单轮归档目录**：
  - `benchmarks/runs/guivscli-hy4-20261205/gui_vs_cli`（`291/440 = 66.14%`）
  - `benchmarks/runs/full-dsh-hy4-20261203/{officebench,officeworld,spreadsheetbench}`
  - `benchmarks/runs/opencomputer-hy4-20261205/opencomputer`（`574/900 = 63.78%` / Reward `76.61%`）
- **对应实验代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_guivscli_and_opencomputer.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`

---

### 实验 6 & 7：双套件逐阶段受控消融（`Ver-50` + `Sys36`: `A0 -> A1 -> A2 -> A3a/b/c`）、闭源外层挂载边界与跨底座模型（`HY3` vs. `HY4`）扩展（对应论文第 6.1 节表 5 `tab:ablation`、图 4b 与附录 C 表 10 `tab:hy3_scaling`）
- **对应实验代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/compute_clean_v2_stats.py`

---

### 实验 8：原生纯终端代码与网页环境边界评测——`MiniWoB++`、`SWE-bench Verified`、`SWE-Skills-Bench`、`Terminal-Bench 2.0` 与 `SkillsBench`（对应论文附录 A 表 7 与附录 C 适用范围说明）
- **对应实验代码文件**：
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_tb2_and_skillsbench.py`
  - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_swe_skills_bench.py`
