"""What the AI chat remembers: its conversations and the facts the owner has told it.

A conversation belongs to a question, not to the moment: one for each unnamed event, one for each group of
similar events. A group is recognised by its events, so a new event joining it (which changes its newest event)
does not lose the conversation. Conversations and facts are kept in the learning's own database, so they survive a
reload and a restart. A long conversation is folded: the oldest turns become a short summary made of whole
sentences, never a text cut in the middle of a word.

A fact is something the owner says about their home ("the dehumidifier is in the cellar") or about a time
("nobody was home for the last 36 hours"). It is kept at once, shown to the owner with an Undo, and used in later
answers: a lasting fact always, a fact with a period only for events that happened inside that period. The
owner can read, change and delete all of them in Settings.
"""
from __future__ import annotations

import re
import time
from datetime import datetime

NOTE_CHATS = "chats"
NOTE_MEMORY = "memory"
NOTE_AI_HOME = "ai_home"        # the Yes or No to looking at the home, and for which provider
KEEP_TURNS = 12            # turns kept in full; older ones are folded into the summary
SEND_TURNS = 8             # turns the AI is shown in full
MAX_TURN_CHARS = 900       # one sentence or reply, shortened at a sentence end
SUMMARY_CHARS = 1400
MAX_THREADS = 40
MAX_AGE_S = 45 * 86400
MAX_IDS = 80
MAX_REJECTED = 20
MAX_FACTS = 60
MAX_FACT_CHARS = 240
VIEW_TURNS = 6             # turns in the state attribute (the whole conversation comes over the websocket)
VIEW_CHARS = 5000          # the attribute never grows beyond this (Home Assistant's limit is 16 KB for all of them)

_SENTENCE = re.compile(r"(?<=[.!?…])\s+")


