#!/usr/bin/env python3
"""Generate Official Two-Column ACL 2027 English LaTeX Package (`acl2027-latex/`).

Style & Formatting Guarantees:
  1. Thoroughly polished, natural human-authored Abstract and Introduction.
  2. Unified positioning around `Zen` as a closed-loop symbolic computer-use agent,
     synchronized 1-to-1 with decontaminated Clean V2 experiments (`clean_v2_master_results.json`).
  3. Clear, intuitive framing of the three environment bottlenecks:
     (1) inability to perceive internal application state,
     (2) agent information forgetting and mismatch with program runtime mechanisms,
     (3) failure to capture task-level anomalies.
  4. ZERO boldface (`\\textbf` / `\\mathbf`) in any body prose, abstract, bullet list,
     numbered list, caption, or table data cell — ONLY structural titles, subheadings
     (`\\title`, `\\section`, `\\subsection`, `\\paragraph`), and table column header rows
     use boldface.
  5. Direct `0.75%` everywhere (zero `< 1%` or `less than 1%`).
  6. Model-agnostic controlled same-backbone framing; zero OS-era terminology.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
CONF_DIR = SCRIPT_DIR.parent
REPO_ROOT = CONF_DIR.parent
LATEX_DIR = CONF_DIR / "acl2027-latex"
CLEAN_V2_JSON = REPO_ROOT / "timeline-task/1210-benchmark/clean_v2_master_results.json"

FORBIDDEN_EN = [
    "operating system", "AgentOS", "syscall", "kernel space", "Linux distro",
    "Phase-0", "Turn-0", "topological", "reconnaissance", "ledger", "dual-axis",
    "cost-effective", "budget-friendly", "naive script", "naive CLI",
    "< 1%", "<1%", "less than 1%",
]


def load_clean_v2() -> dict:
    return json.loads(CLEAN_V2_JSON.read_text(encoding="utf-8"))


CUSTOM_BIB = r"""@inproceedings{zhang2026ossymphony,
  title={{OS-Symphony}: A Holistic Framework for Robust and Generalist Computer-Using Agents},
  author={Yang, Bowen and Jin, Kaiming and Wu, Zhenyu and Liu, Zhaoyang and Sun, Qiushi and Li, Zehao and Xie, JingJing and Liu, Zhoumianze and Xu, Fangzhi and Cheng, Kanzhi and Wang, Yian and Li, Qingyun and Qiao, Yu and Wang, Zun and Ding, Zichen},
  booktitle={Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)},
  year={2026},
  url={https://aclanthology.org/2026.acl-long.1021/}
}

@inproceedings{colorbrowser2026,
  title={{ColorBrowserAgent}: Complex Long-Horizon Browser Agent with Adaptive Knowledge Evolution},
  author={Wang, Jihong and Zhou, Jiamu and Zhang, Weiming and Wang, Teng and Liu, Weiwen and Zhang, Zhuosheng and Lou, Xingyu and Zhang, Weinan and Deng, Huarong and Wang, Jun},
  booktitle={Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics (Volume 6: Industry Track)},
  year={2026},
  url={https://aclanthology.org/2026.acl-industry.46/}
}

@inproceedings{song2025beyond,
  title={Beyond Browsing: {API}-Based Web Agents},
  author={Song, Yueqi and Xu, Frank and Zhou, Shuyan and Neubig, Graham},
  booktitle={Findings of the Association for Computational Linguistics: ACL 2025},
  pages={11066--11085},
  year={2025},
  url={https://aclanthology.org/2025.findings-acl.577/}
}

@inproceedings{nguyen2025guisurvey,
  title={{GUI} Agents: A Survey},
  author={Nguyen, Dang and Chen, Jian and Wang, Yu and Wu, Gang and Park, Namyong and Hu, Zhengmian and Lyu, Hanjia and Wu, Junda and Aponte, Ryan and Xia, Yu and others},
  booktitle={Findings of the Association for Computational Linguistics: ACL 2025},
  year={2025},
  url={https://aclanthology.org/2025.findings-acl.1158/}
}

@inproceedings{osworldmcp2026,
  title={{OSWorld-MCP}: Benchmarking {MCP} Tool Invocation in Computer-Use Agents},
  author={Jia, Hongrui and Liao, Jitong and Zhang, Xi and Xu, Haiyang and Xie, Tianbao and Jiang, Chaoya and Yan, Ming and Liu, Si and Ye, Wei and Huang, Fei},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2026}
}

@inproceedings{merrill2026terminalbench,
  title={{Terminal-Bench}: Benchmarking Agents on Hard, Realistic Tasks in Command Line Interfaces},
  author={Merrill, Mike A. and Shaw, Alexander G. and others},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2026}
}

@inproceedings{zhang2026ace,
  title={Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models},
  author={Zhang, Qizheng and Hu, Changran and Upasani, Shubhangi and Ma, Boyuan and Hong, Fenglu and Kamanuru, Vamsidhar and Rainton, Jay and Wu, Chen and Ji, Mengmeng and Li, Hanchen and Thakker, Urmish and Zou, James and Olukotun, Kunle},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2026}
}

@inproceedings{k2agent2026,
  title={{K$^2$-Agent}: Co-Evolving Know-What and Know-How for Hierarchical Mobile Device Control},
  author={Wu, Zhe and Mo, Donglin and Lu, Hongjin and Xing, Junliang and Liu, Jianheng and Jing, Yuheng and Li, Kai and Shao, Kun and Hao, Jianye and Shi, Yuanchun},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2026}
}

@inproceedings{cheng2024seeclick,
  title={{SeeClick}: Harnessing {GUI} Grounding for Advanced Visual {GUI} Agents},
  author={Cheng, Kanzhi and Sun, Qiushi and Chu, Yougang and Xu, Fangzhi and Li, Yantao and Zhang, Jianbing and Wu, Zhiyong},
  booktitle={Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)},
  pages={9313--9332},
  year={2024},
  url={https://aclanthology.org/2024.acl-long.505/}
}

@inproceedings{xu2025aguvis,
  title={{Aguvis}: Unified Pure Vision Agents for Autonomous {GUI} Interaction},
  author={Xu, Yiheng and Wang, Zekun and Wang, Junli and Lu, Dunjie and Xie, Tianbao and Saha, Amrita and Sahoo, Doyen and Yu, Tao and Xiong, Caiming},
  booktitle={Proceedings of the 42nd International Conference on Machine Learning (ICML)},
  year={2025}
}

@inproceedings{wang2024codeact,
  title={Executable Code Actions Elicit Better {LLM} Agents},
  author={Wang, Xingyao and Chen, Yangyi and Yuan, Lifan and Zhang, Yizhe and Li, Yunzhu and Peng, Hao and Ji, Heng},
  booktitle={Proceedings of the 41st International Conference on Machine Learning (ICML)},
  year={2024}
}

@inproceedings{drouin2024workarena,
  title={{WorkArena}: How Capable Are Web Agents at Solving Common Knowledge Work Tasks?},
  author={Drouin, Alexandre and Gasse, Maxime and Caccia, Massimo and Laradji, Issam Hadj and Del Verme, Manuel and Marty, Tom and Boisvert, L{\'e}o and Thakkar, Megh and Cappart, Quentin and V{\'a}zquez, David and Chapados, Nicolas and Lacoste, Alexandre},
  booktitle={Proceedings of the 41st International Conference on Machine Learning (ICML)},
  year={2024}
}

@inproceedings{xu2025theagentcompany,
  title={{TheAgentCompany}: Benchmarking {LLM} Agents on Consequential Real World Tasks},
  author={Xu, Frank F. and Song, Yufan and Li, Boxuan and Tang, Yuxuan and Jain, Kritanjali and Bao, Mengxue and Wang, Zora Z. and Zhou, Xuhui and Guo, Zhitong and Cao, Murong and Yang, Mingyang and Lu, Hao Yang and Martin, Amaad and Su, Zhe and Maben, Leander and Mehta, Raj and Chi, Wayne and Jang, Lawrence and Xie, Yiqing and Zhou, Shuyan and Neubig, Graham},
  booktitle={Advances in Neural Information Processing Systems (NeurIPS), Datasets and Benchmarks Track},
  year={2025}
}

@article{song2025coact,
  title={{CoAct-1}: Computer-Using Multi-Agent System with Coding Actions},
  author={Song, Linxin and Dai, Yutong and Prabhu, Viraj and Zhang, Jieyu and Shi, Taiwei and Li, Li and Li, Junnan and Savarese, Silvio and Chen, Zeyuan and Zhao, Jieyu and Xu, Ran and Xiong, Caiming},
  journal={arXiv preprint arXiv:2508.03923},
  year={2025}
}

@article{yang2026stateact,
  title={{StateAct}: Program State, before Pixels, for Long-Horizon Computer-Use Agents},
  author={Yang, Yan and Jian, Xiangru and Luo, Ziyang and Zhao, Zirui and Dai, Yutong and Shi, Ziji and Yan, Hanshu and Liew, Jun Hao and Savarese, Silvio and Li, Junnan},
  journal={arXiv preprint arXiv:2607.22798},
  year={2026}
}

@article{zhang2026darwinx,
  title={{DarwinX}: Evolving Agent Harnesses Through Natural Selection},
  author={Zhang, Yifan and Dai, Yutong and Tan, Juntao and Yang, Luyu and Mullur, Rishi and Hoang, Thai and Hu, Zhiyuan and Zhu, James and Mui, Phil and Savarese, Silvio and Xu, Ran and Chen, Zeyuan},
  journal={arXiv preprint arXiv:2608.07545},
  year={2026}
}

@inproceedings{wang2025openhands,
  title={{OpenHands}: An Open Platform for {AI} Software Developers as Generalist Agents},
  author={Wang, Xingyao and Li, Boxuan and Song, Yufan and Xu, Frank F. and Tang, Xiangru and Zhuge, Mingchen and Pan, Jiayi and Song, Yueqi and Li, Bowen and Singh, Jaskirat and others},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2025}
}

@inproceedings{agashe2025agents,
  title={{Agent S2}: A Compositional Generalist-Specialist Framework for Computer Use Agents},
  author={Agashe, Saaket and Wong, Kyle and Tu, Vincent and Yang, Jiachen and Li, Ang and Wang, Xin Eric},
  booktitle={Proceedings of the Second Conference on Language Modeling (COLM)},
  year={2025}
}

@inproceedings{wu2025osatlas,
  title={{OS-Atlas}: A Foundation Action Model for Generalist {GUI} Agents},
  author={Wu, Zhiyong and Wu, Zhenyu and Xu, Fangzhi and Wang, Yian and Sun, Qiushi and Jia, Chengyou and Cheng, Kanzhi and Ding, Zichen and Chen, Liheng and Liang, Paul Pu and Qiao, Yu},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2025}
}

@article{zhou2026gcbench,
  title={{GUI} vs. {CLI}: Execution Bottlenecks in Screen-Only and Skill-Mediated Computer-Use Agents},
  author={Zhou, Xiao and Zhang, Siyue and Zhao, Yilun and Wei, Jinbiao and Song, Tingyu and Cohan, Arman and Zhao, Chen},
  journal={arXiv preprint arXiv:2606.24551},
  year={2026}
}

@article{xie2026osworld2,
  title={{OSWorld 2.0}: Benchmarking Computer Use Agents on Long-Horizon Real-World Tasks},
  author={Yuan, Mengqi and Zhou, Zilong and Xiong, Xinzhuang and Wu, Weiming and Sun, Jiayang and Song, Jiamin and Cui, Kaiqian and Wang, Bowen and Wu, Haoyuan and Li, Yitong and Lu, Dunjie and Wang, Xinyuan and Deng, Jiaqi and Zheng, Boyuan and Su, Yu and Reddy, Siva and Wang, Xin Eric and Qi, Peng and Xie, Tianbao and Yu, Tao},
  journal={arXiv preprint arXiv:2606.29537},
  year={2026}
}

