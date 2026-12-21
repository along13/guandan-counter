"""识别结果确认框：看截图上的识别框，核对、修改每个点数的张数，然后确认扣除。"""

from __future__ import annotations

import copy
import os
import sys
import time

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from core.counter import HAND_SIZE, LEVEL_RANKS, RANKS, Counter
from vision.detector import Card, TemplateDetector
from vision.imgio import imwrite

RESNIP = 2   # exec() 返回这个值表示要重新截图

DIALOG_STYLE = """
QDialog { background: #1f2430; }
QLabel { color: #eceff4; font-size: 13px; }
QLabel#rank { font-weight: bold; color: #c0c8d8; }
QLabel#warn { color: #ff8080; }
QLabel#ok { color: #7fd17f; }
QSpinBox, QComboBox {
    color: #ffffff; background: #2a2f3c; border: 1px solid #434b5e;
    border-radius: 3px; padding: 2px; font-size: 15px; font-weight: bold;
}
QSpinBox { min-width: 30px; }
QSpinBox[changed="true"] { border: 2px solid #f0c040; }
QComboBox QAbstractItemView { background: #2a2f3c; color: #eceff4; selection-background-color: #3a4152; }
QPushButton {
    color: #eceff4; background: #2e3443; border: 1px solid #434b5e;
    border-radius: 4px; padding: 5px 14px; font-size: 13px;
}
QPushButton:hover { background: #3a4152; }
QPushButton#primary { background: #b8860b; color: #1f2430; border-color: #e0b03a; font-weight: bold; }
QPushButton#primary:disabled { background: #4a4a4a; color: #888888; border-color: #555555; }
"""


def captures_dir() -> str:
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) \
        else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "captures")


def _to_pixmap(img_bgr: np.ndarray, max_w: int = 820) -> QPixmap:
    rgb = np.ascontiguousarray(img_bgr[:, :, ::-1])
    h, w, _ = rgb.shape
    qimg = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
    pm = QPixmap.fromImage(qimg)
    if w > max_w:
        pm = pm.scaledToWidth(max_w, Qt.SmoothTransformation)
    return pm


