#!/usr/bin/env python3
"""Shared container, X11, user-simulator, disk-headroom, and summary/CSV helpers for `zen.eval.run_suite`."""
from __future__ import annotations

import ast
from collections import defaultdict
import csv
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import statistics
import subprocess
import threading
import time
from typing import Any

from zen.agent.runner import call_chat_completions, write_container_root_file

ZEN_REPO = Path(__file__).resolve().parents[2]
AGENTICOS_ROOT = ZEN_REPO.parent
BENCH_REPO = AGENTICOS_ROOT / "benchmarks"
CEPH_REPOS = BENCH_REPO / "data/cache_2026/2026-repos"
GUI_DESKTOP_BACKUP_TAR = BENCH_REPO / "data/cache_2026/docker_images_backup/gui_desktop_images.tar.gz"
NODE_REAL = Path("/root/node-v24-disk") if Path("/root/node-v24-disk").is_dir() else Path("/data/tmp/node-v24")
UV_BIN_DIR = Path("/data/tmp/uv-bin")
PYTHON312_DIR = AGENTICOS_ROOT / "resources/runtimes/osworld-python/cpython-3.12.15-linux-x86_64-gnu"

SUMMARY_LOCK = threading.Lock()
SETUP_AST_LOCK = threading.Lock()
DISK_GUARD_LOCK = threading.Lock()
PULL_LOCK = threading.Lock()

ABLATION_ARMS: dict[str, dict[str, Any]] = {
    "arm1_base_bash_cli": {
        "enable_dispatcher": False,
        "subgoal_inject_pinned_facts": False,
        "enable_anchor": False,
        "anchor_mode": "sliding_truncate",
        "enable_verifier": False,
        "verifier_stage_b_mode": "narration_blind_fresh_context",
        "enable_snapshot_rollback": False,
    },
    "arm2_plus_dispatcher": {
        "enable_dispatcher": True,
        "subgoal_inject_pinned_facts": False,
        "enable_anchor": False,
        "anchor_mode": "sliding_truncate",
        "enable_verifier": False,
        "verifier_stage_b_mode": "narration_blind_fresh_context",
        "enable_snapshot_rollback": False,
    },
    "arm3_dispatcher_lossy_llm_summary": {
        "enable_dispatcher": True,
        "subgoal_inject_pinned_facts": False,
        "enable_anchor": True,
        "anchor_mode": "llm_summary",
        "enable_verifier": False,
        "verifier_stage_b_mode": "narration_blind_fresh_context",
        "enable_snapshot_rollback": False,
    },
    "arm4_dispatcher_lossless_anchor": {
        "enable_dispatcher": True,
        "subgoal_inject_pinned_facts": True,
        "enable_anchor": True,
        "anchor_mode": "lossless_pin_fact",
        "enable_verifier": False,
        "verifier_stage_b_mode": "narration_blind_fresh_context",
        "enable_snapshot_rollback": False,
    },
    "arm5_full_zen": {
        "enable_dispatcher": True,
        "subgoal_inject_pinned_facts": True,
        "enable_anchor": True,
        "anchor_mode": "lossless_pin_fact",
        "enable_verifier": True,
        "verifier_stage_b_mode": "narration_blind_fresh_context",
        "enable_snapshot_rollback": True,
    },
    "diag_same_context_self_review": {
        "enable_dispatcher": True,
        "subgoal_inject_pinned_facts": True,
        "enable_anchor": True,
        "anchor_mode": "lossless_pin_fact",
        "enable_verifier": True,
        "verifier_stage_b_mode": "same_context_actor_history",
        "enable_snapshot_rollback": True,
    },
    "diag_unanchored_subgoal": {
        "enable_dispatcher": True,
        "subgoal_inject_pinned_facts": False,
        "enable_anchor": True,
        "anchor_mode": "lossless_pin_fact",
        "enable_verifier": True,
        "verifier_stage_b_mode": "narration_blind_fresh_context",
        "enable_snapshot_rollback": True,
    },
}

