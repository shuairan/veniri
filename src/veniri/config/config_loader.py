import pathlib

import kdl

from veniri.config.kdl_transformer import transform_kdl_document
from veniri.config.output_config import OutputsConfig
from veniri.config.rule_config import RuleConfig, SequenceRuleConfig


class ConfigLoader:
    def __init__(self, path: pathlib.Path) -> None:
        with pathlib.Path(path).open("r", encoding="utf-8") as f:
            doc = kdl.parse(f.read())

        raw = transform_kdl_document(doc)
        context: dict = {}

        if raw["outputs"] is not None:
            self.outputs_config: OutputsConfig | None = OutputsConfig.model_validate(raw["outputs"])
            context["outputs_config"] = self.outputs_config
        else:
            self.outputs_config = None

        self.rules_config = [
            RuleConfig.model_validate(r, context=context) for r in raw["rules"]
        ]
        self.sequence_rules_config = [
            SequenceRuleConfig.model_validate(s, context=context) for s in raw["sequences"]
        ]