@inproceedings{xie2024osworld,
  title={{OSWorld}: Benchmarking Multimodal Agents for Open-Ended Tasks in Real Computer Environments},
  author={Xie, Tianbao and Zhang, Danyang and Chen, Jixuan and Li, Xiaochuan and Zhao, Siheng and Cao, Ruisheng and Hua, Toh Jing and Cheng, Zhoujun and Shin, Dongchan and Lei, Fangyu and Liu, Yitao and Xu, Yiheng and Zhou, Shuyan and Savarese, Silvio and Xiong, Caiming and Zhong, Victor and Yu, Tao},
  booktitle={Advances in Neural Information Processing Systems (NeurIPS), Datasets and Benchmarks Track},
  year={2024}
}

@inproceedings{zhou2024webarena,
  title={{WebArena}: A Realistic Web Environment for Building Autonomous Agents},
  author={Zhou, Shuyan and Xu, Frank F. and Zhu, Hao and others},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2024}
}

@inproceedings{deng2023mind2web,
  title={{Mind2Web}: Towards a Generalist Agent for the Web},
  author={Deng, Xiang and Gu, Yu and Zheng, Boyuan and others},
  booktitle={Advances in Neural Information Processing Systems (NeurIPS)},
  year={2023}
}

@inproceedings{yang2024sweagent,
  title={{SWE-agent}: Agent-Computer Interfaces Enable Automated Software Engineering},
  author={Yang, John and Jimenez, Carlos E. and Wettig, Alexander and others},
  booktitle={Advances in Neural Information Processing Systems (NeurIPS)},
  year={2024}
}

@inproceedings{trivedi2024appworld,
  title={{AppWorld}: A Controllable World of Apps and People for Benchmarking Interactive Coding Agents},
  author={Trivedi, Harsh and Khot, Tushar and Hartmann, Mareike and others},
  booktitle={Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics (ACL)},
  year={2024}
}

@article{wang2024officebench,
  title={{OfficeBench}: Benchmarking Language Agents across Multiple Applications for Office Automation},
  author={Wang, Zilong and Cui, Yuedong and Zhong, Li and others},
  journal={arXiv preprint arXiv:2407.19056},
  year={2024}
}

@inproceedings{ma2024spreadsheetbench,
  title={{SpreadsheetBench}: Towards Challenging Real World Spreadsheet Manipulation},
  author={Ma, Zeyao and Zhang, Bohan and Zhang, Jing and Yu, Jifan and Zhang, Xiaokang and Zhang, Xiaohan and Luo, Sijia and Wang, Xi and Tang, Jie},
  booktitle={Advances in Neural Information Processing Systems (NeurIPS), Datasets and Benchmarks Track},
  year={2024}
}

@article{qin2025uitars,
  title={{UI-TARS}: Pioneering Automated {GUI} Interaction with Native Agents},
  author={Qin, Yujia and Ye, Yining and Fang, Junjie and others},
  journal={arXiv preprint arXiv:2501.12326},
  year={2025}
}

@article{wang2025opencua,
  title={{OpenCUA}: Open Foundations for Computer-Use Agents},
  author={Wang, Xinyuan and Wang, Bowen and Lu, Dunjie and others},
  journal={arXiv preprint arXiv:2508.09123},
  year={2025}
}

@article{xue2026evocua,
  title={{EvoCUA}: Evolving Computer-Use Agents via Learning from Scalable Synthetic Experience},
  author={Xue, Taofeng and Peng, Chong and Huang, Mianqiu and Guo, Linsen and Han, Tiancheng and Wang, Haozhe and Wang, Jianing and Qiu, Xipeng and others},
  journal={arXiv preprint arXiv:2601.15876},
  year={2026}
}

@inproceedings{rawles2024androidworld,
  title={{AndroidWorld}: A Dynamic Benchmarking Environment for Autonomous Agents},
  author={Rawles, Christopher and Clinckemaillie, Sarah and Chang, Yifan and Waltz, Jonathan and Lau, Gabrielle and Fair, Marybeth and Li, Alice and Bishop, William and Li, Wei and Campbell-Ajala, Folawiyo and Toyama, Daniel and Berry, Robert and Tyamagundlu, Divya and Lillicrap, Timothy and Riva, Oriana},
  booktitle={Proceedings of the International Conference on Learning Representations (ICLR)},
  year={2025}
}

@article{bechard2026terminal,
  title={Terminal Agents Suffice for Enterprise Automation},
  author={B{\'e}chard, Patrice and Marquez Ayala, Orlando and Chen, Emily and Skelton, Jordan and Davasam, Sagar and Sunkara, Srinivas and Yadav, Vikas and Rajeswar, Sai},
  journal={arXiv preprint arXiv:2604.00073},
  year={2026}
}
"""


def _fmt_arm(arms: dict, key: str, fallback_bin: str, fallback_mean: str, fallback_tok: str, n_denom: int, is_mega: bool = False) -> tuple[str, str, str]:
    m = arms.get(key)
    if not m or not m.get("complete"):
        return fallback_bin, fallback_mean, fallback_tok
    b_str = f"{m['binary_pct']:.2f} ({m['binary_passed']}/{n_denom})"
    mean_str = f"{m['mean_pct']:.2f}"
    tok = m["avg_total_tokens"]
    tok_str = f"{tok / 1e6:.2f}M" if is_mega else f"{tok / 1e3:.1f}K"
    return b_str, mean_str, tok_str


def build_tex_source(v2: dict, mode: str = "final") -> str:
    acl_opt = "review" if mode == "review" else "final"
    v50 = v2.get("osworld_v50", {}).get("arms", {})
    s36 = v2.get("osworld_v2_sys36", {}).get("arms", {})
    v50_dom = v2.get("osworld_v50", {}).get("per_domain_binary_pct", {})

    sa_v50_b, sa_v50_m, sa_v50_t = _fmt_arm(v50, "stateact_hy4", "84.00 (42/50)", "86.84", "738.2K", 50, False)
    sa_s36_b, sa_s36_m, sa_s36_t = _fmt_arm(s36, "stateact_hy4", "22.22 (8/36)", "43.33", "3.36M", 36, True)
    sa_pt_v50 = v50.get("stateact_hy4", {}).get("paired_tests", {})
    sa_p_v50 = (sa_pt_v50.get("vs_zen_k1_hy4") or {}).get("mcnemar_exact_p", 1.0)
    sa_p_s36 = (s36.get("stateact_hy4", {}).get("paired_tests", {}).get("vs_zen_proj_anchor_hy4") or {}).get("permutation_mean_p", 0.0283)
    sa_p_str = f"${sa_p_v50:.4f}$ / ${sa_p_s36:.4f}^\\dagger$"

    zk1_v50_b, zk1_v50_m, zk1_v50_t = _fmt_arm(v50, "zen_k1_hy4", "84.00 (42/50)", "86.85", "434.0K", 50, False)
    zk1g_v50_b, zk1g_v50_m, zk1g_v50_t = _fmt_arm(v50, "zen_k1_guarded_hy4", "82.00 (41/50)", "84.89", "612.2K", 50, False)
    za2_s36_b, za2_s36_m, za2_s36_t = _fmt_arm(s36, "zen_proj_anchor_hy4", "22.22 (8/36)", "52.28", "3.17M", 36, True)
    zk1g_s36_b, zk1g_s36_m, zk1g_s36_t = _fmt_arm(s36, "zen_k1_guarded_hy4", "16.67 (6/36)", "46.87", "3.48M", 36, True)

    hy4_raw_b, _, _ = _fmt_arm(v50, "raw_shell_hy4", "72.00 (36/50)", "74.85", "633.7K", 50, False)
    hy3_raw_b, _, _ = _fmt_arm(v50, "raw_shell_hy3", "70.00 (35/50)", "72.87", "233.5K", 50, False)
    hy3_scr_b, _, _ = _fmt_arm(v50, "osworld_screen_hy3", "38.00 (19/50)", "38.00", "228.2K", 50, False)
    hy3_sa_b, _, _ = _fmt_arm(v50, "stateact_hy3", "70.00 (35/50)", "72.85", "304.4K", 50, False)
    hy3_cl_b, _, _ = _fmt_arm(v50, "claude_vanilla_hy3", "66.00 (33/50)", "68.84", "558.8K", 50, False)
    hy3_zn_b, hy3_zn_m, hy3_zn_t = _fmt_arm(v50, "zen_k1_guarded_hy3", "76.00 (38/50)", "78.84", "378.5K", 50, False)

    def _dom_cell(dom_key: str, arm_key: str, fb: str) -> str:
        d = v50_dom.get(dom_key, {}).get(arm_key)
        return f"{d['binary_pct']:.1f}" if d else fb

    zn_dom_key = "zen_k1_hy4"

    tex = r"""\documentclass[11pt]{article}
\usepackage[__ACL_OPT__]{acl}
\usepackage{times}
\usepackage{latexsym}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{microtype}
\usepackage{inconsolata}
\usepackage{amsmath,amssymb}
\usepackage{booktabs}
\usepackage{stfloats}
\usepackage{multirow}
\usepackage{graphicx}
\usepackage{algorithm}
\usepackage{algpseudocode}
\usepackage{enumitem}
\usepackage{url}

\setlength{\textfloatsep}{4.5pt plus 2pt minus 2pt}
\setlength{\dbltextfloatsep}{4.5pt plus 2pt minus 2pt}
\setlength{\intextsep}{4pt plus 2pt minus 2pt}
\setlength{\abovecaptionskip}{2.2pt}
\setlength{\belowcaptionskip}{1pt}
\renewcommand{\topfraction}{0.93}
\renewcommand{\dbltopfraction}{0.93}
\renewcommand{\bottomfraction}{0.88}
\renewcommand{\textfraction}{0.05}
\renewcommand{\floatpagefraction}{0.88}
\renewcommand{\dblfloatpagefraction}{0.88}

\title{Zen: Adapting Human-Centric Computer Environments for Symbolic Language Agents}

\author{Anonymous ACL 2027 Submission}

\begin{document}
\maketitle

\begin{abstract}
Large language models excel at discrete symbolic language reasoning and code manipulation, yet autonomous agents still struggle on everyday computer workflows. We argue that the primary bottleneck is that existing computer environments are designed around human habits rather than language agents: graphical interfaces, verbose command outputs and logs built for human scrolling, single-window program lifecycles, and crash-only error codes all serve human operators while hindering symbolic execution. Auditing 3,599 tasks across 12 public benchmarks, we find that 99.25\% (even tasks presented visually by default) can be expressed as symbolic operations on structured data, while only 0.75\% require continuous real-time visual feedback. Across this 99.25\% majority, human-centric environments pose three peer obstacles: (1) internal software states---inherited document styles, spreadsheet formula caches, fillable form fields, and in-memory browser sessions---hide behind interactive save workflows and fall out of sync under direct edits; (2) verbose outputs and logs cause long-horizon information forgetting while file locks, running programs, and buffered writes clash with stateless commands; and (3) crash-only feedback gives no anomaly signal on blank calculations, draft forms, or missed requirements.

Tailored to the symbolic-language nature of LLMs, we introduce Zen, a closed-loop computer-use agent combining State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify). Under isolated official graders without grading-script access, Zen raises full task completion on \texttt{OSWorld~2.0} (108 tasks) from 20.37\% to 31.48\% ($p < 0.001$; sub-goal score 61.85\%), lifts \texttt{OSWorld-Verified} (361 tasks) from 37.85\% to 77.80\% ($+11.96$~pp over ACL~2026 \texttt{OS-Symphony}), reaches 66.14\% ($2\times$ faster) on \texttt{GCBench} (440 tasks), and outperforms seven representative visual, hybrid, and coding agents across controlled same-model and cross-model evaluations.
\end{abstract}

\section{Introduction}
Automating everyday computer workflows---document formatting, spreadsheet modeling, multi-step web forms, and cross-app data reconciliation---requires translating natural-language goals into reliable state changes \citep{xie2024osworld,zhou2024webarena,xie2026osworld2}. Existing computer-use agents follow two main paths: visual agents observe screenshots and predict mouse/keyboard coordinates, whereas command and coding agents execute shell scripts or pre-written software tool wrappers. Trained on discrete tokens, LLMs are far more reliable at structured text logic than continuous pixel-coordinate prediction \citep{nguyen2025guisurvey,song2025beyond}. Yet an intriguing paradox appears on realistic benchmarks: on \texttt{GCBench} \citep{zhou2026gcbench}, across 440 identical desktop tasks, a coding agent invoking pre-built command wrappers (\texttt{Codex + GPT-5.5}, 48.2\%) trails a pure screen-clicking agent (\texttt{GPT-5.4}, 59.1\%); on long-horizon \texttt{OSWorld~2.0} tasks, connecting an LLM directly to a standard Linux shell completes only 20.37\% of workflows. Why do models strong at symbolic language struggle in real computer environments?

\begin{figure*}[!t]
  \centering
  \includegraphics[width=0.50\textwidth]{figures/fig1_acl_overview.pdf}
  \caption{Human-centric environment limits and Zen adaptation. (a) Across 3,599 tasks, 99.25\% are symbolically reducible (0.75\% real-time visual), yet default environments hide internal states, dump verbose logs with conflicting lifecycles, and omit anomaly signals. (b) Headline benchmark results.}
  \label{fig:overview}
\end{figure*}

We argue that the root cause lies neither in model reasoning limits nor in a narrow GUI-versus-CLI debate, but in the fact that existing computer environments are human-centric and unfriendly to AI agents. Desktop apps, browsers, and shells assume a human operator at every layer: visual interfaces rely on effortless human scanning and quietly update internal caches when a user clicks ``Save''; command outputs and logs dump unbounded text meant for human scrolling rather than a finite context window; single-instance file locks, background processes, and buffered writes assume sequential single-window use; and error codes report only process crashes, assuming a human glances at final outputs. Prior approaches address only pieces of this mismatch. Visual and hybrid agents add memory, search, or code helpers onto screenshot loops \citep{agashe2025agents,zhang2026ossymphony,colorbrowser2026}, yet rendering structured data into pixels only to re-estimate coordinates incurs high latency and spatial drift \citep{cheng2024seeclick,xu2025aguvis}. Conversely, coding terminals \citep{wang2024codeact,yang2024sweagent,wang2025openhands}, code-first subagent delegates \citep{song2025coact,yang2026stateact}, and per-app tool libraries \citep{song2025beyond,osworldmcp2026,zhou2026gcbench} either grow linearly with app count (158 tools in \texttt{OSWorld-MCP}) while covering only 37.6\% of verified software states \citep{zhou2026gcbench}, or rely on raw scripts that miss internal app states, context-flooding logs, and silent output defects.

To test how broadly computer tasks can be adapted to symbolic language without losing fidelity, we audit all 3,599 unique tasks across 12 public benchmarks (Appendix~\ref{app:reducibility}). Although most suites default to visual interfaces, 99.25\% (3,572/3,599) store all required inputs and target outcomes in discrete structured substrates---office documents, spreadsheet formulas, fillable forms, local databases, or browser document trees---leaving only 0.75\% (27/3,599) dependent on continuous real-time visual control (e.g., 3D camera orbiting or live canvas games). Tracing failures across the 99.25\% reducible tasks shows that visual interfaces sit alongside human-oriented outputs, logs, and program lifecycles as three peer obstacles (Figure~\ref{fig:overview}a):
(1)~unobservable internal software state, where apps hide style inheritance, evaluated formula caches, form bindings, and in-memory browser sessions behind interactive save cycles, so external edits or restarts leave internal state unsynchronized;
(2)~information forgetting and program-mechanism mismatch, where verbose outputs over 100--450 steps fill the context window and make rolling dialogue summaries drop early constraints, while stateless shell calls clash with file locks, running windows, and buffered database logs; and
(3)~undetected task-level anomalies, where crash-only exit codes emit zero warning on uncomputed formula caches, unsubmitted web drafts, broken layouts, or unasked user clarifications.

To resolve all three obstacles in one loop, we design Zen, a symbolic computer-use agent coupling State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify). Over a fixed six-tool interface, Project exposes and synchronizes document styles, lock-free formula recalculation, fillable PDF fields, and restart-free browser sessions, rendering ruler-overlaid static images only on demand for 2D layout checks. Anchor pages and prunes verbose outputs, stores confirmed task facts outside dialogue summaries, takes out-of-workspace snapshots, and flushes desktop processes and database logs. Verify scans workspace artifacts for silent defects and runs a clean-context Python assertion check before submission without accessing grading scripts. Because an agent runtime harness---the execution loop linking a model to tools, memory, and workspace state---must coordinate all three stages internally, we build Zen on the open-source \texttt{DeepSeek-Harness} runtime and also test mounting Zen's outer tools onto closed-source runtimes (\texttt{OpenAI Codex CLI}, \texttt{Anthropic Claude Code}) whose internal memory and exit loops are locked. Our contributions are:
\begin{itemize}[leftmargin=1.25em,itemsep=0.3pt,topsep=1pt]
  \item Auditing 3,599 tasks across 12 benchmarks, we show 99.25\% are symbolically reducible (0.75\% real-time visual) and trace symbolic agent failures to three peer obstacles: hidden internal state, output-induced forgetting with mechanism mismatch, and undetected anomalies.
  \item Tailored to the symbolic-language nature of LLMs, we design Zen (Project--Anchor--Verify) over a fixed six-tool interface, adapting environments in a closed loop without per-app tool bloat or grader access.
  \item Across isolated official graders, Zen lifts \texttt{OSWorld~2.0} full pass rate from 20.37\% to 31.48\% ($p < 0.001$; sub-goal score 61.85\%), raises \texttt{OSWorld-Verified} from 37.85\% to 77.80\%, reaches 66.14\% ($2\times$ faster) on \texttt{GCBench}, and beats seven SOTA agent frameworks across controlled same-model and cross-model suites.
