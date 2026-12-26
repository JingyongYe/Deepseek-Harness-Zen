#!/usr/bin/env python3
"""Transact on JSON, INI, Mozilla prefs.js, and SQLite configuration files.

Part of AgentOS OSCore (`config.*`). Uses atomic file replacement with
O_NOFOLLOW, flock, dual fsync, and SHA-256 expected_revision verification.
"""
from __future__ import annotations

import argparse
import configparser
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import sys

from .capabilities.office.file_edit import commit_file


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


PREF_LINE_RE = re.compile(r'^\s*user_pref\(\s*"([^"]+)"\s*,\s*(.+?)\s*\)\s*;\s*$')


def detect_format(path: Path, fmt: str = "auto") -> str:
    if fmt != "auto":
        return fmt
    name = path.name.lower()
    suffix = path.suffix.lower()
    if suffix in {".json", ".jsonc"}:
        return "json"
    if name == "prefs.js" or suffix == ".js":
        return "prefs"
    if suffix in {".ini", ".cfg", ".conf"} or name in {"vlcrc", "profiles.ini"}:
        return "ini"
    if suffix in {".sqlite", ".sqlite3", ".db"}:
        return "sqlite"
    raise ValueError(f"Cannot auto-detect config format for {path}; specify --format")


def _parse_prefs(text: str) -> dict[str, object]:
    entries: dict[str, object] = {}
    for line in text.splitlines():
        match = PREF_LINE_RE.match(line)
        if not match:
            continue
        key, raw_val = match.group(1), match.group(2)
        try:
            entries[key] = json.loads(raw_val)
        except ValueError:
            entries[key] = raw_val
    return entries


def _apply_prefs_operations(text: str, operations: list[dict]) -> str:
    lines = text.splitlines()
    for op in operations:
        kind = op["op"]
        key = str(op["key"])
        if kind == "set":
            encoded_val = json.dumps(op["value"], ensure_ascii=False)
            new_line = f'user_pref("{key}", {encoded_val});'
            replaced = False
            for idx, line in enumerate(lines):
                match = PREF_LINE_RE.match(line)
                if match and match.group(1) == key:
                    lines[idx] = new_line
                    replaced = True
                    break
            if not replaced:
                lines.append(new_line)
        elif kind == "delete":
            lines = [
                line for line in lines
                if not (PREF_LINE_RE.match(line) and PREF_LINE_RE.match(line).group(1) == key)
            ]
        else:
            raise ValueError(f"Unsupported prefs operation: {kind}")
    return "\n".join(lines) + ("\n" if lines else "")


def _parse_ini(text: str) -> dict[str, dict[str, str]]:
    lines = text.splitlines()
    has_section = any(line.strip().startswith("[") and line.strip().endswith("]") for line in lines)
    wrapped = text if has_section else "[__global__]\n" + text
    parser = configparser.RawConfigParser()
    parser.optionxform = str
    parser.read_string(wrapped)
    return {section: dict(parser.items(section)) for section in parser.sections()}


def _apply_ini_operations(text: str, operations: list[dict]) -> str:
    lines = text.splitlines()
    has_section = any(line.strip().startswith("[") and line.strip().endswith("]") for line in lines)
    wrapped = text if has_section else "[__global__]\n" + text
    parser = configparser.RawConfigParser()
    parser.optionxform = str
    parser.read_string(wrapped)
    for op in operations:
        kind = op["op"]
        raw_key = str(op["key"])
        if "." in raw_key and has_section:
            section, key = raw_key.split(".", 1)
        else:
            section = str(op.get("section") or ("__global__" if not has_section else "General"))
            key = raw_key
        if kind == "set":
            if not parser.has_section(section):
                parser.add_section(section)
            parser.set(section, key, str(op["value"]))
        elif kind == "delete":
            if parser.has_section(section):
                parser.remove_option(section, key)
        else:
            raise ValueError(f"Unsupported INI operation: {kind}")
    buf = io.StringIO()
    parser.write(buf, space_around_delimiters=False)
    out = buf.getvalue()
    if not has_section and out.startswith("[__global__]\n"):
        out = out[len("[__global__]\n"):]
    return out


