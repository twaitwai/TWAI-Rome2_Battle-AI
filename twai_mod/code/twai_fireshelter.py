"""twai_fireshelter.py - UF3: a settlement defence under missile fire it cannot answer shelters out of his range or
sallies out (owner rules 20.12., player reports Attila and TDD: the garrison held and was shot to pieces).

Scope: the AI defends a settlement: a walled city with a city map (siege path), a siege without a map, a village or a
fort in hold mode (field path; VIL1 "field" and FORT2 "out" fight outside anyway). Field battles never change.
Trigger: UF3_MIN_UNITS own units lose men without melee contact (twai_underfire._lossy on UF3_LOSS_N ticks within
UF3_WINDOW_S) or ATR1's loss balance says worn (twai_underfire._men / _worn, own state), AND a shooter of his is not
answered: no own missile unit with ammunition reaches it from where it stands (out-ranged, dry or absent).
Then, per exposed unit (melee foot, riders, the general, dry shooters; in reach of a live shooter of his + GF_PAD_M):
- shelter: a spot inside the settlement out of reach of every shooter of his + GF_AWAY_M (twai_genfire _cands and
  _zone_ok; street nodes of the map, rings round the unit and the plaza), UF3_FOE_M from his other units. "Inside":
  the map's inside test, else UF3_NOMAP_R round the plaza (owner 20.12.: a settlement is always known by its plaza;
  only without any plaza the start centre of the own army stands for it). Own missile
  units keep their posts and shoot.
- sortie: no such spot. UF3f (twai_firesortie, owner 21.12., switch UF3F_ON): never a lone unit; when at least a
  third of the melee units have no spot, the force sallies together and fights a field battle outside (see there);
  else those units hold. With UF3F_ON off, the old rule of 20.12.: the unit attacks (even when the sortie will
  likely lose): his shooters first, then his nearest weaker foot, then any shooter or foot it can reach. Never a target faster than the chaser unless it is pinned,
  riders never into a spear front (twai_spearguard.spear_front). Nothing reachable: it holds. The general never sallies.
Return: shelter ends when no live shooter of his reached our posts for UF3_CALM_S s, or at once when his melee foot is
UF3_ASSAULT_M from a gap, gate, wall or post (back to the posts; no new shelter or sortie while that holds). A sortie
ends when his shooters are dead, fled or dry, or when they left the range of our posts and a shelter spot exists;
without a spot it keeps fighting outside. Ended units get their normal orders (SD1 brings walled units back in).
Orders: groups "UF3 shelter <id>" / "UF3 sortie <id>", class safety (twai_arbiter OWNERS), through twai_arbclaim
may_take / take; safety wins: withdraw / release groups, routing units, Claude directives, units in melee (shelter
only) and the general during a GE1 job are left alone. SD1 lets UF3's own groups pass (passes, open_target).
Hooks: Tactician.step after VCY.finish (field path), Tactician.siege_finish after SN5b's after() (siege path).
Log prefix "UF3:". State tac._uf3. Values marked guessed are for the owner's game test."""
import sys

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_firesortie as FSO   # UF3f (owner 21.12.): the sortie together, as a field battle
import twai_genfire as GF
import twai_underfire as UF
from twai_unitq import alive_e as _live
from twai_unitq import clamp_pt as _clamp
from twai_unitq import contact_m as _contact
from twai_unitq import dist_pt as _d
from twai_unitq import xz_float as _p

UF3_ON = True            # UF3 switch (owner 20.12.); False = no change at all
UF3_LOSS_N = 3           # guessed: ticks with UF1 losses (2 men in 10 s, no melee) within the window = under fire
UF3_WINDOW_S = 20        # guessed: the window of that count
UF3_MIN_UNITS = 2        # guessed (as UF1_MIN_UNITS): this many own units under fire
UF3_ANSWER_PAD_M = 15.0  # an own shooter answers his shooter within its data range + this (as GF_PAD_M)
UF3_CALM_S = 10          # guessed: no live shooter of his in reach of our posts this long: shelter ends
UF3_ASSAULT_M = 40.0     # owner 20.12. (about 40 m, guessed): his melee foot this near a gap, gate, wall or post
UF3_FOE_M = 60.0         # guessed: a shelter spot keeps this from his other units
UF3_SPREAD_M = 30.0      # guessed: two shelter spots this far apart (when such spots exist)
UF3_NOMAP_R = 150.0      # guessed: without an inside test "inside" = this near the plaza (or the start centre)
UF3_ESCORT_M = 50.0      # guessed: his melee units this near a shooter escort it ...
UF3_ESCORT_K = 1.0       # ... strongly when their power exceeds the sortie team's power times this
UF3_LOG_S = 30           # the same log line at most this often
SRC = "UF3"
PASS = ("withdraw", "release")


