# 청년 주택 공고 목록 (미래 탭)

앱은 공고 API 를 직접 부르지 않습니다. 이 폴더의 스크립트가 몇 시간마다 마이홈포털·LH 공고를 받아
`housing.json` 한 파일로 만들고, GitHub Pages 가 그 파일을 공개합니다. 앱은 그 파일만 받아
기기 안에서 지역·청년 대상·접수 중인 것만 고릅니다.

- 인증키는 GitHub 비밀값(Secrets)에만 둡니다. 앱·저장소 파일·결과 파일에는 들어가지 않습니다.
- 사용자 정보는 어디로도 보내지 않습니다. 앱은 공개 파일을 내려받기만 합니다.
- 출처 (둘 다 공공데이터포털, 이용허락범위 제한 없음, 같은 인증키):
  - 마이홈포털 공공주택 모집공고(국토교통부, 15108420, `rsdtRcritNtcList`): LH + 지방 공사. 주 출처
  - LH 분양임대공고문(15058530): 마이홈에 없는 LH 공고만 보탭니다 (제목으로 중복 제거, 정정공고는 원래 공고를 대체)
- 2026.12 확인 결과 마이홈에는 LH·전북개발공사·안양도시공사·경상북도개발공사 공고가 있고 SH·GH 공고는 없었습니다. 그래서:
  - SH: 공식 RSS (`rssNoticeWrite.do`, EUC-KR). 공지 게시판이라 '모집' 제목만, 발표·안내문 제외, 최근 45일. 마감일 없음
  - GH: 주택청약·임대센터 목록 `apply.gh.or.kr/sb/sr/sr7150`(임대주택)·`sr7155`(매입임대). robots.txt `Allow: /*`.
    www.gh.or.kr 은 robots.txt 가 전부 막아 읽지 않음. 마감일 없는 상시 모집은 60일까지
  - 서울시 청년안심주택·부산도시공사: 공식 API·RSS 가 없어 앱에서 원문 게시판 링크만 (lib/future/housing_feed.dart `housingLinks`)
  - 인천도시공사: 공식 API(15149725, 공공누리 제2유형: 출처표시·상업적 이용 금지) — 활용신청 후 추가 예정
- 웹에서 읽을 때는 User-Agent 로 이름(nara-housing-feed)과 저장소 주소를 밝히고, 제목·날짜·상태·링크만 저장합니다.
- 운영 기관: 공개 저장소 github.com/yonghuun/nara-housing-feed (3시간마다), 주소 https://yonghuun.github.io/nara-housing-feed/housing.json
- 공공데이터포털이 가끔 응답하지 않습니다 (2026-12-20~21 GitHub 러너에서 마이홈·LH 연결 실패가 여러 번).
  한 출처가 실패하면 그 출처는 직전에 올린 목록(`PREV_FEED_URL`, 기본 Pages 주소)의 공고를 유지하고(마감 지난 것은 뺌),
  결과 파일에 `"stale": ["마이홈포털", …]` 를 적고, Actions 화면에 노란 경고를 남깁니다. 모든 출처가 비면 실패로 끝나 이전 목록이 그대로 남습니다.

## 국내 Mac 수집 (2026-12-21~)

공공데이터포털(마이홈·LH)이 GitHub 서버(해외)의 접속을 받지 않아 마이홈·LH 공고가 빠지는 일이 생겨서,
국내 Mac 에서도 받습니다. GitHub 작업은 그대로 3시간마다 돌고, 못 받은 출처는 Mac 결과를 이어받습니다.

- `mac/collect.sh`: 키체인의 인증키로 모든 출처를 받아 공개 저장소 릴리스 `data` 의 `housing.json` 으로 올리고 GitHub 작업을 실행
- `mac/install.sh`: launchd 예약 설치 (3시간마다, 로그 `~/Library/Logs/nara-housing-feed.log`). `install.sh remove` 로 지움
- 인증키는 키체인에만: `security add-generic-password -s nara-housing-feed -a LH_SERVICE_KEY -w` (입력은 직접)
- Mac 이 꺼져 있거나 잠자는 동안은 마지막 Mac 결과를 유지하고(마감 지난 것은 뺌) SH·GH 만 새로 받습니다. 깨어나면 바로 다시 받습니다.

## 처음 한 번 설정 (계정이 필요한 단계는 직접)

1. **인증키**: 공공데이터포털(data.go.kr) 가입 → 'LH 분양임대공고문 조회 서비스' 활용신청 → 마이페이지에서 일반 인증키(Decoding) 확인.
2. **GitHub 로그인**: 터미널에서 `gh auth login`.
3. **공개 공고 저장소 만들기**: 앱 저장소(비공개, 로컬)와 따로, 이 폴더만 담은 공개 저장소를 만듭니다.
   - `tool/feed/` 를 그대로 넣고, `housing-feed.yml` 을 `.github/workflows/housing-feed.yml` 로 복사.
4. **비밀값 등록**: 저장소 Settings → Secrets and variables → Actions → `LH_SERVICE_KEY` (또는 `gh secret set LH_SERVICE_KEY`).
5. **Pages 켜기**: Settings → Pages → Source 를 'GitHub Actions' 로.
6. **한 번 실행**: Actions → housing-feed → Run workflow. 성공하면 `https://<아이디>.github.io/<저장소>/housing.json` 이 생깁니다.
7. **앱에 주소 넣기**: `lib/future/housing_feed.dart` 의 `housingFeedUrl` 기본값을 그 주소로.

## 로컬에서 확인

```bash
python3 -I tool/feed/test_build_housing_feed.py          # 변환 검증 (API 안 부름)
LH_SERVICE_KEY=... python3 tool/feed/build_housing_feed.py /tmp/housing.json   # 실제로 받아 보기
```

처음 실제 키로 받을 때 응답 모양이 명세와 다르면 `find_list` / `to_item` 을 맞춥니다.
SH·GH 공고는 공개 API 가 없어, 각 사이트 이용 조건을 확인한 뒤 따로 검토합니다.
