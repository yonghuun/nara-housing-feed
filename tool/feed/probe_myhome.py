"""마이홈포털 공공주택 모집공고 API 응답 모양 확인용 (한 번만 씀). 키는 출력하지 않습니다."""
import collections
import json
import os
import urllib.parse
import urllib.request

key = os.environ["LH_SERVICE_KEY"].strip()
base = "https://apis.data.go.kr/1613000/HWSPR02/rsdtRcritNtcList"
q = urllib.parse.urlencode({"serviceKey": key, "numOfRows": 100, "pageNo": 1})
raw = None
for attempt in range(3):
    try:
        with urllib.request.urlopen(f"{base}?{q}", timeout=90) as r:
            raw = r.read().decode("utf-8")
        break
    except Exception as e:  # noqa: BLE001
        print("attempt", attempt + 1, "failed:", type(e).__name__, str(e).replace(key, "***")[:120])
if raw is None:
    raise SystemExit(1)
print("bytes", len(raw), "starts", raw[:60].replace(key, "***"))
try:
    d = json.loads(raw)
except ValueError:
    print(raw[:1500].replace(key, "***"))
    raise SystemExit(0)


def walk(o, path="", depth=0):
    if depth > 4:
        return
    if isinstance(o, dict):
        for k, v in o.items():
            print("  " * depth + f"{path}/{k}: {type(v).__name__}" + (f" = {str(v)[:60]}" if not isinstance(v, (dict, list)) else ""))
            walk(v, f"{path}/{k}", depth + 1)
    elif isinstance(o, list) and o:
        print("  " * depth + f"{path}[] len={len(o)}")
        walk(o[0], f"{path}[0]", depth + 1)


walk(d)


def items(o):
    if isinstance(o, list) and o and isinstance(o[0], dict) and len(o[0]) > 5:
        return o
    if isinstance(o, dict):
        for v in o.values():
            r = items(v)
            if r:
                return r
    if isinstance(o, list):
        for v in o:
            r = items(v)
            if r:
                return r
    return []


rows = items(d)
print("rows", len(rows))
for k in sorted({k for r in rows for k in r}):
    vals = collections.Counter(str(r.get(k))[:40] for r in rows)
    print(f"{k}: {len(vals)} distinct, e.g. {vals.most_common(4)}")
