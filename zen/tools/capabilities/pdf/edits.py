#!/usr/bin/env python3
"""Revision-checked PDF mutations: AcroForm values and page rotation.

Every edit is appended as an incremental update, so bytes that existed before
the call stay byte-identical and any PDF reader keeps the previous revision
reachable through ``/Prev``. A batch is planned entirely in memory and only
becomes visible through one atomic ``commit_file`` write.
"""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path

from .forms import collect_fields
from .objects import (DocumentView, Name, PdfDocument, PdfSyntaxError, Ref,
                      append_update, trailer_identifier)
from ..office.file_edit import commit_file


PUSHBUTTON = 1 << 16
MULTI_SELECT = 1 << 21
ROTATIONS = (0, 90, 180, 270)


class PdfEditor:
    """Pending object changes over one immutable snapshot of a PDF."""

    def __init__(self, path: str | Path, data: bytes | None = None):
        self.path = Path(path)
        self.data = self.path.read_bytes() if data is None else data
        try:
            self.document = PdfDocument(self.data)
        except PdfSyntaxError as exc:
            raise ValueError(f"Unreadable PDF: {exc}") from exc
        if self.document.encrypted:
            raise ValueError("Encrypted PDFs are not editable")
        self.changes: dict[int, dict] = {}

    def view(self) -> DocumentView:
        return DocumentView(self.document, self.changes)

    def node(self, number: int):
        return self.changes[number] if number in self.changes else self.document.objects.get(number)

    def clone(self, ref: Ref) -> dict:
        node = copy.deepcopy(self.node(ref.number))
        if not isinstance(node, dict):
            raise ValueError(f"PDF object {ref.number} is not a dictionary")
        return node

    def set(self, number: int, value) -> None:
        self.changes[number] = value

    def commit(self) -> dict:
        if not self.changes:
            return {"previous_revision": None, "revision": None, "mutation": "unchanged",
                    "verification": "not_run"}
        root = self.document.catalog_number()
        if root is None:
            raise ValueError("PDF has no document catalog")
        size = max([root, *self.document.objects, *self.changes]) + 1
        payload = append_update(self.data, self.changes, size=size, root=root,
                                identifier=trailer_identifier(self.data))

        def write(_raw, pending) -> dict:
            pending.write_bytes(payload)
            return {}

        result = commit_file(self.path, hashlib.sha256(self.data).hexdigest(), ".pdf", write)
        PdfDocument(self.path.read_bytes())
        return result


def _display(value):
    if isinstance(value, Name):
        return str(value)
    return value


def _field_value(record: dict, raw, view: DocumentView):
    field_type = record["type"]
    flags = view.resolve(record["_attributes"].get("Ff"))
    flags = flags if isinstance(flags, int) and not isinstance(flags, bool) else 0
    if field_type in ("pushbutton", "signature", "unsupported", "unknown"):
        raise ValueError(f"Field {record['name']} has non-fillable type {field_type}")
    if field_type == "text":
        if raw is None:
            return ""
        if not isinstance(raw, (str, int, float)) or isinstance(raw, bool):
            raise ValueError(f"Field {record['name']} expects a string")
        text = str(raw)
        maximum = view.resolve(record["_attributes"].get("MaxLen"))
        if isinstance(maximum, int) and not isinstance(maximum, bool) and len(text) > maximum:
            raise ValueError(f"Field {record['name']} accepts at most {maximum} characters")
        return text
    exports = record.get("export_values") or []
    if field_type in ("checkbox", "radio"):
        if isinstance(raw, bool):
            if field_type == "radio":
                raise ValueError(f"Field {record['name']} expects one of {exports or ['Off']}")
            if not raw:
                return Name("Off")
            if not exports:
                raise ValueError(f"Field {record['name']} declares no export value")
            return Name(exports[0])
        if raw is None:
            return Name("Off")
        if not isinstance(raw, str):
            raise ValueError(f"Field {record['name']} expects a name or a boolean")
        if raw != "Off" and exports and raw not in exports:
            raise ValueError(f"Field {record['name']} accepts one of {exports + ['Off']}")
        return Name(raw)
    if field_type in ("combobox", "listbox"):
        values = raw if isinstance(raw, list) else [raw]
        if not values or not all(isinstance(item, str) for item in values):
            raise ValueError(f"Field {record['name']} expects text or a list of text values")
        if len(values) > 1 and not flags & MULTI_SELECT:
            raise ValueError(f"Field {record['name']} does not allow multiple selections")
        options = record.get("options") or []
        unknown = [item for item in values if options and item not in options]
        if unknown:
            raise ValueError(f"Field {record['name']} accepts one of {options}")
        return values[0] if isinstance(raw, str) else values
    raise ValueError(f"Unsupported field type {field_type}")


