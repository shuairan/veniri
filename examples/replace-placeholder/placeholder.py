#!/usr/bin/env python3
"""An almost transparent, empty window that keeps a spot in the niri layout free."""

import gi


gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402


class App(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="io.github.shuairan.placeholder")

    def do_activate(self) -> None:
        window = Gtk.ApplicationWindow(application=self, title="Placeholder")
        window.set_opacity(0.1)
        window.present()


App().run()
