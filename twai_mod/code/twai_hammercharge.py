"""twai_hammercharge.py - HC1 (owner 18.11., game test 20261118_080532, Befund cav points 2, 5 and 6): hammer charges.

Field battles only (sieges unchanged). Switch HC1_ON (False = everything as before HC1).
1. Fire on the run-in (owner 18.11., reverses SP1 "hammer charges go in melee, no throwing" for missile cavalry only):
   a missile cavalry rider (json role missile_cav, not the general) with ammunition in a hammer or F5 recharge charge
   (SP1 apply, after it set the melee flag) is listed in g["hc1"]; SK1 skirmish mode is released for it. In the
   executor PJ1 sends that attack in fire mode while the rider is more than HC_MELEE_M from its target. Then once:
   melee mode, which makes the executor resend the attack on the same target (latched for that charge, no flip back).
   Fallbacks: own melee contact, or in throwing range without closing HC_CLOSE_M within HC_STALL_S (a fire attack may
   stop at the edge of its range). The latch ends with a new target or a pull out (HC_REARM_M and 30 m beyond it).
   Ammunition spent: plain melee charge as before. The melee flag stays on the group, so SK1, PJ2 and SP2 treat it as
   a charge. WG1 never switches the wedge of missile cavalry (role not in twai_wedge.ROLES), inside WG1_NO_SWITCH_M none.
2. Committed charges (rider within HC_COMMIT_M of its target and not moving away) are not aborted by the rear cone
   flicker in flank_order (REAR_KEEP_DEG hysteresis on the cone it attacked from), by chasers that do not aim at it, or
   by F5's early pull out (enemy rider only when it aims at the rider or is within HC_AIM_NEAR_M). Real emergencies
   still end it: H1 level 4+, the rider routing, URGENT_LOSS men lost in 10 s. Never kept into a spear or pike front.
3. Hammer start every tick on any own foot contact or a pinned enemy (st["pk1_pinned"]); pinned enemies count as bound
   for flank_order; soft() and the SP2 endgame rear cover weigh guards with the PK2 forecast weights (busy, pinned or
   on the far side of the target 0.3, twai_forecast._weight) and count a guard only from HC_GUARD_SUM.
Hooks: twai_throwfirst.mode, twai_spearguard.apply, twai_tactics (hammer_groups, flank_order: bound, soft, chasers,
attack), twai_cavcycle.closing_cav, twai_cavspear.chance. Imports no tactics or cavcycle at module level. Never raises.
"""
from twai_unitq import log as _ulog   # P2b T17 M1
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

HC1_ON = True             # HC1 (owner 18.11.): fire on the run-in, committed charges, early hammer start
HC1B_ON = True            # HC1 fix 25.11. (iv3 I4 after SV3b): no hammer attack into a spear or pike front (raw angle)
HC1D_ON = True            # HC1 fix 12.12. (game test 20261212_192130, village): a charge dropped for a spear front is not
                          # resumed at the raw edge (70 deg flip every 5 s while the rider circled), see HC_DROP_*
HC_DROP_MARGIN_DEG = 10.0  # ... it is resumed only this far beyond the front edge (spear 70, pike block 90 deg) ...
HC_DROP_KEEP_S = 20       # ... for this long after the last real drop (then the raw edge counts again)

