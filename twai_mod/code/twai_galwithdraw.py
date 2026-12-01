"""twai_galwithdraw.py - GAL2b (owner idea 01.12.): a gallery crew that does not let go of its gallery after the GAL1
drop line gets a short withdraw, cancelled one tick later by a normal order, in the hope that the unit lets go of its
siege equipment when it withdraws.

Game test 01.12.: the game refused the GAL1 drop ("invalid special ability name"); the crews kept pushing their
galleries. The owner's idea: order withdraw for about 1 s and then cancel it with a normal order. The bridge has no
"withdraw off" call (o=ID,withdraw = unitcontroller:withdraw(true), cap withdraw); a later normal order should replace it.

Rules (switch GAL2B_ON; only while the bridge reports cap withdraw):
1. Start: twai_galdrop._watch sees a crew still move its gallery after a drop line (the point where GAL1 would send the
   next drop line or give up, so also when cap drop went away or the drop failed), or, without cap drop, a crew that
   SE2 frees at an open gate or at the end of the assault holds its gallery (no_drop registers a GAL1 watch record
   for it, no drop line). One line o=<id>,withdraw, at most one try per crew per battle. Not for a unit in
   tac.hands_off, tac.withdrawn or tac.retreating.
2. Cancel on the next tick (tick, called from twai_galdrop.lines every siege attack tick): the unit leaves
   tac.hands_off again (the commander puts every unit with a withdraw line there, "absolute flight", and drops all its
   later lines), then o=<id>,move,<x>,<z>,walk to where it stands now (its last known place when this tick's state
   lacks it: a lost cancel would lose the unit).
3. Guard: a cancel that worked leaves the unit standing. GAL2B_GUARD_S after a cancel: moved at most GAL2B_AWAY_M =
   tac.kick (the executor sends the unit's own order again); more = still withdrawing, the cancel again
   (GAL2B_RECANCEL times at most, then the kick anyway). The kick comes only after the guard, so the unit's own order
   (for example back to the staging line, towards our map edge) never looks like a withdraw.
4. While the withdraw, the cancel and the guard are pending GAL1 does not judge the crew; after the kick its watch
   starts again from the gallery position then (t, p of the GAL1 watch record). Result lines when GAL1 closes it.
State: sa.gal2b. Never raises. Logs start with "GAL2b:"."""
import math

GAL2B_ON = True
GAL2B_GUARD_S = 3        # check this long after a cancel whether the unit still withdraws
GAL2B_AWAY_M = 10.0      # moved more than this since the cancel: still withdrawing
GAL2B_RECANCEL = 3       # cancel orders again at most


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(sa):
    m = getattr(sa, "gal2b", None)
    if m is None:
        m = sa.gal2b = {"rec": {}, "err": False}
    return m


def _log(sa, text):
    sa.tac.log("GAL2b: " + text)


def _err(sa, e, where):
    try:
        m = _mem(sa)
        if not m["err"]:
            m["err"] = True
            _log(sa, "error %s: %s (%s)" % (type(e).__name__, e, where))
    except Exception:
        pass


def can(sa):
    """GAL2b on and the bridge has the withdraw call (cap withdraw)."""
    tac = sa.tac
    return GAL2B_ON and bool(getattr(tac, "cap", None)) and bool(tac.cap("withdraw"))


def _blocked(tac, uid):
    return any(uid in (getattr(tac, k, None) or ()) for k in ("hands_off", "withdrawn", "retreating"))


def _pos(tac, uid):
    """(last known position or None, True when it is from this tick) from tac.poshist."""
    ph = (getattr(tac, "poshist", None) or {}).get(uid) or []
    if not ph:
        return None, False
    return (ph[-1][1], ph[-1][2]), ph[-1][0] == getattr(tac, "tick", None)


def moves(sa, m, uid, w, veh, now):
    """Hook in twai_galdrop._watch where a crew still moves its gallery after a drop line. True = GAL2b sends the
    withdraw now (GAL1 skips the crew), False = GAL1 goes on (its next drop line or its closing line)."""
    if not GAL2B_ON:
        return False
    try:
        g2 = _mem(sa)
        r = g2["rec"].get(uid)
        if r is not None:
            if not r["said"] and r["i"] == w["i"]:
                r["said"] = True
                _log(sa, "%s still holds gallery v%d after withdraw" % (uid, w["i"]))
            return False
        if not can(sa) or _blocked(sa.tac, uid):
            return False
        g2["rec"][uid] = {"i": w["i"], "stage": "wd", "t0": now, "tc": None, "pc": None, "n": 0,
                          "based": False, "said": False, "uid": uid}
        m["lines"].append("o=%s,withdraw" % uid)
        _log(sa, "%s withdraw to let go of gallery v%d" % (uid, w["i"]))
        return True
    except Exception as e:      # never let GAL2b break GAL1
        _err(sa, e, "no withdraw for this crew")
        return False


