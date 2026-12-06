"""Multi-Candidate Live-Container Verification & Micro-Repair Engine for Deepseek-Harness-Zen.

Compares K independent live candidate containers side-by-side (strictly Judge-blind),
synthesizes insights discovered across candidates, performs surgical micro-repairs inside
the strongest container if any sub-requirement was missed, and selects a single winner.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from .recon import run_pre_exit_watcher
from .runner import (
    ZEN_SYSTEM_PROMPT,
    call_chat_completions,
    exec_bash_in_container,
    exec_view_image_in_container,
    prune_old_visual_frames,
)


ZEN_VERIFIER_SYSTEM_PROMPT = (
    ZEN_SYSTEM_PROMPT
    + "\n\n### Zen Senior Multimodal Verifier & Cross-Candidate Synthesis Role\n"
    "Multiple independent Deepseek-Harness-Zen rollouts attempted the same Task Instruction in separate live containers.\n"
    "You have NO access to any benchmark grader—only the live candidate containers.\n"
    "Your mission:\n"
    "1. Compare each candidate's live Watcher Report, Pinned Facts, final summary, files, databases, and active browser tabs (`inspect_candidate` & `view_candidate_image`).\n"
    "2. Long-horizon tasks often have 15–30 fine-grained requirements: Candidate A may satisfy 95% of requirements while Candidate B noticed an extra email, constraint, formula cache, or formatting detail!\n"
    "3. Pick the strongest candidate container AND, if it has any missing/imperfect detail (e.g., an uncached `.xlsx` formula, a subtle OOXML run attribute, an unsubmitted web form, an un-flushed browser setting, or an item Candidate B caught), **repair and verify it directly inside that candidate container** via `inspect_candidate` + `view_candidate_image` BEFORE calling `select_winner`!\n"
    "4. Always ensure browser state is flushed (`zen-ctl mut web://active '{\"op\":\"flush\"}'`) after any web repair, then call `select_winner(candidate=..., rationale='...')`."
)


def _build_verifier_tools(labels: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "inspect_candidate",
                "description": f"Execute a bash command inside live candidate container ({'/'.join(labels)}) to inspect or surgically repair state.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "candidate": {"type": "string", "enum": labels},
                        "cmd": {"type": "string", "description": "Shell command to run in that candidate container."},
                    },
                    "required": ["candidate", "cmd"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "view_candidate_image",
                "description": f"Render and visually inspect `web://active`, `display://active`, or a file path in candidate ({'/'.join(labels)}).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "candidate": {"type": "string", "enum": labels},
                        "target": {"type": "string"},
                        "first_page": {"type": "integer"},
                        "last_page": {"type": "integer"},
                        "grid": {"type": "boolean"},
                    },
                    "required": ["candidate", "target"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "select_winner",
                "description": f"Finalize and select the verified winning live candidate container ({'/'.join(labels)}).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "candidate": {"type": "string", "enum": labels},
                        "rationale": {"type": "string"},
                    },
                    "required": ["candidate", "rationale"],
                },
            },
        },
    ]


def select_and_repair_best_candidate(
    cands: dict[str, dict[str, Any]],
    verifier_creds: dict[str, str],
    fallback_creds: dict[str, str] | None = None,
    max_verifier_turns: int = 16,
    verifier_timeout_s: int = 480,
    verifier_sem: Any = None,
) -> tuple[str, str]:
    labels = sorted(cands.keys())
    if len(labels) == 1:
        return labels[0], "single_candidate"

    any_cand = cands[labels[0]]
    prompt_text = any_cand["prompt_text"]
    blocks = [prompt_text, "\n---\n### Live Candidate Rollout Summaries"]
    for lbl in labels:
        c = cands[lbl]
        ar = c["agent_res"]
        watch = c.get("watch_report") or run_pre_exit_watcher(c["cname"], default_workdir=c.get("default_workdir", "/home/user"))
        blocks.append(
            f"#### Candidate `{lbl}` (`model={c.get('model_name','')}`, `temp={c.get('temperature')}`, "
            f"`timed_out={ar.get('timed_out')}`, `turns={ar.get('turns')}`, `tool_errors={ar.get('tool_error_count')}`, "
            f"`infeasible_declared={ar.get('infeasible_declared')}`)\n"
            f"- Pinned Facts: `{json.dumps(ar.get('pinned_facts') or {}, ensure_ascii=False)[:800]}`\n"
            f"- Final Agent Note:\n{str(ar.get('final_text') or '(none)')[:1000]}\n"
            f"- Live Watcher Report:\n```json\n{json.dumps(watch, ensure_ascii=False, indent=2)[:2400]}\n```"
        )
    blocks.append(
        "\nCompare the live candidates using `inspect_candidate` and `view_candidate_image`, perform any needed micro-repair inside the strongest container so 100% of requirements pass, and call `select_winner`."
    )

    msgs: list[dict[str, Any]] = [
        {"role": "system", "content": ZEN_VERIFIER_SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(blocks)},
    ]
    tools = _build_verifier_tools(labels)
    select_only_tools = [t for t in tools if (t.get("function") or {}).get("name") == "select_winner"]
    deadline = time.monotonic() + float(verifier_timeout_s)
    vis_counter = 0

    for v_turn in range(max_verifier_turns):
        rem = deadline - time.monotonic()
        if rem <= 10.0:
            break
        prune_old_visual_frames(msgs, keep_recent_frames=3)
        force_final = (v_turn == max_verifier_turns - 1) or (rem <= 45.0)
        if force_final:
            msgs.append(
                {
                    "role": "user",
                    "content": "[Verifier Final Turn: Inspection budget reached. Call `select_winner` immediately now.]",
                }
            )
        try:
            resp, slp = call_chat_completions(
                creds=verifier_creds,
                messages=msgs,
                tools=select_only_tools if force_final else tools,
                max_tokens=10240,
                temperature=0.05,
                timeout_s=min(100.0, max(25.0, rem)),
                fallback_creds=fallback_creds,
                llm_semaphore=verifier_sem,
            )
            deadline += slp
        except Exception:
            break

        cm = (resp.get("choices") or [{}])[0].get("message") or {}
        c_str = str(cm.get("content") or "")
        r_str = str(cm.get("reasoning_content") or "")
        tcs = cm.get("tool_calls") or []
        asst: dict[str, Any] = {"role": "assistant", "content": c_str}
        if r_str:
            asst["reasoning_content"] = r_str
        if tcs:
            asst["tool_calls"] = tcs
        msgs.append(asst)

        if not tcs:
            for lbl in labels:
                if re.search(rf"\b{re.escape(lbl)}\b", c_str):
                    return lbl, c_str[:500]
            break

        pending_vis: list[tuple[str, str, str]] = []
        selected: tuple[str, str] | None = None
        for tc in tcs:
            tc_id = str(tc.get("id") or f"zv_{vis_counter}")
            fn = str((tc.get("function") or {}).get("name") or "")
            raw = str((tc.get("function") or {}).get("arguments") or "{}")
            try:
                pargs = json.loads(raw) if raw.strip() else {}
            except Exception as exc_j:
                msgs.append({"role": "tool", "tool_call_id": tc_id, "content": f"Invalid JSON: {exc_j}"})
                continue
            lbl = str(pargs.get("candidate") or labels[0]).upper()
            if lbl not in cands:
                msgs.append({"role": "tool", "tool_call_id": tc_id, "content": f"Unknown candidate {lbl}"})
                continue
            target_c = cands[lbl]
            if fn == "select_winner":
                selected = (lbl, str(pargs.get("rationale") or "")[:500])
                msgs.append({"role": "tool", "tool_call_id": tc_id, "content": f"Selected {lbl}."})
            elif fn == "inspect_candidate":
                cmd = str(pargs.get("cmd") or "")
                _, out_s = exec_bash_in_container(target_c["cname"], cmd, target_c.get("default_workdir", "/home/user"), 75)
                if "rm " in cmd and "infeasible" in cmd:
                    target_c["agent_res"]["infeasible_declared"] = False
                if re.search(r"\b(?:zen-ctl|os)\s+infeasible\b", cmd):
                    target_c["agent_res"]["infeasible_declared"] = True
                msgs.append({"role": "tool", "tool_call_id": tc_id, "content": out_s})
            elif fn == "view_candidate_image":
                vis_counter += 1
                tgt = str(pargs.get("target") or "web://active")
                fp = int(pargs.get("first_page") or 1)
                lp = int(pargs.get("last_page") or 2)
                use_grid = bool(pargs.get("grid") or False)
                msg_s, frames = exec_view_image_in_container(target_c["cname"], tgt, fp, lp, vis_counter, grid=use_grid)
                for fnm, b64_png in frames:
                    pending_vis.append((f"{lbl}:{tgt}", fnm, b64_png))
                msgs.append({"role": "tool", "tool_call_id": tc_id, "content": msg_s})
            else:
                msgs.append({"role": "tool", "tool_call_id": tc_id, "content": f"Unknown tool {fn}"})

        if selected is not None:
            return selected
        if pending_vis:
            cb: list[dict[str, Any]] = [
                {"type": "text", "text": "Candidate visual frame(s): " + ", ".join(f"{t} ({n})" for t, n, _ in pending_vis)}
            ]
            for _, _, b64_png in pending_vis[:4]:
                cb.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_png}"}})
            msgs.append({"role": "user", "content": cb})

    # Deterministic fallback: prefer non-timed-out candidate with fewer tool errors
    best_lbl = min(
        labels,
        key=lambda k: (
            1 if cands[k]["agent_res"].get("timed_out") else 0,
            1 if cands[k]["agent_res"].get("exit_code", 0) != 0 else 0,
            int(cands[k]["agent_res"].get("tool_error_count", 0)),
        ),
    )
    return best_lbl, "deterministic_fallback_non_timeout"
