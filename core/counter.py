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

# 其他三家（自己的牌开局已经扣过，不在这里记）
PLAYERS: tuple[str, ...] = ("上家", "对家", "下家")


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
    player_left: dict[str, int]
    last_play: dict[str, dict[str, int]]
    my_cards: list[tuple[str, str]]
    suit_seen: dict[str, int]


_UNSET = object()


class Counter:
    def __init__(self) -> None:
        self.level: str | None = None
        self.played: dict[str, int] = {r: 0 for r in RANKS}
        self.hand_count = 0
        self.player_left: dict[str, int] = {p: HAND_SIZE for p in PLAYERS}
        self.last_play: dict[str, dict[str, int]] = {p: {} for p in PLAYERS}
        self.my_cards: list[tuple[str, str]] = []
        self.suit_seen: dict[str, int] = {}
        self._history: list[_Change | _LevelChange | _Snapshot] = []

    def _snapshot(self) -> _Snapshot:
        return _Snapshot(
            self.level, dict(self.played), self.hand_count,
            dict(self.player_left), {p: dict(v) for p, v in self.last_play.items()},
            list(self.my_cards), dict(self.suit_seen),
        )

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
            if delta > 0:
                self.my_cards.append((rank, "?"))
            else:
                for i in range(len(self.my_cards) - 1, -1, -1):
                    if self.my_cards[i][0] == rank:
                        self.my_cards.pop(i)
                        break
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
                    level=_UNSET, cards: list[tuple[str, str]] | None = None) -> None:
        """一次扣掉多张牌（比如识别出的手牌），可以顺便设级牌。撤销时算一步。
        有任何一列不够扣，就报 ValueError，状态不变。"""
        new_level = self.level if level is _UNSET else level
        if new_level is not None and new_level not in LEVEL_RANKS:
            raise ValueError(f"{new_level} 不能作为级牌")
        snap = self._snapshot()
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
            if cards is not None:
                self.my_cards.extend(cards)
                for k, s in cards:
                    if s in ("s", "h", "c", "d"):
                        self.suit_seen[k + s] = self.suit_seen.get(k + s, 0) + 1
            else:
                for rank, n in counts.items():
                    self.my_cards.extend([(rank, "?")] * n)
        self._history.append(snap)

    def undo(self) -> bool:
        if not self._history:
            return False
        item = self._history.pop()
        if isinstance(item, _Snapshot):
            self.level, self.played, self.hand_count = item.level, item.played, item.hand_count
            self.player_left, self.last_play = item.player_left, item.last_play
            self.my_cards, self.suit_seen = item.my_cards, item.suit_seen
        elif isinstance(item, _Change):
            self.played[item.rank] -= item.delta
            if item.from_hand:
                self.hand_count -= item.delta
                if item.delta > 0:
                    for i in range(len(self.my_cards) - 1, -1, -1):
                        if self.my_cards[i][0] == item.rank:
                            self.my_cards.pop(i)
                            break
                else:
                    self.my_cards.append((item.rank, "?"))
        else:
            self.level = item.old_level
            self.played = item.old_played
        return True

    def apply_play(self, player: str, counts: dict[str, int],
                   suits: list[tuple[str, str]] | None = None) -> tuple[dict[str, int], dict[str, int]]:
        """记录某一家出了一手牌：扣剩余牌、扣这家的手牌数、记下最近一手。撤销时算一步。
        不够扣的部分（多半是识别错了）不扣，放在第二个返回值里。返回 (实际扣掉的, 没扣掉的)。"""
        if player not in self.player_left:
            raise KeyError(player)
        applied: dict[str, int] = {}
        dropped: dict[str, int] = {}
        for rank, n in counts.items():
            if rank not in self.played or n <= 0:
                continue
            ok = min(n, self.remaining(rank))
            if ok:
                applied[rank] = ok
            if n - ok:
                dropped[rank] = n - ok
        if not applied:
            return applied, dropped
        self._history.append(self._snapshot())
        for rank, n in applied.items():
            self.played[rank] += n
        self.player_left[player] = max(0, self.player_left[player] - sum(applied.values()))
        self.last_play[player] = applied
        if suits:
            for k, s in suits:
                if s in ("s", "h", "c", "d") and k in applied:
                    self.suit_seen[k + s] = self.suit_seen.get(k + s, 0) + 1
        return applied, dropped

    def play_my_card(self, rank: str) -> bool:
        """打牌过程中，从自己当前分析用的手牌里去掉一张已打出的牌（不影响外面剩余数）。"""
        for i in range(len(self.my_cards) - 1, -1, -1):
            if self.my_cards[i][0] == rank:
                self._history.append(self._snapshot())
                self.my_cards.pop(i)
                return True
        return False

    def adjust_player(self, player: str, delta: int) -> bool:
        """手动修正某一家的剩余手牌数（delta=-1 少一张，+1 多一张）。"""
        new = self.player_left[player] + delta
        if new < 0 or new > HAND_SIZE:
            return False
        self._history.append(self._snapshot())
        self.player_left[player] = new
        return True

    def reset(self, keep_level: bool = True) -> None:
        self.played = {r: 0 for r in RANKS}
        self.hand_count = 0
        self.player_left = {p: HAND_SIZE for p in PLAYERS}
        self.last_play = {p: {} for p in PLAYERS}
        self.my_cards = []
        self.suit_seen = {}
        self._history.clear()
        if not keep_level:
            self.level = None