def _mem(tac, now):
    s = tac.__dict__.get("_uf3")
    if s is None or now < s.get("tick", -1):   # a new battle
        s = tac._uf3 = {"tick": now, "hits": {}, "men": [], "own0": None, "jobs": {}, "on": False, "calm": None,
                        "said": {}, "centre": None, "field": None, "field_end": None}
    s["tick"] = now
    return s


def _say(tac, s, key, text):
    t = s["said"].get(key)
    if t is None or s["tick"] - t >= UF3_LOG_S:
        s["said"][key] = s["tick"]
        tac.log("UF3: " + text)


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _missile(tac, u):
    """An own unit that shoots: missile role with ammunition (None = unknown = has some)."""
    try:
        return _T().is_missile(tac.eff_role(u)) and (u.get("ammo") is None or u["ammo"] > 0)
    except Exception:  # noqa: BLE001
        return False


def scope(tac, st=None):
    """"city" (walled siege defence with a map), "nomap" (siege defence without a map), "village" (village or fort in
    hold mode), "fort" (fort defence, FORT2 not out) or None (no settlement defence: nothing changes)."""
    try:
        if tac.siege_def():
            return "city"
        F = sys.modules.get("twai_fort") or __import__("twai_fort")
        if F.fort(tac) == "defender":
            return None if (tac.__dict__.get("_fort1") or {}).get("f2mode") == "out" else "fort"
        V = sys.modules.get("twai_village") or __import__("twai_village")
        if V.village(tac):
            if (tac.battle or {}).get("ai") != "defender" or st is None:
                return None
            MG = sys.modules.get("twai_mapgate") or __import__("twai_mapgate")
            if MG.confirmed_model(tac, "UF3", st) is None:   # VIL1 does not command: never decide its mode here
                return "village"
            return None if V.defence_mode(tac, st) == "field" else "village"   # VIL1 decided it earlier in this step
        if tac.siege_known_def():
            return "nomap"
    except Exception:  # noqa: BLE001
        return None
    return None


def _model(tac, sc, st):
    if sc == "city":
        return tac.city
    if sc == "fort":
        return (tac.__dict__.get("_fort1") or {}).get("model")
    if sc == "village":
        try:
            return (sys.modules.get("twai_mapgate") or __import__("twai_mapgate")).confirmed_model(tac, "UF3", st)
        except Exception:  # noqa: BLE001
            return None
    return getattr(tac, "city", None)   # nomap: a city model without a closed wall ring still knows its plaza


def _plaza(tac, m):
    """Owner 20.12.: a settlement is always known by its plaza (capture point): the model's (a village map only through
    twai_mapgate, rule 0: an unconfirmed map may be the wrong one), else the city model's, else the fort model's."""
    for x in (m, getattr(tac, "city", None), (tac.__dict__.get("_fort1") or {}).get("model")):
        c = getattr(x, "plaza", None) if x is not None else None
        if c is not None:
            return (float(c[0]), float(c[1]))
    return None


def _centre(tac, s, m, own):
    """The settlement centre: the plaza; only when no plaza is known at all, the start centre of the own army."""
    c = _plaza(tac, m)
    if c is not None:
        return c
    if s["centre"] is None and own:
        s["centre"] = (sum(u["x"] for u in own) / len(own), sum(u["z"] for u in own) / len(own))
        _say(tac, s, ("noplaza",), "no plaza known: the start centre of the army (%.0f, %.0f) stands for it" % s["centre"])
    return s["centre"]


def _inside(m, centre, p):
    ins = getattr(m, "is_inside", None) if m is not None else None
    r = ins(p[0], p[1]) if ins is not None else None
    if r is not None:
        return r is True
    rr = float(getattr(m, "ring_r", 0.0) or 0.0) or UF3_NOMAP_R
    return centre is not None and _d(p, centre) <= rr


def _reaches(tac, e, p):
    return _d(_p(e), p) <= GF._reach(tac, e) + GF.GF_PAD_M


