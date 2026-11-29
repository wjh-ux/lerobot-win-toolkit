"""内嵌终端：ConPTY（pywinpty）+ pyte 解析 + 自绘。

不是「输入框 + 日志」，而是真正的伪终端：PowerShell 的提示符、颜色、进度条、
需要回车的交互命令（lerobot-find-port 之类）都能用。

依赖：pywinpty（Windows 专用）、pyte、wcwidth。没装时页面会提示安装命令。
"""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

try:
    import pyte
    from winpty import PtyProcess

    PTY_OK = True
except Exception:  # noqa: BLE001
    PTY_OK = False
    pyte = None  # type: ignore[assignment]
    PtyProcess = None  # type: ignore[assignment]


# pyte 的颜色名 -> 16 色
PALETTE = {
    "default": "#C9D3E3",
    "black": "#1B2333",
    "red": "#FF6B6B",
    "green": "#3DDC97",
    "brown": "#F5B424",
    "blue": "#5B8CFF",
    "magenta": "#C792EA",
    "cyan": "#4FD1C5",
    "white": "#E8EDF7",
}
BG_PALETTE = {
    "default": "#0B0F16",
    "black": "#000000",
    "red": "#5A1E1E",
    "green": "#14523B",
    "brown": "#5A4210",
    "blue": "#1B2A5A",
    "magenta": "#3E2450",
    "cyan": "#123F3C",
    "white": "#3A4356",
}


def fg_color(name: str, bold: bool = False) -> QColor:
    base = PALETTE.get(name.replace("bright", ""), PALETTE["default"])
    c = QColor(base)
    if bold:
        c = c.lighter(118)
    if name.startswith("bright"):
        c = c.lighter(135)
    return c


def bg_color(name: str) -> QColor:
    if name == "default":
        return QColor(BG_PALETTE["default"])
    return QColor(BG_PALETTE.get(name.replace("bright", ""), BG_PALETTE["default"]))


class PtySession(QObject):
    updated = Signal()
    exited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc = None
        self.screen = None
        self.stream = None
        self._alive = False

    def start(self, rows: int, cols: int, cwd: str, env: dict):
        self.stop()
        self.screen = pyte.Screen(cols, rows)
        self.screen.set_mode(pyte.modes.LNM)
        self.stream = pyte.Stream(self.screen)
        cmd = "powershell.exe -NoLogo -NoProfile"
        self.proc = PtyProcess.spawn(cmd, cwd=cwd, env=env, dimensions=(rows, cols))
        self._alive = True
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while self._alive and self.proc is not None:
            try:
                data = self.proc.read(4096)
            except EOFError:
                break
            except Exception:
                break
            if not data:
                break
            try:
                self.stream.feed(data)
            except Exception:
                pass
            self.updated.emit()
        self._alive = False
        self.exited.emit()

    def write(self, text: str):
        if self._alive and self.proc is not None:
            try:
                self.proc.write(text)
            except Exception:
                pass

    def resize(self, rows: int, cols: int):
        if self.screen is not None:
            try:
                self.screen.resize(rows, cols)
            except Exception:
                pass
        if self.proc is not None:
            try:
                self.proc.setwinsize(rows, cols)
            except Exception:
                pass

    def stop(self):
        self._alive = False
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass
            self.proc = None


