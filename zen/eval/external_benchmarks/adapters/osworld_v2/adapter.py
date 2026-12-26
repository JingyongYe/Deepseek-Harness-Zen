"""Official OSWorld-V2 (osworld-v2.1) Scenario Adapter for AgentOS-benchmark.

Strictly decoupled from `AgentOS`:
- Parses the 108 official `task_XXX.py` classes (`xlangai/osworld_v2_tasks`
  verified against `osworld-v2.1.task_hashes.json`).
- Runs `Task_XXX.setup()` against the Actor container (`ContainerSetupProxy`):
  - Stages only public input files from `osworld-v2.1-assets/assets-host-only`
  - Executes real archive/directory/server setup commands
  - Initializes stateful self-hosted websites (`prepare_stateful_website_urls`)
    on `osworld.test:3000` and saves the session cookies to `cache_dir` for
    both the Actor (`~/.config/agentos/web_sessions.json`) and the Judge.
- Exposes only the public `actor_view` (`instruction`, `task_id`, `benchmark`,
  and any initial `open_urls`) to the external Agent.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import sys
import threading
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / "data/upstream"
V2_CODE_ROOT = UPSTREAM / "osworld-v2.1-assets/source"
V2_VENV_PYTHON = V2_CODE_ROOT / ".venv/bin/python"
JUDGE_PY312_DIR = ROOT / "data/cache/judge-py312"
V2_RELEASE_JSON = UPSTREAM / "osworld-v2.1-assets/release/osworld-v2.1.json"
V2_HASH_MANIFEST = UPSTREAM / "osworld-v2.1-assets/release/osworld-v2.1.task_hashes.json"
V2_ASSETS_ROOT = UPSTREAM / "osworld-v2.1-assets/assets-host-only"
V2_TASKS_DIR = UPSTREAM / "osworld-v2/evaluation_examples/task_class"
FREECAD_DEBS_DIR = Path("/data/tmp/freecad-debs")

GUI_BOUND_TASKS = {
    "033": "Requires live X11/xhost and MuJoCo/LIBERO 3D robotic teleoperation window",
    "047": "Requires Wine 3D puzzle game (HerTreesWin) real-time interactive rendering",
    "048": "Requires WebGL real-time game (Nippets) canvas interaction",
    "068": "Chrome Dino game; official evaluator penalizes any CDP connection to 0.0",
    "100": "Slide puzzle game; official evaluator penalizes any CDP connection to 0.0",
}

GUI_NOOP_BINARIES = {
    "google-chrome",
    "chromium",
    "chromium-browser",
    "libreoffice",
    "soffice",
    "thunderbird",
    "gimp",
    "vlc",
    "code",
    "shotcut",
    "reaper",
    "freecad",
    "geogebra",
    "solvespace",
    "zotero",
    "obsidian",
    "evince",
    "nautilus",
    "mpv",
    "xdg-open",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


_VERIFIED_TASK_CLASSES_CACHE: dict[tuple[str, str], dict[str, dict]] = {}


def verify_task_classes(tasks_dir: Path = V2_TASKS_DIR, manifest_path: Path = V2_HASH_MANIFEST) -> dict[str, dict]:
    cache_key = (str(tasks_dir), str(manifest_path))
    if cache_key in _VERIFIED_TASK_CLASSES_CACHE:
        return _VERIFIED_TASK_CLASSES_CACHE[cache_key]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))["files"]
    if len(manifest) != 108:
        raise ValueError(f"Expected 108 tasks in manifest, found {len(manifest)}")
    verified: dict[str, dict] = {}
    for fname, meta in sorted(manifest.items()):
        path = tasks_dir / fname
        if not path.is_file():
            raise FileNotFoundError(f"Missing official OSWorld-V2 task class: {path}")
        actual = sha256_file(path)
        if actual != meta["sha256"]:
            raise ValueError(f"Task hash mismatch for {fname}: {actual} != {meta['sha256']}")
        tid = fname.removeprefix("task_").removesuffix(".py")
        verified[tid] = {"path": path, "sha256": actual, "size": meta["size"]}
    _VERIFIED_TASK_CLASSES_CACHE[cache_key] = verified
    return verified


def load_v2_task_metadata(task_id: str, tasks_dir: Path = V2_TASKS_DIR) -> dict[str, Any]:
    tid = f"{int(task_id):03d}" if task_id.isdigit() else task_id
    verified = verify_task_classes(tasks_dir)
    info = verified[tid]
    path: Path = info["path"]
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    cls = next((x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == f"Task{tid}"), None)
    if cls is None:
        cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name.startswith("Task"))
    attrs: dict[str, Any] = {}

    def _eval_ast(node: ast.AST, env: dict[str, Any], funcs: dict[str, ast.FunctionDef]) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name) and node.id in env:
            return env[node.id]
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self" and node.attr in env:
            return env[node.attr]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left_s = ""
            right_s = ""
            try:
                left_s = str(_eval_ast(node.left, env, funcs))
            except Exception:
                pass
            try:
                right_s = str(_eval_ast(node.right, env, funcs))
            except Exception:
                pass
            return left_s + right_s
        if isinstance(node, ast.JoinedStr):
            parts = []
            for v in node.values:
                if isinstance(v, ast.Constant):
                    parts.append(str(v.value))
                elif isinstance(v, ast.FormattedValue):
                    try:
                        parts.append(str(_eval_ast(v.value, env, funcs)))
                    except Exception:
                        parts.append(f"{{{ast.unparse(v.value)}}}")
            return "".join(parts)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id
            if fname == "build_website_url" and node.args:
                app = _eval_ast(node.args[0], env, funcs)
                return f"http://{app}.osworld.test:3000"
            if fname in funcs:
                for s in funcs[fname].body:
                    if isinstance(s, ast.Return) and s.value is not None:
                        return _eval_ast(s.value, env, funcs)
        return ast.literal_eval(node)

    mod_env: dict[str, Any] = {"HOST_SUFFIX": "osworld.test:3000"}
    mod_funcs: dict[str, ast.FunctionDef] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            mod_funcs[node.name] = node
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                mod_env[node.targets[0].id] = _eval_ast(node.value, mod_env, mod_funcs)
            except Exception:
                pass
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            try:
                mod_env[node.target.id] = _eval_ast(node.value, mod_env, mod_funcs)
            except Exception:
                pass

    for node in cls.body:
        key = None
        val_node = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            val_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            key = node.target.id
            val_node = node.value
        if key and val_node is not None:
            try:
                val = _eval_ast(val_node, {**mod_env, **attrs}, mod_funcs)
                attrs[key] = val
            except Exception:
                pass
        elif isinstance(node, ast.FunctionDef) and node.name == "__init__":
            for s in node.body:
                if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Attribute):
                    if isinstance(s.targets[0].value, ast.Name) and s.targets[0].value.id == "self":
                        try:
                            attrs[s.targets[0].attr] = _eval_ast(s.value, {**mod_env, **attrs}, mod_funcs)
                        except Exception:
                            pass

    has_web = "prepare_stateful_website_urls" in text or "build_website_url" in text
    has_llm_judge = (
        "compare_text_with_llm" in text
        or "generate_text" in text
        or "generate_with_images" in text
    )
    return {
        "schema_version": 1,
        "benchmark": "osworld_v2",
        "task_id": tid,
        "instruction": attrs.get("instruction", ""),
        "snapshot": attrs.get("snapshot", ""),
        "related_apps": attrs.get("related_apps", []),
        "user_simulator": attrs.get("user_simulator"),
        "source": {
            "path": f"evaluation_examples/task_class/task_{tid}.py",
            "file_sha256": info["sha256"],
            "task_sha256": info["sha256"],
            "release": "osworld-v2.1",
        },
        "requires_self_hosted_web": has_web,
        "requires_llm_judge_helper": has_llm_judge,
        "gui_bound_blocker": GUI_BOUND_TASKS.get(tid),
    }


def actor_view(task: dict[str, Any]) -> dict[str, Any]:
    """Deliberate allowlist: evaluator code and gold assets never enter actor view."""
    if not task.get("instruction"):
        raise ValueError(f"Task {task.get('task_id')} has empty instruction")
    out = {
        "benchmark": "osworld_v2",
        "task_id": str(task["task_id"]),
        "instruction": str(task["instruction"]),
    }
    if task.get("start_url"):
        out["start_url"] = task["start_url"]
    return out


def extract_setup_operations(task_path: Path, assets_root: Path = V2_ASSETS_ROOT) -> list[tuple[str, Any]]:
    """Static AST helper for unit tests and lightweight inspection."""
    text = task_path.read_text(encoding="utf-8")
    tree = ast.parse(text)

    def eval_node(node: ast.AST, env: dict[str, Any]) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            raise ValueError(f"Unbound name {node.id}")
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
            if node.attr in env:
                return env[node.attr]
        if isinstance(node, ast.List):
            return [eval_node(el, env) for el in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(eval_node(el, env) for el in node.elts)
        if isinstance(node, ast.Dict):
            return {eval_node(k, env): eval_node(v, env) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.JoinedStr):
            parts = []
            for v in node.values:
                if isinstance(v, ast.Constant):
                    parts.append(str(v.value))
                elif isinstance(v, ast.FormattedValue):
                    parts.append(str(eval_node(v.value, env)))
            return "".join(parts)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "asset":
                rel = eval_node(node.args[0], env)
                return str(assets_root / str(rel))
            if isinstance(node.func, ast.Name) and node.func.id == "str":
                return str(eval_node(node.args[0], env))
            if isinstance(node.func, ast.Name) and node.func.id == "Path":
                return Path(eval_node(node.args[0], env))
        if isinstance(node, ast.Attribute) and node.attr == "parent":
            return Path(eval_node(node.value, env)).parent
        raise ValueError(f"Unsupported AST expression in setup: {ast.dump(node)}")

    env: dict[str, Any] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                env[node.targets[0].id] = eval_node(node.value, env)
            except Exception:
                pass

    cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name.startswith("Task"))
    for node in cls.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                env[node.targets[0].id] = eval_node(node.value, env)
            except Exception:
                pass

    setup_fn = next((x for x in cls.body if isinstance(x, ast.FunctionDef) and x.name == "setup"), None)
    if setup_fn is None:
        return []

    ops: list[tuple[str, Any]] = []
    local_env = dict(env)
    for stmt in setup_fn.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            try:
                local_env[stmt.targets[0].id] = eval_node(stmt.value, local_env)
            except Exception:
                pass
        elif isinstance(stmt, ast.For) and isinstance(stmt.target, ast.Name) and isinstance(stmt.iter, (ast.Tuple, ast.List)):
            loop_var = stmt.target.id
            for item_node in stmt.iter.elts:
                try:
                    local_env[loop_var] = eval_node(item_node, local_env)
                except Exception:
                    continue
                for sub_stmt in stmt.body:
                    if isinstance(sub_stmt, ast.Expr) and isinstance(sub_stmt.value, ast.Call):
                        call = sub_stmt.value
                        if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
                            if call.func.value.id in {"setup_controller", "setup"}:
                                method = call.func.attr
                                args = [eval_node(a, local_env) for a in call.args]
                                kwargs = {kw.arg: eval_node(kw.value, local_env) for kw in call.keywords if kw.arg}
                                ops.append((method, (args, kwargs)))
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
                if call.func.value.id in {"setup_controller", "setup"}:
                    method = call.func.attr
                    args = []
                    for a in call.args:
                        try:
                            args.append(eval_node(a, local_env))
                        except Exception:
                            args.append(None)
                    kwargs = {}
                    for kw in call.keywords:
                        if kw.arg:
                            try:
                                kwargs[kw.arg] = eval_node(kw.value, local_env)
                            except Exception:
                                pass
                    ops.append((method, (args, kwargs)))
    return ops


_UNPRIVILEGED_NAMESPACE_SHIMS_PY = r'''
import os
from pathlib import Path
import stat

Path("/usr/local/bin").mkdir(parents=True, exist_ok=True)
Path("/var/tmp").mkdir(parents=True, exist_ok=True)
os.chmod("/var/tmp", 0o1777)

unshare_shim = """#!/usr/bin/python3
import os, subprocess, sys

