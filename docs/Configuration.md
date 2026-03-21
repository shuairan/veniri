# Configuration

veniri is configured via a `config.kdl` file ([KDL format](https://kdl.dev/), inspired by niri's own config).

> _Note: breaking changes are possible until a stable release._

A complete example can be found in [config-example.kdl](config-example.kdl).

## Overview

The config has three top-level blocks:

```kdl
rules {
    // event → action bindings
}

sequences {
    // multi-event patterns
}

outputs {
    // per-output settings (used by some actions)
}
```

All blocks are optional.

## Quick Example

```kdl
rules {
    // Run a shell command when a window enters fullscreen on DP-1
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        spawn-sh "notify-send 'Fullscreen on main display'"
    }

    // Move matching windows to floating via niri IPC
    on "WindowOpenedOrChanged" {
        match app-id=r#"^com.mitchellh.ghostty$"# title="float"
        niri-cmd "move-window-to-floating" id="{id}"
    }
}

sequences {
    // Detect Bitwarden popup in Firefox, resize and float it
    sequence within=0.1 {
        on "WindowOpenedOrChanged" { match app_id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
        niri-cmd "set-window-height" id="{id}" change="{'SetFixed': 600}"
        niri-cmd "set-window-width" id="{id}" change="{'SetFixed': 500}"
    }
}
```





