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
import twai_cs1commit as CMT   # CS1 fix 15.12.: the rider melee commitment (CS1_COMMIT_ON)
import twai_cswide as CSWD   # CS1 fix 15.12.: the wide approach, slots round his rider pack (CS1_SPREAD_ON)
import twai_ridehold as CPP   # CPP1: CS1 proof for ARB7b, no ride ahead on an old spot, wing hysteresis, GEN3 guard
import twai_cspack as CSPK   # CS1 fix 15.12. e: the rider pack (gather, charge, withdraw)
import twai_cspair as CSPR   # CS1 fix 15.12. e: one opponent each at the first charge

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
CS1_COMMIT_ON = True         # CS1 fix 15.12. (game test 20261215_012707 B4): static end test, riders stay in a rider melee
#                              together (twai_cs1commit); False = CS1 as before
KU_CS1_ON = True             # KU1 fix 15.12.: the sweep bars (rider_rider, general with him), its off bar and its start latch come
#                              from twai_judge (goal, kind) instead of CS1_SOLO_R / CS1_WITH_GEN_R; False = the constants
CS1_WRAP_ON = True           # CS1 fix 15.12. (game test 20261215_193043): a joiner of a rider melee whose target is bound by own riders
#                              rides round to its rear (attack_from rear, the foot way: flank_point, OS1, PA1); False = head-on
CS1_BOUND_REAR_ON = True      # CS1 fix k (owner 16.12.): a rider (not his general) bound by own spears is hit from the rear by the sweep; False = head-on as before
CS1_SPREAD_ON = True         # CS1 fix 15.12. (owner, game test 20261215_193043 19:38:52): the riders ride WIDE at his rider pack, each its own
#                              slot (front line, with more riders than his also both flanks and the rear), then charge together
#                              (twai_cswide); the CS1 offer carries the sweep ratio into the ARB5 value (pack); False = one clump
CS1_SIEGE_WIDE_ON = True     # CS1 fix 15.12. (owner: "in cities also OUTSIDE the city"): in a siege (attack or defence) several riders with an attack
#                              group on a pack on open ground outside the walls ride wide (siege_wide, hook in the two siege finishers
#                              of Tactician); nothing inside the walls or on the street net; False = the siege orders exactly as before
CS1_GEN_BLOW_ON = True       # CS1 fix 15.12. (same test): a held rider melee re-checks mode B (the general rides) with the KU1 general
#                              bar, and in mode A the general covers behind the melee, not at his GE4 slot; False = as before
CS1_GEN_LOG_S = 10           # the "ratios with general" log line under a held melee at most this often (s)
CS1_GEN_BEHIND_M = 50.0      # chosen: the general covers this far behind the centre of the held melee (strike reach 80 m)
CS1_GEN_SAFE_M = CS1_GEN_STRIKE_M   # chosen: ... never with a free enemy rider (in no melee with own riders) this close to that point
CS1_PACK_ON = True           # CS1 fix 15.12. e (owner, game test 20261215_221429): the riders gather at one point out of his reach, count only who is
#                              there (local ratio, KU1 bars), decide gather / charge / withdraw for the WHOLE pack, meet his charge
#                              (twai_cspack); False = today's sweep (each rider alone, the army ratio decides)
CS1_PAIR_ON = True           # CS1 fix 15.12. e: at the first charge every rider its own opponent, one line, at most one crossing, a spare
#                              rider rides round (twai_cspair); False = nearest first as before
CS1_PARTS_ON = True       # GT-ATT-1812b (owner 18.12.: "own rider groups until united"): one pack per army part while a late
#                           part has not joined (twai_gather.rider_parts); False = one pack of all riders as before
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


def bars(tac):
    """(bar without the general, bar with him): CS1_SOLO_R, CS1_WITH_GEN_R, or (KU1 fix 15.12., KU_CS1_ON, twai_judge live)
    T of the goal for a rider fight (rider_rider) and for the general riding with them (general)."""
    KU = __import__("twai_judge")
    return (KU.bar(tac, "rider_rider", old=CS1_SOLO_R, on=KU_CS1_ON), KU.bar(tac, "general", old=CS1_WITH_GEN_R, on=KU_CS1_ON))


def want(r0, r1, a_r=None, b_r=None):
    """Mode by the owner rule: "A" (without the general >= 2.0), "B" (with him >= 2.5) or None. The bars: CS1_SOLO_R,
    CS1_WITH_GEN_R, or the KU1 bars (bars) given by the caller."""
    if r0 >= (CS1_SOLO_R if a_r is None else a_r):
        return "A"
    if r1 >= (CS1_WITH_GEN_R if b_r is None else b_r):
        return "B"
    return None


def _ku1(tac, st, ctx, mode, r0, r1):
    """W2.1 KU1 shadow: one representative pair (first own non-general rider, nearest free enemy rider) with the ratio
    the sweep decided on (mode B: with the general, else without him) and its answer (sweep on). Shadow: changes
    nothing. KU1 fix 15.12.: live, it counts the answer the sweep used (bars) beside the old start rule."""
    try:
        KU = __import__("twai_judge")
        if KU.KU1_MODE == "off":
            return
        us = [u for u in ctx.own if CH.rider(tac, u) and not CH._general(tac, u)]
        if not us or not ctx.free:
            return
        u = us[0]
        e = min(ctx.free, key=lambda f: _d(_p(f), _p(u)))
        b = mode == "B"
        old = mode is not None if not KU.is_live(KU_CS1_ON) else want(r0, r1) is not None
        KU.record(tac, st, "CS1", u, e, KU.kind_of(tac, st, u, e, False, ctx.own), r1 if b else r0, mode is not None, old,
                  CS1_WITH_GEN_R if b else CS1_SOLO_R, on=KU_CS1_ON)
    except Exception as ex:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", ex)


def _txt(mode, r0, r1):
    return ("mode A, without general %s" % CH._r(r0)) if mode == "A" else ("mode B, with general %s" % CH._r(r1))


# ---------------------------------------------------------------- the sweep state
def _stat(m, mode, r0, r1, e0, e1):
    """CS1 fix 15.12.: the ratios of this tick for the log lines (full, static, local rider melee ratio)."""
    a = mode != "B"
    loc = m.get("loc")
    m["stat"] = "full %s, static %s, local %s" % (CH._r(r0 if a else r1), CH._r(e0 if a else e1),
                                                  "none" if loc is None else CH._r(loc))


