# 4 Experimental Setup

### Benchmarks and Deterministic Controlled Subsets
We evaluate across three primary suites and four external suites:
1. Long-horizon multi-application workflows: `OSWorld 2.0` (Yuan et al., 2026; 108 multi-app workflows with 15--35 checkpoints, `ask_user` clarification, and infeasible-task detection; reporting Binary and Partial scores) and `OSWorld-Verified` (Xie et al., 2024; 369 tasks across 10 domains, 361 in the official split excluding 8 external Google Drive OAuth tasks).
2. Cross-modal diagnostic suite: `GCBench` (Zhou et al., 2026; 440 matched tasks across 18 applications and 12 workflows).
3. External substrate transfer suites: `OfficeBench` (300, Wang et al., 2024b), `OfficeWorld` (180), `SpreadsheetBench Verified` (400, Ma et al., 2024), and `OpenComputer` (900, Wei et al., 2026, sharing 414 task IDs with `GCBench`: 15 identical spec hashes + 399 variants; across all 3,599 official task instances from 12 suites, rule-based screening flags 27 tasks with explicit continuous real-time visual/X11/canvas loops, i.e., exactly 0.75% of official instances and 0.85% of 3,185 merged IDs).

On frozen container image `sha256:8eb8192c1cb1`, controlled same-model comparisons use two deterministic subsets: `OSWorld-Verified-50` (first 5 eligible entries in official catalog order per domain across all 10 domains, $N=50$, 600 s cap) and separately run `OSWorld-2.0-Sys36` (exact 1-in-3 sample `003, 006, ..., 108`, $N=36$; tasks `033` and `048` could not run in our CPU-only Xvfb containers due to OpenGL/WebGL dependencies and are scored 0.0 across all 15 arms, so $\times 36/34$ converts to $N=34$ executed rates). Across all 32 controlled groups, this totals 1390 task-configuration combinations (1360 evaluated runs + 30 symmetric blocked slots).

### Fixed Actor Model, Per-Group Caps, and Statistical Protocol
Controlled runs fix the actor (plus `HY3` in cross-backbone tests), simulated user, and isolated grader to `HY4` inside decontaminated containers. Five external baselines use local implementations adapted to our unified API and container environment (marked *): `OSWorld-ScreenAgent*`, `OS-Symphony / Agent-S2*`, `StateAct*`, `OpenHands CodeAct*`, and `mini-SWE-agent*`, alongside official CLI clients `OpenAI Codex CLI v0.163.0` and `Anthropic Claude Code v2.1.332`. Grading runs post-episode in unmodified upstream judges (`bool(passed)`), reporting 10,000-draw paired bootstrap 95% CIs, exact two-sided McNemar $p$-values, 50,000-draw paired permutation $p$-values, and Holm-Bonferroni corrections bound to reference arm `A2`.

---

# 5 Main Results

### 5.1 Full-Benchmark System Archives: OSWorld 2.0 and OSWorld-Verified

| System / Archival Configuration | Interaction Mode & Runtime Cap | Actor Model | OSW-Ver. Bin. (%) | OSW-Ver. Mean (%) | OSW 2.0 Bin. (%) | OSW 2.0 Part. (%) |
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
| DSH + Tool Middleware (Baseline Archive) | Structured-Tool Bridge via DSH (600 s cap) | HY4 | 36.57 (35.77) | 38.69 (37.85) | 6.48 (7/108) | 9.26 |
| Zen Historical Mixed Archive† | Multi-Config Runtime (1/2/3-Way & Audit) | HY4 + Qwen tags† | 73.41 (71.82) | 76.69 (75.03) | -- | -- |
| Zen Early Single-Workspace ($K=1$) | Single Workspace + Pre-Exit Audit (2,100 s) | HY4 | -- | -- | 20.37 (22/108) | 44.88 |
| Zen Multi-Candidate (up to $K=2$)‡ | Parallel PAV + Fresh-Context Verify | HY4 | -- | -- | 22.22 (24/108) | 47.23 |

