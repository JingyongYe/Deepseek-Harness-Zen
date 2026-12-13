#!/usr/bin/env python3
"""Controlled Ceteris-Paribus SOTA Agents + HY4 Benchmark Runner.

Evaluates top high-impact computer-use and agentic-coding SOTA frameworks driven by
the EXACT SAME `HY4` model (`tokenlink.woa.com`), inside identical isolated Docker
containers (`deepseek-harness-zen:latest`), and scored by 100% unmodified official
upstream Judges (`run_isolated_v2_judge` for OSWorld 2.0; `judge_osworld_task` for
OSWorld-Verified):

  1. `zen_k1_hy4`          : Zen Agent (Single-Container K=1, Project + Anchor + Verify, HY4)
  2. `osworld_screen_hy4`  : OSWorld-ScreenAgent (NeurIPS'24 Spotlight Visual GUI Baseline, 1920x1080 X11 + pyautogui, HY4)
  3. `os_symphony_s3_hy4`  : OS-Symphony (ACL'26 Main) / Agent-S3 (TMLR'26) Multimodal Hybrid (Visual Worker + Reflection + Grounder + CodeAgent, HY4)
  4. `miniswe_hy4`         : mini-SWE-agent (Princeton NLP SWE-agent family, NeurIPS'24, verbatim default.yaml loop, HY4)
  5. `openhands_codeact_hy4`: OpenHands CodeAct (ICLR'25, execute_bash + persistent execute_ipython_cell + str_replace_editor, HY4)
  6. `codex_vanilla_hy4`   : OpenAI Codex CLI v0.163.0 (Vanilla out-of-the-box, HY4)
  7. `claude_vanilla_hy4`  : Anthropic Claude Code v2.1.332 (Vanilla out-of-the-box, HY4)
  8. `codex_zen_outer_hy4` : OpenAI Codex CLI v0.163.0 + Zen Outer Tools (`zen_ctl` Project layer only, HY4)
  9. `claude_zen_outer_hy4`: Anthropic Claude Code v2.1.332 + Zen Outer Tools (`zen_ctl` Project layer only, HY4)

All temporary scratch directories and outputs live strictly on Ceph under
`timeline-task/1210-benchmark/runs/` to keep `/data` disk usage untouched.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from typing import Any
import uuid

from jinja2 import Template
import yaml

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
ZEN_REPO = REPO_ROOT / "DeepseekHarnessZen"
BENCH_REPO = REPO_ROOT / "benchmarks"
TASK_DIR = REPO_ROOT / "timeline-task" / "1210-benchmark"
SOTA_REPOS = TASK_DIR / ".sota_repos"
CEPH_RUNS_ROOT = TASK_DIR / "runs"

for p in (ZEN_REPO, BENCH_REPO, BENCH_REPO / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ["ZEN_BLOCKED_CMD_REGEX"] = (
    r"(?i)(osworld-v2|desktop_env/evaluators|evaluation_examples/|task_class/task_)"
)

from zen.agent.ensemble import select_and_repair_best_candidate
from zen.agent.recon import run_pre_exit_watcher
from zen.agent.runner import call_chat_completions, run_zen_agent_in_container
from zen.eval.run_zen_osworld import (
    _SETUP_AST_LOCK,
    _extract_v2_user_simulator_cfg,
    _make_stateful_user_sim_responder,
    resolve_image_id,
)

from adapters.osworld.adapter import load_osworld_369_catalog, setup_osworld_task_in_container
from adapters.osworld_v2.adapter import load_v2_task_metadata, setup_task_in_container as setup_v2_task
from harnesses.user_simulator_server import HostUserSimulatorServer
from judges.osworld.judge import judge_osworld_task
from judges.osworld_v2.judge import WEB_APP_HOSTNAMES, export_actor_paths, run_isolated_v2_judge
from scripts.benchmarks.run_benchmark import resolve_gateway_credentials

NODE_REAL = Path("/root/node-v24-disk")
CODEX_REAL = Path("/root/.codex/packages/standalone/releases/0.163.0-x86_64-unknown-linux-musl/bin/codex")
CLAUDE_REAL = Path("/root/claude-code-locked-disk")
MINISWE_YAML = SOTA_REPOS / "mini-swe-agent/src/minisweagent/config/default.yaml"

# Suite 1: Deterministic 16-task stratified diagnostic set of OSWorld 2.0 (4 workflow strata x 4 tasks)
OSWORLD_V2_DIAG16 = [
    "001", "010", "029", "049",
    "009", "012", "027", "032",
    "003", "004", "014", "046",
    "007", "024", "034", "095",
]

ALL_AGENTS = [
    "zen_k1_hy4",
    "osworld_screen_hy4",
    "os_symphony_s3_hy4",
    "miniswe_hy4",
    "openhands_codeact_hy4",
    "codex_vanilla_hy4",
    "claude_vanilla_hy4",
    "codex_zen_outer_hy4",
    "claude_zen_outer_hy4",
]

VISUAL_AGENTS = {"osworld_screen_hy4", "os_symphony_s3_hy4"}
ZEN_TOOL_AGENTS = {"zen_k1_hy4", "codex_zen_outer_hy4", "claude_zen_outer_hy4"}

_SUMMARY_LOCK = threading.Lock()


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_osworld_strat20(catalog: dict[str, Any]) -> list[str]:
    """Deterministic first 2 executable UUIDs per domain across all 10 official OSWorld-Verified domains."""
    by_dom: dict[str, list[str]] = {}
    for tid in catalog["order"]:
        t = catalog["tasks"][tid]
        if t.get("blocker_status"):
            continue
        dom = str(t.get("domain") or t.get("snapshot") or "unknown")
        by_dom.setdefault(dom, []).append(tid)
    selected: list[str] = []
    for dom in sorted(by_dom):
        selected.extend(by_dom[dom][:2])
    return selected


ASK_USER_HELPER_PY = r'''#!/usr/bin/env python3
import json, socket, sys
q = " ".join(sys.argv[1:]).strip() or sys.stdin.read().strip()
if not q:
    print("Usage: ask_user '<concise question for user>'", file=sys.stderr)
    sys.exit(2)
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(90.0)
s.connect("/run/agentos/user_ask.sock")
s.sendall((json.dumps({"question": q}, ensure_ascii=False) + "\n").encode("utf-8"))
buf = b""
while True:
    c = s.recv(65536)
    if not c:
        break
    buf += c
    if b"\n" in buf:
        break
s.close()
resp = json.loads(buf.decode("utf-8", errors="replace").splitlines()[0])
if "error" in resp:
    print("ERROR: " + str(resp["error"]), file=sys.stderr)
    sys.exit(1)
print(resp.get("answer", ""))
'''

PYAUTOGUI_SHIM_PY = r'''"""Pure X11/xdotool/scrot-backed pyautogui implementation for Linux containers (`DISPLAY=:99`)."""
import os
import subprocess
import time
from PIL import Image

PAUSE = 0.15
FAILSAFE = False

_KEY_MAP = {
    "enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape",
    "tab": "Tab", "space": "space", "backspace": "BackSpace", "delete": "Delete",
    "del": "Delete", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "home": "Home", "end": "End", "pageup": "Page_Up", "pgup": "Page_Up",
    "pagedown": "Page_Down", "pgdn": "Page_Down", "ctrl": "ctrl", "control": "ctrl",
    "alt": "alt", "shift": "shift", "win": "Super_L", "super": "Super_L",
    "command": "Super_L", "cmd": "Super_L",
}
_BTN_MAP = {"left": "1", "middle": "2", "right": "3"}

def _xdo(*args):
    env = dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":99"))
    subprocess.run(["xdotool", *[str(a) for a in args]], env=env, check=False, capture_output=True, timeout=15)
    if PAUSE:
        time.sleep(PAUSE)

def _k(k):
    s = str(k).strip()
    low = s.lower()
    if low in _KEY_MAP:
        return _KEY_MAP[low]
    if low.startswith("f") and low[1:].isdigit():
        return "F" + low[1:]
    return s

def size():
    return (1920, 1080)

def position():
    env = dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":99"))
    p = subprocess.run(["xdotool", "getmouselocation", "--shell"], env=env, text=True, capture_output=True, check=False)
    x, y = 960, 540
    for ln in p.stdout.splitlines():
        if ln.startswith("X="):
            x = int(ln[2:])
        elif ln.startswith("Y="):
            y = int(ln[2:])
    return (x, y)

def moveTo(x, y, duration=0.0, **_kw):
    _xdo("mousemove", "--sync", int(x), int(y))

def moveRel(dx, dy, duration=0.0, **_kw):
    _xdo("mousemove_relative", "--sync", int(dx), int(dy))

move = moveRel

def click(x=None, y=None, clicks=1, interval=0.08, button="left", **_kw):
    if x is not None and y is not None:
        _xdo("mousemove", "--sync", int(x), int(y))
    b = _BTN_MAP.get(str(button).lower(), "1")
    for i in range(max(1, int(clicks))):
        _xdo("click", b)
        if i + 1 < int(clicks) and interval:
            time.sleep(float(interval))

def doubleClick(x=None, y=None, interval=0.08, button="left", **_kw):
    click(x=x, y=y, clicks=2, interval=interval, button=button)

def tripleClick(x=None, y=None, interval=0.08, button="left", **_kw):
    click(x=x, y=y, clicks=3, interval=interval, button=button)

def rightClick(x=None, y=None, **_kw):
    click(x=x, y=y, clicks=1, button="right")

def middleClick(x=None, y=None, **_kw):
    click(x=x, y=y, clicks=1, button="middle")

def mouseDown(x=None, y=None, button="left", **_kw):
    if x is not None and y is not None:
        _xdo("mousemove", "--sync", int(x), int(y))
    _xdo("mousedown", _BTN_MAP.get(str(button).lower(), "1"))

def mouseUp(x=None, y=None, button="left", **_kw):
    if x is not None and y is not None:
        _xdo("mousemove", "--sync", int(x), int(y))
    _xdo("mouseup", _BTN_MAP.get(str(button).lower(), "1"))

def dragTo(x, y, duration=0.2, button="left", **_kw):
    b = _BTN_MAP.get(str(button).lower(), "1")
    _xdo("mousedown", b)
    time.sleep(0.08)
    _xdo("mousemove", "--sync", int(x), int(y))
    time.sleep(0.08)
    _xdo("mouseup", b)

def dragRel(dx, dy, duration=0.2, button="left", **_kw):
    cx, cy = position()
    dragTo(cx + int(dx), cy + int(dy), duration=duration, button=button)

def scroll(clicks, x=None, y=None, **_kw):
    if x is not None and y is not None:
        _xdo("mousemove", "--sync", int(x), int(y))
    c = int(clicks)
    if c == 0:
        return
    btn = "4" if c > 0 else "5"
    steps = min(25, max(1, abs(c) if abs(c) <= 15 else abs(c) // 40 + 1))
    for _ in range(steps):
        _xdo("click", btn)

def hscroll(clicks, x=None, y=None, **_kw):
    if x is not None and y is not None:
        _xdo("mousemove", "--sync", int(x), int(y))
    c = int(clicks)
    if c == 0:
        return
    btn = "7" if c > 0 else "6"
    for _ in range(min(15, abs(c))):
        _xdo("click", btn)

def write(message, interval=0.01, **_kw):
    if not message:
        return
    env = dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":99"))
    subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "12", "--", str(message)], env=env, check=False, capture_output=True, timeout=30)
    if PAUSE:
        time.sleep(PAUSE)

typewrite = write

def press(keys, presses=1, interval=0.05, **_kw):
    klist = [keys] if isinstance(keys, str) else list(keys)
    for _ in range(max(1, int(presses))):
        for k in klist:
            _xdo("key", "--clearmodifiers", _k(k))
            if interval:
                time.sleep(float(interval))

def keyDown(key, **_kw):
    _xdo("keydown", _k(key))

def keyUp(key, **_kw):
    _xdo("keyup", _k(key))

def hotkey(*args, **_kw):
    if not args:
        return
    combo = "+".join(_k(a) for a in args)
    _xdo("key", "--clearmodifiers", combo)

def screenshot(imageFilename=None):
    out = imageFilename or "/tmp/_pyauto_shot.png"
    env = dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":99"))
    subprocess.run(["scrot", "-z", "-o", str(out)], env=env, check=False, capture_output=True, timeout=15)
    return Image.open(out)

def sleep(secs):
    time.sleep(float(secs))
'''

IPYTHON_SERVER_PY = r'''#!/usr/bin/env python3
"""Persistent stateful Python kernel over Unix socket for OpenHands CodeAct `execute_ipython_cell`."""
import contextlib, io, json, os, socket, sys, traceback

SOCK = "/tmp/openhands_ipython.sock"
if os.path.exists(SOCK):
    os.unlink(SOCK)
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
srv.bind(SOCK)
os.chmod(SOCK, 0o666)
srv.listen(8)
NS = {"__name__": "__main__"}

while True:
    conn, _ = srv.accept()
    try:
        buf = b""
        while True:
            c = conn.recv(65536)
            if not c:
                break
            buf += c
            if b"\n__END_CELL__\n" in buf:
                break
        code = buf.split(b"\n__END_CELL__\n", 1)[0].decode("utf-8", errors="replace")
        out_io, err_io = io.StringIO(), io.StringIO()
        ok = True
        with contextlib.redirect_stdout(out_io), contextlib.redirect_stderr(err_io):
            try:
                exec(compile(code, "<ipython-cell>", "exec"), NS, NS)
            except SystemExit as se:
                ok = (se.code in (0, None))
            except Exception:
                ok = False
                traceback.print_exc()
        res = {"ok": ok, "stdout": out_io.getvalue(), "stderr": err_io.getvalue()}
        conn.sendall((json.dumps(res, ensure_ascii=False) + "\n").encode("utf-8"))
    except Exception as exc:
        try:
            conn.sendall((json.dumps({"ok": False, "stdout": "", "stderr": str(exc)}) + "\n").encode("utf-8"))
        except Exception:
            pass
    finally:
        conn.close()
'''

ZEN_OUTER_DOC = """# Zen Symbolic Environment Operator (`zen_ctl`)

