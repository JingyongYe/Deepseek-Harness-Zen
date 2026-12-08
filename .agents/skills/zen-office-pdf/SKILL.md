---
name: zen-office-pdf
description: >
  High-precision headless editing of .docx, .xlsx, .pptx, .ods/.odt/.odp, and interactive AcroForm .pdf documents in
  Deepseek-Harness-Zen, preserving ECMA-376 theme inheritance, LibreOffice Calc formula caches, and PDF form widgets.
---

# Zen Office & PDF Precision Skill

## 1. OOXML Presentation & Document Fidelity (`.pptx` / `.docx`)

- **Preserve Theme Inheritance**: Modify ONLY the requested attributes (`font.size`, `bold`, `color`, etc.); leave unrequested attributes as `None` rather than overwriting inherited layout defaults.
- **Empty Placeholder `<a:endParaRPr>` Inheritance**: In `.pptx`, when inserting text into an empty paragraph (`len(paragraph.runs) == 0`) that has `<a:endParaRPr>`, copy its attributes/children onto the new run's `<a:rPr>` before applying requested formatting.
- **Proportional Picture Scaling**: When asked to resize only width OR only height of a picture without stretching, check `<a:picLocks noChangeAspect="1"/>` and scale the other axis proportionally.
- **Group Shapes, Tables & Field Runs**: Traverse `MSO_SHAPE_TYPE.GROUP` child shapes, `shape.table` cells, and `<a:fld>` runs when applying slide-wide text changes.
- **Application Standard Palettes**: When an office task names standard application palette colors, consult the application's installed palette definition (such as `/usr/lib/libreoffice/share/palette/standard.soc`) rather than guessing RGB approximations.

## 2. Spreadsheet Formula Recalculation (`.xlsx` / `.ods`)

After writing Excel formulas with `openpyxl`, populate cached formula values (`data_only=True`) via headless LibreOffice Calc:

```bash
mkdir -p /tmp/zen-recalc
libreoffice --headless --convert-to xlsx --outdir /tmp/zen-recalc /workspace/ledger.xlsx
cp /tmp/zen-recalc/ledger.xlsx /workspace/ledger.xlsx
```

## 3. Interactive PDF Forms (`AcroForm`)

Before drawing static overlay text onto a PDF form, always check whether interactive widgets exist (`fitz` `page.widgets()` or `pypdf` `reader.get_fields()`):

```python
import fitz
doc = fitz.open("/workspace/intake_form.pdf")
for page in doc:
    for w in page.widgets() or []:
        if w.field_name == "applicant_email":
            w.field_value = "ops@example.org"
            w.update()
doc.save("/workspace/intake_form_completed.pdf")
```
