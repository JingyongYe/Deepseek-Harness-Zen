#!/usr/bin/env python3
"""Springer Nature (SN-JNL) Word manuscript helpers for the Zen / DSH-Zen paper.

Ported and refined from the previous submission manuscript helpers:
- Restraint, plain academic typography (`Liberation Serif` + `Noto Serif CJK SC` + `Noto Sans CJK SC` + `Liberation Mono`)
- Native inline markup (`**bold**`, `` `code` ``, `<em>italic</em>`, `<sub>sub</sub>`, `<sup>sup</sup>`)
- Standard three-line booktabs tables with repeating headers (`w:tblHeader w:val="true"`), grouped single-page
  microbenchmark tables, numbered display equations, algorithm boxes, and journal figure captions.
"""
from __future__ import annotations

from pathlib import Path
import docx
from docx.document import Document as DocxDocument
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

FONT_SERIF_LATIN = "Liberation Serif"
FONT_SERIF_CJK = "Noto Serif CJK SC"
FONT_SANS_CJK = "Noto Sans CJK SC"
FONT_MONO = "Liberation Mono"

COL_INK = RGBColor(0x0F, 0x17, 0x2A)
COL_BODY = RGBColor(0x11, 0x18, 0x27)
COL_MUTED = RGBColor(0x47, 0x55, 0x69)


def set_run_font(
    run,
    size_pt: float = 10.0,
    bold: bool = False,
    italic: bool = False,
    mono: bool = False,
    sans: bool = False,
    color: RGBColor = COL_BODY,
    superscript: bool = False,
    subscript: bool = False,
) -> None:
    latin = FONT_MONO if mono else (FONT_SANS_CJK if sans else FONT_SERIF_LATIN)
    cjk = FONT_SANS_CJK if (mono or sans) else FONT_SERIF_CJK
    run.font.name = latin
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    run.font.superscript = superscript
    run.font.subscript = subscript
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), latin)
    rFonts.set(qn("w:hAnsi"), latin)
    rFonts.set(qn("w:cs"), latin)
    rFonts.set(qn("w:eastAsia"), cjk)


def add_rich_runs(
    p,
    segments: list[tuple[str, dict]],
    default_size: float = 10.0,
    default_color: RGBColor = COL_BODY,
) -> None:
    for text, kw in segments:
        r = p.add_run(text)
        set_run_font(
            r,
            size_pt=kw.get("size", default_size),
            bold=kw.get("bold", False),
            italic=kw.get("italic", False),
            mono=kw.get("mono", False),
            sans=kw.get("sans", False),
            color=kw.get("color", default_color),
            superscript=kw.get("sup", False),
            subscript=kw.get("sub", False),
        )


def parse_inline_markup(
    p,
    text: str,
    size_pt: float = 10.0,
    color: RGBColor = COL_BODY,
    inherited: dict | None = None,
) -> None:
    cur = dict(inherited or {})
    tokens = (
        ("**", "**", {"bold": True}),
        ("`", "`", {"mono": True}),
        ("<em>", "</em>", {"italic": True}),
        ("<sub>", "</sub>", {"sub": True}),
        ("<sup>", "</sup>", {"sup": True}),
    )
    i = 0
    n = len(text)
    while i < n:
        matched = False
        for open_t, close_t, style in tokens:
            if text.startswith(open_t, i):
                j = text.find(close_t, i + len(open_t))
                if j != -1:
                    inner = text[i + len(open_t) : j]
                    merged = {**cur, **style}
                    if style.get("mono"):
                        r = p.add_run(inner.replace("/", "/\u200b").replace("_", "_\u200b"))
                        set_run_font(
                            r,
                            size_pt=max(8.0, size_pt - 0.8),
                            bold=merged.get("bold", False),
                            italic=merged.get("italic", False),
                            mono=True,
                            color=RGBColor(0x1E, 0x29, 0x3B),
                            superscript=merged.get("sup", False),
                            subscript=merged.get("sub", False),
                        )
                    else:
                        parse_inline_markup(p, inner, size_pt=size_pt, color=color, inherited=merged)
                    i = j + len(close_t)
                    matched = True
                    break
        if matched:
            continue
        nxt = n
        for open_t, _, _ in tokens:
            pos = text.find(open_t, i + 1)
            if pos != -1 and pos < nxt:
                nxt = pos
        r = p.add_run(text[i:nxt].replace("、", "、\u200b"))
        set_run_font(
            r,
            size_pt=size_pt,
            bold=cur.get("bold", False),
            italic=cur.get("italic", False),
            mono=cur.get("mono", False),
            color=color,
            superscript=cur.get("sup", False),
            subscript=cur.get("sub", False),
        )
        i = nxt