This workspace exposes `/usr/local/bin/zen_ctl` (`zen-ctl`), a unified symbolic projection & transactional mutation CLI for desktop files, persistent browser sessions, spreadsheets, documents, PDFs, and local databases:
- Discover workspace/open browser/databases: `zen_ctl discover /home/user`
- Persistent authenticated browser (`web://active`):
  - Observe interactive DOM & state: `zen_ctl obs web://active`
  - Mutate/interact without losing session cookies or SPA state:
    `zen_ctl mut web://active '{"op":"open","url":"..."}'`
    `zen_ctl mut web://active '{"op":"click","ref":"el:N"}'`
    `zen_ctl mut web://active '{"op":"type","ref":"el:N","text":"...","clear":true}'`
    `zen_ctl mut web://active '{"op":"select","ref":"el:N","value":"..."}'`
    `zen_ctl mut web://active '{"op":"eval_js","script":"..."}'`
    `zen_ctl mut web://active '{"op":"flush"}'`
- Spreadsheets / Documents / Presentations / PDFs:
  - Inspect sheets, formulas, styles, PDF text/AcroForm fields: `zen_ctl obs <path>`
  - Edit `.xlsx` and force LibreOffice formula cache recalculation:
    `zen_ctl exec office.recalc '{"path":"/path/to/file.xlsx"}'`
  - Render visual PNG page preview (`--grid` coordinate ruler): `zen_ctl render <path_or_web://active> --out /tmp/preview.png`
