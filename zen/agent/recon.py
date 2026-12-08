"""Phase-0 Environment Reconnaissance & Pre-Commit Dynamic/Persistence Watcher for Deepseek-Harness-Zen.

Strictly general-purpose and Judge-blind: inspects only the actor's own container
filesystem, local mail spools, `/etc/hosts` service mappings, and open browser tabs.
"""
from __future__ import annotations

import subprocess
from typing import Any


def exec_container_probe(cname: str, script: str, cwd: str = "/home/user", timeout_s: int = 15) -> str:
    try:
        proc = subprocess.run(
            [
                "docker", "exec", "-u", "1000", "-w", cwd,
                "-e", "HOME=/home/user", "-e", "DISPLAY=:99",
                cname, "/bin/bash", "-lc", script,
            ],
            text=True, encoding="utf-8", errors="replace",
            capture_output=True, timeout=timeout_s, check=False,
        )
        return ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
    except Exception as exc:
        return f"(probe error: {exc})"


def run_phase0_recon(cname: str, default_workdir: str = "/home/user") -> str:
    """Fast (<2s) Turn-0 discovery of workspace files, authenticated web domains, mail/DBs, and ports."""
    recon_py = r'''python3 - <<'PY'
import json, os, pathlib, subprocess

out = []
home = pathlib.Path("/home/user")
dirs_to_scan = [
    pathlib.Path("/workspace"),
    home / "Desktop",
    home / "Downloads",
    home / "Documents",
    home / "Pictures",
    home / "Music",
    home / "Videos",
]
found_files = []
seen_dirs = set()
for d in dirs_to_scan:
    if d.is_dir() and str(d) not in seen_dirs:
        seen_dirs.add(str(d))
        entries = []
        try:
            for p in sorted(d.iterdir()):
                if p.name.startswith(".") and p.name not in {".env", ".gitconfig", ".bashrc"}:
                    continue
                sz = p.lstat().st_size if not p.is_dir() else -1
                entries.append(f"{p.name}/" if p.is_dir() else f"{p.name} ({sz}B)")
        except Exception:
            pass
        if entries:
            found_files.append(f"  {d}: " + ", ".join(entries[:30]))

# Top-level non-hidden files in /home/user
if home.is_dir():
    top_f = []
    for p in sorted(home.iterdir()):
        if p.name.startswith(".") or p in dirs_to_scan:
            continue
        sz = p.lstat().st_size if not p.is_dir() else -1
        top_f.append(f"{p.name}/" if p.is_dir() else f"{p.name} ({sz}B)")
    if top_f:
        found_files.append("  /home/user: " + ", ".join(top_f[:25]))

if found_files:
    out.append("Workspace & User Files:\n" + "\n".join(found_files))

# Check pre-seeded web session domains, state_cookie.json, agentos_opened_urls.json & custom /etc/hosts entries
web_domains = []
opened_urls_hint = []
cookie_candidates = [
    home / ".config/zen/web_sessions.json",
    home / ".config/agentos/web_sessions.json",
    home / ".config/agentos/state_cookie.json",
]
for cfg_d in (home / ".config/zen", home / ".config/agentos"):
    if cfg_d.is_dir():
        for extra_p in sorted(cfg_d.glob("*.json")):
            if any(k in extra_p.name for k in ("cookie", "session")) and extra_p not in cookie_candidates:
                cookie_candidates.append(extra_p)
for sess_p in cookie_candidates:
    if sess_p.is_file():
        try:
            sd = json.loads(sess_p.read_text(errors="replace"))
            if isinstance(sd, dict):
                if isinstance(sd.get("entries"), list):
                    for ent in sd["entries"][:20]:
                        if isinstance(ent, dict) and ent.get("source_url"):
                            web_domains.append(str(ent["source_url"]))
                else:
                    web_domains.extend(list(sd.keys())[:20])
            elif isinstance(sd, list):
                for item in sd[:20]:
                    if isinstance(item, dict) and item.get("url"):
                        web_domains.append(str(item["url"]))
        except Exception:
            pass
for u_p in (home / ".config/zen/opened_urls.json", home / ".config/agentos/agentos_opened_urls.json"):
    if u_p.is_file():
        try:
            ud = json.loads(u_p.read_text(errors="replace"))
            if isinstance(ud, dict) and isinstance(ud.get("opened_urls"), list):
                opened_urls_hint.extend(str(x) for x in ud["opened_urls"][:12])
        except Exception:
            pass
hosts_p = pathlib.Path("/etc/hosts")
if hosts_p.is_file():
    custom_hosts = []
    for line in hosts_p.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        for h in parts[1:]:
            if h not in {"localhost", "ip6-localhost", "ip6-loopback", "ip6-allnodes", "ip6-allrouters", "host.docker.internal"} and not h.startswith("opt-"):
                custom_hosts.append(h)
    if custom_hosts:
        out.append("Mapped Local/Self-Hosted Web Hosts (/etc/hosts): " + ", ".join(sorted(set(custom_hosts))[:28]))
if opened_urls_hint:
    out.append("Pre-Opened Authenticated Browser URLs (`zen-ctl obs web://active`): " + ", ".join(opened_urls_hint[:10]))
if web_domains:
    out.append("Authenticated Web Session Cookies Active (`web://active` / `~/.config/agentos/state_cookie.json` — include session cookies if calling HTTP APIs directly): " + ", ".join(dict.fromkeys(web_domains)))

# Check Thunderbird / local mail spools
tb_dir = home / ".thunderbird"
if tb_dir.is_dir():
    mbox_files = [str(p) for p in tb_dir.rglob("*") if p.is_file() and not p.suffix and p.stat().st_size > 0 and p.name in {"Inbox", "Sent", "Drafts", "Trash", "Archives"}]
    if mbox_files:
        out.append("Local Thunderbird Mailboxes: " + ", ".join(mbox_files[:8]))

# Check open Chrome tabs if browser already active
try:
    import urllib.request
    tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=1.0).read().decode())
    page_tabs = [f"[{i}] {t.get('title','')[:40]} -> {t.get('url','')[:100]}" for i, t in enumerate(tabs) if t.get("type") == "page"]
    if page_tabs:
        out.append("Open Browser Tabs (CDP :9222):\n  " + "\n  ".join(page_tabs[:8]))
except Exception:
    pass

print("\n".join(out)[:3200])
PY'''
    return exec_container_probe(cname, recon_py, cwd=default_workdir, timeout_s=12)


