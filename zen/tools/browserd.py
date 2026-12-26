#!/usr/bin/env python3
"""Persistent Headless Chromium Session Daemon (`zen-browserd`).

Maintains a live Chromium instance with a persistent user profile (`~/.config/google-chrome`),
dual remote-debugging ports (`9222` and `1337`), automatic `~/Downloads` behavior, multi-tab
handles, deterministic `el:N` DOM refs, CDP multi-domain cookie/localStorage state, JS evaluation,
file uploads, and viewport PNG capture over a Unix domain socket (`/run/agentos/browser.sock`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from typing import Any


DEFAULT_SOCKET_PATH = os.environ.get("AGENTOS_BROWSER_SOCKET", "/run/agentos/browser.sock")


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _PortRelay:
    """Lightweight localhost TCP relay so both 9222 and 1337 expose the same CDP endpoint."""

    def __init__(self, listen_port: int, target_port: int):
        self.listen_port = listen_port
        self.target_port = target_port
        self._stop = threading.Event()
        self._srv: socket.socket | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        if self.listen_port == self.target_port or not _port_free(self.listen_port):
            return False
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("127.0.0.1", self.listen_port))
            srv.listen(32)
            srv.settimeout(0.5)
        except OSError:
            srv.close()
            return False
        self._srv = srv
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        return True

    def _pipe(self, a: socket.socket, b: socket.socket) -> None:
        try:
            while not self._stop.is_set():
                r, _, _ = select.select([a, b], [], [], 1.0)
                if not r:
                    continue
                for s in r:
                    data = s.recv(65536)
                    if not data:
                        return
                    peer = b if s is a else a
                    peer.sendall(data)
        except OSError:
            pass
        finally:
            for s in (a, b):
                try:
                    s.close()
                except OSError:
                    pass

    def _accept_loop(self) -> None:
        assert self._srv is not None
        while not self._stop.is_set():
            try:
                client, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                upstream = socket.create_connection(("127.0.0.1", self.target_port), timeout=5.0)
            except OSError:
                client.close()
                continue
            threading.Thread(target=self._pipe, args=(client, upstream), daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        if self._srv is not None:
            try:
                self._srv.close()
            except OSError:
                pass
            self._srv = None


def _resolve_profile_and_downloads() -> tuple[Path, Path]:
    explicit_prof = os.environ.get("AGENTOS_CHROME_USER_DATA_DIR")
    candidates: list[tuple[Path, Path]] = []
    if explicit_prof:
        candidates.append((Path(explicit_prof), Path(os.environ.get("AGENTOS_DOWNLOAD_DIR", "/tmp/Downloads"))))
    if Path("/home/user").is_dir() and os.access("/home/user", os.W_OK):
        candidates.append((Path("/home/user/.config/google-chrome"), Path("/home/user/Downloads")))
    home_env = Path(os.environ.get("HOME", "/home/agent"))
    if home_env.is_dir() and os.access(home_env, os.W_OK):
        # Avoid creating ~/.config in base `/home/agent` during clean-slate smoke tests unless `/home/user` is active
        if str(home_env) != "/home/agent" or Path("/home/agent/.config/google-chrome").exists():
            candidates.append((home_env / ".config/google-chrome", home_env / "Downloads"))
    candidates.append((Path("/tmp/agentos-chrome-profile"), Path("/workspace/Downloads" if os.access("/workspace", os.W_OK) else "/tmp/Downloads")))

    for prof, dl in candidates:
        try:
            prof.mkdir(parents=True, exist_ok=True)
            dl.mkdir(parents=True, exist_ok=True)
            for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
                lp = prof / lock_name
                if lp.exists() or lp.is_symlink():
                    lp.unlink(missing_ok=True)
            return prof, dl
        except OSError:
            continue
    fallback = Path("/tmp/agentos-chrome-profile")
    dl_fb = Path("/tmp/Downloads")
    fallback.mkdir(parents=True, exist_ok=True)
    dl_fb.mkdir(parents=True, exist_ok=True)
    return fallback, dl_fb


def _deep_diff_dict(base: Any, edited: Any) -> Any:
    """Return minimal patch representing keys added/modified/deleted from `base` -> `edited`."""
    if isinstance(base, dict) and isinstance(edited, dict):
        patch: dict[str, Any] = {}
        for k, v in edited.items():
            if k not in base:
                patch[k] = v
            elif base[k] != v:
                sub = _deep_diff_dict(base[k], v)
                patch[k] = sub
        for k in base:
            if k not in edited:
                patch[k] = "__AGENTOS_DELETED__"
        return patch
    return edited


def _apply_deep_patch(target: Any, patch: Any) -> Any:
    if isinstance(target, dict) and isinstance(patch, dict):
        out = dict(target)
        for k, v in patch.items():
            if v == "__AGENTOS_DELETED__":
                out.pop(k, None)
            elif k in out and isinstance(out[k], dict) and isinstance(v, dict):
                out[k] = _apply_deep_patch(out[k], v)
            else:
                out[k] = v
        return out
    return patch


class BrowserSession:
    def __init__(self, preferred_port: int = 9222, relay_port: int = 1337):
        self.driver = None
        self.preferred_port = int(os.environ.get("AGENTOS_CHROME_CDP_PORT", preferred_port))
        self.relay_port = relay_port
        self.remote_debugging_port: int | None = None
        self.user_data_dir: Path | None = None
        self.download_dir: Path | None = None
        self._relay: _PortRelay | None = None
        self._visited_chrome_ui: bool = False
        self._profile_baselines: dict[Path, tuple[float, dict[str, Any]]] = {}
        self._closed_tabs: list[str] = []
        self._last_ref_meta: dict[str, dict[str, Any]] = {}
        self._last_alert_text: str | None = None

    def _drain_pending_alert(self, drv, accept: bool = True) -> str | None:
        try:
            al = drv.switch_to.alert
            txt = str(al.text or "")
            if accept:
                al.accept()
            else:
                al.dismiss()
            self._last_alert_text = txt
            return txt
        except Exception:
            return None

    def _ensure_driver(self):
        if self.driver is not None:
            try:
                handles = self.driver.window_handles
                if handles:
                    try:
                        _ = self.driver.current_window_handle
                    except Exception:
                        self.driver.switch_to.window(handles[-1])
                    return self.driver
                self.close()
            except Exception:
                self.close()

        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service

        prof_dir, dl_dir = _resolve_profile_and_downloads()
        self.user_data_dir = prof_dir
        self.download_dir = dl_dir
        self._snapshot_profile_baselines()

        cdp_port = self.preferred_port if _port_free(self.preferred_port) else (
            self.relay_port if _port_free(self.relay_port) else _pick_free_port()
        )
        self.remote_debugging_port = cdp_port

        has_x99 = Path("/tmp/.X11-unix/X99").exists() and os.environ.get("AGENTOS_BROWSER_HEADLESS") != "1"
        if has_x99:
            os.environ["DISPLAY"] = ":99"

        options = webdriver.ChromeOptions()
        options.page_load_strategy = "eager"
        # Dynamically collect local intranet `.test` / `.local` HTTP origins so Chromium grants standard
        # secure-context APIs (Web Notifications, Clipboard, ServiceWorker, siteDetails dropdowns)
        insecure_origins: set[str] = set()
        try:
            hosts_txt = Path("/etc/hosts").read_text(encoding="utf-8", errors="ignore")
            for hline in hosts_txt.splitlines():
                hline = hline.split("#", 1)[0].strip()
                if not hline:
                    continue
                for tok in hline.split()[1:]:
                    if tok.endswith((".test", ".local", ".internal")) and tok != "host.docker.internal":
                        insecure_origins.add(f"http://{tok}:3000")
                        insecure_origins.add(f"http://{tok}")
        except Exception:
            pass
        try:
            opened_f = Path.home() / ".config" / "agentos" / "agentos_opened_urls.json"
            if opened_f.is_file():
                for u in (json.loads(opened_f.read_text(encoding="utf-8")).get("opened_urls") or []):
                    sp = urlsplit(str(u))
                    if sp.scheme == "http" and sp.netloc:
                        insecure_origins.add(f"http://{sp.netloc}")
        except Exception:
            pass

        base_args = [
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-webgl",
            "--ignore-gpu-blocklist",
            "--window-size=1920,1080",
            "--lang=en-US",
            "--disable-blink-features=AutomationControlled",
            f"--user-data-dir={prof_dir}",
            f"--remote-debugging-port={cdp_port}",
            "--remote-debugging-address=127.0.0.1",
            "--remote-allow-origins=*",
            "--allow-insecure-localhost",
            "--disable-popup-blocking",
            "--no-first-run",
            "--no-default-browser-check",
        ]
        if insecure_origins:
            base_args.append("--unsafely-treat-insecure-origin-as-secure=" + ",".join(sorted(insecure_origins)[:40]))
        if not has_x99:
            base_args.insert(0, "--headless=new")
        for arg in base_args:
            options.add_argument(arg)
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        prefs = {
            "download.default_directory": str(dl_dir),
            "download.prompt_for_download": False,
            "download.directory_upgrade": True,
            "plugins.always_open_pdf_externally": True,
        }
        options.add_experimental_option("prefs", prefs)
        options.binary_location = (
            shutil.which("chromium")
            or shutil.which("chromium-browser")
            or shutil.which("google-chrome")
        )
        self.driver = webdriver.Chrome(
            service=Service(shutil.which("chromedriver")),
            options=options,
        )
        self.driver.set_page_load_timeout(28)
        try:
            self.driver.execute_cdp_cmd(
                "Browser.setDownloadBehavior",
                {"behavior": "allow", "downloadPath": str(dl_dir)},
            )
            self.driver.execute_cdp_cmd("Network.enable", {})
            raw_ua = str(self.driver.execute_script("return navigator.userAgent || '';") or "")
            clean_ua = raw_ua.replace("HeadlessChrome/", "Chrome/")
            if clean_ua:
                self.driver.execute_cdp_cmd(
                    "Network.setUserAgentOverride",
                    {"userAgent": clean_ua, "acceptLanguage": "en-US,en;q=0.9", "platform": "Linux x86_64"},
                )
            self.driver.execute_cdp_cmd(
                "Page.addScriptToEvaluateOnNewDocument",
                {
                    "source": (
                        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
                        "Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});"
                        "window.chrome = window.chrome || {runtime: {}};"
                    )
                },
            )
        except Exception:
            pass

        self._visited_chrome_ui = False
        time.sleep(0.2)
        self._snapshot_profile_baselines(merge_existing=True)

        # Expose both 9222 and 1337 when available inside container network namespace
        other_port = self.relay_port if cdp_port == self.preferred_port else self.preferred_port
        relay = _PortRelay(listen_port=other_port, target_port=cdp_port)
        if relay.start():
            self._relay = relay
        return self.driver

    def status(self, socket_path: str) -> dict[str, Any]:
        if self.driver is None:
            return {
                "alive": True,
                "pid": os.getpid(),
                "socket_path": socket_path,
                "driver_active": False,
                "cdp_port": None,
                "url": None,
                "title": None,
                "tab_count": 0,
            }
        try:
            handles = self.driver.window_handles
            url = self.driver.current_url
            title = self.driver.title
        except Exception:
            return {
                "alive": True,
                "pid": os.getpid(),
                "socket_path": socket_path,
                "driver_active": False,
                "cdp_port": self.remote_debugging_port,
                "url": None,
                "title": None,
                "tab_count": 0,
            }
        return {
            "alive": True,
            "pid": os.getpid(),
            "socket_path": socket_path,
            "driver_active": True,
            "cdp_port": self.remote_debugging_port,
            "user_data_dir": str(self.user_data_dir) if self.user_data_dir else None,
            "download_dir": str(self.download_dir) if self.download_dir else None,
            "url": url,
            "title": title,
            "tab_count": len(handles),
        }

    @staticmethod
    def _filter_profile_json_for_external_diff(rel: str, data: dict[str, Any]) -> dict[str, Any]:
        """Extract only user-configurable preferences/bookmarks so Chromium's own runtime telemetry never triggers a browser restart."""
        if not isinstance(data, dict):
            return {}
        if rel == "Default/Bookmarks":
            return {"roots": data.get("roots")} if "roots" in data else {}
        if rel == "Local State":
            b = data.get("browser")
            if isinstance(b, dict) and "enabled_labs_experiments" in b:
                return {"browser": {"enabled_labs_experiments": b.get("enabled_labs_experiments")}}
            return {}
        if rel == "Default/Preferences":
            out: dict[str, Any] = {}
            direct_keys = (
                "bookmark_bar",
                "enable_do_not_track",
                "homepage",
                "homepage_is_newtabpage",
                "default_search_provider",
                "default_search_provider_data",
                "search",
                "download",
                "safebrowsing",
                "autofill",
                "credentials_enable_service",
                "intl",
                "webkit",
                "custom_handlers",
                "settings",
                "accessibility",
                "delete_browsing_history",
                "saving_browser_history_disabled",
            )
            for k in direct_keys:
                if k in data:
                    out[k] = data[k]
            b = data.get("browser")
            if isinstance(b, dict):
                b_sub = {k: b[k] for k in ("show_home_button", "check_default_browser", "clear_data") if k in b}
                if b_sub:
                    out["browser"] = b_sub
            sess = data.get("session")
            if isinstance(sess, dict):
                s_sub = {k: sess[k] for k in ("restore_on_startup", "startup_urls") if k in sess}
                if s_sub:
                    out["session"] = s_sub
            ps = data.get("privacy_sandbox")
            if isinstance(ps, dict):
                ps_sub = {k: ps[k] for k in ("apis_enabled", "apis_enabled_v2", "m1") if k in ps}
                if ps_sub:
                    out["privacy_sandbox"] = ps_sub
            prof = data.get("profile")
            if isinstance(prof, dict):
                p_sub: dict[str, Any] = {}
                for pk in (
                    "default_content_setting_values",
                    "cookie_controls_mode",
                    "block_third_party_cookies",
                    "password_manager_enabled",
                ):
                    if pk in prof:
                        p_sub[pk] = prof[pk]
                cs = prof.get("content_settings")
                if isinstance(cs, dict) and isinstance(cs.get("exceptions"), dict):
                    exc = cs["exceptions"]
                    allowed_exc = (
                        "notifications",
                        "geolocation",
                        "media_stream_camera",
                        "media_stream_mic",
                        "cookies",
                        "javascript",
                        "popups",
                        "images",
                        "automatic_downloads",
                        "clipboard",
                        "sound",
                    )
                    exc_sub = {ek: exc[ek] for ek in allowed_exc if ek in exc}
                    if exc_sub:
                        p_sub["content_settings"] = {"exceptions": exc_sub}
                if p_sub:
                    out["profile"] = p_sub
            return out
        return {}

    def _snapshot_profile_baselines(self, merge_existing: bool = False) -> None:
        if not merge_existing:
            self._profile_baselines = {}
        if not self.user_data_dir:
            return
        for rel in ("Default/Preferences", "Default/Bookmarks", "Local State"):
            p = self.user_data_dir / rel
            if merge_existing and p in self._profile_baselines:
                continue
            if p.is_file():
                try:
                    raw = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        filtered = self._filter_profile_json_for_external_diff(rel, raw)
                        self._profile_baselines[p] = (p.stat().st_mtime, filtered)
                except Exception:
                    pass

    def _capture_external_profile_patches(self) -> dict[Path, dict[str, Any]]:
        patches: dict[Path, dict[str, Any]] = {}
        if self._visited_chrome_ui or not self.user_data_dir:
            return patches
        for rel in ("Default/Preferences", "Default/Bookmarks", "Local State"):
            p = self.user_data_dir / rel
            if not p.is_file():
                continue
            try:
                cur_mtime = p.stat().st_mtime
                raw_cur = json.loads(p.read_text(encoding="utf-8"))
                if not isinstance(raw_cur, dict):
                    continue
                cur_data = self._filter_profile_json_for_external_diff(rel, raw_cur)
                if p in self._profile_baselines:
                    base_mtime, base_data = self._profile_baselines[p]
                    if cur_mtime > base_mtime + 0.05 and cur_data != base_data:
                        diff = _deep_diff_dict(base_data, cur_data)
                        if isinstance(diff, dict) and diff:
                            patches[p] = raw_cur if rel == "Default/Bookmarks" else diff
                elif rel == "Default/Bookmarks" and cur_data:
                    # External script created Default/Bookmarks while Chromium was open
                    patches[p] = raw_cur
                else:
                    # Chromium lazily materialized Preferences / Local State after launch; record baseline without restarting
                    self._profile_baselines[p] = (cur_mtime, cur_data)
            except Exception:
                pass
        return patches

    def _apply_external_profile_patches(self, patches: dict[Path, dict[str, Any]]) -> None:
        for p, diff in patches.items():
            try:
                if p.is_file():
                    post_data = json.loads(p.read_text(encoding="utf-8"))
                    merged = _apply_deep_patch(post_data, diff) if isinstance(post_data, dict) else diff
                else:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    merged = _apply_deep_patch({}, diff)
                p.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            except Exception:
                pass

    def open(self, url: str, new_tab: bool = False) -> dict[str, Any]:
        from selenium.common.exceptions import TimeoutException

        drv = self._ensure_driver()
        if str(url).startswith("chrome://"):
            self._visited_chrome_ui = True
        if new_tab:
            drv.switch_to.new_window("tab")
        try:
            drv.get(url)
        except TimeoutException:
            try:
                drv.execute_script("window.stop();")
            except Exception:
                pass
        self._snapshot_profile_baselines(merge_existing=True)
        return self.observe()

    def observe(self, offset: int = 0, limit: int = 120, **_extra: Any) -> dict[str, Any]:
        if offset < 0 or not 1 <= limit <= 500:
            raise ValueError("Invalid pagination")
        drv = self._ensure_driver()
        alert_txt = self._drain_pending_alert(drv, accept=True)
        if str(drv.current_url or "").startswith("chrome://"):
            self._visited_chrome_ui = True
        obs_data = drv.execute_script(
            r"""
            const MATCH_SEL = 'a,button,input,textarea,select,img,[role],[onclick],[contenteditable="true"],h1,h2,h3,h4,label,td,th,li,p,cr-button,cr-toggle,cr-checkbox,cr-icon-button,cr-input,cr-radio-button,cr-link-row,cr-expand-button';
            const allNodes = [];
            const seen = new Set();
            const textChunks = [];
            function walkRoot(root) {
              if (!root || !root.querySelectorAll) return;
              for (const el of root.querySelectorAll('*')) {
                if (el.matches && el.matches(MATCH_SEL) && !seen.has(el)) {
                  seen.add(el);
                  if (!(el.tagName === 'INPUT' && el.type === 'hidden')) {
                    const r = el.getClientRects();
                    if (r && r.length > 0) allNodes.push(el);
                  }
                }
                if (el.shadowRoot) {
                  walkRoot(el.shadowRoot);
                }
                if (el.tagName === 'IFRAME' || el.tagName === 'FRAME') {
                  try { if (el.contentDocument) walkRoot(el.contentDocument); } catch (_) {}
                }
              }
            }
            walkRoot(document);
            window.__agentosRefMap = {};
            const items = allNodes.map((e, i) => {
              const ref = 'el:' + (i + 1);
              window.__agentosRefMap[ref] = e;
              try { e.setAttribute('data-agentos-ref', ref); } catch (_) {}
              const tag = e.tagName.toLowerCase();
              const rawText = (e.innerText || e.textContent || e.alt || '').trim().replace(/\s+/g, ' ').slice(0, 400);
              if (rawText && textChunks.length < 120) textChunks.push(rawText);
              const obj = {
                ref: ref,
                tag: tag,
                id: e.id || '',
                role: e.getAttribute('role') || '',
                name: e.getAttribute('aria-label') || e.getAttribute('name') || e.getAttribute('title') || '',
                text: rawText,
                value: e.value !== undefined && e.value !== null ? String(e.value).slice(0, 400) : '',
                href: e.href ? String(e.href) : '',
                src: e.src ? String(e.src) : ''
              };
              if (e.type) obj.type = String(e.type);
              if (e.placeholder) obj.placeholder = String(e.placeholder);
              if (typeof e.checked === 'boolean') obj.checked = e.checked;
              if (e.disabled) obj.disabled = true;
              if (tag === 'select' && e.options) {
                obj.options = Array.from(e.options).slice(0, 30).map(o => ({value: o.value, text: o.text, selected: o.selected}));
              }
              return obj;
            });
            let bodyText = (document.body && document.body.innerText ? document.body.innerText : '').trim();
            if (!bodyText && textChunks.length) bodyText = Array.from(new Set(textChunks)).join('\n');
            bodyText = bodyText.slice(0, 3000);
            return {elements: items, page_text_excerpt: bodyText, scroll_y: window.scrollY || 0, doc_height: document.documentElement ? (document.documentElement.scrollHeight || 0) : 0};
            """
        )
        elements = obs_data.get("elements", [])
        self._last_ref_meta = {
            str(el["ref"]): el for el in elements if isinstance(el, dict) and el.get("ref")
        }
        handles = drv.window_handles
        active = drv.current_window_handle
        tabs = [{"index": idx, "handle": h, "active": h == active} for idx, h in enumerate(handles)]
        raw_state = json.dumps({"url": drv.current_url, "title": drv.title, "elements": elements}, sort_keys=True)
        revision = hashlib.sha256(raw_state.encode()).hexdigest()
        out_payload: dict[str, Any] = {
            "url": drv.current_url,
            "title": drv.title,
            "state_revision": revision,
            "tabs": tabs,
            "scroll_y": obs_data.get("scroll_y", 0),
            "doc_height": obs_data.get("doc_height", 0),
            "page_text_excerpt": obs_data.get("page_text_excerpt", ""),
            "objects": elements[offset:offset + limit],
            "total": len(elements),
            "next_offset": offset + limit if offset + limit < len(elements) else None,
        }
        if alert_txt or self._last_alert_text:
            out_payload["alert_handled"] = alert_txt or self._last_alert_text
            self._last_alert_text = None
        return out_payload

    def act(
        self,
        action: str = "",
        selector: str | None = None,
        ref: str | None = None,
        text: str = "",
        tab_index: int | None = None,
        index: int | None = None,
        tab: int | None = None,
        **_extra: Any,
    ) -> dict[str, Any]:
        from selenium.common.exceptions import (
            ElementClickInterceptedException,
            ElementNotInteractableException,
            TimeoutException,
        )
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import Select

        if not action and _extra.get("op"):
            action = str(_extra["op"])
        if not text:
            for alias_k in ("value", "script", "code", "key", "keys", "url", "path"):
                if _extra.get(alias_k) is not None:
                    text = str(_extra[alias_k])
                    break
        if not ref and _extra.get("target_ref"):
            ref = str(_extra["target_ref"])
        eff_tab = tab_index if tab_index is not None else (index if index is not None else tab)
        if eff_tab is None:
            for tk in ("tab_id", "target"):
                if _extra.get(tk) is not None:
                    eff_tab = _extra.get(tk)
                    break

        drv = self._ensure_driver()
        if action in {"grant_permissions", "grant_permission"}:
            origin = str(_extra.get("origin") or text or "").strip()
            perms = _extra.get("permissions") or ["notifications", "clipboardReadWrite", "clipboardSanitizedWrite"]
            params_p: dict[str, Any] = {"permissions": list(perms)}
            if origin:
                sp = urlsplit(origin)
                params_p["origin"] = f"{sp.scheme}://{sp.netloc}" if sp.scheme and sp.netloc else origin
            drv.execute_cdp_cmd("Browser.grantPermissions", params_p)
            time.sleep(0.1)
            self._snapshot_profile_baselines(merge_existing=False)
            return self.observe()
        if action in {"accept_alert", "dismiss_alert", "dialog"}:
            acc = (action != "dismiss_alert") and bool(_extra.get("accept", True))
            handled = self._drain_pending_alert(drv, accept=acc)
            obs = self.observe()
            obs["dialog_handled"] = handled
            return obs
        self._drain_pending_alert(drv, accept=True)
        if action == "switch_tab":
            handles = drv.window_handles
            resolved_idx: int | None = None
            cand_raw = eff_tab if eff_tab is not None else text
            if cand_raw is not None:
                s_raw = str(cand_raw).strip()
                if s_raw.lstrip("-").isdigit():
                    idx_v = int(s_raw)
                    if idx_v < 0:
                        idx_v = len(handles) + idx_v
                    if 0 <= idx_v < len(handles):
                        resolved_idx = idx_v
                elif s_raw:
                    cur_h = drv.current_window_handle
                    needle = s_raw.lower()
                    for hi, hnd in enumerate(handles):
                        try:
                            drv.switch_to.window(hnd)
                            if needle in str(drv.current_url or "").lower() or needle in str(drv.title or "").lower():
                                resolved_idx = hi
                                break
                        except Exception:
                            continue
                    if resolved_idx is None and cur_h in handles:
                        drv.switch_to.window(cur_h)
            if resolved_idx is None:
                raise ValueError(f"Invalid tab_index: {cand_raw} (open tabs count={len(handles)}, valid range=0..{max(0, len(handles)-1)})")
            drv.switch_to.window(handles[resolved_idx])
            return self.observe()
        if action == "new_tab":
            drv.switch_to.new_window("tab")
            if text:
                if str(text).startswith("chrome://"):
                    self._visited_chrome_ui = True
                try:
                    drv.get(text)
                except TimeoutException:
                    try:
                        drv.execute_script("window.stop();")
                    except Exception:
                        pass
            return self.observe()
        if action == "close_tab":
            try:
                cur_u = str(drv.current_url or "")
                if cur_u and cur_u != "about:blank":
                    self._closed_tabs.append(cur_u)
            except Exception:
                pass
            drv.close()
            if drv.window_handles:
                drv.switch_to.window(drv.window_handles[-1])
            return self.observe()
        if action == "reopen_closed_tab":
            if self._closed_tabs:
                u = self._closed_tabs.pop()
                drv.switch_to.new_window("tab")
                try:
                    drv.get(u)
                except TimeoutException:
                    try:
                        drv.execute_script("window.stop();")
                    except Exception:
                        pass
                return self.observe()
            if Path("/tmp/.X11-unix/X99").exists():
                subprocess.run(
                    ["xdotool", "key", "ctrl+shift+t"],
                    env={**os.environ, "DISPLAY": ":99"},
                    capture_output=True,
                    check=False,
                    timeout=5,
                )
                time.sleep(0.8)
                if drv.window_handles:
                    drv.switch_to.window(drv.window_handles[-1])
            return self.observe()
        if action == "print_pdf":
            import base64

            opts: dict[str, Any] = {"printBackground": True}
            out_path = str(text or "").strip()
            if selector and selector.strip().startswith("{"):
                try:
                    extra = json.loads(selector)
                    if isinstance(extra, dict):
                        opts.update(extra)
                except Exception:
                    pass
            if not out_path:
                safe_t = (drv.title or "webpage").replace("/", "_")
                out_path = str((self.download_dir or Path("/home/user/Downloads")) / f"{safe_t}.pdf")
            pdf_b64 = drv.execute_cdp_cmd("Page.printToPDF", opts).get("data", "")
            p_out = Path(out_path).expanduser()
            p_out.parent.mkdir(parents=True, exist_ok=True)
            p_out.write_bytes(base64.b64decode(pdf_b64))
            return {"status": "printed", "path": str(p_out), "bytes": p_out.stat().st_size}
        if action == "scroll":
            dy = int(text) if str(text).lstrip("-").isdigit() else 600
            if ref or selector:
                css_s = f'[data-agentos-ref="{ref}"]' if ref else selector
                els = drv.find_elements(By.CSS_SELECTOR, css_s)
                if els:
                    drv.execute_script("arguments[0].scrollTop += arguments[1];", els[0], dy)
                    return self.observe()
            drv.execute_script("window.scrollBy(0, arguments[0]);", dy)
            return self.observe()
        if action == "back":
            try:
                drv.back()
            except TimeoutException:
                pass
            return self.observe()
        if action == "forward":
            try:
                drv.forward()
            except TimeoutException:
                pass
            return self.observe()
        if action == "reload":
            try:
                drv.refresh()
            except TimeoutException:
                pass
            return self.observe()
        if action == "wait":
            sec = float(text) if str(text).replace(".", "", 1).isdigit() else 1.5
            time.sleep(min(max(sec, 0.1), 30.0))
            return self.observe()
        if action == "eval":
            if not text:
                raise ValueError("eval action requires JavaScript code in `text`")
            script = text if ("return " in text or ";" in text) else f"return ({text});"
            res = drv.execute_script(script)
            try:
                json.dumps(res)
                return {"result": res, "url": drv.current_url}
            except TypeError:
                return {"result": str(res), "url": drv.current_url}

        if action == "press" and not ref and not selector:
            key_norm = str(text or "ENTER").upper().replace(" ", "")
            if key_norm in {"CONTROL+SHIFT+T", "CTRL+SHIFT+T"}:
                return self.act(action="reopen_closed_tab")
            key_val = getattr(Keys, key_norm, text)
            ActionChains(drv).send_keys(key_val).perform()
            return self.observe()

        css = f'[data-agentos-ref="{ref}"]' if ref else selector
        if not css:
            raise ValueError("Specify selector or ref")
        elements = []
        if ref:
            try:
                mapped = drv.execute_script(
                    "return (window.__agentosRefMap && window.__agentosRefMap[arguments[0]]) || null;",
                    ref,
                )
                if mapped is not None:
                    elements = [mapped]
            except Exception:
                elements = []
        if not elements:
            elements = drv.find_elements(By.CSS_SELECTOR, css)
        if not elements and ref and ref in self._last_ref_meta:
            meta = self._last_ref_meta[ref]
            try:
                recovered = drv.execute_script(
                    r"""
                    const m = arguments[0];
                    if (m.id) {
                      const byId = document.getElementById(m.id);
                      if (byId) return byId;
                    }
                    const cands = Array.from(document.querySelectorAll(m.tag || '*'));
                    for (const el of cands) {
                      const r = el.getClientRects();
                      if (!r || !r.length) continue;
                      const nm = el.getAttribute('aria-label') || el.getAttribute('name') || el.getAttribute('title') || '';
                      const ph = el.placeholder || '';
                      const tx = (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 400);
                      if ((m.name && nm === m.name) || (m.placeholder && ph === m.placeholder) || (m.text && tx === m.text) || (m.href && el.href === m.href)) {
                        return el;
                      }
                    }
                    return null;
                    """,
                    meta,
                )
                if recovered is not None:
                    elements = [recovered]
            except Exception:
                pass
        if not elements:
            raise ValueError(f"selector {css!r} matched 0 elements (call observe again if DOM updated)")
        if index is not None:
            if not -len(elements) <= int(index) < len(elements):
                raise ValueError(f"index {index} out of range for {len(elements)} matched elements")
            element = elements[int(index)]
        elif len(elements) == 1:
            element = elements[0]
        else:
            visible = [el for el in elements if el.is_displayed()]
            if len(visible) == 1:
                element = visible[0]
            else:
                raise ValueError(
                    f"selector {css!r} matched {len(elements)} elements ({len(visible)} visible); "
                    "pass `ref` from observe() or specify `index` (0-based)"
                )

        drv.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", element)

        if action == "click":
            try:
                element.click()
            except TimeoutException:
                try:
                    drv.execute_script("window.stop();")
                except Exception:
                    pass
            except Exception:
                drv.execute_script(
                    "if (typeof arguments[0].click === 'function') { arguments[0].click(); } "
                    "else { arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window})); }",
                    element,
                )
        elif action == "js_click":
            drv.execute_script(
                "if (typeof arguments[0].click === 'function') { arguments[0].click(); } "
                "else { arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window})); }",
                element,
            )
        elif action == "dblclick":
            ActionChains(drv).double_click(element).perform()
        elif action == "rightclick":
            ActionChains(drv).context_click(element).perform()
        elif action == "hover":
            ActionChains(drv).move_to_element(element).perform()
        elif action == "type":
            try:
                element.clear()
                cur_val = element.get_attribute("value") or ""
                if cur_val:
                    element.send_keys(Keys.CONTROL + "a")
                    element.send_keys(Keys.BACKSPACE)
                element.send_keys(text)
            except ElementNotInteractableException:
                drv.execute_script(
                    """
                    const el = arguments[0], val = arguments[1];
                    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set
                      || Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')?.set;
                    if (setter) setter.call(el, val); else el.value = val;
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                    """,
                    element,
                    text,
                )
        elif action == "append":
            element.send_keys(text)
        elif action == "upload":
            fpath = str(Path(text).expanduser().resolve())
            if not Path(fpath).exists():
                raise FileNotFoundError(f"Upload file not found: {fpath}")
            element.send_keys(fpath)
        elif action == "press":
            key_name = str(text or "ENTER").upper()
            key_val = getattr(Keys, key_name, text)
            element.send_keys(key_val)
        elif action == "select":
            sel = Select(element)
            try:
                sel.select_by_visible_text(text)
            except Exception:
                sel.select_by_value(text)
        elif action == "check":
            if not element.is_selected():
                try:
                    element.click()
                except Exception:
                    drv.execute_script("arguments[0].click();", element)
        elif action == "uncheck":
            if element.is_selected():
                try:
                    element.click()
                except Exception:
                    drv.execute_script("arguments[0].click();", element)
        elif action == "text":
            return {"text": element.text or (element.get_attribute("textContent") or "").strip()}
        else:
            raise ValueError(f"Unknown browser action: {action}")
        return self.observe()

    def configure_session(
        self,
        cookies: list[dict[str, Any]] | None = None,
        local_storage: dict[str, str] | None = None,
        clear_cookies: bool = False,
        export_state: bool = False,
    ) -> dict[str, Any]:
        drv = self._ensure_driver()
        if clear_cookies:
            try:
                drv.execute_cdp_cmd("Network.clearBrowserCookies", {})
            except Exception:
                drv.delete_all_cookies()
        if cookies:
            cdp_cookies: list[dict[str, Any]] = []
            for c in cookies:
                if not isinstance(c, dict) or "name" not in c or "value" not in c:
                    continue
                item: dict[str, Any] = {
                    "name": str(c["name"]),
                    "value": str(c["value"]),
                    "path": str(c.get("path") or "/"),
                }
                if c.get("domain"):
                    item["domain"] = str(c["domain"])
                elif c.get("url"):
                    item["url"] = str(c["url"])
                elif drv.current_url.startswith(("http://", "https://")):
                    item["url"] = drv.current_url
                if "httpOnly" in c:
                    item["httpOnly"] = bool(c["httpOnly"])
                if "secure" in c:
                    item["secure"] = bool(c["secure"])
                if c.get("sameSite") in {"Strict", "Lax", "None"}:
                    item["sameSite"] = c["sameSite"]
                exp = c.get("expires") if "expires" in c else c.get("expiry")
                if isinstance(exp, (int, float)) and exp > 0:
                    item["expires"] = float(exp)
                cdp_cookies.append(item)
            if cdp_cookies:
                try:
                    drv.execute_cdp_cmd("Network.setCookies", {"cookies": cdp_cookies})
                except Exception:
                    for c in cookies:
                        try:
                            drv.add_cookie(c)
                        except Exception:
                            pass
        if local_storage:
            for k, v in local_storage.items():
                drv.execute_script("window.localStorage.setItem(arguments[0], arguments[1]);", str(k), str(v))
        if export_state:
            try:
                all_cookies = drv.execute_cdp_cmd("Network.getAllCookies", {}).get("cookies", [])
            except Exception:
                all_cookies = drv.get_cookies()
            try:
                ls = drv.execute_script(
                    "const out={}; for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i); out[k]=localStorage.getItem(k);} return out;"
                )
            except Exception:
                ls = {}
            return {"url": drv.current_url, "cookies": all_cookies, "local_storage": ls}
        try:
            cnt = len(drv.execute_cdp_cmd("Network.getAllCookies", {}).get("cookies", []))
        except Exception:
            cnt = len(drv.get_cookies())
        return {"status": "configured", "url": drv.current_url, "cookie_count": cnt}

    def capture(self, path: str) -> dict[str, Any]:
        drv = self._ensure_driver()
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        drv.save_screenshot(str(out))
        return {"path": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}

    def flush(self) -> dict[str, Any]:
        """Export live cookies/tab state and sync any external profile JSON edits into Chromium."""
        if self.driver is None:
            return {"status": "inactive"}
        ext_patches = self._capture_external_profile_patches()
        if ext_patches:
            saved_tabs: list[tuple[str, dict[str, str], dict[str, str]]] = []
            active_idx = 0
            try:
                all_cookies = self.driver.execute_cdp_cmd("Network.getAllCookies", {}).get("cookies", [])
            except Exception:
                all_cookies = []
            try:
                cur_h = self.driver.current_window_handle
                handles = list(self.driver.window_handles)
                for idx, h in enumerate(handles):
                    self.driver.switch_to.window(h)
                    u_cur = str(self.driver.current_url or "about:blank")
                    ls_cur: dict[str, str] = {}
                    ss_cur: dict[str, str] = {}
                    if u_cur.startswith(("http://", "https://")):
                        try:
                            st_pair = self.driver.execute_script(
                                "const ls={}, ss={};"
                                "try{for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);ls[k]=localStorage.getItem(k);}}catch(_){}"
                                "try{for(let i=0;i<sessionStorage.length;i++){const k=sessionStorage.key(i);ss[k]=sessionStorage.getItem(k);}}catch(_){}"
                                "return {ls, ss};"
                            ) or {}
                            ls_cur = st_pair.get("ls") or {}
                            ss_cur = st_pair.get("ss") or {}
                        except Exception:
                            pass
                    saved_tabs.append((u_cur, ls_cur, ss_cur))
                    if h == cur_h:
                        active_idx = idx
            except Exception:
                saved_tabs = [("about:blank", {}, {})]
            self.close()  # quits Chromium and merges ext_patches onto disk
            drv = self._ensure_driver()
            drv.set_page_load_timeout(12)
            if all_cookies:
                try:
                    drv.execute_cdp_cmd("Network.setCookies", {"cookies": all_cookies})
                except Exception:
                    pass
            for idx, (u, ls_cur, ss_cur) in enumerate(saved_tabs[:6]):
                try:
                    if idx > 0:
                        drv.switch_to.new_window("tab")
                    if u and u != "about:blank":
                        drv.get(u)
                        if (ls_cur or ss_cur) and u.startswith(("http://", "https://")):
                            drv.execute_script(
                                "const ls=arguments[0]||{}, ss=arguments[1]||{};"
                                "try{for(const [k,v] of Object.entries(ls)){localStorage.setItem(k, String(v));}}catch(_){}"
                                "try{for(const [k,v] of Object.entries(ss)){sessionStorage.setItem(k, String(v));}}catch(_){}",
                                ls_cur,
                                ss_cur,
                            )
                            if ss_cur:
                                drv.get(u)
                except Exception:
                    pass
            drv.set_page_load_timeout(28)
            try:
                hs = list(drv.window_handles)
                if 0 <= active_idx < len(hs):
                    drv.switch_to.window(hs[active_idx])
            except Exception:
                pass
        try:
            all_cookies = self.driver.execute_cdp_cmd("Network.getAllCookies", {}).get("cookies", [])
        except Exception:
            all_cookies = []
        return {
            "status": "flushed",
            "cdp_port": self.remote_debugging_port,
            "user_data_dir": str(self.user_data_dir) if self.user_data_dir else None,
            "cookie_count": len(all_cookies),
            "reloaded_external_patches": bool(ext_patches),
        }

    def close(self) -> dict[str, Any]:
        ext_patches = self._capture_external_profile_patches()
        if self._relay is not None:
            self._relay.stop()
            self._relay = None
        if self.driver is not None:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
        if ext_patches:
            self._apply_external_profile_patches(ext_patches)
        return {"status": "closed"}


