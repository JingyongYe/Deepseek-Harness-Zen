"""OS-level environment introspection (`env.snapshot`), unified bounded artifact
inspection (`inspect.path`), and multimodal visual rendering (`render.visual`).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import sqlite3
import subprocess
import tempfile
from typing import Any


PROBE_BINARIES = (
    "python3",
    "bash",
    "libreoffice",
    "chromium",
    "chromedriver",
    "pdftotext",
    "pdftoppm",
    "pdfimages",
    "tar",
    "gzip",
    "unzip",
    "zip",
    "7z",
    "sqlite3",
    "git",
    "gcc",
    "g++",
    "make",
    "pytest",
    "curl",
    "wget",
    "jq",
    "rsync",
    "patch",
    "ffmpeg",
    "ffprobe",
    "convert",
    "rsvg-convert",
    "pandoc",
    "openssl",
    "gpg",
    "tesseract",
    "Xvfb",
    "xclip",
    "xdotool",
    "wmctrl",
    "gsettings",
    "dconf",
    "qpdf",
    "exiftool",
    "gimp",
    "vlc",
    "thunderbird",
    "code",
    "xdg-mime",
)


def _listening_local_ports() -> list[int]:
    ports: set[int] = set()
    for proc_file in ("/proc/net/tcp", "/proc/net/tcp6"):
        p = Path(proc_file)
        if not p.is_file():
            continue
        try:
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines()[1:]:
                parts = line.split()
                if len(parts) < 4 or parts[3] != "0A":
                    continue
                local_addr = parts[1]
                _, port_hex = local_addr.rsplit(":", 1)
                ports.add(int(port_hex, 16))
        except OSError:
            continue
    return sorted(ports)


def _socket_alive(path: str) -> bool:
    if not Path(path).exists():
        return False
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(0.3)
    try:
        sock.connect(path)
        return True
    except OSError:
        return False
    finally:
        sock.close()


_CACHED_MANIFEST: dict[str, Any] | None = None
_CACHED_TOOLS: dict[str, str | None] | None = None


def env_snapshot() -> dict[str, Any]:
    """Return a single bounded JSON snapshot of live AgentOS capabilities, daemons, ports, and storage."""
    global _CACHED_MANIFEST, _CACHED_TOOLS
    if _CACHED_MANIFEST is None:
        manifest_path = Path("/etc/zen-release.json")
        _CACHED_MANIFEST = (
            json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest_path.is_file()
            else {"name": "Deepseek-Harness-Zen", "version": "1.0.0"}
        )
    if _CACHED_TOOLS is None:
        _CACHED_TOOLS = {name: shutil.which(name) for name in PROBE_BINARIES}
    manifest = _CACHED_MANIFEST
    tools = _CACHED_TOOLS
    browser_sock = os.environ.get("ZEN_BROWSER_SOCKET", os.environ.get("AGENTOS_BROWSER_SOCKET", "/run/agentos/browser.sock"))
    user_sock = os.environ.get("ZEN_USER_ASK_SOCKET", os.environ.get("AGENTOS_USER_ASK_SOCKET", "/run/agentos/user_ask.sock"))

    from .tx_ops import tx_list

    tx_info = tx_list()
    disk = shutil.disk_usage("/workspace" if Path("/workspace").exists() else "/")
    return {
        "zen_runtime": manifest,
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "uid": os.getuid(),
        "cwd": os.getcwd(),
        "available_binaries": {k: v for k, v in tools.items() if v},
        "missing_optional_binaries": sorted(k for k, v in tools.items() if not v),
        "daemons": {
            "browserd": {"socket": browser_sock, "alive": _socket_alive(browser_sock)},
            "user_ask": {"socket": user_sock, "attached": _socket_alive(user_sock)},
        },
        "listening_tcp_ports": _listening_local_ports(),
        "tx_checkpoints": tx_info["count"],
        "disk_free_mb": round(disk.free / (1024 * 1024), 1),
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_path(path: str, max_entries: int = 50, max_chars: int = 2000) -> dict[str, Any]:
    """Unified bounded structural inspector for directories, documents, databases, images, archives, and text."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(str(target))

    if target.is_dir():
        items = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name))
        entries = []
        for item in items[:max_entries]:
            kind = "symlink" if item.is_symlink() else "directory" if item.is_dir() else "file"
            entries.append({"name": item.name, "kind": kind, "bytes": item.lstat().st_size})
        return {
            "path": str(target),
            "kind": "directory",
            "total_entries": len(items),
            "truncated": len(items) > max_entries,
            "entries": entries,
        }

    suffix = target.suffix.lower()
    size = target.stat().st_size
    rev = _sha256_file(target)
    base: dict[str, Any] = {"path": str(target), "kind": "file", "suffix": suffix, "bytes": size, "sha256": rev}

    if suffix in {".docx", ".xlsx", ".pptx"}:
        from .capabilities.office.agent_interface import observe as office_observe

        obs = office_observe(str(target), limit=20)
        return {**base, "artifact_type": "office", "summary": obs}

    if suffix == ".pdf":
        from .capabilities.pdf import observe_pdf

        obs = observe_pdf(str(target), limit=5, max_chars=min(max_chars, 1200))
        return {**base, "artifact_type": "pdf", "summary": obs}

    if suffix == ".ics":
        from .capabilities.pim import observe_calendar

        obs = observe_calendar(str(target))
        return {**base, "artifact_type": "calendar_ics", "summary": obs}

    if suffix in {".eml", ".mbox"}:
        from .capabilities.pim import observe_mail

        obs = observe_mail(str(target), limit=10)
        return {**base, "artifact_type": "mail", "summary": obs}

    if suffix in {".zip", ".tar", ".gz", ".tgz"} or target.name.endswith(".tar.gz"):
        from .archive_ops import inspect_archive

        return {**base, "artifact_type": "archive", "summary": inspect_archive(str(target))}

    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff", ".tif"}:
        from PIL import Image

        with Image.open(target) as im:
            return {
                **base,
                "artifact_type": "image",
                "width": im.width,
                "height": im.height,
                "format": im.format,
                "mode": im.mode,
            }

    if suffix in {".svg", ".mp4", ".mkv", ".mov", ".avi", ".webm", ".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"}:
        from .media_ops import media_inspect

        return {**base, "artifact_type": "media", "summary": media_inspect(str(target))}

    if suffix in {".sqlite", ".sqlite3", ".db"}:
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
        try:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
            counts = {}
            for tbl in tables[:25]:
                try:
                    counts[tbl] = conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
                except sqlite3.Error:
                    counts[tbl] = None
            return {**base, "artifact_type": "sqlite", "tables": tables[:50], "row_counts": counts}
        finally:
            conn.close()

    if suffix == ".json":
        parsed = json.loads(target.read_text(encoding="utf-8", errors="replace"))
        if isinstance(parsed, dict):
            summary = {"json_type": "object", "keys": list(parsed.keys())[:50], "key_count": len(parsed)}
        elif isinstance(parsed, list):
            summary = {"json_type": "array", "length": len(parsed), "sample_type": type(parsed[0]).__name__ if parsed else None}
        else:
            summary = {"json_type": type(parsed).__name__}
        return {**base, "artifact_type": "json", "summary": summary}

    if suffix in {".csv", ".tsv"}:
        delim = "\t" if suffix == ".tsv" else ","
        with target.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.reader(f, delimiter=delim)
            rows = []
            total_rows = 0
            for row in reader:
                total_rows += 1
                if len(rows) < 6:
                    rows.append(row)
        return {
            **base,
            "artifact_type": "tabular",
            "total_rows": total_rows,
            "columns": rows[0] if rows else [],
            "sample_rows": rows[1:6],
        }

    raw = target.read_bytes()
    if b"\x00" in raw[:4096]:
        return {**base, "artifact_type": "binary"}
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    return {
        **base,
        "artifact_type": "text",
        "line_count": len(lines),
        "preview": text[:max_chars],
        "truncated": len(text) > max_chars,
    }