def _set_appearance_state(editor: PdfEditor, node: dict, value) -> None:
    state = str(value) if value is not None else "Off"

    def apply(target: dict) -> None:
        appearance = editor.view().resolve(target.get("AP"))
        normal = editor.view().resolve(appearance.get("N")) if isinstance(appearance, dict) else None
        states = list(normal) if isinstance(normal, dict) else []
        if states:
            target["AS"] = Name(state if state in states else "Off")
        elif state != "Off":
            target["AS"] = Name(state)

    kids = node.get("Kids")
    kids = kids if isinstance(kids, list) else []
    if not kids:
        apply(node)
    for kid in kids:
        if isinstance(kid, Ref):
            child = editor.clone(kid)
            apply(child)
            editor.set(kid.number, child)


def _mark_need_appearances(editor: PdfEditor) -> None:
    root = editor.document.catalog_number()
    if root is None:
        return
    catalog = editor.clone(Ref(root))
    form = editor.view().resolve(catalog.get("AcroForm"))
    if isinstance(catalog.get("AcroForm"), Ref) and isinstance(form, dict):
        target = copy.deepcopy(form)
        target["NeedAppearances"] = True
        editor.set(catalog["AcroForm"].number, target)
    elif isinstance(form, dict):
        catalog["AcroForm"] = {**form, "NeedAppearances": True}
        editor.set(root, catalog)


def fill_form_fields(editor: PdfEditor, values: dict) -> list[dict]:
    if not isinstance(values, dict) or not values:
        raise ValueError("fields must be a non-empty object of name/value pairs")
    records, _ = collect_fields(editor.document, editor.changes, limit=2000)
    index = {record["name"]: record for record in records if record["name"]}
    unknown = sorted(name for name in values if name not in index)
    if unknown:
        raise ValueError("Unknown PDF form fields: " + ", ".join(unknown))
    applied = []
    for name, raw in values.items():
        record = index[name]
        ref = record["_ref"]
        if ref is None:
            raise ValueError(f"Field {name} is declared inline and cannot be edited")
        node = editor.clone(ref)
        value = _field_value(record, raw, editor.view())
        previous = record["value"]
        node["V"] = value
        if record["type"] in ("checkbox", "radio"):
            _set_appearance_state(editor, node, value)
        editor.set(ref.number, node)
        applied.append({"name": name, "type": record["type"],
                        "previous": previous, "current": _display(value)})
    _mark_need_appearances(editor)
    return applied


def rotate_pages(editor: PdfEditor, pages, degrees: int, mode: str = "set") -> list[dict]:
    if mode not in ("set", "add"):
        raise ValueError("mode must be 'set' or 'add'")
    if isinstance(degrees, bool) or not isinstance(degrees, int) or degrees not in ROTATIONS:
        raise ValueError(f"degrees must be one of {list(ROTATIONS)}")
    entries = editor.view().pages()
    total = len(entries)
    if pages == "all":
        selected = [number for number, _object, _node in entries]
    else:
        if not isinstance(pages, list) or not pages:
            raise ValueError("pages must be 'all' or a non-empty list of 1-based page numbers")
        selected = []
        for page in pages:
            if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= total:
                raise ValueError(f"Page {page!r} is out of range (1..{total})")
            selected.append(page)
    applied = []
    for page in selected:
        object_number = entries[page - 1][1]
        if object_number is None:
            raise ValueError(f"Page {page} is declared inline and cannot be rotated")
        ref = Ref(object_number)
        node = editor.clone(ref)
        current = node.get("Rotate", 0)
        current = current if isinstance(current, int) and not isinstance(current, bool) else 0
        updated = degrees if mode == "set" else (current + degrees) % 360
        if updated:
            node["Rotate"] = updated
        else:
            node.pop("Rotate", None)
        editor.set(ref.number, node)
        applied.append({"page": page, "previous": current, "current": updated})
    return applied
