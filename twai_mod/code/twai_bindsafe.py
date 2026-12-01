"""twai_bindsafe.py - SKV1 (owner condition 01.12. on the SKB1 values): an SKB1 foot binder goes out for an enemy
skirmisher only while no free enemy rider can reach it before it is back at our line, and it runs back in time when one
can, also a rider that approaches at an angle.

Why: owner 01.12. on SKB1 (80 m in front, 100 m rider check): "fine, as long as approaching cavalry is taken into
account, also when it approaches obliquely and not directly, and they pull back to the line in time". Finding: SKB1
checked enemy riders only for rider binders (straight 100 m from the skirmisher). A line 2 or reserve foot binder had no
rider test at all; in a full step scene its bind held until the rider rode into it (end "in melee with another enemy"),
and after the end its role group walked it back. Our own missile foot needs no fix: MS1/ML1 rule 3 sends it behind the
own foot at a run once a free enemy rider is within MC_THREAT_CAV_M (400 m) of its firing place, whatever its heading.

Rule (foot binders only; the rider tier keeps SKB1's 100 m check):
  1. The way back: behind the nearest gap of our line (two neighbours of LH1's line, the binder left out, with at least
     SKV1_GAP_M between their edges) or the nearest line end (SKV1_END_M outside the outer edge). The line point lies
     at the depth of the gap's front unit, the back spot SKV1_BACK_M behind it.
  2. Riders: SV2's cavalry ring filter (twai_skirmintent.ring, reused): an enemy rider of LH1's free list, visible,
     no missile rider, not bound (an own unit within SV2_BOUND_M), and not clearly riding away from the binder
     (twai_skirmevade.approach at most -SV2_AWAY_MPS). No direct bearing or closing rate is needed, so a rider that
     approaches at an angle counts like one that comes straight; SV2's own reach (SV1_LEAD_S) is too short for foot.
  3. Time to intercept (pure pursuit, as ESC1's forecast; speed_run of both from the unit json, ESC1's turn and start
     loss for the binder): danger when the rider, ridden straight at the running binder, comes within the ESC1 pursuer
     range (twai_chaserun.WR1_SEE_M, 150 m) before the binder stands at the back spot plus SKV1_MARGIN_S. Why not at
     contact: ESC1 lets no foot unit turn its back on a faster rider within that range without own spears at the end of
     the run (owner 23.11.); a later run back would be stopped there ("ESC1 ... faces"). This is CMD7b's eta rule
     (eta <= way back + margin) for enemy riders.
  4. Start: SKB1 takes no foot binder that would be in danger standing at the skirmisher, or where it stands now.
  5. Hold: a foot job in danger ends "lost: enemy rider ..." (SKB1's retry pause) and the binder runs to the back spot
     in its own group "SKV1 back <uid>" (arbiter class safety). The run ends at the back spot (SKV1_HOME_M), behind it,
     after SKV1_MAX_S, when the unit routs, touches an enemy, or a later writer took it last step.
Hooks: twai_skirmbind (_binder start test, _end hold test, apply back runs). Log prefix "SKV1:", state tac._skv1.
Never raises (an error: SKB1 as before). Switch SKV1_ON.
"""
import twai_linekeep as LK

SKV1_ON = True            # owner condition 01.12. (new switches on); False = SKB1 exactly as before
SKV1_MARGIN_S = 4.0       # as CMD7B_MARGIN_S: behind the line at least this long before the rider's contact
SKV1_GAP_M = 10.0         # guessed: this much room between two neighbours' edges is a gap
SKV1_END_M = 15.0         # guessed: a line end point lies this far outside the outer edge
SKV1_BACK_M = 25.0        # as CMD7B_BACK_M: the back spot lies this far behind the line point
SKV1_HOME_M = 10.0        # guessed: the run back ends this close to the back spot
SKV1_MAX_S = 40           # as SKB1_MAX_S: the run back ends after this long at the latest
NAME = "SKV1 back %s"


def _now(st):
    return st.get("tick") or 0


def _mem(tac, now):
    m = tac.__dict__.get("_skv1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_skv1"] = {"tick": None, "back": {}, "said": {}}
    m["tick"] = now
    return m


def _esc():
    return LK._mod("twai_escape")


