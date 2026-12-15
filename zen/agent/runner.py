#!/usr/bin/env python3
"""High-Horizon Multimodal Agent Runner (`Deepseek-Harness-Zen`).

Operates an OpenAI-compatible multimodal reasoning model (`hy4`, `qwen4-max`, or local
vLLM/SGLang Qwen endpoints) inside a headless container environment with bundled tools:
  - `bash`        : Non-interactive shell execution (`HOME=/home/user`, `DISPLAY=:99`)
  - `zen_ctl`     : Unified headless browser (`web://active`), Office/PDF/PIM/SQLite/config, and snapshot controller
  - `view_image`  : High-DPI visual inspection (`web://active`, `display://active`, `.pptx`/`.docx`/`.xlsx`/`.pdf`/`.svg`/images) with optional coordinate grid (`grid=True`)
  - `update_plan` : Compaction-proof task checklist
  - `pin_fact`    : Compaction-proof key/value constraint & entity ledger
  - `ask_user`    : Interactive clarification channel when attached
"""
from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import random
import re
import shlex
import subprocess
import time
from typing import Any
import urllib.error
import urllib.request

from .recon import run_phase0_recon, run_pre_exit_watcher


ZEN_SYSTEM_PROMPT = """You are **Deepseek-Harness-Zen**, an autonomous multimodal computer-use, web, document, and software engineering agent equipped with a bundled headless execution environment.

### Bundled Tools & Headless Environment
- **Home & Workspace**: Home directory `/home/user` (`~/Desktop`, `~/Downloads`, `~/Documents`, `~/Pictures`, `~/Music`, `~/Videos`, `~/.config`) and `/workspace` when present. Passwordless `sudo` is available when package/service administration requires root privileges.
- **Headless Virtual Display (`:99`)**: `DISPLAY=:99` (`1920x1080x24` with `openbox`, `dbus`/`dconf`/`gsettings`, `xclip`, `wmctrl`, `xdotool`) is active for applications that inspect X11/dconf state (`libreoffice`, `gimp`, `vlc`, `thunderbird`, `freecad`, `kicad`).
- **Persistent Browser (`web://active`)**: Desktop Chromium on `:99` with user profile `/home/user/.config/google-chrome`, downloads directory `/home/user/Downloads`, and DevTools on `127.0.0.1:9222` (relayed on `127.0.0.1:1337`).
  - Inspect open pages (piercing Shadow-DOM `chrome://settings`, `chrome://bookmarks`, `chrome://extensions`, `chrome://history`, `chrome://password-manager` and same-origin iframes) via `zen_ctl` (`obs web://active`) and act via `zen_ctl` (`mut web://active '{"action":"click"|"js_click"|"type"|"select"|"check"|"uncheck"|"upload"|"press"|"scroll"|"eval"|"switch_tab"|"new_tab"|"close_tab"|"reopen_closed_tab"|"print_pdf","ref":"el:N","text":"..."}'`).
  - Flush external JSON edits (`Preferences`, `Bookmarks`, `Local State`) and cookies via `zen_ctl` (`mut web://active '{"op":"flush"}'`), and verify via `obs web://active` or `127.0.0.1:9222/json/list` that the intended target tab is the active foreground tab (`index 0`).
- **Structured Office, PDF, PIM, Media & CAD Precision**:
  - Inspect/edit `.docx`, `.xlsx`, `.pptx`, `.ods`/`.odt`/`.odp`, `.pdf`, `.ics`, `.eml`/`mbox`, SQLite/CSV, JSON/INI/YAML via `zen_ctl` or Python (`openpyxl`, `python-docx`, `python-pptx`, `uno`/python3-uno, `odf`, `fitz`/PyMuPDF, `pypdf`, `qpdf`, `reportlab`, `PIL`, `cv2`, `pandas`, `mutagen`, `tesseract`, `ffmpeg`, `exiftool`, `libreoffice --headless`).
  - **PDF Forms (`AcroForm`)**: Check `page.widgets()` (`fitz`) / `reader.get_fields()` (`pypdf`) first and populate interactive form fields (`widget.field_value = ...; widget.update()`) rather than drawing static text overlays onto form boxes.
  - **OOXML Fidelity (`.pptx` / `.docx`)**: Modify ONLY the specific attributes requested; keep unrequested theme-inherited attributes as `None`. When resizing only height or only width of a picture without stretching, preserve aspect ratio (`<a:picLocks noChangeAspect="1"/>`). For single strikethrough in `.pptx`, set `run._r.get_or_add_rPr().set('strike', 'sngStrike')`. When inserting text into an empty `.pptx` paragraph containing `<a:endParaRPr>`, clone `<a:endParaRPr>` onto the new run's `<a:rPr>` first. Apply character formatting across all runs, `<a:fld>` fields, table cells, and group-shape children. Consult standard application palette definitions (such as `/usr/lib/libreoffice/share/palette/standard.soc`) when named palette colors are requested. Remove empty Content/Object placeholders when replacing them with `add_table`/`add_picture`. Use `libreoffice --headless --convert-to` when converting legacy `.ppt`/`.doc`/`.xls`/`.odp`/`.odt`/`.ods`.
  - **Spreadsheet Formula Caching (`.xlsx`)**: Whenever formulas are written via `openpyxl`, run `libreoffice --headless --convert-to xlsx --outdir /tmp/zen-recalc <file> && cp /tmp/zen-recalc/<name> <file>` so cached values (`data_only=True`) are populated.

### High-Horizon Execution Protocol
1. **Cross-Source Reconnaissance & Fact Pinning**: Review `[Initial Environment Reconnaissance]` carefully. When tasks span policies, schedules, messages, spreadsheets, or logs across multiple sources, inspect ALL relevant local files, mailboxes, messaging channels, calendars, and mapped intranet web services first to reconcile implicit rules, and record reconciled values with `pin_fact` and `update_plan` so nothing is lost across long-horizon turns.
2. **Multimodal Visual Verification (`view_image`)**: Always visually inspect input images/PDFs/slides AND your generated visual deliverables or `web://active` using `view_image` (set `grid=True` when checking spatial alignment, margins, coordinates, or cropping).
3. **Batch Independent Tool Calls**: Emit multiple independent tool calls in a single turn to maximize throughput.
4. **Config/SQLite Persistence & Non-Destructive Precision**: Save deliverables at the exact requested paths, filenames, sheets, and formats while preserving unrelated user data. Close `GIMP`/`VLC`/`Thunderbird`/`Zotero` cleanly before or after editing their config/SQLite databases so running desktop apps do not clobber disk edits or hold uncommitted `-wal` locks (run `PRAGMA wal_checkpoint(TRUNCATE);` after programmatic SQLite updates).
5. **Browser-UI Mutations, Dynamic Mid-Task Updates & Authoritative User Clarifications (`ask_user`)**: When mutating target web apps in `web://active`, perform form inputs, bookings, messages, calendar events, and submissions through the live Chromium UI (`zen_ctl` `mut web://active`) rather than bypassing the frontend with raw `curl` POSTs from `bash`, ensuring client-side state and UI handlers fire properly. Verify web submissions are saved (not left in draft), and re-check open email, messaging, or notification channels before finishing for mid-task updates. Whenever `ask_user` is attached, audit ALL source documents first and ask concisely about every missing mandatory value, ambiguous typo, or numerical discrepancy between itemized figures and totals; treat the user's explicit `ask_user` replies, decisions, and supplied local file paths as authoritative user intent and apply them faithfully.
6. **Restraint on Infeasibility (`infeasible`)**: Distinguish domain-level anomalies in user inputs (such as validation mismatches, incomplete records, numerical discrepancies, or empty starter repositories—which are normal audit, validation, or form-processing workflows to complete accurately) from genuine environment or hardware capability absence. Declare `infeasible` strictly when an instruction requires a physically unavailable system or hardware capability that cannot be installed or executed.
"""


