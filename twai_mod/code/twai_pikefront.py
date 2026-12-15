"""twai_pikefront.py - PIKE1 (owner rule 26.11., session 20261126_125743 battle 3): against an enemy pike front TWAI
first kills the OTHER units and avoids the pikes; only then one unit keeps the pikes busy from a wall end without
attacking while another goes round that end into their flank or rear.

Battle 3: the own camel riders A1.3 rode twice into the player's pike wall E1.3-E1.8. The hunt and the hammer took the
javelins E1.10 behind the wall as soft prey, PA1 took a side through the pikes when no side was free, BF1 made the
wavering rider its flanker and held it against F5's pull-out, and the hammer arc ran along the pike line.

Model (update, once per tactician tick, field battles only): contiguous known enemy pike units (twai_pikes.pike, from
tac.foes: visible units only, never an unseen one) form one wall with a facing, two ends and the cover at each end
(other enemy units near the end). st["pike1"] (also tac._pike1) holds the walls and the zones for the executor: the
front and the body of every pike (riders PIKE1_FRONT_M, foot PIKE1_FOOT_FRONT_M), for riders also the front of every
free (not bound) enemy spear unit. A way "crosses" a zone when the segment enters it (exact segment and rectangle
test). A mover that already stands in a zone only crosses it through the body.
Hooks (each behind PIKE1_ON):
- twai_patharound._route (executor): no side whose way crosses a zone or (riders) that an enemy pike or free spear
  closes (the PA1 cluster members included); the other side, else round a wall end, else hold (backed out of a front).
  PIKE1_SIDE_KEEP_ON: the chosen other side or wall end is kept PIKE1_SIDE_KEEP_S while free and the goal stays.
- twai_tactics: hammer_groups hunt prey, flank_order kept target (every tick), soft() and pick() pool, _hammer_route
  arc waypoint: prey that only the way through a front reaches is no prey (a kept target is dropped too); while a
  reachable non-pike target is in the pool the pikes are left out;
  an arc waypoint behind a front goes round the wall end. missile_groups: a pike costs PIKE1_MISSILE_PEN_M while a
  non-pike target is in reach (both target choices).
- twai_pairgreedy: a pike costs PIKE1_PAIR_PEN_M in the lane pairing of non-phalanx foot (the cover first).
- twai_bindfirst: a rider needs PIKE1_RIDER_MEN of its start men, an H1 break score below PIKE1_RIDER_BREAK, a level
  below PIKE1_RIDER_LEVEL and no contact with a pike front; a rider counts as a side attacker only outside the front
  sector; a pike case only on a wall end, one per wall, when that end is clear or no other enemy is reachable; the
  binder pins from PIKE1_PIN_DEG off the end's facing on the outer side and never goes in (own even pikes excepted);
  the foot flanker waits on the outer side.
- twai_pikes._one: no PK1 flanker for wall pikes BF1 may not take yet (middle pikes, covered ends while others remain).
- twai_cavcycle._arb_put: an F5 or SR1 out move off a pike front asks and claims as PIKE1 (class safety 60, above BF1
  50), twai_arbiter.OWNERS row "PIKE1 ".
Log lines "PIKE1: ...", at most one per kind and unit every PIKE1_SAY_S (executor lines are buffered and written by the
next update). No import of twai_tactics at load time (no cycle). Never raises.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

PIKE1_ON = True             # owner 26.11.: against a pike front other units first, no rides through the pikes
PIKE1_JOIN_M = 30.0         # guessed: two pike units belong to one wall when the gap between their sides is at most this
PIKE1_JOIN_DEG = 45.0       # ... and their facings differ by at most this
PIKE1_FRONT_M = 40.0        # riders: a pike's front zone reaches this far ahead of its centre (the PK2 spot, 47 m, is out)
PIKE1_FOOT_FRONT_M = 12.0   # foot: the body and a thin front only (PK1 governs pike fronts for foot)
PIKE1_SPEAR_FRONT_M = 30.0  # riders: the front zone of a free enemy spear unit
PIKE1_TFRONT_M = 12.0       # the target pike's own zone counts only from this far ahead (flank and rear approach free)
PIKE1_LAT_M = 10.0          # a zone is this much wider than the unit on each side
PIKE1_BODY_M = 12.0         # ... and reaches this far behind the centre (through the body)
PIKE1_COVER_M = 80.0        # guessed: other enemy units this close to a wall end are its cover
PIKE1_END_M = 45.0          # a way round a wall end passes this far beyond the end zone (PA1_SPEAR_SIDE_M about)
PIKE1_DETOUR = 2.0          # a way round a wall end counts while it is at most this times the straight way ...
PIKE1_DETOUR_M = 150.0      # ... plus this
PIKE1_GEN_END_M = 10.0      # owner 02.12.: the general's way round a wall end passes this much farther out (0 = as riders)
PIKE1_GEN_DETOUR_M = 30.0   # ... and his detour may be this much longer (the wider bend; owner: only a little more)
PIKE1_REACH_M = 400.0       # guessed: other enemy units farther than this from the own army are out of reach
PIKE1_MISSILE_PEN_M = 150.0   # missiles: a pike costs this many metres more while a non-pike target is in reach
PIKE1_MISSILE_REACH_M = 40.0  # ... "in reach": within the missile range plus this
PIKE1_PAIR_PEN_M = 40.0     # line pairing (PG1 lane): a pike costs this many metres more
PIKE1_RIDER_MEN = 0.5       # BF1 rider: at least this share of its start men (battle 3: 48 of 90, then 27)
PIKE1_RIDER_BREAK = 60      # ... and an H1 break score below this (F5_BREAK; battle 3: 64 to 79)
PIKE1_RIDER_LEVEL = 4       # ... and an H1 level below this (wavering, BF1_WAVER_LEVEL)
PIKE1_TOUCH_M = 35.0        # a rider this close in a pike's front sector touches the pike front (CONTACT x 1.4)
PIKE1_PIN_DEG = 30.0        # the pinner stands this far off the wall end's facing on the outer side (front sector 60)
PIKE1_BACK_M = 15.0         # a held mover inside a front backs out to this beyond the zone edge
PIKE1_KEEP_S = 10          # a dropped kept hammer target is not dropped again for this long (no churn)
PIKE1_SIDE_KEEP_ON = True   # fix 02.12. (la1 scene 6, A1.7): a mover keeps the side / wall end PIKE1 chose (no zigzag)
PIKE1_SIDE_KEEP_S = 8       # for this long while that way stays free (guessed)
PIKE1_SIDE_GOAL_M = 30.0    # and while its goal moved at most this far (guessed)
PIKE1_SAY_S = 20            # the same log kind for the same unit at most every this many seconds
PIKE1_LINES_MAX = 200       # buffered executor log lines kept at most
KEY = "pike1"

_LINES = []
_SAID = {}


# ---------------------------------------------------------------- small helpers

from twai_unitq import mod_get as _m


from twai_unitq import xz_float as _p


def _d(a, b):
    if isinstance(a, dict):
        a = _p(a)
    if isinstance(b, dict):
        b = _p(b)
    return math.hypot(a[0] - b[0], a[1] - b[1])


from twai_unitq import bearing_unit_f as _fv   # P2b T08 M1


def _hw(u):
    try:
        return _m("twai_patharound").half_width(u)
    except Exception:  # noqa
        return 20.0


def _ang(a, b):
    x = abs((float(a) - float(b)) % 360.0)
    return min(x, 360.0 - x)


def _now(tac=None, st=None):
    if st is not None:
        return st.get("tick") or 0
    return getattr(tac, "tick", 0) or 0


def _say(now, kind, uid, text, tac=None):
    """One line per kind and unit every PIKE1_SAY_S; without tac.log the line waits in _LINES for the next update."""
    k = (kind, uid)
    last = _SAID.get(k)
    if last is not None and 0 <= now - last < PIKE1_SAY_S:
        return
    _SAID[k] = now
    log = getattr(tac, "log", None) if tac is not None else None
    if callable(log):
        log(text)
    else:
        _LINES.append(text)
        del _LINES[:-PIKE1_LINES_MAX]


def _flush(tac):
    log = getattr(tac, "log", None)
    while _LINES and callable(log):
        log(_LINES.pop(0))


def _cav(tac, u):
    if u.get("kind") == "cav" or u.get("general"):
        return True
    try:
        return _m("twai_tactics").is_cav(tac.db.role_of(u))
    except Exception:  # noqa
        return False


def _data(st=None, tac=None):
    """The published model: st["pike1"], else tac._pike1 of this tick; None when off, outside the field or stale."""
    if not PIKE1_ON:
        return None
    d = (st or {}).get(KEY) if st is not None else None
    if d is None and tac is not None:
        d = tac.__dict__.get("_pike1")
        if d is not None and d.get("tick") != getattr(tac, "tick", None):
            return None
    return d


# ---------------------------------------------------------------- geometry

def _seg(p, q, z, f0, f1, w):
    """The segment p -> q meets zone z's rectangle (forward f0..f1 along its facing, lateral -w..w): Liang-Barsky."""
    fx, fz = z["f"]
    lx, lz = -fz, fx
    ax, az, bx, bz = p[0] - z["x"], p[1] - z["z"], q[0] - z["x"], q[1] - z["z"]
    pf, pl = ax * fx + az * fz, ax * lx + az * lz
    df, dl = bx * fx + bz * fz - pf, bx * lx + bz * lz - pl
    t0, t1 = 0.0, 1.0
    for a, b in ((-df, pf - f0), (df, f1 - pf), (-dl, pl + w), (dl, w - pl)):
        if abs(a) < 1e-9:
            if b < 0:
                return False
            continue
        r = b / a
        if a < 0:
            if r > t1:
                return False
            t0 = max(t0, r)
        else:
            if r < t0:
                return False
            t1 = min(t1, r)
    return t0 <= t1


