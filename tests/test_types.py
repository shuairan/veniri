"""Tests for veniri.rules.types and veniri.rules.registry."""

from niripy import Instance
from niripy.events import NiriEvent

from veniri.rules.registry import ACTION_REGISTRY, DEFAULT_MATCHER, MATCHER_REGISTRY
from veniri.rules.types import Action, Matcher
from veniri.state_tracker import StateTracker
from veniri.veniri_events import AnyEvent, VeniriEvent, VnrWindowChangedMonitor


# ---------------------------------------------------------------------------
# Concrete subclasses for testing the abstract base classes
# ---------------------------------------------------------------------------

class WindowAction(Action):
    """Supports only VnrWindowChangedMonitor."""
    def supported_events(self):
        return (VnrWindowChangedMonitor,)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        pass


class AnyEventAction(Action):
    """Supports any NiriEvent or VeniriEvent."""
    def supported_events(self):
        return (NiriEvent, VeniriEvent)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        pass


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
        # AnyEventAction supports VeniriEvent → must accept VnrWindowChangedMonitor
        assert AnyEventAction().supports_event_type(VnrWindowChangedMonitor) is True

    def test_niri_event_not_supported_by_window_action(self):
        assert WindowAction().supports_event_type(NiriEvent) is False


# ---------------------------------------------------------------------------
# EventSupportMixin.name (computed_field)
# ---------------------------------------------------------------------------

class TestNameProperty:
    def test_name_equals_class_name(self):
        assert WindowAction().name == "WindowAction"


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

class TestRegistry:
    def test_action_registry_keys(self):
        assert set(ACTION_REGISTRY.keys()) == {
            "apply-default-column-width", "niri-cmd", "replace-previous-window", "restore-to-column",
            "set-window-size", "spawn-sh",
        }

    def test_registry_values_are_types(self):
        for name, cls in ACTION_REGISTRY.items():
            assert issubclass(cls, Action), f"{name!r} must be an Action subclass"

    def test_default_matcher_is_a_matcher(self):
        assert isinstance(DEFAULT_MATCHER, Matcher)

    def test_matcher_registry_is_dict(self):
        assert isinstance(MATCHER_REGISTRY, dict)
