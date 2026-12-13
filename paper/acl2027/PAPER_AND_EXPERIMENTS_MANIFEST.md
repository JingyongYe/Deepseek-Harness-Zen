# ACL 2027 当前版本论文全套文件与逐项实验代码清单（含本地路径与远程 Git 路径）

- **论文题目（中文）**：`Zen：面向以人为中心计算机环境的符号语言智能体`
- **论文题目（英文）**：`Zen: Adapting Human-Centric Computer Environments for Symbolic Language Agents`
- **同步远程仓库**：`git@github.com:JingyongYe/Deepseek-Harness-Zen.git`（分支 `main`，目录 `paper/acl2027/` 与 `zen/eval/`）
- **整理日期**：`2026-12-13`

---

## 一、与当前版本论文有关的所有论文文件（按类别整理）

### 1.1 ACL 2027 完整投稿正文与审稿稿件（PDF / Word）
1. **英文双栏正式版 PDF（正文严格 8.0 页 + 局限性/伦理/参考文献/附录，0 Overfull）**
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
3. **逐条联网核实的 BibTeX 文献库（34 篇）**：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/custom.bib`
4. **ACL 官方宏包与参考文献样式**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl.sty`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/acl_natbib.bst`

### 1.3 论文双语矢量图与高分辨率插图（图 1 至图 4）
1. **英文矢量 PDF 与 PNG 插图（嵌入英文 LaTeX 与英文 DOCX）**：
   - 图 1（环境限制与全局概览）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig1_acl_overview.pdf`（及同名 `.png`）
   - 图 2（Project-Anchor-Verify 闭环架构）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig2_acl_architecture.pdf`（及同名 `.png`）
   - 图 3（OSWorld 2.0 与 GCBench 核心基准对比）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig3_acl_main_results.pdf`（及同名 `.png`）
   - 图 4（同基座七大 SOTA 智能体对比与逐阶段消融）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/acl2027-latex/figures/fig4_acl_ablation_generality.pdf`（及同名 `.png`）
2. **中文高分辨率插图（嵌入中文 DOCX 与 PDF）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig1_acl_overview.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig2_acl_architecture.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig3_acl_main_results.png`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/figures/fig4_acl_ablation_generality.png`

### 1.4 独立拆分的实验章节论文稿与 1,290 回合实验详报
1. **中文实验章节独立论文稿（第 4–6 节）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-实验章节论文稿-CN.md`
2. **英文实验章节独立论文稿与 LaTeX 片段（Sections 4–6）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.md`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/ACL2027-Zen-Experiments-Section-EN.tex`
3. **顶会高影响力 Benchmark 与 SOTA 智能体对比实验战略详报（含重点解读与全量明细）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.docx`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md`
4. **1,290 回合受控评测机器统计源（含 Bootstrap 95% CI、McNemar 与 50,000 次配对置换 $p$ 值）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/clean_v2_master_results.json`
5. **公开 SOTA 基线与会议背景资料**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/docs/261208BenchmarkandSOTA.md`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/docs/sota-baselines-2026.json`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/1209AgentMeeting.txt`

### 1.5 论文编译、图表生成与格式门禁构建脚本
1. **双语图表自动绘制脚本（读取 `clean_v2_master_results.json` 生成中英图 1–4）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/generate_acl2027_figures.py`
2. **英文双栏 LaTeX 生成与无正文加粗门禁脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_latex.py`
3. **英文 Word 投稿论文生成与格式门禁脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_en_docx.py`
4. **中文 Word 投稿论文生成与格式门禁脚本（及第 1–3 节常量同步文件）**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/build_acl2027_docx.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/acl2027_sec1_to_sec3.py`
5. **独立实验章节稿与详报自动同步及 DOCX 编译脚本**：
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/sync_1210_deliverables.py`
   - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/build_1210_deliverables_docx.py`

---

