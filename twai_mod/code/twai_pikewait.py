"""twai_pikewait.py - PK5 (rebuild package 10, owner answers A2b and E of 04.12.2026): the owner's pike rule for our
non-pike foot at an enemy pike or phalanx front. PK4 (twai_pikeback.apply) asks it; it changes only PK4's decisions.

Owner rule (ARCHITECTURE_TARGET section 12, A2b and E):
- The pikes are not bound at all: keep away from the pike front (PK4 pull back, as today; a due flanker keeps PK4's
  today rule, it is no binder yet).
- The pikes are bound in their flank or rear by our units (PK4's _hitter: an own non-missile unit in contact with P
  outside P's 60 deg front): our unit stays at PK4's stand-off (PK._spot at T.CONTACT + twai_pikepin.off(), the
  centre distance PK._d) PLUS PK5_EXTRA_M and waits there facing P (no attack into the front, no walking away).
  Today PK4 kept a front grinder in the melee (new grinder) or sent it back in (running pull) when a hitter appeared.
- The pikes turn (P's front, twai_pikes._front, no longer covers our waiting unit while its binder is still in contact
  with P): our unit attacks the now open flank with PK1's flank attack order (PK._att "flank", attack_from flank);
  OS1 (later in Tactician.step) and the executor's flank_point pick the free side, as for every flank attack.
- Already in a frontal melee with P and winning: it stays in (no PK4 pull, not in tac.pk1_free, so NR1 keeps it).
  Winning (stricter than MK1's "not losing", which kept the KNOWN_FIXES PK4 grind): twai_mayleave.losing() gives no
  MK1 and no H4 losing verdict, the enemy lost more than max(MK1_LOSS_MEN, our losses) men in MK1_LOSS_S (the mirror
  of MK1's losing rule), and the MK1 ratio is at least MK1_RATIO. No loss history (0 to 0): not winning, PK4 pulls.
  Turn hysteresis: the flank attack starts outside P's 60 deg front and ends only inside PK5_BACK_DEG (45 deg).
  Grid: Tactician.step rounds every target to 5 m; spot() picks the first grid point at least the stand-off plus
  PK5_EXTRA_M from P, so the rounded order keeps the 3 m.
Inputs (WV1): contact and the losing measure are beliefs; bearing, front sector, men losses and the stand-off are facts.
Field only by its caller (PK4 runs in Tactician.step's field group path; st["pa1_field"] is set right after it).
State tac._pk5. Log "PK5:". Never raises (an error: logged once, PK4 goes on as today). Switch PK5_ON.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import sys

PK5_ON = True             # PK5 (owner A2b, E 04.12.): bound pikes: wait off their front, flank them when they turn
PK5_EXTRA_M = 3.0         # owner E: the wait spot is PK4's stand-off plus this many metres, measured as PK4 does
PK5_SAY_S = 10            # the same log line for a unit at most this often
PK5_FLANK_GAP_S = 2       # a flank attack not renewed this long (unit skipped by PK4) is dropped
PK5_BACK_DEG = 45.0       # chosen by us (hysteresis): a flank attack ends only when u is this close to P's facing
#                           (the turn starts at twai_pikes.PK1_FRONT_DEG 60), so a unit at the edge does not flip
PK5_GRID_M = 5.0          # Tactician.step rounds every group target to this grid (the wait spot must survive it)


from twai_unitq import mod_get as _mod
from twai_unitq import say_every as _say_every   # P2b B say
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_pk5", now, lambda: {"tick": None, "flank": {}, "stay": {}, "said": {}, "err": False})


def _say(tac, m, key, now, text):
    _say_every(tac, m, key, now, text, PK5_SAY_S)


def _err(tac, e):
    try:
        m = tac.__dict__.get("_pk5") or {}
        if not m.get("err"):
            m["err"] = True
            tac.log("PK5 error: %s, PK4 goes on as today" % e)
    except Exception:  # noqa: BLE001
        pass


def extra(cur):
    """Metres PK5 adds to PK4's stand-off for a running pull: PK5_EXTRA_M while its pikes are bound, else 0."""
    return PK5_EXTRA_M if PK5_ON and (cur or {}).get("b") else 0.0


