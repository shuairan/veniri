import re
from abc import ABC, abstractmethod
from typing import cast, Any

from niripy.events import  WindowOpenedOrChanged
from pydantic import BaseModel, computed_field

from veniri.StateTracker import StateTracker
from veniri.veniri_events import AnyEvent


class Filter(ABC, BaseModel):
    @computed_field
    @property
    def name(self) -> str:
        return self.__class__.__name__

    @abstractmethod
    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        pass

    def supports_event_type(self, event_type: type[AnyEvent]) -> bool:
        return any(issubclass(event_type, supported) for supported in self.supported_events())

    @abstractmethod
    def predicate(self, event: AnyEvent, state: StateTracker) -> bool:
        pass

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
            event = cast(WindowOpenedOrChanged, event)
            win_id = event.window.id
            window = state.get_window(win_id)
            return self.match_all_params(window)
        return False

        #        update_matched(win)
        #    windows = {win["id"]: win for win in changed["windows"]}
        #elif changed := event.get("WindowOpenedOrChanged"):
        #    win = changed["window"]
        #    update_matched(win)
        #    windows[win["id"]] = win
        #elif changed := event.get("WindowClosed"):
        #    del windows[changed["id"]]