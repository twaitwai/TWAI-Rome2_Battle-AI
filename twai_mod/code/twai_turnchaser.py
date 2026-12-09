"""twai_turnchaser.py - TP1 (owner 23.11., after game test 20261123_014110): a unit about to be caught from behind turns
and attacks the pursuer.

Owner rule B: "Units that are being caught did not turn round in time and attack the pursuer. As soon as a unit that is
about to be caught and hit in the back is only 20 m from the pursuer, it gets the attack on the pursuer. If it is
faster, it keeps running."

One hook in twai_general2.Commander.tick right after the NR1 gate, before RP1 (RP1 then repeats the attack in melee):
- Who: own foot (kind "inf") that is no free role of NR1 (cavalry, a mounted general, skirmishers and missile foot
  may leave a melee and are left to their own rules, as in NR1b's chase guard), not withdrawn, hands-off, PK1 pull
  back or PT1 tasked (NR1's skip set), not in the hopeless battle, whose order this tick moves it (move, halt, zone,
  defend: fall back, slot, march, disengage, NR1b's hold) and that is not in melee with another enemy (no other
  enemy within NR.NR_CLOSE_M, no losses in NR.NR_LOSS_S s while another enemy is in contact).
- Pursuer: a living, not routing enemy on the same level (NR._alt_ok), no missile or artillery role (NR.CHASE_SKIP),
  centre to centre within TP1_TURN_M (as NR1 / NR1b measure: unit centres), in the rear half (more than TP1_REAR_DEG
  off the march direction when the order leads more than NR.NR_LEAVE_M away, else off the facing), closing in steadily
  (NR.closing: at least 4 m nearer than 5 s ago, no history: not closing) and faster (json speed_run above the own
  speed_run, NR.speed; an unknown speed: no turn). A unit as fast or faster keeps running (no order change).
- Then: ("attack", nearest pursuer, "melee"). The attack is latched while the pursuer is alive, not routing and within
  T.CONTACT (no flip back to the march when its closing reading lapses in the melee), unless a withdraw, rout, keep,
  release or another attack comes. A pursuer already within 8 m (fast speed, several ticks per step) still counts.
- NR1b's chase guard (holds and faces at NR.NR_CHASE_M, 30 m since NR1c) and FA1 (tactician side, a halt facing the
  threat) come first; inside TP1_TURN_M this attack replaces their halt.
TP1b (switch TP1B_ON, orchestrator 23.11. after A1.10 went 132 -> 54 men): missile foot too (role missile_inf or
javelin_inf, kind inf or ranged), it cannot outrun cavalry anyway; it also turns from a shooting order (an attack that is
not melee, on any enemy: its facing is the front). Missile cavalry stays out. TP1B_ON False: TP1 exactly as before.
LAD2 (twai_ladrules, switch LAD2_ON, only while the twai_ladder post stage runs): no PK1/PK4 pull back or PT1 task
exemption (F), a WS1b brace attack counts as holding (G), a TP1b turn holds up to 30 m (H).
Log "TP1: <unit> caught by <E> (<d> m, <E> faster): attacks it" once per latch. Never raises: on an error it logs
once and returns the orders unchanged. Switch TP1_ON (False: the orders untouched).
"""
import twai_noretreat as NR
import twai_plantask as PTX
import twai_tactics as T
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_ladrules as LR   # LAD2: owner ladder rules F, G, H (switch LR.LAD2_ON, only while twai_ladder runs)

TP1_ON = True
TP1B_ON = True            # TP1b (23.11.): missile foot (MISSILE_FOOT roles) turns on a faster pursuer too
MISSILE_FOOT = ("missile_inf", "javelin_inf")
TP1_TURN_M = 20.0         # owner: the caught unit turns on the pursuer at this gap (unit centres)
TP1_REAR_DEG = 90.0       # rear half: more than this off the march direction (or the facing when standing)
MOVES = ("move", "halt", "zone", "defend")


def _mem(tac):
    m = getattr(tac, "_tp1", None)
    if m is None:
        m = {"latch": {}, "err": False}
        setattr(tac, "_tp1", m)
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _skip(tac, st):
    lr = LR.tp1_skip(tac, st)   # LAD2 (F): one rule for all, no PK1/PK4 pull back or PT1 task exemption
    if lr is not None:
        return lr
    s = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    s |= set(getattr(tac, "pk1_free", None) or ())
    try:
        s |= PTX.nr_free(tac, st)
    except Exception:  # noqa
        pass
    return s


def _forward(u, o):
    """March direction when the order leads away, else the facing (None if unknown)."""
    if o[0] == "attack":
        return T.facing_vec(u.get("bearing"))   # TP1b: a shooting missile unit, its facing is the front
    if NR.leaving(o, u, set()):
        return (float(o[1]) - u["x"], float(o[2]) - u["z"])
    return T.facing_vec(u.get("bearing"))


