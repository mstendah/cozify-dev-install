"""Consumption, price and cost per quarter of an hour, kept by the integration itself.

One row per meter and quarter (the quarter's start in epoch seconds): kWh, the energy price per kWh as the
HAN gave it (VAT included), the total price per kWh used (margin, transfer and tax added), the cost, the currency
and where the row came from ("live": counted while running, "gap": counted over a longer break, "hour": made
from hourly statistics, "import": other imported data). Prices are in the minor unit (c/kWh), the cost in the
main unit (EUR). A row without a price keeps its kWh and has no cost: nothing is guessed.

`Ledger` is the in-memory copy a meter works with (all of the last years: about 35,000 rows a year); `QuarterStore`
is the SQLite file under .storage that keeps it. All database work runs in the executor, in batches. No Home
Assistant imports: the times are epoch seconds and the time zone is passed in.
"""
from __future__ import annotations

import sqlite3
import threading
from collections import namedtuple
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path

QUARTER = 900
LIVE_GAP_S = 3600               # a step over a longer break than this is marked "gap"
MAX_SPREAD_S = 48 * 3600        # a step over a longer break than this is put in the quarter it was seen in
MAX_STEP_KWH = 100.0            # the same limit as CostMeter: a larger jump is a meter change, not consumption
LOAD_DAYS = 800                 # how far back a meter keeps its rows in memory
MISSING_OK = 4                  # quarters that may be missing inside a period before it counts as partial
KEEP_BACKUPS = 30               # a year imported month by month can be undone month by month, and then some

# kwh, energy price, total price, cost, currency, source
KWH, ENERGY, TOTAL, COST, CUR, SRC = range(6)

Totals = namedtuple("Totals", "kwh cost complete first partial since n late holes")


