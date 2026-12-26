#!/usr/bin/env python3
"""On-Demand Headless Virtual Display & Desktop Session Bus Daemon (`zen-displayd`).

Provides a lightweight headless X11 framebuffer (`Xvfb :99`, 1920x1080x24), session
D-Bus (`dbus-daemon` at `/run/agentos/dbus.sock`), and window manager (`openbox`) so
headless CLI/programmatic agents can execute tools requiring an X11 display, system
clipboard (`xclip`/`xsel`), `dconf`/`gsettings` schemas, window geometry (`wmctrl`/`xdotool`),
or batch graphical engines (`libreoffice`, `gimp`, `vlc`, `chromium`) without human GUI hardware.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
from typing import Any


RUN_DIR = Path(os.environ.get("AGENTOS_RUN_DIR", "/run/agentos"))
STATE_FILE = RUN_DIR / "display.json"
ENV_FILE = RUN_DIR / "display.env"
DBUS_SOCK = RUN_DIR / "dbus.sock"
DEFAULT_DISPLAY = os.environ.get("AGENTOS_DISPLAY", ":99")
DEFAULT_SCREEN = os.environ.get("AGENTOS_SCREEN_GEOMETRY", "1920x1080x24")


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _x11_socket_ready(display: str) -> bool:
    num = display.lstrip(":").split(".")[0]
    return Path(f"/tmp/.X11-unix/X{num}").exists()


def status() -> dict[str, Any]:
    state: dict[str, Any] = {}
    if STATE_FILE.is_file():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    disp = str(state.get("display") or DEFAULT_DISPLAY)
    xvfb_pid = state.get("xvfb_pid")
    wm_pid = state.get("wm_pid")
    dbus_addr = state.get("dbus_address") or (f"unix:path={DBUS_SOCK}" if DBUS_SOCK.exists() else None)
    ready = _x11_socket_ready(disp) and (_pid_alive(xvfb_pid) or _x11_socket_ready(disp))
    return {
        "alive": ready,
        "display": disp,
        "geometry": state.get("geometry", DEFAULT_SCREEN),
        "xvfb_pid": xvfb_pid if _pid_alive(xvfb_pid) else None,
        "wm_pid": wm_pid if _pid_alive(wm_pid) else None,
        "dbus_address": dbus_addr if DBUS_SOCK.exists() else None,
    }


def ensure(display: str = DEFAULT_DISPLAY, geometry: str = DEFAULT_SCREEN) -> dict[str, Any]:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    cur = status()
    xvfb_pid = cur.get("xvfb_pid")
    wm_pid = cur.get("wm_pid")

    # 1. Session D-Bus daemon for gsettings / dconf / EDS persistence
    dbus_addr = f"unix:path={DBUS_SOCK}"
    if not DBUS_SOCK.exists() and shutil.which("dbus-daemon"):
        subprocess.run(
            [
                "dbus-daemon",
                "--session",
                f"--address={dbus_addr}",
                "--fork",
                "--nopidfile",
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    # Standard XDG /run/user/1000/bus symlink for scripts hardcoding Ubuntu session bus path
    xdg_run = Path("/run/user/1000")
    try:
        xdg_run.mkdir(parents=True, exist_ok=True)
        if os.geteuid() == 0:
            os.chown(xdg_run, 1000, 1000)
        xdg_run.chmod(0o700)
        bus_link = xdg_run / "bus"
        if bus_link.is_symlink() or bus_link.exists():
            if bus_link.resolve() != DBUS_SOCK.resolve():
                bus_link.unlink()
        if not bus_link.exists():
            os.symlink(DBUS_SOCK, bus_link)
    except OSError:
        pass

    # 2. Virtual framebuffer Xvfb
    if not _x11_socket_ready(display):
        xvfb_bin = shutil.which("Xvfb")
        if not xvfb_bin:
            raise RuntimeError("Xvfb binary is not installed")
        num = display.lstrip(":").split(".")[0]
        lock_file = Path(f"/tmp/.X{num}-lock")
        if lock_file.exists() and not _x11_socket_ready(display):
            try:
                lock_file.unlink()
            except OSError:
                pass
        proc = subprocess.Popen(
            [
                xvfb_bin,
                display,
                "-screen",
                "0",
                geometry,
                "-ac",
                "+extension",
                "GLX",
                "+render",
                "-noreset",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        xvfb_pid = proc.pid
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            if _x11_socket_ready(display):
                break
            time.sleep(0.05)

    # 3. Lightweight EWMH window manager (openbox) so wmctrl / xdotool / fullscreen work
    env = os.environ.copy()
    env["DISPLAY"] = display
    if DBUS_SOCK.exists():
        env["DBUS_SESSION_BUS_ADDRESS"] = dbus_addr
    if not _pid_alive(wm_pid) and shutil.which("openbox") and _x11_socket_ready(display):
        wm_proc = subprocess.Popen(
            ["openbox"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        wm_pid = wm_proc.pid
        time.sleep(0.15)

    meta = {
        "display": display,
        "geometry": geometry,
        "xvfb_pid": xvfb_pid,
        "wm_pid": wm_pid,
        "dbus_address": dbus_addr if DBUS_SOCK.exists() else None,
    }
    try:
        STATE_FILE.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        env_lines = [f'export DISPLAY="{display}"']
        if DBUS_SOCK.exists():
            env_lines.append(f'export DBUS_SESSION_BUS_ADDRESS="{dbus_addr}"')
        ENV_FILE.write_text("\n".join(env_lines) + "\n", encoding="utf-8")
    except OSError:
        pass
    return status()


def capture(path: str) -> dict[str, Any]:
    st = ensure()
    out = Path(path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["DISPLAY"] = st["display"]
    if shutil.which("scrot"):
        subprocess.run(["scrot", "-o", str(out)], env=env, check=True, timeout=15)
    elif shutil.which("import"):
        subprocess.run(["import", "-window", "root", str(out)], env=env, check=True, timeout=15)
    else:
        raise RuntimeError("Neither scrot nor ImageMagick import is installed")
    return {
        "path": str(out),
        "display": st["display"],
        "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
    }


def observe_windows() -> dict[str, Any]:
    st = ensure()
    env = os.environ.copy()
    env["DISPLAY"] = st["display"]
    windows: list[dict[str, Any]] = []
    if shutil.which("wmctrl"):
        proc = subprocess.run(["wmctrl", "-lG"], env=env, text=True, capture_output=True, check=False, timeout=10)
        for line in (proc.stdout or "").splitlines():
            parts = line.split(None, 7)
            if len(parts) >= 8:
                windows.append(
                    {
                        "win_id": parts[0],
                        "desktop": parts[1],
                        "x": int(parts[2]),
                        "y": int(parts[3]),
                        "w": int(parts[4]),
                        "h": int(parts[5]),
                        "title": parts[7],
                    }
                )
    active_win = ""
    if shutil.which("xdotool"):
        ap = subprocess.run(["xdotool", "getactivewindow", "getwindowname"], env=env, text=True, capture_output=True, check=False, timeout=5)
        active_win = (ap.stdout or "").strip()
    return {**st, "active_window": active_win, "windows": windows}


def act_display(op: dict[str, Any]) -> dict[str, Any]:
    st = ensure()
    env = os.environ.copy()
    env["DISPLAY"] = st["display"]
    action = str(op.get("action") or op.get("op") or "").lower()
    if not shutil.which("xdotool"):
        raise RuntimeError("xdotool is not installed")
    x = op.get("x")
    y = op.get("y")
    if action in {"click", "double_click", "right_click", "move"}:
        if x is None or y is None:
            raise ValueError(f"{action} requires integer x and y coordinates")
        cmd = ["xdotool", "mousemove", "--sync", str(int(x)), str(int(y))]
        if action == "click":
            cmd.extend(["click", str(int(op.get("button", 1)))])
        elif action == "double_click":
            cmd.extend(["click", "--repeat", "2", "--delay", "80", "1"])
        elif action == "right_click":
            cmd.extend(["click", "3"])
        subprocess.run(cmd, env=env, check=True, timeout=10)
    elif action == "drag":
        x2, y2 = op.get("x2", op.get("to_x")), op.get("y2", op.get("to_y"))
        if None in (x, y, x2, y2):
            raise ValueError("drag requires x, y, x2, y2")
        subprocess.run(
            ["xdotool", "mousemove", "--sync", str(int(x)), str(int(y)), "mousedown", "1", "mousemove", "--sync", str(int(x2)), str(int(y2)), "mouseup", "1"],
            env=env, check=True, timeout=12,
        )
    elif action == "key":
        keys = str(op.get("key") or op.get("keys") or op.get("text") or "").strip()
        if not keys:
            raise ValueError("key requires `key` string (e.g. 'Return', 'ctrl+s')")
        subprocess.run(["xdotool", "key", "--clearmodifiers", keys], env=env, check=True, timeout=10)
    elif action == "type":
        txt = str(op.get("text") or "")
        subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "12", txt], env=env, check=True, timeout=20)
    elif action in {"focus", "focus_window", "activate"}:
        title = str(op.get("title") or op.get("win_id") or "").strip()
        if shutil.which("wmctrl") and title:
            flag = "-i" if title.startswith("0x") else "-a"
            subprocess.run(["wmctrl", flag, title] if flag == "-a" else ["wmctrl", "-i", "-a", title], env=env, check=False, timeout=10)
    else:
        raise ValueError(f"Unsupported display action: {action!r} (use click, double_click, right_click, move, drag, key, type, focus_window)")
    time.sleep(0.15)
    return observe_windows()


def stop() -> dict[str, Any]:
    if STATE_FILE.is_file():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            for k in ("wm_pid", "xvfb_pid"):
                pid = state.get(k)
                if _pid_alive(pid):
                    os.kill(int(pid), signal.SIGTERM)
        except Exception:
            pass
        STATE_FILE.unlink(missing_ok=True)
    ENV_FILE.unlink(missing_ok=True)
    return {"status": "stopped"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zen-displayd")
    parser.add_argument("--ensure", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--capture", default=None)
    args = parser.parse_args(argv)
    if args.ensure:
        print(json.dumps(ensure(), ensure_ascii=False))
        return 0
    if args.capture:
        print(json.dumps(capture(args.capture), ensure_ascii=False))
        return 0
    if args.stop:
        print(json.dumps(stop(), ensure_ascii=False))
        return 0
    print(json.dumps(status(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
