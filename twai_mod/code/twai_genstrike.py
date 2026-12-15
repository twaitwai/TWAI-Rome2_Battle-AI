"""twai_genstrike.py: H5, general rear strike (owner rules 17.11., Entscheidungen_BlockA "H5").

Extends the general's existing strike (Tactician.general_strike_target, general_escape, general_guard_groups and the
"General strike" group in general_groups); no parallel path. Hooks behind twai_tactics.H5_ON.
- Only a mounted general (json role, a "general" by his json category, as in twai_noretreat.free_role).
- Target: a visible enemy, alive, in melee with the own front, H1 break score H5_BREAK or more, within H5_RADIUS_M of
  the general, no free enemy cavalry within H5_RADIUS_M of the general or of the target, no elephant
  (twai_elephant.is_elephant), and the old strike clearance holds (Tactician.target_safe: no other fighting enemy within
  GENERAL_STRIKE_CLEAR_M of the target, no free spears beside it); a running strike ends when it no longer holds.
- The strike lasts at most H5_STRIKE_S after the impact (H5_RIDE_MAX_S without impact) (attack from the rear), then the general goes back behind the line
  (the old "General behind the line" move). No new strike until he stands H5_BACK_M behind the front (or H5_BACK_MAX_S).
- Cooldown H5_COOL_S only when there is danger for him then (free enemy cavalry within H5_RADIUS_M or an enemy missile
  unit within its range); no danger, no pause.
- The escort does not ride along: the H5 target is no threat for general_guard_groups (no guard units sent onto it)
  and no reason for general_escape (he stays in the melee with it). escort_groups keeps the escort on its wing.
- No strike when the general has under H5_MEN_MIN of his start men (H1 facts "lost", else the first seen men).
State per tactician in tac.h5gs. The module gets tac as argument and does not import twai_tactics (no cycle)."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_elephant as EL
import twai_genplus as GNP   # GN1: skip_id, the strike target is no free cavalry near itself
import twai_strikelane as SL   # GS1: a free strike side, no lane through own units
import twai_gsrider as RS   # GS1 fix 14.12.: a side within reach of a free enemy rider is the second choice

H5_RADIUS_M = 150.0      # target this close to the general; no free enemy cavalry this close to general or target
H5_BREAK = 50            # H1 break score of the target at or above this
H5_STRIKE_S = 10         # strike at most this long after the impact (owner 17.11.), then back behind the line
H5_RIDE_MAX_S = 30       # no impact this long after the start: give the strike up
H5_MEN_MIN = 0.5         # no strike when the general has fewer than this share of his start men
H5_BACK_M = 30.0         # back phase over when the general stands this far behind the front ...
H5_BACK_MAX_S = 30       # ... or after this long
H5_COOL_S = 30           # pause after the back phase, only when there is danger for the general then
H5_MISSILE_M = 150.0     # missile range when neither the state nor the json gives one
FRONT_ROLES = ("line1", "line2", "reserve")
# H5 fix 09.12. (game test 20261208_111206 B2 11:41:54: strike on E1.5 at break 61; the way to its rear ran past the
# fighting foot E1.12 and the general fell into melee with it at 11:42:21). H5 had no ratio gate at all, only the break
# score; with stats ratios (STR1) the line wins more often and more H5 strikes start. Re-anchored 09.12. for stats:
H5_WAY_ON = True         # False = H5 starts and runs as before this fix
H5_WAY_CLEAR_M = 30.0    # no non-routing enemy foot (not the target) this close to his way to the strike side
H5_FC_ON = True          # new strike only when the forecast (twai_forecast, GRP1 path joiners) reaches FC_ALONE_R

PASS = object()          # general_strike_target: no H5 decision, the old rules decide


from twai_unitq import module_of_tac as _T


from twai_unitq import xz_pos as _pos


from twai_unitq import dist_pt as _dist
from twai_unitq import db_range   # owner 12.12.: the database range counts first


class State:
    def __init__(self):
        self.mode = None     # None | "strike" | "back" | "cool"
        self.tid = None      # target id of the running strike
        self.since = 0       # tick the strike / back phase began
        self.until = 0       # end tick of the cooldown
        self.last = None     # last tick seen (a smaller tick = new battle: reset)
        self.side = None     # H5 fix 09.12.: the GS1 side with the clear way (GS1 rides it, see SL.prefer_side)


def state(tac):
    s = getattr(tac, "h5gs", None)
    if s is None:
        s = tac.h5gs = State()
    return s


def _log(tac, text):
    try:
        tac.log("H5: " + text)
    except Exception:  # noqa
        pass


def mounted(tac, g):
    """The general's unit is cavalry: json role (shock, melee, missile cavalry, chariot), or role "general" with the
    json category of cavalry (the convention of twai_noretreat.free_role and twai_fatigue)."""
    try:
        r = tac.db.role_of(g)
        if r == "general":
            return (tac.db.get(g["type"]) or {}).get("category") == "cavalry"
        return bool(_T(tac).is_cav(r))
    except Exception:  # noqa
        return False


def men_share(tac, g):
    """Share of the general's start men: H1 facts "lost" (start = first tick seen), else tac.init_men."""
    h1 = getattr(tac, "h1", None)
    if h1 is not None:
        f = h1.facts(g["id"])
        if f and f.get("lost") is not None:
            return 1.0 - float(f["lost"])
    start = tac.init_men.get(g["id"]) or g["men"] or 1
    return g["men"] / float(start)


