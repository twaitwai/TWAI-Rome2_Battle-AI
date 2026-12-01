"""twai_walldoor.py - WDR1: siege attack, a blocked wall door: free units on the walkway walk along the wall to a free one.

Owner 01.12.2026 (session 20261201_182202, greek_port_a): "after I blocked the wall stairs, no unit walked along the
wall to get round my units. The main assault should stay there, but free units should walk along the wall until they
reach another stair that is free." Log: A1.2 did not get down in 45 s at the wall door of building 69, then A1.7 was
sent along the walkway to the same door (the pincer picks the door whose foot is nearest to the enemy).

What it does (called in SiegeAttack.pincer_step behind twai_siege.ATT_WALL_DOOR, after the door choice of the pincer
and of the "once up, stay up" rule, before the per-unit stage loop):
  1. A wall door is blocked while an enemy (not routing, not on the wall) stands within WD_BLOCK_M of its inside foot,
     or for WD_FAIL_S after one of ours did not get down there within twai_siege.ATT_PINCER_STAGE_S (still on the wall).
  2. An own unit with a pincer or "down" job, still on the walkway (elevated) and not in melee, whose door is blocked,
     walks along the walkway (the existing stage "top": occupy_zone on line 28) to the nearest door that is not blocked,
     any distance along the same walkway line, and goes down there; then the old "down from the wall: attacks from
     there" logic. Units in melee (the main assault: contact with an enemy on the wall, or an enemy on the ground within
     WD_MELEE_M) keep their door. Never back down over the tower.
  3. Every door on the line blocked: the old behaviour (the unit keeps its door).
Log prefix "WDR1:". State: SiegeAttack._wdr1. No import of twai_siege at the top (twai_siege imports this module)."""
import math

WD_BLOCK_M = 25.0       # a wall door is blocked while an enemy stands this close to its inside foot
WD_FAIL_S = 120         # ... or for this long after one of ours did not get down there in time
WD_NONE_LOG_S = 30      # "every wall door is blocked" line per unit at most this often
WD_MELEE_M = 15.0       # in melee (stays): an enemy on the ground this close, or tac.contacts with an enemy on the wall
#                         (tac.contacts alone reaches 35 m down from the walkway to the street below)
WD_FOUGHT_ON = True     # owner 01.12.2026: never walk through enemies to a free door; an enemy on the walkway that one
#                         of ours already fights closes that way (other direction); an unfought one is fought (the
#                         pincer's "meets an enemy on the walkway, fights it first")
WD_FOUGHT_M = 15.0      # an enemy on the wall counts as fought with one of ours on the wall this close


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def blocked(now, d, ground_foes, fail):
    """Reason why wall door d is blocked, or None. ground_foes: enemies (not routing, not on the wall); fail: {k: (tick,
    uid)} of the doors where one of ours did not get down."""
    n = sum(1 for e in ground_foes if _d(_p(e), d["ground"]) <= WD_BLOCK_M)
    if n:
        return "%d enem%s at its foot" % (n, "y" if n == 1 else "ies")
    f = fail.get(d["k"])
    if f and now - f[0] < WD_FAIL_S:
        return "%s did not get down there" % f[1]
    return None


def fought_spots(lines, nearest, wall_foes, wall_own, uid):
    """(line index, arc length) of the enemies on the wall that one of ours (not uid) fights (WD_FOUGHT_M)."""
    out = []
    for e in wall_foes:
        if any(a["id"] != uid and _d(_p(a), _p(e)) <= WD_FOUGHT_M for a in wall_own):
            n = nearest(lines, e["x"], e["z"]) if lines else None
            if n is not None:
                out.append((n[3], n[4]))
    return out


