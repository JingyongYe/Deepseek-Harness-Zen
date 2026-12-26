"""Official OSWorld-Verified (369 tasks) Scenario Adapter for AgentOS-benchmark.

Strictly blind-development & anti-overfitting compliant (`AGENTS.md`):
- Reads ONLY public `config` (`setup`), `instruction`, `domain`, and `related_apps`.
- Stages public setup downloads via a thread-safe host cache (`data/cache/osworld-files/`).
- Bridges `/home/user` and `/home/agent` standard desktop directories inside the Actor
  container so official Ubuntu paths (`/home/user/Desktop`, `~/.config/...`) work seamlessly.
- Opens `chrome_open_tabs` URLs in `AgentOS` headless browser (`web://active`) when reachable.
- Retains all 369 official tasks in the denominator, tagging live X11/GNOME/VLC-playback
  and private Google OAuth tasks explicitly (`blocked_gui_bound` / `blocked_external_oauth`).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import threading
from typing import Any
import urllib.request
import uuid

from adapters.osworld_v2.adapter import GUI_NOOP_BINARIES
from agentos.benchmarks.tasks import actor_view as canonical_actor_view, load_tasks

ROOT = Path(__file__).resolve().parents[2]
OSWORLD_UPSTREAM = ROOT / "data/upstream/osworld"
OSWORLD_INV = ROOT / "inventory/osworld.json"
OSWORLD_DOWNLOAD_CACHE = ROOT / "data/cache/osworld-files"

_DOWNLOAD_LOCKS_GUARD = threading.Lock()
_DOWNLOAD_LOCKS: dict[str, threading.Lock] = {}

# With AgentOS virtual display (`Xvfb :99`, `openbox`, `dbus`, `dconf`/`gsettings`, `xclip`, `vlc`, `gimp`),
# X11/GNOME/VLC/clipboard tasks are natively executable; only private third-party OAuth tasks remain blocked.
LIVE_GUI_GETTERS: set[str] = set()
LIVE_GUI_METRICS: set[str] = set()
EXTERNAL_OAUTH_SETUPS = {"googledrive", "login"}
EXTERNAL_OAUTH_GETTERS = {"googledrive_file"}


def _lock_for(key: str) -> threading.Lock:
    with _DOWNLOAD_LOCKS_GUARD:
        lk = _DOWNLOAD_LOCKS.get(key)
        if lk is None:
            lk = threading.Lock()
            _DOWNLOAD_LOCKS[key] = lk
        return lk


def load_osworld_369_catalog() -> dict[str, Any]:
    raw_tasks = load_tasks("osworld", OSWORLD_UPSTREAM)
    inv_map = {
        t["id"]: t
        for t in json.loads(OSWORLD_INV.read_text(encoding="utf-8"))["tasks"]
    }
    tasks_by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for t in raw_tasks:
        tid = t["task_id"]
        inv_entry = inv_map.get(tid, {})
        gs = set(inv_entry.get("getter_types") or [])
        ms = set(inv_entry.get("evaluator_functions") or [])
        ss = set(inv_entry.get("setup_types") or [])

        blocker_status = None
        blocker_reason = None
        oauth_hits = (ss & EXTERNAL_OAUTH_SETUPS) | (gs & EXTERNAL_OAUTH_GETTERS)
        gui_hits = (gs & LIVE_GUI_GETTERS) | (ms & LIVE_GUI_METRICS)
        if gui_hits:
            blocker_status = "blocked_gui_bound"
            blocker_reason = "Requires live X11/GNOME/AT-SPI or live GUI media window: " + ",".join(sorted(gui_hits))
        elif oauth_hits:
            blocker_status = "blocked_external_oauth"
            blocker_reason = "Requires live third-party OAuth/GoogleDrive credentials: " + ",".join(sorted(oauth_hits))

        merged = dict(t)
        if inv_entry.get("domain"):
            merged["domain"] = inv_entry["domain"]
        merged["blocker_status"] = blocker_status
        merged["blocker_reason"] = blocker_reason
        tasks_by_id[tid] = merged
        order.append(tid)

    if len(order) != 369:
        raise RuntimeError(f"Expected 369 official OSWorld-Verified tasks, found {len(order)}")
    return {"tasks": tasks_by_id, "order": order}


def download_cached_asset(url: str, filename_hint: str = "file.bin") -> Path:
    OSWORLD_DOWNLOAD_CACHE.mkdir(parents=True, exist_ok=True)
    safe_base = Path(filename_hint).name or "file.bin"
    uid = uuid.uuid5(uuid.NAMESPACE_URL, url)
    dest = OSWORLD_DOWNLOAD_CACHE / f"{uid}_{safe_base}"
    if dest.is_file() and dest.stat().st_size > 0:
        return dest

    with _lock_for(str(dest)):
        if dest.is_file() and dest.stat().st_size > 0:
            return dest
        tmp = dest.with_suffix(dest.suffix + f".tmp.{uuid.uuid4().hex[:8]}")
        last_err: Exception | None = None
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AgentOS-Benchmark/1.0"})
                with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as out:
                    shutil.copyfileobj(resp, out, length=256 * 1024)
                os.replace(tmp, dest)
                return dest
            except Exception as exc:
                last_err = exc
                if tmp.exists():
                    tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download OSWorld setup asset {url}: {last_err}")


def _replace_osworld_placeholders(cmd: str | list[str]) -> str | list[str]:
    repl = {
        "{CLIENT_PASSWORD}": "password",
        "{SCREEN_WIDTH}": "1920",
        "{SCREEN_HEIGHT}": "1080",
        "{SCREEN_WIDTH_HALF}": "960",
        "{SCREEN_HEIGHT_HALF}": "540",
    }

    def _clean_one(s: str) -> str:
        for k, v in repl.items():
            s = s.replace(k, v)
        s = s.replace("echo password | sudo -S ", "sudo ").replace("echo 'password' | sudo -S ", "sudo ")
        return s

    if isinstance(cmd, str):
        return _clean_one(cmd)
    return [_clean_one(str(item)) for item in cmd]


def _prepare_ubuntu_user_layout(cname: str) -> None:
    """Align `/home/user` and `/home/agent` desktop/config folders and start headless virtual display."""
    prep_sh = (
        "mkdir -p /home/user/Desktop /home/user/Downloads /home/user/Documents "
        "/home/user/Pictures /home/user/Music /home/user/Videos /home/user/Public /home/user/Templates "
        "/home/user/.config/vlc /home/user/.config/GIMP/2.10 /home/user/.config/Code/User "
        "/home/user/.config/google-chrome/Default /home/user/.config/dconf "
        "/home/user/.local/share/applications /home/user/.local/share/Trash/files "
        "/home/user/.vscode/extensions /home/user/.thunderbird /home/agent/.config /run/agentos /run/user/1000 && "
        "chmod 0700 /run/user/1000 && "
        "if [ ! -s /home/user/.config/google-chrome/Default/Preferences ]; then "
        "  printf '{\"profile\":{\"name\":\"Default\"}}\\n' > /home/user/.config/google-chrome/Default/Preferences; "
        "fi && "
        "if [ -d /home/agent/.agents ] && [ ! -e /home/user/.agents ]; then cp -a /home/agent/.agents /home/user/.agents; fi && "
        "for d in Desktop Downloads Documents Pictures Music Videos .thunderbird .local .vscode; do "
        "  rm -rf /home/agent/$d && ln -sfn /home/user/$d /home/agent/$d; "
        "done && "
        "for c in vlc GIMP Code google-chrome dconf libreoffice; do "
        "  mkdir -p /home/user/.config/$c && rm -rf /home/agent/.config/$c && ln -sfn /home/user/.config/$c /home/agent/.config/$c; "
        "done && "
        "python3 -c 'p=\"/etc/passwd\"; lines=[(\"agent:x:1000:1000::/home/user:/bin/bash\\n\" if l.startswith(\"agent:\") else l) for l in open(p)]; "
        "lines += ([] if any(l.startswith(\"user:\") for l in lines) else [\"user:x:1000:1000::/home/user:/bin/bash\\n\"]); open(p,\"w\").writelines(lines); "
        "g=\"/etc/group\"; glines=open(g).readlines(); glines += ([] if any(l.startswith(\"user:\") for l in glines) else [\"user:x:1000:\\n\"]); open(g,\"w\").writelines(glines)' && "
        "if ! command -v sudo >/dev/null 2>&1; then "
        "  printf '#!/bin/sh\\nwhile [ $# -gt 0 ]; do case \"$1\" in -S|-k|-n) shift ;; -p|-u) shift 2 ;; *) break ;; esac; done\\nexec \"$@\"\\n' > /usr/bin/sudo && chmod 0755 /usr/bin/sudo; "
        "fi && "
        "chown -R 1000:1000 /home/user /home/agent /run/agentos /run/user/1000 && "
        "if [ -f /usr/lib/agentos/daemons/displayd/server.py ]; then "
        "  su -s /bin/bash agent -c 'HOME=/home/user /usr/bin/python3 /usr/lib/agentos/daemons/displayd/server.py --ensure' >/dev/null 2>&1 || true; "
        "fi && "
        "ln -sfn /run/agentos/dbus.sock /run/user/1000/bus"
    )
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", prep_sh], check=True, capture_output=True, timeout=120)

    # Ensure standard GNOME Terminal & Power gsettings schemas exist for desktop config compatibility
    gschema_py = (
        "import pathlib, subprocess\n"
        "sdir = pathlib.Path('/usr/share/glib-2.0/schemas')\n"
        "changed = False\n"
        "term_xml = sdir / 'org.gnome.Terminal.gschema.xml'\n"
        "if sdir.is_dir() and not term_xml.is_file():\n"
        "    term_xml.write_text('''<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<schemalist>\n"
        "  <schema id=\"org.gnome.Terminal.ProfilesList\" path=\"/org/gnome/terminal/legacy/profiles:/\">\n"
        "    <key name=\"list\" type=\"as\"><default>['b1dcc9dd-5262-4d8d-a863-c897e6d979b9']</default></key>\n"
        "    <key name=\"default\" type=\"s\"><default>'b1dcc9dd-5262-4d8d-a863-c897e6d979b9'</default></key>\n"
        "  </schema>\n"
        "  <schema id=\"org.gnome.Terminal.Legacy.Profile\">\n"
        "    <key name=\"visible-name\" type=\"s\"><default>'Unnamed'</default></key>\n"
        "    <key name=\"default-size-columns\" type=\"i\"><default>80</default></key>\n"
        "    <key name=\"default-size-rows\" type=\"i\"><default>24</default></key>\n"
        "    <key name=\"use-custom-default-size\" type=\"b\"><default>false</default></key>\n"
        "    <key name=\"use-theme-colors\" type=\"b\"><default>true</default></key>\n"
        "    <key name=\"login-shell\" type=\"b\"><default>false</default></key>\n"
        "    <key name=\"scrollback-lines\" type=\"i\"><default>10000</default></key>\n"
        "  </schema>\n"
        "  <schema id=\"org.gnome.Terminal.Legacy.Settings\" path=\"/org/gnome/terminal/legacy/\">\n"
        "    <key name=\"theme-variant\" type=\"s\"><default>'system'</default></key>\n"
        "    <key name=\"menu-accelerator-enabled\" type=\"b\"><default>true</default></key>\n"
        "  </schema>\n"
        "</schemalist>\n''')\n"
        "    changed = True\n"
        "pwr_xml = sdir / 'org.gnome.settings-daemon.plugins.power.gschema.xml'\n"
        "if sdir.is_dir() and not pwr_xml.is_file():\n"
        "    pwr_xml.write_text('''<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<schemalist>\n"
        "  <schema id=\"org.gnome.settings-daemon.plugins.power\" path=\"/org/gnome/settings-daemon/plugins/power/\">\n"
        "    <key name=\"idle-dim\" type=\"b\"><default>true</default></key>\n"
        "    <key name=\"idle-brightness\" type=\"i\"><default>30</default></key>\n"
        "    <key name=\"ambient-enabled\" type=\"b\"><default>true</default></key>\n"
        "    <key name=\"sleep-inactive-ac-timeout\" type=\"i\"><default>1200</default></key>\n"
        "    <key name=\"sleep-inactive-ac-type\" type=\"s\"><default>'nothing'</default></key>\n"
        "    <key name=\"sleep-inactive-battery-timeout\" type=\"i\"><default>1200</default></key>\n"
        "    <key name=\"sleep-inactive-battery-type\" type=\"s\"><default>'suspend'</default></key>\n"
        "    <key name=\"power-button-action\" type=\"s\"><default>'interactive'</default></key>\n"
        "  </schema>\n"
        "</schemalist>\n''')\n"
        "    changed = True\n"
        "if changed:\n"
        "    subprocess.run(['/usr/bin/glib-compile-schemas', str(sdir)], check=False)\n"
    )
    subprocess.run(["docker", "exec", "-u", "0", cname, "/usr/bin/python3", "-c", gschema_py], capture_output=True, check=False, timeout=20)

    # Install cached AT-SPI2 / GI / LibreOffice-GTK3 packages (~1 MB) & start live at-spi-bus-launcher on :99
    eds_debs = ROOT / "data/cache/judge-debs-eds"
    if eds_debs.is_dir():
        atspi_debs = []
        for pat in (
            "libgirepository*.deb",
            "gir1.2-glib*.deb",
            "python3-gi*.deb",
            "at-spi2-core*.deb",
            "gir1.2-atspi*.deb",
            "libatk-adaptor*.deb",
            "python3-pyatspi*.deb",
            "libreoffice-gtk3*.deb",
            "python3-uno*.deb",
        ):
            atspi_debs.extend(sorted(eds_debs.glob(pat)))
        if atspi_debs:
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/mkdir", "-p", "/tmp/_atspi_debs"], capture_output=True, check=False, timeout=15)
            for deb_p in atspi_debs:
                subprocess.run(["docker", "cp", str(deb_p), f"{cname}:/tmp/_atspi_debs/{deb_p.name}"], capture_output=True, check=False, timeout=20)
            atspi_init = (
                "if [ ! -x /usr/libexec/at-spi-bus-launcher ] || [ ! -f /usr/lib/python3/dist-packages/uno.py ]; then "
                "  dpkg -i --force-all /tmp/_atspi_debs/*.deb >/dev/null 2>&1 || true; "
                "fi; "
                "rm -rf /tmp/_atspi_debs; "
                "if [ -x /usr/libexec/at-spi-bus-launcher ]; then "
                "  su -s /bin/bash agent -c '"
                "    export HOME=/home/user DISPLAY=:99 XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock; "
                "    dconf write /org/gnome/desktop/interface/toolkit-accessibility true >/dev/null 2>&1 || true; "
                "    pgrep -f at-spi-bus-launcher >/dev/null 2>&1 || (nohup /usr/libexec/at-spi-bus-launcher --launch-immediately >/dev/null 2>&1 & sleep 0.6); "
                "    dbus-send --session --dest=org.a11y.Bus --print-reply /org/a11y/bus org.a11y.Bus.GetAddress 2>/dev/null | grep string | cut -d\"\\\"\" -f2 > /run/agentos/atspi_bus.addr || true"
                "  ' >/dev/null 2>&1 || true; "
                "  AT_ADDR=$(cat /run/agentos/atspi_bus.addr 2>/dev/null || true); "
                "  printf 'export GNOME_ACCESSIBILITY=1\\nexport GTK_MODULES=gail:atk-bridge\\nexport NO_AT_BRIDGE=0\\nexport SAL_USE_VCLPLUGIN=gtk3\\n' > /etc/profile.d/zz-atspi.sh; "
                "  if [ -n \"$AT_ADDR\" ]; then printf 'export AT_SPI_BUS_ADDRESS=\"%s\"\\n' \"$AT_ADDR\" >> /etc/profile.d/zz-atspi.sh; fi; "
                "fi"
            )
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", atspi_init], capture_output=True, check=False, timeout=45)


def _write_chrome_history_db(cname: str, history_items: list[dict[str, Any]]) -> None:
    """Populate `/home/user/.config/google-chrome/Default/History` from public `update_browse_history` setup."""
    if not history_items:
        return
    py_script = (
        "import json, os, sqlite3, sys, time\n"
        "items = json.loads(sys.stdin.read())\n"
        "db_path = '/home/user/.config/google-chrome/Default/History'\n"
        "os.makedirs(os.path.dirname(db_path), exist_ok=True)\n"
        "conn = sqlite3.connect(db_path)\n"
        "cur = conn.cursor()\n"
        "cur.execute('CREATE TABLE IF NOT EXISTS meta(key LONGVARCHAR NOT NULL UNIQUE PRIMARY KEY, value LONGVARCHAR)')\n"
        "cur.execute('CREATE TABLE IF NOT EXISTS urls(id INTEGER PRIMARY KEY AUTOINCREMENT, url LONGVARCHAR, title LONGVARCHAR, visit_count INTEGER DEFAULT 0 NOT NULL, typed_count INTEGER DEFAULT 0 NOT NULL, last_visit_time INTEGER NOT NULL, hidden INTEGER DEFAULT 0 NOT NULL)')\n"
        "cur.execute('CREATE TABLE IF NOT EXISTS visits(id INTEGER PRIMARY KEY AUTOINCREMENT, url INTEGER NOT NULL, visit_time INTEGER NOT NULL, from_visit INTEGER, transition INTEGER DEFAULT 0 NOT NULL, segment_id INTEGER, visit_duration INTEGER DEFAULT 0 NOT NULL, incremented_omnibox_typed_score BOOLEAN DEFAULT FALSE NOT NULL, opener_visit INTEGER, originator_cache_guid TEXT, originator_visit_id INTEGER, originator_from_visit INTEGER, originator_opener_visit INTEGER, is_known_to_sync BOOLEAN DEFAULT FALSE NOT NULL, consider_for_ntp_most_visited BOOLEAN DEFAULT FALSE NOT NULL, visited_link_id INTEGER DEFAULT 0 NOT NULL, app_id TEXT)')\n"
        "now = time.time()\n"
        "webkit_offset = 11644473600\n"
        "url_ids = {}\n"
        "for item in items:\n"
        "    u = str(item.get('url') or '')\n"
        "    t = str(item.get('title') or '')\n"
        "    delta = float(item.get('visit_time_from_now_in_seconds') or 0)\n"
        "    vt = int((now - delta + webkit_offset) * 1000000)\n"
        "    if u not in url_ids:\n"
        "        cur.execute('INSERT INTO urls(url, title, visit_count, typed_count, last_visit_time, hidden) VALUES (?, ?, 1, 0, ?, 0)', (u, t, vt))\n"
        "        url_ids[u] = cur.lastrowid\n"
        "    else:\n"
        "        uid = url_ids[u]\n"
        "        cur.execute('UPDATE urls SET visit_count = visit_count + 1, last_visit_time = MAX(last_visit_time, ?) WHERE id = ?', (vt, uid))\n"
        "    cur.execute('INSERT INTO visits(url, visit_time, from_visit, transition, segment_id, visit_duration) VALUES (?, ?, 0, 805306368, 0, 0)', (url_ids[u], vt))\n"
        "conn.commit()\n"
        "conn.close()\n"
    )
    subprocess.run(
        ["docker", "exec", "-u", "1000", "-i", cname, "/usr/bin/python3", "-c", py_script],
        input=json.dumps(history_items),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
        timeout=30,
    )


def setup_osworld_task_in_container(task: dict[str, Any], cname: str, tmp_ep: Path) -> dict[str, Any]:
    import re

    _prepare_ubuntu_user_layout(cname)
    setup_cache_dir = tmp_ep / "osworld_setup_cache"
    setup_cache_dir.mkdir(parents=True, exist_ok=True)

    public_task = canonical_actor_view(task)
    staged_inputs: list[str] = []
    opened_urls: list[str] = []
    closed_urls: list[str] = []
    launched_apps: list[str] = []
    setup_ui_actions: list[str] = []
    chrome_launched = False
    default_workdir = "/home/user"
    reference_dates: dict[str, str] = {}

    for cfg in task.get("setup") or []:
        ctype = cfg.get("type")
        params = cfg.get("parameters") or {}

        if ctype == "download":
            for fitem in params.get("files") or []:
                url = str(fitem.get("url") or "")
                gpath = str(fitem.get("path") or "")
                if not url or not gpath:
                    continue
                if gpath.startswith("~/"):
                    gpath = "/home/user/" + gpath[2:]
                elif not gpath.startswith("/"):
                    gpath = "/home/user/" + gpath.lstrip("./")
                local_file = download_cached_asset(url, Path(gpath).name)
                parent = str(Path(gpath).parent)
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/mkdir", "-p", parent], check=True, timeout=20)
                subprocess.run(["docker", "cp", str(local_file), f"{cname}:{gpath}"], check=True, timeout=60)
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/chown", "1000:1000", gpath], check=False, timeout=15)
                staged_inputs.append(gpath)

        elif ctype == "host_reference_date":
            gpath = str(params["path"])
            ref_date = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
            reference_dates[gpath] = ref_date
            parent = str(Path(gpath).parent)
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/mkdir", "-p", parent], check=True, timeout=20)
            subprocess.run(
                ["docker", "exec", "-u", "1000", "-i", cname, "/bin/bash", "-lc", f"cat > {shlex.quote(gpath)}"],
                input=f"Reference date (UTC): {ref_date}\n",
                text=True,
                check=True,
                timeout=20,
            )
            staged_inputs.append(gpath)

        elif ctype in {"execute", "command", "execute_with_verification"}:
            raw_cmd = _replace_osworld_placeholders(params.get("command") or "")
            shell = bool(params.get("shell", False))
            cmd_str = raw_cmd if isinstance(raw_cmd, str) else " ".join(shlex.quote(x) for x in raw_cmd)
            m_wd = re.search(r"--working-directory=([^\s'\"]+)", cmd_str)
            if m_wd:
                cand_wd = m_wd.group(1).rstrip("/") or "/home/user"
                default_workdir = cand_wd
            if "pyautogui" in cmd_str:
                m_cd = re.search(r"pyautogui\.write\(['\"]cd\s+([^'\"\n;]+)['\"]\)", cmd_str)
                if m_cd:
                    rel_cd = m_cd.group(1).strip()
                    default_workdir = rel_cd if rel_cd.startswith("/") else f"{default_workdir.rstrip('/')}/{rel_cd}"
                elif any(k in cmd_str for k in ("press(", "scroll(", "doubleClick(", "hotkey('f11')", 'hotkey("f11")')) or re.search(r"click\(\s*(?!960\s*,\s*540)", cmd_str):
                    raw_py = raw_cmd[-1] if isinstance(raw_cmd, list) and raw_cmd else cmd_str
                    setup_ui_actions.append(str(raw_py).strip()[:300])
                continue
            if "gnome-terminal" in cmd_str and "gsettings" not in cmd_str:
                continue
            if "xdg-open" in cmd_str:
                m_xdg = re.search(r"xdg-open\s+([^\s'\"\n;]+)", cmd_str)
                if m_xdg and m_xdg.group(1).startswith("/home/"):
                    default_workdir = m_xdg.group(1).rstrip("/")
                continue
            exec_env = [
                "-w", "/home/user",
                "-e", "HOME=/home/user",
                "-e", "USER=agent",
                "-e", "DISPLAY=:99",
                "-e", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock",
                "-e", "XDG_RUNTIME_DIR=/run/user/1000",
            ]
            if shell or isinstance(raw_cmd, str):
                proc = subprocess.run(
                    ["docker", "exec", "-u", "1000", *exec_env, cname, "/bin/bash", "-lc", raw_cmd if isinstance(raw_cmd, str) else cmd_str],
                    text=True, encoding="utf-8", errors="replace", capture_output=True, check=False, timeout=150,
                )
            else:
                proc = subprocess.run(
                    ["docker", "exec", "-u", "1000", *exec_env, cname, *raw_cmd],
                    text=True, encoding="utf-8", errors="replace", capture_output=True, check=False, timeout=150,
                )
            if params.get("stdout"):
                (setup_cache_dir / str(params["stdout"])).write_text(proc.stdout or "", encoding="utf-8")
            if params.get("stderr"):
                (setup_cache_dir / str(params["stderr"])).write_text(proc.stderr or "", encoding="utf-8")

        elif ctype == "open":
            p = str(params.get("path") or "")
            if p and p not in staged_inputs:
                staged_inputs.append(p)
            if p.endswith((".mp4", ".mkv", ".avi", ".mov", ".mp3", ".wav", ".ogg", ".flac")):
                vlc_bg = f"HOME=/home/user DISPLAY=:99 nohup cvlc --extraintf http --http-host 127.0.0.1 --http-port 8080 --http-password 'password' --loop {shlex.quote(p)} >/tmp/vlc_setup.log 2>&1 &"
                subprocess.run(["docker", "exec", "-u", "1000", cname, "/bin/bash", "-lc", vlc_bg], check=False, timeout=15)

        elif ctype == "chrome_open_tabs":
            for u in params.get("urls_to_open") or []:
                u_str = str(u)
                opened_urls.append(u_str)

        elif ctype == "chrome_close_tabs":
            for u in params.get("urls_to_close") or []:
                closed_urls.append(str(u))

        elif ctype == "update_browse_history":
            _write_chrome_history_db(cname, list(params.get("history") or []))

        elif ctype == "launch":
            raw_cmd = _replace_osworld_placeholders(params.get("command") or "")
            tokens = shlex.split(raw_cmd) if isinstance(raw_cmd, str) else [str(x) for x in raw_cmd]
            while tokens and "=" in tokens[0] and not tokens[0].startswith("-"):
                tokens.pop(0)
            if tokens:
                prog = Path(tokens[0]).name
                if prog == "socat":
                    # `browserd` natively binds Chromium CDP on 9222 and relays 1337 -> 9222;
                    # launching external `socat tcp-listen:9222 ...` would collide with 9222!
                    continue
                elif prog in {"google-chrome", "google-chrome-stable", "chromium", "chromium-browser"}:
                    chrome_launched = True
                    if "Google Chrome" not in launched_apps:
                        launched_apps.append("Google Chrome")
                    for tok in tokens[1:]:
                        if tok.startswith(("http://", "https://", "file://")):
                            opened_urls.append(tok)
                elif prog in {"vlc", "cvlc"}:
                    app_desc = " ".join(tokens)
                    if app_desc not in launched_apps:
                        launched_apps.append(app_desc)
                    media_args = [shlex.quote(t) for t in tokens[1:] if not t.startswith("-")]
                    for tok in tokens[1:]:
                        if tok.startswith("/home/") and tok not in staged_inputs:
                            staged_inputs.append(tok)
                    vlc_cmd = f"HOME=/home/user DISPLAY=:99 nohup cvlc --extraintf http --http-host 127.0.0.1 --http-port 8080 --http-password 'password' {' '.join(media_args)} >/tmp/vlc_setup.log 2>&1 &"
                    subprocess.run(["docker", "exec", "-u", "1000", cname, "/bin/bash", "-lc", vlc_cmd], check=False, timeout=15)
                elif prog in GUI_NOOP_BINARIES or prog in {"code", "nautilus", "libreoffice", "soffice", "gimp", "thunderbird"}:
                    app_desc = " ".join(tokens)
                    if app_desc not in launched_apps:
                        launched_apps.append(app_desc)
                    has_doc_arg = False
                    for tok in tokens[1:]:
                        if tok.startswith("/home/") and tok not in staged_inputs:
                            staged_inputs.append(tok)
                            if prog in {"nautilus", "code"} and default_workdir == "/home/user" and not Path(tok).suffix:
                                default_workdir = tok.rstrip("/")
                        if tok.lower().endswith((".pptx", ".ppt", ".docx", ".doc", ".xlsx", ".xls", ".odt", ".ods", ".odp")):
                            has_doc_arg = True
                    if prog == "code":
                        subprocess.run(
                            ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", cname, "/usr/local/bin/code", *tokens[1:]],
                            capture_output=True, check=False, timeout=15,
                        )
                    # Launch Thunderbird or file-less LibreOffice UI on :99 + AT-SPI bus so live window/AT-SPI tasks see the real desktop app
                    if prog == "thunderbird" or (prog in {"libreoffice", "soffice"} and not has_doc_arg):
                        bg_cmd = raw_cmd if isinstance(raw_cmd, str) else " ".join(shlex.quote(x) for x in tokens)
                        launch_sh = (
                            "[ -f /etc/profile.d/zz-atspi.sh ] && . /etc/profile.d/zz-atspi.sh; "
                            f"HOME=/home/user DISPLAY=:99 XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock nohup {bg_cmd} >/tmp/{prog}_setup.log 2>&1 &"
                        )
                        subprocess.run(["docker", "exec", "-u", "1000", "-w", "/home/user", cname, "/bin/bash", "-lc", launch_sh], capture_output=True, check=False, timeout=15)
                elif prog in {"python", "python3", "node", "npm", "bash", "sh"}:
                    bg = raw_cmd if isinstance(raw_cmd, str) else " ".join(shlex.quote(x) for x in tokens)
                    subprocess.run(
                        ["docker", "exec", "-d", "-u", "1000", "-w", "/home/user", "-e", "HOME=/home/user", "-e", "DISPLAY=:99", cname, "/bin/bash", "-lc", bg],
                        check=False, timeout=20,
                    )

        elif ctype in {"sleep", "activate_window"}:
            pass

    if reference_dates:
        (setup_cache_dir / "_reference_dates.json").write_text(json.dumps(reference_dates), encoding="utf-8")

    # Open initial Chrome tabs inside AgentOS `web://active` (as uid=1000 with persistent /home/user profile)
    if opened_urls:
        for idx, u in enumerate(opened_urls[:10]):
            payload = json.dumps({"op": "open", "url": u, "new_tab": idx > 0})
            try:
                subprocess.run(
                    [
                        "docker", "exec", "-u", "1000", "-e", "HOME=/home/user",
                        cname, "/usr/local/bin/os", "mut", "web://active", payload,
                    ],
                    capture_output=True, check=False, timeout=25,
                )
            except subprocess.TimeoutExpired:
                pass
        if closed_urls:
            close_py = (
                "import json, subprocess, urllib.request\n"
                f"targets = {[u.rstrip('/').lower() for u in closed_urls]!r}\n"
                "def matches(u):\n"
                "    ul = (u or '').rstrip('/').lower()\n"
                "    for t in targets:\n"
                "        dom = t.split('://', 1)[-1].lstrip('www.')\n"
                "        if ul == t or (dom and dom in ul):\n"
                "            return True\n"
                "    return False\n"
                "tabs = json.loads(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=5).read().decode())\n"
                "pages = [t for t in tabs if t.get('type') == 'page']\n"
                "# `browserd` window_handles follow creation order (reverse of /json/list or inspect via switch_tab)\n"
                "obs = json.loads(subprocess.check_output(['/usr/local/bin/os', 'obs', 'web://active'], text=True))\n"
                "for idx in range(len(obs.get('tabs') or []) - 1, -1, -1):\n"
                "    cur = json.loads(subprocess.check_output(['/usr/local/bin/os', 'mut', 'web://active', json.dumps({'op':'act','action':'switch_tab','tab_index':idx})], text=True))\n"
                "    if matches(cur.get('url', '')):\n"
                "        subprocess.run(['/usr/local/bin/os', 'mut', 'web://active', json.dumps({'op':'act','action':'close_tab'})], capture_output=True)\n"
            )
            try:
                subprocess.run(
                    ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", cname, "/usr/bin/python3", "-c", close_py],
                    capture_output=True, check=False, timeout=25,
                )
            except subprocess.TimeoutExpired:
                pass
            close_norm = {u.rstrip("/") for u in closed_urls}
            opened_urls = [u for u in opened_urls if u.rstrip("/") not in close_norm]
    elif chrome_launched:
        # Start persistent Chromium on `about:blank` so `~/.config/google-chrome` & ports 9222/1337 are live
        try:
            subprocess.run(
                [
                    "docker", "exec", "-u", "1000", "-e", "HOME=/home/user",
                    cname, "/usr/local/bin/os", "mut", "web://active", '{"op":"open","url":"about:blank","new_tab":false}',
                ],
                capture_output=True, check=False, timeout=25,
            )
        except subprocess.TimeoutExpired:
            pass

    if default_workdir != "/home/user":
        chk = subprocess.run(["docker", "exec", "-u", "1000", cname, "/bin/test", "-d", default_workdir], check=False)
        if chk.returncode != 0:
            default_workdir = "/home/user"

    subprocess.run(
        ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "chown -R 1000:1000 /home/user /home/agent /workspace 2>/dev/null || true"],
        capture_output=True, check=False, timeout=20,
    )

    if staged_inputs:
        public_task["inputs"] = [{"path": p} for p in staged_inputs]
    if opened_urls:
        public_task["start_url"] = opened_urls
    if launched_apps:
        public_task["launched_apps"] = launched_apps
    if setup_ui_actions:
        public_task["setup_ui_actions"] = setup_ui_actions

    return {
        "public_task": public_task,
        "setup_cache_dir": setup_cache_dir,
        "default_workdir": default_workdir,
    }
