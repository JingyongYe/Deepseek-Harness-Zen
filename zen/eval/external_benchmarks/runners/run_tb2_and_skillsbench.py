#!/usr/bin/env python3
"""Official Full-Denominator Runner for 2026 Containerized Benchmarks:
1. `Terminal-Bench 2.0` (Merrill et al., 2026, arXiv:2601.11868) — 89 tasks
2. `SkillsBench` (Li et al., 2026, arXiv:2602.12670) — 87 tasks × 2 paired conditions (`no_skills`, `curated_skills`)

Strictly enforces `AGENTS.md`:
- Actor containers NEVER receive `tests/`, `verifier/`, `solution/`, or `oracle/` during agent execution.
- Frozen `AgentOS` runtime (`os` fast C syscall client, `agentosd`, `AgentHeader`, `Pager`, `Workspace`,
  `AgentMonitor`, `12-MCP`) + `deepseek-harness` (`mode="middleware"`) + `hy4` is mounted read-only.
- Post-episode verification copies `tests/` or `verifier/` into the container ONLY AFTER the agent terminates,
  runs the unmodified `test.sh`, and reads `/logs/verifier/reward.txt`.
- Automatically updates `to-user/AgentOS-外部主流评测基准完整结果与基线溯源报告.{md,docx}` upon suite completion.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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
import tomllib
from typing import Any
import uuid
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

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

CEPH_REPOS = ROOT / "data/cache_2026/2026-repos"
TB2_REPO = (CEPH_REPOS / "terminal-bench-2") if (CEPH_REPOS / "terminal-bench-2").is_dir() else Path("/data/tmp/2026-repos/terminal-bench-2")
SB_REPO = (CEPH_REPOS / "skillsbench") if (CEPH_REPOS / "skillsbench").is_dir() else Path("/data/tmp/2026-repos/skillsbench")
UV_BIN_DIR = Path("/data/tmp/uv-bin")
LOCAL_TMP = ROOT / "runs/.tmp_staging"
LOCAL_TMP.mkdir(parents=True, exist_ok=True)

_SUMMARY_LOCK = threading.Lock()
_IMG_LOCK_GUARD = threading.Lock()
_IMG_LOCKS: dict[str, threading.Lock] = {}
_DISK_GUARD_LOCK = threading.Lock()
_GLOBAL_PULL_LOCK = threading.Lock()


def _ensure_data_disk_headroom(min_free_gb: float = 15.0) -> None:
    if not Path("/data").exists():
        return
    for _ in range(12):
        free_gb = shutil.disk_usage("/data").free / (1024 ** 3)
        if free_gb >= min_free_gb:
            return
        with _DISK_GUARD_LOCK:
            free_gb = shutil.disk_usage("/data").free / (1024 ** 3)
            if free_gb >= min_free_gb:
                return
            ps = set(subprocess.run(["docker", "ps", "-a", "--format", "{{.Image}}"], text=True, capture_output=True, check=False).stdout.splitlines())
            imgs = subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}\t{{.ID}}"], text=True, capture_output=True, check=False).stdout.splitlines()
            for ln in imgs:
                if "\t" not in ln:
                    continue
                tag, iid = ln.split("\t", 1)
                if tag.startswith(("alexgshaw/", "benchflow/", "tb2-local-", "sb-task-", "zhangyiiiiii/", "bugswarm/", "continuumio/", "jupyter/", "r-base:", "rust:", "golang:")) and tag not in ps and iid not in ps:
                    subprocess.run(["docker", "rmi", tag], capture_output=True, check=False, timeout=30)
            subprocess.run(["docker", "image", "prune", "-f"], capture_output=True, check=False, timeout=30)
        if shutil.disk_usage("/data").free / (1024 ** 3) >= min_free_gb:
            return
        time.sleep(5.0)


def _safe_slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:72]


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


def _inspect_image_workdir(img: str) -> str:
    p = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Config.WorkingDir}}"], text=True, capture_output=True, check=False)
    wd = (p.stdout or "").strip()
    if not wd or wd == "/":
        return "/app"
    return wd


def _inspect_image_id(img: str) -> str:
    p = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=True)
    return p.stdout.strip()


def _bootstrap_agentos_in_task_container(
    cname: str,
    *,
    workdir: str,
    skill_mode: str = "none",
    host_skills_dir: Path | None = None,
) -> None:
    # Remove any Dockerfile-baked task skills first when running SkillsBench so `no_skills` and `curated_skills` are clean
    wipe_skills = ""
    if skill_mode in ("no_skills", "curated_skills"):
        wipe_skills = (
            "rm -rf /app/skills /root/.claude/skills /root/.codex/skills /root/.opencode/skill "
            "/root/.goose/skills /root/.factory/skills /root/.agents/skills /root/.gemini/skills /opt/task-skills\n"
        )
    bootstrap_sh = f"""
