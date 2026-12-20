"""
GameDil — 설정

목적: 스팀 게임 할인과 최저가를 한눈에 모아서 보여준다.
"""
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE_DIR = os.environ.get("SITE_DIR") or os.path.join(ROOT, "site")
DB_PATH = os.environ.get("DB_PATH") or os.path.join(ROOT, "data", "steam.sqlite3")

SITE_NAME = "GameDil"
SITE_TAGLINE = "게임 할인과 최저가를 한눈에"
# 절대 URL(사이트맵·canonical·og:url)에 쓴다. GitHub Actions 에서 주입한다.
# 비어 있으면 상대 경로로만 동작한다 (로컬 테스트용).
SITE_URL = os.environ.get("SITE_URL", "")

# ---- 검색엔진 소유 확인 ----
# 구글 서치콘솔 / 네이버 서치어드바이저가 "이 사이트가 네 것인지" 확인하는 코드.
# 각 사이트에서 'HTML 태그' 방식을 고르면 content="..." 안의 문자열을 주는데,
# 그 문자열만 GitHub 저장소 Settings > Secrets and variables > Actions > Variables 에
# 아래 이름으로 넣으면 된다. 비어 있으면 태그가 아예 나가지 않는다.
GOOGLE_VERIFY = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()
NAVER_VERIFY = os.environ.get("NAVER_SITE_VERIFICATION", "").strip()

# ---- 웹 분석 (Google Analytics 4) ----
GA_TRACKING_ID = os.environ.get("GA_TRACKING_ID", "G-SVXW1DG02M").strip()
# 자체 통합 분석 (/Users/Work/analytics). 주소를 비우면 태그를 넣지 않는다.
ANALYTICS_SRC = os.environ.get("ANALYTICS_SRC", "https://toksem.com/_t/t.js").strip()
ANALYTICS_SITE = os.environ.get("ANALYTICS_SITE", "gamedil").strip()

# UTC 날짜 차이 0~2일(정확한 48시간 제한 아님)인 가격/무료 상태만 추천 후보로 공개.
EDITORIAL_MAX_PRICE_AGE_DAYS = 2
NEW_RELEASE_DAYS = 30
# 홈 할인 추천: (할인율 이상, 긍정률 이상, 전체 리뷰 이상). 앞 단계로 8칸이 안 차면
# 다음 단계를 덧붙인다. 가격 신선도·한국어·비성인·출시 본편은 어느 단계에서도 완화하지 않고,
# 마지막 단계로도 모자라면 있는 만큼만 보여준다. 2026-10-29 사본(가격 일괄 확인 후)
# 실측 후보 5 / 12 / 25 / 35개 — 평가 수집이 채워지면 다시 센다.
DEAL_TIERS = ((50, 85, 300), (30, 80, 100), (20, 75, 50), (20, 70, 30))

# ---- 스팀 API ----
CC = "kr"
# Steam Store API 언어 코드는 korean 이 아니라 koreana 다.
# 잘못된 값은 설명이 독일어 등 다른 언어로 섞여 들어오는 원인이 된다.
LANG = "koreana"
REQUEST_DELAY = 1.5      # 스팀 appdetails 는 요청수 제한이 있다. 줄이지 말 것.
TIMEOUT = 20
MAX_RETRY = 2

# 홈의 트렌드 섹션에 쓰는 보조 신호. appdetails 와 달리 후보 게임에만 붙인다.
# 전체 게임에 매번 요청하면 수집 시간이 폭증하므로, 검증된 인기/할인 후보만 갱신한다.
PLAYERS_URL = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
REVIEWS_URL = "https://store.steampowered.com/appreviews/{appid}"
# 평가 요약(등급·긍정률·총수). appreviews 가 막힌 뒤 쓰는 공식 Web API (키 불필요).
STORE_ITEMS_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1"
SIGNAL_REQUEST_DELAY = 0.8
# 우선 후보(약 180개)를 매 실행 전부 확인하고 남는 자리로 나머지를 순환한다.
# 0.8초 × 250 ≈ 3.3분. 100개일 때보다 실행당 약 2분 늘어난다.
PLAYER_SIGNAL_LIMIT = 250
# 이 시간 안에 '성공'한 동접만 화면에 보여준다. 하루 2회 수집이므로 한 번 실패해도 버틴다.
PLAYER_FRESH_HOURS = 24
# 한국 판매 상위 목록이 이보다 오래되면 홈에 보여주지 않는다.
TOP_SELLERS_MAX_AGE_HOURS = 48
# 0.8초 간격이라 150개 ≈ 2분. 할인 게임 평가가 비면 추천에 오르지 못한다.
REVIEW_SIGNAL_LIMIT = 150
REVIEW_SIGNAL_MAX_CONSECUTIVE_ERRORS = 3

