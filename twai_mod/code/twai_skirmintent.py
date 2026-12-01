"""twai_skirmintent.py - SV2 (owner 19.11., Entscheidungen_MissileCav S1 to S5, C1, C2, C8, C9): the skirmish mode of
missile cavalry follows the intent, a hammer stops for enemy cavalry, and an evade never stands still.

Used only by twai_skirmevade (SV1) inside SV.apply, the last field group writer: no hook in twai_tactics.
1. Contact task (contact_task, the one place later packages extend): skirmish OFF from the moment a contact task
   starts, no SV1 evade on its legs (SollIst conflict 2): SV1's ordered charge (melee flag, attack_from, HC1/SP1 mark,
   attack of hammer riders, "F5 out" = C8 pull out to form up again), the hammer approach legs "Hammer <id>" (a move
   with a facing from twai_tactics.flank_order), F5 counter, F3 gang, FE1 hunt, Hunt, Pursuit and every pursue attack,
   Guard general (GE1 too), the GN1 mate of the general, ammunition 0. Skirmish stays ON while waiting, moving with the
   army, riding back (the hammer's lure to the own spears, its wait when all targets are guarded), harassing, evading.
   st["sv2_contact"]: twai_skirmcav (SK1) turns the skirmish mode off at once for these riders.
2. Hammer abort (C2): a rider on a hammer leg (approach, lure, or an attack HC1 does not count as committed), SV1's
   forecast finds enemy cavalry (not in contact, not its own target) and the hammer's matchup rule (flank_order:
   matchup > 0 and no spears, or tac.chase "fight") does not confront it: the hammer stops for this rider. It becomes
   an SV1 evade record of kind "abort", group "Escape SV2 <id>" at a run: leg 1 beyond the end of the own line on its
   side and behind it (tac.clear_path pushes it off enemies), leg 2 the reserve, else behind the nearest free own
   spears. Skirmish on. Hammer re-try only when that enemy rider is gone (dead, routing, unseen, farther than
   SV2_GONE_M or bound in melee) for SV2_CALM_S, or at once when another module gives a new task. The hammer's own
   cool-downs (tac.block, lure_cool, flank_stage) stay untouched.
3. Evade target (S4): behind the nearest free own spears, else the reserve, else toward the current task's target side
   when that way is safe, else twai_cavcycle.away_point. Re-sprint: a rider at its point while the forecast still sees
   the enemy close in (or SV2_CLOSER_M closer than at its last sprint) runs SV2_SPRINT_M on, away from the enemy and
   toward the own rear. Always at a run, no speed or fatigue check (S2). Foot: SV1's 5 s forecast, before contact (S3).
MM1 (twai_meleemode): an abort or evade group is no ordered charge, so MM1 sends the melee off line.
Never raises (SV.apply catches). Log lines start with "SV2:".
"""
import math
import sys

SV2_ON = True              # SV2 (owner 19.11.): skirmish follows the intent, hammer abort, re-sprint (False = SV1 only)

SV2_GONE_M = 160.0         # the enemy rider of an abort is gone this far away (about SV1_CAV_M x SV1_KEEP_F)
SV2_BOUND_M = 35.0         # = twai_tactics.CONTACT x 1.4: an enemy this close to an own unit fights it (bound)
SV2_CALM_S = 5             # the enemy rider gone this long: hammer re-try
SV2_MIN_S = 6              # an abort lasts at least this long
SV2_FLANK_M = 60.0         # leg 1 of the abort: this far beyond the end of the own line ...
SV2_BACK_M = 60.0          # ... and this far behind it
SV2_BEHIND_M = 30.0        # a rider this far behind the own line rides to its point directly
SV2_RES_M = 30.0           # the reserve point lies this far behind the reserve, seen from the enemy
SV2_TASK_M = 80.0          # toward the task side: this far
SV2_SAFE_M = 70.0          # = twai_tactics.FLANK_CLEAR: that way keeps this far from every other enemy
SV2_SPRINT_M = 40.0        # re-sprint: this far on
SV2_CLOSER_M = 10.0        # ... also when the enemy came this much closer than at the last sprint
SV2_CAV_RING = True        # fix 19.11. (session 20261119_100650): free enemy cavalry that reaches the rider within
                           # SV1_LEAD_S at its charge speed is a threat without a closing rate, also in SK1's fire attack