GVC_WORKFLOW_MAP = {
    "gimp": "Vis.", "krita": "Vis.", "drawio": "Vis.",
    "audacity": "Aud.", "musescore3": "Aud.",
    "obsidian": "Know.", "zotero": "Know.",
    "freecad": "CAD.", "cloudcompare": "CAD.",
    "renderdoc": "Gra.",
    "libreoffice_writer": "Doc.",
    "shotcut": "Vid.", "obs": "Vid.",
    "libreoffice_calc": "Sheet.",
    "libreoffice_impress": "Slide.",
    "zoom": "Comm.",
    "godot4": "Game",
    "chrome": "Web",
}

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

PYAUTOGUI_SHIM_PY = r'''"""Pure X11/xdotool/scrot/ImageMagick-backed pyautogui implementation for Linux containers."""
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
        if ln.startswith("X="): x = int(ln[2:])
        elif ln.startswith("Y="): y = int(ln[2:])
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

def rightClick(x=None, y=None, **_kw):
    click(x=x, y=y, clicks=1, button="right")

def dragTo(x, y, duration=0.2, button="left", **_kw):
    b = _BTN_MAP.get(str(button).lower(), "1")
    _xdo("mousedown", b); time.sleep(0.08)
    _xdo("mousemove", "--sync", int(x), int(y)); time.sleep(0.08)
    _xdo("mouseup", b)

def scroll(clicks, x=None, y=None, **_kw):
    if x is not None and y is not None:
        _xdo("mousemove", "--sync", int(x), int(y))
    c = int(clicks)
    if c == 0: return
    btn = "4" if c > 0 else "5"
    steps = min(25, max(1, abs(c) if abs(c) <= 15 else abs(c) // 40 + 1))
    for _ in range(steps):
        _xdo("click", btn)

def write(message, interval=0.01, **_kw):
    if not message: return
    env = dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":99"))
    subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "12", "--", str(message)], env=env, check=False, capture_output=True, timeout=30)

typewrite = write

def press(keys, presses=1, interval=0.05, **_kw):
    klist = [keys] if isinstance(keys, str) else list(keys)
    for _ in range(max(1, int(presses))):
        for k in klist:
            _xdo("key", "--clearmodifiers", _k(k))

def hotkey(*args, **_kw):
    if args:
        _xdo("key", "--clearmodifiers", "+".join(_k(a) for a in args))

def screenshot(imageFilename=None):
    out = imageFilename or "/tmp/_pyauto_shot.png"
    env = dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":99"))
    r = subprocess.run(["scrot", "-z", "-o", str(out)], env=env, check=False, capture_output=True, timeout=15)
    if r.returncode != 0 or not os.path.isfile(out):
        subprocess.run(["import", "-window", "root", str(out)], env=env, check=False, capture_output=True, timeout=15)
    return Image.open(out)
'''


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def safe_slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(s)).strip("_")[:78]


def resolve_image_id(image: str) -> str:
    p = subprocess.run(["docker", "image", "inspect", image, "--format", "{{.Id}}"], text=True, capture_output=True, check=True)
    return p.stdout.strip()


def runtime_zen_mounts() -> list[str]:
    return [
        "-v", f"{ZEN_REPO / 'zen/__init__.py'}:/opt/zen-root/zen/__init__.py:ro",
        "-v", f"{ZEN_REPO / 'zen/agent'}:/opt/zen-root/zen/agent:ro",
        "-v", f"{ZEN_REPO / 'zen/bin'}:/opt/zen-root/zen/bin:ro",
        "-v", f"{ZEN_REPO / 'zen/tools'}:/opt/zen-root/zen/tools:ro",
    ]


def decontaminate_container(cname: str) -> None:
    wipe_sh = (
        "pkill -9 -f 'agentosd|browserd|zen-ctl|domain_ctl' 2>/dev/null || true; "
        "rm -rf /opt/agentos /opt/zen-root /usr/lib/agentos /usr/share/agentos /var/lib/agentos /run/agentos /os "
        "/usr/local/bin/agentos /usr/local/bin/os /usr/local/bin/zen-ctl /usr/local/bin/zen_ctl /usr/local/bin/domain_ctl "
        "/usr/local/sbin/zen-ctl /usr/local/sbin/zen_ctl /usr/local/sbin/domain_ctl "
        "/home/user/AGENTS.md /home/user/CLAUDE.md /workspace/AGENTS.md /workspace/CLAUDE.md "
        "/testbed/AGENTS.md /testbed/CLAUDE.md /root/AGENTS.md /root/CLAUDE.md "
        "/home/user/.agents /home/agent/.agents /root/.agents 2>/dev/null || true"
    )
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", wipe_sh], check=False, capture_output=True, timeout=25)


