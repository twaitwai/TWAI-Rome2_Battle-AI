"""twai_lostcheck.py - LOST1: the battle is declared lost earlier, by signs (owner 25.11.).

Game test 20261124_155201 battle 1: the CMD5c gate (balance <= 35, own free power <= 10 %, losses >= the GU profile's
loss_min) kept the general on the field at 77 to 85 % losses with a balance of 38 to 49. The owner wants it earlier.

Lost when at least LOST1_SIGNS of these signs hold for LOST1_HOLD_S game seconds in a row, or at once when the own
losses (dead or gone + routing, GU1 own_losses) reach LOST1_LOSS_ALL:
  1 balance of power at or below LOST1_BAL_MAX and lower than LOST1_FALL_S seconds ago (twai_verdict history);
  2 own losses per minute more than LOST1_RATE_X times his (twai_verdict 60 s rates, own at least VD.RATE_MIN);
  3 lines broken (the CMD5c test _lines_broken) or more than half of line 1 routing or gone;
  4 routing plus dead or gone at least LOST1_GONE_PCT percent of the own army;
  5 his free power (fighting, not in contact) above all own power still fighting (absolute power, not percent);
  6 most own fighting units wavering or worse (H1 level 4+ or break score in the "near break" band or above);
  7 own general wavering (H1 level 4+), bound in melee and losing (twai_relief2.losing), below LOST1_GEN_MEN of his
    start men, routing or gone;
  8 (info only since owner 08.12., not counted) his free riders can hunt routers (Tactician.is_free_cav).
The signs path also needs own losses >= the GU profile's loss_min (field 40 %, owner 08.12.; routing counts half, see
GU1 own_losses) and the own stat balance (twai_verdict, from unit power) <= LOST1_OWN_BAL. Veto: own general alive and
fighting with the balance at or above LOST1_OWN_BAL.

Only where CMD5c decides lost (field-like battles, no hold profile, phase engage or pursuit): twai_cmdbig._lost checks
those gates before it calls check(). What follows "lost" is unchanged (CMD5c sets tac.hopeless, GU withdraw path).
Switch LOST1_ON off: the old CMD5c gate. Logs "LOST1: lost (signs: ...) for 20 s" and once per LOST1_SAY_S
"LOST1: not lost (2 signs: ...)" while at least one sign holds.
"""
import sys

import twai_morx as MX   # MORX (e): score_off, the break score for an off-map decision

LOST1_ON = True
LOST1_SIGNS = 3          # owner 25.11.: this many signs at once ...
LOST1_HOLD_S = 45        # ... for this many game seconds = lost (owner 08.12.: 20 -> 45)
LOST1_LOSS_ALL = 75.0    # owner 25.11.: own losses (percent of the own starting power) at or above = lost at once
LOST1_OWN_BAL = 45.0     # owner 08.12.: the signs path needs the own stat balance at or below this; the general veto at or above it
LOST1_BAL_MAX = 40.0     # sign 1: balance of power at or below ...
LOST1_FALL_S = 30        # ... and lower than this many seconds ago
LOST1_RATE_X = 2.0       # sign 2: own losses per minute more than this many times his
LOST1_GONE_PCT = 50.0    # sign 4: routing + dead or gone at or above this percent of the own army
LOST1_WAVER_LEVEL = 4    # sign 6/7: H1 level "wavering" or worse
LOST1_WAVER_SCORE = 70   # sign 6: H1 break score band "near break" or worse
LOST1_GEN_MEN = 0.30     # sign 7: own general below this share of his start men
LOST1_RIDERS_N = 1       # sign 8: this many free enemy riders
LOST1_SAY_S = 30         # "not lost" line at most this often
LOST1B_ON = True         # GT2 (game test 20261129_172557 battle 2, chosen by us, owner rule: the power ratio of the units
                         # that really take part decides a withdraw): the signs path is vetoed while the own fresh units
                         # hold LOST1B_RATIO of his power that can fight them (the fresh pike and hoplite block, 406 men
                         # and never in melee, was withdrawn at balance 40 because the riders, the general and line 2
                         # had lost); the 75 % rule (LOST1_LOSS_ALL) and the GU1 profile stay
LOST1B_FRESH = 0.8       # chosen by us: an own unit with at least this share of its start men is fresh (and not routing,
                         # not wavering, not the general)
LOST1B_RATIO = 0.7       # owner 08.12. (was 0.8; chosen by us 0.8): fresh power at least this times his counted power = not lost
LOST1B_PHALANX = 0.5     # chosen by us: when pikes and hoplites give at least this share of the fresh power, his riders
                         # do not count (riders never charge a closed phalanx front: FL1c, PIKE1, owner phalanx rules)


