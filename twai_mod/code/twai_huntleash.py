"""twai_huntleash.py - GH6 (owner 01.12.): the hunt group re-checks its fight when the general's leash holds him back.

Owner (01.12.): "Yes, the general should have a leash and not run too far away. The attack of the other units should
stop if they would be outnumbered without the general." The leash itself stays GN2's (twai_genradius: 100 m from his
place behind the centre, 130 m for a running job, no faster rider on the way back); GH5_JG1_LEASH (twai_huntchain) now
puts it on our general's JG1 ride too.

Rules (switch GH6_ON):
1. Event: GN2 refuses a start (start_ok) or ends a running job (end_why) of our general; GN1, SU1, GW3 (Claude's
   attack), CS1/CS2, GH5's JG1 ride and LR1 all ask GN2. Hook leash() in twai_genradius records it (never raises).
2. Target: the event's target (start_ok skip) or, without one, every target our general was with (his group's target
   last tick, his GN1 job, his GH5 ride) within GH6_WITH_S. Only a target he was with counts (a start refused on a
   target he never rode at changed nothing for the helpers). No re-check while he still attacks or touches it.
3. The helpers on that target re-check the fight WITHOUT our general, with the thresholds of their own start:
   - JG1 hunt riders on his general: twai_javgeneral.check without our general and without the running hunt, so
     verdict() needs CMD4_SOLO_R (1.5) against the catching threats, no keep band (JG1_KEEP_D), no hold (JG1_HOLD_S).
     No catching threat: the hunt goes on. Inferior: the hunt ends (JG1 _end: cool down, claim released).
   - GH5 mates on his unit: the GN1 forecast (twai_forecast.decide) with the mate as rider and the other mates:
     FC_GO_R 1.2 with escape ok, FC_ALONE_R 2.0 alone. Inferior: the mate ends now (else GH5's GH5_MATE_S rule).
   - CMD4 group charging or screening against the target, our general not a member: twai_cmdcav.value of its members
     without him against its answer list plus the target, start ratio CMD4_SOLO_R. Inferior: the group falls back.
   A helper already in melee is left to its disengage rules. The helper falls back to its normal role (next writers).
Runs in Tactician.step before CMD4, JG1 and GH5's mates (a GN2 end inside JG1's tick is seen one tick later).
Logs "GH6: A1.5 stops the hunt on E1.1 (without the general ratio 0.7)", "GH6: A1.5 keeps the hunt on E1.1 without the
general (ratio 1.8)", once per change. Never raises ("GH6 error" once per battle, old rule). No import of twai_tactics.
"""
import sys

GH6_ON = True        # owner rule: new switches on; False = no leash events, no re-check (the old behaviour)
GH6_WITH_S = 3       # chosen by us: our general counts as "with" a target this long after his last group or job on it


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _mem(tac, now=None):
    m = tac.__dict__.get("_gh6")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # new battle
        m = tac.__dict__["_gh6"] = {"tick": None, "ev": [], "with": {}, "said": {}, "err": False}
    if now is not None:
        m["tick"] = now
    return m


def _say(tac, key, text):
    s = _mem(tac)["said"]
    if s.get(key) != text:
        if len(s) > 80:
            s.clear()
        s[key] = text
        tac.log(text)


def _err(tac, ex):
    m = _mem(tac)
    if not m["err"]:
        m["err"] = True
        try:
            tac.log("GH6 error: %s: %s, old rule" % (type(ex).__name__, ex))
        except Exception:  # noqa: BLE001
            pass


def _r(v):
    return "%.2f" % v if v is not None else "none"


def leash(tac, st, who, target=None):
    """GN2 hook (start_ok refused, end_why ended): records the leash event of this tick. Never raises."""
    if not GH6_ON:
        return
    try:
        now = (st or {}).get("tick") or 0
        m = _mem(tac)
        e = (now, str(who), target)
        if e in m["ev"]:
            return   # a start refused again in the same tick
        if len(m["ev"]) > 40:
            del m["ev"][:-40]
        m["ev"].append(e)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)


def beyond(tac, st, g):
    """GH5 hook (a new JG1 ride of our general g): True when he stands beyond GN2's running limit (radius + slack)
    from his place. GN2's start gate checks only the target point, so a general just ended at 143 m was sent again
    the next tick (ride on, ride off). Never raises (False)."""
    if not GH6_ON:
        return False
    try:
        GR = _mod("twai_genradius")
        if not GR.GN2_ON or not GR._field(tac):
            return False
        h = GR.home(tac, st)
        return GR._d(h, (g["x"], g["z"])) > GR.GN2_RADIUS_M + GR.GN2_SLACK_M
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return False


def _general(tac, st):
    return next((u for u in tac.own(st) if tac.is_general(u) and not u.get("routing")
                 and (u.get("men") or 0) > 0), None)


def _targets_of(tac, gid, groups, ride=True):
    """Targets of our general: his attack group's target in groups, his GN1 job, his GH5 ride (ride: last tick's record,
    GH5 ends it only after this hook)."""
    out = set()
    g = next((x for x in (groups or ()) if gid in (x.get("units") or ())), None)
    if g is not None and g.get("target") and g.get("task") == "attack":   # GE3 "meets" moves name a target too
        out.add(g["target"])
    j = (tac.__dict__.get("gn1") or {}).get("job")
    if j and j.get("foe"):
        out.add(j["foe"])
    r = (tac.__dict__.get("_gh5") or {}).get("ride")
    if ride and r and r.get("gid") == gid and r.get("foe"):
        out.add(r["foe"])
    return out


