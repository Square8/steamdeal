"""사이트맵 수정일: 실제로 바뀐 날만 쓰고, 모르면 비운다 (네트워크 없이)."""
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import config
import store

OLD = "2026-10-01"


def app(**kw):
    return {"appid": 1, "name": "게임", "app_type": "game", "header_image": "h",
            "short_description": "소개", "genres": "액션", "korean": 1, "coming_soon": 0,
            "release_text": "2026년 1월 1일", "release_date": "2026-01-01", "has_demo": 0,
            "demo_appid": None, "is_free": False, "developer": "개발사",
            "price_final": 0, "price_initial": 0, "discount_pct": 0, **kw}


class ContentChangedTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(store.SCHEMA)
        self.addCleanup(self.conn.close)
        store.save(self.conn, app(), "신작")

    def changed_at(self):
        return self.conn.execute("SELECT content_changed_at FROM games").fetchone()[0]

    def age(self, value):
        self.conn.execute("UPDATE games SET content_changed_at=?", (value,))

    def test_new_game_gets_a_date(self):
        self.assertIsNotNone(self.changed_at())

    def test_same_content_keeps_date(self):
        for value in (OLD, None):                      # None = 칼럼이 생기기 전 게임
            self.age(value)
            store.save(self.conn, app())
            self.assertEqual(self.changed_at(), value)

    def test_noise_is_not_a_change(self):
        self.age(OLD)
        store.save(self.conn, app(review_count=999, header_image="h?t=2", movie_mp4="m", is_free=0))
        self.assertEqual(self.changed_at(), OLD)

    def test_each_content_field_is_a_change(self):
        for key, value in (("short_description", "새 소개"), ("korean", 0), ("coming_soon", 1),
                           ("release_date", "2027-01-01"), ("has_demo", 1), ("is_free", True)):
            with self.subTest(key):
                store.save(self.conn, app())
                self.age(OLD)
                store.save(self.conn, app(**{key: value}))
                self.assertGreater(self.changed_at(), OLD)


class MigrationTest(unittest.TestCase):
    def test_old_db_gets_empty_column(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.executescript(store.SCHEMA)
        conn.execute("ALTER TABLE games DROP COLUMN content_changed_at")
        conn.execute("INSERT INTO games(appid,name,first_seen,last_seen,checked_at) "
                     "VALUES(1,'a','2026-09-01','2026-09-01','2026-09-01')")
        store._migrate(conn)
        self.assertIsNone(conn.execute("SELECT content_changed_at FROM games").fetchone()[0])


class LastmodTest(unittest.TestCase):
    def test_sources(self):
        h = lambda *days: [{"on_date": d} for d in days]
        self.assertIsNone(build.content_lastmod({"history": []}))
        self.assertIsNone(build.content_lastmod({"history": h("2026-09-01")}))
        self.assertEqual(build.content_lastmod({"history": h("2026-09-01", "2026-12-18")}), "2026-12-18")
        self.assertEqual(build.content_lastmod(
            {"history": h("2026-09-01", "2026-10-01"), "content_changed_at": "2026-12-20"}), "2026-12-20")

    def test_sitemap_xml(self):
        with patch.object(config, "SITE_URL", "https://gamedil.com"):
            xml = build.build_sitemap(["index.html", "game/1.html", "game/2.html"], "",
                                      {"game/1.html": "2026-12-18", "game/2.html": None})
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        got = {u.find("s:loc", ns).text: u.findtext("s:lastmod", None, ns)
               for u in ET.fromstring(xml).findall("s:url", ns)}
        self.assertEqual(got, {"https://gamedil.com/": None,
                               "https://gamedil.com/game/1.html": "2026-12-18",
                               "https://gamedil.com/game/2.html": None})


if __name__ == "__main__":
    unittest.main()
