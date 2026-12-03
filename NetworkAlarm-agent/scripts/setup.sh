#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v conda >/dev/null || { echo 'Conda is required'; exit 1; }
if ! conda run -n netops-agent python --version >/dev/null 2>&1; then
  conda env create -f environment.yml
fi
conda run -n netops-agent python -c 'import sys; assert sys.version_info[:2] == (3,12), "Expected Python 3.12"'
conda run --no-capture-output -n netops-agent python -m pip install -r requirements.lock
conda run --no-capture-output -n netops-agent python -m pip install -e . --no-deps --no-build-isolation
if [ ! -f .env ]; then cp .env.example .env; fi
npm --prefix web ci
echo 'Setup complete. Configure .env, then scripts/start.sh'
