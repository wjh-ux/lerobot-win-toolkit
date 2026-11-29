#!/usr/bin/env bash
#
# LeRobot 安装脚本 —— 正点原子 ATK-DLRK3588 / Rockchip RK3588（aarch64）
#
# 与 install-lerobot.sh 的区别，只有这台板子上才成立的几件事：
#   1) torch 用 PyPI 的 linux-aarch64 轮子，本身就是 CPU 版（没有 CUDA 这回事）；
#   2) 多一步装 RKNN 运行时（librknnrt.so + rknn-toolkit-lite2），NPU 才能用；
#   3) 多一步 OpenCL 核查（Mali-G610 只能通过 OpenCL 用，PyTorch 没有 Mali 后端）；
#   4) 镜像源、conda、Miniforge 全部换 aarch64 的地址；
#   5) 版本钉死成 torch 2.11.x：aarch64 的 torchcodec 只有 >=0.11 才有轮子，
#      而它要求 torch>=2.11；lerobot 又要求 torch<2.12。三个约束夹出来的唯一区间。
#
# 用法：
#   chmod +x install-lerobot-rk3588.sh
#   ./install-lerobot-rk3588.sh                 # 标准安装（CPU + NPU + OpenCL 核查）
#   ./install-lerobot-rk3588.sh --dry-run       # 只打印计划，不装
#   ./install-lerobot-rk3588.sh --no-npu        # 先不碰 NPU 运行时
#   ./install-lerobot-rk3588.sh --rknn 2.5.0    # 指定 RKNN 版本（默认 2.3.2）
#   ./install-lerobot-rk3588.sh --skip-apt      # 系统依赖已装好
#   ./install-lerobot-rk3588.sh --yes           # 非交互
#   ./install-lerobot-rk3588.sh --force         # 不是 RK3588 也继续（调试用）
#
# 已验证范围（如实写）：
#   - 本脚本的 apt/conda/pip/NPU 逻辑按 Rockchip 与正点原子官方文档写，
#     2026-11 在 x86 Windows 的 Git Bash 下做过 dry-run 与语法检查；
#   - 尚未在 ATK-DLRK3588 真板上跑完整安装。
#     真板跑完后请把 rk3588-check.sh 的输出贴回 README 的实测表。
#
# 关于三个引擎（先讲清楚，免得装完才发现预期不对）：
#   CPU  A76×4 + A55×4，LeRobot 的训练/控制/数据读写都在这里；
#   GPU  Mali-G610 MP4，只有 OpenCL/Vulkan 两条路，PyTorch 用不上；
#        本脚本负责把 OpenCL 打通并验证，OpenCV 预处理可以走它；
#   NPU  6 TOPS（3 核），跑 RKNN 模型。LeRobot 的策略要先导 ONNX 再转 RKNN，
#        转换工具在 rk3588/ 目录，不是装完就能直接加速 PyTorch。

set -euo pipefail

# ---------------------------------------------------------------- 默认参数
ENV_NAME="lerobot"
PY_VERSION="3.12"
EXTRAS="core_scripts,training,feetech"
INSTALL_DIR="${HOME}/lerobot"
DRY_RUN=0
FROM_PYPI=0
SKIP_APT=0
ASSUME_YES=0
FORCE=0
# auto=检测不到 RK3588 就跳过 NPU；1=强制装；0=不装
WITH_NPU="auto"
RKNN_VERSION="2.3.2"
REPO_URL=""
# aarch64 的 torch/torchvision 版本区间，理由见文件头
TORCH_SPEC=">=2.11,<2.12"
TV_SPEC=">=0.26,<0.27"

# ---------------------------------------------------------------- 输出
C_RESET=$'\033[0m'
C_RED=$'\033[31m'
C_GRN=$'\033[32m'
C_YEL=$'\033[33m'
C_CYN=$'\033[36m'
C_GRY=$'\033[90m'

STEP_NOW=0
STEP_TOTAL=8
FAILURES=0

section() { printf '\n%s== %s ==%s\n' "$C_CYN" "$1" "$C_RESET"; }
ok()      { printf '  %s[ OK ]%s  %s\n' "$C_GRN" "$C_RESET" "$1"; }
warn()    { printf '  %s[WARN]%s  %s\n' "$C_YEL" "$C_RESET" "$1"; }
err()     { printf '  %s[FAIL]%s  %s\n' "$C_RED" "$C_RESET" "$1"; FAILURES=$((FAILURES+1)); }
info()    { printf '          %s\n' "$C_GRY$1$C_RESET"; }
die()     { printf '\n  %s[中止]%s %s\n\n' "$C_RED" "$C_RESET" "$1"; exit 1; }

step() {
    STEP_NOW=$((STEP_NOW+1))
    local pct=$((STEP_NOW*100/STEP_TOTAL))
    local filled=$((pct*20/100))
    local bar_empty bar
    bar_empty=$(printf '%*s' $((20-filled)) '' | tr ' ' '-')
    bar="$(printf '%*s' "$filled" '' | tr ' ' '#')${bar_empty}"
    printf '\n  %s第 %d/%d 步%s  [%s] %3d%%  %s\n' "$C_CYN" "$STEP_NOW" "$STEP_TOTAL" "$C_RESET" "$bar" "$pct" "$1"
    printf '  %s\n' "$(printf '%.0s-' {1..70})"
}

run() {
    # 回显时给带 shell 特殊字符的参数补引号，否则用户照抄会把 > 当重定向
    local disp="" a
    for a in "$@"; do
        case "$a" in
            *' '*|*'>'*|*'<'*|*'|'*|*'&'*|*';'*|*'$'*|*'"'*|*'*'*|*'?'*|*'('*|*')'*)
                disp="$disp '$(printf '%s' "$a" | sed "s/'/'\\\\''/g")'" ;;
            *) disp="$disp $a" ;;
        esac
    done
    printf '  %s>%s%s\n' "$C_GRY" "$disp" "$C_RESET"
    if [ "$DRY_RUN" -eq 1 ]; then return 0; fi
    "$@"
}

# ---------------------------------------------------------------- HTTP 工具
HTTP_TOOL=""
for c in curl wget python3; do
    command -v "$c" >/dev/null 2>&1 && { HTTP_TOOL="$c"; break; }
done
[ -n "$HTTP_TOOL" ] || { echo "需要 curl / wget / python3 其中之一" >&2; exit 1; }

