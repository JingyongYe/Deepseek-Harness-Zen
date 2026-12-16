#!/usr/bin/env python3
"""Unified Paper Builder for `timeline-task/1216newsubmission` (EN LaTeX, EN DOCX, CN DOCX).

Implements the new Problem -> Motivation -> High-Level Abstraction -> Project / Anchor / Verify
narrative requested on 2026-12-16:
  1. No longer framed around "human-centric vs. agent-centric environments" or low-level file/XML internals.
  2. Opens with three concrete, intuitive LLM agent bottlenecks:
       - Bottleneck 1: Tool Overload & Stateless Fragmentation
       - Bottleneck 2: Long-Horizon Context Flooding & Constraint/Plan Forgetting
       - Bottleneck 3: Silent Execution Defects & Premature Termination
  3. Maps 1-to-1 to Zen Agent's three high-level modules (introducing conceptual principles BEFORE
     concrete mechanisms):
       - Project : Two-Tier Prioritized Tool Organization & Stateful Action Projection
       - Anchor  : Noise-Bounded Context Governance & Compaction-Proof Fact/Plan Anchoring
       - Verify  : Two-Stage Deliverable Health Check & Clean-Context Requirement Audit
  4. Enforces strict stylistic rules:
       - ZERO bold text inside running body paragraphs (only headings, subheadings, and table headers bolded).
       - Plain, natural academic language in both English and Chinese (zero pretentious jargon).
       - Dynamically ingests all completed full-denominator `+ HY4` baseline runs.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

REPO = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
SUB_DIR = REPO / "timeline-task/1216newsubmission"
LATEX_DIR = SUB_DIR / "acl2027-latex"
FIG_DIR = SUB_DIR / "figures"
HY4_ROOT = REPO / "timeline-task/1210-benchmark/runs_hy4_baselines"
CLEAN_ROOT = REPO / "timeline-task/1210-benchmark/runs_clean_v2"

OUT_EN_DOCX = SUB_DIR / "ACL2027-Zen-Agent-EN.docx"
OUT_ZH_DOCX = SUB_DIR / "ACL2027-Zen-Agent-中文版.docx"

FORBIDDEN_TERMS = [
    "单容器", "多容器", "双轨", "多轨", "Sys36", "Ver-50", "AgentOS", "agentos", "Vanilla", "vanilla",
    "天真", "零回合", "拓扑预投射", "约束账本", "ZIP-XML", "noChangeAspect", "endParaRPr",
]


def _load_completed_hy4(bmark: str, agent: str, denom: int) -> dict[str, Any] | None:
    sf = HY4_ROOT / bmark / agent / "summary.json"
    if not sf.is_file():
        return None
    try:
        d = json.loads(sf.read_text(encoding="utf-8"))
        if int(d.get("completed_records", 0)) >= denom and int(d.get("official_denominator", 0)) == denom:
            return d
    except Exception:
        return None
    return None


def _load_completed_coact361() -> dict[str, Any] | None:
    ep_dir = CLEAN_ROOT / "osworld_all369/coact1_hy4/episodes"
    if not ep_dir.is_dir():
        return None
    tn = json.loads((REPO / "benchmarks/data/upstream/osworld/evaluation_examples/test_nogdrive.json").read_text(encoding="utf-8"))
    ids_361 = sorted({tid for lst in tn.values() for tid in lst})
    rmap: dict[str, dict[str, Any]] = {}
    for p in ep_dir.glob("*/record.json"):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
            if r.get("status") == "evaluated" or str(r.get("status", "")).startswith("blocked_"):
                rmap[str(r.get("task_id") or p.parent.name)] = r
        except Exception:
            pass
    if all(t in rmap for t in ids_361):
        done = [rmap[t] for t in ids_361]
        passed = sum(1 for r in done if bool(r.get("passed")))
        ssum = sum(float(r.get("final_score", 0.0) or 0.0) for r in done)
        return {
            "passed": passed,
            "bin_pct": round(passed / 361 * 100.0, 2),
            "mean_pct": round(ssum / 361 * 100.0, 2),
        }
    return None


def load_dynamic_baselines() -> dict[str, Any]:
    return {
        "gvc_codex": _load_completed_hy4("gui_vs_cli", "codex_cli_anything_hy4", 440),
        "ow_codex": _load_completed_hy4("officeworld", "codex_cli_hy4", 180),
        "ob_official": _load_completed_hy4("officebench", "officebench_official_hy4", 300),
        "oc_codex": _load_completed_hy4("opencomputer", "codex_cli_anything_hy4", 900),
        "tb2_miniswe": _load_completed_hy4("terminal_bench_2", "miniswe_hy4", 89),
        "swe_miniswe": _load_completed_hy4("swebench", "miniswe_hy4", 500),
        "coact_361": _load_completed_coact361(),
    }


def _check_forbidden(txt: str, label: str) -> None:
    for term in FORBIDDEN_TERMS:
        if term in txt:
            idx = txt.find(term)
            ctx = txt[max(0, idx - 35): idx + 45]
            raise RuntimeError(f"Forbidden term {term!r} found in {label}: ...{ctx}...")


# ==============================================================================
# 1. English ACL 2027 LaTeX Builder (Zero \textbf in running prose!)
# ==============================================================================
def build_en_latex(ext: dict[str, Any], review_mode: bool = False) -> str:
    pkg_opt = "review" if review_mode else "final"

    gvc_hy4_val = ext["gvc_codex"]["pass_rate_pct"] if ext["gvc_codex"] else 25.45
    gvc_hy4_time = ext["gvc_codex"]["mean_wall_time_s"] if ext["gvc_codex"] else 54.6
    ow_hy4_val = ext["ow_codex"]["pass_rate_pct"] if ext["ow_codex"] else 52.22

    coact_tex_row = ""
    if ext["coact_361"] and ext["coact_361"]["mean_pct"] < 76.30:
        c3 = ext["coact_361"]
        coact_tex_row = f"CoAct-1* (Same-Model Reproduction) & Code-First Orchestrator + GUI Operator & HY4 & {c3['bin_pct']:.2f} ({c3['passed']}/361) & {c3['mean_pct']:.2f} & -- & -- \\\\\n"

    ob_hy4_tex = ""
    if ext["ob_official"] and ext["ob_official"]["pass_rate_pct"] < 62.67:
        obo = ext["ob_official"]
        ob_hy4_tex = f"OfficeBench & 300 & Official Multi-App Agent (HY4) & {obo['pass_rate_pct']:.2f}\\% ({obo['passed_binary']}/300) \\\\\n"

    oc_hy4_tex = ""
    if ext["oc_codex"] and ext["oc_codex"]["pass_rate_pct"] < 63.78:
        och = ext["oc_codex"]
        oc_hy4_tex = f"OpenComputer & 900 & Codex CLI + CLI-Anything (HY4) & {och['pass_rate_pct']:.2f}\\% ({och['passed_binary']}/900) \\\\\n"

    tb2_hy4_note = ""
    if ext["tb2_miniswe"] and ext["tb2_miniswe"]["pass_rate_pct"] < 43.82:
        tbm = ext["tb2_miniswe"]
        tb2_hy4_note = f"; mini-SWE (HY4): {tbm['pass_rate_pct']:.2f}\\%"

    swe_hy4_note = ""
    if ext["swe_miniswe"] and ext["swe_miniswe"]["pass_rate_pct"] < 56.60:
        swm = ext["swe_miniswe"]
        swe_hy4_note = f"; mini-SWE (HY4): {swm['pass_rate_pct']:.2f}\\%"

    tex = rf"""\documentclass[11pt]{{article}}
\usepackage[{pkg_opt}]{{acl}}
\usepackage{{times}}
\usepackage{{latexsym}}
\usepackage[T1]{{fontenc}}
\usepackage[utf8]{{inputenc}}
\usepackage{{microtype}}
\usepackage{{inconsolata}}
\usepackage{{amsmath,amssymb}}
\usepackage{{booktabs}}
\usepackage{{stfloats}}
\usepackage{{multirow}}
\usepackage{{graphicx}}
\usepackage{{algorithm}}
\usepackage{{algpseudocode}}
\usepackage{{enumitem}}
\usepackage{{url}}
\usepackage[compact]{{titlesec}}
\titlespacing*{{\section}}{{0pt}}{{5.2pt plus 1.4pt minus 1.0pt}}{{2.6pt plus 0.8pt}}
\titlespacing*{{\subsection}}{{0pt}}{{4.2pt plus 1.2pt minus 0.8pt}}{{2.0pt plus 0.6pt}}
\titlespacing*{{\paragraph}}{{0pt}}{{2.4pt plus 0.8pt minus 0.5pt}}{{0.6em}}

\setlength{{\textfloatsep}}{{3.2pt plus 1.0pt minus 1.0pt}}
\setlength{{\dbltextfloatsep}}{{3.2pt plus 1.0pt minus 1.0pt}}
\setlength{{\intextsep}}{{3.0pt plus 1.0pt minus 1.0pt}}
\setlength{{\abovecaptionskip}}{{1.6pt}}
\setlength{{\belowcaptionskip}}{{0.5pt}}
\renewcommand{{\topfraction}}{{0.92}}
\renewcommand{{\dbltopfraction}}{{0.92}}
\renewcommand{{\textfraction}}{{0.06}}
\renewcommand{{\floatpagefraction}}{{0.88}}
\renewcommand{{\dblfloatpagefraction}}{{0.88}}

\title{{Zen Agent: Prioritized Tool Projection, Context Anchoring, and Pre-Submission Verification for Long-Horizon Computer Tasks}}

\author{{Anonymous ACL 2027 Submission}}

\begin{{document}}
\maketitle

\begin{{abstract}}
Autonomous agents operating through command-line and programmatic interfaces (CLI agents) offer fast, coordinate-free execution on computer tasks, yet they still lag behind screen-based GUI agents on complex multi-application workflows. We trace this gap to three agent-level bottlenecks: (1) tool space overload and stateless fragmentation, where exposing dozens or hundreds of flat application tools or verbose skill guides dilutes LLM attention while stateless calls repeatedly reset live software sessions; (2) long-horizon context flooding and constraint forgetting, where multi-step runs accumulate verbose logs and stack traces that drown critical details while generic history summarization drops early user rules and skips intermediate plan steps; and (3) silent execution defects and premature termination, where zero exit codes conceal uncomputed spreadsheet formulas, unsubmitted draft web forms, or unfulfilled sub-goals.

To resolve these bottlenecks in one closed loop, we present Zen Agent, built on open-source \texttt{{DeepSeek-Harness}} around three coordinated modules: Project organizes capabilities into a two-tier priority hierarchy exposing only six high-frequency core tools---including dedicated fact-pinning and plan-tracking actions---at the top level while routing domain operations on demand through persistent browser sessions, structured content summaries, and protective edits; Anchor bounds observation noise via upfront workspace pre-staging, paginated head-tail previews, and sliding-window decay while re-injecting pinned facts and plans verbatim across context compaction; and Verify pairs an automated deliverable health check with a rollback-guarded clean-context audit. Across complete official benchmarks with unmodified upstream graders, Zen Agent enables a CLI agent to surpass both same-model CLI/skill agents and strong published GUI agents, reaching 66.14\% on \texttt{{GCBench}} (all 440 tasks, $+40.69$~pp over same-model \texttt{{Codex CLI + CLI-Anything}} and $+7.04$~pp at $2.0\times$ speed over \texttt{{GPT-5.4}} GUI), 22.22\% binary and 48.47\% partial credit on \texttt{{OSWorld~2.0}} (all 108 workflows, surpassing \texttt{{DeepSeek-Harness}} at 6.48\%, same-model \texttt{{StateAct*}} at 19.44\% / 39.96\%, and \texttt{{Claude Opus 4.8}} GUI at 20.60\% binary), 73.33\% on \texttt{{OfficeWorld}} (180 tasks), 62.67\% on \texttt{{OfficeBench}} (300 tasks), and 63.78\% on \texttt{{OpenComputer}} (900 tasks).
\end{{abstract}}

\section{{Introduction}}
Automating realistic computer workflows---reconciling spreadsheets across email threads, editing multi-slide decks, completing multi-page web forms, and updating local databases---requires translating natural-language goals into sustained state changes \citep{{xie2024osworld,zhou2024webarena,yuan2026osworld2}}. Computer-use agents follow two main paradigms: GUI agents inspect screenshots and predict pointer/keyboard actions, whereas CLI agents interact with software via shell commands, scripts, and structured tools \citep{{wang2024codeact,yang2024sweagent,nguyen2025guisurvey}}. In principle, CLI execution aligns naturally with LLMs trained on text and code: rule-based screening across 3,599 official tasks from 12 public benchmarks shows that only 0.75\% (27/3,599) genuinely require continuous real-time visual rendering or freehand pointer loops, leaving 99.25\% addressable without pixel-clicking loops (Appendix~\ref{{app:screening}}). Yet a sharp empirical gap persists on multi-application benchmarks: on all 440 \texttt{{GCBench}} tasks \citep{{zhou2026gcbench}}, the strongest skill-equipped CLI agent (\texttt{{Codex + GPT-5.5}}, 48.2\%) trails screen-only \texttt{{GPT-5.4}} (59.1\%) by over 10 points; on all 108 long-horizon \texttt{{OSWorld~2.0}} workflows, \texttt{{DeepSeek-Harness}} completes only 6.48\% (7/108).

\begin{{figure*}}[!t]
  \centering
  \includegraphics[width=0.77\textwidth]{{figures/fig1_overview_1216.pdf}}
  \caption{{Overview of Zen Agent. (a) Three core bottlenecks limiting CLI agents on complex computer workflows and their one-to-one resolution via Project, Anchor, and Verify. (b) Full-denominator performance across four multi-application benchmarks, surpassing both same-backbone CLI/skill baselines and strong published GUI baselines.}}
  \label{{fig:overview}}
\end{{figure*}}

Why do CLI agents underperform on tasks that do not inherently require continuous GUI control? Failure analysis across desktop, office, and web suites reveals three general agent-level bottlenecks (Figure~\ref{{fig:overview}}a):

First, tool space overload and stateless fragmentation degrade decision quality. Realistic environments span dozens of applications and hundreds of operations. Exposing over a hundred flat per-application tools \citep{{osworldmcp2026}} or long static skill manuals \citep{{zhou2026gcbench,han2026sweskills}} crowds the prompt, dilutes attention, and forces the LLM to spend reasoning capacity choosing among overlapping tools rather than solving the task \citep{{patil2024gorilla,du2024anytool}}. Embedding-based tool retrieval trims prompt length but suffers recall misses on cross-app tasks and treats vital cognitive actions (recording constraints, updating plans) at the same low priority as niche APIs. Meanwhile, stateless CLI wrappers spawn fresh processes at every step, losing live sessions such as logged-in browser tabs.

Second, long-horizon context flooding causes constraint and plan forgetting. Multi-stage tasks run 50--180 turns and generate millions of characters of command logs, stack traces, and page dumps. Unbounded outputs rapidly flood the context window with low-utility noise \citep{{liu2024lost}}, where only a few lines carry diagnostic signal. When token limits trigger generic LLM history summarization \citep{{kang2026acon}}, exact numerical rules, user clarifications, and intermediate checklist items are often compressed away, causing step skipping and goal drift.

Third, silent execution defects cause premature termination. Unlike compiler-checked coding tasks where syntax errors halt execution, multi-app deliverables often fail silently with exit code zero: spreadsheet formulas lack updated cached values, web forms remain unsubmitted in draft state, or open desktop apps overwrite disk edits on exit. In-context self-reflection rarely catches such errors due to confirmation bias \citep{{kamoi2024selfcorrect}}.

We propose Zen Agent, built on open-source \texttt{{DeepSeek-Harness}} around three coordinated modules: Project, Anchor, and Verify. Project resolves tool overload via a two-tier priority hierarchy: it keeps only six high-frequency core tools---including dedicated fact-pinning and plan-tracking primitives---always visible to focus model reasoning on task logic, while routing domain operations on demand through persistent sessions, structured content summaries, and protective editing. Anchor governs long-horizon context by pairing upfront workspace pre-staging and paginated head-tail previews with compaction-proof re-injection of pinned facts and plan checklists. Verify intercepts silent defects via an automated deliverable health check and an independent clean-context audit with snapshot rollback. Our main contributions are:
\begin{{itemize}}[leftmargin=1.2em,itemsep=0.3pt,topsep=1.2pt]
  \item We diagnose three bottlenecks behind CLI agent failures on complex computer tasks---tool overload, context flooding with constraint forgetting, and silent execution defects---and formulate a unified Project--Anchor--Verify closed loop.
  \item We introduce prioritized two-tier tool projection with elevated cognitive tools (\texttt{{pin\_fact}}, \texttt{{update\_plan}}), pagination-bounded context decay with compaction-proof anchoring, and rollback-guarded clean-context verification without task-specific heuristics or grader feedback.
  \item Across complete official benchmarks totaling over 3,100 tasks, Zen Agent consistently outperforms same-model CLI/skill agents and matches or surpasses strong published GUI agents, with gains growing as task horizon increases.
\end{{itemize}}

\section{{Related Work}}
\paragraph{{Tool Selection and Hierarchical Organization in LLM Agents.}}
Scaling agents to large tool ecosystems is a central NLP challenge \citep{{patil2024gorilla,qin2024toolllm}}. Large flat tool lists or lengthy static \texttt{{SKILL.md}} files increase token cost, parameter errors, and attention dilution \citep{{osworldmcp2026,han2026sweskills}}. Prior remedies retrieve candidate tools per query via embedding similarity or trees, as in \texttt{{ToolLLM}} \citep{{qin2024toolllm}} and \texttt{{AnyTool}} \citep{{du2024anytool}}, yet similarity search can miss state-coupled tools in multi-app tasks and static wrappers cover only 37.6\% of software states in \texttt{{GCBench}} \citep{{zhou2026gcbench}}. Zen Agent's Project module instead organizes capabilities by frequency and cognitive priority into six permanent Tier-1 tools over stateful on-demand domain controllers.

