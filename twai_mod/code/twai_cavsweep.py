"""twai_cavsweep.py - CS1 (owner 22.11., game test 20261122_194728 battle 3): cavalry superiority sweep.

Why: battle 3 the enemy had one rider unit (his general E1.1), TWAI had A1.4, A1.5, its general and elephants. CH1 held
at 0.86 (GL1623/1636/1668) and refused Claude's rider directives (GL1669/1679); before contact the hammer only waited,
MC1 kept A1.4 as A1.5's cover, HC1 starts only on a pinned enemy. Nothing sent the riders to seek the enemy riders.
Owner: "the riders had superiority but did not push forward; the cover cavalry stayed with them".

Owner rule (owner 22.11.): "If superiority WITHOUT the general (men combined with stats) reaches 2.0, the general
stays with the army as cover and the riders ride alone. If 2.0 is not reached without him, they ride only at 2.5,
counted WITH him, and then he rides with them." When riding, the main riders ride ahead of the army, seek the enemy
riders and attack them. R-FL1 (twai_flankrule) stays: no walk round, no frontal charge on free spears, pikes, hoplites.

Ratios: twai_cavhold.army_ratio (with the general) and army_ratio_without_general (CH1b, one value per tick).
- Mode A: without general >= CS1_SOLO_R 2.0. Hunters = all own non-general riders (missile cavalry too). The general
  is the cover: he keeps any "General" / guard / escape job; only from another engine group he is taken back as
  "CS1 cover <id>" (CH1_WAIT_M behind the centre of the own foot) and strikes an enemy rider within CS1_GEN_STRIKE_M.
- Mode B: else with general >= CS1_WITH_GEN_R 2.5. Hunters include the general, unless GE1 (worn, escape job), GN2
  (start_ok / end_why on the target point) or melee forbid; then he keeps his group.
- Hysteresis: a sweep ends below CS1_OFF_F 0.85 x its threshold or after CS1_UNDER_S 10 s under it, a state lasts at
  least CS1_MIN_S 15 s; mode B turns into A when 2.0 is reached without him. No free or unseen enemy rider left: the
  sweep ends at once (hammer and the old rules). A sweep starts only with a free visible enemy rider.
- Hunt: the nearest free visible enemy rider (not routing, not bound in melee with own foot, at least CS1_MEN share as
  CH1) not within CS1_SPEAR_COVER_M of free enemy spears, pikes or hoplites; kept unless another is CS1_SWITCH_M
  nearer. Shock and melee riders (and javelin riders with spent ammunition): attack at a run. Missile cavalry with
  ammunition: attack with keep_range_m = CS1_KEEP_FRAC of its throwing range (twai_pilanow.rng), the SK1/SV1 fire
  mode. No target: move CS1_AHEAD_M ahead of the line front (twai_anchorpace.line_ref) on the wing where enemy riders
  were last seen (else the open wing), at most CS1_MAX_AHEAD_M ahead, pulled back while enemy foot lies within
  CS1_FOOT_M of the point.
- Left alone: riders in melee, CH1's exempt groups (guard, general, escape, elephants, exits, emergencies, withdrawn,
  hands off), "Claude:" directives and "Plan:" tasks (Claude keeps priority), routing riders.
Groups "CS1 hunt <id>", "CS1 ahead <id>", "CS1 cover <id>" ("CS1 " in twai_cavhold.EXEMPT, twai_front2.KEEP_PREFIX,
twai_pikes.NO_RECRUIT, twai_arbiter.OWNERS). Hook: Tactician.step right before CH1 (field, after SW1). Switch CS1_ON.
State tac._cs1. Never raises ("CS1 error: ...", the groups stay as they were). No import of twai_tactics.

CS1b (owner 23.11., G-FX23 session 20261122_231325, switch CS1B_ON): (a) mode B only while the general really rides
(_gen_may_ride true; the general is judged first), else no CS1 groups at all, logged once (GL45-48, GL543-546: hunters
went out without him). (b) a hunter whose matchup against its target is "loses" (twai_startplan.verdict, the briefing
table) hunts only with more hunters on that target worth CS1B_PAIR_R together (A1.4, 23 men, sent 540 m on E1.1).
(c) spear cover enters at the ring and leaves CS1B_COVER_OUT_M beyond it; a hunt keeps its target CS1B_HUNT_S
(hunt / ahead flips every 1 to 25 s, GL99-121). (d) the ride-ahead point stays until the new one is CS1B_AHEAD_KEEP_M
off or CS1B_AHEAD_KEEP_S passed (20 to 30 m jumps every tick, GL183-197). (e) no hunt for a rider CH1 broke off within
CS1B_BRK_S (GL610: re-sent 3 s later, the CS1 group made CH1 drop its break off). (f) only dead or routed enemy riders
end the sweep at once; bound or hidden ones: CS1B_WAIT_S (GL1002-1104).
SR1 (twai_spearring, switch SR1_ON): the spear ring in _covered (80 m, own riders do not pin a spear), no hunt path
through it, ahead points 100 m off enemy foot, no wavering, half-strength or empty missile hunters, Claude's recover lock.
CS1c (owner 23.11., session 20261123_014110 B3, switch CS1C_ON): (a) mode B with the general refused (GN2, GE1, melee):
when the ratio without him reaches CS1_SOLO_R the other riders hunt and he covers (_cover), else no CS1 groups as CS1b
(GL1513-1515). (b) enemy riders bound in melee with own foot count as enemy riders: they keep the sweep on and are prey
(spear cover, SR1 path, CS1b matchup as for free ones; GL1543 "sweep off" while E1.1 and E1.6 were bound). The start
gate and the CH1b ratios (free riders) are unchanged.
CS1d (scene runner IV3 scene 1, switch CS1D_ON): a non-general rider whose group belongs to an emergency writer
(twai_arbiter.owner_of class "emergency", in practice "Relief SU1") is left alone: SU1 (prio 90) outranks CS1 (safety
60), so CS1 takes the rider back only after SU1's group is gone. Before, CS1 took A1.8 from its SU1 relief whenever it
was out of contact with its hunted rider and skipped it on contact (CH._touch), a hunt / relief flip every 1 to 2 s.
"""
from twai_unitq import log as _ulog   # P2b T17 M1
import math
import sys

