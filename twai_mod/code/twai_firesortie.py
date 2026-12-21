"""twai_firesortie.py - UF3f: the UF3 sortie runs together as a field battle in front of the settlement (owner answers
21.12. to UF3: never a lone unit; outside it forms up and fights like a field battle; it comes back together).

UF3 (twai_fireshelter) still shelters exposed units out of his range, unchanged. Its per-unit sortie is replaced:
Decision: at least UF3F_SHARE of the own melee units and riders (not the general, not shooters with ammunition) are
exposed and have no shelter spot: every melee unit and rider that is not in a UF3 shelter sallies together (missile
riders too, on the wings as in default_plan). Fewer: those units hold their posts (no lone sortie). No start while
his foot assaults (UF3_ASSAULT_M) or within UF3F_AGAIN_S after the force came back.
Field path (village or fort in hold mode, siege without a city map): the existing field step fights it. VIL1's defence
mode becomes "field" (settlement.11) or FORT2's "out" (no VIL1 / FORT1 groups), the anchor goes in front of the
settlement towards his shooters (VIL1_FIELD_OUT_M beyond the ring, as VIL1 _field_out and FORT2 out_point; not closer
to him than ENGAGE_DIST), posture attack and phase form: the field step forms its line (line 1, line 2, riders on the
wings), advances when formed (60 s at most) and attacks with every field rule. Own shooters with a target in reach of
their post keep the post and shoot ("UF3 post"); the others follow the field step (missile_groups).
Siege path (walled city with a map), UF3FW_ON: siege_out runs in place of siege_finish. The siege defence commands the
units inside as if the force were gone; a second Tactician (kind field, attacker) plays the real field step for the
force alone, so is_field is true only for it. Units still inside go through the gate on SN5b's knots first. A lost
fight outside (SL_LOSS_MAX and the hopeless rule) also ends it.
Siege path with UF3FW_ON off: the force forms the default plan's lines in
front of the gate nearest his shooters (line 1 the best two thirds of the foot, line 2 the rest LINE2_BACK behind,
riders on the wings HAMMER_SIDE beyond the line ends), then attacks together when LINE_FORMED of line 1 stand, at
contact, or after UF3F_FORM_S; targets by UF3's sortie rules (_target: his shooters first, then weaker foot, never a
faster one, riders never into a spear front). Shooters stay on the walls (siege step). The general follows the
general rules (UF3f never moves him).
Return together: his shooters dead, fled or dry, the battle lost, or his foot
UF3_ASSAULT_M from a gap, gate, wall or post (his units in melee with own units outside do not count: that is the
field fight), or the city force is gone. Field path: VIL1 / FORT2 mode, anchor, face and posture are set back (to a
newer plan of Claude's when one came meanwhile), phase form.
Orders through twai_arbclaim as UF3 (OWNERS row "UF3 ", class safety); SD1 passes the force (twai_fireshelter.passes).
Switch UF3F_ON (off: UF3's old per-unit sortie). Log prefix "UF3f:". State tac._uf3["field"] (UF3's state)."""
import copy
import json
import sys

import twai_arbclaim as AC
import twai_genfire as GF
from twai_unitq import add_scaled1 as _add
from twai_unitq import alive_e as _live
from twai_unitq import clamp_pt as _clamp
from twai_unitq import dist_pt as _d
from twai_unitq import xz_float as _p

UF3F_ON = True            # UF3f switch (owner 21.12.); False = UF3's per-unit sortie of 20.12.
UF3F_SHARE = 1.0 / 3.0    # guessed (brief 21.12.): this share of the melee units without a shelter spot: sortie
UF3F_AGAIN_S = 30         # guessed (as FORT2_AGAIN_S): no new sortie this long after the force came back
UF3F_FORM_S = 60          # as the field form phase (Tactician.update_phase): the city line attacks after this at the latest
UF3F_SLOT_M = 25.0        # guessed: a line 1 unit this near its line (beyond the half width) counts as formed
UF3FW_ON = True           # UF3FW switch (owner 21.12.): walled city: the field step leads the force; False = own lines
UF3FW_GATE_S = 120        # guessed: the form clock waits at most this long for the units still inside the gate
UF3FW_OUT_M = 30.0        # guessed (as the maps' outside points): the point outside a gate that has none
RAW_KEYS = frozenset(("tick", "phase", "units", "by_id", "buildings", "vehicles", "caps", "end", "last_seq", "wd", "dirty",
                      "nogen_armies"))   # the parsed bridge state (twai_exec.parse_state); other keys are step marks