def clip(text, limit: int) -> str:
    """The text shortened to `limit` characters at a sentence end (or a word end when one sentence is too long)."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    out = ""
    for sentence in _SENTENCE.split(text):
        if len(out) + len(sentence) + (1 if out else 0) > limit:
            break
        out = f"{out} {sentence}".strip()
    if out:
        return out
    cut = text[: limit - 1].rsplit(" ", 1)[0]
    return f"{cut or text[: limit - 1]}…"


def first_sentence(text, limit: int = 160) -> str:
    return clip(_SENTENCE.split(" ".join(str(text or "").split()))[0], limit)


def _tail(text: str, limit: int) -> str:
    """The newest whole sentences of the text that fit: the oldest go first."""
    sentences = _SENTENCE.split(text)
    out: list[str] = []
    size = 0
    for sentence in reversed(sentences):
        if size + len(sentence) + 1 > limit:
            break
        out.insert(0, sentence)
        size += len(sentence) + 1
    return " ".join(out)


class Chats:
    """The conversations, one for each question."""

    def __init__(self, data: dict | None, now: float | None = None) -> None:
        data = data or {}
        self.threads: list[dict] = [t for t in data.get("threads", []) if isinstance(t, dict)]
        self._n = int(data.get("n", 0))
        self._prune(now or time.time())

    def dump(self) -> dict:
        return {"threads": self.threads, "n": self._n}

    def _prune(self, now: float) -> None:
        self.threads = [t for t in self.threads if now - t.get("at", 0) < MAX_AGE_S]
        self.threads = sorted(self.threads, key=lambda t: -t.get("at", 0))[:MAX_THREADS]

    def find(self, ids: list[int], group: bool) -> dict | None:
        """The conversation of this question: for one event, the one about that event; for a group, the one whose
        events overlap the group's most (a group gains and loses events as the days go by)."""
        mine = set(ids)
        best, best_overlap = None, 0
        for t in self.threads:
            if bool(t.get("group")) != bool(group):
                continue
            overlap = len(mine & set(t.get("ids") or []))
            if overlap > best_overlap or (overlap and overlap == best_overlap and best and t.get("at", 0) > best.get("at", 0)):
                best, best_overlap = t, overlap
        return best

    def thread(self, ids: list[int], group: bool, now: float | None = None) -> dict:
        """The conversation of this question, made when there is none yet. Its events are brought up to date."""
        now = now or time.time()
        t = self.find(ids, group)
        if t is None:
            self._n += 1
            t = {"id": f"t{self._n}", "group": bool(group), "ids": [], "turns": [], "summary": "", "rejected": [], "at": now}
            self.threads.append(t)
        merged = list(dict.fromkeys([*ids, *(t.get("ids") or [])]))
        t["ids"] = merged[:MAX_IDS]
        return t

    def about(self, name: str, now: float | None = None) -> dict:
        """The conversation about one of the owner's appliances, apart from those about events; made when there is none."""
        for t in self.threads:
            if t.get("app") == name:
                return t
        self._n += 1
        t = {"id": f"t{self._n}", "group": False, "ids": [], "turns": [], "summary": "", "rejected": [],
             "at": now or time.time(), "app": name}
        self.threads.append(t)
        return t

    def add(self, t: dict, question: str, answer: str, now: float | None = None) -> None:
        now = now or time.time()
        t["turns"].append([now, clip(question, MAX_TURN_CHARS), clip(answer, MAX_TURN_CHARS)])
        t["at"] = now
        if len(t["turns"]) > KEEP_TURNS:
            old, t["turns"] = t["turns"][:-SEND_TURNS], t["turns"][-SEND_TURNS:]
            fold = " ".join(f"The owner asked: {first_sentence(q)} I said: {first_sentence(a)}" for _t, q, a in old)
            t["summary"] = _tail(f"{t.get('summary', '')} {fold}".strip(), SUMMARY_CHARS)
        self._prune(now)

    def others(self, mine: dict | None, names: list[str], limit: int = 6, chars: int = 200) -> list[dict]:
        """What was said in the other conversations about the same appliances (one memory of the home, not one per box): the newest turns
        of the other threads that are about one of these names or mention one, as {"about", "at", "owner", "you"}. Bounded."""
        want = [n.lower() for n in names if n]
        if not want:
            return []
        found = []
        for t in self.threads:
            if t is mine:
                continue
            app = str(t.get("app") or "")
            for at, q, a in (t.get("turns") or [])[-4:]:
                low = f"{q} {a}".lower()
                if app.lower() in want or any(n in low for n in want):
                    found.append({"about": app or ("a group of events" if t.get("group") else "an event"), "at": at, "owner": clip(q, chars), "you": clip(a, chars)})
        return sorted(found, key=lambda x: -x["at"])[:limit]

    def rule_out(self, t: dict, names: list[str]) -> None:
        for n in names:
            if n and n.lower() not in {x.lower() for x in t["rejected"]}:
                t["rejected"].append(n)
        t["rejected"] = t["rejected"][-MAX_REJECTED:]

    def clear(self, t: dict) -> None:
        t["turns"], t["summary"], t["rejected"] = [], "", []

    @staticmethod
    def shown_to_ai(t: dict | None) -> dict:
        """What the AI is shown of the conversation: the summary of the old part and the last turns in full."""
        if not t:
            return {"summary": "", "turns": []}
        return {"summary": t.get("summary", ""), "turns": [[q, a] for _t, q, a in t["turns"][-SEND_TURNS:]]}

    @staticmethod
    def view(t: dict | None) -> tuple[list[dict], int]:
        """The last turns for the state attribute, kept small, and how many there are in all."""
        if not t:
            return [], 0
        rows = [{"q": q, "a": a} for _t, q, a in t["turns"][-VIEW_TURNS:]]
        size = lambda: sum(len(r["q"]) + len(r["a"]) for r in rows)      # noqa: E731
        if size() > VIEW_CHARS:
            rows = [{"q": clip(r["q"], 300), "a": clip(r["a"], 500)} for r in rows]
        while len(rows) > 1 and size() > VIEW_CHARS:
            rows = rows[1:]
        return rows, len(t["turns"])

    @staticmethod
    def full(t: dict | None) -> list[dict]:
        return [{"q": q, "a": a} for _t, q, a in (t or {}).get("turns", [])]


