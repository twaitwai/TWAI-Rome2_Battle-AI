"""twai_combatstate.py - H1 + B2a (merged): combat state level 1..5 and break score 0..100 per unit, own and enemy
(switch H1_ON in twai_tactics.py).

Owner rules (owner 17.11., twai_dev/docs/Entscheidungen_BlockA.md "H1 + B2a"):
- Levels: 1 ready (no contact), 2 engaged (enemy within 28 m or under_fire), 3 worn (25 % men lost or fatigue level
  4+), 4 wavering (50 % lost, or 10 % lost in the last 10 s in melee, or rallied after a rout), 5 broken (routing).
- Start strength = men at the first tick a unit is seen. Json morale does not shift thresholds. Same rules for enemies.
- Break score 0..100: 30 loss rate over 25 s, 25 men lost, 20 fatigue, 15 flanked or rear contact, 10 json morale
  inverted. Enemy scored from visible losses only. Bands 0-39 steady, 40-69 shaken, 70-89 near break, 90+ about to
  rout. After a rally +20 for 60 s.
- Only computes and notes, no orders.

Reuse: twai_relief2 (loss rate window R2_WINDOW_S = 25 s and _rate for own units, flanked() for flank or rear contact
by the H6 angles), twai_fatigue (contact distance MELEE_M, tac.fatigue.level). The relief score and the general's
wavering estimate in twai_relief2 use other weights and thresholds (40/20/15/10/15, 60 % and 6 men), so this module
composes the owner's score from the shared parts instead of calling score() / wavering() directly.

Scale anchors (not given by the owner, tied to his thresholds): the loss rate share is full at RATE_FULL percent per
minute (= 10 % in 10 s, the wavering burst), the men lost share is full at 50 % lost (the wavering level), fatigue is
level / 5, morale is inverted within the min..max of all morale values in the unit json.

Enemy units: start strength, losses and contact only from visible ticks; an enemy out of sight keeps its last record.
No import of twai_tactics (it imports this module).
"""
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_fatigue as FA
import twai_moralemem as MM   # MOR1: real morale from game memory (MM.MOR1_ON)
import twai_morx as MX        # MORX: score_off for decisions that send a unit off the map (MX.MORX_ON)
import twai_relief2 as R2

CONTACT_M = FA.MELEE_M       # enemy this close (centroid) = contact (engaged, melee)
WORN_LOST = 0.25             # level 3: this share of the start men lost ...
WORN_FAT = 4.0               # ... or fatigue level at or above this
WAVER_LOST = 0.50            # level 4: this share lost ...
WAVER_BURST = 0.10           # ... or this share lost in the last WAVER_BURST_S s while in contact ...
WAVER_BURST_S = 10
RALLY_S = 60                 # ... or rallied after a rout within this many seconds; also the score bonus window
RALLY_BONUS = 20.0
RATE_S = getattr(R2, "R2_WINDOW_S", 25)   # loss rate window (25 s); getattr: R2 may be half imported (circular import)
RATE_FULL = WAVER_BURST * 100.0 * 60.0 / WAVER_BURST_S   # percent per minute that gives the full rate share (60)
LOST_FULL = WAVER_LOST       # men lost share is full at this share lost
W_RATE, W_LOST, W_FAT, W_FLANK, W_MORALE = 30.0, 25.0, 20.0, 15.0, 10.0
FAT_MAX = 5.0
HIST_N = 40                  # visible men history length per enemy (ticks)
VIS_GAP_S = 2                # an enemy unseen for longer than this restarts its visible men history
LABELS = {1: "ready", 2: "engaged", 3: "worn", 4: "wavering", 5: "broken"}
BANDS = ((90, "about to rout"), (70, "near break"), (40, "shaken"), (0, "steady"))
LOG_LEVEL = 3                # log own and enemy level rises to this level or above (once per change)
LOG_SCORE = 70               # log band rises to this score or above

_MORALE = {}                 # id(db) -> (min, max) of the json morale values


def band_of(score):
    for lo, name in BANDS:
        if score >= lo:
            return name
    return BANDS[-1][1]


