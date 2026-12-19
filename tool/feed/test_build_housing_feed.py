"""build_housing_feed.py 검증 (실제 API 를 부르지 않음).

  python3 -I tool/feed/test_build_housing_feed.py

아래 응답 모양은 LH API 명세의 필드 이름으로 만든 가짜 예시입니다 (실제 공고 아님).
실제 키로 처음 받아 볼 때 모양이 다르면 find_list / to_item 을 맞춰 고칩니다.
"""
import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_housing_feed as b  # noqa: E402

SAMPLE = [
    {"dsSch": [{"PG_SZ": "100"}]},
    {"resHeader": [{"SS_CODE": "Y"}], "dsList": [
        {"PAN_ID": "1", "PAN_NM": "[가짜] 서울 행복주택 청년 입주자 모집", "AIS_TP_CD_NM": "행복주택",
         "UPP_AIS_TP_NM": "임대주택", "CNP_CD_NM": "서울특별시", "PAN_SS": "접수중",
         "PAN_NT_ST_DT": "2026.12.18", "CLSG_DT": "2027.01.05", "DTL_URL": "https://apply.lh.or.kr/x?1"},
        {"PAN_ID": "2", "PAN_NM": "[가짜] 경기 국민임대 예비입주자", "AIS_TP_CD_NM": "국민임대",
         "CNP_CD_NM": "경기도", "PAN_SS": "접수마감", "PAN_NT_ST_DT": "2026.12.01", "CLSG_DT": "2026.12.10",
         "DTL_URL": "https://apply.lh.or.kr/x?2"},
        {"PAN_ID": "3", "PAN_NM": "[가짜] 신혼부부 매입임대", "AIS_TP_CD_NM": "매입임대",
         "CNP_CD_NM": "전라남도", "PAN_SS": "공고중", "PAN_NT_ST_DT": "20261217", "CLSG_DT": "20270110",
         "DTL_URL": "https://apply.lh.or.kr/x?3"},
        {"PAN_ID": "4", "PAN_NM": "상세 주소 없는 공고", "PAN_SS": "공고중"},
    ]},
]


class Test(unittest.TestCase):
    def test_find_list(self):
        self.assertEqual(len(b.find_list(SAMPLE)), 4)

    def test_build(self):
        feed = b.build(b.find_list(SAMPLE), datetime(2026, 12, 19, 9, tzinfo=b.KST))
        ids = [i["id"] for i in feed["items"]]
        self.assertEqual(ids, ["lh-1", "lh-3"])  # 마감·주소 없는 공고 제외, 최신순
        first = feed["items"][0]
        self.assertEqual(first["region"], "서울")
        self.assertEqual(first["targets"], ["청년"])
        self.assertEqual(first["applyEnd"], "2027-01-05")
        third = feed["items"][1]
        self.assertEqual(third["region"], "전남")
        self.assertEqual(third["targets"], ["신혼부부"])
        self.assertEqual(third["postedAt"], "2026-12-17")
        self.assertEqual(feed["version"], 1)

    def test_no_key_in_output(self):
        feed = b.build(b.find_list(SAMPLE), datetime(2026, 12, 19, tzinfo=b.KST))
        self.assertNotIn("serviceKey", str(feed))

    def test_ymd(self):
        self.assertEqual(b.ymd("2026.12.19"), "2026-12-19")
        self.assertEqual(b.ymd("20261219"), "2026-12-19")
        self.assertIsNone(b.ymd(""))
        self.assertIsNone(b.ymd("2026.13.40"))


MYHOME = [
    # 가짜 예시: 마이홈 필드 이름 (실제 공고 아님). 공고 하나가 단지마다 한 줄씩.
    {"pblancId": "900", "pblancNm": "20261207_[가짜] 부천시 행복주택 예비입주자 모집공고", "suplyInsttNm": "LH",
     "suplyTyNm": "행복주택", "brtcNm": "경기도", "rcritPblancDe": "20261207", "beginDe": "20261221",
     "endDe": "20261223", "url": "https://apply.lh.or.kr/m?900"},
    {"pblancId": "900", "pblancNm": "20261207_[가짜] 부천시 행복주택 예비입주자 모집공고", "suplyInsttNm": "LH",
     "suplyTyNm": "행복주택", "brtcNm": "경기도", "rcritPblancDe": "20261207", "beginDe": "20261221",
     "endDe": "20261223", "url": "https://apply.lh.or.kr/m?900"},
    {"pblancId": "901", "pblancNm": "[가짜] 청년 매입임대주택", "suplyInsttNm": "안양도시공사",
     "suplyTyNm": "매입임대", "brtcNm": "전남광주통합특별시", "rcritPblancDe": "20261215", "beginDe": "20261228",
     "endDe": "20270105", "url": "https://example.org/901"},
    {"pblancId": "902", "pblancNm": "[가짜] 마감된 공고", "suplyInsttNm": "LH", "suplyTyNm": "국민임대",
     "brtcNm": "서울특별시", "rcritPblancDe": "20261201", "endDe": "20261210", "url": "https://x/902"},
]


class TestMyhome(unittest.TestCase):
    def test_group_and_fields(self):
        items = b.myhome_items(MYHOME, b.date(2026, 12, 19))
        ids = sorted(i["id"] for i in items)
        self.assertEqual(ids, ["mh-900", "mh-901"])  # 같은 공고 두 줄은 하나로, 마감은 제외
        x = next(i for i in items if i["id"] == "mh-901")
        self.assertEqual(x["org"], "안양도시공사")
        self.assertEqual(x["region"], "전남광주")
        self.assertEqual(x["applyStart"], "2026-12-28")
        self.assertEqual(x["targets"], ["청년"])

    def test_merge_drops_same_title_from_lh(self):
        mh = b.myhome_items(MYHOME, b.date(2026, 12, 19))
        lh = [{"id": "lh-1", "title": "[가짜] 부천시 행복주택 예비입주자 모집공고", "postedAt": "2026-12-07"},
              {"id": "lh-2", "title": "[가짜] LH 에만 있는 공고", "postedAt": "2026-12-18"}]
        merged = b.merge(mh, lh)
        self.assertEqual(sorted(i["id"] for i in merged), ["lh-2", "mh-900", "mh-901"])

    def test_correction_mark_ignored_when_merging(self):
        self.assertEqual(b.norm_title("[정정공고]2026 하남시 장기전세"), b.norm_title("2026 하남시 장기전세"))

    def test_correction_replaces_original(self):
        rows = MYHOME + [{"pblancId": "903", "beforePblancId": "901", "pblancNm": "[가짜] 청년 매입임대주택 정정",
                          "suplyInsttNm": "안양도시공사", "suplyTyNm": "매입임대", "brtcNm": "경기도",
                          "rcritPblancDe": "20261218", "endDe": "20270105", "url": "https://example.org/903"}]
        ids = sorted(i["id"] for i in b.myhome_items(rows, b.date(2026, 12, 19)))
        self.assertEqual(ids, ["mh-900", "mh-903"])

    def test_build_with_both(self):
        feed = b.build(b.find_list(SAMPLE), datetime(2026, 12, 19, 9, tzinfo=b.KST), MYHOME)
        self.assertIn("마이홈포털", feed["source"])
        self.assertEqual(len(feed["items"]), 4)  # 마이홈 2 + LH 2


if __name__ == "__main__":
    unittest.main()
