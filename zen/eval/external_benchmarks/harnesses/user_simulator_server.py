"""Host-side Unix domain socket server for interactive user simulation.

Keeps hidden user knowledge, persona, and LLM gateway API credentials strictly
on the host control plane. The Actor container only mounts the Unix socket
(`/run/agentos/user_ask.sock`) and can exchange `{"question": ...}` ->
`{"question": ..., "answer": ...}` messages via `agentos user ask`.
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import socket
import threading
from typing import Any, Callable
import urllib.request


def _default_llm_responder(
    question: str,
    sim_cfg: dict[str, Any],
    instruction: str,
    creds: dict[str, str],
) -> str:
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
        "- Keep responses concise and natural — one or two sentences at most."
    )
    base_url = str(creds["base_url"]).rstrip("/")
    api_key = str(creds["api_key"])
    model = str(creds["model"])
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": question},
            ],
            "max_tokens": 2048,
            "temperature": 0.0,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "AgentOS-HostUserSimulator",
        },
        method="POST",
    )
    opener = (
        urllib.request.build_opener(urllib.request.ProxyHandler({}))
        if "woa.com" in base_url
        else urllib.request.build_opener()
    )
    with opener.open(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    msg = payload["choices"][0]["message"]
    return (msg.get("content") or msg.get("reasoning_content") or "").strip()


class HostUserSimulatorServer:
    """Isolated host-side IPC responder mounted into an Actor container as a single Unix socket."""

    def __init__(
        self,
        socket_path: Path,
        sim_cfg: dict[str, Any],
        instruction: str,
        creds: dict[str, str] | None = None,
        history_path: Path | None = None,
        llm_responder: Callable[[str, dict[str, Any], str, dict[str, str]], str] | None = None,
    ) -> None:
        self.socket_path = Path(socket_path)
        self.sim_cfg = dict(sim_cfg)
        self.instruction = str(instruction)
        self.creds = dict(creds or {})
        self.history_path = Path(history_path) if history_path else None
        self.llm_responder = llm_responder or _default_llm_responder
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.history: list[dict[str, str]] = []

    def respond(self, question: str) -> str:
        sim_type = str(self.sim_cfg.get("type", "scripted"))
        if sim_type == "fixed":
            answer = str(self.sim_cfg.get("response", "Yes, please proceed."))
        elif sim_type == "scripted":
            knowledge = self.sim_cfg.get("knowledge") or {}
            answer = str(self.sim_cfg.get("default_response", "I'm not sure about that."))
            q_lower = question.lower()
            if isinstance(knowledge, dict):
                for key, value in knowledge.items():
                    if str(key).lower() in q_lower:
                        answer = str(value)
                        break
        else:
            answer = self.llm_responder(question, self.sim_cfg, self.instruction, self.creds)

        entry = {
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "question": question,
            "answer": answer,
        }
        with self._lock:
            self.history.append(entry)
            if self.history_path is not None:
                self.history_path.parent.mkdir(parents=True, exist_ok=True)
                with self.history_path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return answer

    def _handle_client(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(30.0)
            buf = b""
            while True:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                buf += chunk
                if b"\n" in buf:
                    break
            raw = buf.decode("utf-8", errors="replace").strip()
            req = json.loads(raw.splitlines()[0]) if raw else {}
            question = str(req.get("question", "")).strip()
            if not question:
                reply = {"error": "Empty question"}
            else:
                answer = self.respond(question)
                reply = {"question": question, "answer": answer}
            conn.sendall(json.dumps(reply, ensure_ascii=False).encode("utf-8") + b"\n")
        except Exception as exc:
            try:
                conn.sendall(json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode("utf-8") + b"\n")
            except OSError:
                pass
        finally:
            conn.close()

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    def start(self) -> Path:
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        if self.socket_path.exists():
            self.socket_path.unlink()
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.socket_path))
        os.chmod(self.socket_path, 0o666)
        sock.listen(16)
        sock.settimeout(0.5)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        return self.socket_path

    def close(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass

    def __enter__(self) -> HostUserSimulatorServer:
        self.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