def _floor(score):
    """Lower bound of the band of score (0, 40, 70 or 90)."""
    for lo, _ in BANDS:
        if score >= lo:
            return lo
    return 0


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def morale_range(db):
    """(min, max) of the morale values in the unit json, computed once per database."""
    key = id(db)
    if key not in _MORALE:
        vals = []
        for d in (getattr(db, "data", None) or {}).values():
            m = _num(d.get("morale")) if isinstance(d, dict) else None
            if m is not None:
                vals.append(m)
        _MORALE[key] = (min(vals), max(vals)) if vals else None
    return _MORALE[key]


def morale_share(tac, u):
    """0 (highest json morale) .. 1 (lowest); 0 when the value or the range is missing."""
    db = getattr(tac, "db", None)
    if db is None:
        return 0.0
    try:
        m = _num((db.get(u["type"]) or {}).get("morale"))
    except Exception:  # noqa
        m = None
    rng = morale_range(db)
    if m is None or rng is None or rng[1] <= rng[0]:
        return 0.0
    return max(0.0, min(1.0, (rng[1] - m) / (rng[1] - rng[0])))


def _clamp(v):
    return max(0.0, min(1.0, v))


def _fat(tac, uid):
    f = getattr(tac, "fatigue", None)
    try:
        v = f.level(uid) if f is not None else None
    except Exception:  # noqa
        v = None
    return _num(v) or 0.0


def _hloss(h, now, span):
    """Men lost over span seconds in a (tick, men) history (same rule as Tactician.losses)."""
    old = [m for t, m in h if now - t >= span]
    if not old or not h:
        return 0
    return max(0, old[-1] - h[-1][1])


def _seen(u):
    return u["side"] == "A" or (u.get("visible") is not False and not u.get("hidden"))


class _Rec:
    __slots__ = ("start", "level", "score", "facts", "routed", "rally_at", "tick", "est", "mem", "off")

    def __init__(self, men, tick):
        self.start = max(1, men)
        self.level, self.score, self.facts = 1, 0, {}
        self.routed, self.rally_at, self.tick = False, None, tick
        self.est, self.mem, self.off = 0, False, 0   # MORX: pure estimate score, memory morale used, score for off-map rules


