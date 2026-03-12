import os

from src.vevini.niri.events import NiriEvent
from src.vevini.niri.nirisocket import NiriSocket

def callback(event: NiriEvent):
    print(f"{event.__class__.__name__}: {event}")

if __name__ == '__main__':
    niri = NiriSocket(os.environ["NIRI_SOCKET"])
    niri.subscribe(callback)