def run_pre_exit_watcher(cname: str, default_workdir: str = "/home/user") -> dict[str, Any]:
    """Audit live deliverables, spreadsheet formula caches, dirty desktop locks, and dynamic web/mail state."""
    watch_py = r'''python3 - <<'PY'
import json, os, pathlib, subprocess, urllib.request, zipfile

report = {
    "modified_files": [],
    "empty_files": [],
    "unrecalculated_xlsx": [],
    "corrupt_ooxml": [],
    "running_gui_config_apps": [],
    "active_tabs": [],
    "browser_warnings": [],
    "pinned_facts": {},
}

home = pathlib.Path("/home/user")
# 1. Recently modified files (last 45 min)
try:
    r = subprocess.run(
        ["find", "/home/user", "/workspace", "-maxdepth", "4", "-mmin", "-45", "-type", "f",
         "-not", "-path", "*/.cache*", "-not", "-path", "*/google-chrome*", "-not", "-path", "*/.mozilla*",
         "-not", "-path", "*/.local*", "-not", "-path", "*/node_modules*", "-not", "-path", "*/.git*"],
        text=True, capture_output=True, timeout=8
    )
    candidates = sorted(set(p.strip() for p in r.stdout.splitlines() if p.strip()))
except Exception:
    candidates = []

for fp in candidates[:50]:
    p = pathlib.Path(fp)
    if not p.is_file():
        continue
    sz = p.stat().st_size
    report["modified_files"].append(f"{fp} ({sz}B)")
    if sz == 0:
        report["empty_files"].append(fp)
    ext = p.suffix.lower()
    if ext in {".docx", ".xlsx", ".pptx"} and sz > 0:
        if not zipfile.is_zipfile(p):
            report["corrupt_ooxml"].append(fp)
        elif ext == ".xlsx":
            try:
                import openpyxl
                wb_f = openpyxl.load_workbook(p, data_only=False)
                wb_v = openpyxl.load_workbook(p, data_only=True)
                missing_cache = 0
                for sname in wb_f.sheetnames:
                    ws_f, ws_v = wb_f[sname], wb_v[sname]
                    for row_f, row_v in zip(ws_f.iter_rows(values_only=False), ws_v.iter_rows(values_only=False)):
                        for cf, cv in zip(row_f, row_v):
                            if isinstance(cf.value, str) and cf.value.startswith("=") and cv.value is None:
                                missing_cache += 1
                if missing_cache > 0:
                    report["unrecalculated_xlsx"].append(f"{fp} ({missing_cache} uncached formula cells)")
            except Exception:
                pass

# 2. Running desktop apps that overwrite configs/SQLite DBs on exit
try:
    ps_out = subprocess.run(["ps", "-eo", "comm"], text=True, capture_output=True, timeout=4).stdout
    for app in ("gimp", "gimp-2.10", "vlc", "thunderbird", "zotero", "zotero-bin"):
        if app in ps_out.splitlines():
            report["running_gui_config_apps"].append(app)
except Exception:
    pass

# 3. Flush browserd & inspect active tabs + potential unsaved draft/modal state
for ctl in ("/usr/local/bin/zen-ctl", "/usr/local/bin/os"):
    if pathlib.Path(ctl).is_file():
        subprocess.run([ctl, "mut", "web://active", '{"op":"flush"}'], capture_output=True, timeout=15)
        break

try:
    tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=1.5).read().decode())
    for i, t in enumerate(tabs):
        if t.get("type") == "page":
            report["active_tabs"].append(f"[{i}] {t.get('title','')[:55]} -> {t.get('url','')[:120]}")
except Exception:
    pass

# 4. Pinned facts
pf = home / ".cache/zen/pinned_facts.json"
if pf.is_file():
    try:
        report["pinned_facts"] = json.loads(pf.read_text(errors="replace"))
    except Exception:
        pass

print(json.dumps(report, ensure_ascii=False))
PY'''
    raw = exec_container_probe(cname, watch_py, cwd=default_workdir, timeout_s=25)
    try:
        line = [ln for ln in raw.splitlines() if ln.strip().startswith("{")][-1]
        import json
        return json.loads(line)
    except Exception:
        return {"raw_probe": raw[:1500]}
