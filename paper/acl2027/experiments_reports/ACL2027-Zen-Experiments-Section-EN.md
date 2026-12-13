# 4 Experimental Setup

### Benchmarks and Unbiased Controlled Subsets
To test how human-centric computer environments constrain symbolic-language agents and how effectively Zen resolves these bottlenecks, we evaluate across three primary suites and four external office and desktop suites:
1. Long-horizon multi-application workflows: `OSWorld 2.0` (Yuan et al., 2026; 108 multi-app workflows with 15--35 grading checkpoints, interactive `ask_user` clarification where omitted user preferences must be queried from a simulated user, and infeasible-task detection; reporting both Binary full completion and Partial sub-goal scores) and `OSWorld-Verified` (Xie et al., 2024, NeurIPS 2024 Spotlight; 369 desktop tasks across 10 domains, 361 in the official split excluding 8 tasks blocked on external Google Drive OAuth accounts).
2. Cross-modal bottleneck diagnostic suite: `GCBench` (originally `GUI-vs-CLI`, Zhou et al., 2026; 440 matched desktop and web tasks across 18 applications and 12 workflow families comparing screen-visual agents against pre-built `CLI-Anything` command skills).
3. Zero-modification external generalization suites: `OfficeBench` (300 cross-app office tasks, Wang et al., 2024b), `OfficeWorld` (180 tasks), `SpreadsheetBench Verified` (400 real-world spreadsheet tasks, Ma et al., 2024, NeurIPS 2024), and `OpenComputer` (900 desktop tasks).

Because running eight external agent frameworks across 477 full desktop VMs under identical API conditions is prohibitively expensive, we construct two zero-cherry-picking deterministic subsets: (a) `OSWorld-Verified-50` (the alphabetically first 5 executable task UUIDs per domain across all 10 official domains, $N=50$, 600 s cap) and (b) `OSWorld-2.0-Sys36` (exact 1-in-3 systematic sample `003, 006, ..., 108`, $N=36$, keeping 2 real-time visual tasks `033, 048` scored as 0.0, 1,800 s cap).

### Controlled Models, Container Decontamination, and Two-Track Baselines
First, we compare against published peer-reviewed frameworks and official leaderboard systems using proprietary frontier models: `OS-Symphony` (ACL 2026 Main, `GPT-5 + UI-TARS`), `OSWorld-MCP` (ICLR 2026 Main, 158 manual tools, `Claude-4-Sonnet`), `Agent S3` (best-of-10 trajectory sampling, `Opus 4.5 + GPT-5`), Salesforce AI Research's code-first `StateAct` (Yang et al., 2026b, `Claude Opus 4.8`), and frontier GUI agents (`Claude Opus 4.8 / Opus 5 / Opus 5 max`, `Seed1.8`, `GPT-5.4 / 5.5 / 5.6 Sol`, `MiniMax M3.1`, `Qwen 3.7-Plus`).
Second, in controlled comparisons, all agents share the exact same general-purpose multimodal reasoning model `HY4` via a unified API (plus lighter companion model `HY3` from the same family for cross-backbone scaling, while keeping the simulated user and isolated judge pinned to `HY4`). Prior to any external baseline run, an automated decontamination check physically removes all Zen binaries, daemons, and docs from the container. Under equal wall-clock caps (80/180 main-turn caps), we compare Zen head-to-head against seven high-impact SOTA frameworks: `OSWorld-ScreenAgent` (pure `pyautogui` GUI, Xie et al., 2024), `OS-Symphony / Agent-S2` (40 visual reflection/OCR turns + 12-step `CodeAgent` delegates, Yang et al., 2026a; Agashe et al., 2025), `StateAct` (code-first state actions + fresh-context GUI/web subagents + narration-blind finish gate, Yang et al., 2026b), `mini-SWE-agent` (Yang et al., 2024), `OpenHands CodeAct` (Wang et al., 2025a, ICLR 2025), `OpenAI Codex CLI` (`v0.163.0`), and `Anthropic Claude Code` (`v2.1.332`).

### Fairness Protocol and Statistical Testing
All runs evaluate frozen `Zen` (`DSH-Zen v1.0.0` on open-source `DeepSeek-Harness`) under: (i) physical evaluator isolation (zero access to grading scripts or answers; unmodified upstream judges run post-episode with symmetric infeasible-task signaling), (ii) full denominators (retaining the 0.75% real-time visual tasks across all 3,599 audited tasks and external OAuth tasks scored as 0.0), and (iii) statistical rigor (10,000-resample bootstrap 95% CIs, exact two-sided paired McNemar $p$-values for binary completion, and 50,000-draw paired permutation $p$-values for continuous partial scores).

