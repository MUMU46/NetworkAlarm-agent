"""Create only the dedicated project test database, never reset a configured data DB."""

from urllib.parse import urlparse, urlunparse

import psycopg
from psycopg import sql

from netops.config import settings

url = urlparse(settings().dsn)
name = url.path.strip("/") + "_test"
if not name.startswith("netops") or not name.endswith("_test"):
    raise SystemExit("Test database must be netops*_test")
with psycopg.connect(settings().dsn, autocommit=True) as conn:
    if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
print(urlunparse(url._replace(path="/" + name)))