real = "/usr/bin/unshare"
args = sys.argv[1:]
if not os.path.exists(real):
    os.execvp(args[0], args)

val_flags = {
    "--propagation", "--setgroups", "--map-user", "--map-group",
    "--map-users", "--map-groups", "-R", "--root", "-w", "--wd",
    "-S", "--setuid", "-G", "--setgid", "--monotonic", "--boottime",
}
unshare_flags = []
idx = 0
while idx < len(args):
    tok = args[idx]
    if tok == "--":
        idx += 1
        break
    if not tok.startswith("-") or tok == "-":
        break
    unshare_flags.append(tok)
    if tok in val_flags and idx + 1 < len(args):
        unshare_flags.append(args[idx + 1])
        idx += 2
    else:
        idx += 1

cmd = args[idx:]
if not cmd:
    os.execv(real, [real, *args])

probe = subprocess.run([real, *unshare_flags, "/bin/true"], capture_output=True, text=True)
if probe.returncode == 0:
    os.execv(real, [real, *args])
err_l = (probe.stderr or "").lower()
if "operation not permitted" in err_l or "permission denied" in err_l or "unshare failed" in err_l:
    os.execvp(cmd[0], cmd)
os.execv(real, [real, *args])
"""

mount_shim = """#!/usr/bin/python3
import os, subprocess, sys

real = "/usr/bin/mount"
args = sys.argv[1:]
if os.path.exists(real):
    p = subprocess.run([real, *args], capture_output=True, text=True)
    if p.returncode == 0:
        if p.stdout:
            sys.stdout.write(p.stdout)
        sys.exit(0)
    err_l = (p.stderr or "").lower()
    if ("--bind" in args or "-B" in args) and "/tmp" in args and (
        "operation not permitted" in err_l or "permission denied" in err_l or "must be superuser" in err_l
    ):
        try:
            os.chmod("/tmp", 0o1777)
        except OSError:
            pass
        try:
            os.unlink("/tmp/robosuite.log")
        except OSError:
            pass
        try:
            os.makedirs("/run", exist_ok=True)
            with open("/run/.agentos_mock_bind_tmp", "w", encoding="utf-8") as mf:
                mf.write("1")
        except OSError:
            pass
        sys.exit(0)
    if p.stdout:
        sys.stdout.write(p.stdout)
    if p.stderr:
        sys.stderr.write(p.stderr)
    sys.exit(p.returncode)
sys.exit(1)
"""

umount_shim = """#!/usr/bin/python3
import os, subprocess, sys

real = "/usr/bin/umount"
args = sys.argv[1:]
if "/tmp" in args and os.path.exists("/run/.agentos_mock_bind_tmp"):
    try:
        os.unlink("/run/.agentos_mock_bind_tmp")
    except OSError:
        pass
    try:
        os.unlink("/tmp/robosuite.log")
    except OSError:
        pass
    sys.exit(0)
if os.path.exists(real):
    os.execv(real, [real, *args])