---

# 5 Main Results

### 5.1 Full-Benchmark Results: OSWorld 2.0 and OSWorld-Verified

Table 1 situates `Zen` against both an unadapted shell on the same model and published or leaderboard systems using proprietary frontier models.

| System / Agent Framework | Environment Interaction Mode | Foundation Model | OSWorld-Ver. (%) | OSW 2.0 Bin. (%) | OSW 2.0 Part. (%) |
| :--- | :--- | :--- | :---: | :---: | :---: |
| OSWorld-MCP (ICLR 2026) | Screen GUI + 158 Manual App Tools | Claude-4-Sonnet | 49.50 | -- | -- |
| OS-Symphony (ACL 2026) | Screen GUI + Reflection + Search + Code | GPT-5 + UI-TARS | 65.84 | -- | -- |
| Agent S3 (Best-of-10, Simular) | Multi-Trajectory GUI + Code Hybrid | Opus 4.5 + GPT-5 | 72.58 | -- | -- |
| Qwen 3.7-Plus (Official GUI) | Human-Centric Screen Pixels | Qwen 3.7-Plus | 73.30 | 2.80 | 21.50 |
| GPT-5.4 / GPT-5.5 (Official GUI) | Human-Centric Screen Pixels | GPT-5.4 / 5.5 | 75.00 | 13.00 | 49.50 |
| Claude Opus 4.8 (OSW 2.0 Paper Best) | Human-Centric Screen Pixels | Claude Opus 4.8 | 77.30 | 20.60 | 54.80 |
| StateAct (Yang et al., 2026b) | Code-First + GUI/Web Subagents + Finish Gate | Claude Opus 4.8 | 78.40 | 26.90 | 61.60 |
| MiniMax M3.1 / GPT-5.6 Sol (v26.08) | End-to-End Screen GUI | M3.1 / GPT-5.6 | 75.19 / -- | 26.85 / 27.34 | 62.01 / 62.72 |
| Claude Opus 5 (Leaderboard v26.08.08) | End-to-End Screen GUI | Claude Opus 5 | -- | 31.43 | 68.31 |
| Seed1.8 / Claude Opus 5 max (v2.1)* | Proprietary Frontier GUI + Extended Thinking* | Seed1.8 / Opus 5 | -- / 83.39 | 31.90 / 44.33 | -- / 77.67 |
| Unadapted Shell (Same-Model Raw) | Standard Interactive Linux Shell | HY4 | 37.85 (37.85) | 20.37 (22/108) | 44.88 |
| Zen (Ours, Frozen v1.0.0) | Project-Anchor-Verify Closed-Loop Agent | HY4 / HY3 | 77.80 (76.11) | 31.48 (34/108) | 57.15 / 61.85 |

(Note: *Proprietary leaderboard entries without peer-reviewed agent papers; grader-evolved DarwinX reaches 44.44% using native benchmark graders directly as evolutionary fitness.)

Holding the foundation model fixed, `Zen` lifts `OSWorld 2.0` (108 tasks) binary completion over unadapted shell execution from 20.37% (22/108) to 31.48% (34/108) ($+11.11$ pp, exact paired McNemar $p = 9.2 	imes 10^-4$, 95% CI $[22.2\%, 40.7\%]$; 33.66% on 101 executable tasks) and raises partial sub-goal completion from 44.88% to 57.15% ($p = 2.4 	imes 10^-4$) and 61.85% ($p < 10^-4$), while lifting `OSWorld-Verified` from 37.85% to 77.80% (76.11% on all 369 tasks). Across published systems, `Zen` exceeds ACL 2026 `OS-Symphony` (65.84%) by $+11.96$ pp and ICLR 2026 `OSWorld-MCP` (49.50%) by $+28.30$ pp; on `OSWorld 2.0`, `Zen` beats `Claude Opus 4.8` GUI (20.60%) by $+10.88$ pp, code-first `StateAct + Claude Opus 4.8` (26.90%) by $+4.58$ pp, and `GPT-5.6 Sol` (27.34%), matching `Claude Opus 5 (v26.08.08)` (31.43%) and `Seed1.8` (31.90%).

---