import twai_cavhold as CH
import twai_cavkeep as CS2   # CS2 (01.12.): soft prey kept, GN2 re-check of a new hunt (CS2.CS2_ON)
import twai_cmdhelp as CMDH   # CMD5a: the loan book refuses lent units, covers, cores, resting units
import twai_linekeep as LK
import twai_spearring as SR   # SR1: riders keep away from enemy spears (SR.SR1_ON)
import twai_cavexit as CX   # CX1: the ride-ahead point out of his riders' and spears' reach (CX.CX1_ON)
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_genhome as GH   # GE4 fix 14.12.: the cover point of each general (his own line or gap group)
import twai_ridehold as CPP   # CPP1: CS1 proof for ARB7b, no ride ahead on an old spot, wing hysteresis, GEN3 guard

CS1_ON = True                # owner 22.11.: new switches on; False = the engine exactly as before
CS1_SOLO_R = 2.0             # owner: superiority without the general: the riders ride alone, he covers
CS1_WITH_GEN_R = 2.5         # owner: else superiority counted with the general: he rides with them
CS1_OFF_F = 0.85             # coordinator: a running sweep ends below this share of its threshold ...
CS1_UNDER_S = 10             # ... or after this long under the threshold (s)
CS1_MIN_S = 15               # coordinator: a sweep state lasts at least this long (s)
CS1_SPEAR_COVER_M = 40.0     # coordinator (R-FL1): an enemy rider this close to free enemy spears is not chased
CS1_AHEAD_M = 80.0           # coordinator: no rider in sight: ride this far ahead of the own line front
CS1_MAX_AHEAD_M = 250.0      # coordinator: never farther ahead of the line front than this
CS1_GEN_STRIKE_M = 80.0      # coordinator: the covering general strikes only an enemy rider this close to him
CS1_SWITCH_M = 30.0          # guessed: a hunter changes its target only for one this much nearer
CS1_KEEP_FRAC = 0.8          # guessed: missile cavalry skirmishes at this share of its throwing range
CS1_KEEP_M = 80.0            # guessed: keep range of a missile rider without a known range
CS1_FOOT_M = 60.0            # guessed: the ahead point keeps this far from enemy foot ("never into its front")
CS1_WING_OUT_M = 30.0        # guessed: the ahead point lies this far outside the own wing end
CS1_SLOT_M = 25.0            # guessed: lateral spacing of several riders at one ahead point
CS1_RUN_M = 60.0             # guessed (CH1_RUN_M): a move runs beyond this distance
CS1B_ON = True               # CS1b (owner 23.11., G-FX23): sweep fixes (a) to (f) below; False = CS1 as before
CS1B_COVER_OUT_M = 20.0      # CS1b (c): a covered enemy rider counts as free again only this far beyond the ring
CS1B_HUNT_S = 10             # CS1b (c): a hunt keeps its target at least this long (s)
CS1B_AHEAD_KEEP_M = 30.0     # CS1b (d): the ride-ahead point stays until the new one lies this far off ...
CS1B_AHEAD_KEEP_S = 15       # ... or this long passed (s)
CS1B_BRK_S = 20              # CS1b (e): no hunt for a rider CH1 broke off within this long (s)
CS1B_WAIT_S = 15             # CS1b (f): enemy riders only bound or hidden: the sweep waits this long (s)
CS1B_PAIR_R = 1.5            # CS1b (b): two or more hunters together worth this many targets may hunt a "loses"
CS1C_ON = True               # CS1c (owner 23.11., session 20261123_014110): general refused, bound riders; False = CS1b
CS1E_ON = True               # CS1e (game test 20261123_151227): no take of a rider that covers a missile rider (MC1 cover)
CS1D_ON = True               # CS1d (IV3 scene 1): no take from an emergency group (SU1 relief); False = CS1c
PREFIX = "CS1 "
CLAUDE = ("Claude:", "Plan:")
GEN_KEEP = ("General", "Guard general", "Escape")
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _mem(tac, now):
    m = tac.__dict__.get("_cs1")
    if m is None or (m.get("tick") is not None and now is not None and now < m["tick"]):
        m = tac.__dict__["_cs1"] = {"mode": None, "t0": -1e9, "under": None, "seen": {}, "u": {}, "tick": None,
                                    "gen": None}
    return m


