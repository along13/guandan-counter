import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.counter import Counter, HAND_SIZE  # noqa: E402
from vision.play_tracker import RegionTracker  # noqa: E402


# ---------- 去重逻辑 ----------
def feed_n(t, counts, n):
    out = []
    for _ in range(n):
        out.append(t.feed(counts))
    return [d for d in out if d]


def test_needs_stable_frames():
    t = RegionTracker(stable_frames=2)
    assert t.feed({"8": 2}) == {}
    assert t.feed({"8": 2}) == {"8": 2}
    # 画面一直不变，不重复扣
    assert feed_n(t, {"8": 2}, 5) == []


def test_animation_flicker_ignored():
    t = RegionTracker(stable_frames=2)
    t.feed({"8": 1})          # 动画中途只认出 1 张
    t.feed({"8": 2})
    assert t.feed({"8": 2}) == {"8": 2}


def test_same_play_after_clear_counts_again():
    t = RegionTracker(stable_frames=2)
    assert feed_n(t, {"5": 2}, 2) == [{"5": 2}]
    feed_n(t, {}, 3)          # 画面清空
    assert feed_n(t, {"5": 2}, 2) == [{"5": 2}]


def test_new_play_replaces_without_clear():
    t = RegionTracker(stable_frames=2)
    feed_n(t, {"5": 2}, 2)
    assert feed_n(t, {"9": 2}, 2) == [{"9": 2}]


def test_superset_only_adds_difference():
    t = RegionTracker(stable_frames=2)
    feed_n(t, {"7": 2}, 2)                       # 少认了一张
    assert feed_n(t, {"7": 3}, 2) == [{"7": 1}]  # 只补 1 张


def test_subset_dropout_ignored():
    t = RegionTracker(stable_frames=2)
    feed_n(t, {"K": 3, "4": 2}, 2)
    assert feed_n(t, {"K": 3}, 3) == []           # 这几帧漏认了对 4
    assert feed_n(t, {"K": 3, "4": 2}, 2) == []   # 又认全了，也不重复扣


# ---------- 计数逻辑 ----------
def test_apply_play_updates_player_and_undo():
    c = Counter()
    applied, dropped = c.apply_play("上家", {"8": 2, "大": 1})
    assert applied == {"8": 2, "大": 1} and dropped == {}
    assert c.player_left["上家"] == HAND_SIZE - 3
    assert c.remaining("8") == 6 and c.remaining("大") == 1
    assert c.last_play["上家"] == {"8": 2, "大": 1}
    c.undo()
    assert c.player_left["上家"] == HAND_SIZE and c.remaining("8") == 8 and c.last_play["上家"] == {}


def test_apply_play_clamps_overflow():
    c = Counter()
    applied, dropped = c.apply_play("下家", {"大": 3})
    assert applied == {"大": 2} and dropped == {"大": 1}
    assert c.player_left["下家"] == HAND_SIZE - 2


def test_adjust_player_and_reset():
    c = Counter()
    assert c.adjust_player("对家", -1)
    assert c.player_left["对家"] == HAND_SIZE - 1
    assert not c.adjust_player("对家", +2)   # 不能超过 27
    c.reset()
    assert c.player_left["对家"] == HAND_SIZE


# ---------- 出牌区识别（用样例手牌裁一块、缩小，模拟出牌区） ----------
cv2 = pytest.importorskip("cv2")


@pytest.mark.parametrize("shrink", [1.0, 0.8, 0.7, 0.6])
def test_played_cards_scaled(shrink):
    import numpy as np
    from vision.detector import TemplateDetector
    from vision.imgio import imread
    img = imread(os.path.join(ROOT, "samples", "hand2.jpg"))
    crop = img[148:255, 546:700]       # 最下面一排的 8♣、7♣
    crop = cv2.resize(crop, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA)
    canvas = np.full((crop.shape[0] + 40, crop.shape[1] + 60, 3), (90, 60, 40), np.uint8)
    canvas[20:20 + crop.shape[0], 30:30 + crop.shape[1]] = crop
    det = TemplateDetector()
    s, cards = det.best_scale(canvas)
    assert s is not None
    assert det.tally(cards, None) == {"8": 1, "7": 1}, (s, [(c.rank, c.score) for c in cards])
    # 之后用固定比例识别同样结果
    assert det.tally(det.detect_at(canvas, s), None) == {"8": 1, "7": 1}