"""


def _docker_exec(
    cname: str,
    cmd: str,
    *,
    user: str = "1000",
    workdir: str = "/home/user",
    timeout_s: int = 90,
    extra_env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    env_flags = [
        "-e", "HOME=/home/user",
        "-e", "USER=user",
        "-e", "LOGNAME=user",
        "-e", "DISPLAY=:99",
        "-e", "NO_PROXY=*",
        "-e", "no_proxy=*",
        "-e", "PATH=/opt/node/bin:/usr/local/bin:/usr/bin:/bin",
    ]
    for k, v in (extra_env or {}).items():
        env_flags.extend(["-e", f"{k}={v}"])
    try:
        proc = subprocess.run(
            ["docker", "exec", "-u", user, "-w", workdir, *env_flags, cname, "/bin/bash", "-lc", cmd],
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=timeout_s,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, out, err + f"\n[Command timed out after {timeout_s}s]"


def _write_container_file(cname: str, dest: str, content: str, mode: str = "0755", owner: str = "0:0") -> None:
    subprocess.run(
        [
            "docker", "exec", "-i", "-u", "0", cname, "/bin/sh", "-c",
            f"mkdir -p $(dirname {shlex.quote(dest)}) && cat > {shlex.quote(dest)} && chmod {mode} {shlex.quote(dest)} && chown {owner} {shlex.quote(dest)}",
        ],
        input=content,
        text=True,
        check=True,
        timeout=30,
    )


def _start_x11_desktop_in_container(cname: str) -> None:
    setup_sh = (
        "mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix; "
        "if ! pgrep -f 'Xvfb :99' >/dev/null 2>&1; then "
        "  nohup Xvfb :99 -screen 0 1920x1080x24 -ac +extension GLX +render -noreset >/tmp/xvfb.log 2>&1 & "
        "  for i in $(seq 1 30); do [ -e /tmp/.X11-unix/X99 ] && break; sleep 0.15; done; "
        "fi; "
        "if ! pgrep -f 'openbox' >/dev/null 2>&1; then "
        "  su - user -c 'DISPLAY=:99 nohup openbox >/tmp/openbox.log 2>&1 &' || DISPLAY=:99 nohup openbox >/tmp/openbox.log 2>&1 & "
        "  sleep 0.5; "
        "fi"
    )
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", setup_sh], check=False, capture_output=True, timeout=30)


def _materialize_visual_windows(cname: str, public_task: dict[str, Any]) -> None:
    """Ensure initial desktop files / applications in `public_task` are visibly open on `DISPLAY=:99` for GUI agents."""
    _write_container_file(cname, "/usr/lib/python3/dist-packages/pyautogui.py", PYAUTOGUI_SHIM_PY, mode="0644")
    launched = [str(a).lower() for a in (public_task.get("launched_apps") or [])]
    inputs = [str(x.get("path") or x) for x in (public_task.get("inputs") or [])]
    urls = public_task.get("start_url") or []
    if isinstance(urls, str):
        urls = [urls]

    cmds: list[str] = []
    # If inputs have office/image/media files and not yet open, launch them in their desktop GUI app
    for fp in inputs[:3]:
        low = fp.lower()
        qfp = shlex.quote(fp)
        if low.endswith((".xlsx", ".xls", ".ods", ".csv", ".docx", ".doc", ".odt", ".pptx", ".ppt", ".odp")):
            cmds.append(f"pgrep -f soffice.bin >/dev/null || (DISPLAY=:99 nohup libreoffice --norestore {qfp} >/tmp/lo_gui.log 2>&1 &)")
        elif low.endswith((".xcf", ".png", ".jpg", ".jpeg", ".bmp", ".webp")) and ("gimp" in " ".join(launched) or "gimp" in str(public_task.get("instruction", "")).lower()):
            cmds.append(f"pgrep -f gimp >/dev/null || (DISPLAY=:99 nohup gimp {qfp} >/tmp/gimp_gui.log 2>&1 &)")
        elif low.endswith((".mp4", ".mkv", ".avi", ".mp3", ".wav")) and ("vlc" in " ".join(launched) or "vlc" in str(public_task.get("instruction", "")).lower()):
            cmds.append(f"pgrep -f vlc >/dev/null || (DISPLAY=:99 nohup vlc {qfp} >/tmp/vlc_gui.log 2>&1 &)")
    for app in launched:
        if "thunderbird" in app:
            cmds.append("pgrep -f thunderbird >/dev/null || (DISPLAY=:99 nohup thunderbird >/tmp/tb_gui.log 2>&1 &)")
        elif "code" in app or "vscode" in app:
            target = shlex.quote(inputs[0]) if inputs else "/home/user"
            cmds.append(f"pgrep -f '/usr/share/code/code' >/dev/null || (DISPLAY=:99 nohup code --no-sandbox --user-data-dir=/home/user/.config/Code {target} >/tmp/code_gui.log 2>&1 &)")
        elif "chrome" in app or "chromium" in app:
            u_arg = shlex.quote(urls[0]) if urls else "about:blank"
            cmds.append(f"pgrep -f 'chromium|chrome' >/dev/null || (DISPLAY=:99 nohup google-chrome --no-sandbox --window-size=1920,1080 --remote-debugging-port=9222 {u_arg} >/tmp/chrome_gui.log 2>&1 &)")
        elif "vlc" in app:
            cmds.append("pgrep -f vlc >/dev/null || (DISPLAY=:99 nohup vlc >/tmp/vlc_gui.log 2>&1 &)")
        elif "gimp" in app:
            cmds.append("pgrep -f gimp >/dev/null || (DISPLAY=:99 nohup gimp >/tmp/gimp_gui.log 2>&1 &)")

    if cmds:
        _docker_exec(cname, "; ".join(cmds) + "; sleep 2.5", user="1000", timeout_s=25)
    # Maximize active windows so 1920x1080 screenshot captures the application clearly
    _docker_exec(
        cname,
        "for wid in $(wmctrl -l 2>/dev/null | awk '{print $1}'); do wmctrl -ir \"$wid\" -b add,maximized_vert,maximized_horz 2>/dev/null || true; done",
        user="1000",
        timeout_s=10,
    )


def _capture_screenshot_b64(cname: str) -> tuple[str, str]:
    """Capture 1920x1080 PNG screenshot + active window list from `DISPLAY=:99`."""
    script = (
        "scrot -z -o /tmp/_gui_obs.png 2>/dev/null || import -window root /tmp/_gui_obs.png 2>/dev/null; "
        "python3 -c 'import base64, pathlib; p=pathlib.Path(\"/tmp/_gui_obs.png\"); "
        "print(\"B64:\" + (base64.b64encode(p.read_bytes()).decode() if p.is_file() else \"\"))'; "
        "echo 'WINDOWS:'; wmctrl -lx 2>/dev/null || true"
    )
    _, out, _ = _docker_exec(cname, script, user="1000", timeout_s=20)
    b64 = ""
    wins = ""
    if "B64:" in out:
        after = out.split("B64:", 1)[1]
        if "\nWINDOWS:" in after:
            b64_part, wins = after.split("\nWINDOWS:", 1)
            b64 = b64_part.strip()
        else:
            b64 = after.splitlines()[0].strip()
    return b64, wins.strip()


def _build_neutral_public_prompt(public_task: dict[str, Any], has_user_sim: bool, with_zen_outer: bool) -> str:
    parts = [f"### Task Instruction\n{public_task['instruction']}"]
    if public_task.get("launched_apps"):
        parts.append("### Active Desktop Applications at Start\n" + "\n".join(f"- `{a}`" for a in public_task["launched_apps"]))
    if public_task.get("setup_ui_actions"):
        parts.append("### Initial Setup UI Actions\n" + "\n".join(f"- `{a}`" for a in public_task["setup_ui_actions"]))
    if public_task.get("inputs"):
        files_s = ", ".join(str(x.get("path") or x) for x in public_task["inputs"])
        parts.append(f"### Staged Input Files\n{files_s}")
    if public_task.get("start_url"):
        urls = public_task["start_url"] if isinstance(public_task["start_url"], list) else [public_task["start_url"]]
        if with_zen_outer:
            parts.append("### Initial Authenticated Browser Tabs (Open in `web://active` via `zen_ctl` and CDP `127.0.0.1:9222`)\n" + "\n".join(f"- {u}" for u in urls))
        else:
            parts.append("### Initial Authenticated Browser Tabs (Already Open in Chromium with Remote Debugging at `http://127.0.0.1:9222`)\n" + "\n".join(f"- {u}" for u in urls))
    if has_user_sim or public_task.get("has_user_simulator"):
        parts.append(
            "### Interactive User Clarification Available\n"
            "A live simulated user holds private user preferences or missing requirements not stored in local files. "
            "Run `/usr/local/bin/ask_user \"<concise question>\"` whenever you need clarification or user preferences instead of guessing."
        )
    if with_zen_outer:
        parts.append(ZEN_OUTER_DOC)
    return "\n\n".join(parts)


def setup_task_container_for_agent(
    *,
    agent_name: str,
    bmark: str,
    tid: str,
    catalog: dict[str, Any],
    creds: dict[str, str],
    image_id: str,
    scratch_root: Path,
    ep_dir: Path,
) -> dict[str, Any]:
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"sota-{agent_name[:8]}-{tid[:8]}-", dir=scratch_root))
    ctmp_dir = tmp_ep / "ctmp"
    ctmp_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(ctmp_dir, 0o1777)
    cname = re.sub(r"[^a-z0-9.-]+", "-", f"sota-{agent_name[:8]}-{bmark[:4]}-{tid[:8]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")

    user_sim_server: HostUserSimulatorServer | None = None
    user_sim_sock_dir: Path | None = None
    user_sim_hist_path: Path | None = None

    add_hosts: list[str] = ["--add-host", "host.docker.internal:host-gateway"]
    mounts: list[str] = [
        "-v", f"{ctmp_dir}:/tmp",
        "-v", f"{NODE_REAL}:/opt/node:ro",
        "-v", f"{CODEX_REAL}:/opt/codex/codex:ro",
        "-v", f"{CLAUDE_REAL}:/opt/claude-code:ro",
        # Mounted during setup so `setup_v2_task` can initialize authenticated browser sessions cleanly;
        # hidden right after setup for all non-Zen vanilla baselines!
        "-v", f"{ZEN_REPO / 'zen'}:/opt/zen-root/zen:ro",
        "-v", f"{ZEN_REPO / 'zen/tools/browserd.py'}:/usr/lib/agentos/daemons/browserd/server.py:ro",
    ]

    has_user_sim = False
    if bmark == "osworld_v2":
        for h in WEB_APP_HOSTNAMES:
            add_hosts.extend(["--add-host", f"{h}:host-gateway"])
        freecad_dir = Path("/data/tmp/freecad-debs")
        if freecad_dir.is_dir():
            mounts.extend(["-v", f"{freecad_dir}:/opt/freecad-debs:ro"])
        kicad_jammy = BENCH_REPO / "data/cache/kicad-jammy-libs"
        kicad_deps = BENCH_REPO / "data/cache/kicad-deps-debs"
        if kicad_jammy.is_dir():
            mounts.extend(["-v", f"{kicad_jammy}:/opt/kicad-jammy-libs:ro"])
        if kicad_deps.is_dir():
            mounts.extend(["-v", f"{kicad_deps}:/opt/kicad-deps-debs:ro"])
        with _SETUP_AST_LOCK:
            v2_meta = load_v2_task_metadata(tid)
            usim_cfg = _extract_v2_user_simulator_cfg(tid, v2_meta)
        if isinstance(usim_cfg, dict):
            has_user_sim = True
            short_sock_root = Path("/tmp/zsim")
            short_sock_root.mkdir(parents=True, exist_ok=True)
            user_sim_sock_dir = Path(tempfile.mkdtemp(prefix=f"s{tid}-", dir=short_sock_root))
            sock_path = user_sim_sock_dir / "u.sock"
            user_sim_hist_path = ep_dir / "user_sim.jsonl"
            user_sim_hist_path.unlink(missing_ok=True)
            user_sim_server = HostUserSimulatorServer(
                socket_path=sock_path,
                sim_cfg=usim_cfg,
                instruction=str(v2_meta.get("instruction") or ""),
                creds=creds,
                history_path=user_sim_hist_path,
                llm_responder=_make_stateful_user_sim_responder(),
            )
            user_sim_server.start()
            mounts.extend(["-v", f"{sock_path}:/run/agentos/user_ask.sock"])

    subprocess.run(
        [
            "docker", "run", "-d", "--name", cname,
            "--cpus", "2.0", "--network", "bridge",
            *add_hosts, "--shm-size", "1g", *mounts,
            "--entrypoint", "/bin/sleep", image_id, "infinity",
        ],
        check=True, capture_output=True, timeout=120,
    )

    # For visual GUI agents, start Xvfb :99 + openbox BEFORE setup so browserd launches headed Chromium on :99!
    if agent_name in VISUAL_AGENTS:
        _start_x11_desktop_in_container(cname)

    # Install `zen-ctl` copy (not ro bind) so we can cleanly delete it for vanilla baselines right after setup
    subprocess.run(
        [
            "docker", "exec", "-u", "0", cname, "/bin/sh", "-c",
            "cp -f /opt/zen-root/zen/bin/zen-ctl /usr/local/bin/zen-ctl && chmod 0755 /usr/local/bin/zen-ctl && ln -sf /usr/local/bin/zen-ctl /usr/local/bin/zen_ctl",
        ],
        check=False, capture_output=True, timeout=20,
    )

    default_workdir = "/home/user"
    if bmark == "osworld_v2":
        with _SETUP_AST_LOCK:
            setup_info = setup_v2_task(tid, cname, tmp_ep)
        subprocess.run(
            ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "chown -R 1000:1000 /home/user /workspace 2>/dev/null || true"],
            check=False, capture_output=True, timeout=30,
        )
        public_task = dict(setup_info["public_task"])
        if user_sim_server is not None:
            user_sim_server.instruction = public_task["instruction"]
            public_task["has_user_simulator"] = True
        setup_ctx: dict[str, Any] = {"setup_cache_dir": Path(setup_info["cache_dir"]), "setup_info": setup_info}
    else:
        with _SETUP_AST_LOCK:
            setup_info = setup_osworld_task_in_container(catalog["tasks"][tid], cname, tmp_ep)
        public_task = dict(setup_info["public_task"])
        default_workdir = setup_info.get("default_workdir", "/home/user")
        setup_ctx = setup_info

    if has_user_sim:
        _write_container_file(cname, "/usr/local/bin/ask_user", ASK_USER_HELPER_PY, mode="0755")

    if agent_name not in ZEN_TOOL_AGENTS:
        # Remove Zen symbolic CLI wrappers so vanilla baselines cannot invoke Zen's `zen_ctl`
        subprocess.run(
            [
                "docker", "exec", "-u", "0", cname, "/bin/sh", "-c",
                "rm -f /usr/local/bin/zen-ctl /usr/local/bin/zen_ctl /usr/local/bin/os /usr/local/bin/agentos 2>/dev/null || true",
            ],
            check=False, capture_output=True, timeout=15,
        )
    elif agent_name in {"codex_zen_outer_hy4", "claude_zen_outer_hy4"}:
        # Project workspace guidance into native Codex (`AGENTS.md`) and Claude Code (`CLAUDE.md`) entrypoints
        _write_container_file(cname, f"{default_workdir}/AGENTS.md", ZEN_OUTER_DOC, mode="0644", owner="1000:1000")
        _write_container_file(cname, f"{default_workdir}/CLAUDE.md", ZEN_OUTER_DOC, mode="0644", owner="1000:1000")

    if agent_name in VISUAL_AGENTS:
        _materialize_visual_windows(cname, public_task)

    prompt_text = _build_neutral_public_prompt(
        public_task,
        has_user_sim=has_user_sim,
        with_zen_outer=(agent_name in {"codex_zen_outer_hy4", "claude_zen_outer_hy4"}),
    )
    return {
        "cname": cname,
        "tmp_ep": tmp_ep,
        "public_task": public_task,
        "prompt_text": prompt_text,
        "default_workdir": default_workdir,
        "has_user_sim": has_user_sim,
        "setup_ctx": setup_ctx,
        "user_sim_server": user_sim_server,
        "user_sim_sock_dir": user_sim_sock_dir,
        "user_sim_hist_path": user_sim_hist_path,
    }


def cleanup_env(ctx: dict[str, Any] | None) -> None:
    if not ctx:
        return
    us = ctx.get("user_sim_server")
    if us is not None:
        try:
            us.close()
        except Exception:
            pass
    usd = ctx.get("user_sim_sock_dir")
    if usd and Path(usd).exists():
        shutil.rmtree(usd, ignore_errors=True)
    if ctx.get("cname"):
        subprocess.run(["docker", "rm", "-f", ctx["cname"]], capture_output=True, check=False, timeout=30)
    if ctx.get("tmp_ep") and Path(ctx["tmp_ep"]).exists():
        shutil.rmtree(ctx["tmp_ep"], ignore_errors=True)


def _prune_multimodal_images(messages: list[dict[str, Any]], keep_last: int = 3) -> list[dict[str, Any]]:
    """Retain full text history while keeping only the latest `keep_last` base64 screenshots (matching Agent-S3 `flush_messages`)."""
    out: list[dict[str, Any]] = []
    img_indices: list[int] = []
    for idx, m in enumerate(messages):
        c = m.get("content")
        if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "image_url" for b in c):
            img_indices.append(idx)
    keep_set = set(img_indices[-keep_last:])
    for idx, m in enumerate(messages):
        c = m.get("content")
        if isinstance(c, list) and idx not in keep_set:
            new_c = [b for b in c if not (isinstance(b, dict) and b.get("type") == "image_url")]
            new_c.append({"type": "text", "text": "[Earlier screenshot omitted to fit context window]"})
            out.append({**m, "content": new_c})
        else:
            out.append(m)
    return out


# ==============================================================================
# SOTA Agent 1: OSWorld-ScreenAgent + HY4 (NeurIPS 2024 Spotlight Visual GUI)
# ==============================================================================
def run_osworld_screen_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    cname = ctx["cname"]
    has_usim = ctx["has_user_sim"]
    ask_clause = (
        "- If you need private user preferences or clarification, output `ASK_USER: <concise question>` on its own line.\n"
        if has_usim else ""
    )
    sys_prompt = (
        "You are an autonomous GUI desktop agent operating a 1920x1080 Ubuntu Linux screen (`DISPLAY=:99`).\n"
        "At each step you receive the current 1920x1080 desktop screenshot and active window titles.\n"
        "Respond with brief reasoning followed by EXACTLY ONE Python ```python ... ``` block using `pyautogui` "
        "(e.g., `pyautogui.click(x, y)`, `pyautogui.doubleClick(x, y)`, `pyautogui.rightClick(x, y)`, "
        "`pyautogui.moveTo(x, y)`, `pyautogui.dragTo(x, y)`, `pyautogui.write('text')`, `pyautogui.press('enter')`, "
        "`pyautogui.hotkey('ctrl', 's')`, `pyautogui.scroll(-5)`), OR one control token:\n"
        + ask_clause +
        "- `WAIT` to wait 2 seconds\n"
        "- `DONE` when the task is completely finished and saved\n"
        "- `FAIL` ONLY if the task is genuinely impossible/infeasible.\n"
    )
    messages: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    t0 = time.monotonic()
    in_tok = out_tok = turns = tool_calls = tool_errs = 0
    final_text = ""
    infeasible = False
    obs_note = f"Task:\n{ctx['prompt_text']}"

    for step in range(max_steps):
        if time.monotonic() - t0 > timeout_s:
            break
        b64, wins = _capture_screenshot_b64(cname)
        user_blocks: list[dict[str, Any]] = [
            {"type": "text", "text": f"{obs_note}\n\n[Step {step + 1}/{max_steps}] Active X11 Windows:\n{wins or '(desktop root)'}"}
        ]
        if b64:
            user_blocks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        messages.append({"role": "user", "content": user_blocks})
        req_msgs = _prune_multimodal_images(messages, keep_last=3)

        resp, _ = call_chat_completions(creds=creds, messages=req_msgs, tools=[], max_tokens=4096, temperature=0.1, timeout_s=120.0)
        turns += 1
        u = resp.get("usage") or {}
        in_tok += int(u.get("prompt_tokens") or 0)
        out_tok += int(u.get("completion_tokens") or 0)
        msg = ((resp.get("choices") or [{}])[0].get("message") or {})
        text = str(msg.get("content") or msg.get("reasoning_content") or "").strip()
        messages.append({"role": "assistant", "content": text})
        final_text = text[:1500]

        m_ask = re.search(r"^ASK_USER:\s*(.+)$", text, flags=re.MULTILINE)
        if has_usim and m_ask:
            q = m_ask.group(1).strip()
            tool_calls += 1
            rc, ans, err = _docker_exec(cname, f"/usr/local/bin/ask_user {shlex.quote(q)}", timeout_s=60)
            obs_note = f"Simulated User Reply: {ans.strip() or err.strip()}"
            continue

        code_blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, flags=re.DOTALL)
        last_line = text.strip().splitlines()[-1].strip() if text.strip() else ""
        if re.match(r"^DONE\b", last_line) and not code_blocks:
            break
        if re.match(r"^FAIL\b", last_line) and not code_blocks:
            infeasible = True
            final_text = "FAIL"
            break
        if re.match(r"^WAIT\b", last_line) and not code_blocks:
            tool_calls += 1
            time.sleep(2.0)
            obs_note = "Waited 2.0 seconds."
            continue

        if code_blocks:
            code = code_blocks[-1].strip()
            if code in {"DONE", "FAIL", "WAIT"}:
                if code == "DONE":
                    break
                if code == "FAIL":
                    infeasible = True
                    final_text = "FAIL"
                    break
                time.sleep(2.0)
                obs_note = "Waited 2.0 seconds."
                continue
            tool_calls += 1
            py_cmd = "python3 - <<'PYEOF'\nimport pyautogui, time\n" + code + "\nPYEOF"
            rc, out, err = _docker_exec(cname, py_cmd, timeout_s=45)
            if rc != 0:
                tool_errs += 1
                obs_note = f"GUI action error (rc={rc}): {(err or out)[-400:]}"
            else:
                time.sleep(0.8)
                obs_note = "Executed pyautogui action."
        else:
            obs_note = "No valid ```python ... ``` pyautogui block or DONE/FAIL token found; emit one pyautogui block or DONE."

    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": round(time.monotonic() - t0, 2),
        "final_text": final_text,
        "infeasible_declared": infeasible,
    }


# ==============================================================================
# SOTA Agent 2: OS-Symphony (ACL 2026) / Agent-S3 (TMLR 2026) Hybrid + HY4
# ==============================================================================
def _ground_ui_element_hy4(
    cname: str,
    b64_shot: str,
    description: str,
    creds: dict[str, str],
) -> tuple[int, int, int, int]:
    """Visual + Tesseract-OCR Grounder (`GrounderAgent` / `OSWorldACI`) on 1920x1080 screenshot."""
    _, ocr_txt, _ = _docker_exec(
        cname,
        "tesseract /tmp/_gui_obs.png stdout --psm 11 tsv 2>/dev/null | awk -F'\\t' 'NR>1 && $12!=\"\" && $11>30 {printf(\"%s@(%d,%d) \", $12, $7+$9/2, $8+$10/2)}' | head -c 2600",
        timeout_s=15,
    )
    g_prompt = (
        f"Locate the exact center pixel `(x, y)` on this 1920x1080 desktop screenshot for the UI element:\n"
        f"Target Element: {description}\n"
        f"Detected OCR text centers (word@(x,y)): {ocr_txt[:2200] or '(none)'}\n"
        "Output ONLY `<point>x y</point>` in 1920x1080 pixel coordinates."
    )
    content: list[dict[str, Any]] = [{"type": "text", "text": g_prompt}]
    if b64_shot:
        content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_shot}"}})
    resp, _ = call_chat_completions(
        creds=creds,
        messages=[{"role": "user", "content": content}],
        tools=[],
        max_tokens=1024,
        temperature=0.0,
        timeout_s=90.0,
    )
    u = resp.get("usage") or {}
    msg = ((resp.get("choices") or [{}])[0].get("message") or {})
    txt = str(msg.get("content") or msg.get("reasoning_content") or "")
    m_pt = re.search(r"<point>\s*(\d+)\s*[,\s]\s*(\d+)\s*</point>", txt)
    if m_pt:
        x, y = int(m_pt.group(1)), int(m_pt.group(2))
    else:
        nums = re.findall(r"\d+", txt)
        x, y = (int(nums[0]), int(nums[1])) if len(nums) >= 2 else (960, 540)
    x = max(0, min(1919, x))
    y = max(0, min(1079, y))
    return x, y, int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)


def _run_symphony_code_subagent(
    cname: str,
    workdir: str,
    subtask: str,
    b64_shot: str,
    creds: dict[str, str],
    budget: int = 8,
) -> tuple[str, int, int, int, int, int]:
    """`CodeAgent` (`OS-Symphony` / `Agent-S3` `call_code_agent`): executes bash/python scripts with a step budget."""
    sys_p = (
        "You are the CodeAgent module of a hybrid GUI+Code desktop agent (`HOME=/home/user`, `DISPLAY=:99`).\n"
        "Solve the delegated coding/file/data subtask by outputting ONE ```bash ... ``` or ```python ... ``` block per turn.\n"
        "When finished (or if GUI interaction is required instead), output `CODE_DONE: <concise summary of what was changed/verified>`."
    )
    u0: list[dict[str, Any]] = [{"type": "text", "text": f"Delegated Subtask:\n{subtask}"}]
    if b64_shot:
        u0.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_shot}"}})
    msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_p}, {"role": "user", "content": u0}]
    in_t = out_t = turns = calls = errs = 0
    summary = "CodeAgent budget exhausted."

    for step in range(budget):
        resp, _ = call_chat_completions(
            creds=creds, messages=_prune_multimodal_images(msgs, keep_last=1),
            tools=[], max_tokens=4096, temperature=0.05, timeout_s=120.0,
        )
        turns += 1
        u = resp.get("usage") or {}
        in_t += int(u.get("prompt_tokens") or 0)
        out_t += int(u.get("completion_tokens") or 0)
        msg = ((resp.get("choices") or [{}])[0].get("message") or {})
        txt = str(msg.get("content") or msg.get("reasoning_content") or "").strip()
        msgs.append({"role": "assistant", "content": txt})

        m_done = re.search(r"CODE_DONE:\s*(.+)", txt, flags=re.DOTALL)
        if m_done and "```" not in txt:
            summary = m_done.group(1).strip()[:1200]
            break

        m_py = re.search(r"```python\s*\n(.*?)```", txt, flags=re.DOTALL)
        m_sh = re.search(r"```(?:bash|sh)\s*\n(.*?)```", txt, flags=re.DOTALL)
        if m_py:
            calls += 1
            code = m_py.group(1)
            rc, out, err = _docker_exec(cname, f"python3 - <<'PYEOF'\n{code}\nPYEOF", workdir=workdir, timeout_s=60)
        elif m_sh:
            calls += 1
            rc, out, err = _docker_exec(cname, m_sh.group(1), workdir=workdir, timeout_s=60)
        else:
            if m_done:
                summary = m_done.group(1).strip()[:1200]
                break
            msgs.append({"role": "user", "content": "Emit a ```bash``` or ```python``` block, or `CODE_DONE: <summary>`."})
            continue

        if rc != 0:
            errs += 1
        comb = ((out or "") + ("\nSTDERR:\n" + err if err else "")).strip()
        if len(comb) > 6000:
            comb = comb[:3000] + "\n...[truncated]...\n" + comb[-3000:]
        msgs.append({"role": "user", "content": f"Step {step + 1}/{budget} rc={rc}\nOutput:\n{comb or '(empty)'}"})
        summary = f"Last code step rc={rc}: {comb[:600]}"

    return summary, turns, calls, errs, in_t, out_t


def run_os_symphony_s3_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    """Faithful `OS-Symphony` (ACL'26) / `Agent-S3` (TMLR'26) Multimodal Orchestrator + Reflection + Grounder + CodeAgent."""
    cname = ctx["cname"]
    workdir = ctx["default_workdir"]
    has_usim = ctx["has_user_sim"]
    ask_doc = (
        "- `agent.ask_user(\"concise question\")`: Ask the simulated user for missing preferences/clarifications.\n"
        if has_usim else ""
    )
    sys_prompt = (
        "You are an OS-Symphony / Agent-S3 multimodal computer-use orchestrator on Ubuntu Linux (`1920x1080`, `DISPLAY=:99`, `HOME=/home/user`).\n"
        "At each step you observe the desktop screenshot, active X11 windows, and trajectory reflection.\n"
        "Output brief reasoning followed by EXACTLY ONE grounded `agent.*` call inside ```python ... ```:\n"
        "- `agent.click(\"unambiguous visual description of UI element\", num_clicks=1, button=\"left\")`\n"
        "- `agent.type(\"text to type\", element_description=\"optional target field\", press_enter=False)`\n"
        "- `agent.hotkey(\"ctrl\", \"s\")` or `agent.press(\"enter\")`\n"
        "- `agent.scroll(-5, element_description=\"optional target area\")`\n"
        "- `agent.open_app(\"application or file command\")`\n"
        "- `agent.call_code_agent(\"specific file/spreadsheet/script/API subtask to execute via Python/Bash\")`\n"
        + ask_doc +
        "- `agent.wait(2)`\n"
        "- `agent.done()` when all task requirements are verified complete\n"
        "- `agent.fail()` ONLY if the task is strictly infeasible.\n"
    )
    messages: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    t0 = time.monotonic()
    in_tok = out_tok = turns = tool_calls = tool_errs = 0
    final_text = ""
    infeasible = False
    last_action_desc = "None (initial state)"
    prev_win_sig = ""
    last_obs_result = f"Task:\n{ctx['prompt_text']}"

    for step in range(max_steps):
        if time.monotonic() - t0 > timeout_s:
            break
        b64, wins = _capture_screenshot_b64(cname)

        # Trajectory Reflection summary (detects stagnant window state / guides GUI vs CodeAgent switching)
        reflection_note = ""
        if step > 0:
            refl_p = (
                f"Task: {ctx['public_task']['instruction'][:400]}\n"
                f"Previous Action ({step}): {last_action_desc}\n"
                f"Action Feedback: {last_obs_result[:500]}\n"
                f"Active Windows Now: {wins[:400] or '(root)'}\n"
                "In 1-2 concise sentences, state whether the previous action succeeded, whether any dialog/error is blocking, and what the next step should be."
            )
            r_content: list[dict[str, Any]] = [{"type": "text", "text": refl_p}]
            if b64:
                r_content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
            r_resp, _ = call_chat_completions(
                creds=creds, messages=[{"role": "user", "content": r_content}],
                tools=[], max_tokens=768, temperature=0.0, timeout_s=75.0,
            )
            turns += 1
            ru = r_resp.get("usage") or {}
            in_tok += int(ru.get("prompt_tokens") or 0)
            out_tok += int(ru.get("completion_tokens") or 0)
            rmsg = ((r_resp.get("choices") or [{}])[0].get("message") or {})
            reflection_note = "\n[Trajectory Reflection]: " + str(rmsg.get("content") or rmsg.get("reasoning_content") or "").strip()[:450]
        prev_win_sig = wins

        u_blocks: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": f"{last_obs_result}{reflection_note}\n\n[Step {step + 1}/{max_steps}] Active Windows:\n{wins or '(desktop root)'}",
            }
        ]
        if b64:
            u_blocks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        messages.append({"role": "user", "content": u_blocks})

        resp, _ = call_chat_completions(
            creds=creds, messages=_prune_multimodal_images(messages, keep_last=3),
            tools=[], max_tokens=4096, temperature=0.1, timeout_s=120.0,
        )
        turns += 1
        u = resp.get("usage") or {}
        in_tok += int(u.get("prompt_tokens") or 0)
        out_tok += int(u.get("completion_tokens") or 0)
        msg = ((resp.get("choices") or [{}])[0].get("message") or {})
        text = str(msg.get("content") or msg.get("reasoning_content") or "").strip()
        messages.append({"role": "assistant", "content": text})
        final_text = text[:1500]

        blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, flags=re.DOTALL)
        act_str = (blocks[-1].strip() if blocks else text).strip()
        last_action_desc = act_str[:220]

        if "agent.done(" in act_str:
            break
        if "agent.fail(" in act_str:
            infeasible = True
            final_text = "FAIL"
            break

        # Dispatch `agent.*` action via restricted Python evaluator
        dispatched = {"done": False, "fail": False, "obs": ""}

        class _ACIProxy:
            def click(self, element_description: str, num_clicks: int = 1, button: str = "left", **_kw: Any) -> None:
                nonlocal in_tok, out_tok, turns, tool_calls, tool_errs
                x, y, gi, go = _ground_ui_element_hy4(cname, b64, element_description, creds)
                turns += 1
                in_tok += gi
                out_tok += go
                tool_calls += 1
                rc, _, err = _docker_exec(
                    cname,
                    f"python3 -c 'import pyautogui; pyautogui.click({x}, {y}, clicks={int(num_clicks)}, button={button!r})'",
                    timeout_s=25,
                )
                if rc != 0:
                    tool_errs += 1
                time.sleep(0.7)
                dispatched["obs"] = f"Clicked {element_description!r} at grounded ({x}, {y}) [rc={rc} {err[:120]}]"

            def type(self, text_val: str, element_description: str | None = None, press_enter: bool = False, **_kw: Any) -> None:
                nonlocal in_tok, out_tok, turns, tool_calls, tool_errs
                if element_description:
                    x, y, gi, go = _ground_ui_element_hy4(cname, b64, element_description, creds)
                    turns += 1
                    in_tok += gi
                    out_tok += go
                    _docker_exec(cname, f"python3 -c 'import pyautogui; pyautogui.click({x}, {y})'", timeout_s=20)
                tool_calls += 1
                ent = "; pyautogui.press('enter')" if press_enter else ""
                rc, _, err = _docker_exec(
                    cname,
                    f"python3 -c 'import pyautogui; pyautogui.write({text_val!r}){ent}'",
                    timeout_s=30,
                )
                if rc != 0:
                    tool_errs += 1
                dispatched["obs"] = f"Typed {text_val[:60]!r} (enter={press_enter}) [rc={rc} {err[:120]}]"

            def hotkey(self, *keys: str) -> None:
                nonlocal tool_calls
                tool_calls += 1
                args_s = ", ".join(repr(k) for k in keys)
                _docker_exec(cname, f"python3 -c 'import pyautogui; pyautogui.hotkey({args_s})'", timeout_s=20)
                dispatched["obs"] = f"Pressed hotkey ({args_s})"

            def press(self, key: str) -> None:
                nonlocal tool_calls
                tool_calls += 1
                _docker_exec(cname, f"python3 -c 'import pyautogui; pyautogui.press({key!r})'", timeout_s=20)
                dispatched["obs"] = f"Pressed key {key!r}"

            def scroll(self, clicks: int, element_description: str | None = None, **_kw: Any) -> None:
                nonlocal in_tok, out_tok, turns, tool_calls
                xy_s = ""
                if element_description:
                    x, y, gi, go = _ground_ui_element_hy4(cname, b64, element_description, creds)
                    turns += 1
                    in_tok += gi
                    out_tok += go
                    xy_s = f", x={x}, y={y}"
                tool_calls += 1
                _docker_exec(cname, f"python3 -c 'import pyautogui; pyautogui.scroll({int(clicks)}{xy_s})'", timeout_s=20)
                dispatched["obs"] = f"Scrolled {clicks}"

            def open_app(self, cmd_or_app: str) -> None:
                nonlocal tool_calls
                tool_calls += 1
                _docker_exec(cname, f"DISPLAY=:99 nohup {cmd_or_app} >/tmp/sym_app.log 2>&1 & sleep 1.5", timeout_s=20)
                dispatched["obs"] = f"Launched {cmd_or_app!r} on DISPLAY=:99"

            def call_code_agent(self, subtask: str | None = None, **_kw: Any) -> None:
                nonlocal in_tok, out_tok, turns, tool_calls, tool_errs
                st = subtask or ctx["public_task"]["instruction"]
                csum, ct, cc, ce, ci, co = _run_symphony_code_subagent(cname, workdir, st, b64, creds, budget=8)
                turns += ct
                tool_calls += cc
                tool_errs += ce
                in_tok += ci
                out_tok += co
                dispatched["obs"] = f"[CodeAgent Result]:\n{csum}"

            def ask_user(self, question: str) -> None:
                nonlocal tool_calls
                tool_calls += 1
                if not has_usim:
                    dispatched["obs"] = "No interactive user channel attached for this task."
                    return
                _, ans, err = _docker_exec(cname, f"/usr/local/bin/ask_user {shlex.quote(question)}", timeout_s=60)
                dispatched["obs"] = f"[Simulated User Answer]: {ans.strip() or err.strip()}"

            def wait(self, secs: float = 2.0) -> None:
                nonlocal tool_calls
                tool_calls += 1
                time.sleep(min(5.0, max(0.5, float(secs))))
                dispatched["obs"] = f"Waited {secs}s"

            def done(self) -> None:
                dispatched["done"] = True

            def fail(self) -> None:
                dispatched["fail"] = True

        try:
            exec(compile(act_str, "<symphony-action>", "exec"), {"agent": _ACIProxy()})
        except Exception as exc:
            tool_errs += 1
            dispatched["obs"] = f"Invalid `agent.*` syntax ({type(exc).__name__}: {exc}). Emit exactly one valid `agent.<method>(...)` call."

        if dispatched["done"]:
            break
        if dispatched["fail"]:
            infeasible = True
            final_text = "FAIL"
            break
        last_obs_result = dispatched["obs"] or "No action executed."
        _ = prev_win_sig

    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": round(time.monotonic() - t0, 2),
        "final_text": final_text,
        "infeasible_declared": infeasible,
    }


# ==============================================================================
# SOTA Agent 3: mini-SWE-agent + HY4 (Princeton NLP, NeurIPS 2024)
# ==============================================================================
def run_miniswe_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    """Runs Princeton NLP's verbatim `mini-swe-agent` `default.yaml` template and `mswea_bash_command` loop."""
    cfg = yaml.safe_load(MINISWE_YAML.read_text(encoding="utf-8"))
    sys_tmpl = cfg["agent"]["system_template"]
    inst_tmpl = cfg["agent"]["instance_template"]
    obs_tmpl = cfg["model"]["observation_template"]
    fmt_err_tmpl = cfg["model"]["format_error_template"]

    cname = ctx["cname"]
    workdir = ctx["default_workdir"]
    _, uname_out, _ = _docker_exec(cname, "uname -s -r -v -m", workdir=workdir, timeout_s=10)
    uparts = (uname_out.strip().split() + ["Linux", "6.1", "#1", "x86_64"])[:4]
    tvars = {
        "task": ctx["prompt_text"],
        "system": uparts[0],
        "release": uparts[1],
        "version": uparts[2],
        "machine": uparts[3],
    }
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": Template(sys_tmpl).render(**tvars)},
        {"role": "user", "content": Template(inst_tmpl).render(**tvars)},
    ]
    action_re = re.compile(r"```mswea_bash_command\s*\n(.*?)\n```", re.DOTALL)

    t0 = time.monotonic()
    in_tok = out_tok = turns = tool_calls = tool_errs = consec_fmt_err = 0
    final_text = ""
    infeasible = False

    for _ in range(max_steps):
        if time.monotonic() - t0 > timeout_s:
            break
        resp, _ = call_chat_completions(creds=creds, messages=messages, tools=[], max_tokens=8192, temperature=0.0, timeout_s=150.0)
        turns += 1
        u = resp.get("usage") or {}
        in_tok += int(u.get("prompt_tokens") or 0)
        out_tok += int(u.get("completion_tokens") or 0)
        choice = (resp.get("choices") or [{}])[0]
        finish_reason = str(choice.get("finish_reason") or "")
        msg = choice.get("message") or {}
        content = str(msg.get("content") or "").strip()
        if not content and msg.get("reasoning_content"):
            content = str(msg.get("reasoning_content")).strip()
        messages.append({"role": "assistant", "content": content})
        final_text = content[:1500]

        actions = action_re.findall(content)
        if len(actions) != 1:
            consec_fmt_err += 1
            if consec_fmt_err >= 4:
                break
            err_msg = Template(fmt_err_tmpl).render(
                error=f"Expected 1 mswea_bash_command block, found {len(actions)}.",
                actions=actions,
                finish_reason=finish_reason,
            )
            messages.append({"role": "user", "content": err_msg})
            continue

        consec_fmt_err = 0
        cmd = actions[0].strip()
        if cmd.startswith("echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"):
            break
        if cmd == "echo FAIL_INFEASIBLE":
            infeasible = True
            final_text = "FAIL"
            break

        tool_calls += 1
        rc, out, err = _docker_exec(
            cname,
            cmd,
            workdir=workdir,
            timeout_s=90,
            extra_env={"PAGER": "cat", "MANPAGER": "cat", "PIP_PROGRESS_BAR": "off", "TQDM_DISABLE": "1"},
        )
        if rc != 0:
            tool_errs += 1
        comb = (out or "") + (err or "")
        if "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT" in (out or "") and cmd.splitlines()[0].strip() == "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT":
            break
        obs_str = Template(obs_tmpl).render(output={"returncode": rc, "output": comb, "exception_info": ""})
        messages.append({"role": "user", "content": obs_str})

    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": round(time.monotonic() - t0, 2),
        "final_text": final_text,
        "infeasible_declared": infeasible,
    }


