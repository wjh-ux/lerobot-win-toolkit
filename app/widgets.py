"""通用控件：卡片、导航、状态胶囊、动作块、日志面板。

原则：不要一堆 setStyleSheet，样式集中在 theme.py 的 QSS 里，
这里只负责结构和动态 property（class / state）。
"""

from __future__ import annotations

import time

from PySide6.QtCore import (
    QEasingCurve,
    Property,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from theme import css_color, render_icon


def hline(parent=None) -> QFrame:
    line = QFrame(parent)
    line.setProperty("class", "divider")
    line.setFixedHeight(1)
    return line


_NOISE_PIXMAP = None


def _noise_pixmap() -> QPixmap:
    """64×96 的细噪点，平铺在玻璃卡片上做磨砂质感（只生成一次）。"""
    global _NOISE_PIXMAP
    if _NOISE_PIXMAP is None:
        import random

        img = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        rnd = random.Random(11)
        for y in range(96):
            for x in range(96):
                v = rnd.randint(110, 255)
                img.setPixelColor(x, y, QColor(v, v, v, 26))
        _NOISE_PIXMAP = QPixmap.fromImage(img)
    return _NOISE_PIXMAP


def passthrough_mouse(widget: QWidget) -> None:
    """让卡片里的子控件不截获鼠标事件。

    QLabel/QFrame 默认也能接收鼠标事件，点在文字或图标上时父级 QFrame 收不到
    release，clicked 就不触发——表现就是「点了没反应」。子控件统一放行即可。
    """
    for child in widget.findChildren(QWidget):
        child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)


def label(text: str, cls: str = "", parent=None) -> QLabel:
    lb = QLabel(text, parent)
    if cls:
        lb.setProperty("class", cls)
    lb.setWordWrap(True)
    return lb


def icon_label(name: str, color: str, size: int = 18) -> QLabel:
    lb = QLabel()
    lb.setPixmap(render_icon(name, color, size))
    lb.setFixedSize(size, size)
    return lb


