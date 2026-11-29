#!/usr/bin/env bash
#
# RK3288 兼容性检查（armv7l，32 位 ARM）—— Firefly-RK3288 / Tinker Board 等
#
# 这个脚本不装任何东西，只回答一个问题：
#   "这台 RK3288 能不能跑 LeRobot？如果不能，还剩下什么能跑？"
#
# 结论先给：**不能**。不是脚本没写好，是三个硬约束：
#   1) PyTorch 不发布 linux-armv7l 轮子（PyPI 上 0 个文件；piwheels 对 torch
#      的构建记录是 skip_reason="binary only"，一个轮子都没编）；
#   2) conda-forge 没有 linux-armv7l 频道（repodata 是个空壳），
#      所以 install-lerobot.sh 那套 conda 方案在 32 位 ARM 上无从谈起；
#   3) LeRobot 要求 Python >= 3.12 + torch >= 2.7，前者能自己编，
#      后者在 32 位 ARM Linux 上没有可行来源（官方不支持、社区无成熟构建）。
#
# 所以本脚本只做检查 + 给替代方案，不会假装能装。详细说明见 docs/rk3288.md。
#
# 用法：
#   ./rk3288-check.sh                 # 全部检查
#   ./rk3288-check.sh --brief         # 跳过 OpenCL 实测
#   ./rk3288-check.sh --gpu-only      # 只看 Mali-T764 / OpenCL
#   ./rk3288-check.sh --json /tmp/rk3288.json
#   ./rk3288-check.sh --simulate      # 没有板子时预览输出（假数据）
#   ./rk3288-check.sh --strict        # LeRobot 不可用时退出码 1（默认 0）
#
# 退出码：0 = 检查完成（不代表能跑 LeRobot）；1 = --strict 且判定不可用。

set -uo pipefail

BRIEF=0
SIM=0
ONLY=""
JSON_OUT=""
STRICT=0

while [ $# -gt 0 ]; do
    case "$1" in
        --brief)     BRIEF=1 ;;
        --simulate)  SIM=1 ;;
        --gpu-only)  ONLY="gpu" ;;
        --cpu-only)  ONLY="cpu" ;;
        --json)      JSON_OUT="$2"; shift ;;
        --strict)    STRICT=1 ;;
        -h|--help)   sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "不认识的参数: $1（--help 看用法）" >&2; exit 2 ;;
    esac
    shift
done

C_R=$'\033[31m'; C_G=$'\033[32m'; C_Y=$'\033[33m'; C_C=$'\033[36m'; C_D=$'\033[90m'; C_0=$'\033[0m'
PASS=0; WARN=0; FAIL=0; NA=0
ROWS=()

res() {
    local name="$1" status="$2" detail="${3:-}"
    case "$status" in
        PASS) PASS=$((PASS+1)); printf '  %s[PASS]%s %-26s %s\n' "$C_G" "$C_0" "$name" "$detail" ;;
        WARN) WARN=$((WARN+1)); printf '  %s[WARN]%s %-26s %s\n' "$C_Y" "$C_0" "$name" "$detail" ;;
        FAIL) FAIL=$((FAIL+1)); printf '  %s[FAIL]%s %-26s %s\n' "$C_R" "$C_0" "$name" "$detail" ;;
        NA)   NA=$((NA+1));     printf '  %s[N/A ]%s %-26s %s\n' "$C_D" "$C_0" "$name" "$detail" ;;
    esac
    ROWS+=("${name}|${status}|${detail}")
}

section() { printf '\n%s== %s ==%s\n' "$C_C" "$1" "$C_0"; }
info()    { printf '          %s%s%s\n' "$C_D" "$1" "$C_0"; }
hint()    { printf '  %s   → %s%s\n' "$C_D" "$1" "$C_0"; }

have() { command -v "$1" >/dev/null 2>&1; }
jesc() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }

dt_string() {
    local f="$1"
    [ -r "$f" ] || return 0
    tr -d '\0' < "$f" 2>/dev/null || true
}

wanted() {
    [ -z "$ONLY" ] && return 0
    [ "$ONLY" = "$1" ]
}

# ---------------------------------------------------------------- 板卡信息
if [ "$SIM" -eq 1 ]; then
    BOARD_MODEL="Firefly RK3288 Board"
    BOARD_COMPAT="rockchip,rk3288-firefly"
    ARCH="armv7l"
    KREL="4.4.194"
    OS_NAME="Ubuntu 18.04.6 LTS"
    MEM_GB="1.9"
    NPROC=4
