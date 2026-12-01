"""twai_widenline.py - FLD7 (owner rule field.7, more mass): lengthen the line by one or two units beyond his line
ends, then wrap a wing with the free units once his line is bound in front.

Owner (field.7, interview 1): "More mass: lengthen the line at once by one or two units, then wrap with the free
units."

Gate: called from twai_convexline.more_mass (FC3's hook point, so only in a field battle as FC1, FC2 not active and
FC3 not in charge), power ratio own / his of twai_sitprofile at least FLD7_MASS_MIN, phases form, hold, advance and
engage. His army not seen (ratio None): nothing. Less mass stays with FC3 (convex line, ring).
1. Overlap: our line (line 1 foot, slot targets of the "Line 1..." move groups, else the unit position) and his line
   (his foot within FLD7_HORIZON_M of our line centre, not behind it, at most FLD7_LINE_DEPTH_M behind his foremost
   foot) in our line frame (tac.axes(), the FC1 facing). A side where none of our line units stands beyond his line
   end gets one or two units at our line end (as many as it takes until one stands beyond his end; at most
   FLD7_UNITS in all, a side that needs more gets none). The units come from line 2 first, then the reserve (it keeps
   the reserve rule's min_reserve of the plan, at least one): foot, not missile, not the general, not his guards (GE4's
   bound escort, the GE1 guard box, the MS1 escort), no PKW1/PHX1 block member, pike or hoplite, not in contact, no
   PT1 task, no CMD5 loan, only out of role or calm groups and only when twai_arbclaim.may_take says yes.
   A side anchored on terrain (FC3's anchored: TR1 anchor flank, or forest, cliff, steep slope, deep water, houses
   beside the wing end) gets no overlap, nor a side whose spot lies on an obstacle or in water (river or ford). A
   line already wider than his pulls nobody. No new overlap once his end unit there is bound. An overlap stays
   FLD7_HOLD_S after its reason ended (no flicker). Group "FLD7 overlap <uid>" (free move at the line end, facing the
   line facing).
2. Wrap, only on a wing that overlaps his end: his end unit there is bound (an own unit touches it in its front
   sector, twai_front2._Ctx). Then the overlapping units of that side (line units beyond his end with a free LH1 lane:
   no unit of his in their lane, and the overlap units) and free line 2 or reserve foot within FLD7_REACH_M take free
   sides of his end unit: its outer flank, its rear, then the rear of his next unit inward (common.9 and common.11:
   one unit per side, the front is the binder's, at most FLD7_WRAP_MAX per wing). A line 1 unit wraps only when LC1's
   twai_linekeep.may_side says yes (within LC1_NEAR_M of the target), also for a kept job. Sides already held by own
   units (contact, attack groups, H2 walks, PR2) are never doubled, a side must be open (H2_CLEAR_M). Pikes: a pike
   target's side point lies more than PIKE_MIN_DEG off its binder front (the flank point FLD7_PIKE_BACK_M further back),
   and no side point or the middle of the way to it lies in the front of any pike block of his (FLD7_PIKE_NEAR_M ahead,
   its half width plus FLD7_PIKE_SIDE_M), else that side is skipped: foot never walks into a pike front. His free
   rider within FLD7_RIDER_M of the wing end keeps the overlap standing as flank guard. Walk to the side point (H2
   pattern), then "FLD7 wrap <uid>" attack with attack_from flank or rear, on_target_lost halt. Job kept while his
   unit lives and the side stays ours.
Arbiter: twai_arbiter OWNERS row "FLD7 " (shape), twai_arbclaim.take with src FLD7 and a claim of FLD7_CLAIM_S.
Logs "FLD7: ..." on change, at most once per FLD7_LOG_S per key; one "FLD7 error" line at most. State tac._fld7.
Switch FLD7_ON (runs only while twai_convexline.FC3_ON is on: the tactician hook is FC3's). Never raises. No import
of twai_tactics.
"""
import math
import sys

import twai_frontface as FC
import twai_onefront as OF   # LF2: the overlap wing once chosen stays (OF.LF2_ON)

