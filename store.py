"""저장소. 게임 정보 + 일별 가격 이력."""
import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone

import config
import editorial

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    appid         INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    app_type      TEXT,
    tag           TEXT,            -- 신작 / 출시예정 / 할인 / 인기 / 고정
    header_image  TEXT,
    description   TEXT,
    genres        TEXT,
    korean        INTEGER DEFAULT 0,
    coming_soon   INTEGER DEFAULT 0,
    release_text  TEXT,
    release_date  TEXT,            -- YYYY-MM-DD (파싱 성공 시)
    has_demo      INTEGER DEFAULT 0,
    demo_appid    INTEGER,
    is_free       INTEGER DEFAULT 0,
    adult         INTEGER DEFAULT 0,   -- 성적 콘텐츠. 기본 화면에서 감춘다
    review_count  INTEGER DEFAULT 0,   -- 인지도 대리 지표
    review_score  INTEGER DEFAULT 0,
    review_desc   TEXT,
    review_positive INTEGER DEFAULT 0,
    review_negative INTEGER DEFAULT 0,
    reviews_checked_at TEXT,
    players_current INTEGER DEFAULT 0,
    players_previous INTEGER DEFAULT 0,
    players_checked_at TEXT,       -- 마지막 조회 '시도' 시각 (실패 포함). 순환 순서에만 쓴다
    players_success_at TEXT,       -- 마지막 '유효 성공' 시각. 화면 표시는 이것만 믿는다
    players_status  TEXT,          -- ok / unavailable(통계 미제공) / error(통신·형식 오류)
    -- 최근 30일 평가. total/positive/computed_at 은 '완전 집계'가 성공했을 때만 갱신한다.
    -- attempt_at/status 는 매 시도마다 갱신(complete/limit/budget/error).
    recent_review_total INTEGER,
    recent_review_positive INTEGER,
    recent_review_computed_at TEXT,
    recent_review_attempt_at TEXT,
    recent_review_status TEXT,
    developer     TEXT,
    -- '이게 무슨 게임인가'에 답하는 것들. appdetails 응답에 이미 들어 있어
    -- 추가 호출 없이 얻는다. screenshots 는 줄바꿈으로 이어붙인 URL 목록.
    screenshots   TEXT,
    movie_mp4     TEXT,
    movie_webm    TEXT,
    movie_poster  TEXT,
    media_checked_at TEXT,
    -- 상세 본문(이름·소개·출시·한국어 등)이 실제로 바뀐 날. 사이트맵 lastmod 의 근거다.
    -- 이 칼럼이 생기기 전 변경은 알 수 없으므로 NULL 로 둔다.
    content_changed_at TEXT,
    -- 가격을 '관측한' 첫/마지막 날. 가격 행은 변동 시에만 쌓기 때문에
    -- 관측 기간을 이력 행 개수로 셀 수 없다. 그래서 따로 기록한다.
    price_first   TEXT,
    price_last    TEXT,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    checked_at    TEXT NOT NULL    -- 마지막 상세조회 시각 (회전 갱신 기준)
);

CREATE TABLE IF NOT EXISTS prices (
    appid         INTEGER NOT NULL,
    on_date       TEXT NOT NULL,
    price_final   INTEGER NOT NULL,
    price_initial INTEGER NOT NULL,
    discount_pct  INTEGER NOT NULL,
    PRIMARY KEY (appid, on_date)
);
-- 한 번이라도 appdetails 를 부른 appid. 성공/실패 모두 남긴다.
-- 스팀 전체 25만 개 중 대부분은 DLC·사운드트랙·삭제된 것이라 실패하는데,
-- 그걸 기록하지 않으면 매 실행 같은 죽은 appid 를 다시 부르면서 예산을 태운다.
-- 호출이 유일한 희소 자원(1.5초에 하나)이므로 이 표가 개척의 핵심이다.
CREATE TABLE IF NOT EXISTS probed (
    appid   INTEGER PRIMARY KEY,
    ok      INTEGER NOT NULL DEFAULT 0,   -- 1 = 게임/데모로 저장됨
    on_date TEXT
);

