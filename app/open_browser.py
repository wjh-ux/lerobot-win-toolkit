"""用默认浏览器打开一个 URL —— 独立脚本，GUI 和命令行都用它。

顺序：cmd start（生成临时 .cmd，避免引号问题）→ 独立 PowerShell Start-Process →
os.startfile。每一步都写 app/open-url.log。

注意：如果 Edge/Chrome 本身是以管理员权限运行的，Windows 会弹
「现有实例正在以提升的权限运行」的小对话框，点『是』重启浏览器一次即可。
脚本不替用户点这个框（点错会关掉用户的浏览器），GUI 会在检测到它时给出提示。

用法：
    python app/open_browser.py "https://github.com/wjh-ux/lerobot-win-toolkit"
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / "open-url.log"
CREATE_NO_WINDOW = 0x08000000


def log(msg: str) -> None:
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass


def try_cmd_start(url: str) -> bool:
    bat = HERE / "_open_tmp.cmd"
    try:
        bat.write_text(
            '@echo off\r\nstart "" "' + url + '"\r\n', encoding="ascii", errors="replace"
        )
        rc = subprocess.call(["cmd", "/c", str(bat)], timeout=20, creationflags=CREATE_NO_WINDOW)
        log(f"cmd start rc={rc}")
        return rc == 0
    except Exception as e:
        log(f"cmd start failed: {e}")
        return False


def try_powershell(url: str) -> bool:
    try:
        rc = subprocess.call(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", f"Start-Process '{url}'"],
            timeout=25,
            creationflags=CREATE_NO_WINDOW,
        )
        log(f"powershell rc={rc}")
        return rc == 0
    except Exception as e:
        log(f"powershell failed: {e}")
        return False


def try_startfile(url: str) -> bool:
    try:
        os.startfile(url)  # noqa: S606
        log("startfile ok")
        return True
    except Exception as e:
        log(f"startfile failed: {e}")
        return False


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else ""
    if not url:
        log("no url given")
        return 2
    log(f"open {url}")
    for fn in (try_cmd_start, try_powershell, try_startfile):
        if fn(url):
            log(f"ok via {fn.__name__}")
            return 0
    log("all methods failed")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
