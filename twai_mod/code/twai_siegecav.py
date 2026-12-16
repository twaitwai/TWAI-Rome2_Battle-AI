"""twai_siegecav.py - SCV1: siege attack, the cavalry never rides ahead alone (owner 06.12.2026).

Player report (version 0.1.5): "kamikaze attacks with its cavalry during sieges". Owner rule for walled cities: the
riders wait with the army, the foot takes a gate, then the riders use the street net to strike from behind into enemies
the foot has pinned (game test 01.12., GT4). A blocked gate lets no rider through (GQ1b stays), a street held by free
enemies is a blockade, and the force ratio stops lone charges.

1. Blockade (twai_streets.Spread._cav_step): every street of a front with an enemy that no own foot pins (within
   SN_CONTACT_M) is closed for riders, not only spear fronts. Class 1 (missiles and the general) only on a pinned front.
   No open way: the rider waits (the old class 3 ride to the square is not used). On the way an enemy that is no target
   of the ride and that no own foot pins ends the ride (as a spear did before), unless it touches the rider already.
2. Gate (twai_gatequeue.mounted, SiegeAttack._other_groups): riders keep their staging flank slots until the foot holds
   the entry gate area (own foot inside within SCV1_HOLD_M of the inner gate side, no fighting enemy within
   SCV1_CLEAR_M of it, no free one within SCV1_CLEAR_M of the riders' spot outside) and pins at least one enemy
   inside. Once held, the gate stays open while the foot pins an enemy (it may march on into the city); an enemy in the
   gate area closes it at once until the foot holds it again. While it is open the riders wait at their spots
   SCV1_SPOT_M outside the gate (side by side SCV1_SPOT_SIDE_M apart) and GQ1b admits them one at a time; an admitted
   rider rides at once and alone from there through the gate onto its free street way (owner 06.12.: no gathering).
   Without a free way it goes back to its spot and gives the gate back (no new try for SCV1_RETRY_S). Claude's
   directive into the city for a rider waiting outside is refused while the gate is closed (GQ.directive_busy).
3. Force check (twai_forecast.decide: FC_GO_R, alone FC_ALONE_R): right after a ride is planned, once per tick and
   target (mates: the own foot that pins the target's front); again when the walker would strike (mates: riders riding
   at the same front within SCV1_MATE_M, and the pinners). The forecast uses its straight times; the street way itself
   is capped by SCV1_RIDE_MAX_S (way length / run speed). No go: no ride, the rider waits.
4. Strike (twai_route.Walker.order, guard): at the end of its way a rider strikes only within SCV1_STRIKE_M of its
   target, else it holds at its last knot; after SCV1_HOLD_S of holding the ride ends (new plan or wait).
5. Fallbacks ("did not get round", "stops lurking", no start node, the street net's error path, the old run to the
   square): a rider outside goes to its spot outside; a rider inside halts where it stands (no way back out through the
   gate throat, which the foot uses).
6. Outside: the flank guard engages within 120 m only when the force check allows it against the nearest enemy outside
   (else SCV1_GUARD_M); a sally fight takes a rider only when the force check allows it.
7. Fix 09.12. (SCV1_GEN_ON, settlements only): the general's unit rides no street strike at a braced spear or pike
   unit (the target counts) or by a way with a point in a standing spear front (ride_ok, strike: gen_no); in melee
   with a spear front he is not kept but pulled out to GEN4's F6 point, or ARB7c's escape point when that is live
   (vil_riders: gen_out).
The outside wait needs GQ1b (twai_siege.ATT_GATE_QUEUE on). State: SiegeAttack._scv1, walker record keys scv_ok and
scv_hold. Log prefix "SCV1:" (forecast lines "SCV1: forecast ..."). Switch off: every hook gives the old orders.
SCV1 fix 12.12. (owner 11.12.): the exception for a rider-heavy army (section at the end, `rh`; switch SCV1_RH_ON):
no foot to wait for, so the riders take the gate in melee mode and attack in a settlement, the force checks stay.
No import of twai_tactics / twai_siege (no cycle)."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

import twai_cavapproach as CA
import twai_forecast as FC
import twai_route as RT
import twai_streets as STR
import twai_vilrider as VRL   # VIL4d fix 15.12.: the riders of a village attack (switch VIL4D_RIDER_SIDES_ON)
import twai_strength as STR1M

SCV1_ON = True               # switch (owner 06.12.2026)
SCV1_VIL_ON = True           # SCV1 fix 09.12. (owner): the same rider rule when TWAI attacks a village (vil_riders, gaps as entries)
SCV1_STICKY_ON = True        # SCV1 fix 09.12. (owner): the riders' wait gap is kept while it stays valid (off: nearest gap each tick)
SCV1_STICKY_S = 60           # ... changed at the earliest this long after the last change ...
SCV1_STICKY_K = 0.6          # ... and only to a gap clearly nearer (distance below this share of the kept gap's)
SCV1_HOLD_M = 60.0           # the foot holds the gate area: own foot inside within this of the inner gate side ...
SCV1_CLEAR_M = 40.0          # ... and no fighting enemy inside within this of it (as SN_GATE_FREE_M)
SCV1_OPEN_KEEP_S = 10        # the gate stays open for riders this long after the condition last held (no flicker)
SCV1_SPOT_M = 45.0           # the riders wait this far outside the gate (owner 06.12., as GQ_HOLD_M) ...
SCV1_SPOT_SIDE_M = 20.0      # ... side by side this far apart
SCV1_BESIDE_M = 50.0         # fix 06.12. (owner: the spot met GQ1's foot hold point): the riders' first spot lies this
                             # far beside GQ_HOLD_M's point (guessed: one waiting foot unit is about 40 m wide)
SCV1_RETRY_S = 10            # an admitted rider without a free way gives the gate back: no new try for this long
SCV1_MELEE_M = 25.0          # a rider inside this near an enemy is in melee and keeps it (NR1, as CONTACT)
SCV1_RIDE_MAX_S = 120        # a planned street way longer than this at the rider's run speed is not ridden
SCV1_STRIKE_M = 80.0         # at the end of its way a rider strikes only a target this near (as CA_FINAL_M)
SCV1_HOLD_S = 15             # a rider holding at its last knot ends the ride after this long
SCV1_MATE_M = 120.0          # riders riding at the same front this near to the target count as mates at the strike
SCV1_GUARD_M = 30.0          # flank guard: engage distance when the force check refuses the nearest enemy outside
SCV1_WEAK_ON = True          # SCV1 fix 14.12. (owner game test 20261214_005304): the riders' wait gap counts how strong his holders
SCV1_WEAK_M = 300.0          # are (VIL4d's weak_share per gap, tac._vil_hold): all of his foot on a gap counts this much farther
SCV1_SPEAR_GATE_ON = True    # SCV1 fix 14.12.: in a village attack any rider writer (IR1) takes a spear only when CA's pin gate lets it
SCV1_PIN_LIVE_ON = True      # SCV1 fix 15.12. (battle 2, 01:43 to 01:46): vil_spear_no keeps its own live pin clock per enemy
                             # (off: the old throw-away copy of the Spread's clock, IR1 logged "pinned only 0 s" 57 times)
SCV1_LOG_S = 20              # repeated lines at most this often
GUARD_OLD_M = 120.0          # the old flank guard engage distance (twai_siege._other_groups)
SCV1_GEN_ON = True           # SCV1 fix 09.12. (owner, session 20261209_103058): in a settlement the general's unit
                             # rides no street strike at a braced spear or pike unit or by a way through a spear front,
                             # and is not kept in the melee of a spear front (GEN4 F6 pull out instead)
SCV1_GEN_STEP_M = 5.0        # his way is checked at points this far apart
SCV1_RH_ON = True            # SCV1 fix 12.12. (owner 11.12.): a rider-heavy army is the exception to "riders wait for the foot"
SCV1_RH_SHARE = 0.7          # guessed: rider share (men-weighted power, the general not counted) from which an army is rider-heavy
SCV1_RH_OUT = 0.1            # ... and it stays so until the share falls this far below (no flicker)
SCV1_RH_FOOT_MEN = 20        # guessed: a melee foot unit with fewer men is not fit to take a gate
SCV1_RH_UNITS = 2            # fallback when twai_siege.ATT_BURN_UNITS is unreadable: the units a gate job takes
LBL = "SCV1: "


# ---------------------------------------------------------------- SCV1 fix 09.12.: the general and spear fronts
from twai_unitq import settle_battle as _settle


def _is_gen(tac, u):
    f = getattr(tac, "is_general", None)
    return bool(u.get("general") or (f(u) if f else False))


def _braced(tac, e):
    """A spear or pike unit (json via CA.is_spear) that stands (not moving, not routing) on the street net."""
    if e is None or e.get("routing") or e.get("moving") or not CA.is_spear(tac, e):
        return False
    c = getattr(tac, "city", None)
    return c is not None and STR.locate(c, _p(e)) is not None


def _in_front(e, p):
    """p lies in the front arc of e (off its facing less than CA_SIDE_DEG) within CA_FINAL_M."""
    g = CA.CR.off_front(e, p)
    return g is not None and g < CA.CA_SIDE_DEG and _d(_p(e), p) <= CA.CA_FINAL_M


def gen_no(tac, st, u, x, knots, foes):
    """None = the general may ride at x by knots; else the reason he does not. Only in a settlement, only for the
    general's unit (SCV1_GEN_ON). The target itself counts: a braced spear target is refused, and so is a way with a
    point in the front arc of a standing spear or pike unit (target or not)."""
    if not (SCV1_GEN_ON and SCV1_ON) or x is None or not _settle(tac) or not _is_gen(tac, u):
        return None
    if _braced(tac, x):
        return "his target %s is a spear or pike unit braced in the street" % x["id"]
    if CA.is_spear(tac, x) and _in_front(x, _p(u)):
        return "he stands in the front of the spears %s" % x["id"]
    sp = [e for e in foes if not e.get("routing") and not e.get("moving") and e.get("bearing") is not None
          and CA.is_spear(tac, e)]
    K = [tuple(q) for q in (knots or ())]
    for a, b in zip(K[:-1], K[1:]):
        n = max(1, int(_d(a, b) // SCV1_GEN_STEP_M))
        for i in range(n + 1):
            p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            hit = next((e for e in sp if _in_front(e, p)), None)
            if hit is not None:
                return "his way crosses the front of the spears %s at (%.0f, %.0f)" % (hit["id"], p[0], p[1])
    if K:
        hit = next((e for e in sp if _in_front(e, K[-1])), None)
        if hit is not None:
            return "his way ends in the front of the spears %s" % hit["id"]
    return None


def gen_out(tac, st, u, foes):
    """vil_riders: the general in melee with a spear front gets GEN4's F6 pull point (straight out of the front; with
    ARB7c live its shared escape point) instead of the SCV1 melee keep. None: keep as before (not the general, no
    spear front, switch off, no point)."""
    if not (SCV1_GEN_ON and SCV1_ON) or not _settle(tac) or not _is_gen(tac, u):
        return None
    on = [e for e in foes if _d(_p(u), _p(e)) <= SCV1_MELEE_M and CA.is_spear(tac, e) and not e.get("routing")
          and (CA.CR.off_front(e, _p(u)) or 0.0) < CA.CA_SIDE_DEG]
    if not on:
        return None
    G4 = __import__("twai_gen4")
    q = G4.pull_point(tac, st, u, on, _p(u), foes)
    if q is None or _d(q, _p(u)) < 1.0:   # ARB7c live: the shared escape point (out of spear fronts) decides
        q = __import__("twai_exitpoint").escape(tac, st, u, G4.GEN4_PULL_M)
    if q is None or _d(tuple(q[:2]), _p(u)) < 1.0:
        return None
    q = (float(q[0]), float(q[1]))
    return q, on[0]["id"]


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


def _mem(sa):
    m = getattr(sa, "_scv1", None)
    if m is None:
        m = sa._scv1 = {"open_t": {}, "open": {}, "tick": {}, "why": "", "said": {}, "slot": {}, "spots": {},
                        "retry": {}, "go": {}}
    return m


def _say(sa, key, now, text):
    m = _mem(sa)
    if now - m["said"].get(key, -99999) >= SCV1_LOG_S:
        m["said"][key] = now
        sa.tac.log(LBL + text)


def _foot(tac, st):
    """The own units that hold a gate area and pin enemies: foot; in a rider-heavy army without a fit foot unit (SCV1 fix
    12.12.) also the riders (rh bypass: nobody else is there to do it)."""
    out = [u for u in tac.own(st) if u.get("kind") == "inf" and not TRIP.rt(u, "T01-476", "twai_siegecav._foot")]
    if SCV1_RH_ON and rh(tac, st)["bypass"]:
        out += [u for u in tac.own(st) if u not in out and not u.get("routing") and (u.get("men") or 0) > 0
                and not _is_gen(tac, u) and tac.is_cav_unit(u)]
    return out


def pinned(tac, st, foes):
    """Ids of the enemies in foes that own foot pins (an own foot unit within SN_CONTACT_M, as Spread._cav_step)."""
    foot = _foot(tac, st)
    return {f["id"] for f in foes if any(_d(_p(u), _p(f)) <= STR.SN_CONTACT_M for u in foot)}


def _pinners(tac, st, foes):
    """Ids of the own foot units that pin an enemy of foes."""
    return {u["id"] for u in _foot(tac, st) if any(_d(_p(u), _p(f)) <= STR.SN_CONTACT_M for f in foes)}


# ---------------------------------------------------------------- 1. blockade (twai_streets.Spread)
def blockade(tac, st, F):
    """Spread._cav_step: edge ids closed for riders, the streets of every front with an enemy no own foot pins."""
    if SCV1_RH_ON and rh(tac, st)["bypass"]:    # SCV1 fix 12.12.: rider army, no fit foot: no front waits for a pin
        return set()
    pin = pinned(tac, st, [f for fr in F.values() for f in fr["foes"]])
    out = set()
    for fr in F.values():
        if any(f["id"] not in pin for f in fr["foes"]):
            out |= STR.front_edges(tac.city, fr)
    return out


def shun(tac, st, u, old, eids=()):
    """Spread.go: the walker gives the ride up at an enemy in its way it must not fight: a spear (old rule), or an
    enemy that is no target of the ride and that no own foot pins (a blockade), unless it touches the rider already."""
    foot, here, mine = _foot(tac, st), _p(u), set(eids or ())
    free = SCV1_RH_ON and rh(tac, st)["bypass"]     # SCV1 fix 12.12.: rider army, no fit foot: only the spear rule shuns

    def no(e):
        if old is not None and old(e):
            return True
        if free:
            return False
        if e["id"] in mine or _d(here, _p(e)) <= RT.RT_TOUCH_M:
            return False
        return not any(_d(_p(v), _p(e)) <= STR.SN_CONTACT_M for v in foot)
    return no


# ---------------------------------------------------------------- 2. gate and the spot outside (twai_gatequeue, twai_siege)
def is_open(sa, st, foes, entry):
    """True while the foot pins at least one enemy inside and no enemy stands at the inner gate side (or a free one at
    the riders' spot outside), once own foot held the gate area (kept SCV1_OPEN_KEEP_S; the foot may march on into the
    city). An enemy in the gate area closes it until the foot holds the area again."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    m, name = _mem(sa), entry["name"]
    byp = SCV1_RH_ON and bypass(sa, st)      # SCV1 fix 12.12.: rider army, no fit foot: no foot to wait for
    if m["tick"].get(name) == now:
        return m["open"].get(name, False)
    live = STR.Spread.live(sa, foes)
    inner = tuple(sa.inner_target(entry))
    base = _base(sa, entry)
    pin = sorted(pinned(tac, st, live))
    held = [u for u in _foot(tac, st) if c.is_inside(u["x"], u["z"]) is True and _d(_p(u), inner) <= SCV1_HOLD_M]
    ground = [e for e in foes if not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"
              and tac.elevated(e) is not True and _d(_p(e), base) <= SCV1_CLEAR_M]
    pin_out = pinned(tac, st, ground)
    near = sorted([e for e in live if _d(_p(e), inner) <= SCV1_CLEAR_M] + [
        e for e in ground if e["id"] not in pin_out and _d(_p(e), inner) > SCV1_CLEAR_M], key=lambda e: _d(_p(e), inner))
    taken = m.setdefault("taken", {})
    if near:
        taken[name] = False
    elif held or byp:
        taken[name] = True
    if taken.get(name) and not near and (pin or byp):
        m["open_t"][name] = now
        why = "own foot (%s) holds the gate area and pins %s" % (held[0]["id"], ", ".join(pin)) if held and pin else (
            "rider army, no fit foot to wait for: free of enemies" if byp else
            "the gate area was held, own foot pins %s" % ", ".join(pin))
    elif near:
        why = "%s stands in the gate area (%.0f m from the inner gate side, %.0f m from the riders' spot)" % (
            near[0]["id"], _d(_p(near[0]), inner), _d(_p(near[0]), base))
    elif not taken.get(name):
        why = "no own foot inside within %.0f m of the gate" % SCV1_HOLD_M
    else:
        why = "own foot pins no enemy inside yet"
    t = m["open_t"].get(name)
    ok = not near and t is not None and now - t <= SCV1_OPEN_KEEP_S     # an enemy in the gate area closes it at once
    if m["open"].get(name) != ok:
        tac.log(LBL + ("%s open for the riders: %s" % (name, why) if ok else "riders wait outside %s: %s" % (name, why)))
    m["open"][name], m["tick"][name], m["why"] = ok, now, why
    return ok


