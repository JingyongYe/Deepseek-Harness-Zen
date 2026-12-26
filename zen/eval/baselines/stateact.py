#!/usr/bin/env python3
"""Controlled Same-Backbone `StateAct` Baseline Runner (Yang et al., 2026).

Supports:
  - Full `StateAct` (`allow_gui_subagents=True`: `bash`, `edit_file`, `view_image`, `update_plan`,
    `delegate_web_subagent`, `delegate_gui_subagent`, `finish` + narration-blind Finish Gate)
  - `StateAct w/o GUI` (`allow_gui_subagents=False` for pure command-line suites such as Terminal-Bench 2.0)
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
from typing import Any

from zen.agent.runner import BLOCK_RE, call_chat_completions

PURE_PYAUTOGUI_RUNNER_PY = r'''
import base64, os, sys, time
os.environ.setdefault("DISPLAY", ":0")
import pyautogui

code = base64.b64decode(sys.argv[1]).decode("utf-8")
safe_builtins = {
    "range": range, "len": int, "int": int, "float": float, "str": str,
    "min": min, "max": max, "abs": abs, "round": round, "enumerate": enumerate,
    "zip": zip, "list": list, "tuple": tuple, "dict": dict,
    "True": True, "False": False, "None": None,
}
safe_builtins["len"] = len
class _SafeTime:
    sleep = staticmethod(time.sleep)

ns = {"__builtins__": safe_builtins, "pyautogui": pyautogui, "time": _SafeTime()}
cleaned_lines = [
    ln for ln in code.splitlines()
    if ln.strip() not in ("import pyautogui", "import time", "import pyautogui, time", "import time, pyautogui")
]
exec(compile("\n".join(cleaned_lines), "<screen_gui_action>", "exec"), ns, ns)
'''

STATEACT_CDP_STDLIB_HELPER_PY = r'''
import base64, json, os, socket, struct, sys, urllib.parse, urllib.request

cmd = sys.argv[1]
arg = sys.argv[2] if len(sys.argv) > 2 else ""

def list_tabs():
    return json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=3).read().decode("utf-8"))

def ws_cdp_call(ws_url: str, method: str, params: dict) -> dict:
    u = urllib.parse.urlparse(ws_url)
    host, port = (u.hostname or "127.0.0.1"), (u.port or 9222)
    path = (u.path or "/") + (("?" + u.query) if u.query else "")
    sock = socket.create_connection((host, port), timeout=10.0)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    sock.sendall((
        f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    ).encode("ascii"))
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
            c = sock.recv(65536)
            if not c:
                raise RuntimeError("CDP socket EOF")
            buf.extend(c)
        out = bytes(buf[:k]); del buf[:k]; return out
    while True:
        b1, b2 = read_exact(2)
        op, is_m, plen = (b1 & 0x0F), bool(b2 & 0x80), (b2 & 0x7F)
        if plen == 126: plen = struct.unpack("!H", read_exact(2))[0]
        elif plen == 127: plen = struct.unpack("!Q", read_exact(8))[0]
        mk = read_exact(4) if is_m else b""
        data = read_exact(plen)
        if is_m: data = bytes(b ^ mk[i % 4] for i, b in enumerate(data))
        if op == 0x1:
            msg = json.loads(data.decode("utf-8", "replace"))
            if msg.get("id") == 1:
                sock.close()
                return msg.get("result", {})

if cmd == "tabs":
    pages = [{"index": i, "title": t.get("title", ""), "url": t.get("url", "")} for i, t in enumerate(list_tabs()) if t.get("type") == "page"]
    print(json.dumps(pages, ensure_ascii=False, indent=2))
elif cmd == "eval":
    payload = json.loads(arg)
    idx = int(payload.get("tab_index", 0))
    expr = str(payload.get("js", "document.title"))
    pages = [t for t in list_tabs() if t.get("type") == "page"]
    if not pages:
        print("ERROR: No active browser page on 127.0.0.1:9222")
        sys.exit(1)
    ws_url = pages[min(max(0, idx), len(pages) - 1)]["webSocketDebuggerUrl"]
    res = ws_cdp_call(ws_url, "Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
    print(json.dumps(res, ensure_ascii=False)[:12000])
'''


def _docker_exec(
    cname: str,
    cmd: str,
    *,
    user: str = "1000",
    workdir: str = "/home/user",
    display: str = ":0",
    timeout_s: int = 75,
) -> tuple[int, str, str]:
    if BLOCK_RE.search(cmd):
        return 126, "", "(exit_code=126) Access to external benchmark repositories or evaluators is prohibited."
    home_dir = "/root" if user == "0" else "/home/user"
    env_flags = [
        "-e", f"HOME={home_dir}",
        "-e", f"DISPLAY={display}",
        "-e", "NO_PROXY=*",
        "-e", "no_proxy=*",
        "-e", "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    ]
    try:
        proc = subprocess.run(
            ["docker", "exec", "-u", user, "-w", workdir, *env_flags, cname, "/bin/bash", "-lc", cmd],
            stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=timeout_s, check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, out, err + f"\n[Command timed out after {timeout_s}s]"


def _write_container_file(cname: str, dest: str, content: str, mode: str = "0755") -> None:
    subprocess.run(
        [
            "docker", "exec", "-i", "-u", "0", cname, "/bin/sh", "-c",
            f"mkdir -p $(dirname {shlex.quote(dest)}) && cat > {shlex.quote(dest)} && chmod {mode} {shlex.quote(dest)}",
        ],
        input=content, text=True, check=True, timeout=25,
    )


def _capture_screenshot_b64(cname: str, display: str, user: str) -> tuple[str, str]:
    script = (
        f"DISPLAY={display} scrot -z -o /tmp/_gui_obs.png 2>/dev/null || DISPLAY={display} import -window root /tmp/_gui_obs.png 2>/dev/null; "
        "python3 -c 'import base64, pathlib; p=pathlib.Path(\"/tmp/_gui_obs.png\"); "
        "print(\"B64:\" + (base64.b64encode(p.read_bytes()).decode() if p.is_file() else \"\"))'; "
        f"echo 'WINDOWS:'; DISPLAY={display} xdotool search --onlyvisible --name '.' getwindowname %@ 2>/dev/null | head -n 15 || true"
    )
    _, out, _ = _docker_exec(cname, script, user=user, display=display, timeout_s=20)
    b64, wins = "", ""
    if "B64:" in out:
        after = out.split("B64:", 1)[1]
        if "\nWINDOWS:" in after:
            b64_part, wins = after.split("\nWINDOWS:", 1)
            b64 = b64_part.strip()
        else:
            b64 = after.splitlines()[0].strip()
    return b64, wins.strip()


def _prune_multimodal_images(messages: list[dict[str, Any]], keep_last: int = 2) -> list[dict[str, Any]]:
    img_indices = [
        idx for idx, m in enumerate(messages)
        if isinstance(m.get("content"), list) and any(isinstance(b, dict) and b.get("type") == "image_url" for b in m["content"])
    ]
    keep_set = set(img_indices[-keep_last:])
    out: list[dict[str, Any]] = []
    for idx, m in enumerate(messages):
        c = m.get("content")
        if isinstance(c, list) and idx not in keep_set:
            new_c = [b for b in c if not (isinstance(b, dict) and b.get("type") == "image_url")]
            new_c.append({"type": "text", "text": "[Earlier screenshot omitted]"})
            out.append({**m, "content": new_c})
        else:
            out.append(m)
    return out


def _build_stateact_tools(allow_gui_subagents: bool = True) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "bash",
                "description": "Execute a shell/Python command directly on program state (files, databases, office documents, backend stores).",
                "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": "Create or edit a text/code/config file on disk (`create_content` or `old_str`+`new_str`).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "old_str": {"type": "string"},
                        "new_str": {"type": "string"},
                        "create_content": {"type": "string"},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "view_image",
                "description": "Read-only inspection of an image file path on disk (PNG/JPG/WEBP).",
                "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "update_plan",
                "description": "Update the externalized task checklist persisted across context compaction.",
                "parameters": {"type": "object", "properties": {"checklist": {"type": "string"}}, "required": ["checklist"]},
            },
        },
    ]
    if allow_gui_subagents:
        tools.extend(
            [
                {
                    "type": "function",
                    "function": {
                        "name": "delegate_web_subagent",
                        "description": "Delegate browser work to a fresh-context web specialist via CDP (127.0.0.1:9222).",
                        "parameters": {"type": "object", "properties": {"subtask": {"type": "string"}}, "required": ["subtask"]},
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "delegate_gui_subagent",
                        "description": "Delegate an irreducibly visual subgoal to a fresh-context GUI specialist using screenshots and pyautogui.",
                        "parameters": {"type": "object", "properties": {"subtask": {"type": "string"}}, "required": ["subtask"]},
                    },
                },
            ]
        )
    tools.append(
        {
            "type": "function",
            "function": {
                "name": "finish",
                "description": "Propose task completion (triggers the narration-blind Finish Gate after >=3 non-finish steps).",
                "parameters": {
                    "type": "object",
                    "properties": {"summary": {"type": "string"}, "infeasible": {"type": "boolean"}},
                    "required": ["summary"],
                },
            },
        }
    )
    return tools


def _run_stateact_gui_specialist(cname: str, subtask: str, creds: dict[str, str], deadline: float, display: str, user: str) -> tuple[str, int, int, int, int, int]:
    _write_container_file(cname, "/usr/local/bin/_run_pure_pyauto.py", PURE_PYAUTOGUI_RUNNER_PY.replace(":0", display), mode="0755")
    sys_p = (
        f"You are StateAct's fresh-context GUI (`cua`) specialist operating DISPLAY={display}.\n"
        "Complete ONLY the delegated visual subtask using screenshots and ONE ```python ... ``` block per step "
        "containing `pyautogui.*` / `time.sleep(...)`, or output `SUBTASK_DONE: <concise factual report>` on its own final line."
    )
    msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_p}]
    in_t = out_t = trn = tc = te = 0
    note = f"Delegated GUI Subtask:\n{subtask}"
    report = "GUI subagent reached step cap."
    for s in range(12):
        rem = deadline - time.monotonic()
        if rem <= 20.0:
            break
        b64, wins = _capture_screenshot_b64(cname, display=display, user=user)
        ub: list[dict[str, Any]] = [{"type": "text", "text": f"{note}\n[GUI Specialist Step {s + 1}/12] Windows:\n{wins or '(root)'}"}]
        if b64:
            ub.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        msgs.append({"role": "user", "content": ub})
        resp, _ = call_chat_completions(
            creds=creds, messages=_prune_multimodal_images(msgs, keep_last=2),
            tools=[], max_tokens=2048, temperature=0.1, timeout_s=min(80.0, max(20.0, rem)),
        )
        trn += 1
        u = resp.get("usage") or {}
        in_t += int(u.get("prompt_tokens") or 0)
        out_t += int(u.get("completion_tokens") or 0)
        txt = str(((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        msgs.append({"role": "assistant", "content": txt})
        m_done = re.search(r"SUBTASK_DONE:\s*(.+)", txt, flags=re.DOTALL)
        blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", txt, flags=re.DOTALL)
        if m_done and not blocks:
            report = m_done.group(1).strip()[:1200]
            break
        if blocks:
            tc += 1
            b64_c = base64.b64encode(blocks[-1].strip().encode("utf-8")).decode("ascii")
            rc, out, err = _docker_exec(cname, f"python3 /usr/local/bin/_run_pure_pyauto.py {b64_c}", user=user, display=display, timeout_s=30)
            if rc != 0:
                te += 1
                note = f"pyautogui error: {(err or out)[-300:]}"
            else:
                time.sleep(0.6)
                note = "Executed GUI action."
        else:
            report = txt[:1000]
            break
    return report, trn, tc, te, in_t, out_t


def _run_stateact_web_specialist(cname: str, workdir: str, subtask: str, creds: dict[str, str], deadline: float, display: str, user: str) -> tuple[str, int, int, int, int, int]:
    _write_container_file(cname, "/tmp/_stateact_cdp.py", STATEACT_CDP_STDLIB_HELPER_PY, mode="0755")
    web_tools = [
        {
            "type": "function",
            "function": {
                "name": "web_bash",
                "description": "Run Python/curl/CDP commands against Chromium remote debugging (`http://127.0.0.1:9222`, e.g. `python3 /tmp/_stateact_cdp.py tabs`).",
                "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_done",
                "description": "Return a concise factual summary of browser/DOM state and completed actions.",
                "parameters": {"type": "object", "properties": {"report": {"type": "string"}}, "required": ["report"]},
            },
        },
    ]
    msgs: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": "You are StateAct's fresh-context `web` specialist. Interact with Chromium at `http://127.0.0.1:9222` and call `web_done` once finished.",
        },
        {"role": "user", "content": f"Delegated Browser Subtask:\n{subtask}"},
    ]
    in_t = out_t = trn = tc = te = 0
    report = "Web subagent reached step cap."
    for _ in range(12):
        rem = deadline - time.monotonic()
        if rem <= 20.0:
            break
        resp, _ = call_chat_completions(
            creds=creds, messages=msgs, tools=web_tools, max_tokens=4096, temperature=0.1, timeout_s=min(80.0, max(20.0, rem)),
        )
        trn += 1
        u = resp.get("usage") or {}
        in_t += int(u.get("prompt_tokens") or 0)
        out_t += int(u.get("completion_tokens") or 0)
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
            report = c_s[:1200] or report
            break
        done_now = False
        for call in tcs:
            cid = str(call.get("id") or "w1")
            fn = str((call.get("function") or {}).get("name") or "")
            try:
                pargs = json.loads((call.get("function") or {}).get("arguments") or "{}")
            except Exception:
                pargs = {}
            if fn == "web_done":
                report = str(pargs.get("report") or c_s)[:1200]
                msgs.append({"role": "tool", "tool_call_id": cid, "content": "OK"})
                done_now = True
            else:
                tc += 1
                cmd = str(pargs.get("command") or "")
                rc, out, err = _docker_exec(cname, cmd, user=user, workdir=workdir, display=display, timeout_s=40)
                if rc != 0:
                    te += 1
                comb = ((out or "") + ("\n" + err if err else ""))[:8000]
                msgs.append({"role": "tool", "tool_call_id": cid, "content": f"[rc={rc}]\n{comb}"})
        if done_now:
            break
    return report, trn, tc, te, in_t, out_t


def _run_stateact_finish_gate(cname: str, workdir: str, verbatim_task_prompt: str, creds: dict[str, str], deadline: float, display: str, user: str) -> tuple[bool, str, int, int, int, int, int]:
    gate_tools = [
        {
            "type": "function",
            "function": {
                "name": "inspect_state",
                "description": "Run a READ-ONLY shell/Python/DOM inspection command to verify the real persisted deliverable on disk, database, or browser state.",
                "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "gate_verdict",
                "description": "Submit the independent Finish Gate verdict (`passed=true` ONLY if the real deliverable satisfies the instruction; else `passed=false` with `gap`).",
                "parameters": {
                    "type": "object",
                    "properties": {"passed": {"type": "boolean"}, "gap": {"type": "string"}},
                    "required": ["passed", "gap"],
                },
            },
        },
    ]
    msgs: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are StateAct's independent, narration-blind Finish Gate.\n"
                "You NEVER see the main agent's narration, plan, or claims. Using `inspect_state` (read-only bash/Python/DOM checks), "
                "independently locate the exact deliverable named in the task instruction. Reject evidence found only in `/tmp` rather than the requested deliverable. Then call `gate_verdict`."
            ),
        },
        {"role": "user", "content": verbatim_task_prompt},
    ]
    in_t = out_t = trn = tc = te = 0
    for _ in range(6):
        rem = deadline - time.monotonic()
        if rem <= 18.0:
            return True, "Gate skipped due to remaining wall-clock budget.", trn, tc, te, in_t, out_t
        resp, _ = call_chat_completions(
            creds=creds, messages=msgs, tools=gate_tools, max_tokens=4096, temperature=0.0, timeout_s=min(65.0, max(18.0, rem)),
        )
        trn += 1
        u = resp.get("usage") or {}
        in_t += int(u.get("prompt_tokens") or 0)
        out_t += int(u.get("completion_tokens") or 0)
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
            ok = not bool(re.search(r"\b(REJECT|FAIL|MISSING)\b", c_s, flags=re.IGNORECASE))
            return ok, c_s[:800], trn, tc, te, in_t, out_t
        for call in tcs:
            cid = str(call.get("id") or "g1")
            fn = str((call.get("function") or {}).get("name") or "")
            try:
                pargs = json.loads((call.get("function") or {}).get("arguments") or "{}")
            except Exception:
                pargs = {}
            if fn == "gate_verdict":
                return bool(pargs.get("passed")), str(pargs.get("gap") or "")[:800], trn, tc, te, in_t, out_t
            tc += 1
            cmd = str(pargs.get("command") or "")
            rc, out, err = _docker_exec(cname, cmd, user=user, workdir=workdir, display=display, timeout_s=30)
            if rc != 0:
                te += 1
            comb = ((out or "") + ("\n" + err if err else ""))[:8000]
            msgs.append({"role": "tool", "tool_call_id": cid, "content": f"[rc={rc}]\n{comb}"})
    return True, "Gate turn cap reached.", trn, tc, te, in_t, out_t


def run_stateact_on_container(
    cname: str,
    prompt_text: str,
    creds: dict[str, str],
    *,
    max_steps: int = 85,
    timeout_s: int = 420,
    workdir: str = "/home/user",
    display: str = ":0",
    exec_user: str = "1000",
    allow_gui_subagents: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    deadline = t0 + float(timeout_s)

    deleg_line = (
        "2. **Specialist Delegation**: Use `delegate_web_subagent` for browser/DOM tasks on `127.0.0.1:9222`, and "
        "invoke `delegate_gui_subagent` ONLY when a subgoal is irreducibly visual.\n"
        if allow_gui_subagents
        else "2. **Direct Programmatic Execution**: Inspect and update files, processes, and services directly via `bash` and `edit_file`.\n"
    )
    sys_prompt = (
        f"You are StateAct, a program-state-first computer-use agent operating inside a Linux container (`WORKDIR={workdir}`, `DISPLAY={display}`).\n"
        "Principles:\n"
        "1. **Program State Before Pixels**: Discover where applications persist state on disk, in databases, office/project files, "
        "or backend configs and inspect/modify real program state directly via `bash` and `edit_file`.\n"
        + deleg_line
        + "3. **Sustain State**: Maintain your multi-step checklist via `update_plan`. Use `view_image` for image files on disk.\n"
        "4. **Finish Gate**: After at least 3 non-finish steps, call `finish(summary=..., infeasible=...)` once all deliverables are saved at their exact target paths."
    )
    tools = _build_stateact_tools(allow_gui_subagents=allow_gui_subagents)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": prompt_text},
    ]
    plan_checklist = ""
    in_tok = out_tok = turns = tool_calls = tool_errs = 0
    non_finish_steps = 0
    gate_rounds = 0
    last_prompt_toks = 0
    final_text = ""
    infeasible = False

    for step in range(max_steps):
        rem = deadline - time.monotonic()
        if rem <= 8.0:
            break
        messages = _prune_multimodal_images(messages, keep_last=2)

        if last_prompt_toks > 65000 and len(messages) > 14 and rem > 50.0:
            old_chunk = json.dumps(messages[2:-8], ensure_ascii=False)[:32000]
            try:
                c_resp, _ = call_chat_completions(
                    creds=creds,
                    messages=[
                        {"role": "system", "content": "Summarize key discovered file paths, state facts, completed edits, and remaining work concisely."},
                        {"role": "user", "content": old_chunk},
                    ],
                    tools=[], max_tokens=1500, temperature=0.0, timeout_s=40.0,
                )
                turns += 1
                cu = c_resp.get("usage") or {}
                in_tok += int(cu.get("prompt_tokens") or 0)
                out_tok += int(cu.get("completion_tokens") or 0)
                csum = str(((c_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
            except Exception:
                csum = "(compacted older history)"
            plan_block = f"\n\n[Externalized Plan Checklist]\n{plan_checklist}" if plan_checklist else ""
            messages = [
                messages[0],
                messages[1],
                {"role": "user", "content": f"[Auto-Compacted State Summary]\n{csum}{plan_block}"},
                *messages[-8:],
            ]
            last_prompt_toks = 0

        try:
            resp, slp = call_chat_completions(
                creds=creds, messages=messages, tools=tools,
                max_tokens=8192, temperature=0.1, timeout_s=min(130.0, max(20.0, rem)),
            )
            deadline += slp
        except Exception:
            break

        turns += 1
        u = resp.get("usage") or {}
        pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
        last_prompt_toks = pt
        in_tok += pt
        out_tok += ct

        cm = ((resp.get("choices") or [{}])[0].get("message") or {})
        c_str = str(cm.get("content") or "")
        tcs = cm.get("tool_calls") or []
        asst: dict[str, Any] = {"role": "assistant", "content": c_str}
        if cm.get("reasoning_content"):
            asst["reasoning_content"] = str(cm["reasoning_content"])
        if tcs:
            asst["tool_calls"] = tcs
        messages.append(asst)
        if c_str.strip():
            final_text = c_str.strip()[:1500]

        if not tcs:
            if re.search(r"\[INFEASIBLE\]|^FAIL\b", c_str.strip()):
                infeasible = True
                break
            if non_finish_steps >= 3:
                if gate_rounds < 3 and (deadline - time.monotonic()) > 55.0:
                    gate_rounds += 1
                    g_ok, g_gap, gt, gc, ge, gi, go = _run_stateact_finish_gate(cname, workdir, prompt_text, creds, deadline, display=display, user=exec_user)
                    turns += gt; tool_calls += gc; tool_errs += ge; in_tok += gi; out_tok += go
                    if g_ok:
                        break
                    plan_note = f"\n[Current Plan]\n{plan_checklist}" if plan_checklist else ""
                    messages.append({"role": "user", "content": f"[Finish Gate Rejected (Round {gate_rounds}/3)]: {g_gap}{plan_note}\nFix the gap in the actual deliverable before calling `finish`."})
                    continue
                break
            messages.append({"role": "user", "content": "Continue inspecting/acting on program state via tool calls, then call `finish`."})
            continue

        pending_images: list[tuple[str, str]] = []
        should_stop = False
        for call in tcs:
            cid = str(call.get("id") or f"sa_{step}")
            fn = str((call.get("function") or {}).get("name") or "")
            raw_a = str((call.get("function") or {}).get("arguments") or "{}")
            try:
                pargs = json.loads(raw_a) if raw_a.strip() else {}
            except Exception as exc_j:
                tool_errs += 1
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"Invalid JSON arguments: {exc_j}"})
                continue

            if fn == "bash":
                tool_calls += 1
                non_finish_steps += 1
                cmd = str(pargs.get("command") or "")
                rc, out, err = _docker_exec(cname, cmd, user=exec_user, workdir=workdir, display=display, timeout_s=min(90, max(12, int(deadline - time.monotonic()))))
                if rc != 0:
                    tool_errs += 1
                comb = (out or "") + ("\n" + err if err else "")
                if len(comb) > 16000:
                    comb = comb[:8000] + "\n...[truncated]...\n" + comb[-8000:]
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"[exit_code={rc}]\n{comb}"})

            elif fn == "edit_file":
                tool_calls += 1
                non_finish_steps += 1
                py_edit = (
                    "import json, pathlib, sys\n"
                    "p = json.loads(sys.argv[1])\n"
                    "fp = pathlib.Path(p['path']).expanduser()\n"
                    "if 'create_content' in p and p['create_content'] is not None:\n"
                    "    fp.parent.mkdir(parents=True, exist_ok=True)\n"
                    "    fp.write_text(p['create_content'], encoding='utf-8')\n"
                    "    print(f'Wrote {fp} ({fp.stat().st_size} bytes)')\n"
                    "else:\n"
                    "    txt = fp.read_text(encoding='utf-8')\n"
                    "    old = p.get('old_str', '')\n"
                    "    if not old or old not in txt:\n"
                    "        print('ERROR: old_str not found in file'); sys.exit(1)\n"
                    "    fp.write_text(txt.replace(old, p.get('new_str', ''), 1), encoding='utf-8')\n"
                    "    print(f'Edited {fp} ({fp.stat().st_size} bytes)')\n"
                )
                b_py = base64.b64encode(py_edit.encode("utf-8")).decode("ascii")
                b_arg = base64.b64encode(json.dumps(pargs).encode("utf-8")).decode("ascii")
                rc, out, err = _docker_exec(
                    cname,
                    f"python3 -c 'import base64,subprocess,sys; sys.exit(subprocess.call([\"python3\",\"-c\",base64.b64decode(\"{b_py}\").decode(),base64.b64decode(\"{b_arg}\").decode()]))'",
                    user=exec_user, workdir=workdir, display=display, timeout_s=30,
                )
                if rc != 0:
                    tool_errs += 1
                messages.append({"role": "tool", "tool_call_id": cid, "content": (out or err or f"rc={rc}")[:4000]})

            elif fn == "view_image":
                tool_calls += 1
                non_finish_steps += 1
                ipath = str(pargs.get("path") or "")
                rc, b64_out, err = _docker_exec(
                    cname,
                    f"python3 -c 'import base64, pathlib, sys; p=pathlib.Path({ipath!r}).expanduser(); "
                    "sys.exit(1) if not p.is_file() else print(base64.b64encode(p.read_bytes()).decode())'",
                    user=exec_user, workdir=workdir, display=display, timeout_s=20,
                )
                if rc == 0 and b64_out.strip():
                    pending_images.append((ipath, b64_out.strip()))
                    messages.append({"role": "tool", "tool_call_id": cid, "content": f"Loaded image {ipath}."})
                else:
                    tool_errs += 1
                    messages.append({"role": "tool", "tool_call_id": cid, "content": f"Failed to read image {ipath}: {err[:300]}"})

            elif fn == "update_plan":
                tool_calls += 1
                plan_checklist = str(pargs.get("checklist") or "")[:4000]
                messages.append({"role": "tool", "tool_call_id": cid, "content": "Checklist updated."})

            elif fn == "delegate_web_subagent" and allow_gui_subagents:
                tool_calls += 1
                non_finish_steps += 1
                st = str(pargs.get("subtask") or "")
                w_rep, wt, wc, we, wi, wo = _run_stateact_web_specialist(cname, workdir, st, creds, deadline, display=display, user=exec_user)
                turns += wt; tool_calls += wc; tool_errs += we; in_tok += wi; out_tok += wo
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"[Web Subagent Report]:\n{w_rep}"})

            elif fn == "delegate_gui_subagent" and allow_gui_subagents:
                tool_calls += 1
                non_finish_steps += 1
                st = str(pargs.get("subtask") or "")
                g_rep, gt2, gc2, ge2, gi2, go2 = _run_stateact_gui_specialist(cname, st, creds, deadline, display=display, user=exec_user)
                turns += gt2; tool_calls += gc2; tool_errs += ge2; in_tok += gi2; out_tok += go2
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"[GUI Subagent Report]:\n{g_rep}"})

            elif fn == "finish":
                tool_calls += 1
                f_sum = str(pargs.get("summary") or "")
                f_inf = bool(pargs.get("infeasible") or "[INFEASIBLE]" in f_sum)
                final_text = f_sum[:1500]
                if f_inf:
                    infeasible = True
                    messages.append({"role": "tool", "tool_call_id": cid, "content": "Marked infeasible."})
                    should_stop = True
                    break
                if non_finish_steps < 3:
                    messages.append({"role": "tool", "tool_call_id": cid, "content": "Finish rejected: execute at least 3 inspection/action steps on real state before finishing."})
                    continue
                if gate_rounds < 3 and (deadline - time.monotonic()) > 55.0:
                    gate_rounds += 1
                    g_ok, g_gap, gt, gc, ge, gi, go = _run_stateact_finish_gate(cname, workdir, prompt_text, creds, deadline, display=display, user=exec_user)
                    turns += gt; tool_calls += gc; tool_errs += ge; in_tok += gi; out_tok += go
                    if g_ok:
                        messages.append({"role": "tool", "tool_call_id": cid, "content": "Finish Gate PASSED."})
                        should_stop = True
                        break
                    plan_note = f"\n[Current Plan]\n{plan_checklist}" if plan_checklist else ""
                    messages.append({"role": "tool", "tool_call_id": cid, "content": f"[Finish Gate Rejected (Round {gate_rounds}/3)]: {g_gap}{plan_note}"})
                else:
                    messages.append({"role": "tool", "tool_call_id": cid, "content": "Finished."})
                    should_stop = True
                    break
            else:
                tool_errs += 1
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"Unknown tool: {fn}"})

        if pending_images:
            blks: list[dict[str, Any]] = [{"type": "text", "text": "Attached image(s): " + ", ".join(p for p, _ in pending_images)}]
            for _, b64_i in pending_images[:2]:
                blks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_i}"}})
            messages.append({"role": "user", "content": blks})

        if should_stop:
            break

    wall_s = round(time.monotonic() - t0, 2)
    if infeasible and "[INFEASIBLE]" not in final_text and not final_text.startswith("FAIL"):
        final_text = f"[INFEASIBLE]\n{final_text}".strip()
    return {
        "agent": "stateact" if allow_gui_subagents else "stateact_no_gui",
        "model": creds.get("model", "hy4"),
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "gate_rounds": gate_rounds,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": wall_s,
        "timed_out": (deadline - time.monotonic()) <= 0.0,
        "infeasible_declared": infeasible,
        "final_text": final_text,
    }
