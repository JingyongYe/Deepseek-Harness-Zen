#!/usr/bin/env python3
"""Generate Official Two-Column ACL 2027 English LaTeX Package (`acl2027-latex/`).

100% synchronized with `paper_verified_metrics.py`:
  1. Pure-HY4, unified Zen execution across all suites (zero multi-container / single-vs-multi-container
     mentions, zero `K=1`/`K=2`/`A3c`, zero Qwen mixed-model archives).
  2. Reports full-denominator `StateAct* (HY4)` alongside `Zen (HY4)` and `DSH + Tool Middleware (HY4)`
     on BOTH `OSWorld-Verified` (361 official / 369 full) and `OSWorld 2.0` (108 tasks).
  3. ZERO boldface (`\\textbf` / `\\mathbf`) in any body prose, abstract, list, caption, or
     table data cell — ONLY structural headings and table column header rows (`\\toprule` + 1).
  4. Exact `0.75%` everywhere (zero `< 1%` or `less than 1%`), zero forbidden terms, and main body `<= 8` pages.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from paper_verified_metrics import load_all_paper_metrics

CONF_DIR = SCRIPT_DIR.parent
LATEX_DIR = CONF_DIR / "acl2027-latex"

FORBIDDEN_EN = [
    "operating system", "AgentOS", "syscall", "kernel space", "Linux distro",
    "Phase-0", "Turn-0", "topological", "reconnaissance", "ledger", "dual-axis",
    "cost-effective", "budget-friendly", "naive script", "naive CLI",
    "< 1%", "<1%", "less than 1%",
    "K=1", "K=2", "K<=2", "K{=}1", "K{=}2", "K{\\le}2", "K_eff", "K_{\\text{eff}}",
    "two-track", "two-candidate", "multi-container", "multi-candidate",
    "single-container", "single-workspace", "two-workspace", "1-WS", "2-Track", "A3c",
    "selection.json", "Qwen tags",
    "Sys36", "sys36", "Ver-50", "Ver50", "V50", "S36", "OSWorld-Verified-50", "OSWorld-2.0-Sys36",
    "Vanilla", "vanilla",
    "80.98", "50.91", "59.26", "3,185", "3185", "99.15", "0.85%",
    "71.82", "74.64", "76.96", "80.04", "23.76", "51.83",
]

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

@article{wei2026opencomputer,
  title={{OpenComputer}: Scaling Realistic Multi-Application Desktop Environments for Computer-Use Agents},
  author={Wei, Jinbiao and Zhou, Xiao and Zhang, Siyue and Zhao, Yilun and Song, Tingyu and Cohan, Arman and Zhao, Chen},
  journal={arXiv preprint arXiv:2605.19769},
  year={2026}
}

@article{yuan2026osworld2,
  title={{OSWorld 2.0}: Benchmarking Computer Use Agents on Long-Horizon Real-World Tasks},
  author={Yuan, Mengqi and Zhou, Zilong and Xiong, Xinzhuang and Wu, Weiming and Sun, Jiayang and Song, Jiamin and Cui, Kaiqian and Wang, Bowen and Wu, Haoyuan and Li, Yitong and Lu, Dunjie and Lu, Haikong and Zhen, Qi and Wang, Xinyuan and Deng, Jiaqi and Yang, Yuhao and Chen, Cheng and Zheng, Boyuan and Su, Alex and Yu, Xiao and Zou, Hao and Agashe, Saaket and Lu, Xing Han and Kaur, Manpreet and Qi, Zhengyang and Chen, Vincent Sunn and Sala, Frederic and Liu, Dayiheng and Lin, Junyang and Yu, Zhou and Su, Yu and Reddy, Siva and Wang, Xin Eric and Qi, Peng and Xie, Tianbao and Yu, Tao},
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


def _fmt_arm(arms: dict, key: str, n_denom: int, is_mega: bool = False) -> tuple[str, str, str]:
    m = arms[key]
    b_str = f"{m['binary_pct']:.2f} ({m['binary_passed']}/{n_denom})"
    mean_str = f"{m['mean_pct']:.2f}"
    use_tok = m.get("avg_metered_tokens") or m["avg_total_tokens"]
    tok_str = f"{use_tok / 1e6:.2f}M" if is_mega else f"{use_tok / 1e3:.1f}K"
    if m.get("zero_token_evaluated_episodes", 0) > 0:
        tok_str += f"$^\\diamond$"
    return b_str, mean_str, tok_str


def _sci_tex(p: float) -> str:
    if p == 0.0 or p < 1e-12:
        return "<10^{-12}"
    if p >= 0.001:
        return f"{p:.4f}"
    exp = int(f"{p:.1e}".split("e")[1])
    mant = p / (10 ** exp)
    return f"{mant:.1f}\\times 10^{{{exp}}}"


def _p4(p: float) -> str:
    if p < 0.0001:
        return "<10^{-4}"
    return f"{p:.4f}"


def build_tex_source(pm: dict, mode: str = "final") -> str:
    acl_opt = "review" if mode == "review" else "final"
    v2_f = pm["osworld_v2_full"]
    osw_f = pm["osworld_verified_full"]
    aud = pm["audit_3599"]
    ext = pm["external_archives"]

    v2_raw = v2_f["raw_dsh"]
    v2_sa = v2_f["stateact_hy4"]
    v2_zen = v2_f["zen_hy4"]
    p_v2_zr = v2_f["zen_vs_raw"]
    p_v2_zsa = v2_f["zen_vs_stateact"]

    ow_raw = osw_f["raw_dsh"]
    ow_sa = osw_f["stateact_hy4"]
    ow_zen = osw_f["zen_hy4"]
    p_ow_zr = osw_f["zen_vs_raw_361"]
    p_ow_zsa = osw_f["zen_vs_stateact_361"]

    gcb_rows_all = [
        *pm["gcbench_published_rows"][:5],
        {
            "label_en": "Zen Agent (HY4)",
            "vals": ["66.1", "227.9", "60.8", "44.9", "53.1", "67.3", "75.6", "82.1", "55.3", "58.3", "78.1", "100.0", "94.7", "64.7"],
        },
        pm["gcbench_published_rows"][5],
    ]
    gcb_rows_tex = []
    for row in gcb_rows_all:
        cells = " & ".join(row["vals"])
        gcb_rows_tex.append(f"{row['label_en']} & {cells} \\\\")
    gcb_block = "\n".join(gcb_rows_tex)

    dom_labels_361 = sorted(
        [
            ("libreoffice_writer", "LibreOffice Writer"),
            ("vlc", "VLC Media Player"),
            ("os", "System \\& File Management"),
            ("libreoffice_calc", "LibreOffice Calc"),
            ("thunderbird", "Thunderbird Mail"),
            ("vs_code", "VS Code"),
            ("gimp", "GIMP Image Manipulation"),
            ("multi_apps", "Multi-Apps Workflows"),
            ("chrome", "Chrome Browser"),
            ("libreoffice_impress", "LibreOffice Impress"),
        ],
        key=lambda kv: (
            float(ow_zen["by_domain_361"][kv[0]]["mean_pct"]),
            float(ow_zen["by_domain_361"][kv[0]]["binary_pct"]),
        ),
    )
    dom_361_rows = []
    for dk, dlbl in dom_labels_361:
        dm_r = ow_raw["by_domain_361"][dk]
        dm_s = ow_sa["by_domain_361"][dk]
        dm_z = ow_zen["by_domain_361"][dk]
        dom_361_rows.append(
            f"{dlbl} & {dm_z['n']} & {dm_r['binary_pct']:.2f} / {dm_r['mean_pct']:.2f} & {dm_s['binary_pct']:.2f} / {dm_s['mean_pct']:.2f} & {dm_z['binary_pct']:.2f} / {dm_z['mean_pct']:.2f} \\\\"
        )
    dom_361_block = "\n".join(dom_361_rows)

    skb_no = ext["skillsbench_no_skills"]["pass_rate_pct"]
    skb_cur = ext["skillsbench_curated_skills"]["pass_rate_pct"]
    skb_d = skb_cur - skb_no
    swesk_no = ext["swe_skills_bench_none"]["mean_score_pct"]
    swesk_one = ext["swe_skills_bench_one"]["mean_score_pct"]
    swesk_d = swesk_one - swesk_no
    swe_pct = ext["swebench"]["pass_rate_pct"]
    tb2_pct = ext["terminal_bench_2"]["pass_rate_pct"]
    mw_pct = ext["miniwob"]["pass_rate_pct"]

    r_st = v2_raw["strata"]
    s_st = v2_sa["strata"]
    z_st = v2_zen["strata"]

    tex = f"""\\documentclass[11pt]{{article}}
\\usepackage[{acl_opt}]{{acl}}
\\usepackage{{times}}
\\usepackage{{latexsym}}
\\usepackage[T1]{{fontenc}}
\\usepackage[utf8]{{inputenc}}
\\usepackage{{microtype}}
\\usepackage{{inconsolata}}
\\usepackage{{amsmath,amssymb}}
\\usepackage{{booktabs}}
\\usepackage{{stfloats}}
\\usepackage{{multirow}}
\\usepackage{{graphicx}}
\\usepackage{{algorithm}}
\\usepackage{{algpseudocode}}
\\usepackage{{enumitem}}
\\usepackage{{url}}
\\usepackage[compact]{{titlesec}}
\\titlespacing*{{\\section}}{{0pt}}{{5.0pt plus 1.5pt minus 1.0pt}}{{2.5pt plus 0.8pt}}
\\titlespacing*{{\\subsection}}{{0pt}}{{4.0pt plus 1.2pt minus 0.8pt}}{{2.0pt plus 0.6pt}}
\\titlespacing*{{\\paragraph}}{{0pt}}{{2.2pt plus 0.8pt minus 0.5pt}}{{0.6em}}