SV2_AWAY_MPS = 1.0         # ... unless it rides away from the rider at least this fast

GROUP_PREFIX = "Escape SV2"    # "Escape" is in twai_pilanow.NO_THROW: no stop to throw on the way
CONTACT_PREFIX = ("F5 counter", "F3 gang", "FE1 hunt", "Hunt ", "Pursuit", "Guard general")
HAMMER_KINDS = ("approach", "attack", "lure")   # hammer legs an enemy rider can abort


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _SV():
    return sys.modules.get("twai_skirmevade") or __import__("twai_skirmevade")


def _CC():
    return sys.modules.get("twai_cavcycle") or __import__("twai_cavcycle")


def _HC():
    return sys.modules.get("twai_hammercharge") or __import__("twai_hammercharge")


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _away(here, e, pt):
    """True when the way from here to pt does not lead toward enemy e (over 90 deg from it)."""
    return (pt[0] - here[0]) * (e["x"] - here[0]) + (pt[1] - here[1]) * (e["z"] - here[1]) < 0


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def hammer_leg(tac, u, g):
    """Kind of the hammer group g of rider u (twai_tactics.flank_order, name "Hammer <id>"): "attack", "approach",
    "lure" (pulls a chaser back to the own spears), "wait" (all targets guarded), or None for another group."""
    g = g or {}
    if str(g.get("name") or "") != "Hammer %s" % u["id"]:
        return None
    if g.get("task") == "attack":
        return "attack"
    if g.get("task") != "move":
        return None
    if g.get("engage_within_m"):
        return "wait"
    ch = (getattr(tac, "chase", None) or {}).get(u["id"]) if tac is not None else None
    if (ch and ch[0] == "lure") or not g.get("face"):
        return "lure"
    return "approach"


def contact_task(tac, st, u, g):
    """Reason (text) when rider u in group g has a contact task: skirmish off, no SV1 evade, melee wanted near the
    target. None while no contact is wanted. The one place for later packages (C5 counter, C6 gangs, G2, R1)."""
    g = g or {}
    try:
        a = float(u.get("ammo"))
    except (TypeError, ValueError):
        a = None
    if a is not None and a <= 0:
        return "ammunition spent"
    if _SV().ordered_charge(tac, u, g):
        return "ordered charge"
    name = str(g.get("name") or "")
    if g.get("task") == "attack" and not g.get("keep_range_m") and (name.startswith(CONTACT_PREFIX) or g.get("pursue")):
        return "contact task %s" % name
    if hammer_leg(tac, u, g) == "approach":
        return "hammer approach"
    j = ((tac.__dict__.get("gn1") if tac is not None else None) or {}).get("job") or {}
    if j.get("kind") == "cav" and j.get("for") == u["id"] and j.get("lost") is None:
        return "GN1 mate of the general on %s" % j.get("foe")
    return None


def aborted(tac, uid):
    """True while rider uid rides a hammer abort (twai_skirmevade.f5_skip: F5 does not lead it then)."""
    rec = (((tac.__dict__.get("_sv1") if tac is not None else None) or {}).get("ev") or {}).get(uid)
    return bool(rec and rec.get("kind") == "abort")


def contact(tac, st, u, g, foes, now, mem):
    """SV1 hook per rider: reason when u has a contact task this tick (SV1 leaves it alone), else None. Keeps or ends
    a running hammer abort and starts a new one (C2). st["sv2_contact"] lists the contact riders for SK1."""
    uid = u["id"]
    rec = mem["ev"].get(uid)
    if rec is not None and rec.get("kind") == "abort":
        if hammer_leg(tac, u, g) is not None:
            return None   # the hammer stays stopped for this rider until the enemy rider is gone
        rec["kind"] = "evade"   # another module gave a new task: the abort ends, an evade goes on as SV1's
        _SV()._say(tac, ("sv2new", uid, rec["t0"]), "SV2: %s hammer abort over: new task %s" % (
            uid, (g or {}).get("name") or (g or {}).get("task")), 0)
    why, kind = contact_task(tac, st, u, g), hammer_leg(tac, u, g)
    if (why is not None or kind == "lure") and kind in HAMMER_KINDS and abort_start(tac, st, u, g, foes, now, mem):
        return None   # C2: the hammer stops for an enemy rider (also on the lure back, no contact there)
    if why is None:
        return None
    st.setdefault("sv2_contact", set()).add(uid)
    return why


