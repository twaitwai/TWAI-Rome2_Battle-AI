"""twai_skirmfoot.py - SK2: missile foot skirmishes like missile cavalry while no enemy rider can hit it unanswered.

Owner rule 07.12.: "Missile units have skirmish mode (melee units with pila or the like do not count: they are melee).
They may skirmish exactly like missile cavalry, as long as the enemy brings no cavalry, or our cavalry covers them and
would beat the enemy cavalry if it attacks them and then fights with them (at least 1.3)."

Who: own foot with role missile_inf or javelin_inf in the unit data (bows, slings, javelin skirmishers; melee foot with
pila has a melee role and never counts), not the general, ammunition above 0, not in melee contact, no stronger arbiter
claim (exit, melee, emergency, directive, task: VIL1 holders and plan tasks keep their unit). Field battles only: no
siege, no village or fort battle (twai_village.village), not in the deployment, the bridge has the skirmish call.
Condition, per unit:
  (a) the enemy has no living rider (cavalry, chariots, elephants: tac.is_cav_unit) that is not routing, seen or known;
  (b) else every enemy rider that is free (twai_reply.free_cav: not bound, or wins its melee within the window) and
      reaches the unit within twai_forecast.FC_WINDOW_S is answered: the own riders that reach the unit within the
      same window and that their owners let go (twai_forecast.really, the PT1b rule) beat it in the forecast
      (twai_forecast.decide, who "SK2", the nearest of them leads, the others as mates) at ratio >= SK2_COVER_R.
Hysteresis: a skirmishing unit stops at once when the worst ratio falls under SK2_COVER_R; an idle unit starts only at
SK2_ON_R or more and only SK2_GAP_S after its last stop (the off is never delayed: safety first).
Output: st["sk2_skirm"] = {uid: reason}. twai_skirmcav (SK1, executor) runs these units exactly like missile cavalry
(skirmish mode on, one fire attack, no further orders, SK1 re-arm rules) and turns the mode off at once when the unit
leaves the set. twai_cmdmiss._members (CMD7a, CMD7b, CMD7c/d) leaves held units out (holds()).
Logs "SK2: ..." one line per unit per switch. Never raises ("SK2 error: ..." once).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import sys

SK2_ON = True
SK2_COVER_R = 1.3     # owner 07.12.: own cover must beat the enemy rider at least this much
SK2_ON_R = 1.4        # guessed: start again only at SK2_COVER_R + 0.1 (no flapping at the edge)
SK2_GAP_S = 10        # guessed: an idle unit starts again at the earliest this many seconds after its last stop
SK2_ROLES = ("missile_inf", "javelin_inf")   # true missile foot in the unit data (pila men have melee roles)
SK2_RACE_ON = True    # fix 09.12. (owner): a rider also counts when it is there before u is back under melee cover
SK2_FOOT_OFF_ON = True   # fix 14.12. (owner, game test 20261214_005304): no skirmish mode for missile foot in field battles
#   (A1.11 and A1.12 ran from every enemy, ended far from the army and were caught); TWAI keeps them at distance itself
#   (ML1, MTP1, CMD7, MS1). Missile cavalry (SK1, SV1) is not touched. Off: the SK2 rule above as before.
SK2_STRONG = ("exit", "melee", "emergency", "directive", "task")   # arbiter claim classes that keep their unit


from twai_unitq import mod_get as _m


from twai_unitq import dist_xz_pow as _d


from twai_unitq import ammo as _ammo
from twai_unitq import mem_get as _mem_get   # P2b B mem


def _mem(tac):
    return _mem_get(tac, "_sk2", lambda: {"on": {}, "off_at": {}, "fc": {}, "fc_tick": None, "err": False})


from twai_unitq import log as _say


def holds(tac, uid):
    """True while SK2 has uid in skirmish mode (CMD7a/b/c/d leave it out)."""
    try:
        return SK2_ON and uid in (tac.__dict__.get("_sk2") or {}).get("on", {})
    except Exception:  # noqa: BLE001
        return False


def gate(tac, st):
    """None when SK2 may act in this battle, else the reason why not."""
    if st.get("phase") == "deploy" or getattr(tac, "phase", None) == "deploy":
        return "deployment"
    caps = st.get("caps")
    if "skirmish" not in ((tac.caps if caps is None else caps) or ()):   # the bridge call (state line cap=)
        return "bridge without skirmish call"
    if tac.siege_def() or tac.siege_att():
        return "siege"
    if _m("twai_village").village(tac):
        return "village or fort battle"
    if SK2_FOOT_OFF_ON:
        return "owner 14.12.: missile foot has no skirmish mode in field battles"
    return None


def member(tac, st, u, foes):
    """None when u may skirmish (SK2 member), else the reason why not."""
    if u["side"] != "A" or u.get("routing") or (u.get("men") or 0) <= 0 or tac.is_general(u) or tac.is_cav_unit(u):
        return "no missile foot"
    if tac.db.role_of(u) not in SK2_ROLES:
        return "no missile foot"
    a = _ammo(u)
    if a is None or a <= 0:
        return "ammunition spent"
    if tac.contacts(u, foes):
        return "melee contact"
    c = _m("twai_arbclaim").claim_of(tac, u["id"], st.get("tick") or 0)
    if c is not None and c.get("cls") in SK2_STRONG:
        return "claimed by %s (%s)" % (c.get("src"), c.get("cls"))
    return None


def riders(tac, st):
    """Enemy riders on the field, seen or known (hidden ones count): alive, not routing."""
    return [e for e in st.get("units") or () if e.get("side") == "E" and e.get("kind") != "ship"
            and (e.get("men") or 0) > 0 and not e.get("routing") and tac.is_cav_unit(e)]


def cover(tac, st, u, e, foes, own, mem):
    """(ratio, lead id) of the own riders that answer enemy rider e attacking u: 0.0 without any."""
    FC = _m("twai_forecast")
    win = FC.FC_WINDOW_S
    cand = []
    for m in own:
        if TRIP.rt(m, "T01-492", "twai_skirmfoot.cover") or tac.is_general(m) or not tac.is_cav_unit(m) or tac.contacts(m, foes):
            continue
        t = FC.eta(tac, m, u, foes)
        if t is not None and t <= win:
            cand.append((m, t))
    if not cand:
        return 0.0, None
    _, j2, _ = FC.really(tac, st, u, e, foes, [u], cand, ())   # PT1b: only riders their owners let go
    ids = tuple(sorted(m["id"] for m, _ in j2))
    if not ids:
        return 0.0, None
    key = (e["id"], ids)
    if key not in mem["fc"]:
        lead = min((m for m, _ in j2), key=lambda m: _d(m, e))
        _, r = FC.decide(tac, st, lead, e, foes, own, mates=set(ids), who="SK2")
        mem["fc"][key] = (float(r or 0.0), lead["id"])
    return mem["fc"][key]


def back_s(tac, st, u, foes, own):
    """SK2 fix 09.12. (owner: a forward missile unit must get back under cover, or its cover must come to it, before
    the enemy reaches it): seconds until u stands under melee cover again. 0 with an own melee foot unit within
    twai_mcover.MC_COVER_M; else the nearest melee foot unit's distance over the missile's run back, both speeds when
    that unit is its MS1 escort (the escort hurries to it). None without any melee foot (no cover at all)."""
    FC, NR, MC = _m("twai_forecast"), _m("twai_noretreat"), _m("twai_mcover")
    esc = (tac.__dict__.get("mc_escort") or {}).get(u["id"])
    best = None
    for f in own:
        if (f["id"] == u["id"] or TRIP.rt(f, "T01-493", "twai_skirmfoot.back_s") or (f.get("men") or 0) <= 0 or tac.is_general(f)
                or tac.is_cav_unit(f) or tac.db.role_of(f) in FC.MISSILE_ROLES or tac.contacts(f, foes)):
            continue
        d = _d(u, f)
        if d <= MC.MC_COVER_M:
            return 0.0
        v = (NR.speed(tac, u) or 0.0) + ((NR.speed(tac, f) or 0.0) if f["id"] == esc else 0.0)
        if v > 0:
            t = (d - MC.MC_COVER_M) / v
            best = t if best is None else min(best, t)
    return best


def judge(tac, st, u, foes, own, rids, mem):
    """(ratio, why): the worst cover ratio over the free enemy riders that reach u (None = no threat) and its text.
    A rider counts when it reaches u within the forecast window or before u is back under melee cover plus the
    forecast fight time (back_s, the race of the fix 09.12.); free as REPLY1 free_cav over that time."""
    if not rids:
        return None, "no enemy cavalry"
    FC, RP = _m("twai_forecast"), _m("twai_reply")
    win = FC.FC_WINDOW_S
    bk = back_s(tac, st, u, foes, own)
    race = win if bk is None else max(win, bk + FC.FC_FIGHT_S) if SK2_RACE_ON else win
    worst, why = None, None
    for e in rids:
        if not RP.free_cav(tac, st, e, own, race):
            continue
        t = FC.eta(tac, e, u, own)
        if t is None or t > race:
            continue
        r, lead = cover(tac, st, u, e, foes, own, mem)
        if worst is None or r < worst:
            worst = r
            why = ("%s free, cover %s ratio %.1f" % (e["id"], lead, r)) if lead else (
                "%s free, no own rider in reach%s" % (e["id"], "" if t <= win else
                                                     " (there in %.0f s, back under cover in %.0f s)" % (t, bk or 0.0)))
    if worst is None:
        return None, "no free enemy rider within reach (%d on the field)" % len(rids)
    return worst, why


def apply(tac, st, groups=None, foes=None):
    """Tactician.step (field branch, after SV1): st["sk2_skirm"] = {uid: reason}. Never raises."""
    st["sk2_skirm"] = {}
    try:
        _apply(tac, st, foes)
    except Exception as ex:  # noqa: BLE001
        mem = _mem(tac)
        if not mem["err"]:
            mem["err"] = True
            _say(tac, "SK2 error: %s: %s, missile foot as before" % (type(ex).__name__, ex))
        mem["on"].clear()
        st["sk2_skirm"] = {}


def _stop(tac, mem, uid, now, why):
    if mem["on"].pop(uid, None) is not None:
        mem["off_at"][uid] = now
        _say(tac, "SK2: %s skirmish off: %s" % (uid, why))


def _apply(tac, st, foes):
    mem, now = _mem(tac), st.get("tick") or 0
    if mem["fc_tick"] != now:
        mem["fc"], mem["fc_tick"] = {}, now
    no = gate(tac, st)
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    if no is not None:
        for uid in list(mem["on"]):
            _stop(tac, mem, uid, now, no)
        return
    foes = tac.foes(st) if foes is None else foes
    own = tac.own(st)
    rids = riders(tac, st)
    for uid in [k for k in mem["on"] if k not in by]:
        _stop(tac, mem, uid, now, "unit gone")
    out = {}
    for u in own:
        uid = u["id"]
        if u.get("kind") == "cav" or tac.db.role_of(u) not in SK2_ROLES:
            continue
        no = member(tac, st, u, foes)
        if no is not None:
            _stop(tac, mem, uid, now, no)
            continue
        r, why = judge(tac, st, u, foes, own, rids, mem)
        if uid in mem["on"]:
            if r is not None and r < SK2_COVER_R:
                _stop(tac, mem, uid, now, "%s under %.1f" % (why, SK2_COVER_R))
                continue
            mem["on"][uid] = why
        else:
            if r is not None and r < SK2_ON_R:
                continue
            if now - mem["off_at"].get(uid, -10 ** 9) < SK2_GAP_S:
                continue
            mem["on"][uid] = why
            _say(tac, "SK2: %s skirmishes (%s)" % (uid, why))
        out[uid] = why
    st["sk2_skirm"] = out