HC_MELEE_M = 60.0         # owner 05.12. (was 40 m, owner 18.11.): melee mode this close to the target (centres)
HC_STALL_S = 8            # in throwing range and not HC_CLOSE_M nearer for this long: melee (as twai_throwfirst.STALL_S)
HC_CLOSE_M = 5.0          # ... a rider that comes this much nearer is still closing
HC_CONTACT_M = 25.0       # an enemy this close to the rider: in melee, melee at once (twai_exec.CYCLE_CONTACT)
HC_REARM_M = 70.0         # a latched rider this far from its target (and 30 m beyond its latch) rides a new run-up
HC_WHY = ("hammer", "F5 recharge")   # SP1 charge reasons with the run-in fire (attack_from and F5 counter stay melee)
REAR_KEEP_DEG = 25.0      # owner: a target attacked from the rear or flank cone stays valid this far below that cone
HC_COMMIT_M = 60.0        # owner: a rider this close and not moving away is committed
HC_RECENT_S = 2           # an attack record older than this is no running charge
HC_AIM_DEG = 30.0         # an enemy rider counts for the F5 pull out when its heading points at the rider this well ...
HC_AIM_NEAR_M = 80.0      # ... or when it is this close
HC_CHASE_NEAR_M = 40.0    # a committed rider reacts to a chaser this close (twai_cavcycle.F5_CAV_NEAR_M) or aiming at it
HC_GUARD_SUM = 1.0        # soft() and the SP2 rear cover: guards count from this weighted sum (one free guard = 1.0)
FOOT_KINDS = ("inf", "ranged")
MISSILE_CAV = "missile_cav"
HAMMERS = ("hammer_left", "hammer_right")

_LOG = {"f": None}        # the tactician's log for the executor side (set by mark)


from twai_unitq import xz_pos as _p


from twai_unitq import dist_xz as _d


from twai_unitq import ammo as _ammo


from twai_unitq import alive as _live
from twai_unitq import say_once_safe as _say_once_safe   # P2b B say


def _log(text):
    f = _LOG["f"]
    if f is not None:
        try:
            f(text)
        except Exception:  # noqa
            pass


def _mem(tac):
    m = tac.__dict__.get("_hc1")
    if m is None:
        m = tac._hc1 = {"att": {}, "said": set()}
    m.setdefault("drop", {})
    return m


def _say(tac, key, text):
    _say_once_safe(tac, _mem(tac), key, text)


def field(tac):
    import twai_pikepin as PP
    return PP.field(tac)


# ---------------------------------------------------------------- 1. fire on the run-in (tactician side: mark)

def eligible(tac, u):
    """Missile cavalry (json role missile_cav), not the general, with ammunition."""
    try:
        return u is not None and u.get("kind") == "cav" and not u.get("general") and (_ammo(u) or 0) > 0 \
            and tac.db.role_of(u) == MISSILE_CAV
    except Exception:  # noqa
        return False


def mark(tac, st, g, why):
    """SP1 apply, after it set g["melee"]: list the riders that throw on the run-in in g["hc1"]. Returns that set."""
    if not HC1_ON or why not in HC_WHY:
        return set()
    try:
        if not field(tac):
            return set()
        _LOG["f"] = getattr(tac, "log", None)
        by = st.get("by_id") or {}
        hc = [uid for uid in g.get("units") or [] if eligible(tac, by.get(uid))]
        if not hc:
            return set()
        g["hc1"] = hc
        import twai_skirmcav as SK    # lazy: twai_skirmcav imports twai_throwfirst, which imports this module
        for uid in hc:
            if SK.SK1_ON and SK.active(tac, uid):
                SK.release(tac, uid)   # skirmish off before the charge
            _say(tac, ("mark", uid, g.get("target")), "HC1: %s charges %s (%s): javelins on the run-in, melee from "
                 "%.0f m" % (uid, g.get("target"), why, HC_MELEE_M))
        return set(hc)
    except Exception as e:  # noqa
        _say(tac, ("err", "mark"), "HC1: mark failed: %s" % e)
        return set()


# ---------------------------------------------------------------- 1. fire on the run-in (executor side: PJ1 mode)