def _say(tac, m, key, text):
    if m["said"].get(key[0]) != key:
        m["said"][key[0]] = key
        tac.log(text)


def back_spot(tac, u, line):
    """(line point, back spot, text) behind the nearest gap or end of line (u left out), None without a line."""
    others = [a for a in line if a["id"] != u["id"]]
    if not others:
        return None
    fwd, lat = LK.axes(tac)
    rows = sorted(((LK.dot(LK.p_(a), lat), LK.width(a) / 2.0, LK.dot(LK.p_(a), fwd), a["id"]) for a in others))
    cand = []
    for (l1, w1, f1, i1), (l2, w2, f2, i2) in zip(rows, rows[1:]):
        if (l2 - w2) - (l1 + w1) >= SKV1_GAP_M:
            cand.append(((l1 + w1 + l2 - w2) / 2.0, max(f1, f2), "gap %s/%s" % (i1, i2)))
    cand.append((rows[0][0] - rows[0][1] - SKV1_END_M, rows[0][2], "line end at %s" % rows[0][3]))
    cand.append((rows[-1][0] + rows[-1][1] + SKV1_END_M, rows[-1][2], "line end at %s" % rows[-1][3]))
    pu = LK.p_(u)

    def pt(lv, fv):
        return (fwd[0] * fv + lat[0] * lv, fwd[1] * fv + lat[1] * lv)
    lv, fv, txt = min(cand, key=lambda c: (LK.d_(pu, pt(c[0], c[1])), c[2]))
    return pt(lv, fv), pt(lv, fv - SKV1_BACK_M), txt


def riders(tac, st, u, free, now):
    """The enemy riders of LH1's free list that SV2's cavalry ring would count against u (rule 2), without its reach."""
    IN, SV, T = LK._mod("twai_skirmintent"), LK._mod("twai_skirmevade"), LK.T()
    own = [x for x in tac.own(st) if x["id"] != u["id"]]
    out = []
    for e, _d in free:
        r = SV._role(tac, e)
        if not LK.mounted(tac, e) or T.is_missile(r) or e.get("visible") is False or e.get("routing") \
                or (e.get("men") or 0) <= 0 or any(LK.d_(LK.p_(x), LK.p_(e)) < IN.SV2_BOUND_M for x in own):
            continue
        v = SV.approach(tac, e, u, now)
        if v is not None and v <= -IN.SV2_AWAY_MPS:
            continue   # clearly rides away (SV2)
        out.append(e)
    return out


def reach_time(u, to, e, vu, ve, start, reach, end):
    """First time t (s, up to `end`) at which rider e (speed ve, ridden straight at the runner) comes within `reach` of
    u running to `to` at vu after `start` s; None when it never does (ESC1's forecast with a free reach)."""
    here, ep = LK.p_(u), LK.p_(e)
    L = LK.d_(here, to)
    ux, uz = ((to[0] - here[0]) / L, (to[1] - here[1]) / L) if L > 1e-6 else (0.0, 0.0)
    step = float(getattr(_esc(), "ESC1_STEP_S", 0.5))
    t = 0.0
    while t <= end + 1e-9:
        s = min(max(0.0, t - start) * vu, L)
        if LK.d_((here[0] + ux * s, here[1] + uz * s), ep) - reach <= ve * t:
            return t
        t += step
    return None


def danger(tac, st, u, line, free):
    """(rider, time s, run s, back) of the free enemy rider that first comes within the ESC1 pursuer range of u
    before u stands at its back spot + SKV1_MARGIN_S (rule 3), else None. back = back_spot(); None without a line or
    known speeds."""
    bk = back_spot(tac, u, line)
    if bk is None:
        return None
    ESC = _esc()
    vu = ESC.speed(tac, u)
    if not vu:
        return None
    to = bk[1]   # the whole run to the back spot, as ESC1 judges the move
    start = ESC.loss(u, to)
    run = start + LK.d_(LK.p_(u), to) / vu
    reach = float(getattr(LK._mod("twai_chaserun"), "WR1_SEE_M", 150.0))
    best = None
    for e in riders(tac, st, u, free, _now(st)):
        ve = ESC.speed(tac, e)
        if not ve:
            continue
        t = reach_time(u, to, e, vu, ve, start, reach, run + SKV1_MARGIN_S)
        if t is not None and (best is None or t < best[1]):
            best = (e, t, run, bk)
    return best