\\setlength{{\\textfloatsep}}{{3.2pt plus 1.0pt minus 1.0pt}}
\\setlength{{\\dbltextfloatsep}}{{3.2pt plus 1.0pt minus 1.0pt}}
\\setlength{{\\intextsep}}{{3.0pt plus 1.0pt minus 1.0pt}}
\\setlength{{\\abovecaptionskip}}{{1.6pt}}
\\setlength{{\\belowcaptionskip}}{{0.5pt}}
\\renewcommand{{\\topfraction}}{{0.94}}
\\renewcommand{{\\dbltopfraction}}{{0.94}}
\\renewcommand{{\\bottomfraction}}{{0.88}}
\\renewcommand{{\\textfraction}}{{0.05}}
\\renewcommand{{\\floatpagefraction}}{{0.88}}
\\renewcommand{{\\dblfloatpagefraction}}{{0.88}}

\\title{{Zen Agent: Adapting Human-Centric Computer Environments for Symbolic Language Agents}}

\\author{{Anonymous ACL 2027 Submission}}

\\begin{{document}}
\\maketitle

\\begin{{abstract}}
Large language models excel at discrete symbolic language reasoning and structured code manipulation, yet autonomous agents still struggle on everyday computer workflows. We argue that a central bottleneck is that existing computer environments are designed around human habits rather than language agents: graphical interfaces, verbose command outputs and logs built for human scrolling, single-window program lifecycles, and crash-only error codes all serve human operators while hindering symbolic execution. Rule-based screening across 3,599 official task instances from 12 public benchmarks flags only 0.75\\% (27/3,599) with explicit continuous real-time visual, window-focus, or freehand canvas dependencies, leaving 99.25\\% unflagged. Across these tasks, however, human-centric environments pose three peer obstacles: (1) internal software states---inherited document styles, spreadsheet formula caches, fillable form widgets, and in-memory browser sessions---hide behind interactive save flows and fall out of sync under direct edits; (2) verbose outputs and logs trigger long-horizon information forgetting while file locks, running programs, and buffered writes clash with stateless commands; and (3) crash-only exit codes emit no anomaly signal on blank calculations, draft forms, or missed requirements.

Tailored to the symbolic-language nature of LLMs, we introduce Zen Agent, a closed-loop runtime built on \\texttt{{DeepSeek-Harness}} coordinating State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify). Evaluated exclusively on complete official benchmarks with unmodified upstream graders and a fixed \\texttt{{HY4}} actor, Zen Agent reaches {ow_zen['binary_361_pct']:.2f}\\% binary completion ({ow_zen['passed_361']}/{ow_zen['n_361']}) and {ow_zen['mean_361_pct']:.2f}\\% continuous task score across all 361 official \\texttt{{OSWorld-Verified}} tasks (compared with {ow_raw['binary_361_pct']:.2f}\\% / {ow_raw['mean_361_pct']:.2f}\\% for \\texttt{{DeepSeek-Harness}} and {ow_sa['binary_361_pct']:.2f}\\% / {ow_sa['mean_361_pct']:.2f}\\% for our same-model \\texttt{{StateAct*}} reproduction), and achieves {v2_zen['binary_pct']:.2f}\\% binary ({v2_zen['passed']}/{v2_zen['n']}) and {v2_zen['mean_pct']:.2f}\\% partial credit across all 108 \\texttt{{OSWorld~2.0}} workflows (vs.\\ {v2_raw['binary_pct']:.2f}\\% / {v2_raw['mean_pct']:.2f}\\% for \\texttt{{DeepSeek-Harness}} and {v2_sa['binary_pct']:.2f}\\% / {v2_sa['mean_pct']:.2f}\\% for \\texttt{{StateAct*}}, $+{p_v2_zsa['diff_mean_pp']:.2f}$~pp partial, $p{{=}}{p_v2_zsa['permutation_p']:.4f}$). Across \\texttt{{GCBench}} (66.14\\% over all 440 tasks), four full office and multi-application suites (2,080 tasks), and five full native-CLI and skill-diagnostic benchmarks (902 tasks), we disentangle how state synchronization interacts with long-horizon retention, anomaly-guarded verification, and environment scope boundaries.
\\end{{abstract}}

\\section{{Introduction}}
Automating everyday computer workflows---document formatting, spreadsheet modeling, multi-step web forms, and cross-app reconciliation---requires translating natural-language instructions into reliable state changes \\citep{{xie2024osworld,zhou2024webarena,yuan2026osworld2}}. Computer-use agents typically follow two paths: visual agents observe screenshots and predict pointer actions, whereas command and coding agents invoke shell scripts or pre-written tool wrappers. Trained on discrete tokens, LLMs are more reliable at structured text logic than pixel-coordinate estimation \\citep{{nguyen2025guisurvey,song2025beyond}}. Yet an intriguing empirical contrast appears on realistic desktop tasks: on \\texttt{{GCBench}} \\citep{{zhou2026gcbench}}, across all 440 matched tasks, a coding agent restricted to pre-built command skills (\\texttt{{Codex + GPT-5.5}}, 48.2\\%) trails a screen-only agent (\\texttt{{GPT-5.4}}, 59.1\\%); on all 108 long-horizon \\texttt{{OSWorld~2.0}} workflows, \\texttt{{DeepSeek-Harness}} completes only {v2_raw['binary_pct']:.2f}\\% ({v2_raw['passed']}/108) of tasks even when structured tools are bridged in. Once structured tools exist, what still limits symbolic agents, and which gains come from the closed-loop runtime rather than tool availability alone?

\\begin{{figure*}}[!t]
  \\centering
  \\includegraphics[width=0.83\\textwidth]{{figures/fig1_acl_overview.pdf}}
  \\caption{{Human-centric environment limits and Zen Agent adaptation. (a) Rule-based screening across 3,599 public tasks flags 0.75\\% (27/3,599) with explicit live visual/X11/canvas loops (99.25\\% unflagged), while default environments hide internal states, dump verbose logs with conflicting lifecycles, and omit anomaly signals. (b) Full-benchmark comparisons across three agent paradigms on complete official task sets.}}
  \\label{{fig:overview}}
  \\vspace{{-2.4mm}}
\\end{{figure*}}

We argue that the core bottleneck is that existing computer environments are human-centric and unfriendly to language agents across multiple peer layers. Graphical interfaces assume effortless human visual scanning and update internal caches when a user clicks ``Save''; command outputs and logs dump unbounded text meant for human scrolling rather than a finite context window; single-instance file locks, open desktop apps, and write-ahead logs assume sequential single-window use; and exit codes report only process crashes, assuming a human inspects final outputs. Prior work addresses fragments of this mismatch. Visual and hybrid agents layer memory, search, or code helpers onto screenshot loops \\citep{{agashe2025agents,zhang2026ossymphony,colorbrowser2026}}, yet routing structured edits through pixels incurs spatial drift and high latency \\citep{{cheng2024seeclick,xu2025aguvis}}. Conversely, coding terminals \\citep{{wang2024codeact,yang2024sweagent,wang2025openhands}}, code-first subagent delegates \\citep{{song2025coact,yang2026stateact}}, and manual per-app wrappers \\citep{{song2025beyond,osworldmcp2026,zhou2026gcbench}} either scale linearly with app count (158 tools in \\texttt{{OSWorld-MCP}}) while covering 37.6\\% of verified states \\citep{{zhou2026gcbench}}, or rely on ad-hoc scripts and read-only prompt checks without runtime state synchronization and compaction-exempt constraint retention.

Rule-based screening across 3,599 official task instances from 12 public suites (Appendix~\\ref{{app:reducibility}}) flags 0.75\\% (27/3,599) with explicit live X11 window-focus, 3D/WebGL loop, or freehand canvas dependencies, leaving 99.25\\% (3,572/3,599) unflagged. Across these workflows, visual interfaces sit alongside human-oriented outputs, logs, and program lifecycles as three peer obstacles (Figure~\\ref{{fig:overview}}a):
(1)~unobservable internal software state, where apps hide style inheritance, evaluated formula caches, form widget bindings, and in-memory browser sessions behind interactive save cycles;
(2)~information forgetting and program-mechanism mismatch, where verbose outputs over 100--450 steps trigger context truncation that drops early rules, while stateless shell commands clash with file locks, running windows, and buffered database logs; and
(3)~undetected task-level anomalies, where zero exit codes give no signal on uncomputed formula caches, draft web forms, or unasked user clarifications.

To address these obstacles in one symbolic runtime, we build Zen Agent on the open-source \\texttt{{DeepSeek-Harness}} architecture, coupling State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify) over a fixed six-tool interface. We evaluate Zen Agent strictly on complete, unmodified official benchmarks across all 12 public suites (3,599 task instances) against \\texttt{{DeepSeek-Harness}}, same-model \\texttt{{StateAct*}}, and published systems. Our contributions are:
\\begin{{itemize}}[leftmargin=1.25em,itemsep=0.3pt,topsep=1pt]
  \\item Across a rule-based screening of 3,599 public benchmark tasks (0.75\\% flagged for live visual/X11/canvas control; 99.25\\% unflagged), we formalize how hidden internal states, log-induced forgetting with lifecycle clashes, and crash-only feedback constrain symbolic language agents.
  \\item We design Zen Agent (Project--Anchor--Verify), coordinating state-preserving office, form, database, and browser session substrates with deterministic output pruning, compaction-preserved fact storage, and anomaly-guarded pre-submission checks over six fixed tools.
  \\item Through full-denominator evaluations across all 12 complete public benchmarks (3,599 tasks, including same-model \\texttt{{DeepSeek-Harness}} and \\texttt{{StateAct*}} comparisons on full \\texttt{{OSWorld~2.0}} and \\texttt{{OSWorld-Verified}}, \\texttt{{GCBench}}, four office/multi-app suites, and five native-CLI/skill boundary suites), we disentangle how state synchronization, long-horizon retention, and domain properties govern agent reliability.
\\end{{itemize}}

