"""twai_huntchain.py - GH5 (owner 01.12., game test 20261201_000321): the hunt on his general rides together.

Owner (01.12.): "why was there no general hunt by TWAI's general plus missile cavalry when my general rode forward
alone? That existed earlier." Battle 2 (GL 380 to 1069): JG1 counted A1.5 alone (ratio 0.7, need 1.5): since CAV2
(commit ed24246) our general counts in the JG1 cover only when he rides along, but JG1 never sent him. GN1 sent our
general A1.1 on E1.1 with ratio 2.3 counting A1.5 as a joiner, nothing ordered A1.5 along, A1.1 fought alone 22:03 to
22:14 (72 -> 59 men). CMD4 fell back on a solo ratio 1.03 while A1.1 was in melee with E1.1. Battle 3: a Claude
attack of the general became a hammer route (a move) and slipped past GW3's 100 m leash.

Rules (switch GH5_ON; hooks of a few lines in twai_javgeneral, twai_genplus, twai_cmdcav, twai_genclaude):
1. JG1 (cover_gen, jg1_tick, jg1_order): our general counts in a JG1 hunt's cover again when he is free (mounted, men
   share GN1_MEN, not worn, no GE1 job, not wavering, not in melee, no directive, retreat, withdraw, hands off, PT1
   lock or CMD4 membership, his group a role default, a JG1 group or a GN1 job on the same general, and JG1 may take
   him), the rider's path is direct and no foot of his stands within GH5_FOOT_M of his general (he rode forward
   alone). team() still decides whether he
   reaches the catch point in time, and verdict() then needs CMD4_GEN_R. When the hunt goes with him he is ordered
   along: "JG1 hunt <our general> <his general> general", an attack on his general at a run (claim JG1). A GN1 job on
   the same general already rides at him: no new order. GH5_JG1_LEASH (on since owner 01.12.): GN2's radius gate.
2. Mates (duel_start, apply, held): the forecast (twai_genescape.joiner) no longer counts a missile rider that a
   directive, retreat, withdraw, hands off or PT1 lock holds or GN1 may not take (game: A1.5 under "Plan: A1.5" was
   counted at 21:30 and never came). When GN1 starts a duel on his general and the forecast counts a missile rider as a
   joiner (twai_forecast._free_own within FC_WINDOW_S), that rider is ordered along; when our general rode with a JG1
   hunt and he is in melee with his general after it, the hunt's riders become mates too. A mate shoots his general
   (fire attack, keep range) while our general is not yet in melee with him and it has ammunition; it charges in
   melee ("melee" flag, SV2 contact) once our general is in melee or its ammunition is spent. Group "General GN1 mate
   <rider> <his general>" (claim GN1). A mate ends when his general dies, routs or is out of sight, the rider routs,
   is worn or wavering, gets a directive, retreat, withdraw or PT1 lock, or our general neither fights him nor has a
   GN1 duel or 2 against 1 on him for GH5_MATE_S.
3. CMD4 keep (melee_mates): own units already in melee with the group's target count in the running group's keep
   ratio (the general who left the group for GE2 "stays in melee" still fights the target).
4. GW3 (claude_route): Claude's attack directive for the general that became a hammer route (a "Claude:" move) is
   gated like an attack group: twai_genclaude.attack gets the directive's target (GN2 start_ok and end_why).
The mates' orders run in twai_javgeneral.apply (after the hunts), so JG1_ON off stops them too.
Logs "GH5: ..." once per change. Never raises (an error = the old rule, "GH5 error" once per battle). No import of
twai_tactics. Values chosen by us (owner: decisions left to us); the owner may change them.
"""
import sys

GH5_ON = True            # owner rule: new switches on; False = every hook gives the old behaviour
GH5_JG1_LEASH = True     # owner 01.12. ("the general should have a leash"): GN2's radius also for his JG1 ride (GH6)
GH5_FOOT_M = 100.0       # chosen by us: our general rides with a JG1 hunt only when no foot of his is this close to him
GH5_MATE_S = 5           # chosen by us: a mate stays this long after our general neither fights his general nor has a duel
MATE = "General GN1 mate "   # owner GN1 (twai_arbiter), class shape: the rider fights at our general's side
RIDE = "JG1 hunt %s %s general"   # owner JG1: our general rides with the javelin hunt


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5


def _mem(tac, now=None):
    m = tac.__dict__.get("_gh5")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # new battle
        m = tac.__dict__["_gh5"] = {"tick": None, "free": None, "why": "", "ride": None, "mates": {}, "said": {},
                                    "err": False}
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
            tac.log("GH5 error: %s: %s, old rule" % (type(ex).__name__, ex))
        except Exception:  # noqa: BLE001
            pass


