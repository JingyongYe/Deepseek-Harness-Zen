# 4 Experimental Setup

### Complete Official Benchmarks and Full-Denominator Protocol
Every experiment evaluates complete official benchmarks under their unmodified upstream grading containers and metrics, retaining operational or live-visual blockers as 0.0 in full denominators without deleting or subsampling tasks (across all 3,599 official task instances from 12 public benchmarks, rule-based screening flags 27 tasks or 0.75% with explicit continuous real-time visual/X11/canvas loops, leaving 99.25% unflagged):
1. Long-horizon multi-application desktop workflows: `OSWorld 2.0` (Yuan et al., 2026; all 108 multi-app workflows with 15--35 checkpoints, `ask_user` clarification, and infeasible-task detection; reporting Binary and Partial scores) and `OSWorld-Verified` (Xie et al., 2024; all 361 official `test_nogdrive` tasks across 10 domains).
2. Cross-modal matched diagnostic suite: `GCBench` (Zhou et al., 2026; all 440 matched tasks across 18 applications and 12 workflows).
3. Four full office and multi-application suites (1,780 tasks): `OfficeBench` (all 300 tasks, Wang et al., 2024b), `OfficeWorld` (all 180 tasks), `SpreadsheetBench Verified` (all 400 tasks, Ma et al., 2024), and `OpenComputer` (all 900 released tasks, Wei et al., 2026).
4. Five full native-CLI, skill-pairing, and micro-web boundary suites (902 tasks): `SkillsBench` (all 87 paired tasks), `SWE-Skills-Bench` (all 98 paired commits), `SWE-bench Verified` (all 500 issues), `Terminal-Bench 2.0` (all 89 tasks, Merrill et al., 2026), and `MiniWoB++` (all 128 registered environments).

### Fixed Actor Model, Runtime Caps, and Statistical Protocol
All our runs fix the actor, simulated user, and isolated grader LLM (where required by official judges) to `HY4`. On `OSWorld 2.0` (all 108 tasks, 180-turn / 1,800 s cap) and `OSWorld-Verified` (all 361 tasks, 80-turn / 600 s cap), we compare `Zen Agent` head-to-head on frozen container image `sha256:8eb8192c1cb1` against `DeepSeek-Harness` (bridged to structured tools without `Anchor` retention or `Verify` guards) and our same-model reproduction of `StateAct*` (code-first state loop + GUI/web subagents + 3-round structural finish gate; Yang et al., 2026b) inside decontaminated containers. Grading runs post-episode in unmodified upstream judges (`bool(passed)`), reporting 10,000-draw paired bootstrap 95% CIs, exact two-sided McNemar $p$-values, and 50,000-draw paired permutation $p$-values.

---

# 5 Main Results

### 5.1 Full-Benchmark Evaluations: OSWorld 2.0 and OSWorld-Verified