http_length() {
    local url="$1"
    case "$HTTP_TOOL" in
        curl) curl -sIL -m 20 "$url" 2>/dev/null \
                | awk 'BEGIN{IGNORECASE=1}/^content-length:/{v=$2}END{gsub(/\r/,"",v);print v+0}' ;;
        wget) wget --spider --server-response --timeout=20 "$url" 2>&1 \
                | awk 'BEGIN{IGNORECASE=1}/[Cc]ontent-[Ll]ength:/{v=$2}END{gsub(/\r/,"",v);print v+0}' ;;
        *)    python3 -c 'import sys,urllib.request
try:
    print(urllib.request.urlopen(sys.argv[1],timeout=20).headers.get("Content-Length") or 0)
except Exception:
    print(0)' "$url" 2>/dev/null ;;
    esac
}

http_get() {
    local url="$1" out="$2"
    case "$HTTP_TOOL" in
        curl)
            curl -L -f -sS -o "$out" "$url" && return 0
            # curl 常见失败是证书链/代理；python3 走系统证书，往往还能下
            if command -v python3 >/dev/null 2>&1; then
                python3 -c 'import sys,urllib.request,shutil
with urllib.request.urlopen(sys.argv[1],timeout=120) as r, open(sys.argv[2],"wb") as f:
    shutil.copyfileobj(r,f)' "$url" "$out"
                return $?
            fi
            return 1 ;;
        wget)
            wget -q -O "$out" "$url" && return 0
            if command -v python3 >/dev/null 2>&1; then
                python3 -c 'import sys,urllib.request,shutil
with urllib.request.urlopen(sys.argv[1],timeout=120) as r, open(sys.argv[2],"wb") as f:
    shutil.copyfileobj(r,f)' "$url" "$out"
                return $?
            fi
            return 1 ;;
        *)    python3 -c 'import sys,urllib.request,shutil
with urllib.request.urlopen(sys.argv[1],timeout=120) as r, open(sys.argv[2],"wb") as f:
    shutil.copyfileobj(r,f)' "$url" "$out" ;;
    esac
}

fetch() {
    local url="$1" out="$2" total=0 size=0 pct=0 spd=0 start
    if [ "$DRY_RUN" -eq 1 ]; then
        printf '  %s> [%s] %s -> %s%s\n' "$C_GRY" "$HTTP_TOOL" "$url" "$out" "$C_RESET"
        return 0
    fi
    total=$(http_length "$url" || echo 0)
    start=$(date +%s)
    http_get "$url" "$out" &
    local pid=$!
    while kill -0 "$pid" 2>/dev/null; do
        sleep 1
        if [ -f "$out" ]; then size=$(stat -c %s "$out" 2>/dev/null || echo 0); fi
        local now elapsed
        now=$(date +%s); elapsed=$((now-start))
        [ "$elapsed" -lt 1 ] && elapsed=1
        spd=$((size/elapsed))
        if [ "$total" -gt 0 ]; then
            pct=$((size*100/total))
            printf '\r    下载 %3d%%  %6.1f / %6.1f MB  %5.2f MB/s' \
                "$pct" "$(awk "BEGIN{print $size/1048576}")" "$(awk "BEGIN{print $total/1048576}")" \
                "$(awk "BEGIN{print $spd/1048576}")"
        else
            printf '\r    下载 %6.1f MB  %5.2f MB/s' \
                "$(awk "BEGIN{print $size/1048576}")" "$(awk "BEGIN{print $spd/1048576}")"
        fi
    done
    wait "$pid" || { printf '\n'; warn "下载失败: $url"; return 1; }
    printf '\r%*s\r' 70 ''
    ok "已下载 $(awk "BEGIN{printf \"%.1f\", $(stat -c %s "$out" 2>/dev/null || echo 0)/1048576}") MB"
}

http_text() {
    local url="$1"
    case "$HTTP_TOOL" in
        curl) curl -sSL -m 40 "$url" 2>/dev/null ;;
        wget) wget -q -O - --timeout=40 "$url" 2>/dev/null ;;
        *)    python3 -c 'import sys,urllib.request
try:
    print(urllib.request.urlopen(sys.argv[1],timeout=40).read().decode("utf-8","replace"))
except Exception:
    pass' "$url" 2>/dev/null ;;
    esac
}

probe() {
    local url="$1" code
    case "$HTTP_TOOL" in
        curl)
            code=$(curl -sS -o /dev/null -w '%{http_code}' -m 10 -g "$url" 2>/dev/null || echo 000)
            case "$code" in 2*|3*) return 0 ;; esac
            ;;
        wget)
            wget -q --spider --timeout=10 "$url" >/dev/null 2>&1 && return 0
            ;;
        *)
            python3 -c 'import sys,urllib.request
try:
    urllib.request.urlopen(sys.argv[1],timeout=10); sys.exit(0)
except Exception:
    sys.exit(1)' "$url" >/dev/null 2>&1 && return 0
            ;;
    esac

    # 兜底：curl/wget 因为证书链或代理失败时，python3 往往还能通
    if [ "$HTTP_TOOL" != "python3" ] && command -v python3 >/dev/null 2>&1; then
        python3 -c 'import sys,urllib.request
try:
    urllib.request.urlopen(sys.argv[1],timeout=10); sys.exit(0)
except Exception:
    sys.exit(1)' "$url" >/dev/null 2>&1 && return 0
    fi
    return 1
}

# ---------------------------------------------------------------- 参数解析
while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run)     DRY_RUN=1 ;;
        --from-pypi)   FROM_PYPI=1 ;;
        --skip-apt)    SKIP_APT=1 ;;
        --yes|-y)      ASSUME_YES=1 ;;
        --force)       FORCE=1 ;;
        --no-npu)      WITH_NPU=0 ;;
        --with-npu)    WITH_NPU=1 ;;
        --rknn)        RKNN_VERSION="$2"; shift ;;
        --repo)        REPO_URL="$2"; shift ;;
        --env)         ENV_NAME="$2"; shift ;;
        --python)      PY_VERSION="$2"; shift ;;
        --extras)      EXTRAS="$2"; shift ;;
        --dir)         INSTALL_DIR="$2"; shift ;;
        --torch)       TORCH_SPEC="$2"; shift ;;
        -h|--help)     awk 'NR>1 && /^#/ {sub(/^# ?/,""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
        *) die "不认识的参数: $1（用 --help 看用法）" ;;
    esac
    shift
