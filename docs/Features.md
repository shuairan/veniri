# Features

Features are custom actions which can be applied for specific event types.

## apply-default-column-width
Supported event: `VnrWindowChangedMonitor`

Automatically sets the column width when a window moves between outputs — so windows adapt to each monitor's preferred layout.

### Configuration

Define per-output defaults in the `outputs` block and bind the action to the monitor-change event:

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

`proportion` is a float from 0.0 to 1.0, matching niri's `default-column-width` setting. In this example, windows moved to DP-1 become full-width, while windows on DP-2 take half the screen.

Output names must match the connector name as reported by niri:

```sh
niri msg --json outputs | jq 'keys'
```


**Notes:**

- If the target output has no entry in `outputs`, the action does nothing (no error)
- In future the outputs config may be read directly from niri configuration


## restore-to-column
Supported event: `VnrWindowFullscreenClosed`

```kdl
sequences {
  sequence name="fullscreen-restore-column" {
      on "VnrWindowLeftColumnToFullscreen"
      on "VnrWindowFullscreenClosed"
      break "WindowClosed"
      restore-to-column
  }
}
```
When the active window leaves a column stack to enter fullscreen, veniri remembers its former neighbors and position. When it leaves fullscreen, `restore-to-column` consumes it back into the left column and moves it to its original position within the stack.

**Notes:**

- Only acts on the **active (focused) window**. If the window is no longer focused when `VnrWindowFullscreenClosed` fires, the action is skipped.
- Has no effect if the window did not leave a column stack before going fullscreen (i.e. it was a standalone window).
- Does nothing if the former column neighbors no longer exist.
- May behave strange or restore to a wrong column when fullscreen column is moved.
- Deprecated when https://github.com/niri-wm/niri/issues/426 is resolved.

