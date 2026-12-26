#!/usr/bin/env python3
"""Pure-stdlib Chrome DevTools Protocol (CDP :9222) fallback client for `web://active`.

Provides lightweight DOM observation (`obs`) and UI action execution (`mut`) over raw WebSocket
frames whenever Chromium/Brave runs with `--remote-debugging-port=9222` without a separate daemon.
"""
from __future__ import annotations

import base64
import json
import os
import socket
import struct
import sys
import urllib.parse
import urllib.request


def list_pages(port: int = 9222) -> list[dict]:
    raw = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=3).read().decode("utf-8"))
    return [t for t in raw if t.get("type") == "page"]


def ws_cdp(ws_url: str, method: str, params: dict) -> dict:
    u = urllib.parse.urlparse(ws_url)
    host, port = (u.hostname or "127.0.0.1"), (u.port or 9222)
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    sock = socket.create_connection((host, port), timeout=10.0)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    sock.sendall(
        (
            f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
    )
    hdr = b""
    while b"\r\n\r\n" not in hdr:
        chunk = sock.recv(4096)
        if not chunk:
            raise RuntimeError("CDP handshake closed")
        hdr += chunk
    buf = bytearray(hdr.split(b"\r\n\r\n", 1)[1])
    payload = json.dumps({"id": 1, "method": method, "params": params}).encode("utf-8")
    mask = os.urandom(4)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    n = len(payload)
    if n < 126:
        frame = struct.pack("!BB", 0x81, 0x80 | n) + mask + masked
    elif n < 65536:
        frame = struct.pack("!BBH", 0x81, 0x80 | 126, n) + mask + masked
    else:
        frame = struct.pack("!BBQ", 0x81, 0x80 | 127, n) + mask + masked
    sock.sendall(frame)

    def read_exact(k: int) -> bytes:
        while len(buf) < k:
            chunk = sock.recv(65536)
            if not chunk:
                raise RuntimeError("CDP socket EOF")
            buf.extend(chunk)
        out = bytes(buf[:k])
        del buf[:k]
        return out

    while True:
        b1, b2 = read_exact(2)
        op, is_m, plen = (b1 & 0x0F), bool(b2 & 0x80), (b2 & 0x7F)
        if plen == 126:
            plen = struct.unpack("!H", read_exact(2))[0]
        elif plen == 127:
            plen = struct.unpack("!Q", read_exact(8))[0]
        mk = read_exact(4) if is_m else b""
        data = read_exact(plen)
        if is_m:
            data = bytes(b ^ mk[i % 4] for i, b in enumerate(data))
        if op == 0x1:
            msg = json.loads(data.decode("utf-8", "replace"))
            if msg.get("id") == 1:
                sock.close()
                return msg.get("result", {})


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "obs"
    arg_s = sys.argv[2] if len(sys.argv) > 2 else "{}"
    try:
        op = json.loads(arg_s) if arg_s.strip() else {}
    except Exception:
        op = {}

    pages = list_pages()
    if not pages:
        print(json.dumps({"ok": False, "error": "No open page on 127.0.0.1:9222"}))
        return 1
    idx = min(max(0, int(op.get("tab_index", 0))), len(pages) - 1)
    ws = pages[idx]["webSocketDebuggerUrl"]

    if mode == "obs":
        js = r"""(() => {
          const els = Array.from(document.querySelectorAll('a,button,input,select,textarea,[role="button"],[onclick]'));
          const items = [];
          els.slice(0, 120).forEach((el, i) => {
            el.setAttribute('data-zen-ref', 'el:' + i);
            const r = el.getBoundingClientRect();
            if (r.width > 0 && r.height > 0) {
              items.push({ref: 'el:' + i, tag: el.tagName.toLowerCase(), type: el.type || '', text: (el.innerText || el.value || el.placeholder || el.getAttribute('aria-label') || '').trim().slice(0, 80)});
            }
          });
          return JSON.stringify({url: location.href, title: document.title, text_excerpt: (document.body ? document.body.innerText : '').slice(0, 3500), elements: items});
        })()"""
        r = ws_cdp(ws, "Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True})
        val = ((r.get("result") or {}).get("value")) or "{}"
        out = json.loads(val)
        out["tabs"] = [{"index": i, "title": t.get("title", ""), "url": t.get("url", "")} for i, t in enumerate(pages)]
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    act = str(op.get("action") or op.get("op") or "").lower()
    ref = str(op.get("ref") or op.get("selector") or "")
    txt = str(op.get("text") or op.get("value") or "")
    sel_js = f"document.querySelector('[data-zen-ref={json.dumps(ref)}]') || document.querySelector({json.dumps(ref)})" if ref else "document.activeElement"
    if act in ("open", "goto") or ("url" in op and not act):
        u = str(op.get("url") or txt)
        ws_cdp(ws, "Page.navigate", {"url": u})
        print(json.dumps({"ok": True, "navigated": u}))
    elif act == "eval":
        expr = str(op.get("js") or op.get("expression") or txt or "document.title")
        r = ws_cdp(ws, "Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        print(json.dumps({"ok": True, "result": r}, ensure_ascii=False)[:10000])
    elif act in ("click", "js_click"):
        js = f"(() => {{ const e = {sel_js}; if (!e) return 'NOT_FOUND'; e.scrollIntoView({{block:'center'}}); e.click(); return 'CLICKED:' + e.tagName; }})()"
        r = ws_cdp(ws, "Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True})
        print(json.dumps({"ok": True, "result": r}, ensure_ascii=False))
    elif act in ("type", "fill"):
        js = f"""(() => {{
          const e = {sel_js}; if (!e) return 'NOT_FOUND';
          e.focus();
          const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set
                      || Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')?.set;
          if (setter) setter.call(e, {json.dumps(txt)}); else e.value = {json.dumps(txt)};
          e.dispatchEvent(new Event('input', {{bubbles: true}}));
          e.dispatchEvent(new Event('change', {{bubbles: true}}));
          return 'TYPED';
        }})()"""
        r = ws_cdp(ws, "Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True})
        print(json.dumps({"ok": True, "result": r}, ensure_ascii=False))
    elif act == "select":
        js = f"""(() => {{
          const e = {sel_js}; if (!e) return 'NOT_FOUND';
          const opt = Array.from(e.options || []).find(o => o.value === {json.dumps(txt)} || o.text.trim() === {json.dumps(txt)});
          e.value = opt ? opt.value : {json.dumps(txt)};
          e.dispatchEvent(new Event('change', {{bubbles: true}}));
          return 'SELECTED:' + e.value;
        }})()"""
        r = ws_cdp(ws, "Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True})
        print(json.dumps({"ok": True, "result": r}, ensure_ascii=False))
    elif act == "flush":
        print(json.dumps({"ok": True, "flushed": True}))
    else:
        print(json.dumps({"ok": False, "error": f"Unsupported CDP fallback action: {act}"}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
