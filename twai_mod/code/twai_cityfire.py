"""twai_cityfire.py - SG1 (owner rules city.3, city.5, city.6 of 20.11., twai_dev/docs/karte/battle_city.md): the
targets of the own missiles in a walled city defence. Part of the package SG1 (switches in twai_citywall2.py).

Fire: a unit has flaming missiles now when its missile type has a flaming projectile (twai_siege.flaming_projectile),
flaming is not off (twai_flaming_off.txt) and it does not rain (twai_rain.txt, the owner's marker, as Z24), the bridge
did not refuse its shot types (twai_artillery.Ammo) and it has ammunition left.

Below the wall (hook Tactician._siege_inner_missile after below_targets, switch SG1_FIRE_ON):
  city.3 / settlement.8  only archers (missile type arrow) shoot over the wall; javelins and slings below shoot only at
                         enemies on the wall or inside the city.
  city.6                 without fire no shot at towers or ladders (they only soak up the missiles); rams stay allowed.
  The order of below_targets (Z13z4, city.10 confirmed) is kept.
On the wall (hook siege_finish through twai_citywall2.groups, switch SG1_WALLFIRE_ON), SG1b (owner 25.11.: "Archers stay
on the wall when the target of the attack order is within their range"): a missile unit that waits on its wall place
(group "Wall <id>" keep or halt, Tactician.wall_held with no tick off, on the wall) gets an attack order (arbiter claim
"SG1 wall fire <id>") only on a target within SG1_AIM_K of its missile range from the unit data (3D distance when both
heights are known; no data range: no order). Checked again every tick:
  city.5  with fire: towers and ladders first (the one that reaches the wall first), then rams, then the rest.
  city.6  without fire: never towers or ladders; rams first, then units that carry nothing.
  An order starts only while siege equipment is in range (else fire at will as before); a target is kept within its
  class, a better class takes over. The target leaves the margin range, dies, routs or hides: the next in-range target
  at once, else the order ends with occupy_zone at the unit's own wall point (pure halt without cap zone or while a way
  in is open, Z13z; fire at will in the zone). Off its place, a directive, melee on the wall
  (Tactician._siege_wall_unit) or no ammunition: no order.
  city.6  without fire and only towers or ladders within SIEGE_IN_RANGE_K of its range: fire at will off (o=ID,fire,0,
          switch SG1_SOAK_OFF_ON, needs cap fire), on again (o=ID,fire,1) as soon as a ram or a unit that carries nothing
          is in range, it gets fire, or it no longer waits on its wall place.
  Coming down in time is unchanged (Tactician._siege_wall_unit). Galleries cannot be told from towers in the state.
Logs start with "SG1: ". Never raises. No import of twai_tactics."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

import twai_arbclaim as ARB
import twai_artillery as ART
import twai_citywall2 as CW
import twai_siege as SG

SOAK = ("tower", "ladder")   # city.6: equipment that only soaks up missiles without fire
ARCHER_TYPES = ("arrow",)    # settlement.8: bows shoot over walls (twai_units missile type)
SG1_AIM_K = 0.90             # TWAI guess (SG1b): a wall attack order only on targets within this share of the data range


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


def _d3(u, e):
    """3D distance when both heights are known, else the ground distance."""
    a, b = u.get("alt"), e.get("alt")
    if a is None or b is None:
        return _d(_p(u), _p(e))
    return math.sqrt((u["x"] - e["x"]) ** 2 + (u["z"] - e["z"]) ** 2 + (float(a) - float(b)) ** 2)


def aim_range(tac, u):
    """SG1b: SG1_AIM_K x the missile range from the unit data, None without a data range (then no order)."""
    r = (((tac.db.get(u["type"]) or {}).get("missile") or {}).get("range"))
    return SG1_AIM_K * float(r) if r else None


def aimable(e):
    return not TRIP.rt(e, "T01-063", "twai_cityfire.aimable") and (e.get("men") or 0) > 0 and e.get("visible") is not False and not e.get("hidden")


def mtype(tac, u):
    return ((tac.db.get(u["type"]) or {}).get("missile") or {}).get("type")


def archer(tac, u):
    return mtype(tac, u) in ARCHER_TYPES


def has_fire(tac, u):
    """True: this unit can shoot flaming missiles now."""
    try:
        if u.get("ammo") is not None and u["ammo"] <= 0:
            return False
        mt = mtype(tac, u)
        if mt not in SG.FLAME_TYPES or not SG.flaming_projectile(u["type"], mt)[0]:
            return False
        am = getattr(tac, "ammo", None)
        if am is not None:
            if getattr(am, "off", False) or u["id"] in (getattr(am, "bad", None) or ()):
                return False
            return bool(am.flaming_ok(tac))
        return SG.flaming_enabled(getattr(tac, "game_dir", None)) and not ART.marker(
            getattr(tac, "game_dir", None), ART.RAIN_MARKER)
    except Exception:  # noqa: BLE001
        return False


def kind_of(tac, e):
    return ((getattr(tac, "carriers", None) or {}).get(e["id"]) or {}).get("kind")


def not_over(tac, e):
    """The target needs no shot over the wall: on the wall or inside the city (Tactician.foe_in)."""
    return bool(tac.foe_in(e))


def below(tac, u, tgt):
    """Hook _siege_inner_missile: the targets of below_targets without the ones city.3 and city.6 forbid."""
    try:
        if not CW.on(CW.SG1_FIRE_ON) or not tgt or not CW.walled(tac):
            return tgt
        fire, arch = has_fire(tac, u), archer(tac, u)
        out, soak, over = [], 0, 0
        for e in tgt:
            if not fire and kind_of(tac, e) in SOAK:
                soak += 1
                continue
            if not arch and not not_over(tac, e):
                over += 1
                continue
            out.append(e)
        if soak:
            CW.say(tac, "below soak %s" % u["id"], "%s below the wall: no shot at towers or ladders without flaming "
                   "missiles (city.6)" % u["id"])
        if over:
            CW.say(tac, "below over %s" % u["id"], "%s below the wall (%s): no shot over the wall, only archers "
                   "(city.3, settlement.8)" % (u["id"], mtype(tac, u) or "?"))
        return out
    except Exception as e:  # noqa: BLE001
        CW._err(tac, "below", e)
        return tgt


def wall_class(tac, e, fire):
    """0 tower or ladder (only with fire), 1 ram, 2 a unit that carries nothing; None: not to be shot (city.6)."""
    k = kind_of(tac, e)
    if k in SOAK:
        return 0 if fire else None
    if k == "ram":
        return 1
    return 2


def pick(tac, u, foes, fire, rng, cur=None):
    """(target, class) for a wall missile unit within rng (3D), or (None, None) when no siege equipment is in range
    (shoots at will; an order on a plain soldier would undo the Z24 flaming and the Z13z4 equipment focus). Routing,
    beaten or hidden enemies are no target."""
    cands = []
    soak = False
    for e in foes:
        if not aimable(e) or _d3(u, e) > rng:
            continue
        c = wall_class(tac, e, fire)
        if c is None:
            soak = True
            continue
        cands.append((c, e))
    if not cands:
        return None, None
    best = min(c for c, _e in cands)
    if best == 2 and not soak:
        return None, None   # no equipment in range: at will as before
    pool = [e for c, e in cands if c == best]
    if cur is not None and any(e["id"] == cur for e in pool):
        return next(e for e in pool if e["id"] == cur), best   # keeps its target within the same class

    def key(e):
        eta = ((getattr(tac, "carriers", None) or {}).get(e["id"]) or {}).get("eta")
        return ((eta if eta is not None else 9999.0) if best == 0 else 0.0, _d(_p(e), _p(u)))
    return min(pool, key=key), best


WHY = {0: "%s, reaches the wall first (city.5, flaming)", 1: "ram %s (city.5/6)",
       2: "%s carries nothing (city.6: no fire, no shot at towers or ladders)"}


def soak_only(tac, u, foes, rng):
    """city.6: within rng only towers or ladders (no ram, no unit that carries nothing)."""
    soak = False
    for e in foes:
        if TRIP.rt(e, "T01-064", "twai_cityfire.soak_only") or (e.get("men") or 0) <= 0 or _d(_p(e), _p(u)) > rng:
            continue
        if kind_of(tac, e) not in SOAK:
            return False
        soak = True
    return soak


def on_place(tac, uid, u, g):
    """SG1b: the unit waits on its wall place: its Wall group keeps or halts it, Tactician.wall_held counts no tick off the
    place, and it stands on the wall."""
    h = (getattr(tac, "wall_held", None) or {}).get(uid)
    return (g is not None and g.get("name") == "Wall %s" % uid and g.get("task") in ("keep", "halt")
            and h is not None and h[1] == 0 and tac.own_on_wall(u) is True)


def end_order(tac, uid, u, g, now):
    """SG1b: the attack order ends. A keep group sends nothing and would leave the attack running in the game (the unit
    walks after its target), so the Wall group becomes occupy_zone at the unit's own wall point (fire at will in the zone,
    as Tactician.fire_check), a pure halt without cap zone. While the unit skirmishes or any way in is open
    (Tactician.breach_pts) it gets the pure halt too: no occupy_zone that walks it down and up (Z13z). Any other group
    (halt, zone, move, another module) carries a real order itself. Returns what was sent, or None."""
    if g is None or g.get("name") != "Wall %s" % uid or g.get("task") != "keep":
        return None
    if uid in (getattr(tac, "skirm", None) or {}) or getattr(tac, "breach_pts", None):
        g.update({"task": "halt", "pure": True})
        return "pure halt (a way in is open, no occupy_zone, Z13z)"
    if tac.zone_ok():
        spot = tac.wall_point(*_p(u)) or _p(u)
        tac.zone_sent[uid] = tac.siege_home.get(uid) or spot
        tac.zone_up[uid] = now
        g.update({"task": "zone", "to": [spot[0], spot[1]], "run": False})
        return "occupy_zone at its own wall point (%.0f, %.0f)" % (spot[0], spot[1])
    g.update({"task": "halt", "pure": True})
    return "pure halt"


def wall_groups(tac, st, foes, groups, used):
    """city.5/6 for the missiles waiting on the wall (SG1b, owner 25.11.): an attack order (arbiter claim) only on a target
    within aim_range, checked every tick, ended with a zone order at the own place; city.6 fire at will off while only
    towers or ladders are in range and the unit has no fire, on again otherwise. Bridge lines go to tac.extra_lines."""
    T = CW._T()
    if T is None:
        return
    sm = CW.mem(tac)
    m = sm["fire"]   # uid -> target of its running SG1 attack order
    off = sm.setdefault("fire_off", set())
    lever = CW.SG1_SOAK_OFF_ON and tac.cap("fire")
    by, now = st["by_id"], st["tick"]
    gi = {}
    for g in groups:
        for x in g.get("units") or []:
            gi[x] = g
    seen, want = set(), set()
    for uid, (r, _g) in sorted(tac.siege_roles.items()):
        u = by.get(uid)
        if r != "wall" or u is None or not tac.alive(u) or not T.is_missile(tac.eff_role(u)):
            continue
        if tac.own_on_wall(u) is not True or uid in (getattr(tac, "skirm", None) or {}) or CW._directed(tac, uid, now):
            continue
        if u.get("ammo") is not None and u["ammo"] <= 0:
            continue
        g = gi.get(uid)
        if g is None or g.get("name") != "Wall %s" % uid:
            continue
        fire = has_fire(tac, u)
        if not fire and soak_only(tac, u, foes, T.SIEGE_IN_RANGE_K * tac.unit_range(u)):
            want.add(uid)   # also through a fire check wake (zone at its own place) of the same Wall group
            continue
        if not on_place(tac, uid, u, g):
            continue   # only a unit that waits on its place (never an order off it)
        rng = aim_range(tac, u)
        if rng is None:
            continue
        e, c = pick(tac, u, foes, fire, rng, m.get(uid))
        if e is None:
            continue
        seen.add(uid)
        if m.get(uid) != e["id"]:
            tac.log(CW.LBL + "%s on the wall aims at %s (%.0f m, within %.0f m = %.2f x its range): %s; it stays on the "
                    "wall (owner 25.11.)" % (uid, e["id"], _d3(u, e), rng, SG1_AIM_K, WHY[c] % e["id"]))
        m[uid] = e["id"]
        ng = {"name": "SG1 wall fire %s" % uid, "units": [], "task": "attack", "target": e["id"], "on_target_lost": "halt"}
        why = "on the wall, shoots %s within range (SG1 city.5/6)" % e["id"]
        ARB.take(tac, groups, uid, ng, "SG1", why, now)
        tac.notes[uid] = why
        used.add(uid)
    for uid in [k for k in m if k not in seen]:
        tid = m.pop(uid)
        u = by.get(uid)
        if u is None or not tac.alive(u):
            continue
        how = end_order(tac, uid, u, gi.get(uid), now)
        tac.log(CW.LBL + "%s stops aiming at %s (out of range, gone, or %s off its wall place): %s" % (
            uid, tid, uid, how or "its own group gives the next order"))
    lines = getattr(tac, "extra_lines", None)
    if lines is None:
        return
    for uid in sorted(want - off) if lever else ():
        off.add(uid)
        lines.append("o=%s,fire,0" % uid)
        tac.log(CW.LBL + "%s on the wall: fire at will off, only towers or ladders in range and no flaming missiles "
                "(city.6: they only soak up the missiles)" % uid)
    for uid in sorted(off - want):
        u = by.get(uid)
        if u is None or u.get("routing"):
            continue   # on again once it is seen and stands (a routing unit takes no order)
        off.discard(uid)
        if tac.alive(u):
            lines.append("o=%s,fire,1" % uid)
            tac.log(CW.LBL + "%s: fire at will on again (a target that is no tower or ladder, fire, or off its wall place)"
                    % uid)
