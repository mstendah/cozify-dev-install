"""A forgotten appliance: something that has been on far longer than it ever is.

Pure rules, no AI. An appliance is watched when its kind is one that costs money or can be a risk when forgotten (a
sauna, an oven or hob, laundry, heating). It is "on far too long" when its current run is longer than three times the
longest 95th-percentile of its own earlier runs and also longer than a floor for its kind. Heating is only judged against
its own history (it often runs for days), the others also against the floor alone when nothing is known yet.
"""
from __future__ import annotations

FLOOR_H = {"sauna": 5.0, "kitchen": 2.5, "laundry": 4.0, "heating": 12.0}    # never a warning before this, whatever the history
NO_HISTORY_K = 1.5                      # with too little history the floor times this
MIN_RUNS = 5                            # runs needed to know what is usual
K = 3.0                                 # far longer than usual: this many times the 95th percentile
HISTORY_DAYS = 60
MIN_RUN_S = 300.0                       # a run shorter than this says nothing about how long it is on


def usual_hours(durations_s: list[float]) -> float | None:
    """The 95th percentile of the earlier runs in hours; None with too few of them."""
    vals = sorted(d for d in durations_s if d >= MIN_RUN_S)
    if len(vals) < MIN_RUNS:
        return None
    return vals[min(len(vals) - 1, int(0.95 * len(vals)))] / 3600.0


def limit_hours(kind: str, usual: float | None) -> float | None:
    """How long it may be on before it is worth a message; None for a kind that is not watched."""
    floor = FLOOR_H.get(kind)
    if floor is None:
        return None
    if usual is None:
        return None if kind == "heating" else floor * NO_HISTORY_K
    return max(floor, K * usual)


def check(kind: str, on_s: float, usual: float | None) -> dict | None:
    """{"hours", "usual", "limit"} when it has been on far too long, else None."""
    lim = limit_hours(kind, usual)
    if lim is None or on_s / 3600.0 < lim:
        return None
    return {"hours": on_s / 3600.0, "usual": usual, "limit": lim}


def hours_text(h: float) -> str:
    return f"{h:.0f}" if h >= 10 else f"{h:.1f}".rstrip("0").rstrip(".")


USUAL = {"en": " (it usually runs about {h} hours at most)", "sv": " (den brukar vara på högst ungefär {h} timmar)",
         "fi": " (se on yleensä päällä korkeintaan noin {h} tuntia)"}
NONE = {"en": "", "sv": "", "fi": ""}


def placeholders(language: str, name: str, got: dict) -> dict[str, str]:
    usual = got.get("usual")
    text = USUAL.get(language, USUAL["en"]).format(h=hours_text(usual)) if usual else NONE.get(language, "")
    return {"name": name, "hours": hours_text(got["hours"]), "usual": text}
