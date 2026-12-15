"""图片读写小工具：OpenCV 的 imread/imwrite 不支持中文路径，这里统一用 imdecode/imencode。"""

from __future__ import annotations

import numpy as np
import cv2


def imread(path: str) -> np.ndarray:
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(path)
    return img


def imwrite(path: str, img: np.ndarray) -> None:
    ext = "." + path.rsplit(".", 1)[-1]
    ok, buf = cv2.imencode(ext, img)
    if not ok:
        raise IOError(path)
    buf.tofile(path)


def ink(img_bgr: np.ndarray) -> np.ndarray:
    """取 B/G/R 三个通道里最小的值：红字和黑字都会变暗，白底和米黄底都会变亮。"""
    return img_bgr.min(axis=2)
