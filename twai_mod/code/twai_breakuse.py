"""twai_breakuse.py - B2b: the H1 break score (twai_combatstate.py, tac.h1.score) in hammer, flank and rally
(switch B2B_ON in twai_tactics.py). Owner rules 17.11. (twai_dev/docs/Entscheidungen_BlockA.md "B2b").

1. Hammer target choice: an enemy at HAMMER_BONUS_AT or more gets HAMMER_BONUS in the pick value of
   Tactician.flank_order (added next to twai_startplan.focus_bonus, one scoring path).
2. Hammer start: today any first line contact starts the hammer. Now the contact must also show an enemy in contact
   with the first line at START_AT or more, or the contact must have lasted START_AFTER_S, whichever comes first.
3. Flank: cavalry skips an enemy at FLANK_SKIP_AT or more and takes the next one, in the flank_order pick pool and in
   free_flank_groups (kind "hammer"). Foot is not touched. When only such enemies are left, the pool stays as it was.
4. Rally: the general steps up (twai_genabil.GenAbil.step_spot) only to an own unit at RALLY_AT or more. This replaces
   the WAVER_SHARE / WAVER_LOSS rule there; the rally reflex in reach keeps the old rule.
Without tac.h1 (H1_ON off) every call returns the old behaviour. An enemy record stays after death or out of sight,
so only alive and visible enemies count. State in tac.b2b (update() per tick). Never raises.
"""
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

HAMMER_BONUS = 30.0      # owner: +30 in the hammer target choice ...
HAMMER_BONUS_AT = 70     # ... for an enemy at this break score or more (band "near break")
START_AT = 40            # owner: the hammer starts when an enemy in contact with the first line is at 40+ ...
START_AFTER_S = 20       # ... or after 20 s of first line contact, whichever comes first
FLANK_SKIP_AT = 90       # owner: flank cavalry skips an enemy at 90+ (band "about to rout")
RALLY_AT = 70            # owner: the general steps up only to an own unit at 70+
CONTACT_M = 40.0         # first line contact as in hammer_groups (twai_tactics CONTACT * 1.6)
CONTACT_GAP_S = 5        # a contact gap up to this long does not restart the 20 s clock


def _dist(a, b):
    return ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:
        pass


class BreakUse:
    def __init__(self):
        self.since = {}      # hammer role -> tick of the first first line contact
        self.last = {}       # hammer role -> tick of the last first line contact
        self.skipped = {}    # (own uid, enemy uid) -> tick of the last skip log

    def rally_ok(self, tac, u, old):
        """Called by GenAbil.step_spot through tac.b2b (twai_genabil does not import this module)."""
        return rally_ok(tac, u, old)


def update(tac, st):
    """Per tick hook (Tactician.step after the H1 update): creates tac.b2b on first use and returns it."""
    b = getattr(tac, "b2b", None)
    if b is None:
        b = tac.b2b = BreakUse()
    return b


def _state(tac):
    b = getattr(tac, "b2b", None)
    if b is None:
        b = tac.b2b = BreakUse()
    return b


def score(tac, u):
    """H1 break score of a unit that is alive and (enemy) visible, else None. None without tac.h1."""
    h1 = getattr(tac, "h1", None)
    if h1 is None or u is None:
        return None
    try:
        if u.get("men", 0) <= 0 or u.get("routing"):
            return None
        if u.get("side") != "A" and (u.get("visible") is False or u.get("hidden")):
            return None
        return h1.score(u["id"])
    except Exception:
        return None


def hammer_bonus(tac, e):
    """Extra pick value for the hammer target choice (Tactician.flank_order pick val)."""
    s = score(tac, e)
    return HAMMER_BONUS if s is not None and s >= HAMMER_BONUS_AT else 0.0


def hammer_start(tac, st, role, contact, line1, foes):
    """True when the hammer of `role` may start. `contact` is the old first line contact test of hammer_groups."""
    try:
        if getattr(tac, "h1", None) is None:
            return contact
        b = _state(tac)
        now = st["tick"]
        if not contact:
            if role in b.since and now - b.last.get(role, now) > SPD.window(tac, CONTACT_GAP_S):   # SPD1
                b.since.pop(role, None)
                b.last.pop(role, None)
            return False
        if role in b.since and now - b.last.get(role, now) > SPD.window(tac, CONTACT_GAP_S):   # SPD1
            b.since.pop(role, None)
        t0 = b.since.setdefault(role, now)
        b.last[role] = now
        started = bool(getattr(tac, "hammer_go", {}).get(role))
        touched = [e for e in foes if any(_dist(a, e) < CONTACT_M for a in line1)]
        best = None
        for e in touched:
            s = score(tac, e)
            if s is not None and (best is None or s > best[1]):
                best = (e["id"], s)
        if best is not None and best[1] >= START_AT:
            if not started:
                _log(tac, "B2b: %s starts: %s in contact with the first line is at break %d (%d+)" % (
                    role, best[0], best[1], START_AT))
            return True
        if now - t0 >= START_AFTER_S:
            if not started:
                _log(tac, "B2b: %s starts: first line in contact for %d s (no enemy at %d+)" % (
                    role, now - t0, START_AT))
            return True
        return started
    except Exception as ex:
        _log(tac, "B2b: hammer start check failed (%s), old rule" % ex)
        return contact


def _is_cav(tac, u):
    try:
        return bool(tac.is_cav_unit(u))
    except Exception:
        return u.get("kind") == "cav"


def flank_pool(tac, u, pool, now=None):
    """Flank target pool without enemies at FLANK_SKIP_AT+ for cavalry; unchanged for foot or when nothing is left."""
    try:
        if not pool or getattr(tac, "h1", None) is None or not _is_cav(tac, u):
            return pool
        keep, skip = [], []
        for e in pool:
            s = score(tac, e)
            (skip if s is not None and s >= FLANK_SKIP_AT else keep).append((e, s))
        if not skip or not keep:
            return pool
        b = _state(tac)
        for e, s in skip:
            k = (u["id"], e["id"])
            if now is None or now - b.skipped.get(k, -999) >= 30:
                b.skipped[k] = now if now is not None else 0
                _log(tac, "B2b: %s skips %s for the flank (break %d, about to rout): takes the next" % (
                    u["id"], e["id"], s))
        return [e for e, _s in keep]
    except Exception:
        return pool


def rally_ok(tac, u, old):
    """General step up (GenAbil.step_spot): own unit at RALLY_AT+; `old` (the waver rule) without tac.h1."""
    if getattr(tac, "h1", None) is None:
        return old
    s = score(tac, u)
    return s is not None and s >= RALLY_AT