def add_body_para(doc: DocxDocument, text: str, first_after_heading: bool = False) -> docx.text.paragraph.Paragraph:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing = 1.32
    pf.space_before = Pt(0)
    pf.space_after = Pt(2.5)
    pf.first_line_indent = Pt(0) if first_after_heading else Pt(20)
    parse_inline_markup(p, text, size_pt=10.0, color=COL_BODY)
    return p


def add_bmhead_para(doc: DocxDocument, head: str, body: str) -> docx.text.paragraph.Paragraph:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing = 1.28
    pf.space_before = Pt(6.0)
    pf.space_after = Pt(2.5)
    pf.first_line_indent = Pt(0)
    r_h = p.add_run(f"{head}  ")
    set_run_font(r_h, size_pt=9.5, bold=True, color=COL_INK)
    parse_inline_markup(p, body, size_pt=9.5, color=COL_BODY)
    return p


def add_sec_heading(doc: DocxDocument, num_and_title: str, level: int = 1) -> docx.text.paragraph.Paragraph:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.keep_with_next = True
    pf.first_line_indent = Pt(0)
    if level == 1:
        pf.space_before = Pt(14.0)
        pf.space_after = Pt(5.5)
        pf.line_spacing = 1.2
        r = p.add_run(num_and_title)
        set_run_font(r, size_pt=12.5, bold=True, color=COL_INK)
    elif level == 2:
        pf.space_before = Pt(10.0)
        pf.space_after = Pt(4.0)
        pf.line_spacing = 1.2
        r = p.add_run(num_and_title)
        set_run_font(r, size_pt=10.8, bold=True, color=COL_INK)
    else:
        pf.space_before = Pt(7.0)
        pf.space_after = Pt(2.5)
        pf.line_spacing = 1.2
        r = p.add_run(num_and_title)
        set_run_font(r, size_pt=10.0, bold=True, color=COL_INK)
    return p


def set_cell_margins(cell, top_dxa: int = 70, bottom_dxa: int = 70, left_dxa: int = 80, right_dxa: int = 80) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top_dxa), ("bottom", bottom_dxa), ("left", left_dxa), ("right", right_dxa)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_cell_borders(cell, top: str | None = None, bottom: str | None = None) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for side in ("left", "right", "insideV"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "none")
        tcBorders.append(b)
    for side, spec in (("top", top), ("bottom", bottom)):
        b = OxmlElement(f"w:{side}")
        if spec is None:
            b.set(qn("w:val"), "none")
        else:
            sz, col = spec.split(":")
            b.set(qn("w:val"), "single")
            b.set(qn("w:sz"), sz)
            b.set(qn("w:space"), "0")
            b.set(qn("w:color"), col)
        tcBorders.append(b)
    tcPr.append(tcBorders)


def mark_row_header_and_nosplit(row, is_header: bool = False) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))
    if is_header:
        hdr = OxmlElement("w:tblHeader")
        hdr.set(qn("w:val"), "true")
        trPr.append(hdr)


def add_equation(doc: DocxDocument, lhs_and_rhs: list[tuple[str, dict]], eq_num: str) -> None:
    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    widths = [Cm(14.1), Cm(1.5)]
    for j, w in enumerate(widths):
        tbl.columns[j].width = w
    row = tbl.rows[0]
    mark_row_header_and_nosplit(row, is_header=False)
    for cell, w in zip(row.cells, widths):
        cell.width = w
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(cell, top_dxa=55, bottom_dxa=55, left_dxa=40, right_dxa=40)
        set_cell_borders(cell, top=None, bottom=None)

    p_eq = row.cells[0].paragraphs[0]
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_eq.paragraph_format.space_before = Pt(2)
    p_eq.paragraph_format.space_after = Pt(2)
    p_eq.paragraph_format.line_spacing = 1.2
    add_rich_runs(p_eq, lhs_and_rhs, default_size=9.8)

    p_num = row.cells[1].paragraphs[0]
    p_num.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_num.paragraph_format.space_before = Pt(2)
    p_num.paragraph_format.space_after = Pt(2)
    r_num = p_num.add_run(f"({eq_num})")
    set_run_font(r_num, size_pt=9.6, color=COL_BODY)


