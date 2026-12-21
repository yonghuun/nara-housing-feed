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


SH_RSS = """<?xml version="1.0" encoding="EUC-KR"?><rss version="2.0"><channel><title>t</title>
<item><title>[가짜] 청년 매입임대주택 입주자 모집 공고</title><link>https://www.i-sh.co.kr/x/view.do?seq=11</link>
<pubDate>Fri, 18 Dec 2026 08:19:21 +0900</pubDate></item>
<item><title>[가짜] 행복주택 예비 2차 당첨자 발표</title><link>https://www.i-sh.co.kr/x/view.do?seq=12</link>
<pubDate>Fri, 18 Dec 2026 08:19:21 +0900</pubDate></item>
<item><title>[가짜] 오래된 모집 공고</title><link>https://www.i-sh.co.kr/x/view.do?seq=13</link>
<pubDate>Mon, 01 Sep 2026 08:00:00 +0900</pubDate></item>
</channel></rss>"""

GH_HTML = """<table><tbody>
<tr><td>1</td><td>장기전세</td><td><a href="#a" class="text_cut" data-previewYn="N" data-pbancNo="931" data-pbancKndCd="01"
 data-bizTyNm="장기전세">[가짜] 장기전세주택 예비입주자 모집</a></td><td>안산시<td>파일</td><td>2026-12-11</td><td>2026-12-24<td>공고중<td>일반공고</td><td>1</td></tr>
<tr><td>2</td><td>매입임대</td><td><a href="#a" data-pbancNo="855" data-pbancKndCd="01" data-bizTyNm="매입임대">[가짜] 청년 매입임대 모집</a></td>
<td>경기도<td>파일</td><td>2026-11-27</td><td>2026-12-11<td>접수마감<td>확인</td><td>1</td></tr>
<tr><td>3</td><td>매입임대</td><td><a href="#a" data-pbancNo="852" data-pbancKndCd="01" data-bizTyNm="매입임대">&#039;26년 [가짜] 상시 모집</a></td>
<td>경기도<td>파일</td><td>2026-11-13</td><td>-<td>-<td>확인</td><td>1</td></tr>
<tr><td>4</td><td>매입임대</td><td><a href="#a" data-pbancNo="792" data-pbancKndCd="01" data-bizTyNm="매입임대">[가짜] 오래된 상시 모집</a></td>
<td>경기도<td>파일</td><td>2026-05-15</td><td>-<td>-<td>확인</td><td>1</td></tr>
</tbody></table>"""


class TestShGh(unittest.TestCase):
    def test_sh_rss_only_recruitment_recent(self):
        items = b.sh_items(SH_RSS, b.date(2026, 12, 19))
        self.assertEqual([i["id"] for i in items], ["sh-11"])
        self.assertEqual(items[0]["region"], "서울")
        self.assertEqual(items[0]["targets"], ["청년"])
        self.assertEqual(items[0]["kind"], "매입임대")
        self.assertIsNone(items[0]["applyEnd"])

    def test_gh_list(self):
        items = b.gh_items(GH_HTML, "sr7150", b.date(2026, 12, 19))
        self.assertEqual([i["id"] for i in items], ["gh-931", "gh-852"])  # 접수마감·오래된 상시 모집 제외
        self.assertEqual(items[0]["applyEnd"], "2026-12-24")
        self.assertTrue(items[0]["url"].endswith("pbancNo=931&pbancKndCd=01"))
        self.assertEqual(items[1]["title"], "'26년 [가짜] 상시 모집")  # HTML 엔티티 풀기

    def test_merge_dedupes_within_and_across(self):
        a = [{"id": "a", "title": "같은 공고"}]
        bb = [{"id": "b1", "title": "같은 공고"}, {"id": "b2", "title": "다른 공고"}, {"id": "b3", "title": "다른 공고"}]
        self.assertEqual([i["id"] for i in b.merge(a, bb)], ["a", "b2"])


class TestCarryOver(unittest.TestCase):
    """한 출처가 실패하면 직전 목록의 그 출처 공고를 유지 (가짜 공고)"""
    PREV = [
        {"id": "mh-1", "title": "[가짜] 마이홈 공고", "org": "LH", "kind": "행복주택", "region": "서울",
         "targets": ["청년"], "postedAt": "2026-12-18", "applyStart": None, "applyEnd": "2027-01-05", "url": "https://e/1"},
        {"id": "mh-2", "title": "[가짜] 마감된 마이홈 공고", "org": "LH", "kind": "행복주택", "region": "서울",
         "targets": [], "postedAt": "2026-12-01", "applyStart": None, "applyEnd": "2026-12-10", "url": "https://e/2"},
        {"id": "sh-9", "title": "[가짜] SH 공고", "org": "SH", "kind": "", "region": "서울",
         "targets": [], "postedAt": "2026-12-17", "applyStart": None, "applyEnd": None, "url": "https://e/9"},
    ]

    def test_only_that_source_and_not_closed(self):
        from datetime import date
        kept = b.carry_over(self.PREV, "마이홈포털", date(2026, 12, 21))
        self.assertEqual([i["id"] for i in kept], ["mh-1"])
        self.assertEqual(b.carry_over(self.PREV, "LH", date(2026, 12, 21)), [])

    def test_build_marks_stale_and_keeps_items(self):
        from datetime import date
        now = datetime(2026, 12, 21, 14, 0, tzinfo=b.KST)
        carried = {"마이홈포털": b.carry_over(self.PREV, "마이홈포털", date(2026, 12, 21))}
        feed = b.build([], now, [], sh=[self.PREV[2]], gh=[], carried=carried)
        self.assertEqual({i["id"] for i in feed["items"]}, {"mh-1", "sh-9"})
        self.assertEqual(feed["stale"], ["마이홈포털"])
        self.assertIn("마이홈포털", feed["source"])

    def test_fresh_carry_not_marked_stale(self):
        from datetime import date
        now = datetime(2026, 12, 21, 14, 0, tzinfo=b.KST)
        carried = {"GH": []}
        feed = b.build([], now, [], sh=[self.PREV[2]], carried=carried, stale=[])
        self.assertNotIn("stale", feed)

    def test_no_stale_key_when_all_ok(self):
        feed = b.build([], datetime(2026, 12, 21, tzinfo=b.KST), [], sh=[self.PREV[2]])
        self.assertNotIn("stale", feed)


if __name__ == "__main__":
    unittest.main()