def _front_of(z, cav):
    if z["pike"]:
        return PIKE1_FRONT_M if cav else PIKE1_FOOT_FRONT_M
    return PIKE1_SPEAR_FRONT_M


def crossed(d, p, q, cav, tid=None, free_t=False):
    """Id of the first zone the way p -> q crosses, else None. tid: the target (a pike target: only its front part for
    riders; foot or free_t: its zone does not count; a spear target never counts, SP1 governs it)."""
    if not d:
        return None
    for z in d["zones"] + (d["spears"] if cav else []):
        tgt = z["id"] == tid
        if tgt and (free_t or not cav or not z["pike"]):
            continue
        f0, f1, w = (PIKE1_TFRONT_M if tgt else -PIKE1_BODY_M), _front_of(z, cav), z["hw"] + PIKE1_LAT_M
        if not _seg(p, q, z, f0, f1, w) or (not cav and not tgt and _seg(q, q, z, f0, f1, w)):
            continue   # foot: a goal inside the zone was chosen by another module (PK1 spots, own phalanx slots)
        if _seg(p, p, z, f0, f1, w):   # the mover stands in it already (contact): only the way through the body counts
            if _seg(p, p, z, -PIKE1_BODY_M, PIKE1_BODY_M, z["hw"]) or \
                    not _seg(p, q, z, -PIKE1_BODY_M, PIKE1_BODY_M, z["hw"]):
                continue
        return z["id"]
    return None


