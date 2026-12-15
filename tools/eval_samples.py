"""用 samples/ 里标注过的截图测试识别准确率。

用法：python -s tools/eval_samples.py
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from vision.detector import TemplateDetector  # noqa: E402
from vision.imgio import imread, imwrite  # noqa: E402


def expected(lab: dict) -> dict[str, int]:
    level = lab["level"]
    tally: Counter = Counter()
    for col in lab["columns"]:
        for code in col["cards"]:
            if code == "BJ":
                tally["大"] += 1
            elif code == "SJ":
                tally["小"] += 1
            elif code == "★" or (level and code[:-1] == level and code[-1] == "h"):
                tally["★"] += 1
            else:
                tally[code[:-1]] += 1
    return dict(tally)


def main() -> int:
    labels = json.load(open(os.path.join(ROOT, "samples", "labels.json"), encoding="utf-8"))
    det = TemplateDetector()
    bad = 0
    for fname, lab in labels.items():
        if fname.startswith("_"):
            continue
        img = imread(os.path.join(ROOT, "samples", fname))
        cards = det.detect(img)
        got = det.tally(cards, lab["level"])
        exp = expected(lab)
        ok = got == exp
        bad += not ok
        print(f"{fname}: 识别 {len(cards)} 张，{'正确' if ok else '有误'}；推测级牌={det.guess_level(cards)}")
        if not ok:
            for k in sorted(set(got) | set(exp)):
                if got.get(k, 0) != exp.get(k, 0):
                    print(f"   {k}: 识别 {got.get(k, 0)}，应为 {exp.get(k, 0)}")
        for c in cards:
            if c.suit == "?":
                print(f"   花色没认出：{c.rank} @({c.x},{c.y}) 分数 {c.score:.2f}")
        imwrite(os.path.join(ROOT, "samples", "_det_" + fname.replace(".jpg", ".png")),
                det.draw(img, cards, lab["level"]))
    return bad


if __name__ == "__main__":
    sys.exit(main())
