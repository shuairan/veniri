import kdl

from veniri.config.output_config import OutputsConfig
from veniri.rules.actions import Action
from veniri.rules.filter import Filter
from veniri.rules.registry import ACTION_REGISTRY, FILTER_REGISTRY
from veniri.config.rule_config import RuleConfig, EVENT_NAME_TO_TYPE, SequenceRuleConfig, SequenceStep
from veniri.veniri_events import AnyEvent

class ConfigLoader:
    def __init__(self, path="config.kdl"):
        self.doc = kdl.parse(open(path).read())
        self.outputs_config = self._parse_outputs_config()
        self.rules_config = self._parse_rules_config()
        self.sequence_rules_config = self._parse_sequence_rules()

    def _parse_outputs_config(self) -> OutputsConfig | None:
        result = {}

        outputs_node = self.doc.get("outputs")
        if outputs_node is not None:
            for output in outputs_node.getAll("output"):
                name = output.args[0]
                width_node = output.get("default-column-width")
                assert width_node is not None, f"Missing 'default-column-width' for '{name}'"
                proportion_node = width_node.get("proportion")
                assert proportion_node is not None, f"Missing 'proportion' for '{name}'"
                result[name] = proportion_node.args[0]

            return OutputsConfig.model_validate(
                {name: {"default_column_width": proportion} for name, proportion in result.items()}
            )
        return None

    def _parse_rules_config(self) -> list[RuleConfig]:
        rules = []

        rules_node = self.doc.get("rules")
        assert rules_node is not None, "Missing 'rules' node in config"

        for rule in rules_node.getAll("on"):
            event_name = rule.args[0]
            event_type = self._resolve_event_type(event_name)
            actions = self._parse_actions(rule)
            filters = self._parse_filters(rule)
            rules.append(RuleConfig(event_type=event_type, actions=actions, filters=filters))
        return rules

    def _parse_sequence_rules(self) -> list[SequenceRuleConfig]:
        rules = []
        rules_node = self.doc.get("rules")
        assert rules_node is not None

        for node in rules_node.getAll("sequence"):
            within = float(node.props.get("within", 1.0))
            steps = []
            actions = []

            for child in node.nodes:
                if child.name == "on":
                    event_type = self._resolve_event_type(child.args[0])
                    actions = self._parse_actions(child)
                    filters = self._parse_filters(child)
                    steps.append(SequenceStep(event_type=event_type, filters=filters, actions=actions))
                elif child.name in ACTION_REGISTRY:
                    actions.append(self._parse_single_action(child))
            allow_gaps = node.props.get("allow-gaps", False)
            rules.append(SequenceRuleConfig(steps=steps, within_seconds=within, allow_gaps=allow_gaps, actions=actions))
        return rules

    def _parse_single_action(self, node) -> Action:
        action_cls = ACTION_REGISTRY[node.name]
        kwargs = {"params": dict(node.props)}
        if node.args:
            kwargs["cmd"] = node.args[0]
        kwargs |= {k: getattr(self, k) for k in action_cls.model_fields.keys() if hasattr(self, k)}
        return action_cls.model_validate(kwargs)

    def _parse_actions(self, rule) -> list[Action]:
        return [
            self._parse_single_action(node)
            for node in rule.nodes
            if node.name in ACTION_REGISTRY
        ]

    def _parse_filters(self, rule) -> list[Filter]:
        filters = []
        for node in rule.nodes:
            if filtered := FILTER_REGISTRY.get(node.name):
                kwargs = {"params": dict(node.props)}
                filters.append(filtered.model_validate(kwargs))
        return filters


    def _resolve_event_type(self, event_name) -> type[AnyEvent]:
        event_type = EVENT_NAME_TO_TYPE.get(event_name)
        if event_type is None:
            raise ValueError(f"Unknown event '{event_name}', known: {list(EVENT_NAME_TO_TYPE.keys())}")
        return event_type