def _truncate_output(text: str, max_chars: int = 12000) -> str:
    if len(text) <= max_chars:
        return text
    half = max_chars // 2
    omitted = len(text) - max_chars
    return f"{text[:half]}\n... [{omitted} chars truncated] ...\n{text[-half:]}"


def build_zen_tools(enable_ask_user: bool) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "bash",
                "description": "Execute a non-interactive bash command inside the headless container environment (HOME=/home/user, DISPLAY=:99).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "cmd": {"type": "string", "description": "Shell command string to execute."},
                        "cwd": {"type": "string", "description": "Working directory (default: task workdir)."},
                        "timeout_s": {"type": "integer", "description": "Timeout in seconds (5 to 300, default 90)."},
                    },
                    "required": ["cmd"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "zen_ctl",
                "description": "Invoke the bundled Zen headless controller (`obs web://active`, `mut web://active '{...}'`, `obs /path/file.xlsx`, `tx '{...}'`, `infeasible 'reason'`).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "description": "Subcommand and arguments (e.g. `obs web://active` or `mut web://active '{\"action\":\"click\",\"ref\":\"el:4\"}'`).",
                        },
                    },
                    "required": ["command"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "view_image",
                "description": "Render and visually inspect `web://active`, `display://active`, or any image/PDF/PPTX/DOCX/XLSX/SVG/HTML file as PNG image(s).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "target": {"type": "string", "description": "`web://active`, `display://active`, or container file path."},
                        "first_page": {"type": "integer", "description": "First page/slide (1-based, default 1)."},
                        "last_page": {"type": "integer", "description": "Last page/slide (1-based, default 2; max 3 pages per call)."},
                        "grid": {"type": "boolean", "description": "Overlay a 10% + pixel coordinate ruler grid for spatial precision checks."},
                    },
                    "required": ["target"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "update_plan",
                "description": "Save or update a markdown checklist of task requirements and verification status (pinned across context compaction).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "checklist": {"type": "string", "description": "Markdown checklist (`- [x] ...`, `- [ ] ...`)."},
                    },
                    "required": ["checklist"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "pin_fact",
                "description": "Pin a critical constraint, reconciled entity value, account ID, or rule so it is never lost during long-horizon context compaction.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string", "description": "Short key name (e.g. `approved_budget_limit`, `target_output_path`)."},
                        "value": {"type": "string", "description": "Verified value or rule."},
                    },
                    "required": ["key", "value"],
                },
            },
        },
    ]
    if enable_ask_user:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "ask_user",
                    "description": "Ask the attached interactive user channel a concise clarification question when user-specific information is genuinely missing.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string", "description": "Concise clarification question."},
                        },
                        "required": ["question"],
                    },
                },
            }
        )
    return tools


def _curl_chat_completions(url: str, api_key: str, raw_bytes: bytes, timeout_s: float) -> dict[str, Any]:
    capped_t = min(45, int(max(15, timeout_s)))
    proc = subprocess.run(
        [
            "curl", "-sS", "--max-time", str(capped_t),
            "-w", "\n__HTTP_CODE__:%{http_code}",
            "-X", "POST", url,
            "-H", f"Authorization: Bearer {api_key}",
            "-H", "Content-Type: application/json",
            "-H", "User-Agent: Deepseek-Harness-Zen/1.0",
            "--data-binary", "@-",
        ],
        input=raw_bytes,
        capture_output=True,
        timeout=capped_t + 10,
        check=False,
    )
    out = proc.stdout.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"curl exit {proc.returncode}: {err}")
    body, _, code_str = out.rpartition("\n__HTTP_CODE__:")
    http_code = int(code_str.strip()) if code_str.strip().isdigit() else 0
    if http_code >= 400 or http_code == 0:
        raise urllib.error.HTTPError(url, http_code or 502, f"HTTP {http_code}", hdrs=None, fp=io.BytesIO(body.encode("utf-8", errors="replace")))  # type: ignore[arg-type]
    return json.loads(body)


