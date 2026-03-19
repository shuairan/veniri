# veniri
_veni, vidi, niri!_

Veniri is a **V**ersatile **E**vents & **N**ative **I**PC **R**ules **I**nterface.

Mainly it's a rule-based automation daemon for the [niri](https://github.com/niri-wm/niri) Wayland compositor. Veniri listens to niri's event stream and reacts to window and workspace changes with configurable actions.

## Features
* reactive streams for niri event-stream 
  * custom actions for each event (every niri command is supported)
  * matching for event properties
* sequence matching for multiple events within a configurable timeframe
* configurable actions for each event
* niri inspired kdl configuration

### Events
* every [niri::Event](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Event.html) is supported
* additional custom events:
  * `VnrWindowChangedMonitor`: window switched to other output
  * `VnrWindowFullscreenOpened`: window opened fullscreen
  * `VnrWindowFullscreenClosed`: window closed fullscreen

### Actions
* `apply-default-column-width`: apply default column width to a window (from outputs config)
* `niri-cmd`: fire a niri command via ipc
* `spawn-sh`: spawn a shell command

### Filters
* `match` simple match for an event property, see for possible parameters (depends on event type)

## Configuration
veniri is configured via a `config.kdl` file:

```kdl
outputs {
    output "DP-1" {
        default-column-width {
            proportion 1
        }
    }

    output "DP-2" {
        default-column-width {
            proportion 0.5
        }
    }
}

rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
  
    sequence within=0.1 {
        on "WindowOpenedOrChanged" { match app_id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"^.*:\s\(Bitwarden\s.*\)\s*-\s*.*—\s*Mozilla Firefox$$"; }
        niri-cmd "move-window-to-floating" id="{id}"
        niri-cmd "set-window-height" id="{id}" change="{'SetFixed': 600}"
        niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
    }
}
```

## Requirements
* niri compositor
* Python 3.12+

## Roadmap

* Tests
* CLI/Service and startup improvements
* Features
  * Column state restore for fullscreen
  * Match filters for conditions
  * Multi-event matcher / complex window-rules
* Actions
  * spawn-sh
* CLI tool
  * filtered event-stream output for window-id(s)
  * event-stream history

## Technologies
* niri ipc
* python: RxPY, niripy, kdl-py, pydantic