def pending(sa, uid, w, veh, now):
    """Hook at the top of the GAL1 watch loop: True while the withdraw, the cancel or the guard is pending (GAL1 does
    not judge the crew); after the kick the GAL1 watch starts again from the gallery position now."""
    try:
        r = (getattr(sa, "gal2b", None) or {}).get("rec", {}).get(uid)
        if r is None or r["i"] != w["i"]:
            return False
        if r["stage"] in ("wd", "cancel"):
            return True
        if not r["based"]:
            r["based"] = True
            v = veh.get(w["i"])
            w["t"] = now
            if v is not None:
                w["p"] = (v["x"], v["z"])
        return False
    except Exception as e:
        _err(sa, e, "GAL1 judges the crew")
        return False


def over(sa, uid, w, let_go):
    """Hook where GAL1 closes a watch record after its 30 s: the result of the withdraw try."""
    try:
        r = (getattr(sa, "gal2b", None) or {}).get("rec", {}).get(uid)
        if r is None or r["i"] != w["i"] or r["said"]:
            return
        r["said"] = True
        if let_go:
            _log(sa, "%s let go of gallery v%d by withdraw" % (uid, w["i"]))
        else:
            _log(sa, "%s: unclear whether gallery v%d was let go by withdraw" % (uid, w["i"]))
    except Exception as e:
        _err(sa, e, "no result line")


def no_drop(sa, m, se2, veh, own, now, why):
    """Hook in twai_galdrop._step when the bridge has no drop call: SE2 frees its crews at an open gate or at the end
    of the assault without a line. A crew that holds its gallery gets a GAL1 watch record (no line): when the gallery
    still moves with it, moves() sends the withdraw."""
    try:
        if not can(sa) or not (sa.open_gates or sa.phase not in ("assault", "breach")):
            return
        import twai_galdrop as GD     # lazy: twai_galdrop imports this module
        for g in sorted(se2["gal"].values(), key=lambda x: x["i"]):
            uid = g.get("uid")
            if uid is None or uid not in own or g.get("state") in ("done", "drop") or uid in m["watch"]:
                continue
            dg = GD._gap(m, g, veh)
            hold = GD._hold_m(sa, g)
            v = veh.get(g["i"])
            if dg is None or dg > hold or v is None:
                continue
            m["watch"][uid] = {"i": g["i"], "tries": 0, "t": now, "p": (v["x"], v["z"]), "why": why, "hold": hold}
            _log(sa, "%s holds gallery v%d and the bridge has no drop call: watched, withdraw if it pushes it on"
                 % (uid, g["i"]))
    except Exception as e:
        _err(sa, e, "no watch without cap drop")


def _cancel(sa, tac, m, uid, r, p, now):
    hof = getattr(tac, "hands_off", None)
    if hof is not None:
        hof.discard(uid)        # the commander's "absolute flight" mark of the withdraw line
    m["lines"].append("o=%s,move,%.1f,%.1f,walk" % (uid, p[0], p[1]))
    r.update({"stage": "cancel", "tc": now, "pc": p})


def _kick(tac, r):
    kick = getattr(tac, "kick", None)
    if kick is not None:
        kick.add(r["uid"])      # the executor sends the unit's own order again
    r["stage"] = "done"


def tick(tac, m):
    """Every siege attack tick from twai_galdrop.lines (before its lines leave): the cancel one tick after the
    withdraw, the still-withdrawing guard, the kick once the unit stands. Never raises."""
    try:
        sa = getattr(tac, "siege_attack", None)
        g2 = getattr(sa, "gal2b", None)
        if not g2 or not g2["rec"]:
            return
        now = getattr(tac, "tick", 0) or 0
        for uid, r in sorted(g2["rec"].items()):
            st = r["stage"]
            if st in ("done", "gone") or (st == "wd" and now <= r["t0"]):
                continue
            p, fresh = _pos(tac, uid)
            if p is None:
                r["stage"] = "gone"
                _log(sa, "%s is gone before the withdraw was cancelled (no position known)" % uid)
                continue
            if st == "wd":
                _cancel(sa, tac, m, uid, r, p, now)
                _log(sa, "%s cancel withdraw%s" % (uid, "" if fresh else " (to its last known place)"))
                continue
            if not fresh:
                r["stage"] = "gone"
                _log(sa, "%s is gone after the cancel (left the field, dead or routed)" % uid)
                continue
            if now - r["tc"] < GAL2B_GUARD_S:
                continue
            moved = _d(p, r["pc"])
            if moved <= GAL2B_AWAY_M:
                _kick(tac, r)
                continue
            if r["n"] >= GAL2B_RECANCEL:
                _log(sa, "%s keeps withdrawing after %d cancel orders: its own order goes out" % (uid, r["n"] + 1))
                _kick(tac, r)
                continue
            r["n"] += 1
            dt = now - r["tc"]
            _cancel(sa, tac, m, uid, r, p, now)
            _log(sa, "%s still withdrawing (%.0f m in %d s): cancel again (%d of %d)"
                 % (uid, moved, dt, r["n"], GAL2B_RECANCEL))
    except Exception as e:      # never let GAL2b break the order lines
        try:
            _err(tac.siege_attack, e, "GAL2b skips this tick")
        except Exception:
            pass
