import pathlib
from dataclasses import dataclass
from typing import Any

import kdl
from pydantic import BaseModel, ValidationError

from veniri.config.kdl_transformer import transform_kdl_document
from veniri.config.output_config import OutputsConfig
from veniri.config.rule_config import RuleConfig, SequenceRuleConfig


class ConfigError(ValueError):
    """The config file is invalid. The message is meant for the user."""


@dataclass
class VeniriConfig:
    outputs_config: OutputsConfig | None
    rules_config: list[RuleConfig]
    sequence_rules_config: list[SequenceRuleConfig]


def _format_error(err: ValidationError) -> str:
    lines = []
    for e in err.errors():
        loc = " → ".join(str(part) for part in e["loc"])
        msg = e["msg"].removeprefix("Value error, ")
        lines.append(f"  {loc}: {msg}" if loc else f"  {msg}")
    return "\n".join(lines)


def _validate[T: BaseModel](model: type[T], raw: Any, where: str, context: dict[str, Any] | None = None) -> T:
    try:
        return model.model_validate(raw, context=context)
    except ValidationError as e:
        raise ConfigError(f"{where}:\n{_format_error(e)}") from e


class ConfigLoader:
    def __init__(self, path: pathlib.Path) -> None:
        self.path = path

    def load(self) -> VeniriConfig:
        text = self.path.read_text(encoding="utf-8")
        try:
            raw = transform_kdl_document(kdl.parse(text))
        except (kdl.ParseError, ValueError) as e:
            raise ConfigError(str(e)) from e

        outputs_config: OutputsConfig | None = None
        context: dict[str, Any] = {}
        if raw["outputs"] is not None:
            outputs_config = _validate(OutputsConfig, raw["outputs"], "outputs")
            context["outputs_config"] = outputs_config

        return VeniriConfig(
            outputs_config=outputs_config,
            rules_config=[
                _validate(RuleConfig, rule, f"rule #{i} (on \"{rule['event_type']}\")", context)
                for i, rule in enumerate(raw["rules"], start=1)
            ],
            sequence_rules_config=[
                _validate(SequenceRuleConfig, seq, f"sequence #{i} ({seq['name'] or 'unnamed'})", context)
                for i, seq in enumerate(raw["sequences"], start=1)
            ],
        )
