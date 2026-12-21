"""twai_stayin.py - SD1 (owner 19.11., twai_dev/docs/Entscheidungen_MissileCav.md "Sieges (defence)"): the siege defence
stays inside the walls.

W1: defending units never leave the walls, except (a) the hunt on the enemy general (W1a) and (b) missile cavalry in
skirmish mode harassing a single edge unit, sent back behind the walls in time once enemy cavalry exists.
W2: defending infantry (all foot: also missiles and artillery) never steps outside.
fence() runs on the final siege defence orders of every tick (twai_tactics.siege_finish, after siege_filter and SN5b's
after(): the last group writer before abilities and rounding). Per own unit (no ships, no routing units):
- Outside as in outside_step: a walkable cell outside the ring, not on the wall by height, more than SIEGE_OUT_WALL_M
  from the wall line. An order of a unit inside leads outside when a point (to, positions, attack_from, waypoints) lies
  in front of the city (outside_point, as siege_filter) or its attack target is neither on the wall nor inside
  (foe_in). Foot missiles may shoot at outside targets within SD1_SHOOT_K x their range (they do not walk).
- Passes: a unit outside whose order leads back in (a move to a point inside, an attack on an enemy inside, SN5b's way
  back, outside_step's "Back in"); withdraw and release tasks (battle exit, game AI).
- (a) W1a (owner 19.11.): not foot, not the own general, aim (attack target, SN5b target or directive target) = the
  enemy general, alive and outside, and either no free enemy (not in melee, not routing) within SD1_HELP_M of him, or
  the sortie units (all own riders aiming at him) stronger than SD1_HUNT_RATIO x (the general + those free helpers):
  twai_gangpower.strength summed over the riders, as the F3 gang and the FE1 hunt. A hunt already outside survives
  SD1_HUNT_GRACE_S of "not allowed" (no recall on a contact flicker); a new one needs it now.
- (b) missile cavalry with ammunition in skirmish mode (attack with keep_range_m, or tac.skirm, SK1 active, a skirmish
  line this tick), no melee flag, no attack_from, aim = a single edge unit (no other enemy apart from foot missiles
  within SD1_EDGE_M), no enemy cavalry on the map (living, not routing, hidden too); enemy cavalry: recalled. Dormant
  today: siege_filter drops keep_range_m and nothing in the defence turns skirmish on for riders.
- Everything else is replaced: outside -> back in through the nearest gate (inner spot, run, as outside_step); inside
  -> keep on the wall, else halt. SN5b riders get SN5b's own way back (twai_sally.back); a Claude directive ends.
sortie_veto(tac, st, t, team): twai_sally.plan asks before a launch; only the hunt of (a) (SN5b rides in melee).
Logs "SD1: ..." once per unit and reason, then every SD1_LOG_S at most. Never raises. Switch SD1_ON. No import of
twai_tactics (values via sys.modules); twai_sally and twai_gangpower are looked up lazily (no import cycle).
"""
import math
import sys

SD1_ON = True              # SD1 (owner 19.11. W1, W2): defenders stay inside the walls (False = as before SD1)

SD1_LOG_S = 30             # the same unit and reason is logged again after this long at most
SD1_SHOOT_K = 1.1          # foot missiles shoot at outside targets up to this share of their range (no walking)
SD1_EDGE_M = 120.0         # single edge unit: no other enemy (foot missiles excepted) this near it (as SN5b SL_ISO_M)
SD1_HELP_M = 80.0          # W1a: a free enemy this near the enemy general can help him (owner 80 m, as FE1_ESCORT_M;
#                            the code has no speed-based helper reach: FE1_REACH_S is the reach of the whole fight)
SD1_HUNT_RATIO = 1.5       # W1a: the sortie must be stronger than this many times the general and his free helpers
SD1_HUNT_GRACE_S = 5       # a hunt outside is recalled once "not allowed" lasted this long
MISSILE_ROLES = ("missile_inf", "missile_cav", "artillery", "javelin_inf")   # as twai_tactics.is_missile
MISSILE_FOOT = ("missile_inf", "javelin_inf")
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "chariot")   # enemy cavalry by role (or state kind "cav")
PASS_TASKS = ("withdraw", "release")