def mode(pj1, u, g, tid, st):
    """twai_throwfirst.ThrowFirst.mode: "fire" or "melee" for a listed rider, None = PJ1 decides as before."""
    if not HC1_ON:
        return None
    try:
        uid = u.get("id")
        mem = pj1.__dict__.setdefault("hc1", {})
        if not (st or {}).get("pa1_field") or tid is None or uid not in ((g or {}).get("hc1") or ()):
            return None   # the state stays: a one tick gap does not re-arm the throwing
        a = _ammo(u)
        t = (st.get("by_id") or {}).get(tid)
        if a is None or a <= 0 or t is None:
            mem.pop(uid, None)
            return None   # ammunition spent: PJ1 and SP1 send the plain melee charge
        d, now = _d(u, t), st.get("tick") or 0
        s = mem.get(uid)
        if s is None or s["tid"] != tid or (s["melee"] and d > max(HC_REARM_M, s["at"] + 30.0)):
            s = mem[uid] = {"tid": tid, "melee": False, "ref": (now, d), "at": d}
        pj1.seen.add(uid)
        if s["melee"]:
            pj1.switched.add(uid)
            return "melee"
        if d < s["ref"][1] - HC_CLOSE_M:
            s["ref"] = (now, d)
        import twai_pilanow as PN
        rng = PN.rng(u, st) or 0
        why = None
        if d <= HC_MELEE_M:
            why = "%.0f m from %s" % (d, tid)
        elif any(x.get("side") != u.get("side") and _live(x) and _d(u, x) < HC_CONTACT_M for x in st.get("units") or []):
            why = "in melee"
        elif rng and d <= rng and now - s["ref"][0] >= HC_STALL_S:
            why = "in throwing range, not closing for %d s" % (now - s["ref"][0])
        if why is None:
            pj1.switched.discard(uid)
            return "fire"
        s["melee"], s["at"] = True, d
        pj1.switched.add(uid)
        _log("HC1: %s switches to melee and charges %s (%s)" % (uid, tid, why))
        return "melee"
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- 2. committed charges

def emergency(tac, u, now=None):
    """A real emergency ends a committed charge: routing, H1 level 4+, URGENT_LOSS men lost in 10 s."""
    try:
        if u.get("routing") or (u.get("men") or 0) <= 0:
            return True
        lv = getattr(getattr(tac, "h1", None), "level", None)
        if lv is not None and (lv(u["id"]) or 0) >= 4:
            return True
        import twai_tactics as T
        f = getattr(tac, "losses", None)
        return bool(f is not None and now is not None and f(u["id"], now) >= T.URGENT_LOSS)
    except Exception:  # noqa
        return False


def attacked(tac, uid, tid, ang, d, now):
    """flank_order returns an attack on tid: remember it with the cone it first came from."""
    if not HC1_ON:
        return
    try:
        import twai_tactics as T
        att = _mem(tac)["att"]
        r = att.get(uid)
        if r is None or r["tid"] != tid or now - r["t"] > SPD.window(tac, HC_RECENT_S):   # SPD1
            cone = T.REAR_CONE if ang >= T.REAR_CONE else (T.FLANK_CONE if ang >= T.FLANK_CONE else 0.0)
            r = att[uid] = {"tid": tid, "cone": cone}
        r.update(t=now, d=d)
    except Exception:  # noqa
        pass


def _rec(tac, uid, now):
    r = _mem(tac)["att"].get(uid)
    return r if r is not None and now - r["t"] <= SPD.window(tac, HC_RECENT_S) else None   # SPD1