else
    BOARD_MODEL="$(dt_string /proc/device-tree/model)"
    BOARD_COMPAT="$(dt_string /proc/device-tree/compatible)"
    ARCH="$(uname -m)"
    KREL="$(uname -r)"
    OS_NAME=""
    if [ -r /etc/os-release ]; then
        # shellcheck disable=SC1091
        OS_NAME="$(. /etc/os-release; printf '%s' "${PRETTY_NAME:-}")"
    fi
    MEM_GB=""
    [ -r /proc/meminfo ] && MEM_GB="$(awk '/MemTotal/{printf "%.1f",$2/1024/1024}' /proc/meminfo)"
    NPROC="$(nproc 2>/dev/null || echo '?')"
fi

echo
echo "${C_C}===== RK3288 兼容性检查 =====${C_0}"
[ "$SIM" -eq 1 ] && printf '  %s（--simulate：下面是假数据，只用于预览输出）%s\n' "$C_Y" "$C_0"
echo

section "0. 板卡与系统"
printf '  型号     : %s\n' "${BOARD_MODEL:-读不到 /proc/device-tree/model}"
printf '  兼容串   : %s\n' "${BOARD_COMPAT:-（空）}"
printf '  架构     : %s\n' "$ARCH"
printf '  系统     : %s / 内核 %s\n' "${OS_NAME:-未知}" "$KREL"
printf '  内存     : %s GB\n' "${MEM_GB:-未知}"

if [ "$SIM" -eq 1 ]; then
    printf '  最高温度 : 52.0 ℃\n'
else
    TEMP_MAX=""
    for z in /sys/class/thermal/thermal_zone*/temp; do
        [ -r "$z" ] || continue
        t=$(cat "$z" 2>/dev/null || echo "")
        case "$t" in ''|*[!0-9]*) continue ;; esac
        [ -z "$TEMP_MAX" ] || [ "$t" -gt "$TEMP_MAX" ] && TEMP_MAX="$t"
    done
    if [ -n "${TEMP_MAX:-}" ]; then
        printf '  最高温度 : %d.%d ℃\n' $((TEMP_MAX/1000)) $((TEMP_MAX%1000/100))
    else
        printf '  最高温度 : 读不到\n'
    fi
fi

# 是不是 RK3288：设备树最可靠，cpuinfo 的 Hardware 行兜底
IS_RK3288=0
case "$(printf '%s %s' "$BOARD_MODEL" "$BOARD_COMPAT")" in
    *rk3288*|*RK3288*) IS_RK3288=1 ;;
esac
[ "$SIM" -eq 1 ] && IS_RK3288=1

if [ "$IS_RK3288" -eq 1 ]; then
    res "板卡识别" "PASS" "RK3288（Cortex-A17 ×4，32 位）"
else
    res "板卡识别" "WARN" "没读到 rk3288（model='${BOARD_MODEL}'），下面按 armv7l 通用设备继续"
fi

case "$ARCH" in
    armv7l|armv8l)
        res "指令集" "PASS" "$ARCH（32 位 ARM，PyTorch 官方不支持）" ;;
    aarch64)
        res "指令集" "WARN" "这是 aarch64 —— 更像 RK3399/RK3588，请用 rk3588-check.sh" ;;
    *)
        res "指令集" "WARN" "$ARCH（不是 armv7l，本脚本的结论不适用）" ;;
esac

# ---------------------------------------------------------------- CPU
if wanted cpu; then
    section "1. CPU"
    res "核心数" "PASS" "${NPROC} 核"

    if [ "$SIM" -eq 1 ]; then
        info "最大频率: cpu0-3@1800MHz（Cortex-A17）"
        res "CPU 整数性能" "PASS" "约 4×A17@1.8GHz，BogoMIPS ≈ 48"
    else
        line=""
        for c in /sys/devices/system/cpu/cpu[0-9]*/cpufreq/cpuinfo_max_freq; do
            [ -r "$c" ] || continue
            f=$(cat "$c" 2>/dev/null || echo 0)
            line="$line $(basename "$(dirname "$(dirname "$c")")"):$((f/1000))MHz"
        done
        [ -n "$line" ] && info "最大频率:$line"
        BOGO=$(awk -F: '/BogoMIPS/{gsub(/ /,"",$2); s+=$2} END{printf "%d", s}' /proc/cpuinfo 2>/dev/null || echo "")
        [ -n "${BOGO:-}" ] && res "BogoMIPS 合计" "PASS" "$BOGO"
    fi

    info "参考：A17×4 @1.8GHz 的 fp32 峰值约 57 GFLOPS；但在这台机器上，先要解决的是「有没有 torch 轮子」"
fi