def ring(tac, st, u, foes, now, keep, t):
    """Fix 19.11. (S2, S3): SV1's threat t, or a free enemy rider (not bound in melee, not riding away) that reaches u
    within SV1_LEAD_S at its charge speed from where it is, no closing rate needed. A cavalry threat gets a 4th
    field True: SV1 evades it also during SK1's fire attack (session 20261119_100650: the game did not dodge)."""
    SV, T = _SV(), _T()
    if not SV2_CAV_RING:
        return t
    if t is not None and (t[2] == "in melee contact" or T.is_cav(SV._role(tac, t[0]))):
        return t if t[2] == "in melee contact" else (t[0], t[1], t[2], True)
    f, here, best = (SV.SV1_KEEP_F if keep else 1.0), _p(u), None
    own = [x for x in tac.own(st) if x["id"] != u["id"]]
    for e in foes or ():
        r = SV._role(tac, e)
        if e.get("side") != "E" or not _alive(e) or e.get("visible") is False or not T.is_cav(r) or T.is_missile(r):
            continue
        d, top = _d(here, _p(e)), SV._charge_speed(tac, e) or 10.0
        if d > f * SV.SV1_CAV_M or d > SV.SV1_CONTACT_M + f * SV.SV1_LEAD_S * top \
                or any(_d(_p(x), _p(e)) < SV2_BOUND_M for x in own):
            continue   # out of reach, or bound in melee with an own unit
        v = SV.approach(tac, e, u, now)
        if v is not None and v <= -SV2_AWAY_MPS:
            continue   # clearly rides away
        ttc = max(0.0, d - SV.SV1_CONTACT_M) / top
        if best is None or ttc < best[0]:
            best = (ttc, e, d, "within reach: contact in %.1f s at %.0f m/s, %s" % (
                ttc, top, "standing" if v is None or abs(v) < SV.SV1_CLOSE_MPS else "%.1f m/s" % v))
    return t if best is None else (best[1], best[2], best[3], True)


def confronts(tac, u, e):
    """The hammer's matchup rule (twai_tactics.flank_order): True when the hammer would attack enemy rider e."""
    T = _T()
    ch = (getattr(tac, "chase", None) or {}).get(u["id"])
    if ch and ch[1] == e["id"]:
        return ch[0] == "fight"
    try:
        re_ = tac.db.role_of(e)
        return T.matchup(tac.db, u, tac.eff_role(u), e, re_) > 0 and not T.is_spear(tac.db.get(e["type"]) or {}, re_)
    except Exception:  # noqa: BLE001
        return False


def abort_start(tac, st, u, g, foes, now, mem):
    """C2: stops the hammer of rider u for an enemy rider that closes in. Returns the new evade record or None."""
    SV, T, HC = _SV(), _T(), _HC()
    if HC.HC1_ON and hammer_leg(tac, u, g) == "attack" and HC.committed(tac, st, u, now):
        return None   # HC1: a committed charge keeps its target
    t = SV.threat(tac, u, foes, now)
    if t is None or t[2] == "in melee contact" or not T.is_cav(SV._role(tac, t[0])):
        return None
    e, uid = t[0], u["id"]
    cur = ((getattr(tac, "assign", None) or {}).get(uid) or (None,))[0]
    if e["id"] in ((g or {}).get("target"), cur):
        return None   # the enemy rider is the hammer's own target: the charge confronts it
    if confronts(tac, u, e):
        SV._say(tac, ("sv2keep", uid, e["id"]), "SV2: %s keeps the hammer: the matchup confronts enemy cavalry %s "
                "(%.0f m)" % (uid, e["id"], t[1]))
        return None
    if (sys.modules.get("twai_evadeodds") or __import__("twai_evadeodds")).hold(tac, st, u, t, foes, now) is None:
        return None   # S6: the rider's side beats the enemy rider by 1.5, the hammer goes on
    dest, where = abort_point(tac, st, u, e, foes)
    rec = mem["ev"][uid] = {"t0": now, "e": e["id"], "ae": e["id"], "to": dest, "where": where, "quiet": None,
                            "kick": now, "kind": "abort", "gone": None, "sprint": None}
    leg = legs(tac, st, u, rec, e, foes)
    tac.log("SV2: %s hammer aborted (%s leg): enemy cavalry %s %.0f m away, %s, the matchup does not confront; rides "
            "%s to (%.0f, %.0f) %s, skirmish on" % (
                uid, hammer_leg(tac, u, g), e["id"], t[1], t[2],
                "round the own line via (%.0f, %.0f)" % leg if leg != dest else "directly", dest[0], dest[1], where))
    return rec


