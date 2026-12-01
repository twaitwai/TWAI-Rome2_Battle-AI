"""twai_linewait.py - LA1c (24.11.): the line waits for a bait fighter, PA1 keeps its detour side.

Why: IV3 scene 6 (test_twai_la1 "all 5 line units reach contact within 10 s") failed after CMD7b with a spread of 45 s.
PR1's contact latch is set by the bait's touch (t=134), so in contact PG1 pairs every free line unit with enemy foot
within PG1_PAIR_M 150 m. The line, held level with the bait fight, crept to 149 m of his standing line at t=225: PG1
paired A1.2, A1.3, A1.5 and A1.6 with his line and they ran 150 m (the Pair group and the PKW1/PHX1 block attack) while
the pike A1.4 was still going round the bait E1.7 (49 m from it). A1.4 came free at t=251, 50 m behind; the four routed
alone. Before CMD7b an out of ammunition slinger closed PA1's right side round the bait, A1.4 went left (both sides
274 m, a tie), reached the bait 20 s sooner and the bait broke before the line crept into the 150 m: luck.

Rule 1 (owner rule LA1: the line attacks together). Hook in Tactician.step right after update_assign (battle phase):
field battle, posture attack. The line is PR1's line (twai_pairfront.line_units). A line unit's fight is the enemy that
touches it (CONTACT), else its pair (this step's pairing, PR1's contact pairs, tac.assign).
- A bait: an enemy foot unit (not routing) at least LA1C_BAIT_M before every other one along the facing. As soon as a
  line unit touches an enemy that is no bait, the line is in contact with his body and nothing waits any more.
- A line unit that touches no enemy is held when its pair lies more than LA1C_WINDOW_M away in his standing line (melee
  foot, not moving: a unit that comes on or evades is no run past the line) and another line unit fights a bait more
  than LA1C_WINDOW_M short of that pair (in melee or on the way to it), or a bait fighter of this approach came free and
  lags more than LA1C_LAG_M behind the line front (the median progress along the facing; level again within
  LA1C_LEVEL_M). A slow or pushed back unit is no laggard (test_twai_tactics: such holds broke the pairing limits).
- Held: its pair leaves this step's pairing and PR1's contact pairs, so neither the "Pair" group nor the PKW1/PHX1 block
  attack launches it; tac.assign keeps it (PG1's hysteresis, no target jumps). It stays in "Line 1" (PR1's late pass:
  level with the fight).
- Time limits in game ticks (one tick is one game second at every battle speed, SPD1): a hold lasts at most LA1C_MAX_S;
  once no bait fight is left (only the laggard) at most LA1C_WAIT_S more. Then the runs go on as before until nobody
  would be held any more. Logs "LA1c: A1.2, A1.3 hold at the line (A1.4 fights E1.7 short of their pairs)", "LA1c: the
  line goes on (...)".
Rule 2 (PA1 detour side). Hook in twai_patharound._route (pick); else PA1's own pick (a closed kept side gives way to a
free one, the kept side to a free side PA1_FLIP_M shorter). With no side free before PA1_MAX_S the kept side stays (the
old pick took the shorter one: the general chasing a routing bait in front of A1.4 closed one side every other tick, 45 s
of flips between two side points). A new choice between two sides within LA1C_TIE_M takes the side toward the own line
centre (centroid of the own melee foot). A debounce of a closed kept side (3 s) was tried and dropped: it broke the
target switch limit of test_twai_tactics.
Never raises. Switch LA1C_ON (both rules).
"""
import twai_gamespeed as SPD   # SPD1: the gap window in Python steps at every battle speed
import twai_linekeep as LK