# ---- 최근 30일 평가 (상세 페이지 보조 정보) ----
# appreviews 를 filter=recent(작성 시각 내림차순)로 페이지 조회하고, 각 리뷰의
# timestamp_created 로 30일 경계를 직접 계산한다. query_summary/day_range 는 쓰지 않는다.
# 요청 예산: 한 실행 최대 RECENT_REVIEW_PAGE_BUDGET 요청 × SIGNAL_REQUEST_DELAY(0.8초)
# ≈ 3분 이내. 경계에 닿기 전에 한도에 걸린 게임은 '완전 집계'로 저장하지 않는다.
RECENT_REVIEW_DAYS = 30
RECENT_REVIEW_PER_PAGE = 100          # appreviews num_per_page 최대값
RECENT_REVIEW_MAX_PAGES = 20          # 게임당 최대 20쪽 = 리뷰 2,000개까지 완전 집계 가능
RECENT_REVIEW_PAGE_BUDGET = 200       # 한 실행 전체 요청 상한
RECENT_REVIEW_GAME_LIMIT = 40         # 한 실행에서 시도할 최대 게임 수
RECENT_REVIEW_MIN_TOTAL = 50          # 후보: 전체 리뷰가 이 이상인 한국어 출시 게임
RECENT_REVIEW_REFRESH_HOURS = 60      # 같은 게임 재시도 최소 간격(하루 2회 실행 → 약 3일 주기)
RECENT_REVIEW_LIMIT_COOLDOWN_DAYS = 7 # 페이지 한도에 걸린 대작은 이 기간 동안 건너뛴다
RECENT_REVIEW_MIN_SAMPLE = 10         # 미만이면 긍정률 대신 '표본 적음'과 실제 수만 표시
RECENT_REVIEW_MAX_AGE_DAYS = 7        # 이보다 오래된 집계는 화면에 내지 않는다
# 실패 1건은 재시도 대기 포함 약 19초. Steam 장애 시 후보 40개를 다 돌면 12분을 태우므로
# 연속 실패가 이만큼이면 이번 실행의 최근 평가 수집을 멈춘다.
RECENT_REVIEW_MAX_CONSECUTIVE_ERRORS = 3

# 한 실행에서 상세조회할 최대 게임 수.
# REQUEST_DELAY(1.5초)를 지키므로 800개 = 약 20분. Actions 단일 잡 상한은 6시간이고
# 공개 저장소는 실행 시간이 무료라서 여기를 늘리는 데 드는 돈은 없다.
# 제약은 '속도'(스팀 rate limit → REQUEST_DELAY 로 이미 대응)가 아니라 '실행 시간'이다.
MAX_APPS_PER_RUN = 800
# 그중 '오래 갱신 안 된 기존 게임'에 최소한 배정할 몫.
# 이게 없으면 신규 발견이 목록을 다 차지해서 기존 게임 이력이 얼어붙는다.
REFRESH_QUOTA = 0.25     # 25% 는 기존 게임 갱신에 쓴다
# 위 상세 갱신만으로는 1만 5천 개가 한 바퀴 도는 데 약 38일이 걸려서, 끝난 할인이
# 홈 추천에 한 달씩 남았다(2026-10-29 라이브: 할인 섹션 8개 전부 오래된 가격).
# 가격만은 여러 게임을 한 요청으로 확인할 수 있으므로 매 실행 따로 돌린다.
PRICE_BATCH_SIZE = 100       # 한 요청 appid 수. 600개도 응답했지만(실측) 여유를 둔다
PRICE_REFRESH_LIMIT = 3000   # 한 실행 최대 30요청 ≈ 1분. 한국어 출시 유료작이 먼저다

