import os
import socket
import subprocess
import tempfile
from urllib.parse import urlparse

import psycopg
from psycopg import sql

from netops.config import ROOT, settings

state = ROOT / ".runtime"
pg = state / "postgres/usr/lib/postgresql/14/bin"
data = state / "pgdata"
logs = state / "logs"
logs.mkdir(exist_ok=True)
env = os.environ.copy()
env["LD_LIBRARY_PATH"] = str(state / "postgres/usr/lib/x86_64-linux-gnu")
url = urlparse(settings().dsn)
if url.hostname not in {"127.0.0.1", "localhost"} or not url.username or not url.password:
    raise SystemExit("User PostgreSQL requires a loopback DATABASE_URL with username/password")
if not (data / "PG_VERSION").exists():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", url.port or 5432))
    with tempfile.NamedTemporaryFile(mode="w") as password_file:
        password_file.write(url.password)
        password_file.flush()
        subprocess.run(
            [
                str(pg / "initdb"),
                "-D",
                str(data),
                "-L",
                str(state / "postgres/usr/share/postgresql/14"),
                "-U",
                url.username,
                "--auth-host=scram-sha-256",
                "--auth-local=scram-sha-256",
                f"--pwfile={password_file.name}",
            ],
            env=env,
            check=True,
        )
    with (data / "postgresql.conf").open("a") as conf:
        conf.write(
            f"\nlisten_addresses='127.0.0.1'\nport={url.port or 5432}\nunix_socket_directories='{state}'\ndynamic_library_path='{state}/postgres/usr/lib/postgresql/14/lib'\n"
        )
if subprocess.run(
    [str(pg / "pg_ctl"), "-D", str(data), "status"], env=env, stdout=subprocess.DEVNULL
).returncode:
    subprocess.run(
        [str(pg / "pg_ctl"), "-D", str(data), "-l", str(logs / "postgres.log"), "-w", "start"],
        env=env,
        check=True,
    )
admin_url = url._replace(path="/postgres").geturl()
with psycopg.connect(admin_url, autocommit=True) as conn:
    name = url.path.strip("/")
    if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
with psycopg.connect(settings().dsn, autocommit=True) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
print("Project PostgreSQL and pgvector ready; set DB_MODE=user in .env")
