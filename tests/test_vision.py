import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from core.counter import Counter  # noqa: E402

cv2 = pytest.importorskip("cv2")

from eval_samples import expected  # noqa: E402
from vision.detector import TemplateDetector  # noqa: E402
from vision.imgio import imread  # noqa: E402

LABELS = json.load(open(os.path.join(ROOT, "samples", "labels.json"), encoding="utf-8"))
SAMPLES = [k for k in LABELS if not k.startswith("_")]


@pytest.fixture(scope="module")
def det():
    return TemplateDetector()


@pytest.mark.parametrize("fname", SAMPLES)
def test_sample_recognized(det, fname):
    lab = LABELS[fname]
    cards = det.detect(imread(os.path.join(ROOT, "samples", fname)))
    assert len(cards) == 27
    assert det.tally(cards, lab["level"]) == expected(lab)


def test_guess_level(det):
    cards = det.detect(imread(os.path.join(ROOT, "samples", "hand2.jpg")))
    assert det.guess_level(cards) == "10"


def test_apply_batch_and_undo():
    c = Counter()
    c.apply_batch({"★": 1, "10": 3, "A": 2}, level="10")
    assert c.level == "10"
    assert c.remaining("10") == 3
    assert c.remaining("★") == 1
    assert c.hand_count == 6
    c.undo()
    assert c.level is None and c.hand_count == 0 and c.remaining("10") == 8


def test_apply_batch_rejects_overflow():
    c = Counter()
    with pytest.raises(ValueError):
        c.apply_batch({"大": 3})
    assert c.remaining("大") == 2 and not c.can_undo()
