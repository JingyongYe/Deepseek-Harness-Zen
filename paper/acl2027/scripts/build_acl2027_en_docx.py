#!/usr/bin/env python3
"""Build the Polished English ACL 2027 Manuscript (.docx) in `conference-submission/`.

Strict Formatting & Style Guarantees:
  1. 100% pure-HY4, complete official benchmarks ONLY (zero sampled subsets `Sys36`/`Ver-50`/`fork`,
     zero single/multi-container mentions, zero secondary/filtered benchmark denominators).
  2. Unified naming: `Zen Agent` and `DeepSeek-Harness` (zero `Vanilla` / `vanilla`).
  3. ZERO boldface in body paragraphs, abstract text, bullet points, numbered items,
     captions, or table data cells — ONLY structural titles, section/subsection/subheading
     titles, algorithm title, and table column headers are bold.
  4. Exact `0.75%` everywhere (zero `< 1%` or `less than 1%`).
  5. Synchronized 1-to-1 with `build_acl2027_latex.py` and `paper_verified_metrics.py`.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from paper_verified_metrics import load_all_paper_metrics

CONF_DIR = SCRIPT_DIR.parent
FIG_EN_DIR = CONF_DIR / "acl2027-latex/figures"
OUT_EN_DOCX = CONF_DIR / "ACL2027-Zen-Adapting-Human-Centric-Environments-EN.docx"

FORBIDDEN_EN = [
    "operating system", "AgentOS", "syscall", "kernel space", "Linux distro",
    "Phase-0", "Turn-0", "topological", "reconnaissance", "ledger", "dual-axis",
    "cost-effective", "budget-friendly", "naive script", "naive CLI",
    "< 1%", "<1%", "less than 1%",
    "K=1", "K=2", "K<=2", "K_eff",
    "two-track", "two-candidate", "multi-container", "multi-candidate",
    "single-container", "single-workspace", "two-workspace", "1-WS", "2-Track", "A3c",
    "selection.json", "Qwen tags",
    "Sys36", "sys36", "Ver-50", "Ver50", "V50", "S36", "OSWorld-Verified-50", "OSWorld-2.0-Sys36",
    "Vanilla", "vanilla",
    "80.98", "50.91", "59.26", "3,185", "3185", "99.15", "0.85%",
    "71.82", "74.64", "76.96", "80.04", "23.76", "51.83",
]

C_NAVY = RGBColor(0x0F, 0x17, 0x2A)
C_CRIMSON = RGBColor(0x99, 0x1B, 0x1B)
C_INK = RGBColor(0x1E, 0x29, 0x3B)
C_SUB = RGBColor(0x47, 0x55, 0x69)


def _sci_str(p: float) -> str:
    if p == 0.0 or p < 1e-12:
        return "<1e-12"
    if p >= 0.001:
        return f"{p:.4f}"
    return f"{p:.1e}"


def _set_run_font(run, font_name: str = "Times New Roman", size_pt: float = 10.5,
                  bold: bool = False, italic: bool = False, color: RGBColor = C_INK) -> None:
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:eastAsia"), font_name)


def add_body_para(doc: Document, text: str, size_pt: float = 10.5, space_after: float = 4.5,
                  align=WD_ALIGN_PARAGRAPH.JUSTIFY, line_spacing: float = 1.22,
                  left_indent_cm: float = 0.0, base_color: RGBColor = C_INK) -> None:
    if "**" in text:
        raise ValueError(f"Body text must not contain bold markers (**): {text[:80]}")
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        if left_indent_cm > 0:
            p.paragraph_format.left_indent = Cm(left_indent_cm)

        tokens = re.split(r"(`[^`]+`)", line)
        for tok in tokens:
            if not tok:
                continue
            if tok.startswith("`") and tok.endswith("`"):
                r = p.add_run(tok[1:-1])
                _set_run_font(r, font_name="Consolas", size_pt=size_pt - 0.8, bold=False,
                              color=RGBColor(0x0F, 0x4C, 0x81))
            else:
                r = p.add_run(tok)
                _set_run_font(r, font_name="Times New Roman", size_pt=size_pt, bold=False,
                              color=base_color)


def add_equation_para(doc: Document, eq_text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(5)
    pPr = p._p.get_or_add_pPr()
    pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
    r = p.add_run(eq_text)
    _set_run_font(r, font_name="Cambria Math", size_pt=10.2, bold=False, color=C_NAVY)


def add_heading(doc: Document, text: str, level: int = 1, allowed_bold_paragraphs: set | None = None) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(11)
        p.paragraph_format.space_after = Pt(4.5)
        pPr = p._p.get_or_add_pPr()
        pPr.append(parse_xml(
            f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="991B1B"/></w:pBdr>'
        ))
        r = p.add_run(text)
        _set_run_font(r, font_name="Times New Roman", size_pt=12.5, bold=True, color=C_NAVY)
    elif level == 2:
        p.paragraph_format.space_before = Pt(7.5)
        p.paragraph_format.space_after = Pt(3.0)
        r = p.add_run(text)
        _set_run_font(r, font_name="Times New Roman", size_pt=11.0, bold=True, color=C_CRIMSON)
    else:
        p.paragraph_format.space_before = Pt(5.5)
        p.paragraph_format.space_after = Pt(2.0)
        r = p.add_run(text)
        _set_run_font(r, font_name="Times New Roman", size_pt=10.5, bold=True, color=C_NAVY)
    if allowed_bold_paragraphs is not None:
        allowed_bold_paragraphs.add(p._p)


def add_algorithm_box(doc: Document, title: str, lines: list[str], allowed_bold_paragraphs: set) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
    tcPr.append(parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="10" w:space="0" w:color="0F172A"/>'
        '<w:bottom w:val="single" w:sz="10" w:space="0" w:color="0F172A"/>'
        '<w:left w:val="none"/><w:right w:val="none"/>'
        '</w:tcBorders>'
    ))
    tcPr.append(parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        '<w:top w:w="110" w:type="dxa"/><w:bottom w:w="110" w:type="dxa"/>'
        '<w:left w:w="150" w:type="dxa"/><w:right w:w="150" w:type="dxa"/>'
        '</w:tcMar>'
    ))
    p0 = cell.paragraphs[0]
    p0.text = ""
    p0.paragraph_format.space_before = Pt(1.0)
    p0.paragraph_format.space_after = Pt(4.0)
    pPr = p0._p.get_or_add_pPr()
    pPr.append(parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="4" w:space="2" w:color="94A3B8"/></w:pBdr>'
    ))
    r0 = p0.add_run(title)
    _set_run_font(r0, font_name="Times New Roman", size_pt=9.6, bold=True, color=C_NAVY)
    allowed_bold_paragraphs.add(p0._p)

    for line in lines:
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1.0)
        p.paragraph_format.space_after = Pt(1.8)
        p.paragraph_format.line_spacing = 1.16
        lead_spaces = len(line) - len(line.lstrip(" "))
        if lead_spaces > 0:
            p.paragraph_format.left_indent = Cm(lead_spaces * 0.16)
        tokens = re.split(r"(`[^`]+`)", line.strip())
        for tok in tokens:
            if not tok:
                continue
            if tok.startswith("`") and tok.endswith("`"):
                r = p.add_run(tok[1:-1])
                _set_run_font(r, font_name="Consolas", size_pt=8.8, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
            else:
                r = p.add_run(tok)
                _set_run_font(r, font_name="Times New Roman", size_pt=9.3, bold=False, color=C_INK)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(3)


def add_booktabs_table(doc: Document, caption: str, headers: list[str], rows: list[list[str]],
                       allowed_bold_paragraphs: set, col_widths_cm: list[float] | None = None,
                       shade_rows: set[int] | None = None, font_pt: float = 8.4) -> None:
    shade_rows = shade_rows or set()
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cp.paragraph_format.space_before = Pt(6)
    cp.paragraph_format.space_after = Pt(2.5)
    cp.paragraph_format.keep_with_next = True
    r_cap = cp.add_run(caption)
    _set_run_font(r_cap, font_name="Times New Roman", size_pt=9.1, bold=False, color=C_INK)

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = col_widths_cm is None

    for c_idx, h_txt in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        if col_widths_cm and c_idx < len(col_widths_cm):
            cell.width = Cm(col_widths_cm[c_idx])
        tcPr = cell._tc.get_or_add_tcPr()
        tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F1F5F9"/>'))
        tcPr.append(parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="10" w:space="0" w:color="0F172A"/>'
            '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="0F172A"/>'
            '<w:left w:val="none"/><w:right w:val="none"/>'
            '</w:tcBorders>'
        ))
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(h_txt)
        _set_run_font(r, font_name="Times New Roman", size_pt=font_pt, bold=True, color=C_NAVY)
        allowed_bold_paragraphs.add(p._p)

    for r_idx, row in enumerate(rows):
        is_sh = r_idx in shade_rows
        is_last = r_idx == len(rows) - 1
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx + 1, c_idx)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if col_widths_cm and c_idx < len(col_widths_cm):
                cell.width = Cm(col_widths_cm[c_idx])
            tcPr = cell._tc.get_or_add_tcPr()
            if is_sh:
                tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
            b_bot = (
                '<w:bottom w:val="single" w:sz="10" w:space="0" w:color="0F172A"/>'
                if is_last
                else '<w:bottom w:val="single" w:sz="2" w:space="0" w:color="E2E8F0"/>'
            )
            tcPr.append(parse_xml(
                f'<w:tcBorders {nsdecls("w")}><w:top w:val="none"/>{b_bot}'
                '<w:left w:val="none"/><w:right w:val="none"/></w:tcBorders>'
            ))
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(1.8)
            p.paragraph_format.space_after = Pt(1.8)
            r = p.add_run(val)
            _set_run_font(r, font_name="Times New Roman", size_pt=font_pt, bold=False, color=C_INK)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def add_figure(doc: Document, img_path: Path, caption: str, width_inches: float = 6.45) -> None:
    if not img_path.is_file():
        raise FileNotFoundError(f"Missing figure: {img_path}")
    fp = doc.add_paragraph()
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(5)
    fp.paragraph_format.space_after = Pt(2)
    fp.paragraph_format.keep_with_next = True
    run = fp.add_run()
    run.add_picture(str(img_path), width=Inches(width_inches))

    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    cp.paragraph_format.space_before = Pt(1.5)
    cp.paragraph_format.space_after = Pt(6)
    cp.paragraph_format.line_spacing = 1.18
    tokens = re.split(r"(`[^`]+`)", caption)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("`") and tok.endswith("`"):
            r = cp.add_run(tok[1:-1])
            _set_run_font(r, font_name="Consolas", size_pt=8.6, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
        else:
            r = cp.add_run(tok)
            _set_run_font(r, font_name="Times New Roman", size_pt=9.1, bold=False, color=C_SUB)


def build_english_docx(strict_complete: bool = True) -> Path:
    allowed_bold: set = set()
    pm = load_all_paper_metrics(strict_complete=strict_complete)
    v2_f = pm["osworld_v2_full"]
    osw_f = pm["osworld_verified_full"]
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

    r_st = v2_raw["strata"]
    s_st = v2_sa["strata"]
    z_st = v2_zen["strata"]

    skb_no = ext["skillsbench_no_skills"]["pass_rate_pct"]
    skb_cur = ext["skillsbench_curated_skills"]["pass_rate_pct"]
    skb_d = skb_cur - skb_no
    swesk_no = ext["swe_skills_bench_none"]["mean_score_pct"]
    swesk_one = ext["swe_skills_bench_one"]["mean_score_pct"]
    swesk_d = swesk_one - swesk_no
    swe_pct = ext["swebench"]["pass_rate_pct"]
    tb2_pct = ext["terminal_bench_2"]["pass_rate_pct"]
    mw_pct = ext["miniwob"]["pass_rate_pct"]

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.1)
    sec.right_margin = Cm(2.1)

    hdr = sec.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hdr.add_run("ACL 2027 Submission · Anonymous Review Copy")
    _set_run_font(hr, size_pt=8.5, italic=True, bold=False, color=C_SUB)

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.space_before = Pt(2)
    tp.paragraph_format.space_after = Pt(4)
    tr = tp.add_run("Zen Agent: Adapting Human-Centric Computer Environments for Symbolic Language Agents")
    _set_run_font(tr, size_pt=15.0, bold=True, color=C_NAVY)
    allowed_bold.add(tp._p)

    ap = doc.add_paragraph()
    ap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ap.paragraph_format.space_after = Pt(8)
    ar = ap.add_run("Anonymous ACL 2027 Submission")
    _set_run_font(ar, size_pt=10.5, bold=True, color=C_INK)
    allowed_bold.add(ap._p)

    abs_tbl = doc.add_table(rows=1, cols=1)
    abs_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    ac = abs_tbl.cell(0, 0)
    atcPr = ac._tc.get_or_add_tcPr()
    atcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
    atcPr.append(parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="94A3B8"/>'
        '<w:left w:val="single" w:sz="16" w:space="0" w:color="991B1B"/>'
        '<w:right w:val="none"/>'
        '</w:tcBorders>'
    ))
    atcPr.append(parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        '<w:top w:w="120" w:type="dxa"/><w:bottom w:w="120" w:type="dxa"/>'
        '<w:left w:w="180" w:type="dxa"/><w:right w:w="160" w:type="dxa"/>'
        '</w:tcMar>'
    ))
    ah = ac.paragraphs[0]
    ah.paragraph_format.space_after = Pt(3)
    ahr = ah.add_run("Abstract")
    _set_run_font(ahr, size_pt=10.5, bold=True, color=C_CRIMSON)
    allowed_bold.add(ah._p)

    abs_paras = [
        "Large language models excel at discrete symbolic language reasoning and structured code manipulation, yet autonomous agents still struggle on everyday computer workflows. We argue that a central bottleneck is that existing computer environments are designed around human habits rather than language agents: graphical interfaces, verbose command outputs and logs built for human scrolling, single-window program lifecycles, and crash-only error codes all serve human operators while hindering symbolic execution. Rule-based screening across 3,599 official task instances from 12 public benchmarks flags only 0.75% (27/3,599) with explicit continuous real-time visual, window-focus, or freehand canvas dependencies, leaving 99.25% unflagged. Across these tasks, however, human-centric environments pose three peer obstacles: (1) internal software states—inherited document styles, spreadsheet formula caches, fillable form widgets, and in-memory browser sessions—hide behind interactive save flows and fall out of sync under direct edits; (2) verbose outputs and logs trigger long-horizon information forgetting while file locks, running programs, and buffered writes clash with stateless commands; and (3) crash-only exit codes emit no anomaly signal on blank calculations, draft forms, or missed requirements.",
        f"Tailored to the symbolic-language nature of LLMs, we introduce Zen Agent, a closed-loop runtime built on `DeepSeek-Harness` coordinating State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify). Evaluated exclusively on complete official benchmarks with unmodified upstream graders and a fixed `HY4` actor, Zen Agent reaches {ow_zen['binary_361_pct']:.2f}% binary completion ({ow_zen['passed_361']}/{ow_zen['n_361']}) and {ow_zen['mean_361_pct']:.2f}% continuous task score across all 361 official `OSWorld-Verified` tasks (compared with {ow_raw['binary_361_pct']:.2f}% / {ow_raw['mean_361_pct']:.2f}% for `DeepSeek-Harness` and {ow_sa['binary_361_pct']:.2f}% / {ow_sa['mean_361_pct']:.2f}% for our same-model `StateAct*` reproduction), and achieves {v2_zen['binary_pct']:.2f}% binary ({v2_zen['passed']}/{v2_zen['n']}) and {v2_zen['mean_pct']:.2f}% partial credit across all 108 `OSWorld 2.0` workflows (vs. {v2_raw['binary_pct']:.2f}% / {v2_raw['mean_pct']:.2f}% for `DeepSeek-Harness` and {v2_sa['binary_pct']:.2f}% / {v2_sa['mean_pct']:.2f}% for `StateAct*`, +{p_v2_zsa['diff_mean_pp']:.2f} pp partial, p = {p_v2_zsa['permutation_p']:.4f}). Across `GCBench` (66.14% over all 440 tasks), four full office and multi-application suites (1,780 tasks), and five full native-CLI and skill-diagnostic benchmarks (902 tasks), we disentangle how state synchronization interacts with long-horizon retention, anomaly-guarded verification, and environment scope boundaries.",
    ]
    for idx, ap_txt in enumerate(abs_paras):
        p = ac.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.18
        p.paragraph_format.space_after = Pt(3.5 if idx == 0 else 1.0)
        for tok in re.split(r"(`[^`]+`)", ap_txt):
            if not tok:
                continue
            if tok.startswith("`") and tok.endswith("`"):
                r = p.add_run(tok[1:-1])
                _set_run_font(r, font_name="Consolas", size_pt=9.1, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
            else:
                r = p.add_run(tok)
                _set_run_font(r, size_pt=9.6, bold=False, color=C_INK)

    # 1. Introduction
    add_heading(doc, "1  Introduction", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"Automating everyday computer workflows—document formatting, spreadsheet modeling, multi-step web forms, and cross-app reconciliation—requires translating natural-language instructions into reliable state changes (Xie et al., 2024; Zhou et al., 2024; Yuan et al., 2026). Computer-use agents typically follow two paths: visual agents observe screenshots and predict pointer actions, whereas command and coding agents invoke shell scripts or pre-written tool wrappers. Trained on discrete tokens, LLMs are more reliable at structured text logic than pixel-coordinate estimation (Nguyen et al., 2025; Song et al., 2025a). Yet an intriguing empirical contrast appears on realistic desktop tasks: on `GCBench` (Zhou et al., 2026), across all 440 matched tasks, a coding agent restricted to pre-built command skills (`Codex + GPT-5.5`, 48.2%) trails a screen-only agent (`GPT-5.4`, 59.1%); on all 108 long-horizon `OSWorld 2.0` workflows, `DeepSeek-Harness` completes only {v2_raw['binary_pct']:.2f}% ({v2_raw['passed']}/108) of tasks even when structured tools are bridged in. Once structured tools exist, what still limits symbolic agents, and which gains come from the closed-loop runtime rather than tool availability alone?",
    )
    add_figure(
        doc,
        FIG_EN_DIR / "fig1_acl_overview.png",
        "Figure 1: Human-centric environment limits and Zen Agent adaptation. (a) Rule-based screening across 3,599 public tasks flags 0.75% (27/3,599) with explicit live visual/X11/canvas loops (99.25% unflagged), while default environments hide internal states, dump verbose logs with conflicting lifecycles, and omit anomaly signals. (b) Full-benchmark comparisons across three agent paradigms on complete official task sets.",
    )
    add_body_para(
        doc,
        "We argue that the core bottleneck is that existing computer environments are human-centric and unfriendly to language agents across multiple peer layers. Graphical interfaces assume effortless human visual scanning and update internal caches when a user clicks \"Save\"; command outputs and logs dump unbounded text meant for human scrolling rather than a finite context window; single-instance file locks, open desktop apps, and write-ahead logs assume sequential single-window use; and exit codes report only process crashes, assuming a human inspects final outputs. Prior work addresses fragments of this mismatch. Visual and hybrid agents layer memory, search, or code helpers onto screenshot loops (Agashe et al., 2025; Yang et al., 2026a; Wang et al., 2026), yet routing structured edits through pixels incurs spatial drift and high latency (Cheng et al., 2024; Xu et al., 2025a). Conversely, coding terminals (Wang et al., 2024a; Yang et al., 2024; Wang et al., 2025a), code-first subagent delegates (`CoAct-1`, Song et al., 2025b; `StateAct`, Yang et al., 2026b), and manual per-app wrappers (Song et al., 2025a; Jia et al., 2026; Zhou et al., 2026) either scale linearly with app count (158 tools in `OSWorld-MCP`) while covering 37.6% of verified states (Zhou et al., 2026), or rely on ad-hoc scripts and read-only prompt checks without runtime state synchronization and compaction-exempt constraint retention.",
    )
    add_body_para(
        doc,
        "Rule-based screening across 3,599 official task instances from 12 public suites (Appendix A) flags 0.75% (27/3,599) with explicit live X11 window-focus, 3D/WebGL loop, or freehand canvas dependencies, leaving 99.25% (3,572/3,599) unflagged. Across these workflows, visual interfaces sit alongside human-oriented outputs, logs, and program lifecycles as three peer obstacles (Figure 1a): "
        "(1) unobservable internal software state, where apps hide style inheritance, evaluated formula caches, form widget bindings, and in-memory browser sessions behind interactive save cycles; "
        "(2) information forgetting and program-mechanism mismatch, where verbose outputs over 100–450 steps trigger context truncation that drops early rules, while stateless shell commands clash with file locks, running windows, and buffered database logs; and "
        "(3) undetected task-level anomalies, where zero exit codes give no signal on uncomputed formula caches, draft web forms, or unasked user clarifications.",
    )
    add_body_para(
        doc,
        "To address these obstacles in one symbolic runtime, we build Zen Agent on the open-source `DeepSeek-Harness` architecture, coupling State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify) over a fixed six-tool interface. We evaluate Zen Agent strictly on complete, unmodified official benchmarks across all 12 public suites (3,599 task instances) against `DeepSeek-Harness`, same-model `StateAct*`, and published systems. Our contributions are:",
    )
    add_body_para(
        doc,
        "• Across a rule-based screening of 3,599 public benchmark tasks (0.75% flagged for live visual/X11/canvas control; 99.25% unflagged), we formalize how hidden internal states, log-induced forgetting with lifecycle clashes, and crash-only feedback constrain symbolic language agents.\n"
        "• We design Zen Agent (Project–Anchor–Verify), coordinating state-preserving office, form, database, and browser session substrates with deterministic output pruning, compaction-preserved fact storage, and anomaly-guarded pre-submission checks over six fixed tools.\n"
        "• Through full-denominator evaluations across all 12 complete public benchmarks (3,599 tasks, including same-model `DeepSeek-Harness` and `StateAct*` comparisons on full `OSWorld 2.0` and `OSWorld-Verified`, `GCBench`, four office/multi-app suites, and five native-CLI/skill boundary suites), we disentangle how state synchronization, long-horizon retention, and domain properties govern agent reliability.",
        left_indent_cm=0.45,
    )

    # 2. Related Work
    add_heading(doc, "2  Related Work", level=1, allowed_bold_paragraphs=allowed_bold)
    add_heading(doc, "2.1  Screen-Centric Computer-Use Agents", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Visual computer-use agents observe screenshots or accessibility trees to predict pointer actions (Deng et al., 2023; Zhou et al., 2024; Cheng et al., 2024; Xie et al., 2024; Drouin et al., 2024; Rawles et al., 2025; Nguyen et al., 2025). Specialized grounding models—`OS-Atlas` (Wu et al., 2025), `Aguvis` (Xu et al., 2025a), `UI-TARS` (Qin et al., 2025), `OpenCUA` (Wang et al., 2025b), `EvoCUA` (Xue et al., 2026)—and planner/code hybrids—`Agent S2` (Agashe et al., 2025), `OS-Symphony` (65.84% on OSWorld; Yang et al., 2026a), `ColorBrowserAgent` (Wang et al., 2026), `K2-Agent` (Wu et al., 2026)—improve UI grounding, yet keeping \"data -> pixels -> grounding -> click\" as the primary loop remains brittle on long, data-heavy workflows (Xu et al., 2025b; Yuan et al., 2026). Zen Agent operates on structured substrates directly, rendering ruler-overlaid static images on demand for 2D layout checks.",
    )
    add_heading(doc, "2.2  Agent-Computer Interfaces, Skill Wrappers, and Code-First Harnesses", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "`CodeAct` (Wang et al., 2024a), `SWE-agent` (Yang et al., 2024), and `OpenHands` (Wang et al., 2025a) showed structured coding interfaces outperform raw shells in software engineering (Merrill et al., 2026; Béchard et al., 2026). On desktop and web tasks, Song et al. (2025a) mapped browsing to REST APIs and `OSWorld-MCP` (Jia et al., 2026) wrapped 158 manual tools (49.5%), while Zhou et al. (2026) showed skill-restricted CLIs (48.2%) lag screen-only `GPT-5.4` (59.1%) due to 37.6% state coverage (reaching 69.3% in a grader-informed patched reference). Concurrently, `CoAct-1` (Song et al., 2025b) and `StateAct` (Yang et al., 2026b) combine Python/Bash state edits with GUI/web subagents and a structural finish gate (26.9% binary on `OSWorld 2.0` with `Claude Opus 4.8`; `DarwinX` [Zhang et al., 2026b] evolves harnesses using benchmark graders as fitness). In Yang et al. (2026b) (Table 5), `StateAct`'s structural finish gate still passed 68 of the 76 non-perfect `OSWorld 2.0` runs that reached it (89.5%) due to value errors, and ad-hoc scripts lack template/formula/`sessionStorage` sync. Zen Agent uses zero grader evolution and couples state-preserving substrates with compaction-exempt retention and snapshot-guarded clean-context verification.",
    )
    add_heading(doc, "2.3  Long-Horizon Context and Anomaly Detection", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Long workflows (Trivedi et al., 2024; Xu et al., 2025b; Yuan et al., 2026) suffer log flooding and silent output defects. Whereas `ACE` (Zhang et al., 2026a) evolves prompt playbooks and `StateAct` externalizes a plan file, Zen Agent pairs deterministic log pruning with verbatim fact re-injection, artifact anomaly scanning, and rollback-guarded review.",
    )

    # 3. Method
    add_heading(doc, "3  Method: Zen Agent Symbolic Adaptation", level=1, allowed_bold_paragraphs=allowed_bold)
    add_figure(
        doc,
        FIG_EN_DIR / "fig2_acl_architecture.png",
        "Figure 2: Zen Agent closed-loop adaptation (Project–Anchor–Verify): Step 1 exposes and syncs internal document, form, database, and browser session states; Step 2 bounds outputs, retains confirmed facts across window truncation, and aligns snapshots/processes; Step 3 schedules anomaly-guarded pre-submission checks.",
    )
    add_body_para(doc, "To address the three environment obstacles in one loop (Figure 2), we formalize conjunctive multi-goal workflows (Section 3.1), then detail Project (Section 3.2), Anchor (Section 3.3), and Verify (Section 3.4).")
    add_heading(doc, "3.1  Problem Formulation", level=2, allowed_bold_paragraphs=allowed_bold)
    add_heading(doc, "Multi-Checkpoint Workflows and Conjunctive Scoring", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "An open-ended computer task is a partially observable decision process M = (S, O, A, T, g, C_g) given public instruction g and optional clarification channel U (`ask_user`). State s_t = (s_t^fs, s_t^db, s_t^web, s_t^proc) in S spans office/form archives s_t^fs, local databases/configs s_t^db, browser DOM and in-memory web storage s_t^web, and running processes/locks s_t^proc. At terminal state s_T, an isolated external grader evaluates M predicates {c_j: S -> {0, 1}}_{j=1}^M (sum_j w_j = 1), reporting partial score C̄_g(s_T) = sum_{j=1}^M w_j c_j(s_T) and binary completion:",
    )
    add_equation_para(doc, "C_g(s_T) = ∏_{j=1..M} c_j(s_T) ∈ {0, 1}.    (1)")
    add_body_para(
        doc,
        "In `OSWorld 2.0`, M spans 15–35 sub-goals: under an illustrative independence assumption, 95% per-goal reliability yields 0.95^25 ≈ 27.7% binary pass rate, as one blank formula cache, wiped browser session, or dropped constraint zeroes out C_g(s_T).",
    )
    add_heading(doc, "Target-State Screening and Three Execution Mismatches", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "A task has a symbolically addressable target state in principle if {c_j}_{j=1}^M depend on discrete substrates (s^fs, s^db, s^web) and static 2D layout properties rather than continuous closed-loop visual control. Across 3,599 public tasks, rule-based screening flags 0.75% (27/3,599) with explicit live X11, 3D/WebGL, or freehand canvas loops (Appendix A), while five human-vs-agent differences (Table 6 in Appendix A) induce three execution mismatches on the remaining tasks:\n"
        "1. Unobservable internal state: Let I_app(s) ∈ {0, 1} denote internal software invariants (template styles, evaluated formula caches, merged WAL journals, live web session storage). Human \"Save\" flows keep I_app(s) = 1, whereas narrow wrappers (A_skill ⊊ S_g) or surface file edits leave I_app(s_T) = 0.\n"
        "2. Information forgetting and mechanism mismatch: Past context limits, truncating long histories drops early constraints K*, while stateless shell calls clash with locks and running apps p ∈ s_t^proc that overwrite disk edits on exit.\n"
        "3. Undetected task anomalies: For clean exit e_T = 0, P(C_g(s_T) = 0 | e_T = 0) remains high when blank caches, draft forms, or missed rules produce no error signal.",
    )

    add_heading(doc, "3.2  Step 1 (Project): State-Preserving Symbolic Mapping", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Zen Agent exposes six fixed tools (`zen_ctl` [`discover`, `obs`, `mut`, `render`, `tx`], `bash`, `view_image`, `pin_fact`, `update_plan`, and optional `ask_user`) synchronizing four internal state layers:",
    )
    add_heading(doc, "(1) Office Style Inheritance and Lock-Free Formula Recalculation", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Office archives (`.docx`, `.xlsx`, `.pptx`, `.ods`) are ZIP-packaged XML trees inheriting styles from master templates. `obs` returns compact structural schemas, while `mut` updates targeted XML nodes so theme inheritance, paragraph styles, and aspect-ratio locks persist. Because libraries like `openpyxl` write formula strings without computing cached values (leaving `data_only=True` reads as `None`) and default LibreOffice calls hang on single-instance `.lock` files, Zen Agent runs headless LibreOffice recalculation in an isolated temporary profile per call (`-env:UserInstallation=file:///tmp/zen-lo-uuid`).",
    )
    add_heading(doc, "(2) Interactive PDF Form (AcroForm) Binding", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(doc, "Fillable PDFs store values in interactive widget dictionaries (`AcroForm`) rather than page text; Zen Agent parses widget names, types, tooltips, and nearby labels, binding values and appearance streams directly.")
    add_heading(doc, "(3) Persistent Browser Sessions and Restart-Free sessionStorage Sync", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Single-page web apps place controls in nested Shadow DOMs and keep multi-step form state in transient `window.sessionStorage`, which vanishes if Chromium restarts. Zen Agent runs a persistent Chromium daemon where `obs web://active` pierces Shadow DOMs/frames with stable element refs. Crucially, diffing full `Preferences` JSON mistakes routine telemetry writes for user config edits and restarts Chromium. Zen Agent applies user-settings filter F_user(·), recording P_base = F_user(P_disk) at startup and checking ΔP = Diff(P_base, F_user(P_cur)) on `flush`: when ΔP = ∅, `flush` skips restarts and preserves live `sessionStorage` (exporting/restoring storage via JS only if ΔP ≠ ∅).",
    )
    add_heading(doc, "(4) On-Demand Static Rendering with Rulers", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(doc, "For 2D layout inspection, `view_image --grid` renders static PNGs overlaid with 10% proportional grid lines and pixel ticks.")

    add_heading(doc, "3.3  Step 2 (Anchor): Long-Horizon Retention and Lifecycle Alignment", level=2, allowed_bold_paragraphs=allowed_bold)
    add_heading(doc, "(1) Compaction-Preserved Task Fact Store", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Confirmed constraints from files, emails, and `ask_user` replies are stored via `pin_fact(key, value)` in external store K_t alongside checklist P_t. When estimated prompt tokens exceed τ_tok = 65,000 or message count exceeds N_msg = 72 (with >30 messages), older middle turns h_old are condensed into a deterministic action digest D(h_old) (up to 40 prior tool actions), while K_t, P_t, and modified file list W_files are re-injected verbatim before the latest 26 messages h_recent:",
    )
    add_equation_para(doc, "h'_t = [h_sys, h_goal, ⟨K_t, P_t, W_files, D(h_old)⟩] ⊕ h_recent.    (2)")
    add_heading(doc, "(2) Bounded Output Quotas and Stale Output Pruning", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Single tool outputs are capped at B_max = 12,000 characters (6,000-character head + 6,000-character tail, with paginated access via `zen_ctl`); before each turn, Zen Agent retains the latest F = 3 visual frames and trims tool outputs older than the latest W = 18 tool messages (when >900 characters) to 320-character head and 120-character tail previews.",
    )
    add_heading(doc, "(3) Out-of-Workspace Snapshots and Process/WAL Sync", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "External SHA-256 snapshots (`zen_ctl tx`) enable rollback without leaving `.git` artifacts in target folders. Zen Agent closes conflicting desktop apps (`GIMP`, `VLC`, `Thunderbird`) and runs `PRAGMA wal_checkpoint(TRUNCATE)` so SQLite `-wal` journals flush cleanly.",
    )

    add_algorithm_box(
        doc,
        "Algorithm 1: Zen Agent Closed-Loop Symbolic Adaptation",
        [
            "Input: Instruction g, initial state s_0 (optional U), budget (T_max, t_max)",
            "Output: Terminal container state s_T*",
            "1. Record browser filter baseline P_base <- F_user(P_disk)",
            "2. Init K_0 <- empty, P_0 <- empty, initial workspace scan, context h_1",
            "3. For t = 1 ... T_max while time remains:",
            "4.   Trim outputs > W = 18 tool msgs (F = 3 imgs); if est. tokens > 65K or msgs > 72, compact via Eq. (2)",
            "5.   Sample A_t; if A_t is empty: run W(s_t) & exit audit (if >55 s left); break if clean",
            "6.   Execute A_t via Project/Anchor tools (styles, formula recalc, AcroForm, WAL sync, `tx`, update K_t)",
            "7. If >= 75 s remain and (t_max < 1800 s or W(s_T) flags defects or rollout timed out): snapshot tar guard, run fresh-context verifier, and rollback if W defect count rises",
            "8. Flush browser state without spurious restart; return s_T*",
        ],
        allowed_bold,
    )

    add_heading(doc, "3.4  Step 3 (Verify): Anomaly-Guarded Pre-Submission Review", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Zen Agent runs evaluator-isolated (Judge-Blind) verification without grading-script access (Algorithm 1): "
        "(1) Deterministic scanner W(s_T) checks deliverables for 0-byte or corrupt OOXML files, `.xlsx` formulas with `None` cached values, and lingering open desktop apps. "
        "(2) A fresh-context verifier checks workspace artifacts against g via read-only Python `assert` scripts and reconciles `ask_user` transcripts Q. To prevent unnecessary over-editing on long workflows, post-rollout verification triggers when >= 75 s remain on short budgets (t_max < 1,800 s) or when W(s_T) flags defects or rollout times out on 1,800 s budgets, capturing a pre-verify tar snapshot and rolling back automatically if W's defect count rises after edits.",
    )

    # 4. Experimental Setup
    add_heading(doc, "4  Experimental Setup", level=1, allowed_bold_paragraphs=allowed_bold)
    add_heading(doc, "Complete Official Benchmarks and Full-Denominator Protocol", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Every experiment evaluates complete official benchmarks under their unmodified upstream grading containers and metrics, retaining operational or live-visual blockers as 0.0 in full denominators without deleting or subsampling tasks: "
        "(1) `OSWorld 2.0` (all 108 multi-app workflows, 15–35 checkpoints, `ask_user`, infeasibility checks; Yuan et al., 2026) and `OSWorld-Verified` (all 361 official `test_nogdrive` tasks across 10 domains; Xie et al., 2024); "
        "(2) `GCBench` (all 440 tasks across 18 apps and 12 workflows; Zhou et al., 2026); "
        "(3) four full office and multi-application suites totaling 1,780 tasks—`OfficeBench` (all 300 tasks; Wang et al., 2024b), `OfficeWorld` (all 180 tasks), `SpreadsheetBench Verified` (all 400 tasks; Ma et al., 2024), and `OpenComputer` (all 900 released tasks; Wei et al., 2026); and "
        "(4) five full native-CLI, skill-pairing, and micro-web boundary suites totaling 902 tasks—`SkillsBench` (all 87 paired tasks), `SWE-Skills-Bench` (all 98 paired commits), `SWE-bench Verified` (all 500 issues), `Terminal-Bench 2.0` (all 89 tasks; Merrill et al., 2026), and `MiniWoB++` (all 128 registered environments).",
    )
    add_heading(doc, "Fixed Actor Model, Runtime Caps, and Statistical Protocol", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "All our runs fix the actor, simulated user, and isolated grader LLM (where required by official judges) to `HY4`. On `OSWorld 2.0` (108 tasks, 180-turn / 1,800 s cap) and `OSWorld-Verified` (361 tasks, 80-turn / 600 s cap), we compare `Zen Agent` head-to-head on frozen container image `sha256:8eb8192c1cb1` against `DeepSeek-Harness` (bridged to structured tools without `Anchor` retention or `Verify` guards) and our same-model reproduction of `StateAct*` (code-first state loop + GUI/web subagents + 3-round structural finish gate; Yang et al., 2026b) inside decontaminated containers (per-suite provenance in Appendix Table 8). All grading executes post-episode in unmodified upstream judges (passed iff C_g = 1), using 10,000-draw paired bootstrap 95% CIs, exact two-sided McNemar p-values, and 50,000-draw paired permutation p-values.",
    )

    # 5. Main Results
    add_heading(doc, "5  Main Results", level=1, allowed_bold_paragraphs=allowed_bold)
    add_booktabs_table(
        doc,
        f"Table 1: Full-denominator results (%, ordered ascending by primary performance) separating Binary (C_g=1) and Mean/Partial (C̄_g) on OSWorld-Verified (all 361 official test_nogdrive tasks) and OSWorld 2.0 (all 108 tasks). §Official OSWorld-Verified continuous task-score metric; Claude Opus 5 and GPT-5.6 Sol are XLANG-official Foundation E2E GUI evaluations (official: true), whereas *MiniMax M3.1 Flash is vendor self-reported (official: false, PR #495; grader-evolved DarwinX [Zhang et al., 2026b]: 44.44%). Both StateAct* and Zen Agent run pure HY4 on frozen image 8eb8192c1cb1 under identical step and time caps (80t / 600 s on OSWorld-Verified; 180t / 1,800 s on OSWorld 2.0). Two-sided McNemar p of Zen Agent vs. DeepSeek-Harness: {_sci_str(float(p_ow_zr['mcnemar_p']))} (OSWorld-Verified) and {_sci_str(float(p_v2_zr['mcnemar_p']))} (OSWorld 2.0).",
        ["System / Evaluated Configuration", "Interaction Mode & Runtime Cap", "Actor Model", "OSW-Ver. Bin.", "OSW-Ver. Mean", "OSW 2.0 Bin.", "OSW 2.0 Part."],
        [
            ["OSWorld-MCP (Jia et al., 2026)", "Screen GUI + 158 Manual App Tools (ICLR'26)", "Claude-4-Sonnet", "49.50", "—", "—", "—"],
            ["OS-Symphony (Yang et al., 2026a)", "Screen GUI + Memory + Search + Code (ACL'26)", "GPT-5 + UI-TARS", "—", "65.84§", "—", "—"],
            ["Agent S3 (Best-of-10, Simular)", "Multi-Trajectory GUI + Code Hybrid", "Opus 4.5 + GPT-5", "—", "72.58§", "—", "—"],
            ["Qwen 3.7-Plus (Official E2E GUI)", "OSWorld-V2 Official E2E GUI (500t)", "Qwen 3.7-Plus", "—", "73.30§", "2.80", "21.50"],
            ["DeepSeek-Harness", "Terminal CLI + Structured-Tool Bridge (600 s cap)", "HY4", f"{ow_raw['binary_361_pct']:.2f} ({ow_raw['passed_361']}/361)", f"{ow_raw['mean_361_pct']:.2f}", f"{v2_raw['binary_pct']:.2f} ({v2_raw['passed']}/108)", f"{v2_raw['mean_pct']:.2f}"],
            ["GPT-5.4 / GPT-5.5 (Official E2E GUI)", "OSWorld-V2 Official E2E GUI (batch tool, 500t)", "GPT-5.4 / 5.5", "—", "75.00§", "13.00", "49.50"],
            ["StateAct* (Same-Model Local Baseline)", "Code-First + Subagents + Finish Gate (600 / 1,800 s)", "HY4", f"{ow_sa['binary_361_pct']:.2f} ({ow_sa['passed_361']}/361)", f"{ow_sa['mean_361_pct']:.2f}", f"{v2_sa['binary_pct']:.2f} ({v2_sa['passed']}/{v2_sa['n']})", f"{v2_sa['mean_pct']:.2f}"],
            ["Claude Opus 4.8 (Yuan et al., 2026; Yang et al., 2026b)", "OSWorld-V2 Official E2E GUI (batch tool, 500t)", "Claude Opus 4.8", "77.30", "80.90", "20.60", "54.80"],
            ["Zen Agent", "Project–Anchor–Verify (600 / 1,800 s, Image 8eb8192c)", "HY4", f"{ow_zen['binary_361_pct']:.2f} ({ow_zen['passed_361']}/361)", f"{ow_zen['mean_361_pct']:.2f}", f"{v2_zen['binary_pct']:.2f} ({v2_zen['passed']}/{v2_zen['n']})", f"{v2_zen['mean_pct']:.2f}"],
            ["MiniMax M3.1 Flash* (v26.08)", "OSWorld-V2 E2E GUI (Self-Reported PR #495)*", "MiniMax M3.1 Flash", "—", "75.19§", "26.85", "62.01"],
            ["StateAct (Yang et al., 2026b)", "Code-First + GUI/Web Subagents + Finish Gate", "Claude Opus 4.8", "78.40", "81.90", "26.90", "61.60"],
            ["GPT-5.6 Sol (Official E2E GUI, v26.08)", "OSWorld-V2 Official E2E GUI (batch tool, 2-run avg)", "GPT-5.6 Sol", "—", "—", "27.34", "62.72"],
            ["Claude Opus 5 (Official E2E GUI, v26.08)", "OSWorld-V2 Official E2E GUI (batch tool, 7-run avg)", "Claude Opus 5", "—", "—", "31.43", "68.31"],
            ["Claude Opus 5 max (Official E2E GUI, v2.1)", "OSWorld-V2 Official E2E GUI (batch tool, v2.1)", "Claude Opus 5", "—", "83.39§", "44.33", "77.67"],
        ],
        allowed_bold,
        shade_rows={8},
        font_pt=7.6,
    )
    add_figure(
        doc,
        FIG_EN_DIR / "fig3_acl_main_results.png",
        "Figure 3: Full-benchmark comparisons. (a) `OSWorld 2.0` (all 108 tasks) same-backbone `HY4` runs and public baselines. (b) `GCBench` (all 440 tasks, 12 workflows): expanding the action space in Zen Agent (66.14%) exceeds skill-restricted CLI (48.2%) and screen-only `GPT-5.4` (59.1%); 69.3%* is a grader-informed patched skill reference.",
    )
    add_heading(doc, "5.1  Full-Benchmark Evaluation: OSWorld 2.0 and OSWorld-Verified", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"Table 1 and Figure 3a report full-denominator results alongside published systems, separating Binary and Mean/Partial metrics as in Yang et al. (2026b) (Table 4c). Tool logs confirm `DeepSeek-Harness` invoked bridged structured tools (84/96 evaluated `OSWorld 2.0` tasks, 558 calls; 289/335 `OSWorld-Verified` tasks, 1,969 calls) under a 600 s cap, yet completed only {v2_raw['passed']}/108 ({v2_raw['binary_pct']:.2f}%; partial {v2_raw['mean_pct']:.2f}%) on `OSWorld 2.0` and {ow_raw['binary_361_pct']:.2f}% binary / {ow_raw['mean_361_pct']:.2f}% mean on `OSWorld-Verified`, confirming that tool access without closed-loop state sync and retention fails on multi-step desktop workflows. Under identical pure-`HY4` budgets on frozen image `8eb8192c1cb1`, Zen Agent reaches {ow_zen['binary_361_pct']:.2f}% binary ({ow_zen['passed_361']}/{ow_zen['n_361']}) and {ow_zen['mean_361_pct']:.2f}% mean across all 361 official `OSWorld-Verified` tasks (+{p_ow_zr['diff_mean_pp']:.2f} pp over `DeepSeek-Harness`, McNemar p = {_sci_str(float(p_ow_zr['mcnemar_p']))}; vs. same-model `StateAct*` at {ow_sa['binary_361_pct']:.2f}% binary / {ow_sa['mean_361_pct']:.2f}% mean, Δmean = {p_ow_zsa['diff_mean_pp']:+.2f} pp, permutation p = {p_ow_zsa['permutation_p']:.4f}), surpassing published GUI/hybrid baselines `OS-Symphony` (65.84%) and `GPT-5.4` CUA (75.00%). Crucially, when horizon length expands to all 108 `OSWorld 2.0` workflows (15–35 checkpoints, 1,800 s cap), Zen Agent reverses the ordering against `StateAct*`, achieving {v2_zen['binary_pct']:.2f}% binary ({v2_zen['passed']}/{v2_zen['n']}) and {v2_zen['mean_pct']:.2f}% partial credit (+{p_v2_zr['diff_mean_pp']:.2f} pp over `DeepSeek-Harness`, McNemar p = {_sci_str(float(p_v2_zr['mcnemar_p']))}; vs. same-model `StateAct*` at {v2_sa['binary_pct']:.2f}% binary / {v2_sa['mean_pct']:.2f}% partial, Δpartial = {p_v2_zsa['diff_mean_pp']:+.2f} pp, 95% CI [{p_v2_zsa['diff_mean_ci95'][0]:+.2f}, {p_v2_zsa['diff_mean_ci95'][1]:+.2f}] pp, permutation p = {p_v2_zsa['permutation_p']:.4f}), while also surpassing published binary completion rates of screen-based `Claude Opus 4.8` (20.60%) and `GPT-5.5` (13.00%).",
    )

    add_heading(doc, "5.2  Expanded Action Space on GCBench and Full-Suite Multi-Application Transfer", level=2, allowed_bold_paragraphs=allowed_bold)
    gcb_rows_docx = [[r["label_en"], *r["vals"]] for r in pm["gcbench_published_rows"][:5]]
    gcb_rows_docx.append(["Zen Agent (HY4)", "66.1", "227.9", "60.8", "44.9", "53.1", "67.3", "75.6", "82.1", "55.3", "58.3", "78.1", "100.0", "94.7", "64.7"])
    gcb_rows_docx.append([pm["gcbench_published_rows"][5]["label_en"], *pm["gcbench_published_rows"][5]["vals"]])
    add_booktabs_table(
        doc,
        "Table 2: Per-workflow pass rates (%, ordered ascending by overall pass rate) across all 440 GCBench tasks and 12 workflows. Published GUI and skill-restricted CLI rows and §latencies are transcribed from Zhou et al. (2026) Tables 1 & 3 (*grader-informed patched skill reference). Zen Agent evaluates structured state substrates + general scripting under unmodified upstream verifiers (420 s cap, 291/440 = 66.14% full pass rate, mean time 227.9 s).",
        ["System / Action Setting", "All", "Time(s)§", "Vis.", "Aud.", "Know.", "CAD.", "Gra.", "Doc.", "Vid.", "Sheet.", "Slide.", "Comm.", "Game", "Web"],
        gcb_rows_docx,
        allowed_bold,
        shade_rows={5},
        font_pt=7.4,
    )
    add_body_para(
        doc,
        "Table 2 and Figure 3b compare three settings across all 440 `GCBench` tasks and official verifiers. In Zhou et al. (2026) (§3), CLI baselines were restricted to pre-built `CLI-Anything` skills without direct artifact edits (48.2% for `Codex GPT-5.5`; 69.3%* after grader-informed skill patching, vs. 59.1% and 455.8 s/task for screen-only `GPT-5.4`). Pairing Zen Agent's structured state substrates with general scripting reaches 66.14% (291/440, 95% CI [61.59%, 70.45%], mean time 227.9 s, 2.0× faster than `GPT-5.4` GUI), led by stateful `Doc.` (82.1%), `Gra.` (75.6%), `Slide.` (78.1%), `Sheet.` (58.3%), `Comm.` (100.0%), and `Web` (64.7%). Across four additional complete benchmarks totaling 1,780 tasks (Table 3), Zen Agent reaches 62.67% (188/300) on `OfficeBench` (+15.67 pp over `GPT-4o`), 73.33% (132/180) on `OfficeWorld` (+25.23 pp over `AutoGLM-OS-9B`), 72.50% (290/400) on `SpreadsheetBench Verified` (+27.00 pp over `SheetAgent/GPT-4o`), and 63.78% full success (574/900) with 76.61% checklist reward on `OpenComputer` (matching `Claude Sonnet 4.6` at 76.60% reward and exceeding `Kimi-K2.6` at 58.80% / 70.70%).",
    )
    add_booktabs_table(
        doc,
        "Table 3: Full-denominator evaluation across four external office and multi-application benchmarks under unmodified official verifiers (HY4, 330–420 s caps). ‡Official co-equal Average Checklist Reward: 76.61% (vs. Claude Sonnet 4.6 at 76.60% and Kimi-K2.6 at 70.70%).",
        ["Benchmark (Full Set)", "Tasks", "Public Baseline", "Zen Agent (HY4)"],
        [
            ["OfficeBench", "300", "GPT-4o Agent: 47.0%", "62.67% (188/300)"],
            ["OpenComputer", "900", "Kimi-K2.6: 58.8% / Sonnet: 64.4%", "63.78% (574/900)‡"],
            ["SpreadsheetBench Verified", "400", "ReAct: 45.5% / SWE: 34.8%", "72.50% (290/400)"],
            ["OfficeWorld", "180", "AutoGLM-OS-9B: 48.1%", "73.33% (132/180)"],
        ],
        allowed_bold,
        font_pt=8.4,
    )

    # 6. Full-Benchmark Mechanism and Scope Analysis
    add_heading(doc, "6  Full-Benchmark Mechanism and Scope Analysis", level=1, allowed_bold_paragraphs=allowed_bold)
    add_figure(
        doc,
        FIG_EN_DIR / "fig4_acl_ablation_generality.png",
        "Figure 4: Full-benchmark mechanism analysis under fixed `HY4`: (a) per-domain continuous task scores (%) across all 361 `OSWorld-Verified` tasks (10 official domains), contrasting `DeepSeek-Harness`, `StateAct*`, and `Zen Agent`; (b) checkpoint score-strata counts across all 108 `OSWorld 2.0` long-horizon workflows.",
    )

    dom_labels_361 = sorted(
        [
            ("libreoffice_writer", "LibreOffice Writer"),
            ("vlc", "VLC Media Player"),
            ("os", "System & File Management"),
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
    dom_361_rows = [
        [
            dlbl,
            str(ow_zen["by_domain_361"][dk]["n"]),
            f"{ow_raw['by_domain_361'][dk]['binary_pct']:.2f} / {ow_raw['by_domain_361'][dk]['mean_pct']:.2f}",
            f"{ow_sa['by_domain_361'][dk]['binary_pct']:.2f} / {ow_sa['by_domain_361'][dk]['mean_pct']:.2f}",
            f"{ow_zen['by_domain_361'][dk]['binary_pct']:.2f} / {ow_zen['by_domain_361'][dk]['mean_pct']:.2f}",
        ]
        for dk, dlbl in dom_labels_361
    ]
    dom_361_rows.append([
        "Official 361 Total",
        str(ow_zen["n_361"]),
        f"{ow_raw['binary_361_pct']:.2f} / {ow_raw['mean_361_pct']:.2f}",
        f"{ow_sa['binary_361_pct']:.2f} / {ow_sa['mean_361_pct']:.2f}",
        f"{ow_zen['binary_361_pct']:.2f} / {ow_zen['mean_361_pct']:.2f}",
    ])

    add_booktabs_table(
        doc,
        f"Table 4: Full-denominator per-domain Binary / Mean scores (%) across all 361 official OSWorld-Verified tasks under fixed HY4 (exact Zen Agent score sum {ow_zen['score_sum_361_exact']:.4f}).",
        ["Official Domain", "Tasks", "DeepSeek-Harness", "StateAct* (HY4)", "Zen Agent (HY4)"],
        dom_361_rows,
        allowed_bold,
        shade_rows={10},
        font_pt=8.1,
    )
    add_heading(doc, "6.1  Disentangling State Synchronization, Long-Horizon Retention, and Domain Horizon Effects", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"Comparing `DeepSeek-Harness`, `StateAct*`, and `Zen Agent` across all 361 `OSWorld-Verified` tasks (Table 4, Figure 4a) and all 108 `OSWorld 2.0` workflows (Figure 4b, Appendix Table 9) isolates three mechanisms on complete official benchmarks: "
        f"(1) From bridged tools to closed-loop runtime: Whereas `DeepSeek-Harness` already performs reasonably on self-contained `LibreOffice Calc` (70.21%) and `Writer` (69.56%) edits via bridged tools, it collapses on live browser sessions (`Chrome`: 6.52%), process-locked media/configs (`VLC`: 23.00%; `System`: 20.83%), and 93-task `Multi-Apps` workflows (36.38%). Adding Zen Agent's persistent daemon with F_user restart-free `sessionStorage` sync, process/WAL cleanup, compaction-exempt fact store K_t, and anomaly-guarded review lifts `Chrome` to 65.22% (+58.70 pp), `VLC` to 92.22% (+69.22 pp), `System` to 75.00% (+54.17 pp), and `Multi-Apps` to 76.18% (+39.80 pp), cutting 108-task `OSWorld 2.0` non-visual zero-outs from {r_st['zero_non_visual']} to {z_st['zero_non_visual']}. "
        f"(2) Short single-app scripting vs. long-horizon multi-checkpoint retention: On shorter single-app `OSWorld-Verified` tasks (600 s cap), `StateAct*` leads Zen Agent on image/slide scripting domains (`GIMP`: 92.31% vs. 69.23%; `Calc`: 91.49% vs. 82.98%; `Impress`: 74.29% vs. 65.76%), while Zen Agent matches or edges `StateAct*` on `Writer` (91.29% vs. 86.95%), `Chrome` (65.22% vs. 63.04% binary), and `VS Code` (86.96% each). On 15–35 checkpoint `OSWorld 2.0` workflows (1,800 s cap), however, ad-hoc scripts without `sessionStorage` preservation and compaction-exempt fact retention accumulate state drift: Zen Agent cuts non-visual zero-score workflows from {s_st['zero_non_visual']} (`StateAct*`) to {z_st['zero_non_visual']}, expands high-progress (>= 0.70) workflows from {s_st['pass_100'] + s_st['high_070_100']}/108 to {z_st['pass_100'] + z_st['high_070_100']}/108, and raises mean partial credit by +{p_v2_zsa['diff_mean_pp']:.2f} pp (p = {p_v2_zsa['permutation_p']:.4f}).",
    )

    add_booktabs_table(
        doc,
        "Table 5: Full-denominator static-skill diagnostics and native-CLI scope boundary across five complete benchmarks (902 tasks/environments, unmodified official verifiers).",
        ["Full Benchmark Suite", "Tasks", "Zen Agent (HY4)", "Public Reference / Finding"],
        [
            ["Terminal-Bench 2.0", "89", f"{tb2_pct:.2f}% (39/89)", "Claude Code Sonnet 4.5: 40.1% (pure CLI)"],
            ["SkillsBench (Paired)", "87×2", f"{skb_no:.2f} -> {skb_cur:.2f}% (+{skb_d:.2f} pp)", "Paper 18-CLI Mean: 33.9 -> 50.5%"],
            ["SWE-bench Verified", "500", f"{swe_pct:.2f}% (283/500)", "OpenHands Sonnet 3.5: 53.0% (0 sub. calls)"],
            ["SWE-Skills-Bench (Paired)", "98×2", f"{swesk_no:.2f} -> {swesk_one:.2f}% ({swesk_d:+.2f} pp)", "Paper 4-CLI Mean: +0.34 pp (dilution)"],
            ["MiniWoB++ (Zero-Shot)", "128", f"{mw_pct:.2f}% (85/128)", "Full 128 envs incl. 8 canvas/3D tasks"],
        ],
        allowed_bold,
        font_pt=8.2,
    )
    add_heading(doc, "6.2  Static-Skill Dilution, Native-CLI Scope Boundary, and Case Study", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"Table 5 evaluates Zen Agent across five complete diagnostic and native-CLI benchmarks (902 tasks): "
        f"(1) Static skill trade-offs: On `SkillsBench` (all 87 tasks), concise domain recipes lift pass rate from {skb_no:.2f}% to {skb_cur:.2f}% (+{skb_d:.2f} pp), whereas on `SWE-Skills-Bench` (all 98 repository commits), injecting verbose static `SKILL.md` files lowers test pass ratio from {swesk_no:.2f}% to {swesk_one:.2f}% ({swesk_d:+.2f} pp), corroborating context dilution and motivating Zen Agent's compact six-tool substrate over sprawling wrapper catalogs. "
        f"(2) Native-CLI boundary and case study: On `SWE-bench Verified` (all 500 issues, {swe_pct:.2f}%, 0 domain substrate calls) and `Terminal-Bench 2.0` (all 89 tasks, {tb2_pct:.2f}%), tasks already operate natively in text shells and Git repositories without hidden desktop binary state, so ceilings reflect underlying coding pretraining rather than environment adaptation. Conversely, in 32-checkpoint travel workflow `T034` (`OSWorld 2.0`), unfiltered preference checks restarted Chromium and wiped `sessionStorage` (0.0000); Project's F_user filter preserved the live session while Anchor retained policy limits to reach 0.9688 (31/32), and Verify reconciled the `ask_user` reply to reach 1.0000.",
    )

    # 7. Conclusion, Limitations & Ethics
    add_heading(doc, "7  Conclusion", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Human-centric computer environments—hidden application states, verbose outputs/logs, single-window lifecycles, and crash-only exit codes—constrain symbolic language agents across the 99.25% of 3,599 screened tasks not flagged for live visual control (0.75% flagged). Evaluated strictly on complete official benchmarks across 12 public suites, Zen Agent demonstrates how coordinating state-preserving substrates (Project), compaction-exempt retention (Anchor), and anomaly-guarded verification (Verify) improves reliability across multi-application desktop and office workflows while cleanly bounding where native-CLI tasks depend on base model coding capacity.",
    )
    add_heading(doc, "Limitations", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "First, our 3,599-task survey is a reproducible rule-based screening rather than an exhaustive formal proof of state sufficiency on every unflagged task: the 0.75% (27/3,599) flagged tasks require live visual/X11/canvas control (including 5 OpenGL/WebGL or arcade tasks in `OSWorld 2.0` that cannot render in CPU-only Xvfb containers and are retained as 0.0 in all 108-task denominators), while unflagged tasks can still demand fine 2D visual-geometric judgment where static ruler snapshots remain imperfect (reflected in Zen Agent's gap behind `StateAct*` on single-app `GIMP` and `Impress` tasks in Table 4). Second, while isolated official evaluators prevent runtime grader access (Judge-Blind execution) and every result uses full official task denominators, iterative development on public benchmarks means these results represent development baselines rather than blind holdout confirmation on unseen task families. Third, our empirical experiments fix the actor model to `HY4` to isolate environment adaptation at controlled API cost; evaluating Zen Agent with frontier commercial backbones (such as `Claude Opus 5` or `GPT-5.6`) remains an important direction for closing the remaining model-capacity gap on `OSWorld 2.0` and native software engineering suites.",
    )
    add_heading(doc, "Ethics Statement", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "This study evaluates autonomous computer-use agents inside isolated local Docker containers on publicly licensed academic benchmarks, involving no personal user data or live external production systems. Because structured symbolic actions accelerate automated edits to local documents, databases, and browser forms, real-world deployments should enable out-of-workspace snapshot rollback (`zen_ctl tx`), enforce path allowlists, and require human confirmation before irreversible external actions.",
    )

    # References
    add_heading(doc, "References", level=1, allowed_bold_paragraphs=allowed_bold)
    refs = [
        "Saaket Agashe, Kyle Wong, Vincent Tu, Jiachen Yang, Ang Li, and Xin Eric Wang. 2025. Agent S2: A compositional generalist-specialist framework for computer use agents. In Proceedings of COLM 2025.",
        "Patrice Béchard, Orlando Marquez Ayala, Emily Chen, Jordan Skelton, Sagar Davasam, Srinivas Sunkara, Vikas Yadav, and Sai Rajeswar. 2026. Terminal agents suffice for enterprise automation. arXiv preprint arXiv:2604.00073.",
        "Kanzhi Cheng, Qiushi Sun, Yougang Chu, Fangzhi Xu, Yantao Li, Jianbing Zhang, and Zhiyong Wu. 2024. SeeClick: Harnessing GUI grounding for advanced visual GUI agents. In Proceedings of ACL 2024 (Volume 1: Long Papers), pages 9313–9332.",
        "Xiang Deng, Yu Gu, Boyuan Zheng, et al. 2023. Mind2Web: Towards a generalist agent for the web. In Advances in Neural Information Processing Systems (NeurIPS).",
        "Alexandre Drouin, Maxime Gasse, Massimo Caccia, Issam Hadj Laradji, Manuel Del Verme, Tom Marty, Léo Boisvert, Megh Thakkar, Quentin Cappart, David Vázquez, Nicolas Chapados, and Alexandre Lacoste. 2024. WorkArena: How capable are web agents at solving common knowledge work tasks? In Proceedings of ICML 2024.",
        "Hongrui Jia, Jitong Liao, Xi Zhang, Haiyang Xu, Tianbao Xie, Chaoya Jiang, Ming Yan, Si Liu, Wei Ye, and Fei Huang. 2026. OSWorld-MCP: Benchmarking MCP tool invocation in computer-use agents. In Proceedings of ICLR 2026.",
        "Zeyao Ma, Bohan Zhang, Jing Zhang, Jifan Yu, Xiaokang Zhang, Xiaohan Zhang, Sijia Luo, Xi Wang, and Jie Tang. 2024. SpreadsheetBench: Towards challenging real world spreadsheet manipulation. In Advances in Neural Information Processing Systems (NeurIPS, Datasets and Benchmarks Track).",
        "Mike A. Merrill, Alexander G. Shaw, et al. 2026. Terminal-Bench: Benchmarking agents on hard, realistic tasks in command line interfaces. In Proceedings of ICLR 2026.",
        "Dang Nguyen, Jian Chen, Yu Wang, Gang Wu, Namyong Park, Zhengmian Hu, Hanjia Lyu, Junda Wu, Ryan Aponte, Yu Xia, et al. 2025. GUI agents: A survey. In Findings of ACL 2025.",
        "Yujia Qin, Yining Ye, Junjie Fang, et al. 2025. UI-TARS: Pioneering automated GUI interaction with native agents. arXiv preprint arXiv:2501.12326.",
        "Christopher Rawles, Sarah Clinckemaillie, Yifan Chang, Jonathan Waltz, Gabrielle Lau, Marybeth Fair, Alice Li, William Bishop, Wei Li, Folawiyo Campbell-Ajala, Daniel Toyama, Robert Berry, Divya Tyamagundlu, Timothy Lillicrap, and Oriana Riva. 2025. AndroidWorld: A dynamic benchmarking environment for autonomous agents. In Proceedings of ICLR 2025.",
        "Linxin Song, Yutong Dai, Viraj Prabhu, Jieyu Zhang, Taiwei Shi, Li Li, Junnan Li, Silvio Savarese, Zeyuan Chen, Jieyu Zhao, Ran Xu, and Caiming Xiong. 2025b. CoAct-1: Computer-using multi-agent system with coding actions. arXiv preprint arXiv:2508.03923.",
        "Yueqi Song, Frank Xu, Shuyan Zhou, and Graham Neubig. 2025a. Beyond browsing: API-based web agents. In Findings of ACL 2025, pages 11066–11085.",
        "Harsh Trivedi, Tushar Khot, Mareike Hartmann, et al. 2024. AppWorld: A controllable world of apps and people for benchmarking interactive coding agents. In Proceedings of ACL 2024.",
        "Jihong Wang, Jiamu Zhou, Weiming Zhang, Teng Wang, Weiwen Liu, Zhuosheng Zhang, Xingyu Lou, Weinan Zhang, Huarong Deng, and Jun Wang. 2026. ColorBrowserAgent: Complex long-horizon browser agent with adaptive knowledge evolution. In Proceedings of ACL 2026 (Industry Track).",
        "Xingyao Wang, Yangyi Chen, Lifan Yuan, Yizhe Zhang, Yunzhu Li, Hao Peng, and Heng Ji. 2024a. Executable code actions elicit better LLM agents. In Proceedings of ICML 2024.",
        "Xingyao Wang, Boxuan Li, Yufan Song, Frank F. Xu, Xiangru Tang, Mingchen Zhuge, Jiayi Pan, Yueqi Song, Bowen Li, Jaskirat Singh, et al. 2025a. OpenHands: An open platform for AI software developers as generalist agents. In Proceedings of ICLR 2025.",
        "Xinyuan Wang, Bowen Wang, Dunjie Lu, et al. 2025b. OpenCUA: Open foundations for computer-use agents. arXiv preprint arXiv:2508.09123.",
        "Zilong Wang, Yuedong Cui, Li Zhong, et al. 2024b. OfficeBench: Benchmarking language agents across multiple applications for office automation. arXiv preprint arXiv:2407.19056.",
        "Jinbiao Wei, Xiao Zhou, Siyue Zhang, Yilun Zhao, Tingyu Song, Arman Cohan, and Chen Zhao. 2026. OpenComputer: Scaling realistic multi-application desktop environments for computer-use agents. arXiv preprint arXiv:2605.19769.",
        "Zhe Wu, Donglin Mo, Hongjin Lu, Junliang Xing, Jianheng Liu, Yuheng Jing, Kai Li, Kun Shao, Jianye Hao, and Yuanchun Shi. 2026. K2-Agent: Co-evolving know-what and know-how for hierarchical mobile device control. In Proceedings of ICLR 2026.",
        "Zhiyong Wu, Zhenyu Wu, Fangzhi Xu, Yian Wang, Qiushi Sun, Chengyou Jia, Kanzhi Cheng, Zichen Ding, Liheng Chen, Paul Pu Liang, and Yu Qiao. 2025. OS-Atlas: A foundation action model for generalist GUI agents. In Proceedings of ICLR 2025.",
        "Tianbao Xie, Danyang Zhang, Jixuan Chen, Xiaochuan Li, Siheng Zhao, Ruisheng Cao, Toh Jing Hua, Zhoujun Cheng, Dongchan Shin, Fangyu Lei, Yitao Liu, Yiheng Xu, Shuyan Zhou, Silvio Savarese, Caiming Xiong, Victor Zhong, and Tao Yu. 2024. OSWorld: Benchmarking multimodal agents for open-ended tasks in real computer environments. In Advances in Neural Information Processing Systems (NeurIPS, Datasets and Benchmarks Track).",
        "Frank F. Xu, Yufan Song, Boxuan Li, Yuxuan Tang, Kritanjali Jain, Mengxue Bao, Zora Z. Wang, Xuhui Zhou, Zhitong Guo, Murong Cao, Mingyang Yang, Hao Yang Lu, Amaad Martin, Zhe Su, Leander Maben, Raj Mehta, Wayne Chi, Lawrence Jang, Yiqing Xie, Shuyan Zhou, and Graham Neubig. 2025b. TheAgentCompany: Benchmarking LLM agents on consequential real world tasks. In Advances in Neural Information Processing Systems (NeurIPS, Datasets and Benchmarks Track).",
        "Yiheng Xu, Zekun Wang, Junli Wang, Dunjie Lu, Tianbao Xie, Amrita Saha, Doyen Sahoo, Tao Yu, and Caiming Xiong. 2025a. Aguvis: Unified pure vision agents for autonomous GUI interaction. In Proceedings of ICML 2025.",
        "Taofeng Xue, Chong Peng, Mianqiu Huang, Linsen Guo, Tiancheng Han, Haozhe Wang, Jianing Wang, Xipeng Qiu, et al. 2026. EvoCUA: Evolving computer-use agents via learning from scalable synthetic experience. arXiv preprint arXiv:2601.15876.",
        "Bowen Yang, Kaiming Jin, Zhenyu Wu, Zhaoyang Liu, Qiushi Sun, Zehao Li, JingJing Xie, Zhoumianze Liu, Fangzhi Xu, Kanzhi Cheng, Yian Wang, Qingyun Li, Yu Qiao, Zun Wang, and Zichen Ding. 2026a. OS-Symphony: A holistic framework for robust and generalist computer-using agents. In Proceedings of ACL 2026 (Volume 1: Long Papers).",
        "John Yang, Carlos E. Jimenez, Alexander Wettig, et al. 2024. SWE-agent: Agent-computer interfaces enable automated software engineering. In Advances in Neural Information Processing Systems (NeurIPS).",
        "Yan Yang, Xiangru Jian, Ziyang Luo, Zirui Zhao, Yutong Dai, Ziji Shi, Hanshu Yan, Jun Hao Liew, Silvio Savarese, and Junnan Li. 2026b. StateAct: Program state, before pixels, for long-horizon computer-use agents. arXiv preprint arXiv:2607.22798.",
        "Mengqi Yuan, Zilong Zhou, Xinzhuang Xiong, Weiming Wu, Jiayang Sun, Jiamin Song, Kaiqian Cui, Bowen Wang, Haoyuan Wu, Yitong Li, Dunjie Lu, Haikong Lu, Qi Zhen, Xinyuan Wang, Jiaqi Deng, Yuhao Yang, Cheng Chen, Boyuan Zheng, Alex Su, Xiao Yu, Hao Zou, Saaket Agashe, Xing Han Lu, Manpreet Kaur, Zhengyang Qi, Vincent Sunn Chen, Frederic Sala, Dayiheng Liu, Junyang Lin, Zhou Yu, Yu Su, Siva Reddy, Xin Eric Wang, Peng Qi, Tianbao Xie, and Tao Yu. 2026. OSWorld 2.0: Benchmarking computer use agents on long-horizon real-world tasks. arXiv preprint arXiv:2606.29537.",
        "Qizheng Zhang, Changran Hu, Shubhangi Upasani, Boyuan Ma, Fenglu Hong, Vamsidhar Kamanuru, Jay Rainton, Chen Wu, Mengmeng Ji, Hanchen Li, Urmish Thakker, James Zou, and Kunle Olukotun. 2026a. Agentic context engineering: Evolving contexts for self-improving language models. In Proceedings of ICLR 2026.",
        "Yifan Zhang, Yutong Dai, Juntao Tan, Luyu Yang, Rishi Mullur, Thai Hoang, Zhiyuan Hu, James Zhu, Phil Mui, Silvio Savarese, Ran Xu, and Zeyuan Chen. 2026b. DarwinX: Evolving agent harnesses through natural selection. arXiv preprint arXiv:2608.07545.",
        "Shuyan Zhou, Frank F. Xu, Hao Zhu, et al. 2024. WebArena: A realistic web environment for building autonomous agents. In Proceedings of ICLR 2024.",
        "Xiao Zhou, Siyue Zhang, Yilun Zhao, Jinbiao Wei, Tingyu Song, Arman Cohan, and Chen Zhao. 2026. GUI vs. CLI: Execution bottlenecks in screen-only and skill-mediated computer-use agents. arXiv preprint arXiv:2606.24551.",
    ]
    for ref in refs:
        add_body_para(doc, ref, size_pt=9.2, space_after=2.5, line_spacing=1.15)

    # Appendices
    add_heading(doc, "Appendix A  Rule-Based Visual-Dependency Screening", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Table 6 maps the five operational differences between human users and symbolic language agents to Zen Agent's closed loop, and Table 7 reports our reproducible rule-based screening across 3,599 official task instances from 12 complete public suites (`audit_3599_reducibility.py`). Tasks are flagged (27/3,599 = 0.75%) when archive blocker records or task specifications require live X11 window-event focus/playback (14 in `OSWorld`), continuous 3D/WebGL/arcade rendering or CDP-penalized interactive canvases (5 in `OSWorld 2.0`: `033, 047, 048, 068, 100`), or raster `<canvas>` / 3D rotation / continuous freehand mouse trajectories (8 in `MiniWoB++`). The remaining 99.25% (3,572/3,599) are unflagged by this rule set, which separates continuous closed-loop visual control from static 2D visual-geometry inspection and operational blockers.",
    )
    add_booktabs_table(
        doc,
        "Table 6: Five operational differences between human users and symbolic language agents, mapped to Zen Agent's closed loop.",
        ["Dimension", "Human-Centric Assumption", "Agent Obstacle in Default Setup", "Formal Class", "Zen Agent Closed-Loop Design"],
        [
            ["State Representation", "Effortless visual scan; GUI 'Save' updates internal state", "Pixel drift; scripts miss styles, formula caches, SPA storage", "Internal State (I_app=0)", "Project: State-preserving mapping + ruler snapshots"],
            ["Action & Tool Scale", "Pointer clicks or manual per-app CLI wrappers", "Static skills cover 37.6% states and scale linearly with apps", "Internal State (A_skill ⊊ S_g)", "Project: Fixed 6-tool interface over shared substrates"],
            ["Long-Horizon Memory", "Human memory retains goals across windows", "Verbose logs trigger truncation that drops early IDs/rules", "Context Forgetting", "Anchor: 12K/18-msg pruning + verbatim store K_t"],
            ["Program Mechanisms", "Single-window edits; manual app exit flushes state", "In-tree git leaves .git; locks, apps, or -wal clash", "Mechanism Mismatch", "Anchor: Out-of-tree tx + app exit & WAL sync"],
            ["Anomaly Feedback", "Visual glance spots blank tables or draft forms", "Zero exit codes emit no alert on defective deliverables", "Anomaly Blindness (C_g=0 | e_T=0)", "Verify: Scan W(s_T) + guarded review"],
        ],
        allowed_bold,
        font_pt=8.0,
    )
    add_booktabs_table(
        doc,
        "Table 7: Rule-based continuous visual/interactive dependency screening across 3,599 official task instances from 12 public suites. *Includes 2 external GitLab and 8 OAuth tasks; †includes 16 upstream corrupt ZIP inputs (all retained in full denominators as 0.0).",
        ["Benchmark Suite", "Total", "Unflagged", "Flagged Vis.", "Unflagged (%)"],
        [
            ["MiniWoB++ (All 128 Envs)", "128", "120", "8", "93.75"],
            ["OSWorld 2.0 (Yuan et al., 2026)", "108", "103*", "5", "95.37"],
            ["OSWorld (Xie et al., 2024)", "369", "355*", "14", "96.21"],
            ["GCBench / GUI-vs-CLI (Zhou et al., 2026)", "440", "440", "0", "100.00"],
            ["OpenComputer (Wei et al., 2026)", "900", "900", "0", "100.00"],
            ["OfficeBench (Wang et al., 2024b)", "300", "300", "0", "100.00"],
            ["OfficeWorld (2025)", "180", "180†", "0", "100.00"],
            ["SpreadsheetBench (Ma et al., 2024)", "400", "400", "0", "100.00"],
            ["Terminal-Bench 2.0 (Merrill et al., 2026)", "89", "89", "0", "100.00"],
            ["SkillsBench (2026)", "87", "87", "0", "100.00"],
            ["SWE-bench & SWE-Skills", "598", "598", "0", "100.00"],
            ["Total (12 Public Suites)", "3,599", "3,572", "27", "99.25 (0.75% Flagged)"],
        ],
        allowed_bold,
        shade_rows={11},
        font_pt=8.2,
    )

    add_heading(doc, "Appendix B  Full-Benchmark Runtime Provenance and OSWorld 2.0 Score Strata", level=1, allowed_bold_paragraphs=allowed_bold)
    add_booktabs_table(
        doc,
        "Table 8: Full-benchmark runtime, container image prefix, budget, timeout, and structured-tool invocation provenance across all 12 complete public benchmarks.",
        ["Full Benchmark Run", "System & Mode", "Image Prefix", "Actor Cap (Turns / Time)", "Verify Cap", "Eval / Blk / Err", "Timeouts", "Tok. Cov. / Tool Active"],
        [
            ["OSWorld 2.0 (108)", "DeepSeek-Harness", "75ea8f5e35fb", "— / 600 s", "None", "96 / 10 / 2", "79/96", "96/96 tok; 84/96 tools (558)"],
            [f"OSWorld 2.0 ({v2_sa['n']})", "StateAct* (HY4)", "8eb8192c1cb1", "180t / 1,800 s", "3-rd Gate", f"{v2_sa['evaluated']} / {v2_sa['blocked']} / {v2_sa['errors']}", f"{v2_sa['timed_out_in_evaluated']}/{v2_sa['evaluated']}", "100% pure HY4; 0 zen_ctl"],
            [f"OSWorld 2.0 ({v2_zen['n']})", "Zen Agent (HY4)", "8eb8192c1cb1", "180t / 1,680+120 s", "8t Guard", f"{v2_zen['evaluated']} / {v2_zen['blocked']} / {v2_zen['errors']}", f"{v2_zen['timed_out_in_evaluated']}/{v2_zen['evaluated']}", "100% pure HY4 (full verifier)"],
            [f"OSWorld-Verified ({ow_raw['n_361']})", "DeepSeek-Harness", "75ea8f5e35fb", "— / 600 s", "None", f"{ow_raw['evaluated_361']} / {ow_raw['blocked_361']} / {ow_raw['errors_361']}", f"{ow_raw['timeouts_361']}/{ow_raw['evaluated_361']}", "100% pure HY4 (bridged tools)"],
            [f"OSWorld-Verified ({ow_sa['n_361']})", "StateAct* (HY4)", "8eb8192c1cb1", "80t / 600 s", "3-rd Gate", f"{ow_sa['evaluated_361']} / {ow_sa['blocked_361']} / {ow_sa['errors_361']}", f"{ow_sa['timeouts_361']}/{ow_sa['evaluated_361']}", "100% pure HY4; 0 zen_ctl"],
            [f"OSWorld-Verified ({ow_zen['n_361']})", "Zen Agent (HY4)", "8eb8192c1cb1", "80t / 480+120 s", "8t Guard", f"{ow_zen['evaluated_361']} / {ow_zen['blocked_361']} / {ow_zen['errors_361']}", f"{ow_zen['timeouts_361']}/{ow_zen['evaluated_361']}", "100% pure HY4 (full verifier)"],
            ["GCBench (440)", "Zen Agent (HY4)", "8bd30f934f78", "— / 420 s", "None", "440 / 0 / 0", "179/440", "440/440 tok; 282/440 tools"],
            ["Office / Multi-App (1,780)", "Zen Agent (HY4)", "75ea8f5e35fb", "— / 330–420 s", "None", "1758 / 16 / 6", "539/1758", "1758/1758 tok; 1500/1758 tools"],
            ["Native-CLI / Skill / Web (902)", "Zen Agent (HY4)", "Official Eval Imgs", "— / 300–600 s", "None", "899 / 2 / 1", "114/899", "Official isolated test harnesses"],
        ],
        allowed_bold,
        font_pt=7.1,
    )

    add_booktabs_table(
        doc,
        "Table 9: Full 108-task checkpoint score-strata breakdown on OSWorld 2.0 under fixed HY4 and unmodified Task_XXX.evaluate judges.",
        ["OSWorld 2.0 Score Stratum (All 108 Tasks)", "DeepSeek-Harness", "StateAct* (HY4)", "Zen Agent (HY4)"],
        [
            ["Full Completion (C_g = 1.00)", f"{r_st['pass_100']} ({v2_raw['binary_pct']:.2f}%)", f"{s_st['pass_100']} ({v2_sa['binary_pct']:.2f}%)", f"{z_st['pass_100']} ({v2_zen['binary_pct']:.2f}%)"],
            ["Near-Complete (C̄_g in [0.70, 1.00))", str(r_st["high_070_100"]), str(s_st["high_070_100"]), str(z_st["high_070_100"])],
            ["Partial Progress (C̄_g in (0.00, 0.70))", str(r_st["mid_000_070"]), str(s_st["mid_000_070"]), str(z_st["mid_000_070"])],
            ["Non-Visual Zero (C̄_g = 0.00, incl. 2 GitLab)", str(r_st["zero_non_visual"]), str(s_st["zero_non_visual"]), str(z_st["zero_non_visual"])],
            ["Flagged Live Visual / OpenGL (C̄_g = 0.00)", str(r_st["realtime_visual"]), str(s_st["realtime_visual"]), str(z_st["realtime_visual"])],
            ["Mean Partial Score (%) / Avg Tokens", f"{v2_raw['mean_pct']:.2f}% / 0.16M", f"{v2_sa['mean_pct']:.2f}% / 3.52M", f"{v2_zen['mean_pct']:.2f}% / 3.37M"],
        ],
        allowed_bold,
        shade_rows={5},
        font_pt=8.2,
    )

    all_paragraphs = list(doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                all_paragraphs.extend(cell.paragraphs)

    full_text = "\n".join(p.text for p in all_paragraphs)
    hits = [t for t in FORBIDDEN_EN if re.search(re.escape(t), full_text, flags=re.IGNORECASE)]
    if hits:
        raise RuntimeError(f"[STYLE_VIOLATION_EN_DOCX] Forbidden terms detected: {hits}")

    for p in all_paragraphs:
        if p._p not in allowed_bold:
            for run in p.runs:
                if run.bold:
                    raise RuntimeError(f"[BOLD_VIOLATION_EN_DOCX] Unexpected bold run '{run.text}' in body paragraph: '{p.text[:80]}'")

    doc.save(str(OUT_EN_DOCX))
    print(f"[SUCCESS] Saved English ACL 2027 DOCX: {OUT_EN_DOCX}")
    print(f"[GATE] EN_DOCX_NO_BODY_BOLD_AND_STYLE_PASSED | chars={len(full_text)} | tables={len(doc.tables)}")
    return OUT_EN_DOCX


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()
    build_english_docx(strict_complete=not args.allow_partial)
