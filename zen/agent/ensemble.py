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
    + "\n\n### Zen Senior Multimodal Verifier, Executable Contract Auditor & Cross-Candidate Synthesis Role\n"
    "Independent Deepseek-Harness-Zen rollout(s) attempted the Task Instruction in live container(s).\n"
    "Operate strictly from direct inspection of the live candidate container(s) and workspace artifacts.\n"
    "Your mission:\n"
    "1. **Decompose Every Explicit & Implicit Requirement**: Combine insights from ALL candidates' `Pinned Facts`, `User Clarification Q&A Transcript`, `Final Agent Note`, and `Live Watcher Report`, and re-read any local instruction docs, emails, or team chats (including late-arriving messages). When `ask_user` Q&A transcripts exist, take the UNION of all authoritative user answers across ALL candidates (and call `zen-ctl user-ask \"<question>\"` via `inspect_candidate` if any document discrepancy or missing field was left unasked); treat every value or local file path explicitly provided by the user in `ask_user` as authoritative user intent (never prefer a candidate that refused or overrode a user-provided file/value over one that faithfully applied it).\n"
    "2. **Executable Python Assertion Audit & Visual Inspection**: Run a concrete Python verification script via `inspect_candidate` AND inspect visual deliverables via `view_candidate_image(..., grid=True)` to verify 100% precision on every detail that separates 95% from 100%: exact output file paths/names, exact column/header/slide/citekey naming & casing, units/rounding/currency formatting, `.xlsx` cached formula values (`openpyxl load_workbook(..., data_only=True)` must have zero `None` formula cells—recalculate via LibreOffice if needed), PDF AcroForm/text fidelity, valid audio/CAD/image geometry & dimensions, clean single foreground web tab (`index 0` on the required target page with stray blank tabs closed), and submitted web state.\n"
    "3. **Synthesize & Surgically Repair**: Pick the strongest live container AND fix any remaining 0.5%–15% gap directly inside that container (completing final export/save if work was staged in `/tmp`, grafting a sub-fix discovered by another candidate, closing GUI/DB apps like `GIMP`/`VLC`/`Thunderbird`/`Zotero` cleanly before SQLite/config edits and checkpointing SQLite WAL via `PRAGMA wal_checkpoint(TRUNCATE)`, and running `zen-ctl mut web://active '{\"op\":\"flush\"}'` after web actions).\n"
    "4. Re-verify your repair, then call `select_winner(candidate=..., rationale='...')`."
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
    max_verifier_turns: int = 24,
    verifier_timeout_s: int = 720,
    verifier_sem: Any = None,
    verify_single: bool = False,
) -> tuple[str, str]:
    labels = sorted(cands.keys())
    if len(labels) == 1 and not verify_single:
        return labels[0], "single_candidate"

    any_cand = cands[labels[0]]
    prompt_text = any_cand["prompt_text"]
    blocks = [prompt_text, "\n---\n### Live Candidate Rollout Summaries"]
    for lbl in labels:
        c = cands[lbl]
        ar = c["agent_res"]
        watch = c.get("watch_report") or run_pre_exit_watcher(c["cname"], default_workdir=c.get("default_workdir", "/home/user"))
        usim_block = ""
        if c.get("has_user_sim"):
            hp = c.get("user_sim_hist_path")
            if hp and hasattr(hp, "is_file") and hp.is_file():
                usim_block = f"- User Clarification Q&A Transcript:\n```jsonl\n{hp.read_text(encoding='utf-8', errors='replace')[:1600]}\n```\n"
            else:
                usim_block = "- User Clarification Q&A Transcript: `(none asked yet — you may run zen-ctl user-ask \"<question>\" via inspect_candidate if any user preference/clarification is missing)`\n"
        blocks.append(
            f"#### Candidate `{lbl}` (`model={c.get('model_name','')}`, `temp={c.get('temperature')}`, "
            f"`timed_out={ar.get('timed_out')}`, `turns={ar.get('turns')}`, `tool_errors={ar.get('tool_error_count')}`, "
            f"`infeasible_declared={ar.get('infeasible_declared')}`)\n"
            f"- Pinned Facts: `{json.dumps(ar.get('pinned_facts') or {}, ensure_ascii=False)[:800]}`\n"
            + usim_block
            + f"- Final Agent Note:\n{str(ar.get('final_text') or '(none)')[:1000]}\n"
            f"- Live Watcher Report:\n```json\n{json.dumps(watch, ensure_ascii=False, indent=2)[:2400]}\n```"
        )
    if len(labels) == 1:
        blocks.append(
            "\nPerform an independent fresh-context contract audit of Candidate `A` using `inspect_candidate` and `view_candidate_image`: "
            "re-check every explicit & implicit requirement across the Task Instruction, local files, emails, team chats (including any late-arriving messages), "
            "and active web tabs; verify exact output paths, column names, rounding, cached `.xlsx` formulas (`data_only=True`), PDF fields, and submitted web state "
            "(note: domain-level anomalies in input documents—such as mismatched totals, validation errors, or incomplete records—are normal audit or form-processing workflows to complete accurately rather than environment infeasibility; if `infeasible.json` was mistakenly written on a completable workflow, remove `/home/user/.cache/zen/infeasible.json /tmp/zen_infeasible.json` and complete the workflow); "
            "surgically fix any remaining 0.5%–15% gap directly inside `A`, then call `select_winner(candidate='A', ...)`."
        )
    else:
        blocks.append(
            "\nCompare the live candidates using `inspect_candidate` and `view_candidate_image` (if one candidate mistakenly declared `infeasible` over a normal domain/data discrepancy while another completed the workflow, prefer the candidate that completed the workflow or clear `infeasible.json`; if `User Clarification Q&A Transcript` is present, prefer the candidate that faithfully applied the user's explicit `ask_user` answers/files and graft any additional user-clarified field discovered in another candidate's Q&A into the winning container), perform any needed micro-repair inside the strongest container so 100% of requirements pass, and call `select_winner`."
        )

    msgs: list[dict[str, Any]] = [
        {"role": "system", "content": ZEN_VERIFIER_SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(blocks)},
    ]
    tools = _build_verifier_tools(labels)
    inspect_only_tools = [t for t in tools if (t.get("function") or {}).get("name") != "select_winner"]
    select_only_tools = [t for t in tools if (t.get("function") or {}).get("name") == "select_winner"]
    deadline = time.monotonic() + float(verifier_timeout_s)
    vis_counter = 0

    for v_turn in range(max_verifier_turns):
        rem = deadline - time.monotonic()
        if rem <= 10.0:
            break
        prune_old_visual_frames(msgs, keep_recent_frames=3)
        force_final = (v_turn == max_verifier_turns - 1) or (rem <= 45.0)
        require_deep_inspect = (v_turn < 3) and (rem > 150.0) and not force_final
        if force_final:
            msgs.append(
                {
                    "role": "user",
                    "content": "[Verifier Final Turn: Inspection budget reached. Call `select_winner` immediately now.]",
                }
            )
        active_v_tools = select_only_tools if force_final else (inspect_only_tools if require_deep_inspect else tools)
        try:
            resp, slp = call_chat_completions(
                creds=verifier_creds,
                messages=msgs,
                tools=active_v_tools,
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
                if re.search(r"\b(?:zen-ctl|zen_ctl|os)\s+infeasible\b", cmd):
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
