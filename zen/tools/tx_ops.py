"""Workspace State Engine: Incremental Inode-Indexed Checkpoints, Diff, Rollback & Branching.

Provides out-of-band content-addressed workspace snapshots (`/var/lib/agentos/tx/`) with a
persistent `(st_dev, st_ino, st_mtime_ns, st_size) -> sha256` inode digest index so repeated
snapshots skip re-reading unchanged file bytes, and rollbacks perform selective delta restore
on modified/added/deleted entries only without polluting `/workspace`.
"""
from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import threading
from typing import Any
import uuid

DEFAULT_TX_STORE = "/var/lib/agentos/tx"
_CACHE_LOCK = threading.RLock()
_LOADED_STORES: set[str] = set()
_INODE_HASH_CACHE: dict[str, dict[str, str]] = {}


def _resolve_store(store: str | Path | None = None) -> Path:
    if store is not None:
        base = Path(store).resolve()
    elif os.environ.get("AGENTOS_TX_STORE"):
        base = Path(os.environ["AGENTOS_TX_STORE"]).resolve()
    else:
        cand = Path(DEFAULT_TX_STORE)
        try:
            cand.mkdir(parents=True, exist_ok=True)
            base = cand.resolve()
        except OSError:
            base = (Path.home() / ".local/state/agentos/tx").resolve()
    (base / "blobs").mkdir(parents=True, exist_ok=True)
    (base / "checkpoints").mkdir(parents=True, exist_ok=True)
    return base


def _load_inode_cache(store: Path) -> dict[str, str]:
    skey = str(store)
    with _CACHE_LOCK:
        if skey not in _LOADED_STORES:
            idx_file = store / "inode_index.json"
            data: dict[str, str] = {}
            if idx_file.is_file():
                try:
                    loaded = json.loads(idx_file.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        data = {str(k): str(v) for k, v in loaded.items()}
                except (OSError, ValueError):
                    data = {}
            _INODE_HASH_CACHE[skey] = data
            _LOADED_STORES.add(skey)
        return _INODE_HASH_CACHE[skey]


def _flush_inode_cache(store: Path) -> None:
    skey = str(store)
    with _CACHE_LOCK:
        cache = _INODE_HASH_CACHE.get(skey)
        if cache is None:
            return
        if len(cache) > 8192:
            keys = list(cache.keys())[-6000:]
            cache = {k: cache[k] for k in keys}
            _INODE_HASH_CACHE[skey] = cache
        payload = json.dumps(cache, separators=(",", ":"))
    try:
        idx_file = store / "inode_index.json"
        tmp = store / f".inode_idx.{uuid.uuid4().hex[:8]}.tmp"
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, idx_file)
    except OSError:
        pass


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _blob_path(store: Path, digest: str) -> Path:
    return store / "blobs" / digest[:2] / digest


def _resolve_file_digest_and_blob(
    fpath: Path,
    st: os.stat_result,
    store: Path | None,
    *,
    capture_blobs: bool,
) -> tuple[str, int, bool]:
    """Return `(sha256, size_bytes, cache_updated)` using O(1) `(dev, ino, mtime_ns, size)` index."""
    size = int(st.st_size)
    ikey = f"{st.st_dev}:{st.st_ino}:{st.st_mtime_ns}:{size}"

    if store is not None:
        cache = _load_inode_cache(store)
        with _CACHE_LOCK:
            cached_sha = cache.get(ikey)
        if cached_sha:
            if not capture_blobs or _blob_path(store, cached_sha).is_file():
                return cached_sha, size, False

    digest = _sha256_file(fpath)
    if store is not None:
        if capture_blobs:
            dst = _blob_path(store, digest)
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                tmp = dst.with_suffix(".tmp." + uuid.uuid4().hex[:8])
                shutil.copyfile(fpath, tmp)
                os.chmod(tmp, 0o444)
                os.replace(tmp, dst)
        with _CACHE_LOCK:
            _load_inode_cache(store)[ikey] = digest
        return digest, size, True
    return digest, size, False


