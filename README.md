# veniri

_veni, vidi, niri!_
 **V**ersatile **E**vents & **N**ative **I**PC **R**ules **I**nterface.

veniri is an automation daemon that watches niri's event stream and reacts to window and workspace changes — without writing a single line of code. You define rules in a KDL config file: when something happens, do something.

## How it works

```
niri event-stream  →  veniri  →  your rules  →  niri actions / shell commands
```

veniri enriches niri's built-in events with additional higher-level events (e.g. detecting when a window moves to a different monitor) and lets you bind any niri action or shell command to them.

**Example:** 

```kdl
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}

sequences {
    sequence within=0.1 {
        on "WindowOpenedOrChanged" { match app_id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
        niri-cmd "set-window-height" id="{id}" change="{'SetFixed': 600}"
        niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
    }
}
```

## Installation

> _TODO: installation instructions_

**Requirements:** niri 25.11+, Python 3.12+

## Configuration

veniri is configured via a `config.kdl` file.
A full example with all available options is at [docs/config.kdl](docs/config-example.kdl).

For details see: [Configuration](docs/Configuration.md), [Rules & Sequences](docs/Rules.md), [Features](docs/Features.md).

> _Note: breaking changes are possible until a stable release._

All niri events are supported, plus additional veniri events like monitor switches and fullscreen detection. See the [full documentation](docs/Configuration.md) for available events, actions, filters, and [features](docs/Features.md).

## Relationship with niri

veniri fills gaps where niri doesn't (yet) offer built-in support. As niri evolves, some veniri features may become redundant — in that case they will be deprecated and eventually removed in favor of the native niri implementation. The goal is to complement niri, not to duplicate it.

## Roadmap

* Improvements
  * Automatic config reloading
  * Logging improvements
* Features
  * Column state restore for leaving fullscreen
  * Custom matchers (beyond param matching)
  * kdl2 support (pending kdl-py support)
* CLI tool
  * Filtered event-stream output for window-id(s)
  * Event-stream history with timestamps