SRC = "UF3"               # the OWNERS row "UF3 " (twai_arbiter), class safety


def _F():
    return sys.modules.get("twai_fireshelter") or __import__("twai_fireshelter")


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _say(tac, s, key, text):
    t = s["said"].get(("f",) + key)
    if t is None or s["tick"] - t >= _F().UF3_LOG_S:
        s["said"][("f",) + key] = s["tick"]
        tac.log("UF3f: " + text)


def active(s):
    return bool(UF3F_ON and (s or {}).get("field"))


def keep_scope(tac):
    """UF3's scope while the force is out (VIL1 field / FORT2 out would end UF3's own scope), else None."""
    f = (tac.__dict__.get("_uf3") or {}).get("field")
    return f["sc"] if UF3F_ON and f else None


def holds(tac, uid):
    """True while uid belongs to the city force (SD1 lets its UF3 groups pass)."""
    f = (tac.__dict__.get("_uf3") or {}).get("field")
    return bool(UF3F_ON and f and uid in (f.get("units") or ()))


def targets(tac):
    f = (tac.__dict__.get("_uf3") or {}).get("field")
    return set((f.get("tid") or {}).values()) if UF3F_ON and f else set()


def melee(tac, u):
    """A melee unit (foot or rider), not the general, no shooter role: these count for the share."""
    return _live(u) and not _gone(tac, u) and not tac.is_general(u) and not _T().is_missile(tac.eff_role(u))


def joins(tac, u):
    """A unit the sortie takes: every melee unit and every rider (missile riders on the wings, as default_plan)."""
    return melee(tac, u) or (_live(u) and not _gone(tac, u) and tac.is_cav_unit(u) and not tac.is_general(u))


def fighting(tac, own, his, outside):
    """His units in melee with own units outside the settlement: the field fight, no assault."""
    out = [u for u in own if outside(_p(u))]
    return {e["id"] for e in his if out and tac.contacts(e, out)}


def _ok(tac):
    """Safety wins: no sortie on a lost battle. A single withdrawn unit (tac.withdrawn keeps it for the whole battle)
    does not stop the others, it only never joins (_gone)."""
    return not getattr(tac, "hopeless", False)


def _gone(tac, u):
    return u["id"] in (getattr(tac, "withdrawn", None) or ())


def step(tac, st, groups, s, ctx):
    """Every tick UF3 is on (twai_fireshelter._run). ctx: sc, m, centre, own, his, shooters, near, storm, nospot."""
    f, now = s.get("field"), ctx["now"]
    if f is not None:
        by = {u["id"]: u for u in ctx["own"]}
        why = None
        if not _ok(tac):
            why = "the battle is lost"
        elif not ctx["shooters"]:
            why = "his shooters are dead, fled or dry"
        elif ctx["storm"]:
            why = "his foot %s assaults" % ctx["storm"]
        elif f.get("lost"):
            why = "the fight outside is lost"
        elif f["path"] == "city" and not any(x in by and _live(by[x]) for x in f["units"]):
            why = "the force is gone"
        if why:
            _end(tac, st, s, f, why, now)
        elif f["path"] == "city":
            _city(tac, st, groups, s, f, ctx, by)
        else:
            _keep_plan(tac, s, f)
            _posts(tac, groups, s, f, ctx, by)
        return
    pool = [u for u in ctx["own"] if melee(tac, u)]
    ids = {u["id"] for u in pool}
    n = len([x for x in ctx["nospot"] if x in ids])
    if not n or not _ok(tac):
        return
    last = s.get("field_end")
    if ctx["storm"] or not ctx["near"] or (last is not None and now - last < UF3F_AGAIN_S) or n < UF3F_SHARE * len(pool):
        _say(tac, s, ("hold",), "%d of %d melee units without a shelter spot: they hold their posts, no lone sortie "
             "(together from %.0f %%%s)" % (n, len(pool), 100 * UF3F_SHARE,
                                           ", his foot assaults" if ctx["storm"] else ""))
        return
    _start(tac, st, groups, s, ctx, pool, n)