def _seen(e):
    return e.get("visible") is not False and not e.get("hidden")


def free_cav_near(tac, p, foes, own, skip=None):
    """Free enemy cavalry (javelin cavalry too) within H5_RADIUS_M of point p; GN1: not the strike target (skip)."""
    return [e for e in foes if tac.is_free_cav(e, own) and _dist(_pos(e), p) < H5_RADIUS_M and e["id"] != skip]


def missile_near(tac, g, foes):
    """Enemy missile units (not routing, ammunition not known to be empty) with the general inside their range."""
    T = _T(tac)
    out = []
    for e in foes:
        if e.get("routing") or not T.is_missile(tac.db.role_of(e)):
            continue
        if e.get("ammo") is not None and e["ammo"] <= 0:
            continue
        rng = db_range(tac.db, e) or e.get("range") or H5_MISSILE_M
        if _dist(_pos(e), _pos(g)) < rng:
            out.append(e)
    return out


def danger(tac, g, foes, own):
    """Danger for the general (owner): free enemy cavalry or enemy missile units near."""
    return bool(free_cav_near(tac, _pos(g), foes, own) or missile_near(tac, g, foes))


def front(tac, own, g):
    """Own units that form the front: not the general, not routing, a line role or foot."""
    T = _T(tac)
    return [a for a in own if a["id"] != g["id"] and not TRIP.rt(a, "T01-247", "twai_genstrike.front")
            and (tac.roles.get(a["id"]) in FRONT_ROLES or not T.is_cav(tac.db.role_of(a)))]


def candidates(tac, g, foes, own):
    """[(score, target)] for a new rear strike."""
    h1 = getattr(tac, "h1", None)
    if h1 is None:
        return []
    line = front(tac, own, g)
    out = []
    for e in foes:
        if not tac.alive(e) or not _seen(e) or _dist(_pos(e), _pos(g)) >= H5_RADIUS_M:
            continue
        if not tac.contacts(e, line):
            continue
        sc = h1.score(e["id"])
        if sc is None or sc < H5_BREAK:
            continue
        if (free_cav_near(tac, _pos(e), foes, own, GNP.skip_id(e["id"])) or EL.is_elephant(tac, e)
                or not tac.target_safe(e, own, foes)):
            continue     # review 17.11.: no elephants; the old strike clearance (target_safe) holds for H5 too
        if SL.GS1_ON and not SL.ok(tac, g, e, own):
            continue     # GS1: no free strike side or the target is surrounded
        out.append((sc, e))
    return out


def _ways(tac, g, t, own):
    """H5 fix 09.12.: [(side, points)] of his way to the strike, one per free GS1 side, shortest first: general,
    waypoint, run-up, edge. [(None, [general, target])] when GS1 is off or no side is free."""
    gp = _pos(g)
    if SL.GS1_ON:
        free = sorted((s["len"], n, s) for n, s in SL.evaluate(tac, g, t, own)["sides"].items() if s["free"])
        if free:
            return [(n, [gp] + ([s["way"]] if s["way"] else []) + [s["run"], s["edge"]]) for _l, n, s in free]
    return [(None, [gp, _pos(t)])]


def _blocker_on(tac, t, foes, pts):
    """Id of a non-routing enemy foot unit (not the target) within H5_WAY_CLEAR_M of the way pts, or None."""
    for f in foes:
        if f["id"] == t["id"] or TRIP.rt(f, "T01-248", "twai_genstrike._blocker_on") or not tac.alive(f) or not _seen(f) or f.get("kind") == "cav":
            continue
        if _T(tac).is_cav(tac.db.role_of(f)):
            continue      # riders are free_cav_near's business
        p = _pos(f)
        if min(SL._seg_dist(p, a, b) for a, b in zip(pts, pts[1:])) < H5_WAY_CLEAR_M:
            return f["id"]
    return None


