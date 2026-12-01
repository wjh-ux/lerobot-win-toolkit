"""LeRobot 工具箱 —— Windows 图形界面（PySide6 / Qt 6）。

启动：
    python app/main.py                # 打开概览
    python app/main.py --page=install # 直接打开某一页（overview/install/check/arm/data/settings/about）

设计上刻意不重写业务逻辑：安装、自检、标定、录制、训练全部调用仓库里
已有的 .ps1 / lerobot-*.exe，GUI 只负责表单、进度和好看的输出。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core import EnvInfo, ProbeThread, Runner, Settings, child_env, set_env_options
from pages import (
    AboutPage,
    AdvancedPage,
    ArmPage,
    CheckPage,
    DataPage,
    InstallPage,
    OverviewPage,
    SettingsPage,
)
from terminal import TerminalPage
from theme import (
    DARK,
    GLASS_DARK,
    GLASS_LIGHT,
    LIGHT,
    AuroraRoot,
    apply_theme as theme_apply,
    enable_acrylic,
    set_dark_title_bar,
)
from widgets import BrandMark, LogPanel, NavItem, StatusChip, copy_to_clipboard, label, make_button


ICON_ICO = Path(__file__).resolve().parent / "icon.ico"


def make_app_icon() -> QIcon:
    # 优先用仓库里的 ico：多尺寸，任务栏/标题栏/Alt-Tab 都比临时画的清晰
    if ICON_ICO.exists():
        ico = QIcon(str(ICON_ICO))
        if not ico.isNull():
            return ico
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(0, 0, 64, 64)
    grad.setColorAt(0, QColor("#5B8CFF"))
    grad.setColorAt(1, QColor("#9B7CFF"))
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 15, 15)
    p.setPen(QColor("#FFFFFF"))
    f = p.font()
    f.setPixelSize(34)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "L")
    p.end()
    return QIcon(pix)


def set_taskbar_identity():
    """让 Windows 任务栏按自己的 AppUserModelID 分组，而不是显示 pythonw 的图标。"""
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "wjhux.lerobot.toolkit.gui"
        )
    except Exception:
        pass


class MainWindow(QMainWindow):
    def __init__(self, start_page: str = "overview"):
        super().__init__()
        # 玻璃主题要让窗口背后透出来，必须在 show 之前打开透明背景
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.settings = Settings()
        set_env_options(self.settings.hf_endpoint, self.settings.http_proxy)
        self.tokens = {
            "dark": DARK,
            "light": LIGHT,
            "glass": GLASS_DARK,
            "glass_light": GLASS_LIGHT,
        }.get(self.settings.theme, DARK)
        self.env = EnvInfo(name=self.settings.env_name)
        self.runner = Runner(self)
        self._on_line = None
        self._on_done = None
        self._interactive = False
        self._probe: ProbeThread | None = None

        self.setWindowTitle("LeRobot 工具箱")
        self.setWindowIcon(make_app_icon())
        self.resize(1280, 840)
        self.setMinimumSize(1100, 720)

        self._build()
        self._wire()
        self.apply_theme(self.settings.theme)
        self.navigate(start_page)
        self.refresh_env()

    # ------------------------------------------------------------ 结构
    def _build(self):
        root = AuroraRoot(self.tokens)
        root.setObjectName("Root")
        self.aurora_root = root
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_sidebar())

        content = QWidget()
        content.setObjectName("Content")
        cv = QVBoxLayout(content)
        cv.setContentsMargins(22, 18, 22, 18)
        cv.setSpacing(14)

        self.stack = QStackedWidget()
        self.pages = [
            OverviewPage(self),
            InstallPage(self),
            CheckPage(self),
            ArmPage(self),
            DataPage(self),
            TerminalPage(self),
            SettingsPage(self),
            AdvancedPage(self),
            AboutPage(self),
        ]
        for page in self.pages:
            self.stack.addWidget(page)

        self.log = LogPanel(self.tokens)
        self.log.setMinimumHeight(140)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(10)
        split.setStyleSheet("QSplitter::handle { background: transparent; }")
        split.addWidget(self.stack)
        split.addWidget(self.log)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([600, 205])
        cv.addWidget(split, 1)
        outer.addWidget(content, 1)

        self.setCentralWidget(root)
        # 起始页由 main() 在构造后 navigate() 决定

    def _build_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(238)
        v = QVBoxLayout(side)
        v.setContentsMargins(16, 20, 16, 16)
        v.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(BrandMark(38))
        col = QVBoxLayout()
        col.setSpacing(0)
        title = QLabel("LeRobot 工具箱")
        title.setObjectName("BrandTitle")
        col.addWidget(title)
        sub = QLabel("Windows · 图形界面")
        sub.setObjectName("BrandSub")
        col.addWidget(sub)
        brand.addLayout(col, 1)
        v.addLayout(brand)
        v.addSpacing(14)

        nav_label = QLabel("工作台")
        nav_label.setProperty("class", "kicker")
        v.addWidget(nav_label)
        v.addSpacing(2)

        self.nav_items: dict[str, NavItem] = {}
        items = [
            ("overview", "概览", "home"),
            ("install", "安装环境", "download"),
            ("check", "自检", "check"),
            ("arm", "机械臂", "arm"),
            ("data", "数据与训练", "layers"),
            ("terminal", "终端", "terminal"),
            ("settings", "设置", "sliders"),
            ("advanced", "高级", "zap"),
            ("about", "关于", "info"),
        ]
        for key, text, icon_name in items:
            btn = NavItem(text, icon_name)
            btn.clicked.connect(lambda _=False, k=key: self.navigate(k))
            v.addWidget(btn)
            self.nav_items[key] = btn

        v.addStretch(1)

        env_card = QFrame()
        env_card.setProperty("class", "soft")
        ev = QVBoxLayout(env_card)
        ev.setContentsMargins(12, 10, 12, 10)
        ev.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(label("环境", "muted"))
        row.addStretch(1)
        self.chip_env = StatusChip("未安装", "muted")
        row.addWidget(self.chip_env)
        ev.addLayout(row)
        self.env_path = QLabel("检查中…")
        self.env_path.setProperty("class", "muted")
        self.env_path.setWordWrap(True)
        self.env_path.setStyleSheet("font-size: 10px;")
        ev.addWidget(self.env_path)
        btn_refresh = make_button("刷新环境", "ghost", 28, "refresh")
        btn_refresh.clicked.connect(self.refresh_env)
        ev.addWidget(btn_refresh)
        v.addWidget(env_card)
        v.addSpacing(8)
        ver = QLabel("GUI 1.19.1")
        ver.setProperty("class", "muted")
        ver.setStyleSheet("font-size: 10px;")
        v.addWidget(ver)
        return side

    def _wire(self):
        self.runner.line.connect(self._on_runner_line)
        self.runner.finished.connect(self._on_runner_done)
        self.log.btn_stop.clicked.connect(self.stop_command)
        self.log.btn_clear.clicked.connect(self.log.clear)
        self.log.btn_copy.clicked.connect(self._copy_log)
        self.log.btn_toggle.clicked.connect(self.log.toggle)
        self.log.btn_send.clicked.connect(self._send_input)
        self.log.input.returnPressed.connect(self._send_input)

    # ------------------------------------------------------------ 导航 / 主题
    def navigate(self, key: str):
        for i, page in enumerate(self.pages):
            if page.key == key:
                self.stack.setCurrentIndex(i)
                if hasattr(self, "log"):
                    # 终端页不需要底部命令日志，把空间让给终端
                    self.log.setVisible(key != "terminal")
                if key in self.nav_items:
                    self.nav_items[key].setChecked(True)
                    self.nav_items[key].refresh_icon()
                if hasattr(page, "on_env"):
                    page.on_env(self.env)
                return

    def apply_theme(self, mode: str, initial: bool = False):
        app = QApplication.instance()
        self.tokens = theme_apply(app, mode)
        if hasattr(self, "log"):
            self.log.tokens = self.tokens
        if hasattr(self, "nav_items"):
            for item in self.nav_items.values():
                item.refresh_icon()
        if hasattr(self, "aurora_root"):
            self.aurora_root.set_tokens(self.tokens)
        # 高级选项：玻璃浓度 / 动画开关
        try:
            self.tokens["intensity"] = self.settings.glass_intensity
        except Exception:
            pass
        try:
            app._dsh_animated = self.settings.animations
        except Exception:
            pass
        # 终端页的按钮/输入框是内联样式，换主题后要重新刷一遍
        for page in getattr(self, "pages", []):
            if hasattr(page, "apply_tokens"):
                page.apply_tokens(self.tokens)
            if hasattr(page, "on_theme"):
                page.on_theme(mode)
            if hasattr(page, "apply_font"):
                page.apply_font(self.settings.terminal_font)
        # 玻璃主题：窗口不透明 = 玻璃效果白做。用亚克力模糊让桌面透出来。
        try:
            self.setWindowOpacity(1.0)
            glass_mode = mode.startswith("glass")
            alpha = max(40, 200 - self.settings.window_transparency * 4)
            enable_acrylic(
                self,
                color=self.tokens.get("bg", "#0B1224"),
                alpha=alpha if glass_mode else 0,
                enabled=glass_mode,
            )
        except Exception:
            pass
        if not initial:
            set_dark_title_bar(self, mode in ("dark", "glass"))

    # ------------------------------------------------------------ 环境
    def refresh_env(self):
        self.chip_env.set_state("muted", "检查中")
        self.env_path.setText("正在读取 conda 环境…")
        self._probe = ProbeThread(self.settings.env_name, self)
        self._probe.done.connect(self._env_ready)
        self._probe.start()

    def _env_ready(self, info: EnvInfo):
        self.env = info
        if info.installed:
            self.chip_env.set_state("pass", "已安装")
            self.env_path.setText(str(info.prefix))
        elif info.env_ready:
            self.chip_env.set_state("warn", "待补全")
            self.env_path.setText(str(info.prefix))
        else:
            self.chip_env.set_state("muted", "未安装")
            self.env_path.setText("没有找到 conda 环境")
        self.env_path.setToolTip(str(info.prefix) if info.prefix else "")
        for page in self.pages:
            if hasattr(page, "on_env"):
                page.on_env(info)

    # ------------------------------------------------------------ 执行命令
    def run_command(
        self,
        argv: list[str],
        title: str,
        interactive: bool = False,
        on_line=None,
        on_done=None,
        clear: bool = True,
    ) -> bool:
        if self.runner.busy:
            self.toast("已经有一个命令在跑，先等它结束或点停止")
            return False
        if clear:
            self.log.clear()
        self._on_line = on_line
        self._on_done = on_done
        self._interactive = interactive
        display = subprocess.list2cmdline(argv)
        self.log.append(f"> {display}", "cmd")
        self.log.set_running(True, title)
        self.log.set_interactive(interactive)
        ok = self.runner.start(argv, str(self.settings.repo_dir), child_env(self.settings.hf_mirror))
        if not ok:
            self.log.set_running(False)
            self.toast("命令没启动起来")
        return ok

    def stop_command(self):
        if self.runner.busy:
            self.log.append("[停止] 正在终止进程…", "warn")
            self.runner.stop()

    def _on_runner_line(self, text: str):
        if not text.strip():
            self.log.append("", "normal")
        else:
            self.log.append(text, LogPanel._kind_for(text))
        if self._on_line:
            try:
                self._on_line(text)
            except Exception:
                pass

    def _on_runner_done(self, code: int):
        self.log.set_running(False)
        self.log.set_interactive(False)
        self.log.append(
            f"[退出码 {code}] {'正常结束' if code == 0 else '有错误，看上面的输出'}",
            "ok" if code == 0 else "err",
        )
        callback = self._on_done
        self._on_done = None
        self._on_line = None
        if callback:
            try:
                callback(code)
            except Exception:
                pass

    def _send_input(self):
        text = self.log.input.text()
        self.log.input.clear()
        if not self.runner.busy:
            return
        self.runner.write(text)
        self.log.append(f"< {text}", "dim")

    def _copy_log(self):
        copy_to_clipboard(self.log.text())
        self.toast("日志已复制")

    def toast(self, text: str):
        from widgets import Toast

        if not hasattr(self, "_toast"):
            self._toast = Toast(self)
        self._toast.show_message(text)

    # ------------------------------------------------------------ 关闭
    def closeEvent(self, event):  # noqa: N802
        if self.runner.busy:
            ok = QMessageBox.question(
                self,
                "还在执行命令",
                "有一个命令正在运行，退出会把它终止。确定退出？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ok != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.runner.stop()
        event.accept()


def main() -> int:
    set_taskbar_identity()
    QApplication.setApplicationName("LeRobot 工具箱")
    QApplication.setOrganizationName("lerobot-toolkit")
    # QtWebEngine（应用内网页）要求共享 OpenGL 上下文，必须在 QApplication 之前设置
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(make_app_icon())

    win = None
    mode = "overview"
    theme = None
    for arg in sys.argv[1:]:
        if arg.startswith("--page="):
            mode = arg.split("=", 1)[1]
        elif arg.startswith("--theme="):
            theme = arg.split("=", 1)[1]

    win = MainWindow(start_page=mode)
    if theme:
        win.apply_theme(theme)
    win.show()
    set_dark_title_bar(win, win.settings.theme in ("dark", "glass"))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
