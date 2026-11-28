#!/usr/bin/env bash
# release.sh — 版本发布 (D2): 版本一致性 bump + 打 tag
# 用法:
#   bash tools/release.sh 1.2.0            # 预演: 显示将修改/提交的内容
#   bash tools/release.sh 1.2.0 --apply    # 执行: bump 版本 → commit → annotated tag
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${1:?用法: bash tools/release.sh <x.y.z> [--apply]}"
APPLY="${2:-}"

if ! [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "✗ 版本号格式必须为 x.y.z (如 1.2.0)" >&2
  exit 1
fi
if [[ -n "$(git status --porcelain)" ]]; then
  echo "✗ 工作区不干净 (先提交或还原)" >&2
  git status --short
  exit 1
fi

DATE="$(date +%Y-%m-%d)"
echo "== 版本一致性 bump ($VERSION, $DATE) =="
grep -q "SERVER_VERSION = \"$VERSION\"" tools/sop_web.py || echo "  tools/sop_web.py SERVER_VERSION → $VERSION"
grep -q "\"version\": \"$VERSION\"" docs/api/openapi.json || echo "  docs/api/openapi.json info.version → $VERSION"
grep -q "^## v$VERSION" CHANGELOG.md || echo "  CHANGELOG.md 新增版本头 (需人工补变更条目)"

if [[ "$APPLY" != "--apply" ]]; then
  echo "== 预演结束 (未修改任何文件)。确认无误后: bash tools/release.sh $VERSION --apply =="
  exit 0
fi

# 1) bump 三处
python3 - "$VERSION" <<'PYEOF'
import json, re, sys
from pathlib import Path
v = sys.argv[1]
p = Path("tools/sop_web.py"); s = p.read_text(encoding="utf-8")
s = re.sub(r'SERVER_VERSION = "[^"]+"', f'SERVER_VERSION = "{v}"', s, count=1)
p.write_text(s, encoding="utf-8")
p = Path("docs/api/openapi.json"); s = p.read_text(encoding="utf-8")
s = s.replace(chr(34) + "version" + chr(34) + ": " + chr(34) + re.search(r"\"version\": \"([^\"]+)\"", s).group(1) + chr(34),
              chr(34) + "version" + chr(34) + ": " + chr(34) + v + chr(34), 1)
p.write_text(s, encoding="utf-8")
print("bump done")
PYEOF

# 2) CHANGELOG 版本头 (模板, 变更条目人工补)
python3 - "$VERSION" "$DATE" <<'PYEOF'
import sys
from pathlib import Path
v, d = sys.argv[1], sys.argv[2]
p = Path("CHANGELOG.md"); s = p.read_text(encoding="utf-8")
head = f"## v{v} — {d} (发布)"
if head not in s:
    s = s.replace("## v", head + "\n\n- (变更条目待补: 见 git log 与 ci.sh 校验结果)\n\n## v", 1)
    p.write_text(s, encoding="utf-8")
print("changelog head inserted")
PYEOF

# 3) commit + annotated tag
git add tools/sop_web.py docs/api/openapi.json CHANGELOG.md README.md
git commit -q -m "release v$VERSION (版本一致性 bump)" || echo "(无变更可提交)"
git tag -a "v$VERSION" -m "v$VERSION ($DATE)"
echo "✓ 已发布 v$VERSION (tag v$VERSION)"
echo "  下一步: 现场 git fetch && git checkout v$VERSION, 重启 sop_web"