def ensure_x11_99(cname: str) -> None:
    setup_sh = (
        "mkdir -p /tmp/.X11-unix /run/agentos /run/user/1000 && chmod 1777 /tmp/.X11-unix && chmod 0700 /run/user/1000 && chown 1000:1000 /run/user/1000 2>/dev/null || true; "
        "if [ ! -S /run/agentos/dbus.sock ] && command -v dbus-daemon >/dev/null 2>&1; then "
        "  dbus-daemon --session --address=unix:path=/run/agentos/dbus.sock --fork --nopidfile >/dev/null 2>&1 || true; "
        "fi; "
        "[ -S /run/agentos/dbus.sock ] && ln -sfn /run/agentos/dbus.sock /run/user/1000/bus || true; "
        "if [ ! -S /tmp/.X11-unix/X99 ]; then "
        "  rm -f /tmp/.X99-lock; "
        "  nohup Xvfb :99 -screen 0 1920x1080x24 -ac +extension GLX +render -noreset >/tmp/xvfb.log 2>&1 </dev/null & "
        "  for i in $(seq 1 40); do [ -S /tmp/.X11-unix/X99 ] && break; sleep 0.1; done; "
        "fi; "
        "if ! pgrep -x openbox >/dev/null 2>&1; then "
        "  DISPLAY=:99 nohup openbox >/tmp/openbox.log 2>&1 </dev/null & "
        "  sleep 0.3; "
        "fi"
    )
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-c", setup_sh], check=False, capture_output=True, timeout=30)


def materialize_visual_windows(cname: str, public_task: dict[str, Any]) -> None:
    write_container_root_file(cname, "/usr/lib/python3/dist-packages/pyautogui.py", PYAUTOGUI_SHIM_PY, mode="0644")
    launched = [str(a).lower() for a in (public_task.get("launched_apps") or [])]
    inputs = [str(x.get("path") or x) for x in (public_task.get("inputs") or [])]
    urls = public_task.get("start_url") or []
    if isinstance(urls, str):
        urls = [urls]
    cmds: list[str] = []
    launched_joined = " ".join(launched)
    for fp in inputs[:3]:
        low = fp.lower()
        qfp = shlex.quote(fp)
        if low.endswith((".mp4", ".mkv", ".avi", ".mp3", ".wav")) and "vlc" in launched_joined:
            cmds.append(f"pgrep -x vlc >/dev/null || (DISPLAY=:99 nohup vlc {qfp} >/tmp/vlc_gui.log 2>&1 </dev/null &)")
    for app in launched:
        if "thunderbird" in app:
            cmds.append("pgrep -x thunderbird >/dev/null || (DISPLAY=:99 nohup thunderbird >/tmp/tb_gui.log 2>&1 </dev/null &)")
        elif "code" in app or "vscode" in app:
            target = shlex.quote(inputs[0]) if inputs else "/home/user"
            cmds.append(f"pgrep -f '/usr/share/code/code' >/dev/null || (DISPLAY=:99 nohup code --no-sandbox --user-data-dir=/home/user/.config/Code {target} >/tmp/code_gui.log 2>&1 </dev/null &)")
        elif "chrome" in app or "chromium" in app:
            u_arg = shlex.quote(urls[0]) if urls else "about:blank"
            cmds.append(
                f"[ -S /run/agentos/browser.sock ] || pgrep -f 'chromium|chrome' >/dev/null || "
                f"(DISPLAY=:99 nohup google-chrome --no-sandbox --window-size=1920,1080 --remote-debugging-port=9222 {u_arg} >/tmp/chrome_gui.log 2>&1 </dev/null &)"
            )
        elif "vlc" in app:
            cmds.append("pgrep -x vlc >/dev/null || (DISPLAY=:99 nohup vlc >/tmp/vlc_gui.log 2>&1 </dev/null &)")
    if cmds:
        subprocess.run(
            ["docker", "exec", "-u", "1000", "-e", "DISPLAY=:99", "-e", "HOME=/home/user", cname, "/bin/bash", "-lc", "; ".join(cmds) + "; sleep 2.2"],
            capture_output=True, check=False, timeout=25,
        )
    subprocess.run(
        ["docker", "exec", "-u", "1000", "-e", "DISPLAY=:99", cname, "/bin/bash", "-lc",
         "for wid in $(wmctrl -l 2>/dev/null | awk '{print $1}'); do wmctrl -ir \"$wid\" -b add,maximized_vert,maximized_horz 2>/dev/null || true; done"],
        capture_output=True, check=False, timeout=10,
    )