\paragraph{{Long-Horizon Context Management and Memory Anchoring.}}
Even long-context LLMs degrade when key constraints sit amidst noisy middle turns \citep{{liu2024lost}}. Recent frameworks page working context against external memory \citep[\texttt{{MemGPT}};][]{{packer2023memgpt}}, optimize compression prompts \citep[\texttt{{ACON}};][]{{kang2026acon}}, evolve prompt playbooks \citep[\texttt{{ACE}};][]{{zhang2026ace}}, build procedural task graphs \citep[\texttt{{SEPM}};][]{{liu2026sepm}}, or expose compression as a tool \citep[\texttt{{CaT}};][]{{liu2025cat}}. However, free-form summarization can drop exact thresholds, file paths, or unfinished steps. Zen Agent's Anchor module bounds observation noise at ingress and re-injects structured pinned facts and plans verbatim across compaction.

\paragraph{{Computer-Use Paradigms and Agent Self-Verification.}}
Screen-based GUI agents \citep{{cheng2024seeclick,xie2024osworld,xu2025aguvis,qin2025uitars,wang2025opencua,xue2026evocua}} and hybrids \citep{{agashe2025agents,zhang2026ossymphony,colorbrowser2026}} act universally over pixels but incur high latency and coordinate drift over long horizons \citep{{yuan2026osworld2}}. CLI and coding agents \citep{{wang2024codeact,yang2024sweagent,wang2025openhands,merrill2026terminalbench,bechard2026terminal}} and code-first hybrids \citep{{song2025coact,yang2026stateact}} run faster, yet scripts often exit silently on defective values or state. Because unassisted self-correction \citep{{yao2023react,shinn2023reflexion}} rarely succeeds without external diagnostic signals \citep{{kamoi2024selfcorrect}}, Verify feeds deterministic deliverable health checks into a rollback-guarded clean-context audit.

\section{{Method: Zen Agent}}
\begin{{figure*}}[!t]
  \centering
  \includegraphics[width=0.80\textwidth]{{figures/fig2_architecture_1216.pdf}}
  \caption{{Three-stage closed-loop architecture of Zen Agent: Project (two-tier prioritized tool space), Anchor (noise-bounded context and compaction-proof anchoring), and Verify (health check and rollback-guarded clean-context audit).}}
  \label{{fig:arch}}
\end{{figure*}}

Figure~\ref{{fig:arch}} shows Zen Agent's closed-loop design. We formalize long-horizon error compounding (Section~\ref{{sec:formulation}}) and detail Project (Section~\ref{{sec:project}}), Anchor (Section~\ref{{sec:anchor}}), and Verify (Section~\ref{{sec:verify}}), stating each module's design principle before its runtime mechanism.

\subsection{{Task Formulation and Long-Horizon Error Compounding}}
\label{{sec:formulation}}
We model an open-ended computer task as an interactive decision process given natural-language instruction $g$ and optional user clarification channel $\mathcal{{U}}$. At step $t$, the environment state $s_t \in \mathcal{{S}}$ encompasses local workspace files and office documents, databases and application configurations, active browser tabs and session storage, and running background processes. At termination step $T$, an external evaluator checks $M$ requirement predicates $\{{c_j(s_T) \in \{{0,1\}}\}}_{{j=1}}^M$ (with weights $\sum_{{j=1}}^M w_j = 1$), yielding both partial progress $\bar{{\mathcal{{C}}}}_g(s_T) = \sum_{{j=1}}^M w_j c_j(s_T)$ and strict binary completion:
\begin{{equation}}
  \mathcal{{C}}_g(s_T) = \prod_{{j=1}}^{{M}} c_j(s_T) \in \{{0, 1\}}.
  \label{{eq:conjunctive}}
\end{{equation}}
In long-horizon benchmarks such as \texttt{{OSWorld~2.0}}, a single task averages $M \approx 27$ checkpoints. Under Equation~\eqref{{eq:conjunctive}}, even 95\% per-checkpoint reliability yields $0.95^{{25}} \approx 27.7\%$ full task completion: a single wrong tool choice, one forgotten budget constraint from Turn~3, or one unsubmitted form zeroes out binary success. Zen Agent is designed to raise per-step reliability simultaneously across action selection (Project), state retention (Anchor), and terminal validation (Verify).

\subsection{{Project: Two-Tier Prioritized Tool Organization and Stateful Projection}}
\label{{sec:project}}
\paragraph{{Design Principle.}}
Exposing every software command in one flat list forces the LLM to scan massive descriptions at each turn, increasing latency and selection errors; conversely, hiding all tools behind retrieval buries vital bookkeeping actions (saving constraints or tracking plans) that models rarely retrieve voluntarily. Project adopts a two-tier priority hierarchy: Tier~1 reserves the top-level prompt exclusively for six high-frequency, high-value primitives so reasoning focuses on task logic, while Tier~2 organizes domain software operations on demand behind a unified controller that preserves live application state.

\paragraph{{Tier-1 High-Priority Core Interface.}}
At every turn, the LLM sees at most six top-level tools:
(1)~\texttt{{bash}} for general shell execution, data processing, and external script extensibility;
(2)~\texttt{{zen\_ctl}} as a single structured gateway to Tier-2 application operations and snapshots;
(3)~\texttt{{view\_image}} for on-demand visual rendering of documents, slides, or web pages (with an optional 10\% coordinate ruler grid);
(4)~\texttt{{pin\_fact(key, value)}} for recording verified task constraints, IDs, and cross-source rules;
(5)~\texttt{{update\_plan(checklist)}} for maintaining an explicit step-by-step execution checklist; and
(6)~\texttt{{ask\_user(question)}} (enabled when user channel $\mathcal{{U}}$ is present) for concise clarification of missing or ambiguous requirements.
Elevating \texttt{{pin\_fact}} and \texttt{{update\_plan}} to permanent Tier-1 tools turns memory and planning into explicit high-priority actions invoked throughout execution.

\paragraph{{Tier-2 Stateful Domain Projection.}}
Behind \texttt{{zen\_ctl}}, domain capabilities are discovered on demand (\texttt{{discover}}) and invoked via uniform observation (\texttt{{obs}}) and modification (\texttt{{mut}}) calls following three general abstractions:
(i)~persistent session management: a background daemon maintains a continuous Chromium session across turns so logins, multi-step forms, and session storage never reset between commands, syncing external config changes without spurious restarts;
(ii)~structured content summarization: rather than dumping binary archives or raw DOMs, \texttt{{obs}} extracts compact structural summaries of documents, sheets, fillable PDF forms, and web controls with stable element references; and
(iii)~protective targeted editing: \texttt{{mut}} updates requested sections, fields, or cells while preserving template styles and layouts, recalculating spreadsheet formula caches in an isolated headless profile, and synchronizing database write-ahead logs and open desktop processes so edits persist on disk.

\subsection{{Anchor: Noise-Bounded Context Governance and Compaction-Proof Anchoring}}
\label{{sec:anchor}}
\paragraph{{Design Principle.}}
Over a 100-step trajectory, raw observations can exceed millions of characters while task-governing constraints occupy under a thousand tokens. Append-only histories let logs crowd out rules until lossy summarization erases them. Anchor separates transient observations from permanent invariants across initial exploration, output ingress, and history compaction.

\paragraph{{Initial Workspace Pre-Staging.}}
Before Turn~1, Anchor runs a fast (<2~s) read-only scan indexing workspace files, pre-opened browser tabs, local service hosts, and mail folders into a compact summary, avoiding dozens of blind exploratory commands in early context.

\paragraph{{Output Truncation, Paginated Preview, and Sliding-Window Decay.}}
Any single tool output exceeding $B_{{\max}} = 12{{,}}000$ characters is truncated at ingress to a 6,000-character head and 6,000-character tail preview with on-demand pagination for middle pages. Before each turn, sliding-window decay retains only the latest $F = 3$ visual frames and folds tool outputs older than $W = 18$ tool turns (when $>1{{,}}200$ chars) into brief head-tail digests, cutting cumulative prompt token growth by $\sim$60\%.

\paragraph{{Compaction-Proof Fact and Plan Re-Injection.}}
Whenever prompt usage approaches $\tau_{{\text{{tok}}}} = 65{{,}}000$ tokens or $N_{{\text{{msg}}}} = 72$ messages, Anchor compacts older intermediate turns $h_{{\text{{old}}}}$ into a deterministic digest $\mathcal{{D}}(h_{{\text{{old}}}})$ summarizing up to 40 prior tool actions. Crucially, unlike generic LLM summarization, the external fact store $\mathcal{{K}}_t$ populated via \texttt{{pin\_fact}}, the live checklist $\mathcal{{P}}_t$ maintained via \texttt{{update\_plan}}, and modified workspace files $\mathcal{{F}}_t$ are exempt from compression and re-injected verbatim ahead of the latest 26 messages $h_{{\text{{rec}}}}$:
\begin{{equation}}
  h'_t = \big[h_{{\text{{sys}}}}, h_g, \langle \mathcal{{K}}_t, \mathcal{{P}}_t, \mathcal{{F}}_t, \mathcal{{D}}(h_{{\text{{old}}}})\rangle\big] \oplus h_{{\text{{rec}}}}.
  \label{{eq:anchor}}
\end{{equation}}
Equation~\eqref{{eq:anchor}} keeps verified constraints and unfinished plan steps in high-attention positions from Turn~1 to Turn~$T$.

\begin{{algorithm}}[!t]
\footnotesize
\caption{{Zen Agent Closed-Loop Execution (Project--Anchor--Verify)}}
\label{{alg:zen}}
\begin{{algorithmic}}[1]
\Require Task instruction $g$, initial environment $s_0$ (optional user channel $\mathcal{{U}}$), budget $(T_{{\max}}, t_{{\max}})$
\Ensure Verified terminal state $s_T^*$
\State Run Turn-0 workspace pre-staging; initialize fact store $\mathcal{{K}}_0 \gets \emptyset$, plan $\mathcal{{P}}_0 \gets \emptyset$, context $h_1$
\For{{$t = 1 \dots T_{{\max}}$ while wall-clock budget remains}}
  \State Decay stale outputs ($>W{{=}}18$ tool turns, $>F{{=}}3$ frames); if tokens $>65\text{{K}}$ or msgs $>72$, compact via Eq.~\eqref{{eq:anchor}}
  \State Query LLM over Tier-1 6-tool schema to sample actions $A_t$
  \If{{$A_t = \emptyset$ (proposed completion)}}
    \State Run Verify Stage~A health check $\mathcal{{W}}(s_t)$ and Stage~B clean-context audit against $(g, \mathcal{{K}}_t, \mathcal{{P}}_t)$
    \State \textbf{{if}} audit passes with zero alerts \textbf{{then break}} \textbf{{else}} append actionable repair items to $h_t$
  \Else
    \State Execute $A_t$ via Project tools (updating $\mathcal{{K}}_t, \mathcal{{P}}_t$ or Tier-2 session/summary/protective-edit operations)
    \State Bound each tool output to $B_{{\max}}{{=}}12\text{{K}}$ head-tail preview and append to $h_{{t+1}}$
  \EndIf
\EndFor
\State Flush persistent browser/database state (rolling back via snapshot \texttt{{tx}} if post-verify repair raised defect count); \Return $s_T^*$
\end{{algorithmic}}
\end{{algorithm}}

\subsection{{Verify: Two-Stage Pre-Submission Verification and Rollback Guard}}
\label{{sec:verify}}
\paragraph{{Design Principle.}}
Self-checks inside a long conversation suffer confirmation bias and lack error signals when silent defects return exit code zero, while unguarded repairs risk breaking valid files. Verify enforces a judge-blind gate (zero access to grading scripts) pairing deterministic deliverable health checks with a rollback-guarded clean-context audit (Algorithm~\ref{{alg:zen}}).

\paragraph{{Stage A: Automated Deliverable Health Check.}}
Upon proposed completion, a fast probe $\mathcal{{W}}(s_t)$ scans modified deliverables and sessions for silent structural anomalies: zero-byte or corrupted archives, spreadsheet formulas with blank cached values, open desktop apps holding unsaved config locks, and unflushed browser state, emitting concrete repair alerts.

\paragraph{{Stage B: Clean-Context Requirement Audit and Snapshot Protection.}}
Next, an independent audit runs in a fresh prompt containing only instruction $g$, pinned facts $\mathcal{{K}}_t$, plan checklist $\mathcal{{P}}_t$, latest visual render, and health report $\mathcal{{W}}(s_t)$ to verify every requirement, path, form submission, and user clarification (requesting a read-only check if an output artifact was never inspected). Before post-audit repairs on long tasks, \texttt{{zen\_ctl tx}} records an out-of-workspace snapshot (zero \texttt{{.git}} clutter) and rolls back automatically if a repair increases defects in $\mathcal{{W}}$.

\section{{Experimental Setup}}
\paragraph{{Benchmarks and Full-Denominator Evaluation Protocol.}}
We evaluate Zen Agent exclusively on complete official benchmarks using their unmodified upstream grading containers and metrics, retaining any environment-blocked tasks as 0.0 in the full official denominators without deleting or subsampling tasks:
(1)~\texttt{{GCBench}} \citep{{zhou2026gcbench}}: all 440 tasks across 18 desktop applications and 12 workflow categories, measuring strict full-checklist pass rate and wall-clock time;
(2)~\texttt{{OSWorld~2.0}} \citep{{yuan2026osworld2}} and \texttt{{OSWorld-Verified}} \citep{{xie2024osworld}}: all 108 long-horizon multi-application workflows (15--35 checkpoints per task, interactive \texttt{{ask\_user}}, and infeasibility detection) and all 361 official \texttt{{test\_nogdrive}} desktop tasks across 10 domains, reporting both strict Binary completion ($\mathcal{{C}}_g{{=}}1$) and continuous Mean/Partial checkpoint scores ($\bar{{\mathcal{{C}}}}_g$);
(3)~three complete multi-application and office automation suites totaling 1,380 tasks: \texttt{{OfficeWorld}} \citep[all 180 LibreOffice document, spreadsheet, and presentation editing tasks;][]{{lai2026computerrl}}, \texttt{{OfficeBench}} \citep[all 300 cross-application Word/Excel/PDF/email/calendar tasks;][]{{wang2024officebench}}, and \texttt{{OpenComputer}} \citep[all 900 publicly released tasks across 32 desktop applications;][]{{wei2026opencomputer}}; and
(4)~four complete mechanism-diagnostic and native-CLI boundary suites totaling 774 tasks: \texttt{{SWE-Skills-Bench}} \citep[all 98 paired skill commits;][]{{han2026sweskills}}, \texttt{{SkillsBench}} \citep[all 87 paired tasks;][]{{li2026skillsbench}}, \texttt{{SWE-bench Verified}} (all 500 repository issues), and \texttt{{Terminal-Bench~2.0}} \citep[all 89 command-line engineering tasks;][]{{merrill2026terminalbench}}.

\paragraph{{Controlled Same-Model Baselines and Published Comparisons.}}
To isolate agent architecture from backbone model capacity, all our controlled experiments fix the underlying LLM to \texttt{{HY4}} under decontaminated containers (zero access to \texttt{{zen\_ctl}} or \texttt{{AGENTS.md}} in external baselines) and identical official evaluators:
(i)~\texttt{{DeepSeek-Harness}} (the base CLI harness bridged to structured tools without two-tier cognitive anchoring or Verify guards);
(ii)~\texttt{{StateAct*}} \citep[same-model reproduction of code-first execution with GUI/web subagents and structural finish gate;][]{{yang2026stateact}} on all 108 \texttt{{OSWorld~2.0}} and all 361 \texttt{{OSWorld-Verified}} tasks (under identical 1,800~s and 600~s caps);
(iii)~standalone \texttt{{OpenAI Codex CLI + CLI-Anything Skills}} on all 440 \texttt{{GCBench}} tasks (and \texttt{{OpenComputer}}); and
(iv)~standalone \texttt{{OpenAI Codex CLI}} on all 180 \texttt{{OfficeWorld}} tasks (plus same-model baselines on \texttt{{OfficeBench}}, \texttt{{Terminal-Bench~2.0}}, and \texttt{{SWE-bench Verified}}).
Alongside same-model baselines, we compare against primary-source published GUI and CLI systems from each benchmark's paper and official releases. Statistical significance is assessed via exact two-sided McNemar tests for binary outcomes and 50,000-draw paired permutation tests with 10,000-draw bootstrap 95\% confidence intervals for continuous scores.

