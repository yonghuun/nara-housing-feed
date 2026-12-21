#!/usr/bin/env python3
"""청년 주택 공고 목록 만들기 (미래 탭 '청년 주택 새 공고'용).

두 출처에서 공공임대 공고를 받아 앱이 읽는 형식(lib/future/housing_feed.dart, version 1)의 JSON 한 파일로 씁니다.
- 마이홈포털 공공주택 모집공고(국토교통부, 공공데이터포털 15108420): LH + 지방 공사. 접수 시작·마감일이 있어 주 출처.
- LH 분양임대공고문(공공데이터포털 15058530): 마이홈에 아직 없는 LH 공고를 보태는 용도.
두 API 모두 같은 공공데이터포털 인증키(LH_SERVICE_KEY)를 씁니다.
- SH(서울주택도시개발공사) 공식 RSS: '모집' 공고만 (당첨자 발표·안내문 제외).
- GH(경기주택도시공사) 주택청약·임대센터 목록(apply.gh.or.kr, robots.txt 허용): 임대주택·매입임대 목록.
공식 채널(API·RSS)이 있으면 그것만 쓰고, robots.txt 가 막은 곳(www.gh.or.kr 등)은 읽지 않습니다.
웹에서 읽는 것은 3시간에 한 번, 제목·날짜·상태·원문 링크만 저장하고 본문·첨부파일은 옮기지 않습니다.
GitHub Actions 가 몇 시간마다 실행하고, 결과를 GitHub Pages 에 올립니다 (tool/feed/README.md).

  LH_SERVICE_KEY=... python3 tool/feed/build_housing_feed.py public/housing.json

- 표준 라이브러리만 씁니다.
- 인증키는 환경 변수로만 받고, 결과 파일에는 들어가지 않습니다.
- 응답 형식이 예상과 다르면 실패로 끝나 이전 파일이 그대로 남습니다 (앱은 마지막 목록을 계속 보여 줌).
"""
from __future__ import annotations

import html
import json
import os
import re
import xml.etree.ElementTree as ET
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

LH_URL = "https://apis.data.go.kr/B552555/lhLeaseNoticeInfo1/lhLeaseNoticeInfo1"
MYHOME_URL = "https://apis.data.go.kr/1613000/HWSPR02/rsdtRcritNtcList"
SH_RSS = "https://www.i-sh.co.kr/main/lay2/program/S1T294C295/www/rss/rssNoticeWrite.do"
GH_BASE = "https://apply.gh.or.kr/sb/sr"
GH_LISTS = [("sr7150", "selectPbancRentHouseList.do"), ("sr7155", "selectPbancRentHouseList.do")]  # 임대주택, 매입임대
# 누가 읽는지 밝힙니다 (사이트 운영자가 연락할 수 있도록)
UA = "nara-housing-feed/1.0 (+https://github.com/yonghuun/nara-housing-feed)"
KST = timezone(timedelta(hours=9))
# 직전 목록. 한 출처가 실패하면 그 출처 공고는 여기서 그대로 가져옵니다. 앞의 주소부터 시도합니다.
# 1) Mac 수집 결과 (릴리스 'data' 의 housing.json, tool/feed/mac/): 공공데이터포털이 해외(GitHub 서버) 접속을
#    받지 않을 때가 있어 국내 Mac 에서 받은 것. 2) 마지막으로 Pages 에 올린 목록.
PREV_URLS = [u for u in os.environ.get("PREV_FEED_URLS", ",".join([
    "https://github.com/yonghuun/nara-housing-feed/releases/download/data/housing.json",
    "https://yonghuun.github.io/nara-housing-feed/housing.json",
])).split(",") if u.strip()]
# 출처별 공고 id 접두어 (실패한 출처의 직전 공고를 고를 때 씀)
SOURCE_PREFIX = {"마이홈포털": "mh-", "LH": "lh-", "GH": "gh-", "SH": "sh-"}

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


def get_text(url: str, encoding: str = "utf-8", tries: int = 3, timeout: int = 60) -> str:
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.read().decode(encoding, errors="replace")
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"요청 실패: {type(last).__name__}")


KINDS = ["청년안심주택", "행복주택", "사회주택", "매입임대", "전세임대", "장기전세", "국민임대", "영구임대", "통합공공임대", "공공임대", "기숙사"]
SKIP_WORDS = ("발표", "당첨", "결과", "안내문", "선정", "계약", "경쟁률", "감정평가", "동호배정", "입주안내")


def kind_of(title: str) -> str:
    return next((k for k in KINDS if k in title.replace(" ", "")), "")


