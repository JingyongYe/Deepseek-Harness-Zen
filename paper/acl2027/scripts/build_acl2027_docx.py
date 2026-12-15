#!/usr/bin/env python3
"""Build the Balanced, Cohesive Chinese ACL 2027 Manuscript (.docx) in `conference-submission/`.

Strict Formatting & Sync Rules:
  1. 100% pure-HY4, unified Zen evaluation across all benchmarks; ZERO single/multi-container
     mentions (`单容器`, `多容器`, `双容器`, `单工作区`, `双轨`, `多候选`, `K=1`, `K=2`, `A3c`, etc.).
  2. ZERO boldface in body prose, abstract body, bullet items, numbered items, captions,
     or table data cells — ONLY titles, section/subsection/subheading titles, algorithm
     title, and table column headers are bold.
  3. Direct `0.75%` everywhere (zero `不足 1%`, `不到 1%`, `< 1%`, `<1%`).
  4. Plain, natural human-authored academic Chinese; zero OS claims or buzzwords.
  5. Synchronized 1-to-1 with `build_acl2027_latex.py` and `paper_verified_metrics.py`.
"""
from __future__ import annotations

import argparse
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
FIG_DIR = CONF_DIR / "figures"
OUT_DOCX = CONF_DIR / "ACL2027-Zen-面向以人为中心环境的符号智能体适应框架-投稿论文.docx"

FORBIDDEN_TERMS = [
    "操作系统", "AgentOS", "系统调用", "发行版", "内核态",
    "天真", "零回合", "拓扑预投射", "Phase-0", "账本", "双轴", "性价比", "暴涨", "顽疾", "瞬间湮灭",
    "不足 1%", "不足1%", "不到 1%", "不到1%", "低于 1%", "低于1%", "< 1%", "<1%",
    "单容器", "多容器", "双容器", "单工作区", "多工作区", "双工作区", "双轨", "多候选", "双候选",
    "K=1", "K=2", "K<=2", "K_eff", "1-WS", "2-Track", "A3c",
    "single-container", "multi-container", "single-workspace", "two-track", "two-candidate", "multi-candidate",
    "selection.json", "Qwen标签", "Qwen 标签",
]

C_NAVY = RGBColor(0x0F, 0x17, 0x2A)
C_CRIMSON = RGBColor(0x99, 0x1B, 0x1B)
C_INK = RGBColor(0x1E, 0x29, 0x3B)
C_SUB = RGBColor(0x47, 0x55, 0x69)


def _fmt_arm(arms: dict, key: str, n_denom: int, is_mega: bool = False) -> tuple[str, str, str]:
    m = arms[key]
    b_str = f"{m['binary_pct']:.2f}% ({m['binary_passed']}/{n_denom})"
    mean_str = f"{m['mean_pct']:.2f}%"
    use_tok = m.get("avg_metered_tokens") or m["avg_total_tokens"]
    tok_str = f"{use_tok / 1e6:.2f}M" if is_mega else f"{use_tok / 1e3:.1f}K"
    if m.get("zero_token_evaluated_episodes", 0) > 0:
        tok_str += "◊"
    return b_str, mean_str, tok_str


def _p4(p: float) -> str:
    if p < 0.0001:
        return "<1e-4"
    return f"{p:.4f}"


def _sci_str(p: float) -> str:
    if p == 0.0 or p < 1e-12:
        return "<1e-12"
    if p >= 0.001:
        return f"{p:.4f}"
    return f"{p:.1e}"


def _set_run_font(run, ascii_font: str = "Times New Roman", east_asia: str = "Noto Serif CJK SC",
                  size_pt: float = 10.0, bold: bool = False, italic: bool = False,
                  color: RGBColor = C_INK) -> None:
    run.font.name = ascii_font
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), ascii_font)
    rFonts.set(qn("w:hAnsi"), ascii_font)
    rFonts.set(qn("w:eastAsia"), east_asia)


