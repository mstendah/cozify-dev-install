"""Small local SQLite store. Stays on the Home Assistant machine."""
from __future__ import annotations

import functools
import json
import math
import sqlite3
import threading
import time
from pathlib import Path

from .categories import guess_category
from .signatures import Cycle, active_lines, lines_text

SCHEMA = """
CREATE TABLE IF NOT EXISTS cycles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  start REAL NOT NULL, end REAL,
  dp1 REAL, dp2 REAL, dp3 REAL, dq1 REAL, dq2 REAL, dq3 REAL, rise REAL,
  sig_id TEXT, score REAL, label TEXT, label_src TEXT, status TEXT DEFAULT 'new'
);
CREATE INDEX IF NOT EXISTS ix_cycles_start ON cycles(start);
CREATE TABLE IF NOT EXISTS personal (
  id TEXT PRIMARY KEY, name TEXT, category TEXT, phases INTEGER,
  power_w REAL, power_var REAL, dur_min REAL, dur_max REAL, n INTEGER
);
CREATE TABLE IF NOT EXISTS context (
  ts REAL, entity TEXT, state TEXT
);
CREATE INDEX IF NOT EXISTS ix_context_ts ON context(ts);
CREATE TABLE IF NOT EXISTS assoc (
  bucket TEXT, entity TEXT, n INTEGER, PRIMARY KEY (bucket, entity)
);
CREATE TABLE IF NOT EXISTS daily (
  day TEXT, entity TEXT, wh REAL, cost REAL, PRIMARY KEY (day, entity)
);
CREATE TABLE IF NOT EXISTS usage (
  day TEXT, name TEXT, kwh REAL, cost REAL, PRIMARY KEY (day, name)
);
CREATE TABLE IF NOT EXISTS usage_cur (day TEXT PRIMARY KEY, cur TEXT);
CREATE TABLE IF NOT EXISTS statements (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, kind TEXT, state TEXT, created REAL, at REAL,
  tracked TEXT, power_w REAL, cycle_ids TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS cost_backup_usage (
  stamp TEXT, day TEXT, name TEXT, cost REAL, cur TEXT, had_cur INTEGER, PRIMARY KEY (stamp, day, name)
);
CREATE TABLE IF NOT EXISTS cost_backup_charges (
  stamp TEXT, charger TEXT, start REAL, cost REAL, PRIMARY KEY (stamp, charger, start)
);
CREATE TABLE IF NOT EXISTS rejected (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS watching (id INTEGER PRIMARY KEY, at REAL, n INTEGER, guess TEXT);
CREATE TABLE IF NOT EXISTS synced_rejected (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS teaching_pending (id INTEGER PRIMARY KEY AUTOINCREMENT, op TEXT, a TEXT, b TEXT);
CREATE TABLE IF NOT EXISTS teaching_ops (seq INTEGER PRIMARY KEY AUTOINCREMENT, op TEXT, a TEXT, b TEXT);
CREATE TABLE IF NOT EXISTS teaching_meta (key TEXT PRIMARY KEY, value INTEGER);
CREATE TABLE IF NOT EXISTS series (
  bucket TEXT PRIMARY KEY, entity TEXT, name TEXT, direction TEXT, share REAL, margin REAL, runs INTEGER
);
CREATE TABLE IF NOT EXISTS peaks (entity TEXT PRIMARY KEY, peak REAL);
CREATE TABLE IF NOT EXISTS meter_names (entity TEXT PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS notes (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS wrong (sig_id TEXT, bucket TEXT, PRIMARY KEY (sig_id, bucket));
CREATE TABLE IF NOT EXISTS not_same (device TEXT, appliance TEXT, PRIMARY KEY (device, appliance));
CREATE TABLE IF NOT EXISTS twins (a TEXT, b TEXT, PRIMARY KEY (a, b));
CREATE TABLE IF NOT EXISTS meters (
  entity TEXT PRIMARY KEY, sxx REAL, sxy1 REAL, sxy2 REAL, sxy3 REAL, n INTEGER
);
CREATE TABLE IF NOT EXISTS charges (
  charger TEXT, start REAL, end REAL, kwh REAL, cost REAL, kind TEXT, car TEXT, PRIMARY KEY (charger, start)
);
"""
# `charges` (the car of each charging session, see charging.py) is a table of its own that earlier versions never
# read or write, so the schema version stays: a database saved by this version loads in the earlier one unchanged.

SCHEMA_VERSION = 5          # 2: one personal signature per power level of a named appliance
                            # 3: phase shares relearned from one load at a time
                            # 4: personal signatures remember the shape of the on-step
NAMED_LIVE_S = 900.0        # a name given while the event ran, or this soon after it ended, is a timed one (trust level 2)
PULSE_S = 30.0              # an example this short on fewer phases than the appliance's others is half a pulse
OFF_TOL = 0.4               # an example this far (relative) from the appliance's others of the same phases is doubtful
HALF_LIFE_DAYS = 30.0       # newer examples outweigh older: an example's weight halves in this many days ...
MIN_AGE_WEIGHT = 0.15       # ... down to this
LEVEL3_WEIGHT = 0.6         # a name given later from memory counts this much of a timed one
SAME_MODE_TOL = 0.3         # labelled cycles within this relative power share a signature
CHANGING_TOL = 0.7      # the mean power of a load that changes level may differ this much (natural log) from run to run


def signature_id(name: str) -> str:
    return "p_" + "".join(ch for ch in name.lower() if ch.isalnum())[:32]