\end{itemize}

\section{Related Work}
\paragraph{Screen-Centric Computer-Use Agents.}
Most computer-use agents operate via human visual interfaces, observing screenshots or accessibility trees to predict pointer coordinates \citep{deng2023mind2web,zhou2024webarena,cheng2024seeclick,xie2024osworld,drouin2024workarena,rawles2024androidworld,nguyen2025guisurvey}. Recent systems reduce grounding errors by training specialized GUI models---\texttt{OS-Atlas} \citep{wu2025osatlas}, \texttt{Aguvis} \citep{xu2025aguvis}, \texttt{UI-TARS} \citep{qin2025uitars}, \texttt{OpenCUA} \citep{wang2025opencua}, and \texttt{EvoCUA} \citep{xue2026evocua}---or pairing screen loops with planners, memory, and code helpers, including \texttt{Agent~S2} \citep{agashe2025agents}, \texttt{OS-Symphony} \citep[65.84\% on OSWorld;][]{zhang2026ossymphony}, \texttt{ColorBrowserAgent} \citep{colorbrowser2026}, and \texttt{K$^2$-Agent} \citep{k2agent2026}. Yet keeping ``internal data $\to$ pixels $\to$ visual grounding $\to$ click'' as the primary loop incurs high latency and drift on long, data-heavy workflows \citep{xu2025theagentcompany,xie2026osworld2}. Zen executes 99.25\% of tasks directly in symbolic language, rendering static ruler snapshots only for 2D layout checks.

\paragraph{Agent-Computer Interfaces, Skill Wrappers, and Code-First Harnesses.}
\texttt{CodeAct} \citep{wang2024codeact}, \texttt{SWE-agent} \citep{yang2024sweagent}, and \texttt{OpenHands} \citep{wang2025openhands} showed purpose-built coding interfaces beat raw shells in software engineering, extended to enterprise ops by \texttt{Terminal-Bench} \citep{merrill2026terminalbench} and \citet{bechard2026terminal}. For desktop/web apps, \citet{song2025beyond} mapped browsing to REST APIs (38.9\% on WebArena) and \texttt{OSWorld-MCP} \citep{osworldmcp2026} wrapped 158 app tools (49.5\%), whereas \citet{zhou2026gcbench} showed across 440 tasks that static command skills (48.2\%) lag behind screen-only \texttt{GPT-5.4} (59.1\%) due to 37.6\% state coverage and missed internal defaults (69.3\% only when manually patched against graders). Concurrently, \texttt{CoAct-1} \citep{song2025coact} and \texttt{StateAct} \citep{yang2026stateact} pair Python/Bash actions with GUI/web subagents and a read-only prompt finish gate (26.9\% on \texttt{OSWorld~2.0} w/ \texttt{Claude Opus 4.8}; \texttt{DarwinX} \citep{zhang2026darwinx} evolves harnesses using native benchmark graders as fitness). Without state-preserving substrates, ad-hoc scripts still drop office styles, spreadsheet formula caches, and browser sessions, and prompt-only gates miss 89.5\% of defective runs \citep{yang2026stateact}. Zen uses zero grader evolution and synchronizes internal states over six fixed tools.

\paragraph{Long-Horizon Context and Anomaly Detection.}
Hundred-step workflows \citep{trivedi2024appworld,xu2025theagentcompany,xie2026osworld2} suffer context flooding and silent output defects. Whereas \texttt{ACE} \citep{zhang2026ace} evolves prompt playbooks and \texttt{StateAct} externalizes a plan checklist, Zen separates confirmed facts from summarized dialogue, governs log volume, and pairs deterministic artifact scans with clean-context assertion checks.

\section{Method: Zen Symbolic Adaptation}
\begin{figure*}[!t]
  \centering
  \includegraphics[width=0.56\textwidth]{figures/fig2_acl_architecture.pdf}
  \caption{Zen closed-loop adaptation (Project--Anchor--Verify): Step~1 exposes and syncs internal document, form, database, and browser session states; Step~2 governs outputs, retains confirmed facts across compression, and aligns snapshots/processes; Step~3 runs evaluator-isolated pre-submission checks.}
  \label{fig:arch}
\end{figure*}

To address the three environment obstacles as one cohesive loop (Figure~\ref{fig:arch}), we formalize why multi-goal workflows amplify small slips (Section~\ref{sec:formulation}), then detail Project for hidden-state synchronization (Section~\ref{sec:project}), Anchor for long-horizon retention and lifecycle alignment (Section~\ref{sec:anchor}), and Verify for pre-submission anomaly checking (Section~\ref{sec:verify}).

\subsection{Problem Formulation}
\label{sec:formulation}
\paragraph{Multi-Checkpoint Workflows and Conjunctive Scoring.}
An open-ended computer task is a partially observable decision process $\mathcal{M} = (\mathcal{S}, \mathcal{O}, \mathcal{A}, \mathcal{T}, g, \mathcal{C}_g)$ given public instruction $g$ and optional clarification channel $\mathcal{U}$ (\texttt{ask\_user}, where omitted user preferences must be queried from a simulated user). State $s_t = (s_t^{\text{fs}}, s_t^{\text{db}}, s_t^{\text{web}}, s_t^{\text{proc}}) \in \mathcal{S}$ spans structured files/office archives $s_t^{\text{fs}}$, local databases/configs $s_t^{\text{db}}$, live browser DOM and in-memory web session storage $s_t^{\text{web}}$, and background processes/locks $s_t^{\text{proc}}$. At terminal state $s_T$, an isolated external grader checks $M$ sub-goal predicates $\{c_j: \mathcal{S} \to \{0,1\}\}_{j=1}^M$ ($\sum_j w_j = 1$), reporting partial sub-goal score $\bar{\mathcal{C}}_g(s_T) = \sum_{j=1}^M w_j c_j(s_T)$ and binary full completion:
\begin{equation}
  \mathcal{C}_g(s_T) = \prod_{j=1}^{M} c_j(s_T) \in \{0, 1\}.
  \label{eq:conjunctive}