def way_side(tac, g, t, foes, own, strict=False):
    """H5 fix 09.12.: (side, None) = the first free GS1 side (by length) whose way is clear (GS1 fix 14.12.: and safe from
    free enemy riders, else the first clear side as before); (None, blocker id) when
    every way is blocked; (None, None) = straight way, clear (GS1 off). strict (SU1 fix 15.12., an optional strike):
    a side that only a free enemy rider reaches is no side, (None, None) when that is all there is."""
    first, held = None, None
    for name, pts in _ways(tac, g, t, own):
        b = _blocker_on(tac, t, foes, pts)
        if b is None:
            if not RS.GS1_RIDER_SIDE_ON or RS.rider_on(tac, g, pts, foes, own, t["id"]) is None:
                return name, None
            held = held or (name,)    # GS1 fix 14.12.: clear of foot, but a free enemy rider reaches it: the second choice
            continue
        first = first or b
    return (held[0], None) if held and not strict else (None, first)


def way_blocker(tac, g, t, foes, own, side=None):
    """Blocker id on the way (on the given side when side is set and free, else on any way: None when one is clear)."""
    if side is not None:
        for name, pts in _ways(tac, g, t, own):
            if name == side:
                return _blocker_on(tac, t, foes, pts)
    return way_side(tac, g, t, foes, own)[1]


def safe(tac, st, g, t, foes, own):
    """H5 fix 09.12.: None when a new strike on t may start, else the reason (logged by the caller)."""
    state(tac).side_try = None
    if H5_WAY_ON:
        side, b = way_side(tac, g, t, foes, own)
        if b:
            return "%s fights within %.0f m of his way" % (b, H5_WAY_CLEAR_M)
        state(tac).side_try = side
    if H5_FC_ON:
        FC = sys.modules.get("twai_forecast") or __import__("twai_forecast")
        go, r = FC.decide(tac, st, g, t, foes, own, who="H5")
        if not go or r < FC.FC_ALONE_R:
            return "forecast %.1f under %.1f" % (r, FC.FC_ALONE_R)
    return None


def behind_line(tac, st, g, foes):
    """The general stands H5_BACK_M behind the front (front_ref, else the first line, else the anchor), out of melee."""
    T = _T(tac)
    ref = tac.front_ref
    if ref is None:
        ln = [u for u in tac.with_role(st, "line1")]
        ref = T.centroid(_pos(u) for u in ln) if ln else tac.anchor
    fwd, _lat = tac.axes()
    depth = (g["x"] - ref[0]) * fwd[0] + (g["z"] - ref[1]) * fwd[1]
    return depth <= -H5_BACK_M and not tac.contacts(g, foes)


def _end(tac, s, now, why):
    _log(tac, "general rear strike on %s over (%s), back behind the line" % (s.tid, why))
    s.mode, s.since = "back", now
    gs = getattr(tac, "gen_strike", None)
    if gs and gs[0] == s.tid:
        tac.gen_strike, tac.gen_hold = None, None


def _reset(tac, s):
    gs = getattr(tac, "gen_strike", None)
    if s.mode == "strike" and gs and gs[0] == s.tid:
        tac.gen_strike, tac.gen_hold = None, None
    s.mode, s.tid = None, None


