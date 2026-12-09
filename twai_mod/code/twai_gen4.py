"""twai_gen4.py - GEN4 (session 20261126_151722, last battle 16:11 to 16:15 and the battle before it): the general
leaves a cavalry group whose screen evades, safe screen slot and fall back, javelin riders evade faster riders early
and shoot in guard jobs, the general pulls out of pike reach in one held order. Switch GEN4_ON (False = every hook
gives its input back unchanged), part F2 also GEN4_SCREEN_ON.

Findings: CMD4 formed a group A1.1 (general) + A1.5 (javelin riders) against the lancers E1.1 at 2.10 "with the
general" (0.69 without), but A1.5 was only a member through its SV1 evade group and counted at full strength. The
general's CMD4b screen slot lay 21 to 32 m from E1.1, in front of his own line. When the group fell back his way back
was his own position (the CMD4b hold group), twai_escape.pursuers skipped every enemy on a zero length way, and he
stood still in front of the lance charge. The general guard gave A1.5 a melee attack (SP1 "hammer", HC1 melee), and
SV3 gave A1.5 a side leg against a rider that charges faster than it runs.

F1 (twai_cmdcav.value and _commit, counted): a member that evades (group "Escape ...", SV1 evade record, an evade claim)
   counts neither for the ratio nor for the charge decision; for the ratio only members that reach the nearest enemy
   within twai_cavhold.CH1_WINDOW_S count. core_evades: when the core evades in mode gen the group falls back that
   tick and the general rides to his slot (the F3 fall back), and no general joins round an evading core.
F3 (twai_cmdcav._fall_orders, fall_dest; twai_escape.can_escape, zero_way): the general's fall back point is his slot
   behind the centre (slot: GE4's point, line 1 centroid minus fwd x GENERAL_BACK, clamped, esc_keep, give way), never
   his own position; can_escape judges a zero length way as the way back to that point (others: behind line 1).
F4 (Tactician.general_guard_groups, guard_fire; twai_spearguard.apply, sp1_skip): a "Guard general" job of a missile
   rider with ammunition is a fire job (keep_range_m as CMD4, no melee); SP1's "hammer" mark skips guard jobs.
F5 (twai_evadeturn.side_leg, no_leg; twai_skirmevade._apply, early_cav; owner 27.11.): no side leg when the threat is
   a rider whose charge speed exceeds our run speed (tac.db); any free, visible enemy rider that charges faster than
   the missile rider runs is an SV1 cavalry threat within GEN4_EVADE_CAV_M (4th field True, S6 odds rule still asked),
   never for a rider in melee or inside an own ring or back to back formation (FC3 ring, FC3 inside, FC2).
F2 (twai_cmdcav._orders, screen_at; switch GEN4_SCREEN_ON; owner 27.11.: the general may screen in front of the line,
   the ratio decides): while the group screens, the general's screen point keeps GEN4_RIDER_M from known enemy shock
   riders and GEN4_SPEAR_M from enemy pike or spear units; else no screen, he rides to his slot.
F6 (Tactician.general_escape, pull_point and pull_on; earlier battle 16:00 to 16:09, GL1610 to GL1648): in contact with
   pikes or spears, or in their front sector, the general's escape point lies straight out of their reach
   (GEN4_PULL_M from the unit, along its facing in its front sector), one order held until he is GEN4_PULL_M -
   GEN4_PULL_OUT_M off (or GEN4_PULL_S), not repeated 30 m hops (Z13z10 legs of 3 s).
Logs "GEN4: ..." at most once per unit and kind per GEN4_SAY_S. Never raises into the caller. No import of
twai_tactics, twai_cmdcav, twai_escape or twai_skirmevade at load time (sys.modules, lazily)."""
import math
import sys

