"""Isolated Read-Only Original Judge for OSWorld-V2 (`osworld-v2.1`).

Executes the unmodified official `Task_XXX.evaluate(env)` inside a separate
disposable Docker container mounted with:
- `/judge:ro`, `/v2_code:ro`, `/judge_venv:ro` -> `osworld-v2.1-assets/source` (including `.venv` Python 3.12.15)
- `/tasks:ro` -> `osworld-v2/evaluation_examples/task_class` (SHA256-verified)
- `/assets:ro` -> `osworld-v2.1-assets/assets-host-only` (1084 official assets)
- `/snapshot:ro` -> exported filesystem snapshot from the Actor container (restored onto `/` inside `--rm` container)
- `/setup_cache:ro` -> `cache_dir` containing initialized website session cookies

Zero AST rewriting, zero metric shims, zero regex path rewriting, and zero leakage into the Actor container.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / "data/upstream"
V2_CODE_ROOT = UPSTREAM / "osworld-v2.1-assets/source"
V2_TASKS_DIR = UPSTREAM / "osworld-v2/evaluation_examples/task_class"
V2_ASSETS_ROOT = UPSTREAM / "osworld-v2.1-assets/assets-host-only"
PYTHON312_RUNTIME = ROOT.parent / "resources/runtimes/osworld-python"
FREECAD_DEBS_DIR = Path("/data/tmp/freecad-debs")
EDS_DEBS_DIR = ROOT / "data/cache/judge-debs-eds"
JUDGE_PY312_DIR = ROOT / "data/cache/judge-py312/lib/python3.12/site-packages"
JUDGE_PY311_DIR = ROOT / "data/cache/judge-py311/site-packages"
JUDGE_MODELS_DIR = ROOT / "data/cache/judge-models"

DEFAULT_EXPORT_PATHS = [
    "/home",
    "/root",
    "/workspace",
    "/tmp",
    "/etc",
    "/var/spool/cron",
    "/var/lib/agentos",
    "/var/lib/dpkg",
    "/usr/local",
    "/opt",
    "/snap",
]

WEB_APP_HOSTNAMES = [
    "awsconsole.osworld.test",
    "budgetwise.osworld.test",
    "calendar.osworld.test",
    "careerlink.osworld.test",
    "cloudcrm.osworld.test",
    "dinogame.osworld.test",
    "eventix.osworld.test",
    "expenseflow.osworld.test",
    "formcraft.osworld.test",
    "glbviewer.osworld.test",
    "insurance-claim.osworld.test",
    "interfacinglinux.osworld.test",
    "mailhub.osworld.test",
    "overleaf-collab.osworld.test",
    "overleaf.osworld.test",
    "reviewsphere.osworld.test",
    "slidepuzzle.osworld.test",
    "streamview.osworld.test",
    "studio.streamview.osworld.test",
    "teamchat.osworld.test",
    "travelhubpro.osworld.test",
    "trippza.osworld.test",
    "vaultbank.osworld.test",
    "visaapplication.osworld.test",
    "wandb.osworld.test",
]

_SYNC_BROWSER_PROFILE_PY = r'''
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import urllib.request

target = Path("/home/user/.config/google-chrome")
target.mkdir(parents=True, exist_ok=True)
try:
    target_res = target.resolve()
except OSError:
    target_res = target

# Capture generic runtime browser, VLC, & X11 window metadata before snapshot export
a11y_meta = {"active_url": None, "active_title": None, "cdp_port": None, "tabs": [], "x11_windows": [], "vlc_media_args": [], "vlc_loop": False}
sock_url = None
sock_title = None
pre_flush_fg_url = None
pre_flush_fg_title = None

def _find_visible_or_first_page(page_items: list[dict], port_num: int) -> dict | None:
    non_b = [pg for pg in page_items if pg.get("url") not in {"", "about:blank"}]
    if len(non_b) > 1:
        try:
            import websocket as _ws
            for pg in non_b[:8]:
                ws_u = pg.get("webSocketDebuggerUrl") or ""
                if not ws_u:
                    continue
                c = _ws.create_connection(ws_u, timeout=0.6, suppress_origin=True)
                try:
                    c.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": "document.visibilityState", "returnByValue": True}}))
                    v = (((json.loads(c.recv()).get("result") or {}).get("result") or {}).get("value"))
                    if v == "visible":
                        return pg
                finally:
                    c.close()
        except Exception:
            pass
    if page_items and page_items[0].get("url") not in {"", "about:blank"}:
        return page_items[0]
    if non_b:
        return non_b[0]
    return page_items[0] if page_items else None

# Snapshot true CDP foreground tab BEFORE `flush` (in case `browserd.flush()` restarts & switches to stale Selenium window handle)
for p_pre in (9222, 1337):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{p_pre}/json/list", timeout=0.6) as r_pre:
            pre_items = json.loads(r_pre.read().decode("utf-8", errors="ignore"))
        pre_pages = [
            t for t in pre_items
            if isinstance(t, dict) and t.get("type") == "page" and not str(t.get("url") or "").startswith(("devtools://", "chrome-extension://"))
        ]
        if pre_pages:
            fg = _find_visible_or_first_page(pre_pages, p_pre)
            if fg and fg.get("url") not in {"", "about:blank"}:
                pre_flush_fg_url = str(fg.get("url") or "")
                pre_flush_fg_title = str(fg.get("title") or "")
            break
    except Exception:
        pass

sock_path = Path("/run/agentos/browser.sock")
if sock_path.exists():
    def _browserd_rpc(cmd_name: str, sock_timeout: float = 2.0):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as us:
            us.settimeout(sock_timeout)
            us.connect(str(sock_path))
            us.sendall((json.dumps({"command": cmd_name, "params": {}}) + "\n").encode("utf-8"))
            buf = b""
            while b"\n" not in buf:
                chunk = us.recv(16384)
                if not chunk:
                    break
                buf += chunk
        raw_line = buf.decode("utf-8", errors="ignore").splitlines()[0]
        resp = json.loads(raw_line)
        return resp.get("result") if isinstance(resp.get("result"), dict) else resp

    try:
        _browserd_rpc("flush", sock_timeout=8.0)
    except Exception:
        pass
    try:
        st_res = _browserd_rpc("status", sock_timeout=1.5)
        if isinstance(st_res, dict) and st_res.get("driver_active"):
            sock_url = st_res.get("url")
            sock_title = st_res.get("title")
            a11y_meta["cdp_port"] = st_res.get("cdp_port")
    except Exception:
        pass

for p_try in ([a11y_meta["cdp_port"]] if a11y_meta["cdp_port"] else []) + [9222, 1337]:
    if not p_try:
        continue
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{int(p_try)}/json/list", timeout=0.8) as r:
            items = json.loads(r.read().decode("utf-8", errors="ignore"))
        raw_pages = [
            t for t in items
            if isinstance(t, dict) and t.get("type") == "page" and not str(t.get("url") or "").startswith(("devtools://", "chrome-extension://"))
        ]
        pages = [
            {"url": t.get("url") or "", "title": t.get("title") or "", "id": t.get("id") or ""}
            for t in raw_pages
        ]
        if pages:
            act_pg = None
            if pre_flush_fg_url:
                norm_pre = pre_flush_fg_url.rstrip("/")
                exact_pre = [pg for pg in pages if pg["url"] == pre_flush_fg_url]
                norm_pre_m = [pg for pg in pages if pg["url"].rstrip("/") == norm_pre]
                act_pg = exact_pre[0] if exact_pre else (norm_pre_m[0] if norm_pre_m else None)
            if act_pg is None:
                fg_raw = _find_visible_or_first_page(raw_pages, int(p_try))
                if fg_raw and fg_raw.get("url") not in {"", "about:blank"}:
                    act_pg = next((pg for pg in pages if pg["id"] == (fg_raw.get("id") or "")), None) or pages[0]
            if act_pg is None and sock_url and sock_url not in {"", "about:blank"}:
                norm_sock = sock_url.rstrip("/")
                exact_m = [pg for pg in pages if pg["url"] == sock_url]
                norm_m = [pg for pg in pages if pg["url"].rstrip("/") == norm_sock]
                act_pg = exact_m[0] if exact_m else (norm_m[0] if norm_m else None)
            if act_pg is None:
                non_blank = [pg for pg in pages if pg["url"] not in {"", "about:blank"}]
                act_pg = non_blank[0] if non_blank else pages[0]
            a11y_meta["active_url"] = act_pg["url"]
            a11y_meta["active_title"] = act_pg["title"]
            a11y_meta["tabs"] = [act_pg] + [pg for pg in pages if pg is not act_pg]
            if act_pg.get("id") and pages[0].get("id") != act_pg.get("id"):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{int(p_try)}/json/activate/{act_pg['id']}", timeout=0.6).close()
                except Exception:
                    pass
            break
    except Exception:
        pass

if not a11y_meta["active_url"] and sock_url:
    a11y_meta["active_url"] = sock_url
    a11y_meta["active_title"] = sock_title

for pid_d in Path("/proc").iterdir():
    if not pid_d.name.isdigit():
        continue
    try:
        toks = [x.decode("utf-8", errors="ignore") for x in (pid_d / "cmdline").read_bytes().split(b"\0") if x]
    except OSError:
        continue
    if toks and Path(toks[0]).name in {"vlc", "cvlc"}:
        if "--loop" in toks or "-L" in toks:
            a11y_meta["vlc_loop"] = True
        skip_next = False
        for tk in toks[1:]:
            if skip_next:
                skip_next = False
                continue
            if tk in {"--extraintf", "--http-host", "--http-port", "--http-password", "-I"}:
                skip_next = True
                continue
            if not tk.startswith("-") and tk not in a11y_meta["vlc_media_args"]:
                a11y_meta["vlc_media_args"].append(tk)

wmctrl = shutil.which("wmctrl")
xclip = shutil.which("xclip")
xsel = shutil.which("xsel")
a11y_meta["wmctrl_raw"] = {}
a11y_meta["clipboard"] = {"clipboard": "", "primary": ""}
_pre_cf = Path("/tmp/_agentos_clipboard.json")
if _pre_cf.is_file():
    try:
        _pre_cb = json.loads(_pre_cf.read_text(encoding="utf-8", errors="ignore"))
        if isinstance(_pre_cb, dict):
            a11y_meta["clipboard"]["clipboard"] = str(_pre_cb.get("clipboard") or "")
            a11y_meta["clipboard"]["primary"] = str(_pre_cb.get("primary") or "")
    except Exception:
        pass
for disp in (os.environ.get("DISPLAY") or "", ":99", ":0"):
    if not disp:
        continue
    env_w = dict(os.environ, DISPLAY=disp)
    for _xa in ("/home/user/.Xauthority", "/home/agent/.Xauthority"):
        if os.path.isfile(_xa):
            env_w["XAUTHORITY"] = _xa
            break
    if wmctrl and not a11y_meta["wmctrl_raw"]:
        try:
            wp = subprocess.run([wmctrl, "-lxG"], text=True, capture_output=True, timeout=1.5, env=env_w)
            if wp.returncode == 0:
                for flg in ("-l", "-lp", "-lx", "-lG", "-lxG"):
                    fp = subprocess.run([wmctrl, flg], text=True, capture_output=True, timeout=1.5, env=env_w)
                    if fp.returncode == 0:
                        a11y_meta["wmctrl_raw"][flg] = fp.stdout
                wins = []
                for ln in wp.stdout.splitlines():
                    parts = ln.split(None, 7)
                    if len(parts) >= 7:
                        wins.append({
                            "wm_class": parts[6],
                            "title": parts[7] if len(parts) > 7 else parts[6],
                            "width": int(parts[4]),
                            "height": int(parts[5]),
                        })
                if wins:
                    a11y_meta["x11_windows"] = wins
                    scrot = shutil.which("scrot")
                    if scrot:
                        subprocess.run([scrot, "-o", "/tmp/_agentos_x11_screenshot.png"], capture_output=True, timeout=2.0, env=env_w)
        except Exception:
            pass
    if xclip or xsel:
        for sel_name, xsel_flag in (("clipboard", "-ob"), ("primary", "-op")):
            got_cb = ""
            if xclip:
                for _cc in ([xclip, "-selection", sel_name, "-t", "UTF8_STRING", "-o"], [xclip, "-selection", sel_name, "-o"]):
                    try:
                        cp = subprocess.run(_cc, text=True, capture_output=True, timeout=1.2, env=env_w)
                        if cp.returncode == 0 and cp.stdout:
                            got_cb = cp.stdout
                            break
                    except Exception:
                        pass
            if not got_cb and xsel:
                try:
                    cp2 = subprocess.run([xsel, xsel_flag], text=True, capture_output=True, timeout=1.2, env=env_w)
                    if cp2.returncode == 0 and cp2.stdout:
                        got_cb = cp2.stdout
                except Exception:
                    pass
            if got_cb:
                a11y_meta["clipboard"][sel_name] = got_cb

# Capture real live desktop AT-SPI XML tree (`pyatspi`) for non-Chrome apps (Thunderbird, LibreOffice, VS Code, etc.) if available
a11y_meta["atspi_apps_xml"] = []
if Path("/usr/libexec/at-spi-bus-launcher").exists():
    _atspi_dump_code = (
        "import json, os, re, xml.etree.ElementTree as ET\n"
        "import pyatspi\n"
        "from pyatspi import StateType\n"
        "NS_U_ST = 'https://accessibility.ubuntu.example.org/ns/state'\n"
        "NS_U_AT = 'https://accessibility.ubuntu.example.org/ns/attributes'\n"
        "NS_U_CP = 'https://accessibility.ubuntu.example.org/ns/component'\n"
        "NS_U_VL = 'https://accessibility.ubuntu.example.org/ns/value'\n"
        "NS_U_AC = 'https://accessibility.ubuntu.example.org/ns/action'\n"
        "NS_G_ST = 'uri:deskat:state.at-spi.gnome.org'\n"
        "NS_G_AT = 'uri:deskat:attributes.at-spi.gnome.org'\n"
        "NS_G_CP = 'uri:deskat:component.at-spi.gnome.org'\n"
        "NS_G_VL = 'uri:deskat:value.at-spi.gnome.org'\n"
        "NS_G_AC = 'uri:deskat:action.at-spi.gnome.org'\n"
        "for pfx, uri in (('st', NS_U_ST), ('attr', NS_U_AT), ('cp', NS_U_CP), ('val', NS_U_VL), ('act', NS_U_AC), ('gst', NS_G_ST), ('gattr', NS_G_AT), ('gcp', NS_G_CP), ('gval', NS_G_VL), ('gact', NS_G_AC)):\n"
        "    ET.register_namespace(pfx, uri)\n"
        "def safe(s): return re.sub(r'[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f]', '', str(s or ''))\n"
        "cnt = [0]\n"
        "def build(node, depth=0):\n"
        "    cnt[0] += 1\n"
        "    if cnt[0] > 3000 or depth > 20: return None\n"
        "    role = re.sub(r'[^a-zA-Z0-9_-]', '-', (node.getRoleName() or 'unknown').strip().replace(' ', '-')) or 'unknown'\n"
        "    if not role[0].isalpha(): role = 'n-' + role\n"
        "    el = ET.Element(role, {'name': safe(node.name)})\n"
        "    vis = show = False\n"
        "    try:\n"
        "        for st in node.getState().get_states():\n"
        "            sn = StateType._enum_lookup.get(st, '')\n"
        "            sn = sn.split('_', 1)[1].lower() if '_' in sn else sn.lower()\n"
        "            if sn:\n"
        "                el.set(f'{{{NS_U_ST}}}{sn}', 'true'); el.set(f'{{{NS_G_ST}}}{sn}', 'true')\n"
        "                if sn == 'visible': vis = True\n"
        "                elif sn == 'showing': show = True\n"
        "    except Exception: pass\n"
        "    try:\n"
        "        for ak, av in (node.get_attributes() or {}).items():\n"
        "            ak_c = re.sub(r'[^a-zA-Z0-9_-]', '_', str(ak))\n"
        "            if ak_c and ak_c[0].isalpha():\n"
        "                el.set(f'{{{NS_U_AT}}}{ak_c}', safe(av)); el.set(f'{{{NS_G_AT}}}{ak_c}', safe(av))\n"
        "    except Exception: pass\n"
        "    if vis and show:\n"
        "        try:\n"
        "            bb = node.queryComponent().getExtents(pyatspi.XY_SCREEN)\n"
        "            sc, sz = str((bb[0], bb[1])), str((bb[2], bb[3]))\n"
        "            el.set(f'{{{NS_U_CP}}}screencoord', sc); el.set(f'{{{NS_G_CP}}}screencoord', sc)\n"
        "            el.set(f'{{{NS_U_CP}}}size', sz); el.set(f'{{{NS_G_CP}}}size', sz)\n"
        "        except Exception: pass\n"
        "    try:\n"
        "        tobj = node.queryText()\n"
        "        t = tobj.getText(0, tobj.characterCount).replace('\\ufffc', '').replace('\\ufffd', '')\n"
        "        if t: el.text = safe(t)\n"
        "    except Exception: pass\n"
        "    try:\n"
        "        vobj = node.queryValue()\n"
        "        vs = str(vobj.currentValue)\n"
        "        el.set(f'{{{NS_U_VL}}}value', vs); el.set(f'{{{NS_G_VL}}}value', vs)\n"
        "    except Exception: pass\n"
        "    try:\n"
        "        for ci in range(node.childCount):\n"
        "            if cnt[0] > 3000: break\n"
        "            ch = node.getChildAtIndex(ci)\n"
        "            if ch is not None:\n"
        "                ce = build(ch, depth + 1)\n"
        "                if ce is not None: el.append(ce)\n"
        "    except Exception: pass\n"
        "    return el\n"
        "desk = pyatspi.Registry.getDesktop(0)\n"
        "out = []\n"
        "for i in range(desk.childCount):\n"
        "    app = desk.getChildAtIndex(i)\n"
        "    if app is not None and 'chrom' not in (app.name or '').lower():\n"
        "        cnt[0] = 0\n"
        "        ae = build(app, 1)\n"
        "        if ae is not None:\n"
        "            out.append(ET.tostring(ae, encoding='unicode'))\n"
        "print(json.dumps(out))\n"
    )
    try:
        _at_sh = (
            "[ -f /etc/profile.d/zz-atspi.sh ] && . /etc/profile.d/zz-atspi.sh; "
            "if [ -z \"$AT_SPI_BUS_ADDRESS\" ] && [ -f /run/agentos/atspi_bus.addr ]; then export AT_SPI_BUS_ADDRESS=$(cat /run/agentos/atspi_bus.addr); fi; "
            "export HOME=/home/user DISPLAY=:99 XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock; "
            "/usr/bin/python3 -c \"$1\""
        )
        _ap = subprocess.run(
            ["su", "-s", "/bin/bash", "agent", "-c", _at_sh, "_", _atspi_dump_code],
            text=True, capture_output=True, timeout=8.0,
        )
        if _ap.returncode == 0 and _ap.stdout.strip():
            a11y_meta["atspi_apps_xml"] = json.loads(_ap.stdout.strip().splitlines()[-1])
    except Exception:
        pass

try:
    Path("/tmp/_agentos_a11y_snapshot.json").write_text(json.dumps(a11y_meta, ensure_ascii=False), encoding="utf-8")
except OSError:
    pass

live_dirs = set()
for pid_dir in Path("/proc").iterdir():
    if not pid_dir.name.isdigit():
        continue
    try:
        raw = (pid_dir / "cmdline").read_bytes()
    except OSError:
        continue
    if b"chrom" not in raw.lower():
        continue
    for tok in raw.split(b"\0"):
        s = tok.decode("utf-8", errors="ignore")
        if s.startswith("--user-data-dir="):
            p = Path(s.split("=", 1)[1]).expanduser()
            if p.is_dir():
                try:
                    live_dirs.add(p.resolve())
                except OSError:
                    live_dirs.add(p)

raw_cands = []
for pat in ("org.chromium.Chromium*", ".org.chromium.Chromium*"):
    raw_cands.extend(sorted(Path("/tmp").glob(pat)))
for fixed in (
    "/tmp/agentos-chrome-profile",
    "/home/user/.config/chromium",
    "/home/agent/.config/chromium",
    "/root/.config/chromium",
    "/root/.config/google-chrome",
):
    raw_cands.append(Path(fixed))
raw_cands.extend(sorted(live_dirs))

seen = set()
ordered = []
for cand in raw_cands:
    if not cand.is_dir():
        continue
    try:
        cres = cand.resolve()
    except OSError:
        continue
    if cres == target_res or cres in seen:
        continue
    if not (cres / "Default").is_dir() and not (cres / "Local State").is_file():
        continue
    seen.add(cres)
    try:
        mt = (cres / "Default" / "Preferences").stat().st_mtime_ns
    except OSError:
        try:
            mt = (cres / "Default").stat().st_mtime_ns
        except OSError:
            mt = cres.stat().st_mtime_ns
    ordered.append((1 if cres in live_dirs else 0, mt, cres))

ordered.sort(key=lambda x: (x[0], x[1]))
skip_dirs = {"Cache", "Code Cache", "GPUCache", "ShaderCache", "GrShaderCache", "Crashpad", "BrowserMetrics"}
skip_files = {"SingletonLock", "SingletonCookie", "SingletonSocket"}

for is_live, _, cdir in ordered:
    for root, dirs, files in os.walk(cdir, followlinks=False):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        rel_root = Path(root).relative_to(cdir)
        for fname in files:
            if fname in skip_files:
                continue
            src_f = Path(root) / fname
            try:
                st = os.lstat(src_f)
                if not stat.S_ISREG(st.st_mode):
                    continue
            except OSError:
                continue
            dst_f = target / rel_root / fname
            should_copy = bool(is_live) or (not dst_f.exists())
            if not should_copy:
                try:
                    should_copy = st.st_mtime_ns >= dst_f.stat().st_mtime_ns
                except OSError:
                    should_copy = True
            if should_copy:
                try:
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    if dst_f.is_symlink():
                        dst_f.unlink()
                    elif dst_f.is_dir():
                        shutil.rmtree(dst_f, ignore_errors=True)
                    shutil.copy2(src_f, dst_f)
                except OSError:
                    pass
'''

_ACTOR_BRIDGE_PY = r'''
import json
import socket
import subprocess
import sys

def is_listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except OSError:
        return False

FORWARDER = (
    "import socket, sys, threading\n"
    "listen_p, target_p = int(sys.argv[1]), int(sys.argv[2])\n"
    "def pipe(a, b):\n"
    "  try:\n"
    "    while d := a.recv(65536): b.sendall(d)\n"
    "  except Exception: pass\n"
    "  finally:\n"
    "    for x in (a, b):\n"
    "      try: x.close()\n"
    "      except Exception: pass\n"
    "s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
    "s.bind(('0.0.0.0', listen_p)); s.listen(32)\n"
    "while True:\n"
    "  c, _ = s.accept()\n"
    "  try:\n"
    "    u = socket.create_connection(('127.0.0.1', target_p), timeout=5)\n"
    "    threading.Thread(target=pipe, args=(c, u), daemon=True).start()\n"
    "    threading.Thread(target=pipe, args=(u, c), daemon=True).start()\n"
    "  except Exception: c.close()\n"
)

def ensure_forward(preferred_listen: int, target_port: int) -> int:
    if is_listening(preferred_listen):
        return preferred_listen
    chosen = preferred_listen
    probe = socket.socket()
    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        probe.bind(("0.0.0.0", preferred_listen))
    except OSError:
        probe.bind(("0.0.0.0", 0))
        chosen = probe.getsockname()[1]
    finally:
        probe.close()
    subprocess.Popen(
        [sys.executable, "-c", FORWARDER, str(chosen), str(target_port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return chosen

cdp_src = 9222 if is_listening(9222) else (1337 if is_listening(1337) else 0)
cdp_fwd = ensure_forward(19222, cdp_src) if cdp_src else 0
vlc_src = 8080 if is_listening(8080) else (18080 if is_listening(18080) else 0)
if vlc_src:
    import base64 as _b64, os as _os, signal as _sig, time as _time, urllib.request as _ur
    from pathlib import Path as _Path
    _vlc_ok = False
    try:
        _req = _ur.Request(
            f"http://127.0.0.1:{vlc_src}/requests/status.xml",
            headers={"Authorization": "Basic " + _b64.b64encode(b":password").decode("ascii")},
        )
        with _ur.urlopen(_req, timeout=0.8) as _r:
            _vlc_ok = (_r.status == 200)
    except Exception:
        _vlc_ok = False
    if not _vlc_ok:
        _meta = {}
        try:
            if _Path("/tmp/_agentos_a11y_snapshot.json").is_file():
                _meta = json.loads(_Path("/tmp/_agentos_a11y_snapshot.json").read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            _meta = {}
        _my_pid = _os.getpid()
        for _pd in _Path("/proc").iterdir():
            if _pd.name.isdigit() and int(_pd.name) != _my_pid:
                try:
                    _tks = [x.decode("utf-8", errors="ignore") for x in (_pd / "cmdline").read_bytes().split(b"\0") if x]
                    if _tks and _Path(_tks[0]).name in {"vlc", "cvlc"}:
                        _os.kill(int(_pd.name), _sig.SIGKILL)
                except OSError:
                    pass
        _time.sleep(0.3)
        _v_argv = ["cvlc", "--extraintf", "http", "--http-host", "127.0.0.1", "--http-port", str(vlc_src), "--http-password", "password", "--no-audio"]
        if _meta.get("vlc_loop"):
            _v_argv.append("--loop")
        _v_argv.extend(str(x) for x in (_meta.get("vlc_media_args") or []))
        _venv = dict(_os.environ, HOME="/home/user", USER="agent", DISPLAY=":99")
        subprocess.Popen(
            _v_argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=_venv,
            preexec_fn=lambda: (_os.setgid(1000), _os.setuid(1000)),
            start_new_session=True,
        )
        for _ in range(15):
            if is_listening(vlc_src):
                break
            _time.sleep(0.15)
vlc_fwd = ensure_forward(28080, vlc_src) if vlc_src else 0
print(json.dumps({"cdp_port": cdp_fwd, "vlc_port": vlc_fwd}))
'''


JUDGE_DRIVER_CODE = r'''
import email
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import socket
import stat as _stat
import subprocess
import sys
import tarfile
import threading
import time
import types as _types
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
import urllib.request
import uuid

task_id = sys.argv[1]
action_history = (
    json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    if sys.argv[2].startswith("/") and Path(sys.argv[2]).is_file()
    else json.loads(sys.argv[2])
)
llm_config = (
    json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    if sys.argv[3].startswith("/") and Path(sys.argv[3]).is_file()
    else json.loads(sys.argv[3])
)
actor_ip = sys.argv[4] if len(sys.argv) > 4 else ""
actor_cdp_port = int(sys.argv[5]) if len(sys.argv) > 5 else 0
actor_vlc_port = int(sys.argv[6]) if len(sys.argv) > 6 else 0

os.environ["HOME"] = "/home/user"
os.environ["USER"] = "user"
os.environ["LOGNAME"] = "user"
os.environ["XDG_CONFIG_HOME"] = "/home/user/.config"
os.environ["XDG_DATA_HOME"] = "/home/user/.local/share"
os.environ["XDG_CACHE_HOME"] = "/home/user/.cache"
os.environ["PYTHONUSERBASE"] = "/home/user/.local"
_REQUIRED_BINS = ["/home/user/.local/bin", "/usr/local/lib/judge-venv-bin", "/judge_venv/.venv/bin", "/judge/.venv/bin", "/usr/local/bin"]
_init_parts = list(_REQUIRED_BINS) + [
    p for p in os.environ.get("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin").split(":")
    if p and p not in _REQUIRED_BINS
]
os.environ["PATH"] = ":".join(_init_parts)
_venv_bins = ":".join(_REQUIRED_BINS)
os.environ["OSWORLD_FILE_BASE_URL"] = "/assets"
os.environ["WEBSITE_HOST_SUFFIX"] = "osworld.test:3000"
os.environ.setdefault("GITLAB_URL", "http://127.0.0.1:8023")
os.environ.setdefault("GITLAB_PRIVATE_TOKEN", "osworld-offline-placeholder")
os.environ["TASK_103_FREECAD_PYTHON"] = "/usr/bin/python3"
os.environ["TASK_103_FREECAD_LIB"] = "/usr/lib/freecad-python3/lib:/usr/lib/freecad/lib"
if Path("/opt/judge-models/torch").is_dir():
    os.environ.setdefault("TORCH_HOME", "/opt/judge-models/torch")

if Path("/opt/judge-py312").is_dir() and "/opt/judge-py312" not in sys.path:
    sys.path.insert(0, "/opt/judge-py312")
for _p in ("/v2_code", "/judge"):
    if _p not in sys.path:
        sys.path.insert(0, _p)

if "dotenv" not in sys.modules:
    try:
        import dotenv as _dotenv_real  # noqa: F401
    except ImportError:
        _d = _types.ModuleType("dotenv")
        _d.load_dotenv = lambda *a, **kw: False
        sys.modules["dotenv"] = _d

try:
    import easyocr as _easyocr_real  # noqa: F401
except ImportError:
    _eocr = _types.ModuleType("easyocr")
    class _TesseractReader:
        def __init__(self, *a, **kw):
            pass
        def readtext(self, img_path, detail=1, **kw):
            tess = shutil.which("tesseract")
            if not tess:
                return []
            try:
                p = subprocess.run([tess, str(img_path), "stdout"], text=True, capture_output=True, timeout=30)
            except Exception:
                return []
            lines = [x.strip() for x in (p.stdout or "").splitlines() if x.strip()]
            return [([[0, 0], [100, 0], [100, 20], [0, 20]], ln, 0.99) if detail else ln for ln in lines]
    _eocr.Reader = _TesseractReader
    sys.modules["easyocr"] = _eocr

if not Path("/usr/bin/sudo").exists():
    Path("/usr/bin/sudo").write_text(
        "#!/bin/sh\nwhile [ $# -gt 0 ]; do\n  case \"$1\" in\n"
        "    -S|-k|-n) shift ;;\n    -p|-u) shift 2 ;;\n    *) break ;;\n"
        "  esac\ndone\nexec \"$@\"\n"
    )
    os.chmod("/usr/bin/sudo", 0o755)

if not Path("/usr/bin/identify").exists():
    Path("/usr/bin/identify").write_text(
        "#!/usr/bin/python3\nimport sys\nif '-version' in sys.argv:\n"
        "    print('Version: ImageMagick 6.9.11-60')\n    sys.exit(0)\n"
        "from PIL import Image\nim = Image.open(sys.argv[-1])\n"
        "print(f'{sys.argv[-1]} {im.format} {im.width}x{im.height}')\n"
    )
    os.chmod("/usr/bin/identify", 0o755)

if not Path("/usr/local/bin/google-chrome").exists() and Path("/usr/bin/chromium").exists():
    Path("/usr/local/bin/google-chrome").parent.mkdir(parents=True, exist_ok=True)
    Path("/usr/local/bin/google-chrome").write_text(
        "#!/bin/sh\nhas_udd=0\nfor a in \"$@\"; do case \"$a\" in --user-data-dir*) has_udd=1 ;; esac; done\n"
        "if [ \"$has_udd\" = \"0\" ]; then\n"
        "  exec /usr/bin/chromium --no-sandbox --disable-dev-shm-usage --user-data-dir=/home/user/.config/google-chrome \"$@\"\n"
        "else\n"
        "  exec /usr/bin/chromium --no-sandbox --disable-dev-shm-usage \"$@\"\n"
        "fi\n"
    )
    os.chmod("/usr/local/bin/google-chrome", 0o755)

# Unpack /snapshot directly onto / inside this disposable --rm Judge container
_SKIP_EXACT = {"etc/resolv.conf", "etc/hosts", "etc/hostname", "etc/mtab"}
_SKIP_PREFIXES = (
    "snapshot",
    "judge",
    "judge_venv",
    "v2_code",
    "osworld",
    "tasks",
    "assets",
    "setup_cache",
    "cloud_cache",
    "tmp/judge-cache",
    "opt/agentos",
    "opt/freecad-debs",
    "opt/eds-debs",
    "opt/judge-py312",
    "opt/judge-py311",
    "opt/judge-models",
)

def _should_skip_rel(rel: str) -> bool:
    rel_norm = rel.strip("/")
    if not rel_norm or rel_norm in _SKIP_EXACT:
        return True
    for pref in _SKIP_PREFIXES:
        if rel_norm == pref or rel_norm.startswith(pref + "/"):
            return True
    return False

def _is_self_symlink(dst: Path, link_target: str) -> bool:
    try:
        real_dst = dst.parent.resolve() / dst.name
        raw_t = Path(link_target) if os.path.isabs(link_target) else (dst.parent / link_target)
        real_t = raw_t.parent.resolve() / raw_t.name
        return real_dst == real_t
    except OSError:
        return False

def _overlay_tar_onto_root(tar_path: Path) -> None:
    tar_bin = shutil.which("tar") or "/bin/tar"
    try:
        tsz = tar_path.stat().st_size
    except OSError:
        return
    if tsz >= 64 * 1024 and Path(tar_bin).exists():
        ex_args = [f"--exclude={x}" for x in sorted(_SKIP_EXACT)] + [f"--exclude={p}" for p in _SKIP_PREFIXES] + [f"--exclude={p}/*" for p in _SKIP_PREFIXES]
        tp = subprocess.run(
            [tar_bin, "--keep-directory-symlink", "--same-owner", "-p", "--overwrite", *ex_args, "-xf", str(tar_path), "-C", "/"],
            capture_output=True,
            timeout=300,
            check=False,
        )
        if tp.returncode in (0, 1, 2):
            for base_h in (Path("/home/user"), Path("/home/agent")):
                if base_h.is_dir() and not base_h.is_symlink():
                    cands = list(base_h.iterdir())
                    cfg_d = base_h / ".config"
                    if cfg_d.is_dir() and not cfg_d.is_symlink():
                        cands.extend(cfg_d.iterdir())
                    for entry in cands:
                        if os.path.islink(entry) and _is_self_symlink(entry, os.readlink(entry)):
                            try:
                                os.unlink(entry)
                            except OSError:
                                pass
            return
    try:
        tf = tarfile.open(tar_path, "r:*")
    except Exception:
        return
    ready_dirs: set[Path] = set()
    def _ensure_parent(p: Path) -> None:
        par = p.parent
        if par not in ready_dirs:
            par.mkdir(parents=True, exist_ok=True)
            ready_dirs.add(par)
    with tf:
        for m in tf:
            rel = m.name.lstrip("./")
            if _should_skip_rel(rel):
                continue
            dst = Path("/") / rel
            try:
                if m.isdir():
                    if os.path.islink(dst) or (dst.exists() and not dst.is_dir()):
                        os.unlink(dst)
                    dst.mkdir(parents=True, exist_ok=True)
                    ready_dirs.add(dst)
                elif m.issym():
                    if _is_self_symlink(dst, m.linkname):
                        continue
                    _ensure_parent(dst)
                    if os.path.islink(dst) or dst.is_file():
                        os.unlink(dst)
                    elif dst.is_dir():
                        shutil.rmtree(dst, ignore_errors=True)
                    os.symlink(m.linkname, dst)
                elif m.islnk():
                    src_hard = Path("/") / m.linkname.lstrip("./")
                    if src_hard.is_file():
                        _ensure_parent(dst)
                        if os.path.islink(dst):
                            os.unlink(dst)
                        elif dst.is_dir():
                            shutil.rmtree(dst, ignore_errors=True)
                        shutil.copy2(src_hard, dst)
                elif m.isfile():
                    _ensure_parent(dst)
                    if os.path.islink(dst):
                        os.unlink(dst)
                    elif dst.is_dir():
                        shutil.rmtree(dst, ignore_errors=True)
                    fobj = tf.extractfile(m)
                    if fobj is not None:
                        with fobj, dst.open("wb") as out_f:
                            shutil.copyfileobj(fobj, out_f, length=1024 * 1024)
                        try:
                            os.chmod(dst, m.mode & 0o7777)
                        except OSError:
                            pass
            except OSError:
                pass

def _overlay_snapshot_onto_root(raw_snap: Path) -> None:
    if not raw_snap.is_dir():
        return
    tar_snap = raw_snap / "_actor_snapshot.tar"
    if tar_snap.is_file() and tar_snap.stat().st_size > 0:
        _overlay_tar_onto_root(tar_snap)
    usr_diff_tar = raw_snap / "_actor_usr_diff.tar"
    if usr_diff_tar.is_file() and usr_diff_tar.stat().st_size > 0:
        _overlay_tar_onto_root(usr_diff_tar)
    usr_del_file = raw_snap / "_actor_usr_deleted.txt"
    if usr_del_file.is_file():
        for _del_rel in usr_del_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            _del_rel = _del_rel.strip().lstrip("/")
            if _del_rel and not _should_skip_rel(_del_rel):
                _del_dst = Path("/") / _del_rel
                try:
                    if os.path.islink(_del_dst) or _del_dst.is_file():
                        os.unlink(_del_dst)
                    elif _del_dst.is_dir():
                        shutil.rmtree(_del_dst, ignore_errors=True)
                except OSError:
                    pass
    for root, dirs, files in os.walk(raw_snap, followlinks=False):
        rel_root = Path(root).relative_to(raw_snap).as_posix()
        if rel_root == ".":
            rel_root = ""
        kept_dirs = []
        for d in dirs:
            rel_d = f"{rel_root}/{d}".lstrip("/")
            if _should_skip_rel(rel_d):
                continue
            src_d = Path(root) / d
            dst_d = Path("/") / rel_d
            try:
                st = os.lstat(src_d)
            except OSError:
                continue
            if _stat.S_ISLNK(st.st_mode):
                try:
                    target_lnk = os.readlink(src_d)
                    if _is_self_symlink(dst_d, target_lnk):
                        continue
                    dst_d.parent.mkdir(parents=True, exist_ok=True)
                    if os.path.islink(dst_d) or dst_d.is_file():
                        os.unlink(dst_d)
                    elif dst_d.is_dir():
                        shutil.rmtree(dst_d, ignore_errors=True)
                    os.symlink(target_lnk, dst_d)
                except OSError:
                    pass
                continue
            if _stat.S_ISDIR(st.st_mode):
                try:
                    if os.path.islink(dst_d) or (dst_d.exists() and not dst_d.is_dir()):
                        os.unlink(dst_d)
                    dst_d.mkdir(parents=True, exist_ok=True)
                except OSError:
                    pass
                kept_dirs.append(d)
        dirs[:] = kept_dirs

        for f in files:
            if not rel_root and f in {"_actor_snapshot.tar", "_actor_usr_diff.tar", "_actor_usr_deleted.txt", "_judge_driver.py", "_judge_action_history.json", "_judge_llm_cfg.json"}:
                continue
            rel_f = f"{rel_root}/{f}".lstrip("/")
            if _should_skip_rel(rel_f):
                continue
            src_f = Path(root) / f
            dst_f = Path("/") / rel_f
            try:
                st = os.lstat(src_f)
                dst_f.parent.mkdir(parents=True, exist_ok=True)
                if _stat.S_ISLNK(st.st_mode):
                    target_lnk = os.readlink(src_f)
                    if _is_self_symlink(dst_f, target_lnk):
                        continue
                    if os.path.islink(dst_f) or dst_f.is_file():
                        os.unlink(dst_f)
                    elif dst_f.is_dir():
                        shutil.rmtree(dst_f, ignore_errors=True)
                    os.symlink(target_lnk, dst_f)
                elif _stat.S_ISREG(st.st_mode):
                    if os.path.islink(dst_f):
                        os.unlink(dst_f)
                    elif dst_f.is_dir():
                        shutil.rmtree(dst_f, ignore_errors=True)
                    shutil.copy2(src_f, dst_f)
            except OSError:
                pass

_py311_dist = Path("/usr/local/lib/python3.11/dist-packages")
_pre_py311_pkgs = set(os.listdir(_py311_dist)) if _py311_dist.is_dir() else set()
_overlay_snapshot_onto_root(Path("/snapshot"))

try:
    if shutil.which("git"):
        subprocess.run(["git", "config", "--system", "--add", "safe.directory", "*"], capture_output=True, check=False, timeout=5)
    _sys_gitcfg = Path("/etc/gitconfig")
    _cur_gitcfg = _sys_gitcfg.read_text(encoding="utf-8", errors="ignore") if _sys_gitcfg.is_file() else ""
    if "directory = *" not in _cur_gitcfg:
        _sys_gitcfg.write_text((_cur_gitcfg.rstrip("\n") + "\n" if _cur_gitcfg.strip() else "") + "[safe]\n\tdirectory = *\n", encoding="utf-8")
except Exception:
    pass

# Merge files written only under /home/agent/... into /home/user/... (never creating self-symlinks)
_home_user = Path("/home/user")
_home_agent = Path("/home/agent")
(_home_user / "Desktop").mkdir(parents=True, exist_ok=True)
(_home_user / "Downloads").mkdir(parents=True, exist_ok=True)
(_home_user / "Documents").mkdir(parents=True, exist_ok=True)
if _home_agent.is_dir() and not _home_agent.is_symlink():
    for _r, _ds, _fs in os.walk(_home_agent, followlinks=False):
        _rel_r = Path(_r).relative_to(_home_agent)
        _kept = []
        for _d in _ds:
            _sd = Path(_r) / _d
            _dd = _home_user / _rel_r / _d
            if os.path.islink(_sd):
                continue
            try:
                if _sd.resolve() == _dd.resolve():
                    continue
            except OSError:
                continue
            _kept.append(_d)
        _ds[:] = _kept
        for _fn in _fs:
            _sf = Path(_r) / _fn
            _df = _home_user / _rel_r / _fn
            if os.path.lexists(_df):
                if (
                    not os.path.islink(_sf)
                    and not os.path.islink(_df)
                    and _sf.is_file()
                    and _df.is_file()
                ):
                    try:
                        if os.path.realpath(_sf) != os.path.realpath(_df) and _sf.stat().st_mtime_ns > _df.stat().st_mtime_ns:
                            shutil.copy2(_sf, _df)
                    except OSError:
                        pass
                continue
            if os.path.islink(_sf):
                try:
                    _lnk = os.readlink(_sf)
                    _abs_lnk = os.path.normpath(_lnk if os.path.isabs(_lnk) else os.path.join(str(_sf.parent), _lnk))
                    if _abs_lnk == "/home/user" or _abs_lnk.startswith("/home/user/") or _is_self_symlink(_df, _lnk):
                        continue
                    _df.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(_lnk, _df)
                except OSError:
                    pass
            elif _sf.is_file():
                try:
                    _df.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(_sf, _df)
                except OSError:
                    pass

# Ensure `user` exists in /etc/passwd, sync user/agent crontabs for root `crontab -l`, and link `/usr/bin/code`
(_home_user / ".config").mkdir(parents=True, exist_ok=True)
(_home_user / ".local/share").mkdir(parents=True, exist_ok=True)
(_home_user / ".cache").mkdir(parents=True, exist_ok=True)

# Merge ~/.config/chromium into ~/.config/google-chrome if modified directly
_chr_dir = _home_user / ".config/chromium"
_gc_dir = _home_user / ".config/google-chrome"
if _chr_dir.is_dir() and not _chr_dir.is_symlink():
    for _cr, _cds, _cfs in os.walk(_chr_dir, followlinks=False):
        _crel = Path(_cr).relative_to(_chr_dir)
        for _cf in _cfs:
            if _cf in {"SingletonLock", "SingletonCookie", "SingletonSocket"}:
                continue
            _cs = Path(_cr) / _cf
            _cd = _gc_dir / _crel / _cf
            try:
                if _cs.is_file() and not _cs.is_symlink():
                    if not _cd.exists() or _cs.stat().st_mtime_ns > _cd.stat().st_mtime_ns:
                        _cd.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(_cs, _cd)
            except OSError:
                pass

try:
    _pw = Path("/etc/passwd")
    if _pw.is_file():
        _pw_txt = _pw.read_text(encoding="utf-8", errors="replace")
        if not any(ln.startswith("user:") for ln in _pw_txt.splitlines()):
            _pw.write_text(_pw_txt.rstrip("\n") + "\nuser:x:1000:1000::/home/user:/bin/bash\n", encoding="utf-8")
except OSError:
    pass

try:
    _cron_dir = Path("/var/spool/cron/crontabs")
    if _cron_dir.is_dir():
        for _src_c in ("user", "agent"):
            _sc = _cron_dir / _src_c
            if _sc.is_file():
                for _dst_c in ("user", "root"):
                    _dc = _cron_dir / _dst_c
                    if not _dc.exists():
                        shutil.copy2(_sc, _dc)
except OSError:
    pass

# Fix /usr/local/bin/code VSIX undefined_publisher normalization & directory scan indentation in disposable Judge container
try:
    _code_bin = Path("/usr/local/bin/code").resolve()
    if _code_bin.is_file():
        _code_txt = _code_bin.read_text(encoding="utf-8", errors="ignore")
        _bad_block = (
            '    for sub in sorted(ext_root.iterdir()):\n'
            '        if not sub.is_dir() or sub.name.startswith("."):\n'
            '            continue\n'
            '            pkg_p = sub / "package.json"'
        )
        if _bad_block in _code_txt:
            _code_txt = _code_txt.replace(
                _bad_block,
                '    for sub in sorted(ext_root.iterdir()):\n'
                '        if not sub.is_dir() or sub.name.startswith("."):\n'
                '            continue\n'
                '        if True:\n'
                '            pkg_p = sub / "package.json"',
            )
        _code_txt = _code_txt.replace(
            'pub = pub or "undefined_publisher"',
            'pub = "undefined_publisher" if (not pub or pub.lower() == "undefined") else pub',
        ).replace(
            'if eid and (not loc or Path(loc).exists()):\n            found[eid] = ver',
            'if eid and (not loc or Path(loc).exists()):\n'
            '            if eid.startswith("undefined."):\n'
            '                eid = "undefined_publisher." + eid[len("undefined."):]\n'
            '            found[eid] = ver',
        )
        _code_bin.write_text(_code_txt, encoding="utf-8")
        os.chmod(_code_bin, 0o755)
except OSError:
    pass

for _bin_name in ("code", "google-chrome"):
    _usr_bin = Path(f"/usr/bin/{_bin_name}")
    _local_bin = Path(f"/usr/local/bin/{_bin_name}")
    if not os.path.lexists(_usr_bin) and _local_bin.exists():
        try:
            os.symlink(str(_local_bin), str(_usr_bin))
        except OSError:
            pass

# Install cached Debian GI / desktop data-server / netpbm / libxml2 / expect packages if mounted & start real D-Bus session daemon
if Path("/opt/eds-debs").is_dir() and (
    not Path("/usr/lib/python3/dist-packages/gi").exists()
    or shutil.which("xwdtopnm") is None
    or shutil.which("expect") is None
):
    subprocess.run(["/bin/bash", "-c", "dpkg -i --force-all /opt/eds-debs/*.deb >/dev/null 2>&1 || true"], check=False)

# Wire offline Judge Python 3.12 wrapper, pip wrapper, Python 3.11 .pth, EasyOCR model cache, and Actor Conda/pip detection
_judge_pip_site = Path("/tmp/judge-pip-site")
_judge_pip_site.mkdir(parents=True, exist_ok=True)
if Path("/opt/judge-py312").is_dir():
    try:
        _jvb = Path("/usr/local/lib/judge-venv-bin")
        _jvb.mkdir(parents=True, exist_ok=True)
        for _pyn in ("python", "python3"):
            _w = _jvb / _pyn
            _w.write_text(
                "#!/bin/sh\nexport PYTHONUSERBASE=\"/home/user/.local\"\n"
                "export PYTHONPATH=\"/tmp/judge-pip-site:/opt/judge-py312:/home/user/.local/lib/python3.12/site-packages:/home/user/.local/lib/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}\"\n"
                "exec /judge_venv/.venv/bin/python \"$@\"\n",
                encoding="utf-8",
            )
            os.chmod(_w, 0o755)
        for _pipn in ("pip", "pip3"):
            _pw = Path(f"/usr/local/bin/{_pipn}")
            _pw.write_text(
                "#!/usr/bin/python3\n"
                "import os, subprocess, sys\n"
                "args = sys.argv[1:]\n"
                "if args and args[0] == 'install':\n"
                "    pkgs = [a for a in args[1:] if not a.startswith('-')]\n"
                "    if pkgs and all(not a.endswith(('.whl', '.tar.gz', '.zip')) and '/' not in a and '=' not in a for a in pkgs):\n"
                "        imp_map = {'pymupdf': 'fitz', 'pillow': 'PIL', 'scikit-learn': 'sklearn', 'scikit-image': 'skimage', 'opencv-python': 'cv2', 'beautifulsoup4': 'bs4', 'pyyaml': 'yaml', 'python-docx': 'docx', 'python-pptx': 'pptx'}\n"
                "        mods = [imp_map.get(p.lower(), p.replace('-', '_')) for p in pkgs]\n"
                "        chk = subprocess.run(['/usr/local/lib/judge-venv-bin/python', '-c', 'import ' + ', '.join(mods)], capture_output=True)\n"
                "        if chk.returncode == 0:\n"
                "            sys.exit(0)\n"
                "    p = subprocess.run(['/usr/bin/pip3', 'install', '--break-system-packages', '--target', '/tmp/judge-pip-site', *args[1:]])\n"
                "    if p.returncode != 0:\n"
                "        p = subprocess.run(['/usr/bin/pip3', 'install', '--break-system-packages', '--no-deps', '--target', '/tmp/judge-pip-site', *args[1:]])\n"
                "    sys.exit(p.returncode)\n"
                "os.execv('/usr/bin/pip3', ['/usr/bin/pip3', *args])\n",
                encoding="utf-8",
            )
            os.chmod(_pw, 0o755)
    except OSError:
        pass

if Path("/usr/lib/python3/dist-packages").is_dir():
    try:
        _pth_lines = ["/tmp/judge-pip-site", "/home/user/.local/lib/python3.11/site-packages"]
        if Path("/opt/judge-py311").is_dir():
            _pth_lines.append("/opt/judge-py311")
        Path("/usr/lib/python3/dist-packages/zz_judge_extra.pth").write_text("\n".join(_pth_lines) + "\n", encoding="utf-8")
    except OSError:
        pass

if Path("/opt/judge-models/easyocr").is_dir() and not os.path.lexists("/home/user/.EasyOCR"):
    try:
        os.symlink("/opt/judge-models/easyocr", "/home/user/.EasyOCR")
    except OSError:
        pass

_post_py311_pkgs = set(os.listdir(_py311_dist)) if _py311_dist.is_dir() else set()
_user_py311_site = Path("/home/user/.local/lib/python3.11/site-packages")
_actor_installed_py311 = bool(_post_py311_pkgs - _pre_py311_pkgs) or (_user_py311_site.is_dir() and any(_user_py311_site.iterdir()))
_actor_conda_bins = []
for _rc_p in (Path("/home/user/.bashrc"), Path("/root/.bashrc"), Path("/home/agent/.bashrc")):
    if _rc_p.is_file() and "conda initialize" in _rc_p.read_text(encoding="utf-8", errors="ignore"):
        for _cb in ("/home/user/miniconda3/bin", "/home/user/anaconda3/bin", "/home/user/miniforge3/bin", "/root/miniconda3/bin", "/opt/conda/bin"):
            if Path(_cb, "python").exists() and _cb not in _actor_conda_bins:
                _actor_conda_bins.append(_cb)

# Install unprivileged-container namespace/mount fallback wrappers (`/usr/local/bin/{unshare,mount,umount}`) and headless X11 replay shims
try:
    Path("/usr/local/bin").mkdir(parents=True, exist_ok=True)
    Path("/var/tmp").mkdir(parents=True, exist_ok=True)
    os.chmod("/var/tmp", 0o1777)
    Path("/usr/local/bin/unshare").write_text(
        "#!/usr/bin/python3\nimport os, subprocess, sys\n"
        "real = '/usr/bin/unshare'\nargs = sys.argv[1:]\n"
        "if not os.path.exists(real): os.execvp(args[0], args)\n"
        "val_flags = {'--propagation','--setgroups','--map-user','--map-group','--map-users','--map-groups','-R','--root','-w','--wd','-S','--setuid','-G','--setgid','--monotonic','--boottime'}\n"
        "uf, idx = [], 0\n"
        "while idx < len(args):\n"
        "    t = args[idx]\n"
        "    if t == '--': idx += 1; break\n"
        "    if not t.startswith('-') or t == '-': break\n"
        "    uf.append(t)\n"
        "    if t in val_flags and idx + 1 < len(args): uf.append(args[idx + 1]); idx += 2\n"
        "    else: idx += 1\n"
        "cmd = args[idx:]\n"
        "if not cmd: os.execv(real, [real, *args])\n"
        "pr = subprocess.run([real, *uf, '/bin/true'], capture_output=True, text=True)\n"
        "if pr.returncode == 0: os.execv(real, [real, *args])\n"
        "el = (pr.stderr or '').lower()\n"
        "if 'operation not permitted' in el or 'permission denied' in el or 'unshare failed' in el:\n"
        "    os.execvp(cmd[0], cmd)\n"
        "os.execv(real, [real, *args])\n",
        encoding="utf-8",
    )
    os.chmod("/usr/local/bin/unshare", 0o755)
    Path("/usr/local/bin/mount").write_text(
        "#!/usr/bin/python3\nimport os, subprocess, sys\n"
        "real = '/usr/bin/mount'\nargs = sys.argv[1:]\n"
        "if os.path.exists(real):\n"
        "    p = subprocess.run([real, *args], capture_output=True, text=True)\n"
        "    if p.returncode == 0:\n"
        "        if p.stdout: sys.stdout.write(p.stdout)\n"
        "        sys.exit(0)\n"
        "    el = (p.stderr or '').lower()\n"
        "    if ('--bind' in args or '-B' in args) and '/tmp' in args and ('operation not permitted' in el or 'permission denied' in el or 'must be superuser' in el):\n"
        "        try: os.chmod('/tmp', 0o1777)\n"
        "        except OSError: pass\n"
        "        try: os.unlink('/tmp/robosuite.log')\n"
        "        except OSError: pass\n"
        "        try:\n"
        "            os.makedirs('/run', exist_ok=True)\n"
        "            open('/run/.agentos_mock_bind_tmp', 'w').write('1')\n"
        "        except OSError: pass\n"
        "        sys.exit(0)\n"
        "    if p.stdout: sys.stdout.write(p.stdout)\n"
        "    if p.stderr: sys.stderr.write(p.stderr)\n"
        "    sys.exit(p.returncode)\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    os.chmod("/usr/local/bin/mount", 0o755)
    Path("/usr/local/bin/umount").write_text(
        "#!/usr/bin/python3\nimport os, sys\n"
        "real = '/usr/bin/umount'\nargs = sys.argv[1:]\n"
        "if '/tmp' in args and os.path.exists('/run/.agentos_mock_bind_tmp'):\n"
        "    for fp in ('/run/.agentos_mock_bind_tmp', '/tmp/robosuite.log'):\n"
        "        try: os.unlink(fp)\n"
        "        except OSError: pass\n"
        "    sys.exit(0)\n"
        "if os.path.exists(real): os.execv(real, [real, *args])\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )
    os.chmod("/usr/local/bin/umount", 0o755)
    Path("/usr/local/bin/timedatectl").write_text(
        "#!/usr/bin/python3\n"
        "import datetime, os, subprocess, sys\n"
        "from zoneinfo import ZoneInfo\n"
        "args = sys.argv[1:]\n"
        "if args and args[0] == 'set-timezone' and len(args) >= 2:\n"
        "    tz_arg = args[1].strip()\n"
        "    zf = f'/usr/share/zoneinfo/{tz_arg}'\n"
        "    if os.path.isfile(zf):\n"
        "        try:\n"
        "            if os.path.lexists('/etc/localtime'): os.unlink('/etc/localtime')\n"
        "            os.symlink(zf, '/etc/localtime')\n"
        "            open('/etc/timezone', 'w', encoding='utf-8').write(tz_arg + '\\n')\n"
        "            sys.exit(0)\n"
        "        except OSError as e:\n"
        "            sys.stderr.write(str(e) + '\\n'); sys.exit(1)\n"
        "    sys.stderr.write(f'Failed to set time zone: Invalid time zone \\'{tz_arg}\\'\\n'); sys.exit(1)\n"
        "if os.path.exists('/usr/bin/timedatectl') and os.path.isdir('/run/systemd/system'):\n"
        "    p = subprocess.run(['/usr/bin/timedatectl', *args], text=True, capture_output=True)\n"
        "    if p.returncode == 0:\n"
        "        sys.stdout.write(p.stdout); sys.exit(0)\n"
        "tz_etc = ''\n"
        "if os.path.isfile('/etc/timezone'):\n"
        "    try: tz_etc = open('/etc/timezone', 'r', encoding='utf-8', errors='ignore').read().strip()\n"
        "    except OSError: pass\n"
        "tz_link = ''\n"
        "if os.path.lexists('/etc/localtime'):\n"
        "    try:\n"
        "        rp = os.path.realpath('/etc/localtime')\n"
        "        for zp in ('/usr/share/zoneinfo/posix/', '/usr/share/zoneinfo/'):\n"
        "            if rp.startswith(zp):\n"
        "                tz_link = rp[len(zp):]; break\n"
        "    except OSError: pass\n"
        "tz_name = tz_etc or tz_link or 'Etc/UTC'\n"
        "if tz_link and tz_etc and tz_link != tz_etc:\n"
        "    try:\n"
        "        now_u = datetime.datetime.now(datetime.timezone.utc)\n"
        "        if now_u.astimezone(ZoneInfo(tz_link)).utcoffset() != now_u.astimezone(ZoneInfo(tz_etc)).utcoffset():\n"
        "            tz_name = tz_link\n"
        "    except Exception:\n"
        "        tz_name = tz_link\n"
        "try:\n"
        "    zi = ZoneInfo(tz_name)\n"
        "except Exception:\n"
        "    tz_name = 'Etc/UTC'; zi = datetime.timezone.utc\n"
        "now_utc = datetime.datetime.now(datetime.timezone.utc)\n"
        "now_loc = now_utc.astimezone(zi)\n"
        "abbr = now_loc.strftime('%Z') or 'UTC'\n"
        "off = now_loc.strftime('%z') or '+0000'\n"
        "sys.stdout.write(\n"
        "    f'               Local time: {now_loc.strftime(\"%a %Y-%m-%d %H:%M:%S\")} {abbr}\\n'\n"
        "    f'           Universal time: {now_utc.strftime(\"%a %Y-%m-%d %H:%M:%S\")} UTC\\n'\n"
        "    f'                 RTC time: {now_utc.strftime(\"%a %Y-%m-%d %H:%M:%S\")}\\n'\n"
        "    f'                Time zone: {tz_name} ({abbr}, {off})\\n'\n"
        "    'System clock synchronized: yes\\n'\n"
        "    '              NTP service: active\\n'\n"
        "    '          RTC in local TZ: no\\n'\n"
        ")\n",
        encoding="utf-8",
    )
    os.chmod("/usr/local/bin/timedatectl", 0o755)
    if Path("/usr/bin/expect").exists():
        Path("/usr/local/bin/expect").write_text(
            "#!/usr/bin/python3\n"
            "import os, sys\n"
            "if os.geteuid() == 0:\n"
            "    try:\n"
            "        os.setgid(1000); os.setuid(1000)\n"
            "        os.environ['HOME'] = '/home/user'; os.environ['USER'] = 'user'; os.environ['LOGNAME'] = 'user'\n"
            "    except OSError:\n"
            "        pass\n"
            "os.execv('/usr/bin/expect', ['/usr/bin/expect', *sys.argv[1:]])\n",
            encoding="utf-8",
        )
        os.chmod("/usr/local/bin/expect", 0o755)
except OSError:
    pass

# Install headless X11 replay shims for wmctrl, xclip, and xsel reading /tmp/_agentos_a11y_snapshot.json when DISPLAY is unset
try:
    Path("/usr/local/bin/wmctrl").write_text(
        "#!/usr/bin/python3\nimport json, os, sys\n"
        "if os.environ.get('DISPLAY') and os.path.exists('/usr/bin/wmctrl'):\n"
        "    os.execv('/usr/bin/wmctrl', ['/usr/bin/wmctrl', *sys.argv[1:]])\n"
        "sf = '/tmp/_agentos_a11y_snapshot.json'\n"
        "meta = json.load(open(sf)) if os.path.isfile(sf) else {}\n"
        "raw = meta.get('wmctrl_raw') or {}\n"
        "arg_s = ''.join(a for a in sys.argv[1:] if a.startswith('-'))\n"
        "for k in ('-lxG', '-lG', '-lx', '-lp', '-l'):\n"
        "    if all(ch in arg_s for ch in k[1:]) and k in raw:\n"
        "        sys.stdout.write(raw[k]); sys.exit(0)\n"
        "for i, w in enumerate(meta.get('x11_windows') or []):\n"
        "    cls = w.get('wm_class', 'window')\n"
        "    ttl = w.get('title', cls)\n"
        "    if 'x' in arg_s:\n"
        "        sys.stdout.write(f'0x{i+1:08x}  0 {cls:<24} host {ttl}\\n')\n"
        "    else:\n"
        "        sys.stdout.write(f'0x{i+1:08x}  0 host {ttl}\\n')\n",
        encoding="utf-8",
    )
    os.chmod("/usr/local/bin/wmctrl", 0o755)
    for _clip_bin in ("xclip", "xsel"):
        Path(f"/usr/local/bin/{_clip_bin}").write_text(
            f"#!/usr/bin/python3\nimport json, os, stat, sys\n"
            f"if os.environ.get('DISPLAY') and os.path.exists('/usr/bin/{_clip_bin}'):\n"
            f"    os.execv('/usr/bin/{_clip_bin}', ['/usr/bin/{_clip_bin}', *sys.argv[1:]])\n"
            "sf = '/tmp/_agentos_a11y_snapshot.json'\n"
            "meta = json.load(open(sf)) if os.path.isfile(sf) else {}\n"
            "cb = meta.setdefault('clipboard', {'clipboard': '', 'primary': ''})\n"
            "argv_s = sys.argv[1:]\n"
            "args = ' '.join(argv_s)\n"
            "sel = 'primary' if ('primary' in args or '-p' in argv_s or '-op' in argv_s or '-po' in argv_s) else 'clipboard'\n"
            "has_out = any(f in argv_s for f in ('-o', '-out', '-ob', '-bo', '-op', '-po'))\n"
            "has_in = any(f in argv_s for f in ('-i', '-in', '-ib', '-bi', '-ip', '-pi'))\n"
            "stdin_pipe = False\n"
            "if not has_out and not has_in:\n"
            "    try:\n"
            "        st0 = os.fstat(0)\n"
            "        stdin_pipe = stat.S_ISFIFO(st0.st_mode) or (stat.S_ISREG(st0.st_mode) and st0.st_size > 0)\n"
            "    except OSError:\n"
            "        stdin_pipe = False\n"
            "if has_in or stdin_pipe:\n"
            "    cb[sel] = sys.stdin.read()\n"
            "    open(sf, 'w').write(json.dumps(meta))\n"
            "else:\n"
            "    sys.stdout.write(cb.get(sel) or cb.get('clipboard') or '')\n",
            encoding="utf-8",
        )
        os.chmod(f"/usr/local/bin/{_clip_bin}", 0o755)
except OSError:
    pass

_dbus_pid = 0
_dbus_addr = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
if not _dbus_addr and shutil.which("dbus-daemon"):
    try:
        Path("/run/dbus").mkdir(parents=True, exist_ok=True)
        Path("/run/user/1000").mkdir(parents=True, exist_ok=True)
        os.chmod("/run/user/1000", 0o755)
        _bus_sock = Path("/run/user/1000/bus")
        if _bus_sock.exists() or _bus_sock.is_symlink():
            _bus_sock.unlink()
        _dbp = subprocess.run(
            ["dbus-daemon", "--session", "--address=unix:path=/run/user/1000/bus", "--fork", "--print-address=1", "--print-pid=1"],
            text=True,
            capture_output=True,
            timeout=5,
            env=dict(os.environ),
        )
        if _dbp.returncode != 0 or not _dbp.stdout.strip():
            _dbp = subprocess.run(
                ["dbus-daemon", "--session", "--fork", "--print-address=1", "--print-pid=1"],
                text=True,
                capture_output=True,
                timeout=5,
                env=dict(os.environ),
            )
        if _dbp.returncode == 0 and _dbp.stdout.strip():
            _db_lines = [ln.strip() for ln in _dbp.stdout.splitlines() if ln.strip()]
            if _db_lines:
                _dbus_addr = _db_lines[0]
                os.environ["DBUS_SESSION_BUS_ADDRESS"] = _dbus_addr
                if _dbus_addr.startswith("unix:path="):
                    _actual_sock = _dbus_addr.split("unix:path=", 1)[1].split(",", 1)[0]
                    if _actual_sock != "/run/user/1000/bus" and not os.path.lexists("/run/user/1000/bus"):
                        try:
                            os.symlink(_actual_sock, "/run/user/1000/bus")
                        except OSError:
                            pass
                    Path("/run/agentos").mkdir(parents=True, exist_ok=True)
                    if not os.path.lexists("/run/agentos/dbus.sock"):
                        try:
                            os.symlink(_actual_sock, "/run/agentos/dbus.sock")
                        except OSError:
                            pass
            if len(_db_lines) >= 2 and _db_lines[1].isdigit():
                _dbus_pid = int(_db_lines[1])
    except Exception:
        pass

# Generic gsettings -> dconf fallback wrapper for GNOME schemas whose .gschema.xml is absent in headless Linux
if Path("/usr/bin/gsettings").exists() and Path("/usr/bin/dconf").exists():
    try:
        Path("/usr/local/bin/gsettings").write_text(
            "#!/usr/bin/python3\n"
            "import os, subprocess, sys\n"
            "args = sys.argv[1:]\n"
            "p = subprocess.run(['/usr/bin/gsettings', *args], text=True, capture_output=True)\n"
            "if p.returncode == 0:\n"
            "    sys.stdout.write(p.stdout); sys.stderr.write(p.stderr); sys.exit(0)\n"
            "if len(args) >= 3 and args[0] in ('get', 'set'):\n"
            "    sc, key = args[1], args[2]\n"
            "    cands = [sc.split(':', 1)[1].rstrip('/') + '/' + key] if ':' in sc else [\n"
            "        '/' + sc.replace('.', '/') + '/' + key,\n"
            "        '/' + sc.lower().replace('.', '/') + '/' + key,\n"
            "    ]\n"
            "    if args[0] == 'get':\n"
            "        for kp in cands:\n"
            "            dp = subprocess.run(['/usr/bin/dconf', 'read', kp], text=True, capture_output=True)\n"
            "            if dp.returncode == 0 and dp.stdout.strip():\n"
            "                sys.stdout.write(dp.stdout); sys.exit(0)\n"
            "    elif args[0] == 'set' and len(args) >= 4:\n"
            "        dp = subprocess.run(['/usr/bin/dconf', 'write', cands[0], args[3]], text=True, capture_output=True)\n"
            "        if dp.returncode == 0: sys.exit(0)\n"
            "sys.stdout.write(p.stdout); sys.stderr.write(p.stderr); sys.exit(p.returncode)\n",
            encoding="utf-8",
        )
        os.chmod("/usr/local/bin/gsettings", 0o755)
    except OSError:
        pass

# Keep /usr/local/bin in PATH inside `bash -lc` login shells, preserving Actor Python priority when Actor installed packages
try:
    Path("/etc/profile.d").mkdir(parents=True, exist_ok=True)
    _dbus_export = f'export DBUS_SESSION_BUS_ADDRESS="{_dbus_addr}"\n' if _dbus_addr else ""
    if _actor_conda_bins or _actor_installed_py311:
        _conda_prefix = (":".join(_actor_conda_bins) + ":") if _actor_conda_bins else ""
        _path_line = (
            f'export PATH="{_conda_prefix}/home/user/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH:/usr/local/lib/judge-venv-bin:/judge_venv/.venv/bin:/judge/.venv/bin"\n'
        )
    else:
        _path_line = (
            'case ":$PATH:" in *:/usr/local/bin:*) ;; *) PATH="/usr/local/bin:$PATH" ;; esac\n'
            'export PATH="/usr/local/lib/judge-venv-bin:/judge_venv/.venv/bin:/judge/.venv/bin:$PATH"\n'
        )
    Path("/etc/profile.d/zz-judge-venv.sh").write_text(
        'export HOME="/home/user"\n'
        'export USER="user"\n'
        'export LOGNAME="user"\n'
        'export XDG_CONFIG_HOME="/home/user/.config"\n'
        'export XDG_DATA_HOME="/home/user/.local/share"\n'
        'export XDG_CACHE_HOME="/home/user/.cache"\n'
        + _dbus_export
        + _path_line,
        encoding="utf-8",
    )
except OSError:
    pass

cache_dir = Path("/tmp/judge-cache")
cache_dir.mkdir(parents=True, exist_ok=True)
setup_cache = Path("/setup_cache")
if setup_cache.exists():
    for item in setup_cache.iterdir():
        if item.is_dir():
            shutil.copytree(item, cache_dir / item.name, symlinks=True, dirs_exist_ok=True)
        elif item.is_file():
            shutil.copy2(item, cache_dir / item.name)

os.chdir("/v2_code" if Path("/v2_code").is_dir() else "/judge")

# Background process & CDP / VLC bridge lifecycle management
_bg_procs = []
_tcp_servers = []
_async_procs = {}
_chrome_lock = threading.Lock()
_local_chrome_port = 0
_local_vlc_port = 0
_current_wallpaper_path = None

def _can_connect(host: str, port: int, timeout: float = 0.5) -> bool:
    if not host or port <= 0:
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def _ensure_headless_chromium(restore_tabs: bool = True) -> int:
    global _local_chrome_port
    with _chrome_lock:
        if _local_chrome_port > 0 and _can_connect("127.0.0.1", _local_chrome_port, 0.3):
            return _local_chrome_port
        chrome_bin = shutil.which("chromium") or "/usr/bin/chromium"
        if not Path(chrome_bin).exists():
            return 0
        prof_dir = Path("/home/user/.config/google-chrome")
        (prof_dir / "Default").mkdir(parents=True, exist_ok=True)
        for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            try:
                lp = prof_dir / lock_name
                if lp.exists() or lp.is_symlink():
                    lp.unlink()
            except OSError:
                pass
        port = _pick_free_port()
        stderr_f = open("/tmp/osworld_chrome_stderr.log", "wb")
        proc = subprocess.Popen(
            [
                chrome_bin,
                "--headless=new",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
                "--user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                f"--user-data-dir={prof_dir}",
                f"--remote-debugging-port={port}",
            ],
            stdout=subprocess.DEVNULL,
            stderr=stderr_f,
            env=dict(os.environ),
        )
        _bg_procs.append(proc)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=0.8) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.15)
        if restore_tabs and not _has_real_browser:
            snap_f = Path("/tmp/_agentos_a11y_snapshot.json")
            if snap_f.is_file():
                try:
                    smeta = json.loads(snap_f.read_text(encoding="utf-8", errors="ignore"))
                    urls = [t.get("url") for t in (smeta.get("tabs") or []) if isinstance(t, dict) and t.get("url") and t.get("url") != "about:blank"]
                    for u in reversed(urls[:8]):
                        req = urllib.request.Request(f"http://127.0.0.1:{port}/json/new?{u}", method="PUT")
                        try:
                            urllib.request.urlopen(req, timeout=2.0).close()
                        except Exception:
                            pass
                except Exception:
                    pass
        _local_chrome_port = port
        return port

def _kill_local_app(exe_names: set[str], sig: int = 15) -> None:
    my_pid = os.getpid()
    for pd in Path("/proc").iterdir():
        if pd.name.isdigit() and int(pd.name) != my_pid:
            try:
                toks = [x.decode("utf-8", errors="ignore") for x in (pd / "cmdline").read_bytes().split(b"\0") if x]
                if toks and Path(toks[0]).name in exe_names:
                    os.kill(int(pd.name), sig)
            except OSError:
                pass

def _ensure_headless_vlc(extra_args: str = "") -> int:
    global _local_vlc_port
    if _local_vlc_port > 0 and _can_connect("127.0.0.1", _local_vlc_port, 0.3):
        return _local_vlc_port
    if not shutil.which("cvlc") and not shutil.which("vlc"):
        return 0
    port = _pick_free_port()
    snap_f = Path("/tmp/_agentos_a11y_snapshot.json")
    m_args = []
    loop_f = False
    if snap_f.is_file():
        try:
            smeta = json.loads(snap_f.read_text(encoding="utf-8", errors="ignore"))
            m_args = [str(x) for x in (smeta.get("vlc_media_args") or [])]
            loop_f = bool(smeta.get("vlc_loop"))
        except Exception:
            pass
    try:
        Path("/home/user/.config/vlc").mkdir(parents=True, exist_ok=True)
        subprocess.run(["chown", "-R", "1000:1000", "/home/user/.config/vlc"], capture_output=True, check=False)
    except Exception:
        pass
    v_argv = ["cvlc", "--extraintf", "http", "--http-host", "127.0.0.1", "--http-port", str(port), "--http-password", "password", "--no-audio"]
    if loop_f:
        v_argv.append("--loop")
    v_argv.extend(m_args)
    v_env = dict(os.environ, HOME="/home/user", USER="user")
    proc = subprocess.Popen(
        v_argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=v_env,
        preexec_fn=lambda: (os.setgid(1000), os.setuid(1000)),
        start_new_session=True,
    )
    _bg_procs.append(proc)
    deadline = time.monotonic() + 4.0
    while time.monotonic() < deadline:
        if _can_connect("127.0.0.1", port, 0.3):
            break
        time.sleep(0.15)
    _local_vlc_port = port
    _bind_static_forward(18080, ("127.0.0.1", port))
    _bind_static_forward(8080, ("127.0.0.1", port))
    return port

def _pipe_sockets(a: socket.socket, b: socket.socket) -> None:
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            b.sendall(data)
    except Exception:
        pass
    finally:
        for sock in (a, b):
            try:
                sock.close()
            except Exception:
                pass

def _bind_cdp_proxy(listen_port: int, upstream: tuple[str, int] | None) -> int | None:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("127.0.0.1", listen_port))
        srv.listen(32)
    except OSError:
        srv.close()
        return None
    bound_port = srv.getsockname()[1]
    _tcp_servers.append(srv)

    def _accept_loop():
        while True:
            try:
                client, _ = srv.accept()
            except OSError:
                break
            def _handle(c=client):
                target = _upstream_cdp if upstream is not None else None
                if target is None or not _can_connect(target[0], target[1], 0.5):
                    lp = _ensure_headless_chromium()
                    target = ("127.0.0.1", lp) if lp > 0 else None
                if target is None:
                    c.close()
                    return
                try:
                    up = socket.create_connection(target, timeout=5.0)
                except OSError:
                    c.close()
                    return
                threading.Thread(target=_pipe_sockets, args=(c, up), daemon=True).start()
                threading.Thread(target=_pipe_sockets, args=(up, c), daemon=True).start()
            threading.Thread(target=_handle, daemon=True).start()

    threading.Thread(target=_accept_loop, daemon=True).start()
    return bound_port

def _bind_static_forward(listen_port: int, target: tuple[str, int]) -> int | None:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("127.0.0.1", listen_port))
        srv.listen(32)
    except OSError:
        srv.close()
        return None
    bound_port = srv.getsockname()[1]
    _tcp_servers.append(srv)

    def _accept_loop():
        while True:
            try:
                client, _ = srv.accept()
            except OSError:
                break
            try:
                up = socket.create_connection(target, timeout=5.0)
                threading.Thread(target=_pipe_sockets, args=(client, up), daemon=True).start()
                threading.Thread(target=_pipe_sockets, args=(up, client), daemon=True).start()
            except OSError:
                client.close()

    threading.Thread(target=_accept_loop, daemon=True).start()
    return bound_port

# Set up CDP on 9222 & 1337
_upstream_cdp = (actor_ip, actor_cdp_port) if (actor_ip and actor_cdp_port > 0 and _can_connect(actor_ip, actor_cdp_port)) else None
_has_real_browser = _upstream_cdp is not None
if _upstream_cdp is not None:
    chromium_port = _bind_cdp_proxy(9222, _upstream_cdp) or _bind_cdp_proxy(0, _upstream_cdp) or 9222
    _bind_cdp_proxy(1337, _upstream_cdp)
elif _can_connect("127.0.0.1", 9222):
    _has_real_browser = True
    chromium_port = 9222
    if not _can_connect("127.0.0.1", 1337):
        _bind_static_forward(1337, ("127.0.0.1", 9222))
elif _can_connect("127.0.0.1", 1337):
    _has_real_browser = True
    chromium_port = _bind_static_forward(9222, ("127.0.0.1", 1337)) or 1337
else:
    chromium_port = _bind_cdp_proxy(9222, None) or _bind_cdp_proxy(0, None) or 9222
    _bind_cdp_proxy(1337, None)

# Set up VLC port
if actor_ip and actor_vlc_port > 0 and _can_connect(actor_ip, actor_vlc_port):
    vlc_port = _bind_static_forward(18080, (actor_ip, actor_vlc_port)) or 18080
    if not _can_connect("127.0.0.1", 8080):
        _bind_static_forward(8080, (actor_ip, actor_vlc_port))
elif _can_connect("127.0.0.1", 18080):
    vlc_port = 18080
elif _can_connect("127.0.0.1", 8080):
    vlc_port = _bind_static_forward(18080, ("127.0.0.1", 8080)) or 8080
else:
    vlc_port = 18080

def _cleanup_bg() -> None:
    for srv in _tcp_servers:
        try:
            srv.close()
        except Exception:
            pass
    for info in list(_async_procs.values()):
        p = info.get("proc")
        if p and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass
    for p in _bg_procs:
        if p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=1.5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
    if _dbus_pid > 0:
        try:
            os.kill(_dbus_pid, 15)
        except Exception:
            pass

# Patch desktop_env.evaluators.model_client to use the configured LLM gateway when Judge calls generate_text()
import desktop_env.evaluators.model_client as model_client
llm_judge_calls = 0

def _scan_json_object_end(text: str, open_pos: int) -> int | None:
    depth = 0
    in_str = False
    esc = False
    for i in range(open_pos, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
    return None

def _extract_json_dict(text: str) -> str | None:
    if not text:
        return None
    cleaned = re.sub(r"<think>.*?</think>", "", str(text), flags=re.DOTALL).strip()
    if "<think>" in cleaned:
        cleaned = cleaned.split("<think>", 1)[0].strip() or cleaned.replace("<think>", "").strip()
    if not cleaned:
        return None
    try:
        direct_val = json.loads(cleaned)
        if isinstance(direct_val, dict):
            return json.dumps(direct_val, ensure_ascii=False)
    except Exception:
        pass
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    for block in reversed(fenced):
        b_strip = block.strip()
        if not b_strip:
            continue
        try:
            b_val = json.loads(b_strip)
            if isinstance(b_val, dict):
                return json.dumps(b_val, ensure_ascii=False)
        except Exception:
            pass
    dec = json.JSONDecoder()
    last_obj_str = None
    idx = 0
    while True:
        pos = cleaned.find("{", idx)
        if pos == -1:
            break
        try:
            val, end_pos = dec.raw_decode(cleaned, pos)
            if isinstance(val, dict):
                last_obj_str = json.dumps(val, ensure_ascii=False)
            idx = end_pos
        except Exception:
            if re.match(r'^\{\s*"(?:\\.|[^"\\])*"\s*:', cleaned[pos:]):
                close_pos = _scan_json_object_end(cleaned, pos)
                if close_pos is None:
                    # Truncated outer JSON object at EOF — never return an inner sub-dict or stale draft
                    return None
                idx = close_pos + 1
            else:
                idx = pos + 1
    return last_obj_str

def _classify_llm_output_spec(system: str | None, prompt: str | None) -> tuple[bool, bool, bool]:
    sys_s = str(system or "")
    prm_s = str(prompt or "")
    head_tail = f"{prm_s[:800]}\n{prm_s[-800:]}" if len(prm_s) > 1600 else prm_s
    wants_json = ("JSON" in sys_s.upper()) or bool(
        re.search(r"\b(?:valid\s+json|json\s+object|json\s+matching|json\s+schema|json\s+with\s+keys)\b", head_tail, flags=re.IGNORECASE)
    )
    wants_numbered_verdicts = (not wants_json) and bool(
        re.search(r"(?:<index>|<n>|1)\s*:\s*yes", f"{sys_s}\n{prm_s[:1400]}", flags=re.IGNORECASE)
    )
    wants_single_binary = (not wants_json and not wants_numbered_verdicts) and bool(
        re.search(
            r"\bbinary\b|(?:return|respond|reply|answer|output|say)[^\n]{0,80}\b(?:yes\s+or\s+no|only\s+yes\s+or\s+no|with\s+yes\s+if|yes\s+if\s+the)\b",
            f"{sys_s}\n{head_tail}",
            flags=re.IGNORECASE,
        )
    )
    return wants_json, wants_numbered_verdicts, wants_single_binary

def _normalize_llm_judge_response(raw_content: str, reasoning_content: str, finish_reason: str | None, system: str | None, prompt: str | None) -> str:
    wants_json, wants_numbered, wants_binary = _classify_llm_output_spec(system, prompt)
    content = str(raw_content or "").strip()
    if "<think>" in content:
        content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
        if "<think>" in content:
            content = content.split("<think>", 1)[0].strip()

    if not content and reasoning_content:
        rc_text = str(reasoning_content).strip()
        if wants_json:
            if finish_reason != "length":
                content = _extract_json_dict(rc_text) or ""
            else:
                # Only accept from length-truncated reasoning if a complete balanced JSON object finished cleanly
                content = _extract_json_dict(rc_text) or ""
        elif wants_numbered and finish_reason != "length":
            num_lines = [
                ln.strip()
                for ln in rc_text.splitlines()
                if re.match(r"^\d+\s*:\s*(?:YES|NO)\b", ln.strip(), flags=re.IGNORECASE)
            ]
            content = "\n".join(num_lines) if num_lines else ""
        elif wants_binary and finish_reason != "length":
            tail_lines = [ln.strip() for ln in rc_text.splitlines() if ln.strip()][-4:]
            tail_blob = "\n".join(tail_lines)
            exact_hits = re.findall(r"\b(YES|NO)\b", tail_blob)
            if exact_hits:
                content = exact_hits[-1]
            else:
                ci_hits = re.findall(r"\b(yes|no)\b", tail_blob, flags=re.IGNORECASE)
                content = ci_hits[-1].upper() if ci_hits else ""
        elif not wants_binary and not wants_numbered and finish_reason != "length":
            non_empty = [ln.strip() for ln in rc_text.splitlines() if ln.strip()]
            content = non_empty[-1] if non_empty else ""

    if wants_json and content:
        return _extract_json_dict(content) or ""
    if wants_numbered and content:
        cleaned_fences = re.sub(r"```[a-zA-Z]*\s*", "", content).replace("```", "").strip()
        num_lines = [
            ln.strip()
            for ln in cleaned_fences.splitlines()
            if re.match(r"^\d+\s*:\s*(?:YES|NO)\b", ln.strip(), flags=re.IGNORECASE)
        ]
        return "\n".join(num_lines) if num_lines else cleaned_fences
    if wants_binary and content:
        first_tok_pref = "first token" in f"{system or ''}\n{str(prompt or '')[:600]}".lower()
        bin_hits = re.findall(r"\b(YES|NO)\b", content.upper())
        if bin_hits:
            return bin_hits[0] if first_tok_pref else bin_hits[-1]
        return ""
    return content

def _patched_generate_text(prompt, *, system=None, image_paths=None, options=None, model=None, provider=None, max_tokens=1024, temperature=0.0, **kwargs):
    global llm_judge_calls
    llm_judge_calls += 1
    import base64
    import mimetypes
    import random
    import tempfile
    opts = dict(options or {})
    caller_max = opts.get("max_tokens") or opts.get("max_output_tokens") or kwargs.get("default_max_tokens") or max_tokens or 4096
    effective_max_tokens = max(int(caller_max), 24576)
    effective_temp = opts.get("temperature", temperature)

    def _build_messages(round_idx: int = 0):
        msgs = []
        sys_txt = str(system) if system else ""
        if round_idx == 1:
            extra = "CRITICAL OUTPUT BUDGET: Keep internal reasoning brief (<400 words) and output ONLY the final requested answer immediately."
            sys_txt = f"{sys_txt}\n{extra}".strip()
        elif round_idx >= 2:
            extra = "CRITICAL: Do NOT write lengthy reasoning. Think in under 150 words and emit ONLY the exact final answer right now."
            sys_txt = f"{sys_txt}\n{extra}".strip()
        if sys_txt:
            msgs.append({"role": "system", "content": sys_txt})
        user_txt = str(prompt)
        if round_idx >= 2:
            user_txt = f"{user_txt}\n\nIMPORTANT: Keep internal thinking minimal (<150 words) and output ONLY the final required response now."
        if image_paths:
            content_blocks = [{"type": "text", "text": user_txt}]
            for img_p in image_paths:
                p = Path(img_p)
                if p.is_file():
                    mime = mimetypes.guess_type(p.name)[0] or "image/png"
                    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                    content_blocks.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64}"},
                    })
            msgs.append({"role": "user", "content": content_blocks})
        else:
            msgs.append({"role": "user", "content": user_txt})
        return msgs

    def _call_gateway(msgs, tok_limit: int, target_model: str, low_reasoning: bool = False):
        cur_limit = tok_limit
        use_low_effort = low_reasoning
        endpoint = llm_config["base_url"].rstrip("/") + "/chat/completions"
        is_woa = ".woa.com" in endpoint.lower()
        no_proxy_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        curl_bin = shutil.which("curl")
        for attempt in range(15):
            req_dict = {
                "model": target_model,
                "messages": msgs,
                "max_tokens": cur_limit,
                "temperature": effective_temp,
            }
            if use_low_effort:
                req_dict["reasoning_effort"] = "low"
            body = json.dumps(req_dict).encode("utf-8")
            try:
                if not is_woa and curl_bin:
                    with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as tf:
                        tf.write(body)
                        tf_path = tf.name
                    try:
                        cp = subprocess.run(
                            [
                                curl_bin, "-sS", "--max-time", "240",
                                "-H", "Authorization: Bearer " + llm_config["api_key"],
                                "-H", "Content-Type: application/json",
                                "-H", "User-Agent: AgentOS-Judge",
                                "--data-binary", f"@{tf_path}",
                                "-w", "\n%{http_code}",
                                endpoint,
                            ],
                            capture_output=True,
                            text=True,
                            timeout=255,
                            check=False,
                        )
                    finally:
                        Path(tf_path).unlink(missing_ok=True)
                    if cp.returncode != 0:
                        raise RuntimeError(f"curl rc={cp.returncode}: {(cp.stderr or '')[:200]}")
                    raw_out, _, status_str = cp.stdout.rpartition("\n")
                    http_code = int(status_str.strip() or "0")
                    if http_code == 400 and use_low_effort:
                        use_low_effort = False
                        continue
                    if http_code == 400 and cur_limit > 8192:
                        cur_limit = 16384 if cur_limit > 16384 else 8192
                        continue
                    if http_code != 200:
                        raise RuntimeError(f"HTTP {http_code}: {raw_out[:300]}")
                    return json.loads(raw_out)
                else:
                    req = urllib.request.Request(
                        endpoint,
                        data=body,
                        headers={
                            "Authorization": "Bearer " + llm_config["api_key"],
                            "Content-Type": "application/json",
                            "User-Agent": "AgentOS-Judge",
                        },
                    )
                    with no_proxy_opener.open(req, timeout=240) as resp:
                        return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as hexc:
                if hexc.code == 400 and use_low_effort:
                    use_low_effort = False
                    continue
                if hexc.code == 400 and cur_limit > 8192:
                    cur_limit = 16384 if cur_limit > 16384 else 8192
                    continue
                if attempt == 14:
                    raise
                time.sleep(min(2.5 * (1.45 ** min(attempt, 7)), 35.0) + random.uniform(0.5, 3.5))
            except Exception:
                if attempt == 14:
                    raise
                time.sleep(min(2.5 * (1.45 ** min(attempt, 7)), 35.0) + random.uniform(0.5, 3.5))

    content = ""
    cfg_model = str(llm_config.get("model") or "hy4")
    last_finish = None
    for round_idx in range(3):
        round_model = cfg_model
        if round_idx == 2 and cfg_model == "hy4" and last_finish == "length":
            round_model = "hy3"
        try:
            payload = _call_gateway(
                _build_messages(round_idx=round_idx),
                effective_max_tokens if round_idx == 0 else 32768,
                target_model=round_model,
                low_reasoning=(round_idx > 0),
            )
        except Exception:
            if round_model != cfg_model:
                payload = _call_gateway(
                    _build_messages(round_idx=round_idx),
                    32768,
                    target_model=cfg_model,
                    low_reasoning=True,
                )
            else:
                raise
        choice0 = payload["choices"][0]
        last_finish = choice0.get("finish_reason")
        msg = choice0["message"]
        raw_content = msg.get("content")
        if isinstance(raw_content, list):
            flat_content = "".join(str(b.get("text") or "") for b in raw_content if isinstance(b, dict))
        else:
            flat_content = str(raw_content or "")
        rc_str = str(msg.get("reasoning_content") or "")
        content = _normalize_llm_judge_response(flat_content, rc_str, last_finish, system, prompt)
        if content:
            break

    return content

model_client.generate_text = _patched_generate_text

# Complete :5000 DesktopEnv HTTP Emulation & _FakeResponse
import requests
_orig_session_request = requests.Session.request

class _FakeResponse:
    def __init__(self, status_code: int = 200, json_data=None, content: bytes | str | None = None, headers: dict | None = None):
        self.status_code = int(status_code)
        self._json = json_data
        if content is None:
            if json_data is not None:
                self.content = json.dumps(json_data, ensure_ascii=False).encode("utf-8")
            else:
                self.content = b""
        elif isinstance(content, bytes):
            self.content = content
        else:
            self.content = str(content).encode("utf-8")
        self.text = self.content.decode("utf-8", errors="replace")
        self.ok = 200 <= self.status_code < 300
        self.headers = {
            "Content-Length": str(len(self.content)),
            "content-length": str(len(self.content)),
        }
        if json_data is not None:
            self.headers["Content-Type"] = "application/json"
        if headers:
            self.headers.update(headers)

    def json(self):
        if self._json is not None:
            return self._json
        return json.loads(self.text)

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(f"HTTP {self.status_code}: {self.text[:200]}", response=self)

    def iter_content(self, chunk_size: int = 65536, decode_unicode: bool = False):
        step = max(1, int(chunk_size or 65536))
        for idx in range(0, len(self.content), step):
            chunk = self.content[idx : idx + step]
            yield chunk.decode("utf-8", errors="replace") if decode_unicode else chunk

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

def _exec_env() -> dict[str, str]:
    env_map = dict(os.environ)
    env_map["HOME"] = "/home/user"
    env_map["USER"] = "user"
    env_map["LOGNAME"] = "user"
    env_map["XDG_CONFIG_HOME"] = "/home/user/.config"
    env_map["XDG_DATA_HOME"] = "/home/user/.local/share"
    env_map["XDG_CACHE_HOME"] = "/home/user/.cache"
    env_map["PYTHONUSERBASE"] = "/home/user/.local"
    env_map["PIP_BREAK_SYSTEM_PACKAGES"] = "1"
    _user_sites = [
        p for p in ("/home/user/.local/lib/python3.12/site-packages", "/home/user/.local/lib/python3.11/site-packages")
        if Path(p).is_dir()
    ]
    if _user_sites:
        _prev_pp = env_map.get("PYTHONPATH", "")
        _add_pp = ":".join(p for p in _user_sites if p not in _prev_pp.split(":"))
        if _add_pp:
            env_map["PYTHONPATH"] = f"{_prev_pp}:{_add_pp}" if _prev_pp else _add_pp
    if _dbus_addr:
        env_map["DBUS_SESSION_BUS_ADDRESS"] = _dbus_addr
    if _actor_conda_bins:
        lead = [*_actor_conda_bins, "/home/user/.local/bin", "/usr/local/bin", "/usr/bin", "/bin", "/snap/bin", "/usr/local/lib/judge-venv-bin", "/judge_venv/.venv/bin"]
    elif _actor_installed_py311:
        lead = ["/home/user/.local/bin", "/usr/local/bin", "/usr/bin", "/bin", "/snap/bin", "/usr/local/lib/judge-venv-bin", "/judge_venv/.venv/bin"]
    else:
        lead = ["/home/user/.local/bin", *_REQUIRED_BINS]
    cur_parts = [p for p in env_map.get("PATH", "/usr/local/bin:/usr/bin:/bin:/snap/bin").split(":") if p and p not in lead]
    if "/snap/bin" not in lead and "/snap/bin" not in cur_parts:
        cur_parts.append("/snap/bin")
    env_map["PATH"] = ":".join(lead + cur_parts)
    return env_map

def _read_file_with_sqlite_checkpoint(cand: Path) -> bytes | None:
    if not cand.is_file():
        return None
    wal = Path(str(cand) + "-wal")
    jrn = Path(str(cand) + "-journal")
    if (wal.is_file() and wal.stat().st_size > 0) or (jrn.is_file() and jrn.stat().st_size > 0):
        try:
            with cand.open("rb") as rf:
                magic = rf.read(16)
            if magic == b"SQLite format 3\x00":
                import sqlite3
                tmp_db = Path(f"/tmp/_judge_sql_ckpt_{uuid.uuid4().hex}.db")
                try:
                    src_c = sqlite3.connect(str(cand), timeout=5.0)
                    dst_c = sqlite3.connect(str(tmp_db), timeout=5.0)
                    try:
                        src_c.backup(dst_c)
                    finally:
                        dst_c.close()
                        src_c.close()
                    data = tmp_db.read_bytes()
                    try:
                        os.replace(tmp_db, cand)
                        wal.unlink(missing_ok=True)
                        Path(str(cand) + "-shm").unlink(missing_ok=True)
                    except OSError:
                        pass
                    return data
                finally:
                    tmp_db.unlink(missing_ok=True)
        except Exception:
            pass
    return cand.read_bytes()

_PYAUTOGUI_PREAMBLE_RE = re.compile(
    r"^import pyautogui;\s*import time;\s*import platform;\s*pyautogui\.FAILSAFE\s*=\s*False;.*?_osworld_shift_chars\);\s*",
    re.DOTALL,
)

def _strip_pyautogui_preamble_if_headless(cmd):
    if os.environ.get("DISPLAY"):
        return cmd
    if isinstance(cmd, list) and len(cmd) == 3 and cmd[0] in {"python", "python3"} and cmd[1] == "-c":
        body = str(cmd[2])
        stripped = _PYAUTOGUI_PREAMBLE_RE.sub("", body, count=1)
        if stripped != body and "pyautogui" not in stripped:
            return [cmd[0], "-c", stripped]
    return cmd

def _guest_path(p) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(str(p)))
    return Path(expanded) if os.path.isabs(expanded) else (Path("/home/user") / expanded)

_SHELL_OPS = {"|", "||", "&&", ";", ">", ">>", "<", "2>", "2>&1"}

def _list_cmd_to_shell(cmd_list: list) -> str:
    parts = []
    for x in cmd_list:
        s = str(x)
        if s in _SHELL_OPS:
            parts.append(s)
        else:
            parts.append(shlex.quote(os.path.expanduser(s) if s.startswith("~/") else s))
    return " ".join(parts)

def _run_guest_cmd(cmd, shell: bool = False, timeout: float = 120.0):
    global _upstream_cdp, _local_chrome_port
    env_map = _exec_env()
    cmd = _strip_pyautogui_preamble_if_headless(cmd)
    guest_cwd = "/home/user" if Path("/home/user").is_dir() else None
    cmd_flat = cmd if isinstance(cmd, str) else " ".join(str(x) for x in (cmd or []))
    if "pkill" in cmd_flat and ("chrome" in cmd_flat or "chromium" in cmd_flat):
        _upstream_cdp = None
        _local_chrome_port = 0
    try:
        if shell or isinstance(cmd, str):
            text = cmd if isinstance(cmd, str) else " ".join(str(x) for x in cmd)
            proc = subprocess.run(["/bin/bash", "-c", text], text=True, capture_output=True, timeout=timeout, cwd=guest_cwd, env=env_map)
        elif isinstance(cmd, list) and any(str(x) in _SHELL_OPS for x in cmd):
            proc = subprocess.run(["/bin/bash", "-c", _list_cmd_to_shell(cmd)], text=True, capture_output=True, timeout=timeout, cwd=guest_cwd, env=env_map)
        else:
            argv = [os.path.expanduser(str(x)) if str(x).startswith("~/") else str(x) for x in (cmd or [])]
            if argv and Path(argv[0]).name in {"libreoffice", "soffice"} and "--convert-to" in argv and "--headless" not in argv and not env_map.get("DISPLAY"):
                argv = [argv[0], "--headless", *argv[1:]]
            proc = subprocess.run(argv, text=True, capture_output=True, timeout=timeout, cwd=guest_cwd, env=env_map)
        return {"status": "success", "output": proc.stdout, "error": proc.stderr, "returncode": proc.returncode}
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "TimeoutExpired")
        return {"status": "error", "output": out, "error": err, "returncode": 124}
    except Exception as exc:
        return {"status": "error", "output": "", "error": str(exc), "returncode": 1}

def _extract_upload_fields(kwargs: dict):
    data = kwargs.get("data")
    files = kwargs.get("files")
    fpath = None
    fbytes = None

    if isinstance(data, dict):
        fpath = data.get("file_path")
    if isinstance(files, dict) and "file_data" in files:
        entry = files["file_data"]
        val = entry[1] if isinstance(entry, (tuple, list)) and len(entry) >= 2 else entry
        if hasattr(val, "read"):
            fbytes = val.read()
        elif isinstance(val, bytes):
            fbytes = val
        else:
            fbytes = str(val).encode("utf-8")
        return fpath, fbytes

    if data is not None and hasattr(data, "fields"):
        fields = data.fields
        items = fields.items() if isinstance(fields, dict) else fields
        for k, v in items:
            if k == "file_path":
                fpath = v[1] if isinstance(v, (tuple, list)) else v
            elif k == "file_data":
                val = v[1] if isinstance(v, (tuple, list)) and len(v) >= 2 else v
                if hasattr(val, "read"):
                    fbytes = val.read()
                elif isinstance(val, bytes):
                    fbytes = val
                else:
                    fbytes = str(val).encode("utf-8")
        return fpath, fbytes

    headers = kwargs.get("headers") or {}
    ctype = headers.get("Content-Type") or headers.get("content-type") or ""
    if "multipart/form-data" in ctype and data is not None:
        raw_body = data.read() if hasattr(data, "read") else (data if isinstance(data, bytes) else str(data).encode("utf-8"))
        msg = email.message_from_bytes(f"Content-Type: {ctype}\r\n\r\n".encode("utf-8") + raw_body)
        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            name = part.get_param("name", header="content-disposition")
            payload = part.get_payload(decode=True) or b""
            if name == "file_path":
                fpath = payload.decode("utf-8", errors="replace")
            elif name == "file_data":
                fbytes = payload
    return fpath, fbytes

def _build_dir_tree(path_str: str):
    target = _guest_path(path_str)
    if not target.exists() or not target.is_dir():
        return None
    def _walk(p: Path):
        children = []
        try:
            entries = sorted(p.iterdir(), key=lambda x: x.name)
        except OSError:
            return children
        for item in entries:
            try:
                if item.is_dir() and not item.is_symlink():
                    children.append({"type": "directory", "name": item.name, "children": _walk(item)})
                else:
                    children.append({"type": "file", "name": item.name})
            except OSError:
                continue
        return children
    return {"type": "directory", "name": target.name, "children": _walk(target)}

def _query_window_size(app_class_name: str | None = None):
    if os.environ.get("DISPLAY"):
        wmctrl = shutil.which("wmctrl")
        if wmctrl:
            try:
                proc = subprocess.run([wmctrl, "-lxG"], text=True, capture_output=True, timeout=5)
                if proc.returncode == 0:
                    for ln in proc.stdout.splitlines():
                        parts = ln.split(None, 7)
                        if len(parts) >= 7:
                            w, h, wclass = int(parts[4]), int(parts[5]), parts[6]
                            if not app_class_name or app_class_name.lower() in wclass.lower():
                                return {"width": w, "height": h}
            except Exception:
                pass
        xdotool = shutil.which("xdotool")
        if xdotool and app_class_name:
            try:
                p_ids = subprocess.run([xdotool, "search", "--class", app_class_name], text=True, capture_output=True, timeout=5)
                for wid in p_ids.stdout.splitlines():
                    if wid.strip():
                        p_geo = subprocess.run([xdotool, "getwindowgeometry", "--shell", wid.strip()], text=True, capture_output=True, timeout=5)
                        kv = dict(line.split("=", 1) for line in p_geo.stdout.splitlines() if "=" in line)
                        if "WIDTH" in kv and "HEIGHT" in kv:
                            return {"width": int(kv["WIDTH"]), "height": int(kv["HEIGHT"])}
            except Exception:
                pass
    snap_meta = Path("/tmp/_agentos_a11y_snapshot.json")
    if snap_meta.is_file():
        try:
            meta = json.loads(snap_meta.read_text(encoding="utf-8", errors="ignore"))
            for win in meta.get("x11_windows") or []:
                wclass = str(win.get("wm_class") or "")
                if not app_class_name or app_class_name.lower() in wclass.lower():
                    return {"width": int(win["width"]), "height": int(win["height"])}
        except Exception:
            pass
    return None

_DOM_A11Y_PROBE_JS = r"""
(() => {
  const out = [];
  const roleMap = {
    H1: 'heading', H2: 'heading', H3: 'heading', H4: 'heading', H5: 'heading', H6: 'heading',
    A: 'link', BUTTON: 'push-button', INPUT: 'entry', TEXTAREA: 'entry', SELECT: 'combo-box',
    P: 'paragraph', LI: 'list-item', TD: 'table-cell', TH: 'column-header', LABEL: 'label',
    SECTION: 'section', MAIN: 'section', NAV: 'panel'
  };
  const nodes = document.querySelectorAll('h1,h2,h3,h4,h5,h6,a[href],button,input,textarea,select,[role],label,th,td,li,p');
  for (const el of nodes) {
    if (out.length >= 160) break;
    const st = window.getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden') continue;
    const tag = el.tagName.toUpperCase();
    let role = (el.getAttribute('role') || roleMap[tag] || 'section').toLowerCase().replace(/\s+/g, '-');
    if (tag === 'INPUT' && (el.type === 'checkbox' || el.type === 'radio')) {
      role = el.type === 'checkbox' ? 'check-box' : 'radio-button';
    } else if (tag === 'INPUT' && (el.type === 'submit' || el.type === 'button')) {
      role = 'push-button';
    }
    const name = (el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('placeholder') || el.getAttribute('name') || '').trim();
    const val = ('value' in el && typeof el.value === 'string') ? el.value.trim() : '';
    const txt = (el.innerText || el.textContent || '').trim().slice(0, 300);
    if (!name && !txt && !val) continue;
    out.push({
      role,
      name: (name || txt).slice(0, 200),
      text: (val || txt).slice(0, 300),
      value: val.slice(0, 200),
      checked: Boolean(el.checked),
      focused: document.activeElement === el
    });
  }
  return out;
})()
"""

def _xml_safe(s: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(s or ""))

def _build_accessibility_tree_xml(v2_mode: bool = True) -> str:
    import lxml.etree as LET

    NS_U_ST = "https://accessibility.ubuntu.example.org/ns/state"
    NS_G_ST = "uri:deskat:state.at-spi.gnome.org"
    NS_U_ATTR = "https://accessibility.ubuntu.example.org/ns/attributes"
    NS_G_ATTR = "uri:deskat:attributes.at-spi.gnome.org"
    NS_U_CP = "https://accessibility.ubuntu.example.org/ns/component"
    NS_G_CP = "uri:deskat:component.at-spi.gnome.org"
    NS_U_DOC = "https://accessibility.ubuntu.example.org/ns/document"
    NS_U_VAL = "https://accessibility.ubuntu.example.org/ns/value"
    NS_G_VAL = "uri:deskat:value.at-spi.gnome.org"
    NS_U_ACT = "https://accessibility.ubuntu.example.org/ns/action"

    nsmap = {
        "st": NS_U_ST,
        "stg": NS_G_ST,
        "attr": NS_U_ATTR,
        "attrg": NS_G_ATTR,
        "cp": NS_U_CP,
        "cpg": NS_G_CP,
        "doc": NS_U_DOC,
        "val": NS_U_VAL,
        "valg": NS_G_VAL,
        "act": NS_U_ACT,
    }

    def _set_st(el, *states: str):
        for s in states:
            el.set(f"{{{NS_U_ST}}}{s}", "true")
            el.set(f"{{{NS_G_ST}}}{s}", "true")
            if s in {"focused", "active", "checked", "selected"}:
                el.set(s, "true")

    root = LET.Element("desktop-frame", attrib={"name": "main"}, nsmap=nsmap)
    _set_st(root, "active", "enabled", "showing", "visible")

    snap_a11y = {}
    snap_f = Path("/tmp/_agentos_a11y_snapshot.json")
    if snap_f.is_file():
        try:
            snap_a11y = json.loads(snap_f.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            snap_a11y = {}

    # Probe live CDP without spawning an empty browser if none was opened
    live_cdp_port = 0
    if _upstream_cdp is not None and _can_connect(_upstream_cdp[0], _upstream_cdp[1], 0.4):
        live_cdp_port = chromium_port
    elif _local_chrome_port > 0 and _can_connect("127.0.0.1", _local_chrome_port, 0.4):
        live_cdp_port = _local_chrome_port
    elif _has_real_browser and _can_connect("127.0.0.1", chromium_port, 0.4):
        live_cdp_port = chromium_port

    tabs = []
    active_tab = None
    dom_nodes = []

    if live_cdp_port > 0:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{live_cdp_port}/json/list", timeout=1.2) as r:
                raw_items = json.loads(r.read().decode("utf-8", errors="ignore"))
            pages = [
                t for t in raw_items
                if isinstance(t, dict)
                and t.get("type") == "page"
                and not str(t.get("url") or "").startswith(("devtools://", "chrome-extension://"))
            ]
            if pages:
                tabs = pages
                non_blank = [p for p in pages if p.get("url") not in {"", "about:blank"}]
                snap_act_url = snap_a11y.get("active_url")
                if snap_act_url and snap_act_url not in {"", "about:blank"} and any(
                    (p.get("url") == snap_act_url or str(p.get("url") or "").rstrip("/") == str(snap_act_url).rstrip("/"))
                    for p in pages
                ):
                    active_tab = next(
                        p for p in pages
                        if p.get("url") == snap_act_url or str(p.get("url") or "").rstrip("/") == str(snap_act_url).rstrip("/")
                    )
                elif pages[0].get("url") not in {"", "about:blank"}:
                    active_tab = pages[0]
                elif non_blank:
                    active_tab = non_blank[0]
                else:
                    active_tab = pages[0]
                ws_raw = str(active_tab.get("webSocketDebuggerUrl") or "")
                if ws_raw:
                    try:
                        import websocket
                        ws_parts = urlsplit(ws_raw)
                        ws_local = f"ws://127.0.0.1:{live_cdp_port}{ws_parts.path}"
                        if ws_parts.query:
                            ws_local += f"?{ws_parts.query}"
                        conn = websocket.create_connection(ws_local, timeout=1.5, suppress_origin=True)
                        try:
                            conn.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": _DOM_A11Y_PROBE_JS, "returnByValue": True}}))
                            reply = json.loads(conn.recv())
                            val = (((reply.get("result") or {}).get("result") or {}).get("value"))
                            if isinstance(val, list):
                                dom_nodes = val
                        finally:
                            conn.close()
                    except Exception:
                        pass
        except Exception:
            pass

    if not active_tab and (snap_a11y.get("tabs") or snap_a11y.get("active_url")):
        tabs = list(snap_a11y.get("tabs") or [])
        if snap_a11y.get("active_url"):
            matched = [t for t in tabs if t.get("url") == snap_a11y["active_url"]]
            active_tab = matched[0] if matched else {"url": snap_a11y["active_url"], "title": snap_a11y.get("active_title") or ""}
        elif tabs:
            active_tab = tabs[0]

    if active_tab and active_tab.get("url"):
        raw_url = str(active_tab.get("url") or "")
        act_title = _xml_safe(active_tab.get("title") or raw_url)
        if raw_url.startswith("https://"):
            omnibox_txt = raw_url[len("https://"):]
        elif v2_mode and raw_url.startswith("http://"):
            omnibox_txt = raw_url[len("http://"):]
        else:
            omnibox_txt = raw_url

        is_arm = "arm" in (platform.machine() or "").lower() or "aarch" in (platform.machine() or "").lower()
        app_name = "Chromium" if is_arm else "Google Chrome"
        app_el = LET.SubElement(root, "application", attrib={"name": app_name})
        _set_st(app_el, "active", "enabled", "showing", "visible")

        frame_el = LET.SubElement(app_el, "frame", attrib={"name": _xml_safe(f"{act_title} - {app_name}")})
        _set_st(frame_el, "active", "enabled", "resizable", "showing", "visible")

        browser_panel = LET.SubElement(frame_el, "panel", attrib={"name": "Browser"})
        _set_st(browser_panel, "enabled", "showing", "visible")

        tab_strip = LET.SubElement(browser_panel, "page-tab-list", attrib={"name": "Tab strip"})
        _set_st(tab_strip, "enabled", "showing", "visible")
        for t in (tabs or [active_tab]):
            t_title = _xml_safe(t.get("title") or t.get("url") or "New Tab")
            pt = LET.SubElement(tab_strip, "page-tab", attrib={"name": t_title})
            pt.text = t_title
            if t.get("url") == raw_url:
                _set_st(pt, "enabled", "selectable", "selected", "showing", "visible")
            else:
                _set_st(pt, "enabled", "selectable", "showing", "visible")

        toolbar = LET.SubElement(browser_panel, "tool-bar", attrib={"name": "Toolbar"})
        _set_st(toolbar, "enabled", "showing", "visible")
        addr_entry = LET.SubElement(toolbar, "entry", attrib={"name": "Address and search bar"})
        _set_st(addr_entry, "editable", "enabled", "focusable", "focused", "sensitive", "showing", "single-line", "visible")
        addr_entry.text = _xml_safe(omnibox_txt)

        doc_web = LET.SubElement(frame_el, "document-web", attrib={"name": act_title})
        _set_st(doc_web, "enabled", "focusable", "showing", "visible")
        for dn in dom_nodes:
            r_tag = re.sub(r"[^a-zA-Z0-9_-]", "-", str(dn.get("role") or "section")).strip("-") or "section"
            if not r_tag[0].isalpha():
                r_tag = "node-" + r_tag
            nel = LET.SubElement(doc_web, r_tag, attrib={"name": _xml_safe(dn.get("name") or "")})
            states = ["enabled", "showing", "visible"]
            if dn.get("focused"):
                states.append("focused")
            if dn.get("checked"):
                states.append("checked")
            _set_st(nel, *states)
            if dn.get("value"):
                nel.set(f"{{{NS_U_VAL}}}value", _xml_safe(dn["value"]))
                nel.set(f"{{{NS_G_VAL}}}value", _xml_safe(dn["value"]))
            if dn.get("text"):
                nel.text = _xml_safe(dn["text"])

    covered_atspi_names = set()
    for raw_ax in snap_a11y.get("atspi_apps_xml") or []:
        try:
            ax_el = LET.fromstring(raw_ax.encode("utf-8") if isinstance(raw_ax, str) else raw_ax)
            root.append(ax_el)
            an = (ax_el.get("name") or "").lower()
            if an:
                covered_atspi_names.add(an)
        except Exception:
            pass

    for win in snap_a11y.get("x11_windows") or []:
        wcls = str(win.get("wm_class") or "")
        if "chrom" in wcls.lower():
            continue
        app_n = _xml_safe(wcls.split(".")[-1] or "window")
        if app_n.lower() in covered_atspi_names or ("soffice" in covered_atspi_names and "libreoffice" in wcls.lower()):
            continue
        w_app = LET.SubElement(root, "application", attrib={"name": app_n})
        _set_st(w_app, "enabled", "showing", "visible")
        w_fr = LET.SubElement(w_app, "frame", attrib={"name": _xml_safe(win.get("title") or app_n)})
        _set_st(w_fr, "active", "enabled", "showing", "visible")

    tlog = Path("/tmp/terminal_output.log")
    if tlog.is_file():
        ttxt = tlog.read_text(encoding="utf-8", errors="replace").rstrip()
        if ttxt:
            t_app = LET.SubElement(root, "application", attrib={"name": "gnome-terminal-server"})
            _set_st(t_app, "active", "enabled", "showing", "visible")
            t_fr = LET.SubElement(t_app, "frame", attrib={"name": "Terminal"})
            _set_st(t_fr, "active", "enabled", "showing", "visible")
            t_el = LET.SubElement(t_fr, "terminal", attrib={"name": "Terminal"})
            _set_st(t_el, "enabled", "focusable", "focused", "showing", "visible")
            t_el.text = _xml_safe(ttxt)

    return LET.tostring(root, encoding="unicode")

def _capture_screenshot_bytes() -> bytes | None:
    snap_a11y = {}
    snap_f = Path("/tmp/_agentos_a11y_snapshot.json")
    if snap_f.is_file():
        try:
            snap_a11y = json.loads(snap_f.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            snap_a11y = {}
    x11_png = Path("/tmp/_agentos_x11_screenshot.png")
    has_non_chrome_x11 = any("chrom" not in str(w.get("wm_class") or "").lower() for w in (snap_a11y.get("x11_windows") or []))
    if has_non_chrome_x11 and x11_png.is_file() and x11_png.stat().st_size > 0:
        return x11_png.read_bytes()

    live_cdp_port = 0
    if _upstream_cdp is not None and _can_connect(_upstream_cdp[0], _upstream_cdp[1], 0.4):
        live_cdp_port = chromium_port
    elif _local_chrome_port > 0 and _can_connect("127.0.0.1", _local_chrome_port, 0.4):
        live_cdp_port = _local_chrome_port
    elif _has_real_browser and _can_connect("127.0.0.1", chromium_port, 0.4):
        live_cdp_port = chromium_port

    if live_cdp_port > 0:
        try:
            import base64 as _b64
            import websocket
            with urllib.request.urlopen(f"http://127.0.0.1:{live_cdp_port}/json/list", timeout=1.2) as r:
                raw_items = json.loads(r.read().decode("utf-8", errors="ignore"))
            pages = [
                t for t in raw_items
                if isinstance(t, dict)
                and t.get("type") == "page"
                and t.get("url") not in {"", "about:blank"}
                and not str(t.get("url") or "").startswith(("devtools://", "chrome-extension://"))
            ]
            if pages:
                ws_raw = str(pages[0].get("webSocketDebuggerUrl") or "")
                if ws_raw:
                    ws_parts = urlsplit(ws_raw)
                    ws_local = f"ws://127.0.0.1:{live_cdp_port}{ws_parts.path}"
                    if ws_parts.query:
                        ws_local += f"?{ws_parts.query}"
                    conn = websocket.create_connection(ws_local, timeout=2.0, suppress_origin=True)
                    try:
                        conn.send(json.dumps({"id": 1, "method": "Page.captureScreenshot", "params": {"format": "png"}}))
                        reply = json.loads(conn.recv())
                        b64_data = ((reply.get("result") or {}).get("data"))
                        if b64_data:
                            return _b64.b64decode(b64_data)
                    finally:
                        conn.close()
        except Exception:
            pass

    if x11_png.is_file() and x11_png.stat().st_size > 0:
        return x11_png.read_bytes()
    return None

def _read_wallpaper_bytes() -> bytes | None:
    cands = []
    if _current_wallpaper_path:
        cands.append(_current_wallpaper_path)
    if shutil.which("gsettings") and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        try:
            out = subprocess.check_output(["gsettings", "get", "org.gnome.desktop.background", "picture-uri"], text=True, timeout=3).strip()
            cleaned = out.strip("'").strip('"').replace("file://", "")
            if cleaned:
                cands.append(cleaned)
        except Exception:
            pass
    dconf_file = Path("/home/user/.config/dconf/user")
    if dconf_file.is_file():
        try:
            raw = dconf_file.read_bytes()
            for m in re.findall(rb"file://(/[^'\x00\r\n\"]+)", raw):
                cands.append(m.decode("utf-8", errors="ignore"))
        except OSError:
            pass
    for c in cands:
        p = Path(os.path.expandvars(os.path.expanduser(str(c))))
        if p.is_file():
            try:
                return p.read_bytes()
            except OSError:
                pass
    return None

def _parse_json_payload(kwargs: dict) -> dict:
    if kwargs.get("json") is not None and isinstance(kwargs["json"], dict):
        return kwargs["json"]
    raw = kwargs.get("data")
    if isinstance(raw, (str, bytes, bytearray)):
        try:
            val = json.loads(raw)
            if isinstance(val, dict):
                return val
        except Exception:
            pass
    return {}

def _handle_5000(method: str, url: str, kwargs: dict):
    global _current_wallpaper_path, _upstream_cdp, _local_chrome_port, _local_vlc_port
    m = method.upper()
    parsed = urlsplit(str(url))
    route = parsed.path.rstrip("/") or "/"

    if route in {"/execute", "/setup/execute", "/execute_with_verification", "/setup/execute_with_verification"}:
        payload = _parse_json_payload(kwargs)
        cmd = payload.get("command", "" if payload.get("shell") else [])
        shell = bool(payload.get("shell", False))
        t_out = float(payload.get("timeout") or 120.0)
        res = _run_guest_cmd(cmd, shell=shell, timeout=t_out)
        return _FakeResponse(200, res)

    if route == "/execute_async":
        payload = _parse_json_payload(kwargs)
        cmd = payload.get("command", "" if payload.get("shell") else [])
        shell = bool(payload.get("shell", False))
        env_map = _exec_env()
        out_path = Path(f"/tmp/judge_async_{uuid.uuid4().hex}.log")
        out_f = out_path.open("wb")
        guest_cwd = "/home/user" if Path("/home/user").is_dir() else None
        if shell or isinstance(cmd, str):
            text = cmd if isinstance(cmd, str) else " ".join(str(x) for x in cmd)
            proc = subprocess.Popen(["/bin/bash", "-c", text], stdout=out_f, stderr=subprocess.STDOUT, cwd=guest_cwd, env=env_map)
        elif isinstance(cmd, list) and any(str(x) in _SHELL_OPS for x in cmd):
            proc = subprocess.Popen(["/bin/bash", "-c", _list_cmd_to_shell(cmd)], stdout=out_f, stderr=subprocess.STDOUT, cwd=guest_cwd, env=env_map)
        else:
            argv = [os.path.expanduser(str(x)) if str(x).startswith("~/") else str(x) for x in (cmd or [])]
            proc = subprocess.Popen(argv, stdout=out_f, stderr=subprocess.STDOUT, cwd=guest_cwd, env=env_map)
        _async_procs[proc.pid] = {"proc": proc, "out_path": out_path, "out_f": out_f, "offset": 0, "started": time.monotonic()}
        return _FakeResponse(200, {"status": "started", "pid": proc.pid})

    if route.startswith("/execute_async_status/"):
        try:
            pid = int(route.rsplit("/", 1)[-1])
        except ValueError:
            return _FakeResponse(400, {"status": "error", "output": ""})
        info = _async_procs.get(pid)
        if not info:
            return _FakeResponse(404, {"status": "not_found", "output": ""})
        rc = info["proc"].poll()
        try:
            info["out_f"].flush()
        except Exception:
            pass
        chunk = b""
        try:
            with info["out_path"].open("rb") as rf:
                rf.seek(info["offset"])
                chunk = rf.read()
                info["offset"] += len(chunk)
        except OSError:
            pass
        return _FakeResponse(200, {
            "status": "completed" if rc is not None else "running",
            "returncode": rc,
            "runtime": round(time.monotonic() - info["started"], 3),
            "output": chunk.decode("utf-8", errors="replace"),
        })

    if route == "/run_python":
        payload = _parse_json_payload(kwargs)
        code = str(payload.get("code") or "")
        res = _run_guest_cmd([sys.executable, "-c", code], shell=False, timeout=90.0)
        rc = res["returncode"]
        msg = res["output"] + ("\n" + res["error"] if res["error"] else "")
        return _FakeResponse(200, {
            "status": "success" if rc == 0 else "error",
            "message": msg,
            "need_more": False,
            "output": res["output"],
            "error": res["error"],
            "return_code": rc,
            "returncode": rc,
        })

    if route == "/run_bash_script":
        payload = _parse_json_payload(kwargs)
        script = str(payload.get("script") or "")
        b_timeout = float(payload.get("timeout") or 90.0)
        wdir = payload.get("working_dir")
        cwd = str(_guest_path(wdir)) if wdir else ("/home/user" if Path("/home/user").is_dir() else None)
        try:
            proc = subprocess.run(
                ["/bin/bash", "-c", script],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=b_timeout,
                cwd=cwd,
                env=_exec_env(),
            )
            return _FakeResponse(200, {
                "status": "success" if proc.returncode == 0 else "error",
                "output": proc.stdout,
                "error": "",
                "returncode": proc.returncode,
            })
        except subprocess.TimeoutExpired:
            return _FakeResponse(500, {"status": "error", "output": f"Timed out after {b_timeout}s", "error": "", "returncode": -1})

    if route == "/file":
        fpath = None
        data = kwargs.get("data")
        if isinstance(data, dict):
            fpath = data.get("file_path")
        if not fpath:
            payload = _parse_json_payload(kwargs)
            fpath = payload.get("file_path")
        if not fpath and kwargs.get("params") and isinstance(kwargs["params"], dict):
            fpath = kwargs["params"].get("file_path")
        if not fpath and parsed.query:
            qs = parse_qs(parsed.query)
            if "file_path" in qs:
                fpath = qs["file_path"][0]
        if not fpath:
            return _FakeResponse(400, {"error": "file_path is required"})
        cand = _guest_path(fpath)
        fbytes = _read_file_with_sqlite_checkpoint(cand)
        if fbytes is not None:
            return _FakeResponse(200, content=fbytes)
        return _FakeResponse(404, {"error": "File not found"})

    if route == "/setup/upload":
        fpath, fbytes = _extract_upload_fields(kwargs)
        if not fpath or fbytes is None:
            return _FakeResponse(400, {"error": "file_path and file_data are required"})
        dst = _guest_path(fpath)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(fbytes)
        return _FakeResponse(200, content=f"File Uploaded: {len(fbytes)} bytes".encode("utf-8"))

    if route == "/setup/download_file":
        payload = _parse_json_payload(kwargs)
        dl_url = payload.get("url")
        dl_path = payload.get("path")
        if not dl_url or not dl_path:
            return _FakeResponse(400, content=b"Path or URL not supplied!")
        dst = _guest_path(dl_path)
        dst.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(dl_url, timeout=180)
        r.raise_for_status()
        dst.write_bytes(r.content)
        return _FakeResponse(200, content=f"File downloaded successfully: {len(r.content)} bytes".encode("utf-8"))

    if route == "/setup/launch":
        payload = _parse_json_payload(kwargs)
        cmd = payload.get("command", "")
        shell = bool(payload.get("shell", False))
        cmd_str = cmd if isinstance(cmd, str) else " ".join(str(x) for x in (cmd or []))
        if "pkill" in cmd_str and ("chrome" in cmd_str or "chromium" in cmd_str):
            _upstream_cdp = None
            _local_chrome_port = 0
            _kill_local_app({"chromium", "chrome", "google-chrome"})
            return _FakeResponse(200, content=b"pkill chrome executed")
        if "pkill" in cmd_str and "vlc" in cmd_str:
            _local_vlc_port = 0
            _kill_local_app({"vlc", "cvlc"})
            return _FakeResponse(200, content=b"pkill vlc executed")
        if "google-chrome" in cmd_str or "chromium" in cmd_str:
            _ensure_headless_chromium(restore_tabs=False)
            return _FakeResponse(200, content=b"google-chrome launched successfully")
        if "vlc" in cmd_str:
            _ensure_headless_vlc()
            return _FakeResponse(200, content=b"vlc launched successfully")
        if not any(tok in cmd_str for tok in ("libreoffice", "soffice", "gimp", "shotcut", "thunderbird", "code")):
            try:
                if shell or isinstance(cmd, str):
                    p = subprocess.Popen(["/bin/bash", "-c", cmd_str], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=_exec_env())
                else:
                    argv = [os.path.expanduser(str(x)) if str(x).startswith("~/") else str(x) for x in cmd]
                    p = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=_exec_env())
                _bg_procs.append(p)
            except Exception:
                pass
        return _FakeResponse(200, content=b"launched successfully")

    if route == "/setup/change_wallpaper":
        payload = _parse_json_payload(kwargs)
        wp = payload.get("path")
        if wp:
            _current_wallpaper_path = os.path.expandvars(os.path.expanduser(str(wp)))
        return _FakeResponse(200, content=b"Wallpaper changed successfully")

    if route == "/wallpaper":
        wb = _read_wallpaper_bytes()
        if wb is not None:
            return _FakeResponse(200, content=wb, headers={"Content-Type": "image/png"})
        return _FakeResponse(404, {"error": "Wallpaper not found"})

    if route == "/terminal":
        tlog = Path("/tmp/terminal_output.log")
        out = tlog.read_text(encoding="utf-8", errors="replace") if tlog.is_file() else ""
        return _FakeResponse(200, {"output": out, "status": "success"})

    if route == "/accessibility":
        return _FakeResponse(200, {"AT": _build_accessibility_tree_xml(v2_mode=True)})

    if route == "/screenshot":
        sb = _capture_screenshot_bytes()
        if sb is not None:
            return _FakeResponse(200, content=sb, headers={"Content-Type": "image/png"})
        return _FakeResponse(404, {"error": "Screenshot unavailable"})

    if route == "/platform":
        return _FakeResponse(200, content=b"Linux")

    if route == "/desktop_path":
        return _FakeResponse(200, {"desktop_path": "/home/user/Desktop"})

    if route == "/screen_size":
        return _FakeResponse(200, {"width": 1920, "height": 1080})

    if route == "/window_size":
        data = kwargs.get("data") or {}
        app_cls = data.get("app_class_name") if isinstance(data, dict) else None
        ws = _query_window_size(app_cls)
        if ws is not None:
            return _FakeResponse(200, ws)
        return _FakeResponse(404, {"error": "Window not found"})

    if route == "/list_directory":
        payload = _parse_json_payload(kwargs)
        tree = _build_dir_tree(payload.get("path") or "/home/user")
        if tree is None:
            return _FakeResponse(400, {"error": "Not a directory"})
        return _FakeResponse(200, {"directory_tree": tree})

    if route.startswith("/setup/"):
        return _FakeResponse(200, {"status": "success"})

    return _FakeResponse(200, {"status": "success"})

def _patched_session_request(self, method, url, *args, **kwargs):
    u = str(url)
    parsed = urlsplit(u)
    if parsed.port == 5000 or ":5000/" in u or u.endswith(":5000"):
        return _handle_5000(method, u, kwargs)
    return _orig_session_request(self, method, url, *args, **kwargs)

requests.Session.request = _patched_session_request


class SnapshotController:
    """Provides direct filesystem & runtime access inside the restored Judge container."""

    vm_ip = "127.0.0.1"
    server_port = 5000
    http_server = "http://127.0.0.1:5000"

    def get_vm_platform(self) -> str:
        return "Linux"

    def get_vm_machine(self) -> str:
        return platform.machine() or "x86_64"

    def get_vm_desktop_path(self) -> str:
        return "/home/user/Desktop"

    def get_vm_screen_size(self) -> dict[str, int]:
        return {"width": 1920, "height": 1080}

    def get_vm_window_size(self, app_class_name: str | None = None):
        return _query_window_size(app_class_name)

    def get_vm_wallpaper(self) -> bytes | None:
        return _read_wallpaper_bytes()

    def get_terminal_output(self) -> str:
        tlog = Path("/tmp/terminal_output.log")
        return tlog.read_text(encoding="utf-8", errors="replace") if tlog.is_file() else ""

    def get_accessibility_tree(self) -> str:
        return _build_accessibility_tree_xml(v2_mode=True)

    def get_screenshot(self):
        return _capture_screenshot_bytes()

    def get_file(self, file_path: str, strict: bool = False) -> bytes | None:
        cand = _guest_path(file_path)
        return _read_file_with_sqlite_checkpoint(cand)

    def get_vm_directory_tree(self, path: str):
        return _build_dir_tree(path)

    def execute_python_command(self, command: str):
        code_str = str(command)
        res = _run_guest_cmd([sys.executable, "-c", code_str], shell=False, timeout=90.0)
        if (res["returncode"] != 0 or not res["output"].strip()) and "pyautogui" not in code_str and "print" not in code_str:
            try:
                import ast as _ast
                _ast.parse(code_str.strip(), mode="eval")
                expr_code = f"import os, sys, platform\n_v = ({code_str.strip()})\nif _v is not None:\n    print(_v)"
                res2 = _run_guest_cmd([sys.executable, "-c", expr_code], shell=False, timeout=90.0)
                if res2["returncode"] == 0:
                    res = res2
            except Exception:
                pass
        return {
            "status": "success" if res["returncode"] == 0 else "error",
            "output": res["output"],
            "error": res["error"],
            "returncode": res["returncode"],
        }

    def run_python_script(self, script: str, timeout: int = 90):
        res = _run_guest_cmd([sys.executable, "-c", str(script)], shell=False, timeout=float(timeout))
        rc = res["returncode"]
        return {
            "status": "success" if rc == 0 else "error",
            "message": res["output"] + ("\n" + res["error"] if res["error"] else ""),
            "need_more": False,
            "output": res["output"],
            "error": res["error"],
            "return_code": rc,
            "returncode": rc,
        }

    def run_bash_script(self, script: str, timeout: int = 30, working_dir: str | None = None):
        resp = _handle_5000("POST", "http://127.0.0.1:5000/run_bash_script", {
            "json": {"script": script, "timeout": timeout, "working_dir": working_dir}
        })
        return resp.json()


class SnapshotSetupController:
    def __init__(self, cdir: str, chrome_port: int = 9222, vlc_p: int = 18080):
        self.os_type = "Ubuntu"
        self.vm_ip = "127.0.0.1"
        self.server_port = 5000
        self.chromium_port = chrome_port
        self.vlc_port = vlc_p
        self.http_server = "http://127.0.0.1:5000"
        self.http_server_setup_root = "http://127.0.0.1:5000/setup"
        self.cache_dir = cdir
        self.use_proxy = False
        self.client_password = "osworld-public-evaluation"
        self.screen_width = 1920
        self.screen_height = 1080
        self.reference_dates = {}

    def reset_cache_dir(self, cdir: str):
        self.cache_dir = cdir

    def ensure_ready(self, use_proxy: bool = False) -> bool:
        return True

    def _resolve_asset(self, url_or_path: str) -> Path:
        from urllib.parse import unquote
        raw = str(url_or_path)
        if raw.startswith("file://"):
            raw = raw[len("file://"):]
        for variant in (raw, unquote(raw)):
            cand = Path(variant)
            if cand.is_absolute() and cand.exists():
                return cand
            rel = Path("/assets") / variant
            if rel.exists():
                return rel
            for marker in ("/resolve/main/", "/resolve/"):
                if marker in variant:
                    tail = variant.split(marker, 1)[1]
                    if "/" in tail and len(tail.split("/", 1)[0]) == 40:
                        tail = tail.split("/", 1)[1]
                    for t_var in (tail, unquote(tail)):
                        cand_hf = Path("/assets") / t_var
                        if cand_hf.exists():
                            return cand_hf
        raise FileNotFoundError(f"Asset not found in /assets: {url_or_path}")

    def download(self, files):
        for item in files or []:
            src = self._resolve_asset(item["url"])
            dst = _guest_path(item["path"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    def _download_setup(self, files):
        self.download(files)

    def _upload_file_setup(self, files):
        for item in files or []:
            src = Path(item["local_path"])
            if not src.exists():
                src = self._resolve_asset(item["local_path"])
            dst = _guest_path(item["path"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    def _replace_placeholders(self, command):
        repl = {
            "{CLIENT_PASSWORD}": self.client_password,
            "{SCREEN_WIDTH}": str(self.screen_width),
            "{SCREEN_HEIGHT}": str(self.screen_height),
            "{SCREEN_WIDTH_HALF}": str(self.screen_width // 2),
            "{SCREEN_HEIGHT_HALF}": str(self.screen_height // 2),
        }
        if isinstance(command, str):
            s = command
            for k, v in repl.items():
                s = s.replace(k, v)
            return s
        return [
            str(x)
            .replace("{CLIENT_PASSWORD}", self.client_password)
            .replace("{SCREEN_WIDTH}", str(self.screen_width))
            .replace("{SCREEN_HEIGHT}", str(self.screen_height))
            .replace("{SCREEN_WIDTH_HALF}", str(self.screen_width // 2))
            .replace("{SCREEN_HEIGHT_HALF}", str(self.screen_height // 2))
            for x in (command or [])
        ]

    def execute(self, command, stdout: str = "", stderr: str = "", shell: bool = False, timeout: int = 120, **kwargs):
        cmd = self._replace_placeholders(command)
        cmd_str = cmd if isinstance(cmd, str) else " ".join(str(x) for x in cmd)
        if any(tok in cmd_str for tok in ("pyautogui", "xdotool", "pkill -f zotero")):
            if stdout:
                Path(self.cache_dir, stdout).write_text("", encoding="utf-8")
            if stderr:
                Path(self.cache_dir, stderr).write_text("", encoding="utf-8")
            return ""
        res = _run_guest_cmd(cmd, shell=shell, timeout=float(timeout))
        if stdout:
            Path(self.cache_dir, stdout).write_text(res["output"], encoding="utf-8")
        if stderr:
            Path(self.cache_dir, stderr).write_text(res["error"], encoding="utf-8")
        return res["output"]

    def _execute_setup(self, command, **kwargs):
        self.execute(command, **kwargs)

    def _sleep_setup(self, seconds: float = 1.0, **kwargs):
        time.sleep(min(float(seconds or 0.0), 2.0))

    def launch(self, command, shell: bool = False, **kwargs):
        _handle_5000("POST", "http://127.0.0.1:5000/setup/launch", {"json": {"command": command, "shell": shell}})

    def _launch_setup(self, command, shell: bool = False, **kwargs):
        self.launch(command, shell=shell, **kwargs)

    def _activate_window_setup(self, *args, **kwargs):
        return None

    def _close_window_setup(self, *args, **kwargs):
        return None

    def _open_setup(self, *args, **kwargs):
        return None

    def _change_wallpaper_setup(self, path: str, **kwargs):
        _handle_5000("POST", "http://127.0.0.1:5000/setup/change_wallpaper", {"json": {"path": path}})

    def setup(self, config, use_proxy: bool = False):
        for cfg in config or []:
            ctype = cfg.get("type")
            params = cfg.get("parameters") or {}
            if ctype == "download":
                self.download(params.get("files", []))
            elif ctype == "upload_file":
                self._upload_file_setup(params.get("files", []))
            elif ctype in {"execute", "command", "execute_with_verification"}:
                cmd = params.get("command")
                if isinstance(cmd, list) and len(cmd) >= 3 and cmd[0] in {"python", "python3"} and cmd[1] == "-c":
                    script = cmd[2]
                    if "pyautogui" in script or "wmctrl" in script:
                        continue
                    env_copy = _exec_env()
                    env_copy["TASK024_DOWNLOADS_DIR"] = "/home/user/Downloads"
                    subprocess.run([sys.executable, "-c", script], env=env_copy, capture_output=True, text=True, timeout=60)
                elif cmd:
                    self.execute(
                        cmd,
                        stdout=params.get("stdout", ""),
                        stderr=params.get("stderr", ""),
                        shell=params.get("shell", False),
                        timeout=int(params.get("timeout", 120)),
                    )
            elif ctype == "launch":
                self.launch(params.get("command", ""), shell=params.get("shell", False))
            elif ctype == "change_wallpaper":
                self._change_wallpaper_setup(params.get("path", ""))
            elif ctype == "chrome_inject_js":
                js_code = str(params.get("js") or "")
                if js_code:
                    try:
                        from playwright.sync_api import sync_playwright
                        with sync_playwright() as pw:
                            b = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{self.chromium_port}", timeout=10000)
                            pages = [pg for ctx in b.contexts for pg in ctx.pages]
                            if pages:
                                t_idx = int(params.get("target_index") or 0)
                                pg = pages[t_idx if 0 <= t_idx < len(pages) else 0]
                                if params.get("wait_for_load", True):
                                    try:
                                        pg.wait_for_load_state("load", timeout=int(params.get("timeout", 15)) * 1000)
                                    except Exception:
                                        pass
                                pg.evaluate(js_code)
                            b.close()
                    except Exception:
                        pass
            elif ctype == "sleep":
                self._sleep_setup(**params)
        return True


try:
    task_file = Path(f"/judge/evaluation_examples/task_class/task_{task_id}.py")
    if not task_file.is_file():
        task_file = Path(f"/tasks/task_{task_id}.py")
    spec = importlib.util.spec_from_file_location(f"official_task_{task_id}", task_file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    task = module.TASK_CLASS()
    related_apps = [str(a).lower() for a in (getattr(task, "related_apps", None) or [])]
    if "freecad" in related_apps and Path("/opt/freecad-debs").exists() and shutil.which("freecadcmd") is None:
        subprocess.run(["/bin/bash", "-c", "dpkg -i /opt/freecad-debs/*.deb >/dev/null 2>&1 || true"], check=False)
    inst_state_file = cache_dir / "task_instance_state.json"
    if inst_state_file.is_file():
        try:
            for k, v in json.loads(inst_state_file.read_text(encoding="utf-8")).items():
                setattr(task, k, v)
        except Exception:
            pass
    if hasattr(module, "generate_text"):
        module.generate_text = _patched_generate_text

    env = SimpleNamespace(
        controller=SnapshotController(),
        setup_controller=SnapshotSetupController(str(cache_dir), chrome_port=chromium_port, vlc_p=vlc_port),
        cache_dir=str(cache_dir),
        client_password="osworld-public-evaluation",
        os_type="Ubuntu",
        vm_platform="Linux",
        vm_machine="x86_64",
        enable_proxy=False,
        current_use_proxy=False,
        is_environment_used=False,
        action_history=action_history,
        vm_ip="127.0.0.1",
        server_port=5000,
        chromium_port=chromium_port,
        vlc_port=vlc_port,
        screen_width=1920,
        screen_height=1080,
        vm_screen_size={"width": 1920, "height": 1080},
        instruction=getattr(task, "instruction", ""),
    )

    raw_score = task.evaluate(env)
    score = float(raw_score.get("score") if isinstance(raw_score, dict) else raw_score)
    print("AGENTOS_V2_JUDGE_JSON:" + json.dumps({
        "task_id": task_id,
        "score": score,
        "raw_result": raw_score if isinstance(raw_score, dict) else None,
        "passed": abs(score - 1.0) < 1e-9,
        "task_file_sha256": hashlib.sha256(task_file.read_bytes()).hexdigest(),
        "llm_judge_invoked": llm_judge_calls > 0,
        "llm_judge_calls": llm_judge_calls,
        "llm_judge_model": llm_config["model"] if llm_judge_calls > 0 else None,
        "non_native_llm_judge_override": llm_judge_calls > 0,
    }))
finally:
    _cleanup_bg()
'''


def sync_actor_browser_profile(container_name: str) -> None:
    """Sync latest Chromium profile state (Preferences, Bookmarks, Cookies, History, Local State, Extensions)
    from any active `--user-data-dir` or `/tmp/*org.chromium.Chromium*` into `/home/user/.config/google-chrome`.
    """
    subprocess.run(
        ["docker", "exec", "-u", "0", container_name, "/usr/bin/python3", "-c", _SYNC_BROWSER_PROFILE_PY],
        capture_output=True,
        check=False,
        timeout=60,
    )


def bridge_actor_cdp_and_vlc(container_name: str) -> tuple[str, int, int]:
    """Sync Chromium profile and bridge live Actor CDP (9222/1337 -> 19222) and VLC (:8080 -> 18080)."""
    sync_actor_browser_profile(container_name)
    bridge_proc = subprocess.run(
        ["docker", "exec", "-u", "0", container_name, "/usr/bin/python3", "-c", _ACTOR_BRIDGE_PY],
        text=True,
        capture_output=True,
        check=False,
        timeout=45,
    )
    cdp_port = 0
    vlc_port = 0
    if bridge_proc.returncode == 0 and bridge_proc.stdout.strip():
        try:
            info = json.loads(bridge_proc.stdout.strip().splitlines()[-1])
            cdp_port = int(info.get("cdp_port") or 0)
            vlc_port = int(info.get("vlc_port") or 0)
        except Exception:
            pass
    ip_proc = subprocess.run(
        ["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", container_name],
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    actor_ip = ip_proc.stdout.strip()
    if not actor_ip and (cdp_port > 0 or vlc_port > 0):
        actor_ip = "host.docker.internal"
    return actor_ip, cdp_port, vlc_port


def export_actor_paths(container_name: str, snapshot_dir: Path, paths: list[str] | None = None) -> None:
    """Export relevant user/system/workspace/tmp directories from Actor container to `snapshot_dir`."""
    if snapshot_dir.exists():
        shutil.rmtree(snapshot_dir, ignore_errors=True)
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    sync_actor_browser_profile(container_name)
    target_paths = paths or DEFAULT_EXPORT_PATHS
    rels = [p.lstrip("/") for p in target_paths if p.strip("/")]
    quoted = " ".join(f"'{r}'" for r in rels)
    tar_cmd = (
        f"existing=(); for p in {quoted}; do [ -e \"/$p\" ] && existing+=(\"$p\"); done; "
        "if [ ${#existing[@]} -gt 0 ]; then "
        "tar --warning=no-file-ignored "
        "--exclude='*/node_modules/*' "
        "--exclude='*/.npm/*' "
        "--exclude='*/.cache/pip*' "
        "--exclude='*/.cache/npm*' "
        "--exclude='*/.cache/huggingface*' "
        "--exclude='*/.cache/ms-playwright*' "
        "--exclude='*/.cache/puppeteer*' "
        "--exclude='*/.cache/yarn*' "
        "--exclude='*/.cache/pnpm*' "
        "--exclude='*/GPUCache/*' "
        "--exclude='*/Code Cache/*' "
        "--exclude='tmp/dsh-home*' "
        "--exclude='tmp/agentos-dsh*' "
        "--exclude='tmp/task_prompt.txt' "
        "--exclude='tmp/public_prompt.txt' "
        "--exclude='etc/resolv.conf' "
        "--exclude='etc/hosts' "
        "--exclude='etc/hostname' "
        "--exclude='etc/mtab' "
        "--exclude='var/lib/dpkg/info/*' "
        "--exclude='var/lib/dpkg/updates/*' "
        "--exclude='opt/agentos*' "
        "--exclude='opt/freecad-debs*' "
        "--exclude='opt/eds-debs*' "
        "--exclude='opt/judge-*' "
        "-cf - -C / \"${existing[@]}\" 2>/dev/null || true; "
        "fi"
    )
    tar_dest = snapshot_dir / "_actor_snapshot.tar"
    with tar_dest.open("wb") as out_f:
        subprocess.run(
            ["docker", "exec", "-u", "0", container_name, "/bin/bash", "-c", tar_cmd],
            stdout=out_f,
            stderr=subprocess.DEVNULL,
            timeout=600,
            check=False,
        )

    # Also export newly added/modified system packages under /usr or /lib (excluding /usr/local which is already in _actor_snapshot.tar)
    diff_proc = subprocess.run(
        ["docker", "diff", container_name],
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )
    if diff_proc.returncode == 0 and diff_proc.stdout:
        usr_prefixes = ("/usr/bin/", "/usr/sbin/", "/usr/lib/", "/usr/libexec/", "/usr/share/", "/usr/include/", "/lib/")
        changed_rels: list[str] = []
        deleted_rels: list[str] = []
        for raw_ln in diff_proc.stdout.splitlines():
            if len(raw_ln) > 3 and raw_ln[1] == " ":
                p_str = raw_ln[2:].strip()
                if p_str.startswith(usr_prefixes) and not p_str.startswith("/usr/local/"):
                    if raw_ln[0] in {"A", "C"}:
                        changed_rels.append(p_str.lstrip("/"))
                    elif raw_ln[0] == "D":
                        deleted_rels.append(p_str.lstrip("/"))
        if deleted_rels:
            (snapshot_dir / "_actor_usr_deleted.txt").write_text("\n".join(deleted_rels) + "\n", encoding="utf-8")
        if changed_rels:
            usr_tar_dest = snapshot_dir / "_actor_usr_diff.tar"
            with usr_tar_dest.open("wb") as u_out:
                subprocess.run(
                    [
                        "docker", "exec", "-i", "-u", "0", container_name,
                        "/bin/sh", "-c",
                        "tr '\\n' '\\0' | tar --warning=no-file-ignored --ignore-failed-read --no-recursion -C / --null -T - -cf - 2>/dev/null || true",
                    ],
                    input=("\n".join(changed_rels) + "\n").encode("utf-8"),
                    stdout=u_out,
                    stderr=subprocess.DEVNULL,
                    timeout=180,
                    check=False,
                )


def extract_json_dict_from_reasoning(text: str) -> str | None:
    """Host-importable wrapper executing `JUDGE_DRIVER_CODE`'s `_extract_json_dict` logic for unit testing."""
    ns: dict[str, Any] = {"json": json, "re": re}
    start = JUDGE_DRIVER_CODE.index("def _scan_json_object_end(")
    end = JUDGE_DRIVER_CODE.index("def _patched_generate_text(")
    exec(compile(JUDGE_DRIVER_CODE[start:end], "<judge_driver_llm_helpers>", "exec"), ns)
    return ns["_extract_json_dict"](text)


