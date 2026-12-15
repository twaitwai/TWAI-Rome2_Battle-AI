"""twai_pikeback.py - PK4 (owner 01.12., session 20261201_000321 battle 2, GL847-1027): no foot unit grinds into a pike
front. PK1 (twai_pikes) guards only its single holder per pike; a unit it turned into a flank attacker, or a line unit
that walked in, fought the pikes frontally for 80 s (A1.3 Principes vs E1.2 Chalkaspides, 150 -> 126 men) while NR1,
MK1 and RP1 kept it in the melee.

Rule (switch PK4_ON, hook in Tactician.step right after PK.apply, field only):
- An own foot unit (no rider, no general, no missile unit, not PK1's holder, no BF1 unit, not a pair of st["pk1_ok"]:
  an own pike at least even with P, PK1's rule) stands in contact (Tactician.contacts) in the front sector of a pike
  unit P (twai_pikes._front, 60 deg) for PK4_GRACE_S seconds. Phalanx units (hoplites, pedites, weaker own pikes) are
  pulled like the others (owner 01.12.: nothing else keeps them off a pike front; battle 2 GL859-875 A1.2 in phalanx
  fought E1.2 frontally until PK1 made it its holder).
- No other own unit hits P in its side or rear (in contact outside P's front), and no own unit outside P's front that
  attacks P (or is PK1's flanker of P) arrives within PK4_DUE_S. Such a due flanker counts only PK4_DUE_MAX_S after it
  first became due (a rear strike that never lands does not keep the grind going).
- The unit is not flanked itself (an enemy other than P within CONTACT outside its own front) and no enemy rider is
  within PK4_CAV_M: then it keeps fighting.
- The arbiter allows a safety take (twai_arbclaim.may_take; PK1's and PK4's own claims never block).
Then it pulls back to PK1's hold spot (twai_pikes._spot, CONTACT + the PK1/PK2 gap from P on the line P -> unit), runs
while closer than that spot minus PK1_GIVE_M, faces P and goes into tac.pk1_free (NR1, MK1, RP1, PH1 let it go). The
group is named "PK1 back (PK4) <id>" / "PK1 hold (PK4) <id>" so every PK1 back rule (no throw, arbiter owner PK1) holds.
It keeps that spot until P routs or is gone, P turned away from it, a flank hit or due flanker appears, it is far from P
(hold spot + PK1_SIDE_M) or a higher claim takes it. Flanked or riders near while in contact: it fights on. Still in
front contact PK4_STUCK_S after the pull (or the last retry) began: it pulls again at once, again and again (owner
01.12., as PK2), one log line per retry.
FL1 part (same switch): fl1_wait, called from twai_flankrule.gate, lets a foot flank attacker (attack_from set, a
phalanx unit too) inside the 60 deg front of free (unbound) pikes wait facing them from at least FL1_CONTACT_M
instead of the frontal attack, as FL1c does for elephants (beside or behind them the straight hit is a side attack and
goes on).
PK5 (twai_pikewait, switch PK5_ON, owner A2b and E 04.12.) is asked at three points: a frontal and winning unit stays;
a side or rear hitter no longer sends the unit back in, it waits at the hold spot plus PK5_EXTRA_M; the pikes turn
while bound: it attacks their open flank. PK5 off: everything as above.
State tac._pk4. Log lines "PK4: ...". Never raises. No import of twai_tactics at load time.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_pikes as PK
import twai_pikewait as PW   # PK5: bound pikes: wait at the stand-off plus 3 m, flank them when they turn
from twai_unitq import mem_tick as _mem_tick   # P2b B mem

PK4_ON = True             # PK4 (owner 01.12.: new switches on): no foot grind into a pike front
PK4_GRACE_S = 2           # chosen by us: front contact this long before the pull (a brief touch passes)
PK4_DUE_S = 10.0          # brief: a flanker that reaches P within this many seconds keeps the unit fighting
PK4_DUE_MAX_S = 10        # chosen by us: a due flanker counts this long after it first became due (it must land)
PK4_CAV_M = 60.0          # brief: an enemy rider this close: the unit would be caught, it keeps fighting
PK4_STUCK_S = 8           # owner 01.12.: still in front contact this long after the pull began: pull again (retry)
NAME_BACK, NAME_HOLD = "PK1 back (PK4)", "PK1 hold (PK4)"   # PK1 group prefixes: the PK1 back rules apply


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _mem(tac, now):
    return _mem_tick(tac, "_pk4", now, lambda: {"tick": None, "pull": {}, "c0": {}, "due": {}, "said": {}})


def _say(tac, m, key, now, text, every=10):
    if now - m["said"].get(key, -999) >= every:
        m["said"][key] = now
        tac.log(text)


def _bf1(tac, uid):
    """A BF1 binder, flanker or waiting unit (twai_bindfirst.owned): BF1 times its bind, PK4 leaves it."""
    try:
        return bool(__import__("twai_bindfirst").owned(tac, uid))
    except Exception:  # noqa
        return False


def _foot(tac, u, T):
    return u.get("kind") == "inf" and not T.is_cav(tac.db.role_of(u)) and not tac.is_general(u) \
        and not T.is_missile(tac.db.role_of(u))


def _arb(tac, uid, now):
    """True when PK4 may take or keep uid: no claim, PK1's or PK4's own claim, or may_take as class safety."""
    try:
        A = PK._acl()
        c = A.claim_of(tac, uid, now)
        if c is None or PK._own(c):
            return True
        return bool(A.may_take(tac, uid, "safety", now, log=True))
    except Exception:  # noqa
        return True


def _write(tac, uid, why, now):
    try:
        PK._acl().write(tac, uid, "safety", why, now)
    except Exception:  # noqa
        pass


def _hitter(tac, own, u, P):
    """Another own non-missile unit in contact with P outside P's front (a side or rear hit)."""
    for w in own:
        if w["id"] != u["id"] and w.get("kind") != "ranged" and tac.contacts(w, [P]) and not PK._front(P, w):
            return w
    return None