GEN4_ON = True               # GEN4 (owner brief 27.11.): False = all hooks as before
GEN4_SCREEN_ON = True        # F2 alone (owner question pending): False = the general's screen point as before
GEN4_EVADE_CAV_M = 120.0     # F5: a free enemy shock rider this near starts the evade (picked 120 m, owner to confirm)
GEN4_RIDER_M = 60.0          # F2: the general's screen point keeps this far from known enemy shock riders (to confirm)
GEN4_SPEAR_M = 40.0          # F2: ... and this far from enemy pike or spear units (unit centres, to confirm)
GEN4_PULL_M = 80.0           # F6: the general's pull out of a pike or spear front ends this far from it (to confirm)
GEN4_PULL_OUT_M = 10.0       # F6: ... he is out once this much short of it (70 m from the unit centre)
GEN4_PULL_S = 20             # F6: the held pull ends after this long at the latest
GEN4_FRONT_DEG = 60.0        # F6: front sector of a pike or spear unit, this far either side of its facing
GEN4_ZERO_M = 1.0            # F3: a way shorter than this is a zero length way
GEN4_SAY_S = 20              # one log line per unit and kind at most this often
SHOCK = ("shock_cav", "general", "chariot")   # shock riders (melee_cav not, to confirm)
EVADE = "Escape"             # "Escape SV1", "Escape SV2" (twai_cmdcav.KEEP)
GUARD = "Guard general"      # Z13z7 guard box jobs (twai_tactics.general_guard_groups)
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _val(mod, name, default):
    try:
        return float(getattr(_mod(mod), name))
    except Exception:  # noqa
        return default


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa
        return None


def _alive(e):
    return (e.get("men") or 0) > 0 and not e.get("routing")


def _mem(tac, now):
    m = tac.__dict__.get("_gen4")
    if m is None or now < m.get("tick", now):   # a new battle: time went backwards
        m = tac.__dict__["_gen4"] = {"tick": now, "said": {}}
    m["tick"] = now
    return m


def _say(tac, uid, kind, now, text):
    try:
        m = _mem(tac, now)
        k = (uid, kind)
        if now - m["said"].get(k, -1e9) < GEN4_SAY_S:
            return
        m["said"][k] = now
        tac.log("GEN4: " + text)
    except Exception:  # noqa
        pass


def _now(tac, st=None):
    try:
        return (st or {}).get("tick") or getattr(tac, "_gen4", {}).get("tick") or 0
    except Exception:  # noqa
        return 0


# ---------------------------------------------------------------- the general's slot
def slot(tac, st, u, foes=None):
    """GE4's slot of the general: line 1 centroid minus fwd x GENERAL_BACK, clamped to the map, kept off the enemy he
    just ran from (esc_keep), moved back by the Z15b give way. No line 1: the anchor instead of the centroid."""
    T = _mod("twai_tactics")
    back = float(getattr(T, "GENERAL_BACK", 70.0))
    fwd = tac.axes()[0]
    try:
        ln = [x for x in tac.with_role(st, "line1") if tac.alive(x)]
    except Exception:  # noqa
        ln = []
    if ln:
        c = (sum(float(x["x"]) for x in ln) / len(ln), sum(float(x["z"]) for x in ln) / len(ln))
    else:
        c = tuple(float(v) for v in tac.anchor)
    p = (c[0] - fwd[0] * back, c[1] - fwd[1] * back)
    foes = list(tac.foes(st)) if foes is None else foes
    try:
        p = tuple(tac.clamp_to_map(p))
        p = tuple(tac.esc_keep(p, foes, st.get("tick") or 0))
    except Exception:  # noqa
        pass
    give, give_back = float(getattr(T, "GENERAL_GIVE_M", 45.0)), float(getattr(T, "GENERAL_GIVE_BACK_M", 25.0))
    close = min((_d(_p(e), p) for e in foes if e.get("side") != u.get("side")), default=1e9)
    if close < give:
        k = min(give_back, give - close)
        p = (p[0] - fwd[0] * k, p[1] - fwd[1] * k)
    return (round(p[0], 1), round(p[1], 1))


def slot_group(tac, st, u, pt=None, foes=None):
    """The plain slot group "General" of u to pt (default: slot), facing fwd, run beyond 60 m."""
    pt = slot(tac, st, u, foes) if pt is None else pt
    fwd = tac.axes()[0]
    return {"name": "General", "units": [u["id"]], "task": "move", "to": [pt[0], pt[1]], "shape": "free",
            "positions": [{"unit": u["id"], "x": pt[0], "z": pt[1]}],
            "face": [pt[0] + fwd[0] * 100.0, pt[1] + fwd[1] * 100.0], "run": _d(_p(u), pt) > 60.0}


