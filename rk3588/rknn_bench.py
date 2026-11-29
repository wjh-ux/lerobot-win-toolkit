#!/usr/bin/env python3
"""RK3588 板端 NPU 基准 / 单次推理（rknn-toolkit-lite2）。

只做两件事，但都给出数字：
  1) 基准：给 .rknn + 输入形状，跑 Warmup 后测 N 次，报平均/中位/P95/P99 和 FPS；
     还能 --threads 3 开三个会话，每个吃一个 NPU 核，看三核并行的总吞吐。
  2) 单次：给 --image（+ 可选的 --state），按 .inputs.json 里的 mean/std 归一化，
     真跑一张图，打印动作块形状和前几个值——用来确认"转换后动作没算错"。

用法：
  # 纯基准（随机输入）
  python rk3588/rknn_bench.py --model act.rknn --sidecar act.inputs.json --iters 100

  # 三核并行吞吐（RK3588 有 3 个 NPU 核）
  python rk3588/rknn_bench.py --model act.rknn --sidecar act.inputs.json --threads 3

  # 单张图推理
  python rk3588/rknn_bench.py --model act.rknn --sidecar act.inputs.json --image test.jpg

  # 没侧车就手给形状（顺序必须与 ONNX 输入一致：state, image_0, ...）
  python rk3588/rknn_bench.py --model m.rknn --input-shape 1,6 --input-shape 1,3,480,640

输入的 data_format 默认 nchw。RKNN 默认按 nhwc 塞数据，NCHW 模型不显式指定会
在内部转置，白花时间还容易报维度错。
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path


def log(msg: str) -> None:
    print(f"[npu] {msg}", flush=True)


def die(msg: str) -> None:
    print(f"[npu][错误] {msg}", file=sys.stderr)
    raise SystemExit(1)


def parse_shape(s: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in s.replace("x", ",").split(",") if x.strip())
    except ValueError:
        die(f"--input-shape 格式不对: {s}（示例 1,3,480,640）")


def load_sidecar(path: str | None) -> dict:
    if not path:
        return {}
    p = Path(path)
    if not p.is_file():
        die(f"侧车不存在: {path}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        die(f"侧车解析失败: {e}")


def inputs_from_sidecar(side: dict, dtype: str):
    import numpy as np

    if not side.get("images"):
        return None
    shapes = [tuple(side["state"]["shape"])] + [tuple(im["shape"]) for im in side["images"]]
    if dtype == "uint8":
        return [np.zeros(s, dtype=np.uint8) for s in shapes]
    if dtype == "float16":
        return [np.zeros(s, dtype=np.float16) for s in shapes]
    return [np.zeros(s, dtype=np.float32) for s in shapes]


def preprocess_state(side: dict, state_csv: str | None):
    """状态向量：按侧车的 mean/std 归一化；没给就是全 0。"""
    try:
        import numpy as np
    except ImportError as e:  # noqa: BLE001
        die(f"需要 numpy：{e}")

    dim = int(side.get("state", {}).get("shape", [1, 0])[1] or 0)
    if state_csv:
        st = np.asarray([float(v) for v in state_csv.split(",")], dtype=np.float32)
        if dim and st.size != dim:
            die(f"--state 给了 {st.size} 个，模型要 {dim} 个")
    else:
        st = np.zeros((dim,), dtype=np.float32)
        log(f"没给 --state，用全 0（{dim} 维）")

    st_mean = side.get("state", {}).get("mean")
    st_std = side.get("state", {}).get("std")
    if st_mean and st_std:
        st = (st - np.asarray(st_mean, dtype=np.float32)) / (np.asarray(st_std, dtype=np.float32) + 1e-8)
    return st[None, :].astype(np.float32)


def preprocess_image(path: str, meta: dict):
    """按侧车里这一路相机的尺寸/mean/std 处理一张图，返回 1CHW float32。"""
    try:
        import cv2
        import numpy as np
    except ImportError as e:  # noqa: BLE001
        die(f"需要 opencv + numpy：{e}")

    h = int(meta.get("height") or meta.get("shape", [1, 3, 0, 0])[2])
    w = int(meta.get("width") or meta.get("shape", [1, 3, 0, 0])[3])
    if not h or not w:
        die("侧车里没有图像尺寸，无法预处理")

    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        die(f"读不到图片: {path}")
    if meta.get("color_order", "RGB").upper() == "RGB":
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img = cv2.resize(img, (w, h), interpolation=cv2.INTER_LINEAR)

    x = img.astype(np.float32) / 255.0
    mean = meta.get("mean")
    std = meta.get("std")
    if mean and std:
        # 图像统计量是逐通道的 (C,)，广播到 H,W
        m = np.asarray(mean, dtype=np.float32).reshape(-1, 1, 1)
        s = np.asarray(std, dtype=np.float32).reshape(-1, 1, 1)
        x = (x - m) / (s + 1e-8)
    else:
        log(f"{meta.get('key', '相机')} 没有 mean/std：只做了 /255，动作可能不准")

    return np.transpose(x, (2, 0, 1))[None, ...].astype(np.float32)  # HWC -> 1CHW


def core_mask(name: str):
    try:
        from rknnlite.api import RKNNLite
    except ImportError:
        die("import rknnlite 失败。板子上装： pip install rknn-toolkit-lite2==2.3.2")
    table = {
        "auto": RKNNLite.NPU_CORE_AUTO,
        "0": RKNNLite.NPU_CORE_0,
        "1": RKNNLite.NPU_CORE_1,
        "2": RKNNLite.NPU_CORE_2,
        "0_1": RKNNLite.NPU_CORE_0_1,
        "all": RKNNLite.NPU_CORE_0_1_2,
    }
    if name not in table:
        die(f"--core 只支持 {', '.join(table)}")
    return table[name]


def open_session(model: str, mask: int):
    try:
        from rknnlite.api import RKNNLite
    except ImportError:
        die("import rknnlite 失败。板子上装： pip install rknn-toolkit-lite2==2.3.2")
    rk = RKNNLite()
    if rk.load_rknn(model) != 0:
        die(f"load_rknn 失败: {model}\n（模型是不是给别的平台编的？rknn-toolkit2 里 target_platform 要 rk3588）")
    if rk.init_runtime(core_mask=mask) != 0:
        die(
            "init_runtime 失败。最常见的原因是版本不匹配：\n"
            "  librknnrt.so 与 rknn-toolkit-lite2 必须同一代（都 2.3.2 或都 2.5.0）\n"
            "  查版本： ./rk3588-check.sh --npu-only\n"
            "  重装运行时： ./install-lerobot-rk3588.sh"
        )
    return rk


def time_once(rk, inputs, dtype: str, fmt: str, iters: int):
    times = []
    for _ in range(iters):
        t0 = time.perf_counter()
        out = rk.inference(inputs, data_type=dtype, data_format=fmt)
        dt = (time.perf_counter() - t0) * 1000.0
        if out is None:
            die("inference 返回 None（看上面 RKNN 自己的日志）")
        times.append(dt)
    return times, out


def pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    vs = sorted(values)
    idx = min(len(vs) - 1, max(0, int(round(q * (len(vs) - 1)))))
    return vs[idx]


def summarize(times: list[float]) -> dict:
    mean = statistics.fmean(times)
    return {
        "mean_ms": round(mean, 3),
        "p50_ms": round(pct(times, 0.50), 3),
        "p95_ms": round(pct(times, 0.95), 3),
        "p99_ms": round(pct(times, 0.99), 3),
        "min_ms": round(min(times), 3),
        "max_ms": round(max(times), 3),
        "fps": round(1000.0 / mean, 2) if mean > 0 else 0.0,
        "iters": len(times),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="RK3588 NPU 基准（rknn-toolkit-lite2）")
    ap.add_argument("--model", required=True, help=".rknn 模型")
    ap.add_argument("--sidecar", default=None, help="export_onnx.py 生成的 .inputs.json")
    ap.add_argument("--iters", type=int, default=100)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--core", default="auto", choices=["auto", "0", "1", "2", "0_1", "all"])
    ap.add_argument("--threads", type=int, default=1, help="并行会话数；3 = 三个 NPU 核各一个")
    ap.add_argument("--dtype", default="float32", choices=["float32", "float16", "uint8"])
    ap.add_argument("--data-format", default="nchw", choices=["nchw", "nhwc"])
    ap.add_argument("--input-shape", action="append", default=None, help="可重复，如 1,6 与 1,3,480,640")
    ap.add_argument("--image", action="append", default=None,
                    help="真推理用的图片；多相机就重复给，顺序与侧车 images 一致")
    ap.add_argument("--state", default=None, help="逗号分隔的状态值，配合 --image")
    ap.add_argument("--json", default=None, help="结果另存 JSON")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if not Path(args.model).is_file():
        die(f"模型不存在: {args.model}")

    side = load_sidecar(args.sidecar)
    inputs = inputs_from_sidecar(side, args.dtype)

    if args.image:
        if not side or not side.get("images"):
            die("--image 需要 --sidecar（要按 checkpoint 的 mean/std 归一化）")
        metas = side["images"]
        if len(args.image) != len(metas):
            die(f"模型有 {len(metas)} 路相机，--image 给了 {len(args.image)} 张；"
                f"按顺序补全：{', '.join(m['key'] for m in metas)}")
        inputs = [preprocess_state(side, args.state)]
        inputs += [preprocess_image(p, meta) for p, meta in zip(args.image, metas)]
        dtype = "float32"
    else:
        if inputs is None:
            if not args.input_shape:
                die("既没有 --sidecar 也没有 --input-shape，不知道输入长什么样")
            import numpy as np

            dt = {"float32": np.float32, "float16": np.float16, "uint8": np.uint8}[args.dtype]
            inputs = [np.zeros(parse_shape(s), dtype=dt) for s in args.input_shape]
        dtype = args.dtype

    mask = core_mask(args.core)

    if args.threads <= 1:
        rk = open_session(args.model, mask)
        try:
            sdk = rk.get_sdk_version()
        except Exception:  # noqa: BLE001
            sdk = None
        if not args.quiet:
            log(f"输入: {[tuple(x.shape) for x in inputs]}，dtype={dtype}，format={args.data_format}")
            log(f"core={args.core}，warmup={args.warmup}，iters={args.iters}")
            if sdk:
                log(f"librknnrt SDK: {sdk}")
        for _ in range(max(0, args.warmup)):
            if rk.inference(inputs, data_type=dtype, data_format=args.data_format) is None:
                die("warmup 就失败了")
        times, out = time_once(rk, inputs, dtype, args.data_format, args.iters)
        stats = summarize(times)
        stats.update({"threads": 1, "core": args.core, "sdk": sdk, "dtype": dtype,
                      "model": str(args.model)})

        print()
        print(f"  NPU 单会话：平均 {stats['mean_ms']} ms | 中位 {stats['p50_ms']} ms | "
              f"P95 {stats['p95_ms']} ms | P99 {stats['p99_ms']} ms | {stats['fps']} FPS")
        if out:
            shapes = [tuple(o.shape) for o in out]
            print(f"  输出: {shapes}")
            if args.image and out[0].size:
                flat = out[0].reshape(-1)[:8]
                print(f"  动作块前 8 个值: {[round(float(v), 4) for v in flat]}")
        rk.release()
    else:
        # 多会话：每个线程一个 RKNNLite。core=all 时给每个线程分一个物理核，
        # 这是 RK3588 三核并行最省事的用法（不要一个会话开 0_1_2 再开多线程，
        # 那样三个会话抢同一组核，吞吐不会涨）。
        import threading

        n = max(1, args.threads)
        per = max(1, args.iters // n)
        valid_masks = [core_mask(str(i)) for i in range(3)] if n <= 3 else [mask] * n
        if args.core != "all" and n > 1:
            valid_masks = [mask] * n

        results: list[dict] = []
        errors: list[str] = []
        lock = threading.Lock()

        def worker(idx: int):
            try:
                rk = open_session(args.model, valid_masks[idx])
                for _ in range(max(0, args.warmup // 2)):
                    rk.inference(inputs, data_type=dtype, data_format=args.data_format)
                t0 = time.perf_counter()
                times, _ = time_once(rk, inputs, dtype, args.data_format, per)
                wall = (time.perf_counter() - t0) * 1000.0
                st = summarize(times)
                st["wall_ms"] = round(wall, 1)
                with lock:
                    results.append(st)
                rk.release()
            except SystemExit:
                raise
            except Exception as e:  # noqa: BLE001
                with lock:
                    errors.append(f"线程{idx}: {e}")

        log(f"{n} 个会话并行，每会话 {per} 次，core={args.core}")
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
        t_start = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wall_all = (time.perf_counter() - t_start) * 1000.0

        if errors:
            for e in errors:
                print(f"  {e}", file=sys.stderr)
            die("有会话失败，先跑单会话看具体错误")

        total_iters = sum(r["iters"] for r in results)
        stats = {
            "threads": n,
            "core": args.core,
            "dtype": dtype,
            "iters": total_iters,
            "wall_ms": round(wall_all, 1),
            "fps_total": round(total_iters / (wall_all / 1000.0), 2),
            "mean_ms": round(statistics.fmean([r["mean_ms"] for r in results]), 3),
            "p99_ms": round(max(r["p99_ms"] for r in results), 3),
            "per_thread": results,
        }
        print()
        print(f"  NPU {n} 会话并行：总吞吐 {stats['fps_total']} FPS，"
              f"单会话平均 {stats['mean_ms']} ms，最差 P99 {stats['p99_ms']} ms")
        print(f"  总耗时 {stats['wall_ms']} ms / {total_iters} 次")
        if n >= 3 and args.core == "all":
            print("  （三个核各跑一个会话；线性扩展期望约 2.5-2.9×，受 DDR 带宽限制）")

    print(f"RESULT_JSON:{json.dumps(stats, ensure_ascii=False)}")

    if args.json:
        Path(args.json).write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"JSON 已写入: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
