import kdl

from src.vevini.actions import Action, ApplyDefaultColumnWidthAction, NiriCmd
from src.vevini.config.models import RuleConfig, OutputsConfig, EVENT_NAME_TO_TYPE, pascal_to_kebab
from src.vevini.vvn_events import AnyEvent

ACTION_REGISTRY: dict[str, type[Action]] = {
    "apply-default-column-width": ApplyDefaultColumnWidthAction,
    "niri-cmd": NiriCmd,
}

def load_config(path="config.kdl"):
    doc = kdl.parse(open(path).read())

    output_defaults = parse_outputs_config(doc)
    rules = parse_rules_config(doc)

    return output_defaults, rules

def parse_outputs_config(doc: kdl.Document) -> OutputsConfig:
    result = {}

    for output in doc.get("outputs").getAll("output"):
        name = output.args[0]
        width_node = output.get("default-column-width")
        proportion = width_node.get("proportion").args[0]
        result[name] = proportion

    return OutputsConfig.model_validate({
        name: {"default_column_width": proportion}
        for name, proportion in result.items()
    })

def parse_rules_config(doc: kdl.Document) -> list[RuleConfig]:
    rules = []
    for rule in doc.get("rules").getAll("on"):
        event_name = rule.args[0]
        event_type = resolve_event_type(event_name)
        actions = parse_actions(rule)

        for action in actions:
            if not action.supports_event_type(event_type):
                supported_events_names = [pascal_to_kebab(name.__name__) for name in action.supported_events()]
                raise ValueError(
                    f"Action '{action.name}' does not support event '{event_name}'. "
                    f"Supported: {supported_events_names}"
                )
        r = RuleConfig(event_type=event_type, actions=actions)
        rules.append(r)
    return rules

def parse_actions(rule) -> list[Action]:
    actions = []
    for node in rule.nodes:
        action_name = node.name
        kwargs = {"params": dict(node.props)}
        if node.args:
            kwargs["cmd"] = node.args[0]
        actions.append(ACTION_REGISTRY[action_name].model_validate(kwargs))
    return actions

def resolve_event_type(event_name) -> type[AnyEvent]:
    event_type = EVENT_NAME_TO_TYPE.get(event_name)
    if event_type is None:
        raise ValueError(f"Unknown event '{event_name}', known: {list(EVENT_NAME_TO_TYPE.keys())}")
    return event_type