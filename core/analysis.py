"""掼蛋牌型分析（纯规则，不联网、不点鼠标）。

输入：
- remaining：记牌器里每一列"外面还剩几张"（已经扣掉了自己的手牌和出过的牌，
  所以就是另外三家手里的牌合计）；
- level：本局级牌；
- my_cards：自己当前手里的牌 [(列名, 花色)]，花色 's' 'h' 'c' 'd'，不知道花色为 '?'，王和 ★ 为 ''；
- suit_seen：已经见过的牌按"点数+花色"计数（用来判断外面还能不能凑出某个同花顺）。

规则要点：
- 单张大小：2 < 3 < … < A < 级牌 < 小王 < 大王；★（红桃级牌）单出就是级牌；
- 炸弹大小：4 炸 < 5 炸 < 同花顺 < 6 炸 < 7 炸 < 8 炸 < … < 天王炸（4 张王）；
- ★ 可以当任何非王的牌用；
- 顺子 / 同花顺按自然顺序，A 可以当 1（A2345）或当 A（10JQKA）。
"""

from __future__ import annotations

from collections import Counter as Tally
from dataclasses import dataclass, field

STAR, BIG, SMALL = "★", "大", "小"
NAT = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
SUITS = ["s", "h", "c", "d"]
SUIT_SYM = {"s": "♠", "h": "♥", "c": "♣", "d": "♦"}
WINDOWS: list[list[str]] = [["A", "2", "3", "4", "5"]] + [NAT[i:i + 5] for i in range(9)]

JOKER_BOMB = 1000


def order(key: str, level: str | None) -> int:
    """单张大小（越大越大）。"""
    if key == BIG:
        return 16
    if key == SMALL:
        return 15
    if key == STAR or (level and key == level):
        return 14
    return NAT.index(key)


def bomb_power(size: int, rank: str, level: str | None) -> tuple[int, int]:
    """n 张炸弹的大小：先比张数（5 炸和 6 炸之间插着同花顺），再比点数。"""
    tier = {4: 40, 5: 50}.get(size, size * 10)
    return tier, order(rank, level)


def sf_power(window_idx: int) -> tuple[int, int]:
    return 55, window_idx


def window_label(w: list[str]) -> str:
    return f"{w[0]}-{w[-1]}"


@dataclass
class Plan:
    power: tuple[int, int]
    text: str


