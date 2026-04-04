# Actions

Actions execute when a rule or sequence matches an event. Invalid action/event combinations are caught at config load time.


## `spawn-sh`

Runs a shell command via `/bin/sh -c`. Supported on all events.

```kdl
spawn-sh "notify-send 'Hello from veniri'"
```

Event fields can be referenced with `{field}` template syntax:

```kdl
spawn-sh "notify-send 'Window moved to {new_output}'"
```


## `niri-cmd`

Fires a niri action via IPC. Any action from the [niri IPC docs](https://docs.rs/niri-ipc/latest/niri_ipc/enum.Action.html) is supported.

```kdl
niri-cmd "focus-column-right"
```

With placeholder parameters `{field}` templates are resolved from the event:

```kdl
niri-cmd "move-window-to-floating" id="{id}"
niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
```


## `set-window-size`

Sets the window width and/or height in logical pixels. Supported on all events that carry a `window` field.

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

Applies the per-output column width defined in the `outputs` config block when a window moves between monitors. If the target output has no entry in `outputs`, the action does nothing silently.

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


## `restore-to-column`

Only supported on `VnrWindowFullscreenClosed` (typically used as the final action in a sequence).

When a focused window left a column stack to enter fullscreen, veniri remembers its former neighbors and position. `restore-to-column` moves the window back into the left neighbor's column and restores its position within the stack.

Typical usage:

```kdl
sequences {
    sequence name="fullscreen-restore-column" {
        on "VnrWindowExpelledToFullscreen"
        on "VnrWindowFullscreenClosed"
        break "WindowClosed"
        restore-to-column
    }
}
```

**Notes:**
- Only acts on the **active (focused) window**. If the window is not focused when `VnrWindowFullscreenClosed` fires, the action is skipped.
- Has no effect if the window was not in a column stack before going fullscreen.
- Does nothing if the former column neighbors no longer exist.
- May restore to the wrong column if the fullscreen column was moved.
- Deprecated when [niri#426](https://github.com/niri-wm/niri/issues/426) is resolved.
