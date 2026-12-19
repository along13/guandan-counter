"""手牌识别：在截图里用模板匹配牌角的点数和花色。

识别结果里的 key 和计数逻辑 core.counter 一致：'2'~'A'、'大'、'小'、'★'。
"""

from __future__ import annotations

import os
import sys
from collections import Counter as _Tally
from dataclasses import dataclass

import numpy as np
import cv2

from vision.imgio import imread, ink

RANK_ORDER = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]


def template_dir() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", "templates")


@dataclass
class Card:
    rank: str          # '2'..'A'，或 'BJ'/'SJ'
    suit: str          # 's' 'h' 'c' 'd' 'star'，王为 ''，没认出花色为 '?'
    x: int
    y: int
    w: int
    h: int
    score: float

    def key(self, level: str | None) -> str:
        """换算成记牌器的列名。"""
        if self.rank == "BJ":
            return "大"
        if self.rank == "SJ":
            return "小"
        if self.suit == "star" or (level and self.rank == level and self.suit == "h"):
            return "★"
        return self.rank


class TemplateDetector:
    def __init__(self, tdir: str | None = None, rank_thr: float = 0.80, suit_thr: float = 0.60) -> None:
        tdir = tdir or template_dir()
        self.rank_thr = rank_thr
        self.suit_thr = suit_thr
        self.ranks: list[tuple[str, np.ndarray]] = []
        self.suits: list[tuple[str, np.ndarray]] = []
        for f in sorted(os.listdir(tdir)):
            if not f.endswith(".png"):
                continue
            t = imread(os.path.join(tdir, f))[:, :, 0]   # 模板本来就是单通道灰度
            name = f[:-4]
            if name == "joker":
                self.ranks.append(("JOKER", t))
            elif name.startswith("rank_"):
                self.ranks.append((name.split("_")[1], t))
            elif name.startswith("suit_"):
                self.suits.append((name[5:], t))
        if not self.ranks:
            raise FileNotFoundError(f"模板目录里没有模板：{tdir}")

    # ---------- 主流程 ----------
    def detect(self, img_bgr: np.ndarray) -> list[Card]:
        """在原尺寸下识别；张数明显不对时，换几个缩放比例再试，取张数最接近 27 的结果。"""
        best: list[Card] = self._detect_once(img_bgr)
        if 24 <= len(best) <= 27:
            return best
        for s in (0.9, 1.1, 0.8, 1.25, 0.67, 1.5):
            small = cv2.resize(img_bgr, None, fx=s, fy=s,
                               interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            cards = self._detect_once(small)
            for c in cards:   # 坐标换回原图
                c.x, c.y, c.w, c.h = int(c.x / s), int(c.y / s), int(c.w / s), int(c.h / s)
            if abs(len(cards) - 27) < abs(len(best) - 27):
                best = cards
            if 24 <= len(best) <= 27:
                break
        return best

    # ---------- 出牌区：牌可能比手牌小，需要换比例 ----------
    SCALES = (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2.0, 0.9, 0.8, 0.7)

    def detect_at(self, img_bgr: np.ndarray, scale: float) -> list[Card]:
        """把图缩放 scale 倍后识别（scale>1 表示牌比模板小，要放大），坐标换回原图。"""
        if abs(scale - 1.0) < 1e-3:
            return self._detect_once(img_bgr)
        im = cv2.resize(img_bgr, None, fx=scale, fy=scale,
                        interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
        cards = self._detect_once(im)
        for c in cards:
            c.x, c.y, c.w, c.h = int(c.x / scale), int(c.y / scale), int(c.w / scale), int(c.h / scale)
        return cards

    def best_scale(self, img_bgr: np.ndarray) -> tuple[float | None, list[Card]]:
        """试一遍常见比例，取识别分数总和最高的。一张都没认出来返回 (None, [])。"""
        best_s, best_cards, best_score = None, [], 0.0
        for s in self.SCALES:
            cards = self.detect_at(img_bgr, s)
            score = sum(c.score for c in cards)
            if score > best_score + 0.05:
                best_s, best_cards, best_score = s, cards, score
        return best_s, best_cards

    def _detect_once(self, img_bgr: np.ndarray) -> list[Card]:
        g = ink(img_bgr)
        cands: list[tuple[float, int, int, int, int, str]] = []
        for name, t in self.ranks:
            th, tw = t.shape
            if th > g.shape[0] or tw > g.shape[1]:
                continue
            res = cv2.matchTemplate(g, t, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(res >= self.rank_thr)
            for x, y in zip(xs, ys):
                cands.append((float(res[y, x]), int(x), int(y), tw, th, name))

        kept = _nms(cands)
        cards: list[Card] = []
        for score, x, y, w, h, name in kept:
            if name == "JOKER":
                rank = "BJ" if _is_red(img_bgr[y:y + h, x:x + w]) else "SJ"
                cards.append(Card(rank, "", x, y, w, h, score))
            else:
                suit = self._suit_at(g, x + w, y, h)
                cards.append(Card(name, suit, x, y, w, h, score))
        cards.sort(key=lambda c: (c.x, c.y))
        return cards

    def _suit_at(self, g: np.ndarray, x: int, y: int, h: int) -> str:
        """在点数右边一小块里找花色。"""
        x0, x1 = max(x - 3, 0), min(x + 30, g.shape[1])
        y0, y1 = max(y - 4, 0), min(y + h + 2, g.shape[0])
        roi = g[y0:y1, x0:x1]
        best_name, best = "?", self.suit_thr
        for name, t in self.suits:
            if t.shape[0] > roi.shape[0] or t.shape[1] > roi.shape[1]:
                continue
            s = float(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED).max())
            if s > best:
                best_name, best = name, s
        return best_name

    # ---------- 工具 ----------
    @staticmethod
    def tally(cards: list[Card], level: str | None) -> dict[str, int]:
        return dict(_Tally(c.key(level) for c in cards))

    @staticmethod
    def guess_level(cards: list[Card]) -> str | None:
        """手里有带星的红桃级牌时，可以直接推出级牌是几。"""
        for c in cards:
            if c.suit == "star":
                return c.rank
        return None

    @staticmethod
    def draw(img_bgr: np.ndarray, cards: list[Card], level: str | None) -> np.ndarray:
        out = img_bgr.copy()
        for c in cards:
            color = (0, 200, 0) if c.suit != "?" else (0, 0, 255)
            cv2.rectangle(out, (c.x, c.y), (c.x + c.w, c.y + c.h), color, 2)
        return out


def _nms(cands: list[tuple[float, int, int, int, int, str]], overlap: float = 0.3):
    """按分数从高到低保留，去掉和已保留框重叠太多的。"""
    cands.sort(key=lambda c: -c[0])
    kept: list[tuple[float, int, int, int, int, str]] = []
    for c in cands:
        _, x, y, w, h, _ = c
        ok = True
        for k in kept:
            _, kx, ky, kw, kh, _ = k
            ix = max(0, min(x + w, kx + kw) - max(x, kx))
            iy = max(0, min(y + h, ky + kh) - max(y, ky))
            if ix * iy > overlap * min(w * h, kw * kh):
                ok = False
                break
        if ok:
            kept.append(c)
    return kept


def _is_red(patch_bgr: np.ndarray) -> bool:
    b, g, r = (patch_bgr[:, :, i].astype(int) for i in range(3))
    red = ((r > 140) & (g < 110) & (b < 110)).sum()
    dark = ((r < 100) & (g < 100) & (b < 100)).sum()
    return red > dark
