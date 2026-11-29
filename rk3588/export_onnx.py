#!/usr/bin/env python3
"""把 LeRobot 训练好的策略导出成 ONNX（给 RK3588 的 RKNN 转换用）。

为什么要单独导：LeRobot 的策略是 PyTorch nn.Module，RKNN 只吃 ONNX。
这个脚本做三件事：
  1) 按 checkpoint 里的 image_features 顺序，把输入拍平成
     (state, image_0, image_1, ...)，顺序固定，后面 RKNN 才不用猜；
  2) 用 policy.predict_action_chunk() 导出动作块（ACT 默认 chunk_size=100），
     而不是 select_action()——后者带队列和 temporal ensemble，导出不了；
  3) 顺手把归一化统计量（mean/std）写进 xxx.inputs.json，
     板端跑 RKNN 时拿它做 (x-mean)/std，ONNX 里就只留网络本体。

注意：导出的 ONNX 吃的是"已经归一化"的输入。板端 runner 会按同目录的
.inputs.json 做归一化；如果你自己写推理代码，别忘了这一步，否则动作全错。

用法：
  # 本机（装了 lerobot 的环境）导出
  python rk3588/export_onnx.py \
      --policy outputs/train/act_so101/checkpoints/last/pretrained_model \
      --out act_so101.onnx

  # Hub 上的模型也行
  python rk3588/export_onnx.py --policy lerobot/act_aloha_sim_transfer_cube_human --out act.onnx

  # 指定相机顺序 / 图片尺寸（checkpoint 里读不到时）
  python rk3588/export_onnx.py --policy ... --out act.onnx \
      --cameras observation.images.top,observation.images.wrist --image-size 480x640

导出完在 x86 Linux 上转 RKNN：
  python rk3588/onnx2rknn.py --onnx act.onnx --out act.rknn --sidecar act.inputs.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def log(msg: str) -> None:
    print(f"[export] {msg}", flush=True)


def die(msg: str) -> None:
    print(f"[export][错误] {msg}", file=sys.stderr)
    raise SystemExit(1)


def load_policy(path: str):
    """按 checkpoint 的 config 实例化具体策略类，再加载权重。"""
    try:
        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.factory import get_policy_class
    except Exception as e:  # noqa: BLE001
        die(f"import lerobot 失败：{e}\n先装好本工具箱的环境（install-lerobot-rk3588.sh）")

    cfg = PreTrainedConfig.from_pretrained(path)
    cfg.device = "cpu"
    cls = get_policy_class(cfg.type)
    log(f"策略类型: {cfg.type} -> {cls.__name__}")
    policy = cls.from_pretrained(path, config=cfg)
    policy.eval()
    return cfg, policy


def image_size_from(feature) -> tuple[int, int] | None:
    shape = getattr(feature, "shape", None)
    if not shape or len(shape) != 3:
        return None
    c, h, w = shape
    if not all(isinstance(v, int) and v > 0 for v in (c, h, w)):
        return None
    return int(h), int(w)


def extract_stats(pretrained_path: str, cfg):
    """从 checkpoint 的 preprocessor 里抠归一化统计量。

    返回 {feature_key: {"mean": [...], "std": [...]}}。
    抠不到就返回 {}，并在 sidecar 里标 normalized_inputs=false，
    板端 runner 会要求手工给 --stats，不会悄悄算错。
    """
    try:
        from lerobot.policies.factory import make_pre_post_processors

        pre, _post = make_pre_post_processors(cfg, pretrained_path=pretrained_path)
    except Exception as e:  # noqa: BLE001
        log(f"读 preprocessor 失败（不影响导出，但统计量要自己给）：{e}")
        return {}

    stats: dict[str, dict[str, list[float]]] = {}
    for step in getattr(pre, "steps", []):
        sub = getattr(step, "stats", None)
        if not isinstance(sub, dict):
            continue
        for key, values in sub.items():
            if not isinstance(values, dict):
                continue
            out = {}
            for name in ("mean", "std"):
                tensor = values.get(name)
                if tensor is None:
                    continue
                try:
                    flat = tensor.detach().cpu().float().flatten().tolist()
                except Exception:  # noqa: BLE001
                    continue
                if flat:
                    out[name] = [round(float(v), 8) for v in flat]
            if out:
                stats.setdefault(key, {}).update(out)
    if stats:
        log(f"归一化统计量: {', '.join(sorted(stats))}")
    else:
        log("checkpoint 里没有可用的归一化统计量（旧版保存格式？）")
    return stats


def guess_state_key(cfg) -> str | None:
    try:
        from lerobot.utils.constants import OBS_STATE

        if OBS_STATE in cfg.input_features:
            return OBS_STATE
    except Exception:  # noqa: BLE001
        pass
    for key in cfg.input_features:
        if key.endswith("state"):
            return key
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="LeRobot 策略 -> ONNX（RK3588/RKNN 用）")
    ap.add_argument("--policy", required=True, help="checkpoint 目录或 Hub repo id")
    ap.add_argument("--out", required=True, help="输出 .onnx 路径")
    ap.add_argument("--sidecar", default=None, help="侧车 JSON（默认与 --out 同名 .inputs.json）")
    ap.add_argument("--cameras", default=None, help="逗号分隔的相机 key；默认用 checkpoint 里的全部")
    ap.add_argument("--image-size", default=None, help="HxW 覆盖，例如 480x640")
    ap.add_argument("--opset", type=int, default=17, help="ONNX opset（RKNN 2.3/2.5 建议 17）")
    ap.add_argument("--batch", type=int, default=1, help="batch（板端固定 1）")
    ap.add_argument("--no-verify", action="store_true", help="跳过 onnx/onnxruntime 校验")
    args = ap.parse_args()

    try:
        import torch
    except Exception as e:  # noqa: BLE001
        die(f"import torch 失败：{e}")

    out_path = Path(args.out)
    sidecar_path = Path(args.sidecar) if args.sidecar else out_path.with_suffix(".inputs.json")

    cfg, policy = load_policy(args.policy)

    # ---- 输入特征：相机 + 状态
    image_feats = dict(cfg.image_features)  # {key: PolicyFeature}
    if args.cameras:
        keys = [k.strip() for k in args.cameras.split(",") if k.strip()]
        missing = [k for k in keys if k not in image_feats]
        if missing:
            die(f"--cameras 里有 checkpoint 不认识的 key: {missing}\n可用: {sorted(image_feats)}")
        image_keys = keys
    else:
        image_keys = sorted(image_feats)

    if not image_keys:
        die("这个 checkpoint 没有图像输入（纯状态策略先别走 NPU 这条路）")

    state_key = guess_state_key(cfg)
    if state_key is None:
        die(f"找不到状态输入，input_features: {sorted(cfg.input_features)}")

    override = None
    if args.image_size:
        try:
            h, w = args.image_size.lower().split("x")
            override = (int(h), int(w))
        except Exception:
            die("--image-size 格式应为 480x640")

    tensors = {}
    image_meta = []
    for idx, key in enumerate(image_keys):
        feat = image_feats[key]
        hw = override or image_size_from(feat)
        if hw is None:
            die(f"相机 {key} 的尺寸读不到，请用 --image-size 指定")
        c = 3
        shape = getattr(feat, "shape", (3, hw[0], hw[1]))
        c = int(shape[0]) if shape and len(shape) == 3 else 3
        name = f"image_{idx}"
        tensors[name] = torch.zeros(args.batch, c, hw[0], hw[1])
        image_meta.append(
            {
                "key": key,
                "name": name,
                "shape": [args.batch, c, hw[0], hw[1]],
                "height": hw[0],
                "width": hw[1],
                "color_order": "RGB",
            }
        )
        log(f"相机 {key}: {name} {tuple(tensors[name].shape)}")

    state_shape = getattr(cfg.input_features[state_key], "shape", None)
    if not state_shape or not isinstance(state_shape[0], int):
        die(f"状态维度读不到：{state_shape}")
    dim = int(state_shape[0])
    tensors["state"] = torch.zeros(args.batch, dim)
    log(f"状态 {state_key}: state {tuple(tensors['state'].shape)}")

    stats = extract_stats(args.policy, cfg)

    # ---- 包装模块：把 (state, *images) 拼回 policy 要的 batch
    class Wrapper(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.policy = policy
            self.image_keys = list(image_keys)
            self.state_key = state_key

        def forward(self, state, *images):
            batch = {self.state_key: state}
            for key, img in zip(self.image_keys, images):
                batch[key] = img
            with torch.no_grad():
                out = self.policy.predict_action_chunk(batch)
            if hasattr(out, "action"):
                out = out.action
            elif isinstance(out, dict):
                out = out["action"]
            return out

    wrapper = Wrapper().eval()

    # 输入顺序必须与 RKNN 侧一致：state 在前，图像按 image_0..N-1
    input_names = ["state"] + [m["name"] for m in image_meta]
    args_tuple = (tensors["state"], *[tensors[m["name"]] for m in image_meta])

    log(f"导出 ONNX（opset {args.opset}）-> {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # dynamo=False：走 legacy exporter。torch 2.11 默认 dynamo=True，
        # 出来的图 RKNN 解析不了，这里必须显式关掉。
        torch.onnx.export(
            wrapper,
            args_tuple,
            str(out_path),
            input_names=input_names,
            output_names=["actions"],
            opset_version=args.opset,
            do_constant_folding=True,
            dynamo=False,
        )
    except Exception as e:  # noqa: BLE001
        die(f"ONNX 导出失败：{e}")

    # ---- 校验
    out_shape = None
    if not args.no_verify:
        try:
            import onnx

            model = onnx.load(str(out_path))
            onnx.checker.check_model(model)
            dims = model.graph.output[0].type.tensor_type.shape.dim
            out_shape = [int(d.dim_value) if d.HasField("dim_value") else -1 for d in dims]
            log(f"ONNX 校验通过，输出 actions {out_shape}")
        except Exception as e:  # noqa: BLE001
            log(f"ONNX 校验警告：{e}")

        try:
            import numpy as np
            import onnxruntime as ort

            sess = ort.InferenceSession(str(out_path), providers=["CPUExecutionProvider"])
            feeds = {
                "state": tensors["state"].numpy(),
                **{m["name"]: tensors[m["name"]].numpy() for m in image_meta},
            }
            got = sess.run(None, feeds)[0]
            with torch.no_grad():
                ref = wrapper(*args_tuple).numpy()
            diff = float(np.max(np.abs(got - ref)))
            log(f"onnxruntime 与 torch 最大误差: {diff:.3e}")
            if diff > 1e-3:
                log("误差偏大，先别拿去量化，检查导出是否被裁剪过头")
        except ImportError:
            log("没装 onnxruntime，跳过数值对比（pip install onnxruntime 可补）")
        except Exception as e:  # noqa: BLE001
            log(f"onnxruntime 对比跳过：{e}")

    if out_shape is None:
        try:
            import onnx

            m = onnx.load(str(out_path))
            dims = m.graph.output[0].type.tensor_type.shape.dim
            out_shape = [int(d.dim_value) if d.HasField("dim_value") else -1 for d in dims]
        except Exception:  # noqa: BLE001
            out_shape = [args.batch, int(getattr(cfg, "chunk_size", 0) or 0),
                         int(getattr(cfg.input_features[state_key], "shape", [0])[0])]

    # ---- 侧车：板端 runner 靠它做归一化 + 摆输入
    sidecar = {
        "format": "lerobot-rknn/1",
        "policy": getattr(cfg, "type", "unknown"),
        "checkpoint": str(args.policy),
        "chunk_size": int(getattr(cfg, "chunk_size", 0) or 0),
        "n_action_steps": getattr(cfg, "n_action_steps", None),
        "state": {
            "key": state_key,
            "name": "state",
            "shape": [args.batch, dim],
            "mean": stats.get(state_key, {}).get("mean"),
            "std": stats.get(state_key, {}).get("std"),
        },
        "images": [
            {
                **m,
                "mean": stats.get(m["key"], {}).get("mean"),
                "std": stats.get(m["key"], {}).get("std"),
            }
            for m in image_meta
        ],
        "output": {"name": "actions", "shape": out_shape or []},
        "normalized_inputs": bool(stats),
        "notes": [
            "输入顺序固定为: state, image_0..N-1（NCHW, float32）",
            "图像应先转 RGB、缩放到 height/width、除以 255，再按 mean/std 归一化",
            "归一化统计量来自 checkpoint 的 preprocessor；为空则 normalized_inputs=false",
        ],
    }
    sidecar_path.write_text(json.dumps(sidecar, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"侧车已写: {sidecar_path}")

    size_mb = out_path.stat().st_size / 1024 / 1024
    print()
    print(f"完成：{out_path}（{size_mb:.1f} MB）")
    print(f"       {sidecar_path}")
    print()
    print("下一步（在 x86_64 Linux 上，需要 rknn-toolkit2）：")
    print(f"  python rk3588/onnx2rknn.py --onnx {out_path.name} --out "
          f"{out_path.stem}.rknn --sidecar {sidecar_path.name}")
    print("再把 .rknn 和 .inputs.json 一起拷到板子上，用：")
    print(f"  ./rk3588-check.sh --model {out_path.stem}.rknn")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
