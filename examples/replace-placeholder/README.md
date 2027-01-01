# Replace a placeholder window

Reserve a spot in the layout with an empty window. The next window you open while the placeholder is active takes its place, including its position in a column.

**Requirements:** GTK 4 with PyGObject for the empty window (Arch: `gtk4 python-gobject`, Fedora: `gtk4 python3-gobject`). veniri itself does not need them.


## Setup

Copy `placeholder.py` to `~/.config/veniri/` and make it executable:

```sh
chmod +x ~/.config/veniri/placeholder.py
```

Add a key binding to niri's config:

```kdl
binds {
    Mod+P { spawn-sh "~/.config/veniri/placeholder.py"; }
}
```

Add the rule to veniri's config:

```kdl
rules {
    on "VnrWindowOpened" {
        match previous-app-id=r"^io\.github\.shuairan\.placeholder$"
        exclude app-id=r"^io\.github\.shuairan\.placeholder$"
        replace-previous-window
    }
}
```

Optional: on a portrait monitor, stack the placeholder above the window it was opened from, so that the next window opens there:

```kdl
rules {
    on "VnrWindowOpened" {
        match app-id=r"^io\.github\.shuairan\.placeholder$" output=r"^DP-2$"
        niri-cmd "consume-or-expel-window-left" id="{id}"
        niri-cmd "move-window-up"
    }
}
```


## How it works

`previous-app-id` matches the window that was active on the workspace before the new one opened. This also works in the overview, where no window has the focus. [`replace-previous-window`](../../docs/Actions.md#replace-previous-window) then moves the new window to the placeholder's position and closes the placeholder.

It does nothing if the new window did not open directly to the right of the placeholder, for example because it is floating or opened on another workspace.
