# TODO

## 1. 真机验证（唯一实质空缺）

接上 SO-101 机械臂与摄像头后，按 [docs/hardware-verification.md](docs/hardware-verification.md)
走一遍 8 个步骤，填写末尾那张 11 行结果表。

跑通后要做的三件事：

- [ ] 删掉 README「已知限制」里的前两条（机械臂三步、双摄配置）
- [ ] 把实测控制频率补进文档（无摄像头 / 加摄像头 两档）
- [ ] 如果遇到新问题，补进「我遇到的其它问题」和 README 的踩坑表

这是目前唯一无法靠读代码验证的部分，没有硬件就无法推进。

## 2. Linux 安装脚本

| 目标 | 状态 |
|---|---|
| Ubuntu / Debian | ✅ `install-lerobot.sh` + `test-lerobot.sh`，已在 **Ubuntu 22.04.5 / x86_64** 实机跑通：lerobot 0.6.1、6 个关键模块、18 个命令入口、ffmpeg 全部就位 |
| OpenWrt | ❌ 基本不可行，见下文 |

### 实测记录（Ubuntu 22.04.5，4 核 / 3.8 GB）

```
安装结果：lerobot 0.6.1，torch 2.11.0+cu130，ffmpeg 8.1.2
自检结果：15 PASS / 4 WARN / 0 FAIL（WARN 全是无 GPU、无机械臂、无摄像头）
安装体积：6.9 GB
```

**体积问题**：Linux 上 PyPI 的 torch 轮子自带整套 CUDA 库（`nvidia-*`、`cuda-toolkit-13.0.2`），
在没有 GPU 的机器上白占约 4 GB。想瘦身可以先用 CPU 版 torch：

```bash
~/miniforge3/envs/lerobot/bin/python -m pip install torch torchvision \
    --index-url https://download.pytorch.org/whl/cpu
```

已提供 `--cpu` 参数：从上海交大镜像（`mirror.sjtu.edu.cn/pytorch-wheels/cpu`，官方源兜底）
装 CPU 版 torch，**必须钉版本**（`torch==2.11.0+cpu` 这种）——不钉的话会装到
torch 2.15，而 lerobot 要求 `<2.12`，装 lerobot 时又会被判不满足、把 CUDA 版拉回来。

**ffmpeg 编码器**：conda-forge 的 ffmpeg **不带 libx264**（GPL 组件），实测
`Unknown encoder 'libx264'`。但它带 `libsvtav1`（AV1）、`libopenh264`、`mpeg4`，
而官方文档本身也说明默认用 libsvtav1，所以录制不受影响。

### 真机测试中发现并修掉的 5 个 bug

| # | 问题 | 后果 |
|---|---|---|
| 1 | 依赖 `curl`，但 Ubuntu 22.04 默认没有 | 所有镜像"探测不通"，直接中止 → 改成 curl→wget→python3 三级回退 |
| 2 | `set -e` 下 `INDEX_HTML=$(...)` 取页失败会退出整个脚本 | 卡在"找 sdist"且无任何报错 |
| 3 | sdist 的 `href` 正则要求 `.tar.gz` 后紧跟引号，实际后面是 `#sha256=` | 一个都匹配不到 |
| 4 | `sort -V` 排的是完整路径，路径哈希不同导致装错版本 | **装成了 lerobot 0.4.1** |
| 5 | `set -o pipefail` + `grep -q` 提前退出（SIGPIPE 141） | ffmpeg 明明有编码器却报 WARN |

### OpenWrt 为什么不可行

LeRobot 的硬依赖是 Python ≥3.12 + PyTorch。OpenWrt 环境下：

- **musl libc**：PyTorch 的 Linux 轮子是 `manylinux`（glibc），在 musl 上 `import torch` 直接失败
- **没有可用的预编译包**：OpenWrt 的 opkg 源里没有 torch，pip 也装不到匹配的轮子
- **存储与内存**：典型路由器 16–128 MB flash，torch 光解压就 1 GB+
- **交叉编译 torch**：理论可行，实际在一个路由器上编 PyTorch 不现实

