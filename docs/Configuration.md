# Configuration

veniri is configured via a `config.kdl` file ([KDL format](https://kdl.dev/), inspired by niri's own config).

> _Note: breaking changes are possible until a stable release._

A complete example can be found in [config.kdl](config.kdl).

## Overview

The config has three top-level blocks:

```kdl
rules {
    // event → action bindings
}

sequences {
    // multi-event patterns
}

outputs {
    // per-output settings (used by some actions)
}
```

All blocks are optional.

## Quick Example

```kdl
rules {
    // Run a shell command when a window enters fullscreen on DP-1
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        spawn-sh "notify-send 'Fullscreen on main display'"
    }

    // Move matching windows to floating via niri IPC
    on "WindowOpenedOrChanged" {
        match app-id=r#"^com.mitchellh.ghostty$"# title="float"
        niri-cmd "move-window-to-floating" id="{id}"
    }
}

sequences {
    // Detect Bitwarden popup in Firefox, resize and float it
    sequence within=0.1 {
        on "WindowOpenedOrChanged" { match app_id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
        niri-cmd "set-window-height" id="{id}" change="{'SetFixed': 600}"
        niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
    }
}
```

## Events

### niri events

All niri built-in events are supported. The event names correspond directly to niri's IPC event names.
See the [niri IPC docs](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Event.html) for the full list and available fields.

Common examples:

| Event | Description |
|---|---|
| `WindowOpenedOrChanged` | A window was opened or its properties changed |
| `WindowClosed` | A window was closed |
| `WindowFocusChanged` | The focused window changed |
| `WorkspaceActivated` | A workspace was activated |
| `WindowLayoutsChanged` | Window layout changed (size, position) |

### veniri events

veniri emits additional higher-level events derived from niri's event stream:

#### `VnrWindowChangedMonitor`
Fired when a window moves to a different output.

| Field | Type | Description |
|---|---|---|
| `window_id` | `int` | ID of the window |
| `old_output` | `str` | Output the window moved from |
| `new_output` | `str` | Output the window moved to |

#### `VnrWindowFullscreenOpened`
Fired when a window enters fullscreen.

| Field | Type | Description |
|---|---|---|
| `window` | `Window` | The window object (see [niri_ipc::Window](https://docs.rs/niri-ipc/latest/niri_ipc/struct.Window.html)) |
| `output` | `str` | Output the window is on |

#### `VnrWindowFullscreenClosed`
Fired when a window leaves fullscreen. Same fields as `VnrWindowFullscreenOpened`.

## Actions

### `spawn-sh`

Runs a shell command via `/bin/sh -c`. Supported on all events.

```kdl
spawn-sh "notify-send 'Hello from veniri'"
```

### `niri-cmd`

Fires a niri action via IPC. Any action from the [niri IPC docs](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Action.html) is supported.

```kdl
niri-cmd "focus-column-right"
```

With parameters (template `{field}` is resolved from the event):

```kdl
niri-cmd "move-window-to-floating" id="{id}"
niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
```

### `apply-default-column-width`

Applies the per-output column width from the `outputs` config block. Only supported on `VnrWindowChangedMonitor`. See [Features.md](Features.md) for details.

## Filters

### `match`

Matches event fields against values. String fields use regex matching, other fields use equality.

```kdl
on "WindowOpenedOrChanged" {
    match app-id="org.mozilla.firefox"
    spawn-sh "echo matched"
}
```

Multiple fields in a single `match` are AND-combined:

```kdl
match app-id="firefox" title="YouTube"
```

Field names depend on the event type. For niri events, window-level fields (`app-id`, `title`, etc.) are automatically resolved from the `window` object. Use hyphens or underscores interchangeably (`app-id` and `app_id` both work).

## Output Names

Output names must match the connector name as reported by niri:

```sh
niri msg --json outputs | jq 'keys'
```