def _say(tac, m, uid, key, text):
    if m["u"].get(uid) == key:
        return
    m["u"][uid] = key
    _ulog(tac, text)   # P2b T17 M1


def want(r0, r1):
    """Mode by the owner rule: "A" (without the general >= 2.0), "B" (with him >= 2.5) or None."""
    if r0 >= CS1_SOLO_R:
        return "A"
    if r1 >= CS1_WITH_GEN_R:
        return "B"
    return None


def _ku1(tac, st, ctx, mode, r0, r1):
    """W2.1 KU1 shadow: one representative pair (first own non-general rider, nearest free enemy rider) with the ratio
    the sweep decided on (mode B: with the general, else without him) and its answer (sweep on). Changes nothing."""
    try:
        KU = __import__("twai_judge")
        if KU.KU1_MODE != "shadow":
            return
        us = [u for u in ctx.own if CH.rider(tac, u) and not CH._general(tac, u)]
        if not us or not ctx.free:
            return
        u = us[0]
        e = min(ctx.free, key=lambda f: _d(_p(f), _p(u)))
        b = mode == "B"
        KU.shadow(tac, st, "CS1", u, e, KU.kind_of(tac, st, u, e, False, ctx.own), r1 if b else r0, mode is not None,
                  CS1_WITH_GEN_R if b else CS1_SOLO_R)
    except Exception as ex:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", ex)


def _txt(mode, r0, r1):
    return ("mode A, without general %s" % CH._r(r0)) if mode == "A" else ("mode B, with general %s" % CH._r(r1))


# ---------------------------------------------------------------- the sweep state
def _state(tac, st, m, now, free, left):
    """Update m["mode"] with hysteresis. Returns (mode, r0, r1, started) where started is True on a change to on."""
    r0, r1 = CH.army_ratio_without_general(tac, st), CH.army_ratio(tac, st)
    mode, age = m["mode"], now - m["t0"]
    if mode is not None:
        if not left:
            _off(tac, m, now, "no enemy riders left")
            return None, r0, r1, False
        thr = CS1_SOLO_R if mode == "A" else CS1_WITH_GEN_R
        v = r0 if mode == "A" else r1
        if v >= thr:
            m["under"] = None
        elif m["under"] is None:
            m["under"] = now
        lost = v < CS1_OFF_F * thr or (m["under"] is not None and now - m["under"] >= CS1_UNDER_S)
        if age < CS1_MIN_S:
            return mode, r0, r1, False
        if mode == "B" and r0 >= CS1_SOLO_R:
            return _on(m, now, "A"), r0, r1, True
        if lost:
            w = want(r0, r1)
            if w is not None and w != mode:
                return _on(m, now, w), r0, r1, True
            _off(tac, m, now, "superiority lost: %s" % (
                ("without general %s" % CH._r(r0)) if mode == "A" else ("with general %s" % CH._r(r1))))
            return None, r0, r1, False
        return mode, r0, r1, False
    w = want(r0, r1)
    if w is not None and free and age >= CS1_MIN_S:
        return _on(m, now, w), r0, r1, True
    return None, r0, r1, False


def _on(m, now, mode):
    m.update(mode=mode, t0=now, under=None, gen=None)
    m["u"] = {}
    return mode


def _off(tac, m, now, why):
    if m["mode"] is not None:
        try:
            tac.log("CS1: sweep off (%s)" % why)
        except Exception:  # noqa
            pass
    m.update(mode=None, t0=now, under=None, gen=None)
    m["u"] = {}


# ---------------------------------------------------------------- geometry
def _foot_own(ctx):
    return [o for o in ctx.own_nc if LK.foot(ctx.tac, o) and not o.get("routing")]


def _front(ctx):
    try:
        r = _mod("twai_anchorpace").line_ref(ctx.tac, ctx.st)
        if r:
            return float(r[0])
    except Exception:  # noqa
        pass
    return LK.dot(tuple(ctx.tac.anchor), ctx.fwd)


def _centre(ctx):
    ft = _foot_own(ctx)
    if not ft:
        return tuple(ctx.tac.anchor)
    return (sum(o["x"] for o in ft) / len(ft), sum(o["z"] for o in ft) / len(ft))