def _corners(d, w, end, p, q, cav, tid, gen=False):
    """Waypoints round the wall end: in front beyond the end, behind beyond the end, behind a target wall pike."""
    f, l, s = w["f"], w["l"], end["s"]
    front = (PIKE1_FRONT_M if cav else PIKE1_FOOT_FRONT_M) + PIKE1_BACK_M
    back = PIKE1_BODY_M + 25.0
    out = end["hw"] + PIKE1_LAT_M + PIKE1_END_M + (PIKE1_GEN_END_M if gen else 0.0)
    ex, ez = end["x"] + l[0] * s * out, end["z"] + l[1] * s * out
    A = (ex + f[0] * front, ez + f[1] * front)
    B = (ex - f[0] * back, ez - f[1] * back)

    def fw(r):
        return (r[0] - end["x"]) * f[0] + (r[1] - end["z"]) * f[1]
    pin, qin = fw(p) > 0, fw(q) > 0
    pts = ([A] if pin else [B]) + ([] if pin == qin else ([B] if pin else [A]))
    if not qin and tid in d["member"]:
        zt = next((z for z in d["zones"] if z["id"] == tid), None)
        if zt is not None:
            pts.append((zt["x"] - zt["f"][0] * back, zt["z"] - zt["f"][1] * back))
    return pts


def way(d, p, q, cav, tid=None, free_t=False, gen=False):
    """[] = the straight way is free, [points] = round a wall end, None = no way without crossing a front."""
    return _way(d, p, q, cav, tid, free_t, gen)[0]


def _way(d, p, q, cav, tid=None, free_t=False, gen=False, prefer=None):
    """(way(), the wall end (x, z) it goes round or None). prefer: a kept wall end (x, z): its way while free and
    within the detour limit, even when another end is shorter (PIKE1_SIDE_KEEP_ON)."""
    if not d or crossed(d, p, q, cav, tid, free_t) is None:
        return [], None
    best, kept = None, None
    for w in d["walls"]:
        for end in w["ends"]:
            pts = _corners(d, w, end, p, q, cav, tid, gen)
            path = [p] + pts + [q]
            if any(crossed(d, a, b, cav, tid, free_t) is not None for a, b in zip(path, path[1:])):
                continue
            L = sum(_d(a, b) for a, b in zip(path, path[1:]))
            e = (L, pts, (end["x"], end["z"]))
            if best is None or L < best[0]:
                best = e
            if prefer is not None and _d(e[2], prefer) <= PIKE1_SIDE_GOAL_M and (kept is None or L < kept[0]):
                kept = e
    lim = PIKE1_DETOUR * _d(p, q) + PIKE1_DETOUR_M + (PIKE1_GEN_DETOUR_M if gen else 0.0)
    best = kept if kept is not None and kept[0] <= lim else best
    if best is None or best[0] > lim:
        return None, None
    return best[1], best[2]


def _back(d, here, cav):
    """A mover standing in a pike front: the point straight out of it (PIKE1_BACK_M beyond the edge), else None."""
    for z in (d or {}).get("zones") or ():
        f1 = _front_of(z, cav)
        if _seg(here, here, z, 0.0, f1, z["hw"] + PIKE1_LAT_M):
            fw = (here[0] - z["x"]) * z["f"][0] + (here[1] - z["z"]) * z["f"][1]
            k = f1 + PIKE1_BACK_M - fw
            return (here[0] + z["f"][0] * k, here[1] + z["f"][1] * k)
    return None


# ---------------------------------------------------------------- the model (tactician, once per tick)

def _zone(e, pike, bound=False):
    return {"id": e["id"], "x": float(e["x"]), "z": float(e["z"]), "f": _fv(e["bearing"]), "hw": _hw(e), "pike": pike,
            "bound": bound}


