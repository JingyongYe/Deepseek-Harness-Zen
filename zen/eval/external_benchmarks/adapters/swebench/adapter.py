"""Official SWE-bench Verified (500 tasks) Adapter for AgentOS-benchmark.

Uses Epoch AI's official `ghcr.io/epoch-research/swe-bench.eval.x86_64.<instance_id>:latest`
standardized container images while:
1. Purging all git branches/tags/commits newer than `base_commit` (`git gc --prune=now`)
   so `git log --all` cannot leak future fixes.
2. Mounting and starting the frozen `AgentOS` runtime (`os` C fast binary, `agentosd`,
   `AgentHeader` AST symbol `os.pread`, `Pager`, `Workspace` `tx.control`, `AgentMonitor`,
   and `12-MCP` server) inside each container as non-root `uid=1000`.
3. Exposing ONLY `problem_statement` (no `hints_text`, no `test_patch`, no `FAIL_TO_PASS`).
4. Sorting instances by `(repo, version)` for warm Docker layer reuse (~5s pull) and
   pruning only unused `ghcr.io/epoch-research/swe-bench.eval.*` tags when disk drops < 24 GiB.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import threading
from typing import Any

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = ROOT.parent
AGENTOS_REPO = WORKSPACE_ROOT / "AgentOS"
PYTHON312_DIR = WORKSPACE_ROOT / "resources/runtimes/osworld-python/cpython-3.12.15-linux-x86_64-gnu"
AGENTOS_FAST_BIN = Path("/data/tmp/agentos-bin/os")
SWEBENCH_PARQUET = ROOT / "data/upstream/swebench-verified/data/test-00000-of-00001.parquet"

_PULL_GUARD = threading.Lock()
_PULL_LOCKS: dict[str, threading.Lock] = {}
_PRUNE_LOCK = threading.Lock()


def epoch_image_for_instance(instance_id: str) -> str:
    return f"ghcr.io/epoch-research/swe-bench.eval.x86_64.{instance_id}:latest"


def load_swebench_500_catalog() -> dict[str, Any]:
    tbl = pq.read_table(
        SWEBENCH_PARQUET,
        columns=[
            "repo",
            "instance_id",
            "base_commit",
            "test_patch",
            "problem_statement",
            "version",
            "FAIL_TO_PASS",
            "PASS_TO_PASS",
            "difficulty",
        ],
    )
    rows = tbl.to_pylist()
    # Sort by (repo, version, instance_id) so shared conda env layers stay warm in Docker!
    rows.sort(key=lambda r: (str(r["repo"]), str(r["version"]), str(r["instance_id"])))
    tasks_by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for r in rows:
        iid = str(r["instance_id"])
        tasks_by_id[iid] = {
            "task_id": iid,
            "instance_id": iid,
            "repo": str(r["repo"]),
            "version": str(r["version"]),
            "base_commit": str(r["base_commit"]),
            "problem_statement": str(r["problem_statement"]),
            "test_patch": str(r["test_patch"]),
            "FAIL_TO_PASS": json.loads(r["FAIL_TO_PASS"]) if isinstance(r["FAIL_TO_PASS"], str) else list(r["FAIL_TO_PASS"]),
            "PASS_TO_PASS": json.loads(r["PASS_TO_PASS"]) if isinstance(r["PASS_TO_PASS"], str) else list(r["PASS_TO_PASS"]),
            "difficulty": str(r.get("difficulty") or ""),
            "epoch_image": epoch_image_for_instance(iid),
        }
        order.append(iid)
    if len(order) != 500:
        raise RuntimeError(f"Expected 500 SWE-bench Verified tasks, found {len(order)}")
    return {"tasks": tasks_by_id, "order": order}


def ensure_epoch_image_pulled(img: str) -> str:
    # Check if already present locally
    chk = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
    if chk.returncode == 0 and chk.stdout.strip():
        return chk.stdout.strip()

    with _PULL_GUARD:
        lk = _PULL_LOCKS.setdefault(img, threading.Lock())

    with lk:
        chk2 = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=False)
        if chk2.returncode == 0 and chk2.stdout.strip():
            return chk2.stdout.strip()

        maybe_prune_swe_images(min_free_gb=22.0)

        last_err = ""
        for _ in range(3):
            p = subprocess.run(["docker", "pull", "-q", img], text=True, capture_output=True, check=False, timeout=360)
            if p.returncode == 0:
                chk3 = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], text=True, capture_output=True, check=True)
                return chk3.stdout.strip()
            last_err = p.stderr or p.stdout
        raise RuntimeError(f"Failed to pull {img}: {last_err[-400:]}")


def _min_free_disk_gb() -> float:
    vals = [shutil.disk_usage("/").free / (1024 ** 3)]
    if Path("/data").exists():
        vals.append(shutil.disk_usage("/data").free / (1024 ** 3))
    return min(vals)


def maybe_prune_swe_images(min_free_gb: float = 13.0) -> None:
    free_gb = _min_free_disk_gb()
    if free_gb >= min_free_gb:
        return
    with _PRUNE_LOCK:
        free_gb = _min_free_disk_gb()
        if free_gb >= min_free_gb:
            return
        # Find active container image IDs/names so we never touch running ones
        ps_out = subprocess.run(["docker", "ps", "-a", "--format", "{{.Image}}"], text=True, capture_output=True, check=False).stdout.splitlines()
        active_imgs = set(ps_out)
        imgs_out = subprocess.run(
            ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}\t{{.ID}}"],
            text=True, capture_output=True, check=False,
        ).stdout.splitlines()
        for line in reversed(imgs_out):
            if "\t" not in line:
                continue
            tag, iid = line.split("\t", 1)
            if not tag.startswith("ghcr.io/epoch-research/swe-bench.eval."):
                continue
            if tag in active_imgs or iid in active_imgs:
                continue
            subprocess.run(["docker", "rmi", tag], capture_output=True, check=False, timeout=30)
            if _min_free_disk_gb() >= min_free_gb + 5.0:
                break


def swe_agentos_mounts() -> list[str]:
    return [
        "-v", f"{PYTHON312_DIR}:/opt/agentos-py:ro",
        "-v", f"{AGENTOS_REPO / 'src'}:/opt/agentos/src:ro",
        "-v", f"{AGENTOS_REPO / 'default/agents/skills'}:/usr/share/agentos/skills:ro",
        "-v", f"{AGENTOS_REPO / 'config'}:/usr/share/agentos/config:ro",
        "-v", f"{AGENTOS_REPO / 'config/mounts.d'}:/etc/agentos/mounts.d:ro",
        "-v", f"{AGENTOS_REPO / 'install'}:/usr/share/agentos/install:ro",
        "-v", f"{AGENTOS_REPO / 'apps'}:/usr/lib/agentos/apps:ro",
        "-v", f"{AGENTOS_FAST_BIN}:/usr/local/bin/os:ro",
    ]


def setup_swebench_task_in_container(task: dict[str, Any], cname: str, tmp_ep: Path) -> dict[str, Any]:
    base_commit = task["base_commit"]
    bootstrap_sh = f"""