def target(tac, st, g, foes, own):
    """Hook at the top of Tactician.general_strike_target. Returns the target of the running or a new rear strike, None
    while the general goes back behind the line (no strike at all), or PASS (the old strike rules decide)."""
    s = state(tac)
    now = st["tick"]
    if s.last is not None and now < s.last:
        s.__init__()
    s.last = now
    if tac.endgame or getattr(tac, "h1", None) is None:
        _reset(tac, s)
        return PASS
    if s.mode == "strike":
        gs = tac.gen_strike
        if not gs or gs[0] != s.tid:
            _end(tac, s, now, "interrupted")
            return None
        t = st["by_id"].get(s.tid)
        esc = getattr(tac, "gen_esc_last", None)     # general_escape ran him clear of another enemy since the start
        why = None
        if t is None or not tac.alive(t) or not _seen(t):
            why = "target gone"
        elif esc and esc[1] >= s.since and esc[0] != s.tid:
            why = "another enemy was on him"
        if why is None and getattr(s, "hit", None) is None and tac.contacts(g, [t]):
            s.hit = now                               # owner 17.11.: the strike time counts from the impact
        hit = getattr(s, "hit", None)
        if why:
            pass
        elif hit is not None and now - hit >= H5_STRIKE_S:
            why = "%d s after impact" % H5_STRIKE_S
        elif hit is None and now - s.since >= H5_RIDE_MAX_S:
            why = "no impact after %d s" % H5_RIDE_MAX_S
        elif (free_cav_near(tac, _pos(g), foes, own, GNP.skip_id(t["id"]))
              or free_cav_near(tac, _pos(t), foes, own, GNP.skip_id(t["id"]))):   # GN1: not the target itself
            why = "free enemy cavalry near"
        elif not tac.target_safe(t, own, foes):
            why = "another enemy near the target"
        elif men_share(tac, g) < H5_MEN_MIN:
            why = "general under %d %% men" % int(H5_MEN_MIN * 100)
        elif SL.GS1_ON and not SL.ok(tac, g, t, own):
            why = "no free strike side (GS1)"
        elif H5_WAY_ON and hit is None and way_blocker(tac, g, t, foes, own, s.side):
            why = "%s fights near his way (fix 09.12.)" % way_blocker(tac, g, t, foes, own, s.side)
        if why:
            _end(tac, s, now, why)
            return None
        return t
    if s.mode == "back":
        if not behind_line(tac, st, g, foes) and now - s.since < H5_BACK_MAX_S:
            return None
        if danger(tac, g, foes, own):
            s.mode, s.until = "cool", now + H5_COOL_S
            _log(tac, "general back behind the line, danger near: pause %d s" % H5_COOL_S)
            return PASS
        s.mode = None
    if s.mode == "cool":
        if now < s.until:
            return PASS
        s.mode = None
    if tac.gen_strike or not mounted(tac, g) or men_share(tac, g) < H5_MEN_MIN:
        return PASS
    if free_cav_near(tac, _pos(g), foes, own):
        return PASS
    cands = candidates(tac, g, foes, own)
    if not cands:
        return PASS
    sc, t = max(cands, key=lambda c: (c[0], -_dist(_pos(c[1]), _pos(g))))
    why = safe(tac, st, g, t, foes, own)
    if why:
        if getattr(s, "said", None) != (t["id"], why[:6]) or now - getattr(s, "said_t", -99) >= 30:
            s.said, s.said_t = (t["id"], why[:6]), now
            _log(tac, "general %s no rear strike on %s: %s (fix 09.12.)" % (g["id"], t["id"], why))
        return PASS
    s.mode, s.tid, s.since, s.hit = "strike", t["id"], now, None
    s.side = getattr(s, "side_try", None) if SL.GS1_ON else None
    if s.side:
        SL.prefer_side(tac, g["id"], t["id"], s.side)     # the movement rides the side that was checked
    tac.gen_strike, tac.gen_hold = (t["id"], now), None
    _log(tac, "general %s rear strike on %s (break %d, %.0f m), at most %d s%s" % (
        g["id"], t["id"], sc, _dist(_pos(t), _pos(g)), H5_STRIKE_S,
        (" by the %s side" % s.side) if s.side else ""))
    return t


def striking(tac):
    """Id of the target of the running H5 strike (still the tactician's gen_strike), or None."""
    s = getattr(tac, "h5gs", None)
    gs = getattr(tac, "gen_strike", None)
    return s.tid if s is not None and s.mode == "strike" and gs and gs[0] == s.tid else None


def drop(tac, units):
    """general_escape (enemies on him) and general_guard_groups (threats): the H5 target is no reason to run and no
    job for guard units while the strike runs (the escort does not ride along) and while he goes back behind the line
    (the escape leg would run him away from the target, deeper into the enemy's rear)."""
    s = getattr(tac, "h5gs", None)
    tid = striking(tac) or (s.tid if s is not None and s.mode == "back" else None)
    return [u for u in units if u["id"] != tid] if tid else units


def group(tac, grp):
    """The "General strike" group of general_groups: an H5 strike comes from the rear."""
    tid = striking(tac)
    if not tid or grp.get("target") != tid:
        return grp
    grp["attack_from"] = "rear"
    grp["name"] = "General rear strike"
    sc = tac.h1.score(tid) if getattr(tac, "h1", None) is not None else None
    for uid in grp.get("units") or []:
        tac.notes[uid] = "General: strike on %s from the rear (H5, break %s)" % (tid, sc)
    if SL.GS1_ON:   # GS1: from a free side through a clear lane (in place)
        SL.shape_in(tac, grp)
    return grp