def pursuer(tac, u, o, foes, now):
    """(nearest pursuer, its centre gap) that catches u from behind, or (None, None)."""
    mine = NR.speed(tac, u)
    fwd = _forward(u, o)
    if not mine or fwd is None or abs(fwd[0]) + abs(fwd[1]) < 1e-6:
        return None, None
    here = NR._p(u)
    cand = []
    for e in foes:
        d = NR._d(here, NR._p(e))
        if d > TP1_TURN_M or not NR._alt_ok(u, e):
            continue
        try:
            if tac.db.role_of(e) in NR.CHASE_SKIP:
                continue
        except Exception:  # noqa
            pass
        if d > 0.5 and T.angle_between(fwd, (e["x"] - here[0], e["z"] - here[1])) <= TP1_REAR_DEG:
            continue   # ahead of the march (or in front of a standing unit): FA1 / the march face it
        theirs = NR.speed(tac, e)
        if not theirs or theirs <= mine:
            continue   # as fast or faster: u keeps running
        if not NR.closing(tac, e, here, now):
            continue
        cand.append((d, e))
    if not cand:
        return None, None
    ids = {e["id"] for _d, e in cand}
    others = [e for e in NR.touching(u, foes) if e["id"] not in ids]
    if any(NR._d(here, NR._p(e)) <= NR.NR_CLOSE_M for e in others):
        return None, None   # in melee with another enemy: NR1 / RP1
    if others and tac.losses(u["id"], now, NR.NR_LOSS_S) > 0:
        return None, None
    d, e = min(cand, key=lambda de: de[0])
    return e, d


def _missile_foot(tac, u):
    """TP1b: own missile foot (missile_inf / javelin_inf role, not cavalry) is covered too."""
    if not TP1B_ON or u.get("kind") not in ("inf", "ranged"):
        return False
    try:
        return tac.db.role_of(u) in MISSILE_FOOT
    except Exception:  # noqa
        return False


def _unit(tac, ex, st, u, o, lat, foes, now, skip, out):
    """New latch value for u (enemy id or None)."""
    uid = u["id"]
    mf = _missile_foot(tac, u)
    if uid in skip or not (mf or (u.get("kind") == "inf" and not NR.free_role(tac, u))) or not o:
        return None
    shoot = mf and o[0] == "attack" and (len(o) < 3 or o[2] != "melee")   # TP1b: a shooting missile foot unit
    hold = o[0] in MOVES or shoot or LR.tp1_braced(tac, st, u, o)   # LAD2 (G): a braced unit's brace attack too
    if lat is not None:
        e = st["by_id"].get(lat)
        if (hold or (o[0] == "attack" and o[1] == lat)) and _alive(e) and NR._alt_ok(u, e) \
                and NR._d(NR._p(u), NR._p(e)) <= LR.tp1_keep_m(st, mf, T.CONTACT):   # LAD2 (H): 20 to 30 m band
            out[uid] = ("attack", lat, "melee")
            return lat
    if not hold:
        return None
    e, d = pursuer(tac, u, o, foes, now)
    if e is None:
        return None
    out[uid] = ("attack", e["id"], "melee")
    try:
        ex.status[uid] = "turns on %s (TP1)" % e["id"]
        tac.notes[uid] = "TP1: caught by %s, attacks it; %s" % (e["id"], tac.notes.get(uid) or "-")
    except Exception:  # noqa
        pass
    _log(tac, "TP1: %s caught by %s (%.0f m, %s faster): attacks it" % (uid, e["id"], d, e["id"]))
    return e["id"]


def apply(tac, ex, st, orders):
    """TP1 hook (twai_general2.Commander.tick after the NR1 gate): the orders with the attack on a pursuer that
    catches a slower unit from behind. Switch off or no orders: the same dict back, nothing touched."""
    if not TP1_ON or not orders:
        return orders
    m = _mem(tac)
    try:
        now = st["tick"]
        own = [u for u in st["units"] if u["side"] == "A" and u["kind"] != "ship" and _alive(u)]
        foes = [u for u in VI.vis_units(tac, st) if u["side"] == "E" and u["kind"] != "ship" and _alive(u)]
        if getattr(tac, "hopeless", False):
            m["latch"] = {}
            return orders
        skip = _skip(tac, st)
        out = dict(orders)
        latch = {}
        for u in own:
            v = _unit(tac, ex, st, u, orders.get(u["id"]), m["latch"].get(u["id"]), foes, now, skip, out)
            if v is not None:
                latch[u["id"]] = v
        m["latch"] = latch
        return out
    except Exception as e:  # noqa
        if not m["err"]:
            m["err"] = True
            _log(tac, "TP1: error %s: %s, orders unchanged" % (type(e).__name__, e))
        return orders
