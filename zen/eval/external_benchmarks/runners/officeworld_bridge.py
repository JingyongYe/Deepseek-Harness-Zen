#!/usr/bin/env python3
"""Trusted OfficeWorld setup/judge bridge for the Docker episode runner.

The actor container receives original inputs only. Native reference documents
and the unchanged upstream scorer are mounted only into a separate offline
judge container. All paths in the response are control-plane artifacts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from agentos.benchmarks.officeworld import asset_plan, audit
from agentos.benchmarks.tasks import digest


class BridgeError(RuntimeError):
    pass


def docker(*arguments, input=None):
    result = subprocess.run(["docker", *arguments], input=input, capture_output=True,
                            text=True, timeout=180, check=False)
    if result.returncode:
        raise BridgeError(f"Docker {arguments[0]} failed: {result.stderr[-4000:]}")
    return result.stdout


def guest_path(value):
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts or "\0" in value:
        raise ValueError("Expected an original absolute guest path without traversal")
    return str(path)


def validate_payload(payload):
    task = payload["task"]
    if task["benchmark"] != "officeworld":
        raise ValueError("Bridge only supports OfficeWorld")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", payload["container"]):
        raise ValueError("Invalid actor container identity")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", payload["image_id"]):
        raise ValueError("An immutable Docker image ID is required")
    return task


def setup(payload, assets):
    task = validate_payload(payload)
    report = audit(task, assets)
    if not report["asset_mapping"] or not report["input_format_valid"]:
        return {"ready": False, "reason": "; ".join(report["blockers"]), "asset_audit": report}
    plan = asset_plan(task, assets)
    state = []
    uid_gid = docker("exec", payload["container"], "id", "-u").strip() + ":" + docker("exec", payload["container"], "id", "-g").strip()
    for item in plan["inputs"]:
        destination = guest_path(item["guest_path"])
        parent = str(PurePosixPath(destination).parent)
        docker("exec", "-u", "0", payload["container"], "mkdir", "-p", "--", parent)
        docker("cp", str(Path(item["source"]).resolve()), payload["container"] + ":" + destination)
        docker("exec", "-u", "0", payload["container"], "chown", "-R", uid_gid, parent)
        docker("exec", "-u", "0", payload["container"], "chmod", "0644", destination)
        state.append({"path": destination, "sha256": item["sha256"]})
    state.sort(key=lambda item: item["path"])
    environment = {"image_id": payload["image_id"], "application": task["application"],
                   "network": payload.get("network", "bridge"),
                   "setup_configuration_sha256": digest(task["setup"]),
                   "asset_mapping": "upstream-uuid5-download-cache-v1",
                   "file_access": "original-absolute-paths-synchronous-save"}
    return {"ready": True, "initial_state_sha256": digest(state),
            "environment_sha256": digest(environment),
            "public_context": {"files": [item["path"] for item in state]}}


JUDGE_PROGRAM = r'''
import contextlib, importlib.util, io, json, math, sys
request = json.load(sys.stdin)
log = io.StringIO()
try:
    with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        spec = importlib.util.spec_from_file_location('officeworld_original', '/scorer/__init__.py',
                                                       submodule_search_locations=['/scorer'])
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        metric = getattr(module, request['function'])
        score = float(metric(request['result'], request['reference'], **request['options']))
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError('Original evaluator returned a non-finite or out-of-range score')
    response = {'score': score}
except Exception as exc:
    response = {'error': type(exc).__name__ + ': ' + str(exc)}
response['log'] = log.getvalue()
print(json.dumps(response))
'''


def scorer_manifest(directory):
    if not (directory / "__init__.py").is_file():
        raise FileNotFoundError("Missing original OfficeWorld scorer package")
    files = {}
    for path in sorted(directory.rglob("*")):
        if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
            continue
        if path.is_symlink():
            raise ValueError("Scorer tree must not contain symlinks")
        if path.is_file():
            files[str(path.relative_to(directory))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def readonly_mount(source, target):
    source = Path(source).resolve()
    if "," in str(source):
        raise ValueError("Docker bind mount paths cannot contain commas")
    return "type=bind,src=" + str(source) + ",dst=" + target + ",readonly"


def judge(payload, assets, upstream):
    task = validate_payload(payload)
    report = audit(task, assets)
    if not report["asset_mapping"] or not report["input_format_valid"]:
        return {"reason": "; ".join(report["blockers"]), "asset_audit": report}
    plan = asset_plan(task, assets)
    evaluator = task["evaluator"]
    if evaluator["func"] not in {"simple_docx_compare", "simple_pptx_compare", "compare_spreadsheet"}:
        return {"reason": "Unsupported original OfficeWorld evaluator function"}
    scorer = Path(upstream).resolve() / "desktop_env/evaluators/metrics/office_world"
    files = scorer_manifest(scorer)
    reference = Path(plan["expected"]).resolve()
    reference_sha = hashlib.sha256(reference.read_bytes()).hexdigest()
    manifest = {"scorer_files": files, "scorer_tree_sha256": digest(files),
                "configuration_sha256": digest(evaluator), "configuration": evaluator,
                "reference_sha256": reference_sha}
    evaluator_sha = digest({"scorer_files": files, "configuration": evaluator,
                            "reference_sha256": reference_sha})
    episode = Path(payload["episode_dir"]).resolve()
    if not episode.is_dir():
        raise FileNotFoundError("Private episode directory is missing")
    directory = episode / "judgments" / uuid.uuid4().hex
    directory.mkdir(parents=True, mode=0o700)
    directory.chmod(0o700)
    result = directory / ("result" + PurePosixPath(plan["result"]).suffix)
    log_path = directory / "judge.log"
    (directory / "evaluator-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    docker("cp", payload["container"] + ":" + guest_path(plan["result"]), str(result))
    if result.is_symlink() or not result.is_file():
        raise ValueError("Exported actor result must be a regular file")
    result_guest = "/inputs/result" + result.suffix
    reference_guest = "/inputs/reference" + reference.suffix
    request = {"function": evaluator["func"], "result": result_guest,
               "reference": reference_guest, "options": evaluator.get("options", {})}
    judge_name = "agentos-officeworld-judge-" + uuid.uuid4().hex
    try:
        output = docker("run", "--rm", "-i", "--name", judge_name, "--network", "none",
                        "--mount", readonly_mount(scorer, "/scorer"),
                        "--mount", readonly_mount(result, result_guest),
                        "--mount", readonly_mount(reference, reference_guest),
                        "--entrypoint", "/usr/bin/python3", payload["image_id"], "-c", JUDGE_PROGRAM,
                        input=json.dumps(request))
        response = json.loads(output)
        log_path.write_text(response.get("log", ""))
        if response.get("error"):
            return {"reason": "Original OfficeWorld evaluator failed: " + response["error"],
                    "judge_log": str(log_path)}
        score = response.get("score")
        if type(score) not in (float, int) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Original judge returned an invalid score")
        verdict = {"score": score, "evaluator_sha256": evaluator_sha,
                   "scorer_tree_sha256": manifest["scorer_tree_sha256"],
                   "configuration_sha256": manifest["configuration_sha256"],
                   "result_sha256": hashlib.sha256(result.read_bytes()).hexdigest(),
                   "reference_sha256": reference_sha,
                   "judge_image_id": payload["image_id"], "judge_log": str(log_path),
                   "result_path": str(result)}
        (directory / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
        return verdict
    except Exception as exc:
        if not log_path.exists():
            log_path.write_text(type(exc).__name__ + ": " + str(exc) + "\n")
        raise
    finally:
        # --rm handles normal completion; explicit removal also covers a
        # timed-out client. Never select or remove unrelated containers.
        subprocess.run(["docker", "rm", "-f", judge_name], capture_output=True,
                       text=True, timeout=15, check=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("setup", "judge", "baseline"))
    parser.add_argument("--upstream", type=Path, default=ROOT / "data/upstream/computerrl")
    parser.add_argument("--assets", type=Path, default=ROOT / "data/upstream/officeworld-assets")
    parser.add_argument("--image", default="agentos:latest")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/officeworld-baseline-audit")
    parser.add_argument("--validation-output", type=Path, help="Also write the compact full-task baseline report")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args(argv)
    if args.command == "baseline":
        return baseline(args)
    try:
        payload = json.load(sys.stdin)
        response = setup(payload, args.assets) if args.command == "setup" else judge(payload, args.assets, args.upstream)
    except (OSError, ValueError, KeyError, TypeError, NotImplementedError, BridgeError, subprocess.TimeoutExpired) as exc:
        response = {"reason": type(exc).__name__ + ": " + str(exc)}
        if args.command == "setup":
            response["ready"] = False
    print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0


BASELINE_ADAPTER = '''import json,sys
start=json.loads(sys.stdin.readline())
extension={"ow-docx":".docx","ow-xlsx":".xlsx","ow-pptx":".pptx"}
kind=start["task"]["task_id"].rsplit("-",2)[0]
files=start["public_context"]["files"]
primary=next(path for path in files if path.lower().endswith(extension[kind]))
print(json.dumps({"id":1,"method":"office.observe","params":{"path":primary}}),flush=True)
response=json.loads(sys.stdin.readline())
print(json.dumps({"type":"finish","answer":"Baseline audit: observed input only; no solution attempted."}),flush=True)
'''


def baseline(args):
    """All-task initialization, observation and unchanged initial-state scoring.

    No model or task-solving actions are used. Existing bad original inputs and
    API/judge failures remain recorded against the complete official task set.
    """
    from agentos.benchmarks.runner import run_episode
    from agentos.benchmarks.tasks import load_tasks
    if not 1 <= args.workers <= 8:
        raise ValueError("Baseline concurrency must be between 1 and 8")
    output = args.output.resolve()
    if (output / "report.json").exists():
        raise FileExistsError("Choose a fresh output directory for a new baseline audit")
    output.mkdir(parents=True, exist_ok=True)
    adapter = output / "observation_adapter.py"
    adapter.write_text(BASELINE_ADAPTER)
    image_id = docker("image", "inspect", "--format", "{{.Id}}", args.image).strip()
    tasks = load_tasks("officeworld", args.upstream)
    if len(tasks) != 180:
        raise ValueError("OfficeWorld baseline requires all 180 official tasks")
    script = str(Path(__file__).resolve())
    options = ["--upstream", str(args.upstream.resolve()), "--assets", str(args.assets.resolve())]

    def one(task):
        episode = output / task["task_id"]
        row = {"task_id": task["task_id"], "task_sha256": task["source"]["task_sha256"],
               "source_file_sha256": task["source"]["file_sha256"], "application": task["application"]}
        try:
            plan = asset_plan(task, args.assets)
            row["inputs"] = [{"path": item["guest_path"], "sha256": item["sha256"]} for item in plan["inputs"]]
            record = run_episode(task, image=image_id, episode_dir=episode,
                agent_command=[sys.executable, str(adapter)],
                setup_command=[sys.executable, script, "setup", *options],
                judge_command=[sys.executable, script, "judge", *options],
                model="none-baseline-observation-only", max_steps=1, timeout=args.timeout)
            events = [json.loads(line) for line in (episode / "events.jsonl").read_text().splitlines()]
            observed = [event for event in events if event["request"]["method"] == "office.observe"]
            row.update({"episode_status": record["status"], "reason": record.get("reason"),
                        "initial_state_sha256": record.get("initial_state_sha256"),
                        "environment_sha256": record.get("environment_sha256"),
                        "evaluator_sha256": record.get("evaluator_sha256"),
                        "original_initial_score": record.get("score"),
                        "setup_ready": record.get("initial_state_sha256") is not None,
                        "observation_attempted": bool(observed),
                        "observation_completed": bool(observed) and "result" in observed[0]["response"],
                        "observation_error": observed[0]["response"].get("error") if observed else None,
                        "original_evaluator_completed": record.get("score") is not None})
            if observed:
                row["observed_path"] = observed[0]["request"]["params"]["path"]
            verdicts = list((episode / "judgments").glob("*/verdict.json"))
            if verdicts:
                verdict = json.loads(verdicts[-1].read_text())
                for key in ("scorer_tree_sha256", "configuration_sha256", "result_sha256", "reference_sha256"):
                    row[key] = verdict[key]
                original = next((item["sha256"] for item in plan["inputs"]
                                 if item["guest_path"] == plan["result"]), None)
                row["output_matches_original_input"] = original == verdict["result_sha256"]
        except Exception as exc:
            row.update({"episode_status": "error", "reason": type(exc).__name__ + ": " + str(exc),
                        "setup_ready": False, "observation_attempted": False,
                        "observation_completed": False, "original_evaluator_completed": False,
                        "original_initial_score": None})
        return row

    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(one, task): task["task_id"] for task in tasks}
        for future in as_completed(futures):
            row = future.result()
            rows.append(row)
            print(json.dumps({"completed": len(rows), "task_id": row["task_id"],
                              "status": row["episode_status"], "original_initial_score": row.get("original_initial_score")}), flush=True)
    rows.sort(key=lambda row: row["task_id"])
    report = {"schema_version": 1, "kind": "full_officeworld_initial_state_audit",
              "driver": "no_model_observation_only_no_task_solving",
              "task_count": len(rows), "subset_selected": False, "image_id": image_id,
              "setup_ready_count": sum(row["setup_ready"] for row in rows),
              "observation_completed_count": sum(row["observation_completed"] for row in rows),
              "original_evaluator_completed_count": sum(row["original_evaluator_completed"] for row in rows),
              "information_equivalence_verified": False, "full_task_solving_completed": False,
              "interpretation": "All official tasks retained. Initial-state scores are native-judge diagnostics, not agent success rates. No task-solving action or model was used.",
              "tasks": rows}
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    if args.validation_output:
        args.validation_output.parent.mkdir(parents=True, exist_ok=True)
        args.validation_output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "tasks"}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
