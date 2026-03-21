from reactivex import operators as ops

from veniri.veniri_events import AnyEvent


def of_type(*event_types: type[AnyEvent]):
    return ops.filter(lambda e: isinstance(e, event_types))
