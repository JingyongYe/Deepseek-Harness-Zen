#!/usr/bin/env python3
"""Headless VS Code CLI System App (`code`) for AgentOS.

Implements standard Visual Studio Code CLI extension and configuration management
without requiring an Electron GUI window:
  - `code --install-extension <file.vsix | publisher.name[@version]>`
  - `code --uninstall-extension <publisher.name>`
  - `code --list-extensions [--show-versions]`
  - `code --version`
"""
from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any
import urllib.request
import xml.etree.ElementTree as ET
import zipfile


def _extensions_root(override_dir: str | None = None) -> Path:
    if override_dir:
        p = Path(override_dir).expanduser().resolve()
    else:
        home = Path(os.environ.get("HOME", "/home/user")).expanduser()
        p = home / ".vscode" / "extensions"
        if str(home) == "/root" and not (p / "extensions.json").is_file() and Path("/home/user/.vscode/extensions").is_dir():
            p = Path("/home/user/.vscode/extensions")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _load_manifest(ext_root: Path) -> list[dict[str, Any]]:
    mf = ext_root / "extensions.json"
    if mf.is_file():
        try:
            data = json.loads(mf.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def _save_manifest(ext_root: Path, entries: list[dict[str, Any]]) -> None:
    mf = ext_root / "extensions.json"
    mf.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _install_vsix_file(vsix_path: Path, ext_root: Path) -> str:
    raw = vsix_path.read_bytes()
    # Marketplace vspackage responses are sometimes gzip-wrapped VSIX zip archives
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
        tmp_f = tempfile.NamedTemporaryFile(suffix=".vsix", delete=False)
        tmp_f.write(raw)
        tmp_f.close()
        vsix_zip_path = Path(tmp_f.name)
    else:
        vsix_zip_path = vsix_path

    try:
        with zipfile.ZipFile(vsix_zip_path, "r") as zf:
            pkg_member = next(
                (n for n in zf.namelist() if n.lower() == "extension/package.json" or n.endswith("/package.json")),
                None,
            )
            if not pkg_member:
                raise RuntimeError(f"Invalid VSIX archive (missing extension/package.json): {vsix_path}")
            pkg = json.loads(zf.read(pkg_member).decode("utf-8", errors="replace"))
            manifest_pub, manifest_id, manifest_ver = "", "", ""
            if "extension.vsixmanifest" in zf.namelist():
                try:
                    root_xml = ET.fromstring(zf.read("extension.vsixmanifest").decode("utf-8", errors="replace"))
                    for elem in root_xml.iter():
                        if elem.tag.endswith("Identity"):
                            manifest_pub = str(elem.attrib.get("Publisher") or "").strip()
                            manifest_id = str(elem.attrib.get("Id") or "").strip()
                            manifest_ver = str(elem.attrib.get("Version") or "").strip()
                            break
                except Exception:
                    pass
            raw_pub = str(pkg.get("publisher") or "").strip()
            if raw_pub.lower() in {"", "undefined", "null", "none"}:
                raw_pub = manifest_pub if manifest_pub.lower() not in {"", "undefined", "null", "none"} else "undefined_publisher"
            pub = raw_pub
            name = str(pkg.get("name") or manifest_id or vsix_path.stem).strip()
            ver = str(pkg.get("version") or manifest_ver or "0.0.1").strip()
            ext_id = f"{pub}.{name}".lower()
            folder_name = f"{ext_id}-{ver}"
            dest_dir = ext_root / folder_name
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)

            prefix = "extension/" if any(n.startswith("extension/") for n in zf.namelist()) else ""
            for member in zf.infolist():
                mname = member.filename
                if prefix and mname.startswith(prefix):
                    rel = mname[len(prefix):]
                elif not prefix:
                    rel = mname
                else:
                    continue
                if not rel or rel.startswith("/") or ".." in Path(rel).parts:
                    continue
                target = dest_dir / rel
                if member.is_dir() or mname.endswith("/"):
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member, "r") as src_f, target.open("wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)

            # Copy VSIX manifest metadata if present
            if "extension.vsixmanifest" in zf.namelist():
                (dest_dir / ".vsixmanifest").write_bytes(zf.read("extension.vsixmanifest"))

        entries = [
            e for e in _load_manifest(ext_root)
            if str((e.get("identifier") or {}).get("id", "")).lower() != ext_id
        ]
        entries.append(
            {
                "identifier": {"id": ext_id},
                "version": ver,
                "location": {
                    "$mid": 1,
                    "fsPath": str(dest_dir),
                    "path": str(dest_dir),
                    "scheme": "file",
                },
                "relativeLocation": folder_name,
                "metadata": {
                    "installedTimestamp": int(os.path.getmtime(dest_dir) * 1000),
                    "pinned": False,
                    "source": "vsix",
                },
            }
        )
        _save_manifest(ext_root, entries)
        return f"{ext_id}@{ver}"
    finally:
        if vsix_zip_path != vsix_path and vsix_zip_path.exists():
            vsix_zip_path.unlink(missing_ok=True)


def _download_and_install_marketplace(spec: str, ext_root: Path) -> str:
    ver = "latest"
    ext_id = spec
    if "@" in spec:
        ext_id, ver = spec.split("@", 1)
    if "." not in ext_id:
        raise RuntimeError(f"Invalid extension identifier or missing file: {spec}")
    pub, name = ext_id.split(".", 1)
    urls = [
        f"https://marketplace.visualstudio.com/_apis/public/gallery/publishers/{pub}/vsextensions/{name}/{ver}/vspackage",
        f"https://open-vsx.org/api/{pub}/{name}/{ver}/file/{pub}.{name}-{ver}.vsix" if ver != "latest" else f"https://open-vsx.org/api/{pub}/{name}",
    ]
    last_err: Exception | None = None
    with tempfile.TemporaryDirectory(prefix="vscode-dl-") as td:
        dl_path = Path(td) / "ext.vsix"
        for u in urls:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "VSCode/1.96.0"})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                    body = resp.read()
                if "application/json" in ctype and u.startswith("https://open-vsx.org/api/"):
                    meta = json.loads(body.decode("utf-8", errors="replace"))
                    f_url = (meta.get("files") or {}).get("download")
                    if not f_url:
                        continue
                    with urllib.request.urlopen(urllib.request.Request(f_url, headers={"User-Agent": "VSCode/1.96.0"}), timeout=45) as r2:
                        body = r2.read()
                dl_path.write_bytes(body)
                return _install_vsix_file(dl_path, ext_root)
            except Exception as exc:
                last_err = exc
    raise RuntimeError(f"Failed to download extension {spec}: {last_err}")


