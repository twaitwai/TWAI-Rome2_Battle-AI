"""twai_arb5rider.py - rider job weighing in the job resolver of twai_propose (owner 14.12.2026).

Package: ARB5 fix 14.12. (no own ID).

Why: owner game test 20261214_005304 battle 4: rider A1.10 got 10 orders in 10 s, ARB0 logged 3 owners in 10 s six
times (CS1 hunt, CH1 "cavalry outnumbered: holds", GH2 mass, F5, the hammer role). Today the last module that touches
a group decides: CH1 vetoes the charge it finds (the hammer, an F5 recharge, F3) with its own thresholds and
the KU1 judge (twai_judge) only logs in shadow that it would have charged ("KU1 shadow: CH1 A1.10 -> E1.10 ratio 1.34:
caller no (T 1.50), KU1 go (T 1.30)"). Owner 14.12.: bring the rider families into the resolver so the best order
wins, not the last.
Rules (switch twai_propose.ARB5_RIDER_LIVE_ON; field only, inside ARB5's resolver slot):
1. CH1 offers both sides of its veto (`offer_ch1`, one hook in twai_cavhold._apply after its wait is put, the ratio
   noted in twai_cavhold._wait by `note_ch1`): its wait ("hold", src CH1) and the charge it replaced ("charge", the
   src that wrote it: hammer, F5, F3, MC1 ...; the writer's own group, deep copied, one unit). Only a charge (an
   attack group on an enemy CH1 judged) is offered, never a move ahead, never a CH1 break off (R3 melee safety).
2. Family rule `rule` (twai_propose.register): only a fresh pair of this tick and only while today's final group is
   still CH1's wait (a later writer, ESC1, WR1, GH2 ..., keeps the unit as today). Else the rider records leave the
   list and today's group decides.
3. KU1 decides the hold: twai_caution.weigh (KU1 threshold T_GOAL + KIND_OFF, risk 0 as the KU1 shadow line, both
   hysteresis ways KU1_HYST, CAU1's memory under src "CH1"; no second weighing is built) with CH1's own ratio of
   that clash (max of army and local, the ratio KU1's shadow line uses). Attack: the charge wins and CH1's wait and
   hold record leave the list; caution: the hold wins and the charge record leaves.
4. Commitment: the side that won keeps the unit for twai_commit.hold_for("F") (ARB7b's 10 s) on the same target
   without a new weighing; a charge CH1 had let go before its veto (CH1 go on the same key) counts from that start.
   It ends at once when the pair is missing for a tick (the writer's own stop, a later writer), the target changes
   or the premise breaks (twai_propose._premise: target dead or routing). A charge that won (and is the only
   candidate left) is written back to CH1's memory as its go on that target (`_go`): CH1's own keep rule then runs it (army or local at least
   CH1_KEEP_R) instead of its minimum hold flipping it back every other tick (seen in test_twai_golive1 scene 1).
   Live only (ARB5_MODE "live"): in "shadow" and "off" CH1 offers nothing (shadow equals off, test_twai_arb5 C2).
5. GH2 and CS1 need no own hook: a GH2 mass is the later writer at class task 70 (its own ratio commit, 15 s keep and
   stop) and stays today's winner, a resolver never peels one rider off it (GH2 counts that rider in its ratio). CS1's
   own jobs are exempt from CH1 (twai_cavhold.EXEMPT "CS1 ": the sweep has its own superiority gate), so a CS1 hunt
   and a CH1 hold never meet in one tick: the CS1 hunt is today's final group. CMD4 members are exempt from CH1
   (twai_cavhold._apply) and are not touched.
Logs "ARB5 rider: <unit> <target> ratio r T t goal g -> charge|hold (<srcs>)" (per unit when the side changes, else
at most once per ARB5R_SAY_S). State tac._arb5r. Never raises. No import of twai_tactics.
"""
import copy

ARB5R_SAY_S = 10          # a repeated line per unit at most this often
HOLD_SRC = "CH1"


def _mod(name):
    from twai_unitq import mod_get
    return mod_get(name)


