#!/usr/bin/env bash
#
# RK3588 三引擎自检（CPU / GPU / NPU）—— 正点原子 ATK-DLRK3588 等 RK3588 板子
#
# 这个脚本回答三个问题，每一项都给数字，不给"应该可以"：
#   CPU  torch 能不能跑、多少线程、1024³ fp32 矩阵乘多少 GFLOPS
#   GPU  Mali 节点在不在、OpenCL 能不能用、OpenCV 走 UMat 比 CPU 快多少
#   NPU  /dev/rknpu 在不在、驱动/librknnrt/rknnlite 各是什么版本、
#        给了 .rknn 模型就跑 50 次，报平均/中位/P99 时延和吞吐
#
# 用法：
#   ./rk3588-check.sh                         # 全部检查（默认）
#   ./rk3588-check.sh --brief                 # 跳过基准，只看版本和节点
#   ./rk3588-check.sh --cpu-only              # 只查 CPU
#   ./rk3588-check.sh --gpu-only              # 只查 GPU / OpenCL
#   ./rk3588-check.sh --npu-only              # 只查 NPU
#   ./rk3588-check.sh --model act.rknn        # 顺便测 NPU 时延（需 board 上有模型）
#   ./rk3588-check.sh --json /tmp/rk.json     # 结果另存 JSON
#   ./rk3588-check.sh --simulate              # 没有板子时预览输出（假数据，别当真）
#
# 退出码：0 = 没有 FAIL；1 = 有 FAIL。
# WARN 不算失败：比如没插相机、没给模型，都是正常的。

set -uo pipefail

ENV_NAME="lerobot"
BRIEF=0
SIM=0
ONLY=""
MODEL=""
ITERS=50
JSON_OUT=""
CORE="all"

while [ $# -gt 0 ]; do
    case "$1" in
        --brief)     BRIEF=1 ;;
        --simulate)  SIM=1 ;;
        --cpu-only)  ONLY="cpu" ;;
        --gpu-only)  ONLY="gpu" ;;
        --npu-only)  ONLY="npu" ;;
        --model)     MODEL="$2"; shift ;;
        --iters)     ITERS="$2"; shift ;;
        --core)      CORE="$2"; shift ;;
        --json)      JSON_OUT="$2"; shift ;;
        --env)       ENV_NAME="$2"; shift ;;
        -h|--help)   sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "不认识的参数: $1（--help 看用法）" >&2; exit 2 ;;
    esac
    shift
done

C_R=$'\033[31m'; C_G=$'\033[32m'; C_Y=$'\033[33m'; C_C=$'\033[36m'; C_D=$'\033[90m'; C_0=$'\033[0m'
PASS=0; WARN=0; FAIL=0
ROWS=()

res() {
    # res 名称 状态 详情
    local name="$1" status="$2" detail="${3:-}"
    case "$status" in
        PASS) PASS=$((PASS+1)); printf '  %s[PASS]%s %-30s %s\n' "$C_G" "$C_0" "$name" "$detail" ;;
        WARN) WARN=$((WARN+1)); printf '  %s[WARN]%s %-30s %s\n' "$C_Y" "$C_0" "$name" "$detail" ;;
        FAIL) FAIL=$((FAIL+1)); printf '  %s[FAIL]%s %-30s %s\n' "$C_R" "$C_0" "$name" "$detail" ;;
    esac
    ROWS+=("${name}|${status}|${detail}")
}

section() { printf '\n%s== %s ==%s\n' "$C_C" "$1" "$C_0"; }
info()    { printf '          %s%s%s\n' "$C_D" "$1" "$C_0"; }
hint()    { printf '  %s   → %s%s\n' "$C_D" "$1" "$C_0"; }

have() { command -v "$1" >/dev/null 2>&1; }

jesc() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }

wanted() {
    # wanted cpu|gpu|npu  —— 没指定 --xxx-only 就是全要
    [ -z "$ONLY" ] && return 0
    [ "$ONLY" = "$1" ]
}

dt_string() {
    local f="$1"
    [ -r "$f" ] || return 0
    tr -d '\0' < "$f" 2>/dev/null || true
}

# ---------------------------------------------------------------- 环境定位
CONDA_BIN=""
for c in conda "${HOME}/miniforge3/bin/conda" "${HOME}/miniconda3/bin/conda"; do
    if command -v "$c" >/dev/null 2>&1; then CONDA_BIN="$c"; break; fi
    [ -x "$c" ] && { CONDA_BIN="$c"; break; }