class Card(QFrame):
    """基础卡片，带 1px 边框和 14px 圆角。"""

    clicked = Signal()

    def __init__(self, parent=None, clickable: bool = False, padding: int = 18, spacing: int = 10):
        super().__init__(parent)
        self.setProperty("class", "card")
        self.setProperty("clickable", "true" if clickable else "false")
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(spacing)

    def mousePressEvent(self, event):  # noqa: N802
        # 必须接受 press，Qt 才会把同一次点击的 release 继续送给这个控件；
        # 只重写 mouseReleaseEvent 的话，点在卡片上等于点了个寂寞。
        if self.property("clickable") == "true" and event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self.property("clickable") == "true" and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):  # noqa: N802
        # 玻璃主题：在卡片顶部叠一层高光（QSS 的 border-top 只能给一条边）
        super().paintEvent(event)
        tokens = getattr(QApplication.instance(), "_dsh_tokens", None)
        if not tokens or not tokens.get("glass"):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 17, 17)
        painter.setClipPath(path)
        intensity = float(tokens.get("intensity", 1.0))
        grad = QLinearGradient(0, 0, 0, max(24.0, self.height() * 0.55))
        top = css_color(tokens.get("sheen", "rgba(255,255,255,0.16)"))
        top.setAlpha(max(0, min(255, int(top.alpha() * intensity))))
        grad.setColorAt(0.0, top)
        fade = QColor(top)
        fade.setAlpha(0)
        grad.setColorAt(1.0, fade)
        painter.fillRect(self.rect(), grad)

        # 斜向光带：像玻璃反射的一束光
        streak_alpha = int(tokens.get("streak_alpha", 24) * intensity)
        if streak_alpha > 0:
            streak = QLinearGradient(0, 0, self.width() * 0.9, self.height() * 0.8)
            streak.setColorAt(0.0, QColor(255, 255, 255, streak_alpha))
            streak.setColorAt(0.42, QColor(255, 255, 255, streak_alpha // 3))
            streak.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(self.rect(), streak)

        # 细磨砂噪点，避免大片纯色发"塑料"
        noise_alpha = int(tokens.get("noise_alpha", 0) * intensity)
        if noise_alpha > 0:
            painter.setOpacity(min(0.5, noise_alpha / 120.0))
            painter.drawTiledPixmap(self.rect(), _noise_pixmap())
            painter.setOpacity(1.0)

        # 底部内侧压暗，撑出厚度
        bottom = QLinearGradient(0, max(0, self.height() - 16), 0, self.height())
        bottom.setColorAt(0.0, QColor(0, 0, 0, 0))
        bottom.setColorAt(1.0, QColor(0, 0, 0, 22 if tokens.get("light") else 50))
        painter.fillRect(QRectF(0, max(0, self.height() - 16), self.width(), 16), bottom)
        painter.end()

    def add_shadow(self, blur: int = 28, dy: int = 8, alpha: int = 70):
        effect = QGraphicsDropShadowEffect(self)
        effect.setBlurRadius(blur)
        effect.setOffset(0, dy)
        from PySide6.QtGui import QColor

        effect.setColor(QColor(0, 0, 0, alpha))
        self.setGraphicsEffect(effect)


class NavItem(QToolButton):
    def __init__(self, text: str, icon_name: str, parent=None):
        super().__init__(parent)
        self.setText("  " + text)
        self.setObjectName("NavItem")
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(18, 18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(38)
        self._icon_name = icon_name
        self.refresh_icon()

    def refresh_icon(self):
        from PySide6.QtGui import QIcon

        from theme import DARK

        tokens = getattr(self.window(), "tokens", DARK)
        color = tokens["accent"] if self.isChecked() else tokens["muted"]
        self.setIcon(QIcon(render_icon(self._icon_name, color, 18)))


class BrandMark(QLabel):
    """侧栏顶部的渐变方块 logo。"""

    def __init__(self, size: int = 36, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #5B8CFF, stop:1 #9B7CFF);"
            "border-radius: 11px; color: white; font-size: 17px; font-weight: 700;"
        )
        self.setText("L")


class StatusChip(QLabel):
    STATES = {
        "pass": ("#2BD48A", "rgba(43,212,138,0.12)"),
        "warn": ("#F5B424", "rgba(245,180,36,0.12)"),
        "fail": ("#FF6B6B", "rgba(255,107,107,0.12)"),
        "info": ("#5B8CFF", "rgba(91,140,255,0.12)"),
        "muted": ("#8A96AC", "rgba(138,150,172,0.10)"),
    }

    def __init__(self, text: str = "", state: str = "muted", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_state(state, text)

    def set_state(self, state: str, text: str | None = None):
        if text is not None:
            self.setText(text)
        fg, bg = self.STATES.get(state, self.STATES["muted"])
        self.setStyleSheet(
            f"color: {fg}; background: {bg}; border-radius: 10px;"
            f"padding: 3px 10px; font-size: 11px; font-weight: 600;"
        )


class StatTile(Card):
    def __init__(self, icon_name: str, title: str, value: str = "—", sub: str = "", parent=None):
        super().__init__(parent, padding=16, spacing=6)
        self.tokens = None
        self._icon_name = icon_name
        self._title = title

        head = QHBoxLayout()
        head.setSpacing(10)
        self.icon_box = QLabel()
        self.icon_box.setFixedSize(34, 34)
        self.icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_box.setStyleSheet(
            "background: rgba(91,140,255,0.12); border-radius: 10px;"
        )
        self.icon_box.setPixmap(render_icon(icon_name, "#7EA5FF", 18))
        head.addWidget(self.icon_box)

        text_box = QVBoxLayout()
        text_box.setSpacing(0)
        self.title_lb = label(title, "muted")
        self.title_lb.setStyleSheet("font-size: 11px;")
        text_box.addWidget(self.title_lb)
        head.addLayout(text_box, 1)
        self.body.addLayout(head)

        self.value_lb = QLabel(value)
        self.value_lb.setStyleSheet("font-size: 19px; font-weight: 600;")
        self.body.addWidget(self.value_lb)

        self.sub_lb = label(sub, "muted")
        self.sub_lb.setStyleSheet("font-size: 11px;")
        self.body.addWidget(self.sub_lb)

    def set_value(self, value: str, sub: str | None = None):
        self.value_lb.setText(value)
        if sub is not None:
            self.sub_lb.setText(sub)


class LinkRow(QFrame):
    """一行可点击的外链：图标 + 标题 + 副标题 + 箭头。"""

    clicked = Signal()

    def __init__(self, icon_name: str, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.setProperty("class", "card")
        self.setProperty("clickable", "true")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)

        icon_box = QLabel()
        icon_box.setFixedSize(30, 30)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_box.setStyleSheet("background: rgba(91,140,255,0.10); border-radius: 9px;")
        icon_box.setPixmap(render_icon(icon_name, "#7EA5FF", 16))
        lay.addWidget(icon_box)

        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel(title)
        t.setStyleSheet("font-size: 13px; font-weight: 600;")
        col.addWidget(t)
        s = QLabel(subtitle)
        s.setProperty("class", "muted")
        s.setStyleSheet("font-size: 11px;")
        col.addWidget(s)
        lay.addLayout(col, 1)

        chevron = QLabel()
        chevron.setFixedSize(16, 16)
        chevron.setPixmap(render_icon("chevron", "#7F8BA3", 16))
        lay.addWidget(chevron)
        passthrough_mouse(self)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class ActionTile(Card):
    """可点击的大动作块：图标 + 标题 + 描述 + 右箭头。"""

    def __init__(self, icon_name: str, title: str, desc: str, accent: str = "#5B8CFF", parent=None):
        super().__init__(parent, clickable=True, padding=16, spacing=8)
        self.setMinimumHeight(104)

        row = QHBoxLayout()
        row.setSpacing(12)

        self.icon_box = QLabel()
        self.icon_box.setFixedSize(42, 42)
        self.icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_box.setStyleSheet(
            f"background: {accent}22; border: 1px solid {accent}44; border-radius: 12px;"
        )
        self.icon_box.setPixmap(render_icon(icon_name, accent, 20))
        row.addWidget(self.icon_box, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        self.title_lb = QLabel(title)
        self.title_lb.setStyleSheet("font-size: 14px; font-weight: 600;")
        text_col.addWidget(self.title_lb)
        self.desc_lb = label(desc, "muted")
        self.desc_lb.setStyleSheet("font-size: 12px;")
        text_col.addWidget(self.desc_lb)
        row.addLayout(text_col, 1)

        chevron = QLabel()
        chevron.setPixmap(render_icon("chevron", "#7F8BA3", 16))
        chevron.setFixedSize(16, 16)
        row.addWidget(chevron, 0, Qt.AlignmentFlag.AlignVCenter)

        self.body.addLayout(row)
        passthrough_mouse(self)


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.title_lb = QLabel(title)
        self.title_lb.setObjectName("PageTitle")
        col.addWidget(self.title_lb)
        if subtitle:
            self.sub_lb = QLabel(subtitle)
            self.sub_lb.setObjectName("PageSub")
            self.sub_lb.setWordWrap(True)
            col.addWidget(self.sub_lb)
        row.addLayout(col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        row.addLayout(self.actions, 0)
        outer.addLayout(row)

    def add_action(self, widget: QWidget):
        self.actions.addWidget(widget)


class ScrollPage(QScrollArea):
    """统一的页面容器：白底透明、可滚动、内容上下留白。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        self.col = QVBoxLayout(inner)
        self.col.setContentsMargins(28, 24, 28, 24)
        self.col.setSpacing(18)
        self.setWidget(inner)

    def add(self, widget: QWidget):
        self.col.addWidget(widget)

    def add_layout(self, layout):
        self.col.addLayout(layout)


class LogPanel(QFrame):
    """底部命令日志：实时输出、进度、可交互输入、停止/清空/复制。"""

    def __init__(self, tokens: dict, parent=None):
        super().__init__(parent)
        self.tokens = tokens
        self.setProperty("class", "card")
        self.setObjectName("LogPanel")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- 标题栏
        head = QWidget()
        head_lay = QHBoxLayout(head)
        head_lay.setContentsMargins(16, 10, 12, 10)
        head_lay.setSpacing(10)
        self.dot = QLabel("●")
        self.dot.setStyleSheet("color: #6B7A93; font-size: 10px;")
        head_lay.addWidget(self.dot)
        self.title = QLabel("命令输出")
        self.title.setStyleSheet("font-weight: 600; font-size: 12px;")
        head_lay.addWidget(self.title)
        self.cmd_lb = QLabel("")
        self.cmd_lb.setProperty("class", "muted")
        self.cmd_lb.setStyleSheet("font-size: 11px;")
        self.cmd_lb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        head_lay.addWidget(self.cmd_lb, 1)

        self.btn_stop = QPushButton("停止")
        self.btn_stop.setProperty("class", "danger")
        self.btn_stop.setFixedHeight(26)
        self.btn_stop.setEnabled(False)
        head_lay.addWidget(self.btn_stop)

        self.btn_clear = QPushButton("清空")
        self.btn_clear.setProperty("class", "ghost")
        self.btn_clear.setFixedHeight(26)
        head_lay.addWidget(self.btn_clear)

        self.btn_copy = QPushButton("复制")
        self.btn_copy.setProperty("class", "ghost")
        self.btn_copy.setFixedHeight(26)
        head_lay.addWidget(self.btn_copy)

        self.btn_toggle = QPushButton("收起")
        self.btn_toggle.setProperty("class", "ghost")
        self.btn_toggle.setFixedHeight(26)
        head_lay.addWidget(self.btn_toggle)
        outer.addWidget(head)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(5)
        self.progress.hide()
        outer.addWidget(self.progress)

        # ---- 日志正文
        self.view = QPlainTextEdit()
        self.view.setObjectName("Log")
        self.view.setReadOnly(True)
        self.view.setPlaceholderText("这里会显示安装 / 自检 / 命令的实时输出…")
        self.view.setMinimumHeight(120)
        outer.addWidget(self.view, 1)

        # ---- 交互输入（跑 lerobot-find-port 这类需要回车的命令时用）
        self.input_row = QWidget()
        self.input_lay = QHBoxLayout(self.input_row)
        self.input_lay.setContentsMargins(12, 8, 12, 10)
        self.input_lay.setSpacing(8)
        self.input_lb = QLabel("输入")
        self.input_lb.setProperty("class", "muted")
        self.input_lb.setStyleSheet("font-size: 11px;")
        self.input_lay.addWidget(self.input_lb)
        self.input = QLineEdit()
        self.input.setObjectName("LogInput")
        self.input.setPlaceholderText("命令需要你输入时，在这里打字，回车发送（例如直接回车确认）")
        self.input_lay.addWidget(self.input, 1)
        self.btn_send = QPushButton("发送")
        self.btn_send.setProperty("class", "secondary")
        self.btn_send.setFixedHeight(28)
        self.input_lay.addWidget(self.btn_send)
        self.input_row.hide()
        outer.addWidget(self.input_row)

    # ---- 行为
    def append(self, text: str, kind: str = "normal"):
        colors = {
            "normal": self.tokens["log_text"],
            "dim": "#6E7C93",
            "ok": "#3DDC97",
            "warn": "#F5B424",
            "err": "#FF6B6B",
            "cmd": "#7EA5FF",
        }
        color = colors.get(kind, colors["normal"])
        safe = (
            text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace(" ", "&nbsp;")
        )
        self.view.appendHtml(
            f'<span style="color:{color}; white-space:pre;">{safe}</span>'
        )
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def append_plain_block(self, lines: list[str]):
        for line in lines:
            self.append(line, self._kind_for(line))

    @staticmethod
    def _kind_for(line: str) -> str:
        low = line.lower()
        if "[fail]" in low or "错误" in line or "error" in low or "失败" in line:
            return "err"
        if "[warn]" in low or "警告" in line:
            return "warn"
        if "[ ok ]" in low or "[pass]" in low or "完成" in line:
            return "ok"
        if line.strip().startswith(">") or line.strip().startswith("$"):
            return "cmd"
        return "normal"

    def clear(self):
        self.view.clear()

    def text(self) -> str:
        return self.view.toPlainText()

    def set_running(self, running: bool, command: str = ""):
        self.btn_stop.setEnabled(running)
        self.cmd_lb.setText(command)
        self.dot.setStyleSheet(
            "color: #3DDC97; font-size: 10px;" if running else "color: #6B7A93; font-size: 10px;"
        )
        if not running:
            self.progress.hide()

    def set_progress(self, pct: int | None, text: str = ""):
        if pct is None:
            self.progress.hide()
            return
        self.progress.show()
        self.progress.setValue(max(0, min(100, pct)))
        if text:
            self.title.setText(text)

    def set_interactive(self, on: bool):
        self.input_row.setVisible(on)
        if on:
            self.input.setFocus()

    def toggle(self):
        collapsed = self.view.isVisible()
        self.view.setVisible(not collapsed)
        self.input_row.setVisible(False if collapsed else self.input_row.isVisible())
        self.btn_toggle.setText("展开" if collapsed else "收起")
        self.setMaximumHeight(58 if collapsed else 16777215)
        if collapsed:
            self.setMinimumHeight(58)
        else:
            self.setMinimumHeight(180)


class Toast(QLabel):
    """轻量提示，浮在父窗口底部中间，2 秒后淡出。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background: rgba(20,26,38,0.96); color: #E8EDF7; border: 1px solid #2A3448;"
            "border-radius: 9px; padding: 9px 16px; font-size: 12px;"
        )
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, ms: int = 3500):
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent:
            x = (parent.width() - self.width()) // 2
            y = parent.height() - self.height() - 28
            self.move(max(12, x), max(12, y))
        self.raise_()
        self.show()
        self._timer.start(ms)


class StepBadge(QLabel):
    def __init__(self, number: int, parent=None):
        super().__init__(str(number), parent)
        self.setFixedSize(26, 26)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background: rgba(91,140,255,0.14); color: #7EA5FF; border-radius: 13px;"
            "font-weight: 700; font-size: 12px;"
        )


class KeyValueRow(QWidget):
    """设置页的一行：左侧固定宽度的标题+说明，右侧控件左对齐。"""

    def __init__(self, title: str, desc: str, control: QWidget, parent=None, control_width: int | None = None):
        super().__init__(parent)
        if control_width:
            control.setFixedWidth(control_width)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(18)

        head = QWidget()
        head.setFixedWidth(280)
        col = QVBoxLayout(head)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        t = QLabel(title)
        t.setStyleSheet("font-size: 13px; font-weight: 600;")
        col.addWidget(t)
        d = QLabel(desc)
        d.setProperty("class", "muted")
        d.setStyleSheet("font-size: 11px;")
        d.setWordWrap(True)
        col.addWidget(d)
        lay.addWidget(head, 0)
        lay.addWidget(control, 1, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)


class BouncyButton(QPushButton):
    """按下轻微缩小、松手回弹（OutBack），玻璃主题下再叠一层内阴影。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._press_rect = None
        self._anim = QPropertyAnimation(self, b"geometry", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _scaled_rect(self, factor: float) -> QRect:
        g = self.geometry()
        center = g.center()
        w = max(20, int(g.width() * factor))
        h = max(16, int(g.height() * factor))
        rect = QRect(0, 0, w, h)
        rect.moveCenter(center)
        return rect

    def _run(self, target: QRect, duration: int, easing):
        self._anim.stop()
        self._anim.setDuration(duration)
        self._anim.setEasingCurve(easing)
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(target)
        self._anim.start()

    def _animated(self) -> bool:
        return bool(getattr(QApplication.instance(), "_dsh_animated", True))

    def mousePressEvent(self, event):  # noqa: N802
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.isEnabled()
            and self._animated()
        ):
            self._press_rect = QRect(self.geometry())
            self._run(self._scaled_rect(0.96), 90, QEasingCurve.Type.OutCubic)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        base = self._press_rect
        self._press_rect = None
        if base is not None:
            if self._animated():
                self._run(base, 240, QEasingCurve.Type.OutBack)
            else:
                self.setGeometry(base)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        tokens = getattr(QApplication.instance(), "_dsh_tokens", None)
        if not tokens or not tokens.get("glass"):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 10, 10)
        painter.setClipPath(path)
        shadow = QLinearGradient(0, 0, 0, max(8.0, self.height() * 0.5))
        dark = QColor(0, 0, 0, 30 if tokens.get("light") else 55)
        shadow.setColorAt(0.0, dark)
        clear = QColor(dark)
        clear.setAlpha(0)
        shadow.setColorAt(1.0, clear)
        painter.fillRect(self.rect(), shadow)
        painter.end()


class InnerShadowFrame(QFrame):
    """玻璃胶囊：内侧顶部阴影 + 底部高光，让边缘看起来有厚度。"""

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        tokens = getattr(QApplication.instance(), "_dsh_tokens", None)
        if not tokens or not tokens.get("glass"):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 13, 13)
        painter.setClipPath(path)
        top = QLinearGradient(0, 0, 0, 12)
        dark = QColor(0, 0, 0, 34 if tokens.get("light") else 60)
        top.setColorAt(0.0, dark)
        clear = QColor(dark)
        clear.setAlpha(0)
        top.setColorAt(1.0, clear)
        painter.fillRect(QRectF(0, 0, self.width(), 12), top)
        bottom = QLinearGradient(0, self.height() - 7, 0, self.height())
        light = QColor(255, 255, 255, 60)
        light_clear = QColor(light)
        light_clear.setAlpha(0)
        bottom.setColorAt(0.0, light_clear)
        bottom.setColorAt(1.0, light)
        painter.fillRect(QRectF(0, self.height() - 7, self.width(), 7), bottom)
        painter.end()


class _SegThumb(QWidget):
    """分段选择器后面那块会滑动的玻璃。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        effect = QGraphicsDropShadowEffect(self)
        effect.setBlurRadius(18)
        effect.setOffset(0, 4)
        effect.setColor(QColor(0, 0, 0, 70))
        self.setGraphicsEffect(effect)

    def paintEvent(self, event):  # noqa: N802
        tokens = getattr(QApplication.instance(), "_dsh_tokens", None) or {}
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = 12 if tokens.get("glass") else 7
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.setClipPath(path)

        grad = QLinearGradient(0, 0, 0, self.height())
        if tokens.get("glass"):
            grad.setColorAt(0.0, QColor(tokens.get("thumb_top", "#5B92FF")))
            grad.setColorAt(1.0, QColor(tokens.get("thumb_bottom", "#2F6BFF")))
        else:
            base = QColor(tokens.get("accent", "#5B8CFF"))
            grad.setColorAt(0.0, base.lighter(112))
            grad.setColorAt(1.0, base)
        painter.fillRect(self.rect(), grad)

        # 内侧顶部阴影
        inner = QLinearGradient(0, 0, 0, max(8, self.height() // 2))
        dark = QColor(0, 0, 0, 40 if tokens.get("light") else 70)
        inner.setColorAt(0.0, dark)
        clear = QColor(dark)
        clear.setAlpha(0)
        inner.setColorAt(1.0, clear)
        painter.fillRect(self.rect(), inner)

        # 顶部高光
        top = QLinearGradient(0, 0, 0, 9)
        top.setColorAt(0.0, QColor(255, 255, 255, 95))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(QRectF(0, 0, self.width(), 9), top)
        painter.end()


class SegmentedControl(InnerShadowFrame):
    """iOS 风分段选择器：选中的玻璃块滑过去，而不是瞬间变色。

    滑块不用子控件，而是在 paintEvent 里按 `_thumb_rect` 自绘——子控件移动
    在带透明背景的玻璃容器里会留下残影，自绘没有这个问题。
    """

    def _get_thumb(self) -> QRect:
        return self._thumb_rect

    def _set_thumb(self, rect: QRect):
        self._thumb_rect = QRect(rect)
        self.update()

    thumbRect = Property(QRect, _get_thumb, _set_thumb)

    def __init__(self, labels, checked: int = 0, app=None, parent=None):
        super().__init__(parent)
        self.setProperty("class", "soft")
        self.app = app
        self.buttons: list[QPushButton] = []
        self._thumb_rect = QRect(0, 0, 0, 0)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(0)
        for i, text in enumerate(labels):
            btn = QPushButton(text, self)
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(30)
            btn.toggled.connect(lambda on, idx=i: self._on_toggle(idx, on))
            lay.addWidget(btn, 1)
            self.buttons.append(btn)

        self._anim = QPropertyAnimation(self, b"thumbRect", self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._current = max(0, min(checked, len(self.buttons) - 1))
        if self.buttons:
            self.buttons[self._current].setChecked(True)
        QTimer.singleShot(0, self.sync)

    def _on_toggle(self, index: int, on: bool):
        if on:
            self._current = index
            self._slide(True)
            self._paint()

    def _target(self) -> QRect:
        btn = self.buttons[self._current]
        return btn.geometry().adjusted(1, 1, -1, -1)

    def _slide(self, animate: bool):
        if not self.buttons:
            return
        target = self._target()
        animated = bool(getattr(QApplication.instance(), "_dsh_animated", True))
        if animate and animated and self._thumb_rect.width() > 0:
            self._anim.stop()
            self._anim.setStartValue(self._thumb_rect)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._thumb_rect = QRect(target)
            self.update()

    def _paint(self):
        tokens = getattr(self.app, "tokens", {}) or {}
        muted = tokens.get("muted", "#8B96AA")
        for btn in self.buttons:
            color = "#FFFFFF" if btn.isChecked() else muted
            weight = "600" if btn.isChecked() else "400"
            btn.setStyleSheet(
                "QPushButton{background: transparent; border: none; padding: 0 16px;"
                f"font-size: 12px; font-weight: {weight}; color: {color};}}"
            )
        self.update()

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        rect = QRectF(self._thumb_rect)
        if rect.width() <= 0:
            return
        tokens = getattr(QApplication.instance(), "_dsh_tokens", None) or {}
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = 12 if tokens.get("glass") else 7
        r = rect.adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        painter.setClipPath(path)

        grad = QLinearGradient(0, r.top(), 0, r.bottom())
        if tokens.get("glass"):
            grad.setColorAt(0.0, QColor(tokens.get("thumb_top", "#5B92FF")))
            grad.setColorAt(1.0, QColor(tokens.get("thumb_bottom", "#2F6BFF")))
        else:
            base = QColor(tokens.get("accent", "#5B8CFF"))
            grad.setColorAt(0.0, base.lighter(112))
            grad.setColorAt(1.0, base)
        painter.fillRect(r, grad)

        inner = QLinearGradient(0, r.top(), 0, r.top() + max(8, r.height() // 2))
        dark = QColor(0, 0, 0, 40 if tokens.get("light") else 70)
        inner.setColorAt(0.0, dark)
        clear = QColor(dark)
        clear.setAlpha(0)
        inner.setColorAt(1.0, clear)
        painter.fillRect(r, inner)

        top = QLinearGradient(0, r.top(), 0, r.top() + 9)
        top.setColorAt(0.0, QColor(255, 255, 255, 95))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(QRectF(r.left(), r.top(), r.width(), 9), top)
        painter.end()

    def sync(self):
        """主题切换/布局变化时调用：立刻归位，不做动画。"""
        self._slide(False)
        self._paint()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._slide(False)
        QTimer.singleShot(0, self._slide_safe)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self.sync)

    def _slide_safe(self):
        # 布局刚激活时按钮 geometry 可能还是 0，等一拍再定位
        self._slide(False)


def make_button(text: str, cls: str = "secondary", height: int = 36, icon_name: str | None = None):
    btn = BouncyButton(text)
    btn.setProperty("class", cls)
    btn.setFixedHeight(height)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if cls == "primary":
        # 主按钮用内联样式：QSS 的 [class="primary"] 在切换主题后偶尔丢背景，
        # 内联一份最稳；玻璃主题下用玻璃渐变 + 顶部高光。
        tokens = getattr(QApplication.instance(), "_dsh_tokens", {}) or {}
        if tokens.get("glass"):
            bg = tokens.get("primary_bg", tokens.get("accent"))
            border = tokens.get("btn_border", tokens.get("border"))
            top = tokens.get("btn_top", border)
            hover = tokens.get("accent_hover", bg)
            btn.setStyleSheet(
                f"QPushButton{{background:{bg};border:1px solid {border};"
                f"border-top:1px solid {top};color:#FFFFFF;border-radius:10px;"
                f"font-weight:600;padding:0 16px;}}"
                f"QPushButton:hover{{background:{hover};border-color:{hover};color:#FFFFFF;}}"
                f"QPushButton:pressed{{background:{bg};}}"
                f"QPushButton:disabled{{background:{tokens.get('surface_2')};"
                f"color:{tokens.get('muted')};border-color:{border};}}"
            )
        else:
            accent, hover = "#4C7DFF", "#6B94FF"
            btn.setStyleSheet(
                f"QPushButton{{background:{accent};border:1px solid {accent};color:#FFFFFF;"
                f"border-radius:9px;font-weight:600;padding:0 16px;}}"
                f"QPushButton:hover{{background:{hover};border-color:{hover};}}"
                f"QPushButton:pressed{{background:{accent};}}"
                f"QPushButton:disabled{{background:#2A3242;color:#8B96AA;border-color:#2A3242;}}"
            )
    if icon_name:
        from theme import css_color, render_icon

        btn.setIcon(render_icon(icon_name, "#FFFFFF" if cls == "primary" else "#8FA3C8", 16))
        btn.setIconSize(QSize(16, 16))
    return btn


def copy_to_clipboard(text: str):
    QGuiApplication.clipboard().setText(text)


def now_hm() -> str:
    return time.strftime("%H:%M:%S")
