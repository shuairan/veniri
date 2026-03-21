# Helper Functions
from reactivex import operators as ops

from veniri.veniri_events import AnyEvent


def of_type(*event_types: type[AnyEvent]):
    return ops.filter(lambda e: isinstance(e, event_types))


def with_app_id(app_id: str):
    return ops.filter(lambda e: hasattr(e, "window") and e.window.app_id == app_id)


def with_title_containing(text: str):
    return ops.filter(lambda e: hasattr(e, "window") and text in e.window.title)


def is_focused():
    return ops.filter(lambda e: hasattr(e, "window") and e.window.is_focused)


def on_workspace(workspace_id: int):
    return ops.filter(lambda e: hasattr(e, "window") and e.window.workspace_id == workspace_id)