# ---------------------------------------------------------------- F1: evading members
def evading(tac, uid, groups=None, now=None):
    """True when own unit uid evades: its group is "Escape ..." (SV1, SV2), SV1 holds an evade record for it, or its
    ARB1 claim says it evades."""
    try:
        if groups is not None:
            g = next((x for x in groups if uid in (x.get("units") or ())), None)
            if str((g or {}).get("name") or "").startswith(EVADE):
                return True
        if _mod("twai_skirmevade").evading(tac, uid):
            return True
        c = _mod("twai_arbclaim").claim_of(tac, uid, now)
        return "evades" in str((c or {}).get("why") or "")
    except Exception:  # noqa
        return False


def counted(ctx, team, enemies=None):
    """F1: the members of team that count: no evading member; with enemies only members that reach the nearest of
    them within twai_cavhold.CH1_WINDOW_S (only in CMD4's own context, ctx.g4_groups set: JG1's cover has its own
    reach rule to the catch point). GEN4 off: team as it is."""
    if not GEN4_ON or not team:
        return team
    try:
        tac = ctx.tac
        groups = getattr(ctx, "g4_groups", None)
        now = ctx.now
        w = _val("twai_cavhold", "CH1_WINDOW_S", 25.0)
        out = []
        for a in team:
            if evading(tac, a["id"], groups, now):
                _say(tac, a["id"], "evade", now, "%s evades: not counted in the cavalry group's ratio or charge" % a["id"])
                continue
            if enemies and groups is not None:
                eta = min(ctx.eta(a, _p(e)) for e in enemies)
                if eta > w:
                    _say(tac, a["id"], "reach", now, "%s reaches %s only in %.0f s (window %.0f s): not counted" % (
                        a["id"], min(enemies, key=lambda e: _d(_p(a), _p(e)))["id"], eta, w))
                    continue
            out.append(a)
        return out
    except Exception:  # noqa
        return team


def core_evades(ctx, core):
    """F1: True when the group's core evades (GEN4 on)."""
    if not GEN4_ON or core is None:
        return False
    return evading(ctx.tac, core["id"], getattr(ctx, "g4_groups", None), ctx.now)


def leaves(tac, m, gid, core, now):
    """F1 log: the general leaves the group because the core evades."""
    _say(tac, gid, "leave", now, "general %s leaves the cavalry group: its core %s evades (falls back to his slot "
         "behind the centre)" % (gid, core["id"]))


# ---------------------------------------------------------------- F3: never his own position
def fall_dest(tac, st, u, to, foes=None):
    """F3: the general's fall back point: to, or his slot when to lies within GEN4_ZERO_M of him (his own position,
    the CMD4b hold group). A missing point stays missing (his own orders are a real job). GEN4 off: to."""
    if not GEN4_ON or to is None:
        return to
    try:
        if _d(_p(u), to) > GEN4_ZERO_M:
            return to
        p = slot(tac, st, u, foes)
        return p if _d(_p(u), p) > GEN4_ZERO_M else to
    except Exception:  # noqa
        return to


def zero_way(tac, st, u, to, foes=None):
    """F3: can_escape's way: a zero length way (within GEN4_ZERO_M) becomes the way back (the general: his slot,
    others: the same point behind line 1), so pursuers are judged. GEN4 off or any error: to."""
    if not GEN4_ON or to is None:
        return to
    try:
        if _d(_p(u), to) > GEN4_ZERO_M:
            return to
        p = slot(tac, st, u, foes)
        if _d(_p(u), p) <= GEN4_ZERO_M:
            return to
        _say(tac, u["id"], "zero", st.get("tick") or 0, "%s has a zero length way: escape judged on the way back to "
             "(%.0f, %.0f)" % (u["id"], p[0], p[1]))
        return p
    except Exception:  # noqa
        return to