def _list_extensions(ext_root: Path, show_versions: bool = False) -> list[str]:
    found: dict[str, str] = {}
    for entry in _load_manifest(ext_root):
        eid = str((entry.get("identifier") or {}).get("id") or "").strip().lower()
        if eid.startswith("undefined."):
            eid = "undefined_publisher." + eid[len("undefined."):]
        ver = str(entry.get("version") or "").strip()
        loc = str((entry.get("location") or {}).get("path") or "")
        if eid and (not loc or Path(loc).exists()):
            found[eid] = ver
    for sub in sorted(ext_root.iterdir()):
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        pkg_p = sub / "package.json"
        if pkg_p.is_file():
            try:
                pkg = json.loads(pkg_p.read_text(encoding="utf-8", errors="replace"))
                pub = str(pkg.get("publisher") or "").strip()
                if pub.lower() in {"", "undefined", "null", "none"} and (sub / ".vsixmanifest").is_file():
                    rxml = ET.fromstring((sub / ".vsixmanifest").read_text(encoding="utf-8", errors="replace"))
                    for elem in rxml.iter():
                        if elem.tag.endswith("Identity"):
                            pub = str(elem.attrib.get("Publisher") or "").strip()
                            break
                if pub.lower() in {"", "undefined", "null", "none"}:
                    pub = "undefined_publisher"
                name = str(pkg.get("name") or "").strip()
                ver = str(pkg.get("version") or "").strip()
                if name:
                    found[f"{pub}.{name}".lower()] = ver
            except Exception:
                continue
    out = []
    for eid in sorted(found):
        out.append(f"{eid}@{found[eid]}" if (show_versions and found[eid]) else eid)
    return out


def _uninstall_extension(ext_id: str, ext_root: Path) -> bool:
    target = ext_id.strip().lower().split("@", 1)[0]
    removed = False
    entries = _load_manifest(ext_root)
    kept = []
    for e in entries:
        eid = str((e.get("identifier") or {}).get("id") or "").strip().lower()
        if eid == target:
            loc = (e.get("location") or {}).get("path")
            if loc and Path(loc).exists():
                shutil.rmtree(loc, ignore_errors=True)
            removed = True
        else:
            kept.append(e)
    if removed:
        _save_manifest(ext_root, kept)
    for sub in list(ext_root.iterdir()):
        if sub.is_dir() and (sub.name.lower() == target or sub.name.lower().startswith(target + "-")):
            shutil.rmtree(sub, ignore_errors=True)
            removed = True
    return removed