def quarter_start(ts: float) -> int:
    return int(ts // QUARTER) * QUARTER


def day_bounds(day: date, tz: tzinfo) -> tuple[int, int]:
    """Local midnight to local midnight in epoch seconds: 92 or 100 quarters on the days the clock changes."""
    nxt = day + timedelta(days=1)
    return (int(datetime(day.year, day.month, day.day, tzinfo=tz).timestamp()),
            int(datetime(nxt.year, nxt.month, nxt.day, tzinfo=tz).timestamp()))


def day_of(ts: float, tz: tzinfo) -> date:
    return datetime.fromtimestamp(ts, tz).date()


def merge_rows(old: list | None, new: list) -> list:
    """Two parts of the same quarter into one. Costs add only when both have one, in the same currency."""
    if old is None or old[KWH] <= 0:
        return list(new)
    if new[KWH] <= 0:
        return list(old)
    kwh = old[KWH] + new[KWH]
    same = old[CUR] == new[CUR]
    cost = old[COST] + new[COST] if same and old[COST] is not None and new[COST] is not None else None
    energy = old[ENERGY] if old[ENERGY] is not None else new[ENERGY]
    total = round(cost * 100.0 / kwh, 6) if cost is not None else None
    return [kwh, energy, total, cost, old[CUR] if same else new[CUR],
            "live" if old[SRC] == new[SRC] == "live" else "gap"]


class Ledger:
    """The quarters of one meter, with the sums the sensors and the bars need."""

    def __init__(self, tz: tzinfo) -> None:
        self.tz = tz
        self.rows: dict[int, list] = {}
        self.last_kwh: float | None = None
        self.last_ts: float | None = None
        self.loaded = False
        self.dirty: set[int] = set()
        self.state_dirty = False
        self._days: dict[str, dict] = {}
        self._first: int | None = None
        self.version = 0            # counts every change of the rows: what a sum was made from is still good while it is the same

    # --- loading and saving -------------------------------------------------
    def set_loaded(self, rows: dict[int, list], last_kwh: float | None, last_ts: float | None) -> None:
        self.rows = {int(q): list(r) for q, r in rows.items()}
        self.last_kwh, self.last_ts = last_kwh, last_ts
        self._days.clear()
        self._first = min(self.rows) if self.rows else None
        self.loaded = True
        self.version += 1

    def take_dirty(self) -> tuple[list[tuple[int, list]], tuple | None]:
        rows = [(q, list(self.rows[q])) for q in sorted(self.dirty) if q in self.rows]
        state = (self.last_kwh, self.last_ts) if self.state_dirty else None
        self.dirty, self.state_dirty = set(), False
        return rows, state

    def put_back(self, rows: list[tuple[int, list]], state) -> None:
        """A write that failed: try it again with the next one."""
        self.dirty.update(q for q, _ in rows)
        self.state_dirty = self.state_dirty or state is not None

    # --- changing rows ----------------------------------------------------------
    def _touch(self, q: int) -> None:
        self.version += 1
        self._days.pop(day_of(q, self.tz).isoformat(), None)
        if self._first is None or q < self._first:
            self._first = q

    def add(self, q: int, row: list) -> None:
        self.rows[q] = merge_rows(self.rows.get(q), row)
        self.dirty.add(q)
        self._touch(q)

    def set_row(self, q: int, row: list | None, dirty: bool = False) -> None:
        """Put a row as it is (an import or a restore), or take it away."""
        if row is None:
            self.rows.pop(q, None)
        else:
            self.rows[q] = list(row)
        if dirty:
            self.dirty.add(q)
        self._touch(q)
        self._first = min(self.rows) if self.rows else None

    def set_rows(self, rows: dict[int, list | None], dirty: bool = False) -> None:
        """Put many rows as they are (an import or a restore), or take them away (None), in one go: the first quarter is
        found once and only the days that were touched are forgotten. (One at a time it was a scan of every row per
        row: seconds for a month's import.)"""
        if not rows:
            return
        self.version += 1
        removed = False
        for q, row in rows.items():
            if row is None:
                removed = self.rows.pop(q, None) is not None or removed
            else:
                self.rows[q] = list(row)
            if dirty:
                self.dirty.add(q)
        for key in {day_of(q, self.tz).isoformat() for q in rows}:
            self._days.pop(key, None)
        if removed or self._first is None:
            self._first = min(self.rows) if self.rows else None
        else:
            lowest = min(q for q, row in rows.items() if row is not None) if any(r is not None for r in rows.values()) else None
            if lowest is not None and (self._first is None or lowest < self._first):
                self._first = lowest

    def live(self, ts: float, meter_kwh: float | None, price_fn, cur: str) -> None:
        """A reading of the meter's import counter: what it grew by since the last one is put in the quarters
        in between, split by time, each at the price of its own quarter (price_fn(quarter) -> (energy, total) or None).
        A reading that goes back is a glitch and is ignored; far back, it is a new meter."""
        if meter_kwh is None:
            return
        if self.last_kwh is None:
            self.last_kwh, self.last_ts, self.state_dirty = meter_kwh, ts, True
            return
        step = meter_kwh - self.last_kwh
        if 0 < step <= MAX_STEP_KWH:
            self._allocate(self.last_ts, ts, step, price_fn, cur)
        if meter_kwh >= self.last_kwh or self.last_kwh - meter_kwh > MAX_STEP_KWH:
            self.last_kwh = meter_kwh
        self.last_ts, self.state_dirty = ts, True

    def _allocate(self, t0, t1, kwh, price_fn, cur) -> None:
        if t0 is None or t1 <= t0 or t1 - t0 > MAX_SPREAD_S:
            spans, src = [(quarter_start(t1), kwh)], "live"
        else:
            spans, total, q = [], t1 - t0, quarter_start(t0)
            while q < t1:
                lo, hi = max(q, t0), min(q + QUARTER, t1)
                if hi > lo:
                    spans.append((q, kwh * (hi - lo) / total))
                q += QUARTER
            src = "live" if total <= LIVE_GAP_S else "gap"
        for q, part in spans:
            price = price_fn(q)
            energy, total = price if price else (None, None)
            self.add(q, [part, energy, total, None if total is None else part * total / 100.0, cur, src])

    # --- sums -----------------------------------------------------------------
    @property
    def first(self) -> int | None:
        return self._first

    def first_date(self) -> date | None:
        return None if self._first is None else day_of(self._first, self.tz)

    def _day(self, day: date) -> dict:
        key = day.isoformat()
        got = self._days.get(key)
        if got is None:
            lo, hi = day_bounds(day, self.tz)
            got = {"kwh": 0.0, "cost": {}, "priced": {}, "unpriced": 0.0, "n": 0, "price": 0.0, "price_n": 0}
            for q in range(lo, hi, QUARTER):
                r = self.rows.get(q)
                if r is None:
                    continue
                got["n"] += 1
                got["kwh"] += r[KWH]
                if r[TOTAL] is not None:
                    got["price"] += r[TOTAL]
                    got["price_n"] += 1
                if r[COST] is None:
                    if r[KWH] > 0:
                        got["unpriced"] += r[KWH]
                else:
                    got["cost"][r[CUR]] = got["cost"].get(r[CUR], 0.0) + r[COST]
                    got["priced"][r[CUR]] = got["priced"].get(r[CUR], 0.0) + r[KWH]
            self._days[key] = got
        return got

    def span(self, first_day: date, last_day: date, cur: str) -> tuple[float, float, bool, int]:
        """kWh, cost in this currency, whether every kWh has a cost in it, and the quarters, from day to day."""
        kwh = cost = foreign = unpriced = 0.0
        n, day = 0, first_day
        while day <= last_day:
            a = self._day(day)
            if a["n"]:
                n += a["n"]
                kwh += a["kwh"]
                cost += a["cost"].get(cur, 0.0)
                foreign += sum(v for c, v in a["priced"].items() if c != cur)
                unpriced += a["unpriced"]
            day += timedelta(days=1)
        return kwh, cost, unpriced <= 1e-9 and foreign <= 1e-9, n

    def _holes(self, lo: int, hi: int, n: int) -> bool:
        """Whether quarters are missing from the stretch [lo, hi) after the first stored one (more than a few: a
        short break in the readings is normal, a month imported without its middle is not). `n` is how many are there."""
        if self._first is None:
            return False
        begin = max(lo, self._first)
        return hi > begin and (hi - begin) // QUARTER - n > MISSING_OK

    def _means(self, first_day: date, last_day: date) -> tuple[float | None, float | None]:
        """The average power (kW) and the average total price (c/kWh), over the quarters that are there, from day to day."""
        kwh = price = 0.0
        n = price_n = 0
        day = first_day
        while day <= last_day:
            a = self._day(day)
            n, kwh, price, price_n = n + a["n"], kwh + a["kwh"], price + a["price"], price_n + a["price_n"]
            day += timedelta(days=1)
        return (round(kwh * 4.0 / n, 4) if n else None), (round(price / price_n, 4) if price_n else None)

    def series(self, now_ts: float, hours: int, cur: str) -> dict:
        """One row per quarter of the last `hours`: [start (epoch s), average kW, total price c/kWh or None], only the rows
        priced in `cur` (or not priced at all). `covers` says whether the record holds the whole window."""
        hi = quarter_start(now_ts) + QUARTER
        lo = hi - hours * 4 * QUARTER
        rows, n = [], 0
        for q in range(lo, hi, QUARTER):
            r = self.rows.get(q)
            if r is None:
                continue
            n += 1
            if r[CUR] not in (None, cur):
                continue
            rows.append([q, round(r[KWH] * 4.0, 4), None if r[TOTAL] is None else round(r[TOTAL], 4)])
        covers = self._first is not None and self._first <= lo + QUARTER and not self._holes(lo, hi, n)
        return {"rows": rows, "covers": covers}

    def period_totals(self, kind: str, today: date, cur: str, now_ts: float | None = None) -> Totals:
        """The day, the month or the year up to today. `since` is the day the figures begin (the period's first day,
        or the first stored quarter if that is later: then the period is not whole)."""
        start = today if kind == "day" else today.replace(day=1) if kind == "month" else today.replace(month=1, day=1)
        kwh, cost, complete, n = self.span(start, today, cur)
        first = self.first_date()
        since = max(start, first) if first else start
        # partial: the first stored quarter comes after the period began (compared as times, not dates: a record that
        # began at noon today does not hold today's morning)
        lo, hi = day_bounds(start, self.tz)[0], day_bounds(today, self.tz)[1]
        if now_ts is not None:
            hi = min(hi, quarter_start(now_ts) + QUARTER)
        late, holes = self._first is None or self._first > lo, self._holes(lo, hi, n)
        return Totals(kwh, cost, complete, self._first, late or holes, since.isoformat(), n, late, holes)

    def window_totals(self, now_ts: float, hours: int, cur: str) -> Totals:
        """The last `hours` hours as whole quarters, the one now included (24 h: 96 quarters)."""
        end = quarter_start(now_ts)
        start = end - (hours * 4 - 1) * QUARTER
        kwh = cost = foreign = unpriced = 0.0
        n = 0
        for q in range(start, end + 1, QUARTER):
            r = self.rows.get(q)
            if r is None:
                continue
            n += 1
            kwh += r[KWH]
            if r[COST] is None:
                if r[KWH] > 0:
                    unpriced += r[KWH]
            elif r[CUR] == cur:
                cost += r[COST]
            else:
                foreign += r[KWH]
        complete = unpriced <= 1e-9 and foreign <= 1e-9
        late, holes = self._first is None or self._first > start, self._holes(start, end + QUARTER, n)
        return Totals(kwh, cost, complete, self._first, late or holes,
                      day_of(max(start, self._first or start), self.tz).isoformat(), n, late, holes)

    def bars(self, kind: str, today: date, count: int, cur: str, now_ts: float | None = None) -> list[dict]:
        """The last `count` days, weeks (Monday to Sunday) or months, each with its kWh and cost in this currency.
        The bars are cut at today. `days` lists the days of a bar so the caller can add the fixed fees per day."""
        if kind == "day":
            starts = [today - timedelta(days=i) for i in range(count - 1, -1, -1)]
            ends = list(starts)
        elif kind == "week":
            monday = today - timedelta(days=today.weekday())
            starts = [monday - timedelta(weeks=i) for i in range(count - 1, -1, -1)]
            ends = [min(s + timedelta(days=6), today) for s in starts]
        else:
            first = today.replace(day=1)
            starts = []
            for i in range(count - 1, -1, -1):
                y, m = first.year, first.month - i
                while m < 1:
                    y, m = y - 1, m + 12
                starts.append(date(y, m, 1))
            ends = [min((s.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1), today) for s in starts]
        out = []
        for s, e in zip(starts, ends):
            kwh, cost, complete, n = self.span(s, e, cur)
            lo, hi = day_bounds(s, self.tz)[0], day_bounds(e, self.tz)[1]
            if now_ts is not None:
                hi = min(hi, quarter_start(now_ts) + QUARTER)
            avg_kw, avg_price = self._means(s, e)
            out.append({"avg_kw": avg_kw, "avg_price": avg_price, "start": s.isoformat(), "end": e.isoformat(), "kwh": round(kwh, 4), "cost": round(cost, 5),
                        "complete": complete, "quarters": n,
                        "partial": self._first is None or self._first > lo or self._holes(lo, hi, n)})
        return out


# --- the file ------------------------------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS quarters (
  meter TEXT NOT NULL, start INTEGER NOT NULL, kwh REAL NOT NULL, energy_price REAL, total_price REAL,
  cost REAL, cur TEXT, src TEXT, PRIMARY KEY (meter, start)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS quarter_state (meter TEXT PRIMARY KEY, last_kwh REAL, last_ts REAL);
CREATE TABLE IF NOT EXISTS quarter_backup (
  stamp TEXT NOT NULL, meter TEXT NOT NULL, start INTEGER NOT NULL, existed INTEGER NOT NULL,
  kwh REAL, energy_price REAL, total_price REAL, cost REAL, cur TEXT, src TEXT,
  PRIMARY KEY (stamp, meter, start)
) WITHOUT ROWID;
"""


def _row(r) -> list:
    return [r[0], r[1], r[2], r[3], r[4], r[5]]


class QuarterStore:
    """The SQLite file. Every method blocks: call them from the executor."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._lock = threading.RLock()
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        with self._lock:
            self.db.commit()
            self.db.close()

    def load(self, meter: str, since_ts: float) -> tuple[dict[int, list], float | None, float | None]:
        with self._lock:
            rows = {int(q): _row(r) for q, *r in self.db.execute(
                "SELECT start, kwh, energy_price, total_price, cost, cur, src FROM quarters"
                " WHERE meter=? AND start>=?", (meter, int(since_ts)))}
            st = self.db.execute("SELECT last_kwh, last_ts FROM quarter_state WHERE meter=?", (meter,)).fetchone()
        return rows, (st[0] if st else None), (st[1] if st else None)

    def write(self, meter: str, rows: list[tuple[int, list]], state: tuple | None) -> None:
        with self._lock:
            self.db.executemany("INSERT OR REPLACE INTO quarters VALUES (?,?,?,?,?,?,?,?)",
                                [(meter, q, *r) for q, r in rows])
            if state is not None:
                self.db.execute("INSERT OR REPLACE INTO quarter_state VALUES (?,?,?)", (meter, state[0], state[1]))
            self.db.commit()

    def existing(self, meter: str, lo: int, hi: int) -> dict[int, list]:
        with self._lock:
            return {int(q): _row(r) for q, *r in self.db.execute(
                "SELECT start, kwh, energy_price, total_price, cost, cur, src FROM quarters"
                " WHERE meter=? AND start>=? AND start<?", (meter, lo, hi))}

    def delete_meter(self, meter: str) -> None:
        with self._lock:
            for table in ("quarters", "quarter_state", "quarter_backup"):
                self.db.execute(f"DELETE FROM {table} WHERE meter=?", (meter,))
            self.db.commit()

    # --- imports: a backup first, so that they can be put back ------------------------------------------------
    def apply_import(self, meter: str, stamp: str, rows: dict[int, list], overwrite: bool) -> dict[int, list]:
        """Write imported rows, all at once. A stored live quarter is kept unless `overwrite`. Returns the rows
        that were written. The rows they replaced (or the fact that there were none) are saved under `stamp`."""
        written: dict[int, list] = {}
        with self._lock:
            try:
                for q, row in rows.items():
                    had = self.db.execute("SELECT kwh, energy_price, total_price, cost, cur, src FROM quarters"
                                          " WHERE meter=? AND start=?", (meter, q)).fetchone()
                    if had is not None and had[5] == "live" and not overwrite:
                        continue
                    self.db.execute("INSERT OR REPLACE INTO quarter_backup VALUES (?,?,?,?,?,?,?,?,?,?)",
                                    (stamp, meter, q, 1 if had else 0, *(had if had else (None,) * 6)))
                    self.db.execute("INSERT OR REPLACE INTO quarters VALUES (?,?,?,?,?,?,?,?)", (meter, q, *row))
                    written[q] = list(row)
                for old in [r[0] for r in self.db.execute(
                        "SELECT DISTINCT stamp FROM quarter_backup WHERE meter=? ORDER BY stamp DESC", (meter,))][KEEP_BACKUPS:]:
                    self.db.execute("DELETE FROM quarter_backup WHERE meter=? AND stamp=?", (meter, old))
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
        return written

    def backups(self, meter: str) -> list[str]:
        with self._lock:
            return [r[0] for r in self.db.execute(
                "SELECT DISTINCT stamp FROM quarter_backup WHERE meter=? ORDER BY stamp DESC", (meter,))]

    def restore(self, meter: str, stamp: str) -> dict[int, list | None]:
        """Put a backup back: the replaced rows as they were, the added ones gone. Returns each quarter's row now."""
        out: dict[int, list | None] = {}
        with self._lock:
            try:
                for q, existed, *r in self.db.execute(
                        "SELECT start, existed, kwh, energy_price, total_price, cost, cur, src FROM quarter_backup"
                        " WHERE meter=? AND stamp=?", (meter, stamp)).fetchall():
                    if existed:
                        self.db.execute("INSERT OR REPLACE INTO quarters VALUES (?,?,?,?,?,?,?,?)", (meter, q, *r))
                        out[int(q)] = _row(r)
                    else:
                        self.db.execute("DELETE FROM quarters WHERE meter=? AND start=?", (meter, q))
                        out[int(q)] = None
                self.db.execute("DELETE FROM quarter_backup WHERE meter=? AND stamp=?", (meter, stamp))
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
        return out
