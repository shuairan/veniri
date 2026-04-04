# Rules

Rules are the core building block: bind an event to one or more actions, with optional filters.


## Structure

```kdl
rules {
    on "EventName" {
        // optional filters
        match field="value"
        exclude field="other"

        // one or more actions
        spawn-sh "command"
        niri-cmd "action"
    }
}
```

Multiple rules for the same event are allowed — each rule subscribes independently.


# Events

## niri events

All niri built-in events are supported. Event names map directly to niri's IPC event names.
See the [niri IPC docs](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Event.html) for the full list and available fields.

Common examples:

| Event | Description                                                                    |
|---|--------------------------------------------------------------------------------|
| `WindowOpenedOrChanged` | A window was opened or its properties changed                                  |
| `WindowClosed` | A window was closed                                                            |
| `WindowFocusChanged` | The focused window changed                                                     |
| `WorkspaceActivated` | A workspace was activated                                                      |
| `WindowLayoutsChanged` | Window layout changed (size, position)                                         |

(todo: CLI command to list all events and available fields)


### React to a niri event

```kdl
rules {
    on "WindowOpenedOrChanged" {
        match app-id=r#"^com.mitchellh.ghostty$"# title="float"
        spawn-sh "notify-send 'ghostty float window detected'"
        niri-cmd "move-window-to-floating" id="{id}"
    }
}
```


## veniri events

veniri emits additional higher-level events derived from niri's event stream.

| Event | Fields | Description |
|---|---|---|
| `VnrWindowOpened` | `window` | Window opened for the first time (see below) |
| `VnrWindowFocused` | `window`, `output` | Window received focus — fires for both focus changes and newly opened windows (see below) |
| `VnrWindowChangedMonitor` | `window`, `old-output`, `new-output` | Window moved to a different output |
| `VnrWindowFullscreenOpened` | `window`, `output` | Window entered fullscreen |
| `VnrWindowFullscreenClosed` | `window`, `output` | Window left fullscreen |
| `VnrColumnStackFormed` | `windows`, `column-index`, `output` | Two or more windows stacked into a column |
| `VnrWindowExpelledFromColumnStack` | `window`, `former-neighbors`, `output` | Window left its column stack |
| `VnrWindowExpelledToFullscreen` | `window`, `former-neighbors`, `column-position`, `output` | Window left a column stack and entered fullscreen |

The `window` field is a niri [Window](https://docs.rs/niri-ipc/latest/niri_ipc/struct.Window.html) object — its sub-fields (`id`, `app-id`, `title`, etc.) can be used directly in `match`/`exclude`.

> **Note:** Synthetic veniri events are derived by comparing each incoming niri event against the previous state. They are emitted *after* the niri event that triggered them, never simultaneously with it.

> **Note:** Fullscreen and column events only track the **active (focused) window**. Changes triggered externally on non-focused windows (e.g. via `niri msg action fullscreen-window --id …`) are not detected.


### `VnrWindowOpened`

A synthetic event emitted whenever a window opens for the first time. It is the enriched equivalent of `WindowOpenedOrChanged` filtered to `new-window=true`, and supports the `new-process` matcher:

```kdl
// React only to fresh app launches (new window, new process)
on "VnrWindowOpened" {
    match new-process=true
    spawn-sh "notify-send 'neue App gestartet'"
}

// React to any new window regardless of process
on "VnrWindowOpened" {
    spawn-sh "..."
}
```


### `VnrColumnStackFormed`

Emitted when two or more windows are stacked into a column for the first time.

- `windows` — all windows currently in the column (not just the newly added one)
- `column-index` — x-position of the column in niri's scrolling layout coordinate system (not a 0-based array index)
- `output` — the output the column is on

`windows` is a list and cannot be used in `match`/`exclude` directly. Use `output` to restrict to a specific monitor:

```kdl
on "VnrColumnStackFormed" {
    match output="DP-1"
    spawn-sh "notify-send 'column formed on DP-1'"
}
```


### `VnrWindowFocused`

Emitted when the focused window changes. veniri fires this both when focus changes between existing windows (`WindowFocusChanged`) and when a **newly opened window** receives focus.

niri does not emit `WindowFocusChanged` for new windows — focus info for new windows is embedded in `WindowOpenedOrChanged`. veniri normalises this so that `VnrWindowFocused` fires reliably in both cases.

```kdl
on "VnrWindowFocused" {
    spawn-sh "notify-send 'focused: {app_id}'"
}
```


## Execution model

- Rules are stateless — each event is evaluated independently
- Multiple rules for the same event all fire
- If an action fails, the error is logged; remaining actions still execute
- For stateful, multi-event patterns, use [Sequences](Sequences.md)
