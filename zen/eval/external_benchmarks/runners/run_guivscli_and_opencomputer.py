#!/usr/bin/env python3
"""Official Full-Denominator Runner for:
1. `GUI-vs-CLI` (Zhou et al., 2026, arXiv:2606.24551) — 440 tasks across 18 apps & 12 workflows
2. `OpenComputer` (Wei et al., 2026, arXiv:2605.19769) — 900 publicly released tasks across 32 apps

Strictly enforces `AGENTS.md`:
- `verifiers/<app>/<app>.py` is NEVER uploaded into the Actor container during agent execution;
  it is uploaded ONLY AFTER `execute_harness_in_container` has terminated.
- Uses the official `gui-synth-env-desktop:latest` desktop container (`Xvfb :0`, `xfce4`, `UNO`, `CDP`),
  official `prepare_task_hooks` / `prepare_profile_hooks` / `launch_app`, and unmodified `verify_task`.
- Reuses verified identical episodes between `GUI-vs-CLI` and `OpenComputer` (verified by SHA-256 of
  `(app, task, env, verification)`) so shared tasks are evaluated once without redundant compute.
- Automatically updates `to-user/AgentOS-外部主流评测基准完整结果与基线溯源报告.{md,docx}` as each suite completes.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

CEPH_REPOS = ROOT / "data/cache_2026/2026-repos"
OC_REPO = (CEPH_REPOS / "OpenComputer") if (CEPH_REPOS / "OpenComputer").is_dir() else Path("/data/tmp/2026-repos/OpenComputer")
GVC_REPO = ROOT / "data/upstream/gui-vs-cli"
GVC_HF_JSONL = ROOT / "data/upstream/gui-vs-cli-hf/tasks.jsonl"
LOCAL_TMP = ROOT / "runs/.tmp_staging"
LOCAL_TMP.mkdir(parents=True, exist_ok=True)

if str(OC_REPO) not in sys.path:
    sys.path.insert(0, str(OC_REPO))

from adapters.swebench.adapter import swe_agentos_mounts
from scripts.benchmarks.run_benchmark import resolve_gateway_credentials
from scripts.benchmarks.run_multi_agent_experiment import (
    CLAUDE_DIR,
    CODEX_BIN,
    DSH_DIR,
    HARNESS_LOCKS,
    NODE_DIR,
    _harvest_os_telemetry,
    build_prompt,
    execute_harness_in_container,
    utc_now,
)

# Import official OpenComputer / GUI-vs-CLI runtime & verification modules
import computer_env.backends.docker.runtime as oc_docker_rt
from computer_env import create_env
from evaluation.apps.base import AppContext
from evaluation.apps.registry import get_app_spec
from evaluation.runtime.run_config import DISPLAY_HEIGHT, DISPLAY_WIDTH
import evaluation.runtime.verification as oc_verif

# Inject read-only AgentOS + harness volume mounts into `DockerEnvironment` containers
_ORIG_BUILD_ARGV = oc_docker_rt._build_docker_run_argv


def _patched_build_docker_run_argv(*, options, container_name: str) -> list[str]:
    argv = list(_ORIG_BUILD_ARGV(options=options, container_name=container_name))
    extra_mounts = [
        "-v", f"{NODE_DIR}:/opt/node:ro",
        "-v", f"{DSH_DIR}:/opt/dsh:ro",
        "-v", f"{CODEX_BIN}:/opt/codex/codex:ro",
        "-v", f"{CLAUDE_DIR}:/opt/claude-code:ro",
        *swe_agentos_mounts(),
    ]
    # Insert right before the final `options.docker_image` positional arg
    return argv[:-1] + extra_mounts + [argv[-1]]


oc_docker_rt._build_docker_run_argv = _patched_build_docker_run_argv

# 12 Workflow Categories in Zhou et al. (2026) Table 1 & Table 3
GVC_WORKFLOW_MAP = {
    "gimp": "Vis.",
    "krita": "Vis.",
    "drawio": "Vis.",
    "audacity": "Aud.",
    "musescore3": "Aud.",
    "obsidian": "Know.",
    "zotero": "Know.",
    "freecad": "CAD.",
    "cloudcompare": "CAD.",
    "renderdoc": "Gra.",
    "libreoffice_writer": "Doc.",
    "shotcut": "Vid.",
    "obs": "Vid.",
    "libreoffice_calc": "Sheet.",
    "libreoffice_impress": "Slide.",
    "zoom": "Comm.",
    "godot4": "Game",
    "chrome": "Web",
}

LIBREOFFICE_RELOAD_MODES = {
    "libreoffice_calc": "--calc",
    "libreoffice_impress": "--impress",
    "libreoffice_writer": "--writer",
    "libreoffice_draw": "--draw",
}

_SUMMARY_LOCK = threading.Lock()


def _safe_slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:76]


def _task_spec_sha256(t: dict[str, Any]) -> str:
    canonical = {
        "id": t["id"],
        "app": t["app"],
        "task": t.get("task_fair") or t.get("task"),
        "env": t.get("env") or {},
        "verification": t.get("verification") or [],
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def build_asset_locator() -> tuple[dict[str, Path], dict[str, Path]]:
    """Map task_id -> env_dir and filename -> fallback asset path across OpenComputer & gui-vs-cli."""
    task_env_dirs: dict[str, Path] = {}
    file_fallbacks: dict[str, Path] = {}

    for root in (OC_REPO / "task_generator/tasks", GVC_REPO / "task_generator/tasks", GVC_REPO / "task_generator/tasks_grounding"):
        if not root.is_dir():
            continue
        for env_dir in root.rglob("env"):
            if not env_dir.is_dir():
                continue
            tid = env_dir.parent.name
            task_env_dirs.setdefault(tid, env_dir)
            for fp in env_dir.rglob("*"):
                if fp.is_file():
                    rel = fp.relative_to(env_dir).as_posix()
                    file_fallbacks.setdefault(rel, fp)
                    file_fallbacks.setdefault(fp.name, fp)
    return task_env_dirs, file_fallbacks


def stage_task_env_files(sandbox, task: dict[str, Any], task_env_dirs: dict[str, Path], file_fallbacks: dict[str, Path]) -> None:
    env_block = task.get("env") or {}
    files = env_block.get("files") or []
    tid = task["id"]
    env_dir = task_env_dirs.get(tid)

    missing_any = False
    for entry in files:
        fname = entry["filename"]
        remote_path = entry["sandbox_path"]
        remote_dir = str(Path(remote_path).parent)
        sandbox.commands.run(f"mkdir -p {shlex.quote(remote_dir)}", timeout=10)
        src: Path | None = None
        if env_dir and (env_dir / fname).is_file():
            src = env_dir / fname
        elif fname in file_fallbacks:
            src = file_fallbacks[fname]
        elif Path(fname).name in file_fallbacks:
            src = file_fallbacks[Path(fname).name]

        if src and src.is_file():
            sandbox.files.write(remote_path, src.read_bytes())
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
        if not fname.startswith("setup_"):
            continue
        if s_path.endswith(".py"):
            sandbox.commands.run(f"python3 {shlex.quote(s_path)}", timeout=60)
        elif s_path.endswith(".sh"):
            sandbox.commands.run(f"bash {shlex.quote(s_path)}", timeout=60)


def bootstrap_agentos_in_desktop_container(cname: str) -> None:
    bootstrap_sh = """
