"""twai_hammercommit.py - HC1c (fix after the game test 05.12. evening, session 20261205_live2139): shock riders
charge in time.

Why: battle 2, shock cavalry A1.4 (Gre_Tarantine_Cav, javelins) on E1.5 and E1.1 (21:36 to 21:38). Owner: the rider
got the switch from riding in to the attack too late, it was already in melee. Two causes in the log:
1. PJ1 (twai_throwfirst) lets a javelin rider in an attack without the melee flag throw until contact or an 8 s
   stall, so the charge order came in the melee ("doing: attacks E1.5 (stops throwing, charges)"). HC1's 40 m switch
   (HC_MELEE_M) covered only missile cavalry in a hammer charge. Owner 05.12.: "make it earlier, 60 m".
2. In contact the rider still held a move: F5 "stays in the melee" only writes a note, so the hammer arc stayed on
   the group ("doing: marching to the slot" in melee, then DG1 took that move for a withdraw).

Rules (field battles only, late pass in Tactician.step after the last rider writer, never raises):
a. HC1C_ON: a cavalry rider (not the general) with a live, visible enemy within T.CONTACT (twai_noretreat.touching)
   whose final group is a move gets an attack on the enemy it touches: its hammer target, else enemy cavalry (no back
   turned), else the nearest; never one whose spear or pike front it stands in (then the move stays: HC1b ride round,
   SP2, SR1 or PIKE1 exits). Only a hammer role move (arc, wait, route) with melee evidence (twai_noretreat.fighting:
   an enemy within NR_CLOSE_M or own losses in NR_LOSS_S), or any role default move when F5 said "stays in the melee"
   this tick (F5's own contact judgement). A rider that only passes within 25 m rides on. Kept: every safety,
   emergency, cycle, shape, task or directive job (F5 outs, SP2, SR1, CX1, GN1, SV1, CMD4, CS1, CH1, ESC1, PIKE1
   outs, withdraws), the hammer chaser lure (unless F5 says stay) and the general.
b. HC1C_SHOCK_ON: a shock or melee rider (json role shock_cav or melee_cav, not the general) with ammunition in an
   attack within twai_hammercharge.HC_MELEE_M (owner 05.12.: 60 m) of its target gets u["sp1_charge"] (the SP1 charge
   mark): PJ1 sends the attack in melee mode, the rider stops throwing and charges. Only attacks PJ1 lets throw: not
   SP1 charges (melee flag, attack_from), not kiting groups, not a GEN4 guard job (owner F4: guards by fire). Latched per target until the rider
   is HC_REARM_M and 30 m beyond its switch point away (a new run-up throws again, as HC1).
Hook: twai_tactics Tactician.step (late). State tac._hc1c.
"""
import math
import sys

HC1C_ON = True            # HC1c (fix 05.12.): a rider in contact keeps no hammer move, it attacks the enemy it touches
HC1C_SHOCK_ON = True      # HC1c (owner 05.12.): shock riders with javelins charge from HC_MELEE_M (60 m), not at contact

SHOCK_ROLES = ("shock_cav", "melee_cav")
F5_STAY = "F5: stays in the melee"


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _mem(tac):
    m = tac.__dict__.get("_hc1c")
    if m is None:
        m = tac._hc1c = {"latch": {}, "said": set(), "err": False}
    return m


def _say(tac, key, text):
    mem = _mem(tac)
    if key not in mem["said"]:
        mem["said"].add(key)
        try:
            tac.log(text)
        except Exception:  # noqa
            pass


def _err(tac, where, e):
    mem = _mem(tac)
    if not mem["err"]:
        mem["err"] = True
        try:
            tac.log("HC1c error in %s: %s: %s (today's behaviour)" % (where, type(e).__name__, e))
        except Exception:  # noqa
            pass


def _live(e):
    return e is not None and (e.get("men") or 0) > 0 and not e.get("routing") and not e.get("ghost")


def _ammo(u):
    try:
        return float(u.get("ammo"))
    except (TypeError, ValueError):
        return None


def rider(tac, u):
    """A cavalry rider that is not the general."""
    if u is None or u.get("general"):
        return False
    try:
        r = tac.db.role_of(u)
        return r != "general" and (u.get("kind") == "cav" or _m("twai_tactics").is_cav(r))
    except Exception:  # noqa
        return u.get("kind") == "cav"


def touched(u, foes):
    """Live, visible enemies within contact range of u (twai_noretreat.touching, no VIS1 ghosts)."""
    return [e for e in _m("twai_noretreat").touching(u, foes) if _live(e)]


def _raw(target, u):
    """The rider's angle off the target's facing (SPG raw position angle as HC1b), None without a facing."""
    SPG = _m("twai_spearguard")
    f = SPG._face(target)
    return None if f is None else SPG._angle(f, (u["x"] - target["x"], u["z"] - target["z"]))


def _front(tac, e, u):
    """True when u stands in e's spear or pike front (SPG.no_charge by the raw position angle, as HC1b)."""
    SPG = _m("twai_spearguard")
    a = _raw(e, u)
    return bool(SPG.SP1_ON and a is not None and SPG.no_charge(tac, e, a))


def _choice(tac, u, near, tid):
    """The touched enemy to attack: the hammer target unless it shows its front, else enemy cavalry, else the nearest,
    an enemy outside a spear or pike front first."""
    T = _m("twai_tactics")

    def key(e):
        cav = T.is_cav(tac.db.role_of(e)) or e.get("kind") == "cav"
        return (1 if _front(tac, e, u) else 0, 0 if e["id"] == tid else 1, 0 if cav else 1, _d(u, e))
    return min(near, key=key)