done

ENV_PREFIX=""
if [ -n "$CONDA_BIN" ]; then
    guess="$(cd "$(dirname "$CONDA_BIN")/.." 2>/dev/null && pwd)/envs/${ENV_NAME}"
    if [ -x "${guess}/bin/python" ]; then
        ENV_PREFIX="$guess"
    elif have python3; then
        ENV_PREFIX="$("$CONDA_BIN" env list --json 2>/dev/null | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: sys.exit(0)
for p in d.get("envs",[]):
    if p.rstrip("/").endswith("/envs/"+sys.argv[1]): print(p); break
' "$ENV_NAME")"
    fi
fi
PY="${ENV_PREFIX}/bin/python"
[ -x "$PY" ] || PY=""
[ -n "$PY" ] && export PYTHONNOUSERSITE=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo
echo "${C_C}===== RK3588 三引擎自检 =====${C_0}"
[ "$SIM" -eq 1 ] && printf '  %s（--simulate：下面全是假数据，只用于预览输出格式）%s\n' "$C_Y" "$C_0"
echo

# ================================================================ 板卡
if [ "$SIM" -eq 1 ]; then
    BOARD_MODEL="ATK-DLRK3588 Board"
    BOARD_COMPAT="rockchip,rk3588-atk-dlrk3588"
    KREL="5.10.160"
    OS_NAME="Ubuntu 22.04.5 LTS"
    MEM_GB="7.7"
else
    BOARD_MODEL="$(dt_string /proc/device-tree/model)"
    BOARD_COMPAT="$(dt_string /proc/device-tree/compatible)"
    KREL="$(uname -r)"
    OS_NAME=""
    if [ -r /etc/os-release ]; then
        # shellcheck disable=SC1091
        OS_NAME="$(. /etc/os-release; printf '%s' "${PRETTY_NAME:-}")"
    fi
    MEM_GB=""
    [ -r /proc/meminfo ] && MEM_GB="$(awk '/MemTotal/{printf "%.1f",$2/1024/1024}' /proc/meminfo)"
fi

section "0. 板卡与系统"
printf '  型号     : %s\n' "${BOARD_MODEL:-读不到 /proc/device-tree/model}"
printf '  兼容串   : %s\n' "${BOARD_COMPAT:-（空）}"
printf '  系统     : %s / 内核 %s\n' "${OS_NAME:-未知}" "$KREL"
printf '  内存     : %s GB\n' "${MEM_GB:-未知}"

# 温度：取所有 thermal zone 里最高的
if [ "$SIM" -eq 1 ]; then
    printf '  最高温度 : 48.2 ℃\n'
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

# CPU 频率策略：performance 时 NPU/GPU 也更容易跑满
GOV=""
for g in /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor /sys/devices/system/cpu/cpufreq/policy0/scaling_governor; do
    [ -r "$g" ] && { GOV="$(cat "$g")"; break; }
done
printf '  CPU 调速 : %s\n' "${GOV:-未知}"
if [ -n "${GOV:-}" ] && [ "$GOV" != "performance" ]; then
    hint "想压满性能： echo performance | sudo tee /sys/devices/system/cpu/cpufreq/policy*/scaling_governor"
fi

