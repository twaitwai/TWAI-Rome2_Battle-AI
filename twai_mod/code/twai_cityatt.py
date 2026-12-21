"""twai_cityatt.py - SG1 city.11 (owner 20.11., twai_dev/docs/karte/battle_city.md): the AI attacker of a walled city
that lost all its siege equipment while no gate is open withdraws, unless it has an overwhelming advantage in men and
stats combined; then it burns a gate (expensive). Part of the package SG1 (switches in twai_citywall2.py).

Equipment lost: the army had siege equipment (a tower, ram, engine or ladder guess of twai_siege.SiegeAttack.kinds,
or a known vehicle), and now no assault job, no docked tower, no take-over of a vehicle, no known tower or ram vehicle
in the state and no living unit with an equipment guess that did not turn out empty (no_equip) is left; no gate is
open and no own unit is on the wall or inside. This must hold SG1_ATT_WAIT_S (the vehicle list flickers).
Then once: own power (tac.power: cost times men share, as F1) against the defender's. At least SG1_ATT_RATIO times:
burn the nearest gate that is not open (the twai_siege burn job, ATT_BURN_UNITS units, missile foot and cheap shielded
foot first; burn_step carries it on and ends it); after a burn that ended without an open gate the next decision
comes again. Less: every own unit withdraws (Tactician.wd_group, WF1 forced withdraw; needs the bridge cap withdraw,
without it nothing changes). An army that never had equipment is not touched (today's behaviour).
Hook: twai_siege.SiegeAttack.step after the sally fights (step returns True: the army withdraws, step returns early).
Logs start with "SG1: ". Never raises. No import of twai_tactics."""
import math
import sys

import twai_citywall2 as CW

SG1_ATT_RATIO = 2.0   # owner city.11: burn a gate only with this many times the defender's power (may be tuned)
SG1_ATT_WAIT_S = 20   # TWAI guess: the equipment must be gone this long before the decision
EQUIP = ("tower", "ram", "engine", "ladder")


from twai_unitq import module_of as _sg


from twai_unitq import dist_pt as _d


def mem(sa):
    m = getattr(sa, "_sg1", None)
    if m is None:
        m = sa._sg1 = {"had": False, "since": None, "withdraw": False, "said": None}
    return m


def _say(sa, text):
    m = mem(sa)
    if m["said"] != text:
        m["said"] = text
        sa.tac.log(CW.LBL + text)


def equipment_left(sa, st):
    """True while the attacker still has siege equipment (or a job, a docked tower, a take-over running)."""
    if sa.jobs or sa.docked or sa.reocc:
        return True
    veh = st.get("vehicles") or {}
    if any(k in ("tower", "ram", "engine") and i in veh for i, k in sa.veh_kind.items()):
        return True
    alive = {u["id"] for u in sa.tac.own(st) if (u.get("men") or 0) > 0}
    return any(uid in alive and uid not in sa.no_equip for uid, k in sa.kinds.items() if k in EQUIP + ("unknown",))


def power_ratio(tac, st):
    """(own power, defender power) of the land units that are alive and not routing."""
    def live(u):
        return u.get("kind") != "ship" and (u.get("men") or 0) > 0 and not u.get("routing")
    own = sum(tac.power(u) for u in tac.own(st) if live(u))
    foe = sum(tac.power(e) for e in st["units"] if (e.get("side") or e["id"][:1]) == "E" and live(e))
    return own, foe


def lost_state(sa, st):
    """Why the attacker is without equipment and without a way in, or None."""
    tac, c = sa.tac, sa.tac.city
    m = mem(sa)
    if any(k in EQUIP for k in sa.kinds.values()) or any(k != "gallery" for k in sa.veh_kind.values()):
        m["had"] = True
    if not m["had"] or sa.phase not in ("assault", "breach") or sa.open_gates or sa.burn is not None:
        return None
    if sa.on_wall(st) or any(c.is_inside(u["x"], u["z"]) is True for u in tac.own(st) if u.get("kind") != "ship"):
        return None
    if equipment_left(sa, st):
        return None
    return "all siege equipment lost, no gate open, nobody on the wall or inside"


