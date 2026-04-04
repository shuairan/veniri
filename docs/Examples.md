# Examples

## Basics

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

### React to config reload

```kdl
rules {
    on "ConfigLoaded" failed=true {
        spawn-sh "notify-send 'niri config reload failed'"
    }
}
```


### Multiple match directives (OR)

Multiple `match` directives are OR-combined — any one matching is enough:

```kdl
rules {
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        match output="DP-2"
        spawn-sh "notify-send 'Fullscreen on main displays'"
    }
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


## Disable column feature

```kdl
rules {
    on "VnrColumnStackFormed" {
        niri-cmd "expel-window-from-column"
    }
}
```