def build_public_prompt(public_task: dict[str, Any], has_user_sim: bool = False) -> str:
    parts = [f"### Task Instruction\n{public_task['instruction']}"]
    if public_task.get("launched_apps"):
        parts.append("### Active Desktop Applications Open at Task Start\n" + "\n".join(f"- `{a}`" for a in public_task["launched_apps"]))
    if public_task.get("setup_ui_actions"):
        parts.append("### Initial UI Actions Performed During Setup\n" + "\n".join(f"- `{a}`" for a in public_task["setup_ui_actions"]))
    if public_task.get("inputs"):
        files_s = ", ".join(str(x.get("path") or x) for x in public_task["inputs"])
        parts.append(f"### Staged Input Files\n{files_s}")
    if public_task.get("start_url"):
        urls = public_task["start_url"] if isinstance(public_task["start_url"], list) else [public_task["start_url"]]
        parts.append("### Initial Authenticated Browser Tabs (`web://active` / CDP `127.0.0.1:9222`)\n" + "\n".join(f"- {u}" for u in urls))
    if has_user_sim or public_task.get("has_user_simulator"):
        parts.append(
            "### Interactive User Channel (Active)\n"
            "An interactive user simulator holds private user preferences or missing facts not present in local files. "
            "Call `ask_user` (or `/usr/local/bin/ask_user \"<question>\"`) concisely whenever clarification is needed."
        )
    return "\n\n".join(parts)


def extract_v2_user_simulator_cfg(tid: str, v2_meta: dict[str, Any], v2_tasks_dir: Path) -> dict[str, Any] | None:
    if isinstance(v2_meta.get("user_simulator"), dict):
        return dict(v2_meta["user_simulator"])
    task_p = v2_tasks_dir / f"task_{tid}.py"
    if not task_p.is_file():
        return None
    try:
        tree = ast.parse(task_p.read_text(encoding="utf-8"))
        env: dict[str, Any] = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                try:
                    env[node.targets[0].id] = ast.literal_eval(node.value)
                except Exception:
                    pass
        cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name.startswith("Task")), None)
        if cls is None:
            return None
        for node in cls.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                try:
                    env[node.targets[0].id] = ast.literal_eval(node.value)
                except Exception:
                    pass
        for node in cls.body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "user_simulator"
                and isinstance(node.value, ast.Dict)
            ):
                out: dict[str, Any] = {}
                for k_node, v_node in zip(node.value.keys, node.value.values):
                    if isinstance(k_node, ast.Constant):
                        if isinstance(v_node, ast.Constant):
                            out[str(k_node.value)] = v_node.value
                        elif isinstance(v_node, ast.Name) and v_node.id in env:
                            out[str(k_node.value)] = env[v_node.id]
                if out:
                    return out
    except Exception:
        return None
    return None