def on():
    """The switch (twai_propose.ARB5_RIDER_LIVE_ON) and ARB5 live (shadow and off: CH1 as today, no record)."""
    try:
        PRO = _mod("twai_propose")
        return bool(getattr(PRO, "ARB5_RIDER_LIVE_ON", False)) and PRO.ARB5_MODE == "live"
    except Exception:  # noqa: BLE001
        return False


def _swallow(tac, exc, default=None):
    return _mod("twai_diag").swallow(getattr(tac, "log", None), "ARB5 rider", exc, default)


def _mem(tac, now):
    m = tac.__dict__.get("_arb5r")
    if not isinstance(m, dict) or (now is not None and now < m.get("t", -1)):   # a new battle
        m = tac.__dict__["_arb5r"] = {"t": now, "c": {}, "said": {}, "st": None,
                                      "n": {"charge": 0, "hold": 0, "commit": 0, "offer": 0}}
    m["t"] = now
    return m


# ---------------------------------------------------------------- 1. the CH1 offer (hooks in twai_cavhold)

def note_ch1(rec, rs, key, now):
    """twai_cavhold._wait, before the hold state is set: CH1's ratio of the judged clash and the start of a running
    go on the same key (a started charge). Switch off or no ratio: nothing. Never raises."""
    if rs is None or not on():
        return
    try:
        go_t0 = rec.get("t0") if rec.get("st") == "go" and rec.get("key") == key else None
        rec["arb5r"] = (max(float(rs[0] or 0.0), float(rs[1] or 0.0)), go_t0, now)
    except Exception:  # noqa: BLE001
        rec.pop("arb5r", None)


def offer_ch1(tac, st, u, was, new, rec, now):
    """twai_cavhold._apply after CH1 put its group `new` over `was`: when `new` is the wait and `was` a charge on the
    judged enemy, both are native proposals of this tick (records tagged "rdr"). Never raises."""
    if not on():
        return
    try:
        uid = u["id"]
        CH = _mod("twai_cavhold")
        info = rec.get("arb5r")
        if (str((new or {}).get("name") or "") != CH.WAIT % uid or not info or info[2] != now
                or (was or {}).get("task") != "attack" or not was.get("target")):
            return
        tid = was["target"]
        t = (st.get("by_id") or {}).get(tid)
        src = _mod("twai_arbiter").group_owner(was)[0] or "other"
        if t is None or src == HOLD_SRC:
            return
        KU, PRO = _mod("twai_judge"), _mod("twai_propose")
        kind = "rider_rider" if CH.rider(tac, t) else KU.kind_of(tac, st, u, t, False)
        hs = _mod("twai_commit").hold_for("F")
        base = {"tid": tid, "ratio": info[0], "kind": kind, "go_t0": info[1]}
        to = new.get("to") or [u["x"], u["z"]]
        h = PRO.propose(tac, uid, "job", ("move", float(to[0]), float(to[1])), HOLD_SRC, level="F",
                        why="cavalry outnumbered", hold_s=hs, effects=("tac.notes",), group=new,
                        label=str(new.get("name")), now=now)
        g = copy.deepcopy(was)
        g["units"] = [uid]
        if g.get("positions"):
            g["positions"] = [p for p in g["positions"] if p.get("unit") == uid]
        a = PRO.propose(tac, uid, "job", ("attack", tid), src, level="F", why="charge CH1 holds", hold_s=hs,
                        group=g, label=str(was.get("name")), now=now)
        if h is None or a is None:
            return
        h["rdr"] = dict(base, side="hold")
        a["rdr"] = dict(base, side="charge")
        m = _mem(tac, now)
        m["st"] = st
        m["n"]["offer"] += 1
    except Exception as e:  # noqa: BLE001
        _swallow(tac, e)


# ---------------------------------------------------------------- 2. to 4. the family rule

def _say(tac, m, uid, side, now, text):
    last = m["said"].get(uid)
    if last is None or last[0] != side or now - last[1] >= ARB5R_SAY_S:
        m["said"][uid] = (side, now)
        _mod("twai_unitq").log(tac, text)