def may_admit(sa, st, foes, entry):
    """twai_gatequeue.mounted (GQ1b): a rider is admitted to the entry gate only while is_open (always when off)."""
    if not SCV1_ON:
        return True
    try:
        return is_open(sa, st, foes, entry)
    except Exception as ex:  # noqa
        sa.tac.log(LBL + "error %r (gate), the old orders go on" % (ex,))
        return True


def _base(sa, entry):
    """The centre of the riders' spots: SCV1_SPOT_M outside the gate, along gate -> its outside point, else gate ->
    staging point (as GQ.hold_point); the staging point when that lies inside."""
    m = _mem(sa)
    key = (entry["name"], "base")
    if key not in m["spots"]:
        gp, o = tuple(entry["pos"]), entry.get("outside")
        stage = tuple((getattr(sa, "sector", None) or {}).get("stage") or gp)
        v = (o[0] - gp[0], o[1] - gp[1]) if o else (0.0, 0.0)
        if math.hypot(*v) < 1.0:
            v = (stage[0] - gp[0], stage[1] - gp[1])
        L = math.hypot(*v)
        p = (gp[0] + v[0] / L * SCV1_SPOT_M, gp[1] + v[1] / L * SCV1_SPOT_M) if L >= 1.0 else stage
        if L >= 1.0 and SCV1_BESIDE_M > 0:   # fix 06.12.: beside the foot's hold point, on a side outside the city
            for sg in (1, -1):
                q = (p[0] - v[1] / L * sg * SCV1_BESIDE_M, p[1] + v[0] / L * sg * SCV1_BESIDE_M)
                if sa.tac.city.is_inside(q[0], q[1]) is not True:
                    p, m["spots"][(entry["name"], "side")] = q, (-v[1] / L * sg, v[0] / L * sg)
                    break
        m["spots"][key] = stage if sa.tac.city.is_inside(p[0], p[1]) is True else p
    return m["spots"][key]


