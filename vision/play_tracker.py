"""出牌区去重逻辑（和界面、截图无关，方便测试）。

每个玩家的出牌区每隔几百毫秒识别一次，得到一个"牌面签名"（点数 -> 张数）。
- 连续 stable_frames 帧结果一样，才认为画面稳定了（避开出牌动画）；
- 稳定后的牌面和上次记下的不一样，才算这家出了新的一手；
- 中间没看到过空画面，新牌面又是上次的"超集"：说明上次少认了几张，只补扣差额；
- 中间没看到过空画面，新牌面是上次的"子集"：多半是这一帧漏认了，忽略。
"""

from __future__ import annotations

Sig = tuple[tuple[str, int], ...]


def to_sig(counts: dict[str, int]) -> Sig:
    return tuple(sorted((k, v) for k, v in counts.items() if v > 0))


def _is_sub(a: dict[str, int], b: dict[str, int]) -> bool:
    """a 是否是 b 的子集（每个点数 a 的张数都不超过 b）。"""
    return all(b.get(k, 0) >= v for k, v in a.items())


class RegionTracker:
    def __init__(self, stable_frames: int = 2) -> None:
        self.stable_frames = stable_frames
        self.reset()

    def reset(self) -> None:
        self._cand: Sig | None = None
        self._n = 0
        self.committed: dict[str, int] = {}
        self._saw_empty = True

    def feed(self, counts: dict[str, int]) -> dict[str, int]:
        """喂一帧识别结果，返回这一帧需要扣掉的牌（大多数时候是空的）。"""
        sig = to_sig(counts)
        if sig == self._cand:
            self._n += 1
        else:
            self._cand, self._n = sig, 1
        if self._n != self.stable_frames:
            return {}

        cur = dict(sig)
        if not cur:                      # 画面清空：一轮结束 / 这家还没出 / 不出
            self._saw_empty = True
            self.committed = {}
            return {}
        if cur == self.committed:
            return {}

        prev = self.committed
        if prev and not self._saw_empty:
            if _is_sub(cur, prev):       # 比上次少：漏认，忽略
                return {}
            if _is_sub(prev, cur):       # 比上次多：上次少认了，只补差额
                self.committed = cur
                return {k: v - prev.get(k, 0) for k, v in cur.items() if v - prev.get(k, 0) > 0}
        self.committed = cur
        self._saw_empty = False
        return cur