def _count(tac, st, s, own, his, now):
    """UF1 counting with the own state: lossy ticks per unit, ATR1's men history. Returns (units under fire, worn)."""
    contact = _contact()
    for u in own:
        if UF._lossy(tac, u, now) and not UF._in_melee(u, his, contact):
            h = s["hits"].setdefault(u["id"], [])
            if not h or h[-1] != now:
                h.append(now)
    for uid in list(s["hits"]):
        s["hits"][uid] = [t for t in s["hits"][uid] if now - t < UF3_WINDOW_S]
    UF._men(tac, st, s, his, now)
    worn = UF._worn(tac, st, s, his, contact, now)
    return [uid for uid, h in s["hits"].items() if len(h) >= UF3_LOSS_N], worn


def unanswered(tac, own, shooters):
    """His shooters that no own missile unit with ammunition reaches from where it stands."""
    mine = [o for o in own if _missile(tac, o) and _live(o)]
    return [e for e in shooters
            if not any(_d(_p(o), _p(e)) <= GF._reach(tac, o) + UF3_ANSWER_PAD_M for o in mine)]


def _assault(tac, sc, m, his, posts, skip=()):
    """His melee foot UF3_ASSAULT_M from a gap, gate, wall or post: the id, else None. skip: his units in melee with
    the own force outside (UF3f: the field fight is no assault)."""
    T = _T()
    anchors = list(posts)
    anchors += [tuple(g["pt"]) for g in (getattr(m, "gaps", None) or []) if g.get("pt")]
    anchors += [tuple(g["pos"]) for g in (getattr(m, "gates", None) or []) if g.get("pos")]
    wall = getattr(m, "wall_dist", None) if sc == "city" else None
    for e in his:
        if not _live(e) or e["id"] in skip or tac.is_cav_unit(e) or T.is_missile(tac.eff_role(e)):
            continue
        if any(_d(_p(e), a) <= UF3_ASSAULT_M for a in anchors):
            return e["id"]
        if wall is not None and (wall(e["x"], e["z"]) or 1e9) <= UF3_ASSAULT_M:
            return e["id"]
    return None


def _spot(tac, st, u, shooters, others, m, centre, taken, old):
    """A shelter spot for u inside the settlement, out of every shooter's reach, or None."""
    def ok(p):
        return (_inside(m, centre, p) and GF._zone_ok(tac, p, shooters)
                and all(_d(p, _p(f)) >= UF3_FOE_M for f in others))
    if old is not None and ok(old):
        return old
    pts = GF._cands(tac, u, m, False) if m is not None and getattr(m, "nodes", None) else []
    pts += GF._cands(tac, u, None, True)
    if centre is not None:
        pts += GF._cands(tac, {"x": centre[0], "z": centre[1]}, None, True) + [centre]
    good = [p for p in (_clamp(tac, q) for q in pts) if ok(p)]
    if not good:
        return None
    free = [p for p in good if all(_d(p, q) >= UF3_SPREAD_M for q in taken)] or good
    return min(free, key=lambda p: _d(p, _p(u)))


def _power(tac, units):
    try:
        return sum(tac.power(x) for x in units)
    except Exception:  # noqa: BLE001
        return float(len(units))


def _target(tac, st, u, his, shooters, own, team, old):
    """The sortie target of u (see the module text), None when nothing it can reach can be damaged."""
    T = _T()
    v = GF._speed(tac, u)
    rider = tac.is_cav_unit(u)
    SG = sys.modules.get("twai_spearguard") or __import__("twai_spearguard")

    def reach(e):
        if not _live(e) or e.get("kind") == "ship":
            return False
        if rider and SG.spear_front(e, u, st):
            return False
        return GF._speed(tac, e) <= v or bool(tac.contacts(e, own))

    def escorted(e):
        near = [f for f in his if f["id"] != e["id"] and _live(f) and not T.is_missile(tac.eff_role(f))
                and _d(_p(f), _p(e)) <= UF3_ESCORT_M]
        return _power(tac, near) > UF3_ESCORT_K * _power(tac, team)

    if old is not None:
        e = next((f for f in his if f["id"] == old), None)
        if e is not None and reach(e):
            return e
    foot = [e for e in his if not tac.is_cav_unit(e) and e not in shooters]
    pu = _power(tac, [u])
    tiers = ([e for e in shooters if not escorted(e)], [e for e in foot if _power(tac, [e]) < pu], shooters, foot)
    for tier in tiers:
        ok = [e for e in tier if reach(e)]
        if ok:
            return min(ok, key=lambda e: _d(_p(e), _p(u)))
    return None