def _general(tac, st):
    return next((u for u in tac.own(st) if tac.is_general(u) and not u.get("routing")
                 and (u.get("men") or 0) > 0), None)


def _group(groups, uid):
    return next((g for g in groups if uid in (g.get("units") or ())), None)


def _level(tac, uid):
    f = getattr(getattr(tac, "h1", None), "level", None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa: BLE001
        return None


def _blocked(tac, st, uid):
    """Why own unit uid is not free for a ride (directive, retreat, withdraw, hands off, PT1 lock), else None."""
    if uid in (getattr(tac, "directives", None) or {}):
        return "a directive"
    for k in ("withdrawn", "hands_off", "retreating"):
        if uid in (getattr(tac, k, None) or ()):
            return k.replace("_", " ")
    if _mod("twai_arbclaim").pt1_locked(tac, uid, st):
        return "a plan task"
    return None


# ---------------------------------------------------------------- 1. JG1: our general rides with the hunt
def _free_why(tac, st, groups, foes, g, gen, now):
    """None when our general g may ride with a JG1 hunt on his general gen, else the reason."""
    GS, GE, GNP = _mod("twai_genstrike"), _mod("twai_genescape"), _mod("twai_genplus")
    if not GS.mounted(tac, g) or GS.men_share(tac, g) < GNP.GN1_MEN or GE.worn(tac, g):
        return "worn or not mounted"
    if GE.job(tac, now) is not None:
        return "GE1 job"
    lv = _level(tac, g["id"])
    if lv is not None and lv >= GNP.GN1_END_LEVEL:
        return "wavering"
    if _mod("twai_noretreat").touching(g, foes):
        return "in melee"
    CH = _mod("twai_cavhold")
    near = [e for e in foes if e["id"] != gen["id"] and not e.get("routing") and not CH.rider(tac, e)
            and _d(e, gen) <= GH5_FOOT_M]
    if near:
        e = min(near, key=lambda x: _d(x, gen))
        return "his foot near him (%s %.0f m)" % (e["id"], _d(e, gen))
    why = _blocked(tac, st, g["id"])
    if why:
        return why
    if _mod("twai_cmdcav").member(tac, g["id"], now):
        return "the CMD4 group"
    grp = _group(groups, g["id"])
    name = str((grp or {}).get("name") or "General")
    own, cls = _mod("twai_arbiter").owner_of(name)
    if not (cls == "role" or own == "JG1" or (name.startswith("General GN1") and (grp or {}).get("target") == gen["id"])):
        return "job %s" % name
    if not _mod("twai_arbclaim").may_take(tac, g["id"], "JG1", now):
        return "claim"
    if GH5_JG1_LEASH:
        GR = _mod("twai_genradius")
        m = _mem(tac)
        riding = (m.get("ride") or {}).get("foe") == gen["id"]
        if riding and GR.end_why(tac, st, g, foes, "GH5 ride on %s" % gen["id"]):
            return "GN2 radius"
        if not riding and _mod("twai_huntleash").beyond(tac, st, g):   # GH6: no new ride from beyond 130 m
            return "GN2 radius"
        if not riding and not GR.start_ok(tac, st, g, (gen["x"], gen["z"]), foes, "GH5 ride on %s" % gen["id"],
                                          gen["id"]):
            return "GN2 radius"
    return None


def jg1_tick(tac, st, groups, foes, gen, now):
    """JG1 hook (once per tick before the riders): is our general free to ride with a hunt on gen (None: no hunt)?"""
    m = _mem(tac, now)
    m["free"], m["why"] = None, ""
    if not GH5_ON or gen is None:
        return
    try:
        g = _general(tac, st)
        if g is None:
            return
        why = _free_why(tac, st, groups, foes, g, gen, now)
        if why is None:
            m["free"] = g["id"]
        m["why"] = why or ""
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)


def cover_gen(tac, c0, f0, cands, fixed, direct):
    """JG1 _cover hook after CAV2: (cands, fixed) with our general back in when he is free and the path is direct.
    c0, f0: the lists before CAV2 cut them."""
    if not GH5_ON or not direct:
        return cands, fixed
    try:
        gid = _mem(tac).get("free")
        e = next((x for x in c0 if x["u"]["id"] == gid), None) if gid else None
        if e is None:
            return cands, fixed
        if all(x["u"]["id"] != gid for x in cands):
            cands = list(cands) + [e]
        if f0 is not None and fixed is not None and gid in f0 and gid not in fixed:
            fixed = list(fixed) + [gid]
        return cands, fixed
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return cands, fixed