def _start(tac, st, groups, s, ctx, pool, n):
    T, now, sc, m = _T(), ctx["now"], ctx["sc"], ctx["m"]
    hc = T.centroid(_p(e) for e in (ctx["near"] or ctx["shooters"]))
    centre = ctx["centre"] or T.centroid(_p(u) for u in pool)
    sheltered = {x for x, j in s["jobs"].items() if j.get("kind") == "shelter"}
    f = {"sc": sc, "t0": now, "stage": "form", "hc": hc, "posts": {}, "tid": {}, "units": []}
    if sc == "city":
        force = [u for u in ctx["own"] if joins(tac, u) and u["id"] not in sheltered]
        f.update(path="city", units=[u["id"] for u in force])
        f.update(_lines(tac, st, force, m, centre, hc))
        where = "in front of the gate at (%.0f, %.0f)" % f["muster"]
    else:
        f["path"] = "field"
        fp = _out_point(tac, sc, m, centre, hc)
        sv = {"anchor": tac.anchor, "face": tac.face, "posture": tac.posture(), "phase": tac.phase}
        if sc == "village" and m is not None:
            vs = _V().state(tac)
            sv["vmode"] = vs["mode"]
            vs["mode"] = "field"
            vs["said"].add("field")   # not VIL1's own decision: its "mass advantage" line would be wrong here
        f1 = tac.__dict__.get("_fort1")
        if sc == "fort" and f1 is not None:
            sv["f2mode"] = f1.get("f2mode")
            f1["f2mode"] = "out"
        tac.anchor, tac.face = fp, hc
        if tac.plan is not None:
            tac.plan["posture"] = "attack"
        tac.set_phase("form", st)
        f.update(anchor=fp, saved=sv, plan=tac.plan)
        _remember(tac, f)
        his = ctx["his"]
        f["posts"] = {u["id"]: _p(u) for u in ctx["own"]
                      if _F()._missile(tac, u) and not joins(tac, u) and not tac.is_general(u)
                      and _shot(tac, u, _p(u), his) is not None}
        where = "as a field battle in front of the settlement, anchor (%.0f, %.0f)" % fp
    s["field"] = f
    _say(tac, s, ("go",), "%d of %d melee units have no shelter spot: the force sallies together %s (%s), facing his "
         "shooters at (%.0f, %.0f)" % (n, len(pool), where, sc, hc[0], hc[1]))
    if f["posts"]:
        _say(tac, s, ("posts",), "shooters keep their posts (a target in reach): %s" % ", ".join(sorted(f["posts"])))


def _remember(tac, f):
    f["cur"] = (tac.anchor, tac.face, tac.phase, tac.phase_since)


def _keep_plan(tac, s, f):
    """Field path: a new plan (Claude's review) while the force is out waits for the return: its anchor, face and
    posture are what the force comes back to; roles and tasks act at once. The attack goes on (as UF1 overrides it)."""
    if tac.plan is not None and tac.plan is not f["plan"]:
        f["plan"] = tac.plan
        f["saved"].update(anchor=tac.anchor, face=tac.face, posture=tac.posture())
        tac.anchor, tac.face, tac.phase, tac.phase_since = f["cur"]
        _say(tac, s, ("plan",), "new battle plan while the force is out: its line waits for the return")
    if tac.plan is not None:
        tac.plan["posture"] = "attack"
    _remember(tac, f)


