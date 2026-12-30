"""Transform a parsed KDL document into plain dicts for Pydantic validation.

This module is the only place that touches the kdl-py API (node.args, node.props, etc.).
Unknown nodes and properties are rejected here, so that typos don't silently disable a rule.
"""

from collections.abc import Iterable
from typing import Any

import kdl
from kdl import Node

from veniri.rules.registry import ACTION_REGISTRY


def transform_kdl_document(doc: kdl.Document) -> dict[str, Any]:
    _check_names(doc.nodes, {"rules", "sequences", "outputs"}, "config")
    return {
        "outputs": _transform_outputs(doc),
        "rules": [_transform_on(node) for node in _block_children(doc, "rules", {"on"})],
        "sequences": [_transform_sequence(node) for node in _block_children(doc, "sequences", {"sequence"})],
    }


def _check_names(nodes: Iterable[Node], allowed: Iterable[str], where: str) -> None:
    for node in nodes:
        if node.name not in allowed:
            raise ValueError(f"{where}: unknown entry '{node.name}', expected one of: {', '.join(sorted(allowed))}")


def _block_children(doc: kdl.Document, block_name: str, allowed: set[str]) -> list[Node]:
    """Children of all top-level blocks with this name; a block may appear more than once."""
    children = [child for block in doc.getAll(block_name) for child in block.nodes]
    _check_names(children, allowed, block_name)
    return children


def _single_arg(node: Node, what: str) -> Any:
    if len(node.args) != 1:
        raise ValueError(f"'{node.name}' needs exactly one {what}, got {len(node.args)}")
    return _plain(node.args[0])


def _plain(value: Any) -> Any:
    """KDL has only one number type and kdl-py returns floats, but niri expects integers for ids and sizes."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _props(node: Node) -> dict[str, Any]:
    return {key: _plain(value) for key, value in node.props.items()}


def _transform_outputs(doc: kdl.Document) -> dict[str, Any] | None:
    if doc.get("outputs") is None:
        return None

    result: dict[str, Any] = {}
    for output in _block_children(doc, "outputs", {"output"}):
        name = _single_arg(output, "output name")
        _check_names(output.nodes, {"default-column-width"}, f"output '{name}'")
        width_node = output.get("default-column-width")
        if width_node is None:
            raise ValueError(f"output '{name}': missing 'default-column-width'")
        proportion_node = width_node.get("proportion")
        if proportion_node is None:
            raise ValueError(f"output '{name}': missing 'proportion' in 'default-column-width'")
        result[name] = {"default_column_width": _single_arg(proportion_node, "number")}

    return result


def _transform_on(node: Node) -> dict[str, Any]:
    event_type = _single_arg(node, "event name")
    _check_names(node.nodes, {"match", "exclude", *ACTION_REGISTRY}, f"on \"{event_type}\"")
    matches = [_props(child) for child in node.nodes if child.name == "match"]
    if node.props:
        matches.insert(0, _props(node))
    return {
        "event_type": event_type,
        "matches": matches,
        "excludes": [_props(child) for child in node.nodes if child.name == "exclude"],
        "actions": _transform_actions(node),
    }


def _transform_sequence(node: Node) -> dict[str, Any]:
    _check_names(node.nodes, {"on", "break", *ACTION_REGISTRY}, "sequence")
    props = _props(node)
    unknown = props.keys() - {"name", "within", "strict", "same-window"}
    if unknown:
        raise ValueError(
            f"sequence: unknown property {', '.join(sorted(unknown))}; "
            "expected name, within, strict or same-window",
        )
    return {
        "name": props.get("name", node.args[0] if node.args else None),
        "within_seconds": props.get("within"),
        "strict": props.get("strict", False),
        "same_window": props.get("same-window", False),
        "steps": [_transform_on(child) for child in node.nodes if child.name == "on"],
        "break_on": [_single_arg(child, "event name") for child in node.nodes if child.name == "break"],
        "actions": _transform_actions(node),
    }


def _transform_actions(parent: Node) -> list[dict[str, Any]]:
    return [
        {"name": child.name, "args": [_plain(arg) for arg in child.args], "props": _props(child)}
        for child in parent.nodes
        if child.name in ACTION_REGISTRY
    ]
