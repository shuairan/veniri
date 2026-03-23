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
        set-window-size width=500 height=600
    }
}
```

## Rules

Rules are the core building block: when an event occurs and optional filters match, one or more actions are executed.

```kdl
rules {
    on "EventName" {
        // optional: filters (evaluated before actions)
        match field="value"

        // one or more actions
        spawn-sh "command"
        niri-cmd "action" param="value"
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

| Event | Fields | Description                                       |
|---|---|---------------------------------------------------|
| `VnrWindowChangedMonitor` | `window`, `old-output`, `new-output` | Window moved to a different output                |
| `VnrWindowFullscreenOpened` | `window`, `output` | Window entered fullscreen                         |
| `VnrWindowFullscreenClosed` | `window`, `output` | Window left fullscreen                            |
| `VnrColumnStackFormed` | `windows`, `column-index`, `output` | Two or more windows stacked into a column         |
| `VnrWindowExpelledFromColumnStack` | `window`, `former-neighbors`, `output` | Window separated from its column stack            |
| `VnrWindowExpelledToFullscreen` | `window`, `former-neighbors`, `column-position`, `output` | Window left a column stack and entered fullscreen |

> **Note:** `VnrWindowFullscreenOpened`, `VnrWindowFullscreenClosed`, and the column-related events only track the **active (focused) window**. Changes triggered externally on non-focused windows (e.g. via `niri msg action fullscreen-window --id …`) are not detected.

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

### `set-window-size`

Sets the window width and/or height. Values are in logical pixels.

```kdl
set-window-size width=500 height=600
set-window-size width="+50" height="-100"  // relative (prefix +/-)
set-window-size width=800               // only one dimension
```

| Value | Effect |
|-------|--------|
| `500` | Set to 500px |
| `-50` | Shrink by 50px |
| `"+50"` | Grow by 50px (quotes required for `+`) |

### `apply-default-column-width`

Applies the per-output column width from the `outputs` config block. Only supported on `VnrWindowChangedMonitor`. See [Features.md](Features.md) for details.

### `restore-to-column`

Restores a window to its former column stack position after leaving fullscreen. Only supported on `VnrWindowFullscreenClosed`.


## Sequences

Sequences match a pattern of multiple events occurring within a configurable timeframe. When all steps match in order, the final actions fire.

```kdl
sequences {
    sequence within=5.0 {
        on "EventA" {
            // optional filters and step-actions
            match field="value"
            spawn-sh "step matched"
        }
        on "EventB" {
            // ...
        }

        // final actions (fire when all steps completed)
        spawn-sh "sequence complete"
    }
}
```

### Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `within` | float (seconds) | `1.0` | Maximum time between first and last step |
| `strict` | bool | `false` | If true, any non-matching event of a relevant type resets the sequence |

### Default vs Strict Mode

**Default (`strict=false`):** Events can match with any number of unrelated events in between. Only the timeout can reset the sequence. This is the right choice for most use cases.

**Strict (`strict=true`):** Events must match consecutively. If a relevant but non-matching event arrives between steps, the sequence resets. "Relevant" means the event type is one that any step in the sequence listens for. Completely unrelated event types are always ignored.

### Step Actions

Each step can have its own actions that fire immediately when that step matches — before the sequence completes:

```kdl
sequences {
    sequence within=10 {
        on "VnrWindowFullscreenOpened" {
            match app_id="vivaldi.*";
            spawn-sh "notify-send 'step 1: fullscreen opened'"
        }
        on "VnrWindowFullscreenClosed" {
            match app_id="vivaldi.*";
            spawn-sh "notify-send 'step 2: fullscreen closed'"
        }
        // final action — fires only after both steps matched
        spawn-sh "notify-send 'sequence complete'"
    }
}
```

### Timeout and Reset

- The timeout starts when the first step matches
- If the time between first and last step exceeds `within` seconds, the sequence resets
- After a successful completion, the sequence immediately starts listening for the next match

## Outputs

Per-output settings, currently used by `apply-default-column-width`:

```kdl
outputs {
    output "DP-1" {
        default-column-width { proportion 1.0; }
    }
    output "DP-2" {
        default-column-width { proportion 0.5; }
    }
}
```

Output names must match the connector name as reported by niri (`niri msg --json outputs | jq 'keys'`).

## Execution Model

- Each rule subscribes independently to the event stream
- Filters (`match`/`exclude`) are evaluated before any action fires
- If an action fails, the error is logged and remaining actions still execute
- Rules are stateless — each event is evaluated independently (for stateful patterns, use sequences)
