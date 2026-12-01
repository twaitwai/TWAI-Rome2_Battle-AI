"""twai_gallery.py - SE2 (owner 18.11.): siege attack, one unit pushes each gallery to a ladder or tower wall piece.

A gallery is mobile cover on wheels (light, medium, heavy gallery). It has no crew when the battle starts. The old
Z13z4 code (SiegeAttack.gallery_step, ATT_GAL_ON) never got one moving (G13w4: 9 units tried 90 s each, none took a
gallery). Cause in the Python side: it counted a gallery as taken only for a crew narrower than EQUIP_WIDTH_M within
ATT_VEH_NEAR_M, sent the push at once, dropped a crew wider than EQUIP_DROP_WIDTH_M and sent a new unit every 90 s.
The game's own script (e3_carthage/e3_common.lua, Use_Siege_Tower) makes a unit pick up a crewless tower with the same
call the bridge uses (uc:occupy_vehicle), waits until the unit is idle plus 15 s, and checks that the unit position is
the vehicle position. So no Lua change: the bridge order o=<id>,occupy,<i>,run stays as it is.

SE2 replaces gallery_step (hook at its call in SiegeAttack.step, switch SE2_ON):
1. Gallery: a vehicle of the v= lines in the assault or breach phase that never moved more than SE2_STILL_M, never had
   a crew (veh_crew, veh_job, veh_kind, SE1 wreck), with no carrier (sa.kinds) within ATT_VEH_CREW_M and no own unit on
   it. Classified once, then veh_kind = "gallery" (update_vehicles and SE1 leave it alone).
2. Only while a ladder or tower of ours has a wall piece (jobs on a wall piece, or a docked piece): exactly one waiting
   foot unit per gallery, the nearest within ATT_REOCC_M (no phalanx units if another is free), no escort. At most
   SE2_TRIES crews per gallery, none after ATT_GAL_GIVE_UP_S.
3. Take: occupy order until the unit stands within ATT_VEH_NEAR_M of the gallery at any width (G13v: crews that hold
   their tower stand 15 to 16 m from the v= point) after it walked (or SE2_TAKE_WAIT_S after the order), at most
   ATT_REOCC_MAX_S; that distance is its offset. Then no order for SE2_SETTLE_S, then a point move to ATT_GAL_OUT_M outside the wall piece (the
   wall piece with the fewest galleries, then the nearest; a wall piece without its assault any more: the next one).
4. Lost or stuck (twai_enginelost rules, SE1_GONE_S and SE1_STUCK_S out of melee) or the crew left its gallery twice
   (SE2_LEFT_M more than its offset for SE2_LEFT_S, the first time it occupies it again): SE1.drop_crew, back to the staging line, no new
   crew for that gallery.
5. At the wall piece (crew or gallery within ATT_GAL_AT_M, or SE2_WALL_S standing within EQUIP_FOOT_M) the gallery stays as cover and the crew
   holds it. When a tower or ladder of ours reached that piece (sa.docked) and its followers have room, the crew gets no
   SE2 order any more: update_follow sends it up there with that assault. An open gate or the city phase ends all
   gallery crews (in through the gate with the others).
GAL1 (twai_galdrop, switch GAL1_ON, bridge cap drop): rule 5 and every crew end above were Python only, the unit still
held its gallery in the game. Now any dock, an open gate or the end of the assault makes every crew let go first
(bridge o=<id>,drop, no order for a few seconds), also a lost crew at its live gallery; without cap drop as above.
Never raises. Logs start with "SE2:"."""
import sys

import twai_enginelost as SE1
import twai_galdrop as GD    # GAL1: the crews let go of their galleries after a dock or an open gate (GD.GAL1_ON)

