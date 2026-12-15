import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.counter import Counter, RANKS, STAR, TOTAL_CARDS  # noqa: E402


def test_initial_counts():
    c = Counter()
    assert c.remaining(STAR) == 2
    assert c.remaining("大") == 2
    assert c.remaining("小") == 2
    assert c.remaining("A") == 8
    # 没标级牌时，★ 和级牌那一列会重复算 2 张
    assert c.total_remaining() == TOTAL_CARDS + 2


def test_level_makes_six_and_total_108():
    c = Counter()
    c.set_level("5")
    assert c.remaining("5") == 6
    assert c.total_remaining() == TOTAL_CARDS


def test_toggle_level_off():
    c = Counter()
    c.set_level("5")
    c.set_level("5")
    assert c.level is None
    assert c.remaining("5") == 8


def test_cannot_go_below_zero_or_above_base():
    c = Counter()
    for _ in range(2):
        assert c.play("大")
    assert not c.play("大")
    assert c.remaining("大") == 0
    assert not Counter().unplay("3")


def test_level_clamps_played():
    c = Counter()
    for _ in range(8):
        c.play("7")
    c.set_level("7")
    assert c.remaining("7") == 0
    c.undo()
    assert c.level is None
    assert c.played["7"] == 8


def test_hand_count_and_undo():
    c = Counter()
    c.play("A", from_hand=True)
    c.play("A", from_hand=True)
    c.play("K")
    assert c.hand_count == 2
    assert c.remaining("A") == 6
    c.undo()
    c.undo()
    assert c.hand_count == 1
    assert c.remaining("K") == 8
    assert c.remaining("A") == 7


def test_reset_keeps_level():
    c = Counter()
    c.set_level("Q")
    c.play("3")
    c.reset()
    assert c.level == "Q"
    assert all(c.played[r] == 0 for r in RANKS)
    assert not c.can_undo()