def _owner(name):
    try:
        return _m("twai_arbiter").owner_of(name)
    except Exception:  # noqa
        return ("?", "other")


def late(tac, st, groups, foes):
    """Tactician.step late pass: rule a (contact) on the groups, then rule b (60 m charge mark) on the final groups."""
    if not st.get("pa1_field"):
        return
    if HC1C_ON:
        contact_pass(tac, st, groups, foes)
    if HC1C_SHOCK_ON:
        shock_mark(tac, st, groups)


# ---------------------------------------------------------------- a. a rider in contact attacks

def contact_pass(tac, st, groups, foes):
    """A touching rider keeps no hammer move (rule a). Changes groups in place."""
    if not HC1C_ON or not st.get("pa1_field"):
        return
    try:
        now = st["tick"]
        by = st["by_id"]
        for i in range(len(groups) - 1, -1, -1):
            g = groups[i]
            if g.get("task") != "move":
                continue
            own, cls = _owner(g.get("name"))
            if cls != "role" or own == "general":
                continue
            for uid in list(g.get("units") or []):
                u = by.get(uid)
                if not _live(u) or not rider(tac, u):
                    continue
                stay = str(tac.notes.get(uid) or "").startswith(F5_STAY)
                if own != "hammer" and not stay:
                    continue
                ch = (getattr(tac, "chase", None) or {}).get(uid)
                if ch and ch[0] == "lure" and now < ch[2] and not stay:
                    continue   # the hammer chaser lure pulls a chaser onto the own spears on purpose
                near = touched(u, foes)
                if not near or not (stay or _m("twai_noretreat").fighting(tac, u, now, near)):
                    continue   # a rider that only passes within contact range (no melee evidence) rides on
                cur = (tac.assign.get(uid) or (None,))[0]
                e = _choice(tac, u, near, cur)
                if _front(tac, e, u):
                    continue   # never a charge into a spear or pike front (SP1, HC1b): its ride round or exit stays
                single = len(g.get("units") or []) == 1
                new = {"name": g.get("name") if single else "%s %s" % (g.get("name"), uid), "units": [uid],
                       "task": "attack", "target": e["id"], "run": True, "on_target_lost": "nearest"}
                if single:
                    groups[i] = new
                else:
                    g["units"] = [x for x in g["units"] if x != uid]
                    if g.get("positions"):
                        g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
                    groups.append(new)
                if e["id"] == cur:
                    _m("twai_hammercharge").attacked(tac, uid, e["id"], _raw(e, u) or 0.0, _d(u, e), now)
                tac.notes[uid] = "HC1c: in contact, attacks %s" % e["id"]
                _say(tac, ("touch", uid, e["id"], now // 30), "HC1c: %s touches %s (%.0f m): attacks it instead of "
                     "the %s move%s" % (uid, e["id"], _d(u, e), own, " (F5 stays in the melee)" if stay else ""))
                if single:
                    break
    except Exception as e:  # noqa: BLE001
        _err(tac, "contact_pass", e)


# ---------------------------------------------------------------- b. shock riders charge from HC_MELEE_M

def shock(tac, u):
    """A shock or melee rider (json role), not the general, with ammunition (a javelin rider PJ1 lets throw)."""
    if u is None or u.get("general") or u.get("kind") != "cav" or (_ammo(u) or 0) <= 0:
        return False
    try:
        return tac.db.role_of(u) in SHOCK_ROLES
    except Exception:  # noqa
        return False


def shock_mark(tac, st, groups):
    """Rule b: u["sp1_charge"] for a shock rider in an attack within HC_MELEE_M of its target (latched per target)."""
    if not HC1C_SHOCK_ON or not st.get("pa1_field"):
        return
    try:
        HC = _m("twai_hammercharge")
        now = st["tick"]
        by = st["by_id"]
        latch = _mem(tac)["latch"]
        seen = set()
        for g in groups:
            if g.get("task") != "attack" or g.get("keep_range_m") or g.get("melee") or g.get("attack_from")                     or _m("twai_gen4").sp1_skip(g, "hammer"):
                continue   # SP1 charges go in melee already; a GEN4 guard job throws (owner F4)
            t = by.get(g.get("target"))
            for uid in g.get("units") or []:
                u = by.get(uid)
                if not shock(tac, u) or not _live(t):
                    continue
                seen.add(uid)
                d = _d(u, t)
                lt = latch.get(uid)
                if lt is not None and (lt["tid"] != t["id"] or d > max(HC.HC_REARM_M, lt["at"] + 30.0)):
                    latch.pop(uid, None)   # a new target or a pull out: the next run-up throws again
                    lt = None
                if lt is None and d <= HC.HC_MELEE_M:
                    lt = latch[uid] = {"tid": t["id"], "at": d}
                    _say(tac, ("shock", uid, t["id"], now // 30), "HC1c: %s stops throwing and charges %s at %.0f m "
                         "(shock rider, melee from %.0f m)" % (uid, t["id"], d, HC.HC_MELEE_M))
                if lt is not None:
                    u["sp1_charge"] = True   # SP1 charge mark: PJ1 sends this attack in melee mode
        for uid in [x for x in latch if x not in seen]:
            latch.pop(uid, None)   # no attack any more: the latch ends
    except Exception as e:  # noqa: BLE001
        _err(tac, "shock_mark", e)