def _free(tac, groups, u, his, melee_ok):
    """Safety wins: the unit is not UF3's to move."""
    uid = u["id"]
    if u.get("routing") or uid in (getattr(tac, "directives", None) or {}):
        return False
    g = next((x for x in groups if uid in (x.get("units") or ())), None)
    if g is not None and (g.get("task") in PASS or g.get("name", "").startswith(("Withdraw", "Retreat"))):
        return False
    if tac.is_general(u) and ((tac.__dict__.get("_gefire") or {}).get("job") is not None):
        return False
    if not melee_ok and tac.contacts(u, his):
        return False
    return True


def _order(tac, st, groups, u, job, now, m):
    uid = u["id"]
    if job["kind"] == "shelter":
        pt = job["pt"]
        g = {"name": "UF3 shelter %s" % uid, "units": [uid], "task": "move", "to": [pt[0], pt[1]], "shape": "free",
             "positions": [{"unit": uid, "x": pt[0], "z": pt[1]}], "run": True}
        way = GF._way(tac, st, u, pt, m) if m is not None and getattr(m, "nodes", None) else []
        if way:
            g["waypoints"] = way
        why = "shelter out of his missile range"
    else:
        g = {"name": "UF3 sortie %s" % uid, "units": [uid], "task": "attack", "target": job["tid"],
             "on_target_lost": "halt"}
        why = "sortie on %s" % job["tid"]
    if not AC.may_take(tac, uid, SRC, now, log=True):
        return False
    if AC.take(tac, groups, uid, g, SRC, why, now) is None:
        return False
    tac.notes[uid] = "UF3 " + why
    return True


def apply(tac, st, groups, foes=None):
    """Hook (field path after VCY.finish, siege path after SN5b's after()). Changes groups in place. Never raises."""
    if not UF3_ON:
        return
    st = FSO.full(st)   # UF3FW: siege_finish sees the state without the force outside, UF3 judges the whole army
    now = st.get("tick") or 0
    try:
        sc = FSO.keep_scope(tac) or scope(tac, st)   # UF3f: the force out keeps the scope (VIL1 field, FORT2 out)
        if sc is None:
            return
        _run(tac, st, groups, sc, now)
    except Exception as ex:  # noqa: BLE001
        s = _mem(tac, now)
        _say(tac, s, ("err",), "error %s: %s, orders unchanged" % (type(ex).__name__, ex))


