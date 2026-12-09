"""twai_meleerepeat.py - RP1 (owner 23.11., after game test 20261123_014110): attack orders in melee are repeated, and a
unit whose attack target left the contact turns on the enemy that is still hitting it.

Owner rule A: "Attack orders in melee are from now on repeated every 5 seconds, as long as no new order such as
withdraw or stop pursuing comes." Owner observation C: pikes were attacked from front and rear; the owner pulled the
front attacker away; the pikes just stood while the rear attacker kept hitting them.

Why the repeat is needed: the executor sends an order only when it changed (twai_exec.Executor.changed, called from
Executor.order_lines). An attack with the same target and mode makes no line, so a unit the game stopped in melee
never hears its attack again.

One hook in twai_general2.Commander.tick right after the NR1 gate (and after TP1), before the kick loop:
1. Repeat: an own unit in melee (NR1's measure: an enemy in contact, T.CONTACT, with losses in NR.NR_LOSS_S s or an
   enemy within NR.NR_CLOSE_M) whose order this tick is ("attack", T, mode) with T in contact, and whose last sent
   order is that same attack sent RP1_ATTACK_S or more game seconds ago: ex.last is dropped, so order_lines sends the
   attack again (as the tactician's kick does). One tick is one game second (SPD1), so the 5 s compare raw ticks; at
   fast speed the repeat comes on the first step 5 ticks or more after the last send. Any other order (move, halt,
   withdraw, a new target) is no repeat: the executor sends it as it is.
2. Retarget: an own unit in melee that lost men in RP1_LOSS_S s, whose attack target T was in contact within
   RP1_WAS_S s and is not any more (beyond contact, routing, dead), while another living enemy is in contact: it gets
   ("attack", nearest enemy in contact, mode). The current target is the order of this tick, or for a ("keep",) order
   (NR1d phalanx hold, whose keep drops ex.last) the attack RP1 last saw in ex.last. The retarget holds while that
   enemy stays in contact and T is not back within T.CONTACT - RP1_BACK_M (no swapping at the contact edge).
   Phalanx (guess, owner to confirm): the attack order alone, no phalanx toggle; PH1 sees the new enemy as a frontal
   melee and keeps the phalanx on. A phalanx under NR1d keep gets no 5 s repeat (NR1d: one attack, then keep).
Skipped like NR1: withdrawn, hands-off, PK1 pull back (pk1_free), PT1 tasked units, the hopeless battle; with
NRF1 (twai_noretreat.NRF1_ON, field battles) also NR1's EL4, LH1c and ALN1 releases (twai_noretreat.free_set).
Never raises: on an error it logs once and returns the orders unchanged. Switch RP1_ON (False: the orders untouched).
"""
import twai_noretreat as NR
import twai_plantask as PTX
import twai_tactics as T
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

RP1_ON = True
RP1B_ON = True            # RP1b (owner 24.11.): a retarget never turns a rider onto a braced spear or pike front
#                           (fix 01.12.: and the 5 s repeat is no new charge into a spear front that turned to it)
RP1P_ON = True            # RP1p (owner 01.12.2026, session 20261201_182202): a unit in the NR1d phalanx hold gets its
#                           attack on the front enemy it fights again (each attack order makes it step in and push):
#                           pikes every RP1P_PIKE_S s, hoplites and other phalanxes every RP1_ATTACK_S s; only that
#                           same target, only in its front arc
RP1_ATTACK_S = 10         # owner 01.12.2026 (was 5, owner 23.11.): every unit that stays in melee is pushed again
#                           with its attack every 10 game seconds
RP1P_PIKE_S = 5           # owner 01.12.2026: pikes push every 5 game seconds
RP1X_ON = True            # owner 01.12.2026: no push (repeat) that overextends: a foot unit more than RP1X_AHEAD_M ahead of
#                           its line (median depth of the other line foot units, field battles only) stops pushing
RP1X_AHEAD_M = 15.0       # as LH1 (owner 23.11.): no line member more than 15 m ahead of the line
RP1X_MIN = 2              # at least this many other line foot units make a line to measure against
RP1F_ON = True            # owner 01.12.2026: no repeat for any unit fighting a pike unit's front (never fight pikes
#                           frontally; a repeat would push it deeper into the points)
RP1_LOG_S = 15            # one repeat log line per unit at most this often
RP1_WAS_S = 10            # retarget: the target was in contact within this many seconds ("no longer in contact")
RP1_LOSS_S = NR.NR_LOSS_S # ... and the unit lost men within this span (NR1's melee rule)
RP1_BACK_M = 5.0          # the old target counts as back in contact only within T.CONTACT minus this