def _state(tac, st, m, now, free, left, hold=False, blow=None, pack=False):
    """Update m["mode"] with hysteresis. Returns (mode, r0, r1, started) where started is True on a change to on.
    CS1 fix 15.12. (CS1_COMMIT_ON): a running sweep ends on the STATIC ratios (e0, e1: no ground or height factor, no
    own break discount) and never while a rider melee is held (hold); the start keeps the full ratios.
    CS1 fix 15.12. (CS1_GEN_BLOW_ON): under a held melee in mode A the ratio WITH the general is re-judged every
    KU1_REJUDGE_S against the KU1 general bar; over it and blow() (the general may ride, GN2 and escort) true: mode B."""
    r0, r1 = CH.army_ratio_without_general(tac, st), CH.army_ratio(tac, st)
    mode, age = m["mode"], now - m["t0"]
    KU = __import__("twai_judge")
    live = KU.is_live(KU_CS1_ON)   # KU1 fix 15.12.: KU1's bars, off bar T - KU1_HYST, state lock CS1_MIN_S stays
    a_r, b_r = bars(tac)
    min_s = CS1_MIN_S   # the 15 s state lock stays (owner: anti-oscillation); the ratio is judged every tick, only the flip waits
    if mode is not None:
        e0, e1 = r0, r1
        if CS1_COMMIT_ON and left:
            e0, e1 = CH.army_ratio_static(tac, st, True), CH.army_ratio_static(tac, st)
            _stat(m, mode, r0, r1, e0, e1)
        m["gr"] = (e0, e1, a_r, b_r)
        if not left:
            _off(tac, m, now, "no enemy riders left")
            return None, r0, r1, False
        thr = a_r if mode == "A" else b_r
        v = e0 if mode == "A" else e1
        if v >= thr:
            m["under"] = None
        elif m["under"] is None:
            m["under"] = now
        lost = v < thr - KU.KU1_HYST if live else (
            v < CS1_OFF_F * thr or (m["under"] is not None and now - m["under"] >= CS1_UNDER_S))
        if CS1_GEN_BLOW_ON and hold and mode == "A" and blow is not None and e1 >= b_r \
                and now - m.get("blow_t", -INF) >= __import__("twai_judge").KU1_REJUDGE_S:
            m["blow_t"] = now   # the general's blow: judged once per KU1 re-judge, over the lock of the sweep state
            if blow():
                m["blow"] = True
                tac.log("CS1: general blow: the held rider melee goes to mode B (with general %s over the KU1 general bar %s)"
                        % (CH._r(e1), CH._r(b_r)))
                return _on(m, now, "B", True), r0, r1, True
        if age < min_s:
            return mode, r0, r1, False
        if mode == "B" and e0 >= a_r and not (hold and m.get("blow")):
            return _on(m, now, "A"), r0, r1, True
        if lost and (hold or pack):
            return mode, r0, r1, False   # CS1 fix: a held rider melee keeps the sweep (e: so does a latched pack charge)
        if lost:
            w = want(e0, e1, a_r, b_r)
            if w is not None and w != mode:
                return _on(m, now, w), r0, r1, True
            _off(tac, m, now, "superiority lost: %s" % (
                ("without general %s" % CH._r(e0)) if mode == "A" else ("with general %s" % CH._r(e1))))
            return None, r0, r1, False
        return mode, r0, r1, False
    w = want(r0, r1, a_r, b_r)
    if w is not None and free and age >= min_s:
        if CS1_COMMIT_ON:
            _stat(m, w, r0, r1, CH.army_ratio_static(tac, st, True), CH.army_ratio_static(tac, st))
        return _on(m, now, w), r0, r1, True
    return None, r0, r1, False


def _on(m, now, mode, blow=False):
    m.update(mode=mode, t0=now, under=None, gen=None, blow=blow, wide=None)
    m["u"] = {}
    return mode


def _off(tac, m, now, why):
    if m["mode"] is not None:
        try:
            tac.log("CS1: sweep off (%s)" % why)
            if CS1_COMMIT_ON and m.get("stat"):
                tac.log("CS1: ratios at the stop (%s)" % m["stat"])
        except Exception:  # noqa
            pass
    m.update(mode=None, t0=now, under=None, gen=None, commit=None, loc=None, wide=None, pk=None, pair=None, pkids=None)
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
        pm = _mod("twai_gather").rider_parts(tac, st) if CS1_PARTS_ON else None
        if pm:
            _parts_apply(tac, st, groups, m, now, foes, pm)   # GT-ATT-1812b: one rider pack per army part
        else:
            m.pop("parts", None)
            _apply(tac, st, groups, m, now, foes)
        if CS1_SPREAD_ON:
            _foot_wide(tac, st, groups, m, now)   # CS1 fix 15.12.: several riders on a foot or missile pack: wide, all sides
        CPP.cs1_wrote(tac, groups, now)   # CPP1: the units CS1 drives this tick (ARB7b proof)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CS1", e)


def mems(tac):
    """GT-ATT-1812b: the CS1 memories of this battle: the main pack (tac._cs1) and one per late part not yet joined."""
    m = tac.__dict__.get("_cs1")
    if not isinstance(m, dict):
        return []
    return [m] + [x for _k, x in sorted((m.get("parts") or {}).items())]