def _scan_tree(root: Path, store: Path | None = None, *, capture_blobs: bool = False) -> tuple[dict[str, dict[str, Any]], list[str], str]:
    root = root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Workspace path is not a directory: {root}")
    store_resolved = store.resolve() if store is not None else None
    entries: dict[str, dict[str, Any]] = {}
    empty_dirs: list[str] = []
    cache_dirty = False

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        cur = Path(dirpath)
        pruned = []
        for d in sorted(dirnames):
            cand = cur / d
            if store_resolved is not None and (cand.resolve() == store_resolved or store_resolved in cand.resolve().parents):
                continue
            if cand.is_symlink():
                rel = cand.relative_to(root).as_posix()
                entries[rel] = {"kind": "symlink", "target": os.readlink(cand)}
                continue
            pruned.append(d)
        dirnames[:] = pruned

        if not dirnames and not filenames and cur != root:
            empty_dirs.append(cur.relative_to(root).as_posix())

        for fname in sorted(filenames):
            fpath = cur / fname
            rel = fpath.relative_to(root).as_posix()
            st = os.lstat(fpath)
            if stat.S_ISLNK(st.st_mode):
                entries[rel] = {"kind": "symlink", "target": os.readlink(fpath)}
            elif stat.S_ISREG(st.st_mode):
                digest, size, updated = _resolve_file_digest_and_blob(
                    fpath, st, store_resolved, capture_blobs=capture_blobs
                )
                cache_dirty = cache_dirty or updated
                entries[rel] = {
                    "kind": "file",
                    "sha256": digest,
                    "size": size,
                    "mode": stat.S_IMODE(st.st_mode),
                }

    if cache_dirty and store_resolved is not None:
        _flush_inode_cache(store_resolved)

    empty_dirs.sort()
    root_digest = hashlib.sha256(
        json.dumps({"entries": entries, "empty_dirs": empty_dirs}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return entries, empty_dirs, root_digest


def _load_manifest(store: Path, checkpoint_id: str) -> dict[str, Any]:
    path = store / "checkpoints" / f"{checkpoint_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"Unknown checkpoint: {checkpoint_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def tx_checkpoint(
    path: str,
    label: str = "",
    checkpoint_id: str | None = None,
    store: str | Path | None = None,
) -> dict[str, Any]:
    store_dir = _resolve_store(store)
    root = Path(path).resolve()
    cid = checkpoint_id or f"chk-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"
    if "/" in cid or ".." in cid:
        raise ValueError(f"Invalid checkpoint_id: {cid}")
    entries, empty_dirs, root_sha = _scan_tree(root, store_dir, capture_blobs=True)
    total_bytes = sum(int(e.get("size", 0)) for e in entries.values() if e.get("kind") == "file")
    manifest = {
        "schema_version": 1,
        "checkpoint_id": cid,
        "label": str(label),
        "created_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "root_path": str(root),
        "file_count": len(entries),
        "empty_dir_count": len(empty_dirs),
        "total_bytes": total_bytes,
        "root_sha256": root_sha,
        "entries": entries,
        "empty_dirs": empty_dirs,
    }
    out = store_dir / "checkpoints" / f"{cid}.json"
    tmp = out.with_suffix(".tmp." + uuid.uuid4().hex[:8])
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, out)
    return {
        "checkpoint_id": cid,
        "label": manifest["label"],
        "created_at_utc": manifest["created_at_utc"],
        "root_path": manifest["root_path"],
        "file_count": manifest["file_count"],
        "total_bytes": total_bytes,
        "root_sha256": root_sha,
    }


def tx_list(path: str | None = None, store: str | Path | None = None) -> dict[str, Any]:
    store_dir = _resolve_store(store)
    filter_root = str(Path(path).resolve()) if path else None
    rows = []
    for p in sorted((store_dir / "checkpoints").glob("*.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        if filter_root and m.get("root_path") != filter_root:
            continue
        rows.append({
            "checkpoint_id": m["checkpoint_id"],
            "label": m.get("label", ""),
            "created_at_utc": m["created_at_utc"],
            "root_path": m["root_path"],
            "file_count": m["file_count"],
            "total_bytes": m["total_bytes"],
            "root_sha256": m["root_sha256"],
        })
    rows.sort(key=lambda r: r["created_at_utc"])
    return {"store": str(store_dir), "count": len(rows), "checkpoints": rows}


def tx_diff(
    checkpoint_id: str,
    path: str | None = None,
    against_checkpoint_id: str | None = None,
    store: str | Path | None = None,
) -> dict[str, Any]:
    store_dir = _resolve_store(store)
    base = _load_manifest(store_dir, checkpoint_id)
    base_entries: dict[str, dict[str, Any]] = base["entries"]

    if against_checkpoint_id:
        target_manifest = _load_manifest(store_dir, against_checkpoint_id)
        curr_entries = target_manifest["entries"]
        curr_sha = target_manifest["root_sha256"]
        target_desc = f"checkpoint:{against_checkpoint_id}"
    else:
        target_root = Path(path or base["root_path"]).resolve()
        curr_entries, _, curr_sha = _scan_tree(target_root, store_dir, capture_blobs=False)
        target_desc = str(target_root)

    added, modified, deleted = [], [], []
    unchanged = 0
    all_keys = sorted(set(base_entries.keys()) | set(curr_entries.keys()))
    for key in all_keys:
        b = base_entries.get(key)
        c = curr_entries.get(key)
        if b is None and c is not None:
            added.append({"path": key, "kind": c["kind"], "size": c.get("size")})
        elif c is None and b is not None:
            deleted.append({"path": key, "kind": b["kind"], "size": b.get("size")})
        elif b != c:
            modified.append({
                "path": key,
                "from_kind": b["kind"],
                "to_kind": c["kind"],
                "from_size": b.get("size"),
                "to_size": c.get("size"),
                "from_sha256": b.get("sha256"),
                "to_sha256": c.get("sha256"),
            })
        else:
            unchanged += 1

    return {
        "from_checkpoint": checkpoint_id,
        "target": target_desc,
        "from_root_sha256": base["root_sha256"],
        "target_root_sha256": curr_sha,
        "is_clean": not (added or modified or deleted),
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "unchanged_count": unchanged,
    }


_FICLONE = 0x40049409


def _try_reflink_copy(src: Path, dst: Path) -> bool:
    """Attempt Linux kernel Copy-on-Write reflink clone (FICLONE); safe no-op fallback if unsupported."""
    try:
        with src.open("rb") as src_f, dst.open("wb") as dst_f:
            fcntl.ioctl(dst_f.fileno(), _FICLONE, src_f.fileno())
        return True
    except OSError:
        if dst.exists():
            try:
                dst.unlink()
            except OSError:
                pass
        return False


def _materialize_entry(store: Path, dst: Path, meta: dict[str, Any], *, copy_on_write: bool = False) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    if meta["kind"] == "symlink":
        os.symlink(meta["target"], dst)
        return
    blob = _blob_path(store, meta["sha256"])
    if not blob.is_file():
        raise FileNotFoundError(f"Missing blob {meta['sha256']} for {dst}")
    if not (copy_on_write and _try_reflink_copy(blob, dst)):
        shutil.copyfile(blob, dst)
    os.chmod(dst, int(meta.get("mode", 0o644)))
    try:
        st_new = os.lstat(dst)
        ikey = f"{st_new.st_dev}:{st_new.st_ino}:{st_new.st_mtime_ns}:{st_new.st_size}"
        with _CACHE_LOCK:
            _load_inode_cache(store)[ikey] = meta["sha256"]
    except OSError:
        pass


def tx_rollback(
    checkpoint_id: str,
    path: str | None = None,
    store: str | Path | None = None,
) -> dict[str, Any]:
    store_dir = _resolve_store(store)
    manifest = _load_manifest(store_dir, checkpoint_id)
    target_root = Path(path or manifest["root_path"]).resolve()
    target_root.mkdir(parents=True, exist_ok=True)

    current_entries, _, _ = _scan_tree(target_root, store_dir, capture_blobs=False)
    expected_entries: dict[str, dict[str, Any]] = manifest["entries"]

    removed = 0
    for rel in sorted(set(current_entries.keys()) - set(expected_entries.keys()), reverse=True):
        p = target_root / rel
        if p.exists() or p.is_symlink():
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p)
            else:
                p.unlink()
            removed += 1

    restored = 0
    for rel, meta in expected_entries.items():
        if current_entries.get(rel) != meta:
            _materialize_entry(store_dir, target_root / rel, meta, copy_on_write=False)
            restored += 1

    if restored > 0:
        _flush_inode_cache(store_dir)

    expected_dirs = set(manifest.get("empty_dirs", []))
    for rel in expected_entries:
        for parent in Path(rel).parents:
            if parent != Path("."):
                expected_dirs.add(parent.as_posix())
    for d in sorted(expected_dirs):
        (target_root / d).mkdir(parents=True, exist_ok=True)

    for dirpath, dirnames, filenames in os.walk(target_root, topdown=False, followlinks=False):
        cur = Path(dirpath)
        if cur == target_root:
            continue
        if store_dir == cur.resolve() or store_dir in cur.resolve().parents:
            continue
        rel = cur.relative_to(target_root).as_posix()
        if rel not in expected_dirs and not any(cur.iterdir()):
            cur.rmdir()

    _, _, verified_sha = _scan_tree(target_root, store_dir, capture_blobs=False)
    return {
        "checkpoint_id": checkpoint_id,
        "root_path": str(target_root),
        "restored_files": restored,
        "removed_files": removed,
        "root_sha256": verified_sha,
        "verified": verified_sha == manifest["root_sha256"],
    }


def tx_fork(
    checkpoint_id: str,
    destination: str,
    copy_on_write: bool = False,
    store: str | Path | None = None,
) -> dict[str, Any]:
    """Materialize a checkpoint into a fresh isolated workspace branch."""
    store_dir = _resolve_store(store)
    manifest = _load_manifest(store_dir, checkpoint_id)
    dst_root = Path(destination).resolve()
    if dst_root.exists():
        raise FileExistsError(f"Fork destination already exists: {dst_root}")
    dst_root.mkdir(parents=True, exist_ok=False)

    for rel, meta in manifest["entries"].items():
        _materialize_entry(store_dir, dst_root / rel, meta, copy_on_write=bool(copy_on_write))
    _flush_inode_cache(store_dir)
    for d in manifest.get("empty_dirs", []):
        (dst_root / d).mkdir(parents=True, exist_ok=True)

    _, _, verified_sha = _scan_tree(dst_root, store_dir, capture_blobs=False)
    return {
        "checkpoint_id": checkpoint_id,
        "destination": str(dst_root),
        "file_count": len(manifest["entries"]),
        "root_sha256": verified_sha,
        "verified": verified_sha == manifest["root_sha256"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-tx", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_chk = sub.add_parser("checkpoint")
    p_chk.add_argument("path")
    p_chk.add_argument("--label", default="")
    p_chk.add_argument("--id", dest="checkpoint_id", default=None)

    p_list = sub.add_parser("list")
    p_list.add_argument("--path", default=None)

    p_diff = sub.add_parser("diff")
    p_diff.add_argument("checkpoint_id")
    p_diff.add_argument("--path", default=None)
    p_diff.add_argument("--against", default=None)

    p_rb = sub.add_parser("rollback")
    p_rb.add_argument("checkpoint_id")
    p_rb.add_argument("--path", default=None)

    p_fork = sub.add_parser("fork")
    p_fork.add_argument("checkpoint_id")
    p_fork.add_argument("destination")
    p_fork.add_argument("--cow", action="store_true")

    args = parser.parse_args(argv)
    if args.cmd == "checkpoint":
        res = tx_checkpoint(args.path, label=args.label, checkpoint_id=args.checkpoint_id)
    elif args.cmd == "list":
        res = tx_list(path=args.path)
    elif args.cmd == "diff":
        res = tx_diff(args.checkpoint_id, path=args.path, against_checkpoint_id=args.against)
    elif args.cmd == "rollback":
        res = tx_rollback(args.checkpoint_id, path=args.path)
    elif args.cmd == "fork":
        res = tx_fork(args.checkpoint_id, args.destination, copy_on_write=args.cow)
    else:
        parser.error(f"Unknown subcommand: {args.cmd}")
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