def _covered(ctx, e):
    """The free enemy spear, pike or hoplite unit within CS1_SPEAR_COVER_M of the enemy rider e, or None."""
    out = CS1B_COVER_OUT_M if CS1B_ON and e["id"] in getattr(ctx, "cs1_cov", ()) else 0.0   # CS1b (c): hysteresis
    if SR.SR1_ON:   # SR1: the 80 m ring round free spears (own riders beside a spear do not pin it)
        return SR.ring(ctx.tac, ctx.st, _p(e), out, getattr(ctx, "sr1_sp", None))
    FL = _mod("twai_flankrule")
    for s in ctx.fight:
        if s["id"] == e["id"] or not LK.foot(ctx.tac, s) or not LK.spear_type(ctx.tac, s):
            continue
        if _d(_p(s), _p(e)) <= CS1_SPEAR_COVER_M + out and not FL.bound(ctx.st, s, None):
            return s
    return None


def _wing(ctx, m, u, left_ids):
    """+1 or -1 along lat: where enemy riders were last seen, else the open wing, else the rider's own side."""
    lat = ctx.lat
    ft = _foot_own(ctx)
    lats = [LK.dot(_p(o), lat) for o in ft] or [LK.dot(tuple(ctx.tac.anchor), lat)]
    mid = sum(lats) / len(lats)
    seen = [v for k, v in m["seen"].items() if k in left_ids]
    if seen:
        last = max(seen, key=lambda v: v[2])
        v = LK.dot((last[0], last[1]), lat) - mid
        return CPP.wing(ctx.tac, 1 if v >= 0 else -1, v, ctx.now), "last seen"   # CPP1: wing hysteresis
    ef = [e for e in ctx.fight if LK.foot(ctx.tac, e)]
    if ef:
        el = [LK.dot(_p(e), lat) for e in ef]
        right, left = max(lats) - max(el), min(el) - min(lats)   # how far the own wing reaches beyond his foot
        if abs(right - left) > 1e-6:
            return (1 if right > left else -1), "open wing"
    return (1 if LK.dot(_p(u), lat) >= mid else -1), "own side"


def ahead_point(ctx, m, u, left_ids, k=0):
    """(point, why): CS1_AHEAD_M ahead of the line front on the chosen wing, at most CS1_MAX_AHEAD_M ahead, pulled back
    while enemy foot lies within CS1_FOOT_M (never into the front of his foot)."""
    fwd, lat = ctx.fwd, ctx.lat
    side, why = _wing(ctx, m, u, left_ids)
    ft = _foot_own(ctx)
    lats = [LK.dot(_p(o), lat) for o in ft] or [LK.dot(tuple(ctx.tac.anchor), lat)]
    end = (max(lats) if side > 0 else min(lats)) + side * (CS1_WING_OUT_M + k * CS1_SLOT_M)
    front = _front(ctx)
    a = min(CS1_AHEAD_M, CS1_MAX_AHEAD_M)
    foot = [e for e in ctx.fight if LK.foot(ctx.tac, e)]

    def pt(av):
        f = front + av
        return (fwd[0] * f + lat[0] * end, fwd[1] * f + lat[1] * end)

    p = pt(a)
    gap, lo = SR.foot_gap(CS1_FOOT_M), (-SR.SR1_AHEAD_FOOT_M if SR.SR1_ON else 0.0)   # SR1: 100 m off enemy foot
    while a > lo and any(_d(_p(e), p) < gap for e in foot):
        a = max(lo, a - 20.0)
        p = pt(a)
    if CX.CX1_ON:   # CX1: out of his riders' charge distance and the ring of his free spears
        a, p = CX.ahead_back(ctx, m, u, pt, a)
    return p, why


# ---------------------------------------------------------------- groups
def _keep_range(tac, st, u):
    try:
        r = _mod("twai_pilanow").rng(u, dict(st, pj2_db=getattr(tac, "db", None)))
    except Exception:  # noqa
        r = None
    return round(CS1_KEEP_FRAC * r) if r else CS1_KEEP_M


def _skirm(tac, u):
    return CH._javelin(tac, u) and not CH._ammo_spent(u)


def _hunt(tac, st, u, e):
    g = {"name": PREFIX + "hunt " + u["id"], "units": [u["id"]], "task": "attack", "target": e["id"], "run": True,
         "on_target_lost": "halt"}
    if _skirm(tac, u):
        g["keep_range_m"] = _keep_range(tac, st, u)
    return g


def _move(name, u, to, face):
    return {"name": name, "units": [u["id"]], "task": "move", "to": [to[0], to[1]], "shape": "free",
            "positions": [{"unit": u["id"], "x": to[0], "z": to[1]}], "face": [face[0], face[1]],
            "run": _d(_p(u), to) > CS1_RUN_M}


def _claude(g):
    return str((g or {}).get("name") or "").startswith(CLAUDE)


