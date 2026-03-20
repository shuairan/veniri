# veniri

_veni, vidi, niri!_  
 **V**ersatile **E**vents & **N**ative **I**PC **R**ules **I**nterface.

veniri is an automation daemon that watches niri's event stream and reacts to window and workspace changes — without writing a single line of code. You define rules in a KDL config file: when something happens, do something.

## How it works

```
niri event-stream  →  veniri  →  your rules  →  niri actions / shell commands
```

veniri enriches niri's built-in events with additional higher-level events (e.g. detecting when a window moves to a different monitor) and lets you bind any niri action or shell command to them.

**Example:** Automatically resize windows to full width when moved to your main display:
 
```kdl
outputs {
    output "DP-1" {
        default-column-width { proportion 1.0 }
    }
    output "DP-2" {
        default-column-width { proportion 0.5 }
    }
}
 
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
```

## Installation
 
> _TODO: installation instructions_
 
**Requirements:** niri 25.11+, Python 3.12+

## Configuration
 
veniri is configured via a `config.kdl` file.
A full example with all available options is at [docs/config.kdl](docs/config.kdl).
 
> _Note: breaking changes are possible until a stable release._
 
---


---
### Events
* every [niri::Event](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Event.html) is supported
* additional custom events:
  * `VnrWindowChangedMonitor`: window switched to other output
  * `VnrWindowFullscreenOpened`: window opened fullscreen
  * `VnrWindowFullscreenClosed`: window closed fullscreen
s:** niri ≥ 25.11, Python 3.12+
 
### Actions
* `apply-default-column-width`: apply default column width to a window (from _outputs_ config)
* `niri-cmd`: fire a [niri::Action](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Action.html) via ipc
  * parameters are available (but currently not documented/validated, see ipc docs)
* `spawn-sh`: spawn a shell command

### Filters
* `match` simple match for an event property, see for possible parameters (depends on event type)
  * possible field names for matching can be found in [niri::Event](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Event.html)

## Configuration
veniri is configured via a [config.kdl](docs/config.kdl) file. 
_(There may be breaking changes in the future until reaching a stable release)_


## Roadmap

* more tests!
* improvements
  * automatic config reloading
  * config validation
    * validate match fields
  * logging
* features
  * column state restore for leaving fullscreen
  * complex matchers
  * kdl2 support? (the kdl-py lib does not support it yet?)
* cli tool
  * filtered event-stream output for window-id(s)
  * event-stream history with timestamps

