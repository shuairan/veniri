# Filters

Rules and sequence steps support `match` and `exclude` directives to control which events trigger actions.
Fields of nested objects (e.g. `window.app-id`) are accessible directly by their sub-field name.


## `match`

Includes events where the given fields match. Multiple fields within one `match` directive are AND-combined:

```kdl
match app-id="firefox" title="YouTube"
// → matches only if BOTH fields match
```

Multiple `match` directives are OR-combined — any one matching is enough:

```kdl
on "VnrWindowFullscreenOpened" {
    match output="DP-1"
    match output="DP-2"
    // → matches fullscreen on DP-1 OR DP-2
}
```

If no `match` directives are present, all events of the given type are accepted.


### Inline shorthand

Match conditions can be written directly on the `on` line as a shorthand for a single `match` directive:

```kdl
// shorthand
on "ConfigLoaded" failed=true {
    spawn-sh "notify-send 'Config loading failed'"
}

// equivalent to
on "ConfigLoaded" {
    match failed=true
    spawn-sh "notify-send 'Config loading failed'"
}
```

Multiple inline fields are AND-combined within the same implicit `match` directive (identical to writing them all in one `match`):

```kdl
on "VnrWindowChangedMonitor" app-id="dev.zed.Zed" pid=175167 {
    spawn-sh "notify-send 'ZED moved monitors'"
}
// → fires only if BOTH app-id AND pid match
```

Mixing inline fields with explicit `match` directives is allowed. The inline fields form one directive; additional `match` directives are OR-combined with it:

```kdl
on "VnrWindowFullscreenOpened" app-id="firefox" {
    match app-id="vivaldi"
    spawn-sh "notify-send 'browser fullscreen'"
}
// → fires if app-id is firefox OR vivaldi
```


## `exclude`

Rejects events where the given fields match. Excludes take priority — if any `exclude` matches, the event is rejected regardless of `match` directives:

```kdl
on "WindowOpenedOrChanged" {
    match app-id="firefox"
    exclude title="Private Browsing"
    // → matches firefox windows, except private browsing
}
```

Multiple `exclude` directives are OR-combined (any matching exclude rejects the event).


## String matching

String fields are matched using `re.search` (partial matches work by default). Use `^`/`$` anchors for exact matches. Raw string literals (`r#"..."#` or `r"..."`) are useful for patterns with special characters:

```kdl
match app-id=r#"^com.mitchellh.ghostty$"#
match title=r"^Private Browsing"
```

Non-string fields (e.g. booleans, numbers) use exact equality and are written without quotes: `pid=1234`, `is-floating=true`.

## Field names

Hyphens and underscores are interchangeable (`app-id` and `app_id` both work). Invalid field names are caught at config load time; the error message lists all valid fields for that event type.

## Special params

### `new-window`

Only available on `WindowOpenedOrChanged`. Matches `true` when the window is being seen for the first time (just opened), `false` when it's a known window receiving an update (title change etc.):

```kdl
on "WindowOpenedOrChanged" {
    match new-window=false app-id="myapp"
    niri-cmd "toggle-windowed-fullscreen" id="{id}"
}
```

Note: for reacting to windows opening you can usually use `VnrWindowOpened` directly instead of `WindowOpenedOrChanged` with `new-window=true`.


### `new-process`

Available on `WindowOpenedOrChanged` and `VnrWindowOpened`. Matches `true` when no other open window shares this window's PID — meaning this is the first window of a fresh process. Matches `false` when another window from the same process is already open.

Windows that report no PID (`pid=null`) never match `new-process=true`.

**Example — focus back when an app opens an additional window:**

```kdl
// Firefox already open, opens a new window (same PID) → don't steal focus,
// jump back to whatever was focused before.
on "VnrWindowOpened" {
    match new-process=false app-id="firefox"
    niri-cmd "focus-window-previous"
}
```


### `is-fullscreen`

Available on all events with a `window`. Matches whether the window is currently fullscreen, see [fullscreen detection](Rules.md#veniri-events) for the limits:

```kdl
on "VnrWindowFocused" {
    match is-fullscreen=true
    spawn-sh "notify-send 'focused a fullscreen window'"
}
```


### `previous-*`

Available on `VnrWindowFocused` (the window that was focused before) and `VnrWindowOpened` (the window that was active on the workspace before): `previous-` followed by any window field (`previous-app-id`, `previous-title`, ...) or `previous-is-fullscreen`. Never matches if there was no such window.

```kdl
on "VnrWindowFocused" {
    match app-id="kitty" previous-is-fullscreen=true
    spawn-sh "notify-send 'switched from fullscreen to terminal'"
}
```