# ---------------------------------------------------------------- GPU
if wanted gpu; then
    section "2. GPU（Mali-T764 / OpenCL）"

    info "Mali-T764：OpenGL ES 3.1 + OpenCL 1.1/1.2，没有 Vulkan，也没有 CUDA。"
    info "它只能通过 OpenCL 给 OpenCV 做图像预处理；ncnn 的 Vulkan 后端在这里用不了。"

    if [ "$SIM" -eq 1 ]; then
        res "Mali 设备节点" "PASS" "/dev/mali0"
        res "GPU 频率" "PASS" "当前 600 MHz"
    elif [ -e /dev/mali0 ]; then
        res "Mali 设备节点" "PASS" "/dev/mali0"
        GFREQ=""
        for d in /sys/class/devfreq/*.gpu /sys/class/devfreq/ffa30000.gpu; do
            [ -d "$d" ] || continue
            cur=$(cat "$d/cur_freq" 2>/dev/null || echo "")
            [ -n "$cur" ] && GFREQ="当前 $((cur/1000000)) MHz"
            break
        done
        res "GPU 频率" "PASS" "${GFREQ:-读不到 devfreq}"
    else
        res "Mali 设备节点" "FAIL" "没有 /dev/mali0"
        hint "Mali 内核驱动没起来：dmesg | grep -i mali；Firefly 的 4.4 内核默认带"
    fi

    if [ "$SIM" -eq 1 ]; then
        res "OpenCL 平台" "PASS" "ARM Platform / Mali-T764（OpenCL 1.1）"
    elif have clinfo; then
        if COUT=$(timeout 25 clinfo 2>/dev/null); then
            DEVN=$(printf '%s\n' "$COUT" | grep -a 'Device Name' | head -1 | sed 's/.*Device Name *//')
            DEVV=$(printf '%s\n' "$COUT" | grep -a 'Device Version' | head -1 | sed 's/.*Device Version *//')
            if [ -n "$DEVN" ]; then
                res "OpenCL 平台" "PASS" "${DEVN}${DEVV:+（$DEVV）}"
            else
                res "OpenCL 平台" "FAIL" "clinfo 在，但没列出设备"
                hint "看 ICD： ls /etc/OpenCL/vendors/ ；RK3288 的 libmali 要提供 mali.icd"
            fi
        else
            res "OpenCL 平台" "FAIL" "clinfo 执行失败"
            hint "sudo apt install clinfo ocl-icd-libopencl1"
        fi
    else
        res "OpenCL 平台" "WARN" "没装 clinfo（apt install clinfo）"
    fi

    # OpenCV 的 OpenCL 实测：系统 python3-opencv 一般有，pip 版在 armv7l 上装不到
    if [ "$SIM" -eq 1 ]; then
        res "OpenCV OpenCL" "PASS" "python3-opencv 4.2，Mali-T764（OpenCL 1.1）"
    elif [ "$BRIEF" -eq 0 ] && have python3; then
        if GJ=$(timeout 30 python3 - <<'PY' 2>/dev/null
import json
try:
    import cv2
    cv2.ocl.setUseOpenCL(True)
    d = {"cv2": cv2.__version__, "have": bool(cv2.ocl.haveOpenCL())}
    if d["have"]:
        try:
            d["device"] = cv2.ocl.Device_getDefault().name()
        except Exception:
            d["device"] = ""
    print(json.dumps(d))
except Exception as e:
    print(json.dumps({"error": str(e)}))
PY
        ); then
            case "$GJ" in
                *'"have": true'*)
                    DEV=$(printf '%s' "$GJ" | sed -n 's/.*"device": "\([^"]*\)".*/\1/p')
                    res "OpenCV OpenCL" "PASS" "cv2 可用 OpenCL${DEV:+（$DEV）}" ;;
                *)
                    res "OpenCV OpenCL" "WARN" "cv2 没有 OpenCL（或没装 python3-opencv）"
                    hint "sudo apt install python3-opencv；RK3288 上 pip 版 opencv 没有 armv7l 轮子" ;;
            esac
        else
            res "OpenCV OpenCL" "WARN" "取不到 cv2 信息"
        fi
    else
        res "OpenCV OpenCL" "WARN" "跳过实测（--brief 或没有 python3）"
    fi
fi

# ---------------------------------------------------------------- NPU
if wanted npu; then
    section "3. NPU"
    res "NPU" "NA" "RK3288 硬件没有 NPU（6 TOPS 是 RK3588 才有）"
    info "所以 RKNN / rknn-toolkit-lite2 这些都不适用，dmesg 里也不会有 rknpu。"
fi

# ---------------------------------------------------------------- LeRobot 可行性
section "4. LeRobot 可行性"

PY3=""
have python3 && PY3="$(command -v python3)"
if [ "$SIM" -eq 1 ]; then
    PVER="3.10.12"
    res "Python 版本" "WARN" "$PVER（LeRobot 要求 >= 3.12；系统源升不上去就得自己编译）"
