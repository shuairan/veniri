# Sequences

Sequences match a pattern of multiple events occurring in order. When all steps match, the final actions fire.

_This feature is still under development and testing and may be buggy!_


## Structure

```kdl
sequences {
    sequence within=5.0 {
        on "EventA" {
            match field="value"      // optional filter
            spawn-sh "step matched"  // optional step action
        }
        on "EventB" { }

        // final actions — fire only after all steps completed
        spawn-sh "sequence complete"
    }
}
```


## Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `within` | float (seconds) | — | Maximum time between first and last step. Omit for no timeout. |
| `strict` | bool | `false` | If true, any non-matching event of a relevant type resets the sequence |
| `name` | string | — | Optional label shown in log output |


## Default vs strict mode

**Default (`strict=false`):** Steps can match with any number of unrelated events in between. Only the timeout resets the sequence. Best for most use cases.

**Strict (`strict=true`):** Steps must match consecutively. If a relevant but non-matching event arrives between steps, the sequence resets. "Relevant" means the event type appears in any step of the sequence.


## Step actions

Each step can have its own actions that fire immediately when that step matches — before the sequence completes:

```kdl
sequence within=10 {
    on "VnrWindowFullscreenOpened" {
        match app_id="vivaldi.*"
        spawn-sh "notify-send 'step 1: fullscreen opened'"
    }
    on "VnrWindowFullscreenClosed" {
        match app_id="vivaldi.*"
        spawn-sh "notify-send 'step 2: fullscreen closed'"
    }
    spawn-sh "notify-send 'sequence complete'"
}
```


## `break`

Resets the sequence if the specified event fires while the sequence is in progress (after the first step matched). Has no effect when the sequence has not started yet.

```kdl
sequence name="fullscreen-restore-column" {
    on "VnrWindowExpelledToFullscreen"
    on "VnrWindowFullscreenClosed"
    break "WindowClosed"
    restore-to-column
}
```

Multiple `break` directives are allowed.


## Timeout and reset

- The timeout starts when the first step matches
- If the elapsed time exceeds `within` seconds, the sequence resets
- Without `within`, the sequence never times out
- After a successful completion, the sequence immediately starts listening for the next match