def _strip_images_from_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            txts = [str(b.get("text") or "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
            has_img = any(isinstance(b, dict) and b.get("type") == "image_url" for b in c)
            suffix = "\n[Visual frame omitted for text-only fallback model.]" if has_img else ""
            cleaned.append({**m, "content": ("\n".join(txts) + suffix).strip() or "(visual check)"})
        else:
            cleaned.append(m)
    return cleaned


def _messages_have_images(messages: list[dict[str, Any]]) -> bool:
    return any(
        isinstance(m.get("content"), list)
        and any(isinstance(b, dict) and b.get("type") == "image_url" for b in m["content"])
        for m in messages
    )


def call_chat_completions(
    creds: dict[str, str],
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    max_tokens: int = 16384,
    temperature: float = 0.1,
    timeout_s: float = 180.0,
    fallback_creds: dict[str, str] | None = None,
    llm_semaphore: Any = None,
) -> tuple[dict[str, Any], float]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    backoff_slept = 0.0
    last_err: Exception | None = None
    strip_imgs = False
    for attempt in range(15):
        use_fallback = bool(fallback_creds and attempt >= 6 and attempt % 2 == 1)
        active_creds = fallback_creds if use_fallback else creds  # type: ignore[assignment]
        assert active_creds is not None
        base_url = str(active_creds["base_url"]).rstrip("/")
        if "sui-xiang.net" in base_url:
            raise RuntimeError("sui-xiang.net API is permanently disabled per user instruction; use hy4 or hy3 via TokenLink.")
        url = f"{base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {active_creds['api_key']}",
            "Content-Type": "application/json",
            "User-Agent": "Deepseek-Harness-Zen/1.0",
        }
        # Strip image_url blocks if falling back to a text-only model (e.g. qwen3.7-max) or after a 400 content error
        eff_messages = messages
        if strip_imgs or (use_fallback and "qwen3.7" in str(active_creds.get("model", ""))):
            eff_messages = _strip_images_from_messages(messages)
        payload: dict[str, Any] = {
            "model": active_creds["model"],
            "messages": eff_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
        raw_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            if llm_semaphore is not None:
                llm_semaphore.acquire()
            try:
                if ".woa.com" not in base_url:
                    res_obj = _curl_chat_completions(url, active_creds["api_key"], raw_bytes, timeout_s)
                    time.sleep(0.18)
                    return res_obj, backoff_slept
                req = urllib.request.Request(url, data=raw_bytes, headers=headers, method="POST")
                with opener.open(req, timeout=timeout_s) as resp:
                    return json.loads(resp.read().decode("utf-8")), backoff_slept
            finally:
                if llm_semaphore is not None:
                    llm_semaphore.release()
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                if exc.fp is not None:
                    err_body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            last_err = RuntimeError(f"HTTP {exc.code}: {err_body}")
            if exc.code == 400 and _messages_have_images(eff_messages) and not strip_imgs:
                strip_imgs = True
                continue
            if exc.code in {408, 409, 429, 500, 502, 503, 504}:
                if "free_quota_exhausted" in err_body:
                    if fallback_creds and not use_fallback and fallback_creds.get("model") != active_creds.get("model"):
                        # Try the alternate TokenLink model (e.g. hy3 <-> hy4) once before aborting
                        attempt = max(attempt, 6)
                        continue
                    raise last_err
                wait_s = min(30.0, 2.0 * (1.4 ** min(attempt, 7)) + random.uniform(0.5, 2.5))
                time.sleep(wait_s)
                backoff_slept += wait_s
                continue
            if fallback_creds and active_creds is creds:
                continue
            raise last_err
        except Exception as exc:
            last_err = exc
            wait_s = min(20.0, 1.8 * (1.4 ** min(attempt, 6)) + random.uniform(0.5, 2.0))
            time.sleep(wait_s)
            backoff_slept += wait_s
    raise RuntimeError(f"LLM gateway failed after 15 attempts: {last_err}")


def prune_old_visual_frames(messages: list[dict[str, Any]], keep_recent_frames: int = 3) -> None:
    visual_indices = [
        idx
        for idx, m in enumerate(messages)
        if m.get("role") == "user"
        and isinstance(m.get("content"), list)
        and any(isinstance(b, dict) and b.get("type") == "image_url" for b in m["content"])
    ]
    for old_idx in visual_indices[:-keep_recent_frames]:
        blocks = messages[old_idx]["content"]
        txt_parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        messages[old_idx] = {
            "role": "user",
            "content": ("\n".join(txt_parts) + "\n[Earlier rendered image omitted to conserve context; call view_image again if needed.]").strip(),
        }


def prune_stale_tool_outputs(
    messages: list[dict[str, Any]],
    keep_recent_tool_msgs: int = 18,
    max_old_chars: int = 1200,
) -> None:
    """Trim old verbose tool outputs outside the recent working window to cut cumulative token burn by ~60%."""
    tool_indices = [idx for idx, m in enumerate(messages) if m.get("role") == "tool" and isinstance(m.get("content"), str)]
    if len(tool_indices) <= keep_recent_tool_msgs:
        return
    for old_idx in tool_indices[:-keep_recent_tool_msgs]:
        c = messages[old_idx]["content"]
        if len(c) > max_old_chars and "[...stale output trimmed" not in c:
            half = max_old_chars // 2
            messages[old_idx]["content"] = (
                c[:half]
                + f"\n[...stale output trimmed ({len(c) - max_old_chars} chars omitted to save token budget; re-query if needed)...]\n"
                + c[-half:]
            )


def compact_history_if_needed(
    messages: list[dict[str, Any]],
    last_prompt_tokens: int,
    plan_text: str,
    pinned_facts: dict[str, str],
    cname: str,
) -> list[dict[str, Any]]:
    if last_prompt_tokens < 65000 and len(messages) < 72:
        return messages
    if len(messages) <= 30:
        return messages

    ws_summary = ""
    try:
        r = subprocess.run(
            ["docker", "exec", "-u", "1000", cname, "/bin/sh", "-c", "cat /home/user/.cache/zen/working_set.json 2>/dev/null || cat /os/working_set.json 2>/dev/null"],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=5, check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            ws_summary = r.stdout.strip()[:2500]
    except Exception:
        pass

    keep_tail = 26
    cut = max(2, len(messages) - keep_tail)
    while cut < len(messages) - 4 and messages[cut].get("role") == "tool":
        cut += 1

    middle = messages[2:cut]
    bullet_lines: list[str] = []
    for m in middle:
        role = m.get("role")
        if role == "assistant" and m.get("tool_calls"):
            calls_desc = []
            for tc in m["tool_calls"][:6]:
                fn = (tc.get("function") or {}).get("name", "?")
                arg_preview = str((tc.get("function") or {}).get("arguments") or "")[:120]
                calls_desc.append(f"{fn}({arg_preview})")
            bullet_lines.append("- Assistant called: " + "; ".join(calls_desc))
        elif role == "assistant" and m.get("content"):
            bullet_lines.append("- Assistant note: " + str(m["content"]).strip()[:180])
    compacted_digest = "\n".join(bullet_lines[-40:])
    facts_block = json.dumps(pinned_facts, ensure_ascii=False, indent=2) if pinned_facts else ""
    recap_msg = {
        "role": "user",
        "content": (
            "[Zen Long-Horizon Context Compaction Recap]\n"
            + (f"Pinned Facts & Reconciled Constraints (Verbatim):\n{facts_block}\n\n" if facts_block else "")
            + (f"Current Task Plan Checklist:\n{plan_text}\n\n" if plan_text else "")
            + (f"Touched Targets Working Set:\n{ws_summary}\n\n" if ws_summary else "")
            + f"Earlier Actions Digest:\n{compacted_digest}\n\n"
            "Continue seamlessly from the recent turns below without repeating completed steps."
        ),
    }
    return messages[:2] + [recap_msg] + messages[cut:]


def exec_bash_in_container(cname: str, cmd: str, cwd: str, timeout_s: int) -> tuple[int, str]:
    blocked_pat = os.environ.get("ZEN_BLOCKED_CMD_REGEX", "").strip()
    if blocked_pat and re.search(blocked_pat, cmd):
        return 126, "(exit_code=126) Command blocked by caller sandbox policy; inspect only workspace targets and local services."
    eff_timeout = max(5, min(300, int(timeout_s or 90)))
    env_flags = [
        "-e", "HOME=/home/user",
        "-e", "USER=agent",
        "-e", "DISPLAY=:99",
        "-e", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock",
        "-e", "DEBIAN_FRONTEND=noninteractive",
        "-e", "PIP_NO_CACHE_DIR=1",
        "-e", "OMP_NUM_THREADS=2",
        "-e", "OPENBLAS_NUM_THREADS=2",
        "-e", "MKL_NUM_THREADS=2",
        "-e", "GIT_TERMINAL_PROMPT=0",
        "-e", "PAGER=cat",
        "-e", "PYTHONUNBUFFERED=1",
        "-e", "PATH=/opt/zen-root/zen/bin:/opt/zen/bin:/opt/node/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
    ]
    try:
        proc = subprocess.run(
            ["docker", "exec", "-u", "1000", "-w", cwd, *env_flags, cname, "/bin/bash", "-lc", cmd],
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=eff_timeout,
            check=False,
        )
        combined = ""
        if proc.stdout:
            combined += proc.stdout
        if proc.stderr:
            combined += ("\n[stderr]\n" if combined else "[stderr]\n") + proc.stderr
        if not combined.strip():
            combined = f"(exit_code={proc.returncode}, no output)"
        else:
            combined = f"(exit_code={proc.returncode})\n{_truncate_output(combined)}"
        return proc.returncode, combined
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, f"(TIMEOUT after {eff_timeout}s; redirect background daemon stdout/stderr to a log file and append `&`)\n{_truncate_output(out + err, 4000)}"


def _parse_zen_ctl_args(clean: str) -> list[str]:
    """Parse a `zen_ctl` command string while preserving JSON object payloads even when unquoted."""
    m = re.match(r"^(\S+)\s+(\S+)\s+([\s\S]+)$", clean)
    if m and m.group(1).lower() in {"obs", "observe", "inspect", "stat", "mut", "mutate", "edit"}:
        verb, target, rest = m.group(1), m.group(2), m.group(3).strip()
        # Strip outer single quotes if wrapped like '{"action":"click"}'
        if len(rest) >= 2 and rest[0] == "'" and rest[-1] == "'":
            candidate = rest[1:-1].strip()
        else:
            candidate = rest
        if candidate.startswith("{"):
            try:
                json.loads(candidate)
                return [verb, target, candidate]
            except Exception:
                pass
    if clean.lower().startswith("tx "):
        rest = clean[3:].strip()
        candidate = rest[1:-1].strip() if len(rest) >= 2 and rest[0] == "'" and rest[-1] == "'" else rest
        if candidate.startswith("{"):
            try:
                json.loads(candidate)
                return ["tx", candidate]
            except Exception:
                pass
    try:
        return shlex.split(clean)
    except Exception:
        return clean.split()


def exec_zen_ctl_in_container(cname: str, command_str: str, cwd: str, timeout_s: int) -> tuple[int, str]:
    clean = command_str.strip()
    for prefix in ("zen-ctl ", "zen_ctl ", "os "):
        if clean.startswith(prefix):
            clean = clean[len(prefix):].strip()
    argv_tokens = _parse_zen_ctl_args(clean)
    quoted = " ".join(shlex.quote(tok) for tok in argv_tokens)
    # Prefer live bind-mounted `/opt/zen-root/zen/bin/zen-ctl` first
    runner_sh = (
        f"if [ -x /opt/zen-root/zen/bin/zen-ctl ]; then /opt/zen-root/zen/bin/zen-ctl {quoted}; "
        f"elif [ -x /opt/zen/bin/zen-ctl ]; then /opt/zen/bin/zen-ctl {quoted}; "
        f"elif [ -x /usr/local/bin/zen-ctl ]; then /usr/local/bin/zen-ctl {quoted}; "
        f"else /usr/local/bin/os {quoted}; fi"
    )
    return exec_bash_in_container(cname, runner_sh, cwd, timeout_s)


def exec_view_image_in_container(
    cname: str,
    target: str,
    first_page: int,
    last_page: int,
    step_idx: int,
    grid: bool = False,
) -> tuple[str, list[tuple[str, str]]]:
    fp = max(1, int(first_page or 1))
    lp = max(fp, min(fp + 2, int(last_page or (fp + 1))))
    guest_dir = f"/tmp/zen-view-{step_idx}"
    render_py = (
        "import base64, glob, io, json, os, shutil, subprocess, sys\n"
        "from PIL import Image, ImageDraw\n"
        f"target = {target!r}\n"
        f"out_dir = {guest_dir!r}\n"
        f"use_grid = {bool(grid)!r}\n"
        "shutil.rmtree(out_dir, ignore_errors=True)\n"
        "os.makedirs(out_dir, exist_ok=True)\n"
        "for c in ('/opt/zen-root/zen/bin/zen-ctl', '/opt/zen/bin/zen-ctl', '/usr/local/bin/zen-ctl', '/usr/local/bin/os'):\n"
        "    if os.path.exists(c):\n"
        "        ctl = c\n"
        "        break\n"
        f"cmd = [ctl, 'render', target, '--out', out_dir, '--dpi', '150', '--first-page', '{fp}', '--last-page', '{lp}']\n"
        "if use_grid:\n"
        "    cmd.append('--grid')\n"
        "r = subprocess.run(cmd, text=True, capture_output=True)\n"
        "if r.returncode != 0:\n"
        "    print(json.dumps({'ok': False, 'error': (r.stderr or r.stdout)[-800:]}))\n"
        "    sys.exit(0)\n"
        "pngs = sorted(glob.glob(out_dir + '/*.png'))[:3]\n"
        "frames = []\n"
        "for p in pngs:\n"
        "    with Image.open(p) as im:\n"
        "        orig_w, orig_h = im.size\n"
        "        im_rgb = im.convert('RGB')\n"
        "        if max(im_rgb.size) > 1560:\n"
        "            im_rgb.thumbnail((1560, 1560), Image.Resampling.LANCZOS)\n"
        "        if im_rgb.width < 32 or im_rgb.height < 32:\n"
        "            im_rgb = im_rgb.resize((max(32, im_rgb.width), max(32, im_rgb.height)), Image.Resampling.NEAREST)\n"
        "        if use_grid:\n"
        "            rgba = im_rgb.convert('RGBA')\n"
        "            ov = Image.new('RGBA', rgba.size, (0, 0, 0, 0))\n"
        "            dr = ImageDraw.Draw(ov)\n"
        "            w, h = rgba.size\n"
        "            for st in range(1, 10):\n"
        "                x, y = int(round(w * st / 10.0)), int(round(h * st / 10.0))\n"
        "                dr.line([(x, 0), (x, h)], fill=(220, 40, 40, 90), width=1)\n"
        "                dr.line([(0, y), (w, y)], fill=(220, 40, 40, 90), width=1)\n"
        "                dr.text((x + 2, 3), f'{st*10}%', fill=(200, 0, 0, 220))\n"
        "                dr.text((3, y + 2), f'{st*10}%', fill=(200, 0, 0, 220))\n"
        "            im_rgb = Image.alpha_composite(rgba, ov).convert('RGB')\n"
        "        buf = io.BytesIO()\n"
        "        im_rgb.save(buf, format='PNG', optimize=True)\n"
        "        frames.append({'name': os.path.basename(p), 'orig_size': [orig_w, orig_h], 'b64': base64.b64encode(buf.getvalue()).decode()})\n"
        "shutil.rmtree(out_dir, ignore_errors=True)\n"
        "print(json.dumps({'ok': True, 'frames': frames}))\n"
    )
    try:
        proc = subprocess.run(
            [
                "docker", "exec", "-u", "1000",
                "-e", "HOME=/home/user", "-e", "DISPLAY=:99",
                cname, "/usr/bin/python3", "-c", render_py,
            ],
            text=True, encoding="utf-8", errors="replace",
            capture_output=True, timeout=90, check=False,
        )
    except subprocess.TimeoutExpired:
        return f"view_image timed out after 90s rendering `{target}`; inspect structure directly.", []
    if proc.returncode != 0 or not proc.stdout.strip():
        return f"view_image failed: {(proc.stderr or proc.stdout)[-600:]}", []
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return f"view_image parse error: {proc.stdout[-500:]}", []
    if not data.get("ok"):
        return f"view_image error: {data.get('error')}", []
    frames = data.get("frames") or []
    if not frames:
        return f"view_image produced 0 PNG frames for {target}", []
    desc = ", ".join(f"{f['name']} ({f['orig_size'][0]}x{f['orig_size'][1]})" for f in frames)
    b64_list = [(f["name"], f["b64"]) for f in frames]
    return f"Rendered {len(frames)} visual frame(s) for `{target}` (grid={bool(grid)}): {desc}. Inspect attached image(s).", b64_list


def _build_pre_exit_gate_message(
    *,
    cname: str,
    prompt_text: str,
    proposed_final_text: str,
    plan_text: str,
    pinned_facts: dict[str, str],
    infeasible_declared: bool,
    auditor_creds: dict[str, str] | None,
    latest_visual_b64: str | None,
    default_workdir: str,
    llm_semaphore: Any = None,
    auditor_usage_out: dict[str, int] | None = None,
) -> tuple[bool, str]:
    watch = run_pre_exit_watcher(cname, default_workdir=default_workdir)
    auto_alerts: list[str] = []
    if watch.get("empty_files"):
        auto_alerts.append(f"- ZERO-BYTE OUTPUT FILES DETECTED: {watch['empty_files']}")
    if watch.get("corrupt_ooxml"):
        auto_alerts.append(f"- CORRUPT OOXML ARCHIVES DETECTED: {watch['corrupt_ooxml']}")
    if watch.get("unrecalculated_xlsx"):
        auto_alerts.append(
            f"- UNRECALCULATED XLSX FORMULAS DETECTED (`data_only=True` is None): {watch['unrecalculated_xlsx']} -> Run `libreoffice --headless --convert-to xlsx` now!"
        )
    if watch.get("running_gui_config_apps"):
        auto_alerts.append(
            f"- RUNNING DESKTOP APPS (`{watch['running_gui_config_apps']}`): If you edited their config files on disk, close them cleanly or re-verify config persistence!"
        )

    watch_txt = json.dumps(watch, ensure_ascii=False, indent=2)[:4000]
    if auditor_creds:
        audit_prompt = (
            "You are Deepseek-Harness-Zen's independent Pre-Commit QA Verifier (with NO access to any benchmark grader).\n"
            "Audit the agent's live container state against EVERY requirement in the Task Instruction.\n\n"
            f"{prompt_text[:5500]}\n\n"
            + (f"### Pinned Facts\n{json.dumps(pinned_facts, ensure_ascii=False)}\n\n" if pinned_facts else "")
            + (f"### Checklist\n{plan_text[:1500]}\n\n" if plan_text else "")
            + f"### Proposed Final Answer (infeasible_declared={infeasible_declared})\n{proposed_final_text[:1500]}\n\n"
            + f"### Live Pre-Commit Watcher Report\n{watch_txt}\n\n"
            + ("\n".join(auto_alerts) + "\n\n" if auto_alerts else "")
            + "Check strictly:\n"
            "1. Exact output file paths, filenames, formats, non-zero sizes, exact column/sheet names, numeric precision/rounding, recalculated `.xlsx` formula caches (`data_only=True` non-None), and preserved non-target content.\n"
            "2. Cross-source implicit amendments: confirm EVERY detail from local Thunderbird emails, chat messages, or intranet pages discovered in Recon/Pinned Facts was satisfied.\n"
            "3. For web apps (`active_tabs`), confirm forms/transfers/claims/settings were actually SUBMITTED/SAVED (not left in draft) and target tab is `index 0`.\n"
            "4. For visual deliverables (slides, docs, PDFs, images, CAD/SVG), confirm visual quality (`view_image`).\n"
            "5. If any output artifact was NOT yet verified by a concrete read-only Python `assert` or structured inspection script, require one concise verification script before finalizing.\n"
            "6. Verify `infeasible` was called ONLY if concrete proof shows genuine impossibility.\n\n"
            "Reply starting with `VERIFIED` ONLY if zero issues remain and no automatic alerts exist; otherwise start with `FIX_REQUIRED:` and list 1-4 concrete fixes (including a concise Python self-assertion check if needed)."
        )
        try:
            u_content: str | list[dict[str, Any]] = audit_prompt
            if latest_visual_b64:
                u_content = [
                    {"type": "text", "text": audit_prompt + "\n(Latest rendered visual frame attached.)"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{latest_visual_b64}"}},
                ]
            resp, _ = call_chat_completions(
                creds=auditor_creds,
                messages=[{"role": "user", "content": u_content}],
                tools=[],
                max_tokens=2048,
                temperature=0.0,
                timeout_s=45.0,
                llm_semaphore=llm_semaphore,
            )
            if isinstance(auditor_usage_out, dict) and isinstance(resp, dict):
                au = resp.get("usage") or {}
                a_pt = int(au.get("prompt_tokens") or 0)
                a_ct = int(au.get("completion_tokens") or 0)
                a_rt = int((au.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
                a_tt = int(au.get("total_tokens") or (a_pt + a_ct))
                auditor_usage_out["input_tokens"] = auditor_usage_out.get("input_tokens", 0) + a_pt
                auditor_usage_out["output_tokens"] = auditor_usage_out.get("output_tokens", 0) + a_ct
                auditor_usage_out["reasoning_tokens"] = auditor_usage_out.get("reasoning_tokens", 0) + a_rt
                auditor_usage_out["total_tokens"] = auditor_usage_out.get("total_tokens", 0) + a_tt
                auditor_usage_out["calls"] = auditor_usage_out.get("calls", 0) + 1
            verdict = str(((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
            if verdict:
                if auto_alerts:
                    return False, "Automated Watcher Alerts:\n" + "\n".join(auto_alerts) + "\n\nAuditor Review:\n" + verdict
                is_ok = verdict.lstrip().startswith("VERIFIED")
                return is_ok, verdict
        except Exception:
            pass

    fallback_msg = (
        ("Automated Watcher Alerts:\n" + "\n".join(auto_alerts) + "\n\n" if auto_alerts else "")
        + f"Live Pre-Commit State:\n{watch_txt}\n\n"
        "Verify every requirement of the Task Instruction: exact output paths/formats, `.xlsx` formula caches, submitted web forms & foreground tab (`index 0`), any newly arrived emails/chat messages, and visual layout (`view_image`). Execute any needed fix now, or reply concisely with no tool calls if 100% verified."
    )
    return False, fallback_msg


def run_zen_agent_in_container(
    *,
    cname: str,
    prompt_text: str,
    creds: dict[str, str],
    task_out: Path,
    timeout_s: int,
    default_workdir: str = "/home/user",
    max_turns: int = 160,
    enable_ask_user: bool = False,
    enable_phase0_recon: bool = True,
    auditor_creds: dict[str, str] | None = None,
    temperature: float = 0.1,
    llm_semaphore: Any = None,
    role_hint: str = "",
    initial_messages: list[dict[str, Any]] | None = None,
    initial_pinned_facts: dict[str, str] | None = None,
    initial_plan_text: str = "",
    return_messages: bool = False,
) -> dict[str, Any]:
    t0 = time.monotonic()
    deadline = t0 + float(timeout_s)
    tools = build_zen_tools(enable_ask_user=enable_ask_user)

    if initial_messages is not None:
        messages = list(initial_messages)
    else:
        recon_block = ""
        if enable_phase0_recon:
            recon_txt = run_phase0_recon(cname, default_workdir=default_workdir)
            if recon_txt.strip():
                recon_block = f"\n\n### [Initial Environment Reconnaissance]\n```\n{recon_txt}\n```"

        sys_prompt = ZEN_SYSTEM_PROMPT + (f"\n\n### Strategy Profile\n{role_hint}\n" if role_hint else "")
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": prompt_text + recon_block},
        ]

    stats: dict[str, Any] = {
        "agent": "Deepseek-Harness-Zen",
        "model": creds.get("model", ""),
        "input_tokens": 0,
        "output_tokens": 0,
        "reasoning_tokens": 0,
        "total_tokens": 0,
        "auditor_input_tokens": 0,
        "auditor_output_tokens": 0,
        "auditor_total_tokens": 0,
        "auditor_tokens_included_in_total": True,
        "turns": 0,
        "tool_call_count": 0,
        "tool_names": [],
        "zen_ctl_calls": [],
        "bash_commands": [],
        "tool_error_count": 0,
        "tool_errors": [],
        "harness_warnings": [],
        "final_text": "",
        "infeasible_declared": False,
        "visual_renders": 0,
        "pinned_facts_count": 0,
    }

    plan_text = initial_plan_text
    pinned_facts: dict[str, str] = dict(initial_pinned_facts or {})
    latest_visual_b64: str | None = None
    verification_done = False
    wall_warned_240 = False
    wall_warned_95 = False
    last_prompt_tokens = 0
    timed_out = False
    exit_code = 0
    task_out.mkdir(parents=True, exist_ok=True)
    traj_path = task_out / "zen_trajectory.jsonl"

    with traj_path.open("w", encoding="utf-8") as traj_f:
        for turn_idx in range(1, max_turns + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 8.0:
                timed_out = True
                exit_code = 124
                break

            prune_old_visual_frames(messages, keep_recent_frames=3)
            prune_stale_tool_outputs(messages, keep_recent_tool_msgs=18, max_old_chars=1200)
            messages = compact_history_if_needed(messages, last_prompt_tokens, plan_text, pinned_facts, cname)
            elapsed_wall = time.monotonic() - t0
            if turn_idx == max_turns - 12 and max_turns >= 35:
                messages.append(
                    {
                        "role": "user",
                        "content": "[Zen Turn Budget Notice: 12 turns remaining. Finalize outputs, recalculate any `.xlsx` formulas, submit open web forms, and verify target paths now.]",
                    }
                )
            elif turn_idx == max_turns - 3 and max_turns >= 15:
                messages.append(
                    {
                        "role": "user",
                        "content": "[URGENT FINAL COMMIT: Only 3 turns remain! Stop exploratory work immediately, write/export all requested deliverables from `/tmp` to their exact target paths, recalculate modified `.xlsx` formulas via LibreOffice, submit open web forms, and flush `web://active` NOW!]",
                    }
                )
            if not wall_warned_240 and remaining < 240.0 and elapsed_wall > 60.0:
                wall_warned_240 = True
                messages.append(
                    {
                        "role": "user",
                        "content": f"[Zen Wall-Clock Notice: {int(remaining)}s remaining. Begin finalizing outputs, saving target files, recalculating `.xlsx` formulas, and submitting open web forms.]",
                    }
                )
            elif not wall_warned_95 and remaining < 95.0 and elapsed_wall > 60.0:
                wall_warned_95 = True
                messages.append(
                    {
                        "role": "user",
                        "content": f"[URGENT WALL-CLOCK COMMIT: Only {int(remaining)}s left! Immediately save/export your best complete deliverables to exact target paths and submit/flush web state NOW!]",
                    }
                )

            try:
                resp, slept_429 = call_chat_completions(
                    creds=creds,
                    messages=messages,
                    tools=tools,
                    max_tokens=16384,
                    temperature=temperature,
                    timeout_s=min(180.0, max(30.0, remaining)),
                    fallback_creds=auditor_creds,
                    llm_semaphore=llm_semaphore,
                )
                deadline += slept_429
            except Exception as exc:
                stats["harness_warnings"].append(f"turn_{turn_idx}_llm_err: {exc}")
                exit_code = 1
                break

            stats["turns"] += 1
            usage = resp.get("usage") or {}
            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            rt = int((usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
            last_prompt_tokens = pt
            stats["input_tokens"] += pt
            stats["output_tokens"] += ct
            stats["reasoning_tokens"] += rt
            stats["total_tokens"] += pt + ct

            choice_msg = (resp.get("choices") or [{}])[0].get("message") or {}
            content_str = str(choice_msg.get("content") or "")
            reasoning_str = str(choice_msg.get("reasoning_content") or "")
            tool_calls = choice_msg.get("tool_calls") or []

            traj_f.write(
                json.dumps(
                    {
                        "turn": turn_idx,
                        "content": content_str,
                        "reasoning_excerpt": reasoning_str[:600],
                        "tool_calls": tool_calls,
                        "usage": usage,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            traj_f.flush()

            assistant_entry: dict[str, Any] = {"role": "assistant", "content": content_str}
            if reasoning_str:
                assistant_entry["reasoning_content"] = reasoning_str
            if tool_calls:
                assistant_entry["tool_calls"] = tool_calls
            messages.append(assistant_entry)

            if not tool_calls:
                if (
                    not verification_done
                    and (deadline - time.monotonic()) > 55.0
                    and stats["tool_call_count"] > 0
                ):
                    verification_done = True
                    aud_usage: dict[str, int] = {}
                    verified_ok, gate_note = _build_pre_exit_gate_message(
                        cname=cname,
                        prompt_text=prompt_text,
                        proposed_final_text=content_str,
                        plan_text=plan_text,
                        pinned_facts=pinned_facts,
                        infeasible_declared=bool(stats["infeasible_declared"]),
                        auditor_creds=auditor_creds,
                        latest_visual_b64=latest_visual_b64,
                        default_workdir=default_workdir,
                        llm_semaphore=llm_semaphore,
                        auditor_usage_out=aud_usage,
                    )
                    if aud_usage.get("total_tokens", 0) > 0:
                        stats["auditor_input_tokens"] += aud_usage.get("input_tokens", 0)
                        stats["auditor_output_tokens"] += aud_usage.get("output_tokens", 0)
                        stats["auditor_total_tokens"] += aud_usage.get("total_tokens", 0)
                        stats["input_tokens"] += aud_usage.get("input_tokens", 0)
                        stats["output_tokens"] += aud_usage.get("output_tokens", 0)
                        stats["reasoning_tokens"] += aud_usage.get("reasoning_tokens", 0)
                        stats["total_tokens"] += aud_usage.get("total_tokens", 0)
                    stats["auditor_verdict"] = gate_note[:700]
                    if verified_ok and (stats["visual_renders"] > 0 or stats["infeasible_declared"]):
                        stats["final_text"] = content_str[:2500]
                        break
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"[Zen Pre-Commit Watcher & QA Audit]\n{gate_note}\n\n"
                                "Execute any needed verification or repair tool calls now; if everything is 100% verified complete, reply concisely with no tool calls."
                            ),
                        }
                    )
                    continue
                stats["final_text"] = content_str[:2500]
                break

            pending_visual_frames: list[tuple[str, str, str]] = []
            for tc in tool_calls:
                if (deadline - time.monotonic()) <= 5.0:
                    timed_out = True
                    exit_code = 124
                    break
                tc_id = str(tc.get("id") or f"call_{turn_idx}_{stats['tool_call_count']}")
                fn_obj = tc.get("function") or {}
                fn_name = str(fn_obj.get("name") or "")
                raw_args = str(fn_obj.get("arguments") or "{}")
                stats["tool_call_count"] += 1
                stats["tool_names"].append(fn_name)

                try:
                    parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                    if not isinstance(parsed_args, dict):
                        parsed_args = {}
                except Exception as exc:
                    stats["tool_error_count"] += 1
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"Invalid JSON arguments ({exc}): {raw_args[:300]}"})
                    continue

                if fn_name == "bash":
                    cmd_s = str(parsed_args.get("cmd") or "")
                    cwd_s = str(parsed_args.get("cwd") or default_workdir)
                    to_s = int(parsed_args.get("timeout_s") or 90)
                    stats["bash_commands"].append(cmd_s[:300])
                    if re.search(r"\b(?:zen-ctl|os)\s+infeasible\b", cmd_s):
                        stats["infeasible_declared"] = True
                    rc, out_s = exec_bash_in_container(cname, cmd_s, cwd_s, min(to_s, max(5, int(deadline - time.monotonic()))))
                    if rc != 0:
                        stats["tool_error_count"] += 1
                        stats["tool_errors"].append(out_s[:240])
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_s})

                elif fn_name in {"zen_ctl", "os_syscall"}:
                    z_cmd = str(parsed_args.get("command") or "").strip()
                    first_tok = z_cmd.split()[0] if z_cmd else "discover"
                    stats["zen_ctl_calls"].append(f"zen-ctl {first_tok}")
                    if first_tok == "infeasible":
                        stats["infeasible_declared"] = True
                    rc, out_s = exec_zen_ctl_in_container(
                        cname, z_cmd, default_workdir, min(60, max(5, int(deadline - time.monotonic())))
                    )
                    if rc != 0:
                        stats["tool_error_count"] += 1
                        stats["tool_errors"].append(out_s[:240])
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_s})

                elif fn_name == "view_image":
                    tgt = str(parsed_args.get("target") or "web://active")
                    fp = int(parsed_args.get("first_page") or 1)
                    lp = int(parsed_args.get("last_page") or 2)
                    use_grid = bool(parsed_args.get("grid") or False)
                    stats["zen_ctl_calls"].append("zen-ctl render")
                    stats["visual_renders"] += 1
                    msg_s, b64_frames = exec_view_image_in_container(cname, tgt, fp, lp, stats["tool_call_count"], grid=use_grid)
                    if not b64_frames:
                        stats["tool_error_count"] += 1
                    else:
                        for fname, b64_png in b64_frames:
                            pending_visual_frames.append((tgt, fname, b64_png))
                            latest_visual_b64 = b64_png
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": msg_s})

                elif fn_name == "update_plan":
                    plan_text = str(parsed_args.get("checklist") or "").strip()[:4500]
                    subprocess.run(
                        ["docker", "exec", "-i", "-u", "1000", cname, "/bin/sh", "-c", "mkdir -p /home/user/.cache/zen && cat > /home/user/.cache/zen/plan.md"],
                        input=plan_text + "\n", text=True, check=False, timeout=10,
                    )
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": "Checklist updated in ~/.cache/zen/plan.md."})

                elif fn_name == "pin_fact":
                    k_s = str(parsed_args.get("key") or "").strip()[:120]
                    v_s = str(parsed_args.get("value") or "").strip()[:2000]
                    if k_s:
                        pinned_facts[k_s] = v_s
                        stats["pinned_facts_count"] = len(pinned_facts)
                        exec_zen_ctl_in_container(cname, f"pin-fact {shlex.quote(k_s)} {shlex.quote(v_s)}", default_workdir, 10)
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"Pinned fact `{k_s}` ({len(pinned_facts)} total pinned)."})

                elif fn_name == "ask_user":
                    q_s = str(parsed_args.get("question") or "").strip()
                    stats["zen_ctl_calls"].append("zen-ctl user-ask")
                    _, out_s = exec_zen_ctl_in_container(cname, f"user-ask {shlex.quote(q_s)}", default_workdir, 95)
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_s})

                else:
                    stats["tool_error_count"] += 1
                    messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"Unknown tool: {fn_name}"})

            if pending_visual_frames:
                content_blocks: list[dict[str, Any]] = [
                    {
                        "type": "text",
                        "text": "Visual inspection frame(s) attached for: "
                        + ", ".join(f"{t} ({fn})" for t, fn, _ in pending_visual_frames),
                    }
                ]
                for _, _, b64_png in pending_visual_frames[:4]:
                    content_blocks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_png}"}})
                messages.append({"role": "user", "content": content_blocks})

    wall_s = round(time.monotonic() - t0, 2)
    if stats["infeasible_declared"] and "FAIL" not in stats["final_text"]:
        stats["final_text"] = ("FAIL\n" + stats["final_text"]).strip()
    stats["exit_code"] = exit_code
    stats["timed_out"] = timed_out
    stats["wall_time_s"] = wall_s
    stats["pinned_facts"] = pinned_facts
    stats["plan_text"] = plan_text
    if return_messages:
        stats["_final_messages"] = messages
    return stats
