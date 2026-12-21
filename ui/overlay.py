"""记牌器主窗口：无边框、置顶、可拖动的小窗。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QPoint, QRect, QSettings, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from core.counter import (
    BIG_JOKER, HAND_SIZE, LEVEL_RANKS, PLAYERS, RANKS, SMALL_JOKER, STAR, Counter,
)

AUTO_INTERVAL_MS = 350   # 自动记牌的识别间隔

# Windows 虚拟键码 -> 点数（用虚拟键码可以不受 Shift 影响）
_VK_RANK: dict[int, str] = {}
for _d in range(3, 10):
    _VK_RANK[0x30 + _d] = str(_d)          # 主键盘 3~9
    _VK_RANK[0x60 + _d] = str(_d)          # 小键盘 3~9
_VK_RANK.update({
    0x32: "2", 0x62: "2",
    0x30: "10", 0x60: "10", ord("T"): "10",
    ord("J"): "J", ord("Q"): "Q", ord("K"): "K", ord("A"): "A",
    ord("1"): "A", 0x61: "A",
    ord("X"): SMALL_JOKER, ord("D"): BIG_JOKER, ord("S"): STAR,
})

HELP_TEXT = """操作方法
  左键 / 滚轮向下：剩余张数减 1（这张牌出了）
  右键 / 滚轮向上：剩余张数加 1（点错了改回来）

键盘（先点一下记牌器窗口）
  3~9、0或T(10)、J Q K、A或1、2：对应点数减 1
  X 小王，D 大王，S ★(红桃级牌)
  按住 Shift 再按点数键：加 1
  L：标级牌（再按点数键或点某一列）
  H：开/关「扣手牌」模式
  F2：识别手牌（首次框选，之后记住区域；Shift+F2 重新框选）
  Ctrl+Z：撤销      F5：重新开局      F4：收起/展开      Esc：取消

全局快捷键（不点记牌器也能直接按，可在右键菜单开关）
  Alt + 点数键：对应点数减 1（如 Alt+A、Alt+K、Alt+2）
  Alt + Shift + 点数键：加 1
  Alt + Z：撤销      Alt + C：收起/展开      Alt + R：识别手牌
  Alt + W：开/关自动记牌      Alt + G：开/关牌力分析

自动记牌（F3 或「自动」按钮）：
       第一次打开时依次框选「上家 / 对家 / 下家」的出牌区域（框住牌出现的地方，
       别框进头像和剩余张数的数字），之后会记住。开启后每 0.35 秒看一次，
       某家出了新牌就自动扣掉，并更新这家剩余手牌数。右键菜单可以重新框选。
       下面三家的格子：左键剩余张数 -1，右键 +1（识别错了可以手动修正）。

防误触：右键菜单可勾选「允许滚轮加减」。

识别手牌：发完牌后点「识别」或按 F2，拖框选中自己的手牌，
       松开后核对数量，点「确认扣除」。之后会自动记住区域，
       想换区域时按 Shift+F2 或在核对框点「重新截图」。
扣手牌（手动）：打开「扣手牌」，把自己的 27 张牌点一遍，
       点完再关掉，然后记别人出的牌。
牌力分析（F6 或「分析」按钮）：
       实时提示外面还有哪些炸弹/同花顺、自己哪些单/对/三已经全大、以及 ★ 的最优用法。
       打牌中按住 Alt 再左键点牌格，可以从自己的分析手牌里去掉一张已出的牌。