def _parts_apply(tac, st, groups, m, now, foes, pm):
    """GT-ATT-1812b (owner 18.12.): one CS1 pass per army part (twai_gather.rider_parts: "main" and each late part that
    has not joined), each with its own memory (tac._cs1 for the main army, tac._cs1["parts"][key] for a late part), its
    own units only (its foot is its cover and home) and only the enemy riders nearer to its centre than to any other
    part's centre: no rider is sent across to the other part's riders. The state stays whole (per tick caches of other
    modules stay right): the part is a view on CS1's context (_view). A late part with no enemy rider on its side runs
    no pack (its riders wait beside their part: twai_gather.part_hammers). A REAR1 rear or flank strike keeps its riders
    (REAR1 writes their groups first). A joined part's memory is dropped: its riders are in the main pack again."""
    own = {u["id"]: u for u in tac.own(st)}
    cen = {}
    for k, ids in pm.items():
        us = [own[x] for x in ids if x in own]
        if us:
            cen[k] = (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))
    near = {}
    for e in st.get("units") or ():
        if e.get("side") != "A" and CH.rider(tac, e) and cen:
            near[e["id"]] = min(cen, key=lambda k: (_d(_p(e), cen[k]), k))
    parts = m.setdefault("parts", {})
    for k in [k for k in parts if k not in pm]:
        del parts[k]
    said = m.setdefault("psaid", None)
    txt = "; ".join("%s: %s" % ("main" if k == "main" else "part " + k[5:], ", ".join(sorted(
        x for x in pm[k] if x in own and CH.rider(tac, own[x])))) for k in sorted(pm, key=lambda k: (k != "main", k)))
    if txt != said:
        m["psaid"] = txt
        tac.log("CS1: one rider pack per army part until it joined (GT-ATT-1812b): " + txt)
    for k in sorted(pm, key=lambda k: (k != "main", k)):
        ids = pm[k]
        if k == "main":   # the main pack: every enemy rider but those on a late part's side (ghosts too)
            other = {e for e, v in near.items() if v != "main"}
            ok = (lambda eid, o=other: eid not in o)
        else:   # a late part's pack: only the enemy riders on its side
            mine = {e for e, v in near.items() if v == k}
            ok = (lambda eid, o=mine: eid in o)
        fo = None if foes is None else [e for e in foes if not CH.rider(tac, e) or ok(e["id"])]
        if k == "main":
            mm = m
        elif not any(v == k for v in near.values()):
            parts.pop(k, None)   # no enemy rider on this part's side: no pack, its riders keep their part's hammer wait
            continue
        else:
            mm = parts.get(k)
            if mm is None or (mm.get("tick") is not None and now < mm["tick"]):
                mm = parts[k] = {"mode": None, "t0": -1e9, "under": None, "seen": {}, "u": {}, "tick": None, "gen": None}
        _apply(tac, st, groups, mm, now, fo, (set(ids), ok))
        if k != "main":
            mm["tick"] = now


def _view(ctx, view):
    """GT-ATT-1812b: CS1's context for one army part: its own units only, the enemy riders ok(id) admits."""
    mine, ok = view
    ctx.own = [u for u in ctx.own if u["id"] in mine]
    ctx.own_nc = [u for u in ctx.own_nc if u["id"] in mine]
    ctx.riders = [u for u in ctx.riders if u["id"] in mine]
    ctx.eles = [u for u in ctx.eles if u["id"] in mine]
    ctx.free = [e for e in ctx.free if ok(e["id"])]
    ctx.part_ok = ok


