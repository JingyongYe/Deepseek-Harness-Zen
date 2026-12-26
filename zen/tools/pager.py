"""Pager: Context Working-Memory Paging Subsystem with Binary Line-Offset Index (`page://<id>`).

Classical operating systems virtualize scarce physical RAM by paging memory frames to disk.
For an Agent Principal, the LLM context window is the scarcest working memory, yet POSIX pipes
stream unbounded byte outputs directly into the caller.

`Pager` enforces a bounded per-call context return budget (`default_budget_chars = 12,000`),
spills oversized payloads losslessly to `/var/lib/agentos/pages/pg-<sha256[:16]>.txt`, and
builds a compact little-endian uint64 `LineOffsetIndex` (`pg-<id>.idx`) at spill time so
`page.read(offset, limit)` performs O(1) `os.pread` seeks without loading multi-MB logs into RAM.
"""
from __future__ import annotations

from collections import deque
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import threading
from typing import Any


def default_page_dir() -> Path:
    env = os.environ.get("AGENTOS_PAGE_DIR")
    if env:
        p = Path(env)
        p.mkdir(parents=True, exist_ok=True)
        return p
    preferred = Path("/var/lib/agentos/pages")
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        probe = preferred / ".probe"
        probe.touch()
        probe.unlink()
        return preferred
    except OSError:
        fallback = Path("/tmp/agentos-pages")
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _build_line_offset_index(raw: bytes) -> tuple[bytes, int]:
    """Build packed little-endian uint64 array `[b_0, b_1, ..., b_N]` where `N = total_lines`."""
    if not raw:
        return struct.pack("<1Q", 0), 0
    offsets = [0]
    pos = 0
    n = len(raw)
    while True:
        idx = raw.find(b"\n", pos)
        if idx == -1:
            break
        if idx + 1 < n:
            offsets.append(idx + 1)
        pos = idx + 1
    total_lines = len(offsets)
    offsets.append(n)
    return struct.pack(f"<{len(offsets)}Q", *offsets), total_lines


