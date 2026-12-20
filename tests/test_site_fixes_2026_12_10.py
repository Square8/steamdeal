"""2026-12-10 점검 수정: 목표가 제안, 지금 해볼 수 있는 데모, 공식 API 평가 요약.

네트워크 없음. 실행: python3 tests/test_site_fixes_2026_12_10.py
"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import build  # noqa: E402
import config  # noqa: E402
import steam  # noqa: E402


def paid(**kw):
    g = dict(appid=1, name="G", price_final=26000, price_initial=26000, discount_pct=0,
             is_free=0, coming_soon=0, days_tracked=63, lowest_seen=6500, history=[
                 {"on_date": "2026-10-01", "price_final": 26000, "discount_pct": 0},
                 {"on_date": "2026-10-20", "price_final": 6500, "discount_pct": 75},
                 {"on_date": "2026-10-27", "price_final": 26000, "discount_pct": 0},
                 {"on_date": "2026-11-05", "price_final": 8840, "discount_pct": 66},
                 {"on_date": "2026-11-12", "price_final": 26000, "discount_pct": 0},
             ])
    g.update(kw)
    return g


class TargetSuggestionTest(unittest.TestCase):
    def test_recent_discount_then_observed_low(self):
        self.assertEqual(build.target_suggestions(paid()),
                         [("최근 기록된 할인가 · 11/5", 8840), ("63일 관측 최저가", 6500)])

    def test_same_amount_is_offered_once(self):
        g = paid(lowest_seen=8840)
        self.assertEqual([p for _, p in build.target_suggestions(g)], [8840])

    def test_low_hidden_before_min_days(self):
        g = paid(days_tracked=config.MIN_DAYS_FOR_LOW - 1)
        self.assertEqual([p for _, p in build.target_suggestions(g)], [8840])

    def test_nothing_for_free_soon_or_already_cheaper(self):
        self.assertEqual(build.target_suggestions(paid(is_free=1)), [])
        self.assertEqual(build.target_suggestions(paid(coming_soon=1)), [])
        self.assertEqual(build.target_suggestions(paid(price_final=6000, history=[])), [])

    def test_detail_page_has_hint_and_panel_buttons(self):
        g = paid(price_last="2026-12-10", korean=1, name="Overcooked")
        html = build.build_detail(g, [g], "now", {})
        self.assertIn('class="target-hint"', html)
        self.assertIn('data-price="8840">목표가로 설정</button>', html)
        self.assertIn('data-price="6500">6,500원을 목표가로 설정</button>', html)


class DemoPlayableTest(unittest.TestCase):
    def test_unreleased_demo_and_linked_main_game_excluded(self):
        games = [
            {"appid": 10, "app_type": "demo", "coming_soon": 1, "korean": 1},
            {"appid": 11, "app_type": "game", "has_demo": 1, "demo_appid": 10, "korean": 1},
            {"appid": 12, "app_type": "demo", "coming_soon": 0, "korean": 1},
            {"appid": 13, "app_type": "game", "has_demo": 1, "demo_appid": 12, "korean": 1},
            {"appid": 14, "app_type": "game", "has_demo": 1, "demo_appid": 999, "korean": 1},
        ]
        build.mark_unreleased_demos(games)
        self.assertEqual([g["appid"] for g in games if build.demo_playable(g)], [12, 13, 14])


class DetailTitleTest(unittest.TestCase):
    """검색결과 제목에 '가격 재확인 필요'를 쓰지 않는다(2026-12-20)."""
    BASE = dict(appid=1, name="G", korean=1, coming_soon=0, adult=0, app_type="game",
                price_final=0, is_free=0, price_last="2026-01-01", checked_at="2026-01-01", has_demo=0)

    def title(self, **kw):
        g = dict(self.BASE, **kw)
        return build.build_detail(g, [g], "now", {}).split("<title>")[1].split("</title>")[0]

    def test_stale_demo_is_free_demo(self):
        self.assertEqual(self.title(app_type="demo", is_free=1), "G — 무료 데모 · 한국어 지원")

    def test_stale_prices_are_left_out(self):
        self.assertEqual(self.title(price_final=9000), "G — 한국어 지원")
        self.assertEqual(self.title(is_free=1), "G — 한국어 지원")
        self.assertEqual(self.title(price_final=9000, has_demo=1), "G — 한국어 지원 · 데모")

    def test_unreleased_demo_keeps_release_fact(self):
        t = self.title(app_type="demo", is_free=1, coming_soon=1, release_text="2026년 12월 21일")
        self.assertEqual(t, "G — 출시일 2026년 12월 21일 · 한국어 지원 · 데모")


class StoreItemsReviewTest(unittest.TestCase):
    def test_batch_parsing_and_missing_items(self):
        payload = {"response": {"store_items": [
            {"appid": 1, "success": 1, "reviews": {"summary_filtered": {
                "review_count": 105, "percent_positive": 84, "review_score": 8,
                "review_score_label": "Very Positive"}}},
            {"appid": 2, "success": 2},
        ]}}
        with patch.object(steam, "_get_json", return_value=payload) as get:
            out = steam.fetch_review_summaries([1, 2, 3])
        self.assertEqual(get.call_args[0][0], config.STORE_ITEMS_URL)
        self.assertEqual(out[1], {"score": 8, "desc": "Very Positive", "positive": 88,
                                  "negative": 17, "total": 105})
        self.assertIsNone(out[2])
        self.assertIsNone(out[3])

    def test_request_failure_is_none_not_zero(self):
        with patch.object(steam, "_get_json", return_value=None):
            self.assertIsNone(steam.fetch_review_summary(5))


if __name__ == "__main__":
    unittest.main()