done

if [ "$SKIP_APT" -eq 1 ]; then
    STEP_TOTAL=$((STEP_TOTAL-1))
fi

# ---------------------------------------------------------------- 板卡识别
dt_string() {
    # 设备树里的字符串带结尾 \0，tr 掉；文件不存在就是空
    local f="$1"
    [ -r "$f" ] || return 0
    tr -d '\0' < "$f" 2>/dev/null || true
}

BOARD_MODEL="$(dt_string /proc/device-tree/model)"
BOARD_COMPAT="$(dt_string /proc/device-tree/compatible)"
BOARD_VENDOR="通用 RK3588"

case "$(printf '%s %s' "$BOARD_MODEL" "$BOARD_COMPAT")" in
    *ATK*|*atk*|*DLRK*|*dlrk*|*正点原子*|*ALIENTEK*|*alientek*)
        BOARD_VENDOR="正点原子 ALIENTEK" ;;
esac

is_rk3588() {
    case "$(printf '%s %s' "$BOARD_MODEL" "$BOARD_COMPAT")" in
        *rk3588*|*RK3588*) return 0 ;;
    esac
    # 有些厂商的内核不把型号写全，cpuinfo 里有 Hardware 行
    grep -aiq 'rk3588' /proc/cpuinfo 2>/dev/null && return 0
    # 最后一条：NPU 设备节点在，基本就是 RK3588/RK3576 这一代
    [ -e /dev/rknpu ] && return 0
    return 1
}

# ---------------------------------------------------------------- 镜像表
PIP_MIRRORS=(
    "https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple"
    "https://mirrors.aliyun.com/pypi/simple"
    "https://mirrors.cloud.tencent.com/pypi/simple"
    "https://pypi.mirrors.ustc.edu.cn/simple"
    "https://pypi.org/simple"
)

CONDA_CHANNELS=(
    "https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main"
    "https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/conda-forge"
    ""   # 空字符串 = 默认源
)

GIT_URLS=(
    "https://gh-proxy.com/https://github.com/huggingface/lerobot.git"
    "https://ghfast.top/https://github.com/huggingface/lerobot.git"
    "https://github.com/huggingface/lerobot.git"
)

if [ -n "$REPO_URL" ]; then
    GIT_URLS=("$REPO_URL")
fi

# aarch64 的 Miniforge：文件名和 x86 版不一样，抄错会下载到一个 HTML 错误页
MINIFORGE_URLS=(
    "https://mirrors.tuna.tsinghua.edu.cn/github-release/conda-forge/miniforge/LatestRelease/Miniforge3-Linux-aarch64.sh"
    "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-aarch64.sh"
)

# RKNN 运行时：Rockchip 把 .so 直接放在仓库里，按 tag 取
rknn_runtime_urls() {
    local v="$1"
    printf '%s\n' \
        "https://gh-proxy.com/https://raw.githubusercontent.com/airockchip/rknn-toolkit2/v${v}/rknpu2/runtime/Linux/librknn_api/aarch64/librknnrt.so" \
        "https://ghfast.top/https://raw.githubusercontent.com/airockchip/rknn-toolkit2/v${v}/rknpu2/runtime/Linux/librknn_api/aarch64/librknnrt.so" \
        "https://raw.githubusercontent.com/airockchip/rknn-toolkit2/v${v}/rknpu2/runtime/Linux/librknn_api/aarch64/librknnrt.so"
}

# ================================================================ 0. 环境识别
section "0. 环境识别"

[ "$(uname -s)" = "Linux" ] || {
    if [ "$FORCE" -eq 1 ]; then
        warn "当前不是 Linux（$(uname -s)），--force 继续，仅用于 dry-run 调试"
    else
        die "这个脚本只用于 Linux。Windows 用 lerobot.bat，x86 Linux 用 install-lerobot.sh"
    fi
}

DISTRO_ID=""; DISTRO_NAME=""
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    DISTRO_ID="${ID:-unknown}"
    DISTRO_NAME="${PRETTY_NAME:-$DISTRO_ID}"
fi
ok "发行版: ${DISTRO_NAME:-未知}"

ARCH="$(uname -m)"
case "$ARCH" in
    armv7l|armv8l)
        die "这是 32 位 ARM（$ARCH）。PyTorch 没有 armv7l 轮子，LeRobot 装不上；跑 ./rk3288-check.sh 看判定，或看 docs/rk3288.md" ;;
esac
if [ "$ARCH" = "aarch64" ]; then
    ok "架构: aarch64"
else
    if [ "$FORCE" -eq 1 ]; then
        warn "架构是 $ARCH，不是 aarch64 —— 本脚本的 aarch64 轮子选择会不适用"
    else
        die "这个脚本是给 aarch64 的 RK3588 写的；x86 请用 install-lerobot.sh（加 --force 可强行继续）"
    fi
fi

case "$DISTRO_ID" in
    ubuntu|debian|linuxmint|pop|kali)
        ok "apt 系发行版，继续" ;;
    *)
        warn "脚本按 Ubuntu/Debian 写，当前是 ${DISTRO_ID:-unknown}，系统依赖那步可能失败" ;;
esac

if is_rk3588; then
    ok "板卡: ${BOARD_MODEL:-Rockchip RK3588}（${BOARD_VENDOR}）"
    [ -n "$BOARD_COMPAT" ] && info "compatible: $BOARD_COMPAT"
else
    if [ "$FORCE" -eq 1 ]; then
        warn "没识别出 RK3588（model='${BOARD_MODEL}'），--force 继续；NPU/GPU 检查会全部是 WARN"
    else
        die "没识别出 RK3588（model='${BOARD_MODEL}'）。确认是 RK3588 板子可加 --force"
    fi
fi

[ -r /proc/meminfo ] && ok "内存: $(awk '/MemTotal/{printf "%.1f GB",$2/1024/1024}' /proc/meminfo)"
[ -r /proc/version ] && info "$(cut -c1-90 /proc/version)"

FREE_GB=$(df -Pk "$HOME" 2>/dev/null | awk 'NR==2{printf "%d",$4/1024/1024}')
if [ -n "${FREE_GB:-}" ] && [ "$FREE_GB" -lt 12 ]; then
    warn "家目录只剩 ${FREE_GB} GB，装完 torch + lerobot 大约要 8-10 GB，建议先清空间"
