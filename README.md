# veniri

_veni, vidi, niri!_

veniri is an automation daemon that watches [niri's](https://niri-wm.github.io/niri/) event stream and can execute actions for single or multi-events.

It enriches niri's built-in events with additional higher-level events
(e.g. detecting when a window moves to a different monitor)
and lets you bind any niri action or shell command to them.

### Synthetic Events

veniri enriches niri's raw event stream with higher-level events, for example:

- window opened for the first time (vs. title/app-id updates)
- window moved to a different monitor
- window entered or left fullscreen
- windows stacked into a column, or a window expelled from a column

See [Rules](docs/Rules.md#veniri-events) for the full list.


## Configuration

veniri is configured via a `config.kdl` file.
A full example with all available options is at [docs/config-example.kdl](docs/config-example.kdl).

For details see: [Configuration](docs/Configuration.md), [Features](docs/Features.md).
**[Examples](docs/Examples.md)**: ready-to-use rule snippets for common use cases.

> _Note: breaking changes are possible until a stable release._

**Example:** 

```kdl
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}

sequences {
    sequence within=0.1 strict=true {
        on "WindowOpenedOrChanged" { match app_id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
        niri-cmd "set-window-height" id="{id}" change="{'SetFixed': 600}"
        niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
    }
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
uv tool install git+https://codeberg.org/shua1ran/veniri.git
```

To update:

```sh
uv tool upgrade veniri
```

### From source

```sh
git clone https://codeberg.org/shua1ran/veniri.git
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
veniri          # start the daemon
```

Use `--config <path>` to use a different config location.


## Built for niri

veniri fills gaps where niri doesn't (yet) offer built-in automation support. 
As niri evolves, some features may become redundant (and they'll be deprecated and removed in favor of the native implementation). 
The goal is to complement niri, not shadow it.

### What does the name mean?

it's either short for _**veni, vidi, niri**_ 
or an abbreviation: **V**ersatile **E**vents & **N**ative **I**PC **R**ules **I**nterface

## Roadmap

* Config
  * loop detection/warning
  * Trivia detection (suggest niri configuration if possible)
* CLI tool
  * Filtered event-stream output for window-id(s)
  * Event-stream history with timestamps