def _apply(tac, st, groups, m, now, foes=None, view=None):
    ctx = CH.Ctx(tac, st)
    if view is not None:
        _view(ctx, view)
    if CS2.CS2_ON:
        CS2.track(ctx, groups)   # CS2: who charges or touches soft foot (before the contact skips below)
    if SR.SR1_ON:
        SR.track(tac, st, now)   # SR1: Claude's pull-back directives (recover lock)
        ctx.sr1_sp = SR.free_spears(tac, st)
    ens = [u for u in VI.units(tac, st) if u.get("side") == "E" and u.get("kind") != "ship"
           and (u.get("men") or 0) > 0 and not u.get("routing") and CH.rider(tac, u) and CH._share_ok(tac, u)]
    ens += _mod("twai_fullarmy").hidden_riders(tac, st, (0.0, 0.0), lambda e: CH.rider(tac, e) and CH._share_ok(
        tac, e), ens)   # ARMY1: his never seen riders are left too (ids only, no position)
    if view is not None:
        ens = [e for e in ens if view[1](e["id"])]   # GT-ATT-1812b: the enemy riders of this army part
    for e in ctx.free:
        m["seen"][e["id"]] = (float(e["x"]), float(e["z"]), now)
    unseen = [e for e in ens if e.get("visible") is False]
    left_ids = {e["id"] for e in ctx.free} | {e["id"] for e in unseen}
    bound = [e for e in ctx.fight if CH.rider(tac, e) and CH._share_ok(tac, e) and ctx.bound(e)
             and (view is None or view[1](e["id"]))] if CS1C_ON else []
    left_ids |= {e["id"] for e in bound}   # CS1c (b): riders bound with own foot are targets, the sweep goes on
    left = _b_left(tac, st, m, ens, left_ids, now) if CS1B_ON else bool(left_ids)
    if CS1B_ON:
        _b_brk(tac, m, now)
    cm = None
    if CS1_COMMIT_ON and m["mode"] is not None:   # CS1 fix 15.12.: the rider melee commitment (twai_cs1commit)
        try:
            cm = CMT.plan(ctx, m, foes, CS1_PACK_ON and CSPK.live(m, now))
            m["loc"] = cm["local"]
        except Exception as e:  # noqa: BLE001   (an error: no commitment, the sweep goes on as before)
            cm = None
            LK.err(tac, "CS1", e)
    held = bool(cm and cm["state"] == "hold")
    mode, r0, r1, started = _state(tac, st, m, now, bool(ctx.free), left, held,
                                   (lambda: _blow_ok(ctx, m, cm, groups)) if CS1_GEN_BLOW_ON else None,
                                   CS1_PACK_ON and CSPK.live(m, now))
    if CS1_COMMIT_ON:
        try:
            mode = _commit_end(tac, ctx, m, groups, now, cm, mode)   # the end of a commitment (sweep off, out rides)
        except Exception as e:  # noqa: BLE001
            LK.err(tac, "CS1", e)
    _ku1(tac, st, ctx, mode, r0, r1)   # W2.1: KU1 shadow, log only
    if mode is None:
        return
    join = cm["join"] if held else {}
    if CS1_GEN_BLOW_ON and held:
        _gen_log(tac, m, mode, now)
    wr = m.setdefault("wrap", {})
    for k in [k for k in wr if k not in join]:
        del wr[k]   # CS1 fix 15.12. (wrap): a wrap lasts as long as its join
    cyc, joined, cycled = set(cm["cyc"]) if cm is not None else set(), [], []
    if CS1B_ON:
        ctx.cs1_cov = m.setdefault("cov", set())
    cand = ctx.free + bound   # CS1c (b): bound enemy riders are prey too (to help kill them)
    prey = [e for e in cand if _covered(ctx, e) is None]
    covered = [e["id"] for e in cand if e not in prey]
    if CS1B_ON:
        m["cov"] = set(covered)
    old = CPP.stale(tac, m, cand, left_ids, now)   # CPP1: no rider in sight, last seen spot too old (None: off)
    hunters, gen_txt, k = [], "", 0
    wp = None
    melee_now = held or bool(cm is not None and cm["engaged"])
    pk = pa = None
    if CS1_PACK_ON and (not melee_now or CSPK.live(m, now)):   # CS1 fix 15.12. e: ONE pack decision for the riders of open ground (a latched charge goes on)
        try:
            pk = _pack(ctx, m, groups, {} if CSPK.live(m, now) else join, mode, left_ids, now)   # a latched charge: its riders keep their pairs, the join of the melee leads only riders in their own clash
        except Exception as e:  # noqa: BLE001
            pk = None
            LK.err(tac, "CS1", e)
    plive = isinstance(m.get("pair"), dict) and now - m["pair"].get("t", -99) <= CSPR.PAIR_STALE_S   # a latched first charge still runs
    if CS1_PAIR_ON and (pk is None or pk["dec"] == "charge") and (not melee_now or pk is not None or plive):
        try:
            pa = _pair(ctx, m, groups, {} if plive else join, prey, pk, now, plive)
        except Exception as e:  # noqa: BLE001
            pa = None
            LK.err(tac, "CS1", e)
    if pk is not None and pk["dec"] == "charge":
        m["pkids"] = set(m.get("pkids") or ()) | set(pk["ids"])   # the riders of a pack charge: their first clash is theirs (_clash)
    if pa is None:
        m["pair"] = None
        m["pkids"] = set()
    if CS1_SPREAD_ON:
        m["pack_r"] = r1 if mode == "B" else r0   # the sweep's own superiority ratio goes into the ARB5 value of its offers
        try:
            melee = melee_now or pk is not None   # a rider melee runs: the late riders wrap round (WRAP), no wide; e: with a pack the gather line is the formation (the wide slots opposed one rider of his alone, 8 round 1)
            wp = None if melee else CSWD.plan(ctx, m, [u for u in ctx.riders if not CH._general(tac, u) and not u.get("routing")
                                                       and CSWD.shock(tac, u) and u["id"] not in join
                                                       and not CH._touch(u, ctx.fight)],
                                              [e for e in prey if not CSWD.held(ctx, e)], now)   # bound targets: ride in at once
            if wp is not None:
                _say(tac, m, "_wide", (tuple(sorted(wp["side"].items())),), "CS1: " + CSWD.text(wp))
        except Exception as e:  # noqa: BLE001
            wp = None
            LK.err(tac, "CS1", e)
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
            if not (pk is not None and uid in pk["ids"]) and not (CS1C_ON and r0 >= bars(tac)[0]) \
                    and not (CS1_GEN_BLOW_ON and held):
                break   # CS1b (a): mode B only while the general really rides (CS1 fix: a held melee goes on without him)
            rides = "solo"   # CS1c (a): the general does not ride, without him 2.0 holds: the riders hunt alone
        g = next((x for x in groups if uid in (x.get("units") or ())), None) or {}
        at = next((i for i, x in enumerate(groups) if x is g), None)
        if pk is not None and not gen and uid in pk["ids"]:   # CS1 fix 15.12. e: a pack member has the pack's order every tick
            new = _pk_order(tac, st, ctx, m, u, pk, pa, prey)
            if new is not None:
                hunters.append(uid)
                LK.put(groups, uid, new, at)
                LK.note(tac, uid, "CS1: %s" % new["name"][len(PREFIX):])
            continue
        if gen and (mode == "A" or (pk is not None and pk["dec"] != "charge")):
            gen_txt = "; general %s covers" % uid
            new = _cover(ctx, m, u, g, cm)
            if pk is not None:   # e: the general goes behind the gather point (GN2 radius), not to his slot
                new = _pk_gen(ctx, m, u, new, pk)
                rides = "solo" if rides is False else rides
        else:
            if _claude(g):
                continue
            if CH._touch(u, ctx.fight):
                new = _clash(tac, st, ctx, u, pa, m) if not gen else None   # e: a paired rider in its first clash fights on (no DD1 delay, no wait)
                if new is not None:
                    hunters.append(uid)
                    LK.put(groups, uid, new, at)
                    LK.note(tac, uid, "CS1: %s" % new["name"][len(PREFIX):])
                continue
            if not gen and g and CH.exempt(tac, st, u, g, now) and not str(g.get("name") or "").startswith(PREFIX):
                continue
            if CS1D_ON and not gen and _outranked(g):   # CS1d: an SU1 relief outranks the sweep
                continue
            if CS1E_ON and not gen and _covering(tac, uid):   # CS1e: A1.4 rode off while A1.5 was chased, A1.5 routed
                continue
            if not gen and CMDH.refuse(tac, st, u, "CS1"):   # CMD5a: the loan book
                continue
            if not gen and uid not in join and _mod("twai_wingpic").cover(tac, st, u):   # REPLY1 fix 15.12.: a rider of
                continue   # a "cover" wing (outnumbered there) is no hunter (CS1 fix: a joiner of a held melee is one)
            ok, why = SR.hunter_ok(tac, st, u, now)   # SR1: wavering, under half its men, no ammunition, recovers
            if not ok:
                gen_txt = ("; general %s stays (%s)" % (uid, why)) if gen else gen_txt
                _say(tac, m, uid, ("sr1", why), "SR1: %s is no CS1 hunter (%s)" % (uid, why))
                continue
            if CS1B_ON and now - m.setdefault("brk", {}).get(uid, -INF) <= CS1B_BRK_S:
                _say(tac, m, uid, ("brk",), "CS1b: %s skipped (CH1 broke it off within %d s)" % (uid, CS1B_BRK_S))
                continue
            if uid in join and ctx.by.get(join[uid]) is not None and not ctx.by[join[uid]].get("routing"):
                e = ctx.by[join[uid]]   # CS1 fix 15.12.: joins the rider melee, charges in (the cycle: a keep range hunt)
                if pa is not None and uid in (m.get("pkids") or ()) and pa["assign"].get(uid) in _lane(ctx, u, prey):
                    e = ctx.by[pa["assign"][uid]]   # e: a paired rider joins on its own opponent
                if CS1_WRAP_ON and uid not in cyc:
                    e = _wrap_target(m, uid, e, cm, ctx)   # a wrap keeps its target (no flip, the "around" leg is finished)
                new = _hunt(tac, st, u, e)
                if uid not in cyc:
                    new.pop("keep_range_m", None)
                    if CS1_WRAP_ON:
                        _wrap(tac, m, u, e, new, cm)
                (cycled if uid in cyc else joined).append(uid)
                _say_hunt(tac, m, u, e, new)
                hunters.append(uid)
                LK.put(groups, uid, new, at)
                LK.note(tac, uid, "CS1: %s" % new["name"][len(PREFIX):])
                continue
            if wp is not None and uid in wp["slot"] and not gen:   # CS1 fix 15.12.: wide approach, each rider its own slot
                to = wp["way"][uid]
                new = _move(PREFIX + "wide " + uid, u, to, wp["centre"])
                new["run"] = True
                _wide_offer(tac, m, u, new, wp)
                hunters.append(uid)
                LK.put(groups, uid, new, at)
                LK.note(tac, uid, "CS1: wide %s" % wp["side"][uid])
                continue
            e = _target(ctx, m, u, _prey_for(ctx, m, u, prey))
            if pa is not None and uid in pa["assign"] and not gen and pa["assign"][uid] in _lane(ctx, u, prey):
                e = ctx.by[pa["assign"][uid]]   # CS1 fix 15.12. e: the latched pair
            if gen:
                pt = _p(e) if e is not None else ahead_point(ctx, m, u, left_ids, k)[0]
                ok, why = _gen_may_ride(ctx, m, u, g, pt, e["id"] if e is not None else None)
                if not ok:
                    if m.get("gen") != "ended":
                        m["gen"] = None
                    gen_txt = "; general %s stays (%s)" % (uid, why)
                    _say(tac, m, uid, ("stay", why), "CS1: general %s does not ride (%s)" % (uid, why))
                    if m.get("blow"):
                        m["blow"] = False   # CS1 fix 15.12.: the blow ride was refused: back to the cover (mode A at the next re-judge)
                    if CS1C_ON and r0 >= bars(tac)[0] or CS1_GEN_BLOW_ON and held:   # CS1c (a): without him the bar holds
                        gen_txt, new = "; general %s covers (%s)" % (uid, why), _cover(ctx, m, u, g, cm)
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
                _spare_round(u, e, new, pa)
                _bound_rear(ctx, m, u, e, new)   # CS1 fix k: a rider of his bound by own foot is taken from the rear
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
    if cm is not None:
        try:
            _commit_log(tac, m, cm, joined, cycled, now)
        except Exception as e:  # noqa: BLE001
            LK.err(tac, "CS1", e)
    if started:
        tac.log("CS1: sweep on (%s): %s hunt%s" % (_txt(mode, r0, r1), ", ".join(sorted(hunters)) or "no rider",
                                                     gen_txt))
        if CS1_COMMIT_ON and m.get("stat"):
            tac.log("CS1: ratios at the start (%s)" % m["stat"])


