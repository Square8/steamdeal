# 겜젠다 YouTube → GameDil 연결 검토 · 2026-12-09 KST

**첫 실험은 롱폼 3편에 기존 GameDil 페이지를 연결하는 방식이 적합하다.** 영상에서 약속한 정보를 클릭 직후 보여 주고, 설명란의 링크 이름에 GameDil과 혜택을 적는다.

## 연결과 문구

| 영상 | 추천 동선 | 설명란에 쓸 문구 |
| --- | --- | --- |
| 게임 1개 소개 | 롱폼 → 해당 게임 상세 | 영상 속 게임의 현재 가격·한국어 지원·가격 이력 보기 (게임딜) |
| 예산·할인·무료 테마 | 롱폼 → 해당 조건의 기존 목록 | 지금 1만원 이하인 한국어 스팀 게임 보기 (게임딜) |
| 이번 영상에서 고른 게임 여러 개 | 롱폼 → 설명의 게임별 상세 링크, 또는 반복 수요가 확인되면 그 영상의 목록 | 영상에 나온 게임의 가격 확인 (게임딜) |
| 숏츠 | 같은 주제 롱폼을 관련 동영상으로 연결 → 롱폼 설명란의 GameDil 링크. 이어 볼 롱폼이 없으면 채널 프로필의 링크 | 자세한 가격 정보는 관련 영상 설명란에서 확인할 수 있어요. 프로필을 가리킬 때는 ‘채널 프로필의 게임딜 링크에서 가격을 확인할 수 있어요.’ |

- YouTube 숏츠 설명·댓글의 외부 URL은 클릭되지 않는다. 롱폼 외부 링크 및 숏츠 관련 동영상에는 채널 고급 기능이 필요하다. 관련 동영상은 같은 채널의 공개·일부 공개 영상이고, 채널 프로필 링크는 클릭할 수 있다. 겜젠다 채널의 고급 기능 상태는 미확인이다. [링크 정책](https://support.google.com/youtube/answer/13748639?hl=ko) · [숏츠 관련 동영상](https://support.google.com/youtube/answer/14075157?hl=ko)
- 구매 의도가 강한 영상은 ‘Steam 상점 바로가기’를 별도로 함께 제공하면 시청자가 동선을 고를 수 있다. 여러 작품을 소개한 영상에서 테마 목록을 쓸 때는 ‘지금 조건에 맞는 전체 목록’임을 명시한다. GameDil 메인은 채널 프로필의 상시 탐색 링크로 쓴다.
- UTM을 붙인 홈·Ori 상세·예산+최저가 핫딜·1만원 이하·무료 배포의 HTTP 200과 URL 파라미터를 확인했다. Ori 상세에 가격 확인 정보와 Steam 이동 버튼이 있다. 표시 문구는 가격 이력이 비교하는 범위에 맞춰 ‘GameDil 관측 최저가’ 또는 ‘가격 이력’을 쓴다. [상세 링크 예시](https://gamedil.com/game/1057090.html?utm_source=youtube&utm_medium=video&utm_campaign=gamegenda_pilot&utm_content=long_example) · [1만원 이하 링크 예시](https://gamedil.com/under-10000.html?utm_source=youtube&utm_medium=video&utm_campaign=gamegenda_pilot&utm_content=long_example) · [프로필 링크 예시](https://gamedil.com/?utm_source=youtube&utm_medium=video&utm_campaign=gamegenda_pilot&utm_content=channel_profile)

## 운영과 측정

1. **첫 3편을 시험한다.** `utm_source=youtube`, `utm_medium=video`, `utm_campaign=gamegenda_pilot`, `utm_content=long_<영상ID>`를 쓴다. 프로필 링크는 `channel_profile`로 구분한다. 숏츠와 롱폼이 같은 설명란 URL을 공유하면 사이트에서 유입 전 숏츠까지 영상별로 분리할 수 없다. [GA4 수동 캠페인 측정 기준](https://support.google.com/analytics/answer/11242870?hl=ko)
2. **같은 기간의 분자·분모를 본다.** 게시 후 첫 7일 기준으로 롱폼 조회수와 UTM 세션 수, GameDil에서 Steam 상점으로 이동한 세션 수를 본다. 조회 1,000회당 GameDil 세션은 유입 비교 지표로 쓴다. GameDil 세션 중 Steam 이동은 탐색 이후 행동이며, 상점 구매는 이 데이터로 확인할 수 없다. 무료 배포의 Epic·GOG 이동은 Steam 이벤트에 포함되지 않는다.
3. **정리 노트는 유입이 나온 테마 한 편부터 만든다.** 영상의 게임 AppID와 소개 순서, 제작자가 실제로 확인한 한 줄 코멘트만 저장한다. 원화 가격·확인 시각·한국어·가격 이력은 기존 GameDil 빌드 데이터를 쓴다. 같은 테마 영상에서 반복 유입이 나오면 JSON 한 묶음으로 페이지를 생성할 수 있다. AI 요약이 필요해지는 경우에만 영상별 메모를 한 번 가공해 저장하고, 가격·할인 갱신은 기존 수집 흐름에서 처리한다.

**검증 범위.** 임시 DB에서 `test_campaign_urls.py`와 `test_steam_click_tracking.py` 통과. UTM 보존과 로컬 `steam_store_click` 생성까지 확인했다. 실제 플랫폼 게재 및 운영 GA4 수신은 검토 범위 밖이다. [기존 캠페인 기록](first-campaign.md)
