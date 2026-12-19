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
SG1 fix 08.12. (Taras 20261208_204318): siege_assign gate and wall pools (free: no unit with a ground enemy at hand),
gate_holder (near the gate by street first), choke_assign (choke_keep), choke_group (choke_rear, choke_face).
Claims: twai_arbclaim.take moves the units, group names "SG1 ..." (twai_arbiter.OWNERS row "SG1 "; in a siege ARB1
writes no claim by its design). Logs start with "SG1: ". Never raises. No import of twai_tactics."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_arbclaim as ARB
import twai_cityshrink as SHR   # SHR1: a weaker army shrinks to the square mouths
import twai_command as CMD   # SG1 fix 08.12. (2): the board's ratio classes (strong >= 1.5)
import twai_pikes as PK
import twai_rearguard as RG
import twai_siege as SG
import twai_spearblock as SPR   # SPR1: a spear door holder holds its door, no charge
import twai_streetcav as SC
import twai_streets as STR

SG1_ON = True             # package switch SG1 (owner 17.11.: new switches default ON)
SG1_DOORS_ON = True       # city.3 wall door blocks
SG1_ORDER_ON = True       # city.4 block holder order
SG1_CHOKE_ON = True       # city.7 fall back only when the first choke point falls
SG1_FIRE_ON = True        # city.3/5/6 targets of the missiles below the wall (twai_cityfire.below)
SG1_WALLFIRE_ON = True    # city.5/6 missiles on the wall (twai_cityfire.wall_groups): attack orders only within range (SG1b)
SG1_SOAK_OFF_ON = True    # city.6 fix 25.11.: no fire, only towers or ladders in range: fire at will off, on again after
SG1_ATT_ON = True         # city.11 attacker without equipment (twai_cityatt)
SG1_NEAR_ON = True        # SG1 fix 08.12.: the threat at hand first (no far gate or wall pull, passage kept, rear attacked)
SG1_AXIS_ON = True        # SG1 fix 08.12.: a passage holder faces along the street axis towards the enemy side

SG1_DOOR_WALL_M = 60.0    # TWAI guess: enemy on the wall, at a ladder or a dock this near a door top makes it a door to block
SG1_DOOR_MAX = 3          # TWAI guess: at most this many door holders
SG1_DOOR_RESERVE = 1      # TWAI guess: this many melee fighters stay in the reserve
SG1_DOOR_KEEP_S = 40      # TWAI guess: a door holder stays this long after the last threat near its door
SG1_DOOR_FIGHT_M = 25.0   # TWAI guess: a ground enemy this near the door: the holder attacks it
SG1_DOOR_IN_M = 6.0       # the holder stands this far inside the door's ground end
SG1_PAST_M = 20.0         # TWAI guess: an enemy at least this much closer to the square (street metres) is past a holder
SG1_THROUGH_M = 60.0      # TWAI guess: an enemy past the first line this near one of its holders broke through
SG1_LAST_M = 40.0         # a last stand holder attacks ground enemies this near (SIEGE_BLOCK_ENGAGE_M)
SG1_BUSY_M = RG.RG_REAR_M         # a ground enemy inside this near a unit (or its passage) is its threat at hand (80 m)
SG1_BUSY_KEEP_S = RG.RG_CLEAR_S   # ... and the unit stays busy this long after the last one (RG1 episode end, 8 s)
SG1_CRIT_ON = True        # SG1 fix 08.12. (2): class order with the critical-spot exception only (tier, free)
SG1_GATE_ON = True        # SG1 fix 08.12. (2): a gate gets a block only on a threat at that gate, never as a precaution
SG1_REAR_M = 130.0        # TWAI guess (from the log): a passage holder keeps his passage for and attacks ground enemies
                          # behind it this near its passage point (RG1: E1.4 128 m from A1.6's rear, 20261208_204318)