def jg1_order(tac, st, groups, uid, gen, ids, direct, now):
    """JG1 hook after a hunt's order: our general counted in the cover (ids) rides with the hunt on gen."""
    if not GH5_ON or not ids or not direct:
        return
    try:
        m = _mem(tac)
        gid = m.get("free")
        if not gid or gid not in ids:
            return
        r = m.get("ride")
        if r is None or r["foe"] != gen["id"] or r["gid"] != gid:
            r = m["ride"] = {"gid": gid, "foe": gen["id"], "riders": set(), "t0": now, "seen": now}
            tac.log("GH5: our general %s rides with the JG1 hunt of %s on %s (counted in its cover)" % (
                gid, uid, gen["id"]))
        r["riders"].add(uid)
        r["seen"] = now
        grp = _group(groups, gid)
        name = str((grp or {}).get("name") or "")
        if name.startswith("General GN1") and (grp or {}).get("target") == gen["id"]:
            return   # a GN1 job on him already rides at him
        if name == RIDE % (gid, gen["id"]):
            return   # another hunt of this tick took him already
        new = {"name": RIDE % (gid, gen["id"]), "units": [gid], "task": "attack", "target": gen["id"], "run": True,
               "on_target_lost": "halt", "cycle": False}
        _mod("twai_arbiter").tag(new, "GH5")   # FX3: the meter names GH5, not JG1
        _mod("twai_arbclaim").take(tac, groups, gid, new, "JG1", "rides with the hunt on %s" % gen["id"], now)
        tac.notes[gid] = "GH5: rides with the JG1 hunt of %s on %s" % (uid, gen["id"])
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)


# ---------------------------------------------------------------- 2. mates of our general's fight on his general
def duel_start(tac, st, g, e, foes, own):
    """GN1 hook after the duel log: the missile riders the forecast counted as joiners ride along (mates)."""
    if not GH5_ON:
        return
    try:
        FC = _mod("twai_forecast")
        now = st.get("tick") or 0
        m = _mem(tac, now)
        for u in FC._free_own(tac, st, g, foes, own, e):
            if tac.db.role_of(u) != "missile_cav" or tac.is_general(u):
                continue
            t = FC.eta(tac, u, e, foes)
            if t is None or t > FC.FC_WINDOW_S or u["id"] in m["mates"]:
                continue
            m["mates"][u["id"]] = {"gid": g["id"], "foe": e["id"], "src": "GN1", "t0": now, "seen": now}
            tac.log("GH5: %s rides with our general %s on %s (counted in the GN1 forecast, +%.0f s)" % (
                u["id"], g["id"], e["id"], t))
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)


def held(tac, st, m):
    """Forecast hook (twai_genescape.joiner, missile riders): True when rider m will not come because a directive,
    retreat, withdraw, hands off or PT1 lock holds it or GN1 may not take it ("a plan task wins": it is no joiner)."""
    if not GH5_ON:
        return False
    try:
        now = st.get("tick") or 0
        why = _blocked(tac, st, m["id"]) or (None if _mod("twai_arbclaim").may_take(tac, m["id"], "GN1", now)
                                               else "claim")
        if why:
            _say(tac, ("held", m["id"]), "GH5: the forecast does not count %s (%s)" % (m["id"], why))
        else:
            _mem(tac)["said"].pop(("held", m["id"]), None)
        return bool(why)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return False


def _duel_on(tac, foe_id):
    j = (tac.__dict__.get("gn1") or {}).get("job")
    return bool(j) and j.get("kind") in ("duel", "cav") and j.get("foe") == foe_id   # a duel or a 2 against 1 on him


def _mate_end(tac, st, uid, rec, foes, now):
    """Why mate uid ends, or None."""
    by = st.get("by_id") or {}
    e, u, g = by.get(rec["foe"]), by.get(uid), by.get(rec["gid"])
    if e is None or e.get("routing") or (e.get("men") or 0) <= 0 or e.get("visible") is False:
        return "%s is dead, routs or is out of sight" % rec["foe"]
    if u is None or u.get("routing") or (u.get("men") or 0) <= 0:
        return "the rider routs or is gone"
    CH = _mod("twai_cavhold")
    if not CH._share_ok(tac, u):
        return "worn"
    lv = _level(tac, uid)
    if lv is not None and lv >= float(getattr(_mod("twai_spearring"), "SR1_WAVER_LEVEL", 4.0)):
        return "wavering"
    why = _blocked(tac, st, uid)
    if why:
        return why
    NR = _mod("twai_noretreat")
    if g is not None and not g.get("routing") and (NR.touching(g, [e]) or _duel_on(tac, e["id"])):
        rec["seen"] = now
    elif now - rec["seen"] >= GH5_MATE_S:
        return "our general %s no longer fights %s" % (rec["gid"], e["id"])
    return None