_PERIOD = re.compile(r"^\s*([^|]*?)\s*\.\.\s*([^|]*?)\s*\|\s*(.+)$", re.S)
_AGO = re.compile(r"^-?\s*(\d+(?:[.,]\d+)?)\s*(min|minutes?|m|h|hours?|d|days?)\s*(?:ago)?$", re.I)
_UNIT = {"m": 60, "mi": 60, "h": 3600, "d": 86400}
_UNCLEAR = object()


def _when(text: str, now: float, tz):
    """One end of a period: seconds since 1970, None when the end is open, or _UNCLEAR when it cannot be read. Written
    as "now", as a time before now ("-36h", "-2d", "-90min", "36 hours ago") or as a local time (2026-12-24T20:50);
    angle brackets around it are ignored. The sums are done here, from the time of the message."""
    text = re.sub(r"[<>`]", "", text or "").strip()
    if not text:
        return None
    if text.lower() == "now":
        return now
    m = _AGO.match(text)
    if m:
        unit = m.group(2).lower()
        return now - float(m.group(1).replace(",", ".")) * _UNIT["mi" if unit.startswith("mi") else unit[0]]
    try:
        d = datetime.fromisoformat(text.replace(" ", "T", 1) if re.match(r"^\d{4}-\d{2}-\d{2} \d", text) else text)
    except ValueError:
        return _UNCLEAR
    if d.tzinfo is None:
        d = d.replace(tzinfo=tz) if tz else d
    return d.timestamp()


def parse_fact(raw: str, now: float | None = None, tz=None) -> dict | None:
    """A fact the AI read out of the owner's words: "FROM..TO | sentence" for a time-limited one or just the sentence
    for a lasting one (see _when for how a time is written; either end may be empty). A period that cannot be read
    keeps the fact but marks it "unclear": it is never stored as a lasting fact, and the chat asks when it was."""
    now = now or time.time()
    raw = " ".join(str(raw or "").split())
    m = _PERIOD.match(raw)
    unclear = False
    if m:
        frm, to, text = _when(m.group(1), now, tz), _when(m.group(2), now, tz), m.group(3)
        if frm is _UNCLEAR or to is _UNCLEAR or (frm is None and to is None):
            frm = to = None
            unclear = True
        elif frm is not None and to is not None and to < frm:
            frm, to = to, frm
    else:
        if re.match(r"^[^|]*\.\.[^|]*\|\s*$", raw):         # a period and no fact
            return None
        frm = to = None
        text = raw
    text = clip(re.sub(r"[<>`]", "", text), MAX_FACT_CHARS)
    if not text:
        return None
    out = {"text": text, "from": frm, "to": to}
    if unclear:
        out["unclear"] = True
    return out


def _plain_fact(text: str) -> str:
    """The words of a fact without anything in brackets (entity names, "(dev)"), case and spacing: two facts with the same words are one."""
    text = str(text or "")
    while True:
        cut = re.sub(r"\([^()]*\)", " ", text)
        if cut == text:
            break
        text = cut
    return re.sub(r"[^\w]+", " ", text.casefold()).strip()          # punctuation and spacing do not make a different fact


def _words(text: str) -> set[str]:
    return {w for w in _plain_fact(text).split() if len(w) > 2}