def _target(ctx, m, u, prey):
    """The nearest prey (kept unless another is CS1_SWITCH_M nearer), or None."""
    if not prey:
        return None
    best = min(prey, key=lambda e: (_d(_p(e), _p(u)), e["id"]))
    old = next((e for e in prey if e["id"] == m.setdefault("tgt", {}).get(u["id"])), None)
    if old is not None and _d(_p(old), _p(u)) <= _d(_p(best), _p(u)) + CS1_SWITCH_M:
        best = old
    m["tgt"][u["id"]] = best["id"]
    return best


def _gen_may_ride(ctx, m, u, g, pt, skip=None):
    """Mode B: (True, "") when GE1, GN2 and the melee let the general ride to pt, else (False, why)."""
    tac, st, now = ctx.tac, ctx.st, ctx.now
    if CPP.cs1_leaves_gen(tac, m, u["id"], now):   # CPP1: his GEN3 strike runs (the plain "General" slot hid it)
        return False, "GEN3 strike"
    name = str((g or {}).get("name") or "")
    if name != "General" and name.startswith(GEN_KEEP + CH.EXEMPT) and not name.startswith(PREFIX):
        return False, "own job %s" % name
    if CH._touch(u, ctx.fight):
        return False, "in melee"
    GE = _mod("twai_genescape")
    try:
        if GE.job(tac, now) or GE.worn(tac, u):
            return False, "GE1"
    except Exception:  # noqa
        pass
    GN = _mod("twai_genradius")
    foes = ctx.enemy
    if m.get("gen") == "ended":
        return False, "GN2 ended his ride"   # no new start in this sweep state (no flip-flop at the radius)
    if m.get("gen") == "ride":
        if GN.end_why(tac, st, u, foes, PREFIX + u["id"]):
            m["gen"] = "ended"
            return False, "GN2 ended his ride"
        if CS2.CS2_ON and not CS2.gen_ok(ctx, u, pt, skip, PREFIX + u["id"]):   # CS2: a new hunt target: GN2 start
            return False, "GN2 on the new target"
        return True, ""
    if not GN.start_ok(tac, st, u, pt, foes, PREFIX + u["id"], skip):
        return False, "GN2"
    if CS2.CS2_ON:
        CS2.gen_seen(tac, ctx.now, skip)
    return True, ""


def apply(tac, st, groups, foes=None):
    """Tactician.step hook (field, after SW1, right before CH1): CS1 hunt, ahead and cover groups. Never raises."""
    if not CS1_ON:
        return
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        if not CH.field(tac, st):
            if m["mode"] is not None:
                _off(tac, m, now, "no field battle step")
            m["tick"] = now
            return
        _apply(tac, st, groups, m, now)
        CPP.cs1_wrote(tac, groups, now)   # CPP1: the units CS1 drives this tick (ARB7b proof)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CS1", e)