# ---- 신규 개척 ----
# featuredcategories 는 상점 첫 화면 큐레이션이라 페이징이 없다.
# 그래서 그것만으로는 '알게 되는' 게임이 150~250개에서 영구히 멈춘다
# (실측: 1일차 61개 → 2일차 120개 = 찾을 수 있는 걸 거의 다 찾은 것).
#
# GetAppList 는 스팀 전체 appid(약 25만)를 한 번에 무료로 준다. 다만 각 게임의
# 한국어/가격을 알려면 appdetails 를 개별 호출해야 하고 그건 1.5초에 하나다
# (25만 = 104일). 그래서 한 번에 다 가져오지 않고 매 실행 조금씩 개척한다.
# DB 는 지워지지 않는 누적 자산이므로 이 방식이 성립한다.
EXPLORE_QUOTA = 0.55     # 남은 예산의 대부분을 미탐색 appid 에 쓴다
# 전체 목록 엔드포인트 후보. 첫 배포에서 v2/ 가 404 를 돌려줬다(실측).
# 어느 형태가 살아 있는지 이 환경에서 검증할 수 없어서(프록시 차단) 하나에 걸지 않고
# 순서대로 시도한다. 성공한 URL 을 로그에 남기므로 다음엔 바로 알 수 있다.
APPLIST_URLS = [
    "https://api.steampowered.com/ISteamApps/GetAppList/v0002/?format=json",
    "https://api.steampowered.com/ISteamApps/GetAppList/v2/?format=json",
    "https://api.steampowered.com/ISteamApps/GetAppList/v2",
    "https://api.steampowered.com/ISteamApps/GetAppList/v1/?format=json",
]

# 위가 전부 실패해도 개척이 멈추면 안 된다.
# 스팀 appid 는 대체로 순차 배정이라 '큰 번호 = 최근 등록'이다. 그래서 목록 없이도
# 우리가 아는 가장 큰 appid 위쪽부터 번호를 훑어 내려오면 최신 게임을 만난다.
# 이름 사전탈락을 못 써서 헛호출이 늘지만, 실패한 appid 는 probed 에 남아
# 다시 부르지 않으므로 낭비는 1회씩뿐이다.
# 훑기 시작점을 '아는 최대 appid 보다 위'로 잡으면 안 된다.
# 첫 시도에서 +20,000 위에서 시작했다가 440개 중 8개만 건졌다(적중률 1.8%, 실측).
# 그 구간은 번호만 배정되고 아직 공개되지 않은 앱이라 appdetails 가 전부 실패한다.
# 아는 최대 appid 는 큐레이션이 준 '오늘 나온 신작'이므로, 거기서부터 아래로 훑어야
# 실제로 공개된 앱을 만난다. 새 게임은 큐레이션이 계속 물어다 주므로 천장은 알아서 오른다.
EXPLORE_NUMERIC_MARGIN = 0

# 스팀 appid 는 10 단위로 배정된다. 보유 게임 216개가 100% 10의 배수였고,
# 헛호출 870건 중 792건(91%)이 10의 배수가 아닌 번호였다 — 존재할 수 없는 번호를
# 부르고 있었던 것이다. 1씩 훑으면 호출의 90%가 그냥 버려진다.
# 10씩 훑으면 같은 구간에서 적중률이 1.8% → 20.5% 가 된다(같은 데이터로 재계산).
EXPLORE_STEP = 10

# 개척 순서: appid 내림차순 = 최근 등록된 것부터.
# 이 사이트의 무기가 '가장 먼저'이므로 오래된 appid 부터 파면 방향이 어긋난다.
EXPLORE_NEWEST_FIRST = True

# appdetails 를 아끼기 위한 이름 기반 사전 탈락.
# 호출이 유일한 희소 자원이라, 이름만 봐도 게임이 아닌 것은 부르지 않는다.
# 주의: 'Demo' 는 우리가 찾는 대상이므로 절대 넣지 말 것.
SKIP_NAME_WORDS = (
    "soundtrack", "ost", " sdk", "dedicated server", "trailer", "teaser",
    "artbook", "art book", "wallpaper", "digital deluxe upgrade",
    "season pass", "bonus content", "upgrade pack", "playtest", "play test",
    "플레이테스트",
)