fi

# 内核 5.10 是 Rockchip 的常规版本；6.x 多半是 mainline，NPU 驱动可能没编进去
KREL="$(uname -r)"
case "$KREL" in
    5.10*|5.15*|6.1*) info "内核 $KREL（Rockchip 厂商内核，NPU 驱动通常在）" ;;
    *) warn "内核 $KREL 不是常见的 Rockchip 厂商内核版本，NPU 驱动可能缺失" ;;
esac

if [ "$DRY_RUN" -eq 1 ]; then
    warn "DryRun 模式：只打印命令，不执行安装"
fi

# ================================================================ 1. 系统依赖
if [ "$SKIP_APT" -eq 1 ]; then
    section "1. 系统依赖（--skip-apt 跳过）"
else
    step "系统依赖（apt，aarch64）"
    # 必需：编译 PyAV / 运行 torch 需要的运行时
    APT_PKGS=(build-essential cmake pkg-config git curl wget ca-certificates
              python3-dev python3-venv
              libgomp1 libatomic1
              libavformat-dev libavcodec-dev libavdevice-dev libavutil-dev
              libswscale-dev libswresample-dev libavfilter-dev
              libgl1 libglib2.0-0 libsm6 libxext6 libxrender1
              v4l-utils usbutils)
    # 可选：GPU 检查、系统 ffmpeg。装不上不影响 LeRobot 本体
    OPT_PKGS=(clinfo ocl-icd-libopencl1 ffmpeg)

    SUDO=""
    if [ "$(id -u)" -eq 0 ]; then
        ok "以 root 运行，不需要 sudo"
    elif command -v sudo >/dev/null 2>&1; then
        if sudo -n true 2>/dev/null; then
            SUDO="sudo"
            ok "sudo 免密可用"
        else
            warn "sudo 需要密码，跳过自动装系统依赖"
            info "先在本终端执行一次  sudo -v  再重跑；或手动安装后 --skip-apt"
        fi
    else
        warn "不是 root 也没有 sudo，跳过系统依赖"
    fi

    if [ -n "$SUDO" ]; then
        run $SUDO apt-get update -qq || warn "apt-get update 失败"
        if run $SUDO apt-get install -y "${APT_PKGS[@]}"; then
            ok "系统依赖就绪"
        else
            err "系统依赖安装失败（后面编译 av 可能失败）"
        fi
        if run $SUDO apt-get install -y "${OPT_PKGS[@]}"; then
            ok "可选依赖就绪（clinfo / ffmpeg）"
        else
            warn "可选依赖没装上，GPU 检查与系统 ffmpeg 会缺"
        fi
    fi
fi

# ================================================================ 2. conda
step "conda 环境 [$ENV_NAME]"

CONDA_BIN=""
if command -v conda >/dev/null 2>&1; then
    CONDA_BIN="$(command -v conda)"
elif [ -x "${HOME}/miniforge3/bin/conda" ]; then
    CONDA_BIN="${HOME}/miniforge3/bin/conda"
elif [ -x "${HOME}/miniconda3/bin/conda" ]; then
    CONDA_BIN="${HOME}/miniconda3/bin/conda"
fi

if [ -z "$CONDA_BIN" ]; then
    warn "没找到 conda，尝试安装 Miniforge（aarch64 版）"
    TMP_INSTALLER="/tmp/miniforge-aarch64.sh"
    GOT=0
    for u in "${MINIFORGE_URLS[@]}"; do
        probe "$u" || { info "不通: $u"; continue; }
        if fetch "$u" "$TMP_INSTALLER"; then GOT=1; break; fi
    done
    if [ "$GOT" -eq 0 ]; then
        if [ "$DRY_RUN" -eq 1 ]; then
            warn "DryRun：Miniforge 源都探测不到，正式运行时这里会重试"
            CONDA_BIN="conda"
        else
            die "所有 Miniforge 源都不通（检查网络，或先手动装好 conda）"
        fi
    elif [ "$DRY_RUN" -eq 0 ]; then
        # 下到的若不是 shell 脚本（镜像返回 HTML），这里会立刻失败
        head -n1 "$TMP_INSTALLER" | grep -q '^#!' || die "下载到的不是安装脚本：$TMP_INSTALLER"
        bash "$TMP_INSTALLER" -b -p "${HOME}/miniforge3"
        CONDA_BIN="${HOME}/miniforge3/bin/conda"
    else
        run bash "$TMP_INSTALLER" -b -p "${HOME}/miniforge3"
        CONDA_BIN="conda"
    fi
fi
ok "conda: $CONDA_BIN"

conda_env_path() {
    local name="$1" guess
    guess="$(cd "$(dirname "$CONDA_BIN")/.." 2>/dev/null && pwd)/envs/${name}"
    if [ -x "${guess}/bin/python" ]; then
        printf '%s\n' "$guess"
        return 0
    fi
    if command -v python3 >/dev/null 2>&1; then
        "$CONDA_BIN" env list --json 2>/dev/null | python3 -c '
import json, sys
name = sys.argv[1]
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
for p in data.get("envs", []):
    if p.rstrip("/").endswith("/envs/" + name):
        print(p)
        break
' "$name"
    fi
}

ENV_PREFIX=""
if [ "$DRY_RUN" -eq 0 ]; then
    ENV_PREFIX="$(conda_env_path "$ENV_NAME" || true)"
fi

if [ -n "$ENV_PREFIX" ] && [ -x "$ENV_PREFIX/bin/python" ]; then
    ok "环境已存在: $ENV_PREFIX"
else
    CREATED=0
    for ch in "${CONDA_CHANNELS[@]}"; do
        if [ -n "$ch" ]; then
            info "尝试渠道: $ch"
            if run "$CONDA_BIN" create -y -n "$ENV_NAME" "python=${PY_VERSION}" --override-channels -c "$ch"; then
                CREATED=1; break
            fi
            warn "渠道失败: $ch"
        else
            info "尝试默认源"
            if run "$CONDA_BIN" create -y -n "$ENV_NAME" "python=${PY_VERSION}"; then
                CREATED=1; break
            fi
            warn "默认源也失败"
        fi
    done
    [ "$CREATED" -eq 1 ] || die "所有 conda 渠道都建不了环境"

    if [ "$DRY_RUN" -eq 0 ]; then
        ENV_PREFIX="$(conda_env_path "$ENV_NAME" || true)"
    else
        ENV_PREFIX="${HOME}/miniforge3/envs/${ENV_NAME}"
    fi
    [ -n "$ENV_PREFIX" ] || die "建完环境却找不到路径，请手工检查 conda env list"
    ok "已创建 $ENV_PREFIX"