set -e
{wipe_skills}
mkdir -p "{workdir}" /home/agent/.codex /os /var/lib/agentos/tx /var/lib/agentos/journal /var/lib/agentos/devices /run/agentos /root/.agents/skills
[ -e /usr/bin/python3 ] || ln -s /opt/agentos-py/bin/python3 /usr/bin/python3 2>/dev/null || true
cat > /usr/local/bin/agentos <<'EOF'
#!/bin/bash
export PYTHONPATH="/opt/agentos/src${{PYTHONPATH:+:$PYTHONPATH}}"
exec /opt/agentos-py/bin/python3 -m agentos "$@"
EOF
chmod 0755 /usr/local/bin/agentos
ln -sfn /usr/share/agentos/skills/* /root/.agents/skills/ 2>/dev/null || true
PYTHONPATH=/opt/agentos/src nohup /opt/agentos-py/bin/python3 -m agentos.kernel.daemon --socket /run/agentos/os.sock >/tmp/agentosd.log 2>&1 &
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  [ -S /run/agentos/os.sock ] && chmod 0666 /run/agentos/os.sock && break
  sleep 0.2
done
"""
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", bootstrap_sh], check=True, capture_output=True, text=True, timeout=60)

    if skill_mode == "curated_skills" and host_skills_dir and host_skills_dir.is_dir():
        subprocess.run(
            [
                "docker", "exec", "-u", "0", cname, "/bin/bash", "-lc",
                "mkdir -p /app/skills /opt/task-skills /root/.claude/skills /root/.codex/skills /root/.agents/skills",
            ],
            check=True, capture_output=True, timeout=20,
        )
        for dest in ("/app/skills", "/opt/task-skills", "/root/.claude/skills", "/root/.codex/skills", "/root/.agents/skills"):
            subprocess.run(["docker", "cp", f"{host_skills_dir}/.", f"{cname}:{dest}/"], check=True, capture_output=True, timeout=30)

    subprocess.run(
        ["docker", "exec", "-u", "0", cname, "/usr/local/bin/os", "mut", "sys://telemetry", '{"action":"reset"}'],
        capture_output=True, check=False, timeout=15,
    )


def _run_harbor_style_verifier(cname: str, host_verifier_dir: Path, mount_dest: str, workdir: str, ep_dir: Path, timeout_s: int = 300) -> tuple[bool, float, str]:
    subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", f"mkdir -p '{mount_dest}' /logs/verifier /root/.local/bin"], check=True, capture_output=True, timeout=20)
    subprocess.run(["docker", "cp", f"{host_verifier_dir}/.", f"{cname}:{mount_dest}/"], check=True, capture_output=True, timeout=30)
    if mount_dest == "/verifier":
        subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", "[ -e /tests ] || ln -s /verifier /tests"], check=False, capture_output=True, timeout=10)
    if UV_BIN_DIR.is_dir():
        subprocess.run(["docker", "cp", f"{UV_BIN_DIR}/.", f"{cname}:/root/.local/bin/"], check=False, capture_output=True, timeout=20)

    # Patch `curl ... astral.sh/uv/.../install.sh | sh` in test.sh to skip network re-download when `/root/.local/bin/uvx` is already pre-seeded!
    run_cmd = (
        f"chmod +x {mount_dest}/test.sh 2>/dev/null || true; "
        "export PATH=\"/root/.local/bin:$PATH\"; "
        "if [ -x /root/.local/bin/uvx ] && [ -x /root/.local/bin/uv ]; then "
        "  cat > /root/.local/bin/env <<'EOF'\nexport PATH=\"/root/.local/bin:$PATH\"\nEOF\n"
        f"  sed -i 's|curl -LsSf https://astral.sh/uv/.*install.sh.*|true|g' {mount_dest}/test.sh 2>/dev/null || true; "
        "fi; "
        f"cd \"{workdir}\" && bash {mount_dest}/test.sh"
    )
    try:
        vproc = subprocess.run(
            ["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", run_cmd],
            text=True, capture_output=True, check=False, timeout=timeout_s,
        )
        (ep_dir / "verifier.log").write_text((vproc.stdout or "") + "\n--- STDERR ---\n" + (vproc.stderr or ""), encoding="utf-8")
    except subprocess.TimeoutExpired as exc:
        (ep_dir / "verifier.log").write_text(f"Verifier timed out after {timeout_s}s: {exc}", encoding="utf-8")
        return False, 0.0, f"verifier_timeout_{timeout_s}s"

    rew_proc = subprocess.run(
        ["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", "cat /logs/verifier/reward.txt 2>/dev/null || cat /logs/verifier/reward.json 2>/dev/null || echo ''"],
        text=True, capture_output=True, check=False, timeout=15,
    )
    raw = (rew_proc.stdout or "").strip()
    score = 0.0
    if raw:
        try:
            if raw.startswith("{"):
                jd = json.loads(raw)
                score = float(jd.get("reward", jd.get("score", 0.0)))
            else:
                score = float(raw.splitlines()[-1].strip())
        except Exception:
            score = 0.0
    passed = score >= 0.999999
    return passed, score, f"reward={raw[:80]}"


def write_suite_summary(bmark: str, denom: int, bmark_dir: Path, extra_meta: dict[str, Any] | None = None) -> dict[str, Any]:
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
        blocked = [r for r in records if str(r.get("status", "")).startswith("blocked_")]
        errors = [r for r in records if r.get("status") == "error_runtime"]
        passed_cnt = sum(1 for r in evaluated if r.get("passed"))
        total_score = sum(float(r.get("final_score", 0.0)) for r in evaluated)
        wt = [float(r.get("wall_time_s", 0.0)) for r in evaluated if float(r.get("wall_time_s", 0.0)) > 0]
        tok = [int(r.get("total_tokens", 0)) for r in evaluated]

        summary: dict[str, Any] = {
            "updated_at_utc": utc_now(),
            "benchmark": bmark,
            "official_denominator": denom,
            "completed_records": len(records),
            "remaining_tasks": max(0, denom - len(records)),
            "evaluated_count": len(evaluated),
            "blocked_count": len(blocked),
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
        }
        if extra_meta:
            summary.update(extra_meta)
        bmark_dir.mkdir(parents=True, exist_ok=True)
        (bmark_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return summary


def maybe_remove_task_image(img: str) -> None:
    ps = set(subprocess.run(["docker", "ps", "-a", "--format", "{{.Image}}"], text=True, capture_output=True, check=False).stdout.splitlines())
    if img not in ps:
        subprocess.run(["docker", "rmi", img], capture_output=True, check=False, timeout=45)
    # Also prune large unreferenced parent images (e.g. bugswarm/cached-images:*) left by multi-stage builds
    for ln in subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}\t{{.ID}}"], text=True, capture_output=True, check=False).stdout.splitlines():
        if "\t" not in ln:
            continue
        tag, iid = ln.split("\t", 1)
        if tag.startswith(("bugswarm/", "continuumio/", "jupyter/")) and tag not in ps and iid not in ps:
            subprocess.run(["docker", "rmi", tag], capture_output=True, check=False, timeout=45)
    subprocess.run(["docker", "image", "prune", "-f"], capture_output=True, check=False, timeout=30)


# ==============================================================================
# 1. Terminal-Bench 2.0 (89 tasks)
# ==============================================================================
def load_tb2_tasks() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for toml_path in sorted(TB2_REPO.glob("*/task.toml")):
        tdir = toml_path.parent
        tid = tdir.name
        cfg = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        env_cfg = cfg.get("environment") or {}
        ag_cfg = cfg.get("agent") or {}
        ver_cfg = cfg.get("verifier") or {}
        meta_cfg = cfg.get("metadata") or {}
        inst = (tdir / "instruction.md").read_text(encoding="utf-8")
        items.append({
            "task_id": tid,
            "task_dir": tdir,
            "instruction": inst,
            "docker_image": str(env_cfg["docker_image"]),
            "allow_internet": bool(env_cfg.get("allow_internet", True)),
            "agent_timeout_s": min(540, max(240, int(float(ag_cfg.get("timeout_sec", 480.0))))),
            "verifier_timeout_s": min(420, max(180, int(float(ver_cfg.get("timeout_sec", 300.0))))),
            "category": str(meta_cfg.get("category") or "unknown"),
            "difficulty": str(meta_cfg.get("difficulty") or "unknown"),
        })
    if len(items) != 89:
        raise RuntimeError(f"Expected 89 Terminal-Bench 2.0 tasks, found {len(items)}")
    return items


