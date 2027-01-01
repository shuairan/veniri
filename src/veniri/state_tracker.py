import logging
from dataclasses import dataclass, field
from enum import Enum, auto

from niripy.events import WindowClosed, WindowOpenedOrChanged, WindowsChanged
from niripy.models import Output, Window, WindowLayout, Workspace


logger = logging.getLogger(__name__)


class ColumnChangeKind(Enum):
    DEPARTED = auto()    # window left its column stack
    STACK_MOVED = auto()  # whole stack moved together (no event needed)


@dataclass
class ColumnChange:
    """Result of a window changing its column position."""
    kind: ColumnChangeKind
    window_id: int
    former_neighbors: list[int] = field(default_factory=list)


@dataclass
class WindowState:
    output_name: str | None
    is_fullscreen: bool
    is_in_column_stack: bool = False
    is_new: bool = True
    previous_column_members: list[int] | None = None
    previous_column_position: int | None = None


class StateTracker:
    def __init__(self) -> None:
        self.active_window: Window | None = None
        self.active_output_name: str | None = None
        self.outputs: list[Output] = []
        self.workspaces: dict[int, Workspace] = {}
        self.focused_workspace_id: int | None = None
        self._active_windows: dict[int, int | None] = {}  # by workspace
        self._previous_active_windows: dict[int, int | None] = {}
        self._window_states: dict[int, WindowState] = {}
        self.windows: dict[int, Window] = {}
        self._window_scrolling_positions: dict[int, tuple[int, int]] = {}

    # --- Focus ---

    def set_active_window(self, window_id: int | None) -> Window | None:
        """Make a tracked window the focused one and keep the stored is_focused flags in sync."""
        if self.active_window is not None and self.active_window.id in self.windows:
            previous = self.windows[self.active_window.id]
            self.windows[previous.id] = previous.model_copy(update={"is_focused": False})

        if window_id is None:
            self.active_window = None
            return None

        window = self.windows[window_id].model_copy(update={"is_focused": True})
        self.windows[window_id] = window
        self.active_window = window
        self.active_output_name = self.get_window_state(window_id).output_name or self.active_output_name
        return window

    # --- Windows ---

    def init_window(self, window: Window) -> None:
        known = self.windows.get(window.id)
        if known is not None and known.workspace_id != window.workspace_id:
            # Column positions are per workspace, the old one is meaningless now.
            self._leave_column(window.id)

        self.windows[window.id] = window
        if window.id not in self._window_states:
            output_name = self.get_output_name_for_window(window)
            self._window_states[window.id] = WindowState(output_name=output_name, is_fullscreen=False)
            return
        self._window_states[window.id].is_new = False
        if self.active_window is not None and self.active_window.id == window.id:
            self.active_window = window

    def get_output_name_for_window(self, window: Window) -> str | None:
        if window.workspace_id is not None:
            ws = self.workspaces.get(window.workspace_id)
            if ws is not None:
                return ws.output_name
        return None

    def get_window_state(self, window_id: int) -> WindowState:
        if window_id not in self._window_states:
            raise KeyError(f"No state for window {window_id} — init_window() was not called")
        return self._window_states[window_id]

    def update_window_output(self, window_id: int, output_name: str) -> None:
        logger.debug(f"state updated for window {window_id}: output={output_name}")
        self.get_window_state(window_id).output_name = output_name

    def update_window_fullscreen(self, window_id: int, *, is_fullscreen: bool) -> None:
        logger.debug(f"state updated for window {window_id}: fullscreen={is_fullscreen}")
        self.get_window_state(window_id).is_fullscreen = is_fullscreen

    def update_window_layout(self, window_id: int, layout: WindowLayout) -> None:
        if window_id in self.windows:
            self.windows[window_id] = self.windows[window_id].model_copy(update={"layout": layout})

    def remove_window(self, window_id: int) -> None:
        self._leave_column(window_id)
        self._window_states.pop(window_id, None)
        self.windows.pop(window_id, None)

    def set_scrolling_position(self, wid: int, new_pos: tuple[int, int] | None) -> None:
        if new_pos is None:
            self._window_scrolling_positions.pop(wid, None)
        else:
            self._window_scrolling_positions[wid] = new_pos

    def update_windows(self, e: WindowsChanged | WindowOpenedOrChanged | WindowClosed) -> None:
        if isinstance(e, WindowsChanged):
            # The event carries the complete window list, anything missing was closed.
            for wid in self.windows.keys() - {win.id for win in e.windows}:
                self.remove_window(wid)
            for win in e.windows:
                self.init_window(win)
                self.get_window_state(win.id).is_fullscreen = bool(self.fills_output(win.id, win.layout))
            self._init_column_stacks(e.windows)
            self.set_active_window(next((win.id for win in e.windows if win.is_focused), None))
        elif isinstance(e, WindowOpenedOrChanged):
            self.init_window(e.window)
        else:
            self.remove_window(e.id)

    def get_window(self, window_id: int) -> Window:
        return self.windows[window_id]

    def get_output(self, output_name: str | None) -> Output | None:
        if output_name is None:
            return None
        return next((o for o in self.outputs if o.name == output_name), None)

    def get_window_output(self, window_id: int) -> Output | None:
        """Output of a window; falls back to the active output for the focused window."""
        output = self.get_output(self.get_window_state(window_id).output_name)
        if output is None and self.active_window is not None and self.active_window.id == window_id:
            output = self.get_output(self.active_output_name)
        return output

    def fills_output(self, window_id: int, layout: WindowLayout) -> bool | None:
        """Whether the window is as large as its output. None if the output size is unknown.

        niri's IPC has no fullscreen flag, so size is the only available signal.
        """
        output = self.get_window_output(window_id)
        if output is None or output.logical is None:
            return None
        return layout.window_size == (output.logical.width, output.logical.height)

    # --- Workspaces ---

    def update_workspaces(self, workspaces: list[Workspace]) -> None:
        self.workspaces = {ws.id: ws for ws in workspaces}
        for ws in workspaces:
            self.set_workspace_active_window(ws.id, ws.active_window_id)
        for gone in self._active_windows.keys() - self.workspaces.keys():
            del self._active_windows[gone]
            self._previous_active_windows.pop(gone, None)

        # A workspace can move to another output without any event for its windows.
        for window in self.windows.values():
            output_name = self.get_output_name_for_window(window)
            if output_name is not None:
                self.get_window_state(window.id).output_name = output_name

        focused = next((ws for ws in workspaces if ws.is_focused), None)
        self.focused_workspace_id = None if focused is None else focused.id
        if focused is not None and focused.output_name is not None:
            self.active_output_name = focused.output_name

    def set_workspace_active_window(self, workspace_id: int, window_id: int | None) -> None:
        current = self._active_windows.get(workspace_id)
        if window_id != current:
            self._previous_active_windows[workspace_id] = current
            self._active_windows[workspace_id] = window_id

    def is_active_on_workspace(self, window: Window) -> bool:
        return window.workspace_id is not None and self._active_windows.get(window.workspace_id) == window.id

    def get_previous_active_window(self, window: Window) -> Window | None:
        """The window that was active on the workspace before this one became active."""
        if window.workspace_id is None or not self.is_active_on_workspace(window):
            return None
        previous_id = self._previous_active_windows.get(window.workspace_id)
        return None if previous_id is None else self.windows.get(previous_id)

    # --- Column tracking ---

    def process_position_changes(self, changes: list[tuple[int, WindowLayout]]) -> list[ColumnChange]:
        """Update scrolling positions and detect column membership changes.

        Returns a ColumnChange for each stacked window that changed columns.
        Also handles dissolution (unmarking) of columns that drop below 2 members.
        """
        changed_wids = {wid for wid, _ in changes}
        old_positions = {wid: self._window_scrolling_positions.get(wid) for wid in changed_wids}
        old_column_members = self._snapshot_columns(changed_wids, old_positions)

        for wid, layout in changes:
            self.update_window_layout(wid, layout)
            self.set_scrolling_position(wid, layout.pos_in_scrolling_layout)

        results = self._detect_column_changes(changed_wids, old_positions, old_column_members)
        self._unmark_single_columns()
        return results

    def _snapshot_columns(
        self, changed_wids: set[int], old_positions: dict[int, tuple[int, int] | None],
    ) -> dict[tuple[int, int], list[int]]:
        """Snapshot column compositions before positions are updated."""
        columns: dict[tuple[int, int], list[int]] = {}
        for wid in changed_wids:
            if wid not in self.windows:
                continue
            old_pos = old_positions.get(wid)
            ws_id = self.windows[wid].workspace_id
            if old_pos is not None and ws_id is not None:
                key = (ws_id, old_pos[0])
                if key not in columns:
                    columns[key] = self._find_column_members(*key)
        return columns

    def _detect_column_changes(
        self,
        changed_wids: set[int],
        old_positions: dict[int, tuple[int, int] | None],
        old_column_members: dict[tuple[int, int], list[int]],
    ) -> list[ColumnChange]:
        """Classify each stacked window that changed columns as departed or stack-moved."""
        results: list[ColumnChange] = []
        for wid in changed_wids:
            if wid not in self.windows or not self.get_window_state(wid).is_in_column_stack:
                continue

            old_pos = old_positions.get(wid)
            new_pos = self._window_scrolling_positions.get(wid)
            if old_pos is None or (new_pos is not None and new_pos[0] == old_pos[0]):
                continue

            ws_id = self.windows[wid].workspace_id
            if ws_id is None:
                continue
            former_members = old_column_members.get((ws_id, old_pos[0]), [])
            former_neighbors = [mid for mid in former_members if mid != wid]
            if not former_neighbors:
                continue

            if new_pos is not None:
                new_column = set(self._find_column_members(ws_id, new_pos[0]))
                if any(mid in new_column for mid in former_neighbors):
                    results.append(ColumnChange(ColumnChangeKind.STACK_MOVED, wid))
                    continue

            self._record_departure(wid, former_members, former_neighbors)
            results.append(ColumnChange(ColumnChangeKind.DEPARTED, wid, former_neighbors))

        return results

    def _record_departure(self, wid: int, former_members: list[int], former_neighbors: list[int]) -> None:
        """Update state for a window that left its column stack."""
        ws = self.get_window_state(wid)
        ws.previous_column_members = former_neighbors
        ws.previous_column_position = former_members.index(wid)
        ws.is_in_column_stack = False

    def _leave_column(self, wid: int) -> None:
        """Forget a window's position without reporting a departure (closed or changed workspace)."""
        self.set_scrolling_position(wid, None)
        if wid in self._window_states:
            self._window_states[wid].is_in_column_stack = False
        self._unmark_single_columns()

    def _unmark_single_columns(self) -> None:
        for members in self._columns().values():
            if len(members) == 1:
                self.get_window_state(members[0]).is_in_column_stack = False

    def mark_column_stack(self, column_members: list[int]) -> None:
        """Mark all windows in a column as being in a stack."""
        for wid in column_members:
            self.get_window_state(wid).is_in_column_stack = True

    def find_new_stack(self) -> tuple[int, list[int]] | None:
        """Find a column stack that is not marked yet. Returns (col_x, member_ids) or None.

        niri reports shifted columns before it reports a closed window, and new windows before
        shifted columns. In between, two windows can share a position; such columns are skipped.
        """
        for (_ws_id, col_x), members in self._columns().items():
            rows = [self._window_scrolling_positions[wid][1] for wid in members]
            if len(members) < 2 or rows != list(range(1, len(members) + 1)):
                continue
            if any(not self.get_window_state(wid).is_in_column_stack for wid in members):
                return col_x, members
        return None

    def _init_column_stacks(self, windows: list[Window]) -> None:
        """Initialize scrolling positions and column stacks from a full window list.

        Called when WindowsChanged delivers the initial (or refreshed) state.
        Floating/fullscreen windows have pos_in_scrolling_layout=None and are skipped.
        """
        for window in windows:
            self.set_scrolling_position(window.id, window.layout.pos_in_scrolling_layout)

        for members in self._columns().values():
            if len(members) >= 2:
                self.mark_column_stack(members)

    def _columns(self) -> dict[tuple[int, int], list[int]]:
        """All columns as (workspace_id, col_x) -> window IDs sorted by row."""
        columns: dict[tuple[int, int], list[int]] = {}
        for wid, (col_x, _row) in sorted(self._window_scrolling_positions.items(), key=lambda item: item[1]):
            ws_id = self.windows[wid].workspace_id if wid in self.windows else None
            if ws_id is not None:
                columns.setdefault((ws_id, col_x), []).append(wid)
        return columns

    def get_column(self, window_id: int) -> tuple[tuple[int, int], list[int]] | None:
        """The window's column as ((workspace_id, col_x), window IDs sorted by row). None if it is not tiled."""
        return next(((key, members) for key, members in self._columns().items() if window_id in members), None)

    def _find_column_members(self, workspace_id: int, col_x: int) -> list[int]:
        return self._columns().get((workspace_id, col_x), [])
