"""twai_convexline.py - FC3 (owner rule field.7, less mass; Plan_FC package 4): convex line, wings turned back, a ring
when encirclement is coming.

Owner (field.7, interview 1): "Less mass: convex line, flanks on forest and slopes. When the player will probably
encircle (foresee it, do not decide late), form a ring facing outward with the general and the missiles in the centre."

Gate (all): field battle as FC1 (twai_frontface._field: no deploy, not hopeless, no siege, no sea), FC2 not active
(a small remnant stands back to back, FC2 wins), less mass: the power ratio own / his of twai_sitprofile.profile is
under FC3_MASS_MAX (off again above FC3_MASS_MAX + FC3_MASS_BAND). With more mass FC3 changes nothing and calls the
hook point more_mass() where FLD7 (twai_widenline) lengthens the line instead.

1. Ring (phases form, hold, advance, engage; any posture). Encirclement foreseen: his alive, not routing units within
   FC3_HORIZON_M of our foot centre, now or after FC3_LOOK_S at their measured speed, stand in two or more of the
   sectors of our line frame (tac.axes(), the FC1 facing): left or right (beyond our foot's wing ends plus FC3_SIDE_M,
   not in front of our front), rear (inside the span, FC3_REAR_M behind our rearmost foot), front (the rest; a foreseen point inside our
   span stops at our front, beside it he keeps his whole motion round the wing); his power off the front sector is at least FC3_SIDE_SHARE of his power within the horizon, and our free reserve (line 2,
   reserve and riders other than the general, not in contact) has less than FC3_RESERVE_K times that side power. At
   least FC3_RING_MIN own foot units. Held FC3_RING_HOLD_S after the trigger last held.
   FC3 fix 08.12. (owner: only on a CLEAR encirclement, also with more mass): the ring is checked before the mass gate
   and needs his units within FC3_CLEAR_M of our foot on FC3_CLEAR_SIDES sides (or rear plus one other side), held
   FC3_CLEAR_S, and the reserve guard; the side share and the foreseen points no longer trigger it. HED1 and GH4 still force it. A ring tick never calls FLD7.
   The foot (no riders, no missile foot) stands on a circle round the stored centre facing outward, in the order of
   their bearings (no paths cross), radius from the unit widths (at least FC3_RING_MIN_R). A unit in contact is never
   moved, its bearing is kept and the free ones fill the gaps. A PKW1/PHX1 block ("Line 1 pike wall", all members free)
   stays one line group and keeps its shape on its place of the ring. The general stands in the centre, the missile
   foot on an inner circle (FC3_INNER_K of the radius), all facing outward. Groups "FC3 ring <uid>", "FC3 ring block",
   "FC3 inside <uid>" through twai_arbclaim.take (src FC3, class emergency, claim FC3_CLAIM_S). Taken from role, shape,
   calm and unknown writers, a Claude hold directive, the MS1 missile cover and the DD1 hold detachment; never from exit groups, a withdraw,
   a Claude attack or move, PT1 tasks, emergency or safety writers (GE1, ESC1, SW1, EL3), cycles, BF1 or FC2.
2. Convex line (phases form and hold, posture not attack, at least FC3_LINE_MIN units in the line). Every "Line 1..."
   move group of the late pass (the PR1 line, "Line 1 right", LH1 and LC1 slot returns; not LF1 pull backs, not halts)
   is bent: the executor's slots lie on an arc of FC3_ARC_DEG (wing ends at most FC3_DEPTH_MAX_M back), the apex on the
   line centre or on the block centre, along tac.axes() (the FC1 facing); the wing depth stays inside FC3_CO1_SHARE of
   the CO1 lead, so CO1 never holds a unit only because the line is bent. Each unit faces out along its radius
   ("Line 1 FC3 <uid>", free position). A block keeps its shape and facing and moves as a whole (translation only:
   PKW1 waits a pike more than 5 m ahead of the wall line); no other unit stands ahead of the block. A flank anchored
   on terrain (TR1 default anchor flank, or forest, cliff, steep slope, deep water, houses beside the wing end) stays
   straight and is never turned back.
3. Wings turned back (same phases): per side his unit beyond the wing end and less than FC3_PASS_FWD_M in front of the
   line within FC3_WING_M of the wing end (passing), or his rider beyond the wing end within FC3_RIDER_M of it and at
   most FC3_RIDER_FWD_M in front (threatening the flank), now or after FC3_LOOK_S; held FC3_WING_HOLD_S. The outer
   1 unit (2 from 6 line units on) turns back by FC3_REFUSE_DEG round the hinge at its inner edge ("Line 1 FC3 wing
   <uid>", facing outward). A block member at the wing end is not turned (the block bends as a whole).
Dead bands FC3_SPOT_M and FC3_DEAD_DEG keep spots and facings while FC1 turns slowly. st["fa1_face"] is dropped for
moved units. Logs "FC3: ..." on change, at most once per FC3_LOG_S per key; one "FC3 error" line at most.
Hook: Tactician.step right after ESC1, before FC2 and ARB0. State tac._fc3. Never raises. No import of twai_tactics.
"""
import math
import sys

import twai_frontface as FC

