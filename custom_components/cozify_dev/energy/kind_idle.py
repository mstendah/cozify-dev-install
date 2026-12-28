"""A guess of a kind of device that the home's own device of that kind says did nothing.

The starter library guesses what an unnamed event could be ("heat pump compressor"). When the home has its own air
heat pump units and they were switched off the whole time the event ran, that guess cannot be right, so it is not
shown. Only the guess shown changes: no stored name, event or signature is touched, and when nothing is known (no
unit, no record of that time) the guess stays.
"""
from __future__ import annotations

from collections.abc import Sequence

UNIT_MODES = {"cool", "dry", "fan_only", "heat_cool"}   # a unit that can also cool is an air unit; a panel heater is not
IDLE_KINDS = {"air_heat_pump"}
PAD_S = 600.0                   # a compressor runs on a little after the unit's state changes, and starts a little before
KEEP_S = 60 * 86400


def is_unit(attributes) -> bool:
    """Whether a climate entity is an air heat pump or air-conditioning unit (it lists a cooling-type mode)."""
    return bool(UNIT_MODES & {str(m).lower() for m in (attributes or {}).get("hvac_modes") or []})


def is_active(state) -> bool:
    """Anything but "off" may mean the unit was running (unavailable or unknown is not known to be idle)."""
    return str(state).lower() != "off"


def active_spans(points: Sequence[tuple[float, str]], end: float) -> tuple[list[list[float]], float | None]:
    """The spans a unit was not off, from its recorded states (ts, state); and when the last one is still open."""
    spans: list[list[float]] = []
    since: float | None = None
    for ts, state in points:
        if is_active(state) and since is None:
            since = ts
        elif not is_active(state) and since is not None:
            spans.append([since, ts])
            since = None
    return spans, since


class IdleWatch:
    """When the home's air units were not off. Memory only; `dump` and `load` keep it between restarts."""

    def __init__(self) -> None:
        self.ids: set[str] = set()
        self.since: float | None = None         # from when it is known
        self.spans: list[list[float]] = []
        self.open: dict[str, float] = {}        # unit -> when its present active stretch began
        self.dirty = False

    def load(self, data) -> None:
        data = data if isinstance(data, dict) else {}
        self.since = float(data["since"]) if data.get("since") is not None else None
        self.spans = [[float(a), float(b)] for a, b in data.get("spans") or []]
        self.open = {str(k): float(v) for k, v in (data.get("open") or {}).items()}

    def dump(self) -> dict:
        return {"since": self.since, "spans": [list(s) for s in list(self.spans)], "open": dict(self.open)}

    def seed(self, since: float, end: float, series: dict[str, Sequence[tuple[float, str]]]) -> None:
        """Take what the recorder knows from `since` on; what was kept before stays."""
        series = {k: v for k, v in series.items() if v}      # a unit the recorder knows nothing of says nothing
        self.ids |= set(series)
        kept = [s for s in self.spans if s[1] < since]
        known = self.since if self.since is not None and self.since < since else since
        got: list[list[float]] = []
        self.open = {}
        for eid, points in series.items():
            spans, still = active_spans(points, end)
            got += spans
            if still is not None:
                self.open[eid] = still
        self.spans = sorted(kept + got)
        self.since, self.dirty = known, True

    def update(self, eid: str, state, ts: float) -> None:
        """A unit changed state (memory only: called on the event loop)."""
        self.ids.add(eid)
        if self.since is None:
            self.since = ts
        if is_active(state):
            self.open.setdefault(eid, ts)
        elif eid in self.open:
            self.spans.append([self.open.pop(eid), ts])
            self.spans = [s for s in self.spans if s[1] > ts - KEEP_S]
        self.dirty = True

    def idle(self, start: float, end: float) -> bool | None:
        """True: the units were off throughout. False: one may have been on. None: not known."""
        if not self.ids or self.since is None or start < self.since:
            return None
        if any(a <= end + PAD_S for a in self.open.values()):
            return False
        return not any(a <= end + PAD_S and b >= start - PAD_S for a, b in list(self.spans))
