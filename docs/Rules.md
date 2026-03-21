# Rules

Rules are the core building block: when an event occurs and optional filters match, one or more actions are executed.

## Syntax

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

| Event | Description                                   |
|---|-----------------------------------------------|
| `WindowOpenedOrChanged` | A window was opened or its properties changed |
| `WindowClosed` | A window was closed                           |
| `WindowFocusChanged` | The focused window changed                    |
| `WorkspaceActivated` | A workspace was activated                     |
| `WindowLayoutsChanged` | Window layout changed (size, position)        |


### veniri events

veniri emits additional higher-level events derived from niri's event stream:

| Event | Fields                               | Description |
|---|--------------------------------------|---|
| `VnrWindowChangedMonitor` | `window`, `old-output`, `new-output` | Window moved to a different output |
| `VnrWindowFullscreenOpened` | `window`, `output`                   | Window entered fullscreen |
| `VnrWindowFullscreenClosed` | `window`, `output`                   | Window left fullscreen |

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


## Execution Model

- Each rule subscribes independently to the event stream
- Filters (`match`/`exclude`) are evaluated before any action fires
- Multiple `match` directives in a single rule are OR-combined (any must match)
- Multiple fields within a single `match` are AND-combined (all must match)
- `exclude` takes priority — if any exclude matches, the event is rejected
- If an action fails (throws an exception), the error is logged and remaining actions still execute
- Rules are stateless — each event is evaluated independently (for stateful multi-event patterns, see below)



# Sequences

Sequences match a pattern of multiple events occurring within a configurable timeframe. When all steps match in order, the final actions fire.

## Syntax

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

## Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `within` | float (seconds) | `1.0` | Maximum time between first and last step |
| `allow-gaps` | bool | `false` | Whether unrelated events between steps are tolerated |

## Strict vs Loose Mode

### Strict (`allow-gaps=false`, default)

Events must match consecutively. If a relevant but non-matching event arrives between steps, the sequence resets.

"Relevant" means: the event type is one that any step in the sequence listens for. Completely unrelated event types are always ignored.

```kdl
sequences {
    // Both steps listen for WindowOpenedOrChanged.
    // If a non-matching WindowOpenedOrChanged arrives between them, the sequence resets.
    sequence within=0.1 {
        on "WindowOpenedOrChanged" { match app_id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
    }
}
```

### Loose (`allow-gaps=true`)

Events can match with any number of unrelated events in between. Only the timeout can reset the sequence.

```kdl
sequences {
    sequence within=10 allow-gaps=true {
        on "VnrWindowFullscreenOpened" {
            match app_id="vivaldi.*";
        }
        on "VnrWindowFullscreenClosed" {
            match app_id="vivaldi.*";
        }
        spawn-sh "notify-send 'vivaldi fullscreen toggled within 10s'"
    }
}
```

## Step Actions

Each step can have its own actions that fire immediately when that step matches — before the sequence completes:

```kdl
sequences {
    sequence within=10 allow-gaps=true {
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

Step actions fire in both strict and loose mode as soon as the step matches.

## Mixed Event Types

Sequences can combine different event types:

```kdl
sequences {
    sequence within=5 {
        on "VnrWindowFullscreenOpened" { match output="DP-1"; }
        on "VnrWindowChangedMonitor" { match new_output="DP-2"; }
        spawn-sh "notify-send 'fullscreen then moved'"
    }
}
```

## Timeout and Reset

- The timeout starts when the first step matches
- If the time between first and last step exceeds `within` seconds, the sequence resets
- After a successful completion, the sequence immediately starts listening for the next match