def add_algorithm_box(doc: DocxDocument, alg_num: str, title: str, lines: list[tuple[int, str]]) -> None:
    tbl = doc.add_table(rows=2, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Cm(15.6)

    r0 = tbl.rows[0]
    mark_row_header_and_nosplit(r0, is_header=True)
    c0 = r0.cells[0]
    c0.width = Cm(15.6)
    set_cell_margins(c0, top_dxa=75, bottom_dxa=75, left_dxa=80, right_dxa=80)
    set_cell_borders(c0, top="8:0F172A", bottom="4:0F172A")
    p0 = c0.paragraphs[0]
    p0.paragraph_format.space_before = Pt(1)
    p0.paragraph_format.space_after = Pt(1)
    p0.paragraph_format.keep_with_next = True
    rh = p0.add_run(f"算法 {alg_num}  ")
    set_run_font(rh, size_pt=9.2, bold=True, color=COL_INK)
    rt = p0.add_run(title)
    set_run_font(rt, size_pt=9.2, bold=False, color=COL_INK)

    r1 = tbl.rows[1]
    mark_row_header_and_nosplit(r1, is_header=False)
    c1 = r1.cells[0]
    c1.width = Cm(15.6)
    set_cell_margins(c1, top_dxa=85, bottom_dxa=85, left_dxa=100, right_dxa=80)
    set_cell_borders(c1, top="4:0F172A", bottom="8:0F172A")

    step_no = 0
    for idx, (indent_lvl, line_txt) in enumerate(lines):
        p = c1.paragraphs[0] if idx == 0 else c1.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf = p.paragraph_format
        pf.space_before = Pt(0.5)
        pf.space_after = Pt(1.0)
        pf.line_spacing = 1.22
        if line_txt.startswith(("输入：", "输出：")):
            pf.left_indent = Cm(0.0)
            tag, rest = line_txt.split("：", 1)
            rk = p.add_run(f"{tag}：")
            set_run_font(rk, size_pt=8.7, bold=True, color=COL_INK)
            parse_inline_markup(p, rest.strip(), size_pt=8.7, color=COL_BODY)
        else:
            step_no += 1
            pf.left_indent = Cm(indent_lvl * 0.48)
            rn = p.add_run(f"{step_no:>2d}:  ")
            set_run_font(rn, size_pt=8.3, mono=True, color=COL_MUTED)
            parse_inline_markup(p, line_txt, size_pt=8.7, color=COL_BODY)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(3)


def add_booktabs_table(
    doc: DocxDocument,
    tab_num: str,
    caption_title: str,
    headers: list[str],
    rows: list[list[str]],
    col_widths_cm: list[float],
    alignments: list[WD_ALIGN_PARAGRAPH],
    footnote: str | None = None,
    highlight_rows: set[int] | None = None,
) -> None:
    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p_cap.paragraph_format
    pf.space_before = Pt(8.5)
    pf.space_after = Pt(3.5)
    pf.line_spacing = 1.22
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = True
    r_lbl = p_cap.add_run(f"表 {tab_num}  ")
    set_run_font(r_lbl, size_pt=8.8, bold=True, color=COL_INK)
    parse_inline_markup(p_cap, caption_title, size_pt=8.8, color=COL_INK)

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    for j, w_cm in enumerate(col_widths_cm):
        tbl.columns[j].width = Cm(w_cm)

    hr = tbl.rows[0]
    mark_row_header_and_nosplit(hr, is_header=True)
    for j, (h_txt, w_cm, aln) in enumerate(zip(headers, col_widths_cm, alignments)):
        cell = hr.cells[j]
        cell.width = Cm(w_cm)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(cell, top_dxa=75, bottom_dxa=75, left_dxa=62, right_dxa=62)
        set_cell_borders(cell, top="8:0F172A", bottom="5:0F172A")
        p = cell.paragraphs[0]
        p.alignment = aln
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.keep_with_next = True
        parse_inline_markup(p, f"**{h_txt}**", size_pt=8.2, color=COL_INK)

    n_rows = len(rows)
    for i, r_vals in enumerate(rows):
        tr = tbl.rows[i + 1]
        mark_row_header_and_nosplit(tr, is_header=False)
        is_last = i == n_rows - 1
        is_hl = highlight_rows is not None and i in highlight_rows
        top_b = "4:94A3B8" if is_hl else None
        bot_b = "8:0F172A" if is_last else "2:E2E8F0"
        for j, (val_txt, w_cm, aln) in enumerate(zip(r_vals, col_widths_cm, alignments)):
            cell = tr.cells[j]
            cell.width = Cm(w_cm)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, top_dxa=58, bottom_dxa=58, left_dxa=62, right_dxa=62)
            set_cell_borders(cell, top=top_b, bottom=bot_b)
            if is_hl:
                shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>')
                cell._tc.get_or_add_tcPr().append(shd)
            p = cell.paragraphs[0]
            p.alignment = aln
            p.paragraph_format.space_before = Pt(0.5)
            p.paragraph_format.space_after = Pt(0.5)
            p.paragraph_format.line_spacing = 1.15
            if (n_rows <= 11 and i < n_rows - 1) or (is_last and footnote):
                p.paragraph_format.keep_with_next = True
            parse_inline_markup(p, val_txt, size_pt=8.0, color=COL_BODY)

    if footnote:
        p_fn = doc.add_paragraph()
        p_fn.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pff = p_fn.paragraph_format
        pff.space_before = Pt(2.5)
        pff.space_after = Pt(7.5)
        pff.line_spacing = 1.18
        pff.first_line_indent = Pt(0)
        parse_inline_markup(p_fn, footnote, size_pt=7.85, color=COL_MUTED)
    else:
        sp = doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(5.0)


