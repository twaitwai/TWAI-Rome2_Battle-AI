"""twai_citywall2.py - SG1 (owner rules city.3, city.4, city.7 of 20.11., twai_dev/docs/karte/battle_city.md): the
defence of a walled city, wall doors, block holder order and the fall back. Master switch of the package SG1; the
missile targets (city.3/5/6) are in twai_cityfire.py, the attacker without equipment (city.11) in twai_cityatt.py.

city.3  The ways up and down the wall (wall doors in towers and wall pieces, twai_siege.wall_doors) are blocked from
        below: enemy foot on the wall, at a ladder or a tower dock within SG1_DOOR_WALL_M of a door top gets one melee
        foot unit of the reserve on the door's ground end (role "door"; a dock only in time, door_in_time), at most
        SG1_DOOR_MAX doors, SG1_DOOR_RESERVE
        fighters stay in the reserve. The holder fights ground enemies within SG1_DOOR_FIGHT_M of the door, else stands
        there facing the door. Released SG1_DOOR_KEEP_S after the last threat, and when the walls are lost (tac.fb).
        The missile part of city.3 (archers alone over the wall) is in twai_cityfire.py.
city.4  Block holder order. Gate block: pikes, hoplites, spears, swords (cavalry could ride through). Wall doors and
        street passages: hoplites, spears, swords; pikes only when every gate block is held by pikes.
        Kinds from the unit data only: twai_pikes.pike, the phalanx abilities of twai_tactics.PHALANX, is_spear.
city.7  No fall back from the first choke point when the walls fall (Z13z9 walls_lost), only when that choke point falls:
        the first line = the block, passage and door holders on the ground when the walls fell. It falls when all of
        them broke or the enemy foot inside is past them by street (twai_rearguard.net_d) within SG1_THROUGH_M of one of
        them (broke through: street by street as before). Enemy foot past them farther away walks round: everybody falls
        back to the square, the holders make a last stand ("SG1 last stand", through twai_arbclaim.take).

Hooks in twai_tactics.py (the siege defence lives there), all behind SG1_ON and a walled city defence: siege_assign
gate block pick (gate_holder), choke_assign pool (street_pool), walls_lost (choke_falls), fallback_line (to_square),
_siege_inner_missile (twai_cityfire.below), siege_finish after the SN3b restore (groups: doors, wall missile targets
of twai_cityfire, last stand). twai_siege.py SiegeAttack.step after the sally (twai_cityatt.step, city.11).
Claims: twai_arbclaim.take moves the units, group names "SG1 ..." (twai_arbiter.OWNERS row "SG1 "; in a siege ARB1
writes no claim by its design). Logs start with "SG1: ". Never raises. No import of twai_tactics."""
import math
import sys

import twai_arbclaim as ARB
import twai_pikes as PK
import twai_rearguard as RG
import twai_siege as SG

SG1_ON = True             # package switch SG1 (owner 17.11.: new switches default ON)
SG1_DOORS_ON = True       # city.3 wall door blocks
SG1_ORDER_ON = True       # city.4 block holder order
SG1_CHOKE_ON = True       # city.7 fall back only when the first choke point falls
SG1_FIRE_ON = True        # city.3/5/6 targets of the missiles below the wall (twai_cityfire.below)
SG1_WALLFIRE_ON = True    # city.5/6 missiles on the wall (twai_cityfire.wall_groups): attack orders only within range (SG1b)
SG1_SOAK_OFF_ON = True    # city.6 fix 25.11.: no fire, only towers or ladders in range: fire at will off, on again after
SG1_ATT_ON = True         # city.11 attacker without equipment (twai_cityatt)

