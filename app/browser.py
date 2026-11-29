"""应用内网页窗口（QtWebEngine）。

为什么需要它：有些机器上外部浏览器起不来（Edge/Chrome 以管理员运行、进程被限、
默认浏览器关联损坏），点链接就永远「没反应」。应用内窗口不依赖任何外部进程，
把页面直接画在自己的窗口里。

依赖 PySide6-Addons（QtWebEngine）。没装就返回 False，调用方回退到外部浏览器。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView

    WEBENGINE_OK = True
except Exception:  # noqa: BLE001
    QWebEngineView = None  # type: ignore[assignment]
    WEBENGINE_OK = False


class BrowserWindow(QDialog):
    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("LeRobot 工具箱 · 网页")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.resize(1100, 760)
        self.setStyleSheet("QDialog { background: #0B0E14; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btn_back = QPushButton("←")
        self.btn_fwd = QPushButton("→")
        self.btn_reload = QPushButton("刷新")
        for b in (self.btn_back, self.btn_fwd, self.btn_reload):
            b.setFixedHeight(30)
            b.setFixedWidth(46 if b is not self.btn_reload else 60)
            bar.addWidget(b)

        self.address = QLineEdit(url)
        self.address.setReadOnly(True)
        self.address.setFixedHeight(30)
        bar.addWidget(self.address, 1)

        btn_copy = QPushButton("复制链接")
        btn_copy.setFixedHeight(30)
        bar.addWidget(btn_copy)
        btn_close = QPushButton("关闭")
        btn_close.setFixedHeight(30)
        bar.addWidget(btn_close)
        outer.addLayout(bar)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        outer.addWidget(self.progress)

        self.view = QWebEngineView(self)
        outer.addWidget(self.view, 1)

        self.view.load(QUrl(url))
        self.view.loadProgress.connect(self.progress.setValue)
        self.view.loadFinished.connect(lambda ok: self.progress.setVisible(not ok))
        self.view.titleChanged.connect(self._title)
        self.view.urlChanged.connect(lambda u: self.address.setText(u.toString()))

        self.btn_back.clicked.connect(self.view.back)
        self.btn_fwd.clicked.connect(self.view.forward)
        self.btn_reload.clicked.connect(self.view.reload)
        btn_copy.clicked.connect(self._copy)
        btn_close.clicked.connect(self.close)

    def _title(self, title: str):
        if title:
            self.setWindowTitle(f"{title} — LeRobot 工具箱")

    def _copy(self):
        from widgets import copy_to_clipboard

        copy_to_clipboard(self.address.text())


def open_in_app(url: str, parent=None) -> BrowserWindow | None:
    """打开应用内窗口；QtWebEngine 不可用时返回 None。"""
    if not WEBENGINE_OK:
        return None
    win = BrowserWindow(url, parent)
    win.show()
    win.raise_()
    win.activateWindow()
    return win
