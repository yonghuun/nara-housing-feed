#!/usr/bin/env python3
"""청년 주택 공고 목록 만들기 (미래 탭 '청년 주택 새 공고'용).

LH 분양임대공고문 조회 서비스(공공데이터포털 15058530)에서 임대주택 공고를 받아
앱이 읽는 형식(lib/future/housing_feed.dart, version 1)의 JSON 한 파일로 씁니다.
GitHub Actions 가 몇 시간마다 실행하고, 결과를 GitHub Pages 에 올립니다 (tool/feed/README.md).

  LH_SERVICE_KEY=... python3 tool/feed/build_housing_feed.py public/housing.json

- 표준 라이브러리만 씁니다.
- 인증키는 환경 변수로만 받고, 결과 파일에는 들어가지 않습니다.
- 응답 형식이 예상과 다르면 실패로 끝나 이전 파일이 그대로 남습니다 (앱은 마지막 목록을 계속 보여 줌).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

LH_URL = "https://apis.data.go.kr/B552555/lhLeaseNoticeInfo1/lhLeaseNoticeInfo1"
KST = timezone(timedelta(hours=9))

# 시·도 이름을 앱의 짧은 이름으로 (lib/future/housing_feed.dart 의 regions 와 같아야 함)
REGION = {
    "서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주", "대전": "대전",
    "울산": "울산", "세종": "세종", "경기": "경기", "강원": "강원", "충청북": "충북", "충북": "충북",
    "충청남": "충남", "충남": "충남", "전라북": "전북", "전북": "전북", "전라남": "전남", "전남": "전남",
    "경상북": "경북", "경북": "경북", "경상남": "경남", "경남": "경남", "제주": "제주", "전국": "전국",
}

# 공고명·유형에서 모집 대상을 읽어 냅니다 (LH API 에는 대상 필드가 따로 없음)
TARGET_WORDS = [("청년", "청년"), ("대학생", "대학생"), ("신혼", "신혼부부"), ("고령", "고령자"), ("주거급여", "주거급여")]

OPEN_STATES = {"공고중", "접수중", "정정공고중"}


def region_of(name: str | None) -> str:
    if not name:
        return "전국"
    for k, v in REGION.items():
        if name.startswith(k):
            return v
    return name


def targets_of(*texts: str | None) -> list[str]:
    joined = " ".join(t for t in texts if t)
    return [label for word, label in TARGET_WORDS if word in joined]


def ymd(v: str | None) -> str | None:
    """'2026.12.19' · '20261219' · '2026-12-19' → '2026-12-19'"""
    if not v:
        return None
    digits = "".join(ch for ch in v if ch.isdigit())
    if len(digits) < 8:
        return None
    try:
        return date(int(digits[:4]), int(digits[4:6]), int(digits[6:8])).isoformat()
    except ValueError:
        return None


def find_list(payload) -> list[dict]:
    """LH 응답은 [{dsSch:[...]}, {resHeader:[...], dsList:[...]}] 꼴입니다. dsList 를 어디서든 찾습니다."""
    if isinstance(payload, dict):
        if isinstance(payload.get("dsList"), list):
            return payload["dsList"]
        for v in payload.values():
            found = find_list(v)
            if found:
                return found
    elif isinstance(payload, list):
        for v in payload:
            found = find_list(v)
            if found:
                return found
    return []


def to_item(row: dict) -> dict | None:
    """LH 공고 한 줄 → 앱 형식. 상세 URL 이나 공고 ID 가 없으면 버립니다."""
    pan_id = row.get("PAN_ID")
    url = row.get("DTL_URL")
    title = (row.get("PAN_NM") or "").strip()
    if not pan_id or not url or not title:
        return None
    if row.get("PAN_SS") and row["PAN_SS"] not in OPEN_STATES:
        return None
    kind = (row.get("AIS_TP_CD_NM") or row.get("UPP_AIS_TP_NM") or "").strip()
    return {
        "id": f"lh-{pan_id}",
        "title": title,
        "org": "LH",
        "kind": kind,
        "region": region_of(row.get("CNP_CD_NM")),
        "targets": targets_of(title, kind),
        "postedAt": ymd(row.get("PAN_NT_ST_DT")) or ymd(row.get("PAN_DT")),
        "applyStart": None,
        "applyEnd": ymd(row.get("CLSG_DT")),
        "url": url,
    }


def fetch_lh(key: str, days: int = 60, page_size: int = 100, max_pages: int = 5) -> list[dict]:
    since = (datetime.now(KST).date() - timedelta(days=days)).strftime("%Y.%m.%d")
    rows: list[dict] = []
    for page in range(1, max_pages + 1):
        q = urllib.parse.urlencode({
            "serviceKey": key,
            "PG_SZ": page_size,
            "PAGE": page,
            "UPP_AIS_TP_CD": "06",  # 임대주택
            "PAN_NT_ST_DT": since,
        })
        with urllib.request.urlopen(f"{LH_URL}?{q}", timeout=30) as res:
            payload = json.loads(res.read().decode("utf-8"))
        batch = find_list(payload)
        rows.extend(batch)
        if len(batch) < page_size:
            break
    return rows


def build(rows: list[dict], now: datetime) -> dict:
    items = {}
    for r in rows:
        it = to_item(r)
        if it:
            items[it["id"]] = it  # 같은 공고가 여러 번 오면 하나만
    return {
        "version": 1,
        "updatedAt": now.isoformat(timespec="seconds"),
        "source": "LH 청약플러스 (공공데이터포털)",
        "items": sorted(items.values(), key=lambda i: i["postedAt"] or "", reverse=True),
    }


def main(argv: list[str]) -> int:
    out = argv[1] if len(argv) > 1 else "public/housing.json"
    key = os.environ.get("LH_SERVICE_KEY", "").strip()
    if not key:
        print("LH_SERVICE_KEY 환경 변수가 없습니다.", file=sys.stderr)
        return 2
    rows = fetch_lh(key)
    feed = build(rows, datetime.now(KST))
    if not rows:
        print("공고를 하나도 받지 못했습니다. 키 승인 여부와 응답 형식을 확인하세요.", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(feed, f, ensure_ascii=False, indent=1)
    print(f"{out}: 공고 {len(feed['items'])}개 (받은 줄 {len(rows)}개)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
