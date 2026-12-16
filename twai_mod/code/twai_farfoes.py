"""twai_farfoes.py - FE1 (owner 17.11.): enemies too far away to take part in the battle are ignored for target choice,
except the enemy general: when he is uncovered, free riders hunt and kill him.

1. Takes part filter (`update`, once per tick, `tac.fe1`): only while a main fight exists (own and enemy units in melee).
   An enemy takes part when it is routing (pursuit decides), the general, in melee with an own unit or within
   FE1_NEAR_M of one, shooting (an own unit within its missile range), moving toward the fight or the nearest own unit,
   or able to reach the fight or an own unit within FE1_REACH_S at its run speed. Others (stragglers, units walking
   off, far idle reserves) are "out" after FE1_OUT_S seconds in a row; back "in" at once.
   `keep(tac, foes)` drops out enemies from a target list and falls back to the full list when nothing is left.
2. General hunt (`hunt`, before F3): the enemy general is uncovered (`target_safe`, no free spear, pike or cavalry
   escort within FE1_ESCORT_M), free shock or melee riders (F3 rider pool) can reach him within FE1_HUNT_REACH_S and
   no enemy stands in the lane. Riders nearest first until the F3 gang ratio (gangpower strength), 1 to 3 riders.
   One hunt at a time; none while F3 already gangs on him. Ends on cover, a blocked lane, a rider at H1 level 4,
   his death or rout, sight loss or after FE1_HUNT_S. Never raises.
3. FE1 fix 15.12.: a lone missile or artillery unit gets one rider (twai_farmissile, called from `hunt`).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

import twai_front2 as F2
import twai_gangup as GNG
import twai_tactics as T
import twai_wingpic as WPC   # REPLY1 fix 15.12.: no hunt while the wing of the general is "cover"

FE1_NEAR_M = 150.0        # owner: an enemy this close to an own unit is never ignored
FE1_REACH_S = 60.0        # an enemy that reaches the fight or an own unit this fast (run speed) takes part
FE1_APPROACH_MS = 0.4     # closing speed (m/s) toward the fight that counts as "moves toward the fight"
FE1_TREND_S = 5           # closing speed measured over this many seconds of position history
FE1_SHOOT_PAD_M = 30.0    # an enemy missile unit with an own unit within its range plus this takes part
FE1_OUT_S = 5             # "out" only after this many seconds in a row (no target flicker)
FE1_ESCORT_M = 80.0       # spear, pike or cavalry escort this close covers the general
FE1_HUNT_REACH_S = 90.0   # a rider joins the hunt when it reaches the general this fast (run speed)
FE1_LANE_M = 40.0         # an enemy this close to the straight ride blocks the lane
FE1_HUNT_S = 60           # a hunt holds at most this long (as an F3 gang)
FE1_ABORT_LEVEL = 4       # a rider at this H1 level (wavering) leaves the hunt
FE1_MAX = 3               # owner: 1 to 3 riders
FE1_SAY_S = 60


from twai_unitq import xz_pos as _p
from twai_unitq import mod_get as _mod   # ARB5 fix 15.12.: the rider offer


def _say(tac, mem, key, now, text):
    said = mem.setdefault("said", {})
    if now - said.get(key, -999) >= FE1_SAY_S:
        said[key] = now
        tac.log(text)


def _speed(tac, u):
    try:
        return float(tac.db.get(u["type"]).get("speed_run") or 0) or 3.0
    except Exception:  # noqa
        return 3.0


def _range(tac, u):
    try:
        r = (tac.db.get(u["type"]).get("missile") or {}).get("range") or u.get("range") or 0
    except Exception:  # noqa
        r = u.get("range") or 0
    return float(r or 0)


class Filter(object):
    """Per tick result: tac.fe1.takes_part(uid). Enemies unknown to the filter take part."""

    def __init__(self):
        self.out, self.far_since, self.centre, self.active, self.tick = set(), {}, None, False, -1

    def takes_part(self, uid):
        return uid not in self.out

    def update(self, tac, st):
        now = st["tick"]
        if now < self.tick:
            self.__init__()
        self.tick = now
        own, foes = tac.own(st), tac.foes(st)
        pts = [((a["x"] + e["x"]) / 2.0, (a["z"] + e["z"]) / 2.0) for a in own for e in foes
               if not TRIP.rt(e, "T01-176", "twai_farfoes.Filter.update") and not TRIP.rt(a, "T01-177", "twai_farfoes.Filter.update") and T.dist(_p(a), _p(e)) < T.CONTACT * 1.4]
        self.active = bool(pts and own)
        if not self.active:
            self.out, self.far_since, self.centre = set(), {}, None
            return self
        self.centre = T.centroid(pts)
        out = set()
        for e in foes:
            if self.part_now(tac, e, own, now):
                self.far_since.pop(e["id"], None)
                continue
            t0 = self.far_since.setdefault(e["id"], now)
            if now - t0 >= FE1_OUT_S:
                out.add(e["id"])
        ids = {e["id"] for e in foes}
        self.far_since = {k: v for k, v in self.far_since.items() if k in ids}
        self.out = out
        return self

    def part_now(self, tac, e, own, now):
        if TRIP.rt(e, "T01-178", "twai_farfoes.Filter.part_now") or tac.is_general(e):
            return True
        d_own = min([T.dist(_p(e), _p(a)) for a in own] or [1e9])
        if d_own < FE1_NEAR_M:
            return True
        rng = _range(tac, e)
        if rng > 0 and e.get("ammo") != 0 and d_own <= rng + FE1_SHOOT_PAD_M:
            return True
        d_fight = min(d_own, T.dist(_p(e), self.centre))
        if d_fight <= _speed(tac, e) * FE1_REACH_S:
            return True
        return self._closing(tac, e, own, now) >= FE1_APPROACH_MS

    def _closing(self, tac, e, own, now):
        """Closing speed (m/s) toward the fight centre or the nearest own unit over the last FE1_TREND_S seconds."""
        ph = (getattr(tac, "poshist", {}) or {}).get(e["id"]) or []
        old = [h for h in ph if h[0] <= now - FE1_TREND_S]
        if not old:
            return 0.0
        t0, x0, z0 = old[-1]
        dt = float(max(1, now - t0))
        best = -1e9
        for ref in [self.centre] + [_p(a) for a in own]:
            best = max(best, (T.dist((x0, z0), ref) - T.dist(_p(e), ref)) / dt)
        return best


def update(tac, st):
    """FE1 hook (Tactician.step after H1/B2b): returns the filter for tac.fe1. Never raises."""
    f = tac.__dict__.get("fe1") or Filter()
    try:
        return f.update(tac, st)
    except Exception as e:  # noqa
        f.out = set()
        if not tac.__dict__.get("fe1_broken"):
            tac.fe1_broken = True
            tac.log("FE1: error (%s: %s), no enemy is ignored this tick" % (type(e).__name__, e))
        return f


def takes_part(tac, uid):
    f = tac.__dict__.get("fe1")
    return f is None or f.takes_part(uid)


def keep(tac, foes):
    """Target list without enemies that do not take part; the full list when nothing would be left."""
    f = tac.__dict__.get("fe1")
    if f is None or not f.out:
        return foes
    kept = [e for e in foes if f.takes_part(e["id"])]
    return kept or foes


# --- 2. general hunt

def _mem(tac, now):
    m = tac.__dict__.get("_fe1h")
    if m is None or now < m.get("tick", -1):
        m = tac._fe1h = {"hunt": None, "said": {}, "tick": now}
    m["tick"] = now
    return m


def hunting(tac, eid):
    """True while FE1 hunts enemy eid (F3 then forms no gang on him)."""
    h = (tac.__dict__.get("_fe1h") or {}).get("hunt")
    return (bool(h) and h.get("eid") == eid) or _mod("twai_farmissile").hunting(tac, eid)   # FE1 fix 15.12.: lone missile units


def _escort(c, gen):
    for x in c.foes_list:
        if x["id"] == gen["id"] or x.get("routing") or c.tac.contacts(x, c.own):
            continue
        r = c.role(x)
        if T.dist(_p(x), _p(gen)) < FE1_ESCORT_M and (T.is_cav(r) or T.is_spear(c.tac.db.get(x["type"]) or {}, r)):
            return x
    return None


def exposed(c, gen):
    """The general is uncovered: target_safe holds and no spear, pike or cavalry escort is near him."""
    return c.tac.target_safe(gen, c.own, c.foes_list) and _escort(c, gen) is None


def _seg_d(p, a, b):
    ax, az = b[0] - a[0], b[1] - a[1]
    L2 = ax * ax + az * az
    if L2 <= 1e-9:
        return T.dist(p, a)
    k = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * az) / L2))
    return math.hypot(p[0] - a[0] - k * ax, p[1] - a[1] - k * az)


def lane_clear(c, u, gen):
    """No enemy (but the general and routers) stands within FE1_LANE_M of the straight ride from u to him."""
    return not any(x["id"] != gen["id"] and not x.get("routing") and _seg_d(_p(x), _p(u), _p(gen)) < FE1_LANE_M
                   for x in c.foes_list)


def _level(tac, uid):
    h = tac.__dict__.get("h1")
    try:
        return (h.level(uid) or 1) if h is not None else 1
    except Exception:  # noqa
        return 1


def _form(c, gen):
    """1 to 3 riders (nearest first) with the F3 gang strength against the general and his free helpers, or None."""
    tac = c.tac
    pool = [u for u in GNG._riders(c, {}, GNG.CC._group_of(c.groups)) if _level(tac, u["id"]) < FE1_ABORT_LEVEL
            and T.dist(_p(u), _p(gen)) <= _speed(tac, u) * FE1_HUNT_REACH_S and lane_clear(c, u, gen)]
    pool.sort(key=lambda u: T.dist(_p(u), _p(gen)))
    if not pool or GNG._chaser_near(c, gen, pool[0]):
        return None
    need = GNG._enemy_power(c, gen)
    team, total, n_e = [], 0.0, [gen] + list(c.f3_help)
    for u in pool[:FE1_MAX]:
        team.append(u)
        total += GNG._power(c, u, gen)
        if total * GNG.GP.flank_u(tac, team, n_e) >= GNG.F3_GANG_RATIO * need:   # GP2: flank by unit count (1.0 off)
            return team, total * GNG.GP.flank_u(tac, team, n_e), need
    return None


def _end(c, mem, why):
    h = mem["hunt"]
    mem["hunt"] = None
    _say(c.tac, mem, ("e", h["eid"]), c.now, "FE1: hunt on the enemy general %s ends (%s)" % (h["eid"], why))


def _keep(c, mem, gen):
    """Checks the running hunt; returns the riders that stay, or None when it ends."""
    h, own = mem["hunt"], {u["id"]: u for u in c.own}
    if gen is None or gen["id"] != h["eid"]:
        return _end(c, mem, "he is dead, routs or is out of sight")
    if c.now - h["t0"] >= FE1_HUNT_S:
        return _end(c, mem, "%d s" % FE1_HUNT_S)
    live = [own[x] for x in h["units"] if x in own and x not in c.skip and not own[x].get("routing")
            and _level(c.tac, x) < FE1_ABORT_LEVEL]
    if not live:
        return _end(c, mem, "riders worn (H1 level %d) or gone" % FE1_ABORT_LEVEL)
    hit = any(gen in c.touch.get(u["id"], []) for u in live)
    if not hit and not exposed(c, gen):
        return _end(c, mem, "he reached cover")
    if not hit and not any(lane_clear(c, u, gen) for u in live):
        return _end(c, mem, "an enemy block stands in the way")
    h["units"] = [u["id"] for u in live]
    return live


def _hunt(tac, st, groups, foes):
    mem = _mem(tac, st["tick"])
    if getattr(tac, "hopeless", False) or tac.phase not in ("engage", "pursuit") or not foes:
        mem["hunt"] = None
        return
    c = F2._Ctx(tac, st, groups, foes)
    c.foes_list = list(foes)
    gen = next((e for e in foes if tac.is_general(e) and not TRIP.rt(e, "T01-182", "twai_farfoes._hunt")), None)
    if gen is not None and _mod("twai_cavjob").chess_owns(tac, gen["id"]):   # CMD4 fix 15.12.: the job book hunts him (CMD4_CHESS_ON)
        mem["hunt"] = None
        return
    f3 = (tac.__dict__.get("_f3") or {}).get("gang") or {}
    if gen is not None and WPC.veto(tac, st, None, gen) and not any(   # REPLY1 fix 15.12.: his wing is "cover"
            gen in c.touch.get(x, []) for x in (mem["hunt"] or {}).get("units", ())):   # (outnumbered): no hunt
        mem["hunt"] = None
        return
    if gen is not None and gen["id"] in f3:
        if mem["hunt"]:
            _end(c, mem, "F3 gangs on him")
        return
    if mem["hunt"]:
        live = _keep(c, mem, gen)
    else:
        live = None
        if gen is not None and exposed(c, gen):
            got = _form(c, gen)
            if got:
                team, total, need = got
                live = team
                mem["hunt"] = {"eid": gen["id"], "units": [u["id"] for u in team], "t0": c.now}
                _say(tac, mem, ("s", gen["id"]), c.now, "FE1: hunt on the enemy general %s (uncovered, %s): %s "
                     "(strength %.1f vs %.1f)" % (gen["id"], "out of the fight" if not takes_part_raw(tac, gen)
                                                  else "isolated", ", ".join(u["id"] for u in team), total, need))
    if not live:
        return
    taken = GNG._taken(c, gen, {})
    for u in live:
        g = {"name": "FE1 hunt %s" % u["id"], "units": [u["id"]], "task": "attack", "target": gen["id"],
             "run": True, "on_target_lost": "halt"}
        pk = GNG._pick(c, gen, u, None, taken)
        if pk:
            taken.append(pk[1])
            if pk[0] in ("flank", "rear"):
                g["attack_from"] = pk[0]
        GNG._single(c, u["id"], g)
        _mod("twai_arb5rider").offer(tac, u["id"], "FE1", g, "hunt", gen["id"], c.now, [x["id"] for x in live])   # ARB5 fix 15.12.
        tac.notes[u["id"]] = "FE1: hunts the enemy general %s%s" % (gen["id"], " from the %s" % g["attack_from"]
                                                                     if g.get("attack_from") else "")


def takes_part_raw(tac, gen):
    """Would the general take part without his exemption (far from the fight and idle)?"""
    f = tac.__dict__.get("fe1")
    if f is None or not f.active or f.centre is None:
        return True
    return T.dist(_p(gen), f.centre) <= _speed(tac, gen) * FE1_REACH_S


def hunt(tac, st, groups, foes):
    """FE1 hook (Tactician.step on the final field groups right before F3). Changes groups in place; never raises."""
    keep_g = [dict(g) for g in groups]
    try:
        _hunt(tac, st, groups, foes)
        _mod("twai_farmissile").hunt(tac, st, groups, foes)   # FE1 fix 15.12.: one rider on a lone missile or artillery unit
        groups[:] = [g for g in groups if g.get("units")]
    except Exception as e:  # noqa
        groups[:] = keep_g
        if not tac.__dict__.get("fe1h_broken"):
            tac.fe1h_broken = True
            tac.log("FE1: hunt error (%s: %s), the groups stay as they were this tick" % (type(e).__name__, e))
