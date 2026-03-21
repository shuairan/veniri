# Configuration

veniri is configured via a `config.kdl` file ([KDL format](https://kdl.dev/), inspired by niri's own config).

> _Note: breaking changes are possible until a stable release._

A complete example can be found in [config-example.kdl](config-example.kdl).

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

| Event | Fields | Description |
|---|---|---|
| `VnrWindowChangedMonitor` | `window`, `old_output`, `new_output` | Window moved to a different output |
| `VnrWindowFullscreenOpened` | `window`, `output` | Window entered fullscreen |
| `VnrWindowFullscreenClosed` | `window`, `output` | Window left fullscreen |

The `window` field is a niri [Window](https://docs.rs/niri-ipc/latest/niri_ipc/struct.Window.html) object — its sub-fields (`id`, `app-id`, `title`, etc.) can be used in `match`/`exclude` directives.

## Filters

Rules and sequence steps support `match` and `exclude` directives to control which events trigger actions. The semantics follow niri's window rules.

### `match`

Includes events where the given fields match. Multiple fields in a single `match` are AND-combined:

```kdl
match app-id="firefox" title="YouTube"
// → matches only if BOTH app-id and title match
```

Multiple `match` directives are OR-combined — any one matching is enough:

```kdl
on "VnrWindowFullscreenOpened" {
    match output="DP-1"
    match output="DP-2"
    // → matches fullscreen on DP-1 OR DP-2
    spawn-sh "notify-send 'Fullscreen on main displays'"
}
```

If no `match` directives are present, all events of the given type are accepted.

### `exclude`

Rejects events where the given fields match. Excludes take priority over matches — if any `exclude` matches, the event is rejected regardless of `match` directives:

```kdl
on "WindowOpenedOrChanged" {
    match app-id="firefox"
    exclude title="Private Browsing"
    // → matches firefox windows, but NOT private browsing windows
    spawn-sh "echo matched"
}
```

String fields support regex matching via `re.search` (partial matches work by default, use `^`/`$` anchors for exact matches). Non-string fields use exact equality. Hyphens and underscores are interchangeable in field names (`app-id` and `app_id` both work). Invalid field names are caught at config load time.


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