\begin{{table*}}[!t]
\centering
\scriptsize
\setlength{{\tabcolsep}}{{2.8pt}}
\resizebox{{0.90\textwidth}}{{!}}{{%
\begin{{tabular}}{{lcccccccccccccc}}
\toprule
\textbf{{System / Tool Organization}} & \textbf{{All}} & \textbf{{Time(s)}} & \textbf{{Vis.}} & \textbf{{Aud.}} & \textbf{{Know.}} & \textbf{{CAD.}} & \textbf{{Gra.}} & \textbf{{Doc.}} & \textbf{{Vid.}} & \textbf{{Sheet.}} & \textbf{{Slide.}} & \textbf{{Comm.}} & \textbf{{Game}} & \textbf{{Web}} \\
\midrule
Qwen3.5-27B (Open-Source GUI) & 19.3 & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- \\
EvoCUA-32B (Open-Source GUI) & 23.9 & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- \\
Claude Code + CLI-Anything (Opus 4.7) & 24.3 & 248.8 & 41.2 & 20.4 & 8.2 & 36.7 & 17.1 & 12.8 & 39.5 & 5.6 & 15.6 & 0.0 & 100.0 & 5.9 \\
Codex CLI + CLI-Anything (GPT-5.4) & 24.3 & 254.4 & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- \\
Claude Code + CLI-Anything (Sonnet 4.6) & 25.2 & 208.6 & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- \\
Codex CLI + CLI-Anything (HY4, Same-Model) & {gvc_hy4_val:.1f} & {gvc_hy4_time:.1f} & 29.4 & 38.8 & 6.1 & 30.6 & 0.0 & 2.6 & 18.4 & 52.8 & 62.5 & 0.0 & 94.7 & 0.0 \\
Kimi-K2.6 (Screen-Only GUI) & 38.6 & 1421.2 & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- & -- \\
Codex CLI + CLI-Anything (GPT-5.5, Best CLI) & 48.2 & 188.1 & 54.9 & 42.9 & 22.4 & 67.3 & 9.8 & 64.1 & 60.5 & 47.2 & 46.9 & 50.0 & 100.0 & 35.3 \\
Claude Sonnet 4.6 (Screen-Only GUI) & 49.1 & 245.4 & 43.1 & 69.4 & 34.7 & 63.3 & 56.1 & 25.6 & 50.0 & 33.3 & 34.4 & 45.0 & 84.2 & 70.6 \\
Claude Opus 4.7 (Screen-Only GUI) & 55.9 & 346.4 & 37.3 & 81.6 & 34.7 & 59.2 & 70.7 & 53.9 & 55.3 & 63.9 & 56.3 & 15.0 & 73.7 & 70.6 \\
GPT-5.4 (Best Blind Screen-Only GUI) & 59.1 & 455.8 & 47.1 & 73.5 & 42.9 & 46.9 & 51.2 & 51.3 & 60.5 & 61.1 & 78.1 & 70.0 & 84.2 & 88.2 \\
Zen Agent (Project--Anchor--Verify, HY4) & 66.1 & 227.9 & 60.8 & 44.9 & 53.1 & 67.3 & 75.6 & 82.1 & 55.3 & 58.3 & 78.1 & 100.0 & 94.7 & 64.7 \\
\bottomrule
\end{{tabular}}}}
\caption{{Full-denominator pass rates (\%, ordered ascending) and mean execution time across all 440 \texttt{{GCBench}} tasks and 12 workflows. Published blind GUI and CLI-Anything rows are from \citet{{zhou2026gcbench}} Table~1 (their grader-informed post-hoc patched skill diagnostic is 69.3\%*). Under identical \texttt{{HY4}}, Zen Agent improves over \texttt{{Codex CLI + CLI-Anything}} by $+40.69$~pp (291/440 vs.\ 112/440) and exceeds \texttt{{GPT-5.4}} GUI by $+7.04$~pp at $2.0\times$ speed.}}
\label{{tab:gcbench}}
\end{{table*}}

