"""非 UI 的核心：环境探测、命令构造、进程执行、结果解析。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QThread, Signal

ROOT = Path(__file__).resolve().parent.parent  # 仓库根目录（脚本所在处）
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


# ---------------------------------------------------------------- 设置
class Settings:
    """偏好设置存 app/settings.json。

    不用 QSettings：在某些受限环境（沙盒/只读注册表）里 QSettings 写入会静默失败，
    读回来还是默认值，表现就是「点了保存，主题没变」。
    """

    PATH = Path(__file__).resolve().parent / "settings.json"

    def __init__(self):
        self._data: dict = {}
        try:
            if self.PATH.exists():
                self._data = json.loads(self.PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            self._data = {}

    def get(self, key: str, default=None):
        return self._data.get(key, default)

    def set(self, key: str, value):
        self._data[key] = value
        try:
            self.PATH.write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except Exception:
            pass

    def get_bool(self, key: str, default: bool) -> bool:
        v = self._data.get(key, default)
        if isinstance(v, bool):
            return v
        return str(v).lower() in ("1", "true", "yes", "on")

    @property
    def env_name(self) -> str:
        return self.get("env_name", "lerobot")

    @env_name.setter
    def env_name(self, v: str):
        self.set("env_name", v)

    @property
    def repo_dir(self) -> Path:
        return Path(self.get("repo_dir", str(ROOT)))

    @repo_dir.setter
    def repo_dir(self, v: Path):
        self.set("repo_dir", str(v))

    @property
    def theme(self) -> str:
        return self.get("theme", "dark")

    @theme.setter
    def theme(self, v: str):
        self.set("theme", v)

    @property
    def hf_mirror(self) -> bool:
        return self.get_bool("hf_mirror", True)

    @hf_mirror.setter
    def hf_mirror(self, v: bool):
        self.set("hf_mirror", v)

    @property
    def link_mode(self) -> str:
        """inapp = 应用内窗口；open = 外部浏览器；copy = 只复制链接。"""
        return self.get("link_mode", "open")

    @link_mode.setter
    def link_mode(self, v: str):
        self.set("link_mode", v)

    # ---- 高级选项
    @property
    def glass_intensity(self) -> float:
        try:
            return max(0.3, min(1.8, float(self.get("glass_intensity", 1.0))))
        except Exception:
            return 1.0

    @glass_intensity.setter
    def glass_intensity(self, v: float):
        self.set("glass_intensity", round(float(v), 2))

    @property
    def window_transparency(self) -> int:
        """0-40：越大越透（亚克力 tint 越淡）。"""
        try:
            return max(0, min(40, int(self.get("window_transparency", 12))))
        except Exception:
            return 12

    @window_transparency.setter
    def window_transparency(self, v: int):
        self.set("window_transparency", int(v))

    @property
    def animations(self) -> bool:
        return bool(self.get("animations", True))

    @animations.setter
    def animations(self, v: bool):
        self.set("animations", bool(v))

    @property
    def terminal_font(self) -> int:
        try:
            return max(9, min(16, int(self.get("terminal_font", 11))))
        except Exception:
            return 11

    @terminal_font.setter
    def terminal_font(self, v: int):
        self.set("terminal_font", int(v))

    @property
    def hf_endpoint(self) -> str:
        return str(self.get("hf_endpoint", ""))

    @hf_endpoint.setter
    def hf_endpoint(self, v: str):
        self.set("hf_endpoint", str(v).strip())

    @property
    def http_proxy(self) -> str:
        return str(self.get("http_proxy", ""))

    @http_proxy.setter
    def http_proxy(self, v: str):
        self.set("http_proxy", str(v).strip())


# ---------------------------------------------------------------- 环境
@dataclass
class EnvInfo:
    name: str = "lerobot"
    prefix: Path | None = None
    python: Path | None = None
    scripts: Path | None = None
    python_version: str = ""
    lerobot_version: str = ""
    torch_version: str = ""
    cuda: bool = False
    gpu: str = ""
    ports: list[str] = field(default_factory=list)

    @property
    def installed(self) -> bool:
        return bool(self.prefix and self.python and self.python.exists() and self.lerobot_version)

    @property
    def env_ready(self) -> bool:
        return bool(self.prefix and self.python and self.python.exists())


def _run_capture(args: list[str], timeout: int = 15) -> str:
    try:
        if args and args[0].lower().endswith(".bat"):
            args = ["cmd", "/c", *args]
        out = subprocess.run(
            args,
            capture_output=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
        raw = out.stdout or b""
        for enc in ("utf-8", "gbk", "cp936"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "replace")
    except Exception:
        return ""


def find_conda() -> Path | None:
    home = Path.home()
    # 先找 .exe：.bat 走 subprocess 需要 cmd /c，能不用就不用
    cands: list[str] = []
    for base in ("miniforge3", "miniconda3", "anaconda3"):
        cands += [
            str(home / base / "Scripts" / "conda.exe"),
            str(home / base / "condabin" / "conda.bat"),
        ]
    found = shutil.which("conda")
    if found:
        cands.append(found)
    exe_first = [c for c in cands if str(c).lower().endswith(".exe")]
    others = [c for c in cands if not str(c).lower().endswith(".exe")]
    for c in exe_first + others:
        if c and Path(c).exists():
            return Path(c)
    return None


def env_prefix_for(name: str) -> Path | None:
    home = Path.home()
    for base in ("miniforge3", "miniconda3", "anaconda3"):
        p = home / base / "envs" / name
        if (p / "python.exe").exists():
            return p
    conda = find_conda()
    if conda:
        raw = _run_capture([str(conda), "env", "list", "--json"], timeout=20)
        try:
            start = raw.find("{")
            data = json.loads(raw[start:]) if start >= 0 else {}
        except Exception:
            data = {}
        for p in data.get("envs", []):
            path = Path(p)
            if path.name == name and (path / "python.exe").exists():
                return path
    return None


def probe_env(name: str) -> EnvInfo:
    info = EnvInfo(name=name)
    # 串口/显卡和 conda 环境无关，先查，界面早点有东西显示
    info.gpu = detect_gpu()
    info.ports = list_serial_ports()
    prefix = env_prefix_for(name)
    if not prefix:
        return info
    info.prefix = prefix
    info.python = prefix / "python.exe"
    info.scripts = prefix / "Scripts"
    code = (
        "import json,sys;"
        "d={'python':sys.version.split()[0],'torch':None,'lerobot':None,'cuda':False};"
        "\ntry:\n import torch;d['torch']=torch.__version__;d['cuda']=bool(torch.cuda.is_available())\nexcept Exception:pass\n"
        "try:\n import lerobot;d['lerobot']=lerobot.__version__\nexcept Exception:pass\n"
        "print(json.dumps(d))"
    )
    raw = _run_capture([str(info.python), "-c", code], timeout=40)
    try:
        start = raw.find("{")
        data = json.loads(raw[start:]) if start >= 0 else {}
    except Exception:
        data = {}
    info.python_version = data.get("python", "")
    info.torch_version = data.get("torch") or ""
    info.lerobot_version = data.get("lerobot") or ""
    info.cuda = bool(data.get("cuda"))
    return info


def detect_gpu() -> str:
    if not shutil.which("nvidia-smi"):
        return ""
    raw = _run_capture(
        ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], timeout=12
    ).strip()
    return raw.splitlines()[0].strip() if raw else ""


def list_serial_ports() -> list[str]:
    raw = _run_capture(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "[System.IO.Ports.SerialPort]::GetPortNames() -join ','",
        ],
        timeout=15,
    ).strip()
    return [p.strip() for p in raw.split(",") if p.strip()]


# ---------------------------------------------------------------- 命令构造
def ps_script(script: str, *args: str) -> list[str]:
    """把仓库里的 .ps1 包成一条可执行命令。"""
    path = Path(script)
    if not path.is_absolute():
        path = ROOT / script
    return [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(path),
        *args,
    ]


def lerobot_exe(cmd: str, env: EnvInfo) -> Path | None:
    if not env.scripts:
        return None
    exe = env.scripts / f"{cmd}.exe"
    return exe if exe.exists() else None


_ENV_OPTIONS = {"endpoint": "", "proxy": ""}


def set_env_options(endpoint: str = "", proxy: str = "") -> None:
    """高级选项里的 HF 端点 / 代理，统一注入所有子进程。"""
    _ENV_OPTIONS["endpoint"] = (endpoint or "").strip()
    _ENV_OPTIONS["proxy"] = (proxy or "").strip()


def child_env(hf_mirror: bool = True) -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    endpoint = _ENV_OPTIONS.get("endpoint", "")
    if endpoint:
        env["HF_ENDPOINT"] = endpoint
    elif hf_mirror:
        env["HF_ENDPOINT"] = "https://hf-mirror.com"
    proxy = _ENV_OPTIONS.get("proxy", "")
    if proxy:
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            env[key] = proxy
    env.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    return env


# ---------------------------------------------------------------- 进程执行
class Runner(QObject):
    line = Signal(str)
    finished = Signal(int)
    started = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(self._error)
        self._buf = b""
        self.busy = False
        self.argv: list[str] = []

    @property
    def pid(self) -> int:
        try:
            return int(self.proc.processId())
        except Exception:
            return 0

    def start(self, argv: list[str], cwd: str | None = None, env: dict | None = None) -> bool:
        if self.busy:
            return False
        if not argv:
            return False
        self.argv = argv
        self._buf = b""
        self.busy = True
        self.proc.setWorkingDirectory(cwd or str(ROOT))
        if env:
            from PySide6.QtCore import QProcessEnvironment

            qenv = QProcessEnvironment()
            for k, v in env.items():
                qenv.insert(k, v)
            self.proc.setProcessEnvironment(qenv)
        self.started.emit()
        self.proc.start(argv[0], argv[1:])
        return True

    def write(self, text: str):
        if self.busy:
            self.proc.write((text + "\n").encode("utf-8", "replace"))

    def stop(self):
        if not self.busy:
            return
        self.proc.terminate()
        if not self.proc.waitForFinished(1500):
            self.proc.kill()

    def _read(self):
        chunk = bytes(self.proc.readAllStandardOutput())
        if not chunk:
            return
        self._buf += chunk
        while b"\n" in self._buf:
            raw, self._buf = self._buf.split(b"\n", 1)
            self.line.emit(decode_bytes(raw).rstrip("\r"))

    def _finished(self, code: int, _status):
        if self._buf:
            self.line.emit(decode_bytes(self._buf).rstrip("\r"))
            self._buf = b""
        self.busy = False
        self.finished.emit(int(code))

    def _error(self, err):
        if err == QProcess.ProcessError.FailedToStart:
            self.busy = False
            self.line.emit(f"[无法启动] {self.argv[0] if self.argv else ''}")
            self.finished.emit(-1)


def decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8", "gbk", "cp936"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


# ---------------------------------------------------------------- 解析
STEP_RE = re.compile(r"第\s*(\d+)\s*/\s*(\d+)\s*步")
STATUS_RE = re.compile(r"\[(PASS|WARN|FAIL|SKIP| OK )\]", re.IGNORECASE)


def parse_step(line: str) -> tuple[int, int] | None:
    m = STEP_RE.search(line)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def extract_json_payload(text: str):
    """从混着日志的输出里挖出最后一个 JSON 数组/对象。"""
    decoder = json.JSONDecoder()
    best = None
    for m in re.finditer(r"[\[{]", text):
        try:
            obj, _ = decoder.raw_decode(text[m.start():])
        except Exception:
            continue
        if isinstance(obj, list) and obj and isinstance(obj[0], dict) and "Status" in obj[0]:
            best = obj
        elif isinstance(obj, dict) and "Status" in obj:
            # ConvertTo-Json 遇到单个结果时会退化成对象，不是数组
            best = [obj]
        elif isinstance(obj, dict) and ("pass" in obj or "checks" in obj):
            best = obj
    return best


# ---------------------------------------------------------------- 后台探测
class ProbeThread(QThread):
    done = Signal(object)

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.name = name

    def run(self):
        try:
            self.done.emit(probe_env(self.name))
        except Exception:
            self.done.emit(EnvInfo(name=self.name))


def activate_browser() -> bool:
    """把已打开的 Chrome/Edge 窗口还原到前台。"""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found: list[int] = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            name = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, name, 128)
            if name.value == "Chrome_WidgetWin_1":
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                if (rect.right - rect.left) >= 600 and (rect.bottom - rect.top) >= 300:
                    found.append(int(hwnd))
            return True

        user32.EnumWindows(proto(callback), 0)
        for hwnd in found:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            return True
    except Exception:
        pass
    return False


def browser_dialog_present() -> bool:
    """是否出现了「浏览器以提升权限运行」的小对话框。"""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found = {"v": False}
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            name = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, name, 128)
            if name.value != "Chrome_WidgetWin_1":
                return True
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            if (rect.right - rect.left) < 600 and (rect.bottom - rect.top) < 300:
                found["v"] = True
                return False
            return True

        user32.EnumWindows(proto(callback), 0)
        return found["v"]
    except Exception:
        return False


def open_in_explorer(path: Path):
    try:
        if path.exists():
            if os.name == "nt":
                os.startfile(str(path))  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


def is_elevated() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def open_url(url: str) -> str:
    """打开网页，返回 "opened" / "copied" / "failed"。

    优先用 `cmd /c start`：它和 os.startfile 都走 ShellExecute，但在
    「浏览器已运行 / 最小化」的机器上，start 更稳，能看到窗口被拉起来。
    还可以用仓库根目录的 open-url.cmd 手动打开。
    """
    if os.name == "nt" and is_elevated():
        try:
            from PySide6.QtGui import QGuiApplication

            QGuiApplication.clipboard().setText(url)
            return "copied"
        except Exception:
            pass

    if os.name == "nt":
        # 交给独立脚本：它会把 cmd start / startfile / powershell 都试一遍，
        # 并写 app/open-url.log，出问题时能直接看到是哪一步失败。
        script = Path(__file__).resolve().parent / "open_browser.py"
        if script.exists():
            try:
                subprocess.Popen(
                    [sys.executable, str(script), url],
                    creationflags=CREATE_NO_WINDOW,
                    close_fds=True,
                )
                return "opened"
            except Exception:
                pass

        try:
            subprocess.Popen(
                ["cmd", "/c", "start", "", url],
                creationflags=CREATE_NO_WINDOW,
            )
            return "opened"
        except Exception:
            pass

        script = Path(__file__).resolve().parent.parent / "open-url.cmd"
        if script.exists():
            try:
                subprocess.Popen(
                    ["cmd", "/c", str(script), url],
                    creationflags=CREATE_NO_WINDOW,
                )
                return "opened"
            except Exception:
                pass

        try:
            os.startfile(url)  # noqa: S606
            return "opened"
        except Exception:
            pass

    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        if QDesktopServices.openUrl(QUrl(url)):
            return "opened"
    except Exception:
        pass
    return "failed"