def _T(name, default):
    """A twai_tactics constant (the same values as siege_filter and outside_step), default without the module."""
    m = sys.modules.get("twai_tactics")
    return getattr(m, name, default) if m is not None else default


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


def _mem(tac):
    m = getattr(tac, "_sd1", None)
    if m is None:
        m = tac._sd1 = {"said": {}, "free": {}}
    return m


def _say(tac, st, key, text):
    m, now = _mem(tac), st["tick"]
    t = m["said"].get(key)
    if t is None or now - t >= SD1_LOG_S:
        m["said"][key] = now
        tac.log("SD1: " + text)


def _sl():
    return sys.modules.get("twai_sally")


def _rec(tac, uid):
    return ((getattr(tac, "_sally", None) or {}).get("rec") or {}).get(uid)


def foot(tac, u):
    return not tac.is_cav_unit(u)


def outside(tac, u):
    """The unit stands outside the walls (the test of outside_step)."""
    c = tac.city
    return bool(tac.outside_sure(u["x"], u["z"]) and tac.elevated(u) is not True
                and (c.wall_dist(u["x"], u["z"]) or 0.0) > _T("SIEGE_OUT_WALL_M", 12.0))


def _pt(v):
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(a, (int, float)) for a in v):
        return (float(v[0]), float(v[1]))
    return None


def _pts(g, uid):
    pts = [_pt(g.get("to")), _pt(g.get("attack_from"))]
    pts += [(p["x"], p["z"]) for p in g.get("positions") or [] if p.get("unit") in (None, uid)]
    pts += [_pt(w) for w in g.get("waypoints") or []]
    return [p for p in pts if p is not None]


def _end(g, uid):
    for p in g.get("positions") or []:
        if p.get("unit") == uid:
            return (p["x"], p["z"])
    return _pt(g.get("to"))


def shoots(tac, u, t):
    """Foot missiles hit t from where they stand (no walking out)."""
    if tac.is_cav_unit(u) or tac.eff_role(u) not in MISSILE_ROLES:
        return False
    return _d(_p(u), _p(t)) <= SD1_SHOOT_K * (tac.unit_range(u) or 0)


def leads_out(tac, st, u, g):
    """Words for an order of a unit inside that takes it outside, else None."""
    for p in _pts(g, u["id"]):
        if tac.outside_point(p[0], p[1]):
            return "order to (%.0f, %.0f) in front of the city" % p
    if g.get("task") == "attack":
        t = st["by_id"].get(g.get("target") or "")
        if t is not None and not tac.foe_in(t) and not shoots(tac, u, t):
            return "attack on %s in front of the city" % t["id"]
    return None


def returning(tac, st, u, g):
    """A unit outside whose order leads back in."""
    r = _rec(tac, u["id"])
    if r is not None and r.get("ph") == "back":
        return True
    if g.get("task") == "attack":
        t = st["by_id"].get(g.get("target") or "")
        return t is not None and tac.foe_in(t)
    p = _end(g, u["id"])
    return p is not None and not tac.outside_point(p[0], p[1])


def aim(tac, st, uid, g):
    """The enemy unit the order is about: attack target, SN5b sortie target, Claude's directive target."""
    by = st["by_id"]
    if g.get("task") == "attack" and g.get("target") in by:
        return by[g["target"]]
    r = _rec(tac, uid)
    if r is not None and r.get("tid") in by:
        return by[r["tid"]]
    d = (getattr(tac, "directives", None) or {}).get(uid)
    return by.get((d[0] or {}).get("target") or "") if d else None


def helpers(tac, st, gen):
    """W1a: free enemy units (not in melee with an own unit, not routing) within SD1_HELP_M of the general gen."""
    own = tac.own(st)
    out = [e for e in st["units"] if e["side"] == "E" and e.get("kind") != "ship" and e["id"] != gen["id"]
           and (e.get("men") or 0) > 0 and not e.get("routing") and _d(_p(e), _p(gen)) <= SD1_HELP_M
           and not tac.contacts(e, own)]
    return sorted(out, key=lambda e: _d(_p(e), _p(gen)))