def _apply(tac, st, groups, m, now):
    ctx = CH.Ctx(tac, st)
    if CS2.CS2_ON:
        CS2.track(ctx, groups)   # CS2: who charges or touches soft foot (before the contact skips below)
    if SR.SR1_ON:
        SR.track(tac, st, now)   # SR1: Claude's pull-back directives (recover lock)
        ctx.sr1_sp = SR.free_spears(tac, st)
    ens = [u for u in VI.units(tac, st) if u.get("side") == "E" and u.get("kind") != "ship"
           and (u.get("men") or 0) > 0 and not u.get("routing") and CH.rider(tac, u) and CH._share_ok(tac, u)]
    ens += _mod("twai_fullarmy").hidden_riders(tac, st, (0.0, 0.0), lambda e: CH.rider(tac, e) and CH._share_ok(
        tac, e), ens)   # ARMY1: his never seen riders are left too (ids only, no position)
    for e in ctx.free:
        m["seen"][e["id"]] = (float(e["x"]), float(e["z"]), now)
    unseen = [e for e in ens if e.get("visible") is False]
    left_ids = {e["id"] for e in ctx.free} | {e["id"] for e in unseen}
    bound = [e for e in ctx.fight if CH.rider(tac, e) and CH._share_ok(tac, e) and ctx.bound(e)] if CS1C_ON else []
    left_ids |= {e["id"] for e in bound}   # CS1c (b): riders bound with own foot are targets, the sweep goes on
    left = _b_left(tac, st, m, ens, left_ids, now) if CS1B_ON else bool(left_ids)
    if CS1B_ON:
        _b_brk(tac, m, now)
    mode, r0, r1, started = _state(tac, st, m, now, bool(ctx.free), left)
    _ku1(tac, st, ctx, mode, r0, r1)   # W2.1: KU1 shadow, log only
    if mode is None:
        return
    if CS1B_ON:
        ctx.cs1_cov = m.setdefault("cov", set())
    cand = ctx.free + bound   # CS1c (b): bound enemy riders are prey too (to help kill them)
    prey = [e for e in cand if _covered(ctx, e) is None]
    covered = [e["id"] for e in cand if e not in prey]
    if CS1B_ON:
        m["cov"] = set(covered)
    old = CPP.stale(tac, m, cand, left_ids, now)   # CPP1: no rider in sight, last seen spot too old (None: off)
    hunters, gen_txt, k = [], "", 0
    pend, rides = [], None     # CS1b (b): hunts wait for the matchup check; (a): the general rides in mode B
    order = ctx.own
    if CS1B_ON and mode == "B":
        order, rides = sorted(ctx.own, key=lambda x: not CH._general(tac, x)), False   # (a): the general first
    for u in order:
        if not CH.rider(tac, u) or u.get("routing") or not CH._share_ok(tac, u):
            continue
        uid = u["id"]
        gen = CH._general(tac, u)
        if rides is False and not gen:
            if not (CS1C_ON and r0 >= CS1_SOLO_R):
                break   # CS1b (a): mode B only while the general really rides
            rides = "solo"   # CS1c (a): the general does not ride, without him 2.0 holds: the riders hunt alone
        g = next((x for x in groups if uid in (x.get("units") or ())), None) or {}
        at = next((i for i, x in enumerate(groups) if x is g), None)
        if gen and mode == "A":
            gen_txt = "; general %s covers" % uid
            new = _cover(ctx, m, u, g)
        else:
            if _claude(g) or CH._touch(u, ctx.fight):
                continue
            if not gen and g and CH.exempt(tac, st, u, g, now) and not str(g.get("name") or "").startswith(PREFIX):
                continue
            if CS1D_ON and not gen and _outranked(g):   # CS1d: an SU1 relief outranks the sweep
                continue
            if CS1E_ON and not gen and _covering(tac, uid):   # CS1e: A1.4 rode off while A1.5 was chased, A1.5 routed
                continue
            if not gen and CMDH.refuse(tac, st, u, "CS1"):   # CMD5a: the loan book
                continue
            if not gen and _mod("twai_wingpic").cover(tac, st, u):   # REPLY1 fix 15.12.: a rider of a "cover" wing
                continue   # (outnumbered there) is no hunter
            ok, why = SR.hunter_ok(tac, st, u, now)   # SR1: wavering, under half its men, no ammunition, recovers
            if not ok:
                gen_txt = ("; general %s stays (%s)" % (uid, why)) if gen else gen_txt
                _say(tac, m, uid, ("sr1", why), "SR1: %s is no CS1 hunter (%s)" % (uid, why))
                continue
            if CS1B_ON and now - m.setdefault("brk", {}).get(uid, -INF) <= CS1B_BRK_S:
                _say(tac, m, uid, ("brk",), "CS1b: %s skipped (CH1 broke it off within %d s)" % (uid, CS1B_BRK_S))
                continue
            e = _target(ctx, m, u, _prey_for(ctx, m, u, prey))
            if gen:
                pt = _p(e) if e is not None else ahead_point(ctx, m, u, left_ids, k)[0]
                ok, why = _gen_may_ride(ctx, m, u, g, pt, e["id"] if e is not None else None)
                if not ok:
                    if m.get("gen") != "ended":
                        m["gen"] = None
                    gen_txt = "; general %s stays (%s)" % (uid, why)
                    _say(tac, m, uid, ("stay", why), "CS1: general %s does not ride (%s)" % (uid, why))
                    if CS1C_ON and r0 >= CS1_SOLO_R:   # CS1c (a): without him 2.0 holds: he covers, the others hunt
                        gen_txt, new = "; general %s covers (%s)" % (uid, why), _cover(ctx, m, u, g)
                        _say(tac, m, "_c", ("solo", why), "CS1c: general %s refused (%s): without him %s, the riders "
                                                          "hunt, he covers" % (uid, why, CH._r(r0)))
                        if new is not None:
                            LK.put(groups, uid, new, at)
                            LK.note(tac, uid, "CS1: %s" % new["name"][len(PREFIX):])
                    continue
                m["gen"] = "ride"
                rides = True if rides is False else rides
            if e is not None:
                new = _hunt(tac, st, u, e)
                if CS1B_ON:
                    pend.append((u, g, e, new))
                    continue
                _say_hunt(tac, m, u, e, new)
            else:
                if CS1B_ON:
                    m.setdefault("hunt", {}).pop(uid, None)
                kp = CS2.keep(ctx, u, g) if CS2.CS2_ON and not gen else None   # CS2: a charge on soft foot stays
                if kp is not None:
                    if kp is not CS2.F5_YIELD and not CS2.attacks(g, kp["id"]):   # FX2: F5 keeps its group
                        new = _mod("twai_arbiter").tag(dict(_hunt(tac, st, u, kp), name=PREFIX + "keep " + uid), "CS2")   # FX3
                        LK.put(groups, uid, new, at)
                        LK.note(tac, uid, "CS1: keep " + kp["id"])
                    continue
                if old is not None:   # CPP1: nobody rides ahead on an old last seen spot (key out of CMD8's keys)
                    CPP.skip_old(tac, m, uid, old, now)
                    continue
                pt, why = ahead_point(ctx, m, u, left_ids, k)
                if CS1B_ON:
                    pt = _keep_ahead(ctx, m, uid, pt)   # CS1b (d): the ride-ahead point stays put
                k += 1
                face = (pt[0] + ctx.fwd[0] * 100.0, pt[1] + ctx.fwd[1] * 100.0)
                new = _move(PREFIX + "ahead " + uid, u, pt, face)
                _say(tac, m, uid, ("ahead", why, round(pt[0] / 20.0), round(pt[1] / 20.0)),
                     "CS1: %s rides ahead to (%d, %d) (%s; %s)" % (
                         uid, round(pt[0]), round(pt[1]),
                         ("enemy riders under spear cover: %s" % ", ".join(covered)) if covered
                         else "no enemy rider in sight", why))
            hunters.append(uid)
        if new is not None:
            LK.put(groups, uid, new, at)
            LK.note(tac, uid, "CS1: %s" % new["name"][len(PREFIX):])
    if rides is False:
        _say(tac, m, "_b", ("nob",), "CS1b: mode B without the general riding%s: no CS1 groups" % (
            (" (%s" % gen_txt.split("(", 1)[1]) if "(" in gen_txt else ""))
    for u, g, e, new in _matchup(ctx, m, pend):
        hunters.append(u["id"])
        _say_hunt(tac, m, u, e, new)
        LK.put(groups, u["id"], new, next((i for i, x in enumerate(groups) if x is g), None))
        LK.note(tac, u["id"], "CS1: %s" % new["name"][len(PREFIX):])
    if started:
        tac.log("CS1: sweep on (%s): %s hunt%s" % (_txt(mode, r0, r1), ", ".join(sorted(hunters)) or "no rider",
                                                     gen_txt))