fi

PY_BIN="${ENV_PREFIX}/bin/python"
if [ "$DRY_RUN" -eq 0 ] && [ ! -x "$PY_BIN" ]; then die "找不到 $PY_BIN"; fi

export PYTHONNOUSERSITE=1
if [ "$DRY_RUN" -eq 0 ]; then
    "$CONDA_BIN" env config vars set -n "$ENV_NAME" PYTHONNOUSERSITE=1 >/dev/null 2>&1 || true
    ok "已屏蔽用户级 site-packages"
fi

# ================================================================ 3. pip 镜像
step "探测 pip 镜像（国内优先，不通降级）"

PIP_OK=()
for m in "${PIP_MIRRORS[@]}"; do
    if probe "${m%/}/pip/"; then
        ok "$m"
        PIP_OK+=("$m")
    else
        info "不通，跳过: $m"
    fi
done
[ "${#PIP_OK[@]}" -gt 0 ] || die "所有 pip 镜像都不通"

pip_try() {
    for m in "${PIP_OK[@]}"; do
        if run "$PY_BIN" -m pip "$@" --index-url "$m" --disable-pip-version-check --no-warn-script-location; then
            return 0
        fi
        warn "在 $m 上失败，换下一个"
    done
    return 1
}

info "升级 pip / setuptools / wheel"
pip_try install --upgrade pip setuptools wheel || die "pip 无法从任何镜像升级"

# ================================================================ 4. PyTorch
step "PyTorch（aarch64 CPU 轮子，约 420 MB）"

# RK3588 上没有 CUDA，PyPI 的 linux-aarch64 torch 就是纯 CPU 版；
# 不需要 pytorch.org 的 cpu 索引，也不需要 --no-deps 省 CUDA 包。
info "版本区间: torch${TORCH_SPEC} / torchvision${TV_SPEC}"
info "钉这个区间的原因：aarch64 的 torchcodec 从 0.11 才有轮子，要求 torch>=2.11；"
info "                  lerobot 要求 torch<2.12 —— 两头一夹只剩 2.11.x"

TORCH_OK=0
for m in "${PIP_OK[@]}"; do
    if run "$PY_BIN" -m pip install "torch${TORCH_SPEC}" "torchvision${TV_SPEC}" \
            --index-url "$m" --disable-pip-version-check --no-warn-script-location; then
        TORCH_OK=1; break
    fi
    warn "在 $m 上装 torch 失败，换下一个"
done

if [ "$TORCH_OK" -eq 1 ]; then
    if [ "$DRY_RUN" -eq 0 ]; then
        if TVER="$("$PY_BIN" -c 'import torch;print(torch.__version__)' 2>/tmp/torch-import.err)"; then
            ok "torch $TVER"
            info "线程数（torch 默认）: $("$PY_BIN" -c 'import torch;print(torch.get_num_threads())' 2>/dev/null || echo '未知')"
        else
            warn "torch 装上了，但 import 失败："
            head -3 /tmp/torch-import.err 2>/dev/null | sed 's/^/          /'
            info "若是 GLIBCXX_3.4.xx not found：系统 libstdc++ 太旧（Ubuntu 20.04 常见）"
            info "  办法一： sudo apt install --only-upgrade libstdc++6"
            info "  办法二： 换 Ubuntu 22.04 的正点原子镜像"
        fi
    else
        ok "（DryRun）会安装 torch${TORCH_SPEC}"
    fi
else
    err "torch 安装失败"
    info "手动重试： $PY_BIN -m pip install torch${TORCH_SPEC} torchvision${TV_SPEC}"
fi

# ================================================================ 5. ffmpeg
step "安装 ffmpeg（TorchCodec / PyAV 解码视频用）"

# 必须用 conda-forge 的 ffmpeg：aarch64 的 torchcodec 轮子按 ffmpeg 7/8 编译，
# 系统自带的 ffmpeg 4.x 少了 libavcodec.so.62，import torchcodec 会直接报错。
FFMPEG_OK=0
for ch in "${CONDA_CHANNELS[@]}"; do
    if [ -n "$ch" ]; then
        if run "$CONDA_BIN" install -y -n "$ENV_NAME" ffmpeg --override-channels -c "$ch"; then
            FFMPEG_OK=1; break
        fi
    else
        if run "$CONDA_BIN" install -y -n "$ENV_NAME" ffmpeg -c conda-forge; then
            FFMPEG_OK=1; break
        fi
    fi
done

if [ "$FFMPEG_OK" -eq 1 ]; then
    if [ "$DRY_RUN" -eq 0 ] && [ -x "${ENV_PREFIX}/bin/ffmpeg" ]; then
        ok "ffmpeg: $("${ENV_PREFIX}/bin/ffmpeg" -hide_banner -version 2>/dev/null | head -1)"
        case "$("${ENV_PREFIX}/bin/ffmpeg" -hide_banner -encoders 2>/dev/null || true)" in
            *libx264*)   info "编码器: libx264 可用" ;;
            *libsvtav1*) info "编码器: 无 libx264，有 libsvtav1（LeRobot 默认也是 AV1，不影响录制）" ;;
            *)           warn "既没有 libx264 也没有 libsvtav1，录制可能失败" ;;
        esac
    else
        warn "没在环境里找到 ffmpeg，稍后自检确认"
    fi
else
    err "ffmpeg 安装失败（录制/训练会出问题）"
fi

# ================================================================ 6. 源码
step "获取 lerobot 源码"

SRC_OK=0

