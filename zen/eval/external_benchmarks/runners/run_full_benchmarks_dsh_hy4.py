#!/usr/bin/env python3
"""Full-Denominator Multi-Benchmark Runner for `deepseek-harness` + `hy4` on Frozen `AgentOS`.

Executes complete official benchmark suites end-to-end inside isolated `agentos:latest`
containers using `@deepseek-ai/dsh-root` (`mode="middleware"`) + `hy4`, scored by each
benchmark's unmodified original Judge:
  - `officebench`      : 300 tasks (`OfficeBench` 9 original file/app evaluators)
  - `osworld_v2`       : 108 tasks (`OSWorld 2.0` isolated `Task_XXX.evaluate`, 5 GUI-bound retained in 108)
  - `osworld`          : 369 tasks (`OSWorld-Verified` isolated `desktop_env` getters + metrics, 27 GUI-bound retained in 369)
  - `swebench`         : 500 tasks (`SWE-bench Verified` isolated `FAIL_TO_PASS` + `PASS_TO_PASS` test patch judge)
  - `miniwob`          : 128 tasks (`MiniWoB++` official `registration.py` environments, `WOB_RAW_REWARD_GLOBAL`)
  - `spreadsheetbench` : 400 tasks (`SpreadsheetBench Verified` LibreOffice Calc recalc + `compare_workbooks`)
  - `officeworld`      : 180 tasks (`OfficeWorld` `computerrl` OOXML judges, 16 upstream-corrupt retained in 180)

All temporary container exports run on fast local `/tmp` and are cleaned in `finally:`,
while compact per-episode `record.json`, `os_telemetry.json`, and live `summary.json`
are persisted under `benchmarks/runs/<run_name>/<benchmark>/`.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import os
from pathlib import Path
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from typing import Any
import uuid

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from adapters.osworld_v2.adapter import GUI_BOUND_TASKS as V2_GUI_BOUND_TASKS
from adapters.osworld_v2.adapter import load_v2_task_metadata, setup_task_in_container as setup_v2_task
from agentos.benchmarks.officebench import actor_view as ob_actor_view, asset_plan as ob_asset_plan, load_tasks as load_ob_tasks
from agentos.benchmarks.officeworld import asset_plan as office_asset_plan, audit as audit_officeworld
from agentos.benchmarks.spreadsheetbench import actor_view as ssb_actor_view, asset_plan as ssb_asset_plan, load_tasks as load_ssb_tasks
from agentos.benchmarks.tasks import actor_view as canonical_actor_view, load_tasks
from harnesses.user_simulator_server import HostUserSimulatorServer
from judges.officebench.judge import judge_officebench_task
from judges.osworld_v2.judge import WEB_APP_HOSTNAMES, export_actor_paths, run_isolated_v2_judge
from judges.spreadsheetbench.judge import judge_spreadsheetbench_task
from scripts.benchmarks.run_benchmark import judge_officeworld_task, resolve_gateway_credentials
from scripts.benchmarks.run_multi_agent_experiment import (
    CLAUDE_DIR,
    CODEX_BIN,
    DSH_DIR,
    HARNESS_LOCKS,
    MINIWOB_HTML_DIR,
    NODE_DIR,
    OFFICEBENCH_JUDGE_IMAGE,
    _CDP_EVAL_HELPER,
    _harvest_os_telemetry,
    build_prompt,
    execute_harness_in_container,
    resolve_image_id,
    utc_now,
)

_SUMMARY_LOCK = threading.Lock()
_V2_SEMAPHORE = threading.Semaphore(4)
_BROWSER_SEMAPHORE = threading.Semaphore(10)


def load_miniwob_128_ids() -> list[str]:
    reg_txt = (ROOT / "data/upstream/miniwob/miniwob/registration.py").read_text(encoding="utf-8")
    ids = re.findall(r'id=["\']miniwob/([^"\']+)-v\d+["\']', reg_txt)
    seen: set[str] = set()
    ordered: list[str] = []
    for x in ids:
        if x not in seen:
            seen.add(x)
            ordered.append(x)
    if len(ordered) != 128:
        raise RuntimeError(f"Expected 128 official MiniWoB++ tasks, found {len(ordered)}")
    return ordered


def preload_benchmark_catalogs(benchmarks: list[str]) -> dict[str, dict[str, Any]]:
    catalogs: dict[str, dict[str, Any]] = {}
    for b in benchmarks:
        if b == "officebench":
            tasks = load_ob_tasks(ROOT / "data/upstream")
            catalogs[b] = {"tasks": {t["task_id"]: t for t in tasks}, "order": [t["task_id"] for t in tasks]}
        elif b == "spreadsheetbench":
            tasks = load_ssb_tasks(ROOT / "data/upstream")
            catalogs[b] = {"tasks": {t["task_id"]: t for t in tasks}, "order": [t["task_id"] for t in tasks]}
        elif b == "officeworld":
            tasks = load_tasks("officeworld", ROOT / "data/upstream/computerrl")
            audits = {t["task_id"]: audit_officeworld(t, ROOT / "data/upstream/officeworld-assets") for t in tasks}
            catalogs[b] = {
                "tasks": {t["task_id"]: t for t in tasks},
                "audits": audits,
                "order": [t["task_id"] for t in tasks],
            }
        elif b == "miniwob":
            ids = load_miniwob_128_ids()
            catalogs[b] = {"tasks": {tid: {"task_id": tid} for tid in ids}, "order": ids}
        elif b == "osworld_v2":
            ids = [f"{i:03d}" for i in range(1, 109)]
            catalogs[b] = {"tasks": {tid: {"task_id": tid} for tid in ids}, "order": ids}
        elif b == "osworld":
            from adapters.osworld.adapter import load_osworld_369_catalog
            catalogs[b] = load_osworld_369_catalog()
        elif b == "swebench":
            from adapters.swebench.adapter import load_swebench_500_catalog
            catalogs[b] = load_swebench_500_catalog()
        else:
            raise ValueError(f"Unsupported benchmark: {b}")
    return catalogs


def _make_blocked_record(
    *,
    bmark: str,
    tid: str,
    harness: str,
    model: str,
    mode: str,
    image: str,
    image_id: str,
    status: str,
    blocker_reason: str,
) -> dict[str, Any]:
    return {
        "benchmark": bmark,
        "task_id": tid,
        "status": status,
        "blocker_reason": blocker_reason,
        "harness": harness,
        "harness_lock": HARNESS_LOCKS[harness],
        "model": model,
        "mode": mode,
        "image": image,
        "image_id": image_id,
        "initial_score": 0.0,
        "final_score": 0.0,
        "passed": False,
        "exit_code": 0,
        "timed_out": False,
        "wall_time_s": 0.0,
        "turns": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "tool_call_count": 0,
        "tool_error_count": 0,
        "agentos_total_calls": 0,
        "os_syscall_calls": [],
        "agentos_compat_calls": [],
        "mcp_agentos_calls": [],
        "os_mirror_reads": 0,
        "os_telemetry": {},
        "recorded_at_utc": utc_now(),
    }


def _safe_slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:80]


def _should_retry_gateway(agent_res: dict[str, Any], tmp_ep: Path) -> bool:
    if agent_res.get("tool_call_count", 0) > 0:
        return False
    ev_txt = (tmp_ep / "events.jsonl").read_text(encoding="utf-8", errors="ignore") if (tmp_ep / "events.jsonl").is_file() else ""
    err_txt = (tmp_ep / "stderr.log").read_text(encoding="utf-8", errors="ignore") if (tmp_ep / "stderr.log").is_file() else ""
    blob = (ev_txt + "\n" + err_txt).lower()
    for pat in ("429", "too many requests", "rate limit", "502", "503", "504", "bad gateway", "service unavailable", "econnreset", "etimedout", "socket hang up", "fetch failed"):
        if pat in blob:
            return True
    return False


def run_single_benchmark_task(
    *,
    bmark: str,
    tid: str,
    catalog: dict[str, Any],
    harness: str,
    creds: dict[str, str],
    bmark_dir: Path,
    image: str,
    image_id: str,
    timeout_s: int,
    mode: str,
) -> dict[str, Any]:
    ep_dir = bmark_dir / "episodes" / _safe_slug(tid)
    rec_file = ep_dir / "record.json"
    if rec_file.is_file():
        try:
            cached = json.loads(rec_file.read_text(encoding="utf-8"))
            st = cached.get("status", "evaluated")
            img_ok = (cached.get("image_id") == image_id) or (bmark == "swebench" and str(cached.get("image_id", "")).startswith("sha256:"))
            if img_ok and cached.get("mode") == mode:
                if st.startswith("blocked_"):
                    return cached
                if st == "evaluated" and not (
                    cached.get("tool_call_count", 0) == 0 and not cached.get("passed") and cached.get("wall_time_s", 99) < 12.0
                ):
                    return cached
        except Exception:
            pass

    ep_dir.mkdir(parents=True, exist_ok=True)

    # Immediate deterministic handling of retained full-denominator boundary/upstream-corrupt tasks
    if bmark == "osworld_v2" and tid in V2_GUI_BOUND_TASKS:
        rec = _make_blocked_record(
            bmark=bmark, tid=tid, harness=harness, model=creds["model"], mode=mode,
            image=image, image_id=image_id, status="blocked_gui_bound", blocker_reason=V2_GUI_BOUND_TASKS[tid],
        )
        rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rec

    if bmark == "officeworld":
        ow_audit = catalog["audits"][tid]
        if not ow_audit["asset_mapping"] or not ow_audit["input_format_valid"]:
            rec = _make_blocked_record(
                bmark=bmark, tid=tid, harness=harness, model=creds["model"], mode=mode,
                image=image, image_id=image_id, status="blocked_upstream_corrupt_input",
                blocker_reason="; ".join(ow_audit.get("blockers") or ["corrupt upstream input"]),
            )
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec

    if bmark == "osworld":
        osw_entry = catalog["tasks"][tid]
        if osw_entry.get("blocker_status"):
            rec = _make_blocked_record(
                bmark=bmark, tid=tid, harness=harness, model=creds["model"], mode=mode,
                image=image, image_id=image_id,
                status=str(osw_entry["blocker_status"]),
                blocker_reason=str(osw_entry.get("blocker_reason") or "GUI-bound task"),
            )
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec

    if bmark == "osworld_v2" and tid in {"026", "041"}:
        rec = _make_blocked_record(
            bmark=bmark, tid=tid, harness=harness, model=creds["model"], mode=mode,
            image=image, image_id=image_id, status="blocked_external_service",
            blocker_reason="Requires external self-hosted GitLab server (GITLAB_URL / GITLAB_PRIVATE_TOKEN); retained in 108 denominator",
        )
        rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rec

    v2_acquired = False
    browser_acquired = False
    if bmark == "osworld_v2":
        _V2_SEMAPHORE.acquire()
        v2_acquired = True
    if bmark in {"miniwob", "osworld_v2"}:
        _BROWSER_SEMAPHORE.acquire()
        browser_acquired = True

    local_tmp_base = Path("/data/tmp") if Path("/data/tmp").is_dir() else None
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"fep-{bmark[:5]}-{_safe_slug(tid)[:16]}-", dir=local_tmp_base))
    cname = re.sub(r"[^a-z0-9.-]+", "-", f"fb-{bmark[:4]}-{tid[:16]}-{uuid.uuid4().hex[:6]}".lower()).strip("-")
    user_sim_server: HostUserSimulatorServer | None = None
    user_sim_sock_dir: Path | None = None

    try:
        add_hosts = [
            "--add-host", "huggingface.co:127.0.0.1",
            "--add-host", "cdn-lfs.huggingface.co:127.0.0.1",
            "--add-host", "github.com:127.0.0.1",
            "--add-host", "raw.githubusercontent.com:127.0.0.1",
            "--add-host", "modelscope.cn:127.0.0.1",
        ]
        if bmark == "osworld_v2":
            add_hosts.extend([
                "--add-host", "www.sui-xiang.net:222.167.34.121",
                "--add-host", "sui-xiang.com:222.167.34.121",
            ])
            for h in WEB_APP_HOSTNAMES:
                add_hosts.extend(["--add-host", f"{h}:host-gateway"])

        mounts = [
            "-v", f"{NODE_DIR}:/opt/node:ro",
            "-v", f"{DSH_DIR}:/opt/dsh:ro",
            "-v", f"{CODEX_BIN}:/opt/codex/codex:ro",
            "-v", f"{CLAUDE_DIR}:/opt/claude-code:ro",
        ]
        if bmark == "miniwob":
            mounts.extend(["-v", f"{MINIWOB_HTML_DIR}:/opt/miniwob-html:ro"])
        if bmark == "officebench":
            ob_apps_dir = ROOT / "data/upstream/OfficeBench-main/apps"
            mounts.extend(["-v", f"{ob_apps_dir}:/apps:ro"])
        if bmark == "osworld_v2":
            freecad_dir = Path("/data/tmp/freecad-debs")
            if freecad_dir.is_dir():
                mounts.extend(["-v", f"{freecad_dir}:/opt/freecad-debs:ro"])
            v2_meta = load_v2_task_metadata(tid)
            if isinstance(v2_meta.get("user_simulator"), dict):
                user_sim_sock_dir = Path(tempfile.mkdtemp(prefix=f"usim-{tid}-"))
                sock_path = user_sim_sock_dir / "user_ask.sock"
                user_sim_server = HostUserSimulatorServer(
                    socket_path=sock_path,
                    sim_cfg=v2_meta["user_simulator"],
                    instruction=str(v2_meta.get("instruction") or ""),
                    creds=creds,
                    history_path=ep_dir / "user_sim.jsonl",
                )
                user_sim_server.start()
                mounts.extend(["-v", f"{sock_path}:/run/agentos/user_ask.sock"])

        net_flag = "bridge"
        container_img = image_id
        if bmark == "swebench":
            from adapters.swebench.adapter import ensure_epoch_image_pulled, swe_agentos_mounts
            container_img = ensure_epoch_image_pulled(catalog["tasks"][tid]["epoch_image"])
            mounts.extend(swe_agentos_mounts())

        subprocess.run(
            [
                "docker", "run", "-d", "--name", cname, "--network", net_flag,
                "--add-host", "host.docker.internal:host-gateway", *add_hosts,
                "--shm-size", "512m", *mounts,
                "--entrypoint", "/bin/sleep", container_img, "infinity",
            ],
            check=True, capture_output=True, timeout=60,
        )
        subprocess.run(
            [
                "docker", "exec", "-u", "0", cname, "/bin/sh", "-c",
                "mkdir -p /workspace /home/agent/Desktop /home/user/Desktop /home/user/Downloads /home/user/Documents "
                "&& chown -R 1000:1000 /workspace /home/agent /home/user",
            ],
            check=True, capture_output=True, timeout=30,
        )

        default_workdir = "/workspace"
        setup_ctx: dict[str, Any] = {}

        # 1. Task Setup
        if bmark == "spreadsheetbench":
            task = catalog["tasks"][tid]
            public_task = ssb_actor_view(task)
            plan = ssb_asset_plan(task, ROOT / "data/upstream")
            subprocess.run(["docker", "cp", plan["init"], f"{cname}:{plan['guest_path']}"], check=True)
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/chown", "1000:1000", plan["guest_path"]], check=True)
            setup_ctx = {"task": task, "plan": plan}

        elif bmark == "officeworld":
            task = catalog["tasks"][tid]
            public_task = canonical_actor_view(task)
            plan = office_asset_plan(task, ROOT / "data/upstream/officeworld-assets")
            public_task["inputs"] = [{"path": item["guest_path"]} for item in plan["inputs"]]
            for item in plan["inputs"]:
                parent = str(Path(item["guest_path"]).parent)
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/mkdir", "-p", parent], check=True)
                subprocess.run(["docker", "cp", item["source"], f"{cname}:{item['guest_path']}"], check=True)
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/chown", "-R", "1000:1000", parent], check=True)
            setup_ctx = {"task": task, "plan": plan}

        elif bmark == "officebench":
            task = catalog["tasks"][tid]
            public_task = ob_actor_view(task)
            plan = ob_asset_plan(task, ROOT / "data/upstream")
            default_workdir = "/testbed"
            subprocess.run(
                ["docker", "exec", "-u", "0", cname, "/bin/mkdir", "-p", "/testbed/data", "/testbed/emails", "/testbed/calendar"],
                check=True,
            )
            if plan.get("testbed"):
                subprocess.run(["docker", "cp", f"{plan['testbed']}/.", f"{cname}:/testbed/"], check=True)
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/chown", "-R", "1000:1000", "/testbed"], check=True)
            setup_ctx = {"task": task, "plan": plan}

        elif bmark == "miniwob":
            if tid.startswith("flight."):
                mw_url = f"http://127.0.0.1:18890/{tid.replace('.', '/')}/wrapper.html"
            else:
                mw_url = f"http://127.0.0.1:18890/miniwob/{tid}.html"
            init_js = (
                f"Math.seedrandom('agentos-{tid}-v1'); "
                "if (typeof core !== 'undefined') { "
                "  core.EPISODE_MAX_TIME = 300000; "
                "  if (core.EP_TIMER) clearTimeout(core.EP_TIMER); "
                "  if (typeof core.startEpisodeReal === 'function') core.startEpisodeReal(); "
                "} "
                "document.querySelector('#query') ? document.querySelector('#query').innerText : (window.UTTERANCE_GLOBAL || '');"
            )
            setup_cmd = (
                "nohup python3 -m http.server 18890 --bind 127.0.0.1 --directory /opt/miniwob-html >/tmp/mw.log 2>&1 & "
                "sleep 0.5 && "
                f"/usr/local/bin/os mut web://active '{{\"op\":\"open\",\"url\":\"{mw_url}\"}}' >/dev/null"
            )
            subprocess.run(["docker", "exec", cname, "/bin/bash", "-lc", setup_cmd], check=True, timeout=45)
            q_raw = subprocess.check_output(
                ["docker", "exec", cname, "/usr/bin/python3", "-c", _CDP_EVAL_HELPER, init_js],
                text=True, timeout=20,
            ).strip()
            q_text = json.loads(q_raw) if q_raw.startswith('"') else q_raw
            public_task = {"instruction": str(q_text or f"Complete the MiniWoB task: {tid}"), "miniwob_url": mw_url}

        elif bmark == "osworld_v2":
            setup_info = setup_v2_task(tid, cname, tmp_ep)
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "chown -R 1000:1000 /home/user /workspace 2>/dev/null || true"], check=False)
            public_task = dict(setup_info["public_task"])
            if user_sim_server is not None:
                user_sim_server.instruction = public_task["instruction"]
                public_task["has_user_simulator"] = True
            setup_ctx = {"setup_cache_dir": Path(setup_info["cache_dir"])}

        elif bmark == "osworld":
            from adapters.osworld.adapter import setup_osworld_task_in_container
            setup_info = setup_osworld_task_in_container(catalog["tasks"][tid], cname, tmp_ep)
            public_task = setup_info["public_task"]
            default_workdir = setup_info.get("default_workdir", "/home/user")
            setup_ctx = setup_info

        elif bmark == "swebench":
            from adapters.swebench.adapter import setup_swebench_task_in_container
            setup_info = setup_swebench_task_in_container(catalog["tasks"][tid], cname, tmp_ep)
            public_task = setup_info["public_task"]
            default_workdir = "/testbed"
            setup_ctx = setup_info

        # Reset AgentMonitor telemetry right before agent starts
        subprocess.run(
            ["docker", "exec", cname, "/usr/local/bin/os", "mut", "sys://telemetry", '{"action":"reset"}'],
            capture_output=True, check=False, timeout=15,
        )

        # 2. Run Agent Harness with Gateway Backoff Retry
        prompt_text = build_prompt(public_task, mode=mode)
        if bmark == "officebench":
            prompt_text = (
                "OfficeBench Public App Directory Layout (`/apps` & `/testbed`):\n"
                "- Documents / spreadsheets / PDFs / output files: `/testbed/data/`\n"
                "- User calendars: `/testbed/calendar/<Username>.ics` (standard iCalendar VEVENT)\n"
                "- User mailboxes: `/testbed/emails/<Username>/<Subject>.eml` (saved under recipient and sender folders)\n\n"
                + prompt_text
            )
        agent_res = execute_harness_in_container(
            harness=harness,
            cname=cname,
            prompt_text=prompt_text,
            creds=creds,
            task_out=tmp_ep,
            timeout_s=timeout_s,
            mode=mode,
            default_workdir=default_workdir,
        )
        for backoff_s in (5.0, 12.0, 25.0, 45.0):
            if _should_retry_gateway(agent_res, tmp_ep):
                time.sleep(backoff_s + random.uniform(0.0, 3.0))
                agent_res = execute_harness_in_container(
                    harness=harness,
                    cname=cname,
                    prompt_text=prompt_text,
                    creds=creds,
                    task_out=tmp_ep,
                    timeout_s=timeout_s,
                    mode=mode,
                    default_workdir=default_workdir,
                )
            else:
                break

        # Harvest OS telemetry into durable ep_dir
        os_telemetry = _harvest_os_telemetry(cname, ep_dir)

        # 3. Run Isolated Original Judge
        judge_message = ""
        if bmark == "spreadsheetbench":
            plan = setup_ctx["plan"]
            task = setup_ctx["task"]
            recalc = subprocess.run(
                [
                    "docker", "exec", cname, "/bin/bash", "-lc",
                    "rm -rf /tmp/recalc && mkdir -p /tmp/recalc && "
                    f"soffice --headless -env:UserInstallation=file:///tmp/lo-recalc --calc --convert-to 'xlsx:Calc MS Excel 2007 XML' "
                    f"--outdir /tmp/recalc {plan['guest_path']} >/tmp/recalc.log 2>&1; "
                    "test -f /tmp/recalc/spreadsheet.xlsx",
                ],
                capture_output=True, text=True, check=False, timeout=90,
            )
            produced = tmp_ep / "final_result.xlsx"
            guest_res = "/tmp/recalc/spreadsheet.xlsx" if recalc.returncode == 0 else plan["guest_path"]
            subprocess.run(["docker", "cp", f"{cname}:{guest_res}", str(produced)], capture_output=True, check=False)
            jres = judge_spreadsheetbench_task(task, plan["reference"], produced, ROOT, image, tmp_ep, "final")
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_message = str(jres.get("message") or "")

        elif bmark == "officeworld":
            jres = judge_officeworld_task(setup_ctx["task"], setup_ctx["plan"], cname, image_id, tmp_ep, "final")
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_message = str(jres.get("reason") or "")

        elif bmark == "officebench":
            if agent_res.get("final_text", "").strip():
                subprocess.run(
                    [
                        "docker", "exec", "-i", cname, "/bin/bash", "-lc",
                        "mkdir -p /testbed/data && test -s /testbed/data/answer.txt || cat > /testbed/data/answer.txt",
                    ],
                    input=agent_res["final_text"].strip(), text=True, check=False, timeout=15,
                )
            tb_final = tmp_ep / "final_testbed"
            tb_final.mkdir(parents=True, exist_ok=True)
            subprocess.run(["docker", "cp", f"{cname}:/testbed/.", str(tb_final)], check=True, capture_output=True, timeout=60)
            jres = judge_officebench_task(
                setup_ctx["task"],
                tb_final,
                ROOT,
                OFFICEBENCH_JUDGE_IMAGE,
                tmp_ep,
                "final",
                initial_dir=setup_ctx["plan"].get("testbed"),
            )
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_message = str(jres.get("message") or "")

        elif bmark == "miniwob":
            eval_js = "JSON.stringify({done: Boolean(window.WOB_DONE_GLOBAL), raw: Number(window.WOB_RAW_REWARD_GLOBAL || 0)})"
            try:
                out_mw = subprocess.check_output(
                    ["docker", "exec", cname, "/usr/bin/python3", "-c", _CDP_EVAL_HELPER, eval_js],
                    text=True, timeout=15,
                ).strip()
                mw_state = json.loads(json.loads(out_mw))
                raw_r = float(mw_state.get("raw", 0.0))
                done_b = bool(mw_state.get("done", False))
                passed = done_b and (raw_r > 0.0)
                final_score = max(0.0, raw_r) if done_b else 0.0
                judge_message = f"done={done_b}, raw={raw_r}"
            except Exception as exc:
                passed = False
                final_score = 0.0
                judge_message = f"cdp_eval_err: {exc}"

        elif bmark == "osworld_v2":
            snap_final = tmp_ep / "snap_final"
            export_actor_paths(cname, snap_final)
            jres = run_isolated_v2_judge(
                tid, snap_final, image=image_id, setup_cache_dir=setup_ctx["setup_cache_dir"], llm_config=creds
            )
            final_score = float(jres["score"])
            passed = abs(final_score - 1.0) < 1e-9
            judge_message = str(jres.get("judge_error") or "")

        elif bmark == "osworld":
            from judges.osworld.judge import judge_osworld_task
            jres = judge_osworld_task(catalog["tasks"][tid], cname, agent_res, tmp_ep, image_id, creds)
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_message = str(jres.get("message") or "")

        elif bmark == "swebench":
            from judges.swebench.judge import judge_swebench_task
            jres = judge_swebench_task(catalog["tasks"][tid], cname, tmp_ep, container_img)
            if jres.get("model_patch"):
                (ep_dir / "model.patch").write_text(str(jres["model_patch"]), encoding="utf-8")
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_message = str(jres.get("message") or "")

        record = {
            "benchmark": bmark,
            "task_id": tid,
            "status": "evaluated",
            "harness": harness,
            "harness_lock": HARNESS_LOCKS[harness],
            "model": creds["model"],
            "mode": mode,
            "image": image,
            "image_id": container_img,
            "initial_score": 0.0,
            "final_score": round(final_score, 4),
            "passed": passed,
            "judge_message": judge_message[:500],
            "os_telemetry": os_telemetry,
            "recorded_at_utc": utc_now(),
            **agent_res,
        }
        rec_file.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return record

    except Exception as exc:
        tb = traceback.format_exc()
        err_rec = _make_blocked_record(
            bmark=bmark, tid=tid, harness=harness, model=creds["model"], mode=mode,
            image=image, image_id=image_id, status="error_runtime",
            blocker_reason=f"{type(exc).__name__}: {exc}",
        )
        err_rec["traceback_tail"] = tb[-1200:]
        rec_file.write_text(json.dumps(err_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return err_rec

    finally:
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
        if user_sim_server is not None:
            user_sim_server.close()
        if user_sim_sock_dir is not None:
            shutil.rmtree(user_sim_sock_dir, ignore_errors=True)
        shutil.rmtree(tmp_ep, ignore_errors=True)
        if browser_acquired:
            _BROWSER_SEMAPHORE.release()
        if v2_acquired:
            _V2_SEMAPHORE.release()


def write_benchmark_summary(bmark: str, total_denominator: int, bmark_dir: Path) -> dict[str, Any]:
    eps_dir = bmark_dir / "episodes"
    records: list[dict[str, Any]] = []
    if eps_dir.is_dir():
        for rf in sorted(eps_dir.glob("*/record.json")):
            try:
                records.append(json.loads(rf.read_text(encoding="utf-8")))
            except Exception:
                pass

    n_done = len(records)
    n_eval = sum(1 for r in records if r.get("status") == "evaluated")
    n_blocked = sum(1 for r in records if str(r.get("status", "")).startswith("blocked_"))
    n_err = sum(1 for r in records if r.get("status") == "error_runtime")
    n_pass = sum(1 for r in records if r.get("passed"))
    sum_score = sum(float(r.get("final_score", 0.0)) for r in records)
    eval_rows = [r for r in records if r.get("status") == "evaluated"]

    summary = {
        "updated_at_utc": utc_now(),
        "benchmark": bmark,
        "official_denominator": total_denominator,
        "completed_records": n_done,
        "remaining_tasks": max(0, total_denominator - n_done),
        "evaluated_count": n_eval,
        "blocked_count": n_blocked,
        "runtime_error_count": n_err,
        "passed_binary": n_pass,
        "pass_rate_full_denominator": round(n_pass / total_denominator, 4) if total_denominator else 0.0,
        "pass_rate_pct": round(100.0 * n_pass / total_denominator, 2) if total_denominator else 0.0,
        "mean_score_full_denominator": round(sum_score / total_denominator, 4) if total_denominator else 0.0,
        "mean_score_pct": round(100.0 * sum_score / total_denominator, 2) if total_denominator else 0.0,
        "pass_rate_over_evaluated": round(n_pass / n_eval, 4) if n_eval else 0.0,
        "mean_wall_time_s": round(statistics.mean(r["wall_time_s"] for r in eval_rows), 2) if eval_rows else 0.0,
        "mean_total_tokens": round(statistics.mean(r["total_tokens"] for r in eval_rows), 1) if eval_rows else 0.0,
        "timeouts": sum(1 for r in eval_rows if r.get("timed_out")),
        "total_os_syscall_calls": sum(len(r.get("os_syscall_calls") or []) for r in eval_rows),
        "total_mcp_agentos_calls": sum(len(r.get("mcp_agentos_calls") or []) for r in eval_rows),
        "os_monitor_summary": {
            "total_os_calls_tracked": sum(((r.get("os_telemetry") or {}).get("calls") or {}).get("total", 0) for r in eval_rows),
            "total_context_emitted_chars": sum(((r.get("os_telemetry") or {}).get("context") or {}).get("emitted_chars", 0) for r in eval_rows),
            "total_context_saved_chars": sum(((r.get("os_telemetry") or {}).get("context") or {}).get("saved_chars", 0) for r in eval_rows),
            "total_anomalies_detected": sum(((r.get("os_telemetry") or {}).get("anomalies") or {}).get("total", 0) for r in eval_rows),
            "total_error_recoveries": sum(((r.get("os_telemetry") or {}).get("calls") or {}).get("error_recoveries", 0) for r in eval_rows),
        },
    }
    with _SUMMARY_LOCK:
        (bmark_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--benchmarks",
        default="miniwob,officeworld,officebench,osworld_v2,spreadsheetbench",
        help="Comma-separated list of benchmarks to run in full",
    )
    parser.add_argument("--tasks", default=None, help="Optional comma-separated task IDs for smoke testing")
    parser.add_argument("--harness", default="deepseek-harness")
    parser.add_argument("--mode", default="middleware", choices=("middleware", "vanilla", "pure_linux"))
    parser.add_argument("--model", default="hy4")
    parser.add_argument("--family", default="hy4")
    parser.add_argument("--image", default="agentos:latest")
    parser.add_argument("--timeout", type=int, default=420)
    parser.add_argument("--workers", type=int, default=14)
    parser.add_argument("--run-root", type=Path, default=ROOT / "runs/full-dsh-hy4-20261203")
    args = parser.parse_args()

    creds = resolve_gateway_credentials(family=args.family, model=args.model)
    image_id = resolve_image_id(args.image)
    benchmarks = [b.strip() for b in args.benchmarks.split(",") if b.strip()]
    catalogs = preload_benchmark_catalogs(benchmarks)
    args.run_root.mkdir(parents=True, exist_ok=True)

    task_filter = {x.strip() for x in args.tasks.split(",") if x.strip()} if args.tasks else None

    per_bmark_jobs: dict[str, list[tuple[str, str]]] = {b: [] for b in benchmarks}
    denoms: dict[str, int] = {}
    for b in benchmarks:
        order = catalogs[b]["order"]
        denoms[b] = len(order)
        (args.run_root / b).mkdir(parents=True, exist_ok=True)
        for tid in order:
            if task_filter is None or tid in task_filter:
                per_bmark_jobs[b].append((b, tid))

    # Round-robin interleave across benchmarks when >1 benchmark is passed so semaphores never starve workers
    jobs: list[tuple[str, str]] = []
    if len(benchmarks) <= 1:
        for b in benchmarks:
            jobs.extend(per_bmark_jobs[b])
    else:
        max_len = max((len(v) for v in per_bmark_jobs.values()), default=0)
        for i in range(max_len):
            for b in benchmarks:
                if i < len(per_bmark_jobs[b]):
                    jobs.append(per_bmark_jobs[b][i])

    print(
        f"[START] Full Benchmark Runner | harness={args.harness} mode={args.mode} model={args.model} "
        f"workers={args.workers} total_jobs={len(jobs)} benchmarks={denoms}",
        flush=True,
    )

    done_by_b: dict[str, int] = {b: 0 for b in benchmarks}
    pass_by_b: dict[str, int] = {b: 0 for b in benchmarks}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        fut_map = {
            pool.submit(
                run_single_benchmark_task,
                bmark=b,
                tid=tid,
                catalog=catalogs[b],
                harness=args.harness,
                creds=creds,
                bmark_dir=args.run_root / b,
                image=args.image,
                image_id=image_id,
                timeout_s=600 if b in {"osworld_v2", "osworld", "swebench"} else args.timeout,
                mode=args.mode,
            ): (b, tid)
            for b, tid in jobs
        }
        for idx, fut in enumerate(as_completed(fut_map), 1):
            b, tid = fut_map[fut]
            rec = fut.result()
            done_by_b[b] += 1
            if rec.get("passed"):
                pass_by_b[b] += 1
            if done_by_b[b] % 5 == 0 or done_by_b[b] == denoms[b] or task_filter is not None:
                s = write_benchmark_summary(b, denoms[b], args.run_root / b)
                prog = f"{s['passed_binary']}/{s['completed_records']} (denom={denoms[b]})"
            else:
                prog = f"{pass_by_b[b]}/{done_by_b[b]}"
            print(
                f"[{idx:04d}/{len(jobs):04d}] {b:<16} | {tid:<28} | st={rec.get('status','?'):<12} "
                f"pass={str(rec.get('passed')):<5} score={rec.get('final_score',0):.2f} "
                f"t={rec.get('wall_time_s',0):.1f}s tok={rec.get('total_tokens',0)} | {b}:{prog}",
                flush=True,
            )

    overall = {}
    for b in benchmarks:
        overall[b] = write_benchmark_summary(b, denoms[b], args.run_root / b)
    (args.run_root / "overall_summary.json").write_text(
        json.dumps({"updated_at_utc": utc_now(), "harness": args.harness, "model": args.model, "benchmarks": overall}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("\n=== BATCH COMPLETE ===", flush=True)
    print(json.dumps(overall, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