def hunt_check(tac, st, t, team):
    """W1a now: (True, words) or (False, words). Sortie strength against the general and his free helpers (1.0 = even):
    twai_gangpower.strength summed over the riders (the F3 gang and FE1 hunt ratio: stats, men, charge, morale, H1)."""
    import twai_gangpower as GP   # lazy: twai_gangpower imports twai_tactics
    helps = helpers(tac, st, t)
    if not helps:
        return True, "no free helper within %.0f m" % SD1_HELP_M
    k = sum(GP.strength(tac, u, t, helps) for u in team or ()) * GP.flank_u(tac, team, [t] + helps)   # GP2
    names = ", ".join(e["id"] for e in helps[:3])
    if k > SD1_HUNT_RATIO:
        return True, "sortie %.2f x the general and his free helpers %s" % (k, names)
    return False, "free helper %s within %.0f m, sortie %.2f x the general and his free helpers (more than %.1f " \
                  "needed)" % (names, SD1_HELP_M, k, SD1_HUNT_RATIO)


def _general_out(tac, t):
    return (t is not None and t["side"] == "E" and tac.is_general(t) and (t.get("men") or 0) > 0
            and not t.get("routing") and not tac.foe_in(t))


def hunt_ok(tac, st, t, ongoing, team):
    """(a) W1a: (True, words) or (False, reason or None). ongoing: the hunter is already outside (grace)."""
    if not _general_out(tac, t):
        return False, None
    ok, words = hunt_check(tac, st, t, team)
    mem, now = _mem(tac)["free"], st["tick"]
    if ok:
        mem.pop(t["id"], None)
        return True, words
    t0 = mem.setdefault(t["id"], now)
    if ongoing and now - t0 < SD1_HUNT_GRACE_S:
        return True, words + ", grace %d s" % SD1_HUNT_GRACE_S
    return False, "the hunt on the enemy general %s waits: %s" % (t["id"], words)


def skirmishing(tac, u, g):
    """Skirmish mode for the order: a fire-mode attack (keep_range_m) or a skirmish marker, never a charge."""
    uid = u["id"]
    if g.get("melee") or g.get("attack_from") or g.get("task") not in ("attack", "move"):
        return False
    if g.get("task") == "attack" and g.get("keep_range_m"):
        return True
    if uid in (getattr(tac, "skirm", None) or {}):
        return True
    if ("o=%s,skirmish,1" % uid) in (getattr(tac, "extra_lines", None) or ()):
        return True
    SK = sys.modules.get("twai_skirmcav")
    try:
        return bool(SK is not None and SK.active(tac, uid))
    except Exception:  # noqa: BLE001
        return False


def enemy_cav(tac, st):
    """Enemy cavalry on the map that can reach a rider: living, not routing, hidden ones too (as cav_balance)."""
    return [e for e in st["units"] if e["side"] == "E" and e.get("kind") != "ship" and (e.get("men") or 0) > 0
            and not e.get("routing") and (e.get("kind") == "cav" or tac.foe_role(e) in CAV_ROLES)]


def edge_unit(tac, st, t):
    """t stands alone outside: no other enemy apart from foot missiles within SD1_EDGE_M."""
    if t is None or t["side"] != "E" or t.get("routing") or (t.get("men") or 0) <= 0 or tac.foe_in(t):
        return False
    return not any(e["side"] == "E" and e["id"] != t["id"] and e.get("kind") != "ship" and (e.get("men") or 0) > 0
                   and not e.get("routing") and tac.foe_role(e) not in MISSILE_FOOT and _d(_p(e), _p(t)) <= SD1_EDGE_M
                   for e in st["units"])


