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


if __name__ == "__main__":
    unittest.main()