def _covering(tac, uid):
    """CS1e: True when uid is the running MC1 cover of a missile rider that is alive. Any error: False."""
    try:
        return uid in _mod("twai_mcavcover").covers(tac).values()
    except Exception:  # noqa: BLE001
        return False


def _outranked(g):
    """CS1d: True when g belongs to an emergency writer (twai_arbiter.owner_of; SU1 relief prio 90 over CS1's 60).
    Any error: False (CS1c as before)."""
    try:
        name = str((g or {}).get("name") or "")
        return bool(name) and _mod("twai_arbiter").owner_of(name)[1] == "emergency"
    except Exception:  # noqa: BLE001
        return False


def _say_hunt(tac, m, u, e, new):
    uid = u["id"]
    _say(tac, m, uid, ("hunt", e["id"], "keep_range_m" in new), "CS1: %s %s %s (%d m)%s" % (
        uid, "skirmishes" if "keep_range_m" in new else "hunts", e["id"], round(_d(_p(u), _p(e))),
        (", keeps %d m" % new["keep_range_m"]) if "keep_range_m" in new else ", charge"))


# ---------------------------------------------------------------- CS1b helpers
def _b_left(tac, st, m, ens, left_ids, now):
    """CS1b (f): only dead or routed enemy riders end the sweep at once; bound or hidden ones: CS1B_WAIT_S."""
    if left_ids:
        m["gone"] = None
        return True
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    alive = [e["id"] for e in ens] + [k for k in m["seen"] if k not in by]   # bound, hidden or out of the state
    if not alive or m["mode"] is None:
        m["gone"] = None
        return False
    if m.get("gone") is None:
        m["gone"] = now
    if now - m["gone"] < CS1B_WAIT_S:
        _say(tac, m, "_f", ("wait", m["gone"]), "CS1b: no free enemy rider (%s bound or hidden): the sweep waits "
                                                "%d s" % (", ".join(sorted(alive)), CS1B_WAIT_S))
        return True
    _say(tac, m, "_f", ("over", m["gone"]), "CS1b: no free enemy rider for %d s" % CS1B_WAIT_S)
    m["gone"] = None
    return False


def _b_brk(tac, m, now):
    """CS1b (e): remembers riders CH1 breaks off (tac._ch1 state "brk"; CH1 runs after CS1 in the step)."""
    try:
        for uid, rec in ((tac.__dict__.get("_ch1") or {}).get("u") or {}).items():
            if (rec or {}).get("st") == "brk":
                m.setdefault("brk", {})[uid] = now
    except Exception:  # noqa
        pass


