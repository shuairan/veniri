# Features

Features are custom actions which can be applied for specific event types.

## apply-default-column-width
Supported event: `VnrWindowChangedMonitor`

Automatically sets the column width when a window moves between outputs — so windows adapt to each monitor's preferred layout.

### How it works

1. veniri detects when a window moves to a different output (`VnrWindowChangedMonitor` event)
2. The `apply-default-column-width` action looks up the target output in the `outputs` config
3. It calls niri's `set-column-width` IPC action with the configured proportion

### Configuration

Define per-output defaults in the `outputs` block and bind the action to the monitor-change event:

```kdl
outputs {
    output "DP-1" {
        default-column-width { proportion 1.0; }
    }
    output "DP-2" {
        default-column-width { proportion 0.5; }
    }
}

rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
```

`proportion` is a float from 0.0 to 1.0, matching niri's `default-column-width` setting. In this example, windows moved to DP-1 become full-width, while windows on DP-2 take half the screen.

Output names must match the connector name as reported by niri:

```sh
niri msg --json outputs | jq 'keys'
```


### Notes

- If the target output has no entry in `outputs`, the action does nothing (no error)
- In future the outputs config may be read directly from niri configuration