def free_door(now, me, doors, ground_foes, fail, lines, nearest, skip=None, taken=(), fought=()):
    """(way along the walkway, door) of the nearest wall door on the walkway line of point me that is not blocked, or
    None. nearest = twai_siege._nearest (distance, point, direction, line index, arc length); taken: doors left out."""
    n0 = nearest(lines, me[0], me[1]) if lines else None
    best = None
    for d in doors:
        if d["k"] == skip or d["k"] in taken or blocked(now, d, ground_foes, fail):
            continue
        if n0 is None:
            way = _d(me, d["top"])
        else:
            nd = nearest(lines, d["top"][0], d["top"][1])
            if nd is None or nd[3] != n0[3]:
                continue                # another walkway line: not reachable along the wall
            way = abs(nd[4] - n0[4])
            lo, hi = min(nd[4], n0[4]), max(nd[4], n0[4])
            if any(f[0] == n0[3] and lo <= f[1] <= hi for f in fought):
                continue                # a fight of ours on that way: the other direction (owner 01.12.)
        if best is None or way < best[0]:
            best = (way, d)
    return best


def step(sa, st, foes, own, doors):
    """Hook in twai_siege.SiegeAttack.pincer_step. own: {uid: unit} of the units on the wall or inside; doors:
    twai_siege.wall_doors. Changes sa.pincer jobs in place."""
    import twai_siege as SG
    tac, c, now = sa.tac, sa.tac.city, st["tick"]
    mem = sa.__dict__.setdefault("_wdr1", {"fail": {}, "none": {}})
    fail = mem["fail"]
    by_k = {d["k"]: d for d in doors}
    ground_foes = [e for e in foes if not e.get("routing") and e.get("kind") != "ship" and tac.elevated(e) is not True]
    lines = SG._lines(c, 28)
    wall_foes = [e for e in foes if not e.get("routing") and e.get("kind") != "ship" and tac.elevated(e) is True]
    wall_own = [a for a in own.values() if not a.get("routing") and tac.elevated(a) is True]
    for uid, p in sorted(sa.pincer.items()):
        u = own.get(uid)
        if u is None or tac.elevated(u) is not True:
            continue                    # down already (or unknown): not on the walkway
        if p["stage"] == "down" and now - p["t"] >= SG.ATT_PINCER_STAGE_S:
            fail[p["door"]] = (now, uid)
            tac.log("WDR1: %s did not get down at the wall door of building %d in %d s: that door counts as blocked "
                    "for %d s" % (uid, p["door"], SG.ATT_PINCER_STAGE_S, WD_FAIL_S))
        if tac.contacts(u, [e for e in foes if tac.elevated(e) is True]) or any(
                _d(_p(u), _p(e)) <= WD_MELEE_M for e in ground_foes):
            continue                    # in melee: the main assault stays
        d0 = by_k.get(p["door"]) or {"k": p["door"], "ground": p["ground"], "top": p["top"]}
        why = blocked(now, d0, ground_foes, fail)
        if why is None:
            continue
        # a pincer keeps one unit per door (twai_siege pincer rule) while another free door is left
        taken = {q["door"] for k, q in sa.pincer.items() if k != uid and q.get("kind") == "pincer"}             if p.get("kind") == "pincer" else ()
        fought = fought_spots(lines, SG._nearest, wall_foes, wall_own, uid) if WD_FOUGHT_ON else ()
        best = free_door(now, _p(u), doors, ground_foes, fail, lines, SG._nearest, skip=p["door"], taken=taken,
                         fought=fought) or (free_door(now, _p(u), doors, ground_foes, fail, lines, SG._nearest,
                                                      skip=p["door"], fought=fought) if taken else None)
        if best is None:
            if now - mem["none"].get(uid, -9999) >= WD_NONE_LOG_S:
                mem["none"][uid] = now
                tac.log("WDR1: %s: the wall door at building %d is blocked (%s), every other wall door on its walkway "
                        "too: keeps its door" % (uid, p["door"], why))
            continue
        way, d = best
        tac.log("WDR1: %s: the wall door at building %d is blocked (%s): walks %.0f m along the walkway to the wall door "
                "at building %d (%.0f, %.0f) and goes down there" % (uid, p["door"], why, way, d["k"], d["top"][0],
                                                                    d["top"][1]))
        p.update(door=d["k"], top=tuple(d["top"]), ground=tuple(d["ground"]), stage="top", t=now, wd=True)