def observe_config(path: str | Path, fmt: str = "auto", query: str | None = None) -> dict:
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(str(target))
    resolved_fmt = detect_format(target, fmt)
    revision = sha256_file(target)

    if resolved_fmt == "json":
        data = json.loads(target.read_text(encoding="utf-8"))
        return {"path": str(target), "format": "json", "revision": revision, "data": data}
    if resolved_fmt == "prefs":
        entries = _parse_prefs(target.read_text(encoding="utf-8", errors="replace"))
        return {"path": str(target), "format": "prefs", "revision": revision, "entries": entries}
    if resolved_fmt == "ini":
        sections = _parse_ini(target.read_text(encoding="utf-8", errors="replace"))
        return {"path": str(target), "format": "ini", "revision": revision, "sections": sections}
    if resolved_fmt == "sqlite":
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            tables = [
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall()
            ]
            rows = []
            if query:
                if not query.lstrip().upper().startswith("SELECT"):
                    raise ValueError("config.observe sqlite query must be a SELECT statement")
                rows = [dict(r) for r in conn.execute(query).fetchall()]
            return {"path": str(target), "format": "sqlite", "revision": revision, "tables": tables, "rows": rows}
        finally:
            conn.close()
    raise ValueError(f"Unsupported config format: {resolved_fmt}")


def patch_config(
    path: str | Path,
    expected_revision: str,
    operations: list[dict],
    fmt: str = "auto",
) -> dict:
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(str(target))
    if not isinstance(operations, list) or not operations:
        raise ValueError("operations must be a non-empty list")
    resolved_fmt = detect_format(target, fmt)

    def writer(raw: bytes, working_copy: Path):
        working_copy.write_bytes(raw)
        if resolved_fmt == "json":
            data = json.loads(working_copy.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Top-level JSON config must be an object")
            for op in operations:
                kind = op.get("op")
                key = str(op["key"])
                if kind == "set":
                    data[key] = op["value"]
                elif kind == "delete":
                    data.pop(key, None)
                elif kind == "merge":
                    if not isinstance(op.get("value"), dict):
                        raise ValueError("merge value must be an object")
                    current = data.get(key)
                    if isinstance(current, dict):
                        current.update(op["value"])
                    else:
                        data[key] = dict(op["value"])
                else:
                    raise ValueError(f"Unsupported JSON operation: {kind}")
            working_copy.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        elif resolved_fmt == "prefs":
            updated = _apply_prefs_operations(working_copy.read_text(encoding="utf-8", errors="replace"), operations)
            working_copy.write_text(updated, encoding="utf-8")
        elif resolved_fmt == "ini":
            updated = _apply_ini_operations(working_copy.read_text(encoding="utf-8", errors="replace"), operations)
            working_copy.write_text(updated, encoding="utf-8")
        elif resolved_fmt == "sqlite":
            conn = sqlite3.connect(str(working_copy))
            try:
                with conn:
                    for op in operations:
                        if op.get("op") != "sql":
                            raise ValueError("SQLite operations require op='sql'")
                        conn.execute(str(op["sql"]), op.get("params", []))
            finally:
                conn.close()
        else:
            raise ValueError(f"Unsupported config format: {resolved_fmt}")
        return {"operations": len(operations)}

    commit = commit_file(
        target,
        expected_revision=expected_revision,
        suffix=target.suffix.lower(),
        writer=writer,
    )
    return {
        "path": str(target),
        "format": resolved_fmt,
        **commit,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-config")
    sub = parser.add_subparsers(dest="subcommand", required=True)
    obs = sub.add_parser("observe")
    obs.add_argument("path")
    obs.add_argument("--format", default="auto")
    obs.add_argument("--query", default=None)

    pat = sub.add_parser("patch")
    pat.add_argument("path")
    pat.add_argument("--expected-revision", required=True)
    pat.add_argument("--operations", required=True, help="JSON list of operations")
    pat.add_argument("--format", default="auto")

    args = parser.parse_args(argv)
    if args.subcommand == "observe":
        out = observe_config(args.path, fmt=args.format, query=args.query)
    else:
        out = patch_config(
            args.path,
            expected_revision=args.expected_revision,
            operations=json.loads(args.operations),
            fmt=args.format,
        )
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