def _due(tac, m, own, u, P, gof, now):
    """An own unit outside P's front that attacks P (or PK1's flanker of P) and arrives within PK4_DUE_S; it counts
    PK4_DUE_MAX_S after it first became due."""
    s = (tac.__dict__.get("_pk1") or {}).get("P", {}).get(P["id"]) or {}
    for w in own:
        if w["id"] == u["id"] or w.get("kind") == "ranged" or PK._front(P, w):
            continue
        g = gof.get(w["id"]) or {}
        aims = (g.get("task") == "attack" and g.get("target") == P["id"]) or s.get("f") == w["id"]
        key = (w["id"], P["id"])
        if not aims or PK._eta(tac, w, P) > PK4_DUE_S:
            continue
        d = m["due"].get(key)
        if d is None or now - d[1] > PK4_DUE_MAX_S:   # new, or not due for a while: a fresh start
            d = [now, now]
        d[1] = now
        m["due"][key] = d
        if now - d[0] <= PK4_DUE_MAX_S:
            return w
    return None


def _flanked(tac, u, P, foes, T):
    """An enemy other than P in melee (CONTACT) outside u's own front, or an enemy rider within PK4_CAV_M."""
    for e in foes:
        if e["id"] == P["id"] or TRIP.rt(e, "T01-370", "twai_pikeback._flanked"):
            continue
        d = PK._d(PK._p(u), PK._p(e))
        if (e.get("kind") == "cav" or T.is_cav(tac.db.role_of(e))) and d < PK4_CAV_M:
            return "%s rides %d m away" % (e["id"], d)
        if d < T.CONTACT:
            a = PK._off(u, e)
            if a is None or a >= PK.PK1_FRONT_DEG:
                return "%s in its side or rear" % e["id"]
    return None


def _front_pike(tac, u, pikes):
    """The pike unit whose front u touches (nearest), else None."""
    hit = [P for P in pikes if tac.contacts(u, [P]) and PK._front(P, u)]
    return min(hit, key=lambda P: PK._d(PK._p(u), PK._p(P))) if hit else None


def _release(tac, m, uid, text, now):
    m["pull"].pop(uid, None)
    _say(tac, m, ("rel", uid), now, "PK4: %s %s" % (uid, text), every=5)


def apply(tac, st, groups, foes):
    """Hook right after PK.apply (field groups): pulls front grinders back (see the module text). Never raises."""
    if not PK4_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa
        try:
            tac.log("PK4 error: %s" % e)
        except Exception:  # noqa
            pass


