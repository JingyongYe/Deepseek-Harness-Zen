"""Isolated, read-only execution of the original SpreadsheetBench evaluator.

The upstream `evaluation/evaluation.py` is imported unchanged inside a
`--network none` container; only the produced workbook, the published
reference workbook and the task's declared answer position are mounted.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

from agentos.benchmarks.native import source_sha256
from agentos.benchmarks.tasks import digest

EVALUATOR_DIRNAME = "data/upstream/spreadsheetbench-upstream/evaluation"
MARKER = "AGENTOS_JUDGE_JSON:"

JUDGE_CODE = """import importlib.util,json,sys
spec=importlib.util.spec_from_file_location('spreadsheetbench_evaluator','/judge/evaluation.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
task=json.load(open('/task.json',encoding='utf-8'))
try:
    ok,message=module.compare_workbooks('/reference.xlsx','/result.xlsx',task['instruction_type'],task['answer_position'])
    score=1.0 if ok else 0.0
except Exception as exc:
    score=0.0
    message=type(exc).__name__+': '+str(exc)
print('""" + MARKER + """'+json.dumps({'score':score,'message':message}))
"""


def evaluator_root(root):
    return Path(root) / EVALUATOR_DIRNAME


def evaluator_sha256(root):
    directory = evaluator_root(root)
    return digest({path.name: source_sha256(path) for path in sorted(directory.glob("*.py"))})


def judge_spreadsheetbench_task(task, reference, produced, root, image, out_dir, tag):
    """Score one produced workbook with the unmodified upstream comparison."""
    produced = Path(produced)
    if not produced.is_file():
        return {"score": 0.0, "passed": False, "message": "result_file_missing",
                "evaluator_sha256": evaluator_sha256(root)}
    spec_file = Path(out_dir) / f"{tag}_judge_task.json"
    spec_file.write_text(json.dumps({
        "instruction_type": task["instruction_type"],
        "answer_position": task["answer_position"],
    }, ensure_ascii=False), encoding="utf-8")
    args = [
        "docker", "run", "--rm", "--network", "none", "--entrypoint", "/usr/bin/python3",
        "--mount", f"type=bind,src={evaluator_root(root).resolve()},dst=/judge,readonly",
        "--mount", f"type=bind,src={produced.resolve()},dst=/result.xlsx,readonly",
        "--mount", f"type=bind,src={Path(reference).resolve()},dst=/reference.xlsx,readonly",
        "--mount", f"type=bind,src={spec_file.resolve()},dst=/task.json,readonly",
        image, "-c", JUDGE_CODE,
    ]
    proc = subprocess.run(args, text=True, capture_output=True, timeout=300, check=False)
    if proc.returncode or MARKER not in proc.stdout:
        raise RuntimeError("SpreadsheetBench judge container failed: " + proc.stderr[-2000:])
    payload = json.loads(proc.stdout.split(MARKER)[-1])
    score = float(payload["score"])
    return {
        "score": score,
        "passed": score == 1.0,
        "message": str(payload.get("message") or ""),
        "evaluator_sha256": evaluator_sha256(root),
    }
