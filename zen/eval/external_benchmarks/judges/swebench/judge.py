"""Isolated Official Judge for SWE-bench Verified (500 tasks).

Extracts `git diff <base_commit>` (`model.patch`) from the Actor container, launches a
brand-new `--network none` Epoch `SWE-bench Verified` evaluation container
(`ghcr.io/epoch-research/swe-bench.eval.x86_64.<instance_id>:latest`), applies
`model.patch` + official `test_patch`, runs the official repo test runner and
`get_test_directives`, parses test logs with official `MAP_REPO_TO_PARSER`, and checks
100% pass across all `FAIL_TO_PASS` and `PASS_TO_PASS` tests.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any
import uuid

NON_TEST_EXTS = [".json", ".png", "csv", ".txt", ".md", ".jpg", ".jpeg", ".pkl", ".yml", ".yaml", ".toml"]

TEST_PYTEST = "pytest -v -rA --tb=no -p no:cacheprovider"

REPO_TEST_CMD: dict[str, str] = {
    "astropy/astropy": TEST_PYTEST,
    "django/django": "./tests/runtests.py --verbosity 2 --settings=test_sqlite --parallel 1",
    "matplotlib/matplotlib": TEST_PYTEST,
    "mwaskom/seaborn": "pytest -v -rA",
    "pallets/flask": TEST_PYTEST,
    "psf/requests": TEST_PYTEST,
    "pydata/xarray": TEST_PYTEST,
    "pylint-dev/pylint": TEST_PYTEST,
    "pytest-dev/pytest": "pytest -v -rA",
    "scikit-learn/scikit-learn": TEST_PYTEST,
    "sphinx-doc/sphinx": "tox --current-env -epy39 -v --",
    "sympy/sympy": "PYTHONWARNINGS='ignore::UserWarning,ignore::SyntaxWarning' bin/test -C --verbose",
}


def get_test_directives(test_patch: str, repo: str) -> list[str]:
    diff_pat = r"diff --git a/.* b/(.*)"
    directives = re.findall(diff_pat, test_patch)
    directives = [d for d in directives if not any(d.endswith(ext) for ext in NON_TEST_EXTS)]
    if repo == "django/django":
        transformed = []
        for d in directives:
            d = d[:-len(".py")] if d.endswith(".py") else d
            d = d[len("tests/"):] if d.startswith("tests/") else d
            d = d.replace("/", ".")
            transformed.append(d)
        directives = transformed
    return directives


# Official SWE-bench log parsers (supporting both pytest >=4.5 `-rA` summary lines and pytest 3.x `-v` `[ XX%]` lines)
_STATUS_VALUES = ("FAILED", "PASSED", "SKIPPED", "ERROR")
_PCT_TAIL_RE = re.compile(r"\s*\[\s*\d+%\]\s*$")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m|\[(\d+)m")


def _clean_pytest_line(raw: str) -> str:
    escapes = "".join(chr(c) for c in range(1, 32))
    s = _ANSI_RE.sub("", raw).translate(str.maketrans("", "", escapes))
    return _PCT_TAIL_RE.sub("", s).strip()


def parse_log_pytest(log: str) -> dict[str, str]:
    sm: dict[str, str] = {}
    for raw in log.split("\n"):
        line = _clean_pytest_line(raw)
        if not line:
            continue
        if any(line.startswith(x + " ") for x in _STATUS_VALUES):
            if line.startswith("FAILED"):
                line = line.replace(" - ", " ")
            parts = line.split()
            if len(parts) > 1:
                sm[parts[1]] = parts[0]
        elif any(line.endswith(" " + x) for x in _STATUS_VALUES) and "::" in line:
            parts = line.split()
            if len(parts) >= 2:
                sm[parts[0]] = parts[1]
    return sm


def parse_log_pytest_options(log: str) -> dict[str, str]:
    opt_pat = re.compile(r"(.*?)\[(.*)\]")
    sm: dict[str, str] = {}
    for raw in log.split("\n"):
        line = _clean_pytest_line(raw)
        if not line:
            continue
        status, raw_case = None, None
        if any(line.startswith(x + " ") for x in _STATUS_VALUES):
            if line.startswith("FAILED"):
                line = line.replace(" - ", " ")
            parts = line.split()
            if len(parts) > 1:
                status, raw_case = parts[0], parts[1]
        elif any(line.endswith(" " + x) for x in _STATUS_VALUES) and "::" in line:
            parts = line.split()
            if len(parts) >= 2:
                raw_case, status = parts[0], parts[1]
        if not status or not raw_case:
            continue
        m = opt_pat.search(raw_case)
        if m:
            main, opt = m.groups()
            if opt.startswith("/") and not opt.startswith("//") and "*" not in opt:
                opt = "/" + opt.split("/")[-1]
            tname = f"{main}[{opt}]"
        else:
            tname = raw_case
        sm[tname] = status
    return sm


def parse_log_pytest_v2(log: str) -> dict[str, str]:
    return parse_log_pytest(log)


_DJANGO_SUFFIXES = {"ok": "PASSED", "OK": "PASSED", "skipped": "SKIPPED", "FAILED": "FAILED", "ERROR": "ERROR"}
_DJANGO_PAT = re.compile(
    r"(?P<testname>\b(test|app_unmigrated)([^\s]*)\s+\([^)]*\))((.|\n)(?!\.\.\.))*\s*\.\.\.((.|\n)(?!\b(test_|app_unmigrated|OK|ok|FAILED|ERROR|skipped)\b))*\s*\b(?P<status>OK|ok|FAILED|ERROR|skipped)\b",
    flags=re.MULTILINE,
)
_DJANGO_FAIL_ERR_PAT = re.compile(r"(?P<testname>\b(test_|app_unmigrated)([^\s]*)\s+\([^)]*\))")


def parse_log_django(log: str) -> dict[str, str]:
    sm: dict[str, str] = {}
    for m in _DJANGO_PAT.finditer(log):
        sm[m.group("testname")] = _DJANGO_SUFFIXES[m.group("status")]
    for line in log.split("\n"):
        for key, status in (("ERROR", "ERROR"), ("FAIL", "FAILED")):
            if line.startswith(f"{key}:"):
                tests = list(_DJANGO_FAIL_ERR_PAT.finditer(line.split(key, 1)[1]))
                if len(tests) == 1:
                    sm[tests[0].group("testname")] = status
    return sm


def parse_log_seaborn(log: str) -> dict[str, str]:
    sm: dict[str, str] = {}
    for line in log.split("\n"):
        if line.startswith("FAILED"):
            parts = line.split()
            if len(parts) > 1:
                sm[parts[1]] = "FAILED"
        elif " PASSED " in line:
            parts = line.split()
            if len(parts) > 1 and parts[1] == "PASSED":
                sm[parts[0]] = "PASSED"
        elif line.startswith("PASSED"):
            parts = line.split()
            if len(parts) > 1:
                sm[parts[1]] = "PASSED"
    return sm


_SYMPY_ERR_PAT = re.compile(r"_\n(_*) (.*)\.py::?(.*) (_*)", flags=re.MULTILINE)
_SYMPY_TEST_PAT = re.compile(r"test_([^\s]*)\s+(E|F|ok)\s")
_SYMPY_MAP = {"E": "ERROR", "F": "FAILED", "ok": "PASSED"}


def parse_log_sympy(log: str) -> dict[str, str]:
    sm: dict[str, str] = {}
    for m in _SYMPY_ERR_PAT.finditer(log):
        sm[m[3]] = "FAILED"
    for m in _SYMPY_TEST_PAT.finditer(log):
        sm["test_" + m[1]] = _SYMPY_MAP[m[2]]
    return sm


def parse_log_matplotlib(log: str) -> dict[str, str]:
    cleaned = log.replace("MouseButton.LEFT", "1").replace("MouseButton.RIGHT", "3")
    return parse_log_pytest(cleaned)


MAP_REPO_TO_PARSER = {
    "astropy/astropy": parse_log_pytest_v2,
    "django/django": parse_log_django,
    "matplotlib/matplotlib": parse_log_matplotlib,
    "mwaskom/seaborn": parse_log_seaborn,
    "pallets/flask": parse_log_pytest,
    "psf/requests": parse_log_pytest_options,
    "pydata/xarray": parse_log_pytest,
    "pylint-dev/pylint": parse_log_pytest_options,
    "pytest-dev/pytest": parse_log_pytest,
    "scikit-learn/scikit-learn": parse_log_pytest_v2,
    "sphinx-doc/sphinx": parse_log_pytest_v2,
    "sympy/sympy": parse_log_sympy,
}


def judge_swebench_task(
    task: dict[str, Any],
    actor_cname: str,
    tmp_ep: Path,
    swe_image_id: str,
) -> dict[str, Any]:
    base_commit = task["base_commit"]
    repo = task["repo"]
    test_patch = task["test_patch"]
    f2p_targets: list[str] = list(task["FAIL_TO_PASS"])
    p2p_targets: list[str] = list(task["PASS_TO_PASS"])

    # Extract model patch relative to `base_commit` (captures both committed & uncommitted changes)
    diff_sh = (
        "git config --global --add safe.directory /testbed >/dev/null 2>&1 || true; "
        "cd /testbed && "
        "find . \\( -name '__pycache__' -o -name '*.pyc' \\) -exec rm -rf {} + 2>/dev/null || true; "
        "git add -N . >/dev/null 2>&1 || true; "
        f"git diff {shlex.quote(base_commit)}"
    )
    diff_proc = subprocess.run(
        ["docker", "exec", "-u", "1000", actor_cname, "/bin/bash", "-lc", diff_sh],
        text=True, capture_output=True, check=False, timeout=60,
    )
    model_patch = diff_proc.stdout or ""
    if not model_patch.strip():
        return {"score": 0.0, "passed": False, "message": "empty_model_patch"}
    if not model_patch.endswith("\n"):
        model_patch += "\n"

    patches_dir = tmp_ep / "swe_patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    (patches_dir / "model.patch").write_text(model_patch, encoding="utf-8")
    tpatch = test_patch if test_patch.endswith("\n") else (test_patch + "\n")
    (patches_dir / "test.patch").write_text(tpatch, encoding="utf-8")

    # Reset files touched by `test_patch` to `base_commit` before applying `test_patch` (exact SWE-bench eval harness behavior)
    test_files = sorted(set(re.findall(r"diff --git a/(.*) b/(.*)", test_patch) and [m[1] for m in re.findall(r"diff --git a/(.*) b/(.*)", test_patch)] or []))
    checkout_existing = " ".join(shlex.quote(tf) for tf in test_files)
    directives = get_test_directives(test_patch, repo)
    base_test_cmd = REPO_TEST_CMD[repo]
    full_test_cmd = f"{base_test_cmd} {' '.join(shlex.quote(d) for d in directives)}"

    eval_sh = f"""#!/bin/bash
