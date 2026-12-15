"""从标注好的样例截图里裁出模板。

用法：python -s tools/make_templates.py
读取 samples/labels.json，模板输出到 assets/templates/，
同时在 samples/_montage.png 生成一张预览图，用来检查裁得对不对。
"""

from __future__ import annotations

import json
import os
import sys

import numpy as np
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from vision.imgio import imread, imwrite, ink  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")
OUT = os.path.join(ROOT, "assets", "templates")

# 相对牌左上角的区域 (x0, y0, x1, y1)
RANK_BOX = (3, 2, 37, 39)
SUIT_BOX = (33, 4, 66, 37)
JOKER_BOX = (3, 2, 28, 39)
INK_T = 150   # ink 通道低于这个值算笔画


def parse(code: str) -> tuple[str, str]:
    """'Qd' -> ('Q','d')，'10c' -> ('10','c')，'★' -> ('LEVEL','star')，'BJ'/'SJ' 原样返回。"""
    if code in ("BJ", "SJ"):
        return code, ""
    if code == "★":
        return "LEVEL", "star"
    return code[:-1], code[-1]


def tight(gray: np.ndarray, pad: int = 2) -> tuple[int, int, int, int]:
    """笔画的外接框（相对 gray）。"""
    ys, xs = np.where(gray < INK_T)
    if len(xs) == 0:
        return 0, 0, gray.shape[1], gray.shape[0]
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, gray.shape[1])
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, gray.shape[0])
    return x0, y0, x1, y1


def split_rank_suit(g: np.ndarray, x: int, y: int) -> tuple[np.ndarray, np.ndarray]:
    """在牌角区域里找连通块：最右边的那块是花色，花色左边的是点数。"""
    region = g[y + RANK_BOX[1]:y + RANK_BOX[3], x + RANK_BOX[0]:x + SUIT_BOX[2]]
    binary = (region < INK_T).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    comps = [stats[i] for i in range(1, n) if stats[i][cv2.CC_STAT_AREA] >= 12]
    # 花色：右边缘最靠右的连通块
    suit = max(comps, key=lambda s: s[0] + s[2])
    suit_left = suit[0]
    rank_comps = [s for s in comps if s[0] + s[2] <= suit_left + 1]
    rx0 = min(s[0] for s in rank_comps)
    rx1 = max(s[0] + s[2] for s in rank_comps)
    ry0 = min(s[1] for s in rank_comps)
    ry1 = max(s[1] + s[3] for s in rank_comps)
    sx0, sx1 = suit_left, suit[0] + suit[2]
    sy0, sy1 = suit[1], suit[1] + suit[3]
    h, w = region.shape
    rank_img = region[max(ry0 - 2, 0):min(ry1 + 2, h), max(rx0 - 2, 0):min(rx1 + 1, suit_left - 1)]
    suit_img = region[max(sy0 - 2, 0):min(sy1 + 2, h), max(sx0 - 1, 0):min(sx1 + 2, w)]
    return rank_img, suit_img


def main() -> None:
    labels = json.load(open(os.path.join(SAMPLES, "labels.json"), encoding="utf-8"))
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))

    saved: dict[str, np.ndarray] = {}
    for fname, lab in labels.items():
        if fname.startswith("_"):
            continue
        img = imread(os.path.join(SAMPLES, fname))
        g = ink(img)
        step = lab["step"]
        for col in lab["columns"]:
            n = len(col["cards"])
            for i, code in enumerate(col["cards"]):
                x, y = col["left"], col["bottom"] - (n - 1 - i) * step
                rank, suit = parse(code)
                if rank in ("BJ", "SJ"):
                    key = "joker"
                    if key not in saved:
                        x0, y0, x1, y1 = JOKER_BOX
                        sub = g[y + y0:y + y1, x + x0:x + x1]
                        tx0, ty0, tx1, ty1 = tight(sub)
                        saved[key] = sub[ty0:ty1, tx0:tx1]
                    continue
                if rank == "LEVEL":
                    rank = lab["level"]
                red = suit in ("h", "d", "star")
                rkey = f"rank_{rank}_{'r' if red else 'b'}"
                skey = f"suit_{suit}"
                if rkey not in saved or skey not in saved:
                    rank_img, suit_img = split_rank_suit(g, x, y)
                    saved.setdefault(rkey, rank_img)
                    saved.setdefault(skey, suit_img)

    for key, t in sorted(saved.items()):
        imwrite(os.path.join(OUT, key + ".png"), t)
    print(f"共 {len(saved)} 个模板：", ", ".join(sorted(saved)))

    # 预览拼图
    cell = 60
    keys = sorted(saved)
    cols_n = 10
    rows_n = (len(keys) + cols_n - 1) // cols_n
    mont = np.full((rows_n * (cell + 14), cols_n * cell), 255, np.uint8)
    for idx, k in enumerate(keys):
        t = saved[k]
        r, c = divmod(idx, cols_n)
        h, w = min(t.shape[0], cell), min(t.shape[1], cell)
        mont[r * (cell + 14):r * (cell + 14) + h, c * cell:c * cell + w] = t[:h, :w]
        cv2.putText(mont, k.replace("rank_", "").replace("suit_", "s_"),
                    (c * cell + 1, r * (cell + 14) + cell + 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.32, 0, 1)
    imwrite(os.path.join(SAMPLES, "_montage.png"), cv2.resize(mont, None, fx=2, fy=2,
                                                               interpolation=cv2.INTER_NEAREST))


if __name__ == "__main__":
    main()
