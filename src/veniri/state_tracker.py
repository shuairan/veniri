import logging
from collections import defaultdict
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
        self._window_states: dict[int, WindowState] = {}
        self.windows: dict[int, Window] = {}
        self._window_scrolling_positions: dict[int, tuple[int, int] | None] = {}
        self._column_index: dict[tuple[int, int], set[int]] = defaultdict(set)

    # --- High-level tracking (called from EventProcessor) ---

    def track_focused_window(self, window: Window | None, output_name: str) -> int | None:
        """Update active window and output name after a focus change."""
        self.active_window = window
        self.active_output_name = output_name
        if window is not None:
            self.update_window_output(window.id, output_name)
            return window.id
        return None

    def track_focused_output(self, output_name: str) -> str:
        """Update active output name after a workspace activation."""
        self.active_output_name = output_name
        return output_name

    # -- Window storage and state

    def init_window(self, window: Window):
        self.windows[window.id] = window
        if window.id not in self._window_states:
            output_name = self.get_output_name_for_window(window)
            self._window_states[window.id] = WindowState(output_name=output_name, is_fullscreen=False, is_new=True)
        else:
            self._window_states[window.id].is_new = False
            if window.is_focused and self.active_window != window:
                logger.debug("active window changed")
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

    def remove_window(self, window_id: int) -> None:
        self._window_states.pop(window_id, None)
        self.set_scrolling_position(window_id, None)
        self.windows.pop(window_id, None)

    def set_scrolling_position(self, wid: int, new_pos: tuple[int, int] | None) -> None:
        """Update a window's scrolling position and maintain the column index."""
        old_pos = self._window_scrolling_positions.get(wid)
        if old_pos is not None and wid in self.windows:
            ws_id = self.windows[wid].workspace_id
            if ws_id is not None:
                key = (ws_id, old_pos[0])
                self._column_index[key].discard(wid)
                if not self._column_index[key]:
                    del self._column_index[key]

        if new_pos is not None:
            self._window_scrolling_positions[wid] = new_pos
            if wid in self.windows:
                ws_id = self.windows[wid].workspace_id
                if ws_id is not None:
                    self._column_index[(ws_id, new_pos[0])].add(wid)
        else:
            self._window_scrolling_positions.pop(wid, None)

    # --- Windows update ---

    def update_windows(self, e: WindowsChanged | WindowOpenedOrChanged | WindowClosed) -> list[int]:
        if isinstance(e, WindowsChanged):
            for win in e.windows:
                self.init_window(win)
            self._init_column_stacks(e.windows)
            return [win.id for win in e.windows]
        if isinstance(e, WindowOpenedOrChanged):
            self.init_window(e.window)
            return [e.window.id]
        if isinstance(e, WindowClosed):
            self.remove_window(e.id)
            return [e.id]
        logger.error(f"Unknown event type: {type(e).__name__}")
        return []

    def get_window(self, window_id: int) -> Window:
        return self.windows[window_id]

    def get_output(self, output_name: str | None) -> Output | None:
        if output_name is None:
            return None
        return next((o for o in self.outputs if o.name == output_name), None)

    # --- Workspaces update ---

    def update_workspaces(self, workspaces: list[Workspace]) -> list[int]:
        """Update workspace state. On first call, initializes active_output_name from the focused workspace."""
        first_call = len(self.workspaces) == 0
        for ws in workspaces:
            self.workspaces[ws.id] = ws

        if first_call:
            focused = next((ws for ws in workspaces if ws.is_focused), None)
            if focused and focused.output_name:
                self.active_output_name = focused.output_name
                logger.debug(f"Initialized active output from workspaces: {focused.output_name}")

        return [ws.id for ws in workspaces]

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
            self.set_scrolling_position(wid, layout.pos_in_scrolling_layout)

        return self._detect_column_changes(changed_wids, old_positions, old_column_members)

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

            self._record_departure(wid, former_members, former_neighbors, ws_id, old_pos[0])
            results.append(ColumnChange(ColumnChangeKind.DEPARTED, wid, former_neighbors))

        return results

    def _record_departure(
        self, wid: int, former_members: list[int], former_neighbors: list[int], ws_id: int, old_col_x: int,
    ) -> None:
        """Update state for a window that left its column stack."""
        ws = self.get_window_state(wid)
        ws.previous_column_members = former_neighbors
        ws.previous_column_position = former_members.index(wid)
        ws.is_in_column_stack = False

        remaining = self._find_column_members(ws_id, old_col_x)
        if len(remaining) < 2:
            for mid in remaining:
                self.get_window_state(mid).is_in_column_stack = False

    def mark_column_stack(self, column_members: list[int]) -> None:
        """Mark all windows in a column as being in a stack."""
        for wid in column_members:
            self.get_window_state(wid).is_in_column_stack = True

    def find_new_stacks(self, changes: list[tuple[int, WindowLayout]]) -> tuple[int, int, list[int]] | None:
        """Find a newly formed column stack among changed windows.

        Returns (workspace_id, col_x, member_ids) or None.
        """
        checked: set[tuple[int, int]] = set()
        for wid, _ in changes:
            if wid not in self.windows:
                continue
            pos = self._window_scrolling_positions.get(wid)
            ws_id = self.windows[wid].workspace_id
            if pos is not None and ws_id is not None:
                checked.add((ws_id, pos[0]))

        for ws_id, col_x in checked:
            members = self._find_column_members(ws_id, col_x)
            if len(members) >= 2 and any(
                not self.get_window_state(wid).is_in_column_stack for wid in members
            ):
                return ws_id, col_x, members
        return None

    def _init_column_stacks(self, windows: list[Window]) -> None:
        """Initialize scrolling positions and column stacks from a full window list.

        Called when WindowsChanged delivers the initial (or refreshed) state.
        Floating/fullscreen windows have pos_in_scrolling_layout=None and are skipped.
        """
        for window in windows:
            pos = window.layout.pos_in_scrolling_layout
            if pos is not None:
                self.set_scrolling_position(window.id, pos)

        checked: set[tuple[int, int]] = set()
        for wid, pos in self._window_scrolling_positions.items():
            ws_id = self.windows[wid].workspace_id if wid in self.windows else None
            if pos is not None and ws_id is not None:
                checked.add((ws_id, pos[0]))

        for ws_id, col_x in checked:
            members = self._find_column_members(ws_id, col_x)
            if len(members) >= 2:
                logger.debug(f"init: column stack at col={col_x} ws={ws_id} windows={members}")
                self.mark_column_stack(members)

    def _find_column_members(self, workspace_id: int, col_x: int) -> list[int]:
        """Return window IDs in a specific column, sorted by row (col_y)."""
        wids = self._column_index.get((workspace_id, col_x), set())
        members = []
        for wid in wids:
            pos = self._window_scrolling_positions.get(wid)
            if pos is not None:
                members.append((pos[1], wid))
        return [wid for _, wid in sorted(members)]
