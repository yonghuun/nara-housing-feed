# 청년 주택 공고 목록 (미래 탭)

앱은 공고 API 를 직접 부르지 않습니다. 이 폴더의 스크립트가 몇 시간마다 LH 공고를 받아
`housing.json` 한 파일로 만들고, GitHub Pages 가 그 파일을 공개합니다. 앱은 그 파일만 받아
기기 안에서 지역·청년 대상·접수 중인 것만 고릅니다.

- 인증키는 GitHub 비밀값(Secrets)에만 둡니다. 앱·저장소 파일·결과 파일에는 들어가지 않습니다.
- 사용자 정보는 어디로도 보내지 않습니다. 앱은 공개 파일을 내려받기만 합니다.
- 출처: LH 분양임대공고문 조회 서비스 (공공데이터포털 15058530, 이용허락범위 제한 없음). 앱 화면에 출처와 원문 링크를 표시합니다.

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
마이홈포털 공공주택 모집공고 API(15108420)는 응답 필드 명세를 확인한 뒤 두 번째 출처로 붙일 예정입니다.