# ---------------------------------------------------------------- CS1 fix 15.12. e: the pack and the pairs
def _pack(ctx, m, groups, join, mode, left_ids, now):
    """The pack decision of this tick (twai_cspack.plan) for the riders of open ground, or None (the old sweep rules)."""
    tac = ctx.tac
    ham = []
    us = CSPK.members(ctx, groups, join, now, SR.hunter_ok, ham)
    gens = [g for g in ctx.own if mode == "B" and CH._general(tac, g) and CH.rider(tac, g) and not g.get("routing")]
    ph = m.get("pkham") if isinstance(m.get("pk"), dict) else None   # riders taken off the hammer stay while the pack lives (no flip)
    us += [h for h in ham if ph and h["id"] in ph]
    new = CSPK.needed(ctx, us, gens, [h for h in ham if not ph or h["id"] not in ph], bars(tac)[1 if mode == "B" else 0])
    for h in new:   # owner 16.12.: beating his riders goes before hammering
        tac.log("CS1: %s leaves the hammer, the pack needs it against his riders" % h["id"])
    us += new
    m["pkham"] = set(ph or ()) | {h["id"] for h in new}
    if len(us) < CSPK.PK_MIN_RIDERS:
        m["pk"] = None
        return None
    c = _centre(ctx)
    home = (c[0] - ctx.fwd[0] * CH.CH1_WAIT_M, c[1] - ctx.fwd[1] * CH.CH1_WAIT_M)
    bar = bars(tac)[1 if mode == "B" else 0]
    pk = CSPK.plan(ctx, m, us, gens, bar, home, c if _foot_own(ctx) else None,
                   lambda: ahead_point(ctx, m, us[0], left_ids)[0], now)
    if pk is not None:
        if pk.get("say"):
            tac.log("CS1: " + pk["say"])
        r = pk["r"]
        m["pack_r"] = pk["bar"] if r == INF else max(r, pk["bar"])   # the ARB5 value of a pack job: the bar it had to pass
    return pk


def _pair(ctx, m, groups, join, prey, pk, now, plive=False):
    """The latched pairs of the first charge (twai_cspair): own riders of the pack (or of the sweep) against his riders."""
    tac = ctx.tac
    first = None
    if pk is not None:
        own = [u for u in ctx.own if u["id"] in pk["team"] and u["id"] in pk["ids"]]
        his = list(prey)
        first = [e for e in prey if e["id"] in pk["es"]] or None
    else:
        own = CSPK.members(ctx, groups, join, now, SR.hunter_ok)
        his = list(prey)
    if len(own) < (1 if plive else 2) or not his:
        return None
    a, spare, fresh, info = CSPR.latch(m, now, own, his, lambda u, e: _loses(tac, u, e), first, {u["id"] for u in ctx.own})
    if fresh:
        tac.log("CS1: " + CSPR.text(a, spare, info))
    return {"assign": a, "spare": spare}


def _clash(tac, st, ctx, u, pa, m):
    """A paired rider in contact: an attack on its own opponent when it touches it, else on the nearest enemy it touches (it
    never gets a delay or wait move through its first clash). None for riders without a pair or not of a pack charge."""
    if pa is None or u["id"] not in pa["assign"] or u["id"] not in (m.get("pkids") or ()):
        return None
    touched = [e for e in CH._touch(u, ctx.fight) if not e.get("routing")]
    if not touched:
        return None
    e = next((x for x in touched if x["id"] == pa["assign"][u["id"]]), None) or min(
        touched, key=lambda x: (not CH.rider(tac, x), _d(_p(u), _p(x)), x["id"]))
    new = _hunt(tac, st, u, e)
    if not _skirm(tac, u):
        new.pop("keep_range_m", None)
    return new


def _spare_round(u, e, new, pa):
    """A spare rider (more own than his) rides round to the rear of its target (the CS1 wrap way)."""
    if pa is not None and u["id"] in pa["spare"] and _d(_p(u), _p(e)) > _mod("twai_exec").FLANK_CONTACT:
        new["attack_from"] = "rear"