def _apply(tac, st, groups, foes):
    T, now = _T(), st.get("tick") or 0
    m = _mem(tac, now)
    if st.get("phase") == "deploy" or getattr(tac, "hopeless", False):
        m["pull"].clear(), m["c0"].clear()
        return
    if not isinstance(getattr(tac, "pk1_free", None), set):
        tac.pk1_free = set()
    pikes = [e for e in foes if tac.alive(e) and not TRIP.rt(e, "T01-371", "twai_pikeback._apply") and e.get("bearing") is not None
             and PK.pike(tac.db, e.get("type"))]
    by = {e["id"]: e for e in pikes}
    own = tac.own(st)
    skip = set(getattr(tac, "retreating", None) or ()) | set(getattr(tac, "withdrawn", None) or ()) \
        | set(getattr(tac, "hands_off", None) or ())
    holders = set(s.get("a") for s in ((tac.__dict__.get("_pk1") or {}).get("P") or {}).values())
    ok = st.get("pk1_ok") or ()
    CC = __import__("twai_cavcycle")
    gof = CC._group_of(groups)
    hold_m = T.CONTACT + __import__("twai_pikepin").off()
    seen = set()
    for u in own:
        uid = u["id"]
        if uid in skip or uid in holders or not _foot(tac, u, T) or _bf1(tac, uid):
            m["pull"].pop(uid, None)
            continue
        fk = PW.flank_keep(tac, st, u, by, groups, gof, now, lambda: _arb(tac, uid, now))   # PK5: flank attack
        if fk is True:
            m["pull"].pop(uid, None)
            continue
        if fk:   # PK5: the pikes face it again while still bound: back to the wait
            m["pull"][uid] = {"P": fk[0], "t": now, "n": 0, "b": fk[1]}
        cur = m["pull"].get(uid)
        P = by.get(cur["P"]) if cur else _front_pike(tac, u, pikes)
        if P is None:
            if cur:
                _release(tac, m, uid, "is free: the pikes %s rout or are gone" % cur["P"], now)
            continue
        if (uid, P["id"]) in ok:
            continue
        inc = bool(tac.contacts(u, [P]))
        if cur is None:   # a new grinder?
            seen.add(uid)
            c0 = m["c0"].setdefault(uid, (P["id"], now))
            if c0[0] != P["id"]:
                c0 = m["c0"][uid] = (P["id"], now)
            if now - c0[1] < PK4_GRACE_S:
                continue
            v = PW.ask(tac, own, u, P, foes, now)   # PK5: "stay" (frontal and winning), a binder (wait), None
            if v == "stay":
                continue
            w = None if v else (_hitter(tac, own, u, P) or _due(tac, m, own, u, P, gof, now))
            fl = _flanked(tac, u, P, foes, T)
            if w is not None or fl or not _arb(tac, uid, now):
                if w is not None or fl:
                    _say(tac, m, ("keep", uid, P["id"]), now, "PK4: %s keeps fighting the pikes %s frontally (%s)" % (
                        uid, P["id"], fl or "%s comes into their side or rear" % w["id"]), every=15)
                continue
            cur = m["pull"][uid] = {"P": P["id"], "t": now, "n": 0}
            m["c0"].pop(uid, None)
            if v:   # PK5: the pikes are bound in their side or rear: the wait (PK5 logs it)
                PW.binder(tac, st, own, u, P, cur, now, hold_m)
            else:
                tac.log("PK4: %s pulls back from the front of the pikes %s (no own unit in their side or rear, no "
                        "flanker within %d s): holds %d m off" % (uid, P["id"], PK4_DUE_S, hold_m - T.CONTACT))
        else:   # a running pull: still needed?
            why = None
            b = PW.binder(tac, st, own, u, P, cur, now, hold_m)   # PK5: an own unit binds P in its side or rear
            if not PK._front(P, u):
                if b and PW.turned(tac, u, P, b, groups, gof, now, _arb(tac, uid, now)):   # PK5: the open flank
                    m["pull"].pop(uid, None)
                    continue
                why = "is free: the pikes %s turned away" % P["id"]
            elif PK._d(PK._p(u), PK._p(P)) > hold_m + PK.PK1_SIDE_M:
                why = "is free: far from the pikes %s" % P["id"]
            else:
                w = None if b else (_hitter(tac, own, u, P) or _due(tac, m, own, u, P, gof, now))
                if w is not None:
                    why = "attacks the pikes %s again: %s comes into their side or rear" % (P["id"], w["id"])
                elif inc:
                    fl = _flanked(tac, u, P, foes, T)
                    if fl:
                        why = "fights on against the pikes %s (%s)" % (P["id"], fl)
                    elif PW.stay(tac, u, P, foes, now):   # PK5: frontal and winning (the loss window is 6 s)
                        why = "stays in the frontal melee with the pikes %s (winning)" % P["id"]
                    elif now - cur["t"] >= PK4_STUCK_S:   # owner 01.12.: try again to get away, again and again
                        cur["t"], cur["n"] = now, cur.get("n", 0) + 1
                        tac.log("PK4: %s still in the pike front of %s, pulls again (%d)" % (uid, P["id"], cur["n"]))
                if why is None and not _arb(tac, uid, now):
                    why = "is taken by a higher claim"
            if why:
                _release(tac, m, uid, why, now)
                continue
        wait = hold_m + PW.extra(cur)   # PK5: the stand-off plus 3 m while the pikes are bound
        d = PK._d(PK._p(u), PK._p(P))
        run = d < wait - PK.PK1_GIVE_M
        to = __import__("twai_exitpoint").path(tac, st, u, PW.spot(P, u, wait, cur), now, "PK4", [P["id"]], P)   # ARB7c
        g = CC._move(NAME_BACK if run else NAME_HOLD, uid, to, PK._p(P), run)
        __import__("twai_arbiter").tag(g, "PK4")   # FX3: the meter names PK4, not PK1
        CC._put(groups, gof, uid, g)
        _write(tac, uid, g["name"], now)
        tac.pk1_free.add(uid)   # NR1, MK1, RP1 let it go, PH1 drops a phalanx
        __import__("twai_ladder").note(tac, uid, "PK4", "pull", now)   # LAD1: plan-time R row (record only)
        try:
            tac.notes[uid] = "PK4: pulled back off the pikes %s front (%d m), waits for a flanker" % (
                P["id"], wait - T.CONTACT)
        except Exception:  # noqa
            pass
    for uid in list(m["c0"]):
        if uid not in seen:
            m["c0"].pop(uid, None)


