"""Isolated, read-only execution of the original OfficeBench evaluator.

The upstream ``evaluation.py`` and its ``apps``/``utils`` helpers are imported
unchanged inside a ``--network none`` container. Only the pinned upstream task
tree and the testbed exported from the actor container are mounted.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

from agentos.benchmarks.native import source_sha256
from agentos.benchmarks.tasks import digest

DATASET_DIRNAME = "data/upstream/OfficeBench-main"
MARKER = "AGENTOS_JUDGE_JSON:"

JUDGE_CODE = """import importlib.util,io,json,os,sys,contextlib
os.chdir('/officebench')
sys.path.insert(0,'/officebench')
spec=importlib.util.spec_from_file_location('officebench_evaluator','/officebench/evaluation.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
task=json.load(open('/judge_task.json',encoding='utf-8'))
log=io.StringIO()
try:
    with contextlib.redirect_stdout(log):
        ok=module.evaluate_output(task['task_id'],task['subtask_id'],'/testbed')
    score=1.0 if ok else 0.0
    message='passed' if ok else 'failed'
except Exception as exc:
    score=0.0
    message=type(exc).__name__+': '+str(exc)
output=log.getvalue()
details=[line for line in output.splitlines() if line.startswith('Failed:') or 'File not exist' in line]
if details:
    message+=' | '+details[-1][:400]
print('""" + MARKER + """'+json.dumps({'score':score,'message':message}))
"""


def evaluator_root(root):
    return Path(root) / DATASET_DIRNAME


def _evaluator_files(root):
    base = evaluator_root(root)
    files = [base / "evaluation.py", base / "utils/evaluate.py"]
    files.extend(sorted((base / "apps").rglob("*.py")))
    return files


def evaluator_sha256(root):
    return digest({str(path.relative_to(evaluator_root(root))): source_sha256(path)
                   for path in _evaluator_files(root)})


def judge_officebench_task(task, produced_dir, root, image, out_dir, tag, initial_dir=None):
    """Score one exported testbed with the unmodified upstream evaluator."""
    produced_dir = Path(produced_dir)
    if not produced_dir.is_dir():
        return {"score": 0.0, "passed": False, "message": "testbed_missing",
                "evaluator_sha256": evaluator_sha256(root)}
    spec_file = Path(out_dir) / f"{tag}_judge_task.json"
    spec_file.write_text(json.dumps({
        "task_id": task["upstream_task_id"],
        "subtask_id": task["subtask_id"],
    }, ensure_ascii=False), encoding="utf-8")
    args = [
        "docker", "run", "--rm", "--network", "none", "--entrypoint", "python3",
        "--mount", f"type=bind,src={evaluator_root(root).resolve()},dst=/officebench,readonly",
        # Upstream email checks hardcode /testbed/emails/<username>; the mount
        # target must match. It is writable only inside the throwaway judge
        # container (list_emails may create a missing mailbox directory).
        "--mount", f"type=bind,src={produced_dir.resolve()},dst=/testbed",
        "--mount", f"type=bind,src={spec_file.resolve()},dst=/judge_task.json,readonly",
    ]
    reference_dir = evaluator_root(root) / "tasks" / task["upstream_task_id"] / "reference"
    if reference_dir.is_dir():
        args += ["--mount", f"type=bind,src={reference_dir.resolve()},dst=/reference,readonly"]
    if initial_dir is not None and Path(initial_dir).is_dir():
        args += ["--mount",
                 f"type=bind,src={Path(initial_dir).resolve()},"
                 f"dst=/cache/{task['subtask_id']}/testbed,readonly"]
    args += [image, "-c", JUDGE_CODE]
    proc = subprocess.run(args, text=True, capture_output=True, timeout=300, check=False)
    if proc.returncode or MARKER not in proc.stdout:
        raise RuntimeError("OfficeBench judge container failed: " + proc.stderr[-2000:])
    payload = json.loads(proc.stdout.split(MARKER)[-1])
    score = float(payload["score"])
    return {
        "score": score,
        "passed": score == 1.0,
        "message": str(payload.get("message") or ""),
        "evaluator_sha256": evaluator_sha256(root),
    }