SE2_ON = True
SE2_ON_M = 6.0          # nobody this close to a vehicle: no crew on it (e3_common.lua: unit position = vehicle position)
SE2_TAKE_WAIT_S = 8     # a unit that stood near the gallery from the start counts as on it only this long after the order
SE2_SETTLE_S = 15       # then no order this long before the push (e3_common.lua: idle, then 15 s)
SE2_LEFT_M = 15.0       # a pushing crew this much farther from its gallery than at the take (v= lag up to 5 s) ...
SE2_LEFT_S = 8          # ... this long left it
SE2_RETAKE = 1          # it occupies it again this often, then it goes back to the staging line
SE2_TRIES = 2           # crews per gallery at most (one retry; G13w4: 9 units)
SE2_STILL_M = 5.0       # a vehicle that moved more than this before it was classified had a crew
SE2_WALL_S = 10         # a crew standing this long within EQUIP_FOOT_M of its wall piece is there
SE2_LOG_S = 5           # the line "at the gallery" (distance, width) at most this often per crew


def _sg(sa):
    """The twai_siege module of this SiegeAttack (constants, outward), without an import cycle."""
    return sys.modules[type(sa).__module__]


def _mem(sa):
    m = getattr(sa, "se2", None)
    if m is None:
        m = sa.se2 = {"first": {}, "crewed": set(), "cls": {}, "gal": {}, "was": set(), "said": set(), "err": False}
    return m


def _log(sa, text):
    sa.tac.log("SE2: " + text)


def _keep(add, uid, why):
    add({"name": "Gallery %s" % uid, "units": [uid], "task": "keep"}, why)


def step(sa, st, rest, add):
    """SE2: the galleries of the siege attack (see the module text), in place of SiegeAttack.gallery_step. rest: the
    waiting foot of this tick; add(group, why) as in SiegeAttack.step. Never raises."""
    if not SE2_ON:
        return
    try:
        _step(sa, st, rest, add)
    except Exception as e:      # never let SE2 break the siege attack
        m = _mem(sa)
        if not m["err"]:
            m["err"] = True
            try:
                _log(sa, "error %s: %s (SE2 skips this tick)" % (type(e).__name__, e))
            except Exception:
                pass


def _track(sa, m, veh):
    """First seen position of every vehicle; vehicles that had a crew or moved before they were classified."""
    for i, v in veh.items():
        if i in m["cls"]:
            continue
        p = (v["x"], v["z"])
        q = m["first"].setdefault(i, p)
        if SE1._d(p, q) > SE2_STILL_M:
            m["crewed"].add(i)
    dead = (getattr(sa, "se1", None) or {}).get("dead") or {}
    for i in list(sa.veh_crew) + list(sa.veh_job) + list(dead) + [k for k, w in sa.veh_kind.items() if w != "gallery"]:
        if i not in m["cls"]:
            m["crewed"].add(i)


def _classify(sa, m, st, veh, own, now):
    sg, tac = _sg(sa), sa.tac
    crew_m = getattr(sg, "ATT_VEH_CREW_M", 30.0)
    carriers = [u for u in tac.own(st) if u["id"] in sa.kinds and u["id"] not in sa.no_equip]
    for i, v in sorted(veh.items()):
        if i in m["cls"]:
            continue
        p = (v["x"], v["z"])
        gal = not (i in m["crewed"] or i in sa.veh_kind or tac.city.is_inside(p[0], p[1]) is True
                   or any(SE1._d(SE1._p(u), p) <= crew_m for u in carriers)
                   or any(SE1._d(SE1._p(u), p) <= SE2_ON_M for u in own.values())
                   or sa.crew_at(own, p, None, veh, i) is not None)
        m["cls"][i] = gal
        if gal:
            m["gal"][i] = {"i": i, "state": "free", "uid": None, "since": now, "tries": 0, "last": p, "k": None}
            sa.veh_kind[i] = "gallery"
            _log(sa, "vehicle %d at (%.0f, %.0f) has no crew and never moved: a gallery (one unit pushes it to a "
                     "ladder or tower wall piece as cover)" % (i, p[0], p[1]))


