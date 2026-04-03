import pathlib
from dataclasses import dataclass

import kdl
from pydantic import ValidationError

from veniri.config.kdl_transformer import transform_kdl_document
from veniri.config.output_config import OutputsConfig
from veniri.config.rule_config import RuleConfig, SequenceRuleConfig


@dataclass
class VeniriConfig:
    outputs_config: OutputsConfig | None
    rules_config: list[RuleConfig]
    sequence_rules_config: list[SequenceRuleConfig]


class ConfigLoader:
    @staticmethod
    def format_error(err: ValidationError) -> str:
        """Extract human-readable messages from a Pydantic ValidationError."""
        lines = []
        for e in err.errors():
            loc = " → ".join(str(part) for part in e["loc"] if part != "__root__")
            msg = e["msg"].removeprefix("Value error, ")
            if loc:
                lines.append(f"  {loc}: {msg}")
            else:
                lines.append(f"  {msg}")
        return "\n".join(lines)

    def __init__(self, path: pathlib.Path) -> None:
        self.path = path

    def load(self) -> VeniriConfig:
        with pathlib.Path(self.path).open("r", encoding="utf-8") as f:
            doc = kdl.parse(f.read())

        raw = transform_kdl_document(doc)
        context: dict = {}

        outputs_config: OutputsConfig | None = None
        if raw["outputs"] is not None:
            outputs_config = OutputsConfig.model_validate(raw["outputs"])
            context["outputs_config"] = outputs_config

        return VeniriConfig(
            outputs_config=outputs_config,
            rules_config=[RuleConfig.model_validate(r, context=context) for r in raw["rules"]],
            sequence_rules_config=[SequenceRuleConfig.model_validate(s, context=context) for s in raw["sequences"]],
        )
