# Examples

## Get notified about an invalid config

For niri's config and veniri's own:

```kdl
rules {
    on "ConfigLoaded" failed=true {
        spawn-sh "notify-send 'niri config reload failed'"
    }

    on "VnrConfigLoaded" failed=true {
        spawn-sh "notify-send 'veniri: config rejected' \"$VENIRI_ERROR\""
    }
}
```


## Float the Bitwarden popup

The popup opens as a normal Firefox window and only gets its title a moment later, so niri's window rules can't recognize it when it opens. A sequence can:

```kdl
sequences {
    sequence within=0.1 strict=true same-window=true {
        on "WindowOpenedOrChanged" { match app-id="firefox"; }
        on "WindowOpenedOrChanged" { match title="Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
        set-window-size id="{id}" width=800 height=1000
    }
}
```


## Portrait mode helpers

* apply default column width (also see [Actions](Actions.md#apply-default-column-width))
* auto consume windows into column stacks on portrait screen

```kdl
    // the column widths are set in the outputs block, see Actions.md
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }

    // portrait mode on DP-2 should auto-consume windows into existing columns
    on "VnrWindowChangedMonitor" new-output="DP-2" {
        niri-cmd "consume-or-expel-window-left" id="{id}"
    }
```


## Disable Notifications while gaming in Fullscreen

```kdl
rules {
    on "VnrWindowFullscreenOpened" {
        match app-id="steam"
        spawn-sh "noctalia msg notification-dnd-set on"
    }

    on "VnrWindowFullscreenClosed" {
        match app-id="steam"
        spawn-sh "noctalia msg notification-dnd-set off"
    }
}
```


## Restore window to column (on fullscreen close)

https://github.com/niri-wm/niri/issues/426

When the focused window leaves a column stack to go fullscreen, veniri remembers its position. `restore-to-column` puts it back when fullscreen closes:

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

This only applies to the **active (focused) window**. If the window was not in a column stack before going fullscreen, the action has no effect.


## open-windowed-fullscreen

https://github.com/niri-wm/niri/pull/3687

```kdl
rules {
    on "WindowOpenedOrChanged" {
        match new-window=false app-id="FFPWA-01KHB1whatever9QGDZT"
        niri-cmd "set-windowed-fullscreen" id="{id}"
    }
}
```

`set-windowed-fullscreen` needs niri 26.12. On older versions, use `toggle-windowed-fullscreen`; it switches back if the rule fires again.


## Reserve a spot with a placeholder window

Open an empty window as a placeholder, and the next window takes its place in the layout. Uses `previous-app-id` and [`replace-previous-window`](Actions.md#replace-previous-window): [examples/replace-placeholder](../examples/replace-placeholder/README.md).


## Don't steal focus when a multi-window app opens a new window

When an app that is already running (e.g. Firefox) opens a second window, niri focuses the new window — jumping you away from whatever you were doing. This rule jumps back:

```kdl
rules {
    on "VnrWindowOpened" {
        match new-process=false app-id="firefox"
        niri-cmd "focus-window-previous"
    }
}
```

`new-process=false` means another window from the same process is already open. Without `app-id` the rule applies to every app.


## React when leaving a fullscreen window

`previous-*` matches the window that was focused before, see [Filters](Filters.md#previous-).

```kdl
rules {
    on "VnrWindowFocused" {
        match previous-is-fullscreen=true
        spawn-sh "notify-send 'left fullscreen'"
    }

    // Combine with conditions on the new window
    on "VnrWindowFocused" {
        match previous-app-id="steam" app-id="kitty"
        spawn-sh "notify-send 'switched from steam to terminal'"
    }
}
```


## Always screencast the focused window

niri supports dynamic window screencasting, here the cast target follows focus automatically:

```kdl
rules {
    on "VnrWindowFocused" {
        niri-cmd "set-dynamic-cast-window" id="{id}"
    }
}
```

Useful for streaming or recording where you always want the active window, not a fixed one.


## Disable column feature

niri does not allow this by default, but we can simply expel windows as soon as they move into column

```kdl
rules {
    on "VnrColumnStackFormed" {
        niri-cmd "expel-window-from-column"
    }
}
```
