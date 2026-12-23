# SPDX-License-Identifier: GPL-3.0-or-later
"""Adds two things to a Piper voice: the length of every sound as an output, and a way to set it."""

from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

LENGTHS = "natural_lengths"


def prepare(source: Path, target: Path) -> None:
    model = onnx.load(str(source))
    graph = model.graph
    places = [index for index, node in enumerate(graph.node) if node.op_type == "Ceil"]
    if len(places) != 1:
        raise RuntimeError(f"This voice file has an unexpected layout: {source.name}")
    ceil = graph.node[places[0]]
    natural = ceil.input[0]
    # used = natural * (1 - fixed) + wanted * fixed
    graph.initializer.append(numpy_helper.from_array(np.float32([1.0]), "one_for_lengths"))
    nodes = [
        helper.make_node("Identity", [natural], [LENGTHS]),
        helper.make_node("Sub", ["one_for_lengths", "fixed"], ["natural_share"]),
        helper.make_node("Mul", [natural, "natural_share"], ["natural_part"]),
        helper.make_node("Mul", ["wanted_lengths", "fixed"], ["wanted_part"]),
        helper.make_node("Add", ["natural_part", "wanted_part"], ["used_lengths"]),
    ]
    ceil.input[0] = "used_lengths"
    for offset, node in enumerate(nodes):
        graph.node.insert(places[0] + offset, node)
    graph.input.append(helper.make_tensor_value_info("wanted_lengths", TensorProto.FLOAT, [1, 1, None]))
    graph.input.append(helper.make_tensor_value_info("fixed", TensorProto.FLOAT, [1]))
    graph.output.append(helper.make_tensor_value_info(LENGTHS, TensorProto.FLOAT, [1, 1, None]))
    onnx.save(model, str(target))