def _out_point(tac, sc, m, centre, hc):
    """VIL1 _field_out / FORT2 out_point: VIL1_FIELD_OUT_M beyond the ring towards him, not past ENGAGE_DIST from him."""
    T = _T()
    v = T.norm(hc[0] - centre[0], hc[1] - centre[1])
    if v == (0.0, 0.0):
        v = (0.0, 1.0)
    r = (getattr(m, "half", None) if sc == "fort" and m is not None else None) or getattr(m, "ring_r", None) or 0.0
    r = float(r) or _F().UF3_NOMAP_R
    k = min(r + _V().VIL1_FIELD_OUT_M, max(r, _d(centre, hc) - T.ENGAGE_DIST))
    return _clamp(tac, _add(centre, v, k))


def _lines(tac, st, units, m, centre, hc):
    """City path: the default plan's lines in front of the gate nearest his shooters (SN5b gate_blocked: his foot at
    it, then another gate when there is one)."""
    T = _T()
    SL = sys.modules.get("twai_sally") or __import__("twai_sally")
    gates = [g for g in (getattr(m, "gates", None) or []) if g.get("pos")]
    gates = [g for g in gates if not SL.gate_blocked(tac, st, g)] or gates
    g = min(gates, key=lambda q: _d(tuple(q["pos"]), hc)) if gates else {"pos": centre}
    gate, o = tuple(g["pos"]), g.get("outside")
    v = T.norm(o[0] - gate[0], o[1] - gate[1]) if o else (0.0, 0.0)
    if v == (0.0, 0.0) or m.is_inside(*_add(gate, v, _V().VIL1_FIELD_OUT_M)) is True:
        v = T.norm(gate[0] - centre[0], gate[1] - centre[1])
    if v == (0.0, 0.0):
        v = T.norm(hc[0] - gate[0], hc[1] - gate[1])
    k = _V().VIL1_FIELD_OUT_M
    if UF3FW_ON:   # room for line 2 outside the wall, but not into his line
        k = min(T.LINE2_BACK + UF3FW_OUT_M, max(UF3FW_OUT_M, _d(gate, hc) - T.ENGAGE_DIST))
    muster = _clamp(tac, _add(gate, v, k))
    fwd = T.norm(hc[0] - muster[0], hc[1] - muster[1])
    if fwd == (0.0, 0.0):
        fwd = v
    lat = (-fwd[1], fwd[0])
    foot = [u for u in units if not tac.is_cav_unit(u)]
    riders = [u for u in units if tac.is_cav_unit(u)]

    def strength(u):   # as Tactician.default_plan
        d = tac.db.get(u["type"]) or {}
        return -(d.get("melee_attack", 8) + d.get("melee_defence", 8))
    foot.sort(key=strength)
    n1 = len(foot) - len(foot) // 3
    l1, l2 = foot[:n1], foot[n1:]
    half = sum(float(u.get("width") or 30.0) for u in l1) / 2.0 if l1 else 30.0
    wing = half + T.HAMMER_SIDE
    spots = {"line 1": muster, "line 2": _add(muster, fwd, -T.LINE2_BACK),
             "left wing": _add(_add(muster, lat, wing), fwd, -T.HAMMER_BACK),
             "right wing": _add(_add(muster, lat, -wing), fwd, -T.HAMMER_BACK)}
    lines = {"line 1": [u["id"] for u in l1], "line 2": [u["id"] for u in l2],
             "left wing": [u["id"] for k, u in enumerate(riders) if k % 2 == 0],
             "right wing": [u["id"] for k, u in enumerate(riders) if k % 2 == 1]}
    return {"gate": g, "out": v, "muster": muster, "fwd": fwd, "half": half, "lines": lines,
            "spots": {k: _clamp(tac, p) for k, p in spots.items()}}


def _take(tac, groups, u, g, why, now, his):
    if not _F()._free(tac, groups, u, his, True) or not AC.may_take(tac, u["id"], SRC, now, log=True):
        return
    if AC.take(tac, groups, u["id"], g, SRC, why, now) is not None:
        tac.notes[u["id"]] = "UF3f " + why