### 5.2 Decontaminated Same-Backbone (Fixed HY4) Comparison Against Seven SOTA Agents

Because Table 1 pairs different agent scaffolds with different proprietary models, Table 2 holds all seven external frameworks strictly fixed to `HY4` inside sanitized containers (all token counts sum actor, subagent, and verifier tokens; $K$ denotes isolated workspace containers per task).

| Agent Framework (Fixed HY4) | Paradigm and Venue | Ver-50 Bin. (%) | Ver-50 Mean (%) | Ver-50 Tok | Sys36 Bin. (%) | Sys36 Part. (%) | Sys36 Tok | Paired $p$ (Ver50 / Sys36) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| OS-Symphony / Agent-S2 | GUI + Reflection + Code (ACL'26) | 42.00 (21/50) | 42.00 | 366.9K | 0.00 (0/36) | 0.63 | 1.06M | $6.0	imes 10^-6$ / $0.0020$ |
| OpenHands CodeAct | Bash + IPython + Editor (ICLR'25) | 42.00 (21/50) | 42.00 | 1,481.9K | 0.00 (0/36) | 3.23 | 12.39M | $6.0	imes 10^-6$ / $0.0020$ |
| OSWorld-ScreenAgent | Pure `pyautogui` GUI (NeurIPS'24) | 48.00 (24/50) | 48.00 | 309.3K | 0.00 (0/36) | 0.47 | 0.46M | $0.00012$ / $0.0020$ |
| mini-SWE-agent | Stateless Subshell Loop (NeurIPS'24) | 74.00 (37/50) | 76.85 | 644.4K | 8.33 (3/36) | 42.51 | 4.90M | $0.2266$ / $0.0156$ |
| OpenAI Codex CLI (v0.163.0) | Commercial Coding CLI (Sanitized) | 64.00 (32/50) | 66.85 | 757.8K | 25.00 (9/36) | 47.18 | 3.33M | $0.0213$ / $0.4453^\dagger$ |
| Anthropic Claude Code (v2.1.332) | Commercial Coding CLI (Sanitized) | 76.00 (38/50) | 78.84 | 780.2K | 19.44 (7/36) | 49.16 | 4.60M | $0.2188$ / $0.2500$ |
| StateAct (Yang et al., 2026b) | Code-First + Subagents + Gate ('26) | 84.00 (42/50) | 86.84 | 738.2K | 22.22 (8/36) | 43.33 | 3.36M | $1.0000$ / $0.0283^\dagger$ |
| Zen (Single-Container, $K=1$) | Closed-Loop / Substrate, Equal Budget | 84.00 (42/50) | 86.85 | 434.0K$^\S$ | 22.22 (8/36) | 52.28 | 3.17M | -- (Ref. $K=1$) |
| Zen (Two-Track Synthesis, $K=2$) | Parallel PAV + Clean Verify (Ours) | -- ($K=1$: 84.00) | -- | -- | 27.78 (10/36) | 53.16 | 3.11M/trk$^\ddagger$ | -- (Ref. $K=2$) |

(Note: $^\S$Guarded thread-tracked actor+verifier run achieves 82.00 (41/50) / 84.89% at 612.2K total tokens; on `Sys36`, $K=1$ reports `A2` (`Project+Anchor`, zero verifier calls; single- vs. two-container `Verify` in Table 5); $^\ddagger K=2$ runs two 3.11M-token rollout tracks plus ~0.5M synthesis tokens, ~6.7M total; $^\dagger$partial permutation $p$ where discordant binary pairs tie closely.)

Three findings stand out: (1) Visual and GUI-hybrid loops collapse on hundred-step conjunctive workflows without specialized proprietary GUI backbones (`ScreenAgent` 48.00% and `OS-Symphony / Agent-S2` 42.00% on `Ver-50`, both 0.00% binary on `Sys36`, $p = 0.0020$). (2) Unadapted coding terminals and ad-hoc code-first delegates degrade under hidden internal app states and log flooding (`mini-SWE-agent` drops from 74.00% to 8.33%; `OpenHands` balloons to 12.39M tokens/task at 0.00% / 3.23%; `StateAct` matches `Zen` on short `Ver-50` tasks at 84.00 (42/50) [738.2K tokens] yet drops to 43.33% partial [22.22 (8/36) binary] on `Sys36`, significantly below single-container `Zen` at 52.28%, $+8.95$ pp, $p = 0.0283$, and $K=2$ `Zen` at 53.16%, $p = 0.0506$). (3) `Zen` leads both suites efficiently, reaching 84.00 (42/50) on `Ver-50` with 17%--71% fewer tokens than coding CLIs and `StateAct`, and achieving 22.22 (8/36) / 52.28% at single-container $K=1$ (3.17M tokens) and 27.78% / 53.16% at $K=2$ on `Sys36`.

---

### 5.3 Resolving the GCBench Paradox and External Generalization

| System (Modality) | All (%) | Time (s) | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Sonnet 4.6 (Screen GUI) | 49.1 | 448.1 | 33.3 | 59.2 | 38.8 | 34.7 | 43.9 | 41.0 | 55.3 | 52.8 | 68.8 | 60.0 | 73.7 | 82.4 |
| Opus 4.7 (Screen GUI) | 55.9 | 454.8 | 41.2 | 65.3 | 46.9 | 40.8 | 48.8 | 48.7 | 60.5 | 55.6 | 75.0 | 70.0 | 84.2 | 88.2 |
| GPT-5.4 (Best Screen GUI) | 59.1 | 455.8 | 47.1 | 73.5 | 42.9 | 46.9 | 51.2 | 51.3 | 60.5 | 61.1 | 78.1 | 70.0 | 84.2 | 88.2 |
| Claude Code Opus 4.7 (Skill) | 24.3 | -- | 27.5 | 18.4 | 10.2 | 30.6 | 4.9 | 33.3 | 28.9 | 25.0 | 21.9 | 35.0 | 57.9 | 17.6 |
| Codex GPT-5.5 (Best Skill) | 48.2 | 362.0 | 54.9 | 42.9 | 22.4 | 67.3 | 9.8 | 64.1 | 60.5 | 47.2 | 46.9 | 50.0 | 100.0 | 35.3 |
| Patched Skill (Grader Bound)* | 69.3* | -- | 66.7 | 81.6 | 81.6 | 73.5 | 48.8 | 56.4 | 86.8 | 41.7 | 65.6 | 95.0 | 100.0 | 35.3 |
| Zen (Ours, Unpatched) | 66.1 | 227.9 | 60.8 | 44.9 | 53.1 | 67.3 | 75.6 | 82.1 | 55.3 | 58.3 | 78.1 | 100.0 | 94.7 | 64.7 |

On `GCBench`, unpatched `Zen` achieves 66.14% (291/440, 95% CI $[61.59\%, 70.45\%]$), beating skill-based `Codex + GPT-5.5` (48.2%) and screen-visual `GPT-5.4` (59.1%) in half the time (227.9 s vs. 455.8 s), and surpassing even the grader-patched skill bound (69.3%*) on Documents (82.1%), Spreadsheets (58.3%), Presentations (78.1%), Graphics (75.6%), Communication (100.0%), and Web (64.7%).

| External Benchmark | Tasks | Representative Public Baseline | Zen (Ours, Full Denominator) |
| :--- | :---: | :--- | :--- |
| OfficeBench | 300 | GPT-4o OfficeBench Agent: 47.00% | 62.67% (188/300, $+15.67$ pp) |
| OfficeWorld | 180 | AutoGLM-OS-9B (Online RL): 48.10% | 73.33% (132/180, $+25.23$ pp) |
| SpreadsheetBench Verified | 400 | GPT-4o ReAct: 45.50% / v2 mini-SWE: 70.04% | 72.50% (290/400, $+27.00$ pp) |
| OpenComputer | 900 | Kimi-K2.6 GUI: 58.8% / Sonnet 4.6: 64.4% | 63.78% (574/900, Reward 76.61%) |

---

# 6 Ablation and Analysis

### 6.1 Stage-Wise Ablation, Outer-Tool Boundary, and Cross-Model (HY3 vs. HY4) Scaling

| Controlled Setting (OSWorld-2.0-Sys36, Fixed HY4) | Scale | Binary (%) | Partial (%) | Mean Tokens |
| :--- | :---: | :---: | :---: | :---: |
| Claude Code (Vanilla, Sanitized) | $K=1$ | 19.44 (7/36) | 49.16 | 4.60M |
| Claude Code + Zen Outer Tools (No Inner Anchor / Verify) | $K=1$ | 19.44 (7/36) | 44.24 | 4.65M |
| OpenAI Codex CLI (Vanilla, Sanitized) | $K=1$ | 25.00 (9/36) | 47.18 | 3.33M |
| OpenAI Codex CLI + Zen Outer Tools (No Inner Anchor / Verify) | $K=1$ | 16.67 (6/36) | 46.47 | 3.50M |
| A0: Unadapted Raw Shell | $K=1$ | 19.44 (7/36) | 42.01 | 3.02M |
| A1: + Step 1 Project (State Mapping) | $K=1$ | 19.44 (7/36) | 45.03 | 3.23M |
| A2: + Step 2 Anchor (Retention & Lifecycle Sync) | $K=1$ | 22.22 (8/36) | 52.28 | 3.17M |
| A3a: + Step 3 Verify (Unguarded Split, 1200+600s) | $K=1$ | 19.44 (7/36) | 44.56 | 3.20M |
| A3b: + Step 3 Verify (Guarded In-Loop Full Budget) | $K=1$ | 16.67 (6/36) | 46.87 | 3.48M |
| A3c: Zen Full (+ Step 3 Verify Two-Track Synthesis) | $K=2$ | 27.78 (10/36) | 53.16 | 3.11M/trk |

| Agent Paradigm (OSWorld-Verified-50, Sanitized $K=1$) | Interaction Mode | HY3 Bin. (%) | HY3 Mean (%) | HY4 Bin. (%) | HY4 Mean (%) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-ScreenAgent | Pure `pyautogui` GUI | 38.00 (19/50) | 38.00 | 48.00 (24/50) | 48.00 |
| Anthropic Claude Code (v2.1.332) | Commercial Coding CLI | 66.00 (33/50) | 68.84 | 76.00 (38/50) | 78.84 |
| Bash-Only Loop (`A0`, Sanitized) | Paginated Interactive Bash Loop | 70.00 (35/50) | 72.87 | 72.00 (36/50) | 74.85 |
| StateAct (Yang et al., 2026b) | Code-First + Subagents + Gate | 70.00 (35/50) | 72.85 | 84.00 (42/50) | 86.84 |
| Zen (Single-Container, $K=1$, Ours) | Closed-Loop PAV | 76.00 (38/50) | 78.84 | 82.00 (41/50) / 84.00 | 84.89 / 86.85 |

1. Cumulative contribution of Project and Anchor (`A0 -> A1 -> A2`): Project (`A1`) lifts partial score from 42.01% to 45.03%, and Anchor (`A2`) raises single-container completion to 22.22% binary and 52.28% partial ($+10.27$ pp over `A0`, paired permutation $p = 0.0186$).
2. Single- vs. two-container verification (`A3a/b/c`): While single-container Python `assert` verification works reliably on short `Ver-50` tasks (82.00%--84.00%), on 30-checkpoint `Sys36` workflows single-trajectory self-auditing without a second reference container (`A3a`: 44.56% partial; `A3b`: 46.87% partial at 3.48M full tokens) causes single-trajectory over-editing of satisfied sub-goals; pairing verification with $K=2$ candidates (`A3c`) reaches 27.78% binary / 53.16% partial ($+11.15$ pp, $p = 0.0210$).
3. Outer-tool boundary and cross-backbone transfer: Mounting outer `zen_ctl` docs onto closed-source `Claude Code` (44.24%) and `Codex CLI` (46.47%) without inner `Anchor` or `Verify` adds tool text into unpruned 3.50M--4.65M contexts; conversely, swapping `HY4` for smaller `HY3` across five paradigms preserves `Zen`'s lead (76.00 (38/50) binary / 78.84% mean at 378.5K full tokens on `HY3`), matching `Claude Code + HY4` (76.00% / 78.84%, 780.2K tokens) at under half the token cost.

---

### 6.2 End-to-End Walkthrough and Residual Error Strata

To see how all three stages interact within one task, travel reimbursement workflow `T034` checks 32 predicates across local policy documents, a multi-page web form, and an ambiguous rule: unadapted preference syncing restarted Chromium and wiped `window.sessionStorage` (0.0000); Project's $\mathcal{F}_{	ext{user}}$ delta filter kept the live session while Anchor retained policy thresholds to reach 0.9688 (31/32), and Verify merged the `ask_user` clarification to reach 1.0000. Across all 108 `OSWorld 2.0` tasks, `Zen` passes 34 (31.5%) at 1.00 and scores $[0.70, 1.00)$ on 28 (25.9%), leaving fine visual-geometric precision as the primary headroom for stronger backbones.
