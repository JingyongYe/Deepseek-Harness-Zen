"""OS-native S4 database and structured tabular data primitives (`db.inspect`, `db.query`).

Provides bounded schema inspection, summary statistics, and parameterized SQL querying
over SQLite databases and CSV/TSV/JSONL tabular files.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _infer_numeric_stats(values: list[str]) -> dict[str, Any]:
    nums: list[float] = []
    non_empty = 0
    for v in values:
        s = "" if v is None else str(v).strip()
        if not s:
            continue
        non_empty += 1
        try:
            nums.append(float(s))
        except ValueError:
            pass
    nulls = len(values) - non_empty
    if non_empty > 0 and len(nums) == non_empty:
        return {
            "inferred_type": "numeric",
            "non_null": non_empty,
            "nulls": nulls,
            "min": min(nums),
            "max": max(nums),
            "mean": round(sum(nums) / len(nums), 6),
        }
    return {
        "inferred_type": "text",
        "non_null": non_empty,
        "nulls": nulls,
        "distinct_sampled": len({str(v) for v in values if v is not None and str(v).strip()}),
    }


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def db_inspect(path: str, sample_rows: int = 5, max_tables: int = 50) -> dict[str, Any]:
    """Inspect schema, keys, indexes, row counts, and sample rows of SQLite or CSV/TSV/JSONL."""
    target = Path(path).resolve()
    if not target.is_file():
        raise FileNotFoundError(str(target))
    if not 0 <= int(sample_rows) <= 50:
        raise ValueError("sample_rows must be in [0, 50]")
    if not 1 <= int(max_tables) <= 200:
        raise ValueError("max_tables must be in [1, 200]")

    suffix = target.suffix.lower()
    rev = _sha256_file(target)
    size = target.stat().st_size

    if suffix in {".sqlite", ".sqlite3", ".db"}:
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            all_tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') "
                    "AND name NOT LIKE 'sqlite_%' ORDER BY type, name"
                ).fetchall()
            ]
            tables_info = []
            for tbl in all_tables[:max_tables]:
                q = _quote_ident(tbl)
                cols = [
                    {
                        "name": row["name"],
                        "type": row["type"],
                        "notnull": bool(row["notnull"]),
                        "default": row["dflt_value"],
                        "pk": bool(row["pk"]),
                    }
                    for row in conn.execute(f"PRAGMA table_info({q})").fetchall()
                ]
                fks = [
                    {
                        "from": row["from"],
                        "table": row["table"],
                        "to": row["to"],
                    }
                    for row in conn.execute(f"PRAGMA foreign_key_list({q})").fetchall()
                ]
                idxs = [row["name"] for row in conn.execute(f"PRAGMA index_list({q})").fetchall()]
                try:
                    row_count = int(conn.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0])
                except sqlite3.Error:
                    row_count = None
                samples = []
                if sample_rows > 0:
                    try:
                        cur = conn.execute(f"SELECT * FROM {q} LIMIT ?", (int(sample_rows),))
                        samples = [dict(r) for r in cur.fetchall()]
                    except sqlite3.Error:
                        samples = []
                tables_info.append({
                    "name": tbl,
                    "row_count": row_count,
                    "columns": cols,
                    "foreign_keys": fks,
                    "indexes": idxs,
                    "sample_rows": samples,
                })
            return {
                "path": str(target),
                "format": "sqlite",
                "bytes": size,
                "revision": rev,
                "table_count": len(all_tables),
                "truncated_tables": len(all_tables) > max_tables,
                "tables": tables_info,
            }
        finally:
            conn.close()

    if suffix in {".csv", ".tsv"}:
        delim = "\t" if suffix == ".tsv" else ","
        with target.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.reader(f, delimiter=delim)
            header = next(reader, [])
            total_rows = 0
            samples: list[dict[str, Any]] = []
            col_buckets: list[list[str]] = [[] for _ in header]
            for row in reader:
                total_rows += 1
                if len(samples) < sample_rows:
                    padded = row + [""] * max(0, len(header) - len(row))
                    samples.append(dict(zip(header, padded)))
                if total_rows <= 2000:
                    for idx in range(len(header)):
                        col_buckets[idx].append(row[idx] if idx < len(row) else "")
        col_stats = [
            {"name": name, **_infer_numeric_stats(col_buckets[i])}
            for i, name in enumerate(header)
        ]
        return {
            "path": str(target),
            "format": suffix.lstrip("."),
            "bytes": size,
            "revision": rev,
            "row_count": total_rows,
            "column_count": len(header),
            "columns": col_stats,
            "sample_rows": samples,
        }

    if suffix == ".jsonl":
        total_rows = 0
        samples = []
        keys_seen: list[str] = []
        key_set: set[str] = set()
        with target.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                total_rows += 1
                if total_rows <= 500:
                    obj = json.loads(s)
                    if isinstance(obj, dict):
                        for k in obj.keys():
                            if k not in key_set:
                                key_set.add(k)
                                keys_seen.append(k)
                    if len(samples) < sample_rows:
                        samples.append(obj)
        return {
            "path": str(target),
            "format": "jsonl",
            "bytes": size,
            "revision": rev,
            "row_count": total_rows,
            "keys": keys_seen[:100],
            "sample_rows": samples,
        }

    raise ValueError(f"Unsupported database/tabular format: {suffix}")


def _load_tabular_into_memory_db(target: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    suffix = target.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        delim = "\t" if suffix == ".tsv" else ","
        with target.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.reader(f, delimiter=delim)
            header = next(reader, [])
            if not header:
                raise ValueError("Empty CSV/TSV file")
            clean_cols = [c.strip() or f"col_{i}" for i, c in enumerate(header)]
            col_defs = ", ".join(f"{_quote_ident(c)} TEXT" for c in clean_cols)
            conn.execute(f'CREATE TABLE "data" ({col_defs})')
            placeholders = ", ".join("?" for _ in clean_cols)
            batch = []
            for row in reader:
                padded = row[: len(clean_cols)] + [None] * max(0, len(clean_cols) - len(row))
                batch.append(padded)
                if len(batch) >= 1000:
                    conn.executemany(f'INSERT INTO "data" VALUES ({placeholders})', batch)
                    batch.clear()
            if batch:
                conn.executemany(f'INSERT INTO "data" VALUES ({placeholders})', batch)
            conn.commit()
        return conn
    raise ValueError(f"SQL query on tabular file only supports .csv/.tsv (got {suffix})")


def db_query(
    path: str,
    sql: str,
    params: list[Any] | None = None,
    readonly: bool = True,
    max_rows: int = 200,
    export_path: str | None = None,
    export_format: str = "json",
    expected_revision: str | None = None,
) -> dict[str, Any]:
    """Execute a bounded parameterized SQL query over SQLite (or read-only CSV/TSV via table `data`)."""
    target = Path(path).resolve()
    if not target.is_file():
        raise FileNotFoundError(str(target))
    if not 1 <= int(max_rows) <= 5000:
        raise ValueError("max_rows must be in [1, 5000]")
    if export_format not in ("json", "jsonl", "csv"):
        raise ValueError("export_format must be json, jsonl, or csv")

    suffix = target.suffix.lower()
    is_tabular = suffix in {".csv", ".tsv"}
    if is_tabular and not readonly:
        raise ValueError("CSV/TSV SQL queries via table `data` are strictly read-only")

    before_rev = _sha256_file(target)
    if expected_revision is not None and before_rev != expected_revision:
        raise ValueError(f"Revision conflict: expected {expected_revision}, got {before_rev}")

    if is_tabular:
        conn = _load_tabular_into_memory_db(target)
    elif readonly:
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
    else:
        conn = sqlite3.connect(str(target))
        conn.row_factory = sqlite3.Row

    try:
        cur = conn.execute(sql, list(params or []))
        columns = [d[0] for d in cur.description] if cur.description else []
        rows: list[dict[str, Any]] = []
        truncated = False
        if columns:
            fetched = cur.fetchmany(int(max_rows) + 1)
            if len(fetched) > int(max_rows):
                truncated = True
                fetched = fetched[: int(max_rows)]
            rows = [dict(r) for r in fetched]
        if not readonly and not is_tabular:
            conn.commit()
        changes = conn.total_changes
    finally:
        conn.close()

    after_rev = before_rev if (readonly or is_tabular) else _sha256_file(target)
    result: dict[str, Any] = {
        "path": str(target),
        "readonly": bool(readonly),
        "columns": columns,
        "row_count": len(rows),
        "truncated": truncated,
        "changes": changes,
        "revision": after_rev,
        "rows": rows,
    }

    if export_path:
        out = Path(export_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        if export_format == "json":
            out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        elif export_format == "jsonl":
            out.write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                encoding="utf-8",
            )
        elif export_format == "csv":
            with out.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
        result["exported"] = {
            "path": str(out),
            "format": export_format,
            "bytes": out.stat().st_size,
            "sha256": _sha256_file(out),
        }

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-db", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect")
    p_ins.add_argument("path")
    p_ins.add_argument("--sample-rows", type=int, default=5)
    p_ins.add_argument("--max-tables", type=int, default=50)

    p_q = sub.add_parser("query")
    p_q.add_argument("path")
    p_q.add_argument("sql")
    p_q.add_argument("--params", default=None, help="JSON array of query parameters")
    p_q.add_argument("--write", action="store_true", help="Allow write SQL on SQLite database")
    p_q.add_argument("--max-rows", type=int, default=200)
    p_q.add_argument("--export", default=None)
    p_q.add_argument("--export-format", default="json", choices=("json", "jsonl", "csv"))
    p_q.add_argument("--expected-revision", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "inspect":
        res = db_inspect(args.path, sample_rows=args.sample_rows, max_tables=args.max_tables)
    elif args.cmd == "query":
        q_params = json.loads(args.params) if args.params else None
        res = db_query(
            args.path,
            args.sql,
            params=q_params,
            readonly=not args.write,
            max_rows=args.max_rows,
            export_path=args.export,
            export_format=args.export_format,
            expected_revision=args.expected_revision,
        )
    else:
        parser.error(f"Unknown command: {args.cmd}")
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
