#!/usr/bin/env python3
"""Unified Multi-Benchmark & Controlled-Ablation Evaluation Runner for Zen (`python3 -m zen.eval.run_suite`).

Supports all twelve benchmark splits and all seven controlled `Dispatcher · Anchor · Verifier` ablation arms
under matched model backbones, air-gapped containers, and unmodified upstream evaluators:
  - `gcbench`            (440 tasks, 330s)
  - `opencomputer`       (900 tasks, 420s)
  - `osworld_v2`         (108 tasks, 1800s)
  - `osworld_v1_full369` (369 tasks + 361 `osworld_verified` subset, 600s)
  - `officeworld`        (180 tasks, 420s)
  - `officebench`        (300 tasks, 420s)
  - `swebench_verified`  (500 tasks, 900s, `tier2_desktop=False`)
  - `terminal_bench_2`   (89 tasks, 600s, `tier2_desktop=False`)
  - `skillsbench`        (87 paired tasks, 600s: `no_skills` & `curated_skills`)
  - `swe_skills_bench`   (98 paired commits, 600s: `no_skills` & `static_skill_md`)
  - `miniwob_plusplus`   (128 environments, 180s, zero-shot)
"""
from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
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
import tomllib
import traceback
from typing import Any
import uuid
import yaml

ZEN_REPO = Path(__file__).resolve().parents[2]
AGENTICOS_ROOT = ZEN_REPO.parent
BENCH_REPO = AGENTICOS_ROOT / "benchmarks"
CEPH_REPOS = BENCH_REPO / "data/cache_2026/2026-repos"
OC_REPO = CEPH_REPOS / "OpenComputer"
GVC_REPO = BENCH_REPO / "data/upstream/gui-vs-cli"
GVC_HF_JSONL = BENCH_REPO / "data/upstream/gui-vs-cli-hf/tasks.jsonl"
TB2_REPO = CEPH_REPOS / "terminal-bench-2"
SB_REPO = CEPH_REPOS / "skillsbench"
SWESK_REPO = CEPH_REPOS / "SWE-Skills-Bench"
CEPH_SWESK_REPOS = BENCH_REPO / "data/cache_2026/swesk_repos"
MINIWOB_HTML_DIR = BENCH_REPO / "data/upstream/miniwob/miniwob/html"
OFFICEBENCH_UPSTREAM = BENCH_REPO / "data/upstream/OfficeBench-main"
OFFICEBENCH_JUDGE_IMAGE = "agentos-officebench-judge:0.1.0"

