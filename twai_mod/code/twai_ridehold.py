"""twai_ridehold.py - CPP1 (owner report 05.12. evening, game test 20261205_live2139): cavalry ping-pong.

Why: "the cavalry often rides back and forth". ARB0b counted 44 and 49 churn lines (A1.1, A1.4, A1.5 most). Evidence:
- ARB7b logged no line in battle 2. CS1 has no holder memory (twai_commit.ADAPTERS) and all its jobs are one-unit
  jobs, so every competitor take of a CS1 rider was "job gone" and free: the commitment could never keep a CS1 rider.
- The general A1.1: CS1 sent ride-ahead and cover moves while his GEN3 rear strike ran (the plain "General" slot
  passes CS1's own-job check, CS1's key made CMD8 hold him for the sweep, GEN3 yielded), 21:35:28 to 21:35:48 the
  strike never reached E1.8; at 21:36:18 SU1 took the general from his second GEN3 strike (SU1 checks only H5).
- CS1 rode "ahead" on the wing of the newest last seen spot without an age limit (ARMY1 keeps hidden riders in the
  sweep, so the CS1b 15 s wait never ends it: "no enemy rider in sight; last seen" 21:35:39), and the wing follows
  the last seen spot across the middle at once (21:35:24 all three riders from z +75 to z -68 .. -136).
Rules (switch CPP1_ON; each part is a guard in the module that owns the behaviour):
1. CS1 proof for ARB7b: cs1_wrote() (end of twai_cavsweep.apply) records the units CS1 put a group on this tick;
   adapter("CS1") (twai_commit.job_live), for CS1's own jobs "CS1 hunt|ahead|cover <id>": True when CS1 drove the
   unit this tick, False when the sweep runs and left it (own stop), None when the sweep is off or the name is no
   CS1 job of that unit (MX2's 8 s as today). Not in ADAPTERS: the ARB1 hold column
   (twai_commit.claim_hold) stays as it is. With the proof a CS1 job keeps its rider ARB7B_HOLD_S["F"] (10 s) against
   competitors; attack jobs (hunts) stay never held (owner rule A5).
2. Safety breaks every rider hold of the commitment (twai_commit.decide): a visible enemy rider within CPP1_CHARGE_M
   (contact, exit, emergency, escapes and routing already break it there).
3. CS1 rides nobody ahead on an old spot: no enemy rider in sight (free or bound) and the newest last seen spot of
   the riders left is older than CPP1_SEEN_S (or none): no CS1 group, the unit's CS1 key (CMD8 proof) is cleared.
4. CS1 wing hysteresis: the ride-ahead wing changes only when the last seen spot lies CPP1_SIDE_M beyond the middle
   of the own foot on the other side.
5. The general on a GEN3 strike (twai_genrear.striking): CS1 sends him nothing (no cover, no ride, its key cleared so
   CMD8 lets GEN3 go on) and SU1 starts no general strike (twai_support).
Already there (not built twice): the executor sends a move again only when its point moved more than
twai_exec.RESEND_MOVE (25 m), the facing or the gait changed; ARB0b compares planned orders at 15 m (meter only).
Logs "CPP1: ..." (once per key). State tac._cpp1. Never raises (a guard that fails gives today's behaviour).
No import of twai_tactics.
"""
import math
import sys

CPP1_ON = True              # fix 05.12. (owner report): new switches on; False = every part exactly as before
CPP1_WING_ON = True         # part 4 alone (wing hysteresis); False = the wing follows the last seen spot as before
CPP1_SEEN_S = 15            # guessed (as CS1B_WAIT_S): a last seen spot older than this gives no CS1 ride ahead
CPP1_SIDE_M = 40.0          # guessed: the ride-ahead wing changes only this far beyond the middle of the own foot
CPP1_CHARGE_M = 60.0        # Z15b's rider distance: an enemy rider this close breaks every rider hold
CPP1_KEEP = 300             # said keys kept before the old ones are dropped
CS1_PREFIX = "CS1 "
CS1_JOBS = ("hunt", "ahead", "cover", "pack gather", "pack withdraw")   # CS1's own one-unit jobs "CS1 <job> <id>" (twai_cavsweep)
KEY_OLD, KEY_GEN3 = "cpp1 old", "cpp1 gen3"   # CS1 keys outside twai_cmdroute.CS1_KEYS: CMD8 no longer holds


