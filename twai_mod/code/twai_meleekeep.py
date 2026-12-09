"""twai_meleekeep.py - MK1 (GT2, game test 20261129_172557, owner finding "a lot of chaos in both battles"): a foot unit
does not leave a melee it is not losing, and a kept unit stays kept for a few seconds.

Why: 38 DG1 leaves in the session, 27 of them with "lost 0 men in 4 s", 36 ended by a new order after 1 to 12 s (median
5 s): units walked out of a melee without a reason and were sent back in a few seconds later (A1.8 Line 2 slot, flank
job and GE4 escort, A1.10 flank spot). NR1 lets foot leave when it is relieved, much faster or a skirmisher by role.
Owner rules: a withdraw needs a real reason (losses or a bad ratio); a unit in a won or even melee stays; a decision is
not undone within seconds.

Rule (gate after NR1 in twai_general2.Commander.tick, switch MK1_ON):
- A foot unit (not the general, no rider, chariot or elephant: their charge cycles have own owner rules), not routing,
  not wavering (H1 level MK1_WAVER_LEVEL), in melee (NR1's test: an enemy in contact and an enemy within NR_CLOSE_M or
  own losses), whose order would take it out (NR1's leaving test; withdraw, rout, keep, release never), and that NR1's
  own exceptions do not cover (withdrawn, hands-off, PK1, PT1, EL4, LH1c units, the hopeless battle), that holds no
  exit, emergency or task claim (twai_arbclaim) and whose group is no exit, emergency or task group (twai_arbiter) and
  no H4 relief.
- The melee is won or even: the ratio of the unit against the enemies in contact (twai_gangpower, combined as CMD4
  does: 1 / sum(1 / ratio)) is at least MK1_RATIO, and it lost at most max(MK1_LOSS_MEN, the men his units in contact
  lost) in the last MK1_LOSS_S seconds.
- Then the order becomes an attack on the enemy in contact with the most men (as NR1). A kept unit stays kept for
  MK1_HOLD_S seconds while it is in melee, even when the ratio dips, unless it loses more than that or wavers.
Log once per melee episode: "MK1: A1.8 stays in the melee with E1.7 (not losing: 0 men in 6 s, ratio 1.40)".
Never raises (the orders unchanged). No import of twai_tactics.
ARB7a (twai_mayleave.ARB7A_ON, field only): MK1 is folded into may_leave, which the NR1 gate runs; then this gate
returns the orders unchanged. Sieges, NR1 off or ARB7A_ON False: the old MK1 path below.
"""
import sys

MK1_ON = True            # GT2: new switch on (owner 29.11.: build it, he turns it off if his game test shows a problem)
MK1_RATIO = 1.0          # chosen by us: even or better (owner: "a unit in a won or even melee stays")
MK1_LOSS_S = 6           # chosen by us: the loss window (DG1 looks at 4 s, NR1 at 10 s)
MK1_LOSS_MEN = 3         # chosen by us: up to this many own men lost in the window still counts as not losing
MK1_HOLD_S = 8           # chosen by us: a kept unit stays kept this long (no undo within seconds)
MK1_WAVER_LEVEL = 4      # H1 level "wavering": such a unit may leave (a real reason)
FREE_CLASSES = ("exit", "emergency", "task")   # claims or group classes (twai_arbiter) that may take a unit out
FREE_GROUPS = ("Relief",)                       # H4 relief: a tired unit handed over to a fresh one (a real reason)
RIDER_ROLES = ("shock_cav", "melee_cav", "missile_cav", "chariot", "elephant", "general")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _mem(tac, now):
    m = tac.__dict__.get("_mk1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_mk1"] = {"tick": None, "kept": {}, "said": set()}
    m["tick"] = now
    return m


def _skip(tac, st, now):
    """NR1's own exception sets (twai_noretreat.gate)."""
    out = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    out |= set(getattr(tac, "pk1_free", None) or ())
    for name, args in (("twai_plantask", (tac, st)), ("twai_elchain", (tac, now)), ("twai_lineintact", (tac, st, now)),
                       ("twai_alone", (tac, st, now))):   # ALN1: a lone block member back to its block
        try:
            out |= set(_mod(name).nr_free(*args) or ())
        except Exception:  # noqa: BLE001
            pass
    return out


def _claim(tac, uid, now):
    try:
        return (_mod("twai_arbclaim").claim_of(tac, uid, now) or {}).get("cls")
    except Exception:  # noqa: BLE001
        return None


