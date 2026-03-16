import re
from typing import cast, Any

from niripy.events import  WindowOpenedOrChanged

from veniri.StateTracker import StateTracker
from veniri.rules.types import Filter
from veniri.veniri_events import AnyEvent


class WindowMatcher(Filter):
    params: dict = {}

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (WindowOpenedOrChanged,)

    def match_all_params(self, obj: Any) -> bool:
        return all(
            re.search(pattern, str(getattr(obj, key.replace('-', '_'), "")))
            for key, pattern in self.params.items()
        )

    def predicate(self, event: AnyEvent, state: StateTracker) -> bool:
        if type(event) is WindowOpenedOrChanged:
            win_id = event.window.id
            window = state.get_window(win_id)
            return self.match_all_params(window)
        return False