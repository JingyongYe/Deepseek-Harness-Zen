#!/usr/bin/env python3
"""Headless PDF observation and page/image extraction (`pdf.*` System App).

Uses Poppler utilities (`pdfinfo`, `pdftotext`, `pdfimages`, `pdfseparate`,
`pdfunite`) baked into the Deepseek-Harness-Zen distribution, with revision checking.
AcroForm fields and positioned text blocks are read without extra SDKs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from .edits import PdfEditor, fill_form_fields, rotate_pages


OUTPUT_OPS = ("extract_text", "extract_pages", "merge_pdfs", "extract_images")
MUTATION_OPS = ("fill_form_fields", "rotate_pages")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _run(argv: list[str]) -> str:
    proc = subprocess.run(argv, text=True, capture_output=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"PDF command failed ({argv[0]}): {proc.stderr.strip()}")
    return proc.stdout


def _tag(element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _text_blocks(pdf_path: Path, page: int, limit: int = 500, max_chars: int = 2000) -> dict:
    """Positioned text blocks for one page, in PDF user space (bottom-left)."""
    raw = _run(["pdftotext", "-bbox-layout", "-f", str(page), "-l", str(page), str(pdf_path), "-"])
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise RuntimeError(f"unreadable layout output: {exc}") from exc
    node = next((element for element in root.iter() if _tag(element) == "page"), None)
    if node is None:
        return {"page": page, "page_size": None, "blocks": [], "truncated": False}
    width = float(node.get("width") or 0)
    height = float(node.get("height") or 0)
    blocks, truncated = [], False
    for block in node.iter():
        if _tag(block) != "block":
            continue
        if len(blocks) >= limit:
            truncated = True
            break
        try:
            x0, y0, x1, y1 = (float(block.get(name) or 0) for name in ("xMin", "yMin", "xMax", "yMax"))
        except ValueError:
            continue
        words = [word.text for word in block.iter() if _tag(word) == "word" and word.text]
        blocks.append({
            "bbox": [round(x0, 3), round(height - y1, 3), round(x1, 3), round(height - y0, 3)],
            "text": " ".join(words)[:max_chars],
            "line_count": sum(1 for element in block.iter() if _tag(element) == "line"),
        })
    return {"page": page, "page_size": [round(width, 3), round(height, 3)],
            "blocks": blocks, "truncated": truncated}


def _form_summary(pdf_path: Path, metadata: dict[str, str]) -> dict:
    if str(metadata.get("Encrypted", "")).lower() == "yes":
        return {"present": None, "error": "encrypted documents are not inspected"}
    from .forms import read_form
    try:
        return read_form(pdf_path)
    except (OSError, ValueError) as exc:
        return {"present": None, "error": f"{type(exc).__name__}: {exc}"}


def _page_rotations(pdf_path: Path, total_pages: int) -> dict[int, int]:
    """Effective ``/Rotate`` per page, as resolved by Poppler."""
    if total_pages <= 0:
        return {}
    raw = _run(["pdfinfo", "-f", "1", "-l", str(total_pages), str(pdf_path)])
    rotations = {}
    for match in re.finditer(r"^Page\s+(\d+)\s+rot:\s*(-?\d+)\s*$", raw, re.MULTILINE):
        rotations[int(match.group(1))] = int(match.group(2))
    return rotations


def observe_pdf(
    path: str | Path,
    page: int | None = None,
    cursor: int = 0,
    limit: int = 20,
    max_chars: int = 16384,
    include_blocks: bool = False,
    include_form: bool = True,
) -> dict:
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise FileNotFoundError(str(pdf_path))
    if cursor < 0 or not 1 <= limit <= 100 or not 256 <= max_chars <= 262144:
        raise ValueError("Invalid pagination parameters")

    revision = _sha256(pdf_path)
    info_raw = _run(["pdfinfo", str(pdf_path)])
    metadata: dict[str, str] = {}
    for line in info_raw.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            metadata[k.strip()] = v.strip()
    total_pages = int(metadata.get("Pages", "0") or 0)

    images_raw = _run(["pdfimages", "-list", str(pdf_path)])
    image_lines = [line.strip() for line in images_raw.splitlines()[2:] if line.strip()]

    if page is not None:
        if not 1 <= page <= max(1, total_pages):
            raise ValueError(f"Page {page} out of range (1..{total_pages})")
        start_page, end_page = page, page
    else:
        start_page = cursor + 1
        end_page = min(total_pages, cursor + limit)

    pages_out = []
    rotations = _page_rotations(pdf_path, total_pages) if total_pages > 0 else {}
    if total_pages > 0 and start_page <= total_pages:
        for pno in range(start_page, end_page + 1):
            text = _run(["pdftotext", "-f", str(pno), "-l", str(pno), "-layout", str(pdf_path), "-"])
            clipped = len(text) > max_chars
            record = {
                "ref": f"page:{pno}",
                "page": pno,
                "rotation": rotations.get(pno, 0),
                "text": text[:max_chars],
                "text_length": len(text),
                "truncated": clipped,
            }
            if include_blocks:
                try:
                    record["layout"] = _text_blocks(pdf_path, pno)
                except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                    record["layout"] = {"page": pno, "blocks": [], "truncated": False, "error": str(exc)}
            pages_out.append(record)

    next_cursor = end_page if (page is None and end_page < total_pages) else None
    return {
        "path": str(pdf_path),
        "format": "pdf",
        "revision": revision,
        "total_pages": total_pages,
        "metadata": metadata,
        "embedded_image_count": len(image_lines),
        "form": _form_summary(pdf_path, metadata) if include_form else None,
        "pages": pages_out,
        "next_cursor": next_cursor,
    }


def execute_pdf(
    path: str | Path,
    expected_revision: str,
    commands: list[dict],
) -> dict:
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise FileNotFoundError(str(pdf_path))
    data = pdf_path.read_bytes()
    current_rev = hashlib.sha256(data).hexdigest()
    if current_rev != expected_revision:
        raise ValueError("Revision conflict")
    if not isinstance(commands, list) or not commands:
        raise ValueError("commands must be a non-empty list")
    supported = OUTPUT_OPS + MUTATION_OPS
    for cmd in commands:
        if not isinstance(cmd, dict) or cmd.get("op") not in supported:
            raise ValueError(f"Unsupported PDF command: {cmd.get('op') if isinstance(cmd, dict) else cmd}")

    effects: dict[int, dict] = {}
    editor = None
    mutations = [(index, cmd) for index, cmd in enumerate(commands) if cmd["op"] in MUTATION_OPS]
    if mutations and len(mutations) != len(commands):
        raise ValueError("Mutation and output operations cannot be mixed in one call")
    if mutations:
        editor = PdfEditor(pdf_path, data)
        for index, cmd in mutations:
            if cmd["op"] == "fill_form_fields":
                applied = fill_form_fields(editor, cmd.get("fields"))
                effects[index] = {"op": "fill_form_fields", "fields": applied}
            else:
                applied = rotate_pages(editor, cmd.get("pages", "all"), cmd.get("degrees"),
                                       cmd.get("mode", "set"))
                effects[index] = {"op": "rotate_pages", "pages": applied}

    for index, cmd in enumerate(commands):
        op = cmd["op"]
        if op in MUTATION_OPS:
            continue
        if op == "extract_text":
            dest = Path(cmd["output_path"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            argv = ["pdftotext", "-layout"]
            if "start_page" in cmd:
                argv.extend(["-f", str(int(cmd["start_page"]))])
            if "end_page" in cmd:
                argv.extend(["-l", str(int(cmd["end_page"]))])
            argv.extend([str(pdf_path), str(dest)])
            _run(argv)
            effects[index] = {"op": op, "output_path": str(dest), "sha256": _sha256(dest)}
        elif op == "extract_pages":
            dest = Path(cmd["output_path"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            pages = [int(p) for p in cmd["pages"]]
            if not pages:
                raise ValueError("pages must be non-empty")
            with tempfile.TemporaryDirectory(prefix="agentos-pdf-") as tmp:
                part_paths = []
                for idx, pno in enumerate(pages):
                    part = Path(tmp) / f"page_{idx:04d}.pdf"
                    _run(["pdfseparate", "-f", str(pno), "-l", str(pno), str(pdf_path), str(part)])
                    part_paths.append(str(part))
                if len(part_paths) == 1:
                    shutil.copy2(part_paths[0], dest)
                else:
                    _run(["pdfunite", *part_paths, str(dest)])
            effects[index] = {"op": op, "output_path": str(dest), "pages": pages, "sha256": _sha256(dest)}
        elif op == "merge_pdfs":
            dest = Path(cmd["output_path"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            inputs = [str(Path(p)) for p in cmd["input_paths"]]
            if len(inputs) < 2:
                raise ValueError("merge_pdfs requires at least 2 input_paths")
            _run(["pdfunite", *inputs, str(dest)])
            effects[index] = {"op": op, "output_path": str(dest), "sha256": _sha256(dest)}
        else:
            out_dir = Path(cmd["output_dir"])
            out_dir.mkdir(parents=True, exist_ok=True)
            prefix = out_dir / str(cmd.get("prefix", "img"))
            argv = ["pdfimages", "-png"]
            if "page" in cmd:
                pno = str(int(cmd["page"]))
                argv.extend(["-f", pno, "-l", pno])
            argv.extend([str(pdf_path), str(prefix)])
            _run(argv)
            exported = sorted(str(p) for p in out_dir.glob(f"{prefix.name}*"))
            effects[index] = {"op": op, "output_dir": str(out_dir), "images": exported}

    revision = current_rev
    commit = None
    if editor is not None:
        commit = editor.commit()
        revision = commit["revision"]

    ordered = [effects[index] for index in sorted(effects)]
    result = {
        "path": str(pdf_path),
        "revision": revision,
        "previous_revision": current_rev,
        "operations": len(ordered),
        "effects": ordered,
    }
    if commit is not None:
        result["commit"] = {key: commit[key] for key in ("previous_revision", "revision",
                                                         "mutation", "verification")}
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-pdf")
    sub = parser.add_subparsers(dest="subcommand", required=True)
    obs = sub.add_parser("observe")
    obs.add_argument("path")
    obs.add_argument("--page", type=int, default=None)
    obs.add_argument("--cursor", type=int, default=0)
    obs.add_argument("--limit", type=int, default=20)
    obs.add_argument("--max-chars", type=int, default=16384)
    obs.add_argument("--blocks", action="store_true", help="include positioned text blocks per page")
    obs.add_argument("--no-form", action="store_true", help="skip AcroForm field discovery")

    exe = sub.add_parser("execute")
    exe.add_argument("path")
    exe.add_argument("--expected-revision", required=True)
    exe.add_argument("--commands", required=True)

    args = parser.parse_args(argv)
    if args.subcommand == "observe":
        out = observe_pdf(args.path, page=args.page, cursor=args.cursor, limit=args.limit, max_chars=args.max_chars,
                          include_blocks=args.blocks, include_form=not args.no_form)
    else:
        out = execute_pdf(args.path, expected_revision=args.expected_revision, commands=json.loads(args.commands))
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