def start_ok(tac, st, u, e, line, free):
    """Hook twai_skirmbind._binder: may foot unit u go for the skirmisher e (rule 4)? Never raises (True)."""
    if not SKV1_ON:
        return True
    try:
        at = dict(u, x=e["x"], z=e["z"], moving=False)   # where it will fight
        for v in (at, u):
            d = danger(tac, st, v, line, free)
            if d is not None:
                m = _mem(tac, _now(st))
                _say(tac, m, (u["id"], "start", e["id"], d[0]["id"]),
                     "SKV1: %s not sent on %s: enemy rider %s in pursuit range in %.0f s, behind the line in %.0f s"
                     % (u["id"], e["id"], d[0]["id"], d[1], d[2]))
                return False
        return True
    except Exception as x:  # noqa: BLE001
        LK.err(tac, "SKV1", x)
        return True


def end_why(tac, st, u, job, line, free):
    """Hook twai_skirmbind._end (foot tiers): the end reason when an enemy rider endangers the binder, which then runs
    back (rule 5); else None. Never raises (None)."""
    if not SKV1_ON or job.get("tier") == "rider":
        return None
    try:
        d = danger(tac, st, u, line, free)
        if d is None:
            return None
        now = _now(st)
        m = _mem(tac, now)
        e, caught, arrive, bk = d
        m["back"][u["id"]] = {"t0": now, "t1": now, "to": bk[1], "rider": e["id"], "via": bk[2]}
        tac.log("SKV1: %s runs back behind the %s: enemy rider %s in pursuit range in %.0f s, behind the line in %.0f s"
                % (u["id"], bk[2], e["id"], caught, arrive))
        return "lost: enemy rider %s (SKV1)" % e["id"]
    except Exception as x:  # noqa: BLE001
        LK.err(tac, "SKV1", x)
        return None


def back(tac, st, groups, foes, line):
    """Hook twai_skirmbind.apply: the running back moves (rule 5); returns LH1's line without them. Never raises."""
    if not SKV1_ON:
        return line
    try:
        m = _mem(tac, _now(st))
        if not m["back"]:
            return line
        return _back(tac, st, groups, foes, line, m)
    except Exception as x:  # noqa: BLE001
        LK.err(tac, "SKV1", x)
        return line


def _back(tac, st, groups, foes, line, m):
    now = _now(st)
    by = st.get("by_id") or {x["id"]: x for x in st.get("units") or []}
    fwd = LK.axes(tac)[0]
    SKB = LK._mod("twai_skirmbind")
    for uid in sorted(m["back"]):
        rec = m["back"][uid]
        u = by.get(uid)
        why = None
        if u is None or (u.get("men") or 0) <= 0 or u.get("routing"):
            why = "routs"
        elif LK.melee(u, [f for f in foes if not SKB.skirmisher(tac, f)]):
            why = "touches an enemy"   # the bound skirmisher does not hold it: it breaks off from slingers
        elif LK.d_(LK.p_(u), rec["to"]) <= SKV1_HOME_M or LK.dot(LK.p_(u), fwd) <= LK.dot(rec["to"], fwd):
            why = "behind the line"
        elif now - rec["t0"] >= SKV1_MAX_S:
            why = "%d s" % SKV1_MAX_S
        elif rec["t1"] != getattr(tac, "tick", None) and getattr(tac, "last_groups", None):
            g = LK.group_of(tac.last_groups).get(uid)
            if g is None or g.get("name") != NAME % uid:
                why = "taken by %s" % (LK.owner(g)[0] if g is not None else "no group")
        if why:
            tac.log("SKV1: %s run back ends (%s)" % (uid, why))
            m["back"].pop(uid)
            continue
        to = rec["to"]
        new = {"name": NAME % uid, "units": [uid], "task": "move", "to": [to[0], to[1]], "shape": "free",
               "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "run": True,
               "face": [to[0] + fwd[0] * 100.0, to[1] + fwd[1] * 100.0]}
        LK.put(groups, uid, new)
        LK.note(tac, uid, "SKV1: back behind the %s (enemy rider %s)" % (rec["via"], rec["rider"]))
    return [x for x in line if x["id"] not in m["back"]]
