<!-- Generated with: veniri events --markdown > docs/Events.md -->

# Event reference

All events and what a rule can match on. For explanations and examples see [Rules](Rules.md#events), for the special params see [Filters](Filters.md).

## veniri events

### `VnrConfigLoaded`

veniri reloaded its own config after a change, or rejected it.

| Field | Type |
|---|---|
| `failed` | true/false |
| `error` | text |

### `VnrWindowOpened`

A window was opened for the first time.

| Field | Type |
|---|---|
| `output` | text |
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`, `new-process`, `previous-*`

Not usable in `match`: `window`, `previous-window`, `layout`, `focus-timestamp`

### `VnrWindowFocused`

A window received focus, also right after it was opened.

| Field | Type |
|---|---|
| `output` | text |
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`, `previous-*`

Not usable in `match`: `window`, `previous-window`, `layout`, `focus-timestamp`

### `VnrWindowChangedMonitor`

A window moved to a different output.

| Field | Type |
|---|---|
| `old-output` | text |
| `new-output` | text |
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`

Not usable in `match`: `window`, `layout`, `focus-timestamp`

### `VnrWindowFullscreenOpened`

A window entered fullscreen.

| Field | Type |
|---|---|
| `output` | text |
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`

Not usable in `match`: `window`, `layout`, `focus-timestamp`

### `VnrWindowFullscreenClosed`

A window left fullscreen or was closed while fullscreen.

| Field | Type |
|---|---|
| `output` | text |
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`

Not usable in `match`: `window`, `layout`, `focus-timestamp`

### `VnrColumnStackFormed`

A column stack of two or more windows was formed, or a window joined one.

| Field | Type |
|---|---|
| `column-index` | number |
| `output` | text |

Not usable in `match`: `windows`

### `VnrWindowExpelledFromColumnStack`

A window left its column stack.

| Field | Type |
|---|---|
| `output` | text |
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`

Not usable in `match`: `window`, `former-neighbors`, `layout`, `focus-timestamp`

### `VnrWindowExpelledToFullscreen`

A window left a column stack and entered fullscreen.

| Field | Type |
|---|---|
| `column-position` | number |
| `output` | text |
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`

Not usable in `match`: `window`, `former-neighbors`, `layout`, `focus-timestamp`

## niri events

### `WorkspacesChanged`

The workspace configuration has changed.

Not usable in `match`: `workspaces`

### `WorkspaceUrgencyChanged`

The workspace urgency changed.

| Field | Type |
|---|---|
| `id` | number |
| `urgent` | true/false |

### `WorkspaceActivated`

A workspace was activated on an output.

| Field | Type |
|---|---|
| `id` | number |
| `focused` | true/false |

### `WorkspaceActiveWindowChanged`

An active window changed on a workspace.

| Field | Type |
|---|---|
| `workspace-id` | number |
| `active-window-id` | number |

### `WindowsChanged`

The window configuration has changed.

Not usable in `match`: `windows`

### `WindowOpenedOrChanged`

A new toplevel window was opened, or an existing toplevel window changed.

| Field | Type |
|---|---|
| `id` | number |
| `title` | text |
| `app-id` | text |
| `pid` | number |
| `workspace-id` | number |
| `is-focused` | true/false |
| `is-floating` | true/false |
| `is-urgent` | true/false |

Special params: `is-fullscreen`, `new-window`, `new-process`

Not usable in `match`: `window`, `layout`, `focus-timestamp`

### `WindowClosed`

A toplevel window was closed.

| Field | Type |
|---|---|
| `id` | number |

### `WindowFocusChanged`

Window focus changed.

| Field | Type |
|---|---|
| `id` | number |

### `WindowFocusTimestampChanged`

Window focus timestamp changed.

| Field | Type |
|---|---|
| `id` | number |
| `seconds` | number |
| `nanoseconds` | number |

Not usable in `match`: `focus-timestamp`

### `WindowUrgencyChanged`

Window urgency changed.

| Field | Type |
|---|---|
| `id` | number |
| `urgent` | true/false |

### `WindowLayoutsChanged`

The layout of one or more windows has changed.

Not usable in `match`: `changes`

### `KeyboardLayoutsChanged`

The configured keyboard layouts have changed.

| Field | Type |
|---|---|
| `names` | text |
| `current-idx` | number |

Not usable in `match`: `keyboard-layouts`

### `KeyboardLayoutSwitched`

The keyboard layout switched.

| Field | Type |
|---|---|
| `idx` | number |

### `OverviewOpenedOrClosed`

The overview was opened or closed.

| Field | Type |
|---|---|
| `is-open` | true/false |

### `ConfigLoaded`

The configuration was reloaded.

| Field | Type |
|---|---|
| `failed` | true/false |

### `ScreenshotCaptured`

A screenshot was captured.

| Field | Type |
|---|---|
| `path` | text |

### `CastsChanged`

The list of active screen casts changed.

Not usable in `match`: `casts`

### `CastStartedOrChanged`

A screen cast started or changed state.

| Field | Type |
|---|---|
| `stream-id` | number |
| `session-id` | number |
| `is-dynamic-target` | true/false |
| `is-active` | true/false |
| `pid` | number |
| `pw-node-id` | number |

Not usable in `match`: `cast`, `kind`, `target`

### `CastStopped`

A screen cast stopped.

| Field | Type |
|---|---|
| `stream-id` | number |

### `TouchpadToggled`

The touchpad was toggled via the `toggle-touchpad` action.

| Field | Type |
|---|---|
| `on` | true/false |