def apply(tac, st, groups, foes=None):
    """Tactician.step hook (before CMD4 and JG1): the leash events of the last tick and this one. Never raises."""
    if not GH6_ON:
        return
    keep = list(groups)
    try:
        _apply(tac, st, groups, foes if foes is not None else tac.foes(st))
    except Exception as ex:  # noqa: BLE001
        groups[:] = keep
        _err(tac, ex)


def _apply(tac, st, groups, foes):
    now = st.get("tick") or 0
    m = _mem(tac, now)
    ev, m["ev"] = [e for e in m["ev"] if 0 <= now - e[0] <= 1], []
    g = _general(tac, st)
    if g is None:
        m["with"] = {}
        return
    for t in _targets_of(tac, g["id"], getattr(tac, "last_groups", None)):   # last tick's final groups
        m["with"][t] = now
    m["with"] = {t: s for t, s in m["with"].items() if now - s <= GH6_WITH_S}
    if not ev:
        return
    by = st.get("by_id") or {}
    NR = _mod("twai_noretreat")
    still = _targets_of(tac, g["id"], groups, False) | {e["id"] for e in NR.touching(g, foes)}
    hit = {}
    for _t, who, tgt in ev:
        for t in ([tgt] if tgt else list(m["with"])):
            if t in m["with"] and t not in still:
                hit.setdefault(t, who)
    for t in sorted(hit):
        e = by.get(t)
        if e is None or e.get("routing") or (e.get("men") or 0) <= 0:
            continue
        _say(tac, ("ev", t), "GH6: our general %s is held back from %s (GN2 %s): his hunt group re-checks without him"
             % (g["id"], t, hit[t]))
        own = [u for u in tac.own(st) if u["id"] != g["id"] and not u.get("routing")]
        _jg1(tac, st, g, e, own, foes, now)
        _mates(tac, st, g, e, own, foes, now)
        _cmd4(tac, st, g, e, foes, now)


def _stop(tac, uid, t, r):
    tac.log("GH6: %s stops the hunt on %s (without the general ratio %s)" % (uid, t, _r(r)))
    _mem(tac)["said"].pop(("keep", uid, t), None)
    tac.notes[uid] = "GH6: stops the hunt on %s (without the general)" % t


def _keep(tac, uid, t, r):
    _say(tac, ("keep", uid, t), "GH6: %s keeps the hunt on %s without the general (%s)" % (
        uid, t, "ratio %s" % _r(r) if r is not None else "no catching threat"))


def _jg1(tac, st, g, e, own, foes, now):
    JG = _mod("twai_javgeneral")
    jm = tac.__dict__.get("_jg1") or {}
    NR = _mod("twai_noretreat")
    by = st.get("by_id") or {}
    for uid, h in sorted((jm.get("hunts") or {}).items()):
        u = by.get(uid)
        if h.get("gid") != e["id"] or u is None or NR.touching(u, foes):
            continue
        info = {}
        go, _text, path, _how, _spot, _side = JG.check(tac, st, u, e, own, foes, JG.params(), h.get("side"), None, info)
        if path is None:
            continue   # no way to him: JG1's own check ends the hunt
        if go:
            _keep(tac, uid, e["id"], info.get("ratio"))
            continue
        _stop(tac, uid, e["id"], info.get("ratio"))
        JG._end(tac, jm, uid, "GH6: without the general ratio %s" % _r(info.get("ratio")), now)


def _mates(tac, st, g, e, own, foes, now):
    hm = tac.__dict__.get("_gh5") or {}
    mates = hm.get("mates") or {}
    on = sorted(uid for uid, rec in mates.items() if rec.get("foe") == e["id"])
    if not on:
        return
    FC, NR, AC = _mod("twai_forecast"), _mod("twai_noretreat"), _mod("twai_arbclaim")
    by = st.get("by_id") or {}
    for uid in on:
        u = by.get(uid)
        if u is None or u.get("routing") or NR.touching(u, foes):
            continue
        go, r = FC.decide(tac, st, u, e, foes, own, tuple(x for x in on if x != uid), who="GH6")
        if go:
            _keep(tac, uid, e["id"], r)
            continue
        mates.pop(uid, None)
        _stop(tac, uid, e["id"], r)
        c = AC.claim_of(tac, uid)
        if c and c.get("src") == "GN1":
            AC.release(tac, uid)


def _cmd4(tac, st, g, e, foes, now):
    CC = _mod("twai_cmdcav")
    cm = tac.__dict__.get("_cmd4")
    if not CC._fresh(cm, now) or cm.get("state") not in CC.ACTIVE or g["id"] in (cm.get("ids") or ()):
        return   # no running group, or our general rides in it (not held back from this fight)
    if cm.get("tgt") != e["id"] and e["id"] not in (cm.get("ans") or ()):
        return
    by = st.get("by_id") or {}
    NR = _mod("twai_noretreat")
    team = [by[i] for i in cm.get("ids") or () if i in by and not by[i].get("routing") and i != g["id"]]
    free = [u for u in team if not NR.touching(u, foes)]
    if not free:
        return
    ens = [by[i] for i in cm.get("ans") or () if i in by and not by[i].get("routing")]
    if all(x["id"] != e["id"] for x in ens):
        ens.append(e)
    r = float(CC.value(_mod("twai_cavhold").Ctx(tac, st), team, ens))
    if r >= CC.CMD4_SOLO_R:
        for u in free:
            _keep(tac, u["id"], e["id"], r)
        return
    for u in free:
        _stop(tac, u["id"], e["id"], r)
    CC._set(tac, cm, now, "fall", "cavalry group falls back (GH6: without the general ratio %s under %.1f): %s" % (
        _r(r), CC.CMD4_SOLO_R, ", ".join(u["id"] for u in team)))