def _collect_png_metadata(png_paths: list[Path]) -> list[dict[str, Any]]:
    from PIL import Image

    out = []
    for idx, png in enumerate(png_paths, 1):
        with Image.open(png) as im:
            out.append({
                "page": idx,
                "path": str(png),
                "width": im.width,
                "height": im.height,
                "sha256": _sha256_file(png),
            })
    return out


def _overlay_coordinate_grid(png_paths: list[Path]) -> None:
    """Draw a subtle 10% + pixel coordinate ruler grid onto rendered PNG previews (never touching source files)."""
    from PIL import Image, ImageDraw

    for p in png_paths:
        with Image.open(p) as im:
            rgba = im.convert("RGBA")
            overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            w, h = rgba.size
            for step in range(1, 10):
                x = int(round(w * step / 10.0))
                y = int(round(h * step / 10.0))
                draw.line([(x, 0), (x, h)], fill=(220, 40, 40, 85), width=1)
                draw.line([(0, y), (w, y)], fill=(220, 40, 40, 85), width=1)
                draw.text((x + 3, 4), f"{step*10}%({x}px)", fill=(200, 0, 0, 210))
                draw.text((4, y + 2), f"{step*10}%({y}px)", fill=(200, 0, 0, 210))
            merged = Image.alpha_composite(rgba, overlay).convert("RGB")
            merged.save(p, format="PNG")


