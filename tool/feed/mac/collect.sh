#!/bin/bash
# 국내 Mac 에서 청년 주택 공고를 받아 공개 공고 저장소의 릴리스 'data' 에 올리고, Pages 갱신을 실행합니다.
#
# 공공데이터포털(마이홈·LH)이 해외인 GitHub 서버의 접속을 받지 않을 때가 있어서(2026-12-20~),
# 국내에서 받은 결과를 GitHub 작업이 '직전 목록'으로 이어받게 합니다 (build_housing_feed.py PREV_URLS).
# launchd 가 3시간마다 실행합니다 (install.sh). Mac 이 잠자고 있으면 깨어날 때 실행됩니다.
#
# 인증키는 macOS 키체인에만 둡니다:
#   security add-generic-password -s nara-housing-feed -a LH_SERVICE_KEY -w
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"

REPO="yonghuun/nara-housing-feed"
FEED_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$HOME/Library/Caches/nara-housing-feed/housing.json"
mkdir -p "$(dirname "$OUT")"

echo "== $(date '+%Y-%m-%d %H:%M:%S')"
KEY="$(security find-generic-password -s nara-housing-feed -a LH_SERVICE_KEY -w 2>/dev/null || true)"
if [ -z "$KEY" ]; then
  echo "키체인에 인증키가 없습니다 (위 security add-generic-password 명령 참고)"
  exit 2
fi

LH_SERVICE_KEY="$KEY" python3 -I "$FEED_DIR/build_housing_feed.py" "$OUT"
unset KEY

gh release view data --repo "$REPO" >/dev/null 2>&1 ||
  gh release create data --repo "$REPO" --title "공고 데이터 (국내 수집)" \
    --notes "국내 Mac 에서 3시간마다 받은 housing.json. GitHub 작업이 직전 목록으로 이어받습니다. 앱은 Pages 주소를 씁니다."
gh release upload data "$OUT" --repo "$REPO" --clobber
gh workflow run housing-feed --repo "$REPO"
echo "올림: $(python3 -I -c 'import json,sys;d=json.load(open(sys.argv[1]));print(len(d["items"]),"개", d.get("stale") or "")' "$OUT")"