# ---------------------------------------------------------------- executor side (FL1 gate)
def fl1_wait(ex, u, t, st, g, phal):
    """twai_flankrule.gate: a foot flank attacker (attack_from, a phalanx too) inside the front of a free pike unit,
    at least FL1_CONTACT_M away, waits facing it (a halt order) instead of the frontal attack. None: FL1 goes on as
    before. Never raises."""
    if not PK4_ON:
        return None
    try:
        FL = sys.modules.get("twai_flankrule") or __import__("twai_flankrule")
        g, st = g or {}, st or {}
        uid = u["id"]
        if u.get("kind") != "inf" or not g.get("attack_from") or (uid, t["id"]) in (st.get("pk1_ok") or ()):
            return None   # no foot flank attacker, or an own pike at least even with them (PK1: may meet the front)
        pikes = set(st.get("fl1_pike") or ()) | set(st.get("pk1_fronts") or ())
        if t["id"] not in pikes or FL._d(u, t) < FL.FL1_CONTACT_M or not PK._front(t, u):
            return None   # beside or behind the pikes: the straight hit is a side attack (PK1 FREE)
        if phal and FL.bound(st, t, uid, set(g.get("units") or ()) - {uid}):
            return None   # a phalanx skips FL1's bound test: on bound pikes FL1 goes on (frontal) as before
        ex.status[uid] = "PK4: waits facing %s (free pikes)" % t["id"]
        FL._say(ex, uid, st.get("tick") or 0,
                "PK4: %s waits facing %s (free pikes, no frontal attack)" % (uid, t["id"]))
        return ("halt", u["x"], u["z"], math.degrees(math.atan2(t["x"] - u["x"], t["z"] - u["z"])) % 360.0)
    except Exception:  # noqa
        return None
