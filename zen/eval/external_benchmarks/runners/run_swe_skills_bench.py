#!/usr/bin/env python3
"""Official Paired Runner for `SWE-Skills-Bench` (Han et al., 2026, arXiv:2603.15401).

Evaluates all 98 official skills (`batch1` requirement across all 98 pinned repositories)
under matched `none` (no skill) and `one` (curated `SKILL.md` injected) conditions with
`AgentOS + deepseek-harness + hy4`, grouped by language `base_image` so at most one
`zhangyiiiiii/swe-skills-bench-*` image is held on disk at a time.

Strictly preserves:
- Official repository clone at pinned commit + `setup_commands` + `DegradationHandler` (`pre_process`)
- Strict hidden test isolation (`/tmp/benchmark_tests` copied ONLY AFTER agent finishes)
- Unmodified `ModularEvaluator.evaluate_all()` (`overall_score` pass ratio in `[0, 1]`)
- Automatic incremental update of `to-user/AgentOS-外部主流评测基准完整结果与基线溯源报告.{md,docx}`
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
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
import uuid
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

CEPH_REPOS = ROOT / "data/cache_2026/2026-repos"
SWESK_REPO = (CEPH_REPOS / "SWE-Skills-Bench") if (CEPH_REPOS / "SWE-Skills-Bench").is_dir() else Path("/data/tmp/2026-repos/SWE-Skills-Bench")
if str(SWESK_REPO) not in sys.path:
    sys.path.insert(0, str(SWESK_REPO))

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

# Import official SWE-Skills-Bench lifecycle & evaluator components
from src.orchestrator.docker_manager import DockerManager, ExecutionResult
from src.orchestrator.lifecycle import BenchmarkLifecycle
from src.orchestrator.logger import get_logger
from src.evaluator import ModularEvaluator
import eval as swesk_eval_mod

CEPH_SWESK_REPOS = ROOT / "data/cache_2026/swesk_repos"
CEPH_SWESK_REPOS.mkdir(parents=True, exist_ok=True)


def _hard_timeout_execute_command(
    self: DockerManager,
    command: str,
    timeout: int | None = None,
    workdir: str | None = None,
    user: str | None = None,
) -> ExecutionResult:
    if not self.container:
        return ExecutionResult(exit_code=-1, stdout="", stderr="No container available", duration=0, timed_out=False)
    cname = self.container.name
    eff_timeout = min(int(timeout or 240), 240)
    argv = ["docker", "exec"]
    if user:
        argv.extend(["-u", user])
    if workdir:
        argv.extend(["-w", workdir])
    argv.extend([cname, "/bin/bash", "-lc", command])
    t0 = time.monotonic()
    try:
        p = subprocess.run(argv, text=True, capture_output=True, check=False, timeout=eff_timeout)
        return ExecutionResult(
            exit_code=p.returncode,
            stdout=p.stdout or "",
            stderr=p.stderr or "",
            duration=round(time.monotonic() - t0, 3),
            timed_out=False,
        )
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "pkill -9 -f 'git-remote-https|git fetch|pytest' 2>/dev/null || true"], capture_output=True, check=False, timeout=10)
        so = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        se = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return ExecutionResult(
            exit_code=124,
            stdout=so,
            stderr=(se + f"\nCommand timed out after {eff_timeout}s").strip(),
            duration=round(time.monotonic() - t0, 3),
            timed_out=True,
        )


DockerManager.execute_command = _hard_timeout_execute_command  # type: ignore[assignment]

LOCAL_TMP = ROOT / "runs/.tmp_staging"
LOCAL_TMP.mkdir(parents=True, exist_ok=True)
_SUMMARY_LOCK = threading.Lock()
_PULL_LOCK = threading.Lock()


def _ensure_data_disk_headroom(min_free_gb: float = 15.0) -> None:
    if not Path("/data").exists():
        return
    for _ in range(12):
        if shutil.disk_usage("/data").free / (1024 ** 3) >= min_free_gb:
            return
        ps = set(subprocess.run(["docker", "ps", "-a", "--format", "{{.Image}}"], text=True, capture_output=True, check=False).stdout.splitlines())
        imgs = subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}\t{{.ID}}"], text=True, capture_output=True, check=False).stdout.splitlines()
        for ln in imgs:
            if "\t" not in ln:
                continue
            tag, iid = ln.split("\t", 1)
            if tag.startswith(("zhangyiiiiii/", "alexgshaw/", "benchflow/", "tb2-local-", "sb-task-")) and tag not in ps and iid not in ps:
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


_LOCAL_EXT_DOCKERFILES: dict[str, str] = {
    "zhangyiiiiii/swe-skills-bench-node22-ext": """FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends git curl wget ca-certificates gnupg build-essential python3 python3-pip python3-dev python-is-python3 unzip jq openssh-client && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt-get install -y nodejs && npm install -g yarn pnpm && rm -rf /var/lib/apt/lists/*
RUN pip install --break-system-packages --no-cache-dir pytest pytest-timeout
RUN useradd -m -u 1001 -s /bin/bash dev && mkdir -p /workspace && chown -R dev:dev /workspace /home/dev
WORKDIR /workspace
""",
    "zhangyiiiiii/swe-skills-bench-hask-ext": """FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends git curl wget ca-certificates build-essential ghc cabal-install shellcheck bats python3 python3-pip python-is-python3 jq && rm -rf /var/lib/apt/lists/*
RUN pip install --break-system-packages --no-cache-dir pytest pytest-timeout
RUN useradd -m -u 1001 -s /bin/bash dev && mkdir -p /workspace && chown -R dev:dev /workspace /home/dev
WORKDIR /workspace
""",
    "zhangyiiiiii/swe-skills-bench-bun-ext": """FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8 BUN_INSTALL=/usr/local
RUN apt-get update && apt-get install -y --no-install-recommends git curl wget ca-certificates build-essential cmake ninja-build pkg-config python3 python3-pip python-is-python3 unzip xz-utils jq && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://bun.sh/install | bash
RUN pip install --break-system-packages --no-cache-dir pytest pytest-timeout
RUN useradd -m -u 1001 -s /bin/bash dev && mkdir -p /workspace && chown -R dev:dev /workspace /home/dev
WORKDIR /workspace
""",
}


def ensure_swesk_base_image(img: str) -> str:
    with _PULL_LOCK:
        chk = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
        if chk.returncode == 0 and chk.stdout.strip():
            return chk.stdout.strip()
        _ensure_data_disk_headroom(min_free_gb=15.0)
        for _ in range(2):
            p = subprocess.run(["docker", "pull", "-q", img], text=True, capture_output=True, check=False, timeout=900)
            if p.returncode == 0:
                chk2 = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=True)
                return chk2.stdout.strip()
        # Local Dockerfile fallback for `-ext` images not pushed to DockerHub
        if img == "zhangyiiiiii/swe-skills-bench-node-ext" and (SWESK_REPO / "docker/node-ext/Dockerfile").is_file():
            subprocess.run(["docker", "build", "-q", "-t", img, str(SWESK_REPO / "docker/node-ext")], check=True, capture_output=True, text=True, timeout=900)
            return subprocess.check_output(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True).strip()
        if img in _LOCAL_EXT_DOCKERFILES:
            bdir = Path(tempfile.mkdtemp(prefix="swesk-df-", dir=LOCAL_TMP))
            try:
                (bdir / "Dockerfile").write_text(_LOCAL_EXT_DOCKERFILES[img], encoding="utf-8")
                subprocess.run(["docker", "build", "-q", "-t", img, str(bdir)], check=True, capture_output=True, text=True, timeout=900)
            finally:
                shutil.rmtree(bdir, ignore_errors=True)
            return subprocess.check_output(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True).strip()
        raise RuntimeError(f"Failed to pull or build SWE-Skills-Bench base image: {img}")


def bootstrap_agentos_in_swesk_container(cname: str, repo_dir: str, mode: str, skill_id: str) -> None:
    wipe = "rm -rf /opt/task-skills /root/.claude/skills /home/dev/.claude/skills /home/dev/.codex/skills\n"
    bootstrap_sh = f"""
set -e
{wipe}
mkdir -p "{repo_dir}" /home/agent/.codex /os /var/lib/agentos/tx /var/lib/agentos/journal /var/lib/agentos/devices /run/agentos /root/.agents/skills
[ -e /usr/bin/python3 ] || ln -s /opt/agentos-py/bin/python3 /usr/bin/python3 2>/dev/null || true
[ -e /usr/bin/python ] || ln -s /usr/bin/python3 /usr/bin/python 2>/dev/null || true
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

    if mode == "one":
        host_skill_dir = SWESK_REPO / "skills" / skill_id
        if host_skill_dir.is_dir():
            for dest in (f"/opt/task-skills/{skill_id}", f"/root/.agents/skills/{skill_id}", f"/workspace/.skills/{skill_id}"):
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", f"mkdir -p '{dest}'"], check=True, capture_output=True, timeout=15)
                subprocess.run(["docker", "cp", f"{host_skill_dir}/.", f"{cname}:{dest}/"], check=True, capture_output=True, timeout=20)

    subprocess.run(
        ["docker", "exec", "-u", "0", cname, "/usr/local/bin/os", "mut", "sys://telemetry", '{"action":"reset"}'],
        capture_output=True, check=False, timeout=15,
    )


async def _prepare_and_evaluate_async(
    cname: str,
    full_cfg: dict[str, Any],
    skill_cfg: dict[str, Any],
    skill_id: str,
    batch: str,
    stage: str,
    repo_dir_override: str | None = None,
) -> Any:
    dm = DockerManager()
    if not dm.attach_to_container(cname):
        raise RuntimeError(f"Could not attach DockerManager to {cname}")

    if stage == "setup":
        subprocess.run(
            [
                "docker", "exec", "-u", "0", cname, "/bin/sh", "-c",
                "git config --system http.lowSpeedLimit 1024 2>/dev/null || git config --global http.lowSpeedLimit 1024 || true; "
                "git config --system http.lowSpeedTime 20 2>/dev/null || git config --global http.lowSpeedTime 20 || true",
            ],
            capture_output=True, check=False, timeout=15,
        )
        lc = BenchmarkLifecycle(copy.deepcopy(full_cfg), skill_id, skill_mode="none", clean_container=False)
        lc.docker_manager = dm
        lc.repo_dir = "/workspace"
        repo_cfg = skill_cfg.get("repo") or {}
        cache_tar = CEPH_SWESK_REPOS / f"{_safe_slug(skill_id)}.tar"
        repo_url = repo_cfg.get("url")
        if repo_url:
            repo_name = repo_url.rstrip("/").split("/")[-1].replace(".git", "")
            ws_repo = f"/workspace/{repo_name}"
            if cache_tar.is_file() and cache_tar.stat().st_size > 1024:
                lc.repo_dir = ws_repo
                subprocess.run(["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "rm -rf " + ws_repo + " && mkdir -p /workspace"], check=True, capture_output=True, timeout=20)
                with cache_tar.open("rb") as fh:
                    subprocess.run(["docker", "exec", "-i", cname, "tar", "-C", "/workspace", "-xf", "-"], stdin=fh, check=True, capture_output=True, timeout=180)
                await lc._run_setup_commands()
                await lc._stage_pre_process()
                return lc.repo_dir
            await lc._clone_repository(repo_url, repo_cfg.get("commit", "HEAD"), repo_cfg.get("sparse_checkout"))
            tmp_tar = CEPH_SWESK_REPOS / f".tmp-{_safe_slug(skill_id)}-{uuid.uuid4().hex[:6]}.tar"
            try:
                with tmp_tar.open("wb") as fh:
                    tp = subprocess.run(["docker", "exec", cname, "tar", "-C", "/workspace", "-cf", "-", repo_name], stdout=fh, stderr=subprocess.DEVNULL, check=False, timeout=180)
                if tp.returncode == 0 and tmp_tar.stat().st_size > 1024:
                    tmp_tar.replace(cache_tar)
                else:
                    tmp_tar.unlink(missing_ok=True)
            except Exception:
                tmp_tar.unlink(missing_ok=True)
        await lc._run_setup_commands()
        await lc._stage_pre_process()
        return lc.repo_dir or "/workspace"

    elif stage == "eval":
        scfg = copy.deepcopy(skill_cfg)
        gcfg = copy.deepcopy(full_cfg.get("global") or {})
        repo_dir = repo_dir_override or "/workspace"
        tests_dir = f"tests/{batch}"
        logs: list[str] = []
        await swesk_eval_mod._copy_local_test_files(
            docker_manager=dm,
            skill_config=scfg,
            tests_dir=tests_dir,
            log_func=logs.append,
        )
        await swesk_eval_mod._ensure_pytest_installed(docker_manager=dm, log_func=logs.append)
        eval_cfgs = scfg.get("evaluation") or (scfg.get("environment") or {}).get("evaluation") or []
        for ec in eval_cfgs:
            p = ec.setdefault("params", {})
            p.setdefault("working_dir", repo_dir)
        evaluator = ModularEvaluator(docker_manager=dm, skill_config=scfg, global_config=gcfg)
        scores = await evaluator.evaluate_all()
        return scores, logs


def run_one_swesk_arm(
    *,
    skill_cfg: dict[str, Any],
    full_cfg: dict[str, Any],
    batch: str,
    skill_mode: str,
    base_image: str,
    image_id: str,
    creds: dict[str, str],
    out_dir: Path,
    timeout_s: int,
) -> dict[str, Any]:
    skill_id = str(skill_cfg["id"])
    bmark_name = f"swe_skills_bench_{skill_mode}"
    ep_dir = out_dir / "episodes" / _safe_slug(skill_id)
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
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"swesk-{skill_mode}-{_safe_slug(skill_id)[:16]}-", dir=LOCAL_TMP))
    cname = re.sub(r"[^a-z0-9.-]+", "-", f"swesk-{skill_mode[:3]}-{skill_id[:18]}-{uuid.uuid4().hex[:6]}".lower()).strip("-")

    try:
        env_vars = (skill_cfg.get("environment") or {}).get("env_vars") or {}
        env_flags: list[str] = []
        for k, v in env_vars.items():
            env_flags.extend(["-e", f"{k}={v}"])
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
                "--cpus", "2.0", "--memory", "6g", "--shm-size", "1g", "-w", "/workspace", *env_flags, *mounts,
                "--entrypoint", "/bin/sleep", base_image, "infinity",
            ],
            check=True, capture_output=True, text=True, timeout=60,
        )

        # 1. Official Repo Clone + Setup Commands + Degradation Pre-Process
        repo_dir = asyncio.run(_prepare_and_evaluate_async(cname, full_cfg, skill_cfg, skill_id, batch, "setup"))

        # 2. Bootstrap AgentOS + `none` vs `one` Skill Mode
        bootstrap_agentos_in_swesk_container(cname, repo_dir, skill_mode, skill_id)

        req_md = (SWESK_REPO / "tasks" / batch / f"{skill_id}.md").read_text(encoding="utf-8")
        if skill_mode == "one":
            req_md = (
                f"Curated SWE Skill `{skill_id}` is installed at `/opt/task-skills/{skill_id}/SKILL.md` "
                f"(and registered in the `skill` tool as `{skill_id}`). Read and follow its guidance before editing `{repo_dir}`.\n\n"
                + req_md
            )
        public_task = {
            "benchmark": bmark_name,
            "task_id": skill_id,
            "instruction": f"Target Repository Directory: `{repo_dir}`\n\n{req_md}",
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
            default_workdir=repo_dir,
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
                    default_workdir=repo_dir,
                )
            else:
                break

        os_telemetry = _harvest_os_telemetry(cname, ep_dir)

        # 3. STRICT POST-EPISODE EVALUATION via Official `ModularEvaluator`
        eval_scores, eval_logs = asyncio.run(
            _prepare_and_evaluate_async(cname, full_cfg, skill_cfg, skill_id, batch, "eval", repo_dir_override=repo_dir)
        )
        overall_score = float((eval_scores or {}).get("overall_score", 0.0) or 0.0)
        passed = overall_score >= 0.999999

        for fn in ("events.jsonl", "stderr.log", "prompt.txt"):
            if (tmp_ep / fn).is_file():
                shutil.copy2(tmp_ep / fn, ep_dir / fn)
        (ep_dir / "eval_scores.json").write_text(
            json.dumps({"evaluation_scores": eval_scores, "logs": eval_logs[-40:]}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        rec = {
            "benchmark": bmark_name,
            "skill_mode": skill_mode,
            "batch": batch,
            "task_id": skill_id,
            "status": "evaluated",
            "harness": "deepseek-harness",
            "harness_lock": HARNESS_LOCKS["deepseek-harness"],
            "model": creds["model"],
            "mode": "middleware",
            "image": base_image,
            "image_id": image_id,
            "passed": passed,
            "final_score": round(overall_score, 4),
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
            "skill_mode": skill_mode,
            "batch": batch,
            "task_id": skill_id,
            "status": "error_runtime",
            "blocker_reason": f"{type(exc).__name__}: {exc}"[:600],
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
        shutil.rmtree(tmp_ep, ignore_errors=True)


def write_swesk_summary(bmark: str, denom: int, bmark_dir: Path) -> dict[str, Any]:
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
        }
        bmark_dir.mkdir(parents=True, exist_ok=True)
        (bmark_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=420)
    ap.add_argument("--batch", default="batch1")
    ap.add_argument("--skills", nargs="*", default=None)
    ap.add_argument("--model", default="hy4")
    ap.add_argument("--family", default="hy4")
    ap.add_argument("--run-root", type=Path, default=ROOT / "runs/full-dsh-hy4-20261203")
    args = ap.parse_args(argv)
    os.chdir(SWESK_REPO)

    creds = resolve_gateway_credentials(family=args.family, model=args.model)
    full_cfg = yaml.safe_load((SWESK_REPO / "config/benchmark_config.yaml").read_text(encoding="utf-8"))
    full_cfg.setdefault("global", {})["container_backend"] = "docker"
    full_cfg["global"]["active_batch"] = args.batch
    full_cfg["global"]["network_mode"] = "bridge"

    all_skills = full_cfg["skills"]
    if len(all_skills) != 98:
        raise RuntimeError(f"Expected 98 SWE-Skills-Bench skills, found {len(all_skills)}")
    if args.skills:
        filt = set(args.skills)
        all_skills = [s for s in all_skills if s["id"] in filt]

    # Group by `base_image` so only ONE language image is pulled on disk at a time!
    by_img: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sc in all_skills:
        bimg = str((sc.get("environment") or {}).get("base_image") or "zhangyiiiiii/swe-skills-bench-python")
        by_img[bimg].append(sc)

    none_dir = args.run_root / "swe_skills_bench_none"
    one_dir = args.run_root / "swe_skills_bench_one"

    done_skills = 0
    total_skills = len(all_skills)
    for bimg, group_skills in sorted(by_img.items(), key=lambda kv: (1 if "pytorch" in kv[0] else 0, len(kv[1]) * -1, kv[0])):
        all_cached_ok = True
        for sc in group_skills:
            sid = _safe_slug(str(sc["id"]))
            fn0 = none_dir / "episodes" / sid / "record.json"
            fn1 = one_dir / "episodes" / sid / "record.json"
            if not (fn0.is_file() and fn1.is_file()):
                all_cached_ok = False
                break
            if json.loads(fn0.read_text(encoding="utf-8")).get("status") != "evaluated" or json.loads(fn1.read_text(encoding="utf-8")).get("status") != "evaluated":
                all_cached_ok = False
                break
        if all_cached_ok:
            done_skills += len(group_skills)
            continue
        print(f"[SWESK-GROUP] Pulling {bimg} for {len(group_skills)} skills...", flush=True)
        image_id = ensure_swesk_base_image(bimg)

        def _run_pair(sc: dict[str, Any]) -> tuple[str, dict[str, Any], dict[str, Any]]:
            r_none = run_one_swesk_arm(
                skill_cfg=sc, full_cfg=full_cfg, batch=args.batch, skill_mode="none",
                base_image=bimg, image_id=image_id, creds=creds, out_dir=none_dir, timeout_s=args.timeout,
            )
            r_one = run_one_swesk_arm(
                skill_cfg=sc, full_cfg=full_cfg, batch=args.batch, skill_mode="one",
                base_image=bimg, image_id=image_id, creds=creds, out_dir=one_dir, timeout_s=args.timeout,
            )
            return str(sc["id"]), r_none, r_one

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = [pool.submit(_run_pair, sc) for sc in group_skills]
            for fut in as_completed(futs):
                sid, rn, ro = fut.result()
                done_skills += 1
                sn = write_swesk_summary("swe_skills_bench_none", 98, none_dir)
                so = write_swesk_summary("swe_skills_bench_one", 98, one_dir)
                print(
                    f"[SWESK {done_skills:02d}/{total_skills:02d}] {sid:<30} | none={rn.get('final_score',0):.2f} "
                    f"one={ro.get('final_score',0):.2f} | Mean none={sn['mean_score_pct']}% one={so['mean_score_pct']}%",
                    flush=True,
                )

        # Prune finished language image before moving to the next group to protect `/data`!
        if not args.skills:
            subprocess.run(["docker", "rmi", bimg], capture_output=True, check=False, timeout=45)

    sn = write_swesk_summary("swe_skills_bench_none", 98, none_dir)
    so = write_swesk_summary("swe_skills_bench_one", 98, one_dir)
    print("[DONE] SWE-Skills-Bench -> none:", json.dumps(sn), "one:", json.dumps(so), flush=True)
    upd = ROOT / "scripts/benchmarks/update_external_benchmark_report.py"
    if upd.is_file():
        subprocess.run([sys.executable, str(upd)], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