# ---------------------------------------------------------------- F2: the general's screen point
def _bad(tac, pt, foes):
    for e in foes or ():
        if e.get("side") != "E" or not _alive(e) or e.get("visible") is False:
            continue
        r = _role(tac, e)
        d = _d(pt, _p(e))
        if r in SHOCK and d < GEN4_RIDER_M:
            return "%.0f m from the rider %s" % (d, e["id"])
        if e.get("kind") != "cav" and d < GEN4_SPEAR_M:
            try:
                sp = _mod("twai_tactics").is_spear(tac.db.get(e.get("type")) or {}, r)
            except Exception:  # noqa
                sp = False
            if sp:
                return "%.0f m from the spears %s" % (d, e["id"])
    return None


def screen_at(ctx, u, pt, foes=None):
    """F2 (owner 27.11.: the general may screen in front of the line, the ratio decides): the general's screen point
    pt (only asked while the group screens, not while it charges), or None when it lies within GEN4_RIDER_M of a
    known enemy shock rider or GEN4_SPEAR_M of an enemy pike or spear unit. Off: pt."""
    if not (GEN4_ON and GEN4_SCREEN_ON):
        return pt
    try:
        tac, st = ctx.tac, ctx.st
        foes = ctx.enemy if foes is None else foes
        q = (float(pt[0]), float(pt[1]))
        why = _bad(tac, q, foes)
        if why is None:
            return q
        p = slot(tac, st, u, foes)
        _say(tac, u["id"], "screen", ctx.now, "general %s does not screen at (%.0f, %.0f) (%s): stays behind the centre "
             "(%.0f, %.0f)" % (u["id"], q[0], q[1], why, p[0], p[1]))
        return None
    except Exception:  # noqa
        return pt


# ---------------------------------------------------------------- F4: guard jobs of missile riders
def guard_fire(tac, st, groups):
    """F4: "Guard general <uid>" attack jobs of missile riders with ammunition become fire jobs (keep_range_m as CMD4,
    no melee). Changes the groups in place."""
    if not GEN4_ON:
        return groups
    try:
        CH, C4 = _mod("twai_cavhold"), _mod("twai_cmdcav")
        by = st.get("by_id") or {x["id"]: x for x in st.get("units") or ()}
        for g in groups or ():
            us = g.get("units") or []
            if g.get("task") != "attack" or not str(g.get("name") or "").startswith(GUARD) or len(us) != 1:
                continue
            u = by.get(us[0])
            ADH = _mod("twai_advhint")   # GE3 FX1 fix 09.12.: in a settlement any rider with javelins fires on spears
            setj = ADH.set_jav(tac, u) and ADH.set_spear(tac, u, by.get(g.get("target"))) if u is not None else False
            if u is None or u.get("kind") != "cav" or (_role(tac, u) != "missile_cav" and not setj) \
                    or CH._ammo_spent(u):
                continue
            foes = [e for e in by.values() if e.get("side") != u.get("side") and _alive(e)]
            if _mod("twai_noretreat").touching(u, foes) or ringed(tac, u["id"], g):
                continue   # owner: no change for a rider in melee or in an own ring or back to back formation
            g["keep_range_m"] = C4._keep_range(tac, st, u)
            g.pop("melee", None)
            try:
                tac.notes[u["id"]] = "guards the general by fire: shoots %s" % g.get("target")
            except Exception:  # noqa
                pass
            _say(tac, u["id"], "guard", st.get("tick") or 0, "%s guards the general by fire on %s (keep range %.0f m), "
                 "no melee" % (u["id"], g.get("target"), g["keep_range_m"]))
    except Exception:  # noqa
        pass
    return groups


def sp1_skip(g, why):
    """F4: True when SP1's "hammer" melee mark must skip group g (a guard job)."""
    return GEN4_ON and why == "hammer" and str((g or {}).get("name") or "").startswith(GUARD)


# ---------------------------------------------------------------- F5: riders that charge faster than we run
def faster_rider(tac, u, e):
    """(enemy charge speed, our run speed) when e is a rider that charges faster than u runs, else None."""
    try:
        if e is None or e.get("kind") != "cav" and not _mod("twai_tactics").is_cav(_role(tac, e)):
            return None
        d = tac.db.get(e.get("type")) or {}
        ve = float(d.get("speed_charge") or d.get("speed_run") or 0.0)
        vr = float((tac.db.get(u.get("type")) or {}).get("speed_run") or 0.0)
        return (ve, vr) if ve and vr and ve > vr else None
    except Exception:  # noqa
        return None