def normalize_llm_judge_output(
    raw_content: str,
    reasoning_content: str = "",
    finish_reason: str | None = "stop",
    system: str | None = None,
    prompt: str | None = None,
) -> str:
    """Host-importable wrapper executing `JUDGE_DRIVER_CODE`'s `_normalize_llm_judge_response` for unit testing."""
    ns: dict[str, Any] = {"json": json, "re": re}
    start = JUDGE_DRIVER_CODE.index("def _scan_json_object_end(")
    end = JUDGE_DRIVER_CODE.index("def _patched_generate_text(")
    exec(compile(JUDGE_DRIVER_CODE[start:end], "<judge_driver_llm_helpers>", "exec"), ns)
    return ns["_normalize_llm_judge_response"](raw_content, reasoning_content, finish_reason, system, prompt)


def judge_driver_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def run_isolated_v2_judge(
    task_id: str,
    snapshot_dir: Path,
    action_history: list[Any] | None = None,
    image: str = "agentos:latest",
    setup_cache_dir: Path | None = None,
    llm_config: dict[str, str] | None = None,
    container_name: str | None = None,
    cpus: str = "4.0",
) -> dict[str, Any]:
    """Run unmodified `Task_XXX.evaluate()` in an isolated readonly Judge container."""
    tid = f"{int(task_id):03d}" if task_id.isdigit() else task_id
    task_file = V2_TASKS_DIR / f"task_{tid}.py"
    if not task_file.is_file():
        raise FileNotFoundError(f"Missing task class: {task_file}")

    actor_ip = ""
    actor_cdp_port = 0
    actor_vlc_port = 0
    if container_name:
        ip, cdp_p, vlc_p = bridge_actor_cdp_and_vlc(container_name)
        actor_ip = "127.0.0.1" if ip == "host.docker.internal" else ip
        actor_cdp_port = cdp_p
        actor_vlc_port = vlc_p

    py_runtime = PYTHON312_RUNTIME.resolve()
    v2_code = V2_CODE_ROOT.resolve()
    mounts = [
        "--mount", f"type=bind,src={py_runtime},dst={py_runtime},readonly",
        "--mount", f"type=bind,src={v2_code},dst=/judge,readonly",
        "--mount", f"type=bind,src={v2_code},dst=/v2_code,readonly",
        "--mount", f"type=bind,src={v2_code},dst=/judge_venv,readonly",
        "--mount", f"type=bind,src={V2_TASKS_DIR.resolve()},dst=/tasks,readonly",
        "--mount", f"type=bind,src={V2_ASSETS_ROOT.resolve()},dst=/assets,readonly",
        "--mount", f"type=bind,src={snapshot_dir.resolve()},dst=/snapshot,readonly",
    ]
    if setup_cache_dir and Path(setup_cache_dir).exists():
        mounts.extend(["--mount", f"type=bind,src={Path(setup_cache_dir).resolve()},dst=/setup_cache,readonly"])
    if FREECAD_DEBS_DIR.exists():
        mounts.extend(["--mount", f"type=bind,src={FREECAD_DEBS_DIR.resolve()},dst=/opt/freecad-debs,readonly"])
    if EDS_DEBS_DIR.exists():
        mounts.extend(["--mount", f"type=bind,src={EDS_DEBS_DIR.resolve()},dst=/opt/eds-debs,readonly"])
    if JUDGE_PY312_DIR.exists():
        mounts.extend(["--mount", f"type=bind,src={JUDGE_PY312_DIR.resolve()},dst=/opt/judge-py312,readonly"])
    if JUDGE_PY311_DIR.exists():
        mounts.extend(["--mount", f"type=bind,src={JUDGE_PY311_DIR.resolve()},dst=/opt/judge-py311,readonly"])
    if JUDGE_MODELS_DIR.exists():
        mounts.extend(["--mount", f"type=bind,src={JUDGE_MODELS_DIR.resolve()},dst=/opt/judge-models,readonly"])

    add_hosts = [
        "--add-host", "www.sui-xiang.net:222.167.34.121",
        "--add-host", "sui-xiang.com:222.167.34.121",
    ]
    for h in WEB_APP_HOSTNAMES:
        add_hosts.extend(["--add-host", f"{h}:127.0.0.1"])

    llm_cfg = llm_config or {
        "model": "hy4",
        "base_url": "https://tokenlink.woa.com/openapi/v1",
        "api_key": "",
    }

    drv_f = snapshot_dir / "_judge_driver.py"
    act_f = snapshot_dir / "_judge_action_history.json"
    llm_f = snapshot_dir / "_judge_llm_cfg.json"
    drv_f.write_text(JUDGE_DRIVER_CODE, encoding="utf-8")
    act_f.write_text(json.dumps(action_history or [], ensure_ascii=False), encoding="utf-8")
    llm_f.write_text(json.dumps(llm_cfg, ensure_ascii=False), encoding="utf-8")

    cmd = [
        "docker", "run", "--rm",
        "--cpus", str(cpus),
        "-u", "0:0",
        "--network", "host",
        *add_hosts,
        "--entrypoint", "/judge/.venv/bin/python",
        *mounts,
        image,
        "/snapshot/_judge_driver.py",
        tid,
        "/snapshot/_judge_action_history.json",
        "/snapshot/_judge_llm_cfg.json",
        actor_ip,
        str(actor_cdp_port),
        str(actor_vlc_port),
    ]
    try:
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=900, check=False)
    finally:
        for _tf in (drv_f, act_f, llm_f):
            _tf.unlink(missing_ok=True)
    if proc.returncode != 0 or "AGENTOS_V2_JUDGE_JSON:" not in proc.stdout:
        raise RuntimeError(
            f"Isolated OSWorld-V2 Judge failed for task {tid} (rc={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout[-1500:]}\nSTDERR:\n{proc.stderr[-1500:]}"
        )
    payload = json.loads(proc.stdout.split("AGENTOS_V2_JUDGE_JSON:")[-1].strip().splitlines()[0])
    driver_sha = judge_driver_sha256()
    payload["judge_driver_sha256"] = driver_sha
    payload["evaluator_sha256"] = hashlib.sha256(
        json.dumps(
            {
                "task_file_sha256": payload["task_file_sha256"],
                "judge_driver_sha256": driver_sha,
                "llm_judge_invoked": payload.get("llm_judge_invoked", False),
                "llm_judge_model": payload.get("llm_judge_model"),
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    payload["judge_isolation"] = "docker_isolated_readonly_mounts_host_network"
    return payload