def rule(tac, uid, dim, cands, now):
    """Resolver family rule (twai_propose.register): CH1's hold against the charge it vetoed, by KU1 and the
    commitment. Returns the pruned list; switch off: the rider records leave, nothing else changes. Never raises."""
    if dim != "job":
        return cands
    try:
        rd = [c for c in cands or () if c.get("rdr") is not None]
        if not rd:
            return cands
        base = [c for c in cands if c.get("rdr") is None]
        if not on():
            return base
        fresh = [c for c in rd if c.get("t") == now]
        hold = next((c for c in fresh if c["rdr"].get("side") == "hold"), None)
        charge = next((c for c in fresh if c["rdr"].get("side") == "charge"), None)
        fin = next((c for c in cands if c.get("kind") == "final"), None)
        m = _mem(tac, now)
        if hold is None or charge is None or fin is None or fin.get("src") != HOLD_SRC:
            m["c"].pop(uid, None)
            return base   # no fresh pair, or a later writer took the unit: today's group decides
        r = charge["rdr"]
        tid, ratio = r["tid"], float(r.get("ratio") or 0.0)
        c = m["c"].get(uid)
        if c is not None and (c.get("tid") != tid or c.get("seen", -10 ** 9) < now - 1):
            c = None   # another target or a gap: no commitment
        if c is None and r.get("go_t0") is not None:
            c = {"side": "charge", "tid": tid, "t0": r["go_t0"]}   # a charge CH1 had let go: started then
        hs = charge.get("hold_s") or _mod("twai_commit").hold_for("F")
        atk, t_, gl = _mod("twai_caution").weigh(tac, uid, {"against": tid, "ratio": ratio, "risk": 0.0,
                                                           "kind": r.get("kind") or "rider_rider",
                                                           "src": HOLD_SRC}, now)
        side = "charge" if atk else "hold"
        why = "KU1"
        if c is not None and now - c["t0"] < hs:
            side, why = c["side"], "commitment %d of %d s" % (now - c["t0"], hs)
            m["n"]["commit"] += 1
        elif c is None or c["side"] != side:
            c = {"side": side, "tid": tid, "t0": now}
        c["seen"] = now
        m["c"][uid] = c
        m["n"][side] += 1
        win = charge if side == "charge" else hold
        _say(tac, m, uid, side, now, "ARB5 rider: %s %s ratio %.2f T %.2f goal %s -> %s (%s %s; %s)" % (
            uid, tid, ratio, t_, gl, side, win.get("src"), win.get("label"), why))
        if side == "charge":
            out = [x for x in base if x is not fin] + [charge]
            if len(out) == 1:   # no other candidate (a claim of task 70 or more, LURE1, ARB5b) may still outrank it
                _go(tac, m, uid, tid, c["t0"])
        else:
            out = base + [hold]
        return out or base
    except Exception as e:  # noqa: BLE001
        return _swallow(tac, e, [c for c in cands or () if c.get("rdr") is None])


def _go(tac, m, uid, tid, t0):
    """The charge won: CH1's memory of uid says go on that target since t0 (CH1's own keep rule: the go runs while
    army or local stays at least CH1_KEEP_R), so CH1 does not hold it again next tick on its minimum hold alone.
    Only when the target is alive and not routing (else the resolver's premise keeps CH1's wait)."""
    st = m.get("st") or {}
    t = (st.get("by_id") or {}).get(tid)
    if t is None or t.get("routing") or (t.get("men") or 0) <= 0:
        return
    rec = (((tac.__dict__.get("_ch1") or {}).get("u") or {}).get(uid))
    if isinstance(rec, dict):
        rec.update(st="go", key=("t", tid), t0=t0)


def summary(tac):
    """The counters {charge, hold, commit, offer} of the battle (tools and tests)."""
    return dict((tac.__dict__.get("_arb5r") or {}).get("n") or {})


def committed(tac, uid):
    """The commitment memory of uid ({side, tid, t0, seen}) or None (tests)."""
    return ((tac.__dict__.get("_arb5r") or {}).get("c") or {}).get(uid)


try:   # register the rule in ARB5's resolver (twai_propose has no import of this module at load)
    _mod("twai_propose").register("ARB5 rider", rule)
except Exception:  # noqa: BLE001
    pass
