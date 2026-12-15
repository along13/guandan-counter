"""掼蛋记牌器计数逻辑（与界面无关）。

两副牌共 108 张：
- 2~A 每个点数 8 张，大王 2 张，小王 2 张
- ★ 表示红桃级牌（逢人配），2 张
- 标了级牌后，级牌那一列只算非红桃的 6 张
"""

from __future__ import annotations

from dataclasses import dataclass

STAR = "★"
BIG_JOKER = "大"
SMALL_JOKER = "小"

# 显示顺序，和游戏里的记牌器一样
RANKS: list[str] = [STAR, BIG_JOKER, SMALL_JOKER, "2", "A", "K", "Q", "J",
                    "10", "9", "8", "7", "6", "5", "4", "3"]
# 能当级牌的点数
LEVEL_RANKS: list[str] = ["2", "3", "4", "5", "6", "7", "8", "9", "10",
                          "J", "Q", "K", "A"]

HAND_SIZE = 27
TOTAL_CARDS = 108


@dataclass
class _Change:
    rank: str
    delta: int
    from_hand: bool


@dataclass
class _LevelChange:
    old_level: str | None
    old_played: dict[str, int]


@dataclass
class _Snapshot:
    """批量操作前的完整状态，撤销时一次恢复。"""
    level: str | None
    played: dict[str, int]
    hand_count: int


_UNSET = object()


class Counter:
    def __init__(self) -> None:
        self.level: str | None = None
        self.played: dict[str, int] = {r: 0 for r in RANKS}
        self.hand_count = 0
        self._history: list[_Change | _LevelChange | _Snapshot] = []

    # ---------- 查询 ----------
    def base(self, rank: str) -> int:
        if rank in (STAR, BIG_JOKER, SMALL_JOKER):
            return 2
        if rank == self.level:
            return 6
        return 8

    def remaining(self, rank: str) -> int:
        return self.base(rank) - self.played[rank]

    def total_remaining(self) -> int:
        return sum(self.remaining(r) for r in RANKS)

    def can_undo(self) -> bool:
        return bool(self._history)

    # ---------- 操作 ----------
    def change(self, rank: str, delta: int, from_hand: bool = False) -> bool:
        """delta=+1 表示出了一张（剩余减 1），delta=-1 表示撤回一张。"""
        if rank not in self.played:
            raise KeyError(rank)
        new = self.played[rank] + delta
        if new < 0 or new > self.base(rank):
            return False
        if from_hand and self.hand_count + delta < 0:
            return False
        self.played[rank] = new
        if from_hand:
            self.hand_count += delta
        self._history.append(_Change(rank, delta, from_hand))
        return True

    def play(self, rank: str, from_hand: bool = False) -> bool:
        return self.change(rank, +1, from_hand)

    def unplay(self, rank: str, from_hand: bool = False) -> bool:
        return self.change(rank, -1, from_hand)

    def set_level(self, rank: str | None) -> None:
        """标级牌；对同一个点数再标一次表示取消。"""
        if rank is not None and rank not in LEVEL_RANKS:
            raise ValueError(f"{rank} 不能作为级牌")
        if rank == self.level:
            rank = None
        self._history.append(_LevelChange(self.level, dict(self.played)))
        self.level = rank
        if rank is not None and self.played[rank] > 6:
            self.played[rank] = 6

    def apply_batch(self, counts: dict[str, int], from_hand: bool = True,
                    level=_UNSET) -> None:
        """一次扣掉多张牌（比如识别出的手牌），可以顺便设级牌。撤销时算一步。
        有任何一列不够扣，就报 ValueError，状态不变。"""
        new_level = self.level if level is _UNSET else level
        if new_level is not None and new_level not in LEVEL_RANKS:
            raise ValueError(f"{new_level} 不能作为级牌")
        snap = _Snapshot(self.level, dict(self.played), self.hand_count)
        played = dict(self.played)
        old_level = self.level
        self.level = new_level
        try:
            if new_level is not None and played[new_level] > 6:
                played[new_level] = 6
            for rank, n in counts.items():
                if n < 0 or rank not in played:
                    raise ValueError(f"无效：{rank}={n}")
                if played[rank] + n > self.base(rank):
                    raise ValueError(f"{rank} 只剩 {self.base(rank) - played[rank]} 张，不够扣 {n} 张")
                played[rank] += n
        except ValueError:
            self.level = old_level
            raise
        self.played = played
        if from_hand:
            self.hand_count += sum(counts.values())
        self._history.append(snap)

    def undo(self) -> bool:
        if not self._history:
            return False
        item = self._history.pop()
        if isinstance(item, _Snapshot):
            self.level, self.played, self.hand_count = item.level, item.played, item.hand_count
        elif isinstance(item, _Change):
            self.played[item.rank] -= item.delta
            if item.from_hand:
                self.hand_count -= item.delta
        else:
            self.level = item.old_level
            self.played = item.old_played
        return True

    def reset(self, keep_level: bool = True) -> None:
        self.played = {r: 0 for r in RANKS}
        self.hand_count = 0
        self._history.clear()
        if not keep_level:
            self.level = None