class Pager:
    """Kernel context pager backing `page://<id>` handles and O(1) `page.read` line seeks."""

    def __init__(self, page_dir: Path | None = None, default_budget_chars: int = 12000):
        self.page_dir = page_dir or default_page_dir()
        self.page_dir.mkdir(parents=True, exist_ok=True)
        self.default_budget_chars = default_budget_chars
        self._lock = threading.Lock()

    def _clean_id(self, page_id: str) -> str:
        pid = page_id.strip()
        if pid.startswith("page://"):
            pid = pid[len("page://"):]
        if not re.fullmatch(r"pg-[0-9a-f]{16}", pid):
            raise ValueError(f"Invalid page_id: {page_id!r}")
        return pid

    def store_text(self, text: str, *, source_uri: str = "", label: str = "output") -> dict[str, Any]:
        raw = text.encode("utf-8", errors="replace")
        digest = hashlib.sha256(raw).hexdigest()
        page_id = f"pg-{digest[:16]}"
        idx_bytes, total_lines = _build_line_offset_index(raw)
        meta = {
            "page_id": page_id,
            "page_uri": f"page://{page_id}",
            "label": label,
            "source_uri": source_uri,
            "sha256": digest,
            "total_chars": len(text),
            "total_bytes": len(raw),
            "total_lines": total_lines,
            "indexed": True,
            "created_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        with self._lock:
            txt_path = self.page_dir / f"{page_id}.txt"
            idx_path = self.page_dir / f"{page_id}.idx"
            meta_path = self.page_dir / f"{page_id}.json"
            if not txt_path.is_file() or not idx_path.is_file():
                txt_path.write_bytes(raw)
                idx_path.write_bytes(idx_bytes)
                meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return meta

    def maybe_page_text(
        self,
        text: str,
        *,
        budget_chars: int | None = None,
        source_uri: str = "",
        label: str = "output",
    ) -> dict[str, Any]:
        budget = int(budget_chars or self.default_budget_chars)
        if len(text) <= budget:
            return {
                "paged": False,
                "total_chars": len(text),
                "total_lines": len(text.splitlines()),
                "content": text,
            }
        meta = self.store_text(text, source_uri=source_uri, label=label)
        half = max(256, budget // 2)
        return {
            "paged": True,
            "page_id": meta["page_id"],
            "page_uri": meta["page_uri"],
            "total_chars": meta["total_chars"],
            "total_lines": meta["total_lines"],
            "head_preview": text[:half],
            "tail_preview": text[-half:],
            "hint": f"Output exceeded {budget} chars and was paged cleanly. Call `page.read` with page_id='{meta['page_id']}' (offset/limit or grep) to inspect slices.",
        }

    def maybe_page_value(
        self,
        value: Any,
        *,
        budget_chars: int | None = None,
        source_uri: str = "",
        label: str = "observation",
    ) -> Any:
        budget = int(budget_chars or self.default_budget_chars)
        serialized = json.dumps(value, ensure_ascii=False, indent=2) if not isinstance(value, str) else value
        if len(serialized) <= budget:
            return value
        paged = self.maybe_page_text(serialized, budget_chars=budget, source_uri=source_uri, label=label)
        if isinstance(value, dict):
            summary_keys = {
                k: v
                for k, v in value.items()
                if isinstance(v, (int, float, bool, type(None))) or (isinstance(v, str) and len(v) <= 240)
            }
            return {"summary": summary_keys, **paged}
        return paged

    def read(
        self,
        page_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        grep: str | None = None,
        context_lines: int = 2,
    ) -> dict[str, Any]:
        pid = self._clean_id(page_id)
        txt_path = self.page_dir / f"{pid}.txt"
        idx_path = self.page_dir / f"{pid}.idx"
        meta_path = self.page_dir / f"{pid}.json"
        if not txt_path.is_file():
            raise FileNotFoundError(f"Unknown kernel page: {page_id}")
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {"page_id": pid}

        if grep:
            rx = re.compile(grep, re.IGNORECASE)
            ctx = max(0, min(int(context_lines), 20))
            max_hits = max(1, min(int(limit), 200))
            prev_ring: deque[str] = deque(maxlen=ctx)
            matches: list[dict[str, Any]] = []
            pending: list[tuple[dict[str, Any], int]] = []
            total_lines = 0
            with txt_path.open("r", encoding="utf-8", errors="replace") as f:
                for idx, raw_ln in enumerate(f):
                    total_lines += 1
                    ln = raw_ln.rstrip("\r\n")
                    still_pending: list[tuple[dict[str, Any], int]] = []
                    for hit_obj, rem in pending:
                        hit_obj["window"].append(ln)
                        if rem > 1:
                            still_pending.append((hit_obj, rem - 1))
                    pending = still_pending

                    if len(matches) < max_hits and rx.search(ln):
                        win = list(prev_ring) + [ln]
                        hit_obj = {
                            "line_number": idx + 1,
                            "line": ln,
                            "window": win,
                        }
                        matches.append(hit_obj)
                        if ctx > 0:
                            pending.append((hit_obj, ctx))
                    if ctx > 0:
                        prev_ring.append(ln)

            return {
                "page_id": pid,
                "page_uri": f"page://{pid}",
                "total_lines": int(meta.get("total_lines") or total_lines),
                "grep": grep,
                "match_count": len(matches),
                "matches": matches,
            }

        start = max(0, int(offset))
        count = max(1, min(int(limit), 500))

        # Fast O(1) indexed byte-offset pread path via `pg-<id>.idx`
        if idx_path.is_file() and "total_lines" in meta:
            total_lines = int(meta["total_lines"])
            total_chars = int(meta.get("total_chars", 0))
            if start >= total_lines or total_lines == 0:
                return {
                    "page_id": pid,
                    "page_uri": f"page://{pid}",
                    "total_lines": total_lines,
                    "total_chars": total_chars,
                    "offset": start,
                    "limit": count,
                    "next_offset": None,
                    "lines": [],
                    "bytes_read": 0,
                    "source_uri": meta.get("source_uri", ""),
                }
            end = min(total_lines, start + count)
            idx_fd = os.open(str(idx_path), os.O_RDONLY)
            try:
                b0 = struct.unpack("<Q", os.pread(idx_fd, 8, start * 8))[0]
                b1 = struct.unpack("<Q", os.pread(idx_fd, 8, end * 8))[0]
            finally:
                os.close(idx_fd)
            txt_fd = os.open(str(txt_path), os.O_RDONLY)
            try:
                chunk = os.pread(txt_fd, max(0, b1 - b0), b0)
            finally:
                os.close(txt_fd)
            sliced = chunk.decode("utf-8", errors="replace").splitlines()
            return {
                "page_id": pid,
                "page_uri": f"page://{pid}",
                "total_lines": total_lines,
                "total_chars": total_chars,
                "offset": start,
                "limit": count,
                "next_offset": start + len(sliced) if (start + len(sliced)) < total_lines else None,
                "lines": [{"line_number": start + i + 1, "text": s} for i, s in enumerate(sliced)],
                "bytes_read": len(chunk),
                "source_uri": meta.get("source_uri", ""),
            }

        # Fallback for legacy unindexed page files
        text = txt_path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        sliced = lines[start : start + count]
        return {
            "page_id": pid,
            "page_uri": f"page://{pid}",
            "total_lines": len(lines),
            "total_chars": len(text),
            "offset": start,
            "limit": count,
            "next_offset": start + len(sliced) if (start + len(sliced)) < len(lines) else None,
            "lines": [{"line_number": start + i + 1, "text": s} for i, s in enumerate(sliced)],
            "source_uri": meta.get("source_uri", ""),
        }

    def list_pages(self, limit: int = 20) -> list[dict[str, Any]]:
        metas = sorted(self.page_dir.glob("pg-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[: max(1, int(limit))]
        return [json.loads(p.read_text(encoding="utf-8")) for p in metas]


# Backward-compatible alias
PageStore = Pager