def _pieces(sa):
    """Wall pieces of our ladders and towers: running wall piece jobs and pieces reached already (sa.docked)."""
    out = {}
    for j in sa.jobs.values():
        if j.get("what") == "wall piece" and not j.get("gallery") and j.get("pos") is not None:
            out[j["k"]] = tuple(j["pos"])
    for k, dk in sa.docked.items():
        out.setdefault(k, tuple(dk["pos"]))
    return out


def _target(sa, m, g, p, pieces):
    sg = _sg(sa)
    load = {}
    for h in m["gal"].values():
        if h is not g and h.get("uid") and h.get("k") is not None:
            load[h["k"]] = load.get(h["k"], 0) + 1
    k = min(sorted(pieces), key=lambda x: (load.get(x, 0), SE1._d(pieces[x], p)))
    wp = pieces[k]
    ov = sg.outward(sa.tac.city, wp)
    out_m = getattr(sg, "ATT_GAL_OUT_M", 8.0)
    g["k"], g["pos"] = k, wp
    g["out"] = (wp[0] + ov[0] * out_m, wp[1] + ov[1] * out_m) if ov is not None else wp


def _free(sa, m, g, text, state="done"):
    """The crew gets no SE2 order any more (it is one of the waiting foot again)."""
    uid = g.get("uid")
    if uid is not None:
        m["was"].add(uid)
        if sa.veh_crew.get(g["i"]) == uid:
            sa.veh_crew.pop(g["i"])
        _log(sa, "%s %s (vehicle %d)" % (uid, text, g["i"]))
    g["uid"], g["state"] = None, state


def _lost(sa, m, g, veh, d, why, short):
    """Gallery destroyed or stuck: the crew goes back to the staging line like an SE1 crew, the gallery gets no crew."""
    if GD.hold_lost(sa, m, g, veh, d, why, short):
        return      # GAL1: a crew still at its live gallery lets go first, then this again
    uid, i = g["uid"], g["i"]
    v = veh.get(i)
    SE1.drop_crew(sa, uid, g["k"], d, [i], (i, (v["x"], v["z"])) if v is not None else None, veh, why)
    m["was"].add(uid)
    g["uid"], g["state"] = None, "done"
    _log(sa, "%s %s: back to the staging line, the gallery (vehicle %d) gets no new crew" % (uid, short, i))


def _step(sa, st, rest, add):
    tac, m = sa.tac, _mem(sa)
    now = st.get("tick") or 0
    veh = st.get("vehicles") or {}
    own = {u["id"]: u for u in tac.own(st) if u.get("kind") == "inf"}
    _track(sa, m, veh)
    if GD.step(sa, m, st, rest, own, add, now, _free, _lost):
        return      # GAL1: after a dock or an open gate the crews let go of their galleries (bridge o=ID,drop)
    if sa.phase not in ("assault", "breach") or sa.open_gates:
        why = "a gate is open" if sa.open_gates else "the assault is over (phase %s)" % sa.phase
        for g in m["gal"].values():
            if g["uid"] is not None:
                _free(sa, m, g, "leaves its gallery, %s" % why)
        return
    if veh:
        _classify(sa, m, st, veh, own, now)
    pieces = _pieces(sa)
    by = {u["id"]: u for u in rest}
    for i, g in sorted(m["gal"].items()):
        if g["state"] in ("done", "drop"):     # GAL1: "drop" = the crew lets go now (twai_galdrop)
            continue
        kind, crew = sa.veh_kind.get(i), sa.veh_crew.get(i)
        if kind not in (None, "gallery") or (crew is not None and crew != g["uid"]):
            _free(sa, m, g, "lets the vehicle go" if g["uid"] else "")
            _log(sa, "vehicle %d is no gallery after all (%s): SE2 leaves it" % (
                i, "a %s" % kind if kind not in (None, "gallery") else "crew %s" % crew))
            continue
        v = veh.get(i)
        if v is not None:
            g["last"] = (v["x"], v["z"])
        if g["uid"] is None:
            _pick(sa, m, g, rest, pieces, now)
            if g["uid"] is None:
                continue
        uid = g["uid"]
        if uid not in own:
            _free(sa, m, g, "is gone (dead or routed), its gallery is free again", "free")
        elif uid in sa.reocc or uid in sa.jobs or uid in sa.follow:
            g["tries"] -= 1     # another siege job took it (a tower that lost its crew): not a failed try
            _free(sa, m, g, "has another siege job now, its gallery is free again", "free")
        elif uid in by:
            _crew(sa, m, st, g, by[uid], v, veh, pieces, add, now)
        # else: busy this tick (a sally, a directive): it keeps its gallery, its clocks run on


