"""OS-native S6 headless multimedia & graphics primitives (`media.inspect`, `media.transform`).

Provides structured inspection and deterministic, argv-safe transformations for raster images
(Pillow), vector SVG (rsvg-convert), and audio/video streams (ffprobe / ffmpeg).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any
import xml.etree.ElementTree as ET


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff", ".tif"}
AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus"}
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".m4v", ".mpeg", ".mpg"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str == "0/0":
        return None
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 4) if d else None
        except ValueError:
            return None
    try:
        return round(float(rate_str), 4)
    except ValueError:
        return None


def media_inspect(path: str) -> dict[str, Any]:
    """Return structured metadata (dimensions, codecs, streams, duration, SHA-256) for image/SVG/audio/video."""
    target = Path(path).resolve()
    if not target.is_file():
        raise FileNotFoundError(str(target))
    suffix = target.suffix.lower()
    base: dict[str, Any] = {
        "path": str(target),
        "suffix": suffix,
        "bytes": target.stat().st_size,
        "sha256": _sha256_file(target),
    }

    if suffix in IMAGE_EXTS:
        from PIL import Image

        with Image.open(target) as im:
            info = im.info or {}
            dpi = info.get("dpi")
            dpi_out = [round(float(dpi[0]), 2), round(float(dpi[1]), 2)] if isinstance(dpi, tuple) and len(dpi) >= 2 else None
            exif = im.getexif() if hasattr(im, "getexif") else None
            return {
                **base,
                "media_kind": "image",
                "format": im.format,
                "mode": im.mode,
                "bands": list(im.getbands()),
                "width": im.width,
                "height": im.height,
                "dpi": dpi_out,
                "is_animated": bool(getattr(im, "is_animated", False)),
                "n_frames": int(getattr(im, "n_frames", 1)),
                "exif_tag_count": len(exif) if exif else 0,
            }

    if suffix == ".svg":
        tree = ET.parse(target)
        root = tree.getroot()
        return {
            **base,
            "media_kind": "svg",
            "width": root.attrib.get("width"),
            "height": root.attrib.get("height"),
            "viewBox": root.attrib.get("viewBox"),
            "element_count": sum(1 for _ in root.iter()),
        }

    if suffix in AUDIO_EXTS or suffix in VIDEO_EXTS:
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            raise RuntimeError("ffprobe binary is not installed in this image")
        proc = subprocess.run(
            [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(target)],
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"ffprobe failed: {proc.stderr[-1000:]}")
        raw = json.loads(proc.stdout or "{}")
        fmt = raw.get("format") or {}
        streams_out = []
        has_video = False
        has_audio = False
        for s in raw.get("streams") or []:
            ctype = s.get("codec_type")
            if ctype == "video":
                has_video = True
                streams_out.append({
                    "index": s.get("index"),
                    "codec_type": "video",
                    "codec_name": s.get("codec_name"),
                    "width": s.get("width"),
                    "height": s.get("height"),
                    "pix_fmt": s.get("pix_fmt"),
                    "fps": _parse_fps(s.get("avg_frame_rate") or s.get("r_frame_rate")),
                })
            elif ctype == "audio":
                has_audio = True
                streams_out.append({
                    "index": s.get("index"),
                    "codec_type": "audio",
                    "codec_name": s.get("codec_name"),
                    "sample_rate": int(s["sample_rate"]) if str(s.get("sample_rate", "")).isdigit() else s.get("sample_rate"),
                    "channels": s.get("channels"),
                    "channel_layout": s.get("channel_layout"),
                })
            else:
                streams_out.append({"index": s.get("index"), "codec_type": ctype, "codec_name": s.get("codec_name")})
        dur = fmt.get("duration")
        bit_rate = fmt.get("bit_rate")
        return {
            **base,
            "media_kind": "video" if has_video else "audio" if has_audio else "media",
            "format_name": fmt.get("format_name"),
            "duration_sec": round(float(dur), 4) if dur not in (None, "N/A") else None,
            "bitrate": int(bit_rate) if str(bit_rate or "").isdigit() else None,
            "streams": streams_out,
        }

    raise ValueError(f"Unsupported media format for inspection: {suffix}")


def _save_pil_image(im, output: Path, params: dict[str, Any]) -> None:
    suffix = output.suffix.lower()
    mode = params.get("mode")
    if mode:
        im = im.convert(str(mode))
    elif suffix in {".jpg", ".jpeg"} and im.mode not in {"RGB", "L"}:
        im = im.convert("RGB")
    save_kwargs: dict[str, Any] = {}
    if suffix in {".jpg", ".jpeg", ".webp"} and "quality" in params:
        save_kwargs["quality"] = int(params["quality"])
    im.save(output, **save_kwargs)


def _run_ffmpeg(cmd: list[str], timeout: int = 180) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg binary is not installed in this image")
    proc = subprocess.run([ffmpeg, "-y", "-v", "error", *cmd], text=True, capture_output=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-1000:]}")


def media_transform(
    source: str,
    output_path: str,
    operation: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply a declarative headless image, SVG, audio, or video transformation and inspect the output."""
    opts = dict(params or {})
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    op = str(operation).strip().lower()

    if op == "concat":
        inputs = opts.get("inputs")
        if not isinstance(inputs, list) or len(inputs) < 2:
            raise ValueError("concat requires params.inputs with at least 2 file paths")
        resolved = [Path(p).resolve() for p in inputs]
        for p in resolved:
            if not p.is_file():
                raise FileNotFoundError(str(p))
        with tempfile.TemporaryDirectory(prefix="agentos-concat-") as tmp:
            lst = Path(tmp) / "concat.txt"
            lst.write_text(
                "".join("file '" + str(p).replace("'", "'\\''") + "'\n" for p in resolved),
                encoding="utf-8",
            )
            cmd = ["-f", "concat", "-safe", "0", "-i", str(lst)]
            if opts.get("reencode"):
                if opts.get("video_codec"):
                    cmd += ["-c:v", str(opts["video_codec"])]
                if opts.get("audio_codec"):
                    cmd += ["-c:a", str(opts["audio_codec"])]
            else:
                cmd += ["-c", "copy"]
            cmd.append(str(out))
            _run_ffmpeg(cmd)
        return {"operation": op, "inputs": [str(p) for p in resolved], "output": media_inspect(str(out))}

    src = Path(source).resolve()
    if not src.is_file():
        raise FileNotFoundError(str(src))
    src_ext = src.suffix.lower()

    # SVG conversion / rasterization via rsvg-convert
    if src_ext == ".svg" and op in {"convert", "resize", "rasterize", "svg_rasterize", "render"}:
        rsvg = shutil.which("rsvg-convert")
        if not rsvg:
            raise RuntimeError("rsvg-convert (librsvg2-bin) is not installed in this image")
        cmd = [rsvg]
        scale = opts.get("zoom") or opts.get("scale")
        if scale:
            cmd += ["-z", str(float(scale))]
        if opts.get("width"):
            cmd += ["-w", str(int(opts["width"]))]
        if opts.get("height"):
            cmd += ["-h", str(int(opts["height"]))]
        if opts.get("keep_aspect", True) and (opts.get("width") or opts.get("height")):
            cmd.append("--keep-aspect-ratio")
        cmd += ["-o", str(out), str(src)]
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=60, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"rsvg-convert failed: {proc.stderr[-1000:]}")
        return {"operation": op, "source": str(src), "output": media_inspect(str(out))}

    # Raster image operations via Pillow
    if op in {"resize", "crop", "rotate", "convert", "thumbnail", "watermark_text"} and src_ext in IMAGE_EXTS:
        from PIL import Image, ImageDraw, ImageFont

        resamples = {
            "lanczos": Image.Resampling.LANCZOS,
            "bilinear": Image.Resampling.BILINEAR,
            "bicubic": Image.Resampling.BICUBIC,
            "nearest": Image.Resampling.NEAREST,
        }
        resample = resamples.get(str(opts.get("resample", "lanczos")).lower(), Image.Resampling.LANCZOS)
        with Image.open(src) as im:
            im.load()
            if op == "resize":
                w = opts.get("width")
                h = opts.get("height")
                if w is None and h is None:
                    raise ValueError("resize requires width and/or height")
                if opts.get("keep_aspect", False) or w is None or h is None:
                    orig_w, orig_h = im.size
                    if w is not None and h is None:
                        w = int(w)
                        h = max(1, round(orig_h * (w / orig_w)))
                    elif h is not None and w is None:
                        h = int(h)
                        w = max(1, round(orig_w * (h / orig_h)))
                    else:
                        scale = min(int(w) / orig_w, int(h) / orig_h)
                        w = max(1, round(orig_w * scale))
                        h = max(1, round(orig_h * scale))
                result_im = im.resize((int(w), int(h)), resample=resample)
            elif op == "crop":
                box = (int(opts["left"]), int(opts["top"]), int(opts["right"]), int(opts["bottom"]))
                result_im = im.crop(box)
            elif op == "rotate":
                angle = float(opts.get("angle", 90))
                expand = bool(opts.get("expand", True))
                result_im = im.rotate(angle, expand=expand, resample=Image.Resampling.BICUBIC)
            elif op == "thumbnail":
                max_w = int(opts.get("max_width", 256))
                max_h = int(opts.get("max_height", 256))
                result_im = im.copy()
                result_im.thumbnail((max_w, max_h), resample=resample)
            elif op == "convert":
                result_im = im.copy()
            elif op == "watermark_text":
                text = str(opts.get("text", "")).strip()
                if not text:
                    raise ValueError("watermark_text requires non-empty params.text")
                base_rgba = im.convert("RGBA")
                overlay = Image.new("RGBA", base_rgba.size, (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay)
                font = ImageFont.load_default()
                bbox = draw.textbbox((0, 0), text, font=font)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                pad = 12
                pos = str(opts.get("position", "bottom_right")).lower()
                if pos == "top_left":
                    xy = (pad, pad)
                elif pos == "center":
                    xy = ((base_rgba.width - tw) // 2, (base_rgba.height - th) // 2)
                else:
                    xy = (max(pad, base_rgba.width - tw - pad), max(pad, base_rgba.height - th - pad))
                alpha = max(10, min(255, int(opts.get("opacity", 180))))
                draw.rectangle([xy[0] - 4, xy[1] - 4, xy[0] + tw + 4, xy[1] + th + 4], fill=(0, 0, 0, alpha // 2))
                draw.text(xy, text, fill=(255, 255, 255, alpha), font=font)
                result_im = Image.alpha_composite(base_rgba, overlay)
            else:
                raise ValueError(f"Unsupported image operation: {op}")
            _save_pil_image(result_im, out, opts)
        return {"operation": op, "source": str(src), "output": media_inspect(str(out))}

    # Audio/Video operations via ffmpeg
    if op == "trim":
        cmd: list[str] = []
        if opts.get("start") is not None:
            cmd += ["-ss", str(opts["start"])]
        cmd += ["-i", str(src)]
        if opts.get("duration") is not None:
            cmd += ["-t", str(opts["duration"])]
        elif opts.get("end") is not None:
            cmd += ["-to", str(opts["end"])]
        if opts.get("reencode", True):
            if opts.get("video_codec"):
                cmd += ["-c:v", str(opts["video_codec"])]
            if opts.get("audio_codec"):
                cmd += ["-c:a", str(opts["audio_codec"])]
        else:
            cmd += ["-c", "copy"]
        cmd.append(str(out))
        _run_ffmpeg(cmd)
        return {"operation": op, "source": str(src), "output": media_inspect(str(out))}

    if op == "transcode":
        cmd = ["-i", str(src)]
        if opts.get("scale"):
            cmd += ["-vf", f"scale={opts['scale']}"]
        if opts.get("fps"):
            cmd += ["-r", str(opts["fps"])]
        if opts.get("video_codec"):
            cmd += ["-c:v", str(opts["video_codec"])]
        if opts.get("crf") is not None:
            cmd += ["-crf", str(int(opts["crf"]))]
        if opts.get("audio_codec"):
            cmd += ["-c:a", str(opts["audio_codec"])]
        if opts.get("audio_bitrate"):
            cmd += ["-b:a", str(opts["audio_bitrate"])]
        if opts.get("sample_rate"):
            cmd += ["-ar", str(int(opts["sample_rate"]))]
        if opts.get("channels"):
            cmd += ["-ac", str(int(opts["channels"]))]
        cmd.append(str(out))
        _run_ffmpeg(cmd)
        return {"operation": op, "source": str(src), "output": media_inspect(str(out))}

    if op == "extract_audio":
        cmd = ["-i", str(src), "-vn"]
        if opts.get("audio_codec"):
            cmd += ["-c:a", str(opts["audio_codec"])]
        if opts.get("sample_rate"):
            cmd += ["-ar", str(int(opts["sample_rate"]))]
        if opts.get("channels"):
            cmd += ["-ac", str(int(opts["channels"]))]
        cmd.append(str(out))
        _run_ffmpeg(cmd)
        return {"operation": op, "source": str(src), "output": media_inspect(str(out))}

    if op == "extract_frame":
        ts = str(opts.get("timestamp", "00:00:00"))
        cmd = ["-ss", ts, "-i", str(src), "-frames:v", "1", str(out)]
        _run_ffmpeg(cmd)
        return {"operation": op, "source": str(src), "output": media_inspect(str(out))}

    if op == "mute":
        cmd = ["-i", str(src), "-c:v", "copy", "-an", str(out)]
        _run_ffmpeg(cmd)
        return {"operation": op, "source": str(src), "output": media_inspect(str(out))}

    raise ValueError(f"Unsupported operation {op!r} for source format {src_ext!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentos-media", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect")
    p_ins.add_argument("path")

    p_tr = sub.add_parser("transform")
    p_tr.add_argument("source")
    p_tr.add_argument("--out", required=True)
    p_tr.add_argument("--op", required=True)
    p_tr.add_argument("--params", default="{}", help="JSON object of operation parameters")

    args = parser.parse_args(argv)
    if args.cmd == "inspect":
        res = media_inspect(args.path)
    elif args.cmd == "transform":
        res = media_transform(args.source, args.out, args.op, json.loads(args.params))
    else:
        parser.error(f"Unknown command: {args.cmd}")
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