from twai_unitq import mod_get as _mod


def _mem(tac, now):
    m = tac.__dict__.get("_cpp1")
    if not isinstance(m, dict) or (now is not None and m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_cpp1"] = {"tick": None, "cs1": None, "side": None, "said": {}, "n": {}}
    if now is not None:
        m["tick"] = now
    return m


def _say(tac, key, now, text):
    m = _mem(tac, None)
    if key in m["said"]:
        return
    m["said"][key] = now
    if len(m["said"]) > CPP1_KEEP:
        m["said"] = {k: t for k, t in m["said"].items() if (now or 0) - (t or 0) < 120}
    try:
        tac.log("CPP1: " + text)
    except Exception:  # noqa: BLE001
        pass


def _count(tac, what):
    n = _mem(tac, None)["n"]
    n[what] = n.get(what, 0) + 1


# ---------------------------------------------------------------- 1. CS1 proof for the commitment
def cs1_wrote(tac, groups, now):
    """End of twai_cavsweep.apply: the units CS1 put a group on this tick. Never raises."""
    if not CPP1_ON:
        return
    try:
        m = _mem(tac, now)
        own = _mod("twai_arbiter").group_owner
        ids = set()
        for g in groups or ():
            if str(g.get("name") or "").startswith(CS1_PREFIX) and own(g)[0] == "CS1":
                ids.update(g.get("units") or ())
        m["cs1"] = (now, ids)
        if (tac.__dict__.get("_cs1") or {}).get("mode") is None:
            m["side"] = None   # the sweep is off: the next sweep chooses its wing afresh
    except Exception:  # noqa: BLE001
        pass


def _cs1_live(tac, uid, now, h):
    if str((h or {}).get("name") or "") not in [CS1_PREFIX + k + " " + uid for k in CS1_JOBS]:
        return None   # not one of CS1's own one-unit jobs: no proof either way
    cs = tac.__dict__.get("_cs1")
    if not isinstance(cs, dict) or cs.get("mode") is None:
        return None   # no sweep: no proof either way (MX2's 8 s as today)
    rec = (tac.__dict__.get("_cpp1") or {}).get("cs1")
    if not rec or rec[0] != now:
        return None   # CS1 did not run this tick
    return uid in rec[1]


def adapter(owner):
    """twai_commit.job_live: the holder memory of CS1 while CPP1 is on, else None."""
    return _cs1_live if CPP1_ON and owner == "CS1" else None


# ---------------------------------------------------------------- 2. a rider charging breaks the hold
def _rider(tac, u):
    try:
        return bool(_mod("twai_cavhold").rider(tac, u))
    except Exception:  # noqa: BLE001
        return (u or {}).get("kind") == "cav"


def charged(tac, st, u):
    """twai_commit.decide: id of a visible enemy rider within CPP1_CHARGE_M of the own rider u, else None."""
    if not CPP1_ON or u is None or not _rider(tac, u):
        return None
    try:
        p = (float(u["x"]), float(u["z"]))
        best = None
        for e in _mod("twai_enemyview").vis_units(tac, st):
            if e.get("side") != "E" or e.get("routing") or (e.get("men") or 0) <= 0 or not _rider(tac, e):
                continue
            d = math.hypot(float(e["x"]) - p[0], float(e["z"]) - p[1])
            if d <= CPP1_CHARGE_M and (best is None or d < best[0]):
                best = (d, e["id"])
        if best is not None:
            _count(tac, "charge")
            _say(tac, ("charge", u["id"], best[1], ((st or {}).get("tick") or 0) // 30), (st or {}).get("tick"),
                 "%s free from its hold: enemy rider %s %d m away" % (u["id"], best[1], round(best[0])))
        return best and best[1]
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- 3. no ride ahead on an old last seen spot
def stale(tac, cs, cand, left_ids, now):
    """CS1: (ids, age) when no enemy rider is in sight (cand: free or bound visible riders) and the newest last seen
    spot of the riders left is older than CPP1_SEEN_S (age None: never seen), else None."""
    if not CPP1_ON or cand:
        return None
    try:
        seen = [(k, v) for k, v in (cs.get("seen") or {}).items() if k in left_ids]
        if seen:
            k, v = max(seen, key=lambda kv: kv[1][2])
            age = now - v[2]
            return None if age <= CPP1_SEEN_S else (sorted(left_ids), age, v[2])
        return sorted(left_ids), None, None
    except Exception:  # noqa: BLE001
        return None


def skip_old(tac, cs, uid, info, now):
    """CS1 leaves uid (no ride ahead): its key leaves CMD8's sweep keys, one log line per sighting."""
    try:
        cs.setdefault("u", {})[uid] = (KEY_OLD,)
        ids, age, t = info
        _count(tac, "old")
        _say(tac, ("old", tuple(ids), t), now, "CS1 rides nobody ahead: enemy riders %s %s (limit %d s)" % (
            ", ".join(ids) or "-", ("last seen %d s ago" % age) if age is not None else "never seen", CPP1_SEEN_S))
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- 4. wing hysteresis
def wing(tac, side, v, now=None):
    """CS1 _wing: the wing (+1 / -1) of the newest last seen spot (v: its offset from the middle along lat); the old
    wing stays while the spot lies within CPP1_SIDE_M beyond the middle on the other side."""
    if not (CPP1_ON and CPP1_WING_ON):
        return side
    try:
        m = _mem(tac, None)
        old = m.get("side")
        if old is None or old == side or abs(v) > CPP1_SIDE_M:
            if old is not None and old != side:
                _say(tac, ("wing", side, now), now, "CS1 ride-ahead wing changes (last seen spot %d m beyond the "
                     "middle, needs %d m)" % (round(abs(v)), CPP1_SIDE_M))
            m["side"] = side
            return side
        _count(tac, "wing")
        _say(tac, ("keep", old), now, "CS1 keeps its ride-ahead wing (last seen spot %d m beyond the middle, needs "
             "%d m)" % (round(abs(v)), CPP1_SIDE_M))
        return old
    except Exception:  # noqa: BLE001
        return side


# ---------------------------------------------------------------- 5. the general on a GEN3 strike
def gen3_strike(tac):
    """The target id of the general's running GEN3 strike, else None (CPP1 off: None)."""
    if not CPP1_ON:
        return None
    try:
        return _mod("twai_genrear").striking(tac)
    except Exception:  # noqa: BLE001
        return None


def cs1_leaves_gen(tac, cs, uid, now):
    """CS1: True when the general uid is on a GEN3 strike; his CS1 key is cleared (CMD8 then lets GEN3 go on)."""
    tid = gen3_strike(tac)
    if tid is None:
        return False
    try:
        cur = cs.setdefault("u", {}).get(uid)
        if not (isinstance(cur, tuple) and cur and cur[0] == "stay"):   # fix 05.12.: keep CS1's stay key (no log spam)
            cs["u"][uid] = (KEY_GEN3, tid)
        _count(tac, "gen3")
        _say(tac, ("gen3", uid, tid), now, "CS1 leaves the general %s to his GEN3 strike on %s" % (uid, tid))
    except Exception:  # noqa: BLE001
        pass
    return True


def su1_blocked(tac, now=None):
    """SU1: True while the general is on a GEN3 strike (no SU1 general strike starts)."""
    tid = gen3_strike(tac)
    if tid is not None:
        _say(tac, ("su1", tid), now, "SU1 starts no general strike: the general strikes %s (GEN3)" % tid)
    return tid is not None
