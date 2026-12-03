"""RelatedIndex 가 기존 build_related 전수 탐색과 100% 동일한 HTML 을 내는지 검증한다."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build


def _game(appid: int, *, name: str = "", korean: int = 1, genres: str = "액션, 인디",
          has_demo: int = 0, app_type: str = "game", discount_pct: int = 0,
          adult: int = 0, release_date: str = "2026-01-01") -> dict:
    return {
        "appid": appid,
        "name": name or f"Game {appid}",
        "korean": korean,
        "genres": genres,
        "has_demo": has_demo,
        "app_type": app_type,
        "discount_pct": discount_pct,
        "price_final": 10000 if not discount_pct else 5000,
        "price_initial": 10000,
        "price_last": "2026-12-03",
        "adult": adult,
        "release_date": release_date,
        "header_image": f"https://example.com/{appid}.jpg",
        "history": [],
    }


class RelatedIndexTest(unittest.TestCase):
    def test_exact_equivalence_and_edge_cases(self):
        # 같은 signature 버킷에 5개 초과를 넣어 top-5 유지 + 자기 자신 제외 시 정확한 4번째 항목 선택을 검증한다.
        games = [
            _game(101, korean=1, genres="액션, 인디", release_date="2026-10-01"),
            _game(102, korean=1, genres="액션, 인디", release_date="2026-10-02"),
            _game(103, korean=1, genres="액션, 인디", release_date="2026-10-02"),  # 동률 시 appid 내림차순
            _game(104, korean=1, genres="액션, 인디", release_date="2026-10-03"),
            _game(105, korean=1, genres="액션, 인디", release_date="2026-10-04"),
            _game(106, korean=1, genres="액션, 인디", release_date="2026-09-01"),
            # 성인 게임은 장르가 완전히 겹쳐도 제외되어야 한다.
            _game(199, korean=1, genres="액션, 인디, 어드벤처", adult=1, release_date="2026-12-01"),
            # 데모·할인·빈 장르 변형
            _game(201, korean=1, genres="퍼즐", has_demo=1, discount_pct=50, release_date="2026-08-01"),
            _game(202, korean=1, genres="", app_type="demo", discount_pct=0, release_date="2026-07-01"),
            _game(203, korean=0, genres=" ,  ", has_demo=0, discount_pct=20, release_date="2026-06-01"),
            _game(204, korean=0, genres="시뮬레이션", has_demo=0, discount_pct=0, release_date="2026-05-01"),
        ]
        idx = build.RelatedIndex(games)

        for g in games:
            expected = build.build_related(g, games)
            actual = build.build_related(g, games, related_index=idx)
            self.assertEqual(actual, expected, f"Mismatch for appid={g['appid']}")

        # 외부 항목(예: 소프트웨어 목록에서 제외된 앱) 조회도 동일해야 한다.
        external = _game(999, korean=1, genres="액션, 어드벤처", release_date="2026-11-01")
        self.assertEqual(
            build.build_related(external, games, related_index=idx),
            build.build_related(external, games),
        )

    def test_zero_and_fewer_than_four_matches(self):
        only_one = [_game(1, korean=1, genres="액션")]
        idx_one = build.RelatedIndex(only_one)
        self.assertEqual(build.build_related(only_one[0], only_one, related_index=idx_one), "")
        self.assertEqual(build.build_related(only_one[0], only_one), "")

        few = [
            _game(10, korean=1, genres="액션"),
            _game(11, korean=1, genres="액션"),
            _game(12, korean=1, genres="퍼즐"),
        ]
        idx_few = build.RelatedIndex(few)
        for g in few:
            self.assertEqual(
                build.build_related(g, few, related_index=idx_few),
                build.build_related(g, few),
            )

    def test_build_detail_byte_for_byte_identical(self):
        games = [
            _game(301, korean=1, genres="RPG, 인디", release_date="2026-11-01"),
            _game(302, korean=1, genres="RPG, 인디", release_date="2026-11-02"),
            _game(303, korean=1, genres="RPG", has_demo=1, release_date="2026-10-15"),
            _game(304, korean=0, genres="인디", discount_pct=30, release_date="2026-09-20"),
            _game(305, korean=1, genres="전략", adult=1, release_date="2026-12-01"),
        ]
        idx = build.RelatedIndex(games)
        for g in games:
            d_slow = build.build_detail(g, games, "2026-12-03 10:00", {})
            d_fast = build.build_detail(g, games, "2026-12-03 10:00", {}, related_index=idx)
            self.assertEqual(d_fast, d_slow)


if __name__ == "__main__":
    unittest.main()
