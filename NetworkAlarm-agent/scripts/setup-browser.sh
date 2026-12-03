#!/usr/bin/env bash
# Optional browser acceptance dependencies; no system packages are installed.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime/browser-libs
while read -r checksum name url; do
  target=".runtime/browser-libs/$name"
  if [ ! -f "$target" ]; then curl --fail --location --retry 2 --max-time 120 --output "$target" "$url"; fi
  printf '%s  %s\n' "$checksum" "$target" | sha256sum --check --status
  dpkg-deb -x "$target" .runtime/browser-libs
done <<'PACKAGES'
10d37ffd63f8f98fc9a1ad5b32abc7a9da760f4ed85c806d98f10a61c17f8ef5 libgbm1.deb https://mirrors.aliyun.com/ubuntu/pool/main/m/mesa/libgbm1_23.2.1-1ubuntu3.1~22.04.4_amd64.deb
b5d514dc17edac6b93ba2476d90806337ca4afcc914952a7e78af2e5cd0c4a7b libwayland-server0.deb https://mirrors.aliyun.com/ubuntu/pool/main/w/wayland/libwayland-server0_1.20.0-1ubuntu0.1_amd64.deb
PACKAGES
exec conda run --no-capture-output -n netops-agent python -m playwright install chromium --only-shell