class RecognizeDialog(QDialog):
    def __init__(self, img_bgr: np.ndarray, cards: list[Card], counter: Counter,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("识别手牌 - 请核对")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setStyleSheet(DIALOG_STYLE)
        self.img = img_bgr
        self.cards = cards
        self.counter = counter
        self.detected: dict[str, int] = {}

        # 截图预览
        preview = QLabel()
        preview.setPixmap(_to_pixmap(TemplateDetector.draw(img_bgr, cards, counter.level)))
        preview.setAlignment(Qt.AlignCenter)

        # 级牌
        self.level_box = QComboBox()
        self.level_box.addItem("未设", None)
        for r in LEVEL_RANKS:
            self.level_box.addItem(r, r)
        level = counter.level or TemplateDetector.guess_level(cards)
        self.level_box.setCurrentIndex(self.level_box.findData(level) if level else 0)
        self.level_box.currentIndexChanged.connect(self._retally)
        level_tip = QLabel()
        if counter.level is None and level:
            level_tip.setText(f"（手里有带星的红桃 {level}，推测级牌是 {level}）")

        # 16 个格子
        grid = QGridLayout()
        grid.setSpacing(4)
        self.spins: dict[str, QSpinBox] = {}
        for i, rank in enumerate(RANKS):
            lab = QLabel(rank, alignment=Qt.AlignCenter)
            lab.setObjectName("rank")
            sp = QSpinBox()
            sp.setRange(0, 8)
            sp.setAlignment(Qt.AlignCenter)
            sp.setButtonSymbols(QSpinBox.NoButtons)
            sp.setToolTip("滚轮或上下键修改")
            sp.valueChanged.connect(self._validate)
            grid.addWidget(lab, 0, i)
            grid.addWidget(sp, 1, i)
            self.spins[rank] = sp

        self.info = QLabel()
        self.warn = QLabel()
        self.warn.setObjectName("warn")
        self.warn.setWordWrap(True)

        # 按钮
        btn_save = QPushButton("保存截图")
        btn_save.setToolTip("识别不准时保存下来，以后用来改进识别")
        btn_save.clicked.connect(self._save)
        btn_resnip = QPushButton("重新截图")
        btn_resnip.clicked.connect(lambda: self.done(RESNIP))
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        self.btn_ok = QPushButton("确认扣除")
        self.btn_ok.setObjectName("primary")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.accept)

        top = QHBoxLayout()
        top.addWidget(QLabel("级牌："))
        top.addWidget(self.level_box)
        top.addWidget(level_tip)
        top.addStretch(1)

        bottom = QHBoxLayout()
        bottom.addWidget(btn_save)
        bottom.addWidget(btn_resnip)
        bottom.addStretch(1)
        bottom.addWidget(btn_cancel)
        bottom.addWidget(self.btn_ok)

        lay = QVBoxLayout(self)
        lay.addWidget(preview)
        lay.addLayout(top)
        lay.addLayout(grid)
        lay.addWidget(self.info)
        lay.addWidget(self.warn)
        lay.addLayout(bottom)

        self._retally()

    # ---------- 逻辑 ----------
    def level(self) -> str | None:
        return self.level_box.currentData()

    def counts(self) -> dict[str, int]:
        return {r: sp.value() for r, sp in self.spins.items() if sp.value() > 0}

    def card_list(self) -> list[tuple[str, str]]:
        """返回核对后的 [(列名, 花色)]，保留识别出的花色，手动补增的填 '?'。"""
        lvl = self.level()
        by_key: dict[str, list[str]] = {}
        for c in self.cards:
            by_key.setdefault(c.key(lvl), []).append(c.suit)
        out: list[tuple[str, str]] = []
        for r, n in self.counts().items():
            suits = by_key.get(r, [])
            for i in range(n):
                out.append((r, suits[i] if i < len(suits) else "?"))
        return out

    def _retally(self) -> None:
        """级牌变了，红桃级牌要算到 ★ 里，所以重新统计。"""
        self.detected = TemplateDetector.tally(self.cards, self.level())
        for r, sp in self.spins.items():
            sp.blockSignals(True)
            sp.setValue(self.detected.get(r, 0))
            sp.blockSignals(False)
        self._validate()

    def _validate(self) -> None:
        counts = self.counts()
        total = sum(counts.values())
        for r, sp in self.spins.items():
            sp.setProperty("changed", sp.value() != self.detected.get(r, 0))
            sp.style().unpolish(sp)
            sp.style().polish(sp)

        unknown = sum(1 for c in self.cards if c.suit == "?")
        msg = f"识别到 {len(self.cards)} 张，合计 {total}/{HAND_SIZE} 张"
        if not self.cards:
            msg = "没在截图里认出牌，可以点「重新截图」，或者直接在下面手动填"
        if unknown:
            msg += f"（{unknown} 张没认出花色，红框标出，请核对）"
        self.info.setText(msg)

        problems = []
        if total != HAND_SIZE:
            problems.append(f"合计应该是 {HAND_SIZE} 张，现在是 {total} 张，请对照截图修改。")
        if self.counter.hand_count:
            problems.append(f"注意：之前已经扣过 {self.counter.hand_count} 张手牌，再扣会重复。")
        try:
            copy.deepcopy(self.counter).apply_batch(counts, from_hand=True, level=self.level())
            self.btn_ok.setEnabled(True)
        except ValueError as e:
            problems.append(f"无法扣除：{e}")
            self.btn_ok.setEnabled(False)
        self.warn.setText("\n".join(problems))

    def _save(self) -> None:
        d = captures_dir()
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, time.strftime("capture_%Y%m%d_%H%M%S.png"))
        imwrite(path, self.img)
        self.info.setText(f"截图已保存：{path}")