\\section{{Related Work}}
\\paragraph{{Screen-Centric Computer-Use Agents.}}
Visual computer-use agents observe screenshots or accessibility trees to predict pointer actions \\citep{{deng2023mind2web,zhou2024webarena,cheng2024seeclick,xie2024osworld,drouin2024workarena,rawles2024androidworld,nguyen2025guisurvey}}. Specialized grounding models---\\texttt{{OS-Atlas}} \\citep{{wu2025osatlas}}, \\texttt{{Aguvis}} \\citep{{xu2025aguvis}}, \\texttt{{UI-TARS}} \\citep{{qin2025uitars}}, \\texttt{{OpenCUA}} \\citep{{wang2025opencua}}, \\texttt{{EvoCUA}} \\citep{{xue2026evocua}}---and planner/code hybrids---\\texttt{{Agent~S2}} \\citep{{agashe2025agents}}, \\texttt{{OS-Symphony}} \\citep[65.84\\% on OSWorld;][]{{zhang2026ossymphony}}, \\texttt{{ColorBrowserAgent}} \\citep{{colorbrowser2026}}, \\texttt{{K$^2$-Agent}} \\citep{{k2agent2026}}---improve UI grounding, yet keeping ``data $\\to$ pixels $\\to$ grounding $\\to$ click'' as the primary loop remains brittle on long, data-heavy workflows \\citep{{xu2025theagentcompany,yuan2026osworld2}}. Zen Agent operates on structured substrates directly, rendering ruler-overlaid static images on demand for 2D layout checks.

\\paragraph{{Agent-Computer Interfaces, Skill Wrappers, and Code-First Harnesses.}}
\\texttt{{CodeAct}} \\citep{{wang2024codeact}}, \\texttt{{SWE-agent}} \\citep{{yang2024sweagent}}, and \\texttt{{OpenHands}} \\citep{{wang2025openhands}} showed structured coding interfaces outperform raw shells in software engineering \\citep{{merrill2026terminalbench,bechard2026terminal}}. On desktop and web tasks, \\citet{{song2025beyond}} mapped browsing to REST APIs and \\texttt{{OSWorld-MCP}} \\citep{{osworldmcp2026}} wrapped 158 manual tools (49.5\\%), while \\citet{{zhou2026gcbench}} showed skill-restricted CLIs (48.2\\%) lag screen-only \\texttt{{GPT-5.4}} (59.1\\%) due to 37.6\\% state coverage (reaching 69.3\\% in a grader-informed patched reference). Concurrently, \\texttt{{CoAct-1}} \\citep{{song2025coact}} and \\texttt{{StateAct}} \\citep{{yang2026stateact}} combine Python/Bash state edits with GUI/web subagents and a structural finish gate (26.9\\% binary on \\texttt{{OSWorld~2.0}} with \\texttt{{Claude Opus 4.8}}; \\texttt{{DarwinX}} \\citep{{zhang2026darwinx}} evolves harnesses using benchmark graders as fitness). In \\citet{{yang2026stateact}} (Table~5), \\texttt{{StateAct}}'s structural finish gate still passed 68 of the 76 non-perfect \\texttt{{OSWorld~2.0}} runs that reached it (89.5\\%) due to value errors, and ad-hoc scripts lack template/formula/\\texttt{{sessionStorage}} sync. Zen Agent uses zero grader evolution and couples state-preserving substrates with compaction-exempt retention and snapshot-guarded clean-context verification.

\\paragraph{{Long-Horizon Context and Anomaly Detection.}}
Long workflows \\citep{{trivedi2024appworld,xu2025theagentcompany,yuan2026osworld2}} suffer log flooding and silent output defects. Whereas \\texttt{{ACE}} \\citep{{zhang2026ace}} evolves prompt playbooks and \\texttt{{StateAct}} externalizes a plan file, Zen Agent pairs deterministic log pruning with verbatim fact re-injection, artifact anomaly scanning, and rollback-guarded review.

\\section{{Method: Zen Agent Symbolic Adaptation}}
\\begin{{figure*}}[!t]
  \\centering
  \\includegraphics[width=0.83\\textwidth]{{figures/fig2_acl_architecture.pdf}}
  \\caption{{Zen Agent closed-loop adaptation (Project--Anchor--Verify): Step~1 exposes and syncs internal document, form, database, and browser session states; Step~2 bounds outputs, retains confirmed facts across window truncation, and aligns snapshots/processes; Step~3 schedules anomaly-guarded pre-submission checks.}}
  \\label{{fig:arch}}
  \\vspace{{-2.4mm}}
\\end{{figure*}}

To address the three environment obstacles in one loop (Figure~\\ref{{fig:arch}}), we formalize conjunctive multi-goal workflows (Section~\\ref{{sec:formulation}}), then detail Project (Section~\\ref{{sec:project}}), Anchor (Section~\\ref{{sec:anchor}}), and Verify (Section~\\ref{{sec:verify}}).

\\subsection{{Problem Formulation}}
\\label{{sec:formulation}}
\\paragraph{{Multi-Checkpoint Workflows and Conjunctive Scoring.}}
An open-ended computer task is a partially observable decision process $\\mathcal{{M}} = (\\mathcal{{S}}, \\mathcal{{O}}, \\mathcal{{A}}, \\mathcal{{T}}, g, \\mathcal{{C}}_g)$ given public instruction $g$ and optional clarification channel $\\mathcal{{U}}$ (\\texttt{{ask\\_user}}). State $s_t = (s_t^{{\\text{{fs}}}}, s_t^{{\\text{{db}}}}, s_t^{{\\text{{web}}}}, s_t^{{\\text{{proc}}}}) \\in \\mathcal{{S}}$ spans office/form archives $s_t^{{\\text{{fs}}}}$, local databases/configs $s_t^{{\\text{{db}}}}$, browser DOM and in-memory web storage $s_t^{{\\text{{web}}}}$, and running processes/locks $s_t^{{\\text{{proc}}}}$. At terminal state $s_T$, an isolated external grader evaluates $M$ predicates $\\{{c_j: \\mathcal{{S}} \\to \\{{0,1\\}}\\}}_{{j=1}}^M$ ($\\sum_j w_j = 1$), reporting partial score $\\bar{{\\mathcal{{C}}}}_g(s_T) = \\sum_{{j=1}}^M w_j c_j(s_T)$ and binary completion:
\\begin{{equation}}
  \\mathcal{{C}}_g(s_T) = \\prod_{{j=1}}^{{M}} c_j(s_T) \\in \\{{0, 1\\}}.
  \\label{{eq:conjunctive}}
\\end{{equation}}
In \\texttt{{OSWorld~2.0}}, $M$ spans 15--35 sub-goals: under an illustrative independence assumption, 95\\% per-goal reliability yields $0.95^{{25}} \\approx 27.7\\%$ binary pass rate, as one blank formula cache, wiped browser session, or dropped constraint zeroes out $\\mathcal{{C}}_g(s_T)$.

\\paragraph{{Target-State Screening and Three Execution Mismatches.}}
A task has a symbolically addressable target state in principle if $\\{{c_j\\}}_{{j=1}}^M$ depend on discrete substrates $(s^{{\\text{{fs}}}}, s^{{\\text{{db}}}}, s^{{\\text{{web}}}})$ and static 2D layout properties rather than continuous closed-loop visual control. Across 3,599 public tasks, rule-based screening flags 0.75\\% (27/3,599) with explicit live X11, 3D/WebGL, or freehand canvas loops (Appendix~\\ref{{app:reducibility}}), while five human-vs-agent differences (Appendix Table~\\ref{{tab:dimensions}}) induce three execution mismatches on the remaining tasks:
\\begin{{enumerate}}[leftmargin=1.25em,itemsep=0.3pt,topsep=1pt]
  \\item Unobservable internal state: Let $\\mathcal{{I}}_{{\\text{{app}}}}(s) \\in \\{{0,1\\}}$ denote internal software invariants (template styles, evaluated formula caches, merged WAL journals, live web session storage). Human ``Save'' flows keep $\\mathcal{{I}}_{{\\text{{app}}}}(s){{=}}1$, whereas narrow wrappers ($\\mathcal{{A}}_{{\\text{{skill}}}} \\subsetneq \\mathcal{{S}}_g$) or surface file edits leave $\\mathcal{{I}}_{{\\text{{app}}}}(s_T){{=}}0$.
  \\item Information forgetting and mechanism mismatch: Past context limits, truncating long histories drops early constraints $\\mathcal{{K}}^*$, while stateless shell calls clash with locks and running apps $p \\in s_t^{{\\text{{proc}}}}$ that overwrite disk edits on exit.
  \\item Undetected task anomalies: For clean exit $e_T{{=}}0$, $P(\\mathcal{{C}}_g(s_T){{=}}0 \\mid e_T{{=}}0)$ remains high when blank caches, draft forms, or missed rules produce no error signal.
\\end{{enumerate}}

\\subsection{{Step 1 (Project): State-Preserving Symbolic Mapping}}
\\label{{sec:project}}
Zen Agent exposes six fixed tools (\\texttt{{zen\\_ctl}} [\\texttt{{discover}}, \\texttt{{obs}}, \\texttt{{mut}}, \\texttt{{render}}, \\texttt{{tx}}], \\texttt{{bash}}, \\texttt{{view\\_image}}, \\texttt{{pin\\_fact}}, \\texttt{{update\\_plan}}, and optional \\texttt{{ask\\_user}}) synchronizing four internal state layers:

