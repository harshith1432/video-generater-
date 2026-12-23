"""Add expression controls to the Kokoro ONNX model.

Kokoro predicts how long each sound lasts, its pitch and its energy, but the
published file hides them. This adds three inputs that adjust those values and
returns the values themselves, so words can be stressed inside the model
instead of being stretched afterwards. It also gives exact word times.
"""

from pathlib import Path

import onnx
from onnx import TensorProto, helper

DURATION = "/encoder/Div_output_0"
FRAMES = "/encoder/Clip_output_0"
PITCH = "/encoder/Squeeze_output_0"
ENERGY = "/encoder/Squeeze_1_output_0"


def prepare(source: Path, target: Path) -> None:
    model = onnx.load(str(source))
    graph = model.graph

    def splice(name: str, op: str, control: str) -> None:
        for index, node in enumerate(graph.node):
            if name in node.output:
                break
        else:
            raise RuntimeError(f"{source.name} is not the expected Kokoro v1.0 file: {name} is missing")
        node.output[list(node.output).index(name)] = f"{name}_raw"
        graph.node.insert(index + 1, helper.make_node(op, [f"{name}_raw", control], [name], name=f"control_{control}"))
        graph.input.append(helper.make_tensor_value_info(control, TensorProto.FLOAT, [f"{control}_a", f"{control}_b"]))
        graph.output.append(helper.make_empty_tensor_value_info(f"{name}_raw"))

    splice(DURATION, "Mul", "duration_scale")
    splice(PITCH, "Mul", "pitch_scale")
    splice(ENERGY, "Add", "energy_add")
    graph.output.append(helper.make_empty_tensor_value_info(FRAMES))
    partial = target.with_suffix(".part")
    onnx.save(model, str(partial))
    partial.replace(target)