FC3_ON = True             # owner 17.11.: new switches on
FC3_MASS_MAX = 1.0        # power ratio own / his under this: less mass (field.7); FLD7 takes over above (guessed)
FC3_MASS_BAND = 0.1       # ... FC3 stops only above FC3_MASS_MAX plus this (no flicker on losses)
FC3_ARC_DEG = 40.0        # the convex line covers this arc (each wing 20 deg back, guessed)
FC3_DEPTH_MAX_M = 30.0    # the wing ends at most this far behind the apex (CO1 lead of about 10 s march, guessed)
FC3_CO1_SHARE = 0.9       # ... and within this share of the CO1 lead (CO1_AHEAD_S at the slowest walk of the line)
FC3_LINE_MIN = 3          # convex line and wings only from this many line units
FC3_REFUSE_DEG = 60.0     # a turned back wing turns by this much (guessed)
FC3_PASS_FWD_M = 60.0     # his unit beyond the wing end and at most this far in front of the line is passing it
FC3_WING_M = 250.0        # ... within this of the wing end
FC3_RIDER_M = 300.0       # his rider on the wing's side this close to the wing end threatens the flank ...
FC3_RIDER_FWD_M = 200.0   # ... when it is at most this far in front of the line
FC3_WING_HOLD_S = 10      # a turned back wing stays this long after the threat last held
FC3_LOOK_S = 20.0         # foresight: his units are also counted where they are in this many seconds
FC3_HORIZON_M = 350.0     # his units this close to our foot centre count for the encirclement
FC3_SIDE_M = 20.0         # side sector: beyond our foot's wing ends plus this ...
FC3_SIDE_FWD_M = 0.0      # ... and at most this in front of our front (level with it or behind it, guessed)
FC3_REAR_M = 10.0         # rear sector: this far behind our rearmost foot
FC3_SIDE_SHARE = 0.3      # his power off the front at least this share of his power within the horizon
FC3_RESERVE_K = 1.0       # our free reserve under this times his side power is too small
FC3_RING_MIN = 5          # the ring from this many own foot units (2 to 4: FC2)
FC3_RING_HOLD_S = 15      # the ring stays this long after the trigger last held
FC3_CLEAR_M = 40.0        # FC3 fix 08.12. (owner: ring only on a clear encirclement): his unit this close to the edge of
#                           an own foot unit counts as closed in on that side (guessed)
FC3_CLEAR_SIDES = 3       # ... closed in on this many sides, or on the rear plus one other side (owner 08.12.)
FC3_CLEAR_S = 8           # ... held this many seconds before the ring forms (guessed)
FC3_RING_GAP_M = 4.0      # gap between two ring units
FC3_RING_MIN_R = 30.0     # ring radius at least this
FC3_INNER_K = 0.4         # missile foot on an inner circle of this share of the radius
FC3_RESET_M = 40.0        # the stored ring centre follows the foot once it is this far off
FC3_RUN_M = 30.0          # a unit runs to its spot from this far
FC3_SPOT_M = 5.0          # a new spot within this of the last one keeps the last one
FC3_DEAD_DEG = 15.0       # a new facing within this of the last one keeps the last one
FC3_FACE_M = 300.0        # the face point this far out (survives the 5 m rounding of Tactician.step)
FC3_CLAIM_S = 3           # the ARB1 claim of a ring unit lasts this long after the last write
FC3_LOG_S = 30            # at most one log line per key per this many ticks
FC3_MAX_DT = 5.0          # speed of his units only from position changes at most this many seconds apart

LINE_PHASES = ("form", "hold")
RING_PHASES = ("form", "hold", "advance", "engage")
LINE = "Line 1"
ARC = "Line 1 FC3 %s"
WING = "Line 1 FC3 wing %s"
RING = "FC3 ring %s"
BLOCK = "FC3 ring block"
INSIDE = "FC3 inside %s"
SRC = "FC3"
NOT_BENT = ("Line 1 LF1", "Line 1 FC3")
TAKE_CLASSES = ("role", "shape", "calm", "other")
TAKE_OWNERS = ("MS1",)
TAKE_NAMES = ("DD1 hold",)   # DD1's split detachment joins the ring (it faces the same far group from the ring)
NEVER = ("BF1 ", "FC2 ")
SECTORS = ("front", "right", "rear", "left")


# ---------------------------------------------------------------- helpers

def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _mem(tac):
    m = tac.__dict__.get("_fc3")
    if m is None:
        m = tac.__dict__["_fc3"] = {}
    return m