def add_grouped_task_comparison_table(
    doc: DocxDocument,
    tab_num: str,
    caption_title: str,
    headers: list[str],
    task_groups: list[tuple[str, list[str], list[str]]],
    col_widths_cm: list[float],
    alignments: list[WD_ALIGN_PARAGRAPH],
    footnote: str | None = None,
    page_break_before: bool = False,
) -> None:
    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p_cap.paragraph_format
    pf.page_break_before = page_break_before
    pf.space_before = Pt(7.0)
    pf.space_after = Pt(2.5)
    pf.line_spacing = 1.16
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = True
    r_lbl = p_cap.add_run(f"表 {tab_num}  ")
    set_run_font(r_lbl, size_pt=8.6, bold=True, color=COL_INK)
    parse_inline_markup(p_cap, caption_title, size_pt=8.6, color=COL_INK)

    n_groups = len(task_groups)
    total_rows = 1 + 2 * n_groups
    tbl = doc.add_table(rows=total_rows, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    for j, w_cm in enumerate(col_widths_cm):
        tbl.columns[j].width = Cm(w_cm)

    hr = tbl.rows[0]
    mark_row_header_and_nosplit(hr, is_header=True)
    for j, (h_txt, w_cm, aln) in enumerate(zip(headers, col_widths_cm, alignments)):
        cell = hr.cells[j]
        cell.width = Cm(w_cm)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(cell, top_dxa=46, bottom_dxa=46, left_dxa=42, right_dxa=42)
        set_cell_borders(cell, top="8:0F172A", bottom="5:0F172A")
        shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F1F5F9"/>')
        cell._tc.get_or_add_tcPr().append(shd)
        p = cell.paragraphs[0]
        p.alignment = aln
        p.paragraph_format.space_before = Pt(0.5)
        p.paragraph_format.space_after = Pt(0.5)
        p.paragraph_format.line_spacing = 1.08
        p.paragraph_format.keep_with_next = True
        parse_inline_markup(p, f"**{h_txt}**", size_pt=7.55, color=COL_INK)

    for g_idx, (task_label, baseline_vals, zen_vals) in enumerate(task_groups):
        r_top_idx = 1 + 2 * g_idx
        r_bot_idx = r_top_idx + 1
        tr_top = tbl.rows[r_top_idx]
        tr_bot = tbl.rows[r_bot_idx]
        mark_row_header_and_nosplit(tr_top, is_header=False)
        mark_row_header_and_nosplit(tr_bot, is_header=False)

        is_first_group = g_idx == 0
        is_last_group = g_idx == n_groups - 1
        group_top_border = None if is_first_group else "4:94A3B8"
        group_bot_border = "8:0F172A" if is_last_group else "4:94A3B8"

        c0_top = tr_top.cells[0]
        c0_bot = tr_bot.cells[0]
        c0_merged = c0_top.merge(c0_bot)
        c0_merged.width = Cm(col_widths_cm[0])
        c0_merged.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(c0_merged, top_dxa=34, bottom_dxa=34, left_dxa=42, right_dxa=42)
        set_cell_borders(c0_merged, top=group_top_border, bottom=group_bot_border)
        p0 = c0_merged.paragraphs[0]
        p0.alignment = alignments[0]
        p0.paragraph_format.space_before = Pt(0.5)
        p0.paragraph_format.space_after = Pt(0.5)
        p0.paragraph_format.line_spacing = 1.10
        p0.paragraph_format.keep_with_next = True
        parse_inline_markup(p0, task_label, size_pt=7.45, color=COL_INK)

        for j_rel, val_txt in enumerate(baseline_vals):
            j = j_rel + 1
            cell = tr_top.cells[j]
            cell.width = Cm(col_widths_cm[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, top_dxa=30, bottom_dxa=26, left_dxa=40, right_dxa=40)
            set_cell_borders(cell, top=group_top_border, bottom="2:E2E8F0")
            p = cell.paragraphs[0]
            p.alignment = alignments[j]
            p.paragraph_format.space_before = Pt(0.3)
            p.paragraph_format.space_after = Pt(0.3)
            p.paragraph_format.line_spacing = 1.06
            p.paragraph_format.keep_with_next = True
            parse_inline_markup(p, val_txt, size_pt=7.4, color=COL_BODY)

        for j_rel, val_txt in enumerate(zen_vals):
            j = j_rel + 1
            cell = tr_bot.cells[j]
            cell.width = Cm(col_widths_cm[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, top_dxa=26, bottom_dxa=32, left_dxa=40, right_dxa=40)
            set_cell_borders(cell, top="2:E2E8F0", bottom=group_bot_border)
            shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>')
            cell._tc.get_or_add_tcPr().append(shd)
            p = cell.paragraphs[0]
            p.alignment = alignments[j]
            p.paragraph_format.space_before = Pt(0.3)
            p.paragraph_format.space_after = Pt(0.3)
            p.paragraph_format.line_spacing = 1.06
            if (not is_last_group) or bool(footnote):
                p.paragraph_format.keep_with_next = True
            parse_inline_markup(p, val_txt, size_pt=7.45, color=COL_INK)

    if footnote:
        p_fn = doc.add_paragraph()
        p_fn.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pff = p_fn.paragraph_format
        pff.space_before = Pt(2.0)
        pff.space_after = Pt(6.0)
        pff.line_spacing = 1.14
        pff.first_line_indent = Pt(0)
        parse_inline_markup(p_fn, footnote, size_pt=7.4, color=COL_MUTED)
    else:
        sp = doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(4.0)


def add_figure_block(
    doc: DocxDocument,
    fig_path: Path,
    fig_num: str,
    bold_lead: str,
    detail_caption: str,
    width_cm: float = 15.6,
) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(8.5)
    p_img.paragraph_format.space_after = Pt(3.5)
    p_img.paragraph_format.first_line_indent = Pt(0)
    p_img.paragraph_format.keep_with_next = True
    r_img = p_img.add_run()
    r_img.add_picture(str(fig_path), width=Cm(width_cm))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pfc = p_cap.paragraph_format
    pfc.space_before = Pt(1.0)
    pfc.space_after = Pt(8.5)
    pfc.line_spacing = 1.22
    pfc.first_line_indent = Pt(0)
    pfc.keep_together = True

    r_lbl = p_cap.add_run(f"图 {fig_num}  ")
    set_run_font(r_lbl, size_pt=8.6, bold=True, color=COL_INK)
    r_lead = p_cap.add_run(f"{bold_lead} ")
    set_run_font(r_lead, size_pt=8.6, bold=True, color=COL_INK)
    parse_inline_markup(p_cap, detail_caption, size_pt=8.5, color=COL_BODY)


def configure_page_and_headers(
    doc: DocxDocument,
    running_title: str = "Zen：面向以人为中心任务环境的符号语言智能体适应框架及其在 DeepSeek-Harness 上的实现",
) -> None:
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.5)
    sec.bottom_margin = Cm(2.6)
    sec.left_margin = Cm(2.7)
    sec.right_margin = Cm(2.7)
    sec.different_first_page_header_footer = True

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hp.add_run(running_title)
    set_run_font(hr, size_pt=8.0, italic=True, color=COL_MUTED)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr1 = fp.add_run("— ")
    set_run_font(fr1, size_pt=8.5, color=COL_MUTED)
    fld = parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="PAGE"/>')
    fp._p.append(fld)
    fr2 = fp.add_run(" —")
    set_run_font(fr2, size_pt=8.5, color=COL_MUTED)