# 从 pip 镜像的 simple 索引里挑最新的 sdist
fetch_sdist() {
    local m html sdist abs tmp extracted
    for m in "${PIP_OK[@]}"; do
        info "在 $m 上找 sdist"
        html=$(http_text "${m%/}/lerobot/" || true)
        [ -n "$html" ] || { info "  这个镜像没有 lerobot 页"; continue; }
        sdist=$(printf '%s' "$html" \
            | grep -o 'href="[^"]*\.tar\.gz[^"]*"' \
            | sed 's/^href="//; s/".*$//; s/#.*//' \
            | awk -F/ '{print $NF"\t"$0}' \
            | sort -uV \
            | tail -1 | cut -f2-)
        [ -n "$sdist" ] || { info "  没找到 tar.gz"; continue; }
        case "$sdist" in
            http*) abs="$sdist" ;;
            *)     abs="${m%/}/lerobot/${sdist}" ;;
        esac
        tmp="/tmp/lerobot-sdist.tar.gz"
        fetch "$abs" "$tmp" || continue
        if [ "$DRY_RUN" -eq 1 ]; then
            ok "（DryRun）会取该 sdist"
            return 0
        fi
        rm -rf "$INSTALL_DIR"
        mkdir -p "$(dirname "$INSTALL_DIR")"
        rm -rf /tmp/lr-extract && mkdir -p /tmp/lr-extract
        tar -xzf "$tmp" -C /tmp/lr-extract
        extracted=$(find /tmp/lr-extract -maxdepth 1 -type d -name 'lerobot-*' | head -1)
        if [ -n "$extracted" ] && [ -f "$extracted/pyproject.toml" ]; then
            mv "$extracted" "$INSTALL_DIR"
            ok "sdist 就位: $INSTALL_DIR"
            return 0
        fi
        warn "解压结果不对，换下一个镜像"
    done
    return 1
}

if [ "$FROM_PYPI" -eq 1 ]; then
    info "--from-pypi：跳过 git，直接从 pip 镜像取 sdist"
    fetch_sdist && SRC_OK=1
else
    if [ -d "${INSTALL_DIR}/.git" ]; then
        ok "已存在 git 仓库: $INSTALL_DIR"
        run git -C "$INSTALL_DIR" pull --ff-only || warn "git pull 失败，继续用现有代码"
        SRC_OK=1
    else
        for u in "${GIT_URLS[@]}"; do
            info "尝试 $u"
            if run git clone --depth 1 "$u" "$INSTALL_DIR"; then
                if [ "$DRY_RUN" -eq 1 ] || [ -f "${INSTALL_DIR}/pyproject.toml" ]; then
                    ok "克隆成功"
                    SRC_OK=1; break
                fi
            fi
            warn "失败，换下一个"
            rm -rf "$INSTALL_DIR"
        done
        if [ "$SRC_OK" -eq 0 ]; then
            warn "所有 git 源都不通，启用 PyPI sdist 兜底"
            fetch_sdist && SRC_OK=1
        fi
    fi
fi

[ "$SRC_OK" -eq 1 ] || die "拿不到 lerobot 源码"

# ================================================================ 7. 安装
step "编辑模式安装 lerobot"

install_spec() {
    local spec="$1" m
    for m in "${PIP_OK[@]}"; do
        if [ "$DRY_RUN" -eq 1 ]; then
            # DryRun 下源码目录还没被 clone 出来，不能 cd
            run "$PY_BIN" -m pip install -e "$spec" --no-input --index-url "$m" \
                --disable-pip-version-check --no-warn-script-location
            return 0
        fi
        if ( cd "$INSTALL_DIR" && run "$PY_BIN" -m pip install -e "$spec" --no-input --index-url "$m" \
                --disable-pip-version-check --no-warn-script-location ); then
            return 0
        fi
        warn "在 $m 上失败，换下一个"
    done
    return 1
}

info "安装目标: .[${EXTRAS}]"
if install_spec ".[${EXTRAS}]"; then
    ok "lerobot 安装完成"
else
    # 完整 extras 里 viz（rerun / foxglove）在 aarch64 上偶尔缺轮子，
    # 退到核心集合还能录制+训练，不影响主流程
    warn "完整 extras 失败，回退到核心集合 dataset,hardware,feetech"
    if install_spec ".[dataset,hardware,feetech]"; then
        ok "lerobot 安装完成（精简 extras）"
        info "viz 相关（rerun 可视化）后面可以单独补："
        info "  $PY_BIN -m pip install 'rerun-sdk' 'foxglove-sdk'"
    else
        err "lerobot 安装失败"
        info "手动重试: cd $INSTALL_DIR && $PY_BIN -m pip install -e \".[dataset,hardware,feetech]\""
    fi
fi

# ONNX 工具：export_onnx.py 用它做校验，板子上也能先导出来再拷去 PC 转 RKNN。
# 装不上不影响主流程（导出会跳过 onnxruntime 数值对比）。
info "安装 ONNX 工具（导出/校验用）"
if pip_try install onnx onnxruntime; then
    ok "onnx / onnxruntime 就位"
else
    warn "onnx / onnxruntime 没装上，导出仍可跑，只是不做数值校验"
fi

# ================================================================ 8. NPU 运行时
step "NPU 运行时（librknnrt + rknn-toolkit-lite2）"

NPU_WANT=0
case "$WITH_NPU" in
    0) NPU_WANT=0; info "--no-npu：跳过" ;;
    1) NPU_WANT=1 ;;
    *) if is_rk3588; then NPU_WANT=1; else NPU_WANT=0; fi ;;
esac

RKNN_RT_PATH=""
RKNN_RT_VER=""

rknn_rt_file() {
    local f
    for f in /usr/lib/librknnrt.so /usr/lib/aarch64-linux-gnu/librknnrt.so /usr/local/lib/librknnrt.so; do
        [ -f "$f" ] && { printf '%s\n' "$f"; return 0; }
    done
    return 1
}

rknn_rt_version() {
    local f v
    f=$(rknn_rt_file) || return 1
    [ -n "$f" ] || return 1
    # 只认 "librknnrt version: 2.3.2" 这一行。
    # 不能用"抓文件里所有 x.y.z 取最大"：.so 里还夹着第三方库的版本串（3.4.20 之类），
    # 会把它当成运行时版本，然后误判成"已是最新"而跳过安装。
    v=$(tr -c '[:print:]' '\n' < "$f" 2>/dev/null \
        | grep -oE 'librknnrt version: *[0-9]+\.[0-9]+\.[0-9]+' \
        | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | tail -1 || true)
    [ -n "$v" ] && printf '%s\n' "$v"
}

ver_ge() {
    [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -1)" = "$2" ]
}

rknpu_driver_version() {
    local f="/sys/kernel/debug/rknpu/version"
    [ -r "$f" ] && { cat "$f" 2>/dev/null; return 0; }
    if sudo -n true 2>/dev/null; then
        sudo -n cat "$f" 2>/dev/null && return 0
    fi
    return 1
}

