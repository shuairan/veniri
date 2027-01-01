# Actions

Actions execute when a rule or sequence matches an event. Invalid action/event combinations are caught at config load time. For the final actions of a sequence, the event of the last step counts.


## `spawn-sh`

Runs a shell command via `/bin/sh -c`. Supported on all events.

```kdl
spawn-sh "notify-send 'Hello from veniri'"
```

The fields of the event are available as environment variables, named `VENIRI_` plus the field name in upper case:

```kdl
on "VnrWindowChangedMonitor" {
    spawn-sh "notify-send \"$VENIRI_APP_ID moved to $VENIRI_NEW_OUTPUT\""
}
```

- Window fields have no extra prefix: `VENIRI_ID`, `VENIRI_APP_ID`, `VENIRI_TITLE`, `VENIRI_PID`, ...
- On `VnrWindowFocused`, the previous window is available as `VENIRI_PREVIOUS_APP_ID` etc.
- Missing values are empty, booleans are `true` or `false`. Lists are not available.
- Always put the variables in double quotes, as window titles can contain any character.

`{field}` placeholders work only in `niri-cmd` and `set-window-size`. The optional `cwd="/path"` sets the working directory.


## `niri-cmd`

Fires a niri action via IPC. Any action from the [niri IPC docs](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Action.html) is supported.

```kdl
niri-cmd "focus-column-right"
```

Parameters are passed on to niri. Unknown or missing ones are errors when the config is loaded. A `{field}` placeholder is replaced by the event's field, values in `{'...': ...}` form are parsed as JSON:

```kdl
niri-cmd "move-window-to-floating" id="{id}"
niri-cmd "set-window-width" id="{id}" change="{'SetProportion': 50}"
niri-cmd "focus-column" index=1
```

Without `id`, most niri actions apply to the focused window, which is not necessarily the window of the event.


## `set-window-size`

Sets the window width and/or height in logical pixels. Applies to the window of the event, or to the focused window if the event has none. A different window can be set with `id`.

```kdl
set-window-size width=500 height=600
set-window-size width="+50" height="-100"   // relative (prefix +/-)
set-window-size width=800                   // only one dimension
```

| Value | Effect |
|---|---|
| `500` | Set to 500 px |
| `"-50"` | Shrink by 50 px |
| `"+50"` | Grow by 50 px (quotes required for `+`) |


## `apply-default-column-width`

Only supported on `VnrWindowChangedMonitor`.

Applies the per-output column width defined in the `outputs` config block when a window moves between monitors. If the target output has no entry in `outputs`, the action does nothing.

```kdl
outputs {
    output "DP-1" {
        default-column-width { proportion 1.0; }
    }
    output "DP-2" {
        default-column-width { proportion 0.5; }
    }
}

rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
```

`proportion` is a float from 0.0 to 1.0, matching niri's `default-column-width` setting. Output names must match the connector name as reported by niri:

```sh
niri msg --json outputs | jq 'keys'
```


## `replace-previous-window`

Supported on `VnrWindowOpened` and `VnrWindowFocused`. Moves the event's window to the position of `previous_window`, also within a column stack, and closes the previous window. On `VnrWindowFocused` this also happens when you just switch between windows, so `VnrWindowOpened` is usually what you want:

```kdl
rules {
    on "VnrWindowOpened" {
        match previous-app-id=r"^io\.github\.shuairan\.placeholder$"
        exclude app-id=r"^io\.github\.shuairan\.placeholder$"
        replace-previous-window
    }
}
```

Skipped if the window is not directly to the right of the previous one (where niri opens new windows), is floating, or is not the active window of the focused workspace.

To keep both windows as tabs of one column instead, `niri-cmd` is enough:

```kdl
niri-cmd "consume-or-expel-window-left" id="{id}"
niri-cmd "set-column-display" display="Tabbed"
```

This always turns the whole column into tabs, niri can't tab a single position within a stack.


## `restore-to-column`

Only supported on `VnrWindowFullscreenClosed` (typically used as the final action in a sequence).

When a focused window left a column stack to enter fullscreen, veniri remembers its former neighbors and position. `restore-to-column` moves the window back into the left neighbor's column and restores its position within the stack.

Typical usage:

```kdl
sequences {
    sequence name="fullscreen-restore-column" same-window=true {
        on "VnrWindowExpelledToFullscreen"
        on "VnrWindowFullscreenClosed"
        break "WindowClosed"
        restore-to-column
    }
}
```

**Notes:**
- Only acts on the **active (focused) window**. If the window is not focused when `VnrWindowFullscreenClosed` fires, the action is skipped.
- Has no effect if the window was not in a column stack before going fullscreen, or if all former neighbors are closed.
- May restore to the wrong column if the fullscreen column was moved.
- Deprecated when [niri#426](https://github.com/niri-wm/niri/issues/426) is resolved.
