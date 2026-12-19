#!/usr/bin/env python3
"""청년 주택 공고 목록 만들기 (미래 탭 '청년 주택 새 공고'용).

두 출처에서 공공임대 공고를 받아 앱이 읽는 형식(lib/future/housing_feed.dart, version 1)의 JSON 한 파일로 씁니다.
- 마이홈포털 공공주택 모집공고(국토교통부, 공공데이터포털 15108420): LH + 지방 공사. 접수 시작·마감일이 있어 주 출처.
- LH 분양임대공고문(공공데이터포털 15058530): 마이홈에 아직 없는 LH 공고를 보태는 용도.
두 API 모두 같은 공공데이터포털 인증키(LH_SERVICE_KEY)를 씁니다.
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
MYHOME_URL = "https://apis.data.go.kr/1613000/HWSPR02/rsdtRcritNtcList"
KST = timezone(timedelta(hours=9))

# 시·도 이름을 앱의 짧은 이름으로 (lib/future/housing_feed.dart 의 regions 와 같아야 함)
REGION = {
    "서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주", "대전": "대전",
    "울산": "울산", "세종": "세종", "경기": "경기", "강원": "강원", "충청북": "충북", "충북": "충북",
    "충청남": "충남", "충남": "충남", "전라북": "전북", "전북": "전북", "전라남": "전남", "전남": "전남",
    "경상북": "경북", "경북": "경북", "경상남": "경남", "경남": "경남", "제주": "제주", "전국": "전국",
}
# 2026년 통합으로 생긴 이름: 앱에서 광주·전남 둘 다에 보이도록 별도 표시
MERGED = {"전남광주": "전남광주"}

# 공고명·유형에서 모집 대상을 읽어 냅니다 (LH API 에는 대상 필드가 따로 없음)
TARGET_WORDS = [("청년", "청년"), ("대학생", "대학생"), ("신혼", "신혼부부"), ("고령", "고령자"), ("주거급여", "주거급여")]

OPEN_STATES = {"공고중", "접수중", "정정공고중"}


def region_of(name: str | None) -> str:
    if not name:
        return "전국"
    for k, v in MERGED.items():
        if name.startswith(k):
            return v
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


def get_json(url: str, tries: int = 3, timeout: int = 90):
    """공공데이터포털은 가끔 느려서 시간을 넉넉히 주고 세 번까지 다시 시도합니다."""
    last = None
    for _ in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as res:
                return json.loads(res.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"요청 실패: {type(last).__name__}")  # 키가 들어간 주소는 출력하지 않음


def fetch_myhome(key: str, page_size: int = 100, max_pages: int = 10) -> list[dict]:
    rows: list[dict] = []
    for page in range(1, max_pages + 1):
        q = urllib.parse.urlencode({"serviceKey": key, "numOfRows": page_size, "pageNo": page})
        body = (get_json(f"{MYHOME_URL}?{q}").get("response") or {}).get("body") or {}
        batch = body.get("item") or []
        if isinstance(batch, dict):
            batch = [batch]
        rows.extend(batch)
        total = int(body.get("totalCount") or 0)
        if len(batch) < page_size or len(rows) >= total:
            break
    return rows


def myhome_items(rows: list[dict], today: date) -> list[dict]:
    """마이홈은 공고 하나가 단지마다 한 줄씩 옵니다. 공고 ID 로 묶어 한 항목으로."""
    groups: dict[str, list[dict]] = {}
    # 정정공고가 나오면 원래 공고(beforePblancId)는 빼고 정정공고만 남깁니다.
    replaced = {str(r.get("beforePblancId") or "").strip() for r in rows} - {""}
    for r in rows:
        pid = str(r.get("pblancId") or "").strip()
        if pid:
            groups.setdefault(pid, []).append(r)
    out = []
    for pid, rs in groups.items():
        if pid in replaced:
            continue
        r = rs[0]
        title = (r.get("pblancNm") or "").strip()
        url = (r.get("url") or r.get("pcUrl") or "").strip()
        end = ymd(r.get("endDe"))
        if not title or not url:
            continue
        if end and date.fromisoformat(end) < today:
            continue
        regions = {region_of(x.get("brtcNm")) for x in rs if x.get("brtcNm")}
        kind = (r.get("suplyTyNm") or "").strip()
        out.append({
            "id": f"mh-{pid}",
            "title": title,
            "org": (r.get("suplyInsttNm") or "").strip(),
            "kind": kind,
            "region": regions.pop() if len(regions) == 1 else "전국",
            "targets": targets_of(title, kind),
            "postedAt": ymd(r.get("rcritPblancDe")),
            "applyStart": ymd(r.get("beginDe")),
            "applyEnd": end,
            "url": url,
        })
    return out


def norm_title(t: str) -> str:
    """중복 비교용: 공백·기호·날짜 접두어를 뺀 제목"""
    t = t.split("_", 1)[1] if t[:8].isdigit() and "_" in t[:10] else t
    for mark in ("[정정공고]", "[정정]", "(정정공고)", "(정정)"):
        t = t.replace(mark, "")
    return "".join(ch for ch in t if ch.isalnum())


def merge(primary: list[dict], extra: list[dict]) -> list[dict]:
    """마이홈 항목을 기본으로 두고, 같은 제목이 없는 LH 항목만 보탭니다."""
    seen = {norm_title(i["title"]) for i in primary}
    return primary + [i for i in extra if norm_title(i["title"]) not in seen]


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
        batch = find_list(get_json(f"{LH_URL}?{q}"))
        rows.extend(batch)
        if len(batch) < page_size:
            break
    return rows


def lh_items(rows: list[dict]) -> list[dict]:
    items = {}
    for r in rows:
        it = to_item(r)
        if it:
            items[it["id"]] = it  # 같은 공고가 여러 번 오면 하나만
    return list(items.values())


def build(rows: list[dict], now: datetime, myhome_rows: list[dict] | None = None) -> dict:
    lh = lh_items(rows)
    mh = myhome_items(myhome_rows or [], now.date())
    items = merge(mh, lh)
    return {
        "version": 1,
        "updatedAt": now.isoformat(timespec="seconds"),
        "source": "마이홈포털(국토교통부) · LH 청약플러스" if mh else "LH 청약플러스 (공공데이터포털)",
        "items": sorted(items, key=lambda i: i["postedAt"] or "", reverse=True),
    }


def main(argv: list[str]) -> int:
    out = argv[1] if len(argv) > 1 else "public/housing.json"
    key = os.environ.get("LH_SERVICE_KEY", "").strip()
    if not key:
        print("LH_SERVICE_KEY 환경 변수가 없습니다.", file=sys.stderr)
        return 2
    # 한 출처가 실패해도 다른 출처로 목록을 만듭니다. 둘 다 비면 실패로 끝나 이전 목록이 남습니다.
    try:
        mh_rows = fetch_myhome(key)
    except Exception as e:  # noqa: BLE001
        print(f"마이홈 실패: {e}", file=sys.stderr)
        mh_rows = []
    try:
        rows = fetch_lh(key)
    except Exception as e:  # noqa: BLE001
        print(f"LH 실패: {e}", file=sys.stderr)
        rows = []
    feed = build(rows, datetime.now(KST), mh_rows)
    if not feed["items"]:
        print("공고를 하나도 받지 못했습니다. 키 승인 여부와 응답 형식을 확인하세요.", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(feed, f, ensure_ascii=False, indent=1)
    orgs = {}
    for i in feed["items"]:
        orgs[i["org"]] = orgs.get(i["org"], 0) + 1
    print(f"{out}: 공고 {len(feed['items'])}개 (마이홈 {len(mh_rows)}줄, LH {len(rows)}줄) 기관별 {orgs}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