SG1_DOOR_WALL_M = 60.0    # TWAI guess: enemy on the wall, at a ladder or a dock this near a door top makes it a door to block
SG1_DOOR_MAX = 3          # TWAI guess: at most this many door holders
SG1_DOOR_RESERVE = 1      # TWAI guess: this many melee fighters stay in the reserve
SG1_DOOR_KEEP_S = 40      # TWAI guess: a door holder stays this long after the last threat near its door
SG1_DOOR_FIGHT_M = 25.0   # TWAI guess: a ground enemy this near the door: the holder attacks it
SG1_DOOR_IN_M = 6.0       # the holder stands this far inside the door's ground end
SG1_PAST_M = 20.0         # TWAI guess: an enemy at least this much closer to the square (street metres) is past a holder
SG1_THROUGH_M = 60.0      # TWAI guess: an enemy past the first line this near one of its holders broke through
SG1_LAST_M = 40.0         # a last stand holder attacks ground enemies this near (SIEGE_BLOCK_ENGAGE_M)
LBL = "SG1: "

GATE_ORDER = ("pike", "hoplite", "spear", "sword")
STREET_ORDER = ("hoplite", "spear", "sword", "pike")
HOLD_ROLES = ("block", "choke", "door")


def _T():
    return sys.modules.get("twai_tactics")


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def on(part=True):
    return bool(SG1_ON and part)


def mem(tac):
    m = getattr(tac, "_sg1", None)
    if m is None:
        m = tac._sg1 = {"doors": {}, "first": None, "square": False, "last": [], "said": {}, "fire": {}, "err": False}
    return m


def say(tac, key, text):
    """One log line per key and text (a changed text is logged again)."""
    m = mem(tac)
    if m["said"].get(key) != text:
        m["said"][key] = text
        tac.log(LBL + text)


def _err(tac, where, e):
    m = mem(tac)
    if not m["err"]:
        m["err"] = True
        tac.log(LBL + "error in %s: %s: %s" % (where, type(e).__name__, e))


def walled(tac):
    c = getattr(tac, "city", None)
    return bool(c is not None and getattr(c, "walled", False) and callable(getattr(tac, "siege_def", None))
                and tac.siege_def())


def kind(tac, u):
    """'pike' | 'hoplite' | 'spear' | 'sword' (any other melee foot), from the unit data."""
    d = tac.db.get(u["type"]) or {}
    if PK.pike(tac.db, u["type"]):
        return "pike"
    T = _T()
    if T is not None and any(k in T.PHALANX for k in (d.get("active_abilities") or [])):
        return "hoplite"
    if T is not None and T.is_spear(d, tac.db.role_of(u)):
        return "spear"
    return "sword"


def fighter(tac, u):
    """Melee foot that may hold a block: never the general, cavalry, missiles, elephants, chariots, artillery, ships."""
    T = _T()
    r = tac.eff_role(u)
    return not (tac.is_general(u) or (T is not None and (T.is_cav(r) or T.is_missile(r)))
                or r in ("elephant", "chariot", "artillery", "ship") or u.get("kind") in ("cav", "ship"))


def pikes_free(tac, st, sr):
    """city.4: pikes may hold doors and streets only when every gate block is held by pikes (at least one block)."""
    blocks = [uid for uid, (r, _g) in sr.items() if r == "block" and uid in st["by_id"]]
    return bool(blocks) and all(kind(tac, st["by_id"][uid]) == "pike" for uid in blocks)


def gate_holder(tac, pool, spot, strength):
    """Hook siege_assign: the gate block of city.4 (pike, hoplite, spear, sword), within one kind the old measure
    (strength and distance). None: the old pick."""
    try:
        if not on(SG1_ORDER_ON) or not pool or not walled(tac):
            return None
        best = min(pool, key=lambda u: (GATE_ORDER.index(kind(tac, u)), -(strength(u) * 10 - _d(_p(u), spot) / 20.0)))
        say(tac, "gate %s" % best["id"], "%s holds the gate block (%s; city.4 order pikes, hoplites, spears, swords)" % (
            best["id"], kind(tac, best)))
        return best
    except Exception as e:  # noqa: BLE001
        _err(tac, "gate_holder", e)
        return None


def street_pool(tac, st, sr, pool, fighter_fn):
    """Hook choke_assign: the holders of a street passage (city.4): the first kind of hoplites, spears, swords, pikes
    (pikes only when the gates have theirs) that the reserve has; the caller takes the nearest of them. None: the old
    pool (switch off, no walled city defence, error)."""
    try:
        if not on(SG1_ORDER_ON) or not walled(tac):
            return None
        pool = [u for u in pool if fighter_fn(u) and fighter(tac, u)]
        return tier(tac, st, sr, pool)
    except Exception as e:  # noqa: BLE001
        _err(tac, "street_pool", e)
        return None


