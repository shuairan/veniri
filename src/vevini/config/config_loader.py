import kdl

from src.vevini.config.models import RuleConfig, OutputsConfig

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
        event = rule.args[0]
        actions = [node.name for node in rule.nodes]
        r = RuleConfig.model_validate({
            "event": event,
            "actions": [{"type": a} for a in actions]
        })
        rules.append(r)
    return rules