set -e
# 1. Create non-root uid=1000 `agent` user if not present
if ! id -u 1000 >/dev/null 2>&1; then
  groupadd -g 1000 agent 2>/dev/null || true
  useradd -m -u 1000 -g 1000 -s /bin/bash agent 2>/dev/null || true
fi
mkdir -p /home/agent /os /var/lib/agentos/tx /var/lib/agentos/journal /var/lib/agentos/devices /run/agentos

# 2. Install `/usr/local/bin/agentos` CLI wrapper backed by mounted Python 3.12
cat > /usr/local/bin/agentos <<'EOF'
#!/bin/bash
export PYTHONPATH="/opt/agentos/src${{PYTHONPATH:+:$PYTHONPATH}}"
exec /opt/agentos-py/bin/python3 -m agentos "$@"
EOF
chmod 0755 /usr/local/bin/agentos

# 3. Anti-leakage: reset `/testbed` to exact `base_commit` and purge ALL future git refs/tags/commits
rm -rf /root/setup_repo.sh /root/setup_env.sh
git config --system --add safe.directory /testbed || true
cd /testbed
git reset --hard {base_commit} >/dev/null
git remote remove origin 2>/dev/null || true
for ref in $(git for-each-ref --format='%(refname)' refs/); do
  if ! git merge-base --is-ancestor "$ref" HEAD 2>/dev/null; then
    git update-ref -d "$ref" || true
  fi
done
git reflog expire --expire=now --all && git gc --prune=now -q

# 4. Grant uid=1000 ownership of `/testbed` and AgentOS state dirs, then start `agentosd`
mkdir -p /root/.agents/skills /home/agent/.agents/skills
ln -sfn /usr/share/agentos/skills/* /root/.agents/skills/ 2>/dev/null || true
ln -sfn /usr/share/agentos/skills/* /home/agent/.agents/skills/ 2>/dev/null || true
chown -R 1000:1000 /testbed /home/agent /os /var/lib/agentos /run/agentos
PYTHONPATH=/opt/agentos/src nohup /opt/agentos-py/bin/python3 -m agentos.kernel.daemon --socket /run/agentos/os.sock >/tmp/agentosd.log 2>&1 &
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  [ -S /run/agentos/os.sock ] && chmod 0666 /run/agentos/os.sock && break
  sleep 0.2
done
"""
    subprocess.run(
        ["docker", "exec", "-u", "0", cname, "/bin/bash", "-lc", bootstrap_sh],
        check=True, capture_output=True, text=True, timeout=90,
    )

    instruction = (
        f"Repository `{task['repo']}` is checked out at `/testbed` (Python test environment: `/opt/miniconda3/envs/testbed/bin`).\n"
        "Resolve the following issue strictly offline inside `/testbed` (do NOT use `web_fetch` or search external websites). "
        "Edit the repository source code in `/testbed` in place, run targeted unit tests via `/opt/miniconda3/envs/testbed/bin/pytest` "
        "(or `./tests/runtests.py` for Django / `bin/test` for SymPy) to verify your fix, and finish promptly with your fix in `/testbed`:\n\n"
        f"{task['problem_statement']}"
    )
    return {
        "public_task": {
            "benchmark": "swebench",
            "task_id": task["instance_id"],
            "instruction": instruction,
        },
        "default_workdir": "/testbed",
    }