def tier(tac, st, sr, pool):
    pk = pikes_free(tac, st, sr)
    for k in STREET_ORDER:
        got = [u for u in pool if kind(tac, u) == k]
        if got and (k != "pike" or pk):
            return got
    return []


# ---------------------------------------------------------------- city.3 wall doors
def _directed(tac, uid, now):
    d = (getattr(tac, "directives", None) or {}).get(uid)
    return bool(d and len(d) > 1 and d[1] is not None and d[1] >= now)


def door_threats(tac, st, foes):
    """{door k: (door, nearest threat distance, eta)}: enemy foot on the wall or at a ladder (eta 0), or a tower or ladder
    dock (eta: seconds until its deck fills, None unknown) within SG1_DOOR_WALL_M of the door top. eta is the soonest."""
    c = tac.city
    pts = [(_p(e), 0.0) for e in foes if not e.get("routing") and tac.foe_is_foot(e) and tac.foe_on_wall(e)]
    pts += [(_p(e), 0.0) for e in (getattr(tac, "ladder_foes", None) or []) if not e.get("routing")]
    pts += [(tuple(t["dock"]), t.get("eta")) for t in (getattr(tac, "dock_threats", None) or []) if t.get("dock")]
    out = {}
    for d in SG.wall_doors(c):
        near = [(_d(p, d["top"]), eta) for p, eta in pts if _d(p, d["top"]) <= SG1_DOOR_WALL_M]
        if near:
            etas = [eta for _n, eta in near if eta is not None]
            out[d["k"]] = (d, min(n for n, _eta in near), min(etas) if etas else None)
    return out


def door_in_time(tac, u, d, eta):
    """Fix 25.11.: a dock 2 minutes out took the reserve before the dock defenders and the reserve split (Z13y, Z13u).
    A dock threat calls a holder only when its deck fills within his run to the door plus SIEGE_UP_MARGIN_S (in time, as
    the dock defenders of Tactician.dock_assign); enemies on the wall or at a ladder at once, an unknown ETA not yet."""
    if eta is None:
        return False
    T = _T()
    if T is None:
        return eta <= 0.0
    run = T.SIEGE_PATH_K * _d(_p(u), d["ground"]) / T.SIEGE_RUN_MS
    return eta <= run + T.SIEGE_UP_MARGIN_S


def door_spot(tac, d):
    g, t = d["ground"], d["top"]
    L = _d(g, t)
    if L < 1e-6:
        return tuple(g)
    p = (g[0] + (g[0] - t[0]) / L * SG1_DOOR_IN_M, g[1] + (g[1] - t[1]) / L * SG1_DOOR_IN_M)
    return p if SG.walkable(tac.city, p) and tac.city.is_inside(*p) is True else tuple(g)


