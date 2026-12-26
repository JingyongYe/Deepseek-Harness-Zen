#!/usr/bin/env python3
"""Unified Long-Horizon State Management Runner for Zen (Dispatcher, Anchor, Verifier).

Single canonical runtime supporting full Zen execution and controlled module ablations:
  - `Dispatcher` (`enable_dispatcher`, `tier2_desktop`, `subgoal_inject_pinned_facts`)
  - `Anchor` (`enable_anchor`, `anchor_mode`: `lossless_pin_fact` | `llm_summary` | `sliding_truncate`)
  - `Verifier` (`enable_verifier`, `verifier_stage_b_mode`: `narration_blind_fresh_context` | `same_context_actor_history`,
    `enable_snapshot_rollback`)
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
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request

from .recon import run_phase0_recon
from .state_gate import (
    CLEAN_ZEN_ACI_SYSTEM_PROMPT,
    CODE_FIRST_DUAL_STATE_PROMPT,
    STAGE_B_CONSERVATIVE_AUDITOR_PROMPT,
    ZEN_BASE_CLI_SYSTEM_PROMPT,
    should_rollback_snapshot,
)

ZEN_SYSTEM_PROMPT = CLEAN_ZEN_ACI_SYSTEM_PROMPT + "\n\n" + CODE_FIRST_DUAL_STATE_PROMPT

ZEN_TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"

BLOCK_RE = re.compile(
    r"(?i)(xlang-ai/(?:OSWorld|OSWorld-G)|osworld-v2|os-world\.github\.io|desktop_env/evaluators|"
    r"evaluation_examples/|task_class/task_|gui-vs-cli|gcbench|opencomputer|cli-anything|verifiers/|"
    r"zen/eval|external_benchmarks|judge\.py|gydpku/PPTC|SpreadsheetBench|SheetCopilot|BraveGroup|osunlp/|Mind2Web)"
)

WMCTRL_XDOTOOL_SHIM_PY = r'''#!/usr/bin/env python3
"""Minimal `wmctrl` compatibility wrapper backed by `xdotool` for X11 containers without `/usr/bin/wmctrl`."""
import os, subprocess, sys

env = dict(os.environ)
env.setdefault("DISPLAY", ":99")
args = sys.argv[1:]

def list_wids():
    r = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "."], env=env, capture_output=True, text=True)
    return [w.strip() for w in (r.stdout or "").splitlines() if w.strip().isdigit()]

if any(a.startswith("-l") for a in args):
    show_pid = any("p" in a for a in args if a.startswith("-"))
    show_geom = any("G" in a for a in args if a.startswith("-"))
    for wid in list_wids():
        nm = subprocess.run(["xdotool", "getwindowname", wid], env=env, capture_output=True, text=True).stdout.strip()
        pid = subprocess.run(["xdotool", "getwindowpid", wid], env=env, capture_output=True, text=True).stdout.strip() or "0"
        geom = ""
        if show_geom:
            g = subprocess.run(["xdotool", "getwindowgeometry", "--shell", wid], env=env, capture_output=True, text=True).stdout
            kv = dict(ln.split("=", 1) for ln in g.splitlines() if "=" in ln)
            geom = f" {kv.get('X','0')} {kv.get('Y','0')} {kv.get('WIDTH','0')} {kv.get('HEIGHT','0')}"
        pid_col = f" {pid}" if show_pid else ""
        print(f"0x{int(wid):08x}  0{pid_col}{geom} host {nm}")
    sys.exit(0)

if "-c" in args:
    idx = args.index("-c")
    target = args[idx + 1] if idx + 1 < len(args) else ""
    use_id = "-i" in args
    for wid in list_wids():
        nm = subprocess.run(["xdotool", "getwindowname", wid], env=env, capture_output=True, text=True).stdout.strip()
        match = (int(target, 0) == int(wid)) if (use_id and target.startswith("0x")) else (target.lower() in nm.lower())
        if match:
            subprocess.run(["xdotool", "windowclose", wid], env=env, capture_output=True)
    sys.exit(0)

if "-a" in args:
    idx = args.index("-a")
    target = args[idx + 1] if idx + 1 < len(args) else ""
    for wid in list_wids():
        nm = subprocess.run(["xdotool", "getwindowname", wid], env=env, capture_output=True, text=True).stdout.strip()
        if target.lower() in nm.lower():
            subprocess.run(["xdotool", "windowactivate", wid], env=env, capture_output=True)
            break
    sys.exit(0)

sys.exit(0)
'''

ZEN_CTL_DISPATCH_SHIM_SH = r"""#!/bin/sh
if [ "$1" = "gui" ]; then
  shift
  exec /usr/bin/python3 /usr/local/bin/zen-gui-helper "$@"
fi
if [ "$1" = "obs" ] && [ "$2" = "display://active" ]; then
  exec /usr/bin/python3 /usr/local/bin/zen-gui-helper screenshot --out /tmp/_zen_screen_grid.png
fi
if [ "$1" = "mut" ] && [ "$2" = "display://active" ]; then
  shift 2
  exec /usr/bin/python3 /usr/local/bin/zen-gui-helper mut-json -- "$@"
fi
if [ "$1" = "obs" ] && [ "$2" = "web://active" ] && [ ! -S /run/agentos/browser.sock ] && [ ! -S /run/zen/browser.sock ]; then
  shift 2
  exec /usr/bin/python3 /usr/local/bin/zen-cdp-fallback obs "$*"
fi
if [ "$1" = "mut" ] && [ "$2" = "web://active" ] && [ ! -S /run/agentos/browser.sock ] && [ ! -S /run/zen/browser.sock ]; then
  shift 2
  exec /usr/bin/python3 /usr/local/bin/zen-cdp-fallback mut "$*"
fi
if [ "$1" = "mut" ] && [ -n "$2" ] && [ -n "$3" ]; then
  TGT="$2"
  shift 2
  PAY="$*"
  case "$TGT" in
    *.xlsx|*.XLSX)
      case "$PAY" in
        *recalc*)
          exec /usr/bin/python3 /usr/local/bin/zen-gui-helper recalc-xlsx "$TGT"
          ;;
      esac
      ;;
  esac
  set -- mut "$TGT" "$PAY"
fi
if [ -x /opt/zen-root/zen/bin/zen-ctl ]; then
  exec /opt/zen-root/zen/bin/zen-ctl "$@"
elif [ -x /opt/zen/bin/zen-ctl ]; then
  exec /opt/zen/bin/zen-ctl "$@"
else
  echo '{"ok": false, "error": "zen-ctl backend binary not mounted in container"}' >&2
  exit 1
fi
"""

CONTAINER_STAGE_A_PROBE_PY = r"""
import json, os, pathlib, subprocess, urllib.request, zipfile

BENIGN_EMPTY = ('.parentlock', '.lock', '-lock', '-wal', '-shm', '-journal', '__init__.py', '.gitkeep', '.keep', '.empty', '.placeholder')
BENIGN_EXACT = {'lock', 'log', 'log.old', 'singletonlock'}
OOXML_EXTS = {'.xlsx', '.docx', '.pptx', '.odt', '.ods', '.odp', '.kra', '.mscz'}

def is_benign_empty(p_str: str) -> bool:
    parts = pathlib.Path(p_str).parts
    if any(part.startswith('.') and part not in {'.', '..'} for part in parts[:-1]):
        return True
    nm = pathlib.Path(p_str).name.lower()
    return nm.startswith('.') or nm in BENIGN_EXACT or any(b in nm for b in BENIGN_EMPTY)

live_apps = {}
if pathlib.Path('/usr/local/bin/zen-gui-helper').is_file():
    try:
        r_la = subprocess.run(['/usr/bin/python3', '/usr/local/bin/zen-gui-helper', 'live-apps'], text=True, capture_output=True, timeout=6)
        if r_la.returncode == 0 and r_la.stdout.strip():
            live_apps = json.loads(r_la.stdout)
    except Exception:
        live_apps = {}

scan_roots = [r for r in ('/home/user', '/workspace', '/testbed', '/app') if pathlib.Path(r).is_dir()]
cand_files = []
if scan_roots:
    try:
        r_f = subprocess.run(
            [
                'find', *scan_roots, '-maxdepth', '4', '-mmin', '-50', '-type', 'f',
                '-not', '-path', '*/.cache*',
                '-not', '-path', '*/google-chrome*',
                '-not', '-path', '*/.config/chromium*',
                '-not', '-path', '*/.config/Code*',
                '-not', '-path', '*/.thunderbird*',
                '-not', '-path', '*/.mozilla*',
                '-not', '-path', '*/.local/share/Trash*',
                '-not', '-path', '*/node_modules*',
                '-not', '-path', '*/.git*',
                '-not', '-path', '*/.venv*',
                '-not', '-path', '*/__pycache__*',
                '-not', '-path', '*/verifiers*',
            ],
            text=True, capture_output=True, timeout=8,
        )
        cand_files = sorted(set(x.strip() for x in r_f.stdout.splitlines() if x.strip()))
    except Exception:
        cand_files = []

hard_corruptions = []
advisory_warnings = []
modified_entries = []

for fp in cand_files[:45]:
    p = pathlib.Path(fp)
    if not p.is_file():
        continue
    sz = p.stat().st_size
    mt = round(p.stat().st_mtime, 2)
    modified_entries.append({'path': fp, 'size': sz, 'mtime': mt})
    if fp.endswith('-wal') and sz > 0:
        base_db = fp[:-4]
        advisory_warnings.append(
            f"uncheckpointed_sqlite_wal:{fp} ({sz}B uncommitted WAL on `{base_db}`; stop holding app or run `PRAGMA wal_checkpoint(TRUNCATE);`)"
        )
        continue
    if sz == 0:
        if not is_benign_empty(fp):
            hard_corruptions.append(f'zero_byte_file:{fp}')
        continue
    ext = p.suffix.lower()
    if ext == '.xcf':
        try:
            with p.open('rb') as f_xcf:
                hdr = f_xcf.read(9)
            if not hdr.startswith(b'gimp xcf'):
                hard_corruptions.append(f'corrupt_xcf_header:{fp}')
        except Exception:
            pass
    elif ext in OOXML_EXTS:
        if not zipfile.is_zipfile(p):
            hard_corruptions.append(f'corrupt_zip_archive:{fp}')
            continue
        if ext == '.xlsx':
            try:
                import openpyxl
                wb_f = openpyxl.load_workbook(p, data_only=False)
                wb_v = openpyxl.load_workbook(p, data_only=True)
                uncached = 0
                for sname in wb_f.sheetnames[:8]:
                    ws_f, ws_v = wb_f[sname], wb_v[sname]
                    for row_f, row_v in zip(ws_f.iter_rows(values_only=False), ws_v.iter_rows(values_only=False)):
                        for cf, cv in zip(row_f, row_v):
                            if isinstance(cf.value, str) and cf.value.startswith('=') and cv.value is None:
                                uncached += 1
                if uncached > 0:
                    advisory_warnings.append(
                        f"uncached_xlsx_formulas:{fp} ({uncached} formula cells have None cached value; run `domain_ctl` with `mut {fp} '{{\"op\":\"recalc\"}}'`)"
                    )
            except Exception:
                pass