def _prey_for(ctx, m, u, prey):
    """Prey of hunter u: SR1 no hunt path through the spear ring; CS1b (c) a hunt keeps its target CS1B_HUNT_S."""
    out = prey
    sp = getattr(ctx, "sr1_sp", None)
    if SR.SR1_ON and sp:
        out = [e for e in prey if SR.path_spear(ctx.tac, ctx.st, _p(u), _p(e), sp) is None]
    if CS1B_ON:
        h = m.setdefault("hunt", {}).get(u["id"])
        if h is not None and ctx.now - h[1] < CS1B_HUNT_S:
            keep = [e for e in prey if e["id"] == h[0]]
            if keep:
                return keep
    return out


def _keep_ahead(ctx, m, uid, pt):
    """CS1b (d): the old ride-ahead point while the new one lies within CS1B_AHEAD_KEEP_M and CS1B_AHEAD_KEEP_S has
    not passed (and the old one keeps the gap to enemy foot)."""
    a = m.setdefault("ahd", {})
    old = a.get(uid)
    if old is not None and _d(old[0], pt) <= CS1B_AHEAD_KEEP_M and ctx.now - old[1] < CS1B_AHEAD_KEEP_S:
        gap = SR.foot_gap(CS1_FOOT_M)
        if not any(_d(_p(e), old[0]) < gap for e in ctx.fight if LK.foot(ctx.tac, e))                 and CX.keep_ok(ctx, m, old[0]):   # CX1: no old point in his riders' or spears' reach
            return old[0]
    a[uid] = (pt, ctx.now)
    return pt


def _loses(tac, u, e):
    try:
        return _mod("twai_startplan").verdict(tac, u, e)[0] in ("loses", "never")
    except Exception:  # noqa
        return False


def _matchup(ctx, m, pend):
    """CS1b (b): a hunter whose matchup against its target is "loses" (twai_startplan.verdict, the briefing table)
    hunts only with at least one more hunter on that target, all together worth CS1B_PAIR_R targets. The general and
    skirmishers with ammunition are not checked (GN1 / GN2 and SV1 own them); a hunt younger than CS1B_HUNT_S goes on."""
    tac, now = ctx.tac, ctx.now
    hm = m.setdefault("hunt", {})
    by_t = {}
    for p in pend:
        by_t.setdefault(p[2]["id"], []).append(p)
    out = []
    for eid, ps in by_t.items():
        e = ps[0][2]
        pair = ctx.value([p[0] for p in ps], [e]) if len(ps) >= 2 else 0.0
        for p in ps:
            u = p[0]
            h = hm.get(u["id"])
            young = h is not None and h[0] == eid and now - h[1] < CS1B_HUNT_S
            if young or CH._general(tac, u) or _skirm(tac, u) or not _loses(tac, u, e) or pair >= CS1B_PAIR_R:
                if h is None or h[0] != eid:
                    hm[u["id"]] = (eid, now)
                out.append(p)
                continue
            hm.pop(u["id"], None)
            _say(tac, m, u["id"], ("lose", eid), "CS1b: %s does not hunt %s (matchup loses; %s)" % (
                u["id"], eid, ("hunters together %s < %.1f" % (CH._r(pair), CS1B_PAIR_R)) if len(ps) >= 2
                else "alone"))
    return out


def _cover(ctx, m, u, g):
    """Mode A: the general keeps a general, guard or escape job (None); from any other group he covers behind the
    centre of the own foot and strikes an enemy rider within CS1_GEN_STRIKE_M of him."""
    if CPP.cs1_leaves_gen(ctx.tac, m, u["id"], ctx.now):   # CPP1: no cover move while his GEN3 strike runs
        return None
    name = str((g or {}).get("name") or "")
    if (g and not name.startswith(PREFIX) and (name.startswith(GEN_KEEP) or _claude(g)
                                               or CH.exempt(ctx.tac, ctx.st, u, g, ctx.now))) \
            or CH._touch(u, ctx.fight):
        return None
    near = [f for f in ctx.free if _d(_p(f), _p(u)) <= CS1_GEN_STRIKE_M]
    if near:
        e = min(near, key=lambda f: (_d(_p(f), _p(u)), f["id"]))
        _say(ctx.tac, m, u["id"], ("strike", e["id"]), "CS1: general %s strikes %s (%d m, within %d m)" % (
            u["id"], e["id"], round(_d(_p(u), _p(e))), CS1_GEN_STRIKE_M))
        return {"name": PREFIX + "cover " + u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                "run": True, "on_target_lost": "halt"}
    c = _centre(ctx)
    to = (c[0] - ctx.fwd[0] * CH.CH1_WAIT_M, c[1] - ctx.fwd[1] * CH.CH1_WAIT_M)
    to = (GH.point(ctx.tac, ctx.st, u) if GH.GE4_MULTI_ON else None) or to   # GE4 fix 14.12.: behind his own group
    _say(ctx.tac, m, u["id"], ("cover",), "CS1: general %s covers %d m behind the line centre" % (
        u["id"], CH.CH1_WAIT_M))
    return _move(PREFIX + "cover " + u["id"], u, to, (to[0] + ctx.fwd[0] * 100.0, to[1] + ctx.fwd[1] * 100.0))