def make_stateful_user_sim_responder() -> Any:
    conv_msgs: list[dict[str, Any]] = []
    lock = threading.Lock()

    def _responder(question: str, sim_cfg: dict[str, Any], instruction: str, creds: dict[str, str]) -> str:
        knowledge = str(sim_cfg.get("knowledge", ""))
        persona = str(sim_cfg.get("persona") or "")
        sys_prompt = (
            "You are a user interacting with a computer assistant performing a task on your behalf.\n"
            + (f"\nPersona: {persona}\n" if persona else "")
            + (f"\nYour instruction: {instruction}\n" if instruction else "")
            + f"\nYour known information:\n{knowledge}\n\n"
            "Rules:\n"
            "- Answer based ONLY on your known information above.\n"
            "- If asked for information NOT listed above, say you don't know or don't have it.\n"
            "- Keep responses concise and natural — one or two sentences at most."
        )
        with lock:
            if not conv_msgs:
                conv_msgs.append({"role": "system", "content": sys_prompt})
            conv_msgs.append({"role": "user", "content": question})
            req_msgs = list(conv_msgs)
        resp, _ = call_chat_completions(creds=creds, messages=req_msgs, tools=[], max_tokens=4096, temperature=0.0, timeout_s=120.0)
        msg = ((resp.get("choices") or [{}])[0].get("message") or {})
        ans = str(msg.get("content") or "").strip() or str(msg.get("reasoning_content") or "").strip()[-400:]
        with lock:
            conv_msgs.append({"role": "assistant", "content": ans})
        return ans

    return _responder