def no_leg(tac, u, e):
    """F5: True when SV3's side leg must not be taken: the threat e charges faster than u runs (straight run)."""
    if not GEN4_ON:
        return False
    v = faster_rider(tac, u, e)
    if v is None:
        return False
    _say(tac, u["id"], "leg", _now(tac), "%s runs straight from %s (it charges %.1f m/s, we run %.1f): no side leg" % (
        u["id"], e["id"], v[0], v[1]))
    return True


RINGS = ("FC3 ring", "FC3 inside", "FC2 back to back")   # ring and back to back groups (FC3, FC2)


def ringed(tac, uid, g=None):
    """F5: True when uid stands in an own ring or back to back formation (FC3 ring or inside it, FC2)."""
    try:
        if str((g or {}).get("name") or "").startswith(RINGS):
            return True
        m3 = tac.__dict__.get("_fc3") or {}
        if m3.get("mode") == "ring" and uid in (m3.get("ring_units") or ()):
            return True
        m2 = tac.__dict__.get("_fc2") or {}
        return bool(m2.get("on")) and uid in (m2.get("units") or ())
    except Exception:  # noqa
        return False


def early_cav(tac, st, u, foes, now, rec, t, g=None):
    """F5 (owner 27.11.: any rider that charges faster than we run): SV1's threat t, or when there is none a free enemy
    rider (visible, not bound with an own unit, not riding away) whose charge speed exceeds u's run speed (tac.db)
    within GEN4_EVADE_CAV_M (x SV1_KEEP_F while an evade runs) of missile rider u that is not in melee and not in an
    own ring or back to back formation: (enemy, distance, why, True), after the S6 odds rule (twai_evadeodds.hold).
    GEN4 off: t."""
    if not GEN4_ON or t is not None:
        return t
    try:
        SV, IN, NR = _mod("twai_skirmevade"), _mod("twai_skirmintent"), _mod("twai_noretreat")
        if u.get("kind") != "cav" or _role(tac, u) != "missile_cav" or NR.touching(u, foes) or ringed(tac, u["id"], g):
            return t
        f = SV.SV1_KEEP_F if rec is not None else 1.0
        bound = _val("twai_skirmintent", "SV2_BOUND_M", 35.0)
        away = _val("twai_skirmintent", "SV2_AWAY_MPS", 1.0)
        own = [x for x in tac.own(st) if x["id"] != u["id"]]
        here, best = _p(u), None
        for e in foes or ():
            if e.get("side") != "E" or not _alive(e) or e.get("visible") is False or faster_rider(tac, u, e) is None:
                continue
            d = _d(here, _p(e))
            if d > f * GEN4_EVADE_CAV_M or any(_d(_p(x), _p(e)) < bound for x in own):
                continue
            v = SV.approach(tac, e, u, now)
            if v is not None and v <= -away:
                continue
            if best is None or (d, e["id"]) < (best[1], best[0]["id"]):
                best = (e, d, "GEN4: free rider that charges faster than we run, within %.0f m" % (f * GEN4_EVADE_CAV_M),
                        True)
        if best is None:
            return t
        if IN.SV2_ON:
            best = _mod("twai_evadeodds").hold(tac, st, u, best, foes, now)
            if best is None:
                return t
        if rec is None:
            _say(tac, u["id"], "early", now, "%s evades %s early (%.0f m, it charges faster than we run, limit %.0f m)" % (
                u["id"], best[0]["id"], best[1], GEN4_EVADE_CAV_M))
        return best
    except Exception:  # noqa
        return t


# ---------------------------------------------------------------- F6: the general's pull out of a pike front
def _spear(tac, e):
    try:
        return e.get("kind") != "cav" and _mod("twai_tactics").is_spear(tac.db.get(e.get("type")) or {}, _role(tac, e))
    except Exception:  # noqa
        return False


