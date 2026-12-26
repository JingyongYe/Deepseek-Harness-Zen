"""OS-native S7 security auditing & cryptographic integrity primitives (`sec.audit`, `sec.hash`).

Audits POSIX file permissions, SUID/SGID bits, symlink escapes, and redacted secret patterns
without ever echoing raw secret values.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any


SENSITIVE_NAME_RE = re.compile(
    r"(^|/)(id_rsa|id_ed25519|id_ecdsa|\.env(\..+)?|.*\.(pem|key|p12|pfx|jks)|.*(secret|token|credential).*)$",
    re.IGNORECASE,
)

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("pem_private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_pat", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("huggingface_token", re.compile(r"\bhf_[A-Za-z0-9]{20,}\b")),
    ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    (
        "hardcoded_secret_assignment",
        re.compile(r"""(?i)\b(api_?key|secret_?key|access_?token|password)\s*[:=]\s*["']([A-Za-z0-9_./+=-]{12,})["']"""),
    ),
]


def _redact(text: str) -> str:
    clean = text.strip()
    if len(clean) <= 6:
        return "***"
    return clean[:4] + "***"


def _scan_text_secrets(file_path: Path, rel_path: str, max_bytes: int = 262144) -> list[dict[str, Any]]:
    try:
        if file_path.stat().st_size > max_bytes:
            return []
        raw = file_path.read_bytes()
    except OSError:
        return []
    if b"\x00" in raw[:4096]:
        return []
    text = raw.decode("utf-8", errors="replace")
    hits: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pat in SECRET_PATTERNS:
            m = pat.search(line)
            if m:
                sample = m.group(2) if kind == "hardcoded_secret_assignment" and m.lastindex and m.lastindex >= 2 else m.group(0)
                hits.append({
                    "path": rel_path,
                    "line": lineno,
                    "rule": kind,
                    "severity": "high",
                    "redacted_match": _redact(sample),
                })
                if len(hits) >= 20:
                    return hits
    return hits


def sec_audit(path: str, max_files: int = 2000, check_secrets: bool = True) -> dict[str, Any]:
    """Audit POSIX permissions, SUID/SGID, escaping/broken symlinks, and redacted credential patterns."""
    root = Path(path).resolve()
    if not root.exists():
        raise FileNotFoundError(str(root))
    if not 1 <= int(max_files) <= 20000:
        raise ValueError("max_files must be in [1, 20000]")

    world_writable: list[dict[str, Any]] = []
    setuid_setgid: list[dict[str, Any]] = []
    sensitive_perms: list[dict[str, Any]] = []
    symlink_issues: list[dict[str, Any]] = []
    secret_hits: list[dict[str, Any]] = []

    scanned = 0
    truncated = False

    def inspect_entry(entry: Path) -> None:
        nonlocal scanned
        scanned += 1
        rel = "." if entry == root else entry.relative_to(root).as_posix()
        st = entry.lstat()
        mode = st.st_mode
        oct_mode = oct(stat.S_IMODE(mode))

        if stat.S_ISLNK(mode):
            try:
                resolved = entry.resolve(strict=True)
                try:
                    resolved.relative_to(root)
                except ValueError:
                    symlink_issues.append({"path": rel, "issue": "escapes_root", "target": os.readlink(entry), "severity": "medium"})
            except OSError:
                symlink_issues.append({"path": rel, "issue": "broken_symlink", "target": os.readlink(entry), "severity": "low"})
            return

        if mode & (stat.S_ISUID | stat.S_ISGID):
            setuid_setgid.append({"path": rel, "mode": oct_mode, "severity": "high"})

        if (mode & stat.S_IWOTH) and not (stat.S_ISDIR(mode) and (mode & stat.S_ISVTX)):
            world_writable.append({"path": rel, "mode": oct_mode, "kind": "dir" if stat.S_ISDIR(mode) else "file", "severity": "medium"})

        if stat.S_ISREG(mode):
            if SENSITIVE_NAME_RE.search(rel) and (mode & 0o077):
                sensitive_perms.append({
                    "path": rel,
                    "mode": oct_mode,
                    "recommendation": "chmod 0600",
                    "severity": "high",
                })
            if check_secrets and len(secret_hits) < 100:
                secret_hits.extend(_scan_text_secrets(entry, rel))

    if root.is_file() or root.is_symlink():
        inspect_entry(root)
    else:
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames.sort()
            filenames.sort()
            cur = Path(dirpath)
            if cur != root:
                if scanned >= max_files:
                    truncated = True
                    break
                inspect_entry(cur)
            for fname in filenames:
                if scanned >= max_files:
                    truncated = True
                    break
                inspect_entry(cur / fname)
            if truncated:
                break

    high = len(setuid_setgid) + len(sensitive_perms) + len(secret_hits)
    medium = len(world_writable) + sum(1 for s in symlink_issues if s["severity"] == "medium")
    low = sum(1 for s in symlink_issues if s["severity"] == "low")
    return {
        "path": str(root),
        "scanned_entries": scanned,
        "truncated": truncated,
        "clean": (high + medium + low) == 0,
        "risk_summary": {"high": high, "medium": medium, "low": low},
        "world_writable": world_writable[:100],
        "setuid_setgid": setuid_setgid[:100],
        "sensitive_private_perms": sensitive_perms[:100],
        "symlink_issues": symlink_issues[:100],
        "secret_pattern_hits": secret_hits[:100],
    }


