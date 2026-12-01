# LeRobot 一键安装工具箱（Windows / Linux / RK3588）

把 [LeRobot](https://github.com/huggingface/lerobot) 从"一堆命令"变成"敲个数字"。

专治国内网络环境下的几个老问题：GitHub 连不上、清华 conda 镜像的索引太大导致超时、
pip 装到一半失败、装完了不知道该敲什么命令、接了机械臂打不开串口。

| 平台 | 状态 |
|---|---|
| **Windows** | 在 Windows Server 2022（无 winget、无 git、无 GPU）上从零跑通全流程 |
| **Linux** | 在 Ubuntu 22.04.5（x86_64，无 GPU）上跑通安装 / 自检 / 面板 / GPU 驱动管理 |
| **RK3588** | 正点原子 ATK-DLRK3588（aarch64）：CPU 训练/控制 + Mali OpenCL + NPU(RKNN) 一条龙；脚本已过 dry-run，真板数据待填（见 [docs/rk3588.md](docs/rk3588.md)） |
| **RK3288** | ❌ 不能跑 LeRobot（32 位 armv7l，PyTorch 没有轮子）：`rk3288-check.sh` 给判定与替代方案，见 [docs/rk3288.md](docs/rk3288.md) |

两个 x86 平台的**菜单按键完全一致**，换系统不用重学；RK3588 上多两个键（`[n]` 三引擎自检、`[k]` NPU 工具）。

> English: [README.en.md](README.en.md)

---

## 最简用法

### Windows：双击 `lerobot.bat`

不用记 `powershell -ExecutionPolicy Bypass -File ...` 这一串，也不用开 PowerShell。

1. 把 4 个文件放进同一个文件夹
2. **双击 `lerobot.bat`**
3. 出菜单，敲数字

也可以在 CMD 里带参数直接跑：

```bat
lerobot.bat            打开菜单
lerobot.bat 4          直接标定（等价于菜单里按 4）
lerobot.bat install    安装环境（等价于 0）
lerobot.bat check      软件自检（等价于 1）
lerobot.bat hw         硬件检查（等价于 w）
```

> `lerobot.bat` 只是把 CMD 转接到 PowerShell，参数原样透传，并且只在**双击**时
> 结束时停住窗口（在 CMD 里调用会自动退出，不会卡住）。

### Windows 图形界面：双击 `lerobot-gui.bat`

不想记命令？`app/` 里是一个 **PySide6（Qt 6）** 桌面应用：概览、安装、自检、机械臂、
数据与训练、设置七个页面，底部是实时日志（停止 / 清空 / 复制 / 输入交互）。

第一次双击会自动创建 `app\.venv` 并安装 PySide6（阿里云 → 清华 → 官方逐个降级），
之后秒开。**前提是系统里有一个 Python 3.10+**（python.org 安装包或 `py` 启动器均可）。
界面只负责表单和展示，安装/自检/标定/录制仍然调仓库里同一批 `.ps1`
和 `lerobot-*.exe`，没有另写一套逻辑。

```
概览     环境 / Python / PyTorch / 串口 四张状态卡 + 六个快捷入口
安装     环境名、Python、Extras、目录、HF 镜像、DryRun，进度跟「第 n/9 步」走
自检     test-lerobot.ps1 -Json 解析成表格，PASS/WARN/FAIL 计数
机械臂   找串口 → 设 ID → 标定 → 相机检测
数据     遥操作 / 录制 / 回放 / 训练 / 推理，参数可直接改
设置     主题（深色/浅色）、环境名、仓库目录、HF 镜像、诊断信息
```

![图形界面](app/screenshots/overview.png)

细节见 **[app/README.md](app/README.md)**。

### Linux：跑 `lerobot-menu.sh`

```bash
chmod +x lerobot-menu.sh install-lerobot.sh test-lerobot.sh
./lerobot-menu.sh          # 打开面板，敲数字或字母
```

也可以跳过菜单直接调脚本：

```bash
./install-lerobot.sh --dry-run    # 只看计划，不装
./install-lerobot.sh              # 安装（自动检测 GPU、镜像降级）
./test-lerobot.sh --hw            # 自检（含串口/相机/标定）
```

### RK3588（正点原子 ATK-DLRK3588）：跑 `install-lerobot-rk3588.sh`

板子是 aarch64，torch 没有 CUDA 版可选，NPU 要单独装运行时，所以用单独的安装脚本
（镜像、conda、Miniforge 全换成 aarch64 地址）：

```bash
chmod +x install-lerobot-rk3588.sh rk3588-check.sh rk3588-env.sh
./install-lerobot-rk3588.sh --dry-run    # 只看计划
./install-lerobot-rk3588.sh              # 装：CPU + NPU 运行时 + OpenCL 核查

source rk3588-env.sh                     # 绑大核 + 线程数 + OpenCL 开关
./rk3588-check.sh                        # 三引擎自检：CPU / GPU / NPU
```

装完菜单会自动切换成 RK3588 版（多 `[n]` 三引擎自检、`[k]` NPU 工具）：

```bash
./lerobot-menu.sh
```

三个引擎的分工先讲清楚，免得装完发现预期不对：

| 引擎 | 用途 | 说明 |
|---|---|---|
| CPU | 控制、训练、数据读写 | A76×4 + A55×4，torch 用 aarch64 CPU 轮子 |
| GPU | OpenCV OpenCL 预处理 | Mali-G610，**PyTorch 用不上**（没有 CUDA/Mali 后端） |
| NPU | RKNN 策略推理 | 6 TOPS，策略要先导 ONNX 再转 RKNN |

完整部署、模型转换、性能与踩坑见 **[docs/rk3588.md](docs/rk3588.md)**。

### RK3288：先跑 `rk3288-check.sh`（本机跑不了）

RK3288 是 32 位 ARM（armv7l），**PyTorch 不发布 armv7l 轮子**，conda-forge 也没有
linux-armv7l 频道，所以 LeRobot 装不上——换镜像源、加 swap 都解决不了。脚本不假装能装：

```bash
chmod +x rk3288-check.sh
./rk3288-check.sh          # 板卡/CPU/Mali/无NPU/可行性，一次说清
./rk3288-check.sh --json /tmp/rk3288.json
```

推荐分工：**PC 跑 LeRobot 并接机械臂，RK3288 当相机/遥操作前端**（gstreamer 推流）；
或者只用板子的 OpenCV + OpenCL 做采集。三条路径与换板建议见
**[docs/rk3288.md](docs/rk3288.md)**。

## 关于管理员权限

**全程不需要管理员权限。** 不是"尽量不用"，而是脚本里根本没有需要提权的操作：

| 可能被误认为要提权的地方 | 实际做法 |
|---|---|
| 装 conda | `InstallationType=JustMe`，装到 `%USERPROFILE%`，不写 `Program Files` |
| 建 conda 环境、装包 | 都在用户目录下 |
| 设 `HF_ENDPOINT` | `SetEnvironmentVariable(..., 'User')`，只写当前用户 |
| 改执行策略 | 不改。只在命令行传 `-ExecutionPolicy Bypass`，不碰系统设置 |
| 注册表 / 服务 / 防火墙 | 完全不涉及 |

实测环境就是一个**未提权**的会话（`IsInRole(Administrator)` = `False`），
Miniconda 静默安装、`conda create`、`pip install torch`、写用户环境变量全部成功。

### 那什么情况会"跑不起来"

下面三种都不是权限问题，但表现很像：

**1. 组策略锁死了执行策略（真正的墙）**

命令行传的 `-ExecutionPolicy Bypass` 会覆盖 `CurrentUser` / `LocalMachine` 级别，
但**覆盖不了** GPO 下发的 `MachinePolicy` / `UserPolicy`。自查：

```powershell
Get-ExecutionPolicy -List
```

如果 `MachinePolicy` 不是 `Undefined`，那就得找 IT。这种情况普通用户无解，
也不是本工具的锅。

**2. 下载的 zip 带有"Internet 标记"**

从网页下载的 zip 解压后，里面的文件会被标记为不受信任，`RemoteSigned` 策略下
PowerShell 会拒绝执行。`lerobot.bat` 会在启动前自动对这些 `.ps1` 执行 `Unblock-File`，
正常情况下你碰不到这个问题。万一还不行，手动解一下：

```powershell
Get-ChildItem .\*.ps1 | Unblock-File
```

**3. SmartScreen 提示"Windows 已保护你的电脑"**

双击下载来的 `.bat` 可能出现这个提示。点 **更多信息 → 仍要运行** 即可，
这不涉及管理员权限，只是 Windows 对陌生可执行文件的提醒。

## 文档

- **[LeRobot 上手笔记](docs/lerobot-notes.md)** —— 从环境搭建到项目架构的原理讲解。
  回答的是脚本背后的"为什么"：Anaconda 与 Miniconda 到底差什么、Python 模块与包的由来、
  `pip install -e` 为什么能让改代码立刻生效、`pyproject.toml` 里每一节是什么意思、
  LeRobot 的 `src/lerobot/` 是怎么组织的、为什么 extras 要把 feetech 单独拆出来。

  卡在某个报错上想弄明白原因时，翻这篇；只想装好跑起来，用下面的菜单就行。

- **[真机验证清单](docs/hardware-verification.md)** —— 接上机械臂后按这个走一遍，
  能验证本工具尚未在硬件上确认的部分（标定、双摄配置、控制频率）。

- **[RK3588 部署指南](docs/rk3588.md)** —— 正点原子 ATK-DLRK3588：三个引擎各跑什么、
  RKNN 三个版本怎么对齐、策略怎么从 PyTorch 走到 NPU、性能实测表与故障排查。

- **[RK3288 兼容性说明](docs/rk3288.md)** —— 为什么 32 位 ARM 跑不了 LeRobot（附证据）、
  板子还能做什么、PC + RK3288 前端的推流命令、换板建议。

- **[TODO.md](TODO.md)** —— 已知限制与待验证项。这里如实记录哪些跑通了、哪些还没在
  真硬件上验证过（真机八步、驱动四项），不含"应该可以"这种话。

## 文件

### Windows

| 文件 | 作用 | 大小 |
|---|---|---|
| `lerobot.bat` | **双击入口**。CMD 转接 PowerShell，参数透传 | 2 KB |
| `lerobot-gui.bat` | **图形界面入口**。双击打开 Qt 窗口（首次自动装 PySide6） | 1 KB |
| `open-url.cmd` | 用默认浏览器打开链接：`open-url.cmd "https://..."`（GUI 也走它） | 1 KB |
| `app/` | PySide6 桌面应用源码：`main.py` / `pages.py` / `widgets.py` / `theme.py` / `core.py` | — |
| `lerobot-menu.ps1` | **真正的入口**。19 项菜单 + 高级选项 + 自由终端 | 39 KB |
| `install-lerobot.ps1` | 安装环境，9 个步骤带进度条 | 45 KB |
| `test-lerobot.ps1` | 自检，软件 8 项 + 硬件 3 项 | 19 KB |

### Linux（Ubuntu / Debian）

| 文件 | 作用 | 大小 |
|---|---|---|
| `lerobot-menu.sh` | **工具箱面板**，与 Windows 版按键一致 | 35 KB |
| `install-lerobot.sh` | 安装环境，镜像降级 + 进度显示 + GPU 自动检测 | 34 KB |
| `test-lerobot.sh` | 自检，软件组 + 硬件组（`--hw`） | 10 KB |

```bash
chmod +x lerobot-menu.sh install-lerobot.sh test-lerobot.sh
./lerobot-menu.sh                   # 打开面板
./install-lerobot.sh --dry-run      # 或直接用安装脚本
./test-lerobot.sh                   # 装完自检
```

### RK3588（aarch64）

| 文件 | 作用 |
|---|---|
| `install-lerobot-rk3588.sh` | 安装：aarch64 CPU 版 torch + librknnrt/rknn-lite2 + ffmpeg + OpenCL 核查 |
| `rk3588-check.sh` | 三引擎自检（CPU/GPU/NPU），`--model` 顺便测 NPU 时延 |
| `rk3588-env.sh` | `source` 后生效：线程数、`lerobot-rk` 绑大核、`rk-soc` / `rk-npu-load` / `rk-temp` |
| `rk3588/export_onnx.py` | 策略 checkpoint → ONNX + `.inputs.json`（归一化统计量） |
| `rk3588/onnx2rknn.py` | ONNX → RKNN，**必须在 x86_64 Linux 上跑** |
| `rk3588/rknn_bench.py` | 板端基准：单核时延、三核吞吐、单张图真推理 |

### RK3288（armv7l）

| 文件 | 作用 |
|---|---|
| `rk3288-check.sh` | 兼容性检查：板卡/CPU/Mali-T764/无 NPU/Python/torch，最后给"不能跑 LeRobot"的判定和替代路径 |
| `docs/rk3288.md` | 三条硬约束的证据、还能做什么、PC + 板子前端的推流命令 |

```bash
./install-lerobot-rk3588.sh --dry-run
./install-lerobot-rk3588.sh
source rk3588-env.sh && ./rk3588-check.sh
```

面板长这样：

```
   环境
    [0] 安装 / 修复环境
    [1] 软件环境自检
    [w] 硬件检查（串口/相机/标定）
    [g] GPU 与 NVIDIA 驱动   ← 装驱动、切换 CPU/CUDA

   机械臂准备（按顺序做一次）
    [2] 查找串口    [3] 设置电机 ID    [4] 标定机械臂    [r] 校准管理
    [s] 安装 / 更新舵机调试工具    [o] 打开舵机调试工具

   日常使用
    [5] 遥操作    [6] 录制    [7] 训练    [8] 推理    [9] 回放

   其他
    [c] 相机检测   [i] 环境详情   [m] HF 镜像   [h] 命令速查   [q] 退出
    [t] 打开 LeRobot 终端      [x] 高级选项（其余 8 个命令）
```

### 按键对照

两个平台同一套键，只有 Windows 没有 `[g]`（NVIDIA 驱动管理只对 Linux 有意义）：

| 键 | 作用 | Windows | Linux |
|---|---|:---:|:---:|
| `0` | 安装 / 修复环境 | ✅ | ✅ |
| `1` | 软件自检 | ✅ | ✅ |
| `w` | 硬件检查 | ✅ | ✅ |
| `g` | GPU 与 NVIDIA 驱动 | — | ✅ |
| `2` | 查找串口 | ✅ | ✅ |
| `3` | 设置电机 ID | ✅ | ✅ |
| `4` | 标定机械臂 | ✅ | ✅ |
| `r` | 校准管理（删除 / 重标定） | ✅ | ✅ |
| `s` | 安装 / 更新舵机调试工具 | ✅ | ✅ |
| `o` | 打开舵机调试工具 | ✅ | ✅ |
| `5` | 遥操作 | ✅ | ✅ |
| `6` | 录制数据集 | ✅ | ✅ |
| `7` | 训练策略 | ✅ | ✅ |
| `8` | 推理 / 跑策略 | ✅ | ✅ |
| `9` | 回放数据集 | ✅ | ✅ |
| `c` | 相机检测 | ✅ | ✅ |
| `v` | 数据集工具（删/拆/合并/转视频） | ✅ | ✅ |
| `i` | 环境详情 / 标定文件 | ✅ | ✅ |
| `m` | HuggingFace 镜像 | ✅ | ✅ |
| `h` | 命令速查 | ✅ | ✅ |
| `t` | 打开 LeRobot 终端 | ✅ | ✅ |
| `x` | 高级选项（其余 8 个命令） | ✅ | ✅ |
| `q` | 退出 | ✅ | ✅ |

也可以直达：``./lerobot-menu.sh g``（GPU 面板）、``./lerobot-menu.sh 4``（标定）。
加 `--dry-run` 时所有安装类操作只打印命令。

### 打开 LeRobot 终端（`[t]`）

不用手动 `conda activate`，直接开一个**环境已就位的自由终端**，随便敲命令：

- **Linux**：在当前窗口里起一个 `bash`，`PATH` / `CONDA_PREFIX` / `LD_LIBRARY_PATH`
  都指向环境，提示符变成 `(lerobot) ~ $`；`exit` 回到菜单。
- **Windows**：新开一个 PowerShell 窗口，同样注入了 `PATH`（含 `Scripts`、
  `Library\bin`）和 `CONDA_PREFIX`；关掉窗口即可。

两边都会顺手把 `HF_ENDPOINT` 补成 `https://hf-mirror.com`（如果没设过）。

### 高级选项（`[x]`）

主菜单放过常用 10 个动作，剩下的 8 个命令都在这里：

| 键 | 命令 | 用途 |
|---|---|---|
| 1 | `lerobot-info` | 环境与硬件信息 |
| 2 | `lerobot-find-joint-limits` | 探测关节限位 |
| 3 | `lerobot-dataset-viz` | 数据集可视化 |
| 4 | `lerobot-imgtransform-viz` | 图像变换可视化 |
| 5 | `lerobot-eval` | 评估策略 |
| 6 | `lerobot-annotate` | 数据标注 |
| 7 | `lerobot-edit-dataset` | 数据集编辑（删回合/合并/改特征） |
| 8 | `lerobot-train-tokenizer` | 训练 VLA tokenizer |
| 9 | `lerobot-setup-can` | Damiao CAN 总线初始化 |

还有 **`[c] 任意命令`**：列出环境里全部 `lerobot-*`，你敲命令名和参数，它负责调起来——
这样即便以后上游加了新命令，也不用改脚本。

### 数据集工具（`[v]`）

对应 Seeed 的《SO-Arm 数据集工具》一文，全是 `lerobot-edit-dataset` 的不同 operation：

| 键 | 操作 | 说明 |
|---|---|---|
| 1 | `delete_episodes` | 删除指定剧集，可只存成新数据集 |
| 2 | `split` | 按比例或按剧集编号拆分 |
| 3 | `merge` | 多个数据集合并成一个 |
| 4 | `remove_feature` | 移除特征（如双摄只留腕部相机） |
| 5 | `convert_image_to_video` | 图像转视频，省空间 |
| 6 | `dataset-viz` | 本地可视化某个剧集 |
| 7 | 在线可视化 | HuggingFace Space 网址 |
| 8 | 上传 | `hf upload` / `huggingface-cli upload` |

**参数命名有一处坑**：`lerobot-edit-dataset` 用**下划线** `--repo_id` / `--new_repo_id`，
而 `lerobot-dataset-viz` 用**连字符** `--repo-id`。写反了命令不认。这一点我核对了
lerobot 源码，之前脚本里给 edit-dataset 传 `--repo-id` 是错的，已修。

**转视频的编码器默认改成 `libsvtav1`**：官方默认是 `h264`，但那需要 `libx264`，
而 conda-forge 的 ffmpeg 不带（GPL 组件），直接用会 `Unknown encoder 'libx264'`。

> 数据集是压缩存的，这些操作都比较慢，终端会有进度条；卡住就按一下回车刷新。

### 舵机调试工具（`[s]` 装 / `[o]` 开）

[Seeed 的图形化舵机调试工具](https://wiki.seeedstudio.com/cn/lerobot_steering_gear_debugging_tool/)
（`Seeed_RoboController`），能查 1–6 号舵机是否在线、改 ID、写中位值、单舵机拖动测试、
看电压/温度/负载/电流、读写寄存器、改波特率、恢复出厂。

主菜单直接给两个键：**`[s]` 安装 / 更新**、**`[o]` 打开**（没装的话 `[o]` 会先问要不要装）。
环境检查、卸载、官方说明在 `[x] 高级选项` → `[s]`。

**照 Wiki 直接 clone 会拿错东西**——这个工具在 `factory` 分支上，而仓库默认分支
`master` 是另一个 Web 项目（`seeed_robocore_studio.html`）。所以脚本里固定用：

```bash
git clone --depth 1 -b factory https://github.com/Seeed-Projects/Seeed_RoboController.git
```

几个实测细节：

| 项 | 说明 |
|---|---|
| 依赖 | 只有 **PySide6** + **pyserial**（不是 Wiki 说的 `requirements.txt` 一长串） |
| 舵机 SDK | 仓库自带 `scservo_sdk`，不用另装 |
| 体积 | 代码约 0.5 MB，PySide6 约 200 MB |
| 图形环境 | Qt 界面，**必须有桌面**；无 `DISPLAY` 时脚本会拒绝启动并给替代方案 |

Linux 没有桌面时（比如纯 SSH），脚本会提示两条路：`ssh -X` 转发图形，或直接用本菜单的
`[2] 找串口` + `[4] 标定机械臂`——单纯验证舵机在线状态够用了。

### 校准管理（`[r]`）

标定不好（抖动、漂移、行程不对）时不必重装环境，删掉校准文件重新标一次就行。
Linux 和 Windows 的菜单里都是 `[r]`：

```
现有校准文件：
  [1] robots\so101_follower\my_follower_arm.json       27 B  2026-11-04 12:58
  [2] teleoperators\so101_leader\my_leader_arm.json     27 B  2026-11-04 12:58

  [1] 删除全部（整个目录改名为 .bak-时间戳，可还原）
  [2] 只删指定的一个
  [3] 只备份不删
  [4] 删除后接着重新标定
```

**删除前一律先备份**，"删除全部"是把整个目录改名成 `calibration.bak-20261104-125909`，
想还原就把名字改回去。

路径与 lerobot 源码一致，并且跟着环境变量走：

| 优先级 | 环境变量 | 实际目录 |
|---|---|---|
| 1 | `HF_LEROBOT_CALIBRATION` | 直接用它 |
| 2 | `HF_LEROBOT_HOME` | `$HF_LEROBOT_HOME/calibration` |
| 3 | `HF_HOME` | `$HF_HOME/lerobot/calibration` |
| 4 | — | `~/.cache/huggingface/lerobot/calibration` |

文件结构是 `calibration/robots/<机型>/<id>.json` 和
`calibration/teleoperators/<机型>/<id>.json`——标定 id 就是文件名，所以**换 id 等于换一份标定**。

### GPU 驱动管理（`[g]`）

支持 10 / 20 / 30 / 40 / 50 系、V100、H100 / H200、RTX PRO 6000 等，
闭源驱动和开源内核模块两种都能装，也能卸载。

```
    [1] 检测显卡 / 驱动状态
    [2] 安装驱动（闭源 / 开源可选）
    [3] 卸载驱动
    [4] PyTorch 切 CPU / CUDA 版
```

**从型号自动判断架构**，并据此决定开源模块能不能用：

| 架构 | 代表型号 | 开源内核模块 |
|---|---|---|
| Pascal | GTX 10 系、P40、P100 | ❌ 只能用闭源 |
| Volta | V100 | ❌ 只能用闭源 |
| Turing | RTX 20 系、T4 | ✅ |
| Ampere | RTX 30 系、A100、A10 | ✅ |
| Ada | RTX 40 系、L40、L4 | ✅ |
| Hopper | H100、H200 | ✅ |
| Blackwell | RTX 50 系、B100/B200、RTX PRO 6000 | ✅ |

开源模块从 **Turing（20 系）** 才开始支持，10 系和 V100 选开源会被自动纠正为闭源。

安装前会把「装哪个包、什么类型、要注意什么」列清楚再让你确认；卸载用
`apt purge '^nvidia-.*' '^libnvidia-.*'` + `autoremove`，同样要确认。

> 驱动安装需要 sudo、会触发 DKMS 重新编译内核模块、装完要重启。
> 有桌面环境时**重启前别注销**，否则可能黑屏。

### 串口权限（接上机械臂必看）

Linux 下普通用户默认打不开 `/dev/ttyACM*`，第一次接臂大概率撞 `Permission denied`。
Seeed 的 SO-ARM 教程里几乎每一步都要先执行 `sudo chmod 666 /dev/ttyACM*`，原因就在这。

```bash
sudo chmod 666 /dev/ttyACM*          # 临时放行，重启或重插后失效
sudo usermod -aG dialout $USER       # 永久生效，需要重新登录
```

`test-lerobot.sh --hw` 会**实际检查能否读写**，读不了就报 `[FAIL] 串口权限`；
菜单里选串口时也会提示。

> 端口顺序的经验：先插的通常是 `ttyACM0`（从臂），后插的是 `ttyACM1`（主臂）。

### 用 Seeed 验证过的仓库（SO-ARM 用户）

Seeed 的 Wiki 建议 SO-ARM100/101 用户用他们维护的 fork，因为官方仓库更新快、
依赖和命令可能变。脚本支持指定源：

```bash
./install-lerobot.sh --repo https://github.com/Seeed-Projects/lerobot.git
```

该 fork 另有一个 `DepthCameraSupport` 分支（RealSense 深度相机需要），
脚本只克隆默认分支，用 RealSense 时需自行 `git checkout DepthCameraSupport`。

**CUDA 版本与驱动下限**：PyPI 默认的 Linux torch 轮子绑 **cu130**，要求驱动 **≥ 580.65**；
`cu128` 要求 **≥ 570.86**。驱动比这旧时，torch 装得上但 `torch.cuda.is_available()`
一定是 `False`。脚本在核查阶段会直接比对驱动版本，命中就明确告诉你「驱动太旧」。

**关于 `--cpu`**：PyPI 的 Linux torch 轮子自带整套 CUDA 库（`nvidia-*`、`cuda-toolkit`），
在没有 NVIDIA GPU 的机器上白占约 4.5 GB。加 `--cpu` 会先从国内镜像
（上海交大 `mirror.sjtu.edu.cn/pytorch-wheels/cpu`，官方 `download.pytorch.org/whl/cpu` 兜底）
装 `torch+torchvision` 的 CPU 轮子，再装 lerobot。

### GPU 自动检测

**默认不用加参数**，脚本会自己判断：

1. **检测**：`nvidia-smi` → `/proc/driver/nvidia/version` → `lspci`，三重判断
2. **推荐**：查到 NVIDIA 卡就提示机型、驱动版本，并推荐 CUDA 版，问你 `[Y/n]`
3. **核查**：装完检查 `torch.cuda.is_available()`，不完整会明确告诉你是哪种情况

```
  [ OK ]  检测到 GPU: NVIDIA GeForce RTX 4090（驱动 550.54.14）
  检测到 NVIDIA GPU，推荐安装 CUDA 版 PyTorch
    CUDA 版体积大（约 +4.5 GB），但能用显卡训练；
    CPU 版只有 2.4 GB，装得快，适合只做推理或没显卡驱动的情况。
  安装 CUDA 版？[Y/n]
```

没显卡就**自动装 CPU 版**，不问（省 4.5 GB）。

| 参数 | 行为 |
|---|---|
| （默认） | 自动检测，有卡会问，没卡直接 CPU |
| `--gpu` | 强制 CUDA 版；没卡会警告"装了也用不上" |
| `--cpu` | 强制 CPU 版 |
| `--yes` | 非交互：不问，有卡按 GPU、没卡按 CPU |

装完的核查会区分三种结果：

- **GPU 可用** → 打印卡名和显存，绿色通过
- **装了 CUDA 版但 `cuda.is_available()` 为假** → 列出常见原因（驱动没装/版本太老、
  虚拟机没开 GPU 直通、容器没挂 `--gpus all`），并计入失败数
- **CPU 版** → 正常通过；如果机器上其实有卡，会提示"想用显卡就加 `--gpu` 重装"

与 Windows 版的差异：

- **系统依赖走 apt**（`cmake build-essential python3-dev pkg-config git curl` + 一组 `libav*-dev`），
  需要有 sudo 权限。脚本只在 `sudo -n true` 通过时才自动装，否则会打印手动命令让你执行 —— 
  因为它经常跑在非交互环境里，不能卡在密码提示上。
- **HTTP 工具三级回退**：`curl` → `wget` → `python3`。Ubuntu 22.04 默认没有 curl，
  少了这层回退会因为"探测不到镜像"直接失败。
- **`HF_ENDPOINT` 写进 `~/.bashrc` / `~/.profile`**，而不是改系统配置。


Windows 的 4 个文件放在同一目录即可；Linux 的 3 个 .sh 也放在同一目录。

## 快速开始

**方式一（推荐，零门槛）**：双击 `lerobot.bat`，按菜单走。

**方式二**：在 PowerShell 或 CMD 里：

```bat
cd /d 你放脚本的目录
lerobot.bat
```

**方式三**：跳过包装，直接调 PowerShell（等价）：

```powershell
powershell -ExecutionPolicy Bypass -File .\lerobot-menu.ps1
```

看到菜单后：

```
   环境
    [0] 安装 / 修复环境       install-lerobot.ps1
    [1] 软件环境自检          test-lerobot.ps1
    [w] 硬件检查（串口/相机/标定）

   机械臂准备（按顺序做一次）
    [2] 查找串口              lerobot-find-port
    [3] 设置电机 ID           lerobot-setup-motors
    [4] 标定机械臂            lerobot-calibrate
    [r] 校准管理（删除/重标定）
    [s] 安装 / 更新舵机调试工具（Seeed 图形界面）
    [o] 打开舵机调试工具

   日常使用
    [5] 遥操作                lerobot-teleoperate
    [6] 录制数据集            lerobot-record
    [7] 训练策略              lerobot-train
    [8] 推理 / 跑策略         lerobot-rollout
    [9] 回放数据集            lerobot-replay

   其他
    [c] 相机检测              lerobot-find-cameras
    [v] 数据集工具（删/拆/合并/转视频/可视化）
    [i] 环境详情 / 标定文件
    [m] 设置 HuggingFace 镜像
    [h] 命令速查              [q] 退出
    [t] 打开 LeRobot 终端     环境已激活，可自由敲命令
    [x] 高级选项              其余 8 个命令
```

新机器按 **`0` → `1` → `2` → `3` → `4`** 的顺序走一遍就行。

也可以跳过菜单直达：

```powershell
.\lerobot-menu.ps1 4      # 直接进标定
.\lerobot-menu.ps1 i      # 环境详情
```

## 参数不用记

菜单里所有参数都是**选**出来的，不是打出来的：

- **串口**：自动列出 `COM3 / COM4` 和驱动描述，输编号即可
- **标定 id**：自动列出现有标定文件里的名字，避免打错导致找不到标定
- **机型**：从 SO-101/100 主从臂里选
- **策略**：act / diffusion / smolvla / pi0 / pi05 选一个

底层拼出来的命令和官方文档一致，例如：

```
lerobot-calibrate --robot.type=so101_follower --robot.port=COM3 --robot.id=my_follower_arm
```

## 安装流程（Windows 9 步 / Linux 7 步，都带进度条）

```
  第 1/9 步  [██░░░░░░░░░░░░░░░░░░]  11%  前置检查
  第 2/9 步  [████░░░░░░░░░░░░░░░░]  22%  conda 环境 [lerobot]
  第 3/9 步  [██████░░░░░░░░░░░░░░]  33%  探测 pip 镜像（国内优先，不通降级）
  第 4/9 步  [████████░░░░░░░░░░░░]  44%  安装 ffmpeg（TorchCodec 解码视频用）
  第 5/9 步  [███████████░░░░░░░░░]  55%  安装 git（走 conda-forge）
  第 6/9 步  [█████████████░░░░░░░]  66%  获取 lerobot 源码
  第 7/9 步  [███████████████░░░░░]  77%  编辑模式安装 lerobot
  第 8/9 步  [█████████████████░░░]  88%  Hugging Face 下载源
  第 9/9 步  [████████████████████] 100%  结果
```

步骤总数会随参数变化（`-SkipFfmpeg` 少一步、`-WithGit` 多一步），不会出现"第 4/9 步之后就结束"。

Linux 这边是 7 步（加 `--skip-apt` 时自动算成 6 步，进度条仍能走到 100%）：

```
  第 1/7 步  [███░░░░░░░░░░░░░░░░░]  14%  系统依赖（apt）
  第 2/7 步  [██████░░░░░░░░░░░░░░]  28%  conda 环境 [lerobot]
  第 3/7 步  [██████████░░░░░░░░░░]  42%  探测 pip 镜像（国内优先，不通降级）
  第 4/7 步  [█████████████░░░░░░░]  57%  选择并安装 PyTorch（自动检测 GPU）
  第 5/7 步  [████████████████░░░░]  71%  安装 ffmpeg
  第 6/7 步  [██████████████████░░]  85%  获取 lerobot 源码
  第 7/7 步  [████████████████████] 100%  编辑模式安装 lerobot
```

## 镜像降级策略

每个环节都是**先探测、再按顺序降级**，不是写死一个源：

| 环节 | 顺序（通了就停） |
|---|---|
| pip | 清华 → 阿里云 → 腾讯云 → 中科大 → 华为云 → 官方 PyPI |
| conda | 清华 pkgs/main → 清华 conda-forge → 默认源 |
| git clone | gh-proxy.com → ghfast.top → ghproxy.net → 直连 GitHub |
| 源码兜底 | 以上全失败 → 从 pip 镜像下载 sdist 解压（`-FromPypi`） |
| HF 模型 | hf-mirror.com（写入 `HF_ENDPOINT`） |

### 一个反直觉的实测结论

清华 conda-forge 的 `repodata.json` 未压缩有 **279 MB + 185 MB**，
在慢链路上会超时，表现出来就是"国内镜像创建环境失败"。

```
conda-forge   279 MB (win-64) + 185 MB (noarch)   zst 压缩后 65 MB
pkgs/main     112 MB (win-64)                     zst 压缩后 12 MB
```

而 `pkgs/main` 里同样有 Python 3.12。所以**建环境先走 12 MB 的小仓库**，
只有装 ffmpeg / git 这种 conda-forge 才有的包时才去大仓库。

## 自检分两组

`[1]` 只查软件（装完就该全 PASS）：

```
[PASS] conda 环境 / Python 版本 / pip 可用 / lerobot 已安装
[PASS] 从臂 / 主臂 / 飞特舵机 SDK / OpenCV / 数据集 / 策略
[PASS] 命令行入口 8 个 / 入口模块可加载 / ffmpeg + 编码器
[WARN] PyTorch / CUDA          ← 没有 NVIDIA 显卡时是 WARN，正常
[PASS] Hugging Face 源
```

`[w]` 才查硬件（串口 / 标定文件 / 相机）。相机探测有 **25 秒硬超时**，
没插摄像头不会被卡住。

**为什么要分开**：没接机械臂的机器上，串口、标定、相机必然是 WARN，
混在环境自检里会让人误以为"环境没装好"。

## 常用参数

```powershell
# 只看计划，不装任何东西
.\install-lerobot.ps1 -DryRun

# 标准安装（能连 GitHub）
.\install-lerobot.ps1 -AutoInstallPrereqs -WithGit

# GitHub 连不上时（公司网络 / 国内直连）
.\install-lerobot.ps1 -FromPypi -AutoInstallPrereqs -WithGit

# 指定版本
.\install-lerobot.ps1 -FromPypi -PypiVersion 0.6.1
```

`-FromPypi` 走的是 PyPI 发布版，**不是 GitHub main 分支**（两者 extras 数量不同，
脚本会在名字对不上时明确提示，不会静默跳过）。

## 环境要求

**Windows**

- Windows 10 / 11 / Server 2019+，PowerShell 5.1 或更高
- 磁盘剩余 ≥ 15 GB（torch + rerun-sdk 比较大）
- 可选：NVIDIA 显卡 + 驱动（训练用；没有也能跑 CPU，只是慢）

conda 和 git 都不用预装，加 `-AutoInstallPrereqs` 会走清华镜像自动装。

**Linux**

- Ubuntu 22.04+ / Debian 12+（apt 系），glibc；**不支持** Alpine/openWrt 这类 musl 系统
- 磁盘剩余：CPU 版约 3 GB，CUDA 版约 8 GB
- 系统依赖走 apt，需要 sudo；脚本只在 `sudo -n` 通过时自动装，否则打印手动命令
- 可选：NVIDIA 显卡（脚本会检测并推荐 CUDA 版，详见 `[g]`）

**RK3588（正点原子 ATK-DLRK3588）**

- Ubuntu 20.04/22.04 arm64（Rockchip 厂商内核 5.10.x），内核带 NPU（`/dev/rknpu`）和
  Mali（`/dev/mali0`）驱动
- 磁盘剩余 ≥ 10 GB；8 GB 内存建议加 8 GB swap（训练时）
- 不需要 NVIDIA 驱动；NPU 运行时由安装脚本装（`librknnrt.so` + `rknn-toolkit-lite2`）
- 模型转换推荐在 x86_64 Linux 上做（`rknn-toolkit2` 2.3+ 也有 aarch64 轮子，
  但它要求 numpy≤1.26 / torch≤2.2，与 LeRobot 环境冲突，需要单独建环境）

conda 不用预装，脚本会自动装 Miniforge（清华镜像优先）。
HTTP 工具按 `curl` → `wget` → `python3` 三级回退，Ubuntu 22.04 默认没有 curl 也能跑。

## 已知限制

诚实说明，这些没有在真硬件上验证过：

- **机械臂三步**（`find-port` / `setup-motors` / `calibrate`）需要人手插线、摆关节，
  命令拼装逻辑测过，但没有接真实舵机跑过。
- **`lerobot-record` 的双摄配置**：`--robot.cameras="{...}"` 的格式按官方文档拼的，
  没在双摄像头机器上验证。第一次录制建议先用单摄像头。
- **`lerobot-rollout`** 是 0.6.x 才有的命令，0.5.x 及更早没有；脚本会检测并给出提示。

Linux 侧另外两条：

- **NVIDIA 驱动安装 `[g]`**：检测、架构判断、开源/闭源选择、命令拼装都验证过
  （六种型号的分类正确），但**没在真实显卡上装过**。重启后 `nvidia-smi` 是否有输出、
  `-open` 模块能否加载、卸载后桌面是否正常，都还没确认。
- **自由终端 `[t]`**：用真实可执行的环境目录验证过变量注入（`CONDA_PREFIX` / `PATH` /
  `python` 解析都对），但没在真正的 conda 环境里跑过 `lerobot-*` 命令。

**RK3588 另外几条**（都是平台限制，不是脚本没写）：

- **PyTorch 用不了 Mali GPU**：没有 CUDA/ROCm，PyTorch 上游也没有 Mali 后端。
  GPU 只用于 OpenCV OpenCL 预处理；网络推理走 NPU。
- **NPU 不是"装上就加速"**：LeRobot 的策略要先 `export_onnx.py` 导出、再在 x86 上
  `onnx2rknn.py` 转换，板子才能跑。PyTorch 不会自动落到 NPU 上。
- **导出链路验证到哪一步**：`export_onnx.py` 用 lerobot 0.6.2 + torch 2.11 的随机权重 ACT
  实跑通过（ONNX 43 MB、输出 `[1,10,6]`、onnxruntime 与 torch 误差 4.2e-7）；
  RKNN 转换与 NPU 推理还没在真硬件上跑过。
- **没在真板上跑完整安装**：apt/conda/pip/RKNN 逻辑按 Rockchip 与正点原子文档写，
  x86 上做过 dry-run 与语法检查；真板实测表在 `docs/rk3588.md` 第 6 节（待填）。
- **i8 量化没自动化**：多输入模型（state + 多相机）的校准数据 RKNN 不直接支持，
  本工具只保证 fp16 链路。

**RK3288 是"判定 + 替代方案"，不是"支持"**：

- 32 位 armv7l：PyPI 上 torch 的 armv7l 文件数为 **0**，piwheels 对 torch 全部是
  `skip(binary only)`，conda-forge 没有 linux-armv7l 频道 → LeRobot 装不上，换源无效。
- 板子本身能用：Mali-T764 的 OpenCL 给 OpenCV 做预处理；更实际的分工是
  **PC 跑 LeRobot + 接机械臂，RK3288 当相机/遥操作前端**。
- `rk3288-check.sh` 只做检查、不改系统；两个 `install-lerobot*.sh` 在 armv7l 上会直接
  拒绝并指向 `docs/rk3288.md`，不会装到一半留个坏环境。

**想帮忙关掉前两条？** 按 [真机验证清单](docs/hardware-verification.md) 走一遍，
里面有每一步该看什么、该记录什么，以及一张可直接填的结果表。跑完把结果提 issue 或 PR，
就能把上面两条删掉，并把实测控制频率补进文档。

## 踩过的坑（如果你也想自己写类似脚本）

这些都是实测踩出来的，写在这里省得别人再踩一遍：

| 问题 | 现象 | 原因 |
|---|---|---|
| 函数返回值被污染 | 退出码变成一整段英文 | `& $exe` 的输出混进了函数返回值，要 `\| Out-Host` |
| 子进程输出消失 | 菜单点了没反应 | `$null = Invoke-Item` 把管道输出全吞了 |
| 引号被吞 | `print("%d" % x)` → SyntaxError | PowerShell 5.1 向外部程序传参会剥掉双引号，改用临时 .py 文件 |
| curl 404 当成功 | 把 HTML 错误页当安装包执行 | curl 默认不因 HTTP 错误返回非零，要加 `-f` |
| 整段代码被插两遍 | 函数重复定义，ash -n 不报错 | 替换锚点 `# … 主菜单` 同时匹配到 `# … 主菜单动作`；要用带换行的唯一锚点，并复查定义个数 |
| .sh 变成 CRLF | ash: syntax error near unexpected token $'{\r' | [System.IO.File]::WriteAllLines 在 Windows 上默认写 CRLF，整块替换会把全文转成 CRLF；写完必须量一遍 |
| 版本排序装错版本 | 想装 0.6.1 却装了 0.4.1 | sort -V 排的是完整路径，路径里的哈希目录不同；要先按文件名排序 |
| 菜单在 EOF 下死循环 | 管道喂输入时无限刷屏 | `read` 读到 EOF 返回空串，被当成"回车"，`[ -z "$k" ] && continue` 永远成立；要让 ask 返回非零并在主循环退出 |
| 输入被默认值吃掉 | 填了名字却用了默认值 | 默认值写成了 `$(ds_ask_repo)_merged`，而那个函数内部会读一次 stdin；默认值只能用不读输入的函数 |
| edit-dataset 参数不认 | 传 `--repo-id` 时报错 | 它要下划线 `--repo_id`；而 `lerobot-dataset-view` 用的是连字符 `--repo-id`，两者相反 |
| conda 装完找不到 | 误判安装失败 | NSIS 静默安装会提前返回，要轮询等文件锁释放 |
| 环境"借"用户级包 | 换账户就 `ModuleNotFoundError` | 系统里已有同版本 Python 时会启用 user site-packages，要设 `PYTHONNOUSERSITE=1` |
| 进度条变问号 | `[██???]` | GBK 控制台撑不住 `░`，要逐字符探测编码 |
| `(if …)` 语法错误 | `无法将"if"项识别为 cmdlet` | PS 5.1 不支持把 if 当括号表达式（那是 PS7） |
| 相机探测卡死 | 看起来死机 | 没摄像头时 OpenCV 的 DSHOW 枚举会长时间阻塞，要加硬超时 |

脚本文件请存成 **UTF-8 带 BOM**，否则 PS 5.1 会按 GBK 读中文，引号错位直接读废。

## 相关链接

- LeRobot 官方仓库：<https://github.com/huggingface/lerobot>
- 安装文档：<https://huggingface.co/docs/lerobot/installation>
- SO-101 教程：<https://huggingface.co/docs/lerobot/so101>
- 硬件 BOM / 打印件：<https://github.com/TheRobotStudio/SO-ARM100>

## License

MIT，见 [LICENSE](LICENSE)。

## 代码签名（SmartScreen 提示）

双击 `.bat` 时 Windows 提示「无法验证发布者」，是因为文件没有受信任的
Authenticode 签名，**不是程序有问题**。`.bat` 本身不支持签名，能签的是
`.ps1` / `.exe` / `.msi`。

仓库自带签名流程：

```powershell
# 自签名（本机有效，免费）
.\tools\sign-release.ps1 -SelfSigned -CerPath .\signing\lerobot-toolkit-selfsigned.cer
.\signing\trust-selfsigned.ps1      # 本机信任这张证书

# 有正式证书（OV/EV）时
.\tools\sign-release.ps1 -Thumbprint <证书指纹>
```

- 自签名证书：装到「受信任的根」后，本机不再提示；换台电脑仍会提示；
- 正式 OV/EV 证书：所有人都不提示，EV 还能立刻建立 SmartScreen 信誉；
- 详细说明见 [docs/signing.md](docs/signing.md)。