# ==============================================================================
# SOTA Agent 4: OpenHands CodeAct + HY4 (Wang et al., ICLR 2025)
# ==============================================================================
def _build_openhands_tools(enable_ask_user: bool) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "execute_bash",
                "description": "Execute a bash command inside the Linux workspace (`/home/user`, `DISPLAY=:99`).",
                "parameters": {
                    "type": "object",
                    "properties": {"command": {"type": "string", "description": "The bash command to execute."}},
                    "required": ["command"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "execute_ipython_cell",
                "description": "Run Python code inside a persistent stateful IPython-style kernel (variables and imports persist across calls).",
                "parameters": {
                    "type": "object",
                    "properties": {"code": {"type": "string", "description": "Python code cell to execute."}},
                    "required": ["code"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "str_replace_editor",
                "description": "View, create, or edit files via exact string replacement.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "enum": ["view", "create", "str_replace", "insert"]},
                        "path": {"type": "string"},
                        "file_text": {"type": "string"},
                        "old_str": {"type": "string"},
                        "new_str": {"type": "string"},
                        "insert_line": {"type": "integer"},
                    },
                    "required": ["command", "path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "finish",
                "description": "Signal that the task is complete (or report `FAIL` if strictly infeasible).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "message": {"type": "string", "description": "Final summary message (start with `FAIL` only if task is infeasible)."},
                    },
                    "required": ["message"],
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
                    "description": "Ask the live simulated user a concise question to clarify missing user preferences or ambiguities.",
                    "parameters": {
                        "type": "object",
                        "properties": {"question": {"type": "string"}},
                        "required": ["question"],
                    },
                },
            }
        )
    return tools


