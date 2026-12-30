#!/bin/sh
# Puts a newly opened window in place of the placeholder it was opened from. Needs jq.
# Called by veniri: VENIRI_ID is the new window, VENIRI_PREVIOUS_ID the placeholder.

# Number of steps the new window has to move up once it is at the bottom of the
# placeholder's column. Empty if it did not open directly right of the placeholder
# (floating, other workspace or monitor).
ups=$(niri msg --json windows | jq -r --argjson new "$VENIRI_ID" --argjson old "$VENIRI_PREVIOUS_ID" '
    . as $all
    | (.[] | select(.id == $new)) as $n
    | (.[] | select(.id == $old)) as $o
    | $n.layout.pos_in_scrolling_layout as $np
    | $o.layout.pos_in_scrolling_layout as $op
    | select($np and $op and $n.workspace_id == $o.workspace_id and $np[0] == $op[0] + 1)
    | [$all[] | select(.workspace_id == $o.workspace_id and .layout.pos_in_scrolling_layout[0]? == $op[0])]
    | length - $op[1]')
[ -n "$ups" ] || exit 0

niri msg action consume-or-expel-window-left --id "$VENIRI_ID"
while [ "$ups" -gt 0 ]; do
    niri msg action move-window-up
    ups=$((ups - 1))
done
niri msg action close-window --id "$VENIRI_PREVIOUS_ID"
