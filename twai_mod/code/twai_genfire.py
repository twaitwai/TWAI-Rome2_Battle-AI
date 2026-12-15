"""twai_genfire.py - the general leaves the range of missile units that hit him, every battle type (GE1 fix 09.12.,
player report: several enemy slingers focus-fired the AI general and he did not move out of their range).

Why: the general evaded only enemies that are NEAR (Tactician.general_groups: GENERAL_DANGER 130 m, "uncovered" = no own
unit closer to that enemy) plus the FX1 hysteresis. A missile unit 100 to 180 m away with own units in between never
counted, so no rule said "I am shot at, leave the range".

Owner rule (09.12.): the general under missile fire from one or more enemy units who takes clear damage leaves their
range, UNLESS those shooters will soon be attacked by him or by other own units.
- Shooter: an enemy missile unit (tac.eff_role is a missile role, a dry missile rider is none) with ammunition (None =
  unknown = has some), alive, not routing, within its range (unit data / state, twai_seek._range) + GF_PAD_M of him.
- Clear damage: the general lost GF_LOSS_MEN men or GF_LOSS_SHARE of his start men (the larger) within GF_LOSS_S s
  (tac.losses). The bridge flag under_fire is not used (it is unreliable at range); the state has no shooter target.
- Soon attacked (the shooter does not count): an own unit (not routing, not the general) is in melee contact with it, or
  an attack group of this tick targets it and a unit of that group arrives within GF_ARRIVE_S s (distance / speed_run),
  the general's own attack on it included.
- Not touched: the general in melee contact with an enemy (NR1 / DG1 own that); a running strike of his that hits within
  GF_STRIKE_S s unless he lost GF_HARD_MEN men or GF_HARD_SHARE of his start men within GF_LOSS_S s; a routing general.
- Escape point: out of the range of every shooter that hits him + GF_AWAY_M, not nearer to other enemies, towards his own
  foot (candidates on a ring round him; in a settlement also the street nodes, the way goes through twai_vil5.way). If
  no point fits, the conditions loosen (other enemies may be nearer, then any other enemy margin), never the range.
- Hysteresis (as FX1): the job runs while a shooter that hit him is free (alive, ammunition, not bound, not about to be
  attacked), at most GF_MAX_S s (a strike of his is spared only after GF_HOLD_S s), then GF_COOL_S s without a new job. The point is kept while it
  stays out of range and clear. While the job runs a normal group of his that stays out of range is left alone, one that
  walks into the range is replaced by the hold at the point, so he comes back once nobody that hit him is in range.
Hooks (one call each, switch GE1_FIRE_ON, off = no change at all): Tactician.step late in the field step (field, village,
fort), Tactician.siege_finish (walled siege defence), Tactician.siege_attack_finish (walled siege attack).
The values GF_* are guesses (owner to tune after a game test). Log prefix "GE1:". State: tac._gefire."""
from twai_unitq import clamp_pt   # P2b T16 M5
import math
import sys

GE1_FIRE_ON = True
GF_PAD_M = 15.0          # a shooter counts within its range + this
GF_AWAY_M = 20.0         # the escape point lies this far beyond the range of every hitting shooter (owner)
GF_LOSS_S = 30           # damage window (tac.losses span); owner 13.12.: 10 -> 30 (small losses are no reason)
GF_LOSS_MEN = 8          # clear damage: this many men in the window ... (owner 13.12.: 3 -> 8)
GF_LOSS_SHARE = 0.08     # ... or this share of his start men (the larger of the two) (owner 13.12.: 0.02 -> 0.08)
GF_ARRIVE_S = 15.0       # "soon attacked": an own unit arrives within this many seconds (owner ~15 s)
GF_STRIKE_S = 25.0       # a running strike of his that hits within this is not broken ... (owner 13.12.: 6 -> 25)
GF_HARD_MEN = 15         # ... unless he lost this many men ... (owner 13.12.: 6 -> 15)
GF_HARD_SHARE = 0.15     # ... or this share of his start men in the window (owner 13.12.: 0.04 -> 0.15)
GF_HOLD_S = 6            # a strike of his is only spared after the job ran this long (no flip-flop at the start)
GF_MAX_S = 30            # ... and at most this long, then a cool down (owner 13.12.: 60 -> 30)
GF_COOL_S = 10           # no new job this long after one ended by time
GF_FOE_M = 80.0          # the escape point keeps this from other (not routing) enemies
GF_FOE_CAV_M = 150.0     # ... and this from free enemy riders
GF_RING_M = (40.0, 80.0, 120.0, 180.0, 260.0)   # candidate distances on the ring round him (16 directions)
GF_NODE_M = 320.0        # settlement: street nodes within this of him are candidates
GF_KEEP_M = 12.0         # a new point must be this far from the kept one before a new order goes out
GE1_FIRE_V2_ON = True    # GE1 fix 13.12. (owner, player report "the general stays out of the battle"): a strike of his on
#                          a shooter that hits him is kept (unless hard damage); the escape point stays within
GF_HOME_M = 150.0        # this of his place (twai_genradius.home, as GEN3_RADIUS_M) when such a point exists, so
#                          that GEN3 / H5 strikes stay in reach. Off: exactly as 09.12. (the old values below)
GF_V1 = {"GF_LOSS_S": 10, "GF_LOSS_MEN": 3, "GF_LOSS_SHARE": 0.02, "GF_STRIKE_S": 6.0, "GF_HARD_MEN": 6,
         "GF_HARD_SHARE": 0.04, "GF_MAX_S": 60}   # the 09.12. values, used while GE1_FIRE_V2_ON is off