def spot(P, u, wait, cur):
    """PK4's move target: PK._spot(P, u, wait) as today; while the pikes are bound (cur["b"]) the first PK5_GRID_M
    grid point on the line away from P whose centre distance from P is at least wait, so Tactician.step's rounding
    cannot pull the wait spot back inside the stand-off plus PK5_EXTRA_M."""
    PK = _mod("twai_pikes")
    if not (PK5_ON and (cur or {}).get("b")):
        return PK._spot(P, u, wait)
    g = PK5_GRID_M
    for i in range(0, 4 * int(g) + 1):   # 0.5 m steps up to 2 grid cells beyond the spot
        x, z = PK._spot(P, u, wait + 0.5 * i)
        r = (round(x / g) * g, round(z / g) * g)
        if PK._d(r, PK._p(P)) >= wait - 1e-6:
            return r
    return PK._spot(P, u, wait)


def winning(tac, u, P, foes, now):
    """(winning, why) for u in frontal melee with P: losing() of ARB7a (MK1 and H4 verdicts) made stricter."""
    near = [e for e in foes if not TRIP.rt(e, "T01-384", "twai_pikewait.winning") and tac.contacts(u, [e])] or [P]
    lo, MK = _mod("twai_mayleave").losing(tac, u, near, foes, now), _mod("twai_meleekeep")
    r = lo.get("ratio")
    ok = not lo["mk1"][0] and not lo.get("h4") and lo["his"] > max(MK.MK1_LOSS_MEN, lo["mine"]) \
        and r is not None and r >= MK.MK1_RATIO   # the mirror of MK1's losing rule: one man more is no winner
    return ok, "%d men lost to his %d, ratio %s" % (lo["mine"], lo["his"], "-" if r is None else "%.2f" % r)


def ask(tac, own, u, P, foes, now):
    """PK4 asks for a new front grinder u of P (after the grace): "stay" (frontal and winning: keeps fighting), the id
    of an own unit binding P in its flank or rear (wait at the stand-off plus PK5_EXTRA_M), or None (PK4 as today)."""
    if not PK5_ON:
        return None
    try:
        if stay(tac, u, P, foes, now):
            return "stay"
        w = _mod("twai_pikeback")._hitter(tac, own, u, P)
        return w["id"] if w is not None else None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def stay(tac, u, P, foes, now):
    """True when u, in frontal melee with P, is winning (it stays in; PK4 starts no pull and ends a running one while
    u is still in contact: the loss window needs MK1_LOSS_S of history, longer than PK4's 2 s grace). Logs it."""
    if not PK5_ON:
        return False
    try:
        m = _mem(tac, now)
        win, why = winning(tac, u, P, foes, now)
        if not win:
            m["stay"].pop(u["id"], None)
            return False
        m["stay"][u["id"]] = (P["id"], now)
        _say(tac, m, ("stay", u["id"], P["id"]), now, "PK5: %s stays in the frontal melee with the pikes %s "
             "(winning: %s)" % (u["id"], P["id"], why))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def _binds(tac, b, P):
    return b is not None and tac.alive(b) and not TRIP.rt(b, "T01-385", "twai_pikewait._binds") and bool(tac.contacts(b, [P]))