elif [ -n "$PY3" ]; then
    PVER="$("$PY3" -c 'import sys;print("%d.%d.%d"%sys.version_info[:3])' 2>/dev/null || echo "?")"
    case "$PVER" in
        3.12*|3.13*|3.14*) res "Python 版本" "PASS" "$PVER" ;;
        *) res "Python 版本" "WARN" "$PVER（LeRobot 要求 >= 3.12；系统源升不上去就得自己编译）" ;;
    esac
else
    res "Python 版本" "WARN" "没有 python3"
fi

if [ "$SIM" -eq 1 ]; then
    res "PyTorch" "FAIL" "没有可用的 armv7l torch 轮子"
    hint "PyPI 上 torch 的 linux-armv7l 文件数 = 0；piwheels 对 torch 的构建是 skip(binary only)"
    hint "官方只发 x86_64 / aarch64；32 位 ARM Linux 没有官方支持"
elif [ -n "$PY3" ] && "$PY3" -c 'import torch' >/dev/null 2>&1; then
    TV="$($PY3 -c 'import torch;print(torch.__version__)' 2>/dev/null || echo '?')"
    res "PyTorch" "WARN" "居然能导入：$TV（自己编译的？lerobot 还要求 >=2.7，够不够自己核对）"
else
    res "PyTorch" "FAIL" "没有可用的 armv7l torch 轮子"
    hint "PyPI 上 torch 的 linux-armv7l 文件数 = 0；piwheels 对 torch 的构建是 skip(binary only)"
    hint "官方只发 x86_64 / aarch64；32 位 ARM Linux 没有官方支持"
fi

if [ "$SIM" -eq 0 ] && [ -n "$PY3" ] && "$PY3" -c 'import lerobot' >/dev/null 2>&1; then
    res "lerobot" "PASS" "已安装"
else
    res "lerobot" "FAIL" "装不上（依赖 torch）"
fi

res "结论" "FAIL" "本机不能跑 LeRobot"

echo
printf '  %s能做的：%s\n' "$C_C" "$C_0"
printf '    1) 把 LeRobot 放在 PC/服务器上，RK3288 只做相机/遥操作前端（gstreamer 推流或 USB 延长）\n'
printf '    2) 用 OpenCV + OpenCL 在板子上做轻量图像预处理/录像，再拷贝给 PC 训练\n'
printf '    3) 想在本机推理就得绕开 PyTorch：ncnn（CPU）或 ONNX Runtime 自己编，模型要小、实时性别期待\n'
printf '  %s换板建议：%s\n' "$C_C" "$C_0"
printf '    RK3399/RK3399Pro 是 aarch64，能装 aarch64 的 torch，走本工具箱的 Linux 主线；\n'
printf '    RK3588 才有 NPU，走 install-lerobot-rk3588.sh。\n'
printf '  细节见 docs/rk3288.md\n'

# ---------------------------------------------------------------- 汇总
echo
printf -- '------------------------------------------------------------------\n'
printf '  通过 %d   警告 %d   失败 %d   不适用 %d\n' "$PASS" "$WARN" "$FAIL" "$NA"
printf '  %sRK3288 不支持在本机跑 LeRobot；上面的替代路径是可行的。%s\n' "$C_Y" "$C_0"
echo

# ---------------------------------------------------------------- JSON
if [ -n "$JSON_OUT" ]; then
    mkdir -p "$(dirname "$JSON_OUT")" 2>/dev/null || true
    {
        printf '{\n'
        printf '  "board": "%s",\n' "$(jesc "${BOARD_MODEL:-unknown}")"
        printf '  "arch": "%s",\n' "$(jesc "$ARCH")"
        printf '  "kernel": "%s",\n' "$(jesc "$KREL")"
        printf '  "lerobot_supported": false,\n'
        printf '  "pass": %d, "warn": %d, "fail": %d, "na": %d,\n' "$PASS" "$WARN" "$FAIL" "$NA"
        printf '  "checks": [\n'
        first=1
        for row in "${ROWS[@]}"; do
            name="${row%%|*}"; rest="${row#*|}"; status="${rest%%|*}"; detail="${rest#*|}"
            [ "$first" -eq 1 ] || printf ',\n'
            first=0
            printf '    {"name": "%s", "status": "%s", "detail": "%s"}' \
                "$(jesc "$name")" "$(jesc "$status")" "$(jesc "$detail")"
        done
        printf '\n  ]\n}\n'
    } > "$JSON_OUT"
    echo "  JSON 已写入: $JSON_OUT"
fi

[ "$STRICT" -eq 1 ] && exit 1
exit 0