# ---- 발견 경로 ----
# 어느 목록에서 나왔는지 태그를 유지한다 (신작인지 할인인지 구분해야 하므로)
FEATURED_URL = "https://store.steampowered.com/api/featuredcategories/?cc={cc}&l={lang}"
APPDETAILS_URL = "https://store.steampowered.com/api/appdetails"

# featuredcategories 응답의 버킷 이름 → 우리 태그
BUCKETS = {
    "new_releases": "신작",
    "coming_soon": "출시예정",
    "specials": "할인",
    "top_sellers": "인기",
}

# 항상 추적할 게임 (스팀 상점 URL 의 /app/<숫자>/ 가 앱ID)
SEED_APPIDS = [730, 578080, 1245620, 1091500, 292030, 413150, 553850, 367520,
               # 콜 오브 듀티 공통 실행 앱. MW4·블랙 옵스·워존 동접이 개별 작품이 아니라 여기로 집계된다.
               # 이 숫자를 개별 작품(MW4 4435490 등) 동접으로 옮기지 않는다.
               1938090]

# 인디 추천 맨 앞에 올릴 게임. until 은 한국 시간 그날까지 포함.
# 여기 적으면 수집 대상(SEED_APPIDS)에도 자동으로 들어가고, 날짜가 지나면 자동으로 빠진다.
# 아직 수집되지 않은 게임은 빈 카드를 만들지 않고 수집된 뒤부터 보인다.
INDIE_PICKS = [
    {"appid": 4228920, "until": "2026-10-30"},  # No More Slimes!!
]
SEED_APPIDS += [p["appid"] for p in INDIE_PICKS if p["appid"] not in SEED_APPIDS]

# ---- 추천 후보 판정 ----
# 추천 목록에 띄울 기준. 취향에 맞게 바꾸면 된다.
REQUIRE_KOREAN = True    # 한국어 지원 안 하면 추천 목록에서 제외
BROADCAST_MAX_PRICE = 80000   # 이 가격 넘으면 후보에서 빼기 (0 = 제한 없음)

# ---- 역대최저 표기 정직성 ----
# 관측 일수가 이보다 짧으면 '역대 최저'라고 말하지 않는다.
# 스팀 대형 세일은 계절 주기(여름/겨울)라서, 한 사이클을 못 본 상태의
# '역대 최저'는 거짓이 될 수 있다.
MIN_DAYS_FOR_ATL = 60

# 최저가 배지를 아예 달지 않는 문턱. 관측 2일차에 "2일 최저"를 초록 배지로 달면
# 사실상 "수집 후 가격이 안 바뀌었다"는 뜻인데 진짜 역대최저처럼 보인다.
# 30일은 스팀 주말/미드위크 세일이 최소 한 번은 지나가는 길이다.
MIN_DAYS_FOR_LOW = 30

SKIP_FREE_IN_PRICE = True   # 무료 게임은 가격 추적에서 제외 (추천 후보에는 포함)

# ---- 무엇을 '보관'할지 ----
# 개척은 넓게 하되 저장은 좁게 한다.
# 스팀 전체를 다 보관하면 게임 10만 개 → 상세 페이지 10만 장이 되고,
# 그건 GitHub Pages 빌드 시간과 DB 커밋 크기 양쪽에서 무너진다.
#
# 이 사이트가 보여주는 것은 '한국어로 할 수 있는 게임'이다. 그래서
# 한국어 지원 / 데모 있음 / 출시예정 / 상점 큐레이션에 걸린 것만 남기고
# 나머지(한국어 없고 데모도 없는 옛 게임)는 probed 에 표시만 하고 버린다.
# 어차피 화면에 나가지 않는 것들이라 버려도 사이트가 잃는 게 없다.
KEEP_ONLY_RELEVANT = True