def _locked(fn):
    @functools.wraps(fn)
    def wrap(self, *a, **k):
        with self._lock:
            return fn(self, *a, **k)
    return wrap


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._lock = threading.RLock()
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        for col, kind in (("mean_w", "REAL"), ("varied", "INTEGER"), ("named_at", "REAL")):     # a load that changed level: its own mean power
            if col not in {r["name"] for r in self.db.execute("PRAGMA table_info(cycles)")}:
                self.db.execute(f"ALTER TABLE cycles ADD COLUMN {col} {kind}")
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(personal)")}
        for col in ("rise", "q_ratio", "s1", "s2", "s3"):
            if col not in have:
                self.db.execute(f"ALTER TABLE personal ADD COLUMN {col} REAL")
        if "weak" not in have:
            self.db.execute("ALTER TABLE personal ADD COLUMN weak INTEGER DEFAULT 0")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        self.rejudge = 0 < version < 5      # 1.18.0: big automatic names are decided again with the evidence
        if version < SCHEMA_VERSION:
            if version < 3:
                self.db.execute("DELETE FROM meters")
            self.rebuild_personal()        # also fills in the shape from the cycles already named
            self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self.db.commit()

    @_locked
    def close(self) -> None:
        self.db.commit()
        self.db.close()

    # --- cycles -------------------------------------------------------
    @_locked
    def add_cycle(self, c: Cycle, sig_id=None, score=None, label=None, label_src=None, status="new",
                  mean_w: float | None = None, varied: bool = False) -> int:
        cur = self.db.execute(
            "INSERT INTO cycles(start,end,dp1,dp2,dp3,dq1,dq2,dq3,rise,sig_id,score,label,label_src,status,mean_w,varied)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (c.start, c.end, *c.dp, *c.dq, c.rise_s, sig_id, score, label, label_src, status, mean_w, 1 if varied else 0))
        self.db.commit()
        return cur.lastrowid

    @_locked
    def has_cycle_near(self, c: Cycle, tol: float = 30.0) -> bool:
        """True if this event is stored already: one starting within `tol` seconds on a phase it shares. An event on other
        phases at the same time is something else (an oven that pulses on L1 while the hob is used on L2 and L3), and so
        is a steady one next to a load that changed level."""
        for r in self.db.execute("SELECT dp1, dp2, dp3, mean_w FROM cycles WHERE start BETWEEN ? AND ?",
                                 (c.start - tol, c.start + tol)):
            if active_lines([r["dp1"], r["dp2"], r["dp3"]]) & c.lines and (not c.changing or r["mean_w"]):
                return True
        return False

    @_locked
    def get_cycle(self, cid: int) -> tuple[Cycle, sqlite3.Row] | None:
        r = self.db.execute("SELECT * FROM cycles WHERE id=?", (cid,)).fetchone()
        if not r:
            return None
        return Cycle(r["start"], r["end"], [r["dp1"], r["dp2"], r["dp3"]],
                     [r["dq1"], r["dq2"], r["dq3"]], r["rise"] or 0.0, bool(r["mean_w"])), r

    EXPORT_COLS = ("id", "start", "end", "dp1", "dp2", "dp3", "dq1", "dq2", "dq3", "rise",
                   "sig_id", "score", "label", "label_src", "status")

    @_locked
    def export_cycles(self, since: float = 0.0, offset: int = 0, limit: int = 500) -> tuple[int, list[list]]:
        """(total, rows) of the finished cycles since a time, oldest first, for training outside the Pi."""
        total = self.db.execute("SELECT COUNT(*) FROM cycles WHERE end IS NOT NULL AND start>=?",
                                (since,)).fetchone()[0]
        rows = self.db.execute(
            f"SELECT {', '.join(self.EXPORT_COLS)} FROM cycles WHERE end IS NOT NULL AND start>=?"
            " ORDER BY start, id LIMIT ? OFFSET ?", (since, limit, offset)).fetchall()
        return total, [[round(v, 2) if isinstance(v, float) else v for v in r] for r in rows]

    @_locked
    def counts_by_source(self) -> dict[str, int]:
        """How many cycles each kind of name has ("auto:seed|auto": 12), for a problem report."""
        return {f"{r['src']}|{r['status']}": r["n"] for r in self.db.execute(
            "SELECT COALESCE(label_src, '-') AS src, status, COUNT(*) AS n FROM cycles GROUP BY 1, 2")}

    @_locked
    def reset_auto(self, min_w: float, not_meter=None) -> int:
        """Forget automatic names of big cycles (the starter library's and the user's signatures'), and
        names taken from a device that is a meter itself, so they can be decided again."""
        n = self.db.execute(
            "UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
            " WHERE status='auto' AND label_src IN ('auto:seed','auto:personal','auto:community')"
            " AND abs(dp1)+abs(dp2)+abs(dp3) >= ?", (min_w,)).rowcount
        if not_meter is not None:
            for r in self.db.execute("SELECT id, label FROM cycles WHERE label_src='metered'").fetchall():
                if not_meter(r["label"] or ""):
                    self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, score=NULL, status='new'"
                                    " WHERE id=?", (r["id"],))
                    n += 1
        self.db.commit()
        return n

    @_locked
    def auto_cycles(self, names: set[str]) -> list[tuple[int, Cycle, str]]:
        """The finished events with one of these names that the learning gave by itself, the oldest first."""
        marks = ",".join("?" * len(names))
        rows = self.db.execute(
            f"SELECT id, label FROM cycles WHERE status='auto' AND label_src LIKE 'auto:%' AND end IS NOT NULL"
            f" AND label IN ({marks}) ORDER BY start", tuple(names)).fetchall()
        return [(r["id"], got[0], r["label"]) for r in rows if (got := self.get_cycle(r["id"]))]

    @_locked
    def long_steady(self, min_s: float) -> list[tuple[int, Cycle, str | None]]:
        """The steady events at least this long that are unnamed or named by the learning itself, the oldest first."""
        rows = self.db.execute(
            "SELECT id, label FROM cycles WHERE end IS NOT NULL AND end-start>=? AND mean_w IS NULL"
            " AND (status='new' OR (status='auto' AND label_src LIKE 'auto:%')) ORDER BY start", (min_s,)).fetchall()
        return [(r["id"], got[0], r["label"]) for r in rows if (got := self.get_cycle(r["id"]))]

    @_locked
    def long_metered(self, min_s: float) -> list[tuple[int, Cycle, str]]:
        """The long events named after a measured device because its step matched, the oldest first."""
        rows = self.db.execute(
            "SELECT id, label FROM cycles WHERE end IS NOT NULL AND end-start>=? AND label IS NOT NULL"
            " AND label_src='metered' AND status='auto' ORDER BY start", (min_s,)).fetchall()
        return [(r["id"], got[0], r["label"]) for r in rows if (got := self.get_cycle(r["id"]))]

    @_locked
    def unname_metered(self, ids: list[int]) -> int:
        """These events were not the device's: they lose its name and are set aside. The device's own energy is its
        counter's, so nothing is taken from the day's usage."""
        kept = self.note("metered_taken_back") or []
        for cid in ids:
            row = self.db.execute("SELECT label FROM cycles WHERE id=?", (cid,)).fetchone()
            self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='ignored' WHERE id=?",
                            (cid,))
            kept.append([cid, row["label"] if row else None])
        self.set_note("metered_taken_back", kept[-200:])
        return len(ids)

    @_locked
    def events_since(self, since: float) -> list[dict]:
        """The events from `since` on, as dicts for nilm.retro: `named` is true when the event carries a name or is set aside."""
        out = []
        for r in self.db.execute("SELECT id,start,end,dp1,dp2,dp3,score,label,label_src,status FROM cycles WHERE start>=? ORDER BY start",
                                 (since,)):
            e = dict(r)
            e["named"] = bool(e["label"]) or e["status"] != "new"
            out.append(e)
        return out

    @_locked
    def name_metered(self, ids: list[int], name: str) -> int:
        """Unnamed events that a measured device explains afterwards (nilm.retro): named after it, as if it had named them live.
        The caller logs them as a teaching, which is what makes them take-back-able."""
        n, done = 0, []
        blocked = set(self.note("retro_back") or [])
        for cid in ids:
            if cid in blocked:
                continue
            cur = self.db.execute("UPDATE cycles SET label=?, label_src='metered', status='auto', sig_id=NULL, score=1.0"
                                  " WHERE id=? AND status='new' AND label IS NULL", (name, cid))
            if cur.rowcount:
                n += 1
                done.append(cid)
        self.db.commit()
        return n

    @_locked
    def retro_ids(self) -> set[int]:
        """The events the retro pass named: only those listed in a teaching "recognised automatically" that is not undone.
        A name a measured device gave live (also label_src 'metered') is never in this set."""
        out: set[int] = set()
        for it in (self.note("teach_log") or {}).get("items") or []:
            if it.get("source") == "recognised automatically" and not it.get("undone"):
                out.update(it.get("ids") or [])
        return out

    @_locked
    def unname_retro(self, ids: list[int]) -> list[int]:
        """Take back the name the retro pass gave: the events are unnamed again and are never named by that pass again. Only
        events that still carry such a name (a device's name, status auto) are touched; nothing else is."""
        done, back = [], list(self.note("retro_back") or [])
        for cid in dict.fromkeys(ids):
            cur = self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
                                  " WHERE id=? AND label_src='metered' AND status='auto'", (cid,))
            if cur.rowcount:
                done.append(cid)
            if cid not in back:
                back.append(cid)
        self.db.commit()
        self.set_note("retro_back", back[-5000:])
        return done

    @_locked
    def take_back(self, wrong: list[tuple[int, Cycle, str, str]], own: str, ask_since: float) -> int:
        """Events that had an appliance's name by mistake, as (id, event, name, day): they lose the name and the day loses
        their energy and its share of the cost (kept under that name, or under the user's `own` for the same thing).
        Those before `ask_since` are not asked about. What they were is noted."""
        kept = self.note("taken_back") or []
        for cid, cyc, name, day in wrong:
            row = self.db.execute("SELECT status, label_src, sig_id, score FROM cycles WHERE id=?", (cid,)).fetchone()
            use = self.db.execute("SELECT name, kwh, cost FROM usage WHERE day=? AND name IN (?,?) ORDER BY name=? DESC",
                                  (day, name, own, name)).fetchone()
            kwh = min(cyc.total_w * (cyc.duration or 0.0) / 3.6e6, use["kwh"] or 0.0) if use else 0.0
            cost = use["cost"] * kwh / use["kwh"] if use and use["cost"] is not None and use["kwh"] else None
            if kwh:
                self.db.execute("UPDATE usage SET kwh=kwh-?, cost=cost-? WHERE day=? AND name=?", (kwh, cost, day, use["name"]))
            self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status=? WHERE id=?",
                            ("new" if cyc.start >= ask_since else "ignored", cid))
            kept.append([cid, name, row["label_src"], row["sig_id"], row["score"], day, round(kwh, 4), cost])
        self.set_note("taken_back", kept)
        return len(wrong)

    @_locked
    def unknown(self, limit: int = 50) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM cycles WHERE status='new' AND end IS NOT NULL ORDER BY start DESC LIMIT ?",
            (limit,)).fetchall()

    @_locked
    def unknown_since(self, since: float) -> list[sqlite3.Row]:
        """Every unnamed finished event that started at or after a time, newest first (no cap)."""
        return self.db.execute(
            "SELECT * FROM cycles WHERE status='new' AND end IS NOT NULL AND start>=? ORDER BY start DESC",
            (since,)).fetchall()

    @_locked
    def watch(self, ids: list[int], at: float, n: int, guess: str) -> None:
        """The user does not know what these events were: they stay unnamed and are kept, with how many alike there
        were and what the learning guessed at that time, so that they are asked about again only with more to go on."""
        self.db.executemany("INSERT OR REPLACE INTO watching(id,at,n,guess) VALUES (?,?,?,?)", [(i, at, n, guess) for i in ids])
        self.db.commit()

    @_locked
    def unwatch(self, ids: list[int]) -> None:
        self.db.executemany("DELETE FROM watching WHERE id=?", [(i,) for i in ids])
        self.db.commit()

    @_locked
    def watched(self) -> dict[int, sqlite3.Row]:
        """The events that are kept without a name (those named, left out or removed since are not among them)."""
        return {r["id"]: r for r in self.db.execute(
            "SELECT c.*, w.at AS w_at, w.n AS w_n, w.guess AS w_guess FROM watching w JOIN cycles c ON c.id=w.id"
            " WHERE c.status='new' AND c.end IS NOT NULL ORDER BY c.start DESC")}

    @_locked
    def unknown_between(self, t0: float, t1: float) -> list[sqlite3.Row]:
        """The unnamed events that started in a time window, oldest first."""
        return self.db.execute(
            "SELECT * FROM cycles WHERE status='new' AND end IS NOT NULL AND start BETWEEN ? AND ? ORDER BY start",
            (t0, t1)).fetchall()

    @_locked
    def set_label(self, cid: int, label: str, src: str = "user", named_at: float | None = None) -> None:
        self.db.execute("UPDATE cycles SET label=?, label_src=?, status='labelled', named_at=? WHERE id=?",
                        (label, src, named_at, cid))
        self.db.commit()

    @_locked
    def mask(self, cid: int, name: str) -> None:
        """A measured device was drawing this: it is that device's, not an event to ask about."""
        self.db.execute("UPDATE cycles SET label=?, label_src='mask', status='masked' WHERE id=?", (name, cid))
        self.db.commit()

    @_locked
    def ignore(self, cid: int) -> None:
        self.db.execute("UPDATE cycles SET status='ignored' WHERE id=?", (cid,))
        self.db.commit()

    @_locked
    def cycles_between(self, lo: float, hi: float, limit: int = 60) -> list[dict]:
        """The finished events that started in a period, the newest first: when, how big, how long and the name if any
        (a read for the chat's look-ups)."""
        rows = self.db.execute(
            "SELECT start, end, dp1, dp2, dp3, label, mean_w, varied FROM cycles WHERE end IS NOT NULL AND start>=?"
            " AND start<=? ORDER BY start DESC LIMIT ?", (lo, hi, limit)).fetchall()
        return [{"start": r["start"], "power_w": r["mean_w"] or abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]),
                 "changing": bool(r["mean_w"] and r["varied"]),
                 "lines": lines_text([r["dp1"], r["dp2"], r["dp3"]]),
                 "minutes": (r["end"] - r["start"]) / 60, "label": r["label"]} for r in rows]

    @_locked
    def hours_of(self, label: str, since: float, tz) -> list[int]:
        """The hours of the day (local) at which the events with this name started since a time, as a histogram of 24."""
        from datetime import datetime
        hist = [0] * 24
        for r in self.db.execute("SELECT start FROM cycles WHERE label=? AND start>=?", (label, since)):
            hist[datetime.fromtimestamp(r["start"], tz).hour] += 1
        return hist

    @_locked
    def still_new(self, ids: list[int]) -> list[int]:
        """Those of the events that are still unnamed (not named, ignored or removed in the meantime), in the order given."""
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        have = {r["id"] for r in self.db.execute(f"SELECT id FROM cycles WHERE status='new' AND id IN ({marks})", list(ids))}
        return [i for i in ids if i in have]

    @_locked
    def reopen(self, cid: int, status: str) -> bool:
        """Take back a naming ('labelled') or an ignoring ('ignored'): the event is unknown again. False when it
        is not in that state any more (it was changed in the meantime)."""
        n = self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
                            " WHERE id=? AND status=?", (cid, status)).rowcount
        self.db.commit()
        return n > 0

    @_locked
    def save_charges(self, booked: list[dict]) -> None:
        """Keep the decided charging sessions over a restart. A decision that named a car (or a guest) is never
        replaced by "unclear": the cars' own data that settled it may be gone by then."""
        for b in booked:
            self.db.execute(
                "INSERT INTO charges(charger,start,end,kwh,cost,kind,car) VALUES (?,?,?,?,?,?,?)"
                " ON CONFLICT(charger,start) DO UPDATE SET end=excluded.end, kwh=excluded.kwh, cost=excluded.cost,"
                " kind=CASE WHEN excluded.kind='unclear' AND charges.kind IN ('car','guest') THEN charges.kind"
                " ELSE excluded.kind END,"
                " car=CASE WHEN excluded.kind='unclear' AND charges.kind IN ('car','guest') THEN charges.car"
                " ELSE excluded.car END",
                (b["charger"], b["start"], b["end"], b["kwh"], b["cost"], b["kind"], b["car"]))
        self.db.commit()

    @_locked
    def charges_since(self, since: float) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT charger, start, end, kwh, cost, kind, car FROM charges WHERE start>=? ORDER BY start", (since,))]

    @_locked
    def count(self, status: str) -> int:
        return self.db.execute("SELECT COUNT(*) FROM cycles WHERE status=?", (status,)).fetchone()[0]

    @_locked
    def last_by_label(self) -> dict[str, dict]:
        """The latest finished cycle of each named appliance."""
        out: dict[str, dict] = {}
        for r in self.db.execute(
                "SELECT label, start, end, dp1, dp2, dp3 FROM cycles WHERE label IS NOT NULL"
                " AND status IN ('labelled','auto') AND end IS NOT NULL ORDER BY end"):
            out[r["label"]] = {"start": r["start"], "end": r["end"],
                               "power_w": round(abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]))}
        return out

    @_locked
    def auto_labels(self, since: float) -> dict[str, int]:
        """Names given automatically (library, hints) and how many cycles each has since a time."""
        return {r["label"]: r["n"] for r in self.db.execute(
            "SELECT label, COUNT(*) AS n FROM cycles WHERE status='auto' AND label IS NOT NULL"
            " AND start>=? GROUP BY label", (since,))}

    @_locked
    def save_daily(self, day: str, rows: list[tuple[str, float, float]]) -> None:
        self.db.executemany("INSERT INTO daily VALUES (?,?,?,?) ON CONFLICT(day, entity)"
                            " DO UPDATE SET wh=excluded.wh, cost=excluded.cost",
                            [(day, e, wh, cost) for e, wh, cost in rows])
        self.db.execute("DELETE FROM daily WHERE day<>?", (day,))
        self.db.commit()

    @_locked
    def save_peaks(self, rows: list[tuple[str, float]]) -> None:
        self.db.executemany("INSERT OR REPLACE INTO peaks VALUES (?,?)", rows)
        self.db.commit()

    @_locked
    def load_peaks(self) -> dict[str, float]:
        return {r["entity"]: r["peak"] for r in self.db.execute("SELECT entity, peak FROM peaks")}

    @_locked
    def load_daily(self, day: str) -> dict[str, tuple[float, float]]:
        return {r["entity"]: (r["wh"], r["cost"])
                for r in self.db.execute("SELECT entity, wh, cost FROM daily WHERE day=?", (day,))}

    @_locked
    def note(self, key: str):
        row = self.db.execute("SELECT value FROM notes WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else None

    @_locked
    def set_note(self, key: str, value) -> None:
        self.db.execute("INSERT OR REPLACE INTO notes VALUES (?,?)", (key, json.dumps(value, ensure_ascii=False)))
        self.db.commit()

    @_locked
    def unname_meter(self, entity: str) -> None:
        self.db.execute("DELETE FROM meter_names WHERE entity=?", (entity,))
        self.db.commit()

    @_locked
    def drop_twin(self, a: str, b: str) -> None:
        self.db.execute("DELETE FROM twins WHERE (a=? AND b=?) OR (a=? AND b=?)", (a, b, b, a))
        self.db.commit()

    # --- correcting names -----------------------------------------------
    @_locked
    def rename_label(self, old: str, new: str) -> int:
        """Rename an appliance; renaming to an existing name merges the two."""
        n = self.db.execute("UPDATE cycles SET label=? WHERE label=?", (new, old)).rowcount
        if old != new:          # merging: a day with both names has the use of both, never only of one
            for r in self.db.execute("SELECT day, kwh, cost FROM usage WHERE name=?", (old,)).fetchall():
                have = self.db.execute("SELECT kwh, cost FROM usage WHERE day=? AND name=?", (r["day"], new)).fetchone()
                kwh, cost = r["kwh"] or 0.0, r["cost"]
                if have:
                    kwh += have["kwh"] or 0.0
                    cost = None if cost is None and have["cost"] is None else (cost or 0.0) + (have["cost"] or 0.0)
                self.db.execute("INSERT OR REPLACE INTO usage(day,name,kwh,cost) VALUES (?,?,?,?)", (r["day"], new, kwh, cost))
            self.db.execute("DELETE FROM usage WHERE name=?", (old,))
        self.db.commit()
        return n

    @_locked
    def name_stats(self, name: str) -> dict:
        """What a name carries: how many events are named so, how many learned patterns (signatures) it has."""
        ev = self.db.execute("SELECT COUNT(*) FROM cycles WHERE label=?", (name,)).fetchone()[0]
        pat = self.db.execute("SELECT COUNT(*) FROM personal WHERE name=?", (name,)).fetchone()[0]
        return {"events": int(ev), "patterns": int(pat)}

    @_locked
    def snapshot_names(self, names: list[str]) -> dict:
        """Everything a rename, a merge or a delete of these names changes in the store, so that it can be put back exactly:
        the events that carry the names (with how they were named), the days of use, the patterns, the measured-device names."""
        marks = ",".join("?" * len(names))
        return {
            "names": list(names),
            "cycles": [[r["id"], r["label"], r["label_src"], r["sig_id"], r["score"], r["status"]] for r in self.db.execute(
                f"SELECT id, label, label_src, sig_id, score, status FROM cycles WHERE label IN ({marks})", names)],
            "usage": [[r["day"], r["name"], r["kwh"], r["cost"]] for r in self.db.execute(
                f"SELECT day, name, kwh, cost FROM usage WHERE name IN ({marks})", names)],
            "personal": [dict(r) for r in self.db.execute(f"SELECT * FROM personal WHERE name IN ({marks})", names)],
            "meters": [[r["entity"], r["name"]] for r in self.db.execute(f"SELECT * FROM meter_names WHERE name IN ({marks})", names)],
            "rejected": [r[0] for r in self.db.execute(f"SELECT name FROM rejected WHERE name IN ({marks})", names)],
        }

    @_locked
    def restore_snapshot(self, snap: dict) -> int:
        """Put back what snapshot_names took: the events as they were named, the days of use, the patterns and device names.
        Returns the number of events put back. Events that were named after the snapshot are not touched."""
        names = snap["names"]
        marks = ",".join("?" * len(names))
        for cid, label, src, sig, score, status in snap["cycles"]:
            self.db.execute("UPDATE cycles SET label=?, label_src=?, sig_id=?, score=?, status=? WHERE id=?",
                            (label, src, sig, score, status, cid))
        self.db.execute(f"DELETE FROM usage WHERE name IN ({marks})", names)
        for day, name, kwh, cost in snap["usage"]:
            self.db.execute("INSERT OR REPLACE INTO usage(day,name,kwh,cost) VALUES (?,?,?,?)", (day, name, kwh, cost))
        for ent, name in snap["meters"]:
            self.db.execute("INSERT OR REPLACE INTO meter_names VALUES (?,?)", (ent, name))
        self.db.execute(f"DELETE FROM rejected WHERE name IN ({marks})", names)
        for n in snap["rejected"]:
            self.db.execute("INSERT OR IGNORE INTO rejected VALUES (?)", (n,))
        self.db.commit()
        return len(snap["cycles"])

    @_locked
    def restore_personal(self, snap: dict) -> None:
        """After rebuild_personal: patterns of the snapshot that the events do not teach (taught elsewhere, or by a category) are put back."""
        for row in snap["personal"]:
            if self.db.execute("SELECT 1 FROM personal WHERE id=?", (row["id"],)).fetchone():
                continue
            cols = [c for c in row if row[c] is not None]
            self.db.execute(f"INSERT OR IGNORE INTO personal({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [row[c] for c in cols])
        self.db.commit()

    @_locked
    def set_category(self, name: str, category: str) -> int:
        """The group of an appliance the user named; it decides the icon."""
        n = self.db.execute("UPDATE personal SET category=? WHERE name=?", (category, name)).rowcount
        self.db.commit()
        return n

    @_locked
    def translate_labels(self, names: dict[str, str]) -> None:
        """The starter library's names follow the language of Home Assistant.

        Never a name the user taught (auto:personal): the user's own word for an appliance may be the starter
        library's word in another language, and the user's name always wins."""
        for old, new in names.items():
            self.db.execute("UPDATE cycles SET label=? WHERE label=? AND label_src LIKE 'auto:%'"
                            " AND label_src != 'auto:personal'", (new, old))
        self.restore_personal_names(names, commit=False)
        self.db.commit()

    def restore_personal_names(self, names: dict[str, str], commit: bool = True) -> int:
        """Events matched to a signature of the user's own whose name is a starter word in another language carry
        that name again (an earlier start replaced it by the starter name). Only exactly that replacement is undone:
        merges and renames the user made are left alone. Returns how many were put back."""
        n = 0
        for other, ours in names.items():
            n += self.db.execute(
                "UPDATE cycles SET label=? WHERE label=? AND label_src='auto:personal'"
                " AND sig_id IN (SELECT id FROM personal WHERE name=?)", (other, ours, other)).rowcount
        if commit:
            self.db.commit()
        return n

    @_locked
    def forget_label(self, name: str) -> int:
        """Remove an appliance: its events become unknown again and the name is not guessed any more."""
        n = self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
                            " WHERE label=? AND status IN ('auto','labelled')", (name,)).rowcount
        self.db.execute("INSERT OR IGNORE INTO rejected VALUES (?)", (name,))
        self.db.execute("DELETE FROM usage WHERE name=?", (name,))
        self.db.commit()
        return n

    @_locked
    def unlabel(self, ids: list[int], day_of=None) -> dict:
        """The owner takes back the name of single events: they lose it (and are no example of it any more), may be asked
        about or named again by what is known now, and what only they taught goes. Nothing is put on the rejected list.
        Measured, masked and unnamed events are refused. Returns what changed:
        {"unnamed": [ids], "refused": [ids], "signatures_removed": [{name, phases, power_w}], "auto_cleared": [ids]}."""
        before = [dict(r) for r in self.db.execute("SELECT * FROM personal")]
        done, refused, taken = [], [], []
        for cid in dict.fromkeys(ids):
            row = self.db.execute("SELECT * FROM cycles WHERE id=?", (cid,)).fetchone()
            if row is None or row["label"] is None or row["status"] not in ("labelled", "auto") \
                    or row["label_src"] in ("metered", "mask", "context"):
                refused.append(cid)
                continue
            self._give_back_usage(row, day_of)
            cyc = self.get_cycle(cid)
            if cyc is not None:
                taken.append({"name": row["label"], "phases": cyc[0].n_phases, "power_w": cyc[0].total_w})
            self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new' WHERE id=?",
                            (cid,))
            done.append(cid)
        self.db.commit()
        self.rebuild_personal()
        after = [dict(r) for r in self.db.execute("SELECT * FROM personal")]
        def same(a, b) -> bool:
            return a["name"] == b["name"] and a["phases"] == b["phases"] \
                and abs(a["power_w"] - b["power_w"]) / max(b["power_w"], 1.0) <= SAME_MODE_TOL
        # the signatures the taken-back examples were in: the only ones that may go; what was taught elsewhere (no event
        # here) is put back as it was, the rebuild knows only the events of this learning
        mine = [b for b in before if any(same(a, b) for a in taken)]
        for b in before:
            if b not in mine and not any(same(a, b) for a in after):
                cols = [c for c in b if b[c] is not None]
                self.db.execute(f"INSERT OR REPLACE INTO personal({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                                [b[c] for c in cols])
        after = [dict(r) for r in self.db.execute("SELECT * FROM personal")]
        gone = [b for b in mine if not any(same(a, b) for a in after)]
        for b in gone:
            # passed on to the other learnings of the home, or the shared file would bring it back
            self.db.execute("INSERT INTO teaching_pending(op, a, b) VALUES (?,?,?)",
                            ("drop", b["name"], f"{b['phases']}:{round(b['power_w'])}"))
        cleared = []
        if gone:
            marks = ",".join("?" * len(gone))
            cleared = [r["id"] for r in self.db.execute(
                f"SELECT id FROM cycles WHERE status='auto' AND label_src LIKE 'auto:personal%' AND sig_id IN ({marks})",
                [b["id"] for b in gone])]
            alive = {a["id"] for a in after}
            cleared = [c for c in cleared if self.db.execute("SELECT sig_id FROM cycles WHERE id=?", (c,)).fetchone()[0] not in alive]
            for cid in cleared:
                self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new' WHERE id=?",
                                (cid,))
        self.db.commit()
        return {"unnamed": done, "refused": refused, "auto_cleared": cleared,
                "signatures_removed": [{"name": b["name"], "phases": b["phases"], "power_w": round(b["power_w"])} for b in gone]}

    def _give_back_usage(self, row, day_of=None) -> None:
        """The day's energy of the name loses what this event added (as take_back does), when it was booked under it."""
        if row["end"] is None or row["label"] is None:
            return
        import datetime
        day = (day_of(row["start"]) if day_of else datetime.datetime.fromtimestamp(row["start"]).date()).isoformat()
        use = self.db.execute("SELECT name, kwh, cost FROM usage WHERE day=? AND name=?", (day, row["label"])).fetchone()
        if not use or not use["kwh"]:
            return
        kwh = min(self._wh(row) / 1000.0, use["kwh"])
        cost = use["cost"] * kwh / use["kwh"] if use["cost"] is not None else None
        if kwh:
            self.db.execute("UPDATE usage SET kwh=kwh-?, cost=cost-? WHERE day=? AND name=?",
                            (kwh, cost or 0.0, day, use["name"]))

    @_locked
    def wrong_guess(self, name: str) -> int:
        """A guess was wrong: its events become unknown again, and that starter is not guessed for
        this kind of cycle (this power and these phases) any more. The same appliance may still be
        guessed for another kind of cycle, and the same kind of cycle may be named something else."""
        rows = self.db.execute("SELECT id, sig_id, dp1, dp2, dp3 FROM cycles WHERE label=? AND status='auto'"
                               " AND label_src LIKE 'auto:%'", (name,)).fetchall()
        for r in rows:
            dp = [abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])]
            phases = sum(1 for x in dp if max(dp) and x >= 0.25 * max(dp))
            step = round(math.log(max(sum(dp), 50.0)) / math.log(1.2))
            for near in (step - 1, step, step + 1):       # a cycle near the edge of its kind counts too
                self.db.execute("INSERT OR IGNORE INTO wrong VALUES (?,?)", (r["sig_id"] or "", f"{phases}:{near}"))
        self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
                        " WHERE label=? AND status='auto' AND label_src LIKE 'auto:%'", (name,))
        self.db.execute("DELETE FROM usage WHERE name=?", (name,))
        self.db.commit()
        return len(rows)

    @_locked
    def wrong_pairs(self) -> set[tuple[str, str]]:
        return {(r["sig_id"], r["bucket"]) for r in self.db.execute("SELECT sig_id, bucket FROM wrong")}

    @_locked
    def meter_names(self) -> dict[str, str]:
        """The user's own names for measured devices (a plug in front of the coffee machine)."""
        return {r["entity"]: r["name"] for r in self.db.execute("SELECT entity, name FROM meter_names")}

    @_locked
    def name_meters(self, entities: list[str], name: str) -> None:
        self.db.executemany("INSERT OR REPLACE INTO meter_names VALUES (?,?)", [(e, name) for e in entities])
        self.db.commit()

    @_locked
    def reset_gone_meters(self, names: set[str]) -> int:
        """Events named after a measured device that no longer exists under that name are decided again."""
        gone = [r["label"] for r in self.db.execute(
            "SELECT DISTINCT label FROM cycles WHERE label_src='metered'") if r["label"] not in names]
        for label in gone:
            self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, score=NULL, status='new'"
                            " WHERE label_src='metered' AND label=?", (label,))
        self.db.commit()
        return len(gone)

    @_locked
    def relabel(self, old: str, new: str) -> None:
        """A measured device got another name: its earlier events and days follow it."""
        self.db.execute("UPDATE cycles SET label=? WHERE label=?", (new, old))
        for r in self.db.execute("SELECT day, kwh, cost FROM usage WHERE name=?", (old,)).fetchall():
            self.db.execute("INSERT INTO usage VALUES (?,?,?,?) ON CONFLICT(day, name) DO UPDATE SET"
                            " kwh = kwh + excluded.kwh, cost = COALESCE(cost, 0) + COALESCE(excluded.cost, 0)",
                            (r["day"], new, r["kwh"], r["cost"]))
        self.db.execute("DELETE FROM usage WHERE name=?", (old,))
        self.db.commit()

    @_locked
    def not_same(self) -> set[tuple[str, str]]:
        """Pairs of a measured device and an appliance the user said are different things."""
        return {(r["device"], r["appliance"]) for r in self.db.execute("SELECT device, appliance FROM not_same")}

    @_locked
    def add_not_same(self, device: str, appliance: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO not_same VALUES (?,?)", (device, appliance))
        self.db.commit()

    @_locked
    def remove_not_same(self, device: str, appliance: str) -> None:
        self.db.execute("DELETE FROM not_same WHERE device=? AND appliance=?", (device, appliance))
        self.db.commit()

    @_locked
    def rejected(self) -> set[str]:
        return {r["name"] for r in self.db.execute("SELECT name FROM rejected")}

    @_locked
    def allow(self, name: str) -> None:
        self.db.execute("DELETE FROM rejected WHERE name=?", (name,))
        self.db.commit()

    @_locked
    def confirm_label(self, name: str, limit: int = 5) -> list[int]:
        """A guess the user confirms: its best cycles count as named by the user."""
        ids = [r["id"] for r in self.db.execute(
            "SELECT id FROM cycles WHERE label=? AND status='auto' AND end IS NOT NULL"
            " ORDER BY score DESC, id DESC LIMIT ?", (name, limit))]
        for cid in ids:
            self.db.execute("UPDATE cycles SET label_src='user', status='labelled' WHERE id=?", (cid,))
        self.db.commit()
        return ids

    @_locked
    def cycle_spans(self, since: float) -> list[tuple[str, float, float, float]]:
        """(label, start, end, rough Wh) of the named cycles since a time, oldest first."""
        return [(r["label"], r["start"], r["end"], self._wh(r))
                for r in self.db.execute(
                    "SELECT label, dp1, dp2, dp3, start, end, mean_w FROM cycles WHERE label IS NOT NULL"
                    " AND status IN ('auto','labelled') AND end IS NOT NULL AND start>=? ORDER BY start", (since,))]

    @staticmethod
    def _wh(r) -> float:
        """Rough Wh of a cycle: its step times its time, or for a load that changed level its own mean power."""
        power = r["mean_w"] if r["mean_w"] else abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])
        return power * (r["end"] - r["start"]) / 3600.0

    @_locked
    def wh_inside(self, t0: float, t1: float, lines: frozenset[int] = frozenset((0, 1, 2))) -> float:
        """Rough Wh of the finished events that lie inside a period (the paired ones a long load's energy has to leave out),
        of their part on the given phases only: an oven on L1 takes nothing from a hob on L3."""
        def share(r) -> float:
            dp = [abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])]
            return sum(dp[i] for i in lines) / sum(dp) if sum(dp) else 0.0
        return sum(self._wh(r) * share(r) for r in self.db.execute(
            "SELECT dp1, dp2, dp3, start, end, mean_w FROM cycles WHERE end IS NOT NULL AND start>=? AND end<=?"
            " AND status!='ignored'", (t0 - 1, t1 + 1)))

    @_locked
    def has_masked_between(self, t0: float, t1: float) -> bool:
        """True when an event the learning masked (a known load such as a car) overlaps a period."""
        return self.db.execute("SELECT 1 FROM cycles WHERE status='masked' AND start<=? AND COALESCE(end,start)>=? LIMIT 1",
                               (t1, t0)).fetchone() is not None

    # --- series: a temperature that follows one kind of run -----------------------
    @_locked
    def runs_since(self, since: float) -> list[sqlite3.Row]:
        """Finished cycles that are not named by the user, masked or ignored."""
        return self.db.execute(
            "SELECT id, start, end, dp1, dp2, dp3, status, label, label_src FROM cycles WHERE end IS NOT NULL"
            " AND start>=? AND status IN ('new','auto') AND COALESCE(label_src,'') NOT IN ('user','auto:personal','metered')"
            " ORDER BY start", (since,)).fetchall()

    @_locked
    def name_runs(self, ids: list[int], name: str, score: float) -> int:
        self.db.executemany("UPDATE cycles SET label=?, label_src='auto:series', score=?, status='auto' WHERE id=?",
                            [(name, score, cid) for cid in ids])
        self.db.commit()
        return len(ids)

    @_locked
    def save_series(self, rows: list[tuple]) -> None:
        self.db.execute("DELETE FROM series")
        self.db.executemany("INSERT INTO series VALUES (?,?,?,?,?,?,?)", rows)
        self.db.commit()

    @_locked
    def load_series(self) -> dict[str, dict]:
        return {r["bucket"]: dict(r) for r in self.db.execute("SELECT * FROM series")}

    @_locked
    def named_cycles(self, since: float) -> list[sqlite3.Row]:
        """The named cycles since a time with their shape, oldest first (for describing how an appliance is used)."""
        return self.db.execute(
            "SELECT label, start, end, dp1, dp2, dp3, dq1, dq2, dq3, rise FROM cycles WHERE label IS NOT NULL"
            " AND status IN ('auto','labelled') AND end IS NOT NULL AND start>=? ORDER BY start", (since,)).fetchall()

    # --- consumption per day (week and month views) ---------------------------
    @_locked
    def save_usage(self, day: str, rows: list[tuple[str, float, float | None]], cur: str | None = None) -> None:
        """A day's rows. `cur` is the currency their costs are in (the days table `usage_cur`, a table of its own so
        that an earlier version still reads the database); a day without one is in the currency the home has now."""
        self.db.execute("DELETE FROM usage WHERE day=?", (day,))
        self.db.executemany("INSERT INTO usage VALUES (?,?,?,?)", [(day, n, k, c) for n, k, c in rows])
        self.db.execute("DELETE FROM usage_cur WHERE day=?", (day,))
        if cur:
            self.db.execute("INSERT INTO usage_cur VALUES (?,?)", (day, cur))
        self.db.execute("DELETE FROM usage WHERE day < date(?, '-400 days')", (day,))
        self.db.execute("DELETE FROM usage_cur WHERE day < date(?, '-400 days')", (day,))
        self.db.commit()

    @_locked
    def usage_day_rows(self, day: str) -> list[tuple[str, float, float | None]]:
        """(name, kWh, cost) of a stored day, the day's total and always-on rows left out."""
        return [(r["name"], r["kwh"] or 0.0, r["cost"]) for r in self.db.execute(
            "SELECT name, kwh, cost FROM usage WHERE day=? AND name NOT LIKE '\\_\\_%' ESCAPE '\\' ORDER BY name", (day,))]

    @_locked
    def charges_between(self, start: float, end: float) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT charger, start, end, kwh, cost, kind, car FROM charges WHERE start>=? AND start<? ORDER BY start",
            (start, end))]

    @_locked
    def apply_costs(self, stamp: str, usage: list[tuple[str, str, float]], charges: list[tuple[str, float, float]],
                    cur: dict[str, str | None], keep: int = 10) -> None:
        """New costs for stored rows, all or nothing. What each row held is copied to the backup tables first, under
        `stamp`, so `restore_costs` can put it back exactly. `cur`: the currency of each day's costs now."""
        try:
            with self.db:
                for day, name, cost in usage:
                    old = self.db.execute("SELECT cost FROM usage WHERE day=? AND name=?", (day, name)).fetchone()
                    if old is None:
                        continue
                    had = self.db.execute("SELECT cur FROM usage_cur WHERE day=?", (day,)).fetchone()
                    self.db.execute("INSERT OR REPLACE INTO cost_backup_usage VALUES (?,?,?,?,?,?)",
                                    (stamp, day, name, old["cost"], had["cur"] if had else None, 1 if had else 0))
                    self.db.execute("UPDATE usage SET cost=? WHERE day=? AND name=?", (cost, day, name))
                for charger, start, cost in charges:
                    old = self.db.execute("SELECT cost FROM charges WHERE charger=? AND start=?",
                                          (charger, start)).fetchone()
                    if old is None:
                        continue
                    self.db.execute("INSERT OR REPLACE INTO cost_backup_charges VALUES (?,?,?,?)",
                                    (stamp, charger, start, old["cost"]))
                    self.db.execute("UPDATE charges SET cost=? WHERE charger=? AND start=?", (cost, charger, start))
                for day, currency in cur.items():
                    if currency:
                        self.db.execute("INSERT OR REPLACE INTO usage_cur VALUES (?,?)", (day, currency))
                old_stamps = [r[0] for r in self.db.execute(
                    "SELECT DISTINCT stamp FROM (SELECT stamp FROM cost_backup_usage UNION"
                    " SELECT stamp FROM cost_backup_charges) ORDER BY stamp DESC")][keep:]
                for old_stamp in old_stamps:
                    self.db.execute("DELETE FROM cost_backup_usage WHERE stamp=?", (old_stamp,))
                    self.db.execute("DELETE FROM cost_backup_charges WHERE stamp=?", (old_stamp,))
        except Exception:
            self.db.rollback()
            raise

    @_locked
    def cost_backups(self) -> list[str]:
        return [r[0] for r in self.db.execute(
            "SELECT DISTINCT stamp FROM (SELECT stamp FROM cost_backup_usage UNION SELECT stamp FROM"
            " cost_backup_charges) ORDER BY stamp DESC")]

    @_locked
    def restore_costs(self, stamp: str) -> int:
        """Put back exactly what `apply_costs` copied under this stamp (costs and the days' currencies): the number of
        rows restored, 0 when there is no such backup."""
        n = 0
        with self.db:
            for r in self.db.execute("SELECT * FROM cost_backup_usage WHERE stamp=?", (stamp,)).fetchall():
                n += self.db.execute("UPDATE usage SET cost=? WHERE day=? AND name=?",
                                     (r["cost"], r["day"], r["name"])).rowcount
                if r["had_cur"]:
                    self.db.execute("INSERT OR REPLACE INTO usage_cur VALUES (?,?)", (r["day"], r["cur"]))
                else:
                    self.db.execute("DELETE FROM usage_cur WHERE day=?", (r["day"],))
            for r in self.db.execute("SELECT * FROM cost_backup_charges WHERE stamp=?", (stamp,)).fetchall():
                n += self.db.execute("UPDATE charges SET cost=? WHERE charger=? AND start=?",
                                     (r["cost"], r["charger"], r["start"])).rowcount
        return n

    # --- what the user said about an appliance (see statement.py) ---------------------------------------
    @_locked
    def add_statement(self, name: str, kind: str, state: str, at: float, tracked: list | None = None,
                      power_w: float | None = None, note: str = "") -> int:
        import json
        import time as _time
        cur = self.db.execute(
            "INSERT INTO statements(name, kind, state, created, at, tracked, power_w, cycle_ids, note)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (name, kind, state, _time.time(), at, json.dumps(tracked or []), power_w, "[]", note))
        self.db.commit()
        return cur.lastrowid

    @_locked
    def statements(self, states: tuple[str, ...] | None = None, limit: int = 30) -> list[dict]:
        import json
        marks = ",".join("?" * len(states)) if states else ""
        rows = self.db.execute(
            "SELECT * FROM statements" + (f" WHERE state IN ({marks})" if states else "") + " ORDER BY id DESC LIMIT ?",
            (*(states or ()), limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["tracked"], d["cycle_ids"] = json.loads(d["tracked"] or "[]"), json.loads(d["cycle_ids"] or "[]")
            out.append(d)
        return out

    @_locked
    def update_statement(self, sid: int, **fields) -> None:
        import json
        cols = {"state", "tracked", "cycle_ids", "note", "power_w"}
        sets, args = [], []
        for k, v in fields.items():
            if k not in cols:
                raise KeyError(k)
            sets.append(f"{k}=?")
            args.append(json.dumps(v) if k in ("tracked", "cycle_ids") else v)
        if sets:
            self.db.execute(f"UPDATE statements SET {', '.join(sets)} WHERE id=?", (*args, sid))
            self.db.commit()

    @_locked
    def events_between(self, t0: float, t1: float) -> list[sqlite3.Row]:
        """Finished events that started in a window, with the ones guessed as something else, but not those the user
        named, a measured device or a charger explains, or the learning masked."""
        return self.db.execute(
            "SELECT * FROM cycles WHERE end IS NOT NULL AND start BETWEEN ? AND ? AND status IN ('new','auto')"
            " AND COALESCE(label_src,'') NOT IN ('user','group','metered','mask') ORDER BY start", (t0, t1)).fetchall()

    @_locked
    def usage_days(self) -> set[str]:
        return {r["day"] for r in self.db.execute("SELECT DISTINCT day FROM usage")}

    @_locked
    def add_usage(self, rows: list[tuple[str, str, float, float | None]], cur: str | None = None) -> None:
        """(day, name, kWh, cost) for days read from history; never replaces what is already there."""
        if cur:
            self.db.executemany("INSERT OR IGNORE INTO usage_cur SELECT ?, ? WHERE NOT EXISTS"
                                " (SELECT 1 FROM usage WHERE day=?)", [(d, cur, d) for d in {r[0] for r in rows}])
        self.db.executemany("INSERT OR IGNORE INTO usage VALUES (?,?,?,?)", rows)
        # a day stored without a cost gets one when the price of that day is known
        self.db.executemany("UPDATE usage SET cost=? WHERE day=? AND name=? AND cost IS NULL",
                            [(c, d, n) for d, n, _k, c in rows if c is not None])
        self.db.commit()

    @_locked
    def correct_measured(self, rows: list[tuple[str, str, float, float | None]], today: str) -> int:
        """(day, name, kWh, cost) of devices that count their own energy, read from their counters: a stored past day that
        differs by more than 2 % (and 0.05 kWh) is set to the counter, which saw the whole day (live counting loses what
        a restart or an outage missed). Only the named device's own row is touched, never today (still counted live), and
        never beyond what the house meter held that day: the appliances estimated from events are scaled down to what
        is left, and the always-on level cannot exceed what is left either. Returns the rows changed."""
        changed, days = 0, set()
        for day, name, kwh, cost in rows:
            if day >= today:
                continue
            cur = self.db.execute("UPDATE usage SET kwh=?, cost=COALESCE(?, cost) WHERE day=? AND name=?"
                                  " AND ABS(kwh-?) > MAX(0.05, 0.02*?)", (kwh, cost, day, name, kwh, kwh))
            if cur.rowcount:
                changed += cur.rowcount
                days.add(day)
        for day in days:
            got = {r["name"]: r["kwh"] for r in self.db.execute("SELECT name, kwh FROM usage WHERE day=?", (day,))}
            total = got.get("__total__")
            if total is None:
                continue
            measured = {n for d, n, _k, _c in rows if d == day}
            fixed = sum(v for n, v in got.items() if n in measured)
            others = {n: v for n, v in got.items() if n not in measured and not n.startswith("__")}
            room = max(0.0, total - fixed)
            if others and sum(others.values()) > room:
                f = room / sum(others.values())
                for n, v in others.items():
                    self.db.execute("UPDATE usage SET kwh=? WHERE day=? AND name=?", (round(v * f, 2), day, n))
            if "__base__" in got:
                self.db.execute("UPDATE usage SET kwh=MIN(kwh, ?) WHERE day=? AND name='__base__'",
                                (round(max(0.0, room - min(sum(others.values()), room)), 2), day))
        self.db.commit()
        return changed

    @_locked
    def usage_since(self, day: str, cur: str | None = None) -> dict[str, tuple[float, float | None]]:
        """name -> (kWh, cost) summed from a day (YYYY-MM-DD) on.

        The cost is None when it is not known for every day the appliance used energy
        (days read from history have no price), so a part of the cost is never shown as the whole. A day whose costs
        are in another currency than `cur` counts as having no cost (its kWh still count).
        """
        gone = "cost IS NULL OR day IN (SELECT day FROM usage_cur WHERE cur != ?)" if cur else "cost IS NULL"
        marks = (cur, cur) if cur else ()
        return {r["name"]: (r["kwh"] or 0.0, None if r["missing"] else (r["cost"] or 0.0)) for r in self.db.execute(
            "SELECT name, SUM(kwh) AS kwh, SUM(CASE WHEN NOT (" + gone + ") THEN cost END) AS cost,"
            " SUM(CASE WHEN (" + gone + ") AND kwh >= 0.05 THEN 1 ELSE 0 END) AS missing"
            " FROM usage WHERE day>=? GROUP BY name", (*marks, day))}

    @_locked
    def identified_inputs(self, t0: float, day: str, names: set[str]) -> tuple[list[dict], dict[str, float]]:
        """What the identified share is worked out from: the finished events since t0 and, per day from `day` on, the kWh
        of the named (self-measuring) devices."""
        cycles = [dict(r) for r in self.db.execute(
            "SELECT start, end, dp1, dp2, dp3, label, label_src, status FROM cycles WHERE end IS NOT NULL AND start>=?", (t0,))]
        by_day: dict[str, float] = {}
        for r in self.db.execute("SELECT day, name, kwh FROM usage WHERE day>=?", (day,)):
            if r["name"] in names:
                by_day[r["day"]] = by_day.get(r["day"], 0.0) + (r["kwh"] or 0.0)
        return cycles, by_day

    @_locked
    def unexplained_since(self, day: str, names: set[str]) -> float:
        """kWh that neither the named appliances nor the always-on load explain, summed day by day.

        Each day is clamped at zero before the days are added: a day on which the appliances add up to more than
        the meter (estimates from history, a day without a stored total) must not eat the unexplained energy of
        the other days of the period.
        """
        days: dict[str, dict[str, float]] = {}
        for r in self.db.execute("SELECT day, name, kwh FROM usage WHERE day>=?", (day,)):
            d = days.setdefault(r["day"], {"total": 0.0, "base": 0.0, "known": 0.0})
            if r["name"] == "__total__":
                d["total"] += r["kwh"] or 0.0
            elif r["name"] == "__base__":
                d["base"] += r["kwh"] or 0.0
            elif r["name"] in names:
                d["known"] += r["kwh"] or 0.0
        return sum(max(0.0, d["total"] - d["base"] - d["known"]) for d in days.values())

    # --- teaching shared between the learnings of one home (see teaching.py) -------------------------------
    PERSONAL_COLS = ("name", "category", "phases", "power_w", "power_var", "dur_min", "dur_max", "n",
                     "rise", "q_ratio", "s1", "s2", "s3")

    @_locked
    def teaching_export(self) -> dict:
        """What the user taught: the personal signatures, the guesses marked wrong and the devices said to be different
        appliances. Never cycles, times or hints: those belong to one meter."""
        return {"personal": [dict(r) for r in self.db.execute("SELECT * FROM personal")],
                "wrong": [[r["sig_id"], r["bucket"]] for r in self.db.execute("SELECT sig_id, bucket FROM wrong")],
                "not_same": [[r["device"], r["appliance"]] for r in self.db.execute("SELECT device, appliance FROM not_same")]}

    @_locked
    def teaching_apply(self, data: dict) -> bool:
        """Take over teaching from another learning. Only adds: a signature of a power level not known yet is
        added; one that is known is replaced only by a version taught more often (so passing it back and forth
        never counts an example twice). Returns whether anything changed."""
        changed = False
        for row in data.get("personal") or []:
            name, phases, power = row.get("name"), row.get("phases"), row.get("power_w")
            if not name or phases is None or not power:
                continue
            best, best_rel = None, None
            for r in self.db.execute("SELECT * FROM personal WHERE name=? AND phases=?", (name, phases)):
                rel = abs(power - r["power_w"]) / max(r["power_w"], 1.0)
                if rel <= SAME_MODE_TOL and (best_rel is None or rel < best_rel):
                    best, best_rel = r, rel
            values = [row.get(c) for c in self.PERSONAL_COLS]
            values[self.PERSONAL_COLS.index("n")] = int(row.get("n") or 1)
            values[self.PERSONAL_COLS.index("category")] = row.get("category") or "other"
            if best is None:
                base, new_id, k = row.get("id") or signature_id(name), None, 2
                new_id = base
                while self.db.execute("SELECT 1 FROM personal WHERE id=?", (new_id,)).fetchone():
                    new_id, k = f"{base}_{k}", k + 1
                self.db.execute(f"INSERT INTO personal(id,{','.join(self.PERSONAL_COLS)}) VALUES (?{',?' * len(values)})",
                                (new_id, *values))
                changed = True
            elif values[self.PERSONAL_COLS.index("n")] > best["n"]:
                cols = [c for c in self.PERSONAL_COLS if c not in ("name", "phases")]
                self.db.execute(f"UPDATE personal SET {','.join(c + '=?' for c in cols)} WHERE id=?",
                                (*[values[self.PERSONAL_COLS.index(c)] for c in cols], best["id"]))
                changed = True
        for sig_id, bucket in data.get("wrong") or []:
            changed |= self.db.execute("INSERT OR IGNORE INTO wrong VALUES (?,?)", (sig_id, bucket)).rowcount > 0
        for device, appliance in data.get("not_same") or []:
            changed |= self.db.execute("INSERT OR IGNORE INTO not_same VALUES (?,?)", (device, appliance)).rowcount > 0
        if changed:
            self.db.commit()
        return changed

    # A rename, a removal and a new group are not additions: they are noted here and passed on in order, so that
    # the shared copy does not bring the old name back (teaching.sync).
    @_locked
    def teaching_note(self, op: str, a: str, b: str | None = None) -> None:
        """This learning renamed (a -> b), forgot (a) or regrouped (a to group b) an appliance: to be passed on."""
        self.db.execute("INSERT INTO teaching_pending(op, a, b) VALUES (?,?,?)", (op, a, b))
        self.db.commit()

    @_locked
    def teaching_pending(self) -> list[tuple[str, str, str | None]]:
        return [(r["op"], r["a"], r["b"]) for r in self.db.execute("SELECT op, a, b FROM teaching_pending ORDER BY id")]

    @_locked
    def teaching_passed_on(self, seq: int) -> None:
        """Everything noted has been passed on, and the shared changes up to seq are known here."""
        self.db.execute("DELETE FROM teaching_pending")
        self.db.execute("INSERT OR REPLACE INTO teaching_meta VALUES ('seq', ?)", (seq,))
        self.db.commit()

    @_locked
    def teaching_seq(self) -> int:
        row = self.db.execute("SELECT value FROM teaching_meta WHERE key='seq'").fetchone()
        return int(row["value"]) if row else 0

    @_locked
    def teaching_log(self, op: str, a: str, b: str | None = None) -> int:
        """The shared copy: add a change to its list. Returns its number."""
        seq = self.db.execute("INSERT INTO teaching_ops(op, a, b) VALUES (?,?,?)", (op, a, b)).lastrowid
        self.db.commit()
        return seq

    @_locked
    def teaching_ops(self, after: int = 0) -> list[tuple[int, str, str, str | None]]:
        return [(r["seq"], r["op"], r["a"], r["b"])
                for r in self.db.execute("SELECT seq, op, a, b FROM teaching_ops WHERE seq > ? ORDER BY seq", (after,))]

    @_locked
    def teaching_do(self, op: str, a: str, b: str | None = None) -> None:
        """Apply a rename, a removal or a new group to the signatures (the events are the caller's)."""
        if op == "rename" and b:
            self.db.execute("UPDATE personal SET name=? WHERE name=?", (b, a))
            # two signatures of one power level under one name now: the one taught more often stays
            rows = self.db.execute("SELECT id, phases, power_w, n FROM personal WHERE name=? ORDER BY n DESC, id", (b,)).fetchall()
            kept: list = []
            for r in rows:
                if any(k["phases"] == r["phases"] and abs(k["power_w"] - r["power_w"]) / max(k["power_w"], 1.0) <= SAME_MODE_TOL
                       for k in kept):
                    self.db.execute("DELETE FROM personal WHERE id=?", (r["id"],))
                else:
                    kept.append(r)
        elif op == "forget":
            self.db.execute("DELETE FROM personal WHERE name=?", (a,))
        elif op == "drop" and b:
            # one example's signature (phases:power) taken back; the appliance's others stay
            phases, _, power = b.partition(":")
            for r in self.db.execute("SELECT id, phases, power_w FROM personal WHERE name=?", (a,)).fetchall():
                if str(r["phases"]) == phases and abs(r["power_w"] - float(power or 0)) / max(float(power or 1), 1.0) <= SAME_MODE_TOL:
                    self.db.execute("DELETE FROM personal WHERE id=?", (r["id"],))
        elif op == "category" and b:
            self.db.execute("UPDATE personal SET category=? WHERE name=?", (b, a))
        self.db.commit()

    @_locked
    def set_rejected(self, names: set[str]) -> None:
        self.db.execute("DELETE FROM rejected")
        self.db.executemany("INSERT INTO rejected VALUES (?)", [(n,) for n in sorted(names)])
        self.db.commit()

    @_locked
    def synced_rejected(self) -> set[str]:
        """The rejected names as they were when this learning last compared with the shared teaching."""
        return {r["name"] for r in self.db.execute("SELECT name FROM synced_rejected")}

    @_locked
    def set_synced_rejected(self, names: set[str]) -> None:
        self.db.execute("DELETE FROM synced_rejected")
        self.db.executemany("INSERT INTO synced_rejected VALUES (?)", [(n,) for n in sorted(names)])
        self.db.commit()

    # --- personal signatures -------------------------------------------
    @_locked
    def learn(self, sid: str, name: str, category: str, c: Cycle) -> str:
        """Online update of a personal signature (running mean, min/max duration).

        One appliance can draw different power (a sauna with one, two or three
        elements on). Each power level gets its own signature with the same name,
        so they are not averaged into a level the appliance never has.
        Returns the id of the signature that was updated or created.
        """
        d = c.duration or 0.0
        best, best_rel = None, None
        for r in self.db.execute("SELECT * FROM personal WHERE name=?", (name,)):
            if r["phases"] != c.n_phases:
                continue
            rel = abs(c.total_w - r["power_w"]) / max(r["power_w"], 1.0)
            if rel <= SAME_MODE_TOL and (best_rel is None or rel < best_rel):
                best, best_rel = r, rel
        if best is None:
            new_id, k = sid, 2
            while self.db.execute("SELECT 1 FROM personal WHERE id=?", (new_id,)).fetchone():
                new_id, k = f"{sid}_{k}", k + 1
            self.db.execute(
                "INSERT INTO personal(id,name,category,phases,power_w,power_var,dur_min,dur_max,n,rise,q_ratio,s1,s2,s3)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (new_id, name, category, c.n_phases, c.total_w, abs(sum(c.dq)), d, d, 1,
                 c.rise_s, c.q_ratio, *c.split))
            self.db.commit()
            return new_id
        n = best["n"] + 1
        mean = lambda key, value: value if best[key] is None else best[key] + (value - best[key]) / n  # noqa: E731
        self.db.execute(
            "UPDATE personal SET power_w=?, power_var=?, dur_min=?, dur_max=?, n=?,"
            " rise=?, q_ratio=?, s1=?, s2=?, s3=? WHERE id=?",
            (best["power_w"] + (c.total_w - best["power_w"]) / n,
             best["power_var"] + (abs(sum(c.dq)) - best["power_var"]) / n,
             min(best["dur_min"], d), max(best["dur_max"], d), n,
             mean("rise", c.rise_s), mean("q_ratio", c.q_ratio),
             *(mean(k, v) for k, v in zip(("s1", "s2", "s3"), c.split)), best["id"]))
        self.db.commit()
        return best["id"]

    @_locked
    def rebuild_personal(self, now: float | None = None, keep_foreign: bool = False) -> int:
        """Re-learn all personal signatures from the cycles the user named, by how far each example can be trusted.

        An example named while the event ran (or within NAMED_LIVE_S after) is a timed one; one named later, or whose naming
        time is not known, counts LEVEL3_WEIGHT of it, and when timed examples of the appliance exist a later one that is far
        from all of them is not used. Newer examples outweigh older (HALF_LIFE_DAYS). An example that is half a pulse
        (under PULSE_S on fewer phases than the appliance's others) or far from the appliance's others is doubtful: it
        makes a weak signature of its own, which is only ever a suggestion. With keep_foreign the signatures of names
        no event here teaches (taught in another entry of the home) are kept as they are."""
        now = now or time.time()
        before = [dict(r) for r in self.db.execute("SELECT * FROM personal")]
        categories = {r["name"]: r["category"] for r in self.db.execute("SELECT name, category FROM personal")}
        rows = self.db.execute(
            "SELECT id, label, named_at FROM cycles WHERE label_src='user' AND end IS NOT NULL ORDER BY id").fetchall()
        self.db.execute("DELETE FROM personal")
        by_name: dict[str, list[dict]] = {}
        for r in rows:
            got = self.get_cycle(r["id"])
            if got and not got[0].changing:     # (those are read from the events themselves: changing_signatures)
                cyc = got[0]
                live = r["named_at"] is not None and cyc.start - 60 <= r["named_at"] <= (cyc.end or cyc.start) + NAMED_LIVE_S
                by_name.setdefault(r["label"], []).append({"cyc": cyc, "level": 2 if live else 3})
        for name, exs in by_name.items():
            good, weak = self._trusted(exs)
            for group, is_weak in ((good, False), (weak, True)):
                self._insert_modes(name, categories.get(name, "other"), group, now, is_weak)
        if keep_foreign:
            names = set(by_name)
            for b in before:
                if b["name"] not in names:
                    cols = [c for c in b if b[c] is not None]
                    self.db.execute(f"INSERT OR REPLACE INTO personal({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                                    [b[c] for c in cols])
        self.db.commit()
        return len(rows)

    @staticmethod
    def _trusted(exs: list[dict]) -> tuple[list[dict], list[dict]]:
        """The examples of one appliance split into those that may name events and the doubtful ones."""
        full_phases = max((e["cyc"].n_phases for e in exs if (e["cyc"].duration or 0.0) >= PULSE_S), default=0)
        timed = [e for e in exs if e["level"] == 2]

        def far(e, pool) -> bool:
            same = [o for o in pool if o is not e and o["cyc"].n_phases == e["cyc"].n_phases]
            if timed and e["level"] == 3:
                return False        # (a later naming is judged against the timed ones below)
            if timed:
                same = [o for o in same if o["level"] == 2]       # a timed one is judged by the timed ones only
            if len(same) < 2:
                return False
            mid = sorted(o["cyc"].total_w for o in same)[len(same) // 2]
            return abs(e["cyc"].total_w - mid) / max(mid, 1.0) > OFF_TOL

        good, weak = [], []
        for e in exs:
            c = e["cyc"]
            doubtful = ((c.duration or 0.0) < PULSE_S and 0 < c.n_phases < full_phases) or far(e, exs)
            if not doubtful and e["level"] == 3 and timed:
                mates = [o for o in timed if o["cyc"].n_phases == c.n_phases]
                doubtful = bool(mates) and all(abs(c.total_w - o["cyc"].total_w) / max(o["cyc"].total_w, 1.0) > OFF_TOL
                                               for o in mates)
            (weak if doubtful else good).append(e)
        return good, weak

    def _insert_modes(self, name: str, category: str, exs: list[dict], now: float, weak: bool) -> None:
        """One signature per power level (and phase count) of the examples, each the weighted mean of them."""
        if not exs:
            return

        def weight(e) -> float:
            age = max(0.0, now - e["cyc"].start) / 86400.0
            return (1.0 if e["level"] == 2 else LEVEL3_WEIGHT) * max(MIN_AGE_WEIGHT, 0.5 ** (age / HALF_LIFE_DAYS))
        modes: list[list[dict]] = []
        for e in sorted(exs, key=lambda e: -weight(e)):
            c = e["cyc"]
            for m in modes:
                mid = sum(weight(o) * o["cyc"].total_w for o in m) / sum(weight(o) for o in m)
                if m[0]["cyc"].n_phases == c.n_phases and abs(c.total_w - mid) / max(mid, 1.0) <= SAME_MODE_TOL:
                    m.append(e)
                    break
            else:
                modes.append([e])
        sid = signature_id(name) + ("_weak" if weak else "")
        for k, m in enumerate(modes):
            new_id = sid if k == 0 else f"{sid}_{k + 1}"
            ws = [weight(e) for e in m]
            tot = sum(ws)

            def mean(get):
                vals = [(w, get(e["cyc"])) for w, e in zip(ws, m) if get(e["cyc"]) is not None]
                t = sum(w for w, _ in vals)
                return sum(w * v for w, v in vals) / t if t else None
            durs = [e["cyc"].duration or 0.0 for e in m]
            self.db.execute(
                "INSERT INTO personal(id,name,category,phases,power_w,power_var,dur_min,dur_max,n,rise,q_ratio,s1,s2,s3,weak)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (new_id, name, category, m[0]["cyc"].n_phases, mean(lambda c: c.total_w), mean(lambda c: abs(sum(c.dq))),
                 min(durs), max(durs), len(m), mean(lambda c: c.rise_s), mean(lambda c: c.q_ratio),
                 *(mean(lambda c, i=i: c.split[i]) for i in range(3)), 1 if weak else 0))

    @_locked
    def unlabelled_cycles(self) -> list[tuple[int, Cycle]]:
        """Finished cycles nobody has named yet (a hint device's suggestion does not count)."""
        out = []
        for r in self.db.execute(
                "SELECT id FROM cycles WHERE status='new' AND end IS NOT NULL"
                " AND (label IS NULL OR label_src='context')").fetchall():
            got = self.get_cycle(r["id"])
            if got:
                out.append((r["id"], got[0]))
        return out

    @_locked
    def set_auto_label(self, cid: int, sig_id: str, score: float, label: str, src: str) -> None:
        self.db.execute("UPDATE cycles SET sig_id=?, score=?, label=?, label_src=?, status='auto' WHERE id=?",
                        (sig_id, score, label, src, cid))
        self.db.commit()

    @_locked
    def personal_rows(self) -> list[dict]:
        """The learned signatures as stored (seconds, watts): what an export of a contribution is made from."""
        return [dict(r) for r in self.db.execute("SELECT * FROM personal ORDER BY name, power_w")]

    @_locked
    def trusted_counts(self) -> dict[str, int]:
        """Per name the examples named while the event ran (trust level 2): what a contribution may stand on."""
        out: dict[str, int] = {}
        for r in self.db.execute("SELECT id, label, start, end, named_at FROM cycles WHERE label_src='user' AND end IS NOT NULL"):
            if r["named_at"] is not None and r["start"] - 60 <= r["named_at"] <= r["end"] + NAMED_LIVE_S:
                out[r["label"]] = out.get(r["label"], 0) + 1
        return out

    @_locked
    def personal_signatures(self):
        from .signatures import Signature, starter_block_max, without_parts
        block = starter_block_max()
        out = []
        for r in self.db.execute("SELECT * FROM personal"):
            conf = min(0.95, 0.5 + 0.1 * r["n"])
            # A thermostat load (sauna, heater, water heater) runs for an hour when cold and in
            # 20-second pulses when warm: how long it ran says nothing about what it is.
            thermo = {r["category"], guess_category(r["name"])} & {"sauna", "heating", "water"}
            out.append(Signature(
                id=r["id"], name=r["name"], category=r["category"], phases=r["phases"],
                power_w=r["power_w"], power_tol=max(0.08, 0.3 / (r["n"] ** 0.5)),
                dur_min_s=0.0,      # any appliance with a thermostat also runs in short pulses
                dur_max_s=1e9 if thermo else max(r["dur_max"] * 1.5, r["dur_min"] + 60),
                source="personal", confidence=conf, n=r["n"], longest_example_s=r["dur_max"], weak=bool(r["weak"]),
                split=None if r["s1"] is None else [r["s1"], r["s2"], r["s3"]],
                rise_s=r["rise"], q_ratio=r["q_ratio"],
                # a three-phase heater has an element per phase; its thermostat may switch them one at a time
                elements=bool(thermo) and r["phases"] == 3,
                # a thermostat load never runs unbroken for longer than its kind does (the starter library says how long)
                block_max_s=block.get("sauna", 0.0) if "sauna" in thermo else 0.0))
        return without_parts(out) + self.changing_signatures()

    @_locked
    def changing_signatures(self):
        """The appliances the user named from loads that change level (an induction hob), read from those events: the phases
        any of them used, their typical mean power and how many there were. So such an appliance is one of the home's
        appliances like any other, and renaming, removing or taking back the name needs nothing of its own."""
        from .signatures import Signature
        rows: dict[str, list] = {}
        for r in self.db.execute("SELECT label, start, end, dp1, dp2, dp3, mean_w FROM cycles WHERE status='labelled'"
                                 " AND label IS NOT NULL AND mean_w IS NOT NULL AND end IS NOT NULL ORDER BY start"):
            rows.setdefault(r["label"], []).append(r)
        have = {r["name"]: r["category"] for r in self.db.execute("SELECT name, category FROM personal")}
        out = []
        for name, got in rows.items():
            # every phase that any run used clearly counts the same: the left plates on one, the right ones on another
            used = frozenset().union(*(Cycle(0, 0, [r["dp1"], r["dp2"], r["dp3"]]).lines for r in got))
            means = sorted(r["mean_w"] for r in got)
            lengths = [r["end"] - r["start"] for r in got]
            out.append(Signature(
                id=f"{signature_id(name)}_changing", name=name, category=have.get(name) or guess_category(name),
                phases=max(1, len(used)), power_w=means[len(means) // 2], power_tol=CHANGING_TOL,
                dur_max_s=max(lengths) * 3, source="personal", confidence=min(0.95, 0.5 + 0.1 * len(got)), n=len(got),
                longest_example_s=max(lengths), split=[1.0 / len(used) if i in used else 0.0 for i in range(3)] if used else None,
                changing=True))
        return out

    # --- context labels --------------------------------------------------
    @_locked
    def add_context(self, ts: float, entity: str, state: str) -> None:
        self.db.execute("INSERT INTO context VALUES (?,?,?)", (ts, entity, state))
        self.db.commit()

    @_locked
    def add_context_many(self, rows: list[tuple[float, str, str]]) -> int:
        """Add hint changes from history, skipping ones already stored. Returns how many were added."""
        added = 0
        for ts, entity, state in rows:
            if self.db.execute("SELECT 1 FROM context WHERE entity=? AND ts BETWEEN ? AND ? LIMIT 1",
                               (entity, ts - 1, ts + 1)).fetchone() is None:
                self.db.execute("INSERT INTO context VALUES (?,?,?)", (ts, entity, state))
                added += 1
        self.db.commit()
        return added

    @_locked
    def context_near(self, ts: float, window: float = 15.0) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM context WHERE ts BETWEEN ? AND ?",
                               (ts - window, ts + window)).fetchall()

    @_locked
    def reliability(self, since: float, window: float = 15.0) -> dict[str, tuple[int, int]]:
        """For each device: (changes seen, changes that had a power event within `window` seconds)."""
        rows = self.db.execute(
            "SELECT entity, COUNT(*) AS total, SUM(EXISTS(SELECT 1 FROM cycles c"
            " WHERE c.start BETWEEN context.ts - ? AND context.ts + ?)) AS hits"
            " FROM context WHERE ts >= ? GROUP BY entity", (window, window, since)).fetchall()
        return {r["entity"]: (r["total"], r["hits"] or 0) for r in rows}

    # --- what tends to happen together -----------------------------------
    @_locked
    def add_assoc(self, bucket: str, entities: set[str]) -> None:
        for e in entities:
            self.db.execute("INSERT INTO assoc VALUES (?,?,1) ON CONFLICT(bucket, entity)"
                            " DO UPDATE SET n = n + 1", (bucket, e))
        self.db.commit()

    @_locked
    def best_assoc(self, bucket: str) -> tuple[str, int, int] | None:
        """(entity, count, total) for the entity seen most often with this kind of cycle."""
        rows = self.db.execute("SELECT entity, n FROM assoc WHERE bucket=? ORDER BY n DESC", (bucket,)).fetchall()
        if not rows:
            return None
        return rows[0]["entity"], rows[0]["n"], sum(r["n"] for r in rows)

    @_locked
    def cycles_near(self, ts: float, window: float) -> list[tuple[int, Cycle, sqlite3.Row]]:
        out = []
        for r in self.db.execute("SELECT id FROM cycles WHERE start BETWEEN ? AND ? AND end IS NOT NULL",
                                 (ts - window, ts + window)).fetchall():
            got = self.get_cycle(r["id"])
            if got:
                out.append((r["id"], got[0], got[1]))
        return out

    @_locked
    def set_suggestion(self, cid: int, label: str) -> None:
        self.db.execute("UPDATE cycles SET label=?, label_src='context' WHERE id=? AND status='new'"
                        " AND (label IS NULL OR label_src='context')", (label, cid))
        self.db.commit()

    @_locked
    def purge_hints(self, keep: set[str], names: set[str]) -> tuple[int, int]:
        """Drop hint counts of entities not in keep, and suggestions not in names."""
        rows = [r["entity"] for r in self.db.execute("SELECT DISTINCT entity FROM assoc")]
        gone = [e for e in rows if e not in keep]
        removed = 0
        for e in gone:
            removed += self.db.execute("DELETE FROM assoc WHERE entity=?", (e,)).rowcount
        sugg = [r for r in self.db.execute(
            "SELECT id, label FROM cycles WHERE status='new' AND label_src='context'") if r["label"] not in names]
        for r in sugg:
            self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL WHERE id=?", (r["id"],))
        self.db.commit()
        return removed, len(sugg)

    @_locked
    def purge_impossible(self, fits) -> tuple[int, int]:
        """Drop hint counts and hint names that cannot be true; fits(entity or name, phases, watts, is_entity)."""
        removed = cleared = 0
        for r in self.db.execute("SELECT bucket, entity FROM assoc").fetchall():
            phases, _, b = r["bucket"].partition(":")
            try:
                ok = fits(r["entity"], int(phases), 1.2 ** int(b), True)
            except ValueError:
                continue
            if not ok:
                removed += self.db.execute("DELETE FROM assoc WHERE bucket=? AND entity=?",
                                           (r["bucket"], r["entity"])).rowcount
        for r in self.db.execute("SELECT id, label FROM cycles WHERE label IS NOT NULL"
                                 " AND label_src IN ('context', 'auto:hint')").fetchall():
            got = self.get_cycle(r["id"])
            if got and not fits(r["label"], got[0].n_phases, got[0].total_w, False):
                self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, status='new' WHERE id=?", (r["id"],))
                cleared += 1
        self.db.commit()
        return removed, cleared

    @_locked
    def top_assoc(self, limit: int = 10) -> list[tuple[str, str, int]]:
        return [(r["bucket"], r["entity"], r["n"]) for r in self.db.execute(
            "SELECT bucket, entity, n FROM assoc ORDER BY n DESC LIMIT ?", (limit,))]

    # --- metered devices ------------------------------------------------------
    @_locked
    def save_meter(self, entity: str, sxx: float, sxy: list[float], n: int) -> None:
        self.db.execute("INSERT OR REPLACE INTO meters VALUES (?,?,?,?,?,?)", (entity, sxx, *sxy, n))
        self.db.commit()

    @_locked
    def save_twin(self, a: str, b: str) -> None:
        """Two devices that measure the same load (a car and its charger, indoor units of one heat pump)."""
        self.db.execute("INSERT OR IGNORE INTO twins VALUES (?,?)", tuple(sorted((a, b))))
        self.db.commit()

    @_locked
    def load_twins(self) -> set[frozenset]:
        return {frozenset((r["a"], r["b"])) for r in self.db.execute("SELECT a, b FROM twins")}

    @_locked
    def load_meters(self) -> dict[str, tuple[float, list[float], int]]:
        return {r["entity"]: (r["sxx"], [r["sxy1"], r["sxy2"], r["sxy3"]], r["n"])
                for r in self.db.execute("SELECT * FROM meters")}