# ================================================================ CPU
if wanted cpu; then
    section "1. CPU"

    CORES="$(nproc 2>/dev/null || echo '?')"
    [ "$SIM" -eq 1 ] && CORES=8
    res "CPU 核心数" "PASS" "${CORES} 核"

    if [ "$SIM" -eq 1 ]; then
        info "大小核: cpu0-3@1800MHz（A55）/ cpu4-7@2400MHz（A76）"
    else
        line=""
        for c in /sys/devices/system/cpu/cpu[0-9]*/cpufreq/cpuinfo_max_freq; do
            [ -r "$c" ] || continue
            f=$(cat "$c" 2>/dev/null || echo 0)
            line="$line $(basename "$(dirname "$(dirname "$c")")"):$((f/1000))MHz"
        done
        [ -n "$line" ] && info "最大频率:$line"
    fi

    if [ "$SIM" -eq 1 ]; then
        res "torch" "PASS" "2.11.0（CPU 版）"
        res "CPU 矩阵乘" "PASS" "32.4 GFLOPS（1024³ fp32，4 线程）"
    elif [ -z "$PY" ]; then
        res "torch" "FAIL" "找不到 conda 环境 [$ENV_NAME]，先跑 install-lerobot-rk3588.sh"
    elif [ "$BRIEF" -eq 1 ]; then
        if tver=$("$PY" -c 'import torch;print(torch.__version__)' 2>/dev/null); then
            res "torch" "PASS" "$tver"
        else
            res "torch" "FAIL" "import torch 失败"
        fi
    else
        if TJ=$("$PY" - <<'PY' 2>/dev/null
import json, time, torch
n = 1024
torch.set_num_threads(min(4, max(1, torch.get_num_threads())))
a = torch.randn(n, n)
b = torch.randn(n, n)
with torch.no_grad():
    for _ in range(2):
        a @ b
    t = time.perf_counter()
    reps = 5
    for _ in range(reps):
        a @ b
    dt = (time.perf_counter() - t) / reps
print(json.dumps({"ver": torch.__version__, "threads": torch.get_num_threads(),
                  "gflops": 2 * n**3 / dt / 1e9}))
PY
        ); then
            tv=$(printf '%s' "$TJ" | python3 -c 'import json,sys;print(json.load(sys.stdin)["ver"])' 2>/dev/null || echo '?')
            th=$(printf '%s' "$TJ" | python3 -c 'import json,sys;print(json.load(sys.stdin)["threads"])' 2>/dev/null || echo '?')
            gf=$(printf '%s' "$TJ" | python3 -c 'import json,sys;print("%.1f"%json.load(sys.stdin)["gflops"])' 2>/dev/null || echo '?')
            res "torch" "PASS" "$tv（CPU 版，无 CUDA）"
            res "CPU 矩阵乘" "PASS" "${gf} GFLOPS（1024³ fp32，${th} 线程）"
            info "对照：A76×4 @2.4GHz 的理论 fp32 峰值约 76 GFLOPS，实测能到 30-50% 属正常"
        else
            res "torch" "FAIL" "import torch 失败（或 60 秒内没跑完）"
            hint "先跑 ./test-lerobot.sh 看是不是 torch 没装好"
        fi
    fi

    # 大核调度：控制循环绑到大核，别被调度到 A55 上抖
    if [ "$SIM" -eq 1 ] || [ -d /sys/devices/system/cpu/cpu4 ]; then
        res "大小核" "PASS" "cpu4-7 是大核，可用 taskset -c 4-7 绑核"
    else
        res "大小核" "WARN" "没看到 cpu4-7，可能不是 8 核 RK3588"
    fi
fi