def reserve_point(tac, st, u, e):
    """SV2_RES_M behind the own reserve seen from e, or None without a reserve."""
    T = _T()
    res = [x for x in tac.with_role(st, "reserve") if x["id"] != u["id"] and _alive(x)]
    if not res:
        return None
    rc = T.centroid(_p(x) for x in res)
    back = T.norm(rc[0] - e["x"], rc[1] - e["z"])
    if back == (0.0, 0.0):
        back = T.norm(-tac.axes()[0][0], -tac.axes()[0][1])
    return T.add(rc, back, SV2_RES_M)


def abort_point(tac, st, u, e, foes):
    """(point, text) for an abort: the reserve, else behind the nearest free own spears, else the S4 evade point."""
    here = _p(u)
    rp = reserve_point(tac, st, u, e)
    if rp is not None and _away(here, e, rp):
        return (rp[0], rp[1]), "to the reserve"
    to, h = _CC().spear_point(tac, st, u, e, foes)
    if to is not None and _away(here, e, to):
        return (to[0], to[1]), "behind %s" % h
    return evade_point(tac, st, u, e, foes, None)


def task_side(tac, st, u, g, e, foes):
    """SV2_TASK_M toward the target of the rider's current task when that way leads away from e and stays
    SV2_SAFE_M from every other enemy, else None."""
    T, g, here = _T(), g or {}, _p(u)
    t = (st.get("by_id") or {}).get(g.get("target")) if g.get("task") == "attack" else None
    tgt = _p(t) if t is not None else (tuple(g["to"][:2]) if g.get("to") else None)
    if tgt is None:
        return None
    v = T.norm(tgt[0] - here[0], tgt[1] - here[1])
    if v == (0.0, 0.0):
        return None
    pt = T.add(here, v, min(SV2_TASK_M, _d(here, tgt)))
    if _d(pt, here) <= 1.0 or not _away(here, e, pt):
        return None
    if any(x["id"] != e["id"] and _alive(x) and T.seg_point_dist(_p(x), here, pt) < SV2_SAFE_M for x in foes or ()):
        return None
    return pt


def evade_point(tac, st, u, e, foes, g):
    """S4 (point, text): behind the nearest free own spears, the reserve, the task side when safe, else away."""
    CC, here = _CC(), _p(u)
    to, h = CC.spear_point(tac, st, u, e, foes)
    if to is not None and (_away(here, e, to) or _d(to, here) <= _SV().SV1_ARRIVE_M):
        return (to[0], to[1]), "behind %s" % h
    rp = reserve_point(tac, st, u, e)
    if rp is not None and _away(here, e, rp):
        return (rp[0], rp[1]), "to the reserve"
    tp = task_side(tac, st, u, g, e, foes)
    if tp is not None:
        return (tp[0], tp[1]), "toward its task (%s)" % ((g or {}).get("name") or "?")
    to, _ec = CC.away_point(tac, st, u, [e])
    return (to[0], to[1]), "away from %s" % e["id"]


def via(tac, st, u, dest, e, foes):
    """C2 leg 1: a point beyond the end of the own line and behind it, while the rider is not yet behind the line
    and dest is; the side away from e when the rider stands in front of the line. None = ride to dest directly."""
    T = _T()
    line1 = [x for x in tac.with_role(st, "line1") if x["id"] != u["id"] and _alive(x)]
    if not line1:
        return None
    fwd, lat = tac.axes()
    lc, here = T.centroid(_p(x) for x in line1), _p(u)
    du = T.dot((here[0] - lc[0], here[1] - lc[1]), fwd)
    if du <= -SV2_BEHIND_M or T.dot((dest[0] - lc[0], dest[1] - lc[1]), fwd) >= 0:
        return None
    lu, half = T.dot((here[0] - lc[0], here[1] - lc[1]), lat), tac.line_halfwidth(line1, lc, lat)
    if abs(lu) < half:   # in front of the own line: first sideways past its end, away from the enemy rider
        s = -1 if T.dot((e["x"] - here[0], e["z"] - here[1]), lat) > 0 else 1
        wp = T.add(T.add(lc, lat, s * (half + SV2_FLANK_M)), fwd, max(du, 0.0))
    else:
        s = 1 if lu > 0 else -1
        wp = T.add(T.add(lc, lat, s * (half + SV2_FLANK_M)), fwd, -SV2_BACK_M)
    wp = tac.clear_path(here, wp, foes, lat, s, e["id"])   # pushed outwards until the way keeps clear of the enemies
    if _d(wp, here) <= _SV().SV1_ARRIVE_M or not _away(here, e, wp):
        return None   # reached, or it would lead toward the enemy rider: straight to dest
    return (wp[0], wp[1])


