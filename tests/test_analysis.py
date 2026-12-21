import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.analysis import analyze, bomb_power, sf_power, to_html  # noqa: E402
from core.counter import Counter, RANKS  # noqa: E402


def _rem(c: Counter) -> dict[str, int]:
    return {r: c.remaining(r) for r in RANKS}


def test_bomb_and_sf_power_ordering():
    # 5炸 < 同花顺 < 6炸；级牌炸弹 > A炸
    assert bomb_power(5, "A", "2") < sf_power(0) < bomb_power(6, "3", "2")
    assert bomb_power(4, "2", "2") > bomb_power(4, "A", "2")


def test_top_singles_pairs_and_wild_bomb():
    c = Counter()
    c.apply_batch(
        {"★": 1, "大": 1, "K": 4, "A": 2},
        level="10",
        cards=[("★", ""), ("大", ""), ("K", "s"), ("K", "h"), ("K", "c"), ("K", "d"), ("A", "s"), ("A", "h")],
    )
    # 扣掉外面的大王、小王、10、★
    c.play("大")
    c.play("小")
    c.play("小")
    c.play("★")
    for _ in range(6):
        c.play("10")

    a = analyze(_rem(c), c.level, c.my_cards, c.suit_seen)
    assert "大" in a.top_singles and "A" in a.top_singles
    assert any("K 五炸" in p.text for p in a.plans)
    assert not a.outside_joker_bomb


def test_straight_flush_with_wild_and_break_bomb_warning():
    c = Counter()
    # 手里有 ♠4 5 6 7 + ★，且 7 有 4 张（凑同花顺会拆 7 炸）
    cards = [("4", "s"), ("5", "s"), ("6", "s"), ("7", "s"), ("7", "h"), ("7", "c"), ("7", "d"), ("★", "")]
    c.apply_batch({"4": 1, "5": 1, "6": 1, "7": 4, "★": 1}, level="10", cards=cards)
    a = analyze(_rem(c), c.level, c.my_cards, c.suit_seen)
    assert any("同花顺 ♠4-8" in p.text and "会拆 7 炸" in p.text for p in a.plans)


def test_play_my_card_and_suit_seen_reduces_outside_sf():
    c = Counter()
    # 外面没有 ★，且我手里有两张黑桃 10，外面就没法凑任何带黑桃 10 的同花顺
    cards = [("10", "s"), ("10", "s"), ("★", ""), ("★", "")]
    c.apply_batch({"10": 2, "★": 2}, level="2", cards=cards)
    a = analyze(_rem(c), c.level, c.my_cards, c.suit_seen)
    assert not any(s.startswith("♠") and ("6-10" in s or "10-A" in s) for s in a.outside_sf)

    # 我打出一张 10 后，my_cards 减少但不影响外面 remaining
    before = c.remaining("10")
    assert c.play_my_card("10")
    assert len(c.my_cards) == 3
    assert c.remaining("10") == before
    c.undo()
    assert len(c.my_cards) == 4


def test_to_html_renders_with_and_without_hand():
    c = Counter()
    html_no_hand = to_html(analyze(_rem(c), c.level, c.my_cards, c.suit_seen), False)
    assert "外面" in html_no_hand
    c.apply_batch({"大": 2, "小": 2}, level="2", cards=[("大", ""), ("大", ""), ("小", ""), ("小", "")])
    html_with_hand = to_html(analyze(_rem(c), c.level, c.my_cards, c.suit_seen), True)
    assert "天王炸" in html_with_hand