@dataclass
class Analysis:
    wild_out: int = 0
    outside_bombs: list[tuple[str, int]] = field(default_factory=list)   # (点数, 最多几张)
    outside_joker_bomb: bool = False
    outside_sf: list[str] = field(default_factory=list)                 # 可能的同花顺描述
    outside_sf_total: int = 0
    outside_best: Plan | None = None
    my_best: Plan | None = None
    my_best_safe: bool | None = None
    top_singles: list[str] = field(default_factory=list)
    top_pairs: list[str] = field(default_factory=list)
    top_triples: list[str] = field(default_factory=list)
    plans: list[Plan] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _fmt_size(n: int) -> str:
    return {4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九", 10: "十"}.get(n, str(n))


def analyze(remaining: dict[str, int], level: str | None,
            my_cards: list[tuple[str, str]], suit_seen: dict[str, int]) -> Analysis:
    a = Analysis()
    w_out = remaining.get(STAR, 0)
    a.wild_out = w_out
    my = Tally(k for k, _ in my_cards)
    k_wild = my.get(STAR, 0)

    # ---------- 外面的炸弹 ----------
    out_plans: list[Plan] = []
    for r in NAT:
        n = remaining.get(r, 0) + w_out
        if n >= 4 and remaining.get(r, 0) > 0:
            a.outside_bombs.append((r, n))
            out_plans.append(Plan(bomb_power(n, r, level), f"{r} {_fmt_size(n)}炸"))
    a.outside_bombs.sort(key=lambda x: bomb_power(x[1], x[0], level), reverse=True)
    if remaining.get(BIG, 0) == 2 and remaining.get(SMALL, 0) == 2:
        a.outside_joker_bomb = True
        out_plans.append(Plan((JOKER_BOMB, 0), "天王炸"))

    # 外面的同花顺：每个花色每个窗口，缺的位置能不能用外面的 ★ 补上
    for wi in range(len(WINDOWS) - 1, -1, -1):
        win = WINDOWS[wi]
        for s in SUITS:
            missing = 0
            for r in win:
                copies = 0 if (level and r == level and s == "h") else 2
                avail = min(copies - suit_seen.get(r + s, 0), remaining.get(r, 0))
                if avail <= 0:
                    missing += 1
            if missing <= w_out:
                a.outside_sf_total += 1
                if len(a.outside_sf) < 3:
                    a.outside_sf.append(f"{SUIT_SYM[s]}{window_label(win)}")
                out_plans.append(Plan(sf_power(wi), f"同花顺 {SUIT_SYM[s]}{window_label(win)}"))
    if out_plans:
        a.outside_best = max(out_plans, key=lambda p: p.power)

    # ---------- 我的牌：全大的单 / 对 / 三 ----------
    out_single = max((order(k, level) for k, v in remaining.items() if v > 0), default=-1)

    def out_max_group(n: int) -> int:
        best = -1
        for k, v in remaining.items():
            if v <= 0:
                continue
            if k in (BIG, SMALL):
                ok = v >= n and n <= 2
            elif k == STAR:
                ok = v >= n          # ★★ 就是一对级牌
            else:
                ok = v + w_out >= n
            if ok:
                best = max(best, order(k, level))
        return best

    out_pair, out_triple = out_max_group(2), out_max_group(3)
    shown = sorted(my, key=lambda k: order(k, level), reverse=True)
    for k in shown:
        o = order(k, level)
        if o >= out_single:
            a.top_singles.append(k)
        if my[k] >= 2 and o >= out_pair:
            a.top_pairs.append(k)
        if my[k] >= 3 and k not in (BIG, SMALL) and o >= out_triple:
            a.top_triples.append(k)

    # ---------- 我的炸弹 & ★ 的用法 ----------
    plans: list[Plan] = []
    natural_bombs = {r for r in NAT if my.get(r, 0) >= 4}
    for r in NAT:
        c = my.get(r, 0)
        if c == 0:
            continue
        for j in range(0, k_wild + 1):
            n = c + j
            if n < 4:
                continue
            if j == 0:
                txt = f"{r}×{c} → {r} {_fmt_size(n)}炸"
            else:
                txt = f"{r}×{c} + ★×{j} → {r} {_fmt_size(n)}炸"
            plans.append(Plan(bomb_power(n, r, level), txt))
    if my.get(BIG, 0) == 2 and my.get(SMALL, 0) == 2:
        plans.append(Plan((JOKER_BOMB, 0), "大王×2 + 小王×2 → 天王炸"))

    have = {(k, s) for k, s in my_cards if s in SUITS and k in NAT}
    unknown_suits = sum(1 for k, s in my_cards if k in NAT and s not in SUITS)
    for wi, win in enumerate(WINDOWS):
        for s in SUITS:
            got = [r for r in win if (r, s) in have]
            missing = [r for r in win if (r, s) not in have]
            if len(missing) > k_wild:
                continue
            breaks = sorted({r for r in got if r in natural_bombs})
            txt = f"{SUIT_SYM[s]}{' '.join(got)}"
            if missing:
                txt += f" + ★(补{''.join(missing)})"
            txt += f" → 同花顺 {SUIT_SYM[s]}{window_label(win)}"
            if breaks:
                txt += f"（会拆 {'、'.join(breaks)} 炸）"
            plans.append(Plan(sf_power(wi), txt))
    if unknown_suits:
        a.notes.append(f"有 {unknown_suits} 张牌不知道花色（手动扣的），同花顺分析不完整")

    plans.sort(key=lambda p: p.power, reverse=True)
    # 同一个结果只留一条（比如 ★ 用 1 张和用 2 张都能成同样的炸）
    seen, uniq = set(), []
    for p in plans:
        key = p.text.split("→")[-1]
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    a.plans = uniq[:4]
    if uniq:
        a.my_best = uniq[0]
        a.my_best_safe = a.outside_best is None or uniq[0].power >= a.outside_best.power
    return a


def to_html(a: Analysis, has_hand: bool) -> str:
    """压缩成几行，放在记牌器下面显示。"""
    lines = []
    bombs = "、".join(f"{r}({n}张)" for r, n in a.outside_bombs[:5]) or "无"
    more = f" 等{len(a.outside_bombs)}种" if len(a.outside_bombs) > 5 else ""
    jb = "<b style='color:#ff7070'>可能有天王炸</b>" if a.outside_joker_bomb else "无天王炸"
    sf = ("可能有 " + "、".join(a.outside_sf) + (f" 等{a.outside_sf_total}种" if a.outside_sf_total > 3 else "")
          if a.outside_sf_total else "无同花顺")
    lines.append(f"<b>外面</b>：炸弹 {bombs}{more}；{sf}；{jb}；★×{a.wild_out}")
    if not has_hand:
        lines.append("<span style='color:#8a93a6'>识别或扣过手牌后，这里会分析你的牌（全大的牌、★ 的用法）</span>")
        return "<br>".join(lines)

    def fmt(xs):
        return " ".join(xs) if xs else "—"
    lines.append(f"<b>我的全大</b>（不算炸弹）：单 {fmt(a.top_singles)}；对 {fmt(a.top_pairs)}；三 {fmt(a.top_triples)}")
    if a.plans:
        lines.append("<b>炸弹/★</b>：" + "；".join(p.text for p in a.plans[:3]))
        if a.my_best_safe is False and a.outside_best:
            lines.append(f"<span style='color:#ff9050'>⚠ 你最大的 {a.my_best.text.split('→')[-1].strip()} "
                         f"外面可能被 {a.outside_best.text} 压住</span>")
        elif a.my_best_safe:
            lines.append(f"<span style='color:#7fd17f'>✓ 你最大的 {a.my_best.text.split('→')[-1].strip()} 外面压不住</span>")
    else:
        lines.append("<b>炸弹/★</b>：手里暂时凑不出炸弹或同花顺")
    for n in a.notes:
        lines.append(f"<span style='color:#8a93a6'>{n}</span>")
    return "<br>".join(lines)