for p in (ZEN_REPO, BENCH_REPO, BENCH_REPO / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from zen.agent.runner import (  # noqa: E402
    WMCTRL_XDOTOOL_SHIM_PY,
    ZEN_CTL_DISPATCH_SHIM_SH,
    run_zen_episode,
    write_container_root_file,
)
from zen.eval.baselines.stateact import run_stateact_on_container  # noqa: E402
from zen.eval.suite_helpers import (  # noqa: E402
    ABLATION_ARMS,
    ASK_USER_HELPER_PY,
    GVC_WORKFLOW_MAP,
    NODE_REAL,
    PULL_LOCK,
    PYAUTOGUI_SHIM_PY,
    SETUP_AST_LOCK,
    build_public_prompt,
    decontaminate_container,
    ensure_data_disk_headroom,
    ensure_gui_desktop_image_loaded,
    ensure_x11_99,
    extract_v2_user_simulator_cfg,
    make_stateful_user_sim_responder,
    materialize_visual_windows,
    resolve_image_id,
    run_harbor_verifier,
    runtime_zen_mounts,
    safe_slug,
    task_spec_sha256,
    utc_now,
    write_standard_summary_and_csv,
)
from scripts.benchmarks.run_benchmark import (  # noqa: E402
    judge_officeworld_task,
    resolve_gateway_credentials,
)

_HEAVY_V2_DISK_SEM = threading.Semaphore(1)
_JUDGE_SNAP_SEM = threading.Semaphore(2)
_IMG_LOCKS: dict[str, threading.Lock] = {}
_IMG_LOCK_GUARD = threading.Lock()


def _resolve_ablation_kwargs(ablation_arm: str | None, tier2_desktop: bool = True) -> dict[str, Any]:
    base = dict(ABLATION_ARMS.get(ablation_arm or "arm5_full_zen", ABLATION_ARMS["arm5_full_zen"]))
    base["tier2_desktop"] = tier2_desktop and bool(base.get("enable_dispatcher", True))
    return base


def _agent_label(agent: str, ablation_arm: str | None, skill_mode: str | None = None) -> str:
    if agent != "zen":
        return agent
    if ablation_arm and ablation_arm != "arm5_full_zen":
        return f"zen_{ablation_arm}"
    if skill_mode:
        return f"zen_{skill_mode}"
    return "zen"


# ==============================================================================
# 1. GCBench (440) & OpenComputer (900)
# ==============================================================================
LIBREOFFICE_RELOAD_MODES = {
    "libreoffice_calc": "--calc",
    "libreoffice_impress": "--impress",
    "libreoffice_writer": "--writer",
    "libreoffice_draw": "--draw",
}


def _build_gvc_oc_asset_locator() -> tuple[dict[str, Path], dict[str, Path]]:
    task_env_dirs: dict[str, Path] = {}
    file_fallbacks: dict[str, Path] = {}
    for root in (GVC_REPO / "task_generator/tasks", OC_REPO / "task_generator/tasks", OC_REPO / "task_generator/tasks_grounding"):
        if not root.is_dir():
            continue
        for tdir in sorted(root.iterdir()):
            env_dir = tdir / "env"
            if not env_dir.is_dir():
                continue
            task_env_dirs.setdefault(tdir.name, env_dir)
            for dirpath, _, filenames in os.walk(env_dir):
                for fn in filenames:
                    fp = Path(dirpath) / fn
                    rel = fp.relative_to(env_dir).as_posix()
                    file_fallbacks.setdefault(rel, fp)
                    file_fallbacks.setdefault(fn, fp)
    return task_env_dirs, file_fallbacks


def _stage_gvc_oc_files(sandbox: Any, task: dict[str, Any], task_env_dirs: dict[str, Path], file_fallbacks: dict[str, Path]) -> None:
    files = ((task.get("env") or {}).get("files")) or []
    tid = task["id"]
    primary = GVC_REPO / "task_generator/tasks" / tid / "env"
    env_dir = primary if primary.is_dir() else task_env_dirs.get(tid)
    missing_any = False
    for entry in files:
        fname = entry["filename"]
        rpath = entry["sandbox_path"]
        sandbox.commands.run(f"mkdir -p {shlex.quote(str(Path(rpath).parent))}", timeout=10)
        src = (env_dir / fname) if (env_dir and (env_dir / fname).is_file()) else file_fallbacks.get(fname, file_fallbacks.get(Path(fname).name))
        if src and src.is_file():
            sandbox.files.write(rpath, src.read_bytes())
        else:
            missing_any = True
    if env_dir and (env_dir / "create_env.py").is_file() and (missing_any or not files):
        sandbox.files.write("/tmp/create_env.py", (env_dir / "create_env.py").read_text(encoding="utf-8"))
        try:
            sandbox.commands.run("python3 /tmp/create_env.py", timeout=120)
        except Exception:
            pass
    for entry in files:
        fname = str(entry.get("filename", ""))
        s_path = str(entry.get("sandbox_path", ""))
        if fname.startswith("setup_"):
            if s_path.endswith(".py"):
                sandbox.commands.run(f"python3 {shlex.quote(s_path)}", timeout=60)
            elif s_path.endswith(".sh"):
                sandbox.commands.run(f"bash {shlex.quote(s_path)}", timeout=60)


def _file_mtime_ns(cname: str, path: str | None) -> int:
    if not path:
        return 0
    p = subprocess.run(["docker", "exec", cname, "/usr/bin/stat", "-c", "%Y%N", path], text=True, capture_output=True, check=False)
    m = re.match(r"^(\d+)", (p.stdout or "").strip()) if p.returncode == 0 else None
    return int(m.group(1)) if m else 0


def _maybe_reload_lo(sandbox: Any, cname: str, app_name: str, task: dict[str, Any], pre_mtime: int) -> None:
    mode = LIBREOFFICE_RELOAD_MODES.get(app_name)
    rfiles = (task.get("env") or {}).get("reload_files") or []
    rpath = str(rfiles[0]) if rfiles else next((str(f["sandbox_path"]) for f in ((task.get("env") or {}).get("files") or []) if f.get("sandbox_path")), None)
    if not mode or not rpath:
        return
    if _file_mtime_ns(cname, rpath) > pre_mtime or pre_mtime == 0:
        q = shlex.quote(rpath)
        cmd = (
            "pkill -x soffice.bin 2>/dev/null || true; pkill -x soffice 2>/dev/null || true; sleep 1; "
            f"soffice {mode} '--accept=socket,host=localhost,port=2002;urp;' --norestore --nologo {q} >/tmp/lo_reload.log 2>&1 & sleep 4"
        )
        try:
            sandbox.commands.run(cmd, timeout=20)
        except Exception:
            pass


def run_gvc_or_oc_suite(
    *,
    suite: str,
    creds: dict[str, str],
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    timeout_s: int,
    max_turns: int,
    agent: str,
    ablation_arm: str | None,
    task_filter: set[str] | None,
    cross_reuse_dir: Path | None,
    force_rerun: bool,
) -> dict[str, Any]:
    if str(OC_REPO) not in sys.path:
        sys.path.insert(0, str(OC_REPO))
    import computer_env.backends.docker.runtime as oc_docker_rt
    from computer_env import create_env
    from evaluation.apps.base import AppContext
    from evaluation.apps.registry import get_app_spec
    from evaluation.runtime.run_config import DISPLAY_HEIGHT, DISPLAY_WIDTH
    import evaluation.runtime.verification as oc_verif

    orig_build = getattr(oc_docker_rt, "_zen_orig_build_argv", oc_docker_rt._build_docker_run_argv)
    oc_docker_rt._zen_orig_build_argv = orig_build

    def _patched_build_argv(*, options: Any, container_name: str) -> list[str]:
        argv = list(orig_build(options=options, container_name=container_name))
        mounts = runtime_zen_mounts() if agent == "zen" else []
        return argv[:-1] + mounts + [argv[-1]]

    oc_docker_rt._build_docker_run_argv = _patched_build_argv

    desktop_img = "gui-synth-env-desktop:latest"
    image_id = ensure_gui_desktop_image_loaded(desktop_img)
    task_env_dirs, file_fallbacks = _build_gvc_oc_asset_locator()

    if suite == "gcbench":
        all_tasks = [json.loads(ln) for ln in GVC_HF_JSONL.read_text(encoding="utf-8").splitlines() if ln.strip()]
        denom = 440
    else:
        all_tasks = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((OC_REPO / "task_generator/tasks").glob("*/task.json"))]
        denom = 900

    targets = [t for t in all_tasks if (task_filter is None or t["id"] in task_filter)]
    eff_denom = len(targets) if (task_filter is not None and ablation_arm is not None) else denom
    ag_lbl = _agent_label(agent, ablation_arm)
    abl_kw = _resolve_ablation_kwargs(ablation_arm, tier2_desktop=True)

    def _one(task: dict[str, Any]) -> dict[str, Any]:
        tid = task["id"]
        app_name = task["app"]
        wf_cat = GVC_WORKFLOW_MAP.get(app_name, "Other")
        spec_sha = task_spec_sha256(task)
        ep_dir = out_dir / "episodes" / safe_slug(tid)
        rec_file = ep_dir / "record.json"

        if not force_rerun and rec_file.is_file():
            try:
                c = json.loads(rec_file.read_text(encoding="utf-8"))
                if c.get("status") == "evaluated" and not (c.get("tool_call_count", 0) == 0 and not c.get("passed") and c.get("wall_time_s", 99) < 10.0):
                    return c
            except Exception:
                pass

        if not force_rerun and cross_reuse_dir is not None and ablation_arm is None:
            orecf = cross_reuse_dir / "episodes" / safe_slug(tid) / "record.json"
            if orecf.is_file():
                try:
                    orec = json.loads(orecf.read_text(encoding="utf-8"))
                    if orec.get("status") == "evaluated" and orec.get("task_spec_sha256") == spec_sha:
                        ep_dir.mkdir(parents=True, exist_ok=True)
                        reused = {**orec, "benchmark": suite, "agent": ag_lbl, "reused_identical_spec_sha256": True}
                        rec_file.write_text(json.dumps(reused, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                        return reused
                except Exception:
                    pass

        ep_dir.mkdir(parents=True, exist_ok=True)
        sandbox = None
        try:
            app_spec = get_app_spec(app_name)
            sandbox = create_env(
                backend="docker",
                timeout=timeout_s + 180,
                resolution=(DISPLAY_WIDTH, DISPLAY_HEIGHT),
                docker_image=desktop_img,
                docker_platform="linux/amd64",
                docker_shm_size="2g",
                docker_memory="6g",
                docker_cpus="2",
                docker_ready_timeout=90,
                app_name=app_name,
                docker_metadata={"benchmark": suite, "task_id": tid, "agent": ag_lbl},
            )
            cname = str(sandbox.container_id)
            subprocess.run(["docker", "update", "--pids-limit", "512", cname], capture_output=True, check=False, timeout=10)
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "rm -rf /home/user/verifiers 2>/dev/null || true"], capture_output=True, check=False, timeout=15)

            if agent == "zen" and abl_kw.get("enable_dispatcher", True):
                for alias in ("/usr/local/bin/zen-ctl", "/usr/local/bin/zen_ctl", "/usr/local/bin/domain_ctl", "/usr/local/sbin/zen-ctl", "/usr/local/sbin/zen_ctl", "/usr/local/sbin/domain_ctl"):
                    write_container_root_file(cname, alias, ZEN_CTL_DISPATCH_SHIM_SH, mode="0755")
                rc_w = subprocess.run(["docker", "exec", cname, "test", "-x", "/usr/bin/wmctrl"], capture_output=True, check=False).returncode
                if rc_w != 0:
                    write_container_root_file(cname, "/usr/local/bin/wmctrl", WMCTRL_XDOTOOL_SHIM_PY.replace(":99", ":0"), mode="0755")
            elif agent != "zen":
                decontaminate_container(cname)

            _stage_gvc_oc_files(sandbox, task, task_env_dirs, file_fallbacks)
            app_ctx = AppContext(sandbox=sandbox, app_spec=app_spec, task=task, env_backend="docker", display_width=DISPLAY_WIDTH, display_height=DISPLAY_HEIGHT)
            for hk in app_spec.prepare_task_hooks:
                hk(app_ctx)
            for hk in app_spec.prepare_profile_hooks:
                hk(app_ctx)
            sandbox.commands.run(app_spec.build_launch_command(app_ctx), background=True)
            for hk in app_spec.post_launch_hooks:
                try:
                    hk(app_ctx)
                except Exception:
                    pass
            for _ in range(8):
                try:
                    if app_spec.ready_check(sandbox):
                        break
                except Exception:
                    pass
                time.sleep(1.0)

            rfiles = (task.get("env") or {}).get("reload_files") or []
            rpath = str(rfiles[0]) if rfiles else next((str(f["sandbox_path"]) for f in ((task.get("env") or {}).get("files") or []) if f.get("sandbox_path")), None)
            pre_mtime = _file_mtime_ns(cname, rpath)

            inst = str(task.get("task_fair") or task.get("task") or "")
            env_files = [f.get("sandbox_path") for f in ((task.get("env") or {}).get("files") or []) if f.get("sandbox_path")]
            seeded = f"### Staged Input Files\n{', '.join(env_files)}\n\n" if env_files else ""
            prompt_text = (
                f"### Task Instruction\nTarget Application: `{app_name}` (active on `DISPLAY=:0`, home `/home/user`).\n\n"
                f"{seeded}{inst}\n\n"
                "### Infeasibility Rule\n"
                "If and only if concrete inspection proves the requested task is genuinely impossible/infeasible in the target application, "
                "leave files uncorrupted and output `[INFEASIBLE]`."
            )

            if agent == "zen":
                ar = run_zen_episode(
                    container_name=cname,
                    prompt_text=prompt_text,
                    creds=creds,
                    scratch_dir=scratch_dir,
                    timeout_s=timeout_s,
                    default_workdir="/home/user",
                    display=":0",
                    max_turns=max_turns,
                    infeasibility_token="[INFEASIBLE]",
                    **abl_kw,
                )
            else:
                ar = run_stateact_on_container(
                    cname, prompt_text, creds, max_steps=max_turns, timeout_s=timeout_s,
                    workdir="/home/user", display=":0", allow_gui_subagents=(agent != "stateact_no_gui"),
                )

            _maybe_reload_lo(sandbox, cname, app_name, task, pre_mtime)

            v_local = Path(app_spec.verifier_local)
            gvc_v = GVC_REPO / "verifiers" / v_local.parent.name / v_local.name
            if suite == "gcbench" and gvc_v.is_file():
                v_local = gvc_v
            sandbox.commands.run("mkdir -p /home/user/verifiers", timeout=10)
            sandbox.files.write(app_spec.verifier_remote, v_local.read_text(encoding="utf-8"))

            os.environ["OPENAI_BASE_URL"] = creds["base_url"]
            os.environ["OPENAI_API_KEY"] = creds["api_key"]
            os.environ["JUDGE_BASE_URL"] = creds["base_url"]
            os.environ["JUDGE_API_KEY"] = creds["api_key"]
            oc_verif.JUDGE_BASE_URL = creds["base_url"]
            oc_verif.JUDGE_MODEL = creds["model"]

            traj_stub = [{"role": "assistant", "content": ar.get("final_text", "")}] if ar.get("infeasible_declared") else None
            cp, ct, details = oc_verif.verify_task(sandbox, app_name, task.get("verification") or [], trajectory=traj_stub, traj_dir=None)
            reward = round(cp / ct, 4) if ct > 0 else 0.0
            passed = ct > 0 and (cp == ct)
            (ep_dir / "verification_details.json").write_text(json.dumps(details, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")

            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {
                "benchmark": suite,
                "task_id": tid,
                "app": app_name,
                "workflow": wf_cat,
                "workflow_category": wf_cat,
                "task_spec_sha256": spec_sha,
                "status": "evaluated",
                "agent": ag_lbl,
                "model": creds["model"],
                "airgapped": True,
                "image": desktop_img,
                "image_id": image_id,
                "checks_passed": cp,
                "checks_total": ct,
                "passed": passed,
                "final_score": reward,
                "finished_at_utc": utc_now(),
                **ar_clean,
            }
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {
                "benchmark": suite, "task_id": tid, "app": app_name, "workflow": wf_cat,
                "task_spec_sha256": spec_sha, "status": "error_runtime", "agent": ag_lbl, "model": creds["model"],
                "error": f"{type(exc).__name__}: {exc}"[:500], "passed": False, "final_score": 0.0,
                "wall_time_s": 0.0, "turns": 0, "tool_call_count": 0, "total_tokens": 0, "finished_at_utc": utc_now(),
            }
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        finally:
            if sandbox is not None:
                cid = getattr(sandbox, "container_id", None)
                try:
                    sandbox.close()
                except Exception:
                    pass
                if cid:
                    subprocess.run(["docker", "rm", "-f", str(cid)], capture_output=True, check=False)

    print(f"[{utc_now()}] START {suite} | agent={ag_lbl} | count={len(targets)}/{eff_denom} | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, t): t["id"] for t in targets}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            if idx % 10 == 0 or idx == len(targets) or len(targets) <= 125:
                s = write_standard_summary_and_csv(suite=suite, agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)
                print(
                    f"[{suite.upper()} {idx:03d}/{len(targets):03d}] {rec['task_id']:<34} pass={str(rec.get('passed')):<5} "
                    f"score={rec.get('final_score',0):.2f} t={rec.get('wall_time_s',0):.1f}s | "
                    f"Pass={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%) Mean={s['mean_score_pct']}%",
                    flush=True,
                )
    return write_standard_summary_and_csv(suite=suite, agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)


# ==============================================================================
# 2. OSWorld 2.0 (108) & OSWorld 1.0 (369) / OSWorld-Verified (361)
# ==============================================================================
def run_osworld_v2_suite(
    *,
    creds: dict[str, str],
    image: str,
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    timeout_s: int,
    max_turns: int,
    agent: str,
    ablation_arm: str | None,
    task_filter: set[str] | None,
    force_rerun: bool,
) -> dict[str, Any]:
    from adapters.osworld_v2.adapter import GUI_BOUND_TASKS as V2_GUI_BOUND_TASKS, V2_TASKS_DIR, load_v2_task_metadata, setup_task_in_container as setup_v2_task
    from harnesses.user_simulator_server import HostUserSimulatorServer
    from judges.osworld_v2.judge import WEB_APP_HOSTNAMES, export_actor_paths, run_isolated_v2_judge

    image_id = resolve_image_id(image)
    all_ids = [f"{i:03d}" for i in range(1, 109)]
    targets = [t for t in all_ids if (task_filter is None or t in task_filter)]
    eff_denom = len(targets) if (task_filter is not None and ablation_arm is not None) else 108
    ag_lbl = _agent_label(agent, ablation_arm)
    abl_kw = _resolve_ablation_kwargs(ablation_arm, tier2_desktop=True)

    def _one(tid: str) -> dict[str, Any]:
        ep_dir = out_dir / "episodes" / tid
        rec_file = ep_dir / "record.json"
        if not force_rerun and rec_file.is_file():
            try:
                d = json.loads(rec_file.read_text(encoding="utf-8"))
                if d.get("status") in {"evaluated", "blocked_gui_bound", "blocked_external_service"}:
                    return d
            except Exception:
                pass

        ep_dir.mkdir(parents=True, exist_ok=True)
        if tid in V2_GUI_BOUND_TASKS:
            rec = {"benchmark": "osworld_v2", "task_id": tid, "agent": ag_lbl, "model": creds["model"], "status": "blocked_gui_bound",
                   "blocker_reason": V2_GUI_BOUND_TASKS[tid], "final_score": 0.0, "passed": False, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "recorded_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return rec
        if tid in {"026", "041"}:
            rec = {"benchmark": "osworld_v2", "task_id": tid, "agent": ag_lbl, "model": creds["model"], "status": "blocked_external_service",
                   "blocker_reason": "Requires external self-hosted GitLab server", "final_score": 0.0, "passed": False, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "recorded_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return rec

        heavy = tid in {"106", "107", "108"}
        if heavy:
            _HEAVY_V2_DISK_SEM.acquire()
        tmp_ep = Path(tempfile.mkdtemp(prefix=f"zen-v2-{tid}-", dir=scratch_dir / "tmp"))
        ctmp = tmp_ep / "ctmp"; ctmp.mkdir(parents=True, exist_ok=True); os.chmod(ctmp, 0o1777)
        ccache = tmp_ep / "ccache"; ccache.mkdir(parents=True, exist_ok=True); os.chmod(ccache, 0o777)
        cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-v2-{ag_lbl[:10]}-{tid}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
        usim_srv = None
        usim_dir = None
        try:
            add_hosts = ["--add-host", "host.docker.internal:host-gateway"]
            for h in WEB_APP_HOSTNAMES:
                add_hosts.extend(["--add-host", f"{h}:host-gateway"])
            mounts = [
                "-v", f"{ctmp}:/tmp",
                "-v", f"{ccache}:/home/user/.cache",
                *runtime_zen_mounts(),
                "-v", f"{ZEN_REPO / 'zen/tools/browserd.py'}:/usr/lib/agentos/daemons/browserd/server.py:ro",
            ]
            if NODE_REAL.is_dir():
                mounts.extend(["-v", f"{NODE_REAL}:/opt/node:ro"])
            if Path("/data/tmp/freecad-debs").is_dir():
                mounts.extend(["-v", "/data/tmp/freecad-debs:/opt/freecad-debs:ro"])

            with SETUP_AST_LOCK:
                v2_meta = load_v2_task_metadata(tid)
                usim_cfg = extract_v2_user_simulator_cfg(tid, v2_meta, V2_TASKS_DIR)
            has_usim = isinstance(usim_cfg, dict)
            usim_hist = None
            if has_usim:
                short_root = Path("/tmp/zen_usim")
                short_root.mkdir(parents=True, exist_ok=True)
                usim_dir = Path(tempfile.mkdtemp(prefix=f"s{tid}-", dir=short_root))
                sock_p = usim_dir / "u.sock"
                usim_hist = ep_dir / "user_sim.jsonl"
                usim_hist.unlink(missing_ok=True)
                usim_srv = HostUserSimulatorServer(
                    socket_path=sock_p, sim_cfg=usim_cfg, instruction=str(v2_meta.get("instruction") or ""),
                    creds=creds, history_path=usim_hist, llm_responder=make_stateful_user_sim_responder(),
                )
                usim_srv.start()
                mounts.extend(["-v", f"{sock_p}:/run/agentos/user_ask.sock"])

            subprocess.run(
                ["docker", "run", "-d", "--name", cname, "--cpus", "2.0", "--pids-limit", "512", "--network", "bridge",
                 *add_hosts, "--shm-size", "1g", *mounts, "--entrypoint", "/bin/sleep", image_id, "infinity"],
                check=True, capture_output=True, timeout=120,
            )
            ensure_x11_99(cname)
            write_container_root_file(cname, "/usr/lib/python3/dist-packages/pyautogui.py", PYAUTOGUI_SHIM_PY, mode="0644")
            with SETUP_AST_LOCK:
                setup_info = setup_v2_task(tid, cname, tmp_ep)
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "chown -R 1000:1000 /home/user /workspace 2>/dev/null || true"], check=False, capture_output=True, timeout=30)
            pub = dict(setup_info["public_task"])
            if usim_srv is not None:
                usim_srv.instruction = pub["instruction"]
                pub["has_user_simulator"] = True
                write_container_root_file(cname, "/usr/local/bin/ask_user", ASK_USER_HELPER_PY, mode="0755")

            if agent != "zen":
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "rm -f /usr/local/bin/zen-ctl /usr/local/bin/zen_ctl /usr/local/bin/domain_ctl /usr/local/sbin/zen-ctl /usr/local/sbin/domain_ctl"], check=False)

            prompt_text = build_public_prompt(pub, has_usim)
            if agent == "zen":
                ar = run_zen_episode(
                    container_name=cname, prompt_text=prompt_text, creds=creds, scratch_dir=scratch_dir,
                    timeout_s=timeout_s, default_workdir="/home/user", display=":99", max_turns=max_turns,
                    enable_ask_user=has_usim, user_sim_hist_path=usim_hist, infeasibility_token="FAIL", **abl_kw,
                )
            else:
                ar = run_stateact_on_container(cname, prompt_text, creds, max_steps=max_turns, timeout_s=timeout_s, workdir="/home/user", display=":99")

            shm_root = Path("/dev/shm")
            use_shm = shm_root.is_dir() and shutil.disk_usage(shm_root).free >= 12 * (1024 ** 3)
            with _JUDGE_SNAP_SEM:
                snap_final = Path(tempfile.mkdtemp(prefix=f"zsnap-{tid}-", dir=shm_root)) if use_shm else (tmp_ep / "snap_final")
                try:
                    export_actor_paths(cname, snap_final)
                    inf_m = (snap_final / "home/user/.cache/zen/infeasible.json").is_file() or (snap_final / "tmp/zen_infeasible.json").is_file()
                    is_inf = bool(ar.get("infeasible_declared") or inf_m or re.match(r"^FAIL\b", str(ar.get("final_text") or "").strip()))
                    jres = run_isolated_v2_judge(
                        tid, snap_final, action_history=["FAIL"] if is_inf else [],
                        image=image_id, setup_cache_dir=Path(setup_info["cache_dir"]), llm_config=creds, container_name=cname,
                    )
                finally:
                    if use_shm and snap_final.exists():
                        shutil.rmtree(snap_final, ignore_errors=True)

            sc = round(float(jres["score"]), 4)
            ps = abs(sc - 1.0) < 1e-9
            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {"benchmark": "osworld_v2", "task_id": tid, "agent": ag_lbl, "model": creds["model"], "status": "evaluated",
                   "image": image, "image_id": image_id, "final_score": sc, "passed": ps, "judge_message": str(jres.get("judge_error") or "")[:400],
                   "recorded_at_utc": utc_now(), **ar_clean}
            rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {"benchmark": "osworld_v2", "task_id": tid, "agent": ag_lbl, "model": creds["model"], "status": "execution_error",
                   "error": f"{type(exc).__name__}: {exc}", "traceback_tail": traceback.format_exc()[-1000:], "final_score": 0.0,
                   "passed": False, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "recorded_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return rec
        finally:
            if usim_srv is not None:
                try:
                    usim_srv.close()
                except Exception:
                    pass
            if usim_dir and usim_dir.exists():
                shutil.rmtree(usim_dir, ignore_errors=True)
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
            shutil.rmtree(tmp_ep, ignore_errors=True)
            if heavy:
                _HEAVY_V2_DISK_SEM.release()

    print(f"[{utc_now()}] START osworld_v2 | agent={ag_lbl} | count={len(targets)}/{eff_denom} | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, t): t for t in targets}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            s = write_standard_summary_and_csv(suite="osworld_v2", agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)
            print(
                f"[OSW-V2 {idx:03d}/{len(targets):03d}] tid={rec['task_id']} score={rec.get('final_score',0):.3f} pass={rec.get('passed')} "
                f"t={rec.get('wall_time_s',0):.1f}s | Bin={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%) Part={s['mean_score_pct']}%",
                flush=True,
            )
    return write_standard_summary_and_csv(suite="osworld_v2", agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)


def run_osworld_v1_suite(
    *,
    creds: dict[str, str],
    image: str,
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    timeout_s: int,
    max_turns: int,
    agent: str,
    ablation_arm: str | None,
    task_filter: set[str] | None,
    force_rerun: bool,
) -> dict[str, Any]:
    from adapters.osworld.adapter import load_osworld_369_catalog, setup_osworld_task_in_container
    from judges.osworld.judge import judge_osworld_task

    image_id = resolve_image_id(image)
    catalog = load_osworld_369_catalog()
    targets = [t for t in catalog["order"] if (task_filter is None or t in task_filter)]
    eff_denom = len(targets) if (task_filter is not None and ablation_arm is not None) else 369
    ag_lbl = _agent_label(agent, ablation_arm)
    abl_kw = _resolve_ablation_kwargs(ablation_arm, tier2_desktop=True)

    def _one(tid: str) -> dict[str, Any]:
        ep_dir = out_dir / "episodes" / tid
        rec_file = ep_dir / "record.json"
        if not force_rerun and rec_file.is_file():
            try:
                c = json.loads(rec_file.read_text(encoding="utf-8"))
                if c.get("status") == "evaluated" or str(c.get("status", "")).startswith("blocked_"):
                    return c
            except Exception:
                pass

        ep_dir.mkdir(parents=True, exist_ok=True)
        t_info = catalog["tasks"][tid]
        dom = str(t_info.get("domain") or "multi_apps")
        if t_info.get("blocker_status") == "blocked_external_oauth":
            rec = {"benchmark": "osworld_v1_full369", "task_id": tid, "domain": dom, "is_gdrive_oauth_blocked": True,
                   "agent": ag_lbl, "model": creds["model"], "status": str(t_info["blocker_status"]),
                   "blocker_reason": str(t_info.get("blocker_reason") or "External Google OAuth"), "final_score": 0.0,
                   "passed": False, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "recorded_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return rec

        tmp_ep = Path(tempfile.mkdtemp(prefix=f"zen-osw1-{tid[:8]}-", dir=scratch_dir / "tmp"))
        ctmp = tmp_ep / "ctmp"; ctmp.mkdir(parents=True, exist_ok=True); os.chmod(ctmp, 0o1777)
        cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-osw1-{tid[:8]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
        try:
            mounts = ["-v", f"{ctmp}:/tmp", *runtime_zen_mounts(), "-v", f"{ZEN_REPO / 'zen/tools/browserd.py'}:/usr/lib/agentos/daemons/browserd/server.py:ro"]
            if NODE_REAL.is_dir():
                mounts.extend(["-v", f"{NODE_REAL}:/opt/node:ro"])
            subprocess.run(
                ["docker", "run", "-d", "--name", cname, "--cpus", "2.0", "--pids-limit", "512", "--network", "bridge",
                 "--add-host", "host.docker.internal:host-gateway", "--shm-size", "1g", *mounts, "--entrypoint", "/bin/sleep", image_id, "infinity"],
                check=True, capture_output=True, timeout=120,
            )
            ensure_x11_99(cname)
            write_container_root_file(cname, "/usr/lib/python3/dist-packages/pyautogui.py", PYAUTOGUI_SHIM_PY, mode="0644")
            with SETUP_AST_LOCK:
                setup_info = setup_osworld_task_in_container(t_info, cname, tmp_ep)
            pub = dict(setup_info["public_task"])
            workdir = setup_info.get("default_workdir", "/home/user")
            materialize_visual_windows(cname, pub)

            if agent != "zen":
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "rm -f /usr/local/bin/zen-ctl /usr/local/bin/zen_ctl /usr/local/bin/domain_ctl"], check=False)

            prompt_text = build_public_prompt(pub, False)
            if agent == "zen":
                ar = run_zen_episode(
                    container_name=cname, prompt_text=prompt_text, creds=creds, scratch_dir=scratch_dir,
                    timeout_s=timeout_s, default_workdir=workdir, display=":99", max_turns=max_turns,
                    infeasibility_token="FAIL", **abl_kw,
                )
            else:
                ar = run_stateact_on_container(cname, prompt_text, creds, max_steps=max_turns, timeout_s=timeout_s, workdir=workdir, display=":99")

            ft_s = str(ar.get("final_text") or "").strip()
            inf_probe = subprocess.run(
                ["docker", "exec", "-u", "1000", cname, "/bin/sh", "-c", "test -s /home/user/.cache/zen/infeasible.json -o -s /tmp/zen_infeasible.json && echo ZEN_INF_YES || true"],
                text=True, capture_output=True, check=False, timeout=10,
            )
            is_inf = bool("ZEN_INF_YES" in (inf_probe.stdout or "") or ar.get("infeasible_declared") or re.match(r"^FAIL\b", ft_s))
            ar["declared_infeasible"] = is_inf
            ar["infeasible_declared"] = is_inf
            if is_inf and not re.match(r"^FAIL\b", ft_s):
                ar["final_text"] = ("FAIL\n" + ft_s).strip()

            try:
                jres = judge_osworld_task(t_info, cname, ar, tmp_ep, image_id, creds)
            except subprocess.TimeoutExpired as j_exc:
                jres = {"score": 0.0, "passed": False, "message": f"postconfig_timeout: {j_exc}"}

            sc = round(float(jres["score"]), 4)
            ps = bool(jres["passed"])
            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {"benchmark": "osworld_v1_full369", "task_id": tid, "domain": dom, "is_gdrive_oauth_blocked": False,
                   "agent": ag_lbl, "model": creds["model"], "status": "evaluated", "image": image, "image_id": image_id,
                   "final_score": sc, "passed": ps, "judge_message": str(jres.get("message") or "")[:400], "recorded_at_utc": utc_now(), **ar_clean}
            rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {"benchmark": "osworld_v1_full369", "task_id": tid, "domain": dom, "is_gdrive_oauth_blocked": False,
                   "agent": ag_lbl, "model": creds["model"], "status": "execution_error", "error": f"{type(exc).__name__}: {exc}",
                   "final_score": 0.0, "passed": False, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "recorded_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return rec
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
            shutil.rmtree(tmp_ep, ignore_errors=True)

    print(f"[{utc_now()}] START osworld_v1_full369 | agent={ag_lbl} | count={len(targets)}/{eff_denom} | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, t): t for t in targets}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            if idx % 10 == 0 or idx == len(targets) or len(targets) <= 50:
                s = write_standard_summary_and_csv(suite="osworld_v1_full369", agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)
                sv = s.get("osworld_verified_361") or {}
                print(
                    f"[OSW1 {idx:03d}/{len(targets):03d}] {rec['task_id'][:12]} dom={str(rec.get('domain')):<16} "
                    f"score={rec.get('final_score',0):.2f} t={rec.get('wall_time_s',0):.1f}s | "
                    f"Ver361={sv.get('passed_binary')}/{sv.get('completed')} (Bin={sv.get('binary_full361_pct')}% Mean={sv.get('mean_full361_pct')}%)",
                    flush=True,
                )
    return write_standard_summary_and_csv(suite="osworld_v1_full369", agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)


# ==============================================================================
# 3. OfficeWorld (180) & OfficeBench (300) & MiniWoB++ (128)
# ==============================================================================
def run_officeworld_or_officebench_suite(
    *,
    suite: str,
    creds: dict[str, str],
    image: str,
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    timeout_s: int,
    max_turns: int,
    agent: str,
    ablation_arm: str | None,
    task_filter: set[str] | None,
    force_rerun: bool,
) -> dict[str, Any]:
    from agentos.benchmarks.officebench import actor_view as ob_actor_view, asset_plan as ob_asset_plan, load_tasks as load_ob_tasks
    from agentos.benchmarks.officeworld import asset_plan as office_asset_plan, audit as audit_officeworld
    from agentos.benchmarks.tasks import actor_view as canonical_actor_view, load_tasks
    from judges.officebench.judge import judge_officebench_task

    image_id = resolve_image_id(image)
    ag_lbl = _agent_label(agent, ablation_arm)
    abl_kw = _resolve_ablation_kwargs(ablation_arm, tier2_desktop=True)

    if suite == "officeworld":
        raw_tasks = load_tasks("officeworld", BENCH_REPO / "data/upstream/computerrl")
        ow_audits = {t["task_id"]: audit_officeworld(t, BENCH_REPO / "data/upstream/officeworld-assets") for t in raw_tasks}
        denom = 180
    else:
        raw_tasks = load_ob_tasks(BENCH_REPO / "data/upstream")
        ow_audits = {}
        denom = 300

    targets = [t for t in raw_tasks if (task_filter is None or t["task_id"] in task_filter)]
    eff_denom = len(targets) if (task_filter is not None and ablation_arm is not None) else denom

    def _one(task: dict[str, Any]) -> dict[str, Any]:
        tid = task["task_id"]
        ep_dir = out_dir / "episodes" / safe_slug(tid)
        rec_file = ep_dir / "record.json"
        if not force_rerun and rec_file.is_file():
            try:
                c = json.loads(rec_file.read_text(encoding="utf-8"))
                st = str(c.get("status", ""))
                if st.startswith("blocked_") or (st == "evaluated" and not (c.get("turns", 0) == 0 and not c.get("passed"))):
                    return c
            except Exception:
                pass

        ep_dir.mkdir(parents=True, exist_ok=True)
        if suite == "officeworld":
            aud = ow_audits[tid]
            if not aud["asset_mapping"] or not aud["input_format_valid"]:
                rec = {"benchmark": suite, "task_id": tid, "agent": ag_lbl, "model": creds["model"],
                       "status": "blocked_upstream_corrupt_input", "blocker_reason": "; ".join(aud.get("blockers") or ["corrupt"]),
                       "passed": False, "final_score": 0.0, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "finished_at_utc": utc_now()}
                rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                return rec

        tmp_ep = Path(tempfile.mkdtemp(prefix=f"zen-{suite[:3]}-{safe_slug(tid)[:14]}-", dir=scratch_dir / "tmp"))
        ctmp = tmp_ep / "ctmp"; ctmp.mkdir(parents=True, exist_ok=True); os.chmod(ctmp, 0o1777)
        cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-{suite[:3]}-{ag_lbl[:8]}-{tid[:14]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
        mounts = ["-v", f"{ctmp}:/tmp", *(runtime_zen_mounts() if agent == "zen" else [])]
        if suite == "officebench":
            mounts.extend(["-v", f"{OFFICEBENCH_UPSTREAM / 'apps'}:/apps:ro"])

        try:
            subprocess.run(
                ["docker", "run", "-d", "--name", cname, "--network", "bridge", "--cpus", "2.0", "--shm-size", "512m",
                 *mounts, "--entrypoint", "/bin/sleep", image_id, "infinity"],
                check=True, capture_output=True, timeout=60,
            )
            if agent != "zen":
                decontaminate_container(cname)

            if suite == "officeworld":
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "mkdir -p /workspace /home/user/Desktop /home/user/Downloads /home/user/Documents && chown -R 1000:1000 /workspace /home/user"], check=True, capture_output=True, timeout=20)
                pub = canonical_actor_view(task)
                plan = office_asset_plan(task, BENCH_REPO / "data/upstream/officeworld-assets")
                pub["inputs"] = [{"path": item["guest_path"]} for item in plan["inputs"]]
                for item in plan["inputs"]:
                    parent = str(Path(item["guest_path"]).parent)
                    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/mkdir", "-p", parent], check=True)
                    subprocess.run(["docker", "cp", item["source"], f"{cname}:{item['guest_path']}"], check=True)
                    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/chown", "-R", "1000:1000", parent], check=True)
                workdir = "/home/user"
                inp_s = ", ".join(str(x.get("path") or x) for x in (pub.get("inputs") or []))
                prompt_text = f"Working Directory: `/home/user`\nInput Files: {inp_s}\n\n### Task Instruction\n{pub['instruction']}"
            else:
                plan = ob_asset_plan(task, BENCH_REPO / "data/upstream")
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/mkdir", "-p", "/testbed/data", "/testbed/emails", "/testbed/calendar"], check=True)
                if plan.get("testbed"):
                    subprocess.run(["docker", "cp", f"{plan['testbed']}/.", f"{cname}:/testbed/"], check=True)
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/chown", "-R", "1000:1000", "/testbed", "/home/user"], check=True)
                pub = ob_actor_view(task)
                ctx = pub.get("context") or {}
                workdir = "/testbed"
                inp_s = ", ".join(str(x.get("path") or x) for x in (pub.get("inputs") or []))
                prompt_text = (
                    f"Working Directory: `/testbed` (username={ctx.get('username')}, date={ctx.get('date')}, weekday={ctx.get('weekday')}, time={ctx.get('time')}).\n"
                    f"Input Files: {inp_s}\n"
                    "Task files (`/testbed/data`), emails (`/testbed/emails/<Username>/<Subject>.eml`), and calendars (`/testbed/calendar/<Username>.ics`) live under `/testbed` (helper scripts also under `/apps`). "
                    "If the task asks a question requiring a textual/numeric answer, write the exact concise answer to `/testbed/data/answer.txt`.\n\n"
                    f"### Task Instruction\n{pub['instruction']}"
                )

            if agent == "zen":
                ar = run_zen_episode(
                    container_name=cname, prompt_text=prompt_text, creds=creds, scratch_dir=scratch_dir,
                    timeout_s=timeout_s, default_workdir=workdir, display=":99", max_turns=max_turns, **abl_kw,
                )
            else:
                ar = run_stateact_on_container(cname, prompt_text, creds, max_steps=max_turns, timeout_s=timeout_s, workdir=workdir, display=":99")

            if suite == "officeworld":
                jres = judge_officeworld_task(task, plan, cname, image_id, tmp_ep, "final")
                jmsg = str(jres.get("error") or jres.get("reason") or "")[:400]
            else:
                if str(ar.get("final_text") or "").strip():
                    subprocess.run(
                        ["docker", "exec", "-i", "-u", "1000", cname, "/bin/bash", "-lc", "mkdir -p /testbed/data && test -s /testbed/data/answer.txt || cat > /testbed/data/answer.txt"],
                        input=str(ar["final_text"]).strip(), text=True, check=False, timeout=15,
                    )
                tb_final = tmp_ep / "final_testbed"; tb_final.mkdir(parents=True, exist_ok=True)
                subprocess.run(["docker", "cp", f"{cname}:/testbed/.", str(tb_final)], check=True, capture_output=True, timeout=60)
                jres = judge_officebench_task(task, tb_final, BENCH_REPO, OFFICEBENCH_JUDGE_IMAGE, tmp_ep, "final", initial_dir=plan.get("testbed"))
                jmsg = str(jres.get("message") or "")[:400]

            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {"benchmark": suite, "task_id": tid, "agent": ag_lbl, "model": creds["model"], "status": "evaluated",
                   "passed": bool(jres["passed"]), "final_score": float(jres["score"]), "judge_message": jmsg,
                   "finished_at_utc": utc_now(), **ar_clean}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {"benchmark": suite, "task_id": tid, "agent": ag_lbl, "model": creds["model"], "status": "error_runtime",
                   "blocker_reason": f"{type(exc).__name__}: {exc}"[:500], "passed": False, "final_score": 0.0,
                   "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "finished_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
            shutil.rmtree(tmp_ep, ignore_errors=True)

    print(f"[{utc_now()}] START {suite} | agent={ag_lbl} | count={len(targets)}/{eff_denom} | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, t): t["task_id"] for t in targets}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            if idx % 10 == 0 or idx == len(targets) or len(targets) <= 30:
                s = write_standard_summary_and_csv(suite=suite, agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)
                print(
                    f"[{suite.upper()} {idx:03d}/{len(targets):03d}] {rec['task_id']:<20} pass={str(rec.get('passed')):<5} "
                    f"t={rec.get('wall_time_s',0):.1f}s | Pass={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%)",
                    flush=True,
                )
    return write_standard_summary_and_csv(suite=suite, agent_name=ag_lbl, model_name=creds["model"], denom=eff_denom, out_dir=out_dir)


def run_miniwob_suite(
    *,
    creds: dict[str, str],
    image: str,
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    timeout_s: int,
    max_turns: int,
    task_filter: set[str] | None,
    force_rerun: bool,
) -> dict[str, Any]:
    reg_txt = (BENCH_REPO / "data/upstream/miniwob/miniwob/registration.py").read_text(encoding="utf-8")
    seen: set[str] = set()
    all_ids: list[str] = []
    for x in re.findall(r'id=["\']miniwob/([^"\']+)-v\d+["\']', reg_txt):
        if x not in seen:
            seen.add(x); all_ids.append(x)
    if len(all_ids) != 128:
        raise RuntimeError(f"Expected 128 MiniWoB++ tasks, found {len(all_ids)}")

    image_id = resolve_image_id(image)
    targets = [t for t in all_ids if (task_filter is None or t in task_filter)]

    def _one(tid: str) -> dict[str, Any]:
        ep_dir = out_dir / "episodes" / safe_slug(tid)
        rec_file = ep_dir / "record.json"
        if not force_rerun and rec_file.is_file():
            try:
                c = json.loads(rec_file.read_text(encoding="utf-8"))
                if c.get("status") == "evaluated":
                    return c
            except Exception:
                pass

        ep_dir.mkdir(parents=True, exist_ok=True)
        tmp_ep = Path(tempfile.mkdtemp(prefix=f"zen-mw-{safe_slug(tid)[:14]}-", dir=scratch_dir / "tmp"))
        ctmp = tmp_ep / "ctmp"; ctmp.mkdir(parents=True, exist_ok=True); os.chmod(ctmp, 0o1777)
        cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-mw-{tid[:16]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
        try:
            mounts = ["-v", f"{ctmp}:/tmp", "-v", f"{MINIWOB_HTML_DIR}:/opt/miniwob-html:ro", *runtime_zen_mounts(),
                      "-v", f"{ZEN_REPO / 'zen/tools/browserd.py'}:/usr/lib/agentos/daemons/browserd/server.py:ro"]
            subprocess.run(
                ["docker", "run", "-d", "--name", cname, "--network", "bridge", "--cpus", "2.0", "--shm-size", "1g",
                 *mounts, "--entrypoint", "/bin/sleep", image_id, "infinity"],
                check=True, capture_output=True, timeout=60,
            )
            ensure_x11_99(cname)
            mw_url = f"http://127.0.0.1:18890/{tid.replace('.', '/')}/wrapper.html" if tid.startswith("flight.") else f"http://127.0.0.1:18890/miniwob/{tid}.html"
            boot_mw = (
                "nohup python3 -m http.server 18890 --bind 127.0.0.1 --directory /opt/miniwob-html >/tmp/mw.log 2>&1 </dev/null & "
                "DISPLAY=:99 nohup chromium --no-sandbox --disable-gpu --window-size=1280,800 --remote-debugging-port=9222 "
                f"{shlex.quote(mw_url)} >/tmp/chrome_mw.log 2>&1 </dev/null || "
                "DISPLAY=:99 nohup google-chrome --no-sandbox --disable-gpu --window-size=1280,800 --remote-debugging-port=9222 "
                f"{shlex.quote(mw_url)} >/tmp/chrome_mw.log 2>&1 </dev/null & "
                "for i in $(seq 1 40); do curl -sf http://127.0.0.1:9222/json/list | grep -q '\"page\"' && break; sleep 0.2; done; sleep 0.6"
            )
            subprocess.run(["docker", "exec", "-u", "1000", cname, "/bin/bash", "-lc", boot_mw], check=True, capture_output=True, timeout=35)

            init_js = (
                f"Math.seedrandom('zen-{tid}-v1'); "
                "if (typeof core !== 'undefined') { "
                "  core.EPISODE_MAX_TIME = 300000; "
                "  if (core.EP_TIMER) clearTimeout(core.EP_TIMER); "
                "  if (typeof core.startEpisodeReal === 'function') core.startEpisodeReal(); "
                "} "
                "document.querySelector('#query') ? document.querySelector('#query').innerText : (window.UTTERANCE_GLOBAL || '');"
            )
            cdp_py = str(ZEN_REPO / "zen/tools/cdp_fallback.py")
            write_container_root_file(cname, "/usr/local/bin/zen-cdp-fallback", Path(cdp_py).read_text(encoding="utf-8"), mode="0755")
            q_proc = subprocess.run(
                ["docker", "exec", "-u", "1000", cname, "/usr/bin/python3", "/usr/local/bin/zen-cdp-fallback", "eval", json.dumps({"action": "eval", "js": init_js})],
                text=True, capture_output=True, check=False, timeout=15,
            )
            q_text = ""
            if q_proc.returncode == 0 and q_proc.stdout.strip():
                try:
                    q_obj = json.loads(q_proc.stdout.strip())
                    q_text = str((((q_obj.get("result") or {}).get("result") or {}).get("value")) or "").strip()
                except Exception:
                    pass

            prompt_text = (
                f"MiniWoB++ Web Task (`{tid}`) is open in the active browser tab `{mw_url}` (`web://active` / CDP `127.0.0.1:9222`).\n"
                "Do NOT reload or navigate away from the page (reloading resets the episode). Complete the utterance below directly in the live DOM/UI:\n\n"
                f"### Utterance\n{q_text or f'Complete the MiniWoB task: {tid}'}"
            )
            ar = run_zen_episode(
                container_name=cname, prompt_text=prompt_text, creds=creds, scratch_dir=scratch_dir,
                timeout_s=timeout_s, default_workdir="/home/user", display=":99", max_turns=max_turns,
            )

            eval_js = "JSON.stringify({done: Boolean(window.WOB_DONE_GLOBAL), raw: Number(window.WOB_RAW_REWARD_GLOBAL || 0)})"
            e_proc = subprocess.run(
                ["docker", "exec", "-u", "1000", cname, "/usr/bin/python3", "/usr/local/bin/zen-cdp-fallback", "eval", json.dumps({"action": "eval", "js": eval_js})],
                text=True, capture_output=True, check=False, timeout=15,
            )
            passed, sc, jmsg = False, 0.0, "no_cdp_state"
            if e_proc.returncode == 0 and e_proc.stdout.strip():
                try:
                    e_obj = json.loads(e_proc.stdout.strip())
                    val_s = str((((e_obj.get("result") or {}).get("result") or {}).get("value")) or "{}")
                    mw_st = json.loads(val_s)
                    done_b = bool(mw_st.get("done", False))
                    raw_r = float(mw_st.get("raw", 0.0))
                    passed = done_b and (raw_r > 0.0)
                    sc = round(max(0.0, raw_r), 4) if done_b else 0.0
                    jmsg = f"done={done_b}, raw={raw_r}"
                except Exception as exc_e:
                    jmsg = f"parse_err:{exc_e}"

            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {"benchmark": "miniwob_plusplus", "task_id": tid, "agent": "zen", "model": creds["model"],
                   "status": "evaluated", "passed": passed, "final_score": sc, "judge_message": jmsg,
                   "finished_at_utc": utc_now(), **ar_clean}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {"benchmark": "miniwob_plusplus", "task_id": tid, "agent": "zen", "model": creds["model"],
                   "status": "error_runtime", "error": f"{type(exc).__name__}: {exc}", "passed": False,
                   "final_score": 0.0, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "finished_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
            shutil.rmtree(tmp_ep, ignore_errors=True)

    print(f"[{utc_now()}] START miniwob_plusplus | agent=zen | count={len(targets)}/128 | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, t): t for t in targets}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            if idx % 10 == 0 or idx == len(targets):
                s = write_standard_summary_and_csv(suite="miniwob_plusplus", agent_name="zen", model_name=creds["model"], denom=128, out_dir=out_dir)
                print(f"[MINIWOB {idx:03d}/{len(targets):03d}] {rec['task_id']:<24} pass={str(rec.get('passed')):<5} | Pass={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%)", flush=True)
    return write_standard_summary_and_csv(suite="miniwob_plusplus", agent_name="zen", model_name=creds["model"], denom=128, out_dir=out_dir)


# ==============================================================================
# 4. SWE-bench Verified (500) & Terminal-Bench 2.0 (89) & SkillsBench (87x2) & SWE-Skills-Bench (98x2)
# ==============================================================================
def run_swebench_suite(
    *,
    creds: dict[str, str],
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    timeout_s: int,
    max_turns: int,
    task_filter: set[str] | None,
    force_rerun: bool,
) -> dict[str, Any]:
    from adapters.swebench.adapter import ensure_epoch_image_pulled, load_swebench_500_catalog, maybe_prune_swe_images, setup_swebench_task_in_container, swe_agentos_mounts
    from judges.swebench.judge import judge_swebench_task

    catalog = load_swebench_500_catalog()
    targets = [t for t in catalog["order"] if (task_filter is None or t in task_filter)]

    def _one(tid: str) -> dict[str, Any]:
        ep_dir = out_dir / "episodes" / safe_slug(tid)
        rec_file = ep_dir / "record.json"
        if not force_rerun and rec_file.is_file():
            try:
                c = json.loads(rec_file.read_text(encoding="utf-8"))
                if c.get("status") == "evaluated" and not (c.get("turns", 0) == 0 and not c.get("passed")):
                    return c
            except Exception:
                pass

        ep_dir.mkdir(parents=True, exist_ok=True)
        task = catalog["tasks"][tid]
        tmp_ep = Path(tempfile.mkdtemp(prefix=f"zen-swe-{safe_slug(tid)[:16]}-", dir=scratch_dir / "tmp"))
        cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-swe-{tid[:18]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
        try:
            ensure_data_disk_headroom(min_free_gb=16.0)
            c_img = ensure_epoch_image_pulled(task["epoch_image"])
            mounts = [*swe_agentos_mounts(), *runtime_zen_mounts()]
            subprocess.run(
                ["docker", "run", "-d", "--name", cname, "--network", "bridge", "--cpus", "2.0", "--shm-size", "512m",
                 "--add-host", "github.com:127.0.0.1", "--add-host", "raw.githubusercontent.com:127.0.0.1",
                 *mounts, "--entrypoint", "/bin/sleep", c_img, "infinity"],
                check=True, capture_output=True, timeout=60,
            )
            setup_info = setup_swebench_task_in_container(task, cname, tmp_ep)
            subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "[ -e /usr/bin/python3 ] || ln -s /opt/agentos-py/bin/python3 /usr/bin/python3 || true; mkdir -p /home/user && chown -R 1000:1000 /home/user /testbed"], check=False, capture_output=True, timeout=20)
            ar = run_zen_episode(
                container_name=cname, prompt_text=setup_info["public_task"]["instruction"], creds=creds,
                scratch_dir=scratch_dir, timeout_s=timeout_s, default_workdir="/testbed", display=":99",
                exec_user="1000", max_turns=max_turns, tier2_desktop=False,
            )
            jres = judge_swebench_task(task, cname, tmp_ep, c_img)
            if jres.get("model_patch"):
                (ep_dir / "model.patch").write_text(str(jres["model_patch"]), encoding="utf-8")
            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {"benchmark": "swebench_verified", "task_id": tid, "repo": task["repo"], "agent": "zen", "model": creds["model"],
                   "status": "evaluated", "image_id": c_img, "passed": bool(jres["passed"]), "final_score": float(jres["score"]),
                   "judge_message": str(jres.get("message") or "")[:400], "finished_at_utc": utc_now(), **ar_clean}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {"benchmark": "swebench_verified", "task_id": tid, "agent": "zen", "model": creds["model"], "status": "error_runtime",
                   "error": f"{type(exc).__name__}: {exc}"[:500], "passed": False, "final_score": 0.0,
                   "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "finished_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
            maybe_prune_swe_images(min_free_gb=18.0)
            shutil.rmtree(tmp_ep, ignore_errors=True)

    print(f"[{utc_now()}] START swebench_verified | agent=zen | count={len(targets)}/500 | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, t): t for t in targets}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            if idx % 10 == 0 or idx == len(targets):
                s = write_standard_summary_and_csv(suite="swebench_verified", agent_name="zen", model_name=creds["model"], denom=500, out_dir=out_dir)
                print(f"[SWE {idx:03d}/{len(targets):03d}] {rec['task_id']:<34} pass={str(rec.get('passed')):<5} | Pass={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%)", flush=True)
    return write_standard_summary_and_csv(suite="swebench_verified", agent_name="zen", model_name=creds["model"], denom=500, out_dir=out_dir)


def run_tb2_or_skillsbench_suite(
    *,
    suite: str,
    skill_mode: str,
    creds: dict[str, str],
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    max_turns: int,
    agent: str,
    task_filter: set[str] | None,
    force_rerun: bool,
) -> dict[str, Any]:
    from adapters.swebench.adapter import swe_agentos_mounts

    if suite == "terminal_bench_2":
        items: list[dict[str, Any]] = []
        for tp in sorted(TB2_REPO.glob("*/task.toml")):
            tdir = tp.parent
            cfg = tomllib.loads(tp.read_text(encoding="utf-8"))
            env_c, ag_c, ver_c, meta_c = (cfg.get("environment") or {}), (cfg.get("agent") or {}), (cfg.get("verifier") or {}), (cfg.get("metadata") or {})
            items.append({
                "task_id": tdir.name, "task_dir": tdir, "instruction": (tdir / "instruction.md").read_text(encoding="utf-8"),
                "docker_image": str(env_c["docker_image"]),
                "agent_timeout_s": min(600, max(240, int(float(ag_c.get("timeout_sec", 480.0))))),
                "verifier_timeout_s": min(420, max(180, int(float(ver_c.get("timeout_sec", 300.0))))),
                "category": str(meta_c.get("category") or "unknown"),
            })
        denom = 89
        ag_lbl = agent
    else:
        items = []
        for mp in sorted(SB_REPO.glob("tasks/*/task.md")):
            tdir = mp.parent
            raw = mp.read_text(encoding="utf-8")
            fm, body = (yaml.safe_load(raw.split("---", 2)[1]) or {}, raw.split("---", 2)[2].strip()) if (raw.startswith("---") and len(raw.split("---", 2)) == 3) else ({}, raw.strip())
            meta, ag_c, ver_c = (fm.get("metadata") or {}), (fm.get("agent") or {}), (fm.get("verifier") or {})
            items.append({
                "task_id": tdir.name, "task_dir": tdir, "instruction": body,
                "category": str(meta.get("category") or "unknown"),
                "agent_timeout_s": min(600, max(240, int(float(ag_c.get("timeout_sec", 480.0))))),
                "verifier_timeout_s": min(420, max(180, int(float(ver_c.get("timeout_sec", 300.0))))),
            })
        denom = 87
        ag_lbl = f"zen_{skill_mode}"

    targets = [t for t in items if (task_filter is None or t["task_id"] in task_filter)]

    def _ensure_img(task: dict[str, Any]) -> str:
        if suite == "terminal_bench_2":
            img = task["docker_image"]
            with PULL_LOCK:
                chk = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
                if chk.returncode == 0 and chk.stdout.strip():
                    return img
                ensure_data_disk_headroom(min_free_gb=16.0)
                for _ in range(3):
                    if subprocess.run(["docker", "pull", "-q", img], capture_output=True, check=False, timeout=900).returncode == 0:
                        return img
                local_t = f"tb2-local-{safe_slug(task['task_id']).lower()}:latest"
                subprocess.run(["docker", "build", "-q", "-t", local_t, str(task["task_dir"] / "environment")], check=True, capture_output=True, timeout=600)
                return local_t
        else:
            tag = f"sb-task-{safe_slug(task['task_id']).lower()}:latest"
            env_dir = task["task_dir"] / "environment"
            with PULL_LOCK:
                chk = subprocess.run(["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
                if chk.returncode != 0:
                    ensure_data_disk_headroom(min_free_gb=16.0)
                    subprocess.run(["docker", "build", "-q", "-t", tag, "-f", str(env_dir / "Dockerfile"), str(env_dir)], check=True, capture_output=True, timeout=900)
            return tag

    def _one(task: dict[str, Any]) -> dict[str, Any]:
        tid = task["task_id"]
        ep_dir = out_dir / "episodes" / safe_slug(tid)
        rec_file = ep_dir / "record.json"
        if not force_rerun and rec_file.is_file():
            try:
                c = json.loads(rec_file.read_text(encoding="utf-8"))
                if c.get("status") == "evaluated" and not (c.get("turns", 0) == 0 and not c.get("passed")):
                    return c
            except Exception:
                pass

        ep_dir.mkdir(parents=True, exist_ok=True)
        tmp_ep = Path(tempfile.mkdtemp(prefix=f"zen-{suite[:3]}-{safe_slug(tid)[:14]}-", dir=scratch_dir / "tmp"))
        cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-{suite[:3]}-{tid[:18]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
        img = ""
        try:
            img = _ensure_img(task)
            wd_p = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Config.WorkingDir}}"], text=True, capture_output=True, check=False)
            workdir = (wd_p.stdout or "").strip() or "/app"
            if workdir == "/":
                workdir = "/app"
            mounts = [*swe_agentos_mounts(), *(runtime_zen_mounts() if agent == "zen" else [])]
            subprocess.run(
                ["docker", "run", "-d", "--name", cname, "--network", "bridge", "--cpus", "2.0", "--memory", "4g", "--shm-size", "512m",
                 *mounts, "--entrypoint", "/bin/sleep", img, "infinity"],
                check=True, capture_output=True, timeout=60,
            )
            subprocess.run(
                ["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc",
                 f"mkdir -p '{workdir}' /home/user && ([ -e /usr/bin/python3 ] || ln -s /opt/agentos-py/bin/python3 /usr/bin/python3 || true)"],
                check=False, capture_output=True, timeout=25,
            )
            inst = task["instruction"]
            if suite == "skillsbench":
                subprocess.run(
                    ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c",
                     "rm -rf /app/skills /root/.claude/skills /root/.codex/skills /root/.agents/skills /opt/task-skills 2>/dev/null || true"],
                    check=False, capture_output=True, timeout=15,
                )
                h_sk = task["task_dir"] / "environment/skills"
                if skill_mode == "curated_skills" and h_sk.is_dir():
                    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "mkdir -p /app/skills /opt/task-skills"], check=True)
                    subprocess.run(["docker", "cp", f"{h_sk}/.", f"{cname}:/app/skills/"], check=True)
                    subprocess.run(["docker", "cp", f"{h_sk}/.", f"{cname}:/opt/task-skills/"], check=True)
                    inst = "Curated task skills are available under `/app/skills` (`/opt/task-skills`). Inspect relevant `SKILL.md` files first and apply them accurately.\n\n" + inst

            prompt_text = f"Working Directory: `{workdir}`\n\n### Task Instruction\n{inst}"
            if agent == "zen":
                ar = run_zen_episode(
                    container_name=cname, prompt_text=prompt_text, creds=creds, scratch_dir=scratch_dir,
                    timeout_s=task["agent_timeout_s"], default_workdir=workdir, display=":99",
                    exec_user="0", max_turns=max_turns, tier2_desktop=False,
                )
            else:
                ar = run_stateact_on_container(
                    cname, prompt_text, creds, max_steps=max_turns, timeout_s=task["agent_timeout_s"],
                    workdir=workdir, display=":99", exec_user="0", allow_gui_subagents=False,
                )

            v_dir = (task["task_dir"] / "tests") if suite == "terminal_bench_2" else (task["task_dir"] / "tests" if (task["task_dir"] / "tests").is_dir() else (task["task_dir"] / "verifier"))
            v_mnt = "/tests" if suite == "terminal_bench_2" else ("/tests" if v_dir.name == "tests" else "/verifier")
            passed, sc, jmsg = run_harbor_verifier(cname, v_dir, v_mnt, workdir, ep_dir, timeout_s=task["verifier_timeout_s"])

            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {"benchmark": suite, "task_id": tid, "category": task["category"], "agent": ag_lbl, "model": creds["model"],
                   "status": "evaluated", "passed": passed, "final_score": round(sc, 4), "judge_message": jmsg,
                   "finished_at_utc": utc_now(), **ar_clean}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {"benchmark": suite, "task_id": tid, "category": task["category"], "agent": ag_lbl, "model": creds["model"],
                   "status": "error_runtime", "error": f"{type(exc).__name__}: {exc}"[:500], "passed": False,
                   "final_score": 0.0, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "finished_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
            if img:
                ps = set(subprocess.run(["docker", "ps", "-a", "--format", "{{.Image}}"], text=True, capture_output=True, check=False).stdout.splitlines())
                if img not in ps:
                    subprocess.run(["docker", "rmi", img], capture_output=True, check=False, timeout=45)
            ensure_data_disk_headroom(min_free_gb=16.0)
            shutil.rmtree(tmp_ep, ignore_errors=True)

    print(f"[{utc_now()}] START {suite} ({ag_lbl}) | count={len(targets)}/{denom} | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, t): t["task_id"] for t in targets}
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            if idx % 5 == 0 or idx == len(targets):
                s = write_standard_summary_and_csv(suite=suite, agent_name=ag_lbl, model_name=creds["model"], denom=denom, out_dir=out_dir)
                print(f"[{suite.upper()} {idx:03d}/{len(targets):03d}] {rec['task_id']:<28} pass={str(rec.get('passed')):<5} | Pass={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%)", flush=True)
    return write_standard_summary_and_csv(suite=suite, agent_name=ag_lbl, model_name=creds["model"], denom=denom, out_dir=out_dir)


def run_swe_skills_bench_suite(
    *,
    skill_mode: str,
    creds: dict[str, str],
    out_dir: Path,
    scratch_dir: Path,
    workers: int,
    timeout_s: int,
    max_turns: int,
    task_filter: set[str] | None,
    force_rerun: bool,
) -> dict[str, Any]:
    if str(SWESK_REPO) not in sys.path:
        sys.path.insert(0, str(SWESK_REPO))
    from adapters.swebench.adapter import swe_agentos_mounts
    from src.orchestrator.docker_manager import DockerManager, ExecutionResult
    from src.orchestrator.lifecycle import BenchmarkLifecycle
    from src.evaluator import ModularEvaluator
    import eval as swesk_eval_mod

    def _hard_exec(self: Any, command: str, timeout: int | None = None, workdir: str | None = None, user: str | None = None) -> Any:
        if not self.container:
            return ExecutionResult(exit_code=-1, stdout="", stderr="No container", duration=0, timed_out=False)
        eff_t = min(int(timeout or 240), 240)
        argv = ["docker", "exec", *(["-u", user] if user else []), *(["-w", workdir] if workdir else []), self.container.name, "/bin/bash", "-lc", command]
        t0 = time.monotonic()
        try:
            p = subprocess.run(argv, text=True, capture_output=True, check=False, timeout=eff_t)
            return ExecutionResult(exit_code=p.returncode, stdout=p.stdout or "", stderr=p.stderr or "", duration=round(time.monotonic() - t0, 3), timed_out=False)
        except subprocess.TimeoutExpired:
            return ExecutionResult(exit_code=124, stdout="", stderr=f"Timed out after {eff_t}s", duration=round(time.monotonic() - t0, 3), timed_out=True)

    DockerManager.execute_command = _hard_exec  # type: ignore[assignment]

    cfg_path = (SWESK_REPO / "config/benchmark_config.yaml") if (SWESK_REPO / "config/benchmark_config.yaml").is_file() else (SWESK_REPO / "config/skills_config.yaml")
    full_cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    full_cfg.setdefault("global", {})["container_backend"] = "docker"
    skills_list = list(full_cfg.get("skills") or [])
    if len(skills_list) != 98:
        raise RuntimeError(f"Expected 98 SWE-Skills-Bench skills, found {len(skills_list)}")

    by_img: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for scfg in skills_list:
        if task_filter is None or str(scfg["id"]) in task_filter:
            b_img = str((scfg.get("environment") or {}).get("base_image") or (full_cfg.get("global") or {}).get("base_image") or "zhangyiiiiii/swe-skills-bench-py311")
            by_img[b_img].append(scfg)

    ag_lbl = f"zen_{skill_mode}"

    async def _prep_or_eval(cname: str, scfg: dict[str, Any], sid: str, stage: str, repo_override: str | None = None) -> Any:
        dm = DockerManager()
        if not dm.attach_to_container(cname):
            raise RuntimeError(f"Attach failed: {cname}")
        if stage == "setup":
            lc = BenchmarkLifecycle(copy.deepcopy(full_cfg), sid, skill_mode="none", clean_container=False)
            lc.docker_manager = dm; lc.repo_dir = "/workspace"
            rcfg = scfg.get("repo") or {}
            rurl = rcfg.get("url")
            cache_tar = CEPH_SWESK_REPOS / f"{safe_slug(sid)}.tar"
            if rurl:
                rname = rurl.rstrip("/").split("/")[-1].replace(".git", "")
                ws_r = f"/workspace/{rname}"
                if cache_tar.is_file() and cache_tar.stat().st_size > 1024:
                    lc.repo_dir = ws_r
                    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", f"rm -rf {ws_r} && mkdir -p /workspace"], check=True, capture_output=True, timeout=20)
                    with cache_tar.open("rb") as fh:
                        subprocess.run(["docker", "exec", "-i", cname, "tar", "-C", "/workspace", "-xf", "-"], stdin=fh, check=True, capture_output=True, timeout=180)
                    await lc._run_setup_commands()
                    await lc._stage_pre_process()
                    return lc.repo_dir
                await lc._clone_repository(rurl, rcfg.get("commit", "HEAD"), rcfg.get("sparse_checkout"))
            await lc._run_setup_commands()
            await lc._stage_pre_process()
            return lc.repo_dir or "/workspace"
        else:
            md_hit = next((SWESK_REPO / "tasks").glob(f"batch*/{sid}.md"))
            sc2 = copy.deepcopy(scfg)
            g2 = copy.deepcopy(full_cfg.get("global") or {})
            logs: list[str] = []
            await swesk_eval_mod._copy_local_test_files(docker_manager=dm, skill_config=sc2, tests_dir=f"tests/{md_hit.parent.name}", log_func=logs.append)
            await swesk_eval_mod._ensure_pytest_installed(docker_manager=dm, log_func=logs.append)
            for ec in (sc2.get("evaluation") or (sc2.get("environment") or {}).get("evaluation") or []):
                ec.setdefault("params", {}).setdefault("working_dir", repo_override or "/workspace")
            ev = ModularEvaluator(docker_manager=dm, skill_config=sc2, global_config=g2)
            return await ev.evaluate_all()

    def _one_swesk(scfg: dict[str, Any], b_img: str) -> dict[str, Any]:
        sid = str(scfg["id"])
        ep_dir = out_dir / "episodes" / safe_slug(sid)
        rec_file = ep_dir / "record.json"
        if not force_rerun and rec_file.is_file():
            try:
                c = json.loads(rec_file.read_text(encoding="utf-8"))
                if c.get("status") == "evaluated" and not (c.get("turns", 0) == 0 and not c.get("passed")):
                    return c
            except Exception:
                pass
        ep_dir.mkdir(parents=True, exist_ok=True)
        cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-swk-{sid[:18]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
        try:
            env_flags = [x for k, v in (((scfg.get("environment") or {}).get("env_vars")) or {}).items() for x in ("-e", f"{k}={v}")]
            mounts = [*swe_agentos_mounts(), *runtime_zen_mounts()]
            subprocess.run(
                ["docker", "run", "-d", "--name", cname, "--network", "bridge", "--cpus", "2.0", "--memory", "6g", "--shm-size", "1g",
                 "-w", "/workspace", *env_flags, *mounts, "--entrypoint", "/bin/sleep", b_img, "infinity"],
                check=True, capture_output=True, timeout=60,
            )
            repo_dir = asyncio.run(_prep_or_eval(cname, scfg, sid, "setup"))
            subprocess.run(
                ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c",
                 "rm -rf /opt/task-skills /workspace/.skills && mkdir -p /home/user && "
                 "([ -e /usr/bin/python3 ] || ln -s /opt/agentos-py/bin/python3 /usr/bin/python3 || true) && "
                 "([ -e /usr/bin/python ] || ln -s /usr/bin/python3 /usr/bin/python || true)"],
                check=False, capture_output=True, timeout=20,
            )
            md_hit = next((SWESK_REPO / "tasks").glob(f"batch*/{sid}.md"))
            req_md = md_hit.read_text(encoding="utf-8")
            if skill_mode == "static_skill_md":
                h_sk = SWESK_REPO / "skills" / sid
                if h_sk.is_dir():
                    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", f"mkdir -p '/opt/task-skills/{sid}'"], check=True)
                    subprocess.run(["docker", "cp", f"{h_sk}/.", f"{cname}:/opt/task-skills/{sid}/"], check=True)
                    req_md = f"Static SWE Skill manual `{sid}` is installed at `/opt/task-skills/{sid}/SKILL.md`. Read and follow its guidance before editing `{repo_dir}`.\n\n" + req_md

            prompt_text = f"Target Repository Directory: `{repo_dir}`\n\n{req_md}"
            ar = run_zen_episode(
                container_name=cname, prompt_text=prompt_text, creds=creds, scratch_dir=scratch_dir,
                timeout_s=timeout_s, default_workdir=repo_dir, display=":99", exec_user="0",
                max_turns=max_turns, tier2_desktop=False,
            )
            eval_scores = asyncio.run(_prep_or_eval(cname, scfg, sid, "eval", repo_override=repo_dir))
            sc = float((eval_scores or {}).get("overall_score", 0.0) or 0.0)
            ps = sc >= 0.999999
            ar_clean = {k: v for k, v in ar.items() if k not in {"agent", "model"}}
            rec = {"benchmark": "swe_skills_bench", "skill_mode": skill_mode, "task_id": sid, "agent": ag_lbl,
                   "model": creds["model"], "status": "evaluated", "passed": ps, "final_score": round(sc, 4),
                   "finished_at_utc": utc_now(), **ar_clean}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        except Exception as exc:
            rec = {"benchmark": "swe_skills_bench", "skill_mode": skill_mode, "task_id": sid, "agent": ag_lbl,
                   "model": creds["model"], "status": "error_runtime", "error": f"{type(exc).__name__}: {exc}"[:500],
                   "passed": False, "final_score": 0.0, "wall_time_s": 0.0, "turns": 0, "total_tokens": 0, "finished_at_utc": utc_now()}
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)

    def _ensure_swesk_image(b_img: str) -> None:
        chk = subprocess.run(["docker", "image", "inspect", b_img, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
        if chk.returncode == 0:
            return
        if "node-ext" in b_img and (SWESK_REPO / "docker/node-ext/Dockerfile").is_file():
            subprocess.run(["docker", "build", "-q", "-t", b_img, str(SWESK_REPO / "docker/node-ext")], check=True, timeout=900)
            return
        if any(x in b_img for x in ("node22-ext", "hask-ext", "bun-ext")):
            subprocess.run(["docker", "pull", "-q", "zhangyiiiiii/swe-skills-bench-python:latest"], check=True, timeout=900)
            bdir = scratch_dir / "swesk_ext_build" / safe_slug(b_img)
            bdir.mkdir(parents=True, exist_ok=True)
            if "node22-ext" in b_img:
                df = (
                    "FROM zhangyiiiiii/swe-skills-bench-python:latest\nUSER root\nENV DEBIAN_FRONTEND=noninteractive\n"
                    "RUN apt-get update && apt-get install -y --no-install-recommends build-essential curl ca-certificates && rm -rf /var/lib/apt/lists/*\n"
                    "RUN set -e && base='https://nodejs.org/dist/latest-v22.x' && "
                    "fn=$(curl -fsSL \"$base/\" | grep -oE 'node-v22[0-9.]*-linux-x64\\.tar\\.gz' | head -1) && "
                    "curl -fsSL \"$base/$fn\" -o /tmp/node.tgz && tar -xzf /tmp/node.tgz -C /usr/local --strip-components=1 && "
                    "rm -f /tmp/node.tgz && npm install -g pnpm yarn\n"
                )
            elif "hask-ext" in b_img:
                df = (
                    "FROM zhangyiiiiii/swe-skills-bench-python:latest\nUSER root\nENV DEBIAN_FRONTEND=noninteractive\n"
                    "RUN apt-get update && apt-get install -y --no-install-recommends ghc cabal-install shellcheck libgmp-dev zlib1g-dev build-essential && "
                    "rm -rf /var/lib/apt/lists/* && (cabal update || true) && (su dev -c 'cabal update' || true)\n"
                )
            else:
                df = (
                    "FROM zhangyiiiiii/swe-skills-bench-python:latest\nUSER root\nENV DEBIAN_FRONTEND=noninteractive\n"
                    "RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends unzip curl git cmake ninja-build pkg-config golang lsb-release wget software-properties-common gnupg xz-utils && "
                    "(timeout 240 bash -c 'wget -qO- https://apt.llvm.org/llvm.sh | bash -s -- 21 && apt-get install -y -qq clang-21 lld-21' || apt-get install -y -qq clang lld) && rm -rf /var/lib/apt/lists/*\n"
                    "ENV RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/usr/local/cargo BUN_INSTALL=/usr/local/bun\n"
                    "RUN curl --connect-timeout 15 --max-time 300 --retry 3 --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable && "
                    "TC=$(ls -d /usr/local/rustup/toolchains/stable-*/bin | head -1) && "
                    "for b in \"$TC\"/*; do ln -sf \"$b\" /usr/local/bin/$(basename \"$b\"); done && chmod -R a+rwX /usr/local/cargo /usr/local/rustup\n"
                    "RUN curl --connect-timeout 15 --max-time 180 --retry 3 -fsSL https://bun.sh/install | bash && ln -sf /usr/local/bun/bin/bun /usr/local/bin/bun\n"
                    "RUN ZIG_VER=0.15.1 && (curl --connect-timeout 15 --max-time 180 -fsSL \"https://zig.linus.dev/zig/zig-x86_64-linux-${ZIG_VER}.tar.xz\" -o /tmp/zig.tar.xz || "
                    "curl --connect-timeout 15 --max-time 180 -fsSL \"https://pkg.machengine.org/zig/zig-x86_64-linux-${ZIG_VER}.tar.xz\" -o /tmp/zig.tar.xz || "
                    "curl --connect-timeout 15 --max-time 240 -fsSL \"https://ziglang.org/download/${ZIG_VER}/zig-x86_64-linux-${ZIG_VER}.tar.xz\" -o /tmp/zig.tar.xz || "
                    "curl --connect-timeout 15 --max-time 240 -fsSL \"https://ziglang.org/download/${ZIG_VER}/zig-linux-x86_64-${ZIG_VER}.tar.xz\" -o /tmp/zig.tar.xz) && "
                    "mkdir -p /usr/local/zig && tar -xJf /tmp/zig.tar.xz -C /usr/local/zig --strip-components=1 && rm -f /tmp/zig.tar.xz && "
                    "ln -sf /usr/local/zig/zig /usr/local/bin/zig\n"
                )
            (bdir / "Dockerfile").write_text(df, encoding="utf-8")
            subprocess.run(["docker", "build", "-q", "-t", b_img, str(bdir)], check=True, timeout=1200)
            return
        subprocess.run(["docker", "pull", "-q", b_img], check=False, timeout=900)

    done_cnt = 0
    total_cnt = sum(len(v) for v in by_img.values())
    print(f"[{utc_now()}] START swe_skills_bench ({ag_lbl}) | count={total_cnt}/98 | workers={workers}", flush=True)
    for b_img, group in sorted(by_img.items()):
        need_pull = force_rerun or any(
            not (out_dir / "episodes" / safe_slug(str(sc["id"])) / "record.json").is_file()
            or json.loads((out_dir / "episodes" / safe_slug(str(sc["id"])) / "record.json").read_text(encoding="utf-8")).get("status") != "evaluated"
            for sc in group
        )
        if need_pull:
            ensure_data_disk_headroom(min_free_gb=14.0)
            _ensure_swesk_image(b_img)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(_one_swesk, sc, b_img): sc["id"] for sc in group}
            for fut in as_completed(futs):
                rec = fut.result()
                done_cnt += 1
                s = write_standard_summary_and_csv(suite="swe_skills_bench", agent_name=ag_lbl, model_name=creds["model"], denom=98, out_dir=out_dir)
                print(f"[SWESK {done_cnt:03d}/{total_cnt:03d}] {rec['task_id']:<28} score={rec.get('final_score',0):.2f} | Mean={s['mean_score_pct']}%", flush=True)
        if need_pull:
            subprocess.run(["docker", "rmi", b_img], capture_output=True, check=False, timeout=45)
    return write_standard_summary_and_csv(suite="swe_skills_bench", agent_name=ag_lbl, model_name=creds["model"], denom=98, out_dir=out_dir)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--suite",
        required=True,
        choices=[
            "gcbench", "opencomputer", "osworld_v2", "osworld_v1_full369", "osworld_v1", "osworld_verified",
            "officeworld", "officebench", "swebench_verified", "terminal_bench_2",
            "skillsbench", "swe_skills_bench", "miniwob_plusplus",
        ],
    )
    ap.add_argument("--agent", default="zen", choices=["zen", "stateact", "stateact_no_gui"])
    ap.add_argument("--ablation-arm", default=None, choices=list(ABLATION_ARMS.keys()))
    ap.add_argument("--skill-mode", default=None, choices=["no_skills", "curated_skills", "static_skill_md"])
    ap.add_argument("--model", default="hy4")
    ap.add_argument("--image", default="zen:latest")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--timeout", type=int, default=0)
    ap.add_argument("--max-turns", type=int, default=0)
    ap.add_argument("--scratch-dir", type=Path, default=AGENTICOS_ROOT / "timeline-task/1225rewrite/.scratch")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cross-reuse-dir", type=Path, default=None)
    ap.add_argument("--tasks", nargs="*", default=None)
    ap.add_argument("--tasks-file", type=Path, default=None)
    ap.add_argument("--force-rerun", action="store_true")
    args = ap.parse_args(argv)

    scratch_dir = args.scratch_dir.resolve()
    for sub in ("tmp", "zen_tx", "cache"):
        (scratch_dir / sub).mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(scratch_dir / "tmp")

    creds = {**resolve_gateway_credentials(args.model, args.model), "family": args.model, "model": args.model}
    task_filter: set[str] | None = set(args.tasks) if args.tasks else None
    if args.tasks_file and args.tasks_file.is_file():
        loaded_ids = json.loads(args.tasks_file.read_text(encoding="utf-8"))
        task_filter = set(str(x) for x in loaded_ids)

    default_caps = {
        "gcbench": (330, 85),
        "opencomputer": (420, 85),
        "osworld_v2": (1800, 210),
        "osworld_v1_full369": (600, 90),
        "osworld_v1": (600, 90),
        "osworld_verified": (600, 90),
        "officeworld": (420, 70),
        "officebench": (420, 70),
        "swebench_verified": (900, 90),
        "terminal_bench_2": (600, 85),
        "skillsbench": (600, 85),
        "swe_skills_bench": (600, 85),
        "miniwob_plusplus": (180, 35),
    }
    def_to, def_mt = default_caps[args.suite]
    timeout_s = args.timeout if args.timeout > 0 else def_to
    max_turns = args.max_turns if args.max_turns > 0 else def_mt

    out_dir = args.out.resolve()
    # When invoked from `02_rerun_remaining_benchmarks_unified_zen.py` with `--out .../runs/<suite>`,
    # place single-arm results under `out_dir / <agent>` unless `out_dir.name` already names the arm!
    arm_sub = _agent_label(args.agent, args.ablation_arm, args.skill_mode)
    if out_dir.name == args.suite and args.suite not in {"skillsbench", "swe_skills_bench"}:
        out_dir = out_dir / arm_sub

    if args.suite in {"gcbench", "opencomputer"}:
        res = run_gvc_or_oc_suite(
            suite=args.suite, creds=creds, out_dir=out_dir, scratch_dir=scratch_dir, workers=args.workers,
            timeout_s=timeout_s, max_turns=max_turns, agent=args.agent, ablation_arm=args.ablation_arm,
            task_filter=task_filter, cross_reuse_dir=args.cross_reuse_dir, force_rerun=args.force_rerun,
        )
    elif args.suite == "osworld_v2":
        res = run_osworld_v2_suite(
            creds=creds, image=args.image, out_dir=out_dir, scratch_dir=scratch_dir, workers=args.workers,
            timeout_s=timeout_s, max_turns=max_turns, agent=args.agent, ablation_arm=args.ablation_arm,
            task_filter=task_filter, force_rerun=args.force_rerun,
        )
    elif args.suite in {"osworld_v1_full369", "osworld_v1", "osworld_verified"}:
        res = run_osworld_v1_suite(
            creds=creds, image=args.image, out_dir=out_dir, scratch_dir=scratch_dir, workers=args.workers,
            timeout_s=timeout_s, max_turns=max_turns, agent=args.agent, ablation_arm=args.ablation_arm,
            task_filter=task_filter, force_rerun=args.force_rerun,
        )
    elif args.suite in {"officeworld", "officebench"}:
        res = run_officeworld_or_officebench_suite(
            suite=args.suite, creds=creds, image=args.image, out_dir=out_dir, scratch_dir=scratch_dir,
            workers=args.workers, timeout_s=timeout_s, max_turns=max_turns, agent=args.agent,
            ablation_arm=args.ablation_arm, task_filter=task_filter, force_rerun=args.force_rerun,
        )
    elif args.suite == "miniwob_plusplus":
        res = run_miniwob_suite(
            creds=creds, image=args.image, out_dir=out_dir, scratch_dir=scratch_dir, workers=args.workers,
            timeout_s=timeout_s, max_turns=max_turns, task_filter=task_filter, force_rerun=args.force_rerun,
        )
    elif args.suite == "swebench_verified":
        res = run_swebench_suite(
            creds=creds, out_dir=out_dir, scratch_dir=scratch_dir, workers=args.workers,
            timeout_s=timeout_s, max_turns=max_turns, task_filter=task_filter, force_rerun=args.force_rerun,
        )
    elif args.suite == "terminal_bench_2":
        res = run_tb2_or_skillsbench_suite(
            suite="terminal_bench_2", skill_mode="no_skills", creds=creds, out_dir=out_dir, scratch_dir=scratch_dir,
            workers=args.workers, max_turns=max_turns, agent=args.agent, task_filter=task_filter, force_rerun=args.force_rerun,
        )
    elif args.suite == "skillsbench":
        modes = [args.skill_mode] if args.skill_mode else ["no_skills", "curated_skills"]
        res = {}
        for m in modes:
            sub_out = out_dir if out_dir.name == f"zen_{m}" else (out_dir / f"zen_{m}")
            res[m] = run_tb2_or_skillsbench_suite(
                suite="skillsbench", skill_mode=m, creds=creds, out_dir=sub_out, scratch_dir=scratch_dir,
                workers=args.workers, max_turns=max_turns, agent="zen", task_filter=task_filter, force_rerun=args.force_rerun,
            )
    elif args.suite == "swe_skills_bench":
        modes = [args.skill_mode] if args.skill_mode else ["no_skills", "static_skill_md"]
        res = {}
        for m in modes:
            sub_out = out_dir if out_dir.name == f"zen_{m}" else (out_dir / f"zen_{m}")
            res[m] = run_swe_skills_bench_suite(
                skill_mode=m, creds=creds, out_dir=sub_out, scratch_dir=scratch_dir, workers=args.workers,
                timeout_s=timeout_s, max_turns=max_turns, task_filter=task_filter, force_rerun=args.force_rerun,
            )
    else:
        raise ValueError(args.suite)

    print(f"[{utc_now()}] SUITE COMPLETE ({args.suite}) -> {json.dumps(res, ensure_ascii=False)[:900]}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
