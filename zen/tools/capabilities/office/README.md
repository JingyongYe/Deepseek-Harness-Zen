# Office capability

Deterministic observation and editing of closed DOCX, XLSX and PPTX files. This
package accepts explicit operations; agents decide which operations to request.
It contains no model, task solver, benchmark identifier or evaluator dependency.

`agent_interface.action_schemas(format)` is the machine-readable operation
contract. `observe(path, ...)` returns actual file objects, paginated text and a
SHA-256 `revision`. `read_text` continues large objects without silently dropping
content. `validate_command` checks commands against the contract.

`programs.execute_document`, `execute_workbook` and `execute_presentation` accept
a file, explicit command list, `expected_revision` and optional caller-supplied
asset map. Commands use named JSON fields. DOCX/PPTX batches contain at most 16
operations; XLSX batches contain at most 32. Reobserve after every edit.

```python
from agentos.capabilities.office.agent_interface import observe, validate_command
from agentos.capabilities.office.docx_context import DocxContext
from agentos.capabilities.office.programs import execute_document

context = DocxContext.open(path)
view = observe(path, context=context)
command = validate_command("docx", {"op": "replace_text", "old": "draft", "text": "final"})
result = execute_document(path, [command], expected_revision=view["revision"], context=context)
```

| Format | Supported operations | Index conventions |
| --- | --- | --- |
| DOCX | Text, headings, sections, paragraphs, sentences, paragraph/character styles, page orientation, images, tables, textboxes, page breaks, footnotes, endnotes and comments | Main paragraphs start at 1, excluding title/headings. Tables/rows start at 0. Section names and prefixes must select an unambiguous object. |
| PPTX | Slide order, titles, text, shape geometry, solid fills, text styling, speaker notes, images, tables and chart values | Slides start at 1; shape/table indices start at 0. |
| XLSX | Cells, formulas, rounding, row filtering/movement, mappings, merging and text splitting | Exact sheet names; A1 cell/range addresses; rows/columns start at 1. |

`DocxContext` preserves title identity across a sequence of edits, including
title deletion. Literal candidate helpers remain available for callers that
prefer selecting current object values; they do not choose actions or limit
agents to these candidates. The JSON schemas describe the available fields.

Install `lxml`, `python-docx>=1.2`, `python-pptx` and `openpyxl`. DOCX comment
creation uses `Document.add_comment`; the validated release requires python-docx 1.2.
Formula recalculation
uses the real `libreoffice` executable and an isolated temporary profile. Tests
also use Pillow for image fixtures. No weights or inference libraries are needed.

Edits require a closed regular file owned by the current user, without hard
links or an application lock. Revision checks, advisory locking, temporary-file
staging, atomic replacement and readback detect stale state and failed commits.
Advisory locks do not prevent arbitrary external writers. A failed batch before
commit preserves the input; an uncertain post-commit result must be inspected
before retrying.

These operations do not provide the full Office application surface. Cell
styling, rendering-dependent semantics and visual image identification still need
additional capabilities. High-level Office libraries may rewrite package parts;
preserving every unrelated ZIP byte is only guaranteed by bounded low-level
operations that explicitly support it. Current limits include 32 MiB inputs,
bounded observation budgets and explicit coordinate ranges. Successful editing
and readback do not establish benchmark success; upstream evaluators judge that
separately.