if [ "$NPU_WANT" -eq 1 ]; then
    if [ -e /dev/rknpu ]; then
        ok "NPU 设备节点 /dev/rknpu 在"
    else
        warn "没有 /dev/rknpu —— 内核没带 NPU 驱动，装运行时也没用"
        info "正点原子的 Ubuntu 镜像默认是带的；如果自己换了内核，需要在 menuconfig 打开 CONFIG_ROCKCHIP_RKNPU"
    fi

    DRV=$(rknpu_driver_version || true)
    if [ -n "${DRV:-}" ]; then
        ok "NPU 驱动: $DRV"
    else
        info "读不到驱动版本（需要 root）： sudo cat /sys/kernel/debug/rknpu/version"
    fi

    RKNN_RT_PATH="$(rknn_rt_file || true)"
    RKNN_RT_VER="$(rknn_rt_version || true)"
    if [ -n "$RKNN_RT_PATH" ]; then
        ok "librknnrt.so: $RKNN_RT_PATH（版本 ${RKNN_RT_VER:-未知}）"
    else
        warn "系统里没有 librknnrt.so"
    fi

    # 版本不够（或没有）就去下对应 tag 的 .so
    NEED_RT=0
    if [ -z "$RKNN_RT_PATH" ]; then
        NEED_RT=1
    elif [ -z "$RKNN_RT_VER" ] || ! ver_ge "$RKNN_RT_VER" "$RKNN_VERSION"; then
        NEED_RT=1
    fi

    if [ "$NEED_RT" -eq 1 ]; then
        info "需要 librknnrt.so >= $RKNN_VERSION（当前 ${RKNN_RT_VER:-无}）"
        TMP_RT="/tmp/librknnrt-${RKNN_VERSION}.so"
        GOT_RT=0
        while IFS= read -r u; do
            [ -n "$u" ] || continue
            probe "$u" || { info "不通: $u"; continue; }
            if fetch "$u" "$TMP_RT"; then GOT_RT=1; break; fi
        done <<< "$(rknn_runtime_urls "$RKNN_VERSION")"

        if [ "$GOT_RT" -eq 1 ]; then
            if [ "$DRY_RUN" -eq 1 ]; then
                ok "（DryRun）会安装 $TMP_RT 到 /usr/lib/librknnrt.so"
            else
                # 简单校验：ELF 头 + 至少 1 MB，防止装进去一个错误页
                if [ "$(head -c 4 "$TMP_RT" | od -An -tx1 | tr -d ' \n')" != "7f454c46" ] \
                   || [ "$(stat -c %s "$TMP_RT")" -lt 1000000 ]; then
                    err "下载到的 librknnrt.so 不像 ELF（可能是镜像返回的错误页），不安装"
                else
                    INSTALLED=0
                    # 装到原来那个位置：有的镜像放 /usr/lib，有的放 /usr/lib/aarch64-linux-gnu，
                    # 换成 /usr/lib 会留下旧的同名库，ld.so 可能还是先加载旧的
                    TARGET_RT="${RKNN_RT_PATH:-/usr/lib/librknnrt.so}"
                    if [ "$(id -u)" -eq 0 ]; then
                        SUDO_RT=""
                    elif sudo -n true 2>/dev/null; then
                        SUDO_RT="sudo"
                    else
                        SUDO_RT=""
                        warn "需要 sudo 才能写 $TARGET_RT，跳过"
                        info "手动： sudo cp $TMP_RT $TARGET_RT && sudo ldconfig"
                    fi
                    if [ "$(id -u)" -eq 0 ] || [ -n "$SUDO_RT" ]; then
                        [ -f "$TARGET_RT" ] && $SUDO_RT cp -a "$TARGET_RT" "${TARGET_RT}.bak.$(date +%Y%m%d)" 2>/dev/null || true
                        $SUDO_RT install -m 755 "$TMP_RT" "$TARGET_RT" && INSTALLED=1
                        $SUDO_RT ldconfig 2>/dev/null || true
                    fi
                    if [ "$INSTALLED" -eq 1 ]; then
                        ok "已安装 librknnrt.so（$RKNN_VERSION -> $TARGET_RT）"
                    fi
                fi
            fi
        else
            warn "librknnrt.so 下载失败"
            info "手动下载： https://github.com/airockchip/rknn-toolkit2/raw/v${RKNN_VERSION}/rknpu2/runtime/Linux/librknn_api/aarch64/librknnrt.so"
        fi
    else
        ok "librknnrt.so 版本满足要求，不动它"
    fi

    info "安装 rknn-toolkit-lite2==$RKNN_VERSION"
    LITE_OK=0
    for m in "${PIP_OK[@]}"; do
        if run "$PY_BIN" -m pip install "rknn-toolkit-lite2==${RKNN_VERSION}" --index-url "$m" \
                --disable-pip-version-check --no-warn-script-location; then
            LITE_OK=1; break
        fi
        warn "在 $m 上装 rknn-toolkit-lite2 失败，换下一个"
    done

    if [ "$LITE_OK" -eq 1 ]; then
        if [ "$DRY_RUN" -eq 0 ]; then
            LITE_VER="$("$PY_BIN" - <<'PY' 2>/dev/null || true
from importlib.metadata import version
try:
    print(version("rknn-toolkit-lite2"))
except Exception:
    try:
        import os, rknnlite
        print(open(os.path.join(os.path.dirname(rknnlite.__file__), "VERSION")).read().strip())
    except Exception:
        print("未知")
PY
)"
            ok "rknn-toolkit-lite2 $LITE_VER"
        else
            ok "（DryRun）会安装 rknn-toolkit-lite2==$RKNN_VERSION"
        fi
    else
        err "rknn-toolkit-lite2 安装失败"
        info "手动： $PY_BIN -m pip install rknn-toolkit-lite2==$RKNN_VERSION"
    fi
else
    info "按参数/环境跳过 NPU 运行时（之后可加 --with-npu 重跑）"
fi

# ================================================================ 9. 核查
section "三引擎核查（CPU / GPU / NPU）"