def spot(sa, entry, uid):
    """The spot of rider uid outside the gate: _base, side by side by slot (0, +1, -1, +2 ...)."""
    m, c = _mem(sa), sa.tac.city
    i = m["slot"].setdefault(uid, len(m["slot"]))
    key = (entry["name"], i)
    if key not in m["spots"]:
        base, gp = _base(sa, entry), tuple(entry["pos"])
        v = (base[0] - gp[0], base[1] - gp[1])
        L = math.hypot(*v) or 1.0
        sd = m["spots"].get((entry["name"], "side"))   # fix 06.12.: beside the foot, the next spots farther out
        k = i if sd else (i + 1) // 2 * (1 if i % 2 else -1)
        p = (base[0] + sd[0] * k * SCV1_SPOT_SIDE_M, base[1] + sd[1] * k * SCV1_SPOT_SIDE_M) if sd else             (base[0] - v[1] / L * k * SCV1_SPOT_SIDE_M, base[1] + v[0] / L * k * SCV1_SPOT_SIDE_M)
        m["spots"][key] = p if k == 0 or c.is_inside(p[0], p[1]) is not True else base
    return m["spots"][key]


def _march(add, name, uid, to, wps, why):
    """Spread.march without engage_within_m: a waiting rider never charges from its spot (the executor's slot reflex
    would attack an enemy coming within that distance, a spear block too); melee on contact stays the game's."""
    add({"name": name, "units": [uid], "task": "move", "to": list(to), "shape": "free",
         "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "waypoints": [list(q) for q in wps], "run": True}, why)


def fresh(sa, now, cands):
    """twai_gatequeue.mounted: the riders that may be admitted now (not within SCV1_RETRY_S of giving the gate back)."""
    if not SCV1_ON:
        return cands
    r = _mem(sa)["retry"]
    return [u for u in cands if now >= r.get(u["id"], -99999)]


def wait(sa, st, u, entry, add, why, foes=()):
    """The order of a rider that does not ride: outside to its spot SCV1_SPOT_M outside the gate (an admitted rider gives
    the gate back: GQ1b's head is free for the next unit, this rider tries again after SCV1_RETRY_S); inside a halt
    where it stands (no way back out through the throat the foot uses). Returns "spot" or "halt"."""
    tac, c, now = sa.tac, sa.tac.city, st["tick"]
    uid, here, name, gate = u["id"], _p(u), "Cavalry %s" % u["id"], entry["name"]
    if c.is_inside(here[0], here[1]) is True:
        add(CA._halt(name, uid), "street net: holds where it stands (SCV1: %s)" % why)
        _say(sa, ("halt", uid, why), now, "%s holds where it stands in the city: %s" % (uid, why))
        return "halt"
    q = getattr(sa, "_gq1", None)
    s = q.gates.get(gate) if q is not None else None
    if s and s.get("head") == uid:
        q.gates[gate] = {}
        _mem(sa)["retry"][uid] = now + SCV1_RETRY_S
        tac.log(LBL + "%s gives %s back (%s), waits at its spot outside, next try in %d s" % (uid, gate, why, SCV1_RETRY_S))
    to = spot(sa, entry, uid)
    _march(add, name, uid, to, [], "waits at its spot %.0f m outside %s (SCV1: %s)" % (SCV1_SPOT_M, gate, why))
    if why != "waits for the gate":
        _say(sa, ("wait", uid, why), now, "%s waits at its spot outside %s: %s" % (uid, gate, why))
    return "spot"


def _riding(sa, uid):
    sp = getattr(sa, "spread", None)
    return sp is not None and (uid in sp.plan or uid in ((getattr(sp, "ca", None) or {}).get("lurk") or {}))


def ready(sa, st, foes, cav, gq, entry, used, add):
    """Hook in SiegeAttack._other_groups after GQ.mounted (phase city, entry gate open, GQ1b on): the ids of the
    riders that go to the street net this tick (riding already, admitted by GQ1b, inside). Riders in melee inside keep
    it (NR1); riders outside not admitted wait at their spots outside while the gate is open for riders, else they keep
    their flank slots. The switch off or GQ1b off: gq unchanged (the old orders)."""
    if not SCV1_ON or gq is None:
        return gq
    try:
        return _ready(sa, st, foes, cav, gq, entry, used, add)
    except Exception as ex:  # noqa
        sa.tac.log(LBL + "error %r (gate), the old orders go on" % (ex,))
        return gq


def _ready(sa, st, foes, cav, gq, entry, used, add):
    tac, c = sa.tac, sa.tac.city
    m = _mem(sa)
    free = [u for u in cav if u["id"] not in used and not u.get("routing")]
    taken = {m["slot"][u["id"]] for u in free if u["id"] in m["slot"]}
    for u in sorted(free, key=lambda v: v["id"]):
        if u["id"] not in m["slot"]:
            i = min(j for j in range(len(free) + len(taken) + 1) if j not in taken)
            m["slot"][u["id"]] = i
            taken.add(i)
    live = STR.Spread.live(sa, foes)
    open_ = is_open(sa, st, foes, entry)
    ride = set()
    for u in free:
        uid, inside = u["id"], c.is_inside(u["x"], u["z"]) is True
        mo = None if _riding(sa, uid) or not inside else __import__("twai_scvspear").melee_out(tac, st, u, live, st["tick"])
        if _riding(sa, uid):
            ride.add(uid)
        elif mo is not None:   # SCV1 fix 15.12. (twai_scvspear): a rider is not kept in melee with refused spears
            add(CA._move("Cavalry %s" % uid, uid, mo[0]), "leaves spears without own foot on them (SCV1 fix 15.12.)")
        elif inside and any(_d(_p(u), _p(e)) <= SCV1_MELEE_M for e in live):
            add({"name": "Cavalry %s" % uid, "units": [uid], "task": "keep"},
                "fights in the city: keeps its melee (SCV1, NR1)")
        elif uid in gq:
            ride.add(uid)          # admitted or inside: its own ride now (no way or no go: it waits, Spread._cav_step)
        elif open_ and not inside:
            wait(sa, st, u, entry, add, "waits for the gate", foes)
    return ride


def after(sa, st, foes, cav, cq, entry, used, add):
    """Hook in SiegeAttack._other_groups after the street net (phase city, entry gate open): a rider of cq (every rider
    when cq is None) without an order this tick (no start node, the street net's error path, ATT_SPREAD off) waits
    at its spot outside (or halts inside) instead of the old run to the square."""
    if not SCV1_ON:
        return
    try:
        for u in cav:
            if u["id"] in used or (cq is not None and u["id"] not in cq):
                continue
            wait(sa, st, u, entry, add, "no street net order", foes)
    except Exception as ex:  # noqa
        sa.tac.log(LBL + "error %r (wait), the old orders go on" % (ex,))


# ---------------------------------------------------------------- 3./4. force check, strike (twai_streets, twai_route)
def ride_ok(sp, sa, st, u, foes):
    """Spread._cav_step right after launch: may u ride its new way? The way (street length / run speed) at most
    SCV1_RIDE_MAX_S, and the force check against its target once per tick and target (mates: the own foot that pins
    the target's front; owner 06.12.: a rider may ride alone). False: the caller drops the way and the rider waits."""
    tac, now, uid = sa.tac, st["tick"], u["id"]
    w, pl = sp.walker.rec.get(uid) or {}, sp.plan.get(uid) or {}
    K = [tuple(q) for q in (w.get("knots") or [])]
    if K:
        L = sum(_d(a, b) for a, b in zip([_p(u)] + K[:-1], K))
        v = max(1.0, STR.Spread.speed(tac, u))
        if L / v > SCV1_RIDE_MAX_S:
            _say(sa, ("long", uid), now, "%s does not ride: its way is %.0f m (%.0f s), more than %d s through the "
                 "city" % (uid, L, L / v, SCV1_RIDE_MAX_S))
            return False
    by = {f["id"]: f for f in foes}
    x = by.get(w.get("eid"))
    if x is None:
        return True
    no = gen_no(tac, st, u, x, K, foes)   # SCV1 fix 09.12.: the general rides into no spear front
    if no:
        _say(sa, ("gen", uid, x["id"]), now, "general %s does not ride at %s: %s, waits" % (uid, x["id"], no))
        return False
    m = _mem(sa)
    m["go"] = {k: g for k, g in m["go"].items() if k[0] == now}
    key = (now, uid, x["id"])
    if key not in m["go"]:
        mates = _pinners(tac, st, [by[i] for i in pl.get("eids", ()) if i in by]) - {uid}
        go, r = FC.decide(tac, st, u, x, list(by.values()), tac.own(st), mates=tuple(sorted(mates)), who="SCV1")
        m["go"][key] = (go, r)
    go, r = m["go"][key]
    if not go:
        _say(sa, ("nogo", uid, x["id"]), now, "%s does not ride at %s: force check ratio %.1f (alone %.1f, together "
             "%.1f needed), waits" % (uid, x["id"], r, FC.FC_ALONE_R, FC.FC_GO_R))
    return go


def guard(sp, sa):
    """Spread.go: the strike guard of a rider's walker (twai_route.Walker.order(guard=))."""
    return lambda *a: strike(sp, sa, *a)


def strike(sp, sa, tac, st, u, e, w, add, name, d_e, at_end, foes):
    """twai_route.Walker.order, the first time the walker would strike e (not in contact yet): None = strike as before
    (CA.final may still ride round to the rear); "hold" = it holds at its last knot (order given); "gone" = the ride
    ends after SCV1_HOLD_S of holding (walker record dropped; Spread plans anew or the rider waits)."""
    if not SCV1_ON or d_e <= RT.RT_TOUCH_M or w.get("scv_ok") == e["id"]:
        return None
    uid, now = u["id"], st["tick"]
    no = gen_no(tac, st, u, e, (w.get("knots") or [])[max(0, w.get("k", 0) - 1):], foes)   # SCV1 fix 09.12.
    if no:
        sp.walker.rec.pop(uid, None)
        tac.log(LBL + "general %s ends his ride at %s: %s" % (uid, e["id"], no))
        return "gone"
    if at_end and d_e > SCV1_STRIKE_M:
        why = "%s is %.0f m away (strikes only within %.0f m)" % (e["id"], d_e, SCV1_STRIKE_M)
    else:
        by, own = {f["id"]: f for f in foes}, tac.own(st)
        mine = set((sp.plan.get(uid) or {}).get("eids") or ()) | {e["id"]}
        ride = {x for x, q in sp.plan.items() if x != uid and q.get("cav") and set(q.get("eids") or ()) & mine}
        mates = {v["id"] for v in own if v["id"] in ride and _d(_p(v), _p(e)) <= SCV1_MATE_M}
        mates |= _pinners(tac, st, [by[i] for i in mine if i in by])
        go, r = FC.decide(tac, st, u, e, foes, own, mates=tuple(sorted(mates - {uid})), who="SCV1")
        if go:
            w["scv_ok"] = e["id"]
            w.pop("scv_hold", None)
            return None
        why = "force check against %s: ratio %.1f, no strike" % (e["id"], r)
    t0 = w.setdefault("scv_hold", now)
    if now - t0 >= SCV1_HOLD_S:
        sp.walker.rec.pop(uid, None)
        tac.log(LBL + "%s ends its ride after %d s at its last knot: %s" % (uid, now - t0, why))
        return "gone"
    if t0 == now:
        tac.log(LBL + "%s holds at its last knot: %s" % (uid, why))
    K, k = w.get("knots") or [], w.get("k", 0)
    p = K[k - 1] if 0 < k <= len(K) and _d(_p(u), K[k - 1]) <= CA.CA_KNOT_BACK_M else None
    add(CA._move(name, uid, p) if p else CA._halt(name, uid), "street net: holds at its last knot (SCV1: %s)" % why)
    return "hold"


# ---------------------------------------------------------------- 6. outside: sally fights, flank guard (twai_siege)
def sally(sa, st, near, e, foes, cav):
    """Hook in SiegeAttack.step (sally): a rider of near fights e outside the city only when the force check allows it
    (mate: the nearest other unit of near, it fights e too). Foot units unchanged; switch off: near unchanged."""
    if not SCV1_ON:
        return near
    try:
        tac, ids = sa.tac, {u["id"] for u in cav}
        srt = sorted(near, key=lambda v: _d(_p(v), _p(e)))
        out = []
        for u in srt:
            if u["id"] in ids:
                mate = next((v["id"] for v in srt if v["id"] != u["id"]), None)
                go, r = FC.decide(tac, st, u, e, foes, tac.own(st), mates=(mate,) if mate else (), who="SCV1 sally")
                if not go:
                    _say(sa, ("sally", u["id"], e["id"]), st["tick"], "%s does not fight %s outside: force check "
                         "ratio %.1f" % (u["id"], e["id"], r))
                    continue
            out.append(u)
        return out
    except Exception as ex:  # noqa
        sa.tac.log(LBL + "error %r (sally), the old orders go on" % (ex,))
        return near


def guard_m(sa, st, u, p, foes):
    """The engage distance of a rider's flank guard slot p: GUARD_OLD_M (120 m, the old value) when no enemy outside is
    that near or the force check allows the fight against the nearest one, else SCV1_GUARD_M."""
    if not SCV1_ON:
        return GUARD_OLD_M
    try:
        tac = sa.tac
        c = tac.city
        out = [e for e in foes if not e.get("routing") and _d(_p(e), p) <= GUARD_OLD_M and tac.elevated(e) is not True
               and (c is None or c.is_inside(e["x"], e["z"]) is not True)]
        if not out:
            return GUARD_OLD_M
        e = min(out, key=lambda f: _d(_p(f), p))
        go, _r = FC.decide(tac, st, u, e, foes, tac.own(st), who="SCV1 guard")
        return GUARD_OLD_M if go else SCV1_GUARD_M
    except Exception as ex:  # noqa
        sa.tac.log(LBL + "error %r (flank guard), the old orders go on" % (ex,))
        return GUARD_OLD_M


# ---------------------------------------------------------------- SCV1 fix 09.12.: village attack (twai_village._attack)
def _wait_entry(sa, now, cands, at):
    """SCV1 fix 09.12.: the gap the riders wait at / ride from: the nearest to their centre `at`, but sticky. The kept
    gap stays while it is still a candidate, unless SCV1_STICKY_S passed and another is below SCV1_STICKY_K of its
    distance (the riders' own walk moves the centre and flipped it four times in the Beneventum scene)."""
    wk = (sa.tac.__dict__.get("_vil_hold") or {}) if SCV1_WEAK_ON else {}   # SCV1 fix 14.12.: weak (missile) holders first
    best = min(cands, key=lambda e: _d(at, e["pos"]) + SCV1_WEAK_M * wk.get(e["name"], 0.0))
    m = _mem(sa)
    cur = m.get("wait_e")
    if not SCV1_STICKY_ON:
        if not cur or cur[0] != best["name"]:
            m["wait_e"] = (best["name"], now)
            sa.tac.log(LBL + "riders' gap is now %s (was %s)" % (best["name"], cur[0] if cur else "none"))
        return best
    kept = next((e for e in cands if cur and e["name"] == cur[0]), None)
    if kept is not None and (best is kept or now - cur[1] < SCV1_STICKY_S
                             or _d(at, best["pos"]) >= SCV1_STICKY_K * _d(at, kept["pos"])):
        return kept
    m["wait_e"] = (best["name"], now)
    sa.tac.log(LBL + "riders' gap is now %s (was %s)" % (best["name"], cur[0] if cur else "none"))
    return best


def _pin_entry(tac, sa, e, now):
    """SCV1 fix 15.12.: the pin clock entry (start, last) of the enemy e to continue: the live one (tac._scv1pin, kept by
    every ask) and the Spread's (twai_cavapproach, kept only while its street cavalry step runs), the fresher one; both
    fresh: the earlier start. None: no fresh entry, the clock starts now. The Spread's memory is only read."""
    lm = tac.__dict__.get("_scv1pin")
    if not isinstance(lm, dict) or now < lm.get("t", -1):   # first ask, or a new battle (the tick runs backwards)
        lm = tac.__dict__["_scv1pin"] = {"t": now, "pin": {}}
    lm["t"] = now
    win = CA.SPD.window(tac, 2)
    cands = [x for x in (lm["pin"].get(e["id"]), CA._mem(sa.spread)["pin"].get(e["id"])) if x and now - x[1] <= win]
    if not cands:
        return lm, None
    return lm, (min(x[0] for x in cands), max(x[1] for x in cands))


def vil_spear_no(tac, st, e):
    """SCV1 fix 14.12. (owner game test 20261214_005304: IR1 sent a rider at the Town Guard spears 15 s after SCV1 and
    twai_cavapproach had said "not a cavalry target yet: no own foot in contact"; the last writer won): why a rider may
    not strike the spear unit e in a village attack yet (cavapproach.unfit: own foot pins it for CA_PIN_S s and it stands
    still), or None (no village attack, not a spear, routing, switch off). Other rider writers ask this before they
    give a rider a spear target. SCV1 fix 15.12. (SCV1_PIN_LIVE_ON): the pin clock is a live one per enemy (the old copy of
    the Spread's entry was older than SPD.window whenever the Spread's step did not run, so every ask restarted it at
    "now": "pinned only 0 s" forever). Never raises."""
    try:
        if not (SCV1_SPEAR_GATE_ON and SCV1_VIL_ON and SCV1_ON) or not st.get("vil1"):
            return None
        sa = tac.__dict__.get("_vilsa")
        if sa is None or e.get("routing") or not CA.is_spear(tac, e):
            return None
        if not SCV1_PIN_LIVE_ON:
            probe = {"pin": dict(CA._mem(sa.spread)["pin"])}   # a copy: asking must not move the pin clock the Spread keeps
            return CA.unfit(probe, tac, tac.own(st), e, st["tick"])
        lm, ent = _pin_entry(tac, sa, e, st["tick"])
        probe = {"pin": {e["id"]: ent} if ent else {}}
        why = CA.unfit(probe, tac, tac.own(st), e, st["tick"])
        if e["id"] in probe["pin"]:
            lm["pin"][e["id"]] = probe["pin"][e["id"]]
        else:
            lm["pin"].pop(e["id"], None)
        return why
    except Exception:  # noqa
        return None


def pin_tick(tac, st, foes):
    """SCV1 fix 15.12.: the live pin clock runs every village tick, not only when a writer asks (a gap of more than
    SPD.window between two asks restarts it). One ask per live spear unit; the answers are dropped. Never raises."""
    try:
        if SCV1_PIN_LIVE_ON:
            for e in foes or ():
                vil_spear_no(tac, st, e)
    except Exception:  # noqa
        pass


def vil_riders(tac, m, st, foes, riders, used, add, keep=(), where=None):
    """Village attack: the riders never ride ahead alone. A village has no gate: every gap is an entry (twai_streets.
    gap_entry). A rider outside rides only while a gap is open (is_open: own foot inside holds the gap's inner area and
    pins an enemy, no enemy in the gap area), then by the street net to the rear of a pinned front (Spread.cav_step,
    blockades, force check); a rider inside does the same by its own rules and keeps its melee; without a way it waits
    (outside at its spot at the gap, inside it halts). Riders outside while no gap is open are not touched (the old VIL1
    rider orders, which pass the force check). Returns the ids that got an order. add(group, why) writes one group.
    VIL4d fix 15.12.: keep = riders the street net took within the hold time (twai_vilrider): while no gap is open they wait
    at their spot (never ride) instead of flipping to the lurk point; they are not part of the returned ids. where = rider id ->
    the name of its side's gap (the spot they wait at)."""
    got = set()
    if not SCV1_VIL_ON or not SCV1_ON or not riders:
        return got

    def add2(g, why):
        got.update(g["units"])
        add(g, why)
    sa = STR.vil_adapter(tac, m)
    if not sa.ok:
        return got
    ents = [STR.gap_entry(m, g) for g in m.gaps]
    if not ents:
        return got
    live = STR.Spread.live(sa, foes)
    foot = [u for u in _foot(tac, st) if m.is_inside(u["x"], u["z"]) is True]
    near = [e for e in ents if any(_d(_p(u), e["inner"]) <= SCV1_HOLD_M for u in foot)]   # only a held gap can be open
    if bypass(sa, st):      # SCV1 fix 12.12.: rider army: no foot holds a gap, every gap free of enemies is open
        near = ents
    opened = [e for e in near if is_open(sa, st, foes, e)]
    ride, kw = [], []
    for u in riders:
        uid, inside = u["id"], m.is_inside(u["x"], u["z"]) is True
        out = gen_out(tac, st, u, live) if inside else None   # SCV1 fix 09.12.: no melee keep in a spear front
        mo = __import__("twai_scvspear").melee_out(tac, st, u, live, st["tick"]) if inside and out is None else None
        if out is not None:
            _say(sa, ("genout", uid), st["tick"], "general %s is not kept in the front of the spears %s: pulls out to "
                 "(%.0f, %.0f)" % (uid, out[1], out[0][0], out[0][1]))
            add2(CA._move("Cavalry %s" % uid, uid, out[0]), "the general leaves a spear front (SCV1, GEN4 F6 point)")
        elif mo is not None:   # SCV1 fix 15.12. (twai_scvspear): a rider is not kept in melee with refused spears
            add2(CA._move("Cavalry %s" % uid, uid, mo[0]), "leaves spears the pin gate refuses (SCV1 fix 15.12.)")
        elif inside and any(_d(_p(u), _p(e)) <= SCV1_MELEE_M for e in live):
            add2({"name": "Cavalry %s" % uid, "units": [uid], "task": "keep"}, "fights in the village: keeps its melee (SCV1)")
        elif inside or opened or _riding(sa, uid):
            ride.append(u)
        elif uid in keep:
            kw.append(u)
    if ride:
        mx = sum(u["x"] for u in ride) / len(ride)
        mz = sum(u["z"] for u in ride) / len(ride)
        entry = _wait_entry(sa, st["tick"], opened or ents, (mx, mz))
        sa.spread.cav_step(sa, st, foes, ride, used, add2, entry)
        for u in ride:
            if u["id"] not in used:
                wait(sa, st, u, entry, add2, "no street net order", foes)
    kgot = set()   # VIL4d fix 15.12.: the kept job: no gap open, wait at the spot of its side's gap (not in the result)

    def add3(g, why):
        kgot.update(g["units"])
        add(g, why)
    for u in kw:
        wait(sa, st, u, VRL.entry_for(ents, u["id"], where, _wait_entry(sa, st["tick"], ents, _p(u))), add3,
             "the gap shut, the wait is kept", foes)
    return got


# ---------------------------------------------------------------- SCV1 fix 12.12.: the rider-heavy army (owner 11.12.)
# The owner rule of 06.12. stays for a normal army: riders wait, the foot takes the gate, the riders ride the street net
# to the rear once the foot holds the gate area. The exception: an army that is mostly riders (or has no foot fit to take
# a gate) does not wait for foot that is not there. Siege: the strongest melee riders take the gate in melee mode (the
# Z13z4 burn job, which sets it on fire), the gate counts as open for the riders once no enemy stands in its area, and
# the riders count as the pinners of a front (the force checks stay: ride_ok, strike, GQ1b one at a time). Village: the
# same bypass at the gaps, and the VIL1 rider looks for any live enemy within 300 m (rider_go still decides).
RHL = "SCV1 fix rider army: "
_NOT_FIT = ("missile_inf", "javelin_inf", "artillery")
_EQUIP = ("tower", "ram", "engine", "ladder")


def rh(tac, st):
    """Once per tick: {on, bypass, share, fit, riders}. on: the army is rider-heavy (rider share of the men-weighted power,
    the general not counted, at least SCV1_RH_SHARE; latched until it falls SCV1_RH_OUT below) or no fit foot unit is
    left while riders live. fit: melee foot units alive with at least SCV1_RH_FOOT_MEN men. bypass: on and (no fit foot
    or a village attack): the foot rules of this module do not wait for foot. Logs when the state changes."""
    m = tac.__dict__.get("_scv1_rh")
    if m is None:
        m = tac.__dict__["_scv1_rh"] = {"on": False, "bypass": False, "share": 0.0, "fit": 0, "riders": 0, "tick": None,
                                        "said": None}
    now = st.get("tick")
    if m["tick"] == now and now is not None:
        return m
    m["tick"] = now
    if not (SCV1_RH_ON and SCV1_ON):
        m.update(on=False, bypass=False)
        return m
    tot = rid = 0.0
    nr = fit = 0
    try:
        for u in tac.own(st):
            if u.get("kind") == "ship" or u.get("routing") or (u.get("men") or 0) <= 0 or _is_gen(tac, u):
                continue
            w = STR1M.ratio_power(tac, u)
            tot += w
            if tac.is_cav_unit(u):
                rid += w
                nr += 1
            elif u.get("kind") == "inf" and (u.get("men") or 0) >= SCV1_RH_FOOT_MEN and tac.eff_role(u) not in _NOT_FIT:
                fit += 1
    except Exception as ex:  # noqa
        getattr(tac, "log", lambda *_: None)(RHL + "error %r (share), no rider army" % (ex,))
        m.update(on=False, bypass=False)
        return m
    share = rid / tot if tot > 0 else 0.0
    lim = SCV1_RH_SHARE - (SCV1_RH_OUT if m["on"] else 0.0)
    on = nr > 0 and (share >= lim or fit == 0)
    vil = tac.__dict__.get("_vilsa") is not None
    byp = on and (fit == 0 or vil)
    m.update(on=on, bypass=byp, share=share, fit=fit, riders=nr)
    key = (on, byp)
    if m["said"] != key:
        was, m["said"] = m["said"], key
        if on:
            tac.log(RHL + "rider-heavy army (%d riders, %.0f %% of the power, %d fit foot units): %s" % (
                nr, 100 * share, fit, ("the riders attack at the gaps" if vil else
                                       "no foot to wait for, the riders take the gate and attack") + " (force checks stay)" if byp
                else "the fit foot takes the gate, the riders wait as before"))
        elif was is not None and was[0]:
            tac.log(RHL + "no rider-heavy army any more (%.0f %% riders, %d fit foot units): the foot rules" % (100 * share, fit))
    return m


def bypass(sa, st):
    """True: rh bypass (see rh) for the attack object sa (SiegeAttack or the village adapter). Never raises."""
    try:
        return bool(SCV1_RH_ON and rh(sa.tac, st)["bypass"])
    except Exception:  # noqa
        return False


def rh_pinned(sa, st, F, pinned):
    """twai_streets.Spread._cav_step after its inf-only pinned list: under the bypass every front counts as pinned (the
    riders are the pinners); CA.fit still filters spear fronts (never frontally at spears)."""
    return list(F.values()) if bypass(sa, st) else pinned


def rh_city(sa, st):
    """twai_siege.SiegeAttack.step, phase breach: True once the gate is open and the army has no foot to wait for,
    so the phase goes on to city (GQ1b, SCV1 ready and the street net run only there)."""
    return bypass(sa, st) and bool(sa.open_gates)


def rh_engaged(tac, st, engaged, foes):
    """twai_village._attack rider branch: the enemies a VIL1 rider may strike. A rider army adds every live enemy (the
    old list holds only the enemies near own foot, so with little foot the riders only lurked); rider_go (VIL3 force
    check) and the 300 m reach decide as before."""
    try:
        if not (SCV1_RH_ON and rh(tac, st)["bypass"]):
            return engaged
        have = {e["id"] for e in engaged}
        return list(engaged) + [e for e in foes if e["id"] not in have and not e.get("routing") and e.get("kind") != "ship"]
    except Exception:  # noqa
        return engaged


def burner(sa, uid):
    """twai_siege sally loop: a rider (or foot unit) on the rider army's gate burn job takes no sally (one group a tick)."""
    b = getattr(sa, "burn", None)
    return bool(b and b.get("rh") and uid in b.get("units", ()))


def rh_burn(sa, st, foot, cav):
    """twai_siege.SiegeAttack.step right before burn_step: a rider-heavy army with no equipment working at the gate starts
    the Z13z4 burn job (sa.burn, carried on by burn_step: melee mode, run, ends when a gate opens or after
    ATT_BURN_MAX_S) at the sector gate. Takers: the fit melee foot first (the foot takes it if fit), else the strongest
    melee riders (shock and melee cavalry by STR1 power), at most ATT_BURN_UNITS. The other riders keep their flank
    slots out of tower range. Never raises."""
    try:
        if not (SCV1_RH_ON and SCV1_ON) or sa.burn is not None or sa.phase not in ("assault", "breach") or sa.open_gates:
            return
        mod = __import__("sys").modules.get(type(sa).__module__)
        if not getattr(mod, "ATT_BURN_ON", True):
            return
        tac, now = sa.tac, st["tick"]
        r = rh(tac, st)
        if not r["on"] or any(j.get("what") == "gate" for j in sa.jobs.values()):
            return        # equipment already works at the gate: the foot takes it
        gate = sa.sector["gate"]
        if gate.get("k") is None:
            return
        n = int(getattr(mod, "ATT_BURN_UNITS", SCV1_RH_UNITS))
        busy = set(sa.jobs) | set(sa.follow) | set(sa.reocc)

        def ok(u):
            return u["id"] not in busy and not u.get("routing") and (u.get("men") or 0) > 0
        fit = [u for u in foot if ok(u) and u.get("kind") == "inf" and (u.get("men") or 0) >= SCV1_RH_FOOT_MEN
               and tac.eff_role(u) not in _NOT_FIT and sa.kinds.get(u["id"]) not in _EQUIP + ("unknown",)]
        pool, who = (fit, "fit foot") if fit else ([u for u in cav if ok(u) and tac.eff_role(u) in ("shock_cav", "melee_cav")],
                                                   "melee riders")
        if not pool:
            if m_said(sa, "nopool"):
                tac.log(RHL + "no unit fit to take %s (no fit foot, no melee riders), the army waits" % gate["name"])
            return
        pick = sorted(pool, key=lambda u: (-STR1M.ratio_power(tac, u), _d(_p(u), tuple(gate["pos"])), u["id"]))[:max(1, n)]
        sa.burn = {"gate": gate["name"], "k": gate["k"], "pos": tuple(gate["pos"]), "units": [u["id"] for u in pick],
                   "since": now, "rh": True}
        tac.log(RHL + "%s (%.0f %% riders, %d fit foot units) take %s in melee mode (burn the gate), the others wait" % (
            ", ".join(u["id"] for u in pick) + " " + who, 100 * r["share"], r["fit"], gate["name"]))
    except Exception as ex:  # noqa
        sa.tac.log(RHL + "error %r (gate burn), the old orders go on" % (ex,))


def m_said(sa, key):
    """True once per key and battle (a repeated line is logged only the first time)."""
    s = _mem(sa)["said"]
    if key in s:
        return False
    s[key] = True
    return True
