from vevini.EventProcessor import EventProcessor
from vevini.config.config_loader import load_config
from vevini.logger import (logger)
from niripy import Instance

def main():
    niripy = Instance()
    processor = EventProcessor(niripy)

    config, rules = load_config()

    for rule in rules:
        for action in rule.actions:
            processor.register_rule(rule.event_type, action.bind(niripy, config))

    try:
        for event in niripy.subscribe():
            processor.process_niri_event(event)
    except KeyboardInterrupt:
        logger.info("Shutting down...")

if __name__ == "__main__":
    main()
