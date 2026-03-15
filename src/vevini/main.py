import os

from src.vevini.EventProcessor import EventProcessor
from src.vevini.config.config_loader import load_config
from src.vevini.niri.nirisocket import NiriSocket
from niripy import Instance

if __name__ == '__main__':
    niri_socket = NiriSocket(os.environ["NIRI_SOCKET"])

    niripy = Instance()
    processor = EventProcessor(niripy)

    outputs_config, rules = load_config()

    for rule in rules:
        for action in rule.actions:
            processor.register_rule(rule.event_type, action.bind(niripy, outputs_config))

    niri_socket.subscribe(processor.process_niri_event)