def serve_daemon(socket_path: str = DEFAULT_SOCKET_PATH) -> int:
    sock_file = Path(socket_path)
    sock_file.parent.mkdir(parents=True, exist_ok=True)
    if sock_file.exists():
        sock_file.unlink()
    session = BrowserSession()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(sock_file))
    os.chmod(sock_file, 0o600)
    server.listen(16)
    server.settimeout(1.0)
    stop_requested = False

    def _on_signal(_signum, _frame):
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    try:
        while not stop_requested:
            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue
            with conn:
                data = b""
                while chunk := conn.recv(65536):
                    data += chunk
                    if b"\n" in data:
                        break
                if not data.strip():
                    continue
                should_stop = False
                try:
                    req = json.loads(data.decode("utf-8"))
                    cmd = req.get("command")
                    params = req.get("params", {})
                    if not isinstance(params, dict):
                        params = {}
                    if cmd == "open":
                        res = session.open(**params)
                    elif cmd in {"observe", "snapshot"}:
                        res = session.observe(**params)
                    elif cmd == "act":
                        res = session.act(**params)
                    elif cmd == "session":
                        res = session.configure_session(**params)
                    elif cmd == "capture":
                        res = session.capture(**params)
                    elif cmd == "flush":
                        res = session.flush()
                    elif cmd == "status":
                        res = session.status(socket_path)
                    elif cmd == "stop":
                        res = session.close()
                        should_stop = True
                    else:
                        raise ValueError(f"Unknown browserd command: {cmd}")
                    reply = {"result": res}
                except Exception as exc:
                    reply = {"error": {"type": type(exc).__name__, "message": str(exc)}}
                try:
                    conn.sendall((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
                except OSError:
                    pass
                if should_stop:
                    break
    finally:
        session.close()
        server.close()
        if sock_file.exists():
            try:
                sock_file.unlink()
            except OSError:
                pass
    return 0


def _try_connect(socket_path: str, timeout: float = 2.0) -> socket.socket | None:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(socket_path)
        return sock
    except OSError:
        sock.close()
        return None


def is_daemon_alive(socket_path: str = DEFAULT_SOCKET_PATH) -> bool:
    sock = _try_connect(socket_path, timeout=0.5)
    if sock is None:
        return False
    sock.close()
    return True


def ensure_daemon(socket_path: str = DEFAULT_SOCKET_PATH, timeout: float = 12.0) -> socket.socket:
    """Connect to the running browserd socket, recovering stale sockets and auto-spawning if needed."""
    sock = _try_connect(socket_path, timeout=1.0)
    if sock is not None:
        return sock

    sock_file = Path(socket_path)
    if sock_file.exists():
        try:
            sock_file.unlink()
        except OSError:
            pass

    server_script = Path(__file__).resolve()
    subprocess.Popen(
        [sys.executable, str(server_script), "--serve", "--socket", socket_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        sock = _try_connect(socket_path, timeout=1.0)
        if sock is not None:
            return sock
        time.sleep(0.05)
    raise RuntimeError(f"Timed out starting zen-browserd on {socket_path}")


def client_call(command: str, params: dict[str, Any] | None = None, socket_path: str | None = None) -> dict[str, Any]:
    target_socket = socket_path or os.environ.get("AGENTOS_BROWSER_SOCKET", DEFAULT_SOCKET_PATH)
    if command in {"stop", "status", "flush"}:
        client = _try_connect(target_socket, timeout=1.0)
        if client is None:
            if command in {"stop", "flush"}:
                return {"status": "not_running"}
            return {
                "alive": False,
                "pid": None,
                "socket_path": target_socket,
                "driver_active": False,
                "cdp_port": None,
                "url": None,
                "title": None,
                "tab_count": 0,
            }
    else:
        client = ensure_daemon(target_socket)

    with client:
        client.settimeout(90.0)
        client.sendall((json.dumps({"command": command, "params": params or {}}) + "\n").encode("utf-8"))
        buf = b""
        while chunk := client.recv(65536):
            buf += chunk
            if b"\n" in buf:
                break
    if not buf.strip():
        raise RuntimeError(f"zen-browserd closed connection unexpectedly during {command!r}")
    reply = json.loads(buf.decode("utf-8"))
    if "error" in reply:
        err = reply["error"]
        err_type = err.get("type", "RuntimeError")
        msg = err.get("message", "Unknown browserd error")
        if err_type == "ValueError":
            raise ValueError(msg)
        raise RuntimeError(f"{err_type}: {msg}")
    return reply["result"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="zen-browserd")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--socket", default=os.environ.get("AGENTOS_BROWSER_SOCKET", DEFAULT_SOCKET_PATH))
    parser.add_argument("--command", default=None)
    parser.add_argument("--params", default="{}")
    args = parser.parse_args(argv)
    if args.serve:
        return serve_daemon(args.socket)
    if args.command:
        res = client_call(args.command, json.loads(args.params), socket_path=args.socket)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    parser.error("Specify --serve or --command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
