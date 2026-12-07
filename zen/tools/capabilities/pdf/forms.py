#!/usr/bin/env python3
"""AcroForm field discovery on top of the read-only PDF object layer.

Reports the interactive field tree exactly as the document declares it:
fully-qualified names, field types, current values, options, page numbers,
and widget rectangles in PDF user space. It never fills or rewrites a file.
"""
from __future__ import annotations

from pathlib import Path

from .objects import DocumentView, Name, PdfDocument, Ref, PdfSyntaxError


READ_ONLY = 1 << 0
REQUIRED = 1 << 1
MULTILINE = 1 << 12
NO_TOGGLE_TO_OFF = 1 << 14
RADIO = 1 << 15
PUSHBUTTON = 1 << 16
COMBO = 1 << 17
MULTI_SELECT = 1 << 21
INHERITABLE = ("FT", "Ff", "V", "DV", "Opt", "MaxLen", "Q", "DA", "TU")


def _plain(value) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    return str(value) if isinstance(value, str) else None


def _scalar(view: DocumentView, value):
    value = view.resolve(value)
    if isinstance(value, list):
        return [_scalar(view, item) for item in value]
    if isinstance(value, Name):
        return str(value)
    if isinstance(value, str) or isinstance(value, bool) or isinstance(value, (int, float)):
        return value
    return None


def _field_type(ft: str | None, flags: int) -> str:
    if ft == "Tx":
        return "text"
    if ft == "Btn":
        if flags & PUSHBUTTON:
            return "pushbutton"
        return "radio" if flags & RADIO else "checkbox"
    if ft == "Ch":
        return "combobox" if flags & COMBO else "listbox"
    if ft == "Sig":
        return "signature"
    return "unknown" if ft else "unsupported"


def _rect(view: DocumentView, node: dict):
    raw = view.resolve(node.get("Rect"))
    if not isinstance(raw, list) or len(raw) != 4:
        return None
    try:
        return [round(float(view.resolve(item)), 3) for item in raw]
    except (TypeError, ValueError):
        return None


def _options(view: DocumentView, raw) -> list:
    raw = view.resolve(raw)
    if not isinstance(raw, list):
        return []
    result = []
    for item in raw:
        item = view.resolve(item)
        if isinstance(item, list) and item:
            result.append(_plain(view.resolve(item[-1])))
        elif isinstance(item, str):
            result.append(str(item))
    return [value for value in result if value is not None]


def _export_values(view: DocumentView, nodes: list) -> list:
    values = []
    for node in nodes:
        appearance = view.resolve(node.get("AP")) if isinstance(node, dict) else None
        normal = view.resolve(appearance.get("N")) if isinstance(appearance, dict) else None
        if isinstance(normal, dict):
            for key in normal:
                if key != "Off" and key not in values:
                    values.append(str(key))
    return values


def _page_maps(view: DocumentView):
    by_number, by_widget = {}, {}
    for number, object_number, page in view.pages():
        if object_number is not None:
            by_number[object_number] = number
        annots = view.resolve(page.get("Annots"))
        for annot in annots if isinstance(annots, list) else []:
            if isinstance(annot, Ref):
                by_widget[(annot.number, annot.generation)] = number
    return by_number, by_widget


def _describe(view: DocumentView, node: dict, node_ref, kids: list, attributes: dict,
              name: str | None, by_number: dict, by_widget: dict) -> dict:
    flags = view.resolve(attributes.get("Ff"))
    flags = flags if isinstance(flags, int) and not isinstance(flags, bool) else 0
    field_type = _field_type(_plain(view.resolve(attributes.get("FT"))), flags)
    widgets = [view.resolve(kid) for kid in kids]
    widgets = [widget for widget in widgets if isinstance(widget, dict)]
    candidates = [node] + widgets
    page = None
    parent = view.resolve(node.get("P"))
    if isinstance(parent, dict):
        for object_number, page_number in by_number.items():
            if object_number in view.overrides:
                continue
            if view.document.objects.get(object_number) is parent:
                page = page_number
                break
    if page is None and node_ref is not None:
        page = by_widget.get((node_ref.number, node_ref.generation))
    if page is None:
        for kid in kids:
            if isinstance(kid, Ref) and (kid.number, kid.generation) in by_widget:
                page = by_widget[(kid.number, kid.generation)]
                break
    rect = _rect(view, node)
    if rect is None:
        for widget in widgets:
            rect = _rect(view, widget)
            if rect is not None:
                break
    value = _scalar(view, attributes.get("V"))
    tooltip = _plain(view.resolve(attributes.get("TU")))
    record = {
        "name": name,
        "type": field_type,
        "value": value,
        "default_value": _scalar(view, attributes.get("DV")),
        "page": page,
        "rect": rect,
        "read_only": bool(flags & READ_ONLY),
        "required": bool(flags & REQUIRED),
        "widget_count": max(1, len(widgets)) if field_type != "unsupported" else len(widgets),
        "_ref": node_ref if isinstance(node_ref, Ref) else None,
        "_node": node,
        "_attributes": attributes,
    }
    if tooltip:
        record["tooltip"] = tooltip
    if field_type == "text":
        record["multiline"] = bool(flags & MULTILINE)
        maximum = view.resolve(attributes.get("MaxLen"))
        if isinstance(maximum, int) and not isinstance(maximum, bool):
            record["max_length"] = maximum
    if field_type in ("checkbox", "radio"):
        record["checked"] = value not in (None, "Off", False)
        record["export_values"] = _export_values(view, candidates)
        record["no_toggle_to_off"] = bool(flags & NO_TOGGLE_TO_OFF)
    if field_type in ("combobox", "listbox"):
        record["options"] = _options(view, attributes.get("Opt"))
        record["multi_select"] = bool(flags & MULTI_SELECT)
    return record