from twai_unitq import mod_or_none as _mod


def _mem(m):
    r = m.get("lost1")
    if not isinstance(r, dict):
        r = m["lost1"] = {"t0": None, "said": None}
    return r


def _ind(tac, st):
    v = tac.verdict
    return v.ind or v.measure(tac, st)


def _bal_then(tac, now, side="A"):
    """Balance LOST1_FALL_S or more seconds ago (twai_verdict history), None without history that old.
    side "E" (PU2 fix 14.12.): his balance, 100 minus the history value."""
    old = [h for h in getattr(tac.verdict, "hist", None) or () if now - h[0] >= LOST1_FALL_S]
    return (old[-1][3] if side == "A" else 100.0 - old[-1][3]) if old else None


def _side(tac, st, side):
    """(units of this side the tactician knows, units of the other side it knows). A: own and foes as always. E (PU2 fix
    14.12., the player): what the AI sees of him (foes) and the AI units (own)."""
    return (tac.own(st), tac.foes(st)) if side == "A" else (tac.foes(st), tac.own(st))


def _abs_free(side):
    """Absolute free power of one side (free and fight are percent of the same starting power)."""
    fight = side.get("fight") or 0.0
    return (side.get("power") or 0.0) * (side.get("free") or 0.0) / fight if fight > 0 else 0.0


def signs(tac, st, board, m, now, why, side="A", ind=None):
    """List of the sign texts that hold this tick. why: the CMD5c lines broken text or None. side "E" (PU2 fix 14.12.):
    the signs for the player, ind = his mirrored indicators; sign 3 (own CMD1 board) is skipped, sign 8 is info only."""
    VD, GU, CS = _mod("twai_verdict"), _mod("twai_giveup"), _mod("twai_combatstate")
    ind = ind if ind is not None else _ind(tac, st)
    own, foe = ind.get("own") or {}, ind.get("foe") or {}
    out = []
    info = []
    bal = ind.get("balance")
    then = _bal_then(tac, now, side)
    if bal is not None and bal <= LOST1_BAL_MAX and then is not None and bal < then:
        out.append("balance %.0f falling" % bal)
    ro, rf = ind.get("rate_own") or 0.0, ind.get("rate_foe") or 0.0
    rmin = getattr(VD, "RATE_MIN", 2.0)
    if ro >= rmin and ro > LOST1_RATE_X * max(rf, rmin):
        out.append("losses %.1fx his" % (ro / max(rf, rmin)))
    if side == "A":   # sign 3 needs the own CMD1 board: not for the player
        alive = {u["id"] for u in st.get("units") or () if u.get("side") == "A" and (u.get("men") or 0) > 0
                 and not u.get("routing")}
        l1 = m.get("l1") or set()
        if why:
            out.append(why)
        elif l1 and 2 * len([k for k in l1 if k not in alive]) > len(l1):
            out.append("half of line 1 routing or gone")
    gone = GU.own_losses(ind) if own else 0.0
    if gone >= LOST1_GONE_PCT:
        out.append("routing and gone %.0f %%" % gone)
    if foe and own and _abs_free(foe) > (own.get("power") or 0.0):
        out.append("his free power above all own fighting power")
    h1 = getattr(tac, "h1", None)
    mine, foes = _side(tac, st, side)
    if h1 is not None and mine:
        bad = [u for u in mine if (h1.level(u["id"]) or 0) >= LOST1_WAVER_LEVEL
               or (MX.score_off(tac, u["id"]) or 0) >= LOST1_WAVER_SCORE]   # MORX (e): game rout signal for the memory part
        if 2 * len(bad) > len(mine):
            out.append("most units wavering (%d of %d)" % (len(bad), len(mine)))
    g = _general(tac, st, ind, h1, now, side)
    if g:
        out.append(g)
    routers = [u for u in st.get("units") or () if u.get("side") == "A" and u.get("routing") and (u.get("men") or 0) > 0]
    riders = [e["id"] for e in foes if e.get("kind") == "cav" and _free_cav(tac, e, mine)] if routers and side == "A" else []
    if len(riders) >= LOST1_RIDERS_N:
        (info if _f() else out).append("his free riders (%s) can hunt" % ", ".join(riders[:3]))   # owner 08.12.: info only, no sign
    return out