def sh_items(xml_text: str, today: date, days: int = 45) -> list[dict]:
    """SH 공식 RSS: '모집' 공고만, 최근 [days]일. 마감일은 RSS 에 없어 비워 둡니다."""
    xml_text = re.sub(r"<\?xml[^>]*\?>", "", xml_text, count=1)
    root = ET.fromstring(xml_text)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        if not title or not link or "모집" not in title or any(w in title for w in SKIP_WORDS):
            continue
        try:
            posted = datetime.strptime((it.findtext("pubDate") or "")[:25].strip(), "%a, %d %b %Y %H:%M:%S").date()
        except ValueError:
            continue
        if (today - posted).days > days:
            continue
        seq = re.search(r"seq=(\d+)", link)
        kind = kind_of(title)
        out.append({
            "id": f"sh-{seq.group(1) if seq else abs(hash(link))}",
            "title": title,
            "org": "SH",
            "kind": kind,
            "region": "서울",
            "targets": targets_of(title, kind),
            "postedAt": posted.isoformat(),
            "applyStart": None,
            "applyEnd": None,
            "url": link,
        })
    return out


def gh_items(page_html: str, list_code: str, today: date, days_without_end: int = 60) -> list[dict]:
    """GH 청약센터 목록 표: 번호·유형·제목·지역·공고일·마감일·상태.
    마감된 것은 빼고, 마감일이 없는 상시 모집은 공고 후 [days_without_end]일까지만."""
    out = []
    for row in re.findall(r"<tr>([\s\S]*?)</tr>", page_html):
        a = re.search(r'data-pbancNo="(\d+)"[\s\S]*?data-pbancKndCd="(\w+)"[\s\S]*?data-bizTyNm="([^"]*)"[^>]*>([\s\S]*?)</a>', row)
        if not a:
            continue
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip()
                 for c in re.findall(r"<td[^>]*>([\s\S]*?)(?=<td|$)", row)]
        cells = [c for c in cells if c]
        dates = [c for c in cells if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c)]
        status = next((c for c in cells if c in ("공고중", "접수중", "접수마감", "마감", "-")), "")
        if status in ("접수마감", "마감"):
            continue
        end = dates[1] if len(dates) > 1 else None
        if end and date.fromisoformat(end) < today:
            continue
        if not end and (not dates or (today - date.fromisoformat(dates[0])).days > days_without_end):
            continue
        title = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", a.group(4))).strip())
        kind = a.group(3).strip() or kind_of(title)
        out.append({
            "id": f"gh-{a.group(1)}",
            "title": title,
            "org": "GH",
            "kind": kind,
            "region": "경기",
            "targets": targets_of(title, kind),
            "postedAt": dates[0] if dates else None,
            "applyStart": None,
            "applyEnd": end,
            "url": f"{GH_BASE}/{list_code}/selectPbancDetailView.do?pbancNo={a.group(1)}&pbancKndCd={a.group(2)}",
        })
    return out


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


def merge(primary: list[dict], *extras: list[dict]) -> list[dict]:
    """앞의 출처를 우선하고, 뒤 출처는 같은 제목이 없는 것만 보탭니다."""
    out = list(primary)
    seen = {norm_title(i["title"]) for i in out}
    for extra in extras:
        for i in extra:
            k = norm_title(i["title"])
            if k not in seen:
                seen.add(k)
                out.append(i)
    return out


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


def carry_over(prev_items: list[dict], source: str, today: date) -> list[dict]:
    """받기에 실패한 출처는 직전 목록의 그 출처 공고를 유지합니다 (마감일이 지난 것은 뺌).

    실패한 출처를 빈 목록으로 올리면 앱에서 공고가 사라졌다가, 다음에 다시 나타날 때 전부 '새 공고'가 됩니다.
    """
    prefix = SOURCE_PREFIX[source]
    out = []
    for i in prev_items:
        if not str(i.get("id", "")).startswith(prefix):
            continue
        end = i.get("applyEnd")
        try:
            if end and date.fromisoformat(end) < today:
                continue
        except ValueError:
            pass
        out.append(i)
    return out


def build(rows: list[dict], now: datetime, myhome_rows: list[dict] | None = None,
          sh: list[dict] | None = None, gh: list[dict] | None = None,
          carried: dict[str, list[dict]] | None = None, stale: list[str] | None = None) -> dict:
    """[carried] 는 받기에 실패한 출처 이름 → 직전 목록에서 유지할 공고.
    [stale] 은 앱에 '업데이트가 늦어지고 있어요'로 알릴 출처 (주지 않으면 carried 의 출처 전부)."""
    carried = carried or {}
    lh = lh_items(rows) + carried.get("LH", [])
    mh = myhome_items(myhome_rows or [], now.date()) + carried.get("마이홈포털", [])
    gh = (gh or []) + carried.get("GH", [])
    sh = (sh or []) + carried.get("SH", [])
    items = merge(mh, lh, gh, sh)
    names = [n for n, part in (("마이홈포털", mh), ("LH", lh), ("GH", gh), ("SH", sh)) if part]
    feed = {
        "version": 1,
        "updatedAt": now.isoformat(timespec="seconds"),
        "source": " · ".join(names) or "LH 청약플러스 (공공데이터포털)",
        "items": sorted(items, key=lambda i: i["postedAt"] or "", reverse=True),
    }
    stale = [n for n in SOURCE_PREFIX if n in carried] if stale is None else [n for n in SOURCE_PREFIX if n in stale]
    if stale:
        feed["stale"] = stale  # 이번에 못 받았고, 이어받은 공고도 오래된 출처
    return feed


