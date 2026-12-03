#!/usr/bin/env bash
# Optional fallback for Ubuntu 22.04 x86_64 when Docker cannot run containers.
set -euo pipefail
cd "$(dirname "$0")/.."
for tool in curl dpkg-deb cc tar sha256sum; do command -v "$tool" >/dev/null; done
[ "$(uname -m)" = x86_64 ] || { echo 'This package lock targets Ubuntu 22.04 x86_64 only'; exit 1; }
mkdir -p .runtime/pg-fast .runtime/postgres
while read -r expected name url; do
  target=".runtime/pg-fast/$name"
  if [ ! -f "$target" ] || ! printf '%s  %s\n' "$expected" "$target" | sha256sum --check --status; then
    curl --fail --location --retry 2 --max-time 300 --output "$target" "$url"
  fi
  printf '%s  %s\n' "$expected" "$target" | sha256sum --check --status
  if [[ "$name" = *.deb ]]; then dpkg-deb -x "$target" .runtime/postgres; fi
done < scripts/postgres-downloads.lock
tar xzf .runtime/pg-fast/pgvector.tar.gz -C .runtime
cc -shared -fPIC -O2 -I "$PWD/.runtime/postgres/usr/include/postgresql/14/server" \
  -I "$PWD/.runtime/postgres/usr/include/postgresql/internal" -I "$PWD/.runtime/postgres/usr/include/postgresql" \
  .runtime/pgvector-0.8.1/src/*.c -o .runtime/postgres/usr/lib/postgresql/14/lib/vector.so -lm
cp .runtime/pgvector-0.8.1/vector.control .runtime/postgres/usr/share/postgresql/14/extension/
cp .runtime/pgvector-0.8.1/sql/vector.sql .runtime/postgres/usr/share/postgresql/14/extension/vector--0.8.1.sql
exec conda run --no-capture-output -n netops-agent python scripts/init_user_postgres.py