def harass_ok(tac, st, u, g, t):
    """(b): (True, None) allowed, (False, reason) recalled for enemy cavalry, (False, None) not a harassment."""
    if tac.eff_role(u) != "missile_cav" or not skirmishing(tac, u, g) or not edge_unit(tac, st, t):
        return False, None
    cav = enemy_cav(tac, st)
    if cav:
        e = min(cav, key=lambda x: _d(_p(x), _p(u)))
        return False, "enemy cavalry %s is on the map (%.0f m), the harassment of %s ends" % (
            e["id"], _d(_p(e), _p(u)), t["id"])
    return True, None


def judge(tac, st, u, g):
    """None when the order may stand, else (reason key, words); the key holds the unit and its aim (log rate)."""
    if g.get("task") in PASS_TASKS:
        return None
    FSH = sys.modules.get("twai_fireshelter")   # UF3 (owner 20.12.): its shelter and sortie under unanswered fire pass
    if FSH is not None and FSH.passes(tac, u, g):
        return None
    out = outside(tac, u)
    if out:
        if returning(tac, st, u, g):
            return None
        what = "stands outside the walls at (%.0f, %.0f)" % _p(u)
    else:
        what = leads_out(tac, st, u, g)
        if what is None:
            return None
    t = aim(tac, st, u["id"], g)
    tag = (u["id"], t["id"] if t is not None else ("out" if out else "order"))
    if foot(tac, u):
        return ("W2",) + tag, "%s: W2, infantry never steps outside the walls" % what
    if tac.is_general(u):
        return ("W1g",) + tag, "%s: W1, the general stays inside" % what
    team = (_mem(tac).get("team") or {}).get(t["id"]) if t is not None else None
    ok, why = hunt_ok(tac, st, t, out, team or [u])
    if ok:
        _say(tac, st, ("a", u["id"]), "%s may leave the walls: W1a, hunt on the enemy general %s (%s)" % (
            u["id"], t["id"], why))
        return None
    ok_b, why_b = harass_ok(tac, st, u, g, t)
    if ok_b:
        _say(tac, st, ("b", u["id"]), "%s may leave the walls: W1b, skirmish harassment of the single edge unit %s" % (
            u["id"], t["id"]))
        return None
    if why_b:
        return ("W1b",) + tag, "%s: W1b, %s" % (what, why_b)
    return ("W1",) + tag, "%s: W1, %s" % (what, why or "only the hunt on the enemy general (W1a) or skirmish "
                                                       "harassment of a single edge unit leaves the walls")


def back_in(tac, u):
    """Way back in through the nearest gate (as outside_step): (group, gate name)."""
    c, uid = tac.city, u["id"]
    if not c.gates:
        tg = tuple(c.plaza)
        return {"name": "SD1 back in %s" % uid, "units": [uid], "task": "move", "to": list(tg), "shape": "free",
                "positions": [{"unit": uid, "x": tg[0], "z": tg[1]}], "run": True}, "the square"
    g = min(c.gates, key=lambda q: _d(q.get("outside") or q["pos"], _p(u)))
    tg = tac.inner_spot(g, _T("SIEGE_BLOCK_IN_M", 25.0))
    way = [list(g["outside"])] if g.get("outside") and _d(_p(u), g["outside"]) > 15.0 else []
    way.append(list(g["pos"]))
    return {"name": "SD1 back in %s" % uid, "units": [uid], "task": "move", "to": [tg[0], tg[1]], "shape": "free",
            "positions": [{"unit": uid, "x": tg[0], "z": tg[1]}], "waypoints": way, "run": True}, g["name"]


def stay(tac, u):
    """A unit inside keeps its place: on the wall no halt (it would leave its slots, G13w), else halt."""
    uid = u["id"]
    if tac.siege_roles.get(uid, ("",))[0] == "wall" and tac.own_on_wall(u):
        return {"name": "SD1 stays %s" % uid, "units": [uid], "task": "keep"}, "keeps its wall place"
    return {"name": "SD1 stays %s" % uid, "units": [uid], "task": "halt"}, "holds inside"