# 이어받은 목록이 이보다 최근에 만들어졌으면 앱에 '늦어지고 있어요'를 띄우지 않습니다 (Mac 이 방금 받은 경우 등).
FRESH = timedelta(hours=6)


def load_prev(urls: list[str] | None = None) -> tuple[list[dict], datetime | None]:
    """직전 목록의 공고와 만든 시각 ([PREV_URLS] 중 처음 받아지는 것). 모두 못 받으면 ([], None) (처음 실행 등)."""
    for url in urls or PREV_URLS:
        try:
            d = get_json(url.strip(), tries=2, timeout=30) or {}
            items = list(d.get("items") or [])
            if items:
                try:
                    at = datetime.fromisoformat(d.get("updatedAt") or "")
                except ValueError:
                    at = None
                return items, at
        except Exception as e:  # noqa: BLE001
            print(f"직전 목록 못 받음 ({url.strip()}): {e}", file=sys.stderr)
    return [], None


def main(argv: list[str]) -> int:
    out = argv[1] if len(argv) > 1 else "public/housing.json"
    key = os.environ.get("LH_SERVICE_KEY", "").strip()
    if not key:
        print("LH_SERVICE_KEY 환경 변수가 없습니다.", file=sys.stderr)
        return 2
    # 한 출처가 실패해도 다른 출처로 목록을 만들고, 실패한 출처는 직전 목록의 공고를 유지합니다.
    # 모두 비면 실패로 끝나 이전 목록이 그대로 남습니다.
    failed: list[str] = []
    try:
        mh_rows = fetch_myhome(key)
    except Exception as e:  # noqa: BLE001
        print(f"마이홈 실패: {e}", file=sys.stderr)
        mh_rows, failed = [], failed + ["마이홈포털"]
    try:
        rows = fetch_lh(key)
    except Exception as e:  # noqa: BLE001
        print(f"LH 실패: {e}", file=sys.stderr)
        rows, failed = [], failed + ["LH"]
    today = datetime.now(KST).date()
    sh: list[dict] = []
    try:
        sh = sh_items(get_text(SH_RSS, encoding="euc-kr"), today)
    except Exception as e:  # noqa: BLE001
        print(f"SH 실패: {e}", file=sys.stderr)
        failed.append("SH")
    gh: list[dict] = []
    for code, page in GH_LISTS:
        try:
            gh += gh_items(get_text(f"{GH_BASE}/{code}/{page}"), code, today)
        except Exception as e:  # noqa: BLE001
            print(f"GH {code} 실패: {e}", file=sys.stderr)
            if "GH" not in failed:
                failed.append("GH")
    carried: dict[str, list[dict]] = {}
    stale: list[str] = []
    if failed:
        prev, prev_at = load_prev()
        carried = {n: carry_over(prev, n, today) for n in failed}
        fresh = prev_at is not None and datetime.now(KST) - prev_at < FRESH
        stale = [] if fresh else failed
        kept = ", ".join(f"{n} {len(v)}개" for n, v in carried.items())
        # GitHub Actions 화면에 노란 경고로 보입니다 (실행은 성공으로 끝나도 놓치지 않도록).
        print(f"::warning::받기 실패 → 직전 공고 유지{' (최근 목록이라 앱에는 안내 안 함)' if fresh else ''}: {kept}")
    feed = build(rows, datetime.now(KST), mh_rows, sh, gh, carried, stale)
    if not feed["items"]:
        print("공고를 하나도 받지 못했습니다. 키 승인 여부와 응답 형식을 확인하세요.", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(feed, f, ensure_ascii=False, indent=1)
    orgs = {}
    for i in feed["items"]:
        orgs[i["org"]] = orgs.get(i["org"], 0) + 1
    stale = f", 직전 유지 {feed['stale']}" if feed.get("stale") else ""
    print(f"{out}: 공고 {len(feed['items'])}개 (마이홈 {len(mh_rows)}줄, LH {len(rows)}줄, SH {len(sh)}, GH {len(gh)}{stale}) 기관별 {orgs}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
