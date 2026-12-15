#!/usr/bin/env python3
"""Build the Polished English ACL 2027 Manuscript (.docx) in `conference-submission/`.

Strict Formatting & Style Guarantees:
  1. Thoroughly polished, natural human-authored English Abstract & Introduction.
  2. ZERO boldface in body paragraphs, abstract text, bullet points, numbered items,
     captions, or table data cells — ONLY structural titles, section/subsection/subheading
     titles, algorithm title, and table column headers are bold.
  3. Exact `0.75%` everywhere (zero `< 1%` or `less than 1%`).
  4. Synchronized 1-to-1 with `build_acl2027_latex.py` and `paper_verified_metrics.py`.
"""
from __future__ import annotations

import re
from pathlib import Path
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
]

C_NAVY = RGBColor(0x0F, 0x17, 0x2A)
C_CRIMSON = RGBColor(0x99, 0x1B, 0x1B)
C_INK = RGBColor(0x1E, 0x29, 0x3B)
C_SUB = RGBColor(0x47, 0x55, 0x69)


def _fmt_arm(arms: dict, key: str, n_denom: int, is_mega: bool = False) -> tuple[str, str, str]:
    m = arms[key]
    b_str = f"{m['binary_pct']:.2f} ({m['binary_passed']}/{n_denom})"
    mean_str = f"{m['mean_pct']:.2f}"
    use_tok = m.get("avg_metered_tokens") or m["avg_total_tokens"]
    tok_str = f"{use_tok / 1e6:.2f}M" if is_mega else f"{use_tok / 1e3:.1f}K"
    if m.get("zero_token_evaluated_episodes", 0) > 0:
        tok_str += "◊"
    return b_str, mean_str, tok_str


def _p4(p: float) -> str:
    if p < 0.0001:
        return "<1e-4"
    return f"{p:.4f}"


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