SG1_FACE_M = 100.0        # the face point of a passage holder lies this far along the street axis
SG1_CRIT_M = 40.0         # owner 08.12. (3): a ground enemy this near a unit: it holds, its spot is critical
SG1_GATE_FOOT_M = 80.0    # owner 08.12. (3): enemy foot outside this near a gate makes it busy (was SIEGE_GATE_FOOT_M 150)
SG1_BURN_ON = True        # owner 08.12. (5): a gate whose health falls (fire, ram) is busy before it opens
SG1_BURN_DROP = 0.05      # TWAI guess: gate health fell at least this much ...
SG1_BURN_S = 30.0         # ... within this many seconds = the gate is under attack (burning or rammed)
SG1_FRONT_M = 80.0        # owner 08.12. (3): an enemy in front of a passage holder this near: its front is engaged
LBL = "SG1: "

GATE_ORDER = ("pike", "hoplite", "spear", "sword")
STREET_ORDER = ("hoplite", "spear", "sword", "pike")
HOLD_ROLES = ("block", "choke", "door")


def _T():
    return sys.modules.get("twai_tactics")


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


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
    if T is not None and (any(k in T.PHALANX for k in (d.get("active_abilities") or [])) or PK.unk_kind(tac.db, u["type"]) == "hoplite"):
        return "hoplite"   # W0.2: a hoplite type without unit data by its key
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
    (strength and street distance). SG1 fix 08.12. (2): the class order beats distance (owner); a unit at a critical
    spot never reaches the pool (free). None: the old pick."""
    try:
        if not on(SG1_ORDER_ON) or not pool or not walled(tac):
            return None
        walk = {u["id"]: _d(_p(u), spot) for u in pool}
        if on(SG1_NEAR_ON):   # street metres decide within one class only
            walk = {u["id"]: walk_m(tac, _p(u), spot) for u in pool}
        best = min(pool, key=lambda u: (GATE_ORDER.index(kind(tac, u)), -(strength(u) * 10 - walk[u["id"]] / 20.0)))
        say(tac, "gate %s" % best["id"], "%s holds the gate block (%s; city.4 order pikes, hoplites, spears, swords)" % (
            best["id"], kind(tac, best)))
        return best
    except Exception as e:  # noqa: BLE001
        _err(tac, "gate_holder", e)
        return None


def street_pool(tac, st, sr, pool, fighter_fn, spot=None):
    """Hook choke_assign: the holders of a street passage (city.4): the first kind of hoplites, spears, swords, pikes
    (pikes only when the gates have theirs) that the reserve has; the caller takes the nearest of them. None: the old
    pool (switch off, no walled city defence, error)."""
    try:
        if not on(SG1_ORDER_ON) or not walled(tac):
            return None
        pool = [u for u in pool if fighter_fn(u) and fighter(tac, u)]
        return tier(tac, st, sr, pool, spot)
    except Exception as e:  # noqa: BLE001
        _err(tac, "street_pool", e)
        return None


def tier(tac, st, sr, pool, spot=None):
    pk = pikes_free(tac, st, sr)
    if on(SG1_NEAR_ON) and on(SG1_CRIT_ON) and walled(tac):   # SG1 fix 08.12. (2): a unit at a critical spot stays, the next class comes
        ground = _ground(tac, st)       # (a unit within SG1_BUSY_M of the job spot does not leave its threat: free)
        keep = [u for u in pool if (spot is None or _d(_p(u), tuple(spot)) >= SG1_BUSY_M)
                and critical(tac, st, u, ground)]
        for u in keep:
            say(tac, "crit %s" % u["id"], "%s stays at its critical spot, the next melee unit by class order goes" % u["id"])
        pool = [u for u in pool if u not in keep]
    for k in STREET_ORDER:
        got = [u for u in pool if kind(tac, u) == k]
        if got and (k != "pike" or pk):
            return got
    return []


# ---------------------------------------------------------------- SG1 fix 08.12.: the threat at hand first
def _ground(tac, st):
    """Enemies on the ground inside the city (not on the wall, not routing)."""
    return [e for e in tac.foes(st) if not TRIP.rt(e, "T01-071", "twai_citywall2._ground") and tac.foe_in(e) and not tac.foe_on_wall(e)]


def _near(ground, pts, r):
    return [e for e in ground if any(_d(_p(e), q) < r for q in pts)]


def busy(tac, st, u, ground=None):
    """True while a ground enemy inside is within SG1_BUSY_M of the unit, and SG1_BUSY_KEEP_S after the last one."""
    now = st["tick"]
    seen = mem(tac).setdefault("busy", {})
    if _near(_ground(tac, st) if ground is None else ground, [_p(u)], SG1_BUSY_M):
        seen[u["id"]] = now
        return True
    return now - seen.get(u["id"], -1e9) <= SG1_BUSY_KEEP_S


def critical(tac, st, u, ground=None):
    """SG1 fix 08.12. (2), the only exception to the class order (owner): the unit's spot is critical. True while it
    holds (a ground enemy within SG1_CRIT_M, fix (3)) or while the own units left within SG1_BUSY_M would not be strong
    against the enemies there without it (twai_command ratio class, power from stats); a unit without an enemy at hand
    stays critical SG1_BUSY_KEEP_S after the last one (busy)."""
    ground = _ground(tac, st) if ground is None else ground
    his = _near(ground, [_p(u)], SG1_BUSY_M)
    if not busy(tac, st, u, ground):
        return False
    if not his:
        return True     # the busy hysteresis
    if any(_d(_p(e), _p(u)) < SG1_CRIT_M for e in his):
        return True
    own = [o for o in tac.own(st) if o["id"] != u["id"] and o.get("men", 0) > 0 and not TRIP.rt(o, "T01-072", "twai_citywall2.critical")
           and tac.elevated(o) is not True and _d(_p(o), _p(u)) < SG1_BUSY_M]
    return CMD.ratio_class(sum(float(tac.power(o)) for o in own), sum(float(tac.power(e)) for e in his)) != "strong"


def gate_burning(tac, st, g, now):
    """Hook block_gates (owner 08.12. (5)): the reason text when the gate's health (bridge b= line, 0..1, every 5 s)
    fell by SG1_BURN_DROP or more within SG1_BURN_S while it still stands (fire or a ram: at 0 it is open like a rammed
    gate), else None. Memory tac._sg1_gate_hp {key: [(tick, health), ...]}. Never raises."""
    try:
        if not on(SG1_BURN_ON):
            return None
        b = (st.get("buildings") or {}).get(g.get("k"))
        if not b or b.get("health") is None:
            return None
        mem = tac.__dict__.setdefault("_sg1_gate_hp", {})
        h = float(b["health"])
        seq = [x for x in mem.get(g.get("k"), []) if now - x[0] <= SG1_BURN_S]
        seq.append((now, h))
        mem[g.get("k")] = seq
        top = max(x[1] for x in seq)
        if top - h >= SG1_BURN_DROP:
            return "gate under attack (health %.0f %% -> %.0f %% in %.0f s)" % (100 * top, 100 * h, SG1_BURN_S)
    except Exception as e:  # noqa: BLE001
        _err(tac, "gate_burning", e)
    return None


def gate_strict(tac, st, sectors):
    """Hook block_gates: True = never a gate block as a precaution ("nearest enemy"), only the gate reasons count (a
    ram or engine heading for the gate, enemy foot within SG1_GATE_FOOT_M, a broken gate with enemies within 150 m,
    enemies inside or on the wall near it). Owner 08.12.: A1.6 went to the quiet South and North gates for nothing.
    Fix 08.12. (3) (owner): also before the attack shows itself (the latch is always on)."""
    try:
        if not on(SG1_GATE_ON) or not walled(tac):
            return False
        say(tac, "gate strict", "gate blocks only on a threat at that gate (ram, foot within %.0f m, inside or on the "
            "wall near it), never as a precaution" % SG1_GATE_FOOT_M)
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, "gate_strict", e)
        return False


def free(tac, st, pool, spot=None):
    """Hook siege_assign (gate block and wall defender pools): without the units that fight a ground enemy at hand
    (owner 08.12.: a street holder is not pulled across the city to a gate while enemies are next to it). A unit within
    SG1_BUSY_M of the job spot stays in the pool (it does not leave its threat)."""
    try:
        if not on(SG1_NEAR_ON) or not pool or not walled(tac):
            return pool
        ground = _ground(tac, st)
        out = [u for u in pool if (spot is not None and _d(_p(u), tuple(spot)) < SG1_BUSY_M)
               or not (critical(tac, st, u, ground) if on(SG1_CRIT_ON) else busy(tac, st, u, ground))]
        for u in pool:
            if u not in out:
                say(tac, "busy %s" % u["id"], "%s stays at its critical spot (ground enemy within %.0f m, holding or "
                    "the others there not strong without it), no gate or wall job" % (u["id"], SG1_BUSY_M))
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, "free", e)
        return pool


def walk_m(tac, p, q):
    """Street metres from p to q (straight metres off the street net)."""
    try:
        c = tac.city
        src = SC._src(c, p)[1]
        n = c.node_at(q[0], q[1], near_m=STR.SN_NODE_NEAR_M)
        r = STR.path(c, src, n) if src and n is not None else None
        if r:
            return r[0] + _d(q, c.nodes[n]["c"])
    except Exception:  # noqa: BLE001
        pass
    return _d(p, q)


def choke_keep(tac, st, uid, job):
    """Hook choke_assign: a passage holder keeps its passage while a ground enemy is within SG1_BUSY_M of it or of the
    passage (the attack points come from the wall and the gates; an enemy already in the street is none)."""
    try:
        u = st["by_id"].get(uid)
        if not on(SG1_NEAR_ON) or u is None or not walled(tac):
            return False
        ground = _ground(tac, st)
        if _near(ground, [_p(u), tuple(job["pt"])], SG1_BUSY_M):
            say(tac, "keep %s" % uid, "%s keeps the passage at (%.0f, %.0f): enemy on the ground within %.0f m" % (
                uid, job["pt"][0], job["pt"][1], SG1_BUSY_M))
            return True
        rear = choke_rear(tac, u, job, ground)   # SG1 fix 08.12. (2): enemies behind it: keep it and attack them
        if rear:
            say(tac, "keep %s" % uid, "%s keeps the passage at (%.0f, %.0f): %s behind it within %.0f m" % (
                uid, job["pt"][0], job["pt"][1], rear[0]["id"], SG1_REAR_M))
            return True
        return False
    except Exception as e:  # noqa: BLE001
        _err(tac, "choke_keep", e)
        return False


def _axis(tac, job):
    """Unit vector along the street centre line at the passage point, towards the enemy side (the line end nearer the
    old face knot); None without a line."""
    c = tac.city
    e = next((x for x in STR.edges(c) if x["id"] == job["id"] and x.get("kind") == job.get("kind")), None)
    line = [tuple(q) for q in (e.get("line") or [])] if e else []
    if len(line) < 2:
        return None
    pt, fc = tuple(job["pt"]), tuple(job["face"])
    k = min(range(len(line) - 1), key=lambda i: STR._seg_d(pt, line[i], line[i + 1]))
    a, b = line[k], line[k + 1]
    L = _d(a, b)
    if L < 1.0:
        return None
    tx, tz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    if _d(line[0], fc) < _d(line[-1], fc):     # the enemy side is the start of the line
        tx, tz = -tx, -tz
    return tx, tz


def choke_targets(tac, u, job, inside_foes, near):
    """Hook choke_group, fix 08.12. (3) (owner, like the village rear cover): the enemies a passage holder attacks. Its
    front free: the near ones, else the ones behind it (choke_rear). Its front engaged (an enemy on the enemy side of
    the street axis within SG1_FRONT_M of it or the passage): only the front ones; RG1
    (twai_rearguard) sends another free melee foot unit to its rear and it keeps facing its street."""
    try:
        rear = choke_rear(tac, u, job, inside_foes)
        if not on(SG1_NEAR_ON) or not walled(tac):
            return near or rear
        pt = tuple(job["pt"])
        ax = _axis(tac, job) if on(SG1_AXIS_ON) else None
        if ax is None:
            fc = tuple(job["face"])
            L = _d(fc, pt)
            ax = ((fc[0] - pt[0]) / L, (fc[1] - pt[1]) / L) if L >= 1.0 else (0.0, 0.0)
        front = [e for e in inside_foes if not TRIP.rt(e, "T01-073", "twai_citywall2.choke_targets") and not tac.foe_on_wall(e)
                 and (e["x"] - pt[0]) * ax[0] + (e["z"] - pt[1]) * ax[1] >= 0.0
                 and min(_d(_p(e), pt), _d(_p(e), _p(u))) < SG1_FRONT_M]
        if not front:
            return near or rear
        ids = {e["id"] for e in rear}
        if rear:
            say(tac, "rear cover %s" % u["id"], "%s keeps facing its street (front engaged), %s behind it is for the "
                "rear guard (RG1, a free melee foot unit)" % (u["id"], rear[0]["id"]))
        return [e for e in near if e["id"] not in ids]
    except Exception as e:  # noqa: BLE001
        _err(tac, "choke_targets", e)
        return near or choke_rear(tac, u, job, inside_foes)


def rear_melee(tac, u):
    """Hook RG1 free_foot, fix 08.12. (3) (owner): in the walled city defence any melee foot unit (never cavalry,
    missiles or the general) may cover the rear of a street block, not only spears and pikes."""
    try:
        lent = ((getattr(tac, "_cty1b", None) or {}).get("cur") or {}).get("lent") or ()   # CTY1b counter-attack keeps its own
        return bool(on(SG1_NEAR_ON) and walled(tac) and fighter(tac, u) and u["id"] not in lent)
    except Exception as e:  # noqa: BLE001
        _err(tac, "rear_melee", e)
        return False


def rear_pick(tac, st, cands, pt):
    """Hook RG1 _pick, fix 08.12. (3) (owner): the rear cover of a street block by the city.4 street order (hoplites,
    spears, swords, pikes only when the gates have theirs), the nearest of the first class. None: RG1's own pick."""
    try:
        if not on(SG1_NEAR_ON) or not walled(tac):
            return None
        pool = [u for u in cands if fighter(tac, u)]
        pk = pikes_free(tac, st, getattr(tac, "siege_roles", None) or {})
        for k in STREET_ORDER:
            got = [u for u in pool if kind(tac, u) == k]
            if got and (k != "pike" or pk):
                return min(got, key=lambda u: (_d(_p(u), tuple(pt)), u["id"]))
        return None
    except Exception as e:  # noqa: BLE001
        _err(tac, "rear_pick", e)
        return None