def _city(tac, st, groups, s, f, ctx, by):
    now, his, own = ctx["now"], ctx["his"], ctx["own"]
    for u in own:   # a unit whose shelter ended joins the force
        if joins(tac, u) and u["id"] not in f["units"] and u["id"] not in s["jobs"] \
                and u["id"] not in f.get("gone", ()):
            f["units"].append(u["id"])
            f["lines"]["left wing" if tac.is_cav_unit(u) else "line 2"].append(u["id"])
    for u in own:   # withdrawn meanwhile: out of the force
        if _gone(tac, u) and u["id"] in f["units"]:
            _drop(f, u["id"])
    if UF3FW_ON:
        return   # siege_out: the field step gives the orders
    force = [by[x] for x in f["units"] if x in by and _live(by[x])]
    if f["stage"] == "form":
        l1 = [by[x] for x in f["lines"]["line 1"] if x in by and _live(by[x])]
        on = [u for u in l1 if _d(_p(u), f["muster"]) <= f["half"] + UF3F_SLOT_M]
        formed = len(on) >= _T().LINE_FORMED * len(l1)
        hit = any(tac.contacts(u, his) for u in force)
        if formed or hit or now - f["t0"] >= UF3F_FORM_S:
            f["stage"] = "attack"
            _say(tac, s, ("att",), "the force attacks together (%s)" % (
                "in contact" if hit else "line formed" if formed else "%d s forming" % UF3F_FORM_S))
    fwd = f["fwd"]
    for name, ids in f["lines"].items():
        spot = f["spots"][name]
        line = None
        for x in ids:
            u = by.get(x)
            if u is None or not _live(u):
                continue
            e = None
            if f["stage"] == "attack":
                e = _F()._target(tac, st, u, his, ctx["shooters"], own, force, f["tid"].get(x))
            if e is not None:
                f["tid"][x] = e["id"]
                g = {"name": "UF3 sortie %s %s" % (name, x), "units": [], "task": "attack", "target": e["id"],
                     "on_target_lost": "halt"}
                _take(tac, groups, u, g, "sortie %s on %s" % (name, e["id"]), now, his)
                continue
            f["tid"].pop(x, None)
            if line is None:
                line = {"name": "UF3 sortie %s" % name, "units": [], "task": "move", "to": list(spot),
                        "shape": "line", "face": list(_add(spot, fwd, 300.0)), "run": True}
            _take(tac, groups, u, line, "sortie %s forms" % name, now, his)


def _shot(tac, u, post, his):
    """His nearest live unit in reach of the own shooter u standing at post, else None."""
    r = GF._reach(tac, u)
    ok = [e for e in his if _live(e) and r > 0 and _d(_p(e), post) <= r]
    return min(ok, key=lambda e: _d(_p(e), post)) if ok else None


def _posts(tac, groups, s, f, ctx, by):
    """Field path: own shooters with a target from their post stay there and shoot; without one they join the field."""
    now, his = ctx["now"], ctx["his"]
    for uid, post in list(f["posts"].items()):
        u = by.get(uid)
        e = _shot(tac, u, post, his) if u is not None and _F()._missile(tac, u) else None
        if e is None:
            del f["posts"][uid]
            _say(tac, s, ("join", uid), "%s has no target from its post: it follows the field line" % uid)
            continue
        if not _F()._free(tac, groups, u, his, False) or not AC.may_take(tac, uid, SRC, now, log=True):
            continue
        if _d(_p(u), post) <= _V().VIL1_LEASH_OUT_M:
            g = {"name": "UF3 post %s" % uid, "units": [], "task": "attack", "target": e["id"],
                 "keep_range_m": GF._reach(tac, u) * 0.8, "on_target_lost": "halt"}
        else:
            g = {"name": "UF3 post %s" % uid, "units": [], "task": "move", "to": list(post), "shape": "line",
                 "face": list(_p(e)), "run": True}
        if AC.take(tac, groups, uid, g, SRC, "post, shoots %s" % e["id"], now) is not None:
            tac.notes[uid] = "UF3f post, shoots %s" % e["id"]


