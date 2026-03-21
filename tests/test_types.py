from niripy import Instance
from niripy.events import NiriEvent

from veniri.rules.filter import ParamMatcher
from veniri.rules.registry import ACTION_REGISTRY, FILTER_REGISTRY
from veniri.rules.types import Action, Filter
from veniri.state_tracker import StateTracker
from veniri.veniri_events import AnyEvent, VeniriEvent, VnrWindowChangedMonitor


# ---------------------------------------------------------------------------
# Concrete subclasses for testing the abstract base classes
# ---------------------------------------------------------------------------

class WindowAction(Action):
    """Supports only VnrWindowChangedMonitor."""
    def supported_events(self):
        return (VnrWindowChangedMonitor,)

    def execute(self, event: AnyEvent, niri: Instance) -> None:
        pass


class AnyEventFilter(Filter):
    """Supports any NiriEvent or VeniriEvent."""
    def supported_events(self):
        return (NiriEvent, VeniriEvent)

    def predicate(self, event: AnyEvent, state: StateTracker) -> bool:
        return True


# ---------------------------------------------------------------------------
# EventSupportMixin.supports_event_type
# ---------------------------------------------------------------------------

class TestSupportsEventType:
    def test_exact_match(self):
        assert WindowAction().supports_event_type(VnrWindowChangedMonitor) is True

    def test_unrelated_type_not_supported(self):
        assert WindowAction().supports_event_type(VeniriEvent) is False

    def test_subclass_is_supported(self):
        # VnrWindowChangedMonitor extends VeniriEvent
        # AnyEventFilter supports VeniriEvent → must accept VnrWindowChangedMonitor
        assert AnyEventFilter().supports_event_type(VnrWindowChangedMonitor) is True

    def test_niri_event_not_supported_by_window_action(self):
        assert WindowAction().supports_event_type(NiriEvent) is False


# ---------------------------------------------------------------------------
# EventSupportMixin.name (computed_field)
# ---------------------------------------------------------------------------

class TestNameProperty:
    def test_name_equals_class_name(self):
        assert WindowAction().name == "WindowAction"

    def test_name_for_param_matcher(self):
        assert ParamMatcher(params={}).name == "ParamMatcher"


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

class TestRegistry:
    def test_action_registry_keys(self):
        assert set(ACTION_REGISTRY.keys()) == {"apply-default-column-width", "niri-cmd", "spawn-sh"}

    def test_filter_registry_keys(self):
        assert set(FILTER_REGISTRY.keys()) == {"match"}

    def test_registry_values_are_types(self):
        for name, cls in ACTION_REGISTRY.items():
            assert issubclass(cls, Action), f"{name!r} must be an Action subclass"

    def test_filter_registry_values_are_types(self):
        for name, cls in FILTER_REGISTRY.items():
            assert issubclass(cls, Filter), f"{name!r} must be a Filter subclass"