# 홈의 '전체에서 찾기' 격자에 서버가 미리 그려두는 카드 수 상한.
# 무제한이면 게임 9천개에서 index.html 이 6.9MB 가 된다(실측). 그건 모바일에서
# 열리지 않는다. 더 좁은 목록은 상단 메뉴의 랜딩 페이지가 담당한다.
MAX_INDEX_CARDS = 240

# 최근 가격 인하 판정 기준일
RECENT_DROP_DAYS = 7

# ---- 미디어 백필 ----
# 상세 페이지 트레일러(movie_mp4)가 비어 있는 기존 게임을 점진적으로 재수집한다.
# 스팀 appdetails 요청 제한(1.5초 딜레이) 하에서 60개 = 약 90초(1.5분).
# Actions 총 45분 제한 중 일반 수집(~20분) 후에도 여유 시간(약 20분 버퍼)을 충분히 남기면서,
# 현재 약 1,120개의 미확인 대상을 하루 2회 실행 기준 약 9~10일 안에 안전하게 백필 완료한다.
MEDIA_BACKFILL_LIMIT = 60

# ---- 운영 상태 품질 경고 기준 ----
# 가격 이력이 전혀 없는 게임 비율 상한 (기본 30% 초과 시 경고)
STATUS_WARN_NO_PRICE_RATIO = 0.30
# 미디어(트레일러) 미확인 게임 비율 상한 (기본 40% 초과 시 백필 안내 경고)
STATUS_WARN_UNCHECKED_MEDIA_RATIO = 0.40

# ---- 검색 별칭 ----
# Steam 이름이 영문인 인기작을 한국어로 찾을 수 있게 하는 검색용 키(화면에는 안 보인다).
# 띄어쓰기는 검색 시 무시하므로 한 가지만 적는다. 새 별칭은 '결과 없음' 검색어를 보고 추가한다.
SEARCH_ALIASES = {
    730: ["카운터 스트라이크 2", "카스2"],
    578080: ["배틀그라운드", "배그"],
    553850: ["헬다이버즈 2"],
    1245620: ["엘든 링"],
    413150: ["스타듀 밸리"],
    381210: ["데드 바이 데이라이트", "데바데"],
    1174180: ["레드 데드 리뎀션 2", "레데리2"],
    367520: ["할로우 나이트"],
    892970: ["발헤임"],
    108600: ["프로젝트 좀보이드", "좀보이드"],
    374320: ["다크 소울 3", "다크소울3"],
    1808500: ["아크 레이더스"],
    275850: ["노 맨즈 스카이"],
    648800: ["래프트"],
    814380: ["세키로"],
    1144200: ["레디 오어 낫"],
    2246340: ["몬스터 헌터 와일즈", "몬헌 와일즈"],
    1426210: ["잇 테이크 투"],
    1222140: ["디트로이트 비컴 휴먼"],
    294100: ["림월드"],
    2183900: ["스페이스 마린 2"],
    3764200: ["바이오하자드 레퀴엠"],
    570940: ["다크 소울 리마스터"],
    1057090: ["오리와 도깨비불", "오리 앤 더 윌 오브 더 위스프"],
    1817070: ["마블 스파이더맨 리마스터"],
    335300: ["다크 소울 2"],
    2001120: ["스플릿 픽션"],
    1145350: ["하데스 2"],
    1203620: ["인슈라우디드"],
    546560: ["하프라이프 알릭스"],
    2483190: ["포르자 호라이즌 6"],
    728880: ["오버쿡 2", "오버쿡드 2"],
    1364780: ["스트리트 파이터 6", "스파6"],
    620980: ["비트 세이버"],
    3008130: ["다잉 라이트 더 비스트"],
    1282100: ["렘넌트 2"],
    1850570: ["데스 스트랜딩"],
    1621690: ["코어 키퍼"],
    2531310: ["라스트 오브 어스 파트 2", "라오어2"],
    881020: ["그랑블루 판타지 리링크"],
    1462040: ["파이널 판타지 7 리메이크", "파판7 리메이크"],
    3357650: ["프라그마타"],
    2000950: ["콜 오브 듀티 모던 워페어"],
    2369390: ["파 크라이 6"],
    2909400: ["파이널 판타지 7 리버스", "파판7 리버스"],
    4080220: ["FC 27", "피파 27"],
}