FLD7_ON = True             # owner 17.11.: new switches on
FLD7_MASS_MIN = 1.0        # power ratio own / his at least this (FC3 has less mass below, guessed as FC3)
FLD7_UNITS = 2             # at most this many units lengthen the line (field.7: "one or two units")
FLD7_HORIZON_M = 600.0     # his foot this close to our line centre forms his line (guessed)
FLD7_BEHIND_M = 30.0       # ... and at most this far behind our line centre
FLD7_LINE_DEPTH_M = 60.0   # ... and at most this far behind his foremost foot (his second line does not count)
FLD7_HOLD_S = 10           # an overlap stays this long after its reason last held (no flicker, guessed)
FLD7_REACH_M = 200.0       # a free line 2 or reserve unit wraps his end unit at most this far away (guessed)
FLD7_WRAP_MAX = 2          # own wrappers per wing: outer flank and rear (common.11, guessed)
FLD7_PIKE_BACK_M = 10.0    # flank point of a pike block this far behind its flank (outside the pike front)
FLD7_PIKE_NEAR_M = 60.0    # ... and no side point or way to it this far in front of any pike block of his ...
FLD7_PIKE_SIDE_M = 10.0    # ... within its half width plus this (its pike front, guessed)
FLD7_REACHED_M = 15.0     # side point reached: attack from there (H2_REACHED_M)
FLD7_GO_S = 40             # attack after this long on the way at the latest (H2_GO_S)
FLD7_LANE_M = 5.0          # LH1 lane: his unit within the unit's half width plus this keeps it in the line
FLD7_LANE_FAR_M = 400.0    # ... at most this far in front (LH_FAR_M)
FLD7_RIDER_M = 300.0       # his free rider this close to the wing end: the overlap stays as flank guard (FC3_RIDER_M)
FLD7_CLAIM_S = 3           # the ARB1 claim lasts this long after the last write
FLD7_RUN_M = 30.0          # a unit runs to its spot from this far
FLD7_SPOT_M = 5.0          # a new spot within this of the last one keeps the last one
FLD7_FACE_M = 300.0        # the face point this far out (survives the 5 m rounding of Tactician.step)
FLD7_LOG_S = 30            # at most one log line per key per this many ticks

PHASES = ("form", "hold", "advance", "engage")
OVERLAP = "FLD7 overlap %s"
WRAP = "FLD7 wrap %s"
SRC = "FLD7"
FROM_CLASSES = ("role", "calm", "other")
NOT_FROM = ("hammer", "general", "missiles", "artillery")
SIDE_NAME = {1: "right", -1: "left"}


# ---------------------------------------------------------------- helpers

def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _mem(tac):
    m = tac.__dict__.get("_fld7")
    if m is None:
        m = tac.__dict__["_fld7"] = {}
    return m


