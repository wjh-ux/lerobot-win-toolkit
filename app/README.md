# LeRobot 工具箱 · Windows 图形界面

一个 PySide6（Qt 6）写的桌面应用，把安装、自检、标定、录制、训练、推理收进一个窗口。
**它不重写业务逻辑**：所有动作仍然调用仓库根目录的 `install-lerobot.ps1`、
`test-lerobot.ps1` 和 `lerobot-*.exe`，GUI 负责表单、进度、结果展示和好看的输出。

![概览](screenshots/overview.png)

![设置（浅色主题）](screenshots/settings-light.png)

![关于](screenshots/about.png)

## 启动

```bat
lerobot-gui.bat
```

第一次运行会自动创建 `app\.venv` 并安装 PySide6（阿里云 → 清华 → 官方，逐个降级），
之后双击秒开。也可以直接：

```powershell
powershell -ExecutionPolicy Bypass -File .\app\run-gui.ps1
powershell -ExecutionPolicy Bypass -File .\app\run-gui.ps1 --page=install   # 直接打开某页
powershell -ExecutionPolicy Bypass -File .\app\run-gui.ps1 -Check           # 只检查依赖
```

## 界面

| 页面 | 能做什么 |
|---|---|
| 概览 | 环境 / Python / PyTorch / 串口四张状态卡，六个快捷入口，串口与相机速查 |
| 安装环境 | 环境名、Python 版本、Extras、安装目录、HF 镜像、DryRun；进度条跟着安装脚本的「第 n/9 步」走 |
| 自检 | 软件 8 项 / 硬件 3 项，调 `test-lerobot.ps1 -Json` 解析成表格，PASS/WARN/FAIL 计数 |
| 机械臂 | 找串口 → 设 ID → 标定 → 相机检测，四步卡片；校准文件可打开/删除 |
| 数据与训练 | 遥操作、录制、回放、训练、推理，每条命令的参数都可以直接改 |
| 终端 | 内嵌 PowerShell（ConPTY）：真终端，颜色/提示符/需要回车的交互命令都能用；自动带上 LeRobot 环境的 PATH |
| 设置 | 环境名、仓库目录、深色/浅色主题、HF 镜像、链接打开方式；诊断信息一键复制 |

链接打开方式有三档：**直接打开**（默认，走系统浏览器）、**应用内打开**（QtWebEngine
窗口，不依赖外部浏览器；需要 `PySide6-WebEngine`）、**仅复制**（浏览器以管理员运行、
点链接弹权限框时用）。仓库根目录的 `open-url.cmd` 也可以单独调用：
`open-url.cmd "https://..."`。
| 关于 | 版本、链接、说明 |

底部是实时日志：命令、stdout/stderr、退出码都在这里，支持停止、清空、复制、收起；
跑 `lerobot-find-port` 这类需要回车的命令时，输入框可以直接把内容送进进程 stdin。

## 结构

```
app/
  main.py       入口 + 主窗口（侧栏、页面栈、日志分栏）
  pages.py      七个页面
  widgets.py    卡片 / 导航 / 状态胶囊 / 动作块 / 日志面板
  theme.py      颜色令牌、QSS、SVG 线性图标、深色标题栏
  core.py       环境探测、命令构造、QProcess 执行、结果解析
  run-gui.ps1   建 venv + 装 PySide6 + 启动
  requirements.txt
```

- 主题：深色 / 浅色 / 深色玻璃 / 浅色玻璃。玻璃主题有缓慢流动的光斑背景
  （AuroraRoot 自绘）、半透明卡片和顶部高光；设置页切换即时生效，标题栏跟着变。
- 图标：内置 Feather 风格 SVG 路径，按主题色实时渲染，不依赖图片资源。
- 线程：环境探测在 `QThread` 里跑（torch import 要几秒），UI 不卡。
- 编码：子进程输出按 UTF-8 → GBK → CP936 依次尝试解码，中文 Windows 不乱码。

## 已知限制

- 只支持 Windows（PowerShell 脚本 + `.exe` 入口）；Linux 用 `lerobot-menu.sh`。
- 「数据集工具」直接调 `lerobot-menu.ps1 v`，是交互式菜单，需要在日志输入框里回数字。
- 训练/录制会真实执行，参数写错会真的开始跑；界面上不会二次确认每一步。
- 还没有做 tray、自动更新、多语言。
