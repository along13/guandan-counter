import os
import sys


def selftest() -> int:
    """掼蛋记牌器.exe --selftest：检查识别相关模块能不能正常加载，结果写到 exe 旁边的 selftest.txt。"""
    lines = []
    code = 0
    try:
        import ctypes  # noqa: F401
        import numpy  # noqa: F401
        import cv2
        from PySide6.QtWidgets import QApplication
        from core.analysis import analyze, to_html  # noqa: F401
        from vision.detector import TemplateDetector, template_dir
        from vision.play_tracker import RegionTracker  # noqa: F401
        from vision.imgio import imread  # noqa: F401
        from ui.snip import SnipOverlay  # noqa: F401
        from ui.recognize_dialog import RecognizeDialog  # noqa: F401
        det = TemplateDetector()
        lines.append(f"OK cv2={cv2.__version__} 模板={len(det.ranks)}+{len(det.suits)} 目录={template_dir()}")
        sample = os.path.join(os.path.dirname(sys.executable), "samples", "hand2.jpg")
        if os.path.exists(sample):
            cards = det.detect(imread(sample))
            lines.append(f"样例识别 {len(cards)} 张")
        _ = QApplication.instance()
    except Exception as e:  # noqa: BLE001
        import traceback
        lines.append("FAIL " + repr(e))
        lines.append(traceback.format_exc())
        code = 1
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(base, "selftest.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return code


def _icon_path() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", "icon.ico")


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()

    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GuandanCounter.App")

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from ui.overlay import Overlay

    app = QApplication(sys.argv)
    app.setApplicationName("掼蛋记牌器")
    icon = _icon_path()
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    w = Overlay()
    w.show()
    w.activateWindow()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