class CombatState:
    def __init__(self):
        self.mem = {}        # uid -> _Rec
        self.vis = {}        # enemy uid -> [(tick, men)] of visible ticks
        self.last_tick = None

    def reset(self):
        self.mem, self.vis, self.last_tick = {}, {}, None

    # ---- per tick -----------------------------------------------------------------
    def update(self, tac, st):
        now = st.get("tick")
        if now is None:
            return
        if self.last_tick is not None and now < self.last_tick:
            self.reset()
        self.last_tick = now
        units = [u for u in st.get("units") or [] if u.get("kind") != "ship" and (u.get("men") or 0) > 0]
        seen = [u for u in units if _seen(u)]
        fighters = {"A": [], "E": []}
        for u in seen:
            if not u.get("routing") and u["side"] in fighters:
                fighters[u["side"]].append(u)
        for u in seen:
            uid = u["id"]
            if u["side"] != "A":
                h = self.vis.setdefault(uid, [])
                if h and now - h[-1][0] > SPD.window(tac, VIS_GAP_S):   # SPD1
                    del h[:]          # back in sight: loss windows restart (no losses bridged over a gap)
                h.append((now, u["men"]))
                if len(h) > HIST_N:
                    del h[:len(h) - HIST_N]
            rec = self.mem.get(uid)
            if rec is None:
                rec = self.mem[uid] = _Rec(u["men"], now)
            other = fighters["E" if u["side"] == "A" else "A"]
            near = [e for e in other if abs(e["x"] - u["x"]) <= CONTACT_M and abs(e["z"] - u["z"]) <= CONTACT_M
                    and math.hypot(e["x"] - u["x"], e["z"] - u["z"]) <= CONTACT_M]
            self._eval(tac, u, rec, near, now)

    def _losses(self, tac, u, now, span):
        if u["side"] == "A":
            return tac.losses(u["id"], now, span)
        return _hloss(self.vis.get(u["id"]) or [], now, span)

    def _rate(self, tac, u, now):
        """Losses in percent of the men per minute over RATE_S (own: twai_relief2._rate; enemy: visible ticks)."""
        if u["side"] == "A":
            return R2._rate(tac, [u], now)
        lost = self._losses(tac, u, now, RATE_S)
        base = u["men"] + lost
        return 100.0 * lost / base * 60.0 / RATE_S if base > 0 else 0.0

    def _eval(self, tac, u, rec, near, now):
        uid = u["id"]
        routing = bool(u.get("routing"))
        if rec.routed and not routing:
            rec.rally_at = now
        rec.routed = routing
        rallied = rec.rally_at is not None and now - rec.rally_at < RALLY_S
        lost = _clamp(1.0 - u["men"] / float(rec.start))
        fat = _fat(tac, uid)
        contact = bool(near)
        burst = self._losses(tac, u, now, WAVER_BURST_S) / float(rec.start) if contact else 0.0
        rate = self._rate(tac, u, now)
        try:
            flank = contact and R2.flanked(u, near)
        except Exception:  # noqa
            flank = False
        if routing:
            level = 5
        elif lost >= WAVER_LOST or burst >= WAVER_BURST or rallied:
            level = 4
        elif lost >= WORN_LOST or fat >= WORN_FAT:
            level = 3
        elif contact or u.get("under_fire"):
            level = 2
        else:
            level = 1
        used = False
        if routing:
            score = est = 100.0
        else:
            score = (W_RATE * _clamp(rate / RATE_FULL) + W_LOST * _clamp(lost / LOST_FULL)
                     + W_FAT * _clamp(fat / FAT_MAX) + (W_FLANK if flank else 0.0)
                     + W_MORALE * morale_share(tac, u) + (RALLY_BONUS if rallied else 0.0))
            est = score
            if MM.MOR1_ON:
                score = MM.blend(tac, u, score)   # MOR1: fresh memory morale, else the estimate unchanged
                used = MM.applied(tac, uid)
        score = int(round(min(100.0, max(0.0, score))))
        old_level, old_floor = rec.level, _floor(rec.score)
        rec.level, rec.score, rec.tick = level, score, now
        rec.est, rec.mem = int(round(min(100.0, max(0.0, est)))), used   # MORX (e): off-map rules need the game's rout signal
        rec.off = score if (not used or not MX.MORX_ON or routing or MM.rout_flag(tac, uid)) else rec.est
        rec.facts = {"rate": round(rate, 1), "lost": round(lost, 2), "burst": round(burst, 2), "fatigue": fat,
                     "flank": bool(flank), "contact": [e["id"] for e in near], "rallied": rallied}
        if (level > old_level and level >= LOG_LEVEL) or (score >= LOG_SCORE and _floor(score) > old_floor):
            self._log(tac, uid, rec)   # only rises: a level up to worn or worse, a band up to near break or worse

    @staticmethod
    def _log(tac, uid, rec):
        try:
            tac.log("H1: %s %s" % (uid, note_of(rec)))
        except Exception:  # noqa
            pass

    # ---- accessors ----------------------------------------------------------------
    def level(self, uid):
        """Combat state 1..5 (int) or None when the unit was never seen."""
        r = self.mem.get(uid)
        return r.level if r else None

    def score(self, uid):
        """Break score 0..100 (int) or None when the unit was never seen."""
        r = self.mem.get(uid)
        return r.score if r else None

    def score_off(self, uid):
        """MORX (e): the break score for a rule that sends a unit OFF the map (white flag, LOST1). The score that the memory
        morale changed counts only with the game's own rout signal (state routing or memory rout flag), else the estimate."""
        r = self.mem.get(uid)
        return r.off if r else None

    def label(self, uid):
        r = self.mem.get(uid)
        return LABELS[r.level] if r else None

    def band(self, uid):
        r = self.mem.get(uid)
        return band_of(r.score) if r else None

    def facts(self, uid):
        r = self.mem.get(uid)
        return dict(r.facts) if r else {}

    def note(self, uid):
        """Short briefing text, e.g. "state 3 worn, break 52 shaken"; "" when unknown."""
        r = self.mem.get(uid)
        return note_of(r) if r else ""


def note_of(rec):
    return "state %d %s, break %d %s" % (rec.level, LABELS[rec.level], rec.score, band_of(rec.score))


def update(tac, st):
    """Per tick hook (Tactician.step after observe and the fatigue update): creates tac.h1 on first use."""
    cs = getattr(tac, "h1", None)
    if cs is None:
        cs = tac.h1 = CombatState()
    cs.update(tac, st)
    if MM.MOR1_ON:
        MM.update(tac, st)   # MOR1: reads the memory morale file, probe truth file (owner test G-MOR1)
    return cs
