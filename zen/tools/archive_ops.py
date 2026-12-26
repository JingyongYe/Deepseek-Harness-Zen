#!/usr/bin/env python3
"""Safe archive inspection, extraction, and packing for AgentOS OSCore (`archive.*`).

Enforces path-traversal and symlink containment checks before extracting any
member from `.zip`, `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, or `.tar.xz`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import zipfile


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _validate_member_path(name: str, destination: Path) -> Path:
    if not name or name.startswith("/") or name.startswith("\\"):
        raise ValueError(f"Unsafe absolute archive member path: {name}")
    parts = Path(name).parts
    if ".." in parts:
        raise ValueError(f"Unsafe parent traversal in archive member path: {name}")
    resolved_dest = destination.resolve()
    target = (resolved_dest / name).resolve()
    if target != resolved_dest and resolved_dest not in target.parents:
        raise ValueError(f"Archive member escapes destination root: {name}")
    return target


def inspect_archive(path: str | Path) -> dict:
    archive_path = Path(path)
    if not archive_path.is_file():
        raise FileNotFoundError(str(archive_path))
    revision = _sha256(archive_path)
    members = []
    if zipfile.is_zipfile(archive_path):
        fmt = "zip"
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                members.append({
                    "name": info.filename,
                    "size": info.file_size,
                    "is_dir": info.is_dir(),
                })
    elif tarfile.is_tarfile(archive_path):
        fmt = "tar"
        with tarfile.open(archive_path, "r:*") as tf:
            for member in tf.getmembers():
                members.append({
                    "name": member.name,
                    "size": member.size,
                    "is_dir": member.isdir(),
                    "is_symlink": member.issym() or member.islnk(),
                })
    else:
        raise ValueError(f"Unsupported archive format: {archive_path}")
    return {
        "path": str(archive_path),
        "format": fmt,
        "revision": revision,
        "total_members": len(members),
        "members": members,
    }


def extract_archive(path: str | Path, destination: str | Path) -> dict:
    archive_path = Path(path)
    dest_dir = Path(destination)
    if not archive_path.is_file():
        raise FileNotFoundError(str(archive_path))
    dest_dir.mkdir(parents=True, exist_ok=True)
    extracted = []

    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                _validate_member_path(info.filename, dest_dir)
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    raise ValueError(f"Refusing symlink in zip archive: {info.filename}")
            for info in zf.infolist():
                zf.extract(info, path=dest_dir)
                if not info.is_dir():
                    extracted.append(info.filename)
    elif tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path, "r:*") as tf:
            members = tf.getmembers()
            for member in members:
                if member.name in {".", "./"}:
                    continue
                target = _validate_member_path(member.name, dest_dir)
                if member.issym() or member.islnk():
                    link_target = (target.parent / member.linkname).resolve()
                    resolved_dest = dest_dir.resolve()
                    if link_target != resolved_dest and resolved_dest not in link_target.parents:
                        raise ValueError(f"Archive link escapes destination: {member.name} -> {member.linkname}")
                if member.ischr() or member.isblk() or member.isfifo():
                    raise ValueError(f"Refusing special device/fifo member in archive: {member.name}")
            for member in members:
                if member.name in {".", "./"}:
                    continue
                tf.extract(member, path=dest_dir, set_attrs=False)
                if member.isfile():
                    extracted.append(member.name)
    else:
        raise ValueError(f"Unsupported archive format: {archive_path}")

    return {
        "archive": str(archive_path),
        "destination": str(dest_dir),
        "extracted_files": len(extracted),
        "files": extracted[:200],
    }


def pack_archive(source: str | Path, destination: str | Path, fmt: str = "auto") -> dict:
    src_path = Path(source)
    dest_path = Path(destination)
    if not src_path.exists():
        raise FileNotFoundError(str(src_path))
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    name = dest_path.name.lower()
    if fmt == "auto":
        if name.endswith(".zip"):
            fmt = "zip"
        elif name.endswith((".tar.gz", ".tgz")):
            fmt = "tar.gz"
        elif name.endswith(".tar"):
            fmt = "tar"
        else:
            raise ValueError(f"Cannot infer archive format from {dest_path}")

    count = 0
    if fmt == "zip":
        with zipfile.ZipFile(dest_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if src_path.is_file():
                zf.write(src_path, arcname=src_path.name)
                count = 1
            else:
                for item in sorted(src_path.rglob("*")):
                    if item.is_file():
                        zf.write(item, arcname=str(item.relative_to(src_path)))
                        count += 1
    elif fmt in {"tar", "tar.gz"}:
        mode = "w:gz" if fmt == "tar.gz" else "w"
        with tarfile.open(dest_path, mode) as tf:
            if src_path.is_file():
                tf.add(src_path, arcname=src_path.name)
                count = 1
            else:
                for item in sorted(src_path.rglob("*")):
                    tf.add(item, arcname=str(item.relative_to(src_path)), recursive=False)
                    if item.is_file():
                        count += 1
    else:
        raise ValueError(f"Unsupported pack format: {fmt}")

    return {
        "source": str(src_path),
        "archive": str(dest_path),
        "format": fmt,
        "packed_files": count,
        "sha256": _sha256(dest_path),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-archive")
    sub = parser.add_subparsers(dest="subcommand", required=True)
    ins = sub.add_parser("inspect")
    ins.add_argument("path")
    ext = sub.add_parser("extract")
    ext.add_argument("path")
    ext.add_argument("destination")
    pck = sub.add_parser("pack")
    pck.add_argument("source")
    pck.add_argument("destination")
    pck.add_argument("--format", default="auto")

    args = parser.parse_args(argv)
    if args.subcommand == "inspect":
        out = inspect_archive(args.path)
    elif args.subcommand == "extract":
        out = extract_archive(args.path, args.destination)
    else:
        out = pack_archive(args.source, args.destination, fmt=args.format)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
