import kdl
from pydantic import BaseModel, RootModel

from veniri.rules.actions import Action
from veniri.rules.filter import Filter
from veniri.rules.registry import ACTION_REGISTRY, FILTER_REGISTRY
from veniri.rules.rule_config import RuleConfig, EVENT_NAME_TO_TYPE
from veniri.veniri_events import AnyEvent


class OutputConfig(BaseModel):
    default_column_width: float


class OutputsConfig(RootModel[dict[str, OutputConfig]]):
    def __getitem__(self, output_name: str) -> OutputConfig:
        return self.root[output_name]

    def get(self, output_name: str) -> OutputConfig | None:
        return self.root.get(output_name)

    def __iter__(self):
        return iter(self.root)

    def items(self):
        return self.root.items()


def load_config(path="config.kdl"):
    doc = kdl.parse(open(path).read())
    return parse_outputs_config(doc), parse_rules_config(doc)


def parse_outputs_config(doc: kdl.Document) -> OutputsConfig:
    result = {}

    outputs_node = doc.get("outputs")
    assert outputs_node is not None, "Missing 'outputs' node in config"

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


def parse_rules_config(doc: kdl.Document) -> list[RuleConfig]:
    rules = []

    rules_node = doc.get("rules")
    assert rules_node is not None, "Missing 'rules' node in config"

    for rule in rules_node.getAll("on"):
        event_name = rule.args[0]
        event_type = resolve_event_type(event_name)
        actions = parse_actions(rule)
        filters = parse_filters(rule)

        for action in actions:
            if not action.supports_event_type(event_type):
                supported_events_names = [t.__name__ for t in action.supported_events()]
                raise ValueError(
                    f"Action '{action.name}' does not support event '{event_name}'. Supported: {supported_events_names}"
                )
        rules.append(RuleConfig(event_type=event_type, actions=actions, filters=filters))
    return rules


def parse_actions(rule) -> list[Action]:
    actions = []
    for node in rule.nodes:
        if action := ACTION_REGISTRY.get(node.name):
            kwargs = {"params": dict(node.props)}
            if node.args:
                kwargs["cmd"] = node.args[0]
            actions.append(action.model_validate(kwargs))
    return actions

def parse_filters(rule) -> list[Filter]:
    filters = []
    for node in rule.nodes:
        if filtered := FILTER_REGISTRY.get(node.name):
            kwargs = {"params": dict(node.props)}
            filters.append(filtered.model_validate(kwargs))
    return filters


def resolve_event_type(event_name) -> type[AnyEvent]:
    event_type = EVENT_NAME_TO_TYPE.get(event_name)
    if event_type is None:
        raise ValueError(f"Unknown event '{event_name}', known: {list(EVENT_NAME_TO_TYPE.keys())}")
    return event_type
