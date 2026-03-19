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

## Requirements
* niri >=25.11
* Python 3.12+

## Roadmap

* more tests!
* improvements
  * config validation
  * logging
* features
  * Column state restore for leaving fullscreen
* cli tool
  * filtered event-stream output for window-id(s)
  * event-stream history with timestamps

## Technologies
* niri ipc
* [RxPY](RxPY)
* [niripy](https://kjmcnamara1.github.io/niripy/)
* [kdl-py](https://github.com/tabatkins/kdlpy/)
* [pydantic](https://docs.pydantic.dev/latest/)