def _sl_back(tac, st, uid, words, repl):
    """SN5b rider: the whole sortie rides back on SN5b's own way; this tick's orders of its riders into repl."""
    SL, m = _sl(), getattr(tac, "_sally", None)
    r = _rec(tac, uid)
    if SL is None or not m or r is None:
        return False
    tid = r.get("tid")
    if r.get("ph") != "back":
        SL.back(tac, st, m, tid, "{who} called back by SD1 (%s), back to {where}" % words)
    grp = m.get("grp", {}).get(tid) or {"uids": [uid]}
    for x in grp.get("uids") or [uid]:
        rx = m["rec"].get(x)
        if rx is None or rx.get("ph") != "back" or x not in st["by_id"]:
            continue
        o = SL.order(tac, st, m, x, rx)
        if o is not None:
            repl[x] = o
    return uid in repl


def _fence(tac, st, groups):
    owner = {x: g for g in reversed(groups) for x in g.get("units") or []}   # the first group of a unit wins
    repl, dirs, team = {}, getattr(tac, "directives", None), {}
    for u in tac.own(st):   # W1a: the sortie units = all own riders whose order or sortie aims at the enemy general
        t = None if foot(tac, u) or tac.is_general(u) else aim(tac, st, u["id"], owner.get(u["id"]) or {})
        if t is not None and t["side"] == "E" and tac.is_general(t):
            team.setdefault(t["id"], []).append(u)
    _mem(tac)["team"] = team
    for u in tac.own(st):
        uid = u["id"]
        if uid in repl:
            continue
        g = owner.get(uid) or {"name": "none", "units": [uid], "task": "halt"}
        v = judge(tac, st, u, g)
        if v is None:
            continue
        key, words = v
        if _sl_back(tac, st, uid, words, repl):
            _say(tac, st, (key, uid), "%s %s: SN5b sortie called back" % (uid, words))
            continue
        if dirs is not None and uid in dirs:
            d = dirs.pop(uid)
            getattr(tac, "sally", set()).discard(uid)
            _say(tac, st, ("dir", uid), "directive from Claude ended: %s %s %s (%s)" % (
                uid, (d[0] or {}).get("action"), (d[0] or {}).get("target") or "", words))
        if outside(tac, u):
            new, where = back_in(tac, u)
            how = "back in through %s (run)" % where
        else:
            new, how = stay(tac, u)
        repl[uid] = new
        _say(tac, st, (key, uid), "%s %s: %s" % (uid, words, how))
    if not repl:
        return groups
    out = [dict(g, units=[x for x in g["units"] if x not in repl]) for g in groups]
    return [g for g in out if g["units"]] + list(repl.values())


def fence(tac, st, groups):
    """Hook (twai_tactics.siege_finish, after siege_filter and SN5b's after()): W1 and W2 on the final orders."""
    if not SD1_ON or not tac.siege_def():
        return groups
    try:
        return _fence(tac, st, groups)
    except Exception as ex:  # noqa: BLE001  never break the siege defence
        _say(tac, st, ("error",), "error %r, orders unchanged" % (ex,))
        return groups


def gate(tac):
    """twai_sally.plan: this module when SD1 decides SN5b's sorties (switch on, siege defence; W1a then replaces SN5b's
    "general alone" gate), else None."""
    return sys.modules[__name__] if SD1_ON and tac.siege_def() else None


def sortie_veto(tac, st, t, riders=(), say=True):
    """twai_sally.plan (quiet in the team loop, logged before a launch): reason why SN5b must not ride out to t, None
    when the hunt of W1a is open. riders: the team SN5b would send (fence() checks the same team every tick)."""
    try:
        FSH = sys.modules.get("twai_fireshelter")   # UF3: SN5b riders may support a UF3 sortie on t
        if FSH is not None and FSH.open_target(tac, t):
            return None
        if not tac.is_general(t):
            why = "W1, SN5b rides out in melee: only the hunt on the enemy general leaves the walls"
        else:
            ok, words = hunt_check(tac, st, t, list(riders or ()))
            if ok:
                return None
            why = "W1a, %s" % words
        _say(tac, st, ("sortie", t["id"]), "no sortie to %s: %s" % (t["id"], why)) if say else None
        return why
    except Exception as ex:  # noqa: BLE001
        _say(tac, st, ("error",), "error %r in the sortie check" % (ex,))
        return None