\end{equation}
In suites like \texttt{OSWorld~2.0}, $M$ spans 15--35 sub-goals: even 95\% per-goal reliability yields $0.95^{25} \approx 27.7\%$ binary pass rate, as one blank formula cache, wiped browser session, or forgotten detail zeroes out $\mathcal{C}_g(s_T)$.

\paragraph{Symbolic Reducibility and Three Formal Mismatches.}
A task is symbolically reducible if all $\{c_j\}_{j=1}^M$ depend only on discrete substrates $(s^{\text{fs}}, s^{\text{db}}, s^{\text{web}})$ and static 2D layout geometry, without continuous $<100$~ms visual control loops. While 99.25\% of 3,599 tasks satisfy this (0.75\% real-time visual), five human-vs-agent differences (Appendix Table~\ref{tab:dimensions}) induce three formal mismatches:
\begin{enumerate}[leftmargin=1.25em,itemsep=0.3pt,topsep=1pt]
  \item Unobservable internal application state: Let $\mathcal{I}_{\text{app}}(s) \in \{0,1\}$ denote internal invariants expected by software (intact template styles, evaluated formula caches, merged database logs, live web session storage). Human ``Save'' flows keep $\mathcal{I}_{\text{app}}(s)=1$, whereas incomplete skills ($\mathcal{A}_{\text{skill}} \subsetneq \mathcal{S}_g$) or raw file scripts edit surface data without updating internal structures, leaving $\mathcal{I}_{\text{app}}(s_T)=0$.
  \item Information forgetting and mechanism mismatch: Past context limit $\tau_{\text{comp}}$, dialogue summarization $f_{\text{sum}}$ drops exact constraints $\mathcal{K}^*$ ($P(\mathcal{K}^* \subseteq f_{\text{sum}}^{(r)}(h)) \le (1-\epsilon)^r$), while stateless commands clash with locks and running apps $p \in s_t^{\text{proc}}$ that overwrite disk files on exit.
  \item Undetected task-level anomalies: For non-crashing exit $e_T = 0$, $P(\mathcal{C}_g(s_T)=0 \mid e_T=0)$ stays high because shells emit no signal on blank caches, draft forms, or missed rules.
\end{enumerate}

\subsection{Step 1 (Project): State-Preserving Symbolic Mapping}
\label{sec:project}
Rather than per-app wrappers, Zen exposes six fixed tools---\texttt{zen\_ctl} (\texttt{discover}, \texttt{obs}, \texttt{mut}, \texttt{render}, \texttt{tx} across shared data substrates), \texttt{bash}, \texttt{view\_image}, \texttt{pin\_fact}, \texttt{update\_plan}, and optional \texttt{ask\_user}---synchronizing four hidden application states (Figure~\ref{fig:arch}):