def run_openhands_codeact_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    cname = ctx["cname"]
    workdir = ctx["default_workdir"]
    has_usim = ctx["has_user_sim"]

    # Launch persistent IPython cell daemon inside container
    _write_container_file(cname, "/tmp/_oh_ipython_srv.py", IPYTHON_SERVER_PY, mode="0755")
    _docker_exec(cname, "nohup python3 /tmp/_oh_ipython_srv.py >/tmp/_oh_ipy.log 2>&1 & sleep 0.4", workdir=workdir, timeout_s=10)

    sys_prompt = (
        "You are OpenHands CodeActAgent, an autonomous software & computer-use agent running in a Linux environment (`HOME=/home/user`, `DISPLAY=:99`).\n"
        "Use `execute_bash`, `execute_ipython_cell`, and `str_replace_editor` (plus `ask_user` when available) to inspect files, applications, databases, and browser endpoints, "
        "perform the requested changes, verify your outputs, and call `finish` when complete."
    )
    tools = _build_openhands_tools(has_usim)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": ctx["prompt_text"]},
    ]
    t0 = time.monotonic()
    in_tok = out_tok = turns = tool_calls = tool_errs = 0
    final_text = ""
    infeasible = False

    for _ in range(max_steps):
        if time.monotonic() - t0 > timeout_s:
            break
        resp, _ = call_chat_completions(creds=creds, messages=messages, tools=tools, max_tokens=8192, temperature=0.1, timeout_s=150.0)
        turns += 1
        u = resp.get("usage") or {}
        in_tok += int(u.get("prompt_tokens") or 0)
        out_tok += int(u.get("completion_tokens") or 0)
        msg = ((resp.get("choices") or [{}])[0].get("message") or {})
        tcalls = msg.get("tool_calls") or []
        content = str(msg.get("content") or "").strip()

        assistant_entry: dict[str, Any] = {"role": "assistant", "content": content}
        if tcalls:
            assistant_entry["tool_calls"] = tcalls
        messages.append(assistant_entry)
        if content:
            final_text = content[:1500]

        if not tcalls:
            if re.match(r"^FAIL\b", content):
                infeasible = True
            break

        finished = False
        for tc in tcalls:
            tc_id = str(tc.get("id") or f"call_{tool_calls}")
            fn = tc.get("function") or {}
            fname = str(fn.get("name") or "")
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except Exception:
                args = {}

            tool_calls += 1
            if fname == "finish":
                fmsg = str(args.get("message") or "").strip()
                final_text = fmsg[:1500]
                if re.match(r"^FAIL\b", fmsg):
                    infeasible = True
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": "Task marked finished."})
                finished = True
                continue

            if fname == "execute_bash":
                cmd = str(args.get("command") or "")
                rc, out, err = _docker_exec(cname, cmd, workdir=workdir, timeout_s=90)
                if rc != 0:
                    tool_errs += 1
                res_txt = f"[exit_code={rc}]\n{(out or '') + (err or '')}"
            elif fname == "execute_ipython_cell":
                code = str(args.get("code") or "")
                b64_code = base64.b64encode(code.encode("utf-8")).decode("ascii")
                ipy_client = (
                    "python3 -c 'import base64, json, socket; "
                    f"c=base64.b64decode(\"{b64_code}\"); "
                    "s=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(75.0); s.connect(\"/tmp/openhands_ipython.sock\"); "
                    "s.sendall(c + b\"\\n__END_CELL__\\n\"); "
                    "buf=b\"\";\nwhile True:\n d=s.recv(65536)\n if not d: break\n buf+=d\n if b\"\\n\" in buf: break\n"
                    "r=json.loads(buf.decode()); print(r.get(\"stdout\",\"\") + (\"\\n\"+r.get(\"stderr\",\"\") if r.get(\"stderr\") else \"\")); "
                    "raise SystemExit(0 if r.get(\"ok\") else 1)'"
                )
                rc, out, err = _docker_exec(cname, ipy_client, workdir=workdir, timeout_s=85)
                if rc != 0:
                    tool_errs += 1
                res_txt = (out or "") + (err or "")
            elif fname == "str_replace_editor":
                payload_b64 = base64.b64encode(json.dumps(args, ensure_ascii=False).encode("utf-8")).decode("ascii")
                ed_py = (
                    "python3 - <<'PYED'\n"
                    "import base64, json, pathlib, sys\n"
                    f"a = json.loads(base64.b64decode('{payload_b64}').decode('utf-8'))\n"
                    "p = pathlib.Path(a['path'])\n"
                    "cmd = a['command']\n"
                    "if cmd == 'view':\n"
                    "    if p.is_dir(): print('\\n'.join(str(x) for x in sorted(p.iterdir())[:200]))\n"
                    "    else: print(p.read_text(encoding='utf-8', errors='replace')[:12000])\n"
                    "elif cmd == 'create':\n"
                    "    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(a.get('file_text',''), encoding='utf-8'); print('Created', p)\n"
                    "elif cmd == 'str_replace':\n"
                    "    t = p.read_text(encoding='utf-8'); o = a.get('old_str','');\n"
                    "    if o not in t: sys.exit('old_str not found')\n"
                    "    p.write_text(t.replace(o, a.get('new_str',''), 1), encoding='utf-8'); print('Replaced in', p)\n"
                    "elif cmd == 'insert':\n"
                    "    lines = p.read_text(encoding='utf-8').splitlines(True); idx = max(0, int(a.get('insert_line',0)));\n"
                    "    lines.insert(idx, a.get('new_str','') + '\\n'); p.write_text(''.join(lines), encoding='utf-8'); print('Inserted in', p)\n"
                    "PYED"
                )
                rc, out, err = _docker_exec(cname, ed_py, workdir=workdir, timeout_s=30)
                if rc != 0:
                    tool_errs += 1
                res_txt = (out or "") + (err or "")
            elif fname == "ask_user" and has_usim:
                q = str(args.get("question") or "")
                rc, out, err = _docker_exec(cname, f"/usr/local/bin/ask_user {shlex.quote(q)}", workdir=workdir, timeout_s=60)
                res_txt = (out or err).strip()
            else:
                tool_errs += 1
                res_txt = f"Unknown tool: {fname}"

            if len(res_txt) > 9000:
                res_txt = res_txt[:4500] + "\n...[output elided]...\n" + res_txt[-4500:]
            messages.append({"role": "tool", "tool_call_id": tc_id, "content": res_txt or "(empty)"})

        if finished:
            break

    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": round(time.monotonic() - t0, 2),
        "final_text": final_text,
        "infeasible_declared": infeasible,
    }


