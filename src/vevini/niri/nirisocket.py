import json
from socket import AF_UNIX, SHUT_WR, socket
from typing import Callable, Any, Generator

from src.vevini.niri.events import NiriEvent, parse_event

class NiriSocket:
    def __init__(self, socket_path):
        self.socket = socket(AF_UNIX)
        self.socket.connect(socket_path)

    def subscribe(self, callback: Callable[[NiriEvent], None]):
        for line in self.receive_event():
            try:
                event_json = json.loads(line)
                event = parse_event(event_json)
                callback(event)
            except Exception as e:
                print(f"Error processing event: {e}")
                continue

    def receive_event(self) -> Generator[str, Any, None]:
        file = self.socket.makefile("rw")
        _ = file.write('"EventStream"')
        file.flush()
        self.socket.shutdown(SHUT_WR)

        for line in file:
            yield line