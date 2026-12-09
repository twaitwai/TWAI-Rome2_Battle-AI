"""twai_reararrive.py - REAR1: own reinforcements arriving behind his lines attack his rear at once (04.12.2026).

Why: owner rule 02.12. (STAND section 3, ARCHITECTURE_TARGET section 11): own reinforcements or an allied wing that
arrive BEHIND his lines (his army between them and our main army) must attack at once into his rear. Before REAR1
nothing did that: LATE1 gave them a line role (a slot in our line, so they walked through or round him) and GATHER1
refused or sent them to a meeting point. In the target architecture this is a strategy-level rule of the arriving
army (or wing): it decides the job of the arrived units; the orders are the existing attack orders (no new kind).

1. Classify (once per unit, by the point where it was first seen): the start army = own land ids of the deployment and
   the first battle tick (as LATE1 and GATHER1, own copy). A later own unit is "rear" when, on the axis from our main
   army's centre to his visible main body's foot centre (TW.main_foes), it stands at least REAR1_BEHIND_M past his
   centre and within his lateral spread plus REAR1_SIDE_M. Else "front": today's path (LATE1 role, GATHER1),
   unchanged. No enemy seen at arrival: "front".
2. Role: a rear unit never holds a line role (line1, line2, reserve) or no role, checked every tick, so a later plan
   cannot put it back into a line slot. A rider gets hammer_left or hammer_right (the side of our line it stands on,
   the default plan role of riders); foot gets REAR1_ROLE "rear1", a role no other module reads (a foot hammer would
   be counted and moved as a rider by CMD1, CMD2, F3, PK1 and others). A role-less missile unit gets "missile".
   Missiles, artillery and the general keep their role.
3. Attack (Tactician.step hook right after LT.roles, field step only, after both siege returns): each rear unit not
   used yet (directives first), alive, not routing, not the general, not artillery, gets an attack group. Target:
   his units in melee with our line first (rear hits), at most REAR1_PER_TARGET rear units per enemy, nearest first,
   else his nearest unit. Melee units: Tactician.free_group "hammer" (attack_from rear, run, on_target_lost nearest)
   when the target is in melee with our line and the unit stands behind its facing; else a straight attack (no run
   round him). Missiles with ammunition: free_group "shooter" without its flank run-up (they shoot from where they are).
   The target is kept while it lives; a target that no longer fights our line is dropped for one that does, but
   only after REAR1_KEEP_S and while it is farther than REAR1_NEAR_M (no retarget churn while the melee shifts).
4. While the battle is lost (tac.hopeless) no group is written: the withdrawal takes them.
twai_gather (GATHER1) skips rear units (skip()). State tac._rear1. Log prefix "REAR1:". Never raises.
Switch REAR1_ON (False: no state, no log, today's roles and orders).
"""
import math

REAR1_ON = True            # owner 17.11.: new switches on
REAR1_BEHIND_M = 50.0      # guessed, owner to tune: this far past his centre (from our main army) is behind his lines
REAR1_SIDE_M = 150.0       # guessed, owner to tune: beside his lateral spread this far still counts as behind him
REAR1_PER_TARGET = 2       # chosen: at most this many rear arrivals on one enemy, the rest take the next one
REAR1_KEEP_S = 10          # chosen: a target is kept at least this long (no retarget churn while the melee shifts)
REAR1_NEAR_M = 60.0        # chosen: a target this close is kept even when it no longer fights our line
LINE_ROLES = (None, "line1", "line2", "reserve")
REAR1_ROLE = "rear1"       # the foot role of a rear arrival: read by no group builder (REAR1 writes its groups)


def state(tac):
    s = tac.__dict__.get("_rear1")
    if s is None:
        s = tac._rear1 = {"base": set(), "init": False, "kind": {}, "tgt": {}, "said": set()}
    return s


def skip(tac, uid):
    """GATHER1 skip check: True for an own unit that arrived behind his lines (it attacks, it does not gather)."""
    if not REAR1_ON:
        return False
    s = tac.__dict__.get("_rear1")
    return bool(s) and s["kind"].get(uid) == "rear"


def _p(u):
    return (u["x"], u["z"])


