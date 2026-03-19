import argparse
import os
from veniri.EventProcessor import EventProcessor
from veniri.config.config_loader import ConfigLoader
from veniri.logger import logger
from niripy import Instance

DEFAULT_CONFIG = """outputs {
    output "DP-1" {
        default-column-width { proportion 0.5; }
    }
}

rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
"""


def main():
    parser = argparse.ArgumentParser(description="veniri - niri automation")
    parser.add_argument("--config", "-c", help="Path to the config file", default="config.kdl")
    parser.add_argument("--init", action="store_true", help="Create a default config file if it doesn't exist")
    args = parser.parse_args()

    if args.init:
        if os.path.exists(args.config):
            logger.error(f"Config file already exists: {args.config}")
            exit(1)
        with open(args.config, "w") as f:
            f.write(DEFAULT_CONFIG)
        logger.info(f"Created default config: {args.config}")
        exit(0)

    try:
       config = ConfigLoader(args.config)
    except FileNotFoundError:
        logger.error(f"Config file not found: {args.config}")
        exit(1)
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        exit(1)

    niripy = Instance()
    processor = EventProcessor(niripy)

    for rule in config.rules_config:
        processor.register_rule(rule)

    for sequence_rule in config.sequence_rules_config:
        processor.register_sequence_rule(sequence_rule)

    try:
        for event in niripy.subscribe():
            processor.process_niri_event(event)
    except KeyboardInterrupt:
        logger.info("Shutting down...")


if __name__ == "__main__":
    main()
