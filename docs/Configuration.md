# Configuration

veniri is configured via a `config.kdl` file ([KDL format](https://kdl.dev/), inspired by niri's own config).

> _Note: breaking changes are possible until a stable release._

A complete example can be found in [config-example.kdl](config-example.kdl). Some useful examples can be found in [Examples.md](Examples.md)


## Top-level blocks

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

All blocks are optional and may appear more than once. Unknown entries are errors.

veniri reloads the config when the file changes. If the new config is invalid, the error is logged and the old one stays active. To get notified, use [`VnrConfigLoaded`](Rules.md#vnrconfigloaded). A reload resets sequences that are in progress.

`veniri check` checks the config without starting the daemon.


## Reference

- [Rules](Rules.md) — event binding, available events, execution model
- [Filters](Filters.md) — `match` / `exclude` directives, regex, special params
- [Actions](Actions.md) — shell commands, niri actions and veniri's own actions
- [Sequences](Sequences.md) — multi-event patterns, `strict`, `break`, step actions