def _pk_gen(ctx, m, u, new, pk):
    """The covering general rides behind the gather point (inside his GN2 radius: pk gen_pt), else his cover stays."""
    if new is None or new.get("task") != "move" or pk.get("gen_pt") is None or CH._touch(u, ctx.fight):
        return new
    pt = pk["gen_pt"]
    return _move(PREFIX + "cover " + u["id"], u, pt, (pt[0] - pk["f"][0] * 100.0, pt[1] - pk["f"][1] * 100.0))


def _pk_order(tac, st, ctx, m, u, pk, pa, prey):
    """The group of pack member u this tick: gather and withdraw are a slot in the line at G (facing him); charge is an attack
    on its paired target (a late rider: the nearest). No wide approach: the gather line is the formation."""
    uid, dec = u["id"], pk["dec"]
    pr = m.get("pack_r")
    if dec == "charge":
        e = ctx.by.get((pa or {"assign": {}})["assign"].get(uid) or "")
        new = _round(tac, m, ctx, u, e) if e is not None and not e.get("routing") else None
        if new is not None:   # owner 16.12.: round the spears on the way, the opponent stays
            _mod("twai_arb5rider").offer(tac, uid, "CS1", new, "wide", e["id"], None, (), None, None, pr)
            return new
        if e is None or e.get("routing") or e["id"] not in _lane(ctx, u, prey):
            e = _target(ctx, m, u, _prey_for(ctx, m, u, prey))
        if e is not None:
            new = _hunt(tac, st, u, e)
            new.pop("keep_range_m", None)
            _spare_round(u, e, new, pa)
            _mod("twai_arb5rider").offer(tac, uid, "CS1", new, "hunt", e["id"], None, (), None, None, pr)
            _say(tac, m, uid, ("hunt", e["id"], "pack"), "CS1: %s charges %s (%d m, pack)%s" % (
                uid, e["id"], round(_d(_p(u), _p(e))), ", rides round" if new.get("attack_from") == "rear" else ""))
            return new
    to = pk["slot"].get(uid) or pk["g"]
    m["u"][uid] = ("pack", dec)   # CMD8 / CPP1 key of a rider the sweep drives
    new = _move(PREFIX + "pack " + ("gather" if dec != "withdraw" else "withdraw") + " " + uid, u, to,
                (to[0] + pk["face"][0] - pk["g"][0], to[1] + pk["face"][1] - pk["g"][1]))
    if dec == "withdraw":
        new["run"] = True
    _mod("twai_arb5rider").offer(tac, uid, "CS1", new, "wide", pk["tid"], None, (), None, None, pr)
    return new


def _bound_rear(ctx, m, u, e, new):
    """CS1 fix k (owner 16.12., his riders bound by our spears): a free rider of the sweep that hunts an enemy rider already
    bound in melee with own foot rides round to its rear (attack_from "rear", the _wrap way), sticky per target
    (m["fwrap"]) so the executor's phase memory is not reset every tick. Writes into new."""
    fw, uid = m.setdefault("fwrap", {}), u["id"]
    held = CS1_BOUND_REAR_ON and not ctx.tac.is_general(e) and any(LK.spear_type(ctx.tac, o) and not LK.is_pike(ctx.tac, o) for o in CH._touch(e, ctx.own_nc))
    if not held or new.get("attack_from"):
        if not held:
            fw.pop(uid, None)
        return
    if fw.get(uid) == e["id"] or _d(_p(u), _p(e)) > _mod("twai_exec").FLANK_CONTACT:
        fw[uid] = e["id"]
        new["attack_from"] = "rear"
        _say(ctx.tac, m, uid, ("brear", e["id"]), "CS1: %s rides round to the rear of %s (bound by own spears)" % (uid, e["id"]))


def _wrap_target(m, uid, e, cm, ctx):
    """CS1 fix 15.12. (wrap): a joiner that already wraps round keeps its enemy rider while he stays in the melee."""
    k = (m.get("wrap") or {}).get(uid)
    if k is None or k[0] == e["id"]:
        return e
    t = ctx.by.get(k[0])
    inside = {x["id"] for cl in cm["clusters"] for x in cl["enemy"]}
    return t if t is not None and not t.get("routing") and (t.get("men") or 0) > 0 and k[0] in inside else e


def _wrap(tac, m, u, e, new, cm):
    """CS1 fix 15.12. (wrap, game test 20261215_193043): a joiner whose enemy rider is already bound by own riders
    (twai_cs1commit res["wrap"]) and who is farther than the executor's FLANK_CONTACT gets attack_from "rear": the foot
    way (flank_point, OS1 side free of own units, PA1 path round own blocks, HS1 house point). Sticky per target
    (m["wrap"]): the executor's phase memory is reset by every change of attack_from. Writes into new."""
    uid, wr = u["id"], m.setdefault("wrap", {})
    old = wr.get(uid)
    if old is not None and old[0] == e["id"]:
        new["attack_from"] = "rear"
        return
    by = cm["wrap"].get(uid) if cm is not None else None
    if by is None or _d(_p(u), _p(e)) <= _mod("twai_exec").FLANK_CONTACT:
        wr.pop(uid, None)
        return
    wr[uid] = (e["id"], tuple(by))
    new["attack_from"] = "rear"
    _say(tac, m, uid, ("wrap", e["id"]), "CS1: %s wraps round to the rear of %s (bound by %s)" % (
        uid, e["id"], ", ".join(by) or "his mates"))


def _blow_ok(ctx, m, cm, groups):
    """CS1 fix 15.12. (general blow): True when a general of ours may ride into the held melee (GN2 limits, escort, his
    general's threat: _gen_may_ride) against the enemy rider of the melee nearest to him. Never raises."""
    try:
        tac = ctx.tac
        GN = _mod("twai_genradius")
        for u in ctx.own:
            if not CH._general(tac, u) or not CH.rider(tac, u) or u.get("routing"):
                continue
            es = [x for cl in cm["clusters"] for x in cl["enemy"] if not x.get("routing")]
            if not es:
                return False
            h = GN.home(tac, ctx.st, u)
            if GN.GN2_ON and h is not None and _d(h, _p(u)) > GN.GN2_RADIUS_M + GN.GN2_SLACK_M:
                _say(tac, m, "_blow" + u["id"], ("far",), "CS1: general %s cannot strike the held melee (he stands far from "
                                                       "his place, GN2 would end the ride at once)" % u["id"])
                continue   # GN2 end_why measures him from his place: a start from there ends in the same tick
            e = min(es, key=lambda x: (_d(_p(x), _p(u)), x["id"]))
            g = next((x for x in groups if u["id"] in (x.get("units") or ())), None) or {}
            ok, why = _gen_may_ride(ctx, m, u, g, _p(e), e["id"])
            if ok:
                return True
            _say(tac, m, "_blow" + u["id"], ("why", why), "CS1: general %s cannot strike the held melee (%s)" % (u["id"], why))
        return False
    except Exception as ex:  # noqa: BLE001
        LK.err(ctx.tac, "CS1", ex)
        return False


