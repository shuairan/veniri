# Configuration Reference

veniri is configured via a `config.kdl` file (KDL format, inspired by niri's own config).

> _Note: breaking changes are possible until a stable release._

A complete example can be found in [config.kdl](config.kdl).

---

## Outputs

Define per-output defaults. These are referenced by `apply-default-column-width` action.

```kdl
outputs {
    output "DP-1" {
        default-column-width {
            proportion 1.0   // 0.0 – 1.0
        }
    }
    output "DP-2" {
        default-column-width {
            proportion 0.5
        }
    }
}
```

The output name must match the connector name as reported by niri (e.g. `DP-1`, `HDMI-A-1`).
You can get your available output names with:
```sh
niri msg --json outputs | jq 'keys'
```

---

## Rules

A rule binds an event to one or more actions, with optional filters.

```kdl
rules {
    on "EventName" {
        // optional filters
        match field="value"

        // one or more actions
        apply-default-column-width
        niri-cmd "action-name"
        spawn-sh "command"
    }
}
```

---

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

veniri emits additional higher-level events that niri doesn't provide natively:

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
| `window` | `Window` | The window object |
| `output` | `str` | Output the window is on |

#### `VnrWindowFullscreenClosed`
Fired when a window leaves fullscreen.

| Field | Type | Description |
|---|---|---|
| `window` | `Window` | The window object |
| `output` | `str` | Output the window is on |

For Window model refer to [niri_ipc::Window](https://docs.rs/niri-ipc/latest/niri_ipc/struct.Window.html) model.

---

## Filters

Filters narrow down which events trigger the rule's actions.

### `match`

Matches a specific field of the event against a value.

```kdl
on "WindowOpenedOrChanged" {
    match app-id="org.mozilla.firefox"
    niri-cmd "focus-window"
}
```

Possible field names depend on the event type. For niri events, refer to the [niri_ipc::Event](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Event.html) docs.

```kdl
on "ConfigLoaded" {
    match failed="True"
    niri-cmd "focus-window"
}
```

---

## Actions

### `apply-default-column-width`

Applies the `default-column-width` from the `outputs` config for the output the window is currently on.

Only supported on: `VnrWindowChangedMonitor`

```kdl
on "VnrWindowChangedMonitor" {
    apply-default-column-width
}
```

---

### `niri-cmd`

Fires a niri action via IPC. Any action from the
[niri IPC docs](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Action.html) is supported.

Supported on: all events

```kdl
on "WindowOpenedOrChanged" {
    niri-cmd "focus-column-right"
}
```

With parameters:

```kdl
on "WindowOpenedOrChanged" {
    niri-cmd "set-column-width" change="SetProportion" value=50
}
```

> _Parameter names and types are not yet validated by veniri — refer to the niri IPC docs._

---

### `spawn-sh`

Runs a shell command.

Supported on: all events

```kdl
on "VnrWindowFullscreenOpened" {
    spawn-sh "notify-send 'Fullscreen opened'"
}
```

---

## Sequence Matching

Rules can be triggered only when multiple events occur within a configurable timeframe.

> _Documentation in progress._

```kdl
// sequences are multi event matchers, actions fire when all rules matched within the timeframe
sequence within=0.1 {
    on "WindowOpenedOrChanged" { match app_id="firefox"; }
    on "WindowOpenedOrChanged" { match title=r"^.*:\s\(Bitwarden\s.*\)\s*-\s*.*—\s*Mozilla Firefox$$"; }
    niri-cmd "move-window-to-floating" id="{id}"
    niri-cmd "set-window-height" id="{id}" change="{'SetFixed': 600}"
    niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
}

```

```kdl
// it's also possible to fire actions for sequence steps, which will be directly executed for seach matching step
// (idea is to implement a "save-param" feature, which collects infos from the steps and provides them for final actions)
sequence within=10 {
    on "VnrWindowFullscreenOpened" {
        match app_id="vivaldi";
        spawn-sh "notify-send 'vivaldi fullscreen opened!'"
    }
    on "VnrWindowFullscreenClosed" {
        match app_id="vivaldi";
        spawn-sh "notify-send 'vivaldi fullscreen closed!!'"
    }
    spawn-sh "notify-send 'vivaldi within 10s fullscreen toggled'"

}
```