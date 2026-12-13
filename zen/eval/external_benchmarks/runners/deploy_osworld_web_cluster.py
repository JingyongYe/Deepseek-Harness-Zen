#!/usr/bin/env python3
"""Rebuild and start the persistent OSWorld 2.0 self-hosted website cluster at `/var/lib/osworld-web-docker`.

Uses pure `docker build` + `docker run` against `/var/lib/osworld-web-docker/docker.sock`
(no `docker compose` CLI plugin required!), serves local cached `INTERFACINGLINUX-PODMIX-FREE-03.zip`
from `assets-host-only/task_050/` over localhost during build, starts all 24 website stacks on
`osworld_web` (`172.31.240.0/24`), restarts `osworld_web_proxy.py`, and verifies all 25 hosts.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
import yaml


REPO_BENCH = Path(__file__).resolve().parents[2]
WEBSITES_ROOT = REPO_BENCH / "data/upstream/osworld-v2.1-assets/websites"
ASSETS_HOST_ONLY = REPO_BENCH / "data/upstream/osworld-v2.1-assets/assets-host-only"
PROXY_SCRIPT = REPO_BENCH / "scripts/benchmarks/osworld_web_proxy.py"

OLD_ROOT = Path("/tmp/agenticos-osworld-web-docker")
NEW_ROOT = Path("/var/lib/osworld-web-docker")
NEW_SOCK = NEW_ROOT / "docker.sock"
SUBNET = "172.31.240.0/24"
BRIDGE_NAME = "aos2web0"
NETWORK_NAME = "osworld_web"
COLLAB_INTERNAL_NET = "aos2web_overleaf_collab_internal"

APP_DIRS = [
    "awsconsole_web",
    "budgetwise_web",
    "calendar_web",
    "careerlink_web",
    "cloudcrm_web",
    "dinogame_web",
    "eventix_web",
    "expenseflow_web",
    "formcraft_web",
    "glbviewer_web",
    "insurance_claim_web",
    "interfacinglinux_web",
    "mailhub_web",
    "reviewsphere_web",
    "slidepuzzle_web",
    "streamview_web",
    "teamchat_web",
    "travelhub_ad_web",
    "trippza_web",
    "vaultbank_web",
    "visaapplication_web",
    "wandb_web",
    "overleaf_collab_web",
    "overleaf_web",
]


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def dkr(*args: str, check: bool = True, timeout: int = 600) -> subprocess.CompletedProcess:
    cmd = ["docker", "-H", f"unix://{NEW_SOCK}", *args]
    return subprocess.run(cmd, check=check, text=True, capture_output=True, timeout=timeout)


def image_exists(tag: str) -> bool:
    return dkr("image", "inspect", tag, check=False).returncode == 0


def ensure_daemon_and_networks() -> None:
    (NEW_ROOT / "data").mkdir(parents=True, exist_ok=True)
    (NEW_ROOT / "exec").mkdir(parents=True, exist_ok=True)
    cfg_path = NEW_ROOT / "daemon.json"
    if not cfg_path.is_file():
        cfg_path.write_text(
            json.dumps(
                {
                    "live-restore": True,
                    "log-driver": "json-file",
                    "log-opts": {"max-size": "10m", "max-file": "3"},
                    "features": {"buildkit": False},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    if dkr("info", check=False).returncode != 0:
        if NEW_SOCK.exists():
            NEW_SOCK.unlink()
        log_file = (NEW_ROOT / "dockerd.log").open("ab")
        subprocess.Popen(
            [
                "/usr/bin/dockerd",
                f"--config-file={cfg_path}",
                f"--host=unix://{NEW_SOCK}",
                f"--data-root={NEW_ROOT / 'data'}",
                f"--exec-root={NEW_ROOT / 'exec'}",
                f"--pidfile={NEW_ROOT / 'dockerd.pid'}",
                "--storage-driver=overlay2",
                "--bridge=none",
                "--iptables=false",
                "--ip-masq=false",
            ],
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            if dkr("info", check=False).returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError(f"Timed out waiting for dockerd on {NEW_SOCK}")

    OLD_ROOT.mkdir(parents=True, exist_ok=True)
    compat_sock = OLD_ROOT / "docker.sock"
    if compat_sock.exists() or compat_sock.is_symlink():
        if not compat_sock.is_symlink() or os.readlink(compat_sock) != str(NEW_SOCK):
            compat_sock.unlink()
            os.symlink(str(NEW_SOCK), str(compat_sock))
    else:
        os.symlink(str(NEW_SOCK), str(compat_sock))

    if dkr("network", "inspect", NETWORK_NAME, check=False).returncode != 0:
        dkr(
            "network",
            "create",
            "--driver=bridge",
            f"--subnet={SUBNET}",
            "-o",
            f"com.docker.network.bridge.name={BRIDGE_NAME}",
            NETWORK_NAME,
        )
    if dkr("network", "inspect", COLLAB_INTERNAL_NET, check=False).returncode != 0:
        dkr("network", "create", "--driver=bridge", "--subnet=172.31.241.0/24", COLLAB_INTERNAL_NET)

    nat_check = subprocess.run(
        ["iptables", "-t", "nat", "-C", "POSTROUTING", "-s", SUBNET, "!", "-o", BRIDGE_NAME, "-j", "MASQUERADE"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if nat_check.returncode != 0:
        subprocess.run(
            ["iptables", "-t", "nat", "-A", "POSTROUTING", "-s", SUBNET, "!", "-o", BRIDGE_NAME, "-j", "MASQUERADE"],
            check=True,
        )


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _start_local_asset_server() -> tuple[ThreadingHTTPServer, int]:
    task50_dir = ASSETS_HOST_ONLY / "task_050"
    handler = partial(_QuietHandler, directory=str(task50_dir))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = int(srv.server_address[1])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def _parse_env_list_or_dict(raw_env: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(raw_env, dict):
        for k, v in raw_env.items():
            val = str(v)
            val = val.replace("${HOST_SUFFIX:-localhost}", "osworld.test:3000")
            out[str(k)] = val
    elif isinstance(raw_env, list):
        for item in raw_env:
            s = str(item)
            if "=" in s:
                k, v = s.split("=", 1)
                out[k] = v.replace("${HOST_SUFFIX:-localhost}", "osworld.test:3000")
    return out


def _start_container(
    *,
    cname: str,
    image: str,
    svc_alias: str,
    network: str,
    extra_networks: list[str] | None = None,
    env_map: dict[str, str] | None = None,
    volumes: list[str] | None = None,
    command: list[str] | None = None,
    entrypoint: list[str] | None = None,
    workdir: str | None = None,
    detach: bool = True,
) -> subprocess.CompletedProcess:
    dkr("rm", "-f", cname, check=False)
    args = ["run"]
    if detach:
        args.extend(["-d", "--restart", "unless-stopped"])
    else:
        args.append("--rm")
    args.extend(["--name", cname, "--network", network, "--network-alias", svc_alias])
    if workdir:
        args.extend(["-w", workdir])
    for k, v in (env_map or {}).items():
        args.extend(["-e", f"{k}={v}"])
    for vol in volumes or []:
        args.extend(["-v", vol])
    if entrypoint:
        args.extend(["--entrypoint", entrypoint[0]])
    args.append(image)
    if entrypoint and len(entrypoint) > 1:
        args.extend(entrypoint[1:])
    if command:
        args.extend(command)
    res = dkr(*args, check=False, timeout=300)
    if res.returncode == 0 and detach and extra_networks:
        for net in extra_networks:
            dkr("network", "connect", "--alias", svc_alias, net, cname, check=False)
    return res


def deploy_one_app(app_dir_name: str, asset_port: int) -> tuple[str, bool, str]:
    t0 = time.monotonic()
    app_dir = WEBSITES_ROOT / app_dir_name
    compose_file = app_dir / "web-compose.yml"
    proj_name = "aos2web-" + app_dir_name.replace("_", "-")
    data = yaml.safe_load(compose_file.read_text(encoding="utf-8"))
    services: dict[str, Any] = data.get("services") or {}

    env_build = os.environ.copy()
    env_build["DOCKER_HOST"] = f"unix://{NEW_SOCK}"
    env_build["DOCKER_BUILDKIT"] = "0"

    # 1. Build missing images
    svc_images: dict[str, str] = {}
    for svc_name, svc_cfg in services.items():
        if app_dir_name == "interfacinglinux_web":
            svc_images[svc_name] = "nginx:1.27-alpine"
            continue
        if svc_cfg.get("image") and not svc_cfg.get("build"):
            svc_images[svc_name] = str(svc_cfg["image"])
            continue
        img_tag = f"{proj_name}-{svc_name}:latest"
        svc_images[svc_name] = img_tag
        if image_exists(img_tag):
            continue
        build_cfg = svc_cfg["build"]
        if isinstance(build_cfg, str):
            ctx = (app_dir / build_cfg).resolve()
            dockerfile = ctx / "Dockerfile"
            build_args: dict[str, str] = {}
        else:
            ctx = (app_dir / build_cfg.get("context", ".")).resolve()
            dockerfile = ctx / build_cfg.get("dockerfile", "Dockerfile")
            raw_args = build_cfg.get("args") or {}
            build_args = dict(raw_args) if isinstance(raw_args, dict) else {}

        bcmd = ["docker", "-H", f"unix://{NEW_SOCK}", "build", "--network=host", "-t", img_tag, "-f", str(dockerfile)]
        for k, v in build_args.items():
            val = str(v)
            if "PODMIX_ZIP_SOURCE_URL" in k:
                val = ""
            bcmd.extend(["--build-arg", f"{k}={val}"])
        bcmd.append(str(ctx))
        res_b = subprocess.run(bcmd, env=env_build, cwd=str(app_dir), text=True, capture_output=True)
        if res_b.returncode != 0:
            return (app_dir_name, False, f"build {svc_name} failed: {res_b.stderr[-600:]}")

    # 2. Special multi-step orchestration for overleaf_web and overleaf_collab_web
    if app_dir_name == "overleaf_web":
        for sub in ("mongo", "redis", "app"):
            (NEW_ROOT / "volumes" / f"overleaf_{sub}").mkdir(parents=True, exist_ok=True)
        # Start mongo & redis
        m_cfg = services["overleaf_web_mongo"]
        r_m = _start_container(
            cname=f"{proj_name}-overleaf_web_mongo-1",
            image=svc_images["overleaf_web_mongo"],
            svc_alias="overleaf_web_mongo",
            network=NETWORK_NAME,
            volumes=[f"{NEW_ROOT / 'volumes/overleaf_mongo'}:/data/db"],
            command=[str(x) for x in m_cfg["command"]],
        )
        if r_m.returncode != 0:
            return (app_dir_name, False, f"mongo start failed: {r_m.stderr}")

        r_cfg = services["overleaf_web_redis"]
        r_r = _start_container(
            cname=f"{proj_name}-overleaf_web_redis-1",
            image=svc_images["overleaf_web_redis"],
            svc_alias="overleaf_web_redis",
            network=NETWORK_NAME,
            volumes=[f"{NEW_ROOT / 'volumes/overleaf_redis'}:/data"],
            command=["redis-server", "--appendonly", "yes"],
        )
        if r_r.returncode != 0:
            return (app_dir_name, False, f"redis start failed: {r_r.stderr}")

        time.sleep(5.0)
        # Run mongo replicaSet init
        init_cfg = services["overleaf_web_mongo_init"]
        _start_container(
            cname=f"{proj_name}-overleaf_web_mongo_init-1",
            image=svc_images["overleaf_web_mongo_init"],
            svc_alias="overleaf_web_mongo_init",
            network=NETWORK_NAME,
            command=[str(x) for x in init_cfg["command"]],
            detach=False,
        )
        time.sleep(2.0)
        # Run admin bootstrap
        boot_cfg = services["overleaf_web_admin_bootstrap"]
        boot_env = _parse_env_list_or_dict(boot_cfg.get("environment"))
        boot_env["OVERLEAF_SITE_URL"] = "http://overleaf.osworld.test:3000"
        _start_container(
            cname=f"{proj_name}-overleaf_web_admin_bootstrap-1",
            image=svc_images["overleaf_web_admin_bootstrap"],
            svc_alias="overleaf_web_admin_bootstrap",
            network=NETWORK_NAME,
            env_map=boot_env,
            entrypoint=[str(x) for x in boot_cfg["entrypoint"]],
            workdir=str(boot_cfg.get("working_dir") or "/overleaf/services/web"),
            detach=False,
        )
        # Start overleaf_web_app
        app_cfg = services["overleaf_web_app"]
        app_env = _parse_env_list_or_dict(app_cfg.get("environment"))
        app_env["OVERLEAF_SITE_URL"] = "http://overleaf.osworld.test:3000"
        r_app = _start_container(
            cname=f"{proj_name}-overleaf_web_app-1",
            image=svc_images["overleaf_web_app"],
            svc_alias="overleaf_web_app",
            network=NETWORK_NAME,
            env_map=app_env,
            volumes=[f"{NEW_ROOT / 'volumes/overleaf_app'}:/var/lib/overleaf"],
        )
        if r_app.returncode != 0:
            return (app_dir_name, False, f"overleaf_web_app failed: {r_app.stderr}")
        return (app_dir_name, True, f"ok in {time.monotonic() - t0:.1f}s")

    if app_dir_name == "overleaf_collab_web":
        state_vol = NEW_ROOT / "volumes/overleaf_collab_state"
        state_vol.mkdir(parents=True, exist_ok=True)
        os.chmod(state_vol, 0o777)
        comp_cfg = services["overleaf_collab_compiler"]
        r_c = _start_container(
            cname=f"{proj_name}-overleaf_collab_compiler-1",
            image=svc_images["overleaf_collab_compiler"],
            svc_alias="overleaf_collab_compiler",
            network=COLLAB_INTERNAL_NET,
            env_map=_parse_env_list_or_dict(comp_cfg.get("environment")),
        )
        if r_c.returncode != 0:
            return (app_dir_name, False, f"compiler start failed: {r_c.stderr}")
        w_cfg = services["overleaf_collab_web"]
        w_env = _parse_env_list_or_dict(w_cfg.get("environment"))
        w_env["COOKIE_SECURE"] = "false"
        r_w = _start_container(
            cname=f"{proj_name}-overleaf_collab_web-1",
            image=svc_images["overleaf_collab_web"],
            svc_alias="overleaf_collab_web",
            network=NETWORK_NAME,
            extra_networks=[COLLAB_INTERNAL_NET],
            env_map=w_env,
            volumes=[f"{state_vol}:/app/data/state"],
        )
        if r_w.returncode != 0:
            return (app_dir_name, False, f"overleaf_collab_web start failed: {r_w.stderr}")
        return (app_dir_name, True, f"ok in {time.monotonic() - t0:.1f}s")

    # 3. Standard 1-service or 2-service (backend + frontend) web apps
    for svc_name, svc_cfg in services.items():
        cname = f"{proj_name}-{svc_name}-1"
        env_map = _parse_env_list_or_dict(svc_cfg.get("environment"))
        vols: list[str] = []
        for v in svc_cfg.get("volumes") or []:
            vs = str(v)
            if vs.startswith("./") or vs.startswith("../"):
                parts = vs.split(":")
                host_p = str((app_dir / parts[0]).resolve())
                vols.append(":".join([host_p, *parts[1:]]))
            else:
                parts = vs.split(":")
                vdir = NEW_ROOT / "volumes" / f"{proj_name}_{parts[0]}"
                vdir.mkdir(parents=True, exist_ok=True)
                os.chmod(vdir, 0o777)
                vols.append(":".join([str(vdir), *parts[1:]]))
        if app_dir_name == "interfacinglinux_web":
            html_vol = NEW_ROOT / "volumes/interfacinglinux_html"
            if html_vol.exists():
                shutil.rmtree(html_vol)
            shutil.copytree(app_dir / "public", html_vol)
            (html_vol / "downloads").mkdir(parents=True, exist_ok=True)
            podmix = ASSETS_HOST_ONLY / "task_050/INTERFACINGLINUX-PODMIX-FREE-03.zip"
            if podmix.is_file():
                os.symlink(str(podmix), str(html_vol / "downloads/INTERFACINGLINUX-PODMIX-FREE-03.zip"))
            vols.append(f"{app_dir / 'nginx.conf'}:/etc/nginx/conf.d/default.conf:ro")
            vols.append(f"{html_vol}:/usr/share/nginx/html:ro")
            if podmix.is_file():
                vols.append(f"{podmix}:{podmix}:ro")
        cmd_raw = svc_cfg.get("command")
        cmd_list = [str(x) for x in cmd_raw] if isinstance(cmd_raw, list) else None
        res_s = _start_container(
            cname=cname,
            image=svc_images[svc_name],
            svc_alias=svc_name,
            network=NETWORK_NAME,
            env_map=env_map,
            volumes=vols,
            command=cmd_list,
        )
        if res_s.returncode != 0:
            return (app_dir_name, False, f"start {svc_name} failed: {res_s.stderr[-400:]}")

    return (app_dir_name, True, f"ok in {time.monotonic() - t0:.1f}s")


def restart_proxy() -> None:
    log("Restarting osworld_web_proxy.py on 127.0.0.1:3001 ...")
    ps_out = subprocess.check_output(["ps", "-ef"], text=True)
    for line in ps_out.splitlines():
        if "osworld_web_proxy.py" in line:
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit() and int(parts[1]) != os.getpid():
                try:
                    os.kill(int(parts[1]), signal.SIGTERM)
                except ProcessLookupError:
                    pass
    time.sleep(1.0)
    log_path = NEW_ROOT / "proxy.log"
    subprocess.Popen(
        [sys.executable, str(PROXY_SCRIPT), "3001"],
        stdout=log_path.open("ab"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    time.sleep(1.5)


def verify_all_hosts() -> int:
    log("Verifying all 25 <app>.osworld.test:3000 hosts via port 3000...")
    apps = [
        "awsconsole", "budgetwise", "calendar", "careerlink", "cloudcrm",
        "dinogame", "eventix", "expenseflow", "formcraft", "glbviewer",
        "insurance-claim", "interfacinglinux", "mailhub", "overleaf-collab", "overleaf",
        "reviewsphere", "slidepuzzle", "streamview", "studio.streamview", "teamchat",
        "travelhubpro", "trippza", "vaultbank", "visaapplication", "wandb",
    ]
    bad = 0
    for app in apps:
        code = "000"
        for _ in range(12):
            r = subprocess.run(
                ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-m", "8", "-H", f"Host: {app}.osworld.test:3000", "http://127.0.0.1:3000/"],
                text=True, capture_output=True,
            )
            code = r.stdout.strip()
            if code in {"200", "301", "302", "307", "308"}:
                break
            time.sleep(2.0)
        state_r = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-m", "8", "-H", f"Host: {app}.osworld.test:3000", "http://127.0.0.1:3000/api/state"],
            text=True, capture_output=True,
        )
        scode = state_r.stdout.strip()
        ok = code in {"200", "301", "302", "307", "308"}
        if not ok:
            bad += 1
        print(f"  {app:20s} / -> {code}   /api/state -> {scode}   {'OK' if ok else 'FAIL'}", flush=True)
    return bad


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.parse_args()
    ensure_daemon_and_networks()
    srv, asset_port = _start_local_asset_server()
    try:
        log(f"Starting {len(APP_DIRS)} website stacks on /var/lib/osworld-web-docker (asset_port={asset_port})...")
        failures: list[tuple[str, str]] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(deploy_one_app, app, asset_port): app for app in APP_DIRS}
            for fut in as_completed(futs):
                app_name, ok, msg = fut.result()
                log(f"  [{'OK' if ok else 'ERR'}] {app_name}: {msg}")
                if not ok:
                    failures.append((app_name, msg))
    finally:
        srv.shutdown()

    restart_proxy()
    bad = verify_all_hosts()
    if failures or bad > 0:
        log(f"Completed with {len(failures)} deploy errors and {bad} unhealthy hosts.")
        return 1
    log("ALL 25 OSWorld 2.0 self-hosted websites are 100% healthy on /var/lib/osworld-web-docker!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
