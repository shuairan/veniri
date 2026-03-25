## Examples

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

### React to a veniri event

```kdl
rules {
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        spawn-sh "notify-send 'Fullscreen on main display'"
    }

    on "VnrWindowFullscreenClosed" {
        match output="DP-1"
        spawn-sh "notify-send 'Left fullscreen'"
    }
}
```

### React to config reload

```kdl
rules {
    on "ConfigLoaded" {
        match failed=true
        spawn-sh "notify-send 'niri config reload failed'"
    }
}
```

### Multiple actions per rule

All actions fire in order when the event matches:

```kdl
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
        spawn-sh "notify-send 'Window moved to {new_output}'"
    }
}
```

### Filter with regex

String fields are matched using regex (`re.search`), so partial matches work:

```kdl
rules {
    on "WindowOpenedOrChanged" {
        match app-id="firefox" title=r"^Private Browsing"
        spawn-sh "echo private browsing window"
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

### Restore window to column after fullscreen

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


### open-windowed-fullscreen

https://github.com/niri-wm/niri/pull/3687

```
rules {
    on "WindowOpenedOrChanged" {
        match at-startup=true app-id="FFPWA-01KHB1whatever9QGDZT"
        niri-cmd "toggle-windowed-fullscreen" id="{id}"
    }
}
```