Table 1 separates Binary and Mean/Partial metrics (matching Yang et al., 2026b, Table 4c). Tool logs confirm our historical `DeepSeek-Harness` baseline ran in `middleware` mode with structured tools active (84/96 evaluated `OSWorld 2.0` tasks, 558 calls; 79/96 timeouts under 600 s), completing 7/108 (6.48%; partial 9.26%). Our early single-workspace runtime with pre-exit auditing (2,100 s default cap, 68/101 non-empty `auditor_verdict`) reaches 22/108 (20.37%; partial 44.88%, 15:0 wins vs. middleware, $p = 0.00006$), and Zen with up to $K=2$ candidates reaches 24/108 (22.22%; 23.76% on 101 executed tasks; partial 47.23%, 17:0 wins, $p = 0.000015$; all 10 previously non-`HY4` tasks re-evaluated with pre-judge `selection.json`), exceeding `GPT-5.4/5.5` (13.00%) and `Claude Opus 4.8` GUI (20.60%). Common 96-task passes are 7, 22, and 24; adjacent $K\le 2$ (24/108) vs. early single-workspace (22/108) is 4 wins vs. 2 losses (binary $p = 0.6875$, partial $+2.36$ pp, 95% CI $[-2.46, +7.49]$ pp, permutation $p = 0.3534$). On `OSWorld-Verified` (361 tasks), our historical mixed archive (sum 276.84, 69/369 Qwen-tagged labels) reaches 73.41% binary and 76.69% mean.

---

### 5.2 Controlled Same-Model Comparison Against Seven Agent Designs