"""

STYLE = """
QWidget#root { background: #1f2430; border: 1px solid #3a4152; border-radius: 6px; }
QLabel { color: #d8dee9; }
QLabel#status { color: #b8c0d0; font-size: 12px; }
QMessageBox { background: #1f2430; }
QMessageBox QLabel { color: #eceff4; font-size: 13px; }
QMessageBox QPushButton { min-width: 60px; padding: 4px 12px; font-size: 13px; }
QMenu { background: #2a2f3c; color: #eceff4; border: 1px solid #434b5e; }
QMenu::item { padding: 4px 20px; }
QMenu::item:selected { background: #3a4152; }
QToolTip { color: #1f2430; background: #f5f5f5; border: 1px solid #888888; }
QPushButton {
    color: #d8dee9; background: #2e3443; border: 1px solid #434b5e;
    border-radius: 4px; padding: 2px 8px; font-size: 12px;
}
QPushButton:hover { background: #3a4152; }
QPushButton:checked { background: #b8860b; color: #1f2430; border-color: #e0b03a; }
QPushButton#close { padding: 2px 6px; }
QPushButton#close:hover { background: #bf3b3b; }
QFrame#cell {
    background: #2a2f3c; border: 1px solid #3a4152; border-radius: 4px;
}
QFrame#cell:hover { border-color: #7a869e; }
QFrame#cell[level="true"] { background: #6b4e0a; border: 2px solid #f0c040; }
QFrame#cell[picking="true"] { border: 1px dashed #f0c040; }
QLabel#rank { font-size: 13px; font-weight: bold; color: #c0c8d8; }
QLabel#rank[red="true"] { color: #e06c6c; }
QLabel#count { font-size: 18px; font-weight: bold; color: #ffffff; }
QFrame#cell[high="true"][level="false"] QLabel#count { color: #f0b840; }
QFrame#cell[zero="true"] QLabel#count { color: #555c6b; }
QFrame#cell[zero="true"] QLabel#rank { color: #555c6b; }
QFrame#player { background: #2a2f3c; border: 1px solid #3a4152; border-radius: 4px; }
QFrame#player:hover { border-color: #7a869e; }
QFrame#player[flash="true"] { border: 2px solid #f0c040; }
QFrame#player[low="true"] QLabel#pcount { color: #ff7070; }
QLabel#pname { font-size: 12px; color: #c0c8d8; font-weight: bold; }
QLabel#pcount { font-size: 16px; font-weight: bold; color: #ffffff; }
QLabel#plast { font-size: 12px; color: #b8c0d0; }
QLabel#analysis {
    background: #252a36; border: 1px solid #3a4152; border-radius: 4px;
    padding: 5px 8px; font-size: 12px; color: #d8dee9;
}
"""


def _repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    for child in w.findChildren(QWidget):
        child.style().unpolish(child)
        child.style().polish(child)


class CardCell(QFrame):
    """一列：上面是点数，下面是剩余张数。"""

    clicked = Signal(str, int)   # (rank, delta)  delta=+1 出牌，-1 撤回

    def __init__(self, rank: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.rank = rank
        self.wheel_enabled = True
        self._wheel_acc = 0
        self._press_pos: QPoint | None = None
        self._dragging = False
        self.setObjectName("cell")
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(34, 50)

        self.rank_label = QLabel(rank, alignment=Qt.AlignCenter)
        self.rank_label.setObjectName("rank")
        self.rank_label.setProperty("red", rank in (STAR, BIG_JOKER))
        self.count_label = QLabel("0", alignment=Qt.AlignCenter)
        self.count_label.setObjectName("count")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(0)
        lay.addWidget(self.rank_label)
        lay.addWidget(self.count_label)

    def update_view(self, remaining: int, is_level: bool, picking: bool) -> None:
        self.count_label.setText(str(remaining))
        self.setProperty("zero", remaining == 0)
        self.setProperty("high", remaining >= 4)
        self.setProperty("level", is_level)
        self.setProperty("picking", picking and self.rank in LEVEL_RANKS)
        tip = "级牌（已扣掉 2 张红桃，按 6 张算）" if is_level else ""
        if self.rank == STAR:
            tip = "★ 红桃级牌（逢人配），共 2 张"
        self.setToolTip(tip)
        _repolish(self)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton:
            self._press_pos = e.globalPosition().toPoint()
            self._dragging = False
        elif e.button() == Qt.RightButton:
            self.clicked.emit(self.rank, -1)
        e.accept()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._press_pos is not None and (e.buttons() & Qt.LeftButton):
            win = self.window()
            gpos = e.globalPosition().toPoint()
            if not self._dragging and (gpos - self._press_pos).manhattanLength() >= 6:
                self._dragging = True
                win._begin_drag(self._press_pos)
            if self._dragging:
                win._move_drag(gpos)
        e.accept()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton:
            was_drag = self._dragging
            self._press_pos = None
            self._dragging = False
            if was_drag:
                self.window()._end_drag()
            elif e.modifiers() & Qt.AltModifier:
                self.window()._play_mine(self.rank)
            else:
                self.clicked.emit(self.rank, +1)
        e.accept()

    def wheelEvent(self, e: QWheelEvent) -> None:
        if not self.wheel_enabled:
            e.ignore()
            return
        dy = e.angleDelta().y()
        if not dy:
            e.accept()
            return
        # 方向反转时清零重新累计，避免触控板/滚轮晃动误触
        if (self._wheel_acc > 0 and dy < 0) or (self._wheel_acc < 0 and dy > 0):
            self._wheel_acc = 0
        self._wheel_acc += dy
        if abs(self._wheel_acc) >= 120:
            delta = +1 if self._wheel_acc < 0 else -1
            self._wheel_acc = 0
            self.clicked.emit(self.rank, delta)
        e.accept()


class PlayerBox(QFrame):
    """一家：名字、剩余手牌数、最近一手。左键 -1，右键 +1；按住拖动可以移动窗口。"""

    clicked = Signal(str, int)

    def __init__(self, player: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.player = player
        self._press_pos: QPoint | None = None
        self._dragging = False
        self.setObjectName("player")
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f"{player}：左键剩余 -1，右键 +1")
        self.name = QLabel(player)
        self.name.setObjectName("pname")
        self.count = QLabel(str(HAND_SIZE))
        self.count.setObjectName("pcount")
        self.last = QLabel("—")
        self.last.setObjectName("plast")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 2, 6, 2)
        lay.setSpacing(6)
        lay.addWidget(self.name)
        lay.addWidget(self.count)
        lay.addWidget(self.last, 1)
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(lambda: self._set_flash(False))

    def update_view(self, left: int, last: dict[str, int]) -> None:
        self.count.setText(f"{left}张")
        self.setProperty("low", left <= 6)
        if last:
            parts = []
            for r in RANKS:
                parts += [r] * last.get(r, 0)
            self.last.setText(" ".join(parts))
        else:
            self.last.setText("—")
        _repolish(self)

    def flash(self) -> None:
        self._set_flash(True)
        self._flash_timer.start(1200)

    def _set_flash(self, on: bool) -> None:
        self.setProperty("flash", on)
        _repolish(self)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton:
            self._press_pos = e.globalPosition().toPoint()
            self._dragging = False
        elif e.button() == Qt.RightButton:
            self.clicked.emit(self.player, +1)
        e.accept()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._press_pos is not None and (e.buttons() & Qt.LeftButton):
            gpos = e.globalPosition().toPoint()
            if not self._dragging and (gpos - self._press_pos).manhattanLength() >= 6:
                self._dragging = True
                self.window()._begin_drag(self._press_pos)
            if self._dragging:
                self.window()._move_drag(gpos)
        e.accept()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton:
            was_drag = self._dragging
            self._press_pos = None
            self._dragging = False
            if was_drag:
                self.window()._end_drag()
            else:
                self.clicked.emit(self.player, -1)
        e.accept()


class Overlay(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.counter = Counter()
        self.picking_level = False
        self.wheel_enabled = True
        self.collapsed = False
        self.hotkeys_enabled = True
        self.snip_rect: QRect | None = None
        self.play_rects: dict[str, QRect] = {}
        self.auto_on = False
        self.analysis_on = True
        self._play_scale: float | None = None
        self._last_suits: dict[str, list[tuple[str, str]]] = {}
        self._auto_warn = ""
        self._snip_queue: list[str] = []
        from vision.play_tracker import RegionTracker
        self.trackers = {p: RegionTracker() for p in PLAYERS}
        self.auto_timer = QTimer(self)
        self.auto_timer.setInterval(AUTO_INTERVAL_MS)
        self.auto_timer.timeout.connect(self._auto_tick)
        self.settings = QSettings("GuandanCounter", "GuandanCounter")
        self._drag_offset: QPoint | None = None
        from ui.hotkeys import GlobalHotkeys
        self._hotkeys = GlobalHotkeys(QApplication.instance())

        self.setWindowTitle("掼蛋记牌器")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet(STYLE)

        root = QWidget(self)
        root.setObjectName("root")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(root)

        # 工具栏
        self.btn_level = self._button("级牌", "标级牌：点这里，再点某一列 (L)", checkable=True)
        self.btn_hand = self._button("扣手牌", "打开后点的牌算作自己的手牌 (H)", checkable=True)
        self.btn_scan = self._button("识别", "识别手牌（首次框选，之后直接按上次区域；Shift+F2 重框）")
        self.btn_undo = self._button("撤销", "撤销上一步 (Ctrl+Z)")
        self.btn_reset = self._button("重开", "重新开局，保留级牌 (F5)")
        self.btn_auto = self._button("自动", "自动识别三家出牌并扣除 (F3 或 Alt+W)", checkable=True)
        self.btn_analysis = self._button("分析", "牌型分析与出牌提示 (F6 或 Alt+G)", checkable=True)
        self.btn_collapse = self._button("收起", "收起/展开牌面 (F4 或 Alt+C)")
        self.btn_help = self._button("?", "操作说明")
        self.btn_close = self._button("×", "退出")
        self.btn_close.setObjectName("close")

        self.btn_level.clicked.connect(self._toggle_picking)
        self.btn_hand.clicked.connect(self.refresh)
        self.btn_scan.clicked.connect(self._recognize)
        self.btn_undo.clicked.connect(self._undo)
        self.btn_reset.clicked.connect(self._reset)
        self.btn_auto.clicked.connect(lambda: self._toggle_auto())
        self.btn_analysis.clicked.connect(lambda: self._toggle_analysis())
        self.btn_collapse.clicked.connect(self._toggle_collapse)
        self.btn_help.clicked.connect(self._show_help)
        self.btn_close.clicked.connect(self.close)

        bar = QHBoxLayout()
        bar.setSpacing(4)
        for b in (self.btn_level, self.btn_hand, self.btn_scan, self.btn_auto, self.btn_analysis, self.btn_undo, self.btn_reset):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(self.btn_collapse)
        bar.addWidget(self.btn_help)
        bar.addWidget(self.btn_close)

        # 牌格
        self.grid_box = QWidget()
        grid = QGridLayout(self.grid_box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(3)
        self.cells: dict[str, CardCell] = {}
        for i, rank in enumerate(RANKS):
            cell = CardCell(rank)
            cell.clicked.connect(self._on_cell)
            grid.addWidget(cell, 0, i)
            self.cells[rank] = cell

        # 三家剩余手牌 & 最近一手
        self.player_box = QWidget()
        prow = QHBoxLayout(self.player_box)
        prow.setContentsMargins(0, 0, 0, 0)
        prow.setSpacing(4)
        self.players: dict[str, PlayerBox] = {}
        for p in PLAYERS:
            box = PlayerBox(p)
            box.clicked.connect(self._on_player)
            prow.addWidget(box, 1)
            self.players[p] = box

        self.analysis_label = QLabel()
        self.analysis_label.setObjectName("analysis")
        self.analysis_label.setTextFormat(Qt.RichText)
        self.analysis_label.setWordWrap(True)

        self.status = QLabel()
        self.status.setObjectName("status")

        lay = QVBoxLayout(root)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(5)
        lay.addLayout(bar)
        lay.addWidget(self.grid_box)
        lay.addWidget(self.player_box)
        lay.addWidget(self.analysis_label)
        lay.addWidget(self.status)

        self._restore_settings()
        self.refresh()

    # ---------- 工具 ----------
    def _button(self, text: str, tip: str, checkable: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        return b

    @property
    def hand_mode(self) -> bool:
        return self.btn_hand.isChecked()

    # ---------- 刷新 ----------
    def refresh(self) -> None:
        c = self.counter
        for rank, cell in self.cells.items():
            cell.update_view(c.remaining(rank), rank == c.level, self.picking_level)
        for p, box in self.players.items():
            box.update_view(c.player_left[p], c.last_play[p])
        self.btn_auto.setChecked(self.auto_on)
        self.btn_analysis.setChecked(self.analysis_on)
        self.btn_level.setChecked(self.picking_level)
        self.btn_level.setText(f"级牌:{c.level}" if c.level else "级牌")
        self.btn_undo.setEnabled(c.can_undo())

        if self.picking_level:
            msg = "请点要标为级牌的那一列（2~A），Esc 取消"
        elif self.hand_mode:
            left = HAND_SIZE - c.hand_count
            msg = f"扣手牌中：已扣 {c.hand_count}/{HAND_SIZE}"
            msg += "，扣完了，再点「扣手牌」关掉" if left == 0 else f"，还差 {left} 张"
        else:
            msg = f"剩余 {c.total_remaining()} 张"
            if c.hand_count:
                msg += f"（已扣手牌 {c.hand_count} 张）"
            if not c.level:
                msg += "  · 还没标级牌"
            if self.auto_on:
                msg += "  · 自动记牌中"
            if self._auto_warn:
                msg += f"  · {self._auto_warn}"
        self.status.setText(msg)
        self._update_analysis()

    def _update_analysis(self) -> None:
        show = self.analysis_on and not self.collapsed
        self.analysis_label.setVisible(show)
        if not show:
            return
        from core.analysis import analyze, to_html
        c = self.counter
        rem = {r: c.remaining(r) for r in RANKS}
        res = analyze(rem, c.level, c.my_cards, c.suit_seen)
        self.analysis_label.setText(to_html(res, bool(c.my_cards)))
        self.adjustSize()

    def _toggle_analysis(self, on: bool | None = None) -> None:
        self.analysis_on = (not self.analysis_on) if on is None else on
        self.refresh()
        self.adjustSize()

    def _play_mine(self, rank: str) -> None:
        if self.counter.play_my_card(rank):
            self.refresh()

    # ---------- 三家 ----------
    def _on_player(self, player: str, delta: int) -> None:
        self.counter.adjust_player(player, delta)
        self.refresh()

    # ---------- 自动记牌 ----------
    def _toggle_auto(self, on: bool | None = None) -> None:
        on = (not self.auto_on) if on is None else on
        if not on:
            self.auto_on = False
            self.auto_timer.stop()
            self.refresh()
            return
        missing = [p for p in PLAYERS if p not in self.play_rects]
        if missing:
            self.auto_on = False
            self.refresh()
            self._start_play_snips(missing, then_start=True)
            return
        for t in self.trackers.values():
            t.reset()
        self._auto_warn = ""
        self.auto_on = True
        self.auto_timer.start()
        self.refresh()

    def _start_play_snips(self, players: list[str], then_start: bool = False) -> None:
        """依次框选几家的出牌区。"""
        if getattr(self, "_snip", None) is not None:
            return
        self._snip_queue = list(players)
        self._snip_then_start = then_start
        self._saved_opacity = self.windowOpacity()
        self.setWindowOpacity(0.0)
        QTimer.singleShot(200, self._next_play_snip)

    def _next_play_snip(self) -> None:
        from ui.snip import SnipOverlay
        if not self._snip_queue:
            self._snip = None
            self.setWindowOpacity(self._saved_opacity)
            self._play_scale = None
            if self._snip_then_start:
                self._toggle_auto(True)
            return
        p = self._snip_queue[0]
        self._snip = SnipOverlay(hint=f"框选【{p}】出牌后牌会出现的区域（别框进头像和数字）；Esc / 右键取消")
        self._snip.selected.connect(self._on_play_snipped)
        self._snip.cancelled.connect(self._on_play_snip_cancel)
        self._snip.start()

    def _on_play_snipped(self, _img, rect) -> None:
        p = self._snip_queue.pop(0)
        if isinstance(rect, QRect):
            self.play_rects[p] = rect
            self.settings.setValue(f"play_rect_{PLAYERS.index(p)}", rect)
        self._snip = None
        QTimer.singleShot(150, self._next_play_snip)

    def _on_play_snip_cancel(self) -> None:
        self._snip_queue = []
        self._snip = None
        self.setWindowOpacity(self._saved_opacity)
        self.refresh()

    def _auto_tick(self) -> None:
        from ui.snip import grab_regions
        if getattr(self, "_snip", None) is not None:
            return
        if getattr(self, "_detector", None) is None:
            from vision.detector import TemplateDetector
            self._detector = TemplateDetector()
        imgs = grab_regions([self.play_rects.get(p) for p in PLAYERS])
        changed = False
        for p, img in zip(PLAYERS, imgs):
            if img is None:
                continue
            counts, suits = self._detect_play(img)
            if counts:
                self._last_suits[p] = suits
            delta = self.trackers[p].feed(counts)
            if not delta:
                continue
            applied, dropped = self.counter.apply_play(p, delta, suits=self._last_suits.get(p))
            if applied:
                self.players[p].flash()
                changed = True
            self._auto_warn = (f"{p}的 " + " ".join(f"{k}×{v}" for k, v in dropped.items())
                               + " 超过剩余，没扣（可能认错）") if dropped else ""
            changed = changed or bool(dropped)
        if changed:
            self.refresh()

    def _detect_play(self, img) -> tuple[dict[str, int], list[tuple[str, str]]]:
        """识别一家出牌区的牌。第一次认出牌时确定缩放比例，之后一直用这个比例（快）。"""
        det = self._detector
        if self._play_scale is None:
            s, cards = det.best_scale(img)
            if s is None:
                return {}, []
            self._play_scale = s
        else:
            cards = det.detect_at(img, self._play_scale)
        lvl = self.counter.level
        return det.tally(cards, lvl), [(c.key(lvl), c.suit) for c in cards]

    # ---------- 操作 ----------
    def _on_cell(self, rank: str, delta: int) -> None:
        if self.picking_level:
            if rank in LEVEL_RANKS:
                self.counter.set_level(rank)
                self.picking_level = False
            self.refresh()
            return
        self.counter.change(rank, delta, from_hand=self.hand_mode)
        self.refresh()

    def _toggle_picking(self) -> None:
        self.picking_level = not self.picking_level
        self.refresh()

    def _undo(self) -> None:
        self.counter.undo()
        self.refresh()

    def _reset(self) -> None:
        box = QMessageBox(QMessageBox.Question, "重新开局",
                          "清空所有计数，重新开始？（级牌保留）", parent=self)
        yes = box.addButton("确定", QMessageBox.AcceptRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.counter.reset(keep_level=True)
            for t in self.trackers.values():
                t.reset()
            self._auto_warn = ""
            self.picking_level = False
            self.btn_hand.setChecked(False)
            self.refresh()

    def _show_help(self) -> None:
        box = QMessageBox(QMessageBox.Information, "操作说明", HELP_TEXT, parent=self)
        box.addButton("知道了", QMessageBox.AcceptRole)
        box.exec()

    # ---------- 识别手牌 ----------
    def _info(self, title: str, text: str) -> None:
        box = QMessageBox(QMessageBox.Information, title, text, parent=self)
        box.addButton("知道了", QMessageBox.AcceptRole)
        box.exec()

    def _recognize(self, force_snip: bool = False) -> None:
        """点「识别」：先把自己藏起来；有记住的区域就直接截，否则进入框选。"""
        if getattr(self, "_snip", None) is not None:
            return
        self._saved_opacity = self.windowOpacity()
        self.setWindowOpacity(0.0)
        QTimer.singleShot(200, lambda: self._capture_or_snip(force_snip))

    def _capture_or_snip(self, force_snip: bool) -> None:
        from ui.snip import SnipOverlay, grab_region
        if not force_snip and self.snip_rect is not None:
            img = grab_region(self.snip_rect)
            if img is not None:
                self._on_snipped(img, None)
                return
        self._snip = SnipOverlay()
        self._snip.selected.connect(self._on_snipped)
        self._snip.cancelled.connect(self._on_snip_cancel)
        self._snip.start()

    def _on_snip_cancel(self) -> None:
        self._snip = None
        self.setWindowOpacity(self._saved_opacity)

    def _on_snipped(self, img, rect=None) -> None:
        self._snip = None
        self.setWindowOpacity(self._saved_opacity)
        if isinstance(rect, QRect):
            self.snip_rect = rect
        try:
            from vision.detector import TemplateDetector
            from ui.recognize_dialog import RecognizeDialog, RESNIP
            if getattr(self, "_detector", None) is None:
                self._detector = TemplateDetector()
            cards = self._detector.detect(img)
        except Exception as e:   # 识别模块出问题时不影响手动计数
            self._info("无法识别", f"识别模块出错：{e}")
            return
        dlg = RecognizeDialog(img, cards, self.counter, self)
        result = dlg.exec()
        if result == RESNIP:
            self._recognize(force_snip=True)
            return
        if result == RecognizeDialog.Accepted:
            try:
                self.counter.apply_batch(dlg.counts(), from_hand=True, level=dlg.level(),
                                         cards=dlg.card_list())
            except ValueError as e:
                self._info("扣除失败", str(e))
            self.picking_level = False
            self.btn_hand.setChecked(False)
            self.refresh()

    # ---------- 键盘 ----------
    def keyPressEvent(self, e: QKeyEvent) -> None:
        key, mods = e.key(), e.modifiers()
        if mods & Qt.ControlModifier and key == Qt.Key_Z:
            self._undo()
            return
        if key == Qt.Key_F6:
            self._toggle_analysis()
            return
        if key == Qt.Key_F5:
            self._reset()
            return
        if key == Qt.Key_F4:
            self._toggle_collapse()
            return
        if key == Qt.Key_F3:
            self._toggle_auto()
            return
        if key == Qt.Key_F2:
            self._recognize(force_snip=bool(mods & Qt.ShiftModifier))
            return
        if key == Qt.Key_Escape:
            self.picking_level = False
            self.refresh()
            return
        vk = e.nativeVirtualKey()
        if vk == ord("L") and not self.picking_level:
            self._toggle_picking()
            return
        if vk == ord("H"):
            self.btn_hand.toggle()
            self.refresh()
            return
        rank = _VK_RANK.get(vk)
        if rank:
            self._on_cell(rank, -1 if mods & Qt.ShiftModifier else +1)
            return
        super().keyPressEvent(e)

    # ---------- 拖动 & 右键菜单 ----------
    def _begin_drag(self, gpos: QPoint) -> None:
        self._drag_offset = gpos - self.frameGeometry().topLeft()

    def _move_drag(self, gpos: QPoint) -> None:
        if self._drag_offset is not None:
            self.move(gpos - self._drag_offset)

    def _end_drag(self) -> None:
        self._drag_offset = None

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.LeftButton:
            self._begin_drag(e.globalPosition().toPoint())
        e.accept()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if e.buttons() & Qt.LeftButton:
            self._move_drag(e.globalPosition().toPoint())

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        self._end_drag()

    def contextMenuEvent(self, e) -> None:
        menu = QMenu(self)
        op_menu = menu.addMenu("透明度")
        group = QActionGroup(op_menu)
        for pct in (100, 90, 80, 70, 60, 50):
            act = QAction(f"{pct}%", op_menu, checkable=True)
            act.setChecked(round(self.windowOpacity() * 100) == pct)
            act.triggered.connect(lambda _=False, p=pct: self.setWindowOpacity(p / 100))
            group.addAction(act)
            op_menu.addAction(act)
        top = QAction("窗口置顶", menu, checkable=True)
        top.setChecked(bool(self.windowFlags() & Qt.WindowStaysOnTopHint))
        top.triggered.connect(self._toggle_on_top)
        menu.addAction(top)
        wheel = QAction("允许滚轮加减", menu, checkable=True)
        wheel.setChecked(self.wheel_enabled)
        wheel.triggered.connect(self._toggle_wheel)
        menu.addAction(wheel)
        hk = QAction("全局快捷键 (Alt+键)", menu, checkable=True)
        hk.setChecked(self.hotkeys_enabled)
        hk.triggered.connect(self._toggle_hotkeys)
        menu.addAction(hk)
        menu.addAction("收起 / 展开", self._toggle_collapse)
        menu.addAction("重新框选识别区", lambda: self._recognize(force_snip=True))
        menu.addAction("重新框选三家出牌区", lambda: self._start_play_snips(list(PLAYERS), then_start=self.auto_on))
        menu.addSeparator()
        menu.addAction("操作说明", self._show_help)
        menu.addAction("退出", self.close)
        menu.exec(e.globalPos())

    def _toggle_on_top(self, on: bool) -> None:
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()

    def _toggle_wheel(self, on: bool) -> None:
        self.wheel_enabled = on
        for cell in self.cells.values():
            cell.wheel_enabled = on
            cell._wheel_acc = 0

    def _toggle_collapse(self) -> None:
        self.collapsed = not self.collapsed
        self.grid_box.setVisible(not self.collapsed)
        self.player_box.setVisible(not self.collapsed)
        self.analysis_label.setVisible(not self.collapsed and self.analysis_on)
        self.status.setVisible(not self.collapsed)
        self.btn_collapse.setText("展开" if self.collapsed else "收起")
        self.adjustSize()

    def _toggle_hotkeys(self, on: bool) -> None:
        from ui.hotkeys import MOD_ALT, MOD_SHIFT
        self.hotkeys_enabled = on
        self._hotkeys.clear()
        if not on:
            return
        for vk, rank in _VK_RANK.items():
            self._hotkeys.register(MOD_ALT, vk, lambda r=rank: self._on_cell(r, +1))
            self._hotkeys.register(MOD_ALT | MOD_SHIFT, vk, lambda r=rank: self._on_cell(r, -1))
        self._hotkeys.register(MOD_ALT, ord("Z"), self._undo)
        self._hotkeys.register(MOD_ALT, ord("C"), self._toggle_collapse)
        self._hotkeys.register(MOD_ALT, ord("R"), self._recognize)
        self._hotkeys.register(MOD_ALT, ord("W"), self._toggle_auto)
        self._hotkeys.register(MOD_ALT, ord("G"), self._toggle_analysis)

    # ---------- 设置保存 ----------
    def _restore_settings(self) -> None:
        def _bool(key: str, default: bool) -> bool:
            v = self.settings.value(key, default)
            return v if isinstance(v, bool) else str(v).lower() != "false"

        pos = self.settings.value("pos")
        if isinstance(pos, QPoint):
            rect = QRect(pos, self.sizeHint())
            if any(s.availableGeometry().intersects(rect) for s in QApplication.screens()):
                self.move(pos)
        self.setWindowOpacity(float(self.settings.value("opacity", 0.95)))
        level = self.settings.value("level")
        if level in LEVEL_RANKS:
            self.counter.level = level
        self._toggle_wheel(_bool("wheel_enabled", True))
        self._toggle_hotkeys(_bool("hotkeys_enabled", True))
        self.analysis_on = _bool("analysis_on", True)
        rect = self.settings.value("snip_rect")
        if isinstance(rect, QRect) and rect.width() >= 20 and rect.height() >= 20:
            self.snip_rect = rect
        for i, p in enumerate(PLAYERS):
            r = self.settings.value(f"play_rect_{i}")
            if isinstance(r, QRect) and r.width() >= 10 and r.height() >= 10:
                self.play_rects[p] = r

    def showEvent(self, e) -> None:
        super().showEvent(e)
        # 让自己不出现在截图里（Win10 2004+），这样叠在游戏上也不会挡住识别
        try:
            import ctypes
            ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11)
        except Exception:
            pass

    def closeEvent(self, e) -> None:
        self.auto_timer.stop()
        self._hotkeys.clear()
        self.settings.setValue("pos", self.pos())
        self.settings.setValue("opacity", self.windowOpacity())
        self.settings.setValue("level", self.counter.level or "")
        self.settings.setValue("wheel_enabled", self.wheel_enabled)
        self.settings.setValue("hotkeys_enabled", self.hotkeys_enabled)
        self.settings.setValue("analysis_on", self.analysis_on)
        if self.snip_rect is not None:
            self.settings.setValue("snip_rect", self.snip_rect)
        super().closeEvent(e)