def _err(tac, e):
    m = _mem(tac)
    if m.get("err"):
        return
    m["err"] = True
    try:
        tac.log("FLD7 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, key, now, text):
    last = m.setdefault("said", {}).get(key)
    if last is not None and 0 <= now - last < FLD7_LOG_S:
        return False
    m["said"][key] = now
    tac.log(text)
    return True


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _add(p, v, k):
    return (p[0] + v[0] * k, p[1] + v[1] * k)


def _angle(f, v):
    n = math.hypot(*v)
    if f is None or n < 1e-6:
        return 180.0
    return math.degrees(math.acos(max(-1.0, min(1.0, (f[0] * v[0] + f[1] * v[1]) / n))))


def _width(u):
    return _mod("twai_linekeep").width(u)


def _role(tac, u):
    return FC._role(tac, u)


def _pike(tac, e):
    try:
        return bool(_mod("twai_pikes").pike(tac.db, e.get("type"))) or _role(tac, e) == "pike_inf"
    except Exception:  # noqa: BLE001
        return False


def _gap():
    try:
        return float(_mod("twai_exec").DEFAULT_GAP)
    except Exception:  # noqa: BLE001
        return 4.0


# ---------------------------------------------------------------- entry

def apply(tac, st, groups, foes, ratio):
    """Called from twai_convexline.more_mass (more mass). Changes groups in place. Never raises."""
    if not FLD7_ON:
        return None
    try:
        return _apply(tac, st, groups, foes, ratio)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


class _Tick(object):
    """What FLD7 knows this tick: own and his units, the free units, the line frame."""

    def __init__(self, tac, st, groups, foes, m):
        self.tac, self.st, self.groups, self.foes, self.m = tac, st, groups, foes, m
        self.now = st.get("tick") or 0
        self.by = st.get("by_id") or {}
        LK = _mod("twai_linekeep")
        self.LK = LK
        self.gof = LK.group_of(groups)
        self.roles = getattr(tac, "roles", None) or {}
        self.c = _mod("twai_front2")._Ctx(tac, st, groups, foes)
        PRF = _mod("twai_pairfront")
        self.PRF = PRF
        self.blk = PRF._block_ids(tac, st)
        self.fwd, self.lat = tac.axes()

    def ok_unit(self, u):
        """A foot unit FLD7 may move (any role), free of contact and of stronger or held writers."""
        tac, uid = self.tac, u["id"]
        if uid in self.c.skip or uid in self.blk or u.get("routing") or tac.is_general(u):
            return False
        if not self.LK.foot(tac, u) or _role(tac, u) not in FC.FOOT_ROLES or self.PRF._missile(tac, u) \
                or self.PRF._phalanx(tac, u):
            return False
        if self.c.touch.get(uid):
            return False
        g = self.gof.get(uid)
        if g is not None and not str(g.get("name") or "").startswith("FLD7 "):
            own, cls = self.LK.owner(g)
            if cls not in FROM_CLASSES or own in NOT_FROM or g.get("task") == "withdraw":
                return False
            if own == "reserve" and str(g.get("name") or "") != "Reserve":   # a committed reserve (reinforces,
                return False                                                  # against a threat, fills a gap)
        AC = _mod("twai_arbclaim")
        if AC.pt1_locked(tac, uid, self.st) or _guard(tac, uid):
            return False
        try:
            if _mod("twai_cmdhelp").lent(tac, uid, SRC):
                return False
        except Exception:  # noqa: BLE001
            pass
        return bool(AC.may_take(tac, uid, SRC, self.now))

    def may_side(self, u, e):
        """LC1/LC2: a line 1 unit takes a wrap side of e only when twai_linekeep.may_side says yes (LC1_NEAR_M)."""
        LK = self.LK
        return not (LK.LC1_ON and LK.LC2_ON) or bool(LK.may_side(self.tac, self.st, u, e))

    def keep_res(self):
        """Free reserve units FLD7 leaves standing: the reserve rule's min_reserve (plan), at least one."""
        try:
            return max(1, int((self.tac.plan or {}).get("min_reserve", 1) or 0))
        except Exception:  # noqa: BLE001
            return 1

    def rel(self, p):
        v = (p[0] - self.a[0], p[1] - self.a[1])
        return _dot(v, self.lat), _dot(v, self.fwd)


def _guard(tac, uid):
    """Guards FLD7 never takes: GE4's bound escort of the general, the GE1 guard box (tac.gen_guard, guard id -> threat)
    and the MS1 escort of the missiles (tac.mc_escort, missile id -> escort id)."""
    if uid in (tac.__dict__.get("gen_guard") or {}) or uid in (tac.__dict__.get("mc_escort") or {}).values():
        return True
    GP = _mod("twai_genpos")
    return bool(GP.GE4_ON and GP.escort_bound(tac, uid))


def _line(k):
    """Our line 1: {uid: (point, width)} from slot targets of the Line 1 move groups, else the unit position."""
    tac, by = k.tac, k.by
    slots = {}
    for g in k.groups:
        name = str(g.get("name") or "")
        if name.startswith("Line 1") and g.get("task") == "move":
            slots.update(k.LK.slots(g, k.st))
    out = {}
    for u in tac.own(k.st):
        uid = u["id"]
        if k.roles.get(uid) != "line1" or u.get("routing") or tac.is_general(u) or not k.LK.foot(tac, u) \
                or k.PRF._missile(tac, u) or uid in k.c.skip:
            continue
        out[uid] = (tuple(slots.get(uid) or FC._p(u)), _width(u))
    return out


def _his_line(k):
    """[(unit, lateral, forward, width)] of his foot forming his line."""
    out = []
    for e, _r, kind in FC.his_units(k.tac, k.st):
        if kind != "foot":
            continue
        p = FC._p(e)
        if FC._d(p, k.a) > FLD7_HORIZON_M:
            continue
        x, f = k.rel(p)
        if f < -FLD7_BEHIND_M:
            continue
        out.append((e, x, f, _width(e)))
    if not out:
        return out
    front = min(f for _e, _x, f, _w in out)   # his line: his foot within FLD7_LINE_DEPTH_M behind his foremost foot
    return [t for t in out if t[2] <= front + FLD7_LINE_DEPTH_M]


def _blocked(tac, p):
    """Kind of obstacle or water at p (TR1 terrain with ground knowledge), else None."""
    try:
        TT = _mod("twai_terraintac")
        bt = TT._ctx(tac)
        if bt is None or not bt.features():
            return None
        kind = TT._obstacle(bt, p[0], p[1])
        if kind and kind != "forest":
            return kind
        w = bt.water(p[0], p[1])
        if w not in (None, "none"):
            return "river" if w == "ford" else "deep water"
    except Exception:  # noqa: BLE001
        return None
    return None


def _apply(tac, st, groups, foes, ratio):
    m = _mem(tac)
    now = st.get("tick") or 0
    if m.get("last") is not None and now < m["last"]:   # a new battle
        for key in ("ext", "jobs", "sig", "said", "spot"):
            m.pop(key, None)
    m["last"] = now
    m["mode"] = None
    if ratio is None or ratio < FLD7_MASS_MIN or getattr(tac, "phase", None) not in PHASES:
        m.pop("ext", None)
        m.pop("jobs", None)
        return None
    foes = tac.foes(st) if foes is None else foes
    k = _Tick(tac, st, groups, foes, m)
    line = _line(k)
    if len(line) < 2:
        return None
    k.a = (sum(p[0] for p, _ in line.values()) / len(line), sum(p[1] for p, _ in line.values()) / len(line))
    his = _his_line(k)
    if not his:
        return None
    jobs = m.setdefault("jobs", {})
    ext = m.setdefault("ext", {})   # side -> [uid, ...] overlap units
    for s in list(ext):
        ext[s] = [u for u in ext[s] if u in k.by and u not in jobs]
    used = set(jobs) | {u for us in ext.values() for u in us}
    pos = {uid: (k.rel(p), w) for uid, (p, w) in line.items() if uid not in jobs}
    if not pos:
        return None
    lo = min(x - w / 2.0 for (x, _f), w in pos.values())
    hi = max(x + w / 2.0 for (x, _f), w in pos.values())
    edge = {1: max(x + w / 2.0 for _e, x, _f, w in his), -1: min(x - w / 2.0 for _e, x, _f, w in his)}
    end_unit = {1: max(his, key=lambda t: t[1] + t[3] / 2.0)[0], -1: min(his, key=lambda t: t[1] - t[3] / 2.0)[0]}
    c_line = _add(k.a, k.lat, (lo + hi) / 2.0)
    half = (hi - lo) / 2.0
    gap = _gap()
    moves, info = {}, {}
    budget = FLD7_UNITS
    plans = {}
    held = m.setdefault("held", {})   # side -> last tick its overlap was needed
    for s in (1, -1):
        if any(j.get("wing") == s for j in jobs.values()):   # wrapping: the rest of the overlap stays where it is
            last = m.get("spot") or {}
            ext[s] = [u for u in ext.get(s) or [] if u in last and k.ok_unit(k.by[u])]
            for uid in ext[s]:
                moves[uid] = (last[uid], None)
            budget -= len(ext[s])
            info[s] = ("wrapping", None)
            continue
        anch = _mod("twai_convexline").anchored(tac, s, c_line, k.fwd, k.lat, half)
        if anch:
            ext.pop(s, None)
            info[s] = ("anchored", anch)
            continue
        over = [uid for uid, ((x, _f), _w) in pos.items() if s * x > s * edge[s]]
        end_uid = max(pos, key=lambda u: s * pos[u][0][0])
        plans[s] = (hi if s > 0 else lo, _mod("twai_alone").overlap_depth(k, pos[end_uid][0][1]), over)   # ALN1
    if OF.LF2_ON:   # LF2: the other wing only when clearly better for 15 s or his line changed much
        OF.keep_side(tac, m, plans, info, edge, lo, hi, his, now)
    # free units for the overlap: line 2 first, then the reserve (it keeps the reserve rule's min_reserve, at least one)
    free = [u for u in tac.own(st) if k.roles.get(u["id"]) in ("line2", "reserve") and u["id"] not in jobs
            and k.ok_unit(u)]
    fid = {u["id"]: u for u in free}
    n_res = sum(1 for u in free if k.roles.get(u["id"]) == "reserve")
    for s in sorted(plans, key=lambda s: -len(ext.get(s) or [])):
        x0, f_end, over = plans[s]
        mine = [u for u in ext.get(s) or [] if u in fid][:budget]
        bound = _bound(k, end_unit[s])   # his end unit in melee: no new overlap, the placed one stays to wrap
        keep = bool(mine) and (bound or now - held.get(s, now) < FLD7_HOLD_S)
        spots, x = [], x0
        if over:
            info[s] = ("line", over)
        elif bound:
            info[s] = ("bound", None)
        else:
            while len(spots) < min(2, budget):
                n = len(spots)
                if n < len(mine):
                    pick = fid[mine[n]]
                else:
                    pool = [u for u in free if u["id"] not in used and u["id"] not in [q for q, _ in spots]
                            and (k.roles.get(u["id"]) != "reserve" or n_res > k.keep_res())]
                    if not pool:
                        break
                    guess = _add(_add(k.a, k.lat, x + s * (gap + _width(pool[0]) / 2.0)), k.fwd, f_end)
                    pool.sort(key=lambda u: (0 if k.roles.get(u["id"]) == "line2" else 1, FC._d(FC._p(u), guess),
                                             u["id"]))
                    pick = pool[0]
                w = _width(pick)
                xc = x + s * (gap + w / 2.0)
                spots.append((pick["id"], xc))
                x = xc + s * w / 2.0
                if s * xc > s * edge[s]:
                    break
            if spots and s * spots[-1][1] > s * edge[s]:
                bad = None
                for uid, xc in spots:
                    w = _width(k.by[uid])
                    for xx in (xc, xc + s * w / 2.0):
                        bad = bad or _blocked(tac, _add(_add(k.a, k.lat, xx), k.fwd, f_end))
                if bad:
                    ext.pop(s, None)
                    info[s] = ("blocked", bad)
                    continue
                held[s] = now
                keep = False
                info[s] = ("ext", [uid for uid, _ in spots])
            else:
                info[s] = ("short", None) if spots else ("none", None)
                spots = []
        if not spots and keep:   # the reason ended only now: the overlap stays FLD7_HOLD_S
            x = x0
            for uid in mine:
                w = _width(k.by[uid])
                xc = x + s * (gap + w / 2.0)
                spots.append((uid, xc))
                x = xc + s * w / 2.0
            info[s] = ("ext", list(mine))
        if not spots:
            ext.pop(s, None)
            continue
        ext[s] = [uid for uid, _ in spots]
        budget -= len(spots)
        for uid, xc in spots:
            used.add(uid)
            if k.roles.get(uid) == "reserve":
                n_res -= 1
            moves[uid] = (_add(_add(k.a, k.lat, xc), k.fwd, f_end), xc)
    for s in (1, -1):
        if s not in plans and info.get(s, (None,))[0] != "wrapping":
            ext.pop(s, None)
    _place(k, moves)
    m["mode"] = "overlap" if moves else "line"
    wraps = _wrap(k, pos, edge, end_unit, his, ext, jobs, info)
    if wraps:
        m["mode"] = "wrap"
    _log(k, info, ratio, end_unit, wraps)
    return m["mode"]


def _place(k, moves):
    """Overlap units to their spots at the line end, facing the line facing."""
    tac, m, now = k.tac, k.m, k.now
    AC = _mod("twai_arbclaim")
    spots = m.setdefault("spot", {})
    fa1 = k.st.get("fa1_face")
    for uid, (spot, _x) in sorted(moves.items()):
        last = spots.get(uid)
        if last is not None and FC._d(last, spot) <= FLD7_SPOT_M:
            spot = last
        spots[uid] = spot
        far = FC._d(FC._p(k.by[uid]), spot)
        grp = {"name": OVERLAP % uid, "units": [], "task": "move", "to": [spot[0], spot[1]], "shape": "free",
               "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
               "face": [spot[0] + k.fwd[0] * FLD7_FACE_M, spot[1] + k.fwd[1] * FLD7_FACE_M], "run": far > FLD7_RUN_M}
        AC.take(tac, k.groups, uid, grp, SRC, "overlap beyond his line end", now, until=now + FLD7_CLAIM_S)
        if isinstance(fa1, dict):
            fa1.pop(uid, None)
        try:
            tac.notes[uid] = "FLD7: overlap beyond his line end"
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- wrap

def _occupy(k):
    c, by = k.c, k.by
    for u in c.own:
        for e in c.touch.get(u["id"]) or []:
            c.add(e["id"], c.side(e, FC._p(u)), u["id"])
    for g in k.groups:
        us = g.get("units") or []
        if g.get("task") != "attack" or len(us) != 1 or g.get("target") not in c.foes \
                or str(g.get("name") or "").startswith("FLD7 "):
            continue
        u = by.get(us[0])
        if u is None or c.touch.get(u["id"]) or g.get("keep_range_m"):
            continue
        c.add(g["target"], c.come_side(g, u, c.foes[g["target"]]), u["id"])
    for uid, job in ((k.tac.__dict__.get("_h2") or {}).get("job") or {}).items():   # H2 side walks
        g = k.gof.get(uid)
        if g is not None and g.get("name") == "H2 %s" % uid and g.get("task") == "move" \
                and job.get("t") in c.foes and job.get("side"):
            c.add(job["t"], job["side"], uid)


def _others(c, eid, side, but):
    return [x for x in c.occ.get(eid, {}).get(side, []) if x != but]


def _bound(k, e):
    """An own unit touches e in its front sector."""
    c = k.c
    return any(c.side(e, FC._p(u)) == "front" for u in c.near_own.get(e["id"]) or [])


def _side_point(k, e, side, p=None):
    """(side point, allowed): pike targets only more than PIKE_MIN_DEG off their facing and binder front."""
    c = k.c
    pt = c.point(e, side, p)
    lim = float(getattr(_mod("twai_spearguard"), "PIKE_MIN_DEG", 90.0))
    if _pike(k.tac, e):
        f = c.front(e)
        if side in ("left", "right"):
            pt = _add(pt, f, -FLD7_PIKE_BACK_M)
        if _angle(f, (pt[0] - e["x"], pt[1] - e["z"])) <= lim:
            return pt, False
    # no side point (and no way to it) inside the front of any pike block of his nearby
    legs = [pt] if p is None else [pt, ((pt[0] + p[0]) / 2.0, (pt[1] + p[1]) / 2.0)]
    for q, _r, _kind in FC.his_units(k.tac, k.st):
        if q.get("bearing") is None or not _pike(k.tac, q):
            continue
        fb = (math.sin(math.radians(q["bearing"])), math.cos(math.radians(q["bearing"])))
        rb = (fb[1], -fb[0])
        for x in legs:
            v = (x[0] - q["x"], x[1] - q["z"])
            if 0.0 < _dot(v, fb) <= FLD7_PIKE_NEAR_M and abs(_dot(v, rb)) <= _width(q) / 2.0 + FLD7_PIKE_SIDE_M:
                return pt, False
    return pt, True


def _rider_near(k, s, wing_end):
    out = []
    for e, _r, kind in FC.his_units(k.tac, k.st):
        if kind != "rider" or k.c.near_own.get(e["id"]):
            continue
        p = FC._p(e)
        x, _f = k.rel(p)
        if s * x > 0 and FC._d(p, wing_end) <= FLD7_RIDER_M:
            out.append(e["id"])
    return sorted(out)


def _lane_free(k, u, x):
    w = _width(u)
    for e, _r, _kind in FC.his_units(k.tac, k.st):
        ex, ef = k.rel(FC._p(e))
        _ux, uf = k.rel(FC._p(u))
        if abs(ex - x) <= w / 2.0 + FLD7_LANE_M and 0.0 < ef - uf <= FLD7_LANE_FAR_M:
            return False
    return True


def _wrap(k, pos, edge, end_unit, his, ext, jobs, info):
    tac, c, now, by = k.tac, k.c, k.now, k.by
    _occupy(k)
    out = []
    # kept jobs first
    for uid in sorted(jobs):
        job = jobs[uid]
        u, e = by.get(uid), c.foes.get(job["e"])
        if u is None or e is None or e.get("routing") or u.get("routing") or uid in c.skip \
                or _others(c, e["id"], job["side"], uid) or not (c.touch.get(uid) or (k.ok_unit(u)
                                                                                      and k.may_side(u, e))):
            jobs.pop(uid, None)
            continue
        c.add(e["id"], job["side"], uid)
        out.append(uid)
    wing_n = {}
    for job in jobs.values():
        wing_n[job["wing"]] = wing_n.get(job["wing"], 0) + 1
    order = sorted(his, key=lambda t: t[1])
    for s in (1, -1):
        e0 = end_unit[s]
        if not _bound(k, e0) or wing_n.get(s, 0) >= FLD7_WRAP_MAX or OF.skip_wing(k.m, s):   # LF2: kept wing only
            continue
        wing_end = _add(k.a, k.lat, edge[s])
        riders = _rider_near(k, s, wing_end)
        if riders:
            _say(tac, k.m, "rider%d" % s, now, "FLD7: %s wrap waits: his riders %s near the wing, the overlap "
                 "guards the flank" % (SIDE_NAME[s], ", ".join(riders[:3])))
            continue
        # slots: his end unit's outer flank and rear, then the rear of his next unit inward
        seq = order if s < 0 else list(reversed(order))
        slots = []
        outer = c.lateral(e0, _add(FC._p(e0), k.lat, s * 100.0))
        slots.append((e0, outer))
        slots.append((e0, "rear"))
        if len(seq) > 1 and _bound(k, seq[1][0]):
            slots.append((seq[1][0], "rear"))
        # candidates: overlap units of this side, then free line 2 / reserve foot within reach (only on a wing
        # that overlaps his end: field.7 wraps after lengthening)
        cands = []
        for uid, ((x, _f), _w) in pos.items():
            u = by.get(uid)
            if u is not None and s * x > s * edge[s] and uid not in jobs and k.ok_unit(u) and _lane_free(k, u, x):
                cands.append(u)
        for uid in ext.get(s) or []:
            u = by.get(uid)
            if u is not None and uid not in jobs and k.ok_unit(u) and u not in cands:
                cands.append(u)
        if not cands:
            continue
        others = [u for u in tac.own(k.st) if k.roles.get(u["id"]) in ("line2", "reserve") and u["id"] not in jobs
                  and u not in cands and not any(u["id"] in us for us in ext.values())
                  and FC._d(FC._p(u), FC._p(e0)) <= FLD7_REACH_M and k.ok_unit(u)]
        n_res = sum(1 for u in tac.own(k.st) if k.roles.get(u["id"]) == "reserve" and u["id"] not in jobs
                    and not c.touch.get(u["id"]))
        for e, side in slots:
            if wing_n.get(s, 0) >= FLD7_WRAP_MAX:
                break
            if not c.can(e, side):
                continue
            pool = cands + [u for u in others if k.roles.get(u["id"]) != "reserve" or n_res > k.keep_res()]
            if not pool:
                break
            best = None
            for u in pool:
                if (side in ("left", "right") and c.lateral(e, FC._p(u)) != side) or not k.may_side(u, e):
                    continue   # LC1/LC2: a line 1 unit beyond LC1_NEAR_M of e keeps its place
                pt, ok = _side_point(k, e, side, FC._p(u))
                if not ok:
                    continue
                d = FC._d(FC._p(u), pt)
                if best is None or (d, u["id"]) < (best[0], best[1]["id"]):
                    best = (d, u)
            if best is None:
                continue
            u = best[1]
            if u in cands:
                cands.remove(u)
            else:
                others.remove(u)
                if k.roles.get(u["id"]) == "reserve":
                    n_res -= 1
            for us in ext.values():
                if u["id"] in us:
                    us.remove(u["id"])
            jobs[u["id"]] = {"e": e["id"], "side": side, "t0": now, "hit": None, "wing": s}
            c.add(e["id"], side, u["id"])
            wing_n[s] = wing_n.get(s, 0) + 1
            out.append(u["id"])
    AC = _mod("twai_arbclaim")
    fa1 = k.st.get("fa1_face")
    for uid in sorted(set(out)):
        job = jobs.get(uid)
        if job is None:
            continue
        u, e = by[uid], c.foes[job["e"]]
        pt, _ok = _side_point(k, e, job["side"], FC._p(u))
        if job["hit"] is None and not c.touch.get(uid) and FC._d(FC._p(u), pt) > FLD7_REACHED_M \
                and now - job["t0"] < FLD7_GO_S:
            grp = {"name": WRAP % uid, "units": [], "task": "move", "to": [pt[0], pt[1]], "shape": "free",
                   "positions": [{"unit": uid, "x": pt[0], "z": pt[1]}], "face": [e["x"], e["z"]], "run": True}
        else:
            if job["hit"] is None:
                job["hit"] = now
            grp = {"name": WRAP % uid, "units": [], "task": "attack", "target": e["id"], "run": True,
                   "on_target_lost": "halt", "attack_from": "rear" if job["side"] == "rear" else "flank"}
        AC.take(tac, k.groups, uid, grp, SRC, "wraps %s from its %s" % (e["id"], job["side"]), now,
                until=now + FLD7_CLAIM_S)
        if isinstance(fa1, dict):
            fa1.pop(uid, None)
        try:
            tac.notes[uid] = "FLD7: wraps %s from its %s" % (e["id"], job["side"])
        except Exception:  # noqa: BLE001
            pass
    return sorted(set(out))


# ---------------------------------------------------------------- logs

def _log(k, info, ratio, end_unit, wraps):
    m, tac, now = k.m, k.tac, k.now
    parts = []
    for s in (1, -1):
        kind, val = info.get(s, (None, None))
        nm = SIDE_NAME[s]
        if kind == "ext":
            parts.append("%s: line lengthened by %s beyond his end %s" % (nm, ", ".join(val), end_unit[s]["id"]))
        elif kind == "line":
            parts.append("%s: line 1 overlaps his end %s (%s)" % (nm, end_unit[s]["id"], ", ".join(sorted(val)[:2])))
        elif kind == "anchored":
            parts.append("%s flank anchored on %s, no overlap" % (nm, val))
        elif kind == "blocked":
            parts.append("%s: no overlap into %s" % (nm, val))
        elif kind == "short":
            parts.append("%s: his line too wide to overlap with %d units" % (nm, FLD7_UNITS))
    jobs = m.get("jobs") or {}
    for uid in wraps:
        j = jobs.get(uid)
        if j:
            parts.append("%s wraps %s from its %s" % (uid, j["e"], j["side"] if j["side"] == "rear"
                                                      else j["side"] + " flank"))
    sig = tuple(parts)
    if parts and sig != m.get("sig"):
        if _say(tac, m, "sig%s" % (sig,), now, "FLD7: more mass (power ratio %.2f); %s" % (ratio, "; ".join(parts))):
            m["sig"] = sig
