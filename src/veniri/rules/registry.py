from veniri.rules.actions import Action, ApplyDefaultColumnWidthAction, NiriCmd, SpawnSh
from veniri.rules.filter import Filter, ParamMatcher


ACTION_REGISTRY: dict[str, type[Action]] = {
    "apply-default-column-width": ApplyDefaultColumnWidthAction,
    "niri-cmd": NiriCmd,
    "spawn-sh": SpawnSh,
}

FILTER_REGISTRY: dict[str, type[Filter]] = {
    "match": ParamMatcher,

}
