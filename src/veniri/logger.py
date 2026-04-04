import logging
import sys


class ShortNameFormatter(logging.Formatter):
    def format(self, record):
        if record.name.startswith("veniri."):
            record.shortname = record.name.split(".")[-1]
        else:
            record.shortname = record.name
        return super().format(record)


def setup_logging(level: int = logging.INFO) -> None:
    """Configures the root logger once at app startup."""
    root = logging.getLogger()

    if root.handlers:
        return

    root.setLevel(level)

    formatter = ShortNameFormatter(
        "%(asctime)s | %(levelname)-8s | %(shortname)-20s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(formatter)
    root.addHandler(handler)

    logging.getLogger("watchfiles").setLevel(logging.WARNING)