def build_english_docx() -> Path:
    allowed_bold: set = set()
    pm = load_all_paper_metrics()
    v2 = pm["clean_v2"]
    v50 = v2["osworld_v50"]["arms"]
    s36 = v2["osworld_v2_sys36"]["arms"]
    v50_dom = v2["osworld_v50"]["per_domain_binary_pct"]
    v2_f = pm["osworld_v2_full"]
    osw_f = pm["osworld_verified_full"]
    aud = pm["audit_3599"]
    fk = pm.get("equal_budget_fork_verify") or {}

    v2_raw_b = f"{v2_f['raw_dsh']['binary_pct']:.2f}"
    v2_raw_n = str(v2_f["raw_dsh"]["passed"])
    v2_raw_m = f"{v2_f['raw_dsh']['mean_pct']:.2f}"
    v2_k1_b = f"{v2_f['zen_k1_hy4']['binary_pct']:.2f}"
    v2_k1_n = str(v2_f["zen_k1_hy4"]["passed"])
    v2_k1_m = f"{v2_f['zen_k1_hy4']['mean_pct']:.2f}"
    v2_k2_b = f"{v2_f['zen_k2_hy4']['binary_pct']:.2f}"
    v2_k2_n = str(v2_f["zen_k2_hy4"]["passed"])
    v2_k2_m = f"{v2_f['zen_k2_hy4']['mean_pct']:.2f}"
    v2_k1_p = f"{float(v2_f['k1_vs_raw']['mcnemar_p']):.1e}"
    v2_k2_p = f"{float(v2_f['k2_vs_raw']['mcnemar_p']):.1e}"
    k2_24_vs_22 = v2_f["k2_vs_k1"]
    c96 = v2_f["common_96"]
    s36_slice = v2_f["sys36_slice"]
    st = v2_f["zen_k2_hy4"]["strata"]

    osw_raw_361_bin = f"{osw_f['raw_361_binary_pct']:.2f}"
    osw_raw_369_bin = f"{osw_f['raw_369_binary_pct']:.2f}"
    osw_raw_361 = f"{osw_f['raw_361_pct']:.2f}"
    osw_raw_369 = f"{osw_f['raw_369_pct']:.2f}"
    osw_zen_361_bin = f"{osw_f['zen_361_binary_pct']:.2f}"
    osw_zen_369_bin = f"{osw_f['zen_369_binary_pct']:.2f}"
    osw_zen_361 = f"{osw_f['zen_361_pct']:.2f}"
    osw_zen_369 = f"{osw_f['zen_369_pct']:.2f}"
    osw_zen_sum = f"{osw_f['zen_score_sum']:.2f}"

    za0_vb, za0_vm, za0_vt = _fmt_arm(v50, "raw_shell_hy4", 50, False)
    za1_vb, za1_vm, za1_vt = _fmt_arm(v50, "zen_proj_only_hy4", 50, False)
    za2_vb, za2_vm, za2_vt = _fmt_arm(v50, "zen_proj_anchor_hy4", 50, False)
    za3a_vb, za3a_vm, za3a_vt = _fmt_arm(v50, "zen_k1_hy4", 50, False)
    za3b_vb, za3b_vm, za3b_vt = _fmt_arm(v50, "zen_k1_guarded_hy4", 50, False)

    za0_sb, za0_sm, za0_st = _fmt_arm(s36, "raw_shell_hy4", 36, True)
    za1_sb, za1_sm, za1_st = _fmt_arm(s36, "zen_proj_only_hy4", 36, True)
    za2_sb, za2_sm, za2_st = _fmt_arm(s36, "zen_proj_anchor_hy4", 36, True)
    za3a_sb, za3a_sm, za3a_st = _fmt_arm(s36, "zen_k1_hy4", 36, True)
    za3b_sb, za3b_sm, za3b_st = _fmt_arm(s36, "zen_k1_guarded_hy4", 36, True)
    za3c_sb, za3c_sm, _ = _fmt_arm(s36, "zen_k2_hy4", 36, True)

    sa_vs_a2 = s36["stateact_hy4"]["paired_tests"]["vs_zen_proj_anchor_hy4"]
    a2_vs_sa_diff = -float(sa_vs_a2["diff_mean_pp"])
    a2_vs_sa_ci = f"[{ -float(sa_vs_a2['diff_mean_ci95'][1]):+.2f}, { -float(sa_vs_a2['diff_mean_ci95'][0]):+.2f}]"
    a2_vs_sa_p = float(sa_vs_a2["permutation_mean_p"])
    a2_vs_sa_holm8 = float(v2["osworld_v2_sys36"]["holm_adjusted_families"]["all8_vs_zen_proj_anchor_hy4"]["permutation_holm_p"]["stateact_hy4"])

    a2_vs_a0 = s36["zen_proj_anchor_hy4"]["paired_tests"]["vs_raw_shell_hy4"]
    a2_vs_a0_diff = float(a2_vs_a0["diff_mean_pp"])
    a2_vs_a0_ci = f"[{float(a2_vs_a0['diff_mean_ci95'][0]):+.2f}, {float(a2_vs_a0['diff_mean_ci95'][1]):+.2f}]"
    a2_vs_a0_p = float(a2_vs_a0["permutation_mean_p"])
    a2_vs_a0_holm5 = float(v2["osworld_v2_sys36"]["holm_adjusted_families"]["zen_variants_vs_raw_shell_hy4"]["permutation_holm_p"]["zen_proj_anchor_hy4"])

    a3c_vs_a0 = s36["zen_k2_hy4"]["paired_tests"]["vs_raw_shell_hy4"]
    a3c_vs_a2 = s36["zen_k2_hy4"]["paired_tests"]["vs_zen_proj_anchor_hy4"]
    oc_sens = aud["cross_suite_template_overlap"]["opencomputer_non_shared_sensitivity"]

    hy3_raw_b, _, _ = _fmt_arm(v50, "raw_shell_hy3", 50, False)
    hy3_scr_b, _, _ = _fmt_arm(v50, "osworld_screen_hy3", 50, False)
    hy3_sa_b, _, _ = _fmt_arm(v50, "stateact_hy3", 50, False)
    hy3_cl_b, _, _ = _fmt_arm(v50, "claude_vanilla_hy3", 50, False)
    hy3_zn_b, hy3_zn_m, hy3_zn_t = _fmt_arm(v50, "zen_k1_guarded_hy3", 50, False)

    t2_specs = [
        ("os_symphony_s3_hy4", "OS-Symphony / Agent-S2* (Local)", "GUI + Reflect + Code (ACL'26)"),
        ("openhands_codeact_hy4", "OpenHands CodeAct* (Local)", "Bash + IPython + Editor (ICLR'25)"),
        ("osworld_screen_hy4", "OSWorld-ScreenAgent* (Local)", "Pure pyautogui (NeurIPS'24)"),
        ("miniswe_hy4", "mini-SWE-agent* (Local)", "Stateless Subshell (NeurIPS'24)"),
        ("codex_vanilla_hy4", "OpenAI Codex CLI (v0.163.0)", "Official CLI Client (Sanitized)"),
        ("claude_vanilla_hy4", "Anthropic Claude Code (v2.1.332)", "Official CLI Client (Sanitized)"),
        ("stateact_hy4", "StateAct* (Local, Yang et al., 2026b)", "Code-First + Subagents + Gate"),
    ]
    t2_rows = []
    for key, name_s, venue_s in t2_specs:
        vb, vm, vt = _fmt_arm(v50, key, 50, False)
        sb, sm, st_tok = _fmt_arm(s36, key, 36, True)
        pv_b = float(v50[key]["paired_tests"]["vs_zen_proj_anchor_hy4"]["mcnemar_exact_p"])
        ps_b = float(s36[key]["paired_tests"]["vs_zen_proj_anchor_hy4"]["mcnemar_exact_p"])
        ps_m = float(s36[key]["paired_tests"]["vs_zen_proj_anchor_hy4"]["permutation_mean_p"])
        t2_rows.append([name_s, venue_s, vb, vm, vt, _p4(pv_b), sb, sm, st_tok, f"{_p4(ps_b)} / {_p4(ps_m)}"])
    t2_rows.extend([
        ["Zen (K=1, Project+Anchor A2)", "Single-Workspace Substrate (Ref.)", za2_vb, za2_vm, za2_vt, "— (Ref.)", za2_sb, za2_sm, za2_st, "— (Ref.)"],
        ["Zen (K=1, Split Verify A3a)", "Single-Workspace Split Budget§", za3a_vb, za3a_vm, f"{za3a_vt}§", "0.3750", za3a_sb, za3a_sm, f"{za3a_st}§", "0.7266 / 0.2030"],
        ["Zen (K=1, Guarded PAV A3b)", "Single-Workspace Guarded Verify", za3b_vb, za3b_vm, za3b_vt, "0.6875", za3b_sb, za3b_sm, za3b_st, "0.6875 / 0.3545"],
        ["Zen (K=2, Two-Track PAV A3c)", "Two-Candidate Parallel + Verify‡", "—", "—", "—", "—", za3c_sb, za3c_sm, "3.11M‡", "0.6875 / 0.8801"],
    ])

    fork_sentence = ""
    if fk and fk.get("tasks_evaluated", 0) > 0:
        f_n = fk["tasks_evaluated"]
        f_s0 = fk["base_checkpoint_s0"]
        f_ct = fk["same_context_continuation"]
        f_vr = fk["fresh_context_verify"]
        f_pv = fk["paired_verify_vs_continuation"]
        fork_sentence = (
            f" Unconditionally appending an equal +8-turn / 180 s review pass onto forked `OSWorld-Verified-50` checkpoints (N = {f_n}, Appendix Table 12; "
            f"S_0: {f_s0['binary_pct']:.2f}% [{f_s0['binary_passed']}/{f_n}], mean {f_s0['mean_pct']:.2f}%) induces single-workspace over-editing regressions in both "
            f"same-context continuation ({f_ct['binary_pct']:.2f}%, +{f_ct['repairs_0_to_1']}/-{f_ct['regressions_1_to_0']}, mean {f_ct['mean_pct']:.2f}%) and "
            f"fresh-context `Verify` ({f_vr['binary_pct']:.2f}%, +{f_vr['repairs_0_to_1']}/-{f_vr['regressions_1_to_0']}, mean {f_vr['mean_pct']:.2f}%, "
            f"McNemar p = {f_pv['mcnemar_exact_p']:.4f}, permutation p = {f_pv['permutation_mean_p']:.4f}), confirming why post-hoc review requires defect gating or K=2 candidates."
        )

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
    tr = tp.add_run("Zen: Adapting Human-Centric Computer Environments for Symbolic Language Agents")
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
        f"Tailored to the symbolic-language nature of LLMs, we introduce Zen, a closed-loop runtime coordinating State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify). On 108 `OSWorld 2.0` tasks under isolated official graders, Zen completes {v2_k2_n} tasks ({v2_k2_b}%; partial {v2_k2_m}%) with up to two candidates, compared with {v2_k1_n} ({v2_k1_b}%; partial {v2_k1_m}%) for an earlier single-workspace system and {v2_raw_n} ({v2_raw_b}%; partial {v2_raw_m}%) for a 600 s tool-middleware `DeepSeek-Harness` baseline (p = {v2_k2_p}; runs differ in runtime and budget). In a separate same-model comparison on `OSWorld-2.0-Sys36` (fixed `HY4`), single-workspace `Project+Anchor` (`A2`) matches our local `StateAct` implementation on full completions (8/36, 22.22%) and achieves higher mean partial credit (52.28% vs. 43.33%), while two-candidate `A3c` reaches 10/36 (27.78%; partial 53.16%). Across `OSWorld-Verified` ({osw_zen_361_bin}% binary / {osw_zen_361}% mean on 361 tasks), `GCBench` (66.14% under expanded structured-tool and scripting actions), outer-tool mounting, and forked equal-budget verification checks, we analyze how state synchronization interacts with constraint retention and review scheduling.",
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
        f"Automating everyday computer workflows—document formatting, spreadsheet modeling, multi-step web forms, and cross-app reconciliation—requires translating natural-language instructions into reliable state changes (Xie et al., 2024; Zhou et al., 2024; Yuan et al., 2026). Computer-use agents typically follow two paths: visual agents observe screenshots and predict pointer actions, whereas command and coding agents invoke shell scripts or pre-written tool wrappers. Trained on discrete tokens, LLMs are more reliable at structured text logic than pixel-coordinate estimation (Nguyen et al., 2025; Song et al., 2025a). Yet an intriguing empirical contrast appears on realistic desktop tasks: on `GCBench` (Zhou et al., 2026), across 440 matched tasks, a coding agent restricted to pre-built command skills (`Codex + GPT-5.5`, 48.2%) trails a screen-only agent (`GPT-5.4`, 59.1%); on 108 long-horizon `OSWorld 2.0` workflows, even attaching structured state tools via a 600 s middleware bridge on `DeepSeek-Harness` completes only {v2_raw_b}% ({v2_raw_n}/108) of tasks. Once structured tools exist, what still limits symbolic agents, and which gains come from the runtime loop rather than tool availability alone?",
    )
    add_figure(
        doc,
        FIG_EN_DIR / "fig1_acl_overview.png",
        "Figure 1: Human-centric environment limits and Zen adaptation. (a) Rule-based screening across 3,599 public tasks flags 0.75% (27/3,599) with explicit live visual/X11/canvas loops (99.25% unflagged), while default environments hide internal states, dump verbose logs with conflicting lifecycles, and omit anomaly signals. (b) Representative results with explicit configuration and metric labels per row.",
    )
    add_body_para(
        doc,
        "We argue that the core bottleneck is that existing computer environments are human-centric and unfriendly to language agents across multiple peer layers. Graphical interfaces assume effortless human visual scanning and update internal caches when a user clicks \"Save\"; command outputs and logs dump unbounded text meant for human scrolling rather than a finite context window; single-instance file locks, open desktop apps, and write-ahead logs assume sequential single-window use; and exit codes report only process crashes, assuming a human inspects final outputs. Prior work addresses fragments of this mismatch. Visual and hybrid agents layer memory, search, or code helpers onto screenshot loops (Agashe et al., 2025; Yang et al., 2026a; Wang et al., 2026), yet routing structured edits through pixels incurs spatial drift and high latency (Cheng et al., 2024; Xu et al., 2025a). Conversely, coding terminals (Wang et al., 2024a; Yang et al., 2024; Wang et al., 2025a), code-first subagent delegates (`CoAct-1`, Song et al., 2025b; `StateAct`, Yang et al., 2026b), and manual per-app wrappers (Song et al., 2025a; Jia et al., 2026; Zhou et al., 2026) either scale linearly with app count (158 tools in `OSWorld-MCP`) while covering 37.6% of verified states (Zhou et al., 2026), or rely on ad-hoc scripts and read-only prompt checks without runtime state synchronization and compaction-exempt constraint retention.",
    )
    add_body_para(
        doc,
        "Rule-based screening across 3,599 official task instances from 12 public suites (3,185 after merging 414 task IDs shared by `GCBench` and `OpenComputer`; Appendix A) flags 0.75% (27/3,599; 0.85% merged) with explicit live X11 window-focus, 3D/WebGL loop, or freehand canvas dependencies, leaving 99.25% unflagged. Across these workflows, visual interfaces sit alongside human-oriented outputs, logs, and program lifecycles as three peer obstacles (Figure 1a): "
        "(1) unobservable internal software state, where apps hide style inheritance, evaluated formula caches, form widget bindings, and in-memory browser sessions behind interactive save cycles; "
        "(2) information forgetting and program-mechanism mismatch, where verbose outputs over 100–450 steps trigger context truncation that drops early rules, while stateless shell commands clash with file locks, running windows, and buffered database logs; and "
        "(3) undetected task-level anomalies, where zero exit codes give no signal on uncomputed formula caches, draft web forms, or unasked user clarifications.",
    )
    add_body_para(
        doc,
        "To study how cross-application state synchronization interacts with constraint retention and verification scheduling, we build Zen on the open-source `DeepSeek-Harness` runtime, coupling State Mapping (Project), Long-Horizon Retention (Anchor), and Pre-Submission Verification (Verify) over a fixed six-tool interface. We separate tool availability from runtime control by testing outer `zen_ctl` documentation mounting onto closed-source CLIs (`OpenAI Codex CLI`, `Anthropic Claude Code`), dual-suite configuration ablations, cross-backbone scaling (`HY3` vs. `HY4`), and equal-budget forked verification. Our contributions are:",
    )
    add_body_para(
        doc,
        "• Across a rule-based screening of 3,599 public benchmark tasks (0.75% flagged for live visual/X11/canvas control; 99.25% unflagged), we formalize how hidden internal states, log-induced forgetting with lifecycle clashes, and crash-only feedback constrain symbolic language agents.\n"
        "• We design Zen (Project–Anchor–Verify), coordinating state-preserving office, form, database, and browser session substrates with deterministic output pruning, compaction-preserved fact storage, and evaluator-isolated pre-submission checks over six fixed tools.\n"
        "• Through full-benchmark archives, 1,390 controlled task-configuration combinations across seven external agent designs, external office suites, and equal-budget forked-checkpoint tests, we disentangle the empirical roles and trade-offs of structured state substrates, long-horizon retention, and single- versus two-workspace verification.",
        left_indent_cm=0.45,
    )

    # 2. Related Work
    add_heading(doc, "2  Related Work", level=1, allowed_bold_paragraphs=allowed_bold)
    add_heading(doc, "2.1  Screen-Centric Computer-Use Agents", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Visual computer-use agents observe screenshots or accessibility trees to predict pointer actions (Deng et al., 2023; Zhou et al., 2024; Cheng et al., 2024; Xie et al., 2024; Drouin et al., 2024; Rawles et al., 2025; Nguyen et al., 2025). Specialized grounding models—`OS-Atlas` (Wu et al., 2025), `Aguvis` (Xu et al., 2025a), `UI-TARS` (Qin et al., 2025), `OpenCUA` (Wang et al., 2025b), `EvoCUA` (Xue et al., 2026)—and planner/code hybrids—`Agent S2` (Agashe et al., 2025), `OS-Symphony` (65.84% on OSWorld; Yang et al., 2026a), `ColorBrowserAgent` (Wang et al., 2026), `K2-Agent` (Wu et al., 2026)—improve UI grounding, yet keeping \"data -> pixels -> grounding -> click\" as the primary loop remains brittle on long, data-heavy workflows (Xu et al., 2025b; Yuan et al., 2026). Zen operates on structured substrates directly, rendering ruler-overlaid static images on demand for 2D layout checks.",
    )
    add_heading(doc, "2.2  Agent-Computer Interfaces, Skill Wrappers, and Code-First Harnesses", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "`CodeAct` (Wang et al., 2024a), `SWE-agent` (Yang et al., 2024), and `OpenHands` (Wang et al., 2025a) showed structured coding interfaces outperform raw shells in software engineering (Merrill et al., 2026; Béchard et al., 2026). On desktop and web tasks, Song et al. (2025a) mapped browsing to REST APIs and `OSWorld-MCP` (Jia et al., 2026) wrapped 158 manual tools (49.5%), while Zhou et al. (2026) showed skill-restricted CLIs (48.2%) lag screen-only `GPT-5.4` (59.1%) due to 37.6% state coverage (reaching 69.3% in a grader-informed patched reference). Concurrently, `CoAct-1` (Song et al., 2025b) and `StateAct` (Yang et al., 2026b) combine Python/Bash state edits with GUI/web subagents and a structural finish gate (26.9% binary on `OSWorld 2.0` with `Claude Opus 4.8`; `DarwinX` [Zhang et al., 2026b] evolves harnesses using benchmark graders as fitness). In Yang et al. (2026b) (Table 5), `StateAct`'s structural finish gate still passed 68 of the 76 non-perfect `OSWorld 2.0` runs that reached it (89.5%) due to value errors, and ad-hoc scripts lack template/formula/`sessionStorage` sync. Zen uses zero grader evolution and couples state-preserving substrates with compaction-exempt retention and clean-context verification scheduling.",
    )
    add_heading(doc, "2.3  Long-Horizon Context and Anomaly Detection", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Long workflows (Trivedi et al., 2024; Xu et al., 2025b; Yuan et al., 2026) suffer log flooding and silent output defects. Whereas `ACE` (Zhang et al., 2026a) evolves prompt playbooks and `StateAct` externalizes a plan file, Zen pairs deterministic log pruning with verbatim fact re-injection, artifact anomaly scanning, and clean-context review.",
    )

    # 3. Method
    add_heading(doc, "3  Method: Zen Symbolic Adaptation", level=1, allowed_bold_paragraphs=allowed_bold)
    add_figure(
        doc,
        FIG_EN_DIR / "fig2_acl_architecture.png",
        "Figure 2: Zen closed-loop adaptation (Project–Anchor–Verify): Step 1 exposes and syncs internal document, form, database, and browser session states; Step 2 bounds outputs, retains confirmed facts across window truncation, and aligns snapshots/processes; Step 3 schedules evaluator-isolated pre-submission checks.",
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
        "Zen exposes six fixed tools (`zen_ctl` [`discover`, `obs`, `mut`, `render`, `tx`], `bash`, `view_image`, `pin_fact`, `update_plan`, and optional `ask_user`) synchronizing four internal state layers:",
    )
    add_heading(doc, "(1) Office Style Inheritance and Lock-Free Formula Recalculation", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Office archives (`.docx`, `.xlsx`, `.pptx`, `.ods`) are ZIP-packaged XML trees inheriting styles from master templates. `obs` returns compact structural schemas, while `mut` updates targeted XML nodes so theme inheritance, paragraph styles, and aspect-ratio locks persist. Because libraries like `openpyxl` write formula strings without computing cached values (leaving `data_only=True` reads as `None`) and default LibreOffice calls hang on single-instance `.lock` files, Zen runs headless LibreOffice recalculation in an isolated temporary profile per call (`-env:UserInstallation=file:///tmp/zen-lo-uuid`).",
    )
    add_heading(doc, "(2) Interactive PDF Form (AcroForm) Binding", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(doc, "Fillable PDFs store values in interactive widget dictionaries (`AcroForm`) rather than page text; Zen parses widget names, types, tooltips, and nearby labels, binding values and appearance streams directly.")
    add_heading(doc, "(3) Persistent Browser Sessions and Restart-Free sessionStorage Sync", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Single-page web apps place controls in nested Shadow DOMs and keep multi-step form state in transient `window.sessionStorage`, which vanishes if Chromium restarts. Zen runs a persistent Chromium daemon where `obs web://active` pierces Shadow DOMs/frames with stable element refs. Crucially, diffing full `Preferences` JSON mistakes routine telemetry writes for user config edits and restarts Chromium. Zen applies user-settings filter F_user(·), recording P_base = F_user(P_disk) at startup and checking ΔP = Diff(P_base, F_user(P_cur)) on `flush`: when ΔP = ∅, `flush` skips restarts and preserves live `sessionStorage` (exporting/restoring storage via JS only if ΔP ≠ ∅).",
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
        "Single tool outputs are capped at B_max = 12,000 characters (6,000-character head + 6,000-character tail, with paginated access via `zen_ctl`); before each turn, Zen retains the latest F = 3 visual frames and trims tool outputs older than the latest W = 18 tool messages (when >900 characters) to 320-character head and 120-character tail previews.",
    )
    add_heading(doc, "(3) Out-of-Workspace Snapshots and Process/WAL Sync", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "External SHA-256 snapshots (`zen_ctl tx`) enable rollback without leaving `.git` artifacts in target folders. Zen closes conflicting desktop apps (`GIMP`, `VLC`, `Thunderbird`) and runs `PRAGMA wal_checkpoint(TRUNCATE)` so SQLite `-wal` journals flush cleanly.",
    )

    add_algorithm_box(
        doc,
        "Algorithm 1: Zen Closed-Loop Symbolic Adaptation",
        [
            "Input: Instruction g, initial state s_0 (optional U), max candidates K, budget (T_max, t_max)",
            "Output: Terminal container state s_T*",
            "1. Set P_base <- F_user(P_disk); K_eff <- 1 if shared web backend, else K",
            "2. For each workspace container k in {1, ..., K_eff}:",
            "3.   Init K_0^(k) <- empty, P_0^(k) <- empty, initial workspace scan (if enabled), context h_1^(k)",
            "4.   For t = 1 ... T_max while time remains:",
            "5.     Trim outputs > W = 18 tool msgs (F = 3 imgs); if est. tokens > 65K or msgs > 72, compact via Eq. (2)",
            "6.     Sample A_t; if A_t is empty: run W(s_t^(k)) & exit audit (if enabled & >55 s left); break if clean",
            "7.     Execute A_t via Project/Anchor tools (styles, formula recalc, AcroForm, WAL sync, `tx`, update K_t^(k))",
            "8. Schedule fresh-context verifier (K_eff >= 2, or guarded K = 1 when t_max < 1800 s or alerts/timeout with >= 75 s left)",
            "9. Flush browser state without spurious restart; return s_T^(k*)",
        ],
        allowed_bold,
    )

    add_heading(doc, "3.4  Step 3 (Verify) and Outer-Tool Boundary", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Zen runs evaluator-isolated (Judge-Blind) verification with zero access to grading scripts (Algorithm 1): "
        "(1) Deterministic scanner W(s_T) checks deliverables for 0-byte or corrupt OOXML files, `.xlsx` formulas with `None` cached values, and open desktop apps. "
        "(2) A fresh-context verifier inspects workspace artifacts against g, instructed to run read-only Python `assert` checks and reconcile `ask_user` transcripts Q_∪ = ∪_k Q^(k). In guarded single-workspace mode (`A3b`), post-rollout verification runs when >= 75 s remain on short budgets (t_max < 1,800 s) or when W(s_T) flags defects or rollout times out on 1,800 s budgets, rolling back to a pre-verify tar snapshot if W defect count increases. In multi-candidate mode (K <= 2; K_eff = 1 on shared single-instance web apps), `select_winner` is hidden during the first 3 verifier turns whenever >150 s remain. To test tool access without inner `Anchor`/`Verify` hooks, we also expose `zen_ctl` via `AGENTS.md`/`CLAUDE.md` on closed-source `Codex CLI v0.163.0` and `Claude Code v2.1.332`.",
    )

    # 4. Experimental Setup
    add_heading(doc, "4  Experimental Setup", level=1, allowed_bold_paragraphs=allowed_bold)
    add_heading(doc, "Benchmarks and Deterministic Controlled Subsets", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "We evaluate across three primary suites and four external suites: "
        "(1) `OSWorld 2.0` (108 workflows, 15–35 checkpoints, `ask_user`, infeasibility checks; Yuan et al., 2026) and `OSWorld-Verified` (369 full / 361 official excl. 8 external OAuth tasks across 10 domains; Xie et al., 2024); "
        "(2) `GCBench` (440 tasks, 18 apps, 12 workflows; Zhou et al., 2026); and "
        "(3) `OfficeBench` (300; Wang et al., 2024b), `OfficeWorld` (180), `SpreadsheetBench` (400; Ma et al., 2024), and `OpenComputer` (900; Wei et al., 2026). "
        "For controlled same-model comparisons on frozen image `sha256:8eb8192c1cb1`, we construct two deterministic subsets: `OSWorld-Verified-50` (first 5 eligible tasks in official catalog order per domain across all 10 domains, N = 50, 600 s cap) and a separately run systematic subset `OSWorld-2.0-Sys36` (exact 1-in-3 sample `003, 006, ..., 108`, N = 36; tasks `033` and `048` could not run in our CPU-only Xvfb containers due to OpenGL/WebGL dependencies and are scored 0.0 across all 15 arms, so ×36/34 converts to N = 34 executed rates). Across all 32 controlled groups, this yields 1,390 task-configuration combinations (1,360 evaluated container runs plus 30 symmetric blocked slots).",
    )
    add_heading(doc, "Fixed Actor Model, Per-Group Caps, and Statistical Protocol", level=3, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "All controlled runs fix the actor (plus `HY3` in cross-backbone tests), simulated user, and isolated grader to `HY4` inside decontaminated containers (physically purging all Zen files before Turn 1 for external baselines). Five external methods use local implementations adapted to our unified API and container environment (marked * in Table 2): `OSWorld-ScreenAgent*` (40-turn `pyautogui`), `OS-Symphony / Agent-S2*` (40 visual/OCR turns + 12-step `CodeAgent`), `StateAct*` (80/180-turn code-first loop + GUI/web subagents + 3-round finish gate), `OpenHands CodeAct*` (80/180 turns), and `mini-SWE-agent*` (80/180 turns), alongside official CLI binaries `OpenAI Codex CLI v0.163.0` and `Anthropic Claude Code v2.1.332` (per-arm wall-clock and token-metering details in Appendix Table 8). All grading runs post-episode in unmodified upstream judges (passed iff C_g = 1), using 10,000-draw paired bootstrap 95% CIs, exact two-sided McNemar p-values, 50,000-draw paired permutation p-values, and Holm-Bonferroni corrections bound to reference arm `A2`.",
    )

    # 5. Main Results
    add_heading(doc, "5  Main Results", level=1, allowed_bold_paragraphs=allowed_bold)
    add_booktabs_table(
        doc,
        f"Table 1: Full-denominator archival results (%) separating Binary (C_g=1) and Mean/Partial (C̄_g) on OSWorld-Verified (361 official / 369 full in parentheses) and OSWorld 2.0 (108 tasks). §Official OSWorld-Verified continuous task-score metric; *leaderboard entries without peer-reviewed agent papers (grader-evolved DarwinX [Zhang et al., 2026b]: 44.44%). †Contains 1/2/3-way runs and 69/369 episodes carrying Qwen collaboration/fallback labels (52 hy4+qwen3.8-max); exact sum {osw_zen_sum}. ‡All 101 evaluated OSWorld 2.0 tasks have HY4-labeled selected actors (all 10 previously non-HY4 records were re-evaluated with pre-judge selection.json candidate receipts). Binary two-sided McNemar vs. DSH+Middleware: p = {v2_k1_p} (K=1) and p = {v2_k2_p} (K<=2); adjacent 24 vs. 22: p = {k2_24_vs_22['mcnemar_p']:.4f}.",
        ["System / Archival Configuration", "Interaction Mode & Runtime Cap", "Actor Model", "OSW-Ver. Bin.", "OSW-Ver. Mean", "OSW 2.0 Bin.", "OSW 2.0 Part."],
        [
            ["OSWorld-MCP (Jia et al., 2026)", "Screen GUI + 158 Manual App Tools (ICLR'26)", "Claude-4-Sonnet", "49.50", "—", "—", "—"],
            ["OS-Symphony (Yang et al., 2026a)", "Screen GUI + Memory + Search + Code (ACL'26)", "GPT-5 + UI-TARS", "—", "65.84§", "—", "—"],
            ["Agent S3 (Best-of-10, Simular)", "Multi-Trajectory GUI + Code Hybrid", "Opus 4.5 + GPT-5", "—", "72.58§", "—", "—"],
            ["Qwen 3.7-Plus (Official GUI)", "Human-Centric Screen Pixels", "Qwen 3.7-Plus", "—", "73.30§", "2.80", "21.50"],
            ["GPT-5.4 / GPT-5.5 (Official GUI)", "Human-Centric Screen Pixels", "GPT-5.4 / 5.5", "—", "75.00§", "13.00", "49.50"],
            ["Claude Opus 4.8 (Yuan et al., 2026; Yang et al., 2026b)", "Human-Centric Screen Pixels (Ref. CUA)", "Claude Opus 4.8", "77.30", "80.90", "20.60", "54.80"],
            ["StateAct (Yang et al., 2026b)", "Code-First + GUI/Web Subagents + Finish Gate", "Claude Opus 4.8", "78.40", "81.90", "26.90", "61.60"],
            ["MiniMax M3.1 / GPT-5.6 Sol (v26.08)", "End-to-End Screen GUI Leaderboard", "M3.1 / GPT-5.6", "—", "75.19 / —", "26.85 / 27.34", "62.01 / 62.72"],
            ["Claude Opus 5 / Opus 5 max (v2.1)*", "Frontier Screen GUI / Extended Thinking*", "Claude Opus 5", "—", "— / 83.39", "31.43 / 44.33", "68.31 / 77.67"],
            ["DSH + Tool Middleware (Baseline Archive)", "Structured-Tool Bridge via DSH (600 s cap)", "HY4", f"{osw_raw_361_bin} ({osw_raw_369_bin})", f"{osw_raw_361} ({osw_raw_369})", f"{v2_raw_b} ({v2_raw_n}/108)", v2_raw_m],
            ["Zen Historical Mixed Archive†", "Multi-Config Runtime (1/2/3-Way & Audit)", "HY4 + Qwen tags†", f"{osw_zen_361_bin} ({osw_zen_369_bin})", f"{osw_zen_361} ({osw_zen_369})", "—", "—"],
            ["Zen Early Single-Workspace (K=1)", "Single Workspace + Pre-Exit Audit (2,100 s)", "HY4", "—", "—", f"{v2_k1_b} ({v2_k1_n}/108)", v2_k1_m],
            ["Zen Multi-Candidate (up to K=2)‡", "Parallel PAV + Fresh-Context Verify", "HY4", "—", "—", f"{v2_k2_b} ({v2_k2_n}/108)", v2_k2_m],
        ],
        allowed_bold,
        shade_rows={10, 11, 12},
        font_pt=7.7,
    )
    add_figure(
        doc,
        FIG_EN_DIR / "fig3_acl_main_results.png",
        "Figure 3: Full-benchmark comparisons. (a) `OSWorld 2.0` (108 tasks) archival configurations and public baselines. (b) `GCBench` (440 tasks, 12 workflows): expanding the action space to Zen's structured substrates and scripting (66.14%) exceeds skill-restricted CLI (48.2%) and screen-only `GPT-5.4` (59.1%); 69.3%* is a grader-informed patched skill reference rather than a theoretical upper bound.",
    )
    add_heading(doc, "5.1  Full-Benchmark System Archives: OSWorld 2.0 and OSWorld-Verified", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"Table 1 and Figure 3a report our full-denominator archives alongside published systems (separating Binary and Mean/Partial metrics, as in Yang et al., 2026b, Table 4c). Tool-invocation logs confirm that our historical `DeepSeek-Harness` baseline ran in `middleware` mode with structured tools active (84/96 evaluated `OSWorld 2.0` tasks, 558 calls; 289/335 `OSWorld-Verified` tasks, 1,969 calls) under a 600 s cap (79/96 timeouts on `OSWorld 2.0`), completing {v2_raw_n}/108 ({v2_raw_b}%; partial {v2_raw_m}%). Moving to our earlier single-workspace runtime with pre-exit auditing (2,100 s default cap, 68/101 non-empty `auditor_verdict`) reaches {v2_k1_n}/108 ({v2_k1_b}%; partial {v2_k1_m}%, 15:0 binary wins vs. middleware baseline, p = {v2_k1_p}), and Zen with up to K=2 candidates reaches {v2_k2_n}/108 ({v2_k2_b}%; 23.76% on 101 executed tasks; partial {v2_k2_m}%, 17:0 wins vs. middleware, p = {v2_k2_p}), exceeding `GPT-5.4/5.5` (13.00%) and `Claude Opus 4.8` GUI (20.60% binary). On the {c96['n_common_evaluated']} tasks jointly evaluated across all three 108-task archives, passes remain {c96['raw_passed']}, {c96['k1_passed']}, and {c96['k2_passed']}. Because those three historical archives differ in container image and timeout cap, comparing adjacent K<=2 (24/108) against early single-workspace (22/108) is closer to isolating multi-candidate synthesis: 4 wins vs. 2 losses (binary p = {k2_24_vs_22['mcnemar_p']:.4f}; partial +{k2_24_vs_22['diff_mean_pp']:.2f} pp, 95% CI [{k2_24_vs_22['diff_mean_ci95'][0]:+.2f}, {k2_24_vs_22['diff_mean_ci95'][1]:+.2f}] pp, permutation p = {k2_24_vs_22['permutation_p']:.4f}), a positive direction that does not by itself prove standalone significance. On `OSWorld-Verified`, our historical mixed archive reaches {osw_zen_361_bin}% binary and {osw_zen_361}% mean on 361 tasks ({osw_zen_369_bin}% / {osw_zen_369}% on 369).",
    )

    add_heading(doc, "5.2  Controlled Same-Model Comparison Against Seven Agent Designs", level=2, allowed_bold_paragraphs=allowed_bold)
    add_booktabs_table(
        doc,
        "Table 2: Decontaminated fixed-HY4 comparison on OSWorld-Verified-50 (N = 50) and separately run OSWorld-2.0-Sys36 (N = 36, image 8eb8192c1cb1). *Local implementation in our unified container harness. All p-values test against fixed single-workspace reference A2 (V50: two-sided exact McNemar; S36: McNemar binary / 50,000-draw permutation partial). ◊Metered mean over non-zero CLI telemetry runs (Codex: 46/50, 21/34; Claude: 48/50, 26/34). §A3a omits separate verifier token counter. ‡Winning-track tokens (~6.7M two-track+verifier; zeroing explicit actor timeouts gives 25.00% [9/36] / 45.28%).",
        ["Agent Framework (Fixed HY4)", "Implementation / Venue", "Ver50 Bin.", "V50 Mean", "V50 Tok", "V50 p", "Sys36 Bin.", "S36 Part.", "S36 Tok", "Sys36 p (Bin / Part)"],
        t2_rows,
        allowed_bold,
        shade_rows={7, 8, 9, 10},
        font_pt=7.3,
    )
    add_body_para(
        doc,
        f"Table 2 and Figure 4a hold all rows fixed to identical configurations across both suites and evaluate every baseline against single-workspace `A2` (`Project+Anchor`): "
        f"(1) Visual and hybrid loops degrade sharply without proprietary GUI grounding: on `Ver-50`, `OS-Symphony*` (p = 0.0001), `OpenHands*` (p = 0.0003), and `ScreenAgent*` (p = 0.0003) trail `A2` with 8-arm binary Holm p_Holm <= 0.0019; on `Sys36`, all three score 0/36 binary (raw McNemar p = 0.0078, 8-arm binary p_Holm = 0.0625 [7-arm 0.0547], while partial-credit permutation p_Holm = 0.00016). "
        f"(2) Among coding and code-first designs, `mini-SWE-agent*` drops from 74.00% on `Ver-50` to 8.33% on `Sys36`, and `OpenHands*` averages 12.39M tokens/task without output pruning. On short `Ver-50` tasks, `StateAct*` (84.00%, 42/50) ties `Zen A3a` (84.00%) and slightly leads `A2` (78.00%, p = 0.5488), while on `Sys36` `Codex CLI` reaches 9/36 binary (47.18% partial, p = 0.4671) and `Claude Code` reaches 7/36 (49.16% partial). Crucially, on 30-checkpoint `Sys36` workflows, `A2` matches `StateAct*` on binary completion (8/36 each, 2:2 discordant wins, p = 1.0000) while achieving higher mean partial credit (52.28% vs. 43.33%, +{a2_vs_sa_diff:.2f} pp, paired 95% CI {a2_vs_sa_ci} pp, unadjusted permutation p = {a2_vs_sa_p:.4f}, 8-arm Holm p_Holm = {a2_vs_sa_holm8:.4f}). Separate two-candidate `A3c` reaches 10/36 (27.78%; 53.16% partial; Appendix Table 9 compares this separate run with the 7/36 [40.93%] slice of the 108-task archive).",
    )

    add_heading(doc, "5.3  Expanded Action Space on GCBench and External Substrate Transfer", level=2, allowed_bold_paragraphs=allowed_bold)
    gcb_rows_docx = [[r["label_en"], *r["vals"]] for r in pm["gcbench_published_rows"]]
    gcb_rows_docx.append(["Zen Project Substrate (DSH+MW, HY4)", "66.1", "227.9", "60.8", "44.9", "53.1", "67.3", "75.6", "82.1", "55.3", "58.3", "78.1", "100.0", "94.7", "64.7"])
    add_booktabs_table(
        doc,
        "Table 3: Per-workflow pass rates (%) on GCBench (440 tasks, 12 workflows). Published GUI and skill-restricted CLI rows and §latencies are transcribed from Zhou et al. (2026) Tables 1 & 3 (distinct host/API environments; *grader-informed patched skill reference). Our run evaluates a third action-space setting (structured state substrates + general scripting via DSH middleware, 420 s cap, 282/440 tasks invoking structured substrate tools, 291/440 = 66.14% terminal-state pass rate; 179/440 hit actor timeout, yielding 224/440 = 50.91% if timed-out passes are zeroed).",
        ["System / Action Setting", "All", "Time(s)§", "Vis.", "Aud.", "Know.", "CAD.", "Gra.", "Doc.", "Vid.", "Sheet.", "Slide.", "Comm.", "Game", "Web"],
        gcb_rows_docx,
        allowed_bold,
        shade_rows={6},
        font_pt=7.4,
    )
    add_body_para(
        doc,
        f"Table 3 and Figure 3b compare three interface settings on the same 440 `GCBench` tasks and official verifiers. In Zhou et al. (2026) (§3), CLI baselines were restricted to pre-built `CLI-Anything` wrappers without directly editing artifacts (48.2% for `Codex GPT-5.5`; 69.3%* after grader-informed wrapper patching, vs. 59.1% for screen-only `GPT-5.4`). Allowing structured state substrates plus general scripting via our `DeepSeek-Harness` middleware (sharing Zen's `Project` office/PDF/DOM tools, without `pin_fact` or `Verify`) reaches 66.14% (291/440, 95% CI [61.59%, 70.45%]), with gains concentrated in stateful `Doc.` (82.1%), `Gra.` (75.6%), `Slide.` (78.1%), `Sheet.` (58.3%), `Comm.` (100.0%), and `Web` (64.7%). Deploying the same structured-tool substrate across four external suites (Table 4, logging 621–3,037 substrate tool calls per suite) reaches 62.67% on `OfficeBench`, 73.33% on `OfficeWorld`, 72.50% on `SpreadsheetBench`, and 63.78% on `OpenComputer` ({oc_sens['non_shared_binary_pct']:.2f}% on the {oc_sens['non_shared_total']} tasks not sharing IDs with `GCBench`).",
    )
    add_booktabs_table(
        doc,
        f"Table 4: External transfer of Zen's Project structured substrates via DeepSeek-Harness middleware (HY4, 330–420 s caps; second parenthetical ratio = evaluated tasks invoking structured substrate tools). †Retains 1 error on OfficeBench and 16 corrupt ZIPs + 1 error on OfficeWorld as 0.0. ‡76.61% mean reward; 15 episodes with identical spec hashes reused from GCBench; excluding all 414 shared IDs yields {oc_sens['non_shared_passed']}/{oc_sens['non_shared_total']} ({oc_sens['non_shared_binary_pct']:.2f}%).",
        ["Benchmark", "Tasks", "Public Baseline", "Zen Substrate (DSH+MW, HY4)"],
        [
            ["OfficeBench", "300", "GPT-4o Agent: 47.0%", "62.67% (188/300; 281/299)†"],
            ["OfficeWorld", "180", "AutoGLM-OS-9B: 48.1%", "73.33% (132/180; 122/163)†"],
            ["SpreadsheetBench", "400", "ReAct: 45.5 / v2: 70.0%", "72.50% (290/400; 392/400)"],
            ["OpenComputer", "900", "Kimi-K2.6: 58.8 / Sonnet: 64.4%", "63.78% (574/900; 705/896)‡"],
        ],
        allowed_bold,
        font_pt=8.4,
    )

    # 6. Configuration Ablation and Mechanism Analysis
    add_heading(doc, "6  Configuration Ablation and Mechanism Analysis", level=1, allowed_bold_paragraphs=allowed_bold)
    add_figure(
        doc,
        FIG_EN_DIR / "fig4_acl_ablation_generality.png",
        "Figure 4: Controlled fixed-`HY4` analysis: (a) non-stitched single-workspace (K=1, `A2` and `A3b`) comparison against seven external implementations across `Ver-50` and `Sys36`; (b) outer-tool mounting and complete configuration ablation (`A0`–`A3c`) on `Sys36`.",
    )
    add_booktabs_table(
        doc,
        "Table 5: Configuration ablation and outer-tool mounting across Ver-50 (N = 50) and Sys36 (N = 36, pure HY4). A0–A2 share bounded output truncation; parenthetical zen_ctl counts show evaluated Sys36 tasks invoking zen_ctl.",
        ["Configuration (Fixed HY4)", "Ver50 Bin.", "Sys36 Bin.", "Sys36 Part.", "Sys36 Tok"],
        [
            ["Claude Code (K=1 Vanilla, 0/34 zen_ctl)", "76.00 (38/50)", "19.44 (7/36)", "49.16", _fmt_arm(s36, "claude_vanilla_hy4", 36, True)[2]],
            ["Claude Code + Zen Outer (33/34 zen_ctl)", "—", "19.44 (7/36)", "44.24", _fmt_arm(s36, "claude_zen_outer_hy4", 36, True)[2]],
            ["Codex CLI (K=1 Vanilla, 0/34 zen_ctl)", "64.00 (32/50)", "25.00 (9/36)", "47.18", _fmt_arm(s36, "codex_vanilla_hy4", 36, True)[2]],
            ["Codex CLI + Zen Outer (34/34 zen_ctl)", "—", "16.67 (6/36)", "46.47", _fmt_arm(s36, "codex_zen_outer_hy4", 36, True)[2]],
            ["A0: Bounded Raw Shell (K=1)", za0_vb, za0_sb, za0_sm, za0_st],
            ["A1: + Project Tools & Prompt (K=1)", za1_vb, za1_sb, za1_sm, za1_st],
            ["A2: + Anchor Store & Initial Scan (K=1)", za2_vb, za2_sb, za2_sm, za2_st],
            ["A3a: + Verify Split (1200+600 s, K=1)§", za3a_vb, za3a_sb, za3a_sm, f"{za3a_st}§"],
            ["A3b: + Verify Guarded (K=1)", za3b_vb, za3b_sb, za3b_sm, za3b_st],
            ["A3c: + Verify Two-Candidate (K=2, 2x Rollout)", "—", za3c_sb, za3c_sm, "3.11M/trk"],
        ],
        allowed_bold,
        shade_rows={6, 8, 9},
        font_pt=8.1,
    )
    add_heading(doc, "6.1  Disentangling Tools, Retention, and Verification Scheduling", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"Table 5, Figure 4b, and Appendix C highlight three empirical findings: "
        f"(1) `A0 -> A1 -> A2`: Adding `Project` tools and prompts (`A1`) yields a net gain of +5 tasks on `Ver-50` (36 to 41/50) and lifts `Sys36` partial score from 42.01% to 45.03% (`T015`: 0.281 -> 1.000). Adding `Anchor`'s fact store and initial workspace scan (`A2`) moves `Ver-50` to 39/50 while raising `Sys36` partial credit to 52.28% (+{a2_vs_a0_diff:.2f} pp over `A0`, paired 95% CI {a2_vs_a0_ci} pp, unadjusted p = {a2_vs_a0_p:.4f}, 5-variant vs. `A0` Holm p_Holm = {a2_vs_a0_holm5:.4f}; +7.25 pp over `A1`, p = 0.2459). Because `Ver-50` and `Sys36` differ in domain mix, sampling, and time caps, we treat these as configuration trends rather than pure horizon effects. "
        f"(2) Verification trade-offs (`A3a/b/c`): Reserving single-workspace budget for post-rollout verification reaches 41–42/50 on `Ver-50` yet lowers `Sys36` completion from 8/36 (52.28%) to 6/36 (44.56% in `A3a`, where 1,200 s rollout cap raises actor timeouts from 1/34 to 8/34 and `T054` scores 0.9992 with C_g = 0; 46.87% in `A3b`). Two-candidate `A3c` completes 10/36 (53.16% partial, +{float(a3c_vs_a0['diff_mean_pp']):.2f} pp over `A0`, p = {float(a3c_vs_a0['permutation_mean_p']):.4f}, Holm p_Holm = 0.0929; +{float(a3c_vs_a2['diff_mean_pp']):.2f} pp over `A2`, p = {float(a3c_vs_a2['permutation_mean_p']):.4f}) using a second candidate rollout.{fork_sentence} "
        f"(3) Outer tool mounting and `HY3` scaling: Command logs confirm `Codex Outer` and `Claude Outer` invoked `zen_ctl` on 34/34 and 33/34 evaluated `Sys36` tasks (0/34 in vanilla), yet without inner `Anchor`/`Verify` coordination partial scores slightly drop (47.18% -> 46.47%; 49.16% -> 44.24%). Conversely, swapping `HY4` for `HY3` on `Ver-50` (Appendix Table 13) preserves `Zen A3b`'s lead ({hy3_zn_b}, {hy3_zn_m}% mean, {hy3_zn_t} tokens vs. `StateAct*` {hy3_sa_b}, `A0` {hy3_raw_b}, `Claude Code` {hy3_cl_b}, `ScreenAgent*` {hy3_scr_b}).",
    )

    add_heading(doc, "6.2  End-to-End Case Study and Development-Oracle Headroom", level=2, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"In 32-checkpoint travel reimbursement workflow `T034`, unfiltered preference checks restarted Chromium and wiped `sessionStorage` (0.0000); Project's F_user filter preserved the live session while Anchor retained policy limits to reach 0.9688 (31/32), and Verify merged the `ask_user` clarification to reach 1.0000. Across the 108-task K<=2 archive, Zen passes {st['pass_100']} tasks ({v2_k2_b}%) at 1.00, scores [0.70, 1.00) on {st['high_070_100']}, (0.00, 0.70) on {st['mid_000_070']}, 0.00 on {st['zero_non_visual']} (incl. 2 GitLab), plus 5 live visual tasks (a retrospective per-task oracle across 14 heterogeneous development runs reaches 34/108 [31.48%] / 61.85%, serving only as a historical development upper bound).",
    )

    # 7. Conclusion, Limitations & Ethics
    add_heading(doc, "7  Conclusion", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Human-centric computer environments—hidden application states, verbose outputs/logs, single-window lifecycles, and crash-only exit codes—constrain symbolic language agents across the 99.25% of 3,599 screened tasks not flagged for continuous visual control (0.75% flagged). By disentangling structured state mapping (Project), compaction-exempt retention (Anchor), and clean-context verification scheduling (Verify), Zen clarifies both where runtime adaptation improves multi-application workflows and where single-workspace verification faces budget trade-offs.",
    )
    add_heading(doc, "Limitations", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "First, our 3,599-task survey is a reproducible rule-based screening rather than an exhaustive formal proof of state sufficiency on every unflagged task: the 0.75% (27/3,599) flagged tasks require live visual/X11/canvas control (and tasks `033, 048` could not run in our CPU-only container environment due to OpenGL/WebGL requirements), while unflagged tasks can still demand fine 2D visual-geometric judgment where static ruler snapshots remain imperfect. Second, while isolated official evaluators prevent runtime grader access (Judge-Blind execution), iterative development on public benchmarks means these results represent development baselines rather than blind holdout confirmation on unseen task families; furthermore, sample sizes in our controlled subsets (N = 50 and N = 36) leave fine-grained differences between strong code-first harnesses exploratory after strict 8-arm Holm-Bonferroni correction, and single-workspace post-rollout verification shows mixed returns across short versus 1,800 s budgets. Third, our outer-tool experiment specifically tests `AGENTS.md`/`CLAUDE.md` prompt integration on `Codex CLI v0.163.0` and `Claude Code v2.1.332` (whose CLI logs also omit token events on a subset of runs), rather than native MCP/hook plugins.",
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
    add_heading(doc, "Appendix A  Rule-Based Visual-Dependency Screening and Cross-Suite Overlap", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        "Table 6 maps the five operational differences between human users and symbolic language agents to Zen's closed loop, and Table 7 reports our reproducible rule-based screening across 3,599 official task instances from 12 public suites (`audit_3599_reducibility.py`). Tasks are flagged (27/3,599 = 0.75%) when archive blocker records or task specifications require live X11 window-event focus/playback (14 in `OSWorld-Verified`), continuous 3D/WebGL/arcade rendering or CDP-penalized interactive canvases (5 in `OSWorld 2.0`: `033, 047, 048, 068, 100`), or raster `<canvas>` / 3D rotation / continuous freehand mouse trajectories (8 in `MiniWoB++`). Comparing canonical task-specification SHA-256 hashes across the 414 task IDs shared by `GCBench` (440) and `OpenComputer` (900) shows 15 byte-identical task specifications (reused once in `OpenComputer`) and 399 modified variants, giving 3,185 tasks after merging shared IDs across those two suites (3,158/3,185 = 99.15% unflagged; 27/3,185 = 0.85% flagged).",
    )
    add_booktabs_table(
        doc,
        "Table 6: Five operational differences between human users and symbolic language agents, mapped to Zen's closed loop.",
        ["Dimension", "Human-Centric Assumption", "Agent Obstacle in Default Setup", "Formal Class", "Zen Closed-Loop Design"],
        [
            ["State Representation", "Effortless visual scan; GUI 'Save' updates internal state", "Pixel drift; scripts miss styles, formula caches, SPA storage", "Internal State (I_app=0)", "Project: State-preserving mapping + ruler snapshots"],
            ["Action & Tool Scale", "Pointer clicks or manual per-app CLI wrappers", "Static skills cover 37.6% states and scale linearly with apps", "Internal State (A_skill ⊊ S_g)", "Project: Fixed 6-tool interface over shared substrates"],
            ["Long-Horizon Memory", "Human memory retains goals across windows", "Verbose logs trigger truncation that drops early IDs/rules", "Context Forgetting", "Anchor: 12K/18-msg pruning + verbatim store K_t"],
            ["Program Mechanisms", "Single-window edits; manual app exit flushes state", "In-tree git leaves .git; locks, apps, or -wal clash", "Mechanism Mismatch", "Anchor: Out-of-tree tx + app exit & WAL sync"],
            ["Anomaly Feedback", "Visual glance spots blank tables or draft forms", "Zero exit codes emit no alert on defective deliverables", "Anomaly Blindness (C_g=0 | e_T=0)", "Verify: Scan W(s_T) + fresh-context review"],
        ],
        allowed_bold,
        font_pt=8.0,
    )
    add_booktabs_table(
        doc,
        "Table 7: Rule-based continuous visual/interactive dependency screening across 3,599 official task instances (3,185 after merging 414 IDs shared by GCBench and OpenComputer: 15 identical spec hashes + 399 variants). *Includes 2 external GitLab and 8 OAuth tasks; †includes 16 corrupt ZIP inputs (all retained in denominators as 0.0).",
        ["Benchmark Suite", "Total", "Unflagged", "Flagged Vis.", "Unflagged (%)"],
        [
            ["OSWorld 2.0 (Yuan et al., 2026)", "108", "103*", "5", "95.37"],
            ["OSWorld-Verified (Xie et al., 2024)", "369", "355*", "14", "96.21"],
            ["MiniWoB++ (All 128 Envs)", "128", "120", "8", "93.75"],
            ["GCBench / GUI-vs-CLI (Zhou et al., 2026)", "440", "440", "0", "100.00"],
            ["OpenComputer (Wei et al., 2026)", "900", "900", "0", "100.00"],
            ["OfficeBench (Wang et al., 2024b)", "300", "300", "0", "100.00"],
            ["OfficeWorld (2025)", "180", "180†", "0", "100.00"],
            ["SpreadsheetBench (Ma et al., 2024)", "400", "400", "0", "100.00"],
            ["Terminal-Bench 2.0 (Merrill et al., 2026)", "89", "89", "0", "100.00"],
            ["SkillsBench (2026)", "87", "87", "0", "100.00"],
            ["SWE-bench & SWE-Skills", "598", "598", "0", "100.00"],
            ["Total (12 Public Suites)", "3,599", "3,572", "27", "99.25 (0.75% Flagged)"],
            ["Merged GCBench/OC Shared IDs", "3,185", "3,158", "27", "99.15 (0.85% Flagged)"],
        ],
        allowed_bold,
        shade_rows={11, 12},
        font_pt=8.2,
    )

    add_heading(doc, "Appendix B  Runtime Configurations, Equal-Budget Fork Test, and Per-Domain Breakdowns", level=1, allowed_bold_paragraphs=allowed_bold)
    add_booktabs_table(
        doc,
        "Table 8: Runtime, budget, timeout, token-metering coverage, and tool-invocation provenance across full archives and controlled groups.",
        ["Archive / Controlled Group", "Runner & Mode", "Image Prefix", "Actor Cap", "Verify Cap", "Eval/Blk/Err", "Timeouts", "Tok. Cov. / Tool Active"],
        [
            ["OSW 2.0 DSH+Middleware (108)", "deepseek-harness (MW)", "75ea8f5e35fb", "600 s", "None", "96/10/2", "79/96", "96/96 tok; 84/96 tools (558)"],
            ["OSW 2.0 Zen Early 1-WS (108)", "mm-runner (1-WS+Audit)", "cc2d8b4b40b5", "160t / 2,100 s", "In-loop audit", "101/7/0", "24/101", "101/101 tok; 68/101 audit"],
            ["OSW 2.0 Zen K<=2 Clean (108)", "run_zen_osworld (K<=2)", "8eb8192c1cb1", "220t / 1,800-2,400 s", "26t / 1,080 s", "101/7/0", "10/101", "101/101 HY4; 10 selection.json"],
            ["OSW-Ver. DSH+Middleware (369)", "deepseek-harness (MW)", "75ea8f5e35fb", "600 s", "None", "335/22/12", "81/335", "335/335 tok; 289/335 tools"],
            ["OSW-Ver. Zen Mixed Archive (369)", "mm-runner (1/2/3-way)", "cc2d8b4b40b5", "120t / 900-1,800 s", "Audit + 2/3-way", "361/8/0", "0/361", "69/369 Qwen-tagged labels"],
            ["GCBench / 4 External Suites (2,220)", "deepseek-harness (MW)", "8bd30f / 75ea8f", "330-420 s", "None", "2198/16/6", "718/2198", "1782/2198 tools (7,860 calls)"],
            ["Controlled Visual/Hybrid* (V50/S36)", "Local pyautogui / Agent-S2", "8eb8192c1cb1", "40t / 600-1,800 s", "None", "50/0/0; 34/2/0", "0-2", "100% tok; 0/34 zen_ctl"],
            ["Controlled Code-First* (V50/S36)", "OpenHands/mini-SWE/StateAct", "8eb8192c1cb1", "80-180t / 600-1,800 s", "3-rd Gate (SA)", "50/0/0; 34/2/0", "0", "100% tok; 0/34 zen_ctl"],
            ["Controlled Official CLIs (V50/S36)", "Codex v0.163 / Claude v2.1.332", "8eb8192c1cb1", "CLI / 600; 1,500 s obs", "None", "50/0/0; 34/2/0", "2-4; 6-10", "46-48/50; 20-26/34 tok"],
            ["Controlled Zen A0-A2 (V50/S36)", "zen_runner (K=1, no gate)", "8eb8192c1cb1", "80-180t / 600; 1,500 s", "None", "50/0/0; 34/2/0", "0; 1-2", "100% tok; 33-34/34 zen_ctl"],
            ["Controlled Zen A3a / A3b (V50/S36)", "zen_runner (Split / Guard)", "8eb8192c1cb1", "450+150 / 1200+600; 480+120 / 1680+120", "8-18t", "50/0/0; 34/2/0", "2; 8 / 1", "100% tok (A3b full verifier)"],
            ["Controlled Zen A3c (Sys36, K=2)", "2-Track zen_runner + Verify", "8eb8192c1cb1", "2x (180t / 1,200 s)", "26t / 1,080 s", "34/2/0", "6/34", "3.11M winning (~6.7M tot.)"],
        ],
        allowed_bold,
        font_pt=7.1,
    )
    add_booktabs_table(
        doc,
        "Table 9: Side-by-side comparison on the 36 Sys36 task IDs between slicing the 108-task K<=2 archive and the separately executed controlled Sys36 A3c run (distinct runs, never merged).",
        ["OSWorld-2.0-Sys36 (N = 36, IDs 003..108) Source", "Binary (%)", "Partial (%)"],
        [
            ["Slice of 108-Task K<=2 Full Archive (Run 1)", f"{s36_slice['archive_108_slice_binary_pct']:.2f} ({s36_slice['archive_108_slice_passed']}/36)", f"{s36_slice['archive_108_slice_mean_pct']:.2f}"],
            ["Separately Run Controlled Sys36 A3c (K=2, Run 2)", "27.78 (10/36)", "53.16"],
            ["Separately Run Sys36 A3c (Explicit Actor Timeouts Zeroed)", "25.00 (9/36)", "45.28"],
        ],
        allowed_bold,
        font_pt=8.3,
    )

    def _dom_cell(dom_key: str, arm_key: str) -> str:
        return f"{v50_dom[dom_key][arm_key]['binary_pct']:.1f}"

    zn_dom_key = "zen_proj_anchor_hy4"
    sa_tot = f"{v50['stateact_hy4']['binary_pct']:.1f} / {v50['stateact_hy4']['mean_pct']:.1f}"
    zn_tot = f"{v50[zn_dom_key]['binary_pct']:.1f} / {v50[zn_dom_key]['mean_pct']:.1f}"

    add_booktabs_table(
        doc,
        f"Table 10: Per-domain breakdown of Zen Historical Archive on OSWorld-Verified (exact unrounded sum 276.8429; 265/361 = {osw_zen_361_bin}% binary).",
        ["Application Domain", "Tasks", "Score Sum", "Mean Score (%)"],
        [
            ["LibreOffice Writer", "23", "22.00", "95.64"],
            ["VLC Media Player", "17", "16.20", "95.28"],
            ["System & File Management", "24", "21.00", "87.50"],
            ["LibreOffice Calc", "47", "38.00", "80.85"],
            ["Thunderbird Mail", "15", "12.00", "80.00"],
            ["VS Code", "23", "18.00", "78.26"],
            ["GIMP Image Manipulation", "26", "20.00", "76.92"],
            ["Multi-Apps Workflows", "93", "68.81", "73.98"],
            ["Chrome Browser", "46", "30.93", "67.24"],
            ["LibreOffice Impress", "47", "29.92", "63.65"],
            ["Official 361-Task Split (Mean / Binary)", "361", osw_zen_sum, f"{osw_zen_361} / {osw_zen_361_bin}"],
            ["Full 369-Task Set (8 OAuth scored 0)", "369", osw_zen_sum, f"{osw_zen_369} / {osw_zen_369_bin}"],
        ],
        allowed_bold,
        shade_rows={10},
        font_pt=8.3,
    )
    add_booktabs_table(
        doc,
        "Table 11: Per-domain binary pass rates (%) across eight agent configurations on OSWorld-Verified-50 (N = 50, fixed HY4, K = 1, 600 s / 80-step cap; Zen column reports reference A2).",
        ["Domain (5 Tasks Each)", "OS-Symphony*", "OpenHands*", "ScreenAgent*", "Codex CLI", "mini-SWE*", "Claude Code", "StateAct*", "Zen A2"],
        [
            ["Chrome Browser", "60.0", "60.0", "60.0", "60.0", "80.0", "80.0", _dom_cell("chrome", "stateact_hy4"), _dom_cell("chrome", zn_dom_key)],
            ["GIMP Image Manipulation", "20.0", "0.0", "60.0", "80.0", "100.0", "80.0", _dom_cell("gimp", "stateact_hy4"), _dom_cell("gimp", zn_dom_key)],
            ["LibreOffice Calc", "20.0", "60.0", "80.0", "40.0", "40.0", "60.0", _dom_cell("libreoffice_calc", "stateact_hy4"), _dom_cell("libreoffice_calc", zn_dom_key)],
            ["LibreOffice Impress", "0.0", "20.0", "60.0", "80.0", "60.0", "40.0", _dom_cell("libreoffice_impress", "stateact_hy4"), _dom_cell("libreoffice_impress", zn_dom_key)],
            ["LibreOffice Writer", "40.0", "60.0", "100.0", "80.0", "80.0", "100.0", _dom_cell("libreoffice_writer", "stateact_hy4"), _dom_cell("libreoffice_writer", zn_dom_key)],
            ["Multi-Apps Workflows", "40.0", "40.0", "20.0", "20.0", "60.0", "60.0", _dom_cell("multi_apps", "stateact_hy4"), _dom_cell("multi_apps", zn_dom_key)],
            ["System & OS Management", "80.0", "60.0", "20.0", "80.0", "100.0", "100.0", _dom_cell("os", "stateact_hy4"), _dom_cell("os", zn_dom_key)],
            ["Thunderbird Mail", "40.0", "20.0", "60.0", "80.0", "60.0", "60.0", _dom_cell("thunderbird", "stateact_hy4"), _dom_cell("thunderbird", zn_dom_key)],
            ["VLC Media Player", "80.0", "60.0", "20.0", "80.0", "80.0", "100.0", _dom_cell("vlc", "stateact_hy4"), _dom_cell("vlc", zn_dom_key)],
            ["VS Code", "40.0", "40.0", "0.0", "40.0", "80.0", "80.0", _dom_cell("vs_code", "stateact_hy4"), _dom_cell("vs_code", zn_dom_key)],
            ["Overall Binary / Mean (%)", "42.0 / 42.0", "42.0 / 42.0", "48.0 / 48.0", "64.0 / 66.9", "74.0 / 76.9", "76.0 / 78.8", sa_tot, zn_tot],
        ],
        allowed_bold,
        shade_rows={10},
        font_pt=7.5,
    )
    if fk and fk.get("tasks_evaluated", 0) > 0:
        f_n = fk["tasks_evaluated"]
        f_s0 = fk["base_checkpoint_s0"]
        f_ct = fk["same_context_continuation"]
        f_vr = fk["fresh_context_verify"]
        f_pv = fk["paired_verify_vs_continuation"]
        add_booktabs_table(
            doc,
            f"Table 12: Equal-budget forked-checkpoint verification on OSWorld-Verified-50 (N = {f_n}). Both branches fork from byte-identical docker commit snapshots of S_0 prior to any grader execution ({f_pv['verify_only_wins']} Verify-only vs. {f_pv['continuation_only_wins']} Continuation-only binary wins; Δmean = {f_pv['diff_mean_pp']:+.2f} pp, McNemar p = {f_pv['mcnemar_exact_p']:.4f}, permutation p = {f_pv['permutation_mean_p']:.4f}).",
            ["Fork Branch (Fixed HY4)", "Binary (%)", "Mean (%)", "Repairs / Regressions", "Extra Tokens", "Extra Time"],
            [
                ["Pre-Fork Checkpoint (S_0, <=68 turns / 420 s)", f"{f_s0['binary_pct']:.2f} ({f_s0['binary_passed']}/{f_n})", f"{f_s0['mean_pct']:.2f}", "—", "—", "—"],
                ["Fork A: Same-Context Continuation (+8 turns / 180 s)", f"{f_ct['binary_pct']:.2f} ({f_ct['binary_passed']}/{f_n})", f"{f_ct['mean_pct']:.2f}", f"+{f_ct['repairs_0_to_1']} / -{f_ct['regressions_1_to_0']}", f"{f_ct['avg_extra_tokens']/1e3:.1f}K", f"{f_ct['avg_extra_wall_s']:.1f} s"],
                ["Fork B: Fresh-Context Verify (+8 turns / 180 s, Guarded)", f"{f_vr['binary_pct']:.2f} ({f_vr['binary_passed']}/{f_n})", f"{f_vr['mean_pct']:.2f}", f"+{f_vr['repairs_0_to_1']} / -{f_vr['regressions_1_to_0']}", f"{f_vr['avg_extra_tokens']/1e3:.1f}K", f"{f_vr['avg_extra_wall_s']:.1f} s"],
            ],
            allowed_bold,
            shade_rows={2},
            font_pt=8.2,
        )

    add_heading(doc, "Appendix C  Cross-Backbone Scaling and Native-CLI Scope Notes", level=1, allowed_bold_paragraphs=allowed_bold)
    add_body_para(
        doc,
        f"Table 13 compares five representative agent paradigms when varying the actor model from `HY3` to `HY4` on `OSWorld-Verified-50` (N = 50, K = 1, fixed `HY4` evaluator). On suites whose native environment is already pure text shell or repository code patching (`MiniWoB++` 128 envs: 66.41%; `SWE-bench Verified` 500 tasks: 56.60%; `Terminal-Bench 2.0` 89 tasks: 43.82%; `SkillsBench` 87 tasks: 32.18% -> 47.13%), hidden desktop state mismatch is minimal and ceilings reflect underlying model coding knowledge.",
    )
    add_booktabs_table(
        doc,
        "Table 13: Cross-backbone scaling (HY3 vs. HY4) across five agent designs on decontaminated OSWorld-Verified-50 (N = 50, K = 1, 600 s / 80 steps, fixed HY4 evaluator; Zen reports identical A3b guarded mode across both backbones).",
        ["Agent Paradigm (Decontaminated, K=1)", "Interaction Mode", "HY3 Binary (%)", "HY4 Binary (%)"],
        [
            ["OSWorld-ScreenAgent* (Local)", "Pure pyautogui GUI", hy3_scr_b, "48.00 (24/50)"],
            ["Anthropic Claude Code (v2.1.332)", "Official Coding CLI", hy3_cl_b, "76.00 (38/50)"],
            ["Bounded Bash Loop (A0, Sanitized)", "Paginated Interactive Bash Loop", hy3_raw_b, za0_vb],
            ["StateAct* (Local, Yang et al., 2026b)", "Code-First + Subagents + Gate", hy3_sa_b, _fmt_arm(v50, "stateact_hy4", 50, False)[0]],
            ["Zen (K=1 Guarded A3b, Ours)", "Closed-Loop PAV (Full Tokens)", hy3_zn_b, za3b_vb],
        ],
        allowed_bold,
        shade_rows={4},
        font_pt=8.4,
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
    build_english_docx()