for proc_info in (live_apps.get('running_gui_processes') or []):
    proc_start = float(proc_info.get('started_epoch_s') or 0.0)
    for ofp in (proc_info.get('open_files') or []):
        for me in modified_entries:
            if me['path'] == ofp and (proc_start <= 0 or me['mtime'] > proc_start + 1.5):
                advisory_warnings.append(
                    f"dual_state_open_handle:{ofp} was modified on disk while held open by GUI PID {proc_info.get('pid')} ({str(proc_info.get('cmd',''))[:50]}); ensure live window and disk file are synchronized."
                )

active_tabs = []
try:
    raw_tabs = json.loads(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=2).read().decode('utf-8'))
    for idx_t, t in enumerate([x for x in raw_tabs if x.get('type') == 'page'][:10]):
        active_tabs.append({'index': idx_t, 'title': str(t.get('title', ''))[:80], 'url': str(t.get('url', ''))[:160]})
except Exception:
    pass

out = {
    'hard_corruption_count': len(hard_corruptions),
    'hard_corruptions': hard_corruptions,
    'advisory_warnings': advisory_warnings,
    'modified_files': [f"{e['path']} ({e['size']}B)" for e in modified_entries[:35]],
    'modified_paths_raw': [e['path'] for e in modified_entries[:35]],
    'live_apps': {
        'display': live_apps.get('display', ':99'),
        'running_gui_processes': live_apps.get('running_gui_processes', []),
        'visible_windows': live_apps.get('visible_windows', ''),
    },
    'active_tabs': active_tabs,
}
print('__ZEN_PROBE_JSON__:' + json.dumps(out, ensure_ascii=False))
"""


def _truncate_output(text: str, max_chars: int = 12000) -> str:
    if len(text) <= max_chars:
        return text
    half = max_chars // 2
    omitted = len(text) - max_chars
    return f"{text[:half]}\n... [{omitted} chars paginated] ...\n{text[-half:]}"


def write_container_root_file(cname: str, dest: str, content: str, mode: str = "0755") -> None:
    subprocess.run(
        [
            "docker", "exec", "-i", "-u", "0", cname, "/bin/sh", "-c",
            f"mkdir -p $(dirname {shlex.quote(dest)}) && rm -f {shlex.quote(dest)} && cat > {shlex.quote(dest)} && chmod {mode} {shlex.quote(dest)}",
        ],
        input=content, text=True, check=True, timeout=25,
    )


def provision_dispatcher_in_container(cname: str, display: str = ":99") -> None:
    write_container_root_file(
        cname,
        "/etc/profile.d/zz-zen-path.sh",
        'export PATH="/usr/local/sbin:/opt/zen-root/zen/bin:/opt/zen/bin:/opt/node/bin:/usr/local/bin:$PATH"\n',
        mode="0644",
    )
    gui_src = (ZEN_TOOLS_DIR / "gui_sync_ops.py").read_text(encoding="utf-8")
    cdp_src = (ZEN_TOOLS_DIR / "cdp_fallback.py").read_text(encoding="utf-8")
    lo_shim_p = ZEN_TOOLS_DIR.parent / "bin" / "libreoffice"
    if lo_shim_p.is_file():
        write_container_root_file(cname, "/usr/local/sbin/libreoffice", lo_shim_p.read_text(encoding="utf-8"), mode="0755")
    write_container_root_file(cname, "/usr/local/bin/zen-gui-helper", gui_src, mode="0755")
    write_container_root_file(cname, "/usr/local/bin/zen-cdp-fallback", cdp_src, mode="0755")
    subprocess.run(
        [
            "docker", "exec", "-u", "0", cname, "/bin/rm", "-f",
            "/usr/local/bin/zen-ctl", "/usr/local/bin/zen_ctl", "/usr/local/bin/domain_ctl",
            "/usr/local/sbin/zen-ctl", "/usr/local/sbin/zen_ctl", "/usr/local/sbin/domain_ctl",
        ],
        check=False, capture_output=True, timeout=10,
    )
    for alias in (
        "/usr/local/bin/zen-ctl", "/usr/local/bin/zen_ctl", "/usr/local/bin/domain_ctl",
        "/usr/local/sbin/zen-ctl", "/usr/local/sbin/zen_ctl", "/usr/local/sbin/domain_ctl",
    ):
        write_container_root_file(cname, alias, ZEN_CTL_DISPATCH_SHIM_SH, mode="0755")
    rc_wm = subprocess.run(["docker", "exec", cname, "test", "-x", "/usr/bin/wmctrl"], capture_output=True, check=False).returncode
    if rc_wm != 0:
        write_container_root_file(cname, "/usr/local/bin/wmctrl", WMCTRL_XDOTOOL_SHIM_PY.replace(":99", display), mode="0755")


def build_zen_tools(
    *,
    enable_dispatcher: bool = True,
    tier2_desktop: bool = True,
    enable_anchor: bool = True,
    anchor_mode: str = "lossless_pin_fact",
    enable_ask_user: bool = False,
    display: str = ":99",
) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "bash",
                "description": f"Execute a non-interactive bash command inside the container environment (HOME=/home/user, DISPLAY={display}).",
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
    ]
    if enable_dispatcher and tier2_desktop:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "domain_ctl",
                    "description": (
                        "Invoke Zen Dispatcher Tier-2 domain services: "
                        "`obs web://active`, `mut web://active '{...}'`, "
                        "`obs /path/file.xlsx`, `mut /path/file.xlsx '{\"op\":\"recalc\"}'`, "
                        "`obs display://active`, `gui live-apps`, `gui screenshot`, "
                        "`gui act <click|double_click|right_click|move|drag|type|press|hotkey|scroll> [--x X --y Y --text '...' --keys 'ctrl+s']`, "
                        "`gui gimp-batch '<script-fu>'`, "
                        "`subgoal web '<multi-step browser form/UI subgoal>'`, `subgoal gui '<multi-step X11 visual subgoal>'`, "
                        "`tx '{...}'`, `infeasible '<reason>'`."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {"command": {"type": "string"}},
                        "required": ["command"],
                    },
                },
            }
        )
    if enable_anchor and anchor_mode == "lossless_pin_fact":
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "pin_fact",
                        "description": "Pin a provenance-linked rule, entity value, user clarification, or target path in Anchor (`K_t`) so it is preserved verbatim across context compressions.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "key": {"type": "string", "description": "Short key name (e.g. `approved_budget_limit`, `target_output_path`)."},
                                "value": {"type": "string", "description": "Verified rule or value with source provenance."},
                            },
                            "required": ["key", "value"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "update_plan",
                        "description": "Save or update the markdown checklist of task requirements in Anchor (`P_t`), protected across context compressions.",
                        "parameters": {
                            "type": "object",
                            "properties": {"checklist": {"type": "string"}},
                            "required": ["checklist"],
                        },
                    },
                },
            ]
        )
    tools.append(
        {
            "type": "function",
            "function": {
                "name": "view_image",
                "description": "Render and visually inspect `display://active`, `web://active`, or any image/PDF/PPTX/DOCX/XLSX/SVG/HTML file as PNG image(s) with optional coordinate grid.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "target": {"type": "string"},
                        "first_page": {"type": "integer"},
                        "last_page": {"type": "integer"},
                        "grid": {"type": "boolean"},
                    },
                    "required": ["target"],
                },
            },
        }
    )
    if enable_ask_user:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "ask_user",
                    "description": "Ask the attached interactive user simulator a concise clarification question when private user preferences or missing facts are needed.",
                    "parameters": {
                        "type": "object",
                        "properties": {"question": {"type": "string"}},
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
            "-H", "User-Agent: Zen/1.0",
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
            suffix = "\n[Visual frame omitted for text-only fallback.]" if has_img else ""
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
    temperature: float = 0.08,
    timeout_s: float = 160.0,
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
            raise RuntimeError("sui-xiang.net endpoint is disabled; use TokenLink gateway.")
        url = f"{base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {active_creds['api_key']}",
            "Content-Type": "application/json",
            "User-Agent": "Zen/1.0",
        }
        eff_messages = _strip_images_from_messages(messages) if strip_imgs else messages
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
                wait_s = min(30.0, 2.0 * (1.4 ** min(attempt, 7)) + random.uniform(0.5, 2.5))
                time.sleep(wait_s)
                backoff_slept += wait_s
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
            "content": ("\n".join(txt_parts) + "\n[Earlier visual frame omitted by Anchor; call view_image again if needed.]").strip(),
        }


def prune_stale_tool_outputs(
    messages: list[dict[str, Any]],
    keep_recent_tool_msgs: int = 18,
    max_old_chars: int = 1200,
) -> None:
    tool_indices = [idx for idx, m in enumerate(messages) if m.get("role") == "tool" and isinstance(m.get("content"), str)]
    if len(tool_indices) <= keep_recent_tool_msgs:
        return
    for old_idx in tool_indices[:-keep_recent_tool_msgs]:
        c = messages[old_idx]["content"]
        if len(c) > max_old_chars and "[...stale output folded" not in c:
            half = max_old_chars // 2
            messages[old_idx]["content"] = (
                c[:half]
                + f"\n[...stale output folded ({len(c) - max_old_chars} chars omitted; re-query if needed)...]\n"
                + c[-half:]
            )


def _find_safe_cut_index(messages: list[dict[str, Any]], keep_tail: int = 26) -> int:
    cut = max(2, len(messages) - keep_tail)
    while cut < len(messages) - 4 and messages[cut].get("role") == "tool":
        cut += 1
    return cut


def compact_history_if_needed(
    messages: list[dict[str, Any]],
    last_prompt_tokens: int,
    plan_text: str,
    pinned_facts: dict[str, str],
    cname: str,
    *,
    anchor_mode: str = "lossless_pin_fact",
    creds: dict[str, str] | None = None,
    usage_acc: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    if last_prompt_tokens < 65000 and len(messages) < 72:
        return messages
    if len(messages) <= 30:
        return messages

    cut = _find_safe_cut_index(messages, keep_tail=26)

    if anchor_mode == "sliding_truncate":
        notice = {"role": "user", "content": "[Earlier conversation turns truncated due to context window limit.]"}
        return messages[:2] + [notice] + messages[cut:]

    if anchor_mode == "llm_summary" and creds is not None:
        old_blob = json.dumps(messages[2:cut], ensure_ascii=False)[:32000]
        summary_txt = "(older turns summarized)"
        try:
            s_resp, _ = call_chat_completions(
                creds=creds,
                messages=[
                    {"role": "system", "content": "Summarize key discovered paths, extracted facts, completed actions, and remaining steps concisely."},
                    {"role": "user", "content": old_blob},
                ],
                tools=[],
                max_tokens=1500,
                temperature=0.0,
                timeout_s=45.0,
            )
            if isinstance(usage_acc, dict):
                su = s_resp.get("usage") or {}
                spt, sct = int(su.get("prompt_tokens") or 0), int(su.get("completion_tokens") or 0)
                usage_acc["input_tokens"] = usage_acc.get("input_tokens", 0) + spt
                usage_acc["output_tokens"] = usage_acc.get("output_tokens", 0) + sct
                usage_acc["total_tokens"] = usage_acc.get("total_tokens", 0) + spt + sct
            summary_txt = str(((s_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or summary_txt)
        except Exception:
            pass
        recap = {"role": "user", "content": f"[LLM Context Compaction Summary]\n{summary_txt}\n\nContinue from the recent turns below."}
        return messages[:2] + [recap] + messages[cut:]

    # Default `lossless_pin_fact` Anchor compaction (`I_t = (K_t, P_t, F_t)` serialized verbatim without LLM rewriting)
    ws_summary = ""
    try:
        r = subprocess.run(
            ["docker", "exec", cname, "/bin/sh", "-c", "cat /home/user/.cache/zen/working_set.json 2>/dev/null || true"],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=5, check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            ws_summary = r.stdout.strip()[:2500]
    except Exception:
        pass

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
            bullet_lines.append("- Action: " + "; ".join(calls_desc))
        elif role == "assistant" and m.get("content"):
            bullet_lines.append("- Note: " + str(m["content"]).strip()[:180])
    compacted_digest = "\n".join(bullet_lines[-40:])
    facts_block = json.dumps(pinned_facts, ensure_ascii=False, indent=2) if pinned_facts else ""
    recap_msg = {
        "role": "user",
        "content": (
            "[Zen Anchor Lossless Context Compaction Recap]\n"
            + (f"Pinned Rules & Reconciled Facts (`K_t`, Verbatim):\n{facts_block}\n\n" if facts_block else "")
            + (f"Task Plan Checklist (`P_t`):\n{plan_text}\n\n" if plan_text else "")
            + (f"Modified Workspace Targets (`F_t`):\n{ws_summary}\n\n" if ws_summary else "")
            + f"Action Headers Digest (`N_dig=40`):\n{compacted_digest}\n\n"
            "Continue seamlessly from the recent turns below without repeating completed steps."
        ),
    }
    return messages[:2] + [recap_msg] + messages[cut:]


def _parse_zen_ctl_args(clean: str) -> list[str]:
    m = re.match(r"^(\S+)\s+(\S+)\s+([\s\S]+)$", clean)
    if m and m.group(1).lower() in {"obs", "observe", "inspect", "stat", "mut", "mutate", "edit"}:
        verb, target, rest = m.group(1), m.group(2), m.group(3).strip()
        candidate = rest[1:-1].strip() if (len(rest) >= 2 and rest[0] == "'" and rest[-1] == "'") else rest
        if candidate.startswith("{"):
            try:
                json.loads(candidate)
                return [verb, target, candidate]
            except Exception:
                pass
    if clean.lower().startswith("tx "):
        rest = clean[3:].strip()
        candidate = rest[1:-1].strip() if (len(rest) >= 2 and rest[0] == "'" and rest[-1] == "'") else rest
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


def exec_bash_in_container(
    cname: str,
    cmd: str,
    cwd: str,
    timeout_s: int,
    *,
    display: str = ":99",
    exec_user: str = "1000",
    paginate_chars: int = 12000,
) -> tuple[int, str]:
    if BLOCK_RE.search(cmd):
        return (
            126,
            "(exit_code=126) Access to external benchmark repositories or evaluators is strictly prohibited; inspect only local container state.",
        )
    eff_timeout = max(5, min(300, int(timeout_s or 90)))
    home_dir = "/root" if exec_user == "0" else "/home/user"
    env_flags = [
        "-e", f"HOME={home_dir}",
        "-e", f"DISPLAY={display}",
        "-e", "DEBIAN_FRONTEND=noninteractive",
        "-e", "PIP_NO_CACHE_DIR=1",
        "-e", "UV_NO_CACHE=1",
        "-e", "OMP_NUM_THREADS=2",
        "-e", "OPENBLAS_NUM_THREADS=2",
        "-e", "MKL_NUM_THREADS=2",
        "-e", "GIT_TERMINAL_PROMPT=0",
        "-e", "PAGER=cat",
        "-e", "MANPAGER=cat",
        "-e", "NO_PROXY=*",
        "-e", "no_proxy=*",
        "-e", "PYTHONUNBUFFERED=1",
        "-e", "PATH=/usr/local/sbin:/opt/zen-root/zen/bin:/opt/zen/bin:/opt/node/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
    ]
    if display == ":99":
        env_flags.extend([
            "-e", "XDG_RUNTIME_DIR=/run/user/1000",
            "-e", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock",
        ])
    try:
        proc = subprocess.run(
            ["docker", "exec", "-u", exec_user, "-w", cwd, *env_flags, cname, "/bin/bash", "-lc", cmd],
            stdin=subprocess.DEVNULL,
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
            combined = f"(exit_code={proc.returncode})"
        elif proc.returncode != 0:
            combined += f"\n(exit_code={proc.returncode})"
        return proc.returncode, _truncate_output(combined, max_chars=paginate_chars)
    except subprocess.TimeoutExpired:
        return 124, f"Command timed out after {eff_timeout}s (run GUI apps in headless batch mode or background with `&`)."


def _read_png_frame(cname: str, out_png: str, exec_user: str = "1000") -> tuple[list[tuple[str, str]], tuple[int, int]]:
    read_py = (
        "import base64, io, json, pathlib\n"
        "from PIL import Image\n"
        f"p = pathlib.Path({out_png!r})\n"
        "if not p.is_file():\n"
        "    print(json.dumps({'ok': False}))\n"
        "else:\n"
        "    with Image.open(p) as im:\n"
        "        ow, oh = im.size\n"
        "        rgb = im.convert('RGB')\n"
        "        if max(rgb.size) > 1600:\n"
        "            rgb.thumbnail((1600, 1600), Image.Resampling.LANCZOS)\n"
        "        buf = io.BytesIO()\n"
        "        rgb.save(buf, format='PNG', optimize=True)\n"
        "        print(json.dumps({'ok': True, 'w': ow, 'h': oh, 'b64': base64.b64encode(buf.getvalue()).decode()}))\n"
    )
    try:
        proc = subprocess.run(
            ["docker", "exec", "-u", exec_user, cname, "/usr/bin/python3", "-c", read_py],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=20, check=False,
        )
        if proc.returncode == 0 and (proc.stdout or "").strip():
            obj = json.loads(proc.stdout.strip().splitlines()[-1])
            if obj.get("ok") and obj.get("b64"):
                return [(Path(out_png).name, obj["b64"])], (int(obj.get("w") or 1920), int(obj.get("h") or 1080))
    except Exception:
        pass
    return [], (0, 0)


def exec_view_image_in_container(
    cname: str,
    target: str,
    first_page: int,
    last_page: int,
    step_idx: int,
    *,
    grid: bool = False,
    display: str = ":99",
    exec_user: str = "1000",
) -> tuple[str, list[tuple[str, str]]]:
    tgt = (target or "web://active").strip()
    if tgt == "display://active" or tgt.startswith("/tmp/_zen_screen"):
        out_png = "/tmp/_zen_screen_grid.png" if (tgt == "display://active" or not Path(tgt).suffix) else tgt
        if tgt == "display://active":
            gflag = "" if grid else "--no-grid"
            exec_bash_in_container(
                cname, f"/usr/bin/python3 /usr/local/bin/zen-gui-helper screenshot --out {shlex.quote(out_png)} {gflag}".strip(),
                "/tmp", 15, display=display, exec_user=exec_user,
            )
        frames, (ow, oh) = _read_png_frame(cname, out_png, exec_user=exec_user)
        if frames:
            return f"Captured live X11 screen `{out_png}` ({ow}x{oh} desktop coordinates on {display}).", frames

    if tgt == "web://active":
        rc_b, _ = exec_bash_in_container(cname, "test -S /run/agentos/browser.sock -o -S /run/zen/browser.sock", "/tmp", 5, display=display, exec_user=exec_user)
        if rc_b != 0 and Path("/usr/local/bin/zen-gui-helper").name:
            out_png = f"/tmp/_zen_web_screen_{step_idx}.png"
            gflag = "" if grid else "--no-grid"
            exec_bash_in_container(
                cname, f"/usr/bin/python3 /usr/local/bin/zen-gui-helper screenshot --out {shlex.quote(out_png)} {gflag}".strip(),
                "/tmp", 15, display=display, exec_user=exec_user,
            )
            frames, (ow, oh) = _read_png_frame(cname, out_png, exec_user=exec_user)
            if frames:
                return f"Captured active browser screen `{out_png}` ({ow}x{oh}).", frames

    fp = max(1, int(first_page or 1))
    lp = max(fp, min(fp + 2, int(last_page or (fp + 1))))
    guest_dir = f"/tmp/zen-view-{step_idx}"
    render_py = (
        "import base64, glob, io, json, os, shutil, subprocess, sys\n"
        "from PIL import Image, ImageDraw\n"
        f"target = {tgt!r}\n"
        f"out_dir = {guest_dir!r}\n"
        f"use_grid = {bool(grid)!r}\n"
        "shutil.rmtree(out_dir, ignore_errors=True)\n"
        "os.makedirs(out_dir, exist_ok=True)\n"
        "ctl = None\n"
        "for c in ('/opt/zen-root/zen/bin/zen-ctl', '/usr/local/bin/zen-ctl'):\n"
        "    if os.path.exists(c):\n"
        "        ctl = c\n"
        "        break\n"
        "if not ctl:\n"
        "    if os.path.isfile(target) and target.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.bmp')):\n"
        "        shutil.copy2(target, out_dir + '/frame.png')\n"
        "    else:\n"
        "        print(json.dumps({'ok': False, 'error': 'zen-ctl render not available'}))\n"
        "        sys.exit(0)\n"
        "else:\n"
        f"    cmd = [ctl, 'render', target, '--out', out_dir, '--dpi', '150', '--first-page', '{fp}', '--last-page', '{lp}']\n"
        "    if use_grid: cmd.append('--grid')\n"
        "    r = subprocess.run(cmd, text=True, capture_output=True)\n"
        "    if r.returncode != 0:\n"
        "        print(json.dumps({'ok': False, 'error': (r.stderr or r.stdout)[-800:]}))\n"
        "        sys.exit(0)\n"
        "pngs = sorted(glob.glob(out_dir + '/*.png'))[:3]\n"
        "frames = []\n"
        "for p in pngs:\n"
        "    with Image.open(p) as im:\n"
        "        orig_w, orig_h = im.size\n"
        "        im_rgb = im.convert('RGB')\n"
        "        if max(im_rgb.size) > 1560:\n"
        "            im_rgb.thumbnail((1560, 1560), Image.Resampling.LANCZOS)\n"
        "        buf = io.BytesIO()\n"
        "        im_rgb.save(buf, format='PNG', optimize=True)\n"
        "        frames.append({'name': os.path.basename(p), 'orig_size': [orig_w, orig_h], 'b64': base64.b64encode(buf.getvalue()).decode()})\n"
        "shutil.rmtree(out_dir, ignore_errors=True)\n"
        "print(json.dumps({'ok': True, 'frames': frames}))\n"
    )
    try:
        proc = subprocess.run(
            ["docker", "exec", "-u", exec_user, "-e", f"DISPLAY={display}", cname, "/usr/bin/python3", "-c", render_py],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=90, check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            if data.get("ok") and data.get("frames"):
                frames = data["frames"]
                desc = ", ".join(f"{f['name']} ({f['orig_size'][0]}x{f['orig_size'][1]})" for f in frames)
                return f"Rendered {len(frames)} frame(s) for `{tgt}`: {desc}.", [(f["name"], f["b64"]) for f in frames]
    except Exception:
        pass

    ext = Path(tgt).suffix.lower()
    if ext in {".pptx", ".docx", ".xlsx", ".odp", ".odt", ".ods", ".pdf"}:
        out_dir = f"/tmp/_zen_lo_img_{step_idx}"
        exec_bash_in_container(
            cname,
            f"mkdir -p {shlex.quote(out_dir)} && libreoffice -env:UserInstallation=file:///tmp/zen-lo-v-{step_idx} --headless --convert-to png --outdir {shlex.quote(out_dir)} {shlex.quote(tgt)} >/dev/null 2>&1; rm -rf /tmp/zen-lo-v-{step_idx}",
            "/tmp", 40, display=display, exec_user=exec_user,
        )
        rc_ls, png_list = exec_bash_in_container(cname, f"ls -1 {shlex.quote(out_dir)}/*.png 2>/dev/null | head -n 2", "/tmp", 8, display=display, exec_user=exec_user)
        if rc_ls == 0 and png_list.strip() and not png_list.strip().startswith("(exit_code"):
            out_frames: list[tuple[str, str]] = []
            for p_line in png_list.strip().splitlines()[:2]:
                frs, _ = _read_png_frame(cname, p_line.strip(), exec_user=exec_user)
                out_frames.extend(frs)
            if out_frames:
                return f"Rendered `{tgt}` via headless LibreOffice ({len(out_frames)} frame(s)).", out_frames
    return f"view_image could not render `{tgt}`; inspect structure directly.", []


def _run_dispatcher_subgoal(
    *,
    kind: str,
    subgoal: str,
    cname: str,
    cwd: str,
    display: str,
    exec_user: str,
    pinned_facts: dict[str, str],
    plan_text: str,
    inject_pinned_facts: bool,
    creds: dict[str, str],
    deadline: float,
    llm_semaphore: Any,
    usage_acc: dict[str, int],
) -> str:
    anchor_ctx = ""
    if inject_pinned_facts:
        if pinned_facts:
            anchor_ctx += "\n### Protected Anchor Rules & Facts (`K_t` — MUST obey exact values/emails/paths)\n" + json.dumps(pinned_facts, ensure_ascii=False, indent=2)[:2500]
        if plan_text:
            anchor_ctx += "\n### Current Task Plan (`P_t`)\n" + plan_text[:1200]

    if kind == "web":
        sub_tools = [
            {
                "type": "function",
                "function": {
                    "name": "web_ctl",
                    "description": "Invoke `domain_ctl` on `web://active` (e.g. `obs web://active`, `mut web://active '{\"action\":\"click\"|\"type\"|\"select\"|\"upload\"|\"eval\"|\"open\",\"ref\":\"el:N\",\"text\":\"...\"}'`) or run a Python/CDP DOM command.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "domain_ctl_cmd": {"type": "string"},
                            "bash_cmd": {"type": "string"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "subgoal_done",
                    "description": "Return a concise factual summary of completed web actions, verified submitted state, and active tab URL.",
                    "parameters": {"type": "object", "properties": {"report": {"type": "string"}}, "required": ["report"]},
                },
            },
        ]
        sys_p = (
            "You are Zen Dispatcher's `web` specialist operating the live authenticated browser (`web://active`, CDP `http://127.0.0.1:9222`).\n"
            "Complete the delegated browser subgoal accurately while obeying any attached `Protected Anchor Rules & Facts`.\n"
            "Perform UI interactions, file uploads, and form submissions through the live browser (`obs web://active` / `mut web://active`), verify submissions are saved (not left in draft), and call `subgoal_done`."
        )
        msgs: list[dict[str, Any]] = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": f"### Delegated Web Subgoal\n{subgoal}\n{anchor_ctx}"},
        ]
        report = "Web subgoal reached step cap."
        for _ in range(12):
            rem = deadline - time.monotonic()
            if rem <= 25.0:
                break
            resp, _ = call_chat_completions(
                creds=creds, messages=msgs, tools=sub_tools, max_tokens=4096, temperature=0.08,
                timeout_s=min(85.0, max(20.0, rem)), llm_semaphore=llm_semaphore,
            )
            u = resp.get("usage") or {}
            pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
            usage_acc["input_tokens"] += pt; usage_acc["output_tokens"] += ct; usage_acc["total_tokens"] += pt + ct; usage_acc["turns"] += 1
            cm = ((resp.get("choices") or [{}])[0].get("message") or {})
            c_s = str(cm.get("content") or "")
            tcs = cm.get("tool_calls") or []
            asst: dict[str, Any] = {"role": "assistant", "content": c_s}
            if cm.get("reasoning_content"):
                asst["reasoning_content"] = str(cm["reasoning_content"])
            if tcs:
                asst["tool_calls"] = tcs
            msgs.append(asst)
            if not tcs:
                report = c_s[:1500] or report
                break
            done_now = False
            for tc in tcs:
                cid = str(tc.get("id") or "sw1")
                fn = str((tc.get("function") or {}).get("name") or "")
                try:
                    pargs = json.loads((tc.get("function") or {}).get("arguments") or "{}")
                except Exception:
                    pargs = {}
                if fn == "subgoal_done":
                    report = str(pargs.get("report") or c_s)[:1500]
                    msgs.append({"role": "tool", "tool_call_id": cid, "content": "OK"})
                    done_now = True
                else:
                    usage_acc["tool_calls"] += 1
                    z_c = str(pargs.get("domain_ctl_cmd") or "").strip()
                    b_c = str(pargs.get("bash_cmd") or "").strip()
                    if z_c:
                        _, out_s = exec_bash_in_container(cname, f"/usr/local/bin/domain_ctl {z_c}", cwd, 55, display=display, exec_user=exec_user)
                    elif b_c:
                        _, out_s = exec_bash_in_container(cname, b_c, cwd, 55, display=display, exec_user=exec_user)
                    else:
                        _, out_s = exec_bash_in_container(cname, "/usr/local/bin/domain_ctl obs web://active", cwd, 35, display=display, exec_user=exec_user)
                    msgs.append({"role": "tool", "tool_call_id": cid, "content": out_s[:8000]})
            if done_now:
                break
        return report

    gui_tools = [
        {
            "type": "function",
            "function": {
                "name": "gui_act",
                "description": "Execute a GUI pointer/keyboard action via `zen-gui-helper act` (e.g. `click --x 420 --y 180`, `double_click --x 420 --y 180`, `drag --x 200 --y 200 --x2 500 --y2 400`, `type --text 'hello'`, `hotkey --keys 'ctrl+s'`) or supporting shell check; returns updated 100px coordinate-grid screenshot.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "act_args": {"type": "string"},
                        "bash_cmd": {"type": "string"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "subgoal_done",
                "description": "Return a concise factual summary of completed GUI state changes.",
                "parameters": {"type": "object", "properties": {"report": {"type": "string"}}, "required": ["report"]},
            },
        },
    ]
    sys_g = (
        f"You are Zen Dispatcher's `gui` specialist operating X11 `{display}` with 100px `(x,y)` coordinate-grid screenshots.\n"
        "Complete ONLY the delegated visual/dialog subgoal while obeying any attached `Protected Anchor Rules & Facts`, then call `subgoal_done`."
    )
    _, init_frames = exec_view_image_in_container(cname, "display://active", 1, 1, 700, grid=True, display=display, exec_user=exec_user)
    u0_blocks: list[dict[str, Any]] = [{"type": "text", "text": f"### Delegated GUI Subgoal\n{subgoal}\n{anchor_ctx}"}]
    for _, b64_0 in init_frames[:1]:
        u0_blocks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_0}"}})
    msgs = [{"role": "system", "content": sys_g}, {"role": "user", "content": u0_blocks}]
    report = "GUI subgoal reached step cap."
    for step_g in range(12):
        rem = deadline - time.monotonic()
        if rem <= 25.0:
            break
        prune_old_visual_frames(msgs, keep_recent_frames=2)
        resp, _ = call_chat_completions(
            creds=creds, messages=msgs, tools=gui_tools, max_tokens=3072, temperature=0.08,
            timeout_s=min(80.0, max(20.0, rem)), llm_semaphore=llm_semaphore,
        )
        u = resp.get("usage") or {}
        pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
        usage_acc["input_tokens"] += pt; usage_acc["output_tokens"] += ct; usage_acc["total_tokens"] += pt + ct; usage_acc["turns"] += 1
        cm = ((resp.get("choices") or [{}])[0].get("message") or {})
        c_s = str(cm.get("content") or "")
        tcs = cm.get("tool_calls") or []
        asst = {"role": "assistant", "content": c_s}
        if cm.get("reasoning_content"):
            asst["reasoning_content"] = str(cm["reasoning_content"])
        if tcs:
            asst["tool_calls"] = tcs
        msgs.append(asst)
        if not tcs:
            report = c_s[:1500] or report
            break
        done_now = False
        new_frames: list[tuple[str, str]] = []
        for tc in tcs:
            cid = str(tc.get("id") or f"sg_{step_g}")
            fn = str((tc.get("function") or {}).get("name") or "")
            try:
                pargs = json.loads((tc.get("function") or {}).get("arguments") or "{}")
            except Exception:
                pargs = {}
            if fn == "subgoal_done":
                report = str(pargs.get("report") or c_s)[:1500]
                msgs.append({"role": "tool", "tool_call_id": cid, "content": "OK"})
                done_now = True
            else:
                usage_acc["tool_calls"] += 1
                a_s = str(pargs.get("act_args") or "").strip()
                b_s = str(pargs.get("bash_cmd") or "").strip()
                if a_s:
                    _, out_s = exec_bash_in_container(cname, f"/usr/bin/python3 /usr/local/bin/zen-gui-helper act {a_s}", cwd, 35, display=display, exec_user=exec_user)
                elif b_s:
                    _, out_s = exec_bash_in_container(cname, b_s, cwd, 45, display=display, exec_user=exec_user)
                else:
                    out_s = "Captured refreshed screen."
                _, new_frames = exec_view_image_in_container(cname, "display://active", 1, 1, 710 + step_g, grid=True, display=display, exec_user=exec_user)
                msgs.append({"role": "tool", "tool_call_id": cid, "content": out_s[:3000]})
        if done_now:
            break
        if new_frames:
            msgs.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": "Updated 100px coordinate-grid X11 screen after GUI action:"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{new_frames[0][1]}"}},
                ],
            })
    return report


def run_stage_a_probe(cname: str, default_workdir: str = "/home/user", display: str = ":99") -> dict[str, Any]:
    try:
        proc = subprocess.run(
            ["docker", "exec", "-u", "0", "-w", default_workdir, "-e", f"DISPLAY={display}", cname, "/usr/bin/python3", "-c", CONTAINER_STAGE_A_PROBE_PY],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=25, check=False,
        )
        for ln in reversed((proc.stdout or "").splitlines()):
            if ln.startswith("__ZEN_PROBE_JSON__:"):
                return json.loads(ln[len("__ZEN_PROBE_JSON__:"):])
    except Exception:
        pass
    return {
        "hard_corruption_count": 0,
        "hard_corruptions": [],
        "advisory_warnings": [],
        "modified_files": [],
        "modified_paths_raw": [],
        "live_apps": {},
        "active_tabs": [],
    }


def save_out_of_workspace_snapshot(cname: str, paths: list[str], host_tar_path: Path) -> bool:
    targets = [p for p in paths if p.startswith(("/home/user/", "/workspace/", "/testbed/", "/app/"))][:50]
    if not targets:
        return False
    quoted = " ".join(shlex.quote(p) for p in targets)
    guest_tmp = "/tmp/.zen_tx/guard_snapshot.tar"
    try:
        r1 = subprocess.run(
            ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", f"mkdir -p /tmp/.zen_tx && tar -cf {guest_tmp} --ignore-failed-read {quoted} 2>/dev/null"],
            capture_output=True, timeout=35, check=False,
        )
        if r1.returncode != 0:
            subprocess.run(["docker", "exec", "-u", "0", cname, "rm", "-f", guest_tmp], capture_output=True, timeout=10, check=False)
            return False
        host_tar_path.parent.mkdir(parents=True, exist_ok=True)
        r2 = subprocess.run(["docker", "cp", f"{cname}:{guest_tmp}", str(host_tar_path)], capture_output=True, timeout=35, check=False)
        subprocess.run(["docker", "exec", "-u", "0", cname, "rm", "-f", guest_tmp], capture_output=True, timeout=10, check=False)
        return r2.returncode == 0 and host_tar_path.is_file() and host_tar_path.stat().st_size > 0
    except Exception:
        subprocess.run(["docker", "exec", "-u", "0", cname, "rm", "-f", guest_tmp], capture_output=True, timeout=10, check=False)
        return False


def restore_out_of_workspace_snapshot(cname: str, host_tar_path: Path) -> bool:
    if not host_tar_path.is_file() or host_tar_path.stat().st_size == 0:
        return False
    guest_tmp = "/tmp/.zen_tx/guard_snapshot.tar"
    try:
        subprocess.run(["docker", "exec", "-u", "0", cname, "mkdir", "-p", "/tmp/.zen_tx"], capture_output=True, timeout=10, check=False)
        r1 = subprocess.run(["docker", "cp", str(host_tar_path), f"{cname}:{guest_tmp}"], capture_output=True, timeout=35, check=False)
        if r1.returncode != 0:
            return False
        r2 = subprocess.run(
            ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", f"tar -xf {guest_tmp} -C / && rm -f {guest_tmp}"],
            capture_output=True, timeout=35, check=False,
        )
        return r2.returncode == 0
    except Exception:
        subprocess.run(["docker", "exec", "-u", "0", cname, "rm", "-f", guest_tmp], capture_output=True, timeout=10, check=False)
        return False


def _default_audit_reserve_s(timeout_s: int) -> int:
    if timeout_s <= 200:
        return 40
    if timeout_s <= 360:
        return 75
    if timeout_s <= 480:
        return 80
    if timeout_s <= 700:
        return 65
    if timeout_s <= 1100:
        return 140
    return 240


def _run_stage_b_review(
    *,
    cname: str,
    default_workdir: str,
    display: str,
    exec_user: str,
    prompt_text: str,
    pinned_facts: dict[str, str],
    plan_text: str,
    has_user_sim: bool,
    user_sim_hist_path: Path | None,
    pre_probe: dict[str, Any],
    actor_messages: list[dict[str, Any]],
    stage_b_mode: str,
    creds: dict[str, str],
    llm_semaphore: Any,
    usage_acc: dict[str, int],
    deadline: float,
    max_gate_steps: int = 4,
) -> dict[str, Any]:
    gate_tools = [
        {
            "type": "function",
            "function": {
                "name": "inspect_state",
                "description": "Execute a STRICTLY READ-ONLY shell/Python/SQLite/CDP command inside the container to verify persisted deliverables and raw source files (never mutate or delete files).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "cmd": {"type": "string"},
                        "cwd": {"type": "string"},
                    },
                    "required": ["cmd"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "view_deliverable",
                "description": "Render and visually inspect `display://active`, `web://active`, or any deliverable file path with optional coordinate grid.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "target": {"type": "string"},
                        "first_page": {"type": "integer"},
                        "last_page": {"type": "integer"},
                        "grid": {"type": "boolean"},
                    },
                    "required": ["target"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "gate_verdict",
                "description": "Submit the Stage-B verification verdict (`passed=true` ONLY when all explicit and source-document requirements are verified in persisted state; otherwise `passed=false` with `missing_checks` and `repair_directives`).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "passed": {"type": "boolean"},
                        "missing_checks": {"type": "array", "items": {"type": "string"}},
                        "repair_directives": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["passed"],
                },
            },
        },
    ]

    usim_sec = ""
    if has_user_sim and user_sim_hist_path and user_sim_hist_path.is_file():
        utxt = user_sim_hist_path.read_text(encoding="utf-8", errors="replace").strip()
        if utxt:
            usim_sec = f"### Authoritative User Clarification Transcript (`ask_user`)\n```jsonl\n{utxt[:2400]}\n```\n\n"

    facts_sec = (
        f"### Anchor Pinned Rules (`K_t` — cross-check against raw source documents/DOM)\n{json.dumps(pinned_facts, ensure_ascii=False, indent=2)[:2400]}\n\n"
        if pinned_facts else ""
    )
    plan_sec = f"### Anchor Plan (`P_t`)\n{plan_text[:1500]}\n\n" if plan_text else ""
    probe_sec = (
        "### Stage-A Automated Deliverable & Dual-State Probe (`W(s_t)`)\n"
        f"- `hard_corruptions`: {json.dumps(pre_probe.get('hard_corruptions') or [], ensure_ascii=False)}\n"
        f"- `advisory_warnings`: {json.dumps(pre_probe.get('advisory_warnings') or [], ensure_ascii=False)}\n"
        f"- `modified_files`: {json.dumps((pre_probe.get('modified_files') or [])[:30], ensure_ascii=False)}\n"
        f"- `active_browser_tabs`: {json.dumps((pre_probe.get('active_tabs') or [])[:8], ensure_ascii=False)}\n"
    )

    review_prompt = (
        f"{prompt_text[:6000]}\n\n{usim_sec}{facts_sec}{plan_sec}{probe_sec}\n"
        "Independently verify the real persisted deliverable(s) against every requirement using `inspect_state` (and `view_deliverable` if visual), then call `gate_verdict`."
    )

    if stage_b_mode == "same_context_actor_history":
        # Diagnostic ablation: review inside the actor's own execution history `h_t` (exposes self-claims)
        msgs = list(actor_messages) + [
            {
                "role": "user",
                "content": f"[Stage-B Self-Review Pass]\n{STAGE_B_CONSERVATIVE_AUDITOR_PROMPT.replace(':99', display)}\n\n{probe_sec}\nRun `inspect_state` / `view_deliverable` and call `gate_verdict`.",
            }
        ]
    else:
        # Default Narration-Blind Fresh Context: zero actor dialogue history `h_t`
        msgs = [
            {"role": "system", "content": STAGE_B_CONSERVATIVE_AUDITOR_PROMPT.replace(":99", display)},
            {"role": "user", "content": review_prompt},
        ]

    for step_idx in range(max_gate_steps):
        rem = deadline - time.monotonic()
        if rem <= 15.0:
            break
        prune_old_visual_frames(msgs, keep_recent_frames=2)
        force_verdict = (step_idx == max_gate_steps - 1) or (rem <= 28.0)
        active_tools = [gate_tools[2]] if force_verdict else gate_tools
        if force_verdict:
            msgs.append({"role": "user", "content": "[Final Verification Step: Call `gate_verdict` immediately now based on your read-only inspection.]"})

        try:
            resp, slp = call_chat_completions(
                creds=creds,
                messages=msgs,
                tools=active_tools,
                max_tokens=8192,
                temperature=0.0,
                timeout_s=min(75.0, max(18.0, rem)),
                llm_semaphore=llm_semaphore,
            )
            deadline += slp
        except Exception as exc:
            return {"passed": True, "missing_checks": [], "repair_directives": [], "note": f"stage_b_err:{exc}"}

        u = resp.get("usage") or {}
        pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
        rt = int((u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
        usage_acc["input_tokens"] += pt
        usage_acc["output_tokens"] += ct
        usage_acc["reasoning_tokens"] += rt
        usage_acc["total_tokens"] += int(u.get("total_tokens") or (pt + ct))
        usage_acc["calls"] += 1

        cm = ((resp.get("choices") or [{}])[0].get("message") or {})
        c_str = str(cm.get("content") or "")
        tcs = cm.get("tool_calls") or []
        asst: dict[str, Any] = {"role": "assistant", "content": c_str}
        if cm.get("reasoning_content"):
            asst["reasoning_content"] = str(cm["reasoning_content"])
        if tcs:
            asst["tool_calls"] = tcs
        msgs.append(asst)

        if not tcs:
            ok = not bool(re.search(r"\b(FAIL|MISSING|INCOMPLETE|FALSE)\b", c_str, flags=re.IGNORECASE))
            return {
                "passed": ok,
                "missing_checks": [] if ok else [c_str[:400]],
                "repair_directives": [] if ok else [c_str[:400]],
                "note": c_str[:400],
            }

        pending_vis: list[tuple[str, str]] = []
        for tc in tcs:
            cid = str(tc.get("id") or f"gv_{step_idx}")
            fn = str((tc.get("function") or {}).get("name") or "")
            try:
                pargs = json.loads((tc.get("function") or {}).get("arguments") or "{}")
            except Exception:
                pargs = {}
            if fn == "gate_verdict":
                passed = bool(pargs.get("passed", pargs.get("pass", True)))
                missing = [str(x) for x in (pargs.get("missing_checks") or [])[:6]]
                directives = [str(x) for x in (pargs.get("repair_directives") or [])[:6]]
                return {"passed": passed, "missing_checks": missing, "repair_directives": directives, "note": "; ".join(directives or missing)[:500]}
            elif fn == "inspect_state":
                cmd = str(pargs.get("cmd") or pargs.get("command") or "")
                cwd_s = str(pargs.get("cwd") or default_workdir)
                _, out_s = exec_bash_in_container(
                    cname, cmd, cwd_s, min(45, max(8, int(deadline - time.monotonic()))),
                    display=display, exec_user=exec_user, paginate_chars=8000,
                )
                msgs.append({"role": "tool", "tool_call_id": cid, "content": out_s})
            elif fn == "view_deliverable":
                tgt = str(pargs.get("target") or "web://active")
                fp = int(pargs.get("first_page") or 1)
                lp = int(pargs.get("last_page") or 2)
                use_grid = True if pargs.get("grid") is None else bool(pargs.get("grid"))
                msg_v, frs = exec_view_image_in_container(cname, tgt, fp, lp, 920 + step_idx, grid=use_grid, display=display, exec_user=exec_user)
                for fnm, b64_p in frs[:2]:
                    pending_vis.append((f"{tgt}:{fnm}", b64_p))
                msgs.append({"role": "tool", "tool_call_id": cid, "content": msg_v})
            else:
                msgs.append({"role": "tool", "tool_call_id": cid, "content": f"Unknown tool: {fn}"})

        if pending_vis:
            vb: list[dict[str, Any]] = [{"type": "text", "text": "Deliverable frame(s): " + ", ".join(k for k, _ in pending_vis)}]
            for _, b64_p in pending_vis[:2]:
                vb.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_p}"}})
            msgs.append({"role": "user", "content": vb})

    return {"passed": True, "missing_checks": [], "repair_directives": [], "note": "gate_step_cap"}


def run_zen_episode(
    *,
    container_name: str,
    prompt_text: str,
    creds: dict[str, str],
    task_out: Path | None = None,
    scratch_dir: Path | None = None,
    timeout_s: int = 600,
    default_workdir: str = "/home/user",
    display: str = ":99",
    exec_user: str = "1000",
    max_turns: int = 160,
    enable_dispatcher: bool = True,
    tier2_desktop: bool = True,
    subgoal_inject_pinned_facts: bool = True,
    enable_anchor: bool = True,
    anchor_mode: str = "lossless_pin_fact",
    enable_verifier: bool = True,
    verifier_stage_b_mode: str = "narration_blind_fresh_context",
    enable_snapshot_rollback: bool = True,
    max_repair_rounds: int = 2,
    enable_ask_user: bool = False,
    user_sim_hist_path: Path | None = None,
    infeasibility_token: str = "FAIL",
    llm_semaphore: Any = None,
) -> dict[str, Any]:
    """Execute one complete Zen episode (`Dispatcher · Anchor · Verifier`) inside `container_name`."""
    cname = container_name
    t0 = time.monotonic()
    total_deadline = t0 + float(timeout_s)
    reserve_s = _default_audit_reserve_s(timeout_s) if enable_verifier else 0
    exec_deadline = t0 + float(max(60, timeout_s - reserve_s)) if enable_verifier else total_deadline

    if not enable_anchor and anchor_mode == "lossless_pin_fact":
        anchor_mode = "sliding_truncate"

    if enable_dispatcher and tier2_desktop:
        provision_dispatcher_in_container(cname, display=display)

    recon_block = ""
    if enable_dispatcher:
        base_recon = run_phase0_recon(cname, default_workdir=default_workdir)
        gui_note = ""
        if tier2_desktop:
            rc_la, gui_raw = exec_bash_in_container(
                cname, "/usr/bin/python3 /usr/local/bin/zen-gui-helper live-apps",
                default_workdir, 8, display=display, exec_user=exec_user,
            )
            if rc_la == 0 and gui_raw.strip():
                try:
                    gobj = json.loads(gui_raw)
                    procs = gobj.get("running_gui_processes") or []
                    wins = (gobj.get("visible_windows") or "").strip()
                    lines = []
                    if procs:
                        p_desc = [
                            f"PID {p['pid']}: {p['cmd'][:80]}" + (f" [open: {', '.join(p['open_files'])}]" if p.get("open_files") else "")
                            for p in procs[:12]
                        ]
                        lines.append(f"Live GUI Processes on {gobj.get('display', display)}:\n  " + "\n  ".join(p_desc))
                    if wins:
                        lines.append("Visible X11 Windows:\n  " + "\n  ".join(wins.splitlines()[:12]))
                    if lines:
                        gui_note = "\n".join(lines)
                except Exception:
                    pass
        recon_txt = "\n\n".join(x for x in (base_recon.strip(), gui_note.strip()) if x)
        if recon_txt:
            recon_block = f"\n\n### [Initial Environment Reconnaissance]\n```\n{recon_txt}\n```"

    if enable_dispatcher and tier2_desktop:
        sys_prompt = ZEN_SYSTEM_PROMPT.replace(":99", display)
    elif enable_dispatcher:
        sys_prompt = (
            ZEN_BASE_CLI_SYSTEM_PROMPT.replace(":99", display)
            + "\n- **Context Anchoring**: Record discovered rules, file paths, and invariants via `pin_fact` and track steps via `update_plan` so they survive context compression intact."
        )
    else:
        sys_prompt = ZEN_BASE_CLI_SYSTEM_PROMPT.replace(":99", display)

    tools = build_zen_tools(
        enable_dispatcher=enable_dispatcher,
        tier2_desktop=tier2_desktop,
        enable_anchor=enable_anchor,
        anchor_mode=anchor_mode,
        enable_ask_user=enable_ask_user,
        display=display,
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": prompt_text + recon_block},
    ]

    stats: dict[str, Any] = {
        "agent": "zen",
        "model": creds.get("model", "hy4"),
        "ablation_config": {
            "enable_dispatcher": enable_dispatcher,
            "tier2_desktop": tier2_desktop,
            "subgoal_inject_pinned_facts": subgoal_inject_pinned_facts,
            "enable_anchor": enable_anchor,
            "anchor_mode": anchor_mode,
            "enable_verifier": enable_verifier,
            "verifier_stage_b_mode": verifier_stage_b_mode,
            "enable_snapshot_rollback": enable_snapshot_rollback,
        },
        "input_tokens": 0,
        "output_tokens": 0,
        "reasoning_tokens": 0,
        "total_tokens": 0,
        "auditor_input_tokens": 0,
        "auditor_output_tokens": 0,
        "auditor_total_tokens": 0,
        "subgoal_calls": 0,
        "auditor_verdict": "",
        "verify_rounds": 0,
        "verifier_turns": 0,
        "verifier_repairs": [],
        "rollback_count": 0,
        "rolled_back": False,
        "stage_a_alerts": [],
        "turns": 0,
        "tool_call_count": 0,
        "tool_names": [],
        "domain_ctl_calls": [],
        "bash_commands": [],
        "tool_error_count": 0,
        "tool_errors": [],
        "harness_warnings": [],
        "final_text": "",
        "infeasible_declared": False,
        "visual_renders": 0,
        "pinned_facts_count": 0,
        "peak_prompt_tokens": 0,
        "raw_output_chars": 0,
        "retained_output_chars": 0,
        "timed_out": False,
        "exit_code": 0,
    }

    def _append_notice(msgs_list: list[dict[str, Any]], notice: str) -> None:
        if msgs_list and msgs_list[-1].get("role") == "user":
            prev_c = msgs_list[-1].get("content")
            if isinstance(prev_c, list):
                prev_c.append({"type": "text", "text": "\n\n" + notice})
            else:
                msgs_list[-1]["content"] = str(prev_c or "") + "\n\n" + notice
        else:
            msgs_list.append({"role": "user", "content": notice})

    plan_text = ""
    pinned_facts: dict[str, str] = {}
    paginate_limit = 12000 if (enable_anchor and anchor_mode in {"lossless_pin_fact", "llm_summary"}) else 32000
    pre_compact_warned = False
    wall_warned = False
    last_prompt_tokens = 0
    repair_rounds_used = 0
    active_phase_deadline = exec_deadline
    in_repair_phase = False
    repair_turns_left = 0

    if task_out is not None:
        task_out.mkdir(parents=True, exist_ok=True)
    traj_f = (task_out / "zen_trajectory.jsonl").open("w", encoding="utf-8") if task_out is not None else None

    host_snap_tar: Path | None = None
    pre_repair_probe: dict[str, Any] | None = None

    try:
        turn_idx = 0
        while turn_idx < max_turns:
            rem_total = total_deadline - time.monotonic()
            if rem_total <= 8.0:
                stats["timed_out"] = True
                stats["exit_code"] = 124
                break

            rem_phase = active_phase_deadline - time.monotonic()
            reached_exec_cap = (not in_repair_phase) and (rem_phase <= 8.0 or turn_idx == max_turns - 1)

            if not reached_exec_cap:
                turn_idx += 1
                prune_old_visual_frames(messages, keep_recent_frames=3)
                if enable_anchor and anchor_mode == "lossless_pin_fact":
                    prune_stale_tool_outputs(messages, keep_recent_tool_msgs=18, max_old_chars=1200)

                comp_acc = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
                messages = compact_history_if_needed(
                    messages,
                    last_prompt_tokens,
                    plan_text,
                    pinned_facts,
                    cname,
                    anchor_mode=anchor_mode if enable_anchor else "sliding_truncate",
                    creds=creds,
                    usage_acc=comp_acc,
                )
                stats["input_tokens"] += comp_acc["input_tokens"]
                stats["output_tokens"] += comp_acc["output_tokens"]
                stats["total_tokens"] += comp_acc["total_tokens"]

                if (
                    enable_anchor
                    and anchor_mode == "lossless_pin_fact"
                    and not pre_compact_warned
                    and last_prompt_tokens >= 46000
                    and len(pinned_facts) == 0
                ):
                    pre_compact_warned = True
                    _append_notice(
                        messages,
                        "[Anchor Memory Notice: Context is approaching the 65K compression threshold with 0 pinned facts. "
                        "Call `pin_fact` and `update_plan` to protect extracted rules, IDs, and paths across compression.]",
                    )

                if not in_repair_phase and not wall_warned and rem_phase < 75.0 and (time.monotonic() - t0) > 40.0:
                    wall_warned = True
                    _append_notice(
                        messages,
                        f"[Execution Budget Notice: {int(rem_phase)}s left in primary execution phase. Commit deliverables to exact target paths, recalculate `.xlsx` caches, and submit open web forms.]",
                    )

                try:
                    resp, slept = call_chat_completions(
                        creds=creds,
                        messages=messages,
                        tools=tools,
                        max_tokens=16384,
                        temperature=0.08,
                        timeout_s=min(140.0, max(18.0, rem_phase if rem_phase > 18.0 else rem_total)),
                        llm_semaphore=llm_semaphore,
                    )
                    exec_deadline += slept
                    total_deadline += slept
                    active_phase_deadline += slept
                except Exception as exc:
                    stats["harness_warnings"].append(f"turn_{turn_idx}_llm_err: {exc}")
                    stats["exit_code"] = 1
                    break

                stats["turns"] += 1
                usage = resp.get("usage") or {}
                pt = int(usage.get("prompt_tokens") or 0)
                ct = int(usage.get("completion_tokens") or 0)
                rt = int((usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
                last_prompt_tokens = pt
                if pt > stats["peak_prompt_tokens"]:
                    stats["peak_prompt_tokens"] = pt
                stats["input_tokens"] += pt
                stats["output_tokens"] += ct
                stats["reasoning_tokens"] += rt
                stats["total_tokens"] += int(usage.get("total_tokens") or (pt + ct))

                choice_msg = (resp.get("choices") or [{}])[0].get("message") or {}
                content_str = str(choice_msg.get("content") or "")
                reasoning_str = str(choice_msg.get("reasoning_content") or "")
                tool_calls = choice_msg.get("tool_calls") or []

                if traj_f is not None:
                    traj_f.write(
                        json.dumps(
                            {"turn": turn_idx, "content": content_str, "tool_calls": tool_calls, "usage": usage},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    traj_f.flush()

                asst_entry: dict[str, Any] = {"role": "assistant", "content": content_str}
                if reasoning_str:
                    asst_entry["reasoning_content"] = reasoning_str
                if tool_calls:
                    asst_entry["tool_calls"] = tool_calls
                messages.append(asst_entry)

                if content_str.strip():
                    stats["final_text"] = content_str[:2500]
                    if re.match(r"^FAIL\b", content_str.strip()) or "[INFEASIBLE]" in content_str:
                        stats["infeasible_declared"] = True

                if tool_calls:
                    pending_visual_frames: list[tuple[str, str, str]] = []
                    for tc in tool_calls:
                        if (total_deadline - time.monotonic()) <= 6.0:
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
                            cmd_s = str(parsed_args.get("cmd") or parsed_args.get("command") or "")
                            if not cmd_s.strip():
                                messages.append({"role": "tool", "tool_call_id": tc_id, "content": "Error: missing `cmd` parameter."})
                                continue
                            cwd_s = str(parsed_args.get("cwd") or default_workdir)
                            to_s = int(parsed_args.get("timeout_s") or 90)
                            stats["bash_commands"].append(cmd_s[:300])
                            if re.search(r"\b(?:zen-ctl|zen_ctl|domain_ctl)\s+infeasible\b", cmd_s) or "[INFEASIBLE]" in cmd_s:
                                stats["infeasible_declared"] = True
                            rc, out_s = exec_bash_in_container(
                                cname, cmd_s, cwd_s,
                                min(to_s, max(5, int(total_deadline - time.monotonic()))),
                                display=display, exec_user=exec_user, paginate_chars=paginate_limit,
                            )
                            stats["retained_output_chars"] += len(out_s)
                            if rc != 0:
                                stats["tool_error_count"] += 1
                                stats["tool_errors"].append(out_s[:240])
                            messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_s})

                        elif fn_name in {"domain_ctl", "zen_ctl"}:
                            z_cmd = str(parsed_args.get("command") or parsed_args.get("cmd") or "").strip()
                            for pfx in ("domain_ctl ", "zen-ctl ", "zen_ctl "):
                                if z_cmd.startswith(pfx):
                                    z_cmd = z_cmd[len(pfx):].strip()
                            z_toks = _parse_zen_ctl_args(z_cmd) if z_cmd else ["discover"]
                            if not z_toks:
                                z_toks = ["discover"]

                            if z_toks[0].lower() == "subgoal" and len(z_toks) >= 3 and z_toks[1].lower() in {"web", "gui"}:
                                sg_kind = z_toks[1].lower()
                                sg_goal = " ".join(z_toks[2:])
                                stats["subgoal_calls"] += 1
                                stats["domain_ctl_calls"].append(f"domain_ctl subgoal {sg_kind}")
                                sg_acc = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "turns": 0, "tool_calls": 0}
                                sg_rep = _run_dispatcher_subgoal(
                                    kind=sg_kind,
                                    subgoal=sg_goal,
                                    cname=cname,
                                    cwd=default_workdir,
                                    display=display,
                                    exec_user=exec_user,
                                    pinned_facts=pinned_facts,
                                    plan_text=plan_text,
                                    inject_pinned_facts=subgoal_inject_pinned_facts,
                                    creds=creds,
                                    deadline=active_phase_deadline,
                                    llm_semaphore=llm_semaphore,
                                    usage_acc=sg_acc,
                                )
                                stats["input_tokens"] += sg_acc["input_tokens"]
                                stats["output_tokens"] += sg_acc["output_tokens"]
                                stats["total_tokens"] += sg_acc["total_tokens"]
                                stats["tool_call_count"] += sg_acc["tool_calls"]
                                messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"[Dispatcher `{sg_kind}` Subgoal Report]:\n{sg_rep}"})
                                continue

                            if z_toks[0].lower() == "infeasible":
                                stats["infeasible_declared"] = True
                            stats["domain_ctl_calls"].append(f"domain_ctl {z_toks[0]}")
                            if z_toks[0].lower() == "gui":
                                g_args = " ".join(shlex.quote(t) for t in z_toks[1:])
                                rc, out_s = exec_bash_in_container(
                                    cname, f"/usr/bin/python3 /usr/local/bin/zen-gui-helper {g_args}",
                                    default_workdir, 60, display=display, exec_user=exec_user, paginate_chars=paginate_limit,
                                )
                            else:
                                q_args = " ".join(shlex.quote(t) for t in z_toks)
                                rc, out_s = exec_bash_in_container(
                                    cname, f"/usr/local/bin/domain_ctl {q_args}",
                                    default_workdir, 75, display=display, exec_user=exec_user, paginate_chars=paginate_limit,
                                )
                            stats["retained_output_chars"] += len(out_s)
                            if rc != 0:
                                stats["tool_error_count"] += 1
                                stats["tool_errors"].append(out_s[:240])
                            messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_s})

                        elif fn_name == "view_image":
                            tgt = str(parsed_args.get("target") or "web://active")
                            fp = int(parsed_args.get("first_page") or 1)
                            lp = int(parsed_args.get("last_page") or 2)
                            use_grid = bool(parsed_args.get("grid") or False)
                            stats["domain_ctl_calls"].append("domain_ctl render")
                            stats["visual_renders"] += 1
                            msg_s, b64_frames = exec_view_image_in_container(
                                cname, tgt, fp, lp, stats["tool_call_count"],
                                grid=use_grid, display=display, exec_user=exec_user,
                            )
                            if not b64_frames:
                                stats["tool_error_count"] += 1
                            else:
                                for fname, b64_png in b64_frames:
                                    pending_visual_frames.append((tgt, fname, b64_png))
                            messages.append({"role": "tool", "tool_call_id": tc_id, "content": msg_s})

                        elif fn_name == "update_plan":
                            plan_text = str(parsed_args.get("checklist") or "").strip()[:4500]
                            subprocess.run(
                                ["docker", "exec", "-i", "-u", exec_user, cname, "/bin/sh", "-c", "mkdir -p ~/.cache/zen && cat > ~/.cache/zen/plan.md"],
                                input=plan_text + "\n", text=True, check=False, timeout=10,
                            )
                            messages.append({"role": "tool", "tool_call_id": tc_id, "content": "Checklist updated in Anchor (`P_t`)."})

                        elif fn_name == "pin_fact":
                            k_s = str(parsed_args.get("key") or "").strip()[:120]
                            v_s = str(parsed_args.get("value") or "").strip()[:2200]
                            if k_s:
                                pinned_facts[k_s] = v_s
                                stats["pinned_facts_count"] = len(pinned_facts)
                                if enable_dispatcher and tier2_desktop:
                                    exec_bash_in_container(cname, f"/usr/local/bin/domain_ctl pin-fact {shlex.quote(k_s)} {shlex.quote(v_s)}", default_workdir, 10, display=display, exec_user=exec_user)
                            messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"Pinned `{k_s}` in Anchor (`K_t`, {len(pinned_facts)} total)."})

                        elif fn_name == "ask_user":
                            q_s = str(parsed_args.get("question") or "").strip()
                            stats["domain_ctl_calls"].append("domain_ctl user-ask")
                            if enable_ask_user:
                                _, out_s = exec_bash_in_container(
                                    cname,
                                    f"if [ -x /usr/local/bin/ask_user ]; then /usr/local/bin/ask_user {shlex.quote(q_s)}; else /opt/zen-root/zen/bin/zen-ctl user-ask {shlex.quote(q_s)}; fi",
                                    default_workdir, 95, display=display, exec_user=exec_user,
                                )
                            else:
                                out_s = "No interactive user simulator channel is attached."
                            messages.append({"role": "tool", "tool_call_id": tc_id, "content": out_s})

                        else:
                            stats["tool_error_count"] += 1
                            messages.append({"role": "tool", "tool_call_id": tc_id, "content": f"Unknown tool: {fn_name}"})

                    if pending_visual_frames:
                        c_blocks: list[dict[str, Any]] = [
                            {"type": "text", "text": "Visual inspection frame(s): " + ", ".join(f"{t} ({fn})" for t, fn, _ in pending_visual_frames)}
                        ]
                        for _, _, b64_png in pending_visual_frames[:3]:
                            c_blocks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_png}"}})
                        messages.append({"role": "user", "content": c_blocks})

                    if in_repair_phase:
                        repair_turns_left -= 1
                        if repair_turns_left > 0 and (total_deadline - time.monotonic()) > 25.0:
                            continue
                    else:
                        continue

            # === Actor signaled completion (`tool_calls == []`), finished a repair round, or reached reserved audit window ===
            if not enable_verifier or stats["infeasible_declared"]:
                break

            if enable_dispatcher and tier2_desktop:
                exec_bash_in_container(
                    cname,
                    "if [ -S /run/agentos/browser.sock ] || pgrep -f 'chrome|chromium' >/dev/null 2>&1; then /usr/local/bin/domain_ctl mut web://active '{\"op\":\"flush\"}' >/dev/null 2>&1 || true; fi",
                    default_workdir, 12, display=display, exec_user=exec_user,
                )

            cur_probe = run_stage_a_probe(cname, default_workdir=default_workdir, display=display)
            if cur_probe.get("hard_corruptions"):
                for hc in cur_probe["hard_corruptions"]:
                    if hc not in stats["stage_a_alerts"]:
                        stats["stage_a_alerts"].append(hc)

            # Check rollback guard if we just completed a repair round
            if in_repair_phase and enable_snapshot_rollback and host_snap_tar is not None and pre_repair_probe is not None:
                if should_rollback_snapshot(pre_repair_probe, cur_probe):
                    if restore_out_of_workspace_snapshot(cname, host_snap_tar):
                        stats["rollback_count"] += 1
                        stats["rolled_back"] = True
                        cur_probe = pre_repair_probe
                host_snap_tar.unlink(missing_ok=True)
                host_snap_tar = None
                pre_repair_probe = None

            rem_ver = total_deadline - time.monotonic()
            if repair_rounds_used >= max_repair_rounds or rem_ver <= 25.0 or stats["tool_call_count"] == 0:
                break

            aud_acc = {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0, "total_tokens": 0, "calls": 0}
            sb_res = _run_stage_b_review(
                cname=cname,
                default_workdir=default_workdir,
                display=display,
                exec_user=exec_user,
                prompt_text=prompt_text,
                pinned_facts=pinned_facts,
                plan_text=plan_text,
                has_user_sim=enable_ask_user,
                user_sim_hist_path=user_sim_hist_path,
                pre_probe=cur_probe,
                actor_messages=messages,
                stage_b_mode=verifier_stage_b_mode,
                creds=creds,
                llm_semaphore=llm_semaphore,
                usage_acc=aud_acc,
                deadline=min(total_deadline, time.monotonic() + min(140.0, rem_ver * 0.60)),
                max_gate_steps=5,
            )
            stats["auditor_input_tokens"] += aud_acc["input_tokens"]
            stats["auditor_output_tokens"] += aud_acc["output_tokens"]
            stats["auditor_total_tokens"] += aud_acc["total_tokens"]
            stats["input_tokens"] += aud_acc["input_tokens"]
            stats["output_tokens"] += aud_acc["output_tokens"]
            stats["reasoning_tokens"] += aud_acc["reasoning_tokens"]
            stats["total_tokens"] += aud_acc["total_tokens"]
            stats["verifier_turns"] += aud_acc["calls"]
            stats["verify_rounds"] += 1
            stats["auditor_verdict"] = json.dumps(sb_res, ensure_ascii=False)[:800]

            uncached_xlsx = any("uncached_xlsx_formulas:" in w for w in (cur_probe.get("advisory_warnings") or []))
            has_stage_a_blockers = bool(cur_probe.get("hard_corruptions") or uncached_xlsx)
            if sb_res.get("passed") and not has_stage_a_blockers:
                break

            rem_for_repair = total_deadline - time.monotonic()
            if rem_for_repair <= 22.0 or turn_idx >= max_turns:
                break

            # Archive out-of-workspace snapshot before repair round
            if enable_snapshot_rollback:
                snap_root = (scratch_dir / "zen_tx") if scratch_dir is not None else Path(tempfile.gettempdir())
                snap_root.mkdir(parents=True, exist_ok=True)
                cand_tar = snap_root / f"zen_tx_{cname}_{repair_rounds_used}.tar"
                if save_out_of_workspace_snapshot(cname, cur_probe.get("modified_paths_raw") or [], cand_tar):
                    host_snap_tar = cand_tar
                    pre_repair_probe = cur_probe

            repair_rounds_used += 1
            in_repair_phase = True
            repair_turns_left = 6
            active_phase_deadline = total_deadline

            directives = list(sb_res.get("repair_directives") or sb_res.get("missing_checks") or [])
            stats["verifier_repairs"].extend(directives[:4])
            stage_a_msg = ""
            if cur_probe.get("hard_corruptions") or cur_probe.get("advisory_warnings"):
                stage_a_msg = (
                    "Stage-A Structural/Dual-State Findings (`E_A`):\n- "
                    + "\n- ".join([*(cur_probe.get("hard_corruptions") or []), *(cur_probe.get("advisory_warnings") or [])])
                    + "\n\n"
                )
            stage_b_msg = ("Stage-B Unmet Requirements (`E_B`):\n- " + "\n- ".join(directives) + "\n\n") if directives else ""
            _append_notice(
                messages,
                f"[Zen Verifier Pre-Submission Review — Repair Round {repair_rounds_used}/{max_repair_rounds}]\n"
                f"{stage_a_msg}{stage_b_msg}"
                "Apply surgical in-place fixes for the specific items above while preserving all already-correct deliverables and template styles, then reply concisely with no tool calls.",
            )

        if enable_dispatcher and tier2_desktop:
            exec_bash_in_container(
                cname,
                "if [ -S /run/agentos/browser.sock ] || pgrep -f 'chrome|chromium' >/dev/null 2>&1; then /usr/local/bin/domain_ctl mut web://active '{\"op\":\"flush\"}' >/dev/null 2>&1 || true; fi",
                default_workdir, 12, display=display, exec_user=exec_user,
            )
            _, out_inf = exec_bash_in_container(
                cname, "test -s /home/user/.cache/zen/infeasible.json -o -s /tmp/zen_infeasible.json && echo ZEN_INF_YES || true",
                default_workdir, 8, display=display, exec_user=exec_user,
            )
            if "ZEN_INF_YES" in (out_inf or ""):
                stats["infeasible_declared"] = True

        if stats["infeasible_declared"]:
            pfx = "[INFEASIBLE]" if infeasibility_token == "[INFEASIBLE]" else "FAIL"
            if not re.match(r"^(?:FAIL|\[INFEASIBLE\])\b", stats["final_text"].strip()):
                stats["final_text"] = (f"{pfx}\n" + stats["final_text"]).strip()[:2500]
    finally:
        if traj_f is not None:
            traj_f.close()
        if host_snap_tar is not None:
            host_snap_tar.unlink(missing_ok=True)

    stats["wall_time_s"] = round(time.monotonic() - t0, 2)
    stats["pinned_facts"] = pinned_facts
    stats["plan_text"] = plan_text
    return stats


def run_zen_agent_in_container(
    *,
    cname: str,
    prompt_text: str,
    creds: dict[str, str],
    task_out: Path | None = None,
    timeout_s: int = 600,
    default_workdir: str = "/home/user",
    max_turns: int = 160,
    enable_ask_user: bool = False,
    **kwargs: Any,
) -> dict[str, Any]:
    """Compatibility wrapper forwarding to unified `run_zen_episode`."""
    return run_zen_episode(
        container_name=cname,
        prompt_text=prompt_text,
        creds=creds,
        task_out=task_out,
        timeout_s=timeout_s,
        default_workdir=default_workdir,
        max_turns=max_turns,
        enable_ask_user=enable_ask_user,
        **{
            k: v
            for k, v in kwargs.items()
            if k
            in {
                "scratch_dir", "display", "exec_user", "enable_dispatcher", "tier2_desktop",
                "subgoal_inject_pinned_facts", "enable_anchor", "anchor_mode", "enable_verifier",
                "verifier_stage_b_mode", "enable_snapshot_rollback", "max_repair_rounds",
                "user_sim_hist_path", "infeasibility_token", "llm_semaphore",
            }
        },
    )
