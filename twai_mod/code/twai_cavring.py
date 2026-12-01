"""twai_cavring.py - HED1 (owner 30.11.): a defending army facing clearly more enemy cavalry takes FC3's convex line,
and FC3's ring when his riders come from several sides.

Why: game test 20261130_151845 battle 2: TWAI defended at a whole-army power ratio of 1.08 to 1.51, so the FC3 gate
(twai_convexline.less_mass, ratio under 1.0) stayed shut, while the CH1b cavalry ratio was 0.61 to 0.92: his riders
were far stronger than ours and the line stood straight and open on both wings.

Gate (all): FC3's own field gate (twai_convexline._apply calls this only in a field battle as FC1, FC2 not active);
TWAI the battle defender (twai_defwait.defender, any posture: in game test 20261130_151845 battle 2 the defender
had posture attack nearly all the time) or plan posture defend or hold.
Cavalry: his free cavalry power over ours = 1 / twai_cavhold.army_ratio (CH1b, all own riders with the general, one
fixed reference, cached per tick). The full enemy army helper (twai_fullarmy, ARMY1) is not used here: CH1b counts
his known riders only.
Sectors: his riders (FC1 his_units, kind rider, not routing) within HED1_HORIZON_M of our foot centre, now and where
FC3 foresaw them last tick (tac._fc3["seen"]), in FC3's line frame (twai_convexline.sector: left, right, rear, front);
a foreseen point inside our span stops at our front as in FC3.

Modes (levels): None 0, "convex" 1, "ring" 2.
- convex: his cavalry >= HED1_CONVEX_R times ours (stays while >= HED1_LEAVE_R).
- ring: convex holds and his riders stand in >= HED1_RING_SECTORS of left, right, rear.
- Up at once; down only after the lower level held HED1_HOLD_S seconds without a break (the ring needs his riders in
  at most HED1_LEAVE_SECTORS sector for that long, the convex line a cavalry factor under HED1_LEAVE_R).
- No reform in a fight: while a line 1 unit touches his foot (twai_noretreat.touching), the mode is frozen.
- Not eligible (the attacker without posture defend or hold): None at once.
FC3 then does the rest: mode convex opens the FC3 gate (its convex line needs form or hold and a posture other than
attack; FLD7's more_mass, the overlap beyond his line ends, is skipped while HED1 is on, also in posture attack);
mode ring forces FC3's ring trigger (form, hold, advance, engage, 5 or more own foot; TWO1 still wins).

Hook: twai_convexline._apply (FC3's tactician hook, Tactician.step after ESC1): mode() once per tick, ring() in the
ring check. State tac._hed1. Logs "HED1: ...". Never raises. No import of twai_tactics.
"""
import math
import sys

HED1_ON = True            # owner 17.11.: new switches on
HED1_CONVEX_R = 1.4       # owner brief 30.11.: his free cavalry at least this times ours: convex line
HED1_LEAVE_R = 1.2        # owner brief 30.11.: ... left only under this (for HED1_HOLD_S)
HED1_RING_SECTORS = 2     # owner brief 30.11.: his riders in this many of left, right, rear: ring
HED1_LEAVE_SECTORS = 1    # owner brief 30.11.: the ring ends at this many sectors or fewer (for HED1_HOLD_S)
HED1_HOLD_S = 20          # owner brief 30.11.: a lower mode must hold this long before it is taken
HED1_HORIZON_M = 400.0    # his riders this close to our foot centre count for the sectors (guessed)

WAIT = ("defend", "hold")
LEVEL = {None: 0, "convex": 1, "ring": 2}
MODES = (None, "convex", "ring")
SIDES = ("right", "rear", "left")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _mem(tac):
    m = tac.__dict__.get("_hed1")
    if m is None:
        m = tac.__dict__["_hed1"] = {"mode": None}
    return m


