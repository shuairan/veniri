# Rules

Rules are the core building block: bind an event to one or more actions, with optional filters.

If a rule only depends on which window opens, use a [niri window rule](https://niri-wm.github.io/niri/Configuration%3A-Window-Rules.html) instead: niri applies it before the window appears.


## Structure

```kdl
rules {
    on "VnrWindowOpened" {
        // optional filters
        match app-id="firefox"
        exclude title="Private Browsing"

        // one or more actions
        spawn-sh "notify-send hello"
        niri-cmd "center-column"
    }
}
```

Multiple rules for the same event are allowed — each rule subscribes independently.


# Events

The [event reference](Events.md) lists all events and what a rule can match on. `veniri events` and `veniri events VnrWindowFocused` show the same in the terminal.

## niri events

All built-in events up to niri 26.12 are supported. Events added in newer niri versions are skipped until niripy knows them. Event names map directly to niri's IPC event names.
See the [niri IPC docs](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Event.html) for the full list and available fields.

Some examples:

| Event | Description                                                                    |
|---|--------------------------------------------------------------------------------|
| `WindowOpenedOrChanged` | A window was opened or its properties changed                                  |
| `WindowClosed` | A window was closed                                                            |
| `WindowFocusChanged` | The focused window changed                                                     |
| `WorkspaceActivated` | A workspace was activated                                                      |
| `WindowLayoutsChanged` | Window layout changed (size, position)                                         |

niri sends its current state on every connect, so `ConfigLoaded`, `WindowsChanged` and `WorkspacesChanged` also fire when veniri starts or reloads its config.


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
| `VnrConfigLoaded` | `failed`, `error` | veniri reloaded its own config, or rejected it (see below) |
| `VnrWindowOpened` | `window`, `output`, `previous-window` | Window opened for the first time (see below) |
| `VnrWindowFocused` | `window`, `output`, `previous-window` | Window received focus — fires for both focus changes and newly opened windows (see below) |
| `VnrWindowChangedMonitor` | `window`, `old-output`, `new-output` | Window moved to a different output. Does not fire when a whole workspace moves |
| `VnrWindowFullscreenOpened` | `window`, `output` | Window entered fullscreen |
| `VnrWindowFullscreenClosed` | `window`, `output` | Window left fullscreen or was closed while fullscreen |
| `VnrColumnStackFormed` | `windows`, `column-index`, `output` | A column stack of two or more windows was formed, or a window joined one |
| `VnrWindowExpelledFromColumnStack` | `window`, `former-neighbors`, `output` | Window left its column stack |
| `VnrWindowExpelledToFullscreen` | `window`, `former-neighbors`, `column-position`, `output` | Window left a column stack and entered fullscreen |

The `window` field is a niri [Window](https://docs.rs/niri-ipc/latest/niri_ipc/struct.Window.html) object — its sub-fields (`id`, `app-id`, `title`, etc.) can be used directly in `match`/`exclude`.

veniri events are derived by comparing each niri event with the previous state. Rules see them after the niri event that caused them.

**Fullscreen detection:** niri's IPC does not report fullscreen, so veniri compares the window size with the output size. Windows that fill the output without being fullscreen are reported as well (e.g. maximized to the edges without a bar), windowed fullscreen is not. Since niri 26.12, `min-`/`max-width` and `-height` window rules also apply to fullscreen windows. A window that such a rule keeps from filling the output is not detected.


### `VnrConfigLoaded`

Emitted when veniri's own config file changed. niri's `ConfigLoaded` is about niri's config.

- `failed=true`: the new config is invalid, `error` contains the message. The previous config stays active, so its rules handle the event.
- `failed=false`: the new config is active and its rules handle the event.

```kdl
on "VnrConfigLoaded" failed=true {
    spawn-sh "notify-send 'veniri: config rejected' \"$VENIRI_ERROR\""
}
```

Not emitted when veniri starts. With an invalid config it exits right away, before any rule is active.


### `VnrWindowOpened`

Emitted once when a window opens, unlike `WindowOpenedOrChanged`, which also fires on title and other changes. Supports the `new-process` matcher:

```kdl
// React only to fresh app launches (new window, new process)
on "VnrWindowOpened" {
    match new-process=true
    spawn-sh "notify-send 'new app started'"
}
```

- `output`: the output the window opened on
- `previous-window`: the window that was active on the workspace before, see [`previous-*`](Filters.md#previous-). Not set if the new window did not become the active one. Unlike `VnrWindowFocused`, this also works while the overview is open, where no window has the focus.


### `VnrColumnStackFormed`

Emitted when a column stack forms and each time another window joins it. Also emitted when a stack moves to another workspace.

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

Emitted when the focused window changes, including newly opened windows that receive focus. (niri does not send `WindowFocusChanged` for those.)

`previous-window` is the window that was focused before. It is empty if no window had focus, for example at startup or after a launcher or lock screen was focused. Its fields can be matched with the [`previous-*` params](Filters.md#previous-).

```kdl
on "VnrWindowFocused" {
    spawn-sh "notify-send \"focused: $VENIRI_APP_ID\""
}

// React when leaving a fullscreen window
on "VnrWindowFocused" {
    match previous-is-fullscreen=true
    spawn-sh "notify-send 'left fullscreen'"
}
```


## Execution model

- Rules are stateless: each event is evaluated independently
- Multiple rules for the same event all fire
- If an action fails, the error is logged; remaining actions still execute
- For stateful, multi-event patterns, use [Sequences](Sequences.md)