def render_visual(
    source: str,
    output_dir: str,
    first_page: int | None = None,
    last_page: int | None = None,
    dpi: int = 150,
    grid: bool = False,
) -> dict[str, Any]:
    """Render web://active, display://active, a document (DOCX/XLSX/PPTX/PDF), URL/HTML, or image to PNG pages."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not 50 <= int(dpi) <= 300:
        raise ValueError("dpi must be between 50 and 300")

    def _finish(meta: dict[str, Any], pngs: list[Path]) -> dict[str, Any]:
        if grid and pngs:
            _overlay_coordinate_grid(pngs)
        meta["pages"] = _collect_png_metadata(pngs)
        meta["grid"] = bool(grid)
        return meta

    if source in {"web://active", "web://current"}:
        from . import browserd

        target_png = out_dir / "page-001.png"
        browserd.client_call("capture", {"path": str(target_png)})
        return _finish({"source": source, "renderer": "zen_browserd", "output_dir": str(out_dir)}, [target_png])

    if source in {"display://active", "display://:99"}:
        target_png = out_dir / "display-001.png"
        disp = os.environ.get("DISPLAY", ":99")
        imp_bin = shutil.which("import")
        if imp_bin:
            proc = subprocess.run(
                [imp_bin, "-display", disp, "-window", "root", str(target_png)],
                text=True, capture_output=True, timeout=30, check=False,
            )
            if proc.returncode == 0 and target_png.is_file():
                return _finish({"source": source, "renderer": "x11_import", "output_dir": str(out_dir)}, [target_png])
        raise RuntimeError(f"Unable to capture X11 display {disp}")

    if source.startswith(("http://", "https://", "file://")) or Path(source).suffix.lower() in {".html", ".htm"}:
        from . import browserd

        url = source if source.startswith(("http://", "https://", "file://")) else Path(source).resolve().as_uri()
        browserd.client_call("open", {"url": url})
        target_png = out_dir / "page-001.png"
        browserd.client_call("capture", {"path": str(target_png)})
        return _finish({"source": source, "renderer": "zen_browserd", "output_dir": str(out_dir)}, [target_png])

    src_path = Path(source).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(str(src_path))
    suffix = src_path.suffix.lower()

    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff", ".tif"}:
        from PIL import Image

        target_png = out_dir / f"{src_path.stem}.png"
        with Image.open(src_path) as im:
            im.save(target_png, format="PNG")
        return _finish({"source": str(src_path), "renderer": "pillow", "output_dir": str(out_dir)}, [target_png])

    if suffix in {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".rtf", ".doc", ".xls", ".ppt"}:
        with tempfile.TemporaryDirectory(prefix="zen-render-") as tmp:
            tmp_dir = Path(tmp)
            lo_profile = tmp_dir / "lo-profile"
            proc = subprocess.run(
                [
                    "libreoffice",
                    "--headless",
                    f"-env:UserInstallation={lo_profile.as_uri()}",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    str(tmp_dir),
                    str(src_path),
                ],
                text=True,
                capture_output=True,
                timeout=120,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"LibreOffice conversion failed: {proc.stderr[-1000:]}")
            pdfs = sorted(tmp_dir.glob("*.pdf"))
            if not pdfs:
                raise RuntimeError("LibreOffice produced no PDF output")
            return render_visual(str(pdfs[0]), str(out_dir), first_page=first_page, last_page=last_page, dpi=dpi, grid=grid)

    if suffix == ".pdf":
        prefix = out_dir / "page"
        cmd = ["pdftoppm", "-png", "-r", str(int(dpi))]
        if first_page is not None:
            cmd.extend(["-f", str(int(first_page))])
        if last_page is not None:
            cmd.extend(["-l", str(int(last_page))])
        cmd.extend([str(src_path), str(prefix)])
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=120, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"pdftoppm failed: {proc.stderr[-1000:]}")
        pngs = sorted(out_dir.glob("page-*.png"))
        return _finish(
            {
                "source": str(src_path),
                "renderer": "pdftoppm",
                "output_dir": str(out_dir),
                "dpi": int(dpi),
            },
            pngs,
        )

    if suffix == ".svg":
        rsvg = shutil.which("rsvg-convert")
        if not rsvg:
            raise RuntimeError("rsvg-convert binary is not installed in this image")
        target_png = out_dir / f"{src_path.stem}.png"
        proc = subprocess.run([rsvg, "-d", str(int(dpi)), "-p", str(int(dpi)), "-o", str(target_png), str(src_path)],
                              text=True, capture_output=True, timeout=60, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"rsvg-convert failed: {proc.stderr[-1000:]}")
        return _finish(
            {
                "source": str(src_path),
                "renderer": "rsvg-convert",
                "output_dir": str(out_dir),
                "dpi": int(dpi),
            },
            [target_png],
        )

    raise ValueError(f"Unsupported visual render format: {suffix}")


def doc_convert(
    source: str,
    output_path: str,
    from_format: str | None = None,
    to_format: str | None = None,
) -> dict[str, Any]:
    """Convert documents across formats using Pandoc or LibreOffice headless."""
    src_path = Path(source).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(str(src_path))
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    src_ext = src_path.suffix.lower()
    dst_ext = out_path.suffix.lower()

    lo_sources = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".rtf", ".doc", ".xls", ".ppt"}
    lo_targets = {".pdf", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".html", ".csv", ".txt"}

    # Prefer LibreOffice for native Office -> PDF/Office conversions; Pandoc for Markdown/RST/HTML/LaTeX
    use_lo = (dst_ext == ".pdf" and src_ext in lo_sources) or (
        src_ext in {".xlsx", ".pptx", ".ods", ".odp", ".xls", ".ppt"} and dst_ext in lo_targets
    )
    if use_lo:
        with tempfile.TemporaryDirectory(prefix="agentos-convert-") as tmp:
            tmp_dir = Path(tmp)
            lo_profile = tmp_dir / "lo-profile"
            target_fmt = (to_format or dst_ext.lstrip(".")).lower()
            proc = subprocess.run(
                [
                    "libreoffice",
                    "--headless",
                    f"-env:UserInstallation={lo_profile.as_uri()}",
                    "--convert-to",
                    target_fmt,
                    "--outdir",
                    str(tmp_dir),
                    str(src_path),
                ],
                text=True,
                capture_output=True,
                timeout=120,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"LibreOffice conversion failed: {proc.stderr[-1000:]}")
            produced = sorted(p for p in tmp_dir.iterdir() if p.is_file() and p.suffix.lower() == f".{target_fmt}")
            if not produced:
                raise RuntimeError(f"LibreOffice produced no .{target_fmt} output")
            shutil.copyfile(produced[0], out_path)
            converter = "libreoffice"
    else:
        pandoc = shutil.which("pandoc")
        if not pandoc:
            raise RuntimeError("pandoc binary is not installed in this image")
        cmd = [pandoc, str(src_path), "-o", str(out_path)]
        if from_format:
            cmd += ["-f", str(from_format)]
        if to_format:
            cmd += ["-t", str(to_format)]
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=120, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"pandoc failed: {proc.stderr[-1000:]}")
        converter = "pandoc"

    return {
        "source": str(src_path),
        "output_path": str(out_path),
        "converter": converter,
        "bytes": out_path.stat().st_size,
        "sha256": _sha256_file(out_path),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-inspect", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("env")

    p_insp = sub.add_parser("inspect")
    p_insp.add_argument("path")
    p_insp.add_argument("--max-entries", type=int, default=50)
    p_insp.add_argument("--max-chars", type=int, default=2000)

    p_ren = sub.add_parser("render")
    p_ren.add_argument("source")
    p_ren.add_argument("--out", required=True)
    p_ren.add_argument("--first-page", type=int, default=None)
    p_ren.add_argument("--last-page", type=int, default=None)
    p_ren.add_argument("--dpi", type=int, default=150)

    p_conv = sub.add_parser("convert")
    p_conv.add_argument("source")
    p_conv.add_argument("--out", required=True)
    p_conv.add_argument("--from-format", default=None)
    p_conv.add_argument("--to-format", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "env":
        res = env_snapshot()
    elif args.cmd == "inspect":
        res = inspect_path(args.path, max_entries=args.max_entries, max_chars=args.max_chars)
    elif args.cmd == "render":
        res = render_visual(
            args.source,
            args.out,
            first_page=args.first_page,
            last_page=args.last_page,
            dpi=args.dpi,
        )
    elif args.cmd == "convert":
        res = doc_convert(args.source, args.out, from_format=args.from_format, to_format=args.to_format)
    else:
        parser.error(f"Unknown command: {args.cmd}")
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
