"""Home Assistant glue for the appliance learning engine (opt-in, local only)."""
from __future__ import annotations

import copy
import re

import logging
import os
import time
from collections import Counter, defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timedelta
from functools import partial

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util, slugify

from . import sensor_link, always_on, boost_test, day_one, euros, finished, marks as marks_mod, identified as identified_mod, justnow, pairing, turn_on, long_on as warn_mod, fuse as fuse_mod
from .const import DEFAULT_HISTORY_STEP, DOMAIN, HISTORY_STEP, KIND, KIND_HUB
from .nilm import Library, Model, NilmEngine, Store
from .naming import KIND_TYPE, TYPE_KIND, TYPES, category_of_type, guess_type
from . import appliance_list, compressors, kind_idle, saved_offer
from .nilm.categories import guess_category
from .nilm.engine import BIG_W, Result, far_below
from .nilm.signatures import Cycle
from . import changes, chat as chat_mod, describe, household, teaching
from .nilm.history import context_changes, context_state, on_spans, resample, to_float
from .nilm import groups as groups_mod
from .nilm import runs as runs_mod
from . import stallwatch
from .nilm import series as series_mod
from .nilm import smallcycles
from .nilm.meters import LATE_WINDOW_S, MATCH_WINDOW_S, RUNNING_W, Meter as DeviceMeter, Meters, TrendTracker, cycle_bucket
from .nilm.signatures import BUILT_IN_GUESSES, active_lines, bucket_of, even_split, lines_text, name_fits, other_phase, phases_fit, score, whole_load
from .nilm.store import NAMED_LIVE_S, signature_id
from . import ask as ask_mod
from . import fix as fix_mod
from . import announce as announce_mod
from . import statement, tell
from ..common import device_entry_ids, registry_devices
from .ai import AI_ASK, AI_CHAT, AI_ENTITY, AI_QUICK, async_explain, async_suggest, event_facts, when_text
from .homecontext import HomeContext
from .contribute import async_export
from .library_sync import community_entries
from .source import Meter, Price, kwh as to_kwh, watts as to_watts

_LOGGER = logging.getLogger(__name__)

EVENT_UNKNOWN = f"{DOMAIN}_unknown_appliance"
EVENT_DETECTED = f"{DOMAIN}_appliance_detected"
CHARGING_STATES = {"charging", "on", "true"}
NOTE_IDLE_WATCH = "idle_watch"
NOTE_SMALL_CYCLES = "small_cycles"
SUGGESTED = "suggested"           # a new appliance announced by name: one load was seen and waits for the owner's Yes
NOTE_ANNOUNCED = "announced"      # the runs the owner announced and how each turned out (announce.py)
SMALL_CYCLES_DAYS = 3
SMALL_CYCLES_EVERY_S = 20 * 3600
COOLING_SEEN_KEEP_S = 7 * 86400     # a suggestion shown for a cycle is kept this long while that cycle is found, whatever else is found
NOTE_COOLING_SEEN = "cooling_seen"
SMALL_CYCLES_KEEP_S = 7 * 86400      # cycles found before are kept this long when a newer search finds none
IDLE_HISTORY_DAYS = 10
# words of a charger's or a car's name that say nothing about which car it is
CHARGE_STOP_WORDS = frozenset({"charger", "chargers", "charging", "charge", "wallbox", "box", "left", "right", "car", "cars",
                               "ev", "garage", "home", "station", "plug", "the", "and", "power", "energy", "sensor", "meter",
                               "vänster", "höger", "vasen", "oikea", "laddare", "laddbox", "lataus", "latauspiste", "auto", "bil"})
CHARGE_FACTOR_MAX = 3.0   # a day's booked sessions are scaled up to the charger's own counter by at most this much
BIG_STEP_W = 9000.0      # a jump this large in the house reading is kept for diagnostics
NOTE_HEATERS = "heaters_checked"     # the note that the events named as a three-phase heater were checked once
NOTE_STEPS = "steps_metered_checked_2"   # the note that the unnamed events were compared once with the devices' own 5-minute figures
NOTE_LONG_METERED = "long_metered_checked"   # the note that the long events named after a measured device were compared with its own energy
METERED_OVER = (1.5, 0.3)    # such an event may claim this many times the device's own energy, and this many kWh more
METERED_COVER = 0.9          # ... when its figures cover this share of the event
NOTE_LONG = "long_events_checked"   # the note that the long events were compared with the meter's statistics once
LONG_MIN_S = 1200           # an event at least this long is checked ...
LONG_COVER_S = 600          # ... in the hours it was on for at least this long ...
LONG_MARGIN = 0.08          # ... and is not one load when it needs this much more energy than the meter measured
LONG_FINE_MIN = 3           # ... or, with 5-minute figures (at least this many inside it), when the power was away in most
ASK_BACK_S = 14 * 86400     # an event that lost its name is asked about again when it is newer than this
ALONE_MIN_S = 600           # a heater's event at least this long ...
ALONE_GAP_S = 2 * 3600      # ... with no other this close may be a car charging
NOTE_APART = "plugs_apart"  # the note with pairs of plugs that turned out to be two loads
MIXED = "mixed"          # the group of a signature that is several appliances running together
MIX_JOIN = " + "
MIXED_HINT_W = 10000.0   # more than any single home appliance draws
PROGRAM_HOLD_S = 1200   # the steps of a wash or dish program this close together are one run
PROGRAM_WORDS = re.compile(r"disk|dish|astianpesu|tvätt|wash|pesukone|tork|dryer|kuivaus", re.I)
RHYTHM_S = 1800         # an appliance that ran this recently is believed sooner when it starts again
RESTORE_S = 4 * 3600   # at start, the last hours of the meter are replayed to find the loads already on
ANSWER_V = 6             # the saved day-one picture and week-in-money answer are made again when a build changes how they are worked out
HOLD_S = 300   # a named appliance counts as running this long after its last cycle
# Sensors that are not real devices of their own (estimates, sums, this meter itself)
EXCLUDED_PLATFORMS = {
    "powercalc", "template", "integration", "utility_meter", "statistics", "min_max",
    "derivative", "filter", "group", "cozify_han", "cozify_energy", "cozify_han_dev", "cozify",
    # the computer's own sensors (a CPU warming up is not an appliance)
    "systemmonitor", "glances", "hassio", "netdata", "proxmoxve", "rpi_power",
}


def _is_load(hass: HomeAssistant, e: er.RegistryEntry) -> bool:
    """This integration's own entities: a device behind a Cozify HUB can be a load; a Cozify HAN (a meter), a
    3-phase meter behind a hub (a learning meter of its own) and the learnings' own entities never are."""
    entry = hass.config_entries.async_get_entry(e.config_entry_id) if e.config_entry_id else None
    if entry is None or entry.data.get(KIND) != KIND_HUB:
        return False
    uid = e.unique_id or ""
    if "_nilm_" in uid or "_appliance_" in uid:
        return False
    if e.device_id:
        reg = er.async_get(hass)
        keys = {x.unique_id or "" for x in er.async_entries_for_device(reg, e.device_id,
                                                                        include_disabled_entities=True)}
        if all(any(k.endswith(f"_phase_power_{i}") for k in keys) for i in (1, 2, 3)):
            return False
    return True


# Other integrations showing a Cozify HAN (this one or another) are meters, not loads.
HAN_DEVICE = re.compile(r"cozify[\s_-]*han", re.IGNORECASE)
# Power a charger offers or a device exports is not what it draws.
PHASE_SENSOR = re.compile(r"(phase_?[abc123]|_l[123])(_|$)", re.I)
NOT_DRAWN = re.compile(r"_(offered|export|active_export)(_|$)")
WATCH_MORE = 3          # "I don't know, keep watching": asked again after this many more of the same kind ...
WATCH_SCORE = 0.6       # ... or when the learning has a guess at least this good that it did not have then
# A power sensor that is not what is drawn now (a car's "last charge average power", a peak, a limit):
# following it would hold a load that is over, and show one device twice.
NOT_LIVE = re.compile(r"(?<![a-z])(last|previous|average|avg|mean|peak|max|maximum|min|minimum|limit|rated|"
                      r"forecast|target|session)(?![a-z])", re.I)


def _is_live(entry) -> bool:
    """False when the sensor's own name (not the device's) says it is a past, typical or allowed power."""
    own = " ".join(x for x in (entry.original_name, entry.translation_key) if x)
    if not own and entry.device_id:
        return True             # the device's main sensor: its entity id is the device's name
    return not NOT_LIVE.search((own or entry.entity_id.split(".", 1)[1]).replace("_", " "))

HINT_DOMAINS = {"switch", "fan", "water_heater", "climate"}
MAX_AUTO_ENTITIES = 400
APPLIANCE_WORDS = re.compile(r"fridge|freezer|kyl|frys|jääkaappi|jaakaappi|pakastin|sauna|bastu|boiler|varmvatten", re.I)
_SENSOR_WORDS = re.compile(r"[\s_-]*(temperature|temperatur|lämpötila|ruuvi|sensor|anturi)$", re.I)


def _model(dev) -> str | None:
    """A device's model; a child device has none (and asking it is deprecated)."""
    return None if type(dev).__name__ == "ChildDeviceEntry" else getattr(dev, "model", None)


def _clean_sensor_name(name: str) -> str:
    """'Kitchen Fridge Ruuvi Temperature' -> 'Kitchen Fridge'."""
    prev = None
    while prev != name:
        prev, name = name, _SENSOR_WORDS.sub("", name).strip()
    return name or prev


def _timestamp(value) -> float | None:
    """A time from the recorder: a datetime, an ISO string or seconds."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        value = dt_util.parse_datetime(value)
    return value.timestamp() if value is not None else None


AUTO_APPLIANCE_N = 5    # a name given automatically becomes an appliance after this many cycles in 30 days
# Integrations of fixed EV chargers, and of cars (whose own sensor also shows charging elsewhere).
CHARGER_PLATFORMS = {"wallbox", "ocpp", "easee", "zaptec", "go_echarger", "goecharger", "tesla_wall_connector",
                     "ohme", "myenergi", "evse_load_balancer", "openevse", "keba", "alfen_wallbox", "peblar",
                     "charge_amps", "chargeamps", "garo", "webasto_unite", "v2c", "elli", "nrgkick"}
VEHICLE_PLATFORMS = {"polestar", "polestar_api", "tesla_fleet", "teslemetry", "tessie", "tesla_custom",
                     "volkswagen_we_connect_id", "volkswagencarnet", "cupra_we_connect", "myskoda", "audiconnect",
                     "bmw_connected_drive", "mercedesme", "mbapi2020", "kia_uvo", "hyundai_kia_connect",
                     "renault", "vag_connect", "aximote", "nissan_leaf", "volvo", "volvooncall", "ford", "fordpass", "toyota", "jlrincontrol",
                     "smart", "byd", "mg_saic", "porsche", "zeekr"}
SAUNA_WORDS = re.compile(r"sauna|bastu|kiuas", re.I)
METER_SLOW_S = 60.0     # a plug reports within this time; shorter cycles it may miss
SAME_HITS = 2           # a plug and a named appliance switching together this often: ask if they are one
SAUNA_WARM_C = 40.0     # a sauna heater that pulses is in a warm sauna (a sensor low on the wall shows 50)
SAUNA_RISE_C = 1.5      # or in one getting warmer (in the last 15 minutes)
SINGLE = {"sauna", "ev"}   # a recognised guess of these is not shown next to your own appliance of the same kind
_SERIAL = re.compile(r",?\s*(SN|S/N|serial)\s*[:#]?\s*\w+$", re.I)
NEAR_EVENT_S = 180      # how far around an event the measured devices' changes are told to the AI
ASK_CALLS = 3          # a question is sent to the AI Task at most this often (look-ups in between)
ASK_TIME_S = 75         # and takes at most this long in all
MAX_REPLY = 1200        # the longest answer the one box shows, several remarks answered together
UNDO_S = 600.0         # a naming or an ignoring can be taken back for this long
TEACH_LOG = "teach_log"  # the note with the last teachings: when, what, which events, because of what (tap, chat, statement, notification)
TEACH_KEEP = 50
GUEST_CAR = {"en": "Guest car", "sv": "Gästbil", "fi": "Vieras auto"}      # a charging session of a car that is not ours
EDIT_OPEN_S = 1800      # the details of a picked appliance close after this long (longer than writing a question takes)
ASK_ABOUT = re.compile(r"^(?:About|Om|Laitteesta) ([^\n]{1,120}?): ")      # how the box of an appliance begins its messages
COOL_WORDS = re.compile(r"fridge|freezer|kylskåp|kyl/frys|\bkyl(en)?\b|\bfrys(en)?\b|frysbox|jääkaappi|jaakaappi|pakastin", re.I)
NOTE_SENSOR_LINKS = "sensor_links"     # which sensor sits in or next to which appliance, from when to when
THERMAL_EVERY_S = 600   # how often the temperature series of fridges and freezers are read again
CHOICES = 3             # one-tap names offered for an unknown event
RHYTHM_WORDS = {"steady": "one steady block per run", "cycling": "regular pulses, like a thermostat",
                "bursts": "irregular bursts"}      # how the AI is told a group's rhythm
LIST_MIN_W = 300            # unknown events smaller than this are counted, not listed for naming
NOTIFY_SAME_H = 6       # one "unknown appliance" event per kind of load in this many hours
NOTIFY_MAX_H = 4        # and at most this many in one hour, whatever they are
# A reading can catch only part of a short event. These rules keep such fragments stored and listed, but unasked.
SHORT_EVENT_S = 20      # an event this short (one or two readings) is a fragment, not a run
PULSE_WINDOW_S = 300    # a known appliance that pulsed twice or more within this long is "running in pulses"
PULSE_LOG = 12          # pulses remembered per appliance
PHASE_SLACK = 1.15      # a fragment may reach this far over the appliance's own power on a phase
ACTIVE_SHARE = 0.25     # a phase carries the load when it has at least this share of the strongest phase
SURGE_MAX_W = 1000      # a lone one-phase fragment of at most this power ...
SURGE_Q_RATIO = 0.25    # ... with at least this much reactive power (a motor starting) is not asked about
NAME_SUFFIXES = (" charging power", " power", " effekt", " teho", " current power")

def _now() -> float:
    return time.time()


SERVICE_LABEL = vol.Schema({
    vol.Required("cycle_id"): vol.Coerce(int),
    vol.Optional("entry_id"): cv.string,
    vol.Required("name"): str,
    vol.Optional("category", default="other"): str,
})
SERVICE_IGNORE = vol.Schema({vol.Required("cycle_id"): vol.Coerce(int), vol.Optional("entry_id"): cv.string})
SERVICE_ANSWER_SAME = vol.Schema({
    vol.Required("device"): cv.string, vol.Required("appliance"): cv.string,
    vol.Required("answer"): vol.In(["same", "different", "not_sure"]), vol.Optional("entry_id"): cv.string})
SERVICE_HISTORY = vol.Schema({
    vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=30)),
    vol.Optional("entry_id"): cv.string,
    vol.Optional("phase_entities"): vol.All(cv.entity_ids, vol.Length(min=1, max=3)),
})


SERVICE_RECALCULATE = vol.Schema({
    vol.Optional("entry_id"): cv.string,
    vol.Optional("start_date"): cv.date,
    vol.Optional("end_date"): cv.date,
    vol.Optional("prices"): vol.All(cv.ensure_list, [vol.All([vol.Coerce(float)], vol.Length(min=2, max=2))]),
    vol.Optional("dry_run", default=True): cv.boolean,
    vol.Optional("restore"): cv.string,
})

SERVICE_EXPORT = vol.Schema({
    vol.Optional("entry_id"): cv.string,
    vol.Optional("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3650)),
    vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
    vol.Optional("limit", default=500): vol.All(vol.Coerce(int), vol.Range(min=1, max=2000)),
})


def per_phase(dp, total_w) -> list[int]:
    """How the total power of an event is shared over L1, L2 and L3, in watts (adding up to the total)."""
    parts = [abs(x) for x in dp]
    whole = sum(parts) or 1.0
    return [round(total_w * x / whole) for x in parts]


class NilmRuntime:
    """Owns the engine for one config entry."""

    def __init__(self, hass: HomeAssistant, entry, store: Store, model: Model | None = None,
                 meter: Meter | None = None):
        self.hass = hass
        self.entry = entry
        self.store = store
        self.meter = meter or Meter(power=[])
        self.price = Price(hass, self.meter.price, getattr(self.meter, "price_slots", None))
        self.live = None            # the live readings (source.LiveSource), set when the entry starts
        self._mask_open: dict[str, float] = {}
        self._mask_spans: list[tuple[float, float]] = []
        library = Library.load_seed(hass.config.language)
        store.translate_labels(library.other_names)
        library.blind = self.meter.phases == 1      # one total power: the phases are not known
        self.engine = NilmEngine(store, library=library, mask_pred=self._masked, model=model)
        self.patterns: dict[str, dict] = {}
        self.thermal_note = "not run yet"
        self._floor_est: float | None = None         # the level worked out from the recorded hours, until the meter's own is known
        self._small_note = ""                         # how the last search for small cycles went (shown in the status)
        self._small_found_at = 0.0
        self._searched_at = 0.0                         # when a search for small cycles last RAN (the "at" of the status is shifted to retry soon)
        self._cooling_seen: dict[str, dict] = {}        # name -> {"anchor": the cycle shown for it, "at": when it was last found}
        self._cooling_seen_saved: dict = {}
        self._cooling_diag: dict = {}                   # per cooling item of the household list: why it has a row or not
        self._ao_saved: dict = {}                       # the saved always-on answers as last read (status only)
        self._boost_keep: dict | None = None            # the row of the test that is going on, kept until it ends
        self._small_cycles: list[dict] = []           # steady 15-100 W cycles found in the phase power (nilm/smallcycles.py)
        self._new_sug: list[dict] = []               # new appliances announced by name whose one run waits for a Yes (from the note, read in the executor)
        self._ao_rows: list[dict] | None = None      # the always-on rows, made in the background: a state never reads the store
        self.thermal: dict[str, dict] = {}          # appliances seen in their own temperature: name -> state
        self.series: dict[str, dict] = store.load_series()   # kind of run -> the temperature that follows it
        self._rejected: set[str] = set()
        self._apply_rejected()
        self.runs: dict[str, dict] = {}
        self.history: dict = {}
        self.editing: dict = self._blank_edit()
        self._edit_timer = None
        # Metered devices (EV chargers, plugs) and temperature trends (1.6.0)
        self.meters = Meters(on_learned=self._save_meter)
        self.meters.price_at = lambda ts: self.price_at(ts) if self.price_at else None
        self._device_name: dict[str, str] = {}
        self.meters.known_twins = store.load_twins()
        self.meters.on_twin = self._on_twin
        self.meters.apart = {frozenset(p) for p in store.note(NOTE_APART) or [] if len(p) == 2}
        self.meters.on_apart = self._on_apart
        self.notes = changes.load(store)            # facts to remember, stopped and wanted devices
        self.idle_watch = kind_idle.IdleWatch()      # when the home's air heat pump units were not off
        self.idle_watch.load(store.note(NOTE_IDLE_WATCH))
        kept = store.note(NOTE_SMALL_CYCLES) or {}
        self._small_at = float(kept.get("at") or 0.0)
        self._small_found_at = float(kept.get("found_at") or kept.get("at") or 0.0)
        self._links: list[dict] = [k for k in (store.note(NOTE_SENSOR_LINKS) or []) if isinstance(k, dict) and k.get("sensor") and k.get("appliance")]
        self._link_evidence: dict[str, dict] = {}         # appliance -> what its linked sensor shows about the load behind its suggestion
        seen = store.note(NOTE_COOLING_SEEN) or {}
        self._cooling_seen = {n: v for n, v in seen.items() if isinstance(v, dict) and isinstance(v.get("anchor"), dict)} if isinstance(seen, dict) else {}
        self._cooling_seen_saved = {n: dict(v) for n, v in self._cooling_seen.items()}     # when a search last found something
        self._small_cycles = [c for c in kept.get("cycles") or [] if isinstance(c, dict)]
        if kept.get("v") != smallcycles.DETECTOR_VERSION:      # found by an older detector: search again at the start
            self._small_cycles, self._small_at = [], 0.0
        if not self._small_cycles:
            self._small_at = 0.0                      # an empty result is never kept over a start
        self._small_note = f"kept {len(self._small_cycles)}"
        self.meters.pinned = set(self.notes["pinned"])
        self._stopped: dict[str, tuple] = {}        # sensors stopped since the start, to take back
        self._undo: list = []                       # how to take back what the last tap did
        # What the chat remembers (chat.py): a conversation for each question, kept in the database, and the facts told to it
        self.chats = chat_mod.Chats(store.note(chat_mod.NOTE_CHATS))
        self._home_note = dict(store.note(chat_mod.NOTE_AI_HOME) or {})
        self.memory = chat_mod.Memory(store.note(chat_mod.NOTE_MEMORY), legacy=self.notes.get("facts") or [])
        if self.notes.get("facts"):                 # facts kept by an earlier version now live with the others
            self.notes["facts"] = []
            store.set_note(chat_mod.NOTE_MEMORY, self.memory.dump())
            store.set_note(changes.NOTE, self.notes)
        self._ask_pending = ""                                  # the sentence being read now
        self._ai_used = ""                                      # the AI Task that answered last
        self.ai_notice = ""                                     # said once: the chosen AI Task failed or is gone, the main one answered
        self._ask_for = None                                    # the event the answer on screen was given for
        self._report_offer: dict | None = None                  # a clear fault the chat saw: offered once, never sent by itself
        self._faults_offered: set[str] = set()
        self._undo_event = None                                 # the last naming or ignoring, to take back
        self._meter_sums = store.load_meters()
        self._daily = store.load_daily(dt_util.now().date().isoformat())   # metered energy so far today
        self._counters: dict[str, str] = {}         # power sensor -> the same device's energy counter
        self._counter_base: dict[str, float] = {}   # its reading (kWh) at midnight
        self._counter_acc: dict[str, float] = {}    # what it has added today (kWh), through its own resets
        self._counter_last: dict[str, float] = {}   # its last reading (kWh)
        self._peaks = store.load_peaks()            # highest power each measured device has shown
        base = self._daily.pop("__base__", None)
        if base:
            self.meters.base_w = base[0]
        self._auto_names: dict[str, str] = {}      # automatically recognised appliances: name -> category
        self._alias: dict[str, str] = {}           # recognised name -> the user's own appliance of that kind
        # kWh imported today: the meter's own counter since midnight, else its power added up
        self.total_today = self.meter_today
        self._counter_midnight: float | None = None     # the meter's energy counter at midnight (kWh)
        self._live_day: str | None = None
        self._live_ts: float | None = None
        self._live_kwh = 0.0                            # power added up since the start (kWh)
        self._live_before = 0.0                         # today's energy before the start, from the statistics
        self._today_read = False                        # the statistics for today have been read
        self.trends = TrendTracker()
        self._names: dict[str, str] = {}
        self._kind: dict[str, str] = {}
        self.engine.namer = self._namer
        self.engine.trim = self._trim_metered
        self.engine.measured = lambda: [*self.metered_appliances(), *self.thermal]
        self._meter_names: dict[str, str] = store.meter_names()
        self.period_rows: dict[str, dict] = {}
        self._same: dict[tuple[str, str], int] = {}
        self._same_at: dict[tuple[str, str], list[float]] = {}      # when they switched together (the evidence)
        self._not_same: set[tuple[str, str]] = store.not_same()     # the user said: different things
        self._ready = False
        self.engine.judge = self._judge
        self.engine.library.skip = household.absent_seeds(entry.options)
        self.engine.library.absent_kinds = household.absent_kinds(entry.options)   # ... also for shared signatures
        self.engine.library.wrong = store.wrong_pairs()
        self.engine.library.add_models(appliance_list.model_texts(entry.options))   # models the household named
        describe.apply(self.engine.library, appliance_list.described(entry.options))  # what the user described
        self.engine.library.set_community(community_entries(hass))      # the shared library, after all of that
        self.engine.local_hour = lambda ts: dt_util.as_local(dt_util.utc_from_timestamp(ts)).hour
        self.engine.hint_name = self._hint_name
        self.engine.trusted_hints = set(entry.options.get("appliance_context_entities") or [])
        # name earlier unknown cycles that match the user's own signatures
        self.engine.reclassify()
        self.last: dict | None = None
        self._told: list[tuple[float, int, float]] = []    # (time, phases, power) of the unknown events announced
        self._pulses: dict[str, list[tuple[float, list[float]]]] = {}   # appliance -> its recent (time, W per phase)
        self.listeners: list = []     # sensors to refresh
        self._unsub: list = []
        self._replaying = False
        # the main meter's group circuits, subtracted from its history too (learning.py):
        # () -> [{"power": [L1, L2, L3], "export": [L1, L2, L3] or []}]
        self.history_groups: Callable[[], list[dict]] | None = None
        # Per named appliance: latest cycle and energy today (for the appliance entities)
        self.seen: dict[str, dict] = store.last_by_label()
        # The total price (minor units per kWh) at a time, and the currency: from the price entity, if any
        self.price_at = self.price.price_at if self.meter.price else None
        self.currency = self.price.currency if self.meter.price else None
        self.cost_today: dict[str, float] = {}
        self.energy_today: dict[str, float] = {}
        self._energy_day: str | None = None
        # What the chargers' sessions were for (charging.py): charger name -> who -> {kwh, cost} today, and the names
        # of the cars (and the guest car) that have had charging booked, kept over restarts so their tiles stay
        self.charge_split: dict[str, dict[str, dict]] = {}
        self._charge_labels: set[str] = set(store.note("charge_labels") or [])
        self.refresh_energy()
        self.on_new_appliance = None   # set by the binary_sensor platform
        self.last_history: dict | None = None
        self.history_running: dict | None = None
        # What the user is naming from the dashboard (select, text and button entities)
        self.naming: dict = self._blank_naming()
        self.big_steps: deque = deque(maxlen=20)   # the last readings that jumped by BIG_STEP_W or more (diagnostics)
        self._prev_sample: tuple[float, list[float], list[float]] | None = None
        self._fuse_issue = False
        self._just = justnow.JustOn()               # "what just turned on?" on the phone (off unless the owner switched it on)
        self._just_loaded = False
        self._fuse = fuse_mod.FuseWatch()           # a phase close to the main fuse (reported by a Cozify HAN)
        self._on_since: dict[str, float] = {}       # appliance -> when it was first seen on in this run (long-on warning)
        self._usual_h: dict[str, float | None] = {}   # appliance -> the usual longest run in hours (cached, from the store)
        self._usual_at = 0.0
        self._warned: set[str] = set()
        self._trace: deque = deque(maxlen=90)       # the last readings (ts, residual, q): the quiet that "turn it on now" measures against
        self._turnon: turn_on.Session | None = None
        self._boost: boost_test.Session | None = None     # 'Test it': one test at a time, kept in memory (it ends by itself after 30 minutes)
        self._boost_timer = None
        self._boost_check = None
        self._boost_hist: deque = deque(maxlen=800)       # about an hour of readings, thinned to one in 5 s, for the test's look back
        self._boost_quiet = False                          # the owner stopped it: no reminder at the end
        self._recent: deque = deque(maxlen=8)       # the last readings, kept with a big event
        self.flow_period = "today"                  # what the dashboard's flow chart shows (not kept over a restart)
        self.stats: dict = {}
        self._stats_at = 0.0
        self._reliability_at = 0.0
        self._unreliable_logged: set[str] = set()
        self._skipped: set[int] = set()   # events the user skipped for now
        self._patterns: dict[int, dict] = {}    # a listed group's newest event -> {"ids": every event of it, "summary"}
        self._pat_cache: tuple | None = None    # (key of the unnamed events, the groups made from them)
        self._units_asked: set[str] = set()      # power figures already asked about ("is that kWh per run?"): asked once
        self.last_teaching: dict | None = None      # the last teaching, for the plain line after it
        self.last_result: dict | None = None     # what the last answer to a question did: {"kind", "n", "of", "at"}
        self.ai_answers: dict[int, dict] = {}   # event id -> {"names": [...], "note": "..."} from the user's AI Task
        self.ai_state = "idle"                  # idle, asking, failed (done = an answer exists for the picked event)
        self.tell_text = ""                     # the sentence typed under "Tell what happened"
        self.tell = {"state": "idle", "assign": [], "names": [], "advice": ""}   # see tell.py
        # what the user said about a load that is on (statement.py): kept in the database, so a restart does not lose it
        self._pending = store.statements((statement.STATE_PENDING,), 50)
        self._statements_recent: list[dict] = []
        self._statement_named = False
        self._tell_timer = None
        self.fix_text = ""                      # the sentence typed under "Correct something" (fix.py)
        self.fix = {"state": "idle", "action": None}
        self.ask_text = ""                      # the one sentence box (ask.py)
        self.ask = {"state": "idle", "kind": None, "answer": "", "name": ""}   # idle, reading, failed, answer, proposal(name)

    # --- masking of loads we already know (e.g. EV chargers) --------------
    def _masked(self, ts: float, step_w: float | None = None) -> bool | str:
        if self._mask_open and min(self._mask_open.values()) <= ts:
            return True
        if any(a <= ts <= b for a, b in self._mask_spans[-200:]):
            return True
        # a subtracted device (e.g. an EV charger) changed power: its sensor may lag the meter
        return self.meters.changing(ts, step_w=step_w) or False

    @staticmethod
    def _metered(meters: Meters, cyc) -> str | list[tuple[str, list[float]]] | None:
        """The measured device that made this step, or the two that switched together, each with its part."""
        parts = meters.explain(cyc.start, cyc.total_w, cyc.dp)
        if not parts:
            return None
        meters.claim(parts)
        if len(parts) == 1:
            return parts[0][0].name
        return [(m.name, dp) for (m, _, _), dp in zip(parts, Meters.split(parts, cyc.dp))]

    def _namer(self, cyc) -> str | list[tuple[str, list[float]]] | None:
        """A device that measures the same step, else the temperature series this kind of run belongs to."""
        name = self._metered(self.meters, cyc)
        if isinstance(name, list):
            return name
        if name:
            # A plug that switches together with an appliance you named is probably in front of it.
            mine = self.engine.library.same_load(cyc)
            if mine is not None and mine[0].name != name and name in self.metered_appliances() \
                    and not self.metered_appliances()[name].role:
                pair = (name, mine[0].name)
                if pair not in self._not_same:
                    self._same[pair] = self._same.get(pair, 0) + 1
                    self._same_at[pair] = (self._same_at.get(pair, []) + [cyc.start])[-SAME_HITS:]
                    if self._same[pair] == SAME_HITS:
                        self.hass.loop.call_soon_threadsafe(self._ask_same, *pair)
            return name
        rule = self.series.get(cycle_bucket(cyc.n_phases, cyc.total_w))
        return rule["name"] if rule and rule["name"] not in self._rejected else None

    def _trim_metered(self, cyc, name: str) -> float | None:
        """When a plug's own power said a long event named after it was over (the meter's off-step came much later, and
        belonged to something else); None when it cannot be told."""
        if (cyc.duration or 0.0) < LONG_MIN_S:
            return None
        mine = [m for m in self.meters.meters.values() if m.name == name]
        if len(mine) != 1 or mine[0].role != "" or mine[0].watts >= RUNNING_W or not mine[0].last_on:
            return None
        m = mine[0]
        if m.last_on < cyc.start - MATCH_WINDOW_S or cyc.end - m.last_on <= max(600.0, 0.25 * cyc.duration):
            return None
        return m.last_on + 60.0

    @staticmethod
    def _same_words(a: str, b: str) -> bool:
        """Two names made of the same words in another order or with other punctuation ("TV cabinet, Living room")."""
        wa, wb = (set(re.findall(r"[^\W_]+", (x or "").casefold())) for x in (a, b))
        return bool(wa) and wa == wb

    @callback
    def _ask_same(self, device: str, appliance: str) -> None:
        """Ask whether a measured device and an appliance the user named are one (a repair, and the phone)."""
        from .questions import async_ask_same
        def clock(ts: float) -> str:
            return dt_util.as_local(dt_util.utc_from_timestamp(ts)).strftime("%d.%m. %H:%M")
        when = " / ".join(clock(t) for t in self._same_at.get((device, appliance), []))
        seen = self.seen.get(appliance)
        async_ask_same(self.hass, self, device, appliance, when, clock(seen["end"]) if seen else "")

    async def async_answer_same(self, device: str, appliance: str, answer: str) -> None:
        """The user's answer to "is this device the same as this appliance?": same, different or not_sure."""
        pair = (device, appliance)
        issue = f"same_{self.entry.entry_id}_{slugify(device)}"
        if answer == "same":
            await self.async_rename(device, appliance)         # the two become one, measured exactly
        elif answer == "different":
            self._not_same.add(pair)
            await self.hass.async_add_executor_job(self.store.add_not_same, device, appliance)
        elif answer == "not_sure":
            self._same[pair] = 0                                # asked again after more evidence
            self._same_at.pop(pair, None)
        else:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_answer")
        ir.async_delete_issue(self.hass, DOMAIN, issue)

    def same_facts(self, device: str, appliance: str) -> dict | None:
        """Only numbers about a measured device and a learned appliance, for the AI (no names, no times)."""
        meter = self.metered_appliances().get(device)
        sig = next((s for s in self.engine.library.sigs if s.name == appliance and s.source == "personal"), None)
        if meter is None or sig is None:
            return None
        minutes = round((meter.run_end - meter.run_start) / 60) if meter.runs and meter.run_end > meter.run_start else 0
        return {
            "measured": {"peak_w": round(meter.peak, -1), "minutes": minutes or None, "role": meter.role},
            "learned": {"power_w": round(sig.power_w, -1), "phases": sig.phases,
                        "minutes_min": round(sig.dur_min_s / 60), "minutes_max": round(min(sig.dur_max_s, 86400) / 60),
                        "kind": sig.kind or sig.category},
            "together": len(self._same_at.get((device, appliance), [])),
        }

    async def async_undo_different(self, device: str, appliance: str) -> None:
        """Take back a "different" (the AI decided it, or the user did): the pair may be asked about again."""
        self._not_same.discard((device, appliance))
        await self.hass.async_add_executor_job(self.store.remove_not_same, device, appliance)
        self._same[(device, appliance)] = 0
        self._same_at.pop((device, appliance), None)

    def _log_teaching(self, source: str, name: str, ids: list[int]) -> dict | None:
        """Executor: remember one teaching (what was saved, for which times, because of what) so that it can be shown and taken back."""
        rows = [self.store.get_cycle(i) for i in ids]
        events = [r[0] for r in rows if r]
        if not events:
            return None
        note = self.store.note(TEACH_LOG) or {"items": [], "n": 0}
        note["n"] = int(note.get("n", 0)) + 1
        item = {"id": note["n"], "at": _now(), "source": source, "name": name, "ids": [i for i, r in zip(ids, rows) if r],
                "from": min(e.start for e in events), "to": max((e.end or e.start) for e in events), "undone": False}
        note["items"] = (note.get("items") or [])[-(TEACH_KEEP - 1):] + [item]
        self.store.set_note(TEACH_LOG, note)
        self.last_teaching = {k: item[k] for k in ("id", "source", "name", "from", "to")} | {"n": len(item["ids"])}
        return item

    def teachings(self, limit: int = 10) -> list[dict]:
        """Executor: the last teachings, the newest first, with whether the events still carry that name (so Undo is only offered then)."""
        items = (self.store.note(TEACH_LOG) or {}).get("items") or []
        out = []
        for it in reversed(items[-limit:]):
            if it.get("op"):                       # a rename or a delete of an appliance: Undo puts back what it changed
                name = f"{it['data']['old']} → {it['name']}" if it["op"] == "rename" else it["name"]
                out.append({"id": it["id"], "at": it["at"], "source": it["op"], "name": name, "n": len(it["ids"]),
                            "from": it["from"], "to": it["to"], "undone": bool(it.get("undone")), "can_undo": not it.get("undone")})
                continue
            live = 0
            if not it.get("undone"):
                for i in it["ids"]:
                    r = self.store.get_cycle(i)
                    if r and r[1]["label"] == it["name"]:
                        live += 1
            out.append({"id": it["id"], "at": it["at"], "source": it["source"], "name": it["name"], "n": len(it["ids"]),
                        "from": it["from"], "to": it["to"], "undone": bool(it.get("undone")) or live == 0, "can_undo": live > 0})
        return out

    def evidence_of(self, name: str) -> dict | None:
        """The evidence behind a suggested or estimated appliance (a small load found in the meter), the same figures the Teach
        card shows: the row's found.* (made once in compressors.evidence) and its state. Memory only; None when there is none."""
        for row in self._ao_rows or []:
            if row.get("source") == "meter" and row.get("name") == name and row.get("found") and row.get("state") != "removed":
                return {**row["found"], "state": row.get("state"), "tested": row.get("tested"), "key": row["key"],
                        "test": self.boost_info(row)}
        return None

    # --- "Test it": a short test that shows for certain whether a small load is the appliance -----------------------------
    def _boost_row(self, key: str) -> dict | None:
        for row in self._ao_rows or []:
            if row.get("key") == key and row.get("source") == "meter" and row.get("found") and row.get("state") != always_on.REMOVED:
                return row
        return None

    def boost_info(self, row: dict, way: str = "") -> dict | None:
        """What the test of this row's appliance asks the owner to do, in the home's language (None: it has no test).
        way: another way the owner asked for (the plug pulled, say) instead of the one of its kind."""
        fd = row.get("found") or {}
        if not fd.get("step_w"):
            return None
        got = boost_test.info(way or fd.get("kind"), self.hass.config.language)
        return None if got is None else {"minutes": got["minutes"], "instruction": got["instruction"], "off": got["off"]}

    def boost_state(self) -> dict:
        """The test as the page shows it (memory only). A finished test is stored once, by async_boost."""
        test = self._boost
        if test is None:
            return {"state": "idle"}
        test.expire(_now())
        out = test.view(_now())
        got = self.boost_info(self._boost_row(test.key) or {"found": {"step_w": 1, "kind": test.kind}}, test.way)
        if got:
            out.update(instruction=got["instruction"], off=got["off"])
        return out

    def _boost_cancel_timer(self) -> None:
        for name in ("_boost_timer", "_boost_check"):
            cancel = getattr(self, name)
            if cancel is not None:
                cancel()
                setattr(self, name, None)

    def testable_names(self) -> list[str]:
        """The suggested appliances that have a test now (what the owner may ask to test in words)."""
        return [r["name"] for r in self._ao_rows or []
                if r.get("source") == "meter" and r.get("found") and r.get("state") == always_on.PROPOSED and self.boost_info(r)]

    async def _async_test_from_words(self, name: str, way: str, minutes: int | None = None) -> str:
        """Start the test the owner asked for in the box and say in one line what happens now."""
        row = next((r for r in self._ao_rows or [] if r.get("source") == "meter" and r.get("name") == name and r.get("found")
                    and r.get("state") == always_on.PROPOSED), None)
        lang = self.hass.config.language
        if row is None or (self._boost is not None and not self._boost.final and self._boost.key != row["key"]):
            return boost_test.say_busy(lang)
        try:
            view = await self.async_boost("start", row["key"], way, minutes)
        except ServiceValidationError:
            return boost_test.say_busy(lang)
        got = self.boost_info(row, way) or {}
        spec = boost_test.info(way or (row["found"].get("kind")), "en") or {}
        instruction = got.get("instruction", "") + (f" ({view.get('minutes') or 15} min)" if way else "")
        return boost_test.say_start(lang, name, view.get("state"), instruction, view.get("minutes") or 20, spec.get("start") or "pause")

    async def async_boost(self, op: str, key: str | None = None, way: str = "", minutes: int | None = None) -> dict:
        """start (key of a suggested row) / tap (the owner switched the boost on) / stop / cancel / state. One test at a time;
        the answer is the view for the page. Nothing technical is asked of anyone."""
        test = self._boost
        if op == "start":
            if test is not None and not test.final and test.key != key:
                return await self.async_boost("state")          # one test at a time: the running one is shown
            row = self._boost_row(str(key or "")[:80])
            way = way if way in boost_test.WAYS else ""
            got = self.boost_info(row, way) if row else None
            if row is None or got is None or row.get("state") != always_on.PROPOSED:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
            self._boost_keep = dict(row)
            fd = row["found"]
            phase = fd.get("phase")
            spec = boost_test.info(way or fd.get("kind"), "en")
            self._boost_cancel_timer()
            self._boost_quiet = False
            self._boost = boost_test.Session.start(
                row["key"], row["name"], fd.get("kind"), (int(phase) - 1) if phase else None, float(fd["step_w"]),
                float(fd.get("on_min") or 0), float(fd.get("period_min") or 0), spec, _now(), list(self._boost_hist), way, minutes)
        elif op == "tap" and test is not None:
            if test.tap(_now()) and not test.final:
                self._boost_cancel_timer()
                self._boost_timer = async_call_later(self.hass, test.minutes * 60.0 + 3.0, self._async_boost_end)
                # a verdict that comes early (no change after 2 minutes, a back-down) is kept soon, not only at the end of the time
                self._boost_check = async_call_later(self.hass, boost_test.WATCH_S + 35.0, self._async_boost_check)
        elif op in ("stop", "cancel") and test is not None:
            self._boost_quiet = True                            # they switch it back themselves: no reminder
            test.stop(_now())
            self._boost_cancel_timer()
            if op == "cancel" or test.result is None:
                self._boost = None
        await self._async_boost_save()
        return self.boost_state()

    async def _async_boost_save(self) -> None:
        """A finished test is kept with its row: what was seen and when. Proven by test books the row as counted (it can be
        undone); anything else only keeps the note, nothing is booked."""
        test = self._boost
        if test is None or test.state != boost_test.DONE or test.saved or not test.result:
            return
        test.saved = True
        saved = dict(await self.hass.async_add_executor_job(self.store.note, "always_on") or {})
        row = dict(saved.get(test.key) or {})
        row["tested"] = {**test.result, "at": time.time()}
        if test.result["verdict"] == boost_test.PROVEN:
            row["state"] = always_on.CONFIRMED
        saved[test.key] = row
        await self.hass.async_add_executor_job(self.store.set_note, "always_on", saved)
        self._ao_rows = self._make_always_on_rows(saved)

    async def _async_boost_check(self, _now_dt=None) -> None:
        self._boost_check = None
        if self._boost is not None:
            self._boost.expire(_now())
            await self._async_boost_save()

    async def _async_boost_end(self, _now_dt=None) -> None:
        """The end of the test time: the verdict is made and stored, and a phone the owner set up is told to switch the boost back."""
        self._boost_cancel_timer()
        test = self._boost
        if test is None or test.tap_at is None:
            return
        test.expire(_now())
        await self._async_boost_save()
        from .questions import phone_service
        service = phone_service(self.entry.options)
        got = boost_test.info(test.kind, self.hass.config.language)
        if not service or got is None or self._boost_quiet:
            return
        text = got["off"][:1].upper() + got["off"][1:] + "."
        try:
            await self.hass.services.async_call("notify", service, {"title": got["title"], "message": text,
                                                                    "data": {"tag": "cozify_test"}}, blocking=False)
        except Exception as err:  # noqa: BLE001 - a phone that is away must not matter
            _LOGGER.debug("The test reminder could not be sent: %s", err)

    def named_how(self, name: str) -> dict | None:
        """Executor: how and when the appliance got its name, from the newest teaching that is not taken back (None when unknown)."""
        for it in reversed((self.store.note(TEACH_LOG) or {}).get("items") or []):
            if it.get("undone") or it.get("name") != name or it.get("op") == "delete":
                continue
            return {"source": it.get("op") or it.get("source"), "at": it.get("at")}
        return None

    async def async_pick_edit_how(self, name: str | None) -> None:
        """Pick an appliance and, once the teaching log is read (in the executor), say how and when it was named."""
        self.async_pick_edit(name)
        how = await self.hass.async_add_executor_job(self.named_how, name) if name else None
        if self.editing.get("name") == name:
            self.async_edit(named_how=how)

    async def async_teaching_undo(self, teach_id: int) -> dict:
        """Take back exactly the events of one teaching (the same as taking back the name of single events)."""
        note = await self.hass.async_add_executor_job(self.store.note, TEACH_LOG) or {}
        item = next((i for i in note.get("items") or [] if i["id"] == int(teach_id)), None)
        if item is None or item.get("undone"):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if item.get("op"):
            got = await self._async_undo_manage(item)
        else:
            got = await self.async_unlabel([int(i) for i in item["ids"]])
        item["undone"] = True
        await self.hass.async_add_executor_job(self.store.set_note, TEACH_LOG, note)
        if self.tell.get("saved", {}).get("id") == item["id"]:
            self.tell = {"state": "idle", "assign": [], "names": [], "advice": ""}
            self._write_naming()
        return got

    # --- rename and delete of an appliance, each with a line in the teachings and an Undo -----------------------------
    async def async_manage_preview(self, name: str, new: str | None = None) -> dict:
        """What Edit may do with an appliance and what it affects: how many events carry the name, how many learned patterns,
        whether the new name already belongs to another appliance (then the two would be one)."""
        stats = await self.hass.async_add_executor_job(self.store.name_stats, name)
        known = self.appliances()
        src = self.source(name) if name in known else None
        fixed = self.is_charge_row(name) or name in self.metered_appliances() or name in self.thermal
        return {"name": name, "source": src, "events": stats["events"], "patterns": stats["patterns"],
                "can_rename": name in known and not self.is_charge_row(name),
                "can_delete": src == "named" and not fixed,
                "exists": bool(new) and new.strip() != name and new.strip() in known}

    def _log_manage(self, op: str, name: str, old: str | None, snap: dict, meters: list, thermal: bool) -> dict:
        """Executor: one line in the teachings for a rename or a delete, with all that Undo needs."""
        ids = [c[0] for c in snap["cycles"]]
        events = [r[0] for r in (self.store.get_cycle(i) for i in ids) if r]
        note = self.store.note(TEACH_LOG) or {"items": [], "n": 0}
        note["n"] = int(note.get("n", 0)) + 1
        now = _now()
        item = {"id": note["n"], "at": now, "source": op, "op": op, "name": name, "ids": ids,
                "from": min((e.start for e in events), default=now), "to": max(((e.end or e.start) for e in events), default=now),
                "undone": False, "data": {"old": old or name, "snap": snap, "meters": meters, "thermal": thermal}}
        note["items"] = (note.get("items") or [])[-(TEACH_KEEP - 1):] + [item]
        self.store.set_note(TEACH_LOG, note)
        self.last_teaching = {k: item[k] for k in ("id", "source", "name", "from", "to")} | {"n": len(ids)}
        return {"id": item["id"], "source": op, "n": len(ids), "from": item["from"], "to": item["to"]}

    async def async_manage_rename(self, old: str, new: str, same: bool = False) -> dict:
        """Save an appliance's edit: its new name and the make, model and type typed in the fields (what the old Rename button did).
        A name another appliance already has joins the two, but only once the user has said that it is the same appliance
        (same=True); until then the answer is {"ask": "same"} and nothing changes. A changed name is a line in the teachings."""
        new = (new or "").strip() or old
        prev = await self.async_manage_preview(old, new)
        if not prev["can_rename"]:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measured_name" if old in self._charge_labels else "pick_appliance")
        if prev["exists"] and not same:
            return {"ask": "same", "name": new}
        job = self.hass.async_add_executor_job
        edit = dict(self.editing) if self.editing.get("name") == old else None
        line = None
        if new != old:
            snap = await job(self.store.snapshot_names, [old, new])
            meters = [[m.entity_id, m.name] for m in self.meters.meters.values() if m.name == old]
            thermal = old in self.thermal
            await self.async_rename(old, new)
            line = await job(self._log_manage, "rename", new, old, snap, meters, thermal)
        if edit:                                          # make, model and type from the fields, as the Rename button saved them
            kind = edit.get("type")
            await self.async_save_details(new, edit.get("make"), edit.get("model"), old=old, kind=kind)
            group = category_of_type(kind)
            if group != "other" and group != self.appliances().get(new) and self.source(new) == "named":
                await job(self._set_category, new, group)
                await self.async_appliances_changed()
            self.async_pick_edit(new)                     # its details stay open, under the new name
        return {"done": "rename" if line else "details", "old": old, "new": new, "teaching": line}

    async def async_manage_delete(self, name: str) -> dict:
        """Delete an appliance the user named: its events are unknown again, its learned patterns go, the name is not guessed any more."""
        prev = await self.async_manage_preview(name)
        if not prev["can_delete"]:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measured_name")
        job = self.hass.async_add_executor_job
        snap = await job(self.store.snapshot_names, [name])
        await self.async_forget(name)
        line = await job(self._log_manage, "delete", name, None, snap, [], False)
        return {"done": "delete", "name": name, "events": prev["events"], "patterns": prev["patterns"], "teaching": line}

    async def _async_undo_manage(self, item: dict) -> dict:
        """Put back what a rename or a delete changed: the events as they were named, the days of use, the patterns, the names of measured devices."""
        data, op, job = item["data"], item["op"], self.hass.async_add_executor_job
        if op == "rename" and data["thermal"]:
            await self.async_rename(item["name"], data["old"])          # a fridge seen in its own temperature: the name goes back
            return {"unnamed": []}
        def work() -> None:
            self.store.restore_snapshot(data["snap"])
            self.store.rebuild_personal()
            self.store.restore_personal(data["snap"])
            if op == "rename":
                self.store.teaching_note("rename", item["name"], data["old"])
            self.engine.refresh_personal()
        await job(work)
        for eid, name in data["meters"]:
            m = self.meters.meters.get(eid)
            if m is not None:
                m.name = name
                self._names[eid] = name
        if op == "delete":
            await job(self.store.allow, item["name"])
            self._apply_rejected()
        await self.async_appliances_changed()
        if op == "rename" and self.editing.get("name") == item["name"]:
            self.async_pick_edit(data["old"])             # the details that were open follow the name back
        return {"unnamed": []}

    def _label_ids(self, ids: list[int], pick: int, name: str, category: str, source: str = "tap") -> None:
        """Executor: name events. One event is named as ever. A group is one answer about one pattern: the learning
        gets ONE example (the event of the group closest to its typical power), so thirteen events named with one tap
        are one confirmation, not thirteen; the others are named too but marked 'group', which the learning that
        is rebuilt from the user's namings does not count."""
        if len(ids) < 2:
            self.engine.label(ids[0], name, category)
        else:
            self.engine.label_group(ids, pick, name, category)
        self._log_teaching(source, name, ids)

    async def async_name_event(self, cycle_id: int, name: str) -> None:
        """The user's answer to "what was this?" from a notification: the same as the label_cycle action."""
        if await self.hass.async_add_executor_job(self.store.get_cycle, cycle_id) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_cycle",
                                         translation_placeholders={"cycle_id": str(cycle_id)})
        await self.hass.async_add_executor_job(self.engine.label, cycle_id, name, guess_category(name))
        await self.hass.async_add_executor_job(self._log_teaching, "notification", name, [cycle_id])
        await self.async_appliances_changed()

    def _sauna_hot(self, cyc) -> bool | None:
        """Whether the sauna is warm or warming as the cycle ends (None: no sauna temperature, or an old cycle)."""
        if cyc.end is None or _now() - cyc.end > 300:
            return None
        temps = []
        for eid, kind in self._kind.items():
            if kind == "temperature" and SAUNA_WORDS.search(f"{eid} {self._names.get(eid, '')}"):
                state = self.hass.states.get(eid)
                value = to_float(state.state) if state is not None else None
                if value is None:
                    continue
                past = [v for _t, v in list(self.trends._hist.get(eid, ()))]      # the last 15 minutes
                temps.append(value >= SAUNA_WARM_C or (bool(past) and value - min(past) >= SAUNA_RISE_C))
        return any(temps) if temps else None

    def _judge(self, sig, cyc) -> str | None:
        """The evidence before the score: a charger that is measured, a sauna that is warm.

        None lets the name stand. "masked": a measured charger changed power just then, the step
        is its own. "new": nothing supports the name, so the event is left for the user.
        """
        kind = household.kind_of(sig)
        busy = self.meters.charger_busy(cyc.start)
        if kind == "ev" and any(m.role == "charger" for m in self.meters.meters.values()):
            return "masked" if busy else "new"      # charging is measured: never guessed from a step
        if kind == "sauna":
            if busy and self._sauna_hot(cyc) is not True:
                return "masked"
            if self._sauna_hot(cyc) is False:
                return "new"
        # The appliance has its own meter (a plug in front of it) and the meter saw nothing: it was
        # something else at the same power (a toaster on the coffee machine's phase). Only for a
        # cycle long enough for a slow plug to have reported, and only for events happening now.
        names = {sig.name, *(a for a, own in self._alias.items() if own == sig.name)}
        own = [m for m in self.meters.meters.values() if m.name in names and not m.role]
        if own and cyc.end is not None and cyc.end - cyc.start >= METER_SLOW_S and _now() - cyc.end < 300:
            if not any(cyc.start - METER_SLOW_S <= m.last_on <= cyc.end + METER_SLOW_S for m in own):
                return "new"
        return None

    def _read_counters(self) -> None:
        """Executor: the measured devices' own energy today, to see which of them are one load."""
        got = {}
        for eid in self._counters:
            if (today := self.counter_today(eid)) is not None:
                got[eid] = today
        self.meters.counters_read(got)
        self.meters.energy_read({eid: self.meter_kwh(m) for eid, m in self.meters.meters.items()
                                 if m.role in ("charger", "vehicle")})

    def counter_today(self, eid: str) -> float | None:
        """What a measured device's own energy counter has added today (kWh), None without one. A counter of a
        charging session starts again from zero when the session ends: a reading below the last one is a new
        start, so the energy before it stays counted (the counter is read as total_increasing is meant to be)."""
        counter = self._counters.get(eid)
        now = self._counter_kwh(counter) if counter else None
        if now is None:
            return self._counter_acc.get(eid)
        last = self._counter_last.get(eid)
        if last is None:
            base = self._counter_base.get(eid)
            if base is None:
                return None
            self._counter_acc[eid] = now - base if now >= base else now
        elif now >= last:
            self._counter_acc[eid] = self._counter_acc.get(eid, 0.0) + (now - last)
        else:
            self._counter_acc[eid] = self._counter_acc.get(eid, 0.0) + now
        self._counter_last[eid] = now
        return self._counter_acc[eid]

    def meter_kwh(self, m) -> float:
        """One measured device's energy today: its own counter when it has one, else what we added up."""
        got = self.counter_today(m.entity_id)
        if got is not None:
            return got
        return m.wh / 1000.0

    def _name_group(self, eid: str) -> None:
        """Indoor units of one heat pump are one appliance with a name of its own, not one room's name."""
        all_ = self.meters.meters
        group, todo = set(), [eid]
        while todo:
            x = todo.pop()
            if x in group or x not in all_ or not all_[x].estimates:
                continue
            group.add(x)
            todo.extend(o for o in all_ if o not in group and self.meters.is_twin(x, o))
        names = {all_[x].name for x in group}
        if len(names) < 2:
            return
        # a name the group already has (given by the user, or by an earlier pair) is kept
        rooms = {self._device_name.get(x) for x in group}
        label = {"sv": "Luftvärmepump", "fi": "Ilmalämpöpumppu"}.get(self.hass.config.language, "Heat pump")
        # a name made earlier as "Heat pump (brand and model ...)" is replaced by the short one: brand and model have fields of their own
        own = sorted(n for n in names if n not in rooms and not n.startswith(f"{label} ("))
        target = own[0] if own else label
        first = min(group, key=lambda x: self.meters._rank(all_[x]))
        old = all_[first].name
        for x in group:
            all_[x].name = target
            self._names[x] = target
        self.store.name_meters(sorted(group), target)
        if old != target:
            self.store.relabel(old, target)     # one unit's days follow it; the others showed the same days
        _LOGGER.info("%s devices are one heat pump, shown as %s", len(group), target)

    def _on_twin(self, a: str, b: str) -> None:
        """Two devices turned out to measure the same load: remembered, and shown as one from now on."""
        self.store.save_twin(a, b)
        _LOGGER.info("%s and %s measure the same load and are counted once", a, b)
        self._name_group(a)
        self.hass.loop.call_soon_threadsafe(lambda: self.hass.async_create_task(self.async_appliances_changed()))

    def _on_apart(self, a: str, b: str) -> None:
        """Two plugs taken for one load are two: both are shown and counted from now on, also after a restart."""
        self.store.drop_twin(a, b)
        self.store.set_note(NOTE_APART, sorted(sorted(p) for p in self.meters.apart))
        _LOGGER.info("%s and %s are two loads and are counted on their own", a, b)
        self.hass.loop.call_soon_threadsafe(lambda: self.hass.async_create_task(self.async_appliances_changed()))

    def _save_meter(self, m) -> None:
        self.store.save_meter(m.entity_id, m.sxx, m.sxy, m.n)

    @callback
    def _on_mask(self, event) -> None:
        eid = event.data["entity_id"]
        new = event.data.get("new_state")
        if new is not None and str(new.state).lower() in ("unavailable", "unknown"):
            return   # chargers drop off the network briefly: keep the current state
        on = new is not None and str(new.state).lower() in CHARGING_STATES
        now = _now()
        if on and eid not in self._mask_open:
            self._mask_open[eid] = now - 60
        elif not on and eid in self._mask_open:
            self._mask_spans.append((self._mask_open.pop(eid), now + 60))

    @callback
    def _on_context(self, event) -> None:
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        s_new = context_state(new.state if new is not None else None)
        s_old = context_state(old.state if old is not None else None)
        # power sensors count as on/off, so their constant small changes are not hints
        if s_new is None or s_new == s_old:
            return
        self.hass.async_add_executor_job(
            self.store.add_context, _now(), event.data["entity_id"], s_new)

    def _feed(self, ts: float, p: list[float], q):
        """Executor: learn phase shares, subtract metered devices, run the engine."""
        self.meters.meter_sample(ts, p)
        residual = self.meters.residual(p)
        self._note_big_step(ts, p, residual)
        self._trace.append((ts, list(residual), list(q) if q else [0.0, 0.0, 0.0]))
        sess = self._turnon
        if sess is not None and not sess.final:
            sess.feed(ts, residual, q)
        hist = self._boost_hist
        if not hist or ts - hist[-1][0] >= 5.0:
            hist.append((ts, list(residual), list(q) if q else [0.0, 0.0, 0.0]))
        test = self._boost
        if test is not None and not test.final:
            test.feed(ts, residual)
        results = self.engine.feed(ts, residual, q)
        gone = self.engine.drop_gone(ts, p)     # an on-step that the house power says is over (its off-step was missed)
        if gone:                                # a load that changed level and never paired its off-step: one event
            kept = self.engine.keep_varying(gone, ts)
            if kept is not None:
                results = results + [r for r in [self.engine.store_varying(kept)] if r is not None]
            elif self._pending:                 # ... or one the user said was on, even when it is not so clear
                results = results + self._kept_gone_steps(gone, ts)
        self._apply_statements(results)     # a load the user said was on becomes the appliance they named
        for res in results:
            if res.cycle.total_w >= BIG_STEP_W:        # an event this big: what the last readings were
                self.big_steps.append({"event_w": round(res.cycle.total_w), "event_start": round(res.cycle.start, 1),
                                       "dp": [round(x) for x in res.cycle.dp], "label": res.label,
                                       "recent": [{"ts": round(t, 1), "p": [round(x) for x in a],
                                                   "residual": [round(x) for x in b]} for t, a, b in self._recent]})
        return results

    def _kept_gone_steps(self, gone: list, ts: float) -> list:
        """Executor: open steps the house power says are over, that a kept statement was about, are stored as events (a
        load that changes level and ends in several smaller steps never pairs with its on-step; nothing else is kept)."""
        kept = []
        for ev in gone:
            if not any(statement.matches(t, ev.ts, statement.step_w(ev.dp)) for st in self._pending for t in st["tracked"]):
                continue
            cyc = Cycle(ev.ts, ts, ev.dp, ev.dq, ev.rise_s)
            kept.append(Result(self.store.add_cycle(cyc), cyc, None, 0.0, None, [], "new", None))
        return kept

    def _apply_statements(self, results: list) -> None:
        """Executor: an event that is the load of a kept statement is named as the statement says, and the learning
        teaches from it as it does from any naming by the user. Never events a measured device explains, the learning
        masked or the user already named."""
        if not self._pending:
            return
        for res in results:
            if statement.never_taught(res.status, res.source):
                continue
            for st in list(self._pending):
                changing = getattr(res, "varied", False)       # one event for a whole load that changed level: every step of it
                hits = [t for t in st["tracked"] if (res.cycle.start - statement.MATCH_S <= float(t["ts"]) <= (res.cycle.end or 0.0))
                        or statement.matches(t, res.cycle.start, res.cycle.total_w)] if changing else \
                    [t for t in st["tracked"] if statement.matches(t, res.cycle.start, res.cycle.total_w)][:1]
                if not hits:
                    continue
                name = st["name"]
                self.store.allow(name)
                self.engine.label(res.cycle_id, name, self.appliances().get(name) or guess_category(name))
                self._log_teaching("statement", name, [res.cycle_id])
                res.status, res.label, res.source = "labelled", name, "user"
                for hit in hits:
                    st["tracked"].remove(hit)
                st["cycle_ids"].append(res.cycle_id)
                done = not st["tracked"]
                self.store.update_statement(st["id"], tracked=st["tracked"], cycle_ids=st["cycle_ids"],
                                            state=statement.STATE_APPLIED if done else statement.STATE_PENDING)
                if done:
                    st["state"] = statement.STATE_APPLIED
                    self._pending.remove(st)
                self._statement_named = True
                break

    def _note_big_step(self, ts: float, p: list[float], residual: list[float]) -> None:
        """Keep what the learning was fed around a jump of BIG_STEP_W or more (no appliance draws that much), with
        the measured devices that were taken off, so a doubled or misread step can be traced afterwards."""
        self._recent.append((ts, list(p), list(residual)))
        prev, self._prev_sample = self._prev_sample, (ts, list(p), list(residual))
        if prev is None or abs(sum(residual) - sum(prev[2])) < BIG_STEP_W:
            return
        self.big_steps.append({
            "ts": round(ts, 1), "since_prev_s": round(ts - prev[0], 1),
            "p": [round(x) for x in p], "prev_p": [round(x) for x in prev[1]],
            "residual": [round(x) for x in residual], "prev_residual": [round(x) for x in prev[2]],
            "subtracted": [{"entity": m.entity_id, "w": round(m.watts), "scale": round(m.scale(), 2),
                            "shares": [round(x, 2) for x in m.shares()]}
                           for m in self.meters.subtracted() if m.watts > 0]})

    # --- devices around the house (1.6.0) --------------------------------------
    def _discover(self) -> list[str]:
        """Entities to follow automatically: power sensors, switches, climate, temperatures."""
        opts = self.entry.options
        if self._is_duplicate():
            return []           # the same connection again: compared with the main meter, no appliances of its own
        from .houses import excluded_areas
        exclude_areas = excluded_areas(self.hass, self.entry)
        # With rooms chosen, only the devices in those rooms are followed. A device or a helper sensor with no
        # room at all (a plug or a heat pump in another home) never feeds this home's learning.
        strict_home = bool(opts.get("appliance_areas"))
        exclude = set(opts.get("appliance_exclude_entities") or []) | set(opts.get("appliance_mask_entities") or [])
        exclude |= set(self.notes["ignored"])      # stopped in the one box
        ents, devs, areas = er.async_get(self.hass), dr.async_get(self.hass), ar.async_get(self.hass)
        picked: list[str] = []
        climate_devices = {x.device_id for x in ents.entities.values() if x.domain == "climate" and x.device_id}
        # A device's own energy counter is more exact than adding up its power readings.
        energy_of: dict[str, str] = {}
        for x in ents.entities.values():
            if x.domain != "sensor" or not x.device_id or x.disabled_by:
                continue
            if (x.device_class or x.original_device_class) != "energy":
                continue
            # from the registry: at start-up the other integrations have no states yet
            if (x.capabilities or {}).get("state_class") == "total_increasing":
                energy_of.setdefault(x.device_id, x.entity_id)
        # What each device has: a meter of a whole building shows three phases and nothing to control.
        shape: dict[str, dict] = {}
        for x in ents.entities.values():
            if not x.device_id or x.disabled_by:
                continue
            d = shape.setdefault(x.device_id, {"power": [], "phase": [], "voltage": 0, "control": False})
            dc = x.device_class or x.original_device_class
            if x.domain == "sensor" and dc == "power":
                (d["phase"] if PHASE_SENSOR.search(x.entity_id) else d["power"]).append(x.entity_id)
            elif x.domain == "sensor" and dc == "voltage":
                d["voltage"] += 1
            elif x.domain not in ("sensor", "binary_sensor", "update", "button"):
                d["control"] = True
        for e in list(ents.entities.values()):
            if len(picked) >= MAX_AUTO_ENTITIES:
                break
            if e.disabled_by or e.entity_id in exclude or e.platform in EXCLUDED_PLATFORMS:
                continue
            if e.platform == DOMAIN and not _is_load(self.hass, e):
                continue
            if e.config_entry_id == self.entry.entry_id:
                continue
            if e.entity_id in self.meter.entities or (e.device_id and e.device_id in self.meter.devices):
                continue        # the house meter itself is not a load
            dev = devs.async_get(e.device_id) if e.device_id else None
            area_id = e.area_id or (dev.area_id if dev else None)
            if area_id in exclude_areas:
                continue
            if strict_home and area_id is None:
                continue        # rooms are chosen: a reading without a room may belong to another home
            if HAN_DEVICE.search(e.entity_id) or (dev and any(
                    HAN_DEVICE.search(x or "") for x in (dev.name, dev.name_by_user, _model(dev)))):
                continue
            domain = e.entity_id.split(".")[0]
            dc = e.device_class or e.original_device_class
            if domain == "sensor" and dc == "power":
                if NOT_DRAWN.search(e.entity_id) or not _is_live(e):
                    continue
                d = shape.get(e.device_id) or {"power": [], "phase": [], "voltage": 0, "control": False}
                if d["power"] and e.entity_id in d["phase"]:
                    continue        # the device's total is followed; its phases would count it twice
                if (len(d["phase"]) >= 3 and d["voltage"] >= 3 and not d["control"]
                        and (area_id is None or (dev and (dev.manufacturer or "").lower() == "cozify"))):
                    continue        # a meter (maybe this HAN through another integration), not a load
                if dev is not None and not (dev.name_by_user or dev.name or "").strip("? "):
                    continue        # a device without a name cannot be shown
                kind = "power"
            elif domain == "sensor" and dc == "temperature":
                kind = "temperature"
            elif domain in HINT_DOMAINS:
                kind = "climate" if domain == "climate" else "switch"
            else:
                continue
            area = areas.async_get_area(area_id) if area_id else None
            state = self.hass.states.get(e.entity_id)
            friendly = (state.attributes.get("friendly_name") if state else None) or e.name or e.original_name or e.entity_id
            dev_name = (dev.name_by_user or dev.name) if dev else None
            if kind == "temperature" and APPLIANCE_WORDS.search(dev_name or friendly):
                name = _clean_sensor_name(dev_name or friendly)     # "Kitchen fridge", not "Köket"
            elif kind == "temperature" and area is not None:
                name = area.name
            elif kind == "power":
                name = dev_name or friendly
                for suffix in NAME_SUFFIXES:
                    if name.lower().endswith(suffix):
                        name = name[: -len(suffix)]
                name = _SERIAL.sub("", name).strip() or name
            else:
                name = friendly
            if kind == "power":
                self._device_name[e.entity_id] = name                # what Home Assistant calls it
                name = self._meter_names.get(e.entity_id, name)      # the name you gave this device
            self._names[e.entity_id] = name
            self._kind[e.entity_id] = kind
            picked.append(e.entity_id)
            if kind == "power":
                sums = self._meter_sums.get(e.entity_id)
                role = ("charger" if e.platform in CHARGER_PLATFORMS
                        else "vehicle" if e.platform in VEHICLE_PLATFORMS
                        else "climate" if e.device_id in climate_devices else "")
                m = self.meters.add(e.entity_id, name, *(sums or (0.0, None, 0)), role=role)
                m.origin = (e.platform, e.device_id or "")
                if e.entity_id in self._daily:
                    m.wh, m.cost = self._daily.pop(e.entity_id)
                m.peak = max(m.peak, self._peaks.get(e.entity_id, 0.0))
                if state is not None and (self._watts(state) or 0.0) > 0:
                    m.ref = self._watts(state) or 0.0       # steady since before we started watching
                counter = energy_of.get(e.device_id) if e.device_id else None
                if counter:
                    self._counters[e.entity_id] = counter
                if state is not None:
                    m.known = self._watts(state) is not None
                    m.watts = self._watts(state) or 0.0
                    m.peak = max(m.peak, m.watts)
        return picked

    @staticmethod
    def _watts(state) -> float | None:
        value = to_float(state.state)
        if value is None:
            return None
        unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
        return value * 1000.0 if unit == "kw" else value

    @callback
    def _on_auto(self, event) -> None:
        eid = event.data["entity_id"]
        new, old = event.data.get("new_state"), event.data.get("old_state")
        if new is None or eid in self.notes["ignored"]:
            return
        kind, now = self._kind.get(eid), _now()
        if kind == "power":
            watts = self._watts(new)
            if watts is None:
                self.meters.mark(eid, now)
                return
            self.meters.set_value(eid, now, watts)
            s_new, s_old = context_state(str(watts)), context_state(str(self._watts(old))) if old else None
        elif kind == "temperature":
            value = to_float(new.state)
            hit = self.trends.add(eid, now, value) if value is not None else None
            if hit:
                onset, s = hit
                self.hass.async_add_executor_job(self._late_hint, eid, onset, s)
            return
        elif kind == "climate":
            if kind_idle.is_unit(new.attributes):
                self.idle_watch.update(eid, new.state, now)
            s_new = context_state(new.attributes.get("hvac_action") or new.state)
            s_old = context_state((old.attributes.get("hvac_action") or old.state) if old else None)
        else:
            s_new, s_old = context_state(new.state), context_state(old.state if old else None)
        if s_new is None or s_new == s_old:
            return
        self.hass.async_add_executor_job(self.store.add_context, now, eid, s_new)

    COOLING_MIN_S = 120.0       # a compressor of a fridge or a freezer runs for minutes: a run of seconds is not it
    COOLING_MAX_W = 1000.0      # ... and draws tens of watts (a defrost heater a few hundred): a load above this is not it
    CYCLE_FAR_K = 4.0           # a group this many times the small cycle found for a saved appliance is not that appliance ...
    CYCLE_FAR_PROVEN_K = 2.5    # ... and the home's own proof makes it stricter (a test proved which cycle is its own)
    BIG_W = 1500.0              # a device that draws this much or more when it works is a large one
    SMALL_SHARE = 0.2           # an event under this share of a large device's power is not that device

    def _is_cooling(self, name: str) -> bool:
        """Whether a name is a fridge, a freezer or a wine cooler: by what the home KNOWS about it (the type of the appliance
        the owner saved, the kind or category of its signature, the category of a measured or named appliance), and only
        last by words in the name. The names are the owner's own, in any language, so the words alone are not enough."""
        from .appliance_types import TYPES
        if not name:
            return False
        if self.appliances().get(name) == "cooling":
            return True
        for item in appliance_list.described(self.entry.options):
            if (item.get("name") or "").strip() == name and (TYPES.get(item.get("type") or "") == "cooling" or compressors.kind_of(item, None)):
                return True
        for sig in self.engine.library.sigs:
            if self._alias.get(sig.name, sig.name) == name and (getattr(sig, "category", "") == "cooling" or getattr(sig, "kind", "") in ("fridge", "freezer")):
                return True
        return guess_category(name) == "cooling"

    def _too_big(self, name: str, cyc) -> bool:
        """A name that cannot fit this event because the device is far larger than the load: a charger (a wallbox) or any device
        that works at 1.5 kW or more, for an event of a fifth of that or less. A suggestion must fit the load: nothing is offered
        rather than nonsense."""
        if cyc is None or not name:
            return False
        w = float(cyc.total_w)
        if w < 1200 and (self.appliances().get(name) == "ev" or guess_category(name) == "ev"):
            return True
        dur = getattr(cyc, "duration", None)
        if ((dur is not None and dur < self.COOLING_MIN_S) or w > self.COOLING_MAX_W) and self._is_cooling(name):
            return True             # an event of seconds, or of over a kilowatt, cannot be a fridge, a freezer or a wine cooler
        biggest = max((sig.power_w for sig in self.engine.library.sigs
                       if self._alias.get(sig.name, sig.name) == name and not sig.changing), default=0.0)
        return biggest >= self.BIG_W and w < self.SMALL_SHARE * biggest

    def _cycle_claim(self, name: str) -> dict | None:
        """The row of the small cycle the home's own meter placed for a saved appliance (proposed, counted or proven by a test),
        or None. It is what the home MEASURED for that appliance, so it outweighs what the library says in general."""
        for row in self._ao_rows or []:
            if (row.get("source") == "meter" and row.get("name") == name and row.get("found")
                    and row.get("state") in (always_on.PROPOSED, always_on.CONFIRMED)):
                return row
        return None

    OWN_EVENTS_ENOUGH = 10      # a saved cooling appliance the owner has named this many events for has its own learned pattern

    def _documented_w(self, name: str) -> float | None:
        """The average watts the maker's yearly energy figure means for a saved appliance of the household list (None: no known model)."""
        from .nilm.signatures import find_model
        for item in appliance_list.described(self.entry.options):
            if (item.get("name") or "").strip() == name:
                text = " ".join(x for x in (item.get("brand"), item.get("model"), item.get("description"), name) if x)
                return compressors.expected_w("", find_model("freezer", text) or find_model("fridge", text))
        return None

    def _cooling_unplaced(self, name: str) -> bool:
        """A saved fridge, freezer or wine cooler that the small-cycle search has NOT placed (no cycle of its own), in a home where
        that search found small cooling cycles. The cycles are where the cooling appliances are, so such a name is not guessed for an
        ordinary group of events from a general figure alone. Enough evidence to guess it anyway: a cycle of its own that fits the
        group (see _cycle_excludes), or events the owner has named it for, at least OWN_EVENTS_ENOUGH of them."""
        if not self._small_cycles or not self._is_cooling(name) or self._cycle_claim(name) is not None:
            return False
        own = max((sig.n for sig in self.engine.library.sigs if sig.source == "personal" and self._alias.get(sig.name, sig.name) == name), default=0)
        return own < self.OWN_EVENTS_ENOUGH

    def _cycle_excludes(self, name: str, cyc, group: dict | None = None) -> bool:
        """A saved appliance whose small cycle is placed in the meter is not offered (nor guessed) for a group on another phase,
        or far above that cycle's power: the cycle is where the appliance is. A test that proved it makes the power limit stricter."""
        row = self._cycle_claim(name)
        if row is None and cyc is not None and self._cooling_unplaced(name):
            return True
        if row is None or cyc is None:
            return False
        fd = row["found"]
        phase, lines = fd.get("phase"), getattr(cyc, "lines", None)        # (1-based; only known on a meter with more than one phase)
        if phase and lines and (int(phase) - 1) not in lines:
            return True
        run_w = float(fd.get("step_w") or fd.get("run_w") or 0.0)
        w = float((group or {}).get("power_typ") or cyc.total_w)
        k = self.CYCLE_FAR_PROVEN_K if (row.get("tested") or {}).get("verdict") == "proven" else self.CYCLE_FAR_K
        return run_w > 0 and w > k * run_w and w - run_w > 40.0

    def _why_numbers(self, name: str, cyc, group: dict | None = None) -> dict | None:
        """The numbers behind an offered name: the load's power and length against what the appliance usually does (power, length,
        phases, and the part of the day when its signature has one). The load is the GROUP's typical figures when the event is one
        of a group (the same as the group's header shows), never one event's. For a saved appliance whose small cycle the home
        measured, the usual power is that cycle's, not the library's. None when nothing is known; nothing is made up."""
        if cyc is None:
            return None
        many = bool(group) and (group.get("n") or 1) >= 2 and group.get("power_typ")
        w = float(group["power_typ"]) if many else float(cyc.total_w)
        dur = (group.get("dur_typ") or group.get("dur_max")) if many else cyc.duration
        n_ph = group.get("phases") if many and group.get("phases") else cyc.n_phases
        claim = self._cycle_claim(name)
        if claim is None and self._is_cooling(name) and self._documented_w(name):
            return None             # the model's own figure is what counts for a cooling appliance: a general "usually about 120 W" is no reason
        own_w = float((claim["found"].get("step_w") or claim["found"].get("run_w") or 0.0)) if claim else 0.0
        best = None
        for sig in self.engine.library.sigs:
            if self._alias.get(sig.name, sig.name) != name or sig.power_w <= 0:
                continue
            gap = abs(sig.power_w - w) / max(sig.power_w, w, 1.0)
            if best is None or gap < best[0]:
                best = (gap, sig)
        if best is None and not own_w:
            return None
        sig = best[1] if best else None
        out: dict = {"event_w": round(w), "usual_w": round(own_w) if own_w else round(sig.power_w), "event_s": round(dur) if dur is not None else None,
                     "usual_s": None, "phases": None, "phases_match": False, "part_match": None}
        if claim:                                  # the home's own cycle for this appliance: its phase, nothing from the library's general figures
            ph = claim["found"].get("phase")
            if ph:
                out["phases"] = 1
                out["phases_match"] = bool(n_ph == 1 and cyc.lines and (int(ph) - 1) in cyc.lines)
            return out if (out["phases_match"] or (own_w and 0.5 * own_w <= w <= 2.0 * own_w)) else None
        out.update(usual_s=[round(sig.dur_min_s), round(sig.dur_max_s)] if 0 < sig.dur_max_s < 1e6 and sig.dur_max_s > sig.dur_min_s else None,
                   phases=sig.phases if sig.phases in (1, 3) else None, phases_match=bool(sig.phases in (1, 3) and sig.phases == n_ph))
        if many and (group.get("night") is not None or group.get("daytime") is not None):
            part = "night" if (group.get("night") or 0) >= 0.5 else "day" if (group.get("daytime") or 0) >= 0.5 else None
        else:
            hour = datetime.fromtimestamp(cyc.start, dt_util.get_default_time_zone()).hour
            part = "night" if (hour >= 22 or hour < 6) else "day"
        if part and (sig.hours or {}).get(part, 0.0) > 0:
            out["part_match"] = part
        # only reasons that SUPPORT the name are shown: a power near the usual one, or its length, its phases, its time of day
        near = 0.5 * sig.power_w <= w <= 2.0 * sig.power_w
        long_ok = bool(out["usual_s"] and dur is not None and out["usual_s"][0] <= dur <= out["usual_s"][1])
        return out if near else None            # a power nowhere near the usual one is no support, whatever else fits

    def _unsupported(self, name: str, cyc, group: dict | None) -> bool:
        """A name the home knows figures for, none of which this load supports (the power far from every usual one, another phase)."""
        known = self._cycle_claim(name) is not None or any(self._alias.get(sig.name, sig.name) == name and sig.power_w > 0 for sig in self.engine.library.sigs)
        return known and cyc is not None and self._why_numbers(name, cyc, group) is None

    def _contradicted(self, sig, ev: dict) -> bool:
        """A starter guess of a kind of device the home's own units of that kind were not running for, in that time."""
        return (sig.source in BUILT_IN_GUESSES and sig.kind in kind_idle.IDLE_KINDS
                and self.idle_watch.idle(ev["start"], ev["end"]) is True)

    async def async_seed_idle(self) -> None:
        """The recorder's account of the air units: when they were not off, for the days it keeps (read once, at start)."""
        ids = sorted(eid for eid, k in self._kind.items() if k == "climate"
                     and (st := self.hass.states.get(eid)) is not None and kind_idle.is_unit(st.attributes))
        if not ids or "recorder" not in self.hass.config.components:
            return
        end = dt_util.utcnow()
        start = end - timedelta(days=IDLE_HISTORY_DAYS)
        try:
            states = await self._async_states(start, end, ids)
        except Exception as err:                     # noqa: BLE001 - the guess then simply stays
            _LOGGER.debug("No history of the air units: %s", err)
            return
        series = await self.hass.async_add_executor_job(lambda: {eid: self._points(states.get(eid)) for eid in ids})
        if not any(series.values()):
            return
        self.idle_watch.seed(start.timestamp(), end.timestamp(), series)
        await self.hass.async_add_executor_job(self.save_idle_watch)

    def save_idle_watch(self) -> None:
        """Executor: keep the account of the air units between restarts."""
        if self.idle_watch.dirty:
            self.idle_watch.dirty = False
            self.store.set_note(NOTE_IDLE_WATCH, self.idle_watch.dump())

    def _late_hint(self, eid: str, onset: float, state: str) -> None:
        self.store.add_context(onset, eid, state)
        if state == "heating" or state == "cooling":
            self.engine.late_hint(eid, onset)

    def hint_rows(self) -> list[dict]:
        """What changed together with which kind of consumption, and how often (for fault finding)."""
        hints, shown = [], set()
        for bucket, entity, n in self.store.top_assoc(30):
            if (bucket, self._names.get(entity, entity)) in shown or len(hints) >= 10:
                continue                    # two sensors of one device are one row
            shown.add((bucket, self._names.get(entity, entity)))
            phases, _, b = bucket.partition(":")
            try:
                approx = round(1.2 ** int(b))
            except ValueError:
                approx = None
            row = {"name": self._names.get(entity, entity), "entity": entity,
                   "phases": int(phases) if phases.isdigit() else None, "power_w": approx, "count": n}
            same = next((h for h in hints if (h["name"], h["phases"], h["power_w"]) == (row["name"], row["phases"], row["power_w"])), None)
            if same:
                same["count"] += n          # neighbouring buckets that round to the same watts are one row
            else:
                hints.append(row)
        return hints

    # --- what the learning is doing (for the Teknik view) ----------------------
    def refresh_reliability(self) -> None:
        """Executor: hints only from devices the meter answers (checked over the last 30 days)."""
        unreliable = self.engine.update_reliability(_now() - 30 * 86400)
        if unreliable != self._unreliable_logged:
            self._unreliable_logged = set(unreliable)
            _LOGGER.info("Appliance learning ignores %s devices the meter never reacts to", len(unreliable))

    def _hint_name(self, entity: str) -> str:
        """The name shown for a device a hint came from, never its entity id while the device is there."""
        st = self.hass.states.get(entity) if entity not in self._names else None
        return self._names.get(entity) or (st.attributes.get("friendly_name") if st else None) or entity

    def _own_types(self) -> set[str]:
        """The kinds of appliance (appliance_types.TYPES) the home has one of its own of: named by the user or measured."""
        own = {sig.name for sig in self.engine.library.sigs if sig.source == "personal" and sig.category != MIXED}
        return {guess_type(n) for n in own | set(self.metered_appliances())} - {"other"}

    def _refresh_owned(self) -> set[str]:
        """The starter library stops guessing "Oven" once the home has an oven of its own, named by the user or measured by
        a device: an event that is not that oven is asked about instead of making a second one. Returns the names of the
        starters left out. A sauna and a car charger are counted as the user's own instead (_alias), and a home often has
        several fridges and freezers."""
        lib = self.engine.library
        own = {sig.name for sig in lib.sigs if sig.source == "personal"} | set(self.metered_appliances())
        types = {t for t in self._own_types() if TYPES[t] not in SINGLE | {"cooling"}}
        lib.owned_kinds = {TYPE_KIND[t] for t in types if t in TYPE_KIND}
        left = [s for s in lib.sigs if s.source == "seed" and not s.id.startswith("desc:")
                and s.name not in own           # the user kept the starter's name: the same appliance
                and (KIND_TYPE.get(s.kind) or guess_type(s.name)) in types]
        lib.owned = {s.id for s in left}
        return {s.name for s in left}

    def refresh_stats(self) -> None:
        """Executor: a compact summary for the learning status sensor."""
        self.refresh_charging()
        if _now() - self._reliability_at > 600:
            self._reliability_at = _now()
            self.refresh_reliability()
            self.save_daily()
            self._read_counters()
        self.save_idle_watch()
        starters = self._refresh_owned()
        gone = self.store.rejected() | starters
        auto = {n: c for n, c in self.store.auto_labels(_now() - 30 * 86400).items()
                if c >= AUTO_APPLIANCE_N and n not in gone}
        by_name = {sig.name: sig.category for sig in self.engine.library.sigs}
        names = {n: by_name.get(n) or guess_category(n) for n in auto}
        # A recognised sauna or EV charger is the same thing as the one you named: count it there.
        own = {}
        for sig in self.engine.library.sigs:
            if sig.source == "personal":
                for kind in {sig.category, guess_category(sig.name)} & SINGLE:
                    own.setdefault(kind, sig.name)
        self._alias = {n: own[k] for n, c in names.items()
                       for k in [guess_category(n) if guess_category(n) in SINGLE else c] if k in own and own[k] != n}
        self._alias.update(saved_offer.saved_alias(appliance_list.described(self.entry.options), self.engine.library.sigs))
        self._auto_names = {n: c for n, c in names.items() if n not in self._alias}
        self.refresh_patterns()
        kinds: dict[str, int] = {}
        for k in self._kind.values():
            kinds[k] = kinds.get(k, 0) + 1
        metered = []
        for m in sorted(self.meters.meters.values(), key=lambda x: -x.watts):
            if m.role == "vehicle" and not self.meters.present(m):
                continue        # listed once, as its charger
            s = m.shares()
            metered.append({
                "name": m.name, "entity": m.entity_id, "watts": round(m.watts), "scale": round(m.scale(), 2),
                "shares": [round(v * 100) for v in s] if s else None,
                "observations": m.n, "subtracted": bool(s), "mirror": m.mirror,
            })
        hints = self.hint_rows()
        # The newest unknown events worth naming: small ones (fridges, standby) are many
        # and drown the rest, so they are only counted.
        watched = self.store.watched()          # "I don't know, keep watching": always looked at, however old
        rows = list(self.store.unknown_since(_now() - groups_mod.LIST_DAYS * 86400))
        have = {x["id"] for x in rows}
        rows += [r for i, r in watched.items() if i not in have]
        recent = [
            {"id": r["id"], "start": r["start"], "end": r["end"], "changing": bool(r["mean_w"] and r["varied"]),
             "dp": (r["dp1"], r["dp2"], r["dp3"]),
             "power_w": round(r["mean_w"] or abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])),
             "phases": sum(1 for k in ("dp1", "dp2", "dp3")
                           if abs(r[k]) > 0.25 * max(abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"]), 1)),
             "lines": self.lines_of([r["dp1"], r["dp2"], r["dp3"]]),
             "suggestion": self._hint_name(r["label"]) if r["label_src"] == "context" and r["label"] else None}
            for r in rows]
        for e in recent:
            e["per"] = per_phase(e["dp"], e["power_w"]) if e["phases"] > 1 else None
        # Events of the same kind are one group (nilm/groups.py): the biggest group first, since one answer about a 7 kW
        # load is worth more than ten about 300 W. Every event of a shown group is listed, so that a group can be
        # answered as one; only the newest of a group (its representative) gets its own names worked out, the others
        # are the same kind of event and share them.
        # The groups the user keeps watching come after those to ask about, and never push one of them out of the list.
        found = self._unknown_groups([e for e in recent if e["power_w"] >= LIST_MIN_W or not e["changing"]])
        ask, kept = groups_mod.ranked(found, _now(), LIST_MIN_W, watched)
        # the small loads come last and are capped (groups.ranked), so a full list leaves them out before it leaves out a big one
        shown = ask[:groups_mod.MAX_GROUPS] + kept[:groups_mod.MAX_GROUPS]
        listed_ids = {i for g in ask + kept for i in g[1]["ids"]}
        unknown_events, self._patterns, full = [], {}, {}
        for members, summ in shown:
            listed = members[:groups_mod.MAX_MEMBERS]
            for e in listed:
                e["group"], e["similar"] = listed[0]["id"], len(members)
            self._patterns[listed[0]["id"]] = {"ids": summ["ids"], "summary": summ}
            full[listed[0]["id"]] = members
            unknown_events += listed
        shown = self.appliances()                   # not the names hidden behind a measured device
        own = [sig for sig in self.engine.library.sigs if sig.source == "personal" and sig.name in shown]
        rejected = self.store.rejected()
        for e in unknown_events:
            # how often the same kind of event has happened, and what it could be: one tap to name it
            if e["group"] != e["id"]:
                continue                    # a member of a group: filled in from its representative below
            got = self.store.get_cycle(e["id"])
            ps = (self._patterns.get(e["id"]) or {}).get("summary", {})
            scored = [(sig.name, sc) for sig, sc in (self.engine.library.guess(
                got[0], ps.get("rhythm"), self._has_charger(), top=6,
                run={k: ps.get(k) for k in ("run_s", "period_s", "duty")}) if got else [])
                if sc >= 0.3 and not self._contradicted(sig, e)
                and not self._cycle_excludes(self._alias.get(sig.name, sig.name), got[0], ps)][:2]
            guesses = [n for n, _ in scored]
            e["guesses"] = [{"name": n, "score": round(sc, 2)} for n, sc in scored]   # what the AI is shown
            # the appliances you named that are on this event's phases come before the ones that never are
            # ... but only those the event could physically be (phases, and a power near one it has made): see _own_fit
            fits = {n: self._own_fit(n, got[0]) for n in dict.fromkeys(sig.name for sig in own)} if got else {}
            measured_now = set(self.metered_appliances()) | set(self.thermal)
            mine = sorted((n for n, f in fits.items() if f is not None), key=lambda n: (-fits[n][0], -fits[n][1], n.casefold()))
            names: list[str] = []
            ai_names = (self.ai_answers.get(e["id"]) or {}).get("names") or []
            # learning decides first; the AI's checked names fill what is left, then the appliances you named
            for n in [e["suggestion"], *guesses, *ai_names, *mine]:
                n = self._alias.get(n, n) if n else n
                if n and n in guesses and n != e["suggestion"] and self._unsupported(n, got[0] if got else None, ps):
                    continue            # a guess nothing in this group supports is no guess
                if n and n not in names and not self._too_big(n, got[0] if got else None) and not self._cycle_excludes(n, got[0] if got else None, ps):
                    names.append(n)
            # Always something to tap: when learning has nothing to say, the home's known appliances, the likeliest first
            cands = self._candidates(got[0] if got else None, rejected)
            for n in cands:
                if len(names) >= CHOICES:
                    break
                n = self._alias.get(n, n)
                # an appliance you named is a button only when it could be this event; with nothing that fits the card has no
                # buttons, only "Show all names" and the text box
                if (n in names or self._too_big(n, got[0] if got else None) or self._cycle_excludes(n, got[0] if got else None, ps)
                        or any(self._same_words(n, x) for x in measured_now)):
                    continue            # (also a name you gave to what a plug measures, in other words: "TV cabinet, Living room")
                if got and n in fits:
                    if fits[n] is None:
                        continue
                elif n in measured_now:
                    continue            # a device that measures itself has its own plug or meter: not a button for a leftover event
                names.append(n)
            e["choices"] = names[:CHOICES]
            e["choice_why"] = {n: w for n in e["choices"] if (w := self._why_numbers(n, got[0] if got else None, ps))}
            e["candidates"] = cands
        by_id = {e["id"]: e for e in unknown_events}
        for e in unknown_events:
            if e["group"] != e["id"]:
                top = by_id[e["group"]]
                e["guesses"], e["choices"] = top.get("guesses", []), top.get("choices", [])
                e["choice_why"] = top.get("choice_why", {})
                e["candidates"] = top.get("candidates", [])
        self._mark_watched(unknown_events, watched, full)
        self.stats = {
            "unknown_events": unknown_events,
            "questions_total": len(ask),            # the things to name, not their events: one question per group
            "unknown_small": sum(1 for e in recent if e["power_w"] < LIST_MIN_W and e["id"] not in listed_ids),
            "cycles": {s: self.store.count(s) for s in ("new", "auto", "labelled", "masked", "ignored")},
            "followed": kinds,
            "metered": metered,
            "subtracted_w": round(sum(m.watts for m in self.meters.subtracted())),
            "hints": hints,
            "unreliable": sorted(self.engine.unreliable),
            "thermal_note": self.thermal_note,
            "thermal": [{"name": n, "power_w": v["power_w"], "runs_today": v["runs_today"]}
                        for n, v in self.thermal.items()],
            "series": [{"name": r["name"], "sensor": self._names.get(r["entity"], r["entity"]),
                        "direction": r["direction"], "share": r["share"], "runs": r["runs"]}
                       for r in self.series.values()],
            "named_appliances": sorted(self.appliances()),
            "household": household.summary(self.entry.options),
            "model_loaded": self.engine.model is not None,
            "last_history": self.last_history,
            "small_cycles": {"at": round(self._small_at), "searched_at": round(self._searched_at), "found_at": round(self._small_found_at),
                             "inputs": len(self.meter.power), "note": self._small_note,
                             "found": [{k: (round(c[k], 2) if isinstance(c.get(k), float) else c.get(k))
                                        for k in ("phase", "step_w", "period_min", "on_min", "avg_w", "regular", "seen") if k in c}
                                       for c in self._small_cycles[:8]],
                             "rhythms": getattr(self, "_rhythms", []),
                             "cooling": {n: {**d, "saved": (self._ao_saved.get(self._cooling_key(n)) or {}).get("state"),
                                             "shown_before": n in self._cooling_seen}
                                         for n, d in self._cooling_diag.items()}},
            "history_running": self.history_running,
            "charging": self.meters.charging_explained(3),
        }
        self._follow_group()
        self._stats_at = _now()

    # --- named appliances ------------------------------------------------------
    def metered_appliances(self) -> dict:
        """Devices that measure their own power and are confirmed to be on this meter: name -> meter."""
        out: dict = {}
        for m in self.meters.shown(self.engine.unreliable):
            out.setdefault(m.name, m)
        return out

    def appliances(self) -> dict[str, str]:
        """Appliances to show: named by the user, measured by a device, or recognised often: name -> category."""
        measured = {name: ("heating" if m.role == "climate" else "ev" if m.role or "charg" in m.entity_id
                           else guess_category(name))
                    for name, m in self.metered_appliances().items()}
        out: dict[str, str] = {}
        hidden: set[str] = set()
        for sig in self.engine.library.sigs:
            if sig.source != "personal" or sig.category == MIXED:
                continue
            # an EV charger you named from its events is now measured by the charger itself
            if "ev" in (sig.category, guess_category(sig.name)) and "ev" in measured.values():
                hidden.add(sig.name)
                continue
            out.setdefault(sig.name, sig.category)
        for name, category in measured.items():
            out.setdefault(name, category)
        for name in self.thermal:
            out.setdefault(name, "cooling")
        for name in self._charge_labels:            # the cars a charger's energy is booked to (refresh_charging)
            out.setdefault(name, "ev")
        for name, category in self._auto_names.items():
            if name in hidden or (category == "ev" and "ev" in measured.values()):
                continue
            if category == "cooling" and self.thermal:
                continue            # the guess from the library is the fridge we see in its temperature
            out.setdefault(name, category)
        return out

    POWER_BAND = (0.5, 1.5)             # an own appliance is offered for an event this far from a power it has had ...
    CHANGING_BAND = (0.4, 2.5)          # ... a little wider for a load that changes level

    def _own_fit(self, name: str, cyc) -> tuple[float, int] | None:
        """Whether an appliance the user named could be this event, and how well: (score, examples). None when its own
        signatures do not accept the phases (a heater of three even phases is not a load on one phase: step 0, whole_load)
        or the power is far from every power it has been seen at."""
        lib, best = self.engine.library, None
        for sig in lib.sigs:
            if sig.source != "personal" or sig.name != name:
                continue
            if other_phase(sig, cyc, lib.blind) or not phases_fit(sig, cyc, lib.blind) or not whole_load(sig, cyc, lib.blind):
                continue
            low, high = self.CHANGING_BAND if sig.changing else self.POWER_BAND
            if not low * sig.power_w <= cyc.total_w <= high * sig.power_w:
                continue
            cand = (score(sig, cyc, lib.blind), sig.n)
            best = cand if best is None or cand > best else best
        return best

    def _candidates(self, cyc, rejected: set[str]) -> list[str]:
        """Every name the user may pick for an unknown event without typing: the home's known appliances, the likeliest
        (best fit with the event) first, then the rest in alphabetical order. Never a name the user has ruled out: removed
        as wrong, or a starter guess of an appliance the home does not have or that was said wrong for this kind of event."""
        lib = self.engine.library
        known = self.appliances()
        kind = bucket_of(cyc.n_phases, cyc.total_w) if cyc is not None else None
        yours = {sig.name for sig in lib.sigs if sig.source not in BUILT_IN_GUESSES} | set(self.metered_appliances()) | set(self.thermal)
        ruled = {sig.name for sig in lib.sigs if sig.source in BUILT_IN_GUESSES
                 and (sig.id in lib.skip or sig.id in lib.owned or (kind is not None and (sig.id, kind) in lib.wrong))} - yours
        fit: dict[str, float] = {}
        if cyc is not None:
            for sig, sc in lib.match(cyc, top=len(lib.sigs) or 1):
                n = self._alias.get(sig.name, sig.name)
                fit[n] = max(fit.get(n, 0.0), sc)
        pool = [n for n in known if n not in rejected and n not in ruled]
        return sorted(pool, key=lambda n: (-fit.get(n, 0.0), n.casefold()))[:60]

    def source(self, name: str) -> str:
        """named (by the user), measured (a device reports it), derived (seen in its own
        temperature) or recognised (automatic)."""
        if name in self._charge_labels:
            return "measured"
        if any(sig.source == "personal" and sig.name == name for sig in self.engine.library.sigs):
            return "named"
        if name in self.thermal:
            return "derived"
        return "measured" if name in self.metered_appliances() else "recognised"

    def power_now(self, name: str) -> float | None:
        if name in self.thermal:
            return self.thermal[name]["power_w"]
        m = self.metered_appliances().get(name)
        return round(self.meters.working_w(m) * m.scale()) if m is not None else None     # in a pause of a run: the run's working power

    STANDBY_MIN_W = 5.0

    def standby_w(self, name: str) -> int | None:
        """What a measuring plug reads while its appliance is off (standby), else None. An appliance seen in its temperature (a
        fridge) has an estimated power while it cools: that is not standby, its state comes from its runs."""
        if name in self.thermal:
            return None
        m = self.metered_appliances().get(name)
        if m is None or self.meters.running(m):
            return None
        watts = round(m.watts * m.scale())
        return watts if watts >= self.STANDBY_MIN_W else None

    def category_of(self, name: str) -> str:
        """The group of an appliance: the one it has, or the one its name says when it has none (a washer named by hand and never
        given a group is still laundry, with the laundry wording and icon)."""
        got = (self.appliances().get(name) or "").lower()
        if got in KIND_TYPE:                                    # a kind picked by name ("washer") is the group of its type
            got = category_of_type(KIND_TYPE[got])
        elif got in TYPES:
            got = TYPES[got]
        return got if got not in ("", "other") else guess_category(name)

    def _hold(self, name: str) -> float:
        """How long an appliance stays on after a cycle: a wash or dish program pauses between its steps."""
        kind = self.appliances().get(name)
        if kind == "laundry" or PROGRAM_WORDS.search(name) or SAUNA_WORDS.search(name):
            return PROGRAM_HOLD_S       # a sauna evening is one run, not eighty thermostat pulses
        return HOLD_S

    def running(self, name: str, now: float | None = None) -> bool:
        """On while a matching on-step is open, and for a while after its last cycle.

        The hold keeps pulsing loads (a sauna or a heater switching every minute) on between
        pulses instead of flickering. A measured device is on while it draws power. The rhythm
        counts too: an on-step that has lasted longer than the appliance ever runs is not it,
        and one that follows the appliance's last cycle closely needs less proof.
        """
        if name in self.thermal:
            return bool(self.thermal[name]["running"])
        m = self.metered_appliances().get(name)
        if m is not None:
            return self.meters.running(m)
        now = now or _now()
        names = {name, *(a for a, own in self._alias.items() if own == name)}
        lasts = [last for last in map(self.seen.get, names) if last]
        if any(now - last["end"] < self._hold(name) for last in lasts):
            return True
        longest = max((sig.dur_max_s for sig in self.engine.library.sigs
                       if sig.source == "personal" and sig.name in names), default=None)
        recent = any(now - last["end"] < RHYTHM_S for last in lasts)
        for ev, sig, sc in self.active_estimates():
            if sig is None or sig.name not in names:
                continue
            if longest is not None and now - ev.ts > max(longest, 600.0):
                continue                      # it never runs this long: something else started
            if sig.source in ("seed", "community") and now - ev.ts > sig.dur_max_s:
                continue                      # nor does this kind of appliance (its off-step was missed)
            if sc >= (0.45 if recent else 0.55):
                return True
        return False

    def active_estimates(self) -> list:
        """Open on-steps, without those a measured device explains (a charger that just started)."""
        return [(ev, sig, sc) for ev, sig, sc in self.engine.active_estimates()
                if not self.meters.explain(ev.ts, abs(ev.total), ev.dp, LATE_WINDOW_S)
                and not (abs(ev.total) >= 1000 and self.meters.charger_busy(ev.ts))]

    def _counter_kwh(self, eid: str) -> float | None:
        state = self.hass.states.get(eid)
        value = to_float(state.state) if state is not None else None
        if value is None:
            return None
        unit = str(state.attributes.get("unit_of_measurement") or "kWh").lower()
        return value / 1000.0 if unit == "wh" else value * 1000.0 if unit == "mwh" else value

    def _thermal_today(self, name: str) -> bool:
        """Read today? Between midnight and the next reading the figures are still yesterday's."""
        return self.thermal[name].get("day") == dt_util.start_of_local_day().timestamp()

    # --- charging booked to the car it was for ----------------------------------
    def _charge_scale(self, charger: str) -> float:
        """Booked sessions are added up from the charger's own readings; the day's figure is its counter. When the
        sessions add up to more, they are scaled down, so a charger's cars and what is left of it always add up to
        what the charger measured (never more, never a gap)."""
        booked = sum(v["kwh"] for v in self.charge_split.get(charger, {}).values())
        return min(1.0, self._own_kwh(charger) / booked) if booked > 0 else 1.0

    def _booked_to(self, label: str) -> list[tuple[str, dict]]:
        return [(c, rows[label]) for c, rows in self.charge_split.items() if label in rows]

    def guest_name(self) -> str:
        return GUEST_CAR.get(str(self.hass.config.language).split("-")[0].lower(), GUEST_CAR["en"])

    def is_charge_row(self, name: str) -> bool:
        """A car (or the guest car) a charger's energy is booked to, not a device or appliance of its own."""
        return name in self._charge_labels

    def energy_kwh(self, name: str) -> float:
        """Energy today. A car's is the sessions booked to it; a charger's is what is left after its cars."""
        if name in self._charge_labels:
            return round(sum(v["kwh"] * self._charge_scale(c) for c, v in self._booked_to(name)), 3)
        own = self._own_kwh(name)
        if name in self.charge_split:
            scale = self._charge_scale(name)
            own = max(0.0, own - sum(round(v["kwh"] * scale, 3) for v in self.charge_split[name].values()))
        return round(own + sum(v["kwh"] * self._charge_scale(c) for c, v in self._booked_to(name)), 3)    # + cars of other chargers

    def cost_of(self, name: str) -> float | None:
        if name in self._charge_labels:
            booked = [(c, v) for c, v in self._booked_to(name)]
            if not booked:
                return None
            return None if any(v["cost"] is None for _c, v in booked) else round(
                sum(v["cost"] * self._charge_scale(c) for c, v in booked), 3)
        own = self._cost_of_own(name)
        if name in self.charge_split and own is not None:
            scale = self._charge_scale(name)
            own = max(0.0, own - sum((v["cost"] or 0.0) * scale for v in self.charge_split[name].values()))
        incoming = self._booked_to(name)
        if incoming and all(v["cost"] is not None for _c, v in incoming):
            own = (own or 0.0) + sum(v["cost"] * self._charge_scale(c) for c, v in incoming)
        return None if own is None else round(own, 3)

    @staticmethod
    def _name_words(name: str) -> set[str]:
        """The words of a name that tell one car from another (a make or a model), not charger, left, right, a number."""
        return {w for w in re.findall(r"[^\W_]+", (name or "").casefold())
                if len(w) >= 3 and not w.isdigit() and w not in CHARGE_STOP_WORDS}

    def _car_home(self, car) -> str | None:
        """The one charger whose name shares a distinctive word with the car's name: its row stands for the car, wherever
        the car charged. None when no charger or more than one matches (the car then keeps a row of its own)."""
        words = self._name_words(car.name)
        if not words:
            return None
        shown = self.metered_appliances()
        names = {m.name for m in self.meters.meters.values()
                 if m.role == "charger" and m.name in shown and self._name_words(m.name) & words}
        return next(iter(names)) if len(names) == 1 else None

    def _charge_label(self, r: dict, taken: set[str]) -> tuple[str, bool] | None:
        """Whose row a stored session goes to: (name, on a charger's own row) or None (it stays with its charger)."""
        charger = self.meters.meters.get(r["charger"])
        if charger is None or charger.name not in self.metered_appliances():
            return None
        label, on_charger = None, False
        if r["kind"] == "guest":
            label = self.guest_name()
        elif r["kind"] == "car":
            car = self.meters.meters.get(r["car"])
            if car is not None:
                label = car.name
                home = self._car_home(car)
                if home:
                    label, on_charger = home, True
        if not label or label == charger.name:
            return None                     # unclear, or the car's own charger: stays with the charger
        if not on_charger and label in taken and label not in self._charge_labels:
            return None                     # a name that is already something else
        return label, on_charger

    def _charge_taken(self) -> set[str]:
        """Names a car's row cannot take: a car's own sensor is the car, not a device with the car's name."""
        return {*(n for n, m in self.metered_appliances().items() if m.role != "vehicle"), *self.thermal,
                *self._auto_names, *(sig.name for sig in self.engine.library.sigs if sig.source == "personal")}

    def refresh_charging(self) -> None:
        """Executor: book the chargers' closed sessions to their cars from what the cars have reported so far, keep
        them, and work out today's split. Sessions before the first booking (earlier versions did not keep any) stay
        with the charger, as they were.

        A car whose name shares a distinctive word with exactly one charger's name is that charger's row, also when it
        charged at another charger; any other car (and a guest) has a row of its own. The day's sessions are scaled to
        the charger's own counter, so the rows always add up to what the chargers measured."""
        midnight = dt_util.start_of_local_day().timestamp()
        booked = self.meters.charging_booked(midnight)
        if booked:
            if self.store.note("charging_since") is None:
                self.store.set_note("charging_since", min(b["start"] for b in booked))
            self.store.save_charges(booked)
        rows = self.store.charges_since(midnight)
        # a car's own sensor is the car, not a device with the car's name: it never keeps the car's row away
        taken = self._charge_taken()
        factor: dict[str, float] = {}
        for r in rows:
            factor[r["charger"]] = factor.get(r["charger"], 0.0) + (r["kwh"] or 0.0)
        for eid, total in list(factor.items()):
            m = self.meters.meters.get(eid)
            counter = self.counter_today(eid) if m is not None else None
            if counter is None or total <= 0:
                factor[eid] = 1.0
                continue
            done = counter - (m.session_wh / 1000.0 if m.session_start else 0.0)       # the session going on is not booked yet
            factor[eid] = min(CHARGE_FACTOR_MAX, max(1.0, done / total))
        split: dict[str, dict[str, dict]] = {}
        for r in rows:
            got = self._charge_label(r, taken)
            if got is None:
                continue
            charger, f = self.meters.meters[r["charger"]], factor.get(r["charger"], 1.0)
            row = split.setdefault(charger.name, {}).setdefault(got[0], {"kwh": 0.0, "cost": 0.0, "on_charger": got[1]})
            row["kwh"] += (r["kwh"] or 0.0) * f
            row["cost"] = None if r["cost"] is None or row["cost"] is None else row["cost"] + r["cost"] * f
        self.charge_split = split
        # the rows of cars (not of chargers) that exist: every stored session, so a car keeps its row on days it did not charge
        labels = {got[0] for r in self.store.charges_since(0.0) if (got := self._charge_label(r, taken)) and not got[1]}
        if labels != self._charge_labels:
            self._charge_labels = labels
            self.store.set_note("charge_labels", sorted(labels))
            if self.on_new_appliance:
                self.hass.loop.call_soon_threadsafe(self._labels_changed)

    @callback
    def _labels_changed(self) -> None:
        """The cars that have a row of their own changed: add the new ones' entities, remove the ones no longer needed."""
        self._drop_stale()
        if self.on_new_appliance:
            self.on_new_appliance()

    def charging_since(self) -> float | None:
        """From when charging is booked per car. Earlier energy stays with the charger."""
        return self.store.note("charging_since")

    def _own_kwh(self, name: str) -> float:
        """Energy today: the device's own counter, else its power added up, else its cycles."""
        if name in self.thermal:
            return round(self.thermal[name]["kwh"], 3) if self._thermal_today(name) else 0.0
        kwh = self.energy_today.get(name, 0.0)
        m = self.metered_appliances().get(name)
        if m is None:
            return kwh
        today = self.counter_today(m.entity_id)
        if today is not None:
            return round(today * m.scale(), 3)            # a heat pump's own counter is an estimate too
        own = m.wh / 1000.0
        if own > 0:
            kwh = min(kwh, METERED_OVER[0] * own + 0.05)    # a false long event must not raise what the device itself drew
        return round(max(kwh, own), 3)

    def _cost_of_own(self, name: str) -> float | None:
        if name in self.thermal:
            return self.thermal[name]["cost"] if self._thermal_today(name) else None
        cost = self.cost_today.get(name)
        m = self.metered_appliances().get(name)
        if m is not None and m.cost > (cost or 0.0):
            cost = round(m.cost, 3)
        return cost

    @staticmethod
    def _hour_of(ts: float) -> int:
        return dt_util.as_local(dt_util.utc_from_timestamp(ts)).hour

    def refresh_patterns(self) -> None:
        """Executor: how each appliance known from its cycles is used (the last 14 days)."""
        by: dict[str, list] = {}
        for r in self.store.named_cycles(_now() - 14 * 86400):
            by.setdefault(self._alias.get(r["label"], r["label"]), []).append(r)
        out: dict[str, dict] = {}
        for name, rows in by.items():
            runs: list[list[float]] = []
            hold = self._hold(name)
            for r in rows:                      # the steps of one program are one run
                if runs and r["start"] - runs[-1][1] <= hold:
                    runs[-1][1] = max(runs[-1][1], r["end"])
                else:
                    runs.append([r["start"], r["end"]])
            powers = [abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]) for r in rows]
            got = series_mod.usage_pattern([(a, b) for a, b in runs], self._hour_of, powers)
            if not got:
                continue
            top = [max(abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])) for r in rows]
            phases = [sum(1 for k in ("dp1", "dp2", "dp3") if t and abs(r[k]) >= 0.25 * t) for r, t in zip(rows, top)]
            rise = sorted(r["rise"] or 0.0 for r in rows)[len(rows) // 2]
            reactive = sorted((abs(r["dq1"] or 0) + abs(r["dq2"] or 0) + abs(r["dq3"] or 0)) / max(p, 1.0)
                              for r, p in zip(rows, powers))[len(rows) // 2]
            on = [self.lines_of([r["dp1"], r["dp2"], r["dp3"]]) for r in rows]
            got.update(phases=max(set(phases), key=phases.count), lines=max(set(on), key=on.count), instant=rise <= 10.0, resistive=reactive < 0.1)
            out[name] = got
        self.patterns = out

    def measured_power_w(self, name: str) -> float | None:
        """Executor: the typical power of an appliance's measured runs (W): its learned pattern, else the biggest of its named events
        of the last two weeks. None when nothing was measured."""
        got = self.pattern_of(name)
        if got and got.get("power_w"):
            return float(got["power_w"])
        now = _now()
        rows = [c for c in self.store.cycles_between(now - 14 * 86400, now, 300)
                if c["label"] and self._alias.get(c["label"], c["label"]) == name]
        return max((float(c["power_w"]) for c in rows if c["power_w"]), default=None)

    def pattern_of(self, name: str) -> dict | None:
        if name in self.thermal:
            return self.thermal[name].get("pattern")
        if self.source(name) == "measured":
            return None             # the runs came from the house meter's events, not from what the device measured
        return self.patterns.get(name)

    def base_today(self) -> tuple[float | None, float]:
        """(what is always on in W, its kWh so far today)."""
        w = self.meters.base_w
        if w is None:
            return None, 0.0
        hours = (dt_util.now() - dt_util.start_of_local_day()).total_seconds() / 3600.0
        return round(w), w * hours / 1000.0

    async def _async_hours(self, days: int = 35) -> tuple[dict[float, float], float | None]:
        """The home's energy per hour (kWh) over the last days, and the mean price of those hours (per kWh, in the
        currency's main unit), from the statistics already recorded. Nothing recorded: ({}, None)."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        start = dt_util.start_of_local_day() - timedelta(days=days)
        stats = partial(statistics_during_period, self.hass, start, None)
        job = get_instance(self.hass).async_add_executor_job
        hours: dict[float, float] = {}
        if self.meter.energy:
            eid = self.meter.energy
            state = self.hass.states.get(eid)
            wh = str((state.attributes.get("unit_of_measurement") if state else "kWh") or "kWh").lower() == "wh"
            got = await job(partial(stats, {eid}, "hour", None, {"change"}))
            for r in (got or {}).get(eid, []):
                if r.get("change") is not None:
                    hours[float(r["start"])] = max(0.0, r["change"] / (1000.0 if wh else 1.0))
        elif self._power_ids():
            got = await job(partial(stats, set(self._power_ids()), "hour", None, {"mean"}))
            for t, w in self._power_rows(got, "mean"):
                hours[t] = max(0.0, w) / 1000.0
        price = None
        if self.meter.price and hours:
            got = await job(partial(stats, {self.meter.price}, "hour", None, {"mean"}))
            vals = [r["mean"] for r in (got or {}).get(self.meter.price, []) if r.get("mean") is not None]
            if vals:
                price = sum(vals) / len(vals) * self.price.factor() / 100.0
        return hours, price

    def pairing_view(self) -> dict:
        """The devices found that measure their own power and what the learning uses each for (no question asked)."""
        by_name: dict[str, list] = {}
        for m in self.meters.meters.values():
            if m.role == "vehicle" and not self.meters.present(m):
                continue                                # a car is listed once, as its charger
            by_name.setdefault(m.name, []).append(m)
        # one physical device read by two integrations is one row: join the names whose sensors were found to be twins
        names = list(by_name)
        for i, x in enumerate(names):
            for y in names[i + 1:]:
                if x in by_name and y in by_name and any(self.meters.is_twin(p.entity_id, q.entity_id) for p in by_name[x] for q in by_name[y]):
                    keep, drop = (x, y) if len(by_name[x]) >= len(by_name[y]) else (y, x)
                    by_name[keep] = by_name[keep] + by_name.pop(drop)
        # a short name that is only some words of a longer one of the same kind of device ("Right" beside "Wallbox Right, Car A" on
        # two integrations) is the same device: kept under the fuller name
        words = lambda n: set(re.findall(r"[^\W_]+", n.casefold()))              # noqa: E731
        for short in sorted(by_name, key=lambda n: len(words(n))):
            roles = {m.role for m in by_name.get(short, ())}
            if short not in by_name or len(roles) != 1 or not (roles & {"charger", "vehicle"}) or not words(short):
                continue
            full = [o for o in by_name if o != short and words(short) < words(o) and {m.role for m in by_name[o]} == roles]
            if len(full) == 1:
                by_name[full[0]] = by_name[full[0]] + by_name.pop(short)
        rows = []
        for name, ms in by_name.items():
            best = max(ms, key=lambda m: (bool(m.shares()), m.n))          # the device's best-known sensor stands for it
            rows.append(pairing.row(name, sum(m.watts for m in ms if not m.mirror), best.n, best.shares(), best.role,
                                    all(m.mirror for m in ms), all(m.pulsed for m in ms), best.estimates))
        order = {pairing.LEARNING: 0, pairing.USING: 1, pairing.ESTIMATED: 1}
        rows.sort(key=lambda r: (order.get(r["status"], 2), -r["watts"], r["name"]))
        return {"rows": rows, **pairing.summary(rows)}

    async def _async_prices(self, days: int = 14) -> dict[float, float]:
        """The price of each past hour (per kWh, in the currency's main unit) from the price entity's statistics."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period
        if not self.meter.price:
            return {}
        start = dt_util.start_of_local_day() - timedelta(days=days)
        got = await get_instance(self.hass).async_add_executor_job(partial(
            statistics_during_period, self.hass, start, None, {self.meter.price}, "hour", None, {"mean"}))
        factor = self.price.factor()
        return {float(r["start"]): r["mean"] * factor / 100.0 for r in (got or {}).get(self.meter.price, [])
                if r.get("mean") is not None}

    async def async_euros(self, force: bool = False) -> dict:
        """The week in money: what it cost against the week before, the appliances that cost most and, for appliances that
        may start at another time, what the cheapest time of day would save. Kept for three hours."""
        kept = await self.hass.async_add_executor_job(self.store.note, "euros")
        if kept and not force and kept.get("v") == ANSWER_V and _now() - kept.get("at", 0) < 3 * 3600:
            return kept["answer"]
        hours, _avg = await self._async_hours(days=15)
        prices = await self._async_prices(15)
        now = dt_util.now()
        end = dt_util.start_of_local_day().timestamp()                      # the last seven whole days, not today
        week, last = end - 7 * 86400.0, end - 14 * 86400.0
        kwh, cost = euros.window_cost(hours, prices, week, end)
        kwh0, cost0 = euros.window_cost(hours, prices, last, week)
        avg = (cost / kwh) if cost is not None and kwh > 0 else None
        this_day = (now - timedelta(days=7)).date().isoformat()
        both = await self.hass.async_add_executor_job(self.store.usage_since, (now - timedelta(days=14)).date().isoformat())
        this = await self.hass.async_add_executor_job(self.store.usage_since, this_day)
        prev = {n: (max(0.0, both[n][0] - this.get(n, (0.0, None))[0]), None) for n in both}
        hod = lambda t: dt_util.as_local(dt_util.utc_from_timestamp(t)).hour          # noqa: E731
        prof = euros.profile(prices, hod)
        def work() -> list[dict]:
            """The runs of the last two weeks, by name, and what a cheaper time would save: thousands of rows, so off the loop."""
            by_name: dict[str, list[tuple[int, float, float]]] = {}
            for label, begin, stop, wh in self.store.cycle_spans(now.timestamp() - 14 * 86400.0):
                if self.details_of(label).get("type") in euros.FLEXIBLE or guess_type(label) in euros.FLEXIBLE:
                    by_name.setdefault(label, []).append((hod(begin), wh / 1000.0, max(60.0, stop - begin)))
            found = []
            for name, runs in by_name.items():
                tip = euros.suggest(runs, prof, len(runs) / 2.0)
                if tip:
                    found.append({"name": name, **tip})
            return found
        tips = await self.hass.async_add_executor_job(work)
        euros.tune_year(tips, this, avg)
        tips.sort(key=lambda t: -t["per_year"])
        answer = {"ready": cost is not None and kwh > 0, "currency": self._currency_now(), "week": {"kwh": round(kwh, 1), "cost": None if cost is None else round(cost, 2)},
                  "before": {"kwh": round(kwh0, 1), "cost": None if cost0 is None else round(cost0, 2)},
                  "top": euros.top_cost(this, prev, avg, lambda n: n in self.thermal), "tips": tips[:3], "prices": prof is not None,
                  "estimated": euros.coverage(hours, prices, week, end) < euros.SURE}
        await self.hass.async_add_executor_job(self.store.set_note, "euros", {"at": _now(), "v": ANSWER_V, "answer": answer})
        return answer

    async def async_day_one(self, force: bool = False) -> dict:
        """What we already know about the home, from what is recorded: no questions. Kept for six hours."""
        kept = await self.hass.async_add_executor_job(self.store.note, "day_one")
        if kept and not force and kept.get("v") == ANSWER_V and _now() - kept.get("at", 0) < 6 * 3600:
            return self._with_floor(kept["picture"])
        await self.async_refresh_always_on()
        hours, price = await self._async_hours()
        names = self.metered_appliances()
        usage = await self.hass.async_add_executor_job(
            self.store.usage_since, (dt_util.now() - timedelta(days=28)).date().isoformat())
        total = (usage.get("__total__") or (0.0, None))[0]
        named = sum(k for n, (k, _c) in usage.items() if not n.startswith("__") and n not in self.thermal)
        chargers = sum(usage.get(n, (0.0, None))[0] for n, m in names.items() if m.role in ("charger", "vehicle"))
        ask = int((self.stats or {}).get("questions_total") or 0)
        since = dt_util.start_of_local_day() - timedelta(days=28)
        cycles, by_day = await self.hass.async_add_executor_job(
            self.store.identified_inputs, since.timestamp(), since.date().isoformat(), set(names))
        def _honest():                     # executor: the one method over four weeks of events is real work, never on the loop
            got = identified_mod.compute(cycles, hours, by_day, since.date().isoformat())       # one window: where the devices' energy is recorded
            if got:
                got["usage"] = [{"name": n, "kwh": round(usage[n][0], 1)} for n in sorted(names) if n in usage and usage[n][0] > 0]
                got["devices"] = identified_mod.per_device(                  # the same figures per device, by the one method
                    cycles, hours, since.date().isoformat(), {n: usage[n][0] for n in names if n in usage})[:20]
            return got
        honest = await self.hass.async_add_executor_job(_honest)
        book = always_on.booking(self.always_on_rows(), self.always_on_floor())
        picture = await self.hass.async_add_executor_job(partial(
            day_one.compute, hours, price, self._currency_now(),
            charger_kwh=chargers if chargers > 0 else None,
            identified=honest["share"] if honest else (min(1.0, named / total) if total > 0 else None),
            questions=ask, measured_devices=len(names), always_on_confirmed_w=book["explained_w"] or None, detail=honest,
            untaught=len([n for n in self._listed_names() if n not in self.appliances()])))
        if picture.get("ready") and book["rows"]:
            picture["always_on"]["explained_w"] = book["explained_w"]
        await self.hass.async_add_executor_job(self.store.set_note, "day_one", {"at": _now(), "v": ANSWER_V, "picture": picture})
        self._floor_est = (picture.get("always_on") or {}).get("watts")
        return self._with_floor(picture)

    def _with_floor(self, picture: dict) -> dict:
        """One always-on number everywhere: the measured floor (the house without measured devices at its quietest, the same
        level as the Always on sensor and the always-on list's cap). Only while that is not known yet the level worked out from
        the recorded hours is shown, marked as an estimate. Made on every read from memory, so the cached picture never
        disagrees with the sensor."""
        if not picture.get("ready") or not picture.get("always_on"):
            return picture
        out = {**picture, "always_on": dict(picture["always_on"])}
        ao, floor = out["always_on"], self.meters.base_w
        if floor is not None:
            ratio = (ao["cost_year"] / ao["kwh_year"]) if ao.get("cost_year") and ao.get("kwh_year") else None
            watts = round(floor)
            ao.update({"watts": watts, "kwh_year": round(watts * 8.76), "estimated": False, "source": "measured",
                       "cost_year": round(watts * 8.76 * ratio) if ratio else None})
            if out.get("next") == day_one.STEP_ALWAYS_ON and "next_gain" in out:        # one true figure: what confirming the proposed list explains (the list's own sum), none when nothing is proposed
                gain = always_on.proposal_w(self.always_on_rows(), self.always_on_floor()) * 24.0 / 1000.0
                if gain > 0:
                    out["next_gain"] = round(gain, 1)
                else:
                    out.pop("next_gain")
        else:
            ao.update({"estimated": True, "source": "recorded hours"})
        book = always_on.booking(self.always_on_rows(), self.always_on_floor())
        if book["rows"]:
            ao["explained_w"] = book["explained_w"]
        return out

    # -- the always-on list: devices that are on all the time, with watts the owner confirms ------------------------
    def always_on_devices(self) -> list[dict]:
        """What Home Assistant knows is in the home, as {id, name, text, domains}: devices of other integrations only."""
        devs, ents = dr.async_get(self.hass), er.async_get(self.hass)
        domains: dict[str, set[str]] = {}
        for e in ents.entities.values():
            if e.device_id:
                domains.setdefault(e.device_id, set()).add(e.entity_id.split(".")[0])
        out = []
        for d in registry_devices(devs):
            if self.entry.entry_id in device_entry_ids(d) or d.disabled_by or d.entry_type == dr.DeviceEntryType.SERVICE:
                continue
            if any(DOMAIN == i[0] for i in d.identifiers):
                continue
            name = (d.name_by_user or d.name or "").strip()
            domains_of = {ce.domain for i in device_entry_ids(d) if (ce := self.hass.config_entries.async_get_entry(i))}
            out.append({"id": d.id, "name": name, "text": f"{d.manufacturer or ''} {d.model or ''}",
                        "domains": sorted(domains.get(d.id, ())), "integrations": sorted(domains_of),
                        "connections": sorted(d.connections), "identifiers": sorted(d.identifiers),
                        "via": d.via_device_id, "area": d.area_id, "manufacturer": d.manufacturer or ""})
        return out

    def _meter_area(self) -> str | None:
        """The area of the house meter in Home Assistant, when it has one (used to prefer devices of the same area)."""
        eid = self.meter.total or next(iter(self.meter.power or ()), None)
        ent = er.async_get(self.hass).async_get(eid) if eid else None
        if ent is None:
            return None
        if ent.area_id:
            return ent.area_id
        dev = dr.async_get(self.hass).async_get(ent.device_id) if ent.device_id else None
        return dev.area_id if dev else None

    async def _async_relay_tick(self, _when=None) -> None:
        """Once a day: the shared library relay, only when sharing is on and a relay address is set (see relay.py)."""
        from . import relay
        if self._ready and relay.enabled(self):
            await relay.async_send(self.hass, self)

    async def _async_warn_tick(self, _when=None) -> None:
        """Every five minutes: an appliance that has been on far longer than it ever is gets a message (a repair, and the
        phone when one is chosen). Memory only on the loop; the earlier runs are read once an hour on the executor."""
        if not self._ready:
            return
        now = _now()
        if now - self._usual_at > 3600:
            self._usual_at = now
            runs = await self.hass.async_add_executor_job(self.usage_runs, now - warn_mod.HISTORY_DAYS * 86400)
            by: dict[str, list[float]] = {}
            for name, start, end, _k, _on, _wh in runs:
                by.setdefault(name, []).append(end - start)
            self._usual_h = {n: warn_mod.usual_hours(v) for n, v in by.items()}
        apps = self.appliances()
        for name, kind in apps.items():
            if kind not in warn_mod.FLOOR_H:
                continue
            if not self.running(name, now):
                self._on_since.pop(name, None)
                if name in self._warned:
                    self._warned.discard(name)
                    ir.async_delete_issue(self.hass, DOMAIN, f"long_on_{self.entry.entry_id}_{slugify(name)}")
                continue
            since = self._on_since.setdefault(name, now)
            got = warn_mod.check(kind, now - since, self._usual_h.get(name))
            if got is None or name in self._warned:
                continue
            self._warned.add(name)
            ph = warn_mod.placeholders(self.hass.config.language, name, got)
            ir.async_create_issue(self.hass, DOMAIN, f"long_on_{self.entry.entry_id}_{slugify(name)}", is_fixable=False,
                                  severity=ir.IssueSeverity.WARNING, translation_key="long_on", translation_placeholders=ph)
            from .questions import async_warn_phone
            async_warn_phone(self.hass, self, ph)

    async def _async_ao_tick(self, _now=None) -> None:
        await self.async_find_small_cycles()
        await self.async_refresh_always_on()

    def always_on_rows(self) -> list[dict]:
        """The rows as last made (in memory only: this is read from entity states, which must never wait for the store).
        Before the first background refresh there are no rows."""
        return list(self._ao_rows or [])

    def _make_always_on_rows(self, saved: dict) -> list[dict]:
        measured = {*self.metered_appliances(), *self.thermal}
        proposed = always_on.proposal(self.always_on_devices(), measured, cycling=bool(self.thermal),
                                      home_name=self.hass.config.location_name or "", meter_area=self._meter_area())
        proposed += self._cooling_rows(measured)
        rows = always_on.merge(proposed, saved or {})
        rows += [self._new_row(i) for i in self._new_sug]
        # the row of a test that is going on stays, whatever a search finds: its tile and panel are not taken away under the owner
        test, keep = self._boost, self._boost_keep
        if test is not None and not test.final and keep and keep.get("key") == test.key and not any(r.get("key") == test.key for r in rows):
            rows.append(keep)
        return rows

    @staticmethod
    def _cooling_key(name: str) -> str:
        return f"cycle:{re.sub(r'[^a-z0-9]+', '_', name.casefold()).strip('_')[:40]}"

    def _cooling_rows(self, measured: set[str]) -> list[dict]:
        """Rows for the household's fridge, freezer and wine cooler that have no events or meter of their own: the small
        cycle in the meter that fits each (memory only)."""
        if not self._small_cycles:
            return []
        from .nilm.signatures import find_model
        taken = set(measured) | {sig.name for sig in self.engine.library.sigs if sig.source == "personal"}
        rhythms = [r for v in self.thermal.values() if (r := compressors.rhythm_of(v.get("runs") or []))]
        self._rhythms = rhythms
        now = _now()
        anchors = {n: v["anchor"] for n, v in self._cooling_seen.items() if now - float(v.get("at") or 0) < COOLING_SEEN_KEEP_S}
        diag: dict = {}
        rows = compressors.proposals(appliance_list.described(self.entry.options), self._small_cycles, find_model, taken,
                                     rhythms, phases=len(self.meter.power or []), anchors=anchors, diag=diag)
        self._cooling_diag = diag
        for r in rows:                                  # what is shown now is remembered: its cycle is its own while it is found
            f = r["found"]
            self._cooling_seen[r["name"]] = {"anchor": {"phase": f.get("phase"), "step_w": f.get("step_w"), "period_min": f["period_min"],
                                                        "on_min": f["on_min"]}, "at": now}
        for n in [n for n, v in self._cooling_seen.items() if now - float(v.get("at") or 0) >= COOLING_SEEN_KEEP_S]:
            del self._cooling_seen[n]
        return rows

    async def _async_save_cooling_seen(self) -> None:
        """What was shown is kept over a restart (written only when it changed: the time moves, so only a new or gone name counts)."""
        if {n: v["anchor"] for n, v in self._cooling_seen.items()} == {n: v["anchor"] for n, v in self._cooling_seen_saved.items()}:
            return
        self._cooling_seen_saved = {n: dict(v) for n, v in self._cooling_seen.items()}
        await self.hass.async_add_executor_job(self.store.set_note, NOTE_COOLING_SEEN, dict(self._cooling_seen))

    async def async_find_small_cycles(self, force: bool = False) -> None:
        """Look for the small steady cycles of cooling appliances in the phase power of the last days (once a day: the
        recorder is read, the work is done in the executor)."""
        now = _now()
        if not force and now - self._small_at < SMALL_CYCLES_EVERY_S:
            return
        ids = list(self.meter.power)
        if not ids or "recorder" not in self.hass.config.components:
            return
        self._small_at = now
        self._searched_at = now
        end = dt_util.utcnow()
        try:
            states = await self._async_states(end - timedelta(days=SMALL_CYCLES_DAYS), end, ids)
        except Exception as err:                    # noqa: BLE001 - nothing is then proposed
            _LOGGER.debug("No history for the small cycles: %s", err)
            self._small_note = f"no history: {type(err).__name__}"
            self._small_at = now - SMALL_CYCLES_EVERY_S + 3600      # try again in an hour
            return
        def work() -> tuple[list[dict], dict]:
            # the reading of about 60,000 rows and the search both run here, not on the event loop
            series = {f"p{n}": [(ts, to_float(v)) for ts, v in self._points(states.get(eid))] for n, eid in enumerate(ids)}
            found = smallcycles.detect(series)
            rows = {k: len(v) for k, v in series.items()}
            # A search that finds nothing does not throw away what an earlier one found (the suggestions would vanish in the
            # middle of a test): the old cycles stay for SMALL_CYCLES_KEEP_S, then they are dropped. The next search comes in an hour.
            found_at = now if found else self._small_found_at
            if not found and self._small_cycles and now - found_at < SMALL_CYCLES_KEEP_S:
                found = self._small_cycles
            self._small_found_at = found_at
            self.store.set_note(NOTE_SMALL_CYCLES, {"at": now if found else now - SMALL_CYCLES_EVERY_S + 3600, "cycles": found,
                                                    "found_at": found_at, "v": smallcycles.DETECTOR_VERSION})
            return found, rows
        self._small_cycles, rows = await self.hass.async_add_executor_job(work)
        self._small_note = f"rows {rows}, found {len(self._small_cycles)}"
        if not self._small_cycles:
            self._small_at = now - SMALL_CYCLES_EVERY_S + 3600
        saved = await self.hass.async_add_executor_job(self.store.note, "always_on")
        self._ao_saved = dict(saved or {})
        self._ao_rows = self._make_always_on_rows(saved or {})
        await self._async_save_cooling_seen()

    @staticmethod
    def _preload_files() -> None:
        """Executor: the library data files that are read once and kept (reading a file inside the event loop blocks it)."""
        from . import ai, describe
        from .nilm import signatures
        always_on.kinds()
        finished.limits()
        describe._words()
        ai.model_hints()
        signatures.starter_block_max()
        signatures.load_models()
        boost_test.info("generic")                           # reads the data file of the tests once, here and not in the loop

    async def async_refresh_always_on(self) -> None:
        """Make the rows again: the owner's answers are read in the executor, the registry in the loop."""
        await self.hass.async_add_executor_job(self._preload_files)         # the data files are read here, never on the loop
        saved = await self.hass.async_add_executor_job(self.store.note, "always_on")
        kept = await self.hass.async_add_executor_job(self.store.note, "day_one")
        self._floor_est = (((kept or {}).get("picture") or {}).get("always_on") or {}).get("watts")
        self._ao_saved = dict(saved or {})
        await self._async_load_new_sug()
        self._ao_rows = self._make_always_on_rows(saved or {})
        await self._async_save_cooling_seen()

    async def _async_load_new_sug(self) -> None:
        note = await self.hass.async_add_executor_job(self.store.note, NOTE_ANNOUNCED) or {}
        self._new_sug = [x for x in note.get("items") or [] if x.get("new") and x.get("state") == SUGGESTED and (x.get("ids") or x.get("found"))]

    def always_on_floor(self) -> float | None:
        """The one always-on level: the measured floor, or (only until it is known) the estimate from the recorded hours."""
        return self.meters.base_w if self.meters.base_w is not None else self._floor_est

    async def async_always_on_view(self) -> dict:
        await self.async_refresh_always_on()
        return self.always_on_view()

    def always_on_view(self) -> dict:
        """What the page shows: the rows (proposed, confirmed, added) and the booking of the confirmed ones."""
        rows = sorted(self.always_on_rows(), key=lambda r: not (r.get("state") == always_on.CONFIRMED or r.get("source") == "owner"))
        rows = [{**r, "test": self.boost_info(r), **({"sensor": self._sensor_for_row(r)} if r.get("name") in self._link_evidence else {})}
                if r.get("source") == "meter" and r.get("found") else r for r in rows]
        floor = self.always_on_floor()
        return {"rows": rows, "booking": always_on.booking(rows, floor), "shown": always_on.shown_count(rows, floor),
                "floor_w": None if floor is None else round(floor)}

    async def async_always_on_set(self, key: str, state: str | None = None, watts=None, name: str | None = None,
                                  own: bool = False) -> dict:
        """The owner confirms, corrects or removes a row, or adds their own (own=True, a free-text name and optional watts)."""
        saved = dict(await self.hass.async_add_executor_job(self.store.note, "always_on") or {})
        key = str(key)[:80]
        if key.startswith("new:"):                  # a new appliance announced by name: its own answer, not a booking
            await self._async_new_answer(key, state)
            await self._async_load_new_sug()
            self._ao_rows = self._make_always_on_rows(saved)
            return self.always_on_view()
        row = dict(saved.get(key) or {})
        if state in (always_on.CONFIRMED, always_on.REMOVED, always_on.PROPOSED):
            row["state"] = state
            if state == always_on.PROPOSED:
                row.pop("tested", None)             # Undo takes a test result back with the booking it made
        if watts not in (None, ""):
            row["watts"] = always_on._watts(watts, None)
            row.setdefault("state", always_on.CONFIRMED)
        if own:
            row["own"] = True
            row["name"] = re.sub(r"[<>`]", "", str(name or "")).strip()[:40] or "Something always on"
            row.setdefault("state", always_on.CONFIRMED)
        saved[key] = row
        await self.hass.async_add_executor_job(self.store.set_note, "always_on", saved)
        self._ao_rows = self._make_always_on_rows(saved)
        return self.always_on_view()

    async def async_always_on_confirm_many(self, keys: list[str]) -> dict:
        """The owner confirms every proposed row of the list with one tap: the rows that are still only proposed become confirmed
        with their own estimate (what they typed for a row stays), and the booked sum is scaled to the measured floor as always."""
        saved = dict(await self.hass.async_add_executor_job(self.store.note, "always_on") or {})
        for key in [str(k)[:80] for k in keys if not str(k).startswith("new:")][:always_on.MAX_ROWS]:
            row = dict(saved.get(key) or {})
            if row.get("state") in (None, always_on.PROPOSED):
                row["state"] = always_on.CONFIRMED
                saved[key] = row
        await self.hass.async_add_executor_job(self.store.set_note, "always_on", saved)
        self._ao_rows = self._make_always_on_rows(saved)
        return self.always_on_view()

    def today(self) -> dict:
        """Where today's electricity went: per appliance, always on, and the part not explained.

        Measured devices are exact. Appliances known from their cycles are estimates (power times
        time), so they are scaled down when they add up to more than the meter has left for them.
        """
        measured = {*self.metered_appliances(), *self.thermal, *self._charge_labels}
        rows = [{"name": n, "kwh": self.energy_kwh(n), "cost": self.cost_of(n), "measured": n in measured}
                for n in self.appliances()]
        total = self.total_today() if self.total_today else None
        partial = total is None                 # the day's meter reading has not been read yet: only a part is known
        exact = sum(r["kwh"] for r in rows if r["measured"])
        rough = sum(r["kwh"] for r in rows if not r["measured"])
        if total is None:
            total = exact + rough
        total = max(total, exact)
        if rough > total - exact > 0 or (rough > 0 and total - exact <= 0):
            scale = max(0.0, total - exact) / rough
            for r in rows:
                if not r["measured"]:
                    r["kwh"] *= scale
                    if r["cost"] is not None:
                        r["cost"] = round(r["cost"] * scale, 3)
        for r in rows:
            r["kwh"] = round(r["kwh"], 2)
        rows = sorted((r for r in rows if r["kwh"] >= 0.01), key=lambda r: -r["kwh"])
        known = sum(r["kwh"] for r in rows)
        rest = max(0.0, total - known)
        base_w, base_kwh = self.base_today()
        base_kwh = min(base_kwh, rest)          # always-on is part of what no appliance explains
        out = {"partial": partial, "total_kwh": round(total, 2), "known_kwh": round(known, 2), "base_w": base_w,
               "base_kwh": round(base_kwh, 2), "unknown_kwh": round(rest - base_kwh, 2), "appliances": rows}
        book = always_on.booking(self.always_on_rows(), self.always_on_floor())
        if book["rows"]:        # the owner's confirmed always-on devices: identified, inside the measured floor
            hours = (dt_util.now() - dt_util.start_of_local_day()).total_seconds() / 3600.0
            out["always_on"] = {"explained_kwh": round(book["explained_w"] * hours / 1000.0, 2),
                                "devices": always_on.today_kwh(book, hours), "over_floor": book["over_floor"],
                                "unexplained_kwh": round(max(0.0, base_kwh - book["explained_w"] * hours / 1000.0), 2)}
        return out

    def _currency_now(self) -> str | None:
        """The currency the price entity is in now (its unit): costs are stored with it, and a day in another one is
        left out of the cost sums."""
        try:
            return (self.currency() if self.currency else None) or None
        except Exception:  # noqa: BLE001 - a price entity that is not ready must not stop the days being saved
            return None

    def periods(self) -> dict:
        """The last 7 days and this month per appliance (kWh and cost), biggest first."""
        now = dt_util.now()
        out = {}
        for key, since in (("week", (now - timedelta(days=6)).date()), ("month", now.date().replace(day=1))):
            got = self.store.usage_since(since.isoformat(), self._currency_now())
            total = got.pop("__total__", (0.0, None))[0]
            base = got.pop("__base__", (0.0, None))[0]
            # Only what the home has now: a device that was renamed or left keeps its old days in
            # the store, and showing both names would count it twice.
            have = set(self.appliances())
            # a recognised name that is the user's own appliance (the alias) keeps its earlier days under the old name:
            # they belong to the appliance. Read only: the usage table is not rewritten.
            aliased = {a for a, own in self._alias.items() if a != own and own in have}
            for a in aliased & set(got):
                k0, c0 = got.pop(a)
                k1, c1 = got.get(self._alias[a], (0.0, 0.0))
                got[self._alias[a]] = (k1 + k0, None if c0 is None or c1 is None else c1 + c0)
            every = sorted(({"name": n, "kwh": round(k, 2), "cost": round(c, 2) if c else None}
                            for n, (k, c) in got.items() if k >= 0.05), key=lambda r: -r["kwh"])
            rows = [r for r in every if r["name"] in have]
            known = sum(r["kwh"] for r in rows)
            # the unexplained part is summed day by day (see the store), so a day with more appliance energy than
            # meter energy cannot make "not identified" smaller than the days that did have some
            unknown = self.store.unexplained_since(since.isoformat(), have | aliased)
            out[key] = {"total_kwh": round(max(total, known + base + unknown), 1), "base_kwh": round(base, 1),
                        "unknown_kwh": round(unknown, 1), "appliances": rows[:20]}
            self.period_rows[key] = {r["name"]: r for r in every}     # every appliance, for its own details
        return out

    def run_of(self, name: str) -> dict:
        """An appliance's uses today: from the power of the device that measures it, else from its recognised cycles.

        A measuring device sees every use (as its energy does); the recognised cycles can be fewer, for example when
        later uses are masked as a car's charging."""
        m = self.metered_appliances().get(name)
        if m is not None and m.runs:
            return {"count": m.runs, "start": m.run_start, "end": m.run_end, "wh": m.run_wh}
        return self.runs.get(name) or {}

    def period_kwh(self, key: str, name: str) -> float:
        """An appliance's energy over the last 7 days or this month (0 when it is not in the table)."""
        shown = {r["name"] for r in ((self.history or {}).get(key) or {}).get("appliances", [])}
        return (self.period_rows.get(key) or {}).get(name, {}).get("kwh", 0.0) if name in shown else 0.0

    def period_cost(self, key: str, name: str) -> float | None:
        """An appliance's cost over the last 7 days or this month, or None when any day of it has no price."""
        shown = {r["name"] for r in ((self.history or {}).get(key) or {}).get("appliances", [])}
        return (self.period_rows.get(key) or {}).get(name, {}).get("cost") if name in shown else None

    def save_daily(self) -> None:
        """Executor: keep the measured devices' energy over a restart, and today's split for the week and month."""
        day = dt_util.now().date().isoformat()
        rows = [(m.entity_id, m.wh, m.cost) for m in self.meters.meters.values() if m.wh > 0]
        if self.meters.base_w is not None:
            rows.append(("__base__", self.meters.base_w, 0.0))
        if rows:
            self.store.save_daily(day, rows)
        self.store.save_peaks([(m.entity_id, m.peak) for m in self.meters.meters.values() if m.peak > 0])
        today = self.today()
        usage = [(r["name"], r["kwh"], r["cost"]) for r in today["appliances"]]
        usage += [("__total__", today["total_kwh"], None), ("__base__", today["base_kwh"], None)]
        self.store.save_usage(day, usage, self._currency_now())
        self.history = self.periods()

    def refresh_energy(self) -> None:
        """Energy today per named appliance, and its runs (run in the executor)."""
        midnight = dt_util.start_of_local_day().timestamp()
        energy: dict[str, float] = {}
        cost: dict[str, float] = {}
        runs: dict[str, dict] = {}
        mixed = self.mixed_names()
        for whole, start, end, total in self.store.cycle_spans(midnight):
            parts = whole.split(MIX_JOIN) if whole in mixed else [whole]
            for label in parts:
                wh = total / len(parts)             # a mix is shared equally between its appliances
                label = self._alias.get(label, label)
                energy[label] = energy.get(label, 0.0) + wh
                price = self.price_at(start) if self.price_at else None
                if price is not None:       # each cycle at the price of the time it started
                    cost[label] = cost.get(label, 0.0) + wh / 1000.0 * price / 100.0
                # the steps of one program (heating, pause, heating) are one run
                run = runs.get(label)
                if run is None or start - run["end"] > self._hold(label):
                    run = runs[label] = {"count": (run["count"] if run else 0) + 1, "start": start, "end": end, "wh": 0.0}
                run["end"], run["wh"] = max(run["end"], end), run["wh"] + wh
        self.energy_today = {k: round(v / 1000.0, 3) for k, v in energy.items()}
        self.cost_today = {k: round(v, 3) for k, v in cost.items()}
        self.runs = runs
        today = dt_util.now().date().isoformat()
        if self._energy_day is not None and self._energy_day != today:
            self.meters.reset_energy()
            self._counter_base = {eid: v for eid, c in self._counters.items()
                                  if (v := self._counter_kwh(c)) is not None}
            self._counter_acc, self._counter_last = {}, {}
        self._energy_day = today

    # --- correcting what the dashboard shows --------------------------------
    async def async_rename(self, old: str, new: str) -> None:
        """Rename an appliance, or merge it into another one by giving it that name."""
        if self.is_charge_row(old):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measured_name")
        new = (new or "").strip()
        if old not in self.appliances():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if not new:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="enter_name")
        if old in self.thermal:
            # A fridge or freezer seen in its own temperature takes your name too; the temperature sensor
            # keeps its own.
            if new != old and new in self.appliances():
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="name_taken")
            eid = self.thermal[old]["entity"]
            self._meter_names[eid] = new
            await self.hass.async_add_executor_job(self.store.allow, new)
            self._apply_rejected()
            await self.hass.async_add_executor_job(self.store.name_meters, [eid], new)
            await self.hass.async_add_executor_job(self.store.rename_label, old, new)
            if old != new:
                self.thermal[new] = self.thermal.pop(old)      # at once; the next refresh keeps it
            await self.async_refresh_thermal()
            await self.async_appliances_changed()
            return
        if old in self.metered_appliances():
            # A measured device takes your name. Give it the name of an appliance you already
            # named (the plug in front of the coffee machine) and the two are one from now on.
            mine = [m for m in self.meters.meters.values() if m.name == old]
            for m in mine:
                m.name = new
                self._names[m.entity_id] = new
            await self.hass.async_add_executor_job(self.store.name_meters, [m.entity_id for m in mine], new)
            await self.hass.async_add_executor_job(self.store.relabel, old, new)
            ir.async_delete_issue(self.hass, DOMAIN, f"same_{self.entry.entry_id}_{slugify(old)}")
            await self.async_appliances_changed()
            return
        def work():
            if self.source(old) == "recognised":
                self.store.confirm_label(old)        # your name for it: it is yours from now on
            self.store.rename_label(old, new)
            self.store.rebuild_personal()
            self.store.teaching_note("rename", old, new)
            self.engine.refresh_personal()
        await self.hass.async_add_executor_job(work)
        await self.async_appliances_changed()

    async def async_forget(self, name: str) -> None:
        """Remove an appliance; its events are asked about again and the name is not guessed any more."""
        if self.is_charge_row(name):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measured_name")
        if name not in self.appliances():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if name in self.metered_appliances() or name in self.thermal:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measured_name")
        if self.source(name) == "recognised":
            # A wrong guess, not an appliance to forget: the events are asked about again and this
            # starter is not guessed for this kind of cycle; it may still be right for another kind.
            def wrong():
                self.store.wrong_guess(name)
                self.engine.library.wrong = self.store.wrong_pairs()
            await self.hass.async_add_executor_job(wrong)
            self.seen.pop(name, None)
            await self.async_appliances_changed()
            return
        def work():
            self.store.forget_label(name)
            self.store.rebuild_personal()
            self.store.teaching_note("forget", name)
            self._apply_rejected()
            self.engine.refresh_personal()
        await self.hass.async_add_executor_job(work)
        self.seen.pop(name, None)
        await self.async_appliances_changed()

    async def async_confirm(self, name: str) -> None:
        """A recognised guess is right: make it one of your own appliances."""
        if self.is_charge_row(name):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measured_name")
        if name not in self.appliances():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if self.source(name) != "recognised":
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="nothing_to_confirm")
        category = self.appliances().get(name) or guess_category(name)
        def work():
            for cid in self.store.confirm_label(name):
                got = self.store.get_cycle(cid)
                if got:
                    self.store.learn(signature_id(name), name, category, got[0])
            self.engine.refresh_personal()
        await self.hass.async_add_executor_job(work)
        await self.async_appliances_changed()

    def _apply_rejected(self) -> None:
        gone = self._rejected = self.store.rejected()
        self.engine.library.sigs = [s for s in self.engine.library.sigs if s.source == "personal" or s.name not in gone]

    # --- teaching shared with the other learnings of this home ----------------------------------------------
    async def async_share_teaching(self, announce: bool = True, import_production: bool = False) -> dict:
        """Bring this learning and the home's shared teaching to the same state (see teaching.py). The shared file
        is made on the first call of a home, with what the production Cozify HAN taught (read only); it can be read
        again on request. Returns what happened."""
        key = teaching.home_key(self.entry)
        if key is None:
            return {"shared": False}
        path = teaching.shared_path(self.hass, key)
        production = teaching.production_databases(self.hass, key)

        def run() -> dict:
            first = not os.path.exists(path)
            shared = Store(path)
            try:
                adopted = False
                if first or import_production:
                    for db in production:
                        try:
                            adopted |= teaching.adopt(shared, teaching.read_database(db))
                        except Exception as err:  # noqa: BLE001 - a database that is busy or damaged is left alone
                            _LOGGER.warning("Could not read the production teaching in %s: %r", db, err)
                local, other = teaching.sync(self.store, shared)
            finally:
                shared.close()
            return {"shared": True, "imported": adopted, "changed_here": local, "changed_shared": other or adopted}

        result = await self.hass.async_add_executor_job(run)
        if result["changed_here"]:
            self.engine.refresh_personal()
            self._apply_rejected()
        if announce and result["changed_shared"]:
            async_dispatcher_send(self.hass, teaching.SIGNAL, key, id(self))
        return result

    async def async_unlabel(self, ids: list[int]) -> dict:
        """Take back the name of single events (the owner's, or an automatic one): they are unknown again, the learning
        is rebuilt from the other examples, what only they taught goes, and the automatic names that came only from it are
        judged again. Nothing is put on the rejected list. Returns what changed."""
        def work() -> dict:
            auto = self.store.retro_ids()
            back = self.store.unname_retro([i for i in ids if i in auto])       # what the retro pass named: back to unnamed
            rest = [i for i in ids if i not in set(back)]
            got = self.store.unlabel(rest, lambda t: self._day_of(t)) if rest else \
                {"unnamed": [], "refused": [], "signatures_removed": [], "auto_cleared": []}
            got["unnamed"] = [*back, *got["unnamed"]]
            got["refused"] = [i for i in got["refused"] if i not in set(back)]
            self.engine.refresh_personal()
            self._apply_rejected()
            renamed = self.engine.reclassify() if got["unnamed"] or got["auto_cleared"] else 0
            got["named_again"] = renamed
            if got["unnamed"]:
                self.refresh_energy()
            return got
        got = await self.hass.async_add_executor_job(work)
        if not got["unnamed"]:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        await self.hass.async_add_executor_job(self.refresh_stats)
        await self.async_share_teaching()
        await self.async_appliances_changed()
        return got

    async def async_forget_teaching(self, name: str) -> dict:
        """Remove what was taught under a name, also when the appliance list does not show it (a charger you
        named is hidden once the charger measures itself; a name taught in another entry has no events here).
        The removal is passed on to the other learnings of the home like one made in the dashboard."""
        def work() -> int:
            rows = sum(1 for r in self.store.personal_rows() if r.get("name") == name)
            if not rows:
                return 0
            self.store.forget_label(name)
            self.store.teaching_do("forget", name)
            self.store.teaching_note("forget", name)
            self._apply_rejected()
            self.engine.refresh_personal()
            return rows
        removed = await self.hass.async_add_executor_job(work)
        if not removed:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        self.seen.pop(name, None)
        await self.async_appliances_changed()
        return {"removed": name, "signatures": removed}

    async def async_teaching_status(self) -> dict:
        """What this learning, the home's shared teaching and the production Cozify HAN each hold (read only)."""
        key = teaching.home_key(self.entry)
        if key is None:
            return {"shared": False}
        path = teaching.shared_path(self.hass, key)
        production = teaching.production_databases(self.hass, key)

        def brief(rows) -> list[dict]:
            return sorted(({"name": r.get("name"), "phases": r.get("phases"), "power_w": round(r.get("power_w") or 0),
                            "times_taught": r.get("n")} for r in rows), key=lambda r: (str(r["name"]), r["power_w"]))

        def run() -> dict:
            out = {"shared": True, "here": brief(self.store.personal_rows()),
                   "here_rejected": sorted(self.store.rejected()), "shared_file": None, "production": []}
            if os.path.exists(path):
                shared = Store(path)
                try:
                    out["shared_file"] = {"appliances": brief(shared.personal_rows()),
                                          "rejected": sorted(shared.rejected()), "changes": len(shared.teaching_ops())}
                finally:
                    shared.close()
            for db in production:
                try:
                    data = teaching.read_database(db)
                    out["production"].append({"database": os.path.basename(db), "found": os.path.exists(db),
                                              "appliances": brief(data["personal"]), "rejected": sorted(data["rejected"])})
                except Exception as err:  # noqa: BLE001 - shown, not raised: this action only looks
                    out["production"].append({"database": os.path.basename(db), "error": repr(err)})
            out["databases"] = teaching.survey(self.hass.config.path(".storage"))
            return out

        return await self.hass.async_add_executor_job(run)

    async def async_teach_production(self) -> dict:
        """Add the home's shared teaching to the production Cozify HAN's own database (a backup copy first). The
        production integration is not changed, only its data; it reads it when it next starts or reloads."""
        key = teaching.home_key(self.entry)
        if key is None:
            return {"shared": False}
        await self.async_share_teaching()
        path = teaching.shared_path(self.hass, key)
        targets = teaching.production_databases(self.hass, key)

        def run() -> list[dict]:
            shared = Store(path)
            try:
                data = shared.teaching_export()
                data["rejected"] = sorted(shared.rejected())
            finally:
                shared.close()
            return [{"database": os.path.basename(t), **teaching.write_database(t, data)} for t in targets]

        return {"shared": True, "production": await self.hass.async_add_executor_job(run)}

    @callback
    def _watch_teaching(self) -> None:
        key = teaching.home_key(self.entry)
        if key is None:
            return

        async def look() -> None:
            got = await self.async_share_teaching(announce=False)
            if got.get("changed_here"):
                await self.async_appliances_changed(share=False)

        @callback
        def heard(home: str, sender: int) -> None:
            if home == key and sender != id(self):
                self.hass.async_create_task(look())

        self._unsub.append(async_dispatcher_connect(self.hass, teaching.SIGNAL, heard))

    async def async_appliances_changed(self, share: bool = True) -> None:
        """After labelling: refresh entities and add one for a new name."""
        if share:
            try:        # what was just taught goes to the other learnings of this home
                await self.async_share_teaching()
            except Exception as err:  # noqa: BLE001 - sharing is a help; labelling must not fail for it
                _LOGGER.debug("Could not share the teaching: %r", err)
        self.seen = await self.hass.async_add_executor_job(self.store.last_by_label)
        await self.hass.async_add_executor_job(self.refresh_energy)
        await self.hass.async_add_executor_job(self.refresh_stats)
        self._drop_stale()
        if self.on_new_appliance:
            self.on_new_appliance()
        for ent in self.listeners:
            ent.async_write_ha_state()

    @callback
    def _drop_stale(self) -> None:
        """Remove the on/off entity of an appliance that no longer exists (renamed, merged, removed)."""
        if not self._ready:
            return          # not everything is known yet right after a start
        reg = er.async_get(self.hass)
        have = {slugify(n) for n in self.appliances()}
        mark = f"{self.entry.entry_id}_appliance_"
        for e in er.async_entries_for_config_entry(reg, getattr(self.entry, "host_id", self.entry.entry_id)):
            if e.domain == "binary_sensor" and (e.unique_id or "").startswith(mark) \
                    and e.unique_id[len(mark):] not in have:
                reg.async_remove(e.entity_id)

    # --- naming from the dashboard -----------------------------------------
    def unknown_event(self, cycle_id) -> dict | None:
        for ev in self.stats.get("unknown_events") or []:
            if ev["id"] == cycle_id:
                return ev
        return None

    def _has_charger(self) -> bool:
        """Whether the home has a car charger: a measured charger or vehicle, or the household said so."""
        return (any(m.role in ("charger", "vehicle") for m in self.meters.meters.values())
                or "ev" in (household.summary(self.entry.options).get("appliances") or []))

    def _day_of(self, t: float):
        """The local day of a time (to count the days a kind of event happened on)."""
        return dt_util.as_local(dt_util.utc_from_timestamp(t)).date()

    def _unknown_groups(self, events: list[dict]) -> list[tuple[list[dict], dict]]:
        """The unnamed events as groups, the most energy first: (members newest first, summary). Steady events go
        by their pattern of runs (nilm/groups.py), changing loads by the old rule. Kept while the events do not
        change, since this runs often."""
        steady = [e for e in events if not e["changing"]]
        key = (len(steady), max((e["id"] for e in steady), default=0), sum(e["id"] for e in steady),
               max((e["end"] or 0 for e in steady), default=0))
        if self._pat_cache is None or self._pat_cache[0] != key:
            cached = [([m["id"] for m in members], groups_mod.summary(members, pat, self._day_of, self._hour_of))
                      for members, pat in groups_mod.pattern_groups(steady)]
            self._pat_cache = (key, cached)
        by_id = {e["id"]: e for e in events}
        found = [([by_id[i] for i in ids if i in by_id], summ) for ids, summ in self._pat_cache[1]]
        found += [(g, groups_mod.summary(g, None, self._day_of, self._hour_of))
                  for g in groups_mod.group_events([e for e in events if e["changing"]])]
        # a fridge that has its own temperature series is booked from that: its cycles are not a second device to ask about
        fridges = [t["power_w"] for t in self.thermal.values() if t.get("power_w")]
        found = [(m, {**g, "cycling": False} if g.get("cycling") and any(abs(g["power_typ"] - w) <= 0.3 * w for w in fridges)
                  else g) for m, g in found]
        found.sort(key=lambda g: -g[1]["kwh"])
        return found

    @staticmethod
    def _mark_watched(events: list[dict], watched: dict, full: dict | None = None) -> None:
        """Which listed events the user keeps watching without knowing what they are, and what is new since then.
        `watching`: nothing new, so not asked about. `news`: several more of the same kind ({"more": n}) or a good guess
        that was not there before ({"guess": name}), so it is asked about again."""
        groups: dict = {}
        for e in events:
            groups.setdefault(e["group"], []).append(e)
        for key, members in groups.items():
            whole = (full or {}).get(key) or members        # every event of the group, not only the listed ones
            notes = [watched[e["id"]] for e in whole if e["id"] in watched]
            if not notes:
                continue
            last = max(notes, key=lambda r: r["w_at"])
            more = sum(1 for e in whole if e["start"] > last["w_at"])
            top = next((g for g in members[0].get("guesses") or [] if g["score"] >= WATCH_SCORE), None)
            news = {}
            if more >= WATCH_MORE:
                news["more"] = more
            if top and top["name"] != last["w_guess"]:
                news["guess"] = top["name"]
            for e in members:
                e["watching"], e["news"] = not news, news or None

    def group_members(self, cycle_id) -> list[dict]:
        """The listed events of the group this event belongs to, newest first (just itself when it has no company)."""
        ev = self.unknown_event(cycle_id)
        if ev is None:
            return []
        key = ev.get("group", ev["id"])
        return [e for e in self.stats.get("unknown_events") or [] if e.get("group", e["id"]) == key]

    def group_view(self) -> dict | None:
        """The numbers of the group on the dashboard (None when a single event is picked): how many, when, how big,
        how long, how far apart. Exactly the events that were there when the group was picked."""
        ids = self.naming.get("group_ids") or []
        if not self.naming.get("group") or len(ids) < 2:
            return None
        members = [e for e in self.stats.get("unknown_events") or [] if e["id"] in ids]
        pat = self._patterns.get(self.naming.get("cycle_id"))
        if pat and len(pat["ids"]) >= 2:
            return pat["summary"]               # the whole pattern, not only the events listed for it
        return groups_mod.summary(members) if len(members) >= 2 else None

    def group_summaries(self, listed_only: bool = False) -> list[dict]:
        """The numbers of each listed group, in the order of the list: the whole pattern's (the true count, kWh and
        rhythm), where the group was made from one. `listed_only` keeps only the ids of the events that are listed."""
        events = self.stats.get("unknown_events") or []
        out = []
        for g in groups_mod.groups_of(events):
            pat = self._patterns.get(g["rep"])
            if pat and pat["summary"]["rep"] == g["rep"]:
                g = {**pat["summary"], "ids": g["ids"]} if listed_only else pat["summary"]
            out.append(g)
        return out

    def _group_ids(self, cycle_id) -> list[int]:
        """Every event of the group this event stands for: the whole pattern, listed or not (just itself otherwise)."""
        ev = self.unknown_event(cycle_id)
        if ev is None:
            return []
        pat = self._patterns.get(ev.get("group", ev["id"]))
        return list(pat["ids"]) if pat else [e["id"] for e in self.group_members(cycle_id)]

    def _follow_group(self) -> None:
        """A picked group is the group as it is now: newer similar events that join it are part of it (the card, the
        tile, the chat and what an answer names are the same events), and answered ones drop out. The conversation and
        the draft belong to the subject, which stays the same, so nothing typed or said is lost."""
        ids = set(self.naming.get("group_ids") or [])
        if not self.naming.get("group") or not ids:
            return
        by_group: dict = {}
        for e in self.stats.get("unknown_events") or []:
            by_group.setdefault(e.get("group", e["id"]), []).append(e["id"])
        for key in by_group:
            if key in self._patterns:
                by_group[key] = list(self._patterns[key]["ids"])
        best = max(by_group.values(), key=lambda g: len(ids & set(g)), default=None)
        if not best or not ids & set(best):
            return                                  # every one of them is gone: the picked event is dealt with elsewhere
        now = list(best)
        if len(now) < 2:
            self.naming["group"], self.naming["group_ids"] = False, []
            self.naming["cycle_id"] = now[0]
        elif set(now) != ids or self.naming.get("cycle_id") != now[0]:
            self.naming["group_ids"], self.naming["cycle_id"] = now, now[0]

    @callback
    def async_pick(self, cycle_id: int | None, group: bool = False) -> None:
        """The user picked an unknown event, or the group it belongs to, to name; offer its suggestion as the name.
        A group is answered as one: the ids of its events are noted now, and an answer applies to exactly those."""
        ev = self.unknown_event(cycle_id)
        members = self._group_ids(cycle_id) if group else []
        grouped = len(members) > 1
        self.naming = {"cycle_id": cycle_id if ev else None,
                       "name": (ev or {}).get("suggestion") or "",
                       "category": self.naming.get("category", "other"), "make": "", "model": "",
                       "type": guess_type((ev or {}).get("suggestion") or ""), "mixing": False, "together": [],
                       "group": grouped, "group_ids": list(members) if grouped else [],
                       "subject": (f"g{cycle_id}" if grouped else cycle_id) if ev else None}
        self._write_naming()

    @callback
    def async_auto_pick(self) -> None:
        """Ask about one event at a time: the one with a suggestion first, else the newest."""
        if self.unknown_event(self.naming.get("cycle_id")) is not None:
            return
        left = [ev for ev in self.stats.get("unknown_events") or [] if ev["id"] not in self._skipped and not ev.get("watching")]
        if not left:
            if self.naming.get("cycle_id") is not None:
                self.async_pick(None)
            return
        best = next((ev for ev in left if ev.get("suggestion")), left[0])
        if best.get("similar", 1) > 1:
            self.async_pick(best.get("group", best["id"]), group=True)       # a group is asked about as one
            return
        self.async_pick(best["id"])

    async def async_skip_picked(self) -> None:
        """Not now: move on to the next event; the skipped one comes back after a restart."""
        cid = self.naming.get("cycle_id")
        ids = await self._group_targets()
        if cid is not None:
            self._skipped.update(ids or [cid])
            self._set_result("skip", len(ids or [cid]), len(self.naming.get("group_ids") or [cid]))
        self.async_pick(None)
        self.async_auto_pick()

    async def async_watch_picked(self) -> None:
        """"I don't know, keep watching": the event (or the group) stays unnamed and in the learning, over a restart too,
        and is asked about again when there is something new to go on (see _mark_watched)."""
        cid = self.naming.get("cycle_id")
        ev = self.unknown_event(cid)
        if ev is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        ids = await self._group_targets() or [cid]
        asked = len(self.naming.get("group_ids") or [cid])
        guess = next((g["name"] for g in ev.get("guesses") or [] if g["score"] >= WATCH_SCORE), "")
        await self.hass.async_add_executor_job(self.store.watch, ids, _now(), len(ids), guess)
        self._undo_event = {"kind": "watch", "cid": cid, "ids": ids, "at": _now()}
        self._set_result("watch", len(ids), asked)
        self.naming = self._blank_naming()
        await self.hass.async_add_executor_job(self.refresh_stats)
        self.async_auto_pick()
        for ent in self.listeners:
            ent.async_write_ha_state()

    @property
    def ai_ask_on(self) -> bool:
        """The user switched on asking their own AI Task about unknown events (both options, off by default)."""
        return bool(self.entry.options.get(AI_ASK) and self.entry.options.get(AI_ENTITY))

    def _ai_for(self, key: str) -> str:
        """The AI Task for a kind of job: the one picked for it, or the main one when none is picked or the picked one is
        gone (the notice says so once)."""
        main = self.entry.options.get(AI_ENTITY) or ""
        chosen = self.entry.options.get(key) or ""
        if chosen and chosen != main:
            state = self.hass.states.get(chosen)
            if state is not None and state.state != "unavailable":
                return chosen
            self.ai_notice = "gone"
        return main

    def _quick(self) -> str:
        entity = self.quick_entity
        self._ai_used = entity
        return entity

    @property
    def chat_entity(self) -> str:
        """The AI Task for the chat and reasoning."""
        return self._ai_for(AI_CHAT)

    @property
    def quick_entity(self) -> str:
        """The AI Task for quick jobs: reading a description, suggestions, explanations, clear decisions."""
        return self._ai_for(AI_QUICK)

    def _provider(self, entity_id: str) -> str:
        """The integration an AI Task belongs to: the information goes to its provider."""
        reg = er.async_get(self.hass).async_get(entity_id) if entity_id else None
        return (reg.platform if reg else "") or "unknown"

    @property
    def ai_home_state(self) -> str:
        """The answer to "may I also look at the home?": off (no chat), yes, no, or ask (not answered for the AI Task's
        provider: until it is yes, nothing about the home is sent)."""
        if not self.ai_ask_on:
            return "off"
        note = self._home_note
        if not isinstance(note.get("answer"), bool) or note.get("provider") != self._provider(self.chat_entity):
            return "ask"
        return "yes" if note["answer"] else "no"

    @property
    def ai_home_on(self) -> bool:
        """Whether the owner allows sharing more about the home with the AI (presence, devices, areas)."""
        return self.ai_home_state == "yes"

    async def async_set_home_consent(self, answer: bool, entity_id: str | None = None) -> None:
        """Keep the answer (for the provider of the chat's AI Task, or of the one about to be saved); the page and the
        chat show it at once."""
        self._home_note = {"answer": bool(answer), "provider": self._provider(entity_id or self.chat_entity)}
        await self.hass.async_add_executor_job(self.store.set_note, chat_mod.NOTE_AI_HOME, self._home_note)
        self._write_naming()

    @property
    def ai_name(self) -> str:
        """The AI Task that answered last (the chat's own before any), as Home Assistant names it."""
        entity_id = self._ai_used or self.chat_entity
        state = self.hass.states.get(entity_id) if entity_id else None
        return (state.name if state else entity_id) or ""

    def ai_allowed_names(self) -> list[str]:
        """The names an AI answer may use: the built-in library's and the appliances already named."""
        names = {sig.name for sig in self.engine.library.sigs if sig.source != "personal" and sig.name}
        return sorted(names | set(self.appliances()))

    def _facts_for(self, ev: dict) -> dict:
        """The facts of one event that may leave Home Assistant (ai.event_facts) plus, when chargers are measured
        and their recent changes reach back to the event, whether a charger changed power near its start."""
        started = when_text(dt_util.as_local(dt_util.utc_from_timestamp(ev["start"])), dt_util.now())
        facts = event_facts(ev, list(self.appliances()), started, ev.get("guesses"))
        chargers = [m for m in self.meters.meters.values() if m.role == "charger"]
        oldest = [min(t for t, _ in m.changes) for m in chargers if m.changes]
        if chargers and oldest and min(oldest) <= ev["start"]:
            facts["charger_changed_near_start"] = self.meters.charger_busy(ev["start"])
        # the measured devices' own power changes around the event: evidence to check a claim against
        lo, hi = ev["start"] - NEAR_EVENT_S, (ev.get("end") or ev["start"]) + NEAR_EVENT_S
        near = []
        for m in self.meters.meters.values():
            if m.mirror or not m.changes or min(t for t, _ in m.changes) > lo:
                continue            # its recent changes do not reach back to the event: nothing to say about it
            rows = [round(d) for t, d in m.changes if lo <= t <= hi and abs(d) >= 100]
            near.append({"device": str(m.name)[:60], "role": m.role or "device", "changes_w": rows[:8]})
        if near:
            facts["measured_devices_near_event"] = near[:8]
        if self.naming.get("group") and ev.get("id") == self.naming.get("cycle_id") and (grp := self.group_view()):
            facts["group"] = self._group_facts(grp)
        # what the owner really has on the screen to answer with (the AI must not point at anything that is not there)
        shown = list(ev.get("choices") or [])
        facts["on_screen"] = {
            "name_buttons": shown[:CHOICES],
            "show_all_names_button": len(ev.get("candidates") or []) > len(shown),
            "own_name_field": True,
            "more_than_one_thing_button": len(shown) >= 2,
            "also": ["I don't know, keep watching (kept and compared with new events, asked again when there is more to go on)",
                     "never ask about this (left out of the learning)"]}
        if ev.get("watching") or ev.get("news"):
            facts["owner_did_not_know"] = {"kept_watching": True, "new_since_then": ev.get("news")}
        return facts

    async def _async_facts(self, ev: dict) -> dict:
        """The facts of one event with what the meter and the measured devices showed while it was on, so that the AI does
        not have to ask the owner to look it up. The finest statistics there are, and they say how fine they are."""
        facts = self._facts_for(ev)
        start, end = ev["start"], ev.get("end") or ev["start"]
        devices = {eid: m for eid, m in self.meters.meters.items() if not m.mirror}
        phases = list(self.meter.power)
        for period, length in (("5minute", 300), ("hour", 3600)):
            got = await self._async_figures(start, end, {*phases, *devices}, period)
            if not any(got.get(eid) for eid in phases):
                continue
            seen = {}
            for i, eid in enumerate(phases):
                if rows := got.get(eid):
                    seen[f"L{i + 1}" if len(phases) > 1 else "total"] = {
                        "lowest_w": round(min(r["min"] for r in rows)), "average_w": round(sum(r["mean"] for r in rows) / len(rows)),
                        "highest_w": round(max(r["max"] for r in rows))}
            facts["house_meter_during_event"] = {"figures_per": "5 minutes" if length == 300 else "hour", **seen}
            used = []
            for eid, m in devices.items():
                rows = got.get(eid)
                top = max((r["max"] for r in rows), default=0.0) if rows else 0.0
                if rows and (top >= 50 or m.role == "charger"):
                    used.append((m.role != "charger", -top, {
                        "device": str(m.name)[:60], "role": m.role or "device", "highest_w": round(top),
                        **({"drew_nothing": True} if top < 50 else {})}))
            if used:
                facts["measured_devices_during_event"] = [d for *_, d in sorted(used, key=lambda u: u[:2])[:8]]
            break
        return facts

    async def _async_figures(self, start: float, end: float, ids: set[str], period: str) -> dict[str, list[dict]]:
        """The recorder's figures (W: start, min, mean, max) of the periods that overlap a time, by entity; {} without any."""
        if "recorder" not in self.hass.config.components:
            return {}
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        length = 300 if period == "5minute" else 3600
        first = start - start % length
        try:
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, dt_util.utc_from_timestamp(first),
                dt_util.utc_from_timestamp(max(end, first + 1)), set(ids), period, None, {"min", "mean", "max"}))
        except Exception as err:  # noqa: BLE001 - the figures are a help, never a condition
            _LOGGER.debug("No figures for the event: %s", err)
            return {}
        out = {}
        for eid, rows in (got or {}).items():
            state = self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            scale = 1000.0 if unit == "kw" else 1.0
            out[eid] = [{"start": float(r["start"]), **{k: float(r[k]) * scale for k in ("min", "mean", "max")}}
                        for r in rows if all(r.get(k) is not None for k in ("min", "mean", "max"))]
        return out

    def _group_facts(self, g: dict) -> dict:
        """What the AI is told about a group: how many events, when, how big and how long, how far apart. Numbers
        and times only, in the words the AI is asked to use."""
        now, local = dt_util.now(), lambda t: when_text(dt_util.as_local(dt_util.utc_from_timestamp(t)), dt_util.now())
        rng = lambda lo, hi, f=lambda v: v: [f(lo)] if lo == hi else [f(lo), f(hi)]      # noqa: E731
        out = {"events": g["n"], "first_event": local(g["first"]), "last_event": local(g["last"]),
               "typical_power_kw": round(g["power_typ"] / 1000, 1),       # the total over all phases
               "typical_power_per_phase_kw": {f"L{i + 1}": round(w / 1000, 1) for i, w in enumerate(g["per"]) if w} if g.get("per") else None,
               "power_kw": rng(g["power_min"], g["power_max"], lambda w: round(w / 1000, 1)),
               "minutes": rng(g["dur_min"], g["dur_max"], lambda sec: max(1, round(sec / 60))),
               "phase": g.get("lines") or None}
        if g.get("gap_typ") is not None:
            out["typical_minutes_between_events"] = round(g["gap_typ"] / 60, 1)
            out["minutes_between_events"] = rng(g["gap_min"], g["gap_max"], lambda sec: round(sec / 60, 1))
        if g.get("runs"):
            out["separate_runs"] = g["runs"]
            out["days_it_happened_on"] = g.get("days")
            out["rhythm"] = RHYTHM_WORDS.get(g.get("rhythm"), g.get("rhythm"))
            out["energy_kwh"] = g.get("kwh")
            if g.get("plateau_s") is not None:
                out["first_step_of_a_run_minutes" if g["rhythm"] != "steady" else "typical_run_minutes"] = round(g["plateau_s"] / 60, 1)
            if g.get("pulse_s") is not None:
                out["pulse_seconds"] = g["pulse_s"]
            if g.get("period_s") is not None:
                out["pulse_every_minutes"] = round(g["period_s"] / 60, 1)
        return out

    async def async_ask_ai(self) -> None:
        """Ask the user's AI Task what the picked event was; the answer is checked and offered as the usual
        tap buttons. Only the facts of this one event leave Home Assistant (ai.event_facts)."""
        cid = self.naming.get("cycle_id")
        ev = self.unknown_event(cid)
        if not self.ai_ask_on or ev is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if self.ai_state == "asking":
            return
        self.ai_state = "asking"
        self._write_naming()
        facts = await self._async_facts(ev)
        got = await async_suggest(self.hass, self._quick(), facts, self.ai_allowed_names())
        if got is None or not (got["names"] or got["note"]):
            self.ai_state = "failed"
            self._write_naming()
            return
        self.ai_answers[cid] = got
        self.ai_state = "idle"
        await self.hass.async_add_executor_job(self.refresh_stats)
        self._write_naming()

    # --- "Tell about an appliance": what the user says about a load, in plain words (statement.py) ----------------
    def _household_names(self) -> list[str]:
        return sorted({*self.appliances(), *self._listed_names()}, key=str.casefold)

    def _listed_names(self) -> list[str]:
        """The names on the household's list. One that only comes from the household questions ("Dishwasher") is left out when
        the home has a dishwasher under a name of its own: the same appliance is not offered twice."""
        from .appliance_list import items

        have, taken = self.appliances(), self._own_types()
        return [i["name"] for i in items(self.entry.options) if i.get("name")
                and (i["name"] in have or not i.get("household") or i.get("told") or i.get("type") not in taken)]

    async def _async_household_add(self, name: str, brand: str, model: str, text: str) -> bool:
        """The appliance is in the household list, saved without starting the entry again (no gap in the readings). An
        appliance that is already there is kept as it is, with a brand, a model or a text that was missing filled in."""
        from . import appliance_list
        from .learning import async_save_quietly, get

        await self.hass.async_add_executor_job(appliance_list.load)
        learning = get(self.hass, self.entry.entry_id)
        if learning is None:
            return False
        found = appliance_list.items(learning.options)
        same = next((i for i in found if i.get("name", "").casefold() == name.casefold()), None)
        if same is None:
            item = appliance_list.guessed_item(name, brand, model, text)
            changes = {appliance_list.APPLIANCES: [*found, item]}
        elif (brand and not same.get("brand")) or (model and not same.get("model")) or (text and not same.get("description")):
            new = {**same, "brand": same.get("brand") or brand, "model": same.get("model") or model,
                   "description": same.get("description") or text}
            changes = {appliance_list.APPLIANCES: [new if i is same else i for i in found]}
        else:
            return False
        async_save_quietly(self.hass, learning, changes)
        return True

    def tell_state(self) -> dict:
        """What the Tell panel shows: the unrecognised loads that are on, the appliances to pick from, and what was said."""
        now = _now()
        # what the Appliances page shows (named, measured, seen in its own temperature, a car's energy) is recognised: it is not
        # listed again as "not yet recognised"
        recognised = {sig.name.casefold() for sig in self.engine.library.sigs if sig.source == "personal"} | {n.casefold() for n in self.appliances()}
        own = [n for n in self._listed_names() if n.casefold() not in recognised]
        # "own": the household's appliances the learning does not recognise yet; "metered": the ones a device measures
        # by itself (a plug, a battery), which the panel keeps out of the short list
        loads = statement.running_loads(self.active_estimates(), now)
        for load in loads:
            load["lines"] = self.lines_of([1.0 if i in load["on"] else 0.0 for i in range(3)])
        return {"loads": loads, "names": self._household_names(),
                "own": sorted(own, key=str.casefold), "metered": sorted(self.metered_appliances(), key=str.casefold),
                "statements": [{k: st[k] for k in ("id", "name", "kind", "state", "at", "note")} | {"events": len(st["cycle_ids"])}
                               for st in self._statements_recent],
                "now": now}

    def _on_own_phases(self, name: str, load: dict) -> bool:
        """Steps on separate phases are one load when the appliance is known to use exactly such phases (a hob with plates on
        two of them); otherwise one load cannot be told from several."""
        own = frozenset().union(*(active_lines(s.split) for s in self.engine.library.sigs
                                  if s.source == "personal" and s.changing and s.name == name and s.split))
        return bool(own) and set(load["on"]) <= own

    async def async_tell_refresh(self) -> dict:
        self._statements_recent = await self.hass.async_add_executor_job(self.store.statements, None, 8)
        self._statements_recent = [s for s in self._statements_recent if s["state"] != statement.STATE_UNDONE]
        return self.tell_state()

    async def async_tell_appliance(self, data: dict) -> dict:
        """Take what the user said. data: name; brand, model, text (all optional); when: now / used / earlier / add;
        for now: load (an id from tell_state, or none for "I don't see it"); for used and earlier: time (earlier) and
        events (the ids picked from the candidates) or unseen. Returns {"status": ...} in plain facts."""
        name = re.sub(r"[<>`]", "", str(data.get("name") or "")).strip()[:40]
        if not name:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        brand, model = (str(data.get(k) or "").strip()[:40] for k in ("brand", "model"))
        text = re.sub(r"[<>`]", "", str(data.get("text") or "")).strip()[:300]
        when = data.get("when") or "add"
        now = _now()
        if when not in statement.KINDS:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        out: dict
        if when == "add":
            await self._async_household_add(name, brand, model, text)
            sid = await self.hass.async_add_executor_job(
                self.store.add_statement, name, "add", statement.STATE_ADDED, now)
            out = {"status": "added", "id": sid}
        elif when == "now":
            if data.get("load"):
                loads = {l["id"]: l for l in statement.running_loads(self.active_estimates(), now)}
                found = loads.get(str(data["load"]))
                if found is None:
                    return {"status": "gone", **self.tell_state()}     # it ended while the panel was open
                await self._async_household_add(name, brand, model, text)
                if found["unclear"] and not self._on_own_phases(name, found):
                    sid = await self.hass.async_add_executor_job(
                        self.store.add_statement, name, "now", statement.STATE_UNSEEN, now, None, found["power_w"],
                        statement.WHY_UNCLEAR)
                    out = {"status": "unclear", "id": sid}
                else:
                    sid = await self.hass.async_add_executor_job(
                        self.store.add_statement, name, "now", statement.STATE_PENDING, now, found["steps"],
                        found["power_w"])
                    self._pending = await self.hass.async_add_executor_job(
                        self.store.statements, (statement.STATE_PENDING,), 50)
                    out = {"status": "pending", "id": sid}
            else:           # "I don't see it": kept, and linked later only by asking
                await self._async_household_add(name, brand, model, text)
                sid = await self.hass.async_add_executor_job(
                    self.store.add_statement, name, "now", statement.STATE_UNSEEN, now)
                out = {"status": "unseen", "id": sid}
        else:
            at = now if when == "used" else float(data.get("time") or 0.0)
            if when == "earlier" and not at:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
            span = (at - 1800.0, now) if when == "used" else (at - 900.0, at + 900.0)
            if not data.get("events") and not data.get("unseen"):
                rows = await self.hass.async_add_executor_job(self.store.events_between, *span)
                found = statement.candidates(rows, span)
                for c in found:
                    c["lines"] = self.lines_of(c.pop("dp"))
                return {"status": "candidates", "events": found}
            await self._async_household_add(name, brand, model, text)
            if data.get("unseen") or not data.get("events"):
                sid = await self.hass.async_add_executor_job(
                    self.store.add_statement, name, when, statement.STATE_UNSEEN, at)
                out = {"status": "unseen", "id": sid}
            else:
                allowed = {r["id"] for r in await self.hass.async_add_executor_job(self.store.events_between, *span)}
                ids = [int(i) for i in data["events"] if int(i) in allowed]
                if not ids:
                    return {"status": "gone", **self.tell_state()}
                category = self.appliances().get(name) or guess_category(name)
                await self.hass.async_add_executor_job(self.store.allow, name)
                await self.hass.async_add_executor_job(self._label_ids, ids, ids[0], name, category, "statement")
                sid = await self.hass.async_add_executor_job(
                    self.store.add_statement, name, when, statement.STATE_APPLIED, at)
                await self.hass.async_add_executor_job(partial(self.store.update_statement, sid, cycle_ids=ids))
                kept = [await self.hass.async_add_executor_job(self.store.get_cycle, i) for i in ids]
                out = {"status": "labelled", "id": sid, "events": len(ids),
                       "changing": any(k and k[1]["mean_w"] for k in kept)}
        await self.async_appliances_changed()
        return {**out, **(await self.async_tell_refresh())}

    # --- "Turn it on now" (guided teaching) ------------------------------------------------------
    def turnon_state(self) -> dict:
        sess = self._turnon
        if sess is None:
            return {"state": "idle"}
        sess.expire(_now())
        out = sess.view(_now())
        if sess.state == turn_on.DONE:
            out["result"] = sess.result()
        return out

    async def async_turnon(self, op: str, data: dict | None = None) -> dict:
        """start (name, brand, model, text) / state / done (the owner says it is off) / cancel / save. Everything is plain
        facts for the panel; nothing technical is asked."""
        data = data or {}
        if op == "start":
            name = re.sub(r"[<>`]", "", str(data.get("name") or "")).strip()[:40]
            if not name:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
            self._turnon = turn_on.Session.start(name, _now(), list(self._trace))
            self._turnon_info = {k: str(data.get(k) or "").strip()[:300 if k == "text" else 40] for k in ("brand", "model", "text")}
        elif op == "done" and self._turnon is not None:
            self._turnon.finish()
        elif op == "cancel" and self._turnon is not None:
            self._turnon.cancel()
            self._turnon = None
            return {"state": "idle"}
        elif op == "save":
            return await self._async_turnon_save()
        return self.turnon_state()

    def _turnon_store(self, sess: "turn_on.Session", res: dict) -> list[int]:
        """Executor: the run becomes an example the owner named while it ran (trust level 2). An event the learning saw
        itself at that power is named; else the run as watched is added (a small appliance the learning cannot see by
        itself, or a run of pulses kept as one changing load)."""
        from .nilm.signatures import Cycle
        name = sess.name
        category = self.appliances().get(name) or guess_category(name)
        named_at = max(sess.started, res["start"] - 30.0)
        self.store.allow(name)
        ids: list[int] = []
        if not res["pulsing"]:
            for row in self.store.events_between(res["start"] - 60.0, res["end"] + 60.0):
                total = sum(abs(row[k] or 0.0) for k in ("dp1", "dp2", "dp3"))
                if res["power_w"] and abs(total - res["power_w"]) / res["power_w"] <= 0.3 and abs(row["start"] - res["start"]) <= 90.0:
                    ids = [row["id"]]
                    break
        if ids:
            cid = ids[0]
        else:
            cyc = Cycle(res["start"], res["end"], list(res["phases"]), list(res["reactive"]), res["rise_s"], changing=res["pulsing"])
            cid = self.store.add_cycle(cyc, status="new", mean_w=float(res["power_w"]) if res["pulsing"] else None,
                                       varied=res["pulsing"])
            ids = [cid]
        self.store.set_label(cid, name, "user", named_at)
        if not res["pulsing"]:
            self.engine._learn(name, category)
        self.engine.refresh_personal()
        self.engine.reclassify()
        return ids

    async def _async_turnon_save(self) -> dict:
        sess = self._turnon
        res = sess.result() if sess is not None and sess.state == turn_on.DONE else None
        if res is None:
            return {**self.turnon_state(), "saved": False}
        info = getattr(self, "_turnon_info", {})
        await self._async_household_add(sess.name, info.get("brand", ""), info.get("model", ""), info.get("text", ""))
        ids = await self.hass.async_add_executor_job(self._turnon_store, sess, res)
        sid = await self.hass.async_add_executor_job(self.store.add_statement, sess.name, "now", statement.STATE_APPLIED, res["start"])
        await self.hass.async_add_executor_job(partial(self.store.update_statement, sid, cycle_ids=ids))
        await self.async_appliances_changed()
        self._turnon = None
        return {"state": "saved", "saved": True, "name": sess.name, "id": sid, "result": res, **(await self.async_tell_refresh())}

    async def async_tell_undo(self, sid: int) -> dict:
        """Take a statement back: the events it named are unknown again, what the learning took from them is taken out,
        and a load that was waiting is no longer waited for. The appliance stays in the household list."""
        found = next((s for s in await self.hass.async_add_executor_job(self.store.statements, None, 200)
                      if s["id"] == sid), None)
        if found is None or found["state"] == statement.STATE_UNDONE:
            return {"status": "gone", **(await self.async_tell_refresh())}
        ids = found["cycle_ids"]
        back = [i for i in ids if await self.hass.async_add_executor_job(self.store.reopen, i, "labelled")]
        await self.hass.async_add_executor_job(partial(self.store.update_statement, sid, state=statement.STATE_UNDONE, tracked=[]))
        self._pending = [s for s in self._pending if s["id"] != sid]
        if back:
            await self.hass.async_add_executor_job(self.store.rebuild_personal)
            self.engine.refresh_personal()
            await self.hass.async_add_executor_job(self.engine.reclassify)
            await self.async_appliances_changed()
            await self.hass.async_add_executor_job(self.refresh_stats)
        return {"status": "undone", "events": len(back), **(await self.async_tell_refresh())}

    async def _async_expire_statements(self) -> None:
        """A statement whose load never became an event (the meter did not show it clearly, or it ran on) is closed
        with a plain note, so that it is not waited for for ever."""
        old = [s for s in self._pending if _now() - s["at"] > statement.EXPIRE_S]
        for st in old:
            await self.hass.async_add_executor_job(partial(
                self.store.update_statement, st["id"], state=statement.STATE_UNSEEN, tracked=[],
                note="the meter did not show it clearly"))
            self._pending.remove(st)

    async def async_tell_go(self) -> None:
        """Read the typed sentence (the AI Task reads it, tell.py checks it), then look at the stored events of
        that window and propose what can be learned. A window that has not ended is looked at when it has."""
        if not self.ai_ask_on or not self.tell_text.strip():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if self.tell["state"] == "reading":
            return
        self._set_tell("reading")
        req = await tell.async_parse(self.hass, self._quick(), self.tell_text)
        if req is None:
            self._set_tell("failed")
            return
        await self._tell_begin(req)

    async def _tell_begin(self, req: dict) -> None:
        """A checked request: look at once, or when its window has ended."""
        self.tell["names"] = req["appliances"]
        self.tell["live"] = None
        live = self._tell_live_load(req)
        if live is not None:                    # "the hob is on now": the one load that is on and not recognised
            self.tell["assign"] = []
            self.tell["live"] = live
            self._set_tell("proposal")
            return
        wait = (req["end"] - dt_util.now()).total_seconds() + 20
        if wait > 0:
            self._set_tell("waiting")
            if self._tell_timer:
                self._tell_timer()
            async def _later(_now) -> None:         # a coroutine function: Home Assistant runs it in the event loop
                await self._tell_assess(req)
            self._tell_timer = async_call_later(self.hass, wait, _later)
            return
        await self._tell_assess(req)

    def _tell_live_load(self, req: dict) -> dict | None:
        """The sentence says one appliance is on right now, and exactly one clear load is: {name, load}; else None (the
        stored events of the window are looked at instead). Never when the loads cannot be told apart."""
        if len(req["appliances"]) != 1 or abs((req["start"] - dt_util.now()).total_seconds()) > 120:
            return None
        loads = statement.running_loads(self.active_estimates(), _now())
        if len(loads) != 1 or loads[0]["unclear"]:
            return None
        return {"name": req["appliances"][0], "load": loads[0]["id"]}

    async def _tell_assess(self, req: dict) -> None:
        self._tell_timer = None
        lo, hi = req["start"].timestamp() - 60, req["end"].timestamp() + 60
        rows = await self.hass.async_add_executor_job(self.store.unknown_between, lo, hi)
        seen = await self.hass.async_add_executor_job(self.store.cycles_between, lo - 3600, hi + 3600)
        names = set(req["appliances"])
        # what is already recognised as these appliances (by the learning or by the owner), as one span per session
        mine = sorted((c["start"], c["start"] + c["minutes"] * 60, float(c["power_w"] or 0.0)) for c in seen
                      if c["label"] and self._alias.get(c["label"], c["label"]) in names)
        sessions: list[list[float]] = []
        for a, b, w in mine:
            if sessions and a - sessions[-1][1] <= 900:
                sessions[-1][1] = max(sessions[-1][1], b)
                sessions[-1][2] += w * (b - a) / 3600.0 / 1000.0
            else:
                sessions.append([a, b, w * (b - a) / 3600.0 / 1000.0])
        here = [x for x in sessions if x[0] <= hi and x[1] >= lo]
        if len(names) == 1 and here:        # already recognised for that time: say so plainly and propose nothing
            first, last = min(x[0] for x in here), max(x[1] for x in here)
            kwh = sum(x[2] for x in here)
            local = lambda ts: dt_util.as_local(dt_util.utc_from_timestamp(ts))      # noqa: E731
            text = tell.recognised_text(self.hass.config.language, next(iter(names)), local(first), local(last), kwh)
            self.tell = {"state": "idle", "assign": [], "names": [], "advice": ""}
            self.tell_text = ""
            self._ask_for = self.subject_key()
            self.ask = {"state": "answer", "kind": "answer", "answer": text, "name": "", "noted": []}
            self._write_naming()
            return
        # short pulses inside a recognised session are leftovers of it: never offered as examples
        inside = lambda r: any(a - 120 <= r["start"] and r["end"] <= b + 120 for a, b, _w in mine)      # noqa: E731
        steps = [{"id": r["id"], "start": r["start"], "end": r["end"],
                  "power_w": round(abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])),
                  "phases": sum(1 for k in ("dp1", "dp2", "dp3")
                                if abs(r[k]) > 0.25 * max(abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"]), 1))}
                 for r in rows if not inside(r)]
        verdict = tell.assess(req, steps)
        self.tell["assign"] = verdict.get("assign") or []
        self.tell["facts"] = verdict.get("facts") or {}
        ids = {cid for cid, _n in self.tell["assign"]}
        picked = [x for x in steps if x["id"] in ids]
        self.tell["span"] = [min(x["start"] for x in picked), max(x["end"] for x in picked)] if picked else None
        if verdict["ok"]:
            self._set_tell("proposal")
            return
        self.tell["advice"] = ""
        self._set_tell("blocked" if verdict["reasons"] != ["no_steps"] else "none")
        if verdict["reasons"] != ["no_steps"]:
            self.tell["advice"] = await tell.async_alternative(self.hass, self._quick(), verdict)
            self._write_naming()

    @callback
    def _set_tell(self, state: str) -> None:
        self.tell["state"] = state
        if state in ("reading", "waiting"):
            self.tell["advice"] = ""
        self._write_naming()

    async def async_tell_confirm(self) -> None:
        """The user said yes to the proposal: name the steps; learning stores them like any named event."""
        live = self.tell.get("live")
        if self.tell["state"] != "proposal" or not (self.tell["assign"] or live):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if live:                                # kept as a statement, the load is named when it ends
            done = await self.async_tell_appliance({"name": live["name"], "when": "now", "load": live["load"]})
            self.tell = {"state": "done", "assign": [], "names": self.tell["names"], "advice": "", "live": None,
                         "said": done.get("status")}
            self.tell_text = ""
            self._write_naming()
            return
        taught: dict[str, list[int]] = {}
        for cid, name in self.tell["assign"]:
            if self.unknown_event(cid) is None and await self.hass.async_add_executor_job(
                    self.store.get_cycle, cid) is None:
                continue
            category = self.appliances().get(name) or guess_category(name)
            await self.hass.async_add_executor_job(self.store.allow, name)
            await self.hass.async_add_executor_job(self.engine.label, cid, name, category)
            taught.setdefault(name, []).append(cid)
        saved = None
        for name, ids in taught.items():
            item = await self.hass.async_add_executor_job(self._log_teaching, "chat", name, ids)
            if item:
                saved = {k: item[k] for k in ("id", "source", "name", "from", "to")} | {"n": len(item["ids"])}
                async def _undo(tid=item["id"]) -> None:
                    await self.async_teaching_undo(tid)
                self._undo = [_undo]
        self.tell = {"state": "done", "assign": [], "names": self.tell["names"], "advice": "", **({"saved": saved} if saved else {})}
        self.tell_text = ""
        await self.async_appliances_changed()
        self._write_naming()

    async def async_fix_go(self) -> None:
        """Read the typed correction (the AI Task reads it, fix.py checks it) and propose one action."""
        if not self.ai_ask_on or not self.fix_text.strip():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if self.fix["state"] == "reading":
            return
        self.fix = {"state": "reading", "action": None}
        self._write_naming()
        got = await fix_mod.async_parse(self.hass, self._quick(), self.fix_text,
                                        sorted(self.appliances()))
        self.fix = {"state": "proposal" if got else "failed", "action": got}
        self._write_naming()

    async def async_fix_confirm(self) -> None:
        """The user said yes: run the same rename, merge, forget or type change as the appliance card."""
        act = self.fix.get("action")
        if self.fix["state"] != "proposal" or not act or act["appliance"] not in self.appliances():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        item = {"do": act["action"], "a": act["appliance"], "b": act["new_name"] or act["type"]}
        undo = await changes.apply(self, item)
        self._undo = [undo] if undo else []
        self.fix, self.fix_text = {"state": "done", "action": act}, ""
        self._write_naming()

    def appliance_facts(self, name: str) -> dict:
        """Executor: what the page shows of an appliance, for a question about it: use, cost, runs and how it runs."""
        def used(kwh: float, cost: float | None) -> dict:
            return {"kwh": round(kwh, 2), **({"cost": round(cost, 2)} if cost is not None else {})}

        out: dict = {"name": name, "currency": self._currency_now(), "running_now": self.running(name),
                     "today": used(self.energy_kwh(name), self.cost_of(name)),
                     "last_7_days": used(self.period_kwh("week", name), self.period_cost("week", name)),
                     "this_month": used(self.period_kwh("month", name), self.period_cost("month", name)),
                     "known_by": {"named": "named by the owner", "measured": "measured by its own device",
                                  "derived": "seen in its temperature"}.get(self.source(name), "recognised, not confirmed")}
        def clock(ts: float) -> str:
            return when_text(dt_util.as_local(dt_util.utc_from_timestamp(ts)), dt_util.now())

        run = self.run_of(name)
        if run.get("count"):
            out["runs_today"] = run["count"]
        if self.source(name) == "measured":
            return out                  # its runs before today are not counted from the house meter's events
        hold, starts, end = self._hold(name), [], 0.0
        for r in self.store.named_cycles(_now() - 7 * 86400):
            if self._alias.get(r["label"], r["label"]) != name:
                continue
            if not starts or r["start"] - end > hold:
                starts.append(r["start"])
            end = max(end, r["end"])
        out["runs_last_7_days"] = len(starts)
        out["latest_starts"] = [clock(t) for t in starts[-5:]]
        got = self.pattern_of(name)
        if got:
            out["usual_run"] = {"minutes": got["minutes"], "power_kw": round((got.get("power_w") or 0) / 1000, 1),
                                **({"phase": got["lines"]} if got.get("lines") else {})}
        return out

    async def async_ask_send(self) -> None:
        """The one box: the AI Task works out what the message is (ask.py) and the matching, checked code takes
        over. A question is answered, a statement is used as evidence and its facts are kept at once; anything that
        changes an appliance or names the event waits for one confirm tap."""
        text = self.ask_text.strip()
        if text and self.ask["state"] != "reading":
            done = finished.parse(text, sorted(self.appliances()))      # "the washing machine just finished": plain rules, no AI
            if done:
                await self._async_finished(text, done)
                return
        if text and self._boost is not None and not self._boost.final and self.ask["state"] != "reading":
            said = marks_mod.parse(text, _now(), dt_util.DEFAULT_TIME_ZONE)      # "I pulled the plug at 12:10": a time mark for the running test, no AI
            if said:
                await self._async_mark(text, said)
                return
        if text and self.ask["state"] != "reading" and self.sensor_choices():
            tile = ASK_ABOUT.match(text)
            where = sensor_link.parse_words(text[tile.end():] if tile else text, self.sensor_choices(), list(self.appliances()), tile.group(1) if tile else None)
            if where:                                  # "the Ruuvi tag is in the freezer now": a link the owner can see and change, no AI
                await self._async_words_link(text, where, tile.group(1) if tile else None)
                return
        if not self.ai_ask_on or not text:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if self.ask["state"] == "reading":
            return
        self.fix = {"state": "idle", "action": None}
        self.tell = {"state": "idle", "assign": [], "names": [], "advice": ""}
        self.ask_text = ""                      # the box empties when the sentence is sent, like a chat
        self.ask = {"state": "reading", "kind": None, "answer": "", "name": ""}
        self._report_offer = None
        self._ask_pending = text
        asked = ASK_ABOUT.match(text)
        sug = asked.group(1) if asked and asked.group(1) in self.testable_names() else None      # the box of a suggested tile: it is about that one
        app = sug or (self.editing.get("name") if asked else None)        # the box in an appliance's details
        self._ask_for = f"app:{app}" if app else self.subject_key()
        self._write_naming()
        about = await self.hass.async_add_executor_job(self.appliance_facts, app) if app and not sug else None
        if app and not sug:
            self.async_edit()           # its details stay open while they are talked about
        ev = None if app else self.unknown_event(self.naming.get("cycle_id"))
        facts = None
        if ev is not None:
            facts = await self._async_facts(ev)
        self._undo = []
        known = changes.devices(self)
        thread = self.chats.about(app, _now()) if app else self._thread()
        ids = [] if app else self._subject_ids()[0]
        ctx = HomeContext(self)
        allow_home = self.ai_home_on
        context = await ctx.basics(ids)
        context.update(await self.ask_knowledge(thread))          # one knowledge for every box: the tests and what was said about the same appliance elsewhere
        if allow_home:
            context["home"] = await ctx.home(ids)
        times = ctx.event_times(ids) or ([ev["start"]] if ev else [])
        def fmt(ts: float) -> str:
            """A time in plain words for the Noted line and the AI: "now" when it is the time of the message."""
            return "now" if abs(ts - _now()) < 120 else when_text(dt_util.as_local(dt_util.utc_from_timestamp(ts)), dt_util.now())
        told = [f["text"] + (f" ({chat_mod.period_text(f, fmt)})" if chat_mod.period_text(f, fmt) else "")
                for f in self.memory.relevant(times)]
        allowed = self.ai_allowed_names()

        async def parse(sentence: str, entity: str | None = None) -> dict | None:
            """One message, with up to ASK_CALLS calls when the AI asks for look-ups (read only, one total time limit)."""
            entity = entity or self.chat_entity
            results: dict = {}
            carried: list[str] = []         # facts the AI stated in a call that asked for a look-up are kept, not lost
            deadline = time.monotonic() + ASK_TIME_S
            for call in range(1, ASK_CALLS + 1):
                can_look = call < ASK_CALLS and time.monotonic() < deadline
                got = await ask_mod.async_parse(
                    self.hass, entity, sentence, sorted(self.appliances()), facts,
                    devices=known, remembered=told, last=chat_mod.Chats.shown_to_ai(thread), context=context or None,
                    results=results or None, rejected=list(thread.get("rejected") or []), allowed=allowed, can_look=can_look,
                    about=about, testable=[sug] if sug else self.testable_names())
                wanted = (got or {}).get("lookups") or []
                if got and wanted and can_look:
                    carried += list(got.get("facts") or []) + [i["b"] for i in got.get("items") or [] if i["do"] == "remember"]
                if not got or not wanted or not can_look:
                    if got and got["kind"] != "lookup" and carried:
                        have = {f.lower() for f in (got.get("facts") or [])} | {i["b"].lower() for i in got.get("items") or [] if i["do"] == "remember"}
                        more = [f for f in dict.fromkeys(carried) if f.lower() not in have]
                        if got["kind"] == "changes":
                            got["items"] += [{"do": "remember", "a": "", "b": f} for f in more]
                        elif more:
                            got["facts"] = list(got.get("facts") or []) + more
                    return None if got and got["kind"] == "lookup" else got
                for kind, arg in wanted:
                    if time.monotonic() >= deadline:
                        break
                    self.ask = {"state": "reading", "kind": None, "answer": "", "name": "", "checking": {"kind": kind, "arg": arg}}
                    self._write_naming()
                    results[f"{kind}: {arg}"] = await ctx.lookup(kind, arg, ids, allow_home)
            return None

        self.ai_notice = ""
        used = self.chat_entity
        got = await parse(text, used)
        main = self.entry.options.get(AI_ENTITY) or ""
        if got is None and used != main:            # the chosen AI Task did not answer: the main one does, and the owner is told once
            self.ai_notice = self.ai_notice or "failed"
            used = main
            got = await parse(text, used)
        self._ai_used = used
        if got and got["kind"] == "several":        # one change each, proposed together
            items, skipped, said = [], [], []
            for part in got["parts"]:
                one = await parse(part)
                if one and one["kind"] == "changes":
                    items += one["items"]
                elif one and one["kind"] == "fix":
                    act = one["action"]
                    items.append({"do": act["action"], "a": act["appliance"], "b": act["new_name"] or act["type"]})
                elif one and one["kind"] == "answer":
                    said.append(one["answer"])          # a remark that is not a change is answered, not dropped
                else:
                    skipped.append(part)
            if items:
                got = {"kind": "changes", "items": items, "skipped": skipped}
            elif said:
                got = {"kind": "answer", "answer": " ".join(said)[:MAX_REPLY]}
            else:
                got = None
        noted: list[dict] = []
        announced = None
        if got and got["kind"] == "test":           # the owner asked to test a suggested appliance now (in words, in the box)
            got = {"kind": "answer", "answer": await self._async_test_from_words(got["name"], got["way"], got.get("minutes"))}
        if got and got["kind"] == "announce":       # an announced run is watched; the sentence is not also kept as a fact (one statement, one thing stored)
            announced = await self._async_announce_set(got["announce"])
            got = {"kind": "answer", "answer": announced["text"]}
        if got:
            # what the owner told us is kept at once and can be undone with one tap; only changes to names and appliances wait
            told_now = list(got.get("facts") or [])
            if got["kind"] == "changes":
                told_now += [i["b"] for i in got["items"] if i["do"] == "remember"]
                got["items"] = [i for i in got["items"] if i["do"] != "remember"]
                if not got["items"]:
                    got = {**{k: v for k, v in got.items() if k not in ("items", "skipped")}, "kind": "answer",
                           "answer": got.get("answer") or ""}
            told_now = chat_mod.merge_facts(told_now, _now(), dt_util.DEFAULT_TIME_ZONE)     # one statement is one fact, never two lines
            asked_units: list[str] = []
            for fact in told_now:
                conflict = await self.hass.async_add_executor_job(
                    changes.power_conflict, fact, list(self.appliances()), self.measured_power_w)
                key = f"{conflict['name']}|{round(conflict['stated_w'])}" if conflict else ""
                if conflict and key not in self._units_asked:
                    self._units_asked.add(key)          # asked once: a figure that is told again is kept as the owner says it
                    asked_units.append(changes.units_question(self.hass.config.language, conflict))
                    continue
                undo = await changes._remember(self, fact)
                self._undo.append(undo)
                parsed = chat_mod.parse_fact(fact, _now(), dt_util.DEFAULT_TIME_ZONE)
                if parsed:
                    noted.append({"text": parsed["text"], "from": parsed["from"], "to": parsed["to"],
                                  **({"unclear": True} if parsed.get("unclear") else {})})
            if got.get("ruled_out"):
                self.chats.rule_out(thread, got["ruled_out"])
            if got.get("best") or got.get("ruled_out"):
                for cid in ids:
                    if got.get("best"):
                        self.ai_answers.setdefault(cid, {"names": [], "note": ""})["names"] = list(got["best"])
                        self.ai_answers[cid]["first"] = True
                await self.hass.async_add_executor_job(self.refresh_stats)
        if got and asked_units:
            got["answer"] = " ".join([got.get("answer") or "", *asked_units]).strip()
        self._ask_pending = ""
        if got and got.get("fault"):                # a clear fault of the app: offered once, the owner decides
            key = re.sub(r"\W+", " ", got["fault"]["happened"].lower())[:80]
            if key not in self._faults_offered:
                self._faults_offered.add(key)
                self._report_offer = {**got["fault"], "said": text[:400]}
        if got:
            reply = got.get("answer") or got.get("note") or self._said_instead(got)
            self.chats.add(thread, text, reply, _now())
            await self._save_chats()
        if got is None:
            self.ask_text = text                # keep the sentence so that it can be sent again
            self.ask = {"state": "failed", "kind": None, "answer": "", "name": ""}
        elif got["kind"] == "answer":
            self.ask = {"state": "answer", "kind": "answer", "answer": got["answer"], "name": "", "noted": noted,
                        **({"announced": announced["id"]} if announced else {})}
        elif got["kind"] == "changes":
            for item in got["items"]:
                item["merge"] = item["do"] == "rename" and item["b"] in self.appliances()
            self.ask = {"state": "proposal", "kind": "changes", "answer": got.get("answer") or "", "name": "",
                        "items": got["items"], "skipped": got.get("skipped") or [], "noted": noted}
        elif got["kind"] == "name":
            self.ask = {"state": "proposal", "kind": "name", "answer": got["note"], "name": got["name"], "items": [],
                        "noted": noted}
        elif got["kind"] == "fix":
            self.fix = {"state": "proposal", "action": got["action"]}
            self.ask = {"state": "delegated", "kind": "fix", "answer": "", "name": "", "noted": noted}
        else:
            self.tell_text = text
            self.ask = {"state": "delegated", "kind": "tell", "answer": "", "name": "", "noted": noted}
            self._set_tell("reading")
            await self._tell_begin(got["request"])
        self._write_naming()

    # --- an announced run is a test ("it will run today 22:00 to 23:45") -------------------------------------------------
    def _clock(self, ts: float) -> str:
        d = dt_util.as_local(dt_util.utc_from_timestamp(ts))
        return d.strftime("%H:%M") if d.date() == dt_util.now().date() else d.strftime("%d.%m. %H:%M")

    async def _async_announce_set(self, req: dict) -> dict:
        """Keep the announced run (one record) and say in one line what will happen. Undo takes it away again."""
        note = await self.hass.async_add_executor_job(self.store.note, NOTE_ANNOUNCED) or {"items": [], "n": 0}
        note["n"] = int(note.get("n", 0)) + 1
        item = {"id": note["n"], "name": req["name"], "from": req["from"], "to": req["to"], "at": _now(), "state": announce_mod.WAITING,
                **({"new": True} if req.get("new") else {})}
        note["items"] = (note.get("items") or [])[-19:] + [item]
        await self.hass.async_add_executor_job(self.store.set_note, NOTE_ANNOUNCED, note)
        async def undo(i=item["id"]) -> None:
            cur = await self.hass.async_add_executor_job(self.store.note, NOTE_ANNOUNCED) or {}
            cur["items"] = [x for x in cur.get("items") or [] if x["id"] != i or x.get("state") != announce_mod.WAITING]
            await self.hass.async_add_executor_job(self.store.set_note, NOTE_ANNOUNCED, cur)
        self._undo = [undo]
        text = announce_mod.say(self.hass.config.language, "watch_new" if item.get("new") else "watch", item["name"], self._clock(item["from"]), self._clock(item["to"]))
        return {"id": item["id"], "text": text}

    def _announce_events(self, item: dict) -> list[dict]:
        """Executor: the unnamed events of the window, each with whether it could be the appliance (its own phases and power, when the
        home has seen it before)."""
        rows = self.store.unknown_since(item["from"] - announce_mod.SLACK_S)
        mine = any(sig.source == "personal" and sig.name == item["name"] for sig in self.engine.library.sigs)
        out = []
        for r in rows:
            if r["start"] > item["to"]:
                continue
            got = self.store.get_cycle(r["id"])
            fits = None if not mine or not got else self._own_fit(item["name"], got[0]) is not None
            steps = [abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])]
            out.append({"id": r["id"], "start": r["start"], "end": r["end"], "fits": fits, "phase": (steps.index(max(steps)) + 1) if len(self.meter.power or []) > 1 and max(steps) > 0 else None,
                        "power_w": r["mean_w"] or abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])})
        return out

    async def _async_announce_tick(self, _now_dt=None) -> None:
        """Every minute: a window that is over (and its events stored) is judged once. One run that fits is named (and can be undone in
        Recent teachings); nothing or several: nothing is named. The owner is told in one line on the phone they chose."""
        note = await self.hass.async_add_executor_job(self.store.note, NOTE_ANNOUNCED)
        todo = [i for i in (note or {}).get("items") or [] if i.get("state") == announce_mod.WAITING and _now() > i["to"] + announce_mod.GRACE_S]
        for item in todo:
            events = await self.hass.async_add_executor_job(self._announce_events, item)
            verdict = announce_mod.judge(item, events)
            item.update(state=verdict["state"], judged=_now(), ids=verdict["ids"])
            lang, a, b = self.hass.config.language, self._clock(item["from"]), self._clock(item["to"])
            if item.get("new"):
                # something the home does not know: one load seen is only a suggestion (its tile on Appliances), never a name; nothing is saved otherwise
                if verdict["state"] == announce_mod.SEEN:
                    run = [e for e in events if e["id"] in verdict["ids"]]
                    item["state"] = SUGGESTED
                    item["found"] = {"at": verdict["start"], "end": verdict["end"], "w": round(max(e["power_w"] for e in run)),
                                     "phase": max((e.get("phase") or 0 for e in run), default=0) or None}
                    text = announce_mod.say(lang, "seen_new", item["name"], self._clock(verdict["start"]))
                else:
                    text = announce_mod.say(lang, verdict["state"] + "_new", item["name"], a, b, verdict["count"])
            elif verdict["state"] == announce_mod.SEEN:
                await self._async_name_run(item, verdict["ids"])
                text = announce_mod.say(lang, "seen", item["name"], self._clock(verdict["start"]))
            else:
                text = announce_mod.say(lang, verdict["state"], item["name"], a, b, verdict["count"])
            item["text"] = text
            await self.hass.async_add_executor_job(self.store.set_note, NOTE_ANNOUNCED, note)
            from .questions import phone_service
            service = phone_service(self.entry.options)
            if service:
                try:
                    await self.hass.services.async_call("notify", service, {"title": item["name"], "message": text,
                                                                            "data": {"tag": "cozify_announced"}}, blocking=False)
                except Exception as err:  # noqa: BLE001 - a phone that is away must not matter
                    _LOGGER.debug("The announced-run result could not be sent: %s", err)
        if any(i.get("new") for i in todo):             # a suggestion has appeared: its tile is made now, not with the next refresh
            await self.async_refresh_always_on()

    async def _async_name_run(self, item: dict, ids: list[int]) -> None:
        """Name the events of an announced run with the announced name (the same for a known appliance, and for a suggestion the owner said Yes to)."""
        category = self.appliances().get(item["name"]) or guess_category(item["name"])
        await self.hass.async_add_executor_job(self.store.allow, item["name"])
        for cid in await self.hass.async_add_executor_job(self.store.still_new, ids):
            await self.hass.async_add_executor_job(self.engine.label, cid, item["name"], category)
        logged = await self.hass.async_add_executor_job(self._log_teaching, "announced", item["name"], ids)
        item["teach"] = logged["id"] if logged else None
        await self.async_appliances_changed()

    # --- a new appliance announced by name: its one run is a suggestion on Appliances until the owner says Yes -------------
    @staticmethod
    def _new_row(item: dict) -> dict:
        f = item.get("found") or {}
        return {"key": f"new:{item['id']}", "kind": "new", "name": item["name"], "label": "", "watts": 0, "low": None, "high": None, "state": "proposed", "source": "meter",
                "new": True, "found": {"kind": "new", "sure": "possible", "phase": f.get("phase"), "seen": {"at": f.get("at"), "end": f.get("end"), "w": f.get("w"),
                                                                                                         "phase": f.get("phase"), "minutes": round(max(0.0, (f.get("end") or 0) - (f.get("at") or 0)) / 60.0)}}}

    async def _async_new_answer(self, key: str, state: str | None) -> None:
        """Yes names the seen run with the announced name (and can be taken back); Not this drops the suggestion; Undo puts it back."""
        note = await self.hass.async_add_executor_job(self.store.note, NOTE_ANNOUNCED) or {}
        item = next((x for x in note.get("items") or [] if x.get("new") and f"new:{x['id']}" == key), None)
        if item is None:
            return
        if state == always_on.CONFIRMED and item.get("state") == SUGGESTED:
            item["state"] = "named"
            await self._async_name_run(item, item.get("ids") or [])
        elif state == always_on.REMOVED and item.get("state") == SUGGESTED:
            item["state"] = "dismissed"
        elif state == always_on.PROPOSED and item.get("state") in ("named", "dismissed"):
            if item.get("state") == "named" and item.get("teach"):
                await self.async_teaching_undo(item["teach"])
            item["state"] = SUGGESTED
        else:
            return
        await self.hass.async_add_executor_job(self.store.set_note, NOTE_ANNOUNCED, note)

    async def ask_knowledge(self, thread: dict | None) -> dict:
        """What every box of the AI is told about the tests and the other conversations, so that the Appliances box and the Teach boxes know the
        same things: the test that is running or announced, the latest result of each suggestion, and what was said elsewhere about the same
        appliances. Small and bounded."""
        now, out = _now(), {}
        rows = [r for r in self._ao_rows or [] if r.get("source") == "meter" and r.get("found") and r.get("state") != "removed"]
        running, results = [], []
        test = self._boost
        if test is not None and not test.final:
            running.append({"appliance": test.name, "test": "running", "way": test.way or "its usual way", "started": self._clock(test.started),
                            "now": {"waiting": "waiting for the right moment", "ready": "ready, waiting for the owner", "watching": "watching the meter",
                                    "holding": "the step was seen, holding"}.get(test.state, test.state),
                            "waiting_for": "it to be running" if test.start_state == "running" else "its pause",
                            **({"owner_said_they": [{"did": m["kind"], "at": self._clock(m["at"])} for m in test.marks]} if test.marks else {})})
        note = await self.hass.async_add_executor_job(self.store.note, NOTE_ANNOUNCED)
        for item in (note or {}).get("items", []) if isinstance(note, dict) else []:
            if item.get("state") == announce_mod.WAITING:
                running.append({"appliance": item["name"], "test": "announced run", "watching_from": self._clock(item["from"]), "until": self._clock(item["to"])})
        for r in rows:
            t = r.get("tested")
            if t and t.get("verdict"):
                results.append({"appliance": r["name"], "tested": self._clock(t.get("at") or now), "verdict": t["verdict"], "reason": t.get("reason"),
                                **({"way": t["way"]} if t.get("way") else {})})
        if test is not None and test.state == boost_test.DONE and test.result and not any(x["appliance"] == test.name for x in results):
            results.append({"appliance": test.name, "tested": self._clock(test.result.get("at") or now), "verdict": test.result["verdict"], "reason": test.result.get("reason")})
        if running or results:
            out["tests"] = {"running_or_announced": running, "latest_result_per_suggestion": results[:6]}
        names = [r["name"] for r in rows] + ([test.name] if test is not None else [])
        elsewhere = self.chats.others(thread, names)
        if elsewhere:
            out["said_elsewhere_about_the_same_appliances"] = [{**e, "at": self._clock(e["at"])} for e in elsewhere]
        return out

    async def _async_words_link(self, text: str, where: dict, tile: str | None) -> None:
        """The owner said where a sensor is: it is linked (the same link the tile's picker makes) and the answer says so in one line."""
        now = _now()
        await self.async_link_sensor(where["sensor"], where["appliance"])
        name = next((c["name"] for c in self.sensor_choices() if c["id"] == where["sensor"]), where["sensor"])
        reply = {"sv": f"Klart: {name} sitter nu i {where['appliance']}. Jag jämför den med lasterna i cirka ett dygn och säger till när den tydligt följer en.",
                 "fi": f"Selvä: {name} on nyt kohteessa {where['appliance']}. Vertaan sitä kuormiin noin vuorokauden ja kerron, kun se selvästi seuraa yhtä."}.get(
            (self.hass.config.language or "en")[:2],
            f"Done: {name} is now in {where['appliance']}. I compare it with the loads for about a day and tell you when it clearly follows one.")
        thread = self.chats.about(tile, now) if tile else self._thread()
        self.chats.add(thread, text, reply, now)
        await self._save_chats()
        self.ask_text = ""
        self._ask_for = f"app:{tile}" if tile else self.subject_key()
        self.ask = {"state": "answer", "kind": "answer", "answer": reply, "name": "", "noted": []}
        self._write_naming()

    async def _async_mark(self, text: str, said: dict) -> None:
        """What the owner says about the test that is running ("I pulled the plug at 12:10", "I put it back in 10 s", "I heard the compressor
        start"): the time they state is the best evidence there is. The running test reads the meter around it, on every phase, and the answer
        says in one line what was seen (or that it will be looked at once the minute after has passed). No AI is used."""
        test, now, lang = self._boost, _now(), self.hass.config.language
        mark = test.mark(said["kind"], said["at"], now)
        clock = self._clock(said["at"])
        seen = mark.get("seen")
        own = None if test.phase is None else test.phase + 1
        direction = "up" if test._mark_sign(said["kind"]) > 0 else "down"
        if not mark["done"]:
            reply = marks_mod.say(lang, "noted", what=said["kind"], clock=clock)
        elif seen is None:
            reply = marks_mod.say(lang, "none", w=test.step_w, clock=clock)
        elif own is not None and seen["phase"] != own:
            reply = marks_mod.say(lang, "other", w=seen["w"], dir=direction, phase=seen["phase"], clock=self._clock(seen["at"]), expected=own, name=test.name)
        else:
            reply = marks_mod.say(lang, "own", w=seen["w"], dir=direction, phase=seen["phase"], clock=self._clock(seen["at"]),
                                  extra=said["kind"] == "did" and test.state == boost_test.HOLDING, name=test.name)
        if test.final:
            await self._async_boost_save()
        asked = ASK_ABOUT.match(text)                   # said in a tile's box: that conversation; said in another box: that one
        thread = self.chats.about(asked.group(1), now) if asked else self._thread()
        self.chats.add(thread, text, reply, now)
        await self._save_chats()
        self.ask_text = ""
        self._ask_for = f"app:{asked.group(1)}" if asked else self.subject_key()
        self.ask = {"state": "answer", "kind": "answer", "answer": reply, "name": "", "noted": []}
        self._write_naming()

    async def _async_finished(self, text: str, req: dict) -> None:
        """"The washing machine just finished": match it to the unnamed run that ended then and name it while it is fresh (a
        timed example). The answer says which run it was and what was saved, or why nothing was. No AI is used."""
        now, name = _now(), req["name"]
        lo, hi = finished.window(req, now)
        rows = await self.hass.async_add_executor_job(self.store.unknown_between, lo - 4 * 3600, hi)
        steps = [{"id": r["id"], "start": r["start"], "end": r["end"],
                  "power_w": round(r["mean_w"] or abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]))}
                 for r in rows if lo <= r["end"] <= hi]
        seen = await self.hass.async_add_executor_job(self.store.cycles_between, lo - 4 * 3600, hi)
        named = [{"start": c["start"], "label": c["label"]} for c in seen
                 if c["label"] and lo <= c["start"] + c["minutes"] * 60 <= hi]
        category = self.appliances().get(name) or guess_category(name)
        got = finished.decide(req, steps, named, now, finished.limits().get(category))
        if got["ok"]:
            await self.hass.async_add_executor_job(self.store.allow, name)
            for cid in got["assign"]:
                await self.hass.async_add_executor_job(self.engine.label, cid, name, category)
            if got["assign"]:
                await self.hass.async_add_executor_job(self._log_teaching, "chat", name, list(got["assign"]))
            await self.async_appliances_changed()
        local = lambda ts: when_text(dt_util.as_local(dt_util.utc_from_timestamp(ts)), dt_util.now())      # noqa: E731
        level = None
        if not got["ok"] and got["why"] == "none" and self.meter.power:        # no run: was a small steady rise seen on a phase?
            figures = await self._async_figures(now - 4 * 3600, now, set(self.meter.power), "5minute")
            names = {eid: f"L{i + 1}" for i, eid in enumerate(self.meter.power)}
            level = finished.raised({names[e]: rows for e, rows in figures.items() if e in names}, now, (lo, hi)) if figures else None
        reply = finished.answer(self.hass.config.language, name, got, local, NAMED_LIVE_S, level)
        thread = self._thread()
        self.chats.add(thread, text, reply, now)
        await self._save_chats()
        self.ask_text = ""
        self._ask_for = self.subject_key()
        self.ask = {"state": "answer", "kind": "answer", "answer": reply, "name": "", "noted": []}
        self._write_naming()

    def _subject_ids(self) -> tuple[list[int], bool]:
        """The events the conversation is about: the picked group's events, or the picked event."""
        if self.naming.get("group") and self.naming.get("group_ids"):
            return list(self.naming["group_ids"]), True
        cid = self.naming.get("cycle_id")
        return ([cid] if cid is not None else []), False

    def _thread(self) -> dict:
        """The conversation of the question on screen (it is made when there is none yet)."""
        ids, group = self._subject_ids()
        return self.chats.thread(ids, group, _now())

    async def _save_chats(self) -> None:
        await self.hass.async_add_executor_job(self.store.set_note, chat_mod.NOTE_CHATS, self.chats.dump())

    async def _save_memory(self) -> None:
        await self.hass.async_add_executor_job(self.store.set_note, chat_mod.NOTE_MEMORY, self.memory.dump())

    @staticmethod
    def _said_instead(got: dict) -> str:
        """The line a conversation keeps for a turn that was answered with a proposal and no words."""
        kind = got.get("kind")
        if kind == "name":
            return f"I proposed naming it {got.get('name')}."
        if kind == "fix":
            return "I proposed a correction."
        if kind == "tell":
            return "I read it as a note about what ran and when."
        if kind == "changes":
            return "I proposed some changes."
        return ""

    async def async_ask_new(self) -> None:
        """A new question: forget the conversation so far and empty the box."""
        asked = ASK_ABOUT.match(self.ask_text.strip() + " ")
        app = asked.group(1) if asked and asked.group(1) in self.testable_names() else self.editing.get("name")
        if app and asked:       # the box in an appliance's (or a suggestion's) details says so first
            self.chats.clear(self.chats.about(app, _now()))
            await self._save_chats()
        elif self.naming.get("cycle_id") is not None:
            self.chats.clear(self._thread())
            await self._save_chats()
        self._ask_pending = ""
        self._ask_for = None
        if self.ask["state"] != "reading":
            self.ask = {"state": "idle", "kind": None, "answer": "", "name": ""}
            self.ask_text = ""
            self._undo = []
        self._write_naming()

    def subject_key(self):
        """What the box is about: the picked event's id, or "g<id>" for a picked group (a conversation of its own)."""
        if self.naming.get("subject") is not None:
            return self.naming["subject"]       # fixed when it was picked: events joining the group do not change it
        cid = self.naming.get("cycle_id")
        return f"g{cid}" if cid is not None and self.naming.get("group") else cid

    def ask_view(self) -> dict:
        """What the one box shows, with the conversation so far."""
        view = self._ask_state_view()
        if self.naming.get("group"):
            view["group"] = len(self.naming.get("group_ids") or [])         # a proposal applies to all of them
            if view.get("kind") == "tell":                                  # a typed statement is about the home, never about the picked group
                view["group"], view["general"] = 0, len(self.naming.get("group_ids") or [])
        ids, group = self._subject_ids()
        found = self.chats.find(ids, group) if ids else None
        view["thread"], view["turns_total"] = chat_mod.Chats.view(found)       # the last turns; the whole thread comes by websocket
        view["subject"] = self._ask_for          # the event this answer was given for: it belongs in that event's chat only
        if self._ask_pending:
            view["pending"] = self._ask_pending
        if self._report_offer and (self._ask_for == self.subject_key() or str(self._ask_for).startswith("app:")):
            view["report"] = self._report_offer
        return view

    def _ask_state_view(self) -> dict:
        """A state and the words to fill in, from whichever part is working on it."""
        kind = self.ask.get("kind")
        if kind == "fix":
            act = self.fix.get("action") or {}
            return {"state": self.ask["state"] if self.ask["state"] == "undone" else self.fix["state"],
                    "undo": bool(self._undo), "kind": kind, "a": act.get("appliance"),
                    "b": act.get("new_name") or act.get("type"), "merge": (act.get("new_name") or "") in self.appliances(),
                    "action": act.get("action")}
        if kind == "tell":
            span = self.tell.get("span") or [None, None]
            return {"state": self.tell["state"], "kind": kind, "a": ", ".join(self.tell["names"]),
                    "count": len(self.tell["assign"]) or (1 if self.tell.get("live") else 0), "advice": self.tell["advice"],
                    "from": span[0], "to": span[1],
                    **({"saved": self.tell["saved"], "undo": bool(self._undo)} if self.tell.get("saved") else {})}
        if kind == "changes":
            return {"state": self.ask["state"], "kind": kind, "undo": bool(self._undo),
                    "items": [{k: v for k, v in i.items() if k != "eid"} for i in self.ask.get("items") or []],
                    "skipped": self.ask.get("skipped") or [], "answer": self.ask.get("answer") or "",
                    **({"noted": self.ask["noted"]} if self.ask.get("noted") else {})}
        view = {"state": self.ask["state"], "kind": kind, "answer": self.ask["answer"], "b": self.ask["name"]}
        if self.ask.get("checking"):
            view["checking"] = self.ask["checking"]
        if self.ask.get("noted"):               # facts kept from this message: shown with an Undo
            view["noted"], view["undo"] = self.ask["noted"], bool(self._undo)
        if self.ask.get("announced"):           # a run to watch: the same Undo
            view["announced"], view["undo"] = self.ask["announced"], bool(self._undo)
        if self.ask.get("items"):       # lasting facts that come with the proposal, kept when it is confirmed
            view["items"] = [{k: v for k, v in i.items() if k != "eid"} for i in self.ask["items"]]
        return view

    async def async_ask_confirm(self) -> None:
        """One tap: do what the proposal says, with the same code as the buttons."""
        kind = self.ask.get("kind")
        state = self.ask_view()["state"]
        if state == "answer" and self._undo and (self.ask.get("noted") or self.ask.get("announced")):        # "Undo" under a fact that was noted at once
            todo, self._undo = self._undo, []
            for undo in reversed(todo):
                await undo()
            self.ask = {"state": "undone", "kind": kind, "answer": "", "name": ""}
            self._write_naming()
            return
        if state == "done" and self._undo:          # the second tap takes it back
            todo, self._undo = self._undo, []
            for undo in reversed(todo):
                await undo()
            self.ask = {"state": "undone", "kind": kind, "answer": "", "name": ""}
            await self.async_appliances_changed()
            self._write_naming()
            return
        if state != "proposal":
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if kind == "changes":
            items = self.ask["items"]
            if not all(changes.possible(self, i) for i in items):
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
            done = [await changes.apply(self, i) for i in items]
            self._undo = self._undo + [u for u in done if u]            # what was noted at once is taken back with it
            await self.async_appliances_changed()
            self.ask = {"state": "done", "kind": kind, "answer": "", "name": "", "items": items}
            self.ask_text = ""
            self._write_naming()
            return
        if kind == "fix":
            await self.async_fix_confirm()
        elif kind == "tell":
            await self.async_tell_confirm()
        elif kind == "name":
            if self.unknown_event(self.naming.get("cycle_id")) is None:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
            self.naming["name"] = self.ask["name"]
            known = self.appliances().get(self.ask["name"])
            if known:
                self.naming["category"] = known
            if (self.naming.get("type") or "other") == "other":
                self.naming["type"] = guess_type(self.ask["name"])
            await self.async_label_picked("chat")
            kept = [await changes.apply(self, i) for i in self.ask.get("items") or []]      # facts that came with it
            self._undo = self._undo + [u for u in kept if u]
        self.ask = {"state": "done", "kind": kind, "answer": "", "name": ""}
        self.ask_text = ""
        self._write_naming()

    async def async_explain_ai(self) -> None:
        """Explain in plain words why learning offers what it offers for the picked event. Read only: the
        sentence is built from the same facts the learning used and changes nothing."""
        cid = self.naming.get("cycle_id")
        ev = self.unknown_event(cid)
        if not self.ai_ask_on or ev is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if self.ai_state == "asking":
            return
        self.ai_state = "asking"
        self._write_naming()
        facts = await self._async_facts(ev)
        facts["offered_names"] = list(ev.get("choices") or [])
        text = await async_explain(self.hass, self._quick(), facts)
        if not text:
            self.ai_state = "failed"
            self._write_naming()
            return
        self.ai_answers.setdefault(cid, {"names": [], "note": ""})["explain"] = text
        self.ai_state = "idle"
        self._write_naming()

    @callback
    def async_set_naming(self, **changes) -> None:
        self.naming = {**self.naming, **changes}
        self._write_naming()

    @callback
    def async_edit(self, **changes) -> None:
        """The appliance picked for renaming or removing, and its new name."""
        self.editing.update(changes)
        if self.editing.get("name") not in self.appliances():
            self.editing["name"] = None
        if self._edit_timer:
            self._edit_timer()
            self._edit_timer = None
        if self.editing.get("name"):
            # the choice is shared by every phone and computer, so it closes by itself
            @callback       # in the event loop: it writes entity states
            def _close(_now) -> None:
                self._edit_timer = None
                self.editing = self._blank_edit()
                self._write_naming()
            self._edit_timer = async_call_later(self.hass, EDIT_OPEN_S, _close)
        self._write_naming()

    async def async_edit_apply(self, action: str) -> None:
        name = self.editing.get("name")
        if not name:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if action == "rename":
            new = (self.editing.get("new") or "").strip() or name
            kind, make, model = self.editing.get("type"), self.editing.get("make"), self.editing.get("model")
            if new != name:
                await self.async_rename(name, new)
            await self.async_save_details(new, make, model, old=name, kind=kind)
            group = category_of_type(kind)
            if group != "other" and group != self.appliances().get(new) and self.source(new) == "named":
                await self.hass.async_add_executor_job(self._set_category, new, group)
                await self.async_appliances_changed()
        elif action == "forget":
            await self.async_forget(name)
        else:
            await self.async_confirm(name)
        self.editing = self._blank_edit()
        self._write_naming()

    @staticmethod
    def _blank_naming() -> dict:
        return {"cycle_id": None, "name": "", "category": "other", "make": "", "model": "", "type": "other",
                "mixing": False, "together": [], "group": False, "group_ids": []}

    @staticmethod
    def _blank_edit() -> dict:
        return {"name": None, "new": "", "make": "", "model": "", "type": "other"}

    def _set_category(self, name: str, group: str) -> None:
        self.store.set_category(name, group)
        self.store.rebuild_personal()
        self.store.teaching_note("category", name, group)
        self.engine.refresh_personal()

    def details_of(self, name: str) -> dict:
        """Make, model and type of any appliance (named, measured, recognised or seen in its own
        temperature): what the user typed in the fields, else what the catalogue knows from a
        description of the same kind of appliance or from the household answers. Empty when none."""
        from .nilm.signatures import find_model
        described = appliance_list.described(self.entry.options)

        def read(item: dict) -> dict:
            make = (item.get("brand") or "").strip()
            model = (item.get("model") or "").strip()
            kind = (item.get("type") or "").strip()
            kind = None if kind in ("", "other") else kind
            if not (make and model):
                known = describe.understand(item.get("name") or "", describe.text_of(item), item.get("ai"))["model"]
                if known and make in ("", known["brand"]):
                    make, model = known["brand"], model or known["model"]
                    kind = kind or KIND_TYPE.get(known.get("kind"))
            return {"make": make, "model": model, "type": kind}

        told_type = None
        for item in described:                      # under this very name
            if item.get("name") == name:
                got = read(item)
                if got["make"] or got["model"]:
                    return got
                told_type = told_type or got["type"]
        want = guess_type(name)
        others = [a for a in self.appliances() if a != name]
        if want != "other" and not any(guess_type(a) == want for a in others):
            # described under another name, but the same kind of appliance, and the only one of its kind
            # (with two fridges nothing is borrowed: it would be a guess about the wrong one)
            for item in described:
                if item.get("name") in others:
                    continue
                got = read(item)
                if (got["type"] or guess_type(item.get("name") or "")) == want and (got["make"] or got["model"]):
                    return {**got, "type": got["type"] or want}
            kind = TYPE_KIND.get(want)
            typed = appliance_list.model_texts(self.entry.options).get(kind, "") if kind else ""
            if typed:
                known = find_model(kind, typed)
                if known:
                    return {"make": known["brand"], "model": known["model"], "type": want}
                return {"make": "", "model": typed, "type": told_type or want}
        return {"make": "", "model": "", "type": told_type}

    @callback
    def async_pick_edit(self, name: str | None) -> None:
        """Pick an appliance to change: its name, make, model and type are filled in."""
        if name and name in self.appliances():
            got = self.details_of(name)
            got["type"] = got["type"] or guess_type(name)
            self.async_edit(name=name, new=name, named_how=None, **got)
        else:
            self.editing.pop("named_how", None)
            self.async_edit(name=None, new="", make="", model="", type="other")

    async def async_save_details(self, name: str, make: str, model: str, old: str | None = None,
                                 kind: str | None = None) -> None:
        """Keep make, model and type of an appliance with the user's own descriptions. No reload: only
        what the learning reads is refreshed."""
        make, model = (make or "").strip(), (model or "").strip()
        kind = (kind or "").strip()
        kind = "" if kind == "other" else kind
        items = appliance_list.items(self.entry.options)
        item = next((d for d in items if not d.get("household") and d.get("name") in (name, old or name)), None)
        if item is None:
            if not (make or model or kind):
                return
            item = {"type": "other", "name": name, "brand": "", "model": "", "description": "", "count": 1}
            items.append(item)
        item["name"] = name
        item["brand"] = make
        item["model"] = model[len(make):].strip() if make and model.lower().startswith(make.lower()) else model
        item["type"] = kind or "other"
        if not (item["brand"] or item["model"] or kind or item["description"]):
            items.remove(item)
        from .learning import async_save_quietly
        async_save_quietly(self.hass, self.entry, {appliance_list.APPLIANCES: items})     # no reload
        await self.hass.async_add_executor_job(
            describe.apply, self.engine.library, [i for i in items if not i.get("household")])
        for ent in self.listeners:
            ent.async_write_ha_state()

    @callback
    def _write_naming(self) -> None:
        for ent in self.listeners:
            if getattr(ent, "is_naming", False):
                ent.async_write_ha_state()

    async def _group_targets(self) -> list[int]:
        """The events an answer applies to: the whole group when a group is picked (exactly the events it had when
        it was picked, those still unnamed), else just the picked event. An empty list when nothing is picked."""
        cid = self.naming.get("cycle_id")
        if cid is None:
            return []
        ids = list(self.naming.get("group_ids") or []) if self.naming.get("group") else [cid]
        return await self.hass.async_add_executor_job(self.store.still_new, ids)

    @callback
    def _set_result(self, kind: str, done: int, asked: int) -> None:
        """What the last answer did, for the dashboard to say in words ("Named 13 events")."""
        self.last_result = {"kind": kind, "n": done, "of": asked, "at": _now()}
        if kind == "name" and self.last_teaching:        # what was saved, for which times, because of what: said in words beside the Undo
            self.last_result["teach"] = dict(self.last_teaching)

    async def async_label_picked(self, source: str = "tap") -> str:
        """Name the picked event, or every event of the picked group, with the name and category on the dashboard."""
        cid, name = self.naming.get("cycle_id"), (self.naming.get("name") or "").strip()
        if cid is None or self.unknown_event(cid) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if self.naming.get("mixing") or name in self.mixed_names():
            return await self._label_together(cid, name)
        if not name:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="enter_name")
        kind = self.naming.get("type") or "other"
        category = self.naming.get("category") or "other"
        if (group := category_of_type(kind)) != "other":
            category = group                    # the type, when given, decides the group (the icon)
        if category == "other":
            category = guess_category(name)
        make, model = self.naming.get("make") or "", self.naming.get("model") or ""
        await self.hass.async_add_executor_job(self.store.allow, name)
        ids = await self._group_targets()
        asked = len(self.naming.get("group_ids") or [cid])
        await self.hass.async_add_executor_job(self._label_ids, ids or [cid], cid, name, category, source)
        self._undo_event = {"kind": "name", "cid": cid, "ids": ids or [cid], "name": name, "at": _now()}
        self._set_result("name", len(ids or [cid]), asked)
        if make or model or kind != "other":
            await self.async_save_details(name, make, model, kind=kind)
        self.naming = self._blank_naming()
        await self.async_appliances_changed()
        self.async_auto_pick()
        return name

    # --- an event that is more than one appliance ------------------------------
    def mixed_names(self) -> set[str]:
        """Names of things that run together (their own signature, so the same mix is known next time)."""
        return {sig.name for sig in self.engine.library.sigs if sig.source == "personal" and sig.category == MIXED}

    def parts_of(self, label: str) -> list[str]:
        """The appliances a label stands for: itself, or each appliance of a mix."""
        return label.split(MIX_JOIN) if label in self.mixed_names() else [label]

    @callback
    def async_toggle_together(self) -> None:
        """The event is more than one appliance: the offered names are picked (several) instead of naming it."""
        if self.unknown_event(self.naming.get("cycle_id")) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        self.naming["mixing"] = not self.naming.get("mixing")
        self.naming["together"] = []
        self._write_naming()

    async def _label_together(self, cid: int, typed: str) -> str:
        """Name the event as a mix of the picked appliances. Its energy is shared between them from then on, and
        the mix is learnt as a signature of its own, so the same mix is known again (it teaches no single appliance)."""
        names = list(self.naming.get("together") or [])
        if typed and typed not in names and typed not in self.mixed_names():
            names.append(typed)
        if typed in self.mixed_names():
            names = typed.split(MIX_JOIN)
        names = sorted({n.strip() for n in names if n and n.strip()})
        if len(names) < 2:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_more")
        mix = MIX_JOIN.join(names)
        ids = await self._group_targets()
        asked = len(self.naming.get("group_ids") or [cid])
        await self.hass.async_add_executor_job(self._label_ids, ids or [cid], cid, mix, MIXED, "tap")
        self._set_result("name", len(ids or [cid]), asked)
        self.naming = self._blank_naming()
        await self.async_appliances_changed()
        self.async_auto_pick()
        return mix

    async def async_choose(self, index: int) -> str:
        """One tap: name the picked event with one of the offered names."""
        ev = self.unknown_event(self.naming.get("cycle_id"))
        choices = (ev or {}).get("choices") or []
        if ev is None or index >= len(choices):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if self.naming.get("mixing"):                      # picking the parts of a mix: a tap adds or removes one
            picked = list(self.naming.get("together") or [])
            picked.remove(choices[index]) if choices[index] in picked else picked.append(choices[index])
            self.naming["together"] = picked
            self._write_naming()
            return choices[index]
        self.naming["name"] = choices[index]
        known = self.appliances().get(choices[index])
        if known:
            self.naming["category"] = known
        if (self.naming.get("type") or "other") == "other":
            self.naming["type"] = guess_type(choices[index])
        return await self.async_label_picked()

    def _plausible(self, cyc, alternatives: list[dict]) -> list[dict]:
        """The guesses that can be true: with the chargers measured and none charging, no guess is a charger
        (the Wallbox's own sensor already says so)."""
        from .nilm.categories import guess_category
        chargers = [m for m in self.meters.meters.values() if m.role == "charger"]
        if not chargers or self.meters.charger_busy(cyc.start) or any(self.meters.running(m) for m in chargers):
            return alternatives
        return [a for a in alternatives if guess_category(a["name"] or "") != "ev"]

    def _is_duplicate(self) -> bool:
        """This meter measures the same connection as the main meter: it adds no events and follows no devices."""
        from .learning import ROLE_DUPLICATE
        data = getattr(self.entry, "runtime_data", None)
        return getattr(data, "role", None) == ROLE_DUPLICATE

    def _note_pulse(self, label: str, cycle) -> None:
        """Remember what a recognised appliance drew on each phase, to tell its fragments from something new."""
        log = self._pulses.setdefault(label, [])
        log.append((_now(), [abs(x) for x in cycle.dp]))
        del log[:-PULSE_LOG]

    def _fragment_of_running(self, cycle) -> bool:
        """A one- or two-reading event that is only part of a pulse of an appliance that is running in pulses now:
        on every phase at most what that appliance draws there, and only on phases it uses."""
        now = _now()
        mine = [abs(x) for x in cycle.dp]
        for log in self._pulses.values():
            recent = [w for t, w in log if now - t <= PULSE_WINDOW_S]
            if len(recent) < 2:
                continue
            peak = [max(w[i] for w in recent) for i in range(3)]
            top = max(peak)
            if top <= 0:
                continue
            uses = {i for i in range(3) if peak[i] >= ACTIVE_SHARE * top}
            if all(mine[i] <= peak[i] * PHASE_SLACK for i in range(3)) and \
                    {i for i in range(3) if mine[i] > 0} <= uses:
                return True
        return False

    @staticmethod
    def _lone_surge(cycle) -> bool:
        """A one-reading, one-phase event of modest power with clear reactive power: a motor starting."""
        return cycle.n_phases == 1 and cycle.total_w <= SURGE_MAX_W and cycle.q_ratio >= SURGE_Q_RATIO

    def _like_watched(self, payload: dict, cycle) -> bool:
        """Whether this event is of a kind the user keeps watching without knowing what it is."""
        if cycle is None:
            return False
        one = {"start": cycle.start, "end": cycle.end, "power_w": payload["power_w"], "phases": payload["phases"],
               "lines": payload.get("lines", ""), "changing": cycle.changing}
        for e in self.stats.get("unknown_events") or []:
            if not e.get("watching"):
                continue
            pat = None if cycle.changing or e.get("changing") else self._patterns.get(e.get("group", e["id"]))
            if pat:             # a steady event is alike when it would be in the same pattern: same phases, about that power
                s = pat["summary"]
                if s["lines"] == one["lines"] and abs(one["power_w"] - s["power_typ"]) <= runs_mod.POWER_TOL * s["power_typ"]:
                    return True
            elif groups_mod.similar(one, e):
                return True
        return False

    def _announce_unknown(self, payload: dict, cycle=None) -> bool:
        """Whether an unknown event is worth a message: not a small load, not a fragment of something known or a
        lone motor start, not the same kind of load again within a few hours, and never a flood. The event stays
        in the list to be named; only the announcement is held back."""
        if payload["power_w"] < LIST_MIN_W:
            return False
        if cycle is not None and cycle.end is not None and (cycle.duration or 0) <= SHORT_EVENT_S and (
                self._fragment_of_running(cycle) or self._lone_surge(cycle)):
            return False
        if self._like_watched(payload, cycle):
            return False        # the user does not know what it is: asked again in Teach when there is more to go on
        now = _now()
        self._told = [t for t in self._told if now - t[0] < NOTIFY_SAME_H * 3600]
        w = payload["power_w"]
        if any(t[1] == payload["phases"] and abs(t[2] - w) <= 0.2 * max(t[2], w) for t in self._told):
            return False
        if sum(1 for t in self._told if now - t[0] < 3600) >= NOTIFY_MAX_H:
            return False
        self._told.append((now, payload["phases"], w))
        return True

    async def async_ignore_picked(self) -> None:
        cid = self.naming.get("cycle_id")
        if cid is None or self.unknown_event(cid) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        ids = await self._group_targets() or [cid]
        asked = len(self.naming.get("group_ids") or [cid])
        for one in ids:
            await self.hass.async_add_executor_job(self.store.ignore, one)
        self._undo_event = {"kind": "ignore", "cid": cid, "ids": ids, "at": _now()}
        self._set_result("ignore", len(ids), asked)
        self.naming = self._blank_naming()
        await self.hass.async_add_executor_job(self.refresh_stats)
        self.async_auto_pick()
        for ent in self.listeners:
            ent.async_write_ha_state()

    @property
    def undo_kind(self) -> str | None:
        """"name", "ignore" or "watch" while the last naming or ignoring can be taken back (for ten minutes), else None."""
        last = self._undo_event
        return last["kind"] if last and _now() - last.get("at", 0.0) < UNDO_S else None

    async def async_undo_last(self) -> str | None:
        """Take back the last naming or ignoring of an event: it is unknown again and picked again. A naming also
        takes its example out of the learning (the signatures are learnt again from the events still named), so
        nothing of it is left. Returns what was taken back, None when there was nothing to take back."""
        last, self._undo_event = (self._undo_event if self.undo_kind else None), None
        if not last:
            return None
        ids = last.get("ids") or [last["cid"]]
        if last["kind"] == "watch":
            await self.hass.async_add_executor_job(self.store.unwatch, ids)
            back = await self.hass.async_add_executor_job(self.store.still_new, ids)
        else:
            status = "labelled" if last["kind"] == "name" else "ignored"
            back = [i for i in ids if await self.hass.async_add_executor_job(self.store.reopen, i, status)]
        if not back:
            return None                     # the events were changed in the meantime (named again, or removed)
        if last["kind"] == "name":
            await self.hass.async_add_executor_job(self.store.rebuild_personal)
            self.engine.refresh_personal()
            await self.async_appliances_changed()
        await self.hass.async_add_executor_job(self.refresh_stats)
        self._skipped.difference_update(ids)
        self.async_pick(last["cid"] if last["cid"] in back else back[0], group=len(back) > 1)
        self._set_result("undo", len(back), len(ids))
        for ent in self.listeners:
            ent.async_write_ha_state()
        return last["kind"]

    # --- data in ---------------------------------------------------------
    def _integrate(self, now: float, p: list[float]) -> None:
        """Add up the power drawn today, for a meter without an energy counter."""
        day = dt_util.now().date().isoformat()
        if day != self._live_day:
            if self._live_day is not None:
                self._live_before = 0.0
                self._live_kwh = 0.0
                counter = to_kwh(self.hass.states.get(self.meter.energy)) if self.meter.energy else None
                self._counter_midnight = counter        # a new day starts from the counter's reading now
            self._live_day = day
            self._live_ts = None
        if self._live_ts is not None and 0 < now - self._live_ts <= 120:
            self._live_kwh += max(0.0, sum(p)) * (now - self._live_ts) / 3_600_000.0
        self._live_ts = now

    def meter_status(self) -> dict:
        """The house meter as the learning sees it (for the status sensor and the problem report)."""
        src = self.live
        return {"phases": self.meter.phases, "export": bool(self.meter.export), "reactive": bool(self.meter.reactive),
                "total_power": bool(self.meter.total), "energy_counter": bool(self.meter.energy),
                "price": bool(self.meter.price),
                "samples": src.samples if src else 0, "skipped": src.skipped if src else 0}

    def meter_today(self) -> float | None:
        """kWh imported today: the meter's energy counter since midnight, else its power added up."""
        if self.meter.energy:
            now = to_kwh(self.hass.states.get(self.meter.energy))
            if now is not None and self._counter_midnight is None and self._today_read:
                self._counter_midnight = now        # no statistics for midnight: counted from now on
            if now is not None and self._counter_midnight is not None and now >= self._counter_midnight:
                return now - self._counter_midnight
        if self._live_day == dt_util.now().date().isoformat() and (self._live_kwh or self._live_before):
            return self._live_before + self._live_kwh
        return None

    def _watch_fuse(self, now: float, p: list[float]) -> None:
        """Memory only: a phase that stays close to the main fuse gets a repair and, when a phone is chosen, a message."""
        fuse = self.meter.fuse
        state = self.hass.states.get(fuse) if fuse else None
        try:
            amps = float(state.state) if state is not None else None
        except (TypeError, ValueError):
            amps = None
        issue_id = f"fuse_near_{self.entry.entry_id}"
        hit = self._fuse.update(now, list(p), amps)
        if hit is not None:
            ph = {k: str(v) for k, v in hit.items()}
            ir.async_create_issue(self.hass, DOMAIN, issue_id, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                                  translation_key="fuse_near", translation_placeholders=ph)
            from .questions import async_warn_phone
            async_warn_phone(self.hass, self, ph, "fuse_near")
        elif not self._fuse.active and self._fuse_issue:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        self._fuse_issue = self._fuse.active

    def _watch_just_on(self, now: float) -> None:
        """Memory only (the learning's open steps): a clearly new load that has been on for a minute gets one question on the phone."""
        from .questions import LOAD_ASK, async_ask_load, phone_service
        if not (self.entry.options.get(LOAD_ASK) and phone_service(self.entry.options)):
            return
        if not self._just_loaded:
            self._just_loaded = True
            self.hass.async_create_task(self._async_just_load())
            return
        from .questions import _quiet
        estimates = self.active_estimates()
        watched = sum(1 for e in self.stats.get("unknown_events") or [] if e.get("watching"))
        load = self._just.check(now, statement.running_loads(estimates, now), quiet=_quiet(self.hass), watched=watched)
        if load is None:
            return
        names = justnow.best_names(self.engine.library, estimates, load)
        if not names:
            return
        async_ask_load(self.hass, self, load, names)
        self.hass.async_create_task(self._async_just_save())

    async def _async_just_load(self) -> None:
        kept = await self.hass.async_add_executor_job(self.store.note, "just_on")
        if kept and isinstance(kept.get("sent"), list):
            self._just.sent = [list(x) for x in kept["sent"] if isinstance(x, (list, tuple)) and len(x) == 2] + self._just.sent

    async def _async_just_save(self) -> None:
        await self.hass.async_add_executor_job(self.store.set_note, "just_on", {"sent": self._just.dump()})

    async def async_feed(self, p: list[float], q: list[float] | None = None) -> None:
        """One reading of the house meter: net power per phase in W (L1, L2, L3), reactive the same or None."""
        now = _now()
        self._integrate(now, p)
        self._watch_fuse(now, p)
        self._watch_just_on(now)
        results = await self.hass.async_add_executor_job(self._feed, now, p, q)
        if self._statement_named:
            self._statement_named = False
            await self.async_appliances_changed()
        if self._pending:
            await self._async_expire_statements()
        for res in results:
            payload = {
                "entry_id": self.entry.entry_id,       # which meter's learning (the key the actions take)
                "cycle_id": res.cycle_id,
                "power_w": round(res.cycle.total_w),
                "duration_s": round(res.cycle.duration or 0),
                "phases": res.cycle.n_phases,
                "lines": self.lines_of(res.cycle.dp),
                "label": res.label,
                "score": round(res.score, 2),
                "alternatives": self._plausible(res.cycle, [{"name": s.name, "score": round(v, 2)}
                                                            for s, v in res.alternatives]),
            }
            if res.status == "masked":
                continue
            if res.source == "context":
                payload["suggestion"] = res.label
            if res.label and res.status in ("auto", "labelled"):
                self._note_pulse(res.label, res.cycle)
                self.seen[res.label] = {"start": res.cycle.start, "end": res.cycle.end or _now(),
                                        "power_w": round(res.cycle.total_w)}
            self.last = payload
            known = res.status in ("auto", "labelled")
            if getattr(res, "varied", False):   # listed in Teach as "changing power": never a question on the phone
                continue
            if not self._is_duplicate() and (known or self._announce_unknown(payload, res.cycle)):
                self.hass.bus.async_fire(EVENT_DETECTED if known else EVENT_UNKNOWN, payload)
                if not known:
                    from .questions import async_ask_name
                    async_ask_name(self.hass, self, payload)
        if results or self._energy_day != dt_util.now().date().isoformat():
            await self.hass.async_add_executor_job(self.refresh_energy)
        if results or _now() - self._stats_at > 60:
            await self.hass.async_add_executor_job(self.refresh_stats)
            self.async_auto_pick()
            if self.on_new_appliance:
                self.on_new_appliance()      # measured and recognised appliances get their entity
            if not results:
                for ent in self.listeners:
                    if getattr(ent, "is_status", False):
                        ent.async_write_ha_state()
        if results:
            for ent in self.listeners:
                ent.async_write_ha_state()

    # --- learning from recorded history ------------------------------------
    def _power_ids(self) -> list[str]:
        """The total power of the house: its own sensor, else the phases added up."""
        return [self.meter.total] if self.meter.total else list(self.meter.power)

    def _power_rows(self, got: dict | None, key: str) -> list[tuple[float, float]]:
        """Statistics rows of the total power (W): (start, value), the phases added up when needed."""
        ids = self._power_ids()
        sums: dict[float, list[float]] = {}
        for eid in ids:
            state = self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            scale = 1000.0 if unit == "kw" else 1.0
            for r in (got or {}).get(eid, []):
                if r.get(key) is not None:
                    sums.setdefault(float(r["start"]), []).append(float(r[key]) * scale)
        return sorted((t, sum(v)) for t, v in sums.items() if len(v) == len(ids))

    async def _async_states(self, start: datetime, end: datetime, entity_ids: list[str]):
        from homeassistant.components.recorder import get_instance, history

        return await get_instance(self.hass).async_add_executor_job(partial(
            history.get_significant_states, self.hass, start, end, entity_ids,
            include_start_time_state=True, significant_changes_only=False,
            minimal_response=True, no_attributes=True))

    async def async_seed_price(self) -> None:
        """Today's prices from the entity's own price slots and from the recorder: a run from before this start is then
        priced at the price of its time (the recorder may not record the price entity)."""
        eid = self.meter.price
        if not eid:
            return
        self.price.seed_slots()         # the price slots the entity lists itself: no recorder needed
        if "recorder" not in self.hass.config.components:
            return
        start = dt_util.start_of_local_day() - timedelta(hours=1)
        try:
            states = await self._async_states(start, dt_util.utcnow(), [eid])
        except Exception as err:  # noqa: BLE001 - the recorder may be busy or purged; the price now is the fallback
            _LOGGER.debug("No price history for today's cost: %s", err)
            return
        factor = self.price.factor()
        points = []
        for ts, state in self._points(states.get(eid)):
            value = to_float(state)
            if value is not None:
                points.append((ts, value * factor))
        self.price.seed(points)

    async def _async_seed_and_reprice(self) -> None:
        """Read the prices of earlier today, then work today's cost out again: setup worked it out first, before the
        prices of earlier today were known, and it is only worked out again when a cycle ends."""
        before = len(self.price.known) if self.price else 0
        await self.async_seed_price()
        await self.async_seed_idle()
        await self.async_find_small_cycles()
        again = bool(self.price) and len(self.price.known) != before
        if again:
            await self.hass.async_add_executor_job(self.refresh_energy)
        if self.price:
            known = self.price.known
            _LOGGER.info("Prices of earlier today: %s known (%s before), first %s, last %s, cost worked out again: %s",
                         len(known), before, int(known[0][0]) if known else None, int(known[-1][0]) if known else None,
                         again)

    async def async_recalculate_costs(self, start_date, end_date, prices: list | None, dry_run: bool,
                                      restore: str | None) -> dict:
        """Work the stored costs of whole past days out again from known prices (the action `recalculate_costs`).

        Only costs change, never kWh, names or events. Cycle-based appliances are priced from their stored cycles,
        measured devices from their counters by the hour, cars from their charging sessions, anything else at the
        day's mean price; each is scaled to the kWh stored. The rows are copied to a backup first and everything is
        written in one transaction; `restore` puts a backup back."""
        from . import recalc

        if restore:
            n = await self.hass.async_add_executor_job(self.store.restore_costs, restore)
            if not n:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_such_backup")
            await self._async_refresh_periods()
            return {"restored_rows": n, "stamp": restore,
                    "backups": await self.hass.async_add_executor_job(self.store.cost_backups)}
        today = dt_util.now().date()
        if start_date is None or end_date is None or end_date < start_date or (end_date - start_date).days >= 31:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="bad_dates")
        currency = self._currency_now()
        days = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]
        first, last = recalc.day_bounds(days[0])[0], recalc.day_bounds(days[-1])[1] + 86400.0
        source = "given"
        if prices:
            slots = [(float(t) / 1000.0, float(p)) for t, p in prices]
        else:
            slots, source = await self._async_price_stats(first, last), "price statistics of the meter's price"
        plist = recalc.PriceList(slots)
        counters, weights = await self._async_recalc_inputs(first, last)
        aliases = self._alias
        mixed = self.mixed_names()
        taken = self._charge_taken()
        spans = await self.hass.async_add_executor_job(self.store.cycle_spans, first)

        def work() -> dict:
            out, usage, charges, cur = [], [], [], {}
            for day in days:
                iso = day.isoformat()
                start, end = recalc.day_bounds(day)
                if day >= today:
                    out.append({"day": iso, "status": "skipped", "reason": "today is worked out live"})
                    continue
                rows = self.store.usage_day_rows(iso)
                if not rows:
                    out.append({"day": iso, "status": "skipped", "reason": "no stored rows"})
                    continue
                cyc: dict[str, list[tuple[float, float, float]]] = {}
                for whole, b, e, wh in spans:
                    if start <= b < end:
                        parts = whole.split(MIX_JOIN) if whole in mixed else [whole]
                        for label in parts:
                            cyc.setdefault(aliases.get(label, label), []).append((b, e, wh / len(parts)))
                stored = self.store.charges_between(start, end)
                cars: dict[str, list[dict]] = {}
                for r in stored:
                    got = self._charge_label(r, taken)
                    if got is not None:
                        cars.setdefault(got[0], []).append(r)
                hourly = {n: {h: k for h, k in per.items() if start <= h < end} for n, per in counters.items()}
                try:
                    res = recalc.recalc_day(day, rows, plist, cycles=cyc, car_sessions=cars, counters=hourly,
                                            weights={h: w for h, w in weights.items() if start <= h < end},
                                            charges=stored)
                except recalc.MissingPrices:
                    out.append({"day": iso, "status": "skipped", "reason": "the prices do not cover the day"})
                    continue
                res["status"] = "done"
                out.append(res)
                usage += [(iso, r["name"], r["new_cost"]) for r in res["rows"]]
                charges += [(c["charger"], c["start"], c["new_cost"]) for c in res["charges"]]
                cur[iso] = currency
            return {"days": out, "usage": usage, "charges": charges, "cur": cur}

        done = await self.hass.async_add_executor_job(work)
        stamp = None
        if not dry_run and (done["usage"] or done["charges"]):
            stamp = dt_util.now().isoformat(timespec="seconds")
            have = set(await self.hass.async_add_executor_job(self.store.cost_backups))
            while stamp in have:
                stamp += "+"
            await self.hass.async_add_executor_job(
                self.store.apply_costs, stamp, done["usage"], done["charges"], done["cur"])
            await self._async_refresh_periods()
        return {"dry_run": dry_run, "currency": currency, "prices": source, "stamp": stamp,
                "days": done["days"], "backups": await self.hass.async_add_executor_job(self.store.cost_backups)}

    async def _async_refresh_periods(self) -> None:
        def periods() -> None:
            self.history = self.periods()
        await self.hass.async_add_executor_job(periods)
        for ent in self.listeners:
            ent.async_write_ha_state()

    async def _async_price_stats(self, first: float, last: float) -> list[tuple[float, float]]:
        """The meter's price per kWh by the hour from the statistics, in the present currency (none: no recorder)."""
        eid = self.meter.price
        if not eid or "recorder" not in self.hass.config.components:
            return []
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        got = await get_instance(self.hass).async_add_executor_job(partial(
            statistics_during_period, self.hass, dt_util.utc_from_timestamp(first), dt_util.utc_from_timestamp(last),
            {eid}, "hour", None, {"mean"}))
        factor = self.price.factor() / 100.0
        return [(float(r["start"]), r["mean"] * factor) for r in (got or {}).get(eid, []) if r.get("mean") is not None]

    async def _async_recalc_inputs(self, first: float, last: float) -> tuple[dict, dict]:
        """The measured devices' energy by the hour and the home's by the hour, for the days worked out again."""
        counters: dict[str, dict[float, float]] = {}
        weights: dict[float, float] = {}
        if "recorder" not in self.hass.config.components:
            return counters, weights
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        job = get_instance(self.hass).async_add_executor_job
        begin, finish = dt_util.utc_from_timestamp(first), dt_util.utc_from_timestamp(last)
        names = {c: m.name for eid, c in self._counters.items()
                 if (m := self.meters.meters.get(eid)) is not None and m.name in self.metered_appliances()}
        try:
            if names:
                got = await job(partial(statistics_during_period, self.hass, begin, finish, set(names), "hour", None,
                                        {"change"}))
                for cid, name in names.items():
                    state = self.hass.states.get(cid)
                    wh = str((state.attributes.get("unit_of_measurement") if state else None) or "kWh").lower() == "wh"
                    for r in (got or {}).get(cid, []):
                        if r.get("change") is not None:
                            counters.setdefault(name, {})[float(r["start"])] = max(0.0, r["change"] / (1000.0 if wh else 1.0))
            ids = set(self._power_ids())
            if ids:
                got = await job(partial(statistics_during_period, self.hass, begin, finish, ids, "hour", None, {"mean"}))
                weights = {t: max(0.0, w) / 1000.0 for t, w in self._power_rows(got, "mean")}
        except Exception as err:  # noqa: BLE001 - the by-hour figures are a help; the day's mean price is the fallback
            _LOGGER.debug("No hourly figures for the costs: %s", err)
        return counters, weights

    async def _async_check_heaters(self) -> None:
        """Once: the events named as the user's own three-phase heater by earlier versions, which also took one phase of it,
        another power and a car charging at the same power for the heater, lose the name when they cannot be it."""
        def look():
            named = self.store.auto_labels(0.0)
            out = []
            for sig in self.engine.library.sigs:
                if sig.source != "personal" or not sig.elements or sig.changing or not even_split(sig.split) \
                        or self.engine.library.blind or any(sig.name == s.name for s, *_ in out):
                    continue
                kind = guess_category(sig.name)
                names = {sig.name, *(n for n in named if kind in SINGLE and guess_category(n) == kind)}
                out.append((sig, *self.engine.misnamed(sig, names)))
            return out
        job = self.hass.async_add_executor_job
        for sig, wrong, right in await job(look):
            wrong = [*wrong, *await self._async_charging_alone(right)]
            rows = [(cid, cyc, name, dt_util.as_local(dt_util.utc_from_timestamp(cyc.start)).date().isoformat())
                    for cid, cyc, name in wrong]
            if rows:
                n = await job(self.store.take_back, rows, sig.name, _now() - ASK_BACK_S)
                _LOGGER.info("%s events could not be %s and lost the name", n, sig.name)
        await job(self.store.set_note, NOTE_HEATERS, True)

    async def _async_check_long(self) -> None:
        """Once: the long steady events of earlier versions that the meter's own statistics say were never one load (the
        start of one pulse joined to the end of a much later one) are taken out, with their energy. Events the user named,
        measured devices and events without statistics are left alone."""
        phases = list(self.meter.power)
        if "recorder" not in self.hass.config.components or not phases:
            return
        job = self.hass.async_add_executor_job
        wrong: dict[str, list] = {}
        for cid, cyc, name in await job(self.store.long_steady, LONG_MIN_S):
            fine = await self._async_figures(cyc.start, cyc.end, set(phases), "5minute")
            hours = await self._async_figures(cyc.start, cyc.end, set(phases), "hour")
            if never_one_load(cyc, [fine.get(e) or [] for e in phases], [hours.get(e) or [] for e in phases]):
                day = dt_util.as_local(dt_util.utc_from_timestamp(cyc.start)).date().isoformat()
                wrong.setdefault(name or "", []).append((cid, cyc, name, day))
        for name, rows in wrong.items():
            await job(self.store.take_back, rows, name, float("inf"))
            _LOGGER.info("%s long events (%s) were never one load and are left out", len(rows), name or "unnamed")
        await job(self.store.set_note, NOTE_LONG, True)

    async def _async_device_kwh(self, name: str, start: float, end: float) -> float | None:
        """What a measured device itself drew in a time (its own power statistics by the hour), or None when they do not
        cover it. A car and its charger are one load: the one with figures counts."""
        eids = {e for e, m in self.meters.meters.items() if m.name == name}
        eids |= {o for e in set(eids) for o in self.meters.meters if self.meters.is_twin(e, o)}
        best = None
        for eid in sorted(eids):
            rows = (await self._async_figures(start, end, {eid}, "hour")).get(eid) or []
            covered = sum(max(0.0, min(end, r["start"] + 3600) - max(start, r["start"])) for r in rows)
            if covered < METERED_COVER * (end - start):
                continue
            kwh = sum(r["mean"] * max(0.0, min(end, r["start"] + 3600) - max(start, r["start"])) for r in rows) / 3.6e6
            best = kwh if best is None else max(best, kwh)
        return best

    async def _async_check_metered(self) -> None:
        """Once: the long events named after a measured device that claim far more than the device itself drew in that time
        (a step that matched its start, joined to a much later one) lose the name."""
        job = self.hass.async_add_executor_job
        wrong: list[int] = []
        for cid, cyc, name in await job(self.store.long_metered, LONG_MIN_S):
            own = await self._async_device_kwh(name, cyc.start, cyc.end)
            if own is not None and metered_overclaim(cyc.total_w * cyc.duration / 3.6e6, own):
                wrong.append(cid)
        if wrong:
            await job(self.store.unname_metered, wrong)
            _LOGGER.info("%s long events were not made by the device they were named after and are left out", len(wrong))
        await job(self.store.set_note, NOTE_LONG_METERED, True)

    async def _async_check_steps(self) -> None:
        """Once (this version of the rule): unnamed events that a measured device's own 5-minute figures explain (nilm.retro, strong
        evidence only) are named after it, each device as one teaching ("recognised automatically") that can be taken back.
        First the names the earlier version of the pass gave that this rule would not give are taken back, and only those."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period


        job = self.hass.async_add_executor_job
        since = dt_util.utcnow() - timedelta(days=12)
        ids = {eid: m for eid, m in self.meters.meters.items() if not m.mirror}
        got = await get_instance(self.hass).async_add_executor_job(partial(
            statistics_during_period, self.hass, since, None, set(ids), "5minute", None, {"mean"}))
        series: dict[str, dict[float, float]] = {}
        for eid, rows in (got or {}).items():
            state = self.hass.states.get(eid)
            k = 1000.0 if str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower() == "kw" else 1.0
            s = {float(r["start"]): float(r["mean"]) * k for r in rows if r.get("mean") is not None}
            name = ids[eid].name
            if sum(s.values()) > sum(series.get(name, {}).values()):
                series[name] = s
        lines: dict[str, frozenset] = {}
        no_wander: set[str] = set()
        for m in ids.values():
            sh = m.shares()
            if sh:
                lines[m.name] = frozenset(i + 1 for i, x in enumerate(sh) if x >= 0.2)
            if m.role in ("charger", "vehicle"):
                no_wander.add(m.name)

        done, gone = await job(self._retro_run, series, lines, no_wander, since.timestamp())
        if done or gone:
            _LOGGER.info("Unnamed events explained afterwards by the devices' own figures: %s; names taken back that the rule "
                         "no longer gives: %s", {n: len(c) for n, c in done.items()}, len(gone))
        await job(self.store.set_note, NOTE_STEPS, True)

    def _retro_run(self, series: dict, lines: dict, no_wander: set, since: float) -> tuple[dict[str, list[int]], list[int]]:
        """Executor: take back the names the earlier pass gave that the rule no longer gives, then name what it gives now."""
        from .nilm import retro

        events = self.store.events_since(since)
        old = self.store.retro_ids()
        now = {e["id"]: e for e in events if e["id"] in old and e.get("label_src") == "metered" and e.get("status") == "auto"}
        blind = [dict(e, named=False, label=None, score=None) if e["id"] in now else e for e in events]     # as if never named (the pass leaves score 1.0)
        again = {p["id"]: p["name"] for p in retro.plan(blind, series, lines, no_wander, self.store.note("retro_back") or [])}
        gone = [i for i, e in now.items() if again.get(i) != e["label"]]
        if gone:
            self.store.unname_retro(gone)
            self._retro_forget(gone)
        plan = retro.plan(self.store.events_since(since), series, lines, no_wander, self.store.note("retro_back") or [])
        by: dict[str, list[int]] = {}
        for p in plan:
            by.setdefault(p["name"], []).append(p["id"])
        done: dict[str, list[int]] = {}
        for name, cids in by.items():
            if self.store.name_metered(cids, name):
                self._log_teaching("recognised automatically", name, cids)
                done[name] = cids
        return done, gone

    def _retro_forget(self, ids: list[int]) -> None:
        """Executor: these events lost the name of the retro pass; the teachings that listed them no longer do (an empty one is undone)."""
        gone = set(ids)
        note = self.store.note(TEACH_LOG) or {"items": [], "n": 0}
        for it in note.get("items") or []:
            if it.get("source") == "recognised automatically" and gone & set(it.get("ids") or []):
                it["ids"] = [i for i in it["ids"] if i not in gone]
                if not it["ids"]:
                    it["undone"] = True
        self.store.set_note(TEACH_LOG, note)

    async def _async_charging_alone(self, events: list) -> list:
        """Of a heater's events, the long ones with none of its pulses near them while a car was charging: the car, which
        at 10 A on three phases draws what a sauna heater does (read from the chargers' hourly figures)."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        ids = {eid for eid, m in self.meters.meters.items() if m.role == "charger"}
        alone = [e for e in events if (e[1].duration or 0.0) >= ALONE_MIN_S and not any(
            o[0] != e[0] and o[1].start - ALONE_GAP_S <= e[1].end and o[1].end >= e[1].start - ALONE_GAP_S for o in events)]
        if not ids or not alone:
            return []
        begin = dt_util.utc_from_timestamp(alone[0][1].start - 3600)
        end = dt_util.utc_from_timestamp(alone[-1][1].end + 3600)
        try:
            got = await get_instance(self.hass).async_add_executor_job(
                partial(statistics_during_period, self.hass, begin, end, ids, "hour", None, {"max"}))
        except Exception as err:  # noqa: BLE001 - without the figures the events keep their name
            _LOGGER.debug("No charger figures: %s", err)
            return []
        busy: dict[float, float] = {}
        for eid, rows in (got or {}).items():
            state = self.hass.states.get(eid)
            scale = 1000.0 if str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower() == "kw" else 1.0
            for r in rows:
                if r.get("max") is not None:
                    busy[float(r["start"])] = busy.get(float(r["start"]), 0.0) + r["max"] * scale
        return [e for e in alone if any(t < e[1].end and t + 3600 > e[1].start and w >= 0.8 * e[1].total_w for t, w in busy.items())]

    async def async_backfill_today(self) -> None:
        """Today's energy and cost of the measured devices from the recorder (after a restart or update)."""
        await self.hass.async_add_executor_job(self._preload_files)         # before anything below needs a data file
        if self.store.rejudge:
            def again() -> tuple[int, int]:
                reset = self.store.reset_auto(BIG_W, lambda label: bool(HAN_DEVICE.search(label)))
                return reset, self.engine.reclassify()
            reset, named = await self.hass.async_add_executor_job(again)
            self.store.rejudge = False
            _LOGGER.info("Big automatic names decided again with the evidence: %s reset, %s named", reset, named)
        await self._async_seed_and_reprice()
        if "recorder" not in self.hass.config.components:
            return
        if not await self.hass.async_add_executor_job(self.store.note, NOTE_HEATERS):
            await self._async_check_heaters()
        if not await self.hass.async_add_executor_job(self.store.note, NOTE_LONG):
            try:
                await self._async_check_long()
            except Exception as err:  # noqa: BLE001 - a check that failed is tried again at the next start
                _LOGGER.warning("Long events could not be checked against the meter's figures: %s", err)
        if not await self.hass.async_add_executor_job(self.store.note, NOTE_LONG_METERED) and self.meters.meters:
            try:
                await self._async_check_metered()
            except Exception as err:  # noqa: BLE001 - a check that failed is tried again at the next start
                _LOGGER.warning("Long events could not be checked against the devices' own figures: %s", err)
        if not await self.hass.async_add_executor_job(self.store.note, NOTE_STEPS) and self.meters.meters:
            try:
                await self._async_check_steps()
            except Exception as err:  # noqa: BLE001 - a check that failed is tried again at the next start
                _LOGGER.warning("Unnamed events could not be compared with the devices' own figures: %s", err)
        start = dt_util.start_of_local_day()
        if not self.meters.meters:
            await self._async_meter_today(start)
            return
        end = dt_util.utcnow()
        ids = [eid for eid, m in self.meters.meters.items() if not m.mirror]
        try:
            states = await self._async_states(start, end, ids)
        except Exception as err:  # noqa: BLE001 - the recorder may be busy or purged; live data still counts
            _LOGGER.debug("No history for today's appliance energy: %s", err)
            return
        now, done = end.timestamp(), 0
        for eid, rows in (states or {}).items():
            m = self.meters.meters.get(eid)
            if m is None:
                continue
            current = self.hass.states.get(eid)
            unit = str((current.attributes.get("unit_of_measurement") if current else None) or "W").lower()
            points = []
            for row in rows:
                state = row.get("state") if isinstance(row, dict) else getattr(row, "state", None)
                changed = (row.get("last_changed") or row.get("last_updated")) if isinstance(row, dict) \
                    else getattr(row, "last_changed", None)
                ts = _timestamp(changed)
                value = to_float(state)
                if ts is None:
                    continue
                # "unavailable" ends the interval before it: the power is not known from then on
                points.append((max(ts, start.timestamp()), 0.0 if value is None else
                               (value * 1000.0 if unit == "kw" else value)))
            wh = cost = peak = 0.0
            seen_runs = DeviceMeter(eid, m.name)
            for (t0, w), (t1, _) in zip(points, [*points[1:], (now, 0.0)]):
                if w <= 0 or t1 <= t0:
                    continue
                part = w * (t1 - t0) / 3600.0
                seen_runs.watts = w * m.scale()
                seen_runs.note_use(t0, t1, part * m.scale())
                wh += part
                peak = max(peak, w)
                price = self.price_at(t0) if self.price_at else None
                if price is not None:
                    cost += part / 1000.0 * price / 100.0
            if wh > m.wh:                      # the recorder saw the whole day; live counting only part of it
                m.wh, m.cost = wh, max(m.cost, cost)
            if seen_runs.runs >= max(1, m.runs):
                m.runs, m.run_start, m.run_end, m.run_wh = (seen_runs.runs, seen_runs.run_start,
                                                            seen_runs.run_end, seen_runs.run_wh)
            m.peak = max(m.peak, peak)
            done += 1
        _LOGGER.info("Today's energy of %s measured devices read from history", done)
        await self._async_peaks(ids)
        await self._async_counter_bases(start)
        await self._async_meter_today(start)
        try:
            await self.async_refresh_always_on()
            self._unsub.append(async_track_time_interval(self.hass, self._async_ao_tick, timedelta(hours=1)))
            self._unsub.append(async_track_time_interval(self.hass, self._async_warn_tick, timedelta(minutes=5)))
            self._unsub.append(async_track_time_interval(self.hass, self._async_announce_tick, timedelta(minutes=1)))
            self._unsub.append(async_track_time_interval(self.hass, self._async_relay_tick, timedelta(hours=24)))
            if stallwatch.wanted(self.hass):
                self._stall = stallwatch.StallWatch(self.hass)
                self._stall.start()
                self._unsub.append(self._stall.stop)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("The always-on list could not be made: %s", err)
        try:
            await self.async_refresh_thermal()
            self._unsub.append(async_track_time_interval(
                self.hass, self.async_refresh_thermal, timedelta(seconds=THERMAL_EVERY_S)))
            self._unsub.append(async_track_time_interval(self.hass, self.async_sensor_evidence, timedelta(minutes=30)))
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Fridges and freezers could not be read from their temperatures: %s", err)
        try:
            await self.async_match_series()
        except Exception as err:  # noqa: BLE001 - a bonus; the rest works without it
            _LOGGER.warning("Temperature series could not be compared: %s", err)
        try:
            await self._async_history_usage()
        except Exception as err:  # noqa: BLE001 - past days are a bonus; today still counts live
            _LOGGER.warning("Past days could not be read from history: %s", err)
        await self.hass.async_add_executor_job(self.save_daily)
        def gone() -> None:
            if self.store.reset_gone_meters({m.name for m in self.meters.meters.values()}):
                self.engine.reclassify()
        await self.hass.async_add_executor_job(gone)
        try:
            await self._async_mask_charged()
        except Exception as err:  # noqa: BLE001 - a bonus
            _LOGGER.warning("Old charger events could not be checked: %s", err)
        self._ready = True
        self._drop_stale()
        if self.on_new_appliance:
            self.on_new_appliance()
        for ent in self.listeners:
            ent.async_write_ha_state()

    # ---- a sensor in or next to an appliance (temperature tag, measuring plug, charger) ----------------------------------------
    def sensor_choices(self) -> list[dict]:
        """The sensors of the home that can be linked to an appliance, by their friendly names: temperatures and the power of plugs."""
        out = []
        for eid, kind in self._kind.items():
            if kind not in ("temperature", "power") or eid in (self.meter.total, *(self.meter.power or [])):
                continue
            name = self._meter_names.get(eid) or self._names.get(eid) or eid
            out.append({"id": eid, "name": name, "short": _clean_sensor_name(name), "kind": "temperature" if kind == "temperature" else "power"})
        return sorted(out, key=lambda x: x["name"].lower())

    def _sensor_for_row(self, row: dict) -> dict:
        """What the linked sensor says, for a suggested row: its line, and whether the load it follows is the one the row shows."""
        ev = self._link_evidence[row["name"]]
        cyc = ev.get("cycle")
        agrees = None if not cyc else compressors.matches_anchor({**row["found"], "phase": row["found"].get("phase")}, cyc, len(self.meter.power or []))
        out = {"line": ev["line"], "verdict": ev["verdict"], "kind": ev.get("kind"), "agrees": agrees}
        if cyc and agrees is False:
            out["other"] = {"step_w": round(cyc.get("step_w") or 0), "phase": compressors._phase_number(cyc.get("phase")) if len(self.meter.power or []) > 1 else None}
        return out

    def sensor_links_view(self) -> list[dict]:
        """The links in force, for the page: which sensor, which appliance, since when (by the sensor's friendly name)."""
        names = {c["id"]: c["name"] for c in self.sensor_choices()}
        return [{"sensor": k["sensor"], "name": names.get(k["sensor"], k["sensor"]), "appliance": k["appliance"], "kind": k.get("kind"), "from": k["from"]}
                for k in self._links if k.get("to") is None]

    async def async_link_sensor(self, sensor: str, appliance: str | None) -> dict:
        """The owner puts a sensor in or next to an appliance (appliance None: takes it out). The sensor's earlier link ends now and stays as
        history, so what it showed before still counts for the appliance it was in."""
        now = _now()
        kind = next((c["kind"] for c in self.sensor_choices() if c["id"] == sensor), "temperature")
        self._links = sensor_link.end_link(self._links, sensor, now) if not appliance else sensor_link.set_link(self._links, sensor, appliance, now, kind)
        await self.hass.async_add_executor_job(self.store.set_note, NOTE_SENSOR_LINKS, self._links)
        if not appliance:
            self._link_evidence = {a: v for a, v in self._link_evidence.items() if v.get("sensor_id") != sensor}
        await self.async_sensor_evidence()
        self._ao_rows = self._make_always_on_rows(dict(await self.hass.async_add_executor_job(self.store.note, "always_on") or {}))
        return {"links": self.sensor_links_view()}

    async def async_sensor_evidence(self, _now=None) -> None:
        """Compare each linked sensor's on periods (its falling or rising temperature, or its plug's power) with the small cycles of every
        phase, and keep one plain line per appliance whose sensor clearly follows one of them. Needs about a day of both."""
        active = [k for k in self._links if k.get("to") is None]
        if not active or "recorder" not in self.hass.config.components:
            return
        cycles = [c for c in self._small_cycles if c.get("up_at") and c.get("down_at")]
        if not cycles:
            return
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        since = dt_util.utcnow() - timedelta(days=4)
        try:
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, since, None, {k["sensor"] for k in active}, "5minute", None, {"mean"}))
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("A linked sensor could not be read: %s", err)
            return
        def work() -> dict:
            out = {}
            loads = [{"id": f"{c.get('phase')}:{c.get('step_w')}:{c.get('period_min')}", "label": f"{round(c['step_w'])} W", "cycle": c,
                      "runs": sensor_link.runs_from_edges(c["up_at"], c["down_at"])} for c in cycles]
            for k in active:
                rows = [(float(r["start"]), float(r["mean"])) for r in (got or {}).get(k["sensor"], []) if r.get("mean") is not None]
                if not rows:
                    continue
                how = sensor_link.rule(self._kind_of_appliance(k["appliance"])) or {"direction": "cooling", "lag_s": 300}
                if k.get("kind") == "power":
                    runs, lag, direction = sensor_link.runs_from_power(rows), 0.0, "power"
                else:
                    runs, lag, direction = sensor_link.runs_from_temperature(rows, how["direction"]), float(how["lag_s"]), how["direction"]
                out[k["appliance"]] = (k, sensor_link.fit(runs, loads, lag), direction)
            return out

        fitted = await self.hass.async_add_executor_job(work)
        lang, ev = self.hass.config.language, {}
        for appliance, (link, verdict, direction) in fitted.items():
            best = verdict.get("best")
            when = "" if not verdict.get("since") else when_text(dt_util.as_local(dt_util.utc_from_timestamp(verdict["since"])), dt_util.now())
            ev[appliance] = {"sensor_id": link["sensor"], "kind": link.get("kind"), "verdict": verdict["verdict"], "cycle": best["cycle"] if best else None,
                             "line": sensor_link.say(lang, verdict, link.get("kind") or "temperature", direction, when)}
        self._link_evidence = ev
        for ent in self.listeners:
            ent.async_write_ha_state()

    def _kind_of_appliance(self, name: str) -> str | None:
        """The type or kind of an appliance of the household list (for how it shows on a sensor), else from its name."""
        low = name.lower()
        for a in appliance_list.described(self.entry.options):
            if a.get("name") == name and a.get("type") and a["type"] != "other":
                return "wine_cooler" if re.search(r"wine|vin|viini", low) and a["type"] == "refrigerator" else a["type"]
        return "freezer" if re.search(r"freez|frys|pakast", low) else "wine_cooler" if re.search(r"wine|vin|viini", low) else \
            "refrigerator" if COOL_WORDS.search(low) else "sauna_heater" if SAUNA_WORDS.search(low) else None

    async def async_refresh_thermal(self, _now=None) -> None:
        """Fridges and freezers from their own temperature: when they run, and what they draw.

        The temperature falls while the compressor runs. The power is what the house draws more
        during those runs than just before them (the median over three days), so the appliance
        is found even when its 100 W step drowns among the other steps.
        """
        sensors = {eid: self._meter_names.get(eid) or self._names.get(eid, eid) for eid, kind in self._kind.items()
                   if kind == "temperature" and COOL_WORDS.search(self._names.get(eid, eid))}
        power_ids = self._power_ids()
        if not sensors or not power_ids or "recorder" not in self.hass.config.components:
            self.thermal_note = f"sensors {len(sensors)}, power sensor {'found' if power_ids else 'missing'}"
            return
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        since = dt_util.utcnow() - timedelta(days=3)
        try:
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, since, None, {*power_ids, *sensors}, "5minute", None,
                {"mean", "min"}))
        except Exception as err:  # noqa: BLE001
            self.thermal_note = f"no statistics: {err}"
            return
        rows = lambda eid, key="mean": [(float(r["start"]), float(r[key])) for r in (got or {}).get(eid, [])  # noqa: E731
                                        if r.get(key) is not None]
        # the lowest reading of each five minutes: short spikes of other appliances do not disturb it
        power = self._power_rows(got, "min")
        midnight, now = dt_util.start_of_local_day().timestamp(), dt_util.utcnow().timestamp()
        # the heavy part (a few thousand rows per sensor) runs on an executor thread, not on the event loop; only the
        # assignment of its result stays here
        def compute() -> tuple[dict, dict, list]:
            found: dict[str, dict] = {}
            past: dict[tuple[str, str], list[float]] = {}
            notes = [f"power readings {len(power)}"]
            for eid, name in sensors.items():
                name = self._meter_names.get(eid) or name       # renamed while the statistics were read
                temps = rows(eid)
                runs = series_mod.cooling_runs(temps)
                detail: dict = {}
                watts = series_mod.run_power(power, runs, detail)
                notes.append(f"{name}: {len(temps)} readings, {len(runs)} runs, {detail}")
                if watts is None or name in self._rejected or name in found:
                    continue
                kwh = cost = 0.0
                for s, e in runs:
                    if e <= midnight:               # an earlier day: kept for the week and month views
                        day = dt_util.as_local(dt_util.utc_from_timestamp(s)).date().isoformat()
                        past.setdefault((day, name), [0.0])[0] += watts * (e - s) / 3600.0 / 1000.0
                    hours = max(0.0, min(e, now) - max(s, midnight)) / 3600.0
                    price = self.price_at(max(s, midnight)) if self.price_at and hours else None
                    kwh += watts * hours / 1000.0
                    cost += watts * hours / 1000.0 * price / 100.0 if price is not None else 0.0
                last = temps[-1][0] if temps else 0.0
                found[name] = {"entity": eid, "power_w": round(watts), "kwh": kwh, "cost": round(cost, 3) if cost else None,
                               "pattern": series_mod.usage_pattern(runs, self._hour_of, [watts] * len(runs)),
                               "running": bool(runs) and runs[-1][1] >= last and now - last < 900,
                               "runs_today": sum(1 for s, e in runs if e > midnight), "day": midnight,
                               "runs": [[s, e] for s, e in runs[-300:]]}
            return found, past, notes

        found, past, notes = await self.hass.async_add_executor_job(compute)
        self.thermal_note = "; ".join(notes)
        changed = set(found) != set(self.thermal)
        self.thermal = found
        # the first day read is not a whole day
        first = dt_util.as_local(dt_util.utc_from_timestamp(min((r[0] for r in power), default=now))).date().isoformat()
        rows = [(day, name, round(v[0], 2), None) for (day, name), v in past.items() if name in found and day != first]
        if rows:
            def keep():
                self.store.add_usage(rows, self._currency_now())
                self.history = self.periods()
            await self.hass.async_add_executor_job(keep)
        if changed and self.on_new_appliance:
            self.on_new_appliance()
        for ent in self.listeners:
            ent.async_write_ha_state()

    def _series_name(self, entity: str, direction: str) -> str:
        """The appliance behind a temperature: the sensor's own name for a fridge or sauna, else the room and what it does."""
        name = self._names.get(entity, entity)
        if APPLIANCE_WORDS.search(name):
            return name
        words = {"sv": ("värme", "kyla"), "fi": ("lämmitys", "jäähdytys")}.get(
            (self.hass.config.language or "en")[:2], ("heating", "cooling"))
        return f"{name}: {words[0] if direction == 'heating' else words[1]}"

    async def async_match_series(self, days: int = 3, temps: dict | None = None) -> dict:
        """Compare every followed temperature with every kind of run over the last days, and
        name the runs a temperature clearly follows (a fridge, a freezer, a water heater)."""
        since = dt_util.utcnow() - timedelta(days=days)
        sensors = [eid for eid, kind in self._kind.items() if kind == "temperature"]
        if temps is None:
            if not sensors or "recorder" not in self.hass.config.components:
                return {}
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, since, None, set(sensors), "5minute", None, {"mean"}))
            temps = {eid: [(float(r["start"]), float(r["mean"])) for r in rows if r.get("mean") is not None]
                     for eid, rows in (got or {}).items()}
        temps = {eid: rows for eid, rows in temps.items() if len(rows) >= 50}

        def work() -> dict:
            groups: dict[str, list[tuple[float, float]]] = {}
            ids: dict[str, list[int]] = {}
            for r in self.store.runs_since(since.timestamp()):
                dp = [abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])]
                top = max(dp)
                bucket = cycle_bucket(sum(1 for v in dp if top and v >= 0.25 * top), sum(dp))
                groups.setdefault(bucket, []).append((r["start"], r["end"]))
                ids.setdefault(bucket, []).append(r["id"])
            found = series_mod.best_matches(temps, groups)
            rows, rules = [], {}
            for bucket, (entity, v) in found.items():
                name = self._series_name(entity, v["direction"])
                if name in self._rejected:
                    continue
                if (v["direction"] == "heating" and not household.room_heating(self.entry.options)
                        and not APPLIANCE_WORDS.search(self._names.get(entity, entity))):
                    continue        # district heating: a room getting warmer is not an electric heater
                rows.append((bucket, entity, name, v["direction"], v["share"], v["margin"], v["runs"]))
                rules[bucket] = {"bucket": bucket, "entity": entity, "name": name, **v}
                self.store.name_runs(ids[bucket], name, v["share"])
            self.store.save_series(rows)
            return rules

        self.series = await self.hass.async_add_executor_job(work)
        _LOGGER.info("Temperature series: %s kinds of runs matched (%s sensors compared)", len(self.series), len(temps))
        if self.series:
            await self.async_appliances_changed()
        return self.series

    async def _async_history_usage(self, days: int = 35) -> None:
        """Fill the week and month views, and today's always-on level, from what is already recorded.

        Total per day from the import counter's statistics, always-on from the lowest hourly mean
        of the total power, measured devices from their energy counters, and the appliances from
        the cycles in the learning database. Days that are already stored are left alone.
        """
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        total_id, power_ids = self.meter.energy, self._power_ids()
        today = dt_util.start_of_local_day()
        start = today - timedelta(days=days)
        stats = partial(statistics_during_period, self.hass, start, None)
        job = get_instance(self.hass).async_add_executor_job
        day_of = lambda row: dt_util.as_local(dt_util.utc_from_timestamp(row["start"])).date().isoformat()  # noqa: E731
        kwh = lambda eid, v: v / 1000.0 if str((self.hass.states.get(eid).attributes.get(  # noqa: E731
            "unit_of_measurement") if self.hass.states.get(eid) else "kWh") or "kWh").lower() == "wh" else v

        rows: list[tuple[str, str, float, float | None]] = []
        totals: dict[str, float] = {}
        if total_id:
            got = await job(partial(stats, {total_id}, "day", None, {"change"}))
            for r in (got or {}).get(total_id, []):
                if r.get("change") is not None:
                    totals[day_of(r)] = max(0.0, kwh(total_id, r["change"]))
        base: dict[str, float] = {}
        drawn: dict[str, float] = {}        # kWh per day from the hourly mean power (without an energy counter)
        if power_ids:
            got = await job(partial(stats, set(power_ids), "hour", None, {"mean"}))
            for start_ts, w in self._power_rows(got, "mean"):
                day = day_of({"start": start_ts})
                base[day] = min(base.get(day, w), w)
                drawn[day] = drawn.get(day, 0.0) + max(0.0, w) / 1000.0
        if not total_id:
            totals = {d: v for d, v in drawn.items()}
        # the total price of each past hour, from the price entity's statistics
        prices: dict[int, float] = {}
        price_id = self.meter.price
        if price_id:
            got = await job(partial(stats, {price_id}, "hour", None, {"mean"}))
            factor = self.price.factor()
            for r in (got or {}).get(price_id, []):
                if r.get("mean") is not None:
                    prices[int(r["start"]) // 3600] = r["mean"] * factor
        this_day = today.date().isoformat()
        if self.meters.base_w is None and this_day in base:
            self.meters.base_w = base[this_day]          # today's always-on level, without waiting
        measured: dict[str, dict[str, list[float]]] = {}       # day -> name -> [kWh, cost]
        counters = {c: m.name for eid, c in self._counters.items()
                    if (m := self.meters.meters.get(eid)) is not None and m.name in self.metered_appliances()}
        if counters:
            got = await job(partial(stats, set(counters), "hour", None, {"change"}))
            series: dict[str, dict[str, dict[int, tuple[str, float]]]] = {}      # name -> counter -> hour -> (day, kWh)
            for cid, name in counters.items():
                for r in (got or {}).get(cid, []):
                    if r.get("change") is not None:
                        series.setdefault(name, {}).setdefault(cid, {})[int(r["start"])] = (
                            day_of(r), measured_day_kwh([kwh(cid, r["change"])]))
            for name, by_counter in series.items():
                for cid in own_counters(by_counter):          # (the rooms of one heat pump show one counter, mirrored)
                    for hour, (day, used) in by_counter[cid].items():
                        acc = measured.setdefault(day, {}).setdefault(name, [0.0, 0.0])
                        acc[0] += used
                        acc[1] += used * prices.get(hour // 3600, 0.0) / 100.0
        def cycles():
            out: dict[str, dict[str, list[float]]] = {}
            for whole, begin, _end, total in self.store.cycle_spans(start.timestamp()):
                parts = whole.split(MIX_JOIN) if whole in mixed else [whole]
                for label in parts:
                    wh = total / len(parts)
                    label = self._alias.get(label, label)
                    day = dt_util.as_local(dt_util.utc_from_timestamp(begin)).date().isoformat()
                    price = prices.get(int(begin) // 3600)
                    acc = out.setdefault(day, {}).setdefault(label, [0.0, 0.0])
                    acc[0] += wh / 1000.0
                    acc[1] += wh / 1000.0 * price / 100.0 if price is not None else 0.0
            return out
        mixed = self.mixed_names()
        estimated = await self.hass.async_add_executor_job(cycles)
        have = await self.hass.async_add_executor_job(self.store.usage_days)
        shown = self.appliances()
        for day, total in totals.items():
            if day == this_day:
                continue            # (stored days keep their kWh; only a missing cost is filled in)
            exact = measured.get(day, {})
            rough = {n: v for n, v in estimated.get(day, {}).items() if n in shown and n not in exact}
            room = max(0.0, total - sum(v[0] for v in exact.values()))
            est = sum(v[0] for v in rough.values())
            scale = min(1.0, room / est) if est else 1.0
            for n, (k, c) in exact.items():
                rows.append((day, n, round(k, 2), round(c, 3) if c else None))
            for n, (k, c) in rough.items():
                rows.append((day, n, round(k * scale, 2), round(c * scale, 3) if c else None))
            known = sum(v[0] for v in exact.values()) + est * scale
            rows.append((day, "__total__", round(total, 2), None))
            rows.append((day, "__base__", round(min(base.get(day, 0.0) * 24 / 1000.0, max(0.0, total - known)), 2), None))
        if rows:
            await self.hass.async_add_executor_job(self.store.add_usage, rows, self._currency_now())
        # only a device whose every power sensor has its own counter (and counts in kWh as is) is corrected from them
        every = defaultdict(list)
        for m in self.meters.meters.values():
            every[m.name].append(m)
        whole = {name for name in self.metered_appliances()
                 if all(m.scale() == 1 and m.entity_id in self._counters for m in every[name])}
        fixed = await self.hass.async_add_executor_job(
            self.store.correct_measured,
            [(d, n, round(k, 2), round(c, 3) if c else None) for d, byname in measured.items() for n, (k, c) in byname.items()
             if d in totals and n in whole], this_day)
        if fixed:
            _LOGGER.info("Measured devices' stored days corrected from their own counters: %s", fixed)
        _LOGGER.info("Week and month views filled from history: %s days", len({r[0] for r in rows}))

    async def _async_meter_today(self, midnight: datetime) -> None:
        """The house meter's energy today before the start: its counter at midnight, else its power so far."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        job = get_instance(self.hass).async_add_executor_job
        self._today_read = True
        try:
            if self.meter.energy:
                got = await job(partial(statistics_during_period, self.hass, midnight - timedelta(hours=1),
                                        midnight + timedelta(hours=1), {self.meter.energy}, "hour", None, {"state"}))
                rows = (got or {}).get(self.meter.energy) or []
                state = self.hass.states.get(self.meter.energy)
                if rows and rows[0].get("state") is not None and state is not None:
                    unit = str(state.attributes.get("unit_of_measurement") or "kWh").lower()
                    value = float(rows[0]["state"])         # the hour that ended at midnight
                    self._counter_midnight = value / 1000.0 if unit == "wh" else value * 1000.0 if unit == "mwh" else value
                return
            ids = self._power_ids()
            if not ids:
                return
            got = await job(partial(statistics_during_period, self.hass, midnight, None, set(ids), "hour", None,
                                    {"mean"}))
        except Exception as err:  # noqa: BLE001 - statistics are a bonus; the live readings still count
            _LOGGER.debug("No statistics for the meter's energy today: %s", err)
            return
        now = dt_util.utcnow().timestamp()
        self._live_before = sum(max(0.0, w) / 1000.0 for t, w in self._power_rows(got, "mean") if t + 3600 <= now)
        self._live_day = dt_util.now().date().isoformat()

    async def _async_counter_bases(self, midnight: datetime) -> None:
        """What each device's energy counter showed at midnight (from the hourly statistics)."""
        counters = set(self._counters.values())
        if not counters:
            return
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, midnight - timedelta(hours=1), None,
                counters, "hour", None, {"state", "sum"}))
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("No statistics for the energy counters: %s", err)
            return
        for eid, counter in self._counters.items():
            rows = (got or {}).get(counter) or []
            state = self.hass.states.get(counter)
            if not rows or rows[0].get("state") is None or state is None:
                continue
            unit = str(state.attributes.get("unit_of_measurement") or "kWh").lower()
            k = 0.001 if unit == "wh" else 1000.0 if unit == "mwh" else 1.0
            self._counter_base[eid] = float(rows[0]["state"]) * k      # the hour that ended at midnight
            # what the counter added since midnight, through its resets (a charging session that ended before a
            # restart is only in the statistics): the sum of the statistics follows resets, the live reading does not
            first, last = rows[0].get("sum"), rows[-1].get("sum")
            if len(rows) > 1 and first is not None and last is not None and rows[-1].get("state") is not None:
                self._counter_acc[eid] = max(0.0, (float(last) - float(first)) * k)
                self._counter_last[eid] = float(rows[-1]["state"]) * k

    def usage_runs(self, since: float, limit: int = 2000) -> list[list]:
        """Executor: one row per use of a named appliance: the pulses of one use grouped together.

        [name, start, end, pulses, on_seconds, wh]. The energy is the sum over the pulses
        (power times its own time), not the power times the whole span.
        """
        runs: dict[str, list] = {}
        out: list[list] = []
        mixed = self.mixed_names()
        for r in self.store.named_cycles(since):
            on = r["end"] - r["start"]
            total = (abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])) * on / 3600.0
            parts = r["label"].split(MIX_JOIN) if r["label"] in mixed else [r["label"]]
            for part in parts:
                name = self._alias.get(part, part)
                wh = total / len(parts)
                run = runs.get(name)
                if run is not None and r["start"] - run[2] <= self._hold(name):
                    run[2], run[3], run[4], run[5] = max(run[2], r["end"]), run[3] + 1, run[4] + on, run[5] + wh
                else:
                    run = runs[name] = [name, r["start"], r["end"], 1, on, wh]
                    out.append(run)
        return [[n, round(a, 1), round(b, 1), k, round(on), round(wh, 1)] for n, a, b, k, on, wh in out[-limit:]]

    async def _async_mask_charged(self) -> None:
        """Old unknown events of 3 kW or more that happened while a measured charger was drawing
        about that much (from its recorded power) are the charger's: do not ask about them."""
        chargers = {eid: m for eid, m in self.meters.meters.items() if m.role == "charger"}
        if not chargers or "recorder" not in self.hass.config.components:
            return
        rows = await self.hass.async_add_executor_job(self.store.unknown, 500)
        big = [r for r in rows if abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]) >= BIG_W]
        if not big:
            return
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        first = dt_util.utc_from_timestamp(min(r["start"] for r in big) - 600)
        try:
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, first, None, set(chargers), "5minute", None, {"mean", "max"}))
        except Exception as err:  # noqa: BLE001 - a bonus
            _LOGGER.debug("No statistics for the chargers: %s", err)
            return
        series: dict[str, list[tuple[float, float]]] = {}
        for eid, stats in (got or {}).items():
            state = self.hass.states.get(eid)
            kw = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower() == "kw"
            series[eid] = [(float(s["start"]), (s.get("max") or s.get("mean") or 0.0) * (1000.0 if kw else 1.0))
                           for s in stats]
        done = 0
        for r in big:
            watts = abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])
            for eid, points in series.items():
                near = [w for t, w in points if t - 300 <= r["start"] <= t + 600]      # this and the next reading
                if near and max(near) >= 0.6 * watts:
                    await self.hass.async_add_executor_job(self.store.mask, r["id"], chargers[eid].name)
                    done += 1
                    break
        if done:
            _LOGGER.info("%s old events were a measured charger's own", done)
            await self.hass.async_add_executor_job(self.refresh_stats)

    async def _async_peaks(self, ids: list[str]) -> None:
        """The highest power of each measured device in the last two weeks (from the statistics),
        so that standby is told from running right after a restart."""
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, dt_util.utcnow() - timedelta(days=14), None,
                set(ids), "day", None, {"max"}))
        except Exception as err:  # noqa: BLE001 - statistics are a bonus
            _LOGGER.debug("No statistics for the measured devices: %s", err)
            return
        for eid, rows in (got or {}).items():
            m = self.meters.meters.get(eid)
            state = self.hass.states.get(eid)
            if m is None or not rows:
                continue
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            top = max((r.get("max") or 0.0) for r in rows)
            m.peak = max(m.peak, top * 1000.0 if unit == "kw" else top)
        # Sensors without statistics (some plugs): their highest value in the last three days of history.
        missing = [eid for eid in ids if not (got or {}).get(eid) and 0 < self.meters.meters[eid].watts][:10]
        if not missing:
            return
        try:
            states = await self._async_states(dt_util.utcnow() - timedelta(days=3), dt_util.utcnow(), missing)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("No history for the measured devices: %s", err)
            return
        for eid, rows in (states or {}).items():
            m, state = self.meters.meters.get(eid), self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            values = [to_float(r.get("state") if isinstance(r, dict) else getattr(r, "state", None)) for r in rows]
            top = max((v for v in values if v is not None), default=0.0)
            if m is not None:
                m.peak = max(m.peak, top * 1000.0 if unit == "kw" else top)

    async def async_learn_from_history(self, days: int = 7,
                                       phase_entities: list[str] | None = None) -> dict:
        """Replay recorded history through the engine to find past appliance cycles.

        Runs in the background, stores what it finds like live detection does, and
        fires no events, so no notifications are sent for old cycles.
        """
        if self._replaying:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="history_running")
        if phase_entities:
            power, export, reactive = list(phase_entities), [], []
        else:
            power, export, reactive = list(self.meter.power), list(self.meter.export), list(self.meter.reactive)
        if len(power) not in (1, 3) or not all(power):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_power_sensors")
        mask = list(self.entry.options.get("appliance_mask_entities") or [])
        ctx = list(self.entry.options.get("appliance_context_entities") or [])
        step = float(self.entry.options.get(HISTORY_STEP, DEFAULT_HISTORY_STEP))
        groups = self.history_groups() if self.history_groups is not None else []
        scales = {}
        for eid in (e for group in groups for e in (*group["power"], *(group.get("export") or []))):
            state = self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            scales[eid] = 1000.0 if unit == "kw" else 1.0
        end = dt_util.utcnow()
        start = end - timedelta(days=days)
        self._replaying = True
        summary: Counter = Counter()
        self._history_progress(0, days, summary, start)
        try:
            # Small entities first: when the EV charged, and when hint devices changed.
            spans: list[tuple[float, float]] = []
            if mask or ctx:
                small = await self._async_states(start, end, mask + ctx)
                spans, hints = await self.hass.async_add_executor_job(
                    self._prepare_small, small, mask, ctx, end.timestamp())
                summary["hints"] = hints
            engine = await self.hass.async_add_executor_job(self._history_engine, spans)
            # Power one day at a time, to keep memory low on small machines.
            chunk_start = start
            while chunk_start < end:
                chunk_end = min(chunk_start + timedelta(days=1), end)
                # The measured devices' readings a matching window past the day, for steps at its end.
                states = await self._async_states(chunk_start, chunk_end + timedelta(seconds=MATCH_WINDOW_S),
                                                  power + export + reactive + list(scales)
                                                  + self._history_meter_ids())
                await self.hass.async_add_executor_job(
                    self._replay_chunk, engine, states, power, export, reactive,
                    chunk_start.timestamp(), chunk_end.timestamp(), step, summary, groups, scales)
                chunk_start = chunk_end
                self._history_progress(
                    round((chunk_start - start) / timedelta(days=1)), days, summary, start)
        finally:
            self._replaying = False
            self.history_running = None
            self.stats = {**self.stats, "history_running": None}
        for ent in self.listeners:
            ent.async_write_ha_state()
        result = {
            "days": days,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "cycles_found": summary["cycles"],
            "unknown": summary["new"],
            "with_suggestion": summary["suggested"],
            "recognised": summary["auto"],
            "masked": summary["masked"],
            "already_known": summary["duplicates"],
            "hint_changes": summary["hints"],
        }
        _LOGGER.info("Learned from history: %s", result)
        self.last_history = {**result, "ran_at": dt_util.utcnow().isoformat()}
        await self.hass.async_add_executor_job(self.refresh_stats)
        for ent in self.listeners:
            ent.async_write_ha_state()
        return result

    @callback
    def _history_progress(self, done: int, days: int, summary: Counter, start: datetime) -> None:
        """Show how far learning from history has come, on the status sensor."""
        self.history_running = {
            "days_done": done, "days": days, "cycles_found": summary["cycles"],
            "started": dt_util.utcnow().isoformat() if done == 0
            else (self.history_running or {}).get("started"),
            "from": start.isoformat()}
        self.stats = {**self.stats, "history_running": self.history_running}
        for ent in self.listeners:
            if getattr(ent, "is_status", False):
                ent.async_write_ha_state()

    @staticmethod
    def _points(items) -> list[tuple[float, str]]:
        out = []
        for it in items or []:
            if isinstance(it, dict):
                state, lc = it.get("state"), it.get("last_changed")
                if isinstance(lc, (int, float)):
                    ts = float(lc)
                else:
                    parsed = dt_util.parse_datetime(str(lc)) if lc is not None else None
                    if parsed is None:
                        continue
                    ts = parsed.timestamp()
            else:
                state, ts = it.state, it.last_changed.timestamp()
            out.append((ts, state))
        return out

    async def async_restore_open(self, window_s: float = RESTORE_S) -> int:
        """Find the loads that are already on when the learning starts (after a restart or a reload).

        The engine sees a load only as a step, and a step it has not seen cannot be undone later, so a heater
        that came on before the restart would stay unknown until it was switched off and on again. The last
        hours of the meter are replayed through a second engine (silently, nothing is announced) and the
        on-steps still open at the end are handed to the live engine. Returns how many were taken over.
        """
        if "recorder" not in self.hass.config.components:
            return 0
        power, export, reactive = list(self.meter.power), list(self.meter.export), list(self.meter.reactive)
        if len(power) not in (1, 3) or not all(power):
            return 0
        groups = self.history_groups() if self.history_groups is not None else []
        scales = {}
        for eid in (e for group in groups for e in (*group["power"], *(group.get("export") or []))):
            state = self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            scales[eid] = 1000.0 if unit == "kw" else 1.0
        end = dt_util.utcnow()
        start = end - timedelta(seconds=window_s)
        step = float(self.entry.options.get(HISTORY_STEP, DEFAULT_HISTORY_STEP))
        # a scratch database: what closes in the replay is found, not stored (history learning does that)
        scratch = Store(":memory:")
        engine = await self.hass.async_add_executor_job(self._history_engine, [], scratch)
        states = await self._async_states(start, end + timedelta(seconds=MATCH_WINDOW_S),
                                          power + export + reactive + list(scales) + self._history_meter_ids())
        await self.hass.async_add_executor_job(
            self._replay_chunk, engine, states, power, export, reactive, start.timestamp(), end.timestamp(),
            step, Counter(), groups, scales)
        scratch.close()
        first = self.engine.trace[0][0] if self.engine.trace else float("inf")
        self.engine.trace = [x for x in engine.trace if x[0] < first] + self.engine.trace   # what the load is measured against
        self.engine.phase_trace = [x for x in engine.phase_trace if x[0] < first] + self.engine.phase_trace
        self.engine.raw_trace = [x for x in engine.raw_trace if x[0] < first] + self.engine.raw_trace
        taken = 0
        present = self._present_power()
        for ev in engine.open:
            if any(abs(o.ts - ev.ts) < 1 and abs(o.total - ev.total) < 1 for o in self.engine.open):
                continue
            if present is not None and far_below(ev, present):
                continue                    # the house draws far less than the step: its off-step was missed
            self.engine.open.append(ev)
            taken += 1
        self.engine.open.sort(key=lambda e: e.ts)
        if taken:
            _LOGGER.info("Appliance learning found %s load(s) already on at start", taken)
        return taken

    def _prepare_small(self, states, mask, ctx, end_ts):
        spans: list[tuple[float, float]] = []
        for eid in mask:
            spans += on_spans(self._points(states.get(eid)), CHARGING_STATES, end_ts)
        rows = []
        for eid in ctx:
            rows += [(ts, eid, s) for ts, s in context_changes(self._points(states.get(eid)))]
        added = self.store.add_context_many(rows) if rows else 0
        return spans, added

    def _present_power(self) -> list[float] | None:
        """The house meter's power now per phase (one total on the first), or None when a reading is missing."""
        out = []
        for eid in self.meter.power:
            state = self.hass.states.get(eid)
            value = to_float(state.state) if state is not None else None
            if value is None:
                return None
            unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
            out.append(value * 1000.0 if unit == "kw" else value)
        for eid in self.meter.export:
            state = self.hass.states.get(eid)
            value = to_float(state.state) if state is not None else None
            if value is None or value > 0:
                return None                 # exporting (or unknown): the sun may be carrying a load, nothing can be told
        return [out[0], 0.0, 0.0] if len(out) == 1 else out if len(out) == 3 else None

    def _history_engine(self, spans, store=None):
        library = self.engine.library
        if store is not None and store is not self.store:
            # another store (a scratch replay): the engine reads its personal signatures from it, so it gets a library
            # of its own and the live one, with everything the user taught, is never touched
            library = copy.copy(library)
            library.sigs = list(library.sigs)
            library.other_names = dict(library.other_names)
            library.skip, library.absent_kinds, library.wrong = set(library.skip), set(library.absent_kinds), set(library.wrong)
            library.owned, library.owned_kinds = set(library.owned), set(library.owned_kinds)
        engine = NilmEngine(store or self.store, library=library,
                            mask_pred=lambda ts, _w=None: any(a <= ts <= b for a, b in spans),
                            model=self.engine.model)
        engine.skip_existing = True
        # The measured devices as they were then, from their own recorded power (see _replay_chunk).
        meters = self.meters.copy_known()
        engine.namer = lambda cyc: self._metered(meters, cyc)
        engine.history_meters = meters
        return engine

    def _history_meter_ids(self) -> list[str]:
        """Measured devices whose recorded power names past steps (not the copies of the meter itself)."""
        return [eid for eid, m in self.meters.meters.items() if not m.mirror]

    def _meter_points(self, states, ids: list[str]) -> dict[str, list[tuple[float, float | None]]]:
        """Recorded power of the measured devices in watts (the unit is the one the sensor has now)."""
        out = {}
        for eid in ids:
            state = self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            k = 1000.0 if unit == "kw" else 1.0
            out[eid] = [(ts, None if (v := to_float(s)) is None else v * k) for ts, s in self._points(states.get(eid))]
        return out

    @staticmethod
    def _measured_load(points: dict, cyc: Cycle) -> bool:
        """Did a device that measures its own power draw at least half of this load while it ran (a car being charged)?"""
        for rows in points.values():
            at_start = next((w for t, w in reversed(rows) if t < cyc.start - 30 and w is not None), 0.0)
            on = [w for t, w in rows if cyc.start - 30 <= t <= (cyc.end or cyc.start) and w is not None]
            if on and max(on) - at_start >= 0.5 * cyc.total_w:
                return True
        return False

    def lines_of(self, dp) -> str:
        """The phases of a step ("L2", "L1+L3"), or nothing when the meter shows one total and they are not known."""
        return "" if self.meter is not None and self.meter.phases == 1 else lines_text(dp)

    def _replay_chunk(self, engine, states, power, export, reactive, start, end, step, summary,
                      groups=(), scales=None):
        def series(eid, scale=1.0):
            return [(ts, v * scale if (v := to_float(s)) is not None else None)
                    for ts, s in self._points(states.get(eid))]

        # the group circuits' readings on the same grid; one not known at a moment is not subtracted then (as
        # live, where a silent group circuit is left out): the main meter's reading is learned anyway
        # (net power: the export is subtracted, as live)
        def scaled(eids):
            return [series(e, (scales or {}).get(e, 1.0)) for e in eids]

        group_at = [{ts: p for ts, p, _q in resample(scaled(group["power"]), start, end, step,
                                                      scaled(group.get("export") or []) or None)}
                    for group in groups]
        found = 0
        meters = getattr(engine, "history_meters", None)
        points = self._meter_points(states, list(meters.meters)) if meters is not None else {}
        pos = dict.fromkeys(points, 0)
        primed = getattr(engine, "history_primed", None)
        if primed is None:
            primed = engine.history_primed = set()
            engine.history_fed = {}
        fed = engine.history_fed                        # entity -> last reading fed (days overlap by the window)

        def meters_until(t: float) -> None:
            # A step is named when it ends, from the devices' changes around its start: feed them
            # up to the matching window ahead, as a live sensor would have reported them by then.
            for eid, rows in points.items():
                i = pos[eid]
                while i < len(rows) and rows[i][0] <= t:
                    at, watts = rows[i]
                    i += 1
                    if at <= fed.get(eid, float("-inf")):
                        continue                    # fed already from the day before
                    fed[eid] = at
                    if watts is None:
                        meters.mark(eid, at)
                        primed.discard(eid)                   # unknown meanwhile: the next reading is a level
                    elif eid not in primed:
                        meters.meters[eid].watts = watts      # the level it had when the replay began
                        primed.add(eid)
                    else:
                        meters.set_value(eid, at, watts)
                pos[eid] = i

        for ts, p, q in resample([series(e) for e in power], start, end, step,
                                 [series(e) for e in export] or None,
                                 [series(e) for e in reactive] or None):
            if points:
                meters_until(ts + MATCH_WINDOW_S)
            if group_at:
                readings = [r for at in group_at if (r := at.get(ts)) is not None]
                if len(readings) < len(group_at):
                    summary["without_group"] += 1
                p = subtract(p, readings)
            summary["samples"] += 1
            if len(p) == 1:             # one total power: the learning sees one phase
                p, q = [p[0], 0.0, 0.0], ([q[0], 0.0, 0.0] if q else None)
            for res in engine.feed(ts, p, q):
                found += 1
                summary[res.status] += 1
                if res.source == "context":
                    summary["suggested"] += 1
            # a load that changed level never pairs its off-step: found here as it is live, unless a measured device drew it
            gone = engine.drop_gone(ts, p)
            kept = engine.keep_varying(gone, ts) if gone else None
            if kept is not None and not self._measured_load(points, kept[0]):
                res = engine.store_varying(kept)
                if res is not None:
                    found += 1
                    summary[res.status] += 1
        summary["cycles"] += found
        # cycles not stored again because live detection or an earlier run already has them
        summary["duplicates"] = engine.skipped

    # --- lifecycle -----------------------------------------------------
    async def _async_weekly(self, _now_dt=None) -> None:
        """Sundays 18:05: the week in money to the phone the owner chose, only when switched on."""
        from .questions import WEEKLY, phone_service
        service = phone_service(self.entry.options)
        if not (self.entry.options.get(WEEKLY) and service) or dt_util.now().weekday() != 6:
            return
        answer = await self.async_euros(force=True)
        cur = answer.get("currency") or ""
        text = euros.weekly_text(answer, self.hass.config.language, lambda v: f"{v:.0f} {cur}".strip())
        if text is None:
            return
        try:
            await self.hass.services.async_call("notify", service, {"title": text[0], "message": text[1],
                                                                    "data": {"tag": "cozify_weekly"}}, blocking=False)
        except Exception as err:  # noqa: BLE001 - a phone that is away must not matter
            _LOGGER.debug("The weekly summary could not be sent: %s", err)

    def start(self) -> None:
        self.price.start()
        from homeassistant.helpers.event import async_track_time_change

        from .questions import WEEKLY, phone_service
        if self.entry.options.get(WEEKLY) and phone_service(self.entry.options):       # (nothing is scheduled when it is off)
            self._unsub.append(async_track_time_change(self.hass, self._async_weekly, hour=18, minute=5, second=0))
        self._watch_teaching()
        mask = list(self.entry.options.get("appliance_mask_entities") or [])
        ctx = list(self.entry.options.get("appliance_context_entities") or [])
        if mask:
            self._unsub.append(async_track_state_change_event(self.hass, mask, self._on_mask))
            for eid in mask:
                st = self.hass.states.get(eid)
                if st is not None and str(st.state).lower() in CHARGING_STATES:
                    self._mask_open[eid] = _now() - 60
        if ctx:
            for eid in ctx:
                st = self.hass.states.get(eid)
                self._names.setdefault(eid, (st.attributes.get("friendly_name") if st else None) or eid)
            self._unsub.append(async_track_state_change_event(self.hass, ctx, self._on_context))
        if self.entry.options.get("appliance_auto_hints", True):
            auto = [e for e in self._discover() if e not in ctx]
            if auto:
                self._unsub.append(async_track_state_change_event(self.hass, auto, self._on_auto))
            _LOGGER.info("Appliance learning follows %s devices automatically (%s metered)",
                         len(auto), len(self.meters.meters))

    def purge_stale_hints(self) -> None:
        """Executor: forget hints from devices no longer followed (excluded since they were learned)."""
        keep = set(self._kind) | set(self.entry.options.get("appliance_context_entities") or [])
        names = set(self._names.values()) | set(self.appliances())
        removed, cleared = self.store.purge_hints(keep, names)
        if removed or cleared:
            _LOGGER.info("Forgot %s hint counts and %s suggestions from devices no longer followed",
                         removed, cleared)
        # ... and hints that cannot be true (a fridge at 6 kW on three phases), from before 1.21.4
        sigs = self.engine.library.sigs
        removed, cleared = self.store.purge_impossible(
            lambda who, phases, watts, is_entity: name_fits(
                sigs, self._names.get(who, who) if is_entity else who, phases, watts))
        if removed or cleared:
            _LOGGER.info("Forgot %s hint counts and %s names from hints that cannot be true", removed, cleared)

    async def async_stop(self) -> None:
        self.price.stop()
        for u in self._unsub:
            u()
        self._unsub.clear()
        if self._edit_timer:
            self._edit_timer()
            self._edit_timer = None
        if self._tell_timer:
            self._tell_timer()
            self._tell_timer = None
        self._boost_cancel_timer()
        if self._boost is not None:                         # a finished test is kept through a restart; a running one just ends
            self._boost.expire(_now())
            await self._async_boost_save()
        await self.hass.async_add_executor_job(self.store.close)


def measured_day_kwh(changes) -> float:
    """A day of a counter's hourly changes: a negative change is the counter starting again, not energy used."""
    return round(sum(max(0.0, c) for c in changes), 6)


def own_counters(series: dict[str, dict[int, tuple[str, float]]]) -> list[str]:
    """The counters of one device that are really different: two that count the same energy (the rooms of one outdoor unit
    each show the unit's counter) are one. Twins: about the same total and the same hour by hour."""
    keep: list[str] = []
    for cid in sorted(series, key=lambda c: -sum(v[1] for v in series[c].values())):
        mine = {h: v[1] for h, v in series[cid].items()}
        total = sum(mine.values())
        for other in keep:
            theirs = {h: v[1] for h, v in series[other].items()}
            top = sum(theirs.values())
            hours = [h for h in mine if mine[h] > 0.0 or theirs.get(h, 0.0) > 0.0]
            same = sum(1 for h in hours if abs(mine.get(h, 0.0) - theirs.get(h, 0.0)) <= max(0.02, 0.1 * theirs.get(h, 0.0)))
            busy = sum(1 for h in hours if mine.get(h, 0.0) >= 0.02 and theirs.get(h, 0.0) >= 0.02)      # (two idle plugs are not twins)
            # about the same total (a twin read by another integration can sit a few percent lower) and the same hour by hour
            vals = [theirs[h] for h in hours if mine.get(h, 0.0) >= 0.02 and theirs.get(h, 0.0) >= 0.02]
            varied = bool(vals) and max(vals) >= 1.5 * min(vals)           # hours of different size matching one by one is hard to be chance
            if top >= 0.2 and busy >= (4 if top >= 0.5 and varied else 6) and abs(total - top) <= 0.10 * top + 0.05 and same >= 0.9 * len(hours):
                break
        else:
            keep.append(cid)
    return keep


def metered_overclaim(event_kwh: float, device_kwh: float) -> bool:
    """Whether an event named after a measured device claims more energy than the device itself drew in that time."""
    return event_kwh > METERED_OVER[0] * device_kwh + METERED_OVER[1]


def never_one_load(cyc: Cycle, fine: list[list[dict]], hours: list[list[dict]]) -> bool:
    """Whether the meter's figures per phase ({start, min, mean, max} in W) rule out that this event was one steady load.

    With 5-minute figures: in most of the periods wholly inside it, most of its phases were at some moment below half its
    power. With hourly ones: the hour's energy cannot hold the event's and, outside it, the hour's lowest reading.
    """
    dp = [abs(x) for x in cyc.dp][:len(hours)] if len(hours) == 3 else [cyc.total_w]
    lines = sorted(active_lines(dp))
    if not lines or max(lines) >= len(hours):
        return False
    periods: dict[float, int] = {}
    for i in lines:
        for r in fine[i]:
            if r["start"] >= cyc.start + 60 and r["start"] + 300 <= cyc.end - 60:
                periods[r["start"]] = periods.get(r["start"], 0) + (1 if r["min"] < 0.5 * dp[i] else 0)
    if len(periods) >= LONG_FINE_MIN:
        return 2 * sum(2 * n > len(lines) for n in periods.values()) > len(periods)
    by_hour = [{r["start"]: r for r in hours[i]} for i in lines]
    for t in set.intersection(*(set(h) for h in by_hour)):
        on = min(cyc.end, t + 3600) - max(cyc.start, t)
        rows = [h[t] for h in by_hour]
        if on < LONG_COVER_S or any(r["min"] < 0 for r in rows):        # (the sun may carry it: proves nothing)
            continue
        need = sum(dp[i] * on + max(0.0, r["min"]) * (3600 - on) for i, r in zip(lines, rows))
        if need > (1 + LONG_MARGIN) * sum(r["mean"] for r in rows) * 3600:
            return True
    return False


def subtract(p: list[float], groups: list[list[float]]) -> list[float]:
    """The main meter's power less its group circuits' (3-phase each): phase by phase, or from one total."""
    out = list(p)
    for g in groups:
        if len(out) == 3:
            out = [out[i] - g[i] for i in range(3)]
        else:
            out[0] -= sum(g)
    return out


MODEL_FILE = f"{DOMAIN}_appliance_model.json"
HAN_MODEL_FILE = "cozify_han_appliance_model.json"      # where the Cozify HAN integration read it from


def _load_model(path: str, fallback: str | None = None) -> Model | None:
    """Load the trained model if the user has put one in the config folder."""
    for candidate in (path, fallback):
        if not candidate:
            continue
        try:
            m = Model.load(candidate)
        except FileNotFoundError:
            continue
        except Exception as err:  # bad file must never break the integration
            _LOGGER.warning("Ignoring appliance model %s: %s", candidate, err)
            return None
        _LOGGER.info("Loaded appliance model (%s classes)", len(m.classes))
        return m
    return None


def db_path(hass: HomeAssistant, entry_id: str) -> str:
    """Each entry has its own learning database, so one can never clean up another's appliances."""
    return hass.config.path(f".storage/{DOMAIN}_appliances_{entry_id}.db")


async def async_setup_nilm(hass: HomeAssistant, entry, meter: Meter) -> NilmRuntime | None:
    """Start the learning of one meter (entry: its learning.Learning); each has its own database."""
    store = rt = None
    try:
        path = db_path(hass, entry.entry_id)
        store = await hass.async_add_executor_job(Store, path)
        model = await hass.async_add_executor_job(
            _load_model, hass.config.path(MODEL_FILE), hass.config.path(HAN_MODEL_FILE))
        # Building the engine reads the seed library and the local database: keep it off the event loop.
        rt = await hass.async_add_executor_job(NilmRuntime, hass, entry, store, model, meter)
        rt.start()
        await hass.async_add_executor_job(rt.purge_stale_hints)
        await hass.async_add_executor_job(rt.refresh_stats)
        rt.async_auto_pick()
    except Exception:  # a broken database must not leave the entry half set up
        _LOGGER.exception("Appliance learning could not start")
        try:
            if rt is not None:
                await rt.async_stop()
            elif store is not None:
                await hass.async_add_executor_job(store.close)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Cleaning up after the failed start failed too", exc_info=True)
        return None
    entry.runtime_data.nilm = rt
    return rt

@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register the appliance learning actions once, when the integration loads.

    The runtime is replaced every time an entry reloads (e.g. after changing options), so the actions
    look it up at call time and refuse when learning is not on. Each meter learns on its own (cycle ids are
    per meter): `entry_id` names the meter's learning (learning.py, its key); without it, the main meter's.
    """
    from .questions import async_setup as async_setup_questions
    async_setup_questions(hass)      # the buttons of the notifications are answered here
    def _runtime(call: ServiceCall) -> NilmRuntime:
        from .learning import ROLE_MAIN, get, roles

        if key := call.data.get("entry_id"):
            learning = get(hass, key)
            rt = getattr(getattr(learning, "runtime_data", None), "nilm", None)
            if not isinstance(rt, NilmRuntime):
                # a dashboard names its meter: one whose learning is off must not start it on another
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="other_entry")
            return rt
        # the main meter's, and only the main meter's: a group circuit must not answer in its place
        main = next((k for k, role in roles(hass).items() if role == ROLE_MAIN), None)
        rt = getattr(getattr(get(hass, main), "runtime_data", None), "nilm", None)
        if not isinstance(rt, NilmRuntime):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_running")
        return rt

    async def _cycle(cur: NilmRuntime, cycle_id: int) -> None:
        """An action on an event that does not exist must fail, not do nothing."""
        if await hass.async_add_executor_job(cur.store.get_cycle, cycle_id) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_cycle",
                                         translation_placeholders={"cycle_id": str(cycle_id)})

    async def _label(call: ServiceCall) -> None:
        cur = _runtime(call)
        await _cycle(cur, call.data["cycle_id"])
        await hass.async_add_executor_job(
            cur.engine.label, call.data["cycle_id"], call.data["name"], call.data["category"])
        await hass.async_add_executor_job(cur._log_teaching, "service", call.data["name"], [call.data["cycle_id"]])
        await cur.async_appliances_changed()

    async def _ignore(call: ServiceCall) -> None:
        cur = _runtime(call)
        await _cycle(cur, call.data["cycle_id"])
        await hass.async_add_executor_job(cur.store.ignore, call.data["cycle_id"])
        await hass.async_add_executor_job(cur.refresh_stats)
        for ent in cur.listeners:
            ent.async_write_ha_state()

    async def _history(call: ServiceCall) -> ServiceResponse:
        cur = _runtime(call)
        return await cur.async_learn_from_history(
            call.data["days"], call.data.get("phase_entities"))

    async def _export(call: ServiceCall) -> ServiceResponse:
        cur = _runtime(call)
        days = call.data.get("days")
        since = _now() - days * 86400 if days else 0.0
        total, rows = await hass.async_add_executor_job(
            cur.store.export_cycles, since, call.data["offset"], call.data["limit"])
        return {"total": total, "offset": call.data["offset"], "columns": list(cur.store.EXPORT_COLS),
                "rows": rows, "household": household.summary(cur.entry.options),
                "described": describe.summary(appliance_list.described(cur.entry.options)),
                "big_steps": list(cur.big_steps),
                "run_columns": ["name", "start", "end", "pulses", "on_seconds", "wh"],
                "runs": await hass.async_add_executor_job(cur.usage_runs, since),
                "measured": sorted(cur.metered_appliances()),
                "hints": await hass.async_add_executor_job(cur.hint_rows)}

    async def _recalculate(call: ServiceCall) -> ServiceResponse:
        cur = _runtime(call)
        return await cur.async_recalculate_costs(call.data.get("start_date"), call.data.get("end_date"),
                                                 call.data.get("prices"), call.data["dry_run"], call.data.get("restore"))

    async def _contribute(call: ServiceCall) -> ServiceResponse:
        return await async_export(hass, _runtime(call))

    async def _import_teaching(call: ServiceCall) -> ServiceResponse:
        return await _runtime(call).async_share_teaching(import_production=True)

    if not hass.services.has_service(DOMAIN, "import_teaching"):
        hass.services.async_register(DOMAIN, "import_teaching", _import_teaching,
                                     vol.Schema({vol.Optional("entry_id"): cv.string}),
                                     supports_response=SupportsResponse.ONLY)
    async def _teach_production(call: ServiceCall) -> ServiceResponse:
        return await _runtime(call).async_teach_production()

    async def _teaching_status(call: ServiceCall) -> ServiceResponse:
        return await _runtime(call).async_teaching_status()

    if not hass.services.has_service(DOMAIN, "teaching_status"):
        hass.services.async_register(DOMAIN, "teaching_status", _teaching_status,
                                     vol.Schema({vol.Optional("entry_id"): cv.string}),
                                     supports_response=SupportsResponse.ONLY)
    async def _always_on_get(call: ServiceCall) -> ServiceResponse:
        return _runtime(call).always_on_view()

    async def _always_on_set(call: ServiceCall) -> ServiceResponse:
        d = call.data
        return await _runtime(call).async_always_on_set(d["key"], d.get("state"), d.get("watts"), d.get("name"),
                                                         bool(d.get("own")))

    if not hass.services.has_service(DOMAIN, "always_on"):
        hass.services.async_register(DOMAIN, "always_on", _always_on_get, vol.Schema({vol.Optional("entry_id"): cv.string}),
                                     supports_response=SupportsResponse.ONLY)
        hass.services.async_register(
            DOMAIN, "always_on_set", _always_on_set,
            vol.Schema({vol.Required("key"): cv.string, vol.Optional("state"): vol.In(["confirmed", "removed", "proposed"]),
                        vol.Optional("watts"): vol.Any(None, "", vol.Coerce(float)), vol.Optional("name"): cv.string,
                        vol.Optional("own"): cv.boolean, vol.Optional("entry_id"): cv.string}),
            supports_response=SupportsResponse.ONLY)
    async def _unlabel(call: ServiceCall) -> ServiceResponse:
        ids = call.data["cycle_id"]
        return await _runtime(call).async_unlabel([ids] if isinstance(ids, int) else list(ids))

    if not hass.services.has_service(DOMAIN, "unlabel_cycle"):
        hass.services.async_register(
            DOMAIN, "unlabel_cycle", _unlabel,
            vol.Schema({vol.Required("cycle_id"): vol.Any(vol.Coerce(int), [vol.Coerce(int)]), vol.Optional("entry_id"): cv.string}),
            supports_response=SupportsResponse.ONLY)
    async def _forget_teaching(call: ServiceCall) -> ServiceResponse:
        return await _runtime(call).async_forget_teaching(call.data["name"].strip())

    if not hass.services.has_service(DOMAIN, "forget_teaching"):
        hass.services.async_register(DOMAIN, "forget_teaching", _forget_teaching,
                                     vol.Schema({vol.Required("name"): cv.string, vol.Optional("entry_id"): cv.string}),
                                     supports_response=SupportsResponse.ONLY)
    if not hass.services.has_service(DOMAIN, "teach_production"):
        hass.services.async_register(DOMAIN, "teach_production", _teach_production,
                                     vol.Schema({vol.Optional("entry_id"): cv.string}),
                                     supports_response=SupportsResponse.ONLY)
    if not hass.services.has_service(DOMAIN, "export_signatures"):
        hass.services.async_register(DOMAIN, "export_signatures", _contribute,
                                     vol.Schema({vol.Optional("entry_id"): cv.string}),
                                     supports_response=SupportsResponse.ONLY)
    async def _answer_same(call: ServiceCall) -> None:
        cur = _runtime(call)
        await cur.async_answer_same(call.data["device"], call.data["appliance"], call.data["answer"])

    if not hass.services.has_service(DOMAIN, "answer_same_appliance"):
        hass.services.async_register(DOMAIN, "answer_same_appliance", _answer_same, SERVICE_ANSWER_SAME)
    if not hass.services.has_service(DOMAIN, "label_cycle"):
        hass.services.async_register(DOMAIN, "label_cycle", _label, SERVICE_LABEL)
        hass.services.async_register(DOMAIN, "ignore_cycle", _ignore, SERVICE_IGNORE)
    if not hass.services.has_service(DOMAIN, "learn_from_history"):
        hass.services.async_register(DOMAIN, "learn_from_history", _history, SERVICE_HISTORY,
                                     supports_response=SupportsResponse.OPTIONAL)
    async def _appliances(call: ServiceCall) -> ServiceResponse:
        # read from the options, so it answers also when the learning is off
        from .learning import ROLE_MAIN, get, roles

        key = call.data.get("entry_id") or next((k for k, role in roles(hass).items() if role == ROLE_MAIN), None)
        learning = get(hass, key)
        if learning is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_running")
        found = appliance_list.public(learning.options)
        return {"count": len(found), "appliances": found}

    if not hass.services.has_service(DOMAIN, "get_appliances"):
        hass.services.async_register(DOMAIN, "get_appliances", _appliances,
                                     vol.Schema({vol.Optional("entry_id"): cv.string}),
                                     supports_response=SupportsResponse.ONLY)
    if not hass.services.has_service(DOMAIN, "recalculate_costs"):
        from homeassistant.helpers.service import async_register_admin_service
        async_register_admin_service(hass, DOMAIN, "recalculate_costs", _recalculate, SERVICE_RECALCULATE,
                                     supports_response=SupportsResponse.ONLY)
    if not hass.services.has_service(DOMAIN, "export_cycles"):
        hass.services.async_register(DOMAIN, "export_cycles", _export, SERVICE_EXPORT,
                                     supports_response=SupportsResponse.ONLY)