| System / Evaluated Configuration | Interaction Mode & Runtime Cap | Actor Model | OSW-Ver. Bin. (%) | OSW-Ver. Mean (%) | OSW 2.0 Bin. (%) | OSW 2.0 Part. (%) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| OSWorld-MCP (ICLR 2026) | Screen GUI + 158 Manual App Tools | Claude-4-Sonnet | 49.50 | -- | -- | -- |
| OS-Symphony (ACL 2026) | Screen GUI + Memory + Search + Code | GPT-5 + UI-TARS | -- | 65.84§ | -- | -- |
| Agent S3 (Best-of-10, Simular) | Multi-Trajectory GUI + Code Hybrid | Opus 4.5 + GPT-5 | -- | 72.58§ | -- | -- |
| Qwen 3.7-Plus (Official E2E GUI) | OSWorld-V2 Official E2E GUI (500t) | Qwen 3.7-Plus | -- | 73.30§ | 2.80 | 21.50 |
| DeepSeek-Harness | Terminal CLI + Structured-Tool Bridge (600 s cap) | HY4 | 36.57 (132/361) | 38.69 | 6.48 (7/108) | 9.26 |
| GPT-5.4 / GPT-5.5 (Official E2E GUI) | OSWorld-V2 Official E2E GUI (batch tool) | GPT-5.4 / 5.5 | -- | 75.00§ | 13.00 | 49.50 |
| StateAct* (Same-Model Local Baseline) | Code-First + Subagents + Gate (600 / 1,800 s) | HY4 | 78.67 (284/361) | 81.81 | 19.44 (21/108) | 39.96 |
| Claude Opus 4.8 (Official E2E GUI) | OSWorld-V2 Official E2E GUI (batch tool) | Claude Opus 4.8 | 77.30 | 80.90 | 20.60 | 54.80 |
| Zen Agent | Project-Anchor-Verify (600 / 1,800 s) | HY4 | 73.41 (265/361) | 76.30 | 22.22 (24/108) | 48.47 |
| MiniMax M3.1 Flash* (v26.08) | OSWorld-V2 E2E GUI (Self-Reported PR #495)* | MiniMax M3.1 Flash | -- | 75.19§ | 26.85 | 62.01 |
| StateAct (Yang et al., 2026b) | Code-First + GUI/Web Subagents + Finish Gate | Claude Opus 4.8 | 78.40 | 81.90 | 26.90 | 61.60 |
| GPT-5.6 Sol (Official E2E GUI, v26.08) | OSWorld-V2 Official E2E GUI (2-run avg) | GPT-5.6 Sol | -- | -- | 27.34 | 62.72 |
| Claude Opus 5 (Official E2E GUI, v26.08) | OSWorld-V2 Official E2E GUI (7-run avg) | Claude Opus 5 | -- | -- | 31.43 | 68.31 |
| Claude Opus 5 max (Official E2E GUI, v2.1) | OSWorld-V2 Official E2E GUI (v2.1) | Claude Opus 5 | -- | 83.39§ | 44.33 | 77.67 |

Table 1 separates Binary and Mean/Partial metrics (matching Yang et al., 2026b, Table 4c). Across all 361 official `OSWorld-Verified` tasks under identical pure-`HY4` 80-turn / 600 s caps on frozen image `sha256:8eb8192c1cb1`, `Zen Agent` reaches 73.41% binary (265/361) and 76.30% mean (McNemar $p = <10^{-12}$ vs. `DeepSeek-Harness` at 36.57% / 38.69%; `-5.52` pp mean vs. same-model `StateAct*` at 78.67% / 81.81%, permutation $p = 0.0078$), outperforming published GUI/hybrid baselines `OS-Symphony` (65.84%) and `GPT-5.4` (75.00%). When horizon length expands to all 108 `OSWorld 2.0` workflows (15--35 checkpoints, 180-turn / 1,800 s cap), `Zen Agent` reverses the ordering against `StateAct*`, achieving 24/108 binary (22.22%) and 48.47% partial credit (McNemar $p = 1.5e-05$ vs. `DeepSeek-Harness` at 6.48% / 9.26%; `+8.50` pp partial vs. same-model `StateAct*` at 19.44% / 39.96%, 95% CI $[+1.65, +15.50]$ pp, permutation $p = 0.0163$), while surpassing published binary completion rates of screen-based `Claude Opus 4.8` (20.60%) and `GPT-5.5` (13.00%).

---

### 5.2 Expanded Action Space on GCBench and Full-Suite Multi-Application Transfer

| System / Action Setting | All (%) | Time(s)§ | Vis. | Aud. | Know. | CAD. | Gra. | Doc. | Vid. | Sheet. | Slide. | Comm. | Game | Web |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Claude Code Opus 4.7 (CLI Skill) | 24.3 | 248.8 | 41.2 | 20.4 | 8.2 | 36.7 | 17.1 | 12.8 | 39.5 | 5.6 | 15.6 | 0.0 | 100.0 | 5.9 |
| Codex GPT-5.5 (Best CLI Skill) | 48.2 | 188.1 | 54.9 | 42.9 | 22.4 | 67.3 | 9.8 | 64.1 | 60.5 | 47.2 | 46.9 | 50.0 | 100.0 | 35.3 |
| Claude Sonnet 4.6 (Screen GUI) | 49.1 | 245.4 | 43.1 | 69.4 | 34.7 | 63.3 | 56.1 | 25.6 | 50.0 | 33.3 | 34.4 | 45.0 | 84.2 | 70.6 |
| Claude Opus 4.7 (Screen GUI) | 55.9 | 346.4 | 37.3 | 81.6 | 34.7 | 59.2 | 70.7 | 53.9 | 55.3 | 63.9 | 56.3 | 15.0 | 73.7 | 70.6 |
| GPT-5.4 (Best Screen GUI) | 59.1 | 455.8 | 47.1 | 73.5 | 42.9 | 46.9 | 51.2 | 51.3 | 60.5 | 61.1 | 78.1 | 70.0 | 84.2 | 88.2 |
| Zen Agent (HY4) | 66.1 | 227.9 | 60.8 | 44.9 | 53.1 | 67.3 | 75.6 | 82.1 | 55.3 | 58.3 | 78.1 | 100.0 | 94.7 | 64.7 |
| Grader-Patched Skill Reference* | 69.3* | 162.6 | 66.7 | 81.6 | 81.6 | 73.5 | 48.8 | 56.4 | 86.8 | 41.7 | 65.6 | 95.0 | 100.0 | 35.3 |

Table 2 transcribes published GUI and skill-restricted CLI rows directly from Zhou et al. (2026) Tables 1 & 3. Pairing `Zen Agent`'s structured substrates with general scripting (420 s cap, unmodified upstream verifiers) reaches 66.14% (291/440, 95% CI $[61.59\%, 70.45\%]$, mean time 227.9 s, 2.0x faster than `GPT-5.4` GUI), and transfers across four additional complete benchmarks (1,780 tasks):

| External Benchmark (Full Set) | Tasks | Representative Public Baseline | Zen Agent (HY4) |
| :--- | :---: | :--- | :--- |
| OfficeBench | 300 | GPT-4o OfficeBench Agent: 47.00% | 62.67% (188/300) |
| OpenComputer | 900 | Kimi-K2.6 GUI: 58.80% / Claude Sonnet 4.6: 64.40% | 63.78% (574/900, Checklist Reward 76.61%) |
| SpreadsheetBench Verified | 400 | SheetAgent/GPT-4o ReAct: 45.50% / SWE: 34.80% | 72.50% (290/400) |
| OfficeWorld | 180 | AutoGLM-OS-9B (Online RL): 48.10% | 73.33% (132/180) |

---

# 6 Full-Benchmark Mechanism and Scope Analysis

### 6.1 Disentangling State Synchronization, Long-Horizon Retention, and Domain Horizon Effects

| Official Domain | Tasks | DeepSeek-Harness | StateAct* (HY4) | Zen Agent (HY4) |
| :--- | :---: | :---: | :---: | :---: |
| Chrome Browser | 46 | 6.52 / 6.52 | 63.04 / 65.06 | 65.22 / 65.22 |
| LibreOffice Impress | 47 | 40.43 / 42.37 | 72.34 / 74.29 | 63.83 / 65.76 |
| GIMP Image Manipulation | 26 | 26.92 / 26.92 | 92.31 / 92.31 | 69.23 / 69.23 |
| System & File Management | 24 | 20.83 / 20.83 | 87.50 / 87.50 | 75.00 / 75.00 |
| Multi-Apps Workflows | 93 | 32.26 / 36.38 | 72.04 / 78.29 | 69.89 / 76.18 |
| Thunderbird Mail | 15 | 40.00 / 40.00 | 86.67 / 86.67 | 80.00 / 80.00 |
| LibreOffice Calc | 47 | 70.21 / 70.21 | 91.49 / 91.49 | 82.98 / 82.98 |
| VS Code | 23 | 52.17 / 52.17 | 86.96 / 86.96 | 86.96 / 86.96 |
| LibreOffice Writer | 23 | 65.22 / 69.56 | 82.61 / 86.95 | 86.96 / 91.29 |
| VLC Media Player | 17 | 11.76 / 23.00 | 82.35 / 98.22 | 76.47 / 92.22 |
| Official 361 Total | 361 | 36.57 / 38.69 | 78.67 / 81.81 | 73.41 / 76.30 |

1. From bridged tools to closed-loop runtime: `DeepSeek-Harness` performs reasonably on self-contained `LibreOffice Calc` (70.21%) and `Writer` (69.56%) edits via bridged tools, yet collapses on live browser sessions (`Chrome`: 6.52%), process-locked media/configs (`VLC`: 23.00%; `System`: 20.83%), and 93-task `Multi-Apps` workflows (36.38%). Adding `Zen Agent`'s $\mathcal{F}_{\text{user}}$ restart-free `sessionStorage` sync, process/WAL cleanup, compaction-exempt fact store $\mathcal{K}_t$, and anomaly-guarded review lifts `Chrome` to 65.22% (+58.70 pp), `VLC` to 92.22% (+69.22 pp), `System` to 75.00% (+54.17 pp), and `Multi-Apps` to 76.18% (+39.80 pp), cutting 108-task `OSWorld 2.0` non-visual zero-outs from 87 to 32.
2. Short single-app scripting vs. long-horizon multi-checkpoint retention: On shorter single-app `OSWorld-Verified` tasks (600 s cap), `StateAct*` leads `Zen Agent` on `GIMP` (92.31% vs. 69.23%), `Calc` (91.49% vs. 82.98%), and `Impress` (74.29% vs. 65.76%), while `Zen Agent` matches or edges `StateAct*` on `Writer` (91.29% vs. 86.95%), `Chrome` (65.22% vs. 63.04% binary), and `VS Code` (86.96% each). On 15--35 checkpoint `OSWorld 2.0` workflows (1,800 s cap), `Zen Agent` cuts non-visual zero-score workflows from 47 (`StateAct*`) to 32, expands high-progress ($\ge 0.70$) workflows from 40/108 to 48/108, and raises mean partial credit by `+8.50` pp ($p = 0.0163$).

---

### 6.2 Static-Skill Dilution, Native-CLI Scope Boundary, and Case Study

| Full Benchmark Suite | Tasks | Zen Agent (HY4) | Public Reference / Finding |
| :--- | :---: | :--- | :--- |
| Terminal-Bench 2.0 | 89 | 43.82% (39/89) | Claude Code Sonnet 4.5: 40.1% (pure CLI) |
| SkillsBench (Paired) | 87x2 | 32.18% -> 47.13% (+14.95 pp) | Paper 18-CLI Mean: 33.9% -> 50.5% |
| SWE-bench Verified | 500 | 56.60% (283/500) | OpenHands Sonnet 3.5: 53.0% (0 sub. calls) |
| SWE-Skills-Bench (Paired) | 98x2 | 66.97% -> 63.99% (-2.98 pp) | Paper 4-CLI Mean: +0.34 pp (context dilution) |
| MiniWoB++ (Zero-Shot) | 128 | 66.41% (85/128) | Full 128 envs incl. 8 canvas/3D tasks |

On `SkillsBench` (all 87 tasks), concise recipes add `+14.95` pp, whereas on `SWE-Skills-Bench` (all 98 commits), verbose static `SKILL.md` files lower test pass ratio by `-2.98` pp, motivating `Zen Agent`'s compact six-tool substrate; on native-CLI `SWE-bench Verified` (56.60%) and `Terminal-Bench 2.0` (43.82%), ceilings reflect base model coding pretraining. In 32-checkpoint travel reimbursement task `T034` (`OSWorld 2.0`), unfiltered preference checks restarted Chromium and wiped `sessionStorage` (0.0000); Project's $\mathcal{F}_{\text{user}}$ filter preserved the live session while Anchor retained policy thresholds to reach 0.9688 (31/32), and Verify merged the `ask_user` clarification to reach 1.0000.
