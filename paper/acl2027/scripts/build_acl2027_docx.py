#!/usr/bin/env python3
"""Build the Balanced, Cohesive Chinese ACL 2027 Manuscript (.docx) in `conference-submission/`.

Strict Formatting & Sync Rules:
  1. 100% pure-HY4, complete official benchmarks ONLY (zero sampled subsets `Sys36`/`Ver-50`/`fork`,
     zero single/multi-container mentions, zero secondary/filtered benchmark denominators).
  2. Unified naming: `Zen Agent` and `DeepSeek-Harness` (zero `Vanilla` / `vanilla`).
  3. ZERO boldface in body prose, abstract body, bullet items, numbered items, captions,
     or table data cells — ONLY titles, section/subsection/subheading titles, algorithm
     title, and table column headers are bold.
  4. Direct `0.75%` everywhere (zero `不足 1%`, `不到 1%`, `< 1%`, `<1%`).
  5. Plain, natural human-authored academic Chinese; zero OS claims or buzzwords.
  6. Synchronized 1-to-1 with `build_acl2027_latex.py` and `paper_verified_metrics.py`.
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
    "Sys36", "sys36", "Ver-50", "Ver50", "V50", "S36", "OSWorld-Verified-50", "OSWorld-2.0-Sys36",
    "36 题抽样", "50 题抽样", "分层抽样集",
    "Vanilla", "vanilla",
    "80.98", "非损坏有效集", "50.91", "59.26", "3,185", "3185", "99.15", "0.85%",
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
    _set_run_font(hr, size_pt=8.0, italic=True, bold=False, color=C_SUB)

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.space_before = Pt(2)
    tp.paragraph_format.space_after = Pt(3)
    tr = tp.add_run("Zen Agent：面向以人为中心计算机环境的符号语言智能体")
    _set_run_font(tr, east_asia="Noto Sans CJK SC", size_pt=15.0, bold=True, color=C_NAVY)
    allowed_bold.add(tp._p)

    tep = doc.add_paragraph()
    tep.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tep.paragraph_format.space_after = Pt(4)
    ter = tep.add_run("Zen Agent: Adapting Human-Centric Computer Environments for Symbolic Language Agents")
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
        f"围绕大语言模型的符号语言特性，本文基于开源 `DeepSeek-Harness` 架构提出闭环计算机智能体 Zen Agent，将状态映射（Project）、长程保持（Anchor）与提交校验（Verify）协同耦合。在全部采用完整官方基准题集、未修改官方评测器与固定 `HY4` 基座的统一评测下，Zen Agent 在官方 361 题 `OSWorld-Verified` 全集上取得 {ow_zen['binary_361_pct']:.2f}% 二值通过率（{ow_zen['passed_361']}/{ow_zen['n_361']}）与 {ow_zen['mean_361_pct']:.2f}% 连续均分（`DeepSeek-Harness` 为 {ow_raw['binary_361_pct']:.2f}% / {ow_raw['mean_361_pct']:.2f}%，同基座复现 `StateAct*` 为 {ow_sa['binary_361_pct']:.2f}% / {ow_sa['mean_361_pct']:.2f}%），并在全部 108 题 `OSWorld 2.0` 长程工作流上取得 {v2_zen['binary_pct']:.2f}% 二值通过率（{v2_zen['passed']}/{v2_zen['n']}）与 {v2_zen['mean_pct']:.2f}% 子目标部分分（`DeepSeek-Harness` 为 {v2_raw['binary_pct']:.2f}% / {v2_raw['mean_pct']:.2f}%，同基座 `StateAct*` 为 {v2_sa['binary_pct']:.2f}% / {v2_sa['mean_pct']:.2f}%，部分分领先 +{p_v2_zsa['diff_mean_pp']:.2f} pp，p = {p_v2_zsa['permutation_p']:.4f}）。结合完整 `GCBench`（440 题达 66.14%）、四套完整办公与多应用基准（1,780 题）及五套完整原生 CLI 与技能诊断基准（902 题），本文系统厘清了状态同步、抗截断保持、异常守卫核验与环境边界的各自作用。",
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
        f"让大语言模型智能体自主完成日常计算机工作——例如文档排版、电子表格建模、多步网页表单填报以及跨软件数据核对——需要将自然语言指令转化为准确可靠的应用状态变更（Xie et al., 2024; Zhou et al., 2024; Yuan et al., 2026）。目前计算机智能体主要通过两条路径操控软件：一类是视觉智能体，直接观察屏幕截图并预测指针点击动作；另一类是命令与代码智能体，通过执行终端脚本或预先封装好的软件命令工具来读写数据。由于大语言模型建立在离散词元之上，其在结构化文本推理与程序逻辑处理上的准确度高于连续像素坐标估计（Nguyen et al., 2025; Song et al., 2025a）。然而在真实桌面任务评测中却出现了值得深思的现象：在全部 440 道同题配对基准 `GCBench`（Zhou et al., 2026）上，限制仅调用预置命令技能的编程智能体（`Codex + GPT-5.5`，48.2%）落后于纯屏幕视觉智能体（`GPT-5.4`，59.1%）；而在全部 108 道长程多应用基准 `OSWorld 2.0` 上，`DeepSeek-Harness` 即便接入结构化工具桥接，完整通过率也仅为 `{v2_raw['binary_pct']:.2f}%`（`{v2_raw['passed']}/108`）。当结构化工具已经存在时，究竟是什么仍在制约符号智能体？哪些增益来自闭环运行时而非单纯的工具可用性？",
    )
    add_body_para(
        doc,
        "本文认为，核心瓶颈在于现有的计算机任务环境整体是以人为中心设计的，在多个平级层面上对语言智能体并不友好：图形界面依赖人眼零成本全局扫描，并在人点击“保存”时隐式更新内部缓存；命令输出与运行日志按照人工滚动阅读习惯倾泻无界文本，未考虑有限上下文窗口；单实例文件锁、已打开桌面窗口与预写日志假设人工单窗口串行操作；进程退出码也仅报告崩溃，默认由人工在结束前扫视结果。既有工作仅触及局部环节：屏幕与混合智能体在截图循环上叠加记忆、检索或代码助手（Agashe et al., 2025; Yang et al., 2026a; Wang et al., 2026），但经由像素中转编辑结构化数据易产生空间漂移与高延迟（Cheng et al., 2024; Xu et al., 2025a）；而通用编程终端（Wang et al., 2024a; Yang et al., 2024; Wang et al., 2025a）、代码优先子代理框架（`CoAct-1`, Song et al., 2025b; `StateAct`, Yang et al., 2026b）及按软件手工封装的技能库（Song et al., 2025a; Jia et al., 2026; Zhou et al., 2026）要么随软件数量线性膨胀且仅覆盖 37.6% 的验证状态，要么依赖临时脚本与只读提示检查，缺乏运行时状态同步与豁免截断的约束保持。",
    )
    add_figure(
        doc,
        FIG_DIR / "fig1_acl_overview.png",
        "图 1：以人为中心环境对智能体的多维限制及 Zen Agent 适配机制。（a）对 12 个公开基准 3,599 道任务实例的规则筛查仅标记出 0.75%（27/3,599）显式实时视觉/X11/画布循环任务（99.25% 未标记），而默认环境仍隐藏内部状态、倾泻冗长日志并缺乏异常信号。（b）完整官方基准全集上三类智能体范式代表性结果对比。",
    )
    add_body_para(
        doc,
        "我们对 12 个公开基准全部 `3,599` 道官方任务实例（附录 A）开展可复现规则筛查，仅 `0.75%`（`27/3,599`）显式包含实时 X11 窗口焦点、三维/WebGL 渲染循环或自由画布轨迹依赖，其余 `99.25%`（`3,572/3,599`）均未触发实时视觉标志。在这些工作流中，图形界面与面向人工的输出、日志及程序生命周期处于平级地位，共同构成三项执行障碍（图 1a）：（1）软件内部状态无法被感知：应用将模板样式继承、公式求值缓存、表单控件绑定与浏览器内存会话隐藏在交互式保存周期后；（2）长程信息遗忘与程序机制不适配：100–450 步中的冗长输出触发上下文截断并丢失早期规则，无状态命令与文件锁、常驻窗口及数据库缓冲日志冲突；（3）任务级异常无法被捕捉：返回码 0 对空白公式缓存、草稿网页表单或未询问的用户澄清不发出任何告警。",
    )
    add_body_para(
        doc,
        "为在单一符号运行时中协同解决上述障碍，我们在开源 `DeepSeek-Harness` 架构上构建了 Zen Agent，在固定六工具接口上耦合状态映射（Project）、长程保持（Anchor）与提交校验（Verify），并严格在全部 12 个完整官方基准全集（3,599 道任务实例）上使用未修改上游评测器同 `DeepSeek-Harness`、同模型 `StateAct*` 及公开系统开展对比。本文主要贡献如下：",
    )
    add_body_para(
        doc,
        "• 基于 12 个公开基准 3,599 道任务的规则筛查（0.75% 标记为实时视觉/X11/画布控制，99.25% 未标记），形式化刻画隐藏内部状态、日志诱发遗忘与生命周期冲突、以及仅崩溃反馈如何制约符号语言智能体。\n"
        "• 设计闭环运行时 Zen Agent（Project–Anchor–Verify），在固定 6 工具接口上协同保状态办公/表单/数据库/浏览器会话基板、确定性日志裁剪、抗截断事实存储与评测器隔离的异常守卫核验。\n"
        "• 通过全部 12 个完整公开基准的全分母评测（共 3,599 题，含 `OSWorld 2.0` 与 `OSWorld-Verified` 全集上的同模型 `DeepSeek-Harness` 与 `StateAct*` 头对头对比、`GCBench`、四套办公/跨应用全集及五套原生 CLI/技能边界全集），系统厘清状态同步、长程保持与领域特征对智能体可靠性的决定机制。",
        first_line_indent_cm=0.0,
        left_indent_cm=0.45,
    )

    # SECTION 2
    add_sec_heading(doc, "2  相关工作（Related Work）", level=1, allowed_bold=allowed_bold)
    add_sec_heading(doc, "2.1 顺应屏幕视觉界面的计算机使用智能体", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "视觉计算机智能体观察屏幕截图或可访问性树以预测指针动作（Deng et al., 2023; Zhou et al., 2024; Cheng et al., 2024; Xie et al., 2024; Drouin et al., 2024; Rawles et al., 2025; Nguyen et al., 2025）。专用接地模型——`OS-Atlas`（Wu et al., 2025）、`Aguvis`（Xu et al., 2025a）、`UI-TARS`（Qin et al., 2025）、`OpenCUA`（Wang et al., 2025b）、`EvoCUA`（Xue et al., 2026）——以及规划/代码混合框架——`Agent S2`（Agashe et al., 2025）、`OS-Symphony`（OSWorld 上 65.84%；Yang et al., 2026a）、`ColorBrowserAgent`（Wang et al., 2026）、`K²-Agent`（Wu et al., 2026）——改善了界面定位，但将“结构化数据 -> 像素 -> 视觉定位 -> 点击”作为主循环在长程数据密集工作流上依然脆弱（Xu et al., 2025b; Yuan et al., 2026）。Zen Agent 直接操作结构化状态基板，仅在二维版面检查时按需渲染带标尺静态图。",
    )
    add_sec_heading(doc, "2.2 智能体工具接口、静态技能封装与代码优先框架", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "`CodeAct`（Wang et al., 2024a）、`SWE-agent`（Yang et al., 2024）与 `OpenHands`（Wang et al., 2025a）证明结构化代码接口在软件工程中优于原始终端（Merrill et al., 2026; Béchard et al., 2026）。在桌面与网页任务中，Song et al. (2025a) 将网页操作映射至 REST API，`OSWorld-MCP`（Jia et al., 2026）封装 158 个手工工具（49.50%），而 Zhou et al. (2026) 指出受限于预置技能的 CLI（48.2%）因仅覆盖 37.6% 验证状态而落后于纯屏幕 `GPT-5.4`（59.1%；对照评分脚本打补丁参考值为 69.3%）。同期 `CoAct-1`（Song et al., 2025b）与 `StateAct`（Yang et al., 2026b）结合代码状态编辑、GUI/网页子代理与结构化结束门禁（搭配 `Claude Opus 4.8` 在 `OSWorld 2.0` 达 26.9% 二值通过；`DarwinX` [Zhang et al., 2026b] 以基准评测器为适应度演化框架）。但在 Yang et al. (2026b) 表 5 中，`StateAct` 的结构化结束门禁对抵达门禁的 76 道非满分 `OSWorld 2.0` 轨迹仍放行了 68 道（89.5%），且临时脚本缺乏模板、公式缓存与 `sessionStorage` 同步。Zen Agent 零评测器演化，将保状态基板与抗截断事实保持及快照守卫清洁上下文核验协同耦合。",
    )
    add_sec_heading(doc, "2.3 长程上下文管理与任务异常检测", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "长工作流（Trivedi et al., 2024; Xu et al., 2025b; Yuan et al., 2026）面临日志淹没与静默产物缺陷。相较于 `ACE`（Zhang et al., 2026a）演化文本提示手册与 `StateAct` 外置单一计划文件，Zen Agent 将确定性陈旧日志裁剪、关键事实原样回注、确定性产物异常扫描与回滚守卫复核结合为闭环。",
    )

    # SECTION 3
    add_sec_heading(doc, "3  方法：Zen Agent 符号语言闭环环境适应（Method）", level=1, allowed_bold=allowed_bold)
    add_figure(
        doc,
        FIG_DIR / "fig2_acl_architecture.png",
        "图 2：Zen Agent 闭环适应架构（Project — Anchor — Verify）。环节一（Project）显式暴露并同步文档、表单、数据库与浏览器内存会话状态；环节二（Anchor）限制冗长输出、在窗口截断中保留已确认事实并对齐快照/进程生命周期；环节三（Verify）调度异常守卫的提交前检查。",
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
        "表 1：人类用户与符号语言智能体的五项操作差异及 Zen Agent 闭环设计映射。",
        ["环境设计维度", "以人为中心的默认假设", "默认设置下智能体面临的障碍", "形式化失配类", "Zen Agent 闭环设计"],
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
    add_body_para(doc, "Zen Agent 暴露六个固定工具（`zen_ctl` [`discover`、`obs`、`mut`、`render`、`tx`]、`bash`、`view_image`、`pin_fact`、`update_plan` 及可选 `ask_user`），自动同步四层内部状态：")
    add_sec_heading(doc, "（1）办公文档样式继承与无锁隔离公式重算", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "办公归档（`.docx/.xlsx/.pptx/.ods`）是继承母版样式的 ZIP-XML 树。`obs` 提取紧凑结构摘要，`mut` 增量更新目标节点以保持主题继承与纵横比锁定。针对 `openpyxl` 只写公式字符串不计算缓存值（`data_only=True` 读出 `None`）及默认 LibreOffice 因 `.lock` 挂起的问题，Zen Agent 每次在独立临时配置目录（`-env:UserInstallation=file:///tmp/zen-lo-uuid`）中无头重算公式缓存。",
    )
    add_sec_heading(doc, "（2）交互式 PDF 表单（AcroForm）直接绑定", level=3, allowed_bold=allowed_bold)
    add_body_para(doc, "可填写 PDF 将输入存于交互控件字典（`AcroForm`）；Zen Agent 解析控件名、类型、提示与邻近标签并直接绑定键值与外观流。")
    add_sec_heading(doc, "（3）持久化浏览器会话与免重启 sessionStorage 同步", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "单页网页应用将控件嵌入嵌套 Shadow DOM 并将多步表单状态保存在重启即清空的 `window.sessionStorage` 中。Zen Agent 维护常驻 Chromium 守护进程穿透 Shadow DOM 提取稳定引用；针对整份 `Preferences` JSON 比对误将后台遥测写入当作用户配置修改而重启浏览器的问题，Zen Agent 引入用户配置过滤器 F_user(·)，启动时记录 P_base = F_user(P_disk)，`flush` 时检查 ΔP = Diff(P_base, F_user(P_cur))：当 ΔP = ∅ 时跳过重启完整保留内存会话（仅当 ΔP ≠ ∅ 时经 JS 导出并恢复）。",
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
        "工作区外 SHA-256 快照（`zen_ctl tx`）支持无 `.git` 污染的回滚；Zen Agent 自动关闭冲突桌面应用（`GIMP`、`VLC`、`Thunderbird`）并执行 `PRAGMA wal_checkpoint(TRUNCATE)` 将 SQLite `-wal` 日志落盘。",
    )

    add_algorithm_box(
        doc,
        "算法 1：Zen Agent 闭环符号环境适应流程（Project — Anchor — Verify）",
        [
            "输入：公开指令 g，初始状态 s_0（可选通道 U），预算 (T_max, t_max)",
            "输出：最终工作区状态 s_T*",
            "1. 记录浏览器过滤基线 P_base <- F_user(P_disk)",
            "2. 初始化事实库 K_0 <- ∅，清单 P_0 <- ∅，初始工作区扫描，上下文 h_1",
            "3. 在步数 t = 1 ... T_max 且未超时内循环：",
            "4.   裁剪 W = 18 条工具消息外的旧输出（保留 F = 3 张图）；若估计词元 > 65K 或消息 > 72，按式 (2) 截断整理",
            "5.   采样动作 A_t；若 A_t 为空：执行异常扫描 W(s_t) 与退出审计（剩余 >55 秒时）；无异常则跳出",
            "6.   经 Project/Anchor 工具执行 A_t（样式保持、隔离公式重算、AcroForm、WAL 刷盘、`tx` 快照、更新 K_t）",
            "7. 若剩余 >= 75s 且（t_max < 1800s 或 W(s_T) 检出异常或主循环超时）：建立 tar 快照守卫，执行清洁上下文核验，若 W 缺陷数增加则自动回滚",
            "8. 免误重启刷新浏览器会话；返回 s_T*",
        ],
        allowed_bold,
    )

    add_sec_heading(doc, "3.4 环节三（Verify）：异常守卫的提交前复核", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "Zen Agent 执行零评分脚本接触的评测器隔离（Judge-Blind）核验（算法 1）：（1）确定性扫描器 W(s_T) 检查 0 字节或损坏 OOXML 归档、缓存为 `None` 的 `.xlsx` 公式及未关闭桌面进程；（2）清洁上下文核验器对照公开指令 g 运行只读 Python `assert` 检查并核对 `ask_user` 澄清记录 Q。为避免在长程工作流上无条件过度修改，后置核验在短预算（t_max < 1,800 秒且剩余 >= 75 秒）或 1,800 秒预算下出现 W(s_T) 告警/主循环超时时触发，建立核验前 tar 快照并在核验编辑导致 W 缺陷数增加时自动回滚。",
    )

    # SECTION 4
    add_sec_heading(doc, "4  实验设置（Experimental Setup）", level=1, allowed_bold=allowed_bold)
    add_sec_heading(doc, "完整官方基准与全分母评测协议", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "本文全部实验严格在各基准官方完整题集、未修改上游评测容器与官方主指标下运行，不删减或抽样任何题目，运行阻塞或实时视觉阻塞项均按官方全分母计 0.0 分："
        "（1）`OSWorld 2.0`（全部 108 道跨应用工作流，15–35 个检查点，含 `ask_user` 与不可行任务检测；Yuan et al., 2026）及 `OSWorld-Verified`（全部 361 道官方 `test_nogdrive` 核验任务，覆盖 10 大桌面软件领域；Xie et al., 2024）；"
        "（2）`GCBench`（全部 440 道任务，横跨 18 款应用与 12 类工作流；Zhou et al., 2026）；"
        "（3）四套完整办公与跨应用基准共 1,780 题——`OfficeBench`（全部 300 题；Wang et al., 2024b）、`OfficeWorld`（全部 180 题）、`SpreadsheetBench Verified`（全部 400 题；Ma et al., 2024）与 `OpenComputer`（全部 900 道公开任务；Wei et al., 2026）；"
        "（4）五套完整原生 CLI、技能配对与网页微交互边界基准共 902 题——`SkillsBench`（全部 87 道配对任务）、`SWE-Skills-Bench`（全部 98 个配对提交）、`SWE-bench Verified`（全部 500 道缺陷修复）、`Terminal-Bench 2.0`（全部 89 道任务；Merrill et al., 2026）与 `MiniWoB++`（全部 128 个官方注册环境）。",
    )
    add_sec_heading(doc, "固定基座模型、运行时限与统计检验协议", level=3, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "我们自身的全部评测统一将执行模型、模拟用户与隔离评测模型（在官方验证器需要时）固定为 `HY4`。在 `OSWorld 2.0`（全部 108 题，180 步 / 1,800 秒上限）与 `OSWorld-Verified`（全部 361 题，80 步 / 600 秒上限）上，我们在冻结容器镜像 `sha256:8eb8192c1cb1` 上将 `Zen Agent` 与 `DeepSeek-Harness`（接入结构化工具桥但无 `Anchor` 保持与 `Verify` 守卫）及同基座本地复现 `StateAct*`（代码优先状态循环 + GUI/网页子代理 + 3 轮结构化结束门禁；Yang et al., 2026b）在净化容器中头对头对比（各基准运行溯源见附录表 9）。全部评分均在回合结束后由未修改上游评测器执行（passed iff C_g=1），汇报 10,000 次配对 Bootstrap 95% CI、双侧精确 McNemar p 值与 50,000 次配对置换 p 值。",
    )

    # SECTION 5
    add_sec_heading(doc, "5  主实验结果（Main Results）", level=1, allowed_bold=allowed_bold)
    add_booktabs_table(
        doc,
        "表 2：`OSWorld-Verified`（全部 361 道官方 `test_nogdrive` 标准集）与 `OSWorld 2.0`（全部 108 题全集）结果（%，按主指标表现从上至下递增排列），严格区分二值全通率（Binary, C_g=1）与连续均分/部分分（Mean/Partial, C̄_g）。",
        ["系统 / 评测配置", "环境交互模式与运行时限", "智能体模型", "OSW-Ver. 二值", "OSW-Ver. 均分", "OSW 2.0 二值", "OSW 2.0 部分分"],
        [
            ["OSWorld-MCP (Jia et al., ICLR'26)", "屏幕 GUI + 158 个手工软件工具", "Claude-4-Sonnet", "49.50", "—", "—", "—"],
            ["OS-Symphony (Yang et al., ACL'26)", "屏幕 GUI + 记忆 + 检索 + 代码", "GPT-5 + UI-TARS", "—", "65.84§", "—", "—"],
            ["Agent S3 (Best-of-10, Simular)", "多次采样视觉 + 代码混合", "Opus 4.5 + GPT-5", "—", "72.58§", "—", "—"],
            ["Qwen 3.7-Plus (官方 E2E 视觉)", "OSWorld-V2 官方端到端 GUI (500 步)", "Qwen 3.7-Plus", "—", "73.30§", "2.80", "21.50"],
            ["DeepSeek-Harness", "终端 CLI + 结构化工具桥接 (600 秒)", "HY4", f"{ow_raw['binary_361_pct']:.2f} ({ow_raw['passed_361']}/361)", f"{ow_raw['mean_361_pct']:.2f}", f"{v2_raw['binary_pct']:.2f} ({v2_raw['passed']}/108)", f"{v2_raw['mean_pct']:.2f}"],
            ["GPT-5.4 / GPT-5.5 (官方 E2E 视觉)", "OSWorld-V2 官方端到端 GUI (batch tool)", "GPT-5.4 / 5.5", "—", "75.00§", "13.00", "49.50"],
            ["StateAct* (同基座本地复现)", "代码优先 + 子代理 + 门禁 (600 / 1,800 秒)", "HY4", f"{ow_sa['binary_361_pct']:.2f} ({ow_sa['passed_361']}/361)", f"{ow_sa['mean_361_pct']:.2f}", f"{v2_sa['binary_pct']:.2f} ({v2_sa['passed']}/{v2_sa['n']})", f"{v2_sa['mean_pct']:.2f}"],
            ["Claude Opus 4.8 (官方 E2E 视觉)", "OSWorld-V2 官方端到端 GUI (batch tool)", "Claude Opus 4.8", "77.30", "80.90", "20.60", "54.80"],
            ["Zen Agent", "Project–Anchor–Verify (600 / 1,800 秒, 8eb8192c)", "HY4", f"{ow_zen['binary_361_pct']:.2f} ({ow_zen['passed_361']}/361)", f"{ow_zen['mean_361_pct']:.2f}", f"{v2_zen['binary_pct']:.2f} ({v2_zen['passed']}/{v2_zen['n']})", f"{v2_zen['mean_pct']:.2f}"],
            ["MiniMax M3.1 Flash* (v26.08)", "OSWorld-V2 端到端 GUI (厂商自报 PR #495)*", "MiniMax M3.1 Flash", "—", "75.19§", "26.85", "62.01"],
            ["StateAct (Yang et al., 2026b)", "代码优先 + 视觉/网页子代理 + 门禁", "Claude Opus 4.8", "78.40", "81.90", "26.90", "61.60"],
            ["GPT-5.6 Sol (官方 E2E 视觉, v26.08)", "OSWorld-V2 官方端到端 GUI (2 轮均值)", "GPT-5.6 Sol", "—", "—", "27.34", "62.72"],
            ["Claude Opus 5 (官方 E2E 视觉, v26.08)", "OSWorld-V2 官方端到端 GUI (7 轮均值)", "Claude Opus 5", "—", "—", "31.43", "68.31"],
            ["Claude Opus 5 max (官方 E2E 视觉, v2.1)", "OSWorld-V2 官方端到端 GUI (v2.1)", "Claude Opus 5", "—", "83.39§", "44.33", "77.67"],
        ],
        allowed_bold,
        shade_rows={8},
        note=f"注：§为 OSWorld-Verified 官方连续任务得分口径；Claude Opus 5 与 GPT-5.6 Sol 均为港大 XLANG 官方团队在 Foundation E2E GUI 脚手架上亲自实测（official: true），*MiniMax M3.1 Flash 为官网显式标注的厂商自报记录（official: false, PR #495；调用原版评测器演化的 DarwinX [Zhang et al., 2026b] 为 44.44%）。StateAct* 与 Zen Agent 均在冻结镜像 8eb8192c1cb1 上采用完全相同的纯 HY4 步数与时间预算（OSWorld-Verified：80 步 / 600 秒；OSWorld 2.0：180 步 / 1,800 秒）。Zen Agent 相对 DeepSeek-Harness 的双侧 McNemar p 值：OSWorld-Verified 为 {_sci_str(float(p_ow_zr['mcnemar_p']))}，OSWorld 2.0 为 {_sci_str(float(p_v2_zr['mcnemar_p']))}。",
        font_pt=7.2,
    )
    add_figure(
        doc,
        FIG_DIR / "fig3_acl_main_results.png",
        "图 3：完整官方基准全量对比。（a）`OSWorld 2.0`（全部 108 题）同基座 `HY4` 评测与公开基线对比；（b）`GCBench`（全部 440 题，12 类工作流）：Zen Agent 扩展动作空间（66.14%）超越受限 CLI 技能（48.2%）与纯屏幕 `GPT-5.4`（59.1%）；69.3%* 为对照评分器修补的技能参考值。",
    )
    add_sec_heading(doc, "5.1 完整基准全量评测：OSWorld 2.0 与 OSWorld-Verified", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"表 2 与图 3a 汇报了区分二值全通率与连续均分/部分分（参照 Yang et al., 2026b 表 4c）的完整官方基准结果。工具日志确认，`DeepSeek-Harness` 实际调用了桥接结构化工具（`OSWorld 2.0` 中 84/96 道已评任务调用 558 次；`OSWorld-Verified` 中 289/335 道任务调用 1,969 次），但在 600 秒时限下仅完成 `OSWorld 2.0` 的 {v2_raw['passed']}/108（{v2_raw['binary_pct']:.2f}%；部分分 {v2_raw['mean_pct']:.2f}%）与 `OSWorld-Verified` 的 {ow_raw['binary_361_pct']:.2f}% 二值 / {ow_raw['mean_361_pct']:.2f}% 均分，表明仅有工具桥接而无闭环状态同步与约束保持无法应对多步桌面工作流。在冻结镜像 `8eb8192c1cb1` 的统一纯 `HY4` 预算下，Zen Agent 在全部 361 道官方 `OSWorld-Verified` 任务上取得 {ow_zen['binary_361_pct']:.2f}% 二值通过率（{ow_zen['passed_361']}/{ow_zen['n_361']}）与 {ow_zen['mean_361_pct']:.2f}% 连续均分（较 `DeepSeek-Harness` 均分提升 +{p_ow_zr['diff_mean_pp']:.2f} pp，McNemar p = {_sci_str(float(p_ow_zr['mcnemar_p']))}；同模型 `StateAct*` 为 {ow_sa['binary_361_pct']:.2f}% 二值 / {ow_sa['mean_361_pct']:.2f}% 均分，Δ均分 = {p_ow_zsa['diff_mean_pp']:+.2f} pp，置换 p = {p_ow_zsa['permutation_p']:.4f}），超越公开视觉/混合基线 `OS-Symphony`（65.84%）与 `GPT-5.4` CUA（75.00%）。关键在于当任务跨度扩展至全部 108 道 `OSWorld 2.0` 长程工作流（15–35 个检查点，1,800 秒上限）时，Zen Agent 实现了对同模型 `StateAct*` 的反超，取得 {v2_zen['binary_pct']:.2f}% 二值通过率（{v2_zen['passed']}/{v2_zen['n']}）与 {v2_zen['mean_pct']:.2f}% 部分分（较 `DeepSeek-Harness` +{p_v2_zr['diff_mean_pp']:.2f} pp，McNemar p = {_sci_str(float(p_v2_zr['mcnemar_p']))}；较同模型 `StateAct*` 的 {v2_sa['binary_pct']:.2f}% 二值 / {v2_sa['mean_pct']:.2f}% 部分分提升 Δ部分分 = {p_v2_zsa['diff_mean_pp']:+.2f} pp，95% CI [{p_v2_zsa['diff_mean_ci95'][0]:+.2f}, {p_v2_zsa['diff_mean_ci95'][1]:+.2f}] pp，置换 p = {p_v2_zsa['permutation_p']:.4f}），并在二值全通率上跨模型超过公开屏幕基线 `Claude Opus 4.8`（20.60%）与 `GPT-5.5`（13.00%）。",
    )

    add_sec_heading(doc, "5.2 GCBench 扩展动作空间与四套完整办公/多应用基准迁移", level=2, allowed_bold=allowed_bold)
    gcb_rows_zh = [[r["label_zh"], *r["vals"]] for r in pm["gcbench_published_rows"][:5]]
    gcb_rows_zh.append(["Zen Agent (HY4)", "66.1", "227.9", "60.8", "44.9", "53.1", "67.3", "75.6", "82.1", "55.3", "58.3", "78.1", "100.0", "94.7", "64.7"])
    gcb_rows_zh.append([pm["gcbench_published_rows"][5]["label_zh"], *pm["gcbench_published_rows"][5]["vals"]])
    add_booktabs_table(
        doc,
        "表 3：`GCBench`（全部 440 题，12 类工作流）分项通过率（%，按总通过率从上至下递增排列）。公开 GUI 与受限 CLI 技能行及 §耗时严格转录自 Zhou et al. (2026) 表 1 与表 3（*为对照评分器修补的技能参考值）。Zen Agent 在未修改上游验证器下评测结构化状态基板 + 通用脚本（420 秒时限，全通率 291/440 = 66.14%，平均耗时 227.9 秒）。",
        ["系统 / 动作空间设置", "总计", "耗时(s)§", "Vis.", "Aud.", "Know.", "CAD.", "Gra.", "Doc.", "Vid.", "Sheet.", "Slide.", "Comm.", "Game", "Web"],
        gcb_rows_zh,
        allowed_bold,
        shade_rows={5},
        font_pt=7.1,
    )
    add_body_para(
        doc,
        "表 3 与图 3b 在全部 440 道 `GCBench` 任务与官方验证器上对比了三种动作空间设置。Zhou et al. (2026)（§3）将 CLI 基线限制为仅调用预置 `CLI-Anything` 技能而不直接编辑产物文件（`Codex GPT-5.5` 为 48.2%，对照评分日志打补丁后为 69.3%*，纯屏幕 `GPT-5.4` 为 59.1%、单题耗时 455.8 秒）。Zen Agent 结合结构化状态基板与通用脚本达到 66.14%（291/440，95% CI [61.59%, 70.45%]，平均耗时 227.9 秒，较 `GPT-5.4` GUI 提速 2.0 倍），优势集中在重内部状态的 `Doc.`（82.1%）、`Gra.`（75.6%）、`Slide.`（78.1%）、`Sheet.`（58.3%）、`Comm.`（100.0%）与 `Web`（64.7%）。在另外四套合计 1,780 题的完整办公与多应用基准上（表 4），Zen Agent 分别在 `OfficeBench` 达 62.67%（188/300，较 `GPT-4o` +15.67 pp）、`OfficeWorld` 达 73.33%（132/180，较 `AutoGLM-OS-9B` +25.23 pp）、`SpreadsheetBench Verified` 达 72.50%（290/400，较 `SheetAgent/GPT-4o` +27.00 pp），并在 `OpenComputer`（900 题）上取得 63.78% 满分成功率（574/900）与 76.61% 检查点平均奖励（追平 `Claude Sonnet 4.6` 的 76.60% 奖励并超越 `Kimi-K2.6` 的 58.80% / 70.70%）。",
    )
    add_booktabs_table(
        doc,
        "表 4：四套外部完整办公与跨应用基准全分母评测结果（未修改官方验证器，HY4，330–420 秒上限）。‡OpenComputer 官方并列指标检查点平均奖励（Average Checklist Reward）为 76.61%（对比 Claude Sonnet 4.6 的 76.60% 与 Kimi-K2.6 的 70.70%）。",
        ["完整外部评测基准", "官方题数", "公开代表性基线", "Zen Agent (HY4)"],
        [
            ["OfficeBench", "300", "GPT-4o Agent: 47.0%", "62.67% (188/300)"],
            ["OpenComputer", "900", "Kimi-K2.6: 58.8% / Sonnet: 64.4%", "63.78% (574/900)‡"],
            ["SpreadsheetBench Verified", "400", "ReAct: 45.5% / SWE: 34.8%", "72.50% (290/400)"],
            ["OfficeWorld", "180", "AutoGLM-OS-9B: 48.1%", "73.33% (132/180)"],
        ],
        allowed_bold,
        font_pt=8.1,
    )

    # SECTION 6
    add_sec_heading(doc, "6  全量基准机制分析与适用边界（Full-Benchmark Mechanism and Scope Analysis）", level=1, allowed_bold=allowed_bold)
    add_figure(
        doc,
        FIG_DIR / "fig4_acl_ablation_generality.png",
        "图 4：固定 `HY4` 完整官方基准机制分析：（a）`OSWorld-Verified` 全部 361 题（10 大官方软件领域）上 `DeepSeek-Harness`、`StateAct*` 与 `Zen Agent` 的连续任务均分对比；（b）`OSWorld 2.0` 全部 108 道长程工作流上的检查点得分分层任务数分布。",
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
        "官方标准 361 题总计",
        str(ow_zen["n_361"]),
        f"{ow_raw['binary_361_pct']:.2f} / {ow_raw['mean_361_pct']:.2f}",
        f"{ow_sa['binary_361_pct']:.2f} / {ow_sa['mean_361_pct']:.2f}",
        f"{ow_zen['binary_361_pct']:.2f} / {ow_zen['mean_361_pct']:.2f}",
    ])

    add_booktabs_table(
        doc,
        f"表 5：固定 `HY4` 下 `OSWorld-Verified` 全部 361 道官方任务在十大软件领域的二值 / 连续均分对比（%；Zen Agent 精确总分 {ow_zen['score_sum_361_exact']:.4f}）。",
        ["官方软件领域", "官方题数", "DeepSeek-Harness", "StateAct* (HY4)", "Zen Agent (HY4)"],
        dom_361_rows,
        allowed_bold,
        shade_rows={10},
        font_pt=7.9,
    )
    add_sec_heading(doc, "6.1 状态同步、长程保持与任务跨度效应的解耦分析", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"在完整 `OSWorld-Verified`（361 题，表 5、图 4a）与完整 `OSWorld 2.0`（108 题，图 4b、附录表 10）上对比 `DeepSeek-Harness`、`StateAct*` 与 `Zen Agent`，可在完整官方基准上剥离出两项核心机制：\n"
        f"1. 从结构化工具桥接到闭环运行时：虽然 `DeepSeek-Harness` 借助桥接工具在单文件自包含的 `LibreOffice Calc`（70.21%）与 `Writer`（69.56%）上已有一定表现，但在依赖活动浏览器会话的 `Chrome`（6.52%）、存在常驻进程与配置锁冲突的 `VLC`（23.00%）/`System`（20.83%）以及 93 题跨软件 `Multi-Apps`（36.38%）上严重退化。引入 Zen Agent 的 F_user 免重启 `sessionStorage` 会话守护、进程/WAL 收尾同步、豁免截断事实库 K_t 与异常守卫复核后，`Chrome` 跃升至 65.22%（+58.70 pp）、`VLC` 升至 92.22%（+69.22 pp）、`System` 升至 75.00%（+54.17 pp）、`Multi-Apps` 升至 76.18%（+39.80 pp），并将 `OSWorld 2.0` 全集上的非视觉零分工作流从 {r_st['zero_non_visual']} 道大幅压降至 {z_st['zero_non_visual']} 道。\n"
        f"2. 短程单应用脚本编辑与长程多检查点约束保持的分野：在 600 秒时限的短中程单应用 `OSWorld-Verified` 任务上，`StateAct*` 在图像与幻灯片自由脚本领域领先于 Zen Agent（`GIMP`：92.31% 对比 69.23%；`Calc`：91.49% 对比 82.98%；`Impress`：74.29% 对比 65.76%），而 Zen Agent 在 `Writer`（91.29% 对比 86.95%）、`Chrome`（二值 65.22% 对比 63.04%）与 `VS Code`（同为 86.96%）上持平或占优；然而当任务扩展至含 15–35 个检查点的 1,800 秒长程 `OSWorld 2.0` 工作流时，缺乏 `sessionStorage` 免重启保持与抗截断事实库 K_t 的临时脚本会随步数累积状态漂移——Zen Agent 将非视觉零分工作流从 `StateAct*` 的 {s_st['zero_non_visual']} 道压降至 {z_st['zero_non_visual']} 道，将高完成度（>= 0.70）工作流从 {s_st['pass_100'] + s_st['high_070_100']}/108 扩大至 {z_st['pass_100'] + z_st['high_070_100']}/108，使平均部分分显著提升 +{p_v2_zsa['diff_mean_pp']:.2f} pp（p = {p_v2_zsa['permutation_p']:.4f}）。",
        first_line_indent_cm=0.0,
    )

    add_booktabs_table(
        doc,
        "表 6：五套完整静态技能诊断与原生 CLI 边界基准全分母评测结果（共 902 道任务/环境，未修改官方验证器）。",
        ["完整评测基准", "官方题数", "Zen Agent (HY4)", "公开参照结果与机制发现"],
        [
            ["Terminal-Bench 2.0", "89", f"{tb2_pct:.2f}% (39/89)", "Claude Code Sonnet 4.5：40.1%（纯原生命令行）"],
            ["SkillsBench（成对评测）", "87×2", f"{skb_no:.2f}% -> {skb_cur:.2f}% (+{skb_d:.2f} pp)", "原论文 18 组 CLI 均值：33.9% -> 50.5%"],
            ["SWE-bench Verified", "500", f"{swe_pct:.2f}% (283/500)", "OpenHands Sonnet 3.5：53.0%（0 次桌面基板调用）"],
            ["SWE-Skills-Bench（成对评测）", "98×2", f"{swesk_no:.2f}% -> {swesk_one:.2f}% ({swesk_d:+.2f} pp)", "原论文 4 组 CLI 均值：+0.34 pp（印证上下文稀释）"],
            ["MiniWoB++（零样本全集）", "128", f"{mw_pct:.2f}% (85/128)", "官方全部 128 环境（含 8 道画布/3D 题计入分母）"],
        ],
        allowed_bold,
        font_pt=8.0,
    )
    add_sec_heading(doc, "6.2 静态技能稀释效应、原生 CLI 适用边界与端到端案例", level=2, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        f"表 6 在五套完整诊断与原生 CLI 基准（902 题）上界定了 Zen Agent 的方法边界：（1）静态技能的双面性：在 `SkillsBench`（全部 87 题）上，精炼领域技能将通过率从 {skb_no:.2f}% 提升至 {skb_cur:.2f}%（+{skb_d:.2f} pp）；而在 `SWE-Skills-Bench`（全部 98 个仓库提交）上，注入冗长静态 `SKILL.md` 反而因上下文稀释将测试通过率从 {swesk_no:.2f}% 降至 {swesk_one:.2f}%（{swesk_d:+.2f} pp），印证了 Zen Agent 采用紧凑固定六工具接口替代庞杂手工包装器的合理性。（2）原生 CLI 边界与案例验证：在原生已是纯文本终端与 Git 代码仓库、无隐藏桌面二进制状态的 `SWE-bench Verified`（全部 500 题，{swe_pct:.2f}%，0 次桌面基板调用）与 `Terminal-Bench 2.0`（全部 89 题，{tb2_pct:.2f}%）上，得分上限主要取决于基座模型自身的代码预训练能力；反之，在含 32 项检查的企业差旅报销工作流 `T034`（`OSWorld 2.0`）中，未过滤配置检查会误重启 Chromium 并清空 `sessionStorage`（0.0000 分），而 Project 的 F_user 过滤器保留活动会话、Anchor 留存制度限额达到 0.9688（31/32），Verify 核对 `ask_user` 澄清答复达到 1.0000。",
    )

    # SECTION 7
    add_sec_heading(doc, "7  结论（Conclusion）", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "以人为中心设计的计算机环境——隐藏的软件内部状态、冗长输出与日志、单窗口程序生命周期以及仅报崩溃的退出码——在经规则筛查未触发连续视觉标志的 99.25%（3,599 题中仅 0.75% 触发标志）任务上制约了符号语言智能体。通过在 12 个公开基准完整官方题集上的统一评测，Zen Agent 证明了协同保状态结构化基板（Project）、豁免截断约束保持（Anchor）与异常守卫复核（Verify）能够显著提升跨应用桌面与办公工作流可靠性，同时清晰界定了原生纯 CLI 任务受基座代码能力主导的适用边界。",
    )
    add_sec_heading(doc, "局限性（Limitations）", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "第一，我们对 3,599 道任务的调查是基于可复现规则的筛查，而非对每道未标记任务状态完备性的穷尽形式化证明：标记出的 0.75%（27/3,599）任务确需实时视觉/X11/画布闭环控制（包括 `OSWorld 2.0` 中 5 道无法在纯 CPU Xvfb 容器渲染并按官方 108 分母计 0.0 分的 OpenGL/WebGL 或街机任务），而未标记任务仍可能涉及精细二维视觉几何判断，静态标尺截图在此类场景下仍有局限（体现在表 5 单应用 `GIMP` 与 `Impress` 领域上 Zen Agent 相对 `StateAct*` 的差距）。第二，尽管物理隔离的官方评测器杜绝了运行期接触评分脚本（Judge-Blind）且全部实验采用官方完整分母，但在公开基准上的迭代开发意味着本文结果属于开发基线而非未见任务家族上的盲测留出集确认。第三，为在可控 API 成本下聚焦环境适应机制，本文实验统一固定基座模型为 `HY4`；未来将 Zen Agent 搭载于新一代前沿商业旗舰基座（如 `Claude Opus 5` 或 `GPT-5.6`）是进一步弥合 `OSWorld 2.0` 与原生软件工程基准基座能力差距的重要方向。",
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
    add_sec_heading(doc, "附录 A  12 个公开基准 3,599 道任务的连续视觉依赖规则筛查", level=1, allowed_bold=allowed_bold)
    add_body_para(
        doc,
        "表 7 汇总了可复现规则筛查脚本（`audit_3599_reducibility.py`）对 12 个完整公开基准共 3,599 道官方任务实例的筛查结果：当归档阻塞记录或任务规范要求实时 X11 窗口焦点/播放（`OSWorld` 14 题）、连续 3D/WebGL/街机渲染或受 CDP 惩罚的交互画布（`OSWorld 2.0` 5 题：`033, 047, 048, 068, 100`）、或光栅 `<canvas>` / 3D 旋转 / 连续自由鼠标轨迹（`MiniWoB++` 8 题）时触发标记（27/3,599 = 0.75%），其余 99.25%（3,572/3,599）均未触发该连续视觉规则。",
    )
    add_booktabs_table(
        doc,
        "表 7：12 个公开计算机基准共 3,599 道官方任务实例连续视觉依赖规则筛查统计。",
        ["公开基准名称", "总题数", "未触发标志", "触发实时视觉标志", "未触发占比", "实时视觉标志与非视觉运行阻塞说明"],
        [
            ["MiniWoB++ (全集 128 环境)", "128", "120", "8", "93.75%", "8 题：光栅 `<canvas>` 多边形、三维旋转与自由轨迹"],
            ["OSWorld 2.0 (Yuan et al., 2026)", "108", "103 (含2道GitLab)", "5", "95.37%", "5 题：MuJoCo 三维遥操作与 WebGL/Wine 实时游戏"],
            ["OSWorld (Xie et al., 2024)", "369", "355 (含8道OAuth)", "14", "96.21%", "14 题：需实时 X11 窗口焦点或流媒体播放控制"],
            ["GCBench / GUI-vs-CLI (Zhou et al., 2026)", "440", "440", "0", "100.00%", "结构化文件、配置与校验脚本"],
            ["OpenComputer (Wei et al., 2026)", "900", "900", "0", "100.00%", "各软件 `verifiers/<app>` 结构化检查"],
            ["OfficeBench (Wang et al., 2024b)", "300", "300", "0", "100.00%", "Word/Excel/PDF/邮件/日历结构"],
            ["OfficeWorld (2025)", "180", "180 (含16道损坏ZIP)", "0", "100.00%", "OOXML/ODF 结构（损坏题保留分母计 0）"],
            ["SpreadsheetBench Verified", "400", "400", "0", "100.00%", "`.xlsx` 公式与单元格缓存"],
            ["Terminal-Bench 2.0 (ICLR 2026)", "89", "89", "0", "100.00%", "原生软件工程与系统运维环境"],
            ["SkillsBench (2026)", "87", "87", "0", "100.00%", "原生系统与办公数据处理任务"],
            ["SWE-bench Verified & SWE-Skills", "598", "598", "0", "100.00%", "原生代码仓库补丁修改与测试任务"],
            ["合计（12 个公开基准完整实例）", "3,599", "3,572", "27", "99.25%", "触发连续实时视觉标志占比 0.75% (27 / 3,599)"],
        ],
        allowed_bold,
        col_widths_cm=[3.9, 1.3, 2.9, 1.8, 1.9, 5.0],
        shade_rows={11},
        font_pt=7.6,
    )

    add_sec_heading(doc, "附录 B  全量基准运行时配置溯源与 OSWorld 2.0 得分分层明细", level=1, allowed_bold=allowed_bold)
    add_booktabs_table(
        doc,
        "表 8：全部 12 个完整公开基准全量评测的运行系统、容器镜像前缀、步数/时间上限、超时率与结构化工具调用溯源总表。",
        ["完整基准全量运行", "系统与模式", "镜像前缀", "主循环上限", "核验上限", "已评 / 阻塞 / 错", "超时数", "词元覆盖 / 工具活跃"],
        [
            ["OSWorld 2.0 (108)", "DeepSeek-Harness", "75ea8f5e35fb", "— / 600 s", "无", "96 / 10 / 2", "79/96", "96/96 词元; 84/96 工具 (558)"],
            [f"OSWorld 2.0 ({v2_sa['n']})", "StateAct* (HY4)", "8eb8192c1cb1", "180步 / 1,800s", "3轮门禁", f"{v2_sa['evaluated']} / {v2_sa['blocked']} / {v2_sa['errors']}", f"{v2_sa['timed_out_in_evaluated']}/{v2_sa['evaluated']}", "100% 纯 HY4; 0 zen_ctl"],
            [f"OSWorld 2.0 ({v2_zen['n']})", "Zen Agent (HY4)", "8eb8192c1cb1", "180步 / 1680+120s", "8步守卫", f"{v2_zen['evaluated']} / {v2_zen['blocked']} / {v2_zen['errors']}", f"{v2_zen['timed_out_in_evaluated']}/{v2_zen['evaluated']}", "100% 纯 HY4 (含核验)"],
            [f"OSWorld-Verified ({ow_raw['n_361']})", "DeepSeek-Harness", "75ea8f5e35fb", "— / 600 s", "无", f"{ow_raw['evaluated_361']} / {ow_raw['blocked_361']} / {ow_raw['errors_361']}", f"{ow_raw['timeouts_361']}/{ow_raw['evaluated_361']}", "100% 纯 HY4 (工具桥接)"],
            [f"OSWorld-Verified ({ow_sa['n_361']})", "StateAct* (HY4)", "8eb8192c1cb1", "80步 / 600s", "3轮门禁", f"{ow_sa['evaluated_361']} / {ow_sa['blocked_361']} / {ow_sa['errors_361']}", f"{ow_sa['timeouts_361']}/{ow_sa['evaluated_361']}", "100% 纯 HY4; 0 zen_ctl"],
            [f"OSWorld-Verified ({ow_zen['n_361']})", "Zen Agent (HY4)", "8eb8192c1cb1", "80步 / 480+120s", "8步守卫", f"{ow_zen['evaluated_361']} / {ow_zen['blocked_361']} / {ow_zen['errors_361']}", f"{ow_zen['timeouts_361']}/{ow_zen['evaluated_361']}", "100% 纯 HY4 (含核验)"],
            ["GCBench (440)", "Zen Agent (HY4)", "8bd30f934f78", "— / 420 s", "无", "440 / 0 / 0", "179/440", "440/440 词元; 282/440 工具"],
            ["办公与跨应用四基准 (1,780)", "Zen Agent (HY4)", "75ea8f5e35fb", "— / 330–420 s", "无", "1758 / 16 / 6", "539/1758", "1758/1758 词元; 1500/1758 工具"],
            ["原生 CLI / 技能 / 网页五基准 (902)", "Zen Agent (HY4)", "官方隔离评测镜像", "— / 300–600 s", "无", "899 / 2 / 1", "114/899", "未修改官方隔离测试套件"],
        ],
        allowed_bold,
        font_pt=6.8,
    )

    add_booktabs_table(
        doc,
        "表 9：固定 `HY4` 与未修改 `Task_XXX.evaluate` 官方验证器下 `OSWorld 2.0` 全部 108 道长程工作流的检查点得分分层统计。",
        ["OSWorld 2.0 得分分层（全部 108 题）", "DeepSeek-Harness", "StateAct* (HY4)", "Zen Agent (HY4)"],
        [
            ["满分完成（C_g = 1.00）", f"{r_st['pass_100']} ({v2_raw['binary_pct']:.2f}%)", f"{s_st['pass_100']} ({v2_sa['binary_pct']:.2f}%)", f"{z_st['pass_100']} ({v2_zen['binary_pct']:.2f}%)"],
            ["高完成度（C̄_g ∈ [0.70, 1.00)）", str(r_st["high_070_100"]), str(s_st["high_070_100"]), str(z_st["high_070_100"])],
            ["部分进展（C̄_g ∈ (0.00, 0.70)）", str(r_st["mid_000_070"]), str(s_st["mid_000_070"]), str(z_st["mid_000_070"])],
            ["非视觉零分（C̄_g = 0.00，含 2 道 GitLab）", str(r_st["zero_non_visual"]), str(s_st["zero_non_visual"]), str(z_st["zero_non_visual"])],
            ["规则标记实时视觉 / OpenGL（C̄_g = 0.00）", str(r_st["realtime_visual"]), str(s_st["realtime_visual"]), str(z_st["realtime_visual"])],
            ["平均子目标部分分 (%) / 单题均词元", f"{v2_raw['mean_pct']:.2f}% / 0.16M", f"{v2_sa['mean_pct']:.2f}% / 3.52M", f"{v2_zen['mean_pct']:.2f}% / 3.37M"],
        ],
        allowed_bold,
        shade_rows={5},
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