def _c(name):
    """GE1 fix 13.12.: a GF_* value, the 09.12. one (GF_V1) while GE1_FIRE_V2_ON is off."""
    return globals()[name] if GE1_FIRE_V2_ON else GF_V1.get(name, globals()[name])


def _T(tac):
    return sys.modules.get(type(tac).__module__) or __import__("twai_tactics")


from twai_unitq import dist_pt as _d


from twai_unitq import xz_float as _p


def _mem(tac, now):
    m = tac.__dict__.get("_gefire")
    if m is None or now < m.get("tick", -1):
        m = tac._gefire = {"job": None, "cool": -1, "tick": now, "said": set()}
    m["tick"] = now
    return m


def _say(tac, m, key, text):
    if key in m["said"]:
        return
    m["said"].add(key)
    tac.log("GE1: " + text)


from twai_unitq import alive_e as _live


def _shooter(tac, e):
    """True: an enemy missile unit that has (or may have) ammunition."""
    if not _live(e):
        return False
    try:
        if not _T(tac).is_missile(tac.eff_role(e)):
            return False
    except Exception:  # noqa: BLE001
        return False
    return e.get("ammo") is None or e["ammo"] > 0


def _reach(tac, e):
    SK = sys.modules.get("twai_seek") or __import__("twai_seek")
    return SK._range(tac, e)


def _in_range(tac, e, g):
    r = _reach(tac, e)
    return r > 0 and _d(_p(e), _p(g)) <= r + GF_PAD_M


def _speed(tac, u):
    try:
        v = float((tac.db.get(u["type"]) or {}).get("speed_run") or 0)
    except Exception:  # noqa: BLE001
        v = 0.0
    return v if v > 0 else 4.0


def _init(tac, g):
    return float(tac.init_men.get(g["id"], g["men"]) or g["men"] or 1)


def _loss(tac, g, now):
    return tac.losses(g["id"], now, _c("GF_LOSS_S"))


def hit(tac, g, now):
    """True: clear damage (men lost in the window)."""
    return _loss(tac, g, now) >= max(_c("GF_LOSS_MEN"), _c("GF_LOSS_SHARE") * _init(tac, g))


def _hard(tac, g, now):
    return _loss(tac, g, now) >= max(_c("GF_HARD_MEN"), _c("GF_HARD_SHARE") * _init(tac, g))


def _eta(tac, st, groups, e):
    """Shortest time (s) in which an own unit of an attack group of this tick on e arrives, or None."""
    best = None
    for grp in groups:
        if grp.get("task") != "attack" or grp.get("target") != e["id"]:
            continue
        for uid in grp.get("units") or ():
            u = st["by_id"].get(uid)
            if u is None or not _live(u):
                continue
            t = max(0.0, _d(_p(u), _p(e))) / _speed(tac, u)
            best = t if best is None else min(best, t)
    return best


def free(tac, st, groups, e, own, g):
    """True: the shooter e is a danger he leaves: not bound in a melee with an own unit, not about to be attacked."""
    others = [u for u in own if u["id"] != g["id"] and _live(u)]
    if tac.contacts(e, others):
        return False
    t = _eta(tac, st, groups, e)
    return t is None or t > GF_ARRIVE_S


from twai_unitq import group_with as _his   # P2b T15 M4


def _strike_keep(tac, st, groups, g, foes, now):
    """True: a strike of his (attack group) hits within GF_STRIKE_S s and the damage is not hard."""
    grp = _his(groups, g["id"])
    if grp is None or grp.get("task") != "attack" or _hard(tac, g, now):
        return False
    e = next((f for f in foes if f["id"] == grp.get("target")), None)
    if e is not None and GE1_FIRE_V2_ON and _shooter(tac, e) and _in_range(tac, e, g):
        return True   # GE1 fix 13.12.: he rides at a shooter that hits him: that is the answer, not an escape
    return e is not None and _d(_p(e), _p(g)) / _speed(tac, g) <= _c("GF_STRIKE_S")


