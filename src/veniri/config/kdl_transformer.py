"""Transform a parsed KDL document into plain dicts for Pydantic validation.

This module is the only place that touches the kdl-py API (node.args, node.props, etc.).
Everything downstream works with plain Python dicts.
"""

from typing import Any

import kdl
from kdl import Node

from veniri.rules.registry import ACTION_REGISTRY


def transform_kdl_document(doc: kdl.Document) -> dict[str, Any]:
    return {
        "outputs": _transform_outputs(doc),
        "rules": _transform_rules(doc),
        "sequences": _transform_sequences(doc),
    }


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------

def _transform_outputs(doc: kdl.Document) -> dict[str, Any] | None:
    outputs_node = doc.get("outputs")
    if outputs_node is None:
        return None

    result: dict[str, Any] = {}
    for output in outputs_node.getAll("output"):
        name = output.args[0]
        width_node = output.get("default-column-width")
        if width_node is None:
            msg = f"output '{name}': missing 'default-column-width'"
            raise ValueError(msg)
        proportion_node = width_node.get("proportion")
        if proportion_node is None:
            msg = f"output '{name}': missing 'proportion' in 'default-column-width'"
            raise ValueError(msg)
        result[name] = {"default_column_width": proportion_node.args[0]}

    return result


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

def _transform_rules(doc: kdl.Document) -> list[dict[str, Any]]:
    rules_node = doc.get("rules")
    if rules_node is None:
        return []

    return [
        {
            "event_type": rule.args[0],
            "actions": _transform_actions(rule),
            "matches": _transform_matches(rule),
            "excludes": _transform_excludes(rule),
        }
        for rule in rules_node.getAll("on")
    ]


# ---------------------------------------------------------------------------
# Sequences
# ---------------------------------------------------------------------------

def _transform_sequences(doc: kdl.Document) -> list[dict[str, Any]]:
    sequences_node = doc.get("sequences")
    if sequences_node is None:
        return []

    sequences: list[dict[str, Any]] = []
    for node in sequences_node.getAll("sequence"):
        steps: list[dict[str, Any]] = []
        top_level_actions: list[dict[str, Any]] = []
        break_on: list[str] = []

        for child in node.nodes:
            if child.name == "on":
                steps.append({
                    "event_type": child.args[0],
                    "actions": _transform_actions(child),
                    "matches": _transform_matches(child),
                    "excludes": _transform_excludes(child),
                })
            elif child.name == "break":
                break_on.append(child.args[0])
            elif child.name in ACTION_REGISTRY:
                top_level_actions.append(_transform_action(child))

        sequences.append({
            "name": node.args[0] if node.args else None,
            "within_seconds": float(node.props["within"]) if "within" in node.props else None,
            "strict": bool(node.props.get("strict", False)),
            "steps": steps,
            "actions": top_level_actions,
            "break_on": break_on,
        })

    return sequences


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _transform_action(node: Node) -> dict[str, Any]:
    return {
        "name": node.name,
        "args": list(node.args),
        "props": dict(node.props),
    }


def _transform_actions(parent: Node) -> list[dict[str, Any]]:
    return [
        _transform_action(child)
        for child in parent.nodes
        if child.name in ACTION_REGISTRY
    ]


def _transform_matches(parent: Node) -> list[dict[str, Any]]:
    matches = [dict(child.props) for child in parent.nodes if child.name == "match"]
    if parent.props:
        matches.insert(0, dict(parent.props))
    return matches


def _transform_excludes(parent: Node) -> list[dict[str, Any]]:
    return [dict(child.props) for child in parent.nodes if child.name == "exclude"]