def _get(o, i):
    return o[i] if len(o) > i else None


def _mem(tac):
    m = getattr(tac, "_rp1", None)
    if m is None:
        m = {"u": {}, "err": False}
        setattr(tac, "_rp1", m)
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def side(u, e):
    """Where e stands seen from u's facing: front, side or rear."""
    fv = T.facing_vec(u.get("bearing"))
    v = (e["x"] - u["x"], e["z"] - u["z"])
    if fv is None or abs(v[0]) + abs(v[1]) < 1e-6:
        return "front"
    a = T.angle_between(fv, v)
    return "rear" if a >= 120.0 else ("side" if a >= 60.0 else "front")


def spear_front(tac, u, e):
    """RP1b: u is a rider (role cav) and e a spear or pike unit (T.is_spear) whose front faces u (PK1's angle test,
    twai_pikes._front: within PK1_FRONT_DEG of e's bearing; no bearing = not frontal)."""
    if not RP1B_ON or e is None:
        return False
    try:
        import twai_pikes as PK
        db = tac.db
        return T.is_cav(db.role_of(u)) and T.is_spear(db.get(e["type"]) or {}, db.role_of(e)) and PK._front(e, u)
    except Exception:  # noqa
        return False


def is_pike(tac, u):
    """RP1p: u is a real pike unit (twai_pikes.pike: long_pike weapon or pike phalanx ability)."""
    try:
        import twai_pikes as PK
        return bool(PK.pike(tac.db, u["type"]))
    except Exception:  # noqa
        return False


