"""截图选区：像微信截图一样，拖一个框选中手牌区域。"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget


def qimage_to_bgr(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format_RGB888)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    arr = np.frombuffer(img.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)
    return np.ascontiguousarray(arr[:, :w * 3].reshape(h, w, 3)[:, :, ::-1])


class SnipOverlay(QWidget):
    """先把鼠标所在屏幕整个截下来铺满全屏，再在上面拖框。
    selected(np.ndarray) 发出选中区域（BGR，物理像素）；Esc 或右键取消时发 cancelled。"""

    selected = Signal(object, object)   # (img_bgr, global_rect)
    cancelled = Signal()

    def __init__(self, hint: str = "拖动鼠标框选自己的手牌区域（框大一点没关系），松开即识别；Esc / 右键取消") -> None:
        super().__init__(None)
        self.hint = hint
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.shot: QPixmap = screen.grabWindow(0)          # 物理像素，带 devicePixelRatio
        self.dpr = self.shot.devicePixelRatio() or 1.0
        self.origin: QPoint | None = None
        self.rect_sel = QRect()

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setCursor(Qt.CrossCursor)
        self.setGeometry(screen.geometry())

    def start(self) -> None:
        self.showFullScreen()
        self.activateWindow()
        self.raise_()

    # ---------- 绘制 ----------
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))
        if not self.rect_sel.isNull():
            r = self.rect_sel.normalized()
            src = QRect(int(r.x() * self.dpr), int(r.y() * self.dpr),
                        int(r.width() * self.dpr), int(r.height() * self.dpr))
            p.drawPixmap(r, self.shot, src)
            p.setPen(QPen(QColor(240, 192, 64), 2))
            p.drawRect(r)
            p.setPen(Qt.white)
            p.drawText(r.x() + 4, max(r.y() - 6, 14), f"{src.width()} × {src.height()}")
        p.setPen(Qt.white)
        f = p.font()
        f.setPointSize(13)
        f.setBold(True)
        p.setFont(f)
        p.drawText(20, 34, self.hint)

    # ---------- 鼠标 ----------
    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.RightButton:
            self._cancel()
            return
        if e.button() == Qt.LeftButton:
            self.origin = e.position().toPoint()
            self.rect_sel = QRect(self.origin, self.origin)
            self.update()

    def mouseMoveEvent(self, e) -> None:
        if self.origin is not None:
            self.rect_sel = QRect(self.origin, e.position().toPoint())
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.LeftButton or self.origin is None:
            return
        r = self.rect_sel.normalized()
        self.origin = None
        if r.width() < 20 or r.height() < 20:     # 太小当作误点，重新框
            self.rect_sel = QRect()
            self.update()
            return
        src = QRect(int(r.x() * self.dpr), int(r.y() * self.dpr),
                    int(r.width() * self.dpr), int(r.height() * self.dpr))
        img = qimage_to_bgr(self.shot.copy(src).toImage())
        global_rect = QRect(self.geometry().x() + r.x(), self.geometry().y() + r.y(),
                            r.width(), r.height())
        self.close()
        self.selected.emit(img, global_rect)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key_Escape:
            self._cancel()

    def _cancel(self) -> None:
        self.close()
        self.cancelled.emit()


def grab_regions(rects: list[QRect]) -> list[np.ndarray | None]:
    """一次截多个区域：同一块屏幕只截一次整屏，再分别裁剪。"""
    shots: dict[int, tuple] = {}
    out: list[np.ndarray | None] = []
    for rect in rects:
        if not isinstance(rect, QRect) or rect.width() < 10 or rect.height() < 10:
            out.append(None)
            continue
        screen = QGuiApplication.screenAt(rect.center())
        if screen is None:
            out.append(None)
            continue
        key = id(screen)
        if key not in shots:
            shot = screen.grabWindow(0)
            shots[key] = (shot, shot.devicePixelRatio() or 1.0, screen.geometry())
        shot, dpr, sg = shots[key]
        local = rect.translated(-sg.x(), -sg.y()).intersected(QRect(0, 0, sg.width(), sg.height()))
        if local.width() < 10 or local.height() < 10:
            out.append(None)
            continue
        src = QRect(int(local.x() * dpr), int(local.y() * dpr),
                    int(local.width() * dpr), int(local.height() * dpr))
        out.append(qimage_to_bgr(shot.copy(src).toImage()))
    return out


def grab_region(global_rect: QRect) -> np.ndarray | None:
    """按上次记住的屏幕区域直接截屏；区域无效或不在任何屏幕上时返回 None。"""
    if not isinstance(global_rect, QRect) or global_rect.width() < 20 or global_rect.height() < 20:
        return None
    screen = QGuiApplication.screenAt(global_rect.center())
    if screen is None:
        return None
    sg = screen.geometry()
    local = global_rect.translated(-sg.x(), -sg.y()).intersected(QRect(0, 0, sg.width(), sg.height()))
    if local.width() < 20 or local.height() < 20:
        return None
    shot = screen.grabWindow(0)
    dpr = shot.devicePixelRatio() or 1.0
    src = QRect(int(local.x() * dpr), int(local.y() * dpr),
                int(local.width() * dpr), int(local.height() * dpr))
    return qimage_to_bgr(shot.copy(src).toImage())