def _err(tac, e):
    try:
        m = _mem(tac)
        if m.get("err"):
            return
        m["err"] = True
        tac.log("HED1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def eligible(tac):
    """(True, why) when TWAI defends: the battle defender (any posture) or posture defend or hold."""
    posture = (getattr(tac, "plan", None) or {}).get("posture", "attack")
    if _mod("twai_defwait").defender(tac):
        return True, "battle defender, posture %s" % posture
    if posture in WAIT:
        return True, "posture %s" % posture
    return False, "not the defender, posture %s" % posture


def cav_factor(tac, st):
    """(his free cavalry over ours, CH1b ratio ours over his). 0.0 without his riders, inf without ours."""
    r = _mod("twai_cavhold").army_ratio(tac, st)
    if r is None or r == float("inf"):
        return 0.0, r
    if r <= 0:
        return float("inf"), r
    return 1.0 / r, r


def rider_sectors(tac, st):
    """Sorted list of the sectors (right, rear, left) where his riders stand now or stood foreseen by FC3."""
    CV = _mod("twai_convexline")
    FC = CV.FC
    centre, foot = CV._foot_centre(tac, st)
    if centre is None:
        return []
    fwd, lat = tac.axes()

    def frame(x):
        rel = (x[0] - centre[0], x[1] - centre[1])
        return rel[0] * lat[0] + rel[1] * lat[1], rel[0] * fwd[0] + rel[1] * fwd[1]
    fs = [(frame(FC._p(u)), CV._width(u)) for u in foot]
    lo = min(sf[0] - w / 2.0 for sf, w in fs)
    hi = max(sf[0] + w / 2.0 for sf, w in fs)
    f_front = max(sf[1] for sf, _w in fs)
    f_back = min(sf[1] for sf, _w in fs)
    seen = (tac.__dict__.get("_fc3") or {}).get("seen") or {}
    now = st.get("tick") or 0
    out = set()
    for e, _role, kind in FC.his_units(tac, st):
        if kind != "rider":
            continue
        p = FC._p(e)
        pts = [frame(p)]
        old = seen.get(e["id"])
        if old is not None and old[2] is not None and 0 <= now - old[0] <= CV.FC3_MAX_DT:
            sq, fq = frame(old[2])
            if lo - CV.FC3_SIDE_M <= sq <= hi + CV.FC3_SIDE_M and pts[0][1] >= f_front:
                fq = max(fq, f_front)
            pts.append((sq, fq))
        for s, f in pts:
            if math.hypot(s, f) <= HED1_HORIZON_M:
                out.add(CV.sector(s, f, lo, hi, f_front, f_back))
    return [x for x in SIDES if x in out]


def contact(tac, st, foes):
    """True while a line 1 unit of ours touches his foot."""
    FC = _mod("twai_convexline").FC
    NR = _mod("twai_noretreat")
    roles = getattr(tac, "roles", None) or {}
    his_foot = [e for e, _r, k in FC.his_units(tac, st) if k == "foot"]
    if not his_foot:
        return False
    if foes is not None:
        ids = {e["id"] for e in his_foot}
        his_foot = [e for e in foes if e.get("id") in ids] or his_foot
    return any(roles.get(u["id"]) == "line1" and NR.touching(u, his_foot) for u in tac.own(st))


def mode(tac, st, foes=None):
    """HED1 mode of this tick: None, "convex" or "ring". Called once per tick by FC3. Never raises."""
    if not HED1_ON:
        return None
    try:
        return _mode(tac, st, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def _set(tac, m, new, now, text):
    m["mode"], m["since"], m["low"] = new, now, None
    tac.log(text)


def _mode(tac, st, foes):
    m = _mem(tac)
    now = st.get("tick") or 0
    if m.get("last") is not None and now < m["last"]:   # a new battle
        m.update(mode=None, low=None, frozen=False)
    m["last"] = now
    cur = m.get("mode")
    ok, why = eligible(tac)
    if not ok:
        if cur is not None:
            _set(tac, m, None, now, "HED1: ends (%s)" % why)
        return None
    k, r = cav_factor(tac, st)
    secs = rider_sectors(tac, st)
    m.update(factor=k, sectors=secs)
    if contact(tac, st, foes):
        if not m.get("frozen"):
            m["frozen"] = True
            tac.log("HED1: line 1 in contact with his foot, no reform (%s kept)" % (cur or "no HED1 mode"))
        m["low"] = None
        return cur
    m["frozen"] = False
    if k >= HED1_CONVEX_R or (cur is not None and k >= HED1_LEAVE_R):
        want = "ring" if len(secs) >= HED1_RING_SECTORS else "convex"
        if cur == "ring" and len(secs) > HED1_LEAVE_SECTORS:
            want = "ring"
    else:
        want = None
    txt = "his cavalry %.2f x ours (CH1b %.2f), %s" % (k, r if r is not None else 0.0, why)
    if LEVEL[want] > LEVEL[cur]:
        if want == "ring":
            _set(tac, m, want, now, "HED1: ring: his riders on %d sides (%s); %s" % (len(secs), ", ".join(secs), txt))
        else:
            _set(tac, m, want, now, "HED1: convex line: %s" % txt)
    elif LEVEL[want] < LEVEL[cur]:
        if m.get("low") is None:
            m["low"] = now
        elif now - m["low"] >= HED1_HOLD_S:
            if want is None:
                _set(tac, m, None, now, "HED1: ends (%s for %d s)" % (txt, HED1_HOLD_S))
            else:
                _set(tac, m, want, now, "HED1: ring ends, convex line: his riders on %d sides for %d s; %s"
                     % (len(secs), HED1_HOLD_S, txt))
    else:
        m["low"] = None
    return m.get("mode")


def ring(tac, enc):
    """FC3 ring check: forces enc["ring"] while the HED1 mode of this tick is ring (sides joined). Never raises."""
    try:
        m = tac.__dict__.get("_hed1") or {}
        if HED1_ON and m.get("mode") == "ring" and not enc.get("ring"):
            sides = set(enc.get("sides") or ()) | set(m.get("sectors") or ())
            enc["ring"] = True
            enc["sides"] = [x for x in _mod("twai_convexline").SECTORS if x in sides]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    return enc