def _file_digest(path: Path, algorithm: str) -> str:
    h = hashlib.new(algorithm)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sec_hash(path: str, algorithm: str = "sha256", expected: str | None = None) -> dict[str, Any]:
    """Compute and optionally verify a cryptographic digest for a file or canonical directory tree."""
    algo = str(algorithm).lower()
    if algo not in {"sha256", "sha512", "sha1", "md5"}:
        raise ValueError("algorithm must be one of sha256, sha512, sha1, md5")
    target = Path(path).resolve()
    if not target.exists():
        raise FileNotFoundError(str(target))

    if target.is_file():
        digest = _file_digest(target, algo)
        out: dict[str, Any] = {
            "path": str(target),
            "kind": "file",
            "algorithm": algo,
            "bytes": target.stat().st_size,
            "digest": digest,
        }
    else:
        tree_h = hashlib.new(algo)
        file_count = 0
        total_bytes = 0
        for p in sorted(target.rglob("*")):
            if p.is_symlink() or not p.is_file():
                continue
            rel = p.relative_to(target).as_posix()
            fd = _file_digest(p, algo)
            tree_h.update(f"{rel}\0{fd}\n".encode("utf-8"))
            file_count += 1
            total_bytes += p.stat().st_size
        digest = tree_h.hexdigest()
        out = {
            "path": str(target),
            "kind": "directory",
            "algorithm": algo,
            "file_count": file_count,
            "total_bytes": total_bytes,
            "digest": digest,
        }

    if expected is not None:
        out["expected"] = str(expected).lower()
        out["matches"] = digest.lower() == str(expected).lower()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-sec", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_aud = sub.add_parser("audit")
    p_aud.add_argument("path")
    p_aud.add_argument("--max-files", type=int, default=2000)
    p_aud.add_argument("--no-secrets", action="store_true")

    p_h = sub.add_parser("hash")
    p_h.add_argument("path")
    p_h.add_argument("--algorithm", default="sha256", choices=("sha256", "sha512", "sha1", "md5"))
    p_h.add_argument("--expected", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "audit":
        res = sec_audit(args.path, max_files=args.max_files, check_secrets=not args.no_secrets)
    elif args.cmd == "hash":
        res = sec_hash(args.path, algorithm=args.algorithm, expected=args.expected)
    else:
        parser.error(f"Unknown command: {args.cmd}")
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