def _mate_group(tac, st, u, e, g):
    NR = _mod("twai_noretreat")
    ammo = u.get("ammo")
    melee = NR.touching(g, [e]) if g is not None else True
    try:
        melee = melee or (ammo is not None and float(ammo) <= 0)
    except (TypeError, ValueError):
        pass
    grp = {"name": MATE + "%s %s" % (u["id"], e["id"]), "units": [u["id"]], "task": "attack", "target": e["id"],
           "run": True, "on_target_lost": "halt", "cycle": False}
    _mod("twai_arbiter").tag(grp, "GH5")   # FX3: the meter names GH5, not GN1
    if melee:
        grp["melee"] = True
        st.setdefault("sv2_contact", set()).add(u["id"])   # SK1: a contact task, skirmish off
        s = st.get("sv1_skirm")
        if s:
            s.discard(u["id"])
    else:
        grp["keep_range_m"] = round(_mod("twai_javgeneral")._keep(tac, st, u))
        st.setdefault("sv1_skirm", set()).add(u["id"])
    return grp, melee


def apply(tac, st, groups, foes=None):
    """JG1 hook after the hunts (Tactician.step, before DD2, GH2, WR1 and ESC1): the ride bookkeeping and the mates'
    orders. Never raises."""
    if not GH5_ON:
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
    by = st.get("by_id") or {}
    NR, AC = _mod("twai_noretreat"), _mod("twai_arbclaim")
    r = m.get("ride")
    if r is not None and r["seen"] != now:   # no hunt took our general along this tick: the ride is over
        m["ride"] = None
        g, e = by.get(r["gid"]), by.get(r["foe"])
        bound = g is not None and e is not None and not e.get("routing") and NR.touching(g, [e])
        if bound:
            for uid in sorted(r["riders"]):
                if uid not in m["mates"]:
                    m["mates"][uid] = {"gid": r["gid"], "foe": r["foe"], "src": "JG1", "t0": now, "seen": now}
        tac.log("GH5: our general %s ends his ride with the JG1 hunt on %s (%s)" % (
            r["gid"], r["foe"], "in melee with him, %s ride%s along" % (", ".join(sorted(r["riders"])),
                                                                        "s" if len(r["riders"]) == 1 else "")
            if bound else "the hunt ends or goes on without him"))
        c = AC.claim_of(tac, r["gid"])
        if c and c.get("src") == "JG1":
            AC.release(tac, r["gid"])
    for uid in sorted(m["mates"]):
        rec = m["mates"][uid]
        why = _mate_end(tac, st, uid, rec, foes, now)
        if why:
            m["mates"].pop(uid, None)
            tac.log("GH5: %s stops riding with our general on %s (%s)" % (uid, rec["foe"], why))
            c = AC.claim_of(tac, uid)
            if c and c.get("src") == "GN1":
                AC.release(tac, uid)
            continue
        if not AC.may_take(tac, uid, "GN1", now):
            continue
        u, e, g = by[uid], by[rec["foe"]], by.get(rec["gid"])
        grp, melee = _mate_group(tac, st, u, e, g)
        AC.take(tac, groups, uid, grp, "GN1", "rides with our general on %s" % e["id"], now)
        _say(tac, ("mate", uid), "GH5: %s %s %s at our general's side" % (
            uid, "charges" if melee else "shoots", e["id"]))
        tac.notes[uid] = "GH5: %s %s with our general %s" % ("charges" if melee else "shoots", e["id"], rec["gid"])


# ---------------------------------------------------------------- 3. CMD4 keep: units in melee with the target count
def melee_mates(ctx, team, tgt):
    """CMD4 keep hook: own units (not in team) already in melee with the target tgt; [] without the switch."""
    if not GH5_ON or tgt is None:
        return []
    try:
        tac = ctx.tac
        NR = _mod("twai_noretreat")
        ids = {u["id"] for u in team}
        out = [u for u in ctx.own if u["id"] not in ids and not u.get("routing") and NR.touching(u, [tgt])]
        if out:
            _say(tac, ("cmd4", tgt["id"]), "GH5: CMD4 keep counts %s in melee with %s" % (
                ", ".join(sorted(u["id"] for u in out)), tgt["id"]))
        return out
    except Exception as ex:  # noqa: BLE001
        _err(ctx.tac, ex)
        return []


# ---------------------------------------------------------------- 4. GW3: Claude's hammer route of the general
def claude_route(tac, g, grp):
    """The target id of Claude's attack directive for the general g when his group grp is its hammer route (a
    "Claude:" move), else None."""
    if not GH5_ON or grp is None or grp.get("task") != "move" or not str(grp.get("name") or "").startswith("Claude:"):
        return None
    try:
        d = (getattr(tac, "directives", None) or {}).get(g["id"]) or {}
        return d.get("target") if d.get("action") == "attack" else None
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None