# ================================================================ GPU
if wanted gpu; then
    section "2. GPU（Mali-G610 / OpenCL）"

    # 先讲清楚：PyTorch 没有 Mali 后端，GPU 只能给 OpenCV/Vulkan 用
    info "说明：PyTorch 没有 Mali 后端，训练/推理不会用 GPU；"
    info "      GPU 在这里的用途是 OpenCL 图像预处理和显示，别指望它加速策略网络。"

    if [ "$SIM" -eq 1 ]; then
        res "Mali 设备节点" "PASS" "/dev/mali0"
        res "GPU 频率" "PASS" "当前 850 MHz，最高 1000 MHz"
    elif [ -e /dev/mali0 ]; then
        res "Mali 设备节点" "PASS" "/dev/mali0"
        GFREQ=""
        for d in /sys/class/devfreq/*.gpu /sys/class/devfreq/fb000000.gpu; do
            [ -d "$d" ] || continue
            cur=$(cat "$d/cur_freq" 2>/dev/null || echo "")
            max=$(cat "$d/max_freq" 2>/dev/null || echo "")
            [ -n "$cur" ] && GFREQ="当前 $((cur/1000000)) MHz${max:+，最高 $((max/1000000)) MHz}"
            break
        done
        res "GPU 频率" "PASS" "${GFREQ:-读不到 devfreq}"
    else
        res "Mali 设备节点" "FAIL" "没有 /dev/mali0"
        hint "Mali 内核驱动没起来： dpkg -l | grep -i mali；dmesg | grep -i mali"
        hint "正点原子镜像默认带；自己换内核要确认 CONFIG_MALI_BIFROST / CONFIG_MALI400 之类已编"
    fi

    # clinfo：能看到 OpenCL 平台和设备
    if [ "$SIM" -eq 1 ]; then
        res "OpenCL 平台" "PASS" "ARM Platform / Mali-G610"
    elif have clinfo; then
        # 用完整输出（clinfo -l 只列 "Device #0"，没有 Device Name 字段）
        if COUT=$(timeout 25 clinfo 2>/dev/null); then
            PLAT=$(printf '%s\n' "$COUT" | grep -a 'Platform Name' | head -1 | sed 's/.*Platform Name *//')
            DEVN=$(printf '%s\n' "$COUT" | grep -a 'Device Name' | head -1 | sed 's/.*Device Name *//')
            if [ -n "$DEVN" ]; then
                res "OpenCL 平台" "PASS" "${PLAT:-?} / ${DEVN}"
            else
                res "OpenCL 平台" "FAIL" "clinfo 在，但没列出设备"
                hint "看 ICD： ls /etc/OpenCL/vendors/ ； 里面应有 mali.icd 指向 libmali.so"
            fi
        else
            res "OpenCL 平台" "FAIL" "clinfo 执行失败"
            hint "sudo apt install clinfo ocl-icd-libopencl1"
        fi
    else
        res "OpenCL 平台" "WARN" "没装 clinfo（apt install clinfo）"
    fi

    # OpenCV 能不能真的用 OpenCL：这才是 LeRobot 相机链路的落点
    if [ "$SIM" -eq 1 ]; then
        res "OpenCV OpenCL" "PASS" "4.13.0 / Mali-G610（OpenCL 3.0）"
        res "OpenCL 加速比" "PASS" "resize 1280×720→640×480：CPU 0.62 ms → GPU 0.21 ms（2.9×）"
    elif [ -z "$PY" ]; then
        res "OpenCV OpenCL" "WARN" "没有 conda 环境，跳过"
    elif [ "$BRIEF" -eq 1 ]; then
        if "$PY" -c 'import cv2,sys;sys.exit(0 if cv2.ocl.haveOpenCL() else 1)' 2>/dev/null; then
            res "OpenCV OpenCL" "PASS" "cv2 可用 OpenCL"
        else
            res "OpenCV OpenCL" "WARN" "cv2 没有 OpenCL（或没装 cv2）"
        fi
    else
        if GJ=$("$PY" - <<'PY' 2>/dev/null
import json
try:
    import cv2, numpy as np
except Exception as e:
    print(json.dumps({"error": "import: %s" % e}))
    raise SystemExit(0)
cv2.ocl.setUseOpenCL(True)
d = {"cv2": cv2.__version__, "have": bool(cv2.ocl.haveOpenCL())}
if d["have"]:
    try:
        d["device"] = cv2.ocl.Device_getDefault().name()
    except Exception:
        try:
            d["device"] = cv2.ocl.Device.getDefault().name()
        except Exception:
            d["device"] = ""
    img = np.random.randint(0, 256, (720, 1280, 3), np.uint8)
    um = cv2.UMat(img)
    try:
        for _ in range(5):
            cv2.resize(um, (640, 480))
        cv2.ocl.finish()
        t = __import__("time").perf_counter()
        for _ in range(50):
            cv2.resize(um, (640, 480))
        cv2.ocl.finish()
        d["gpu_ms"] = (__import__("time").perf_counter() - t) / 50 * 1000
        t = __import__("time").perf_counter()
        for _ in range(50):
            cv2.resize(img, (640, 480))
        d["cpu_ms"] = (__import__("time").perf_counter() - t) / 50 * 1000
    except Exception as e:
        d["bench_error"] = str(e)
print(json.dumps(d))
PY
        ); then
            if printf '%s' "$GJ" | grep -q '"have": true'; then
                gdev=$(printf '%s' "$GJ" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("device",""))' 2>/dev/null || true)
                res "OpenCV OpenCL" "PASS" "cv2 ${gdev:+$gdev}"
                if printf '%s' "$GJ" | grep -q '"gpu_ms"'; then
                    TIMES=$(printf '%s' "$GJ" | python3 -c 'import json,sys;d=json.load(sys.stdin);print("%.2f %.2f"%(d.get("gpu_ms",0),d.get("cpu_ms",0)))' 2>/dev/null || echo "0 0")
                    gm="${TIMES%% *}"; cm="${TIMES##* }"
                    if awk "BEGIN{exit !($gm>0 && $cm>0)}"; then
                        sp=$(awk "BEGIN{printf \"%.1f\", $cm/$gm}")
                        res "OpenCL 加速比" "PASS" "resize 720p→480p：CPU ${cm} ms → GPU ${gm} ms（${sp}×）"
                        awk "BEGIN{exit !($gm>0 && $gm>$cm)}" && hint "GPU 比 CPU 慢是正常的：小图传输开销大于计算，别为了这个开 OpenCL"
                    fi
                else
                    res "OpenCL 基准" "WARN" "UMat 基准没跑起来（${gdev}）"
                fi
            else
                res "OpenCV OpenCL" "WARN" "cv2.ocl.haveOpenCL() = False"
                hint "pip 版 opencv 找的是 /etc/OpenCL/vendors/*.icd；确认 mali.icd 在，且 libmali.so 可加载"
                hint "临时退回纯 CPU： export OPENCV_OPENCL_DEVICE=disabled"
            fi
        else
            res "OpenCV OpenCL" "WARN" "取不到 cv2 信息"
        fi
    fi