def _end(tac, st, s, f, why, now):
    if f["path"] == "field":
        sv = f["saved"]
        if "vmode" in sv:
            _V().state(tac)["mode"] = sv["vmode"]
        f1 = tac.__dict__.get("_fort1")
        if "f2mode" in sv and f1 is not None:
            f1["f2mode"] = sv["f2mode"]
        _keep_plan(tac, s, f)
        if sv["anchor"] is not None:
            tac.anchor, tac.face = sv["anchor"], sv["face"]
        if tac.plan is not None and tac.plan.get("posture") == "attack" and sv["posture"] != "attack":
            tac.plan["posture"] = sv["posture"]
        tac.set_phase("form", st)
    s["field"], s["field_end"] = None, now
    _say(tac, s, ("end",), "the force comes back together: %s" % why)

# ---------------------------------------------------------------- UF3FW: the real field step in front of a walled city

def walled_out(tac):
    """Tactician.step, siege defence branch: True while a city force is out and UF3FW leads it."""
    f = (tac.__dict__.get("_uf3") or {}).get("field")
    return bool(UF3FW_ON and UF3F_ON and _F().UF3_ON and f and f["path"] == "city" and tac.siege_def())


def full(st):
    """The whole state: UF3 judges both parts of the army (siege_finish gets the state without the force)."""
    return st.get("uf3fw_full") or st


def _part(st, out):
    """The state without the own units in out (they are gone for the reader)."""
    us = [u for u in st["units"] if u["id"] not in out]
    return dict(st, units=us, by_id={k: v for k, v in st["by_id"].items() if k not in out})


def siege_out(tac, st, foes, groups, used):
    """In place of siege_finish while the force is out: the siege defence commands the units inside as if the force
    were not there, the field step (own Tactician, kind field) commands the force. One plan and one ability list."""
    s = tac._uf3
    f = s["field"]
    force = [x for x in f["units"] if x not in used and x in st["by_id"]]   # directives and withdraws stay with the siege
    forced, sig0 = tac.last_groups_sig is None, f.get("sig")
    st_in = _part(st, set(force))
    st_in["uf3fw_full"] = st
    plan, abil = tac.siege_finish(st_in, foes, groups, used)
    for k, v in st_in.items():   # what the siege step wrote for the executor
        if k not in ("units", "by_id", "uf3fw_full"):
            st[k] = v
    if s.get("field") is not f:   # UF3f ended it in this step: the siege step has everybody again from the next tick
        tac.last_groups_sig = None
        return None, abil
    out, extra = [], []
    try:
        out, extra = _field_step(tac, st, s, f, [x for x in force if x in f["units"]])
    except Exception as ex:  # noqa: BLE001  (safety: no order from a broken step, everybody back in)
        tac.log("UF3f: error in the field step %s: %s, the force comes back" % (type(ex).__name__, ex))
        _end(tac, st, s, f, "error in the field step", st["tick"])
        tac.last_groups_sig = None
        return None, abil
    inside = tac.last_groups
    names = {g.get("name") for g in inside}
    out = [dict(g, name="%s (field)" % g["name"]) if g.get("name") in names else g for g in out]
    tac.last_groups = allg = inside + out
    f["sig"] = json.dumps(allg, sort_keys=True, default=str)
    if f["sig"] == sig0 and not forced:
        return None, abil + extra
    return {"intent": "%s | siege, phase %s | force outside, phase %s" % (
        (tac.plan or {}).get("intent", ""), tac.phase, f["tac"].phase), "groups": allg,
        "speeds": tac.speed_table(st)}, abil + extra


def _new_tac(tac, st, f, now):
    """The field tactician of the force: a field battle (SO1 as_field, the side that sallies attacks), the history of the
    units so far, the plan "attack" with the anchor in front of the gate and default_plan's roles."""
    BF = sys.modules.get("twai_battlefield") or __import__("twai_battlefield")
    sub = type(tac)(tac.db, log=lambda t: tac.log("UF3f field: " + str(t)))
    sub.battle = dict(BF.as_field(dict(tac.battle or {}, ai="attacker")), sally_field=False)   # no field map lookup (TERR2)
    for k in ("hist", "poshist"):
        setattr(sub, k, {x: list(h) for x, h in getattr(tac, k).items()})
    sub.init_men, sub.foe_start_center, sub.start_center = dict(tac.init_men), tac.foe_start_center, tac.start_center
    sub.fatigue = copy.deepcopy(tac.fatigue)
    sub.tick = now
    sub.hopeless_groups = lambda st2, foes, used: _lost(sub, f, st2, foes, used)
    f["men0"] = sum(u["men"] for u in sub.own(st)) or 1
    sub.set_plan({"intent": "UF3f: the force fights in front of the walls", "posture": "attack",
                  "anchor": list(f["muster"]), "face": list(f["hc"])}, st)
    sub.set_phase("form", st)
    sub.phase_since = now
    return sub


