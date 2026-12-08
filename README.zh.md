# Deepseek-Harness-Zen（中文说明）

[English](README.md) | [2026 主流基准最新 SOTA 基线库](docs/sota-baselines-2026.json)

**Deepseek-Harness-Zen（`DSH-Zen v1.0.0`）** 是基于 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 构建的通用 **Zen 符号语言智能体适应框架** 全栈实现。针对现有“以人为中心”的计算机任务环境（视觉像素交互、扁平二进制文档封装、交互式阻塞会话、无界输出流与不可逆副作用）对智能体符号推理能力的结构性限制，**Zen** 通过五大通用运行时模块——**`ZenFS`**、**`ZenPager`**、**`ZenWorkspace`**、**`ZenExecutor`** 与 **`ZenGuard`**——对任务环境进行符号化投射与契约化守卫，使 **HY4**、**HY3** 及本地/云端 **Qwen** 系列模型能够高效、稳健地完成跨应用办公、Web 交互、文档/PDF 处理、数据分析与软件工程长程任务。

---

## Zen 五大通用架构模块

1. **`ZenFS` —— 结构化文档、办公套件、交互式 PDF 与数据库符号投射（`zen/tools/capabilities/`）**：
   - 原生结构化检视与无损编辑 `.docx`、`.xlsx`、`.pptx`、`.ods`/`.odt`/`.odp`、PDF `AcroForm` 交互式表单控件、`.ics`/`.eml`/`mbox` 及 SQLite/CSV；遵循 ECMA-376 样式继承规范，并通过隔离配置目录自动调用无头 LibreOffice Calc 刷新 `.xlsx` 公式缓存。
2. **`ZenPager` —— 有界分页观测与抗压缩长程记忆锚定（`zen/tools/pager.py`, `zen/agent/runner.py`）**：
   - 支持输出流分页摘要、历史工具输出滑动裁剪、65k 词元主动上下文折叠，以及跨源关键约束（`pin_fact`）与计划清单（`update_plan`）在 200+ 步长程执行中的原样重注入与步数/时间双轴落盘预警。
3. **`ZenWorkspace` —— 工作区外部无痕快照与桌面持久化协同（`zen/tools/tx_ops.py`, `zen/agent/recon.py`）**：
   - 提供零 `.git` 污染的内容寻址快照与原子回滚（`zen-ctl tx`）、零回合环境自动侦察，以及对持有内存态配置或 SQLite `-wal` 锁的桌面应用（`GIMP`、`VLC`、`Thunderbird`、`Zotero`）的安全落盘检查。
4. **`ZenExecutor` —— 非阻塞持久化浏览器与按需多模态视觉校验（`zen/tools/browserd.py`, `displayd.py`）**：
   - 持久化 Chromium 会话（`web://active`，CDP `:9222`/`:1337`）支持穿透 `chrome://` Shadow-DOM 与同源 `<iframe>`、免重启完整保留 `sessionStorage`/`localStorage` 与单页应用（SPA）内存态 DOM、软件 `WebGL 2.0` 及 JS 弹窗自动排空，并配合 `view_image --grid` 按需进行高 DPI 双标尺视觉校验。
5. **`ZenGuard` —— 提交前动态守卫、可执行契约审计与多候选交叉合成（`zen/agent/ensemble.py`）**：
   - 提交前自动核验 `.xlsx` 公式缓存、OOXML 归档完整性、SQLite WAL 检查点、前台标签页状态与 `ask_user` 权威澄清指令，支持单容器独立上下文复核（`zen run --verify`）及 `K` 路跨模型候选容器实时对比与微修合成。

---

## 快速开始

```bash
# 1. 构建独立无头执行环境镜像
docker build -t deepseek-harness-zen:latest -f docker/Dockerfile .

# 2. 启动隔离执行容器
docker run -d --name zen-sandbox --shm-size 1g deepseek-harness-zen:latest sleep infinity

# 3. 使用 HY4 / HY3 / Qwen 模型运行 Deepseek-Harness-Zen（可选开启 --verify 独立契约终审）
export ZEN_BASE_URL="https://tokenlink.woa.com/openapi/v1"
export ZEN_API_KEY="<your-api-key>"
./zen/bin/zen run --container zen-sandbox --model hy4 --verify -p "检查 /workspace 下的数据表并生成汇总报告 /workspace/summary.xlsx"
```
