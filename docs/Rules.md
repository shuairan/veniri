# Rules

Rules are the core building block: when an event occurs and optional filters match, one or more actions are executed.

## Syntax

```kdl
rules {
    on "EventName" {
        // optional: filters (evaluated before actions)
        match field="value"

        // one or more actions
        spawn-sh "command"
        niri-cmd "action" param="value"
    }
}
```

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

### Exclude

`exclude` directives reject events. They take priority over `match` — if any exclude matches, the event is rejected:

```kdl
rules {
    on "WindowOpenedOrChanged" {
        match app-id="firefox"
        exclude title="Private Browsing"
        spawn-sh "echo firefox (not private)"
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

## Execution Model

- Each rule subscribes independently to the event stream
- Filters (`match`/`exclude`) are evaluated before any action fires
- Multiple `match` directives in a single rule are OR-combined (any must match)
- Multiple fields within a single `match` are AND-combined (all must match)
- `exclude` takes priority — if any exclude matches, the event is rejected
- If an action fails (throws an exception), the error is logged and remaining actions still execute
- Rules are stateless — each event is evaluated independently (for stateful multi-event patterns, see below)

# Sequences

Sequences match a pattern of multiple events occurring within a configurable timeframe. When all steps match in order, the final actions fire.

## Syntax

```kdl
sequences {
    sequence within=5.0 {
        on "EventA" {
            // optional filters and step-actions
            match field="value"
            spawn-sh "step matched"
        }
        on "EventB" {
            // ...
        }

        // final actions (fire when all steps completed)
        spawn-sh "sequence complete"
    }
}
```

## Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `within` | float (seconds) | `1.0` | Maximum time between first and last step |
| `allow-gaps` | bool | `false` | Whether unrelated events between steps are tolerated |

## Strict vs Loose Mode

### Strict (`allow-gaps=false`, default)

Events must match consecutively. If a relevant but non-matching event arrives between steps, the sequence resets.

"Relevant" means: the event type is one that any step in the sequence listens for. Completely unrelated event types are always ignored.

```kdl
sequences {
    // Both steps listen for WindowOpenedOrChanged.
    // If a non-matching WindowOpenedOrChanged arrives between them, the sequence resets.
    sequence within=0.1 {
        on "WindowOpenedOrChanged" { match app_id="firefox"; }
        on "WindowOpenedOrChanged" { match title=r"Bitwarden"; }
        niri-cmd "move-window-to-floating" id="{id}"
    }
}
```

### Loose (`allow-gaps=true`)

Events can match with any number of unrelated events in between. Only the timeout can reset the sequence.

```kdl
sequences {
    sequence within=10 allow-gaps=true {
        on "VnrWindowFullscreenOpened" {
            match app_id="vivaldi.*";
        }
        on "VnrWindowFullscreenClosed" {
            match app_id="vivaldi.*";
        }
        spawn-sh "notify-send 'vivaldi fullscreen toggled within 10s'"
    }
}
```

## Step Actions

Each step can have its own actions that fire immediately when that step matches — before the sequence completes:

```kdl
sequences {
    sequence within=10 allow-gaps=true {
        on "VnrWindowFullscreenOpened" {
            match app_id="vivaldi.*";
            spawn-sh "notify-send 'step 1: fullscreen opened'"
        }
        on "VnrWindowFullscreenClosed" {
            match app_id="vivaldi.*";
            spawn-sh "notify-send 'step 2: fullscreen closed'"
        }
        // final action — fires only after both steps matched
        spawn-sh "notify-send 'sequence complete'"
    }
}
```

Step actions fire in both strict and loose mode as soon as the step matches.

## Mixed Event Types

Sequences can combine different event types:

```kdl
sequences {
    sequence within=5 {
        on "VnrWindowFullscreenOpened" { match output="DP-1"; }
        on "VnrWindowChangedMonitor" { match new_output="DP-2"; }
        spawn-sh "notify-send 'fullscreen then moved'"
    }
}
```

## Timeout and Reset

- The timeout starts when the first step matches
- If the time between first and last step exceeds `within` seconds, the sequence resets
- After a successful completion, the sequence immediately starts listening for the next match