def keep(tac, st, u, target, ang, d, now):
    """flank_order: True keeps the running attack on target although the cone test failed this tick."""
    if not HC1_ON:
        return False
    try:
        r = _rec(tac, u["id"], now)
        if r is None or r["tid"] != target["id"] or d >= 160 or not field(tac) or emergency(tac, u, now):
            return False
        import twai_spearguard as SPG
        if SPG.SP1_ON and SPG.no_charge(tac, target, ang):
            if HC1B_ON:
                _drop_say(tac, u, target, ang, now)
            return False   # never into a spear front (SP1), a pike block only above SPG.PIKE_MIN_DEG (owner D1 19.11.)
        committed = d < HC_COMMIT_M and d <= r["d"] + 2.0
        held = r["cone"] > 0 and ang >= r["cone"] - REAR_KEEP_DEG
        if committed or held:
            _say(tac, ("keep", u["id"], target["id"], now // 30), "HC1: %s keeps the charge on %s (%.0f deg, %.0f m, %s)"
                 % (u["id"], target["id"], ang, d, "committed" if committed else "cone hysteresis"))
            return True
        return False
    except Exception:  # noqa
        return False


def _drop_say(tac, u, target, ang, now):
    import twai_spearguard as SPG
    kind = "pike front" if SPG.pike_front(ang) and SPG.pike_db(tac, target) else "spear front"
    _say(tac, ("drop", u["id"], target["id"], (now or 0) // 30), "HC1: %s drops the charge on %s (%s, %.0f deg off his "
         "facing)" % (u["id"], target["id"], kind, ang))


def front_drop(tac, st, u, target, now):
    """HC1b (fix 25.11., iv3 I4 after SV3b): flank_order is about to attack target (also a directive, a kept charge).
    Returns the rider's angle off the target's facing when that lies in a spear or pike front (SPG.no_charge, the same
    raw position angle as SPG.front and the I4 check), else None. flank_order's own angle is 180 when the centres are
    within 1 m, so a rider merged into a spear front counted as a rear charge. A rider at the flank or rear of a bound
    spear unit, routing targets and non spear targets are never dropped. Never raises."""
    if not (HC1_ON and HC1B_ON) or target is None or target.get("routing"):
        return None
    try:
        import twai_spearguard as SPG
        f = SPG._face(target)
        if not SPG.SP1_ON or f is None or not field(tac):
            return None
        ang = SPG._angle(f, (u["x"] - target["x"], u["z"] - target["z"]))
        if not SPG.no_charge(tac, target, ang):
            if _band(tac, u, target, ang, now):   # HC1 fix 12.12.: just dropped, still inside the margin: no flip back
                _say(tac, ("band", u["id"], target["id"], (now or 0) // 30), "HC1: %s keeps off %s until it is %.0f deg "
                     "past the spear front (%.0f deg off his facing now)" % (u["id"], target["id"], HC_DROP_MARGIN_DEG, ang))
                return ang
            return None
        _mem(tac)["drop"][u["id"]] = {"tid": target["id"], "t": now}
        _drop_say(tac, u, target, ang, now)
        return ang
    except Exception:  # noqa
        return None


def _band(tac, u, target, ang, now):
    """HC1 fix 12.12.: the rider u dropped its charge on this target (a real front_drop) within HC_DROP_KEEP_S and its raw
    angle is still below the front edge plus HC_DROP_MARGIN_DEG: the drop stays, the rider goes on round. Never raises."""
    try:
        if not HC1D_ON or now is None:
            return False
        r = _mem(tac)["drop"].get(u["id"])
        if r is None or r["tid"] != target["id"] or now - r["t"] > SPD.window(tac, HC_DROP_KEEP_S):
            return False
        import twai_spearguard as SPG
        return bool(SPG.no_charge(tac, target, ang - HC_DROP_MARGIN_DEG))
    except Exception:  # noqa
        return False


def committed(tac, st, u, now):
    """The rider runs a charge (attack last tick) and is within HC_COMMIT_M of that target."""
    try:
        r = _rec(tac, u["id"], now)
        t = (st.get("by_id") or {}).get(r["tid"]) if r else None
        import twai_spearguard as SPG
        return t is not None and _live(t) and _d(u, t) < HC_COMMIT_M and field(tac) and not emergency(tac, u, now) \
            and not SPG.pike_faces(tac, t, u)   # D1 19.11.: no committed charge into a pike block's front quarter
    except Exception:  # noqa
        return False


def aims(tac, e, u, near=HC_AIM_NEAR_M):
    """Enemy e is within near of u or its heading points at u (within HC_AIM_DEG); unknown heading: True."""
    try:
        if _d(e, u) <= near:
            return True
        mv = tac.motion(e["id"], 4) if callable(getattr(tac, "motion", None)) else None
        if mv is not None and mv[0] >= 1.0:
            head = mv[1]
        elif e.get("bearing") is not None:
            head = float(e["bearing"])
        else:
            return True
        b = math.degrees(math.atan2(u["x"] - e["x"], u["z"] - e["z"])) % 360.0
        return abs((head - b + 180.0) % 360.0 - 180.0) <= HC_AIM_DEG
    except Exception:  # noqa
        return True


def closing_ok(tac, e, u):
    """twai_cavcycle.closing_cav: may this closing enemy rider pull u out of its melee? Field only."""
    if not HC1_ON:
        return True
    try:
        return not field(tac) or aims(tac, e, u)
    except Exception:  # noqa
        return True


def chasers(tac, st, u, found, now):
    """flank_order: a committed rider reacts only to chasers that aim at it or are within HC_CHASE_NEAR_M."""
    if not HC1_ON or not found or not committed(tac, st, u, now):
        return found
    keep_ = [e for e in found if aims(tac, e, u, HC_CHASE_NEAR_M)]
    if len(keep_) < len(found):
        _say(tac, ("chase", u["id"], now // 30), "HC1: %s keeps its charge, ignores %s (not aiming at it)" % (
            u["id"], ", ".join(e["id"] for e in found if e not in keep_)))
    return keep_


# ---------------------------------------------------------------- 3. hammer start and open rears

def pinned(tac, st, e):
    """Enemy e is pinned by an own unit (twai_pikepin, st["pk1_pinned"]), field only. Before PK2 publishes the map
    (hammer_groups runs earlier in the step) it is computed once per tick and kept here (st is not written)."""
    if not HC1_ON:
        return False
    try:
        import twai_pikepin as PP
        if not field(tac):
            return False
        pin = st.get("pk1_pinned")
        if pin is None:
            mem = _mem(tac)
            c = mem.get("pin")
            if c is None or c[0] != id(st) or c[1] != st.get("tick"):
                c = mem["pin"] = (id(st), st.get("tick"), PP.pinned(st, tac))
            pin = c[2]
        return e["id"] in pin
    except Exception:  # noqa
        return False


def start(tac, st, foes):
    """hammer_groups, every tick: any own foot in contact with an enemy, or a pinned enemy, starts both hammers."""
    if not HC1_ON or not foes or getattr(tac, "phase", None) not in ("engage", "pursuit"):
        return
    try:
        if not field(tac):
            return
        import twai_breakuse as BU
        why = None
        for a in st.get("units") or []:
            if a.get("side") == "A" and a.get("kind") in FOOT_KINDS and _live(a):
                e = next((e for e in foes if _live(e) and _d(a, e) < BU.CONTACT_M), None)
                if e is not None:
                    why = "%s in contact with %s" % (a["id"], e["id"])
                    break
        if why is None:
            e = next((e for e in foes if _live(e) and pinned(tac, st, e)), None)
            why = None if e is None else "%s is pinned" % e["id"]
        if why is None:
            return
        go = dict(getattr(tac, "hammer_go", None) or {})
        for role in HAMMERS:
            if not go.get(role):
                go[role] = True
                tac.log("HC1: hammer %s starts (%s)" % (role, why))
        tac.hammer_go = go
    except Exception as ex:  # noqa
        _say(tac, ("err", "start"), "HC1: hammer start failed: %s" % ex)


def _weight_sum(tac, st, u, e, guards, own):
    import twai_forecast as FC
    import twai_pikepin as PP
    pin = PP.pinned(st, tac)
    return sum(FC._weight(tac, st, u, e, x, own, pin) for x in guards)


def unguarded(tac, st, u, e, guards, own):
    """soft(): e counts as unprotected when its guards weigh less than HC_GUARD_SUM (old rule: no guard at all)."""
    if not guards:
        return True
    try:
        import twai_pikepin as PP
        if not HC1_ON or not PP.PK2_ON or not field(tac):
            return False
        return _weight_sum(tac, st, u, e, guards, own) < HC_GUARD_SUM
    except Exception:  # noqa
        return False


def covered(st, u, e, covers):
    """twai_cavspear.chance: the rear of e is covered by these spear units (weighted; old rule: any). SP2 runs in the
    field branch of Tactician.step only."""
    if not covers:
        return False
    try:
        import twai_pikepin as PP
        if not HC1_ON or not PP.PK2_ON:
            return True
        own = [x for x in st.get("units") or [] if x.get("side") == u.get("side") and _live(x)]
        return _weight_sum(None, st, u, e, covers, own) >= HC_GUARD_SUM
    except Exception:  # noqa
        return True