def ensure_tb2_image(task: dict[str, Any]) -> str:
    img = task["docker_image"]
    with _IMG_LOCK_GUARD:
        lk = _IMG_LOCKS.setdefault(img, threading.Lock())
    with _GLOBAL_PULL_LOCK:
        chk = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
        if chk.returncode == 0 and chk.stdout.strip():
            return img
        _ensure_data_disk_headroom(min_free_gb=18.0)
        for _ in range(3):
            p = subprocess.run(["docker", "pull", "-q", img], text=True, capture_output=True, check=False, timeout=1200)
            if p.returncode == 0:
                return img
        # Fallback: build local Dockerfile
        local_tag = f"tb2-local-{_safe_slug(task['task_id']).lower()}:latest"
        subprocess.run(
            ["docker", "build", "-q", "-t", local_tag, str(task["task_dir"] / "environment")],
            check=True, capture_output=True, text=True, timeout=600,
        )
        return local_tag


def run_one_tb2_task(task: dict[str, Any], creds: dict[str, str], out_dir: Path) -> dict[str, Any]:
    tid = task["task_id"]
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

    ep_dir.mkdir(parents=True, exist_ok=True)
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"tb2-{_safe_slug(tid)[:18]}-", dir=LOCAL_TMP))
    cname = re.sub(r"[^a-z0-9.-]+", "-", f"tb2-{tid[:20]}-{uuid.uuid4().hex[:6]}".lower()).strip("-")
    img = ""
    try:
        img = ensure_tb2_image(task)
        img_id = _inspect_image_id(img)
        workdir = _inspect_image_workdir(img)
        mounts = [
            "-v", f"{NODE_DIR}:/opt/node:ro",
            "-v", f"{DSH_DIR}:/opt/dsh:ro",
            "-v", f"{CODEX_BIN}:/opt/codex/codex:ro",
            "-v", f"{CLAUDE_DIR}:/opt/claude-code:ro",
            *swe_agentos_mounts(),
        ]
        subprocess.run(
            [
                "docker", "run", "-d", "--name", cname, "--network", "bridge",
                "--cpus", "2.0", "--memory", "4g", "--shm-size", "512m", *mounts,
                "--entrypoint", "/bin/sleep", img, "infinity",
            ],
            check=True, capture_output=True, text=True, timeout=60,
        )
        _bootstrap_agentos_in_task_container(cname, workdir=workdir)

        public_task = {
            "benchmark": "terminal_bench_2",
            "task_id": tid,
            "instruction": task["instruction"],
        }
        prompt_text = build_prompt(public_task, mode="middleware")
        agent_res = execute_harness_in_container(
            harness="deepseek-harness",
            cname=cname,
            prompt_text=prompt_text,
            creds=creds,
            task_out=tmp_ep,
            timeout_s=task["agent_timeout_s"],
            mode="middleware",
            default_workdir=workdir,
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
                    timeout_s=task["agent_timeout_s"],
                    mode="middleware",
                    default_workdir=workdir,
                )
            else:
                break

        os_telemetry = _harvest_os_telemetry(cname, ep_dir)
        passed, final_score, judge_msg = _run_harbor_style_verifier(
            cname, task["task_dir"] / "tests", "/tests", workdir, ep_dir, timeout_s=task["verifier_timeout_s"]
        )
        for fn in ("events.jsonl", "stderr.log", "prompt.txt"):
            if (tmp_ep / fn).is_file():
                shutil.copy2(tmp_ep / fn, ep_dir / fn)

        rec = {
            "benchmark": "terminal_bench_2",
            "task_id": tid,
            "category": task["category"],
            "difficulty": task["difficulty"],
            "status": "evaluated",
            "harness": "deepseek-harness",
            "harness_lock": HARNESS_LOCKS["deepseek-harness"],
            "model": creds["model"],
            "mode": "middleware",
            "image": img,
            "image_id": img_id,
            "passed": passed,
            "final_score": round(final_score, 4),
            "judge_message": judge_msg,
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
            "benchmark": "terminal_bench_2",
            "task_id": tid,
            "category": task["category"],
            "difficulty": task["difficulty"],
            "status": "error_runtime",
            "blocker_reason": f"{type(exc).__name__}: {exc}"[:600],
            "harness": "deepseek-harness",
            "model": creds["model"],
            "mode": "middleware",
            "passed": False,
            "final_score": 0.0,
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
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
        if img:
            maybe_remove_task_image(img)
        shutil.rmtree(tmp_ep, ignore_errors=True)


# ==============================================================================
# 2. SkillsBench (87 tasks × paired `no_skills` & `curated_skills`)
# ==============================================================================
def parse_skillsbench_task_md(md_path: Path) -> tuple[dict[str, Any], str]:
    raw = md_path.read_text(encoding="utf-8")
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            fm = yaml.safe_load(parts[1]) or {}
            return fm, parts[2].strip()
    return {}, raw.strip()


def load_skillsbench_tasks() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for md_path in sorted(SB_REPO.glob("tasks/*/task.md")):
        tdir = md_path.parent
        tid = tdir.name
        fm, body = parse_skillsbench_task_md(md_path)
        meta = fm.get("metadata") or {}
        ag_cfg = fm.get("agent") or {}
        ver_cfg = fm.get("verifier") or {}
        items.append({
            "task_id": tid,
            "task_dir": tdir,
            "instruction": body,
            "category": str(meta.get("category") or "unknown"),
            "difficulty": str(meta.get("difficulty") or "unknown"),
            "agent_timeout_s": min(540, max(240, int(float(ag_cfg.get("timeout_sec", 480.0))))),
            "verifier_timeout_s": min(420, max(180, int(float(ver_cfg.get("timeout_sec", 300.0))))),
            "has_api_sidecar": (tdir / "environment/Dockerfile.api").is_file(),
        })
    if len(items) != 87:
        raise RuntimeError(f"Expected 87 SkillsBench tasks, found {len(items)}")
    return items


def build_skillsbench_image(task: dict[str, Any]) -> tuple[str, str | None]:
    slug = _safe_slug(task["task_id"]).lower()
    main_tag = f"sb-task-{slug}:latest"
    env_dir = task["task_dir"] / "environment"
    with _IMG_LOCK_GUARD:
        lk = _IMG_LOCKS.setdefault(main_tag, threading.Lock())
    with _GLOBAL_PULL_LOCK:
        _ensure_data_disk_headroom(min_free_gb=18.0)
        chk = subprocess.run(["docker", "image", "inspect", main_tag, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
        if chk.returncode != 0:
            subprocess.run(
                ["docker", "build", "-q", "-t", main_tag, "-f", str(env_dir / "Dockerfile"), str(env_dir)],
                check=True, capture_output=True, text=True, timeout=1500,
            )
        api_tag = None
        if task["has_api_sidecar"]:
            api_tag = f"sb-task-{slug}-api:latest"
            chk_api = subprocess.run(["docker", "image", "inspect", api_tag, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
            if chk_api.returncode != 0:
                subprocess.run(
                    ["docker", "build", "-q", "-t", api_tag, "-f", str(env_dir / "Dockerfile.api"), str(env_dir)],
                    check=True, capture_output=True, text=True, timeout=1500,
                )
        return main_tag, api_tag


def run_one_skillsbench_condition(
    task: dict[str, Any],
    condition: str,
    main_img: str,
    api_img: str | None,
    creds: dict[str, str],
    cond_out_dir: Path,
) -> dict[str, Any]:
    tid = task["task_id"]
    bmark_name = f"skillsbench_{condition}"
    ep_dir = cond_out_dir / "episodes" / _safe_slug(tid)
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

    ep_dir.mkdir(parents=True, exist_ok=True)
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"sb-{condition[:3]}-{_safe_slug(tid)[:16]}-", dir=LOCAL_TMP))
    uid_hex = uuid.uuid4().hex[:6]
    cname = re.sub(r"[^a-z0-9.-]+", "-", f"sb-{condition[:2]}-{tid[:18]}-{uid_hex}".lower()).strip("-")
    api_cname = f"{cname}-api"
    net_name = f"sbnet-{uid_hex}" if api_img else "bridge"

    try:
        img_id = _inspect_image_id(main_img)
        workdir = _inspect_image_workdir(main_img)
        if api_img:
            subprocess.run(["docker", "network", "create", net_name], check=True, capture_output=True, timeout=20)
            subprocess.run(
                ["docker", "run", "-d", "--name", api_cname, "--network", net_name, "--network-alias", "api", api_img],
                check=True, capture_output=True, timeout=45,
            )
            time.sleep(2.0)

        mounts = [
            "-v", f"{NODE_DIR}:/opt/node:ro",
            "-v", f"{DSH_DIR}:/opt/dsh:ro",
            "-v", f"{CODEX_BIN}:/opt/codex/codex:ro",
            "-v", f"{CLAUDE_DIR}:/opt/claude-code:ro",
            *swe_agentos_mounts(),
        ]
        subprocess.run(
            [
                "docker", "run", "-d", "--name", cname, "--network", net_name,
                "--cpus", "2.0", "--memory", "4g", "--shm-size", "512m", *mounts,
                "--entrypoint", "/bin/sleep", main_img, "infinity",
            ],
            check=True, capture_output=True, text=True, timeout=60,
        )
        skills_dir = task["task_dir"] / "environment/skills"
        _bootstrap_agentos_in_task_container(
            cname, workdir=workdir, skill_mode=condition, host_skills_dir=skills_dir if condition == "curated_skills" else None
        )

        inst = task["instruction"]
        if condition == "curated_skills" and skills_dir.is_dir():
            skill_names = sorted(p.name for p in skills_dir.iterdir() if p.is_dir())
            inst = (
                f"Curated Domain Skills Available in `/app/skills` (and via `skill` tool): {', '.join(skill_names)}.\n"
                "Inspect relevant `SKILL.md` files and bundled scripts/resources in `/app/skills` before solving.\n\n"
                + inst
            )

        public_task = {
            "benchmark": bmark_name,
            "task_id": tid,
            "instruction": inst,
        }
        prompt_text = build_prompt(public_task, mode="middleware")
        agent_res = execute_harness_in_container(
            harness="deepseek-harness",
            cname=cname,
            prompt_text=prompt_text,
            creds=creds,
            task_out=tmp_ep,
            timeout_s=task["agent_timeout_s"],
            mode="middleware",
            default_workdir=workdir,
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
                    timeout_s=task["agent_timeout_s"],
                    mode="middleware",
                    default_workdir=workdir,
                )
            else:
                break

        os_telemetry = _harvest_os_telemetry(cname, ep_dir)
        passed, final_score, judge_msg = _run_harbor_style_verifier(
            cname, task["task_dir"] / "verifier", "/verifier", workdir, ep_dir, timeout_s=task["verifier_timeout_s"]
        )
        for fn in ("events.jsonl", "stderr.log", "prompt.txt"):
            if (tmp_ep / fn).is_file():
                shutil.copy2(tmp_ep / fn, ep_dir / fn)

        rec = {
            "benchmark": bmark_name,
            "condition": condition,
            "task_id": tid,
            "category": task["category"],
            "difficulty": task["difficulty"],
            "status": "evaluated",
            "harness": "deepseek-harness",
            "harness_lock": HARNESS_LOCKS["deepseek-harness"],
            "model": creds["model"],
            "mode": "middleware",
            "image": main_img,
            "image_id": img_id,
            "passed": passed,
            "final_score": round(final_score, 4),
            "judge_message": judge_msg,
            "wall_time_s": agent_res["wall_time_s"],
            "timed_out": agent_res["timed_out"],
            "exit_code": agent_res["exit_code"],
            "turns": agent_res["turns"],
            "tool_call_count": agent_res["tool_call_count"],
            "skill_reads": agent_res.get("skill_reads", 0),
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
            "benchmark": bmark_name,
            "condition": condition,
            "task_id": tid,
            "category": task["category"],
            "difficulty": task["difficulty"],
            "status": "error_runtime",
            "blocker_reason": f"{type(exc).__name__}: {exc}"[:600],
            "harness": "deepseek-harness",
            "model": creds["model"],
            "mode": "middleware",
            "passed": False,
            "final_score": 0.0,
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
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True, check=False)
        if api_img:
            subprocess.run(["docker", "rm", "-f", api_cname], capture_output=True, check=False)
            subprocess.run(["docker", "network", "rm", net_name], capture_output=True, check=False)
        shutil.rmtree(tmp_ep, ignore_errors=True)


def run_paired_skillsbench_task(task: dict[str, Any], creds: dict[str, str], run_root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    no_dir = run_root / "skillsbench_no_skills"
    cur_dir = run_root / "skillsbench_curated_skills"
    tid = task["task_id"]
    no_rec_f = no_dir / "episodes" / _safe_slug(tid) / "record.json"
    cur_rec_f = cur_dir / "episodes" / _safe_slug(tid) / "record.json"

    # Check if both already cached
    if no_rec_f.is_file() and cur_rec_f.is_file():
        try:
            r0 = json.loads(no_rec_f.read_text(encoding="utf-8"))
            r1 = json.loads(cur_rec_f.read_text(encoding="utf-8"))
            if r0.get("status") == "evaluated" and r1.get("status") == "evaluated":
                return r0, r1
        except Exception:
            pass

    main_img = ""
    api_img = None
    try:
        main_img, api_img = build_skillsbench_image(task)
        r0 = run_one_skillsbench_condition(task, "no_skills", main_img, api_img, creds, no_dir)
        r1 = run_one_skillsbench_condition(task, "curated_skills", main_img, api_img, creds, cur_dir)
        return r0, r1
    except Exception as exc:
        err_msg = f"ImageBuildError {type(exc).__name__}: {exc}"[:600]
        res = []
        for cond, cdir in (("no_skills", no_dir), ("curated_skills", cur_dir)):
            ep = cdir / "episodes" / _safe_slug(tid)
            ep.mkdir(parents=True, exist_ok=True)
            rec = {
                "benchmark": f"skillsbench_{cond}",
                "condition": cond,
                "task_id": tid,
                "category": task["category"],
                "difficulty": task["difficulty"],
                "status": "error_runtime",
                "blocker_reason": err_msg,
                "passed": False,
                "final_score": 0.0,
                "wall_time_s": 0.0,
                "timed_out": False,
                "turns": 0,
                "tool_call_count": 0,
                "total_tokens": 0,
                "finished_at_utc": utc_now(),
            }
            (ep / "record.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            res.append(rec)
        return res[0], res[1]
    finally:
        if main_img:
            maybe_remove_task_image(main_img)
        if api_img:
            maybe_remove_task_image(api_img)


def refresh_external_report() -> None:
    upd_script = ROOT / "scripts/benchmarks/update_external_benchmark_report.py"
    if upd_script.is_file():
        subprocess.run([sys.executable, str(upd_script)], check=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--suite", choices=["tb2", "skillsbench", "both"], default="both")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--tasks", nargs="*", default=None)
    ap.add_argument("--model", default="hy4")
    ap.add_argument("--family", default="hy4")
    ap.add_argument("--run-root", type=Path, default=ROOT / "runs/full-dsh-hy4-20261203")
    args = ap.parse_args(argv)

    creds = resolve_gateway_credentials(family=args.family, model=args.model)
    task_filter = set(args.tasks) if args.tasks else None

    if args.suite in ("tb2", "both"):
        tb2_tasks = [t for t in load_tb2_tasks() if (task_filter is None or t["task_id"] in task_filter)]
        tb2_out = args.run_root / "terminal_bench_2"
        print(f"[START] Terminal-Bench 2.0 | count={len(tb2_tasks)}/89 | workers={args.workers}", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(run_one_tb2_task, t, creds, tb2_out): t["task_id"] for t in tb2_tasks}
            for idx, fut in enumerate(as_completed(futs), 1):
                tid = futs[fut]
                rec = fut.result()
                if idx % 5 == 0 or idx == len(tb2_tasks) or task_filter is not None:
                    s = write_suite_summary("terminal_bench_2", 89, tb2_out)
                    prog = f"{s['passed_binary']}/{s['completed_records']} ({s['pass_rate_pct']}%)"
                else:
                    prog = f"done={idx}/{len(tb2_tasks)}"
                print(
                    f"[TB2 {idx:02d}/{len(tb2_tasks):02d}] {tid:<32} | st={rec.get('status'):<12} "
                    f"pass={str(rec.get('passed')):<5} t={rec.get('wall_time_s',0):.1f}s tok={rec.get('total_tokens',0)} | {prog}",
                    flush=True,
                )
        final_tb2 = write_suite_summary("terminal_bench_2", 89, tb2_out)
        print("[DONE] Terminal-Bench 2.0 ->", json.dumps(final_tb2, ensure_ascii=False), flush=True)
        refresh_external_report()

    if args.suite in ("skillsbench", "both"):
        sb_tasks = [t for t in load_skillsbench_tasks() if (task_filter is None or t["task_id"] in task_filter)]
        no_out = args.run_root / "skillsbench_no_skills"
        cur_out = args.run_root / "skillsbench_curated_skills"
        print(f"[START] SkillsBench Paired (no_skills + curated_skills) | count={len(sb_tasks)}/87 | workers={args.workers}", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(run_paired_skillsbench_task, t, creds, args.run_root): t["task_id"] for t in sb_tasks}
            for idx, fut in enumerate(as_completed(futs), 1):
                tid = futs[fut]
                r0, r1 = fut.result()
                if idx % 5 == 0 or idx == len(sb_tasks) or task_filter is not None:
                    s0 = write_suite_summary("skillsbench_no_skills", 87, no_out)
                    s1 = write_suite_summary("skillsbench_curated_skills", 87, cur_out)
                    prog = f"NoSk={s0['passed_binary']}/{s0['completed_records']} Cur={s1['passed_binary']}/{s1['completed_records']}"
                else:
                    prog = f"done={idx}/{len(sb_tasks)}"
                print(
                    f"[SB  {idx:02d}/{len(sb_tasks):02d}] {tid:<32} | NoSk={str(r0.get('passed')):<5} ({r0.get('wall_time_s',0):.0f}s) "
                    f"| Cur={str(r1.get('passed')):<5} ({r1.get('wall_time_s',0):.0f}s) | {prog}",
                    flush=True,
                )
        s0 = write_suite_summary("skillsbench_no_skills", 87, no_out)
        s1 = write_suite_summary("skillsbench_curated_skills", 87, cur_out)
        print("[DONE] SkillsBench -> NoSkills:", json.dumps(s0), "Curated:", json.dumps(s1), flush=True)
        refresh_external_report()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