def _gen_log(tac, m, mode, now):
    """CS1 fix 15.12.: under a held rider melee the ratio with the general against the KU1 general bar, every CS1_GEN_LOG_S."""
    gr = m.get("gr")
    if gr is None or now - m.get("glog", -INF) < CS1_GEN_LOG_S:
        return
    m["glog"] = now
    tac.log("CS1: ratios with general %s (T general %s), without general %s (T riders %s), mode %s, melee held" % (
        CH._r(gr[1]), CH._r(gr[3]), CH._r(gr[0]), CH._r(gr[2]), mode))


def _behind_melee(ctx, u, cm):
    """CS1 fix 15.12. (general blow): the cover point of a general behind the nearest held melee, CS1_GEN_BEHIND_M on the
    own side of its centre (inside his strike reach CS1_GEN_STRIKE_M of its enemy riders), or None when a free enemy rider
    (no melee with own riders) is within CS1_GEN_SAFE_M of the point."""
    cls = [cl for cl in cm["clusters"] if cl.get("centre") is not None]
    if not cls:
        return None
    cl = min(cls, key=lambda c: _d(_p(u), c["centre"]))
    c = cl["centre"]
    es = cl["enemy"] or []
    back = (-ctx.fwd[0], -ctx.fwd[1])
    if es:
        ec = (sum(float(x["x"]) for x in es) / len(es), sum(float(x["z"]) for x in es) / len(es))
        dx, dz = c[0] - ec[0], c[1] - ec[1]
        n = (dx * dx + dz * dz) ** 0.5
        if n > 1.0:
            back = (dx / n, dz / n)
    pt = (c[0] + back[0] * CS1_GEN_BEHIND_M, c[1] + back[1] * CS1_GEN_BEHIND_M)
    for f in ctx.free:
        if not CH._touch(f, ctx.own) and _d(_p(f), pt) <= CS1_GEN_SAFE_M:
            return None
    return pt


def _commit_log(tac, m, cm, joined, cycled, now):
    """CS1 fix 15.12.: the committed ids of this tick (CH1 and the wing picture read them) and one log line on a change."""
    held = cm["state"] == "hold"
    eng = list(cm["engaged"])
    m["commit"] = {"tick": now, "ids": set(eng) | set(joined) | set(cycled)} if held else None
    key = (cm["state"], tuple(eng), tuple(sorted(joined)), tuple(sorted(cycled)))
    if m.get("cmkey") == key or cm["state"] == "none" and m.get("cmkey") is None:
        return
    m["cmkey"] = key
    _say(tac, m, "_cm", key, "CS1: commit %s (%s)%s: engaged %s; joining %s; cycling %s" % (
        cm["state"], m.get("stat") or "no ratio", ("; " + cm["why"]) if cm["why"] else "", ", ".join(eng) or "none",
        ", ".join(sorted(joined)) or "none", ", ".join(sorted(cycled)) or "none"))


def _commit_end(tac, ctx, m, groups, now, cm, mode):
    """CS1 fix 15.12.: a commitment that ends ends for all together: the sweep goes off ("CS1 out <id>" rides for the
    engaged and the free mates of the melee, CMT.CM_OUT_S) and the out rides in progress go on. Returns the mode."""
    o = CMT._mem(m)
    if cm is not None and cm["state"] == "end":
        o["until"], o["ids"] = now + CMT.CM_OUT_S, tuple(cm["end_ids"])
        m["cmkey"] = None
        tac.log("CS1: commit end (%s): %s; out %s" % (m.get("stat") or "no ratio", cm["why"],
                                                      ", ".join(cm["end_ids"]) or "none"))
        if mode is not None:
            _off(tac, m, now, "commitment ended: %s" % cm["why"])
            mode = None
    if now >= o["until"]:
        return mode
    for uid in o["ids"]:
        u = ctx.by.get(uid)
        if u is None or u.get("routing") or (u.get("men") or 0) <= 0 or not CH.rider(tac, u) or CH._general(tac, u):
            continue
        g = next((x for x in groups if uid in (x.get("units") or ())), None) or {}
        if _claude(g) or (g and CH.exempt(tac, ctx.st, u, g, now) and not str(g.get("name") or "").startswith(PREFIX)):
            continue
        pt = CMT.out_point(ctx, u)
        new = _move(PREFIX + "out " + uid, u, pt, (pt[0] + ctx.fwd[0] * 100.0, pt[1] + ctx.fwd[1] * 100.0))
        new["run"] = True
        LK.put(groups, uid, new, next((i for i, x in enumerate(groups) if x is g), None))
        LK.note(tac, uid, "CS1: out")
    return mode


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


def _foot_wide(tac, st, groups, m, now, siege=False):
    """CS1 fix 15.12. (owner: riders always do this on open ground): two or more own riders that go for the same pack of enemy
    foot or missiles (an attack group of any writer, twai_cswide.foot_pack: no spears, no pinned pack, no skirmishers) ride to
    their own slots round it (front line, flanks, rear with more riders) and charge together. Never raises."""
    try:
        ctx = CH.Ctx(tac, st)
        pack, rs = CSWD.foot_pack(ctx, groups, siege)
        if not pack:
            if isinstance(m.get("wide"), dict):
                m["wide"]["f"] = None
            return
        wp = CSWD.plan(ctx, m, rs, pack, now, "f", siege)
        if wp is None:
            return
        _say(tac, m, "_widef", (tuple(sorted(wp["side"].items())),), "CS1: " + CSWD.text(wp))
        for u in rs:
            uid = u["id"]
            if uid not in wp["slot"]:
                continue
            g = next((x for x in groups if uid in (x.get("units") or ())), None) or {}
            new = _move(PREFIX + "wide " + uid, u, wp["way"][uid], wp["centre"])
            new["run"] = True
            LK.put(groups, uid, new, next((i for i, x in enumerate(groups) if x is g), None))
            LK.note(tac, uid, "CS1: wide %s" % wp["side"][uid])
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CS1", e)


