"""twai_wedge.py - WG1 (owner rules 17.11., game test 17.11.: the general A1.1 switched the wedge 9 times in 2 minutes).

Owner rules (owner, DeI):
1. Switching often does no harm as such, but switching the wedge on a few metres before contact weakens the charge.
   So the wedge goes on well before a charge: when the attack is planned and the unit is still WG1_ON_MIN_M or more
   from its target (or at the start of the run-up of a cycle). Never a switch in the last stretch before contact.
2. The wedge stays on for the whole hammer cycle: charge, pull out, run-up, charge again (executor cycle, F5 ride out
   in twai_cavcycle, SP2 recharge and wait in twai_cavspear). Off only when the unit has no attack planned any more:
   WG1_IDLE_S without an attack task, or no attack and every enemy farther than WG1_FREE_M.
3. Any switch keeps WG1_HOLD_S (except the first ON of a unit before a charge).

Signals used (no new ones): the unit's final group (task "attack" with a live target), F5 ride out
(tac._f5["out"], group "F5 out"), SP2 wait groups ("SP2 wait"), the executor cycle (task "attack" stays during the
pull out), a hammer (tac.roles) waiting for a side up to WG1_HAMMER_WAIT_S after its last attack.
Hook: Tactician.abilities, one elif before the shield branch; the old wedge branch runs only when the switch is off.
Never raises: on an error an on wedge stays on this tick, an off wedge goes to the old chain.
"""
import math

WG1_ON = True             # WG1 (owner 17.11.: new switches on): wedge on before the charge, kept through the cycle
WG1_ON_MIN_M = 80.0       # owner: the wedge goes on only this far (or farther) from the target
WG1_ON_MAX_M = 300.0      # farther than this the attack is not near yet: the wedge waits (as before, then 220 m)
WG1_NO_SWITCH_M = 40.0    # no switch at all while an attacking unit is this close to its target or any enemy
WG1_HOLD_S = 10           # any switch is kept this long (the first ON of a unit before a charge excepted)
WG1_IDLE_S = 20           # this long without an attack task: the cycle has ended, the wedge goes off
WG1_FREE_M = 250.0        # no attack and every enemy farther than this: plain move or hold, off after the hold
WG1_HAMMER_WAIT_S = 60    # a hammer (role hammer_left/right) that attacked waits this long for a side (SP1, B2b): cycle
ROLES = ("shock_cav", "melee_cav", "general")   # as the old wedge branch in Tactician.abilities
CYCLE_GROUPS = ("F5 out", "SP2 wait")            # group names of a running cycle that are moves, not attacks


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac):
    m = tac.__dict__.get("_wg1")
    if m is None:
        m = tac._wg1 = {}
    return m


def _live(t):
    return t is not None and not t.get("routing") and (t.get("men") or 0) > 0


def attack_of(tac, st, u, g):
    """(attacking, target, why): the unit's current attack or cycle step. target may be None during a ride out."""
    uid = u["id"]
    rec = _mem(tac).get(uid) or {}
    name = g.get("name") or ""
    if g.get("task") == "attack":
        t = st["by_id"].get(g.get("target") or "")
        if _live(t):
            return True, t, "attack"
    f5out = ((tac.__dict__.get("_f5") or {}).get("out") or {})
    if uid in f5out or any(name.startswith(k) for k in CYCLE_GROUPS):
        t = st["by_id"].get(rec.get("tgt") or "")
        return True, (t if _live(t) else None), "cycle"
    hammer = str((getattr(tac, "roles", None) or {}).get(uid) or "").startswith("hammer")
    if hammer and rec.get("last") is not None and st["tick"] - rec["last"] < WG1_HAMMER_WAIT_S:
        return True, None, "hammer wait"   # SP1 or B2b hold between two charges: the cycle goes on (no new last tick)
    return False, None, ""


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:
        pass


def owns(tac, st, u, g, on, key, foes):
    """True: WG1 decides the wedge of this unit this tick, the result is in want_of(). False: the old chain decides
    (wedge off and stays off, or another ability is on). Never raises."""
    try:
        return _owns(tac, st, u, g or {}, on, key, foes)
    except Exception as ex:   # never break the abilities loop
        if not tac.__dict__.get("wg1_broken"):
            tac.wg1_broken = True
            _log(tac, "WG1: error (%s: %s), the wedge stays as it is this tick" % (type(ex).__name__, ex))
        if on == key:
            _mem(tac).setdefault(u["id"], {})["want"] = key
            return True    # keep the wedge rather than drop it (the old branch is off while WG1_ON)
        return False


def _owns(tac, st, u, g, on, key, foes):
    now, uid = st["tick"], u["id"]
    mem = _mem(tac)
    r = mem.get(uid)
    if r is not None and any(r.get(k) is not None and r[k] > now for k in ("t", "last")):
        r = None   # tick went back: a new battle on the same tactician, start fresh
    if r is None:
        r = mem[uid] = {"on": False, "t": None, "why": "", "last": None, "tgt": None, "want": None}
    att, t, why = attack_of(tac, st, u, g)
    if att and why != "hammer wait":
        r["last"] = now
        if t is not None:
            r["tgt"] = t["id"]
    here = _p(u)
    near = min((_d(here, _p(e)) for e in foes), default=1e9)
    if why == "hammer wait" and near > WG1_FREE_M:
        att = False        # a hammer far from every enemy does not wait for a side: plain move or hold
    dt = _d(here, _p(t)) if t is not None else None
    held = r["t"] is None or now - r["t"] >= WG1_HOLD_S
    if on == key:
        r["want"] = key
        if att:
            return True    # the cycle runs: stays on through charge, pull out and run-up
        if near < WG1_NO_SWITCH_M or not held:
            return True    # no switch in the melee or inside the hold time
        idle = now - (r["last"] if r["last"] is not None else (r["t"] if r["t"] is not None else now))
        if idle >= WG1_IDLE_S:
            reason = "cycle ended, no attack for %d s" % idle
        elif near > WG1_FREE_M:
            reason = "no attack planned, enemies %.0f m away" % near
        else:
            return True
        r.update(on=False, t=now, why=reason, want=None)
        _log(tac, "WG1: %s wedge off: %s" % (uid, reason))
        return True
    if on:
        return False       # another ability is on: the old chain decides about it
    if not att or t is None or (uid, key) in (getattr(tac, "abil_bad", None) or ()):
        return False
    if not (WG1_ON_MIN_M <= dt <= WG1_ON_MAX_M) or near < WG1_NO_SWITCH_M:
        return False       # too close (last stretch: charge without wedge) or not near yet
    if r["t"] is not None and not held:
        return False       # minimum hold after the last switch off
    what = "charge on %s planned" % t["id"] if why == "attack" else "run-up of the cycle on %s" % t["id"]
    reason = "%s, %.0f m out" % (what, dt)
    r.update(on=True, t=now, why=reason, want=key)
    _log(tac, "WG1: %s wedge on: %s" % (uid, reason))
    return True


def want_of(tac, uid):
    """The wedge key WG1 wants for this unit (None = off), set by owns() in the same tick."""
    return (_mem(tac).get(uid) or {}).get("want")


def state(tac, uid):
    """(on, since tick, reason) of WG1's last switch for this unit, None before the first."""
    r = _mem(tac).get(uid)
    return None if r is None or r["t"] is None else (r["on"], r["t"], r["why"])