def ensure_gui_desktop_image_loaded(tag: str = "gui-synth-env-desktop:latest") -> str:
    chk = subprocess.run(["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
    if chk.returncode == 0 and chk.stdout.strip():
        return chk.stdout.strip()
    if not GUI_DESKTOP_BACKUP_TAR.is_file():
        raise FileNotFoundError(f"Desktop benchmark image `{tag}` not loaded and backup tar not found at {GUI_DESKTOP_BACKUP_TAR}")
    ensure_data_disk_headroom(min_free_gb=18.0)
    print(f"[Docker Load] Loading `{tag}` from {GUI_DESKTOP_BACKUP_TAR} ...", flush=True)
    subprocess.run(["docker", "load", "-i", str(GUI_DESKTOP_BACKUP_TAR)], check=True, timeout=900)
    return resolve_image_id(tag)


def ensure_data_disk_headroom(min_free_gb: float = 16.0) -> None:
    if not Path("/data").exists():
        return
    for _ in range(10):
        if shutil.disk_usage("/data").free / (1024 ** 3) >= min_free_gb:
            return
        with DISK_GUARD_LOCK:
            if shutil.disk_usage("/data").free / (1024 ** 3) >= min_free_gb:
                return
            ps = set(subprocess.run(["docker", "ps", "-a", "--format", "{{.Image}}"], text=True, capture_output=True, check=False).stdout.splitlines())
            imgs = subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}\t{{.ID}}"], text=True, capture_output=True, check=False).stdout.splitlines()
            for ln in imgs:
                if "\t" not in ln:
                    continue
                tag, iid = ln.split("\t", 1)
                if tag.startswith((
                    "ghcr.io/epoch-research/swe-bench.eval.", "alexgshaw/", "benchflow/", "tb2-local-",
                    "sb-task-", "zhangyiiiiii/", "bugswarm/", "continuumio/", "jupyter/", "r-base:", "rust:", "golang:",
                )) and tag not in ps and iid not in ps:
                    subprocess.run(["docker", "rmi", tag], capture_output=True, check=False, timeout=35)
            subprocess.run(["docker", "image", "prune", "-f"], capture_output=True, check=False, timeout=30)
        if shutil.disk_usage("/data").free / (1024 ** 3) >= min_free_gb:
            return
        time.sleep(3.0)


def task_spec_sha256(t: dict[str, Any]) -> str:
    canonical = {
        "id": t["id"],
        "app": t["app"],
        "task": t.get("task_fair") or t.get("task"),
        "env": t.get("env") or {},
        "verification": t.get("verification") or [],
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def run_harbor_verifier(cname: str, host_verifier_dir: Path, mount_dest: str, workdir: str, ep_dir: Path, timeout_s: int = 300) -> tuple[bool, float, str]:
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", f"mkdir -p '{mount_dest}' /logs/verifier /root/.local/bin"], check=True, capture_output=True, timeout=20)
    subprocess.run(["docker", "cp", f"{host_verifier_dir}/.", f"{cname}:{mount_dest}/"], check=True, capture_output=True, timeout=30)
    if mount_dest == "/verifier":
        subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", "[ -e /tests ] || ln -s /verifier /tests"], check=False, capture_output=True, timeout=10)
    if UV_BIN_DIR.is_dir():
        subprocess.run(["docker", "cp", f"{UV_BIN_DIR}/.", f"{cname}:/root/.local/bin/"], check=False, capture_output=True, timeout=20)
    run_cmd = (
        f"chmod +x {mount_dest}/test.sh 2>/dev/null || true; "
        "export PATH=\"/root/.local/bin:$PATH\"; "
        "if [ -x /root/.local/bin/uvx ] && [ -x /root/.local/bin/uv ]; then "
        "  cat > /root/.local/bin/env <<'EOF'\nexport PATH=\"/root/.local/bin:$PATH\"\nEOF\n"
        f"  sed -i 's|curl -LsSf https://astral.sh/uv/.*install.sh.*|true|g' {mount_dest}/test.sh 2>/dev/null || true; "
        "fi; "
        f"cd \"{workdir}\" && bash {mount_dest}/test.sh"
    )
    try:
        vproc = subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", run_cmd], text=True, capture_output=True, check=False, timeout=timeout_s)
        (ep_dir / "verifier.log").write_text((vproc.stdout or "") + "\n--- STDERR ---\n" + (vproc.stderr or ""), encoding="utf-8")
    except subprocess.TimeoutExpired as exc:
        (ep_dir / "verifier.log").write_text(f"Verifier timed out after {timeout_s}s: {exc}", encoding="utf-8")
        return False, 0.0, f"verifier_timeout_{timeout_s}s"

    rew_proc = subprocess.run(
        ["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", "cat /logs/verifier/reward.txt 2>/dev/null || cat /logs/verifier/reward.json 2>/dev/null || echo ''"],
        text=True, capture_output=True, check=False, timeout=15,
    )
    raw = (rew_proc.stdout or "").strip()
    score = 0.0
    if raw:
        try:
            if raw.startswith("{"):
                jd = json.loads(raw)
                score = float(jd.get("reward", jd.get("score", 0.0)))
            else:
                score = float(raw.splitlines()[-1].strip())
        except Exception:
            score = 0.0
    return (score >= 0.999999), score, f"reward={raw[:80]}"


def write_standard_summary_and_csv(
    *,
    suite: str,
    agent_name: str,
    model_name: str,
    denom: int,
    out_dir: Path,
    extra_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with SUMMARY_LOCK:
        eps_dir = out_dir / "episodes"
        records: list[dict[str, Any]] = []
        if eps_dir.is_dir():
            for d in sorted(eps_dir.iterdir()):
                rf = d / "record.json"
                if d.is_dir() and rf.is_file():
                    try:
                        records.append(json.loads(rf.read_text(encoding="utf-8")))
                    except Exception:
                        pass

        evaluated = [r for r in records if r.get("status") == "evaluated"]
        blocked = [r for r in records if str(r.get("status", "")).startswith("blocked_")]
        errors = [r for r in records if r.get("status") in {"error_runtime", "execution_error"}]
        passed_cnt = sum(1 for r in records if r.get("passed"))
        score_sum = sum(float(r.get("final_score", 0.0) or 0.0) for r in records)
        wt = [float(r.get("wall_time_s", 0.0)) for r in evaluated if float(r.get("wall_time_s", 0.0)) > 0]
        tok = [int(r.get("total_tokens", 0)) for r in records]
        n = len(records)

        summary: dict[str, Any] = {
            "updated_at_utc": utc_now(),
            "benchmark": suite,
            "agent": agent_name,
            "model": model_name,
            "official_denominator": denom,
            "completed_records": n,
            "remaining_tasks": max(0, denom - n),
            "evaluated_count": len(evaluated),
            "blocked_count": len(blocked),
            "runtime_error_count": len(errors),
            "passed_binary": passed_cnt,
            "pass_rate_on_completed_pct": round(passed_cnt / n * 100.0, 2) if n else 0.0,
            "pass_rate_pct": round(passed_cnt / denom * 100.0, 2) if denom else 0.0,
            "mean_score_on_completed_pct": round(score_sum / n * 100.0, 2) if n else 0.0,
            "mean_score_pct": round(score_sum / denom * 100.0, 2) if denom else 0.0,
            "binary_full108_pct": round(passed_cnt / denom * 100.0, 2) if denom == 108 else None,
            "partial_full108_pct": round(score_sum / denom * 100.0, 2) if denom == 108 else None,
            "score_sum": round(score_sum, 4),
            "mean_wall_time_s": round(statistics.mean(wt), 2) if wt else 0.0,
            "median_wall_time_s": round(statistics.median(wt), 2) if wt else 0.0,
            "mean_total_tokens": round(statistics.mean(tok), 1) if tok else 0.0,
            "timeouts": sum(1 for r in evaluated if r.get("timed_out")),
        }
        if denom != 108:
            summary.pop("binary_full108_pct", None)
            summary.pop("partial_full108_pct", None)

        if any(r.get("workflow") for r in records):
            by_wf: dict[str, list[dict[str, Any]]] = defaultdict(list)
            by_app: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for r in records:
                by_wf[str(r.get("workflow") or "Other")].append(r)
                by_app[str(r.get("app") or "unknown")].append(r)
            summary["workflow_breakdown"] = {
                wf: {
                    "count": len(rs),
                    "passed": sum(1 for x in rs if x.get("passed")),
                    "full_pass_rate_pct": round(sum(1 for x in rs if x.get("passed")) / len(rs) * 100.0, 2),
                    "avg_reward_pct": round(sum(float(x.get("final_score", 0.0)) for x in rs) / len(rs) * 100.0, 2),
                }
                for wf, rs in sorted(by_wf.items())
            }
            summary["app_breakdown"] = {
                ap: {
                    "count": len(rs),
                    "passed": sum(1 for x in rs if x.get("passed")),
                    "full_pass_rate_pct": round(sum(1 for x in rs if x.get("passed")) / len(rs) * 100.0, 2),
                    "avg_reward_pct": round(sum(float(x.get("final_score", 0.0)) for x in rs) / len(rs) * 100.0, 2),
                }
                for ap, rs in sorted(by_app.items())
            }

        if suite in {"osworld_v1_full369", "osworld_v1", "osworld_verified"}:
            ver_recs = [r for r in records if not r.get("is_gdrive_oauth_blocked")]
            n_ver = len(ver_recs)
            p_ver = sum(1 for r in ver_recs if r.get("passed"))
            m_ver = sum(float(r.get("final_score", 0.0) or 0.0) for r in ver_recs)
            by_dom: dict[str, list[float]] = defaultdict(list)
            for r in ver_recs:
                by_dom[str(r.get("domain") or "other")].append(float(r.get("final_score", 0.0) or 0.0))
            summary["osworld_verified_361"] = {
                "denominator": 361,
                "completed": n_ver,
                "passed_binary": p_ver,
                "binary_full361_pct": round(p_ver / 361.0 * 100.0, 2),
                "mean_full361_pct": round(m_ver / 361.0 * 100.0, 2),
            }
            summary["domain_breakdown_verified"] = {
                dom: {
                    "count": len(vals),
                    "binary_pct": round(sum(1 for v in vals if v >= 0.9999) / len(vals) * 100.0, 2),
                    "mean_pct": round(sum(vals) / len(vals) * 100.0, 2),
                }
                for dom, vals in sorted(by_dom.items())
            }

        if extra_meta:
            summary.update(extra_meta)

        out_dir.mkdir(parents=True, exist_ok=True)
        tmp_s = out_dir / f".summary.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp_s.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp_s.replace(out_dir / "summary.json")

        csv_tmp = out_dir / f".per_task.{os.getpid()}.{threading.get_ident()}.tmp"
        with csv_tmp.open("w", encoding="utf-8", newline="") as f_csv:
            w = csv.writer(f_csv)
            w.writerow(["task_id", "status", "passed", "final_score", "wall_time_s", "turns", "total_tokens", "domain_or_app"])
            for r in sorted(records, key=lambda x: str(x.get("task_id", ""))):
                w.writerow([
                    r.get("task_id", ""),
                    r.get("status", ""),
                    int(bool(r.get("passed"))),
                    round(float(r.get("final_score", 0.0) or 0.0), 4),
                    round(float(r.get("wall_time_s", 0.0) or 0.0), 2),
                    int(r.get("turns", 0) or 0),
                    int(r.get("total_tokens", 0) or 0),
                    r.get("domain") or r.get("app") or r.get("category") or "",
                ])
        csv_tmp.replace(out_dir / f"{suite}_per_task.csv")
        return summary