def _walls(pikes):
    n = len(pikes)
    par = list(range(n))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            a, b = pikes[i], pikes[j]
            if _d(a, b) - _hw(a) - _hw(b) <= PIKE1_JOIN_M and _ang(a["bearing"], b["bearing"]) <= PIKE1_JOIN_DEG:
                par[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(pikes[i])
    walls = []
    for k, mem in enumerate(sorted(groups.values(), key=lambda g: min(e["id"] for e in g))):
        fx = sum(_fv(e["bearing"])[0] for e in mem)
        fz = sum(_fv(e["bearing"])[1] for e in mem)
        nf = math.hypot(fx, fz) or 1.0
        f = (fx / nf, fz / nf)
        l = (-f[1], f[0])
        c = (sum(e["x"] for e in mem) / len(mem), sum(e["z"] for e in mem) / len(mem))
        mem = sorted(mem, key=lambda e: (e["x"] - c[0]) * l[0] + (e["z"] - c[1]) * l[1])
        ends = []
        for s, e in ((-1.0, mem[0]), (1.0, mem[-1])):
            hw = _hw(e)
            ends.append({"id": e["id"], "s": s, "hw": hw, "x": float(e["x"]), "z": float(e["z"]),
                         "pt": (e["x"] + l[0] * s * hw, e["z"] + l[1] * s * hw), "cover": []})
        walls.append({"id": "W%d" % (k + 1), "m": [e["id"] for e in mem], "f": f, "l": l, "c": c, "ends": ends})
    return walls


def update(tac, st):
    """Tactician.step hook after H1: walls, zones, riders on a pike front, other reachable enemies -> st["pike1"]."""
    if not PIKE1_ON:
        return
    try:
        _flush(tac)
        st[KEY] = tac.__dict__["_pike1"] = None
        if not _m("twai_pikepin").field(tac):
            return
        d = _build(tac, st, _now(st=st))
        st[KEY] = tac.__dict__["_pike1"] = d
    except Exception as e:  # noqa: BLE001
        if not tac.__dict__.get("_pike1_err"):
            tac.__dict__["_pike1_err"] = True
            try:
                tac.log("PIKE1 error: %s" % e)
            except Exception:  # noqa
                pass


def _build(tac, st, now):
    PK, PP, FL = _m("twai_pikes"), _m("twai_pikepin"), _m("twai_flankrule")
    foes = [e for e in tac.foes(st) if not TRIP.rt(e, "T01-372", "twai_pikefront._build") and (e.get("men") or 0) > 0 and e.get("kind") != "ship"]
    pikes = [e for e in foes if e.get("bearing") is not None and e.get("visible") is not False
             and PK.pike(tac.db, e.get("type"))]
    walls = _walls(pikes)
    member = {eid: i for i, w in enumerate(walls) for eid in w["m"]}
    zones = [_zone(e, True, FL.bound(st, e, "", ())) for e in pikes]
    spears = [_zone(e, False) for e in foes if e["id"] not in member and e.get("bearing") is not None
              and e.get("visible") is not False and PP._spear(tac, e) and not FL.bound(st, e, "", ())]
    d = {"tick": now, "walls": walls, "member": member, "zones": zones, "spears": spears, "touch": set(),
         "others": False}
    if not walls:
        return d
    others = [e for e in foes if e["id"] not in member]
    for w in walls:
        for end in w["ends"]:
            lo = (end["x"] - w["c"][0]) * w["l"][0] + (end["z"] - w["c"][1]) * w["l"][1]
            end["cover"] = [e["id"] for e in others if _d(end["pt"], e) <= PIKE1_COVER_M
                            and end["s"] * ((e["x"] - w["c"][0]) * w["l"][0] + (e["z"] - w["c"][1]) * w["l"][1] - lo)
                            >= -end["hw"]]
    own = [u for u in tac.own(st) if not TRIP.rt(u, "T01-373", "twai_pikefront._build") and (u.get("men") or 0) > 0]
    for u in own:
        if _cav(tac, u) and any(_d(u, z) < PIKE1_TOUCH_M and PK._front(_as_unit(z), u) for z in zones):
            d["touch"].add(u["id"])
    if own:
        ref = (sum(u["x"] for u in own) / len(own), sum(u["z"] for u in own) / len(own))
        d["others"] = any(_d(ref, e) <= PIKE1_REACH_M and way(d, ref, _p(e), False, e["id"], True) is not None
                          for e in others)   # foot rules: the line may walk round a wall end to them
    for w in walls:
        names = ", ".join(w["m"])
        ends = " and ".join("%s (%s)" % (e["id"], ", ".join(e["cover"]) if e["cover"] else "clear") for e in w["ends"])
        _say(now, "wall", names, "PIKE1: pike wall %s %s facing %.0f deg, ends %s%s" % (
            w["id"], names, math.degrees(math.atan2(w["f"][0], w["f"][1])) % 360, ends,
            "" if d["others"] else ", no other enemy in reach"), tac)
    return d


def _as_unit(z):
    """A zone as the minimal unit dict twai_pikes._front reads (x, z, bearing)."""
    return {"x": z["x"], "z": z["z"], "bearing": math.degrees(math.atan2(z["f"][0], z["f"][1])) % 360}


# ---------------------------------------------------------------- tactician side: targets

def reachable(tac, st, u, e):
    """u reaches e without crossing a pike front (straight or round a wall end). True without walls."""
    d = _data(st, tac)
    if not d or not d["walls"] or e is None:
        return True
    try:
        cav = _cav(tac, u)
        return way(d, _p(u), _p(e), cav, e["id"], free_t=not cav) is not None
    except Exception:  # noqa
        return True


def prey_ok(tac, st, u, e):
    """flank_order soft(): False (and a log line) for prey only the way through a pike front reaches."""
    if reachable(tac, st, u, e):
        return True
    _say(_now(tac, st), "prey", u["id"], "PIKE1: %s refuses the prey %s behind the pike front (no way round)" % (
        u["id"], e["id"]), tac)
    return False


def prey(tac, st, units, pool):
    """hammer_groups hunt: missiles every hunter reaches without crossing a pike front."""
    return [e for e in pool if all(prey_ok(tac, st, u, e) for u in units)]


def hammer_pool(tac, st, u, pool):
    """flank_order pick(): reachable targets only; while a non-pike one is left, the pikes are left out."""
    CS = _m("twai_cavspear")
    if CS.SP2_FIELD_ON:   # SP2 fix 15.12.: no spears the SP2 cycle just threw a rider out of (spear gate)
        pool = [e for e in pool if CS.spear_ok(tac, st, u, e, (), "HM")[0]]
    d = _data(st, tac)
    if not d or not d["walls"] or not pool:
        return pool
    keep = [e for e in pool if reachable(tac, st, u, e)]
    other = [e for e in keep if e["id"] not in d["member"]]
    out = other or keep
    gone = [e["id"] for e in pool if e not in out]
    if gone and out:
        _say(_now(tac, st), "pool", u["id"], "PIKE1: hammer %s leaves %s for %s (other units first, no way through "
             "the pikes)" % (u["id"], ", ".join(gone), ", ".join(e["id"] for e in out)), tac)
    return out


def _softish(tac, st, e, foes):
    """Missile foot without a free spear or free rider within 60 m (as flank_order soft())."""
    T, FL = _m("twai_tactics"), _m("twai_flankrule")
    r = tac.db.role_of(e)
    if not (T.is_missile(r) and not T.is_cav(r)):
        return False
    return not any(x["id"] != e["id"] and _d(x, e) < 60 and not FL.bound(st, x, "", ()) and (
        T.is_spear(tac.db.get(x["type"]) or {}, tac.db.role_of(x)) or T.is_cav(tac.db.role_of(x))) for x in foes)


def drop_kept(tac, st, u, target, foes):
    """flank_order, every tick: drop the kept hammer target when no way reaches it without crossing a pike front, or
    when it is a wall pike while a bound or easy non-pike target is reachable (at most once per target and
    PIKE1_KEEP_S; never in contact, never for a rider already in the pike's flank)."""
    CS = _m("twai_cavspear")
    if CS.SP2_FIELD_ON and target is not None and not tac.contacts(u, [target]) and not CS.spear_ok(
            tac, st, u, target, (), "HM")[0]:
        return True   # SP2 fix 15.12.: F5 rode the rider back into spears it was thrown out of: another target
    d = _data(st, tac)
    if not d or not d["walls"] or target is None or tac.contacts(u, [target]):
        return False
    try:
        now, uid, tid = _now(tac, st), u["id"], target["id"]
        kd = tac.__dict__.setdefault("_pike1_kd", {})
        if kd.get(uid, (None, -1))[0] == tid and now < kd[uid][1]:
            return False
        why = None
        if not reachable(tac, st, u, target):
            why = "no way to it without crossing a pike front"
        elif tid in d["member"] and (in_front(target, u) or _d(u, target) >= 60):
            FL = _m("twai_flankrule")
            alt = [e for e in foes if e["id"] not in d["member"] and not e.get("routing")
                   and (FL.bound(st, e, uid, ()) or _softish(tac, st, e, foes)) and reachable(tac, st, u, e)]
            if alt:
                why = "the other units first (%s)" % ", ".join(e["id"] for e in alt[:3])
        if why is None:
            return False
        kd[uid] = (tid, now + PIKE1_KEEP_S)
        _say(now, "kept", uid, "PIKE1: hammer %s drops its target %s: %s" % (uid, tid, why), tac)
        return True
    except Exception:  # noqa
        return False


def hammer_wp(tac, u, wp, target):
    """_hammer_route: an arc waypoint whose way crosses a pike front goes round the wall end, else the rider holds
    (out of a front)."""
    d = _data(None, tac)
    if not d or not d["walls"]:
        return wp
    try:
        here, cav = _p(u), _cav(tac, u)
        tid = target["id"] if target else None
        wp = (float(wp[0]), float(wp[1]))
        z = crossed(d, here, wp, cav, tid)
        if z is None:
            return wp
        w = way(d, here, wp, cav, tid, gen=bool(u.get("general")))   # owner 02.12.: the general a little wider
        pt = w[0] if w else (_back(d, here, cav) or here)
        _say(_now(tac), "arc", u["id"], "PIKE1: hammer %s arc crosses the pike front of %s: %s (%.0f, %.0f)" % (
            u["id"], z, "round the wall end to" if w else "holds at", pt[0], pt[1]), tac)
        return pt
    except Exception:  # noqa
        return wp


def arc_keep(tac, u, target, raw, wp):
    """_hammer_route (fix 02.12., la1 scene 6): clear_path's push of the arc point raw -> wp (away from enemies) is kept
    PIKE1_SIDE_KEEP_S for the same target and arc point (PIKE1_SIDE_GOAL_M): a smaller or no push returns the kept
    offset, a push as wide or wider replaces it. No jump every tick at the FLANK_CLEAR edge."""
    if not PIKE1_SIDE_KEEP_ON:
        return wp
    try:
        uid, tid, now = u["id"], (target or {}).get("id"), _now(tac)
        raw, wp = (float(raw[0]), float(raw[1])), (float(wp[0]), float(wp[1]))
        k = tac.__dict__.setdefault("_pike1_ak", {})
        e = k.get(uid)
        if e is not None and not (e[0] == tid and _d(e[1], raw) <= PIKE1_SIDE_GOAL_M
                                  and 0 <= now - e[3] < PIKE1_SIDE_KEEP_S):
            k.pop(uid, None)
            e = None
        push = _d(raw, wp)
        if e is not None and push < _d(e[1], e[2]) - 0.5:
            return (raw[0] + e[2][0] - e[1][0], raw[1] + e[2][1] - e[1][1])
        if push > 0.5:
            if e is None:
                _say(now, "arckeep", uid, "PIKE1: hammer %s keeps its arc point pushed out to (%.0f, %.0f) (%d s)" % (
                    uid, wp[0], wp[1], PIKE1_SIDE_KEEP_S), tac)
            k[uid] = (tid, raw, wp, now)
        return wp
    except Exception:  # noqa
        return wp


def missile_pen(tac, st, u, e, rng):
    """missile_groups pref (metres): a pike costs PIKE1_MISSILE_PEN_M while a non-pike target is in reach."""
    d = _data(st, tac)
    if not d or e["id"] not in d["member"]:
        return 0.0
    reach = float(rng or 120) + PIKE1_MISSILE_REACH_M
    alt = [x for x in tac.foes(st) if x["id"] not in d["member"] and not TRIP.rt(x, "T01-375", "twai_pikefront.missile_pen") and _d(u, x) <= reach]
    return PIKE1_MISSILE_PEN_M if alt else 0.0


def missile_target(tac, st, u, t, rng):
    """missile_groups engage branch: a pike target gives way to the nearest non-pike target in reach."""
    d = _data(st, tac)
    if not d or t is None or t["id"] not in d["member"]:
        return t
    reach = float(rng or 120) + PIKE1_MISSILE_REACH_M
    alt = [x for x in tac.foes(st) if x["id"] not in d["member"] and not TRIP.rt(x, "T01-376", "twai_pikefront.missile_target") and _d(u, x) <= reach]
    if not alt:
        return t
    n = min(alt, key=lambda x: _d(u, x))
    _say(_now(tac, st), "missile", u["id"], "PIKE1: %s shoots %s instead of the pikes %s (other units first)" % (
        u["id"], n["id"], t["id"]), tac)
    return n


def pair_pen(tac, st, u, e):
    """PG1 lane pairing: a pike costs PIKE1_PAIR_PEN_M for non-phalanx foot."""
    d = _data(st, tac)
    if not d or e["id"] not in d["member"] or u.get("kind") != "inf":
        return 0.0
    try:
        if _m("twai_flankrule").phalanx(tac, u):
            return 0.0
    except Exception:  # noqa
        pass
    return PIKE1_PAIR_PEN_M


# ---------------------------------------------------------------- BF1 and PK1

def rider_fit(tac, u, st=None):
    """BF1 rider: enough men, not near break or wavering (H1), not in contact with a pike front."""
    if not PIKE1_ON:
        return True
    try:
        uid = u["id"]
        m0 = (getattr(tac, "init_men", None) or {}).get(uid) or u.get("men") or 0
        men = u.get("men") or 0
        why = "%d of %d men" % (men, m0) if m0 > 0 and men < PIKE1_RIDER_MEN * m0 else None
        h1 = getattr(tac, "h1", None)
        sc = h1.score(uid) if why is None and callable(getattr(h1, "score", None)) else None
        lv = h1.level(uid) if why is None and callable(getattr(h1, "level", None)) else None
        if why is None and sc is not None and sc >= PIKE1_RIDER_BREAK:
            why = "break score %d" % sc
        if why is None and lv is not None and lv >= PIKE1_RIDER_LEVEL:
            why = "combat state %d" % lv
        d = _data(st, tac)
        if why is None and d and uid in d["touch"]:
            why = "in contact with a pike front"
        if why is None:
            return True
        _say(_now(tac, st), "rider", uid, "PIKE1: BF1 takes no rider %s (%s)" % (uid, why), tac)
        return False
    except Exception:  # noqa
        return True


def in_front(E, u):
    """u stands in E's front sector (twai_pikes._front)."""
    try:
        return bool(_m("twai_pikes")._front(E, u))
    except Exception:  # noqa
        return False


def _end(d, eid):
    """The end of eid's wall BF1 may take now: eid is an end pike and that end is clear, or no other enemy is in
    reach (then the end with the least cover). None otherwise."""
    if not d or eid not in d["member"]:
        return None
    ends = [e for e in d["walls"][d["member"][eid]]["ends"] if e["id"] == eid]
    if not ends:
        return None
    clear = [e for e in ends if not e["cover"]]
    if clear:
        return clear[0]
    return None if d["others"] else min(ends, key=lambda e: len(e["cover"]))


def flank_side(tac, P, s, lat):
    """twai_pikes._cav_order: a forced flank on a free wall end goes round that end (its outer side in tac's lat)."""
    d = _data(None, tac)
    end = _end(d, P["id"]) if d else None
    if end is None:
        return s
    l = d["walls"][d["member"][P["id"]]]["l"]
    k = (l[0] * lat[0] + l[1] * lat[1]) * end["s"]
    return s if abs(k) < 1e-6 else (1 if k > 0 else -1)


def bf1_spears(tac, st, spears, cases):
    """BF1 case pass: running cases, other spears, and per pike wall at most one new case on a free wall end."""
    d = _data(st, tac)
    if not d or not d["walls"]:
        return spears
    out, walls, now = [], {}, _now(tac, st)
    for E in spears:
        eid = E["id"]
        if eid in cases or eid not in d["member"]:
            out.append(E)
            continue
        wi = d["member"][eid]
        if any(x in cases for x in d["walls"][wi]["m"]) or _end(d, eid) is None:
            continue
        walls.setdefault(wi, []).append(E)
    for wi, cand in walls.items():
        E = min(cand, key=lambda e: (len(_end(d, e["id"])["cover"]), e["id"]))
        out.append(E)
    for wi, w in enumerate(d["walls"]):
        if wi not in walls and not any(x in cases for x in w["m"]):
            _say(now, "bf1wait", w["id"], "PIKE1: %s not pinned yet: %s" % (
                w["id"], "cover at both ends (%s), the other units first" % ", ".join(
                    sorted(set(c for e in w["ends"] for c in e["cover"]))) if d["others"] else "no free end"), tac)
    return out


def no_go(tac, E, better):
    """BF1 _binder: on a wall pike the binder pins from its spot and never goes in (own even pikes excepted)."""
    d = _data(None, tac)
    return bool(d and not better and E["id"] in d["member"])


def no_flank(tac, st, P):
    """PK1: no flanker for a wall pike BF1 may not take yet (a middle pike, a covered end while others remain)."""
    d = _data(st, tac)
    return bool(d and P["id"] in d["member"] and _end(d, P["id"]) is None)


def _out_dir(d, E, s):
    w = d["walls"][d["member"][E["id"]]]
    f = _fv(E["bearing"]) if E.get("bearing") is not None else w["f"]
    a = math.radians(PIKE1_PIN_DEG)
    return (f[0] * math.cos(a) + w["l"][0] * s * math.sin(a), f[1] * math.cos(a) + w["l"][1] * s * math.sin(a)), w


def pin_spot(tac, E, B, hold, spot):
    """BF1 pin spot: on a wall end, hold off E at PIKE1_PIN_DEG off its facing on the outer side (the end turns)."""
    d = _data(None, tac)
    end = _end(d, E["id"]) if d else None
    if end is None:
        return spot
    v, w = _out_dir(d, E, end["s"])
    pt = (E["x"] + v[0] * hold, E["z"] + v[1] * hold)
    _say(_now(tac), "pin", B["id"], "PIKE1: %s pins %s at its end %s from %.0f deg on the outer side (no attack)" % (
        B["id"], w["id"], E["id"], PIKE1_PIN_DEG), tac)
    return pt


def stage(tac, E, B, F, hold, to, side_m):
    """BF1 foot flanker: on a wall end it waits side_m beyond the pin spot on the outer side."""
    d = _data(None, tac)
    end = _end(d, E["id"]) if d else None
    if end is None:
        return to
    v, w = _out_dir(d, E, end["s"])
    s = end["s"]
    pt = (E["x"] + v[0] * hold + w["l"][0] * s * side_m, E["z"] + v[1] * hold + w["l"][1] * s * side_m)
    _say(_now(tac), "flank", F["id"], "PIKE1: %s waits on the outer side of the wall end %s, then into its flank" % (
        F["id"], E["id"]), tac)
    return pt


def out_src(tac, uid, new, now):
    """twai_cavcycle._arb_put: an F5 or SR1 out move of a rider on a pike front asks and claims as PIKE1 (safety)."""
    if not PIKE1_ON or not str((new or {}).get("name") or "").startswith("F5 out"):
        return "F5"
    try:
        d = _data(None, tac)
        c = _m("twai_arbclaim").claim_of(tac, uid, now) or {}
        if (d and uid in d["touch"]) or c.get("src") == "PIKE1":
            _say(now, "out", uid, "PIKE1: %s rides out of the pike front (safety claim, above BF1)" % uid, tac)
            return "PIKE1"
    except Exception:  # noqa
        pass
    return "F5"


# ---------------------------------------------------------------- executor side: PA1

def _closed(d, bl, here, p, goal, tid, cav, clear0, h0):
    """Riders: an enemy pike or free spear closes the side point p or the leg to it, cluster members included."""
    PA = _m("twai_patharound")
    ids = set(d["member"]) | ({z["id"] for z in d["spears"]} if cav else set())
    L = _d(here, goal) or 1.0
    dr = ((goal[0] - here[0]) / L, (goal[1] - here[1]) / L)
    for b in bl or ():
        if b.get("own") or b["id"] == tid or b["id"] not in ids:
            continue
        lim = b["r"] + clear0 + (PA.PA1_SPEAR_CLEAR_M - PA.PA1_CLEAR_M)
        ahead = (b["x"] - here[0]) * dr[0] + (b["z"] - here[1]) * dr[1] > h0
        if _d(p, (b["x"], b["z"])) < lim or (ahead and PA._on_leg(b, here, p, lim)):
            return b["id"]
    return None


def _sk(ex, uid, tid, goal, now):
    """PIKE1_SIDE_KEEP_ON: the kept choice {"side", "end", ...} of uid for this target and goal, else None (dropped)."""
    m = getattr(ex, "__dict__", None)
    if not PIKE1_SIDE_KEEP_ON or m is None:
        return None
    k = m.setdefault("_pike1_sk", {})
    e = k.get(uid)
    if e is not None and (e["tid"] != tid or _d(e["goal"], goal) > PIKE1_SIDE_GOAL_M
                          or not 0 <= now - e["t0"] < PIKE1_SIDE_KEEP_S):
        k.pop(uid, None)
        e = None
    return e


def _keep(ex, uid, tid, goal, now, side=None, end=None, here=None):
    """Remember PIKE1's choice (the other side, or the wall end) and say it once."""
    m = getattr(ex, "__dict__", None)
    if not PIKE1_SIDE_KEEP_ON or m is None or (side is None and end is None):
        return
    m.setdefault("_pike1_sk", {})[uid] = {"tid": tid, "goal": goal, "t0": now, "side": side, "end": end}
    if side is not None:
        L = _d(here, goal) or 1.0
        v = (-(goal[1] - here[1]) / L * side, (goal[0] - here[0]) / L * side)   # the left normal of the way, times side
        try:
            what = "the %s side" % _m("twai_backtoback").compass(v)
        except Exception:  # noqa
            what = "side %+d" % side
    else:
        what = "the wall end at (%.0f, %.0f)" % end
    _say(now, "keep", uid, "PIKE1: %s keeps %s (%d s)" % (uid, what, PIKE1_SIDE_KEEP_S))


def pa1(ex, u, st, here, goal, tid, sides, pick, bl):
    """twai_patharound._route after the side pick: (pick, None) to go on, or (pick, point) to return the point (round a
    wall end, or hold / back out of a front)."""
    d = (st or {}).get(KEY) if PIKE1_ON else None
    if not d or not (d["zones"] or d["spears"]):
        return pick, None
    try:
        PA = _m("twai_patharound")
        uid, cav = u["id"], (u.get("kind") == "cav" or bool(u.get("general")))
        ok = (st or {}).get("pk1_ok") or ()
        free_t = (not cav) or uid in ok or (uid, tid) in ok
        clear0, h0 = max(PA.PA1_CLEAR_M, PA.half_width(u)), PA.half_width(u)
        bad = {}
        for sg in (1.0, -1.0):
            p = sides[sg][0]
            why = crossed(d, here, p, cav, tid, free_t) or crossed(d, p, goal, cav, tid, free_t) or (_closed(
                d, bl, here, p, goal, tid, cav, clear0, h0) if cav else None)   # foot: only the way through a body
            if why:
                bad[sg] = why
        now = _now(st=st)
        if pick is None:
            if len(bad) == 2:
                pt = _back(d, here, cav)
                if pt is not None:
                    ex.status[uid] = "PIKE1: backs out of the pike front"
                    return pick, pt
            return pick, None
        sk = _sk(ex, uid, tid, goal, now)   # fix 02.12.: the kept other side while still free (no zigzag)
        if sk is not None and sk["side"] is not None:
            if sk["side"] not in bad:
                return sk["side"], None
            ex.__dict__["_pike1_sk"].pop(uid, None)   # the kept side is blocked now: decide again
            sk = None
        if pick not in bad:
            return pick, None
        if -pick not in bad:
            _say(now, "path", uid, "PIKE1: %s takes the other side to %s (the way past %s crosses a pike or spear "
                 "front)" % (uid, tid or "the slot", bad[pick]))
            _keep(ex, uid, tid, goal, now, side=-pick, here=here)
            return -pick, None
        w, end = _way(d, here, goal, cav, tid, free_t, gen=bool(u.get("general")),   # owner 02.12.: a little wider
                      prefer=(sk or {}).get("end"))
        if w and not ((sk or {}).get("end") and _d(end, sk["end"]) <= PIKE1_SIDE_GOAL_M):
            _keep(ex, uid, tid, goal, now, end=end)   # a new wall end; the kept one is not refreshed (expires)
        pt = w[0] if w else _back(d, here, cav)
        rx = None if (w or pt is not None or not (u.get("general") or (cav and tid is None))) else _m(
            "twai_riderexit").hold_exit(ex, u, st, here, goal, d)   # RX1: the general or a rider on a move never holds
        pt = pt if pt is not None else (rx or here)
        _say(now, "path", uid, "PIKE1: %s path to %s refused (both sides cross the front of %s, %s): %s" % (
            uid, tid or "the slot", bad[1.0], bad[-1.0], "round the wall end" if w else
            ("RX1 free way to (%.0f, %.0f)" % (rx[0], rx[1]) if rx else "holds")))
        ex.status[uid] = "PIKE1: %s, no way through the pike front" % ("goes round the wall end" if w else
                                                                       "RX1 free way" if rx else "holds")
        return pick, pt
    except Exception:  # noqa
        return pick, None
