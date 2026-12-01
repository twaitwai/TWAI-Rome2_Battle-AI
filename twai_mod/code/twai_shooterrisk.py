"""twai_shooterrisk.py - VIS1d (owner decisions 26.11.): walks on hidden shooters are checked for danger every tick.

Owner rules:
A) Own missile units (role missile_inf, javelin_inf or missile_cav in tac.db with a missile range) sent at a hidden
   shooter walk towards its spot and stop and shoot as soon as it is visible: an attack with keep_range_m (twai_seek
   _attack_group: SEEK1_KEEP_SHARE of their range, as CS1), never a walk onto the spot once it is visible.
B) Every VIS1c walk (attack rewritten to a move, chase to the ghost spot) and every SEEK1b hunt on a hidden shooter is
   re-checked every tick. It breaks off and the unit turns back (to the place the walk started, else towards the own
   army, else straight away from the spot) when known enemy melee foot or riders stand within VIS1D_GUARD_M of the
   spot or within VIS1D_PATH_M of the way there, or the local power ratio turns: the known enemy power within
   SEEK1_NEAR_M of the spot or the walker exceeds VIS1D_RATIO times the own power within SEEK1_NEAR_M of the walker
   (tac.power, the measure of the SEEK1 1.5x strike rule). The back walk "VIS1d back <uid>" (class safety) ends at
   the back point, after VIS1D_BACK_S, or when another writer takes the unit; then the normal logic has it again.
C) Such a spot becomes a danger zone (centre, VIS1D_ZONE_M, VIS1D_ZONE_S). No VIS1c walk, chase or SEEK1b hunt is
   sent into a zone: an attack group on a hidden shooter inside a zone stays an attack (the executor drops it, as
   before VIS1c). A zone ends after its time or when every enemy that made it is gone (destroyed, routed or no longer
   known to VIS1).
Only enemies TWAI knows count (twai_enemyview.known: visible units, hidden shooters, ghosts), never unseen units.
Hooks: twai_shooterfoe._apply (zone_at in the rewrite loop, after at its end), twai_seek._hunt (zone_at before a new
hunt, walk_off for a hunt on a hidden or ghost target). API for later packages (VIS1e): allowed, zone_at,
danger_zones. Logs (one line per unit and kind per SEEK1_LOG_S): "VIS1d: A1.x breaks off the walk to E1.y: <reason>,
danger zone at (x, z) r m for s s", "VIS1d: A1.x (missile) stops at d m and shoots E1.y", "VIS1d: danger zone at
(x, z) ended: <reason>". No import of twai_tactics; twai_seek and twai_shooterfoe are imported lazily. Never raises.
"""
import math

import twai_arbclaim as AC
import twai_enemyview as VI

VIS1D_ON = True
VIS1D_GUARD_M = 80.0      # enemy melee foot or riders this near the shooter's spot make the walk dangerous (guess)
VIS1D_PATH_M = 50.0       # ... or this near the straight way from the walker to the spot (guess)
VIS1D_RATIO = 1.0         # break off when the near known enemy power exceeds this times the own near power (guess)
VIS1D_ZONE_M = 120.0      # danger zone radius around the spot (owner to confirm)
VIS1D_ZONE_S = 180        # danger zone lifetime (owner to confirm)
VIS1D_BACK_S = 20         # the back walk is held at most this long (guess)
VIS1D_BACK_M = 100.0      # without a start place or own army behind: this far straight away from the spot
VIS1D_BACK_GAIN_M = 30.0  # a back point must lie at least this much farther from the spot than the unit
VIS1D_BACK_DONE_M = 25.0  # the back walk ends this near its point
VIS1D_SHOOT_S = 60        # a missile unit keeps its keep-range attack on the shown shooter this long (as VIS1C_MAX_S)
SRC = "VIS1d"             # claim of the back walk (OWNERS row "VIS1d back", class safety)
SRC_SHOOT = "VIS1ds"      # claim of the shoot order (OWNERS row "VIS1d shoot", class task)
PRE = "VIS1d "
BACK = "VIS1d back "
SHOOT = "VIS1d shoot "


def _SK():
    import twai_seek as SK   # lazy: twai_seek imports twai_shooterfoe, which imports this module
    return SK


def _SF():
    import twai_shooterfoe as SF
    return SF