-- 마지막으로 전체 가격 수집이 완료된 시각. 날짜만 담는 games.checked_at 과 달리
-- 예약 실행 지연을 화면에서 판별할 수 있도록 UTC 초 단위로 저장한다.
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- 에픽·Steam(-100%)·GOG 기간 한정 무료 배포 전용 테이블.
-- Steam 최저가 계산(prices 테이블)을 0원으로 오염시키지 않기 위해 별도 저장한다.
CREATE TABLE IF NOT EXISTS freebies (
    id                  TEXT PRIMARY KEY,
    store               TEXT NOT NULL,
    status              TEXT NOT NULL,
    title               TEXT NOT NULL,
    url                 TEXT NOT NULL,
    image_url           TEXT,
    description         TEXT,
    developer           TEXT,
    genres              TEXT,
    original_price      INTEGER DEFAULT 0,
    original_price_text TEXT,
    currency            TEXT DEFAULT 'KRW',
    korean              INTEGER DEFAULT 0,
    review_desc         TEXT,
    review_positive_pct INTEGER,
    review_total        INTEGER DEFAULT 0,
    steam_appid         INTEGER,
    start_at            TEXT,
    end_at              TEXT,
    checked_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_prices_appid ON prices(appid);
CREATE INDEX IF NOT EXISTS idx_games_checked ON games(checked_at);
CREATE INDEX IF NOT EXISTS idx_freebies_store_status ON freebies(store, status);
"""


def connect() -> sqlite3.Connection:
    d = os.path.dirname(config.DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def set_meta(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def get_meta(conn, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def save_top_sellers(conn, appids: list[int]) -> None:
    """Steam 한국 상점 '최고 판매' 목록 순서를 수집 시각과 함께 남긴다.
    동접과 다른 지표이므로 games 표에 섞지 않고 meta 에 따로 둔다."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    set_meta(conn, "top_sellers", json.dumps({"at": now, "appids": [int(a) for a in appids]}))


def load_top_sellers(conn) -> dict:
    """{'at': ISO 시각, 'appids': [...]} — 없거나 깨졌으면 빈 목록."""
    try:
        data = json.loads(get_meta(conn, "top_sellers") or "{}")
        ids = [int(a) for a in data.get("appids") or []]
        return {"at": str(data.get("at") or ""), "appids": ids}
    except (ValueError, TypeError, AttributeError):
        return {"at": "", "appids": []}


def top_seller_appids(conn) -> list[int]:
    return load_top_sellers(conn)["appids"]


def _migrate(conn) -> None:
    """예전 스키마로 만든 DB에 새 칼럼을 붙인다 (데이터 유지)."""
    have = {r["name"] for r in conn.execute("PRAGMA table_info(games)")}
    add = {
        "app_type": "TEXT", "tag": "TEXT", "genres": "TEXT",
        "korean": "INTEGER DEFAULT 0", "coming_soon": "INTEGER DEFAULT 0",
        "release_text": "TEXT", "release_date": "TEXT",
        "has_demo": "INTEGER DEFAULT 0", "demo_appid": "INTEGER",
        "is_free": "INTEGER DEFAULT 0", "checked_at": "TEXT",
        "adult": "INTEGER DEFAULT 0", "review_count": "INTEGER DEFAULT 0",
        "review_score": "INTEGER DEFAULT 0", "review_desc": "TEXT",
        "review_positive": "INTEGER DEFAULT 0",
        "review_negative": "INTEGER DEFAULT 0",
        "reviews_checked_at": "TEXT",
        "players_current": "INTEGER DEFAULT 0",
        "players_previous": "INTEGER DEFAULT 0",
        "players_checked_at": "TEXT",
        # 기존 players_checked_at 은 실패에도 갱신됐으므로 성공 시각으로 옮기지 않는다.
        # 새로 성공 확인되기 전까지 예전 숫자는 화면에 나가지 않는다.
        "players_success_at": "TEXT", "players_status": "TEXT",
        "recent_review_total": "INTEGER", "recent_review_positive": "INTEGER",
        "recent_review_computed_at": "TEXT", "recent_review_attempt_at": "TEXT",
        "recent_review_status": "TEXT",
        "developer": "TEXT", "price_first": "TEXT", "price_last": "TEXT",
        "screenshots": "TEXT", "movie_mp4": "TEXT", "movie_webm": "TEXT",
        "movie_poster": "TEXT", "media_checked_at": "TEXT",
        "content_changed_at": "TEXT",
    }
    for col, decl in add.items():
        if col not in have:
            conn.execute(f"ALTER TABLE games ADD COLUMN {col} {decl}")
    # 기존에 이미 트레일러 URL(MP4 또는 WebM)이 채워져 있는 게임은 이미 확인된 것으로 간주한다.
    conn.execute("""
        UPDATE games SET media_checked_at = checked_at
        WHERE media_checked_at IS NULL
          AND ((movie_mp4 IS NOT NULL AND movie_mp4 != '')
               OR (movie_webm IS NOT NULL AND movie_webm != ''))""")
    # 예전 방식(매일 1행)으로 쌓인 DB 에서 관측 구간을 복원한다.
    # 새 칼럼이 방금 추가됐다면 값이 NULL 이므로 기존 prices 에서 채워준다.
    conn.execute("""
        UPDATE games SET
          price_first = COALESCE(price_first,
            (SELECT MIN(on_date) FROM prices WHERE prices.appid = games.appid)),
          price_last  = COALESCE(price_last,
            (SELECT MAX(on_date) FROM prices WHERE prices.appid = games.appid))
        WHERE price_first IS NULL OR price_last IS NULL""")
    conn.commit()


def is_relevant(app: dict, tag: str | None) -> bool:
    """보관할 가치가 있는가. 개척은 넓게, 저장은 좁게 (config.KEEP_ONLY_RELEVANT).
    한국어 없고 데모도 없고 출시예정도 아니고 큐레이션에도 안 걸린 옛 게임은
    이 사이트 어느 화면에도 나가지 않으므로 보관하지 않는다."""
    if not config.KEEP_ONLY_RELEVANT:
        return True
    return bool(app.get("korean") or app.get("has_demo")
                or app.get("app_type") == "demo"
                or app.get("coming_soon") or tag)


# 바뀌면 상세 페이지 본문이 달라지는 항목 (games 칼럼 -> 수집 결과 키).
# 리뷰 수·동접·영상 주소처럼 늘 흔들리는 값은 넣지 않는다. lastmod 가 믿을 수 없게 된다.
CONTENT_FIELDS = {
    "name": "name", "app_type": "app_type", "description": "short_description",
    "genres": "genres", "korean": "korean", "coming_soon": "coming_soon",
    "release_text": "release_text", "release_date": "release_date",
    "has_demo": "has_demo", "is_free": "is_free", "developer": "developer",
}


def content_changed(old, app: dict) -> bool:
    """저장된 행과 새 수집 결과의 본문 항목이 다른가. 빈 값(NULL·''·0)은 같게 본다."""
    def norm(v):
        return str(int(v) if isinstance(v, bool) else v).strip() if v else ""
    return any(norm(old[col]) != norm(app.get(key)) for col, key in CONTENT_FIELDS.items())


def save(conn, app: dict, tag: str | None = None) -> bool:
    """저장했으면 True. 보관 대상이 아니면 아무것도 하지 않고 False.

    보관 필터는 '처음 들이는 게임'에만 건다. 이미 DB 에 있는 게임은 무조건 갱신한다 —
    갱신 대상에는 tag 가 None 으로 오기 때문에(태그는 최초 발견 때만 붙는다),
    필터를 그대로 걸면 예전에 '신작'으로 들어온 게임이 갱신 때마다 튕겨서
    사이트에는 계속 보이는데 가격만 영원히 멈춘다. 실제로 66개가 그 상태였다."""
    old = conn.execute(
        f"SELECT {','.join(CONTENT_FIELDS)}, content_changed_at FROM games WHERE appid=?",
        (app["appid"],)).fetchone()
    known = old is not None
    if not known and not is_relevant(app, tag):
        return False
    today = datetime.now(timezone.utc).date().isoformat()
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    changed_at = today if not known or content_changed(old, app) else old["content_changed_at"]
    conn.execute(
        """INSERT INTO games (appid,name,app_type,tag,header_image,description,genres,
                              korean,coming_soon,release_text,release_date,
                              has_demo,demo_appid,is_free,adult,review_count,developer,
                              screenshots,movie_mp4,movie_webm,movie_poster,
                              first_seen,last_seen,checked_at,media_checked_at,
                              content_changed_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(appid) DO UPDATE SET
             name=excluded.name, app_type=excluded.app_type,
             header_image=excluded.header_image, description=excluded.description,
             genres=excluded.genres, korean=excluded.korean,
             coming_soon=excluded.coming_soon, release_text=excluded.release_text,
             release_date=excluded.release_date, has_demo=excluded.has_demo,
             demo_appid=excluded.demo_appid, is_free=excluded.is_free,
             adult=excluded.adult, review_count=excluded.review_count,
             developer=excluded.developer,
             screenshots=excluded.screenshots, movie_mp4=excluded.movie_mp4,
             movie_webm=excluded.movie_webm, movie_poster=excluded.movie_poster,
             last_seen=excluded.last_seen, checked_at=excluded.checked_at,
             media_checked_at=excluded.media_checked_at,
             content_changed_at=excluded.content_changed_at,
             -- 태그는 처음 발견된 것을 유지한다 (신작으로 잡힌 게 나중에 '할인'으로 덮이면
             -- 언제 새로 나왔는지 알 수 없게 되므로)
             tag=COALESCE(games.tag, excluded.tag)""",
        (app["appid"], app["name"], app["app_type"], tag, app["header_image"],
         app["short_description"], app["genres"], app["korean"], app["coming_soon"],
         app["release_text"], app["release_date"], app["has_demo"], app["demo_appid"],
         1 if app["is_free"] else 0, app.get("adult", 0), app.get("review_count", 0),
         app.get("developer", ""),
         app.get("screenshots", ""), app.get("movie_mp4", ""),
         app.get("movie_webm", ""), app.get("movie_poster", ""),
         today, today, today, app.get("media_checked_at") or now_iso,
         changed_at),
    )
    # 가격이 있는 것만 이력에 남긴다 (무료/출시예정은 가격이 없다)
    if app["price_final"] > 0:
        save_price(conn, app["appid"], app["price_final"], app["price_initial"],
                   app["discount_pct"], today)
    return True


def save_price(conn, appid: int, final: int, initial: int, pct: int,
               today: str | None = None) -> None:
    """확인한 원화 가격을 기록한다. 상세조회와 가격 일괄 확인이 같은 규칙을 쓴다."""
    today = today or datetime.now(timezone.utc).date().isoformat()
    # 매 실행마다 한 행씩 쌓으면(200개 × 하루 2번) 2년에 14만 행 / 8.8MB 가 되고,
    # 이 파일을 하루 두 번 git 에 커밋하므로 저장소 이력이 계속 불어난다.
    # 그래서 '가격이 변했을 때만' 새 행을 남긴다. 관측 기간은 price_first/last 로 따로 센다.
    prev = conn.execute(
        "SELECT price_final, price_initial, discount_pct FROM prices "
        "WHERE appid=? ORDER BY on_date DESC LIMIT 1", (appid,)).fetchone()
    cur = (final, initial, pct)
    if prev is None or tuple(prev) != cur:
        conn.execute(
            """INSERT INTO prices (appid,on_date,price_final,price_initial,discount_pct)
               VALUES (?,?,?,?,?)
               ON CONFLICT(appid,on_date) DO UPDATE SET
                 price_final=excluded.price_final,
                 price_initial=excluded.price_initial,
                 discount_pct=excluded.discount_pct""",
            (appid, today, *cur))
    # 변동이 없어도 '오늘 확인했다'는 사실은 기록해야 관측 기간이 늘어난다.
    conn.execute(
        "UPDATE games SET price_first=COALESCE(price_first,?), price_last=? "
        "WHERE appid=?", (today, today, appid))


def price_refresh_appids(conn, limit: int) -> list[int]:
    """가격 일괄 확인 대상. 화면에 나갈 수 있는 유료 출시작을 먼저, 오래된 확인일 순으로.

    무료 게임은 가격이 없어 일괄 확인으로 상태를 단정할 수 없으므로 상세 갱신에 맡긴다."""
    return [r["appid"] for r in conn.execute(
        """SELECT appid FROM games
           WHERE COALESCE(is_free,0)=0 AND COALESCE(coming_soon,0)=0
           ORDER BY (korean=1 AND COALESCE(adult,0)=0) DESC,
                    COALESCE(price_last,'') ASC, appid
           LIMIT ?""", (limit,))]


def mark_probed(conn, appid: int, ok: bool) -> None:
    conn.execute(
        "INSERT INTO probed (appid, ok, on_date) VALUES (?,?,?) "
        "ON CONFLICT(appid) DO UPDATE SET ok=excluded.ok, on_date=excluded.on_date",
        (appid, 1 if ok else 0, date.today().isoformat()))


def probed_appids(conn) -> set[int]:
    """이미 확인해 본 appid. 여기 있는 것은 다시 부르지 않는다."""
    return {r[0] for r in conn.execute("SELECT appid FROM probed")}


def explore_stats(conn) -> tuple[int, int]:
    """(확인한 개수, 그중 게임/데모였던 개수). 개척 진행률 로그용."""
    r = conn.execute("SELECT COUNT(*), COALESCE(SUM(ok),0) FROM probed").fetchone()
    return int(r[0]), int(r[1])


def max_game_appid(conn) -> int:
    """실제로 존재가 확인된 앱 중 가장 큰 appid. 번호 훑기의 출발점이다.

    probed 는 보지 않는다 — 거기에는 존재하지 않는 번호까지 들어 있어서,
    그걸 천장으로 쓰면 훑기가 빈 구간에 머물며 제자리걸음을 한다(실제로 두 번 그랬다).
    큐레이션이 오늘 나온 신작을 물어다 주므로 이 값이 곧 '최신 경계'가 된다."""
    return int(conn.execute("SELECT COALESCE(MAX(appid),0) FROM games").fetchone()[0] or 0)


def release_today() -> date:
    """한국 상점에 표시하는 출시일의 기준 날짜."""
    return datetime.now(timezone(timedelta(hours=9))).date()


def upcoming_release_date(g: dict) -> date | None:
    try:
        return date.fromisoformat(g.get("release_date") or "")
    except (TypeError, ValueError):
        return None


def is_upcoming_release(g: dict, today: date | None = None) -> bool:
    if not g.get("coming_soon"):
        return False
    scheduled = upcoming_release_date(g)
    return scheduled is None or scheduled >= (today or release_today())


def stale_appids(conn, limit: int) -> list[int]:
    """가장 오래 갱신 안 된 게임부터. 신규 발견이 목록을 다 차지해서
    기존 게임 이력이 얼어붙는 문제를 막는다."""
    # 기존 갱신 몫 안에서 최대 1/4을 기한이 지난 한국어 본편의 상태 확인에 사용한다.
    # Steam이 계속 출시예정을 반환하더라도 상세 확인일 기준으로 매일 반복 조회하지 않는다.
    overdue_limit = max(1, limit // 4) if limit > 0 else 0
    last_retry_day = (datetime.now(timezone.utc).date() - timedelta(days=2)).isoformat()
    overdue = [r["appid"] for r in conn.execute(
        """SELECT appid FROM games
           WHERE coming_soon=1 AND korean=1 AND COALESCE(adult,0)=0 AND app_type='game'
             AND release_date < ? AND date(release_date, '+0 days') = release_date
             AND COALESCE(checked_at,'') <= ?
           ORDER BY COALESCE(checked_at,'') ASC, appid LIMIT ?""",
        (release_today().isoformat(), last_retry_day, overdue_limit))]
    oldest = [r["appid"] for r in conn.execute(
        "SELECT appid FROM games ORDER BY COALESCE(checked_at,'') ASC LIMIT ?", (limit,))]
    return list(dict.fromkeys(overdue + oldest))[:limit]


def _current_price_join() -> str:
    """게임별 가장 최근 가격을 붙이는 공통 SQL 조각."""
    return """
      LEFT JOIN prices p ON p.appid=g.appid AND p.on_date=(
        SELECT MAX(p2.on_date) FROM prices p2 WHERE p2.appid=g.appid)
    """


def player_signal_appids(conn, limit: int, priority_ids: list[int] | tuple = ()) -> list[int]:
    """동접을 물어볼 후보. 매 실행 '우선 후보'를 전부 확인하고, 남는 자리로 나머지를 순환한다.

    우선 후보: 리뷰 300개 이상 · 직전 성공 동접 200명 이상 · 상점 인기/고정 태그 ·
    priority_ids(한국 판매 상위 등). 하루 2회 실행이면 우선 후보의 성공값이 24시간 안에 유지된다.
    통계 미제공(unavailable)으로 확인된 게임은 우선 후보에서 빼서 예산을 독점하지 않게 한다.
    순환은 조회 '시도' 시각(players_checked_at) 기준이라 실패한 게임도 뒤로 밀린다.

    주의:
    1. 플레이테스트(Playtest)는 Steam API가 통계를 미제공(result 42)하므로 제외한다.
    2. 성인(adult) 태그 대작도 상세 페이지 동접 표시를 위해 포함한다
       (홈 화면 배너는 build.py safe 필터에서 제외).
    """
    ids = [int(a) for a in priority_ids if str(a).isdigit()][:200]
    marks = ",".join("?" * len(ids)) or "NULL"
    sql = ("SELECT g.appid FROM games g " + _current_price_join() + f"""
      WHERE g.korean=1 AND g.coming_soon=0 AND g.app_type='game'
        AND LOWER(g.name) NOT LIKE '%playtest%'
        AND LOWER(g.name) NOT LIKE '%play test%'
        AND g.name NOT LIKE '%플레이테스트%'
      ORDER BY (CASE WHEN COALESCE(g.players_status,'')='unavailable' THEN 1
                     WHEN g.appid IN ({marks}) THEN 0
                     WHEN COALESCE(g.review_count,0)>=300 THEN 0
                     WHEN COALESCE(g.players_current,0)>=200 THEN 0
                     WHEN COALESCE(g.tag,'') IN ('인기','고정') THEN 0
                     ELSE 1 END) ASC,
               (CASE WHEN g.players_checked_at IS NULL OR g.players_checked_at=''
                     THEN 0 ELSE 1 END) ASC,
               g.players_checked_at ASC,
               CASE WHEN COALESCE(p.discount_pct,0)>0 THEN 0 ELSE 1 END,
               COALESCE(g.review_count,0) DESC, g.appid DESC
      LIMIT ?""")
    return [r[0] for r in conn.execute(sql, (*ids, limit))]


def review_signal_appids(conn, limit: int) -> list[int]:
    """평가 등급 후보: 동접자가 있는 게임, 할인 20% 이상, 또는 리뷰 1천개 이상인 한국어 게임.

    순서: 최근 가격을 확인한 할인 게임 중 평가 미수집 → 나머지 미수집 → 오래 전에 확인한 것.
    '미수집'은 확인 시각이 아니라 평가 숫자로 판단한다. 요청이 막혀 실패한 게임도 시도
    시각은 찍히므로, 시각으로 판단하면 평가 없이 뒤로 밀린다.
    예전에는 확인한 적 있는 인기작을 매번 다시 확인해서, 할인 게임 175개 중 112개가
    평가 없이 남아 추천에 오르지 못했다(2026-10-29 사본 실측)."""
    fresh_from = (datetime.now(timezone.utc).date()
                  - timedelta(days=config.EDITORIAL_MAX_PRICE_AGE_DAYS)).isoformat()
    sql = ("SELECT g.appid FROM games g " + _current_price_join() + """
      WHERE g.korean=1 AND g.app_type='game'
        AND LOWER(g.name) NOT LIKE '%playtest%'
        AND LOWER(g.name) NOT LIKE '%play test%'
        AND g.name NOT LIKE '%플레이테스트%'
        AND (COALESCE(g.players_current,0)>0 OR COALESCE(p.discount_pct,0)>=20 OR COALESCE(g.review_count,0)>=1000)
      ORDER BY CASE WHEN COALESCE(g.review_positive,0)+COALESCE(g.review_negative,0)>0 THEN 2
                    WHEN COALESCE(p.discount_pct,0)>=20 AND COALESCE(g.price_last,'')>=? THEN 0
                    ELSE 1 END ASC,
               COALESCE(g.reviews_checked_at,'') ASC,
               COALESCE(g.players_current,0) DESC,
               COALESCE(p.discount_pct,0) DESC,
               COALESCE(g.review_count,0) DESC
      LIMIT ?""")
    return [r[0] for r in conn.execute(sql, (fresh_from, limit))]


def media_backfill_appids(conn, limit: int, exclude_appids: set[int] | None = None) -> list[int]:
    """미디어 백필 우선 대상: 성인 제외, 정식 게임 우선, media_checked_at 비어 있는 게임 우선."""
    exclude = exclude_appids or set()
    sql = """
        SELECT appid FROM games
        WHERE adult = 0
          AND (media_checked_at IS NULL OR media_checked_at = '')
        ORDER BY CASE WHEN app_type = 'game' THEN 0 ELSE 1 END,
                 COALESCE(review_count, 0) DESC, appid DESC
    """
    out = []
    for r in conn.execute(sql):
        aid = r[0]
        if aid in exclude:
            continue
        out.append(aid)
        if len(out) >= limit:
            break
    return out


def count_media_unchecked(conn) -> int:
    """미디어 확인이 필요한 비성인 게임 수."""
    row = conn.execute(
        "SELECT COUNT(*) FROM games WHERE adult=0 AND (media_checked_at IS NULL OR media_checked_at='')"
    ).fetchone()
    return int(row[0]) if row else 0


def mark_media_checked(conn, appid: int) -> None:
    """미디어 확인 시각만 기록 (실제 영상이 없는 경우, API 실패 등 재시도 방지)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("UPDATE games SET media_checked_at=? WHERE appid=?", (now, appid))


def touch_player_checked(conn, appid: int, status: str = "error") -> None:
    """조회 시도만 기록한다. 이전 성공값과 성공 시각은 그대로 둔다(화면은 성공 시각으로 신선도를 판단)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("UPDATE games SET players_checked_at=?, players_status=? WHERE appid=?",
                 (now, status, appid))


def touch_review_checked(conn, appid: int) -> None:
    """리뷰 확인 시각만 기록 (미제공 또는 실패 시 무한 재시도 방지)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("UPDATE games SET reviews_checked_at=? WHERE appid=?", (now, appid))


def save_player_count(conn, appid: int, count: int) -> None:
    """유효한 성공 응답일 때만 부른다. 실제 0명도 정상값으로 저장한다."""
    count = int(count)
    if count < 0:
        raise ValueError("player count must be >= 0")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        """UPDATE games SET
             players_previous=CASE WHEN players_success_at IS NULL OR players_success_at=''
                                   THEN ? ELSE COALESCE(players_current,0) END,
             players_current=?, players_checked_at=?, players_success_at=?, players_status='ok'
           WHERE appid=?""", (count, count, now, now, appid))


def save_player_result(conn, appid: int, status: str, count: int | None) -> bool:
    """steam.fetch_player_count 결과를 저장한다. 성공이면 True."""
    if status == "ok" and count is not None:
        save_player_count(conn, appid, count)
        return True
    touch_player_checked(conn, appid, status if status == "unavailable" else "error")
    return False


def parse_utc(raw: str | None) -> datetime | None:
    """ISO 시각을 timezone-aware UTC로. 시간대가 없으면 UTC로 본다."""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def fresh_player_count(g: dict, now: datetime | None = None) -> tuple[int, str | None]:
    """최근 PLAYER_FRESH_HOURS 안에 성공한 동접만 (숫자, 성공 시각)으로 돌려준다.
    오래됐거나 미확인이거나 미래 시각이면 (0, None). 실제 0명 성공은 (0, 시각)이다."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    at = parse_utc(g.get("players_success_at"))
    if at is None or at > now + timedelta(minutes=5):
        return 0, None
    if now - at > timedelta(hours=config.PLAYER_FRESH_HOURS):
        return 0, None
    return max(int(g.get("players_current") or 0), 0), at.isoformat(timespec="seconds")


def save_review_summary(conn, appid: int, summary: dict) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    pos = int(summary.get("positive") or 0)
    neg = int(summary.get("negative") or 0)
    score = int(summary.get("score") or 0)
    desc = str(summary.get("desc") or "")
    # Steam appreviews 가 빈 요약(0/0)을 돌려준 경우 기존 정상 집계를 0으로 덮어쓰지 않는다.
    if pos + neg == 0 and score == 0 and not desc:
        conn.execute("UPDATE games SET reviews_checked_at=? WHERE appid=?", (now, appid))
        return
    conn.execute(
        """UPDATE games SET review_score=?, review_desc=?,
             review_positive=?, review_negative=?, reviews_checked_at=?
           WHERE appid=?""",
        (score, desc, pos, neg, now, appid))


def recent_review_appids(conn, limit: int, now: datetime | None = None) -> list[int]:
    """최근 30일 평가 후보. 전체 리뷰가 충분한 한국어 출시 게임만.

    - 한 번도 시도 안 한 게임 → 인기/할인 신호가 있는 게임 → 오래전에 시도한 게임 순.
    - RECENT_REVIEW_REFRESH_HOURS 안에 시도한 게임은 건너뛴다(순환).
    - 페이지 한도(limit)에 걸린 대작은 RECENT_REVIEW_LIMIT_COOLDOWN_DAYS 동안 건너뛴다.
      (매 실행 예산을 같은 대작이 다 태우는 것을 막는다)
    """
    now = now or datetime.now(timezone.utc)
    fresh = (now - timedelta(hours=config.RECENT_REVIEW_REFRESH_HOURS)).isoformat(timespec="seconds")
    cool = (now - timedelta(days=config.RECENT_REVIEW_LIMIT_COOLDOWN_DAYS)).isoformat(timespec="seconds")
    sql = ("SELECT g.appid FROM games g " + _current_price_join() + """
      WHERE g.korean=1 AND g.app_type='game' AND g.coming_soon=0
        AND LOWER(g.name) NOT LIKE '%playtest%'
        AND LOWER(g.name) NOT LIKE '%play test%'
        AND g.name NOT LIKE '%플레이테스트%'
        AND MAX(COALESCE(g.review_positive,0)+COALESCE(g.review_negative,0),
                COALESCE(g.review_count,0)) >= ?
        AND (g.recent_review_attempt_at IS NULL OR g.recent_review_attempt_at='' OR (
              g.recent_review_attempt_at < ? AND
              NOT (COALESCE(g.recent_review_status,'')='limit' AND g.recent_review_attempt_at >= ?)))
      ORDER BY (CASE WHEN g.recent_review_attempt_at IS NULL OR g.recent_review_attempt_at=''
                     THEN 0 ELSE 1 END) ASC,
               (CASE WHEN COALESCE(g.players_current,0)>0 OR COALESCE(p.discount_pct,0)>=50
                     THEN 0 ELSE 1 END) ASC,
               g.recent_review_attempt_at ASC,
               COALESCE(g.players_current,0) DESC,
               COALESCE(g.review_count,0) DESC, g.appid DESC
      LIMIT ?""")
    return [r[0] for r in conn.execute(sql, (config.RECENT_REVIEW_MIN_TOTAL, fresh, cool, limit))]


def save_recent_reviews(conn, appid: int, result: dict) -> None:
    """완전 집계(complete)일 때만 수치를 덮어쓴다. 불완전(limit/budget/error)이면
    시도 기록만 남기고 이전 완전 집계는 그대로 둔다(화면은 집계 시각으로 신선도를 판단)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    status = str(result.get("status") or "error")
    if status == "complete":
        computed = datetime.fromtimestamp(int(result["now_ts"]), timezone.utc).isoformat(timespec="seconds")
        conn.execute(
            """UPDATE games SET recent_review_total=?, recent_review_positive=?,
                 recent_review_computed_at=?, recent_review_attempt_at=?, recent_review_status=?
               WHERE appid=?""",
            (int(result.get("total") or 0), int(result.get("positive") or 0),
             computed, now, status, appid))
    else:
        conn.execute(
            "UPDATE games SET recent_review_attempt_at=?, recent_review_status=? WHERE appid=?",
            (now, status, appid))


def observed_days(first: str | None, last: str | None) -> int:
    """가격을 지켜본 날짜 폭(양끝 포함). 가격 행 개수와 다르다."""
    if not first or not last:
        return 0
    try:
        f = date.fromisoformat(first)
        l = date.fromisoformat(last)
    except ValueError:
        return 0
    return max((l - f).days + 1, 1)


def all_games(conn, now: datetime | None = None) -> list[dict]:
    """게임별 현재 상태 + 가격 이력 + 최저가."""
    now = now or datetime.now(timezone.utc)
    out = []
    for r in conn.execute("SELECT * FROM games ORDER BY name"):
        g = dict(r)
        hist = [dict(h) for h in conn.execute(
            "SELECT on_date, price_final, price_initial, discount_pct FROM prices "
            "WHERE appid=? ORDER BY on_date", (g["appid"],))]
        g["history"] = hist
        if hist:
            cur = hist[-1]
            lows = [h["price_final"] for h in hist if h["price_final"] > 0]
            low = min(lows) if lows else 0
            g["price_final"] = cur["price_final"]
            g["discount_pct"] = cur["discount_pct"]
            # 정가는 스팀이 준 실제 값을 쓴다 (관측 최고가로 추정하지 않는다)
            g["price_initial"] = cur["price_initial"] or cur["price_final"]
            g["lowest_seen"] = low
            # 관측 기간 = 실제로 지켜본 날짜 폭. 이력 '행 개수'가 아니다.
            # (가격 변동 시에만 행을 남기므로, 행 개수로 세면 1년 지켜봐도 3일로 나온다)
            #
            # 두 근거 중 넓은 쪽을 쓴다:
            #   price_first/last  = 변동이 없던 날까지 포함한 관측 구간 (더 정확)
            #   이력의 첫~마지막   = 그 날에 확실히 관측했다는 증거 (더 안전)
            # price_first/last 가 비어 있거나 낡은 DB(마이그레이션 직후, 외부에서
            # prices 만 채운 경우)에서 관측 기간이 1일로 축소되는 것을 막는다.
            g["days_tracked"] = max(
                observed_days(g.get("price_first"), g.get("price_last")),
                observed_days(hist[0]["on_date"], hist[-1]["on_date"]),
                1)
            # 관측 기간이 짧으면 '역대 최저'라고 말하지 않는다 (거짓이 될 수 있으므로)
            g["at_lowest"] = bool(low and cur["price_final"] <= low)
            g["atl_trustworthy"] = g["days_tracked"] >= config.MIN_DAYS_FOR_ATL
        else:
            g.update({"price_final": 0, "discount_pct": 0, "price_initial": 0,
                      "lowest_seen": 0, "days_tracked": 0,
                      "at_lowest": False, "atl_trustworthy": False})
        pos = g.get("review_positive") or 0
        neg = g.get("review_negative") or 0
        g["review_total"] = pos + neg
        g["review_positive_pct"] = round(pos * 100 / (pos + neg)) if pos + neg else None
        # 오래되거나 미확인인 동접은 여기서 지운다. 이후 모든 화면은 이 값만 본다.
        players, players_at = fresh_player_count(g, now)
        g["players_current"] = players
        g["players_at"] = players_at
        g["player_delta"] = (players - (g.get("players_previous") or 0)) if players_at else 0
        checked = g.get("checked_at") if g.get("is_free") else g.get("price_last")
        g["score"], g["why"] = score_broadcast(
            g, include_price=editorial.fresh_observation(checked, now.date()))
        out.append(g)
    return out


# Steam 은 영상·음악 편집 도구도 app_type='game' 으로 준다. 장르로 소프트웨어를 가려낸다.
SOFTWARE_GENRES = {
    "유틸리티", "오디오 제작", "동영상 제작", "사진 편집", "디자인과 일러스트레이션",
    "애니메이션과 모델링", "웹 퍼블리싱", "게임 개발", "소프트웨어 교육", "회계", "회계 업무",
    "Utilities", "Audio Production", "Video Production", "Photo Editing",
    "Design & Illustration", "Animation & Modeling", "Web Publishing",
    "Game Development", "Software Training", "Accounting",
}
PLAY_GENRES = {
    "액션", "어드벤처", "RPG", "전략", "레이싱", "스포츠", "시뮬레이션", "대규모 멀티플레이어",
    "Action", "Adventure", "Strategy", "Racing", "Sports", "Simulation", "Massively Multiplayer",
}


def is_software(g: dict) -> bool:
    """게임 장르 없이 소프트웨어 장르만 있거나, 소프트웨어 장르가 3개 이상이면 소프트웨어."""
    genres = {s.strip() for s in (g.get("genres") or "").split(",") if s.strip()}
    sw = genres & SOFTWARE_GENRES
    if not sw:
        return False
    return not (genres & PLAY_GENRES) or len(sw) >= 3


def is_new_release(g: dict, today: date | None = None) -> bool:
    """출시일 기준 최근 30일 이내. 발견 당시 태그와 구분한다."""
    if g.get("coming_soon") or g.get("app_type", "game") != "game":
        return False
    try:
        released = date.fromisoformat(g.get("release_date") or "")
    except (TypeError, ValueError):
        return False
    today = today or datetime.now(timezone.utc).date()
    return 0 <= (today - released).days <= config.NEW_RELEASE_DAYS


def score_broadcast(g: dict, *, include_price: bool = True) -> tuple[int, list[str]]:
    """추천 적합도 점수(0~100)와 그 근거.

    일부러 '역대 최저가와의 거리' 는 넣지 않았다. 그 지표는 수집 60일이 넘어야
    의미가 생기는데(MIN_DAYS_FOR_ATL) 지금은 이력이 며칠뿐이라, 넣으면 근거 없는
    숫자가 커 보이게 될 뿐이다. 아래 항목은 전부 수집 첫날부터 사실인 것들이다.

    가중치가 잘게 나뉘어 있는 이유: 만점이 흔하면 점수가 아무 정보도 주지 않는다.
    실제로 처음엔 항목이 굵어서 한국어 지원 데모 인디게임이면 전부 100점이 나왔다.
    """
    pts, why = 0, []
    if g.get("has_demo") or g.get("app_type") == "demo":
        pts += 28
        why.append("데모로 먼저 해볼 수 있음")
    if g.get("korean"):
        pts += 18
        why.append("한국어 지원")
    if g.get("coming_soon"):
        pts += 16
        why.append("아직 출시 전 — 선점 가능")
    elif is_new_release(g):
        pts += 12
        why.append("최근 출시된 신작")

    price = (g.get("price_final") or 0) if include_price else 0
    if include_price and g.get("is_free"):
        pts += 14
        why.append("무료")
    elif not price:
        pass                                  # 가격 미정은 점수 없음
    elif price <= 10000:
        pts += 12
        why.append(f"{price:,}원 — 부담 없는 가격")
    elif price <= 20000:
        pts += 9
    elif price <= 40000:
        pts += 5

    off = (g.get("discount_pct") or 0) if include_price else 0
    if off:
        pts += min(round(off * 0.14), 14)     # 50% → 7점, 90% → 13점
        why.append(f"{off}% 할인 중")

    # 리뷰가 없는 신작은 '정보가 없다'는 뜻이지 나쁘다는 뜻이 아니므로 감점하지 않는다.
    rc = g.get("review_count") or 0
    for need, add in ((10000, 10), (1000, 7), (100, 4)):
        if rc >= need:
            pts += add
            break
    return min(pts, 100), why


def broadcast_candidates(games: list[dict], include_adult: bool = False) -> list[dict]:
    """추천 후보: 한국어 지원 + 가격 조건 + (데모 있음 또는 신작/출시예정).
    기준은 config 에서 조절한다. 점수 높은 순으로 돌려준다."""
    out = []
    for g in games:
        if not include_adult and g.get("adult"):
            continue
        if config.REQUIRE_KOREAN and not g.get("korean"):
            continue
        price = g.get("price_final") or 0
        if config.BROADCAST_MAX_PRICE and price > config.BROADCAST_MAX_PRICE:
            continue
        interesting = (g.get("has_demo") or g.get("app_type") == "demo"
                       or is_new_release(g) or g.get("coming_soon") or g.get("is_free"))
        if interesting:
            out.append(g)
    return sorted(out, key=lambda g: (-score_broadcast(g)[0], g.get("name") or ""))


def replace_freebies_for_store(conn, store_name: str, items: list[dict],
                               checked_at: str | None = None) -> int:
    """특정 스토어(epic/steam/gog)의 무료 배포 목록만 원자적으로 교체한다.
    한 스토어 API가 실패해도 다른 스토어의 기존 데이터는 지우지 않는다."""
    stamp = checked_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("DELETE FROM freebies WHERE store=?", (store_name,))
    count = 0
    for it in items:
        fid = str(it.get("id") or "").strip()
        title = str(it.get("title") or "").strip()
        url = str(it.get("url") or "").strip()
        if not (fid and title and url):
            continue
        conn.execute(
            """INSERT OR REPLACE INTO freebies (
                 id, store, status, title, url, image_url, description,
                 developer, genres, original_price, original_price_text, currency,
                 korean, review_desc, review_positive_pct, review_total,
                 steam_appid, start_at, end_at, checked_at
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                fid,
                store_name,
                str(it.get("status") or "active"),
                title,
                url,
                it.get("image_url") or "",
                it.get("description") or "",
                it.get("developer") or "",
                it.get("genres") or "",
                int(it.get("original_price") or 0),
                it.get("original_price_text") or "",
                it.get("currency") or "KRW",
                1 if it.get("korean") else 0,
                it.get("review_desc") or "",
                it.get("review_positive_pct"),
                int(it.get("review_total") or 0),
                it.get("steam_appid"),
                it.get("start_at"),
                it.get("end_at"),
                stamp,
            ),
        )
        count += 1
    set_meta(conn, f"freebies_{store_name}_checked_at", stamp)
    set_meta(conn, "freebies_checked_at", stamp)
    return count


FREEBIE_MAX_AGE = timedelta(hours=24)


def load_freebies(conn, now: datetime | None = None) -> dict:
    """무료 확인·예정·시작 후 확인 대기 목록을 반환한다."""
    now_dt = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    active: list[dict] = []
    upcoming: list[dict] = []
    pending: list[dict] = []
    checked = {name: get_meta(conn, f"freebies_{name}_checked_at")
               for name in ("epic", "steam", "gog")}
    for r in conn.execute("SELECT * FROM freebies"):
        item = dict(r)
        start_dt = parse_utc(item.get("start_at"))
        end_dt = parse_utc(item.get("end_at"))
        if end_dt is not None and end_dt <= now_dt:
            continue
        # 종료일 없는 배포는 같은 상점의 마지막 성공 스냅샷 + 24시간 이내 확인만 신뢰한다.
        # 하루 두 번 수집이 실패하면 영구히 무료라고 노출하지 않고 읽기 단계에서 제외한다.
        if end_dt is None:
            last_success = parse_utc(checked.get(item.get("store")))
            item_checked = parse_utc(item.get("checked_at"))
            if (last_success is None or item_checked != last_success
                    or not timedelta(0) <= now_dt - last_success <= FREEBIE_MAX_AGE):
                continue
        status = item.get("status") or "active"
        if status == "upcoming":
            if start_dt is not None and start_dt <= now_dt:
                item["status"] = "pending"
                pending.append(item)
            else:
                upcoming.append(item)
        else:
            if start_dt is not None and start_dt > now_dt:
                item["status"] = "upcoming"
                upcoming.append(item)
            else:
                active.append(item)

    store_order = {"epic": 0, "steam": 1, "gog": 2}
    active.sort(key=lambda x: (
        0 if x.get("end_at") else 1,
        x.get("end_at") or "9999",
        -(int(x.get("original_price") or 0)),
        store_order.get(x.get("store") or "", 9),
        (x.get("title") or "").lower(),
    ))
    for scheduled in (upcoming, pending):
        scheduled.sort(key=lambda x: (
            x.get("start_at") or "9999",
            store_order.get(x.get("store") or "", 9),
            (x.get("title") or "").lower(),
        ))
    return {"active": active, "upcoming": upcoming, "pending": pending, "checked_at": checked}


def steam_freebie_candidates_from_db(conn, today: date | None = None) -> list[dict]:
    """DB 내 Steam 게임 중 최근 관측에서 유료 게임이 -100%(0원) 할인 중인 항목을 찾는다."""
    today = today or datetime.now(timezone.utc).date()
    cutoff = (today - timedelta(days=config.EDITORIAL_MAX_PRICE_AGE_DAYS)).isoformat()
    sql = ("SELECT g.*, p.price_final, p.price_initial, p.discount_pct "
           "FROM games g " + _current_price_join() + """
           WHERE g.is_free=0 AND g.adult=0 AND g.app_type='game'
             AND g.price_last >= ?
             AND p.discount_pct >= 100 AND p.price_final = 0 AND p.price_initial > 0""")
    return [dict(r) for r in conn.execute(sql, (cutoff,))]
