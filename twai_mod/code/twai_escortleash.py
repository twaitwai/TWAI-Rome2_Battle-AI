"""twai_escortleash.py - ML1: escorts stay in the line, skirmishers at most their range ahead of it (owner 22.11.).

Why: game test 20261122_133832, owner: "in both battles the spears ran ahead of the whole army". MS1 (twai_mcover) sent
the line unit A1.8 as the escort of the javelins A1.10 to a place 20 m from their firing place, about 270 m ahead of
the block; in battle 1 a PT1 task moved the firing place into the enemy and A1.8 met E1.2 alone 100 m ahead.

Owner rules 22.11. (field battles only):
  1. The escort stays in the line: MS1 never sends a line 1 or line 2 unit to an escort place that lies more than
     ML1_TOL_M ahead of the line ("ML1: A1.8 stays in the line (no escort ahead of the line for A1.10)"). Without an
     escort MS1's own rule 2 puts the missiles behind the own foot.
  2. Before the lines meet (no line 1 foot unit in melee) a skirmisher (missile foot) stands at most its throwing range
     (json missile range, else the bridge range) ahead of the line. A firing place further ahead (its slot, a PT1 or
     Claude target deep in the enemy) is pulled back along fwd, the lateral place is kept: move group "Missiles covered
     ML1 <uid>" facing the target ("ML1: A1.10 firing place clamped to 80 m ahead of the line (was 240 m)").
  3. While enemy cavalry is free (MS1's free cavalry within MC_THREAT_CAV_M of the firing place, kept ML1_CALM_S after
     the last sight) a firing place ahead of the line becomes MS1's place behind the own foot: MC_HOLD_BACK_M behind the
     nearest own melee foot unit, at most at the line ("ML1: enemy cavalry E1.5 free: A1.10 stands behind the own foot").
The line: the line reference of AP1 (twai_anchorpace.line_ref: CO1's rearmost line 1 foot unit that is not stuck).
No line 1 foot unit: no change. Hooks: inside twai_mcover._cover_groups (firing place and both escort picks).
Field only (twai_linekeep.gate). Never raises: on an error MS1 goes on as before. Switch ML1_ON.
The module gets tac as an argument (no import of twai_tactics or twai_mcover at load time: no cycle).

ML1b (fix 23.11., session 20261123_014110): rule 3 and the missile_groups flank shot took turns on A1.10 (steps -9 / +8
/ -10 m), because the "ahead" test had no hysteresis, the target changed every tick and the line reference jumped.
  - Stable line: the mean of AP1's line reference over the last ML1B_REF_S game seconds (one value per tick).
  - Hysteresis: rule 3 starts above ML1_TOL_M ahead and goes on while the place is more than ML1_TOL_M - ML1B_HYST_M
    ahead; a start or an end of rule 3 holds at least ML1B_HOLD_S game seconds (ticks are game seconds, SPD1).
  - Sideways: a firing place (or the unit) beyond the end of line 1 (more than ML1B_SIDE_M outside its outer edge)
    with free enemy cavalry within ML1B_CAV_M also goes behind the own foot (A1.10 was sent out to the open wing by
    a flank shot and broke, GL1548): "ML1: enemy cavalry E1.1 free: A1.10 stands behind the own foot".
Switch ML1B_ON (off: the old rule 3 test, exactly as before).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import twai_anchorpace as AP
import twai_linekeep as LK

ML1_ON = True            # owner 22.11.: new switches on; False = MS1 exactly as before
ML1_TOL_M = 10.0         # guessed: a place at most this far ahead of the line reference still counts as in the line
ML1_CALM_S = 10          # guessed: behind the foot until no enemy cavalry was free for this long (no flip-flop)
LINE_ROLES = ("line1", "line2")
ML1B_ON = True           # fix 23.11. (owner: new switches on); False = rule 3 exactly as before
ML1B_HYST_M = 10.0       # guessed: rule 3 goes on while the place is more than ML1_TOL_M - this ahead of the line
ML1B_HOLD_S = 5          # guessed: a start or an end of rule 3 holds at least this many game seconds
ML1B_REF_S = 5           # guessed: the line reference is the mean over this many game seconds
ML1B_SIDE_M = 10.0       # guessed: beyond the line end means more than this outside the outer edge of line 1
ML1B_CAV_M = 120.0       # guessed: free enemy cavalry this close makes the open flank dangerous


def _mc():
    return LK._mod("twai_mcover")


def _mem(tac, st):
    now = st.get("tick") or 0
    m = LK.memory(tac, "_ml1")
    if m.get("tick") is not None and now < m["tick"]:   # a new battle
        m.clear()
    m["tick"] = now
    return m


def _range(tac, u):
    d = tac.db.get(u["type"]) or {}
    r = (d.get("missile") or {}).get("range") or u.get("range")
    try:
        r = float(r)
    except (TypeError, ValueError):
        return None
    return r if r > 0 else None


def _contact(tac, st):
    foes = tac.foes(st)
    return any(LK.foot(tac, a) and LK.melee(a, foes) for a in tac.with_role(st, "line1"))


def place(tac, st, groups, by_unit, u, g, sp, cav, cover):
    """Firing place sp of the missile foot unit u under its group g after rules 2 and 3 (module text). Returns the
    new firing place, or None when ML1 put the unit behind the own foot (MS1 goes on with the next unit). groups and
    by_unit are changed in place. Never raises: sp on an error."""
    if not ML1_ON:
        return sp
    try:
        if not LK.gate(tac, st):
            return sp
        return _place(tac, st, groups, by_unit, u, g, sp, cav, cover)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "ML1", e)
        return sp


def _ref_mean(m, ref, now):
    """ML1b: the mean of the line reference over the last ML1B_REF_S game seconds (one value per tick)."""
    h = m.setdefault("refs", [])
    if h and h[-1][0] == now:
        h[-1] = (now, ref)
    else:
        h.append((now, ref))
    h[:] = [x for x in h if now - x[0] < ML1B_REF_S]
    return sum(x[1] for x in h) / len(h)


def _tol(m, uid):
    """ML1b: the "ahead" limit, lower while rule 3 holds the unit (hysteresis)."""
    on = (m.get("r3") or {}).get(uid)
    return ML1_TOL_M - ML1B_HYST_M if on and on[1] else ML1_TOL_M


def _hold3(m, uid, now, want):
    """ML1b: the rule 3 decision, kept at least ML1B_HOLD_S after its last change. The first start is at once."""
    r = m.setdefault("r3", {})
    old = r.get(uid)
    if old is None:
        if want:
            r[uid] = (now, True)
        return bool(want)
    if bool(want) != old[1] and now - old[0] >= ML1B_HOLD_S:
        r[uid] = (now, bool(want))
        return bool(want)
    return old[1]


def _flank(tac, st, u, sp, cav):
    """ML1b: the firing place or the unit stands beyond the end of line 1 with free enemy cavalry near."""
    lat = LK.axes(tac)[1]
    ln = [a for a in tac.with_role(st, "line1") if LK.foot(tac, a) and a["id"] != u["id"] and not TRIP.rt(a, "T01-162", "twai_escortleash._flank")
          and not AP._missile(tac, a)]
    if not ln or not cav:
        return False
    lo = min(LK.dot(LK.p_(a), lat) - LK.width(a) / 2.0 for a in ln) - ML1B_SIDE_M
    hi = max(LK.dot(LK.p_(a), lat) + LK.width(a) / 2.0 for a in ln) + ML1B_SIDE_M
    for p in (sp, LK.p_(u)):
        if not lo <= LK.dot(p, lat) <= hi and any(LK.d_(LK.p_(e), p) <= ML1B_CAV_M for e in cav):
            return True
    return False


def _place(tac, st, groups, by_unit, u, g, sp, cav, cover):
    MC = _mc()
    ref = AP.line_ref(tac, st)
    if ref is None:
        return sp
    m = _mem(tac, st)
    said = m.setdefault("said", {})
    seen = m.setdefault("cav", {})
    uid, now = u["id"], st.get("tick") or 0
    fwd = LK.axes(tac)[0]
    if cav:
        seen[uid] = (now, min(cav, key=lambda e: LK.d_(LK.p_(e), sp))["id"])
    rec = seen.get(uid)
    free = bool(rec) and now - rec[0] < ML1_CALM_S
    ahead = LK.dot(sp, fwd) - ref[0]
    if ML1B_ON:   # ML1b: stable line, hysteresis, hold, open flank
        ahead = LK.dot(sp, fwd) - _ref_mean(m, ref[0], now)
        go = _hold3(m, uid, now, free and bool(cover) and (
            ahead > _tol(m, uid) or _flank(tac, st, u, sp, cav))) and bool(cover)
    else:
        go = free and ahead > ML1_TOL_M and cover
    if go:
        # rule 3: enemy cavalry free -> behind the own foot (MS1's place), never ahead of the line
        esc = (tac.__dict__.get("mc_escort") or {}).get(uid)
        pool = [a for a in cover if a["id"] != esc] or cover
        c = min(pool, key=lambda a: LK.d_(LK.p_(a), LK.p_(u)))
        dc = LK.dot(LK.p_(c), fwd)
        k = min(dc, ref[0] + ML1_TOL_M) - MC.MC_HOLD_BACK_M - dc
        hp = (c["x"] + fwd[0] * k, c["z"] + fwd[1] * k)
        e = (st.get("by_id") or {}).get(rec[1])
        face = [e["x"], e["z"]] if e else [hp[0] + fwd[0] * 300.0, hp[1] + fwd[1] * 300.0]
        MC._take_out(groups, uid)
        (tac.__dict__.get("mc_escort") or {}).pop(uid, None)   # no escort ahead: it stays in its line place
        ng = {"name": "Missiles covered %s" % uid, "units": [uid], "task": "move", "to": [hp[0], hp[1]],
              "shape": "free", "positions": [{"unit": uid, "x": hp[0], "z": hp[1]}], "face": face, "run": True}
        groups.append(ng)
        by_unit[uid] = ng
        LK.note(tac, uid, "ML1: enemy cavalry %s free: stays behind %s" % (rec[1], c["id"]))
        LK.say(tac, said, uid, ("cav", rec[1]), "ML1: enemy cavalry %s free: %s stands behind the own foot" % (
            rec[1], uid))
        return None
    rng = _range(tac, u)
    if rng is None or ahead <= rng or _contact(tac, st):
        if not (free and (said.get(uid) or ("",))[0] == "cav"):
            said.pop(uid, None)   # the next clamp or cavalry hold is logged again
        return sp
    # rule 2: at most the throwing range ahead of the line before the lines meet
    nsp = (sp[0] - fwd[0] * (ahead - rng), sp[1] - fwd[1] * (ahead - rng))
    t = (st.get("by_id") or {}).get(g.get("target") or "") if g.get("task") == "attack" else None
    face = [t["x"], t["z"]] if t else list(g.get("face") or [nsp[0] + fwd[0] * 300.0, nsp[1] + fwd[1] * 300.0])
    MC._take_out(groups, uid)
    ng = {"name": "Missiles covered ML1 %s" % uid, "units": [uid], "task": "move", "to": [nsp[0], nsp[1]],
          "shape": "free", "positions": [{"unit": uid, "x": nsp[0], "z": nsp[1]}], "face": face,
          "run": bool(g.get("run"))}
    groups.append(ng)
    by_unit[uid] = ng
    LK.note(tac, uid, "ML1: at most %d m ahead of the line" % round(rng))
    LK.say(tac, said, uid, ("clamp", round(rng)), "ML1: %s firing place clamped to %d m ahead of the line (was %d m)" % (
        uid, round(rng), round(ahead)))
    return nsp


def escort_ok(tac, st, a, sp, threat, mid):
    """Rule 1: may MS1 send the unit a as the escort of the missiles mid (firing place sp, threat)? False for a line 1
    or line 2 unit whose escort place (MC_ESCORT_FRONT_M from sp towards the threat, as MS1 puts it) lies more than
    ML1_TOL_M ahead of the line. True for every other unit, outside the field battle and on an error."""
    if not ML1_ON:
        return True
    try:
        if (tac.roles or {}).get(a["id"]) not in LINE_ROLES or not LK.gate(tac, st):
            return True
        ref = AP.line_ref(tac, st)
        if ref is None:
            return True
        front = _mc().MC_ESCORT_FRONT_M
        dn = LK.d_(LK.p_(threat), sp)
        k = front / dn if dn > 1.0 else 0.0
        ep = (sp[0] + (threat["x"] - sp[0]) * k, sp[1] + (threat["z"] - sp[1]) * k)
        told = _mem(tac, st).setdefault("esc", {})
        if LK.dot(ep, LK.axes(tac)[0]) - ref[0] <= ML1_TOL_M:
            told.pop((a["id"], mid), None)
            return True
        LK.say(tac, told, (a["id"], mid), "out",
               "ML1: %s stays in the line (no escort ahead of the line for %s)" % (a["id"], mid))
        return False
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "ML1", e)
        return True