如果确实需要「路由器参与」，可选的方向是：

1. 路由器只做**网络层**（流量代理、镜像缓存），计算仍在 PC / Jetson 上
2. 换成 **Debian/Ubuntu 的 ARM 单板**（树莓派、Jetson）当边缘节点，脚本可以直接复用
3. 如果只是想**远程控制串口舵机**，那属于另一个更轻的项目，不该套 LeRobot

## 3. 待确认

- [ ] v1.2.0 之后是否需要把 Linux 脚本并入同一个仓库（现在只在 Windows 工具里）
- [ ] 是否需要为 Windows 也补一份「卸载 / 清空环境」脚本

## 4. GPU 驱动管理（已做，未在真卡上验证）

`lerobot-menu.sh` 的 `[g]` 面板支持：检测显卡、装驱动（闭源 / 开源内核模块）、卸载驱动、
切换 PyTorch CPU/CUDA 版。

- [x] 从 `lspci` 型号推断架构（Pascal/Volta/Turing/Ampere/Ada/Hopper/Blackwell）
- [x] 按架构判断开源模块可用性（Turing 起支持）
- [x] 各架构的建议最低驱动版本
- [x] 卸载：`apt purge '^nvidia-.*' '^libnvidia-.*'` + `autoremove`
- [ ] **未在真实 NVIDIA 显卡上跑过** —— 这台 VM 没有 GPU，只验证了检测分类和命令拼装

真机测试时重点确认：

- [ ] `nvidia-driver-XXX` 装完重启后 `nvidia-smi` 有输出
- [ ] 开源模块 `-open` 在 30/40 系上能正常加载（Secure Boot 关掉的前提下）
- [ ] V100 / GTX 10 系选开源时被正确纠正为闭源
- [ ] 卸载后能正常回退到 nouveau，桌面不黑屏

## 5. RK3588 / 正点原子 ATK-DLRK3588（新增，未在真板验证）

| 目标 | 状态 |
|---|---|
| 安装脚本 `install-lerobot-rk3588.sh` | ✅ 语法检查 + x86 Git Bash 下 `--dry-run` 全流程走通（含 aarch64 镜像、conda、torch 钉版本、NPU 分支）；❌ 未在 aarch64 真板跑 |
| 三引擎自检 `rk3588-check.sh` | ✅ `--simulate` / `--json` / `--cpu-only` 等分支验过；❌ 真板的 torch GFLOPS、OpenCL 加速比、NPU 时延未采 |
| `rk3588/export_onnx.py` | ✅ 用 **lerobot 0.6.2 + torch 2.11.0** 建了一个随机权重的 ACT（96×96 单相机、chunk 10），导出通过：ONNX 43.3 MB、输出 `[1,10,6]`、onnxruntime 与 torch 最大误差 4.2e-7；`--out`/侧车/统计量缺失分支都走过 |
| `rk3588/onnx2rknn.py` | ✅ `--analyze` 在真实 ACT 图上验过（24 种算子 / 481 节点，输入顺序 `state, image_0` 正确）；i8 多输入守卫、rknn 缺失提示都验过；❌ 没真正 build 过 .rknn |
| `rk3588/rknn_bench.py` | ✅ 用假 rknnlite（返回固定输出）跑通单核 / `--threads 3` / `--image` / `--input-shape` / `--json`；❌ 没在真 NPU 上跑 |
| 菜单集成 | ✅ 非 RK3588 平台菜单与原来一致（回归验证）；✅ `LEROBOT_FORCE_RK3588=1` 下 RK3588 菜单与 NPU 子菜单渲染正常 |
| 文档 `docs/rk3588.md` | ✅ 已写（含三引擎分工、版本对齐、故障排查、待填实测表） |

真板上要按顺序做的事：

- [ ] `cat /proc/device-tree/model` 看正点原子的型号字符串；若不含 `ATK`/`DLRK`，
      补进 `lerobot-menu.sh` 的 `rk_detect` 与 `install-lerobot-rk3588.sh` 的 `BOARD_VENDOR` 判断
