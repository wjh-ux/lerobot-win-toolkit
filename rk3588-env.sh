#!/usr/bin/env bash
#
# RK3588 / 正点原子 ATK-DLRK3588 的 LeRobot 环境变量与绑核工具
#
# 用法（必须 source，不能直接执行）：
#   source ./rk3588-env.sh
#   lerobot-rk lerobot-record --policy.path=outputs/train/act/checkpoints/last/pretrained_model ...
#
# 它做四件事：
#   1) 线程数钉成 4（A76 大核数），别让 OpenMP 在 8 核上互相抢；
#   2) 提供 lerobot-rk：把命令绑到 cpu4-7（大核），控制循环不被调度到 A55；
#   3) 统一 HF_ENDPOINT，并读 ~/.config/lerobot-rk3588/env.sh（安装脚本写的）；
#   4) 提供 rk-soc / rk-npu-load / rk-temp / rk-opencl 几个小工具，省得记路径。
#
# 为什么绑大核：RK3588 是 4×A76 + 4×A55，Linux 默认调度器会把进程到处搬。
# LeRobot 的控制循环怕的是"这一拍在 A76、下一拍在 A55"，抖动比绝对性能更伤。
# 绑到 4-7 之后频率稳定，实测控制周期抖动会小很多（真板数据待补）。

# 只有被 source 才生效；直接执行时提示一句
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    echo "请用 source 执行： source ./rk3588-env.sh" >&2
    exit 1
fi

# ---------------------------------------------------------------- 读安装脚本写的配置
RK_ENV_FILE="${HOME}/.config/lerobot-rk3588/env.sh"
if [ -r "$RK_ENV_FILE" ]; then
    # shellcheck disable=SC1090
    . "$RK_ENV_FILE"
fi

# ---------------------------------------------------------------- 线程与镜像
# conda 环境里的 ffmpeg 7/8 共享库（torchcodec 少了 libavcodec.so.62 会导入失败）
if [ -n "${LEROBOT_ENV_PREFIX:-}" ] && [ -d "${LEROBOT_ENV_PREFIX}/lib" ]; then
    case ":${LD_LIBRARY_PATH:-}:" in
        *":${LEROBOT_ENV_PREFIX}/lib:"*) ;;
        *) export LD_LIBRARY_PATH="${LEROBOT_ENV_PREFIX}/lib:${LD_LIBRARY_PATH:-}" ;;
    esac
fi

export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-4}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-4}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-4}"
export TOKENIZERS_PARALLELISM="${TOKENIZERS_PARALLELISM:-false}"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

# 让 OpenCV 默认尝试 OpenCL；pip 版 opencv + 某些 libmali 组合会崩，
# 这时 source 之后执行 rk-opencl off 即可，不用改脚本
export LEROBOT_OPENCL="${LEROBOT_OPENCL:-1}"
if [ "$LEROBOT_OPENCL" = "0" ]; then
    export OPENCV_OPENCL_DEVICE=disabled
else
    unset OPENCV_OPENCL_DEVICE 2>/dev/null || true
fi

# 大核范围：RK3588 是 4-7；RK3576 是 4-7；RK3568 只有 4 核，退回 0-3
RK_BIG_CORES="${LEROBOT_BIG_CORES:-}"
if [ -z "$RK_BIG_CORES" ]; then
    if [ -d /sys/devices/system/cpu/cpu7 ]; then
        RK_BIG_CORES="4-7"
    else
        RK_BIG_CORES="0-3"
    fi
fi
export LEROBOT_BIG_CORES="$RK_BIG_CORES"

# ---------------------------------------------------------------- 工具函数
lerobot-rk() {
    # 把任意命令绑到大核；没有 taskset 就原样执行
    if command -v taskset >/dev/null 2>&1; then
        taskset -c "$RK_BIG_CORES" "$@"
    else
        "$@"
    fi
}

rk-soc() {
    local model kernel npu gpu
    model=""
    if [ -r /proc/device-tree/model ]; then
        model=$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || true)
    fi
    kernel=$(uname -r)
    npu=""
    if [ -r /sys/kernel/debug/rknpu/version ]; then
        npu=$(cat /sys/kernel/debug/rknpu/version 2>/dev/null || true)
    elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        npu=$(sudo -n cat /sys/kernel/debug/rknpu/version 2>/dev/null || true)
    fi
    gpu=""
    for d in /sys/class/devfreq/*.gpu; do
        [ -d "$d" ] || continue
        gpu="$(($(cat "$d/cur_freq" 2>/dev/null || echo 0)/1000000)) MHz"
        break
    done
    printf '板卡  : %s\n' "${model:-未知}"
    printf '内核  : %s\n' "$kernel"
    printf 'GPU   : %s\n' "${gpu:-读不到 devfreq}"
    printf 'NPU   : %s\n' "${npu:-读不到（需要 root，或用 sudo）}"
    printf '大核  : cpu%s\n' "$RK_BIG_CORES"
    printf '线程  : OMP=%s\n' "$OMP_NUM_THREADS"
}

rk-npu-load() {
    local f=/sys/kernel/debug/rknpu/load
    if [ -r "$f" ]; then
        cat "$f"
    elif command -v sudo >/dev/null 2>&1; then
        sudo cat "$f"
    else
        echo "读不到 $f（需要 root）" >&2
        return 1
    fi
}

rk-temp() {
    local z t max=0
    for z in /sys/class/thermal/thermal_zone*/temp; do
        [ -r "$z" ] || continue
        t=$(cat "$z" 2>/dev/null || echo 0)
        case "$t" in ''|*[!0-9]*) continue ;; esac
        [ "$t" -gt "$max" ] && max=$t
    done
    printf '%d.%d ℃\n' $((max/1000)) $((max%1000/100))
}

rk-opencl() {
    case "${1:-status}" in
        on)
            export LEROBOT_OPENCL=1
            unset OPENCV_OPENCL_DEVICE 2>/dev/null || true
            echo "OpenCV OpenCL: 已打开" ;;
        off)
            export LEROBOT_OPENCL=0
            export OPENCV_OPENCL_DEVICE=disabled
            echo "OpenCV OpenCL: 已关闭（纯 CPU）" ;;
        status|*)
            if [ "${OPENCV_OPENCL_DEVICE:-}" = "disabled" ]; then
                echo "OpenCV OpenCL: 关闭"
            else
                echo "OpenCV OpenCL: 打开（实际能不能用跑 rk3588-check.sh --gpu-only 看）"
            fi ;;
    esac
}

echo "RK3588 环境已就绪：大核 cpu${RK_BIG_CORES}，OMP=${OMP_NUM_THREADS}，HF_ENDPOINT=${HF_ENDPOINT}"
echo "  示例： lerobot-rk lerobot-record ...     查看： rk-soc / rk-npu-load / rk-temp"
