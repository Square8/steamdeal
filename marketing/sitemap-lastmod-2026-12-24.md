# 사이트맵 수정일·묶음 분리 — 2026-12-24

## 배경
- 구글 서치콘솔(사용자 화면): 색인 4.1천, 발견됨-미색인 19,886, 크롤링됨-미색인 3,344.
- 공개 sitemap.xml 27,106개 URL에 lastmod가 하나도 없었다(2026-11-11에 전체 동일 날짜 문제로 생략).

## 구현
- `store.py`: `games.content_changed_at` 추가. 이름·종류·소개·장르·한국어·출시·데모·무료 여부·개발사가 실제로 달라졌을 때만 저장일을 갱신. 리뷰 수·동접·이미지·영상 주소는 제외. 기존 게임은 NULL.
- `build.py`: 게임 상세 lastmod = 위 날짜와 마지막 가격 변동일 중 늦은 날. 근거가 없으면 생략. 홈·목록은 생략.
- `sitemap.xml`은 URL·순서를 그대로 유지. 같은 주소를 나눈 `sitemap-pages.xml`, `sitemap-korean.xml`, `sitemap-other.xml`을 추가 생성.
- 네이버의 사이트맵 인덱스 지원을 공식 문서로 확인하지 못해 `sitemap.xml`을 인덱스로 바꾸지 않았고, robots.txt도 그대로다.

## 검증 (운영 DB 사본)
- 전후 전체 빌드 비교: sitemap.xml, 신규 묶음 3개, editorial-picks.json 생성 시각만 차이. HTML 변경 0.
- 전체 27,106 = 목록 370 + 한국어 8,409 + 그 외 18,327, 중복 0. lastmod 4,517개(한국어 2,626 / 그 외 1,891), 서로 다른 날짜 96일.
- selftest 650 PASS, tests/test_*.py 전부 exit 0. 신규 `tests/test_sitemap_lastmod.py`.
- Steam 재조회 14개: 11개 동일, 3개 변경(장르 1, 출시일 2) — 모두 실제 값 차이.

## 배포 후 할 일
1. 서치콘솔 Sitemaps에 묶음 3개를 추가 제출(기존 sitemap.xml 유지).
2. 4주 뒤 묶음별 색인 수와 구글 유입을 비교.

## 한계
- content_changed_at은 다음 정기 수집부터 쌓인다. 그전 본문 변경일은 알 수 없다.
- lastmod와 묶음 분리는 재방문 판단과 측정을 돕는 것이며 색인 증가를 보장하지 않는다.
