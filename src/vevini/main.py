import os

from src.vevini.EventProcessor import EventProcessor, AnyEvent, WindowOutputChanged
from src.vevini.config.config_loader import load_config
from src.vevini.niri.events import NiriEvent, WindowOpenedOrChanged, WindowFocusChanged
from src.vevini.niri.nirisocket import NiriSocket
from niripy import Instance

EVENT_NAME_TO_TYPE: dict[str, type[AnyEvent]] = {
    "window-output-changed": WindowOutputChanged,
    "window-opened":         WindowOpenedOrChanged,
    "window-focused":        WindowFocusChanged,
}

if __name__ == '__main__':
    nirisocket = NiriSocket(os.environ["NIRI_SOCKET"])

    niripy = Instance()
    processor = EventProcessor(niripy)

    outputs_config, rules = load_config()

    for rule in rules:
        for action in rule.actions:
            event = EVENT_NAME_TO_TYPE[rule.event]
            processor.register_rule(event, action.bind(niripy, outputs_config))

    nirisocket.subscribe(processor.process_niri_event)

    #processor.bind(event_stream)