def _now(st):
    try:
        return int(st.get("tick") or 0)
    except (TypeError, ValueError):
        return 0


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _seg(p, a, b):
    """Distance of point p from the segment a-b."""
    vx, vz = b[0] - a[0], b[1] - a[1]
    n = vx * vx + vz * vz
    t = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vz) / n))
    return _d(p, (a[0] + t * vx, a[1] + t * vz))


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _fresh(now):
    return {"tick": now, "zones": [], "walk": {}, "back": {}, "shoot": {}, "said": {}, "err": False}


def _mem(tac, now):
    m = tac.__dict__.get("_vis1d")
    if m is None or now < m.get("tick", 0):
        m = tac.__dict__["_vis1d"] = _fresh(now)
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    last = m["said"].get(key)
    if last is not None and now - last < _SK().SEEK1_LOG_S:
        return
    m["said"][key] = now
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _err(tac, e):
    try:
        m = tac.__dict__.setdefault("_vis1d", _fresh(0))
        if not m.get("err"):
            m["err"] = True
            tac.log("VIS1d error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def active(tac):
    """VIS1d works where VIS1c works (field path, VIS1 on)."""
    return VIS1D_ON and tac is not None and _SF().on(tac)


def _known(tac, st):
    """Known living enemies (visible, hidden shooters, ghosts): never units TWAI has not seen."""
    return [e for e in VI.known(tac, st) if _alive(e) and e.get("kind") != "ship"]


def missile(tac, u):
    """An own missile unit by its unit data: archers, slingers, javelin foot, horse archers (not pila foot)."""
    SK = _SK()
    return SK._role(tac, u) in SK.MISSILE and SK._range(tac, u) > 0


def _guard(tac, e):
    """An enemy that makes a walk dangerous near the spot: melee foot, riders, elephants, chariots."""
    SK = _SK()
    return SK._role(tac, e) not in SK.MISSILE + ("artillery",)


# ---------------------------------------------------------------- zones

def _expire(tac, st, m, now):
    kn = {e["id"] for e in _known(tac, st)}
    for z in list(m["zones"]):
        if now >= z["until"]:
            why = "time (%d s)" % VIS1D_ZONE_S
        elif not any(f in kn for f in z["foes"]):
            why = "%s gone (destroyed, routed or no longer known)" % ", ".join(z["foes"])
        else:
            continue
        m["zones"].remove(z)
        _say(tac, m, ("zone end", z["c"]), now, "VIS1d: danger zone at (%d, %d) ended: %s" % (
            round(z["c"][0]), round(z["c"][1]), why))


def zone_at(tac, st, spot):
    """The live danger zone that holds spot, or None (always None when off). Never raises."""
    try:
        if not active(tac) or st is None or spot is None:
            return None
        now = _now(st)
        m = _mem(tac, now)
        _expire(tac, st, m, now)
        return next((z for z in m["zones"] if _d(z["c"], spot) <= z["r"]), None)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def danger_zones(tac):
    """Copies of the danger zones: {"c": (x, z), "r": m, "until": tick, "foes": [ids], "why": text, "t0": tick}."""
    m = (tac.__dict__.get("_vis1d") or {}) if tac is not None else {}
    return [dict(z) for z in m.get("zones") or ()]


def check(tac, st, u, spot, foe=None):
    """None when the walk of own unit u onto spot (hidden shooter foe) is safe, else (reason, enemy ids, zone or
    None: a new zone is needed)."""
    z = zone_at(tac, st, spot)
    if z is not None:
        return "inside the danger zone at (%d, %d)" % (round(z["c"][0]), round(z["c"][1])), list(z["foes"]), z
    SK = _SK()
    up = _p(u)
    ks = _known(tac, st)
    guards = sorted(e["id"] for e in ks if e["id"] != foe and _guard(tac, e)
                    and (_d(_p(e), spot) <= VIS1D_GUARD_M or _seg(_p(e), up, spot) <= VIS1D_PATH_M))
    if guards:
        at = [g for g in guards if _d(_p(next(e for e in ks if e["id"] == g)), spot) <= VIS1D_GUARD_M]
        return ("%s next to the shooter" % ", ".join(at) if at else "%s near the way" % ", ".join(guards)), guards, None
    near = [e for e in ks if _d(_p(e), spot) <= SK.SEEK1_NEAR_M or _d(_p(e), up) <= SK.SEEK1_NEAR_M]
    ep = sum(SK._power(tac, e) for e in near)
    op = sum(SK._power(tac, x) for x in tac.own(st) if _d(_p(x), up) <= SK.SEEK1_NEAR_M)
    if near and ep > VIS1D_RATIO * op:
        ids = sorted(e["id"] for e in near if e["id"] != foe) or [foe]
        return "power %.0f vs %.0f near the walk" % (op, ep), ids, None
    return None


def allowed(tac, st, unit, spot, foe=None):
    """(True, None) when a walk or strike of unit onto spot is safe, else (False, reason). Always True when off."""
    try:
        if not active(tac) or st is None or unit is None or spot is None:
            return True, None
        r = check(tac, st, unit, (float(spot[0]), float(spot[1])), foe)
        return (True, None) if r is None else (False, r[0])
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return True, None


# ---------------------------------------------------------------- break off and turn back

def _back_point(tac, st, m, u, spot):
    up = _p(u)
    dsp = _d(up, spot)
    ks = [_p(e) for e in _known(tac, st)]
    cands = []
    w = m["walk"].get(u["id"])
    if w and w.get("start"):
        cands.append(tuple(w["start"]))
    others = [_p(x) for x in tac.own(st) if x["id"] != u["id"]]
    if others:
        cands.append((sum(p[0] for p in others) / len(others), sum(p[1] for p in others) / len(others)))
    for c in cands:
        if _d(c, spot) >= dsp + VIS1D_BACK_GAIN_M and _d(c, up) > VIS1D_BACK_DONE_M \
                and not any(_d(c, k) <= VIS1D_GUARD_M for k in ks):
            return c
    dx, dz = up[0] - spot[0], up[1] - spot[1]
    n = math.hypot(dx, dz)
    dx, dz = (dx / n, dz / n) if n > 1.0 else (0.0, -1.0)
    return up[0] + dx * VIS1D_BACK_M, up[1] + dz * VIS1D_BACK_M


def _back_group(uid, to, spot):
    return {"name": BACK + uid, "units": [], "task": "move", "to": [to[0], to[1]], "face": [spot[0], spot[1]],
            "shape": "line", "run": True, "engage_within_m": None}


def _break_off(tac, st, groups, m, u, foe, spot, r, now):
    why, foes, z = r
    uid = u["id"]
    if z is None:
        z = {"c": (spot[0], spot[1]), "r": VIS1D_ZONE_M, "until": now + VIS1D_ZONE_S, "foes": list(foes),
             "why": why, "t0": now}
        m["zones"].append(z)
    to = _back_point(tac, st, m, u, spot)
    m["back"][uid] = {"to": to, "t0": now, "spot": spot, "foe": foe}
    m["walk"].pop(uid, None)
    m["shoot"].pop(uid, None)
    AC.take(tac, groups, uid, _back_group(uid, to, spot), SRC, "breaks off the walk to %s" % foe, now)
    _say(tac, m, (uid, "off"), now, "VIS1d: %s breaks off the walk to %s: %s, danger zone at (%d, %d) %d m for %d s"
         % (uid, foe, why, round(z["c"][0]), round(z["c"][1]), round(z["r"]), max(0, z["until"] - now)))


def walk_off(tac, st, groups, u, tgt):
    """SEEK1b hook: the hunter u walks onto the hidden or ghost target tgt. True when VIS1d broke the hunt off (the
    unit got its back walk, the hunt must end). Never raises."""
    try:
        if not active(tac) or u is None or tgt is None:
            return False
        now = _now(st)
        m = _mem(tac, now)
        spot, uid = _p(tgt), u["id"]
        w = m["walk"].get(uid)
        if w is None or w["foe"] != tgt["id"]:
            w = m["walk"][uid] = {"foe": tgt["id"], "start": _p(u), "src": "SEEK1b"}
        w["seen"] = now
        r = check(tac, st, u, spot, tgt["id"])
        if r is None:
            return False
        _break_off(tac, st, groups, m, u, tgt["id"], spot, r, now)
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


# ---------------------------------------------------------------- the per tick pass (end of twai_shooterfoe)

def _busy(tac, st, g, uid, now, src, chase, foe=None):
    """Name of the writer that holds uid (our order ends), or None. An attack on foe itself is not busy."""
    SF = _SF()
    if uid in chase:
        return "a walk on hidden shooter %s" % chase[uid]["foe"]
    if g is None:
        return None if AC.may_take(tac, uid, src, now) else "a claim"
    name = str(g.get("name") or "")
    if name.startswith(PRE):
        return None
    if g.get("task") == "withdraw" or AC.cls_of(name)[0] in SF.BUSY_CLS:
        return name or g.get("task")
    if g.get("task") == "attack":
        t = (st.get("by_id") or {}).get(g.get("target") or "")
        if t is not None and t.get("side") == "E" and _alive(t) and t.get("visible") is not False \
                and g.get("target") != foe:
            return name or "attack"
    if not AC.may_take(tac, uid, src, now):
        return name or "a claim"
    return None


def _drop(tac, m, kind, uid, src):
    m[kind].pop(uid, None)
    try:
        cl = AC.claim_of(tac, uid)
        if cl is not None and cl.get("src") == src:
            AC.release(tac, uid)
    except Exception:  # noqa: BLE001
        pass


def after(tac, st, groups, chase, end):
    """Called at the end of twai_shooterfoe._apply with its live chases ({uid: {"foe", "spot", ...}}) and end(uid,
    why) to end one. Breaks off dangerous walks, keeps back walks and missile shoot orders. Never raises."""
    try:
        _after(tac, st, groups, chase, end)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _after(tac, st, groups, chase, end):
    now = _now(st)
    m = _mem(tac, now)
    if not active(tac):
        for kind, src in (("back", SRC), ("shoot", SRC_SHOOT)):
            for uid in list(m[kind]):
                _drop(tac, m, kind, uid, src)
        m["walk"], m["zones"] = {}, []
        return
    by = st.get("by_id") or {}
    _expire(tac, st, m, now)
    prev = dict(m["walk"])
    live = {uid: w for uid, w in prev.items() if w.get("src") == "SEEK1b" and w.get("seen") == now}
    for uid, c in sorted(chase.items()):
        u = by.get(uid)
        if u is None or c.get("spot") is None:
            continue
        w = prev.get(uid)
        if w is None or w["foe"] != c["foe"] or w.get("src") != "VIS1c":
            w = {"foe": c["foe"], "start": _p(u), "src": "VIS1c"}
        w["seen"] = now
        m["walk"][uid] = live[uid] = w
        r = check(tac, st, u, c["spot"], c["foe"])
        if r is not None:
            end(uid, "VIS1d: danger, the unit turns back")
            _break_off(tac, st, groups, m, u, c["foe"], c["spot"], r, now)
            live.pop(uid, None)
    for uid, w in sorted(prev.items()):   # A: a missile walker whose shooter shows: stop and shoot
        if uid in live or uid in m["back"] or uid in m["shoot"] or w.get("src") != "VIS1c":
            continue
        u, e = by.get(uid), by.get(w["foe"])
        if _alive(u) and _alive(e) and e.get("side") == "E" and e.get("visible") is not False and missile(tac, u):
            m["shoot"][uid] = {"foe": e["id"], "t0": now}
            _say(tac, m, (uid, "shoot"), now, "VIS1d: %s (missile) stops at %d m and shoots %s" % (
                uid, round(_d(_p(u), _p(e))), e["id"]))
    m["walk"] = live
    gm = {}
    for g in groups:
        for x in g.get("units") or ():
            gm.setdefault(x, g)
    for uid, b in sorted(m["back"].items()):
        u = by.get(uid)
        if not _alive(u) or now - b["t0"] > VIS1D_BACK_S or _d(_p(u), b["to"]) <= VIS1D_BACK_DONE_M \
                or _busy(tac, st, gm.get(uid), uid, now, SRC, chase):
            _drop(tac, m, "back", uid, SRC)
            continue
        AC.take(tac, groups, uid, _back_group(uid, b["to"], b["spot"]), SRC, "turns back from %s" % b["foe"], now)
    SK = _SK()
    for uid, s in sorted(m["shoot"].items()):
        u, e = by.get(uid), by.get(s["foe"])
        g = gm.get(uid)
        if not _alive(u) or not _alive(e) or e.get("visible") is False or now - s["t0"] > VIS1D_SHOOT_S \
                or (u.get("ammo") is not None and u["ammo"] <= 0) \
                or _busy(tac, st, g, uid, now, SRC_SHOOT, chase, s["foe"]):
            _drop(tac, m, "shoot", uid, SRC_SHOOT)
            continue
        if g is not None and g.get("task") == "attack" and g.get("target") == s["foe"] and g.get("keep_range_m"):
            _drop(tac, m, "shoot", uid, SRC_SHOOT)   # the normal logic shoots it from range itself: its unit again
            continue
        AC.take(tac, groups, uid, SK._attack_group(tac, u, e, SHOOT + "%s"), SRC_SHOOT,
                "shoots the shown shooter %s from range" % s["foe"], now)