LA1C_ON = True           # owner 17.11.: new switches on
LA1C_WINDOW_M = 50.0     # a run to a pair farther than this waits (about the LA1 contact window, 10 s at a run; guessed)
LA1C_BAIT_M = 80.0       # a bait: an enemy foot unit at least this far before every other one, along the facing (guessed)
LA1C_LAG_M = 30.0        # a line unit this far behind the line front lags (guessed)
LA1C_LEVEL_M = 10.0      # ... and is level again within this (guessed)
LA1C_WAIT_S = 20         # game seconds the line waits for a laggard that is free of its bait (guessed)
LA1C_MAX_S = 60          # game seconds a hold lasts at most, also while the bait fight goes on (guessed)
LA1C_GAP_S = 5           # a gate pause longer than this many Python steps (SPD.window) starts afresh (phase ended)
LA1C_TIE_M = 10.0        # PA1: two free sides within this are a tie: the side toward the own line centre (guessed)


def _mem(tac, now):
    m = LK.memory(tac, "_la1c")
    if m.get("tick") is not None and (now < m["tick"] or now - m["tick"] > SPD.window(tac, LA1C_GAP_S, now)):
        m.clear()   # a new battle, or the gate did not run for a while (SPD1: 5 Python steps, not 5 ticks)
    m["tick"] = now
    return m


def _reset(m, full=False):
    for k in ("t0", "tf", "out", "said") + (("watch", "lag") if full else ()):
        m.pop(k, None)


def _line(tac, e, ff):
    """A pair in his standing line: enemy melee foot (no missile foot, no rider) that does not move. A run at a unit
    that comes on or evades is no run past the line (the tactics sim: Gauls charging piecemeal, skirmishers)."""
    try:
        return e["id"] in ff and not e.get("moving") and not LK.T().is_missile(tac.db.role_of(e))
    except Exception:  # noqa
        return False


def gate(tac, st, assign, foes):
    """Hook right after Tactician.update_assign in the battle phase. Returns the pairing without the held runs (assign
    is changed in place). Never raises."""
    if not LA1C_ON:
        return assign
    try:
        _gate(tac, st, assign, foes)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "LA1c", e)
    return assign


