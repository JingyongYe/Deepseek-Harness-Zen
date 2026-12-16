#!/usr/bin/env python3
"""Generate Word (.docx) deliverables and enforce strict ACL paper style gates."""
from __future__ import annotations

from pathlib import Path
import re
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

OUT_DIR = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS/timeline-task/1210-benchmark")


def set_cell_bg(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def md_to_docx(md_path: Path, docx_path: Path, *, allow_body_bold: bool, font_name: str = "Times New Roman") -> None:
    doc = Document()
    for s in doc.sections:
        s.top_margin = Inches(0.85)
        s.bottom_margin = Inches(0.85)
        s.left_margin = Inches(0.85)
        s.right_margin = Inches(0.85)

    normal = doc.styles["Normal"]
    normal.font.name = font_name
    normal.font.size = Pt(10.5)

    lines = md_path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip() or ln.strip() == "---":
            i += 1
            continue

        if ln.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                raw_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.match(r"^:?-{2,}:?$", c) for c in raw_cells if c):
                    rows.append(raw_cells)
                i += 1
            if rows:
                ncols = max(len(r) for r in rows)
                tbl = doc.add_table(rows=len(rows), cols=ncols)
                tbl.style = "Table Grid"
                for r_idx, r in enumerate(rows):
                    for c_idx in range(ncols):
                        val = r[c_idx] if c_idx < len(r) else ""
                        val_clean = re.sub(r"\*\*(.*?)\*\*", r"\1", val)
                        val_clean = re.sub(r"\*(.*?)\*", r"\1", val_clean)
                        val_clean = re.sub(r"`(.*?)`", r"\1", val_clean)
                        cell = tbl.cell(r_idx, c_idx)
                        p = cell.paragraphs[0]
                        p.paragraph_format.space_before = Pt(2)
                        p.paragraph_format.space_after = Pt(2)
                        run = p.add_run(val_clean)
                        run.font.name = font_name
                        run.font.size = Pt(8.5)
                        if r_idx == 0:
                            run.bold = True
                            set_cell_bg(cell, "E8EEF5")
                        elif allow_body_bold and ("**" in val):
                            run.bold = True
                        else:
                            run.bold = False
                doc.add_paragraph().paragraph_format.space_after = Pt(4)
            continue

        m_h = re.match(r"^(#{1,4})\s+(.*)$", ln)
        if m_h:
            lvl = len(m_h.group(1))
            htxt = re.sub(r"\*\*(.*?)\*\*", r"\1", m_h.group(2))
            htxt = re.sub(r"`(.*?)`", r"\1", htxt)
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12 if lvl <= 2 else 8)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(htxt)
            r.bold = True
            r.font.name = font_name
            r.font.size = Pt({1: 15, 2: 13, 3: 11.5, 4: 10.5}[lvl])
            r.font.color.rgb = RGBColor(0x1A, 0x36, 0x5D)
            i += 1
            continue

        is_quote = ln.lstrip().startswith(">")
        txt = re.sub(r"^\s*>\s?", "", ln) if is_quote else ln
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(5)
        if is_quote:
            p.paragraph_format.left_indent = Inches(0.25)

        txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", txt)
        txt = re.sub(r"`([^`]+)`", r"\1", txt)
        if not allow_body_bold:
            clean_t = txt.replace("**", "")
            r = p.add_run(clean_t)
            r.bold = False
            r.font.name = font_name
            r.font.size = Pt(10.5)
        else:
            for part in re.split(r"(\*\*.*?\*\*)", txt):
                if not part:
                    continue
                if part.startswith("**") and part.endswith("**"):
                    r = p.add_run(part[2:-2])
                    r.bold = True
                else:
                    r = p.add_run(part)
                    r.bold = False
                r.font.name = font_name
                r.font.size = Pt(10.5)
        i += 1

    doc.save(str(docx_path))


def main() -> None:
    md_to_docx(
        OUT_DIR / "ACL2027-Zen-实验章节论文稿-CN.md",
        OUT_DIR / "ACL2027-Zen-实验章节论文稿-CN.docx",
        allow_body_bold=False,
    )
    md_to_docx(
        OUT_DIR / "ACL2027-Zen-Experiments-Section-EN.md",
        OUT_DIR / "ACL2027-Zen-Experiments-Section-EN.docx",
        allow_body_bold=False,
    )
    md_to_docx(
        OUT_DIR / "Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.md",
        OUT_DIR / "Zen-顶会高影响力Benchmark与SOTA智能体对比实验详报.docx",
        allow_body_bold=True,
    )

    for fname in ("ACL2027-Zen-实验章节论文稿-CN.md", "ACL2027-Zen-Experiments-Section-EN.md", "ACL2027-Zen-Experiments-Section-EN.tex"):
        content = (OUT_DIR / fname).read_text(encoding="utf-8")
        for bad in ("**", "\\textbf{", "不足 1%", "不足1%", "< 1%", "<1%", "天真", "零回合", "账本", "性价比"):
            if fname.endswith(".tex") and bad == "\\textbf{":
                for line in content.splitlines():
                    if "\\textbf{" in line and "&" not in line:
                        raise AssertionError(f"Forbidden body bold in {fname}: {line}")
            elif bad in content:
                raise AssertionError(f"Forbidden token {bad!r} in {fname}")
        assert ("0.75%" in content) or ("0.75\\%" in content), f"Missing 0.75% in {fname}"

    for dfname in ("ACL2027-Zen-实验章节论文稿-CN.docx", "ACL2027-Zen-Experiments-Section-EN.docx"):
        d = Document(str(OUT_DIR / dfname))
        bad_paras = []
        for p in d.paragraphs:
            if not p.text.strip():
                continue
            is_heading = all((r.font.color and r.font.color.rgb == RGBColor(0x1A, 0x36, 0x5D)) for r in p.runs if r.text.strip())
            if not is_heading:
                for r in p.runs:
                    if r.bold:
                        bad_paras.append(p.text[:80])
        assert not bad_paras, f"Body bold found in {dfname}: {bad_paras}"

    print("ALL_DELIVERABLES_AND_STYLE_GATES_PASSED")


if __name__ == "__main__":
    main()