def siege_wide(tac, st, foes, groups):
    """Hook of siege_finish and siege_attack_finish (CS1_SIEGE_WIDE_ON): two or more riders with an attack group of the siege
    chain on one pack OUTSIDE the walls (twai_cswide.open_ground siege: is_inside False, 60 m off the wall line) get the wide
    slots. Groups with via, route, free_form or pure keys (street net, directed sallies), generals, Claude's, skirmishers stay.
    Cheap pre-check first (fewer than CSW_MIN_RIDERS attacking riders: nothing runs). Never raises."""
    try:
        if getattr(tac, "city", None) is None or not (tac.siege_att() or tac.siege_def()):
            return
        by = st.get("by_id") or {}
        if sum(1 for g in groups if g.get("task") == "attack" for x in g.get("units") or ()
               if (by.get(x) or {}).get("kind") == "cav") < CSWD.CSW_MIN_RIDERS:
            return
        now = st.get("tick") or 0
        m = _mem(tac, now)
        _foot_wide(tac, st, groups, m, now, True)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CS1", e)


def _wide_offer(tac, m, u, new, wp):
    """CS1 fix 15.12.: the wide approach slot move is offered to ARB5 as a hunt on the pack's nearest rider (with the sweep ratio)."""
    _mod("twai_arb5rider").offer(tac, u["id"], "CS1", new, "wide", wp["tid"], None, (), None, None, m.get("pack_r"))


def _say_hunt(tac, m, u, e, new):
    uid = u["id"]
    _mod("twai_arb5rider").offer(tac, uid, "CS1", new, "hunt", e["id"], None, (), None, None,
                                 m.get("pack_r") if CS1_SPREAD_ON else None)   # ARB5 fix 15.12.: the resolver values it (pack: the sweep ratio)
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


def _lane(ctx, u, prey):
    """CS1 fix 16.12.: ids of the prey that u reaches without free spears on the straight way (SR1); a pair outside it is not ridden."""
    sp = getattr(ctx, "sr1_sp", None)
    return {e["id"] for e in prey if not (SR.SR1_ON and sp) or SR.path_spear(ctx.tac, ctx.st, _p(u), _p(e), sp) is None}


def _round(tac, m, ctx, u, e):
    """CS1 fix 16.12.: the move group to the waypoint beside free spears that stand on the way to the own opponent (open ground,
    twai_cspack.way_round), or None: the way is free, or there is no way round."""
    sp, uid, rn = getattr(ctx, "sr1_sp", None), u["id"], m.setdefault("round", {})
    if not (SR.SR1_ON and sp) or not CSWD.open_ground(tac, ctx.st, [_p(u), _p(e)]):
        rn.pop(uid, None)
        return None
    old = rn.get(uid)
    got = CSPK.way_round(tac, ctx.st, u, e, sp, SR.SR1_RING_M, lambda a, b: SR.path_spear(tac, ctx.st, a, b, sp),
                         old[1] if old is not None and old[0] == e["id"] else None)
    if got is None:
        rn.pop(uid, None)
        return None
    rn[uid] = (e["id"], got[0])
    _say(tac, m, uid, ("round", e["id"], got[1]), "CS1: %s rides round the spears %s to %s" % (uid, got[1], e["id"]))
    new = _move(PREFIX + "pack round " + uid, u, got[0], _p(e))
    new["run"] = True
    return new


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


def _cover(ctx, m, u, g, cm=None):
    """Mode A: the general keeps a general, guard or escape job (None); from any other group he covers behind the
    centre of the own foot and strikes an enemy rider within CS1_GEN_STRIKE_M of him. CS1 fix 15.12. (CS1_GEN_BLOW_ON):
    under a held rider melee (cm) his GE4 slot ("General") gives way: he covers behind the melee and strikes an enemy
    rider of it (never with a free enemy rider near that point: he stays at his slot)."""
    if CPP.cs1_leaves_gen(ctx.tac, m, u["id"], ctx.now):   # CPP1: no cover move while his GEN3 strike runs
        return None
    name = str((g or {}).get("name") or "")
    held = CS1_GEN_BLOW_ON and cm is not None and cm["state"] == "hold" and name == "General"
    if held:
        pt = _behind_melee(ctx, u, cm)
        if pt is None or CH._touch(u, ctx.fight):
            return None
    elif (g and not name.startswith(PREFIX) and (name.startswith(GEN_KEEP) or _claude(g)
                                                 or CH.exempt(ctx.tac, ctx.st, u, g, ctx.now))) \
            or CH._touch(u, ctx.fight):
        return None
    near = [f for f in ctx.free if _d(_p(f), _p(u)) <= CS1_GEN_STRIKE_M]
    if near:
        e = min(near, key=lambda f: ((not CH._touch(f, ctx.own)) if CS1_GEN_BLOW_ON else 0, _d(_p(f), _p(u)), f["id"]))
        _say(ctx.tac, m, u["id"], ("strike", e["id"]), "CS1: general %s strikes %s (%d m, within %d m)" % (
            u["id"], e["id"], round(_d(_p(u), _p(e))), CS1_GEN_STRIKE_M))
        return {"name": PREFIX + "cover " + u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                "run": True, "on_target_lost": "halt"}
    c = _centre(ctx)
    to = (c[0] - ctx.fwd[0] * CH.CH1_WAIT_M, c[1] - ctx.fwd[1] * CH.CH1_WAIT_M)
    to = (GH.point(ctx.tac, ctx.st, u) if GH.GE4_MULTI_ON else None) or to   # GE4 fix 14.12.: behind his own group
    if held:
        to = pt
        _say(ctx.tac, m, u["id"], ("behind", round(pt[0] / 20.0), round(pt[1] / 20.0)),
             "CS1: general %s covers behind the held melee at (%d, %d), not at his slot" % (u["id"], round(pt[0]), round(pt[1])))
    else:
        _say(ctx.tac, m, u["id"], ("cover",), "CS1: general %s covers %d m behind the line centre" % (
            u["id"], CH.CH1_WAIT_M))
    return _move(PREFIX + "cover " + u["id"], u, to, (to[0] + ctx.fwd[0] * 100.0, to[1] + ctx.fwd[1] * 100.0))
