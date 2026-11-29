"""各功能页。所有页面只负责组装控件，执行统一走 MainWindow.run_command。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import (
    EnvInfo,
    activate_browser,
    browser_dialog_present,
    extract_json_payload,
    lerobot_exe,
    open_in_explorer,
    open_url,
    ps_script,
)
from theme import render_icon
from widgets import (
    ActionTile,
    BouncyButton,
    Card,
    InnerShadowFrame,
    LinkRow,
    PageHeader,
    ScrollPage,
    SegmentedControl,
    StatTile,
    StatusChip,
    StepBadge,
    hline,
    label,
    make_button,
    now_hm,
)


def split_args(text: str) -> list[str]:
    """按 Windows 习惯拆参数：引号里的空格不拆，引号本身去掉。"""
    if not text.strip():
        return []
    import shlex

    try:
        parts = shlex.split(text, posix=False)
    except ValueError:
        parts = text.split()
    out = []
    for p in parts:
        if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'":
            p = p[1:-1]
        out.append(p)
    return out


# ---------------------------------------------------------------- 概览
def segmented(*labels: str, checked: int = 0, app=None):
    """iOS 风分段选择器：选中的玻璃块滑到新位置。

    返回 (按钮..., 控件)，按钮的 `_seg_paint` 挂在控件上，用于换主题后重刷。
    """
    ctrl = SegmentedControl(labels, checked=checked, app=app)
    for btn in ctrl.buttons:
        btn._seg_paint = ctrl.sync  # type: ignore[attr-defined]
    return (*ctrl.buttons, ctrl)


class OverviewPage(ScrollPage):
    key = "overview"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.add(
            PageHeader(
                "概览",
                "装环境、跑自检、标定机械臂、录制与训练——Windows 上的 LeRobot 工作台。",
            )
        )

        grid = QGridLayout()
        grid.setSpacing(14)
        self.tile_env = StatTile("cpu", "环境", "检查中…", "conda 环境")
        self.tile_py = StatTile("terminal", "Python", "—", "解释器版本")
        self.tile_torch = StatTile("zap", "PyTorch", "—", "CUDA / CPU")
        self.tile_port = StatTile("link", "串口", "—", "机械臂串口")
        for i, tile in enumerate([self.tile_env, self.tile_py, self.tile_torch, self.tile_port]):
            grid.addWidget(tile, 0, i)
        self.add_layout(grid)

        self.add(label("快速开始", "SectionTitle"))
        quick = QGridLayout()
        quick.setSpacing(14)
        actions = [
            ("download", "安装环境", "conda 环境 + torch + ffmpeg，一次装好", "#5B8CFF", "install"),
            ("check", "软件自检", "确认 lerobot、命令入口、ffmpeg 都在", "#3DDC97", "check"),
            ("arm", "标定机械臂", "找串口 → 设 ID → 标定，一次走完", "#9B7CFF", "arm"),
            ("play", "开始录制", "遥操作的同时采集数据集", "#F5B424", "data"),
            ("layers", "训练模型", "ACT / Diffusion，参数可以直接改", "#5B8CFF", "data"),
            ("camera", "相机检测", "列出 OpenCV 能打开的设备", "#3DDC97", "camera"),
        ]
        for idx, (icon_name, title, desc, accent, target) in enumerate(actions):
            tile = ActionTile(icon_name, title, desc, accent)
            if target == "camera":
                tile.clicked.connect(self.detect_cameras)
            else:
                tile.clicked.connect(lambda _=False, t=target: self.app.navigate(t))
            quick.addWidget(tile, idx // 3, idx % 3)
        self.add_layout(quick)

        self.arm_card = Card()
        row = QHBoxLayout()
        row.setSpacing(12)
        icon_box = QLabel()
        icon_box.setFixedSize(40, 40)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_box.setStyleSheet("background: rgba(91,140,255,0.12); border-radius: 12px;")
        icon_box.setPixmap(render_icon("arm", "#7EA5FF", 20))
        row.addWidget(icon_box, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(label("机械臂与相机", "h2"))
        self.ports_lb = label("还没检查串口", "muted")
        self.ports_lb.setStyleSheet("font-size: 12px;")
        col.addWidget(self.ports_lb)
        row.addLayout(col, 1)
        btn_ports = make_button("重新扫描", "secondary", 32)
        btn_ports.clicked.connect(self.app.refresh_env)
        row.addWidget(btn_ports)
        btn_cam = make_button("相机检测", "secondary", 32)
        btn_cam.clicked.connect(self.detect_cameras)
        row.addWidget(btn_cam)
        self.arm_card.body.addLayout(row)
        self.add(self.arm_card)
        self.col.addStretch(1)

    def on_env(self, info: EnvInfo):
        if info.installed:
            self.tile_env.set_value(info.lerobot_version, f"环境 {info.name} 已就绪")
        elif info.env_ready:
            self.tile_env.set_value("待补全", "有环境，但 lerobot 没装好")
        else:
            self.tile_env.set_value("未安装", f"没有找到环境 {info.name}")
        self.tile_py.set_value(info.python_version or "—", info.prefix.name if info.prefix else "未找到 conda")
        if info.torch_version:
            sub = "CUDA 可用" if info.cuda else "CPU"
            self.tile_torch.set_value(info.torch_version, sub)
        else:
            self.tile_torch.set_value("—", "未安装")
        self.tile_port.set_value(
            f"{len(info.ports)} 个" if info.ports else "无",
            ", ".join(info.ports) if info.ports else "没检测到 USB 串口",
        )
        if info.ports:
            self.ports_lb.setText("检测到：" + "   ".join(info.ports))
        else:
            self.ports_lb.setText("没检测到串口 —— 机械臂插了吗？驱动装了吗？")

    def detect_cameras(self):
        env = self.app.env
        exe = lerobot_exe("lerobot-find-cameras", env)
        if not exe:
            self.app.toast("环境里没有 lerobot-find-cameras，先安装")
            return
        self.app.run_command([str(exe), "opencv"], "相机检测", clear=True)


# ---------------------------------------------------------------- 安装
class InstallPage(ScrollPage):
    key = "install"

    def __init__(self, app):
        super().__init__()
        self.app = app
        s = app.settings

        header = PageHeader("安装环境", "镜像自动降级，9 个步骤带进度；不需要管理员权限。")
        self.btn_install = make_button("开始安装", "primary", 38, "download")
        self.btn_install.clicked.connect(self.start_install)
        header.add_action(self.btn_install)
        self.add(header)

        form_card = Card(spacing=12)
        form_card.body.addWidget(label("安装选项", "h2"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        self.env_edit = QLineEdit(s.env_name)
        self.py_312, self.py_313, py_box = segmented("3.12", "3.13", app=self.app)
        self.extras_edit = QLineEdit("core_scripts,training,feetech")
        self.dir_edit = QLineEdit(str(Path.home() / "lerobot"))
        btn_browse = make_button("浏览", "ghost", 30)
        btn_browse.clicked.connect(self.pick_dir)

        rows = [
            ("环境名", self.env_edit, "conda 环境的名字，默认 lerobot"),
            ("Python", py_box, "建议 3.12；3.13 也可"),
            ("Extras", self.extras_edit, "默认 core_scripts,training,feetech"),
        ]
        for i, (name, widget, tip) in enumerate(rows):
            grid.addWidget(label(name, "muted"), i, 0)
            grid.addWidget(widget, i, 1)
            grid.addWidget(label(tip, "muted"), i, 2)
        grid.addWidget(label("安装目录", "muted"), 3, 0)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self.dir_edit, 1)
        dir_row.addWidget(btn_browse)
        grid.addLayout(dir_row, 3, 1, 1, 2)
        grid.setColumnStretch(1, 3)
        grid.setColumnStretch(2, 2)
        form_card.body.addLayout(grid)

        form_card.body.addWidget(hline())
        opts = QHBoxLayout()
        opts.setSpacing(18)
        self.cb_mirror = QCheckBox("使用 HF 镜像（hf-mirror.com）")
        self.cb_mirror.setChecked(s.hf_mirror)
        self.cb_ffmpeg = QCheckBox("跳过 ffmpeg")
        self.cb_dry = QCheckBox("只预演（DryRun）")
        for cb in (self.cb_mirror, self.cb_ffmpeg, self.cb_dry):
            opts.addWidget(cb)
        opts.addStretch(1)
        form_card.body.addLayout(opts)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.btn_recreate = make_button("删除环境重装", "danger", 34)
        self.btn_recreate.clicked.connect(self.recreate)
        btns.addWidget(self.btn_recreate)
        btns.addStretch(1)
        self.btn_dry = make_button("看计划（不安装）", "secondary", 34)
        self.btn_dry.clicked.connect(lambda: self.start_install(dry_run=True))
        btns.addWidget(self.btn_dry)
        form_card.body.addLayout(btns)
        self.add(form_card)

        prog_card = Card(spacing=10)
        top = QHBoxLayout()
        top.addWidget(label("安装进度", "h2"))
        top.addStretch(1)
        self.state_chip = StatusChip("等待开始", "muted")
        top.addWidget(self.state_chip)
        prog_card.body.addLayout(top)
        from PySide6.QtWidgets import QProgressBar

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        prog_card.body.addWidget(self.bar)
        self.step_lb = label("点「开始安装」后，这里显示当前步骤；详细日志在下方。", "muted")
        self.step_lb.setStyleSheet("font-size: 12px;")
        prog_card.body.addWidget(self.step_lb)
        self.add(prog_card)
        self.col.addStretch(1)

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择安装目录", str(Path.home()))
        if d:
            self.dir_edit.setText(d)

    def build_args(self, dry_run: bool = False, recreate: bool = False) -> list[str]:
        args = [
            "-EnvName",
            self.env_edit.text().strip() or "lerobot",
            "-PythonVersion",
            "3.12" if self.py_312.isChecked() else "3.13",
            "-Extras",
            self.extras_edit.text().strip() or "core_scripts,training,feetech",
            "-InstallDir",
            self.dir_edit.text().strip() or str(Path.home() / "lerobot"),
        ]
        if not self.cb_mirror.isChecked():
            args.append("-NoHfMirror")
        if self.cb_ffmpeg.isChecked():
            args.append("-SkipFfmpeg")
        if dry_run or self.cb_dry.isChecked():
            args.append("-DryRun")
        if recreate:
            args.append("-Recreate")
        return args

    def start_install(self, dry_run: bool = False, recreate: bool = False):
        argv = ps_script("install-lerobot.ps1", *self.build_args(dry_run, recreate))
        self.bar.setValue(0)
        self.state_chip.set_state("info", "安装中")
        self.step_lb.setText("正在启动安装脚本…")
        self.app.run_command(
            argv,
            "安装环境",
            on_line=self.on_line,
            on_done=self.on_done,
        )

    def on_line(self, text: str):
        from core import parse_step

        step = parse_step(text)
        if step:
            now, total = step
            pct = int(now * 100 / max(1, total))
            self.bar.setValue(pct)
            self.state_chip.set_state("info", f"第 {now}/{total} 步")
            tail = text.replace("第", "").strip()
            self.step_lb.setText(tail[:90])

    def on_done(self, code: int):
        if code == 0:
            self.bar.setValue(100)
            self.state_chip.set_state("pass", "完成")
            self.step_lb.setText("安装完成，可以直接去「自检」确认。")
        else:
            self.state_chip.set_state("fail", f"失败（退出码 {code}）")
            self.step_lb.setText("看下方日志里最后一段 [FAIL]；改完再点一次安装。")
        self.app.refresh_env()

    def recreate(self):
        ok = QMessageBox.warning(
            self,
            "删除环境重装",
            "会删掉 conda 环境后重新创建，环境里的包都没了。继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ok == QMessageBox.StandardButton.Yes:
            self.start_install(recreate=True)


# ---------------------------------------------------------------- 自检
class CheckPage(ScrollPage):
    key = "check"

    def __init__(self, app):
        super().__init__()
        self.app = app

        header = PageHeader("自检", "软件 8 项 + 硬件 3 项，结果直接来自 test-lerobot.ps1。")
        self.btn_sw = make_button("软件自检", "primary", 36, "check")
        self.btn_sw.clicked.connect(lambda: self.run_check(hardware=False))
        self.btn_hw = make_button("硬件检查", "secondary", 36, "arm")
        self.btn_hw.clicked.connect(lambda: self.run_check(hardware=True))
        header.add_action(self.btn_sw)
        header.add_action(self.btn_hw)
        self.add(header)

        self.stats_row = QHBoxLayout()
        self.stats_row.setSpacing(12)
        self.chip_pass = StatusChip("通过 0", "pass")
        self.chip_warn = StatusChip("警告 0", "warn")
        self.chip_fail = StatusChip("失败 0", "fail")
        self.last_lb = label("还没跑过检查", "muted")
        self.last_lb.setWordWrap(False)
        self.stats_row.addWidget(self.chip_pass)
        self.stats_row.addWidget(self.chip_warn)
        self.stats_row.addWidget(self.chip_fail)
        self.stats_row.addSpacing(8)
        self.stats_row.addWidget(self.last_lb)
        self.stats_row.addStretch(1)
        self.add_layout(self.stats_row)

        card = Card(spacing=10)
        card.body.addWidget(label("检查结果", "h2"))
        self.empty_lb = label("点右上角「软件自检」开始；结果会按 PASS / WARN / FAIL 列在这里。", "muted")
        self.empty_lb.setStyleSheet("font-size: 12px;")
        card.body.addWidget(self.empty_lb)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["项目", "状态", "详情"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(260)
        card.body.addWidget(self.table)
        self.add(card)
        self.col.addStretch(1)

    def run_check(self, hardware: bool):
        args = ["-EnvName", self.app.settings.env_name, "-Json"]
        if hardware:
            args.append("-Hardware")
        self.last_lb.setText("检查中…")
        self.app.run_command(
            ps_script("test-lerobot.ps1", *args),
            "硬件检查" if hardware else "软件自检",
            on_done=lambda code: self.after_check(code),
        )

    def after_check(self, code: int):
        text = self.app.log.text()
        payload = extract_json_payload(text)
        if not isinstance(payload, list):
            self.last_lb.setText("没解析到结果，看下方日志")
            return
        self.table.setRowCount(0)
        self.empty_lb.hide()
        counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "SKIP": 0}
        colors = {
            "PASS": "#3DDC97",
            "WARN": "#F5B424",
            "FAIL": "#FF6B6B",
            "SKIP": "#7F8BA3",
        }
        for row in payload:
            r = self.table.rowCount()
            self.table.insertRow(r)
            name = str(row.get("Name", ""))
            status = str(row.get("Status", "")).upper()
            detail = str(row.get("Detail", ""))
            counts[status] = counts.get(status, 0) + 1
            self.table.setItem(r, 0, QTableWidgetItem(name))
            from PySide6.QtGui import QColor

            st = QTableWidgetItem(status)
            st.setForeground(QColor(colors.get(status, "#B7C1D4")))
            self.table.setItem(r, 1, st)
            self.table.setItem(r, 2, QTableWidgetItem(detail))
        self.chip_pass.set_state("pass", f"通过 {counts.get('PASS', 0)}")
        self.chip_warn.set_state("warn", f"警告 {counts.get('WARN', 0)}")
        self.chip_fail.set_state("fail", f"失败 {counts.get('FAIL', 0)}")
        self.last_lb.setText(f"{now_hm()} · 退出码 {code}")


# ---------------------------------------------------------------- 机械臂
class ArmPage(ScrollPage):
    key = "arm"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.add(
            PageHeader(
                "机械臂",
                "第一次用按 1→2→3 走一遍；每一步都需要你在终端里回一下车或动一下关节。",
            )
        )

        grid = QGridLayout()
        grid.setSpacing(14)
        steps = [
            (
                1,
                "查找串口",
                "插上机械臂，按提示拔掉再插上，脚本会打印端口号（COM3 之类）。",
                "lerobot-find-port",
                True,
            ),
            (
                2,
                "设置电机 ID",
                "新舵机第一次用要设 ID；按提示一个个接。",
                "lerobot-setup-motors",
                True,
            ),
            (
                3,
                "标定机械臂",
                "把关节摆到中位，按回车，然后逐个转动到限位。",
                "lerobot-calibrate",
                True,
            ),
        ]
        for i, (num, title, desc, cmd, interactive) in enumerate(steps):
            grid.addWidget(self._step_card(num, title, desc, cmd, interactive), i // 2, i % 2)

        grid.addWidget(self._camera_card(), 1, 1)
        self.add_layout(grid)

        cal_card = Card()
        row = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(label("校准文件", "h2"))
        self.cal_lb = label("", "muted")
        self.cal_lb.setStyleSheet("font-size: 12px;")
        col.addWidget(self.cal_lb)
        row.addLayout(col, 1)
        btn_open = make_button("打开目录", "secondary", 32)
        btn_open.clicked.connect(self.open_cal)
        btn_del = make_button("删除全部校准", "danger", 32)
        btn_del.clicked.connect(self.delete_cal)
        row.addWidget(btn_open)
        row.addWidget(btn_del)
        cal_card.body.addLayout(row)
        self.add(cal_card)
        self.refresh_cal()
        self.col.addStretch(1)

    def _step_card(self, num: int, title: str, desc: str, cmd: str, interactive: bool) -> Card:
        card = Card(spacing=8)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(StepBadge(num))
        head.addWidget(label(title, "h2"))
        head.addStretch(1)
        card.body.addLayout(head)
        d = label(desc, "muted")
        d.setStyleSheet("font-size: 12px;")
        card.body.addWidget(d)
        code = QLabel(cmd)
        code.setStyleSheet(
            "font-family: 'Cascadia Mono','Consolas'; font-size: 11px; color: #7EA5FF;"
            "background: rgba(91,140,255,0.08); border-radius: 6px; padding: 4px 8px;"
        )
        card.body.addWidget(code)
        card.body.addStretch(1)
        btn = make_button("运行", "secondary", 32, "play")
        btn.clicked.connect(lambda: self.run_step(cmd, interactive))
        card.body.addWidget(btn, 0, Qt.AlignmentFlag.AlignRight)
        return card

    def _camera_card(self) -> Card:
        card = Card(spacing=8)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(StepBadge(4))
        head.addWidget(label("相机检测", "h2"))
        head.addStretch(1)
        card.body.addLayout(head)
        d = label("列出 OpenCV 能打开的设备与分辨率；不插相机也能跑。", "muted")
        d.setStyleSheet("font-size: 12px;")
        card.body.addWidget(d)
        code = QLabel("lerobot-find-cameras opencv")
        code.setStyleSheet(
            "font-family: 'Cascadia Mono','Consolas'; font-size: 11px; color: #7EA5FF;"
            "background: rgba(91,140,255,0.08); border-radius: 6px; padding: 4px 8px;"
        )
        card.body.addWidget(code)
        card.body.addStretch(1)
        btn = make_button("运行", "secondary", 32, "camera")
        btn.clicked.connect(self.find_cameras)
        card.body.addWidget(btn, 0, Qt.AlignmentFlag.AlignRight)
        return card

    def run_step(self, cmd: str, interactive: bool):
        exe = lerobot_exe(cmd, self.app.env)
        if not exe:
            self.app.toast(f"环境里没有 {cmd}，先安装")
            return
        self.app.run_command([str(exe)], cmd, interactive=interactive, clear=True)

    def find_cameras(self):
        exe = lerobot_exe("lerobot-find-cameras", self.app.env)
        if not exe:
            self.app.toast("环境里没有 lerobot-find-cameras，先安装")
            return
        self.app.run_command([str(exe), "opencv"], "相机检测")

    def cal_root(self) -> Path:
        import os

        if os.environ.get("HF_LEROBOT_CALIBRATION"):
            return Path(os.environ["HF_LEROBOT_CALIBRATION"])
        return Path.home() / ".cache" / "huggingface" / "lerobot" / "calibration"

    def refresh_cal(self):
        root = self.cal_root()
        if not root.exists():
            self.cal_lb.setText(f"还没有校准文件（{root}）")
            return
        files = list(root.rglob("*.json"))
        self.cal_lb.setText(f"{len(files)} 个文件 · {root}" if files else f"目录是空的 · {root}")

    def open_cal(self):
        root = self.cal_root()
        root.mkdir(parents=True, exist_ok=True)
        open_in_explorer(root)

    def delete_cal(self):
        root = self.cal_root()
        if not root.exists():
            self.app.toast("还没有校准文件")
            return
        ok = QMessageBox.warning(
            self,
            "删除校准",
            f"会删掉 {root} 下的全部校准 JSON，之后要重新标定。继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ok == QMessageBox.StandardButton.Yes:
            shutil.rmtree(root, ignore_errors=True)
            self.refresh_cal()
            self.app.toast("已删除校准文件")

    def on_env(self, info: EnvInfo):
        self.refresh_cal()


# ---------------------------------------------------------------- 数据与训练
class DataPage(ScrollPage):
    key = "data"

    COMMANDS = [
        (
            "play",
            "遥操作",
            "主臂带动从臂，先确认动作方向对不对。",
            "lerobot-teleoperate",
            "--robot.type=so101_follower --teleop.type=so101_leader",
        ),
        (
            "camera",
            "录制数据集",
            "遥操作的同时把相机和关节写进数据集。",
            "lerobot-record",
            "--robot.type=so101_follower --teleop.type=so101_leader "
            "--dataset.repo_id=so101/test --dataset.num_episodes=5",
        ),
        (
            "refresh",
            "回放",
            "把刚录的一集回放出来，检查画面和动作。",
            "lerobot-replay",
            "--dataset.repo_id=so101/test --dataset.episode=0",
        ),
        (
            "zap",
            "训练",
            "ACT 训练；显卡版会快很多，CPU 也能跑但慢。",
            "lerobot-train",
            "--dataset.repo_id=so101/test --policy.type=act "
            "--output_dir=outputs/train/act_so101 --steps=10000 --batch_size=8",
        ),
        (
            "check",
            "推理（rollout）",
            "用训好的 checkpoint 闭环跑一遍。",
            "lerobot-rollout",
            "--policy.path=outputs/train/act_so101/checkpoints/last/pretrained_model",
        ),
    ]

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.add(
            PageHeader(
                "数据与训练",
                "参数会原样传给命令，可以直接改；带空格的路径记得加引号。",
            )
        )

        self.edits: dict[str, QLineEdit] = {}
        grid = QGridLayout()
        grid.setSpacing(14)
        for i, (icon_name, title, desc, cmd, default_args) in enumerate(self.COMMANDS):
            grid.addWidget(self._command_card(icon_name, title, desc, cmd, default_args), i // 2, i % 2)
        grid.addWidget(self._tool_card(), (len(self.COMMANDS)) // 2, len(self.COMMANDS) % 2)
        self.add_layout(grid)
        self.col.addStretch(1)

    def _command_card(self, icon_name: str, title: str, desc: str, cmd: str, default_args: str) -> Card:
        card = Card(spacing=8)
        head = QHBoxLayout()
        head.setSpacing(10)
        icon_box = QLabel()
        icon_box.setFixedSize(34, 34)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_box.setStyleSheet("background: rgba(91,140,255,0.10); border-radius: 10px;")
        icon_box.setPixmap(render_icon(icon_name, "#7EA5FF", 18))
        head.addWidget(icon_box)
        head.addWidget(label(title, "h2"))
        head.addStretch(1)
        code = QLabel(cmd)
        code.setStyleSheet("font-family: 'Cascadia Mono','Consolas'; font-size: 11px; color: #7F8BA3;")
        head.addWidget(code)
        card.body.addLayout(head)
        d = label(desc, "muted")
        d.setStyleSheet("font-size: 12px;")
        card.body.addWidget(d)

        row = QHBoxLayout()
        row.setSpacing(8)
        edit = QLineEdit(default_args)
        edit.setMinimumHeight(32)
        edit.setCursorPosition(0)
        self.edits[cmd] = edit
        row.addWidget(edit, 1)
        btn = make_button("运行", "secondary", 32, "play")
        btn.clicked.connect(lambda: self.run_cmd(cmd))
        row.addWidget(btn)
        card.body.addLayout(row)
        return card

    def _tool_card(self) -> Card:
        card = Card(spacing=8)
        head = QHBoxLayout()
        head.setSpacing(10)
        icon_box = QLabel()
        icon_box.setFixedSize(34, 34)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_box.setStyleSheet("background: rgba(155,124,255,0.12); border-radius: 10px;")
        icon_box.setPixmap(render_icon("sliders", "#B9A3FF", 18))
        head.addWidget(icon_box)
        head.addWidget(label("数据集工具", "h2"))
        head.addStretch(1)
        card.body.addLayout(head)
        d = label("删除 episode、合并、改 fps——走原来的交互菜单。", "muted")
        d.setStyleSheet("font-size: 12px;")
        card.body.addWidget(d)
        btn = make_button("打开工具菜单", "secondary", 32, "terminal")
        btn.clicked.connect(self.open_tools)
        card.body.addWidget(btn, 0, Qt.AlignmentFlag.AlignRight)
        return card

    def run_cmd(self, cmd: str):
        exe = lerobot_exe(cmd, self.app.env)
        if not exe:
            self.app.toast(f"环境里没有 {cmd}，先安装")
            return
        args_text = self.edits[cmd].text().strip()
        args = split_args(args_text)
        self.app.run_command([str(exe), *args], cmd, interactive=True, clear=True)

    def open_tools(self):
        self.app.run_command(
            ps_script("lerobot-menu.ps1", "v"), "数据集工具", interactive=True, clear=True
        )


# ---------------------------------------------------------------- 高级
class AdvancedPage(ScrollPage):
    key = "advanced"

    def __init__(self, app):
        super().__init__()
        self.app = app
        s = app.settings

        header = PageHeader(
            "高级选项", "玻璃强度、窗口透明度、动画、终端字号，以及网络代理和维护入口。"
        )
        self.btn_save = make_button("保存并应用", "primary", 36, "check")
        self.btn_save.clicked.connect(self.save)
        header.actions.addWidget(self.btn_save)
        self.add(header)

        card = Card(spacing=8)
        card.body.addWidget(label("界面", "SectionTitle"))

        self.sl_intensity = QSlider(Qt.Orientation.Horizontal)
        self.sl_intensity.setRange(40, 160)
        self.sl_intensity.setValue(int(s.glass_intensity * 100))
        self.lb_intensity = label(f"{self.sl_intensity.value()}%", "muted")
        self.lb_intensity.setFixedWidth(48)
        self.sl_intensity.valueChanged.connect(
            lambda v: self.lb_intensity.setText(f"{v}%")
        )
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.sl_intensity, 1)
        row.addWidget(self.lb_intensity)
        card.body.addWidget(
            self._row("玻璃浓度", "光斑 / 反光带 / 噪点的整体强度，100% 为默认。", row, 340)
        )

        self.sl_alpha = QSlider(Qt.Orientation.Horizontal)
        self.sl_alpha.setRange(0, 40)
        self.sl_alpha.setValue(s.window_transparency)
        self.lb_alpha = label(str(self.sl_alpha.value()), "muted")
        self.lb_alpha.setFixedWidth(48)
        self.sl_alpha.valueChanged.connect(lambda v: self.lb_alpha.setText(str(v)))
        row2 = QHBoxLayout()
        row2.setSpacing(10)
        row2.addWidget(self.sl_alpha, 1)
        row2.addWidget(self.lb_alpha)
        card.body.addWidget(
            self._row("窗口透明度", "0 最实、40 最透（亚克力 tint 浓度）。", row2, 340)
        )

        self.cb_anim = QCheckBox("启用按钮回弹 / 滑块滑动动画")
        self.cb_anim.setChecked(s.animations)
        card.body.addWidget(
            self._row("动画", "关掉后按钮和分段选择器瞬时切换，省一点 CPU。", self.cb_anim)
        )

        self.sp_font = QSpinBox()
        self.sp_font.setRange(9, 16)
        self.sp_font.setValue(s.terminal_font)
        self.sp_font.setFixedWidth(90)
        card.body.addWidget(self._row("终端字号", "终端里的等宽字体大小（9-16）。", self.sp_font))
        self.add(card)

        card2 = Card(spacing=8)
        card2.body.addWidget(label("网络", "SectionTitle"))
        self.ed_endpoint = QLineEdit(s.hf_endpoint)
        self.ed_endpoint.setPlaceholderText("https://hf-mirror.com")
        card2.body.addWidget(
            self._row(
                "HF 端点", "留空跟随「HuggingFace 镜像」开关；填了就覆盖。", self.ed_endpoint, 380
            )
        )
        self.ed_proxy = QLineEdit(s.http_proxy)
        self.ed_proxy.setPlaceholderText("http://127.0.0.1:7897")
        card2.body.addWidget(
            self._row(
                "HTTP 代理", "注入所有子进程的 HTTP(S)_PROXY，留空则用系统代理。", self.ed_proxy, 380
            )
        )
        self.add(card2)

        card3 = Card(spacing=8)
        card3.body.addWidget(label("维护", "SectionTitle"))
        row3 = QHBoxLayout()
        row3.setSpacing(10)
        b_open = make_button("打开配置目录", "secondary", 32, "folder")
        b_reset = make_button("重置界面设置", "danger", 32, "refresh")
        row3.addWidget(b_open)
        row3.addWidget(b_reset)
        row3.addStretch(1)
        b_open.clicked.connect(self.open_config)
        b_reset.clicked.connect(self.reset)
        card3.body.addLayout(row3)
        card3.body.addWidget(label("配置保存在 app/settings.json；诊断信息可在设置页复制。", "muted"))
        self.add(card3)

    def _row(self, title: str, desc: str, control, width: int | None = None) -> QWidget:
        from widgets import KeyValueRow

        if isinstance(control, QHBoxLayout):
            wrap = QWidget()
            wrap.setLayout(control)
            control = wrap
        return KeyValueRow(title, desc, control, control_width=width)

    def open_config(self):
        from core import open_in_explorer

        open_in_explorer(self.app.settings.PATH.parent)

    def save(self):
        s = self.app.settings
        s.glass_intensity = self.sl_intensity.value() / 100
        s.window_transparency = self.sl_alpha.value()
        s.animations = self.cb_anim.isChecked()
        s.terminal_font = self.sp_font.value()
        s.hf_endpoint = self.ed_endpoint.text()
        s.http_proxy = self.ed_proxy.text()
        from core import set_env_options

        set_env_options(s.hf_endpoint, s.http_proxy)
        self.app.apply_theme(s.theme)
        self.app.toast("高级设置已保存")

    def reset(self):
        s = self.app.settings
        self.sl_intensity.setValue(100)
        self.sl_alpha.setValue(12)
        self.cb_anim.setChecked(True)
        self.sp_font.setValue(11)
        self.ed_endpoint.setText("")
        self.ed_proxy.setText("")
        s.hf_endpoint = ""
        s.http_proxy = ""
        self.save()


# ---------------------------------------------------------------- 设置
class SettingsPage(ScrollPage):
    key = "settings"

    def on_theme(self, mode: str):
        """外部（--theme 参数/保存后）切换主题时，让三段按钮跟着走。"""
        mapping = {
            "dark": self.btn_dark,
            "light": self.btn_light,
            "glass": self.btn_glass,
            "glass_light": self.btn_glass_light,
        }
        btn = mapping.get(mode)
        if btn is not None:
            if not btn.isChecked():
                btn.setChecked(True)
            painter = getattr(btn, "_seg_paint", None)
            if painter is not None:
                painter()

    def __init__(self, app):
        super().__init__()
        self.app = app
        s = app.settings

        header = PageHeader("设置", "改完点保存；主题立即生效，环境信息会自动刷新。")
        self.btn_save = make_button("保存", "primary", 36, "check")
        self.btn_save.clicked.connect(self.save)
        header.add_action(self.btn_save)
        self.add(header)
        card = Card(spacing=6)
        card.body.addWidget(label("常规", "SectionTitle"))
        self.env_edit = QLineEdit(s.env_name)
        card.body.addWidget(
            self._row("环境名", "conda 环境的名字，和安装页保持一致。", self.env_edit, 320)
        )

        repo_row = QWidget()
        rl = QHBoxLayout(repo_row)
        rl.setContentsMargins(0, 0, 0, 0)
        self.repo_edit = QLineEdit(str(s.repo_dir))
        self.repo_edit.setCursorPosition(0)
        btn = make_button("浏览", "ghost", 30)
        btn.clicked.connect(self.pick_repo)
        rl.addWidget(self.repo_edit, 1)
        rl.addWidget(btn)
        card.body.addWidget(
            self._row("仓库目录", "install-lerobot.ps1 等脚本所在目录。", repo_row, 380)
        )

        theme_modes = ["dark", "light", "glass", "glass_light"]
        theme_index = theme_modes.index(s.theme) if s.theme in theme_modes else 0
        (
            self.btn_dark,
            self.btn_light,
            self.btn_glass,
            self.btn_glass_light,
            theme_box,
        ) = segmented("深色", "浅色", "深色玻璃", "浅色玻璃", checked=theme_index, app=self.app)
        card.body.addWidget(
            self._row(
                "主题",
                "深色 / 浅色是纯色；两种玻璃主题有渐变背景、流动光斑和半透明卡片。",
                theme_box,
                340,
            )
        )

        self.mirror_cb = QCheckBox("使用 hf-mirror.com")
        self.mirror_cb.setChecked(s.hf_mirror)
        card.body.addWidget(
            self._row("HuggingFace 镜像", "下载模型/数据集走国内镜像。", self.mirror_cb)
        )

        modes = ["inapp", "open", "copy"]
        checked = modes.index(s.link_mode) if s.link_mode in modes else 0
        self.link_inapp, self.link_open, self.link_copy, link_box = segmented(
            "应用内打开", "直接打开", "仅复制", checked=checked, app=self.app
        )
        card.body.addWidget(
            self._row(
                "链接打开方式",
                "应用内打开不依赖外部浏览器；直接打开交给系统浏览器；"
                "浏览器以管理员运行时选「仅复制」。",
                link_box,
                280,
            )
        )
        self.add(card)

        card2 = Card(spacing=6)
        card2.body.addWidget(label("维护", "SectionTitle"))
        row = QHBoxLayout()
        row.setSpacing(10)
        b1 = make_button("打开配置目录", "secondary", 32, "folder")
        b1.clicked.connect(lambda: open_in_explorer(Path.home() / ".config" / "lerobot"))
        b2 = make_button("打开仓库", "secondary", 32, "folder")
        b2.clicked.connect(lambda: open_in_explorer(Path(self.repo_edit.text())))
        b3 = make_button("复制诊断信息", "secondary", 32, "copy")
        b3.clicked.connect(self.copy_diag)
        for b in (b1, b2, b3):
            row.addWidget(b)
        row.addStretch(1)
        card2.body.addLayout(row)
        card2.body.addWidget(
            label("诊断信息包含环境路径、版本和串口，反馈问题时贴这个就够了。", "muted")
        )
        self.add(card2)
        self.col.addStretch(1)

    def _row(self, title: str, desc: str, control: QWidget, width: int | None = None) -> QWidget:
        from widgets import KeyValueRow

        return KeyValueRow(title, desc, control, control_width=width)

    def pick_repo(self):
        d = QFileDialog.getExistingDirectory(self, "选择仓库目录", self.repo_edit.text())
        if d:
            self.repo_edit.setText(d)

    def save(self):
        s = self.app.settings
        s.env_name = self.env_edit.text().strip() or "lerobot"
        s.repo_dir = Path(self.repo_edit.text().strip() or s.repo_dir)
        if self.btn_glass_light.isChecked():
            s.theme = "glass_light"
        elif self.btn_glass.isChecked():
            s.theme = "glass"
        elif self.btn_light.isChecked():
            s.theme = "light"
        else:
            s.theme = "dark"
        s.hf_mirror = self.mirror_cb.isChecked()
        s.link_mode = (
            "inapp"
            if self.link_inapp.isChecked()
            else ("open" if self.link_open.isChecked() else "copy")
        )
        self.app.apply_theme(s.theme)
        self.app.refresh_env()
        self.app.toast("设置已保存")

    def copy_diag(self):
        info = self.app.env
        text = (
            f"env={info.name}\nprefix={info.prefix}\npython={info.python_version}\n"
            f"lerobot={info.lerobot_version}\ntorch={info.torch_version}\ncuda={info.cuda}\n"
            f"gpu={info.gpu}\nports={','.join(info.ports)}"
        )
        from widgets import copy_to_clipboard

        copy_to_clipboard(text)
        self.app.toast("诊断信息已复制")


# ---------------------------------------------------------------- 关于
class AboutPage(ScrollPage):
    key = "about"

    def __init__(self, app):
        super().__init__()
        self.app = app
        hero = Card(spacing=12)
        row = QHBoxLayout()
        row.setSpacing(16)
        from widgets import BrandMark

        mark = BrandMark(56)
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(4)
        t = QLabel("LeRobot 工具箱")
        t.setStyleSheet("font-size: 20px; font-weight: 700;")
        col.addWidget(t)
        sub = label("Windows 图形界面 · PySide6 / Qt 6", "muted")
        col.addWidget(sub)
        col.addSpacing(6)
        desc = label(
            "把安装、自检、标定、录制、训练、推理收进一个窗口。"
            "底层仍然调用仓库里的 install-lerobot.ps1 / test-lerobot.ps1 和 lerobot-* 命令，"
            "GUI 只是换了个入口，没有重写逻辑。",
            "body",
        )
        desc.setStyleSheet("font-size: 12px;")
        col.addWidget(desc)
        row.addLayout(col, 1)
        hero.body.addLayout(row)
        self.add(hero)

        self.add(label("链接与文档", "SectionTitle"))
        for icon_name, title, subtitle, url in [
            (
                "layers",
                "GitHub 仓库",
                "github.com/wjh-ux/lerobot-win-toolkit",
                "https://github.com/wjh-ux/lerobot-win-toolkit",
            ),
            (
                "info",
                "LeRobot 官方文档",
                "huggingface.co/docs/lerobot",
                "https://huggingface.co/docs/lerobot",
            ),
            (
                "cpu",
                "RK3588 部署指南",
                "docs/rk3588.md · CPU / GPU / NPU",
                "https://github.com/wjh-ux/lerobot-win-toolkit/blob/main/docs/rk3588.md",
            ),
            (
                "terminal",
                "PySide6 文档",
                "doc.qt.io/qtforpython-6",
                "https://doc.qt.io/qtforpython-6/",
            ),
        ]:
            link = LinkRow(icon_name, title, subtitle)
            link.clicked.connect(lambda u=url: self._open(u))
            self.add(link)

        info = Card(spacing=6)
        info.body.addWidget(label("版本", "h2"))
        info.body.addWidget(label("GUI 0.1.0 · 2026-11 · 与 v1.7.0 仓库配套", "body"))
        info.body.addWidget(
            label("提示：界面上的命令都会真实执行，训练/录制前先确认串口号和数据集名。", "muted")
        )
        self.add(info)
        self.col.addStretch(1)

    def _open(self, url: str):
        from widgets import copy_to_clipboard

        # 先复制：不管浏览器开没开、是不是被最小化，用户手上都有一条可用的链接
        copy_to_clipboard(url)
        mode = self.app.settings.link_mode
        if mode == "copy":
            self.app.toast("链接已复制，粘贴到浏览器打开")
            return
        if mode == "inapp":
            try:
                from browser import open_in_app
            except Exception:
                open_in_app = None  # type: ignore[assignment]
            if open_in_app is not None:
                win = open_in_app(url, self.window())
                if win is not None:
                    self.app._browser_win = win  # 持有引用，别被 GC 掉
                    return
            # 没装 QtWebEngine：退回外部浏览器
        status = open_url(url)
        if status == "copied":
            self.app.toast("已复制链接：本程序以管理员运行，直接开浏览器会弹权限冲突")
        elif status == "opened":
            from PySide6.QtCore import QTimer

            QTimer.singleShot(2500, self._after_open)
            self.app.toast("已发送到浏览器；没看到就去任务栏找，链接也已复制")
        else:
            self.app.toast("打开失败，链接已复制到剪贴板")

    def _after_open(self):
        if browser_dialog_present():
            self.app.toast("浏览器提示权限冲突：点『是』重启浏览器，只需一次")
        else:
            activate_browser()