if [ "$DRY_RUN" -eq 0 ]; then
    # CPU
    if TINFO=$("$PY_BIN" - <<'PY' 2>/dev/null
import json, torch
d = {"ver": torch.__version__, "threads": torch.get_num_threads(),
     "aarch64": __import__("platform").machine()}
print(json.dumps(d))
PY
    ); then
        ok "CPU: torch $(printf '%s' "$TINFO" | python3 -c 'import json,sys;print(json.load(sys.stdin)["ver"])' 2>/dev/null || echo '?')，线程 $(printf '%s' "$TINFO" | python3 -c 'import json,sys;print(json.load(sys.stdin)["threads"])' 2>/dev/null || echo '?')"
    else
        err "CPU: import torch 失败"
    fi

    # GPU（OpenCL）
    if GOPEN=$("$PY_BIN" - <<'PY' 2>/dev/null
import json
try:
    import cv2
    have = bool(cv2.ocl.haveOpenCL())
    name = ""
    if have:
        try:
            name = cv2.ocl.Device_getDefault().name()
        except Exception:
            try:
                name = cv2.ocl.Device.getDefault().name()
            except Exception:
                name = ""
    print(json.dumps({"cv2": cv2.__version__, "opencl": have, "device": name}))
except Exception as e:
    print(json.dumps({"error": str(e)}))
PY
    ); then
        case "$GOPEN" in
            *'"opencl": true'*|*'"opencl":true'*)
                ok "GPU: OpenCL 可用 $(printf '%s' "$GOPEN" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("device",""))' 2>/dev/null || true)" ;;
            *)
                warn "GPU: OpenCL 不可用（Mali 驱动或 ICD 没配好）"
                info "排查： ls /dev/mali0 ; sudo apt install clinfo ; clinfo -l"
                info "pip 版 opencv 要能找到 ICD： ls /etc/OpenCL/vendors/" ;;
        esac
    else
        warn "GPU: 取不到 OpenCV 信息"
    fi

    # 视频解码：aarch64 的 torchcodec 轮子按 ffmpeg 7/8 编的，缺 .so 就导不进来
    if "$PY_BIN" -c 'import torchcodec' >/dev/null 2>&1; then
        ok "torchcodec: 可导入"
    else
        warn "torchcodec 导入失败（录制/训练读视频会挂）"
        info "多半是找不到 conda 里的 ffmpeg： export LD_LIBRARY_PATH=${ENV_PREFIX}/lib:\$LD_LIBRARY_PATH"
    fi

    # NPU
    if [ "$NPU_WANT" -eq 1 ]; then
        if "$PY_BIN" -c 'import rknnlite' >/dev/null 2>&1; then
            ok "NPU: rknnlite 可导入（驱动 ${DRV:-未读到}）"
        else
            err "NPU: import rknnlite 失败"
        fi
    else
        info "NPU: 本次跳过"
    fi
else
    info "DryRun：跳过核查"
fi

# ---------------------------------------------------------------- 环境脚本
ENV_DIR="${HOME}/.config/lerobot-rk3588"
ENV_FILE="${ENV_DIR}/env.sh"
if [ "$DRY_RUN" -eq 0 ]; then
    mkdir -p "$ENV_DIR"
    cat > "$ENV_FILE" <<ENVEOF
# 由 install-lerobot-rk3588.sh 生成，可被 rk3588-env.sh 读取，也可以直接 source
export LEROBOT_RK3588=1
export LEROBOT_RKNN_VERSION="${RKNN_VERSION}"
export LEROBOT_ENV_PREFIX="${ENV_PREFIX}"
# 大核 4 个（A76），LeRobot 的控制/推理线程绑到这里
export LEROBOT_BIG_CORES="4-7"
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
export OPENBLAS_NUM_THREADS=4
export NUMEXPR_NUM_THREADS=4
export TOKENIZERS_PARALLELISM=false
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
# 1=允许 OpenCV 走 Mali OpenCL；遇到 pip 版 opencv 崩溃可以改成 0
export LEROBOT_OPENCL=1
# torchcodec / PyAV 要找 conda 环境里的 ffmpeg 7/8 共享库（libavcodec.so.62）
if [ -d "\$LEROBOT_ENV_PREFIX/lib" ]; then
    export LD_LIBRARY_PATH="\$LEROBOT_ENV_PREFIX/lib:\${LD_LIBRARY_PATH:-}"
fi
ENVEOF
    ok "已写环境文件: $ENV_FILE"
    info "用法： source ./rk3588-env.sh   （它会读取这个文件）"
else
    info "会写环境文件: $ENV_FILE"
fi

# ---------------------------------------------------------------- HF 镜像
section "HuggingFace 下载源"
if probe "https://hf-mirror.com/"; then
    if [ "$DRY_RUN" -eq 0 ]; then
        for rc in "$HOME/.bashrc" "$HOME/.profile"; do
            [ -f "$rc" ] || continue
            grep -q 'HF_ENDPOINT' "$rc" || printf '\nexport HF_ENDPOINT=https://hf-mirror.com\n' >> "$rc"
        done
        export HF_ENDPOINT="https://hf-mirror.com"
        ok "HF_ENDPOINT 已写入 ~/.bashrc / ~/.profile"
    else
        info "会写入 HF_ENDPOINT=https://hf-mirror.com"
    fi
else
    warn "hf-mirror.com 不通，不改 HF_ENDPOINT"
fi

# ---------------------------------------------------------------- 汇总
section "结果"

if [ "$DRY_RUN" -eq 0 ]; then
    VER="$("$PY_BIN" -c 'import lerobot;print(lerobot.__version__)' 2>/dev/null || echo '未装好')"
    ok "Python: $("$PY_BIN" -V 2>&1)"
    ok "lerobot: $VER"
    ok "环境路径: $ENV_PREFIX"
else
    info "DryRun：以上命令均未执行"
fi

printf '\n  下一步：\n'
printf '    source %s/bin/activate %s# 或 conda activate %s\n' "$ENV_PREFIX" '' "$ENV_NAME"
printf '    source rk3588-env.sh      # 绑大核 + 线程数 + OpenCL 开关\n'
printf '    ./rk3588-check.sh         # 三引擎自检（CPU/GPU/NPU）\n'
printf '    ./rk3588-check.sh --model xxx.rknn   # 有模型时顺便测 NPU 时延\n'
printf '    lerobot-find-port         # 接上机械臂后\n\n'

if [ "$FAILURES" -gt 0 ]; then
    printf '  有 %d 项失败，见上面的 [FAIL]\n' "$FAILURES"
    exit 1
fi
printf '  安装流程结束。\n'
