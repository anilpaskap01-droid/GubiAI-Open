"""Weight-only INT8 compression for ONNX speech models (Piper / VITS).

Every large float32 weight is stored as int8 with a per-output-channel scale and is
turned back into float32 by a ``DequantizeLinear`` node, so the model still computes in
float32 (no integer kernels, no change of operators) but the file is ~4x smaller.

    python tools/quantize_onnx.py in.onnx out.onnx [--min-size 4096]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper


def quantize_model(src: Path, dst: Path, min_size: int = 4096) -> tuple[int, int, int]:
    model = onnx.load(str(src))
    graph = model.graph
    opset = max((o.version for o in model.opset_import if o.domain in ("", "ai.onnx")), default=13)
    if opset < 13:
        raise SystemExit(f"{src.name}: opset {opset} < 13 (per-axis DequantizeLinear needs 13+)")

    consumers: dict[str, list] = {}
    for node in graph.node:
        for i, name in enumerate(node.input):
            consumers.setdefault(name, []).append((node, i))

    input_names = {i.name for i in graph.input}
    new_inits, dq_nodes = [], []
    done = 0
    for init in list(graph.initializer):
        if init.data_type != TensorProto.FLOAT:
            new_inits.append(init)
            continue
        w = numpy_helper.to_array(init)
        uses = consumers.get(init.name, [])
        if w.ndim < 2 or w.size < min_size or not uses:
            new_inits.append(init)
            continue
        # Channel axis: output channels. Conv: [out, in, k]; ConvTranspose: [in, out, k];
        # MatMul B: [in, out]; Gemm (transB=1): [out, in]; Gather tables: [vocab, dim] -> rows.
        op = uses[0][0].op_type
        if op == "ConvTranspose":
            axis = 1
        elif op == "MatMul":
            axis = w.ndim - 1
        else:
            axis = 0
        moved = np.moveaxis(w, axis, 0).reshape(w.shape[axis], -1)
        scale = np.abs(moved).max(axis=1) / 127.0
        scale[scale == 0] = 1e-8
        shape = [1] * w.ndim
        shape[axis] = -1
        q = np.clip(np.round(w / scale.reshape(shape)), -127, 127).astype(np.int8)

        qname, sname, zname = init.name + "__q", init.name + "__scale", init.name + "__zp"
        new_inits.append(numpy_helper.from_array(q, qname))
        new_inits.append(numpy_helper.from_array(scale.astype(np.float32), sname))
        new_inits.append(numpy_helper.from_array(np.zeros(w.shape[axis], dtype=np.int8), zname))
        dq_nodes.append(helper.make_node("DequantizeLinear", [qname, sname, zname], [init.name],
                                         name=init.name + "__dq", axis=axis))
        if init.name in input_names:
            for gi in list(graph.input):
                if gi.name == init.name:
                    graph.input.remove(gi)
        done += 1

    del graph.initializer[:]
    graph.initializer.extend(new_inits)
    nodes = dq_nodes + list(graph.node)
    del graph.node[:]
    graph.node.extend(nodes)
    onnx.checker.check_model(model)
    onnx.save(model, str(dst))
    return done, src.stat().st_size, dst.stat().st_size


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src", type=Path)
    p.add_argument("dst", type=Path)
    p.add_argument("--min-size", type=int, default=4096)
    a = p.parse_args(argv)
    n, before, after = quantize_model(a.src, a.dst, a.min_size)
    print(f"{a.src.name}: {n} weights -> int8, {before / 1e6:.1f} MB -> {after / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