def _gate(tac, st, assign, foes):
    now = st.get("tick") or 0
    m = _mem(tac, now)
    if not LK.gate(tac, st) or tac.posture() != "attack" or tac.anchor is None or tac.face is None:
        _reset(m, True)
        return
    PRF = LK._mod("twai_pairfront")
    line = [u for u in PRF.line_units(tac, st) if not u.get("routing")]
    if len(line) < 2:
        _reset(m, True)
        return
    fwd, _lat = tac.axes()
    prog = {u["id"]: LK.dot(LK.p_(u), fwd) for u in line}
    ps = sorted(prog.values())
    front = ps[len(ps) // 2]
    by = {e["id"]: e for e in foes}
    c = LK.T().CONTACT
    pm = (tac.__dict__.get("_pr1") or {}).get("pairs") if PRF.owns(tac) else None
    ff = {e["id"]: LK.dot(LK.p_(e), fwd) for e in PRF.foot_foes(tac, foes) if not e.get("routing")}
    baits = {k for k, v in ff.items() if len(ff) > 1 and all(v < w - LA1C_BAIT_M for j, w in ff.items() if j != k)}
    fight, touch, lag = {}, set(), set()
    for u in line:
        x = u["id"]
        t = [e for e in foes if LK.d_(LK.p_(u), LK.p_(e)) <= c and not e.get("routing")]
        if any(e["id"] not in baits for e in t):   # the line is in contact with his body: nothing waits any more
            if m.get("said"):
                tac.log("LA1c: the line goes on (%s in contact with %s)" % (x, t[0]["id"]))
            _reset(m, True)
            return
        if t:
            touch.add(x)
            fight[x] = min(t, key=lambda e: (LK.d_(LK.p_(u), LK.p_(e)), e["id"]))
            continue
        eid = assign.get(x) or (pm or {}).get(x) or (tac.assign.get(x) or (None,))[0]
        if eid in by:
            fight[x] = by[eid]
    watch = m.setdefault("watch", set())
    watch |= {x for x, e in fight.items() if e["id"] in baits}   # bait fighters (melee or on the way) of this approach
    for x in sorted(watch & set(prog)):   # only a bait fighter that came free can lag (not a slow or pushed back unit)
        if x not in touch and fight.get(x, {}).get("id") not in baits \
                and front - prog[x] > (LA1C_LEVEL_M if x in m.get("lag", ()) else LA1C_LAG_M):
            lag.add(x)
    m["lag"] = lag
    held, bait = [], {}
    for u in line:
        x = u["id"]
        e = fight.get(x)
        if x in touch or x in lag or e is None or LK.d_(LK.p_(u), LK.p_(e)) <= LA1C_WINDOW_M or not _line(tac, e, ff):
            continue
        pe = LK.dot(LK.p_(e), fwd)
        short = [y for y in sorted(fight) if y != x and fight[y]["id"] in baits
                 and pe - LK.dot(LK.p_(fight[y]), fwd) > LA1C_WINDOW_M]
        if short or lag - {x}:
            held.append(x)
            for y in short:
                bait[y] = fight[y]["id"]
    if not held:
        if m.get("said"):
            tac.log("LA1c: the line goes on (nobody waits)")
        _reset(m)
        return
    if m.get("out"):   # a time limit ran out: the runs go on as before until nobody would be held
        return
    t0 = m.setdefault("t0", now)
    if bait:
        m.pop("tf", None)
    tf = now if bait else m.setdefault("tf", now)
    if now - t0 >= LA1C_MAX_S or now - tf >= LA1C_WAIT_S:
        m["out"] = True
        m.pop("said", None)
        tac.log("LA1c: the line waited %d s, the runs go on" % (now - t0))
        return
    for x in held:
        assign.pop(x, None)
        if pm is not None:
            pm.pop(x, None)
        LK.note(tac, x, "LA1c: holds at the line")
    why = ", ".join("%s fights %s" % (y, bait[y]) for y in sorted(bait)) or "%s lags" % ", ".join(sorted(lag))
    said = (tuple(sorted(held)), why)
    if m.get("said") != said:
        m["said"] = said
        tac.log("LA1c: %s hold at the line (%s short of their pairs)" % (", ".join(sorted(held)), why)
                if bait else "LA1c: %s hold at the line (%s)" % (", ".join(sorted(held)), why))


# ---------------------------------------------------------------- PA1 detour side (twai_patharound._route hook)
def toward(st, uid, here, n):
    """+1.0 / -1.0: the side (along the mover's left normal n) toward the own line centre (centroid of the own melee
    foot), None when there is none or it lies on the mover's line."""
    pts = [(u["x"], u["z"]) for u in (st or {}).get("units") or () if u.get("side") == "A" and u.get("id") != uid
           and u.get("kind") == "inf" and (u.get("men") or 0) > 0 and not u.get("routing")]
    if not pts:
        return None
    s = (sum(p[0] for p in pts) / len(pts) - here[0]) * n[0] + (sum(p[1] for p in pts) / len(pts) - here[1]) * n[1]
    return None if abs(s) < 1.0 else (1.0 if s > 0 else -1.0)


def pick(sides, keep, late, pref, base):
    """PA1's side with LA1c's two rules, else PA1's own pick `base` (twai_patharound._pick). sides {sg: (point, length,
    members, free)}, keep the kept side (None: a new choice), late after PA1_MAX_S, pref the side toward the own line
    centre (toward). -> the side, or None (hold)."""
    free = [sg for sg in (1.0, -1.0) if sides[sg][3]]
    if keep is not None and not free and not late:
        return keep   # no side free (a scrum, an own blocker that closes a side every other tick): the kept side stays
    if keep is None and len(free) != 1 and not (late and not free) and pref is not None \
            and abs(sides[1.0][1] - sides[-1.0][1]) <= LA1C_TIE_M:
        return pref   # a new choice between two sides of near equal length: toward the own line centre
    return base(sides, keep, late)
