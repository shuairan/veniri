# veniri
veni, vidi, niri!

A rule-based automation daemon for the [niri](https://github.com/niri-wm/niri) Wayland compositor.

veniri listens to niri's event stream and reacts to window and workspace changes with configurable actions.

## Features
* reactive streams for niri event-stream
* configurable actions for each event
* niri inspired kdl configuration

### Events
* Every Niri Event is supported
* `VvnWindowChangedMonitor`: window switched to other output
* `VvnWindowFullscreenOpened`: window opened fullscreen
* `VvnWindowFullscreenClosed`: window closed fullscreen

### Actions
* `apply-default-column-width`: apply default column width to a window
* `niri-cmd`: fire a niri command via ipc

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
    on "vvn-window-changed-monitor" {
        apply-default-column-width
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