sys.exit(0)
"""

for bpath, content in (
    ("/usr/local/bin/unshare", unshare_shim),
    ("/usr/local/bin/mount", mount_shim),
    ("/usr/local/bin/umount", umount_shim),
):
    p = Path(bpath)
    p.write_text(content, encoding="utf-8")
    p.chmod(0o755)

node_bin = Path("/opt/node/bin")
if node_bin.is_dir():
    for nb in node_bin.iterdir():
        dst = Path("/usr/local/bin") / nb.name
        if not dst.exists():
            try:
                dst.symlink_to(nb)
            except OSError:
                pass

if Path("/usr/bin/pip3").exists():
    pip_shim = (
        "#!/usr/bin/python3\n"
        "import os, pathlib, shutil, subprocess, sys\n"
        "os.environ.setdefault('PIP_BREAK_SYSTEM_PACKAGES', '1')\n"
        "args = sys.argv[1:]\n"
        "dp = pathlib.Path('/usr/lib/python3/dist-packages')\n"
        "if dp.is_dir() and os.geteuid() == 0:\n"
        "    for meta in list(dp.glob('*.dist-info')) + list(dp.glob('*.egg-info')):\n"
        "        if not meta.is_dir():\n"
        "            continue\n"
        "        tl = meta / 'top_level.txt'\n"
        "        mods = [x.strip() for x in tl.read_text(errors='ignore').splitlines() if x.strip()] if tl.is_file() else [meta.name.split('-', 1)[0]]\n"
        "        if mods and all(not (dp / m).exists() and not (dp / (m + '.py')).exists() for m in mods):\n"
        "            shutil.rmtree(meta, ignore_errors=True)\n"
        "rc = subprocess.call(['/usr/bin/pip3', *args])\n"
        "if rc == 0 and args and args[0] == 'uninstall' and os.geteuid() == 0:\n"
        "    for sp in pathlib.Path('/usr/local/lib').glob('python*/dist-packages'):\n"
        "        for tok in args[1:]:\n"
        "            if tok.startswith('-'):\n"
        "                continue\n"
        "            pkg = tok.split('=', 1)[0].split('<', 1)[0].split('>', 1)[0].strip().replace('-', '_')\n"
        "            if pkg and (sp / pkg).is_dir() and not list(sp.glob(f'{pkg}-*.dist-info')):\n"
        "                shutil.rmtree(sp / pkg, ignore_errors=True)\n"
        "sys.exit(rc)\n"
    )
    for pip_name in ("pip", "pip3"):
        p_dst = Path("/usr/local/bin") / pip_name
        p_dst.write_text(pip_shim, encoding="utf-8")
        os.chmod(p_dst, 0o755)
'''


def install_unprivileged_container_shims(container_name: str) -> None:
    """Install fallback `/usr/local/bin/{unshare,mount,umount}` wrappers when container lacks CAP_SYS_ADMIN."""
    subprocess.run(
        ["docker", "exec", "-u", "0", container_name, "/usr/bin/python3", "-c", _UNPRIVILEGED_NAMESPACE_SHIMS_PY],
        capture_output=True,
        check=False,
        timeout=30,
    )


def _to_json_compatible(val: Any) -> Any:
    if isinstance(val, (str, int, float, bool)) or val is None:
        return val
    if isinstance(val, Path):
        return str(val)
    if isinstance(val, (list, tuple, set)):
        return [_to_json_compatible(x) for x in val]
    if isinstance(val, dict):
        return {str(k): _to_json_compatible(v) for k, v in val.items() if isinstance(k, (str, int, float, bool))}
    raise TypeError(f"Non-JSON type: {type(val).__name__}")


class ContainerSetupProxy:
    """Executes official `Task_XXX.setup(setup_controller)` against an AgentOS container."""

    def __init__(self, container_name: str, cache_dir: Path, assets_root: Path = V2_ASSETS_ROOT):
        self.container_name = container_name
        self.cache_dir = str(cache_dir)
        self.assets_root = Path(assets_root)
        self.os_type = "Ubuntu"
        self.vm_platform = "Linux"
        self.vm_machine = "x86_64"
        self.client_password = "osworld-public-evaluation"
        self.vm_ip = "127.0.0.1"
        self.server_port = 5000
        self.chromium_port = 9222
        self.vlc_port = 8080
        self.use_proxy = False
        self.screen_width = 1920
        self.screen_height = 1080
        self.http_server = "http://127.0.0.1:5000"
        self.http_server_setup_root = "http://127.0.0.1:5000/setup"
        self.staged_inputs: list[dict[str, Any]] = []
        self.executed_commands: list[dict[str, Any]] = []
        self.skipped_gui_steps: list[dict[str, Any]] = []
        self.unsupported_setup_steps: list[dict[str, Any]] = []
        self.opened_urls: list[str] = []
        self._tabs_already_opened = False
        self._http_srv: ThreadingHTTPServer | None = None
        self._cdp_srv: socket.socket | None = None
        self._stop_cdp = threading.Event()

    def reset_cache_dir(self, cache_dir: str | Path) -> None:
        self.cache_dir = str(cache_dir)

    def ensure_ready(self, use_proxy: bool = False) -> bool:
        return True

    def get_vm_platform(self) -> str:
        return "Linux"

    def disable_remote_desktop(self) -> None:
        return None

    def stop_recording_processes(self) -> None:
        return None

    def _replace_placeholders(self, command: list[str] | str) -> list[str] | str:
        repl = {
            "{CLIENT_PASSWORD}": self.client_password,
            "{SCREEN_WIDTH}": str(self.screen_width),
            "{SCREEN_HEIGHT}": str(self.screen_height),
            "{SCREEN_WIDTH_HALF}": str(self.screen_width // 2),
            "{SCREEN_HEIGHT_HALF}": str(self.screen_height // 2),
        }
        if isinstance(command, str):
            out = command
            for k, v in repl.items():
                out = out.replace(k, v)
            return out
        res_list: list[str] = []
        for item in command:
            s = str(item)
            for k, v in repl.items():
                s = s.replace(k, v)
            res_list.append(s)
        return res_list

    def start_bridges(self) -> None:
        """Start ephemeral host HTTP setup endpoint (`server_port`) and live CDP bridge (`chromium_port`)."""
        outer = self

        class _SetupHTTPHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def _send_bytes(self, code: int, raw: bytes, content_type: str = "text/plain; charset=utf-8") -> None:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                self._send_bytes(code, json.dumps(payload).encode("utf-8"), "application/json")

            def do_GET(self):
                if self.path.startswith("/platform"):
                    self._send_bytes(200, b"Linux")
                elif self.path.startswith("/terminal"):
                    self._send_json(200, {"output": "", "status": "success"})
                else:
                    self._send_json(200, {"status": "ok"})

            def do_POST(self):
                clen = int(self.headers.get("Content-Length", 0) or 0)
                ctype = self.headers.get("Content-Type", "") or ""
                body = self.rfile.read(clen) if clen > 0 else b"{}"
                if self.path == "/setup/upload" and "multipart/form-data" in ctype:
                    import email
                    import tempfile as _tf
                    msg = email.message_from_bytes(f"Content-Type: {ctype}\r\n\r\n".encode("utf-8") + body)
                    fpath = None
                    fbytes = None
                    for part in msg.walk():
                        if part.get_content_maintype() == "multipart":
                            continue
                        pname = part.get_param("name", header="content-disposition")
                        pdata = part.get_payload(decode=True) or b""
                        if pname == "file_path":
                            fpath = pdata.decode("utf-8", errors="replace")
                        elif pname == "file_data":
                            fbytes = pdata
                    if fpath and fbytes is not None:
                        with _tf.NamedTemporaryFile(delete=False) as tf_up:
                            tf_up.write(fbytes)
                            tmp_src = Path(tf_up.name)
                        try:
                            outer._exec_in_container(["/bin/mkdir", "-p", str(Path(fpath).parent)])
                            outer._docker(["docker", "cp", str(tmp_src), f"{outer.container_name}:{fpath}"])
                        finally:
                            tmp_src.unlink(missing_ok=True)
                        self._send_bytes(200, f"File Uploaded: {len(fbytes)} bytes".encode("utf-8"))
                        return
                try:
                    data = json.loads(body.decode("utf-8", errors="replace")) if body else {}
                except Exception:
                    data = {}
                if self.path in {"/setup/execute_with_verification", "/execute_with_verification"}:
                    raw_cmd = data.get("command") or ""
                    kw = {k: v for k, v in data.items() if k not in {"command", "check"}}
                    res = outer._execute_with_verification_setup(raw_cmd, **kw, check=False)
                    self._send_json(200, res)
                elif self.path in {"/setup/execute", "/execute"}:
                    raw_cmd = data.get("command") or ""
                    cmd = outer._replace_placeholders(raw_cmd)
                    shell = bool(data.get("shell", False))
                    req_timeout = max(int(data.get("timeout") or 300), 30)
                    cmd_s = cmd if isinstance(cmd, str) else " ".join(str(x) for x in cmd)
                    if "xhost" in cmd_s:
                        self._send_json(200, {"status": "success", "output": "access control disabled, clients can connect from any host\n", "error": "", "returncode": 0})
                        return
                    if shell or isinstance(cmd, str):
                        res = outer._exec_in_container(["/bin/bash", "-lc", cmd if isinstance(cmd, str) else cmd_s], timeout=req_timeout)
                    else:
                        res = outer._exec_in_container([str(x) for x in cmd], timeout=req_timeout)
                    self._send_json(200, {"status": "success", "output": res.stdout, "error": res.stderr, "returncode": res.returncode})
                elif self.path == "/screen_size":
                    self._send_json(200, {"width": outer.screen_width, "height": outer.screen_height})
                elif self.path == "/setup/launch":
                    outer._launch_setup(data.get("command") or "", shell=bool(data.get("shell", False)))
                    self._send_json(200, {"status": "success"})
                elif self.path == "/setup/download_file":
                    url = data.get("url")
                    fpath = data.get("path")
                    if url and fpath:
                        outer._download_setup([{"url": str(url), "path": str(fpath)}])
                    self._send_json(200, {"status": "success"})
                elif self.path == "/setup/change_wallpaper":
                    outer._change_wallpaper_setup(str(data.get("path") or ""))
                    self._send_json(200, {"status": "success"})
                else:
                    self._send_json(200, {"status": "success"})

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _SetupHTTPHandler)
        self._http_srv = srv
        self.server_port = int(srv.server_address[1])
        self.http_server = f"http://127.0.0.1:{self.server_port}"
        self.http_server_setup_root = f"{self.http_server}/setup"
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        # Start container browserd + socat 19222->9222 and host TCP relay on ephemeral chromium_port
        subprocess.run(
            ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", self.container_name, "/usr/local/bin/os", "mut", "web://active", '{"op":"open","url":"about:blank"}'],
            capture_output=True, check=False, timeout=25,
        )
        subprocess.run(
            ["docker", "exec", "-d", "-u", "0", self.container_name, "/bin/sh", "-c", "socat TCP-LISTEN:19222,fork,reuseaddr TCP:127.0.0.1:9222 >/dev/null 2>&1"],
            capture_output=True, check=False, timeout=10,
        )
        ip_res = self._docker(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", self.container_name], timeout=10)
        container_ip = ip_res.stdout.strip()
        if container_ip:
            cdp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            cdp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            cdp_sock.bind(("127.0.0.1", 0))
            cdp_sock.listen(32)
            cdp_sock.settimeout(0.5)
            self._cdp_srv = cdp_sock
            self.chromium_port = int(cdp_sock.getsockname()[1])

            def _pipe_pair(a: socket.socket, b: socket.socket) -> None:
                try:
                    while not self._stop_cdp.is_set():
                        r, _, _ = select.select([a, b], [], [], 1.0)
                        if not r:
                            continue
                        for s in r:
                            chunk = s.recv(65536)
                            if not chunk:
                                return
                            (b if s is a else a).sendall(chunk)
                except OSError:
                    pass
                finally:
                    for s in (a, b):
                        try:
                            s.close()
                        except OSError:
                            pass

            def _cdp_accept() -> None:
                while not self._stop_cdp.is_set():
                    try:
                        cli, _ = cdp_sock.accept()
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    try:
                        up = socket.create_connection((container_ip, 19222), timeout=5.0)
                    except OSError:
                        cli.close()
                        continue
                    threading.Thread(target=_pipe_pair, args=(cli, up), daemon=True).start()

            threading.Thread(target=_cdp_accept, daemon=True).start()

    def close(self) -> None:
        self._stop_cdp.set()
        if self._cdp_srv is not None:
            try:
                self._cdp_srv.close()
            except OSError:
                pass
            self._cdp_srv = None
        if self._http_srv is not None:
            try:
                self._http_srv.shutdown()
                self._http_srv.server_close()
            except Exception:
                pass
            self._http_srv = None
        subprocess.run(
            ["docker", "exec", "-u", "0", self.container_name, "/bin/sh", "-c", "pkill -f 'TCP-LISTEN:19222' 2>/dev/null || true"],
            capture_output=True, check=False, timeout=10,
        )

    def _docker(self, argv: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
        return subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=timeout,
            check=False,
        )

    def _exec_in_container(self, argv: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
        return self._docker(
            [
                "docker", "exec", "-u", "0",
                "-e", "HOME=/home/user",
                "-e", "USER=user",
                "-e", "LOGNAME=user",
                "-e", "DISPLAY=:99",
                "-e", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock",
                "-e", "PIP_BREAK_SYSTEM_PACKAGES=1",
                "-e", "PATH=/opt/node/bin:/usr/local/bin:/usr/bin:/bin",
                self.container_name, *argv,
            ],
            timeout=timeout,
        )

    def _resolve_asset(self, url_or_path: str) -> Path:
        from urllib.parse import unquote
        raw = str(url_or_path)
        if raw.startswith("file://"):
            raw = raw[len("file://"):]
        for variant in (raw, unquote(raw)):
            cand = Path(variant)
            if cand.is_absolute() and cand.exists():
                return cand
            rel = self.assets_root / variant
            if rel.exists():
                return rel
            for marker in ("/resolve/main/", "/resolve/"):
                if marker in variant:
                    tail = variant.split(marker, 1)[1]
                    if "/" in tail and len(tail.split("/", 1)[0]) == 40:
                        tail = tail.split("/", 1)[1]
                    for t_var in (tail, unquote(tail)):
                        cand_hf = self.assets_root / t_var
                        if cand_hf.exists():
                            return cand_hf
        raise FileNotFoundError(f"Asset not found in local locked snapshot: {url_or_path}")

    def download(self, files: list[dict[str, str]]) -> None:
        self._download_setup(files)

    def _download_setup(self, files: list[dict[str, str]]) -> None:
        for item in files:
            src = self._resolve_asset(item["url"])
            guest_path = str(item["path"])
            parent = str(Path(guest_path).parent)
            self._exec_in_container(["/bin/mkdir", "-p", parent])
            cp_res = self._docker(["docker", "cp", str(src), f"{self.container_name}:{guest_path}"])
            if cp_res.returncode != 0:
                raise RuntimeError(f"docker cp failed for {guest_path}: {cp_res.stderr}")
            self.staged_inputs.append({
                "guest_path": guest_path,
                "sha256": sha256_file(src),
                "bytes": src.stat().st_size,
            })

    def upload_file(self, files: list[dict[str, str]]) -> None:
        self._upload_file_setup(files)

    def _upload_file_setup(self, files: list[dict[str, str]]) -> None:
        for item in files:
            src = self._resolve_asset(item["local_path"])
            guest_path = str(item["path"])
            parent = str(Path(guest_path).parent)
            self._exec_in_container(["/bin/mkdir", "-p", parent])
            cp_res = self._docker(["docker", "cp", str(src), f"{self.container_name}:{guest_path}"])
            if cp_res.returncode != 0:
                raise RuntimeError(f"docker cp failed for {guest_path}: {cp_res.stderr}")
            self.staged_inputs.append({
                "guest_path": guest_path,
                "sha256": sha256_file(src),
                "bytes": src.stat().st_size,
            })

    def execute(self, command: list[str] | str = "", shell: bool = False, **kwargs) -> dict[str, Any]:
        if not command and "cmd" in kwargs:
            command = kwargs.pop("cmd")
        if not command:
            return {"status": "success", "output": "", "error": "", "returncode": 0}
        return self._execute_setup(command, shell=shell, **kwargs)

    def _execute_setup(self, command: list[str] | str, shell: bool = False, **kwargs) -> dict[str, Any]:
        command = self._replace_placeholders(command)
        cmd_str = command if isinstance(command, str) else " ".join(str(x) for x in command)
        if "timedatectl set-timezone " in cmd_str:
            tz = cmd_str.split("timedatectl set-timezone ", 1)[1].strip().split()[0].strip("'\"")
            res = self._exec_in_container(["/bin/bash", "-lc", f"ln -sfn /usr/share/zoneinfo/{tz} /etc/localtime && echo '{tz}' > /etc/timezone"])
            self.executed_commands.append({"command": command, "returncode": res.returncode, "timezone": tz})
            return {"status": "success", "output": res.stdout, "error": res.stderr, "returncode": res.returncode}
        if "timedatectl set-time " in cmd_str:
            tval = cmd_str.split("timedatectl set-time ", 1)[1].strip().strip("'\"")
            res = self._exec_in_container(["/bin/bash", "-lc", f"mkdir -p /etc/agentos && echo {tval!r} > /etc/agentos/simulated_time.txt"])
            self.executed_commands.append({"command": command, "returncode": res.returncode, "simulated_time": tval})
            return {"status": "success", "output": res.stdout, "error": res.stderr, "returncode": res.returncode}
        is_direct_xdotool = (
            "xdotool" in cmd_str
            and "command -v xdotool" not in cmd_str
            and "which xdotool" not in cmd_str
            and "apt-get" not in cmd_str
        )
        if is_direct_xdotool or any(tok in cmd_str for tok in ("timedatectl", "pyautogui", "wmctrl", "killall -HUP evolution", "xhost")):
            self.skipped_gui_steps.append({"type": "execute", "command": command})
            return {"status": "success", "output": "", "error": "", "returncode": 0}
        if "apt-get install" in cmd_str and "freecad" in cmd_str:
            self.skipped_gui_steps.append({"type": "execute_freecad_apt_handled_offline", "command": command})
            return {"status": "success", "output": "", "error": "", "returncode": 0}
        if "offline.zip" in cmd_str and "install.py" in cmd_str:
            import re as _re
            m_zip = _re.search(r"(/[^\s'\"]+offline\.zip)", cmd_str)
            if m_zip:
                zpath = m_zip.group(1)
                offline_sh = (
                    f"set -e; rm -rf /tmp/_offline_bundle && mkdir -p /tmp/_offline_bundle && "
                    f"unzip -q {zpath!r} -d /tmp/_offline_bundle && "
                    f"for d in /tmp/_offline_bundle/debs/*.deb; do [ -f \"$d\" ] && dpkg-deb -x \"$d\" /; done && "
                    f"ldconfig && rm -rf /tmp/_offline_bundle"
                )
                res = self._exec_in_container(["/bin/bash", "-lc", offline_sh], timeout=600)
                self.executed_commands.append({"command": command, "returncode": res.returncode, "offline_bundle": zpath})
                if kwargs.get("check") and res.returncode != 0:
                    raise RuntimeError(f"Offline bundle extract failed (rc={res.returncode}): {res.stderr[-500:]}")
                return {"status": "success" if res.returncode == 0 else "error", "output": res.stdout, "error": res.stderr, "returncode": res.returncode}
        if isinstance(command, list) and command and Path(command[0]).name in GUI_NOOP_BINARIES:
            self.skipped_gui_steps.append({"type": "execute_gui_app", "command": command})
            return {"status": "success", "output": "", "error": "", "returncode": 0}
        if isinstance(command, list) and len(command) >= 3 and command[0] == "unzip":
            # Parse `unzip [-o] [-j] <zip> [members...] [-d <dest>] [-x excluded...]`
            args_list = [str(x) for x in command[1:]]
            zip_src = next((x for x in args_list if x.endswith(".zip")), None)
            if "-d" in args_list and zip_src:
                d_idx = args_list.index("-d")
                zip_dst = args_list[d_idx + 1]
                excl_idx = args_list.index("-x") if "-x" in args_list else len(args_list)
                excluded = args_list[excl_idx + 1:] if "-x" in args_list else []
                py_unzip = (
                    "import fnmatch, zipfile, pathlib; "
                    f"zf=zipfile.ZipFile({zip_src!r}); "
                    f"dst=pathlib.Path({zip_dst!r}); dst.mkdir(parents=True, exist_ok=True); "
                    f"excl={excluded!r}; "
                    "[zf.extract(m, dst) for m in zf.namelist() "
                    "if not m.startswith('__MACOSX/') and not any(fnmatch.fnmatch(m, p) or fnmatch.fnmatch(pathlib.Path(m).name, p) for p in excl)]"
                )
                res = self._exec_in_container(["/usr/bin/python3", "-c", py_unzip])
                self.executed_commands.append({"command": command, "returncode": res.returncode, "stderr": res.stderr[:500] if res.returncode else ""})
                return {"status": "success", "output": res.stdout, "error": res.stderr, "returncode": res.returncode}
        if "gio trash " in cmd_str:
            pattern = cmd_str.split("gio trash ", 1)[1].strip()
            trash_cmd = f"mkdir -p /home/user/.local/share/Trash/files /root/.local/share/Trash/files && cp -af {pattern} /root/.local/share/Trash/files/ 2>/dev/null || true && mv -f {pattern} /home/user/.local/share/Trash/files/"
            res = self._exec_in_container(["/bin/bash", "-lc", trash_cmd])
            self.executed_commands.append({"command": command, "returncode": res.returncode, "stderr": res.stderr[:500] if res.returncode else ""})
            return {"status": "success", "output": res.stdout, "error": res.stderr, "returncode": res.returncode}

        exec_timeout = int(kwargs.get("timeout") or 300)
        if shell or isinstance(command, str):
            text = command if isinstance(command, str) else " ".join(str(x) for x in command)
            res = self._exec_in_container(["/bin/bash", "-lc", text], timeout=exec_timeout)
        else:
            res = self._exec_in_container([str(x) for x in command], timeout=exec_timeout)
        if kwargs.get("stdout"):
            Path(self.cache_dir, str(kwargs["stdout"])).write_text(res.stdout, encoding="utf-8")
        if kwargs.get("stderr"):
            Path(self.cache_dir, str(kwargs["stderr"])).write_text(res.stderr, encoding="utf-8")
        self.executed_commands.append({
            "command": command,
            "returncode": res.returncode,
            "stderr": res.stderr[:500] if res.returncode else "",
        })
        if kwargs.get("check") and res.returncode != 0:
            raise RuntimeError(f"Setup command failed (rc={res.returncode}): {res.stderr[-1000:] or res.stdout[-1000:]}")
        return {"status": "success" if res.returncode == 0 else "error", "output": res.stdout, "error": res.stderr, "returncode": res.returncode}

    def execute_with_verification(self, command: list[str] | str, **kwargs) -> dict[str, Any]:
        return self._execute_with_verification_setup(command, **kwargs)

    def _execute_with_verification_setup(self, command: list[str] | str, **kwargs) -> dict[str, Any]:
        import time as _real_time
        verification = kwargs.get("verification") or {}
        max_wait = max(float(kwargs.get("max_wait_time") or 30.0), 60.0)
        interval = max(min(float(kwargs.get("check_interval") or 1.5), 3.0), 0.5)
        want_check = bool(kwargs.get("check", False))
        clean_kw = {
            k: v for k, v in kwargs.items()
            if k not in {"verification", "max_wait_time", "check_interval", "check"}
        }
        clean_kw["check"] = False
        deadline = _real_time.monotonic() + max_wait
        last_res: dict[str, Any] = {"status": "error", "output": "", "error": "not run", "returncode": 1}
        while True:
            last_res = self._execute_setup(command, **clean_kw)
            ok = last_res.get("returncode") == int(verification.get("success_returncode", 0))
            if ok and isinstance(verification, dict):
                exp_out = verification.get("expected_output")
                if exp_out is not None and str(exp_out) not in str(last_res.get("output") or ""):
                    ok = False
                if verification.get("not_empty") and not str(last_res.get("output") or "").strip():
                    ok = False
            if ok:
                return last_res
            if _real_time.monotonic() >= deadline:
                break
            time.sleep(interval)
        if want_check and last_res.get("returncode") != 0:
            err_tail = str(last_res.get("error") or last_res.get("output") or "")[-1000:]
            raise RuntimeError(f"Setup command failed after {max_wait:.0f}s verification (rc={last_res.get('returncode')}): {err_tail}")
        return last_res

    def launch(self, command: list[str] | str, shell: bool = False, **kwargs) -> None:
        self._launch_setup(command, shell=shell, **kwargs)

    def _launch_setup(self, command: list[str] | str, shell: bool = False, **kwargs) -> None:
        import shlex as _shlex
        command = self._replace_placeholders(command)
        if isinstance(command, str):
            raw_tokens = command.strip().split()
        else:
            raw_tokens = [str(x) for x in command if str(x)]
        # Strip leading KEY=VAL environment assignments when inspecting binary name
        idx = 0
        while idx < len(raw_tokens) and "=" in raw_tokens[idx] and not raw_tokens[idx].startswith("-"):
            idx += 1
        prog = Path(raw_tokens[idx]).name if idx < len(raw_tokens) else ""
        if prog in GUI_NOOP_BINARIES or prog == "socat" or not raw_tokens:
            self.skipped_gui_steps.append({"type": "launch", "command": command})
            return
        if isinstance(command, str):
            bg_cmd = command
        elif len(command) >= 3 and Path(str(command[0])).name in {"bash", "sh"} and str(command[1]) in {"-c", "-lc"}:
            bg_cmd = str(command[2])
        elif shell:
            bg_cmd = " ".join(str(x) for x in command)
        else:
            bg_cmd = _shlex.join([str(x) for x in command])
        subprocess.run(
            [
                "docker", "exec", "-d",
                "-w", "/home/user",
                "-e", "HOME=/home/user",
                "-e", "USER=user",
                "-e", "DISPLAY=:99",
                "-e", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/agentos/dbus.sock",
                "-e", "PATH=/opt/node/bin:/usr/local/bin:/usr/bin:/bin",
                self.container_name,
                "/bin/bash", "-lc", bg_cmd,
            ],
            stdin=subprocess.DEVNULL,
            check=False,
            timeout=30,
        )
        self.executed_commands.append({"command": command, "background": True})

    def _open_setup(self, *args, **kwargs) -> None:
        self.skipped_gui_steps.append({"type": "open", "args": args, **kwargs})

    def _activate_window_setup(self, *args, **kwargs) -> None:
        self.skipped_gui_steps.append({"type": "activate_window", "args": args, **kwargs})

    def _close_window_setup(self, *args, **kwargs) -> None:
        self.skipped_gui_steps.append({"type": "close_window", "args": args, **kwargs})

    def _change_wallpaper_setup(self, path: str = "", *args, **kwargs) -> None:
        if path:
            self._exec_in_container(["/bin/bash", "-lc", f"mkdir -p /etc/agentos && printf '%s\\n' {path!r} > /etc/agentos/wallpaper_path.txt"])
        self.skipped_gui_steps.append({"type": "change_wallpaper", "path": path})

    def _chrome_open_tabs_setup(self, urls_to_open: list[str] = (), *args, **kwargs) -> None:
        urls = [str(u) for u in urls_to_open]
        base_idx = len(self.opened_urls)
        self.opened_urls.extend(urls)
        for offset, u in enumerate(urls[:8]):
            open_payload = json.dumps({"op": "open", "url": u, "new_tab": (base_idx + offset) > 0})
            try:
                subprocess.run(
                    ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", self.container_name, "/usr/local/bin/os", "mut", "web://active", open_payload],
                    capture_output=True, check=False, timeout=30,
                )
                self._tabs_already_opened = True
            except subprocess.TimeoutExpired:
                pass

    def _sleep_setup(self, seconds: float = 1.0, *args, **kwargs) -> None:
        self.skipped_gui_steps.append({"type": "sleep", "seconds": seconds})

    def setup(self, config: list[dict[str, Any]], use_proxy: bool = False) -> bool:
        for cfg in config:
            ctype = cfg.get("type")
            fn = getattr(self, f"_{ctype}_setup", None) if ctype else None
            if fn:
                fn(**cfg.get("parameters", {}))
            else:
                self.unsupported_setup_steps.append({"type": ctype, "keys": sorted(cfg.get("parameters", {}).keys())})
        return not self.unsupported_setup_steps


def is_public_web_session_file(filename: str) -> bool:
    """Allowlist public web session/cookie manifests copied to Actor; never expose task_instance_state.json."""
    if filename == "task_instance_state.json":
        return False
    return (
        filename == "agentos_opened_urls.json"
        or filename == "state_cookie.json"
        or filename.endswith("_cookie.json")
        or filename.endswith("_cookies.json")
        or filename.endswith("_session.json")
        or filename.endswith("_sessions.json")
    )


def _execute_native_v2_setup_worker(
    tid: str,
    container_name: str,
    cache_dir_str: str,
    tasks_dir_str: str,
    assets_root_str: str,
) -> dict[str, Any]:
    """Run `Task_XXX.setup(proxy, use_proxy=False)` natively (invoked under `V2_VENV_PYTHON` when available)."""
    cache_dir = Path(cache_dir_str)
    tasks_dir = Path(tasks_dir_str)
    assets_root = Path(assets_root_str)
    cache_dir.mkdir(parents=True, exist_ok=True)
    proxy = ContainerSetupProxy(container_name=container_name, cache_dir=cache_dir, assets_root=assets_root)

    import socket as _socket
    _orig_getaddrinfo = _socket.getaddrinfo
    def _osworld_test_getaddrinfo(host, port, *args, **kwargs):
        if isinstance(host, str) and host.endswith(".osworld.test"):
            return _orig_getaddrinfo("127.0.0.1", port, *args, **kwargs)
        return _orig_getaddrinfo(host, port, *args, **kwargs)
    _socket.getaddrinfo = _osworld_test_getaddrinfo

    os.environ["OSWORLD_FILE_BASE_URL"] = str(assets_root)
    os.environ["WEBSITE_HOST_SUFFIX"] = "osworld.test:3000"
    if JUDGE_PY312_DIR.is_dir() and str(JUDGE_PY312_DIR) not in sys.path:
        sys.path.insert(0, str(JUDGE_PY312_DIR))
    if str(V2_CODE_ROOT) not in sys.path:
        sys.path.insert(0, str(V2_CODE_ROOT))
    if "dotenv" not in sys.modules:
        try:
            import dotenv as _dotenv_mod  # noqa: F401
        except ImportError:
            import types as _types
            _d = _types.ModuleType("dotenv")
            _d.load_dotenv = lambda *a, **kw: False
            sys.modules["dotenv"] = _d

    # Avoid importing heavy metric models (`torch`/`easyocr`) via package `__init__.py` when only `setup()` runs,
    # while still allowing explicit submodule imports (`from desktop_env.evaluators.getters.chrome import ...`)
    # and exposing common top-level getter re-exports.
    import types
    if "desktop_env.evaluators.getters" not in sys.modules:
        g_mod = types.ModuleType("desktop_env.evaluators.getters")
        g_mod.__path__ = [str(V2_CODE_ROOT / "desktop_env/evaluators/getters")]
        sys.modules["desktop_env.evaluators.getters"] = g_mod
        from desktop_env.evaluators.getters.file import get_cloud_file, get_vm_file, get_cache_file
        from desktop_env.evaluators.getters.state import get_state_with_cookie, get_state_file_with_cookie
        from desktop_env.evaluators.getters.general import get_vm_command_line
        g_mod.get_cloud_file = get_cloud_file
        g_mod.get_vm_file = get_vm_file
        g_mod.get_cache_file = get_cache_file
        g_mod.get_state_with_cookie = get_state_with_cookie
        g_mod.get_state_file_with_cookie = get_state_file_with_cookie
        g_mod.get_vm_command_line = get_vm_command_line

        def _lazy_getter_attr(name: str):
            for sub_p in sorted((V2_CODE_ROOT / "desktop_env/evaluators/getters").glob("*.py")):
                if sub_p.name == "__init__.py":
                    continue
                mod_n = f"desktop_env.evaluators.getters.{sub_p.stem}"
                sub_m = importlib.import_module(mod_n)
                if hasattr(sub_m, name):
                    val = getattr(sub_m, name)
                    setattr(g_mod, name, val)
                    return val
            raise AttributeError(f"module 'desktop_env.evaluators.getters' has no attribute {name!r}")

        g_mod.__getattr__ = _lazy_getter_attr

    if "desktop_env.evaluators.metrics" not in sys.modules:
        m_mod = types.ModuleType("desktop_env.evaluators.metrics")
        m_mod.__path__ = [str(V2_CODE_ROOT / "desktop_env/evaluators/metrics")]
        sys.modules["desktop_env.evaluators.metrics"] = m_mod

        def _lazy_metric_attr(name: str):
            for sub_p in sorted((V2_CODE_ROOT / "desktop_env/evaluators/metrics").glob("*.py")):
                if sub_p.name == "__init__.py":
                    continue
                mod_n = f"desktop_env.evaluators.metrics.{sub_p.stem}"
                sub_m = importlib.import_module(mod_n)
                if hasattr(sub_m, name):
                    val = getattr(sub_m, name)
                    setattr(m_mod, name, val)
                    return val
            raise AttributeError(f"module 'desktop_env.evaluators.metrics' has no attribute {name!r}")

        m_mod.__getattr__ = _lazy_metric_attr

    import time as _time
    orig_sleep = _time.sleep
    def _fast_setup_sleep(sec):
        if sec >= 30:
            deadline = _time.monotonic() + max(float(sec), 60.0)
            while _time.monotonic() < deadline:
                r = subprocess.run(
                    ["docker", "exec", container_name, "/usr/bin/python3", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:3000/', timeout=2).close()"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                )
                if r.returncode == 0:
                    return
                orig_sleep(1.5)
        else:
            orig_sleep(min(sec, 2.0))

    task_path = tasks_dir / f"task_{tid}.py"
    try:
        proxy.start_bridges()
        _time.sleep = _fast_setup_sleep
        spec = importlib.util.spec_from_file_location(f"osworld_v2_setup_{tid}", task_path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        task_cls = module.TASK_CLASS
        if hasattr(task_cls, "_grant_notification_permission"):
            task_cls._grant_notification_permission = staticmethod(lambda *a, **kw: None)
        task_instance = task_cls()
        baseline_dict = dict(task_instance)
        task_instance.setup(proxy, use_proxy=False)
        instance_state: dict[str, Any] = {}
        for k, v in getattr(task_instance, "__dict__", {}).items():
            if k == "_extra":
                continue
            try:
                instance_state[str(k)] = _to_json_compatible(v)
            except TypeError:
                continue
        for k, v in dict(task_instance).items():
            if k not in baseline_dict or baseline_dict[k] != v:
                try:
                    instance_state[str(k)] = _to_json_compatible(v)
                except TypeError:
                    continue
        if instance_state:
            (cache_dir / "task_instance_state.json").write_text(
                json.dumps(instance_state, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        return {
            "ok": True,
            "error": None,
            "instruction": str(getattr(task_instance, "instruction", "") or ""),
            "staged_inputs": proxy.staged_inputs,
            "executed_commands": proxy.executed_commands,
            "skipped_gui_steps": proxy.skipped_gui_steps,
            "unsupported_setup_steps": proxy.unsupported_setup_steps,
            "opened_urls": proxy.opened_urls,
            "tabs_already_opened": proxy._tabs_already_opened,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "instruction": "",
            "staged_inputs": proxy.staged_inputs,
            "executed_commands": proxy.executed_commands,
            "skipped_gui_steps": proxy.skipped_gui_steps,
            "unsupported_setup_steps": proxy.unsupported_setup_steps,
            "opened_urls": proxy.opened_urls,
            "tabs_already_opened": proxy._tabs_already_opened,
        }
    finally:
        _time.sleep = orig_sleep
        proxy.close()


def setup_task_in_container(
    task_id: str,
    container_name: str,
    work_dir: Path,
    tasks_dir: Path = V2_TASKS_DIR,
    assets_root: Path = V2_ASSETS_ROOT,
) -> dict[str, Any]:
    """Instantiate official `Task_XXX` using `.venv/bin/python` (Python 3.12) and execute `setup()`."""
    tid = f"{int(task_id):03d}" if task_id.isdigit() else task_id
    meta = load_v2_task_metadata(tid, tasks_dir=tasks_dir)
    if meta["gui_bound_blocker"]:
        raise RuntimeError(f"Task {tid} is GUI-bound: {meta['gui_bound_blocker']}")

    from adapters.osworld.adapter import _prepare_ubuntu_user_layout
    _prepare_ubuntu_user_layout(container_name)
    install_unprivileged_container_shims(container_name)

    # Install optional CAD/EDA package cache strictly based on declared related_apps metadata (no task-ID branching)
    rel_apps_lower = [str(a).lower() for a in meta.get("related_apps", [])]
    if "freecad" in rel_apps_lower and FREECAD_DEBS_DIR.exists():
        subprocess.run(
            [
                "docker", "exec", container_name, "/bin/bash", "-lc",
                "dpkg -i /opt/freecad-debs/*.deb >/dev/null 2>&1 || true",
            ],
            stdin=subprocess.DEVNULL,
            check=False,
            timeout=180,
        )
    kicad_jammy_dir = ROOT / "data/cache/kicad-jammy-libs"
    kicad_deps_dir = ROOT / "data/cache/kicad-deps-debs"
    if "kicad" in rel_apps_lower and kicad_jammy_dir.is_dir():
        kicad_prep = (
            "mkdir -p /tmp/_kj && "
            "for d in /opt/kicad-jammy-libs/*.deb /opt/kicad-deps-debs/libpcre3_*.deb /opt/kicad-deps-debs/libpcre2-32-0_*.deb "
            "/opt/kicad-deps-debs/libnotify4_*.deb /opt/kicad-deps-debs/libwebkit2gtk-4.0-37_*.deb "
            "/opt/kicad-deps-debs/libjavascriptcoregtk-4.0-18_*.deb /opt/kicad-deps-debs/libsoup2.4-1_*.deb "
            "/opt/kicad-deps-debs/libgraphene-1.0-0_*.deb; do "
            "  [ -f \"$d\" ] && dpkg-deb -x \"$d\" /tmp/_kj; "
            "done && "
            "cp -an /tmp/_kj/usr/lib/x86_64-linux-gnu/*.so* /usr/lib/x86_64-linux-gnu/ 2>/dev/null || true && "
            "cp -an /tmp/_kj/lib/x86_64-linux-gnu/*.so* /usr/lib/x86_64-linux-gnu/ 2>/dev/null || true && "
            "cp -af /tmp/_kj/usr/lib/python3.10 /usr/lib/ 2>/dev/null || true && "
            "rm -rf /tmp/_kj && ldconfig"
        )
        subprocess.run(
            ["docker", "exec", "-u", "0", container_name, "/bin/bash", "-lc", kicad_prep],
            stdin=subprocess.DEVNULL,
            check=False,
            timeout=180,
        )

    cache_dir = work_dir / f"cache_{tid}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    proxy = ContainerSetupProxy(container_name=container_name, cache_dir=cache_dir, assets_root=assets_root)
    task_path = tasks_dir / f"task_{tid}.py"
    setup_execution_mode = "native"
    setup_fallback_error: str | None = None

    use_venv_subproc = V2_VENV_PYTHON.is_file() and Path(sys.executable).resolve() != V2_VENV_PYTHON.resolve()
    if use_venv_subproc:
        ipc_path = work_dir / f"_setup_ipc_{tid}.json"
        ipc_path.unlink(missing_ok=True)
        env_sub = dict(os.environ)
        env_sub["OSWORLD_FILE_BASE_URL"] = str(assets_root)
        env_sub["WEBSITE_HOST_SUFFIX"] = "osworld.test:3000"
        py_parts = [str(ROOT), str(ROOT / "src"), str(V2_CODE_ROOT)]
        if JUDGE_PY312_DIR.is_dir():
            py_parts.insert(0, str(JUDGE_PY312_DIR))
        if env_sub.get("PYTHONPATH"):
            py_parts.append(env_sub["PYTHONPATH"])
        env_sub["PYTHONPATH"] = ":".join(py_parts)
        worker_code = (
            "import json, pathlib, sys; "
            "from adapters.osworld_v2.adapter import _execute_native_v2_setup_worker; "
            "args = json.loads(sys.argv[1]); out_p = pathlib.Path(sys.argv[2]); "
            "res = _execute_native_v2_setup_worker(*args); "
            "out_p.write_text(json.dumps(res, ensure_ascii=False), encoding='utf-8')"
        )
        worker_args = [tid, container_name, str(cache_dir), str(tasks_dir), str(assets_root)]
        try:
            proc = subprocess.run(
                [str(V2_VENV_PYTHON), "-c", worker_code, json.dumps(worker_args), str(ipc_path)],
                stdin=subprocess.DEVNULL,
                text=True,
                capture_output=True,
                env=env_sub,
                timeout=2400,
                check=False,
            )
            if ipc_path.is_file():
                worker_res = json.loads(ipc_path.read_text(encoding="utf-8"))
            else:
                worker_res = {
                    "ok": False,
                    "error": f"Worker exited rc={proc.returncode}: {(proc.stderr or proc.stdout)[-1000:]}",
                }
        except Exception as exc:
            worker_res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            ipc_path.unlink(missing_ok=True)
    else:
        worker_res = _execute_native_v2_setup_worker(
            tid, container_name, str(cache_dir), str(tasks_dir), str(assets_root)
        )

    if worker_res.get("ok"):
        if worker_res.get("instruction"):
            meta["instruction"] = str(worker_res["instruction"])
        proxy.staged_inputs = list(worker_res.get("staged_inputs") or [])
        proxy.executed_commands = list(worker_res.get("executed_commands") or [])
        proxy.skipped_gui_steps = list(worker_res.get("skipped_gui_steps") or [])
        proxy.unsupported_setup_steps = list(worker_res.get("unsupported_setup_steps") or [])
        proxy.opened_urls = list(worker_res.get("opened_urls") or [])
        proxy._tabs_already_opened = bool(worker_res.get("tabs_already_opened"))
    else:
        # Record fallback explicitly so partial AST setups are never silently treated as native full setups
        setup_execution_mode = "ast_fallback"
        setup_fallback_error = str(worker_res.get("error") or "Unknown setup failure")
        proxy.staged_inputs = list(worker_res.get("staged_inputs") or [])
        proxy.executed_commands = list(worker_res.get("executed_commands") or [])
        proxy.skipped_gui_steps = list(worker_res.get("skipped_gui_steps") or [])
        proxy.unsupported_setup_steps = list(worker_res.get("unsupported_setup_steps") or [])
        proxy.opened_urls = list(worker_res.get("opened_urls") or [])
        proxy._tabs_already_opened = bool(worker_res.get("tabs_already_opened"))
        for method, (args, kwargs) in extract_setup_operations(task_path, assets_root=assets_root):
            fn = getattr(proxy, method, None)
            if fn is not None and all(x is not None for x in args):
                fn(*args, **kwargs)
            else:
                proxy.unsupported_setup_steps.append({"type": method, "args": str(args)[:200]})

    # Ensure all setup-created workspaces and staged files under /home/user are writable by Actor UID 1000
    subprocess.run(
        ["docker", "exec", "-u", "0", container_name, "/bin/chown", "-R", "1000:1000", "/home/user"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        timeout=60,
    )

    # Copy only allowlisted public web session/cookie manifests into the Actor container
    # and pre-configure AgentOS persistent browserd (`web://active`) with session cookies + initial tabs;
    # never copy task_instance_state.json or judge-private metadata.
    if proxy.opened_urls or (cache_dir / "state_cookie.json").is_file():
        if proxy.opened_urls:
            meta["start_url"] = proxy.opened_urls
            web_info_path = cache_dir / "agentos_opened_urls.json"
            web_info_path.write_text(json.dumps({"opened_urls": proxy.opened_urls}, indent=2) + "\n")
        subprocess.run(["docker", "exec", "-u", "0", container_name, "/bin/mkdir", "-p", "/home/user/.config/agentos"], check=False)
        for jfile in cache_dir.glob("*.json"):
            if is_public_web_session_file(jfile.name):
                subprocess.run(["docker", "cp", str(jfile), f"{container_name}:/home/user/.config/agentos/{jfile.name}"], check=False)
        subprocess.run(["docker", "exec", "-u", "0", container_name, "/bin/chown", "-R", "1000:1000", "/home/user/.config/agentos"], check=False)

        # Pre-inject cookies from state_cookie.json into browserd via CDP Network.setCookies
        cookie_manifest = cache_dir / "state_cookie.json"
        cdp_cookies: list[dict[str, Any]] = []
        if cookie_manifest.is_file():
            try:
                cdata = json.loads(cookie_manifest.read_text(encoding="utf-8"))
                for entry in cdata.get("entries") or []:
                    src_url = str(entry.get("source_url") or "")
                    cdict = entry.get("cookie_dict") or {}
                    if not cdict and entry.get("user_id_cookie"):
                        cdict = {"user_id": str(entry["user_id_cookie"])}
                    for ck_name, ck_val in cdict.items():
                        if src_url and ck_name:
                            cdp_cookies.append({"name": str(ck_name), "value": str(ck_val), "url": src_url, "path": "/"})
            except Exception:
                cdp_cookies = []
        if cdp_cookies:
            sess_payload = json.dumps({"op": "session", "cookies": cdp_cookies})
            subprocess.run(
                ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", container_name, "/usr/local/bin/os", "mut", "web://active", sess_payload],
                capture_output=True, check=False, timeout=25,
            )
        if not proxy._tabs_already_opened:
            for idx, u in enumerate(proxy.opened_urls[:8]):
                open_payload = json.dumps({"op": "open", "url": u, "new_tab": idx > 0})
                try:
                    subprocess.run(
                        ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", container_name, "/usr/local/bin/os", "mut", "web://active", open_payload],
                        capture_output=True, check=False, timeout=30,
                    )
                except subprocess.TimeoutExpired:
                    pass
        if len(proxy.opened_urls) > 1:
            try:
                subprocess.run(
                    ["docker", "exec", "-u", "1000", "-e", "HOME=/home/user", container_name, "/usr/local/bin/os", "mut", "web://active", '{"action":"switch_tab","tab_index":0}'],
                    capture_output=True, check=False, timeout=30,
                )
            except subprocess.TimeoutExpired:
                pass

    initial_state_digest = hashlib.sha256(
        json.dumps(
            {
                "task_id": tid,
                "task_sha256": meta["source"]["task_sha256"],
                "staged_inputs": proxy.staged_inputs,
                "executed_commands": proxy.executed_commands,
                "opened_urls": proxy.opened_urls,
                "setup_execution_mode": setup_execution_mode,
                "unsupported_setup_steps": proxy.unsupported_setup_steps,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()

    return {
        "task_id": tid,
        "task_sha256": meta["source"]["task_sha256"],
        "initial_state_sha256": initial_state_digest,
        "cache_dir": str(cache_dir),
        "staged_inputs": proxy.staged_inputs,
        "executed_commands": proxy.executed_commands,
        "skipped_gui_steps": proxy.skipped_gui_steps,
        "unsupported_setup_steps": proxy.unsupported_setup_steps,
        "setup_execution_mode": setup_execution_mode,
        "setup_fallback_error": setup_fallback_error,
        "opened_urls": proxy.opened_urls,
        "public_task": actor_view(meta),
    }