def _pick(sa, m, g, rest, pieces, now):
    sg, tac = _sg(sa), sa.tac
    if not pieces:
        if "nopiece" not in m["said"]:
            m["said"].add("nopiece")
            _log(sa, "no ladder or tower wall piece of ours: the galleries %s stay unused for now" % ", ".join(
                str(k) for k in sorted(m["gal"])))
        return
    if g["tries"] >= SE2_TRIES or now - g["since"] > getattr(sg, "ATT_GAL_GIVE_UP_S", 240):
        g["state"] = "done"
        _log(sa, "the gallery (vehicle %d) stays unused: %s" % (g["i"], "%d crews did not take it" % g["tries"]
                                                                  if g["tries"] else "no free unit came in time"))
        return
    p = g["last"]
    busy = {h["uid"] for h in m["gal"].values() if h["uid"]}
    burn = set((sa.burn or {}).get("units") or []) if getattr(sa, "burn", None) else set()
    carry = {x for x in sa.kinds if x not in sa.no_equip}
    cands = [u for u in rest if u.get("kind") == "inf" and u["id"] not in busy and u["id"] not in m["was"]
             and u["id"] not in sa.no_reocc and u["id"] not in sa.reocc and u["id"] not in sa.follow
             and u["id"] not in sa.jobs and u["id"] not in carry and u["id"] not in tac.hands_off
             and u["id"] not in burn and SE1._d(SE1._p(u), p) <= getattr(sg, "ATT_REOCC_M", 250.0)]
    if not cands:
        return
    phal = set(getattr(sys.modules.get(type(tac).__module__), "PHALANX", None) or ())

    def plain(u):
        try:
            return not (phal & set((tac.db.get(u["type"]) or {}).get("active_abilities") or []))
        except Exception:
            return True
    u = min([w for w in cands if plain(w)] or cands, key=lambda w: (SE1._d(SE1._p(w), p), w["id"]))
    _target(sa, m, g, p, pieces)
    g.update(uid=u["id"], state="take", t=now, tries=g["tries"] + 1, retake=0, log_t=-999, far=None,
             still={}, gone={}, p0=SE1._p(u), moved=False, off=0.0)
    _log(sa, "%s goes to take the gallery (vehicle %d) at (%.0f, %.0f), %.0f m away, and pushes it to wall piece %d "
             "(one unit, no escort)" % (u["id"], g["i"], p[0], p[1], SE1._d(SE1._p(u), p), g["k"]))