def _net(tac, g):
    """The street net map when he stands inside a settlement (village, fort, walled city), else None."""
    try:
        V5 = sys.modules.get("twai_vil5") or __import__("twai_vil5")
        m = V5.model(tac)
        if m is None:
            return None
        ins = getattr(m, "is_inside", None)
        return m if ins is None or ins(g["x"], g["z"]) else None
    except Exception:  # noqa: BLE001
        return None


def _zone_ok(tac, p, shooters):
    return all(_d(p, _p(e)) >= _reach(tac, e) + GF_AWAY_M for e in shooters)


def _cands(tac, g, net, ring=True):
    g0 = _p(g)
    out = []
    for r in (GF_RING_M if ring else ()):
        for k in range(16):
            a = 2.0 * math.pi * k / 16.0
            out.append((g0[0] + r * math.sin(a), g0[1] + r * math.cos(a)))
    if net is not None and not ring:
        try:
            nodes = net.nodes.items() if isinstance(net.nodes, dict) else enumerate(net.nodes)
            for _i, nd in nodes:
                c = nd.get("c") if isinstance(nd, dict) else None
                if c is not None and _d(tuple(c), g0) <= GF_NODE_M:
                    out.append((float(c[0]), float(c[1])))
        except Exception:  # noqa: BLE001
            pass
    return out


def _point(tac, st, g, shooters, foes, own, net, old):
    """The escape point (x, z) or None. See the module docstring for the conditions and how they loosen."""
    T = _T(tac)
    g0 = _p(g)
    others = [f for f in foes if _live(f) and f["id"] not in {s["id"] for s in shooters}]
    foot = [u for u in own if u["id"] != g["id"] and _live(u) and tac.db.role_of(u) not in ("general",)
            and not T.is_cav(tac.db.role_of(u))]
    fc = (sum(u["x"] for u in foot) / len(foot), sum(u["z"] for u in foot) / len(foot)) if foot else None
    cav = {f["id"] for f in others if tac.is_free_cav(f, own, True)}

    def clear(p, lvl):
        if lvl >= 2:
            return True
        for f in others:
            d = _d(p, _p(f))
            if d < (GF_FOE_CAV_M if f["id"] in cav else GF_FOE_M):
                return False
            if lvl == 0 and d < _d(g0, _p(f)) - 10.0 and _d(g0, _p(f)) < 250.0:
                return False
        return True

    if old is not None and _zone_ok(tac, old, shooters) and clear(old, 1):
        return old
    for ring in ((False, True) if net is not None else (True,)):   # a settlement: the street nodes first, then the ring
        pts = []
        for p in _cands(tac, g, net, ring):
            p = clamp_pt(tac, p)   # P2b T16 M5
            if _zone_ok(tac, p, shooters):
                pts.append(p)
        home = _home(tac, st, g) if GE1_FIRE_V2_ON else None
        for lvl in (0, 1, 2):
            ok = [p for p in pts if clear(p, lvl)]
            if home is not None:   # GE1 fix 13.12.: near his place behind the centre first (strikes stay in reach)
                ok = [p for p in ok if _d(p, home) <= GF_HOME_M] or ok
            if ok:
                return min(ok, key=lambda p: (_d(p, fc) if fc else 0.0) + 0.4 * _d(p, g0))
    return None


def _home(tac, st, g=None):
    """GE1 fix 13.12.: his place behind the centre of line 1 = twai_genradius.home (the same place GN2 and GEN3 use;
    no second definition). None on an error or without living units to measure from."""
    try:
        return tuple((sys.modules.get("twai_genradius") or __import__("twai_genradius")).home(tac, st, g))
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "GE1", e, None)   # W0


def _group(g, pt, wps):
    grp = {"name": "General leaves missile fire", "units": [g["id"]], "task": "move", "to": [pt[0], pt[1]],
           "shape": "free", "positions": [{"unit": g["id"], "x": pt[0], "z": pt[1]}], "run": True}
    if wps:
        grp["waypoints"] = wps
    return grp


def _way(tac, st, g, pt, net):
    """Settlement: the street points to pt (twai_vil5.way), [] when none."""
    if net is None:
        return []
    try:
        V5 = sys.modules.get("twai_vil5") or __import__("twai_vil5")
        w = V5.way(tac, st, g, tuple(pt), fight=False, who="GE1F", quiet=True)
        if w and w.get("how") != "stay":
            return [list(q) for q in (w.get("pts") or [])[:-1] if _d(q, _p(g)) > 10.0]
    except Exception:  # noqa: BLE001
        pass
    return []