def _run(tac, st, groups, sc, now):
    s = _mem(tac, now)
    own = tac.own(st)
    his = [e for e in VI.units(tac, st) if e["side"] == "E" and e.get("kind") != "ship" and tac.alive(e)]
    fired, worn = _count(tac, st, s, own, his, now)
    m = _model(tac, sc, st)
    centre = _centre(tac, s, m, own)
    shooters = [e for e in his if GF._shooter(tac, e)]
    jobs = s["jobs"]
    by = {u["id"]: u for u in own}
    for uid in [x for x in jobs if x not in by]:
        del jobs[uid]
    posts = [j["post"] for j in jobs.values()] + [_p(u) for u in own if u["id"] not in jobs]
    out = FSO.active(s)   # UF3f: the force is out
    ins = [q for q in posts if _inside(m, centre, q)]   # riders out in the field (FORT1), the force out are no posts
    posts = ins if ins or out else posts
    near = [e for e in shooters if any(_reaches(tac, e, q) for q in posts)]
    loose = unanswered(tac, own, near)
    if not s["on"] and loose and (len(fired) >= UF3_MIN_UNITS or worn):
        s["on"], s["calm"] = True, None
        _say(tac, s, ("on",), "%s under fire (%s) by %s that no own shooter answers: shelter or sortie (%s)" % (
            ", ".join(sorted(fired)) or "the army", worn or "units lose men without melee",
            ", ".join(sorted(e["id"] for e in loose)), sc))
    if not s["on"]:
        return
    s["calm"] = None if near else (s["calm"] if s["calm"] is not None else now)
    calm = s["calm"] is not None and now - s["calm"] >= UF3_CALM_S
    skip = FSO.fighting(tac, own, his, lambda p: not _inside(m, centre, p)) if out else ()
    storm = _assault(tac, sc, m, his, posts, skip)
    others = [e for e in his if e not in shooters]
    taken = []
    for uid, j in list(jobs.items()):
        u = by[uid]
        if j["kind"] == "shelter" and (calm or storm):
            del jobs[uid]
            _say(tac, s, ("back", uid), "%s back to its post (%s)" % (
                uid, "his foot %s assaults" % storm if storm else "no shooter of his reaches our posts"))
        elif j["kind"] == "sortie" and not shooters:
            del jobs[uid]
            _say(tac, s, ("back", uid), "%s returns: his shooters are dead, fled or dry" % uid)
        elif j["kind"] == "sortie" and calm:
            if _spot(tac, st, u, shooters, others, m, centre, taken, None) is not None:
                del jobs[uid]
                _say(tac, s, ("back", uid), "%s returns: his shooters left the range of our posts" % uid)
    if calm and not jobs and not out:
        s["on"] = False
        _say(tac, s, ("off",), "no shooter of his reaches our posts: shelter ends")
        return
    for u in own:
        uid = u["id"]
        if uid in jobs or (_missile(tac, u) and not tac.is_general(u)) or storm or out:
            continue
        if not near or not any(_reaches(tac, e, _p(u)) for e in near):
            continue
        jobs[uid] = {"kind": None, "post": _p(u), "pt": None, "tid": None, "t0": now}
    team = [by[x] for x, j in jobs.items() if j["kind"] != "shelter"]
    nospot = []
    for uid, j in list(jobs.items()):
        u = by[uid]
        if j["kind"] != "sortie":
            pt = None if (storm or calm) else _spot(tac, st, u, shooters, others, m, centre, taken, j["pt"])
            if pt is not None:
                if j["kind"] != "shelter" or j["pt"] is None or _d(pt, j["pt"]) > GF.GF_KEEP_M:
                    _say(tac, s, ("sh", uid), "%s shelters at (%.0f, %.0f), out of reach of %s" % (
                        uid, pt[0], pt[1], ", ".join(sorted(e["id"] for e in shooters))))
                j["kind"], j["pt"] = "shelter", pt
                taken.append(pt)
            elif tac.is_general(u) or storm or FSO.UF3F_ON:   # UF3f: no lone sortie, the force decides together
                if FSO.UF3F_ON and not tac.is_general(u) and not storm:
                    nospot.append(uid)
                del jobs[uid]
                continue
            else:
                j["kind"], j["pt"] = "sortie", None
        if j["kind"] == "sortie":
            e = _target(tac, st, u, his, shooters, own, team or [u], j["tid"])
            if e is None:
                _say(tac, s, ("hold", uid), "%s: no shelter spot and nothing it can reach to damage, holds" % uid)
                del jobs[uid]
                continue
            if e["id"] != j["tid"]:
                _say(tac, s, ("so", uid, e["id"]), "%s sallies out on %s (no shelter spot; his shooters first)" % (
                    uid, e["id"]))
            j["tid"] = e["id"]
        if _free(tac, groups, u, his, j["kind"] == "sortie"):
            _order(tac, st, groups, u, j, now, m)
    if FSO.UF3F_ON:   # UF3f: start, run or end the sortie of the force together
        FSO.step(tac, st, groups, s, {"now": now, "sc": sc, "m": m, "centre": centre, "own": own, "his": his,
                                      "shooters": shooters, "near": near, "storm": storm, "nospot": nospot})


def passes(tac, u, g):
    """SD1 judge: True for UF3's own group of u while UF3 holds the unit (its sortie may leave the walls)."""
    try:
        j = ((tac.__dict__.get("_uf3") or {}).get("jobs") or {}).get(u["id"])
        return bool(UF3_ON and (j or FSO.holds(tac, u["id"])) and str(g.get("name", "")).startswith("UF3 "))
    except Exception:  # noqa: BLE001
        return False


def open_target(tac, t):
    """SD1 sortie_veto: True when a UF3 sortie runs on t (SN5b's riders may support it)."""
    try:
        jobs = (tac.__dict__.get("_uf3") or {}).get("jobs") or {}
        return bool(UF3_ON and t and (any(j.get("tid") == t.get("id") for j in jobs.values())
                                      or t.get("id") in FSO.targets(tac)))
    except Exception:  # noqa: BLE001
        return False