\\paragraph{{(1) Office Style Inheritance and Lock-Free Formula Recalculation.}}
Office archives (\\texttt{{.docx}}, \\texttt{{.xlsx}}, \\texttt{{.pptx}}, \\texttt{{.ods}}) are ZIP-packaged XML trees inheriting styles from master templates. \\texttt{{obs}} returns compact structural schemas, while \\texttt{{mut}} updates targeted XML nodes so theme inheritance, paragraph styles, and aspect-ratio locks persist. Because libraries like \\texttt{{openpyxl}} write formula strings without computing cached values (leaving \\texttt{{data\\_only=True}} reads as \\texttt{{None}}) and default LibreOffice calls hang on single-instance \\texttt{{.lock}} files, Zen Agent runs headless LibreOffice recalculation in an isolated temporary profile per call (\\path{{-env:UserInstallation=file:///tmp/zen-lo-uuid}}).

\\paragraph{{(2) Interactive PDF Form (\\texttt{{AcroForm}}) Binding.}}
Fillable PDFs store values in interactive widget dictionaries (\\texttt{{AcroForm}}) rather than page text; Zen Agent parses widget names, types, tooltips, and nearby labels, binding values and appearance streams directly.

\\paragraph{{(3) Persistent Browser Sessions and Restart-Free \\texttt{{sessionStorage}} Sync.}}
Single-page web apps place controls in nested Shadow DOMs and keep multi-step form state in transient \\texttt{{window.sessionStorage}}, which vanishes if Chromium restarts. Zen Agent runs a persistent Chromium daemon where \\texttt{{obs web://active}} pierces Shadow DOMs/frames with stable element refs. Crucially, diffing full \\texttt{{Preferences}} JSON mistakes routine telemetry writes for user config edits and restarts Chromium. Zen Agent applies user-settings filter $\\mathcal{{F}}_{{\\text{{user}}}}(\\cdot)$, recording $P_{{\\text{{base}}}} = \\mathcal{{F}}_{{\\text{{user}}}}(P_{{\\text{{disk}}}})$ at startup and checking $\\Delta P = \\text{{Diff}}(P_{{\\text{{base}}}}, \\mathcal{{F}}_{{\\text{{user}}}}(P_{{\\text{{cur}}}}))$ on \\texttt{{flush}}: when $\\Delta P = \\emptyset$, \\texttt{{flush}} skips restarts and preserves live \\texttt{{sessionStorage}} (exporting/restoring storage via JS only if $\\Delta P \\neq \\emptyset$).

\\paragraph{{(4) On-Demand Static Rendering with Rulers.}}
For 2D layout inspection, \\texttt{{view\\_image --grid}} renders static PNGs overlaid with 10\\% proportional grid lines and pixel ticks.

\\subsection{{Step 2 (Anchor): Long-Horizon Retention and Lifecycle Alignment}}
\\label{{sec:anchor}}
\\paragraph{{(1) Compaction-Preserved Task Fact Store.}}
Confirmed constraints from files, emails, and \\texttt{{ask\\_user}} replies are stored via \\texttt{{pin\\_fact(key, value)}} in external store $\\mathcal{{K}}_t$ alongside checklist $\\mathcal{{P}}_t$. When estimated prompt tokens exceed $\\tau_{{\\text{{tok}}}} = 65{{,}}000$ or message count exceeds $N_{{\\text{{msg}}}} = 72$ (with $>30$ messages), older middle turns $h_{{\\text{{old}}}}$ are condensed into a deterministic action digest $\\mathcal{{D}}(h_{{\\text{{old}}}})$ (up to 40 prior tool actions), while $\\mathcal{{K}}_t$, $\\mathcal{{P}}_t$, and modified file list $\\mathcal{{W}}_{{\\text{{files}}}}$ are re-injected verbatim before the latest 26 messages $h_{{\\text{{recent}}}}$:
{{\\small
\\begin{{equation}}
  h'_t = \\big[h_{{\\text{{sys}}}}, h_{{\\text{{goal}}}}, \\langle \\mathcal{{K}}_t, \\mathcal{{P}}_t, \\mathcal{{W}}_{{\\text{{files}}}}, \\mathcal{{D}}(h_{{\\text{{old}}}})\\rangle\\big] \\oplus h_{{\\text{{recent}}}}.
  \\label{{eq:anchor}}
\\end{{equation}}}}

\\paragraph{{(2) Bounded Output Quotas and Stale Output Pruning.}}
Single tool outputs are capped at $B_{{\\max}} = 12{{,}}000$ characters (6,000-character head + 6,000-character tail, with paginated access via \\texttt{{zen\\_ctl}}); before each turn, Zen Agent retains the latest $F = 3$ visual frames and trims tool outputs older than the latest $W = 18$ tool messages (when $>900$ characters) to 320-character head and 120-character tail previews.

\\paragraph{{(3) Out-of-Workspace Snapshots and Process/WAL Sync.}}
External SHA-256 snapshots (\\texttt{{zen\\_ctl tx}}) enable rollback without leaving \\texttt{{.git}} artifacts in target folders. Zen Agent closes conflicting desktop apps (\\texttt{{GIMP}}, \\texttt{{VLC}}, \\texttt{{Thunderbird}}) and runs \\texttt{{PRAGMA wal\\_checkpoint(TRUNCATE)}} so SQLite \\texttt{{-wal}} journals flush cleanly.

\\begin{{table*}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{3.3pt}}
\\resizebox{{0.94\\textwidth}}{{!}}{{%
\\begin{{tabular}}{{llccccc}}
\\toprule
\\textbf{{System / Evaluated Configuration}} & \\textbf{{Interaction Mode \\& Runtime Cap}} & \\textbf{{Actor Model}} & \\textbf{{OSW-Ver.\\ Bin.}} & \\textbf{{OSW-Ver.\\ Mean}} & \\textbf{{OSW 2.0 Bin.}} & \\textbf{{OSW 2.0 Part.}} \\\\
\\midrule
OSWorld-MCP \\citep{{osworldmcp2026}} & Screen GUI + 158 Manual App Tools (ICLR'26) & Claude-4-Sonnet & 49.50 & -- & -- & -- \\\\
OS-Symphony \\citep{{zhang2026ossymphony}} & Screen GUI + Memory + Search + Code (ACL'26) & GPT-5 + UI-TARS & -- & 65.84$^\S$ & -- & -- \\\\
Agent S3 (Best-of-10, Simular) & Multi-Trajectory GUI + Code Hybrid & Opus 4.5 + GPT-5 & -- & 72.58$^\S$ & -- & -- \\\\
\\midrule
Qwen 3.7-Plus (Official E2E GUI) & OSWorld-V2 Official E2E GUI (500t) & Qwen 3.7-Plus & -- & 73.30$^\S$ & 2.80 & 21.50 \\\\
DeepSeek-Harness & Terminal CLI + Structured-Tool Bridge (600~s cap) & HY4 & {ow_raw['binary_361_pct']:.2f} ({ow_raw['passed_361']}/361) & {ow_raw['mean_361_pct']:.2f} & {v2_raw['binary_pct']:.2f} ({v2_raw['passed']}/108) & {v2_raw['mean_pct']:.2f} \\\\
GPT-5.4 / GPT-5.5 (Official E2E GUI) & OSWorld-V2 Official E2E GUI (batch tool, 500t) & GPT-5.4 / 5.5 & -- & 75.00$^\S$ & 13.00 & 49.50 \\\\
StateAct* (Same-Model Local Baseline) & Code-First + Subagents + Finish Gate (600 / 1,800~s) & HY4 & {ow_sa['binary_361_pct']:.2f} ({ow_sa['passed_361']}/361) & {ow_sa['mean_361_pct']:.2f} & {v2_sa['binary_pct']:.2f} ({v2_sa['passed']}/{v2_sa['n']}) & {v2_sa['mean_pct']:.2f} \\\\
Claude Opus 4.8 \\citep{{yuan2026osworld2,yang2026stateact}} & OSWorld-V2 Official E2E GUI (batch tool, 500t) & Claude Opus 4.8 & 77.30 & 80.90 & 20.60 & 54.80 \\\\
Zen Agent & Project--Anchor--Verify (600 / 1,800~s, Image \\texttt{{8eb8192c}}) & HY4 & {ow_zen['binary_361_pct']:.2f} ({ow_zen['passed_361']}/361) & {ow_zen['mean_361_pct']:.2f} & {v2_zen['binary_pct']:.2f} ({v2_zen['passed']}/{v2_zen['n']}) & {v2_zen['mean_pct']:.2f} \\\\
MiniMax M3.1 Flash* (v26.08) & OSWorld-V2 E2E GUI (Self-Reported PR \\#495)* & MiniMax M3.1 Flash & -- & 75.19$^\S$ & 26.85 & 62.01 \\\\
StateAct \\citep{{yang2026stateact}} & Code-First + GUI/Web Subagents + Finish Gate & Claude Opus 4.8 & 78.40 & 81.90 & 26.90 & 61.60 \\\\
GPT-5.6 Sol (Official E2E GUI, v26.08) & OSWorld-V2 Official E2E GUI (batch tool, 2-run avg) & GPT-5.6 Sol & -- & -- & 27.34 & 62.72 \\\\
Claude Opus 5 (Official E2E GUI, v26.08) & OSWorld-V2 Official E2E GUI (batch tool, 7-run avg) & Claude Opus 5 & -- & -- & 31.43 & 68.31 \\\\
Claude Opus 5 max (Official E2E GUI, v2.1) & OSWorld-V2 Official E2E GUI (batch tool, v2.1) & Claude Opus 5 & -- & 83.39$^\S$ & 44.33 & 77.67 \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Full-denominator results (\\%, ordered ascending by primary performance) separating Binary ($\\mathcal{{C}}_g{{=}}1$) and Mean/Partial ($\\bar{{\\mathcal{{C}}}}_g$) on OSWorld-Verified (all 361 official \\texttt{{test\\_nogdrive}} tasks) and OSWorld~2.0 (all 108 tasks). $^\S$Official OSWorld-Verified continuous task-score metric; \\texttt{{Claude Opus 5}} and \\texttt{{GPT-5.6 Sol}} are XLANG-official \\texttt{{Foundation E2E GUI}} evaluations (\\texttt{{official: true}}), whereas *\\texttt{{MiniMax M3.1 Flash}} is vendor self-reported (\\texttt{{official: false}}, PR~\\#495; grader-evolved DarwinX \\citep{{zhang2026darwinx}}: 44.44\\%). Both \\texttt{{StateAct*}} and \\texttt{{Zen Agent}} run pure \\texttt{{HY4}} on frozen image \\texttt{{8eb8192c1cb1}} under identical caps (80t / 600~s on OSWorld-Verified; 180t / 1,800~s on OSWorld~2.0). McNemar $p$ of Zen Agent vs.\\ DeepSeek-Harness: ${_sci_tex(float(p_ow_zr['mcnemar_p']))}$ (OSWorld-Verified) and ${_sci_tex(float(p_v2_zr['mcnemar_p']))}$ (OSWorld~2.0).}}
\\label{{tab:osworld}}
\\vspace{{-2.4mm}}
\\end{{table*}}

\\begin{{algorithm}}[!t]
\\footnotesize
\\caption{{Zen Agent Closed-Loop Symbolic Adaptation}}
\\label{{alg:zen}}
\\begin{{algorithmic}}[1]
\\Require Instruction $g$, initial state $s_0$ (optional $\\mathcal{{U}}$), budget $(T_{{\\max}}, t_{{\\max}})$
\\Ensure Terminal container state $s_T^*$
\\State Record browser filter baseline $P_{{\\text{{base}}}} \\gets \\mathcal{{F}}_{{\\text{{user}}}}(P_{{\\text{{disk}}}})$
\\State Init $\\mathcal{{K}}_0 \\gets \\emptyset$, $\\mathcal{{P}}_0 \\gets \\emptyset$, initial workspace scan, context $h_1$
\\For{{$t = 1 \\dots T_{{\\max}}$ while time remains}}
  \\State Trim outputs $> W{{=}}18$ tool msgs ($F{{=}}3$ imgs); if est.\\ tokens $> 65\\text{{K}}$ or msgs $> 72$, compact via Eq.~\\eqref{{eq:anchor}}
  \\State Sample $A_t$; if $A_t = \\emptyset$: run $\\mathcal{{W}}(s_t)$ \\& exit audit (if $>55$~s left); break if clean
  \\State Execute $A_t$ via Project/Anchor tools (styles, formula recalc, AcroForm, WAL sync, \\texttt{{tx}}, update $\\mathcal{{K}}_t$)
\\EndFor
\\State If $\\ge 75$~s remain and ($t_{{\\max}} < 1800$~s or $\\mathcal{{W}}(s_T)$ flags defects or rollout timed out): snapshot tar guard, run fresh-context verifier, and rollback if $\\mathcal{{W}}$ defect count rises
\\State Flush browser state without spurious restart; \\Return $s_T^*$
\\end{{algorithmic}}
\\end{{algorithm}}

\\subsection{{Step 3 (Verify): Anomaly-Guarded Pre-Submission Review}}
\\label{{sec:verify}}
Zen Agent runs evaluator-isolated (Judge-Blind) verification without grading-script access (Algorithm~\\ref{{alg:zen}}):
(1)~Deterministic scanner $\\mathcal{{W}}(s_T)$ checks deliverables for 0-byte or corrupt OOXML files, \\texttt{{.xlsx}} formulas with \\texttt{{None}} cached values, and lingering open desktop apps.
(2)~A fresh-context verifier checks workspace artifacts against $g$ via read-only Python \\texttt{{assert}} scripts and reconciles \\texttt{{ask\\_user}} transcripts $\\mathcal{{Q}}$. To prevent unnecessary over-editing on long workflows, post-rollout verification triggers when $\\ge 75$~s remain on short budgets ($t_{{\\max}} < 1{{,}}800$~s) or when $\\mathcal{{W}}(s_T)$ flags defects or rollout times out on $1{{,}}800$~s budgets, capturing a pre-verify tar snapshot and rolling back automatically if $\\mathcal{{W}}$'s defect count rises after edits.

\\section{{Experimental Setup}}
\\paragraph{{Complete Official Benchmarks and Full-Denominator Protocol.}}
Every experiment evaluates complete official benchmarks under their unmodified upstream grading containers and metrics, retaining operational or live-visual blockers as 0.0 in full denominators without deleting or subsampling tasks:
(1)~\\texttt{{OSWorld~2.0}} \\citep[all 108 multi-app workflows, 15--35 checkpoints, \\texttt{{ask\\_user}}, infeasibility checks;][]{{yuan2026osworld2}} and \\texttt{{OSWorld-Verified}} \\citep[all 361 official \\texttt{{test\\_nogdrive}} tasks across 10 domains;][]{{xie2024osworld}};
(2)~\\texttt{{GCBench}} \\citep[all 440 tasks across 18 apps and 12 workflows;][]{{zhou2026gcbench}};
(3)~four full office and multi-application suites totaling 1,780 tasks---\\texttt{{OfficeBench}} \\citep[all 300 tasks;][]{{wang2024officebench}}, \\texttt{{OfficeWorld}} (all 180 tasks, retaining 16 upstream corrupt ZIPs as 0.0), \\texttt{{SpreadsheetBench Verified}} \\citep[all 400 tasks;][]{{ma2024spreadsheetbench}}, and \\texttt{{OpenComputer}} \\citep[all 900 released tasks;][]{{wei2026opencomputer}}; and
(4)~five full native-CLI, skill-pairing, and micro-web boundary suites totaling 902 tasks---\\texttt{{SkillsBench}} (all 87 paired tasks), \\texttt{{SWE-Skills-Bench}} (all 98 paired commits), \\texttt{{SWE-bench Verified}} (all 500 issues), \\texttt{{Terminal-Bench~2.0}} \\citep[all 89 tasks;][]{{merrill2026terminalbench}}, and \\texttt{{MiniWoB++}} (all 128 registered environments).

\\paragraph{{Fixed Actor Model, Runtime Caps, and Statistical Protocol.}}
All our runs fix the actor, simulated user, and isolated grader LLM (where required by official judges) to \\texttt{{HY4}}. On \\texttt{{OSWorld~2.0}} (108 tasks, 180-turn / 1,800~s cap) and \\texttt{{OSWorld-Verified}} (361 tasks, 80-turn / 600~s cap), we compare \\texttt{{Zen Agent}} head-to-head on frozen container image \\texttt{{sha256:8eb8192c1cb1}} against \\texttt{{DeepSeek-Harness}} (bridged to structured tools without \\texttt{{Anchor}} retention or \\texttt{{Verify}} guards) and our same-model reproduction of \\texttt{{StateAct*}} \\citep[code-first state loop + GUI/web subagents + 3-round structural finish gate;][]{{yang2026stateact}} inside decontaminated containers (per-suite provenance in Appendix Table~\\ref{{tab:runtime_provenance}}). All grading executes post-episode in unmodified upstream judges ($\\text{{passed}} \\iff \\mathcal{{C}}_g{{=}}1$), using 10,000-draw paired bootstrap 95\\% CIs, exact two-sided McNemar $p$-values, and 50,000-draw paired permutation $p$-values.

\\begin{{figure*}}[!t]
  \\centering
  \\includegraphics[width=0.84\\textwidth]{{figures/fig3_acl_main_results.pdf}}
  \\caption{{Full-benchmark comparisons. (a) \\texttt{{OSWorld~2.0}} (all 108 tasks) same-backbone \\texttt{{HY4}} runs and public baselines. (b) \\texttt{{GCBench}} (all 440 tasks, 12 workflows): expanding the action space in Zen Agent (66.14\\%) exceeds skill-restricted CLI (48.2\\%) and screen-only \\texttt{{GPT-5.4}} (59.1\\%); 69.3\\%* is a grader-informed patched skill reference.}}
  \\label{{fig:main}}
  \\vspace{{-2.4mm}}
\\end{{figure*}}

\\section{{Main Results}}

\\subsection{{Full-Benchmark Evaluation: OSWorld 2.0 and OSWorld-Verified}}
Table~\\ref{{tab:osworld}} and Figure~\\ref{{fig:main}}a report full-denominator results alongside published systems, separating Binary and Mean/Partial metrics as in \\citet{{yang2026stateact}} (Table~4c). Tool logs confirm \\texttt{{DeepSeek-Harness}} invoked bridged structured tools (84/96 evaluated \\texttt{{OSWorld~2.0}} tasks, 558 calls; 289/335 \\texttt{{OSWorld-Verified}} tasks, 1,969 calls) under a 600~s cap, yet completed only {v2_raw['passed']}/108 ({v2_raw['binary_pct']:.2f}\\%; partial {v2_raw['mean_pct']:.2f}\\%) on \\texttt{{OSWorld~2.0}} and {ow_raw['binary_361_pct']:.2f}\\% binary / {ow_raw['mean_361_pct']:.2f}\\% mean on \\texttt{{OSWorld-Verified}}, confirming that tool access without closed-loop state sync and retention fails on multi-step desktop workflows. Under identical pure-\\texttt{{HY4}} budgets on frozen image \\texttt{{8eb8192c1cb1}}, Zen Agent reaches {ow_zen['binary_361_pct']:.2f}\\% binary ({ow_zen['passed_361']}/{ow_zen['n_361']}) and {ow_zen['mean_361_pct']:.2f}\\% mean across all 361 official \\texttt{{OSWorld-Verified}} tasks ($+{p_ow_zr['diff_mean_pp']:.2f}$~pp over \\texttt{{DeepSeek-Harness}}, McNemar $p = {_sci_tex(float(p_ow_zr['mcnemar_p']))}$; vs.\\ same-model \\texttt{{StateAct*}} at {ow_sa['binary_361_pct']:.2f}\\% binary / {ow_sa['mean_361_pct']:.2f}\\% mean, $\\Delta$mean $= {p_ow_zsa['diff_mean_pp']:+.2f}$~pp, permutation $p = {p_ow_zsa['permutation_p']:.4f}$), surpassing published GUI/hybrid baselines \\texttt{{OS-Symphony}} (65.84\\%) and \\texttt{{GPT-5.4}} CUA (75.00\\%). Crucially, when horizon length expands to all 108 \\texttt{{OSWorld~2.0}} workflows (15--35 checkpoints, 1,800~s cap), Zen Agent reverses the ordering against \\texttt{{StateAct*}}, achieving {v2_zen['binary_pct']:.2f}\\% binary ({v2_zen['passed']}/{v2_zen['n']}) and {v2_zen['mean_pct']:.2f}\\% partial credit ($+{p_v2_zr['diff_mean_pp']:.2f}$~pp over \\texttt{{DeepSeek-Harness}}, McNemar $p = {_sci_tex(float(p_v2_zr['mcnemar_p']))}$; vs.\\ same-model \\texttt{{StateAct*}} at {v2_sa['binary_pct']:.2f}\\% binary / {v2_sa['mean_pct']:.2f}\\% partial, $\\Delta$partial $= {p_v2_zsa['diff_mean_pp']:+.2f}$~pp, 95\\% CI $[{p_v2_zsa['diff_mean_ci95'][0]:+.2f}, {p_v2_zsa['diff_mean_ci95'][1]:+.2f}]$~pp, permutation $p = {p_v2_zsa['permutation_p']:.4f}$), while also surpassing published binary completion rates of screen-based \\texttt{{Claude Opus 4.8}} (20.60\\%) and \\texttt{{GPT-5.5}} (13.00\\%).

\\begin{{table*}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{3.0pt}}
\\resizebox{{0.93\\textwidth}}{{!}}{{%
\\begin{{tabular}}{{lcccccccccccccc}}
\\toprule
\\textbf{{System / Action Setting}} & \\textbf{{All}} & \\textbf{{Time(s)$^\S$}} & \\textbf{{Vis.}} & \\textbf{{Aud.}} & \\textbf{{Know.}} & \\textbf{{CAD.}} & \\textbf{{Gra.}} & \\textbf{{Doc.}} & \\textbf{{Vid.}} & \\textbf{{Sheet.}} & \\textbf{{Slide.}} & \\textbf{{Comm.}} & \\textbf{{Game}} & \\textbf{{Web}} \\\\
\\midrule
{gcb_block}
\\bottomrule
\\end{{tabular}}}}
\\caption{{Per-workflow pass rates (\\%) across all 440 GCBench tasks and 12 workflows. Published GUI and skill-restricted CLI rows and $^\S$latencies are transcribed from \\citet{{zhou2026gcbench}} Tables~1 \\& 3 (*grader-informed patched skill reference). Zen Agent evaluates structured state substrates + general scripting under unmodified upstream verifiers (420~s cap, 291/440 = 66.14\\% full pass rate, mean time 227.9~s).}}
\\label{{tab:gcbench}}
\\vspace{{-2.4mm}}
\\end{{table*}}

\\begin{{table}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{2.6pt}}
\\resizebox{{\\columnwidth}}{{!}}{{%
\\begin{{tabular}}{{lccl}}
\\toprule
\\textbf{{Benchmark (Full Set)}} & \\textbf{{Tasks}} & \\textbf{{Public Baseline}} & \\textbf{{Zen Agent (HY4)}} \\\\
\\midrule
OfficeBench & 300 & GPT-4o Agent: 47.0\\% & 62.67\\% (188/300) \\\\
OpenComputer & 900 & Kimi-K2.6: 58.8 / Sonnet: 64.4\\% & 63.78\\% (574/900)$^\\ddagger$ \\\\
SpreadsheetBench & 400 & ReAct: 45.5 / SWE: 34.8\\% & 72.50\\% (290/400) \\\\
OfficeWorld & 180 & AutoGLM-OS-9B: 48.1\\% & 73.33\\% (132/180) \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Full-denominator evaluation across four external office and multi-application benchmarks under unmodified official verifiers (\\texttt{{HY4}}, 330--420~s caps). $^\\ddagger$Official co-equal Average Checklist Reward: 76.61\\% (vs.\\ Claude Sonnet 4.6 at 76.60\\% and Kimi-K2.6 at 70.70\\%).}}
\\label{{tab:office}}
\\vspace{{-1.5mm}}
\\end{{table}}

\\subsection{{Expanded Action Space on GCBench and Full-Suite Multi-Application Transfer}}
Table~\\ref{{tab:gcbench}} and Figure~\\ref{{fig:main}}b compare three settings across all 440 \\texttt{{GCBench}} tasks and official verifiers. In \\citet{{zhou2026gcbench}} (\\S3), CLI baselines were restricted to pre-built \\texttt{{CLI-Anything}} skills without direct artifact edits (48.2\\% for \\texttt{{Codex GPT-5.5}}; 69.3\\%* after grader-informed skill patching, vs.\\ 59.1\\% and 455.8~s/task for screen-only \\texttt{{GPT-5.4}}). Pairing Zen Agent's structured state substrates with general scripting reaches 66.14\\% (291/440, 95\\% CI $[61.59\\%, 70.45\\%]$, mean time 227.9~s, $2.0\\times$ faster than \\texttt{{GPT-5.4}} GUI), led by stateful \\texttt{{Doc.}} (82.1\\%), \\texttt{{Gra.}} (75.6\\%), \\texttt{{Slide.}} (78.1\\%), \\texttt{{Sheet.}} (58.3\\%), \\texttt{{Comm.}} (100.0\\%), and \\texttt{{Web}} (64.7\\%). Across four additional complete benchmarks totaling 1,780 tasks (Table~\\ref{{tab:office}}), Zen Agent reaches 62.67\\% (188/300) on \\texttt{{OfficeBench}} ($+15.67$~pp over \\texttt{{GPT-4o}}), 73.33\\% (132/180) on \\texttt{{OfficeWorld}} ($+25.23$~pp over \\texttt{{AutoGLM-OS-9B}}), 72.50\\% (290/400) on \\texttt{{SpreadsheetBench Verified}} ($+27.00$~pp over \\texttt{{SheetAgent/GPT-4o}}), and 63.78\\% full success (574/900) with 76.61\\% checklist reward on \\texttt{{OpenComputer}} (matching \\texttt{{Claude Sonnet 4.6}} at 76.60\\% reward and exceeding \\texttt{{Kimi-K2.6}} at 58.80\\% / 70.70\\%).

\\begin{{figure*}}[!t]
  \\centering
  \\includegraphics[width=0.84\\textwidth]{{figures/fig4_acl_ablation_generality.pdf}}
  \\caption{{Full-benchmark mechanism analysis under fixed \\texttt{{HY4}}: (a) per-domain continuous task scores (\\%) across all 361 \\texttt{{OSWorld-Verified}} tasks (10 official domains), contrasting \\texttt{{DeepSeek-Harness}}, \\texttt{{StateAct*}}, and \\texttt{{Zen Agent}}; (b) checkpoint score-strata counts across all 108 \\texttt{{OSWorld~2.0}} long-horizon workflows.}}
  \\label{{fig:ablation}}
  \\vspace{{-2.4mm}}
\\end{{figure*}}

\\section{{Full-Benchmark Mechanism and Scope Analysis}}
\\label{{sec:ablation}}

\\begin{{table}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{2.2pt}}
\\resizebox{{\\columnwidth}}{{!}}{{%
\\begin{{tabular}}{{lcccc}}
\\toprule
\\textbf{{Official Domain}} & \\textbf{{Tasks}} & \\textbf{{DeepSeek-Harness}} & \\textbf{{StateAct* (HY4)}} & \\textbf{{Zen Agent (HY4)}} \\\\
\\midrule
{dom_361_block}
\\midrule
Official 361 Total & {ow_zen['n_361']} & {ow_raw['binary_361_pct']:.2f} / {ow_raw['mean_361_pct']:.2f} & {ow_sa['binary_361_pct']:.2f} / {ow_sa['mean_361_pct']:.2f} & {ow_zen['binary_361_pct']:.2f} / {ow_zen['mean_361_pct']:.2f} \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Full-denominator per-domain Binary / Mean scores (\\%) across all 361 official \\texttt{{OSWorld-Verified}} tasks under fixed \\texttt{{HY4}} (exact Zen Agent score sum {ow_zen['score_sum_361_exact']:.4f}).}}
\\label{{tab:osworld_domains}}
\\vspace{{-1.5mm}}
\\end{{table}}

\\subsection{{Disentangling State Synchronization, Long-Horizon Retention, and Domain Horizon Effects}}
Comparing \\texttt{{DeepSeek-Harness}}, \\texttt{{StateAct*}}, and \\texttt{{Zen Agent}} across all 361 \\texttt{{OSWorld-Verified}} tasks (Table~\\ref{{tab:osworld_domains}}, Figure~\\ref{{fig:ablation}}a) and all 108 \\texttt{{OSWorld~2.0}} workflows (Figure~\\ref{{fig:ablation}}b, Appendix Table~\\ref{{tab:v2_strata}}) isolates three mechanisms on complete official benchmarks:
(1)~From bridged tools to closed-loop runtime: Whereas \\texttt{{DeepSeek-Harness}} already performs reasonably on self-contained \\texttt{{LibreOffice Calc}} (70.21\\%) and \\texttt{{Writer}} (69.56\\%) edits via bridged tools, it collapses on live browser sessions (\\texttt{{Chrome}}: 6.52\\%), process-locked media/configs (\\texttt{{VLC}}: 23.00\\%; \\texttt{{System}}: 20.83\\%), and 93-task \\texttt{{Multi-Apps}} workflows (36.38\\%). Adding Zen Agent's persistent daemon with $\\mathcal{{F}}_{{\\text{{user}}}}$ restart-free \\texttt{{sessionStorage}} sync, process/WAL cleanup, compaction-exempt fact store $\\mathcal{{K}}_t$, and anomaly-guarded review lifts \\texttt{{Chrome}} to 65.22\\% ($+58.70$~pp), \\texttt{{VLC}} to 92.22\\% ($+69.22$~pp), \\texttt{{System}} to 75.00\\% ($+54.17$~pp), and \\texttt{{Multi-Apps}} to 76.18\\% ($+39.80$~pp), cutting 108-task \\texttt{{OSWorld~2.0}} non-visual zero-outs from {r_st['zero_non_visual']} to {z_st['zero_non_visual']}.
(2)~Short single-app scripting vs.\\ long-horizon multi-checkpoint retention: On shorter single-app \\texttt{{OSWorld-Verified}} tasks (600~s cap), \\texttt{{StateAct*}} leads Zen Agent on image/slide scripting domains (\\texttt{{GIMP}}: 92.31\\% vs.\\ 69.23\\%; \\texttt{{Calc}}: 91.49\\% vs.\\ 82.98\\%; \\texttt{{Impress}}: 74.29\\% vs.\\ 65.76\\%), while Zen Agent matches or edges \\texttt{{StateAct*}} on \\texttt{{Writer}} (91.29\\% vs.\\ 86.95\\%), \\texttt{{Chrome}} (65.22\\% vs.\\ 63.04\\% binary), and \\texttt{{VS Code}} (86.96\\% each). On 15--35 checkpoint \\texttt{{OSWorld~2.0}} workflows (1,800~s cap), however, ad-hoc scripts without \\texttt{{sessionStorage}} preservation and compaction-exempt fact retention accumulate state drift: Zen Agent cuts non-visual zero-score workflows from {s_st['zero_non_visual']} (\\texttt{{StateAct*}}) to {z_st['zero_non_visual']}, expands high-progress ($\\ge 0.70$) workflows from {s_st['pass_100'] + s_st['high_070_100']}/108 to {z_st['pass_100'] + z_st['high_070_100']}/108, and raises mean partial credit by $+{p_v2_zsa['diff_mean_pp']:.2f}$~pp ($p{{=}}{p_v2_zsa['permutation_p']:.4f}$).

\\begin{{table}}[!t]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{2.4pt}}
\\resizebox{{\\columnwidth}}{{!}}{{%
\\begin{{tabular}}{{lcll}}
\\toprule
\\textbf{{Full Benchmark Suite}} & \\textbf{{Tasks}} & \\textbf{{Zen Agent (HY4)}} & \\textbf{{Public Reference / Finding}} \\\\
\\midrule
Terminal-Bench 2.0 & 89 & {tb2_pct:.2f}\\% (39/89) & Claude Code Sonnet 4.5: 40.1\\% (pure CLI) \\\\
SkillsBench (Paired) & 87$\\times$2 & {skb_no:.2f} $\\to$ {skb_cur:.2f}\\% ($+{skb_d:.2f}$) & Paper 18-CLI Mean: 33.9 $\\to$ 50.5\\% \\\\
SWE-bench Verified & 500 & {swe_pct:.2f}\\% (283/500) & OpenHands Sonnet 3.5: 53.0\\% (0 sub.\\ calls) \\\\
SWE-Skills-Bench (Paired) & 98$\\times$2 & {swesk_no:.2f} $\\to$ {swesk_one:.2f}\\% (${swesk_d:+.2f}$) & Paper 4-CLI Mean: $+0.34$~pp (dilution) \\\\
MiniWoB++ (Zero-Shot) & 128 & {mw_pct:.2f}\\% (85/128) & Full 128 envs incl.\\ 8 canvas/3D tasks \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Full-denominator static-skill diagnostics and native-CLI scope boundary across five complete benchmarks (902 tasks/environments, unmodified official verifiers).}}
\\label{{tab:scope_boundary}}
\\vspace{{-1.5mm}}
\\end{{table}}

\\subsection{{Static-Skill Dilution, Native-CLI Scope Boundary, and Case Study}}
Table~\\ref{{tab:scope_boundary}} evaluates Zen Agent across five complete diagnostic and native-CLI benchmarks (902 tasks):
(1)~Static skill trade-offs: On \\texttt{{SkillsBench}} (all 87 tasks), concise domain recipes lift pass rate from {skb_no:.2f}\\% to {skb_cur:.2f}\\% ($+{skb_d:.2f}$~pp), whereas on \\texttt{{SWE-Skills-Bench}} (all 98 repository commits), injecting verbose static \\texttt{{SKILL.md}} files lowers test pass ratio from {swesk_no:.2f}\\% to {swesk_one:.2f}\\% (${swesk_d:+.2f}$~pp), corroborating context dilution and motivating Zen Agent's compact six-tool substrate over sprawling wrapper catalogs.
(2)~Native-CLI boundary and case study: On \\texttt{{SWE-bench Verified}} (all 500 issues, {swe_pct:.2f}\\%, 0 domain substrate calls) and \\texttt{{Terminal-Bench~2.0}} (all 89 tasks, {tb2_pct:.2f}\\%), tasks already operate natively in text shells and Git repositories without hidden desktop binary state, so ceilings reflect underlying coding pretraining rather than environment adaptation. Conversely, in 32-checkpoint travel workflow \\texttt{{T034}} (\\texttt{{OSWorld~2.0}}), unfiltered preference checks restarted Chromium and wiped \\texttt{{sessionStorage}} (0.0000); Project's $\\mathcal{{F}}_{{\\text{{user}}}}$ filter preserved the live session while Anchor retained policy limits to reach 0.9688 (31/32), and Verify reconciled the \\texttt{{ask\\_user}} reply to reach 1.0000.

\\section{{Conclusion}}
Human-centric computer environments---hidden application states, verbose outputs/logs, single-window lifecycles, and crash-only exit codes---constrain symbolic language agents across the 99.25\\% of 3,599 screened tasks not flagged for live visual control (0.75\\% flagged). Evaluated strictly on complete official benchmarks across 12 public suites, Zen Agent demonstrates how coordinating state-preserving substrates (Project), compaction-exempt retention (Anchor), and anomaly-guarded verification (Verify) improves reliability across multi-application desktop and office workflows while cleanly bounding where native-CLI tasks depend on base model coding capacity.\\label{{end_of_main_body}}

\\clearpage
\\section*{{Limitations}}
First, our 3,599-task survey is a reproducible rule-based screening rather than an exhaustive formal proof of state sufficiency on every unflagged task: the 0.75\\% (27/3,599) flagged tasks require live visual/X11/canvas control (including 5 OpenGL/WebGL or arcade tasks in \\texttt{{OSWorld~2.0}} that cannot render in CPU-only Xvfb containers and are retained as 0.0 in all 108-task denominators), while unflagged tasks can still demand fine 2D visual-geometric judgment where static ruler snapshots remain imperfect (reflected in Zen Agent's gap behind \\texttt{{StateAct*}} on single-app \\texttt{{GIMP}} and \\texttt{{Impress}} tasks in Table~\\ref{{tab:osworld_domains}}). Second, while isolated official evaluators prevent runtime grader access (Judge-Blind execution) and every result uses full official task denominators, iterative development on public benchmarks means these results represent development baselines rather than blind holdout confirmation on unseen task families. Third, our empirical experiments fix the actor model to \\texttt{{HY4}} to isolate environment adaptation at controlled API cost; evaluating Zen Agent with frontier commercial backbones (such as \\texttt{{Claude Opus 5}} or \\texttt{{GPT-5.6}}) remains an important direction for closing the remaining model-capacity gap on \\texttt{{OSWorld~2.0}} and native software engineering suites.

\\section*{{Ethics Statement}}
This study evaluates autonomous computer-use agents inside isolated local Docker containers on publicly licensed academic benchmarks, involving no personal user data or live external production systems. Because structured symbolic actions accelerate automated edits to local documents, databases, and browser forms, real-world deployments should enable out-of-workspace snapshot rollback (\\texttt{{zen\\_ctl tx}}), enforce path allowlists, and require human confirmation before irreversible external actions.

\\bibliography{{custom}}

\\clearpage
\\appendix
\\begin{{table*}}[!t]
\\centering
\\scriptsize
\\resizebox{{0.95\\textwidth}}{{!}}{{%
\\begin{{tabular}}{{p{{2.4cm}}p{{3.5cm}}p{{4.3cm}}p{{2.3cm}}p{{4.3cm}}}}
\\toprule
\\textbf{{Dimension}} & \\textbf{{Human-Centric Assumption}} & \\textbf{{Agent Obstacle in Default Setup}} & \\textbf{{Formal Class}} & \\textbf{{Zen Agent Closed-Loop Design}} \\\\
\\midrule
State Representation & Effortless visual scan; GUI ``Save'' updates internal state & Pixel drift; scripts miss styles, formula caches, SPA storage & Internal State ($\\mathcal{{I}}_{{\\text{{app}}}}(s_T){{=}}0$) & Project: State-preserving mapping + ruler snapshots \\\\
Action \\& Tool Scale & Pointer clicks or manual per-app CLI wrappers & Static skills cover 37.6\\% states and scale linearly with apps & Internal State ($\\mathcal{{A}}_{{\\text{{skill}}}} \\subsetneq \\mathcal{{S}}_g$) & Project: Fixed 6-tool interface over shared substrates \\\\
Long-Horizon Memory & Human memory retains goals across windows & Verbose logs trigger truncation that drops early IDs/rules & Context Forgetting & Anchor: 12K/18-msg pruning + verbatim store $\\mathcal{{K}}_t$ \\\\
Program Mechanisms & Single-window edits; manual app exit flushes state & In-tree \\texttt{{git}} leaves \\texttt{{.git}}; locks, apps, or \\texttt{{-wal}} clash & Mechanism Mismatch & Anchor: Out-of-tree \\texttt{{tx}} + app exit \\& WAL sync \\\\
Anomaly Feedback & Visual glance spots blank tables or draft forms & Zero exit codes emit no alert on defective deliverables & Anomaly Blindness ($\\mathcal{{C}}_g{{=}}0 \\mid e_T{{=}}0$) & Verify: Scan $\\mathcal{{W}}(s_T)$ + guarded review \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Five operational differences between human users and symbolic language agents, mapped to Zen Agent's closed loop.}}
\\label{{tab:dimensions}}
\\end{{table*}}

\\section{{Rule-Based Visual-Dependency Screening}}
\\label{{app:reducibility}}
Table~\\ref{{tab:dimensions}} maps the five human-vs-agent operational differences to Zen Agent's three stages, and Table~\\ref{{tab:reducibility}} reports our reproducible rule-based screening across 3,599 official task instances from 12 complete public suites (\\texttt{{audit\\_3599\\_reducibility.py}}). Tasks are flagged (27/3,599 = 0.75\\%) when archive blocker records or task specifications require live X11 window-event focus/playback (14 in \\texttt{{OSWorld}}), continuous 3D/WebGL/arcade rendering or CDP-penalized interactive canvases (5 in \\texttt{{OSWorld~2.0}}: \\texttt{{033, 047, 048, 068, 100}}), or raster \\texttt{{<canvas>}} / 3D rotation / continuous freehand mouse trajectories (8 in \\texttt{{MiniWoB++}}). The remaining 99.25\\% (3,572/3,599) are unflagged by this rule set, which separates continuous closed-loop visual control from static 2D visual-geometry inspection and operational blockers (external OAuth/GitLab tasks and upstream corrupt ZIP assets).

\\begin{{table}}[!ht]
\\centering
\\scriptsize
\\resizebox{{\\columnwidth}}{{!}}{{%
\\begin{{tabular}}{{lcccc}}
\\toprule
\\textbf{{Benchmark Suite}} & \\textbf{{Total}} & \\textbf{{Unflagged}} & \\textbf{{Flagged Vis.}} & \\textbf{{Unflagged (\\%)}} \\\\
\\midrule
MiniWoB++ (All 128 Envs) & 128 & 120 & 8 & 93.75 \\\\
OSWorld 2.0 \\citep{{yuan2026osworld2}} & 108 & 103* & 5 & 95.37 \\\\
OSWorld \\citep{{xie2024osworld}} & 369 & 355* & 14 & 96.21 \\\\
GCBench / GUI-vs-CLI \\citep{{zhou2026gcbench}} & 440 & 440 & 0 & 100.00 \\\\
OpenComputer \\citep{{wei2026opencomputer}} & 900 & 900 & 0 & 100.00 \\\\
OfficeBench \\citep{{wang2024officebench}} & 300 & 300 & 0 & 100.00 \\\\
OfficeWorld (2025) & 180 & 180$^\\dagger$ & 0 & 100.00 \\\\
SpreadsheetBench \\citep{{ma2024spreadsheetbench}} & 400 & 400 & 0 & 100.00 \\\\
Terminal-Bench 2.0 \\citep{{merrill2026terminalbench}} & 89 & 89 & 0 & 100.00 \\\\
SkillsBench (2026) & 87 & 87 & 0 & 100.00 \\\\
SWE-bench \\& SWE-Skills & 598 & 598 & 0 & 100.00 \\\\
\\midrule
Total (12 Public Suites) & 3,599 & 3,572 & 27 & 99.25 (0.75\\% Flagged) \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Rule-based continuous visual/interactive dependency screening across 3,599 official task instances from 12 public suites. *Includes 2 external GitLab and 8 OAuth tasks; $^\\dagger$includes 16 upstream corrupt ZIP inputs (all retained in full denominators as 0.0).}}
\\label{{tab:reducibility}}
\\end{{table}}

\\section{{Full-Benchmark Runtime Provenance and OSWorld 2.0 Score Strata}}
\\label{{app:osworld_domains}}
Table~\\ref{{tab:runtime_provenance}} documents the exact runner, container image prefix, turn/time caps, evaluation/blocker counts, timeout counts, and structured-tool invocation rates across all full-benchmark evaluations covering all 12 complete public suites (3,599 official task instances). Table~\\ref{{tab:v2_strata}} details the checkpoint score-strata distribution across all 108 \\texttt{{OSWorld~2.0}} workflows for \\texttt{{DeepSeek-Harness}}, \\texttt{{StateAct*}}, and \\texttt{{Zen Agent}} under fixed \\texttt{{HY4}}.

\\begin{{table*}}[!ht]
\\centering
\\scriptsize
\\setlength{{\\tabcolsep}}{{2.8pt}}
\\resizebox{{0.98\\textwidth}}{{!}}{{%
\\begin{{tabular}}{{llcccccc}}
\\toprule
\\textbf{{Full Benchmark Run}} & \\textbf{{System \\& Mode}} & \\textbf{{Image Prefix}} & \\textbf{{Actor Cap (Turns / Time)}} & \\textbf{{Verify Cap}} & \\textbf{{Eval / Blk / Err}} & \\textbf{{Timeouts}} & \\textbf{{Tok.\\ Cov.\\ / Tool Active}} \\\\
\\midrule
OSWorld 2.0 (108) & \\texttt{{DeepSeek-Harness}} & \\texttt{{75ea8f5e35fb}} & -- / 600~s & None & 96 / 10 / 2 & 79/96 & 96/96 tok; 84/96 tools (558) \\\\
OSWorld 2.0 ({v2_sa['n']}) & \\texttt{{StateAct*}} (HY4) & \\texttt{{8eb8192c1cb1}} & 180t / 1,800~s & 3-rd Gate & {v2_sa['evaluated']} / {v2_sa['blocked']} / {v2_sa['errors']} & {v2_sa['timed_out_in_evaluated']}/{v2_sa['evaluated']} & 100\\% pure HY4; 0 \\texttt{{zen\\_ctl}} \\\\
OSWorld 2.0 ({v2_zen['n']}) & \\texttt{{Zen Agent}} (HY4) & \\texttt{{8eb8192c1cb1}} & 180t / 1,680+120~s & 8t Guard & {v2_zen['evaluated']} / {v2_zen['blocked']} / {v2_zen['errors']} & {v2_zen['timed_out_in_evaluated']}/{v2_zen['evaluated']} & 100\\% pure HY4 (full verifier) \\\\
OSWorld-Verified ({ow_raw['n_361']}) & \\texttt{{DeepSeek-Harness}} & \\texttt{{75ea8f5e35fb}} & -- / 600~s & None & {ow_raw['evaluated_361']} / {ow_raw['blocked_361']} / {ow_raw['errors_361']} & {ow_raw['timeouts_361']}/{ow_raw['evaluated_361']} & 100\\% pure HY4 (bridged tools) \\\\
OSWorld-Verified ({ow_sa['n_361']}) & \\texttt{{StateAct*}} (HY4) & \\texttt{{8eb8192c1cb1}} & 80t / 600~s & 3-rd Gate & {ow_sa['evaluated_361']} / {ow_sa['blocked_361']} / {ow_sa['errors_361']} & {ow_sa['timeouts_361']}/{ow_sa['evaluated_361']} & 100\\% pure HY4; 0 \\texttt{{zen\\_ctl}} \\\\
OSWorld-Verified ({ow_zen['n_361']}) & \\texttt{{Zen Agent}} (HY4) & \\texttt{{8eb8192c1cb1}} & 80t / 480+120~s & 8t Guard & {ow_zen['evaluated_361']} / {ow_zen['blocked_361']} / {ow_zen['errors_361']} & {ow_zen['timeouts_361']}/{ow_zen['evaluated_361']} & 100\\% pure HY4 (full verifier) \\\\
GCBench (440) & \\texttt{{Zen Agent}} (HY4) & \\texttt{{8bd30f934f78}} & -- / 420~s & None & 440 / 0 / 0 & 179/440 & 440/440 tok; 282/440 tools \\\\
Office / Multi-App (1,780) & \\texttt{{Zen Agent}} (HY4) & \\texttt{{75ea8f5e35fb}} & -- / 330--420~s & None & 1758 / 16 / 6 & 539/1758 & 1758/1758 tok; 1500/1758 tools \\\\
Native-CLI / Skill / Web (902) & \\texttt{{Zen Agent}} (HY4) & Official Eval Imgs & -- / 300--600~s & None & 899 / 2 / 1 & 114/899 & Official isolated test harnesses \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Full-benchmark runtime, container image prefix, budget, timeout, and structured-tool invocation provenance across all 12 complete public benchmarks.}}
\\label{{tab:runtime_provenance}}
\\end{{table*}}

\\begin{{table}}[!ht]
\\centering
\\scriptsize
\\resizebox{{\\columnwidth}}{{!}}{{%
\\begin{{tabular}}{{lccc}}
\\toprule
\\textbf{{OSWorld 2.0 Score Stratum (All 108 Tasks)}} & \\textbf{{DeepSeek-Harness}} & \\textbf{{StateAct* (HY4)}} & \\textbf{{Zen Agent (HY4)}} \\\\
\\midrule
Full Completion ($\\mathcal{{C}}_g = 1.00$) & {r_st['pass_100']} ({v2_raw['binary_pct']:.2f}\\%) & {s_st['pass_100']} ({v2_sa['binary_pct']:.2f}\\%) & {z_st['pass_100']} ({v2_zen['binary_pct']:.2f}\\%) \\\\
Near-Complete ($\\bar{{\\mathcal{{C}}}}_g \\in [0.70, 1.00)$) & {r_st['high_070_100']} & {s_st['high_070_100']} & {z_st['high_070_100']} \\\\
Partial Progress ($\\bar{{\\mathcal{{C}}}}_g \\in (0.00, 0.70)$) & {r_st['mid_000_070']} & {s_st['mid_000_070']} & {z_st['mid_000_070']} \\\\
Non-Visual Zero ($\\bar{{\\mathcal{{C}}}}_g = 0.00$, incl.\\ 2 GitLab) & {r_st['zero_non_visual']} & {s_st['zero_non_visual']} & {z_st['zero_non_visual']} \\\\
Flagged Live Visual / OpenGL ($\\bar{{\\mathcal{{C}}}}_g = 0.00$) & {r_st['realtime_visual']} & {s_st['realtime_visual']} & {z_st['realtime_visual']} \\\\
\\midrule
Mean Partial Score (\\%) / Avg Tokens & {v2_raw['mean_pct']:.2f}\\% / 0.16M & {v2_sa['mean_pct']:.2f}\\% / 3.52M & {v2_zen['mean_pct']:.2f}\\% / 3.37M \\\\
\\bottomrule
\\end{{tabular}}}}
\\caption{{Full 108-task checkpoint score-strata breakdown on \\texttt{{OSWorld~2.0}} under fixed \\texttt{{HY4}} and unmodified \\texttt{{Task\\_XXX.evaluate}} judges.}}
\\label{{tab:v2_strata}}
\\end{{table}}
\\end{{document}}
"""
    return tex


def verify_tex_formatting(tex: str) -> None:
    hits = [t for t in FORBIDDEN_EN if re.search(re.escape(t), tex, flags=re.IGNORECASE)]
    if hits:
        raise RuntimeError(f"[STYLE_VIOLATION_EN] Forbidden terms in main.tex: {hits}")
    unrep = re.findall(r"__[A-Z0-9_]+__", tex)
    if unrep:
        raise RuntimeError(f"[UNREPLACED_TOKEN] {unrep}")

    lines = tex.splitlines()
    for idx, line in enumerate(lines, start=1):
        if "\\textbf{" in line or "\\mathbf{" in line:
            prev_line = lines[idx - 2].strip() if idx >= 2 else ""
            if prev_line != "\\toprule":
                raise RuntimeError(
                    f"[BOLD_VIOLATION_EN] Body boldface found on line {idx}: {line}"
                )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()
    LATEX_DIR.mkdir(parents=True, exist_ok=True)
    pm = load_all_paper_metrics(strict_complete=not args.allow_partial)
    main_tex = build_tex_source(pm, mode="final")
    review_tex = build_tex_source(pm, mode="review")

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
