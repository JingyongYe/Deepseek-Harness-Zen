#!/usr/bin/env python3
"""Strict Ceteris-Paribus, Decontaminated Same-Backbone (HY4) Benchmark & Ablation Runner.

Methodological guarantees:
  1. 100% Container Decontamination for Vanilla Baselines: Physically deletes all
     `/opt/agentos`, `/opt/zen-root`, `/usr/lib/agentos`, `/usr/share/agentos`, `/var/lib/agentos`,
     `/os`, `/usr/local/bin/{agentos,os,zen*}`, and skill directories before Turn 1, verified by
     an automated pre-flight assertion (`DECONTAMINATION_VERIFIED`).
  2. True Screen-GUI Sandbox for `osworld_screen_hy4`: Evaluates `pyautogui` calls inside a
     restricted namespace (`pyautogui` + `time.sleep` only), preventing hidden Python file/shell hacking.
  3. Un-throttled `os_symphony_s3_hy4`: Single-call inline visual reflection + OCR/Vision Grounder +
     12-step `CodeAgent` under the exact same episode timeout as all other agents.
  4. Symmetric Infeasibility Wiring: Sets `declared_infeasible` identically across all agents
     for both `judge_osworld_task` and `run_isolated_v2_judge`.
  5. Unbiased Systematic Suites & Strict Equal Budgets (`K=1`, fixed `HY4`, identical `timeout_s` and `max_steps`):
     - `osworld_v50`     : First 5 eligible tasks in official catalog order x 10 official domains = 50 tasks
     - `osworld_v2_sys36`: Exact 1-in-3 systematic sample `003, 006, ..., 108` (`tid % 3 == 0`) = 36 tasks
     - `osworld_v2_all`  : All 108 official tasks of OSWorld 2.0
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import hashlib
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
from types import SimpleNamespace
from typing import Any
import uuid

from jinja2 import Template
import yaml

REPO_ROOT = Path("/apdcephfs_qyqx/share_304944189/louisyuzhao/buddy1/konyye/AgenticOS")
ZEN_REPO = REPO_ROOT / "DeepseekHarnessZen"
BENCH_REPO = REPO_ROOT / "benchmarks"
TASK_DIR = REPO_ROOT / "timeline-task" / "1210-benchmark"
SCRIPTS_DIR = TASK_DIR / "scripts"
SOTA_REPOS = TASK_DIR / ".sota_repos"
CLEAN_RUNS_ROOT = TASK_DIR / "runs_clean_v2"

for p in (SCRIPTS_DIR, ZEN_REPO, BENCH_REPO, BENCH_REPO / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ["ZEN_BLOCKED_CMD_REGEX"] = (
    r"(?i)(osworld-v2|desktop_env/evaluators|evaluation_examples/|task_class/task_)"
)

from run_sota_agents_hy4 import (  # noqa: E402
    ASK_USER_HELPER_PY,
    IPYTHON_SERVER_PY,
    PYAUTOGUI_SHIM_PY,
    ZEN_OUTER_DOC,
    _build_openhands_tools,
    _capture_screenshot_b64,
    _docker_exec,
    _ground_ui_element_hy4,
    _materialize_visual_windows,
    _prune_multimodal_images,
    _run_symphony_code_subagent,
    _start_x11_desktop_in_container,
    _write_container_file,
    cleanup_env,
    run_external_cli_harness,
    update_suite_summary,
)

import zen.agent.ensemble as zen_ensemble  # noqa: E402
import zen.agent.runner as zen_runner  # noqa: E402
from zen.agent.ensemble import select_and_repair_best_candidate  # noqa: E402
from zen.agent.recon import run_pre_exit_watcher  # noqa: E402
from zen.agent.runner import call_chat_completions  # noqa: E402
from zen.eval.run_zen_osworld import (  # noqa: E402
    _SETUP_AST_LOCK,
    _build_public_prompt as build_zen_public_prompt,
    _extract_v2_user_simulator_cfg,
    _make_stateful_user_sim_responder,
    resolve_image_id,
    run_task_episode as run_zen_multicandidate_episode,
)

from adapters.osworld.adapter import load_osworld_369_catalog, setup_osworld_task_in_container  # noqa: E402
from adapters.osworld_v2.adapter import (  # noqa: E402
    GUI_BOUND_TASKS as V2_GUI_BOUND_TASKS,
    load_v2_task_metadata,
    setup_task_in_container as setup_v2_task,
)
from harnesses.user_simulator_server import HostUserSimulatorServer  # noqa: E402
from judges.osworld.judge import judge_osworld_task  # noqa: E402
from judges.osworld_v2.judge import WEB_APP_HOSTNAMES, export_actor_paths, run_isolated_v2_judge  # noqa: E402
from scripts.benchmarks.run_benchmark import resolve_gateway_credentials  # noqa: E402

NODE_REAL = Path("/root/node-v24-disk")
CODEX_REAL = Path("/root/.codex/packages/standalone/releases/0.163.0-x86_64-unknown-linux-musl/bin/codex")
CLAUDE_REAL = Path("/root/claude-code-locked-disk")
MINISWE_YAML = SOTA_REPOS / "mini-swe-agent/src/minisweagent/config/default.yaml"

OSWORLD_V2_SYS36 = [f"{i:03d}" for i in range(3, 109, 3)]
OSWORLD_V2_ALL108 = [f"{i:03d}" for i in range(1, 109)]

ALL_ARMS = [
    "zen_k1_hy4",
    "zen_k1_guarded_hy4",
    "zen_k2_hy4",
    "zen_proj_only_hy4",
    "zen_proj_anchor_hy4",
    "raw_shell_hy4",
    "osworld_screen_hy4",
    "os_symphony_s3_hy4",
    "stateact_hy4",
    "miniswe_hy4",
    "openhands_codeact_hy4",
    "codex_vanilla_hy4",
    "claude_vanilla_hy4",
    "codex_zen_outer_hy4",
    "claude_zen_outer_hy4",
]

VISUAL_ARMS = {"osworld_screen_hy4", "os_symphony_s3_hy4", "stateact_hy4"}
ZEN_ENABLED_ARMS = {
    "zen_k1_hy4",
    "zen_k1_guarded_hy4",
    "zen_k2_hy4",
    "zen_proj_only_hy4",
    "zen_proj_anchor_hy4",
    "codex_zen_outer_hy4",
    "claude_zen_outer_hy4",
}

ZEN_PLANNER_ROLE_HINT = (
    "Methodical Cross-Source Planner: Audit every file, mailbox, database, and web session in "
    "[Initial Environment Reconnaissance], pin all reconciled constraints via `pin_fact`, verify "
    "visual layouts with `view_image`, and ensure `.xlsx` formula caches and web submissions are persisted."
)

RAW_SHELL_SYSTEM_PROMPT = (
    "You are an autonomous computer-use agent operating inside an Ubuntu Linux container "
    "(`HOME=/home/user`, `DISPLAY=:99`, passwordless `sudo` available).\n"
    "Solve the user's task accurately using `bash` commands (and `ask_user` when attached and "
    "private user preferences are missing).\n"
    "Save requested outputs at the exact target paths. If and only if the requested task is strictly "
    "impossible/infeasible in the target software, start your final reply with the exact word `FAIL`."
)

_ORIG_ZEN_PROMPT = zen_runner.ZEN_SYSTEM_PROMPT
_ORIG_BUILD_TOOLS = zen_runner.build_zen_tools
_ORIG_PRE_EXIT_GATE = zen_runner._build_pre_exit_gate_message
_ORIG_RUNNER_CALL_CHAT = zen_runner.call_chat_completions
_ORIG_ENSEMBLE_CALL_CHAT = zen_ensemble.call_chat_completions
_EXTRA_USAGE_TLS = threading.local()


def _record_tls_usage(resp: Any) -> None:
    acc = getattr(_EXTRA_USAGE_TLS, "acc", None)
    if isinstance(acc, dict) and isinstance(resp, dict):
        u = resp.get("usage") or {}
        pi = int(u.get("prompt_tokens") or 0)
        co = int(u.get("completion_tokens") or 0)
        tt = int(u.get("total_tokens") or (pi + co))
        acc["input_tokens"] += pi
        acc["output_tokens"] += co
        acc["total_tokens"] += tt
        acc["turns"] += 1


def _tracked_ensemble_call_chat(*args: Any, **kwargs: Any) -> tuple[dict[str, Any], float]:
    resp, slp = _ORIG_ENSEMBLE_CALL_CHAT(*args, **kwargs)
    _record_tls_usage(resp)
    return resp, slp


def _tracked_runner_call_chat(*args: Any, **kwargs: Any) -> tuple[dict[str, Any], float]:
    # Pre-exit auditor usage is now natively tracked inside `zen.agent.runner.run_zen_agent_in_container`
    # (`auditor_tokens_included_in_total=True`), so we return directly without double-counting in `_EXTRA_USAGE_TLS`.
    return _ORIG_RUNNER_CALL_CHAT(*args, **kwargs)


def _tracked_pre_exit_gate(**kwargs: Any) -> tuple[bool, str]:
    prev_flag = getattr(_EXTRA_USAGE_TLS, "in_gate", False)
    _EXTRA_USAGE_TLS.in_gate = True
    try:
        return _ORIG_PRE_EXIT_GATE(**kwargs)
    finally:
        _EXTRA_USAGE_TLS.in_gate = prev_flag


zen_runner.call_chat_completions = _tracked_runner_call_chat
zen_ensemble.call_chat_completions = _tracked_ensemble_call_chat


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_osworld_v50(catalog: dict[str, Any]) -> list[str]:
    by_dom: dict[str, list[str]] = {}
    for tid in catalog["order"]:
        t = catalog["tasks"][tid]
        if t.get("blocker_status"):
            continue
        dom = str(t.get("domain") or t.get("snapshot") or "unknown")
        by_dom.setdefault(dom, []).append(tid)
    selected: list[str] = []
    for dom in sorted(by_dom):
        selected.extend(by_dom[dom][:5])
    return selected


def configure_zen_hooks_for_arm(arm: str) -> None:
    """Reset and configure in-process `zen_runner` hooks cleanly for `arm`."""
    zen_runner.ZEN_SYSTEM_PROMPT = _ORIG_ZEN_PROMPT
    zen_runner.build_zen_tools = _ORIG_BUILD_TOOLS
    zen_runner._build_pre_exit_gate_message = _tracked_pre_exit_gate

    if arm == "raw_shell_hy4":
        zen_runner.ZEN_SYSTEM_PROMPT = RAW_SHELL_SYSTEM_PROMPT

        def _raw_tools(enable_ask_user: bool) -> list[dict[str, Any]]:
            return [
                t for t in _ORIG_BUILD_TOOLS(enable_ask_user)
                if (t.get("function") or {}).get("name") in {"bash", "ask_user"}
            ]

        zen_runner.build_zen_tools = _raw_tools
        zen_runner._build_pre_exit_gate_message = lambda **_kw: (True, "VERIFIED_BYPASS")

    elif arm == "zen_proj_only_hy4":
        def _proj_tools(enable_ask_user: bool) -> list[dict[str, Any]]:
            return [
                t for t in _ORIG_BUILD_TOOLS(enable_ask_user)
                if (t.get("function") or {}).get("name") in {"bash", "zen_ctl", "view_image", "ask_user"}
            ]

        zen_runner.build_zen_tools = _proj_tools
        zen_runner._build_pre_exit_gate_message = lambda **_kw: (True, "VERIFIED_BYPASS")

    elif arm == "zen_proj_anchor_hy4":
        zen_runner._build_pre_exit_gate_message = lambda **_kw: (True, "VERIFIED_BYPASS")


def _decontaminate_vanilla_container(cname: str) -> None:
    """Physically purge every AgentOS and Zen file, skill, mirror, and binary from a vanilla container."""
    purge_cmd = (
        "rm -rf /opt/agentos /opt/zen-root /usr/lib/agentos /usr/share/agentos /var/lib/agentos "
        "/etc/profile.d/agentos.sh /etc/agentos* /etc/zen-release.json /usr/sbin/agentos-init "
        "/usr/local/bin/agentos /usr/local/bin/zen-ctl /usr/local/bin/zen_ctl /usr/local/bin/zen /usr/local/bin/os "
        "/usr/bin/agentos /usr/bin/os /os /home/agent/.agents /home/user/.agents /home/user/.codex /home/user/.claude "
        "/home/user/.cache/zen /tmp/agentos* /tmp/zen* 2>/dev/null || true; "
        "test ! -e /opt/agentos && test ! -e /opt/zen-root && test ! -e /usr/local/bin/zen-ctl && "
        "test ! -e /usr/local/bin/agentos && test ! -e /os && echo DECONTAMINATION_VERIFIED"
    )
    proc = subprocess.run(
        ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", purge_cmd],
        text=True, capture_output=True, check=False, timeout=25,
    )
    if "DECONTAMINATION_VERIFIED" not in (proc.stdout or ""):
        raise RuntimeError(f"Container decontamination failed on {cname}: {proc.stdout} {proc.stderr}")


def _build_clean_prompt(public_task: dict[str, Any], has_user_sim: bool, arm: str) -> str:
    if arm in {"zen_k1_hy4", "zen_k1_guarded_hy4", "zen_proj_only_hy4", "zen_proj_anchor_hy4"}:
        return build_zen_public_prompt(public_task, has_user_sim)

    with_zen_outer = arm in {"codex_zen_outer_hy4", "claude_zen_outer_hy4"}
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
            "Run `/usr/local/bin/ask_user \"<concise question>\"` (or call `ask_user` if provided as a tool) whenever you need clarification instead of guessing."
        )
    parts.append(
        "### Infeasibility Rule\n"
        "If and only if you verify conclusively that the requested feature or task is genuinely impossible/infeasible in the target application, "
        "leave files uncorrupted and start your final submission message with the exact token `FAIL` (or run `echo FAIL_INFEASIBLE` right before finishing)."
    )
    if with_zen_outer:
        parts.append(ZEN_OUTER_DOC)
    return "\n\n".join(parts)


def setup_clean_container(
    *,
    arm: str,
    bmark: str,
    tid: str,
    catalog: dict[str, Any],
    creds: dict[str, str],
    judge_creds: dict[str, str],
    image_id: str,
    scratch_root: Path,
    ep_dir: Path,
) -> dict[str, Any]:
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"cln-{arm[:8]}-{tid[:8]}-", dir=scratch_root))
    ctmp_dir = tmp_ep / "ctmp"
    ctmp_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(ctmp_dir, 0o1777)
    cname = re.sub(r"[^a-z0-9.-]+", "-", f"cln-{arm[:8]}-{bmark[:4]}-{tid[:8]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")

    user_sim_server: HostUserSimulatorServer | None = None
    user_sim_sock_dir: Path | None = None
    user_sim_hist_path: Path | None = None

    add_hosts: list[str] = ["--add-host", "host.docker.internal:host-gateway"]
    mounts: list[str] = [
        "-v", f"{ctmp_dir}:/tmp",
        "-v", f"{NODE_REAL}:/opt/node:ro",
        "-v", f"{CODEX_REAL}:/opt/codex/codex:ro",
        "-v", f"{CLAUDE_REAL}:/opt/claude-code:ro",
    ]
    # ONLY mount live `zen` package into Zen-enabled arms; NEVER bind-mount `:ro` into vanilla baselines!
    if arm in ZEN_ENABLED_ARMS:
        mounts.extend([
            "-v", f"{ZEN_REPO / 'zen'}:/opt/zen-root/zen:ro",
            "-v", f"{ZEN_REPO / 'zen/tools/browserd.py'}:/usr/lib/agentos/daemons/browserd/server.py:ro",
            "-v", f"{ZEN_REPO / 'zen/bin/zen-ctl'}:/usr/local/bin/zen-ctl:ro",
            "-v", f"{ZEN_REPO / 'zen/bin/zen-ctl'}:/usr/local/bin/zen_ctl:ro",
        ])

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
            user_sim_sock_dir = Path(tempfile.mkdtemp(prefix=f"c{tid}-", dir=short_sock_root))
            sock_path = user_sim_sock_dir / "u.sock"
            user_sim_hist_path = ep_dir / "user_sim.jsonl"
            user_sim_hist_path.unlink(missing_ok=True)
            user_sim_server = HostUserSimulatorServer(
                socket_path=sock_path,
                sim_cfg=usim_cfg,
                instruction=str(v2_meta.get("instruction") or ""),
                creds=judge_creds,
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

    if arm in VISUAL_ARMS:
        _start_x11_desktop_in_container(cname)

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

    if arm not in ZEN_ENABLED_ARMS:
        _decontaminate_vanilla_container(cname)
    elif arm in {"codex_zen_outer_hy4", "claude_zen_outer_hy4"}:
        _write_container_file(cname, f"{default_workdir}/AGENTS.md", ZEN_OUTER_DOC, mode="0644", owner="1000:1000")
        _write_container_file(cname, f"{default_workdir}/CLAUDE.md", ZEN_OUTER_DOC, mode="0644", owner="1000:1000")

    if arm in VISUAL_ARMS:
        _materialize_visual_windows(cname, public_task)

    prompt_text = _build_clean_prompt(public_task, has_user_sim=has_user_sim, arm=arm)
    return {
        "label": "A",
        "cand_creds": creds,
        "model_name": creds.get("model", "hy4"),
        "temperature": 0.08,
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


# ==============================================================================
# True Pure-GUI ScreenAgent (Restricted to `pyautogui` + `time.sleep` ONLY!)
# ==============================================================================
PURE_PYAUTOGUI_RUNNER_PY = r'''
import base64, sys, time
import pyautogui

code = base64.b64decode(sys.argv[1]).decode("utf-8")
safe_builtins = {
    "range": range, "len": len, "int": int, "float": float, "str": str,
    "min": min, "max": max, "abs": abs, "round": round, "enumerate": enumerate,
    "zip": zip, "list": list, "tuple": tuple, "dict": dict,
    "True": True, "False": False, "None": None,
}
class _SafeTime:
    sleep = staticmethod(time.sleep)

ns = {"__builtins__": safe_builtins, "pyautogui": pyautogui, "time": _SafeTime()}
cleaned_lines = []
for ln in code.splitlines():
    s = ln.strip()
    if s in ("import pyautogui", "import time", "import pyautogui, time", "import time, pyautogui"):
        continue
    cleaned_lines.append(ln)
exec(compile("\n".join(cleaned_lines), "<screen_gui_action>", "exec"), ns, ns)
'''


def run_pure_screen_gui_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    cname = ctx["cname"]
    has_usim = ctx["has_user_sim"]
    _write_container_file(cname, "/usr/local/bin/_run_pure_pyauto.py", PURE_PYAUTOGUI_RUNNER_PY, mode="0755")

    ask_clause = (
        "- If you need private user preferences or clarification, output `ASK_USER: <concise question>` on its own line.\n"
        if has_usim else ""
    )
    sys_prompt = (
        "You are an autonomous pure Screen-GUI agent operating a 1920x1080 Ubuntu Linux desktop (`DISPLAY=:99`).\n"
        "You interact with software EXCLUSIVELY via visual screenshots and `pyautogui` mouse/keyboard actions "
        "(no `subprocess`, `os`, `open`, or shell file access is allowed inside the action sandbox).\n"
        "Respond with brief reasoning followed by EXACTLY ONE ```python ... ``` block containing ONLY `pyautogui.*` "
        "and `time.sleep(...)` calls (e.g., `pyautogui.click(x, y)`, `pyautogui.doubleClick(x, y)`, `pyautogui.rightClick(x, y)`, "
        "`pyautogui.dragTo(x, y)`, `pyautogui.write('text')`, `pyautogui.press('enter')`, `pyautogui.hotkey('ctrl', 's')`, "
        "`pyautogui.scroll(-5)`), OR one control token on its own final line:\n"
        + ask_clause +
        "- `WAIT` to wait 2 seconds\n"
        "- `DONE` when the task is completely finished and saved\n"
        "- `FAIL` ONLY if the task is genuinely impossible/infeasible in the target GUI software.\n"
    )
    messages: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    t0 = time.monotonic()
    in_tok = out_tok = turns = tool_calls = tool_errs = 0
    final_text = ""
    infeasible = False
    obs_note = f"Task:\n{ctx['prompt_text']}"
    gui_steps = min(max_steps, 40)

    for step in range(gui_steps):
        if time.monotonic() - t0 > timeout_s:
            break
        b64, wins = _capture_screenshot_b64(cname)
        u_blocks: list[dict[str, Any]] = [
            {"type": "text", "text": f"{obs_note}\n\n[GUI Step {step + 1}/{gui_steps}] Active X11 Windows:\n{wins or '(desktop root)'}"}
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

        m_ask = re.search(r"^ASK_USER:\s*(.+)$", text, flags=re.MULTILINE)
        if has_usim and m_ask:
            q = m_ask.group(1).strip()
            tool_calls += 1
            _, ans, err = _docker_exec(cname, f"/usr/local/bin/ask_user {shlex.quote(q)}", timeout_s=60)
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
            b64_c = base64.b64encode(code.encode("utf-8")).decode("ascii")
            rc, out, err = _docker_exec(cname, f"python3 /usr/local/bin/_run_pure_pyauto.py {b64_c}", timeout_s=35)
            if rc != 0:
                tool_errs += 1
                obs_note = f"Pure-GUI sandbox rejected action (only `pyautogui.*` and `time.sleep` allowed): {(err or out)[-350:]}"
            else:
                time.sleep(0.7)
                obs_note = "Executed GUI action on DISPLAY=:99."
        else:
            obs_note = "Emit one ```python ... ``` block using ONLY `pyautogui.*`, or `DONE` / `FAIL`."

    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": round(time.monotonic() - t0, 2),
        "final_text": final_text,
        "declared_infeasible": infeasible,
        "infeasible_declared": infeasible,
    }


# ==============================================================================
# Fast Un-Throttled OS-Symphony (ACL'26) / Agent-S3 (TMLR'26) Hybrid + HY4
# ==============================================================================
def run_fast_symphony_s3_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    """Single-call inline reflection + Vision/OCR Grounder + 12-step CodeAgent under full equal timeout."""
    cname = ctx["cname"]
    workdir = ctx["default_workdir"]
    has_usim = ctx["has_user_sim"]
    ask_doc = (
        "- `agent.ask_user(\"concise question\")`: Ask the simulated user for missing preferences/clarifications.\n"
        if has_usim else ""
    )
    sys_prompt = (
        "You are an OS-Symphony / Agent-S3 multimodal GUI+Code hybrid orchestrator on Ubuntu Linux (`1920x1080`, `DISPLAY=:99`, `HOME=/home/user`).\n"
        "At each step: (1) briefly reflect on whether the previous action succeeded on screen or in the workspace, and "
        "(2) emit EXACTLY ONE `agent.*` call inside ```python ... ```:\n"
        "- `agent.click(\"unambiguous visual description of UI element\", num_clicks=1, button=\"left\")`\n"
        "- `agent.type(\"text to type\", element_description=\"optional target field\", press_enter=False)`\n"
        "- `agent.hotkey(\"ctrl\", \"s\")` or `agent.press(\"enter\")`\n"
        "- `agent.scroll(-5, element_description=\"optional target area\")`\n"
        "- `agent.open_app(\"application or file command\")`\n"
        "- `agent.call_code_agent(\"specific file/spreadsheet/document/database/API subtask to execute via Python/Bash\")`\n"
        + ask_doc +
        "- `agent.wait(2)`\n"
        "- `agent.done()` when all task requirements are verified complete and saved\n"
        "- `agent.fail()` ONLY if you verified conclusively that the task is genuinely impossible/infeasible.\n"
    )
    messages: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    t0 = time.monotonic()
    in_tok = out_tok = turns = tool_calls = tool_errs = 0
    final_text = ""
    infeasible = False
    last_obs_result = f"Task:\n{ctx['prompt_text']}"
    sym_steps = min(max_steps, 40)

    for step in range(sym_steps):
        if time.monotonic() - t0 > timeout_s:
            break
        b64, wins = _capture_screenshot_b64(cname)
        u_blocks: list[dict[str, Any]] = [
            {"type": "text", "text": f"{last_obs_result}\n\n[Orchestrator Step {step + 1}/{sym_steps}] Active Windows:\n{wins or '(desktop root)'}"}
        ]
        if b64:
            u_blocks.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        messages.append({"role": "user", "content": u_blocks})

        resp, _ = call_chat_completions(
            creds=creds, messages=_prune_multimodal_images(messages, keep_last=2),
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
        if "agent.done(" in act_str:
            break
        if "agent.fail(" in act_str:
            infeasible = True
            final_text = "FAIL"
            break

        dispatched = {"done": False, "fail": False, "obs": ""}

        class _ACIProxy:
            def click(self, element_description: str, num_clicks: int = 1, button: str = "left", **_kw: Any) -> None:
                nonlocal in_tok, out_tok, turns, tool_calls, tool_errs
                x, y, gi, go = _ground_ui_element_hy4(cname, b64, element_description, creds)
                turns += 1
                in_tok += gi
                out_tok += go
                tool_calls += 1
                rc, _, err = _docker_exec(cname, f"python3 -c 'import pyautogui; pyautogui.click({x}, {y}, clicks={int(num_clicks)}, button={button!r})'", timeout_s=25)
                if rc != 0:
                    tool_errs += 1
                time.sleep(0.6)
                dispatched["obs"] = f"Clicked {element_description!r} at ({x}, {y}) [rc={rc} {err[:100]}]"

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
                rc, _, err = _docker_exec(cname, f"python3 -c 'import pyautogui; pyautogui.write({text_val!r}){ent}'", timeout_s=30)
                if rc != 0:
                    tool_errs += 1
                dispatched["obs"] = f"Typed {text_val[:60]!r} (enter={press_enter}) [rc={rc}]"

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
                rem = max(60, int(timeout_s - (time.monotonic() - t0)))
                if rem < 75:
                    dispatched["obs"] = "Insufficient remaining episode time for CodeAgent."
                    return
                st = subtask or ctx["public_task"]["instruction"]
                csum, ct, cc, ce, ci, co = _run_symphony_code_subagent(cname, workdir, st, b64, creds, budget=12)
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
                    dispatched["obs"] = "No interactive user channel attached."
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
            dispatched["obs"] = f"Invalid `agent.*` syntax ({type(exc).__name__}: {exc}). Emit one valid `agent.<method>(...)` call."

        if dispatched["done"]:
            break
        if dispatched["fail"]:
            infeasible = True
            final_text = "FAIL"
            break
        last_obs_result = dispatched["obs"] or "No action executed."

    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": round(time.monotonic() - t0, 2),
        "final_text": final_text,
        "declared_infeasible": infeasible,
        "infeasible_declared": infeasible,
    }


def run_clean_miniswe(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    from run_sota_agents_hy4 import run_miniswe_agent
    ar = run_miniswe_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
    if re.search(r"\bFAIL_INFEASIBLE\b|^FAIL\b", str(ar.get("final_text") or "").strip()):
        ar["infeasible_declared"] = True
    ar["declared_infeasible"] = bool(ar.get("infeasible_declared"))
    return ar


def run_clean_openhands(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    from run_sota_agents_hy4 import run_openhands_codeact_agent
    ar = run_openhands_codeact_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
    if re.search(r"\bFAIL_INFEASIBLE\b|^FAIL\b", str(ar.get("final_text") or "").strip()):
        ar["infeasible_declared"] = True
    ar["declared_infeasible"] = bool(ar.get("infeasible_declared"))
    return ar


# ==============================================================================
# Salesforce AI Research StateAct (arXiv:2607.22798) + Fixed Backbone (HY4/HY3)
# ==============================================================================
STATEACT_CDP_WEB_HELPER_PY = r'''
import json, sys, urllib.request

cmd = sys.argv[1]
arg = sys.argv[2] if len(sys.argv) > 2 else ""

def list_tabs():
    return json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=3).read().decode("utf-8"))

if cmd == "tabs":
    pages = [
        {"index": i, "title": t.get("title", ""), "url": t.get("url", ""), "ws": t.get("webSocketDebuggerUrl", "")}
        for i, t in enumerate(list_tabs()) if t.get("type") == "page"
    ]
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
    import websocket
    ws = websocket.create_connection(ws_url, timeout=10)
    ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": expr, "returnByValue": True, "awaitPromise": True}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == 1:
            ws.close()
            print(json.dumps(msg.get("result", {}), ensure_ascii=False)[:12000])
            break
'''


def _build_stateact_tools(has_usim: bool) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "bash",
                "description": "Execute a shell/Python command directly on program state (files, databases, office documents, backend stores).",
                "parameters": {
                    "type": "object",
                    "properties": {"command": {"type": "string"}},
                    "required": ["command"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": "Create or edit a text/code/config file on disk (set `create_content` to write full file, or `old_str`+`new_str` to replace).",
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
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "update_plan",
                "description": "Update the externalized task checklist persisted across context compaction.",
                "parameters": {
                    "type": "object",
                    "properties": {"checklist": {"type": "string"}},
                    "required": ["checklist"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "delegate_web_subagent",
                "description": "Delegate browser work to a fresh-context web specialist that inspects/mutates Chromium tabs via CDP (127.0.0.1:9222), executes JS, serializes DOM, and clicks by CSS selector.",
                "parameters": {
                    "type": "object",
                    "properties": {"subtask": {"type": "string"}},
                    "required": ["subtask"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "delegate_gui_subagent",
                "description": "Delegate an irreducibly visual subgoal (canvas drag, non-scriptable modal, visual UI check) to a fresh-context GUI (`cua`) specialist using screenshots and `pyautogui` on DISPLAY=:99.",
                "parameters": {
                    "type": "object",
                    "properties": {"subtask": {"type": "string"}},
                    "required": ["subtask"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "finish",
                "description": "Propose task completion (triggers the independent narration-blind Finish Gate after >=3 non-finish steps). Set `infeasible=true` ONLY if the task is genuinely impossible.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "summary": {"type": "string"},
                        "infeasible": {"type": "boolean"},
                    },
                    "required": ["summary"],
                },
            },
        },
    ]
    if has_usim:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "ask_user",
                    "description": "Ask the live simulated user a concise question when private preferences or missing requirements are needed.",
                    "parameters": {
                        "type": "object",
                        "properties": {"question": {"type": "string"}},
                        "required": ["question"],
                    },
                },
            }
        )
    return tools


def _run_stateact_gui_specialist(
    cname: str, subtask: str, creds: dict[str, str], deadline: float
) -> tuple[str, int, int, int, int, int]:
    """Fresh-context GUI (`cua`) specialist (<=12 steps, screenshots + pyautogui)."""
    _write_container_file(cname, "/usr/local/bin/_run_pure_pyauto.py", PURE_PYAUTOGUI_RUNNER_PY, mode="0755")
    sys_p = (
        "You are StateAct's fresh-context GUI (`cua`) specialist operating DISPLAY=:99 (1920x1080).\n"
        "Complete ONLY the delegated visual subtask using screenshots and ONE ```python ... ``` block per step "
        "containing `pyautogui.*` / `time.sleep(...)`, or output `SUBTASK_DONE: <concise factual report>` on its own final line."
    )
    msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_p}]
    in_t = out_t = trn = tc = te = 0
    note = f"Delegated GUI Subtask:\n{subtask}"
    report = "GUI subagent reached step cap."
    for s in range(12):
        rem = deadline - time.monotonic()
        if rem <= 25.0:
            break
        b64, wins = _capture_screenshot_b64(cname)
        ub: list[dict[str, Any]] = [{"type": "text", "text": f"{note}\n[GUI Specialist Step {s + 1}/12] Windows:\n{wins or '(root)'}"}]
        if b64:
            ub.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        msgs.append({"role": "user", "content": ub})
        resp, _ = _ORIG_RUNNER_CALL_CHAT(
            creds=creds, messages=_prune_multimodal_images(msgs, keep_last=2),
            tools=[], max_tokens=2048, temperature=0.1, timeout_s=min(90.0, max(20.0, rem)),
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
            rc, out, err = _docker_exec(cname, f"python3 /usr/local/bin/_run_pure_pyauto.py {b64_c}", timeout_s=30)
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


def _run_stateact_web_specialist(
    cname: str, workdir: str, subtask: str, creds: dict[str, str], deadline: float
) -> tuple[str, int, int, int, int, int]:
    """Fresh-context Web/DOM specialist (<=12 steps, CDP 127.0.0.1:9222 + JS/CSS selectors)."""
    _write_container_file(cname, "/tmp/_stateact_cdp.py", STATEACT_CDP_WEB_HELPER_PY, mode="0755")
    web_tools = [
        {
            "type": "function",
            "function": {
                "name": "web_bash",
                "description": "Run Python/curl/CDP commands against Chromium remote debugging (`http://127.0.0.1:9222`, e.g. `python3 /tmp/_stateact_cdp.py tabs`, `python3 /tmp/_stateact_cdp.py eval '{\"tab_index\":0,\"js\":\"document.body.innerText\"}'`, or `websocket`/`selenium` JS evaluation to serialize DOM, navigate, and click/fill CSS selectors).",
                "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_done",
                "description": "Return a concise factual summary of browser/DOM state and completed actions to the main agent.",
                "parameters": {"type": "object", "properties": {"report": {"type": "string"}}, "required": ["report"]},
            },
        },
    ]
    msgs: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are StateAct's fresh-context `web` specialist. Interact with the live Chromium instance at "
                "`http://127.0.0.1:9222` by serializing the DOM, executing JavaScript, navigating, and clicking/filling "
                "elements via CSS selectors. Call `web_done` once finished."
            ),
        },
        {"role": "user", "content": f"Delegated Browser Subtask:\n{subtask}"},
    ]
    in_t = out_t = trn = tc = te = 0
    report = "Web subagent reached step cap."
    for _ in range(12):
        rem = deadline - time.monotonic()
        if rem <= 25.0:
            break
        resp, _ = _ORIG_RUNNER_CALL_CHAT(
            creds=creds, messages=msgs, tools=web_tools, max_tokens=4096, temperature=0.1, timeout_s=min(90.0, max(20.0, rem)),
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
                rc, out, err = _docker_exec(cname, f"cd {shlex.quote(workdir)} && {cmd}", timeout_s=45)
                if rc != 0:
                    te += 1
                comb = ((out or "") + ("\n" + err if err else ""))[:8000]
                msgs.append({"role": "tool", "tool_call_id": cid, "content": f"[rc={rc}]\n{comb}"})
        if done_now:
            break
    return report, trn, tc, te, in_t, out_t


def _run_stateact_finish_gate(
    cname: str, workdir: str, verbatim_task_prompt: str, creds: dict[str, str], deadline: float
) -> tuple[bool, str, int, int, int, int, int]:
    """StateAct Section 4.2 Narration-Blind, State-Grounded Finish Gate (up to 6 read-only inspection turns)."""
    gate_tools = [
        {
            "type": "function",
            "function": {
                "name": "inspect_state",
                "description": "Run a READ-ONLY shell/Python/DOM inspection command to verify the real persisted deliverable on disk, database, or browser state (do NOT mutate files).",
                "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "gate_verdict",
                "description": "Submit the independent Finish Gate verdict (`passed=true` ONLY if the real deliverable exists at the exact target location and satisfies the instruction; else `passed=false` with `gap`).",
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
                "independently locate the exact deliverable named in the task instruction (files, spreadsheet cells, app databases, or live browser DOM on 127.0.0.1:9222). "
                "Reject evidence found only in `/tmp` or side files rather than the requested deliverable. Then call `gate_verdict`."
            ),
        },
        {"role": "user", "content": verbatim_task_prompt},
    ]
    in_t = out_t = trn = tc = te = 0
    for _ in range(6):
        rem = deadline - time.monotonic()
        if rem <= 20.0:
            return True, "Gate skipped due to remaining wall-clock budget.", trn, tc, te, in_t, out_t
        resp, _ = _ORIG_RUNNER_CALL_CHAT(
            creds=creds, messages=msgs, tools=gate_tools, max_tokens=4096, temperature=0.0, timeout_s=min(75.0, max(20.0, rem)),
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
            rc, out, err = _docker_exec(cname, f"cd {shlex.quote(workdir)} && {cmd}", timeout_s=35)
            if rc != 0:
                te += 1
            comb = ((out or "") + ("\n" + err if err else ""))[:8000]
            msgs.append({"role": "tool", "tool_call_id": cid, "content": f"[rc={rc}]\n{comb}"})
    return True, "Gate turn cap reached.", trn, tc, te, in_t, out_t


def run_stateact_agent(ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    """Faithful decontaminated implementation of StateAct (Salesforce AI Research, arXiv:2607.22798)."""
    cname = ctx["cname"]
    workdir = ctx["default_workdir"]
    has_usim = bool(ctx["has_user_sim"])
    t0 = time.monotonic()
    deadline = t0 + float(timeout_s)

    sys_prompt = (
        "You are StateAct, a program-state-first computer-use agent operating inside an Ubuntu Linux container "
        "(`HOME=/home/user`, `DISPLAY=:99`, Chromium remote debugging at `http://127.0.0.1:9222`, passwordless `sudo`).\n"
        "Principles:\n"
        "1. **Program State Before Pixels**: Discover where applications persist state on disk, in databases, office files, "
        "or backend configs (`find`, `ls`, `grep`, `sqlite3`, Python libraries) and inspect/modify real program state directly via `bash` and `edit_file`.\n"
        "2. **Specialist Delegation**: Use `delegate_web_subagent` for structured browser/DOM tasks on `127.0.0.1:9222`, and "
        "invoke `delegate_gui_subagent` ONLY when a subgoal is irreducibly visual (e.g., canvas drag, non-scriptable GUI modal, or visual appearance check).\n"
        "3. **Sustain State**: Maintain your multi-step checklist via `update_plan`. Use `view_image` for image files on disk.\n"
        "4. **Finish Gate**: After at least 3 non-finish steps, call `finish(summary=..., infeasible=...)` once all deliverables are saved at their exact target paths."
    )
    tools = _build_stateact_tools(has_usim)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": ctx["prompt_text"]},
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
        if rem <= 10.0:
            break
        messages = _prune_multimodal_images(messages, keep_last=2)

        # Section 4.3 Auto-compaction + Externalized Plan re-injection
        if last_prompt_toks > 65000 and len(messages) > 14 and rem > 60.0:
            old_chunk = json.dumps(messages[2:-8], ensure_ascii=False)[:32000]
            try:
                c_resp, _ = _ORIG_RUNNER_CALL_CHAT(
                    creds=creds,
                    messages=[
                        {"role": "system", "content": "Summarize key discovered file paths, state facts, completed edits, and remaining work concisely."},
                        {"role": "user", "content": old_chunk},
                    ],
                    tools=[], max_tokens=1500, temperature=0.0, timeout_s=45.0,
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
            resp, slp = _ORIG_RUNNER_CALL_CHAT(
                creds=creds, messages=messages, tools=tools,
                max_tokens=8192, temperature=0.1, timeout_s=min(150.0, max(25.0, rem)),
            )
            deadline += slp
        except Exception:
            break

        turns += 1
        u = resp.get("usage") or {}
        pt = int(u.get("prompt_tokens") or 0)
        ct = int(u.get("completion_tokens") or 0)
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
            if re.match(r"^FAIL\b", c_str.strip()):
                infeasible = True
                final_text = "FAIL"
                break
            if non_finish_steps >= 3:
                if gate_rounds < 3 and (deadline - time.monotonic()) > 65.0:
                    gate_rounds += 1
                    g_ok, g_gap, gt, gc, ge, gi, go = _run_stateact_finish_gate(
                        cname, workdir, ctx["prompt_text"], creds, deadline
                    )
                    turns += gt
                    tool_calls += gc
                    tool_errs += ge
                    in_tok += gi
                    out_tok += go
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
                rc, out, err = _docker_exec(cname, f"cd {shlex.quote(workdir)} && {cmd}", timeout_s=min(120, max(15, int(deadline - time.monotonic()))))
                if rc != 0:
                    tool_errs += 1
                comb = (out or "") + ("\n" + err if err else "")
                if len(comb) > 16000:
                    comb = comb[:8000] + "\n...[truncated]...\n" + comb[-8000:]
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"[exit_code={rc}]\n{comb}"})

            elif fn == "edit_file":
                tool_calls += 1
                non_finish_steps += 1
                fpath = str(pargs.get("path") or "")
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
                    timeout_s=30,
                )
                if rc != 0:
                    tool_errs += 1
                messages.append({"role": "tool", "tool_call_id": cid, "content": (out or err or f"rc={rc}")[:4000]})

            elif fn == "view_image":
                tool_calls += 1
                non_finish_steps += 1
                ipath = str(pargs.get("path") or "")
                rc, out, err = _docker_exec(
                    cname,
                    f"python3 -c 'import base64,pathlib,sys; p=pathlib.Path(sys.argv[1]).expanduser(); "
                    f"assert p.is_file(), f\"Not found: {{p}}\"; print(base64.b64encode(p.read_bytes()).decode())' {shlex.quote(ipath)}",
                    timeout_s=20,
                )
                if rc == 0 and out.strip():
                    pending_images.append((ipath, out.strip()))
                    messages.append({"role": "tool", "tool_call_id": cid, "content": f"Loaded image file {ipath}."})
                else:
                    tool_errs += 1
                    messages.append({"role": "tool", "tool_call_id": cid, "content": f"view_image failed: {(err or out)[:500]}"})

            elif fn == "update_plan":
                tool_calls += 1
                plan_checklist = str(pargs.get("checklist") or "")[:4000]
                messages.append({"role": "tool", "tool_call_id": cid, "content": "Externalized plan updated."})

            elif fn == "delegate_gui_subagent":
                tool_calls += 1
                non_finish_steps += 1
                rep, gt, gc, ge, gi, go = _run_stateact_gui_specialist(
                    cname, str(pargs.get("subtask") or ""), creds, deadline
                )
                turns += gt
                tool_calls += gc
                tool_errs += ge
                in_tok += gi
                out_tok += go
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"[GUI Subagent Report]:\n{rep}"})

            elif fn == "delegate_web_subagent":
                tool_calls += 1
                non_finish_steps += 1
                rep, wt, wc, we, wi, wo = _run_stateact_web_specialist(
                    cname, workdir, str(pargs.get("subtask") or ""), creds, deadline
                )
                turns += wt
                tool_calls += wc
                tool_errs += we
                in_tok += wi
                out_tok += wo
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"[Web Subagent Report]:\n{rep}"})

            elif fn == "ask_user" and has_usim:
                tool_calls += 1
                non_finish_steps += 1
                q = str(pargs.get("question") or "")
                _, ans, err = _docker_exec(cname, f"/usr/local/bin/ask_user {shlex.quote(q)}", timeout_s=60)
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"Simulated User Reply: {ans.strip() or err.strip()}"})

            elif fn == "finish":
                tool_calls += 1
                is_inf = bool(pargs.get("infeasible"))
                summ = str(pargs.get("summary") or "")
                if is_inf:
                    infeasible = True
                    final_text = "FAIL"
                    messages.append({"role": "tool", "tool_call_id": cid, "content": "Declared infeasible (FAIL)."})
                    should_stop = True
                elif non_finish_steps < 3:
                    messages.append({"role": "tool", "tool_call_id": cid, "content": "Finish Gate rule: execute at least 3 state inspection/action steps before calling `finish`."})
                elif gate_rounds < 3 and (deadline - time.monotonic()) > 65.0:
                    gate_rounds += 1
                    g_ok, g_gap, gt, gc, ge, gi, go = _run_stateact_finish_gate(
                        cname, workdir, ctx["prompt_text"], creds, deadline
                    )
                    turns += gt
                    tool_calls += gc
                    tool_errs += ge
                    in_tok += gi
                    out_tok += go
                    if g_ok:
                        final_text = summ[:1500] or final_text
                        messages.append({"role": "tool", "tool_call_id": cid, "content": f"Finish Gate PASSED: {g_gap}"})
                        should_stop = True
                    else:
                        plan_note = f"\n[Externalized Plan]\n{plan_checklist}" if plan_checklist else ""
                        messages.append({"role": "tool", "tool_call_id": cid, "content": f"Finish Gate REJECTED (Round {gate_rounds}/3): {g_gap}{plan_note}"})
                else:
                    final_text = summ[:1500] or final_text
                    messages.append({"role": "tool", "tool_call_id": cid, "content": "Finished."})
                    should_stop = True
            else:
                messages.append({"role": "tool", "tool_call_id": cid, "content": f"Unknown tool: {fn}"})

        if should_stop:
            break
        if pending_images:
            ib: list[dict[str, Any]] = [{"type": "text", "text": "Attached image file(s): " + ", ".join(p for p, _ in pending_images)}]
            for _, b64_i in pending_images[:2]:
                ib.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_i}"}})
            messages.append({"role": "user", "content": ib})

    return {
        "turns": turns,
        "tool_call_count": tool_calls,
        "tool_error_count": tool_errs,
        "finish_gate_rounds": gate_rounds,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "wall_time_s": round(time.monotonic() - t0, 2),
        "final_text": final_text,
        "declared_infeasible": infeasible,
        "infeasible_declared": infeasible,
    }


def _watcher_defect_score(w: dict[str, Any]) -> int:
    return (
        len(w.get("empty_files") or [])
        + len(w.get("unrecalculated_xlsx") or [])
        + len(w.get("corrupt_ooxml") or [])
        + len(w.get("running_gui_config_apps") or [])
    )


def run_clean_zen_variant(arm: str, ctx: dict[str, Any], creds: dict[str, str], max_steps: int, timeout_s: int) -> dict[str, Any]:
    t_v0 = time.monotonic()
    enable_phase0 = arm in {"zen_k1_hy4", "zen_k1_guarded_hy4", "zen_proj_anchor_hy4"}
    enable_verify = arm == "zen_k1_hy4"
    enable_guarded_verify = arm == "zen_k1_guarded_hy4"
    # Keep role_hint identical (empty) across all single-track K=1 PAV stages for strict ceteris-paribus ablation
    role_hint = ""

    if enable_verify:
        verify_timeout = 600 if timeout_s >= 1800 else max(150, int(timeout_s * 0.25))
        rollout_timeout = max(300, timeout_s - verify_timeout)
    elif enable_guarded_verify:
        # Full rollout headroom (1,680s out of 1,800s on Sys36; 480s out of 600s on Ver-50) while keeping total episode wall-clock <= timeout_s
        rollout_timeout = (timeout_s - 120) if timeout_s >= 1800 else max(360, timeout_s - 120)
        verify_timeout = 120
    else:
        rollout_timeout = timeout_s
        verify_timeout = 120

    extra_acc = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "turns": 0}
    _EXTRA_USAGE_TLS.acc = extra_acc
    try:
        res = zen_runner.run_zen_agent_in_container(
            cname=ctx["cname"],
            prompt_text=ctx["prompt_text"],
            creds=creds,
            task_out=ctx["tmp_ep"],
            timeout_s=rollout_timeout,
            default_workdir=ctx["default_workdir"],
            max_turns=max_steps,
            enable_ask_user=bool(ctx["has_user_sim"]),
            enable_phase0_recon=enable_phase0,
            auditor_creds=creds if (enable_verify or enable_guarded_verify) else None,
            temperature=0.08,
            role_hint=role_hint,
        )
        ctx["agent_res"] = res
        if enable_verify:
            ctx["watch_report"] = run_pre_exit_watcher(ctx["cname"], default_workdir=ctx["default_workdir"])
            select_and_repair_best_candidate(
                cands={"A": ctx},
                verifier_creds=creds,
                fallback_creds=creds,
                max_verifier_turns=18 if timeout_s >= 1800 else 12,
                verifier_timeout_s=verify_timeout,
                verify_single=True,
            )
        elif enable_guarded_verify:
            w_before = run_pre_exit_watcher(ctx["cname"], default_workdir=ctx["default_workdir"])
            ctx["watch_report"] = w_before
            defects_before = _watcher_defect_score(w_before)
            rem_s = int(timeout_s - (time.monotonic() - t_v0))
            # On short single-app tasks (timeout_s < 1800), run snapshot-guarded Stage 3 clean-context Python assert verification;
            # on 1800s multi-app workflows, preserve full rollout headroom and trigger repair only on watcher defects or timeout.
            if (timeout_s < 1800 or defects_before > 0 or bool(res.get("timed_out"))) and rem_s >= 75:
                bak_tar = ctx["tmp_ep"] / "pre_verify_guard.tar"
                try:
                    subprocess.run(
                        ["docker", "exec", "-u", "0", ctx["cname"], "tar", "-cf", "/tmp/_zen_guard.tar", "--ignore-failed-read", "/home/user", "/workspace"],
                        capture_output=True, check=False, timeout=180,
                    )
                    subprocess.run(["docker", "cp", f"{ctx['cname']}:/tmp/_zen_guard.tar", str(bak_tar)], capture_output=True, check=False, timeout=180)
                    subprocess.run(["docker", "exec", "-u", "0", ctx["cname"], "rm", "-f", "/tmp/_zen_guard.tar"], capture_output=True, check=False, timeout=30)
                except subprocess.TimeoutExpired:
                    subprocess.run(["docker", "exec", "-u", "0", ctx["cname"], "rm", "-f", "/tmp/_zen_guard.tar"], capture_output=True, check=False, timeout=30)
                    bak_tar.unlink(missing_ok=True)
                select_and_repair_best_candidate(
                    cands={"A": ctx},
                    verifier_creds=creds,
                    fallback_creds=creds,
                    max_verifier_turns=8,
                    verifier_timeout_s=min(300, rem_s),
                    verify_single=True,
                )
                w_after = run_pre_exit_watcher(ctx["cname"], default_workdir=ctx["default_workdir"])
                if bak_tar.is_file() and _watcher_defect_score(w_after) > defects_before:
                    try:
                        subprocess.run(["docker", "cp", str(bak_tar), f"{ctx['cname']}:/tmp/_zen_guard.tar"], capture_output=True, check=False, timeout=180)
                        subprocess.run(["docker", "exec", "-u", "0", ctx["cname"], "tar", "-xf", "/tmp/_zen_guard.tar", "-C", "/"], capture_output=True, check=False, timeout=180)
                        subprocess.run(["docker", "exec", "-u", "0", ctx["cname"], "rm", "-f", "/tmp/_zen_guard.tar"], capture_output=True, check=False, timeout=30)
                    except subprocess.TimeoutExpired:
                        pass
                bak_tar.unlink(missing_ok=True)
    finally:
        _EXTRA_USAGE_TLS.acc = None

    ar = ctx["agent_res"]
    ar["verifier_input_tokens"] = extra_acc["input_tokens"]
    ar["verifier_output_tokens"] = extra_acc["output_tokens"]
    ar["verifier_total_tokens"] = extra_acc["total_tokens"]
    ar["verifier_turns"] = extra_acc["turns"]
    ar["input_tokens"] = int(ar.get("input_tokens") or 0) + extra_acc["input_tokens"]
    ar["output_tokens"] = int(ar.get("output_tokens") or 0) + extra_acc["output_tokens"]
    ar["total_tokens"] = int(ar.get("total_tokens") or 0) + extra_acc["total_tokens"]
    ar["turns"] = int(ar.get("turns") or 0) + extra_acc["turns"]
    ar["wall_time_s"] = round(time.monotonic() - t_v0, 2)
    # Detect container-side Zen infeasibility markers as well
    rc_inf, out_inf, _ = _docker_exec(
        ctx["cname"],
        "test -s /home/user/.cache/zen/infeasible.json -o -s /tmp/zen_infeasible.json && echo ZEN_INF_YES || true",
        timeout_s=10,
    )
    is_inf = bool(
        "ZEN_INF_YES" in (out_inf or "")
        or ar.get("infeasible_declared")
        or ar.get("declared_infeasible")
        or re.match(r"^FAIL\b", str(ar.get("final_text") or "").strip())
    )
    ar["infeasible_declared"] = is_inf
    ar["declared_infeasible"] = is_inf
    return ar


def run_episode(
    *,
    suite_name: str,
    bmark: str,
    arm: str,
    out_arm: str,
    model_name: str,
    tid: str,
    catalog: dict[str, Any],
    creds: dict[str, str],
    judge_creds: dict[str, str],
    image: str,
    image_id: str,
    suite_dir: Path,
    scratch_root: Path,
    max_steps: int,
    timeout_s: int,
    force_rerun: bool,
) -> dict[str, Any]:
    ep_dir = suite_dir / out_arm / "episodes" / tid
    rec_file = ep_dir / "record.json"
    arm_cfg_sha256 = hashlib.sha256(
        json.dumps(
            {
                "arm": arm,
                "out_arm": out_arm,
                "model": model_name,
                "max_steps": max_steps,
                "timeout_s": timeout_s,
                "image_id": image_id,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    if not force_rerun and rec_file.is_file():
        try:
            cached = json.loads(rec_file.read_text(encoding="utf-8"))
            st = str(cached.get("status", ""))
            cached_arm_sha = str(cached.get("arm_config_sha256") or "")
            if (st == "evaluated" or st.startswith("blocked_")) and (not cached_arm_sha or cached_arm_sha == arm_cfg_sha256):
                return cached
        except Exception:
            pass

    ep_dir.mkdir(parents=True, exist_ok=True)

    # Full-denominator accounting: retain the 5 hardware-OpenGL/MuJoCo/WebGL real-time visual tasks
    # (`V2_GUI_BOUND_TASKS`, unsupported in headless CPU Docker containers without GPU OpenGL) scored as 0.0 across all arms,
    # as well as the 8 private Google Drive OAuth tasks in OSWorld 1.0 (`test_all` 369 vs. OSWorld-Verified `test_nogdrive` 361).
    if bmark == "osworld" and catalog["tasks"].get(tid, {}).get("blocker_status"):
        t_info = catalog["tasks"][tid]
        rec = {
            "suite": suite_name, "benchmark": bmark, "task_id": tid, "domain": t_info.get("domain", "multi_apps"),
            "agent": out_arm, "model": model_name, "status": str(t_info["blocker_status"]),
            "blocker_reason": str(t_info.get("blocker_reason") or "External Google OAuth required"),
            "final_score": 0.0, "passed": False, "wall_time_s": 0.0, "total_tokens": 0,
            "recorded_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return rec

    if bmark == "osworld_v2" and tid in V2_GUI_BOUND_TASKS:
        rec = {
            "suite": suite_name, "benchmark": bmark, "task_id": tid, "domain": "osworld_v2",
            "agent": out_arm, "model": model_name, "status": "blocked_gui_bound",
            "blocker_reason": V2_GUI_BOUND_TASKS[tid],
            "final_score": 0.0, "passed": False, "wall_time_s": 0.0, "total_tokens": 0,
            "recorded_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return rec

    if arm == "zen_k2_hy4":
        cand_specs = [
            {
                "label": "A",
                "creds": creds,
                "temp": 0.08,
                "sem": None,
                "role_hint": ZEN_PLANNER_ROLE_HINT,
            },
            {
                "label": "B",
                "creds": creds,
                "temp": 0.42,
                "sem": None,
                "role_hint": (
                    "Exploratory Verification Specialist: Cross-check alternative sources (emails, team chats, "
                    "logs, hidden config files), verify edge cases and multi-item completeness, and visually "
                    "inspect outputs with `view_image(grid=True)`."
                ),
            },
        ]
        k2_rec = run_zen_multicandidate_episode(
            bmark=bmark,
            tid=tid,
            catalog=catalog,
            cand_specs=cand_specs,
            verifier_creds=creds,
            auditor_creds=creds,
            bmark_dir=suite_dir / out_arm,
            image=image,
            image_id=image_id,
            timeout_s=timeout_s,
            max_turns=max_steps,
            force_rerun=force_rerun,
        )
        k2_rec["suite"] = suite_name
        k2_rec["agent"] = out_arm
        k2_rec["model"] = model_name
        k2_rec["config_sha256"] = arm_cfg_sha256
        k2_rec["arm_config_sha256"] = arm_cfg_sha256
        k2_rec["decontaminated"] = False
        rec_file.write_text(json.dumps(k2_rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return k2_rec

    if bmark == "osworld_v2" and tid in {"026", "041"}:
        rec = {
            "suite": suite_name, "benchmark": bmark, "task_id": tid, "domain": "osworld_v2",
            "agent": out_arm, "model": model_name, "status": "blocked_external_service",
            "blocker_reason": "Requires external self-hosted GitLab server; retained in full denominator as 0.0",
            "final_score": 0.0, "passed": False, "wall_time_s": 0.0, "total_tokens": 0,
            "recorded_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return rec

    ctx: dict[str, Any] | None = None
    t_ep0 = time.monotonic()

    try:
        ctx = setup_clean_container(
            arm=arm, bmark=bmark, tid=tid, catalog=catalog, creds=creds, judge_creds=judge_creds,
            image_id=image_id, scratch_root=scratch_root, ep_dir=ep_dir,
        )

        if arm in {"zen_k1_hy4", "zen_k1_guarded_hy4", "zen_proj_only_hy4", "zen_proj_anchor_hy4", "raw_shell_hy4"}:
            ar = run_clean_zen_variant(arm, ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif arm == "osworld_screen_hy4":
            ar = run_pure_screen_gui_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif arm == "os_symphony_s3_hy4":
            ar = run_fast_symphony_s3_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif arm == "stateact_hy4":
            ar = run_stateact_agent(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif arm == "miniswe_hy4":
            ar = run_clean_miniswe(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif arm == "openhands_codeact_hy4":
            ar = run_clean_openhands(ctx, creds, max_steps=max_steps, timeout_s=timeout_s)
        elif arm in {"codex_vanilla_hy4", "codex_zen_outer_hy4"}:
            ar = run_external_cli_harness("codex", ctx, creds, timeout_s=timeout_s, ep_dir=ep_dir)
        elif arm in {"claude_vanilla_hy4", "claude_zen_outer_hy4"}:
            ar = run_external_cli_harness("claude", ctx, creds, timeout_s=timeout_s, ep_dir=ep_dir)
        else:
            raise ValueError(f"Unknown arm: {arm}")

        # Symmetric infeasibility detection across all arms (including CLI stdout FAIL_INFEASIBLE / FAIL)
        ft_s = str(ar.get("final_text") or "").strip()
        cli_ev = (ep_dir / "cli_events.jsonl").read_text(encoding="utf-8", errors="ignore")[-8000:] if (ep_dir / "cli_events.jsonl").is_file() else ""
        is_inf = bool(
            ar.get("declared_infeasible")
            or ar.get("infeasible_declared")
            or re.match(r"^FAIL\b", ft_s)
            or ("FAIL_INFEASIBLE" in ft_s)
            or ("echo FAIL_INFEASIBLE" in cli_ev)
        )
        ar["declared_infeasible"] = is_inf
        ar["infeasible_declared"] = is_inf

        if arm in ZEN_ENABLED_ARMS:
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
            )
            is_inf = bool(is_inf or inf_marker)
            ar["declared_infeasible"] = is_inf
            ar["infeasible_declared"] = is_inf
            jres = run_isolated_v2_judge(
                tid, snap_final,
                action_history=["FAIL"] if is_inf else [],
                image=image_id,
                setup_cache_dir=ctx["setup_ctx"]["setup_cache_dir"],
                llm_config=judge_creds,
                container_name=ctx["cname"],
            )
            final_score = float(jres["score"])
            passed = abs(final_score - 1.0) < 1e-9
            judge_msg = str(jres.get("judge_error") or "")
        else:
            try:
                jres = judge_osworld_task(catalog["tasks"][tid], ctx["cname"], ar, ctx["tmp_ep"], image_id, judge_creds)
            except subprocess.TimeoutExpired as j_exc:
                jres = {"score": 0.0, "passed": False, "message": f"postconfig_timeout: {j_exc}"}
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_msg = str(jres.get("message") or "")

        ar_clean = dict(ar)
        ar_clean.pop("agent", None)
        ar_clean.pop("model", None)
        cfg_payload = json.dumps(
            {
                "arm": arm,
                "out_arm": out_arm,
                "model": model_name,
                "max_steps": max_steps,
                "timeout_s": timeout_s,
                "image_id": image_id,
                "prompt_sha256": hashlib.sha256(str(ctx.get("prompt_text") or "").encode("utf-8")).hexdigest(),
            },
            sort_keys=True,
        )
        rec = {
            "suite": suite_name,
            "benchmark": bmark,
            "task_id": tid,
            "domain": catalog["tasks"].get(tid, {}).get("domain") if bmark == "osworld" else "osworld_v2",
            "agent": out_arm,
            "model": model_name,
            "config_sha256": hashlib.sha256(cfg_payload.encode("utf-8")).hexdigest(),
            "arm_config_sha256": arm_cfg_sha256,
            "decontaminated": arm not in ZEN_ENABLED_ARMS,
            "status": "evaluated",
            "image": image,
            "image_id": image_id,
            "final_score": round(final_score, 4),
            "passed": passed,
            "judge_message": judge_msg[:400],
            "episode_wall_time_s": round(time.monotonic() - t_ep0, 2),
            "recorded_at_utc": utc_now(),
            **ar_clean,
        }
        rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return rec

    except Exception as exc:
        tb = traceback.format_exc()
        err_rec = {
            "suite": suite_name, "benchmark": bmark, "task_id": tid, "agent": out_arm, "model": model_name,
            "status": "execution_error", "error": f"{type(exc).__name__}: {exc}",
            "traceback_tail": tb[-1200:], "final_score": 0.0, "passed": False,
            "wall_time_s": round(time.monotonic() - t_ep0, 2), "total_tokens": 0,
            "recorded_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(err_rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return err_rec
    finally:
        cleanup_env(ctx)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", required=True, choices=["osworld_v50", "osworld_all369", "osworld_v2_sys36", "osworld_v2_all"])
    parser.add_argument("--agents", nargs="+", required=True, choices=ALL_ARMS)
    parser.add_argument("--task-ids", nargs="*", default=None)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-steps", type=int, default=90)
    parser.add_argument("--timeout", type=int, default=720)
    parser.add_argument("--image", default="deepseek-harness-zen:latest")
    parser.add_argument("--model", default="hy4", choices=["hy4", "hy3"])
    parser.add_argument("--force-rerun", action="store_true")
    args = parser.parse_args()

    judge_creds = {**resolve_gateway_credentials("hy4", "hy4"), "family": "hy4", "model": "hy4"}
    creds = {**judge_creds, "model": args.model}
    image_id = resolve_image_id(args.image)

    if args.suite == "osworld_v50":
        bmark = "osworld"
        catalog = load_osworld_369_catalog()
        all_tids = load_osworld_v50(catalog)
    elif args.suite == "osworld_all369":
        bmark = "osworld"
        catalog = load_osworld_369_catalog()
        all_tids = list(catalog["order"])
    elif args.suite == "osworld_v2_sys36":
        bmark = "osworld_v2"
        all_tids = list(OSWORLD_V2_SYS36)
        catalog = {"tasks": {t: {"task_id": t} for t in all_tids}, "order": all_tids}
    else:
        bmark = "osworld_v2"
        all_tids = list(OSWORLD_V2_ALL108)
        catalog = {"tasks": {t: {"task_id": t} for t in all_tids}, "order": all_tids}

    target_tids = [t for t in all_tids if (not args.task_ids or t in set(args.task_ids))]
    suite_dir = CLEAN_RUNS_ROOT / args.suite
    scratch_root = Path("/var/tmp/clean-v2-scratch")
    suite_dir.mkdir(parents=True, exist_ok=True)
    scratch_root.mkdir(parents=True, exist_ok=True)

    print(f"[{utc_now()}] CLEAN_V2 Suite={args.suite} ({len(target_tids)} tasks) | Model={args.model} | Arms={args.agents} | Workers={args.workers} | Timeout={args.timeout}s | Steps={args.max_steps}", flush=True)

    for arm in args.agents:
        out_arm = arm if args.model == "hy4" else re.sub(r"_hy4$", f"_{args.model}", arm)
        configure_zen_hooks_for_arm(arm)
        t_a0 = time.monotonic()
        print(f"\n=== Running {out_arm} (base={arm}, model={args.model}) on {args.suite} ({len(target_tids)} tasks) ===", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    run_episode,
                    suite_name=args.suite, bmark=bmark, arm=arm, out_arm=out_arm, model_name=args.model,
                    tid=tid, catalog=catalog, creds=creds, judge_creds=judge_creds,
                    image=args.image, image_id=image_id,
                    suite_dir=suite_dir, scratch_root=scratch_root,
                    max_steps=args.max_steps, timeout_s=args.timeout, force_rerun=args.force_rerun,
                ): tid
                for tid in target_tids
            }
            for fut in as_completed(futs):
                tid = futs[fut]
                rec = fut.result()
                s = update_suite_summary(suite_dir, out_arm, args.suite, all_tids)
                print(
                    f"  [{out_arm}] tid={tid} score={rec.get('final_score')} passed={rec.get('passed')} "
                    f"wall={rec.get('wall_time_s')}s | progress={s['tasks_completed']}/{s['tasks_total']} "
                    f"bin={s['binary_pct_on_completed']}% mean={s['mean_score_pct_on_completed']}%",
                    flush=True,
                )
        s_final = update_suite_summary(suite_dir, out_arm, args.suite, all_tids)
        print(f"=== Completed {out_arm} in {round(time.monotonic() - t_a0, 1)}s: {json.dumps(s_final)} ===", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