def burn(sa, st, free, why, own_p, foe_p):
    """city.11: the burn job of twai_siege on the nearest gate that is not open. True when it started."""
    tac, c, S = sa.tac, sa.tac.city, _sg(sa)
    stage = (sa.sector or {}).get("stage") or c.plaza
    gates = [g for g in c.gates if g.get("k") is not None and not sa.gate_open(st, g)]
    if not gates:
        return False
    fresh = [g for g in gates if g["name"] not in sa.burn_done] or gates
    g = min(fresh, key=lambda q: _d(q["pos"], stage))
    pool = [u for u in free if u["id"] not in sa.jobs and u["id"] not in sa.follow and u["id"] not in sa.reocc
            and u.get("kind") in ("inf", "ranged") and not tac.is_general(u)]
    if not pool:
        return False

    def rank(u):
        d = tac.db.get(u["type"]) or {}
        return (0 if u.get("kind") == "ranged" else 1 if (d.get("shield_def") or 0) > 0 else 2, d.get("cost") or 9999,
                _d((u["x"], u["z"]), g["pos"]))
    pick = sorted(pool, key=rank)[:S.ATT_BURN_UNITS]
    sa.burn_done.add(g["name"])
    sa.burn = {"gate": g["name"], "k": g["k"], "pos": tuple(g["pos"]), "units": [u["id"] for u in pick],
               "since": st["tick"]}
    tac.log(CW.LBL + "%s: power %.0f against %.0f (%.1f times, at least %.1f): %s burn %s (city.11)" % (
        why, own_p, foe_p, own_p / max(foe_p, 1.0), SG1_ATT_RATIO, ", ".join(u["id"] for u in pick), g["name"]))
    return True


def step(sa, st, free, foes, add):
    """Hook SiegeAttack.step: True while the army withdraws (its groups are added)."""
    try:
        if not CW.on(CW.SG1_ATT_ON):
            return False
        tac, now, m = sa.tac, st["tick"], mem(sa)
        if m["withdraw"]:
            return withdraw(sa, st, free, foes, add, m["withdraw"])
        pk = __import__("twai_siegecav").rh_pack(sa, st, free, foes, add)   # SCV1 fix 21.12.: riders only, pack too weak
        if pk:
            if not tac.cap("withdraw"):
                _say(sa, "%s: would withdraw, but the bridge has no withdraw (cap): waits as before" % pk)
                return False
            m["withdraw"] = pk
            tac.log(CW.LBL + "%s: the army withdraws (SCV1 rider pack)" % pk)
            return withdraw(sa, st, free, foes, add, pk)
        why = lost_state(sa, st)
        if why is None:
            m["since"] = None
            return False
        if m["since"] is None:
            m["since"] = now
            _say(sa, "%s: decision in %d s (city.11)" % (why, SG1_ATT_WAIT_S))
        if now - m["since"] < SG1_ATT_WAIT_S:
            return False
        own_p, foe_p = power_ratio(tac, st)
        if foe_p > 0 and own_p >= SG1_ATT_RATIO * foe_p:
            if burn(sa, st, free, why, own_p, foe_p):
                m["since"] = None
            return False
        if not tac.cap("withdraw"):
            _say(sa, "%s, power %.0f against %.0f: would withdraw, but the bridge has no withdraw (cap): waits as "
                 "before" % (why, own_p, foe_p))
            return False
        m["withdraw"] = "%s, power %.0f against %.0f (less than %.1f times)" % (why, own_p, foe_p, SG1_ATT_RATIO)
        tac.log(CW.LBL + "%s: the army withdraws (city.11)" % m["withdraw"])
        ask = getattr(tac, "ask", None)
        if callable(ask):
            ask("Siege attack: all siege equipment lost and no gate open, the army withdraws")
        return withdraw(sa, st, free, foes, add, m["withdraw"])
    except Exception as e:  # noqa: BLE001
        CW._err(sa.tac, "cityatt.step", e)
        return False


def withdraw(sa, st, free, foes, add, why):
    tac = sa.tac
    RWS = __import__("twai_rwsiege")   # RW1g (owner 21.12.): the whole army withdraws, the general only from outside the walls, off every point
    for u in free:
        if u.get("kind") == "ship":
            continue
        if RWS.gen_stays(tac, st, u, True, force=True):
            continue
        tac.withdrawn.add(u["id"])
        add(tac.wd_group(st, u, foes, "SCV1 rider pack: too weak for the gate" if why.startswith("rider army") else
                         "SG1 city.11: siege equipment lost"), "withdraws (SG1 city.11: %s)" % why)
    return True