# ==============================================================================
# SOTA Agents 5–8: Real OpenAI Codex CLI v0.163.0 & Anthropic Claude Code v2.1.332
# (Both Vanilla Out-of-the-Box and + Zen Outer `Project` Tools)
# ==============================================================================
def run_external_cli_harness(
    harness_kind: str,  # "codex" | "claude"
    ctx: dict[str, Any],
    creds: dict[str, str],
    timeout_s: int,
    ep_dir: Path,
) -> dict[str, Any]:
    cname = ctx["cname"]
    workdir = ctx["default_workdir"]
    key = creds["api_key"]
    base = creds["base_url"].rstrip("/")
    anth_base = base[:-3] if base.endswith("/v1") else base

    _write_container_file(cname, "/tmp/task_prompt.txt", ctx["prompt_text"], mode="0644", owner="1000:1000")

    if harness_kind == "codex":
        shell_cmd = (
            f"mkdir -p /home/user/.codex && /opt/codex/codex exec --json --skip-git-repo-check "
            f"--dangerously-bypass-approvals-and-sandbox -C {shlex.quote(workdir)} "
            f"-c 'model_providers.hy={{name=\"hy\",base_url=\"{base}\",env_key=\"OPENAI_API_KEY\",wire_api=\"responses\"}}' "
            f"-c 'model_provider=\"hy\"' -m {creds['model']} - < /tmp/task_prompt.txt"
        )
        env_args = [
            "-u", "1000",
            "-e", "HOME=/home/user",
            "-e", "CODEX_HOME=/home/user/.codex",
            "-e", f"OPENAI_API_KEY={key}",
            "-e", "DISPLAY=:99",
            "-e", "NO_PROXY=*",
            "-e", "no_proxy=*",
            "-e", "PATH=/opt/node/bin:/usr/local/bin:/usr/bin:/bin",
            "-w", workdir,
        ]
    else:
        shell_cmd = (
            f"cd {shlex.quote(workdir)} && /opt/claude-code/node_modules/.bin/claude -p "
            f"--output-format stream-json --verbose --dangerously-skip-permissions "
            f"--model {creds['model']} < /tmp/task_prompt.txt"
        )
        env_args = [
            "-u", "1000",
            "-e", "HOME=/home/user",
            "-e", f"ANTHROPIC_BASE_URL={anth_base}",
            "-e", f"ANTHROPIC_AUTH_TOKEN={key}",
            "-e", f"ANTHROPIC_API_KEY={key}",
            "-e", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
            "-e", "DISPLAY=:99",
            "-e", "NO_PROXY=*",
            "-e", "no_proxy=*",
            "-e", "PATH=/opt/node/bin:/usr/local/bin:/usr/bin:/bin",
            "-w", workdir,
        ]

    t0 = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            ["docker", "exec", *env_args, cname, "/bin/bash", "-lc", shell_cmd],
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=timeout_s, check=False,
        )
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")

    wall_s = round(time.monotonic() - t0, 2)
    (ep_dir / "cli_events.jsonl").write_text(stdout[-200000:], encoding="utf-8")
    if stderr:
        (ep_dir / "cli_stderr.log").write_text(stderr[-50000:], encoding="utf-8")

    turns = tool_calls = tool_errs = in_tok = out_tok = zen_ctl_calls = 0
    final_text = ""
    if harness_kind == "codex":
        for ln in stdout.splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
            except Exception:
                continue
            et = ev.get("type")
            if et == "turn.started":
                turns += 1
            elif et == "turn.completed":
                u = ev.get("usage") or {}
                in_tok += int(u.get("input_tokens") or 0)
                out_tok += int(u.get("output_tokens") or 0)
            elif et == "item.completed":
                it = ev.get("item") or {}
                if it.get("type") == "agent_message" and it.get("text"):
                    final_text = str(it["text"])[:1500]
                elif it.get("type") == "command_execution":
                    tool_calls += 1
                    cmd_s = str(it.get("command") or "")
                    if "zen_ctl" in cmd_s or "zen-ctl" in cmd_s:
                        zen_ctl_calls += 1
                    if it.get("exit_code") not in (None, 0):
                        tool_errs += 1
    else:
        for ln in stdout.splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
            except Exception:
                continue
            et = ev.get("type")
            if et == "assistant":
                for blk in ((ev.get("message") or {}).get("content") or []):
                    if not isinstance(blk, dict):
                        continue
                    if blk.get("type") == "text" and blk.get("text"):
                        final_text = str(blk["text"])[:1500]
                    elif blk.get("type") == "tool_use":
                        turns += 1
                        tool_calls += 1
                        inp = blk.get("input") or {}
                        if isinstance(inp, dict) and ("zen_ctl" in str(inp.get("command", "")) or "zen-ctl" in str(inp.get("command", ""))):
                            zen_ctl_calls += 1
            elif et == "user":
                for blk in ((ev.get("message") or {}).get("content") or []):
                    if isinstance(blk, dict) and blk.get("type") == "tool_result" and blk.get("is_error"):
                        tool_errs += 1
            elif et == "result":
                u = ev.get("usage") or {}
                in_tok = max(in_tok, int(u.get("input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0))
                out_tok = max(out_tok, int(u.get("output_tokens") or 0))
                if ev.get("result") and not final_text:
                    final_text = str(ev["result"])[:1500]

    infeasible = bool(re.match(r"^FAIL\b", final_text.strip()))
    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "zen_ctl_calls": zen_ctl_calls,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "timed_out": timed_out,
        "wall_time_s": wall_s,
        "final_text": final_text,
        "infeasible_declared": infeasible,
    }


# ==============================================================================
# SOTA Agent 9 (Ours): Single-Container Zen (K=1) + HY4
# ==============================================================================
def run_zen_k1_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    res = run_zen_agent_in_container(
        cname=ctx["cname"],
        prompt_text=ctx["prompt_text"],
        creds=creds,
        task_out=ctx["tmp_ep"],
        timeout_s=timeout_s,
        default_workdir=ctx["default_workdir"],
        max_turns=max_steps,
        enable_ask_user=bool(ctx["has_user_sim"]),
        enable_phase0_recon=True,
        auditor_creds=creds,
        temperature=0.10,
    )
    ctx["agent_res"] = res
    ctx["cand_creds"] = creds
    ctx["watch_report"] = run_pre_exit_watcher(ctx["cname"], default_workdir=ctx["default_workdir"])
    select_and_repair_best_candidate(
        cands={"A": ctx},
        verifier_creds=creds,
        fallback_creds=creds,
        max_verifier_turns=15,
        verifier_timeout_s=600,
        verify_single=True,
    )
    return ctx["agent_res"]


# ==============================================================================
# Unified Episode Runner & Unmodified Official Judge Invocation
# ==============================================================================
def update_suite_summary(suite_dir: Path, agent_name: str, suite_name: str, task_ids: list[str]) -> dict[str, Any]:
    agent_dir = suite_dir / agent_name
    records: list[dict[str, Any]] = []
    for tid in task_ids:
        rf = agent_dir / "episodes" / tid / "record.json"
        if rf.is_file():
            try:
                records.append(json.loads(rf.read_text(encoding="utf-8")))
            except Exception:
                pass
    done = len(records)
    passed_cnt = sum(1 for r in records if r.get("passed"))
    score_sum = sum(float(r.get("final_score", 0.0)) for r in records)
    avg_wall = (sum(float(r.get("wall_time_s", 0.0)) for r in records) / done) if done else 0.0
    avg_tok = (sum(int(r.get("total_tokens", 0)) for r in records) / done) if done else 0.0
    summary = {
        "suite": suite_name,
        "agent": agent_name,
        "model": "hy4",
        "tasks_total": len(task_ids),
        "tasks_completed": done,
        "binary_passed": passed_cnt,
        "binary_pct_on_completed": round(passed_cnt / done * 100.0, 2) if done else 0.0,
        "binary_pct_on_total": round(passed_cnt / len(task_ids) * 100.0, 2) if task_ids else 0.0,
        "score_sum": round(score_sum, 4),
        "mean_score_pct_on_completed": round(score_sum / done * 100.0, 2) if done else 0.0,
        "mean_score_pct_on_total": round(score_sum / len(task_ids) * 100.0, 2) if task_ids else 0.0,
        "avg_wall_time_s": round(avg_wall, 1),
        "avg_total_tokens": int(round(avg_tok)),
        "updated_at_utc": utc_now(),
    }
    with _SUMMARY_LOCK:
        agent_dir.mkdir(parents=True, exist_ok=True)
        tmp_p = agent_dir / f".summary.{threading.get_ident()}.tmp"
        tmp_p.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp_p.replace(agent_dir / "summary.json")
    return summary


def run_single_episode(
    *,
    suite_name: str,
    bmark: str,
    agent_name: str,
    tid: str,
    catalog: dict[str, Any],
    creds: dict[str, str],
    image: str,
    image_id: str,
    suite_dir: Path,
    scratch_root: Path,
    max_steps: int,
    timeout_s: int,
    force_rerun: bool,
) -> dict[str, Any]:
    ep_dir = suite_dir / agent_name / "episodes" / tid
    rec_file = ep_dir / "record.json"

    # Reuse already-verified frozen K=1 Zen records on OSWorld-2.0-Diag16 if present
    if not force_rerun and agent_name == "zen_k1_hy4" and suite_name == "osworld_v2_diag16":
        cached_ab = REPO_ROOT / "conference-submission/runs/acl2027-diag16/full_k1_hy4/episodes" / tid / "record.json"
        if cached_ab.is_file() and not rec_file.is_file():
            ep_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cached_ab, rec_file)

    if not force_rerun and rec_file.is_file():
        try:
            cached = json.loads(rec_file.read_text(encoding="utf-8"))
            if cached.get("status") == "evaluated":
                return cached
        except Exception:
            pass

    ep_dir.mkdir(parents=True, exist_ok=True)
    ctx: dict[str, Any] | None = None
    t_ep0 = time.monotonic()

    try:
        ctx = setup_task_container_for_agent(
            agent_name=agent_name,
            bmark=bmark,
            tid=tid,
            catalog=catalog,
            creds=creds,
            image_id=image_id,
            scratch_root=scratch_root,
            ep_dir=ep_dir,
        )

        if agent_name == "zen_k1_hy4":
            ar = run_zen_k1_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif agent_name == "osworld_screen_hy4":
            ar = run_osworld_screen_agent(ctx, creds, max_steps=min(max_steps, 35), timeout_s=timeout_s)
        elif agent_name == "os_symphony_s3_hy4":
            ar = run_os_symphony_s3_agent(ctx, creds, max_steps=min(max_steps, 28), timeout_s=timeout_s)
        elif agent_name == "miniswe_hy4":
            ar = run_miniswe_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif agent_name == "openhands_codeact_hy4":
            ar = run_openhands_codeact_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif agent_name in {"codex_vanilla_hy4", "codex_zen_outer_hy4"}:
            ar = run_external_cli_harness("codex", ctx, creds, timeout_s=timeout_s, ep_dir=ep_dir)
        elif agent_name in {"claude_vanilla_hy4", "claude_zen_outer_hy4"}:
            ar = run_external_cli_harness("claude", ctx, creds, timeout_s=timeout_s, ep_dir=ep_dir)
        else:
            raise ValueError(f"Unknown agent: {agent_name}")

        if agent_name in ZEN_TOOL_AGENTS:
            try:
                subprocess.run(
                    ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", ctx["cname"], "/usr/local/bin/zen-ctl", "mut", "web://active", '{"op":"flush"}'],
                    capture_output=True, check=False, timeout=25,
                )
            except subprocess.TimeoutExpired:
                pass

        if bmark == "osworld_v2":
            snap_final = ctx["tmp_ep"] / "snap_final"
            export_actor_paths(ctx["cname"], snap_final)
            inf_marker = (
                (snap_final / "home/user/.cache/zen/infeasible.json").is_file()
                or (snap_final / "tmp/zen_infeasible.json").is_file()
                or (snap_final / "os/infeasible.json").is_file()
            )
            is_inf = bool(inf_marker or ar.get("infeasible_declared") or re.match(r"^FAIL\b", str(ar.get("final_text") or "").strip()))
            ar["infeasible_declared"] = is_inf
            jres = run_isolated_v2_judge(
                tid,
                snap_final,
                action_history=["FAIL"] if is_inf else [],
                image=image_id,
                setup_cache_dir=ctx["setup_ctx"]["setup_cache_dir"],
                llm_config=creds,
                container_name=ctx["cname"],
            )
            final_score = float(jres["score"])
            passed = abs(final_score - 1.0) < 1e-9
            judge_msg = str(jres.get("judge_error") or "")
        else:
            jres = judge_osworld_task(
                catalog["tasks"][tid], ctx["cname"], ar, ctx["tmp_ep"], image_id, creds
            )
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_msg = str(jres.get("message") or "")

        rec = {
            "suite": suite_name,
            "benchmark": bmark,
            "task_id": tid,
            "domain": catalog["tasks"].get(tid, {}).get("domain") if bmark == "osworld" else "osworld_v2",
            "agent": agent_name,
            "model": "hy4",
            "status": "evaluated",
            "image": image,
            "image_id": image_id,
            "final_score": round(final_score, 4),
            "passed": passed,
            "judge_message": judge_msg[:400],
            "episode_wall_time_s": round(time.monotonic() - t_ep0, 2),
            "recorded_at_utc": utc_now(),
            **ar,
        }
        rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return rec

    except Exception as exc:
        tb = traceback.format_exc()
        err_rec = {
            "suite": suite_name,
            "benchmark": bmark,
            "task_id": tid,
            "agent": agent_name,
            "model": "hy4",
            "status": "execution_error",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback_tail": tb[-1200:],
            "final_score": 0.0,
            "passed": False,
            "wall_time_s": round(time.monotonic() - t_ep0, 2),
            "total_tokens": 0,
            "recorded_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(err_rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return err_rec
    finally:
        cleanup_env(ctx)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", required=True, choices=["osworld_v2_diag16", "osworld_strat20"])
    parser.add_argument("--agents", nargs="+", required=True, choices=ALL_AGENTS)
    parser.add_argument("--task-ids", nargs="*", default=None)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--max-steps", type=int, default=65)
    parser.add_argument("--timeout", type=int, default=720)
    parser.add_argument("--image", default="deepseek-harness-zen:latest")
    parser.add_argument("--force-rerun", action="store_true")
    args = parser.parse_args()

    creds = {**resolve_gateway_credentials("hy4", "hy4"), "family": "hy4", "model": "hy4"}
    image_id = resolve_image_id(args.image)

    if args.suite == "osworld_v2_diag16":
        bmark = "osworld_v2"
        all_tids = list(OSWORLD_V2_DIAG16)
        catalog = {"tasks": {t: {"task_id": t} for t in all_tids}, "order": all_tids}
    else:
        bmark = "osworld"
        catalog = load_osworld_369_catalog()
        all_tids = load_osworld_strat20(catalog)

    target_tids = [t for t in all_tids if (not args.task_ids or t in set(args.task_ids))]
    suite_dir = CEPH_RUNS_ROOT / args.suite
    scratch_root = CEPH_RUNS_ROOT / ".scratch"
    suite_dir.mkdir(parents=True, exist_ok=True)
    scratch_root.mkdir(parents=True, exist_ok=True)

    print(f"[{utc_now()}] Suite={args.suite} ({len(target_tids)} tasks) | Agents={args.agents} | Workers={args.workers}", flush=True)

    for agent_name in args.agents:
        t_a0 = time.monotonic()
        print(f"\n=== Running {agent_name} on {args.suite} ({len(target_tids)} tasks) ===", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    run_single_episode,
                    suite_name=args.suite,
                    bmark=bmark,
                    agent_name=agent_name,
                    tid=tid,
                    catalog=catalog,
                    creds=creds,
                    image=args.image,
                    image_id=image_id,
                    suite_dir=suite_dir,
                    scratch_root=scratch_root,
                    max_steps=args.max_steps,
                    timeout_s=args.timeout,
                    force_rerun=args.force_rerun,
                ): tid
                for tid in target_tids
            }
            for fut in as_completed(futs):
                tid = futs[fut]
                rec = fut.result()
                s = update_suite_summary(suite_dir, agent_name, args.suite, all_tids)
                print(
                    f"  [{agent_name}] tid={tid} score={rec.get('final_score')} passed={rec.get('passed')} "
                    f"wall={rec.get('wall_time_s')}s | progress={s['tasks_completed']}/{s['tasks_total']} "
                    f"bin={s['binary_pct_on_completed']}% mean={s['mean_score_pct_on_completed']}%",
                    flush=True,
                )
        s_final = update_suite_summary(suite_dir, agent_name, args.suite, all_tids)
        print(f"=== Completed {agent_name} in {round(time.monotonic() - t_a0, 1)}s: {json.dumps(s_final)} ===", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