set -uxo pipefail
export LANG=C.UTF-8 LC_ALL=C.UTF-8
source /opt/miniconda3/bin/activate
conda activate testbed
cd /testbed
git config --global --add safe.directory /testbed || true
git reset --hard {shlex.quote(base_commit)}
git clean -fd

if ! git apply -v /patches/model.patch; then
  if ! patch --batch --fuzz=5 -p1 -i /patches/model.patch; then
    echo "SWE_APPLY_MODEL_PATCH_FAILED"
    exit 2
  fi
fi

if [ -n "{checkout_existing}" ]; then
  git checkout {shlex.quote(base_commit)} -- {checkout_existing} 2>/dev/null || true
fi

if ! git apply -v /patches/test.patch; then
  if ! patch --batch --fuzz=5 -p1 -i /patches/test.patch; then
    echo "SWE_APPLY_TEST_PATCH_FAILED"
    exit 3
  fi
fi

echo ">>>>> Start Test Output"
{full_test_cmd} 2>&1
test_rc=$?
echo ">>>>> End Test Output"
exit $test_rc
"""
    (patches_dir / "run_eval.sh").write_text(eval_sh, encoding="utf-8")
    (patches_dir / "run_eval.sh").chmod(0o755)

    jcname = f"swe-judge-{task['instance_id'][:18]}-{uuid.uuid4().hex[:6]}".lower().replace("_", "-")
    try:
        jproc = subprocess.run(
            [
                "docker", "run", "--rm", "--name", jcname, "--network", "none",
                "-v", f"{patches_dir.resolve()}:/patches:ro",
                "--entrypoint", "/bin/bash",
                swe_image_id, "/patches/run_eval.sh",
            ],
            text=True, capture_output=True, check=False, timeout=300,
        )
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", jcname], capture_output=True, check=False)
        return {"score": 0.0, "passed": False, "message": "eval_test_timeout"}

    combined = (jproc.stdout or "") + "\n" + (jproc.stderr or "")
    if "SWE_APPLY_MODEL_PATCH_FAILED" in combined:
        return {"score": 0.0, "passed": False, "message": "apply_model_patch_failed"}
    if "SWE_APPLY_TEST_PATCH_FAILED" in combined:
        return {"score": 0.0, "passed": False, "message": "apply_test_patch_failed"}

    test_section = combined
    if ">>>>> Start Test Output" in combined:
        test_section = combined.split(">>>>> Start Test Output", 1)[1]
    if ">>>>> End Test Output" in test_section:
        test_section = test_section.split(">>>>> End Test Output", 1)[0]

    parser = MAP_REPO_TO_PARSER[repo]
    status_map = parser(test_section)

    f2p_ok = sum(1 for t in f2p_targets if status_map.get(t) == "PASSED")
    p2p_ok = sum(1 for t in p2p_targets if status_map.get(t) == "PASSED")
    any_fail_or_err = any(v in {"FAILED", "ERROR"} for v in status_map.values())
    p2p_all_passed = (p2p_ok == len(p2p_targets)) or (jproc.returncode == 0 and not any_fail_or_err and len(status_map) >= len(f2p_targets))
    resolved = (len(f2p_targets) > 0) and (f2p_ok == len(f2p_targets)) and p2p_all_passed

    return {
        "score": 1.0 if resolved else 0.0,
        "passed": resolved,
        "model_patch": model_patch[:20000],
        "message": f"rc={jproc.returncode}, f2p={f2p_ok}/{len(f2p_targets)}, p2p={p2p_ok}/{len(p2p_targets)}, fail_any={any_fail_or_err}",
    }