def choke_face(tac, job):
    """Hook choke_group: the face point of a passage holder, along the street axis at the passage towards the enemy
    side (owner 08.12.: the holder stood at an angle, the old face was the centre of the enemy-side knot)."""
    old = tuple(job["face"])
    try:
        if not on(SG1_AXIS_ON) or not walled(tac):
            return old
        ax = _axis(tac, job)
        if ax is None:
            return old
        pt = tuple(job["pt"])
        return (pt[0] + ax[0] * SG1_FACE_M, pt[1] + ax[1] * SG1_FACE_M)
    except Exception as e:  # noqa: BLE001
        _err(tac, "choke_face", e)
        return old


def choke_rear(tac, u, job, inside_foes):
    """Hook choke_group: ground enemies behind the passage (the square side of the street axis) within SG1_REAR_M of
    the passage point: he turns and attacks them (owner 08.12.: enemies came down a tower behind the holder)."""
    try:
        if not on(SG1_NEAR_ON) or not walled(tac):
            return []
        pt = tuple(job["pt"])
        ax = _axis(tac, job) if on(SG1_AXIS_ON) else None
        if ax is None:
            fc = tuple(job["face"])
            L = _d(fc, pt)
            if L < 1.0:
                return []
            ax = ((fc[0] - pt[0]) / L, (fc[1] - pt[1]) / L)
        return [e for e in inside_foes if not TRIP.rt(e, "T01-074", "twai_citywall2.choke_rear") and not tac.foe_on_wall(e)
                and _d(_p(e), pt) < SG1_REAR_M and (e["x"] - pt[0]) * ax[0] + (e["z"] - pt[1]) * ax[1] < 0.0]
    except Exception as e:  # noqa: BLE001
        _err(tac, "choke_rear", e)
        return []