set -e
mkdir -p /home/agent/.codex /os /var/lib/agentos/tx /var/lib/agentos/journal /var/lib/agentos/devices /run/agentos /home/user/.agents/skills
cat > /usr/local/bin/agentos <<'EOF'
#!/bin/bash
export PYTHONPATH="/opt/agentos/src${PYTHONPATH:+:$PYTHONPATH}"
exec /opt/agentos-py/bin/python3 -m agentos "$@"
EOF
chmod 0755 /usr/local/bin/agentos
ln -sfn /usr/share/agentos/skills/* /home/user/.agents/skills/ 2>/dev/null || true
chown -R 1000:1000 /home/agent /os /var/lib/agentos /run/agentos /home/user/.agents
PYTHONPATH=/opt/agentos/src nohup /opt/agentos-py/bin/python3 -m agentos.kernel.daemon --socket /run/agentos/os.sock >/tmp/agentosd.log 2>&1 &
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  [ -S /run/agentos/os.sock ] && chmod 0666 /run/agentos/os.sock && break
  sleep 0.2
done
"""
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", bootstrap_sh], check=True, capture_output=True, text=True, timeout=60)
    subprocess.run(
        ["docker", "exec", cname, "/usr/local/bin/os", "mut", "sys://telemetry", '{"action":"reset"}'],
        capture_output=True, check=False, timeout=15,
    )


def _get_reload_path(task: dict[str, Any]) -> str | None:
    rfiles = (task.get("env") or {}).get("reload_files") or []
    if rfiles:
        return str(rfiles[0])
    for f in (task.get("env") or {}).get("files") or []:
        if f.get("sandbox_path"):
            return str(f["sandbox_path"])
    return None


def _file_mtime_ns(cname: str, path: str | None) -> int:
    if not path:
        return 0
    p = subprocess.run(["docker", "exec", cname, "/usr/bin/stat", "-c", "%Y%N", path], text=True, capture_output=True, check=False)
    if p.returncode != 0:
        return 0
    m = re.match(r"^(\d+)", (p.stdout or "").strip())
    return int(m.group(1)) if m else 0


def _maybe_reload_libreoffice(sandbox, cname: str, app_name: str, task: dict[str, Any], pre_mtime: int) -> None:
    mode = LIBREOFFICE_RELOAD_MODES.get(app_name)
    if not mode:
        return
    rpath = _get_reload_path(task)
    if not rpath:
        return
    post_mtime = _file_mtime_ns(cname, rpath)
    # Reload from disk into LibreOffice UNO if the file on disk was modified/created during agent execution
    if post_mtime > pre_mtime or pre_mtime == 0:
        q = shlex.quote(rpath)
        cmd = (
            "pkill -x soffice.bin 2>/dev/null || true; "
            "pkill -x soffice 2>/dev/null || true; "
            "sleep 1; "
            f"soffice {mode} '--accept=socket,host=localhost,port=2002;urp;' --norestore --nologo {q} >/tmp/lo_reload.log 2>&1 & "
            "sleep 4"
        )
        try:
            sandbox.commands.run(cmd, timeout=20)
        except Exception:
            pass


def _should_retry_gateway(agent_res: dict[str, Any], tmp_ep: Path) -> bool:
    if agent_res.get("tool_call_count", 0) > 0:
        return False
    ev_txt = (tmp_ep / "events.jsonl").read_text(encoding="utf-8", errors="ignore") if (tmp_ep / "events.jsonl").is_file() else ""
    err_txt = (tmp_ep / "stderr.log").read_text(encoding="utf-8", errors="ignore") if (tmp_ep / "stderr.log").is_file() else ""
    blob = (ev_txt + "\n" + err_txt).lower()
    for pat in ("429", "too many requests", "rate limit", "267429", "502", "503", "504", "bad gateway", "econnreset", "etimedout", "fetch failed"):
        if pat in blob:
            return True
    return False


def run_one_desktop_task(
    *,
    bmark: str,
    task: dict[str, Any],
    creds: dict[str, str],
    out_dir: Path,
    docker_image: str,
    image_id: str,
    timeout_s: int,
    task_env_dirs: dict[str, Path],
    file_fallbacks: dict[str, Path],
    cross_reuse_dir: Path | None = None,
) -> dict[str, Any]:
    tid = task["id"]
    app_name = task["app"]
    spec_sha = _task_spec_sha256(task)
    ep_dir = out_dir / "episodes" / _safe_slug(tid)
    rec_file = ep_dir / "record.json"

    if rec_file.is_file():
        try:
            cached = json.loads(rec_file.read_text(encoding="utf-8"))
            if cached.get("status") == "evaluated" and not (
                cached.get("tool_call_count", 0) == 0 and not cached.get("passed") and cached.get("wall_time_s", 99) < 12.0
            ):
                return cached
        except Exception:
            pass

    # Check exact SHA-256 spec match in `cross_reuse_dir` (e.g. reusing verified GUI-vs-CLI episode for OpenComputer)
    if cross_reuse_dir is not None:
        other_rec_f = cross_reuse_dir / "episodes" / _safe_slug(tid) / "record.json"
        if other_rec_f.is_file():
            try:
                orec = json.loads(other_rec_f.read_text(encoding="utf-8"))
                if orec.get("status") == "evaluated" and orec.get("task_spec_sha256") == spec_sha:
                    ep_dir.mkdir(parents=True, exist_ok=True)
                    cloned = dict(orec)
                    cloned["benchmark"] = bmark
                    cloned["reused_identical_spec_from"] = orec.get("benchmark")
                    rec_file.write_text(json.dumps(cloned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    return cloned
            except Exception:
                pass

    ep_dir.mkdir(parents=True, exist_ok=True)
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"{bmark[:4]}-{_safe_slug(tid)[:16]}-", dir=LOCAL_TMP))
    sandbox = None

    try:
        app_spec = get_app_spec(app_name)
        sandbox = create_env(
            backend="docker",
            timeout=timeout_s + 240,
            resolution=(DISPLAY_WIDTH, DISPLAY_HEIGHT),
            docker_image=docker_image,
            docker_platform="linux/amd64",
            docker_shm_size="2g",
            docker_memory="6g",
            docker_cpus="2",
            docker_ready_timeout=90,
            app_name=app_name,
            docker_metadata={"benchmark": bmark, "task_id": tid},
        )
        cname = sandbox.container_id

        # 1. Stage ONLY public task env files + app launch (NO verifier uploaded before agent!)
        stage_task_env_files(sandbox, task, task_env_dirs, file_fallbacks)
        app_context = AppContext(
            sandbox=sandbox,
            app_spec=app_spec,
            task=task,
            env_backend="docker",
            display_width=DISPLAY_WIDTH,
            display_height=DISPLAY_HEIGHT,
        )
        for hook in app_spec.prepare_task_hooks:
            hook(app_context)
        for hook in app_spec.prepare_profile_hooks:
            hook(app_context)

        launch_cmd = app_spec.build_launch_command(app_context)
        sandbox.commands.run(launch_cmd, background=True)
        for hook in app_spec.post_launch_hooks:
            try:
                hook(app_context)
            except Exception:
                pass
        # Brief wait for app socket/profile readiness
        for _ in range(8):
            try:
                if app_spec.ready_check(sandbox):
                    break
            except Exception:
                pass
            time.sleep(1.0)

        rpath = _get_reload_path(task)
        pre_mtime = _file_mtime_ns(cname, rpath)

        # 2. Bootstrap AgentOS daemon & tools inside container
        bootstrap_agentos_in_desktop_container(cname)

        instruction_text = str(task.get("task_fair") or task.get("task") or "")
        env_files_list = [f.get("sandbox_path") for f in ((task.get("env") or {}).get("files") or []) if f.get("sandbox_path")]
        public_task: dict[str, Any] = {
            "benchmark": bmark,
            "task_id": tid,
            "instruction": (
                f"Target Application: `{app_name}` (running on `DISPLAY=:0`, user home `/home/user`).\n"
                + (f"Seeded Sandbox Files: {', '.join(env_files_list)}\n\n" if env_files_list else "\n")
                + instruction_text
            ),
        }
        prompt_text = build_prompt(public_task, mode="middleware")
        agent_res = execute_harness_in_container(
            harness="deepseek-harness",
            cname=cname,
            prompt_text=prompt_text,
            creds=creds,
            task_out=tmp_ep,
            timeout_s=timeout_s,
            mode="middleware",
            default_workdir="/home/user",
        )
        for backoff_s in (5.0, 12.0, 25.0, 45.0):
            if _should_retry_gateway(agent_res, tmp_ep):
                time.sleep(backoff_s + random.uniform(0.0, 3.0))
                agent_res = execute_harness_in_container(
                    harness="deepseek-harness",
                    cname=cname,
                    prompt_text=prompt_text,
                    creds=creds,
                    task_out=tmp_ep,
                    timeout_s=timeout_s,
                    mode="middleware",
                    default_workdir="/home/user",
                )
            else:
                break

        os_telemetry = _harvest_os_telemetry(cname, ep_dir)

        # 3. STRICT POST-EPISODE VERIFICATION: reload LibreOffice if disk file modified, then upload & run official verifier
        _maybe_reload_libreoffice(sandbox, cname, app_name, task, pre_mtime)

        sandbox.commands.run("mkdir -p /home/user/verifiers", timeout=10)
        sandbox.files.write(app_spec.verifier_remote, Path(app_spec.verifier_local).read_text(encoding="utf-8"))

        # Configure LLM fallback judge to `hy4` gateway for the ~10 tasks with `judge == "llm"`
        os.environ["OPENAI_BASE_URL"] = creds["base_url"]
        os.environ["OPENAI_API_KEY"] = creds["api_key"]
        os.environ["JUDGE_BASE_URL"] = creds["base_url"]
        os.environ["JUDGE_API_KEY"] = creds["api_key"]
        oc_verif.JUDGE_BASE_URL = creds["base_url"]
        oc_verif.JUDGE_MODEL = creds["model"]

        checks_passed, checks_total, details = oc_verif.verify_task(
            sandbox, app_name, task.get("verification") or [], trajectory=None, traj_dir=None
        )
        reward = round(checks_passed / checks_total, 4) if checks_total > 0 else 0.0
        passed = checks_total > 0 and (checks_passed == checks_total)

        for fn in ("events.jsonl", "stderr.log", "prompt.txt"):
            if (tmp_ep / fn).is_file():
                shutil.copy2(tmp_ep / fn, ep_dir / fn)
        (ep_dir / "verification_details.json").write_text(json.dumps(details, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")

        rec = {
            "benchmark": bmark,
            "task_id": tid,
            "app": app_name,
            "workflow": GVC_WORKFLOW_MAP.get(app_name, "Other"),
            "task_spec_sha256": spec_sha,
            "status": "evaluated",
            "harness": "deepseek-harness",
            "harness_lock": HARNESS_LOCKS["deepseek-harness"],
            "model": creds["model"],
            "mode": "middleware",
            "image": docker_image,
            "image_id": image_id,
            "checks_passed": checks_passed,
            "checks_total": checks_total,
            "passed": passed,
            "final_score": reward,
            "wall_time_s": agent_res["wall_time_s"],
            "timed_out": agent_res["timed_out"],
            "exit_code": agent_res["exit_code"],
            "turns": agent_res["turns"],
            "tool_call_count": agent_res["tool_call_count"],
            "input_tokens": agent_res["input_tokens"],
            "output_tokens": agent_res["output_tokens"],
            "total_tokens": agent_res["total_tokens"],
            "os_syscall_calls": agent_res["os_syscall_calls"],
            "mcp_agentos_calls": agent_res["mcp_agentos_calls"],
            "os_telemetry": os_telemetry,
            "finished_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rec
    except Exception as exc:
        rec = {
            "benchmark": bmark,
            "task_id": tid,
            "app": app_name,
            "workflow": GVC_WORKFLOW_MAP.get(app_name, "Other"),
            "task_spec_sha256": spec_sha,
            "status": "error_runtime",
            "blocker_reason": f"{type(exc).__name__}: {exc}"[:600],
            "passed": False,
            "final_score": 0.0,
            "checks_passed": 0,
            "checks_total": len(task.get("verification") or []),
            "wall_time_s": 0.0,
            "timed_out": False,
            "turns": 0,
            "tool_call_count": 0,
            "total_tokens": 0,
            "finished_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rec
    finally:
        if sandbox is not None:
            try:
                sandbox.kill()
            except Exception:
                pass
        shutil.rmtree(tmp_ep, ignore_errors=True)


def write_desktop_suite_summary(bmark: str, denom: int, bmark_dir: Path) -> dict[str, Any]:
    with _SUMMARY_LOCK:
        eps_dir = bmark_dir / "episodes"
        records: list[dict[str, Any]] = []
        if eps_dir.is_dir():
            for rf in sorted(eps_dir.glob("*/record.json")):
                try:
                    records.append(json.loads(rf.read_text(encoding="utf-8")))
                except Exception:
                    pass
        evaluated = [r for r in records if r.get("status") == "evaluated"]
        errors = [r for r in records if r.get("status") == "error_runtime"]
        passed_cnt = sum(1 for r in evaluated if r.get("passed"))
        total_score = sum(float(r.get("final_score", 0.0)) for r in evaluated)
        wt = [float(r.get("wall_time_s", 0.0)) for r in evaluated if float(r.get("wall_time_s", 0.0)) > 0]
        tok = [int(r.get("total_tokens", 0)) for r in evaluated]

        by_wf: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_app: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in records:
            by_wf[str(r.get("workflow") or "Other")].append(r)
            by_app[str(r.get("app") or "unknown")].append(r)

        workflow_breakdown = {
            wf: {
                "count": len(rs),
                "passed": sum(1 for x in rs if x.get("passed")),
                "full_pass_rate_pct": round(sum(1 for x in rs if x.get("passed")) / len(rs) * 100.0, 2) if rs else 0.0,
                "avg_reward_pct": round(sum(float(x.get("final_score", 0.0)) for x in rs) / len(rs) * 100.0, 2) if rs else 0.0,
            }
            for wf, rs in sorted(by_wf.items())
        }
        app_breakdown = {
            ap: {
                "count": len(rs),
                "passed": sum(1 for x in rs if x.get("passed")),
                "full_pass_rate_pct": round(sum(1 for x in rs if x.get("passed")) / len(rs) * 100.0, 2) if rs else 0.0,
                "avg_reward_pct": round(sum(float(x.get("final_score", 0.0)) for x in rs) / len(rs) * 100.0, 2) if rs else 0.0,
            }
            for ap, rs in sorted(by_app.items())
        }

        summary = {
            "updated_at_utc": utc_now(),
            "benchmark": bmark,
            "official_denominator": denom,
            "completed_records": len(records),
            "remaining_tasks": max(0, denom - len(records)),
            "evaluated_count": len(evaluated),
            "blocked_count": 0,
            "runtime_error_count": len(errors),
            "passed_binary": passed_cnt,
            "pass_rate_full_denominator": round(passed_cnt / denom, 4) if denom else 0.0,
            "pass_rate_pct": round(passed_cnt / denom * 100.0, 2) if denom else 0.0,
            "mean_score_full_denominator": round(total_score / denom, 4) if denom else 0.0,
            "mean_score_pct": round(total_score / denom * 100.0, 2) if denom else 0.0,
            "pass_rate_over_evaluated": round(passed_cnt / len(evaluated), 4) if evaluated else 0.0,
            "mean_wall_time_s": round(statistics.mean(wt), 2) if wt else 0.0,
            "median_wall_time_s": round(statistics.median(wt), 2) if wt else 0.0,
            "mean_total_tokens": round(statistics.mean(tok), 1) if tok else 0.0,
            "timeouts": sum(1 for r in evaluated if r.get("timed_out")),
            "total_os_syscall_calls": sum(len(r.get("os_syscall_calls") or []) for r in evaluated),
            "total_mcp_agentos_calls": sum(len(r.get("mcp_agentos_calls") or []) for r in evaluated),
            "workflow_breakdown": workflow_breakdown,
            "app_breakdown": app_breakdown,
        }
        bmark_dir.mkdir(parents=True, exist_ok=True)
        (bmark_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return summary


def refresh_external_report() -> None:
    upd = ROOT / "scripts/benchmarks/update_external_benchmark_report.py"
    if upd.is_file():
        subprocess.run([sys.executable, str(upd)], check=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--suite", choices=["gui_vs_cli", "opencomputer", "both"], default="both")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--timeout", type=int, default=420)
    ap.add_argument("--image", default="gui-synth-env-desktop:latest")
    ap.add_argument("--tasks", nargs="*", default=None)
    ap.add_argument("--reverse", action="store_true")
    ap.add_argument("--model", default="hy4")
    ap.add_argument("--family", default="hy4")
    ap.add_argument("--run-root", type=Path, default=ROOT / "runs/full-dsh-hy4-20261203")
    args = ap.parse_args(argv)

    creds = resolve_gateway_credentials(family=args.family, model=args.model)
    image_id = subprocess.check_output(["docker", "image", "inspect", args.image, "--format", "{{.Id}}"], text=True).strip()
    task_env_dirs, file_fallbacks = build_asset_locator()
    task_filter = set(args.tasks) if args.tasks else None

    gvc_dir = args.run_root / "gui_vs_cli"
    oc_dir = args.run_root / "opencomputer"

    if args.suite in ("gui_vs_cli", "both"):
        gvc_tasks = [json.loads(line) for line in GVC_HF_JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(gvc_tasks) != 440:
            raise RuntimeError(f"Expected 440 GUI-vs-CLI tasks, found {len(gvc_tasks)}")
        if task_filter is not None:
            gvc_tasks = [t for t in gvc_tasks if t["id"] in task_filter]

        print(f"[START] GUI-vs-CLI | count={len(gvc_tasks)}/440 | workers={args.workers}", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    run_one_desktop_task,
                    bmark="gui_vs_cli",
                    task=t,
                    creds=creds,
                    out_dir=gvc_dir,
                    docker_image=args.image,
                    image_id=image_id,
                    timeout_s=args.timeout,
                    task_env_dirs=task_env_dirs,
                    file_fallbacks=file_fallbacks,
                    cross_reuse_dir=oc_dir,
                ): t["id"]
                for t in gvc_tasks
            }
            for idx, fut in enumerate(as_completed(futs), 1):
                tid = futs[fut]
                rec = fut.result()
                if idx % 10 == 0 or idx == len(gvc_tasks) or task_filter is not None:
                    s = write_desktop_suite_summary("gui_vs_cli", 440, gvc_dir)
                    prog = f"FullPass={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%) AvgRew={s['mean_score_pct']}%"
                else:
                    prog = f"done={idx}/{len(gvc_tasks)}"
                print(
                    f"[GVC {idx:03d}/{len(gvc_tasks):03d}] {tid:<38} | pass={str(rec.get('passed')):<5} "
                    f"rew={rec.get('final_score',0):.2f} ({rec.get('checks_passed',0)}/{rec.get('checks_total',0)}) "
                    f"t={rec.get('wall_time_s',0):.1f}s | {prog}",
                    flush=True,
                )
        final_gvc = write_desktop_suite_summary("gui_vs_cli", 440, gvc_dir)
        print("[DONE] GUI-vs-CLI ->", json.dumps({k: v for k, v in final_gvc.items() if not isinstance(v, dict)}), flush=True)
        refresh_external_report()

    if args.suite in ("opencomputer", "both"):
        oc_tasks = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((OC_REPO / "task_generator/tasks").glob("*/task.json"))]
        if len(oc_tasks) != 900:
            raise RuntimeError(f"Expected 900 OpenComputer public tasks, found {len(oc_tasks)}")
        if task_filter is not None:
            oc_tasks = [t for t in oc_tasks if t["id"] in task_filter]
        if args.reverse:
            oc_tasks = list(reversed(oc_tasks))

        print(f"[START] OpenComputer | count={len(oc_tasks)}/900 | workers={args.workers}", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    run_one_desktop_task,
                    bmark="opencomputer",
                    task=t,
                    creds=creds,
                    out_dir=oc_dir,
                    docker_image=args.image,
                    image_id=image_id,
                    timeout_s=args.timeout,
                    task_env_dirs=task_env_dirs,
                    file_fallbacks=file_fallbacks,
                    cross_reuse_dir=gvc_dir,
                ): t["id"]
                for t in oc_tasks
            }
            for idx, fut in enumerate(as_completed(futs), 1):
                tid = futs[fut]
                rec = fut.result()
                if idx % 15 == 0 or idx == len(oc_tasks) or task_filter is not None:
                    s = write_desktop_suite_summary("opencomputer", 900, oc_dir)
                    prog = f"SR={s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%) AvgRew={s['mean_score_pct']}%"
                else:
                    prog = f"done={idx}/{len(oc_tasks)}"
                print(
                    f"[OC  {idx:03d}/{len(oc_tasks):03d}] {tid:<38} | pass={str(rec.get('passed')):<5} "
                    f"rew={rec.get('final_score',0):.2f} t={rec.get('wall_time_s',0):.1f}s | {prog}",
                    flush=True,
                )
        final_oc = write_desktop_suite_summary("opencomputer", 900, oc_dir)
        print("[DONE] OpenComputer ->", json.dumps({k: v for k, v in final_oc.items() if not isinstance(v, dict)}), flush=True)
        refresh_external_report()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