def _foot(tac, u):
    if u.get("kind") == "cav":
        return False
    try:
        if tac.is_general(u):
            return False
        return tac.db.role_of(u) not in RIDER_ROLES
    except Exception:  # noqa: BLE001
        return False


def value(tac, u, near):
    """The unit's ratio against the enemies in contact (1 / sum(1 / gangpower ratio))."""
    GP = _mod("twai_gangpower")
    s = 0.0
    for e in near:
        try:
            r = float(GP.ratio(tac, u, e))
        except Exception:  # noqa: BLE001
            r = max(1, u.get("men") or 0) / float(max(1, e.get("men") or 0))
        s += 1.0 / max(1e-3, r)
    return 1.0 / s if s > 0 else float("inf")


def _lost(tac, uid, now):
    try:
        return int(tac.losses(uid, now, MK1_LOSS_S))
    except Exception:  # noqa: BLE001
        return 0


def gate(tac, ex, st, orders):
    """MK1 hook after NR1 (twai_general2.Commander.tick): the orders with every reasonless melee leave replaced."""
    if not MK1_ON or not orders:
        return orders
    try:
        if _mod("twai_mayleave").folded(tac, st):   # ARB7a: may_leave judged this tick in the NR1 gate
            return orders
        return _gate(tac, ex, st, orders)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_mk1_err"):
                tac.__dict__["_mk1_err"] = True
                tac.log("MK1 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return orders


def _gate(tac, ex, st, orders):
    if getattr(tac, "hopeless", False):
        return orders
    NR = _mod("twai_noretreat")
    now = int(st.get("tick") or 0)
    m = _mem(tac, now)
    VI = _mod("twai_enemyview")
    foes = [e for e in VI.vis_units(tac, st) if e.get("side") == "E" and e.get("kind") != "ship"
            and (e.get("men") or 0) > 0 and not e.get("routing")]
    skip = _skip(tac, st, now)
    h1 = getattr(tac, "h1", None)
    gname = {x: str(g.get("name") or "") for g in getattr(ex, "groups", None) or () for x in g.get("units") or ()}
    ARB = _mod("twai_arbiter")
    out = dict(orders)
    for u in st.get("units") or ():
        uid = u["id"]
        if u.get("side") != "A" or u.get("kind") == "ship" or u.get("routing") or not (u.get("men") or 0) > 0:
            continue
        o = orders.get(uid)
        near = NR.touching(u, foes)
        if not near or not NR.fighting(tac, u, now, near):
            m["kept"].pop(uid, None)
            m["said"] = {s for s in m["said"] if s[0] != uid}
            continue
        if not o or o[0] in NR.NEVER or uid in skip or not _foot(tac, u) or not NR.leaving(o, u, {e["id"] for e in near}):
            continue
        gn = gname.get(uid, "")
        if (h1 is not None and (h1.level(uid) or 0) >= MK1_WAVER_LEVEL) or _claim(tac, uid, now) in FREE_CLASSES                 or ARB.owner_of(gn)[1] in FREE_CLASSES or gn.startswith(FREE_GROUPS):
            m["kept"].pop(uid, None)
            continue
        mine = _lost(tac, uid, now)
        his = sum(_lost(tac, e["id"], now) for e in near)
        if mine > max(MK1_LOSS_MEN, his):
            m["kept"].pop(uid, None)
            continue
        held = now - m["kept"].get(uid, -10 ** 9) < MK1_HOLD_S
        r = value(tac, u, near)
        if r < MK1_RATIO and not held:
            continue
        if not held:
            m["kept"][uid] = now
        t = max(near, key=lambda e: (e.get("men") or 0, e["id"]))
        out[uid] = ("attack", t["id"], "melee")
        why = "not losing: %d men in %d s, ratio %.2f%s" % (mine, MK1_LOSS_S, r, ", held" if held else "")
        try:
            ex.status[uid] = "stays in melee with %s (MK1)" % t["id"]
            tac.notes[uid] = "MK1: stays in melee with %s (%s); %s" % (t["id"], why, tac.notes.get(uid) or "-")
        except Exception:  # noqa: BLE001
            pass
        if (uid, t["id"]) not in m["said"]:
            m["said"].add((uid, t["id"]))
            tac.log("MK1: %s stays in the melee with %s (%s)" % (uid, t["id"], why))
    return out