def _dest(grp, tac, foes):
    """Where his normal group sends him: (x, z) or None (no destination: it does not move him)."""
    if grp is None:
        return None
    if grp.get("task") == "attack":
        e = next((f for f in foes if f["id"] == grp.get("target")), None)
        return _p(e) if e is not None else None
    if grp.get("to"):
        return (float(grp["to"][0]), float(grp["to"][1]))
    return None


from twai_unitq import put_group as _take   # P2b T07 s8


def apply(tac, st, groups, foes, used=None):
    """Hook (field step, siege defence, siege attack): the general under missile fire leaves the range. Changes groups
    in place. Never raises (an error logs once and leaves the groups as they are)."""
    if not GE1_FIRE_ON:
        return
    now = st.get("tick") or 0
    try:
        m = _mem(tac, now)
        own = tac.own(st)
        for g in [u for u in own if tac.is_general(u)][:1]:
            if not _live(g) or tac.contacts(g, [f for f in foes if _live(f)]):
                m["job"] = None      # a melee (NR1 / DG1) owns him
                continue
            _one(tac, st, groups, foes, own, g, m, now)
            if used is not None and _his(groups, g["id"]) is not None:
                used.add(g["id"])   # the siege paths build their halt group from the units not used
    except Exception as ex:  # noqa: BLE001
        _say(tac, _mem(tac, now), "err", "genfire error (%s: %s), old rules" % (type(ex).__name__, ex))


def _one(tac, st, groups, foes, own, g, m, now):
    job = m["job"]
    hits = [e for e in foes if _shooter(tac, e) and _in_range(tac, e, g)]
    if job is None:
        if now < m["cool"] or not hits or not hit(tac, g, now):
            return
        if _strike_keep(tac, st, groups, g, foes, now):
            return
        live = [e for e in hits if free(tac, st, groups, e, own, g)]
        if not live:
            return
        job = m["job"] = {"t0": now, "ids": {e["id"] for e in live}, "pt": None, "sent": None}
        tac.log("GE1: general %s is hit by missile units %s and lost %d men in %d s: he leaves their range (owner "
                "09.12.)" % (g["id"], ", ".join(sorted(job["ids"])), _loss(tac, g, now), _c("GF_LOSS_S")))
    by = {e["id"]: e for e in foes}
    for e in hits:                       # a new shooter in range while the job runs joins it
        if e["id"] not in job["ids"] and free(tac, st, groups, e, own, g):
            job["ids"].add(e["id"])
    live = [by[i] for i in job["ids"] if i in by and _shooter(tac, by[i]) and free(tac, st, groups, by[i], own, g)]
    if not live or now - job["t0"] >= _c("GF_MAX_S"):
        m["job"] = None
        if live:
            m["cool"] = now + GF_COOL_S
        tac.log("GE1: general %s may come back (%s)" % (g["id"], "time" if live else "no free shooter that hit him"))
        return
    if now - job["t0"] >= GF_HOLD_S and _strike_keep(tac, st, groups, g, foes, now):
        return
    old = _his(groups, g["id"])
    zone_in = [e for e in live if _d(_p(e), _p(g)) < _reach(tac, e) + GF_AWAY_M]
    dst = _dest(old, tac, foes)
    dst_in = dst is not None and any(_d(dst, _p(e)) < _reach(tac, e) + GF_AWAY_M for e in live)
    if not zone_in and not dst_in:
        return                           # out of range and he goes nowhere into it: the normal group stands
    net = _net(tac, g)
    pt = _point(tac, st, g, live, foes, own, net, job["pt"])
    if pt is None:
        _say(tac, m, ("nopt", job["t0"]), "general %s: no point out of the range of %s, old rules" % (
            g["id"], ", ".join(sorted(e["id"] for e in live))))
        return
    if job["pt"] is None or _d(pt, job["pt"]) > GF_KEEP_M:
        job["pt"] = pt
        tac.log("GE1: general %s leaves the range of %s to (%.0f, %.0f), %.0f m (out of range + %.0f m, towards his "
                "foot)" % (g["id"], ", ".join(sorted(e["id"] for e in live)), pt[0], pt[1], _d(pt, _p(g)), GF_AWAY_M))
    pt = job["pt"]
    _take(groups, g["id"], _group(g, pt, _way(tac, st, g, pt, net)))
    tac.notes[g["id"]] = "General leaves the range of %s" % ", ".join(sorted(e["id"] for e in live))