def collect_fields(document: PdfDocument, overrides: dict | None = None,
                   limit: int = 500) -> tuple[list[dict], bool]:
    """Walk the field tree, keeping object references for later mutation."""
    view = DocumentView(document, overrides)
    number = view.catalog_number()
    catalog = view.resolve(Ref(number)) if number is not None else None
    form = view.resolve(catalog.get("AcroForm")) if isinstance(catalog, dict) else None
    if not isinstance(form, dict):
        return [], False
    by_number, by_widget = _page_maps(view)
    fields: list = []
    truncated = False

    def walk(ref, inherited: dict, prefix: str | None, depth: int):
        nonlocal truncated
        if depth > 32 or truncated:
            return
        node = view.resolve(ref)
        if not isinstance(node, dict):
            return
        partial = _plain(view.resolve(node.get("T")))
        name = ".".join(part for part in (prefix, partial) if part) or None
        attributes = dict(inherited)
        for key in INHERITABLE:
            if key in node:
                attributes[key] = node[key]
        raw_kids = view.resolve(node.get("Kids"))
        kids = raw_kids if isinstance(raw_kids, list) else []
        child_fields = []
        for kid in kids:
            resolved = view.resolve(kid)
            if isinstance(resolved, dict) and ("T" in resolved or "FT" in resolved or "Kids" in resolved):
                child_fields.append(kid)
        if child_fields:
            for kid in child_fields:
                walk(kid, attributes, name, depth + 1)
            return
        if "FT" not in attributes:
            return
        if len(fields) >= limit:
            truncated = True
            return
        fields.append(_describe(view, node, ref if isinstance(ref, Ref) else None,
                                kids, attributes, name, by_number, by_widget))

    roots = view.resolve(form.get("Fields"))
    for root in roots if isinstance(roots, list) else []:
        walk(root, {}, None, 0)
    return fields, truncated


def read_form(path: str | Path, limit: int = 500) -> dict:
    """Return the declared AcroForm field tree, or ``present: False``."""
    try:
        document = PdfDocument(Path(path).read_bytes())
    except (OSError, PdfSyntaxError) as exc:
        return {"present": None, "error": f"{type(exc).__name__}: {exc}"}
    if document.encrypted:
        return {"present": None, "error": "encrypted documents are not inspected"}
    catalog = document.catalog()
    form = document.resolve(catalog.get("AcroForm")) if isinstance(catalog, dict) else None
    if not isinstance(form, dict):
        return {"present": False, "field_count": 0, "fields": [], "truncated": False}
    fields, truncated = collect_fields(document, limit=limit)
    public = [{key: value for key, value in field.items() if not key.startswith("_")} for field in fields]
    if public:
        try:
            import fitz  # PyMuPDF
            fdoc = fitz.open(str(path))
            page_words_cache: dict[int, tuple[float, list]] = {}
            for rec in public:
                pno = rec.get("page")
                rct = rec.get("rect")
                if not isinstance(pno, int) or not (1 <= pno <= len(fdoc)) or not isinstance(rct, list) or len(rct) != 4:
                    continue
                if pno not in page_words_cache:
                    pg = fdoc[pno - 1]
                    page_words_cache[pno] = (float(pg.rect.height), pg.get_text("words"))
                ph, words = page_words_cache[pno]
                x0, y0_pdf, x1, y1_pdf = float(rct[0]), float(rct[1]), float(rct[2]), float(rct[3])
                top_y = ph - max(y0_pdf, y1_pdf)
                bot_y = ph - min(y0_pdf, y1_pdf)
                near = []
                for w in words:
                    wx0, wy0, wx1, wy1, wtxt = float(w[0]), float(w[1]), float(w[2]), float(w[3]), str(w[4]).strip()
                    if not wtxt:
                        continue
                    if (top_y - 24.0 <= wy1 <= bot_y + 10.0) and (x0 - 150.0 <= wx1 <= x1 + 60.0):
                        near.append((round(wy0 / 6.0), wx0, wtxt))
                if near:
                    near.sort()
                    lbl = " ".join(x[2] for x in near)[:140].strip()
                    if lbl:
                        rec["nearby_label"] = lbl
            fdoc.close()
        except Exception:
            pass
    need_appearances = document.resolve(form.get("NeedAppearances"))
    return {
        "present": True,
        "need_appearances": bool(need_appearances) if isinstance(need_appearances, bool) else False,
        "field_count": len(public),
        "fields": public,
        "truncated": truncated,
    }