def add_body_para(doc: Document, text: str, size_pt: float = 10.0, space_after: float = 4.5,
                  first_line_indent_cm: float = 0.74, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                  line_spacing: float = 1.28, left_indent_cm: float = 0.0,
                  base_color: RGBColor = C_INK) -> None:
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
        elif first_line_indent_cm > 0 and not (line.startswith("•") or re.match(r"^\d+\.", line)):
            p.paragraph_format.first_line_indent = Cm(first_line_indent_cm)

        tokens = re.split(r"(`[^`]+`)", line)
        for tok in tokens:
            if not tok:
                continue
            if tok.startswith("`") and tok.endswith("`"):
                r = p.add_run(tok[1:-1])
                _set_run_font(r, ascii_font="Consolas", east_asia="Noto Sans CJK SC",
                              size_pt=size_pt - 0.5, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
            else:
                r = p.add_run(tok)
                _set_run_font(r, size_pt=size_pt, bold=False, color=base_color)


def add_equation_para(doc: Document, eq_text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(5)
    pPr = p._p.get_or_add_pPr()
    pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
    r = p.add_run(eq_text)
    _set_run_font(r, ascii_font="Cambria Math", east_asia="Noto Serif CJK SC",
                  size_pt=10.0, bold=False, color=C_NAVY)


def add_sec_heading(doc: Document, text: str, level: int, allowed_bold: set) -> None:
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
        _set_run_font(r, east_asia="Noto Sans CJK SC", size_pt=12.5, bold=True, color=C_NAVY)
    elif level == 2:
        p.paragraph_format.space_before = Pt(7.5)
        p.paragraph_format.space_after = Pt(3.0)
        r = p.add_run(text)
        _set_run_font(r, east_asia="Noto Sans CJK SC", size_pt=10.8, bold=True, color=C_CRIMSON)
    else:
        p.paragraph_format.space_before = Pt(5.5)
        p.paragraph_format.space_after = Pt(2.0)
        r = p.add_run(text)
        _set_run_font(r, east_asia="Noto Sans CJK SC", size_pt=10.0, bold=True, color=C_NAVY)
    allowed_bold.add(p._p)


def add_algorithm_box(doc: Document, title: str, lines: list[str], allowed_bold: set) -> None:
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
    _set_run_font(r0, east_asia="Noto Sans CJK SC", size_pt=9.4, bold=True, color=C_NAVY)
    allowed_bold.add(p0._p)

    for line in lines:
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1.0)
        p.paragraph_format.space_after = Pt(2.0)
        p.paragraph_format.line_spacing = 1.20
        lead_spaces = len(line) - len(line.lstrip(" "))
        if lead_spaces > 0:
            p.paragraph_format.left_indent = Cm(lead_spaces * 0.16)
        tokens = re.split(r"(`[^`]+`)", line.strip())
        for tok in tokens:
            if not tok:
                continue
            if tok.startswith("`") and tok.endswith("`"):
                r = p.add_run(tok[1:-1])
                _set_run_font(r, ascii_font="Consolas", east_asia="Noto Sans CJK SC",
                              size_pt=8.7, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
            else:
                r = p.add_run(tok)
                _set_run_font(r, size_pt=9.1, bold=False, color=C_INK)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(3)


def add_booktabs_table(doc: Document, caption: str, headers: list[str], rows: list[list[str]],
                       allowed_bold: set, col_widths_cm: list[float] | None = None,
                       shade_rows: set[int] | None = None, note: str | None = None,
                       font_pt: float = 8.1) -> None:
    shade_rows = shade_rows or set()
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cp.paragraph_format.space_before = Pt(6)
    cp.paragraph_format.space_after = Pt(2.5)
    cp.paragraph_format.keep_with_next = True
    for tok in re.split(r"(`[^`]+`)", caption):
        if not tok:
            continue
        if tok.startswith("`") and tok.endswith("`"):
            r = cp.add_run(tok[1:-1])
            _set_run_font(r, ascii_font="Consolas", east_asia="Noto Sans CJK SC",
                          size_pt=8.7, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
        else:
            r = cp.add_run(tok)
            _set_run_font(r, size_pt=9.1, bold=False, color=C_INK)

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
        _set_run_font(r, east_asia="Noto Sans CJK SC", size_pt=font_pt, bold=True, color=C_NAVY)
        allowed_bold.add(p._p)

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
            _set_run_font(r, east_asia="Noto Serif CJK SC", size_pt=font_pt, bold=False, color=C_INK)

    if note:
        np_p = doc.add_paragraph()
        np_p.paragraph_format.space_before = Pt(2)
        np_p.paragraph_format.space_after = Pt(5)
        r = np_p.add_run(note)
        _set_run_font(r, size_pt=8.0, bold=False, color=C_SUB)
    else:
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
    cp.paragraph_format.line_spacing = 1.20
    for tok in re.split(r"(`[^`]+`)", caption):
        if not tok:
            continue
        if tok.startswith("`") and tok.endswith("`"):
            r = cp.add_run(tok[1:-1])
            _set_run_font(r, ascii_font="Consolas", east_asia="Noto Sans CJK SC",
                          size_pt=8.3, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
        else:
            r = cp.add_run(tok)
            _set_run_font(r, size_pt=8.7, bold=False, color=C_SUB)


def build_manuscript(strict_complete: bool = True) -> Path:
    allowed_bold: set = set()
    pm = load_all_paper_metrics(strict_complete=strict_complete)
    v2 = pm["clean_v2"]
    v50 = v2["osworld_v50"]["arms"]
    s36 = v2["osworld_v2_sys36"]["arms"]
    v50_dom = v2["osworld_v50"]["per_domain_binary_pct"]
    v2_f = pm["osworld_v2_full"]
    osw_f = pm["osworld_verified_full"]
    aud = pm["audit_3599"]
    fk = pm.get("equal_budget_fork_verify") or {}

    total_combos = int(v2["totals"]["total_task_arm_combinations"])
    total_evals = int(v2["totals"]["evaluated_container_episodes"])
    total_blks = int(v2["totals"]["symmetric_blocked_slots"])

    v2_raw = v2_f["raw_dsh"]
    v2_sa = v2_f["stateact_hy4"]
    v2_zen = v2_f["zen_hy4"]
    p_v2_zr = v2_f["zen_vs_raw"]
    p_v2_zsa = v2_f["zen_vs_stateact"]
    st = v2_zen["strata"]

    ow_raw = osw_f["raw_dsh"]
    ow_sa = osw_f["stateact_hy4"]
    ow_zen = osw_f["zen_hy4"]
    p_ow_zr = osw_f["zen_vs_raw_361"]
    p_ow_zsa = osw_f["zen_vs_stateact_361"]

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

    sa_vs_a2 = s36["stateact_hy4"]["paired_tests"]["vs_zen_proj_anchor_hy4"]
    a2_vs_sa_diff = -float(sa_vs_a2["diff_mean_pp"])
    a2_vs_sa_ci = f"[{ -float(sa_vs_a2['diff_mean_ci95'][1]):+.2f}, { -float(sa_vs_a2['diff_mean_ci95'][0]):+.2f}]"
    a2_vs_sa_p = float(sa_vs_a2["permutation_mean_p"])
    a2_vs_sa_holm8 = float(v2["osworld_v2_sys36"]["holm_adjusted_families"]["all8_vs_zen_proj_anchor_hy4"]["permutation_holm_p"]["stateact_hy4"])

    a2_vs_a0 = s36["zen_proj_anchor_hy4"]["paired_tests"]["vs_raw_shell_hy4"]
    a2_vs_a0_diff = float(a2_vs_a0["diff_mean_pp"])
    a2_vs_a0_ci = f"[{float(a2_vs_a0['diff_mean_ci95'][0]):+.2f}, {float(a2_vs_a0['diff_mean_ci95'][1]):+.2f}]"
    a2_vs_a0_p = float(a2_vs_a0["permutation_mean_p"])
    a2_vs_a0_holm4 = float(v2["osworld_v2_sys36"]["holm_adjusted_families"]["zen_variants_vs_raw_shell_hy4"]["permutation_holm_p"]["zen_proj_anchor_hy4"])

    oc_sens = aud["cross_suite_template_overlap"]["opencomputer_non_shared_sensitivity"]

    hy3_raw_b, _, _ = _fmt_arm(v50, "raw_shell_hy3", 50, False)
    hy3_scr_b, _, _ = _fmt_arm(v50, "osworld_screen_hy3", 50, False)
    hy3_sa_b, _, _ = _fmt_arm(v50, "stateact_hy3", 50, False)
    hy3_cl_b, _, _ = _fmt_arm(v50, "claude_vanilla_hy3", 50, False)
    hy3_zn_b, hy3_zn_m, hy3_zn_t = _fmt_arm(v50, "zen_k1_guarded_hy3", 50, False)

    t2_specs = [
        ("os_symphony_s3_hy4", "OS-Symphony / Agent-S2* (本地复现)", "视觉+反思+代码 (ACL'26)"),
        ("openhands_codeact_hy4", "OpenHands CodeAct* (本地复现)", "Bash+IPython+编辑器 (ICLR'25)"),
        ("osworld_screen_hy4", "OSWorld-ScreenAgent* (本地复现)", "纯 pyautogui 屏幕点击 (NeurIPS'24)"),
        ("miniswe_hy4", "mini-SWE-agent* (本地复现)", "无状态子 Shell 循环 (NeurIPS'24)"),
        ("codex_vanilla_hy4", "OpenAI Codex CLI (v0.163.0)", "官方商业终端客户端 (净化容器)"),
        ("claude_vanilla_hy4", "Anthropic Claude Code (v2.1.332)", "官方商业终端客户端 (净化容器)"),
        ("stateact_hy4", "StateAct* (本地复现, Yang et al., 2026b)", "代码优先+子代理+结束门禁"),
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
        ["Zen (Project+Anchor A2)", "保状态与抗压缩保持基板 (统计参照)", za2_vb, za2_vm, za2_vt, "— (A2参照)", za2_sb, za2_sm, za2_st, "— (A2参照)"],
        ["Zen (切分预算核验 A3a)", "无条件切分时限核验§", za3a_vb, za3a_vm, f"{za3a_vt}§", "0.3750", za3a_sb, za3a_sm, f"{za3a_st}§", "0.7266 / 0.2030"],
        ["Zen (异常守卫闭环 A3b, 本文)", "异常门禁守卫核验 (全词元)", za3b_vb, za3b_vm, za3b_vt, "0.6875", za3b_sb, za3b_sm, za3b_st, "0.6875 / 0.3545"],
    ])

    fork_sentence_zh = ""
    if fk and fk.get("tasks_evaluated", 0) > 0:
        f_n = fk["tasks_evaluated"]
        f_s0 = fk["base_checkpoint_s0"]
        f_ct = fk["same_context_continuation"]
        f_vr = fk["fresh_context_verify"]
        f_pv = fk["paired_verify_vs_continuation"]
        fork_sentence_zh = (
            f" 为在完全相同的中间状态上检验无门禁后置编辑的机制，我们在 `OSWorld-Verified-50` 上开展等预算分叉检查点测试（N = {f_n}，附录表 12；"
            f"分叉前基线 S_0：{f_s0['binary_pct']:.2f}% [{f_s0['binary_passed']}/{f_n}]，均分 {f_s0['mean_pct']:.2f}%）：无条件在每题完成后追加相同的 +8 步 / 180 秒复核预算时，"
            f"原上下文继续执行（{f_ct['binary_pct']:.2f}%，修复 +{f_ct['repairs_0_to_1']} / 退化 -{f_ct['regressions_1_to_0']}）与无门禁复核"
            f"（{f_vr['binary_pct']:.2f}%，修复 +{f_vr['repairs_0_to_1']} / 退化 -{f_vr['regressions_1_to_0']}，McNemar p = {f_pv['mcnemar_exact_p']:.4f}，置换 p = {f_pv['permutation_mean_p']:.4f}）"
            f"均产生过度修改退化，从机制上解释了 `A3b` 采用异常告警触发与 tar 快照回滚守卫的必要性。"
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
    _set_run_font(hr, size_pt=8.0, italic=True, bold=False, color=C_SUB)

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.space_before = Pt(2)
    tp.paragraph_format.space_after = Pt(3)
    tr = tp.add_run("Zen：面向以人为中心计算机环境的符号语言智能体")
    _set_run_font(tr, east_asia="Noto Sans CJK SC", size_pt=15.0, bold=True, color=C_NAVY)
    allowed_bold.add(tp._p)

    tep = doc.add_paragraph()
    tep.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tep.paragraph_format.space_after = Pt(4)
    ter = tep.add_run("Zen: Adapting Human-Centric Computer Environments for Symbolic Language Agents")
    _set_run_font(ter, size_pt=10.2, italic=True, bold=False, color=C_SUB)

    ap = doc.add_paragraph()
    ap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ap.paragraph_format.space_after = Pt(8)
    ar = ap.add_run("Anonymous ACL 2027 Submission")
    _set_run_font(ar, east_asia="Noto Sans CJK SC", size_pt=10.0, bold=True, color=C_INK)
    allowed_bold.add(ap._p)

    # ABSTRACT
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
        '<w:top w:w="110" w:type="dxa"/><w:bottom w:w="110" w:type="dxa"/>'
        '<w:left w:w="180" w:type="dxa"/><w:right w:w="150" w:type="dxa"/>'
        '</w:tcMar>'
    ))
    ah = ac.paragraphs[0]
    ah.paragraph_format.space_after = Pt(3)
    ar_lbl = ah.add_run("摘要")
    _set_run_font(ar_lbl, east_asia="Noto Sans CJK SC", size_pt=10.2, bold=True, color=C_CRIMSON)
    allowed_bold.add(ah._p)

    abstract_paras = [
        "大语言模型天然擅长离散符号语言推理与代码逻辑，但在真实计算机日常任务中，自主智能体的整体表现仍不理想。本文认为，核心瓶颈在于现有的计算机任务环境整体是以人为中心设计的，对智能体并不友好：无论是面向人眼浏览的图形界面、面向人工滚动查阅的冗长命令输出与系统日志，还是面向人工单窗口串行操作的桌面程序生命周期与仅报程序崩溃的错误提示方式，都是围绕人类操作习惯构建的，未能契合大语言模型的符号语言特性。我们对 12 个公开计算机任务基准共 3,599 道任务实例的规则筛查表明，仅 0.75%（27/3,599）显式包含连续实时视觉、窗口焦点或自由画布操控依赖，其余 99.25% 均未触发实时视觉标志；然而在这 99.25% 的任务上，以人为中心的环境仍给符号智能体带来三项平级障碍：（1）软件内部状态（如文档模板样式继承、电子表格公式求值缓存、可填写表单控件及浏览器内存会话）隐藏在交互式保存流程背后，直接从外部读写表层文件会导致内部状态失步；（2）冗长的系统输出与运行日志易引发长程信息遗忘，且文件锁、常驻后台窗口与数据库缓冲写盘机制易与无状态命令产生冲突；（3）环境仅在程序运行崩溃时返回报错，当命令无报错退出却留下空白计算结果、未提交网页草稿或遗漏要求时，缺乏任何任务级异常信号。",
        f"围绕大语言模型的符号语言特性，本文提出闭环计算机智能体运行时 Zen，将状态映射（Project）、长程保持（Anchor）与提交校验（Verify）协同耦合。在固定 `HY4` 基座与物理隔离官方评测器下，Zen 在官方 361 题 `OSWorld-Verified` 上取得 {ow_zen['binary_361_pct']:.2f}% 二值通过率（{ow_zen['passed_361']}/{ow_zen['n_361']}）与 {ow_zen['mean_361_pct']:.2f}% 连续均分（工具桥接 `DeepSeek-Harness` 基线为 {ow_raw['binary_361_pct']:.2f}% / {ow_raw['mean_361_pct']:.2f}%，同基座复现 `StateAct*` 为 {ow_sa['binary_361_pct']:.2f}% / {ow_sa['mean_361_pct']:.2f}%），并在 108 题 `OSWorld 2.0` 上取得 {v2_zen['binary_pct']:.2f}% 二值通过率（{v2_zen['passed']}/{v2_zen['n']}）与 {v2_zen['mean_pct']:.2f}% 子目标部分分（工具桥接基线为 {v2_raw['binary_pct']:.2f}% / {v2_raw['mean_pct']:.2f}%，同基座 `StateAct*` 为 {v2_sa['binary_pct']:.2f}% / {v2_sa['mean_pct']:.2f}%）；在受控集 `OSWorld-2.0-Sys36` 上，`Project+Anchor`（`A2`）与本地复现 `StateAct*` 二值完成持平（8/36，22.22%）且均分更高（52.28% 对比 43.33%）；结合扩展结构化动作空间下的 `GCBench`（66.14%）、四套外部办公基准迁移、外层工具挂载与等预算分叉核验测试，本文系统厘清了状态同步、抗压缩保持与异常守卫核验的各自作用及预算权衡。",
    ]
    for idx, ap_txt in enumerate(abstract_paras):
        p = ac.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.24
        p.paragraph_format.space_after = Pt(3.0 if idx == 0 else 1.0)
        p.paragraph_format.first_line_indent = Cm(0.68)
        for tok in re.split(r"(`[^`]+`)", ap_txt):
            if not tok:
                continue
            if tok.startswith("`") and tok.endswith("`"):
                r = p.add_run(tok[1:-1])
                _set_run_font(r, ascii_font="Consolas", east_asia="Noto Sans CJK SC",
                              size_pt=9.0, bold=False, color=RGBColor(0x0F, 0x4C, 0x81))
            else:
                r = p.add_run(tok)
                _set_run_font(r, size_pt=9.4, bold=False, color=C_INK)

    # SECTION 1
    add_sec_heading(doc, "1  引言（Introduction）", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"让大语言模型智能体自主完成日常计算机工作——例如文档排版、电子表格建模、多步网页表单填报以及跨软件数据核对——需要将自然语言指令转化为准确可靠的应用状态变更（Xie et al., 2024; Zhou et al., 2024; Yuan et al., 2026）。目前计算机智能体主要通过两条路径操控软件：一类是视觉智能体，直接观察屏幕截图并预测指针点击动作；另一类是命令与代码智能体，通过执行终端脚本或预先封装好的软件命令工具来读写数据。由于大语言模型建立在离散词元之上，其在结构化文本推理与程序逻辑处理上的准确度高于连续像素坐标估计（Nguyen et al., 2025; Song et al., 2025a）。然而在真实桌面任务评测中却出现了值得深思的现象：在 440 道同题配对基准 `GCBench`（Zhou et al., 2026）上，限制仅调用预置命令技能的编程智能体（`Codex + GPT-5.5`，48.2%）落后于纯屏幕视觉智能体（`GPT-5.4`，59.1%）；而在 108 道长程多应用基准 `OSWorld 2.0` 上，即便通过 600 秒中间件桥接器为 `DeepSeek-Harness` 接入结构化状态工具，完整通过率也仅为 `{v2_raw['binary_pct']:.2f}%`（`{v2_raw['passed']}/108`）。当结构化工具已经存在时，究竟是什么仍在制约符号智能体？哪些增益来自运行时闭环而非单纯的工具可用性？",
    )
    add_body_para(
        doc,
        "本文认为，核心瓶颈在于现有的计算机任务环境整体是以人为中心设计的，在多个平级层面上对语言智能体并不友好：图形界面依赖人眼零成本全局扫描，并在人点击“保存”时隐式更新内部缓存；命令输出与运行日志按照人工滚动阅读习惯倾泻无界文本，未考虑有限上下文窗口；单实例文件锁、已打开桌面窗口与预写日志假设人工单窗口串行操作；进程退出码也仅报告崩溃，默认由人工在结束前扫视结果。既有工作仅触及局部环节：屏幕与混合智能体在截图循环上叠加记忆、检索或代码助手（Agashe et al., 2025; Yang et al., 2026a; Wang et al., 2026），但经由像素中转编辑结构化数据易产生空间漂移与高延迟（Cheng et al., 2024; Xu et al., 2025a）；而通用编程终端（Wang et al., 2024a; Yang et al., 2024; Wang et al., 2025a）、代码优先子代理框架（`CoAct-1`, Song et al., 2025b; `StateAct`, Yang et al., 2026b）及按软件手工封装的技能库（Song et al., 2025a; Jia et al., 2026; Zhou et al., 2026）要么随软件数量线性膨胀且仅覆盖 37.6% 的验证状态，要么依赖临时脚本与只读提示检查，缺乏运行时状态同步与豁免截断的约束保持。",
    )
    add_figure(
        doc,
        FIG_DIR / "fig1_acl_overview.png",
        "图 1：以人为中心环境对智能体的多维限制及 Zen 适配机制。（a）对 12 个公开基准 3,599 道任务实例的规则筛查仅标记出 0.75%（27/3,599）显式实时视觉/X11/画布循环任务（99.25% 未标记），而默认环境仍隐藏内部状态、倾泻冗长日志并缺乏异常信号。（b）核心基准代表性结果（每行均明确标注具体运行配置与指标口径）。",
    )
    add_body_para(
        doc,
        "我们对 12 个公开基准全部 `3,599` 道官方任务实例（合并 `GCBench` 与 `OpenComputer` 共享的 414 个任务 ID 后为 3,185 题；附录 A）开展可复现规则筛查，仅 `0.75%`（`27/3,599`；合并共享 ID 后为 `0.85%`）显式包含实时 X11 窗口焦点、三维/WebGL 渲染循环或自由画布轨迹依赖，其余 `99.25%` 均未触发实时视觉标志。在这些工作流中，图形界面与面向人工的输出、日志及程序生命周期处于平级地位，共同构成三项执行障碍（图 1a）：（1）软件内部状态无法被感知：应用将模板样式继承、公式求值缓存、表单控件绑定与浏览器内存会话隐藏在交互式保存周期后；（2）长程信息遗忘与程序机制不适配：100–450 步中的冗长输出触发上下文截断并丢失早期规则，无状态命令与文件锁、常驻窗口及数据库缓冲日志冲突；（3）任务级异常无法被捕捉：返回码 0 对空白公式缓存、草稿网页表单或未询问的用户澄清不发出任何告警。",
    )
    add_body_para(
        doc,
        "为系统研究跨应用状态同步与约束保持、核验调度的交互作用，我们在开源 `DeepSeek-Harness` 运行时上构建了闭环智能体 Zen，在固定六工具接口上耦合状态映射（Project）、长程保持（Anchor）与提交校验（Verify），并通过闭源 CLI（`OpenAI Codex CLI`、`Anthropic Claude Code`）外层 `zen_ctl` 文档挂载、双套件配置消融、跨基座扩展（`HY3` vs. `HY4`）与等预算分叉核验实验，将工具可用性与运行时控制严格剥离。本文主要贡献如下：",
    )
    add_body_para(
        doc,
        "• 基于 12 个公开基准 3,599 道任务的规则筛查（0.75% 标记为实时视觉/X11/画布控制，99.25% 未标记），形式化刻画隐藏内部状态、日志诱发遗忘与生命周期冲突、以及仅崩溃反馈如何制约符号语言智能体。\n"
        "• 设计闭环运行时 Zen（Project–Anchor–Verify），在固定 6 工具接口上协同保状态办公/表单/数据库/浏览器会话基板、确定性日志裁剪、抗截断事实存储与评测器隔离的异常守卫核验。\n"
        f"• 通过全量基准评测、横跨七款外部智能体设计的 {total_combos:,} 个受控任务-配置组合、外部办公套件迁移及等预算分叉检查点实验，厘清结构化状态基板、长程约束保持与后置核验调度的实证作用与权衡。",
        first_line_indent_cm=0.0,
        left_indent_cm=0.45,
    )

    # SECTION 2
    add_sec_heading(doc, "2  相关工作（Related Work）", level=1, allowed_bold=allowed_bold)
    add_sec_heading(doc, "2.1 顺应屏幕视觉界面的计算机使用智能体", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "视觉计算机智能体观察屏幕截图或可访问性树以预测指针动作（Deng et al., 2023; Zhou et al., 2024; Cheng et al., 2024; Xie et al., 2024; Drouin et al., 2024; Rawles et al., 2025; Nguyen et al., 2025）。专用接地模型——`OS-Atlas`（Wu et al., 2025）、`Aguvis`（Xu et al., 2025a）、`UI-TARS`（Qin et al., 2025）、`OpenCUA`（Wang et al., 2025b）、`EvoCUA`（Xue et al., 2026）——以及规划/代码混合框架——`Agent S2`（Agashe et al., 2025）、`OS-Symphony`（OSWorld 上 65.84%；Yang et al., 2026a）、`ColorBrowserAgent`（Wang et al., 2026）、`K²-Agent`（Wu et al., 2026）——改善了界面定位，但将“结构化数据 -> 像素 -> 视觉定位 -> 点击”作为主循环在长程数据密集工作流上依然脆弱（Xu et al., 2025b; Yuan et al., 2026）。Zen 直接操作结构化状态基板，仅在二维版面检查时按需渲染带标尺静态图。",
    )
    add_sec_heading(doc, "2.2 智能体工具接口、静态技能封装与代码优先框架", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "`CodeAct`（Wang et al., 2024a）、`SWE-agent`（Yang et al., 2024）与 `OpenHands`（Wang et al., 2025a）证明结构化代码接口在软件工程中优于原始终端（Merrill et al., 2026; Béchard et al., 2026）。在桌面与网页任务中，Song et al. (2025a) 将网页操作映射至 REST API，`OSWorld-MCP`（Jia et al., 2026）封装 158 个手工工具（49.50%），而 Zhou et al. (2026) 指出受限于预置技能的 CLI（48.2%）因仅覆盖 37.6% 验证状态而落后于纯屏幕 `GPT-5.4`（59.1%；对照评分脚本打补丁参考值为 69.3%）。同期 `CoAct-1`（Song et al., 2025b）与 `StateAct`（Yang et al., 2026b）结合代码状态编辑、GUI/网页子代理与结构化结束门禁（搭配 `Claude Opus 4.8` 在 `OSWorld 2.0` 达 26.9% 二值通过；`DarwinX` [Zhang et al., 2026b] 以基准评测器为适应度演化框架）。但在 Yang et al. (2026b) 表 5 中，`StateAct` 的结构化结束门禁对抵达门禁的 76 道非满分 `OSWorld 2.0` 轨迹仍放行了 68 道（89.5%），且临时脚本缺乏模板、公式缓存与 `sessionStorage` 同步。Zen 零评测器演化，将保状态基板与抗截断事实保持及快照守卫清洁上下文核验协同耦合。",
    )
    add_sec_heading(doc, "2.3 长程上下文管理与任务异常检测", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "长工作流（Trivedi et al., 2024; Xu et al., 2025b; Yuan et al., 2026）面临日志淹没与静默产物缺陷。相较于 `ACE`（Zhang et al., 2026a）演化文本提示手册与 `StateAct` 外置单一计划文件，Zen 将确定性陈旧日志裁剪、关键事实原样回注、确定性产物异常扫描与回滚守卫复核结合为闭环。",
    )

    # SECTION 3
    add_sec_heading(doc, "3  方法：Zen 符号语言闭环环境适应（Method）", level=1, allowed_bold=allowed_bold)
    add_figure(
        doc,
        FIG_DIR / "fig2_acl_architecture.png",
        "图 2：Zen 闭环适应架构（Project — Anchor — Verify）。环节一（Project）显式暴露并同步文档、表单、数据库与浏览器内存会话状态；环节二（Anchor）限制冗长输出、在窗口截断中保留已确认事实并对齐快照/进程生命周期；环节三（Verify）调度异常守卫的提交前检查。",
    )
    add_sec_heading(doc, "3.1 问题定义：连乘判定与三类执行失配", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "开放计算机任务可建模为给定公开指令 g 与可选澄清通道 U（`ask_user`）的部分可观测决策过程 M = (S, O, A, T, g, C_g)。状态 s_t = (s_t^fs, s_t^db, s_t^web, s_t^proc) ∈ S 跨越办公/表单归档 s_t^fs、本地数据库与配置 s_t^db、浏览器 DOM 与内存会话存储 s_t^web，以及运行进程与文件锁 s_t^proc。终止步 s_T 由物理隔离的外部评测器检查 M 个谓词 {c_j: S -> {0, 1}}_{j=1..M}（∑_j w_j = 1），汇报部分分 C̄_g(s_T) = ∑_{j=1..M} w_j c_j(s_T) 与二值完整完成度：",
    )
    add_equation_para(doc, "C_g(s_T) = ∏_{j=1..M} c_j(s_T) ∈ {0, 1}.    (1)")
    add_body_para(
        doc,
        "在 `OSWorld 2.0` 中 M 跨越 15–35 个子目标：在独立性示意假设下，95% 单项可靠度按 0.95^25 ≈ 27.7% 衰减。原则上，若 {c_j} 仅取决于离散结构化载体 (s^fs, s^db, s^web) 及静态二维版面属性而非连续闭环视觉控制，则目标状态可符号寻址。规则筛查在 3,599 道公开任务中标记出 0.75%（27/3,599）显式实时 X11、3D/WebGL 或自由画布循环（附录 A），而人与智能体的五项操作差异（表 1）在其余任务上诱发三类执行失配：（1）无法感知内部状态：人工“保存”维持内部不变量 I_app(s)=1，而窄技能（A_skill ⊊ S_g）或表层文件改写留下 I_app(s_T)=0；（2）信息遗忘与机制不适配：长历史截断丢失早期约束 K*，无状态命令与文件锁及退出时回写旧状态的常驻进程 p ∈ s_t^proc 冲突；（3）无法捕捉任务级异常：无崩溃退出 e_T=0 时 P(C_g(s_T)=0 | e_T=0) 仍居高不下。",
    )
    add_booktabs_table(
        doc,
        "表 1：人类用户与符号语言智能体的五项操作差异及 Zen 闭环设计映射。",
        ["环境设计维度", "以人为中心的默认假设", "默认设置下智能体面临的障碍", "形式化失配类", "Zen 闭环设计"],
        [
            ["状态表征方式", "零成本视觉扫视；GUI“保存”更新内部状态", "像素漂移；脚本漏掉样式、公式缓存、SPA 存储", "内部状态 (I_app(s_T)=0)", "Project：保状态映射 + 按需标尺静态图"],
            ["动作与工具规模", "指针点击或按软件手工封装 CLI 包装器", "静态技能仅覆盖 37.6% 状态且随软件数线性膨胀", "内部状态 (A_skill ⊊ S_g)", "Project：跨共享数据基板的固定 6 工具接口"],
            ["长程工作记忆", "人类工作记忆跨窗口保留精确目标", "冗长日志触发窗口截断，丢弃早期账号与细则", "上下文遗忘", "Anchor：12K/18条输出裁剪 + 原样事实库 K_t"],
            ["程序运行机制", "单窗口串行编辑；手动退出软件完成落盘", "目录内 `git` 残留 `.git`；文件锁、常驻应用或 `-wal` 冲突", "机制不适配", "Anchor：目录外 `tx` 快照 + 进程收尾与 WAL 刷盘"],
            ["异常结果反馈", "人眼终局扫视即可察觉空表或未提交草稿", "退出码 0 对残缺交付物不发出任何告警", "异常盲区 (C_g=0 | e_T=0)", "Verify：扫描器 W(s_T) + 守卫式复核"],
        ],
        allowed_bold,
        col_widths_cm=[2.4, 3.5, 3.8, 2.5, 4.6],
        font_pt=8.0,
    )

    add_sec_heading(doc, "3.2 环节一（Project）：保状态符号映射", level=2, allowed_bold=allowed_bold)
    add_body_para(doc, "Zen 暴露六个固定工具（`zen_ctl` [`discover`、`obs`、`mut`、`render`、`tx`]、`bash`、`view_image`、`pin_fact`、`update_plan` 及可选 `ask_user`），自动同步四层内部状态：")
    add_sec_heading(doc, "（1）办公文档样式继承与无锁隔离公式重算", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "办公归档（`.docx/.xlsx/.pptx/.ods`）是继承母版样式的 ZIP-XML 树。`obs` 提取紧凑结构摘要，`mut` 增量更新目标节点以保持主题继承与纵横比锁定。针对 `openpyxl` 只写公式字符串不计算缓存值（`data_only=True` 读出 `None`）及默认 LibreOffice 因 `.lock` 挂起的问题，Zen 每次在独立临时配置目录（`-env:UserInstallation=file:///tmp/zen-lo-uuid`）中无头重算公式缓存。",
    )
    add_sec_heading(doc, "（2）交互式 PDF 表单（AcroForm）直接绑定", level=3, allowed_bold=allowed_bold)
    add_body_para(doc, "可填写 PDF 将输入存于交互控件字典（`AcroForm`）；Zen 解析控件名、类型、提示与邻近标签并直接绑定键值与外观流。")
    add_sec_heading(doc, "（3）持久化浏览器会话与免重启 sessionStorage 同步", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "单页网页应用将控件嵌入嵌套 Shadow DOM 并将多步表单状态保存在重启即清空的 `window.sessionStorage` 中。Zen 维护常驻 Chromium 守护进程穿透 Shadow DOM 提取稳定引用；针对整份 `Preferences` JSON 比对误将后台遥测写入当作用户配置修改而重启浏览器的问题，Zen 引入用户配置过滤器 F_user(·)，启动时记录 P_base = F_user(P_disk)，`flush` 时检查 ΔP = Diff(P_base, F_user(P_cur))：当 ΔP = ∅ 时跳过重启完整保留内存会话（仅当 ΔP ≠ ∅ 时经 JS 导出并恢复）。",
    )
    add_sec_heading(doc, "（4）按需带标尺静态渲染", level=3, allowed_bold=allowed_bold)
    add_body_para(doc, "需核对二维版面时，`view_image --grid` 生成叠加 10% 比例线与像素刻度的静态 PNG。")

    add_sec_heading(doc, "3.3 环节二（Anchor）：长程信息保持与生命周期对齐", level=2, allowed_bold=allowed_bold)
    add_sec_heading(doc, "（1）豁免截断的任务事实存储", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "来自文件、邮件与 `ask_user` 回复的已确认约束通过 `pin_fact(key, value)` 存入外置键值库 K_t（配合计划清单 P_t）。当估计提示词超过 τ_tok = 65,000 词元或消息数超过 N_msg = 72（且总消息 >30）时，早期中间消息 h_old 被整理为最多 40 步确定性动作摘要 D(h_old)，而 K_t、P_t 与已修改文件列表 W_files 原样拼回最近 26 条消息 h_recent 之前：",
    )
    add_equation_para(doc, "h'_t = [h_sys, h_goal, ⟨K_t, P_t, W_files, D(h_old)⟩] ⊕ h_recent.    (2)")
    add_sec_heading(doc, "（2）有界输出定额与陈旧输出裁剪", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "单次工具输出上限为 B_max = 12,000 字符（首尾各 6,000 字符，支持 `zen_ctl` 分页查阅）；每轮推理前仅保留最近 F = 3 张渲染图，并将最近 W = 18 条工具消息之外超过 900 字符的旧输出裁剪为 320 字符头部与 120 字符尾部预览。",
    )
    add_sec_heading(doc, "（3）工作区外快照与进程/WAL 同步", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "工作区外 SHA-256 快照（`zen_ctl tx`）支持无 `.git` 污染的回滚；Zen 自动关闭冲突桌面应用（`GIMP`、`VLC`、`Thunderbird`）并执行 `PRAGMA wal_checkpoint(TRUNCATE)` 将 SQLite `-wal` 日志落盘。",
    )

    add_algorithm_box(
        doc,
        "算法 1：Zen 闭环符号环境适应流程（Project — Anchor — Verify）",
        [
            "输入：公开指令 g，初始状态 s_0（可选通道 U），预算 (T_max, t_max)",
            "输出：最终工作区状态 s_T*",
            "1. 记录浏览器过滤基线 P_base <- F_user(P_disk)",
            "2. 初始化事实库 K_0 <- ∅，清单 P_0 <- ∅，初始工作区扫描（若启用），上下文 h_1",
            "3. 在步数 t = 1 ... T_max 且未超时内循环：",
            "4.   裁剪 W = 18 条工具消息外的旧输出（保留 F = 3 张图）；若估计词元 > 65K 或消息 > 72，按式 (2) 截断整理",
            "5.   采样动作 A_t；若 A_t 为空：执行异常扫描 W(s_t) 与退出审计（若启用且剩余 >55 秒）；无异常则跳出",
            "6.   经 Project/Anchor 工具执行 A_t（样式保持、隔离公式重算、AcroForm、WAL 刷盘、`tx` 快照、更新 K_t）",
            "7. 若剩余 >= 75s 且（t_max < 1800s 或 W(s_T) 检出异常或主循环超时）：建立 tar 快照守卫，执行清洁上下文核验，若 W 缺陷数增加则自动回滚",
            "8. 免误重启刷新浏览器会话；返回 s_T*",
        ],
        allowed_bold,
    )

    add_sec_heading(doc, "3.4 环节三（Verify）与外层工具边界", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "Zen 执行零评分脚本接触的评测器隔离（Judge-Blind）核验（算法 1）：（1）确定性扫描器 W(s_T) 检查 0 字节或损坏 OOXML 归档、缓存为 `None` 的 `.xlsx` 公式及未关闭桌面进程；（2）清洁上下文核验器对照公开指令 g 运行只读 Python `assert` 检查并核对 `ask_user` 澄清记录 Q。在异常守卫模式（`A3b`）下，短预算（t_max < 1,800 秒且剩余 >= 75 秒）或 1,800 秒预算下出现 W(s_T) 告警/主循环超时时触发后置核验，若核验后 W 缺陷数增加则自动回滚至核验前 tar 快照（第 6 节将其与无条件切分预算核验 `A3a` 对照）。为测试无内层 `Anchor`/`Verify` 钩子时的工具边界，我们亦通过 `AGENTS.md`/`CLAUDE.md` 在闭源 `Codex CLI v0.163.0` 与 `Claude Code v2.1.332` 上暴露 `zen_ctl`。",
    )

    # SECTION 4
    add_sec_heading(doc, "4  实验设置（Experimental Setup）", level=1, allowed_bold=allowed_bold)
    add_sec_heading(doc, "评测基准与确定性受控子集", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"我们在三套核心基准与四套外部基准上评测：（1）`OSWorld 2.0`（108 道跨应用工作流，15–35 个检查点，含 `ask_user` 与不可行任务检测；Yuan et al., 2026）及 `OSWorld-Verified`（10 领域共 369 全集 / 剔除 8 道外部 OAuth 后的 361 官方标准集；Xie et al., 2024）；（2）`GCBench`（18 款应用、12 类工作流共 440 题；Zhou et al., 2026）；（3）`OfficeBench`（300 题；Wang et al., 2024b）、`OfficeWorld`（180 题）、`SpreadsheetBench`（400 题；Ma et al., 2024）与 `OpenComputer`（900 题；Wei et al., 2026）。除 `OSWorld 2.0`（108 题）与 `OSWorld-Verified`（361/369 题）全量同基座评测外，我们在冻结镜像 `sha256:8eb8192c1cb1` 上构建两套确定性子集开展七款外部智能体与各环节消融对比：`OSWorld-Verified-50`（按官方目录顺序每领域取前 5 道合格题，N = 50，600 秒上限）与系统抽样集 `OSWorld-2.0-Sys36`（严格 1-in-3 抽样 `003, 006, ..., 108`，N = 36；其中 `033` 与 `048` 因 OpenGL/WebGL 依赖无法在纯 CPU Xvfb 容器中运行，在全部 14 组中对称记 0.0 分，乘 36/34 可折算 N = 34 已执行比率）。跨全部 31 个受控子集组别共计 {total_combos:,} 个任务-配置组合（{total_evals:,} 次真实容器评测 + {total_blks} 个对称阻塞槽位）。",
    )
    add_sec_heading(doc, "固定基座、各组运行上限与统计检验协议", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "受控实验将智能体基座（跨基座实验另测 `HY3`）、模拟用户与隔离评测器统一固定为 `HY4`，外部基线运行前物理清除容器内全部 Zen 文件。五款外部方法为适配统一 API 与容器环境的本地复现（表 3 标 *）：`OSWorld-ScreenAgent*`（40 步 `pyautogui`）、`OS-Symphony / Agent-S2*`（40 步视觉/OCR + 12 步 `CodeAgent`）、`StateAct*`（80/180 步代码优先 + GUI/网页子代理 + 3 轮结束门禁）、`OpenHands CodeAct*`（80/180 步）与 `mini-SWE-agent*`（80/180 步），另测官方商业 CLI 客户端 `OpenAI Codex CLI v0.163.0` 与 `Anthropic Claude Code v2.1.332`（各组时限与词元计量覆盖率见附录表 8）。评分均在回合结束后由未修改上游评测器执行（passed iff C_g=1），汇报 10,000 次配对 Bootstrap 95% CI、双侧精确 McNemar p 值、50,000 次配对置换 p 值以及统一绑定参照组 `A2` 的 Holm-Bonferroni 校正。",
    )

    # SECTION 5
    add_sec_heading(doc, "5  主实验结果（Main Results）", level=1, allowed_bold=allowed_bold)
    add_booktabs_table(
        doc,
        "表 2：`OSWorld-Verified`（官方 361 题 / 括号内全集 369 题）与 `OSWorld 2.0`（全集 108 题）全分母结果（%），严格区分二值全通率（Binary, C_g=1）与连续均分/部分分（Mean/Partial, C̄_g）。",
        ["系统 / 评测配置", "环境交互模式与运行时限", "智能体模型", "OSW-Ver. 二值", "OSW-Ver. 均分", "OSW 2.0 二值", "OSW 2.0 部分分"],
        [
            ["OSWorld-MCP (Jia et al., ICLR'26)", "屏幕 GUI + 158 个手工软件工具", "Claude-4-Sonnet", "49.50", "—", "—", "—"],
            ["OS-Symphony (Yang et al., ACL'26)", "屏幕 GUI + 记忆 + 检索 + 代码", "GPT-5 + UI-TARS", "—", "65.84§", "—", "—"],
            ["Agent S3 (Best-of-10, Simular)", "多次采样视觉 + 代码混合", "Opus 4.5 + GPT-5", "—", "72.58§", "—", "—"],
            ["Qwen 3.7-Plus (官方视觉基线)", "以人为中心屏幕像素交互", "Qwen 3.7-Plus", "—", "73.30§", "2.80", "21.50"],
            ["GPT-5.4 / GPT-5.5 (官方视觉基线)", "以人为中心屏幕像素交互", "GPT-5.4 / 5.5", "—", "75.00§", "13.00", "49.50"],
            ["Claude Opus 4.8 (参考 CUA 基线)", "以人为中心屏幕像素交互", "Claude Opus 4.8", "77.30", "80.90", "20.60", "54.80"],
            ["StateAct (Yang et al., 2026b)", "代码优先 + 视觉/网页子代理 + 门禁", "Claude Opus 4.8", "78.40", "81.90", "26.90", "61.60"],
            ["MiniMax M3.1 / GPT-5.6 Sol (v26.08)", "端到端屏幕视觉官方榜单", "M3.1 / GPT-5.6", "—", "75.19 / —", "26.85 / 27.34", "62.01 / 62.72"],
            ["Claude Opus 5 / Opus 5 max (v2.1)*", "前沿屏幕视觉 / 扩展思考*", "Claude Opus 5", "—", "— / 83.39", "31.43 / 44.33", "68.31 / 77.67"],
            ["DSH + 工具桥接中间件 (基线)", "经 DSH 接入结构化工具桥 (600 秒)", "HY4", f"{ow_raw['binary_361_pct']:.2f} ({ow_raw['binary_369_pct']:.2f})", f"{ow_raw['mean_361_pct']:.2f} ({ow_raw['mean_369_pct']:.2f})", f"{v2_raw['binary_pct']:.2f} ({v2_raw['passed']}/108)", f"{v2_raw['mean_pct']:.2f}"],
            ["StateAct* (同基座本地复现)", "代码优先 + 子代理 + 门禁 (600 / 1,800 秒)", "HY4", f"{ow_sa['binary_361_pct']:.2f} ({ow_sa['binary_369_pct']:.2f})", f"{ow_sa['mean_361_pct']:.2f} ({ow_sa['mean_369_pct']:.2f})", f"{v2_sa['binary_pct']:.2f} ({v2_sa['passed']}/{v2_sa['n']})", f"{v2_sa['mean_pct']:.2f}"],
            ["Zen (本文闭环 PAV)", "Project–Anchor–Verify (600 / 1,800 秒, 8eb8192c)", "HY4", f"{ow_zen['binary_361_pct']:.2f} ({ow_zen['binary_369_pct']:.2f})", f"{ow_zen['mean_361_pct']:.2f} ({ow_zen['mean_369_pct']:.2f})", f"{v2_zen['binary_pct']:.2f} ({v2_zen['passed']}/{v2_zen['n']})", f"{v2_zen['mean_pct']:.2f}"],
        ],
        allowed_bold,
        shade_rows={10, 11},
        note=f"注：§为 OSWorld-Verified 官方连续任务得分口径；*为无同行评审智能体论文的榜单记录（调用原版评测器演化的 DarwinX [Zhang et al., 2026b] 为 44.44%）。StateAct* 与 Zen 均在冻结镜像 8eb8192c1cb1 上采用完全相同的纯 HY4 步数与时间预算（OSWorld-Verified：80 步 / 600 秒；OSWorld 2.0：180 步 / 1,800 秒）。Zen 相对 DSH+中间件的双侧 McNemar p 值：OSWorld-Verified 为 {_sci_str(float(p_ow_zr['mcnemar_p']))}，OSWorld 2.0 为 {_sci_str(float(p_v2_zr['mcnemar_p']))}。",
        font_pt=7.3,
    )
    add_figure(
        doc,
        FIG_DIR / "fig3_acl_main_results.png",
        "图 3：全量基准对比。（a）`OSWorld 2.0`（108 题）同基座 `HY4` 评测与公开基线对比；（b）`GCBench`（440 题，12 类工作流）：将动作空间扩展至 Zen 结构化状态基板与通用脚本（66.14%）超越受限 CLI 技能（48.2%）与纯屏幕 `GPT-5.4`（59.1%）；69.3%* 为对照评分器修补的技能参考值而非理论上界。",
    )
    add_sec_heading(doc, "5.1 全量基准同基座评测：OSWorld 2.0 与 OSWorld-Verified", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"表 2 与图 3a 汇报了区分二值全通率与连续均分/部分分（参照 Yang et al., 2026b 表 4c）的全分母结果。工具调用日志确认，`DeepSeek-Harness` 工具桥接基线运行于 `middleware` 模式并实际调用了结构化工具（`OSWorld 2.0` 中 84/96 道已评任务共调用 558 次；`OSWorld-Verified` 中 289/335 道任务调用 1,969 次），在 600 秒时限下分别完成 {v2_raw['passed']}/108（{v2_raw['binary_pct']:.2f}%；部分分 {v2_raw['mean_pct']:.2f}%）与 {ow_raw['binary_361_pct']:.2f}% 二值 / {ow_raw['mean_361_pct']:.2f}% 均分。在冻结镜像 `8eb8192c1cb1` 的统一纯 `HY4` 预算下，Zen 在官方 361 题 `OSWorld-Verified` 上取得 {ow_zen['binary_361_pct']:.2f}% 二值通过率（{ow_zen['passed_361']}/{ow_zen['n_361']}）与 {ow_zen['mean_361_pct']:.2f}% 连续均分（全集 369 题保留 8 道私人 OAuth 题记 0 分下为 {ow_zen['binary_369_pct']:.2f}% / {ow_zen['mean_369_pct']:.2f}%；较中间件基线均分提升 +{p_ow_zr['diff_mean_pp']:.2f} pp，McNemar p = {_sci_str(float(p_ow_zr['mcnemar_p']))}；同模型 `StateAct*` 为 {ow_sa['binary_361_pct']:.2f}% 二值 / {ow_sa['mean_361_pct']:.2f}% 均分，Δ均分 = {p_ow_zsa['diff_mean_pp']:+.2f} pp，置换 p = {p_ow_zsa['permutation_p']:.4f}），超越公开视觉/混合基线 `OS-Symphony`（65.84%）与 `GPT-5.4` CUA（75.00%）。在全部 108 道 `OSWorld 2.0` 工作流（1,800 秒上限）上，Zen 取得 {v2_zen['binary_pct']:.2f}% 二值通过率（{v2_zen['passed']}/{v2_zen['n']}）与 {v2_zen['mean_pct']:.2f}% 部分分（较中间件基线 +{p_v2_zr['diff_mean_pp']:.2f} pp，McNemar p = {_sci_str(float(p_v2_zr['mcnemar_p']))}；同模型 `StateAct*` 为 {v2_sa['binary_pct']:.2f}% 二值 / {v2_sa['mean_pct']:.2f}% 部分分，Δ部分分 = {p_v2_zsa['diff_mean_pp']:+.2f} pp，95% CI [{p_v2_zsa['diff_mean_ci95'][0]:+.2f}, {p_v2_zsa['diff_mean_ci95'][1]:+.2f}] pp，置换 p = {p_v2_zsa['permutation_p']:.4f}）。",
    )

    add_sec_heading(doc, "5.2 净化容器同模型（固定 HY4）下与七款智能体设计的受控对比", level=2, allowed_bold=allowed_bold)
    add_booktabs_table(
        doc,
        "表 3：净化容器固定 `HY4` 下在 `OSWorld-Verified-50`（N = 50）与 `OSWorld-2.0-Sys36`（N = 36，镜像 `8eb8192c1cb1`）上的头对头对比。",
        ["智能体框架（固定 HY4）", "实现方式与出处", "Ver50 二值", "V50 均分", "V50 词元", "V50 p", "Sys36 二值", "S36 部分分", "S36 词元", "S36 p (二值/部分)"],
        t2_rows,
        allowed_bold,
        shade_rows={7, 8, 9},
        note="注：*为统一容器与 API 环境下的本地复现实现。全部 p 值均相对固定参照组 A2 计算（V50：双侧精确 McNemar；S36：二值 McNemar / 部分分 50,000 次配对置换）。◊为非零 CLI 遥测回合的计量均值（Codex：46/50、21/34；Claude：48/50、26/34）。§A3a 未含独立核验词元计数器。",
        font_pt=6.9,
    )
    add_body_para(
        doc,
        f"表 3 与图 4a 使每一行在两套子集上严格保持同一配置，并统一以 `A2`（`Project+Anchor`）为统计参照：（1）视觉与混合循环在脱离闭源专用视觉接地后显著退化：在 `Ver-50` 上，`OS-Symphony*`（p = 0.0001）、`OpenHands*`（p = 0.0003）与 `ScreenAgent*`（p = 0.0003）经 8 组二值 Holm 校正后均满足 p_Holm <= 0.0019；在 `Sys36` 上三者二值通过均为 0/36（原始 McNemar p = 0.0078，8 组二值 p_Holm = 0.0625 [7 组为 0.0547]，连续部分分置换 p_Holm = 0.00016）。（2）在代码与代码优先设计中，`mini-SWE-agent*` 从 `Ver-50` 的 74.00% 降至 `Sys36` 的 8.33%，`OpenHands*` 无输出裁剪单题达 12.39M 词元。在短程 `Ver-50` 上，`StateAct*`（84.00%，42/50）与 `Zen A3a`（84.00%）持平并略高于 `A3b`（82.00%，41/50）与 `A2`（78.00%，p = 0.5488）；在 `Sys36` 上，`Codex CLI` 为 9/36（部分分 47.18%，p = 0.4671），`Claude Code` 为 7/36（部分分 49.16%）。关键在于 30 检查点的长程 `Sys36` 上，`A2` 与 `StateAct*` 二值完成数完全持平（均为 8/36，2:2 互有胜负，p = 1.0000），同时取得更高子目标部分分（52.28% 对比 43.33%，+{a2_vs_sa_diff:.2f} pp，配对 95% CI {a2_vs_sa_ci} pp，未校正置换 p = {a2_vs_sa_p:.4f}，8 组 Holm p_Holm = {a2_vs_sa_holm8:.4f}）。",
    )

    add_sec_heading(doc, "5.3 GCBench 扩展结构化动作空间与外部基板迁移", level=2, allowed_bold=allowed_bold)
    gcb_rows_zh = [[r["label_zh"], *r["vals"]] for r in pm["gcbench_published_rows"]]
    gcb_rows_zh.append(["Zen Project 基板 (DSH+MW, HY4)", "66.1", "227.9", "60.8", "44.9", "53.1", "67.3", "75.6", "82.1", "55.3", "58.3", "78.1", "100.0", "94.7", "64.7"])
    add_booktabs_table(
        doc,
        "表 4：`GCBench`（440 题，12 类工作流）分项通过率（%）。公开 GUI 与受限 CLI 技能行及 §参考耗时严格转录自 Zhou et al. (2026) 表 1 与表 3（不同主机/API 环境；*为对照评分器修补的技能参考值）。我们的运行评测第三类扩展动作空间设置（经 DSH 中间件接入结构化状态基板 + 通用脚本，420 秒时限，282/440 题调用结构化基板工具，终态通过 291/440 = 66.14%；若将 179/440 主循环超时回合计 0 分则为 224/440 = 50.91%）。",
        ["系统 / 动作空间设置", "总计", "耗时(s)§", "Vis.", "Aud.", "Know.", "CAD.", "Gra.", "Doc.", "Vid.", "Sheet.", "Slide.", "Comm.", "Game", "Web"],
        gcb_rows_zh,
        allowed_bold,
        shade_rows={6},
        font_pt=7.1,
    )
    add_body_para(
        doc,
        f"表 4 与图 3b 在相同 440 道 `GCBench` 任务与官方验证器上对比了三种动作空间设置。Zhou et al. (2026)（§3）将 CLI 基线限制为仅调用预置 `CLI-Anything` 包装器而不直接改写产物文件（`Codex GPT-5.5` 为 48.2%，对照评分日志打补丁后为 69.3%*，纯屏幕 `GPT-5.4` 为 59.1%）。经 `DeepSeek-Harness` 中间件开放结构化状态基板与通用脚本（共享 Zen 的 `Project` 办公/PDF/DOM 工具，不含 `pin_fact` 或 `Verify`）后达到 66.14%（291/440，95% CI [61.59%, 70.45%]），优势集中在重内部状态的 `Doc.`（82.1%）、`Gra.`（75.6%）、`Slide.`（78.1%）、`Sheet.`（58.3%）、`Comm.`（100.0%）与 `Web`（64.7%）。将该基板部署至四套外部基准（表 5，每套件 621–3,037 次基板调用）分别在 `OfficeBench` 达 62.67%、`OfficeWorld` 达 73.33%、`SpreadsheetBench` 达 72.50%、`OpenComputer` 达 63.78%（486 道非共享 ID 上为 {oc_sens['non_shared_binary_pct']:.2f}%）。",
    )
    add_booktabs_table(
        doc,
        f"表 5：经 `DeepSeek-Harness` 中间件迁移 Zen Project 结构化状态基板至四套外部基准（HY4，330–420 秒上限；括号第二项为实际调用结构化基板工具的已评任务比）。†保留 OfficeBench 1 道运行错误及 OfficeWorld 16 道损坏 ZIP + 1 道运行错误计 0.0 分；‡均分奖励 76.61%，含 15 道规范哈希与 GCBench 完全一致的复用题，剔除全部 414 个共享 ID 后为 {oc_sens['non_shared_passed']}/{oc_sens['non_shared_total']}（{oc_sens['non_shared_binary_pct']:.2f}%）。",
        ["外部评测基准", "官方题数", "公开代表性基线", "Zen 结构化基板 (DSH+MW, HY4)"],
        [
            ["OfficeBench", "300", "GPT-4o Agent: 47.0%", "62.67% (188/300; 281/299)†"],
            ["OfficeWorld", "180", "AutoGLM-OS-9B: 48.1%", "73.33% (132/180; 122/163)†"],
            ["SpreadsheetBench", "400", "ReAct: 45.5% / v2: 70.0%", "72.50% (290/400; 392/400)"],
            ["OpenComputer", "900", "Kimi-K2.6: 58.8% / Sonnet: 64.4%", "63.78% (574/900; 705/896)‡"],
        ],
        allowed_bold,
        font_pt=8.1,
    )

    # SECTION 6
    add_sec_heading(doc, "6  配置消融与机制分析（Configuration Ablation and Analysis）", level=1, allowed_bold=allowed_bold)
    add_figure(
        doc,
        FIG_DIR / "fig4_acl_ablation_generality.png",
        "图 4：固定 `HY4` 受控机制分析：（a）`Zen A2` 与 `A3b` 同七款外部智能体在 `Ver-50` 与 `Sys36` 上的非拼接对比；（b）`Sys36` 上的外层工具文档挂载与 `A0`–`A3b` 完整环节消融。",
    )
    add_booktabs_table(
        doc,
        "表 6：`Ver-50`（N = 50）与 `Sys36`（N = 36，纯 `HY4`）上的配置消融与外层工具挂载对比。A0–A2 共享有界输出截断；括号内 `zen_ctl` 比例为实际调用 `zen_ctl` 的已评 `Sys36` 任务数。",
        ["受控实验配置（固定 HY4）", "Ver50 二值", "Sys36 二值", "Sys36 部分分", "Sys36 词元"],
        [
            ["Claude Code (原生直连, 0/34 zen_ctl)", "76.00% (38/50)", "19.44% (7/36)", "49.16%", _fmt_arm(s36, "claude_vanilla_hy4", 36, True)[2]],
            ["Claude Code + Zen 外层挂载 (33/34 zen_ctl)", "—", "19.44% (7/36)", "44.24%", _fmt_arm(s36, "claude_zen_outer_hy4", 36, True)[2]],
            ["Codex CLI (原生直连, 0/34 zen_ctl)", "64.00% (32/50)", "25.00% (9/36)", "47.18%", _fmt_arm(s36, "codex_vanilla_hy4", 36, True)[2]],
            ["Codex CLI + Zen 外层挂载 (34/34 zen_ctl)", "—", "16.67% (6/36)", "46.47%", _fmt_arm(s36, "codex_zen_outer_hy4", 36, True)[2]],
            ["A0: 有界输出裁剪基础终端", za0_vb, za0_sb, za0_sm, za0_st],
            ["A1: + Project 保状态工具与提示", za1_vb, za1_sb, za1_sm, za1_st],
            ["A2: + Anchor 抗压缩事实库与初始扫描", za2_vb, za2_sb, za2_sm, za2_st],
            ["A3a: + Verify 切分时限核验 (1200+600s)§", za3a_vb, za3a_sb, za3a_sm, f"{za3a_st}§"],
            ["A3b: + Verify 异常守卫核验 (本文)", za3b_vb, za3b_sb, za3b_sm, za3b_st],
        ],
        allowed_bold,
        shade_rows={6, 8},
        font_pt=7.9,
    )
    add_sec_heading(doc, "6.1 工具基板、抗压缩保持与核验调度的解耦分析", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"表 6、图 4b 与附录 C 揭示三项核心实证结论：\n"
        f"1. `A0 -> A1 -> A2`：加入 `Project` 工具与提示（`A1`）在 `Ver-50` 上净增 +5 题（36 升至 41/50），并将 `Sys36` 部分分从 42.01% 升至 45.03%（`T015`：0.281 -> 1.000）；继续加入 `Anchor` 事实库与初始工作区扫描（`A2`）在 `Ver-50` 上为 39/50，同时将 `Sys36` 部分分推升至 52.28%（较 `A0` +{a2_vs_a0_diff:.2f} pp，配对 95% CI {a2_vs_a0_ci} pp，未校正 p = {a2_vs_a0_p:.4f}，4 变体对 `A0` 的 Holm p_Holm = {a2_vs_a0_holm4:.4f}；较 `A1` +7.25 pp，p = 0.2459）。由于 `Ver-50` 与 `Sys36` 在领域分布、抽样方式与时限上不同，我们将其表述为跨配置经验趋势而非纯粹步长效应。\n"
        f"2. 核验调度权衡（`A3a` vs. `A3b`）：无条件从 1,800 秒时限中切出 600 秒用于后置核验（`A3a`）虽在短程 `Ver-50` 上达 42/50，却使长程 `Sys36` 主循环超时从 1/34 升至 8/34、部分分降至 44.56%（例如 `T054` 得分 0.9992 但 C_g=0）。改用异常告警触发并保留 1,680 秒主时限及 tar 快照回滚守卫（`A3b`）将 `Sys36` 超时重新压回 1/34（部分分升至 46.87%），同时在 `Ver-50` 上保持 41/50（82.00%，均分 84.89%）。{fork_sentence_zh}\n"
        f"3. 外层工具挂载与 `HY3` 跨基座扩展：命令日志确认 `Codex Outer` 与 `Claude Outer` 分别在 34/34 与 33/34 道已评 `Sys36` 任务中实际调用了 `zen_ctl`（原生组为 0/34），但在缺乏内层 `Anchor`/`Verify` 协同时部分分反而微降（47.18% -> 46.47%；49.16% -> 44.24%）。反之，在 `Ver-50` 上将 `HY4` 换为 `HY3`（附录表 13）依然保持 `Zen A3b` 第一（{hy3_zn_b}，均分 {hy3_zn_m}，词元 {hy3_zn_t}，高于 `StateAct*` {hy3_sa_b}、`A0` {hy3_raw_b}、`Claude Code` {hy3_cl_b} 与 `ScreenAgent*` {hy3_scr_b}）。",
        first_line_indent_cm=0.0,
    )
    add_sec_heading(doc, "6.2 端到端任务实例分析与得分分层统计", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"在含 32 项评分检查的企业差旅报销任务 `T034` 中，未过滤的浏览器配置检查会误重启 Chromium 并清空 `sessionStorage`（0.0000 分）；Project 的 F_user 过滤器保留活动会话、Anchor 留存制度限额达到 0.9688（31/32），Verify 核对 `ask_user` 澄清答复达到 1.0000。在全部 {v2_zen['n']} 道 `OSWorld 2.0` 任务中，Zen 满分通过 {st['pass_100']} 题（{v2_zen['binary_pct']:.2f}%），{st['high_070_100']} 题处于 [0.70, 1.00)，{st['mid_000_070']} 题处于 (0.00, 0.70)，{st['zero_non_visual']} 题为 0.00（含 2 道外部 GitLab 题），另有 {st['realtime_visual']} 道实时视觉题。",
    )

    # SECTION 7
    add_sec_heading(doc, "7  结论（Conclusion）", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "以人为中心设计的计算机环境——隐藏的软件内部状态、冗长输出与日志、单窗口程序生命周期以及仅报崩溃的退出码——在经规则筛查未触发连续视觉标志的 99.25%（3,599 题中仅 0.75% 触发标志）任务上制约了符号语言智能体。通过系统剥离结构化状态映射（Project）、豁免截断的约束保持（Anchor）与异常守卫核验（Verify），Zen 阐明了运行时环境适应在跨应用工作流中的有效机制以及后置核验的预算权衡。",
    )
    add_sec_heading(doc, "局限性（Limitations）", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "第一，我们对 3,599 道任务的调查是基于可复现规则的筛查，而非对每道未标记任务状态完备性的穷尽形式化证明：标记出的 0.75%（27/3,599）任务确需实时视觉/X11/画布闭环控制（且 `033, 048` 因 OpenGL/WebGL 依赖无法在我们的纯 CPU 容器环境中运行），而未标记任务仍可能涉及精细二维视觉几何判断，静态标尺截图在此类场景下仍有局限。第二，尽管物理隔离的官方评测器杜绝了运行期接触评分脚本（Judge-Blind），但在公开基准上的迭代开发意味着本文结果属于开发基线而非未见任务家族上的盲测留出集确认；此外受控子集样本量（N = 50 与 N = 36）适中，强代码优先框架间的细粒度差异在严格 8 组 Holm-Bonferroni 校正后属探索性证据，且后置核验在短时限与 1,800 秒长时限间存在收益权衡。第三，外层工具实验特定测试了 `Codex CLI v0.163.0` 与 `Claude Code v2.1.332` 的 `AGENTS.md`/`CLAUDE.md` 文档提示集成（其 CLI 日志在部分回合亦省略了词元遥测事件），而非原生 MCP/钩子插件。",
    )
    add_sec_heading(doc, "伦理声明（Ethics Statement）", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "本研究在本地隔离 Docker 容器与遵循公开学术许可的基准数据集上评估计算机智能体，不涉及个人用户数据或外部生产系统。由于结构化符号操作能够快速批量修改本地文档、数据库与网页表单，实际部署应启用工作目录外快照回滚（`zen_ctl tx`）、路径访问白名单，并在执行不可逆外部动作前要求人工确认。",
    )

    add_sec_heading(doc, "参考文献（References）", level=1, allowed_bold=allowed_bold)
    refs = [
        "Saaket Agashe, Kyle Wong, Vincent Tu, Jiachen Yang, Ang Li, and Xin Eric Wang. 2025. Agent S2: A Compositional Generalist-Specialist Framework for Computer Use Agents. In Proceedings of COLM 2025.",
        "Patrice Béchard, Orlando Marquez Ayala, Emily Chen, Jordan Skelton, Sagar Davasam, Srinivas Sunkara, Vikas Yadav, and Sai Rajeswar. 2026. Terminal Agents Suffice for Enterprise Automation. arXiv preprint arXiv:2604.00073.",
        "Kanzhi Cheng, Qiushi Sun, Yougang Chu, Fangzhi Xu, Yantao Li, Jianbing Zhang, and Zhiyong Wu. 2024. SeeClick: Harnessing GUI Grounding for Advanced Visual GUI Agents. In Proceedings of ACL 2024, pages 9313–9332.",
        "Xiang Deng, Yu Gu, Boyuan Zheng, et al. 2023. Mind2Web: Towards a Generalist Agent for the Web. In Advances in Neural Information Processing Systems (NeurIPS).",
        "Alexandre Drouin, Maxime Gasse, Massimo Caccia, et al. 2024. WorkArena: How Capable Are Web Agents at Solving Common Knowledge Work Tasks? In Proceedings of ICML 2024.",
        "Hongrui Jia, Jitong Liao, Xi Zhang, Haiyang Xu, Tianbao Xie, Chaoya Jiang, Ming Yan, Si Liu, Wei Ye, and Fei Huang. 2026. OSWorld-MCP: Benchmarking MCP Tool Invocation in Computer-Use Agents. In Proceedings of ICLR 2026.",
        "Zeyao Ma, Bohan Zhang, Jing Zhang, Jifan Yu, Xiaokang Zhang, Xiaohan Zhang, Sijia Luo, Xi Wang, and Jie Tang. 2024. SpreadsheetBench: Towards Challenging Real World Spreadsheet Manipulation. In Advances in Neural Information Processing Systems (NeurIPS, Datasets and Benchmarks Track).",
        "Mike A. Merrill, Alexander G. Shaw, et al. 2026. Terminal-Bench: Benchmarking Agents on Hard, Realistic Tasks in Command Line Interfaces. In Proceedings of ICLR 2026.",
        "Dang Nguyen, Jian Chen, Yu Wang, et al. 2025. GUI Agents: A Survey. In Findings of ACL 2025.",
        "Yujia Qin, Yining Ye, Junjie Fang, et al. 2025. UI-TARS: Pioneering Automated GUI Interaction with Native Agents. arXiv preprint arXiv:2501.12326.",
        "Christopher Rawles, Sarah Clinckemaillie, Yifan Chang, et al. 2025. AndroidWorld: A Dynamic Benchmarking Environment for Autonomous Agents. In Proceedings of ICLR 2025.",
        "Linxin Song, Yutong Dai, Viraj Prabhu, et al. 2025b. CoAct-1: Computer-Using Multi-Agent System with Coding Actions. arXiv preprint arXiv:2508.03923.",
        "Yueqi Song, Frank Xu, Shuyan Zhou, and Graham Neubig. 2025a. Beyond Browsing: API-Based Web Agents. In Findings of ACL 2025, pages 11066–11085.",
        "Harsh Trivedi, Tushar Khot, Mareike Hartmann, et al. 2024. AppWorld: A Controllable World of Apps and People for Benchmarking Interactive Coding Agents. In Proceedings of ACL 2024.",
        "Jihong Wang, Jiamu Zhou, Weiming Zhang, et al. 2026. ColorBrowserAgent: Complex Long-Horizon Browser Agent with Adaptive Knowledge Evolution. In Proceedings of ACL 2026 (Industry Track).",
        "Xingyao Wang, Yangyi Chen, Lifan Yuan, Yizhe Zhang, Yunzhu Li, Hao Peng, and Heng Ji. 2024a. Executable Code Actions Elicit Better LLM Agents. In Proceedings of ICML 2024.",
        "Xingyao Wang, Boxuan Li, Yufan Song, et al. 2025a. OpenHands: An Open Platform for AI Software Developers as Generalist Agents. In Proceedings of ICLR 2025.",
        "Xinyuan Wang, Bowen Wang, Dunjie Lu, et al. 2025b. OpenCUA: Open Foundations for Computer-Use Agents. arXiv preprint arXiv:2508.09123.",
        "Zilong Wang, Yuedong Cui, Li Zhong, et al. 2024b. OfficeBench: Benchmarking Language Agents across Multiple Applications for Office Automation. arXiv preprint arXiv:2407.19056.",
        "Jinbiao Wei, Xiao Zhou, Siyue Zhang, Yilun Zhao, Tingyu Song, Arman Cohan, and Chen Zhao. 2026. OpenComputer: Scaling Realistic Multi-Application Desktop Environments for Computer-Use Agents. arXiv preprint arXiv:2605.19769.",
        "Zhe Wu, Donglin Mo, Hongjin Lu, et al. 2026. K²-Agent: Co-Evolving Know-What and Know-How for Hierarchical Mobile Device Control. In Proceedings of ICLR 2026.",
        "Zhiyong Wu, Zhenyu Wu, Fangzhi Xu, et al. 2025. OS-Atlas: A Foundation Action Model for Generalist GUI Agents. In Proceedings of ICLR 2025.",
        "Tianbao Xie, Danyang Zhang, Jixuan Chen, et al. 2024. OSWorld: Benchmarking Multimodal Agents for Open-Ended Tasks in Real Computer Environments. In Advances in Neural Information Processing Systems (NeurIPS, Datasets and Benchmarks Track).",
        "Frank F. Xu, Yufan Song, Boxuan Li, et al. 2025b. TheAgentCompany: Benchmarking LLM Agents on Consequential Real World Tasks. In Advances in Neural Information Processing Systems (NeurIPS, Datasets and Benchmarks Track).",
        "Yiheng Xu, Zekun Wang, Junli Wang, et al. 2025a. Aguvis: Unified Pure Vision Agents for Autonomous GUI Interaction. In Proceedings of ICML 2025.",
        "Taofeng Xue, Chong Peng, Mianqiu Huang, et al. 2026. EvoCUA: Evolving Computer-Use Agents via Learning from Scalable Synthetic Experience. arXiv preprint arXiv:2601.15876.",
        "Bowen Yang, Kaiming Jin, Zhenyu Wu, et al. 2026a. OS-Symphony: A Holistic Framework for Robust and Generalist Computer-Using Agents. In Proceedings of ACL 2026.",
        "John Yang, Carlos E. Jimenez, Alexander Wettig, et al. 2024. SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering. In Advances in Neural Information Processing Systems (NeurIPS).",
        "Yan Yang, Xiangru Jian, Ziyang Luo, Zirui Zhao, Yutong Dai, Ziji Shi, Hanshu Yan, Jun Hao Liew, Silvio Savarese, and Junnan Li. 2026b. StateAct: Program State, before Pixels, for Long-Horizon Computer-Use Agents. arXiv preprint arXiv:2607.22798.",
        "Mengqi Yuan, Zilong Zhou, Xinzhuang Xiong, Weiming Wu, Jiayang Sun, Jiamin Song, Kaiqian Cui, Bowen Wang, Haoyuan Wu, Yitong Li, Dunjie Lu, Haikong Lu, Qi Zhen, Xinyuan Wang, Jiaqi Deng, Yuhao Yang, Cheng Chen, Boyuan Zheng, Alex Su, Xiao Yu, Hao Zou, Saaket Agashe, Xing Han Lu, Manpreet Kaur, Zhengyang Qi, Vincent Sunn Chen, Frederic Sala, Dayiheng Liu, Junyang Lin, Zhou Yu, Yu Su, Siva Reddy, Xin Eric Wang, Peng Qi, Tianbao Xie, and Tao Yu. 2026. OSWorld 2.0: Benchmarking Computer Use Agents on Long-Horizon Real-World Tasks. arXiv preprint arXiv:2606.29537.",
        "Qizheng Zhang, Changran Hu, Shubhangi Upasani, et al. 2026a. Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models. In Proceedings of ICLR 2026.",
        "Yifan Zhang, Yutong Dai, Juntao Tan, et al. 2026b. DarwinX: Evolving Agent Harnesses Through Natural Selection. arXiv preprint arXiv:2608.07545.",
        "Shuyan Zhou, Frank F. Xu, Hao Zhu, et al. 2024. WebArena: A Realistic Web Environment for Building Autonomous Agents. In Proceedings of ICLR 2024.",
        "Xiao Zhou, Siyue Zhang, Yilun Zhao, Jinbiao Wei, Tingyu Song, Arman Cohan, and Chen Zhao. 2026. GUI vs. CLI: Execution Bottlenecks in Screen-Only and Skill-Mediated Computer-Use Agents. arXiv preprint arXiv:2606.24551.",
    ]
    for r_str in refs:
        add_body_para(doc, r_str, size_pt=8.7, space_after=2.5, first_line_indent_cm=0.0, line_spacing=1.18)

    # APPENDICES
    add_sec_heading(doc, "附录 A  12 个公开基准 3,599 道任务的规则视觉依赖筛查与跨基准重叠分析", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "表 7 汇总了可复现规则筛查脚本（`audit_3599_reducibility.py`）对 12 个公开基准 3,599 道官方任务实例的筛查结果：当归档阻塞记录或任务规范要求实时 X11 窗口焦点/播放（`OSWorld-Verified` 14 题）、连续 3D/WebGL/街机渲染或受 CDP 惩罚的交互画布（`OSWorld 2.0` 5 题：`033, 047, 048, 068, 100`）、或光栅 `<canvas>` / 3D 旋转 / 连续自由鼠标轨迹（`MiniWoB++` 8 题）时触发标记（27/3,599 = 0.75%），其余 99.25%（3,572/3,599）未触发该连续视觉规则。对 `GCBench`（440）与 `OpenComputer`（900）共享的 414 个任务 ID 比对规范任务 SHA-256 哈希表明，其中 15 题规范完全一致（在 `OpenComputer` 中复用一次），其余 399 题为修改后的任务或验证器变体；合并共享 ID 后共计 3,185 题（未标记 3,158/3,185 = 99.15%；标记 27/3,185 = 0.85%）。",
    )
    add_booktabs_table(
        doc,
        "表 7：12 个公开计算机基准（3,599 道官方任务实例 / 合并 414 个共享 ID 后 3,185 题：15 道规范哈希完全相同 + 399 道变体）连续视觉依赖规则筛查统计。",
        ["公开基准名称", "总题数", "未触发标志", "触发实时视觉标志", "未触发占比", "实时视觉标志与非视觉运行阻塞说明"],
        [
            ["OSWorld 2.0 (Yuan et al., 2026)", "108", "103 (含2道GitLab)", "5", "95.37%", "5 题：MuJoCo 三维遥操作与 WebGL/Wine 实时游戏"],
            ["OSWorld-Verified (Xie et al., 2024)", "369", "355 (含8道OAuth)", "14", "96.21%", "14 题：需实时 X11 窗口焦点或流媒体播放控制"],
            ["MiniWoB++ (全集 128 环境)", "128", "120", "8", "93.75%", "8 题：光栅 `<canvas>` 多边形、三维旋转与自由轨迹"],
            ["GCBench / GUI-vs-CLI (Zhou et al., 2026)", "440", "440", "0", "100.00%", "结构化文件、配置与校验脚本"],
            ["OpenComputer (Wei et al., 2026)", "900", "900", "0", "100.00%", "各软件 `verifiers/<app>` 结构化检查"],
            ["OfficeBench (Wang et al., 2024b)", "300", "300", "0", "100.00%", "Word/Excel/PDF/邮件/日历结构"],
            ["OfficeWorld (2025)", "180", "180 (含16道损坏ZIP)", "0", "100.00%", "OOXML/ODF 结构（损坏题保留分母计 0）"],
            ["SpreadsheetBench Verified", "400", "400", "0", "100.00%", "`.xlsx` 公式与单元格缓存"],
            ["Terminal-Bench 2.0 (ICLR 2026)", "89", "89", "0", "100.00%", "原生软件工程与系统运维环境"],
            ["SkillsBench (2026)", "87", "87", "0", "100.00%", "原生系统与办公数据处理任务"],
            ["SWE-bench Verified & SWE-Skills", "598", "598", "0", "100.00%", "原生代码仓库补丁修改与测试任务"],
            ["合计（12 个公开基准实例）", "3,599", "3,572", "27", "99.25%", "触发连续实时视觉标志占比 0.75% (27 / 3,599)"],
            ["合并 GCBench/OC 共享 ID 合计", "3,185", "3,158", "27", "99.15%", "合并后连续实时视觉标志占比 0.85% (27 / 3,185)"],
        ],
        allowed_bold,
        col_widths_cm=[3.9, 1.3, 2.9, 1.8, 1.9, 5.0],
        shade_rows={11, 12},
        font_pt=7.6,
    )

    add_sec_heading(doc, "附录 B  运行时配置溯源、等预算分叉检验与各应用领域分项表现", level=1, allowed_bold=allowed_bold)
    add_booktabs_table(
        doc,
        "表 8：全量运行与受控实验组的运行器、容器镜像前缀、步数/时间上限、超时率、词元计量覆盖率与工具调用活跃度溯源总表。",
        ["全量运行 / 受控实验组", "运行器与模式", "镜像前缀", "主循环上限", "核验上限", "已评/阻塞/错", "超时数", "词元覆盖 / 工具活跃"],
        [
            ["OSW 2.0 DSH+中间件 (108)", "deepseek-harness (MW)", "75ea8f5e35fb", "600 s", "无", "96/10/2", "79/96", "96/96 词元; 84/96 工具 (558)"],
            [f"OSW 2.0 StateAct* 全量 ({v2_sa['n']})", "run_clean (StateAct*)", "8eb8192c1cb1", "180步/1800s", "3轮门禁", f"{v2_sa['evaluated']}/{v2_sa['blocked']}/{v2_sa['errors']}", f"{v2_sa['timed_out_in_evaluated']}/{v2_sa['evaluated']}", "100% 纯 HY4; 0 zen_ctl"],
            [f"OSW 2.0 Zen 全量 ({v2_zen['n']})", "run_clean (守卫 PAV)", "8eb8192c1cb1", "180步/1680+120s", "8步守卫", f"{v2_zen['evaluated']}/{v2_zen['blocked']}/{v2_zen['errors']}", f"{v2_zen['timed_out_in_evaluated']}/{v2_zen['evaluated']}", "100% 纯 HY4 (含核验)"],
            ["OSW-Ver. DSH+中间件 (369)", "deepseek-harness (MW)", "75ea8f5e35fb", "600 s", "无", "335/22/12", "81/335", "335/335 词元; 289/335 工具"],
            [f"OSW-Ver. StateAct* 全量 ({ow_sa['n_369']})", "run_clean (StateAct*)", "8eb8192c1cb1", "80步/600s", "3轮门禁", f"{ow_sa['evaluated']}/{ow_sa['blocked']}/{ow_sa['errors']}", f"{ow_sa['timeouts']}/{ow_sa['evaluated']}", "100% 纯 HY4; 0 zen_ctl"],
            [f"OSW-Ver. Zen 全量 ({ow_zen['n_369']})", "run_clean (守卫 PAV)", "8eb8192c1cb1", "80步/480+120s", "8步守卫", f"{ow_zen['evaluated']}/{ow_zen['blocked']}/{ow_zen['errors']}", f"{ow_zen['timeouts']}/{ow_zen['evaluated']}", "100% 纯 HY4 (含核验)"],
            ["GCBench 与四套外部基准 (2,220)", "deepseek-harness (MW)", "8bd30f / 75ea8f", "330-420 s", "无", "2198/16/6", "718/2198", "1782/2198 工具 (7,860 次)"],
            ["受控视觉/混合* (V50/S36)", "本地 pyautogui / Agent-S2", "8eb8192c1cb1", "40步/600-1800s", "无", "50/0/0; 34/2/0", "0-2", "100% 词元; 0/34 zen_ctl"],
            ["受控代码优先* (V50/S36)", "OpenHands/mini-SWE/StateAct", "8eb8192c1cb1", "80-180步/600-1800s", "3轮门禁(SA)", "50/0/0; 34/2/0", "0", "100% 词元; 0/34 zen_ctl"],
            ["受控官方商业 CLI (V50/S36)", "Codex v0.163 / Claude v2.1.332", "8eb8192c1cb1", "CLI/600; 1500s实测", "无", "50/0/0; 34/2/0", "2-4; 6-10", "46-48/50; 20-26/34 词元"],
            ["受控 Zen A0-A2 (V50/S36)", "zen_runner (无后置核验)", "8eb8192c1cb1", "80-180步/600; 1500s", "无", "50/0/0; 34/2/0", "0; 1-2", "100% 词元; 33-34/34 zen_ctl"],
            ["受控 Zen A3a / A3b (V50/S36)", "zen_runner (切分 / 守卫)", "8eb8192c1cb1", "450+150/1200+600; 480+120/1680+120", "8-18步", "50/0/0; 34/2/0", "2; 8 / 1", "100% 词元 (A3b 含核验)"],
        ],
        allowed_bold,
        font_pt=6.8,
    )

    def _dom_cell(dom_key: str, arm_key: str) -> str:
        return f"{v50_dom[dom_key][arm_key]['binary_pct']:.1f}"

    zn_dom_key = "zen_proj_anchor_hy4"
    sa_tot = f"{v50['stateact_hy4']['binary_pct']:.1f} / {v50['stateact_hy4']['mean_pct']:.1f}"
    zn_tot = f"{v50[zn_dom_key]['binary_pct']:.1f} / {v50[zn_dom_key]['mean_pct']:.1f}"

    dom_labels_361 = [
        ("libreoffice_writer", "LibreOffice Writer"),
        ("vlc", "VLC Media Player"),
        ("os", "System & File Management"),
        ("libreoffice_calc", "LibreOffice Calc"),
        ("thunderbird", "Thunderbird Mail"),
        ("vs_code", "VS Code"),
        ("gimp", "GIMP"),
        ("multi_apps", "Multi-Apps"),
        ("chrome", "Chrome Browser"),
        ("libreoffice_impress", "LibreOffice Impress"),
    ]
    dom_361_rows = [
        [dlbl, str(ow_zen["by_domain_361"][dk]["n"]), f"{ow_sa['by_domain_361'][dk]['binary_pct']:.2f}% / {ow_sa['by_domain_361'][dk]['mean_pct']:.2f}%", f"{ow_zen['by_domain_361'][dk]['binary_pct']:.2f}% / {ow_zen['by_domain_361'][dk]['mean_pct']:.2f}%"]
        for dk, dlbl in dom_labels_361
    ]
    dom_361_rows.extend([
        ["官方标准 361 题（二值 / 连续均分）", str(ow_zen["n_361"]), f"{ow_sa['binary_361_pct']:.2f}% / {ow_sa['mean_361_pct']:.2f}%", f"{ow_zen['binary_361_pct']:.2f}% / {ow_zen['mean_361_pct']:.2f}%"],
        ["全量 369 题（8 道外部 OAuth 计 0 分）", str(ow_zen["n_369"]), f"{ow_sa['binary_369_pct']:.2f}% / {ow_sa['mean_369_pct']:.2f}%", f"{ow_zen['binary_369_pct']:.2f}% / {ow_zen['mean_369_pct']:.2f}%"],
    ])

    add_booktabs_table(
        doc,
        f"表 9：纯 `HY4` 下 `StateAct*` 与 `Zen` 在 `OSWorld-Verified` 各应用领域的二值与连续均分对比（冻结镜像 `8eb8192c1cb1`，600 秒时限；Zen 精确总分 {ow_zen['score_sum_361_exact']:.4f}）。",
        ["应用软件领域", "官方题数", "StateAct* (二值 / 均分)", "Zen (二值 / 均分)"],
        dom_361_rows,
        allowed_bold,
        shade_rows={10},
        font_pt=8.0,
    )
    add_booktabs_table(
        doc,
        "表 10：净化容器固定 `HY4`（600 秒 / 80 步）下八款智能体配置在 `OSWorld-Verified-50` 各领域的二值通过率（%；Zen 列为统计参照组 A2）。",
        ["软件领域（每域 5 题）", "OS-Symphony*", "OpenHands*", "ScreenAgent*", "Codex CLI", "mini-SWE*", "Claude Code", "StateAct*", "Zen A2"],
        [
            ["Chrome Browser", "60.0", "60.0", "60.0", "60.0", "80.0", "80.0", _dom_cell("chrome", "stateact_hy4"), _dom_cell("chrome", zn_dom_key)],
            ["GIMP 图像编辑", "20.0", "0.0", "60.0", "80.0", "100.0", "80.0", _dom_cell("gimp", "stateact_hy4"), _dom_cell("gimp", zn_dom_key)],
            ["LibreOffice Calc", "20.0", "60.0", "80.0", "40.0", "40.0", "60.0", _dom_cell("libreoffice_calc", "stateact_hy4"), _dom_cell("libreoffice_calc", zn_dom_key)],
            ["LibreOffice Impress", "0.0", "20.0", "60.0", "80.0", "60.0", "40.0", _dom_cell("libreoffice_impress", "stateact_hy4"), _dom_cell("libreoffice_impress", zn_dom_key)],
            ["LibreOffice Writer", "40.0", "60.0", "100.0", "80.0", "80.0", "100.0", _dom_cell("libreoffice_writer", "stateact_hy4"), _dom_cell("libreoffice_writer", zn_dom_key)],
            ["Multi-Apps 跨应用", "40.0", "40.0", "20.0", "20.0", "60.0", "60.0", _dom_cell("multi_apps", "stateact_hy4"), _dom_cell("multi_apps", zn_dom_key)],
            ["System & OS 系统管理", "80.0", "60.0", "20.0", "80.0", "100.0", "100.0", _dom_cell("os", "stateact_hy4"), _dom_cell("os", zn_dom_key)],
            ["Thunderbird 邮件", "40.0", "20.0", "60.0", "80.0", "60.0", "60.0", _dom_cell("thunderbird", "stateact_hy4"), _dom_cell("thunderbird", zn_dom_key)],
            ["VLC 多媒体播放器", "80.0", "60.0", "20.0", "80.0", "80.0", "100.0", _dom_cell("vlc", "stateact_hy4"), _dom_cell("vlc", zn_dom_key)],
            ["VS Code 开发环境", "40.0", "40.0", "0.0", "40.0", "80.0", "80.0", _dom_cell("vs_code", "stateact_hy4"), _dom_cell("vs_code", zn_dom_key)],
            ["总计二值 / 均分 (%)", "42.0 / 42.0", "42.0 / 42.0", "48.0 / 48.0", "64.0 / 66.9", "74.0 / 76.9", "76.0 / 78.8", sa_tot, zn_tot],
        ],
        allowed_bold,
        shade_rows={10},
        font_pt=7.3,
    )
    if fk and fk.get("tasks_evaluated", 0) > 0:
        f_n = fk["tasks_evaluated"]
        f_s0 = fk["base_checkpoint_s0"]
        f_ct = fk["same_context_continuation"]
        f_vr = fk["fresh_context_verify"]
        f_pv = fk["paired_verify_vs_continuation"]
        add_booktabs_table(
            doc,
            f"表 11：`OSWorld-Verified-50`（N = {f_n}）等预算分叉检查点核验对比。两条分支在运行任何评分器之前从字节完全一致的 S_0 `docker commit` 镜像分叉（Verify 独胜 {f_pv['verify_only_wins']} 题 vs. Continuation 独胜 {f_pv['continuation_only_wins']} 题；Δ均分 = {f_pv['diff_mean_pp']:+.2f} pp，McNemar p = {f_pv['mcnemar_exact_p']:.4f}，置换 p = {f_pv['permutation_mean_p']:.4f}）。",
            ["分叉分支（固定 HY4）", "二值通过率", "连续均分", "修复 / 退化", "额外词元", "额外耗时"],
            [
                ["分叉前基线检查点 (S_0, <=68 步 / 420s)", f"{f_s0['binary_pct']:.2f}% ({f_s0['binary_passed']}/{f_n})", f"{f_s0['mean_pct']:.2f}%", "—", "—", "—"],
                ["分支 A：原上下文继续执行 (+8 步 / 180s)", f"{f_ct['binary_pct']:.2f}% ({f_ct['binary_passed']}/{f_n})", f"{f_ct['mean_pct']:.2f}%", f"+{f_ct['repairs_0_to_1']} / -{f_ct['regressions_1_to_0']}", f"{f_ct['avg_extra_tokens']/1e3:.1f}K", f"{f_ct['avg_extra_wall_s']:.1f} s"],
                ["分支 B：清洁上下文核验 Verify (+8 步 / 180s, 守卫)", f"{f_vr['binary_pct']:.2f}% ({f_vr['binary_passed']}/{f_n})", f"{f_vr['mean_pct']:.2f}%", f"+{f_vr['repairs_0_to_1']} / -{f_vr['regressions_1_to_0']}", f"{f_vr['avg_extra_tokens']/1e3:.1f}K", f"{f_vr['avg_extra_wall_s']:.1f} s"],
            ],
            allowed_bold,
            shade_rows={2},
            font_pt=7.9,
        )

    add_sec_heading(doc, "附录 C  跨底座模型扩展（HY3 vs. HY4）与原生纯终端基准边界", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "表 12 汇报了在 `OSWorld-Verified-50`（N = 50，评测器固定 `HY4`）上将五类智能体设计的基座由 `HY3` 扩展至 `HY4` 的对比结果。在原生环境本身已是纯文本终端或代码仓库补丁的基准上（`MiniWoB++` 128 环境 66.41%、`SWE-bench Verified` 500 题 56.60%、`Terminal-Bench 2.0` 89 题 43.82%、`SkillsBench` 87 题 32.18% -> 47.13%），隐藏桌面状态失配较小，性能上限主要取决于基座模型编程知识。",
    )
    add_booktabs_table(
        doc,
        "表 12：净化容器（600 秒 / 80 步，评测器固定 `HY4`；Zen 跨模型保持同一 A3b 异常守卫模式）下五类智能体在 `OSWorld-Verified-50` 上的跨底座模型（`HY3` vs. `HY4`）对比。",
        ["智能体设计（净化容器）", "环境交互方式", "HY3 二值通过率", "HY4 二值通过率"],
        [
            ["OSWorld-ScreenAgent* (本地复现)", "纯 pyautogui 像素点击", hy3_scr_b, "48.00% (24/50)"],
            ["Anthropic Claude Code (v2.1.332)", "官方商业终端客户端", hy3_cl_b, "76.00% (38/50)"],
            ["有界输出裁剪 Bash 循环 (A0)", "带输出裁剪的多轮 Bash 循环", hy3_raw_b, za0_vb],
            ["StateAct* (本地复现, Yang et al., 2026b)", "代码优先+子代理+结束门禁", hy3_sa_b, _fmt_arm(v50, "stateact_hy4", 50, False)[0]],
            ["Zen (本文异常守卫闭环 A3b)", "Project–Anchor–Verify 闭环 (全词元)", hy3_zn_b, za3b_vb],
        ],
        allowed_bold,
        shade_rows={4},
        font_pt=8.0,
    )

    all_paragraphs = list(doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                all_paragraphs.extend(cell.paragraphs)

    full_text = "\n".join(p.text for p in all_paragraphs)
    hits = [term for term in FORBIDDEN_TERMS if re.search(re.escape(term), full_text, flags=re.IGNORECASE)]
    if hits:
        raise RuntimeError(f"[STYLE_VIOLATION_ZH_DOCX] Forbidden terms detected: {hits}")

    for p in all_paragraphs:
        if p._p not in allowed_bold:
            for run in p.runs:
                if run.bold:
                    raise RuntimeError(
                        f"[BOLD_VIOLATION_ZH_DOCX] Unexpected bold run '{run.text}' in body paragraph: '{p.text[:80]}'"
                    )

    doc.save(str(OUT_DOCX))
    print(f"[SUCCESS] Saved Balanced Chinese ACL 2027 DOCX: {OUT_DOCX}")
    print(f"[GATE] ZH_DOCX_NO_BODY_BOLD_AND_STYLE_PASSED | chars={len(full_text)} | tables={len(doc.tables)}")
    return OUT_DOCX


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()
    build_manuscript(strict_complete=not args.allow_partial)
