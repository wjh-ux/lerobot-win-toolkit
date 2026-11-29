#!/usr/bin/env python3
"""ONNX -> RKNN（在 x86_64 Linux 上跑，产出给 RK3588 的 .rknn）。

为什么不能在板子上跑：rknn-toolkit2（转换器）只发 x86_64 轮子；板子上能装的是
rknn-toolkit-lite2（只做推理）。所以流程是：

    PC/服务器：训练 -> export_onnx.py -> onnx2rknn.py -> xxx.rknn
    板子     ：拷 xxx.rknn + xxx.inputs.json -> rknn_bench.py / 你自己的部署代码

装转换器（x86_64 Linux，Python 3.8-3.12）：
    pip install rknn-toolkit2==2.3.2
官方也提供 docker 镜像（Rockchip 的 rknn-toolkit2 仓库里），国内拉不动就用镜像站。

用法：
  python rk3588/onnx2rknn.py --onnx act.onnx --out act.rknn --sidecar act.inputs.json

  # 量化成 int8（只有单图像输入才支持自动校准；ACT 这种 state+image 多输入先别用）
  python rk3588/onnx2rknn.py --onnx mobilenet.onnx --out m.rknn \
      --quantize i8 --calib-dir calib_images/

  # 只看模型结构，不转换
  python rk3588/onnx2rknn.py --onnx act.onnx --analyze

关于精度：默认 fp16。int8 对 transformer 类策略（ACT/Diffusion）掉点明显，
真要用就自己做量化感知训练或逐层混合量化，别指望一键 i8 还能保住动作精度。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PLATFORMS = ["rk3588", "rk3576", "rk3568", "rk3566", "rk3562"]


def log(msg: str) -> None:
    print(f"[rknn] {msg}", flush=True)


def die(msg: str) -> None:
    print(f"[rknn][错误] {msg}", file=sys.stderr)
    raise SystemExit(1)


def onnx_io(path: str):
    try:
        import onnx
    except ImportError:
        die("需要 onnx： pip install onnx")
    model = onnx.load(path)
    ins = []
    for t in model.graph.input:
        dims = [d.dim_value if d.HasField("dim_value") else -1 for d in t.type.tensor_type.shape.dim]
        ins.append((t.name, dims))
    outs = []
    for t in model.graph.output:
        dims = [d.dim_value if d.HasField("dim_value") else -1 for d in t.type.tensor_type.shape.dim]
        outs.append((t.name, dims))
    return model, ins, outs


def analyze(path: str) -> int:
    model, ins, outs = onnx_io(path)
    print(f"ONNX: {path}")
    print(f"  opset      : {model.opset_import[0].version if model.opset_import else '?'}")
    print(f"  producer   : {model.producer_name} {model.producer_version}")
    print("  输入:")
    for name, dims in ins:
        print(f"    {name:16s} {dims}")
    print("  输出:")
    for name, dims in outs:
        print(f"    {name:16s} {dims}")
    ops: dict[str, int] = {}
    for node in model.graph.node:
        ops[node.op_type] = ops.get(node.op_type, 0) + 1
    print(f"  算子种类   : {len(ops)}，节点 {sum(ops.values())} 个")
    for op, n in sorted(ops.items(), key=lambda kv: -kv[1])[:20]:
        print(f"    {op:24s} x{n}")
    return 0


def build_calib_txt(calib_dir: str, count: int) -> str:
    exts = {".jpg", ".jpeg", ".png", ".bmp"}
    files = [p for p in sorted(Path(calib_dir).rglob("*")) if p.suffix.lower() in exts]
    if not files:
        die(f"{calib_dir} 里没有图片（jpg/png/bmp）")
    files = files[:count]
    txt = Path(calib_dir).resolve().parent / "rknn_calib.txt"
    txt.write_text("\n".join(str(p.resolve()) for p in files), encoding="utf-8")
    log(f"校准集: {len(files)} 张 -> {txt}")
    return str(txt)


def main() -> int:
    ap = argparse.ArgumentParser(description="ONNX -> RKNN（RK3588）")
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--out", default=None, help="输出 .rknn（默认与 --onnx 同名）")
    ap.add_argument("--platform", default="rk3588", choices=PLATFORMS)
    ap.add_argument("--quantize", default="fp16", choices=["fp16", "i8"])
    ap.add_argument("--calib-dir", default=None, help="i8 校准图片目录")
    ap.add_argument("--calib-count", type=int, default=100)
    ap.add_argument("--sidecar", default=None, help="export_onnx.py 生成的 .inputs.json")
    ap.add_argument("--rgb2bgr", action="store_true", help="i8 校准时把 OpenCV 的 BGR 转成 RGB")
    ap.add_argument("--analyze", action="store_true", help="只分析 ONNX，不转换")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    if not Path(args.onnx).is_file():
        die(f"ONNX 不存在: {args.onnx}")

    if args.analyze:
        return analyze(args.onnx)

    if args.sidecar and Path(args.sidecar).is_file():
        import json

        side = json.loads(Path(args.sidecar).read_text(encoding="utf-8"))
        log(f"侧车: {side.get('policy')}，输入 {len(side.get('images', [])) + 1} 个")
        if not side.get("normalized_inputs", False):
            log("警告：侧车里 normalized_inputs=false，板端要自己补归一化，否则动作会偏")

    model, ins, outs = onnx_io(args.onnx)
    log(f"输入 {len(ins)} 个：" + ", ".join(f"{n}{d}" for n, d in ins))
    log(f"输出 {len(outs)} 个：" + ", ".join(f"{n}{d}" for n, d in outs))

    # 先做参数合法性检查，再 import rknn：装不装转换器都能得到有用的报错
    if args.quantize == "i8" and len(ins) > 1:
        die(
            "i8 量化需要每路输入都配校准数据，rknn-toolkit2 的 dataset 机制只覆盖单图像输入。\n"
            "ACT 这类 state+image 多输入模型请用 fp16（默认），或自己在 RKNN 里做分层量化。"
        )
    if args.quantize == "i8" and not args.calib_dir:
        die("i8 量化必须给 --calib-dir（几十张与推理场景一致的图片）")

    try:
        from rknn.api import RKNN
    except ImportError:
        die(
            "import rknn 失败。rknn-toolkit2 是转换器，和 LeRobot 环境互斥：\n"
            "  它要求 numpy<=1.26 / torch<=2.2，装进 LeRobot 环境会把 numpy 2.x、torch 2.11 降级，\n"
            "  环境就废了。所以只能单独装一个：\n"
            "  推荐：x86_64 Linux 上 pip install rknn-toolkit2==2.3.2（或 Rockchip 官方 docker）\n"
            "  也可以：板子上 conda create -n rknn python=3.10 && conda activate rknn\n"
            "          pip install rknn-toolkit2==2.3.2   （2.3+ 有 aarch64 轮子，慢且吃内存，未验证）\n"
            "板子的 LeRobot 环境里只装 rknn-toolkit-lite2（只能推理，不能转换）"
        )

    rknn = RKNN(verbose=args.verbose)
    # 输入已是归一化的 float，mean=0/std=1；归一化在板端 Python 里做，
    # 这样 fp16 下不额外损失精度，i8 校准时也能单独调。
    log(f"config: target={args.platform}, quantize={args.quantize}")
    cfg = {"target_platform": args.platform, "optimization_level": 3}
    if args.quantize == "i8":
        # RKNN 读校准图用的是 OpenCV（BGR）；模型训练时是 RGB 时打开这个
        cfg["quant_img_RGB2BGR"] = bool(args.rgb2bgr)
    ret = rknn.config(**cfg)
    if ret != 0:
        die("rknn.config 失败")

    log("load_onnx")
    ret = rknn.load_onnx(model=args.onnx)
    if ret != 0:
        die("load_onnx 失败（opset 太高或含自定义算子？先 --analyze 看看）")

    calib = None
    if args.quantize == "i8":
        calib = build_calib_txt(args.calib_dir, args.calib_count)

    log("build")
    try:
        ret = rknn.build(do_quantization=(args.quantize == "i8"), dataset=calib)
    except Exception as e:  # noqa: BLE001
        die(
            f"build 抛异常：{e}\n"
            "常见原因：算子不支持（看上面的 E build 日志里点名的 op）、\n"
            "输入的动态维度（导出时用固定 batch=1）、或 opset 过新（用 --opset 17 重导）"
        )
    if ret != 0:
        die(
            "build 失败。看上面的日志里 'Unsupported op' / 'not support' 那一行；\n"
            "RKNN 对每个平台的支持算子表在 rknn-toolkit2 的 doc/ 里（RKNN_OP_Support_List）。\n"
            "常见绕法：把不支持的算子换掉、固定输入尺寸、或把该段留在 CPU 上跑。"
        )

    out = args.out or str(Path(args.onnx).with_suffix(".rknn"))
    log(f"export_rknn -> {out}")
    if rknn.export_rknn(out) != 0:
        die("export_rknn 失败（磁盘满了？）")
    rknn.release()

    size = Path(out).stat().st_size / 1024 / 1024
    print()
    print(f"完成：{out}（{size:.1f} MB，{args.quantize}）")
    print("拷到板子后：")
    print(f"  ./rk3588-check.sh --model {Path(out).name}")
    print(f"  python rk3588/rknn_bench.py --model {Path(out).name} --sidecar "
          f"{Path(args.sidecar).name if args.sidecar else 'xxx.inputs.json'} --threads 3")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
