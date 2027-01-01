<img src="docs/assets/veniri-icon.svg" alt="veniri icon" width="128" align="right">

# veniri

_veni, vidi, niri!_

veniri is an automation daemon for [niri](https://niri-wm.github.io/niri/). It watches niri's event stream and runs niri actions or shell commands when an event, or a sequence of events, matches your rules.

Some things you can do with it:

- float and resize the Bitwarden popup, which only gets its title after it has opened
- turn off notifications while a game is fullscreen
- use a different column width on each monitor and apply it when a window moves there
- put a window back into its column after it leaves fullscreen

See [Examples](docs/Examples.md) for more.

## Events

Besides niri's own events, rules can use higher-level events that veniri derives from them:

- window opened for the first time (vs. title/app-id updates)
- window moved to a different monitor
- window entered or left fullscreen
- windows stacked into a column, or a window expelled from a column

See the [event reference](docs/Events.md) for the full list, and [Rules](docs/Rules.md#veniri-events) for explanations.


## Configuration

veniri is configured via a `config.kdl` file.
A full example with all available options is at [docs/config-example.kdl](docs/config-example.kdl).

For details see [Configuration](docs/Configuration.md).

> _Note: breaking changes are possible until a stable release._

**Example:**

```kdl
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}

sequences {
    sequence within=0.1 strict=true same-window=true {
        on "WindowOpenedOrChanged" { match app-id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
        set-window-size width=500 height=600
    }
}

outputs {
    output "DP-1" { default-column-width { proportion 0.5; }; }
    output "DP-2" { default-column-width { proportion 1.0; }; }
}
```

> [!WARNING]
> It is easily possible to create rules that trigger each other in an infinite loop.  
> It is also possible to write rules with subtle interactions that are hard to debug. 
> Start simple, test one rule at a time, and check the log output when things behave unexpectedly.


## Installation

**Requirements:** niri 25.11+, Python 3.13+, [uv](https://docs.astral.sh/uv/)

### With uv

```sh
uv tool install git+https://github.com/shuairan/veniri.git
```

To update:

```sh
uv tool upgrade veniri
```

### From source

```sh
git clone https://github.com/shuairan/veniri.git
cd veniri
uv sync
```

Run directly from the checkout:

```sh
uv run veniri
```


### First run

Generate a starter config and start the daemon:

```sh
veniri init     # creates ~/.config/veniri/config.kdl
veniri check    # check the config for errors
veniri events   # list all events and their fields
veniri          # start the daemon
```

Options: `--config <path>` uses a different config file, `--debug` logs every event with all its fields.

The config is reloaded when the file changes. If the new config is invalid, the error is logged and the old one stays active.

### Autostart

With a systemd user service, veniri starts with the session and restarts after an error:

```ini
# ~/.config/systemd/user/veniri.service
[Unit]
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart=%h/.local/bin/veniri
Restart=on-failure

[Install]
WantedBy=graphical-session.target
```

```sh
systemctl --user enable --now veniri
journalctl --user -u veniri -f    # log output
```

Alternatively, without restart, in niri's config: `spawn-at-startup "veniri"`.


## Built for niri

veniri fills gaps where niri has no built-in automation. Features that niri gains natively will be deprecated and removed here.

### What does the name mean?

It's either short for _**veni, vidi, niri**_
or an abbreviation: **V**ersatile **E**vents & **N**ative **I**PC **R**ules **I**nterface

## Roadmap

* Config
  * loop detection/warning
  * Point out rules that niri's own window rules could handle
* CLI tool
  * Filtered event-stream output for window-id(s)
  * Event-stream history with timestamps


## Development

```sh
uv sync
uv run pytest
uv run ruff check .
uv run mypy src
```

veniri talks to niri through a [fork of niripy](https://github.com/shuairan/niripy).


## About this project

I wrote veniri for myself and use it on my desktop every day. It is built with AI assistance and a lot of my own time. After years of writing software, I still decide what goes in, and I only release what I'd want to use myself.

Rules can interact in ways I haven't run into. If something behaves oddly, please [open an issue](https://github.com/shuairan/veniri/issues).


## License

[MIT](LICENCE)

The icon is inspired by the [niri logo](https://niri-wm.github.io/niri/Name-and-Logo.html).
