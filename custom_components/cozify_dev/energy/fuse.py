"""A phase close to the main fuse: told while there is still time to switch something off.

Pure rules on the readings that already arrive (power per phase, about every 10 s) and the main fuse size that a Cozify
HAN reports. A phase counts as near the limit when its current (power divided by the supply voltage) stays at or above
NEAR of the fuse for HOLD_S in a row; one short peak (a kettle starting) says nothing. After a warning the phase must stay
under CLEAR of the fuse for CLEAR_S before it can warn again, and never twice within COOLDOWN_S.
"""
from __future__ import annotations

VOLTS = 230.0
NEAR = 0.9
CLEAR = 0.8
HOLD_S = 120.0
CLEAR_S = 60.0
COOLDOWN_S = 30 * 60.0
PHASES = ("L1", "L2", "L3")


class FuseWatch:
    def __init__(self) -> None:
        self._since: list[float | None] = [None, None, None]
        self._low_since: float | None = None
        self.active = False
        self._last_warn = -1e12
        self.worst = (0, 0.0)          # (phase index, amps) of the latest reading

    def update(self, ts: float, phases_w: list[float], fuse_a: float | None) -> dict | None:
        """Returns {"phase", "amps", "fuse", "minutes"} when a warning is due; None otherwise. `self.active` says whether a
        warning is standing (cleared when the phases have been well under the limit for a while)."""
        if not fuse_a or fuse_a <= 0:
            self._since = [None, None, None]
            return None
        amps = [abs(w) / VOLTS for w in (phases_w + [0.0, 0.0, 0.0])[:3]]
        i = max(range(3), key=lambda k: amps[k])
        self.worst = (i, amps[i])
        for k in range(3):
            if amps[k] >= NEAR * fuse_a:
                if self._since[k] is None:
                    self._since[k] = ts
            else:
                self._since[k] = None
        if self.active:
            if max(amps) < CLEAR * fuse_a:
                self._low_since = self._low_since if self._low_since is not None else ts
                if ts - self._low_since >= CLEAR_S:
                    self.active, self._low_since = False, None
            else:
                self._low_since = None
        for k in range(3):
            start = self._since[k]
            if start is not None and ts - start >= HOLD_S and ts - self._last_warn >= COOLDOWN_S and not self.active:
                self._last_warn, self.active, self._low_since = ts, True, None
                return {"phase": PHASES[k], "amps": round(amps[k]), "fuse": round(fuse_a), "minutes": max(1, round((ts - start) / 60))}
        return None