| Agent Framework (Fixed HY4) | Implementation / Venue | Ver50 Bin. | V50 Mean | V50 Tok | V50 $p$ | Sys36 Bin. | S36 Part. | S36 Tok | S36 $p$ (Bin / Part) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| OS-Symphony / Agent-S2* (Local) | GUI + Reflect + Code (ACL'26) | 42.00 (21/50) | 42.00 | 366.9K | $0.0001$ | 0.00 (0/36) | 0.63 | 1.12M | $0.0078$ / $<10^{-4}$ |
| OpenHands CodeAct* (Local) | Bash + IPython + Editor (ICLR'25) | 42.00 (21/50) | 42.00 | 1481.9K | $0.0003$ | 0.00 (0/36) | 3.23 | 13.12M | $0.0078$ / $<10^{-4}$ |
| OSWorld-ScreenAgent* (Local) | Pure pyautogui (NeurIPS'24) | 48.00 (24/50) | 48.00 | 309.3K | $0.0003$ | 0.00 (0/36) | 0.47 | 0.49M | $0.0078$ / $<10^{-4}$ |
| mini-SWE-agent* (Local) | Stateless Subshell (NeurIPS'24) | 74.00 (37/50) | 76.85 | 644.4K | $0.7905$ | 8.33 (3/36) | 42.51 | 5.19M | $0.0625$ / $0.1372$ |
| OpenAI Codex CLI (v0.163.0) | Official CLI Client (Sanitized) | 64.00 (32/50) | 66.85 | 823.7K^◊ | $0.1435$ | 25.00 (9/36) | 47.18 | 5.70M^◊ | $1.0000$ / $0.4671$ |
| Anthropic Claude Code (v2.1.332) | Official CLI Client (Sanitized) | 76.00 (38/50) | 78.84 | 812.7K^◊ | $1.0000$ | 19.44 (7/36) | 49.16 | 6.37M^◊ | $1.0000$ / $0.5860$ |
| StateAct* (Local, Yang et al., 2026b) | Code-First + Subagents + Gate | 84.00 (42/50) | 86.84 | 738.2K | $0.5488$ | 22.22 (8/36) | 43.33 | 3.56M | $1.0000$ / $0.0283$ |
| Zen ($K=1$, Project+Anchor `A2`) | Single-Workspace Substrate (Ref.) | 78.00 (39/50) | 80.85 | 525.2K | -- (Ref.) | 22.22 (8/36) | 52.28 | 3.36M | -- (Ref.) |
| Zen ($K=1$, Split Verify `A3a`) | Single-Workspace Split Budget§ | 84.00 (42/50) | 86.85 | 434.0K§ | $0.3750$ | 16.67 (6/36) | 44.56 | 3.39M§ | $0.7266$ / $0.2030$ |
| Zen ($K=1$, Guarded PAV `A3b`) | Single-Workspace Guarded Verify | 82.00 (41/50) | 84.89 | 612.2K | $0.6875$ | 16.67 (6/36) | 46.87 | 3.68M | $0.6875$ / $0.3545$ |
| Zen ($K=2$, Two-Track PAV `A3c`) | Two-Candidate Parallel + Verify‡ | -- | -- | -- | -- | 27.78 (10/36) | 53.16 | 3.11M‡ | $0.6875$ / $0.8801$ |

Binding all tests to single-workspace reference `A2` (`^◊` metered mean over non-zero CLI telemetry runs): (1) Visual and hybrid loops trail `A2` on `Ver-50` (8-arm binary Holm $p_{\text{Holm}} \le 0.0019$) and score 0/36 binary on `Sys36` (raw binary $p=0.0078$, 8-arm binary $p_{\text{Holm}}=0.0625$, partial permutation $p_{\text{Holm}}=0.00016$). (2) On `Ver-50`, `StateAct*` (84.00%) ties `Zen A3a` (84.00%) and slightly leads `A2` (78.00%, $p=0.5488$); on 30-checkpoint `Sys36`, `A2` ties `StateAct*` on binary completion (8/36 each, $p=1.0000$) while achieving higher partial credit (52.28% vs. 43.33%, $+8.95$ pp, paired 95% CI [+2.01, +17.68] pp, unadjusted permutation $p=0.0283$, 8-arm Holm $p_{\text{Holm}}=0.1131$). Separately run `A3c` reaches 10/36 (27.78% / 53.16%; vs. 7/36 [19.44%] / 40.93% when slicing the 108-task archive on the same 36 IDs).

---

### 5.3 Expanded Action Space on GCBench and External Substrate Transfer

| System / Action Setting | All (%) | Time(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Claude Sonnet 4.6 (Screen GUI) | 49.1 | 245.4 | 43.1 | 69.4 | 34.7 | 63.3 | 56.1 | 25.6 | 50.0 | 33.3 | 34.4 | 45.0 | 84.2 | 70.6 |
| Claude Opus 4.7 (Screen GUI) | 55.9 | 346.4 | 37.3 | 81.6 | 34.7 | 59.2 | 70.7 | 53.9 | 55.3 | 63.9 | 56.3 | 15.0 | 73.7 | 70.6 |
| GPT-5.4 (Best Screen GUI) | 59.1 | 455.8 | 47.1 | 73.5 | 42.9 | 46.9 | 51.2 | 51.3 | 60.5 | 61.1 | 78.1 | 70.0 | 84.2 | 88.2 |
| Claude Code Opus 4.7 (CLI Skill) | 24.3 | 248.8 | 41.2 | 20.4 | 8.2 | 36.7 | 17.1 | 12.8 | 39.5 | 5.6 | 15.6 | 0.0 | 100.0 | 5.9 |
| Codex GPT-5.5 (Best CLI Skill) | 48.2 | 188.1 | 54.9 | 42.9 | 22.4 | 67.3 | 9.8 | 64.1 | 60.5 | 47.2 | 46.9 | 50.0 | 100.0 | 35.3 |
| Grader-Patched Skill Reference* | 69.3* | 162.6 | 66.7 | 81.6 | 81.6 | 73.5 | 48.8 | 56.4 | 86.8 | 41.7 | 65.6 | 95.0 | 100.0 | 35.3 |
| Zen Project Substrate (DSH+MW, HY4) | 66.1 | 227.9 | 60.8 | 44.9 | 53.1 | 67.3 | 75.6 | 82.1 | 55.3 | 58.3 | 78.1 | 100.0 | 94.7 | 64.7 |

Table 3 transcribes published GUI and skill-restricted CLI rows directly from Zhou et al. (2026) Tables 1 & 3. Expanding the action space to Zen's `Project` structured substrates plus general scripting via `DeepSeek-Harness` middleware (420 s cap, 282/440 tasks invoking structured substrate tools, without `pin_fact` or `Verify`) reaches 66.14% (291/440, 95% CI $[61.59\%, 70.45\%]$; 224/440 = 50.91% if 179/440 actor timeouts are zeroed), transferring across four external suites:

| External Benchmark | Tasks | Representative Public Baseline | Zen Project Substrate (DSH+MW, HY4) |
| :--- | :---: | :--- | :--- |
| OfficeBench | 300 | GPT-4o OfficeBench Agent: 47.00% | 62.67% (188/300; 281/299 tool-active) |
| OfficeWorld | 180 | AutoGLM-OS-9B (Online RL): 48.10% | 73.33% (132/180; 122/163 tool-active) |
| SpreadsheetBench Verified | 400 | GPT-4o ReAct: 45.50% / v2 mini-SWE: 70.04% | 72.50% (290/400; 392/400 tool-active) |
| OpenComputer | 900 | Kimi-K2.6 GUI: 58.8% / Sonnet 4.6: 64.4% | 63.78% (574/900, Reward 76.61%; 59.26% on 486 non-shared) |

---

# 6 Configuration Ablation and Mechanism Analysis

### 6.1 Disentangling Tools, Retention, Verification Scheduling, and Cross-Model Scaling

| Configuration (Fixed HY4) | Scale | Ver-50 Bin. | Ver-50 Mean | Ver-50 Tok | Sys36 Bin. | Sys36 Part. | Sys36 Tok |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Claude Code (Vanilla, 0/34 `zen_ctl`) | $K=1$ | 76.00 (38/50) | 78.84 | 812.7K^◊ | 19.44 (7/36) | 49.16 | 6.37M^◊ |
| Claude Code + Zen Outer (33/34 `zen_ctl`) | $K=1$ | -- | -- | -- | 19.44 (7/36) | 44.24 | 6.70M^◊ |
| OpenAI Codex CLI (Vanilla, 0/34 `zen_ctl`) | $K=1$ | 64.00 (32/50) | 66.85 | 823.7K^◊ | 25.00 (9/36) | 47.18 | 5.70M^◊ |
| OpenAI Codex CLI + Zen Outer (34/34 `zen_ctl`) | $K=1$ | -- | -- | -- | 16.67 (6/36) | 46.47 | 6.30M^◊ |
| A0: Bounded Raw Shell | $K=1$ | 72.00 (36/50) | 74.85 | 633.7K | 19.44 (7/36) | 42.01 | 3.20M |
| A1: + Project Tools & Prompt | $K=1$ | 82.00 (41/50) | 84.85 | 453.6K | 19.44 (7/36) | 45.03 | 3.42M |
| A2: + Anchor Store & Initial Scan | $K=1$ | 78.00 (39/50) | 80.85 | 525.2K | 22.22 (8/36) | 52.28 | 3.36M |
| A3a: + Verify Split (1200+600 s)§ | $K=1$ | 84.00 (42/50) | 86.85 | 434.0K§ | 16.67 (6/36) | 44.56 | 3.39M§ |
| A3b: + Verify Guarded | $K=1$ | 82.00 (41/50) | 84.89 | 612.2K | 16.67 (6/36) | 46.87 | 3.68M |
| A3c: + Verify Two-Candidate (2x Rollout) | $K=2$ | -- | -- | -- | 27.78 (10/36) | 53.16 | 3.11M/trk |

| Agent Paradigm (OSWorld-Verified-50, Sanitized $K=1$) | Interaction Mode | HY3 Bin. | HY3 Mean | HY4 Bin. | HY4 Mean |
| :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-ScreenAgent* | Pure `pyautogui` GUI | 38.00 (19/50) | 38.00 | 48.00 (24/50) | 48.00 |
| Anthropic Claude Code (v2.1.332) | Official Coding CLI | 66.00 (33/50) | 68.84 | 76.00 (38/50) | 78.84 |
| Bounded Bash Loop (`A0`) | Paginated Interactive Bash | 70.00 (35/50) | 72.87 | 72.00 (36/50) | 74.85 |
| StateAct* (Yang et al., 2026b) | Code-First + Subagents + Gate | 70.00 (35/50) | 72.85 | 84.00 (42/50) | 86.84 |
| Zen (Single-Workspace Guarded `A3b`) | Closed-Loop PAV | 76.00 (38/50) | 78.84 | 82.00 (41/50) | 84.89 |

1. `A0 -> A1 -> A2`: `Project` (`A1`) adds +5 tasks on `Ver-50` (36 to 41/50) and reaches 45.03% on `Sys36`, while `Anchor` (`A2`) moves `Ver-50` to 39/50 and raises `Sys36` partial credit to 52.28% ($+10.26$ pp over `A0`, paired 95% CI [+2.44, +19.68] pp, unadjusted $p = 0.0186$, 5-variant vs. `A0` Holm $p_{\text{Holm}} = 0.0929$).
2. Verification trade-offs (`A3a/b/c`): Single-workspace post-rollout verification reaches 41--42/50 on `Ver-50` yet lowers 1,800 s `Sys36` completion from 8/36 (52.28%) to 6/36 (44.56% in `A3a`, 46.87% in `A3b`); two-candidate `A3c` reaches 10/36 (53.16%, $+11.15$ pp over `A0`, $p = 0.0210$; $+0.88$ pp over `A2`, $p = 0.8801$). In our equal-budget forked-checkpoint test on `OSWorld-Verified-50` ($N=50$; pre-fork $S_0$: 82.00% [41/50], mean 84.85%), unconditionally appending an equal +8-turn / 180 s review pass induces single-workspace over-editing in both same-context continuation (78.00%, +0/-2) and fresh-context `Verify` (74.00%, +0/-4, McNemar $p = 0.5000$, permutation $p = 0.5031$), confirming why post-hoc review requires defect gating or $K=2$ candidates.
3. Outer-tool mounting and `HY3` transfer: `Codex Outer` (34/34 `zen_ctl`) and `Claude Outer` (33/34 `zen_ctl`) slightly drop without inner `Anchor`/`Verify` (46.47% and 44.24%), whereas swapping `HY4` for `HY3` on `Ver-50` keeps `Zen A3b` ahead (76.00 (38/50), 78.84% mean, 378.5K tokens).

---

### 6.2 End-to-End Case Study and Development-Oracle Headroom
In 32-checkpoint travel reimbursement task `T034`, unfiltered preference checks restarted Chromium and wiped `sessionStorage` (0.0000); Project's $\mathcal{F}_{\text{user}}$ filter preserved the live session while Anchor retained policy thresholds to reach 0.9688 (31/32), and Verify merged the `ask_user` clarification to reach 1.0000. Across the 108-task $K\le 2$ archive, `Zen` passes 24 (22.22%) at 1.00, scores $[0.70, 1.00)$ on 23, $(0.00, 0.70)$ on 22, and leaves 5 live visual tasks at 0.00 (a retrospective per-task oracle across 14 heterogeneous development runs reaches 34/108 [31.48%] / 61.85%).
