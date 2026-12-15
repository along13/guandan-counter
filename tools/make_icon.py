"""生成应用程序图标 assets/icon.ico（多尺寸：16/24/32/48/64/128/256）。"""

from __future__ import annotations

import math
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "icon.ico")


def _star_polygon(cx: float, cy: float, r_outer: float, r_inner: float) -> QPolygonF:
    pts = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        r = r_outer if i % 2 == 0 else r_inner
        pts.append(QPointF(cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return QPolygonF(pts)


def render_icon(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = size / 256.0
    p.scale(s, s)

    # 1. 深色圆角底板 + 金色描边
    bg_grad = QLinearGradient(0, 0, 256, 256)
    bg_grad.setColorAt(0.0, QColor("#2a3245"))
    bg_grad.setColorAt(1.0, QColor("#171c26"))
    p.setBrush(bg_grad)
    p.setPen(QPen(QColor("#e0b03a"), 8))
    p.drawRoundedRect(QRectF(10, 10, 236, 236), 48, 48)

    # 2. 后面那张略微倾斜的牌（金色副牌感）
    p.save()
    p.translate(116, 134)
    p.rotate(-12)
    p.setBrush(QColor("#d9a432"))
    p.setPen(QPen(QColor("#8c6514"), 3))
    p.drawRoundedRect(QRectF(-60, -84, 120, 168), 14, 14)
    p.restore()

    # 3. 前面主牌（白底圆角牌）
    p.save()
    p.translate(136, 128)
    p.rotate(6)
    # 柔和投影
    p.setBrush(QColor(0, 0, 0, 70))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(-56, -80, 124, 174), 14, 14)

    card_grad = QLinearGradient(-62, -88, 62, 88)
    card_grad.setColorAt(0.0, QColor("#ffffff"))
    card_grad.setColorAt(1.0, QColor("#edf0f5"))
    p.setBrush(card_grad)
    p.setPen(QPen(QColor("#cfd6e3"), 3))
    p.drawRoundedRect(QRectF(-62, -88, 124, 176), 14, 14)

    # 4. 牌面中央：掼蛋标志性的红星 ★（逢人配）
    star = _star_polygon(0, 4, 42, 18)
    p.setBrush(QColor("#d93838"))
    p.setPen(QPen(QColor("#a82222"), 2))
    p.drawPolygon(star)

    # 左上角小角标（红点 + 小方块/菱形装饰，保证小尺寸也干净）
    p.setBrush(QColor("#d93838"))
    p.setPen(Qt.NoPen)
    p.drawPolygon(_star_polygon(-38, -60, 13, 5.5))
    p.restore()

    p.end()
    return img


def save_ico(path: str, sizes: tuple[int, ...]) -> None:
    pngs: list[tuple[int, bytes]] = []
    for sz in sizes:
        img = render_icon(sz)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        pngs.append((sz, bytes(buf.data())))

    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries = bytearray()
    payload = bytearray()
    for sz, data in pngs:
        w = 0 if sz >= 256 else sz
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(data), offset)
        payload += data
        offset += len(data)
    with open(path, "wb") as f:
        f.write(header + entries + payload)


def main() -> None:
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    save_ico(OUT, (16, 24, 32, 48, 64, 128, 256))
    render_icon(256).save(os.path.join(ROOT, "assets", "icon_preview.png"))
    print("OK:", OUT)


if __name__ == "__main__":
    main()