def overextended(tac, st, u):
    """RP1X: metres u stands ahead of its line (median forward depth of the other own line1/line2 foot units, not
    routing) when more than RP1X_AHEAD_M, else None. Field battles only (no city), foot only."""
    if not RP1X_ON or getattr(tac, "city", None) is not None:
        return None
    try:
        import twai_linekeep as LK
        if not LK.foot(tac, u) or u.get("kind") in ("cav", "ranged") or tac.is_general(u):
            return None
        fx, fz = LK.axes(tac)[0]
        dep = sorted(a["x"] * fx + a["z"] * fz for a in st["units"]
                     if a["side"] == "A" and a["id"] != u["id"] and _alive(a) and a.get("kind") not in ("cav", "ranged")
                     and tac.roles.get(a["id"]) in ("line1", "line2") and LK.foot(tac, a) and not tac.is_general(a))
        if len(dep) < RP1X_MIN:
            return None
        n = len(dep)
        med = dep[n // 2] if n % 2 else (dep[n // 2 - 1] + dep[n // 2]) / 2.0
        ahead = u["x"] * fx + u["z"] * fz - med
        return ahead if ahead > RP1X_AHEAD_M else None
    except Exception:  # noqa
        return None


def _over_say(tac, rec, uid, ahead, now):
    if now - rec.get("xlog", -999) >= RP1_LOG_S:
        rec["xlog"] = now
        _log(tac, "RP1x: %s no push, %.0f m ahead of its line (overextended)" % (uid, ahead))


def pike_front(tac, u, e):
    """RP1F: e is a pike unit, u is none and stands in its front arc (twai_pikes._front)."""
    if not RP1F_ON or e is None:
        return False
    try:
        import twai_pikes as PK
        return is_pike(tac, e) and not is_pike(tac, u) and PK._front(e, u)   # pike against pike: the push is fine
    except Exception:  # noqa
        return False


def _pike_push(tac, st, u, e, fighting, tid, mode, rec, now, out):
    """RP1p: u holds in the NR1d keep on target tid. A unit whose target e is alive, in contact, in its front arc, still
    fought and no pike front facing it gets ("attack", tid, mode) every RP1P_PIKE_S s (pikes) or RP1_ATTACK_S s (other
    phalanxes); the keep already dropped ex.last, so the executor sends it. The first keep tick only starts the clock
    (NR1d sent the attack just before)."""
    if not RP1P_ON or not fighting or not _alive(e) or side(u, e) != "front" or pike_front(tac, u, e):
        rec.pop("pk", None)
        return
    ahead = overextended(tac, st, u)
    if ahead is not None:   # RP1x (owner 01.12.): no push out of the line
        rec.pop("pk", None)
        _over_say(tac, rec, u["id"], ahead, now)
        return
    t0 = rec.get("pk")
    if t0 is None or t0[0] != tid:
        rec["pk"] = (tid, now)
        return
    if now - t0[1] < (RP1P_PIKE_S if is_pike(tac, u) else RP1_ATTACK_S):
        return
    rec["pk"] = (tid, now)
    out[u["id"]] = ("attack", tid, mode or "melee")
    if now - rec.get("log", -999) >= RP1_LOG_S:
        rec["log"] = now
        _log(tac, "RP1p: %s %s push: attack %s repeated in the phalanx hold" % (
            u["id"], "pikes" if is_pike(tac, u) else "phalanx", tid))


def _skip(tac, st):
    s = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    s |= set(getattr(tac, "pk1_free", None) or ())
    try:
        s |= PTX.nr_free(tac, st)
    except Exception:  # noqa
        pass
    if getattr(NR, "NRF1_ON", False) and st.get("pa1_field"):   # NRF1: NR1's full free set, field battles only
        try:
            add = NR.free_set(tac, st) - s
            m = _mem(tac)
            for uid in sorted(add - m.get("nrf1", set())):
                _log(tac, "NRF1: %s released (EL4, LH1c or ALN1), RP1 leaves it alone" % uid)
            m["nrf1"] = add
            s |= add
        except Exception:  # noqa
            pass
    return s


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _note(tac, ex, uid, status, note):
    try:
        ex.status[uid] = status
        tac.notes[uid] = "%s; %s" % (note, tac.notes.get(uid) or "-")
    except Exception:  # noqa
        pass


def _unit(tac, ex, st, u, o, rec, foes, now, skip, out):
    uid = u["id"]
    lo = ex.last.get(uid)
    if lo is not None:   # what the game runs: the last sent order (a keep order drops it, the memory stays)
        rec["game"] = (lo[1], _get(lo, 2)) if lo[0] == "attack" else None
    if o is None or uid in skip:
        rec["re"] = None
        return
    if o[0] == "attack":
        tid, mode = o[1], _get(o, 2)
    elif o[0] == "keep" and rec.get("game"):
        tid, mode = rec["game"]
    else:
        rec["re"] = None
        return
    near = NR.touching(u, foes)
    if not near:
        rec["re"] = None
        return
    ids = {e["id"] for e in near}
    seen = rec.setdefault("seen", {})
    for k in [k for k, t in seen.items() if now - t > RP1_WAS_S]:
        seen.pop(k, None)
    if tid in ids:
        seen[tid] = now
    by = st["by_id"]
    new = None
    re = rec.get("re")
    if re and re[1] == tid:   # an earlier retarget away from tid: hold it while its enemy stays in contact
        old = by.get(tid)
        back = _alive(old) and NR._d(NR._p(u), NR._p(old)) <= T.CONTACT - RP1_BACK_M and NR._alt_ok(u, old)
        if re[0] in ids and not back and not spear_front(tac, u, by.get(re[0])):
            new = ("attack", re[0], mode or "melee")
        else:
            rec["re"] = None
    if new is None and tid not in ids and tid in seen and tac.losses(uid, now, RP1_LOSS_S) > 0:
        e = min(near, key=lambda x: NR._d(NR._p(u), NR._p(x)))
        if spear_front(tac, u, e):   # RP1b: no turn onto a braced spear or pike front; the old order stays
            if rec.get("sf") != (tid, e["id"]):
                rec["sf"] = (tid, e["id"])
                _log(tac, "RP1: %s target %s out of contact, no turn on %s (spear front, rider)" % (uid, tid, e["id"]))
            return
        rec["re"] = (e["id"], tid)
        new = ("attack", e["id"], mode or "melee")
        _log(tac, "RP1: %s target %s out of contact, attacks %s in contact (%s)" % (uid, tid, e["id"], side(u, e)))
        _note(tac, ex, uid, "turns on %s in contact (RP1)" % e["id"],
              "RP1: %s left the contact, attacks %s" % (tid, e["id"]))
    if new is not None:
        out[uid] = new
        o, tid, mode = new, new[1], new[2]
    if o[0] == "keep":
        _pike_push(tac, st, u, by.get(tid), tid in ids and NR.fighting(tac, u, now, near), tid, mode, rec, now, out)
        return
    rec.pop("pk", None)
    if o[0] != "attack" or tid not in ids or not NR.fighting(tac, u, now, near):
        return
    lo = ex.last.get(uid)
    if lo is None or lo[0] != "attack" or lo[1] != tid or _get(lo, 2) != mode:
        return   # not sent yet or a different order: order_lines sends it anyway
    if now - ex.sent.get(uid, now) < RP1_ATTACK_S:
        return
    ahead = overextended(tac, st, u)
    if ahead is not None:   # RP1x (owner 01.12.2026): no push out of the line
        _over_say(tac, rec, uid, ahead, now)
        return
    if pike_front(tac, u, by.get(tid)):   # RP1F (owner 01.12.2026): never pushed into a pike front
        if rec.get("pfr") != tid:
            rec["pfr"] = tid
            _log(tac, "RP1: %s attack %s not repeated (pike front)" % (uid, tid))
        return
    rec.pop("pfr", None)
    if spear_front(tac, u, by.get(tid)):   # RP1b fix 01.12.: no repeated charge into a front that turned to the rider
        if rec.get("sfr") != tid:
            rec["sfr"] = tid
            _log(tac, "RP1: %s attack %s not repeated (spear front turned to the rider)" % (uid, tid))
        return
    rec.pop("sfr", None)
    ex.last.pop(uid, None)   # order_lines sends the same attack again (Executor.changed: no last order)
    if now - rec.get("log", -999) >= RP1_LOG_S:
        rec["log"] = now
        _log(tac, "RP1: %s attack %s repeated (in melee)" % (uid, tid))


def apply(tac, ex, st, orders):
    """RP1 hook (twai_general2.Commander.tick after the NR1 gate): the orders with retargets; drops ex.last for an
    attack in melee that is due again. Switch off or no orders: the same dict back, nothing touched."""
    if not RP1_ON or not orders:
        return orders
    m = _mem(tac)
    try:
        now = st["tick"]
        own = [u for u in st["units"] if u["side"] == "A" and u["kind"] != "ship" and _alive(u)]
        foes = [u for u in VI.vis_units(tac, st) if u["side"] == "E" and u["kind"] != "ship" and _alive(u)]
        live = {u["id"] for u in own}
        for k in [k for k in m["u"] if k not in live]:
            m["u"].pop(k, None)
        if getattr(tac, "hopeless", False):
            return orders
        skip = _skip(tac, st)
        out = dict(orders)
        for u in own:
            _unit(tac, ex, st, u, orders.get(u["id"]), m["u"].setdefault(u["id"], {}), foes, now, skip, out)
        return out
    except Exception as e:  # noqa
        if not m["err"]:
            m["err"] = True
            _log(tac, "RP1: error %s: %s, orders unchanged" % (type(e).__name__, e))
        return orders