def _lost(sub, f, st, foes, used):
    """In place of hopeless_groups (it would send the force off the map): lost = SN5b's loss bar (SL_LOSS_MAX) and the
    field step's own rule says hopeless; then UF3f brings everybody back in. Fewer losses: they fight on."""
    SL = sys.modules.get("twai_sally") or __import__("twai_sally")
    if not f.get("lost") and sum(u["men"] for u in sub.own(st)) <= (1.0 - SL.SL_LOSS_MAX) * f["men0"]:
        type(sub).hopeless_groups(sub, st, foes, set(used))
        f["lost"] = bool(getattr(sub, "hopeless", False))
    sub.hopeless = False
    return []


def _field_step(tac, st, s, f, force):
    """One step of the field tactician. Returns (groups, ability lines) of the force."""
    now = st["tick"]
    TRIP = sys.modules.get("twai_tripwire") or __import__("twai_tripwire")
    SPD = sys.modules.get("twai_gamespeed") or __import__("twai_gamespeed")
    ids = set(force)
    st2 = _part(st, {u["id"] for u in st["units"] if u["side"] == "A" and u["id"] not in ids})
    for k in [k for k in st2 if k not in RAW_KEYS]:   # only the bridge state: no marks of the siege step
        del st2[k]
    bound, last = TRIP._BOUND[0], SPD._LAST   # module memories of "the" tactician: back to the main one afterwards
    try:
        if f.get("tac") is None:
            f["tac"] = _new_tac(tac, st2, f, now)
            TRIP._BOUND[0] = f["tac"]
            tac.log("UF3f: the field step leads %s in front of the walls, anchor (%.0f, %.0f)" % (
                ", ".join(sorted(ids)), f["muster"][0], f["muster"][1]))
        sub = f["tac"]
        TRIP._BOUND[0] = sub
        for k in ("caps", "map_bounds", "place_fn", "personality"):   # no game_dir: it would look up a field map (TERR2)
            setattr(sub, k, getattr(tac, k, None))
        for x in ids:
            if x not in sub.roles:   # joined later
                u = st["by_id"][x]
                sub.roles[x] = "line2" if not tac.is_cav_unit(u) else "hammer_left"
        if sub.posture() != "attack":
            sub.plan["posture"] = "attack"
            if sub.phase == "hold":
                sub.set_phase("advance", st2)
        inside = [x for x in ids if not _outside(tac, f, _p(st["by_id"][x]))]
        if inside and sub.phase == "form" and now - f["t0"] < UF3FW_GATE_S:
            sub.phase_since = now   # the form clock (60 s) starts when they are through the gate
        _plan, abil = sub.step(st2, tac.ex_status)
    finally:
        TRIP._BOUND[0], SPD._LAST = bound, last
    fled = ids & set(sub.withdrawn)   # field rules send a broken unit off the map; here it goes back in
    if fled:
        f["gone"] = f.get("gone", set()) | fled
        for x in fled:
            _drop(f, x)
            sub.withdrawn.discard(x)
        _say(tac, s, ("fled",) + tuple(sorted(fled)), "%s leaves the fight and goes back in" % ", ".join(sorted(fled)))
    ids -= fled
    tac.kick |= sub.kick & ids
    sub.kick.clear()
    out = []
    for g in sub.last_groups or []:
        us = [x for x in g.get("units") or [] if x in ids and x not in inside]
        if us and g.get("task") not in ("withdraw", "release"):
            out.append(_before_wall(tac, f, dict(g, units=us)))
    his = sub.foes(st2)
    for x in sorted(set(inside) & ids):
        u = st["by_id"][x]
        g = None
        if tac.contacts(u, his):   # held in melee inside: it fights on
            g = next((dict(q, units=[x]) for q in sub.last_groups or [] if x in (q.get("units") or ())), None)
            g = g if g is not None and g.get("task") == "attack" else None
        out.append(g or _gate_way(tac, f, u))
    for x in ids:
        tac.notes[x] = "UF3f field: %s" % (sub.notes.get(x) or sub.roles.get(x))
    _marks(st, st2, {u["id"] for u in st["units"] if u["side"] == "A"} - ids)
    return out, [ln for ln in abil or [] if ln[2:].split(",", 1)[0] in ids]