def _dirb(b):
    r = math.radians(float(b))
    return (math.sin(r), math.cos(r))


def _front_of(e, pt):
    """True when pt lies within GEN4_FRONT_DEG of the facing of unit e."""
    f = _dirb(e["bearing"])
    ep = _p(e)
    v = (pt[0] - ep[0], pt[1] - ep[1])
    n = math.hypot(v[0], v[1])
    if n < 1e-6:
        return True
    return (v[0] * f[0] + v[1] * f[1]) / n >= math.cos(math.radians(GEN4_FRONT_DEG))


def pull_point(tac, st, g, on, p, foes=None):
    """F6: the general's escape point p, or, when an enemy pike or spear unit is in contact with him (on) or he stands
    in its front sector (GEN4_FRONT_DEG either side of its bearing) within GEN4_PULL_M, a point straight away from that
    front GEN4_PULL_M from it (in its front sector: along its facing, else straight away from its centre), clamped to
    the map. The pull is stored and held (pull_on) until he is out. GEN4 off: p."""
    if not GEN4_ON or __import__("twai_exitpoint").live(tac, st):   # ARB7c live: the shared exit point decided
        return p
    try:
        now = st.get("tick") or 0
        here = _p(g)
        cand = [e for e in (on or ()) if _spear(tac, e) and _alive(e)]
        for e in foes or ():
            if e.get("side") != "E" or any(e["id"] == c["id"] for c in cand) or not _spear(tac, e) or not _alive(e) \
                    or e.get("bearing") is None:
                continue
            if _d(here, _p(e)) < GEN4_PULL_M and _front_of(e, here):
                cand.append(e)
        if not cand:
            return p
        e = min(cand, key=lambda x: (_d(here, _p(x)), x["id"]))
        ep = _p(e)
        if e.get("bearing") is not None and _front_of(e, here):
            f = _dirb(e["bearing"])
            k = (here[0] - ep[0]) * f[0] + (here[1] - ep[1]) * f[1]
            q = (here[0] + f[0] * max(0.0, GEN4_PULL_M - k), here[1] + f[1] * max(0.0, GEN4_PULL_M - k))
            how = "along its facing"
        else:
            n = _d(here, ep) or 1.0
            q = (ep[0] + (here[0] - ep[0]) / n * GEN4_PULL_M, ep[1] + (here[1] - ep[1]) / n * GEN4_PULL_M)
            how = "straight away from it"
        try:
            q = tuple(tac.clamp_to_map(q))
        except Exception:  # noqa
            pass
        q = (round(q[0], 1), round(q[1], 1))
        _mem(tac, now)["pull"] = {"to": q, "e": e["id"], "t0": now}
        _say(tac, g["id"], "pull", now, "general %s pulls out of the reach of the %s %s %s to (%.0f, %.0f), one order "
             "held until he is %.0f m off" % (g["id"], "pikes" if _role(tac, e) == "pike_inf" else "spears", e["id"],
                                              how, q[0], q[1], GEN4_PULL_M - GEN4_PULL_OUT_M))
        return q
    except Exception:  # noqa
        return p


def pull_on(tac, st, g, esc):
    """F6: True while the stored pull of the general goes on (Tactician.general_escape keeps its escape point): he is
    not yet GEN4_PULL_M - GEN4_PULL_OUT_M from the pikes, not within 12 m of the point and the pull is younger than
    GEN4_PULL_S. GEN4 off or no pull: False."""
    if not GEN4_ON or esc is None:
        return False
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        pl = m.get("pull")
        if not pl or _d(tuple(esc[0]), pl["to"]) > 1.0:
            return False
        by = st.get("by_id") or {x["id"]: x for x in st.get("units") or ()}
        e = by.get(pl["e"])
        here = _p(g)
        out = e is None or not _alive(e) or _d(here, _p(e)) >= GEN4_PULL_M - GEN4_PULL_OUT_M
        if out or _d(here, pl["to"]) <= 12.0 or now - pl["t0"] >= GEN4_PULL_S:
            m.pop("pull", None)
            return False
        return True
    except Exception:  # noqa
        return False