def merge_facts(facts: list[str], now: float, tz) -> list[str]:
    """One statement is one fact. The AI sometimes writes the same statement twice (once as a general sentence, once with its time window
    and the appliance's name): of two facts that share most of their words, the one with a window is kept (the longer, when both or neither have
    one) and the other is dropped. Facts that say different things stay."""
    items = []
    for f in facts:
        p = parse_fact(f, now, tz)
        items.append({"fact": f, "words": _words(p["text"] if p else f), "timed": bool(p and (p["from"] is not None or p["to"] is not None) and not p.get("unclear"))})
    keep = [True] * len(items)
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            small = min(len(a["words"]), len(b["words"]))
            if not (keep[i] and keep[j]) or not small or len(a["words"] & b["words"]) / small < SAME_STATEMENT:
                continue
            worse = j if (a["timed"], len(a["fact"])) >= (b["timed"], len(b["fact"])) else i
            keep[worse] = False
    return [it["fact"] for it, k in zip(items, keep) if k]


SAME_STATEMENT = 0.6        # the share of the shorter fact's words that the other has too: the same statement


class Memory:
    """The facts the owner has told the chat."""

    def __init__(self, data: dict | None, legacy: list[str] | None = None) -> None:
        data = data or {}
        self.facts: list[dict] = [f for f in data.get("facts", []) if isinstance(f, dict) and f.get("text")]
        self._n = int(data.get("n", len(self.facts)))
        for text in legacy or []:                       # facts kept by an earlier version are lasting ones
            if text and text.lower() not in {f["text"].lower() for f in self.facts}:
                self._n += 1
                self.facts.append({"id": f"f{self._n}", "text": text, "from": None, "to": None, "at": 0})

    def dump(self) -> dict:
        return {"facts": self.facts, "n": self._n}

    def add(self, fact: dict, now: float | None = None) -> tuple[dict, bool]:
        """Keep a fact; (the fact, whether it is new). A fact that says the same once names in brackets and "(dev)" are left out
        is the one already kept; nothing already stored is changed or removed."""
        same = _plain_fact(fact["text"])
        for f in self.facts:
            if f.get("from") == fact.get("from") and f.get("to") == fact.get("to") and (
                    f["text"].lower() == fact["text"].lower() or _plain_fact(f["text"]) == same):
                return f, False
        self._n += 1
        row = {"id": f"f{self._n}", "text": fact["text"], "from": fact.get("from"), "to": fact.get("to"), "at": now or time.time()}
        if fact.get("unclear"):
            row["unclear"] = True
        self.facts.append(row)
        self.facts = self.facts[-MAX_FACTS:]
        return row, True

    def remove(self, fid: str) -> bool:
        before = len(self.facts)
        self.facts = [f for f in self.facts if f["id"] != fid]
        return len(self.facts) < before

    def edit(self, fid: str, text: str | None = None, frm=..., to=...) -> bool:
        for f in self.facts:
            if f["id"] == fid:
                if text is not None and text.strip():
                    f["text"] = clip(re.sub(r"[<>`]", "", text), MAX_FACT_CHARS)
                if frm is not ...:
                    f["from"] = frm
                if to is not ...:
                    f["to"] = to
                if frm is not ... or to is not ...:
                    f.pop("unclear", None)          # the owner has now said when
                return True
        return False

    def relevant(self, times: list[float]) -> list[dict]:
        """The facts that apply to events at these times: lasting ones always, one with a period only when an event
        happened inside it (open at one end: from then on, or until then)."""
        out = []
        for f in self.facts:
            frm, to = f.get("from"), f.get("to")
            if frm is None and to is None:
                out.append(f)
            elif any((frm is None or t >= frm) and (to is None or t <= to) for t in times):
                out.append(f)
        return out


def period_text(f: dict, fmt) -> str:
    """The period of a fact in words for the AI and for Settings ('' for a lasting fact)."""
    frm, to = f.get("from"), f.get("to")
    if f.get("unclear"):
        return "time not clear"
    if frm is None and to is None:
        return ""
    if frm is None:
        return f"until {fmt(to)}"
    if to is None:
        return f"from {fmt(frm)}"
    return f"{fmt(frm)} to {fmt(to)}"