def legs(tac, st, u, rec, e, foes):
    """The point the evade group runs to this tick: leg 1 of an abort while needed, else rec["to"]."""
    if rec.get("kind") == "abort":
        wp = via(tac, st, u, rec["to"], e, foes)
        if wp is not None:
            return wp
    return rec["to"]


def fixed(rec):
    """True when SV1 must not re-aim rec (an abort keeps its reserve point, a re-sprint its point)."""
    return rec.get("kind") == "abort" or rec.get("sprint") is not None


def resprint(tac, st, u, rec, e, d):
    """S4: the rider stands at its point (or the enemy came SV2_CLOSER_M closer than at the last sprint) while the
    forecast still sees e close in: SV2_SPRINT_M on, away from e and toward the own rear. Returns True on a sprint."""
    T, here = _T(), _p(u)
    at = _d(here, rec["to"]) <= _SV().SV1_ARRIVE_M
    if not at and (rec.get("sprint") is None or d > rec["sprint"] - SV2_CLOSER_M):
        return False
    if rec.get("kind") == "abort" and legs(tac, st, u, rec, e, foes=()) != rec["to"]:
        return False   # still on leg 1 round the own line
    a = T.norm(here[0] - e["x"], here[1] - e["z"])
    if a == (0.0, 0.0):
        a = T.norm(-tac.axes()[0][0], -tac.axes()[0][1])
    b = T.norm(-tac.axes()[0][0], -tac.axes()[0][1])
    v = T.norm(a[0] + b[0], a[1] + b[1]) if T.dot(a, b) > 0 else a
    to = T.add(here, v, SV2_SPRINT_M)
    rec["to"], rec["sprint"], rec["where"] = (to[0], to[1]), d, "re-sprint from %s" % e["id"]
    _SV()._say(tac, ("sv2sprint", u["id"], int(to[0]), int(to[1])), "SV2: %s re-sprints %.0f m: %s still closes in "
               "(%.0f m), runs to (%.0f, %.0f), no stand-still" % (u["id"], SV2_SPRINT_M, e["id"], d, to[0], to[1]), 0)
    return True


def abort_over(tac, st, u, rec, now):
    """C2: True when the enemy rider of the abort is gone for SV2_CALM_S (logged): the hammer may ride again."""
    e = (st.get("by_id") or {}).get(rec.get("ae"))
    if e is None or not _alive(e) or e.get("visible") is False:
        why = "gone"
    elif _d(_p(u), _p(e)) > SV2_GONE_M:
        why = "%.0f m away" % _d(_p(u), _p(e))
    elif any(x["id"] != u["id"] and _d(_p(x), _p(e)) < SV2_BOUND_M for x in tac.own(st)):
        why = "bound in melee"
    else:
        rec["gone"] = None
        return False
    if rec.get("gone") is None:
        rec["gone"] = now
    if now - rec["t0"] < SV2_MIN_S or now - rec["gone"] < SV2_CALM_S:
        return False
    tac.log("SV2: %s hammer re-try after %d s: enemy cavalry %s %s for %d s (the hammer's own cool-downs stay)" % (
        u["id"], now - rec["t0"], rec.get("ae"), why, now - rec["gone"]))
    return True


def note(rec):
    """tac.notes text of an evade record."""
    if rec.get("kind") == "abort":
        return "SV2: hammer aborted for enemy cavalry %s, rides %s, skirmish on" % (rec.get("ae"), rec.get("where"))
    return "SV1: evades %s, %s" % (rec.get("e"), rec.get("where"))
