#!/usr/bin/env python3
"""Interactive User Clarification CLI Client (`agentos user ask`).

Sends a clarification question to an externally hosted user channel (Unix domain
socket at `AGENTOS_USER_ASK_SOCKET` / `/run/agentos/user_ask.sock`, or HTTP
endpoint at `AGENTOS_USER_ASK_URL`). Keeps all user knowledge, persona, and API
credentials strictly outside the AgentOS runtime container.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys
import urllib.request


DEFAULT_SOCKET_PATH = "/run/agentos/user_ask.sock"


def ask_via_unix_socket(question: str, socket_path: str, timeout: float = 120.0) -> dict[str, str]:
    payload = json.dumps({"question": question}, ensure_ascii=False).encode("utf-8") + b"\n"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(socket_path)
        sock.sendall(payload)
        sock.shutdown(socket.SHUT_WR)
        chunks: list[bytes] = []
        while True:
            data = sock.recv(65536)
            if not data:
                break
            chunks.append(data)
            if b"\n" in data:
                break
    raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
    if not raw:
        raise RuntimeError("Empty response from user channel socket")
    reply = json.loads(raw.splitlines()[0])
    if "error" in reply:
        raise RuntimeError(str(reply["error"]))
    return {
        "question": question,
        "answer": str(reply.get("answer", "")),
        "channel": "unix_socket",
    }


def ask_via_http(question: str, url: str, timeout: float = 120.0) -> dict[str, str]:
    body = json.dumps({"question": question}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Deepseek-Harness-Zen-UserAsk",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        reply = json.loads(resp.read().decode("utf-8"))
    if "error" in reply:
        raise RuntimeError(str(reply["error"]))
    return {
        "question": question,
        "answer": str(reply.get("answer", "")),
        "channel": "http",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zen-user-ask", description=__doc__)
    parser.add_argument("--socket", default=os.environ.get("AGENTOS_USER_ASK_SOCKET", DEFAULT_SOCKET_PATH))
    parser.add_argument("--url", default=os.environ.get("AGENTOS_USER_ASK_URL", ""))
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("question", nargs="+", help="Clarification question to ask the user")
    args = parser.parse_args(argv)

    question = " ".join(args.question).strip()
    if not question:
        print(json.dumps({"error": "Empty question"}))
        return 2

    if args.url:
        result = ask_via_http(question, args.url, timeout=args.timeout)
        print(json.dumps(result, ensure_ascii=False))
        return 0

    sock_path = Path(args.socket)
    if sock_path.exists():
        result = ask_via_unix_socket(question, str(sock_path), timeout=args.timeout)
        print(json.dumps(result, ensure_ascii=False))
        return 0

    print(
        json.dumps(
            {
                "question": question,
                "answer": "No interactive user channel is currently attached. Please proceed using the available environment and files.",
                "channel": "unavailable",
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