def binder(tac, st, own, u, P, cur, now, hold_m):
    """Running PK4 pull of u off P: keeps cur["b"] while that unit is still in contact with P (any side: after the
    turn it stands in P's new front), else takes a new hitter (side or rear contact). Logs a new wait. Returns the
    binder id or None (PK5 off: None, PK4 as today)."""
    if not PK5_ON:
        return None
    try:
        m = _mem(tac, now)
        by = st.get("by_id") or {}
        b = cur.get("b")
        if not _binds(tac, by.get(b), P):
            w = _mod("twai_pikeback")._hitter(tac, own, u, P)
            b = w["id"] if w is not None else None
        if b and b != cur.get("b"):
            _say(tac, m, ("wait", u["id"], P["id"], b), now, "PK5: %s waits %d m off the front of the pikes %s "
                 "(%s binds them in their side or rear): no attack into the front" % (
                     u["id"], hold_m + PK5_EXTRA_M - _mod("twai_tactics").CONTACT, P["id"], b))
        cur["b"] = b
        return b
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def _flank_group(tac, uid, P, groups, gof, now, why):
    PK, CC = _mod("twai_pikes"), _mod("twai_cavcycle")
    g = PK._att("flank (PK5)", uid, P, **PK.FLANK)   # PK1's flank attack order; OS1 and flank_point pick the side
    _mod("twai_arbiter").tag(g, "PK5")
    CC._put(groups, gof, uid, g)
    try:
        PK._acl().write(tac, uid, "PK1", g["name"], now)
    except Exception:  # noqa: BLE001
        pass
    try:
        tac.notes[uid] = "PK5: attacks the open flank of the pikes %s (%s)" % (P["id"], why)
    except Exception:  # noqa: BLE001
        pass
    return g


def turned(tac, u, P, b, groups, gof, now, ok):
    """Running PK5 wait of u off P whose front no longer covers u while b still binds P: the pikes turned, u attacks
    the open flank (True; PK4 drops its pull). ok: PK4's arbiter test (a higher claim keeps the unit). False: PK4
    as today."""
    if not PK5_ON or not b or not ok:
        return False
    try:
        m = _mem(tac, now)
        m["flank"][u["id"]] = {"P": P["id"], "b": b, "t": now, "seen": now}
        _flank_group(tac, u["id"], P, groups, gof, now, "turned to %s" % b)
        tac.log("PK5: %s attacks the open flank of the pikes %s (they turned to %s)" % (u["id"], P["id"], b))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def flank_keep(tac, st, u, by, groups, gof, now, arb):
    """Each tick before PK4 judges u: a running PK5 flank attack is renewed (True: PK4 skips u). It ends when P routs
    or is gone, a higher claim takes u (arb(), PK4's arbiter test, False) or u stands in P's front again; then, if
    the binder still holds P and u is not in contact, (P id, binder id) for PK4 to start the wait again; else None
    (PK4 as today)."""
    if not PK5_ON:
        return None
    try:
        m = _mem(tac, now)
        f = m["flank"].get(u["id"])
        if f is None:
            return None
        P = by.get(f["P"])
        PK = _mod("twai_pikes")
        if now - f["seen"] > PK5_FLANK_GAP_S:
            m["flank"].pop(u["id"], None)
            return None
        ok = arb()
        why = None if P is not None else "the pikes %s rout or are gone" % f["P"]
        if why is None and not ok:
            why = "is taken by a higher claim"
        a = PK._off(P, u) if P is not None else None
        if why is None and a is not None and a < PK5_BACK_DEG:   # hysteresis: back only well inside P's front
            why = "stands in the front of the pikes %s again" % P["id"]
        if why is None:
            f["seen"] = now
            _flank_group(tac, u["id"], P, groups, gof, now, "turned to %s" % f["b"])
            return True
        m["flank"].pop(u["id"], None)
        _say(tac, m, ("fend", u["id"]), now, "PK5: %s ends its flank attack: %s" % (u["id"], why))
        sb = (st.get("by_id") or {}).get(f["b"])
        if P is not None and ok and _binds(tac, sb, P) and not tac.contacts(u, [P]):
            return P["id"], f["b"]
        return None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def stays(tac, now):
    """{uid: pike id} judged frontal and winning this tick (LAD2's NR1 vs PK4 row reads it)."""
    m = tac.__dict__.get("_pk5") or {}
    return dict((uid, v[0]) for uid, v in (m.get("stay") or {}).items() if v[1] == now)
