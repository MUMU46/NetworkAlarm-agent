#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Output is consumed as a local variable, never logged (may contain a password).
netops_test_dsn=$(conda run --no-capture-output -n netops-agent python scripts/prepare_test_db.py)
DATABASE_URL="$netops_test_dsn" conda run --no-capture-output -n netops-agent python -m alembic upgrade head
DATABASE_URL="$netops_test_dsn" conda run --no-capture-output -n netops-agent python scripts/init_db.py
TEST_DATABASE_URL="$netops_test_dsn" conda run --no-capture-output -n netops-agent pytest "$@"
npm --prefix web run build
