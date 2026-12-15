#!/usr/bin/env python3
"""Judge-Blind Multi-Candidate Evaluation Runner for Deepseek-Harness-Zen on OSWorld 2.0 & OSWorld-Verified.

Key guarantees:
  1. Uses official full denominators (`108` for OSWorld 2.0, `369` for OSWorld-Verified) and
     100% unmodified upstream Judges (`Task_XXX.evaluate` / `desktop_env.evaluators`).
  2. Runs `Deepseek-Harness-Zen` (`deepseek-harness-zen:latest`) with Phase-0 Auto-Recon,
     compaction-proof `pin_fact` + `update_plan`, `view_image --grid`, Pre-Commit Dynamic Watcher,
     and `K`-way Live-Container Multi-Candidate Verification (`HY4` + `Qwen4-Max` / diverse `HY4`).
  3. Zero access to evaluator source, gold files, or Judge scores during candidate generation or selection.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from typing import Any
import uuid

ZEN_REPO = Path(__file__).resolve().parents[2]
BENCH_REPO = ZEN_REPO.parent / "benchmarks"
for p in (ZEN_REPO, BENCH_REPO, BENCH_REPO / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import zen.agent.ensemble as _zen_ensemble
from zen.agent.ensemble import select_and_repair_best_candidate
from zen.agent.recon import run_pre_exit_watcher
from zen.agent.runner import call_chat_completions, run_zen_agent_in_container

_ORIG_ENSEMBLE_CHAT = _zen_ensemble.call_chat_completions
_VERIFY_TLS = threading.local()


def _tracked_verifier_chat(*args: Any, **kwargs: Any) -> tuple[dict[str, Any], float]:
    resp, slp = _ORIG_ENSEMBLE_CHAT(*args, **kwargs)
    acc = getattr(_VERIFY_TLS, "acc", None)
    if isinstance(acc, dict) and isinstance(resp, dict):
        u = resp.get("usage") or {}
        pi = int(u.get("prompt_tokens") or 0)
        co = int(u.get("completion_tokens") or 0)
        tt = int(u.get("total_tokens") or (pi + co))
        acc["input_tokens"] += pi
        acc["output_tokens"] += co
        acc["total_tokens"] += tt
        acc["turns"] += 1
    return resp, slp


_zen_ensemble.call_chat_completions = _tracked_verifier_chat

from adapters.osworld.adapter import load_osworld_369_catalog, setup_osworld_task_in_container
from adapters.osworld_v2.adapter import (
    GUI_BOUND_TASKS as V2_GUI_BOUND_TASKS,
    V2_TASKS_DIR,
    load_v2_task_metadata,
    setup_task_in_container as setup_v2_task,
)
from harnesses.user_simulator_server import HostUserSimulatorServer
from judges.osworld.judge import judge_osworld_task
from judges.osworld_v2.judge import WEB_APP_HOSTNAMES, export_actor_paths, run_isolated_v2_judge
from scripts.benchmarks.run_benchmark import resolve_gateway_credentials

_SUMMARY_LOCK = threading.Lock()
_SETUP_AST_LOCK = threading.Lock()
NODE_DIR = Path("/data/tmp/node-v24")
DSH_DIR = Path("/data/tmp/dsh-build")


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_image_id(image: str) -> str:
    proc = subprocess.run(["docker", "inspect", "--format", "{{.Id}}", image], text=True, capture_output=True, check=True)
    return proc.stdout.strip()


def _safe_slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:80]


def _make_blocked_record(
    *,
    bmark: str,
    tid: str,
    model_desc: str,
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
        "agent": "Deepseek-Harness-Zen",
        "model": model_desc,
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
        "recorded_at_utc": utc_now(),
    }


def _update_live_summary(bmark_dir: Path, bmark: str, total_denom: int) -> dict[str, Any]:
    ep_root = bmark_dir / "episodes"
    records: list[dict[str, Any]] = []
    if ep_root.is_dir():
        for rf in sorted(ep_root.glob("*/record.json")):
            try:
                records.append(json.loads(rf.read_text(encoding="utf-8")))
            except Exception:
                continue
    done = len(records)
    evaluated = [r for r in records if r.get("status") == "evaluated"]
    blocked = [r for r in records if str(r.get("status", "")).startswith("blocked_")]
    passed_cnt = sum(1 for r in records if r.get("passed"))
    score_sum = sum(float(r.get("final_score", 0.0)) for r in records)
    mean_on_done = (score_sum / done * 100.0) if done else 0.0
    bin_on_done = (passed_cnt / done * 100.0) if done else 0.0
    mean_on_eval = (score_sum / len(evaluated) * 100.0) if evaluated else 0.0
    bin_on_eval = (passed_cnt / len(evaluated) * 100.0) if evaluated else 0.0
    mean_on_full = (score_sum / total_denom * 100.0) if total_denom else 0.0
    bin_on_full = (passed_cnt / total_denom * 100.0) if total_denom else 0.0

    summary = {
        "agent": "Deepseek-Harness-Zen",
        "benchmark": bmark,
        "official_denominator": total_denom,
        "completed_episodes": done,
        "evaluated_episodes": len(evaluated),
        "blocked_episodes": len(blocked),
        "passed_binary_count": passed_cnt,
        "score_sum": round(score_sum, 4),
        "live_mean_score_pct_on_completed": round(mean_on_done, 2),
        "live_binary_pct_on_completed": round(bin_on_done, 2),
        "evaluated_only_mean_score_pct": round(mean_on_eval, 2),
        "evaluated_only_binary_pct": round(bin_on_eval, 2),
        "full_denominator_mean_score_pct": round(mean_on_full, 2),
        "full_denominator_binary_pct": round(bin_on_full, 2),
        "updated_at_utc": utc_now(),
    }
    with _SUMMARY_LOCK:
        tmp_s = bmark_dir / f".summary.{os.getpid()}.{threading.get_ident()}.json.tmp"
        tmp_s.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp_s.replace(bmark_dir / "summary.json")
    return summary


def _build_public_prompt(public_task: dict[str, Any], has_user_sim: bool) -> str:
    parts = [f"### Task Instruction\n{public_task['instruction']}"]
    if public_task.get("launched_apps"):
        parts.append("### Active Desktop Applications Open at Task Start\n" + "\n".join(f"- `{a}`" for a in public_task["launched_apps"]))
    if public_task.get("setup_ui_actions"):
        parts.append("### Initial UI Actions Performed During Setup\n" + "\n".join(f"- `{a}`" for a in public_task["setup_ui_actions"]))
    if public_task.get("inputs"):
        files_s = ", ".join(str(x.get("path") or x) for x in public_task["inputs"])
        parts.append(f"### Staged Input Files\n{files_s}")
    if public_task.get("start_url"):
        urls = public_task["start_url"] if isinstance(public_task["start_url"], list) else [public_task["start_url"]]
        parts.append("### Initial Browser Tabs (Already Open in `web://active` with Session Cookies)\n" + "\n".join(f"- {u}" for u in urls))
    if has_user_sim or public_task.get("has_user_simulator"):
        parts.append(
            "### Interactive User Channel (Active)\n"
            "The `ask_user` tool is connected to a live simulated user who holds private user preferences, clarifications, or missing facts/decisions not present in local files. "
            "Whenever you encounter missing user preferences, ambiguous course/category eligibility rules, document discrepancies/shortfalls, or open choices, call `ask_user` concisely to ask the user directly rather than guessing."
        )
    return "\n\n".join(parts)


def _extract_v2_user_simulator_cfg(tid: str, v2_meta: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(v2_meta.get("user_simulator"), dict):
        return dict(v2_meta["user_simulator"])
    task_p = V2_TASKS_DIR / f"task_{tid}.py"
    if not task_p.is_file():
        return None
    try:
        tree = ast.parse(task_p.read_text(encoding="utf-8"))
        env: dict[str, Any] = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                try:
                    env[node.targets[0].id] = ast.literal_eval(node.value)
                except Exception:
                    pass
        cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name.startswith("Task")), None)
        if cls is None:
            return None
        for node in cls.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                try:
                    env[node.targets[0].id] = ast.literal_eval(node.value)
                except Exception:
                    pass
        for node in cls.body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "user_simulator"
                and isinstance(node.value, ast.Dict)
            ):
                out: dict[str, Any] = {}
                for k_node, v_node in zip(node.value.keys, node.value.values):
                    if isinstance(k_node, ast.Constant):
                        if isinstance(v_node, ast.Constant):
                            out[str(k_node.value)] = v_node.value
                        elif isinstance(v_node, ast.Name) and v_node.id in env:
                            out[str(k_node.value)] = env[v_node.id]
                if out:
                    return out
    except Exception:
        return None
    return None


def _make_stateful_user_sim_responder() -> Any:
    conv_msgs: list[dict[str, Any]] = []
    lock = threading.Lock()

    def _responder(question: str, sim_cfg: dict[str, Any], instruction: str, creds: dict[str, str]) -> str:
        knowledge = str(sim_cfg.get("knowledge", ""))
        persona = str(sim_cfg.get("persona") or "")
        sys_prompt = (
            "You are a user interacting with a computer agent that is performing a task on your behalf.\n"
            "The agent may ask you questions to get information it needs.\n"
            + (f"\nPersona: {persona}\n" if persona else "")
            + (f"\nYour instruction to agent: {instruction}\n" if instruction else "")
            + f"\nYour known information:\n{knowledge}\n\n"
            "Rules:\n"
            "- Answer the agent's question based ONLY on your known information above.\n"
            "- If the agent asks for information NOT in your known information, say you don't know or don't have it.\n"
            "- Do NOT hallucinate or make up information that is not listed above.\n"
            "- Keep responses concise and natural — one or two sentences at most.\n"
            "- Do not repeat the exact known information format. Use natural language."
        )
        with lock:
            if not conv_msgs:
                conv_msgs.append({"role": "system", "content": sys_prompt})
            conv_msgs.append({"role": "user", "content": question})
            req_msgs = list(conv_msgs)
        resp, _ = call_chat_completions(
            creds=creds,
            messages=req_msgs,
            tools=[],
            max_tokens=8192,
            temperature=0.0,
            timeout_s=120.0,
        )
        msg = ((resp.get("choices") or [{}])[0].get("message") or {})
        ans = str(msg.get("content") or "").strip()
        if not ans:
            ans = str(msg.get("reasoning_content") or "").strip()[-400:]
        with lock:
            conv_msgs.append({"role": "assistant", "content": ans})
        return ans

    return _responder


def _setup_candidate_container(
    *,
    bmark: str,
    tid: str,
    catalog: dict[str, Any],
    label: str,
    cand_creds: dict[str, str],
    temp: float,
    role_hint: str,
    image_id: str,
    scratch_root: Path,
    ep_dir: Path,
    cand_sem: Any = None,
) -> dict[str, Any]:
    tmp_ep = Path(tempfile.mkdtemp(prefix=f"zen-{bmark[:4]}-{label}-{_safe_slug(tid)[:12]}-", dir=scratch_root))
    ctmp_dir = tmp_ep / "ctmp"
    ctmp_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(ctmp_dir, 0o1777)
    cname = re.sub(r"[^a-z0-9.-]+", "-", f"zen-{bmark[:4]}-{label.lower()}-{tid[:12]}-{uuid.uuid4().hex[:5]}".lower()).strip("-")
    user_sim_server: HostUserSimulatorServer | None = None
    user_sim_sock_dir: Path | None = None

    add_hosts: list[str] = ["--add-host", "host.docker.internal:host-gateway"]
    mounts: list[str] = ["-v", f"{ctmp_dir}:/tmp"]
    if NODE_DIR.is_dir():
        mounts.extend(["-v", f"{NODE_DIR}:/opt/node:ro"])
    if DSH_DIR.is_dir():
        mounts.extend(["-v", f"{DSH_DIR}:/opt/dsh:ro"])
    # Mount live `zen` package so latest Zen toolkit fixes are always active inside container
    mounts.extend([
        "-v", f"{ZEN_REPO / 'zen'}:/opt/zen-root/zen:ro",
        "-v", f"{ZEN_REPO / 'zen/tools/browserd.py'}:/usr/lib/agentos/daemons/browserd/server.py:ro",
        "-v", f"{ZEN_REPO / 'zen/bin/zen-ctl'}:/usr/local/bin/zen-ctl:ro",
        "-v", f"{ZEN_REPO / 'zen/bin/zen-ctl'}:/usr/local/bin/zen_ctl:ro",
    ])

    has_user_sim = False
    if bmark == "osworld_v2":
        for h in WEB_APP_HOSTNAMES:
            add_hosts.extend(["--add-host", f"{h}:host-gateway"])
        freecad_dir = Path("/data/tmp/freecad-debs")
        if freecad_dir.is_dir():
            mounts.extend(["-v", f"{freecad_dir}:/opt/freecad-debs:ro"])
        kicad_jammy = BENCH_REPO / "data/cache/kicad-jammy-libs"
        kicad_deps = BENCH_REPO / "data/cache/kicad-deps-debs"
        if kicad_jammy.is_dir():
            mounts.extend(["-v", f"{kicad_jammy}:/opt/kicad-jammy-libs:ro"])
        if kicad_deps.is_dir():
            mounts.extend(["-v", f"{kicad_deps}:/opt/kicad-deps-debs:ro"])
        with _SETUP_AST_LOCK:
            v2_meta = load_v2_task_metadata(tid)
            usim_cfg = _extract_v2_user_simulator_cfg(tid, v2_meta)
        user_sim_hist_path: Path | None = None
        if isinstance(usim_cfg, dict):
            has_user_sim = True
            user_sim_sock_dir = Path(tempfile.mkdtemp(prefix=f"zensim-{tid}-{label}-", dir=scratch_root))
            sock_path = user_sim_sock_dir / "user_ask.sock"
            user_sim_hist_path = ep_dir / f"user_sim_{label}.jsonl"
            user_sim_hist_path.unlink(missing_ok=True)
            user_sim_server = HostUserSimulatorServer(
                socket_path=sock_path,
                sim_cfg=usim_cfg,
                instruction=str(v2_meta.get("instruction") or ""),
                creds=cand_creds,
                history_path=user_sim_hist_path,
                llm_responder=_make_stateful_user_sim_responder(),
            )
            user_sim_server.start()
            mounts.extend(["-v", f"{sock_path}:/run/agentos/user_ask.sock"])

    subprocess.run(
        [
            "docker", "run", "-d", "--name", cname,
            "--cpus", "2.0", "--network", "bridge",
            *add_hosts, "--shm-size", "1g", *mounts,
            "--entrypoint", "/bin/sleep", image_id, "infinity",
        ],
        check=True, capture_output=True, timeout=120,
    )

    default_workdir = "/home/user"
    if bmark == "osworld_v2":
        with _SETUP_AST_LOCK:
            setup_info = setup_v2_task(tid, cname, tmp_ep)
        subprocess.run(
            ["docker", "exec", "-u", "0", cname, "/bin/sh", "-c", "chown -R 1000:1000 /home/user /workspace 2>/dev/null || true"],
            check=False, capture_output=True, timeout=30,
        )
        public_task = dict(setup_info["public_task"])
        if user_sim_server is not None:
            user_sim_server.instruction = public_task["instruction"]
            public_task["has_user_simulator"] = True
        setup_ctx: dict[str, Any] = {"setup_cache_dir": Path(setup_info["cache_dir"]), "setup_info": setup_info}
    else:
        with _SETUP_AST_LOCK:
            setup_info = setup_osworld_task_in_container(catalog["tasks"][tid], cname, tmp_ep)
        public_task = setup_info["public_task"]
        default_workdir = setup_info.get("default_workdir", "/home/user")
        setup_ctx = setup_info

    prompt_text = _build_public_prompt(public_task, has_user_sim)
    return {
        "label": label,
        "cand_creds": cand_creds,
        "model_name": cand_creds.get("model", ""),
        "temperature": temp,
        "role_hint": role_hint,
        "cand_sem": cand_sem,
        "has_user_sim": has_user_sim,
        "cname": cname,
        "tmp_ep": tmp_ep,
        "setup_ctx": setup_ctx,
        "default_workdir": default_workdir,
        "prompt_text": prompt_text,
        "user_sim_server": user_sim_server,
        "user_sim_sock_dir": user_sim_sock_dir,
        "user_sim_hist_path": user_sim_hist_path if bmark == "osworld_v2" else None,
    }


def _execute_candidate_rollout(
    c_state: dict[str, Any],
    *,
    auditor_creds: dict[str, str] | None,
    timeout_s: int,
    max_turns: int,
) -> dict[str, Any]:
    agent_res = run_zen_agent_in_container(
        cname=c_state["cname"],
        prompt_text=c_state["prompt_text"],
        creds=c_state["cand_creds"],
        task_out=c_state["tmp_ep"],
        timeout_s=timeout_s,
        default_workdir=c_state["default_workdir"],
        max_turns=max_turns,
        enable_ask_user=bool(c_state["has_user_sim"]),
        enable_phase0_recon=True,
        auditor_creds=auditor_creds,
        temperature=c_state["temperature"],
        llm_semaphore=c_state.get("cand_sem"),
        role_hint=c_state["role_hint"],
    )
    try:
        watch_report = run_pre_exit_watcher(c_state["cname"], default_workdir=c_state["default_workdir"])
    except Exception as w_exc:
        watch_report = f"watcher_warn: {w_exc}"
    c_state["agent_res"] = agent_res
    c_state["watch_report"] = watch_report
    return c_state


def _cleanup_candidate(c: dict[str, Any]) -> None:
    us = c.get("user_sim_server")
    if us is not None:
        try:
            if hasattr(us, "close"):
                us.close()
            else:
                us.stop()
        except Exception:
            pass
    usd = c.get("user_sim_sock_dir")
    if usd and Path(usd).exists():
        shutil.rmtree(usd, ignore_errors=True)
    if c.get("cname"):
        subprocess.run(["docker", "rm", "-f", c["cname"]], capture_output=True, check=False, timeout=30)
    if c.get("tmp_ep") and Path(c["tmp_ep"]).exists():
        shutil.rmtree(c["tmp_ep"], ignore_errors=True)


def run_task_episode(
    *,
    bmark: str,
    tid: str,
    catalog: dict[str, Any],
    cand_specs: list[dict[str, Any]],
    verifier_creds: dict[str, str],
    auditor_creds: dict[str, str] | None,
    bmark_dir: Path,
    image: str,
    image_id: str,
    timeout_s: int,
    max_turns: int,
    force_rerun: bool,
    verifier_sem: Any = None,
) -> dict[str, Any]:
    model_desc = "+".join(sorted(set(s["creds"]["model"] for s in cand_specs))) + f" (Zen-K{len(cand_specs)})"
    ep_dir = bmark_dir / "episodes" / _safe_slug(tid)
    rec_file = ep_dir / "record.json"

    if not force_rerun and rec_file.is_file():
        try:
            cached = json.loads(rec_file.read_text(encoding="utf-8"))
            st = str(cached.get("status", ""))
            if st.startswith("blocked_") or (
                st == "evaluated"
                and cached.get("tool_call_count", 0) > 0
            ):
                return cached
        except Exception:
            pass

    ep_dir.mkdir(parents=True, exist_ok=True)

    if bmark == "osworld_v2" and tid in V2_GUI_BOUND_TASKS:
        rec = _make_blocked_record(
            bmark=bmark, tid=tid, model_desc=model_desc, image=image, image_id=image_id,
            status="blocked_gui_bound", blocker_reason=V2_GUI_BOUND_TASKS[tid],
        )
        rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rec

    if bmark == "osworld_v2" and tid in {"026", "041"}:
        rec = _make_blocked_record(
            bmark=bmark, tid=tid, model_desc=model_desc, image=image, image_id=image_id,
            status="blocked_external_service",
            blocker_reason="Requires external self-hosted GitLab server (GITLAB_URL / GITLAB_PRIVATE_TOKEN); retained in 108 denominator",
        )
        rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return rec

    if bmark == "osworld":
        osw_entry = catalog["tasks"][tid]
        if osw_entry.get("blocker_status"):
            rec = _make_blocked_record(
                bmark=bmark, tid=tid, model_desc=model_desc, image=image, image_id=image_id,
                status=str(osw_entry["blocker_status"]),
                blocker_reason=str(osw_entry.get("blocker_reason") or "External OAuth required"),
            )
            rec_file.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return rec

    scratch_root = Path("/var/tmp/zen-ep-scratch")
    scratch_root.mkdir(parents=True, exist_ok=True)
    t_ep0 = time.monotonic()
    cands: dict[str, dict[str, Any]] = {}
    staged_cands: dict[str, dict[str, Any]] = {}
    single_web_audit = False

    try:
        # Setup Candidate A first so we can inspect runtime `opened_urls` from `setup_v2_task`
        # and deterministically detect ANY shared host `.osworld.test` / `host.docker.internal` backend
        # (including tasks like T024 that open `.osworld.test` without `prepare_stateful_website_urls`).
        sp0 = cand_specs[0]
        c0 = _setup_candidate_container(
            bmark=bmark, tid=tid, catalog=catalog, label=sp0["label"],
            cand_creds=sp0["creds"], temp=sp0["temp"], role_hint=sp0["role_hint"],
            image_id=image_id, scratch_root=scratch_root, ep_dir=ep_dir, cand_sem=sp0.get("sem"),
        )
        staged_cands[sp0["label"]] = c0

        if bmark == "osworld_v2" and len(cand_specs) > 1:
            s_info0 = (c0.get("setup_ctx") or {}).get("setup_info") or {}
            opened0 = s_info0.get("opened_urls") or []
            has_shared_host_web = any(
                (".osworld.test" in str(u)) or ("host.docker.internal" in str(u)) or any(h in str(u) for h in WEB_APP_HOSTNAMES)
                for u in opened0
            )
            try:
                with _SETUP_AST_LOCK:
                    _m_web = load_v2_task_metadata(tid)
                if bool(_m_web.get("requires_self_hosted_web")):
                    has_shared_host_web = True
            except Exception:
                pass
            if has_shared_host_web:
                single_web_audit = True

        if len(cand_specs) == 1 or single_web_audit:
            cands[sp0["label"]] = _execute_candidate_rollout(
                c0, auditor_creds=auditor_creds, timeout_s=timeout_s, max_turns=max_turns
            )
        else:
            for sp in cand_specs[1:]:
                try:
                    staged_cands[sp["label"]] = _setup_candidate_container(
                        bmark=bmark, tid=tid, catalog=catalog, label=sp["label"],
                        cand_creds=sp["creds"], temp=sp["temp"], role_hint=sp["role_hint"],
                        image_id=image_id, scratch_root=scratch_root, ep_dir=ep_dir, cand_sem=sp.get("sem"),
                    )
                except Exception as s_exc:
                    print(f"[WARN] {bmark}:{tid} candidate {sp['label']} setup failed: {s_exc}", flush=True)
            with ThreadPoolExecutor(max_workers=len(staged_cands)) as cpool:
                cfuts = {
                    cpool.submit(
                        _execute_candidate_rollout,
                        st_c,
                        auditor_creds=auditor_creds,
                        timeout_s=timeout_s,
                        max_turns=max_turns,
                    ): lbl
                    for lbl, st_c in staged_cands.items()
                }
                for cf in as_completed(cfuts):
                    lbl = cfuts[cf]
                    try:
                        cands[lbl] = cf.result()
                    except Exception as c_exc:
                        print(f"[WARN] {bmark}:{tid} candidate {lbl} failed: {c_exc}", flush=True)

        if not cands:
            raise RuntimeError("All candidate rollouts failed to complete setup/execution")
        if all(c["agent_res"].get("exit_code") == 1 and c["agent_res"].get("turns", 0) == 0 for c in cands.values()):
            raise RuntimeError("Gateway quota/transport failure across all candidates: " + str(next(iter(cands.values()))["agent_res"].get("harness_warnings")))

        def _cand_workspace_sha256(cname: str) -> str:
            try:
                p = subprocess.run(
                    [
                        "docker", "exec", "-u", "0", cname, "/bin/bash", "-lc",
                        "find /home/user /workspace -maxdepth 3 -type f ! -path '*/.*' -printf '%p %s %T@\\n' 2>/dev/null | sort | sha256sum | awk '{print $1}'",
                    ],
                    text=True, capture_output=True, timeout=15, check=False,
                )
                return (p.stdout or "").strip()[:64]
            except Exception:
                return ""

        cand_token_summary = {
            lbl: {
                "model": str((c.get("agent_res") or {}).get("model") or ""),
                "input_tokens": int((c.get("agent_res") or {}).get("input_tokens") or 0),
                "output_tokens": int((c.get("agent_res") or {}).get("output_tokens") or 0),
                "auditor_total_tokens": int((c.get("agent_res") or {}).get("auditor_total_tokens") or 0),
                "total_tokens": int((c.get("agent_res") or {}).get("total_tokens") or 0),
                "turns": int((c.get("agent_res") or {}).get("turns") or 0),
                "timed_out": bool((c.get("agent_res") or {}).get("timed_out")),
                "pre_verify_workspace_sha256": _cand_workspace_sha256(str(c.get("cname") or "")),
            }
            for lbl, c in cands.items()
        }
        all_cand_in = sum(v["input_tokens"] for v in cand_token_summary.values())
        all_cand_out = sum(v["output_tokens"] for v in cand_token_summary.values())
        all_cand_tot = sum(v["total_tokens"] for v in cand_token_summary.values())
        all_cand_turns = sum(v["turns"] for v in cand_token_summary.values())

        v_acc = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "turns": 0}
        _VERIFY_TLS.acc = v_acc
        try:
            win_lbl, win_rationale = select_and_repair_best_candidate(
                cands=cands,
                verifier_creds=verifier_creds,
                fallback_creds=auditor_creds,
                max_verifier_turns=22 if single_web_audit else (30 if len(cands) >= 3 else 26),
                verifier_timeout_s=900 if single_web_audit else (1200 if len(cands) >= 3 else 1080),
                verifier_sem=verifier_sem,
                verify_single=single_web_audit or (len(cands) == 1),
            )
        finally:
            _VERIFY_TLS.acc = None
        winner = cands[win_lbl]

        # Persist pre-Judge candidate selection audit receipt BEFORE running the Judge
        planned_models = [str(s["creds"]["model"]) for s in cand_specs]
        selection_receipt = {
            "benchmark": bmark,
            "task_id": tid,
            "planned_models": planned_models,
            "evaluated_candidates": list(cand_token_summary.keys()),
            "selected_candidate": win_lbl,
            "selected_model": str((winner.get("agent_res") or {}).get("model") or ""),
            "verifier_rationale": win_rationale,
            "candidate_usage": cand_token_summary,
            "verifier_usage": v_acc,
            "recorded_before_judge_at_utc": utc_now(),
        }
        (ep_dir / "selection.json").write_text(
            json.dumps(selection_receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        # Destroy non-winning containers BEFORE running the unmodified Judge ONCE on the winner
        for lbl, c in list(cands.items()):
            if lbl != win_lbl:
                _cleanup_candidate(c)
                del cands[lbl]

        # Flush browser state inside winner container one final time before Judge snapshot
        try:
            subprocess.run(
                ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", winner["cname"], "/usr/local/bin/zen-ctl", "mut", "web://active", '{"op":"flush"}'],
                capture_output=True, check=False, timeout=35,
            )
        except subprocess.TimeoutExpired:
            pass
        if (winner["tmp_ep"] / "zen_trajectory.jsonl").is_file():
            shutil.copy2(winner["tmp_ep"] / "zen_trajectory.jsonl", ep_dir / "zen_trajectory.jsonl")

        if bmark == "osworld_v2":
            snap_final = winner["tmp_ep"] / "snap_final"
            export_actor_paths(winner["cname"], snap_final)
            # Faithfully connect Actor infeasibility / FAIL signal to upstream OSWorld 2.0 `env.action_history[-1] == "FAIL"`
            inf_marker = (
                (snap_final / "home/user/.cache/zen/infeasible.json").is_file()
                or (snap_final / "tmp/zen_infeasible.json").is_file()
                or (snap_final / "os/infeasible.json").is_file()
            )
            ft_clean = str(winner["agent_res"].get("final_text") or "").strip()
            is_inf = bool(
                inf_marker
                or winner["agent_res"].get("infeasible_declared")
                or re.match(r"^FAIL\b", ft_clean)
            )
            winner["agent_res"]["infeasible_declared"] = is_inf
            v2_action_history = ["FAIL"] if is_inf else []
            jres = run_isolated_v2_judge(
                tid,
                snap_final,
                action_history=v2_action_history,
                image=image_id,
                setup_cache_dir=winner["setup_ctx"]["setup_cache_dir"],
                llm_config=cand_specs[0]["creds"],
                container_name=winner["cname"],
            )
            final_score = float(jres["score"])
            passed = abs(final_score - 1.0) < 1e-9
            judge_message = str(jres.get("judge_error") or "")
        else:
            jres = judge_osworld_task(
                catalog["tasks"][tid], winner["cname"], winner["agent_res"], winner["tmp_ep"], image_id, cand_specs[0]["creds"]
            )
            final_score = float(jres["score"])
            passed = bool(jres["passed"])
            judge_message = str(jres.get("message") or "")

        ar = dict(winner["agent_res"])
        selected_model = str(ar.pop("model", "") or "")
        ar.pop("agent", None)
        win_cand_tok = int(ar.get("total_tokens") or 0)
        record = {
            **ar,
            "benchmark": bmark,
            "task_id": tid,
            "domain": catalog["tasks"].get(tid, {}).get("domain"),
            "status": "evaluated",
            "agent": "Deepseek-Harness-Zen",
            "model": model_desc,
            "planned_models": planned_models,
            "selected_candidate": win_lbl,
            "selected_model": selected_model,
            "verifier_rationale": win_rationale,
            "selected_candidate_total_tokens": win_cand_tok,
            "all_candidates_input_tokens": all_cand_in,
            "all_candidates_output_tokens": all_cand_out,
            "all_candidates_total_tokens": all_cand_tot,
            "verifier_input_tokens": v_acc["input_tokens"],
            "verifier_output_tokens": v_acc["output_tokens"],
            "verifier_total_tokens": v_acc["total_tokens"],
            "verifier_turns": v_acc["turns"],
            "input_tokens": all_cand_in + v_acc["input_tokens"],
            "output_tokens": all_cand_out + v_acc["output_tokens"],
            "total_tokens": all_cand_tot + v_acc["total_tokens"],
            "all_rollout_turns": all_cand_turns + v_acc["turns"],
            "image": image,
            "image_id": image_id,
            "initial_score": 0.0,
            "final_score": round(final_score, 4),
            "passed": passed,
            "judge_message": judge_message[:500],
            "episode_wall_time_s": round(time.monotonic() - t_ep0, 2),
            "recorded_at_utc": utc_now(),
        }
        rec_file.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return record

    except Exception as exc:
        tb = traceback.format_exc()
        err_rec = _make_blocked_record(
            bmark=bmark, tid=tid, model_desc=model_desc, image=image, image_id=image_id,
            status="execution_error", blocker_reason=f"{type(exc).__name__}: {exc}",
        )
        err_rec["traceback_tail"] = tb[-1200:]
        rec_file.write_text(json.dumps(err_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return err_rec
    finally:
        seen_cnames: set[str] = set()
        for c in list(cands.values()) + list(staged_cands.values()):
            cn = str(c.get("cname") or "")
            if cn and cn in seen_cnames:
                continue
            if cn:
                seen_cnames.add(cn)
            _cleanup_candidate(c)


def main() -> int:
    os.environ.setdefault(
        "ZEN_BLOCKED_CMD_REGEX",
        r"(?i)(osworld-v2|desktop_env/evaluators|evaluation_examples/|task_class/task_)",
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True, choices=["osworld_v2", "osworld"])
    parser.add_argument("--task-ids", nargs="*", default=None)
    parser.add_argument("--primary-family", default="hy4", choices=["hy4"])
    parser.add_argument("--primary-model", default="hy4", choices=["hy4", "hy3"])
    parser.add_argument("--candidates", type=int, default=2, choices=[1, 2, 3])
    parser.add_argument("--hy3-candidate", action="store_true", help="Pair hy3 alongside hy4 using the shared TokenLink API key")
    parser.add_argument("--workers", type=int, default=5, help="Parallel task episodes (total containers = workers * candidates)")
    parser.add_argument("--image", default="deepseek-harness-zen:latest")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=2100)
    parser.add_argument("--max-turns", type=int, default=220)
    parser.add_argument("--force-rerun", action="store_true")
    parser.add_argument("--reverse", action="store_true", help="Process target task IDs in reverse order")
    args = parser.parse_args()

    # Always resolve via `hy4` TokenLink credentials so `hy3` shares the exact same TokenLink API key & base_url
    tokenlink_base = resolve_gateway_credentials("hy4", "hy4")
    primary_creds = {**tokenlink_base, "family": "hy4", "model": args.primary_model}
    alt_model = ("hy3" if args.primary_model == "hy4" else "hy4") if args.hy3_candidate else args.primary_model
    fallback_creds = {**tokenlink_base, "family": "hy4", "model": alt_model}
    hy3_creds = {**tokenlink_base, "family": "hy4", "model": "hy3"}

    cand_specs: list[dict[str, Any]] = [
        {
            "label": "A",
            "creds": primary_creds,
            "temp": 0.08,
            "sem": None,
            "role_hint": "Methodical Cross-Source Planner: Audit every file, mailbox, database, and web session in [Initial Environment Reconnaissance], pin all reconciled constraints via `pin_fact`, verify visual layouts with `view_image`, and ensure `.xlsx` formula caches and web submissions are persisted.",
        }
    ]
    if args.candidates >= 2:
        if args.hy3_candidate and args.primary_model == "hy4":
            cand_specs.append(
                {
                    "label": "B",
                    "creds": hy3_creds,
                    "temp": 0.15,
                    "sem": None,
                    "role_hint": "Independent HY3 Multimodal & Structural Precision Specialist: Verify OOXML formatting inheritance, AcroForm PDF fields, SQL/API payloads, and mid-task incoming emails/messages.",
                }
            )
        else:
            cand_specs.append(
                {
                    "label": "B",
                    "creds": primary_creds,
                    "temp": 0.42,
                    "sem": None,
                    "role_hint": "Exploratory Verification Specialist: Cross-check alternative sources (emails, team chats, logs, hidden config files), verify edge cases and multi-item completeness, and visually inspect outputs with `view_image(grid=True)`.",
                }
            )
    if args.candidates >= 3:
        cand_specs.append(
            {
                "label": "C",
                "creds": hy3_creds if args.primary_model == "hy4" and not args.hy3_candidate else primary_creds,
                "temp": 0.45,
                "sem": None,
                "role_hint": "Executable Contract & Edge-Case Specialist: Cross-check every implicit detail (exact output paths/filenames, date/filter boundaries, column headers, rounding/units, BibTeX/SQLite WAL consistency, AcroForm field tooltips, foreground browser tab index 0, and ask_user document discrepancies) using Python assertion scripts and view_image(grid=True).",
            }
        )

    verifier_creds = primary_creds
    verifier_sem = None

    image_id = resolve_image_id(args.image)
    if args.benchmark == "osworld":
        catalog = load_osworld_369_catalog()
        full_order = catalog["order"]
    else:
        full_order = [f"{i:03d}" for i in range(1, 109)]
        catalog = {"tasks": {tid: {"task_id": tid} for tid in full_order}, "order": full_order}

    valid_set = set(full_order)
    target_ids = [t for t in args.task_ids if t in valid_set] if args.task_ids else list(full_order)
    if args.reverse:
        target_ids = list(reversed(target_ids))
    bmark_dir = args.out_dir / args.benchmark
    bmark_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"=== Deepseek-Harness-Zen Evaluation: {args.benchmark} | tasks={len(target_ids)}/{len(full_order)} "
        f"| K={len(cand_specs)} | workers={args.workers} | image={args.image} ({image_id[:19]}) ===",
        flush=True,
    )

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {
            pool.submit(
                run_task_episode,
                bmark=args.benchmark,
                tid=tid,
                catalog=catalog,
                cand_specs=cand_specs,
                verifier_creds=verifier_creds,
                auditor_creds=fallback_creds,
                bmark_dir=bmark_dir,
                image=args.image,
                image_id=image_id,
                timeout_s=args.timeout,
                max_turns=args.max_turns,
                force_rerun=args.force_rerun,
                verifier_sem=verifier_sem,
            ): tid
            for tid in target_ids
        }
        for idx, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            live = _update_live_summary(bmark_dir, args.benchmark, len(full_order))
            print(
                f"[{args.benchmark} {idx}/{len(target_ids)}] tid={rec['task_id']} win={rec.get('selected_candidate','-')} "
                f"status={rec['status']} score={rec['final_score']} passed={rec['passed']} "
                f"turns={rec.get('turns',0)} wall={rec.get('episode_wall_time_s', rec.get('wall_time_s',0))}s | "
                f"live_bin={live['live_binary_pct_on_completed']}% live_part={live['live_mean_score_pct_on_completed']}% "
                f"full_bin={live['full_denominator_binary_pct']}% full_part={live['full_denominator_mean_score_pct']}%",
                flush=True,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
