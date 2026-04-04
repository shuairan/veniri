from veniri.rules.actions import Action, ApplyDefaultColumnWidthAction, NiriCmd, RestoreToColumn, SetWindowSize, SpawnSh
from veniri.rules.filter import AtStartupMatcher, ParamMatcher, PidExistsMatcher
from veniri.rules.types import Matcher


ACTION_REGISTRY: dict[str, type[Action]] = {
    "apply-default-column-width": ApplyDefaultColumnWidthAction,
    "niri-cmd": NiriCmd,
    "restore-to-column": RestoreToColumn,
    "set-window-size": SetWindowSize,
    "spawn-sh": SpawnSh,
}

# Matchers keyed by param name. Params not found here use DEFAULT_MATCHER.
MATCHER_REGISTRY: dict[str, Matcher] = {
    "at-startup": AtStartupMatcher(),
    "pid-exists": PidExistsMatcher(),
}

DEFAULT_MATCHER: Matcher = ParamMatcher()