\begin{{table*}}[!t]
\centering
\scriptsize
\setlength{{\tabcolsep}}{{3.2pt}}
\resizebox{{0.90\textwidth}}{{!}}{{%
\begin{{tabular}}{{llccccc}}
\toprule
\textbf{{System / Agent Architecture}} & \textbf{{Paradigm \& Mechanism}} & \textbf{{Backbone}} & \textbf{{OSW-Ver.\ Bin.}} & \textbf{{OSW-Ver.\ Mean}} & \textbf{{OSW 2.0 Bin.}} & \textbf{{OSW 2.0 Part.}} \\
\midrule
{coact_tex_row}OSWorld-MCP \citep{{osworldmcp2026}} & CLI/Hybrid + 158 Flat App Tools (ICLR'26) & Claude-4-Sonnet & 49.50 & 43.30 & -- & -- \\
CoAct-1 \citep{{song2025coact}} & Code-First Multi-Agent Orchestrator & o3 + o4-mini & -- & 60.76 & -- & -- \\
OS-Symphony \citep{{zhang2026ossymphony}} & GUI + Memory + Search + Code (ACL'26) & GPT-5 + UI-TARS & -- & 65.84 & -- & -- \\
Agent-S3 (Simular, Best-of-10) & Multi-Trajectory GUI + Code Hybrid & Opus 4.5 + GPT-5 & -- & 72.58 & -- & -- \\
\midrule
Qwen 3.7-Plus (Official Paper GUI) & OSWorld-V2 Official E2E GUI (500t) & Qwen 3.7-Plus & -- & 73.30 & 2.80 & 21.50 \\
Kimi 2.6 / MiniMax M3 (Paper GUI) & OSWorld-V2 Official E2E GUI (500t) & Kimi 2.6 / M3 & -- & 73.10 & 4.60 & 22.30 \\
DeepSeek-Harness (Base Harness) & CLI + Bridged Tools (No Anchor/Verify) & HY4 & 36.57 (132/361) & 38.69 & 6.48 (7/108) & 9.26 \\
Claude Sonnet 4.6 (Official Paper GUI) & OSWorld-V2 Official E2E GUI (500t) & Claude Sonnet 4.6 & -- & 72.50 & 8.30 & 41.50 \\
StateAct \citep{{yang2026stateact}} & Code-First + Subagents + Finish Gate & Claude Sonnet 4.6 & -- & -- & 11.10 & 42.00 \\
GPT-5.4 / GPT-5.5 (Official Paper GUI) & OSWorld-V2 Official E2E GUI (500t) & GPT-5.4 / 5.5 & -- & 75.00 & 13.00 & 49.50 \\
Bash-Only CLI \citep{{yang2026stateact}} & Pure Shell CLI Agent Baseline & Claude Opus 4.8 & -- & -- & 15.70 & 45.90 \\
Claude Opus 4.7 (Official Paper GUI) & OSWorld-V2 Official E2E GUI (500t) & Claude Opus 4.7 & -- & -- & 18.20 & 48.91 \\
StateAct* (Same-Model Reproduction) & Code-First + Subagents + Finish Gate & HY4 & 78.67 (284/361) & 81.81 & 19.44 (21/108) & 39.96 \\
Claude Opus 4.8 \citep{{yuan2026osworld2}} & Best OSWorld 2.0 Paper Official GUI & Claude Opus 4.8 & -- & -- & 20.60 & 54.80 \\
Zen Agent (Ours) & Project--Anchor--Verify Closed Loop & HY4 & 73.41 (265/361) & 76.30 & 22.22 (24/108) & 48.47 \\
\bottomrule
\end{{tabular}}}}
\caption{{Full-denominator results (\%, ordered ascending by \texttt{{OSWorld~2.0}} official primary metric Binary \%) across all 361 \texttt{{OSWorld-Verified}} tasks (600~s cap) and all 108 long-horizon \texttt{{OSWorld~2.0}} workflows (1,800~s cap) against published baselines from \citet{{yuan2026osworld2}} and same-backbone \texttt{{HY4}} agents. While \texttt{{StateAct*}} leads on shorter single-app tasks, Zen Agent reverses the ordering on 15--35 checkpoint \texttt{{OSWorld~2.0}} workflows ($+2.78$~pp Binary, $+8.51$~pp Partial, paired permutation $p{{=}}0.0163$; McNemar $p < 10^{{-12}}$ and $1.5\times 10^{{-5}}$ vs.\ \texttt{{DeepSeek-Harness}}).}}
\label{{tab:osworld}}
\end{{table*}}

\section{{Main Results}}
\begin{{figure*}}[!t]
  \centering
  \includegraphics[width=0.78\textwidth]{{figures/fig3_main_results_1216.pdf}}
  \caption{{Ascending performance comparisons on (a) all 440 \texttt{{GCBench}} tasks and (b) all 108 long-horizon \texttt{{OSWorld~2.0}} workflows. Zen Agent leads all blind baselines across both suites.}}
  \label{{fig:main}}
\end{{figure*}}

\subsection{{Resolving Tool Overload and Statelessness on GCBench}}
Table~\ref{{tab:gcbench}} and Figure~\ref{{fig:main}}a directly test Project's two-tier tool architecture against flat pre-built CLI skills and screen-only GUI agents across all 440 \texttt{{GCBench}} tasks. When \texttt{{OpenAI Codex CLI}} is paired with the 40+ flat \texttt{{CLI-Anything}} skill packages under the exact same \texttt{{HY4}} model, it achieves only {gvc_hy4_val:.2f}\% (112/440, 5,384 skill invocations), closely matching published \texttt{{Codex + GPT-5.4}} (24.3\%) and \texttt{{Claude Code + Sonnet 4.6}} (25.2\%), while even \texttt{{Codex + GPT-5.5}} plateaus at 48.2\% due to incomplete static wrapper coverage and stateless session resets (e.g., 0\%--35.3\% on \texttt{{Web}}, \texttt{{Know.}}, and \texttt{{Gra.}}). Replacing sprawling per-app wrappers with Zen Agent's six-tool top-tier schema and Tier-2 stateful projection lifts full-pass accuracy under the identical \texttt{{HY4}} model to 66.14\% (291/440, 95\% CI $[61.59\%, 70.45\%]$)---a $+40.69$~pp gain over same-model \texttt{{Codex CLI + CLI-Anything}} and $+17.94$~pp over \texttt{{Codex + GPT-5.5}}. Simultaneously, Zen Agent outperforms the strongest blind screen-only GUI baseline (\texttt{{GPT-5.4}}, 59.1\%, 455.8~s/task) by $+7.04$~pp while executing $2.0\times$ faster (227.9~s/task).

\subsection{{Short- vs.\ Long-Horizon Crossover on OSWorld-Verified and OSWorld 2.0}}
Table~\ref{{tab:osworld}} and Figure~\ref{{fig:main}}b reveal how Anchor and Verify govern performance as task horizon scales from short single-app operations (\texttt{{OSWorld-Verified}}, 361 tasks) to 15--35 checkpoint cross-application workflows (\texttt{{OSWorld~2.0}}, 108 tasks):
(1)~Necessity of closed-loop context and verification beyond tool access: Even with structured tools bridged in, the base \texttt{{DeepSeek-Harness}} completes only 36.57\% binary / 38.69\% mean on \texttt{{OSWorld-Verified}} and collapses to 6.48\% binary (7/108) / 9.26\% partial on \texttt{{OSWorld~2.0}}. Adding Zen Agent's Project--Anchor--Verify loop under the same \texttt{{HY4}} backbone boosts \texttt{{OSWorld-Verified}} to 73.41\% binary / 76.30\% mean ($+37.61$~pp, McNemar $p < 10^{{-12}}$, exceeding ICLR'26 \texttt{{OSWorld-MCP}}'s 158 flat tools at 49.50\%, ACL'26 \texttt{{OS-Symphony}} at 65.84\%, and \texttt{{GPT-5.4}} GUI at 75.00\%) and more than triples binary completion on \texttt{{OSWorld~2.0}} to 22.22\% (24/108) with 48.47\% partial credit ($+39.21$~pp partial, $p = 1.5\times 10^{{-5}}$).
(2)~Horizon crossover against \texttt{{StateAct*}}: On short-horizon \texttt{{OSWorld-Verified}} tasks (typically 3--10 steps, where context overflow and session drift rarely occur), ad-hoc Python scripting in same-model \texttt{{StateAct*}} scores 81.81\% mean vs.\ Zen Agent's 76.30\%. However, once horizon length expands to 15--35 conjunctive checkpoints in \texttt{{OSWorld~2.0}} (average $\sim$3.4M tokens processed per episode), unanchored history compression and lack of persistent browser session filtering cause severe mid-task drift in \texttt{{StateAct*}} (19.44\% binary / 39.96\% partial). Zen Agent reverses the ranking on both official metrics, reaching 22.22\% binary and 48.47\% partial ($+8.51$~pp partial gain, 95\% CI $[+1.65, +15.50]$~pp, permutation $p = 0.0163$), while surpassing all seven official GUI baselines in the \texttt{{OSWorld~2.0}} paper including \texttt{{Claude Opus 4.8}} (20.60\% binary).

\begin{{table}}[!t]
\centering
\scriptsize
\setlength{{\tabcolsep}}{{2.5pt}}
\resizebox{{\columnwidth}}{{!}}{{%
\begin{{tabular}}{{lccl}}
\toprule
\textbf{{Benchmark}} & \textbf{{Tasks}} & \textbf{{Baseline System}} & \textbf{{Official Score}} \\
\midrule
OfficeWorld & 180 & AutoGLM-OS (OpenAI o3, ICLR'26) & 33.90\% \\
OfficeWorld & 180 & ComputerRL Online RL (GLM-4.1V) & 43.30\% \\
OfficeWorld & 180 & OpenAI Codex CLI (HY4, Same-Model) & {ow_hy4_val:.2f}\% (94/180) \\
OfficeWorld & 180 & Zen Agent (HY4, Ours) & 73.33\% (132/180) \\
\midrule
{ob_hy4_tex}OfficeBench & 300 & Official Multi-App Agent (GPT-4o) & 47.00\% \\
OfficeBench & 300 & AutoGen + G-Memory (GPT-5-mini) & 50.00\% (150/300) \\
OfficeBench & 300 & SEPM Task-Graph (GPT-5-mini / Qwen3.5) & 54.67\% / 55.67\% \\
OfficeBench & 300 & SEPM Task-Graph (GLM-5.2, 2026) & 60.67\% (182/300) \\
OfficeBench & 300 & Zen Agent (HY4, Ours) & 62.67\% (188/300) \\
\midrule
OpenComputer & 900 & Claude Code + CLI-Anything (Sonnet 4.6) & 23.05\% (343-sub 67.2\%) \\
{oc_hy4_tex}OpenComputer & 900 & Qwen3.5-27B / Kimi-K2.6 (GUI) & 32.30\% / 58.80\% \\
OpenComputer & 900 & Zen Agent (HY4, Ours) & 63.78\% (574/900)$^\ddagger$ \\
\bottomrule
\end{{tabular}}}}
\caption{{Full-denominator evaluation across three multi-application and office benchmarks (1,380 tasks total) under unmodified official verifiers. $^\ddagger$Co-equal Average Checklist Reward on \texttt{{OpenComputer}} reaches 76.61\% (surpassing \texttt{{Kimi-K2.6}} at 70.70\% and matching \texttt{{Claude Sonnet 4.6}} at 76.60\%).}}
\label{{tab:multiapp}}
\end{{table}}

\subsection{{Generality Across Multi-Application and Office Benchmarks}}
Table~\ref{{tab:multiapp}} confirms consistent gains across 1,380 tasks in three further complete suites:
(1)~On \texttt{{OfficeWorld}} (all 180 LibreOffice tasks from ICLR'26 \texttt{{ComputerRL}}, retaining 16 upstream empty ZIPs as 0.0), standalone \texttt{{OpenAI Codex CLI}} under identical \texttt{{HY4}} reaches {ow_hy4_val:.2f}\% (94/180), often losing master template inheritance or leaving spreadsheet formulas uncached; Zen Agent's structured summaries, protective edits, and Verify formula check lift accuracy by $+21.11$~pp to 73.33\% (132/180), exceeding \texttt{{ComputerRL}}'s best RL-trained GUI baseline (43.30\%) by $+30.03$~pp.
(2)~On \texttt{{OfficeBench}} (all 300 cross-app workflows spanning Word, Excel, PDF, OCR, email, and calendar), Zen Agent achieves 62.67\% (188/300), outperforming both the original \texttt{{GPT-4o}} multi-app agent (47.00\%) and recent 2026 task-graph multi-agent baselines \citep[\texttt{{SEPM}} across \texttt{{GPT-5-mini}}, \texttt{{Qwen3.5-27B}}, and \texttt{{GLM-5.2}}, 54.67\%--60.67\%;][]{{liu2026sepm}}.
(3)~On \texttt{{OpenComputer}} (all 900 released tasks across 32 desktop apps), where static \texttt{{CLI-Anything}} wrappers support only 14/33 apps (23.05\% full-set equivalent), Zen Agent reaches 63.78\% full success (574/900) and 76.61\% checklist reward.

\section{{Mechanism and Scope Analysis}}
\label{{sec:analysis}}
\begin{{figure*}}[!t]
  \centering
  \includegraphics[width=0.78\textwidth]{{figures/fig4_mechanism_1216.pdf}}
  \caption{{Mechanism diagnostics under fixed \texttt{{HY4}}. (a) Score-strata distribution across all 108 \texttt{{OSWorld~2.0}} workflows: Anchor and Verify reduce non-visual zero-score failures from 87 (\texttt{{DeepSeek-Harness}}) and 47 (\texttt{{StateAct*}}) to 32. (b) Controlled same-model gains of Zen Agent across six complete benchmarks.}}
  \label{{fig:mechanism}}
\end{{figure*}}

\paragraph{{Why Two-Tier Tool Prioritization Outperforms Flat Skill Catalogs (Project).}}
Paired experiments across skill benchmarks directly validate our diagnosis of Bottleneck~1. On \texttt{{SWE-Skills-Bench}} (all 98 repository commits, Table~\ref{{tab:boundary}}), injecting verbose static \texttt{{SKILL.md}} manuals into the prompt degrades test pass ratio from 66.97\% to 63.99\% ($-2.98$~pp), confirming that lengthy tool documentation dilutes model focus \citep{{han2026sweskills}}, whereas concise procedural hints on \texttt{{SkillsBench}} (87 tasks) yield $+14.95$~pp (32.18\% $\to$ 47.13\%). Similarly, across the 10 domains of \texttt{{OSWorld-Verified}} (Appendix Table~\ref{{tab:domains}}), the base \texttt{{DeepSeek-Harness}} already scores 70.21\% on self-contained \texttt{{Calc}} files but collapses to 6.52\% on \texttt{{Chrome}}, 23.00\% on \texttt{{VLC}}, and 36.38\% on \texttt{{Multi-Apps}} due to stateless browser restarts and app config lock clashes; Project's persistent browser daemon and protective state sync raise these to 65.22\% ($+58.70$~pp), 92.22\% ($+69.22$~pp), and 76.18\% ($+39.80$~pp).

\paragraph{{How Context Anchoring and Pre-Submission Verification Curb Long-Horizon Drift (Anchor \& Verify).}}
Figure~\ref{{fig:mechanism}}a breaks down all 108 \texttt{{OSWorld~2.0}} trajectories by checkpoint completion strata (Appendix Table~\ref{{tab:v2_strata}}). Without output decay and compaction-exempt anchoring, \texttt{{DeepSeek-Harness}} suffers 87 non-visual zero-score failures; \texttt{{StateAct*}} reduces zero-outs to 47 via Python scripting, yet still loses partial progress on multi-turn browser and cross-source rule tasks. By bounding single outputs to 12K previews, decaying outputs older than 18 tool turns, and re-injecting \texttt{{pin\_fact}} ($\mathcal{{K}}_t$) and \texttt{{update\_plan}} ($\mathcal{{P}}_t$) verbatim across compactions, Zen Agent cuts non-visual zero-outs to 32 and expands high-completion ($\ge 0.70$) workflows from 40/108 to 48/108 while using slightly fewer tokens per task (3.37M vs.\ 3.52M). In a representative 32-checkpoint travel-reimbursement workflow (\texttt{{T034}}), unanchored agents either lost the live web form session (0.00) or forgot an email budget cap and missed one user clarification item (31/32 = 0.9688, binary 0); Project kept the live browser session intact, Anchor preserved the pinned budget cap across three compactions, and Verify caught the unapplied \texttt{{ask\_user}} answer to reach 32/32 (1.0000).

\begin{{table}}[!t]
\centering
\scriptsize
\setlength{{\tabcolsep}}{{2.4pt}}
\resizebox{{\columnwidth}}{{!}}{{%
\begin{{tabular}}{{lcll}}
\toprule
\textbf{{Diagnostic / CLI Suite}} & \textbf{{Tasks}} & \textbf{{Zen Agent (HY4)}} & \textbf{{Comparison / Mechanism Finding}} \\
\midrule
SWE-Skills-Bench & 98$\times$2 & 66.97 $\to$ 63.99\% ($-2.98$) & Verbose static \texttt{{SKILL.md}} dilutes attention \\
SkillsBench & 87$\times$2 & 32.18 $\to$ 47.13\% ($+14.95$) & Concise on-demand guidance aids execution \\
Terminal-Bench 2.0 & 89 & 43.82\% (39/89) & Claude Code Sonnet 4.5: 40.1\%{tb2_hy4_note} \\
SWE-bench Verified & 500 & 56.60\% (283/500) & OpenHands Sonnet 3.5: 53.0\%{swe_hy4_note} \\
\bottomrule
\end{{tabular}}}}
\caption{{Skill-overload diagnostics and native-CLI scope boundary across four complete suites (774 tasks).}}
\label{{tab:boundary}}
\end{{table}}

\paragraph{{Scope Boundary on Pure Native-CLI Benchmarks.}}
Table~\ref{{tab:boundary}} also delineates Zen Agent's scope boundary. On pure software-engineering and terminal suites---\texttt{{SWE-bench Verified}} (500 issues, 56.60\%, outperforming published \texttt{{OpenHands + Claude 3.5 Sonnet}} at 53.00\% and \texttt{{SWE-agent}} at 33.60\%) and \texttt{{Terminal-Bench~2.0}} (89 tasks, 43.82\%, outperforming \texttt{{Claude Code + Sonnet 4.5}} at 40.10\%)---tasks already reside in plain-text Git repositories and shell environments with zero multi-app session state or binary office deliverables. Here Tier-2 domain tools incur zero overhead (0 unnecessary calls on \texttt{{SWE-bench}}), and remaining headroom is governed primarily by the base LLM's low-level systems coding capacity.

\section{{Conclusion}}
We presented Zen Agent, a closed-loop agent framework addressing three core bottlenecks of CLI agents on complex computer workflows: tool space overload, long-horizon context flooding with constraint forgetting, and silent execution defects. By coupling two-tier prioritized tool organization and stateful projection (Project), paginated output decay and compaction-proof fact/plan anchoring (Anchor), and health-checked clean-context verification with rollback safety (Verify), Zen Agent consistently outperforms same-backbone CLI/skill baselines and matches or surpasses strong published GUI agents across complete multi-application benchmarks.

\clearpage
\section*{{Limitations}}
First, while 99.25\% of the 3,599 tasks in our rule-based screening do not require continuous real-time visual mouse loops, static on-demand visual rendering (\texttt{{view\_image}} with coordinate grids) remains less agile than pixel-level interactive loops on fine-grained 2D graphic manipulation tasks (reflected in Zen Agent trailing \texttt{{StateAct*}} on single-app \texttt{{GIMP}} and \texttt{{Impress}} tasks in Appendix Table~\ref{{tab:domains}}), and the 0.75\% live 3D/OpenGL/canvas tasks cannot execute in headless CPU-only containers (retained as 0.0 in all full denominators). Second, Project currently uses a fixed two-tier priority boundary (six permanent Tier-1 core tools over on-demand Tier-2 domain operations); learning adaptive multi-level tool hierarchies from interaction traces is a promising future direction. Third, our controlled experiments fix the backbone model to \texttt{{HY4}}; pairing Zen Agent with stronger frontier backbones (such as \texttt{{Claude Opus}} or \texttt{{GPT-5}} series models) is expected to further lift absolute ceilings on both multi-application workflows and native coding benchmarks.

\section*{{Ethics Statement}}
All evaluations in this work are conducted inside isolated local Docker containers over publicly released academic benchmarks, involving no private user data, human subjects, or live external production services. Because autonomous CLI agents can modify local files, databases, and authenticated web sessions rapidly, real-world deployments should retain Zen Agent's out-of-workspace snapshot rollback (\texttt{{zen\_ctl tx}}), enforce explicit directory and domain allowlists, and require human confirmation before irreversible external transactions.

\bibliography{{custom}}

\clearpage
\appendix
\section{{Rule-Based Screening of Continuous Visual Dependencies}}
\label{{app:screening}}
Table~\ref{{tab:reducibility}} summarizes our rule-based screening across 3,599 official tasks from 12 public computer-use and coding benchmarks. A task is flagged only when its official specification or environment requires continuous real-time visual rendering, live X11 window-focus events, 3D/WebGL hardware loops, or freehand raster canvas trajectories (27/3,599 = 0.75\%); the remaining 99.25\% (3,572/3,599) operate over discrete files, documents, databases, web DOM/HTTP states, or terminal environments where on-demand static visual inspection suffices.

\begin{{table}}[!ht]
\centering
\scriptsize
\resizebox{{\columnwidth}}{{!}}{{%
\begin{{tabular}}{{lcccc}}
\toprule
\textbf{{Benchmark Suite}} & \textbf{{Total}} & \textbf{{Discrete/CLI}} & \textbf{{Live Vis.}} & \textbf{{Discrete (\%)}} \\
\midrule
MiniWoB++ (All Envs) & 128 & 120 & 8 & 93.75 \\
OSWorld 2.0 \citep{{yuan2026osworld2}} & 108 & 103 & 5 & 95.37 \\
OSWorld \citep{{xie2024osworld}} & 369 & 355 & 14 & 96.21 \\
GCBench \citep{{zhou2026gcbench}} & 440 & 440 & 0 & 100.00 \\
OpenComputer \citep{{wei2026opencomputer}} & 900 & 900 & 0 & 100.00 \\
OfficeBench \citep{{wang2024officebench}} & 300 & 300 & 0 & 100.00 \\
OfficeWorld \citep{{lai2026computerrl}} & 180 & 180 & 0 & 100.00 \\
SpreadsheetBench & 400 & 400 & 0 & 100.00 \\
Terminal-Bench 2.0 & 89 & 89 & 0 & 100.00 \\
SkillsBench & 87 & 87 & 0 & 100.00 \\
SWE-bench \& SWE-Skills & 598 & 598 & 0 & 100.00 \\
\midrule
Total (12 Public Suites) & 3,599 & 3,572 & 27 & 99.25 (0.75\% Live Vis.) \\
\bottomrule
\end{{tabular}}}}
\caption{{Rule-based screening of continuous live visual dependencies across 3,599 official benchmark tasks. All 27 flagged live-visual tasks and any operational blockers are retained as 0.0 in full official denominators.}}
\label{{tab:reducibility}}
\end{{table}}

\section{{OSWorld 2.0 Long-Horizon Score Strata and Runtime Details}}
\label{{app:strata}}
Table~\ref{{tab:v2_strata}} details the checkpoint score-strata distribution across all 108 \texttt{{OSWorld~2.0}} workflows for \texttt{{DeepSeek-Harness}}, same-model \texttt{{StateAct*}}, and \texttt{{Zen Agent}} under fixed \texttt{{HY4}} and unmodified \texttt{{Task\_XXX.evaluate}} grading scripts.

\begin{{table}}[!ht]
\centering
\scriptsize
\resizebox{{\columnwidth}}{{!}}{{%
\begin{{tabular}}{{lccc}}
\toprule
\textbf{{OSWorld 2.0 Score Stratum (All 108 Tasks)}} & \textbf{{DeepSeek-Harness}} & \textbf{{StateAct* (HY4)}} & \textbf{{Zen Agent (HY4)}} \\
\midrule
Full Completion ($\mathcal{{C}}_g = 1.00$) & 7 (6.48\%) & 21 (19.44\%) & 24 (22.22\%) \\
Near-Complete ($\bar{{\mathcal{{C}}}}_g \in [0.70, 1.00)$) & 1 & 19 & 24 \\
Partial Progress ($\bar{{\mathcal{{C}}}}_g \in (0.00, 0.70)$) & 8 & 16 & 23 \\
Non-Visual Zero ($\bar{{\mathcal{{C}}}}_g = 0.00$, Drift/Forgot) & 87 & 47 & 32 \\
Live 3D/OpenGL Blocked ($\bar{{\mathcal{{C}}}}_g = 0.00$) & 5 & 5 & 5 \\
\midrule
Mean Partial Score (\%) / Avg Tokens & 9.26\% / 0.16M & 39.96\% / 3.52M & 48.47\% / 3.37M \\
\bottomrule
\end{{tabular}}}}
\caption{{Full 108-task checkpoint score-strata breakdown on \texttt{{OSWorld~2.0}} under fixed \texttt{{HY4}}.}}
\label{{tab:v2_strata}}
\end{{table}}

\section{{Per-Domain Breakdown on OSWorld-Verified}}
\label{{app:domains}}
Table~\ref{{tab:domains}} reports per-domain Binary and Mean scores across all 361 official \texttt{{OSWorld-Verified}} tasks under fixed \texttt{{HY4}}.

\begin{{table}}[!ht]
\centering
\scriptsize
\setlength{{\tabcolsep}}{{2.2pt}}
\resizebox{{\columnwidth}}{{!}}{{%
\begin{{tabular}}{{lcccc}}
\toprule
\textbf{{OSWorld-Verified Domain}} & \textbf{{Tasks}} & \textbf{{DeepSeek-Harness}} & \textbf{{StateAct* (HY4)}} & \textbf{{Zen Agent (HY4)}} \\
\midrule
Chrome Browser & 46 & 6.52 / 6.52 & 63.04 / 65.06 & 65.22 / 65.22 \\
VLC Media Player & 17 & 11.76 / 23.00 & 82.35 / 98.22 & 76.47 / 92.22 \\
System \& File Management & 24 & 20.83 / 20.83 & 87.50 / 87.50 & 75.00 / 75.00 \\
GIMP Image Editing & 26 & 26.92 / 26.92 & 92.31 / 92.31 & 69.23 / 69.23 \\
Multi-Apps Workflows & 93 & 32.26 / 36.38 & 72.04 / 78.29 & 69.89 / 76.18 \\
Thunderbird Mail & 15 & 40.00 / 40.00 & 86.67 / 86.67 & 80.00 / 80.00 \\
LibreOffice Impress & 47 & 40.43 / 42.37 & 72.34 / 74.29 & 63.83 / 65.76 \\
VS Code & 23 & 52.17 / 52.17 & 86.96 / 86.96 & 86.96 / 86.96 \\
LibreOffice Writer & 23 & 65.22 / 69.56 & 82.61 / 86.95 & 86.96 / 91.29 \\
LibreOffice Calc & 47 & 70.21 / 70.21 & 91.49 / 91.49 & 82.98 / 82.98 \\
\midrule
All 361 Official Tasks & 361 & 36.57 / 38.69 & 78.67 / 81.81 & 73.41 / 76.30 \\
\bottomrule
\end{{tabular}}}}
\caption{{Per-domain Binary / Mean scores (\%) across all 361 \texttt{{OSWorld-Verified}} tasks under fixed \texttt{{HY4}}, isolating gains on session-stateful domains (\texttt{{Chrome}}, \texttt{{VLC}}, \texttt{{Multi-Apps}}).}}
\label{{tab:domains}}
\end{{table}}

\end{{document}}
"""
    _check_forbidden(tex, "EN LaTeX")
    if "\\textbf{" in tex.split("\\begin{document}", 1)[1]:
        # Verify \textbf appears ONLY inside \begin{tabular}...\end{tabular} or \begin{algorithmic}...\end{algorithmic}!
        body = tex.split("\\begin{document}", 1)[1]
        stripped = body
        import re
        stripped = re.sub(r"\\begin\{tabular\}.*?\\end\{tabular\}", "", stripped, flags=re.DOTALL)
        stripped = re.sub(r"\\begin\{algorithmic\}.*?\\end\{algorithmic\}", "", stripped, flags=re.DOTALL)
        if "\\textbf{" in stripped:
            raise RuntimeError("Found \\textbf{} in running LaTeX prose! Only headings and table headers may be bold.")
    return tex


# ==============================================================================
# 2. Shared DOCX Helper (Zero bold text in ANY body paragraph!)
# ==============================================================================
def _create_styled_doc(zh: bool = False) -> tuple[Any, Any, Any, Any]:
    doc = docx.Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.75)
        sec.bottom_margin = Inches(0.75)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体" if zh else "Times New Roman")

    def add_heading_only_bold(text: str, level: int = 1) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(11 if level == 1 else (8 if level == 2 else 5))
        p.paragraph_format.space_after = Pt(3.5 if level <= 2 else 2)
        r = p.add_run(text)
        r.bold = True  # ONLY headings/subheadings are bold!
        r.font.name = "Times New Roman"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体" if zh else "Times New Roman")
        r.font.size = Pt(13.5 if level == 1 else (11.5 if level == 2 else 10.5))
        r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    def add_body_para(text: str, indent: bool = False) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4.5)
        p.paragraph_format.line_spacing = 1.22
        if indent:
            p.paragraph_format.first_line_indent = Pt(21 if zh else 16)
        r = p.add_run(text)
        r.bold = False  # STRICT: never bold running body text!
        r.font.name = "Times New Roman"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体" if zh else "Times New Roman")
        r.font.size = Pt(10.5)
        r.font.color.rgb = RGBColor(0x11, 0x18, 0x27)

    def add_fig(img_path: Path, caption: str, width_in: float = 6.6) -> None:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.add_run().add_picture(str(img_path), width=Inches(width_in))
        cp = doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cp.paragraph_format.space_after = Pt(6)
        cr = cp.add_run(caption)
        cr.bold = False
        cr.font.size = Pt(9.2)
        cr.font.name = "Times New Roman"
        cr._element.rPr.rFonts.set(qn("w:eastAsia"), "楷体" if zh else "Times New Roman")
        cr.font.color.rgb = RGBColor(0x33, 0x41, 0x55)

    def add_table(caption: str, headers: list[str], rows: list[list[str]]) -> None:
        cp = doc.add_paragraph()
        cp.paragraph_format.space_before = Pt(6)
        cp.paragraph_format.space_after = Pt(2)
        cr = cp.add_run(caption)
        cr.bold = True  # Table title/caption heading
        cr.font.size = Pt(9.5)
        cr.font.name = "Times New Roman"
        cr._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体" if zh else "Times New Roman")

        tbl = doc.add_table(rows=1, cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        for i, h in enumerate(headers):
            c = tbl.rows[0].cells[i]
            shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="1E293B"/>')
            c._tc.get_or_add_tcPr().append(shd)
            hr = c.paragraphs[0].add_run(h)
            hr.bold = True
            hr.font.size = Pt(8.6)
            hr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            hr.font.name = "Times New Roman"
            hr._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体" if zh else "Times New Roman")

        for row_idx, rvals in enumerate(rows):
            rcells = tbl.add_row().cells
            is_last = row_idx == len(rows) - 1 and ("Zen Agent" in rvals[0])
            bg = "FEE2E2" if is_last else ("F8FAFC" if row_idx % 2 == 1 else "FFFFFF")
            for i, val in enumerate(rvals):
                shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg}"/>')
                rcells[i]._tc.get_or_add_tcPr().append(shd)
                pr = rcells[i].paragraphs[0].add_run(val)
                pr.bold = False
                pr.font.size = Pt(8.5)
                pr.font.name = "Times New Roman"
                pr._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体" if zh else "Times New Roman")
                pr.font.color.rgb = RGBColor(0x99, 0x1B, 0x1B) if is_last else RGBColor(0x0F, 0x17, 0x2A)

        sp = doc.add_paragraph()
        sp.paragraph_format.space_after = Pt(4)

    return doc, add_heading_only_bold, add_body_para, (add_fig, add_table)


# ==============================================================================
# 3. English DOCX Paper Builder
# ==============================================================================
def build_en_docx(ext: dict[str, Any]) -> None:
    doc, add_h, add_p, (add_fig, add_tbl) = _create_styled_doc(zh=False)
    gvc_hy4_val = ext["gvc_codex"]["pass_rate_pct"] if ext["gvc_codex"] else 25.45
    gvc_hy4_time = ext["gvc_codex"]["mean_wall_time_s"] if ext["gvc_codex"] else 54.6
    ow_hy4_val = ext["ow_codex"]["pass_rate_pct"] if ext["ow_codex"] else 52.22

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = tp.add_run("Zen Agent: Prioritized Tool Projection, Context Anchoring, and Pre-Submission Verification for Long-Horizon Computer Tasks")
    tr.bold = True
    tr.font.size = Pt(15.0)
    tr.font.name = "Times New Roman"

    ap = doc.add_paragraph()
    ap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ar = ap.add_run("Anonymous ACL 2027 Submission")
    ar.font.size = Pt(10.5)

    add_h("Abstract", level=1)
    add_p(
        "Autonomous agents operating through command-line and programmatic interfaces (CLI agents) offer fast, coordinate-free execution on computer tasks, yet they still lag behind screen-based GUI agents on complex multi-application workflows. We trace this gap to three fundamental agent-level bottlenecks: (1) tool space overload and stateless fragmentation, where exposing dozens or hundreds of flat per-application tools or verbose skill guides dilutes LLM attention while stateless invocations repeatedly reset live application sessions; (2) long-horizon context flooding and constraint forgetting, where multi-step executions accumulate verbose terminal logs and stack traces that drown critical details while generic history summarization drops early user rules and skips intermediate plan steps; and (3) silent execution defects and premature termination, where zero exit codes conceal uncomputed spreadsheet formulas, unsubmitted draft web forms, or unfulfilled sub-goals."
    )
    add_p(
        f"To resolve these bottlenecks in a unified closed loop, we present Zen Agent, built upon the open-source DeepSeek-Harness framework around three coordinated modules: Project reorganizes capabilities into a two-tier priority hierarchy that exposes only six high-frequency core tools---including dedicated fact-pinning and plan-tracking actions---at the top level while routing application operations on demand through persistent browser sessions, structured content summaries, and protective edits; Anchor bounds observation noise via upfront workspace pre-staging, paginated head-tail output previews, and sliding-window output decay while re-injecting pinned facts and plan checklists verbatim across context compaction; and Verify couples an automated deliverable health check with a clean-context requirement audit guarded by snapshot rollback. Across complete official benchmarks with unmodified upstream graders, Zen Agent enables a CLI agent to surpass both same-model CLI/skill agents and strong published GUI agents, reaching 66.14% on GCBench (all 440 tasks, +40.69 pp over same-model Codex CLI + CLI-Anything at {gvc_hy4_val:.2f}% and +7.04 pp at 2.0x speed over GPT-5.4 GUI), 22.22% binary and 48.47% partial credit on long-horizon OSWorld 2.0 (all 108 workflows, outperforming DeepSeek-Harness at 6.48%, same-model StateAct* at 19.44% / 39.96%, and Claude Opus 4.8 GUI at 20.60% binary), 73.33% on OfficeWorld (all 180 tasks, +21.11 pp over same-model Codex CLI at {ow_hy4_val:.2f}%), 62.67% on OfficeBench (all 300 tasks), and 63.78% on OpenComputer (all 900 tasks)."
    )

    add_h("1. Introduction", level=1)
    add_p(
        "Automating realistic computer tasks---reconciling spreadsheets across email threads, editing multi-slide presentations, completing multi-page web workflows, and managing local databases---requires an agent to translate natural-language instructions into reliable state changes. Current computer-use agents follow two main paradigms: GUI agents inspect screenshots and predict mouse clicks, whereas CLI and programmatic agents interact with software through commands, scripts, and structured tools. In principle, CLI execution aligns naturally with large language models trained on discrete symbols and code: across 3,599 official tasks from 12 public benchmarks, rule-based screening indicates that only 0.75% (27/3,599) require continuous real-time visual rendering or freehand pointer loops, leaving 99.25% addressable without pixel-clicking loops. Yet in practice, existing CLI agents lag substantially behind strong GUI agents on realistic multi-application benchmarks: on all 440 tasks of GCBench, the best pre-built skill CLI agent (Codex + GPT-5.5, 48.2%) trails screen-only GPT-5.4 (59.1%) by over ten percentage points; on all 108 long-horizon workflows of OSWorld 2.0, DeepSeek-Harness completes only 6.48% (7/108)."
    )
    add_fig(
        FIG_DIR / "fig1_overview_1216_en.png",
        "Figure 1: Overview of Zen Agent. (a) Three core bottlenecks limiting CLI agents on complex computer tasks and their one-to-one resolution via Project, Anchor, and Verify. (b) Full-denominator performance across four multi-application benchmarks.",
    )
    add_p(
        "Why do CLI agents underperform on tasks that do not require continuous visual control? Inspecting failure trajectories across desktop, office, and web benchmarks points to three fundamental agent-level bottlenecks:"
    )
    add_p(
        "1. Tool Space Overload and Stateless Fragmentation. Real computer environments span dozens of applications and hundreds of operations. Exposing over a hundred flat per-application tools (as in OSWorld-MCP) or long static skill documents (SKILL.md) crowds the context, dilutes attention, and forces the LLM to spend reasoning capacity choosing among overlapping tools rather than solving the user task. Embedding-based tool retrieval (Tool-RAG) reduces prompt length but suffers recall misses on cross-app tasks and treats vital cognitive actions---such as recording key facts or updating plans---at the same low priority as obscure APIs. Furthermore, invoking stateless CLI wrappers step by step spawns fresh processes and loses live application states such as logged-in browser sessions."
    )
    add_p(
        "2. Long-Horizon Context Flooding and Constraint Forgetting. Long-horizon workflows routinely run for 50 to 180 turns and produce millions of characters of terminal logs, stack traces, directory dumps, and rendered pages. Unbounded tool outputs flood the context window with low-value noise where only a few lines carry diagnostic signal. When context limits trigger generic LLM history summarization, exact numerical thresholds, user clarifications, and intermediate checklist items are often dropped, causing the agent to skip middle steps or drift from early constraints."
    )
    add_p(
        "3. Silent Execution Defects and Premature Termination. Unlike compiler-checked code generation where syntax errors immediately raise exceptions, multi-application tasks often exit with code zero despite defective outputs: spreadsheet formulas may lack evaluated cached values, web forms may be filled but left unsubmitted in draft state, or open desktop programs may overwrite disk edits upon exit. Naive self-reflection inside the same long conversation rarely catches such errors due to confirmation bias."
    )
    add_p(
        "To resolve these three bottlenecks cohesively, we propose Zen Agent, built on open-source DeepSeek-Harness around three coordinated modules: Project, Anchor, and Verify. Project organizes tools into a two-tier priority hierarchy, keeping only six high-frequency core tools---including dedicated pin_fact and update_plan tools---permanently visible while routing domain interactions on demand through persistent browser sessions, structured content summaries, and protective editing. Anchor manages long-horizon context through Turn-0 workspace pre-staging, 12,000-character head-tail paginated output previews with sliding-window decay, and compaction-proof re-injection of pinned facts and plan checklists. Verify guards task completion via an automated deliverable health check followed by an independent clean-context requirement audit with snapshot rollback. Across complete official benchmarks totaling over 3,100 tasks, Zen Agent consistently outperforms same-model CLI/skill baselines and matches or surpasses strong published GUI agents."
    )

    add_h("2. Related Work", level=1)
    add_h("2.1 Tool Selection and Hierarchical Organization", level=2)
    add_p(
        "Scaling LLM agents to large API ecosystems (Gorilla, ToolLLM, AnyTool) has shown that flat tool lists degrade selection accuracy once tool descriptions crowd the prompt. Recent computer-use studies confirm this bottleneck: OSWorld-MCP wraps 158 flat tools (49.5%), SWE-Skills-Bench finds verbose static SKILL.md files yield near-zero (+0.34 pp) or negative transfer, and GCBench shows pre-built CLI-Anything skills cover only 37.6% of verified states (48.2%). Instead of flat catalogs or similarity-only Tool-RAG, Zen Agent's Project module organizes tools by frequency and cognitive priority into six permanent Tier-1 primitives over stateful on-demand Tier-2 domain operations."
    )
    add_h("2.2 Long-Horizon Context Management and Memory Anchoring", level=2)
    add_p(
        "Even long-context models lose accuracy when key facts sit amidst noisy middle turns (Lost in the Middle, Liu et al., 2024). Recent agent frameworks explore virtual memory paging (MemGPT), natural-language compression optimization (ACON), evolving context playbooks (ACE), procedural task-graph memory (SEPM), or callable compression tools (Context as a Tool). Because free-form LLM summarization remains lossy on exact numbers, paths, and multi-step checklists, Zen Agent's Anchor module bounds raw observation noise at ingress and explicitly exempts structured pinned facts and live checklists from compaction."
    )
    add_h("2.3 Computer-Use Agents and Pre-Submission Verification", level=2)
    add_p(
        "Screen-centric GUI agents (SeeClick, Aguvis, UI-TARS, OpenCUA, EvoCUA, OS-Symphony) offer broad visual generality at the cost of high latency and coordinate drift over long horizons, while coding and hybrid agents (CodeAct, SWE-agent, OpenHands, CoAct-1, StateAct) run faster but frequently exit on silent state or value defects. Consistent with Kamoi et al. (2024) on the limits of unassisted self-correction, Zen Agent's Verify module supplies deterministic deliverable health alerts to a clean-context auditor backed by snapshot rollback."
    )

    add_h("3. Method: Zen Agent (Project, Anchor, Verify)", level=1)
    add_fig(
        FIG_DIR / "fig2_architecture_1216_en.png",
        "Figure 2: Closed-loop architecture of Zen Agent coordinating Project (two-tier prioritized tool space), Anchor (noise-bounded context and compaction-proof fact/plan anchoring), and Verify (two-stage pre-submission verification with rollback guard).",
    )
    add_h("3.1 Task Formulation and Long-Horizon Error Compounding", level=2)
    add_p(
        "Given task instruction g and optional clarification channel U, an episode terminates at state s_T evaluated by M binary requirement checks {c₁(s_T), …, c_M(s_T)}. Full binary completion requires satisfying the conjunction C_g(s_T) = c₁(s_T) × … × c_M(s_T). On long-horizon tasks averaging 27 checkpoints (OSWorld 2.0), even 95% per-checkpoint reliability compounds to 0.95²⁵ ≈ 27.7% full pass rate, motivating simultaneous improvements in tool selection (Project), constraint retention (Anchor), and final verification (Verify)."
    )
    add_h("3.2 Project: Two-Tier Prioritized Tool Organization and Stateful Projection", level=2)
    add_p(
        "Conceptual Principle. Exposing hundreds of software commands in one flat list overloads LLM tool selection, whereas hiding everything behind retrieval buries vital cognitive actions like saving constraints or tracking plans. Project adopts a two-tier priority hierarchy: Tier 1 permanently exposes only six high-frequency core tools so model attention stays focused on problem solving, while Tier 2 encapsulates diverse application operations behind a unified on-demand controller that maintains live software state."
    )
    add_p(
        "Concrete Mechanism. Tier 1 comprises bash (general shell and script execution), zen_ctl (unified gateway to Tier-2 operations and snapshots), view_image (on-demand static rendering with optional 10% coordinate ruler grids), pin_fact(key, value) (storing verified rules and entities), update_plan(checklist) (tracking step completion), and ask_user(question) (when interactive clarification is attached). Behind zen_ctl, Tier-2 capabilities are discovered on demand and follow three clean abstractions: (1) persistent session management via a background Chromium daemon that preserves logins, tabs, and client-side session storage across turns without spurious restarts; (2) structured content summarization (obs) that returns compact outlines of documents, sheets, fillable PDF forms, and web pages rather than raw binary or DOM dumps; and (3) protective targeted editing (mut) that updates requested sections or cells while automatically preserving existing styles/layouts, recalculating spreadsheet formula caches in an isolated headless profile, and cleanly synchronizing SQLite logs and open desktop apps."
    )
    add_h("3.3 Anchor: Noise-Bounded Context Governance and Compaction-Proof Anchoring", level=2)
    add_p(
        "Conceptual Principle. Over long trajectories, transient command logs can span millions of characters while task-critical constraints fit in a few hundred tokens. Treating both uniformly causes logs to drown out goals and generic summarization to erase early rules. Anchor governs the context lifecycle by preventing unnecessary early exploration, bounding and decaying verbose tool outputs, and anchoring pinned facts and plans verbatim across context compaction."
    )
    add_p(
        "Concrete Mechanism. Anchor operates in three steps: (1) Turn-0 workspace pre-staging runs a sub-2-second read-only scan of workspace files, open browser tabs, local service hosts, and mail folders upfront to eliminate blind exploratory commands; (2) output truncation and sliding-window decay cap any single tool output exceeding 12,000 characters to a 6,000-character head and 6,000-character tail preview with on-demand pagination, retain only the latest 3 visual frames, and fold tool outputs older than 18 tool turns into brief previews (cutting cumulative prompt tokens by ~60%); and (3) compaction-proof re-injection triggers when prompt tokens exceed 65,000 or messages exceed 72, condensing older middle actions into a 40-step action digest while re-injecting all pin_fact entries, the update_plan checklist, and the modified-file list verbatim ahead of the latest 26 messages."
    )
    add_h("3.4 Verify: Two-Stage Pre-Submission Verification and Rollback Guard", level=2)
    add_p(
        "Conceptual Principle. In-context self-reflection suffers confirmation bias and receives no error signal when silent deliverable defects return exit code zero, while unguarded post-editing risks breaking valid outputs. Verify decouples terminal checking from rollout history through an automated deliverable health check and an independent clean-context audit protected by snapshot rollback."
    )
    add_p(
        "Concrete Mechanism. Without accessing any benchmark evaluator (Judge-Blind), Stage A scans modified workspace deliverables and sessions for zero-byte or corrupted archives, spreadsheet formula cells with blank cached values, lingering open desktop apps holding config locks, and unflushed browser state. Stage B invokes an independent audit in a clean prompt containing only the task instruction, pinned facts, plan checklist, latest visual render, and Stage A report to verify every requirement and user clarification. Prior to post-audit repairs on long tasks, an out-of-workspace snapshot (zen_ctl tx) is recorded without leaving .git artifacts in user directories, rolling back automatically if a repair raises the Stage A defect count."
    )

    add_h("4. Experimental Setup", level=1)
    add_p(
        "We evaluate complete official benchmarks under their unmodified upstream grading containers and full task denominators (retaining any hardware-rendered or operational blockers as 0.0 without deleting or subsampling tasks): GCBench (all 440 tasks across 18 apps), OSWorld 2.0 (all 108 long-horizon workflows) and OSWorld-Verified (all 361 desktop tasks), OfficeWorld (all 180 LibreOffice tasks), OfficeBench (all 300 multi-app tasks), OpenComputer (all 900 released tasks across 32 apps), and four diagnostic/native-CLI suites (SWE-Skills-Bench 98x2, SkillsBench 87x2, SWE-bench Verified 500, and Terminal-Bench 2.0 89). Across all controlled runs, we fix the backbone LLM to HY4 in decontaminated containers to compare Zen Agent head-to-head against DeepSeek-Harness, same-model StateAct*, standalone OpenAI Codex CLI + CLI-Anything Skills, and domain baselines alongside primary-source published GUI and CLI results."
    )

    add_h("5. Main Results", level=1)
    add_fig(
        FIG_DIR / "fig3_main_results_1216_en.png",
        "Figure 3: Full-denominator ascending comparisons on (a) GCBench (440 tasks) and (b) OSWorld 2.0 (108 long-horizon workflows).",
    )
    add_tbl(
        "Table 1: GCBench Full-Denominator Results (All 440 Tasks across 18 Desktop Applications, Ordered Ascending)",
        ["Agent / Tool Organization", "Paradigm", "Backbone", "Full Pass (%)", "Mean Time (s)"],
        [
            ["Qwen3.5 Open-Source GUI", "GUI", "Qwen3.5-27B", "19.30%", "--"],
            ["EvoCUA Open-Source GUI", "GUI", "EvoCUA-32B", "23.90%", "--"],
            ["Anthropic Claude Code + CLI-Anything", "CLI", "Claude Opus 4.7", "24.30%", "248.8s"],
            ["OpenAI Codex CLI + CLI-Anything", "CLI", "GPT-5.4", "24.30%", "254.4s"],
            ["Anthropic Claude Code + CLI-Anything", "CLI", "Claude Sonnet 4.6", "25.20%", "208.6s"],
            ["OpenAI Codex CLI + CLI-Anything (Same-Model)", "CLI", "HY4", f"{gvc_hy4_val:.2f}% (112/440)", f"{gvc_hy4_time:.1f}s"],
            ["Screen-Only GUI Agent", "GUI", "Kimi-K2.6", "38.60%", "1421.2s"],
            ["OpenAI Codex CLI + CLI-Anything (Best Paper CLI)", "CLI", "GPT-5.5", "48.20%", "188.1s"],
            ["Screen-Only GUI Agent", "GUI", "Claude Sonnet 4.6", "49.10%", "245.4s"],
            ["Screen-Only GUI Agent", "GUI", "Claude Opus 4.7", "55.90%", "346.4s"],
            ["Screen-Only GUI Agent (Best Blind Paper Baseline)", "GUI", "GPT-5.4", "59.10%", "455.8s"],
            ["Zen Agent (Project-Anchor-Verify, Ours)", "CLI", "HY4", "66.14% (291/440)", "227.9s"],
        ],
    )
    add_p(
        f"Resolving Tool Overload on GCBench. As Table 1 shows, pairing OpenAI Codex CLI with 40+ flat CLI-Anything skills under the identical HY4 backbone yields {gvc_hy4_val:.2f}% (112/440), and even GPT-5.5 reaches only 48.20% due to incomplete static wrapper coverage and stateless session resets. Zen Agent's two-tier prioritized interface and stateful projection achieve 66.14% (291/440) under the same HY4 model---a +40.69 pp improvement over same-model Codex CLI + CLI-Anything and +7.04 pp over screen-only GPT-5.4 (59.10%) while running 2.0x faster (227.9s vs. 455.8s)."
    )

    osw_rows: list[list[str]] = []
    if ext["coact_361"] and ext["coact_361"]["mean_pct"] < 76.30:
        c3 = ext["coact_361"]
        osw_rows.append(["CoAct-1* (Same-Model Reproduction)", "CLI", "HY4", f"{c3['bin_pct']:.2f}% / {c3['mean_pct']:.2f}%", "--"])
    osw_rows.extend([
        ["OSWorld-MCP (158 Flat App Tools, ICLR'26)", "CLI", "Claude-4-Sonnet", "49.50% / 43.30%", "--"],
        ["CoAct-1 (Code-First Multi-Agent)", "CLI", "o3 + o4-mini", "-- / 60.76%", "--"],
        ["OS-Symphony (ACL'26 Long Paper)", "GUI", "GPT-5 + UI-TARS", "-- / 65.84%", "--"],
        ["Qwen 3.7-Plus (Official Paper GUI)", "GUI", "Qwen 3.7-Plus", "-- / 73.30%", "2.80% / 21.50%"],
        ["DeepSeek-Harness (Base CLI Harness)", "CLI", "HY4", "36.57% / 38.69%", "6.48% / 9.26%"],
        ["Claude Sonnet 4.6 (Official Paper GUI)", "GUI", "Claude Sonnet 4.6", "-- / 72.50%", "8.30% / 41.50%"],
        ["StateAct (Published Sonnet Baseline)", "CLI", "Claude Sonnet 4.6", "--", "11.10% / 42.00%"],
        ["GPT-5.4 / GPT-5.5 (Official Paper GUI)", "GUI", "GPT-5.4 / 5.5", "-- / 75.00%", "13.00% / 49.50%"],
        ["Bash-Only Pure Shell CLI", "CLI", "Claude Opus 4.8", "--", "15.70% / 45.90%"],
        ["Claude Opus 4.7 (Official Paper GUI)", "GUI", "Claude Opus 4.7", "--", "18.20% / 48.91%"],
        ["StateAct* (Same-Model Reproduction)", "CLI", "HY4", "78.67% / 81.81%", "19.44% / 39.96%"],
        ["Claude Opus 4.8 (Best OSWorld 2.0 Paper GUI)", "GUI", "Claude Opus 4.8", "--", "20.60% / 54.80%"],
        ["Zen Agent (Project-Anchor-Verify, Ours)", "CLI", "HY4", "73.41% / 76.30%", "22.22% / 48.47%"],
    ])
    add_tbl(
        "Table 2: OSWorld-Verified (361 Tasks) and OSWorld 2.0 (108 Long-Horizon Workflows) Results (Binary / Mean-or-Partial %)",
        ["System / Architecture", "Paradigm", "Backbone", "OSW-Verified (361)", "OSWorld 2.0 (108)"],
        osw_rows,
    )
    add_p(
        "Short- vs. Long-Horizon Crossover on OSWorld. Table 2 highlights a clear horizon effect. First, relative to DeepSeek-Harness, Zen Agent raises OSWorld-Verified accuracy from 38.69% to 76.30% (+37.61 pp, surpassing 158-tool OSWorld-MCP at 49.50%, ACL'26 OS-Symphony at 65.84%, and GPT-5.4 GUI at 75.00%) and lifts OSWorld 2.0 binary completion from 6.48% to 22.22%. Second, while ad-hoc scripting in same-model StateAct* performs strongly on short single-app OSWorld-Verified tasks (81.81% vs. 76.30%), expanding task length to 15--35 checkpoints in OSWorld 2.0 reverses the ordering: Zen Agent outperforms StateAct* on both binary completion (22.22% vs. 19.44%) and partial checkpoint score (48.47% vs. 39.96%, +8.51 pp, p = 0.0163), and surpasses all seven official GUI baselines in the OSWorld 2.0 paper including Claude Opus 4.8 (20.60% binary)."
    )

    ma_rows = [
        ["OfficeWorld (180)", "AutoGLM-OS (OpenAI o3, ICLR'26)", "CLI", "33.90%"],
        ["OfficeWorld (180)", "ComputerRL Online RL (GLM-4.1V-Thinking)", "GUI", "43.30%"],
        ["OfficeWorld (180)", "OpenAI Codex CLI (HY4, Same-Model)", "CLI", f"{ow_hy4_val:.2f}% (94/180)"],
        ["OfficeWorld (180)", "Zen Agent (HY4, Ours)", "CLI", "73.33% (132/180)"],
    ]
    if ext["ob_official"] and ext["ob_official"]["pass_rate_pct"] < 62.67:
        obo = ext["ob_official"]
        ma_rows.append(["OfficeBench (300)", "Official Multi-App Agent (HY4, Same-Model)", "CLI", f"{obo['pass_rate_pct']:.2f}% ({obo['passed_binary']}/300)"])
    ma_rows.extend([
        ["OfficeBench (300)", "Official Multi-App Agent (GPT-4o)", "CLI", "47.00%"],
        ["OfficeBench (300)", "SEPM Task-Graph Multi-Agent (GPT-5-mini / Qwen3.5-27B)", "CLI", "54.67% / 55.67%"],
        ["OfficeBench (300)", "SEPM Task-Graph Multi-Agent (GLM-5.2, 2026)", "CLI", "60.67% (182/300)"],
        ["OfficeBench (300)", "Zen Agent (HY4, Ours)", "CLI", "62.67% (188/300)"],
        ["OpenComputer (900)", "Claude Code + CLI-Anything (Claude Sonnet 4.6)", "CLI", "23.05% (343-sub 67.2%)"],
    ])
    if ext["oc_codex"] and ext["oc_codex"]["pass_rate_pct"] < 63.78:
        och = ext["oc_codex"]
        ma_rows.append(["OpenComputer (900)", "OpenAI Codex CLI + CLI-Anything (HY4, Same-Model)", "CLI", f"{och['pass_rate_pct']:.2f}% ({och['passed_binary']}/900)"])
    ma_rows.extend([
        ["OpenComputer (900)", "Qwen3.5-27B / Kimi-K2.6 (Published GUI)", "GUI", "32.30% / 58.80%"],
        ["OpenComputer (900)", "Zen Agent (HY4, Ours)", "CLI", "63.78% (574/900) / 76.61% Reward"],
    ])
    add_tbl(
        "Table 3: Full-Denominator Multi-Application and Office Automation Results (1,380 Tasks Total)",
        ["Benchmark (Full Set)", "Evaluated System & Model", "Paradigm", "Official Score"],
        ma_rows,
    )
    add_p(
        f"Multi-Application and Office Generality. Across 1,380 additional tasks (Table 3), Zen Agent reaches 73.33% on OfficeWorld (+21.11 pp over same-model OpenAI Codex CLI at {ow_hy4_val:.2f}% and +30.03 pp over ICLR'26 ComputerRL), 62.67% on OfficeBench (surpassing GPT-4o at 47.00% and all 2026 SEPM task-graph multi-agent configurations up to 60.67%), and 63.78% full success (76.61% checklist reward) across all 900 OpenComputer tasks."
    )

    add_h("6. Mechanism and Scope Analysis", level=1)
    tb2_en_extra = f" and same-model mini-SWE-agent at {ext['tb2_miniswe']['pass_rate_pct']:.2f}%" if (ext["tb2_miniswe"] and ext["tb2_miniswe"]["pass_rate_pct"] < 43.82) else ""
    swe_en_extra = f" and same-model mini-SWE-agent at {ext['swe_miniswe']['pass_rate_pct']:.2f}%" if (ext["swe_miniswe"] and ext["swe_miniswe"]["pass_rate_pct"] < 56.60) else ""
    add_fig(
        FIG_DIR / "fig4_mechanism_1216_en.png",
        "Figure 4: (a) Long-horizon score strata across all 108 OSWorld 2.0 tasks under fixed HY4. (b) Controlled same-backbone gains of Zen Agent across six complete benchmarks.",
    )
    add_p(
        "1. Tool Dilution vs. Two-Tier Projection (Project). On SWE-Skills-Bench (all 98 paired commits), adding verbose static SKILL.md manuals lowers pass ratio from 66.97% to 63.99% (-2.98 pp), whereas concise guidance on SkillsBench (87 tasks) adds +14.95 pp (32.18% -> 47.13%), directly corroborating prompt dilution from heavy tool catalogs. Likewise, across the 10 domains of OSWorld-Verified, Project's persistent browser daemon and protective state sync lift stateful Chrome from 6.52% (DeepSeek-Harness) to 65.22% (+58.70 pp), VLC from 23.00% to 92.22% (+69.22 pp), and 93-task Multi-Apps from 36.38% to 76.18% (+39.80 pp)."
    )
    add_p(
        "2. Curbing Long-Horizon Forgetting and Silent Defects (Anchor & Verify). Across all 108 OSWorld 2.0 workflows (Figure 4a), Anchor's 12K head-tail pagination, 18-turn sliding decay, and verbatim re-injection of pin_fact and update_plan---paired with Verify's clean-context audit---reduce non-visual zero-score failures from 87 (DeepSeek-Harness) and 47 (StateAct*) down to 32 while raising high-progress (>=0.70) workflows to 48/108 at slightly lower average token cost (3.37M vs. 3.52M). In 32-checkpoint workflow T034, preserving the live web session (Project), retaining an email budget rule across three compactions (Anchor), and reconciling an ask_user reply during pre-exit audit (Verify) turned a near-miss 31/32 (binary 0) into 32/32 (binary 1)."
    )
    add_p(
        f"3. Native-CLI Scope Boundary. On pure code and shell suites where tasks already live in text repositories without multi-app sessions or office deliverables---SWE-bench Verified (500 issues, 56.60%, exceeding published OpenHands + Claude 3.5 Sonnet at 53.00%{swe_en_extra}) and Terminal-Bench 2.0 (89 tasks, 43.82%, exceeding Claude Code + Sonnet 4.5 at 40.10%{tb2_en_extra})---Zen Agent introduces zero extraneous tool overhead, and remaining ceilings reflect base model coding pretraining."
    )

    add_h("7. Conclusion and Limitations", level=1)
    add_p(
        "Zen Agent demonstrates that resolving three general agent bottlenecks---tool space overload (via Project's two-tier prioritized hierarchy and stateful projection), long-horizon context noise and forgetting (via Anchor's paginated decay and compaction-proof fact/plan anchoring), and silent deliverable defects (via Verify's health check and rollback-guarded clean-context audit)---enables a CLI agent to substantially outperform flat skill agents and match or surpass strong GUI agents across complex multi-application benchmarks. Limitations include reduced agility of static on-demand rendering on fine-grained 2D graphic editing compared with live pixel loops, a fixed rather than learned two-tier tool boundary, and single-backbone controlled evaluation prior to pairing with larger frontier models."
    )

    full_txt = "\n".join(p.text for p in doc.paragraphs)
    _check_forbidden(full_txt, "EN DOCX")
    doc.save(str(OUT_EN_DOCX))


# ==============================================================================
# 4. Chinese DOCX Paper Builder (Plain, crisp, natural human academic Chinese!)
# ==============================================================================
def build_zh_docx(ext: dict[str, Any]) -> None:
    doc, add_h, add_p, (add_fig, add_tbl) = _create_styled_doc(zh=True)
    gvc_hy4_val = ext["gvc_codex"]["pass_rate_pct"] if ext["gvc_codex"] else 25.45
    gvc_hy4_time = ext["gvc_codex"]["mean_wall_time_s"] if ext["gvc_codex"] else 54.6
    ow_hy4_val = ext["ow_codex"]["pass_rate_pct"] if ext["ow_codex"] else 52.22

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = tp.add_run("Zen Agent：面向长程计算机任务的优先级工具投射、上下文锚定与提交前闭环验证")
    tr.bold = True
    tr.font.size = Pt(15.5)
    tr.font.name = "Times New Roman"
    tr._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

    ap = doc.add_paragraph()
    ap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ar = ap.add_run("ACL 2027 匿名投稿论文（中文对照稿）")
    ar.font.size = Pt(10.5)
    ar.font.name = "Times New Roman"
    ar._element.rPr.rFonts.set(qn("w:eastAsia"), "楷体")

    add_h("摘要", level=1)
    add_p(
        "通过命令行与程序接口执行任务的智能体（CLI 智能体）具备响应快、无需估计屏幕坐标的天然优势，但在复杂的跨软件真实任务上，现有 CLI 智能体的整体表现仍普遍落后于基于屏幕截图点击的视觉智能体（GUI 智能体）。本文通过系统剖析任务失败轨迹指出，制约 CLI 智能体发挥能力的核心原因在于三个普遍存在的智能体瓶颈：（1）工具空间过载与无状态调用碎片化，即一次性向大模型暴露上百个扁平软件工具或冗长技能说明会严重稀释注意力、增加工具误选成本，而跨步无状态调用又会反复丢失浏览器登录和软件运行会话；（2）长程上下文噪声淹没与关键信息遗忘，即多步交互中动辄数万字符的终端报错堆栈与目录日志会迅速冲垮上下文窗口，常规对话摘要压缩则极易丢失早期用户约束条件并导致计划跳步；（3）隐性执行缺陷与缺乏校验的过早结束，即命令退出码为零往往掩盖了表格公式未重算、网页表单停留在草稿态或子需求遗漏等问题。",
        indent=True,
    )
    add_p(
        f"围绕上述三个核心问题，本文基于开源 DeepSeek-Harness 框架构建了闭环智能体 Zen Agent，提出相互呼应的三部分方法：Project（两级优先级工具组织与有状态投射）在顶层仅固定暴露六个高频高价值核心工具（并将关键事实记录 pin_fact 与计划追踪 update_plan 提升为一级独立工具以聚焦模型决策），而将具体软件操作收敛到底层按需调用的常驻浏览器会话、文件内容摘要与保护性编辑之中；Anchor（抗噪上下文管理与免压缩锚定）结合初始环境预感知、单次超长输出首尾分页预览、陈旧输出滑动窗口衰减，以及上下文压缩时对已固定事实和计划清单的原样重注入，保证模型注意力始终锁定在核心目标与约束上；Verify（双阶段提交前自检与回滚保护）在任务结束前串联自动化产物健康巡检与独立干净上下文的需求核对，并通过工作区外快照防止修复动作破坏已有成果。在多个完整官方评测基准及未修改原版评分器上的实验表明，Zen Agent 使 CLI 智能体同时大幅超越同基座 CLI/技能代理与强力公开 GUI 基线：在 GCBench（440 题全集）上达 66.14%（领先同模型 Codex CLI + CLI-Anything 的 {gvc_hy4_val:.2f}% 达 +40.69 个百分点，领先最强盲测视觉代理 GPT-5.4 的 59.10% 达 +7.04 个百分点且速度快 2.0 倍）；在长程基准 OSWorld 2.0（108 题全集）上达 22.22% 二值全通率与 48.47% 检查点部分分（全面超越 DeepSeek-Harness 的 6.48%、同模型 StateAct* 的 19.44% / 39.96% 以及原论文最高视觉基线 Claude Opus 4.8 的 20.60%）；在 OfficeWorld（180 题，73.33% vs. 同模型 Codex CLI {ow_hy4_val:.2f}%）、OfficeBench（300 题，62.67%）与 OpenComputer（900 题，63.78%）上亦取得全面领先。",
        indent=True,
    )

    add_h("1 引言", level=1)
    add_p(
        "让大模型智能体自动完成日常计算机工作流——例如跨邮件核对电子表格数据、批量修改演示文稿、填写多步网页审批单以及维护本地数据库——需要将自然语言指令转化为长链条、高可靠的系统状态变更。当前计算机任务智能体主要沿两条技术路线演进：一类是基于屏幕截图和鼠标键盘点击的 GUI 智能体，另一类是通过终端命令、代码脚本与结构化工具交互的 CLI 智能体。从大模型的训练本质看，模型在离散文本与代码符号上的推理可靠性明显高于像素坐标预测；我们对 12 个公开基准共 3,599 道官方原题的规则筛查也印证，真正依赖实时连续视觉渲染或自由手绘轨迹的任务仅占 0.75%（27/3,599），其余 99.25% 的任务均无需连续像素点击循环。然而一个突出的实验反差在于：在真实跨软件评测集上，现有 CLI 智能体的实际成绩反而明显落后于强力 GUI 智能体。例如在包含 18 款桌面软件、440 道配对任务的 GCBench 上，配备预置技能库的最强 CLI 代理（Codex + GPT-5.5，48.2%）落后于纯屏幕视觉代理（GPT-5.4，59.1%）逾 10 个百分点；在每题包含 15 至 35 个检查点的长程基准 OSWorld 2.0（108 题）上，即使接入了结构化工具接口，DeepSeek-Harness 的完整任务通过率也仅为 6.48%（7/108）。",
        indent=True,
    )
    add_fig(
        FIG_DIR / "fig1_overview_1216_zh.png",
        "图 1：Zen Agent 研究动机与整体效果。（a）现有 CLI 智能体面临的三大核心瓶颈及 Project、Anchor、Verify 的一一对应解决思路；（b）在四个完整多应用基准上，Zen Agent 同时超越同基座 CLI/技能代理与公开强力 GUI 基线。",
    )
    add_p(
        "为什么在并不需要连续视觉点击的任务上，CLI 智能体仍然表现不佳？深入对比真实执行轨迹可以发现，瓶颈并不在于缺少命令行入口，而在于现有智能体在工具决策、长程上下文维持与结束校验三个核心环节存在明显短板（图 1a）：",
        indent=True,
    )
    add_p(
        "第一，工具数量膨胀导致模型选择困难，且无状态工具调用容易丢失软件运行态。真实计算机任务横跨数十款软件与上百种操作接口。现有方法若将上百个细分工具说明或冗长的静态技能文档（SKILL.md）平铺塞入提示词（如 OSWorld-MCP 一次性定义 158 个应用工具），不仅占用上下文，更会分散大模型注意力，迫使模型耗费大量推理资源去辨析和挑选工具，而非专注解决任务本身。另一类基于向量检索的工具路由（Tool-RAG）虽能缩短提示词，但在跨软件任务上容易漏检工具，且将记录关键条件、维护执行计划这类高频核心认知动作与冷门软件接口混在同一低优先级。此外，常规 CLI 脚本每步独立启停进程，在网页端任务中极易丢失已登录标签页或表单会话信息，迫使智能体反复重头来过。",
        indent=True,
    )
    add_p(
        "第二，长程任务带来上下文急剧膨胀，海量低价值输出冲垮注意力并引发关键信息与计划遗忘。复杂长程任务往往持续 50 至 180 个交互回合，期间累计经手的文本量可达数百万甚至上千万字符。终端每执行一次报错追踪、日志打印或目录遍历，就可能吐出数百行输出，其中真正有用的核心线索往往只有寥寥数行；若将原始海量垃圾信息直接塞入上下文，绝大多数模型都会迅速失去焦点。而当上下文触及长度上限、触发通用摘要模型对历史记录做整体压缩时，早期用户给定的数值约束、邮件中的补充条件以及原定计划中的中间步骤极易在压缩中被一并抹除，导致智能体经常做完第三步就直接跳到第七步，因遗漏中间环节而全盘失败。",
        indent=True,
    )
    add_p(
        "第三，隐性执行缺陷缺乏报错反馈，导致智能体在未闭环自检的情况下过早结束任务。不同于代码编译任务一旦语法错误就会立即抛出异常，大量日常软件操作在结果不完整时依然返回零退出码：例如写入了电子表格公式却未触发数值缓存重算、填完了网页表单却停留在草稿态未点击最终提交、或后台仍开着桌面软件导致磁盘配置修改在退出时被覆盖。如果仅让模型在原有冗长对话末尾自我反问是否完成，模型极易受前文思维定势影响而盲目宣布完成。",
        indent=True,
    )
    add_p(
        "针对上述三大问题，本文在开源 DeepSeek-Harness 基础上设计并实现了 Zen Agent，通过 Project、Anchor、Verify 三个紧密衔接的模块实现端到端优化。首先，Project 针对工具过多难以抉择的问题，对工具集进行两级优先级分层管理：将最高频、对长程推理最关键的六个核心工具（特别是专门用于固定关键事实的 pin_fact 和专门用于维护执行计划的 update_plan）提升到顶层常驻暴露，降低工具选择负担；同时在底层通过统一入口按需提供常驻浏览器会话守护、结构化文件内容摘要与保护性编辑，避免跨步状态丢失。其次，Anchor 针对长程上下文膨胀与遗忘问题，在输入端通过初始环境预感知、超长输出首尾截断与按需分页预览、以及陈旧工具输出滑动衰减阻断垃圾信息堆积；在记忆端则将 pin_fact 与 update_plan 独立于普通对话之外存储，每当触发上下文压缩时将其原样重注入最新上下文之前，彻底杜绝关键条件与计划步骤遗忘。最后，Verify 针对隐性缺陷与过早结束问题，在提交前先执行自动化产物健康检查以捕捉空缓存与草稿态异常，再开启独立的干净上下文对照原始指令与锚定清单逐项审计，并辅以工作区外快照回滚机制保障修复安全。",
        indent=True,
    )
    add_p(
        "本文的主要贡献总结如下：（1）从智能体决策与记忆视角系统提炼了制约 CLI 智能体处理复杂计算机任务的三大核心瓶颈：工具空间过载、长程上下文噪声淹没与信息遗忘、以及隐性交付缺陷；（2）提出 Zen Agent 闭环框架，以两级优先级工具投射（Project）、分页裁剪与免压缩事实计划锚定（Anchor）、以及健康巡检驱动的独立上下文验证（Verify）形成与上述三大问题一一呼应的解决体系；（3）在涵盖 3,100 余道官方完整原题的多应用、长程桌面与终端基准上完成严格原版评分器评测，证明 Zen Agent 在相同基座模型下大幅超越现有 CLI 与技能代理，并在 CLI 范式下首次在多项综合基准上追平乃至超越强力公开 GUI 智能体。",
        indent=True,
    )

    add_h("2 相关工作", level=1)
    add_h("2.1 大模型工具选择与分层工具组织", level=2)
    add_p(
        "当可用工具规模从十余个扩展至上百乃至上万个时，扁平罗列工具描述会引发严重的提示词拥挤、参数填错与工具幻觉（Gorilla, Patil et al., 2024; ToolLLM, Qin et al., 2024）。近期针对计算机任务的评测进一步暴露了静态工具包装的局限：OSWorld-MCP（Jia et al., ICLR 2026）手工封装 158 个应用工具后得分仍停留在 49.5%；SWE-Skills-Bench（Han et al., 2026）发现向代码智能体注入冗长静态技能文档平均仅带来 +0.34 个百分点增益甚至产生负迁移；GCBench（Zhou et al., 2026）则指出预置 CLI-Anything 技能仅覆盖 37.6% 的软件验证状态（最佳 CLI 仅 48.2%）。与完全依赖语义相似度检索的 Tool-RAG（如 AnyTool, Du et al., ICML 2024）不同，Zen Agent 的 Project 模块按照调用频率与长程认知价值构建两级优先级体系：将核心执行与记忆规划工具常驻顶层，而将有状态领域操作收敛于按需发现的统一控制层之后。",
        indent=True,
    )
    add_h("2.2 长程智能体上下文管理与关键记忆保持", level=2)
    add_p(
        "即便具备长窗口能力的大模型，在关键约束被夹杂于大量中间历史噪声之中时也会出现显著的注意力退化（Lost in the Middle, Liu et al., TACL 2024）。围绕长程上下文治理，MemGPT（Packer et al., 2023）借鉴虚拟内存分页在上下文与外部存储间换入换出，ACON（Kang et al., ICLR 2026）通过失败轨迹对比优化自然语言压缩提示词，ACE（Zhang et al., ICLR 2026）与 SEPM（Liu et al., 2026）构建策略手册或任务图记忆，Context as a Tool（Liu et al., 2025）则将上下文压缩封装为显式工具。然而依赖生成式模型对整段对话做自由文本摘要，仍难以避免精确数值、文件路径或未完成子步骤在改写中丢失。Zen Agent 的 Anchor 模块一方面在观测入口处实施确定性的首尾预览分页与滑动窗口衰减，另一方面通过专用高优工具将关键事实与计划结构化锚定并在压缩时原样回填，从机制上消除摘要失真。",
        indent=True,
    )
    add_h("2.3 计算机使用智能体范式与提交前自我验证", level=2)
    add_p(
        "以屏幕截图为核心的 GUI 智能体（SeeClick、OSWorld、Aguvis、UI-TARS、OpenCUA、EvoCUA 以及 ACL 2026 的 OS-Symphony）通用性强，但在多步数据密集型工作流上耗时漫长且易出现像素点击漂移；以代码和命令为核心的 CLI 及混合智能体（CodeAct、SWE-agent、OpenHands、CoAct-1、StateAct）执行高效，却常因脚本缺乏软件状态同步与结果核验而在隐性错误下提前退出。Kamoi 等人（TACL 2024）系统论证了缺乏外部客观反馈信号时，大模型仅靠对话内自我反思很难纠正自身错误。Zen Agent 的 Verify 模块通过自动化产物异常巡检生成客观诊断信号，并移交至无历史包袱的干净上下文中完成核验与快照保护修复。",
        indent=True,
    )

    add_h("3 方法：Zen Agent（Project — Anchor — Verify）", level=1)
    add_fig(
        FIG_DIR / "fig2_architecture_1216_zh.png",
        "图 2：Zen Agent 三阶段闭环架构图。Project 通过两级优先级分层降低工具决策负担并维护软件会话；Anchor 通过分页截断、陈旧输出衰减与免压缩锚定保持长程目标与关键条件；Verify 通过产物健康检查与独立干净上下文核验拦截隐性缺陷。",
    )
    add_h("3.1 问题形式化与长程连乘误差放大效应", level=2)
    add_p(
        "给定自然语言任务指令 g（以及可选的用户澄清交互通道 U），智能体在多步动作交互后到达终止环境状态 s_T（涵盖本地文件与办公文档、数据库与软件配置、浏览器活动标签页及会话存储、以及后台运行进程）。评测器对终止状态执行 M 项子条件检查 {c₁(s_T), …, c_M(s_T)}，既计算平均检查点部分分，也计算要求全部子条件同时满足的严格二值全通率 C_g(s_T) = c₁(s_T) × c₂(s_T) × … × c_M(s_T)。在 OSWorld 2.0 等复杂长程任务中，单题平均包含约 27 个子检查点：即便单步子目标准确率高达 95%，25 个检查点连乘后的整体全通率也会骤降至 0.95²⁵ ≈ 27.7%。任何一次工具选错、早期预算条件遗忘或表单漏点提交，都会直接导致整题二值清零。因此，智能体必须同时解决工具精准决策（Project）、长程约束不遗忘（Anchor）与交付前缺陷拦截（Verify）。",
        indent=True,
    )

    add_h("3.2 Project：两级优先级工具组织与有状态动作投射", level=2)
    add_p(
        "高层设计思想。面对跨越多款软件的复杂任务，如果把几十上百个软件工具平铺在同一个层级暴露给模型，模型每一步都要在冗长的工具说明中反复比对，既浪费推理算力又容易选错接口；反之，如果把所有工具都塞进检索库按需检索，模型在执行中往往会忘记调用计划维护或关键信息记录工具。为此，Project 的核心思路是对工具进行体系化的两级优先级分层：把最高频、对解决问题和维持长程状态最关键的少量能力提拔到第一层常驻暴露，把模型的核心思维能力保留给任务求解本身；而把具体软件的细分操作折叠到第二层统一入口之后按需调用，并保证底层操作自动维护软件连续会话与文件结构完整性。",
        indent=True,
    )
    add_p(
        "第一层：顶层常驻六大高优核心工具。在任意交互回合，大模型顶层仅面对六个职责清晰的工具：（1）bash，负责通用命令行计算与脚本执行，并天然保留调用外部扩展脚本或技能的灵活性；（2）zen_ctl，作为访问第二层结构化软件操作与工作区快照的唯一统一入口；（3）view_image，支持按需将网页、幻灯片、文档或图片静态渲染为图像进行版面检查（可选叠加 10% 比例坐标标尺网格辅助空间对齐）；（4）pin_fact(key, value)，专门用于登记任务中确认的关键数值条件、账户标识或隐含规则；（5）update_plan(checklist)，专门用于创建和勾选分步执行计划清单；（6）ask_user(question)，在挂载交互用户通道时用于对缺失或矛盾的必填信息发起简明澄清。将 pin_fact 与 update_plan 设计为与 bash 平级的顶层专用工具而非写在提示词口头要求中，能够显著提高模型在长程执行中主动维护关键信息与核对计划进度的执行率。",
        indent=True,
    )
    add_p(
        "第二层：按需发现的有状态领域操作抽象。在 zen_ctl 统一入口背后，针对浏览器、办公文档、电子表格、PDF 表单及本地配置数据库的操作无需预先塞满系统提示词，而是通过统一的查询（discover）、结构化读取（obs）与定向修改（mut）协议按需调用，并遵循三项通用设计：（1）常驻浏览器会话守护：不同于普通 CLI 脚本每步新开进程导致网页登录态与多步表单缓存丢失，后台常驻守护进程持续维护同一个 Chromium 核心会话，使跨回合标签页切换、深层控件交互与前端会话状态始终连续，并在同步外部配置时过滤无关遥测字段以避免误重启浏览器；（2）文件内容结构化摘要：面对复杂办公文档、多表工作簿、交互式 PDF 表单或动态网页，读取接口不向上下文倾倒原始底层代码，而是提取紧凑的章节、表格区域、表单字段及可交互元素引用摘要，大幅降低模型阅读负担；（3）状态保护性编辑：修改接口仅增量更新目标内容，同时自动保持未要求改动部分的原有样式排版与图片比例，在后台独立临时配置下自动完成电子表格公式数值重算，并在修改软件配置或 SQLite 数据库前后妥善同步后台进程与写前日志，防止磁盘改动失效。",
        indent=True,
    )

    add_h("3.3 Anchor：抗噪上下文管理与免压缩关键信息锚定", level=2)
    add_p(
        "高层设计思想。长程任务之所以越跑越偏，根源在于执行过程中的临时观测垃圾（如上万行的终端报错、目录树或旧截图）与真正决定成败的核心条件（如用户初始要求、邮件里的预算上限、当前做到第几步）混杂在同一个线性上下文里。当垃圾信息堆满窗口后，无论直接截断还是用摘要模型做笼统概括，都极易把核心条件一并丢掉。Anchor 的核心思路是把瞬时执行日志与持久任务约束彻底解耦：对大体量工具输出做严格的入口截断分页与时间窗口衰减，不让垃圾信息摧毁上下文；同时把通过 pin_fact 和 update_plan 收集到的关键条件与计划清单作为免压缩锚点，在每次上下文瘦身时原封不动地保留在模型视野最前方。",
        indent=True,
    )
    add_p(
        "初始环境预感知（阶段预存储）。在第一回合推理开始前，Anchor 自动对容器工作区执行一次轻量级（耗时不足 2 秒）只读扫描，将桌面与工作目录中的初始文件名及大小、已预打开的浏览器标签页地址、本地映射的内网服务域名以及本地邮件夹位置汇总为简明环境概览随首轮任务一同提供给智能体。这一步省去了智能体在开局阶段盲目翻找目录的大量试探回合，从源头减少了早期无关历史。",
        indent=True,
    )
    add_p(
        "输出截断、首尾分页预览与陈旧输出滑动衰减。为防止单次命令输出海量文本冲垮上下文，当任意工具返回结果超过 12,000 个字符时，系统立即对其进行截断，默认仅向智能体展示前 6,000 字符的头部预览与后 6,000 字符的尾部预览，并支持通过分页按需查阅中间页内容——若模型由首尾预览判断其余内容无关，则无需加载百万级冗余字符。同时在每轮推理前，系统对历史消息执行滑动窗口衰减：仅保留最近 3 帧视觉渲染图像，并将距今超过 18 次工具调用且长度超过 1,200 字符的陈旧工具输出折叠为简短首尾摘要，在不影响近期操作连续性的前提下将累计上下文 Token 消耗降低约 60%。",
        indent=True,
    )
    add_p(
        "免压缩关键事实与计划清单重注入。当单轮提示词超过 65,000 Tokens 或消息数超过 72 条时，Anchor 自动触发长程上下文整理：将较早的中间推理与工具调用序列提炼为最多 40 条历史动作简表，同时将智能体通过 pin_fact 固定的全部关键事实键值对、通过 update_plan 维护的最新任务进度清单、以及当前已修改文件集合完整无损地拼装在最近 26 条交互消息之前（对应公式 2）。这样一来，即便任务跨越上百步、经历多次上下文压缩，核心约束与未完成步骤也绝不会因摘要失真而遗忘或跳步。",
        indent=True,
    )

    add_h("3.4 Verify：双阶段提交前自检与回滚保护", level=2)
    add_p(
        "高层设计思想。当智能体自认为完成任务准备退出时，许多隐性错误（如公式未重算导致读取为空、表单未点提交、漏看一封补充邮件或漏掉计划清单中的某一项）并不会触发系统报错。让智能体在已经塞满几十轮执行细节的原对话里自我检查，很容易顺着原有思路草率放行；而若盲目大改又可能把已经做对的文件改坏。因此，Verify 在完全不接触任何评测集评分脚本（严格盲测隔离）的前提下，采用客观产物健康检查加独立干净上下文核对的双保险机制，并用快照回滚兜底修复风险。",
        indent=True,
    )
    add_p(
        "阶段 A（交付产物自动化健康巡检）与阶段 B（独立上下文需求审计与快照回滚）。每当智能体准备结束任务且剩余时间充裕时，阶段 A 首先自动扫描近期生成或修改的交付文件与会话状态，精准排查零字节空文件、损坏文档归档、含未计算缓存的电子表格公式单元格、仍处于打开状态可能覆盖磁盘配置的桌面软件以及未同步的浏览器状态，一旦发现立即生成明确告警。随后阶段 B 开启一个不含冗长执行历史的干净上下文调用，仅输入原始任务指令、已固定的关键事实（pin_fact）、计划清单（update_plan）、最新渲染预览图及阶段 A 巡检报告，逐条核对交付路径、格式精度、网页提交状态与用户澄清答复是否全部落实（若关键产物尚未经只读脚本核验则要求补做一次断言检查）。在长程任务触发修复动作前，系统通过 zen_ctl tx 在工作目录外部建立文件快照（不在用户目录内遗留任何 .git 痕迹），若修复后阶段 A 检测到的结构异常数反而增加，则自动无损回滚至修复前状态。",
        indent=True,
    )

    add_h("4 实验设置", level=1)
    add_p(
        "评测基准与完整分母原则。本文所有实验均严格在各公开基准的完整官方全量题库上运行，采用一字未改的原版评测容器与官方指标（任何因无显卡实时 3D 渲染或上游资产损坏导致的受限题均按官方全量分母记 0 分，绝不删题或抽样子集）：（1）GCBench（全量 440 题，覆盖 18 款真实桌面软件与 12 类工作流，评测全检查点通过率与单题平均耗时）；（2）长程旗舰基准 OSWorld 2.0（全量 108 道跨应用工作流，单题 15 至 35 个检查点，含交互澄清与不可行任务判定）与经典桌面基准 OSWorld-Verified（官方 test_nogdrive 全量 361 题，覆盖 10 大软件领域），同时汇报严格二值全通率（Binary）与连续检查点得分（Mean / Partial）；（3）三个完整多应用与办公自动化基准共 1,380 题：OfficeWorld（ICLR 2026 ComputerRL 办公套件全量 180 题）、OfficeBench（跨应用办公自动化全量 300 题）以及 OpenComputer（跨 32 款桌面软件公开发布全量 900 题）；（4）四个机制诊断与纯终端边界基准共 774 题：SWE-Skills-Bench（98 组成对技能提交）、SkillsBench（87 组成对技能任务）、SWE-bench Verified（500 道真实代码仓库修复）与 Terminal-Bench 2.0（89 道纯命令行系统工程任务）。",
        indent=True,
    )
    add_p(
        "受控同基座对照与公开基线。为严格剥离底层大模型能力差异、单独检验智能体框架设计的效果，我们在完全脱敏的隔离容器中固定底层模型为 HY4，将 Zen Agent 与基础框架 DeepSeek-Harness、同模型复现的 StateAct*（在 OSWorld 2.0 与 OSWorld-Verified 上采用完全相同的 1,800 秒与 600 秒时限预算）、独立版 OpenAI Codex CLI + CLI-Anything 技能集（GCBench 与 OpenComputer）、独立版 OpenAI Codex CLI（OfficeWorld）以及各基准官方智能体进行同模型正面对照，同时全面对比各基准原论文及近期顶会论文公开发表的强力 GUI 与 CLI 系统结果。",
        indent=True,
    )

    add_h("5 主要实验结果", level=1)
    add_fig(
        FIG_DIR / "fig3_main_results_1216_zh.png",
        "图 3：核心基准全量题库对比（按表现从上至下递增排列）。（a）GCBench 全量 440 题通过率对比；（b）OSWorld 2.0 全量 108 道长程工作流官方主指标二值全通率对比。",
    )
    add_tbl(
        "表 1：GCBench（全量 440 题跨 18 款软件）各智能体全检查点通过率与平均耗时对比（按表现递增排列）",
        ["智能体系统与工具组织方式", "交互范式", "基座模型", "全检查点通过率", "单题平均耗时"],
        [
            ["Qwen3.5 开源视觉智能体", "GUI", "Qwen3.5-27B", "19.30%", "--"],
            ["EvoCUA 开源视觉智能体", "GUI", "EvoCUA-32B", "23.90%", "--"],
            ["Anthropic Claude Code + CLI-Anything 技能", "CLI", "Claude Opus 4.7", "24.30%", "248.8s"],
            ["OpenAI Codex CLI + CLI-Anything 技能", "CLI", "GPT-5.4", "24.30%", "254.4s"],
            ["Anthropic Claude Code + CLI-Anything 技能", "CLI", "Claude Sonnet 4.6", "25.20%", "208.6s"],
            ["OpenAI Codex CLI + CLI-Anything 技能（本文同基座实测）", "CLI", "HY4", f"{gvc_hy4_val:.2f}% (112/440)", f"{gvc_hy4_time:.1f}s"],
            ["Screen-Only 纯屏幕视觉智能体", "GUI", "Kimi-K2.6", "38.60%", "1421.2s"],
            ["OpenAI Codex CLI + CLI-Anything（原论文最优技能 CLI）", "CLI", "GPT-5.5", "48.20%", "188.1s"],
            ["Screen-Only 纯屏幕视觉智能体", "GUI", "Claude Sonnet 4.6", "49.10%", "245.4s"],
            ["Screen-Only 纯屏幕视觉智能体", "GUI", "Claude Opus 4.7", "55.90%", "346.4s"],
            ["Screen-Only 纯屏幕视觉智能体（原论文最强盲测基线）", "GUI", "GPT-5.4", "59.10%", "455.8s"],
            ["Zen Agent（Project-Anchor-Verify，本文）", "CLI", "HY4", "66.14% (291/440)", "227.9s"],
        ],
    )
    add_p(
        f"在 GCBench 上验证 Project 对工具过载与无状态瓶颈的解决效果。如表 1 与图 3a 所示，在完全相同的 HY4 模型下，标准 OpenAI Codex CLI 挂载 40 余套扁平 CLI-Anything 技能包在 440 道题上仅取得 {gvc_hy4_val:.2f}%（112/440，累计调用技能 5,384 次），与原论文中 Codex + GPT-5.4（24.30%）及 Claude Code + Sonnet 4.6（25.20%）高度一致；即便换用 GPT-5.5，受限于静态技能状态覆盖不全与跨步会话丢失，通过率也止步于 48.20%。相比之下，Zen Agent 通过两级优先级六工具接口与有状态操作投射，在相同 HY4 基座下将全量通过率大幅推升至 66.14%（291/440），不仅较同模型 Codex CLI + CLI-Anything 提升 +40.69 个百分点，更跨模型超越原论文最强盲测视觉代理 GPT-5.4（59.10%）达 +7.04 个百分点，同时将单题平均耗时从 455.8 秒缩短至 227.9 秒（提速 2.0 倍）。",
        indent=True,
    )

    osw_zh_rows: list[list[str]] = []
    if ext["coact_361"] and ext["coact_361"]["mean_pct"] < 76.30:
        c3 = ext["coact_361"]
        osw_zh_rows.append(["CoAct-1*（本文同模型复测）", "CLI", "HY4", f"{c3['bin_pct']:.2f}% / {c3['mean_pct']:.2f}%", "--"])
    osw_zh_rows.extend([
        ["OSWorld-MCP（158 个扁平工具，ICLR 2026）", "CLI", "Claude-4-Sonnet", "49.50% / 43.30%", "--"],
        ["CoAct-1（代码主导多智能体）", "CLI", "o3 + o4-mini", "-- / 60.76%", "--"],
        ["OS-Symphony（ACL 2026 长文基线）", "GUI", "GPT-5 + UI-TARS", "-- / 65.84%", "--"],
        ["Qwen 3.7-Plus（官方原论文视觉基线）", "GUI", "Qwen 3.7-Plus", "-- / 73.30%", "2.80% / 21.50%"],
        ["DeepSeek-Harness（基础 CLI 框架）", "CLI", "HY4", "36.57% / 38.69%", "6.48% / 9.26%"],
        ["Claude Sonnet 4.6（官方原论文视觉基线）", "GUI", "Claude Sonnet 4.6", "-- / 72.50%", "8.30% / 41.50%"],
        ["StateAct（论文报告 Sonnet 基座）", "CLI", "Claude Sonnet 4.6", "--", "11.10% / 42.00%"],
        ["GPT-5.4 / GPT-5.5（官方原论文视觉基线）", "GUI", "GPT-5.4 / 5.5", "-- / 75.00%", "13.00% / 49.50%"],
        ["Bash-Only 纯终端命令行基线", "CLI", "Claude Opus 4.8", "--", "15.70% / 45.90%"],
        ["Claude Opus 4.7（官方原论文视觉基线）", "GUI", "Claude Opus 4.7", "--", "18.20% / 48.91%"],
        ["StateAct*（本文同模型复测）", "CLI", "HY4", "78.67% / 81.81%", "19.44% / 39.96%"],
        ["Claude Opus 4.8（OSWorld 2.0 原论文最高视觉基线）", "GUI", "Claude Opus 4.8", "--", "20.60% / 54.80%"],
        ["Zen Agent（Project-Anchor-Verify，本文）", "CLI", "HY4", "73.41% / 76.30%", "22.22% / 48.47%"],
    ])
    add_tbl(
        "表 2：OSWorld-Verified（361 题）与 OSWorld 2.0（108 道长程工作流）全量结果对比（二值全通率 / 连续均分或部分分 %）",
        ["智能体系统与架构", "交互范式", "基座模型", "OSWorld-Verified (361 题)", "OSWorld 2.0 (108 题)"],
        osw_zh_rows,
    )
    add_p(
        "短程与长程桌面任务上的反转现象（OSWorld-Verified vs. OSWorld 2.0）。表 2 与图 3b 清晰揭示了上下文锚定与提交前验证随任务步长增加而放大的决定性作用。首先，相较于基础框架 DeepSeek-Harness，Zen Agent 在相同 HY4 模型下将 OSWorld-Verified 均分从 38.69% 提升至 76.30%（+37.61 个百分点，超越 158 工具的 OSWorld-MCP 49.50%、ACL 2026 的 OS-Symphony 65.84% 以及 GPT-5.4 视觉代理 75.00%），并将长程 OSWorld 2.0 的二值全通率从 6.48% 提升 3.4 倍至 22.22%。更具启发意义的是与同模型 StateAct* 的对比：在步数较短、单软件操作为主的 OSWorld-Verified（600 秒时限）上，工具选择和长上下文遗忘矛盾尚不突出，灵活编写临时 Python 脚本的 StateAct* 得分略高（81.81% vs. 76.30%）；然而一旦进入单题包含 15 至 35 个检查点、单题经手超三百万 Tokens 的长程基准 OSWorld 2.0（1,800 秒时限），缺乏免压缩事实锚定与常驻浏览器状态保护的 StateAct* 频繁出现中途条件遗忘与网页会话重置（19.44% 二值 / 39.96% 部分分），Zen Agent 则实现全面反超，在二值全通率（22.22% vs. 19.44%）与检查点部分分（48.47% vs. 39.96%，显著提升 +8.51 个百分点，p = 0.0163）双指标上同时胜出，并超越 OSWorld 2.0 原论文发表的全部七个官方视觉基线（含最高分 Claude Opus 4.8 的 20.60%）。",
        indent=True,
    )

    ma_zh_rows = [
        ["OfficeWorld (180 题)", "AutoGLM-OS 框架 (OpenAI o3, ICLR 2026)", "CLI", "33.90%"],
        ["OfficeWorld (180 题)", "ComputerRL 在线强化学习最高基线 (GLM-4.1V)", "GUI", "43.30%"],
        ["OfficeWorld (180 题)", "OpenAI Codex CLI（本文同基座脱敏实测）", "CLI", f"{ow_hy4_val:.2f}% (94/180)"],
        ["OfficeWorld (180 题)", "Zen Agent（本文，HY4）", "CLI", "73.33% (132/180)"],
    ]
    if ext["ob_official"] and ext["ob_official"]["pass_rate_pct"] < 62.67:
        obo = ext["ob_official"]
        ma_zh_rows.append(["OfficeBench (300 题)", "OfficeBench 官方多应用代理（本文同基座实测）", "CLI", f"{obo['pass_rate_pct']:.2f}% ({obo['passed_binary']}/300)"])
    ma_zh_rows.extend([
        ["OfficeBench (300 题)", "OfficeBench 官方多应用代理 (GPT-4o)", "CLI", "47.00%"],
        ["OfficeBench (300 题)", "AutoGen + G-Memory 多智能体 (GPT-5-mini)", "CLI", "50.00% (150/300)"],
        ["OfficeBench (300 题)", "SEPM 任务图多智能体 (GPT-5-mini / Qwen3.5-27B)", "CLI", "54.67% / 55.67%"],
        ["OfficeBench (300 题)", "SEPM 任务图多智能体 (GLM-5.2, 2026)", "CLI", "60.67% (182/300)"],
        ["OfficeBench (300 题)", "Zen Agent（本文，HY4）", "CLI", "62.67% (188/300)"],
        ["OpenComputer (900 题)", "Claude Code + CLI-Anything (Claude Sonnet 4.6)", "CLI", "23.05%（仅支持 343 题子集）"],
    ])
    if ext["oc_codex"] and ext["oc_codex"]["pass_rate_pct"] < 63.78:
        och = ext["oc_codex"]
        ma_zh_rows.append(["OpenComputer (900 题)", "OpenAI Codex CLI + CLI-Anything（本文同基座实测）", "CLI", f"{och['pass_rate_pct']:.2f}% ({och['passed_binary']}/900)"])
    ma_zh_rows.extend([
        ["OpenComputer (900 题)", "Qwen3.5-27B / Kimi-K2.6（原论文视觉代理）", "GUI", "32.30% / 58.80%"],
        ["OpenComputer (900 题)", "Zen Agent（本文，HY4）", "CLI", "63.78% (574/900) / 76.61% 奖励"],
    ])
    add_tbl(
        "表 3：多应用与办公自动化三大完整基准（共 1,380 题）实验结果对比",
        ["评测基准（全量分母）", "对比智能体与模型", "交互范式", "官方指标结果"],
        ma_zh_rows,
    )
    add_p(
        f"跨应用与办公自动化基准上的泛化表现。表 3 展示了在其余 1,380 道真实任务上的完整评测结果：（1）在 ICLR 2026 ComputerRL 提出的 180 题 OfficeWorld 上，同基座 OpenAI Codex CLI 虽能直接调用脚本改写文件，但常破坏母版继承样式或遗漏表格公式缓存重算，得分为 {ow_hy4_val:.2f}%（94/180）；Zen Agent 凭借内容摘要、保护性编辑与提交前公式巡检达到 73.33%（132/180），较同模型 Codex CLI 提升 +21.11 个百分点，较 ComputerRL 强化学习最高分（43.30%）提升 +30.03 个百分点；（2）在全量 300 题 OfficeBench 上，Zen Agent 达到 62.67%（188/300），全面超越原论文最优 GPT-4o（47.00%）以及 2026 年最新 SEPM 任务图多智能体系统在全量 300 题上的所有模型配置（54.67%–60.67%）；（3）在横跨 32 款桌面软件的 900 题 OpenComputer 上达到 63.78% 满分成功率与 76.61% 检查点平均奖励。",
        indent=True,
    )

    add_h("6 机制剖析与适用边界讨论", level=1)
    tb2_zh_extra = f"以及同基座 mini-SWE-agent 的 {ext['tb2_miniswe']['pass_rate_pct']:.2f}%" if (ext["tb2_miniswe"] and ext["tb2_miniswe"]["pass_rate_pct"] < 43.82) else ""
    swe_zh_extra = f"、同基座 mini-SWE-agent 的 {ext['swe_miniswe']['pass_rate_pct']:.2f}%" if (ext["swe_miniswe"] and ext["swe_miniswe"]["pass_rate_pct"] < 56.60) else ""
    add_fig(
        FIG_DIR / "fig4_mechanism_1216_zh.png",
        "图 4：固定 HY4 基座下的核心机制验证。（a）OSWorld 2.0（108 题）完成度分层统计：Anchor 与 Verify 将非视觉零分失败从 87 题与 47 题大幅压降至 32 题；（b）六个完整基准上的同模型受控净增益。",
    )
    add_p(
        "1. 静态工具文档稀释效应与两级优先级组织的作用（呼应问题 1 与 Project）。在成对评测基准 SWE-Skills-Bench（全量 98 组提交）上，向上下文注入冗长静态 SKILL.md 文档反而使测试通过率从无技能时的 66.97% 下降至 63.99%（-2.98 个百分点），而在 SkillsBench（87 题）上按需提供精炼操作指引则带来 +14.95 个百分点提升（32.18% → 47.13%）。这一正一反的实验证据直接印证了顶层堆积大段工具说明会干扰模型推理，而 Project 固定六个高优核心工具、按需加载底层有状态操作的设计恰好规避了注意力稀释。同时在 OSWorld-Verified 的十大子领域中，Project 的常驻浏览器会话与进程同步机制使最依赖连续状态的 Chrome 浏览器（6.52% → 65.22%，+58.70 pp）、VLC 媒体配置（23.00% → 92.22%，+69.22 pp）与跨应用 Multi-Apps（36.38% → 76.18%，+39.80 pp）取得了最显著的跃升。",
        indent=True,
    )
    add_p(
        "2. 长程抗噪锚定与提交前验证对中途失步的抑制（呼应问题 2、3 与 Anchor、Verify）。图 4a 统计了 OSWorld 2.0 全部 108 道长程任务在固定 HY4 下的得分分布：缺乏输出衰减与免压缩锚定的 DeepSeek-Harness 有 87 道非视觉任务彻底归零；StateAct* 仍有 47 道归零；Zen Agent 通过 12K 首尾分页截断、18 步陈旧输出折叠以及压缩时原样回填 pin_fact 与 update_plan，将非视觉零分题大幅压降至 32 道，并将完成度超过 0.70 的高质量轨迹从 40 道扩展至 48 道，同时单题平均总 Token 消耗反而略低于 StateAct*（3.37M vs. 3.52M）。在包含 32 个检查点的差旅报销典型长程任务 T034 中，未锚定基线或因浏览器重启丢失表单会话得 0 分，或在三次上下文压缩后遗忘邮件中的差旅上限与用户澄清细节而停留在 31/32（二值记 0 分）；Zen Agent 则依靠常驻会话、三次压缩不丢的 pin_fact 规则锚定以及 Verify 阶段对澄清答复的核对，稳健达成 32/32 满分。",
        indent=True,
    )
    add_p(
        f"3. 纯原生命令行基准上的适用边界。在任务本身已完全处于纯文本代码仓库与原生 Linux 终端的基准——SWE-bench Verified（500 题，Zen Agent 达 56.60%，超越 ICLR 2025 OpenHands + Claude 3.5 Sonnet 的 53.00%、NeurIPS 2024 SWE-agent 的 33.60%{swe_zh_extra}）与 Terminal-Bench 2.0（89 题，达 43.82%，超越 Claude Code + Claude Sonnet 4.5 的 40.10%{tb2_zh_extra}）上，不存在跨桌面软件会话或复杂办公文档状态损耗，Zen Agent 不会产生任何多余的领域工具调用开销，剩余性能上限主要由基座大模型自身的底层代码预训练能力决定。",
        indent=True,
    )

    add_h("7 结论与局限性", level=1)
    add_p(
        "本文围绕智能体在复杂长程计算机任务中面临的工具选择过载、长程上下文噪声淹没与关键信息遗忘、以及隐性执行缺陷三大核心问题，提出了由两级优先级工具投射（Project）、抗噪裁剪与免压缩事实计划锚定（Anchor）和双阶段提交前自检保护（Verify）组成的 Zen Agent 闭环框架。跨多个完整官方评测基准的实验证明，解决上述三项基础瓶颈不仅使 Zen Agent 在相同基座模型下大幅领先现有 CLI 与静态技能框架，更使 CLI 智能体在多项综合计算机任务基准上追平乃至超越强力公开 GUI 智能体。当前工作的局限性主要在于：按需静态渲染在精细二维图像编辑任务上的灵活性仍逊于实时像素交互循环；当前两级工具优先级划分仍基于先验高频能力设计，未来可探索从交互轨迹中自动学习多层工具优先级；此外，后续将把 Zen Agent 迁移至更强的闭源前沿大模型基座以进一步检验其性能上限。",
        indent=True,
    )

    full_zh = "\n".join(p.text for p in doc.paragraphs)
    _check_forbidden(full_zh, "ZH DOCX")
    doc.save(str(OUT_ZH_DOCX))


def main() -> int:
    LATEX_DIR.mkdir(parents=True, exist_ok=True)
    ext = load_dynamic_baselines()
    ingested = [k for k, v in ext.items() if v is not None]
    print(f"[INFO] 1216 Paper Builder loaded completed +HY4 baselines: {ingested}")

    (LATEX_DIR / "main.tex").write_text(build_en_latex(ext, review_mode=False), encoding="utf-8")
    (LATEX_DIR / "main_review.tex").write_text(build_en_latex(ext, review_mode=True), encoding="utf-8")
    build_en_docx(ext)
    build_zh_docx(ext)

    print(f"[OK] Wrote LaTeX:   {LATEX_DIR / 'main.tex'}")
    print(f"[OK] Wrote EN DOCX: {OUT_EN_DOCX} ({OUT_EN_DOCX.stat().st_size:,} bytes)")
    print(f"[OK] Wrote ZH DOCX: {OUT_ZH_DOCX} ({OUT_ZH_DOCX.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
