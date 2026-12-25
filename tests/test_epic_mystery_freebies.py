"""에픽 미스터리 무료 배포(정가 0으로 오는 임시 상품) 수집 회귀 테스트.

자료는 2026-12-23 한국 에픽 공식 응답에서 필요한 필드만 옮긴 것이다."""
import copy
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import freebies

NOW = datetime(2026, 12, 23, 8, 42, tzinfo=timezone.utc)
ZERO = {"discountType": "PERCENTAGE", "discountPercentage": 0}


def offers(start, end):
    return [{"promotionalOffers": [{"startDate": start, "endDate": end, "discountSetting": ZERO}]}]


def price(original, discount=0):
    return {"totalPrice": {"discountPrice": discount, "originalPrice": original, "currencyCode": "KRW",
                           "fmtPrice": {"originalPrice": f"₩{original:,}" if original else "0",
                                        "discountPrice": "0"}}}


DUNGEON = {
    "title": "Dungeon Clawler", "id": "b2472cbf4aba450cb3b11381e23636a8", "description": "Dungeon Clawler",
    "offerType": "OTHERS", "seller": {"name": "Epic Dev Test Account"},
    "productSlug": "dungeon-clawler-e9f16f", "urlSlug": "holidaysale-mysterygame7-2026",
    "categories": [{"path": p} for p in ("freegames/vaulted", "freegames", "games", "applications")],
    "catalogNs": {"mappings": []}, "offerMappings": [], "price": price(0),
    "promotions": {"promotionalOffers": offers("2026-12-22T16:00:00.000Z", "2026-12-23T16:00:00.000Z"),
                   "upcomingPromotionalOffers": []},
}
MYSTERY8 = dict(
    DUNGEON, title="Mystery Game 8 - Holiday Sale 2026", id="86cc1add6fcb4338a3507126ecb8c12b",
    description="Mystery Game 8 - Holiday Sale 2026", productSlug="[]", urlSlug="holidaysale-mysterygame8-2026",
    promotions={"promotionalOffers": [],
                "upcomingPromotionalOffers": offers("2026-12-23T16:00:00.000Z", "2026-12-24T16:00:00.000Z")})


def parse(*elems, now=NOW):
    payload = {"data": {"Catalog": {"searchStore": {"elements": copy.deepcopy(list(elems))}}}}
    return freebies.parse_epic_freebies(payload, now=now)


class EpicMysteryTest(unittest.TestCase):
    def test_active_mystery_game_is_collected(self):
        items = parse(DUNGEON, MYSTERY8)
        self.assertEqual([(x["title"], x["status"]) for x in items],
                         [("Dungeon Clawler", "active"), ("Mystery Game 8 - Holiday Sale 2026", "upcoming")])
        self.assertEqual(items[0]["url"], "https://store.epicgames.com/ko/p/dungeon-clawler-e9f16f")

    def test_unknown_price_and_test_seller_are_not_shown(self):
        it = parse(DUNGEON)[0]
        self.assertEqual((it["original_price"], it["original_price_text"], it["developer"], it["description"]),
                         (0, "", "", ""))
        for variant in ("detail", "home"):
            card = build.freebie_card(it, set(), variant=variant)
            self.assertIn('<strong class="now-free">0원</strong>', card)
            self.assertNotIn("→</span>", card)          # '0 → 0원' 금지
            self.assertNotIn("Epic Dev Test Account", card)

    def test_broken_slug_goes_to_free_games_page(self):
        self.assertEqual(parse(MYSTERY8)[0]["url"], "https://store.epicgames.com/ko/free-games")

    def test_always_free_game_stays_excluded(self):
        f2p = dict(DUNGEON, categories=[{"path": "freegames"}, {"path": "games"}])
        self.assertEqual(parse(f2p), [])
        self.assertEqual(parse(dict(DUNGEON, categories=None)), [])

    def test_mystery_exception_needs_live_zero_price_offer(self):
        self.assertEqual(parse(dict(DUNGEON, price=price(0, 5000))), [])
        self.assertEqual(parse(dict(DUNGEON, price={})), [])
        self.assertEqual(parse(dict(DUNGEON, promotions=None)), [])
        self.assertEqual(parse(DUNGEON, now=NOW + timedelta(days=1)), [])

    def test_normal_weekly_game_is_unchanged(self):
        weekly = dict(DUNGEON, price=price(15000), productSlug=None, urlSlug="weekly-game",
                      seller={"name": "Studio"}, description="설명")
        it = parse(weekly)[0]
        self.assertEqual((it["original_price_text"], it["developer"], it["description"], it["url"]),
                         ("₩15,000", "Studio", "설명", "https://store.epicgames.com/ko/p/weekly-game"))


if __name__ == "__main__":
    unittest.main()