def doors(tac, st, foes, groups, used):
    """city.3: assign, keep and release the door holders; their groups."""
    m, sr, now, by = mem(tac), tac.siege_roles, st["tick"], st["by_id"]
    hold = m["doors"]
    for uid in list(hold):
        u = by.get(uid)
        if u is None or not tac.alive(u) or u.get("routing") or sr.get(uid, ("",))[0] != "door":
            hold.pop(uid)
    if getattr(tac, "fb", None) is not None:
        for uid, j in list(hold.items()):
            hold.pop(uid)
            sr[uid] = ("reserve", None)
            tac.log(LBL + "%s leaves wall door %d, the walls are lost (fall back)" % (uid, j["k"]))
        return
    thr = door_threats(tac, st, foes)
    for uid, j in list(hold.items()):
        if j["k"] in thr:
            j["t"] = now
        elif now - j["t"] > SG1_DOOR_KEEP_S:
            hold.pop(uid)
            sr[uid] = ("reserve", None)
            tac.log(LBL + "%s leaves wall door %d (no enemy on the wall near it for %d s), back into the reserve" % (
                uid, j["k"], SG1_DOOR_KEEP_S))
    held = {j["k"] for j in hold.values()}
    live = [e for e in foes if not e.get("routing")]
    for k, (d, near, eta) in sorted(thr.items(), key=lambda kv: kv[1][1]):
        if k in held or len(hold) >= SG1_DOOR_MAX or eta is None:
            continue
        res = [by[uid] for uid, (r, _g) in sr.items() if r == "reserve" and uid in by and not tac.contacts(by[uid], live)
               and fighter(tac, by[uid]) and not _directed(tac, uid, now) and tac.alive(by[uid])
               and not by[uid].get("routing") and tac.elevated(by[uid]) is not True]
        if eta > 0.0 and res and not any(door_in_time(tac, u, d, eta) for u in res):
            continue   # the dock is still far out: no holder yet (and no "no holder" note)
        if len(res) <= SG1_DOOR_RESERVE:
            say(tac, "door none", "wall door %d has no holder (only %d melee fighters in the reserve, %d stay)" % (
                k, len(res), SG1_DOOR_RESERVE))
            break
        pool = tier(tac, st, sr, res)
        if not pool:
            continue
        best = min(pool, key=lambda u: _d(_p(u), d["ground"]))
        if not door_in_time(tac, best, d, eta):
            continue
        sr[best["id"]] = ("door", "wall door %d" % k)
        hold[best["id"]] = {"k": k, "door": d, "t": now}
        held.add(k)
        what = "enemy on the wall or at a ladder %.0f m from it" % near if eta <= 0.0 else \
            "a dock %.0f m from it fills in about %.0f s" % (near, eta)
        tac.log(LBL + "%s (%s) blocks wall door %d at (%.0f, %.0f) from below, %s: he stays on the wall for the missiles "
                "(city.3)" % (best["id"], kind(tac, best), k, d["ground"][0], d["ground"][1], what))
    ground = [e for e in foes if not e.get("routing") and tac.foe_in(e) and not tac.foe_on_wall(e)]
    for uid, j in sorted(hold.items()):
        u = by[uid]
        d = j["door"]
        spot = door_spot(tac, d)
        near = [e for e in ground if _d(_p(e), d["ground"]) < SG1_DOOR_FIGHT_M]
        if near:
            e = min(near, key=lambda f: _d(_p(f), _p(u)))
            g = {"name": "SG1 door %s" % uid, "units": [], "task": "attack", "target": e["id"], "run": True,
                 "on_target_lost": "halt"}
            why = "blocks wall door %d, fights %s who came down" % (j["k"], e["id"])
        else:
            g = {"name": "SG1 door %s" % uid, "units": [], "task": "move", "to": list(spot), "shape": "free",
                 "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}], "face": list(d["top"]),
                 "run": _d(_p(u), spot) > 40}
            why = "blocks wall door %d from below (city.3)" % j["k"]
        ARB.take(tac, groups, uid, g, "SG1", why, now)
        tac.notes[uid] = why
        used.add(uid)


# ---------------------------------------------------------------- city.7 first choke point
def _street_m(tac, p):
    d = None
    try:
        d = RG.net_d(tac, p)
    except Exception:  # noqa: BLE001
        d = None
    return d if d is not None else _d(p, tac.city.plaza)