fi

# ================================================================ NPU
if wanted npu; then
    section "3. NPU（RKNN）"

    if [ "$SIM" -eq 1 ]; then
        res "NPU 设备节点" "PASS" "/dev/rknpu"
        res "NPU 驱动" "PASS" "0.9.8"
        res "librknnrt.so" "PASS" "2.3.2"
        res "rknn-toolkit-lite2" "PASS" "2.3.2"
        res "NPU 频率" "PASS" "当前 1000 MHz"
    else
        if [ -e /dev/rknpu ]; then
            res "NPU 设备节点" "PASS" "/dev/rknpu"
        else
            res "NPU 设备节点" "FAIL" "没有 /dev/rknpu"
            hint "内核没编 NPU 驱动；正点原子镜像默认有，自己编内核要开 CONFIG_ROCKCHIP_RKNPU"
        fi

        # 驱动版本只有 root 能读
        DRV=""
        for f in /sys/kernel/debug/rknpu/version; do
            [ -r "$f" ] && DRV=$(cat "$f" 2>/dev/null || true)
        done
        if [ -z "$DRV" ] && sudo -n true 2>/dev/null; then
            DRV=$(sudo -n cat /sys/kernel/debug/rknpu/version 2>/dev/null || true)
        fi
        if [ -n "$DRV" ]; then
            res "NPU 驱动" "PASS" "$DRV"
        elif [ -e /dev/rknpu ]; then
            res "NPU 驱动" "WARN" "读不到版本（需要 root）"
            hint "sudo cat /sys/kernel/debug/rknpu/version"
        else
            res "NPU 驱动" "FAIL" "无设备节点，跳过"
        fi

        # librknnrt
        RT=""; RT_V=""
        for f in /usr/lib/librknnrt.so /usr/lib/aarch64-linux-gnu/librknnrt.so /usr/local/lib/librknnrt.so; do
            [ -f "$f" ] && { RT="$f"; break; }
        done
        if [ -n "$RT" ]; then
            # 只认 "librknnrt version: 2.3.2"；文件里别的 x.y.z 是第三方库的版本，别抓
            RT_V=$(tr -c '[:print:]' '\n' < "$RT" 2>/dev/null \
                | grep -oE 'librknnrt version: *[0-9]+\.[0-9]+\.[0-9]+' \
                | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | tail -1 || true)
            res "librknnrt.so" "PASS" "$RT（${RT_V:-版本未知}）"
        else
            res "librknnrt.so" "FAIL" "系统里没有"
            hint "重跑 ./install-lerobot-rk3588.sh（会自动装）"
        fi

        # rknn-toolkit-lite2
        if [ -z "$PY" ]; then
            res "rknn-toolkit-lite2" "WARN" "没有 conda 环境，跳过"
        elif LITE=$("$PY" - <<'PY' 2>/dev/null
from importlib.metadata import version
try:
    print(version("rknn-toolkit-lite2"))
except Exception:
    try:
        import os, rknnlite
        print(open(os.path.join(os.path.dirname(rknnlite.__file__), "VERSION")).read().strip())
    except Exception:
        pass
PY
        ); [ -n "$LITE" ]; then
            res "rknn-toolkit-lite2" "PASS" "$LITE"
        else
            res "rknn-toolkit-lite2" "FAIL" "没装或 import 失败"
            hint "$PY -m pip install rknn-toolkit-lite2==2.3.2"
        fi

        # NPU 频率（devfreq 名字各板子略有差异）
        NFREQ=""
        for d in /sys/class/devfreq/fdab0000.npu /sys/class/devfreq/*.npu; do
            [ -d "$d" ] || continue
            cur=$(cat "$d/cur_freq" 2>/dev/null || echo "")
            [ -n "$cur" ] && NFREQ="当前 $((cur/1000000)) MHz"
            break
        done
        [ -n "$NFREQ" ] && res "NPU 频率" "PASS" "$NFREQ"

        # 实时负载（root）
        LOAD=""
        if [ -r /sys/kernel/debug/rknpu/load ]; then
            LOAD=$(cat /sys/kernel/debug/rknpu/load 2>/dev/null || true)
        elif sudo -n true 2>/dev/null; then
            LOAD=$(sudo -n cat /sys/kernel/debug/rknpu/load 2>/dev/null || true)
        fi
        [ -n "$LOAD" ] && info "NPU 负载: $(printf '%s' "$LOAD" | tr '\n' ' ')"
    fi

    # 有模型就测；没模型只核版本
    if [ -n "$MODEL" ]; then
        if [ ! -f "$MODEL" ]; then
            res "NPU 基准" "FAIL" "模型不存在: $MODEL"
        elif [ -z "$PY" ]; then
            res "NPU 基准" "FAIL" "没有 conda 环境"
        elif [ "$SIM" -eq 1 ]; then
            res "NPU 基准" "PASS" "平均 8.4 ms / P99 9.1 ms / 119 FPS（3 核并行）"
        else
            info "跑板端基准： $MODEL （$ITERS 次，core=$CORE）"
            if OUT=$(timeout 300 "$PY" "$SCRIPT_DIR/rk3588/rknn_bench.py" \
                        --model "$MODEL" --iters "$ITERS" --core "$CORE" 2>&1); then
                printf '%s\n' "$OUT" | sed 's/^/          /'
                if LINE=$(printf '%s\n' "$OUT" | grep -a 'RESULT_JSON:' | head -1); then
                    READ=$(printf '%s' "${LINE#RESULT_JSON:}")
                    MEAN=$(printf '%s' "$READ" | python3 -c 'import json,sys;print("%.2f"%json.load(sys.stdin)["mean_ms"])' 2>/dev/null || echo '?')
                    P99=$(printf '%s' "$READ" | python3 -c 'import json,sys;print("%.2f"%json.load(sys.stdin)["p99_ms"])' 2>/dev/null || echo '?')
                    FPS=$(printf '%s' "$READ" | python3 -c 'import json,sys;print("%.1f"%json.load(sys.stdin)["fps"])' 2>/dev/null || echo '?')
                    res "NPU 基准" "PASS" "平均 ${MEAN} ms / P99 ${P99} ms / ${FPS} FPS"
                else
                    res "NPU 基准" "WARN" "跑完但没解析到结果"
                fi
            else
                res "NPU 基准" "FAIL" "rknn_bench.py 失败"
                printf '%s\n' "$OUT" | tail -15 | sed 's/^/          /'
                hint "常见原因： lite2 与 librknnrt 版本不一致、模型不是 rk3588 目标"
            fi
        fi
    else
        res "NPU 基准" "WARN" "没给 --model，只验证了运行时"
        hint "有 .rknn 就重跑： ./rk3588-check.sh --model /path/act.rknn"
    fi
fi

# ================================================================ 汇总
echo
printf -- '------------------------------------------------------------------\n'
printf '  通过 %d   警告 %d   失败 %d\n' "$PASS" "$WARN" "$FAIL"
if [ "$FAIL" -gt 0 ]; then
    printf '  %s有硬性问题，先修 [FAIL]。%s\n' "$C_R" "$C_0"
elif [ "$WARN" -gt 0 ]; then
    printf '  %s能跑；[WARN] 项按需处理。%s\n' "$C_Y" "$C_0"
else
    printf '  %s三个引擎全部就绪。%s\n' "$C_G" "$C_0"
fi
echo

# ---------------------------------------------------------------- JSON
if [ -n "$JSON_OUT" ]; then
    mkdir -p "$(dirname "$JSON_OUT")" 2>/dev/null || true
    {
        printf '{\n'
        printf '  "board": "%s",\n' "$(printf '%s' "${BOARD_MODEL:-unknown}" | sed 's/"/\\"/g')"
        printf '  "kernel": "%s",\n' "$KREL"
        printf '  "pass": %d, "warn": %d, "fail": %d,\n' "$PASS" "$WARN" "$FAIL"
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
    echo
fi

[ "$FAIL" -gt 0 ] && exit 1
exit 0
