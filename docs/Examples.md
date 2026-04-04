# Examples

## React to niri failing to reload config 

```kdl
rules {
    on "ConfigLoaded" failed=true {
        spawn-sh "notify-send 'niri config reload failed'"
    }
}
```


## Portrait mode helpers

* apply default column widht (also see [Features.md](Features.md#apply-default-column-width))
* auto consume windows into column stacks on portrait screen

```kdl
    // see "Features.md for setting the defaul column width
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }

    // portrait mode on DP-2 should auto-consume windows into existing columns
    on "VnrWindowChangedMonitor" new-output="DP-2" {
        niri-cmd "consume-or-expel-window-left"
    }
```


## Disable Notifications while gaming in Fullscreen

```kdl
rules {
    on "VnrWindowFullscreenOpened" {
        match output="DP-1" app-id="steam"
        spawn-sh "qs -c noctalia-shell ipc call notifications enableDND"
    }

    on "VnrWindowFullscreenClosed" {
        match output="DP-1"
        spawn-sh "qs -c noctalia-shell ipc call notifications disableDND"
    }
}
```


## Restore window to column (on fullscreen close)

https://github.com/niri-wm/niri/issues/426

When the focused window leaves a column stack to go fullscreen, veniri remembers its position. `restore-to-column` puts it back when fullscreen closes:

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

This only applies to the **active (focused) window**. If the window was not in a column stack before going fullscreen, the action has no effect.


## open-windowed-fullscreen

https://github.com/niri-wm/niri/pull/3687

```kdl
rules {
    on "WindowOpenedOrChanged" {
        match new-window=false app-id="FFPWA-01KHB1whatever9QGDZT"
        niri-cmd "toggle-windowed-fullscreen" id="{id}"
    }
}
```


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
_Maybe there will be a new feature in the future to toggle such rules on/off_


## Disable column feature

niri does not allow this by default, but we can simply expel windows as soon as they move into column

```kdl
rules {
    on "VnrColumnStackFormed" {
        niri-cmd "expel-window-from-column"
    }
}
```