def _f():
    """The LOST1 fix switch (twai_giveup.LOST1F_ON, owner 08.12.)."""
    return getattr(_mod("twai_giveup"), "LOST1F_ON", True)


def general_veto(tac, st, bal, side="A"):
    """Owner 08.12.: text when our general is alive and fighting (in the battle, not routing) and the own stat balance
    is at or above LOST1_OWN_BAL, else None. Never raises. side "E" (PU2 fix 14.12.): his general, bal = his balance."""
    try:
        if bal is None or bal < LOST1_OWN_BAL:
            return None
        for u in st.get("units") or ():
            if u.get("side") == side and u.get("kind") != "ship" and tac.is_general(u) and (u.get("men") or 0) > 0 \
                    and not u.get("routing"):
                return "general %s alive and fighting, balance %.0f" % (u["id"], bal)
    except Exception:  # noqa: BLE001
        pass
    return None


def _free_cav(tac, e, own):
    try:
        return tac.is_free_cav(e, own)
    except Exception:  # noqa: BLE001  (unit without a json row)
        return False


def _general(tac, st, ind, h1, now, side="A"):
    """Sign 7 text or None."""
    gens = [u for u in st.get("units") or () if u.get("side") == side and u.get("kind") != "ship"
            and (u.get("men") or 0) > 0 and tac.is_general(u)]
    if not gens:
        return "own general gone" if (ind.get("own") or {}).get("general_had") else None
    u = gens[0]
    if u.get("routing"):
        return "own general routing"
    if u["men"] < LOST1_GEN_MEN * ((getattr(tac, "init_men", None) or {}).get(u["id"]) or u["men"]):
        return "own general below %d %% men" % round(100 * LOST1_GEN_MEN)
    if h1 is not None and (h1.level(u["id"]) or 0) >= LOST1_WAVER_LEVEL:
        return "own general wavering"
    near = tac.contacts(u, _side(tac, st, side)[1])
    R2 = _mod("twai_relief2")
    if near and R2 is not None:
        try:
            if R2.losing(tac, u, near, now)[0]:
                return "own general bound and losing"
        except Exception:  # noqa: BLE001
            pass
    return None


def _phalanx(tac, u):
    try:
        LK = _mod("twai_linekeep")
        return bool(LK.is_pike(tac, u) or _mod("twai_pikewall").is_hoplite(tac, u))
    except Exception:  # noqa: BLE001
        return False


def fresh_veto(tac, st, side="A"):
    """GT2 LOST1b: the veto text when the own fresh units hold LOST1B_RATIO of his power that can fight them, else
    None. Fresh: own land units, not the general, not routing, not wavering (H1 level LOST1_WAVER_LEVEL), men at least
    LOST1B_FRESH of the start men (Tactician.init_men). His power: his known units (VIS1 view), not routing; his riders
    left out when pikes and hoplites give LOST1B_PHALANX of the fresh power. Never raises (None). side "E" (PU2 fix
    14.12.): the player's fresh units against the AI units."""
    try:
        h1 = getattr(tac, "h1", None)
        init = getattr(tac, "init_men", None) or {}
        fresh = []
        for u in st.get("units") or ():
            if u.get("side") != side or u.get("kind") == "ship" or u.get("routing") or not (u.get("men") or 0) > 0:
                continue
            if tac.is_general(u) or (h1 is not None and (h1.level(u["id"]) or 0) >= LOST1_WAVER_LEVEL):
                continue
            if u["men"] >= LOST1B_FRESH * float(init.get(u["id"]) or u["men"]):
                fresh.append(u)
        if not fresh:
            return None
        fp = sum(max(0.0, float(tac.power(u))) for u in fresh)
        php = sum(max(0.0, float(tac.power(u))) for u in fresh if _phalanx(tac, u))
        VI = _mod("twai_enemyview")
        his = (VI.known(tac, st) if VI is not None and getattr(VI, "VIS1_ON", False) else tac.foes(st)) if side == "A" \
            else tac.own(st)
        his = _mod("twai_fullarmy").all_his(st, his) if side == "A" else his   # ARMY1 rule: hidden units count
        his = [e for e in his if e.get("side") != side and e.get("kind") != "ship" and not e.get("routing")
               and (e.get("men") or 0) > 0]
        no_riders = fp > 0 and php >= LOST1B_PHALANX * fp
        counted = [e for e in his if not (no_riders and _rider(tac, e))]
        hp = sum(max(0.0, float(tac.power(e))) for e in counted)
        if fp <= 0 or fp < (LOST1B_RATIO if _f() else 0.8) * hp:
            return None
        return "fresh %s (power %d) against his %s %s (%d), ratio %s, needs %.1f" % (
            ", ".join(u["id"] for u in fresh), round(fp), "foot" if no_riders else "units",
            ", ".join(e["id"] for e in counted) or "-", round(hp), "%.2f" % (fp / hp) if hp > 0 else "inf",
            LOST1B_RATIO)
    except Exception:  # noqa: BLE001
        return None


