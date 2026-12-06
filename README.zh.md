# Deepseek-Harness-Zen（中文说明）

[English](README.md) | [2026 主流基准最新 SOTA 基线库](docs/sota-baselines-2026.json)

**Deepseek-Harness-Zen** 是基于 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 深度优化构建的**长视界多模态智能体与自带无头工具/执行环境套件**。项目完全聚焦于**智能体架构、附带领域工具链与无 GUI 容器执行环境的协同优化**：通过将高并发多模态/推理模型（**HY4**、本地或云端 **Qwen** 系列模型）与持久化无头浏览器、OOXML/LibreOffice UNO 精确文档引擎、交互式 PDF 表单引擎、零回合跨源侦察、抗压缩事实钉固、动态消息监测以及多候选实时容器验证微修机制深度融合，在保持公认评测基准任务、环境、未修改验证器与官方指标完全一致的前提下，逼近并超越前沿商业大模型 + GUI 视觉智能体（尤其是在长程复杂基准 **OSWorld 2.0** 与 **OSWorld-Verified** 上）。

---

## 核心特性

1. **Cordis 插件体系 + 长视界多模态执行引擎（`packages/zen/zen-tools` + `zen/agent/`）**：
   - 完整继承 `deepseek-harness` 插件化底座，新增 `@deepseek-ai/dsh-zen-tools` 插件与 `zen` 高视界多模态代理运行器。
   - 原生支持 **HY4** 与 **Qwen**（`qwen4-max` 及本地 vLLM / SGLang OpenAI 兼容接口），支持单回合批量并发工具调用与 145k 词元滚动上下文压缩。
2. **零回合自动环境与跨源服务侦察（Phase-0 Auto-Recon）**：
   - 在首轮推理前自动扫描工作区目录、本地邮箱、`/etc/hosts` 自托管 Web 应用与已认证浏览器会话，解决隐式状态推断与多源冲突消解难题。
3. **抗上下文压缩的约束与实体钉固（`pin_fact` + `update_plan`）**：
   - 将跨源核实的数值、账号规则与多条目进度清单持久钉固于上下文头部，在 180+ 轮超长任务中零遗忘。
4. **自带无 GUI 领域工具链（`zen-ctl` & `zen/tools/`）**：
   - **持久化 Chromium 会话（`browserd`）**：支持 CDP `:9222`/`:1337`、穿透 `chrome://` Shadow-DOM 与同源 `<iframe>`、`eager` 加载容错、外部 `Preferences`/`Bookmarks` 增量同步及关闭标签恢复。
   - **高精度 Office / LibreOffice UNO / PDF 表单工具**：遵循 ECMA-376 样式继承规范，自动调用无头 LibreOffice Calc 刷新 `.xlsx` 公式缓存，原生填充 PDF `AcroForm` 交互式表单控件。
   - **带坐标标尺的多模态视觉校验（`view_image --grid`）**：支持网页、虚拟显示 `:99`、幻灯片、文档、表格、PDF、SVG 的高 DPI 渲染及非侵入式 10% 像素坐标网格叠加。
   - **外部工作区无痕快照（`zen-ctl tx`）与无头 VS Code CLI（`code`）**：不向待测工程注入 `.git` 即可秒级保存与回滚目录状态。
5. **提交前动态环境监测器与多候选实时容器交叉验证微修（`zen/agent/ensemble.py`）**：
   - 提交前自动核查 `.xlsx` 未缓存公式、空文件、未退出桌面应用的配置锁、网页表单提交状态及任务中途新到达的邮件/群聊消息。
   - 支持并行运行多个独立候选容器，由多模态高级验证器（Senior Multimodal Verifier）在不接触任何评测器（100% Judge-Blind）的前提下横向比对实时容器状态并进行微修定稿。

---

## 快速开始

```bash
# 1. 构建独立无头执行环境镜像
docker build -t deepseek-harness-zen:latest -f docker/Dockerfile .

# 2. 启动隔离执行容器
docker run -d --name zen-sandbox --shm-size 1g deepseek-harness-zen:latest sleep infinity

# 3. 使用 HY4 或 Qwen 模型运行 Deepseek-Harness-Zen
export ZEN_BASE_URL="https://tokenlink.woa.com/openapi/v1"
export ZEN_API_KEY="<your-api-key>"
./zen/bin/zen run --container zen-sandbox --model hy4 -p "检查 /workspace 下的数据表并生成汇总报告 /workspace/summary.xlsx"
```