## 二、与当前版本论文有关的实验代码文件（逐个实验列出并附本地路径）

### 0. 所有实验共用的被测系统核心代码：Zen 闭环符号智能体（冻结版 `DSH-Zen v1.0.0`，对应论文第 3 节 Method）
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
- **Step 2 `Anchor`（长输出分页裁剪、抗压缩事实存储 $\mathcal{K}_t$、工作区外快照与桌面进程/WAL 同步）**：
  - 主循环、18 步陈旧输出裁剪、65K 上下文压缩与 `pin_fact` / `update_plan` 原样重注入：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/runner.py`
  - 12K 单次输出定额分页器：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/pager.py`
  - 工作区外 SHA-256 快照与原子回滚（`zen_ctl tx`）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/tools/tx_ops.py`
  - 桌面进程优雅收尾与 SQLite `PRAGMA wal_checkpoint(TRUNCATE)` 同步：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/recon.py`
- **Step 3 `Verify`（评测器物理隔离的产物异常扫描 $\mathcal{W}(s_T)$ 与清洁上下文 `Python assert` 核验合成）**：
  - 确定性异常扫描器 $\mathcal{W}(s_T)$（0 字节/损坏 OOXML、未求值 `.xlsx` `None` 缓存、残留 GUI 进程）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/recon.py`
  - 独立上下文 `Python assert` 核验、`ask_user` 问答并集 $\mathcal{Q}_\cup$ 与多候选合成：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/agent/ensemble.py`

---

### 实验 1：12 大公开基准 3,599 道任务符号语言可转换性与实时视觉边界核查（对应论文第 1、3.1 节与附录 A 表 7 `tab:reducibility`）
- **实验内容**：逐题核查 12 个公开计算机基准共 3,599 道任务的目标验证条件依赖项，确立 `99.25%`（3,572/3,599）符号可转换率与 `0.75%`（27/3,599）`<100 ms` 实时连续视觉边界。
- **对应代码与静态清单文件**：
  1. 基准任务全量清单扫描与状态依赖核查脚本：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/inventory.py`
  2. `OSWorld 2.0` 全量元数据加载与实时视觉边界声明（`GUI_BOUND_TASKS`）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld_v2/adapter.py`
  3. `OSWorld-Verified` 369 题全量目录加载与外部阻塞标记：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld/adapter.py`
  4. 12 大外部基准核查总账本：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/inventory/external-benchmarks-live-ledger.json`

---

