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
REAR1 flank (GT-ATT-1812, owner decision 18.12.: "attack the flank when it makes sense, otherwise go to the main army";
game test 20261218_151431: A1.17-A1.34 arrived 1200 m away beside him, "front", and walked 1.2 km to the line). A
"front" late arrival that has not joined the main army (twai_gather.apart) is a flank candidate. Every REAR1F_CHECK_S
(or when the candidates change) each part (GATHER1's clusters) is checked: the main armies are engaged (phase engage or
pursuit, or main foot within ENGAGE_DIST of his foot); the part's foot centre stands beside his foot spread (so its way
to his flank point, REAR1F_OUT_M outside his outermost foot unit on that side, never crosses his front); its slowest foot
reaches that point within REAR1F_ETA_S; its value (twai_strength.unit_value) is at least REAR1F_STRONG_K x the value of
his units that can turn on it (not fighting our line: his riders and his units within REAR1F_TURN_M of the point). All
four: "REAR1 flank: ... strike his flank from where they are (...)", the part gets the rear arrivals' roles and attack
groups (his units in melee with our line first; foot from the flank, riders into the rear). Else "REAR1 flank: ... go to
the main army (why)" (once per reason) and today's path. A running strike goes back to the main army only when no member
is in melee and the ratio falls under REAR1F_OUT_K (their roles are cleared, LATE1 gives the plan roles again). The
general keeps the general rules. GATHER1 skips flank units (skip()). Switch REAR1F_ON (False: today's path).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

REAR1_ON = True            # owner 17.11.: new switches on
REAR1_BEHIND_M = 50.0      # guessed, owner to tune: this far past his centre (from our main army) is behind his lines
REAR1_SIDE_M = 150.0       # guessed, owner to tune: beside his lateral spread this far still counts as behind him
REAR1_PER_TARGET = 2       # chosen: at most this many rear arrivals on one enemy, the rest take the next one
REAR1_KEEP_S = 10          # chosen: a target is kept at least this long (no retarget churn while the melee shifts)
REAR1_NEAR_M = 60.0        # chosen: a target this close is kept even when it no longer fights our line
LINE_ROLES = (None, "line1", "line2", "reserve")
REAR1_ROLE = "rear1"       # the foot role of a rear arrival: read by no group builder (REAR1 writes its groups)
REAR1A_ON = True           # REAR1 angle (owner 18.12.): an arrival at REAR1_ANGLE_DEG or more from his mean facing (seen
#                            from his centre) is behind him and attacks at once, at any distance; False = box rule only
REAR1_ANGLE_DEG = 100.0    # owner 18.12.: "about 100 degrees"
REAR1_FACE_R = 0.5         # coordinator 18.12.: his facing counts only with a resultant length of at least this
REAR1_FACE_MIN = 3         # chosen: his facing needs at least this many foot facings (one turned unit is no army facing)
REAR1_TURN_DEG = 45.0      # owner 18.12.: a group's class is checked again when his facing turned more than this ...
REAR1_TURN_S = 10          # owner 18.12.: ... and stayed turned at least this long (s)
REAR1_FLANK_DEG = 45.0     # guessed (owner 18.12. "about 45 to 100"): from this angle on a group is beside him (flank)
REAR1_GROUP_M = 150.0      # chosen (as GATHER1_CLUSTER_M): later arrivals this close to an arrived group join it
REAR1W_ON = True           # GT-ATT-1812b (coordinator decision 18.12. on the owner's proposal "a variance window by how
#                            important the part is for the force ratio"): the rear threshold by the group's share of the own
#                            army value (twai_strength); False = the fixed REAR1_ANGLE_DEG
REAR1_ANGLE_LO = 90.0      # coordinator 18.12.: a small part (share under REAR1_SHARE_LO) strikes alone from 90 deg on
REAR1_ANGLE_MID = 100.0    # coordinator 18.12.: a middle part (REAR1_SHARE_LO to REAR1_SHARE_HI, both ends) from 100 deg
REAR1_ANGLE_HI = 110.0     # coordinator 18.12.: a big part (share over REAR1_SHARE_HI) decides the battle: only from 110 deg
REAR1_SHARE_LO = 0.25      # coordinator 18.12.
REAR1_SHARE_HI = 0.5       # coordinator 18.12.
REAR1_ARB_ON = True        # GT-ATT-1812 (owner 18.12.): REAR1 groups ask twai_arbclaim (class shape) and write the claim
REAR1F_ON = True           # REAR1 flank (GT-ATT-1812, owner 18.12.: "attack the flank when it makes sense, otherwise go
#                            to the main army"): a far late part beside him strikes his flank; False = today's path
REAR1F_CHECK_S = 10        # chosen: the decision of a part is checked again this often (s)
REAR1F_ETA_S = 150.0       # guessed, owner to tune: his flank must be reachable in this long (before the fight is decided)
REAR1F_STRONG_K = 1.0      # guessed, owner to tune: part value / value of his units that can turn on it, at least this
REAR1F_OUT_K = 0.6         # guessed: a running flank strike goes back to the main army only below this (hysteresis)
REAR1F_TURN_M = 300.0      # guessed: his units not fighting our line within this of his flank point can turn on the part
REAR1F_OUT_M = 40.0        # chosen: the flank point lies this far outside his outermost foot unit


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
    return bool(s) and (s["kind"].get(uid) == "rear" or bool(REAR1F_ON and (s.get("flank") or {}).get(uid)))


from twai_unitq import xz_pos as _p


from twai_unitq import centre_of_units as _cent
from twai_unitq import facing_vec as _fv


def _ids(ids):
    import twai_gather as GTR
    return GTR._ids(ids)   # "A1.13-A1.16" for a run, else a comma list (GATHER1's formatter)


from twai_unitq import say_once as _say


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
    plain = _plain(tac)   # REAR1 angle and flank: plain field battles only (no village, fort, ambush, river, sea)
    if REAR1A_ON and plain:   # REAR1 angle (owner 18.12.): every own group by his facing, with hysteresis
        _angles(tac, st, s, own, foes or [])
    rear = [u for u in own if s["kind"].get(u["id"]) == "rear"]
    if REAR1F_ON and plain:   # REAR1 flank (GT-ATT-1812, owner 18.12.): a far part beside him strikes his flank
        rear += _flank(tac, st, s, own, foes or [])
    pin, hold = _pin(tac, st, s, own, foes or [], {u["id"] for u in rear}) if REAR1A_ON and plain else ([], [])
    rear += pin
    main = _main(tac, st, s, own, foes or [], used) if REAR1A_ON and plain else []
    if not rear and not main and not hold:
        return []
    _roles(tac, s, rear)
    if getattr(tac, "hopeless", False):
        _say(tac, s, "hopeless", "REAR1: battle lost, the rear arrivals go with the withdrawal")
        return []
    out = _hold(tac, st, s, hold, foes or [], used)
    return out + _attack(tac, st, s, rear + main, own, foes or [], used)


def _late(tac, uid):
    """LATE1's definition: a genuine late arrival had no role when it appeared (LATE1 gave it one this step or,
    with LATE1 off, it still has none). A unit with a plan role (shown late by the scene or the bridge) is no
    arrival and keeps its role and its jobs (EL3 backup and others)."""
    if (getattr(tac, "roles", None) or {}).get(uid) is None:
        return True
    lt = tac.__dict__.get("_late1") or {}
    return uid in (lt.get("said") or ()) and uid not in (lt.get("base") or ())


def _his_face(tac, foot):
    """REAR1 angle: (his mean facing as a unit vector, its bearing in degrees) from the circular mean of his main foot
    facings, or None when not meaningful (no facing read, resultant length under REAR1_FACE_R)."""
    vs = [v for v in (_fv(e.get("bearing")) for e in foot) if v is not None]
    if len(vs) < REAR1_FACE_MIN:
        return None
    mx, mz = sum(v[0] for v in vs) / len(vs), sum(v[1] for v in vs) / len(vs)
    r = math.hypot(mx, mz)
    if r < REAR1_FACE_R:
        return None
    return (mx / r, mz / r), math.degrees(math.atan2(mx, mz)) % 360.0


def _angle(face, ec, q):
    """Degrees between his mean facing and the direction from his centre ec to the point q (None: unknown)."""
    if face is None or ec is None:
        return None
    dx, dz = q[0] - ec[0], q[1] - ec[1]
    d = math.hypot(dx, dz)
    if d < 1.0:
        return None
    c = max(-1.0, min(1.0, (face[0][0] * dx + face[0][1] * dz) / d))
    return math.degrees(math.acos(c))


def _his(tac, foes):
    import twai_tactics as T
    import twai_twofront as TW
    his = [e for e in TW.main_foes(tac, foes) if not e.get("routing")]
    return [e for e in his if not T.is_cav(tac.db.role_of(e))] or his


def _classify(tac, s, new, own, foes):
    main = [u for u in own if u["id"] in s["base"] and not tac.is_general(u)] or \
        [u for u in own if u["id"] in s["base"]]
    foot = _his(tac, foes)
    mc, ec = _cent(main), _cent(foot)
    face = _his_face(tac, foot) if REAR1A_ON and foot and _plain(tac) else None
    D = math.hypot(ec[0] - mc[0], ec[1] - mc[1]) if mc and ec else 0.0
    if D < 1.0 and face is None:
        for u in new:
            s["kind"][u["id"]] = "front"
            s.setdefault("arr", set()).add(u["id"])   # REAR1 flank candidate
        _say(tac, s, "front:" + ",".join(u["id"] for u in new),
             "REAR1: %s arrived, no main army or enemy to measure: today's path" % _ids(u["id"] for u in new))
        return
    if D >= 1.0:
        ax = ((ec[0] - mc[0]) / D, (ec[1] - mc[1]) / D)
        pp = (-ax[1], ax[0])
        half = max(abs((e["x"] - ec[0]) * pp[0] + (e["z"] - ec[1]) * pp[1]) for e in foot)
    rear, front, past, byang = [], [], [], []
    deg, share = REAR1_ANGLE_DEG, None
    if face is not None and REAR1W_ON:   # GT-ATT-1812b: the group's share after these arrivals join it
        g0 = _near_grp(s, own, _cent(new))
        deg, share = rear_deg(tac, own, (g0["ids"] if g0 else set()) | {u["id"] for u in new})
    for u in new:
        box = False
        if D >= 1.0:
            dx, dz = u["x"] - mc[0], u["z"] - mc[1]
            along, side = dx * ax[0] + dz * ax[1], dx * pp[0] + dz * pp[1]
            box = along >= D + REAR1_BEHIND_M and abs(side) <= half + REAR1_SIDE_M
        ang = _angle(face, ec, _p(u))
        if box or (ang is not None and ang >= deg):
            s["kind"][u["id"]] = "rear"
            rear.append(u["id"])
            past.append((along - D) if box else 0.0)
            if not box:
                byang.append(u["id"])
        else:
            s["kind"][u["id"]] = "front"
            s.setdefault("arr", set()).add(u["id"])   # REAR1 flank: a genuine late arrival on our side (flank candidate)
            front.append(u["id"])
    if face is not None:   # REAR1 angle: the arrivals join an arrived group near them, else they are a new group
        c = _cent(new)
        a = _angle(face, ec, c)
        cls = "rear" if len(rear) >= len(front) else _cls(a, deg) if a is not None else "front"
        grp = s.setdefault("grp", {})
        g = _near_grp(s, own, c)
        if g is None:
            g = grp["arr:" + min(u["id"] for u in new)] = {"ids": set(), "cls": cls, "f0": face[1], "t": None,
                                                          "struck": False}
        g["ids"] |= {u["id"] for u in new}
        if a is not None:
            tac.log("REAR1 angle: %s %d deg -> %s%s" % (_ids(u["id"] for u in new), round(a), cls, _wtxt(deg, share)))
    if rear:
        c = _cent(u for u in new if u["id"] in rear)
        if byang and len(byang) == len(rear):
            tac.log("REAR1: %s arrived behind him by his facing at (%.0f, %.0f): they attack his rear at once" % (
                _ids(rear), c[0], c[1]))
        else:
            tac.log("REAR1: %s arrived behind his lines at (%.0f, %.0f), %.0f m past his centre: they attack his "
                    "rear at once" % (_ids(rear), c[0], c[1], sum(past) / len(past)))
    if front:
        tac.log("REAR1: %s arrived on our side of him: today's path" % _ids(front))


def _spear(tac, e):
    try:
        return bool(__import__("twai_pikepin")._spear(tac, e))
    except Exception:  # noqa
        return False


def _rider(tac, st, uid):
    u = (st.get("by_id") or {}).get(uid) or {}
    try:
        import twai_tactics as T
        return bool(T.is_cav(tac.db.role_of(u)) or u.get("kind") == "cav")
    except Exception:  # noqa
        return False


def _cls_of(tac, st, uid):
    """The writer of a REAR1 job for twai_arbclaim (GT-ATT-1812 fix): foot "REAR1" (OWNERS row "REAR1 ", class shape,
    as H2, PR2 side, F3), a rider "REAR1 rider" (row "REAR1 rider ", class role, the rank of the hammer riders'
    "Hammer" jobs), so the rider rules (F5 cycle, CH1, PIKE1, ESC1, CS1) still lead it (test_twai_kf1_replay R6)."""
    return "REAR1 rider %s" % uid if _rider(tac, st, uid) else "REAR1"


def _may(tac, st, uid):
    """GT-ATT-1812 (owner 18.12.: the best order wins, not the last writer): REAR1 asks twai_arbclaim with its own
    writer (_cls_of): exit, melee lock, emergency, directive, task and safety claims win over a REAR1 job."""
    if not REAR1_ARB_ON:
        return True
    try:
        return bool(__import__("twai_arbclaim").may_take(tac, uid, _cls_of(tac, st, uid), st.get("tick") or 0, log=True))
    except Exception:  # noqa
        return True


def _claim(tac, st, uid, why):
    if REAR1_ARB_ON:
        try:
            __import__("twai_arbclaim").write(tac, uid, _cls_of(tac, st, uid), why, st.get("tick") or 0)
        except Exception:  # noqa
            pass


def _plain(tac):
    """REAR1 angle and flank run only in a plain field battle (twai_localplan.plain_field: no village, settlement, fort,
    ambush, river crossing, siege or sea battle; an open sally counts as field)."""
    try:
        return bool(__import__("twai_localplan").plain_field(tac)[0])
    except Exception:  # noqa
        return False


def _cls(a, deg=None):
    """REAR1 angle class of an angle in degrees (owner 18.12.): rear, flank or front. deg: the rear threshold
    (GT-ATT-1812b rear_deg; None: the fixed REAR1_ANGLE_DEG). The flank threshold stays REAR1_FLANK_DEG."""
    return "rear" if a >= (REAR1_ANGLE_DEG if deg is None else deg) else "flank" if a >= REAR1_FLANK_DEG else "front"


def _near_grp(s, own, c):
    """REAR1 angle: the arrived group (not the start army) with a unit within REAR1_GROUP_M of the point c, or None."""
    byid = {u["id"]: u for u in own}
    return next((g for k, g in sorted((s.get("grp") or {}).items()) if k != "main" and any(
        x in byid and math.hypot(byid[x]["x"] - c[0], byid[x]["z"] - c[1]) <= REAR1_GROUP_M for x in g["ids"])), None)


def rear_deg(tac, own, ids):
    """GT-ATT-1812b (REAR1W): (rear threshold in degrees, share) of the group ids. share = its value / the value of all
    own land units (twai_strength.unit_value, not routing). Under REAR1_SHARE_LO: REAR1_ANGLE_LO; from REAR1_SHARE_LO to
    REAR1_SHARE_HI (both ends): REAR1_ANGLE_MID; over REAR1_SHARE_HI: REAR1_ANGLE_HI. A big part decides the battle, so
    it strikes alone only when it is clearly behind him. Switch off or no value: (REAR1_ANGLE_DEG, None). Never raises."""
    if not REAR1W_ON:
        return REAR1_ANGLE_DEG, None
    try:
        import twai_strength as STR
        live = [u for u in own if u.get("kind") != "ship" and not u.get("routing") and (u.get("men") or 0) > 0]
        tot = sum(STR.unit_value(tac, u) for u in live)
        part = sum(STR.unit_value(tac, u) for u in live if u["id"] in ids)
        if tot <= 0:
            return REAR1_ANGLE_DEG, None
        share = part / tot
        deg = REAR1_ANGLE_LO if share < REAR1_SHARE_LO else REAR1_ANGLE_HI if share > REAR1_SHARE_HI \
            else REAR1_ANGLE_MID
        return deg, share
    except Exception:  # noqa: BLE001
        return REAR1_ANGLE_DEG, None


def _wtxt(deg, share):
    """The REAR1W part of a "REAR1 angle:" log line (empty with the switch off)."""
    return "" if share is None else " (share %.2f, rear from %d deg)" % (share, round(deg))


def _angles(tac, st, s, own, foes):
    """REAR1 angle, every own group (the start army "main" and each arrived group): its class changes only when his
    mean facing (all his main foot, at least REAR1_FACE_MIN facings) turned more than REAR1_TURN_DEG from the facing of its last class and
    stayed turned REAR1_TURN_S. Arrived groups: rear -> unit kind "rear" (REAR1 attack); flank or front -> "front"
    (flank check, pin or today's path). Units in melee keep fighting. Logs "REAR1 angle: <group> <deg> -> <class>"."""
    now = st.get("tick") or 0
    grp = s.setdefault("grp", {})
    byid = {u["id"]: u for u in own}
    if "main" not in grp:
        grp["main"] = {"ids": set(s["base"]), "cls": "front", "f0": None, "t": None, "struck": False}
    foot = _his(tac, foes)
    face = _his_face(tac, foot) if foot else None   # all his main foot (a few turned reserves never flip a class)
    if face is None:
        return
    ec = _cent(foot)
    for gid, g in sorted(grp.items()):
        us = [byid[x] for x in g["ids"] if x in byid and not tac.is_general(byid[x])]
        if not us:
            continue
        if g["f0"] is None:
            g["f0"] = face[1]   # the first meaningful facing (the start army: the battle start, no class change then)
            continue
        if abs((face[1] - g["f0"] + 180.0) % 360.0 - 180.0) <= REAR1_TURN_DEG:
            g["t"] = None
            continue
        if g["t"] is None:
            g["t"] = now
        if now - g["t"] < REAR1_TURN_S:
            continue
        g["f0"], g["t"] = face[1], None
        a = _angle(face, ec, _cent(us))
        if a is None:
            continue
        deg, share = rear_deg(tac, own, g["ids"])   # GT-ATT-1812b: the rear threshold by the group's share
        new = _cls(a, deg)
        if new == g["cls"]:
            continue
        old, g["cls"] = g["cls"], new
        tac.log("REAR1 angle: %s %d deg -> %s (his facing turned, was %s)%s" % (
            "the start army" if gid == "main" else _ids(g["ids"]), round(a), new, old, _wtxt(deg, share)))
        if gid == "main":
            g["blk"] = None   # a new block attack may be given
            continue
        for u in us:
            uid = u["id"]
            if tac.contacts(u, foes):
                continue   # in melee: it keeps fighting
            if new == "rear":
                s["kind"][uid] = "rear"
                s.setdefault("arr", set()).discard(uid)
            elif s["kind"].get(uid) == "rear":
                s["kind"][uid] = "front"
                s.setdefault("arr", set()).add(uid)
                g["struck"] = True   # it attacked him: now it pins (or holds when weaker), it does not walk away


def _ratio(tac, us, foes):
    """Value of the units us / value of his units within REAR1F_TURN_M of their centre (twai_strength)."""
    import twai_strength as STR
    c = _cent(us)
    his = [e for e in foes if not e.get("routing") and math.hypot(e["x"] - c[0], e["z"] - c[1]) <= REAR1F_TURN_M]
    theirs = sum(STR.unit_value(tac, e) for e in his)
    return sum(STR.unit_value(tac, u) for u in us) / theirs if theirs > 0 else 99.0


def _pin(tac, st, s, own, foes, taken):
    """REAR1 angle: an arrived group that struck him and now faces his front (flank or front class, no flank strike)
    pins him (keeps attacking) when it is at least REAR1F_STRONG_K of his units near it (can it last alone until the
    rest comes), else it holds where it stands. Units in melee keep fighting. Returns (attack, hold)."""
    byid = {u["id"]: u for u in own}
    pin, hold = [], []
    for gid, g in sorted((s.get("grp") or {}).items()):
        if gid == "main" or not g.get("struck") or g["cls"] == "rear":
            continue
        us = [byid[x] for x in g["ids"] if x in byid and x not in taken and not tac.is_general(byid[x])
              and not byid[x].get("routing")]
        if not us:
            continue
        r = _ratio(tac, us, foes)
        strong = r >= REAR1F_STRONG_K
        _say(tac, s, "pin:%s:%s" % (gid, strong), "REAR1 angle: %s face his front: %s (ratio %.2f)" % (
            _ids(u["id"] for u in us), "they pin him" if strong else "too weak, they hold", r))
        for u in us:
            (pin if strong or tac.contacts(u, foes) else hold).append(u)
    return pin, hold


def _hold(tac, st, s, hold, foes, used):
    """REAR1 angle: a hold group where the unit stands, facing his nearest unit."""
    out = []
    for u in hold:
        uid = u["id"]
        if uid in used or not _may(tac, st, uid):
            continue
        e = min(foes, key=lambda f: math.hypot(f["x"] - u["x"], f["z"] - u["z"])) if foes else None
        face = [e["x"], e["z"]] if e else [u["x"], u["z"] + 300.0]
        out.append({"name": ("REAR1 rider hold %s" if _rider(tac, st, uid) else "REAR1 hold %s") % uid, "units": [uid], "task": "move", "to": [u["x"], u["z"]],
                    "shape": "free", "positions": [{"unit": uid, "x": u["x"], "z": u["z"]}], "face": face})
        used.add(uid)
        _claim(tac, st, uid, "REAR1 angle hold")
        tac.notes[uid] = "REAR1 angle: faces his front, too weak: holds"
    return out


def _main(tac, st, s, own, foes, used):
    """REAR1 angle: the start army is behind him (rear) or beside him (flank, when the flank conditions hold): the
    phalanx block gets one BA1 block attack, every other line, hammer and missile unit not in melee a REAR1 attack
    (targets that fight our other units first). Front: nothing (the engine pins and holds as before)."""
    g = (s.get("grp") or {}).get("main")
    if not g or g["cls"] == "front":
        return []
    import twai_pikewall as PW
    us = [u for u in own if u["id"] in g["ids"] and not tac.is_general(u) and not u.get("routing")]
    if not us:
        return []
    if g["cls"] == "flank":
        ok, why, _r = _flank_ok(tac, st, s, us, own, foes, beside=False)
        _say(tac, s, "mainfl:%s:%s" % (g["f0"], ok), "REAR1 angle: the start army is beside him: %s (%s)" % (
            "it strikes his flank" if ok else "it pins and holds as before", why))
        if not ok:
            return []
    blk = PW.block_ids(tac, st)
    if blk and g.get("blk") is None and _block_attack(tac, st, foes, blk):
        g["blk"] = st.get("tick") or 0
    roles = ("line1", "line2", "reserve", "hammer_left", "hammer_right", "missile")
    return [u for u in us if u["id"] not in blk and u["id"] not in used and (tac.roles or {}).get(u["id"]) in roles
            and tac.eff_role(u) != "artillery" and not tac.contacts(u, foes)]


def _block_attack(tac, st, foes, blk):
    """REAR1 angle: one BA1 block attack directive (as twai_defattack._block_attack) for the block member nearest to
    the enemy foot in front, chosen only among members that twai_arbclaim lets a directive take and whose safety does
    not fire (twai_blockattack._safety: rout, a live exit, emergency or safety claim of another writer than the wall,
    a rider at its flank); a member under such a claim keeps its job and gets no directive. The holder's claim is
    written (class directive, why "REAR1 angle block attack"). True when given. GT-ATT-1812 fix."""
    import twai_blockattack as BA
    import twai_defattack as DA
    if not BA.BA1_ON:
        return False
    dirs = getattr(tac, "directives", None)
    members = [u for u in tac.own(st) if u["id"] in blk]
    if not members or dirs is None or any(m["id"] in dirs for m in members):
        return False
    ahead = BA.front(tac, foes, members)
    now = st.get("tick") or 0
    ACL = __import__("twai_arbclaim")
    ok = [m for m in members if not REAR1_ARB_ON or (ACL.may_take(tac, m["id"], "directive", now, log=True)
                                                     and BA._safety(tac, st, foes, m, now) is None)]
    if not ahead or not ok:
        return False
    e = ahead[0]
    u = min(ok, key=lambda m: (math.hypot(m["x"] - e["x"], m["z"] - e["z"]), m["id"]))
    dirs[u["id"]] = ({"unit": u["id"], "action": "attack", "target": e["id"], "why": "REAR1 angle"},
                     now + DA.DA1_DIRECTIVE_S, now)
    if REAR1_ARB_ON:
        ACL.write(tac, u["id"], "directive", "REAR1 angle block attack", now)
    tac.log("REAR1 angle: the block attacks as one (BA1): %s on %s" % (u["id"], e["id"]))
    return True


def _grp_cls(s, ids):
    """REAR1 angle class of the arrived group holding most of ids (None: no group, the angle is unknown)."""
    best = None
    for gid, g in (s.get("grp") or {}).items():
        n = len(g["ids"] & set(ids))
        if gid != "main" and n and (best is None or n > best[0]):
            best = (n, g["cls"])
    return best[1] if best else None


def _flank(tac, st, s, own, foes):
    """REAR1 flank: the units of far late parts that strike his flank now (see the module text). Never raises out."""
    import twai_gather as GTR
    now = st.get("tick") or 0
    fl = s.setdefault("flank", {})
    arr = s.get("arr") or set()
    apart = GTR.apart(tac, st)
    pool = [u for u in own if u["id"] in arr and not u.get("routing") and (u["id"] in apart or fl.get(u["id"]))]
    for uid in [x for x in fl if x not in {u["id"] for u in pool}]:
        fl.pop(uid, None)   # dead, routing or no candidate any more
    key = tuple(sorted(u["id"] for u in pool))
    if pool and (now - s.get("fchk", -10 ** 9) >= REAR1F_CHECK_S or key != s.get("fkey")):
        s["fchk"], s["fkey"] = now, key
        for part in GTR._clusters(pool):
            ids = [u["id"] for u in part]
            if REAR1A_ON and _grp_cls(s, ids) == "front" and not any(fl.get(x) for x in ids):
                _say(tac, s, "ffront:%s" % min(ids), "REAR1 flank: %s face his front: they go to the main army" % _ids(ids))
                continue   # REAR1 angle: under REAR1_FLANK_DEG from his facing (he faces them): no flank strike
            on = any(fl.get(x) for x in ids)
            ok, why, r = _flank_ok(tac, st, s, part, own, foes)
            melee = any(tac.contacts(u, foes) for u in part)
            if not on and ok:
                for x in ids:
                    fl[x] = True
                tac.log("REAR1 flank: %s strike his flank from where they are (%s)" % (_ids(ids), why))
            elif on and not ok and not melee and r is not None and r < REAR1F_OUT_K:
                for x in ids:
                    fl.pop(x, None)
                    if (getattr(tac, "roles", None) or {}).get(x) in (REAR1_ROLE, "hammer_left", "hammer_right"):
                        tac.roles[x] = None   # LATE1 gives the default plan role again: to the main army
                tac.log("REAR1 flank: %s break off the flank strike and go to the main army (%s)" % (_ids(ids), why))
            elif not on:
                _say(tac, s, "fjoin:%s:%s" % (min(ids), why.split(" (")[0]),
                     "REAR1 flank: %s go to the main army (%s)" % (_ids(ids), why))
    return [u for u in pool if fl.get(u["id"])]


def _flank_ok(tac, st, s, part, own, foes, beside=True):
    """(ok, why, ratio): the four conditions of the owner rule 18.12. for one far late part; ratio None when not
    measured (a condition before it failed)."""
    import twai_gather as GTR
    import twai_strength as STR
    import twai_tactics as T
    import twai_twofront as TW
    gen = lambda u: tac.is_general(u)   # noqa: E731
    main = [u for u in own if u["id"] in s["base"] and not gen(u) and not T.is_cav(tac.db.role_of(u))]
    his = [e for e in TW.main_foes(tac, foes) if not e.get("routing") and tac.alive(e)]
    hf = [e for e in his if not T.is_cav(tac.db.role_of(e))]
    pf = [u for u in part if not gen(u) and not T.is_cav(tac.db.role_of(u))] or [u for u in part if not gen(u)]
    if not main or not hf or not pf:
        return False, "no main army foot, no enemy foot or no foot of the part", None
    eng = getattr(tac, "phase", None) in ("engage", "pursuit") or min(
        math.hypot(u["x"] - e["x"], u["z"] - e["z"]) for u in main for e in hf) <= T.ENGAGE_DIST
    if not eng:
        return False, "the main armies are not engaged yet", None
    mc, ec, pc = _cent(main), _cent(hf), _cent(pf)
    D = math.hypot(ec[0] - mc[0], ec[1] - mc[1]) or 1.0
    ax = ((ec[0] - mc[0]) / D, (ec[1] - mc[1]) / D)
    pp = (-ax[1], ax[0])
    lat = lambda q: (q[0] - ec[0]) * pp[0] + (q[1] - ec[1]) * pp[1]   # noqa: E731
    side = lat(pc)
    sg = 1.0 if side >= 0 else -1.0
    half = max(abs(lat(_p(e))) for e in hf)
    if beside and abs(side) <= half:
        return False, "the part stands in front of or behind his line, not beside it (its way crosses his front)", None
    end = max(hf, key=lambda e: sg * lat(_p(e)))
    F = (end["x"] + pp[0] * sg * REAR1F_OUT_M, end["z"] + pp[1] * sg * REAR1F_OUT_M)
    eta = max(math.hypot(u["x"] - F[0], u["z"] - F[1]) / max(GTR._pace(tac, u, False), 0.1) for u in pf)
    if eta > REAR1F_ETA_S:
        return False, "his flank %d s away (more than %d s)" % (eta, REAR1F_ETA_S), None
    line = [u for u in own if u not in part]
    turn = [e for e in his if not tac.contacts(e, line) and (
        T.is_cav(tac.db.role_of(e)) or math.hypot(e["x"] - F[0], e["z"] - F[1]) <= REAR1F_TURN_M)]
    mine = sum(STR.unit_value(tac, u) for u in part)
    theirs = sum(STR.unit_value(tac, e) for e in turn)
    r = mine / theirs if theirs > 0 else 99.0
    if r < REAR1F_STRONG_K:
        return False, "too weak alone: ratio %.2f against %d of his free units (at least %.1f)" % (
            r, len(turn), REAR1F_STRONG_K), r
    return True, "his flank at (%.0f, %.0f) in %d s, the lines are engaged, ratio %.2f against %d free units of his" % (
        F[0], F[1], eta, r, len(turn)), r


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
    live = [e for e in foes if not TRIP.rt(e, "T01-419", "twai_reararrive._attack") and tac.alive(e)]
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
    fl = {x for x, v in (s.get("flank") or {}).items() if v}   # REAR1 flank units (the rest arrived behind him)
    out = []
    for u in rear:
        uid = u["id"]
        if uid in used or u.get("routing") or not tac.alive(u) or tac.is_general(u):
            continue
        if REAR1_ARB_ON and not _may(tac, st, uid):
            continue   # GT-ATT-1812: a higher claim (exit, emergency, melee lock, directive, task, safety) keeps it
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
                tac.log(("REAR1 flank: %s hits %s in the flank (in melee with %s)" if uid in fl else
                         "REAR1: %s hits %s in the rear (in melee with %s)") % (
                    uid, t["id"], ", ".join(sorted(a["id"] for a in mates[t["id"]]))))
            else:
                tac.log("%s: %s attacks %s at once (none of his units in melee with our line)" % (
                    "REAR1 flank" if uid in fl else "REAR1", uid, t["id"]))
        ammo = u.get("ammo")
        if T.is_missile(r) and not (ammo is not None and ammo <= 0):
            g = tac.free_group(uid, t["id"], "shooter")
            g.pop("attack_from", None)   # shoot from where they stand, no flank run-up round him
        else:
            g = tac.free_group(uid, t["id"], "hammer")
            f = T.facing_vec(t.get("bearing"))
            behind = f is not None and (u["x"] - t["x"]) * f[0] + (u["z"] - t["z"]) * f[1] < 0
            if uid in fl and mates[t["id"]] and not behind and not T.is_cav(tac.db.role_of(u)):
                g["attack_from"] = "flank"   # REAR1 flank: foot from the side into a unit that fights our line
            elif REAR1_ARB_ON and T.is_cav(tac.db.role_of(u)) and not behind and _spear(tac, t):
                g["attack_from"] = "rear"   # GT-ATT-1812: a rider never charges a spear or pike front (rules_common)
            elif not (mates[t["id"]] and behind):
                g.pop("attack_from", None)   # no run round him: straight in
        g["name"] = ("REAR1 rider %s" if _rider(tac, st, uid) else "REAR1 flank %s" if uid in fl else "REAR1 %s") % uid
        out.append(g)
        used.add(uid)
        _claim(tac, st, uid, g["name"])
        tac.notes[uid] = "%s: attacks %s%s" % (
            "REAR1 flank: strikes his flank" if uid in fl else "arrived behind his lines", t["id"],
            " in the rear" if g.get("attack_from") == "rear" else " in the flank" if g.get("attack_from") == "flank" else "")
    return out