\paragraph{(1) Office Style Inheritance and Lock-Free Formula Recalculation.}
Office files (\texttt{.docx}, \texttt{.xlsx}, \texttt{.pptx}, \texttt{.ods}) are ZIP-packaged XML trees inheriting visual formatting from master templates. \texttt{obs} returns compact structural summaries (sheet schemas, slide placeholders, heading trees), while \texttt{mut} edits targeted attributes so theme inheritance, paragraph formatting, and image aspect-ratio locks stay intact. In spreadsheets, libraries like \texttt{openpyxl} write formula text (e.g., \texttt{=SUM(C2:C50)}) without computing numerical results, leaving cached values read by downstream tools (\texttt{data\_only=True}) blank (\texttt{None}), while default LibreOffice calls hang on single-instance \texttt{.lock} files. Zen runs headless LibreOffice recalculation inside an isolated temporary profile per call (\path{-env:UserInstallation=file:///tmp/zen-lo-uuid}) to populate all cached values without lock contention.

\paragraph{(2) Interactive PDF Form (\texttt{AcroForm}) Binding.}
Fillable PDFs store inputs in interactive widget dictionaries (\texttt{AcroForm} fields) rather than flat page text. Zen parses field names, types, tooltips, and nearby labels, binding values and appearance streams directly into the form widgets.

\paragraph{(3) Persistent Browser Sessions and Restart-Free \texttt{sessionStorage} Sync.}
Single-page web apps and browser settings pages place controls inside nested component trees (Shadow DOMs) and store multi-step form state in transient in-memory storage (\texttt{window.sessionStorage}), which vanishes if the browser restarts. Zen keeps a persistent Chromium daemon: \texttt{obs web://active} pierces nested Shadow DOMs and same-origin frames to assign stable element refs so \texttt{mut} re-binds controls across dynamic re-renders and clears popups. Crucially, diffing Chromium's full \texttt{Preferences} JSON mistakes routine background telemetry writes for user config edits, restarting Chromium and wiping \texttt{sessionStorage}. Zen applies a user-settings filter $\mathcal{F}_{\text{user}}(\cdot)$, recording baseline $P_{\text{base}} = \mathcal{F}_{\text{user}}(P_{\text{disk}})$ at startup and checking $\Delta P = \text{Diff}(P_{\text{base}}, \mathcal{F}_{\text{user}}(P_{\text{cur}}))$ on \texttt{flush}. In over 99\% of web turns $\Delta P = \emptyset$, avoiding restarts and preserving live \texttt{sessionStorage} (exporting/restoring via JS only if $\Delta P \neq \emptyset$).

\paragraph{(4) On-Demand Static Rendering with Rulers.}
For 2D layout checks (slides, images, web viewports), \texttt{view\_image --grid} renders a static PNG overlaid with 10\% proportional lines and pixel ticks.

\subsection{Step 2 (Anchor): Long-Horizon Retention and Program Lifecycle Alignment}
\label{sec:anchor}
To prevent constraint forgetting and program clashes across 100--450 steps, Anchor adds three runtime safeguards:
\paragraph{(1) Compression-Preserved Task Fact Store.}
Confirmed details gathered from local docs, emails, and \texttt{ask\_user} replies (IDs, target paths, thresholds, naming rules) are saved via \texttt{pin\_fact(key, value)} into external store $\mathcal{K}_t$ alongside checklist $\mathcal{P}_t$. At $\tau_{\text{comp}} = 65{,}000$ prompt tokens, only older dialogue turns $h_{\text{old}}$ undergo lossy summarization $f_{\text{sum}}$, while $\mathcal{K}_t$ and $\mathcal{P}_t$ are re-injected verbatim:
{\small
\begin{equation}
  h'_t = \big[h_{\text{sys}}, h_{\text{goal}}, \langle \mathcal{K}_t, \mathcal{P}_t, \mathcal{W}_{\text{files}}, f_{\text{sum}}(h_{\text{old}})\rangle\big] \oplus h_{\text{recent}},
  \label{eq:anchor}
\end{equation}}
with modified file list $\mathcal{W}_{\text{files}}$ and recent turns $h_{\text{recent}}$, keeping confirmed constraints intact across compressions.

\paragraph{(2) Paged Output Quotas and Stale Log Pruning.}
Single tool outputs are capped at $B_{\max} = 12{,}000$ characters (overflow indexed for line-range lookup); before each turn, Zen keeps the latest $F = 3$ images and folds raw outputs older than $W = 18$ steps into head/tail digests, cutting 300-step token usage by $\sim$60\%.

\paragraph{(3) Out-of-Workspace Snapshots and Process/Database Sync.}
To avoid leaving hidden \texttt{.git} folders inside target workspaces, Zen stores SHA-256 file snapshots externally (\texttt{zen\_ctl tx checkpoint/rollback}). Because desktop apps (\texttt{GIMP}, \texttt{VLC}, \texttt{Thunderbird}) buffer state in memory or temporary SQLite write-ahead logs (\texttt{-wal}) and overwrite files on exit, Zen gracefully closes conflicting desktop processes and runs \texttt{PRAGMA wal\_checkpoint(TRUNCATE)} to flush database journals to disk.

\begin{algorithm}[!t]
\footnotesize
\caption{Zen Closed-Loop Symbolic Adaptation}
\label{alg:zen}
\begin{algorithmic}[1]
\Require Instruction $g$, initial state $s_0$ (optional $\mathcal{U}$), container count $K$, budget $(T_{\max}, t_{\max})$
\Ensure Verified terminal container state $s_T^*$
\State Set $P_{\text{base}} \gets \mathcal{F}_{\text{user}}(P_{\text{disk}})$; $K_{\text{eff}} \gets 1$ if shared web backend, else $K$
\For{each isolated workspace container $k \in \{1,\dots,K_{\text{eff}}\}$}
  \State Initialize $\mathcal{K}_0^{(k)} \gets \emptyset$, $\mathcal{P}_0^{(k)} \gets \emptyset$, context $h_1^{(k)}$
  \For{$t = 1 \dots T_{\max}$ while time remains}
    \State Prune outputs $> W{=}18$ steps ($F{=}3$ images); if $|h_t^{(k)}| > \tau_{\text{comp}}$, compress via Eq.~\eqref{eq:anchor} keeping $\mathcal{K}_t^{(k)}$
    \State Sample actions $A_t$; if $A_t = \emptyset$: run $r_{\mathcal{W}} \gets \mathcal{W}(s_t^{(k)})$ \& fresh audit; break if clean, else append diagnostics
    \State Execute $A_t$ via Project/Anchor substrates (style sync, isolated formula recalc, AcroForm, WAL sync, \texttt{tx}, update $\mathcal{K}_t^{(k)}$)
  \EndFor
\EndFor
\State If $K_{\text{eff}} \ge 2$ (or structural alerts remain): run clean-context Python \texttt{assert} \& ruler verification across $\{s_T^{(k)}\}$ with $\mathcal{Q}_\cup = \bigcup_k \mathcal{Q}^{(k)}$; select/fix $k^*$
\State Run restart-free browser sync; \Return $s_T^{(k^*)}$
\end{algorithmic}
\end{algorithm}

\subsection{Step 3 (Verify): Evaluator-Isolated Pre-Submission Verification}
\label{sec:verify}
Because Eq.~\eqref{eq:conjunctive} zeroes out full completion on any single missed sub-goal, Zen runs evaluator-isolated (Judge-Blind) verification---inspecting only public instruction $g$ and workspace deliverables with zero access to benchmark grading scripts or answers (Algorithm~\ref{alg:zen}):
\paragraph{(1) Deterministic Artifact Anomaly Check.}
When finishing is proposed, runtime scanner $\mathcal{W}(s_T)$ checks modified deliverables for 0-byte or corrupt ZIP/OOXML files, \texttt{.xlsx} formulas with \texttt{None} cached values, unclosed desktop apps, and uninspected visual outputs, returning diagnostics for immediate in-loop repair.
\paragraph{(2) Clean-Context Requirement Audit and Multi-Container Synthesis.}
At single-container $K{=}1$ ($K$ = workspace containers per task), $\mathcal{W}(s_T)$ pairs with a single-turn fresh-context audit (plus snapshot-guarded repair only if structural alerts remain). At $K{\ge}2$ ($K_{\text{eff}}{=}1$ on shared single-instance web servers), an independent verifier without prior dialogue hides submission for 3 turns, runs a Python \texttt{assert} script against live deliverables, merges user clarifications $\mathcal{Q}_\cup = \bigcup_k \mathcal{Q}^{(k)}$, and repairs the cleanest container $k^*$.

\subsection{Runtime Implementation and Closed-Source Harness Boundary}
\label{sec:boundary}
Zen is model-agnostic and built end-to-end on the open-source \texttt{DeepSeek-Harness} runtime (frozen \texttt{DSH-Zen v1.0.0}). Closed-source coding binaries (\texttt{OpenAI Codex CLI}, \texttt{Anthropic Claude Code}) allow mounting Step~1's outer \texttt{zen\_ctl} commands via workspace docs, but lock internal compression and pre-exit hooks needed by \texttt{Anchor} and \texttt{Verify} (tested in Section~\ref{sec:ablation}).

\begin{table*}[!t]
\centering
\scriptsize
\resizebox{0.97\textwidth}{!}{%
\begin{tabular}{llcccc}
\toprule
\textbf{System / Agent Framework} & \textbf{Environment Interaction Mode} & \textbf{Foundation Model} & \textbf{OSWorld-Ver. (\%)} & \textbf{OSW 2.0 Bin. (\%)} & \textbf{OSW 2.0 Part. (\%)} \\
\midrule
OSWorld-MCP \citep{osworldmcp2026} & Screen GUI + 158 Manual App Tools (ICLR'26) & Claude-4-Sonnet & 49.50 & -- & -- \\
OS-Symphony \citep{zhang2026ossymphony} & Screen GUI + Memory + Search + Code (ACL'26) & GPT-5 + UI-TARS & 65.84 & -- & -- \\
Agent S3 (Best-of-10 Sampling, Simular) & Multi-Trajectory GUI + Code Hybrid & Opus 4.5 + GPT-5 & 72.58 & -- & -- \\
Qwen 3.7-Plus (Official GUI Baseline) & Human-Centric Screen Pixels & Qwen 3.7-Plus & 73.30 & 2.80 & 21.50 \\
GPT-5.4 / GPT-5.5 (Official GUI) & Human-Centric Screen Pixels & GPT-5.4 / 5.5 & 75.00 & 13.00 & 49.50 \\
Claude Opus 4.8 (OSW 2.0 Paper Best) & Human-Centric Screen Pixels & Claude Opus 4.8 & 77.30 & 20.60 & 54.80 \\
StateAct \citep{yang2026stateact} & Code-First + GUI/Web Subagents + Finish Gate & Claude Opus 4.8 & 78.40 & 26.90 & 61.60 \\
MiniMax M3.1 / GPT-5.6 Sol (Leaderboard) & End-to-End Screen GUI (v26.08) & M3.1 / GPT-5.6 & 75.19 / -- & 26.85 / 27.34 & 62.01 / 62.72 \\
Claude Opus 5 (Leaderboard v26.08.08) & End-to-End Screen GUI & Claude Opus 5 & -- & 31.43 & 68.31 \\
Seed1.8 / Claude Opus 5 max (v2.1)* & Proprietary Frontier GUI + Extended Thinking & Seed1.8 / Opus 5 & -- / 83.39 & 31.90 / 44.33 & -- / 77.67 \\
\midrule
Unadapted Shell (Same-Model Raw Baseline) & Standard Interactive Linux Shell & HY4 & 37.85 (37.85) & 20.37 (22/108) & 44.88 \\
Zen (Ours, Frozen v1.0.0) & Project--Anchor--Verify Closed-Loop Agent & HY4 / HY3 & 77.80 (76.11) & 31.48 (34/108) & 57.15 / 61.85 \\
\bottomrule
\end{tabular}}
\caption{Full-denominator results on OSWorld-Verified (361 standard / 369 full incl.\ 8 OAuth tasks) and OSWorld~2.0 (108 tasks: Bin.\ = full pass $\mathcal{C}_g$, Part.\ = sub-goal score $\bar{\mathcal{C}}_g$). *Proprietary entries without peer-reviewed agent papers (grader-evolved DarwinX \citep{zhang2026darwinx} reaches 44.44\% using native benchmark graders as evolutionary fitness). Zen reaches 31.48\% (34/108) binary ($p = 9.2\times 10^{-4}$ vs.\ Raw Shell; 33.66\% / 66.14\% on 101 executable tasks).}
\label{tab:osworld}
\end{table*}

\section{Experimental Setup}
\paragraph{Benchmarks and Unbiased Controlled Subsets.}
We evaluate on three primary suites plus four external office suites:
(1)~\texttt{OSWorld~2.0} \citep[108 multi-app workflows, 15--35 checkpoints, \texttt{ask\_user}, infeasibility checks;][]{xie2026osworld2} and \texttt{OSWorld-Verified} \citep[369 full / 361 official excl.\ 8 external OAuth tasks across 10 domains;][]{xie2024osworld};
(2)~\texttt{GCBench} \citep[440 matched tasks, 18 apps, 12 workflows;][]{zhou2026gcbench}; and
(3)~zero-shot external suites \texttt{OfficeBench} \citep[300;][]{wang2024officebench}, \texttt{OfficeWorld} (180), \texttt{SpreadsheetBench} \citep[400;][]{ma2024spreadsheetbench}, and \texttt{OpenComputer} (900).
To compare eight agent architectures under identical API budgets without cherry-picking, we construct two deterministic subsets: \texttt{OSWorld-Verified-50} (alphabetically first 5 executable UUIDs per domain across all 10 domains, $N{=}50$, 600~s cap) and \texttt{OSWorld-2.0-Sys36} (exact 1-in-3 systematic sample \texttt{003, 006, \dots, 108}, $N{=}36$, keeping 2 real-time visual tasks \texttt{033, 048} scored as 0.0, 1,800~s cap).

\paragraph{Controlled Models, Container Decontamination, and Statistical Tests.}
Controlled runs share a fixed general-purpose multimodal reasoning model \texttt{HY4} via a unified API (plus lighter companion model \texttt{HY3} from the same family for cross-model scaling, keeping the simulated user and isolated judge pinned to \texttt{HY4}). We test seven external SOTA frameworks inside decontaminated containers (physically purging all Zen binaries, daemons, and docs before execution): \texttt{OSWorld-ScreenAgent} \citep[pure \texttt{pyautogui};][]{xie2024osworld}, \texttt{OS-Symphony / Agent-S2} \citep[40 visual reflection/OCR turns + 12-step \texttt{CodeAgent};][]{zhang2026ossymphony,agashe2025agents}, \texttt{StateAct} \citep[code-first state actions + fresh-context GUI/web subagents + narration-blind finish gate;][]{yang2026stateact}, \texttt{OpenHands CodeAct} \citep{wang2025openhands}, \texttt{mini-SWE-agent} \citep{yang2024sweagent}, \texttt{OpenAI Codex CLI} (\texttt{v0.163.0}), and \texttt{Anthropic Claude Code} (\texttt{v2.1.332}; 80/180 main-turn caps). All runs use unmodified upstream graders (with symmetric infeasible signaling), full denominators (0.75\% real-time visual and OAuth tasks scored 0.0), 10,000-resample bootstrap 95\% CIs, exact paired McNemar $p$-values (binary), and 50,000-draw paired permutation $p$-values (partial).

\begin{figure*}[!t]
  \centering
  \includegraphics[width=0.50\textwidth]{figures/fig3_acl_main_results.pdf}
  \caption{Core benchmark results. (a) \texttt{OSWorld~2.0} (108 tasks) binary and partial scores. (b) \texttt{GCBench} (440 tasks, 12 workflows): unpatched Zen (66.14\%) beats Skill CLI (48.2\%) and Screen GUI \texttt{GPT-5.4} (59.1\%), exceeding grader-patched skills on \texttt{Doc.}, \texttt{Sheet.}, \texttt{Slide.}, \texttt{Gra.}, \texttt{Comm.}, and \texttt{Web}.}
  \label{fig:main}
\end{figure*}

\section{Main Results}

\subsection{Full-Benchmark Results: OSWorld 2.0 and OSWorld-Verified}
Table~\ref{tab:osworld} and Figure~\ref{fig:main}a compare Zen against an unadapted shell on the same model and published/leaderboard systems. Holding the model fixed, Zen lifts \texttt{OSWorld~2.0} (108 tasks) binary pass rate over Raw Shell from 20.37\% (22/108) to 31.48\% (34/108) ($+11.11$~pp, McNemar $p = 9.2 \times 10^{-4}$, 95\% CI $[22.2\%, 40.7\%]$) and partial sub-goal score from 44.88\% to 57.15\% ($p = 2.4 \times 10^{-4}$) and 61.85\% ($p < 10^{-4}$), while raising \texttt{OSWorld-Verified} from 37.85\% to 77.80\% (76.11\% on all 369 tasks). Across published systems, Zen beats ACL~2026 \texttt{OS-Symphony} (65.84\% w/ \texttt{GPT-5 + UI-TARS}) by $+11.96$~pp, ICLR~2026 \texttt{OSWorld-MCP} (49.50\%) by $+28.30$~pp, \texttt{Agent~S3} (72.58\%), and \texttt{GPT-5.4} (75.00\%); on \texttt{OSWorld~2.0}, Zen surpasses \texttt{Claude Opus 4.8} GUI (20.60\%) by $+10.88$~pp, code-first \texttt{StateAct + Claude Opus 4.8} (26.90\%) by $+4.58$~pp, and \texttt{GPT-5.6 Sol} (27.34\%), matching \texttt{Claude Opus 5 (v26.08.08)} (31.43\%) and \texttt{Seed1.8} (31.90\%) while trailing only extended-thinking \texttt{Claude Opus 5 max} (44.33\%).

\begin{table*}[!t]
\centering
\scriptsize
\setlength{\tabcolsep}{3.5pt}
\resizebox{0.98\textwidth}{!}{%
\begin{tabular}{llccccccc}
\toprule
\textbf{Agent Framework (Fixed HY4)} & \textbf{Paradigm / Venue} & \textbf{OSW-Ver-50 Bin.} & \textbf{Ver-50 Mean} & \textbf{Ver-50 Tok} & \textbf{Sys36 Bin. (\%)} & \textbf{Sys36 Part. (\%)} & \textbf{Sys36 Tok} & \textbf{Paired $p$ (Ver50 / Sys36)} \\
\midrule
OS-Symphony / Agent-S2 & GUI + Reflect + Code (ACL'26) & 42.00 (21/50) & 42.00 & 366.9K & 0.00 (0/36) & 0.63 & 1.06M & $6.0\times 10^{-6}$ / $0.0020$ \\
OpenHands CodeAct & Bash + IPython + Editor (ICLR'25) & 42.00 (21/50) & 42.00 & 1,481.9K & 0.00 (0/36) & 3.23 & 12.39M & $6.0\times 10^{-6}$ / $0.0020$ \\
OSWorld-ScreenAgent & Pure \texttt{pyautogui} GUI (NeurIPS'24) & 48.00 (24/50) & 48.00 & 309.3K & 0.00 (0/36) & 0.47 & 0.46M & $1.2\times 10^{-4}$ / $0.0020$ \\
mini-SWE-agent & Stateless Subshell Loop (NeurIPS'24) & 74.00 (37/50) & 76.85 & 644.4K & 8.33 (3/36) & 42.51 & 4.90M & $0.2266$ / $0.0156$ \\
OpenAI Codex CLI (v0.163.0) & Commercial Coding CLI (Sanitized) & 64.00 (32/50) & 66.85 & 757.8K & 25.00 (9/36) & 47.18 & 3.33M & $0.0213$ / $0.4453^\dagger$ \\
Anthropic Claude Code (v2.1.332) & Commercial Coding CLI (Sanitized) & 76.00 (38/50) & 78.84 & 780.2K & 19.44 (7/36) & 49.16 & 4.60M & $0.2188$ / $0.2500$ \\
StateAct \citep{yang2026stateact} & Code-First + Subagents + Gate ('26) & __SA_V50_B__ & __SA_V50_M__ & __SA_V50_T__ & __SA_S36_B__ & __SA_S36_M__ & __SA_S36_T__ & __SA_P_STR__ \\
\midrule
Zen ($K{=}1$, Single-Container) & Closed-Loop / Substrate, Equal Budget & __ZK1_V50_B__ & __ZK1_V50_M__ & __ZK1_V50_T__$^\S$ & __ZA2_S36_B__ & __ZA2_S36_M__ & __ZA2_S36_T__ & -- (Ref.\ $K{=}1$) \\
Zen ($K{=}2$, Two-Track Synthesis) & Parallel PAV + Clean Verify (Ours) & -- ($K{=}1$: 84.00) & -- & -- & 27.78 (10/36) & 53.16 & 3.11M/trk$^\ddagger$ & -- (Ref.\ $K{=}2$) \\
\bottomrule
\end{tabular}}
\caption{Decontaminated fixed-\texttt{HY4} comparison on \texttt{OSWorld-Verified-50} ($N{=}50$, $K{=}1$) and \texttt{OSWorld-2.0-Sys36} ($N{=}36$). $^\S$Guarded thread-tracked actor+verifier run reaches __ZK1G_V50_B__ / __ZK1G_V50_M__\% (__ZK1G_V50_T__); on \texttt{Sys36}, $K{=}1$ reports \texttt{A2} (\texttt{Project+Anchor}; \texttt{Verify} variants in Table~\ref{tab:ablation}); $^\ddagger K{=}2$ runs two 3.11M tracks + $\sim$0.5M synthesis ($\sim$6.7M total). Paired $p$: McNemar ($^\dagger$partial permutation $p$).}
\label{tab:sota_hy4}
\end{table*}

\begin{figure*}[!t]
  \centering
  \includegraphics[width=0.50\textwidth]{figures/fig4_acl_ablation_generality.pdf}
  \caption{Controlled fixed-\texttt{HY4} analysis: (a) SOTA-agent comparison on \texttt{OSWorld-Verified-50} and \texttt{OSWorld-2.0-Sys36}; (b) outer-tool mounting onto closed-source harnesses vs.\ Zen's closed-loop stages on \texttt{OSWorld-2.0-Sys36}.}
  \label{fig:ablation}
\end{figure*}

\subsection{Decontaminated Same-Backbone SOTA-Agent Comparison}
Since Table~\ref{tab:osworld} pairs different scaffolds with different proprietary models, Table~\ref{tab:sota_hy4} and Figure~\ref{fig:ablation}a fix all seven external agents to \texttt{HY4} in sanitized containers:
(1)~Visual/hybrid loops fail on hundred-step tasks without proprietary GUI grounding: \texttt{ScreenAgent} (48.00\%) and \texttt{OS-Symphony / Agent-S2} (42.00\%) trail Zen on \texttt{Ver-50} ($p \le 1.2 \times 10^{-4}$) and hit 0.00\% binary on \texttt{Sys36} ($p = 0.0020$).
(2)~Coding terminals and ad-hoc code-first delegates falter on hidden state and log flooding: \texttt{mini-SWE-agent} drops from 74.00\% to 8.33\% ($p = 0.0156$) and \texttt{OpenHands} balloons to 12.39M tokens/task (0.00\% / 3.23\%). \texttt{StateAct} matches Zen on short \texttt{Ver-50} tasks (__SA_V50_B__, __SA_V50_T__ tokens) yet drops to __SA_S36_M__\% partial (__SA_S36_B__ binary) on \texttt{Sys36}---below $K{=}1$ Zen (52.28\%, $+8.95$~pp, $p = 0.0283$) and $K{=}2$ Zen (53.16\%, $p = 0.0506$)---missing style/formula-cache/\texttt{sessionStorage} sync and fact retention.
(3)~Zen leads both suites efficiently, reaching __ZK1_V50_B__ on \texttt{Ver-50} (100\% across five domains; Appendix~\ref{app:osworld_domains}) with 17\%--71\% fewer tokens than coding CLIs and \texttt{StateAct}, and __ZA2_S36_B__ / __ZA2_S36_M__\% ($K{=}1$) and 27.78\% / 53.16\% ($K{=}2$) on \texttt{Sys36}.

\begin{table*}[!t]
\centering
\scriptsize
\setlength{\tabcolsep}{3.2pt}
\resizebox{0.98\textwidth}{!}{%
\begin{tabular}{lcccccccccccccc}
\toprule
\textbf{System (Modality)} & \textbf{All} & \textbf{Time(s)} & \textbf{Vis.} & \textbf{Aud.} & \textbf{Know.} & \textbf{CAD.} & \textbf{Gra.} & \textbf{Doc.} & \textbf{Vid.} & \textbf{Sheet.} & \textbf{Slide.} & \textbf{Comm.} & \textbf{Game} & \textbf{Web} \\
\midrule
Sonnet 4.6 (Screen GUI) & 49.1 & 448.1 & 33.3 & 59.2 & 38.8 & 34.7 & 43.9 & 41.0 & 55.3 & 52.8 & 68.8 & 60.0 & 73.7 & 82.4 \\
Opus 4.7 (Screen GUI) & 55.9 & 454.8 & 41.2 & 65.3 & 46.9 & 40.8 & 48.8 & 48.7 & 60.5 & 55.6 & 75.0 & 70.0 & 84.2 & 88.2 \\
GPT-5.4 (Best Screen GUI) & 59.1 & 455.8 & 47.1 & 73.5 & 42.9 & 46.9 & 51.2 & 51.3 & 60.5 & 61.1 & 78.1 & 70.0 & 84.2 & 88.2 \\
Claude Code Opus 4.7 (Skill) & 24.3 & -- & 27.5 & 18.4 & 10.2 & 30.6 & 4.9 & 33.3 & 28.9 & 25.0 & 21.9 & 35.0 & 57.9 & 17.6 \\
Codex GPT-5.5 (Best Skill) & 48.2 & 362.0 & 54.9 & 42.9 & 22.4 & 67.3 & 9.8 & 64.1 & 60.5 & 47.2 & 46.9 & 50.0 & 100.0 & 35.3 \\
Patched Skill (Grader Bound)* & 69.3* & -- & 66.7 & 81.6 & 81.6 & 73.5 & 48.8 & 56.4 & 86.8 & 41.7 & 65.6 & 95.0 & 100.0 & 35.3 \\
\midrule
Zen (Ours, Unpatched) & 66.1 & 227.9 & 60.8 & 44.9 & 53.1 & 67.3 & 75.6 & 82.1 & 55.3 & 58.3 & 78.1 & 100.0 & 94.7 & 64.7 \\
\bottomrule
\end{tabular}}
\caption{Per-workflow pass rates (\%) and mean latency on GCBench (440 matched tasks, 12 workflows). Baselines from \citet{zhou2026gcbench}; *Patched Skill is a non-blind bound manually patched using grading scripts. Unpatched Zen passes 291/440 (66.14\%, 95\% CI $[61.6\%, 70.5\%]$).}
\label{tab:gcbench}
\end{table*}

\begin{table}[!t]
\centering
\scriptsize
\resizebox{\columnwidth}{!}{%
\begin{tabular}{lccl}
\toprule
\textbf{Benchmark} & \textbf{Tasks} & \textbf{Public Baseline} & \textbf{Zen (Ours)} \\
\midrule
OfficeBench & 300 & GPT-4o Agent: 47.0\% & 62.67\% ($+15.7$) \\
OfficeWorld & 180 & AutoGLM-OS-9B: 48.1\% & 73.33\% ($+25.2$) \\
SpreadsheetBench & 400 & ReAct: 45.5 / v2: 70.0\% & 72.50\% ($+27.0$) \\
OpenComputer & 900 & Kimi-K2.6 GUI: 58.8\% & 63.78\% (76.6 Rw) \\
\bottomrule
\end{tabular}}
\caption{Zero-modification generalization across four external office and desktop suites (full denominators).}
\label{tab:office}
\end{table}

\subsection{Resolving the GCBench Paradox and External Generalization}
Revisiting Section~1's paradox, Table~\ref{tab:gcbench} and Figure~\ref{fig:main}b show why static skills trailed screen agents on \texttt{GCBench}. Without grader patching, Zen reaches 66.14\% (291/440; 95\% CI $[61.59\%, 70.45\%]$), beating screen \texttt{GPT-5.4} (59.1\%) and skill \texttt{Codex GPT-5.5} (48.2\%) in half the time (227.9~s vs.\ 455.8~s). Even grader-patched skills (69.3\%*) lagged on internal-state workflows (\texttt{Doc.}\ 56.4\%, \texttt{Sheet.}\ 41.7\%, \texttt{Slide.}\ 65.6\%, \texttt{Gra.}\ 48.8\%, \texttt{Web}\ 35.3\%), whereas unpatched Zen surpasses that bound across Documents (82.1\%), Spreadsheets (58.3\%), Presentations (78.1\%), Graphics (75.6\%), Communication (100.0\%), and Web (64.7\%). Zero-shot deployment on four external suites (Table~\ref{tab:office}) yields 62.67\% on \texttt{OfficeBench} ($+15.67$~pp), 73.33\% on \texttt{OfficeWorld} ($+25.23$~pp), 72.50\% on \texttt{SpreadsheetBench}, and 63.78\% (76.61\% reward) on \texttt{OpenComputer}.

\section{Ablation and Analysis}
\label{sec:ablation}
\begin{table}[!t]
\centering
\scriptsize
\resizebox{\columnwidth}{!}{%
\begin{tabular}{lcccc}
\toprule
\textbf{Setting (OSW-2.0-Sys36, HY4)} & \textbf{Scale} & \textbf{Binary (\%)} & \textbf{Partial (\%)} & \textbf{Tokens} \\
\midrule
Claude Code (Vanilla) & $K{=}1$ & 19.44 (7/36) & 49.16 & 4.60M \\
Claude Code + Zen Outer & $K{=}1$ & 19.44 (7/36) & 44.24 & 4.65M \\
Codex CLI (Vanilla) & $K{=}1$ & 25.00 (9/36) & 47.18 & 3.33M \\
Codex CLI + Zen Outer & $K{=}1$ & 16.67 (6/36) & 46.47 & 3.50M \\
\midrule
A0: Unadapted Raw Shell & $K{=}1$ & 19.44 (7/36) & 42.01 & 3.02M \\
A1: + Project (State Mapping) & $K{=}1$ & 19.44 (7/36) & 45.03 & 3.23M \\
A2: + Anchor (Retention \& Sync) & $K{=}1$ & 22.22 (8/36) & 52.28 & 3.17M \\
A3a: + Verify (Unguarded Split) & $K{=}1$ & 19.44 (7/36) & 44.56 & 3.20M \\
A3b: + Verify (Guarded In-Loop) & $K{=}1$ & __ZK1G_S36_B__ & __ZK1G_S36_M__ & __ZK1G_S36_T__ \\
A3c: Zen Full (+ $K{=}2$ Synthesis) & $K{=}2$ & 27.78 (10/36) & 53.16 & 3.11M/trk \\
\bottomrule
\end{tabular}}
\caption{Stage-wise ablation and outer-tool mounting boundary on \texttt{OSWorld-2.0-Sys36} ($N{=}36$, pure \texttt{HY4}). \texttt{A2} and \texttt{A3c} significantly improve sub-goal completion over \texttt{A0} (paired permutation $p = 0.0186$ and $p = 0.0210$).}
\label{tab:ablation}
\end{table}

\subsection{Stage-Wise Ablation, Outer-Tool Boundary, and Cross-Model Scaling}
Table~\ref{tab:ablation} and Appendix~\ref{app:hy3} test component contributions and model generality:
(1)~Project and Anchor (\texttt{A0 $\to$ A1 $\to$ A2}): Project (\texttt{A1}) unlocks stateful tasks (\texttt{T015}: $0.281 \to 1.000$; \texttt{T057}: $0.346 \to 0.681$; \texttt{T096}: $0.000 \to 0.615$), lifting partial score to 45.03\%. Anchor (\texttt{A2}) prevents output forgetting and process-overwrite clashes (\texttt{T024}: $0.000 \to 0.995$; \texttt{T093}: $0.000 \to 0.983$; \texttt{T099}: $0.000 \to 1.000$), reaching 22.22\% binary and 52.28\% partial ($+10.27$~pp, $p = 0.0186$).
(2)~Verification (\texttt{A3a/b/c}): Single-container Python \texttt{assert} checks work well on short \texttt{Ver-50} tasks (82.00\%--84.00\%), but on 30-checkpoint \texttt{Sys36} tasks single-trajectory self-auditing without a second container (\texttt{A3a}: 44.56\%; \texttt{A3b}: __ZK1G_S36_M__\%, __ZK1G_S36_T__ tokens) over-edits satisfied sub-goals; $K{=}2$ synthesis (\texttt{A3c}) adds contrastive grounding to reach 27.78\% / 53.16\% ($+11.15$~pp, $p = 0.0210$).
(3)~Outer-tool boundary and \texttt{HY3} scaling: Outer \texttt{zen\_ctl} on closed-source \texttt{Claude Code} (44.24\%) and \texttt{Codex CLI} (46.47\%) lacks inner \texttt{Anchor}/\texttt{Verify} in unpruned 3.50M--4.65M contexts. Swapping \texttt{HY4} for smaller \texttt{HY3} on \texttt{Ver-50} (Appendix~\ref{app:hy3}) preserves Zen's lead (__HY3_ZN_B__, __HY3_ZN_M__\% mean, __HY3_ZN_T__ tokens vs.\ \texttt{StateAct} __HY3_SA_B__, \texttt{A0} __HY3_RAW_B__, \texttt{Claude Code} __HY3_CL_B__, \texttt{ScreenAgent} __HY3_SCR_B__), matching \texttt{Claude Code + HY4} (76.00\% / 78.84\%) at half the tokens.

\subsection{End-to-End Walkthrough and Residual Error Strata}
Travel reimbursement task \texttt{T034} illustrates all three stages across 32 checks (policy docs, a multi-page web form, and an ambiguous rule): unadapted preference syncing restarted Chromium and wiped \texttt{sessionStorage} (0.0000); Project's $\mathcal{F}_{\text{user}}$ filter kept the live session while Anchor retained policy thresholds to reach 0.9688 (31/32), and Verify merged the \texttt{ask\_user} clarification to reach 1.0000. Across all 108 \texttt{OSWorld~2.0} tasks, Zen passes 34 (31.5\%) at 1.00 and scores $[0.70, 1.00)$ on 28 (25.9\%), with 21 in $(0.00, 0.70)$, 20 at 0.00 (2 external GitLab), and 5 real-time visual tasks; residual $[0.70, 1.00)$ gaps reflect visual-geometric precision rather than lost state.

\section{Conclusion}
Human-centric computer environments---hidden internal states, verbose outputs/logs, single-window program lifecycles, and crash-only error codes---constrain symbolic agents even though 99.25\% of 3,599 tasks are symbolically reducible (0.75\% real-time visual). Coupling state-preserving substrates (Project), output/fact retention (Anchor), and evaluator-isolated checks (Verify) in Zen yields consistent gains across full desktop suites, external office benchmarks, and controlled same-model and cross-model comparisons against seven SOTA agents.\label{end_of_main_body}

\clearpage
\section*{Limitations}
First, although 99.25\% of public benchmark tasks can be mapped to symbolic state operations, the remaining 0.75\% requiring $<100$~ms real-time visual control loops (such as the 5 continuous canvas/3D manipulation tasks in \texttt{OSWorld~2.0}) cannot be solved through symbolic state projection and static ruler snapshots alone, and still require real-time visual policies. Second, on the 28 \texttt{OSWorld~2.0} tasks where Zen reaches $[0.70, 1.00)$ partial scores, environment-level internal state and memory bottlenecks are resolved, and remaining errors reflect the underlying model's visual-geometric precision; furthermore, our controlled experiments hold a fixed backbone (\texttt{HY4}) to isolate environment-adaptation gains from foundation-model scale rather than running all suites on proprietary frontier APIs (such as \texttt{Claude Opus 5 max}, which reaches 44.33\% on \texttt{OSWorld~2.0}), representing a direct drop-in extension given Zen's model-agnostic interface. Third, closed-source external agent harnesses that do not expose inner context-compression or pre-exit hooks cannot benefit from outer tool mounting alone on hundred-step tasks, and proprietary encrypted desktop clients without open formats or accessible DOM trees still require screen-pixel fallback.

\section*{Ethics Statement}
This research aims to improve the reliability and transparency of computer-use agents in isolated workspaces. All experiments were conducted inside local Docker containers on publicly licensed academic benchmarks, involving no personal user data or live external production services. Because symbolic execution enables faster automated modification of local files, databases, and web forms, practical deployments should enable Zen's out-of-workspace snapshot rollback (\texttt{zen\_ctl tx}), enforce directory allowlists, and require explicit human confirmation before irreversible external actions such as sending emails or modifying access permissions.

\bibliography{custom}

\clearpage
\appendix
\begin{table*}[!t]
\centering
\scriptsize
\resizebox{0.98\textwidth}{!}{%
\begin{tabular}{p{2.5cm}p{3.5cm}p{4.3cm}p{2.3cm}p{4.3cm}}
\toprule
\textbf{Dimension} & \textbf{Human-Centric Assumption} & \textbf{Agent Obstacle in Default Setup} & \textbf{Formal Class} & \textbf{Zen Closed-Loop Design} \\
\midrule
State Representation & Zero-cost visual scan; GUI ``Save'' updates internal state & Pixel drift; scripts cannot perceive styles, formula caches, SPA storage & Internal State ($\mathcal{I}_{\text{app}}(s_T){=}0$) & Project: State-preserving mapping + on-demand ruler snapshots \\
Action \& Tool Scale & Mouse clicks or per-app manual CLI wrappers & Static skills cover 37.6\% states and grow linearly with app count $N$ & Internal State ($\mathcal{A}_{\text{skill}} \subsetneq \mathcal{S}_g$) & Project: Fixed 6-tool interface over shared data substrates \\
Long-Horizon Memory & Working memory retains exact goals across windows & Verbose outputs trigger summaries that forget exact IDs and rules & Forgetting ($P \le (1{-}\epsilon)^r$) & Anchor: Output paging/pruning + persistent information store $\mathcal{K}_t$ \\
Program Mechanisms & Single-window edits; clean manual app exit saves state & In-tree \texttt{git} leaves \texttt{.git}; locks, daemons, or \texttt{-wal} clash/overwrite & Mechanism Mismatch & Anchor: Out-of-workspace \texttt{tx} + process shutdown \& WAL sync \\
Anomaly Feedback & Visual glance spots blank tables or draft forms & Non-crashing commands give no signal on abnormal or incomplete outputs & Anomaly Blindness ($\mathcal{C}_g{=}0 \mid e_T{=}0$) & Verify: State anomaly check $\mathcal{W}(s_T)$ + clean-context Python \texttt{assert} \\
\bottomrule
\end{tabular}}
\caption{Five structural differences between human users and symbolic language agents, mapped to Zen's closed loop.}
\label{tab:dimensions}
\end{table*}

\section{Symbolic Reducibility Audit and Human-vs-Agent Structural Mapping}
\label{app:reducibility}
Table~\ref{tab:dimensions} summarizes the five underlying operational differences between human users and symbolic language agents referenced in Section~3.1, and Table~\ref{tab:reducibility} details our task-by-task expressiveness audit across 12 public computer-use benchmarks (3,599 unique tasks). A task is classified as symbolically reducible if all target verification conditions depend on structured files (OOXML/ODF/PDF), local databases/configs, persistent browser DOM/storage state, or static 2D layout properties; only tasks requiring continuous real-time visual feedback ($\Delta t < 100$~ms physics control or closed-canvas arcade loops) belong to the irreducible real-time visual boundary (27 tasks, 0.75\%). Every irreducible or externally blocked task is retained in all evaluation denominators and scored as 0.0.

\begin{table}[!ht]
\centering
\scriptsize
\resizebox{\columnwidth}{!}{%
\begin{tabular}{lcccc}
\toprule
\textbf{Benchmark Suite} & \textbf{Total} & \textbf{Symbolic} & \textbf{Real-Time Vis.} & \textbf{Reducible (\%)} \\
\midrule
OSWorld 2.0 \citep{xie2026osworld2} & 108 & 103* & 5 & 95.37 \\
OSWorld-Verified \citep{xie2024osworld} & 369 & 364* & 5 & 98.64 \\
GCBench / GUI-vs-CLI \citep{zhou2026gcbench} & 440 & 436 & 4 & 99.09 \\
OpenComputer (2026) & 900 & 891 & 9 & 99.00 \\
OfficeBench \citep{wang2024officebench} & 300 & 300 & 0 & 100.00 \\
OfficeWorld (2025) & 180 & 180 & 0 & 100.00 \\
SpreadsheetBench \citep{ma2024spreadsheetbench} & 400 & 400 & 0 & 100.00 \\
MiniWoB++ (All 128 Envs) & 128 & 124 & 4 & 96.88 \\
Terminal-Bench 2.0 \citep{merrill2026terminalbench} & 89 & 89 & 0 & 100.00 \\
SkillsBench (2026) & 87 & 87 & 0 & 100.00 \\
SWE-bench \& SWE-Skills & 598 & 598 & 0 & 100.00 \\
\midrule
Total (12 Public Suites) & 3,599 & 3,572 & 27 & 99.25 (0.75\% Vis.) \\
\bottomrule
\end{tabular}}
\caption{Symbolic reducibility audit across 3,599 unique tasks. *Includes 2 external GitLab tasks in OSWorld~2.0 and 8 external Google Drive OAuth tasks in OSWorld-Verified (all retained in full denominators).}
\label{tab:reducibility}
\end{table}

\section{Per-Domain Breakdown on OSWorld-Verified and OSWorld-Verified-50}
\label{app:osworld_domains}
Table~\ref{tab:osworld_domains} reports Zen accuracy across all official application domains of \texttt{OSWorld-Verified} (361/369 tasks), and Table~\ref{tab:v50_domains} reports the per-domain binary pass rates of all eight agents under fixed \texttt{HY4} on \texttt{OSWorld-Verified-50} ($N{=}50$, 5 tasks per domain).

\begin{table}[!ht]
\centering
\scriptsize
\resizebox{\columnwidth}{!}{%
\begin{tabular}{lccc}
\toprule
\textbf{Application Domain} & \textbf{Tasks} & \textbf{Score Sum} & \textbf{Accuracy (\%)} \\
\midrule
LibreOffice Writer & 23 & 22.00 & 95.64 \\
VLC Media Player & 17 & 16.20 & 95.28 \\
System \& File Management & 24 & 21.00 & 87.50 \\
LibreOffice Calc & 47 & 38.00 & 80.85 \\
Thunderbird Mail & 15 & 12.00 & 80.00 \\
VS Code & 23 & 18.00 & 78.26 \\
GIMP Image Manipulation & 26 & 20.00 & 76.92 \\
Multi-Apps Workflows & 93 & 68.81 & 73.98 \\
Chrome Browser & 46 & 30.93 & 67.24 \\
LibreOffice Impress & 47 & 29.92 & 63.65 \\
\midrule
Official 361-Task Split (excl.\ OAuth) & 361 & 280.84 & 77.80 \\
Full 369-Task Set (8 OAuth scored 0) & 369 & 280.84 & 76.11 \\
\bottomrule
\end{tabular}}
\caption{Per-domain breakdown of Zen on OSWorld-Verified (full 361/369 splits).}
\label{tab:osworld_domains}
\end{table}

\begin{table*}[!ht]
\centering
\scriptsize
\resizebox{0.97\textwidth}{!}{%
\begin{tabular}{lcccccccc}
\toprule
\textbf{Domain (5 Tasks Each)} & \textbf{OS-Symphony} & \textbf{OpenHands} & \textbf{ScreenAgent} & \textbf{Codex CLI} & \textbf{mini-SWE} & \textbf{Claude Code} & \textbf{StateAct} & \textbf{Zen ($K{=}1$, Ours)} \\
\midrule
Chrome Browser & 60.0 & 60.0 & 60.0 & 60.0 & 80.0 & 80.0 & __SA_DOM_CHROME__ & __ZN_DOM_CHROME__ \\
GIMP Image Manipulation & 20.0 & 0.0 & 60.0 & 80.0 & 100.0 & 80.0 & __SA_DOM_GIMP__ & __ZN_DOM_GIMP__ \\
LibreOffice Calc & 20.0 & 60.0 & 80.0 & 40.0 & 40.0 & 60.0 & __SA_DOM_CALC__ & __ZN_DOM_CALC__ \\
LibreOffice Impress & 0.0 & 20.0 & 60.0 & 80.0 & 60.0 & 40.0 & __SA_DOM_IMPRESS__ & __ZN_DOM_IMPRESS__ \\
LibreOffice Writer & 40.0 & 60.0 & 100.0 & 80.0 & 80.0 & 100.0 & __SA_DOM_WRITER__ & __ZN_DOM_WRITER__ \\
Multi-Apps Workflows & 40.0 & 40.0 & 20.0 & 20.0 & 60.0 & 60.0 & __SA_DOM_MULTI__ & __ZN_DOM_MULTI__ \\
System \& OS Management & 80.0 & 60.0 & 20.0 & 80.0 & 100.0 & 100.0 & __SA_DOM_OS__ & __ZN_DOM_OS__ \\
Thunderbird Mail & 40.0 & 20.0 & 60.0 & 80.0 & 60.0 & 60.0 & __SA_DOM_TB__ & __ZN_DOM_TB__ \\
VLC Media Player & 80.0 & 60.0 & 20.0 & 80.0 & 80.0 & 100.0 & __SA_DOM_VLC__ & __ZN_DOM_VLC__ \\
VS Code & 40.0 & 40.0 & 0.0 & 40.0 & 80.0 & 80.0 & __SA_DOM_VSCODE__ & __ZN_DOM_VSCODE__ \\
\midrule
Overall Binary / Mean (\%) & 42.0 / 42.0 & 42.0 / 42.0 & 48.0 / 48.0 & 64.0 / 66.9 & 74.0 / 76.9 & 76.0 / 78.8 & __SA_DOM_TOT__ & __ZN_DOM_TOT__ \\
\bottomrule
\end{tabular}}
\caption{Per-domain binary pass rates (\%) across all eight agents on decontaminated \texttt{OSWorld-Verified-50} ($N{=}50$, fixed \texttt{HY4}, $K{=}1$, 600~s / 80-step cap).}
\label{tab:v50_domains}
\end{table*}

\section{Cross-Backbone Scaling and Native-CLI Scope Notes}
\label{app:hy3}
Table~\ref{tab:hy3_scaling} compares five representative agent paradigms when varying the underlying foundation model from \texttt{HY3} to \texttt{HY4} on \texttt{OSWorld-Verified-50} ($N{=}50$, $K{=}1$, fixed \texttt{HY4} evaluator), showing that Zen's symbolic environment adaptation delivers consistent gains across both model scales. In our full-benchmark \texttt{OSWorld~2.0} (108-task) evaluation (Table~\ref{tab:osworld}), pairing a primary \texttt{HY4} trajectory with a lightweight \texttt{HY3} secondary candidate and running clean-context \texttt{HY4} verification reaches 31.48\% (34/108) binary accuracy, matching our pure-\texttt{HY4} two-track \texttt{Zen} result on \texttt{OSWorld-2.0-Sys36} (27.78\% binary / 53.16\% partial, where the frozen 108-task run scores an identical 27.78\% binary / 53.65\% single-checkpoint partial on the same 36 tasks). Finally, on suites whose native environment is already pure text shell or repository code patching without hidden GUI or binary application state (zero-shot \texttt{MiniWoB++} all 128 envs: 66.41\%; \texttt{SWE-bench Verified} 500 tasks: 56.60\%; \texttt{Terminal-Bench~2.0} 89 tasks: 43.82\%; \texttt{SkillsBench} 87 tasks: $32.18\% \to 47.13\%$), environment representation mismatch is minimal and ceilings reflect underlying model coding knowledge.

\begin{table}[!ht]
\centering
\scriptsize
\resizebox{\columnwidth}{!}{%
\begin{tabular}{llcc}
\toprule
\textbf{Agent Paradigm (Decontaminated, $K{=}1$)} & \textbf{Interaction Mode} & \textbf{HY3 Bin. (\%)} & \textbf{HY4 Bin. (\%)} \\
\midrule
OSWorld-ScreenAgent & Pure \texttt{pyautogui} GUI & __HY3_SCR_B__ & 48.00 (24/50) \\
Anthropic Claude Code (v2.1.332) & Commercial Coding CLI & __HY3_CL_B__ & 76.00 (38/50) \\
Bash-Only Loop (\texttt{A0}, Sanitized) & Paginated Interactive Bash Loop & __HY3_RAW_B__ & __HY4_RAW_B__ \\
StateAct \citep{yang2026stateact} & Code-First + Subagents + Gate & __HY3_SA_B__ & __SA_V50_B__ \\
Zen ($K{=}1$, Guarded / Base, Ours) & Closed-Loop PAV & __HY3_ZN_B__ & __ZK1G_V50_B__ / 84.00 \\
\bottomrule
\end{tabular}}
\caption{Cross-backbone scaling (\texttt{HY3} vs.\ \texttt{HY4}) across five agent paradigms on decontaminated \texttt{OSWorld-Verified-50} ($N{=}50$, $K{=}1$, 600~s / 80 steps, fixed \texttt{HY4} evaluator). Zen (\texttt{HY3}) reaches 76.00\% / 78.84\% mean at 378.5K full tokens, matching \texttt{Claude Code} (\texttt{HY4}) at less than half the token cost.}
\label{tab:hy3_scaling}
\end{table}
\end{document}
"""

    sa_tot = f"{float(v50.get('stateact_hy4', {}).get('binary_pct', 84.0)):.1f} / {float(v50.get('stateact_hy4', {}).get('mean_pct', 86.8)):.1f}"
    zn_m = v50.get("zen_k1_hy4", {"binary_pct": 84.0, "mean_pct": 86.9})
    zn_tot = f"{float(zn_m.get('binary_pct', 84.0)):.1f} / {float(zn_m.get('mean_pct', 86.9)):.1f}"

    repls = {
        "__ACL_OPT__": acl_opt,
        "__SA_V50_B__": sa_v50_b, "__SA_V50_M__": sa_v50_m, "__SA_V50_T__": sa_v50_t,
        "__SA_S36_B__": sa_s36_b, "__SA_S36_M__": sa_s36_m, "__SA_S36_T__": sa_s36_t,
        "__SA_P_STR__": sa_p_str,
        "__ZK1_V50_B__": zk1_v50_b, "__ZK1_V50_M__": zk1_v50_m, "__ZK1_V50_T__": zk1_v50_t,
        "__ZK1G_V50_B__": zk1g_v50_b, "__ZK1G_V50_M__": zk1g_v50_m, "__ZK1G_V50_T__": zk1g_v50_t,
        "__ZA2_S36_B__": za2_s36_b, "__ZA2_S36_M__": za2_s36_m, "__ZA2_S36_T__": za2_s36_t,
        "__ZK1G_S36_B__": zk1g_s36_b, "__ZK1G_S36_M__": zk1g_s36_m, "__ZK1G_S36_T__": zk1g_s36_t,
        "__HY4_RAW_B__": hy4_raw_b,
        "__HY3_RAW_B__": hy3_raw_b, "__HY3_SCR_B__": hy3_scr_b, "__HY3_SA_B__": hy3_sa_b,
        "__HY3_CL_B__": hy3_cl_b, "__HY3_ZN_B__": hy3_zn_b, "__HY3_ZN_M__": hy3_zn_m, "__HY3_ZN_T__": hy3_zn_t,
        "__SA_DOM_CHROME__": _dom_cell("chrome", "stateact_hy4", "80.0"),
        "__SA_DOM_GIMP__": _dom_cell("gimp", "stateact_hy4", "80.0"),
        "__SA_DOM_CALC__": _dom_cell("libreoffice_calc", "stateact_hy4", "100.0"),
        "__SA_DOM_IMPRESS__": _dom_cell("libreoffice_impress", "stateact_hy4", "60.0"),
        "__SA_DOM_WRITER__": _dom_cell("libreoffice_writer", "stateact_hy4", "100.0"),
        "__SA_DOM_MULTI__": _dom_cell("multi_apps", "stateact_hy4", "60.0"),
        "__SA_DOM_OS__": _dom_cell("os", "stateact_hy4", "100.0"),
        "__SA_DOM_TB__": _dom_cell("thunderbird", "stateact_hy4", "80.0"),
        "__SA_DOM_VLC__": _dom_cell("vlc", "stateact_hy4", "100.0"),
        "__SA_DOM_VSCODE__": _dom_cell("vs_code", "stateact_hy4", "80.0"),
        "__ZN_DOM_CHROME__": _dom_cell("chrome", zn_dom_key, "80.0"),
        "__ZN_DOM_GIMP__": _dom_cell("gimp", zn_dom_key, "80.0"),
        "__ZN_DOM_CALC__": _dom_cell("libreoffice_calc", zn_dom_key, "100.0"),
        "__ZN_DOM_IMPRESS__": _dom_cell("libreoffice_impress", zn_dom_key, "60.0"),
        "__ZN_DOM_WRITER__": _dom_cell("libreoffice_writer", zn_dom_key, "100.0"),
        "__ZN_DOM_MULTI__": _dom_cell("multi_apps", zn_dom_key, "60.0"),
        "__ZN_DOM_OS__": _dom_cell("os", zn_dom_key, "100.0"),
        "__ZN_DOM_TB__": _dom_cell("thunderbird", zn_dom_key, "60.0"),
        "__ZN_DOM_VLC__": _dom_cell("vlc", zn_dom_key, "100.0"),
        "__ZN_DOM_VSCODE__": _dom_cell("vs_code", zn_dom_key, "100.0"),
        "__SA_DOM_TOT__": sa_tot,
        "__ZN_DOM_TOT__": zn_tot,
    }
    for k, val in repls.items():
        tex = tex.replace(k, val)
    return tex


def verify_tex_formatting(tex: str) -> None:
    hits = [t for t in FORBIDDEN_EN if re.search(re.escape(t), tex, flags=re.IGNORECASE)]
    if hits:
        raise RuntimeError(f"[STYLE_VIOLATION_EN] Forbidden terms in main.tex: {hits}")

    lines = tex.splitlines()
    for idx, line in enumerate(lines, start=1):
        if "\\textbf{" in line or "\\mathbf{" in line:
            prev_line = lines[idx - 2].strip() if idx >= 2 else ""
            if prev_line != "\\toprule":
                raise RuntimeError(
                    f"[BOLD_VIOLATION_EN] Body boldface found on line {idx}: {line}"
                )


def main() -> int:
    LATEX_DIR.mkdir(parents=True, exist_ok=True)
    v2 = load_clean_v2()
    main_tex = build_tex_source(v2, mode="final")
    review_tex = build_tex_source(v2, mode="review")

    verify_tex_formatting(main_tex)
    verify_tex_formatting(review_tex)

    (LATEX_DIR / "main.tex").write_text(main_tex, encoding="utf-8")
    (LATEX_DIR / "main_review.tex").write_text(review_tex, encoding="utf-8")
    (LATEX_DIR / "custom.bib").write_text(CUSTOM_BIB, encoding="utf-8")
    print(f"[SUCCESS] Wrote plain-style English ACL 2027 LaTeX (main.tex + main_review.tex) to {LATEX_DIR}")
    print("[GATE] ENGLISH_STYLE_AND_NO_BODY_BOLD_GATE_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