def _err(tac, e):
    m = _mem(tac)
    if m.get("err"):
        return
    m["err"] = True
    try:
        tac.log("FC3 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, key, now, text):
    last = m.setdefault("said", {}).get(key)
    if last is not None and 0 <= now - last < FC3_LOG_S:
        return False
    m["said"][key] = now
    tac.log(text)
    return True


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _add(p, v, k):
    return (p[0] + v[0] * k, p[1] + v[1] * k)


def _bear(v):
    return math.degrees(math.atan2(v[0], v[1])) % 360.0


def _sdiff(a, b):
    """Signed difference b - a of two bearings in degrees (-180..180, positive = clockwise)."""
    return (b - a + 180.0) % 360.0 - 180.0


def _vec(b):
    r = math.radians(b)
    return (math.sin(r), math.cos(r))


def _names(ids):
    ids = list(ids)
    return ids[0] if len(ids) == 1 else ", ".join(ids[:-1]) + " and " + ids[-1]


def _width(u):
    try:
        return _mod("twai_linekeep").width(u)
    except Exception:  # noqa: BLE001
        return float(u.get("width") or 40.0)


def _touch(u, foes):
    try:
        return bool(_mod("twai_noretreat").touching(u, foes))
    except Exception:  # noqa: BLE001
        return any(FC._d(FC._p(e), FC._p(u)) <= 25.0 for e in foes)


def _owner(name):
    try:
        return _mod("twai_arbiter").owner_of(name)
    except Exception:  # noqa: BLE001
        return (name.split(" ", 1)[0], "other")


def _takeable(g):
    """True when the ring may take a unit out of group g (None: the unit has no group)."""
    if g is None:
        return True
    name = g.get("name") or ""
    if name.startswith("FC3 ") or name.startswith(TAKE_NAMES):
        return True
    if g.get("task") == "withdraw" or name.startswith(NEVER):
        return False
    own, cls = _owner(name)
    if cls == "directive":
        return g.get("task") == "halt"
    return cls in TAKE_CLASSES or own in TAKE_OWNERS


def _kind(tac, u):
    try:
        return _mod("twai_backtoback")._kind(tac, u)
    except Exception:  # noqa: BLE001
        return "foot" if u.get("kind") == "inf" else None


def _general(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa: BLE001
        return bool(u.get("general"))


# ---------------------------------------------------------------- mass (FLD7 hook point)

def power_ratio(tac, st):
    """Power ratio own / his of twai_sitprofile (None while his army is not seen)."""
    own = [u for u in tac.own(st)]
    his = [u for u, _r, _k in FC.his_units(tac, st)]

    def row(u):
        return {"id": u["id"], "men": int(u.get("men") or 0), "power": FC._power(tac, u)}
    try:
        p = _mod("twai_sitprofile").profile({"own": [row(u) for u in own], "his": [row(e) for e in his]})
        return (p.get("power") or {}).get("raw")
    except Exception:  # noqa: BLE001
        po, ph = sum(FC._power(tac, u) for u in own), sum(FC._power(tac, e) for e in his)
        return po / ph if ph > 0 else None


def less_mass(tac, st, m=None):
    """(True when FC3 runs: less mass, ratio)."""
    m = _mem(tac) if m is None else m
    r = power_ratio(tac, st)
    if r is None:
        m["less"] = False
        return False, None
    was = m.get("less", False)
    m["less"] = r < FC3_MASS_MAX or (was and r <= FC3_MASS_MAX + FC3_MASS_BAND)
    return m["less"], r


def more_mass(tac, st, groups, foes, ratio):
    """Hook point for FLD7 (more mass: lengthen the line by one or two units, then wrap with the free units). FC3
    changes nothing here; FLD7 (twai_widenline, switch FLD7_ON) is called from here."""
    try:
        return _mod("twai_widenline").apply(tac, st, groups, foes, ratio)
    except Exception:  # noqa: BLE001  (twai_widenline.apply never raises; an import error leaves today's line)
        return None


# ---------------------------------------------------------------- his units, now and foreseen

def track(tac, st, m):
    """[(unit, now point, foreseen point, rider)] of his alive, not routing units; speeds from the last tick."""
    now = st.get("tick") or 0
    prev = m.get("seen") or {}
    seen, out = {}, []
    for e, role, kind in FC.his_units(tac, st):
        p = FC._p(e)
        q = p
        old = prev.get(e["id"])
        if old is not None and 0 < now - old[0] <= FC3_MAX_DT:
            dt = float(now - old[0])
            q = (p[0] + (p[0] - old[1][0]) / dt * FC3_LOOK_S, p[1] + (p[1] - old[1][1]) / dt * FC3_LOOK_S)
        elif old is not None and now == old[0] and old[2] is not None:
            q = old[2]
        seen[e["id"]] = (now, p, q) if old is None or now != old[0] else old
        out.append((e, p, q, kind == "rider"))
    m["seen"] = seen
    return out


def _foot_centre(tac, st):
    foot = [u for u in tac.own(st) if _kind(tac, u) == "foot"]
    if not foot:
        return None, foot
    return (sum(FC._p(u)[0] for u in foot) / len(foot), sum(FC._p(u)[1] for u in foot) / len(foot)), foot


def reserve_power(tac, st, foes):
    """Power of our free reserve: line 2, reserve and riders other than the general, not in contact."""
    roles = getattr(tac, "roles", None) or {}
    tot = 0.0
    for u in tac.own(st):
        rider = FC._rider(tac, u, FC._role(tac, u)) and not _general(tac, u)
        if (roles.get(u["id"]) in ("line2", "reserve") or rider) and not _touch(u, foes):
            tot += FC._power(tac, u)
    return tot


def sector(s, f, lo, hi, f_front, f_back):
    """Sector of a point in our line frame: lateral s, forward f (from our foot centre)."""
    if f <= f_front + FC3_SIDE_FWD_M and (s > hi + FC3_SIDE_M or s < lo - FC3_SIDE_M):
        return "right" if s > 0 else "left"
    if f < f_back - FC3_REAR_M:
        return "rear"
    return "front"


def encirclement(tac, st, foes, his, centre):
    """{"ring": bool, "sides": [...], "side": power, "all": power, "reserve": power} for our foot centre.
    Sectors in our line frame (tac.axes(), the FC1 facing): left or right beyond our foot's wing ends plus FC3_SIDE_M
    and at most FC3_SIDE_FWD_M in front of our front, rear behind our rearmost foot (inside the span), else front. A foreseen point
    laterally inside our span does not pass through our front (its forward part is clamped there); beside the span
    it keeps its whole motion (he goes round a wing)."""
    out = {"ring": False, "sides": [], "side": 0.0, "all": 0.0, "reserve": 0.0}
    _c, foot = _foot_centre(tac, st)
    if centre is None or not foot:
        return out
    fwd, lat = tac.axes()

    def frame(x):
        rel = (x[0] - centre[0], x[1] - centre[1])
        return _dot(rel, lat), _dot(rel, fwd)
    fs = [(frame(FC._p(u)), _width(u)) for u in foot]
    lo = min(sf[0] - w / 2.0 for sf, w in fs)
    hi = max(sf[0] + w / 2.0 for sf, w in fs)
    f_front = max(sf[1] for sf, _w in fs)
    f_back = min(sf[1] for sf, _w in fs)
    sides, near = set(), set()
    for e, p, q, _r in his:
        pts = []
        sp, fp = frame(p)
        if any(FC._d(p, FC._p(u)) <= FC3_CLEAR_M + _width(u) / 2.0 for u in foot):   # FC3 fix: closed in now
            near.add("right" if sp > hi and fp <= f_front else "left" if sp < lo and fp <= f_front
                     else "rear" if fp < f_back else "front")
        if FC._d(p, centre) <= FC3_HORIZON_M:
            pts.append((sp, fp))
        sq, fq = frame(q)
        if lo - FC3_SIDE_M <= sq <= hi + FC3_SIDE_M and fp >= f_front:
            fq = max(fq, f_front)   # he stops at our front, he does not pass through it
        if math.hypot(sq, fq) <= FC3_HORIZON_M:
            pts.append((sq, fq))
        if not pts:
            continue
        w = FC._power(tac, e)
        out["all"] += w
        secs = {sector(a, b, lo, hi, f_front, f_back) for a, b in pts}
        sides |= secs
        if secs - {"front"}:
            out["side"] += w
    out["sides"] = [x for x in SECTORS if x in sides]
    out["reserve"] = reserve_power(tac, st, foes)
    out["ring"] = (len(sides) >= 2 and out["all"] > 0 and out["side"] >= FC3_SIDE_SHARE * out["all"]
                   and out["reserve"] < FC3_RESERVE_K * out["side"])
    out["near"] = [x for x in SECTORS if x in near]   # FC3 fix 08.12.: a clear encirclement, not only a coming one
    out["clear"] = len(near) >= FC3_CLEAR_SIDES or ("rear" in near and len(near) >= 2)
    return out


# ---------------------------------------------------------------- TR1 anchored flank

def anchored(tac, sign, centre, fwd, lat, half):
    """Kind of terrain anchoring the wing on side sign (+1 right of the facing, -1 left), else None."""
    side = "right" if sign > 0 else "left"
    try:
        c = tac.__dict__.get("_tr1_anchor") or {}
        fl = c.get("flank")
        if fl and fl[0] == side and c.get("anchor") is not None and getattr(tac, "anchor", None) is not None:
            TT = _mod("twai_terraintac")
            if FC._d(c["anchor"], tac.anchor) <= TT.ANCHOR_KEEP_M:
                return fl[1]
    except Exception:  # noqa: BLE001
        pass
    try:
        TT = _mod("twai_terraintac")
        bt = TT._ctx(tac)
        if bt is None or not bt.features():
            return None
        for off in (4.0, 10.0, 16.0, 22.0):
            kind = TT._flank_kind(bt, centre, lat, fwd, sign * (half + off), False)
            if kind:
                return kind
    except Exception:  # noqa: BLE001
        return None
    return None


# ---------------------------------------------------------------- entry

def apply(tac, st, groups, foes):
    """Hook in Tactician.step right after ESC1, before FC2 and ARB0 (field). Changes groups in place. Never raises."""
    if not FC3_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _stop_ring(tac, m, now, why):
    ids = m.get("ring_units") or []
    if ids:
        try:
            AC = _mod("twai_arbclaim")
            for uid in ids:
                if (AC.claim_of(tac, uid) or {}).get("src") == SRC:
                    AC.release(tac, uid)
        except Exception:  # noqa: BLE001
            pass
        tac.log("FC3: ring ends (%s)" % why)
    for k in ("ring_on", "ring_units", "ring_c", "ring_spot", "ring_sig"):
        m.pop(k, None)


def _apply(tac, st, groups, foes):
    m = _mem(tac)
    now = st.get("tick") or 0
    if m.get("last") is not None and now < m["last"]:   # a new battle
        _stop_ring(tac, m, now, "new battle")
        for k in ("seen", "wing", "spot", "dir", "less", "sig", "blockto", "clear_t0"):
            m.pop(k, None)
    m["last"] = now
    m["mode"] = None
    foes = tac.foes(st) if foes is None else foes
    if not FC._field(tac, st) or (tac.__dict__.get("_fc2") or {}).get("on"):
        if m.get("ring_on"):
            _stop_ring(tac, m, now, "FC2 back to back" if (tac.__dict__.get("_fc2") or {}).get("on") else "no field")
        return
    gh4 = _mod("twai_gencav").ring_req(tac, now)   # GH4: our riders strike his general, the foot forms the ring
    hed = _mod("twai_cavring").mode(tac, st, foes)   # HED1: we defend against far stronger riders: FC3 opens
    his = track(tac, st, m)
    phase = getattr(tac, "phase", None)
    centre, foot = _foot_centre(tac, st)
    m["clear_t0"] = m.get("clear_t0") if phase in RING_PHASES and len(foot) >= FC3_RING_MIN else None
    if phase in RING_PHASES and len(foot) >= FC3_RING_MIN:   # FC3 fix 08.12.: the ring before the mass gate
        enc = encirclement(tac, st, foes, his, centre)
        m["clear_t0"] = (now if m.get("clear_t0") is None else m["clear_t0"]) if enc["clear"] else None
        enc["ring"] = (enc["clear"] and now - m["clear_t0"] >= FC3_CLEAR_S   # clear, held 8 s, reserve too small
                       and enc["reserve"] < FC3_RESERVE_K * enc["side"])
        _mod("twai_cavring").ring(tac, enc)   # HED1: his riders on two or more sides force the ring
        if _mod("twai_twofront").owns(tac):   # TWO1: two sides it splits or beats one after another: no FC3 ring
            enc["ring"], m["ring_last"] = False, now - FC3_RING_HOLD_S
        enc["ring"] = enc["ring"] or gh4   # GH4 ring request (twai_gencav.ring_req)
        if enc["ring"]:
            m["ring_last"] = now
        if enc["ring"] or (m.get("ring_on") and now - m.get("ring_last", now) < FC3_RING_HOLD_S):
            _ring(tac, st, groups, foes, m, now, centre, enc)
            m["mode"] = "ring"
            return
    if m.get("ring_on"):
        _stop_ring(tac, m, now, "no encirclement for %d s" % FC3_RING_HOLD_S if len(foot) >= FC3_RING_MIN
                   else "%d foot units left" % len(foot))
    less, ratio = less_mass(tac, st, m)
    less = less or gh4
    m["ratio"] = ratio
    if not less and not hed:   # more mass: FLD7 (a ring tick returned above, FLD7 never fights the ring)
        more_mass(tac, st, groups, foes, ratio)
        return
    if phase in LINE_PHASES and (getattr(tac, "plan", None) or {}).get("posture", "attack") != "attack":
        if _convex(tac, st, groups, foes, m, now, his):
            m["mode"] = "convex"


# ---------------------------------------------------------------- convex line and wings

def _line_slots(st, groups, foes):
    """[(group index, group, {uid: slot})] of the bendable line 1 move groups (no unit in contact)."""
    LK = _mod("twai_linekeep")
    wall = _mod("twai_pikewall").WALL
    by = st.get("by_id") or {}
    out = []
    for i, g in enumerate(groups):
        name = str(g.get("name") or "")
        if not name.startswith(LINE) or name.startswith(NOT_BENT) or g.get("task") != "move":
            continue
        sl = LK.slots(g, st)
        sl = {u: p for u, p in sl.items() if u in by and not _touch(by[u], foes)}
        if sl:
            out.append((i, g, sl, name.startswith(wall)))
    return out


def _wing_threat(his, sign, c, fwd, lat, half, wing_end):
    """Ids of his units passing the wing on side sign or his riders threatening that flank (now or foreseen)."""
    ids = []
    for e, p, q, rider in his:
        for x in (p, q):
            rel = (x[0] - c[0], x[1] - c[1])
            s, f = _dot(rel, lat) * sign, _dot(rel, fwd)
            dw = FC._d(x, wing_end)
            passing = s > half and f < FC3_PASS_FWD_M and dw <= FC3_WING_M
            flank = rider and s > half and f <= FC3_RIDER_FWD_M and dw <= FC3_RIDER_M
            if passing or flank:
                ids.append(e["id"])
                break
    return ids


def depth_max(tac, units):
    """Deepest wing end: FC3_DEPTH_MAX_M, and inside FC3_CO1_SHARE of the CO1 lead (CO1_AHEAD_S of march at the
    slowest walk of the line), so CO1 never holds a unit only because the line is bent."""
    d = FC3_DEPTH_MAX_M
    try:
        CO = _mod("twai_formation")
        if CO.CO1_ON:
            vs = [v for v in (CO._walk(tac, u) for u in units) if v]
            if vs:
                d = min(d, FC3_CO1_SHARE * CO.CO1_AHEAD_S * min(vs))
    except Exception:  # noqa: BLE001
        pass
    return max(1.0, d)


def _keep(m, uid, spot, d):
    """Dead bands: the last spot and facing when the new ones are close."""
    spots, dirs = m.setdefault("spot", {}), m.setdefault("dir", {})
    if uid in dirs and abs(_sdiff(_bear(dirs[uid]), _bear(d))) <= FC3_DEAD_DEG:
        d = dirs[uid]
    if uid in spots and FC._d(spots[uid], spot) <= FC3_SPOT_M:
        spot = spots[uid]
    spots[uid], dirs[uid] = spot, d
    return spot, d


def _convex(tac, st, groups, foes, m, now, his):
    parts = _line_slots(st, groups, foes)
    by = st["by_id"]
    units = [(uid, p, _width(by[uid]), wall) for _i, _g, sl, wall in parts for uid, p in sl.items()]
    if len(units) < FC3_LINE_MIN:
        return False
    fwd, lat = tac.axes()
    a = (sum(p[0] for _, p, _, _ in units) / len(units), sum(p[1] for _, p, _, _ in units) / len(units))
    lo = min(_dot((p[0] - a[0], p[1] - a[1]), lat) - w / 2.0 for _, p, w, _ in units)
    hi = max(_dot((p[0] - a[0], p[1] - a[1]), lat) + w / 2.0 for _, p, w, _ in units)
    walls = [(uid, p) for uid, p, _w, wall in units if wall]
    if walls:   # the apex on the block centre (PHX1: the centre of line 1)
        ax = sum(_dot((p[0] - a[0], p[1] - a[1]), lat) for _, p in walls) / len(walls)
    else:
        ax = (lo + hi) / 2.0
    c = _add(a, lat, ax)
    reach = max(ax - lo, hi - ax, 1.0)
    R = reach / math.radians(FC3_ARC_DEG / 2.0)
    dmax = depth_max(tac, [by[uid] for uid, _p, _w, _wall in units])
    if R * (1.0 - math.cos(reach / R)) > dmax:
        R = reach * reach / (2.0 * dmax)
    half_l, half_r = ax - lo, hi - ax
    anch = {s: anchored(tac, s, c, fwd, lat, half_r if s > 0 else half_l) for s in (-1, 1)}
    wing = m.setdefault("wing", {})
    turned = {}
    for s in (-1, 1):
        if anch[s]:
            wing.pop(s, None)
            continue
        half = half_r if s > 0 else half_l
        end = _add(c, lat, s * half)
        ids = _wing_threat(his, s, c, fwd, lat, half, end)
        if ids:
            wing[s] = (now, ids)
        if s in wing and now - wing[s][0] < FC3_WING_HOLD_S:
            turned[s] = wing[s][1]
        else:
            wing.pop(s, None)

    def lat_of(p):
        return _dot((p[0] - c[0], p[1] - c[1]), lat)

    def arc(x):
        """(back offset, radial unit vector) at lateral x from the apex."""
        if (x > 0 and anch[1]) or (x < 0 and anch[-1]):
            return 0.0, fwd
        th = x / R
        rad = (lat[0] * math.sin(th) + fwd[0] * math.cos(th), lat[1] * math.sin(th) + fwd[1] * math.cos(th))
        return R * (1.0 - math.cos(th)), rad

    # the block: translation only, its facing kept
    block_back = None
    moves = {}   # uid -> (spot, face direction, name)
    for _i, g, sl, wall in parts:
        if not wall:
            continue
        xs = [lat_of(p) for p in sl.values()]
        xb = sum(xs) / len(xs)
        back, _rad = arc(xb)
        th = xb / R if not ((xb > 0 and anch[1]) or (xb < 0 and anch[-1])) else 0.0
        shift = _add(_add((0.0, 0.0), lat, R * math.sin(th) - xb if th else 0.0), fwd, -back)
        block_back = back if block_back is None else max(block_back, back)
        last = m.setdefault("blockto", {}).get(g.get("name"))
        to = (float(g["to"][0]) + shift[0], float(g["to"][1]) + shift[1]) if g.get("to") else None
        if to is not None:
            if last is not None and FC._d(last, to) <= FC3_SPOT_M:
                to = last
            m["blockto"][g.get("name")] = to
            if g.get("face") and len(g["face"]) == 2:
                g["face"] = [float(g["face"][0]) + to[0] - float(g["to"][0]), float(g["face"][1]) + to[1] - float(g["to"][1])]
            g["to"] = [to[0], to[1]]
    # the wings: outer units of a threatened side, block members never
    wing_units = {}
    for s, ids in turned.items():
        side = sorted(((uid, p, w, wall) for uid, p, w, wall in units if lat_of(p) * s > 0),
                      key=lambda t: -lat_of(t[1]) * s)
        n = 2 if len(units) >= 6 else 1
        if not side or side[0][3]:
            _say(tac, m, "wb%d" % s, now, "FC3: %s wing not turned back: the block stands at the end (it bends as "
                 "a whole)" % ("right" if s > 0 else "left"))
            continue
        take = []
        for t in side[:n]:
            if t[3]:
                break
            take.append(t)
        wing_units[s] = (list(reversed(take)), ids)   # inner first
    gap = float(_mod("twai_exec").DEFAULT_GAP)
    for s, (take, ids) in wing_units.items():
        inner = take[0]
        xh = lat_of(inner[1]) - s * (inner[2] / 2.0 + gap / 2.0)
        back_h, rad_h = arc(xh)
        th = xh / R
        h = _add(_add(c, lat, R * math.sin(th)), fwd, -back_h)
        tan = (lat[0] * math.cos(th) - fwd[0] * math.sin(th), lat[1] * math.cos(th) - fwd[1] * math.sin(th))
        st_ = (tan[0] * s, tan[1] * s)
        phi = math.radians(FC3_REFUSE_DEG)
        dvec = (st_[0] * math.cos(phi) - rad_h[0] * math.sin(phi), st_[1] * math.cos(phi) - rad_h[1] * math.sin(phi))
        nvec = (rad_h[0] * math.cos(phi) + st_[0] * math.sin(phi), rad_h[1] * math.cos(phi) + st_[1] * math.sin(phi))
        k = gap / 2.0
        for uid, _p, w, _wall in take:
            spot = _add(h, dvec, k + w / 2.0)
            k += w + gap
            moves[uid] = (spot, nvec, WING % uid)
    taken = {uid for take, _ in wing_units.values() for uid, _, _, _ in take}
    for uid, p, _w, wall in units:
        if wall or uid in taken:
            continue
        x = lat_of(p)
        back, rad = arc(x)
        th = x / R if rad is not fwd else 0.0
        if block_back is not None:
            back = max(back, block_back)   # nobody ahead of the block (LF1)
        spot = _add(_add(p, lat, (R * math.sin(th) - x) if th else 0.0), fwd, -back)
        moves[uid] = (spot, rad, ARC % uid)
    _regroup(tac, st, groups, parts, moves, m)
    # logs
    sig = (tuple(sorted((s, tuple(sorted(u for u, _, _, _ in t))) for s, (t, _) in wing_units.items())),
           tuple(sorted(s for s in anch if anch[s])))
    if sig != m.get("sig"):
        m["sig"] = sig
        depth = arc(-half_l)[0] if not anch[-1] else arc(half_r)[0]
        txt = "FC3: convex line, apex towards %s (power ratio %.2f), wing ends %.0f m back" % (
            "(%.0f, %.0f)" % tuple(_add(c, fwd, 300.0)), m.get("ratio") or 0.0, depth)
        for s in (-1, 1):
            nm = "right" if s > 0 else "left"
            if anch[s]:
                txt += "; %s flank anchored on %s, not turned back" % (nm, anch[s])
            elif s in wing_units:
                txt += "; %s wing turned back (%s): %s" % (nm, _names([u for u, _, _, _ in wing_units[s][0]]),
                                                           _names(wing_units[s][1][:3]))
        _say(tac, m, "convex%s" % (sig,), now, txt)
    return True


def _regroup(tac, st, groups, parts, moves, m):
    """Each moved unit leaves its line group for a single unit free group at its spot facing out."""
    fa1 = st.get("fa1_face")
    src = {}
    for i, g, _sl, _wall in parts:
        for uid in g.get("units") or []:
            if uid in moves:
                src[uid] = g
    new = []
    for g in groups:
        out = [u for u in g.get("units") or [] if u not in src or src[u] is not g]
        moved = [u for u in g.get("units") or [] if u in src and src[u] is g]
        if moved:
            base = {k: v for k, v in g.items() if k not in ("units", "to", "face", "positions", "order", "name",
                                                            "shape", "gap", "task", "waypoints", "slots", "angle")}
            if out:
                ng = dict(g, units=out)
                if ng.get("positions"):
                    ng["positions"] = [q for q in ng["positions"] if q.get("unit") in out]
                new.append(ng)
            for uid in moved:
                spot, d, name = moves[uid]
                spot, d = _keep(m, uid, spot, d)
                new.append(dict(base, name=name, units=[uid], task="move", shape="free",
                                positions=[{"unit": uid, "x": spot[0], "z": spot[1]}], to=[spot[0], spot[1]],
                                face=[spot[0] + d[0] * FC3_FACE_M, spot[1] + d[1] * FC3_FACE_M],
                                run=bool(base.get("run"))))
                if isinstance(fa1, dict):
                    fa1.pop(uid, None)
                try:
                    tac.notes[uid] = "FC3: %s" % ("wing turned back" if " wing " in name else "convex line")
                except Exception:  # noqa: BLE001
                    pass
        else:
            new.append(g)
    groups[:] = new


# ---------------------------------------------------------------- ring

def _ring(tac, st, groups, foes, m, now, centre, enc):
    gof = {uid: g for g in groups for uid in g.get("units") or ()}
    wall = _mod("twai_pikewall").WALL
    own = tac.own(st)
    if not m.get("ring_on") or m.get("ring_c") is None or FC._d(m["ring_c"], centre) > FC3_RESET_M:
        m["ring_c"] = centre
    C = m["ring_c"]
    m["ring_on"] = True
    fixed, free, inner = [], [], []
    for u in sorted(own, key=lambda x: x["id"]):
        k = _kind(tac, u)
        g = gof.get(u["id"])
        busy = _touch(u, foes)
        if k == "foot":
            if busy:
                fixed.append(u)
            elif _takeable(g):
                free.append(u)
        elif (k == "missile" or _general(tac, u)) and not busy and _takeable(g):
            inner.append(u)
    # elements: a free block stays one element
    elems = []   # (ids, width, bearing, fixed, group or None)
    used = set()
    for g in groups:
        name = str(g.get("name") or "")
        if not (name.startswith(wall) or name == BLOCK) or g.get("task") != "move" or (g.get("shape") or "line") != "line":
            continue
        ids = [x for x in g.get("units") or [] if x in st["by_id"]]
        if len(ids) < 2 or not all(any(f["id"] == x for f in free) for x in ids):
            continue
        gp = float(g.get("gap") or _mod("twai_exec").DEFAULT_GAP)
        w = sum(_width(st["by_id"][x]) for x in ids) + gp * (len(ids) - 1)
        cx = sum(FC._p(st["by_id"][x])[0] for x in ids) / len(ids)
        cz = sum(FC._p(st["by_id"][x])[1] for x in ids) / len(ids)
        elems.append((ids, w, _bear((cx - C[0], cz - C[1])), False, g))
        used |= set(ids)
    for u in free:
        if u["id"] not in used:
            elems.append(([u["id"]], _width(u), _bear((u["x"] - C[0], u["z"] - C[1])), False, None))
    for u in fixed:
        elems.append(([u["id"]], _width(u), _bear((u["x"] - C[0], u["z"] - C[1])), True, None))
    if not elems:
        return
    circ = sum(e[1] + FC3_RING_GAP_M for e in elems)
    R = max(FC3_RING_MIN_R, circ / (2.0 * math.pi))
    elems.sort(key=lambda e: e[2])
    ang = _ring_angles(elems, R, st, C)
    AC = _mod("twai_arbclaim")
    fa1 = st.get("fa1_face")
    spots = m.setdefault("ring_spot", {})
    moved = []

    def place(uid, spot, d, grp_name):
        if uid in spots and FC._d(spots[uid], spot) <= FC3_SPOT_M:
            spot = spots[uid]
        spots[uid] = spot
        far = FC._d(FC._p(st["by_id"][uid]), spot)
        grp = {"name": grp_name % uid, "units": [uid], "task": "move", "to": [spot[0], spot[1]], "shape": "free",
               "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
               "face": [spot[0] + d[0] * FC3_FACE_M, spot[1] + d[1] * FC3_FACE_M], "run": far > FC3_RUN_M}
        AC.take(tac, groups, uid, grp, SRC, "ring, faces outward", now, until=now + FC3_CLAIM_S)
        moved.append(uid)

    for e, b in zip(elems, ang):
        ids, _w, _b0, is_fixed, g = e
        if is_fixed:
            continue
        d = _vec(b)
        spot = _add(C, d, R)
        if g is not None:   # the block keeps its shape: one line group on its place of the ring
            last = spots.get(BLOCK)
            if last is not None and FC._d(last, spot) <= FC3_SPOT_M:
                spot = last
            spots[BLOCK] = spot
            run = max(FC._d(FC._p(st["by_id"][x]), spot) for x in ids) > FC3_RUN_M
            grp = {"name": BLOCK, "units": [], "task": "move", "to": [spot[0], spot[1]], "shape": "line",
                   "gap": float(g.get("gap") or _mod("twai_exec").DEFAULT_GAP),
                   "face": [spot[0] + d[0] * FC3_FACE_M, spot[1] + d[1] * FC3_FACE_M], "run": run}
            for x in ids:
                AC.take(tac, groups, x, grp, SRC, "ring block, faces outward", now, until=now + FC3_CLAIM_S)
                moved.append(x)
        else:
            place(ids[0], spot, d, RING)
    # inside: the general in the centre, missiles on an inner circle facing outward
    tp = FC.threat_point(tac, st) or _add(C, (0.0, 1.0), 300.0)
    tb = _bear((tp[0] - C[0], tp[1] - C[1]))
    mis = [u for u in inner if not _general(tac, u)]
    for j, u in enumerate(mis):
        b = tb + j * 360.0 / len(mis)
        place(u["id"], _add(C, _vec(b), max(8.0, R * FC3_INNER_K)), _vec(b), INSIDE)
    for u in inner:
        if _general(tac, u):
            place(u["id"], C, _vec(tb), INSIDE)
    for uid in moved:
        if isinstance(fa1, dict):
            fa1.pop(uid, None)
        try:
            tac.notes[uid] = "FC3: ring, faces outward" if not any(uid == u["id"] for u in inner) else "FC3: inside the ring"
        except Exception:  # noqa: BLE001
            pass
    m["ring_units"] = moved
    sig = (tuple(sorted(moved)), tuple(enc["sides"]))
    if moved and sig != m.get("ring_sig"):
        txt = "FC3: ring of %d units (radius %.0f m)%s: his units on %d sides (%s), side power %.0f, reserve %.0f" % (
            sum(len(e[0]) for e in elems), R,
            (", inside %s" % _names(sorted(u["id"] for u in inner))) if inner else "",
            len(enc["sides"]), ", ".join(enc["sides"]), enc["side"], enc["reserve"])
        if _say(tac, m, "ring", now, txt):
            m["ring_sig"] = sig


def _ring_angles(elems, R, st, C):
    """Bearing per element (elems sorted by bearing): fixed ones keep theirs, free ones fill the gaps in order."""
    n = len(elems)
    span = [(e[1] + FC3_RING_GAP_M) / R * 180.0 / math.pi for e in elems]
    scale = 360.0 / sum(span) if sum(span) > 0 else 1.0
    span = [s * scale for s in span]
    fixed = [i for i, e in enumerate(elems) if e[3]]
    if not fixed:   # rotation with the shortest walk
        best, cost = None, None
        for k in range(72):
            b0 = k * 5.0
            angs, acc = [], b0
            for s in span:
                angs.append(acc + s / 2.0)
                acc += s
            c = 0.0
            for e, b in zip(elems, angs):
                spot = _add(C, _vec(b), R)
                for x in e[0]:
                    c += FC._d(FC._p(st["by_id"][x]), spot)
            if cost is None or c < cost - 1e-9:
                best, cost = angs, c
        return [b % 360.0 for b in best]
    out = [None] * n
    for i in fixed:
        out[i] = elems[i][2]
    for j, i in enumerate(fixed):
        nxt = fixed[(j + 1) % len(fixed)]
        a0, a1 = elems[i][2], elems[nxt][2]
        gapd = (a1 - a0) % 360.0 or 360.0
        mids = []
        k = (i + 1) % n
        while k != nxt:
            mids.append(k)
            k = (k + 1) % n
        for q, k in enumerate(mids):
            out[k] = (a0 + gapd * (q + 1) / (len(mids) + 1)) % 360.0
    return out