# ---------------------------------------------------------------- city.3 wall doors
def _directed(tac, uid, now):
    d = (getattr(tac, "directives", None) or {}).get(uid)
    return bool(d and len(d) > 1 and d[1] is not None and d[1] >= now)


def door_threats(tac, st, foes):
    """{door k: (door, nearest threat distance, eta)}: enemy foot on the wall or at a ladder (eta 0), or a tower or ladder
    dock (eta: seconds until its deck fills, None unknown) within SG1_DOOR_WALL_M of the door top. eta is the soonest."""
    c = tac.city
    pts = [(_p(e), 0.0) for e in foes if not TRIP.rt(e, "T01-075", "twai_citywall2.door_threats") and tac.foe_is_foot(e) and tac.foe_on_wall(e)]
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
    live = [e for e in foes if not TRIP.rt(e, "T01-078", "twai_citywall2.doors")]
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
    ground = [e for e in foes if not TRIP.rt(e, "T01-080", "twai_citywall2.doors") and tac.foe_in(e) and not tac.foe_on_wall(e)]
    for uid, j in sorted(hold.items()):
        u = by[uid]
        d = j["door"]
        spot = door_spot(tac, d)
        near = [e for e in ground if _d(_p(e), d["ground"]) < SG1_DOOR_FIGHT_M]
        if near:
            e = min(near, key=lambda f: _d(_p(f), _p(u)))
            g = {"name": "SG1 door %s" % uid, "units": [], "task": "attack", "target": e["id"], "run": True,
                 "on_target_lost": "halt"}
            g = SPR.fix(tac, st, u, g, spot, "wall door")   # SPR1: a spear holds at the door foot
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
        shr = SHR.trigger(tac, st, foes, why) if SHR.SHR1_ON else None   # SHR1: fewer units, ratio < 0.8, a block wavers
        if shr:
            return shr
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
        past = [e for e in foes if not TRIP.rt(e, "T01-083", "twai_citywall2.choke_falls") and tac.foe_is_foot(e) and tac.foe_in(e)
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
    return bool(on(SG1_CHOKE_ON) and (mem(tac)["square"] or (SHR.SHR1_ON and SHR.to_square(tac))))


def last_stand(tac, st, foes, groups, used):
    m, by, now = mem(tac), st["by_id"], st["tick"]
    if not (m["square"] and getattr(tac, "fb", None) is not None):
        return
    ground = [e for e in foes if not TRIP.rt(e, "T01-084", "twai_citywall2.last_stand") and tac.foe_in(e) and not tac.foe_on_wall(e)]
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
            if SHR.SHR1_ON:   # SHR1: the melee foot holds the street mouths of the square
                SHR.groups(tac, st, foes, groups_in, used)
    except Exception as e:  # noqa: BLE001
        _err(tac, "groups", e)
    return groups_in