def choke_falls(tac, st, foes, why):
    """Hook walls_lost (why = the old reason, never None here): None while the first choke point holds, else the reason
    (old one plus the city.7 part). Walk round: the fall back goes to the square, the holders make a last stand."""
    try:
        if not on(SG1_CHOKE_ON) or not walled(tac):
            return why
        m, by = mem(tac), st["by_id"]
        if m["first"] is None:
            m["first"] = sorted(uid for uid, (r, _g) in tac.siege_roles.items() if r in HOLD_ROLES and uid in by
                                and tac.alive(by[uid]) and not by[uid].get("routing") and tac.elevated(by[uid]) is not True)
            if not m["first"]:
                tac.log(LBL + "the walls fall (%s), no choke point is held: fall back as before" % why)
                return why
            tac.log(LBL + "the walls fall (%s), the first choke point holds: %s (city.7: no fall back until it falls)" % (
                why, ", ".join("%s %s" % (uid, (tac.siege_roles.get(uid) or ("", ""))[1] or "") for uid in m["first"])))
        alive = [by[uid] for uid in m["first"] if uid in by and tac.alive(by[uid]) and not by[uid].get("routing")]
        if not alive:
            tac.log(LBL + "the first choke point fell (%s broke): fall back street by street" % ", ".join(m["first"]))
            return why + "; the first choke point fell"
        hm = min(_street_m(tac, _p(u)) for u in alive)
        past = [e for e in foes if not e.get("routing") and tac.foe_is_foot(e) and tac.foe_in(e)
                and not tac.foe_on_wall(e) and _street_m(tac, _p(e)) + SG1_PAST_M < hm]
        if not past:
            say(tac, "hold", "the walls fell, the first choke point still holds (%s): no fall back yet (city.7)" % (
                ", ".join(u["id"] for u in alive)))
            return None
        thr = [e for e in past if any(_d(_p(e), _p(u)) <= SG1_THROUGH_M for u in alive)]
        if thr:
            tac.log(LBL + "the enemy broke through the first choke point (%s past %s): fall back street by street" % (
                ", ".join(e["id"] for e in thr), ", ".join(u["id"] for u in alive)))
            return why + "; the enemy broke through the first choke point"
        m["square"], m["last"] = True, [u["id"] for u in alive]
        tac.log(LBL + "the enemy walks round the first choke point (%s by another street): fall back to the square, %s "
                "make a last stand (city.7)" % (", ".join(e["id"] for e in past), ", ".join(m["last"])))
        return why + "; the enemy walks round the first choke point: to the square, the block makes a last stand"
    except Exception as e:  # noqa: BLE001
        _err(tac, "choke_falls", e)
        return why


def to_square(tac):
    """Hook fallback_line: True after a walk round (the first fall back line is the square)."""
    return bool(on(SG1_CHOKE_ON) and mem(tac)["square"])


def last_stand(tac, st, foes, groups, used):
    m, by, now = mem(tac), st["by_id"], st["tick"]
    if not (m["square"] and getattr(tac, "fb", None) is not None):
        return
    ground = [e for e in foes if not e.get("routing") and tac.foe_in(e) and not tac.foe_on_wall(e)]
    for uid in m["last"]:
        u = by.get(uid)
        if u is None or not tac.alive(u) or u.get("routing") or _directed(tac, uid, now):
            continue
        near = [e for e in ground if _d(_p(e), _p(u)) <= SG1_LAST_M]
        if near:
            e = min(near, key=lambda f: _d(_p(f), _p(u)))
            g = {"name": "SG1 last stand %s" % uid, "units": [], "task": "attack", "target": e["id"],
                 "on_target_lost": "halt"}
            why = "last stand at the first choke point against %s (city.7)" % e["id"]
        else:
            g = {"name": "SG1 last stand %s" % uid, "units": [], "task": "halt"}
            why = "last stand at the first choke point (city.7)"
        ARB.take(tac, groups, uid, g, "SG1", why, now)
        tac.notes[uid] = why
        used.add(uid)


# ---------------------------------------------------------------- hook
def groups(tac, st, foes, groups_in, used):
    """Hook siege_finish (after the SN3b restore): door holders (city.3), wall missile targets (city.5/6, twai_cityfire),
    last stand (city.7). Returns the groups (changed in place by twai_arbclaim.take)."""
    try:
        if not on() or not walled(tac):
            return groups_in
        if SG1_DOORS_ON:
            doors(tac, st, foes, groups_in, used)
        if SG1_WALLFIRE_ON:
            import twai_cityfire as CF
            CF.wall_groups(tac, st, foes, groups_in, used)
        if SG1_CHOKE_ON:
            last_stand(tac, st, foes, groups_in, used)
    except Exception as e:  # noqa: BLE001
        _err(tac, "groups", e)
    return groups_in
