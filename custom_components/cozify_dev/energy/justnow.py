"""When to ask "what just turned on?": a clearly visible load that is on right now and that nobody has named.

The learning sees loads as steps in the house power (statement.running_loads gives the unrecognised ones that are on). Here is
the rule for when such a load is worth ONE question to the phone: at least about 300 W, steady for about a minute, one load
(not several on different phases), not a kind that is being watched without a name, never at night, at most two a day and one
an hour, never the same kind of load twice in a week, and not while many events are already being watched. Memory only; what
was asked is kept in a short note so a restart does not forget it."""
from __future__ import annotations

from typing import Any

MIN_W = 300.0                  # a smaller load says nothing
STEADY_S = 60.0                # on for this long and within STEADY_SHARE of its power at the start
STEADY_SHARE = 0.25
PER_DAY, PER_HOUR = 2, 1
SAME_KIND_DAYS = 7
WATCHED_MAX = 10               # not while the home has more than this many events watched without a name
BUCKET_W = 250.0


def kind_of(load: dict) -> str:
    """The kind of load by phases and power rounded to 250 W: the same kind is not asked about twice in a week."""
    return f"{len(load.get('on') or [0])}:{int(round(load['power_w'] / BUCKET_W) * BUCKET_W)}"


class JustOn:
    def __init__(self, sent: list | None = None) -> None:
        self.sent: list[list] = [list(x) for x in (sent or [])]          # [time, kind]
        self._seen: dict[str, list[float]] = {}                           # load id -> [time its power was last reset, that power]
        self._asked: set[str] = set()

    def dump(self) -> list[list]:
        return self.sent

    def check(self, now: float, loads: list[dict], *, quiet: bool, watched: int) -> dict | None:
        """The load to ask about now, or None. Called with every reading, so it only reads memory."""
        ids = {l["id"] for l in loads}
        self._seen = {k: v for k, v in self._seen.items() if k in ids}
        self._asked &= ids
        self.sent = [s for s in self.sent if now - s[0] < SAME_KIND_DAYS * 86400.0]
        found = None
        for load in loads:
            seen = self._seen.get(load["id"])
            if seen is None or abs(load["power_w"] - seen[1]) > STEADY_SHARE * max(seen[1], 1.0):
                self._seen[load["id"]] = [now, float(load["power_w"])]
                continue
            if (found is None and load["id"] not in self._asked and not load.get("unclear") and load["power_w"] >= MIN_W
                    and now - seen[0] >= STEADY_S and load.get("age_s", 0) >= STEADY_S):
                found = load
        if found is None or quiet or watched > WATCHED_MAX:
            return None
        if sum(1 for s in self.sent if now - s[0] < 86400.0) >= PER_DAY or any(now - s[0] < 3600.0 for s in self.sent):
            return None
        self._asked.add(found["id"])
        kind = kind_of(found)
        if any(s[1] == kind for s in self.sent):
            return None
        self.sent.append([now, kind])
        return found


def best_names(library, estimates: list, load: dict, top: int = 3) -> list[str]:
    """Up to `top` names that fit the load best, from the signatures the learning already has (a name once)."""
    from .nilm.signatures import Cycle

    mine = [ev for ev, _sig, _score in estimates if any(abs(float(ev.ts) - s["ts"]) < 1.0 for s in load["steps"])]
    if not mine:
        return []
    dp, dq = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    for ev in mine:
        for i in range(3):
            dp[i] += ev.dp[i]
            dq[i] += ev.dq[i] if len(ev.dq) > i else 0.0
    names: list[str] = []
    for sig, value in library.match(Cycle(load["since"], None, dp, dq, 0.0), top + 3):
        if value >= 0.3 and sig.name and sig.name not in names:
            names.append(sig.name)
    return names[:top]
