# Replace a placeholder window

Reserve a spot in the layout with an empty window. The next window you open while the placeholder is focused takes its place, including its position in a column.

- `placeholder.py`: the empty window
- `replace-placeholder.sh`: moves the new window to the placeholder's position and closes the placeholder

**Requirements:** `jq`, and GTK 4 with PyGObject for the window (Arch: `gtk4 python-gobject`, Fedora: `gtk4 python3-gobject`). veniri itself needs neither.


## Setup

Copy both files to `~/.config/veniri/` and make them executable:

```sh
chmod +x ~/.config/veniri/placeholder.py ~/.config/veniri/replace-placeholder.sh
```

Add a key binding to niri's config:

```kdl
binds {
    Mod+P { spawn-sh "~/.config/veniri/placeholder.py"; }
}
```

Add the sequence to veniri's config:

```kdl
sequences {
    sequence name="replace-placeholder" within=0.05 strict=true {
        on "VnrWindowOpened" { exclude app-id=r"^io\.github\.shuairan\.placeholder$"; }
        on "VnrWindowFocused" { match previous-app-id=r"^io\.github\.shuairan\.placeholder$"; }
        spawn-sh "~/.config/veniri/replace-placeholder.sh"
    }
}
```


## How it works

A new window gets the focus right after it opens. If the placeholder was focused before, `previous-app-id` matches and the sequence completes. veniri passes both windows to the script as `VENIRI_ID` and `VENIRI_PREVIOUS_ID`.

The script does nothing if the new window did not open directly to the right of the placeholder, for example because it is floating or opened on another workspace.