def _record_open_targets(paths: list[Path], add_folders: list[Path]) -> None:
    home = Path(os.environ.get("HOME", "/home/user")).expanduser()
    if str(home) == "/root" and Path("/home/user").is_dir():
        home = Path("/home/user")
    storage_paths = [
        home / ".config" / "Code" / "User" / "globalStorage" / "storage.json",
        home / ".config" / "Code" / "storage.json",
    ]

    workspace_file: Path | None = None
    folders: list[Path] = []
    files: list[Path] = []
    for p in paths:
        rp = p.expanduser().resolve()
        if rp.suffix == ".code-workspace":
            workspace_file = rp
        elif rp.is_dir():
            folders.append(rp)
        else:
            files.append(rp)

    if add_folders and workspace_file and workspace_file.is_file():
        try:
            ws_data = json.loads(workspace_file.read_text(encoding="utf-8"))
            cur_list = ws_data.get("folders") if isinstance(ws_data.get("folders"), list) else []
            ws_dir = workspace_file.parent.resolve()
            use_rel = any(isinstance(x, dict) and not Path(str(x.get("path", ""))).is_absolute() for x in cur_list) or not cur_list
            existing = {str(x.get("path")) for x in cur_list if isinstance(x, dict)}
            for af in add_folders:
                af_res = af.expanduser().resolve()
                try:
                    rel_s = str(af_res.relative_to(ws_dir)) if use_rel else str(af_res)
                except ValueError:
                    rel_s = str(af_res)
                if rel_s not in existing and str(af_res) not in existing:
                    cur_list.append({"path": rel_s})
                    existing.add(rel_s)
            ws_data["folders"] = cur_list
            workspace_file.write_text(json.dumps(ws_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass

    for sp in storage_paths:
        try:
            sp.parent.mkdir(parents=True, exist_ok=True)
            data: dict[str, Any] = {}
            if sp.is_file():
                loaded = json.loads(sp.read_text(encoding="utf-8", errors="replace"))
                if isinstance(loaded, dict):
                    data = loaded
            bw = data.setdefault("backupWorkspaces", {"workspaces": [], "folders": [], "emptyWindows": []})
            ws_state = data.setdefault("windowsState", {"openedWindows": []})
            if workspace_file:
                w_uri = f"file://{workspace_file}"
                w_list = bw.setdefault("workspaces", [])
                if not any(isinstance(x, dict) and x.get("configURIPath") == w_uri for x in w_list):
                    w_list.append({"id": workspace_file.stem, "configURIPath": w_uri})
                ws_state["lastActiveWindow"] = {
                    "workspaceIdentifier": {"id": workspace_file.stem, "configURIPath": w_uri},
                    "backupPath": str(workspace_file),
                }
            elif folders or add_folders:
                all_f = folders + [af.expanduser().resolve() for af in add_folders]
                f_list = bw.setdefault("folders", [])
                for fp in all_f:
                    f_uri = f"file://{fp}"
                    if not any(isinstance(x, dict) and x.get("folderUri") == f_uri for x in f_list):
                        f_list.append({"folderUri": f_uri})
                ws_state["lastActiveWindow"] = {"folder": f"file://{all_f[-1]}"}
            elif files:
                ws_state["lastActiveWindow"] = {"folder": f"file://{files[-1].parent}"}
            sp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--version" in args or "-v" in args:
        print("1.96.2\nfabdb6a30b49f79a7aba0f2ad9df9b399473380f\nx64")
        return 0
    if "--help" in args or "-h" in args:
        print("Visual Studio Code Headless CLI (AgentOS)\nOptions: --install-extension, --uninstall-extension, --list-extensions, --show-versions, --extensions-dir, --add")
        return 0

    ext_dir_override = None
    if "--extensions-dir" in args:
        idx = args.index("--extensions-dir")
        if idx + 1 < len(args):
            ext_dir_override = args[idx + 1]
    ext_root = _extensions_root(ext_dir_override)
    show_versions = "--show-versions" in args

    if "--list-extensions" in args:
        for line in _list_extensions(ext_root, show_versions=show_versions):
            print(line)
        return 0

    rc = 0
    i = 0
    handled = False
    open_paths: list[Path] = []
    add_folders: list[Path] = []
    while i < len(args):
        tok = args[i]
        if tok == "--install-extension" and i + 1 < len(args):
            handled = True
            spec = args[i + 1]
            p = Path(spec).expanduser()
            try:
                installed = _install_vsix_file(p, ext_root) if p.is_file() else _download_and_install_marketplace(spec, ext_root)
                print(f"Extension '{installed}' was successfully installed.")
            except Exception as exc:
                print(f"Failed Installing Extensions: {spec}: {exc}", file=sys.stderr)
                rc = 1
            i += 2
            continue
        if tok == "--uninstall-extension" and i + 1 < len(args):
            handled = True
            spec = args[i + 1]
            if _uninstall_extension(spec, ext_root):
                print(f"Extension '{spec}' was successfully uninstalled!")
            else:
                print(f"Extension '{spec}' is not installed.", file=sys.stderr)
                rc = 1
            i += 2
            continue
        if tok in {"--extensions-dir", "--user-data-dir", "--locale", "-g", "--goto"} and i + 1 < len(args):
            i += 2
            continue
        if tok in {"-a", "--add"} and i + 1 < len(args):
            add_folders.append(Path(args[i + 1]))
            i += 2
            continue
        if not tok.startswith("-"):
            open_paths.append(Path(tok))
        i += 1

    if open_paths or add_folders:
        _record_open_targets(open_paths, add_folders)

    if handled:
        return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