### 实验 2：全量长程计算机工作流主实验——`OSWorld 2.0`（全集 108 题）与 `OSWorld-Verified`（官方 361 题 / 全集 369 题）（对应论文第 5.1 节表 1 `tab:osworld`、图 1b、图 3a、第 6.2 节 `T034` 实例分析与附录 B 表 8 `tab:osworld_domains`）
- **实验内容**：在物理隔离原版评测器与完整官方分母下评测冻结版 `Zen`（`OSWorld 2.0`: `31.48%` [34/108] 二值全通 / `61.85%` 部分分；`OSWorld-Verified`: 官方 361 题 `77.80%` / 全 369 题 `76.11%`）及同模型未适配终端基线（`20.37%` / `37.85%`）。
- **对应实验代码文件**：
  1. `Zen` 全分母 Judge-Blind 评测主驱动脚本：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/eval/run_zen_osworld.py`
  2. 多候选升级与扩展评测脚本：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/eval/run_zen_adaptive_escalation.py`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/DeepseekHarnessZen/zen/eval/run_zen_v12_k3_upgrade.py`
  3. 同模型未适配终端全分母对照运行器：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`
  4. 面向 Actor 的公开初始化适配器（无评分泄露）：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld_v2/adapter.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/osworld/adapter.py`
  5. 宿主机隔离模拟用户澄清服务（`ask_user` Unix Socket 服务）：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/harnesses/user_simulator_server.py`
  6. 面向 Judge 的独立容器原版评测器封装（回合结束后挂载执行）：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/judges/osworld_v2/judge.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/judges/osworld/judge.py`
  7. 本地企业 Web 应用集群部署与反向代理脚本：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/deploy_osworld_web_cluster.py`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/osworld_web_proxy.py`

---

### 实验 3：净化容器同基座（固定 `HY4`）与七款代表性 SOTA 智能体头对头受控对比（对应论文第 5.2 节表 2 `tab:sota_hy4`、图 4a 与附录 B 表 9 `tab:v50_domains`）
- **实验内容**：在确定性无偏子集 `OSWorld-Verified-50`（10 领域 $\times$ 字典序前 5 题，$N=50$）与 `OSWorld-2.0-Sys36`（严格 1-in-3 等距抽样 `003..108`，$N=36$）上，在物理删除全部 `Zen` 工具与文档的净化容器中统一固定 `HY4` 基座，头对头评测 `OSWorld-ScreenAgent`、`OS-Symphony / Agent-S2`、`StateAct (Salesforce)`、`OpenHands CodeAct`、`mini-SWE-agent`、`OpenAI Codex CLI (v0.163.0)`、`Anthropic Claude Code (v2.1.332)` 与 `Zen`。
- **对应实验代码文件**：
  1. 净化容器同基座全范式统一评测主脚本（含容器去污染校验、纯 `pyautogui` 沙箱、`StateAct` 完整复现及 `Finish Gate`、对称 `FAIL` 不可行信号与线程安全词元追踪）：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  2. 外部 CLI/混合智能体（`Codex CLI`、`Claude Code`、`OpenHands`、`OS-Symphony` X11/OCR 接地与 IPython 服务）底层执行驱动库：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_sota_agents_hy4.py`
  3. 10,000 次 Bootstrap 置信区间、精确双侧配对 McNemar 检验、50,000 次配对置换检验与逐领域统计聚合脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/compute_clean_v2_stats.py`
  4. 聚合统计结果输出文件：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/clean_v2_master_results.json`

---