def _cent(us):
    us = list(us)
    if not us:
        return None
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


def _ids(ids):
    import twai_gather as GTR
    return GTR._ids(ids)   # "A1.13-A1.16" for a run, else a comma list (GATHER1's formatter)


def _say(tac, s, key, text):
    if key not in s["said"]:
        s["said"].add(key)
        tac.log(text)


def groups(tac, st, foes, used):
    """Tactician.step hook after LT.roles: classify new arrivals, no line role for rear ones, their attack groups."""
    if not REAR1_ON:
        return []
    try:
        return _groups(tac, st, foes, used)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("REAR1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return []


def _groups(tac, st, foes, used):
    s = state(tac)
    own_all = [u for u in st.get("units") or [] if u.get("side") == "A" and u.get("kind") != "ship"]
    if st.get("phase") == "deploy" or getattr(tac, "phase", None) in (None, "deploy"):
        s["base"] |= {u["id"] for u in own_all}
        return []
    if not s["init"]:
        s["init"] = True
        s["base"] |= {u["id"] for u in own_all}
        return []
    own = tac.own(st)
    new = [u for u in own if u["id"] not in s["base"] and u["id"] not in s["kind"]]
    for u in [u for u in new if not _late(tac, u["id"])]:   # fix 04.12.: a planned unit is no late arrival
        s["kind"][u["id"]] = "front"
        new.remove(u)
    if new:
        _classify(tac, s, new, own, foes or [])
    rear = [u for u in own if s["kind"].get(u["id"]) == "rear"]
    if not rear:
        return []
    _roles(tac, s, rear)
    if getattr(tac, "hopeless", False):
        _say(tac, s, "hopeless", "REAR1: battle lost, the rear arrivals go with the withdrawal")
        return []
    return _attack(tac, st, s, rear, own, foes or [], used)


def _late(tac, uid):
    """LATE1's definition: a genuine late arrival had no role when it appeared (LATE1 gave it one this step or,
    with LATE1 off, it still has none). A unit with a plan role (shown late by the scene or the bridge) is no
    arrival and keeps its role and its jobs (EL3 backup and others)."""
    if (getattr(tac, "roles", None) or {}).get(uid) is None:
        return True
    lt = tac.__dict__.get("_late1") or {}
    return uid in (lt.get("said") or ()) and uid not in (lt.get("base") or ())


def _classify(tac, s, new, own, foes):
    import twai_tactics as T
    import twai_twofront as TW
    main = [u for u in own if u["id"] in s["base"] and not tac.is_general(u)] or \
        [u for u in own if u["id"] in s["base"]]
    his = [e for e in TW.main_foes(tac, foes) if not e.get("routing")]
    foot = [e for e in his if not T.is_cav(tac.db.role_of(e))] or his
    mc, ec = _cent(main), _cent(foot)
    D = math.hypot(ec[0] - mc[0], ec[1] - mc[1]) if mc and ec else 0.0
    if D < 1.0:
        for u in new:
            s["kind"][u["id"]] = "front"
        _say(tac, s, "front:" + ",".join(u["id"] for u in new),
             "REAR1: %s arrived, no main army or enemy to measure: today's path" % _ids(u["id"] for u in new))
        return
    ax = ((ec[0] - mc[0]) / D, (ec[1] - mc[1]) / D)
    pp = (-ax[1], ax[0])
    half = max(abs((e["x"] - ec[0]) * pp[0] + (e["z"] - ec[1]) * pp[1]) for e in foot)
    rear, front, past = [], [], []
    for u in new:
        dx, dz = u["x"] - mc[0], u["z"] - mc[1]
        along, side = dx * ax[0] + dz * ax[1], dx * pp[0] + dz * pp[1]
        if along >= D + REAR1_BEHIND_M and abs(side) <= half + REAR1_SIDE_M:
            s["kind"][u["id"]] = "rear"
            rear.append(u["id"])
            past.append(along - D)
        else:
            s["kind"][u["id"]] = "front"
            front.append(u["id"])
    if rear:
        c = _cent(u for u in new if u["id"] in rear)
        tac.log("REAR1: %s arrived behind his lines at (%.0f, %.0f), %.0f m past his centre: they attack his rear "
                "at once" % (_ids(rear), c[0], c[1], sum(past) / len(past)))
    if front:
        tac.log("REAR1: %s arrived on our side of him: today's path" % _ids(front))


def _roles(tac, s, rear):
    import twai_tactics as T
    if not isinstance(getattr(tac, "roles", None), dict):
        return
    fwd, lat = tac.axes()
    ref = tac.anchor or (0.0, 0.0)
    for u in rear:
        uid, old = u["id"], tac.roles.get(u["id"])
        if tac.is_general(u) or old not in LINE_ROLES:
            continue
        r = tac.eff_role(u)
        if old is None and T.is_missile(r) and not T.is_cav(r):
            new = "missile"
        elif T.is_cav(tac.db.role_of(u)) or u.get("kind") == "cav":
            right = (u["x"] - ref[0]) * lat[0] + (u["z"] - ref[1]) * lat[1] >= 0
            new = "hammer_right" if right else "hammer_left"
        else:
            new = REAR1_ROLE
        tac.roles[uid] = new
        _say(tac, s, "role:%s:%s" % (uid, old), "REAR1: %s gets %s (was %s): no line slot behind his lines" % (
            uid, new, old or "no role"))


def _attack(tac, st, s, rear, own, foes, used):
    import twai_tactics as T
    rear_ids = {u["id"] for u in rear}
    line = [a for a in own if a["id"] not in rear_ids]
    live = [e for e in foes if not e.get("routing") and tac.alive(e)]
    if not live:
        return []
    by = {e["id"]: e for e in live}
    mates = {e["id"]: tac.contacts(e, line) for e in live}
    bound = [e for e in live if mates[e["id"]]]
    taken = {}
    for uid, (eid, _t) in s["tgt"].items():
        if uid in rear_ids:
            taken[eid] = taken.get(eid, 0) + 1
    now = st.get("tick") or 0
    out = []
    for u in rear:
        uid = u["id"]
        if uid in used or u.get("routing") or not tac.alive(u) or tac.is_general(u):
            continue
        r = tac.eff_role(u)
        if r == "artillery":
            continue
        job = s["tgt"].get(uid)
        t = by.get(job[0]) if job else None
        if t is not None and not mates[t["id"]] and bound and now - job[1] >= REAR1_KEEP_S                 and math.hypot(t["x"] - u["x"], t["z"] - u["z"]) > REAR1_NEAR_M:
            t = None   # a free target while his units fight our line: the rear hit comes first (not when close)
        if t is None:
            if job:
                taken[job[0]] = max(0, taken.get(job[0], 1) - 1)
                s["tgt"].pop(uid, None)
            pool = [e for e in bound if taken.get(e["id"], 0) < REAR1_PER_TARGET] or bound or live
            t = min(pool, key=lambda e: math.hypot(e["x"] - u["x"], e["z"] - u["z"]))
            s["tgt"][uid] = (t["id"], now)
            taken[t["id"]] = taken.get(t["id"], 0) + 1
            if mates[t["id"]]:
                tac.log("REAR1: %s hits %s in the rear (in melee with %s)" % (
                    uid, t["id"], ", ".join(sorted(a["id"] for a in mates[t["id"]]))))
            else:
                tac.log("REAR1: %s attacks %s at once (none of his units in melee with our line)" % (uid, t["id"]))
        ammo = u.get("ammo")
        if T.is_missile(r) and not (ammo is not None and ammo <= 0):
            g = tac.free_group(uid, t["id"], "shooter")
            g.pop("attack_from", None)   # shoot from where they stand, no flank run-up round him
        else:
            g = tac.free_group(uid, t["id"], "hammer")
            f = T.facing_vec(t.get("bearing"))
            behind = f is not None and (u["x"] - t["x"]) * f[0] + (u["z"] - t["z"]) * f[1] < 0
            if not (mates[t["id"]] and behind):
                g.pop("attack_from", None)   # no run round him: straight in
        g["name"] = "REAR1 %s" % uid
        out.append(g)
        used.add(uid)
        tac.notes[uid] = "arrived behind his lines: attacks %s%s" % (
            t["id"], " in the rear" if g.get("attack_from") == "rear" else "")
    return out
