from veniri.rules.actions import (
    Action,
    ApplyDefaultColumnWidthAction,
    NiriCmd,
    ReplacePreviousWindow,
    RestoreToColumn,
    SetWindowSize,
    SpawnSh,
)
from veniri.rules.filter import (
    IsFullscreenMatcher,
    NewProcessMatcher,
    NewWindowMatcher,
    ParamMatcher,
    PreviousWindowMatcher,
)
from veniri.rules.types import Matcher


ACTION_REGISTRY: dict[str, type[Action]] = {
    "apply-default-column-width": ApplyDefaultColumnWidthAction,
    "niri-cmd": NiriCmd,
    "replace-previous-window": ReplacePreviousWindow,
    "restore-to-column": RestoreToColumn,
    "set-window-size": SetWindowSize,
    "spawn-sh": SpawnSh,
}

# Matchers keyed by param name. Params not found here use DEFAULT_MATCHER.
MATCHER_REGISTRY: dict[str, Matcher] = {
    "is-fullscreen": IsFullscreenMatcher(),
    "new-window": NewWindowMatcher(),
    "new-process": NewProcessMatcher(),
}

DEFAULT_MATCHER: Matcher = ParamMatcher()
PREVIOUS_WINDOW_MATCHER: Matcher = PreviousWindowMatcher()