### 实验 4：`GCBench / GUI-vs-CLI` 跨 18 款软件、12 类工作流的 440 题配对环境瓶颈实验（对应论文第 1 节反差引入、第 5.3 节表 3 `tab:gcbench` 与图 3b）
- **实验内容**：在 `GCBench`（440 道严格同题配对桌面与网页任务）上以零评分器补丁盲测 `Zen`（`66.14%`，291/440，均耗时 `227.9s`），对比屏幕视觉基线 `GPT-5.4`（`59.1%`）、静态预置技能 `Codex GPT-5.5`（`48.2%`）及人工对照评分器修补上界（`69.3%*`）。
- **对应实验代码文件**：
  1. `GCBench / GUI-vs-CLI`（440 题）后置隔离验证全分母评测脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_guivscli_and_opencomputer.py`

---

### 实验 5：四大外部办公与桌面基准零修改泛化评测（对应论文第 5.3 节表 4 `tab:office`）
- **实验内容**：零代码特调直接在 `OfficeBench`（300 题，`62.67%`）、`OfficeWorld`（180 题，`73.33%`）、`SpreadsheetBench Verified`（400 题，`72.50%`）与 `OpenComputer`（900 题，`63.78%` / Reward `76.61%`）完整官方分母上验证跨基准泛化。
- **对应实验代码文件**：
  1. `OfficeBench`、`OfficeWorld`、`SpreadsheetBench Verified` 全分母评测主脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`
  2. `OpenComputer`（900 题）全分母评测主脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_guivscli_and_opencomputer.py`
  3. 各基准原版评分桥接与独立 Judge 模块：
     - `OfficeBench`：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/src/agentos/benchmarks/officebench.py`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/judges/officebench/judge.py`
     - `OfficeWorld`：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/src/agentos/benchmarks/officeworld.py`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/officeworld_bridge.py`
     - `SpreadsheetBench Verified`：`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/src/agentos/benchmarks/spreadsheetbench.py`、`/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/judges/spreadsheetbench/judge.py`

---

### 实验 6：逐阶段受控消融（`A0 -> A1 -> A2 -> A3a/b/c`）与闭源智能体外层工具挂载边界实验（对应论文第 6.1 节表 5 `tab:ablation` 与图 4b）
- **实验内容**：在无偏等距抽样集 `OSWorld-2.0-Sys36`（$N=36$，纯 `HY4`）上依次剥离/叠加 `Project`（`A1`）、`Anchor`（`A2`）、单容器自检（`A3a`/`A3b`）与双容器清洁核验合成（`A3c`），并测试在闭源 `Claude Code` 与 `OpenAI Codex CLI` 外层仅挂载 `zen_ctl` 工具文档（`claude_zen_outer_hy4`、`codex_zen_outer_hy4`）的能力边界。
- **对应实验代码文件**：
  1. `OSWorld-2.0-Sys36` 全套消融组（`raw_shell_hy4`、`zen_proj_only_hy4`、`zen_proj_anchor_hy4`、`zen_k1_hy4`、`zen_k1_guarded_hy4`）与闭源外层挂载组（`claude_zen_outer_hy4`、`codex_zen_outer_hy4`）统一评测脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  2. 外层挂载文档模板（`ZEN_OUTER_DOC`）与商业 CLI 容器执行器：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_sota_agents_hy4.py`
  3. 16 题分层诊断消融辅助脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/conference-submission/scripts/run_acl2027_ablations.py`

---

### 实验 7：跨底座大模型（`HY3` vs. `HY4`）五大智能体范式扩展实验（对应论文第 6.1 节与附录 C 表 10 `tab:hy3_scaling`）
- **实验内容**：在 `OSWorld-Verified-50`（$N=50$，单容器 $K=1$，模拟用户与隔离评测器恒定固定为 `HY4`）上，将 `OSWorld-ScreenAgent`、`Anthropic Claude Code`、`基础 Bash 循环 A0`、`StateAct` 与 `Zen` 的底层模型由 `HY4` 切换为轻量同源模型 `HY3`（共 $5 \times 2 \times 50 = 500$ 回合配对比较）。
- **对应实验代码文件**：
  1. 支持 `--model {hy4,hy3}`（Actor 切换模型、Judge 锁定 `HY4`）的多范式跨底座受控评测脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/run_clean_ceteris_paribus_hy4.py`
  2. 跨底座配对显著性与词元统计聚合脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark/scripts/compute_clean_v2_stats.py`

---

### 实验 8：原生纯终端代码与网页环境边界评测——`MiniWoB++`、`SWE-bench Verified`、`SWE-Skills-Bench`、`Terminal-Bench 2.0` 与 `SkillsBench`（对应论文附录 A 表 7 与附录 C 适用范围说明）
- **实验内容**：检验在默认环境本身已是纯文本终端或代码仓库补丁、无桌面二进制内部状态断层时的性能边界（`MiniWoB++` 128 环境 `66.41%`、`SWE-bench Verified` 500 题 `56.60%`、`Terminal-Bench 2.0` 89 题 `43.82%`、`SkillsBench` 87 题 `32.18% -> 47.13%`）。
- **对应实验代码文件**：
  1. `MiniWoB++`（128 环境）与 `SWE-bench Verified`（500 题）评测脚本与隔离适配器/评测器：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_full_benchmarks_dsh_hy4.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/adapters/swebench/adapter.py`
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/judges/swebench/judge.py`
  2. `Terminal-Bench 2.0`（89 题）与 `SkillsBench`（87 题配对）后置挂载验证脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_tb2_and_skillsbench.py`
  3. `SWE-Skills-Bench`（98 仓库技能配对）后置测试评测脚本：
     - `/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/benchmarks/scripts/benchmarks/run_swe_skills_bench.py`