class TerminalView(QWidget):
    """把 pyte 的屏幕缓冲画出来，并把键盘输入写进 pty。"""

    def __init__(self, session: PtySession, parent=None):
        super().__init__(parent)
        self.session = session
        self.font = QFont("Cascadia Mono")
        if not self.font.exactMatch():
            self.font = QFont("Consolas")
        self.font.setPointSize(11)
        self.fm = QFontMetrics(self.font)
        self.cw = max(6, self.fm.horizontalAdvance("M"))
        self.ch = max(10, self.fm.height())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self.update)
        # 文本选择
        self.sel_start: tuple[int, int] | None = None
        self.sel_end: tuple[int, int] | None = None
        self.selecting = False

    def apply_font_size(self, size: int):
        self.font.setPointSize(max(9, min(16, int(size))))
        self.fm = QFontMetrics(self.font)
        self.cw = max(6, self.fm.horizontalAdvance("M"))
        self.ch = max(10, self.fm.height())
        rows, cols = self._size_chars()
        self.session.resize(rows, cols)
        self.update()

    def attach(self):
        self.session.updated.connect(self._on_update)

    def _on_update(self):
        if not self._timer.isActive():
            self._timer.start()

    def _size_chars(self) -> tuple[int, int]:
        cols = max(20, self.width() // self.cw)
        rows = max(5, self.height() // self.ch)
        return rows, cols

    def resizeEvent(self, event):  # noqa: N802
        rows, cols = self._size_chars()
        self.session.resize(rows, cols)
        super().resizeEvent(event)

    def paintEvent(self, event):  # noqa: N802
        from PySide6.QtGui import QPainter

        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0B0F16"))
        screen = self.session.screen
        if screen is None:
            painter.setPen(QColor("#7F8BA3"))
            painter.setFont(self.font)
            painter.drawText(12, 24, "终端还没启动")
            return
        painter.setFont(self.font)
        ascent = self.fm.ascent()
        # 选区高亮（画在文字下面）
        if self.sel_start and self.sel_end:
            (sr, sc), (er, ec) = self._selection()
            if (sr, sc) != (er, ec):
                hl = QColor(91, 140, 255, 110)
                for r in range(sr, er + 1):
                    c0 = sc if r == sr else 0
                    c1 = ec if r == er else screen.columns - 1
                    if c1 >= c0:
                        painter.fillRect(
                            int(c0 * self.cw),
                            int(r * self.ch),
                            int((c1 - c0 + 1) * self.cw),
                            int(self.ch),
                            hl,
                        )
        for y in range(min(screen.lines, self.height() // self.ch + 1)):
            row = screen.buffer[y]
            x = 0
            while x < screen.columns:
                cell = row[x]
                fg = cell.fg
                bg = cell.bg
                bold = bool(cell.bold)
                start = x
                text = []
                while x < screen.columns:
                    c = row[x]
                    if c.fg != fg or c.bg != bg or bool(c.bold) != bold:
                        break
                    ch = c.data
                    text.append(ch if ch else " ")
                    x += 1
                if bg != "default":
                    painter.fillRect(
                        int(start * self.cw),
                        int(y * self.ch),
                        int((x - start) * self.cw),
                        int(self.ch),
                        bg_color(bg),
                    )
                painter.setPen(fg_color(fg, bold))
                painter.drawText(
                    int(start * self.cw),
                    int(y * self.ch + ascent),
                    "".join(text),
                )
        # 光标
        if self.hasFocus() and self.session._alive:
            cx = int(screen.cursor.x * self.cw)
            cy = int(screen.cursor.y * self.ch)
            painter.fillRect(cx, cy, self.cw, self.ch, QColor(255, 255, 255, 60))

    # ---- 键输入
    KEYS = {
        Qt.Key.Key_Return: "\r",
        Qt.Key.Key_Enter: "\r",
        Qt.Key.Key_Backspace: "\x7f",
        Qt.Key.Key_Tab: "\t",
        Qt.Key.Key_Escape: "\x1b",
        Qt.Key.Key_Up: "\x1b[A",
        Qt.Key.Key_Down: "\x1b[B",
        Qt.Key.Key_Right: "\x1b[C",
        Qt.Key.Key_Left: "\x1b[D",
        Qt.Key.Key_Home: "\x1b[H",
        Qt.Key.Key_End: "\x1b[F",
        Qt.Key.Key_Delete: "\x1b[3~",
        Qt.Key.Key_PageUp: "\x1b[5~",
        Qt.Key.Key_PageDown: "\x1b[6~",
    }

    def keyPressEvent(self, event):  # noqa: N802
        mods = event.modifiers()
        key = event.key()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        # Ctrl+Shift+C / 有选区时的 Ctrl+C：复制，而不是中断
        if ctrl and key == Qt.Key.Key_C and (shift or self.selected_text()):
            if self.copy_selection():
                return
        if ctrl and shift and key == Qt.Key.Key_A:
            self.select_all()
            return
        if event.matches(Qt.Key.Combination.Paste):
            self.session.write(QGuiApplication.clipboard().text().replace("\n", "\r"))
            return
        if ctrl:
            name = {
                Qt.Key.Key_C: "\x03",
                Qt.Key.Key_D: "\x04",
                Qt.Key.Key_L: "\x0c",
                Qt.Key.Key_Z: "\x1a",
                Qt.Key.Key_A: "\x01",
                Qt.Key.Key_E: "\x05",
                Qt.Key.Key_U: "\x15",
                Qt.Key.Key_K: "\x0b",
                Qt.Key.Key_W: "\x17",
            }.get(key)
            if name:
                self.session.write(name)
                return
        if key in self.KEYS:
            self.session.write(self.KEYS[key])
            return
        text = event.text()
        if text:
            self.session.write(text)
            return

    # ---- 选区
    def _cell_at(self, pos) -> tuple[int, int] | None:
        screen = self.session.screen
        if screen is None:
            return None
        col = max(0, min(screen.columns - 1, int(pos.x() // self.cw)))
        row = max(0, min(screen.lines - 1, int(pos.y() // self.ch)))
        return (row, col)

    def _selection(self):
        a, b = self.sel_start, self.sel_end
        return (a, b) if a <= b else (b, a)  # type: ignore[return-value]

    def selected_text(self) -> str:
        screen = self.session.screen
        if screen is None or not self.sel_start or not self.sel_end:
            return ""
        (sr, sc), (er, ec) = self._selection()
        if (sr, sc) == (er, ec):
            return ""
        out = []
        for r in range(sr, er + 1):
            row = screen.buffer[r]
            c0 = sc if r == sr else 0
            c1 = ec if r == er else screen.columns - 1
            out.append("".join((row[c].data or " ") for c in range(c0, c1 + 1)).rstrip())
        return "\n".join(out).strip("\n")

    def copy_selection(self) -> bool:
        text = self.selected_text()
        if text:
            QGuiApplication.clipboard().setText(text)
            return True
        return False

    def select_all(self):
        screen = self.session.screen
        if screen is not None:
            self.sel_start = (0, 0)
            self.sel_end = (screen.lines - 1, screen.columns - 1)
            self.update()

    def mousePressEvent(self, event):  # noqa: N802
        self.setFocus()
        if event.button() == Qt.MouseButton.LeftButton:
            cell = self._cell_at(event.position().toPoint())
            if cell is not None:
                self.sel_start = cell
                self.sel_end = cell
                self.selecting = True
                self.update()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        cell = self._cell_at(event.position().toPoint())
        if cell is not None and self.session.screen is not None:
            row = cell[0]
            self.sel_start = (row, 0)
            self.sel_end = (row, self.session.screen.columns - 1)
            self.update()
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self.selecting:
            cell = self._cell_at(event.position().toPoint())
            if cell is not None:
                self.sel_end = cell
                self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.selecting = False
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):  # noqa: N802
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#141924;color:#E8EDF7;border:1px solid #232C3D;padding:4px;}"
            "QMenu::item{padding:6px 18px;border-radius:4px;}"
            "QMenu::item:selected{background:#5B8CFF;color:#FFFFFF;}"
        )
        act_copy = menu.addAction("复制")
        act_copy.setEnabled(bool(self.selected_text()))
        act_paste = menu.addAction("粘贴")
        act_all = menu.addAction("全选")
        menu.addSeparator()
        act_clear = menu.addAction("清屏")
        chosen = menu.exec(event.globalPos())
        if chosen == act_copy:
            self.copy_selection()
        elif chosen == act_paste:
            self.session.write(QGuiApplication.clipboard().text().replace("\n", "\r"))
        elif chosen == act_all:
            self.select_all()
        elif chosen == act_clear:
            self.session.write("clear\r")

    def selectedText(self) -> str:  # noqa: N802
        return self.selected_text()


class TerminalPage(QWidget):
    key = "terminal"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("terminalPage")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(10)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.title = QLabel("终端")
        bar.addWidget(self.title)
        self.chip = QLabel("未启动")
        bar.addWidget(self.chip)
        bar.addStretch(1)

        btn_restart = QPushButton("重启会话")
        btn_clear = QPushButton("清屏")
        btn_paste = QPushButton("粘贴")
        btn_selcopy = QPushButton("复制选中")
        btn_copy = QPushButton("复制全部")
        self.toolbar_buttons = [btn_restart, btn_clear, btn_paste, btn_selcopy, btn_copy]
        for b in self.toolbar_buttons:
            b.setFixedHeight(30)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            bar.addWidget(b)
        outer.addLayout(bar)

        self.session = PtySession(self)
        self.view = TerminalView(self.session)
        outer.addWidget(self.view, 1)

        self.input = QLineEdit()
        self.input.setPlaceholderText("在这里输入命令，回车发送（也可以直接点上方终端区域用键盘）")
        self.input.setMinimumHeight(34)
        self.input.returnPressed.connect(self.send_input)
        self.input.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.btn_send = QPushButton("发送")
        self.btn_send.setFixedHeight(34)
        self.btn_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_send.clicked.connect(self.send_input)
        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        input_row.addWidget(self.input, 1)
        input_row.addWidget(self.btn_send)
        outer.addLayout(input_row)

        self.hint = QLabel("")
        outer.addWidget(self.hint)

        btn_restart.clicked.connect(self.start_session)
        btn_clear.clicked.connect(lambda: self.session.write("clear\r"))
        btn_paste.clicked.connect(self.paste)
        btn_selcopy.clicked.connect(self.copy_selection)
        btn_copy.clicked.connect(self.copy_all)

        self.tokens = getattr(self.app, "tokens", {}) or {}
        self.apply_tokens(self.tokens)
        if not PTY_OK:
            self.hint.setText("缺少 pywinpty / pyte：pip install pywinpty pyte wcwidth")
        else:
            QTimer.singleShot(200, self.start_session)

    # ---- 主题（终端画布始终深色，外围跟随深浅主题）
    def apply_tokens(self, t: dict):
        if not t:
            return
        self.tokens = t
        self.setStyleSheet(f"QWidget#terminalPage{{background:{t['bg']};}}")
        self.title.setStyleSheet(
            f"color:{t['text']};font-size:18px;font-weight:600;background:transparent;"
        )
        self.hint.setStyleSheet(f"color:{t['muted']};font-size:11px;background:transparent;")
        for b in self.toolbar_buttons:
            b.setStyleSheet(
                f"QPushButton{{background:{t['surface']};border:1px solid {t['border']};"
                f"color:{t['text_dim']};border-radius:7px;padding:0 12px;}}"
                f"QPushButton:hover{{border-color:{t['accent']};}}"
            )
        self.input.setStyleSheet(
            f"QLineEdit{{background:{t['input_bg']};border:1px solid {t['border']};"
            f"color:{t['text']};border-radius:7px;padding:0 10px;"
            "font-family:'Cascadia Mono','Consolas';}"
            f"QLineEdit:focus{{border-color:{t['accent']};}}"
        )
        self.btn_send.setStyleSheet(
            f"QPushButton{{background:{t['accent']};border:none;color:#FFFFFF;"
            "border-radius:7px;padding:0 18px;font-weight:600;}"
            f"QPushButton:hover{{background:{t['accent_hover']};}}"
        )
        self._chip(bool(self.session._alive))

    def _chip(self, alive: bool):
        t = self.tokens
        color = t.get("success") if alive else t.get("muted")
        bg = t.get("surface")
        self.chip.setStyleSheet(
            f"color:{color};background:{bg};border-radius:9px;padding:3px 10px;font-size:11px;"
        )

    # ---- 会话
    def _env(self) -> dict:
        from core import child_env

        env = child_env(self.app.settings.hf_mirror)
        prefix = self.app.env.prefix
        if prefix:
            scripts = str(prefix / "Scripts")
            env["PATH"] = scripts + os.pathsep + env.get("PATH", "")
            env["CONDA_PREFIX"] = str(prefix)
            env["CONDA_DEFAULT_ENV"] = self.app.env.name
        env["TERM"] = "xterm-256color"
        return env

    def start_session(self):
        if not PTY_OK:
            return
        self.session.stop()
        try:
            self.session.start(30, 100, str(self.app.settings.repo_dir), self._env())
        except Exception as e:  # noqa: BLE001
            self.hint.setText(f"启动失败：{e}")
            self.chip.setText("启动失败")
            self._chip(False)
            return
        self.view.attach()
        self.chip.setText("PowerShell 会话")
        self._chip(True)
        self.hint.setText(
            "提示：输入框回车或点「发送」；终端里按住鼠标拖选文本，Ctrl+C 或右键复制"
        )
        QTimer.singleShot(150, self.input.setFocus)

    def copy_selection(self):
        if self.view.copy_selection():
            self.app.toast("已复制选中内容")
        else:
            self.app.toast("先在终端里按住鼠标拖选文本")

    def send_input(self):
        text = self.input.text()
        self.input.clear()
        if text:
            self.session.write(text + "\r")
            self.view.setFocus()
        self.input.setFocus()

    def apply_font(self, size: int):
        self.view.apply_font_size(size)

    def paste(self):
        text = QGuiApplication.clipboard().text()
        if text:
            self.session.write(text.replace("\n", "\r"))
            self.view.setFocus()

    def copy_all(self):
        screen = self.session.screen
        if not screen:
            return
        lines = [line.rstrip() for line in screen.display]
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.app.toast("终端内容已复制")

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.input.setFocus()
        if not self.session._alive:
            self.start_session()

    def on_env(self, info):
        pass