def _rider(tac, e):
    try:
        return e.get("kind") == "cav" or tac.db.role_of(e) in ("shock_cav", "melee_cav", "missile_cav", "chariot",
                                                                "elephant", "general")
    except Exception:  # noqa: BLE001
        return e.get("kind") == "cav"


def check(tac, st, board, m, now, why):
    """twai_cmdbig._lost hook. (why, balance, losses): why is the lost reason, None while not lost."""
    GU = _mod("twai_giveup")
    r = _mem(m)
    ind = _ind(tac, st)
    bal = ind.get("balance", 50.0)
    loss = GU.own_losses(ind) if ind.get("own") else 0.0
    if loss >= LOST1_LOSS_ALL:
        tac.log("LOST1: lost (losses %.0f %% at or above %.0f %%)" % (loss, LOST1_LOSS_ALL))
        return "losses %.0f %% at or above %.0f %%" % (loss, LOST1_LOSS_ALL), bal, loss
    s = signs(tac, st, board, m, now, why)
    own_bal = bal if bal is not None else 50.0
    if len(s) < LOST1_SIGNS or loss < GU.profile(tac)["loss_min"] or (_f() and own_bal > LOST1_OWN_BAL):
        r["t0"] = None
        if s and (r["said"] is None or now - r["said"] >= LOST1_SAY_S):
            r["said"] = now
            tac.log("LOST1: not lost (%d sign%s: %s; losses %.0f %%)" % (len(s), "" if len(s) == 1 else "s",
                                                                    ", ".join(s), loss))
        return None, bal, loss
    v = fresh_veto(tac, st) if LOST1B_ON else None   # GT2 LOST1b: the units that really take part decide
    v = v or (general_veto(tac, st, bal) if _f() else None)
    if v:
        r["t0"] = None
        if r.get("said_b") is None or now - r["said_b"] >= LOST1_SAY_S:
            r["said_b"] = now
            tac.log("LOST1: not lost (%d signs: %s; but %s)" % (len(s), ", ".join(s), v))
        return None, bal, loss
    r["t0"] = now if r["t0"] is None else r["t0"]
    if now - r["t0"] < (LOST1_HOLD_S if _f() else 20):
        return None, bal, loss
    tac.log("LOST1: lost (signs: %s) for %d s" % (", ".join(s), now - r["t0"]))
    return "signs: " + ", ".join(s), bal, loss


def mirror_lost(tac, st, ind_m, mem, now):
    """PU2 fix 14.12. (owner 14.12.): the same LOST1 rules with the sides swapped = is the battle lost for the PLAYER?
    ind_m: the verdict indicators mirrored (his own = our foe), mem: a dict that holds the hold clock ("t0").
    Returns the reason text while it holds for LOST1_HOLD_S, else None. No log (the caller logs). Sign 3 (own CMD1
    board) is skipped for him. Never raises: errors go to the caller."""
    GU = _mod("twai_giveup")
    loss = GU.own_losses(ind_m) if ind_m.get("own") else 0.0
    if loss >= LOST1_LOSS_ALL:
        return "losses %.0f %% at or above %.0f %%" % (loss, LOST1_LOSS_ALL)
    bal = ind_m.get("balance", 50.0)
    s = signs(tac, st, None, {}, now, None, "E", ind_m)
    b = {"ai": {"attacker": "defender", "defender": "attacker"}.get((getattr(tac, "battle", None) or {}).get("ai"))}
    prof = GU.battle_profile(dict(getattr(tac, "battle", None) or {}, **b))[2]
    if len(s) < LOST1_SIGNS or loss < prof["loss_min"] or (_f() and bal > LOST1_OWN_BAL):
        mem["t0"] = None
        return None
    v = fresh_veto(tac, st, "E") if LOST1B_ON else None
    v = v or (general_veto(tac, st, bal, "E") if _f() else None)
    if v:
        mem["t0"] = None
        return None
    mem["t0"] = now if mem.get("t0") is None else mem["t0"]
    if now - mem["t0"] < (LOST1_HOLD_S if _f() else 20):
        return None
    return "signs: " + ", ".join(s)