def _depth(f, p):
    """Metres of p in front of the gate along its outward side (negative: behind it)."""
    gp, v = tuple(f["gate"]["pos"]), f["out"]
    return (p[0] - gp[0]) * v[0] + (p[1] - gp[1]) * v[1]


def _outside(tac, f, p):
    """Outside the walls: outside_sure, or not inside the ring and in front of the gate (outside_sure and is_inside say
    False on cells no unit can walk on, also outside)."""
    return tac.outside_sure(*p) is True or (tac.city.is_inside(*p) is not True and _depth(f, p) >= 0.0)


def _before_wall(tac, f, g):
    """The field step knows no city wall: a goal of a move that is not outside it (line 2, an escape, the way back to
    the line) is shifted along the gate's outward side to UF3FW_OUT_M in front of the gate."""
    def fix(p):
        p = (float(p[0]), float(p[1]))
        if _outside(tac, f, p):
            return p
        q = _add(p, f["out"], max(0.0, UF3FW_OUT_M - _depth(f, p)))
        return q if _outside(tac, f, q) else _add(tuple(f["gate"]["pos"]), f["out"], UF3FW_OUT_M)
    if g.get("to"):
        g["to"] = list(fix(g["to"]))
    if g.get("waypoints"):
        g["waypoints"] = [list(fix(p)) for p in g["waypoints"]]
    if g.get("positions"):
        g["positions"] = [dict(p, **dict(zip(("x", "z"), fix((p["x"], p["z"]))))) for p in g["positions"]]
    return g


def _gate_way(tac, f, u):
    """One unit still inside: through the gate to its outside point, SN5b's knots (one unit per group: the executor
    shifts the waypoints of a line by the slot, that would lead beside the gate)."""
    SL = sys.modules.get("twai_sally") or __import__("twai_sally")
    g = f["gate"]
    to = tuple(g.get("outside") or _add(tuple(g["pos"]), f["fwd"], UF3FW_OUT_M))
    try:
        way = SL.way_out(tac, u, dict(g, outside=to))[:-1]
    except Exception:  # noqa: BLE001  (no street net)
        way = [tuple(g["pos"])]
    x = u["id"]
    return {"name": "UF3 way out %s" % x, "units": [x], "task": "move", "to": list(to), "shape": "free", "run": True,
            "positions": [{"unit": x, "x": to[0], "z": to[1]}], "waypoints": [list(p) for p in way]}


def _marks(st, st2, others):
    """What the field step wrote for the executor (st["mcav1"], st["dp1_width"], his spears and pikes ...), without
    entries of the own units inside (others) and without army-wide flags (st["pa1_field"]): they keep the siege rules."""
    def mine(e):
        return not (e in others or (isinstance(e, tuple) and any(x in others for x in e)))
    for k, v in st2.items():
        if k in RAW_KEYS or not v:
            continue
        old = st.get(k)
        if isinstance(v, dict) and isinstance(old, (dict, type(None))):
            new = {a: b for a, b in v.items() if mine(a)}
            if new:
                st[k] = {**(old or {}), **new}
        elif isinstance(v, (set, list)) and isinstance(old, (set, list, type(None))):
            new = [a for a in v if mine(a)]
            if new:
                st[k] = type(v)(list(old or []) + [a for a in new if a not in (old or ())])


def _drop(f, uid):
    if uid in f["units"]:
        f["units"].remove(uid)
    for ids in f["lines"].values():
        ids[:] = [x for x in ids if x != uid]