- [ ] `./install-lerobot-rk3588.sh` 完整安装，记录耗时、体积、哪些 apt 包名在镜像里不存在
- [ ] `./rk3588-check.sh` 三段结果，填 `docs/rk3588.md` 第 6 节的实测表
- [ ] 确认 torch 是 2.11.x（aarch64 CPU 轮子），`import torchcodec` 不报 `libavcodec.so.62`
- [ ] 真机 `cv2.ocl.haveOpenCL()` 是否为 True（libmali 版本差异大，已知有段错误案例）
- [ ] 训练一个 ACT → `export_onnx.py` → x86 上 `onnx2rknn.py` → `rknn_bench.py`；
      记录 ACT 是否遇到 `Unsupported op`，遇到的是哪个
- [ ] 接 SO-101 + 相机跑 `lerobot-record`，记录控制频率与 CPU 占用（绑大核前后各一次）
- [ ] 满负荷温度、是否降频，补进第 5.3 节

## 6. RK3288（不支持本机运行，只做判定）

结论是**不能跑 LeRobot**，理由与证据写在 [docs/rk3288.md](docs/rk3288.md)：

| 约束 | 证据 |
|---|---|
| PyTorch 无 armv7l 轮子 | PyPI `torch` 全版本里 `linux_armv7l` 文件数 = 0 |
| piwheels 也没编 | `torch` 每个版本 `skip_reason: "binary only"`，`files` 为空 |
| conda-forge 无 armv7l | `linux-armv7l/repodata.json` 只有约 1.3 KB 空壳，Miniforge 无安装包 |
| LeRobot 要求 | Python ≥ 3.12 + torch ≥ 2.7，两条都无法满足 |

已完成：

- [x] `rk3288-check.sh`：板卡/CPU/Mali-T764/无 NPU/Python/torch/lerobot 判定，`--simulate`、`--json`、`--strict`
- [x] 菜单在 armv7l 上显示 `[n] RK3288 兼容性检查`、`[g]` 查 OpenCL，`[0]` 直接拒绝安装
- [x] 两个安装脚本在 armv7l 上直接退出并指向文档（不留坏环境）
- [x] `docs/rk3288.md`：三条硬约束、Mali-T764 能力、PC + 板子前端推流命令、换板建议

真板待做：

- [ ] 在 Firefly-RK3288 / Tinker Board 上跑一次 `rk3288-check.sh`，确认 `clinfo` 能列出 Mali-T764
- [ ] 验证 gstreamer `mpph264enc` 在该镜像里可用（不同 Firefly 镜像插件差异大）
- [ ] 确认 2 GB 版跑 OpenCV 720p 单路的实际帧率

## 7. Windows 图形界面（新增，已在本机跑通）

`app/` 是 PySide6（Qt 6）写的桌面应用，`lerobot-gui.bat` 双击启动。

已实测：

- [x] 启动、七个页面切换、深/浅主题切换并持久化（`app/settings.json`）
- [x] 软件自检真实调用 `test-lerobot.ps1 -Json`，结果填表（无环境时正确显示 1 条 FAIL）
- [x] 日志面板：实时输出、退出码、停止/清空/复制、`--page=` 直达
- [x] 首次启动自动建 `app\.venv` + 装 PySide6 的启动器逻辑（`-Check` 通过）

待办：

- [ ] 在有完整 LeRobot 环境的机器上跑一遍安装页（进度条跟「第 n/9 步」）与机械臂四步
- [ ] 交互式命令（`lerobot-find-port`）的输入框在真实提示下验证
- [ ] 训练页参数默认值与实际命令对齐（现在给的是示例值）
- [ ] 打包成单文件 exe（PyInstaller）还没做

## 8. 其它待办

- [ ] `--rknn 2.5.0` 分支只在 dry-run 里走过，真板要确认 2.5.0 的
      `rknn-toolkit-lite2` + `librknnrt.so` 与 2.3.2 互换时不会残留旧 .so
- [ ] 多相机策略（2 路以上）的 ONNX → RKNN 转换未验证；`export_onnx.py` 支持任意路，
      但 RKNN 的量化/内存表现未知
- [ ] Windows 侧没有 RK3588 相关改动（也不需要）