def _crew(sa, m, st, g, u, v, veh, pieces, add, now):
    sg = _sg(sa)
    uid, i = u["id"], g["i"]
    up = SE1._p(u)
    gp = (v["x"], v["z"]) if v is not None else None
    dg = SE1._d(up, gp) if gp is not None else None
    w = u.get("width") or 99.0
    if g["state"] in ("take", "settle", "push") and g["k"] not in pieces:
        if not pieces:
            _free(sa, m, g, "leaves its gallery: no ladder or tower assault left (wall piece %d was its aim)" % g["k"])
            return
        old = g["k"]
        _target(sa, m, g, gp or g["last"], pieces)
        _log(sa, "%s: wall piece %d has no ladder or tower assault any more, the gallery (vehicle %d) goes to wall "
                 "piece %d" % (uid, old, i, g["k"]))
    if g["state"] in ("take", "settle"):
        if gp is not None:
            g["miss"] = None
        elif g.get("miss") is None:
            g["miss"] = now
        elif now - g["miss"] >= SE1.SE1_GONE_S:
            _free(sa, m, g, "gives up its gallery: it is gone from the state for %d s (destroyed before the push)" % (
                now - g["miss"]))
            return
    if g["state"] == "take":
        near_m = getattr(sg, "ATT_VEH_NEAR_M", 22.0)
        if dg is not None and dg <= near_m and now - g["log_t"] >= SE2_LOG_S:
            g["log_t"] = now
            _log(sa, "%s at the gallery (vehicle %d): %.1f m from it, width %.0f m, %s" % (
                uid, i, dg, w, "moving" if u.get("moving") else "standing"))
        if u.get("moving") or SE1._d(up, g["p0"]) > 3.0:
            g["moved"] = True
        if (dg is not None and not u.get("moving") and dg <= near_m
                and (g["moved"] or now - g["t"] >= SE2_TAKE_WAIT_S)):
            g["state"], g["t"], g["off"] = "settle", now, dg
            _log(sa, "%s holds the gallery (vehicle %d) (%.1f m from it, width %.0f m): no order for %d s, then it "
                     "pushes it to wall piece %d" % (uid, i, dg, w, SE2_SETTLE_S, g["k"]))
            _keep(add, uid, "has taken the gallery (vehicle %d), waits before the push" % i)
            return
        if now - g["t"] > getattr(sg, "ATT_REOCC_MAX_S", 90):
            sa.no_reocc.add(uid)
            _free(sa, m, g, "did not take the gallery in %d s (%s)" % (
                getattr(sg, "ATT_REOCC_MAX_S", 90), "%.0f m from it, width %.0f m" % (dg, w) if dg is not None
                else "gallery not in the state"), "free")
            return
        add({"name": "Crew %s" % uid, "units": [uid], "task": "occupy", "vehicle": i, "run": True},
            "takes the gallery (vehicle %d), pushes it to wall piece %d as cover" % (i, g["k"]))
        return
    if g["state"] == "settle":
        if now - g["t"] < SE2_SETTLE_S:
            _keep(add, uid, "has taken the gallery (vehicle %d), waits before the push" % i)
            return
        g["state"], g["t"], g["still"], g["gone"], g["far"] = "push", now, {}, {}, None
        _log(sa, "%s pushes the gallery (vehicle %d) to wall piece %d (to (%.0f, %.0f), %.0f m)" % (
            uid, i, g["k"], g["out"][0], g["out"][1], SE1._d(up, g["out"])))
    d = SE1._d(up, g["pos"])
    if g["state"] == "push":
        _push(sa, m, st, g, u, gp, dg, veh, d, add, now)
    if g["state"] == "wall":
        _wall(sa, m, g, u, gp, veh, d, add, now)


