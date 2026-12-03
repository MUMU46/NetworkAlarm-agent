"""Project process supervisor; never signal a PID without identity verification."""

import fcntl
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import psycopg
from dotenv import load_dotenv

from netops.config import ROOT, settings

load_dotenv(ROOT / ".env")
STATE = ROOT / ".runtime"
STATE.mkdir(exist_ok=True)
LOGS = STATE / "logs"
LOGS.mkdir(exist_ok=True)
API_PORT, WEB_PORT = int(os.getenv("API_PORT", "8000")), int(os.getenv("WEB_PORT", "5173"))
API_HOST, WEB_HOST = os.getenv("API_HOST", "127.0.0.1"), os.getenv("WEB_HOST", "127.0.0.1")
SERVICES = {
    "api": [
        sys.executable,
        "-m",
        "uvicorn",
        "netops.api.app:app",
        "--host",
        API_HOST,
        "--port",
        str(API_PORT),
    ],
    "worker": [sys.executable, "-m", "netops.runtime.worker"],
    "web": [
        "node",
        str(ROOT / "web/node_modules/vite/bin/vite.js"),
        "--host",
        WEB_HOST,
        "--port",
        str(WEB_PORT),
        "--strictPort",
    ],
}


def process_identity(pid):
    try:
        stat = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()
        if stat[0] == "Z":
            return None
        return {
            "start": stat[19],
            "cwd": os.readlink(f"/proc/{pid}/cwd"),
            "command": Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")[:-1],
        }
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return None


def tracked(name):
    file = STATE / f"{name}.json"
    if not file.exists():
        return None
    record = json.loads(file.read_text())
    identity = process_identity(record["pid"])
    if identity and identity == record["identity"]:
        return record
    return None


def check_port(host, port):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            raise RuntimeError(f"Port {host}:{port} is occupied; configure another port in .env") from None


def pg_environment():
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = str(STATE / "postgres/usr/lib/x86_64-linux-gnu")
    return env


def database_ready():
    with psycopg.connect(settings().dsn, connect_timeout=3) as conn:
        conn.execute("SELECT 1")


def start_database():
    mode = os.getenv("DB_MODE", "docker")
    try:
        database_ready()
        return
    except psycopg.OperationalError:
        if mode == "external":
            raise RuntimeError("Configured external PostgreSQL is unavailable") from None
    if mode == "docker":
        subprocess.run(["docker", "compose", "up", "-d", "db"], cwd=ROOT, check=True)
    elif mode == "user":
        pgctl = STATE / "postgres/usr/lib/postgresql/14/bin/pg_ctl"
        if not pgctl.exists() or not (STATE / "pgdata/PG_VERSION").exists():
            raise RuntimeError("Run scripts/setup-user-postgres.sh first")
        subprocess.run(
            [str(pgctl), "-D", str(STATE / "pgdata"), "-l", str(LOGS / "postgres.log"), "-w", "start"],
            env=pg_environment(),
            check=True,
        )
    else:
        raise RuntimeError("DB_MODE must be docker, user or external")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            database_ready()
            return
        except psycopg.OperationalError:
            time.sleep(0.5)
    raise RuntimeError("Database did not become ready; see its logs")


def wait_http(port, path, process):
    opener = build_opener(ProxyHandler({}))
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError("Service exited; inspect .runtime/logs")
        try:
            with opener.open(f"http://127.0.0.1:{port}{path}", timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.25)
    raise RuntimeError("Service readiness timed out")


def start():
    if settings().model_mode == "openai":
        from netops.agent.model import OpenAIModel

        OpenAIModel(settings())  # Fail before starting any processes, never switch to Fake.
    for host in (API_HOST, WEB_HOST):
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise RuntimeError("Unauthenticated development services must bind loopback")
    for name, port in [("api", API_PORT), ("web", WEB_PORT)]:
        if not tracked(name):
            check_port("127.0.0.1", port)
    start_database()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, str(ROOT / "scripts/init_db.py")], cwd=ROOT, check=True)
    started = []
    try:
        for name, command in SERVICES.items():
            if tracked(name):
                print(f"{name}: already running")
                continue
            with (LOGS / f"{name}.log").open("ab") as logfile:
                process = subprocess.Popen(
                    command,
                    cwd=ROOT / "web" if name == "web" else ROOT,
                    stdout=logfile,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                    env=os.environ.copy(),
                )
            time.sleep(0.15)
            identity = process_identity(process.pid)
            if not identity:
                raise RuntimeError(f"{name} failed to start")
            (STATE / f"{name}.json").write_text(json.dumps({"pid": process.pid, "identity": identity}))
            started.append(name)
            if name == "api":
                wait_http(API_PORT, "/api/health", process)
            elif name == "web":
                wait_http(WEB_PORT, "/", process)
            else:
                time.sleep(1)
                if process.poll() is not None:
                    raise RuntimeError("Worker exited (possibly singleton lock is held); see worker.log")
    except Exception:
        for name in reversed(started):
            stop_one(name)
        raise
    status()


def stop_one(name):
    record = tracked(name)
    if not record:
        print(f"{name}: not running under this supervisor")
        return
    # Verify once more immediately before signaling; no broad pkill/killall.
    if process_identity(record["pid"]) != record["identity"]:
        raise RuntimeError("PID identity changed")
    os.kill(record["pid"], signal.SIGTERM)
    for _ in range(220):
        if not tracked(name):
            (STATE / f"{name}.json").unlink(missing_ok=True)
            print(f"{name}: stopped")
            return
        time.sleep(0.25)
    raise RuntimeError(f"{name} still executing; retain PID and inspect log before restarting")


def status():
    for name in SERVICES:
        record = tracked(name)
        port = API_PORT if name == "api" else WEB_PORT if name == "web" else "-"
        print(
            f"{name:7} {'RUNNING' if record else 'STOPPED':8} PID={record['pid'] if record else '-'} PORT={port}"
        )
    try:
        database_ready()
        print("db: reachable · " + os.getenv("DB_MODE", "docker"))
    except psycopg.OperationalError:
        print("db: unavailable")
    print(f"Web: http://127.0.0.1:{WEB_PORT}   API: http://127.0.0.1:{API_PORT}/docs")
    print(f"Logs: {LOGS}")


if __name__ == "__main__":
    if Path(sys.prefix).name != "netops-agent":
        raise SystemExit("Use conda run -n netops-agent python scripts/manage.py ...")
    lock = (STATE / "supervisor.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    if command == "start":
        start()
    elif command == "stop":
        for service in ("web", "worker", "api"):
            stop_one(service)
        print("Database retained for restart and persistence (see README for explicit DB stop)")
    elif command == "status":
        status()
    else:
        raise SystemExit("Usage: manage.py start|stop|status")