def _push(sa, m, st, g, u, gp, dg, veh, d, add, now):
    sg = _sg(sa)
    uid, i, up = u["id"], g["i"], SE1._p(u)
    melee = SE1._in_melee(sa, st, u)
    stand_s = 0
    if melee:
        g["still"].pop(uid, None)
    else:
        stand_s = SE1._timer(g["still"], uid, up, now)
    dw = min(d, SE1._d(gp, g["pos"])) if gp is not None else d
    if dw <= getattr(sg, "ATT_GAL_AT_M", 20.0) or (d <= getattr(sg, "EQUIP_FOOT_M", 30.0) and stand_s >= SE2_WALL_S):
        g["state"], g["t"] = "wall", now
        _log(sa, "%s has the gallery (vehicle %d) at wall piece %d (%.0f m from it): it stays there as cover" % (
            uid, i, g["k"], dw))
        return
    gone_s = _gone(sa, m, g, uid, up, gp, veh, now)
    if gone_s >= SE1.SE1_GONE_S:
        _lost(sa, m, g, veh, d, "lost its gallery (vehicle %d gone from the state for %d s, last seen at (%.0f, %.0f)"
              % (i, gone_s, g["last"][0], g["last"][1]), "lost its gallery")
        return
    if stand_s >= SE1.SE1_STUCK_S:
        _lost(sa, m, g, veh, d, "stands %d s with its gallery, gallery destroyed or stuck (%s" % (
            stand_s, "vehicle %d still in the state at (%.0f, %.0f)" % (i, gp[0], gp[1]) if gp else
            "no vehicle near it in the state"), "stands with its gallery, destroyed or stuck")
        return
    if dg is not None and dg > g.get("off", 0.0) + SE2_LEFT_M:
        if g["far"] is None:
            g["far"] = now
        if now - g["far"] >= SE2_LEFT_S:
            if g["retake"] < SE2_RETAKE:
                g["retake"] += 1
                g["state"], g["t"], g["far"], g["log_t"] = "take", now, None, -999
                g["p0"], g["moved"] = up, False
                _log(sa, "%s left its gallery (vehicle %d, %.0f m away for %d s): it takes it again" % (
                    uid, i, dg, SE2_LEFT_S))
                add({"name": "Crew %s" % uid, "units": [uid], "task": "occupy", "vehicle": i, "run": True},
                    "takes its gallery (vehicle %d) again" % i)
                return
            _lost(sa, m, g, veh, d, "left its gallery (%.0f m from vehicle %d for %d s, the second time" % (
                dg, i, SE2_LEFT_S), "left its gallery twice")
            return
    else:
        g["far"] = None
    p = g["out"]
    add({"name": "Gallery %s" % uid, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
         "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": False, "free_form": True},
        "pushes the gallery (vehicle %d) to wall piece %d (cover for the ladder or tower assault there)" % (i, g["k"]))


def _gone(sa, m, g, uid, up, gp, veh, now):
    """Seconds the gallery is gone from the state (no gallery and no unknown vehicle near its last place; towers, ladders
    and rams do not count) while its crew stands within SE1_STILL_M (the SE1 rule), else 0."""
    crew_m = getattr(_sg(sa), "ATT_VEH_CREW_M", 30.0)
    other = {j: v for j, v in veh.items() if m["cls"].get(j) is not False}
    if gp is None and SE1._near_vehicle(other, g["last"], crew_m) is None:
        return SE1._timer(g["gone"], uid, up, now)
    g["gone"].pop(uid, None)
    return 0


def _wall(sa, m, g, u, gp, veh, d, add, now):
    """At the wall piece: hold the gallery as cover until our tower or ladder there opened the way up."""
    sg, uid = _sg(sa), u["id"]
    gone_s = _gone(sa, m, g, uid, SE1._p(u), gp, veh, now)
    if gone_s >= SE1.SE1_GONE_S:
        _lost(sa, m, g, veh, d, "lost its gallery at the wall (vehicle %d gone from the state for %d s" % (
            g["i"], gone_s), "lost its gallery at the wall")
        return
    dk = sa.docked.get(g["k"])
    if dk is not None:
        n = getattr(sg, "ATT_FOLLOW_UNITS", 3)
        have = sum(1 for f in sa.follow.values() if f.get("k") == g["k"])
        if uid not in sa.no_follow and have < n and dk.get("sent", 0) < 2 * n:
            _free(sa, m, g, "leaves its gallery at wall piece %d as cover and goes up with the assault there" % g["k"])
            return      # no order: update_follow sends it up (the nearest waiting unit)
    _keep(add, uid, "holds the gallery (vehicle %d) at wall piece %d as cover until the way up there is open" % (
        g["i"], g["k"]))
